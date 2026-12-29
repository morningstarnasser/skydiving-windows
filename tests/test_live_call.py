"""Live voice call, end to end against a stand-in speech server on localhost.

The server speaks the realtime protocol events Iris relies on; everything else is the real app:
real WebSocket, real working loop with the scripted agent, recorded pointer and keyboard.
"""
import base64, json

import numpy as np
import pytest
from PySide6.QtCore import QObject
from PySide6.QtNetwork import QHostAddress
from PySide6.QtWebSockets import QWebSocketServer

from conftest import pump, wait_until
from iris import realtime


class SpeechServer(QObject):
    """Accepts one call, records what Iris sends and lets the test send events."""

    def __init__(self):
        super().__init__()
        self.server = QWebSocketServer('iris-test', QWebSocketServer.SslMode.NonSecureMode)
        assert self.server.listen(QHostAddress.SpecialAddress.LocalHost, 0)
        self.server.newConnection.connect(self._accept)
        self.socket, self.received = None, []

    @property
    def url(self):
        return f'ws://127.0.0.1:{self.server.serverPort()}'

    def _accept(self):
        self.socket = self.server.nextPendingConnection()
        self.socket.textMessageReceived.connect(self._on_text)
        self.send({'type': 'session.created', 'session': {}})

    def _on_text(self, raw):
        event = json.loads(raw)
        self.received.append(event)
        if event['type'] == 'session.update':
            self.send({'type': 'session.updated', 'session': event['session']})

    def send(self, event):
        self.socket.sendTextMessage(json.dumps(event))

    def of(self, kind):
        return [e for e in self.received if e['type'] == kind]

    def say(self, text, seconds=1.0):
        self.send({'type': 'response.created'})
        self.send({'type': 'response.output_audio_transcript.delta', 'delta': text})
        pcm = (np.ones(int(realtime.RATE * seconds), dtype='<i2') * 3000).tobytes()
        self.send({'type': 'response.output_audio.delta', 'delta': base64.b64encode(pcm).decode()})

    def call_tool(self, name, arguments, call_id='call_1'):
        self.send({'type': 'response.function_call_arguments.done', 'name': name, 'call_id': call_id,
                   'arguments': json.dumps(arguments)})
        self.send({'type': 'response.done', 'response': {'status': 'completed'}})

    def close(self):
        self.server.close()


class FakePlayer:
    """Stands in for the loudspeaker: keeps what would be played."""

    def __init__(self):
        self.queued, self.cleared, self.level = b'', 0, 0.2

    def start(self):
        pass

    def play(self, pcm):
        self.queued += pcm

    def clear(self):
        self.queued, self.cleared = b'', self.cleared + 1

    @property
    def playing(self):
        return bool(self.queued)

    def stop(self):
        self.queued = b''


@pytest.fixture
def call(iris):
    server, player = SpeechServer(), FakePlayer()
    app = iris.start(voice_mode='live', live_warmup_ms=0,
                     call_factory=lambda: realtime.LiveCall(iris.app.cfg, url=server.url, headers={}, player=player))
    app.toggle_voice()
    wait_until(lambda: server.of('session.update') and app.call._ready, 5, 'session setup')
    yield iris, app, server, player
    server.close()


def loud(seconds=0.1, amplitude=9000):
    return (np.random.default_rng(3).standard_normal(int(realtime.RATE * seconds)) * amplitude).astype('<i2').tobytes()


def test_call_starts_listening_and_announces_its_tools(call):
    iris, app, server, _player = call
    session = server.of('session.update')[0]['session']
    assert {t['name'] for t in session['tools']} == {'screen', 'act', 'vault', 'vault_note', 'remember', 'stop', 'pause', 'resume', 'pace', 'ignore', 'hang_up'}
    assert session['audio']['input']['turn_detection']['interrupt_response'] is True
    assert session['audio']['input']['turn_detection']['type'] == 'semantic_vad'
    assert session['audio']['input']['format']['rate'] == 24000 and 'Iris' in session['instructions']
    wait_until(lambda: app.panel.mode == 'listening', 5, 'listening pill')
    assert app.panel.pill_text() == 'Ich höre zu' and app.call.active


