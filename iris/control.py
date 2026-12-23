"""Pointer and keyboard input through Win32 SendInput. Coordinates are physical screen pixels."""
import ctypes, math, os, shutil, subprocess, threading, time
from ctypes import wintypes

user32 = ctypes.WinDLL('user32', use_last_error=True)
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', wintypes.DWORD), ('u', _U)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short

VK = {'ctrl': 0x11, 'control': 0x11, 'strg': 0x11, 'shift': 0x10, 'alt': 0x12, 'win': 0x5B, 'cmd': 0x5B,
      'enter': 0x0D, 'return': 0x0D, 'tab': 0x09, 'esc': 0x1B, 'escape': 0x1B, 'space': 0x20,
      'backspace': 0x08, 'delete': 0x2E, 'del': 0x2E, 'insert': 0x2D, 'home': 0x24, 'end': 0x23,
      'pageup': 0x21, 'pagedown': 0x22, 'left': 0x25, 'up': 0x26, 'right': 0x27, 'down': 0x28,
      'printscreen': 0x2C, 'capslock': 0x14, '.': 0xBE, ',': 0xBC, '-': 0xBD, 'plus': 0xBB}
VK.update({f'f{i}': 0x6F + i for i in range(1, 25)})
MODS = {0x11: 0x0002, 0x10: 0x0004, 0x12: 0x0001, 0x5B: 0x0008}  # RegisterHotKey modifier bits
_EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B}
_BTN = {'left': (0x0002, 0x0004), 'right': (0x0008, 0x0010), 'middle': (0x0020, 0x0040)}


def vk_of(name):
    """Key name -> virtual-key code. Raises KeyError for names Windows cannot map."""
    name = name.lower()
    if name in VK:
        return VK[name]
    if len(name) == 1:
        code = user32.VkKeyScanW(name)
        if code != -1:
            return code & 0xFF
    raise KeyError(name)


def parse_combo(combo):
    """'ctrl+alt+i' -> (modifier bits, vk). Raises KeyError / ValueError if not usable."""
    keys = [vk_of(k) for k in combo.lower().replace(' ', '').split('+') if k]
    main = [k for k in keys if k not in MODS]
    if len(main) != 1:
        raise ValueError('Kurzbefehl braucht genau eine Taste neben den Zusatztasten')
    mods = 0
    for k in keys:
        mods |= MODS.get(k, 0)
    return mods, main[0]


def cursor_pos():
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


class RealInput:
    """Drives the real pointer and keyboard."""

    def __init__(self):
        self.held = []

    def _send(self, *inputs):
        arr = (INPUT * len(inputs))(*inputs)
        user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def _mouse(self, flags, data=0):
        self._send(INPUT(0, _U(mi=MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0))))

    def _key(self, vk=0, scan=0, flags=0):
        self._send(INPUT(1, _U(ki=KEYBDINPUT(vk, scan, flags, 0, 0))))

    def position(self):
        return cursor_pos()

    def move(self, x, y):
        user32.SetCursorPos(int(x), int(y))

    def click(self, x, y, button='left', double=False):
        self.move(x, y)
        down, up = _BTN[button]
        for _ in range(2 if double else 1):
            self._mouse(down)
            time.sleep(0.03)
            self._mouse(up)
            time.sleep(0.05)

    def drag(self, x1, y1, x2, y2):
        self.move(x1, y1)
        self._mouse(0x0002)
        for i in range(1, 13):
            self.move(x1 + (x2 - x1) * i / 12, y1 + (y2 - y1) * i / 12)
            time.sleep(0.015)
        self._mouse(0x0004)

    def scroll(self, direction, amount=3):
        delta = 120 * amount * (1 if direction in ('up', 'right') else -1)
        self._mouse(0x1000 if direction in ('left', 'right') else 0x0800, delta)

    def type_text(self, text, delay_ms=12):
        for ch in text:
            if ch == '\n':
                self.key('enter')
            elif ch == '\t':
                self.key('tab')
            else:
                data = ch.encode('utf-16-le')
                for i in range(0, len(data), 2):
                    unit = int.from_bytes(data[i:i + 2], 'little')
                    self._key(scan=unit, flags=0x0004)
                    self._key(scan=unit, flags=0x0004 | 0x0002)
            if delay_ms:
                time.sleep(delay_ms / 1000)

    def key(self, combo):
        keys = [vk_of(k) for k in combo.split('+') if k]
        for vk in keys:
            self._key(vk, flags=0x0001 if vk in _EXTENDED else 0)
            self.held.append(vk)
        time.sleep(0.03)
        self.release()

    def release(self):
        while self.held:
            vk = self.held.pop()
            self._key(vk, flags=0x0002 | (0x0001 if vk in _EXTENDED else 0))


