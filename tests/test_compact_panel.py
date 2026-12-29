"""The small launcher should stay usable even when parked in a corner."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from conftest import pump, wait_until
from iris.ui import theme


def test_rose_available_and_compact(iris):
    app = iris.start(theme='rose')
    panel = app.panel
    assert theme.NAME == 'rose' and theme.PINK in theme.QSS
    assert app.open_settings().values()['theme'] == 'rose'
    assert 38 <= panel.cloud_rect().width() <= 46
    panel.set_mode('listening')
    assert 46 <= panel.cloud_rect().width() <= 55
    assert panel.pill_rect().height() == 28
    assert panel.stop_rect().width() >= 24
    assert panel._target(panel.stop_rect().center()) == 'stop'


def test_compact_composer_controls_and_typing(iris):
    panel = iris.start(theme='rose').panel
    panel.calm = True
    panel.open_composer()
    panel.set_mode('listening')
    pump()
    assert panel.composer_rect().width() <= 240
    for text in ('', 'Öffne den Rechner', 'eins\nzwei\ndrei\nvier', 'Text ' * 60):
        panel.editor.setPlainText(text)
        pump()
        assert panel.composer_rect().width() == 238
        assert panel.composer_rect().height() == 36
        assert panel.editor.toPlainText() == text
        assert panel.editor.geometry().right() < panel.mic_rect().left()
        assert panel.mic_rect().right() < panel.stop_rect().left()
        for button in (panel.mic_rect(), panel.stop_rect()):
            assert button.width() >= 24 and panel.composer_rect().contains(button)
        if text.startswith('Text '):
            assert panel.editor.horizontalScrollBar().maximum() > 0
            assert panel.editor.verticalScrollBar().maximum() == 0
        if text.count('\n') == 3:
            # Multiple lines now scroll within the same capsule. Both ends must be reachable.
            bar = panel.editor.verticalScrollBar()
            assert bar.maximum() > 0
            panel.editor.moveCursor(panel.editor.textCursor().MoveOperation.End)
            panel.editor.ensureCursorVisible()
            assert panel.editor.viewport().rect().intersects(panel.editor.cursorRect())
            assert bar.value() > 0
            panel.editor.moveCursor(panel.editor.textCursor().MoveOperation.Start)
            panel.editor.ensureCursorVisible()
            assert bar.value() == 0


def test_panel_stays_on_screen_and_restores_its_position(iris):
    panel = iris.start().panel
    panel.calm = True
    area = panel.screen().availableGeometry()
    for edge in (area.bottomRight() - QPoint(48, 48), area.topLeft() + QPoint(48, 48)):
        panel.place((edge.x() - panel.width() // 2, edge.y() - 54))
        home = panel.cloud_center()
        panel.open_composer()
        panel.editor.setPlainText('Mein Auftrag ' * 12)
        panel.set_mode('working')
        panel.set_status('Arbeite ' * 12)
        panel.show_notice('Eine Antwort ' * 24)
        pump()
        for rect in (panel.composer_rect(), panel.pill_rect(), panel.notice_rect()):
            assert area.contains(rect.toAlignedRect().translated(panel.pos()))
        panel.close_composer()
        panel.show_notice('')
        panel.set_mode('idle')
        pump()
        assert panel.cloud_center() == home
        panel.editor.clear()


def test_quick_clear_keeps_compact_size(iris):
    panel = iris.start().panel
    panel.calm = False
    panel.open_composer()
    wait_until(panel.editor.hasFocus)
    QTest.keyClick(panel.editor, Qt.Key.Key_A)
    QTest.keyClick(panel.editor, Qt.Key.Key_Backspace)
    pump(300)
    assert panel.composer_rect().width() == 238 and panel.editor.toPlainText() == ''


def test_light_rose_is_distinct_and_keeps_controls_legible(iris):
    from PySide6.QtGui import QPalette
    app = iris.start(theme='rose')
    assert theme.NAME == 'rose' and theme.PINK in theme.QSS
    assert app.open_settings().values()['theme'] == 'rose'
    assert theme.CLOUD[1][0] > theme.CLOUD[1][2] > theme.CLOUD[1][1] >= 175
    assert theme.CLOUD != theme.PALETTES['pink']['cloud']
    assert min(theme.GLASS_BOTTOM.lightness(), theme.PILL.lightness()) > 210
    assert max(theme.TEXT.lightness(), theme.TEXT_DIM.lightness()) < 100
    assert app.panel.editor.palette().color(QPalette.ColorRole.PlaceholderText).lightness() < 128
    assert theme.overlay_plate(215).lightness() < 100
