"""Wires the panel, overlay, engine, voice, shortcuts and tray into one application."""
import pathlib, sys, threading, time, winreg
from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import QMenu, QSystemTrayIcon
from . import agents, APP_ID, capture, config, control, i18n, realtime, updates, voice
from .i18n import t
from .brain import Brain
from .engine import Engine
from .hotkeys import Hotkeys
from .store import Store
from .vault import Vault
from .ui import art, theme
from .ui.launcher import LauncherPanel
from .ui.logwin import LogWindow
from .ui.onboarding import Onboarding
from .ui.overlay import Overlay
from .ui.settings import SettingsWindow
from .ui.taskbar import TaskbarButton

RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'


def set_autostart(on):
    """Add or remove Iris from the programs Windows starts at sign-in (current user only)."""
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            if getattr(sys, 'frozen', False):            # installed app
                command = f'"{sys.executable}"'
            else:
                exe = sys.executable.replace('python.exe', 'pythonw.exe')
                command = f'"{exe}" "{pathlib.Path(__file__).resolve().parent.parent / "iris_pc.py"}"'
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, APP_ID)
            except FileNotFoundError:
                pass


class IrisApp(QObject):
    _transcribed = Signal(str)
    _acted = Signal(str, str)                # call id, result of an immediate action in a live call
    _update_checked = Signal(object, bool)   # latest release or None, whether the user asked for the check
    _update_fetched = Signal(str, str)       # path of the verified setup file, or '' and why it failed

    def __init__(self, qt_app, input_backend=None, transcriber=None, tray=True, onboarding=True, call_factory=None,
                 taskbar=None):
        super().__init__()
        self.qt, self.cfg = qt_app, config.load()
        i18n.set_language(self.cfg.get('ui_language', 'en'))
        theme.apply(self.cfg.get('theme', 'rose'))
        self.store = Store(config.data_dir() / 'iris.db')
        self.engine = Engine(self.cfg, self.store, input_backend)
        threading.Thread(target=control.installed_apps, daemon=True).start()     # program names, ready before the first session
        self.brain = Brain(self.store, config.data_dir(), enabled=self.cfg.get('use_memory', True),
                           mode=self.cfg.get('memory_engine', 'mem0'))
        self.vault = Vault(self.cfg.get('vault_dir'))
        self.engine.brain, self.engine.vault = self.brain, self.vault
        if isinstance(self.engine.input, control.RealInput):
            self.engine.watch = control.UserWatch()     # lets Iris pause the moment the user takes over
        self.brain.pick_model = lambda: agents.resolve_model(self.cfg, 'direct', max_age=600)[0]
        self.brain.warm()
        self.transcriber = transcriber or voice.transcribe
        self.speaker = voice.Speaker()
        self.recorder = voice.Recorder(config.data_dir() / 'last_mic.wav')
        self.settings = self.log_window = self.intro = self.tray = self.taskbar = None
        self.call, self._call_factory, self._screen_calls = None, call_factory or self._new_call, {}
        self._spoken = []                                # what the user said lately: (time, words)
        self.messages = []                               # shortcut problems, shown in the tray
        self.update_info, self._update_busy, self._update_actions = None, False, ()

        self.panel = LauncherPanel(self.store.history, self.cfg['keep_focus'], self.cfg['show_cloud'])
        self.panel.place(self.cfg.get('panel_pos'))
        self.overlay = Overlay()
        self._cover_display()
        self.overlay.home = self.panel.cloud_center        # the pointer flies out of the cloud and back into it
        self.overlay.undocked.connect(lambda: self.panel.set_arrow_out(True))
        self.overlay.docked.connect(lambda: self.panel.set_arrow_out(False))

        self.panel.submitted.connect(self.submit)
        self.panel.stop_requested.connect(self.stop)
        self.panel.close_requested.connect(self.stop_and_hide)
        self.panel.mic_toggled.connect(self.toggle_voice)
        self.panel.escaped.connect(self._escape)
        self.panel.moved.connect(self._remember_position)
        self.panel.cloud_clicked.connect(self.toggle_composer)
        self.panel.composer_opened.connect(self._composer_opened)
        self.panel.update_clicked.connect(self.install_update)
        e = self.engine
        e.state_changed.connect(self._engine_state)
        e.status.connect(self.panel.set_status)
        e.said.connect(lambda text: self.panel.show_notice(text, 0 if text.rstrip().endswith('?') else 14))
        e.spoke.connect(self._say)
        # Read the count on delivery: the number carried by a signal from the worker thread can be stale.
        e.queue_changed.connect(lambda _count: self.panel.set_queued(e.pending()))
        e.cursor_moved.connect(self.overlay.move_cursor)
        e.cursor_hidden.connect(self.overlay.hide_cursor)
        e.clicked.connect(self.overlay.ripple)
        e.drawn.connect(self.overlay.add_shape)
        e.erased.connect(self.overlay.erase)
        e.review_done.connect(self.overlay.end_review)
        e.logged.connect(self._logged)
        e.task_finished.connect(self._task_finished)
        self.recorder.level.connect(self.panel.set_level)
        self.recorder.finished.connect(self._recorded)
        self.recorder.failed.connect(self.panel.show_notice)
        self._transcribed.connect(self._heard)
        self._update_checked.connect(self._update_result)
        self._update_fetched.connect(self._update_ready)
        self._acted.connect(lambda call_id, result: self.call and self.call.tool_result(
            call_id, result, respond=any(not line.endswith('-> ok') for line in result.splitlines())))

        self.hotkeys = Hotkeys()
        self.qt.installNativeEventFilter(self.hotkeys)
        self._bind_hotkeys()
        self._esc_at, self._esc_was_down = 0.0, False
        self._esc_timer = QTimer(self, interval=30)
        self._esc_timer.timeout.connect(self._poll_escape)

        if tray and QSystemTrayIcon.isSystemTrayAvailable():
            self._build_tray()
        if tray if taskbar is None else taskbar:         # the real app has both; tests ask for either one
            self._build_taskbar()
        if self.cfg['show_cloud']:
            self.panel.show()
        self._apply_capture_visibility()
        if onboarding and not self.cfg.get('onboarded'):
            self.open_onboarding()
        self._update_timer = QTimer(self, interval=24 * 3600 * 1000)
        self._update_timer.timeout.connect(self.check_updates)
        self._schedule_update_checks(first=True)

    # ---- setup --------------------------------------------------------------
    def _bind_hotkeys(self):
        self.messages = [m for m in (self.hotkeys.set('open', self.cfg.get('hotkey'), self.toggle_composer),
                                     self.hotkeys.set('stop', self.cfg.get('stop_hotkey'), self.stop)) if m]
        if self.messages and self.tray:
            self.tray.showMessage('Iris', '\n'.join(self.messages), QSystemTrayIcon.MessageIcon.Warning)

    def _cover_display(self):
        self.overlay.cover(self.cfg.get('display', 'all'))
        self.overlay.pointer_size = int(self.cfg.get('pointer_size', 22))

    def _apply_capture_visibility(self):
        """Unless the user wants the agent to see Iris, keep Iris's own windows out of screenshots."""
        hide = not self.cfg.get('see_iris')
        for window in (self.panel, self.overlay):
            capture.exclude_from_capture(window.winId(), hide)

    def create_tray_menu(self):
        menu = QMenu()
        show = menu.addAction('')
        stop = menu.addAction('')

        def refresh():
            show.setText(t('Eingabe anzeigen'))
            stop.setText(t('Iris stoppen und Eingabe ausblenden'))
            show.setVisible(not self.panel.is_open)
            # A running task may have folded the editor into the floating cloud.
            stop.setVisible(self.panel.isVisible())

        def open_if_closed():
            if not self.panel.is_open:
                self.toggle_composer()

        refresh()
        menu.aboutToShow.connect(refresh)
        show.triggered.connect(open_if_closed)
        stop.triggered.connect(self.stop_and_hide)
        return menu

    def _build_tray(self):
        self.tray = QSystemTrayIcon(art.app_icon(), self)
        self.tray.setToolTip('Iris')
        menu, found = self.create_tray_menu(), []
        for label, slot in (('Sprechen', self.toggle_voice),
                            ('Stopp', self.stop), ('Zeichnungen entfernen', self.overlay.erase), (None, None), ('Einstellungen …', self.open_settings),
                            ('Sitzungsprotokoll …', self.open_log), ('Einführung …', self.open_onboarding),
                            (None, None), ('Update installieren', self.install_update),
                            ('Nach Updates suchen', lambda: self.check_updates(manual=True)),
                            (None, None), ('Beenden', self.quit)):
            if label is None:
                menu.addSeparator()
                continue
            action = QAction(t(label), menu)
            action.triggered.connect(slot)
            menu.addAction(action)
            if 'Update' in label:
                found.append(action)
        self._tray_menu, self._update_actions = menu, tuple(found)
        self._sync_update_actions()
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda why: self.toggle_composer()
                                    if why == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    # ---- actions ------------------------------------------------------------
    def _composer_opened(self):
        if self.cfg['agent'] == 'direct':
            agents.warm_proxy_routes()

    def toggle_composer(self):
        """The shortcut starts a session (composer open, listening at once) and the same shortcut ends it."""
        if self.call and not self.panel.is_open:
            self.panel.open_composer()                 # session running, composer folded away: bring it back to type
        elif self.call:
            self.end_call()
            self.panel.close_composer()
        elif self.panel.is_open:
            self.panel.close_composer()
        else:
            self.panel.open_composer()
            if self.cfg.get('voice_mode', 'live') == 'live' and self.cfg.get('listen_on_open', True) and realtime.available():
                self.start_call()

    def submit(self, text, voice_input=False):
        if not text.strip():
            return None
        self.panel.show_notice('')
        self.speaker.hush()
        if self.call and not voice_input:
            self.store.log('getippt', text.strip())
            self._spoken.append((time.time(), text.strip()))
            self.call.send_text(text.strip())        # typing and talking mix freely during a call
            return None
        return self.engine.submit(text.strip(), voice_input)

    def _build_taskbar(self):
        """A button in the taskbar, so Iris can be found when the cloud is hidden and the tray icon is tucked away."""
        self.taskbar = TaskbarButton(art.app_icon())
        self.taskbar.clicked.connect(self.show_composer)
        self.taskbar.close_requested.connect(self.stop_and_hide)

    def show_composer(self):
        """Bring the composer up, from wherever Iris was: hidden, folded into the cloud, or already open."""
        if self.panel.is_open:
            self.panel.open_composer()                 # already open: bring it to the front and take the keyboard
        else:
            self.toggle_composer()

    def stop_and_hide(self):
        self.panel.dismiss()
        self.stop()

    def stop(self):
        if self.call:
            self.end_call()
        if self.recorder.active:
            self.recorder.stop(cancel=True)
        self.speaker.hush()
        self.engine.stop()
        if not self.engine.busy:
            self.panel.set_mode('idle')

    def _base_mode(self):
        return 'working' if self.engine.busy else 'idle'

    def _engine_state(self, state):
        if state == 'working':
            self._esc_timer.start()
            if not self.recorder.active:
                self.panel.set_mode('working')
            if self.panel.is_open:
                # Work begins: the composer folds back into the cloud, which shows what is being done and lets the
                # pointer fly out. It also hands the keyboard back to the program being worked in.
                self.panel.close_composer()
        else:
            if not self.call:
                self._esc_timer.stop()
            if self.call:
                self.panel.set_status('')
                self.panel.set_mode('listening')
            elif not self.recorder.active and self.panel.mode != 'thinking':
                self.panel.set_mode('idle')

    def _say(self, text):
        if self.cfg.get('speak') and not self.call:      # in a call the speech model does the talking
            self.speaker.say(text)

    def _task_finished(self, _task_id, status, _reply):
        call_id = self._screen_calls.pop(_task_id, None)
        if call_id and self.call:
            # What the working loop has to tell is already on the screen. The speech model only gets it for its
            # records; asking it to repeat the answer cost about a second and changed nothing.
            shown = f'Dem Nutzer bereits angezeigt: {_reply}' if _reply else 'ok'
            self.call.tool_result(call_id, shown if status == 'fertig' else f'{status}: {_reply}', respond=False)
        if status == 'gestoppt':
            self.panel.show_notice('Gestoppt', 3)
        if self.log_window and self.log_window.isVisible():
            self.log_window.reload()

    def _logged(self, kind, text):
        if self.log_window and self.log_window.isVisible():
            self.log_window.append(kind, text)

    def _escape(self):
        if self.call:
            self.panel.close_composer()
        elif self.recorder.active:
            self.recorder.stop(cancel=True)
        else:
            self.panel.close_composer()

    def _poll_escape(self):
        """Esc pressed twice within 0.6 s stops the task, wherever the keyboard focus is."""
        down = control.key_down(0x1B)
        if down and not self._esc_was_down:
            now = time.time()
            if now - self._esc_at < 0.6:
                self.stop()
            self._esc_at = now
        self._esc_was_down = down

    def _remember_position(self, x, y):
        self.cfg['panel_pos'] = [x, y]
        config.save(self.cfg)

    # ---- voice --------------------------------------------------------------
    def toggle_voice(self):
        if self.call:                                # during a session the microphone button mutes and unmutes
            self.call.muted = not self.call.muted
            self.panel.set_status('Stumm' if self.call.muted else '')
            return
        if self.cfg.get('voice_mode', 'live') == 'live' and not self.recorder.active and self.start_call():
            return
        self.panel.restore()
        self._dictate()                              # no live session possible: record one request instead

    # ---- live call ----------------------------------------------------------
    def _new_call(self):
        return realtime.LiveCall(self.cfg, microphone=realtime.Microphone(voice._device_index(self.cfg.get('mic_device', ''))),
                                 player=realtime.Player() if self.cfg.get('live_speech') else None)

    def start_call(self):
        """Open a live voice call. Falls back to one-shot dictation when the speech model is not available."""
        self.panel.restore()
        self.cfg['_memory'] = self.brain.recall('') if self.cfg.get('use_memory', True) else []
        call = self._call_factory()
        call.state.connect(self._call_state)
        call.level.connect(self.panel.set_level)
        call.said.connect(self._show_reply)
        call.heard.connect(self._user_spoke)
        call.interrupted.connect(lambda: self.store.log('hinweis', 'Iris wurde unterbrochen'))
        call.tool_called.connect(self._call_tool)
        call.failed.connect(self._call_failed)
        call.closed.connect(self._call_closed)
        self.call = call
        self.speaker.hush()
        if not call.start():
            self.call = None
            return False
        self.store.log('sitzung', 'gestartet')
        if self.cfg.get('cues'):
            voice.play_cue('start')
        self._esc_timer.start()
        return True

    def _show_reply(self, text):
        """A question stays until the user reacts; plain information leaves by itself after a while."""
        self.panel.show_notice(text, 0 if text.rstrip().endswith('?') else 12)

    def _user_spoke(self, text):
        self.store.log('gehört', text)
        self._spoken.append((time.time(), text))
        del self._spoken[:-6]
        if self.panel.notice.rstrip().endswith('?'):
            self.panel.show_notice('')               # the user has reacted to the question: it has done its job

    def end_call(self):
        if self.call:
            self.call.end()

    def _call_state(self, state):
        if not self.call or self.engine.busy:
            return
        if state in ('connecting', 'listening', 'speaking'):
            self.panel.set_status('Stumm' if self.call.muted and state == 'listening' else
                                  {'connecting': 'Verbinde …', 'speaking': 'Iris spricht'}.get(state, ''))
            self.panel.set_mode('listening')

    def _call_failed(self, why):
        self.panel.show_notice(why, 10)
        self.store.log('fehler', why)

    def _call_closed(self):
        if self.cfg.get('cues'):
            voice.play_cue('end')
        self.call, self._screen_calls = None, {}
        self.cfg.pop('_memory', None)
        self.store.log('sitzung', 'beendet')
        if not self.engine.busy:
            self._esc_timer.stop()
            self.panel.set_mode('idle')

    def _call_tool(self, name, args, call_id):
        self.store.log('werkzeug', f'{name} {args}')
        if name != 'ignore':
            self.panel.show_notice('')               # Iris moves on: what she wrote before is no longer current
        if name == 'screen' and args.get('task'):
            if self.engine.busy and self._screen_calls:
                # Spoken while Iris is working: a course correction for the running task, not a new one.
                self.engine.steer(args['task'])
                self.call.tool_result(call_id, 'übernommen, die laufende Aufgabe wird angepasst', respond=False)
            else:
                # The speech model cannot see the screen and tends to embroider. The user's own words go along.
                said = ' '.join(words for at, words in self._spoken if time.time() - at < 20)
                self._spoken = []
                self._screen_calls[self.engine.submit(args['task'], True, args.get('title', ''), said)] = call_id
        elif name == 'act' and args.get('commands'):
            self.engine.act(args['commands'], lambda result: self._acted.emit(call_id, result))
        elif name == 'vault' and args.get('query'):
            self.call.tool_result(call_id, self.vault.answer(args['query']))
        elif name == 'vault_note' and args.get('title') and args.get('text'):
            try:
                self.call.tool_result(call_id, f"gespeichert als {self.vault.add_note(args['title'], args['text']).name}", respond=False)
            except OSError as e:
                self.call.tool_result(call_id, f'nicht gespeichert: {e}')
        elif name == 'remember' and args.get('text'):
            self.brain.remember(args['text'])
            self.call.tool_result(call_id, 'ok', respond=False)
        elif name == 'stop':
            self.engine.stop()
            self.call.tool_result(call_id, 'gestoppt', respond=False)
        elif name == 'pause':
            self.call.tool_result(call_id, 'angehalten' if self.engine.pause() else 'es läuft gerade nichts', respond=False)
        elif name == 'resume':
            self.call.tool_result(call_id, 'läuft weiter' if self.engine.resume() else 'es war nichts angehalten', respond=False)
        elif name == 'pace' and args.get('speed'):
            self.engine.set_pace(args['speed'])
            self.call.tool_result(call_id, 'ok', respond=False)
        else:
            self.call.tool_result(call_id, 'unbekanntes Werkzeug oder fehlende Angaben')

    # ---- dictation (one request per recording) ---------------------------------
    def _dictate(self):
        if self.recorder.active:
            self.recorder.stop()
            return
        if self.recorder.start(self.cfg['voice_max_seconds'], self.cfg['voice_silence_ms'], self.cfg.get('mic_device', ''),
                               self.cfg.get('voice_wait_seconds', 8)):
            self.speaker.hush()
            if self.cfg.get('cues'):
                voice.play_cue('start')
            self.panel.set_status('')
            self.panel.set_mode('listening')

    def _recorded(self, wav_path):
        if self.cfg.get('cues'):
            voice.play_cue('end')
        if not wav_path:
            self.panel.set_mode(self._base_mode())
            if not self.panel.notice and not self.recorder._cancelled:
                self.panel.show_notice('Ich habe nichts gehört.', 5)
            return
        self.panel.set_mode('thinking')
        language = self.cfg.get('language', 'de-CH')

        def work():
            try:
                text = self.transcriber(wav_path, language)
            except Exception:                    # network or recogniser failure counts as "not understood"
                text = ''
            self._transcribed.emit(text or '')

        threading.Thread(target=work, daemon=True).start()

    def _heard(self, text):
        self.panel.set_mode(self._base_mode())
        if text:
            self.submit(text, voice_input=True)
        else:
            self.panel.show_notice('Ich habe dich nicht verstanden.', 5)

    # ---- updates ------------------------------------------------------------
    def _schedule_update_checks(self, first=False):
        """Once a day while the setting is on, the first time shortly after the start."""
        if self.cfg.get('check_updates', True) and updates.REPO:
            if not self._update_timer.isActive():
                self._update_timer.start()
                QTimer.singleShot(20000 if first else 2000, self.check_updates)
        else:
            self._update_timer.stop()

    def _sync_update_actions(self):
        """The badge on the cloud and the install entry appear once a newer version is known and carry its number."""
        self.panel.set_update(self.update_info['version'] if self.update_info else '')
        if not self._update_actions:
            return
        install, check = self._update_actions
        install.setVisible(bool(self.update_info))
        if self.update_info:
            install.setText(t('Update auf ') + self.update_info['version'] + t(' installieren'))
        check.setVisible(bool(updates.REPO))

    def check_updates(self, manual=False):
        """Ask for the latest release in the background. manual: the user asked, so every outcome is reported."""
        if not updates.REPO or (not manual and not self.cfg.get('check_updates', True)):
            return
        threading.Thread(target=lambda: self._update_checked.emit(updates.latest(), manual), daemon=True).start()

    def _update_result(self, info, manual):
        if updates.newer(info):
            self.update_info = info
            self._sync_update_actions()
            if manual or self.cfg.get('update_seen') != info['version']:      # tell once per version, not every day
                self.cfg['update_seen'] = info['version']
                config.save(self.cfg)
                self.panel.show_notice(t('Version ') + info['version'] + t(' ist da. Klick auf das Abzeichen an der Wolke installiert sie.'), 20)
        elif manual:
            self.panel.show_notice(t('Du hast die neueste Version (') + updates.__version__ + ').' if info
                                   else 'Die Suche nach Updates ist fehlgeschlagen. Prüfe die Internetverbindung.', 8)

    def install_update(self):
        """Download the setup, check it and hand over to it. From source there is nothing to replace: show the page."""
        info = self.update_info
        if not info or self._update_busy:
            return
        if not updates.can_install():
            QDesktopServices.openUrl(QUrl(info['page']))
            return
        if self.engine.busy:
            self.panel.show_notice('Erst wenn die laufende Aufgabe fertig ist.', 6)
            return
        self._update_busy = True
        self.panel.show_notice(t('Lade Version ') + info['version'] + ' …', 0)

        def work():
            try:
                self._update_fetched.emit(str(updates.download(info, config.data_dir() / 'update')), '')
            except (OSError, ValueError) as error:
                self._update_fetched.emit('', str(error))
        threading.Thread(target=work, daemon=True).start()

    def _update_ready(self, path, why):
        self._update_busy = False
        if not path:
            self.panel.show_notice(t('Update nicht installiert: ') + t(why), 0)
            return
        updates.install(path)                        # the setup ends this program, replaces it and starts the new one
        self.quit()

    # ---- windows ------------------------------------------------------------
    def open_settings(self):
        self.settings = SettingsWindow(self.cfg, self.store, self.brain)
        self.settings.saved.connect(self.apply_settings)
        self.settings.agent_chosen.connect(self.choose_agent)
        self.settings.onboarding_requested.connect(self.open_onboarding)
        self.settings.log_requested.connect(self.open_log)
        self.settings.show()
        self.settings.raise_()
        self.settings.activateWindow()
        return self.settings

    def choose_agent(self, agent, models):
        """Agent and model count from the moment they are picked, without 'Save', also for a task that is running."""
        if agent == self.cfg.get('agent') and models == self.cfg.get('models'):
            return
        self.cfg['agent'], self.cfg['models'] = agent, dict(models)
        config.save(self.cfg)
        self.engine._agent = None                    # a running task goes on with the new choice from its next step

    def apply_settings(self, new):
        autostart_changed = bool(new.get('autostart')) != bool(self.cfg.get('autostart'))
        language_changed = new.get('ui_language', 'en') != self.cfg.get('ui_language', 'en')
        self.cfg.clear()
        self.cfg.update(new)                     # same dict object the engine reads
        config.save(self.cfg)
        i18n.set_language(self.cfg.get('ui_language', 'en'))
        if self.cfg.get('theme', 'rose') != theme.NAME:
            theme.apply(self.cfg.get('theme', 'rose'))
            self.panel.editor.apply_palette()
            self.panel.update()
        if language_changed:
            self.panel.close_button.translate()
            self.panel.editor.setAccessibleName(t('Anfrage an Iris'))
        if language_changed and self.tray:
            self.tray.hide()
            self._build_tray()                       # menu texts in the new language
        self._bind_hotkeys()
        if self.cfg['show_cloud'] and not self.panel.show_cloud:
            self.panel.restore()
        self.panel.keep_focus, self.panel.show_cloud = self.cfg['keep_focus'], self.cfg['show_cloud']
        self.panel.set_mode(self.panel.mode)
        self._cover_display()
        self._apply_capture_visibility()
        self.vault.folder = pathlib.Path(self.cfg['vault_dir']) if self.cfg.get('vault_dir') else None
        self.brain.enabled, self.brain.mode = self.cfg.get('use_memory', True), self.cfg.get('memory_engine', 'mem0')
        self.brain.warm()
        if autostart_changed:
            set_autostart(bool(self.cfg.get('autostart')))
        self._schedule_update_checks()
        if self.settings and self.messages:
            self.settings.message.setStyleSheet('color: #FFB0B8;')
            self.settings.message.setText(' '.join(self.messages))

    def open_log(self):
        self.log_window = LogWindow(self.store)
        self.log_window.show()
        self.log_window.raise_()
        return self.log_window

    def open_onboarding(self):
        self.intro = Onboarding(self.cfg)
        self.intro.finished.connect(lambda chosen: self.apply_settings(dict(self.cfg, **chosen)))
        self.intro.practice.connect(self.submit)
        self.intro.show()
        self.intro.raise_()
        return self.intro

    def shutdown(self):
        self.end_call()
        self.stop()
        self._esc_timer.stop()
        self._update_timer.stop()
        self.hotkeys.clear_all()
        self.qt.removeNativeEventFilter(self.hotkeys)
        if self.tray:
            self.tray.hide()
        if self.taskbar:
            self.taskbar.remove()
        for window in (self.settings, self.log_window, self.intro, self.overlay, self.panel):
            if window:
                window.close()
        deadline = time.time() + 5
        while self.engine.busy and time.time() < deadline:      # let the worker write its last rows
            time.sleep(0.05)
        self.brain.close()
        self.store.close()

    def quit(self):
        self.shutdown()
        self.qt.quit()