def test_microphone_audio_is_streamed_to_the_model(call):
    _iris, app, server, _player = call
    wait_until(lambda: app.panel.mode == 'listening', 5, 'session ready')
    block = loud()
    app.call.hear(block)
    wait_until(lambda: server.of('input_audio_buffer.append'), 5, 'audio to arrive')
    assert base64.b64decode(server.of('input_audio_buffer.append')[0]['audio']) == block


def test_speech_before_the_model_is_ready_is_kept_and_delivered_in_order(iris):
    """The user may talk the moment Iris opens. The real model drops the start of early audio, so Iris holds it back."""
    server = SpeechServer()
    confirm = server._on_text
    server._on_text = lambda raw: server.received.append(json.loads(raw))        # set-up not confirmed yet
    server.socket_ready = False
    app = iris.start(voice_mode='live', live_warmup_ms=150,
                     call_factory=lambda: realtime.LiveCall(iris.app.cfg, url=server.url, headers={}))
    app.toggle_voice()
    assert app.panel.pill_text() == 'Ich höre zu', 'listening is shown at once'
    wait_until(lambda: server.of('session.update'), 5, 'session setup')
    early = [loud(amplitude=a) for a in (3000, 6000, 9000)]
    for block in early:
        app.call.hear(block)
    pump(150)
    assert server.of('input_audio_buffer.append') == [], 'nothing may be sent before the model is ready'
    server.send({'type': 'session.updated', 'session': {}})
    wait_until(lambda: len(server.of('input_audio_buffer.append')) == 3, 5, 'held audio')
    assert [base64.b64decode(e['audio']) for e in server.of('input_audio_buffer.append')] == early
    server.close()


def test_reply_is_played_and_shown_and_talking_over_it_silences_it_at_once(call):
    _iris, app, server, player = call
    server.say('Gern, ich erzähle dir eine lange Geschichte.', seconds=5)
    wait_until(lambda: player.playing and app.panel.notice.startswith('Gern'), 5, 'reply')
    assert app.panel.pill_text() == 'Iris spricht'
    server.send({'type': 'input_audio_buffer.speech_started'})         # the user starts talking over her
    wait_until(lambda: not player.playing, 2, 'playback to stop')
    assert player.cleared == 1 and app.panel.pill_text() == 'Ich höre zu'
    assert any(kind == 'hinweis' and 'unterbrochen' in text for _ts, _task, kind, text in app.store.logs())


def test_own_voice_from_the_loudspeaker_does_not_interrupt_but_the_user_does(call):
    _iris, app, server, player = call
    wait_until(lambda: app.panel.mode == 'listening', 5, 'session ready')
    server.say('Ich rede gerade.', seconds=5)
    wait_until(lambda: player.playing, 5, 'playback')
    quiet_echo = loud(amplitude=600)                                    # her own voice, picked up faintly
    app.call.hear(quiet_echo)
    app.call.hear(loud(amplitude=9000))                                 # the user, close to the microphone
    wait_until(lambda: len(server.of('input_audio_buffer.append')) == 2, 5, 'two blocks')
    first, second = (base64.b64decode(e['audio']) for e in server.of('input_audio_buffer.append'))
    assert first == b'\0' * len(quiet_echo), 'echo must be sent as silence'
    assert second != b'\0' * len(second), 'the user must get through'


def test_screen_tool_runs_the_working_loop_and_reports_back(call):
    iris, app, server, _player = call
    iris.plan('@click 100,50\n@type Hallo', 'Das Feld ist ausgefüllt.\n@done')
    server.call_tool('screen', {'task': 'Schreibe Hallo in das Feld'})
    wait_until(lambda: server.of('conversation.item.create'), 20, 'tool result')
    item = server.of('conversation.item.create')[0]['item']
    assert item == {'type': 'function_call_output', 'call_id': 'call_1', 'output': 'Dem Nutzer bereits angezeigt: Das Feld ist ausgefüllt.'}
    assert app.panel.notice == 'Das Feld ist ausgefüllt.', 'the answer is shown directly'
    pump(200)
    assert server.of('response.create') == [], 'no second round through the speech model'
    assert ('type', 'Hallo') in iris.input.calls and 'Schreibe Hallo in das Feld' in iris.prompts()[0]
    wait_until(lambda: app.panel.mode == 'listening', 5, 'back to listening')
    assert app.call.active, 'the call goes on after a task'


