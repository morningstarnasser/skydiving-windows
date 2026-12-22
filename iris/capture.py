"""Screen capture in physical pixels, scaled down for the agent."""
import ctypes, pathlib
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.WinDLL('user32', use_last_error=True)
WDA_EXCLUDEFROMCAPTURE = 0x11


class _MONITORINFOEX(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('rcMonitor', wintypes.RECT), ('rcWork', wintypes.RECT),
                ('dwFlags', wintypes.DWORD), ('szDevice', wintypes.WCHAR * 32)]


def _dpi_aware():
    try:  # no effect (and no error) once Qt has already set the awareness
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


def displays():
    """Monitors in physical pixels, primary first: name, left, top, width, height, primary."""
    _dpi_aware()
    found = []
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HANDLE, wintypes.HDC,
                                ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def each(hmon, _hdc, _rect, _lp):
        info = _MONITORINFOEX()
        info.cbSize = ctypes.sizeof(info)
        user32.GetMonitorInfoW(wintypes.HANDLE(hmon), ctypes.byref(info))
        r = info.rcMonitor
        found.append({'name': info.szDevice, 'left': r.left, 'top': r.top, 'width': r.right - r.left,
                      'height': r.bottom - r.top, 'primary': bool(info.dwFlags & 1)})
        return 1

    user32.EnumDisplayMonitors(None, None, proc_t(each), 0)
    return sorted(found, key=lambda d: (not d['primary'], d['left'], d['top']))


@dataclass
class Shot:
    path: pathlib.Path
    width: int        # picture pixels the agent sees
    height: int
    scale: float      # physical pixels per picture pixel
    left: int         # physical origin of the captured area
    top: int
    screens: int = 1  # how many monitors the picture shows

    def to_screen(self, x, y):
        return self.left + x * self.scale, self.top + y * self.scale

    def to_picture(self, sx, sy):
        return (sx - self.left) / self.scale, (sy - self.top) / self.scale


def area(display):
    """The rectangle to capture: one display, or for 'all' the whole desktop across every monitor."""
    mons = displays()
    if display == 'all' and len(mons) > 1:
        left, top = min(m['left'] for m in mons), min(m['top'] for m in mons)
        return {'left': left, 'top': top, 'width': max(m['left'] + m['width'] for m in mons) - left,
                'height': max(m['top'] + m['height'] for m in mons) - top, 'screens': len(mons)}
    index = display if isinstance(display, int) and 0 <= display < len(mons) else 0
    return dict(mons[index], screens=1)


def grab(path, display=0, max_px=1600):
    """Capture one display, or all of them as arranged, to a JPEG no larger than max_px on its long edge.

    With all monitors in one picture the long edge gets half as much again; measured on three monitors the
    agent then still hits targets on every screen within 2 pixels.
    """
    from PIL import ImageGrab
    mon = area(display)
    if mon['screens'] > 1:
        max_px = int(max_px * 1.5)
    box = (mon['left'], mon['top'], mon['left'] + mon['width'], mon['top'] + mon['height'])
    img = ImageGrab.grab(bbox=box, all_screens=True).convert('RGB')
    if img.width == 0 or img.height == 0:
        raise ValueError('Bildschirmaufnahme ist leer')
    scale = max(img.width, img.height) / max_px
    if scale > 1:
        img = img.resize((round(img.width / scale), round(img.height / scale)))
    else:
        scale = 1.0
    path = pathlib.Path(path)
    img.save(path, 'JPEG', quality=82)
    return Shot(path, img.width, img.height, mon['width'] / img.width, mon['left'], mon['top'], mon['screens'])


def exclude_from_capture(hwnd, on=True):
    """Keep a window out of screenshots and recordings (Windows 10 2004 and later)."""
    return bool(user32.SetWindowDisplayAffinity(wintypes.HWND(int(hwnd)), WDA_EXCLUDEFROMCAPTURE if on else 0))


def capture_affinity(hwnd):
    value = wintypes.DWORD()
    user32.GetWindowDisplayAffinity(wintypes.HWND(int(hwnd)), ctypes.byref(value))
    return value.value
