"""Render docs/card.png and docs/demo.gif from the real interface widgets: python tools/make_media.py

The backdrop and the little calculator are drawn here; panel, cloud, pointer and notes are the
application's own painting code, so the pictures show what the app really looks like.
"""
import math, os, pathlib, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ['IRIS_HOME'] = tempfile.mkdtemp(prefix='iris-media-')

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication
from iris import i18n
from iris.ui import art, theme
from iris.ui.launcher import LauncherPanel, CX, CLOUD_Y, W as PANEL_W

FW, FH, FPS = 720, 420, 14
PANEL_X = (FW - PANEL_W) // 2
KEYS = ['7', '8', '9', '÷', '4', '5', '6', '×', '1', '2', '3', '−', '0', '.', '=', '+']
CALC = QRectF(250, 150, 220, 250)


def key_rect(label):
    i = KEYS.index(label)
    return QRectF(CALC.x() + 12 + (i % 4) * 50, CALC.y() + 78 + (i // 4) * 42, 44, 36)


def backdrop(p):
    sky = QLinearGradient(0, 0, FW, FH)
    sky.setColorAt(0.0, QColor('#141C3F'))
    sky.setColorAt(0.55, QColor('#3B3F8F'))
    sky.setColorAt(1.0, QColor('#E79C8A'))
    p.fillRect(0, 0, FW, FH, sky)
    glow = QRadialGradient(FW * 0.78, FH * 0.95, FW * 0.5)
    glow.setColorAt(0.0, QColor(255, 196, 150, 120))
    glow.setColorAt(1.0, QColor(255, 196, 150, 0))
    p.fillRect(0, 0, FW, FH, glow)


def calculator(p, display, opacity, pressed=None):
    if opacity <= 0:
        return
    p.save()
    p.setOpacity(opacity)
    body = QPainterPath()
    body.addRoundedRect(CALC, 14, 14)
    p.fillPath(body.translated(0, 6), QColor(0, 0, 0, 60))
    p.fillPath(body, QColor('#20263F'))
    p.strokePath(body, QPen(QColor(255, 255, 255, 40), 1))
    for i, colour in enumerate(('#FF5F57', '#FEBC2E', '#28C840')):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(colour))
        p.drawEllipse(QPointF(CALC.x() + 16 + i * 14, CALC.y() + 14), 4.5, 4.5)
    screen = QRectF(CALC.x() + 12, CALC.y() + 28, CALC.width() - 24, 40)
    p.setBrush(QColor('#11162B'))
    p.drawRoundedRect(screen, 8, 8)
    p.setPen(QColor('#F4F8FF'))
    p.setFont(theme.font(24, theme.QFont.Weight.DemiBold))
    p.drawText(screen.adjusted(8, 0, -10, 0), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), display)
    p.setFont(theme.font(15))
    for label in KEYS:
        r = key_rect(label)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor('#5B8CFF') if label == pressed else QColor('#3D9BFF') if label == '=' else QColor('#2E3658'))
        p.drawRoundedRect(r, 8, 8)
        p.setPen(QColor('#F4F8FF'))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), label)
    p.restore()


