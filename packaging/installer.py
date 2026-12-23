"""SkydivingWindows-Setup.exe: installs the app for the current user, without administrator rights.

  SkydivingWindows-Setup.exe        install (or update) and start the app
  SkydivingWindows-Setup.exe /S     the same, without questions
  Uninstall.exe /uninstall          remove program, shortcuts and registry entries (settings and memory stay)

Installs to %LOCALAPPDATA%\\Programs\\SkydivingWindows, adds Start menu and desktop shortcuts and registers
the app under "Installed apps". Settings and data live in %LOCALAPPDATA%\\SkydivingWindows. Starting with
Windows is not switched on by the setup; it is a setting inside the app.
"""
import ctypes, os, pathlib, shutil, subprocess, sys, tempfile, time, winreg, zipfile

NAME, APP_ID, EXE = 'Skydiving Windows', 'SkydivingWindows', 'SkydivingWindows.exe'
TARGET = pathlib.Path(os.environ['LOCALAPPDATA']) / 'Programs' / APP_ID
START_MENU = pathlib.Path(os.environ['APPDATA']) / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs'
DESKTOP = pathlib.Path(os.path.join(os.environ['USERPROFILE'], 'Desktop'))
UNINSTALL_KEY = rf'Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}'
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
BUNDLE = pathlib.Path(getattr(sys, '_MEIPASS', pathlib.Path(__file__).parent))


def ask(text, buttons=0x04 | 0x20):
    return ctypes.windll.user32.MessageBoxW(None, text, f'{NAME} Setup', buttons | 0x40000)


def stop_running():
    subprocess.run(['taskkill', '/IM', EXE, '/F'], capture_output=True, creationflags=0x08000000)
    time.sleep(0.8)


def clear(folder):
    """Remove a folder and return where its files went. A file that another program still reads (a virus scanner, say)
    keeps its name until that program closes it, so every file is moved to the temporary folder before it is deleted."""
    trash = pathlib.Path(tempfile.mkdtemp(prefix=f'{TARGET.name}-old-'))
    for number, path in enumerate([p for p in folder.rglob('*') if p.is_file()]):
        try:
            os.replace(path, trash / str(number))
        except OSError:
            pass
    shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(trash, ignore_errors=True)
    return trash


def cleanup_command(folder, trash):
    """The uninstaller runs from the folder it removes, so a separate command finishes the job: for about two minutes.
    Only the first round removes what is in the folder, later ones only an empty one: it may have been installed again.
    One string, not a list: as a list, Python escaped the inner quotes and cmd then could not find the folder."""
    return (f'cmd /c "ping -n 4 127.0.0.1 >nul & rmdir /s /q "{folder}" 2>nul & for /l %i in (1,1,40) do @('
            f'(rmdir "{folder}" 2>nul) & (rmdir /s /q "{trash}" 2>nul) & '
            f'(if not exist "{trash}" if not exist "{folder}" exit) & ping -n 4 127.0.0.1 >nul)"')


def shortcut(path, target, icon):
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{path}');$s.TargetPath='{target}';"
              f"$s.WorkingDirectory='{target.parent}';$s.IconLocation='{icon}';$s.Description='{NAME}';$s.Save()")
    subprocess.run(['powershell', '-NoProfile', '-Command', script], capture_output=True, creationflags=0x08000000)


def install(silent):
    version = (BUNDLE / 'version.txt').read_text(encoding='utf-8').strip()
    if not silent and ask(f'Install {NAME} {version} for this user account?\n\nFolder: {TARGET}') != 6:
        return 1
    stop_running()
    if TARGET.exists():
        clear(TARGET)
    TARGET.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(BUNDLE / 'payload.zip') as z:
        z.extractall(TARGET)
    exe, icon = TARGET / EXE, TARGET / 'iris.ico'
    shutil.copy(sys.executable, TARGET / 'Uninstall.exe')
    for folder in (START_MENU, DESKTOP):
        shortcut(folder / f'{NAME}.lnk', exe, icon)
    size_kb = sum(f.stat().st_size for f in TARGET.rglob('*') if f.is_file()) // 1024
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        for field, value in (('DisplayName', NAME), ('DisplayVersion', version), ('Publisher', 'Skydiving Windows (open source)'),
                             ('DisplayIcon', str(icon)), ('InstallLocation', str(TARGET)),
                             ('UninstallString', f'"{TARGET / "Uninstall.exe"}" /uninstall'),
                             ('QuietUninstallString', f'"{TARGET / "Uninstall.exe"}" /uninstall /S')):
            winreg.SetValueEx(key, field, 0, winreg.REG_SZ, value)
        winreg.SetValueEx(key, 'EstimatedSize', 0, winreg.REG_DWORD, size_kb)
        winreg.SetValueEx(key, 'NoModify', 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, 'NoRepair', 0, winreg.REG_DWORD, 1)
    subprocess.Popen([str(exe)], cwd=str(TARGET), creationflags=0x00000008)          # detached: the app outlives the setup
    if not silent:
        ask(f'{NAME} is installed and running.\n\nYou will find it in the Start menu and on the desktop. To start it with '
            'Windows, switch that on in its settings.', 0x40)
    return 0


def uninstall(silent):
    if not silent and ask(f'Remove {NAME}?\n\nSettings and memory in %LOCALAPPDATA%\\{APP_ID} are kept.') != 6:
        return 1
    stop_running()
    for folder in (START_MENU, DESKTOP):
        (folder / f'{NAME}.lnk').unlink(missing_ok=True)
    for root, key, value in ((winreg.HKEY_CURRENT_USER, RUN_KEY, APP_ID),):
        try:
            with winreg.OpenKey(root, key, 0, winreg.KEY_SET_VALUE) as handle:
                winreg.DeleteValue(handle, value)
        except OSError:
            pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except OSError:
        pass
    os.chdir(tempfile.gettempdir())
    subprocess.Popen(cleanup_command(TARGET, clear(TARGET)), creationflags=0x08000000)
    if not silent:
        ask(f'{NAME} has been removed.', 0x40)
    return 0


if __name__ == '__main__':
    quiet = any(a.lower() in ('/s', '/silent') for a in sys.argv[1:])
    sys.exit(uninstall(quiet) if any(a.lower() == '/uninstall' for a in sys.argv[1:]) else install(quiet))
