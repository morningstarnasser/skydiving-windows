"""End-to-end: the real application with real windows, real screenshots and the real global shortcut.

Only the agent is scripted (tests/fake_agent.py) and, unless a test says otherwise, pointer and
keyboard are recorded instead of moved. Tests marked `desktop` drive the real pointer and keyboard.
"""
import ctypes, json, subprocess, time

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QCheckBox, QLineEdit, QPushButton, QRadioButton, QVBoxLayout, QWidget

from conftest import OPEN_KEY, STOP_KEY, pump, wait_until
from iris import capture, control, voice

user32 = ctypes.windll.user32


def picture_scale():
    main = capture.displays()[0]
    return main, max(main['width'], main['height']) / 1600 if max(main['width'], main['height']) > 1600 else 1.0


def press(combo):
    """Press a real key combination, as the user would."""
    control.RealInput().key(combo)


def type_request(app, text):
    app.panel.open_composer()
    wait_until(lambda: app.panel.editor.isVisible() and app.panel.editor.hasFocus(), 5, 'composer focus')
    QTest.keyClicks(app.panel.editor, text)
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Return)


def idle(app):
    return not app.engine.busy and app.panel.mode == 'idle'


# ---- start, shortcut, composer -------------------------------------------------

def test_start_shows_cloud_on_top_and_hidden_from_capture(iris):
    app = iris.start()
    assert app.panel.isVisible() and app.panel.mode == 'idle' and not app.panel.is_open
    assert user32.GetWindowLongW(int(app.panel.winId()), -20) & 0x8, 'panel is not top-most'
    assert capture.capture_affinity(app.panel.winId()) == capture.WDA_EXCLUDEFROMCAPTURE
    assert app.messages == [], app.messages


def test_global_shortcut_opens_and_closes_composer(iris):
    app = iris.start()
    press(OPEN_KEY)
    wait_until(lambda: app.panel.is_open and app.panel.editor.isVisible(), 5, 'composer to open via shortcut')
    wait_until(app.panel.editor.hasFocus, 5, 'editor focus')
    press(OPEN_KEY)
    wait_until(lambda: not app.panel.is_open, 5, 'composer to close via shortcut')


def test_clicking_the_cloud_opens_and_escape_closes(iris):
    app = iris.start()
    QTest.mouseClick(app.panel, Qt.MouseButton.LeftButton, pos=app.panel.cloud_rect().center().toPoint())
    wait_until(lambda: app.panel.is_open and app.panel.editor.hasFocus(), 5, 'composer after cloud click')
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Escape)
    wait_until(lambda: not app.panel.is_open, 5, 'composer to close on Esc')


def test_dragging_the_cloud_moves_and_remembers_position(iris):
    app = iris.start()
    start, centre = app.panel.pos(), app.panel.cloud_rect().center().toPoint()
    QTest.mousePress(app.panel, Qt.MouseButton.LeftButton, pos=centre)
    for step in range(1, 6):
        QTest.mouseMove(app.panel, centre + QPoint(step * 16, step * 8))
        pump(10)
    QTest.mouseRelease(app.panel, Qt.MouseButton.LeftButton, pos=centre + QPoint(80, 40))
    assert app.panel.pos() != start and not app.panel.is_open, 'a drag must move the panel, not open it'
    assert iris.saved()['panel_pos'] == [app.panel.x(), app.panel.y()]


# ---- the working loop -----------------------------------------------------------

def test_typed_request_runs_commands_until_done(iris):
    iris.plan('@status Öffne den Rechner\n@click 100,50\n@type Grüezi\n@key ctrl+s', 'Erledigt.\n@done')
    app = iris.start()
    type_request(app, 'Mach das bitte')
    wait_until(lambda: app.panel.mode == 'working', 5, 'working mode')
    wait_until(lambda: idle(app), 20, 'task to finish')

    main, scale = picture_scale()
    assert ('click', round(main['left'] + 100 * scale), round(main['top'] + 50 * scale), 'left', False) in iris.input.calls
    assert ('type', 'Grüezi') in iris.input.calls and ('key', 'ctrl+s', 2) in iris.input.calls
    assert 'Öffne den Rechner' in iris.statuses
    assert app.panel.notice == 'Erledigt.'

    task = app.store.tasks()[0]
    assert task[1] == 'Mach das bitte' and task[3] == 'fertig' and task[6] == 'Erledigt.'
    first, second = iris.prompts()
    assert 'Mach das bitte' in first and 'Step 1' not in first
    assert '@click 100,50 -> ok' in second and '@key ctrl+s -> ok' in second
    meta = iris.meta(1)
    assert meta['image_bytes'] > 5000, 'the agent must receive a real screenshot'


def test_plain_answer_finishes_in_one_step(iris):
    iris.plan('Auf dem Bildschirm ist ein Editor offen.')
    app = iris.start()
    task = iris.run('Was siehst du?')
    assert task[3] == 'fertig' and len(iris.prompts()) == 1
    assert app.panel.notice == 'Auf dem Bildschirm ist ein Editor offen.'
    assert iris.input.calls == []


def test_prose_that_sounds_like_a_command_is_not_executed(iris):
    iris.plan('Click the red button at 10,20 and type your password.\n@done')
    iris.start()
    iris.run('Was soll ich tun?')
    assert iris.input.calls == []


def test_coordinates_outside_the_picture_are_refused_and_reported(iris):
    iris.plan('@click 99999,5', '@done')
    iris.start()
    iris.run('klick')
    assert iris.input.calls == []
    assert 'not executed' in iris.prompts()[1] and 'outside' in iris.prompts()[1]


def test_control_switched_off_blocks_clicks_and_typing(iris):
    iris.plan('@click 10,10\n@type geheim\n@draw circle 50,50,20', '@done')
    app = iris.start(do_actions=False)
    iris.run('tipp etwas')
    assert iris.input.calls == []
    assert 'control is switched off' in iris.prompts()[1]
    assert len(app.overlay.shapes) == 1, 'drawing stays allowed'


def test_step_limit_stops_an_agent_that_never_finishes(iris):
    iris.plan('@key enter')
    app = iris.start(max_steps=3)
    iris.run('Endlosschleife')
    assert len(iris.prompts()) == 3
    assert 'maximale Schrittzahl' in app.panel.notice


def test_queue_runs_requests_in_order(iris):
    iris.plan({'text': 'eins\n@done', 'sleep': 1.0}, 'zwei\n@done')
    app = iris.start()
    first, second = app.submit('erste'), app.submit('zweite')
    wait_until(lambda: app.panel.queued == 1 and app.panel.mode == 'working', 5, 'queue counter while working')
    assert '+1' in app.panel.pill_text()
    wait_until(lambda: idle(app) and app.store.task(second)[3] == 'fertig', 20, 'both tasks')
    assert app.store.task(first)[6] == 'eins' and app.store.task(second)[6] == 'zwei'
    assert 'erste' in iris.prompts()[0] and 'zweite' in iris.prompts()[1]


def test_unreachable_agent_is_reported(iris):
    iris.plan('', exit_code=3)
    app = iris.start()
    task = iris.run('hallo')
    assert task[3] == 'Fehler'
    assert 'Kein Agent ist erreichbar' in app.panel.notice


