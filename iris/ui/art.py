"""Iris's own artwork, drawn in code: the cumulus cloud, the pointer arrow and small icons."""
import math, pathlib, sys
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen,
                           QPolygonF, QRadialGradient, QTransform)
from . import theme

# Kite-shaped pointer: tip top-left, right wing, inner notch, lower wing (in units of its height).
# Fitted against the outline in the reference video: these values cover it to 97 % (the first guess reached 81 %).
_ARROW = [(0.0, 0.0), (1.0, 0.34), (0.48, 0.44), (0.33, 1.0)]
_ARROW_ASPECT, _ARROW_ROUND, _ARROW_EDGE = 0.944, 0.16, 0.074      # width / height, corner radius, white edge


def cloud_path(cx, cy, size, level=0.0, phase=0.0):
    """A single smooth contour avoids seams between lobes at small menu-bar sizes."""
    swell = min(1.0, max(0.0, level)) * (0.04 + 0.025 * math.sin(phase * 3))
    path = QPainterPath()
    path.moveTo(-0.26, 0.32)
    path.cubicTo(-0.57, 0.32, -0.58, -0.10, -0.31, -0.13)
    path.cubicTo(-0.26, -0.42 - swell, 0.06, -0.46 - swell, 0.18, -0.23)
    path.cubicTo(0.32, -0.26, 0.42, -0.14, 0.40, -0.03)
    path.cubicTo(0.59, 0.06, 0.50, 0.32, 0.29, 0.32)
    path.closeSubpath()
    return QTransform.fromTranslate(cx, cy).scale(size, size).map(path)


def arrow_path(x, y, height, grow=0.0):
    """Rounded kite pointer with its tip at (x, y). `grow` widens the outline, e.g. for the white edge."""
    radius = height * _ARROW_ROUND                           # how round the corners are
    k = height - 2 * radius
    core = _polygon([(x + radius + px * k * _ARROW_ASPECT, y + radius + py * k) for px, py in _ARROW])
    stroker = QPainterPathStroker()
    stroker.setWidth(2 * (radius + grow))
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(core).united(core).simplified()


def _polygon(points):
    path = QPainterPath()
    path.addPolygon(QPolygonF([QPointF(px, py) for px, py in points]))
    path.closeSubpath()
    return path


def _rgba(rgb, alpha):
    return QColor(rgb[0], rgb[1], rgb[2], int(alpha))


def paint_cloud(p, cx, cy, size, level=0.0, phase=0.0, opacity=1.0, arrow=True, mode='idle', arrow_scale=1.0):
    """Glass cloud in the colours of the active look.

    It rests while idle, swells with the voice while listening,
    and a band of light sweeps across it while Iris works.
    """
    if opacity <= 0.01:
        return
    path = cloud_path(cx, cy, size, level, phase)
    top, mid, low = theme.CLOUD
    p.save()
    p.setOpacity(opacity)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)

    if mode == 'listening':
        k = (phase * 0.22) % 1.0
        ring = cloud_path(cx, cy, size * (1.04 + 0.28 * k), level, phase)
        p.strokePath(ring, QPen(_rgba(theme.HALO, (1 - k) * (76 + 94 * level)), 1.0))
    for width, alpha in ((0.17, 6), (0.10, 10), (0.05, 18)):
        pen = QPen(_rgba(theme.SHADOW, alpha), size * width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.strokePath(path.translated(0, size * 0.035), pen)

    body = QLinearGradient(0, cy - size * 0.40, 0, cy + size * 0.36)
    body.setColorAt(0.0, _rgba(top, 255 if theme.SOLID else 235))
    body.setColorAt(0.56, _rgba(mid, 255 if theme.SOLID else 198))
    body.setColorAt(0.9, _rgba(low, 255 if theme.SOLID else 225))
    body.setColorAt(1, _rgba(mid, 255 if theme.SOLID else 247))
    p.fillPath(path, body)
    p.setClipPath(path)
    bounds = path.boundingRect()
    gloss = QRadialGradient(cx - size * 0.16, cy - size * 0.27, size * 0.42)
    gloss.setColorAt(0.0, QColor(255, 255, 255, 84))
    gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.fillRect(bounds, gloss)
    if not theme.SOLID:
        # Highlight the bevel on the lit side without washing out the pointer.
        reflection = QLinearGradient(bounds.topLeft(), bounds.bottomRight())
        reflection.setColorAt(0, QColor(255, 255, 255, 246))
        reflection.setColorAt(.58, QColor(255, 255, 255, 0))
        reflection.setColorAt(1, QColor(255, 255, 255, 120))
        p.strokePath(path, QPen(reflection, max(2.5, size * .105)))
    if mode in ('working', 'thinking'):                                  # a band of light sweeps across
        k = (phase * 0.22) % 1.6 - 0.3
        x0 = bounds.left() + bounds.width() * k
        sweep = QLinearGradient(x0 - size * 0.22, bounds.top(), x0 + size * 0.22, bounds.bottom())
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.5, QColor(255, 255, 255, 120))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(bounds, sweep)
    p.setClipping(False)
    rim = QLinearGradient(0, bounds.top(), 0, bounds.bottom())
    rim.setColorAt(0, QColor(255, 255, 255, 226))
    rim.setColorAt(1, _rgba(theme.SHADOW, 105))
    p.strokePath(path, QPen(rim, max(0.65, size * 0.019)))

    if not arrow:                                                        # the pointer is out working: its seat stays
        seat = QRadialGradient(cx, cy + size * 0.04, size * 0.17)
        seat.setColorAt(0.0, _rgba(theme.SHADOW, 95))
        seat.setColorAt(1.0, _rgba(theme.SHADOW, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(seat)
        p.drawEllipse(QPointF(cx, cy + size * 0.04), size * 0.17, size * 0.17)
    if arrow:
        h = size * 0.355 * arrow_scale
        nudge = math.sin(phase * 1.7) * size * 0.012 if mode in ('working', 'thinking') else 0.0   # the pointer is busy
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.MAGENTA))
        p.drawPath(arrow_path(cx - h * 0.46 + nudge, cy - h * 0.40 + nudge, h))
    p.restore()