def test_finished_task_without_information_reports_only_ok(call):
    """Nothing to tell the user: the speech model gets a bare ok, so it has nothing to announce."""
    iris, _app, server, _player = call
    iris.plan('@key enter\n@done')
    server.call_tool('screen', {'task': 'Drücke Enter im Dialog'})
    wait_until(lambda: server.of('conversation.item.create'), 20, 'tool result')
    assert server.of('conversation.item.create')[0]['item']['output'] == 'ok'
    pump(200)
    assert server.of('response.create') == [], 'no reply may be requested: Iris stays silent after a finished task'


def test_text_reply_appears_on_screen_without_any_audio(call):
    _iris, app, server, player = call
    server.send({'type': 'response.created'})
    for piece in ('Es ist ', '12:44 Uhr.'):
        server.send({'type': 'response.output_text.delta', 'delta': piece})
    server.send({'type': 'response.done', 'response': {'status': 'completed'}})
    wait_until(lambda: app.panel.notice == 'Es ist 12:44 Uhr.', 5, 'text reply')
    assert not player.playing and app.panel.pill_text() == 'Ich höre zu'


def test_session_knows_the_programs_on_this_pc_so_spoken_names_are_matched(call):
    _iris, _app, server, _player = call
    session = server.of('session.update')[0]['session']
    assert 'Programme auf diesem PC: Brave, Claude, Orca, Visual Studio Code.' in session['instructions']
    assert 'prompt' not in session['audio']['input']['transcription'], 'the transcriber repeated its hint as words of the user'
    assert '@close' in next(t for t in session['tools'] if t['name'] == 'act')['description']
    screen = next(t for t in session['tools'] if t['name'] == 'screen')
    assert 'Wort für Wort' in screen['parameters']['properties']['task']['description'], 'a shortened relay loses what the user asked for'


def test_session_asks_for_text_replies_by_default_and_speech_when_enabled(iris):
    server = SpeechServer()
    app = iris.start(voice_mode='live', call_factory=lambda: realtime.LiveCall(iris.app.cfg, url=server.url, headers={}))
    app.toggle_voice()
    wait_until(lambda: server.of('session.update'), 5, 'session setup')
    session = server.of('session.update')[0]['session']
    assert session['output_modalities'] == ['text']
    assert 'GAR NICHTS' in session['instructions'] and 'nicht an dich gerichtet' in session['instructions']
    app.end_call()
    app.cfg['live_speech'] = True
    app.toggle_voice()
    wait_until(lambda: len(server.of('session.update')) == 2, 5, 'second session')
    assert server.of('session.update')[1]['session']['output_modalities'] == ['audio']
    server.close()


def test_shortcut_starts_a_listening_session_and_the_same_shortcut_ends_it(iris, monkeypatch):
    from conftest import OPEN_KEY
    from iris import control
    server = SpeechServer()
    monkeypatch.setattr(realtime, 'available', lambda: True)
    app = iris.start(voice_mode='live', call_factory=lambda: realtime.LiveCall(iris.app.cfg, url=server.url, headers={}))
    control.RealInput().key(OPEN_KEY)
    wait_until(lambda: app.panel.is_open and app.call and server.of('session.update'), 5, 'session via shortcut')
    wait_until(lambda: app.panel.mode == 'listening', 5, 'listening')
    control.RealInput().key(OPEN_KEY)
    wait_until(lambda: app.call is None and not app.panel.is_open and app.panel.mode == 'idle', 5, 'session end via shortcut')
    server.close()


def test_escape_hides_the_composer_but_keeps_listening(call):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    _iris, app, _server, _player = call
    app.panel.open_composer()
    wait_until(app.panel.editor.hasFocus, 5, 'editor focus')
    QTest.keyClick(app.panel.editor, Qt.Key.Key_Escape)
    wait_until(lambda: not app.panel.is_open, 5, 'composer to close')
    assert app.call and app.call.active and app.panel.mode == 'listening'


def test_microphone_button_mutes_and_unmutes_during_a_session(call):
    _iris, app, server, _player = call
    wait_until(lambda: app.panel.mode == 'listening', 5, 'session ready')
    app.toggle_voice()
    assert app.call.muted and app.panel.pill_text() == 'Stumm'
    block = loud()
    app.call.hear(block)
    wait_until(lambda: server.of('input_audio_buffer.append'), 5, 'audio block')
    assert base64.b64decode(server.of('input_audio_buffer.append')[0]['audio']) == b'\0' * len(block), 'muted audio must be silence'
    app.toggle_voice()
    assert not app.call.muted and app.panel.pill_text() == 'Ich höre zu'


