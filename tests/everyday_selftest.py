"""Everyday tasks through a real session: python tests/everyday_selftest.py [number ...]

The Windows voice speaks each request into a session with the real speech model; Iris works on the
real desktop with the real pointer and keyboard. After each task a screenshot is saved for review.
Nothing is bought, sent or deleted. Programs this script's tasks opened are closed again at the end,
browser tabs are left open. Uses a throw-away IRIS_HOME.
"""
import json, os, pathlib, subprocess, sys, tempfile, time, wave

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
OUT = ROOT / 'data' / 'alltag'
OUT.mkdir(parents=True, exist_ok=True)
home = pathlib.Path(tempfile.mkdtemp(prefix='iris-alltag-'))
os.environ['IRIS_HOME'] = str(home)
(home / 'config.json').write_text(json.dumps({'onboarded': True, 'cues': False, 'hotkey': 'ctrl+alt+shift+f9',
                                              'stop_hotkey': 'ctrl+alt+shift+f10', 'max_steps': 25,
                                              'vault_dir': os.environ.get('IRIS_NOTES', '')}), encoding='utf-8')      # set IRIS_NOTES to a notes folder for the vault task

from PySide6.QtWidgets import QApplication
from iris import capture, control, realtime
from iris.app import IrisApp

TASKS = [
    ('rechner', 'Öffne den Windows-Rechner und rechne 128 mal 7. Sag mir das Ergebnis.', 120),
    ('rechner-folge', 'Und jetzt geteilt durch zwei.', 90),
    ('editor', 'Öffne den Editor und schreibe eine Einkaufsliste mit Milch, Brot und Eiern, jedes in eine eigene Zeile.', 120),
    ('editor-folge', 'Lösch die letzte Zeile wieder.', 90),
    ('powershell', 'Öffne PowerShell und finde heraus, wie viel Speicherplatz auf Laufwerk C noch frei ist. Nenne mir die Zahl in Gigabyte.', 150),
    ('chrome', 'Öffne Chrome.', 90),
    ('gmail-folge', 'Öffne Gmail.', 120),
    ('youtube', 'Geh auf YouTube.', 120),
    ('youtube-folge', 'Such nach Katzenvideos.', 120),
    ('wikipedia', 'Öffne die deutsche Wikipedia-Seite über Zürich und sag mir, wie viele Einwohner die Stadt hat.', 180),
    ('fluege', 'Suche bei Google Flüge nach einem Flug von Zürich nach Istanbul am 15. Januar, nur Hinflug. '
               'Buche nichts. Sag mir den günstigsten Preis, den du siehst.', 300),
    ('mehrere', 'Öffne den Rechner und rechne 15 mal 3, dann öffne den Editor und schreibe das Ergebnis hinein, und sag mir danach, wie spät es ist.', 240),
    ('recherche', 'Finde heraus, wie hoch der Eiffelturm ist, und schreibe die Höhe in den Editor.', 240),
    ('neuer-tab', 'Öffne Google Flights.', 120),
    ('neuer-tab-2', 'Öffne Wikipedia.', 120),
    ('vault', 'Schau in meinen Notizen nach: Wie heisst mein Gäste-WLAN?', 90),
]


def speech(text):
    import win32com.client
    path = home / 'satz.wav'
    stream, fmt = win32com.client.Dispatch('SAPI.SpFileStream'), win32com.client.Dispatch('SAPI.SpAudioFormat')
    fmt.Type = 26
    stream.Format = fmt
    stream.Open(str(path), 3)
    voice = win32com.client.Dispatch('SAPI.SpVoice')
    voice.AudioOutputStream = stream
    voice.Speak(text)
    stream.Close()
    with wave.open(str(path)) as w:
        return w.readframes(w.getnframes())


def processes():
    out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, encoding='oem', errors='replace').stdout
    return {(row.split('","')[0].strip('"').lower(), row.split('","')[1]) for row in out.splitlines() if '","' in row}


def main():
    wanted = [int(a) for a in sys.argv[1:] if a.isdigit()] or range(1, len(TASKS) + 1)
    qt = QApplication(sys.argv)
    app = IrisApp(qt, control.RealInput(), tray=False, onboarding=False,
                  call_factory=lambda: realtime.LiveCall(app.cfg, microphone=None, player=None))
    before, parked = processes(), control.cursor_pos()
    app.toggle_voice()
    said, tools = [], []
    app.call.said.connect(lambda text: said.append((time.time(), text)))
    app.call.tool_called.connect(lambda name, args, _id: tools.append((time.time(), name, args)))
    state = {'pending': b'', 'next': time.time(), 'end': 0.0}

    def tick():
        qt.processEvents()
        while time.time() >= state['next'] and app.call:
            block, state['pending'] = state['pending'][:4800], state['pending'][4800:]
            if block and not state['pending']:
                state['end'] = time.time()
            app.call.hear(block + b'\\0' * (4800 - len(block)))
            state['next'] += 0.1
        time.sleep(0.005)

    def wait(condition, timeout):
        end = time.time() + timeout
        while time.time() < end:
            tick()
            if condition():
                return True
        return False

    wait(lambda: False, 2.5)
    summary = []
    for number in wanted:
        name, request, limit = TASKS[number - 1]
        started, steps_before = time.time(), len([r for r in app.store.logs(5000) if r[2] == 'befehl'])
        state['pending'] = speech(request)
        wait(lambda: state['end'] > started, 30)
        spoke_end = state['end']
        wait(lambda: app.engine.busy or any(t > started for t, _n, _a in tools), 20)
        finished = wait(lambda: not app.engine.busy and time.time() - max([t for t, _n, _a in tools] + [started]) > 4
                        and not app.call._responding, limit)
        wait(lambda: False, 2.0)
        took = time.time() - spoke_end - 2.0
        capture.grab(OUT / f'{number:02d}_{name}.jpg', 0, 1600)
        front = control.foreground_title()
        replies = [text for t, text in said if t > started and text.strip()]
        commands = [r[3] for r in app.store.logs(5000) if r[2] == 'befehl'][steps_before:]
        used = [n for t, n, _a in tools if t > started]
        failed = [c for c in commands if not c.endswith('-> ok')]
        summary.append((number, name, finished, took, len(commands), used, replies[-1] if replies else ''))
        print(f"{number} {name}: {'fertig' if finished else 'ZEITLIMIT'} nach {took:.0f}s | {len(commands)} Befehle ({len(failed)} fehlgeschlagen) | "
              f"Werkzeuge {used} | vorn: {front[:50]!r} | Antwort: {replies[-1] if replies else '(still)'}", flush=True)
        if '--verbose' in sys.argv:
            for line in commands:
                print('      ', line[:150], flush=True)
        if not finished:
            app.engine.stop()
            wait(lambda: not app.engine.busy, 10)
    app.shutdown()
    control.RealInput().move(*parked)
    opened = [(n, pid) for n, pid in processes() - before
              if n in ('notepad.exe', 'calculatorapp.exe', 'calc.exe', 'powershell.exe', 'pwsh.exe', 'windowsterminal.exe', 'openconsole.exe')]
    for _n, pid in opened:
        subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)
    print('Geschlossen:', sorted({n for n, _p in opened}) or 'nichts', '| Screenshots:', OUT)


if __name__ == '__main__':
    sys.exit(main())