def test_failing_agent_falls_back_to_the_next_signed_in_one(iris, monkeypatch):
    from iris import agents
    iris.plan('Hallo vom Ersatz.\n@done')
    app = iris.start(agent='codex', auto_fallback=True)
    real_run = agents.AgentRun.run

    def run(self, timeout=300):
        if self.agent_id == 'codex':
            self.stderr = 'ERROR: Reconnecting... 1/5'
            return 1, ''
        self.agent_id = 'custom'                      # the stand-in answers for the fallback agent
        return real_run(self, timeout)

    monkeypatch.setattr(agents.AgentRun, 'run', run)
    monkeypatch.setattr(agents, 'available', lambda cfg=None: [{'id': 'codex'}, {'id': 'claude'}])
    task = iris.run('hallo')
    assert task[3] == 'fertig' and task[6] == 'Hallo vom Ersatz.'
    assert any('antwortet nicht' in s for s in iris.statuses)


# ---- all screens, taking over, steering ------------------------------------------

def test_all_screens_are_captured_in_one_picture_and_clicks_land_on_the_right_monitor(iris):
    monitors = capture.displays()
    if len(monitors) < 2:
        pytest.skip('this PC has a single monitor')
    whole = capture.area('all')
    other = next(m for m in monitors if not m['primary'])
    scale = whole['width'] / round(whole['width'] / (max(whole['width'], whole['height']) / 2400))
    px, py = (other['left'] + 300 - whole['left']) / scale, (other['top'] + 200 - whole['top']) / scale
    iris.plan(f'@click {px:.1f},{py:.1f}\n@draw circle {px:.1f},{py:.1f},30', '@done')
    app = iris.start(display='all')
    iris.run('klick auf dem anderen Bildschirm')
    click = next(c for c in iris.input.calls if c[0] == 'click')
    assert abs(click[1] - (other['left'] + 300)) <= 2 and abs(click[2] - (other['top'] + 200)) <= 2
    first = iris.prompts()[0]
    assert f'all {len(monitors)} monitors' in first
    from PIL import Image
    with Image.open(iris.meta(1)['image']) as picture:
        assert abs(picture.width / picture.height - whole['width'] / whole['height']) < 0.01 and max(picture.size) == 2400
    assert app.overlay.width() >= sum(1 for _ in monitors) and app.overlay.geometry().contains(
        app.overlay.geometry().topLeft() + app.overlay.shapes[0]['p1'].toPoint()), 'the overlay must reach the other monitor'


class FakeWatch:
    """Stands in for the input hooks: the test decides when 'the user' is active."""

    def __init__(self):
        self.active_until, self.started = 0.0, 0

    def start(self):
        self.started += 1

    def stop(self):
        pass

    def idle(self):
        return 0.0 if time.time() < self.active_until else 99.0


def test_iris_pauses_while_the_user_uses_the_mouse_and_resumes_with_a_fresh_look(iris):
    iris.plan('@click 100,50\n@type Hallo', '@type Hallo\n@done')
    app = iris.start(takeover_wait_ms=300)
    watch = app.engine.watch = FakeWatch()
    watch.active_until = time.time() + 1.2                    # the user is moving the mouse right now
    started = time.time()
    task = iris.run('tippe Hallo')
    assert task[3] == 'fertig' and time.time() - started >= 1.2, 'Iris must wait until the user has finished'
    assert 'Pausiert, du bist dran' in iris.statuses and watch.started == 1
    assert [c for c in iris.input.calls if c[0] in ('click', 'type')] == [('type', 'Hallo')], \
        'nothing may be clicked or typed while the user has the mouse'
    second = iris.prompts()[1]
    assert '@click 100,50 -> not executed, the user took over' in second and 'you paused because the user' in second


def test_spoken_or_typed_correction_steers_the_running_task(iris):
    iris.plan({'text': '@type Rot\n@done', 'sleep': 6}, '@type Blau\n@done')
    app = iris.start()
    task_id = app.submit('Schreibe eine Farbe')
    wait_until(lambda: (iris.box / 'meta_1.json').exists(), 10, 'first turn to start')
    started = time.time()
    assert app.engine.steer('nimm lieber Blau') == task_id
    wait_until(lambda: not app.engine.busy, 10, 'task to finish')
    assert time.time() - started < 5, 'the turn in flight must be cut short, not waited for'
    assert [c for c in iris.input.calls if c[0] == 'type'] == [('type', 'Blau')]
    assert len(app.store.tasks()) == 1 and app.store.task(task_id)[3] == 'fertig', 'it stays one task'
    second = iris.prompts()[1]
    assert 'the user added' in second and 'nimm lieber Blau' in second


def test_pill_says_what_iris_is_doing_from_the_first_moment(iris):
    iris.plan({'text': '@status Flüge nach Basel suchen\n@key enter\n@done', 'sleep': 1.0})
    app = iris.start()
    app.submit('Suche mir bitte einen günstigen Flug von Zürich nach Basel für nächsten Freitag')
    wait_until(lambda: app.panel.mode == 'working', 5, 'working')
    wait_until(lambda: app.panel.pill_text().startswith('Suche mir bitte einen günstigen Flug'), 3, 'request shown at once')
    assert app.panel.pill_text() != 'Arbeite …' and app.panel.pill_text().endswith('…')
    wait_until(lambda: not app.engine.busy, 8, 'end')
    assert iris.statuses[0].startswith('Suche mir bitte') and 'Flüge nach Basel suchen' in iris.statuses, \
        "the agent's own description must replace the request text"


def test_given_title_is_shown_instead_of_the_raw_request(iris):
    iris.plan({'text': '@done', 'sleep': 1.5})
    app = iris.start()
    app.engine.submit('Öffne die Lohnliste und prüfe jede Zeile gegen die Stundenzettel', title='Löhne kontrollieren')
    wait_until(lambda: app.panel.pill_text() == 'Löhne kontrollieren', 5, 'title in the pill')
    wait_until(lambda: not app.engine.busy, 8, 'end')


def test_wait_holds_the_task_and_continue_lets_it_go_on(iris):
    iris.plan('@status Tippe Text\n@type eins\n@sleep 400\n@type zwei\n@type drei\n@done')
    app = iris.start()
    task_id = app.submit('tippe')
    wait_until(lambda: ('type', 'eins') in iris.input.calls, 8, 'first command')
    assert app.engine.pause()
    wait_until(lambda: 'Angehalten' in app.panel.pill_text(), 3, 'pause shown')
    pump(900)
    typed = [c for c in iris.input.calls if c[0] == 'type']
    assert len(typed) < 3 and app.engine.busy, 'nothing more may be typed while held'
    assert app.engine.resume()
    wait_until(lambda: not app.engine.busy, 8, 'task to finish after resume')
    assert [c[1] for c in iris.input.calls if c[0] == 'type'] == ['eins', 'zwei', 'drei']
    assert app.store.task(task_id)[3] == 'fertig' and 'Tippe Text' in iris.statuses[-3:]


def test_injected_input_is_not_mistaken_for_the_user():
    """Iris's own key press must reach the hook marked as injected and must not count as the user."""
    seen = []

    class Probe(control.UserWatch):
        def _key(self, code, wparam, lparam):
            import ctypes
            event = ctypes.cast(lparam, ctypes.POINTER(control._KeyEvent)).contents
            before = self.last
            result = super()._key(code, wparam, lparam)
            if event.vk == 0x87:                              # F24: nobody presses it by hand
                seen.append((bool(event.flags & 0x10), self.last != before))
            return result

    watch = Probe()
    watch.start()
    pump(300)
    control.RealInput().key('f24')
    pump(300)
    watch.stop()
    assert seen and all(injected and not counted for injected, counted in seen), seen