def test_act_tool_presses_keys_immediately_without_the_agent(call):
    iris, app, server, _player = call
    server.call_tool('act', {'commands': '@key left\n@key down\n@note red 80: Hallo'})
    wait_until(lambda: server.of('conversation.item.create'), 5, 'tool result')
    assert [c for c in iris.input.calls if c[0] == 'key'] == [('key', 'left', 1), ('key', 'down', 1)]
    assert iris.prompts() == [], 'no agent turn for plain keys'
    note = app.overlay.shapes[-1]
    assert note['shape'] == 'note' and note['text'] == 'Hallo' and note['size'] == 80 and note['color'] == '#FF4D5E'
    output = server.of('conversation.item.create')[0]['item']['output']
    assert '@key left -> ok' in output and '@note red 80: Hallo -> ok' in output
    pump(200)
    assert server.of('response.create') == [], 'plain successes need no reply'


def test_act_tool_refuses_clicks_and_points_to_the_screen_tool(call):
    iris, _app, server, _player = call
    server.call_tool('act', {'commands': '@click 10,20'})
    wait_until(lambda: server.of('conversation.item.create'), 5, 'tool result')
    assert iris.input.calls == [] and 'screen tool' in server.of('conversation.item.create')[0]['item']['output']


def test_words_that_accompany_an_action_are_not_shown(call):
    """'I'll do that now' next to a tool call is an announcement, not information."""
    iris, app, server, _player = call
    iris.plan('@key enter\n@done')
    server.send({'type': 'response.created'})
    server.send({'type': 'response.output_text.delta', 'delta': 'Ich erledige das jetzt direkt.'})
    server.call_tool('screen', {'task': 'Drücke Enter'})
    wait_until(lambda: server.of('conversation.item.create'), 20, 'tool result')
    pump(200)
    assert app.panel.notice == ''


def test_room_talk_is_ignored_without_any_reply(call):
    _iris, app, server, _player = call
    server.send({'type': 'response.created'})
    server.call_tool('ignore', {})
    wait_until(lambda: server.of('conversation.item.create'), 5, 'tool result')
    pump(200)
    assert server.of('response.create') == [] and app.panel.notice == '' and app.store.tasks() == []


def test_stop_tool_stops_the_running_task_while_the_call_goes_on(call):
    iris, app, server, _player = call
    iris.plan({'text': '@done', 'sleep': 60})
    server.call_tool('screen', {'task': 'dauert lange'}, 'call_long')
    wait_until(lambda: app.engine.busy and (iris.box / 'meta_1.json').exists(), 10, 'task to run')
    server.call_tool('stop', {}, 'call_stop')
    wait_until(lambda: not app.engine.busy, 8, 'task to stop')
    # the stopped task reports back through a queued signal: wait for both results, not just for the engine
    wait_until(lambda: len(server.of('conversation.item.create')) == 2, 5, 'both tool results')
    outputs = {e['item']['call_id']: e['item']['output'] for e in server.of('conversation.item.create')}
    assert outputs['call_stop'] == 'gestoppt' and outputs['call_long'].startswith('gestoppt')
    assert app.call and app.call.active


def test_typing_during_a_call_reaches_the_speech_model(call):
    _iris, app, server, _player = call
    app.submit('Mach das Fenster zu')
    wait_until(lambda: server.of('conversation.item.create'), 5, 'typed message')
    content = server.of('conversation.item.create')[0]['item']['content']
    assert content == [{'type': 'input_text', 'text': 'Mach das Fenster zu'}] and app.store.tasks() == []


def test_hang_up_tool_ends_the_call(call):
    _iris, app, server, _player = call
    server.call_tool('hang_up', {})
    wait_until(lambda: app.call is None, 5, 'call to end')
    assert app.panel.mode == 'idle'


def test_stop_button_hangs_up(call):
    _iris, app, _server, _player = call
    app.stop()
    wait_until(lambda: app.call is None and app.panel.mode == 'idle', 5, 'call to end')


