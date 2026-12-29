"""Build Iris's shared Windows icon with python packaging/make_icon.py OUT.ico."""
import io, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image
from PySide6.QtCore import QBuffer, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication
from iris.ui import art, theme


def render():
    theme.apply('rose')
    pm = QPixmap(1024, 1024)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(100, 100, 824, 824), 190, 190)
    base = QLinearGradient(395, 100, 640, 920)
    base.setColorAt(0, QColor('#713452'))
    base.setColorAt(.58, QColor('#451931'))
    base.setColorAt(1, QColor('#290F22'))
    p.fillPath(tile, base)
    glow = QRadialGradient(500, 490, 417)
    glow.setColorAt(0, QColor(255, 131, 181, 205))
    glow.setColorAt(1, QColor(255, 131, 181, 0))
    p.fillPath(tile, glow)
    edge = QLinearGradient(512, 100, 512, 924)
    edge.setColorAt(0, QColor(255, 232, 243, 128))
    edge.setColorAt(1, QColor(255, 210, 235, 20))
    p.strokePath(tile, QPen(edge, 8))
    art.paint_cloud(p, 512, 527, 664)
    p.end()
    return pm


if __name__ == '__main__':
    app = QApplication([])
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.ReadWrite)
    render().save(buf, 'PNG')
    Image.open(io.BytesIO(bytes(buf.data()))).save(sys.argv[1], format='ICO', sizes=[(px, px) for px in (16, 24, 32, 48, 64, 128, 256)])
    print(sys.argv[1])
