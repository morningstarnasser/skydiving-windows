"""Live call against the real speech model, spoken by the Windows voice: python tests/live_call_selftest.py

The sentences are synthesized and fed into the call as if they came from the microphone. Everything
else is real: the realtime speech model, its voice through the loudspeakers, the working loop on the
real screen, real pointer and keyboard in a test window. Uses a throw-away IRIS_HOME.
"""
import json, os, pathlib, sys, tempfile, threading, time, wave

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
ACOUSTIC = '--acoustic' in sys.argv       # real loudspeakers and the real microphone instead of injected audio
MIC = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--mic=')), '')
home = pathlib.Path(tempfile.mkdtemp(prefix='iris-call-'))
os.environ['IRIS_HOME'] = str(home)
(home / 'config.json').write_text(json.dumps({'onboarded': True, 'speak': False, 'cues': False, 'hotkey': 'ctrl+alt+shift+f9',
                                              'stop_hotkey': 'ctrl+alt+shift+f10', 'max_steps': 6}), encoding='utf-8')

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget
from iris import control, realtime, voice
from iris.app import IrisApp


def speech(text):
    import win32com.client
    path = home / 'satz.wav'
    stream, fmt = win32com.client.Dispatch('SAPI.SpFileStream'), win32com.client.Dispatch('SAPI.SpAudioFormat')
    fmt.Type = 26                                   # 24 kHz, 16 bit, mono
    stream.Format = fmt
    stream.Open(str(path), 3)
    voice = win32com.client.Dispatch('SAPI.SpVoice')
    voice.AudioOutputStream = stream
    voice.Speak(text)
    stream.Close()
    with wave.open(str(path)) as w:
        return w.readframes(w.getnframes())


class Room:
    """Feeds 100 ms blocks into the call in real time: silence, or a sentence when one is queued."""

    def __init__(self, app):
        self.app, self.pending, self.next_at, self.spoke_until = app, b'', time.time(), 0.0

    def say(self, text):
        self.started = time.time()
        if ACOUSTIC:                                  # out loud through the loudspeakers, heard by the real microphone
            self.spoke_until = 0.0

            def aloud():
                import pythoncom, win32com.client
                pythoncom.CoInitialize()
                win32com.client.Dispatch('SAPI.SpVoice').Speak(text)
                self.spoke_until = time.time()

            threading.Thread(target=aloud, daemon=True).start()
            while not self.spoke_until:
                self.tick()
            return
        self.pending = speech(text)

    def tick(self):
        QApplication.processEvents()
        while not ACOUSTIC and time.time() >= self.next_at and self.app.call:
            block, self.pending = self.pending[:4800], self.pending[4800:]
            if block and not self.pending:
                self.spoke_until = time.time()
            self.app.call.hear(block + b'\0' * (4800 - len(block)))
            self.next_at += 0.1
        time.sleep(0.005)

    def wait(self, condition, timeout):
        end = time.time() + timeout
        while time.time() < end:
            self.tick()
            if condition():
                return True
        return False


