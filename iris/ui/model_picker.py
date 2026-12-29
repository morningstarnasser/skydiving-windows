"""Keep the proxy's exact model IDs separate from their menu labels."""
import re
from itertools import groupby

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QComboBox, QMenu

from .. import agents
from ..i18n import t

_BRANDS = {'gpt': 'GPT', 'glm': 'GLM', 'deepseek': 'DeepSeek', 'minimax': 'MiniMax'}


def _route(model):
    provider, slash, slug = model.partition('/')
    if not slash:
        return t('Weitere'), model, (), model
    if provider not in ('claude', 'codex', 'cline'):
        return provider, slug, (), slug
    if provider in ('claude', 'codex'):
        slug = slug.removeprefix(provider + '-')
    family = re.split(r'[-\d]', slug, maxsplit=1)[0]
    # Sort 6.10 before 6.3 and 5.6 before 5. Keep special routes after numbered models.
    versions = tuple(-int(n) for n in re.findall(r'\d+', slug))
    group = family if versions else '~'
    if provider == 'claude':
        slug = re.sub(r'(?<=\d)-(\d{1,2})(?=-|$)', r'.\1', slug)
    slug = re.sub(r'^qwen(?=\d)', 'qwen-', slug)
    label = ' '.join(_BRANDS.get(part, part.capitalize()) for part in slug.split('-'))
    label = re.sub(r' (\d{4})(\d{2})(\d{2})$', r' (\1-\2-\3)', label)
    return provider.capitalize(), group, versions + (0,), label


class ModelPicker(QComboBox):
    """Use a provider submenu only for the combined private API catalogue."""
    route_menu = None

    def clear(self):
        if self.route_menu is not None:
            self.route_menu.deleteLater()
            self.route_menu = None
        super().clear()

    def add_routes(self, names):
        self.addItem(t('Automatisch (immer das neueste)'), '')
        self.route_menu = QMenu(self, objectName='routeMenu')
        self.route_menu.triggered.connect(self._pick)
        self.route_menu.aboutToHide.connect(self.hidePopup)
        self._add_choice(self.route_menu, self.itemText(0), '')
        self.route_menu.addSeparator()
        routes = sorted((*_route(name), name) for name in names)
        for provider, rows in groupby(routes, key=lambda row: row[0]):
            models = list(rows)
            menu = self.route_menu.addMenu(f'{provider}  ({len(models)})')
            menu.menuAction().setCheckable(True)
            menu.setObjectName('routeMenu')
            previous = None
            for _, family, _, label, name in models:
                if previous is not None and family != previous:
                    menu.addSeparator()
                previous = family
                if agents.limited(name):
                    label += t('   ·   Kontingent aufgebraucht')
                self.addItem(f'{provider} · {label}', name)
                self._add_choice(menu, label, name)

    @staticmethod
    def _add_choice(menu, label, name):
        action = menu.addAction(label.replace('&', '&&'))
        action.setData(name)
        action.setCheckable(True)

    def showPopup(self):
        if self.route_menu is None:
            return super().showPopup()
        selected = self.currentData() if not self.isEditable() else self.currentText()
        for action in self.route_menu.actions():
            if action.menu():
                items = action.menu().actions()
                for item in items:
                    item.setChecked(item.data() == selected)
                action.setChecked(any(item.isChecked() for item in items))
            elif action.isCheckable():
                action.setChecked(action.data() == selected)
        self.route_menu.setMinimumWidth(self.width())
        self.route_menu.popup(self.mapToGlobal(QPoint(0, self.height())))

    def _pick(self, action):
        index = self.findData(action.data())
        if index >= 0:
            self.setCurrentIndex(index)
            self.activated.emit(index)
