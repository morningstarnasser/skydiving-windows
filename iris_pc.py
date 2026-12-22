"""Iris PC. Start with start_iris_pc.bat or: python iris_pc.py [--smoke | --settings | --onboarding]"""
import ctypes, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))


def smoke():
    """Print what Iris finds on this PC, without opening a window."""
    from iris import agents, capture, config, voice
    print('config:', config.path())
    for a in agents.detect(refresh=True, cfg=config.load()):
        print(f"  {a['id']:7} {'angemeldet' if a['logged_in'] else 'fehlt':11} {a['exe']}")
    print('Bildschirme:', [(d['width'], d['height'], d['primary']) for d in capture.displays()])
    shot = capture.grab(config.session_dir() / 'screen.jpg')
    print('Screenshot:', shot.path, f'{shot.width}x{shot.height}', f'Faktor {shot.scale:.2f}')
    print('Mikrofone:', voice.mic_devices()[:4])


def main():
    if '--smoke' in sys.argv:
        return smoke()
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication
    from iris.app import IrisApp
    from iris.ui import art

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('iris.pc')
    qt = QApplication(sys.argv)
    qt.setApplicationName('Iris')
    qt.setQuitOnLastWindowClosed(False)
    qt.setWindowIcon(art.app_icon())

    probe = QLocalSocket()
    probe.connectToServer('iris-pc')
    if probe.waitForConnected(300):               # already running: ask that instance to open
        probe.write(b'open')
        probe.waitForBytesWritten(500)
        return 0
    QLocalServer.removeServer('iris-pc')
    server = QLocalServer()
    server.listen('iris-pc')

    app = IrisApp(qt)
    server.newConnection.connect(lambda: (server.nextPendingConnection().close(), app.panel.open_composer()))
    if '--settings' in sys.argv:
        app.open_settings()
    if '--onboarding' in sys.argv:
        app.open_onboarding()
    return qt.exec()


if __name__ == '__main__':
    sys.exit(main())