def paint_agent_cursor(p, x, y, height=22, scale=1.0, opacity=1.0):
    """Iris's own pointer: black rounded kite, thick white edge, soft shadow."""
    if opacity <= 0.01:
        return
    height *= scale
    edge = max(1.6, height * _ARROW_EDGE)
    p.save()
    p.setOpacity(opacity)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    outline = arrow_path(x, y, height, grow=edge)
    for spread, alpha in ((5.0, 9), (3.0, 15), (1.5, 24)):               # soft shadow below
        p.setBrush(QColor(0, 0, 0, alpha))
        p.drawPath(arrow_path(x, y + height * 0.08, height, grow=edge + spread * height / 34))
    p.setBrush(QColor(255, 255, 255))
    p.drawPath(outline)
    p.setBrush(QColor(8, 8, 10))
    p.drawPath(arrow_path(x, y, height))
    p.restore()


def paint_mic(p, cx, cy, size, color, level=None):
    """Microphone glyph; with `level` it becomes a live meter (five bars)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if level is not None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        for i, weight in enumerate((0.45, 0.8, 1.0, 0.8, 0.45)):
            h = size * (0.22 + 0.78 * min(1.0, level * 1.4) * weight)
            p.drawRoundedRect(QRectF(cx - size * 0.5 + i * size * 0.22, cy - h / 2, size * 0.13, h),
                              size * 0.065, size * 0.065)
    else:
        pen = QPen(color, max(1.3, size * 0.09))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        w = size * 0.34
        p.drawRoundedRect(QRectF(cx - w / 2, cy - size * 0.50, w, size * 0.62), w / 2, w / 2)
        p.drawArc(QRectF(cx - size * 0.31, cy - size * 0.28, size * 0.62, size * 0.62), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, cy + size * 0.34), QPointF(cx, cy + size * 0.52))
    p.restore()


def paint_stop(p, cx, cy, diameter, hover=False):
    """Contrasting disc with a rounded square: the stop button."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    disc = QColor(theme.TEXT) if theme.GLASS_BOTTOM.lightness() > 128 else QColor('#FFFFFF')
    disc.setAlpha(255 if hover else 238)
    p.setBrush(disc)
    p.drawEllipse(QPointF(cx, cy), diameter / 2, diameter / 2)
    side = diameter * 0.36
    p.setBrush(QColor(theme.GLASS_BOTTOM.red(), theme.GLASS_BOTTOM.green(), theme.GLASS_BOTTOM.blue()))
    p.drawRoundedRect(QRectF(cx - side / 2, cy - side / 2, side, side), side * 0.24, side * 0.24)
    p.restore()


def app_icon():
    """Explorer, taskbar, tray and windows all use the same multi-resolution tile."""
    folder = pathlib.Path(sys.executable).parent if getattr(sys, 'frozen', False) else (
        pathlib.Path(__file__).resolve().parents[2] / 'packaging')
    return QIcon(str(folder / 'iris.ico'))
