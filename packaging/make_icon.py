"""Write the app icon (the cloud in the active look) as a multi-size .ico: python packaging/make_icon.py OUT.ico"""
import io, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image
from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication
from iris.ui import art, theme

app = QApplication([])
theme.apply('blue')
pm = QPixmap(256, 256)
pm.fill(Qt.GlobalColor.transparent)
p = QPainter(pm)
art.paint_cloud(p, 128, 128, 232, phase=2.0)
p.end()
buf = QBuffer()
buf.open(QBuffer.OpenModeFlag.ReadWrite)
pm.save(buf, 'PNG')
Image.open(io.BytesIO(bytes(buf.data()))).save(sys.argv[1], sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(sys.argv[1])
