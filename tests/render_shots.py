"""Render every Iris view to PNG for a visual check: python tests/render_shots.py [out_dir]

Uses a throw-away IRIS_HOME, so the real settings and data stay untouched.
"""
import os, pathlib, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ['IRIS_HOME'] = tempfile.mkdtemp(prefix='iris-shots-')

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter
from PySide6.QtWidgets import QApplication
from iris import config
from iris.store import Store
from iris.ui.launcher import LauncherPanel
from iris.ui.onboarding import Onboarding
from iris.ui.overlay import Overlay
from iris.ui.settings import SettingsWindow


def on_backdrop(widget, path, crop=None):
    """Grab a translucent widget and lay it over a desktop-like gradient."""
    shot = widget.grab().toImage()
    if crop:
        shot = shot.copy(*crop)
    out = QImage(shot.size(), QImage.Format.Format_ARGB32)
    p = QPainter(out)
    grad = QLinearGradient(0, 0, shot.width(), shot.height())
    grad.setColorAt(0, QColor('#1D2B64'))
    grad.setColorAt(0.6, QColor('#7E5AA6'))
    grad.setColorAt(1, QColor('#F8B195'))
    p.fillRect(out.rect(), grad)
    p.drawImage(0, 0, shot)
    p.end()
    out.save(str(path))
    print(path)


def main():
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / 'data' / 'shots')
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    cfg = config.load()
    store = Store(config.data_dir() / 'iris.db')
    store.remember('Alex möchte Antworten auf Deutsch.')

    panel = LauncherPanel(lambda: [])
    panel.calm = True
    panel._phase = 2.0
    panel.show()
    crop = (40, 0, 580, 240)
    on_backdrop(panel, out / '1_wolke.png', crop)
    panel.open_composer()
    app.processEvents()
    panel.editor.setPlainText('Öffne den Rechner')
    app.processEvents()
    on_backdrop(panel, out / '2_eingabe.png', crop)
    panel.editor.clear()
    panel.set_mode('working')
    panel.set_status('Öffne den Rechner')
    app.processEvents()
    on_backdrop(panel, out / '3_eingabe_arbeitet.png', crop)
    panel.close_composer()
    app.processEvents()
    on_backdrop(panel, out / '4_arbeitet.png', crop)
    panel.set_status('')
    panel.set_mode('listening')
    panel.set_level(0.7)
    panel._shown_level = 0.7
    app.processEvents()
    on_backdrop(panel, out / '5_hoert_zu.png', crop)
    panel.set_mode('idle')
    panel.show_notice('Der Rechner ist offen. 128 mal 7 ergibt 896.', 0)
    app.processEvents()
    on_backdrop(panel, out / '6_antwort.png', crop)
    panel.close()

    overlay = Overlay()
    overlay.setGeometry(0, 0, 640, 360)
    for shape in ({'shape': 'circle', 'x': 150, 'y': 150, 'r': 60, 'color': '#FF5FA2'},
                  {'shape': 'arrow', 'x': 300, 'y': 260, 'x2': 420, 'y2': 180, 'color': '#FFD84D'},
                  {'shape': 'box', 'x': 440, 'y': 60, 'x2': 600, 'y2': 150, 'color': '#5AB8FF'},
                  {'shape': 'label', 'x': 250, 'y': 60, 'text': 'Hier klicken', 'color': '#FF5FA2'}):
        overlay.add_shape(shape)
    overlay.move_cursor(420, 180)
    app.processEvents()
    on_backdrop(overlay, out / '7_overlay.png')
    overlay.close()

    settings = SettingsWindow(cfg, store)
    settings.show()
    for row, name in enumerate(('allgemein', 'agenten', 'stimme', 'steuerung', 'aufzeichnungen', 'gedaechtnis')):
        settings.nav.setCurrentRow(row)
        app.processEvents()
        settings.grab().save(str(out / f'8_einstellungen_{name}.png'))
    settings.close()

    intro = Onboarding(cfg, mic_check=lambda: ['Tischmikrofon'])
    intro.show()
    for index in range(intro.pages.count()):
        intro.go(index)
        app.processEvents()
        intro.grab().save(str(out / f'9_einfuehrung_{index + 1}.png'))
    intro.close()
    store.close()


if __name__ == '__main__':
    main()