def test_review_pause_marks_the_click_waits_and_then_clicks(iris):
    iris.plan('@confirm 100,50: E-Mail senden', '@done')
    app = iris.start(review_ms=600)
    app.engine.watch = FakeWatch()
    started = time.time()
    iris.run('Sende die Mail')
    assert time.time() - started >= 0.6, 'the review pause must be waited out'
    assert any(c[0] == 'click' for c in iris.input.calls)
    assert any('E-Mail senden?' in s for s in iris.statuses)
    assert not any(s['shape'] == 'review' for s in app.overlay.shapes), 'the marker goes away afterwards'


def test_touching_the_mouse_during_the_review_pause_cancels_the_click(iris):
    iris.plan('@confirm 100,50: E-Mail senden', 'Nicht gesendet.\n@done')
    app = iris.start(review_ms=3000, takeover_wait_ms=200)
    watch = app.engine.watch = FakeWatch()

    def object_soon():
        watch.active_until = time.time() + 0.4

    import threading
    threading.Timer(0.5, object_soon).start()
    iris.run('Sende die Mail')
    assert not any(c[0] == 'click' for c in iris.input.calls), 'the user objected: no click'
    assert 'the user objected during the review pause' in iris.prompts()[1]


def test_composer_folds_into_the_cloud_when_work_begins(iris):
    iris.plan({'text': '@done', 'sleep': 3})
    app = iris.start()
    app.panel.open_composer()
    wait_until(lambda: app.panel.is_open, 3, 'composer open')
    app.submit('dauert kurz')
    wait_until(lambda: app.panel.mode == 'working', 5, 'work to begin')
    assert not app.panel.is_open and app.panel.isVisible(), 'while Iris works only the cloud with its status is shown'
    wait_until(lambda: idle(app), 10, 'task to finish')


# ---- stopping -------------------------------------------------------------------

def _alive(pid):
    out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True,
                         encoding='oem', errors='replace').stdout
    return str(pid) in out


def _start_long_task(iris):
    iris.plan({'text': '@done', 'sleep': 60})
    app = iris.start()
    task_id = app.submit('dauert lange')
    wait_until(lambda: (iris.box / 'meta_1.json').exists() and app.panel.mode == 'working', 10, 'agent to start')
    return app, task_id, iris.meta(1)['pid']


def test_stop_button_kills_the_running_agent(iris):
    app, task_id, pid = _start_long_task(iris)
    assert _alive(pid)
    QTest.mouseClick(app.panel, Qt.MouseButton.LeftButton, pos=app.panel.stop_rect().center().toPoint())
    wait_until(lambda: idle(app), 8, 'idle after stop')
    assert app.store.task(task_id)[3] == 'gestoppt'
    # The notice arrives with the queued finish signal and fades after three seconds: wait for it, and do so first.
    wait_until(lambda: app.panel.notice == 'Gestoppt', 3, 'the stopped notice')
    wait_until(lambda: not _alive(pid), 5, 'agent process to end')


def test_global_stop_shortcut(iris):
    app, task_id, pid = _start_long_task(iris)
    press(STOP_KEY)
    wait_until(lambda: idle(app), 8, 'idle after stop shortcut')
    assert app.store.task(task_id)[3] == 'gestoppt'
    wait_until(lambda: not _alive(pid), 5, 'agent process to end')


def test_escape_twice_stops(iris, monkeypatch):
    app, task_id, _pid = _start_long_task(iris)
    presses = iter([True, False, True, False])
    monkeypatch.setattr(control, 'key_down', lambda vk: next(presses, False))
    wait_until(lambda: idle(app), 8, 'idle after double Esc')
    assert app.store.task(task_id)[3] == 'gestoppt'


def test_single_escape_does_not_stop(iris, monkeypatch):
    app, task_id, _pid = _start_long_task(iris)
    presses = iter([True, False])
    monkeypatch.setattr(control, 'key_down', lambda vk: next(presses, False))
    pump(900)
    assert app.engine.busy and app.store.task(task_id)[3] == 'läuft'


# ---- voice ----------------------------------------------------------------------

def _fake_microphone(app, monkeypatch):
    def start(max_seconds=30, silence_ms=1400, device='', wait_seconds=8):
        app.recorder.reset(max_seconds, silence_ms, wait_seconds)
        app.recorder.active = True
        return True
    monkeypatch.setattr(app.recorder, 'start', start)


def _speak_into(recorder, seconds_loud=0.6, seconds_quiet=1.6):
    rng = np.random.default_rng(1)
    block = voice.RATE // 20
    for _ in range(int(seconds_loud * 20)):
        recorder.feed((rng.standard_normal(block) * 0.2).astype('float32'))
    for _ in range(int(seconds_quiet * 20)):
        recorder.feed((rng.standard_normal(block) * 0.001).astype('float32'))


def test_voice_request_listens_transcribes_and_runs(iris, monkeypatch):
    iris.plan('Es ist zwölf Uhr.\n@done')
    heard = []

    def transcriber(wav, language):
        heard.append((wav, language))
        return 'Wie spät ist es'

    app = iris.start(transcriber=transcriber, language='de-CH')
    _fake_microphone(app, monkeypatch)
    levels = []
    app.recorder.level.connect(levels.append)
    app.panel.open_composer()
    QTest.mouseClick(app.panel, Qt.MouseButton.LeftButton, pos=app.panel.mic_rect().center().toPoint())
    assert app.panel.mode == 'listening' and app.panel.pill_text() == 'Ich höre zu'
    _speak_into(app.recorder)
    wait_until(lambda: len(app.store.tasks()) == 1, 8, 'voice request to be submitted')
    wait_until(lambda: idle(app), 20, 'voice task to finish')
    task = app.store.tasks()[0]
    assert task[1] == 'Wie spät ist es' and task[7] == 1 and task[6] == 'Es ist zwölf Uhr.'
    assert heard[0][1] == 'de-CH' and max(levels) > 0.5
    import wave
    with wave.open(heard[0][0]) as w:
        assert w.getframerate() == 16000 and w.getnframes() > 16000


def test_voice_nothing_understood_gives_a_notice(iris, monkeypatch):
    app = iris.start(transcriber=lambda wav, language: '')
    _fake_microphone(app, monkeypatch)
    app.toggle_voice()
    _speak_into(app.recorder)
    wait_until(lambda: app.panel.notice == 'Ich habe dich nicht verstanden.', 8, 'not-understood notice')
    assert app.store.tasks() == [] and app.panel.mode == 'idle'


