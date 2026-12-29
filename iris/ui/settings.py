"""Settings window: shortcuts, agent choice, voice, control, recordings, memory, developer tools."""
import os, threading
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                               QSpinBox, QStackedWidget, QVBoxLayout, QWidget)
from .. import agents, capture, config, control, voice
from .. import i18n
from ..i18n import t
from . import art, theme
from .model_picker import ModelPicker

_KEYS = {Qt.Key.Key_Space: 'space', Qt.Key.Key_Period: '.', Qt.Key.Key_Comma: ',', Qt.Key.Key_Minus: '-',
         Qt.Key.Key_Return: 'enter', Qt.Key.Key_Enter: 'enter', Qt.Key.Key_Tab: 'tab', Qt.Key.Key_Home: 'home',
         Qt.Key.Key_End: 'end', Qt.Key.Key_PageUp: 'pageup', Qt.Key.Key_PageDown: 'pagedown',
         Qt.Key.Key_Left: 'left', Qt.Key.Key_Right: 'right', Qt.Key.Key_Up: 'up', Qt.Key.Key_Down: 'down',
         Qt.Key.Key_Insert: 'insert'}
_MODIFIER_KEYS = (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta, Qt.Key.Key_AltGr)


class HotkeyEdit(QLineEdit):
    """Click, then press the combination. Backspace clears it."""

    def __init__(self, combo=''):
        super().__init__(combo)
        self.setReadOnly(True)
        self.setPlaceholderText(t('Tastenkombination drücken'))
        self.setAccessibleName(t('Kurzbefehl aufnehmen'))

    def keyPressEvent(self, e):
        key = e.key()
        if key in _MODIFIER_KEYS:
            return
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab) and not (e.modifiers() & ~Qt.KeyboardModifier.ShiftModifier):
            return super().keyPressEvent(e)             # keep keyboard navigation working
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            return self.setText('')
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            name = chr(key).lower()
        elif Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
            name = f'f{key - Qt.Key.Key_F1 + 1}'
        else:
            name = _KEYS.get(Qt.Key(key))
        if not name:
            return
        mods = e.modifiers()
        parts = [label for flag, label in ((Qt.KeyboardModifier.ControlModifier, 'ctrl'),
                                           (Qt.KeyboardModifier.AltModifier, 'alt'),
                                           (Qt.KeyboardModifier.ShiftModifier, 'shift'),
                                           (Qt.KeyboardModifier.MetaModifier, 'win')) if mods & flag]
        if not parts and not name.startswith('f'):
            return                                      # a bare letter would swallow normal typing
        self.setText('+'.join(parts + [name]))


def card(title, *rows):
    frame = QFrame(objectName='card')
    box = QVBoxLayout(frame)
    box.setContentsMargins(20, 16, 20, 18)
    box.setSpacing(10)
    box.addWidget(QLabel(t(title), objectName='h2'))
    for row in rows:
        box.addLayout(row) if isinstance(row, (QHBoxLayout, QVBoxLayout)) else box.addWidget(row)
    return frame


def field(label, widget, hint=''):
    col = QVBoxLayout()
    col.setSpacing(4)
    line = QHBoxLayout()
    text = QLabel(t(label))
    text.setBuddy(widget)
    line.addWidget(text, 1)
    line.addWidget(widget, 1)
    col.addLayout(line)
    if hint:
        note = QLabel(t(hint), objectName='dim')        # texts split over several source lines arrive here joined
        note.setWordWrap(True)
        col.addWidget(note)
    return col


def hint(text):
    label = QLabel(t(text), objectName='dim')
    label.setWordWrap(True)
    return label


