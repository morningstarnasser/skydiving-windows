"""Iris PC. Start with start_iris_pc.bat or: python iris_pc.py [--smoke | --settings | --onboarding]"""
import ctypes, os, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))


def smoke():
    """Print what Iris finds on this PC, without opening a window."""
    from iris import agents, capture, config, sight, voice
    if sys.stdout is None:                              # the installed program has no console: leave the report as a file
        sys.stdout = open(config.data_dir() / 'smoke.txt', 'w', encoding='utf-8')
    print('config:', config.path())
    for a in agents.detect(refresh=True, cfg=config.load()):
        print(f"  {a['id']:7} {'angemeldet' if a['logged_in'] else 'fehlt':11} {a['exe']}")
    print('Bildschirme:', [(d['width'], d['height'], d['primary']) for d in capture.displays()])
    shot = capture.grab(config.session_dir() / 'screen.jpg')
    print('Screenshot:', shot.path, f'{shot.width}x{shot.height}', f'Faktor {shot.scale:.2f}')
    words = sight.describe(shot)
    print('Bildschirm als Text:', words.count(' "'), 'Einträge,', 'Bedienelemente' if 'Controls of' in words else 'keine Bedienelemente,',
          'Texterkennung' if 'Text readable' in words else 'keine Texterkennung')
    print('Mikrofone:', voice.mic_devices()[:4])


def keep_a_log():
    """Started without a console (pythonw) there is nowhere for errors to go: write them to data/iris.log.

    Without this an unexpected error ends the app with no trace of why.
    """
    import faulthandler, traceback
    from iris import config
    path = config.data_dir() / 'iris.log'
    if path.exists() and path.stat().st_size > 2_000_000:
        path.unlink()
    log = open(path, 'a', encoding='utf-8', buffering=1)
    log.write(f"\n--- Start {__import__('time').strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    if sys.stderr is None or sys.stdout is None:
        sys.stderr = sys.stdout = log
    faulthandler.enable(log)

    def report(kind, value, trace):
        log.write(''.join(traceback.format_exception(kind, value, trace)))

    sys.excepthook = report
    __import__('threading').excepthook = lambda args: report(args.exc_type, args.exc_value, args.exc_traceback)
    return log


def main():
    if '--smoke' in sys.argv:
        return smoke()
    log = keep_a_log()
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication
    from iris.app import IrisApp
    from iris.ui import art

    from iris import APP_ID, APP_NAME
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    qt = QApplication(sys.argv)
    qt.setApplicationName(APP_NAME)
    qt.setQuitOnLastWindowClosed(False)
    qt.setWindowIcon(art.app_icon())

    probe = QLocalSocket()
    instance = os.environ.get('IRIS_INSTANCE', APP_ID)           # a second name lets a test copy run beside the real one
    probe.connectToServer(instance)
    if probe.waitForConnected(300):               # already running: ask that instance to open
        probe.write(b'open')
        probe.waitForBytesWritten(500)
        return 0
    QLocalServer.removeServer(instance)
    server = QLocalServer()
    server.listen(instance)

    # Qt objects must be freed on this thread. Python's cycle collector runs on whichever thread happens to allocate,
    # and a collection on a worker thread (seen while the memory back end was loading) ended in an access violation.
    # So: no automatic collection, and a timer here that collects regularly.
    import gc
    from PySide6.QtCore import QTimer
    gc.disable()
    tidy = QTimer()
    tidy.timeout.connect(lambda: gc.collect())
    tidy.start(3000)

    app = IrisApp(qt)
    server.newConnection.connect(lambda: (server.nextPendingConnection().close(), app.panel.open_composer()))
    if '--settings' in sys.argv:
        app.open_settings()
    if '--onboarding' in sys.argv:
        app.open_onboarding()
    return qt.exec()


if __name__ == '__main__':
    sys.exit(main())
