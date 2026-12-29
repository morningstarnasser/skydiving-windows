"""The button in the Windows taskbar: it opens the composer and survives "Close window"."""
from PySide6.QtCore import Qt

from conftest import pump, wait_until


def test_taskbar_button_reports_a_press_and_folds_away_again(iris):
    from iris.ui import art
    from iris.ui.taskbar import TaskbarButton
    iris.start()
    button, presses, closes = TaskbarButton(art.app_icon()), [], []
    button.clicked.connect(lambda: presses.append(1))
    button.close_requested.connect(lambda: closes.append(1))
    try:
        pump(60)
        assert button.isMinimized() and button.windowTitle() == 'Iris' and not button.windowIcon().isNull()
        assert button.windowType() == Qt.WindowType.Window            # a tool window would get no taskbar button
        button.showNormal()                                           # what a press on the taskbar button does
        wait_until(lambda: presses == [1] and button.isMinimized(), what='the press to be reported and the window folded away')
        button.showNormal()
        wait_until(lambda: presses == [1, 1] and button.isMinimized(), what='the second press')
        button.close()                                                # "Close window" in the button's menu
        pump(60)
        assert closes == [1] and button.isMinimized() and presses == [1, 1]     # asked, but the button stays
    finally:
        button.remove()
        pump(40)
    assert not button.isVisible()


def test_taskbar_button_brings_iris_back_after_it_was_hidden(iris):
    app = iris.start(taskbar=True)
    assert app.taskbar and app.taskbar.isMinimized()
    app.stop_and_hide()                                               # the x: cloud and composer gone
    pump(60)
    assert not app.panel.is_open and not app.panel.isVisible()
    app.taskbar.showNormal()
    wait_until(lambda: app.panel.is_open and app.panel.isVisible(), what='the composer to come back')
    app.taskbar.showNormal()                                          # pressed again while open: it stays open
    pump(120)
    assert app.panel.is_open and app.taskbar.isMinimized()
    app.taskbar.close()                                               # "Close window": stop and hide, Iris keeps running
    wait_until(lambda: not app.panel.is_open and not app.panel.isVisible(), what='Iris to hide')
    assert app.taskbar.isMinimized()
    app.taskbar.showNormal()
    wait_until(lambda: app.panel.is_open, what='the composer to come back once more')


def test_app_without_taskbar_button_in_the_other_tests(iris):
    app = iris.start()
    assert app.taskbar is None