class RecordingInput:
    """Stands in for the real devices in tests: records every call, moves nothing."""

    def __init__(self):
        self.calls, self._pos = [], (0, 0)

    def position(self):
        return self._pos

    def move(self, x, y):
        self._pos = (int(x), int(y))
        self.calls.append(('move', int(x), int(y)))

    def click(self, x, y, button='left', double=False):
        self._pos = (int(x), int(y))
        self.calls.append(('click', int(x), int(y), button, double))

    def drag(self, x1, y1, x2, y2):
        self._pos = (int(x2), int(y2))
        self.calls.append(('drag', int(x1), int(y1), int(x2), int(y2)))

    def scroll(self, direction, amount=3):
        self.calls.append(('scroll', direction, amount))

    def type_text(self, text, delay_ms=0):
        self.calls.append(('type', text))

    def key(self, combo):
        vk_combo = [vk_of(k) for k in combo.split('+') if k]  # same validation as the real device
        self.calls.append(('key', combo, len(vk_combo)))

    def release(self):
        self.calls.append(('release',))

    def open_target(self, target):
        self.calls.append(('open', target))
        return True

    def close_target(self, target=''):
        self.calls.append(('close', target))
        return 1

    def switch_target(self, target):
        self.calls.append(('switch', target))
        return True


def glide(start, end, speed):
    """Eased points from start to end; duration follows distance / speed (px per second)."""
    dist = math.hypot(end[0] - start[0], end[1] - start[1])
    steps = max(1, min(90, int(dist / max(speed, 1) * 60)))
    for i in range(1, steps + 1):
        t = i / steps
        e = 1 - (1 - t) ** 3
        yield start[0] + (end[0] - start[0]) * e, start[1] + (end[1] - start[1]) * e


APPS = {'vs code': 'code', 'vscode': 'code', 'visual studio code': 'code', 'rechner': 'calc', 'taschenrechner': 'calc', 'calculator': 'calc', 'editor': 'notepad', 'notizblock': 'notepad',
        'texteditor': 'notepad', 'explorer': 'explorer', 'datei-explorer': 'explorer', 'dateiexplorer': 'explorer',
        'einstellungen': 'ms-settings:', 'settings': 'ms-settings:', 'terminal': 'wt', 'eingabeaufforderung': 'cmd',
        'paint': 'mspaint', 'browser': 'https://www.google.com', 'task-manager': 'taskmgr', 'taskmanager': 'taskmgr'}


BROWSERS = {'chrome': r'Google\Chrome\Application\chrome.exe', 'google chrome': r'Google\Chrome\Application\chrome.exe',
            'edge': r'Microsoft\Edge\Application\msedge.exe', 'firefox': r'Mozilla Firefox\firefox.exe',
            'brave': r'BraveSoftware\Brave-Browser\Application\brave.exe'}


def resolve_app(name):
    """Map everyday names to something Windows can start. 'Chrome' must mean Google Chrome, not another Chromium build."""
    key = name.strip().strip('"').lower()
    if key in BROWSERS:
        for root in (os.environ.get('ProgramFiles', ''), os.environ.get('ProgramFiles(x86)', ''), os.environ.get('LocalAppData', '')):
            path = os.path.join(root, BROWSERS[key])
            if root and os.path.isfile(path):
                return path
    return APPS.get(key, name.strip().strip('"'))


def foreground():
    return user32.GetForegroundWindow()


