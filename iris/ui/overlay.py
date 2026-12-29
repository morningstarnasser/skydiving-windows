"""Click-through layer over one display: Iris's pointer, click ripples and drawings."""
import math, time
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget
from .. import capture
from . import art, theme


class Overlay(QWidget):
    undocked = Signal()      # the pointer has left the cloud
    docked = Signal()        # the pointer is back in the cloud

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle('Iris Overlay')
        self.shapes, self.ripples, self.cursor = [], [], None
        self._map = []
        self.home = None         # callable -> global position of the cloud; set by the app
        self.pointer_size, self._pressed = 22, 0.0
        self._flight = None      # {'from', 'to', 'born', 'time', 'back'} while the pointer flies out or home
        self._tick = QTimer(self, interval=16)
        self._tick.timeout.connect(self._advance)
        self._drawing_timer = QTimer(self, singleShot=True, interval=6000)
        self._drawing_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._drawing_timer.timeout.connect(self._clear_drawings)
        self.cover(0)

    def cover(self, display):
        """Cover one display (its index), or with 'all' every monitor, so drawings and the pointer show anywhere."""
        screens, monitors = QGuiApplication.screens(), capture.displays()
        # Qt names screens after the monitor model, Windows after the adapter: match them by their top-left corner.
        self._map = [(m, s) for m in monitors for s in screens if (s.geometry().x(), s.geometry().y()) == (m['left'], m['top'])]
        if display == 'all' and self._map:
            rect = self._map[0][1].geometry()
            for _m, screen in self._map[1:]:
                rect = rect.united(screen.geometry())
        else:
            index = display if isinstance(display, int) and 0 <= display < len(monitors) else 0
            screen = next((s for m, s in self._map if m is monitors[index]), QGuiApplication.primaryScreen())
            rect = screen.geometry()
        self.setGeometry(rect)

    def _local(self, x, y):
        """Physical screen pixels -> position inside this window, also across monitors with different scaling."""
        for m, screen in self._map:
            if m['left'] <= x < m['left'] + m['width'] and m['top'] <= y < m['top'] + m['height']:
                g, ratio = screen.geometry(), screen.devicePixelRatio()
                return QPointF(g.x() + (x - m['left']) / ratio - self.x(), g.y() + (y - m['top']) / ratio - self.y())
        return QPointF(x - self.x(), y - self.y())

    def _refresh(self):
        wanted = bool(self.shapes or self.ripples or self.cursor)
        if wanted and not self.isVisible():
            self.show()
        elif not wanted and self.isVisible():
            self.hide()
        if (self.ripples or self._flight) and not self._tick.isActive():
            self._tick.start()
        self.update()

    # ---- slots (physical pixels) -------------------------------------------
    def _home(self):
        return QPointF(self.home() - self.pos()) if self.home else None

    def move_cursor(self, x, y):
        target = self._local(x, y)
        home = self._home()
        if self.cursor is None and home is not None and not theme.reduced_motion():
            self._flight = {'from': home, 'to': target, 'born': time.time(), 'time': 0.26, 'back': False}
            self.undocked.emit()
        elif self._flight and not self._flight['back']:
            self._flight['to'] = target                     # still on its way out: aim at the newest target
        elif self._flight:
            self._flight = None                             # called back to work while flying home
        self.cursor = target
        self._refresh()

    def hide_cursor(self):
        home = self._home()
        if self.cursor is not None and home is not None and not theme.reduced_motion():
            self._flight = {'from': self.cursor, 'to': home, 'born': time.time(), 'time': 0.34, 'back': True}
        else:
            was_out, self.cursor, self._flight = self.cursor is not None, None, None
            if was_out:
                self.docked.emit()
        self._refresh()

    def ripple(self, x, y):
        self.ripples.append((self._local(x, y), time.time()))
        self._pressed = time.time()                      # the pointer dips for a moment, like a finger pressing
        self._refresh()

    def add_shape(self, shape):
        s = dict(shape)
        if s['shape'] == 'note':
            self.shapes = [old for old in self.shapes if old['shape'] != 'note'] + [s]
            self._refresh()
            return
        s['p1'] = self._local(shape['x'], shape['y'])
        if 'x2' in shape:
            s['p2'] = self._local(shape['x2'], shape['y2'])
        if 'r' in shape:
            s['r'] = shape['r'] / self.screen().devicePixelRatio()
        self.shapes.append(s)
        if s['shape'] != 'review':
            self._drawing_timer.start()
        self._refresh()

    def _clear_drawings(self):
        # Notes are persistent. Pending confirmations have their own deadline.
        self.shapes = [s for s in self.shapes if s['shape'] in ('note', 'review')]
        self._refresh()

    def erase(self):
        self._drawing_timer.stop()
        self.shapes.clear()
        self._refresh()

    def end_review(self):
        self.shapes = [s for s in self.shapes if s['shape'] != 'review']
        self._refresh()

    def _advance(self):
        now = time.time()
        self.ripples = [r for r in self.ripples if now - r[1] < 0.5]
        if self._flight and now - self._flight['born'] >= self._flight['time']:
            landed, self._flight = self._flight, None
            if landed['back']:                              # home again: the cloud gets its arrow back
                self.cursor = None
                self.docked.emit()
        if not self.ripples and not self._flight:
            self._tick.stop()
        self._refresh()

    # ---- painting ---------------------------------------------------------
    def paintEvent(self, _e):
        with QPainter(self) as painter:
            self._paint_overlay(painter)

    def _paint_overlay(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for s in self.shapes:
            color = QColor(theme.PINK if s.get('color') in (None, '#FF5FA2') else s['color'])      # the default ink follows the look
            under = QPen(QColor(20, 4, 20, 110), 7)                 # dark edge keeps ink readable anywhere
            pen = QPen(color, 4)
            for q in (under, pen):
                q.setCapStyle(Qt.PenCapStyle.RoundCap)
                q.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            if s['shape'] == 'note':
                self._note(p, s)
                continue
            if s['shape'] == 'review':                    # ring around the click that is about to happen
                ring = QPainterPath()
                ring.addEllipse(s['p1'], s['r'], s['r'])
                p.strokePath(ring, QPen(QColor(20, 4, 20, 130), 8))
                p.strokePath(ring, QPen(color, 4))
                self._label(p, s['p1'] + QPointF(s['r'] + 8, -16), s['text'] + '?', color)
                continue
            kind, a, b = s['shape'], s['p1'], s.get('p2')
            if kind == 'label':
                self._label(p, a, s['text'], color)
                continue
            path = QPainterPath()
            if kind == 'circle':
                path.addEllipse(a, s['r'], s['r'])
            elif kind == 'box':
                path.addRoundedRect(QRectF(a, b).normalized(), 6, 6)
            else:
                path.moveTo(a)
                path.lineTo(b)
                if kind == 'arrow':
                    ang = math.atan2(b.y() - a.y(), b.x() - a.x())
                    for side in (-0.45, 0.45):
                        path.moveTo(b)
                        path.lineTo(b.x() - 18 * math.cos(ang + side), b.y() - 18 * math.sin(ang + side))
            p.strokePath(path, under)
            p.strokePath(path, pen)
        now = time.time()
        for point, born in self.ripples:
            k = (now - born) / 0.5
            p.setPen(QPen(theme.accent(int(220 * (1 - k))), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(point, 5 + 18 * k, 5 + 18 * k)
        if self._flight:
            self._paint_flight(p, now)
        elif self.cursor is not None:
            dip = max(0.0, 1 - (now - self._pressed) / 0.18)
            art.paint_agent_cursor(p, self.cursor.x(), self.cursor.y(), self.pointer_size, scale=1 - 0.16 * math.sin(math.pi * dip))

    def _paint_flight(self, p, now):
        """The pointer on its way out of the cloud or back into it: an arc, growing or shrinking, with a fading trail."""
        f = self._flight
        k = min(1.0, (now - f['born']) / f['time'])

        def at(u):
            eased = 1 - (1 - u) ** 3 if not f['back'] else u * u * (3 - 2 * u)
            x = f['from'].x() + (f['to'].x() - f['from'].x()) * eased
            y = f['from'].y() + (f['to'].y() - f['from'].y()) * eased
            lift = math.sin(math.pi * eased) * min(60.0, 0.12 * abs(f['to'].x() - f['from'].x()) + 18)
            size = 0.42 + 0.58 * (eased if not f['back'] else 1 - eased)
            return x, y - lift, size

        for step in (4, 3, 2, 1):                           # trail
            u = k - step * 0.045
            if u > 0:
                x, y, size = at(u)
                art.paint_agent_cursor(p, x, y, self.pointer_size, scale=size, opacity=0.16 * (5 - step) / 4)
        x, y, size = at(k)
        art.paint_agent_cursor(p, x, y, self.pointer_size, scale=size)
        cloud = f['to'] if f['back'] else f['from']         # a ring where it leaves or lands
        ring = (1 - k) if f['back'] else k
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(theme.accent(int(170 * (1 - ring))), 2.5))
        p.drawEllipse(cloud, 8 + 20 * ring, 8 + 20 * ring)

    def _note(self, p, s):
        """Large text in the upper part of the screen, on a soft dark plate so it reads over anything."""
        font = theme.font(int(s.get('size', 44)), theme.QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        width = min(self.width() * 0.8, max(fm.horizontalAdvance(line) for line in s['text'].split('\n')) + 8)
        box = fm.boundingRect(0, 0, int(width), 4000, int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignHCenter), s['text'])
        rect = QRectF((self.width() - box.width()) / 2 - 28, self.height() * 0.20, box.width() + 56, box.height() + 36)
        plate = QPainterPath()
        plate.addRoundedRect(rect, 22, 22)
        p.fillPath(plate, theme.overlay_plate(215))
        p.strokePath(plate, QPen(QColor(255, 255, 255, 46), 1.4))
        p.setFont(font)
        p.setPen(QColor(s.get('color', '#FFFFFF')))
        p.drawText(rect.adjusted(28, 18, -28, -18), int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignCenter), s['text'])

    def _label(self, p, at, text, color):
        font = theme.font(15, theme.QFont.Weight.DemiBold)
        fm = QFontMetrics(font)
        rect = QRectF(at.x(), at.y(), fm.horizontalAdvance(text) + 24, fm.height() + 12)
        plate = QPainterPath()
        plate.addRoundedRect(rect, 10, 10)
        p.fillPath(plate, theme.overlay_plate(235))
        p.strokePath(plate, QPen(color, 1.6))
        p.setFont(font)
        p.setPen(QColor('#FFF4FA'))
        p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