def main():
    qt = QApplication(sys.argv)
    target = QWidget()
    target.setWindowTitle('Iris Sprachtest')
    target.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    field, button, clicks = QLineEdit(), QPushButton('Absenden'), []
    field.setPlaceholderText('Textfeld')
    button.clicked.connect(lambda: clicks.append(field.text()))
    box = QVBoxLayout(target)
    box.addWidget(QLabel('Testformular'))
    box.addWidget(field)
    box.addWidget(button)
    target.setGeometry(300, 520, 460, 170)
    target.show()

    spoken = '--speech' in sys.argv
    player = realtime.Player() if spoken else None
    app = IrisApp(qt, control.RealInput(), tray=False, onboarding=False,
                  call_factory=lambda: realtime.LiveCall(
                      app.cfg, player=player,
                      microphone=realtime.Microphone(voice._device_index(MIC)) if ACOUSTIC else None))
    app.cfg['live_speech'] = spoken
    heard, said, tools, cuts, results = [], [], [], [], {}
    parked = control.cursor_pos()
    app.toggle_voice()
    app.call.heard.connect(heard.append)
    app.call.said.connect(lambda text: said.append((time.time(), text)))
    app.engine.said.connect(lambda text: said.append((time.time(), text)))      # answers of the working loop are shown directly
    app.call.tool_called.connect(lambda name, args, _id: tools.append((time.time(), name, args)))
    app.call.interrupted.connect(lambda: cuts.append(time.time()))
    room = Room(app)
    ok = room.wait(lambda: app.panel.mode == 'listening', 10)
    print('Verbunden:', ok, '| Modell:', app.cfg['live_model'], '| Antworten:', 'gesprochen' if spoken else 'als Text auf dem Bildschirm')
    lead = float(next((a.split('=')[1] for a in sys.argv if a.startswith('--lead=')), 2.0))
    room.wait(lambda: False, lead)                       # time between opening Iris and the first word

    def settle(seconds=2.5):
        room.wait(lambda: not app.engine.busy and not (player and player.playing), 25)
        room.wait(lambda: False, seconds)

    def replies_since(moment):
        return [text for t, text in said if t > moment and text.strip()]

    def verdict(name, passed, detail):
        results[name] = bool(passed)
        print(f"{name}: {'BESTANDEN' if passed else 'NICHT BESTANDEN'}  {detail}")

    # 1 ---- a task on the screen; afterwards she must stay silent
    room.say('Schreibe Hallo Welt in das Textfeld und klicke dann auf Absenden.')
    done = room.wait(lambda: bool(clicks), 45)
    took = time.time() - room.spoke_until
    settle()
    quiet = replies_since(room.started)
    verdict('1 Aufgabe erledigen', done and 'hallo welt' in clicks[-1].lower(), f"Feld={field.text()!r}  Satzende -> abgesendet {took:.1f}s")
    verdict('1b danach still', not quiet, f"Antworten danach: {quiet[-1:]}")

    # 2 ---- a question: the answer is the information, shown as text
    room.say('Wie spät ist es gerade laut der Taskleiste?')
    import re
    answered = room.wait(lambda: any(re.search(r'\d{1,2}[:.]\d{2}', t) for t in replies_since(room.started)), 30)
    verdict('2 Frage beantworten', answered, f"Antwort={replies_since(room.started)[-1:]}  nach {time.time() - room.spoke_until:.1f}s")
    settle()

    # 3 ---- an immediate action, silent
    room.say('Schreibe gross in Rot auf den Bildschirm: Hallo Alex.')
    noted = room.wait(lambda: any(sh['shape'] == 'note' for sh in app.overlay.shapes), 20)
    note = next((sh for sh in app.overlay.shapes if sh['shape'] == 'note'), {})
    took = time.time() - room.spoke_until
    settle()
    verdict('3 Sofortaktion', noted and 'alex' in note.get('text', '').lower(), f"Notiz={note.get('text')!r} Farbe={note.get('color')}  nach {took:.1f}s  still danach: {not replies_since(room.started)}")

    if '--short' in sys.argv:
        app.end_call()
        room.wait(lambda: app.call is None, 5)
        control.RealInput().move(*parked)
        app.shutdown()
        target.close()
        print('ERGEBNIS:', 'BESTANDEN' if all(results.values()) else 'NICHT BESTANDEN', results)
        return 0 if all(results.values()) else 1

    # 4 ---- talk in the room that is not meant for her
    before_tools = len(tools)
    room.say('Ich glaube, morgen regnet es schon wieder, das hat meine Nachbarin vorhin erzählt.')
    room.wait(lambda: False, 9)
    reacted = replies_since(room.started) or tools[before_tools:]
    verdict('4 Raumgespräch ignorieren', not reacted, f"Reaktion: {[t for t in replies_since(room.started)][-1:] or [n for _t, n, _a in tools[before_tools:]] or 'keine'}")
    settle(1)

    # 5 ---- stopping her in the middle of a task
    field.clear()
    room.say('Kreise auf dem Bildschirm nacheinander zwölf verschiedene Symbole ein und warte nach jedem Kreis zwei Sekunden.')
    running = room.wait(lambda: app.engine.busy, 25)
    room.wait(lambda: sum(sh['shape'] == 'circle' for sh in app.overlay.shapes) >= 2 or not app.engine.busy, 30)
    mid, was_busy = sum(sh['shape'] == 'circle' for sh in app.overlay.shapes), app.engine.busy
    room.say('Stopp!')
    stop_from = time.time()
    stopped = room.wait(lambda: not app.engine.busy, 15)
    stop_took = time.time() - stop_from
    room.wait(lambda: False, 2)
    circles = sum(sh['shape'] == 'circle' for sh in app.overlay.shapes)
    verdict('5 mitten in der Aufgabe stoppen', running and was_busy and stopped and circles < 12,
            f"lief={was_busy}  Kreise beim Einwurf={mid}  gestoppt nach {stop_took:.1f}s ab Beginn von „Stopp“  Kreise am Ende={circles} von 12")
    settle(1)

    if spoken:                                             # 6 ---- cutting her off while she talks
        room.say('Erzähle mir bitte eine lange Geschichte über einen Drachen.')
        room.wait(lambda: player.playing and room.spoke_until > room.started, 20)
        room.wait(lambda: False, 2.0)
        was_playing, cut_from = player.playing, time.time()
        room.say('Stopp, danke, das reicht.')
        silenced = room.wait(lambda: not player.playing, 8)
        verdict('6 ins Wort fallen', was_playing and silenced and bool(cuts), f"still nach {time.time() - cut_from:.2f}s ab Beginn des Einwurfs")
        settle(2)

    # 7 ---- hanging up by voice
    room.say('Danke Iris, leg bitte auf.')
    ended = room.wait(lambda: app.call is None, 20)
    verdict('7 Auflegen', ended, '')

    print('Gehört:', heard)
    print('Werkzeuge:', [(n, list(a.values())[0][:60] if a else '') for _t, n, a in tools])
    control.RealInput().move(*parked)
    app.shutdown()
    target.close()
    print('ERGEBNIS:', 'BESTANDEN' if all(results.values()) else 'NICHT BESTANDEN', results)
    return 0 if all(results.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
