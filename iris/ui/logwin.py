"""Session log, task list and notes in one window."""
import time
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QPlainTextEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)
from ..i18n import t
from . import art, theme


def _stamp(ts):
    return time.strftime('%H:%M:%S', time.localtime(ts))


class LogWindow(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.setWindowTitle(t('Iris – Sitzungsprotokoll'))
        self.setWindowIcon(art.app_icon())
        self.setStyleSheet(theme.QSS)
        self.resize(860, 560)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setFont(theme.font(13, theme.QFont.Weight.Normal))
        self.log.setAccessibleName(t('Sitzungsprotokoll'))
        self.tasks = QTableWidget(0, 5)
        self.tasks.setHorizontalHeaderLabels([t('Zeit'), t('Anfrage'), t('Agent'), t('Status'), t('Antwort')])
        self.tasks.verticalHeader().hide()
        self.tasks.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = self.tasks.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.notes = QPlainTextEdit(readOnly=True)
        self.notes.setPlaceholderText(t('Noch keine Notizen.'))
        tabs = QTabWidget()
        for name, widget in ((t('Protokoll'), self.log), (t('Aufgaben'), self.tasks), (t('Notizen'), self.notes)):
            tabs.addTab(widget, name)
        clear = QPushButton(t('Protokoll leeren'))
        clear.clicked.connect(self.clear_log)
        refresh = QPushButton(t('Aktualisieren'))
        refresh.clicked.connect(self.reload)
        bar = QHBoxLayout()
        bar.addStretch(1)
        bar.addWidget(refresh)
        bar.addWidget(clear)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 16)
        root.addWidget(tabs, 1)
        root.addLayout(bar)
        self.reload()

    def reload(self):
        self.log.setPlainText('\n'.join(f'{_stamp(ts)}  {kind:8} {text}' for ts, _task, kind, text in self.store.logs()))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
        rows = self.store.tasks()
        self.tasks.setRowCount(len(rows))
        for r, (_id, text, agent, status, created, _finished, reply, _voice) in enumerate(rows):
            for c, value in enumerate((_stamp(created), text, agent, t(status), (reply or '').replace('\n', ' '))):
                self.tasks.setItem(r, c, QTableWidgetItem(value))
        self.notes.setPlainText('\n'.join(self.store.memory()))

    def append(self, kind, text):
        self.log.appendPlainText(f'{_stamp(time.time())}  {kind:8} {text}')

    def clear_log(self):
        self.store.clear_log()
        self.log.clear()