def test_expired_sign_in_ends_the_call_with_a_clear_message(call):
    _iris, app, server, _player = call
    server.send({'type': 'error', 'error': {'code': 'token_expired', 'message': 'expired'}})
    wait_until(lambda: app.call is None, 5, 'call to end')
    assert 'OPENAI_API_KEY' in app.panel.notice


def test_refused_session_setup_ends_the_call_instead_of_running_without_tools(call):
    _iris, app, server, _player = call
    server.send({'type': 'error', 'error': {'code': 'string_above_max_length', 'param': 'session.audio.input.transcription.prompt',
                                            'message': 'string too long'}})
    wait_until(lambda: app.call is None, 5, 'call to end')
    assert 'string too long' in app.panel.notice


def test_without_sign_in_iris_falls_back_to_dictation(iris, monkeypatch):
    def refuse():
        raise PermissionError(realtime.LOGIN_HINT)
    monkeypatch.setattr(realtime, 'api_headers', refuse)
    app = iris.start(voice_mode='live', call_factory=lambda: realtime.LiveCall(iris.app.cfg))
    started = []
    monkeypatch.setattr(app.recorder, 'start', lambda *a, **k: started.append(1) or False)
    app.toggle_voice()
    pump(100)
    assert app.call is None and started == [1] and 'OPENAI_API_KEY' in app.panel.notice


def test_vault_tool_looks_up_notes_and_remember_tool_stores_silently(call):
    iris, app, server, _player = call
    notes = iris.home / 'vault'
    (notes / 'projekte').mkdir(parents=True)
    (notes / 'projekte' / 'atlas.md').write_text('# Atlas\nAtlas ist die Immobilien-App. Release geplant im Februar.', encoding='utf-8')
    app.vault.folder = notes
    server.call_tool('vault', {'query': 'Wann ist der Atlas Release?'}, 'call_vault')
    wait_until(lambda: server.of('conversation.item.create'), 5, 'vault result')
    output = server.of('conversation.item.create')[0]['item']['output']
    assert 'projekte/atlas.md' in output and 'Februar' in output and server.of('response.create')
    server.call_tool('remember', {'text': 'Alex nutzt Chrome'}, 'call_mem')
    wait_until(lambda: len(server.of('conversation.item.create')) == 2, 5, 'remember result')
    pump(150)
    assert app.store.memory() == ['Alex nutzt Chrome'] and len(server.of('response.create')) == 1, 'remembering needs no reply'
    server.call_tool('vault_note', {'title': 'Idee', 'text': 'Iris soll auch Excel können.'}, 'call_note')
    wait_until(lambda: (notes / 'iris').is_dir() and list((notes / 'iris').glob('*-Idee.md')), 5, 'note file')


def test_question_stays_until_the_user_reacts_and_information_leaves_when_iris_moves_on(call):
    iris, app, server, _player = call

    def write(text):
        server.send({'type': 'response.created'})
        server.send({'type': 'response.output_text.delta', 'delta': text})
        server.send({'type': 'response.done', 'response': {'status': 'completed'}})

    write('Welches Chrome-Profil soll ich verwenden?')
    wait_until(lambda: app.panel.notice.endswith('?'), 5, 'question')
    assert not app.panel._notice_timer.isActive(), 'a question must not time out by itself'
    server.send({'type': 'conversation.item.input_audio_transcription.completed', 'transcript': 'Das private.'})
    wait_until(lambda: app.panel.notice == '', 5, 'question to disappear after the answer')

    write('Es ist 12:44 Uhr.')
    wait_until(lambda: app.panel.notice == 'Es ist 12:44 Uhr.', 5, 'information')
    assert app.panel._notice_timer.isActive(), 'plain information leaves by itself'
    server.send({'type': 'conversation.item.input_audio_transcription.completed', 'transcript': 'Aha.'})
    pump(150)
    assert app.panel.notice == 'Es ist 12:44 Uhr.', 'information is not removed just because someone spoke'
    iris.plan('@key enter\n@done')
    server.call_tool('screen', {'task': 'Drücke Enter'})
    wait_until(lambda: app.panel.notice == '', 5, 'information to leave when the next action starts')
    wait_until(lambda: server.of('conversation.item.create') and not app.engine.busy, 10, 'screen tool finished')
    assert ('key', 'enter', 1) in iris.input.calls