def ease(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return QPointF(a.x() + (b.x() - a.x()) * u, a.y() + (b.y() - a.y()) * u)


def frames():
    panel = LauncherPanel(lambda: [])
    panel.calm = True
    cloud = QPointF(PANEL_X + CX, CLOUD_Y)
    request = 'Open the calculator and work out 128 × 7'
    presses = ['1', '2', '8', '×', '7', '=']
    shows = ['1', '12', '128', '128 ×', '7', '896']
    total = int(8.6 * FPS)
    for n in range(total):
        s = n / FPS
        panel._phase = 1.0 + s * 2.4
        panel.arrow_out, panel._arrow_scale, pointer, ripple, pressed = False, 1.0, None, None, None
        display, calc_alpha, note = '0', 0.0, ''
        if s < 0.7:                                               # the cloud at rest
            panel.is_open, panel.mode, panel.status, panel._t, panel._wide = False, 'idle', '', 0.0, 0.0
            panel.editor.setPlainText('')
        elif s < 2.9:                                             # composer opens, the request is typed
            panel.is_open, panel.mode = True, 'idle'
            panel._t = ease((s - 0.7) / 0.3)
            typed = request[:int(max(0.0, s - 1.05) / 1.5 * len(request))]
            panel._wide = ease((s - 1.05) / 0.2) if typed else 0.0
            panel.editor.setPlainText(typed)
            panel.editor.setVisible(panel._t > 0.9)
        else:
            if panel.is_open:
                panel.is_open = False
                panel.editor.hide()
                panel.editor.setPlainText('')
            panel._t, panel._wide = 1 - ease((s - 2.9) / 0.25), 0.0
            panel.mode = 'working' if s < 7.2 else 'idle'
            panel.status = 'Opening the calculator' if s < 4.0 else 'Working out 128 × 7'
            calc_alpha = ease((s - 3.2) / 0.4)
            start = 3.9
            if s >= start - 0.35 and s < 6.9:
                panel.arrow_out = True
                step = (s - start) / 0.42
                if step < 0:                                      # the pointer leaves the cloud
                    u = ease((s - (start - 0.35)) / 0.35)
                    pointer = lerp(cloud, key_rect(presses[0]).center(), u) - QPointF(0, math.sin(math.pi * u) * 36)
                    pointer = (pointer, 0.45 + 0.55 * u)
                elif step < len(presses):
                    i, part = int(step), step - int(step)
                    here = key_rect(presses[i]).center()
                    nxt = key_rect(presses[min(i + 1, len(presses) - 1)]).center()
                    pos = here if part < 0.45 else lerp(here, nxt, ease((part - 0.45) / 0.55))
                    dip = 1 - 0.16 * math.sin(math.pi * min(1.0, part / 0.3)) if part < 0.3 else 1.0
                    pointer = (pos, dip)
                    if part < 0.45:
                        ripple, pressed = (here, part / 0.45), presses[i]
                    display = shows[i]
                else:                                             # the pointer flies home
                    u = ease((s - (start + len(presses) * 0.42)) / 0.4)
                    home = lerp(key_rect('=').center(), cloud, u) - QPointF(0, math.sin(math.pi * u) * 36)
                    pointer, display = (home, 1.0 - 0.55 * u), '896'
                    if u >= 1:
                        pointer, panel.arrow_out = None, False
            if s >= start + len(presses) * 0.42:
                display = '896'
            if s >= 6.9:
                panel.arrow_out = False
                panel._arrow_scale = 0.35 + 0.65 * min(1.0, ease((s - 6.9) / 0.25) * 1.08)
            if 7.2 <= s:
                note = '128 × 7 = 896'
        panel.notice = note
        panel._layout()
        shot = panel.grab().toImage()

        frame = QImage(FW, FH, QImage.Format.Format_ARGB32)
        p = QPainter(frame)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        backdrop(p)
        calculator(p, display, calc_alpha, pressed)
        p.drawImage(PANEL_X, 0, shot)
        if ripple:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(theme.accent(int(220 * (1 - ripple[1]))), 3))
            p.drawEllipse(ripple[0], 5 + 18 * ripple[1], 5 + 18 * ripple[1])
        if pointer:
            art.paint_agent_cursor(p, pointer[0].x(), pointer[0].y(), 22, scale=pointer[1])
        p.end()
        yield frame


def to_pil(image):
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    return Image.frombuffer('RGBA', (image.width(), image.height()), bytes(image.constBits()), 'raw', 'RGBA', 0, 1).convert('RGB')


def card(path):
    w, h = 1280, 640
    image = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    sky = QLinearGradient(0, 0, w, h)
    sky.setColorAt(0.0, QColor('#0F1736'))
    sky.setColorAt(0.6, QColor('#343A8C'))
    sky.setColorAt(1.0, QColor('#E79C8A'))
    p.fillRect(0, 0, w, h, sky)
    art.paint_cloud(p, 250, 300, 300, level=0.5, phase=2.0, mode='listening')
    art.paint_agent_cursor(p, 420, 380, 64)
    p.setPen(QColor('#F4F8FF'))
    p.setFont(theme.font(78, theme.QFont.Weight.Bold))
    p.drawText(QRectF(520, 170, 720, 100), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), 'Skydiving Windows')
    p.setFont(theme.font(31, theme.QFont.Weight.Normal))
    p.setPen(QColor(232, 238, 255, 225))
    p.drawText(QRectF(524, 280, 700, 110), int(Qt.TextFlag.TextWordWrap), 'Talk or type. It sees your screen, clicks and types for you, and shows you things right on the desktop.')
    p.setFont(theme.font(22))
    x = 524
    for chip in ('Voice session', 'All monitors', 'Own pointer', 'Memory'):
        width = p.fontMetrics().horizontalAdvance(chip) + 36
        pill = QPainterPath()
        pill.addRoundedRect(QRectF(x, 430, width, 46), 23, 23)
        p.fillPath(pill, QColor(88, 96, 168, 210))
        p.strokePath(pill, QPen(QColor(255, 255, 255, 60), 1.2))
        p.setPen(QColor('#F4F8FF'))
        p.drawText(QRectF(x, 430, width, 46), int(Qt.AlignmentFlag.AlignCenter), chip)
        x += width + 14
    p.end()
    to_pil(image).save(path)


def main():
    app = QApplication(sys.argv)
    i18n.set_language('en')
    theme.apply('blue')
    docs = ROOT / 'docs'
    docs.mkdir(exist_ok=True)
    card(docs / 'card.png')
    pictures = [to_pil(f) for f in frames()]
    palette = pictures[len(pictures) // 2].quantize(colors=128, method=Image.Quantize.MEDIANCUT)
    stills = [im.quantize(palette=palette, dither=Image.Dither.NONE) for im in pictures]
    stills[0].save(docs / 'demo.gif', save_all=True, append_images=stills[1:], duration=int(1000 / FPS), loop=0, optimize=True)
    for name, index in (('demo_typing', int(2.4 * FPS)), ('demo_working', int(5.0 * FPS)), ('demo_answer', int(7.9 * FPS))):
        pictures[index].save(docs / f'{name}.png')
    print(len(pictures), 'frames,', (docs / 'demo.gif').stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    main()
