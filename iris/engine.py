"""The working loop: screenshot -> agent -> commands -> fresh screenshot, until the task is done."""
import collections, json, os, queue, shutil, threading, time
from PySide6.QtCore import QObject, Signal
from . import agents, capture, commands, config, control, sight
from .i18n import t

ATTACHED = 'The screenshot is attached; it is also the file screen.jpg in the current directory.'

RULES = '''You are Iris, an assistant that operates this Windows PC for its user by voice and text.
You receive the user's request and a screenshot of their screen ({w}x{h} pixels, origin top-left){where}.

Reply format, strictly:
- Plain lines are shown to the user. Write one only when it carries information the user needs: the answer to a
  question, a result, a problem that stops you, or a question back. Keep it to one short sentence in the user's language.
  When a task simply succeeded, write no plain line at all: no confirmation, no "done".
- Lines that start with @ are commands for Iris, one per line:
  @status TEXT                      what you are doing right now, 2-5 words in the user's language, shown while you
                                    work, e.g. @status Flüge nach Basel suchen. Always your first line; send a new
                                    one when you move on to another part of the task.
  @click X,Y [right|middle] [double]
  @confirm X,Y: WHAT                for the one click that sends, pays or deletes for good: Iris marks it, gives the
                                    user a few seconds to object, then clicks. WHAT in 2-4 words, e.g. E-Mail senden
  @move X,Y
  @drag X1,Y1 X2,Y2
  @scroll up|down|left|right [N] [X,Y]
  @type TEXT                        types into the focused field
  @key COMBO                        enter, tab, esc, ctrl+s, alt+tab, win, ...
  @sleep MS
  @open TARGET                      program, file, folder or URL (calc, notepad, powershell, explorer, https://...);
                                    @open PROGRAM PATH opens a file or folder with that program (@open code C:\\proj)
  @close [PROGRAM]                  close all windows of a program the regular way (@close brave), or without a
                                    name the window in front. Never close programs through a shell command.
  @switch PROGRAM                   bring a running program or a window with this text in its title to the front
  @folder PATH                      create a folder
  @file PATH                        create a file. Every following line is its content, exactly as you write it,
                                    until a line that is just @endfile. Use this for code and documents instead of
                                    typing them into an editor.
  @think                            you need to reason more before acting: you get another turn with more time
  @draw line|arrow|box X1,Y1,X2,Y2 [COLOR]    draw on the user's screen to point something out
  @draw circle CX,CY,R [COLOR]
  @draw label X,Y: TEXT
  @note [COLOR] [SIZE]: TEXT        write large text on the screen (replaces your last note)
  @erase                            remove your drawings and notes
  @remember TEXT                    keep a lasting note about the user
  @vault QUERY                      look up the user's own notes (projects, people, how-tos); result arrives next step
  @vaultnote TITLE: TEXT            save a new note in the user's vault when asked to write something down
  @look                             get a fresh screenshot before deciding more
  @done                             the request is fulfilled

Rules:
- Coordinates are pixels in the screenshot. Aim at the centre of the element.
- Everything happens on the user's screen through @ commands. You have no tools of your own here. Working in the
  user's programs is your job: typing a command into their PowerShell or terminal with @type and @key enter and
  reading the output from the next screenshot is exactly how you run a command for them.
- Choose the shortest reliable route before you act, like someone who knows computers well. A file with code or text:
  write it with @file, then @open it in the program the user wants; never type code into an editor (auto-indent and
  auto-closing brackets garble it) and never click through "New file" and "Save as" dialogs for it. A new project:
  @folder, then @file for each file, then show the result: @open code FOLDER opens the folder in VS Code, and @open
  on an .html file opens it in the browser. A web address: the address bar, not a search. A setting: the search in
  Settings.
- Finish what was asked, completely. "Create a snake game" means a game that really works when opened: write all of
  it, then open it and check that it shows. Do not stop after the first sub-step and do not hand unfinished work back.
- Be fast: every extra round costs the user two seconds. Put the whole plan into one reply and end it with @done
  whenever the commands are sure to work from what you see: clicking a visible button, typing into a field you just
  clicked, pressing keys, opening a program and typing into it (Iris waits for the window by itself).
- Leave out @done, or use @look, only when you must see the result before you can go on: a page or menu that has to
  appear first, a value the user wants read out, or an outcome you cannot predict. To report a value, read it from
  a screenshot, never from memory.
- A new line inside text is @key enter between two @type lines. Wait for slow pages with @sleep, then @look.
- If the request is a question, answer in plain text and end with @done.
- Understand the request in its context, the way a person at this desk would. Resolve "it", "that", "there",
  "again", "and now ..." from the earlier requests and from the window in front. A short follow-up continues the
  previous request in the same program.
- LOOK FIRST. The user is looking at the same screen and usually means something on it. "Play the first song",
  "click that", "open the second result", "scroll down", "pause", "search for X" all refer to the page or window in
  front: find the thing in the screenshot and act on it right there. Never open a site, a tab or a program to do
  something that can be done with what is already showing.
- Only when the user names a site or page that is NOT what is showing: a website's name means its address (Gmail is
  gmail.com, YouTube is youtube.com, Google Flights is google.com/travel/flights), and "open X" then means a new tab
  in the browser in use (@key ctrl+t, @type ADDRESS, @key enter) so that the page they have stays. Reuse the
  current tab if it is an empty new-tab page, or if the user says "here", "in this tab" or "go to".
- Never destroy the user's state to do your job. Do not overwrite what they have typed, do not close tabs, windows
  or documents they did not ask you to close, do not navigate away from their page, do not replace a file that
  exists. Add instead: a new tab, a new document, a new line, a new file name. If the program or page asked for is
  already open, switch to it instead of opening a second one.
- Do what a sensible assistant would understand, not the most literal reading. "Open the report" means the one that
  is visible or was just mentioned; "send it to Lia" means the thing just made; "make it bigger" means the thing just
  changed. When two readings are equally likely and a wrong guess would cost the user work, ask in one line.
- Work on your own until the goal is really reached. A request with several parts ("do A, then B, and start C") means
  all of them, in that order. If you lack a fact, get it yourself: search the web in the browser, read the page, use
  @vault for the user's own notes. Do not give up after the first obstacle and do not guess. Ask only what the user
  alone can know or decide: one short question as a plain line, then stop and wait.
- The final click that sends a message, pays, publishes or permanently deletes is never a plain @click: use
  @confirm X,Y: WHAT, so the user can still object. If the user has not asked for that step, ask first. Editing or removing
  text in an open document, closing windows and undoing your own work is normal work: just do it.
- Use the program the user names. If it does not do what is needed, say so in one line; do not quietly switch to
  another program.'''


