"""The screen in words, for a model that cannot be given a picture.

Two sources, both built into Windows: the controls of the window in front and of the taskbar with their names
(UI Automation), and every readable line anywhere on screen (Windows' text recognition). Each entry carries the point
to click, in the pixels of the screenshot the model would otherwise have seen, so the same commands work.

What has neither a name nor text (a drawing, a photo, an unlabelled icon inside a web page) stays invisible this way.
"""
import asyncio, ctypes, math, os, threading
from ctypes import wintypes

_KINDS = {50000: 'button', 50031: 'button', 50002: 'checkbox', 50003: 'choice', 50004: 'field', 50005: 'link',
          50007: 'item', 50011: 'menu item', 50013: 'option', 50019: 'tab', 50024: 'tree item', 50030: 'text area'}
_NAMELESS = ('field', 'choice', 'text area')              # worth listing even without a name: something can be typed there
_NAME, _KIND, _RECT, _OFFSCREEN, _PROCESS = 30005, 30003, 30001, 30022, 30002
_MOST = 320


def _ours(hwnd):
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == os.getpid()


def _windows():
    """The window the user works in, and the taskbar. A window of Iris itself never counts (after a typed request it can
    still be the one in front): asking ourselves teaches nothing and can block, so the top-most window of another
    program stands in."""
    user32 = ctypes.windll.user32
    front = user32.GetForegroundWindow()
    if front and _ours(front):
        below = []

        def each(hwnd, _):
            if (user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) and user32.GetWindowTextLengthW(hwnd)
                    and not user32.GetWindow(hwnd, 4) and not _ours(hwnd)):
                below.append(hwnd)
            return not below

        user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(each), 0)
        front = below[0] if below else 0
    return front, user32.FindWindowW('Shell_TrayWnd', None)


def _controls(shot, out):
    """Named controls of the window in front and the taskbar: (kind, name, x, y) in picture pixels."""
    try:
        import comtypes, comtypes.client
        comtypes.CoInitialize()
        try:
            comtypes.client.GetModule('UIAutomationCore.dll')
            from comtypes.gen import UIAutomationClient as api
            uia = comtypes.CoCreateInstance(api.CUIAutomation8._reg_clsid_, interface=api.IUIAutomation,
                                            clsctx=comtypes.CLSCTX_INPROC_SERVER)
            wanted = uia.CreateCacheRequest()
            for prop in (_NAME, _KIND, _RECT, _PROCESS):
                wanted.AddProperty(prop)
            visible = uia.CreateAndCondition(uia.ControlViewCondition, uia.CreatePropertyCondition(_OFFSCREEN, False))
            for hwnd in dict.fromkeys(_windows()):
                if not hwnd:
                    continue
                try:
                    found = uia.ElementFromHandle(hwnd).FindAllBuildCache(4, visible, wanted)
                except (OSError, ValueError):
                    continue                                  # the window went away, or its program does not answer
                for i in range(found.Length):
                    item = found.GetElement(i)
                    kind, name, box = _KINDS.get(item.CachedControlType), (item.CachedName or '').strip(), item.CachedBoundingRectangle
                    if not kind or item.CachedProcessId == os.getpid() or not (name or kind in _NAMELESS):
                        continue
                    if box.right - box.left < 4 or box.bottom - box.top < 4:
                        continue
                    x, y = shot.to_picture((box.left + box.right) / 2, (box.top + box.bottom) / 2)
                    if 0 <= x <= shot.width and 0 <= y <= shot.height:
                        out.append((kind, ' '.join(name.split())[:80], round(x), round(y)))
        finally:
            comtypes.CoUninitialize()
    except (ImportError, OSError, AttributeError, ValueError):
        pass


def _segments(words):
    """Split one recognised line where the gap is wide: two things side by side are two things to click."""
    part = [words[0]]
    for word in words[1:]:
        last = part[-1].bounding_rect
        if word.bounding_rect.x - (last.x + last.width) > 0.9 * max(last.height, 8):
            yield part
            part = []
        part.append(word)
    yield part


def _ocr_point(x, y, width, height, angle):
    """Windows reports word boxes in the deskewed image, rotated around the image centre."""
    if not angle:
        return x, y
    radians = math.radians(angle)
    c, s = math.cos(radians), math.sin(radians)
    dx, dy = x - width / 2, y - height / 2
    return width / 2 + dx * c - dy * s, height / 2 + dx * s + dy * c


def _lines(shot, out):
    """Readable text anywhere in the captured area: (text, x, y) in picture pixels."""
    try:
        from PIL import Image, ImageGrab
        from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.storage.streams import DataWriter
        box = (shot.left, shot.top, shot.left + round(shot.width * shot.scale), shot.top + round(shot.height * shot.scale))
        img = ImageGrab.grab(bbox=box, all_screens=True).convert('RGBA')        # full size: small print stays readable
        shrink = max(img.width, img.height) / OcrEngine.max_image_dimension
        if shrink > 1:
            img = img.resize((int(img.width / shrink), int(img.height / shrink)))
        red, green, blue, alpha = img.split()
        writer = DataWriter()
        writer.write_bytes(Image.merge('RGBA', (blue, green, red, alpha)).tobytes())
        bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8, img.width, img.height,
                                                        BitmapAlphaMode.PREMULTIPLIED)
        engine = OcrEngine.try_create_from_user_profile_languages()
        if not engine:
            return

        async def read():
            return await engine.recognize_async(bitmap)
        to_picture = max(shrink, 1) / shot.scale
        result = asyncio.run(read())
        angle = result.text_angle
        for line in result.lines:
            words = list(line.words)
            for part in (_segments(words) if words else ()):
                first, last = part[0].bounding_rect, part[-1].bounding_rect
                x = (first.x + last.x + last.width) / 2
                y = (first.y + last.y) / 2 + (first.height + last.height) / 4
                x, y = _ocr_point(x, y, img.width, img.height, angle)
                out.append((' '.join(w.text for w in part)[:80], round(x * to_picture), round(y * to_picture)))
    except (ImportError, OSError, AttributeError, ValueError, RuntimeError):
        pass


def describe(shot, wait=4.0):
    """The text that stands in for the screenshot, or '' when this PC can provide neither source."""
    controls, lines = [], []
    jobs = [threading.Thread(target=_controls, args=(shot, controls), daemon=True),
            threading.Thread(target=_lines, args=(shot, lines), daemon=True)]
    for job in jobs:
        job.start()
    for job in jobs:
        job.join(wait)                                        # a program that does not answer must not hold up the task
    controls, lines = list(controls), list(lines)
    if not controls and not lines:
        return ''
    parts = [f'This model cannot be given the picture. Instead, here is what the screen ({shot.width}x{shot.height} pixels) shows, '
             'as text. Every entry ends with x,y: the point to click, in the same pixel coordinates the commands use. '
             'You see nothing but this list: act only on entries that are in it, and say so if what you need is not there.']
    if controls:
        seen = dict.fromkeys(controls)
        parts.append('Controls of the window in front and of the taskbar:\n'
                     + '\n'.join(f'{kind} "{name}" {x},{y}' for kind, name, x, y in list(seen)[:_MOST]))
    if lines:
        lines.sort(key=lambda entry: (entry[2] // 12, entry[1]))
        parts.append('Text readable anywhere on screen, top to bottom (recognised automatically, letters can be wrong):\n'
                     + '\n'.join(f'"{text}" {x},{y}' for text, x, y in lines[:_MOST]))
    return '\n\n'.join(parts)
