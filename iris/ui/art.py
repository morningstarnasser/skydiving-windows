"""Iris's own artwork, drawn in code: the pink cumulus cloud, the pointer arrow and small icons."""
import math
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen,
                           QPixmap, QPolygonF, QRadialGradient)
from . import theme

# Cumulus built from a rounded base and four bumps, in units of half the cloud width.
_BUMPS = [(-0.50, 0.08, 0.36), (-0.10, -0.24, 0.50), (0.42, -0.06, 0.40), (0.68, 0.20, 0.27)]
_BASE = (-0.88, 0.04, 1.84, 0.54, 0.27)          # x, y, w, h, corner radius
# Kite-shaped pointer: tip top-left, right wing, inner notch, lower wing (in units of its height).
# Fitted against the outline in the reference video: these values cover it to 97 % (the first guess reached 81 %).
_ARROW = [(0.0, 0.0), (1.0, 0.34), (0.48, 0.44), (0.33, 1.0)]
_ARROW_ASPECT, _ARROW_ROUND, _ARROW_EDGE = 0.944, 0.16, 0.074      # width / height, corner radius, white edge


def cloud_path(cx, cy, size, level=0.0, phase=0.0):
    """Cloud outline, `size` pixels wide. `level` (0..1) swells the bumps with the voice."""
    s = size / 1.84
    cy = cy + 0.06 * s
    x, y, w, h, r = _BASE
    path = QPainterPath()
    path.addRoundedRect(QRectF(cx + x * s, cy + y * s, w * s, h * s), r * s, r * s)
    for i, (bx, by, br) in enumerate(_BUMPS):
        swell = 1 + 0.016 * math.sin(phase + i * 1.9) + level * 0.24 * (0.55 + 0.45 * math.sin(phase * 3.1 + i * 2.3))
        bump = QPainterPath()
        bump.addEllipse(QPointF(cx + bx * s, cy + by * s), br * s * swell, br * s * swell)
        path = path.united(bump)
    return path.simplified()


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

    It floats and breathes while idle, sends out rings and swells with the voice while listening,
    and a band of light sweeps across it while Iris works.
    """
    if opacity <= 0.01:
        return
    cy += math.sin(phase * 0.9) * size * 0.022                          # floating
    path = cloud_path(cx, cy, size, level, phase)
    top, mid, low = theme.CLOUD
    p.save()
    p.setOpacity(opacity)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)

    if mode == 'listening':                                              # rings travelling outwards
        for i in range(2):
            k = (phase * 0.16 + i * 0.5) % 1.0
            ring = cloud_path(cx, cy, size * (1.05 + 0.55 * k), 0.0, phase)
            strength = (1 - k) * (70 + 150 * min(1.0, level * 1.5))
            p.strokePath(ring, QPen(_rgba(theme.HALO, strength), max(1.2, size * 0.035 * (1 - k * 0.5))))
    glow = 0.10 + (0.30 * level if mode == 'listening' else 0.08 * (0.5 + 0.5 * math.sin(phase * 1.3)) if mode != 'idle' else 0.0)
    if glow > 0.02:                                                      # soft light around the cloud
        halo = QRadialGradient(cx, cy, size * (0.66 + 0.30 * level))
        halo.setColorAt(0.0, _rgba(theme.HALO, 255 * min(0.55, glow * 1.6)))
        halo.setColorAt(1.0, _rgba(theme.HALO, 0))
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), size * 0.98, size * 0.98)

    for width, alpha in ((0.20, 12), (0.13, 20), (0.07, 32)):           # drop shadow
        pen = QPen(_rgba(theme.SHADOW, alpha), size * width)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.strokePath(path.translated(0, size * 0.045), pen)

    body = QLinearGradient(0, cy - size * 0.40, 0, cy + size * 0.36)
    body.setColorAt(0.0, _rgba(top, 238))
    body.setColorAt(0.42, _rgba(mid, 234))
    body.setColorAt(1.0, _rgba(low, 242))
    p.fillPath(path, body)
    p.setClipPath(path)
    bounds = path.boundingRect()
    s = size / 1.84
    for i, (bx, by, br) in enumerate(_BUMPS):                            # each bump catches its own light
        drift = math.sin(phase * 0.6 + i) * 0.04
        light = QRadialGradient(cx + (bx - 0.10 + drift) * s, cy + (by - 0.14) * s, br * s * 0.95)
        light.setColorAt(0.0, QColor(255, 255, 255, 100))
        light.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(bounds, light)
    gloss = QRadialGradient(cx - size * (0.14 - 0.05 * math.sin(phase * 0.5)), cy - size * 0.26, size * 0.34)
    gloss.setColorAt(0.0, QColor(255, 255, 255, 155))
    gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.fillRect(bounds, gloss)
    shade = QLinearGradient(0, cy + size * 0.08, 0, cy + size * 0.40)
    shade.setColorAt(0.0, _rgba(theme.SHADOW, 0))
    shade.setColorAt(1.0, _rgba(theme.SHADOW, 110))
    p.fillRect(bounds, shade)
    if mode in ('working', 'thinking'):                                  # a band of light sweeps across
        k = (phase * 0.22) % 1.6 - 0.3
        x0 = bounds.left() + bounds.width() * k
        sweep = QLinearGradient(x0 - size * 0.22, bounds.top(), x0 + size * 0.22, bounds.bottom())
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.5, QColor(255, 255, 255, 120))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(bounds, sweep)
    p.strokePath(path, QPen(QColor(255, 255, 255, 195), max(1.8, size * 0.05)))    # glass rim
    p.setClipping(False)

    if not arrow:                                                        # the pointer is out working: its seat stays
        seat = QRadialGradient(cx, cy + size * 0.04, size * 0.17)
        seat.setColorAt(0.0, _rgba(theme.SHADOW, 95))
        seat.setColorAt(1.0, _rgba(theme.SHADOW, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(seat)
        p.drawEllipse(QPointF(cx, cy + size * 0.04), size * 0.17, size * 0.17)
    if arrow:
        h = size * 0.40 * arrow_scale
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
        pen = QPen(color, max(1.6, size * 0.09))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        w = size * 0.34
        p.drawRoundedRect(QRectF(cx - w / 2, cy - size * 0.50, w, size * 0.62), w / 2, w / 2)
        p.drawArc(QRectF(cx - size * 0.31, cy - size * 0.28, size * 0.62, size * 0.62), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, cy + size * 0.34), QPointF(cx, cy + size * 0.52))
    p.restore()


def paint_stop(p, cx, cy, diameter, hover=False):
    """White disc with a rounded square: the stop button."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 255 if hover else 238))
    p.drawEllipse(QPointF(cx, cy), diameter / 2, diameter / 2)
    side = diameter * 0.36
    p.setBrush(QColor(theme.GLASS_BOTTOM.red(), theme.GLASS_BOTTOM.green(), theme.GLASS_BOTTOM.blue()))
    p.drawRoundedRect(QRectF(cx - side / 2, cy - side / 2, side, side), side * 0.24, side * 0.24)
    p.restore()


def app_icon():
    icon = QIcon()
    for px in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        paint_cloud(painter, px / 2, px / 2, px * 0.90, arrow=px >= 24)
        painter.end()
        icon.addPixmap(pm)
    return icon
