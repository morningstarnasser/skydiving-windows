"""A button for Iris in the Windows taskbar.

The cloud and the composer are tool windows, which Windows leaves out of the taskbar. With the cloud hidden, the only
way back was the icon in the notification area, and Windows tucks that one away. This window exists only for its
taskbar button: it stays minimised and shows nothing, and a press on the button asks for the composer.
"""
import ctypes, sys

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QWidget


class TaskbarButton(QWidget):
    clicked = Signal()                # the button in the taskbar was pressed (or Iris picked with Alt+Tab)
    close_requested = Signal()        # "Close window" in the button's menu

    def __init__(self, icon):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle('Iris')
        self.setWindowIcon(icon)
        self.setWindowOpacity(0.0)                       # never visible, also for the instant Windows restores it
        self.resize(1, 1)
        self._ending = False
        self.showMinimized()

    def changeEvent(self, e):
        # Pressing the button restores the minimised window: that is the click. Fold it away again afterwards,
        # outside this event, because changing the state from inside its own change event is ignored.
        if e.type() == QEvent.Type.WindowStateChange and not self.isMinimized() and not self._ending:
            QTimer.singleShot(0, self._pressed)
        super().changeEvent(e)

    def _pressed(self):
        if self._ending:
            return
        # Report the press while this window still is the one in front: Windows lets a program hand the keyboard to
        # another of its windows only then. Folded away first, the composer opened without the keyboard.
        self.clicked.emit()
        QTimer.singleShot(0, self._fold)

    def _fold(self):
        """Minimise without activating anything: the ordinary minimise hands the keyboard to the next window in line,
        which took it away from the composer that had just opened."""
        if self._ending:
            return
        if sys.platform == 'win32':
            ctypes.windll.user32.ShowWindow(int(self.winId()), 7)       # SW_SHOWMINNOACTIVE
        else:
            self.showMinimized()

    def closeEvent(self, e):
        if self._ending:
            e.accept()
            return
        e.ignore()                                       # the button stays: Iris itself is ended from the tray menu
        self.close_requested.emit()

    def remove(self):
        self._ending = True
        self.close()