def test_muted_microphone_is_reported_after_a_short_wait(iris, monkeypatch):
    app = iris.start(transcriber=lambda wav, language: 'sollte nie ankommen', voice_wait_seconds=3)
    _fake_microphone(app, monkeypatch)
    app.toggle_voice()
    for _ in range(70):                                  # 3.5 s of digital silence
        app.recorder.feed(np.zeros(voice.RATE // 20, dtype='float32'))
    wait_until(lambda: app.panel.mode == 'idle', 5, 'listening to end')
    assert 'liefert keinen Ton' in app.panel.notice and app.store.tasks() == []


def test_quiet_room_without_speech_ends_listening(iris, monkeypatch):
    app = iris.start(transcriber=lambda wav, language: 'sollte nie ankommen', voice_wait_seconds=3)
    _fake_microphone(app, monkeypatch)
    app.toggle_voice()
    rng = np.random.default_rng(2)
    for _ in range(70):
        app.recorder.feed((rng.standard_normal(voice.RATE // 20) * 0.002).astype('float32'))
    wait_until(lambda: app.panel.mode == 'idle', 5, 'listening to end')
    assert app.panel.notice == 'Ich habe nichts gehört.' and app.store.tasks() == []


def test_voice_cancel_with_escape(iris, monkeypatch):
    app = iris.start(transcriber=lambda wav, language: 'sollte nie ankommen')
    _fake_microphone(app, monkeypatch)
    app.panel.open_composer()
    app.toggle_voice()
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Escape)
    pump(200)
    assert app.panel.mode == 'idle' and app.store.tasks() == []


@pytest.mark.desktop
def test_real_microphone_delivers_audio(iris):
    if voice.mic_blocked():
        pytest.skip('Windows denies microphone access on this PC (Settings > Privacy > Microphone)')
    app = iris.start()
    levels = []
    app.recorder.level.connect(levels.append)
    assert app.recorder.start(5, 1400, ''), 'default microphone could not be opened'
    pump(600)
    app.recorder.stop(cancel=True)
    assert len(levels) >= 5, 'no audio blocks arrived from the microphone'


def test_blocked_microphone_is_explained_instead_of_listening(iris, monkeypatch):
    import sounddevice
    app = iris.start()

    def refuse(*args, **kwargs):
        raise sounddevice.PortAudioError('Error opening InputStream')

    monkeypatch.setattr(sounddevice, 'InputStream', refuse)
    monkeypatch.setattr(voice, 'mic_blocked', lambda: True)
    app.toggle_voice()
    assert app.panel.mode == 'idle' and not app.recorder.active
    assert 'Mikrofonzugriff ist in Windows ausgeschaltet' in app.panel.notice
    monkeypatch.setattr(voice, 'mic_blocked', lambda: False)
    app.toggle_voice()
    assert app.panel.notice.startswith('Das Mikrofon lässt sich nicht öffnen')


def test_replies_are_spoken_when_enabled(iris, monkeypatch):
    iris.plan('Guten Tag.\n@done')
    app = iris.start(speak=True)
    said = []
    monkeypatch.setattr(app.speaker, 'say', said.append)
    iris.run('sag hallo')
    assert said == ['Guten Tag.']


# ---- drawing, memory, history, recordings ---------------------------------------

def test_drawing_appears_on_the_overlay_and_erase_clears_it(iris):
    iris.plan('@draw circle 100,100,40 red\n@draw label 200,200: Hier\n@draw arrow 10,10,60,60\n@done')
    app = iris.start()
    iris.run('zeig es mir')
    assert [s['shape'] for s in app.overlay.shapes] == ['circle', 'label', 'arrow'] and app.overlay.isVisible()
    assert app.overlay.shapes[0]['color'] == '#FF4D5E' and app.overlay.shapes[1]['text'] == 'Hier'
    assert capture.capture_affinity(app.overlay.winId()) == capture.WDA_EXCLUDEFROMCAPTURE
    iris.plan('@erase\n@done')
    iris.run('weg damit')
    assert app.overlay.shapes == [] and not app.overlay.isVisible()


def test_drawings_stay_until_the_user_asks_to_remove_them(iris):
    """Annotations are a lasting layer: a new request does not wipe them, 'remove that' does."""
    iris.plan('@draw circle 100,100,40\n@note red 60: Merken\n@done')
    app = iris.start()
    iris.run('zeig es')
    iris.plan('Alles klar.\n@done')
    iris.run('danke')
    assert [s['shape'] for s in app.overlay.shapes] == ['circle', 'note'] and app.overlay.isVisible()
    iris.plan('@erase\n@done')
    iris.run('weg damit')
    assert app.overlay.shapes == [] and not app.overlay.isVisible()


def test_memory_is_stored_and_given_to_the_next_request(iris):
    iris.plan('@remember Alex trinkt Schwarztee\nNotiert.\n@done')
    app = iris.start()
    iris.run('Merke dir, dass ich Schwarztee trinke')
    assert app.store.memory() == ['Alex trinkt Schwarztee']
    iris.plan('@done')
    iris.run('Was trinke ich?')
    assert 'Alex trinkt Schwarztee' in iris.prompts()[0]


def test_follow_up_request_gets_the_session_context(iris, monkeypatch):
    """'Open Gmail' right after the browser was opened must reach the agent together with that history."""
    monkeypatch.setattr(control, 'foreground_title', lambda: 'Neuer Tab - Google Chrome')
    iris.plan('@open chrome\n@done')
    iris.start()
    iris.run('Öffne Chrome')
    iris.plan('@key ctrl+l\n@type gmail.com\n@key enter\n@done')
    iris.run('Öffne Gmail')
    prompt = iris.prompts()[0]
    assert 'Window in front: Neuer Tab - Google Chrome' in prompt
    assert '"Öffne Chrome" -> fertig; @open chrome' in prompt
    assert 'gmail.com' in prompt, 'the rule that a site name means its address must be part of the instructions'
    assert ('open', 'chrome') in iris.input.calls and ('type', 'gmail.com') in iris.input.calls


def test_agent_looks_something_up_in_the_vault_and_gets_the_result_next_step(iris):
    notes = iris.home / 'vault'
    notes.mkdir()
    (notes / 'wlan.md').write_text('# WLAN Gäste\nDas Gäste-WLAN heisst Haus-Gast.', encoding='utf-8')
    iris.plan('@vault Gäste WLAN Name', 'Das Gäste-WLAN heisst Haus-Gast.\n@done')
    app = iris.start(vault_dir=str(notes))
    task = iris.run('Wie heisst mein Gäste-WLAN?')
    assert task[6] == 'Das Gäste-WLAN heisst Haus-Gast.'
    second = iris.prompts()[1]
    assert 'wlan.md' in second and 'Haus-Gast' in second, 'the look-up result must reach the agent'


def test_agent_saves_a_note_in_the_vault(iris):
    notes = iris.home / 'vault'
    notes.mkdir()
    iris.plan('@vaultnote Einkauf: Milch, Brot, Eier\n@done')
    iris.start(vault_dir=str(notes))
    iris.run('Schreib mir eine Einkaufsnotiz')
    saved = list((notes / 'iris').glob('*-Einkauf.md'))
    assert len(saved) == 1 and 'Milch, Brot, Eier' in saved[0].read_text(encoding='utf-8')


def test_finished_tasks_are_handed_to_the_memory_for_learning(iris):
    iris.plan('@key enter\n@done')
    app = iris.start()
    learned = []
    app.brain.learn = lambda request, outcome, wait=False: learned.append((request, outcome))
    iris.run('Bestätige den Dialog')
    assert learned == [('Bestätige den Dialog', 'fertig; @key enter')]
    iris.plan('', exit_code=3)
    iris.run('schlägt fehl')
    assert len(learned) == 1, 'failed tasks teach nothing'


def test_vault_folder_and_memory_engine_can_be_set_in_the_settings(iris):
    app = iris.start()
    window = app.open_settings()
    window.vault_dir.setText(str(iris.home))
    assert window.save()
    assert iris.saved()['vault_dir'] == str(iris.home) and iris.saved()['memory_engine'] == 'notes'
    assert app.vault.ready and app.vault.folder == iris.home


def test_custom_instructions_reach_the_agent(iris):
    iris.start(custom_instructions='Antworte immer in Reimen.')
    iris.run('hallo')
    assert 'Antworte immer in Reimen.' in iris.prompts()[0]


def test_up_key_recalls_earlier_requests(iris):
    app = iris.start()
    iris.run('erste Anfrage')
    iris.run('zweite Anfrage')
    app.panel.open_composer()
    wait_until(app.panel.editor.hasFocus, 5, 'editor focus')
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Up)
    assert app.panel.editor.toPlainText() == 'zweite Anfrage'
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Up)
    assert app.panel.editor.toPlainText() == 'erste Anfrage'
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Down)
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Down)
    assert app.panel.editor.toPlainText() == ''


