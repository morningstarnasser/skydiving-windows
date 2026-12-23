"""Build SkydivingWindows.exe (folder build) and SkydivingWindows-Setup.exe: python packaging/build.py

Needs PyInstaller. Output goes to packaging/out/.
"""
import pathlib, shutil, subprocess, sys, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE, OUT = ROOT / 'packaging', ROOT / 'packaging' / 'out'
EXCLUDE = ['pandas', 'matplotlib', 'cv2', 'scipy', 'tkinter', 'pytest', 'IPython', 'notebook', 'anthropic', 'groq',
           'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.Qt3DCore',
           'PySide6.QtCharts', 'PySide6.QtDataVisualization', 'PySide6.QtPdf', 'PySide6.QtMultimedia', 'PySide6.QtSql']
# mem0 loads its back ends by name at run time, so PyInstaller cannot see them: name the ones Iris uses.
HIDDEN = ['mem0.llms.openai', 'mem0.embeddings.openai', 'mem0.vector_stores.qdrant', 'mem0.configs.llms.openai',
          'mem0.configs.vector_stores.qdrant', 'mem0.configs.embeddings.base', 'mem0.memory.main', 'qdrant_client',
          'qdrant_client.local', 'win32com.client', 'pythoncom', 'pywintypes', 'speech_recognition', 'sounddevice',
          'PySide6.QtWebSockets', 'PySide6.QtNetwork', 'winrt.windows.media.ocr', 'winrt.windows.graphics.imaging',
          'winrt.windows.storage.streams', 'winrt.windows.foundation', 'winrt.windows.foundation.collections',
          'winrt.windows.globalization']


def run(*args):
    print('>', ' '.join(str(a) for a in args[:6]), '...')
    subprocess.run([str(a) for a in args], check=True, cwd=ROOT)


def main():
    version = (ROOT / 'iris' / '__init__.py').read_text(encoding='utf-8').split("__version__ = '")[1].split("'")[0]
    shutil.rmtree(OUT, ignore_errors=True)
    args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--name', 'SkydivingWindows',
            '--icon', HERE / 'iris.ico', '--distpath', OUT / 'dist', '--workpath', OUT / 'work', '--specpath', OUT,
            '--collect-data', 'mem0', '--collect-all', '_sounddevice_data', '--collect-data', 'speech_recognition',
            '--collect-data', 'qdrant_client', '--collect-submodules', 'comtypes']      # comtypes writes its bindings at run time
    for name in EXCLUDE:
        args += ['--exclude-module', name]
    for name in HIDDEN:
        args += ['--hidden-import', name]
    run(*args, ROOT / 'iris_pc.py')
    app = OUT / 'dist' / 'SkydivingWindows'
    shutil.copy(HERE / 'iris.ico', app / 'iris.ico')
    # Qt must use Windows' own TLS (Schannel). Its OpenSSL backend would load the OpenSSL that Python ships in the
    # same folder, a different build, and the app then crashed in ntdll as soon as a wss:// connection opened.
    for backend in app.rglob('qopensslbackend.dll'):
        backend.unlink()
    payload = OUT / 'payload.zip'
    with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in app.rglob('*'):
            if path.is_file():
                z.write(path, path.relative_to(app))
    (OUT / 'version.txt').write_text(version, encoding='utf-8')
    run(sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed', '--name', 'SkydivingWindows-Setup',
        '--icon', HERE / 'iris.ico', '--distpath', OUT, '--workpath', OUT / 'work-setup', '--specpath', OUT,
        '--add-data', f'{payload};.', '--add-data', f"{OUT / 'version.txt'};.", HERE / 'installer.py')
    size = lambda p: f'{p.stat().st_size / 1e6:.0f} MB'
    print('App folder:', sum(f.stat().st_size for f in app.rglob('*') if f.is_file()) // 1_000_000, 'MB')
    print('Setup:', size(OUT / 'SkydivingWindows-Setup.exe'))


if __name__ == '__main__':
    main()
