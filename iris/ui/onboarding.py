"""First-run introduction: welcome, agents, access checks, shortcut, practice."""
import os
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLabel, QPushButton, QRadioButton, QStackedWidget,
                               QVBoxLayout, QWidget)
from .. import agents, capture, config, voice
from ..i18n import t
from . import art, theme
from .settings import HotkeyEdit, card, hint

PRACTICE = ['Was siehst du gerade auf meinem Bildschirm?',          # translated when shown, not at import
            'Öffne den Rechner und rechne 128 mal 7.',
            'Kreise ein, wo ich die Lautstärke ändern kann.',
            'Merke dir, dass ich Antworten auf Deutsch möchte.']


class CloudView(QWidget):
    def __init__(self, size=150):
        super().__init__()
        self.size_, self.phase = size, 0.0
        self.setFixedSize(int(size * 1.4), int(size * 1.1))
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self._tick)
        if not theme.reduced_motion():
            self.timer.start()

    def _tick(self):
        self.phase += 0.05
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        art.paint_cloud(p, self.width() / 2, self.height() / 2, self.size_, 0.0, self.phase)
        p.end()


class Onboarding(QWidget):
    finished = Signal(dict)        # settings chosen here
    practice = Signal(str)

    def __init__(self, cfg, mic_check=None):
        super().__init__()
        self.cfg, self._mic_check = dict(cfg), mic_check or self._default_mic_check
        self.setWindowTitle(t('Willkommen bei Iris'))
        self.setWindowIcon(art.app_icon())
        self.setStyleSheet(theme.QSS)
        self.setFixedSize(780, 600)
        self.pages = QStackedWidget()
        for build in (self._welcome, self._agents, self._access, self._shortcut, self._practice):
            self.pages.addWidget(build())
        self.back = QPushButton(t('Zurück'))
        self.back.clicked.connect(lambda: self.go(self.pages.currentIndex() - 1))
        self.next = QPushButton(t('Weiter'), objectName='primary')
        self.next.clicked.connect(self._forward)
        self.dots = QLabel()
        bar = QHBoxLayout()
        bar.setContentsMargins(34, 8, 34, 24)
        bar.addWidget(self.back)
        bar.addStretch(1)
        bar.addWidget(self.dots)
        bar.addStretch(1)
        bar.addWidget(self.next)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self.pages, 1)
        root.addLayout(bar)
        self.go(0)

    def _page(self, title, subtitle, *widgets, cloud=False):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(44, 34, 44, 8)
        col.setSpacing(14)
        if cloud:
            col.addStretch(1)
            col.addWidget(CloudView(), 0, Qt.AlignmentFlag.AlignHCenter)
        head = QLabel(t(title), objectName='h1')
        sub = QLabel(t(subtitle), objectName='dim')
        sub.setWordWrap(True)
        if cloud:
            head.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            sub.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        col.addWidget(head)
        col.addWidget(sub)
        for widget in widgets:
            col.addWidget(widget)
        col.addStretch(2 if cloud else 1)
        return page

    def _welcome(self):
        return self._page(t('Willkommen bei Iris'),
                          'Bediene deinen PC freihändig – einfach sprechen oder tippen. Iris sieht deinen Bildschirm, '
                          'klickt und tippt für dich und zeigt dir Dinge direkt auf dem Bildschirm.', cloud=True)

    def _agents(self):
        self.agent_group = QButtonGroup(self)
        found = agents.detect(refresh=True, cfg=self.cfg)
        ready = [a['id'] for a in found if a['logged_in']]
        chosen = self.cfg.get('agent') if self.cfg.get('agent') in ready else (ready[0] if ready else 'direct')
        rows = []
        for a in found:
            if a['id'] == 'custom' and not a['logged_in']:
                continue
            radio = QRadioButton(f"{t(a['label'])}   ·   {t('angemeldet') if a['logged_in'] else t('nicht gefunden')}")
            radio.setProperty('agent', a['id'])
            radio.setEnabled(a['logged_in'])
            radio.setChecked(a['id'] == chosen)
            self.agent_group.addButton(radio)
            rows.append(radio)
        self.agents_ready = bool(ready)
        note = hint(t('Die direkte API-Route ist der Standard und am schnellsten. Du kannst den Agenten jederzeit in den Einstellungen wechseln.')
                    if ready else 'Kein angemeldeter Agent gefunden. Installiere zum Beispiel Codex oder Claude Code '
                                  'und melde dich dort an.')
        return self._page(t('Wer soll für dich arbeiten?'),
                          t('Iris hat diese Agenten auf deinem PC gefunden.'), card(t('Agenten'), *rows), note)

    def _access(self):
        self.mic_state, self.screen_state = QLabel(t('Noch nicht geprüft'), objectName='dim'), QLabel(t('Noch nicht geprüft'), objectName='dim')
        mic = QPushButton(t('Mikrofon prüfen'))
        mic.clicked.connect(self.check_mic)
        screen = QPushButton(t('Bildschirm prüfen'))
        screen.clicked.connect(self.check_screen)
        row1, row2 = QHBoxLayout(), QHBoxLayout()
        self.mic_settings = QPushButton(t('Windows-Einstellungen öffnen'))
        self.mic_settings.clicked.connect(lambda: os.startfile(voice.MIC_SETTINGS))
        self.mic_settings.hide()
        self.mic_state.setWordWrap(True)
        row1.addWidget(mic)
        row1.addWidget(self.mic_state, 1)
        row1.addWidget(self.mic_settings)
        row2.addWidget(screen)
        row2.addWidget(self.screen_state, 1)
        return self._page(t('Sehen und hören'),
                          'Iris braucht dein Mikrofon für die Spracheingabe und einen Blick auf deinen Bildschirm, '
                          'während sie arbeitet.',
                          card(t('Mikrofon'), row1), card(t('Bildschirm'), row2),
                          hint(t('Tippen funktioniert auch ohne Mikrofon.')))

    def _default_mic_check(self):
        return voice.mic_devices()

    def check_mic(self):
        if voice.mic_blocked() and self._mic_check == self._default_mic_check:
            self._mark(self.mic_state, False, voice.MIC_BLOCKED)
            self.mic_settings.show()
            return
        try:
            names = self._mic_check()
        except Exception as e:                  # PortAudio raises its own error types
            names, error = [], str(e)
        else:
            error = ''
        self._mark(self.mic_state, bool(names), t('Gefunden: ') + names[0] if names else (t('Kein Mikrofon gefunden. ') + error).strip())

    def check_screen(self):
        try:
            shot = capture.grab(config.session_dir() / 'probe.jpg', self.cfg.get('display', 0))
            self._mark(self.screen_state, True, f"{t('Aufnahme klappt (')}{shot.width}×{shot.height})")
        except (OSError, ValueError) as e:
            self._mark(self.screen_state, False, t('Aufnahme fehlgeschlagen: ') + str(e))

    def _mark(self, label, ok, text):
        label.setText(('✓  ' if ok else '✕  ') + text)
        label.setStyleSheet('color: #7CE0A3;' if ok else 'color: #FFB0B8;')

    def _shortcut(self):
        self.hotkey = HotkeyEdit(self.cfg.get('hotkey', 'ctrl+alt+i'))
        self.hotkey.setFixedWidth(260)
        self.hotkey.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return self._page(t('Dein Kurzbefehl'),
                          t('Damit öffnest du Iris von überall. Klick ins Feld und drücke die gewünschte Kombination.'),
                          self.hotkey, hint(t('Du kannst den Kurzbefehl später in den Einstellungen ändern.')))

    def _practice(self):
        buttons = []
        for text in (t(p) for p in PRACTICE):
            button = QPushButton(text, objectName='ghost')
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, t=text: self._try(t))
            buttons.append(button)
        return self._page(t('Iris ist bereit'),
                          t('Probier eine dieser Anfragen aus oder schließe die Einführung und leg selbst los.'),
                          card(t('Zum Ausprobieren'), *buttons))

    def _try(self, text):
        self._finish()
        self.practice.emit(text)

    def go(self, index):
        index = max(0, min(index, self.pages.count() - 1))
        self.pages.setCurrentIndex(index)
        self.back.setVisible(index > 0)
        self.next.setText(t('Fertig') if index == self.pages.count() - 1 else t('Weiter'))
        self.dots.setText('  '.join('●' if i == index else '○' for i in range(self.pages.count())))
        self.dots.setAccessibleName(f"{t('Schritt ')}{index + 1}{t(' von ')}{self.pages.count()}")

    def _forward(self):
        if self.pages.currentIndex() == self.pages.count() - 1:
            self._finish()
        else:
            self.go(self.pages.currentIndex() + 1)

    def choices(self):
        button = self.agent_group.checkedButton()
        out = {'onboarded': True, 'hotkey': self.hotkey.text() or self.cfg.get('hotkey', 'ctrl+alt+i')}
        if button:
            out['agent'] = button.property('agent')
        return out

    def _finish(self):
        self.finished.emit(self.choices())
        self.close()