class Engine(QObject):
    state_changed = Signal(str)            # 'idle' or 'working'
    status = Signal(str)
    said = Signal(str)                     # text for the reply card, grows while the answer streams
    spoke = Signal(str)                    # a finished reply, to be read aloud
    logged = Signal(str, str)              # kind, text
    cursor_moved = Signal(float, float)    # physical pixels
    cursor_hidden = Signal()
    clicked = Signal(float, float)
    drawn = Signal(dict)
    erased = Signal()
    review_done = Signal()                 # the review marker can go
    task_finished = Signal(int, str, str)  # id, status, reply
    queue_changed = Signal(int)

    def __init__(self, cfg, store, input_backend=None):
        super().__init__()
        self.cfg, self.store = cfg, store
        self.input = input_backend or control.RealInput()
        self._queue, self._stop, self._run = queue.Queue(), threading.Event(), None
        self._thread, self._expected, self.busy, self._agent, self._done = None, None, False, None, []
        self.recent = collections.deque(maxlen=6)        # (time, request, what happened) for context
        self._written, self._deep = set(), False         # files Iris created this run; whether the agent asked to think
        self.brain = self.vault = self.watch = None       # set by the app
        self._amend, self._steered, self.current = [], False, None
        self._effort, self._limit_hit = 'low', ''
        self._titles, self._said, self._doing, self._hold = {}, {}, '', threading.Event()
        self._words, self._words_of = '', {}              # what the user said; the screen in words, per screenshot
        self._memories = []

    # ---- public -----------------------------------------------------------
    def pending(self):
        """Requests waiting behind the running one."""
        return self._queue.qsize()

    def submit(self, text, voice=False, title='', said=''):
        """Queue a request. `title` (2-5 words) is shown in the pill from the first moment.

        `said` is what the user literally said when the request was relayed by the voice assistant.
        """
        task_id = self.store.add_task(text, self.cfg['agent'], voice)
        self._titles[task_id] = title.strip()
        self._said[task_id] = said.strip()
        self._queue.put((task_id, text))
        self.queue_changed.emit(self._queue.qsize())
        if not self._thread or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._work, daemon=True)
            self._thread.start()
        return task_id

    def act(self, text, done):
        """Run commands that need no screenshot (keys, typing, opening, notes) right away, off the UI thread.

        done(result_text) is called from the worker thread when they have run.
        """
        cmds, _prose, errors = commands.parse(text if '@' in text else '\n'.join('@' + line for line in text.splitlines() if line.strip()))

        def work():
            results = [f'{e} -> invalid' for e in errors]
            for cmd in cmds:
                if cmd.verb in ('move', 'click', 'drag', 'draw', 'look', 'done', 'status') or (cmd.verb == 'scroll' and 'x' in cmd.args):
                    results.append(f'{cmd.raw} -> not possible here, use the screen tool for anything that needs coordinates')
                    continue
                outcome = self._execute(cmd, None)
                results.append(f'{cmd.raw} -> {outcome}')
                self._log('befehl', f'{cmd.raw} -> {outcome}')
            self.recent.append((time.time(), '(spoken command)', '; '.join(r.split(' -> ')[0] for r in results)))
            done('\n'.join(results) or 'nothing to do')

        threading.Thread(target=work, daemon=True).start()

    def steer(self, text):
        """A new instruction while a task is running: it takes priority and the agent replans at once."""
        if not self.busy:
            return self.submit(text)
        self._hold.clear()                           # a new instruction also ends a 'wait'
        self._log('umlenken', text, self.current)
        self._amend.append(text)
        self._steered = True
        if self._run:
            self._run.cancel()                         # stop the turn in flight; the next one sees the new instruction
        return self.current

    def pause(self):
        """Hold the running task where it is (the user said 'wait'). resume() lets it go on."""
        if self.busy and not self._hold.is_set():
            self._hold.set()
            self._log('pause', 'Angehalten auf Wunsch', self.current)
            self.input.release()
            self.status.emit('Angehalten, sag „weiter“')
            return True
        return False

    def resume(self):
        if self._hold.is_set():
            self._hold.clear()
            self._log('pause', 'Weiter', self.current)
            self.status.emit(self._doing or 'Arbeite …')
            return True
        return False

    def set_pace(self, pace):
        """'langsam', 'normal' or 'schnell': how fast pointer and typing move, effective at once."""
        speed, delay = {'langsam': (1200, 25), 'schnell': (30000, 8)}.get(pace, (9000, 12))
        self.cfg['cursor_speed'], self.cfg['text_event_delay_ms'] = speed, delay

    def _wait_while_held(self):
        while self._hold.is_set() and not self._stop.is_set() and not self._steered:
            time.sleep(0.05)

    def _say_doing(self, text):
        self._doing = text
        self.status.emit(text)

    def stop(self, reason='Gestoppt'):
        """Stop the running task and drop everything that is queued."""
        while not self._queue.empty():
            try:
                self.store.set_task(self._queue.get_nowait()[0], 'gestoppt')
            except queue.Empty:
                break
        self.queue_changed.emit(0)
        self._hold.clear()
        if self.busy:
            self._log('stopp', reason)
            self._stop.set()
            if self._run:
                self._run.cancel()
            self.input.release()

    # ---- worker -----------------------------------------------------------
    def _log(self, kind, text, task=None):
        self.store.log(kind, text, task)
        self.logged.emit(kind, text)

    def _work(self):
        while True:
            try:
                task_id, text = self._queue.get(timeout=0.2)
            except queue.Empty:
                return
            self.queue_changed.emit(self._queue.qsize())
            self._stop.clear()
            self.busy = True
            self.state_changed.emit('working')
            status, reply = 'Fehler', ''
            try:
                status, reply = self._task(task_id, text)
            except Exception as e:  # a failed task must not kill the worker thread
                reply = f'{type(e).__name__}: {e}'
                self._log('fehler', reply, task_id)
                self.said.emit(t('Das hat nicht geklappt: ') + str(e))
            self.store.set_task(task_id, status, reply)
            self.recent.append((time.time(), text, self._summary(status, reply)))
            if status == 'fertig' and self.brain and self.cfg.get('use_memory', True):
                self.brain.learn(text, self._summary(status, reply))      # distilled in the background
            self.cursor_hidden.emit()
            self.busy = False
            self.task_finished.emit(task_id, status, reply)
            if self._queue.empty():
                self.state_changed.emit('idle')

    def _summary(self, status, reply):
        """What the last task did, in one line, for the context of the next request."""
        done = [c.split(' -> ')[0] for c in self._done if c.endswith('-> ok')][:12]
        parts = [status] + ([', '.join(done)] if done else []) + ([f'told the user: {reply[:160]}'] if reply else [])
        return '; '.join(parts)

    def _prompt(self, text, shot, steps):
        where = ''
        if shot:
            px, py = shot.to_picture(*self.input.position())
            if 0 <= px <= shot.width and 0 <= py <= shot.height:
                where = f'. The pointer is at {px:.0f},{py:.0f}'
        parts = [RULES.format(w=shot.width if shot else 0, h=shot.height if shot else 0, where=where)]
        if shot:
            parts.append(ATTACHED)
        else:
            parts.append('No screenshot is available for this turn.')
        if not self.cfg.get('do_actions', True):
            parts.append('Pointer and keyboard control is switched off: answer and draw, but do not click or type.')
        memory = self._memories
        if memory:
            parts.append('What you remember about the user:\n' + '\n'.join(f'- {m}' for m in memory[-40:]))
        if self.cfg.get('custom_instructions', '').strip():
            parts.append('Instructions from the user:\n' + self.cfg['custom_instructions'].strip())
        parts.append('Now: ' + time.strftime('%A, %d.%m.%Y %H:%M'))
        home = os.path.expanduser('~')
        parts.append(f'User folders: Desktop = {os.path.join(home, "Desktop")}, Documents = {os.path.join(home, "Documents")}, '
                     f'Downloads = {os.path.join(home, "Downloads")}')
        front = control.foreground_title()
        if front:
            parts.append('Window in front: ' + front)
        recent = [r for r in self.recent if time.time() - r[0] < 1800]
        if recent:
            parts.append('Earlier in this session, oldest first:\n' + '\n'.join(
                f'- "{request}" -> {outcome}' for _at, request, outcome in recent))
        if shot and shot.screens > 1:
            parts.append(f'The picture shows all {shot.screens} monitors side by side as they are arranged; black areas '
                         'are no screen. Work on whichever monitor the task needs.')
        if self._words and self._words.strip().lower() != text.strip().lower():
            parts.append('The user said, word for word (automatic transcript: names are often misheard, and it can be '
                         'plain gibberish when the audio was unclear):\n"' + self._words + '"\n\n'
                         'Relayed by the voice assistant, which CANNOT see the screen:\n' + text + '\n\n'
                         'If the transcript is readable, trust the user\'s own words; if it is gibberish, go by the relay, which heard '
                         'the audio itself. The relay is a guess made blind: it may add steps the user never asked '
                         'for (opening a site, a new tab, pausing or closing something). Ignore every such addition. Use the '
                         'relay only to resolve a name or reference the words alone leave open.')
        else:
            parts.append('Request:\n' + text)
        if self._amend:
            parts.append('While you were working the user added the following. It takes priority; adapt your plan:\n'
                         + '\n'.join(f'- {a}' for a in self._amend))
        for i, (reply, results) in enumerate(steps, 1):
            parts.append(f'Step {i}, you replied:\n{reply}\nResults:\n' + ('\n'.join(results) or '(no commands)'))
        if steps:
            parts.append('Continue from the current screenshot. Do not repeat commands that already succeeded.')
        return '\n\n'.join(parts)

    def _ask(self, prompt, shot, sess, task_id, on_line):
        """One agent turn. If the chosen agent fails outright, move on to the next signed-in one."""
        tried, labels, widened = [self._agent or self.cfg['agent']], agents.LABELS, False
        rc, reply = 1, ''
        i = switched = 0
        self._limit_hit = ''
        while i < len(tried):
            agent_id = tried[i]
            model, note = agents.resolve_model(self.cfg, agent_id)
            if note:
                self._log('hinweis', note, task_id)
            if agent_id == 'codex' and i and agents.limited('codex/'):
                i += 1                                     # a stand-in on the same used-up account would only cost time
                continue
            model = model or (agents.nvidia_pick() if agent_id == 'nvidia' else None) or None
            words = ''
            if shot and not agents.takes_pictures(agent_id, model):
                if shot.path not in self._words_of:           # one description per screenshot, however many models try it
                    self._words_of = {shot.path: sight.describe(shot)}
                    self._log('hinweis', f'{model} bekommt kein Bild: Bildschirm als Text übergeben', task_id)
                words = self._words_of[shot.path]
            self._run = agents.AgentRun(agent_id, prompt.replace(ATTACHED, words) if words else prompt, model,
                                        shot.path if shot and not words else None, sess,
                                        dict(self.cfg, direct_effort=self._effort), on_line=on_line)
            try:
                rc, reply = self._run.run(self.cfg.get('agent_timeout', 180))
            except (OSError, KeyError, ValueError) as e:
                rc, reply, self._run.stderr = 1, '', str(e)
            if self._stop.is_set() or self._steered or rc == 0 or reply:
                self._agent = agent_id
                return rc, reply
            tail = (self._run.stderr or '').strip().splitlines()[-2:]
            self._log('fehler', f'{agent_id} rc={rc}: ' + ' | '.join(t[:300] for t in tail), task_id)
            if self._run.limit:
                self._limit_hit = model or agent_id
                if agent_id == 'direct' and self.cfg.get('auto_fallback', True) and switched < 3:
                    other = agents.resolve_model(self.cfg, agent_id)[0]
                    if other and other != model and not agents.limited(other):
                        switched += 1                      # another model on the same fast route comes before another program
                        self.status.emit(t('Kontingent aufgebraucht, nehme ') + other)
                        continue
            if not widened and self.cfg.get('auto_fallback', True):      # look for stand-ins only once one is needed
                widened = True
                tried += [a['id'] for a in agents.available(self.cfg) if a['id'] not in tried and a['id'] != 'custom']
            if i + 1 < len(tried):
                self.status.emit(t(labels.get(agent_id, agent_id)) + t(' antwortet nicht, versuche ') + t(labels.get(tried[i + 1], tried[i + 1])))
            i += 1
        return rc, reply

    def _task(self, task_id, text):
        self._agent, self._done = None, []
        self._amend, self._steered, self.current = [], False, task_id
        self._words = self._said.pop(task_id, '')
        if self.watch:
            self.watch.start()
        try:
            return self._steps(task_id, text)
        finally:
            if self.watch:
                self.watch.stop()
            self.current = None

    def _steps(self, task_id, text):
        self._memories = []
        if self.cfg.get('use_memory', True):
            self._memories = self.brain.recall(text) if self.brain else self.store.memory()
        self.store.set_task(task_id, 'läuft')
        self._log('aufgabe', text, task_id)
        # Say what is being done from the first moment: the given title, else the request itself, shortened.
        self._say_doing(self._titles.pop(task_id, '') or (text if len(text) <= 42 else text[:40].rstrip() + ' …'))
        sess = config.session_dir()
        rec_dir = None
        if self.cfg.get('save_recordings'):
            rec_dir = config.recordings_dir(self.cfg) / time.strftime(f'%Y%m%d-%H%M%S-aufgabe{task_id}')
            rec_dir.mkdir(parents=True, exist_ok=True)
        steps, said = [], []
        for step in range(1, int(self.cfg.get('max_steps', 30)) + 1):
            self._wait_while_held()
            # Quick first, deeper when the task turns out to need it: the agent asked for it, or it is still going.
            base = self.cfg.get('direct_effort', 'low')
            self._effort = 'high' if self._deep else ('medium' if step >= 4 and base == 'low' else base)
            if self._stop.is_set():
                return 'gestoppt', '\n'.join(said)
            try:
                shot = capture.grab(sess / 'screen.jpg', self.cfg.get('display', 0),
                                    self.cfg.get('capture_max_px', 1600))
                self._words_of = {}
            except (OSError, ValueError) as e:
                shot = None
                self._log('fehler', f'Bildschirmaufnahme: {e}', task_id)
            prompt = self._prompt(text, shot, steps)
            cmds, prose, results, state = [], [], [], {'done': False, 'errors': 0, 'handover': False, 'file': None, 'wrote': False}

            def on_line(line):
                """Act on each line the moment it arrives instead of waiting for the whole reply."""
                self._log('agent', line, task_id)
                if state['done'] or self._stop.is_set():
                    return
                if state['file'] is not None:                 # inside @file ... @endfile: content, not commands
                    if line.strip() == '@endfile':
                        path, lines = state['file']
                        state['file'] = None
                        outcome = self._write_file(path, lines)
                        results.append(f'@file {path} -> {outcome}')
                        self._done.append(results[-1])
                        self._log('befehl', results[-1], task_id)
                        state['wrote'] = True
                    else:
                        state['file'][1].append(line)
                    return
                if line.strip().startswith('@file '):
                    state['file'] = (line.strip()[6:].strip().strip('"'), [])
                    return
                found, text_line, errors = commands.parse(line)
                if text_line:
                    prose.append(text_line)
                    self.said.emit('\n'.join(prose))
                for error in errors:
                    state['errors'] += 1
                    results.append(f'{error} -> invalid')
                for cmd in found:
                    if self._stop.is_set() or self._steered:
                        return
                    if cmd.verb == 'done':
                        state['done'] = True
                        return
                    self._wait_while_held()            # the user said 'wait'
                    if self._stop.is_set() or self._steered:
                        return
                    if state['handover'] or (cmd.is_action and self._user_active()):
                        state['handover'] = True       # the user has the mouse: nothing more from this reply
                        results.append(f'{cmd.raw} -> not executed, the user took over')
                        continue
                    cmds.append(cmd)
                    outcome = self._execute(cmd, shot)
                    results.append(f'{cmd.raw} -> {outcome}')
                    self._done.append(results[-1])
                    self._log('befehl', f'{cmd.raw} -> {outcome}', task_id)

            rc, reply = self._ask(prompt, shot, sess, task_id, on_line)
            if self._steered and not self._stop.is_set():
                self._steered = False                    # new instruction: plan again from a fresh screenshot
                steps.append((reply, results + ['(interrupted: the user gave a new instruction)']))
                continue
            if state['handover'] and not self._stop.is_set():
                self._yield_to_user(task_id)
                steps.append((reply, results + ['(you paused because the user used mouse or keyboard themselves. They may have '
                                                'changed things or done part of the task: judge from the fresh screenshot.)']))
                continue
            if prose:
                said.append('\n'.join(prose))
                self.spoke.emit(said[-1])
            if self._stop.is_set():
                return 'gestoppt', '\n'.join(said)
            if rc != 0 and not reply:
                self.said.emit(t('Das Kontingent ist aufgebraucht: ') + self._limit_hit + t('. Wähle in den Einstellungen ein anderes Modell.')
                               if self._limit_hit else 'Kein Agent ist erreichbar. Prüfe die Agenten in den Einstellungen.')
                return 'Fehler', 'Agent nicht erreichbar'
            done = state['done']
            if rec_dir:
                if shot:
                    shutil.copy(shot.path, rec_dir / f'schritt_{step:02d}.jpg')
                with open(rec_dir / 'protokoll.jsonl', 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'step': step, 'request': text, 'reply': reply, 'results': results},
                                       ensure_ascii=False) + '\n')
            steps.append((reply, results))
            if state['file'] is not None:                 # the reply ended inside a file: nothing was written
                results.append(f'@file {state["file"][0]} -> not written: the @endfile line is missing, send the file again')
                state['errors'] += 1
            self._deep = any(c.verb == 'think' for c in cmds)
            acted = (any(c.is_action or c.verb in ('look', 'vault', 'think', 'folder') for c in cmds) or bool(state['errors'])
                     or state['wrote'])          # a file was written or refused: the agent sees the outcome and goes on
            if done or not acted:
                return 'fertig', '\n'.join(said)
            time.sleep(0.12)  # let the screen settle before the next picture
        self.said.emit('Ich habe die maximale Schrittzahl erreicht und höre hier auf.')
        return 'fertig', '\n'.join(said)

    # ---- commands ---------------------------------------------------------
    def _wait_for_user(self):
        """If the user moved the pointer, hold back until it rests (pointer quiet period)."""
        if self._expected is None:
            return
        quiet, last, since = self.cfg.get('pointer_quiet_ms', 700) / 1000, self.input.position(), None
        if abs(last[0] - self._expected[0]) <= 3 and abs(last[1] - self._expected[1]) <= 3:
            return
        self._log('hinweis', 'Durch Nutzereingabe unterbrochen, warte kurz')
        since = time.time()
        while time.time() - since < quiet and not self._stop.is_set():
            time.sleep(0.05)
            now = self.input.position()
            if now != last:
                last, since = now, time.time()

    def _user_path(self, raw):
        """Resolve a path the agent gave. Only inside the user's own folders, never into system or start-up locations."""
        home = os.path.realpath(os.path.expanduser('~'))
        text = os.path.expandvars(os.path.expanduser(raw.strip()))
        if not os.path.isabs(text):
            first = text.replace('/', os.sep).split(os.sep)[0].lower()
            base = home if first in ('desktop', 'documents', 'downloads', 'dokumente', 'pictures', 'bilder') else os.path.join(home, 'Desktop')
            text = os.path.join(base, text)
        path = os.path.realpath(text)
        inside = os.path.commonpath([home, path]) == home if os.path.splitdrive(path)[0].lower() == os.path.splitdrive(home)[0].lower() else False
        below = ('\\' + os.path.relpath(path, home).lower() + '\\') if inside else ''     # judged below the home folder only
        blocked = any(part in below for part in ('\\appdata\\', '\\start menu\\', '\\.ssh', '\\.codex', '\\.claude', '\\.config'))
        if not inside or blocked:
            raise ValueError('only inside the user\'s own folders (Desktop, Documents, Downloads, ...)')
        return path

    def _make_folder(self, raw):
        path = self._user_path(raw)
        os.makedirs(path, exist_ok=True)
        return f'ok, folder is {path}'

    def _write_file(self, raw, lines):
        """Create a file from a streamed @file block. Existing files of the user are never overwritten."""
        try:
            path = self._user_path(raw)
            if os.path.exists(path) and path not in self._written:
                return 'not written: a file with that name already exists and was not made by you. Use another name or ask the user'
            text = '\n'.join(lines) + '\n'
            if len(text.encode('utf-8')) > 600_000:
                return 'not written: larger than 600 KB'
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as handle:
                handle.write(text)
            self._written.add(path)
            return f'ok, {len(lines)} lines written to {path} (the file ends with a line break)'
        except (OSError, ValueError) as e:
            return f'failed: {e}'

    def _user_active(self):
        """True while the person at the PC is using mouse or keyboard."""
        return bool(self.watch) and self.watch.idle() < 0.3

    def _yield_to_user(self, task_id):
        """The user took over: wait until they have been quiet for a moment, then carry on."""
        wait = float(self.cfg.get('takeover_wait_ms', 1500)) / 1000
        self._log('pause', 'Du hast übernommen, Iris wartet', task_id)
        self.input.release()                         # nothing Iris held down may stay pressed under the user's hands
        self.status.emit('Pausiert, du bist dran')
        self.cursor_hidden.emit()
        while self.watch and self.watch.idle() < wait and not self._stop.is_set() and not self._steered:
            time.sleep(0.05)
        self._expected = None
        self.status.emit(self._doing or 'Arbeite …')

    def _review(self, x, y, what):
        """Review pause before a consequential click: mark it, wait, and let the user object by touching mouse or keyboard."""
        wait = float(self.cfg.get('review_ms', 4000)) / 1000
        self.status.emit(what + t('? Maus bewegen bricht ab'))
        self.drawn.emit({'shape': 'review', 'x': x, 'y': y, 'r': 26, 'text': what, 'color': '#FFD84D'})
        end, objected = time.time() + wait, False
        while time.time() < end and not self._stop.is_set() and not self._steered:
            if self._user_active():
                objected = True
                break
            time.sleep(0.05)
        self.review_done.emit()
        self.status.emit(self._doing or 'Arbeite …')
        return not (objected or self._stop.is_set() or self._steered)

    def _travel(self, x, y):
        start = self._expected or self.input.position()
        system = self.cfg.get('cursor_style', 'iris') == 'system'
        for px, py in control.glide(start, (x, y), self.cfg.get('cursor_speed', 9000)):
            if self._stop.is_set() or self._user_active():
                return False
            if system:
                self.input.move(px, py)
            self.cursor_moved.emit(px, py)
            time.sleep(1 / 60)
        self._expected = (int(x), int(y))
        return True

    def _execute(self, cmd, shot):
        a, v = cmd.args, cmd.verb
        if cmd.is_action and not self.cfg.get('do_actions', True):
            return 'not executed: control is switched off in the settings'
        if v in ('move', 'click', 'confirm', 'drag', 'draw') or (v == 'scroll' and 'x' in a):
            if not shot:
                return 'not executed: no screenshot to take coordinates from'
            if not (0 <= a['x'] <= shot.width and 0 <= a['y'] <= shot.height):
                return f'not executed: {a["x"]:.0f},{a["y"]:.0f} is outside the {shot.width}x{shot.height} picture'
        try:
            if v == 'status':
                self._say_doing(a['text'][:60])
            elif v in ('move', 'click', 'confirm', 'drag', 'scroll'):
                if not self.watch:
                    self._wait_for_user()              # without input hooks: judge by the pointer position
                parked = self.input.position()
                if 'x' in a:
                    x, y = shot.to_screen(a['x'], a['y'])
                    if not self._travel(x, y):
                        return 'not executed, the user took over'
                if v == 'confirm':
                    if not self._review(x, y, a['text']):
                        return 'not executed: the user objected during the review pause'
                    a = dict(a, button='left', double=False)
                if v in ('click', 'confirm'):
                    self.input.click(x, y, a['button'], a['double'])
                    self.clicked.emit(x, y)
                    # A click into another window hands over the keyboard a moment later. Typing at once was
                    # lost in about one run out of three, so give the window that moment.
                    if isinstance(self.input, control.RealInput):
                        control.wait_until_front(x, y)
                    time.sleep(float(self.cfg.get('click_settle_ms', 150)) / 1000)
                elif v == 'drag':
                    x2, y2 = shot.to_screen(a['x2'], a['y2'])
                    self.input.drag(x, y, x2, y2)
                    self.cursor_moved.emit(x2, y2)
                    self._expected = (int(x2), int(y2))
                elif v == 'scroll':
                    if 'x' in a:
                        self.input.move(x, y)
                    self.input.scroll(a['direction'], a['amount'])
                if self.cfg.get('cursor_style', 'iris') == 'iris' and v != 'move':
                    self.input.move(*parked)    # give the user's own pointer back
                    self._expected = parked
                else:
                    self._expected = self.input.position()
            elif v == 'type':
                self.input.type_text(a['text'], self.cfg.get('text_event_delay_ms', 12))
            elif v == 'key':
                self.input.key(a['combo'])
            elif v == 'sleep':
                self._stop.wait(a['ms'] / 1000)
            elif v == 'open':
                opener = getattr(self.input, 'open_target', control.open_target)
                if not opener(a['text']):
                    return 'started, but no new window came to the front yet'
            elif v == 'close':
                count = getattr(self.input, 'close_target', control.close_target)(a['text'])
                if not count:
                    return f'nothing closed: no open window belongs to "{a["text"]}"'
                return f'ok, {count} window(s) asked to close; a program with unsaved work may show a question'
            elif v == 'switch':
                if not getattr(self.input, 'switch_target', control.switch_target)(a['text']):
                    return f'no open window belongs to "{a["text"]}"; use @open to start it'
            elif v == 'draw':
                shape = dict(a)
                shape['x'], shape['y'] = shot.to_screen(a['x'], a['y'])
                if 'x2' in a:
                    shape['x2'], shape['y2'] = shot.to_screen(a['x2'], a['y2'])
                if 'r' in a:
                    shape['r'] = a['r'] * shot.scale
                self.drawn.emit(shape)
            elif v == 'note':
                self.drawn.emit({'shape': 'note', 'text': a['text'], 'color': a['color'], 'size': a['size']})
            elif v == 'folder':
                return self._make_folder(a['path'])
            elif v == 'erase':
                self.erased.emit()
            elif v == 'remember':
                self.brain.remember(a['text']) if self.brain else self.store.remember(a['text'])
            elif v == 'vault':
                return 'result:\n' + (self.vault.answer(a['text']) if self.vault else 'Kein Vault-Ordner eingestellt.')
            elif v == 'vaultnote':
                if not self.vault:
                    return 'failed: Kein Vault-Ordner eingestellt'
                return f"ok, gespeichert als {self.vault.add_note(a['title'], a['text']).name}"
        except (KeyError, OSError, ValueError) as e:
            return f'failed: {e}'
        return 'ok'
