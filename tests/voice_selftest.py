"""Spoken end-to-end self-test: python tests/voice_selftest.py ["Satz"] [--inject]

The Windows voice speaks a request through the loudspeakers, the real microphone hears it, Iris
transcribes it, the real agent looks at the real screen and fills in a test window with the real
pointer and keyboard. With --inject the spoken audio is fed straight into the recorder instead
(for PCs without loudspeakers). Uses a throw-away IRIS_HOME; prints timings and the outcome.
"""
import json, os, pathlib, sys, tempfile, threading, time, wave

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
SENTENCE = args[0] if args else 'Schreibe Hallo Welt in das Textfeld und klicke dann auf Absenden.'
INJECT = '--inject' in sys.argv
home = pathlib.Path(tempfile.mkdtemp(prefix='iris-voice-'))
os.environ['IRIS_HOME'] = str(home)
(home / 'config.json').write_text(json.dumps({'onboarded': True, 'speak': False, 'cues': False, 'hotkey': 'ctrl+alt+shift+f9',
                                              'stop_hotkey': 'ctrl+alt+shift+f10', 'max_steps': 6}), encoding='utf-8')

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget
from iris import control, voice
from iris.app import IrisApp


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()
        time.sleep(0.005)


def speak_to_file(text, path):
    import win32com.client
    stream = win32com.client.Dispatch('SAPI.SpFileStream')
    fmt = win32com.client.Dispatch('SAPI.SpAudioFormat')
    fmt.Type = 18                                   # 16 kHz, 16 bit, mono
    stream.Format = fmt
    stream.Open(str(path), 3)
    speaker = win32com.client.Dispatch('SAPI.SpVoice')
    speaker.AudioOutputStream = stream
    speaker.Speak(text)
    stream.Close()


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

    app = IrisApp(qt, control.RealInput(), tray=False, onboarding=False)
    marks, t = {}, {}
    app.engine.logged.connect(lambda kind, text: marks.setdefault('first_command', time.time()) if kind == 'befehl' else None)
    app.engine.task_finished.connect(lambda *a: marks.setdefault('done', time.time()))
    app._transcribed.connect(lambda text: (marks.setdefault('transcribed', time.time()), t.setdefault('text', text)))
    app.recorder.finished.connect(lambda path: marks.setdefault('recorded', time.time()))
    pump(0.8)
    parked = control.cursor_pos()
    print('Agent:', app.cfg['agent'], '| Modell:', app.cfg['models'].get(app.cfg['agent']), '| Mikrofon gesperrt:', voice.mic_blocked())

    wav = home / 'gesprochen.wav'
    speak_to_file(SENTENCE, wav)
    if INJECT:
        app.recorder.reset(app.cfg['voice_max_seconds'], app.cfg['voice_silence_ms'])
        app.recorder.active = True
        app.panel.set_mode('listening')
        with wave.open(str(wav)) as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype('float32') / 32768
        pcm = np.concatenate([pcm, np.zeros(voice.RATE * 2, dtype='float32')])
        marks['speech_end'] = time.time() + (len(pcm) / voice.RATE - 2)
        for i in range(0, len(pcm), 800):               # real time, like a microphone
            app.recorder.feed(pcm[i:i + 800])
            pump(0.05)
            if not app.recorder.active:
                break
    else:
        app.toggle_voice()
        if not app.recorder.active:
            print('FEHLER: Mikrofon liess sich nicht öffnen:', app.panel.notice)
            return 2

        def aloud():
            import pythoncom, win32com.client
            pythoncom.CoInitialize()
            win32com.client.Dispatch('SAPI.SpVoice').Speak(SENTENCE)
            marks['speech_end'] = time.time()

        threading.Thread(target=aloud, daemon=True).start()
    deadline = time.time() + 90
    while 'done' not in marks and time.time() < deadline:
        pump(0.05)
        if 'transcribed' in marks and not t.get('text') and not app.engine.busy:
            break
    pump(0.5)
    end = marks.get('speech_end', 0)
    print('Verstanden:', repr(t.get('text')))
    for key, label in (('recorded', 'Sprechende -> Aufnahme beendet'), ('transcribed', 'Sprechende -> Text da'),
                       ('first_command', 'Sprechende -> erste Aktion'), ('done', 'Sprechende -> fertig')):
        print(f'  {label:32}', f"{marks[key] - end:5.1f} s" if key in marks else 'nicht erreicht')
    task = app.store.tasks()[0] if app.store.tasks() else None
    print('Aufgabe:', task[3] if task else None, '| Antwort:', (task[6] if task else '') or '-')
    print('Feld:', repr(field.text()), '| Absenden geklickt mit:', clicks)
    for _ts, _task, kind, text in app.store.logs():
        if kind in ('befehl', 'fehler', 'hinweis'):
            print('   ', kind, text[:110])
    control.RealInput().move(*parked)
    ok = bool(clicks) and 'hallo welt' in clicks[-1].lower()
    print('ERGEBNIS:', 'BESTANDEN' if ok else 'NICHT BESTANDEN')
    app.shutdown()
    target.close()
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