def wait_until_front(x, y, timeout=0.5):
    """After a click at (x, y): wait until the window there has become the foreground window.

    A click into another program hands over the keyboard a moment later. Typing before that was lost
    (seen in about one run out of three under load); a fixed short sleep was not always enough.
    """
    user32.WindowFromPoint.argtypes = [wintypes.POINT]
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    target = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(int(x), int(y))), 2)
    end = time.time() + timeout
    while target and time.time() < end:
        if foreground() == target:
            return True
        time.sleep(0.01)
    return not target


def foreground_title():
    """Title of the window the user is working in ('' when none)."""
    buffer = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(foreground(), buffer, 300)
    return buffer.value


_BROWSER_EXES = ('chrome.exe', 'msedge.exe', 'brave.exe', 'firefox.exe', 'chromium.exe', 'vivaldi.exe', 'opera.exe')
_last_browser = {'exe': None}


def foreground_exe():
    """Full path of the program that owns the foreground window ('' if it cannot be read)."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(foreground(), ctypes.byref(pid))
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid.value)                # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ''
    try:
        buffer, size = ctypes.create_unicode_buffer(600), wintypes.DWORD(600)
        return buffer.value if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)) else ''
    finally:
        kernel.CloseHandle(handle)


def _exe_of(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ''
    try:
        buffer, size = ctypes.create_unicode_buffer(600), wintypes.DWORD(600)
        return buffer.value if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)) else ''
    finally:
        kernel.CloseHandle(handle)


def bring_to_front(exe_name):
    """Bring the main window of a running program to the front. True if one was found.

    Starting a program that is already running often changes nothing on screen; the user who says
    "open Chrome" then expects to see Chrome.
    """
    wanted, found = os.path.basename(exe_name).lower(), []

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and not user32.GetWindow(hwnd, 4):
            if os.path.basename(_exe_of(hwnd)).lower() == wanted:
                found.append(hwnd)
        return True

    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(each)
    user32.EnumWindows(proc, 0)
    if not found:
        return False
    hwnd = found[0]                                        # EnumWindows lists top-most first: the one last used
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                         # restore a minimised window
    # Windows only lets the process that received the last input change the foreground window: a tap on Alt grants that.
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    return True


_apps = {'at': 0.0, 'found': {}}
_NOT_A_PROGRAM = ('uninstall', 'deinstall', 'readme', 'read me', 'help', 'hilfe', 'website', 'license', 'lizenz', 'documentation',
                  'dokumentation', 'release notes', 'manual', 'handbuch', 'changelog', 'faq', 'support', 'repair', 'reparieren')


def installed_apps(max_age=600):
    """Programs the user can start, by the name the Start menu shows. {name: what to start}.

    Windows' own list (Get-StartApps) also knows Store apps, which have no shortcut file; the shortcut folders are the
    fallback when PowerShell is not available.
    """
    if time.time() - _apps['at'] < max_age and _apps['found']:
        return _apps['found']
    found = {}
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command',
                              '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ForEach-Object { $_.Name + [char]9 + $_.AppID }'],
                             capture_output=True, timeout=15, creationflags=0x08000000).stdout.decode('utf-8', 'replace')
        for line in out.splitlines():
            label, _, app_id = line.strip().partition('\t')
            if label and app_id and not any(word in label.lower() for word in _NOT_A_PROGRAM):
                found.setdefault(label, 'shell:AppsFolder\\' + app_id)
    except (OSError, subprocess.SubprocessError):
        pass
    roots = [os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Start Menu\Programs'),
             os.path.join(os.environ.get('ProgramData', ''), r'Microsoft\Windows\Start Menu\Programs'),
             os.path.join(os.path.expanduser('~'), 'Desktop'), os.path.join(os.environ.get('PUBLIC', ''), 'Desktop')]
    for number, root in enumerate(roots):
        if not root or not os.path.isdir(root):
            continue
        for folder, _dirs, files in (os.walk(root) if number < 2 else [(root, [], os.listdir(root))]):
            for name in files:
                label, ext = os.path.splitext(name)
                if ext.lower() not in ('.lnk', '.url', '.appref-ms') or any(word in label.lower() for word in _NOT_A_PROGRAM):
                    continue
                label = label.replace(' - Verknüpfung', '').replace(' - Shortcut', '').strip()
                found.setdefault(label, os.path.join(folder, name))
    _apps['at'], _apps['found'] = time.time(), found
    return found


def start_app(entry):
    """Start what installed_apps() returned for a name."""
    if entry.startswith('shell:AppsFolder'):
        subprocess.Popen(['explorer.exe', entry], creationflags=0x08000000)
    else:
        os.startfile(entry)


def find_app(name, fuzzy=True):
    """The shortcut that best fits a spoken or typed program name, or None. Tolerates what speech recognition makes of a name."""
    import difflib
    apps = installed_apps()
    by_lower = {label.lower(): path for label, path in apps.items()}
    key = name.strip().strip('"').lower()
    if key in by_lower:
        return by_lower[key]
    starts = sorted((label for label in by_lower if label.startswith(key + ' ') or key.startswith(label + ' ')), key=len)
    if starts:
        return by_lower[starts[0]]
    if not fuzzy:
        return None
    close = difflib.get_close_matches(key, list(by_lower), n=1, cutoff=0.7)
    return by_lower[close[0]] if close else None


def _windows_of(target):
    """Visible top-level windows that belong to a program name or carry the text in their title."""
    wanted = os.path.basename(resolve_app(target)).lower().removesuffix('.exe')
    aliases = {wanted, target.strip().strip('"').lower()}
    found = []

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) and not user32.GetWindow(hwnd, 4):
            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, buf, 512)
            exe = os.path.basename(_exe_of(hwnd)).lower().removesuffix('.exe')
            if exe in ('explorer',) and buf.value in ('Program Manager', ''):
                return True                                # the desktop itself is not a window to close
            if exe in aliases or any(a and a in buf.value.lower() for a in aliases):
                found.append(hwnd)
        return True

    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(each)
    user32.EnumWindows(proc, 0)
    return found


def _to_front(hwnd):
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)


def close_target(target=''):
    """Close windows the regular way (as the X button does, so a program can still ask about unsaved work).

    Without a target: the window in front. Returns how many windows were asked to close.
    """
    if os.getpid() and target.strip().lower() in ('iris', 'skydiving windows'):
        raise OSError('Iris does not close itself this way; the user ends it from the tray menu')
    windows = _windows_of(target) if target.strip() else [h for h in [foreground()] if h and foreground_title() not in ('', 'Program Manager')]
    for hwnd in windows:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)            # WM_CLOSE
    time.sleep(0.5)
    return len(windows)


def switch_target(target):
    """Bring the window of a running program (or one with this text in its title) to the front."""
    windows = _windows_of(target)
    if not windows:
        return False
    _to_front(windows[0])
    time.sleep(0.4)
    return True


def browser_in_use():
    """The browser the user is working in: the one in front, else the one last used through Iris."""
    exe = foreground_exe()
    if os.path.basename(exe).lower() in _BROWSER_EXES:
        _last_browser['exe'] = exe
    return _last_browser['exe']


def open_target(target, wait=6.0):
    """Open a program, file or URL and wait until its window has come to the front.

    Typing right after a launch used to land nowhere, because the window was not there yet.
    Raises OSError when Windows cannot start the target.
    """
    before, title = foreground(), foreground_title()
    program, _, argument = target.strip().partition(' ')
    launcher = shutil.which(resolve_app(program)) if argument.strip() else None
    if launcher and (os.path.exists(argument.strip().strip('"')) or argument.strip().lower().startswith(('http://', 'https://'))):
        # "@open code C:\\project": a program and what it should open
        what = argument.strip().strip('"')
        # an editor gets its own window for a folder: the project the user has open must stay as it is
        own = ' -n' if os.path.isdir(what) and os.path.basename(launcher).lower().split('.')[0] in ('code', 'cursor', 'codium', 'code-insiders') else ''
        subprocess.Popen(f'cmd /c ""{launcher}"{own} "{what}""', creationflags=0x08000000)
        end = time.time() + wait
        while time.time() < end:
            if foreground() != before or foreground_title() != title:
                time.sleep(0.8)
                return True
            time.sleep(0.05)
        return bring_to_front(os.path.basename(launcher).rsplit('.', 1)[0] + '.exe') or True
    target = resolve_app(target)
    if not any(c in target for c in '\\/:.'):        # the Start menu comes before the search path: "Claude" is the app, not a console tool
        known = find_app(target, fuzzy=False)        # a bare name the Start menu knows: start exactly that
        if known:
            start_app(known)
            end = time.time() + wait
            while time.time() < end:
                if foreground() != before:
                    time.sleep(0.6)
                    return True
                time.sleep(0.05)
            return bool(switch_target(target))
    browser = browser_in_use()
    if os.path.basename(target).lower() in _BROWSER_EXES:
        _last_browser['exe'] = target
        if bring_to_front(target):                 # the browser is already running: show it, do not start it again
            time.sleep(0.4)
            return True
    if target.lower().startswith(('http://', 'https://', 'www.')) and browser and os.path.isfile(browser):
        # A web address opens as a new tab in the browser the user is working in, not in whatever is the default.
        subprocess.Popen([browser, target], creationflags=0x08000000)
        end = time.time() + wait
        while time.time() < end:
            if foreground_title() != title or foreground() != before:
                time.sleep(0.5)
                return True
            time.sleep(0.05)
        return True
    try:
        os.startfile(target)
    except OSError:
        done = subprocess.run(['cmd', '/c', 'start', '', target], capture_output=True, creationflags=0x08000000)
        shortcut = find_app(target) if done.returncode != 0 else None      # the name as the user sees it, also misheard
        if shortcut:
            start_app(shortcut)
        elif done.returncode != 0:
            raise OSError(f'Windows kennt „{target}“ nicht. Öffne es über die Suche: @key win, @type NAME, @key enter') from None
    program = os.path.basename(target).lower() if target.lower().endswith('.exe') else os.path.basename(target).lower() + '.exe'
    end = time.time() + wait
    while time.time() < end:
        now = foreground()
        if now and now != before:
            time.sleep(0.6)                        # let the new window finish drawing and take the keyboard
            return True
        if time.time() > end - wait + 1.2 and bring_to_front(program):
            time.sleep(0.5)                        # it was already running: show it
            return True
        time.sleep(0.05)
    return False


class _MouseEvent(ctypes.Structure):
    _fields_ = [('pt', wintypes.POINT), ('mouseData', wintypes.DWORD), ('flags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('extra', ULONG_PTR)]


class _KeyEvent(ctypes.Structure):
    _fields_ = [('vk', wintypes.DWORD), ('scan', wintypes.DWORD), ('flags', wintypes.DWORD),
                ('time', wintypes.DWORD), ('extra', ULONG_PTR)]


_HOOK = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOK, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t


class UserWatch:
    """Notices when the person at the PC touches mouse or keyboard.

    Windows marks what Iris injects with SendInput; everything unmarked comes from a real device.
    (Measured: SetCursorPos raises no event at all, injected keys carry the mark.)
    Runs only between start() and stop(), i.e. while a task is being worked on.
    """

    def __init__(self):
        self.last, self._thread_id, self._thread = 0.0, None, None
        self._mouse_proc, self._key_proc = _HOOK(self._mouse), _HOOK(self._key)

    def _mouse(self, code, wparam, lparam):
        if code >= 0 and not ctypes.cast(lparam, ctypes.POINTER(_MouseEvent)).contents.flags & 0x01:
            self.last = time.time()
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _key(self, code, wparam, lparam):
        if code >= 0 and not ctypes.cast(lparam, ctypes.POINTER(_KeyEvent)).contents.flags & 0x10:
            self.last = time.time()
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _run(self):
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        hooks = [user32.SetWindowsHookExW(14, self._mouse_proc, None, 0), user32.SetWindowsHookExW(13, self._key_proc, None, 0)]
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            pass
        for hook in hooks:
            if hook:
                user32.UnhookWindowsHookEx(hook)

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self.last = 0.0
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        if self._thread and self._thread.is_alive() and self._thread_id:
            user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)       # WM_QUIT ends the message loop
            self._thread.join(1.0)
        self._thread = None

    def idle(self):
        """Seconds since the user last touched mouse or keyboard."""
        return time.time() - self.last
