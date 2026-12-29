"""Exercise the private API menu through the settings window."""
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from conftest import wait_until
from iris import agents


def test_direct_picker_groups_routes_and_saves_exact_ids(iris, monkeypatch):
    offered = ['codex/gpt-6.3-astra', 'claude/claude-sonnet-5', 'cline/kimi-k3',
               'claude/claude-opus-5-6', 'codex/gpt-6.10-sol', 'claude/claude-sonnet-5-6']
    monkeypatch.setattr(agents, 'model_choices', lambda *args, **kwargs: offered.copy())
    app = iris.start(agent='direct', models={'direct': ''}, ui_language='en')
    window = app.open_settings()
    window.nav.setCurrentRow(1)
    picker = window.model
    wait_until(lambda: picker.count() == len(offered) + 1)
    window.pages.currentWidget().ensureWidgetVisible(picker)
    QTest.mouseClick(picker, Qt.MouseButton.LeftButton)
    menu = picker.route_menu
    wait_until(menu.isVisible)
    auto, divider, claude, cline, codex = menu.actions()
    assert auto.isChecked() and divider.isSeparator()
    assert [a.text().split()[0] for a in (claude, cline, codex)] == ['Claude', 'Cline', 'Codex']
    assert [a.text() for a in codex.menu().actions()] == ['GPT 6.10 Sol', 'GPT 6.3 Astra']
    assert [a.text() for a in claude.menu().actions()] == ['Opus 5.6', '', 'Sonnet 5.6', 'Sonnet 5']
    menu.setActiveAction(claude)
    QTest.keyClick(menu, Qt.Key.Key_Right)
    sub = claude.menu()
    wait_until(sub.isVisible)
    window._show_models('direct', ['codex/gpt-7'])  # a refresh must not replace an open menu
    assert picker.route_menu is menu
    target = sub.actions()[2]
    QTest.mouseClick(sub, Qt.MouseButton.LeftButton, pos=sub.actionGeometry(target).center())
    wait_until(lambda: not menu.isVisible())
    assert picker.currentText() == 'Claude · Sonnet 5.6'
    assert iris.saved()['models']['direct'] == app.engine.cfg['models']['direct'] == target.data() == offered[-1]
    window._show_models('direct', offered + ['codex/gpt-7'])
    assert picker.currentData() == offered[-1] and picker.findData('codex/gpt-7') >= 0
    QTest.mouseClick(picker, Qt.MouseButton.LeftButton)
    menu = picker.route_menu
    wait_until(menu.isVisible)
    assert menu.actions()[2].isChecked() and menu.actions()[2].menu().actions()[2].isChecked()
    QTest.mouseClick(menu, Qt.MouseButton.LeftButton, pos=menu.actionGeometry(menu.actions()[0]).center())
    assert iris.saved()['models'].get('direct', '') == '' and picker.currentData() == ''
    window.close()


def test_direct_picker_keeps_unknown_routes_and_quota_notes(iris, monkeypatch):
    names = ['new/Model-X', 'plain', 'cline/deepseek-v4.1-flash-1214']
    monkeypatch.setattr(agents, 'model_choices', lambda *args, **kwargs: names.copy())
    monkeypatch.setattr(agents, 'limited', lambda name: name == names[-1])
    window = iris.start(agent='direct', models={'direct': names[-1]}, ui_language='de').open_settings()
    picker = window.model
    wait_until(lambda: picker.count() == 4)
    assert {picker.itemData(i) for i in range(4)} == {'', *names}
    assert 'DeepSeek V4.1 Flash 1214' in picker.currentText() and 'Kontingent' in picker.currentText()
    assert window._current_model() == names[-1]
    window._show_models('direct', [])
    assert picker.route_menu is None and picker.isEditable() and picker.currentText() == names[-1]
    window.close()
