"""Check material opacity independently of desktop colours and display scale."""
import pytest
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter

from iris.ui import theme


@pytest.mark.parametrize('solid', [False, True])
def test_glass_preferences_and_edges(iris, monkeypatch, solid):
    monkeypatch.setattr(theme, '_solid_surfaces', lambda: solid)
    panel = iris.start(theme='rose').panel
    image = QImage(260, 60, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as p:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        panel._glass(p, QRectF(11, 12, 238, 36), 18, True)
    assert image.pixelColor(0, 0).alpha() == 0
    centre = image.pixelColor(130, 30)
    assert centre.red() > centre.blue() > centre.green()
    if solid:
        assert centre.alpha() == 255
    else:
        assert 190 <= centre.alpha() < 240
    assert image.pixelColor(130, 13).lightness() > image.pixelColor(130, 40).lightness()
    assert ('QWidget#settingsPage' in theme.QSS) == (not solid)


def test_close_and_reopen_before_first_animation_frame(iris):
    from conftest import pump

    panel = iris.start(theme='rose').panel
    panel.calm = False
    panel.editor.setPlainText('Entwurf')
    for _ in range(3):
        panel.open_composer()
        pump(250)
        assert panel.editor.isVisible() and panel.close_button.isVisible()
        assert panel.editor.toPlainText() == 'Entwurf'
        panel.close_button.click()
        assert not panel.isVisible()
