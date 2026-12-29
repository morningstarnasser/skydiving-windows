"""The Tray command and the floating close button share one stop action."""
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from conftest import wait_until


def test_tray_commands_and_close_button(iris):
    app = iris.start(theme='rose', ui_language='en', show_cloud=False)
    panel = app.panel
    menu = app.create_tray_menu()
    show, stop = menu.actions()
    button = panel.close_button
    assert button.isHidden()
    for use_button in (True, False):
        menu.aboutToShow.emit()
        assert show.isVisible() and show.text() == 'Show Composer' and not stop.isVisible()
        show.trigger()
        wait_until(button.isVisible)
        assert panel.is_open
        menu.aboutToShow.emit()
        assert not show.isVisible() and stop.isVisible()
        assert stop.text() == button.accessibleName() == 'Stop Iris and Hide Composer'
        panel.editor.setPlainText('Draft')
        assert panel.composer_rect().width() == 238
        assert panel.mask().contains(button.geometry())
        assert button.geometry().right() < panel.editor.geometry().left()
        if use_button:
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        else:
            stop.trigger()
        wait_until(lambda: panel._t == 0)
        assert not panel.isVisible() and not panel.is_open and button.isHidden()
        assert panel.editor.toPlainText() == 'Draft'


def test_tray_keeps_displayed_action(iris):
    app = iris.start()
    menu = app.create_tray_menu()
    show, stop = menu.actions()
    assert show.text() == 'Eingabe anzeigen'
    app.panel.open_composer()
    show.trigger()
    assert app.panel.is_open
    menu.aboutToShow.emit()
    app.panel.close_composer()
    stop.trigger()
    assert not app.panel.is_open and not app.panel.isVisible()


def test_hide_removes_cloud_and_stays_hidden_until_reopened(iris):
    app = iris.start(show_cloud=True, ui_language='en')
    panel = app.panel
    menu = app.create_tray_menu()
    panel.open_composer()
    wait_until(panel.close_button.isVisible)
    panel.show_notice('Previous reply', 0)
    menu.aboutToShow.emit()
    assert menu.actions()[1].isVisible()
    menu.actions()[1].trigger()
    wait_until(lambda: panel._t == 0)
    assert not panel.isVisible()
    app._task_finished(0, 'gestoppt', '')
    panel.set_mode('idle')
    panel.set_update('9.0')
    assert not panel.isVisible()
    assert app.cfg['show_cloud']
    menu.aboutToShow.emit()
    assert menu.actions()[0].text() == 'Show Composer'
    menu.actions()[0].trigger()
    wait_until(panel.close_button.isVisible)
    assert not panel.notice
    panel.close_button.click()
    assert not panel.isVisible()


def test_folded_cloud_can_be_hidden_without_starting_another_session(iris):
    app = iris.start(show_cloud=True)
    menu = app.create_tray_menu()
    show, stop = menu.actions()
    assert show.isVisible() and stop.isVisible()
    stop.trigger()
    menu.aboutToShow.emit()
    assert show.isVisible() and not stop.isVisible() and not app.panel.isVisible()
    app.toggle_composer()
    wait_until(app.panel.close_button.isVisible)
    assert app.panel.isVisible()


def test_windows_icon_has_a_rose_cloud_on_a_rounded_tile():
    from pathlib import Path
    from PIL import Image

    with Image.open(Path(__file__).resolve().parents[1] / 'packaging' / 'iris.ico') as icon:
        pixels = icon.convert('RGBA').resize((100, 100))
    assert pixels.getpixel((2, 2))[3] == 0
    assert pixels.getpixel((15, 50))[3] > 245
    r, g, b, a = pixels.getpixel((31, 57))
    assert a > 245 and r > b > g > 145