class SettingsWindow(QWidget):
    saved = Signal(dict)
    agent_chosen = Signal(str, dict)       # picked by the user: takes effect at once
    memory_cleared = Signal()
    onboarding_requested = Signal()
    log_requested = Signal()
    _models_ready = Signal(str, list)

    def __init__(self, cfg, store, brain=None):
        super().__init__()
        self.cfg, self.store, self.brain, self._binds = dict(cfg), store, brain, []
        self.setWindowTitle(t('Iris – Einstellungen'))
        self.setWindowIcon(art.app_icon())
        self.setStyleSheet(theme.QSS)
        self.resize(900, 640)
        self.setMinimumSize(720, 480)

        self.nav = QListWidget(objectName='nav')
        self.nav.setFixedWidth(196)
        self.nav.setAccessibleName(t('Bereiche'))
        self.pages = QStackedWidget()
        for name, build in ((t('Allgemein'), self._general), (t('Agenten'), self._agents), (t('Stimme'), self._voice),
                            (t('Steuerung'), self._control), (t('Aufzeichnungen'), self._recordings),
                            (t('Gedächtnis'), self._memory), (t('Entwickler'), self._developer)):
            self.nav.addItem(name)
            inner = QWidget(objectName='settingsPage')
            col = QVBoxLayout(inner)
            col.setContentsMargins(26, 22, 26, 22)
            col.setSpacing(16)
            col.addWidget(QLabel(name, objectName='h1'))
            for widget in build():
                col.addWidget(widget)
            col.addStretch(1)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(inner)
            self.pages.addWidget(scroll)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)

        self.message = QLabel('', objectName='bad')
        self.save_button = QPushButton(t('Speichern'), objectName='primary')
        self.save_button.clicked.connect(self.save)
        close = QPushButton(t('Schließen'))
        close.clicked.connect(self.close)
        bar = QHBoxLayout()
        bar.setContentsMargins(26, 10, 26, 16)
        bar.addWidget(self.message, 1)
        bar.addWidget(close)
        bar.addWidget(self.save_button)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.addWidget(self.pages, 1)
        right.addLayout(bar)
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.nav)
        root.addLayout(right, 1)

    # ---- binding helpers ----------------------------------------------------
    def _check(self, key, label):
        box = QCheckBox(label)
        box.setChecked(bool(self.cfg.get(key)))
        self._binds.append((key, box.isChecked))
        return box

    def _spin(self, key, low, high, suffix='', step=1):
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setSingleStep(step)
        spin.setSuffix(suffix)
        spin.setValue(int(self.cfg.get(key, low)))
        self._binds.append((key, spin.value))
        return spin

    def _combo(self, key, options):
        """options: list of (value, label)."""
        combo = QComboBox()
        for value, label in options:
            combo.addItem(label, value)
        index = combo.findData(self.cfg.get(key))
        combo.setCurrentIndex(max(index, 0))
        self._binds.append((key, combo.currentData))
        return combo

    # ---- pages --------------------------------------------------------------
    def _general(self):
        self.hotkey = HotkeyEdit(self.cfg.get('hotkey', ''))
        self.stop_hotkey = HotkeyEdit(self.cfg.get('stop_hotkey', ''))
        self._binds += [('hotkey', self.hotkey.text), ('stop_hotkey', self.stop_hotkey.text)]
        self.instructions = QPlainTextEdit(self.cfg.get('custom_instructions', ''))
        self.instructions.setPlaceholderText(t('z. B. Antworte immer auf Schweizer Hochdeutsch und fasse dich kurz.'))
        self.instructions.setFixedHeight(96)
        self.instructions.setAccessibleName(t('Eigene Anweisungen'))
        self._binds.append(('custom_instructions', self.instructions.toPlainText))
        return [
            card(t('Kurzbefehle'),
                 field(t('Iris öffnen'), self.hotkey, t('Öffnet und schließt die Eingabe von überall.')),
                 field(t('Stoppen'), self.stop_hotkey, t('Bricht die laufende Aufgabe ab. Zweimal Esc stoppt ebenfalls.'))),
            card(t('Fenster'),
                 self._check('show_cloud', t('Wolke immer anzeigen')),
                 self._check('keep_focus', t('Eingabe offen lassen, bis ich sie schließe')),
                 hint(t('Ausgeschaltet schließt sich die Eingabe, sobald du in ein anderes Fenster klickst.')),
                 self._check('autostart', t('Iris beim Anmelden starten')),
                 self._check('check_updates', t('Einmal am Tag nach einer neuen Version suchen')),
                 hint(t('Fragt GitHub nach dem neuesten Release und sendet nichts über diesen PC. Installiert wird erst auf deinen Klick.')),
                 field(t('Sprache der Oberfläche'), self._combo('ui_language', i18n.LANGUAGES)),
                 field(t('Farbschema'), self._combo('theme', [('rose', t('Hellrosa')), ('blue', t('Blau')), ('pink', t('Pink'))]), t('Gilt für neu geöffnete Fenster.'))),
            card(t('Eigene Anweisungen'), self.instructions,
                 hint(t('Wird jeder Anfrage mitgegeben.'))),
        ]

    def _agents(self):
        self.agent_group, self.agent_box = QButtonGroup(self), QVBoxLayout()
        self.agent_box.setSpacing(2)
        self.model = ModelPicker()
        self.model.setMinimumWidth(320)
        self.model.setMaxVisibleItems(18)
        self.model.activated.connect(lambda _i: self._choice_made())
        self.model.setAccessibleName(t('Modell'))
        self.model_note = QLabel('', objectName='dim')
        self.custom_cmd = QLineEdit(self.cfg.get('custom_cmd') if isinstance(self.cfg.get('custom_cmd'), str) else '')
        self.custom_cmd.setPlaceholderText(r'z. B. C:\Tools\mein-agent.exe --bild {image}')
        self._fill_agents(refresh=False)
        again = QPushButton(t('Neu erkennen'))
        again.clicked.connect(lambda: self._fill_agents(refresh=True))
        line = QHBoxLayout()
        line.addWidget(hint(t('Iris findet alle Agenten, die auf diesem PC installiert und angemeldet sind.')), 1)
        line.addWidget(again)
        self._binds += [('agent', self._chosen_agent), ('models', self._models)]
        return [
            card(t('Agent'), line, self.agent_box),
            card(t('Modell'),
                 field(t('Modell für den gewählten Agenten'), self.model,
                       'Die Liste wird jede Minute aktualisiert. Die direkte API gruppiert Modelle nach Anbieter und Familie. Neuere Versionen stehen oben.'),
                 self.model_note,
                 field(t('Denkaufwand auf der direkten Route'), self._combo('direct_effort', [('low', t('Niedrig (am schnellsten)')), ('medium', t('Mittel')), ('high', t('Hoch')), ('', t('Vorgabe des Modells'))]),
                       t('Gilt für GPT-Modelle über die direkte API. Niedrig antwortet am schnellsten.')),
                 field(t('Eigener Befehl'), self.custom_cmd,
                       t('Die Anfrage kommt über die Standardeingabe; {image} wird durch den Screenshot-Pfad ersetzt.'))),
            card(t('Ablauf'),
                 self._check('auto_fallback', t('Bei Ausfall automatisch den nächsten angemeldeten Agenten nehmen')),
                 field(t('Höchstzahl Schritte pro Aufgabe'), self._spin('max_steps', 1, 40)),
                 field(t('Zeitlimit pro Schritt'), self._spin('agent_timeout', 30, 1800, ' s', 30))),
        ]

    def _fill_agents(self, refresh):
        current = self._chosen_agent()             # read before the buttons are replaced, or the choice is lost
        while self.agent_box.count():
            item = self.agent_box.takeAt(0)
            if item.widget():
                self.agent_group.removeButton(item.widget())
                item.widget().deleteLater()
        probe = dict(self.cfg, custom_cmd=self.custom_cmd.text().strip() or self.cfg.get('custom_cmd'))
        self.detected = agents.detect(refresh=refresh, cfg=probe)
        for a in self.detected:
            state = t('angemeldet') if a['logged_in'] else (t('nicht eingerichtet') if a['id'] == 'custom' else t('nicht gefunden'))
            radio = QRadioButton(f"{t(a['label'])}{t('  (Standard)') if a['id'] == 'direct' else ''}   ·   {state}")
            radio.setProperty('agent', a['id'])
            radio.setEnabled(a['logged_in'] or a['id'] in (current, 'custom'))
            radio.setChecked(a['id'] == current)
            radio.toggled.connect(self._agent_changed)
            radio.clicked.connect(lambda _on: self._choice_made())
            if a['id'] == 'nvidia':
                radio.setToolTip(t('Schlüssel aus NVIDIA_API_KEY oder der Datei .config/nvidia/api.key im Benutzerordner'))
            self.agent_group.addButton(radio)
            self.agent_box.addWidget(radio)
        self._agent_changed()

    def _chosen_agent(self):
        button = self.agent_group.checkedButton()
        return button.property('agent') if button else self.cfg.get('agent', 'direct')

    def _agent_changed(self, *_):
        """Show the model stored for the agent that is now selected; keep what was typed for the previous one."""
        if not hasattr(self, '_model_map'):
            self._model_map = {a: agents.model_for(self.cfg, a) for a in agents.ORDER}
            self._model_agent = None
            self._models_ready.connect(self._show_models)
            self._model_timer = QTimer(self, interval=60000)       # keep the list current while the window is open
            self._model_timer.timeout.connect(self.refresh_models)
            self._model_timer.start()
        if self._model_agent:
            self._model_map[self._model_agent] = self._current_model()
        self._model_agent = self._chosen_agent()
        self._model_typed = False                 # a stored name is checked against the list, a typed one is kept
        self.model.clear()
        self._set_editable(True)                  # free text until the list is there
        self.model.setEditText(self._model_map.get(self._model_agent, ''))
        self.model_note.setText(t('Modelle werden abgerufen …'))
        self.refresh_models()

    def refresh_models(self):
        """Fetch the selected agent's models anew, off the UI thread."""
        agent = self._model_agent
        threading.Thread(target=lambda: self._models_ready.emit(agent, agents.model_choices(agent)), daemon=True).start()

    def _show_models(self, agent, names):
        if agent != self._model_agent:
            return                                  # the user switched agents while the list was loading
        if self.model.view().isVisible() or (self.model.route_menu and self.model.route_menu.isVisible()):
            return                                  # never change the list under the user's hand
        if agent == 'nvidia' and agents.nvidia_checking():
            QTimer.singleShot(4000, self, self.refresh_models)      # models are still being tried for pictures
        typed = self._current_model()
        self.model.clear()
        if names and agent == 'direct':
            self.model.add_routes(names)
        elif names:
            self.model.addItem(t('Automatisch (bestes, das gerade antwortet)') if agent == 'nvidia' else t('Standardmodell des Agenten'), '')
            for name in names:
                state = agents.nvidia_state(name) if agent == 'nvidia' else 'yes'
                self.model.addItem(name + (t('   ·   Kontingent aufgebraucht') if agents.limited(name) else
                                           {'words': t('   ·   ohne Bild, liest den Bildschirm als Text'), 'text': t('   ·   ohne Bild, liest den Bildschirm als Text'),
                                            'down': t('   ·   antwortet gerade nicht'), '': t('   ·   wird geprüft')}.get(state, '')), name)
        if typed and names and typed not in names and not self._model_typed:
            self.model_note.setText(t('„') + typed + t('“ gibt es nicht mehr und wurde entfernt.'))
            typed = ''
        else:
            self.model_note.setText(f"{len(names)}{t(' Modelle, gerade abgerufen.')}" if names else
                                    t('Dieser Agent meldet keine Modellliste; ein Name lässt sich frei eintragen.'))
        index = self.model.findData(typed) if names else -1
        self._set_editable(not names or index < 0)         # a plain drop-down list as soon as there is something to pick from
        if index >= 0:
            self.model.setCurrentIndex(index)
        else:
            self.model.setEditText(typed)

    def _set_editable(self, on):
        if on == self.model.isEditable():
            return
        self.model.setEditable(on)
        if on:
            self.model.lineEdit().textEdited.connect(lambda _text: setattr(self, '_model_typed', True))
            self.model.lineEdit().editingFinished.connect(self._typing_done)

    def _typing_done(self):
        if self._model_typed:
            self._choice_made()

    def _current_model(self):
        """The model name behind the field: '' for the automatic entry."""
        if not self.model.isEditable():
            return self.model.currentData() or ''
        text = self.model.currentText().strip()
        index = self.model.findText(text) if text else -1
        return (self.model.itemData(index) or '') if index >= 0 else text

    def _choice_made(self):
        models = self._models()
        self.cfg['agent'], self.cfg['models'] = self._chosen_agent(), models
        self.agent_chosen.emit(self.cfg['agent'], dict(models))
        self.message.setStyleSheet('color: #7CE0A3;')
        self.message.setText(t('Übernommen: ') + (self.model.currentText() or t(agents.LABELS.get(self.cfg['agent'], self.cfg['agent']))))

    def _models(self):
        self._model_map[self._model_agent] = self._current_model()
        # an empty choice is stored where the default would otherwise come back
        return {a: m for a, m in self._model_map.items() if m or a in config.DEFAULTS['models']}

    def _voice(self):
        self.language = QComboBox()
        self.language.setEditable(True)
        self.language.addItems(['en-US', 'en-GB', 'de-CH', 'de-DE', 'de-AT', 'fr-CH', 'it-CH', 'tr-TR', 'ar', 'ku'])
        self.language.setEditText(self.cfg.get('language', 'en-US'))
        self.mic = QComboBox()
        self.mic.addItem(t('Standardmikrofon'), '')
        try:
            for name in voice.mic_devices():
                self.mic.addItem(name, name)
        except Exception:                       # PortAudio missing: the default entry stays
            pass
        self.mic.setCurrentIndex(max(self.mic.findData(self.cfg.get('mic_device', '')), 0))
        self._binds += [('language', lambda: self.language.currentText().strip() or 'en-US'),
                        ('mic_device', self.mic.currentData)]
        return [
            card(t('Gespräch'),
                 field(t('Sprechen startet'), self._combo('voice_mode', [('live', t('eine Sitzung (Iris hört dauernd zu und lässt sich jederzeit unterbrechen)')), ('dictation', t('eine einzelne Anfrage (aufnehmen, abschicken)'))])),
                 self._check('listen_on_open', t('Beim Öffnen sofort zuhören')),
                 self._check('live_speech', t('Iris antwortet zusätzlich gesprochen')),
                 hint(t('Ohne Sprachausgabe handelt Iris still und schreibt nur Wichtiges auf den Bildschirm, wie das Vorbild.')),
                 field(t('Stimme von Iris'), self._combo('live_voice', [(n, n.capitalize()) for n in ('marin', 'cedar', 'coral', 'alloy', 'ash', 'ballad', 'echo', 'sage', 'shimmer', 'verse')])),
                 field(t('Satzende erkennen'), self._combo('live_turns', [('semantic', t('am Sinn (Pausen mitten im Satz stören nicht)')), ('pause', t('an einer festen Pause'))])),
                 field(t('Reaktionsfreude'), self._combo('live_eagerness', [('low', t('Geduldig')), ('medium', t('Ausgewogen')), ('high', t('Sofort'))])),
                 field(t('Feste Pause'), self._spin('live_pause_ms', 200, 2000, ' ms', 50)),
                 hint('Die Sprachsitzung nutzt das Echtzeit-Sprachmodell über deinen OpenAI-API-Schlüssel (OPENAI_API_KEY). Fehlt er, nimmt Iris einzelne Anfragen auf. '
                      'Mit Lautsprechern statt Kopfhörern musst du etwas lauter sprechen, um Iris zu unterbrechen.')),
            card(t('Spracheingabe'),
                 field(t('Sprache'), self.language),
                 field(t('Mikrofon'), self.mic),
                 field(t('Pause, nach der Iris abschickt'), self._spin('voice_silence_ms', 500, 5000, ' ms', 100)),
                 field(t('Warten auf den ersten Ton'), self._spin('voice_wait_seconds', 3, 60, ' s')),
                 field(t('Längste Aufnahme'), self._spin('voice_max_seconds', 5, 120, ' s', 5))),
            card(t('Sprachausgabe'),
                 self._check('speak', t('Antworten vorlesen')),
                 self._check('cues', t('Signaltöne beim Starten und Beenden der Aufnahme'))),
        ]

    def _control(self):
        shows = [('all', t('Alle Bildschirme'))] + [
            (i, f"{t('Bildschirm ')}{i + 1}{t(' (Hauptbildschirm)') if d['primary'] else ''}  ·  {d['width']}×{d['height']}")
            for i, d in enumerate(capture.displays())]
        return [
            card(t('Zeiger und Tastatur'),
                 self._check('do_actions', t('Iris darf klicken und tippen')),
                 field(t('Zeigerstil'), self._combo('cursor_style', [('system', t('Systemzeiger')), ('iris', t('Iris-Zeiger'))]),
                       'Systemzeiger: Iris übernimmt deinen Mauszeiger. Iris-Zeiger: dein Zeiger bleibt, wo er ist, '
                       'und springt nur für den Klick kurz hin.'),
                 field(t('Zeigergrösse'), self._spin('pointer_size', 12, 64, ' px', 2)),
                 field(t('Aktionstempo'), self._speed_combo(),
                       t('Bedächtig lässt dich jeden Schritt mitverfolgen, Schnell arbeitet so zügig wie möglich.')),
                 field(t('Zeigertempo'), self._spin('cursor_speed', 200, 40000, ' px/s', 100)),
                 field(t('Wartezeit, wenn du übernimmst'), self._spin('takeover_wait_ms', 300, 10000, ' ms', 100),
                       t('Fasst du Maus oder Tastatur an, pausiert Iris sofort und macht erst weiter, wenn du so lange nichts mehr getan hast.')),
                 field(t('Verzögerung pro Tastendruck'), self._typing_delay()),
                 field(t('Prüfpause vor Senden, Zahlen, Löschen'), self._spin('review_ms', 1000, 15000, ' ms', 500),
                       t('Iris markiert den Klick und wartet so lange. Bewegst du in der Zeit die Maus, klickt sie nicht.'))),
            card(t('Bildschirm'),
                 field(t('Bildschirm, den Iris sieht'), self._combo('display', shows)),
                 field(t('Größte Bildkante'), self._spin('capture_max_px', 800, 3840, ' px', 100),
                       t('Kleinere Bilder sind schneller, größere zeigen mehr Details.')),
                 self._check('see_iris', t('Der Agent sieht auch Iris selbst'))),
        ]

    def _typing_delay(self):
        spin = self._spin('text_event_delay_ms', 0, 200, ' ms')
        spin.setProperty('typing_delay', True)
        return spin

    def _speed_combo(self):
        """Presets for pointer speed and typing delay; the two fields below stay editable."""
        presets = {'deliberate': (1200, 25), 'balanced': (9000, 12), 'fast': (30000, 8)}
        combo = QComboBox()
        for key, label in (('deliberate', t('Bedächtig')), ('balanced', t('Ausgewogen')), ('fast', t('Schnell')), ('custom', t('Eigene Werte'))):
            combo.addItem(label, key)
        current = (int(self.cfg.get('cursor_speed', 9000)), int(self.cfg.get('text_event_delay_ms', 12)))
        combo.setCurrentIndex(combo.findData(next((k for k, val in presets.items() if val == current), 'custom')))

        def apply(_index):
            values = presets.get(combo.currentData())
            if values:
                for spin in self.findChildren(QSpinBox):
                    if spin.suffix() == ' px/s':
                        spin.setValue(values[0])
                    elif spin.property('typing_delay'):
                        spin.setValue(values[1])

        combo.currentIndexChanged.connect(apply)
        self.speed = combo
        return combo

    def _recordings(self):
        self.rec_dir = QLineEdit(self.cfg.get('recordings_dir', ''))
        self.rec_dir.setPlaceholderText(str(config.data_dir() / 'recordings'))
        choose = QPushButton(t('Ordner wählen'))
        choose.clicked.connect(self._choose_folder)
        show = QPushButton(t('Ordner öffnen'))
        show.clicked.connect(lambda: os.startfile(config.recordings_dir(dict(self.cfg, recordings_dir=self.rec_dir.text()))))
        line = QHBoxLayout()
        line.addWidget(self.rec_dir, 1)
        line.addWidget(choose)
        line.addWidget(show)
        self._binds.append(('recordings_dir', lambda: self.rec_dir.text().strip()))
        return [card(t('Aufzeichnungen'),
                     self._check('save_recordings', t('Aufgaben aufzeichnen')),
                     hint(t('Speichert pro Aufgabe die Screenshots jedes Schritts und ein Protokoll mit Anfragen und Befehlen.')),
                     line)]

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, t('Ordner für Aufzeichnungen'), self.rec_dir.text())
        if folder:
            self.rec_dir.setText(folder)

    def _memory(self):
        notes = self.brain.known() if self.brain else self.store.memory()
        self.notes = QPlainTextEdit('\n'.join(notes))
        self.notes.setReadOnly(True)
        self.notes.setPlaceholderText(t('Noch keine Erinnerungen.'))
        self.notes.setMinimumHeight(170)
        self.notes.setAccessibleName(t('Erinnerungen'))
        self.memory_state = QLabel(self.brain.status() if self.brain else '', objectName='dim')
        self.memory_state.setWordWrap(True)
        clear = QPushButton(t('Gedächtnis löschen'))
        clear.clicked.connect(self._clear_memory)
        line = QHBoxLayout()
        line.addWidget(self.memory_state, 1)
        line.addWidget(clear)
        self.vault_dir = QLineEdit(self.cfg.get('vault_dir', ''))
        self.vault_dir.setPlaceholderText(r'z. B. C:\Users\du\Documents\Notizen')
        self.vault_dir.setAccessibleName(t('Vault-Ordner'))
        choose = QPushButton(t('Ordner wählen'))
        choose.clicked.connect(self._choose_vault)
        vault_line = QHBoxLayout()
        vault_line.addWidget(self.vault_dir, 1)
        vault_line.addWidget(choose)
        self._binds.append(('vault_dir', lambda: self.vault_dir.text().strip()))
        return [card(t('Gedächtnis'),
                     self._check('use_memory', t('Iris merkt sich Dinge über Sitzungen hinweg')),
                     field(t('Gedächtnis-Technik'), self._combo('memory_engine', [('mem0', t('mem0 (lernt selbst aus jeder Aufgabe, findet nach Bedeutung)')),
                                                                                ('notes', t('einfache Notizliste'))])),
                     hint('mem0 hält nach jeder Aufgabe fest, was später nützt: Vorlieben, Konten, Abläufe. Der Index liegt auf '
                          'diesem PC, die Einbettungen rechnet das lokale Ollama-Modell bge-m3; nur das Zusammenfassen läuft über '
                          'die direkte API.'),
                     self.notes, line),
                card('Vault',
                     vault_line,
                     hint('Iris kann in deinen Notizen nachschlagen und neue Notizen im Unterordner „iris“ anlegen; bestehende '
                          'Notizen ändert sie nie. Ordner und Dateien mit Zugangsdaten werden übersprungen, geheim aussehende '
                          'Werte geschwärzt.'))]

    def _choose_vault(self):
        folder = QFileDialog.getExistingDirectory(self, t('Vault-Ordner wählen'), self.vault_dir.text())
        if folder:
            self.vault_dir.setText(folder)

    def _clear_memory(self):
        self.brain.clear() if self.brain else self.store.clear_memory()
        self.notes.setPlainText('')
        if self.brain:
            self.memory_state.setText(self.brain.status())
        self.memory_cleared.emit()

    def _developer(self):
        again = QPushButton(t('Einführung erneut zeigen'))
        again.clicked.connect(self.onboarding_requested)
        log = QPushButton(t('Sitzungsprotokoll öffnen'))
        log.clicked.connect(self.log_requested)
        folder = QPushButton(t('Datenordner öffnen'))
        folder.clicked.connect(lambda: os.startfile(config.data_dir()))
        line = QHBoxLayout()
        for button in (again, log, folder):
            line.addWidget(button)
        line.addStretch(1)
        return [card(t('Werkzeuge'), line)]

    # ---- save ---------------------------------------------------------------
    def values(self):
        out = dict(self.cfg)
        for key, getter in self._binds:
            out[key] = getter()
        if self.custom_cmd.text().strip() or isinstance(self.cfg.get('custom_cmd'), str):
            out['custom_cmd'] = self.custom_cmd.text().strip()
        return out

    def save(self):
        new = self.values()
        for key in ('hotkey', 'stop_hotkey'):
            if new[key]:
                try:
                    control.parse_combo(new[key])
                except (KeyError, ValueError):
                    self.message.setText(t('Der Kurzbefehl „') + new[key] + t('“ lässt sich nicht verwenden.'))
                    return False
        if new['hotkey'] and new['hotkey'] == new['stop_hotkey']:
            self.message.setText(t('Öffnen und Stoppen brauchen verschiedene Kurzbefehle.'))
            return False
        self.cfg = new
        self.message.setObjectName('ok')
        self.message.setStyleSheet('color: #7CE0A3;')
        self.message.setText(t('Gespeichert'))
        self.saved.emit(dict(new))
        return True