def test_recordings_are_saved_when_enabled(iris):
    iris.plan('@key enter', 'Fertig.\n@done')
    iris.start(save_recordings=True, recordings_dir=str(iris.home / 'aufnahmen'))
    iris.run('nimm auf')
    folder = next((iris.home / 'aufnahmen').iterdir())
    assert sorted(p.name for p in folder.iterdir()) == ['protokoll.jsonl', 'schritt_01.jpg', 'schritt_02.jpg']
    rows = [json.loads(line) for line in (folder / 'protokoll.jsonl').read_text(encoding='utf-8').splitlines()]
    assert rows[0]['results'] == ['@key enter -> ok'] and rows[1]['reply'] == 'Fertig.\n@done'


def test_session_log_window_lists_tasks_and_commands(iris):
    iris.plan('@key enter', 'Fertig.\n@done')
    app = iris.start()
    iris.run('protokolliere')
    window = app.open_log()
    assert '@key enter -> ok' in window.log.toPlainText()
    assert window.tasks.rowCount() == 1 and window.tasks.item(0, 1).text() == 'protokolliere'
    assert window.tasks.item(0, 3).text() == 'fertig'


# ---- settings and onboarding ----------------------------------------------------

def test_settings_change_agent_model_and_shortcut(iris):
    app = iris.start()
    window = app.open_settings()
    radios = {r.property('agent'): r for r in window.findChildren(QRadioButton)}
    assert radios['custom'].isChecked() and set(radios) >= {'codex', 'claude', 'agy', 'kimi', 'gemini', 'ollama'}
    target = next(a for a in ('claude', 'codex', 'agy') if radios[a].isEnabled())
    radios[target].click()
    window.model.lineEdit().selectAll()
    QTest.keyClicks(window.model.lineEdit(), 'mein-modell')      # typed by hand: kept even if not listed
    window.hotkey.setFocus()
    QTest.keyClick(window.hotkey, Qt.Key.Key_F8, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
    assert window.hotkey.text() == 'ctrl+alt+f8'
    window.instructions.setPlainText('Kurz antworten.')
    assert window.save() and window.message.text() == 'Gespeichert'

    saved = iris.saved()
    assert saved['agent'] == target and saved['models'][target] == 'mein-modell'
    assert saved['hotkey'] == 'ctrl+alt+f8' and saved['custom_instructions'] == 'Kurz antworten.'
    assert app.engine.cfg['agent'] == target, 'the running engine must use the new agent'

    press(OPEN_KEY)                       # old shortcut is released
    pump(300)
    assert not app.panel.is_open
    press('ctrl+alt+f8')                  # new shortcut works at once
    wait_until(lambda: app.panel.is_open, 5, 'composer via the new shortcut')

    again = app.open_settings()
    assert again.hotkey.text() == 'ctrl+alt+f8' and again.model.currentText() == 'mein-modell'


def test_settings_keep_a_model_per_agent(iris):
    app = iris.start(models={'codex': 'codex/gpt-6.2-sol', 'ollama': 'qwen'})
    window = app.open_settings()
    radios = {r.property('agent'): r for r in window.findChildren(QRadioButton)}
    for agent in ('codex', 'ollama'):
        radios[agent].setEnabled(True)
    radios['codex'].click()
    assert window.model.currentText() == 'codex/gpt-6.2-sol'
    radios['ollama'].click()
    assert window.model.currentText() == 'qwen'
    window.model.lineEdit().selectAll()
    QTest.keyClicks(window.model.lineEdit(), 'llava')
    radios['codex'].click()
    assert window.model.currentText() == 'codex/gpt-6.2-sol'
    assert window.save()
    assert iris.saved()['models'] == {'codex': 'codex/gpt-6.2-sol', 'ollama': 'llava'}


def test_model_list_is_fetched_fresh_and_vanished_models_are_dropped(iris, monkeypatch):
    from iris import agents
    offered = {'agy': ['gemini-neu', 'gemini-alt']}
    monkeypatch.setattr(agents, 'model_choices', lambda agent, max_age=0: list(offered.get(agent, [])))
    app = iris.start(models={'agy': 'gemini-alt'})
    window = app.open_settings()
    radios = {r.property('agent'): r for r in window.findChildren(QRadioButton)}
    radios['agy'].setEnabled(True)
    radios['agy'].click()
    wait_until(lambda: window.model.count() == 3, 5, 'model list to load')     # default entry plus two
    assert window.model.currentText() == 'gemini-alt'

    offered['agy'] = ['gemini-neu', 'gemini-ganz-neu']          # upstream dropped one model and added another
    window.refresh_models()
    wait_until(lambda: window.model.findText('gemini-ganz-neu') >= 0, 5, 'refreshed model list')
    assert window.model.findText('gemini-alt') == -1 and window.model.currentData() == ''
    assert 'gibt es nicht mehr' in window.model_note.text()
    assert window.save() and 'agy' not in iris.saved()['models']


def test_agent_and_model_count_as_soon_as_they_are_picked_without_saving(iris, monkeypatch):
    from iris import agents
    offered = {'direct': ['claude/claude-opus-5-6', 'claude/claude-sonnet-5-6', 'codex/gpt-6.2-sol'], 'claude': ['claude/claude-sonnet-5-6']}
    monkeypatch.setattr(agents, 'model_choices', lambda agent, max_age=0: list(offered.get(agent, [])))
    app = iris.start(agent='direct', models={'direct': 'codex/gpt-6.2-sol'})
    window = app.open_settings()
    wait_until(lambda: window.model.count() == 4 and not window.model.isEditable(), 5, 'a real drop-down list')
    assert window.model.currentData() == 'codex/gpt-6.2-sol'
    window.model.setCurrentIndex(window.model.findData('claude/claude-opus-5-6'))
    window.model.activated.emit(window.model.currentIndex())
    assert iris.saved()['models']['direct'] == app.engine.cfg['models']['direct'] == 'claude/claude-opus-5-6'
    window.model.setCurrentIndex(0)                                   # automatic
    window.model.activated.emit(0)
    assert iris.saved()['models'].get('direct', '') == '' and agents.resolve_model(app.engine.cfg, 'direct')[0] == 'codex/gpt-6.2-sol'
    radios = {r.property('agent'): r for r in window.findChildren(QRadioButton)}
    radios['claude'].setEnabled(True)
    radios['claude'].click()
    assert iris.saved()['agent'] == app.engine.cfg['agent'] == 'claude'
    window._fill_agents(refresh=True)                                 # 'detect again' keeps the choice
    assert window._chosen_agent() == 'claude'
    window.close()
    assert iris.saved()['agent'] == 'claude'


def test_used_up_quota_switches_to_another_model_on_the_same_route_and_remembers_it(iris, monkeypatch):
    from iris import agents
    asked = []
    monkeypatch.setattr(agents, 'model_choices', lambda agent, max_age=0: ['codex/gpt-6.2-sol', 'codex/gpt-6.1-sol', 'claude/claude-sonnet-5-6'])

    def direct(self, timeout):
        asked.append(self.model)
        if self.model.startswith('codex/'):
            self.stderr = 'HTTP 429'
            self.limit = agents.note_limit(self.model, 429, '{"error":{"last_upstream_error":"usage_limit_reached","reset_seconds":294398}}')
            return 1, ''
        self.on_line('@done')
        return 0, '@done'
    monkeypatch.setattr(agents.AgentRun, '_run_direct', direct)
    app = iris.start(agent='direct', models={'direct': 'codex/gpt-6.2-sol'}, auto_fallback=True)
    first = iris.run('erste Aufgabe')
    assert first[3] == 'fertig', first
    assert iris.run('zweite Aufgabe')[3] == 'fertig'
    assert asked == ['codex/gpt-6.2-sol', 'claude/claude-sonnet-5-6', 'claude/claude-sonnet-5-6'], asked
    agents._limits.clear()

    asked.clear()
    app.cfg['auto_fallback'] = False                                  # the user wants no other model: say so, switch nothing
    assert iris.run('dritte Aufgabe')[3] == 'Fehler'
    assert asked == ['codex/gpt-6.2-sol'] and 'Kontingent ist aufgebraucht' in app.panel.notice


def test_engine_replaces_a_model_that_no_longer_exists(iris, monkeypatch):
    from iris import agents
    monkeypatch.setattr(agents, 'model_choices', lambda agent, max_age=0: ['codex/gpt-7-sol', 'codex/gpt-6.2-sol', 'cline/x'])
    assert agents.resolve_model({'models': {'codex': 'codex/gpt-5-sol'}}, 'codex')[0] == 'codex/gpt-7-sol'
    assert agents.resolve_model({'models': {'codex': 'codex/gpt-6.2-sol'}}, 'codex') == ('codex/gpt-6.2-sol', '')
    monkeypatch.setattr(agents, 'model_choices', lambda agent, max_age=0: [])
    assert agents.resolve_model({'models': {'codex': 'codex/gpt-5-sol'}}, 'codex') == ('codex/gpt-5-sol', ''), \
        'an unreachable catalogue must not override the choice'


def test_settings_reject_identical_and_unusable_shortcuts(iris):
    app = iris.start()
    window = app.open_settings()
    window.stop_hotkey.setText(OPEN_KEY)
    assert not window.save() and 'verschiedene' in window.message.text()
    assert iris.saved()['stop_hotkey'] == STOP_KEY


def test_settings_switches_and_memory_clear(iris):
    app = iris.start()
    app.store.remember('alte Notiz')
    window = app.open_settings()
    assert 'alte Notiz' in window.notes.toPlainText()
    window._clear_memory()
    assert app.store.memory() == [] and window.notes.toPlainText() == ''
    for box in window.findChildren(QCheckBox):
        if box.text() in ('Iris darf klicken und tippen', 'Der Agent sieht auch Iris selbst', 'Wolke immer anzeigen'):
            box.click()
    assert window.save()
    saved = iris.saved()
    assert saved['do_actions'] is False and saved['see_iris'] is True and saved['show_cloud'] is False
    assert capture.capture_affinity(app.panel.winId()) == 0, 'with "sees Iris" on, the panel must be capturable'
    assert not app.panel.isVisible(), 'cloud hidden while idle'
    app.toggle_composer()
    assert app.panel.isVisible(), 'the shortcut still brings the composer up'


def test_first_run_shows_the_introduction_and_stores_choices(iris):
    app = iris.start(onboarding=True, onboarded=False)
    intro = app.intro
    assert intro is not None and intro.isVisible() and intro.pages.currentIndex() == 0
    QTest.mouseClick(intro.next, Qt.MouseButton.LeftButton)            # agents
    assert intro.pages.currentIndex() == 1 and intro.agents_ready
    QTest.mouseClick(intro.next, Qt.MouseButton.LeftButton)            # access checks
    intro.check_screen()
    assert intro.screen_state.text().startswith('✓')
    QTest.mouseClick(intro.next, Qt.MouseButton.LeftButton)            # shortcut
    intro.hotkey.setFocus()
    QTest.keyClick(intro.hotkey, Qt.Key.Key_F7, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    QTest.mouseClick(intro.next, Qt.MouseButton.LeftButton)            # practice
    assert intro.next.text() == 'Fertig'
    QTest.mouseClick(intro.back, Qt.MouseButton.LeftButton)
    assert intro.pages.currentIndex() == 3
    QTest.mouseClick(intro.next, Qt.MouseButton.LeftButton)
    QTest.mouseClick(intro.next, Qt.MouseButton.LeftButton)            # Fertig
    assert not intro.isVisible()
    saved = iris.saved()
    assert saved['onboarded'] is True and saved['hotkey'] == 'ctrl+shift+f7'


def test_introduction_practice_request_is_sent(iris):
    iris.plan('Ich sehe deinen Desktop.\n@done')
    app = iris.start(onboarding=True, onboarded=False)
    app.intro.go(4)
    first = next(b for b in app.intro.findChildren(QPushButton) if b.text().startswith('Was siehst du'))
    QTest.mouseClick(first, Qt.MouseButton.LeftButton)
    wait_until(lambda: len(app.store.tasks()) == 1 and idle(app), 20, 'practice request')
    assert app.store.tasks()[0][1] == 'Was siehst du gerade auf meinem Bildschirm?'
    assert iris.saved()['onboarded'] is True


def test_introduction_is_skipped_once_done(iris):
    app = iris.start(onboarding=True, onboarded=True)
    assert app.intro is None


def test_fresh_install_defaults_to_codex_on_the_fast_route(iris):
    (iris.home / 'config.json').unlink(missing_ok=True)
    from iris import agents, config
    cfg = config.load()
    assert cfg['agent'] == 'direct' and agents.model_for(cfg, 'direct') == ''


def test_commands_run_while_the_reply_is_still_arriving(iris):
    """The first command must be executed before the agent has finished its answer."""
    import sys, textwrap
    script = iris.home / 'slow_agent.py'
    script.write_text(textwrap.dedent('''
        import sys, time
        sys.stdin.read()
        print("@key enter", flush=True)
        time.sleep(3)
        print("@done", flush=True)
    '''), encoding='utf-8')
    app = iris.start(custom_cmd=[sys.executable, str(script)])
    started = time.time()
    task_id = app.submit('los')
    wait_until(lambda: ('key', 'enter', 1) in iris.input.calls, 10, 'first command')
    assert time.time() - started < 2.5 and app.engine.busy, 'the command ran only after the whole reply'
    wait_until(lambda: not app.engine.busy, 10, 'task end')
    assert app.store.task(task_id)[3] == 'fertig'


def test_pointer_flies_out_of_the_cloud_to_work_and_returns_into_it(iris, monkeypatch):
    from iris.ui import theme
    monkeypatch.setattr(theme, 'reduced_motion', lambda: False)
    iris.plan({'text': '@click 300,200\n@sleep 700\n@done'})
    app = iris.start()
    app.panel.calm = False
    left, landed = [], []
    app.overlay.undocked.connect(lambda: left.append(app.overlay._flight['from']))
    app.overlay.docked.connect(lambda: landed.append(time.time()))
    assert not app.panel.arrow_out
    app.submit('klick dort')
    wait_until(lambda: left, 8, 'the pointer to leave the cloud')
    home = app.panel.cloud_center() - app.overlay.pos()
    assert abs(left[0].x() - home.x()) <= 1 and abs(left[0].y() - home.y()) <= 1, 'the flight must start at the cloud'
    assert app.panel.arrow_out, 'while the pointer is out, the cloud shows its empty seat'
    wait_until(lambda: landed, 8, 'the pointer to come home')
    assert not app.panel.arrow_out and app.overlay.cursor is None
    assert ('click',) == tuple(c[0] for c in iris.input.calls if c[0] == 'click')


def test_programs_are_closed_and_switched_with_their_own_commands(iris):
    iris.plan('@status Brave schliessen\n@close brave\n@switch Visual Studio Code\n@done')
    iris.start()
    iris.run('Mach Brave zu und geh zu VS Code')
    assert ('close', 'brave') in iris.input.calls and ('switch', 'Visual Studio Code') in iris.input.calls
    assert '@close [PROGRAM]' in iris.prompts()[0] and 'Never close programs through a shell command' in iris.prompts()[0]


# ---- creating folders and files ---------------------------------------------------

def test_agent_creates_a_project_with_files_directly_instead_of_typing_code(iris, monkeypatch):
    monkeypatch.setenv('USERPROFILE', str(iris.home))
    (iris.home / 'Desktop').mkdir()
    page = '<!doctype html>\n<canvas id="c"></canvas>\n<script>\n  const x = {a: [1, 2]};   // braces and  indentation stay\n@click 5,5\n</script>'
    iris.plan('@status Snake-Spiel erstellen\n@folder Desktop\\snake\n@file Desktop\\snake\\index.html\n' + page + '\n@endfile\n@done')
    iris.start()
    iris.run('Mach einen neuen Ordner und erstelle ein Snake-Spiel in HTML5')
    made = iris.home / 'Desktop' / 'snake' / 'index.html'
    assert made.read_text(encoding='utf-8') == page + '\n', 'the content must arrive exactly as written'
    assert not any(c[0] in ('type', 'click') for c in iris.input.calls), 'nothing is typed and a line inside the file is not a command'
    assert 'User folders: Desktop =' in iris.prompts()[0] and '@file PATH' in iris.prompts()[0]


def test_existing_files_of_the_user_are_never_overwritten_but_own_files_can_be_corrected(iris, monkeypatch):
    monkeypatch.setenv('USERPROFILE', str(iris.home))
    (iris.home / 'Desktop').mkdir()
    mine = iris.home / 'Desktop' / 'wichtig.txt'
    mine.write_text('meins', encoding='utf-8')
    iris.plan('@file Desktop\\wichtig.txt\nüberschrieben\n@endfile\n@file Desktop\\neu.txt\nerste Fassung\n@endfile',
              '@file Desktop\\neu.txt\nzweite Fassung\n@endfile\n@done')
    iris.start()
    iris.run('schreib zwei Dateien')
    assert mine.read_text(encoding='utf-8') == 'meins'
    assert (iris.home / 'Desktop' / 'neu.txt').read_text(encoding='utf-8') == 'zweite Fassung\n'
    assert 'already exists and was not made by you' in iris.prompts()[1]


def test_files_cannot_be_written_outside_the_users_folders_or_into_settings(iris, monkeypatch):
    monkeypatch.setenv('USERPROFILE', str(iris.home))
    outside = iris.home.parent / 'ausserhalb.txt'
    iris.plan(f'@file {outside}\nx\n@endfile\n@file AppData\\Roaming\\x.txt\nx\n@endfile\n@file .ssh\\authorized_keys\nx\n@endfile\n@folder ..\\..\\weg',
              '@done')
    iris.start()
    iris.run('schreib woanders hin')
    assert not outside.exists() and not (iris.home / '.ssh').exists() and not (iris.home / 'Desktop' / 'AppData').exists()
    assert iris.prompts()[1].count("only inside the user's own folders") == 4


def test_file_without_end_marker_is_not_written_and_reported(iris, monkeypatch):
    monkeypatch.setenv('USERPROFILE', str(iris.home))
    iris.plan('@file Desktop\\halb.txt\nnur der Anfang', '@done')
    iris.start()
    iris.run('schreib eine Datei')
    assert not (iris.home / 'Desktop' / 'halb.txt').exists()
    assert 'the @endfile line is missing' in iris.prompts()[1]


def test_reasoning_effort_rises_when_the_agent_asks_to_think_or_a_task_runs_long(iris, monkeypatch):
    from iris import agents
    seen = []
    real = agents.AgentRun.__init__

    def spy(self, agent_id, prompt, model=None, image=None, workdir=None, cfg=None, on_line=None):
        seen.append((cfg or {}).get('direct_effort'))
        real(self, agent_id, prompt, model, image, workdir, cfg, on_line)

    monkeypatch.setattr(agents.AgentRun, '__init__', spy)
    iris.plan('@think', '@key a', '@key b', '@key c', '@done')
    iris.start(max_steps=6)
    iris.run('schwierige Aufgabe')
    assert seen == ['low', 'high', 'low', 'medium', 'medium'], seen


# ---- language and look --------------------------------------------------------------

def test_interface_is_english_by_default_and_german_can_be_chosen(iris):
    from iris import config, i18n
    assert config.DEFAULTS['ui_language'] == 'en' and config.DEFAULTS['language'] == 'en-US'
    iris.plan({'text': '@done', 'sleep': 1.5})
    app = iris.start(ui_language='en')
    assert i18n.language() == 'en'
    app.panel.set_mode('listening')
    assert app.panel.pill_text() == 'Listening'
    app.panel.set_mode('idle')
    app.panel.show_notice('Ich habe dich nicht verstanden.')
    assert app.panel.notice == 'I did not catch that.'
    app.panel.show_notice('Der Rechner zeigt 896.')
    assert app.panel.notice == 'Der Rechner zeigt 896.', "what the agent writes must pass through unchanged"
    window = app.open_settings()
    assert window.windowTitle() == 'Iris – Settings' and window.save_button.text() == 'Save'
    assert [window.nav.item(i).text() for i in range(window.nav.count())][:3] == ['General', 'Agents', 'Voice']
    labels = {box.text() for box in window.findChildren(QCheckBox)}
    assert {'Always show the cloud', 'Start Iris when I sign in', 'Iris remembers things across sessions'} <= labels
    german = dict(window.values(), ui_language='de')
    app.apply_settings(german)
    assert i18n.language() == 'de' and iris.saved()['ui_language'] == 'de'
    app.panel.set_mode('listening')
    assert app.panel.pill_text() == 'Ich höre zu'
    assert app.open_settings().save_button.text() == 'Speichern'


def test_every_interface_text_has_an_english_version(iris):
    """Open every window in English and make sure no German sentence is left."""
    import re
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel
    app = iris.start(ui_language='en')
    german = re.compile(r'[äöüÄÖÜß]|\b(und|oder|nicht|wird|für|mit|eine?|auf|ist|sind|kann|noch|keine?)\b')
    leftovers = []
    for window in (app.open_settings(), app.open_onboarding(), app.open_log()):
        found = [w.text() for w in window.findChildren(QLabel)] + [w.text() for w in window.findChildren(QAbstractButton)]
        for combo in window.findChildren(QComboBox):
            if combo is not getattr(window, 'mic', None) and combo is not getattr(window, 'model', None):
                found += [combo.itemText(i) for i in range(combo.count())]
        leftovers += [text for text in found if text and german.search(text)]
    assert leftovers == [], leftovers


def test_look_is_light_rose_by_default_and_can_switch_to_blue_and_pink(iris):
    from iris import config
    from iris.ui import theme
    assert config.DEFAULTS['theme'] == 'rose'
    app = iris.start()
    assert theme.NAME == 'rose' and theme.PINK == '#F697B9' and theme.PINK in theme.QSS
    app.apply_settings(dict(app.cfg, theme='blue'))
    assert theme.NAME == 'blue' and theme.PINK == '#3D9BFF' and '#FF5FA2' not in theme.QSS
    window = app.open_settings()
    app.apply_settings(dict(window.values(), theme='pink'))
    assert theme.NAME == 'pink' and theme.PINK == '#FF5FA2' and '#FF5FA2' in theme.QSS
    app.apply_settings(dict(window.values(), theme='blue'))
    assert theme.NAME == 'blue'


# ---- real pointer and keyboard ---------------------------------------------------

@pytest.mark.desktop
def test_real_pointer_and_keyboard_reach_another_window(iris, qt):
    """Iris clicks into a text field of a separate window, types with umlauts and presses its button."""
    target = QWidget()
    target.setWindowTitle('Iris Testziel')
    target.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    field, button = QLineEdit(), QPushButton('Absenden')
    clicks = []
    button.clicked.connect(lambda: clicks.append(field.text()))
    box = QVBoxLayout(target)
    box.addWidget(field)
    box.addWidget(button)
    target.setGeometry(260, 520, 420, 130)
    target.show()
    pump(300)

    shot = capture.grab(iris.home / 'probe.jpg')
    ratio = target.devicePixelRatioF()

    def picture(widget):
        centre = widget.mapToGlobal(widget.rect().center())
        return shot.to_picture(centre.x() * ratio, centre.y() * ratio)

    (fx, fy), (bx, by) = picture(field), picture(button)
    iris.plan(f'@status Fülle das Feld\n@click {fx:.0f},{fy:.0f}\n@type Grüezi äöü ß 123\n@click {bx:.0f},{by:.0f}', '@done')
    app = iris.start(input_backend=control.RealInput(), cursor_speed=6000)
    app.engine.watch = None        # this test is about injecting input; someone using the PC meanwhile must not pause it
    parked = control.cursor_pos()
    try:
        iris.run('Fülle das Formular aus', timeout=30)
        wait_until(lambda: clicks, 5, 'the button to be clicked by Iris')
        assert clicks == ['Grüezi äöü ß 123']
        wait_until(lambda: app.overlay.cursor is None, 3, 'the agent pointer to fly home when the task ends')
    finally:
        control.RealInput().move(*parked)
        target.close()


# ---- updates ----------------------------------------------------------------
NEW = {'version': '99.0.0', 'page': 'https://example/release', 'url': 'u', 'size': 3, 'sha256': 'a' * 64}


def test_update_is_announced_once_and_offered(iris, monkeypatch):
    from iris import updates
    monkeypatch.setattr(updates, 'REPO', 'someone/project')
    monkeypatch.setattr(updates, 'latest', lambda: dict(NEW))
    app = iris.start()
    app.check_updates()
    wait_until(lambda: app.update_info, what='the newer release to be noticed')
    assert '99.0.0' in app.panel.notice and 'Abzeichen' in app.panel.notice
    assert app.panel.update_version == '99.0.0' and not app.panel.badge_rect().isEmpty()      # stays on the cloud
    assert iris.saved()['update_seen'] == '99.0.0'
    app.panel.show_notice('')
    app.update_info = None
    app.check_updates()                                    # the daily check the next day: known, so no second notice
    wait_until(lambda: app.update_info, what='the second check')
    assert app.panel.notice == ''
    app.check_updates(manual=True)                         # asked for: answered again
    wait_until(lambda: '99.0.0' in app.panel.notice, what='the answer to a manual check')


def test_update_check_reports_nothing_new_and_failures_only_when_asked(iris, monkeypatch):
    from iris import updates
    monkeypatch.setattr(updates, 'REPO', 'someone/project')
    monkeypatch.setattr(updates, 'latest', lambda: dict(NEW, version=updates.__version__))
    app = iris.start()
    app.check_updates()
    pump(300)
    assert app.panel.notice == '' and app.update_info is None
    app.check_updates(manual=True)
    wait_until(lambda: 'neueste Version' in app.panel.notice and updates.__version__ in app.panel.notice, what='"latest version"')
    monkeypatch.setattr(updates, 'latest', lambda: None)
    app.check_updates(manual=True)
    wait_until(lambda: 'fehlgeschlagen' in app.panel.notice, what='the failure to be reported')


def test_update_check_can_be_switched_off(iris, monkeypatch):
    from iris import updates
    asked = []
    monkeypatch.setattr(updates, 'REPO', 'someone/project')
    monkeypatch.setattr(updates, 'latest', lambda: asked.append(1) or dict(NEW))
    app = iris.start(check_updates=False)
    assert not app._update_timer.isActive()
    app.check_updates()
    pump(300)
    assert asked == [] and app.update_info is None
    app.check_updates(manual=True)                         # asking by hand still works
    wait_until(lambda: app.update_info, what='the manual check')
    app.apply_settings(dict(app.cfg, check_updates=True))
    assert app._update_timer.isActive()


def test_update_installs_only_a_verified_download_and_then_quits(iris, monkeypatch, tmp_path):
    from iris import app as app_module, updates
    started, quits, opened = [], [], []
    monkeypatch.setattr(updates, 'REPO', 'someone/project')
    monkeypatch.setattr(updates, 'install', started.append)
    monkeypatch.setattr(app_module.QDesktopServices, 'openUrl', lambda url: opened.append(url.toString()))
    app = iris.start()
    monkeypatch.setattr(app, 'quit', lambda: quits.append(1))
    app.install_update()                                   # nothing known: nothing happens
    app.update_info = dict(NEW)
    app.install_update()                                   # run from source: there is no program to replace
    assert opened == ['https://example/release'] and started == []

    monkeypatch.setattr(updates, 'can_install', lambda: True)

    def refused(info, folder):
        raise ValueError('Die Prüfsumme der heruntergeladenen Datei stimmt nicht.')
    monkeypatch.setattr(updates, 'download', refused)
    app.install_update()
    wait_until(lambda: 'Update nicht installiert' in app.panel.notice, what='the refusal')
    assert 'Prüfsumme' in app.panel.notice and started == [] and quits == []

    setup = tmp_path / 'setup.exe'
    monkeypatch.setattr(updates, 'download', lambda info, folder: setup)
    app.install_update()
    wait_until(lambda: quits, what='the hand-over to the setup')
    assert started == [str(setup)] and quits == [1]


def test_update_badge_on_the_cloud_is_shown_while_an_update_waits_and_starts_it(iris, monkeypatch):
    from iris import app as app_module
    monkeypatch.setattr(app_module.QDesktopServices, 'openUrl', lambda url: None)     # run from source, a click opens the page
    app = iris.start()
    clicked, opened = [], []
    app.panel.update_clicked.connect(lambda: clicked.append(1))
    app.panel.cloud_clicked.disconnect()
    app.panel.cloud_clicked.connect(lambda: opened.append(1))
    assert app.panel.badge_rect().isEmpty()                              # nothing waiting: no badge
    app.update_info = dict(NEW)
    app._sync_update_actions()
    badge = app.panel.badge_rect()
    assert not badge.isEmpty() and app.panel.mask().contains(badge.center().toPoint())     # inside the clickable shape
    QTest.mouseClick(app.panel, Qt.MouseButton.LeftButton, pos=badge.center().toPoint())
    pump(40)
    assert clicked == [1] and opened == []                               # the badge, not the cloud under it
    QTest.mouseClick(app.panel, Qt.MouseButton.LeftButton, pos=app.panel.cloud_rect().center().toPoint())
    pump(40)
    assert opened == [1] and clicked == [1]
    app.update_info = None
    app._sync_update_actions()
    assert app.panel.badge_rect().isEmpty()
