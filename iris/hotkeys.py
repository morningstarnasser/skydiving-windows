"""System-wide shortcuts through RegisterHotKey, delivered to Qt's event loop."""
import ctypes
from ctypes import wintypes
from PySide6.QtCore import QAbstractNativeEventFilter
from . import control
from .i18n import t

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
user32 = ctypes.WinDLL('user32', use_last_error=True)


class Hotkeys(QAbstractNativeEventFilter):
    """Register on the GUI thread; install with QApplication.installNativeEventFilter."""

    def __init__(self):
        super().__init__()
        self._next, self._by_id, self._by_name = 1, {}, {}

    def set(self, name, combo, callback):
        """Bind combo to callback under a name, replacing the earlier binding. Returns '' or an error text."""
        self.clear(name)
        if not combo:
            return ''
        try:
            mods, vk = control.parse_combo(combo)
        except (KeyError, ValueError) as e:
            return t('Kurzbefehl „') + combo + t('“ ist ungültig: ') + str(e)
        hk_id = self._next
        self._next += 1
        if not user32.RegisterHotKey(None, hk_id, mods | MOD_NOREPEAT, vk):
            return t('Kurzbefehl „') + combo + t('“ ist schon von einem anderen Programm belegt')
        self._by_id[hk_id], self._by_name[name] = callback, hk_id
        return ''

    def clear(self, name):
        hk_id = self._by_name.pop(name, None)
        if hk_id is not None:
            user32.UnregisterHotKey(None, hk_id)
            self._by_id.pop(hk_id, None)

    def clear_all(self):
        for name in list(self._by_name):
            self.clear(name)

    def nativeEventFilter(self, event_type, message):
        if event_type == b'windows_generic_MSG':
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam in self._by_id:
                self._by_id[msg.wParam]()
                return True, 0
        return False, 0