def test_speaking_while_iris_works_corrects_the_running_task_instead_of_queueing(call):
    iris, app, server, _player = call
    iris.plan({'text': '@type Rot\n@done', 'sleep': 6}, 'Blau steht da.\n@done')
    server.call_tool('screen', {'task': 'Schreibe eine Farbe'}, 'call_first')
    wait_until(lambda: app.engine.busy and (iris.box / 'meta_1.json').exists(), 10, 'task to run')
    server.call_tool('screen', {'task': 'nimm lieber Blau'}, 'call_change')
    wait_until(lambda: any(e['item']['call_id'] == 'call_change' for e in server.of('conversation.item.create')), 5, 'change accepted')
    wait_until(lambda: any(e['item']['call_id'] == 'call_first' for e in server.of('conversation.item.create')), 15, 'task result')
    outputs = {e['item']['call_id']: e['item']['output'] for e in server.of('conversation.item.create')}
    assert 'übernommen' in outputs['call_change'] and outputs['call_first'].endswith('Blau steht da.')
    assert len(app.store.tasks()) == 1 and 'nimm lieber Blau' in iris.prompts()[1]


def test_saying_wait_and_continue_holds_and_releases_the_running_task(call):
    iris, app, server, _player = call
    iris.plan('@type eins\n@sleep 500\n@type zwei\n@done')
    server.call_tool('screen', {'task': 'tippe zwei Wörter', 'title': 'Wörter tippen'}, 'call_task')
    wait_until(lambda: ('type', 'eins') in iris.input.calls, 10, 'first word')
    assert app.panel.pill_text() == 'Wörter tippen'
    server.call_tool('pause', {}, 'call_wait')
    wait_until(lambda: 'Angehalten' in app.panel.pill_text(), 3, 'held')
    pump(900)
    assert ('type', 'zwei') not in iris.input.calls
    server.call_tool('resume', {}, 'call_go')
    wait_until(lambda: ('type', 'zwei') in iris.input.calls and not app.engine.busy, 8, 'second word after resume')
    outputs = {e['item']['call_id']: e['item']['output'] for e in server.of('conversation.item.create')}
    assert outputs['call_wait'] == 'angehalten' and outputs['call_go'] == 'läuft weiter'
    server.call_tool('pace', {'speed': 'schnell'}, 'call_pace')
    wait_until(lambda: app.cfg['cursor_speed'] == 30000, 3, 'faster pace')


def test_users_own_words_reach_the_working_loop_and_outrank_what_the_speech_model_made_of_them(call):
    """Seen in real use: "play the first song" on an open YouTube page became "open YouTube in a new tab ..."."""
    iris, app, server, _player = call
    iris.plan('@click 100,50\n@done')
    server.send({'type': 'conversation.item.input_audio_transcription.completed', 'transcript': 'Das erste Lied laufen lassen.'})
    wait_until(lambda: app._spoken, 5, 'transcript')
    server.call_tool('screen', {'task': 'Im aktiven Chrome-Fenster YouTube in einem neuen Tab öffnen und das erste Lied abspielen.',
                                'title': 'Erstes Lied abspielen'})
    wait_until(lambda: server.of('conversation.item.create'), 20, 'tool result')
    prompt = iris.prompts()[0]
    assert 'word for word' in prompt and '"Das erste Lied laufen lassen."' in prompt
    assert prompt.index('Das erste Lied laufen lassen.') < prompt.index('neuen Tab öffnen'), "the user's words come first"
    assert 'CANNOT see the screen' in prompt and 'Ignore every such addition' in prompt and 'LOOK FIRST' in prompt
    session = server.of('session.update')[0]['session']
    described = next(tool['description'] for tool in session['tools'] if tool['name'] == 'screen')
    assert 'unverändert' in described and 'kein „neuer Tab“' in described


@pytest.mark.parametrize('via_tray', [False, True])
def test_close_button_and_tray_end_session(call, via_tray):
    _iris, app, _server, _player = call
    session = app.call
    app.panel.open_composer()
    wait_until(app.panel.close_button.isVisible)
    if via_tray:
        menu = app.create_tray_menu()
        (stop,) = [action for action in menu.actions() if action.isVisible()]
        stop.trigger()
    else:
        app.panel.close_button.click()
    assert not session.active and app.call is None
    assert not app.panel.isVisible() and not app.panel.is_open and app.panel.close_button.isHidden()
