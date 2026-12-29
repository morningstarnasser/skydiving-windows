"""Fast checks of the parts without a window."""
import json, os, sys

import pytest

from iris import agents, capture, commands, config, control
from iris.store import Store


def test_commands_parse_every_verb():
    reply = '''Ich öffne den Rechner.
@status Öffne den Rechner
@click 120,340
@click 10,20 right double
@move 5.5,6
@drag 1,2 30,40
@scroll down 4 200,300
@type Grüezi, Welt!
@key Ctrl + S
@sleep 250
@open calc.exe
@draw line 1,2,3,4 red
@draw circle 50,60,20 #00FF00
@draw label 10,10: Hier klicken
@erase
@remember Alex mag Tee
@look
@done'''
    cmds, prose, errors = commands.parse(reply)
    assert errors == [] and prose == 'Ich öffne den Rechner.'
    assert [c.verb for c in cmds] == ['status', 'click', 'click', 'move', 'drag', 'scroll', 'type', 'key', 'sleep',
                                      'open', 'draw', 'draw', 'draw', 'erase', 'remember', 'look', 'done']
    assert cmds[1].args == {'x': 120.0, 'y': 340.0, 'button': 'left', 'double': False}
    assert cmds[2].args['button'] == 'right' and cmds[2].args['double'] is True
    assert cmds[4].args == {'x': 1.0, 'y': 2.0, 'x2': 30.0, 'y2': 40.0}
    assert cmds[5].args == {'direction': 'down', 'amount': 4, 'x': 200.0, 'y': 300.0}
    assert cmds[6].args['text'] == 'Grüezi, Welt!' and cmds[7].args['combo'] == 'ctrl+s'
    assert cmds[10].args['color'] == '#FF4D5E' and cmds[11].args == {'shape': 'circle', 'x': 50.0, 'y': 60.0,
                                                                     'r': 20.0, 'color': '#00FF00'}
    assert cmds[12].args['text'] == 'Hier klicken'


def test_commands_prose_is_never_executed():
    """Sentences that merely start with a verb, and @mentions, stay prose."""
    cmds, prose, errors = commands.parse('Click the button at 10,20.\nType your name.\n@maria hat recht.\nopen calc')
    assert cmds == [] and errors == [] and prose.count('\n') == 3


def test_commands_report_bad_arguments_and_accept_legacy_and_fences():
    cmds, _prose, errors = commands.parse('```\n@click hier\n- @key enter\nIRIS:TYPE|Hallo\nIRIS:CLICK|3,4\n```')
    assert [c.verb for c in cmds] == ['key', 'type', 'click'] and cmds[1].args['text'] == 'Hallo'
    assert len(errors) == 1 and '@click hier' in errors[0]


def test_sleep_is_capped():
    assert commands.parse('@sleep 999999')[0][0].args['ms'] == 10000


def test_store_tasks_history_memory(tmp_path):
    store = Store(tmp_path / 'iris.db')
    first = store.add_task('eins', 'codex')
    store.add_task('zwei', 'codex', voice=True)
    store.add_task('eins', 'codex')
    store.set_task(first, 'fertig', 'ok')
    assert store.task(first)[3] == 'fertig' and store.task(first)[6] == 'ok'
    assert store.history() == ['eins', 'zwei']
    store.remember('Notiz')
    store.remember('Notiz')
    assert store.memory() == ['Notiz']
    store.clear_memory()
    assert store.memory() == []
    store.close()


def test_store_marks_interrupted_tasks_on_restart(tmp_path):
    store = Store(tmp_path / 'iris.db')
    task = store.add_task('läuft noch', 'codex')
    store.set_task(task, 'läuft')
    store.close()
    again = Store(tmp_path / 'iris.db')
    assert again.task(task)[3] == 'abgebrochen'
    again.close()


def test_hotkey_combos():
    assert control.parse_combo('ctrl+alt+i') == (0x0002 | 0x0001, ord('I'))
    assert control.parse_combo('ctrl+shift+.') == (0x0002 | 0x0004, 0xBE)
    with pytest.raises(ValueError):
        control.parse_combo('ctrl+alt')
    with pytest.raises(KeyError):
        control.parse_combo('ctrl+nonsense')


def test_glide_ends_on_target():
    points = list(control.glide((0, 0), (300, 400), 1800))
    assert points[-1] == (300, 400) and 1 < len(points) <= 90


def test_shot_maps_picture_to_screen_and_back(tmp_path):
    shot = capture.grab(tmp_path / 's.jpg', 0, 1600)
    main = capture.displays()[0]
    assert main['primary'] and shot.path.stat().st_size > 1000
    assert max(shot.width, shot.height) <= 1600
    assert shot.to_screen(0, 0) == (main['left'], main['top'])
    x, y = shot.to_screen(shot.width, shot.height)
    assert abs(x - (main['left'] + main['width'])) < 2 and abs(y - (main['top'] + main['height'])) < 2
    px, py = shot.to_picture(*shot.to_screen(123, 45))
    assert abs(px - 123) < 0.01 and abs(py - 45) < 0.01


def test_config_roundtrip_keeps_unknown_keys(tmp_path, monkeypatch):
    monkeypatch.setenv('IRIS_HOME', str(tmp_path))
    (tmp_path / 'config.json').write_text(json.dumps({'agent': 'claude', 'mein_extra': 7}), encoding='utf-8')
    cfg = config.load()
    assert cfg['agent'] == 'claude' and cfg['mein_extra'] == 7 and cfg['hotkey'] == 'ctrl+alt+i'
    cfg['speak'] = False
    config.save(cfg)
    assert json.loads((tmp_path / 'config.json').read_text(encoding='utf-8'))['speak'] is False


def test_default_is_codex_over_the_direct_route():
    assert config.DEFAULTS['agent'] == 'direct' and agents.ORDER[:2] == ['direct', 'codex']
    assert config.DEFAULTS['models'] == {}, 'no model is preset: the first one the API offers is used'


def test_streamed_reply_is_handed_over_line_by_line():
    seen = []
    run = agents.AgentRun('direct', 'x', on_line=seen.append)
    text = run._emit_stream(iter(['Hal', 'lo\n@cl', 'ick 1,2\n', '@done']))
    assert seen == ['Hallo', '@click 1,2', '@done'] and text == 'Hallo\n@click 1,2\n@done'


def test_agent_command_lines_never_carry_the_prompt(tmp_path):
    """The prompt goes through stdin or prompt.md, so quotes and line breaks cannot break the call."""
    prompt = 'Zeile 1\n"Zeile" & 2 | %PATH%'
    found = {a['id']: a for a in agents.detect(refresh=True)}
    for agent_id in ('codex', 'claude', 'agy', 'kimi', 'gemini'):
        if not found[agent_id]['exe']:
            continue
        argv, stdin_text = agents.build(agent_id, prompt, model='m1', image=tmp_path / 'screen.jpg', workdir=tmp_path)
        assert all(prompt not in part and '\n' not in part for part in argv), agent_id
        assert 'm1' in argv
        assert stdin_text == prompt or agents.READ_PROMPT in argv
        assert (tmp_path / 'prompt.md').read_text(encoding='utf-8') == prompt
    if found['codex']['exe']:
        argv, _ = agents.build('codex', prompt, image=tmp_path / 'screen.jpg', workdir=tmp_path)
        assert argv[argv.index('-i') + 1] == str(tmp_path / 'screen.jpg') and argv[-2:] == ['--', '-']
        assert argv[argv.index('--sandbox') + 1] == 'read-only'


def test_custom_command_gets_image_placeholder(tmp_path):
    cfg = {'custom_cmd': r'"C:\Mein Agent\a.exe" --bild {image} --datei {prompt_file}'}
    argv, stdin_text = agents.build('custom', 'hallo', image=tmp_path / 'b.jpg', workdir=tmp_path, cfg=cfg)
    assert argv == [r'C:\Mein Agent\a.exe', '--bild', str(tmp_path / 'b.jpg'), '--datei', str(tmp_path / 'prompt.md')]
    assert stdin_text == 'hallo'


def test_agent_run_can_be_cancelled(tmp_path):
    import threading, time
    cfg = {'custom_cmd': [sys.executable, '-c', 'import time; time.sleep(60)']}
    run = agents.AgentRun('custom', 'x', workdir=tmp_path, cfg=cfg)
    threading.Timer(0.8, run.cancel).start()
    started = time.time()
    rc, out = run.run(timeout=30)
    assert time.time() - started < 10 and rc != 0 and out == '' and run.cancelled


# ---- vault ------------------------------------------------------------------------

def _vault(tmp_path):
    from iris.vault import Vault
    root = tmp_path / 'vault'
    (root / 'projekte').mkdir(parents=True)
    (root / 'credentials').mkdir()
    (root / 'projekte' / 'atlas.md').write_text('# Atlas\nAtlas ist die Immobilien-App von Alex. Release im Februar.\n'
                                                    'Zugang: api_key = sk-EXAMPLEexampleEXAMPLEexample00\n', encoding='utf-8')
    (root / 'projekte' / 'garten.md').write_text('# Garten\nTomaten giessen. Atlas wird hier nur einmal erwähnt.', encoding='utf-8')
    (root / 'credentials' / 'server.md').write_text('Atlas Atlas Atlas Passwort: hunter2hunter2', encoding='utf-8')
    (root / 'credentials-server.md').write_text('Atlas ssh root geheim', encoding='utf-8')
    return Vault(root), root


def test_vault_finds_the_best_note_first(tmp_path):
    vault, _root = _vault(tmp_path)
    found = vault.search('Wann ist der Release von Atlas?')
    assert [path for path, _text in found] == ['projekte/atlas.md', 'projekte/garten.md']
    assert 'Februar' in found[0][1]


def test_vault_never_returns_credential_notes_and_blanks_secret_values(tmp_path):
    vault, _root = _vault(tmp_path)
    text = vault.answer('Atlas Passwort api_key ssh')
    assert 'credentials' not in text and 'hunter2' not in text and 'geheim' not in text
    assert 'sk-EXAMPLEexample' not in text and '[entfernt]' in text


def test_vault_notes_are_created_new_and_never_overwritten(tmp_path):
    vault, root = _vault(tmp_path)
    first = vault.add_note('Idee: Excel', 'Iris soll Excel können.')
    second = vault.add_note('Idee: Excel', 'Zweite Fassung.')
    assert first != second and first.parent == root / 'iris' and 'Iris soll Excel können.' in first.read_text(encoding='utf-8')
    assert 'Zweite Fassung.' in second.read_text(encoding='utf-8')
    assert (root / 'projekte' / 'atlas.md').read_text(encoding='utf-8').startswith('# Atlas'), 'existing notes stay untouched'


def test_vault_without_folder_says_so(tmp_path):
    from iris.vault import Vault
    assert 'Kein Vault-Ordner' in Vault('').answer('irgendwas')
    assert Vault(tmp_path / 'gibt-es-nicht').search('x y z') == []


def test_vaultnote_command_parses_title_and_text():
    cmds, _prose, errors = commands.parse('@vault Atlas Release\n@vaultnote Einkauf: Milch und Brot\n@vaultnote ohne doppelpunkt')
    assert [c.verb for c in cmds] == ['vault', 'vaultnote'] and cmds[1].args == {'title': 'Einkauf', 'text': 'Milch und Brot'}
    assert len(errors) == 1


# ---- memory -----------------------------------------------------------------------

def test_brain_in_notes_mode_uses_the_plain_list_and_never_loads_mem0(tmp_path):
    from iris.brain import Brain
    store = Store(tmp_path / 'iris.db')
    brain = Brain(store, tmp_path, mode='notes')
    brain.remember('Alex trinkt Tee')
    assert brain.recall('Was trinke ich?') == ['Alex trinkt Tee'] and brain.all() == ['Alex trinkt Tee']
    assert brain._mem is None and 'Notizliste' in brain.status()
    brain.clear()
    assert brain.recall('x') == []
    store.close()


def test_brain_falls_back_to_notes_when_mem0_cannot_start(tmp_path):
    from iris.brain import Brain

    class NoProxy:
        OLLAMA_URL = 'http://127.0.0.1:1'
        @staticmethod
        def _proxy():
            return None
        @staticmethod
        def ollama_models():
            return []

    store = Store(tmp_path / 'iris.db')
    brain = Brain(store, tmp_path, agents_module=NoProxy)
    brain.remember('Notiz bleibt nutzbar')
    assert not brain.active and 'API-Schlüssel' in brain.problem
    assert brain.recall('irgendwas') == ['Notiz bleibt nutzbar'] and 'nicht verfügbar' in brain.status()
    store.close()


def test_switched_off_memory_recalls_nothing(tmp_path):
    from iris.brain import Brain
    store = Store(tmp_path / 'iris.db')
    store.remember('geheim')
    assert Brain(store, tmp_path, enabled=False, mode='notes').recall('x') == []
    store.close()


def test_everyday_program_names_resolve(monkeypatch, tmp_path):
    assert control.resolve_app('Rechner') == 'calc' and control.resolve_app('Editor') == 'notepad'
    assert control.resolve_app('https://gmail.com') == 'https://gmail.com'
    chrome = tmp_path / 'Google' / 'Chrome' / 'Application' / 'chrome.exe'
    chrome.parent.mkdir(parents=True)
    chrome.write_bytes(b'')
    monkeypatch.setenv('ProgramFiles', str(tmp_path))
    assert control.resolve_app('Chrome') == str(chrome), 'Chrome must mean Google Chrome when it is installed'


def test_vault_returns_the_passage_that_holds_the_answer_even_far_down_the_note(tmp_path):
    from iris.vault import Vault
    root = tmp_path / 'vault'
    root.mkdir()
    filler = '\n\n'.join(f'Absatz {i} über etwas anderes, lang und ohne Bezug.' * 6 for i in range(30))
    (root / 'api.md').write_text(f'# Gateway\n\n{filler}\n\n- Das Gateway ist über Port 9000 erreichbar.\n', encoding='utf-8')
    text = Vault(root).answer('Über welchen Port ist das Gateway erreichbar?')
    assert 'Port 9000' in text


def test_confirm_command_is_an_action_with_target_and_label():
    cmd = commands.parse('@confirm 640,410: E-Mail senden')[0][0]
    assert cmd.verb == 'confirm' and cmd.is_action and cmd.args == {'x': 640.0, 'y': 410.0, 'text': 'E-Mail senden'}


def test_web_address_opens_in_the_browser_in_use_not_in_the_default_one(monkeypatch, tmp_path):
    chrome = tmp_path / 'chrome.exe'
    chrome.write_bytes(b'')
    started, opened_default = [], []
    monkeypatch.setattr(control, 'foreground_exe', lambda: str(chrome))
    monkeypatch.setattr(control.subprocess, 'Popen', lambda argv, **kw: started.append(argv))
    monkeypatch.setattr(control.os, 'startfile', lambda target: opened_default.append(target), raising=False)
    titles = iter(['Neuer Tab - Google Chrome'] + ['Google Flüge - Google Chrome'] * 50)
    monkeypatch.setattr(control, 'foreground_title', lambda: next(titles))
    assert control.open_target('https://www.google.com/travel/flights', wait=2)
    assert started == [[str(chrome), 'https://www.google.com/travel/flights']] and opened_default == []
    monkeypatch.setattr(control, 'foreground_exe', lambda: r'C:\Windows\notepad.exe')
    assert control.browser_in_use() == str(chrome), 'the browser last used stays the one to use'


def test_a_misheard_program_name_finds_the_program_that_exists():
    from iris import control
    assert control.find_app('Clued').endswith('Claude!App') and control.find_app('claude').endswith('Claude!App')
    assert control.find_app('orka').endswith('Orca.lnk') and control.find_app('Visual Studio').endswith('VSCode')
    assert control.find_app('Zeitung') is None and control.find_app('Clued', fuzzy=False) is None


def test_close_and_switch_are_commands_and_close_needs_no_name():
    found, _text, errors = commands.parse('@close brave\n@close\n@switch Snake')
    assert not errors and [(c.verb, c.args['text']) for c in found] == [('close', 'brave'), ('close', ''), ('switch', 'Snake')]
    assert all(c.is_action for c in found)


def test_when_the_chosen_model_family_is_gone_a_comparable_route_takes_over(monkeypatch):
    offered = ['claude/claude-haiku-5-5', 'claude/claude-opus-5-6', 'claude/claude-sonnet-5', 'claude/claude-sonnet-5-6', 'cline/glm-5.3']
    monkeypatch.setattr(agents, 'model_choices', lambda agent, max_age=0: offered)
    model, note = agents.resolve_model({'models': {'direct': 'codex/gpt-6.2-sol'}}, 'direct')
    assert model == 'claude/claude-sonnet-5-6' and 'codex/gpt-6.2-sol' in note
    assert agents.best_route(offered + ['codex/gpt-7-sol']) == 'codex/gpt-7-sol'
    assert agents.best_route(['claude/claude-opus-5', 'cline/x']) == 'claude/claude-opus-5' and agents.best_route(['cline/x']) == 'cline/x'
    assert agents.best_route([]) == ''


def test_quota_limits_cover_the_provider_and_plain_rate_limits_only_the_model():
    assert agents.note_limit('codex/gpt-6.2-sol', 429, '{"error":{"last_upstream_error":"usage_limit_reached","reset_seconds":9}}')
    assert agents.limited('codex/gpt-7-sol') and not agents.limited('claude/claude-sonnet-5-6')
    assert agents.note_limit('cline/kimi-k3', 429, 'rejected') and agents.limited('cline/kimi-k3') and not agents.limited('cline/glm-5.3')
    assert not agents.note_limit('claude/claude-opus-5', 500, 'broken') and not agents.limited('claude/claude-opus-5')
    assert agents.best_route(['codex/gpt-7-sol', 'claude/claude-opus-5']) == 'claude/claude-opus-5'
    assert agents.best_route(['claude/claude-sonnet-6', 'claude/claude-opus-5-6', 'claude/claude-opus-6'], like='claude/claude-opus-5') == 'claude/claude-opus-6'


def test_a_correction_while_the_reply_is_streaming_does_not_break_the_task(monkeypatch):
    """cancel() closes the reply under the reading thread; http.client then raises AttributeError ('peek')."""
    run = agents.AgentRun('direct', 'x', 'claude/claude-sonnet-5-6')

    class Reply:
        status = 200

        def __iter__(self):
            run.cancelled = True
            raise AttributeError("'NoneType' object has no attribute 'peek'")

    monkeypatch.setattr(agents, '_proxy', lambda: ('http://localhost', 'k'))
    monkeypatch.setattr(agents, '_open_stream', lambda *a, **k: Reply())
    assert run.run(5) == (1, '')


class _Nvidia:
    """A small stand-in for NVIDIA's API: a list that changes, one model that sees, one that does not, one that is down."""
    def __init__(self):
        import http.server, threading
        self.names = ['a/sees', 'b/text-only', 'c/down', 'e/gone', 'f/silent', 'nvidia/some-embed-1b']
        self.asked, self.bodies, self.reply = [], [], '@done'            # c/down: built for pictures, which are refused
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def answer(self, code, body, kind='application/json'):
                self.send_response(code); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

            def do_GET(self):
                self.answer(200, json.dumps({'data': [{'id': n} for n in outer.names]}).encode())

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                outer.asked.append(body['model'])
                outer.bodies.append(body)
                picture = 'image_url' in json.dumps(body['messages'])
                if 'gone' in body['model']: return self.answer(404, b'{}')
                if 'silent' in body['model']: return self.answer(503, b'{}')
                if 'text-only' in body['model'] and picture: return self.answer(400, b'{}')
                if 'down' in body['model'] and picture: return self.answer(503, b'{}')
                if body.get('stream'):
                    piece = json.dumps({'choices': [{'delta': {'content': outer.reply}}]})
                    return self.answer(200, f'data: {piece}\n\ndata: [DONE]\n\n'.encode(), 'text/event-stream')
                self.answer(200, b'{"choices":[{"message":{"content":"ok"}}]}')
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}/v1'


def test_nvidia_models_are_fetched_live_and_tried_for_pictures(monkeypatch):
    api = _Nvidia()
    monkeypatch.setattr(agents, '_nvidia', lambda: (api.base, 'k'))
    assert agents.nvidia_pick() == 'a/sees'
    assert agents.model_choices('nvidia') == ['a/sees', 'c/down', 'b/text-only', 'f/silent'], 'best first; nothing closed to us'
    assert [agents.nvidia_state(n) for n in ('a/sees', 'b/text-only', 'c/down', 'e/gone', 'f/silent')] == ['yes', 'text', 'words', 'no', 'down']
    assert agents.takes_pictures('nvidia', 'a/sees') and not agents.takes_pictures('nvidia', 'c/down') and agents.takes_pictures('direct', 'x')
    run = agents.AgentRun('nvidia', 'x')
    assert run.run(5) == (0, '@done') and api.asked[-1] == 'a/sees'
    api.names = ['c/down', 'd/new-sees']                       # one model gone, a new one there
    assert set(agents.model_choices('nvidia')) == {'c/down', 'd/new-sees'}
    assert agents.nvidia_pick() == 'd/new-sees', 'waits for a check that is already running'
    api.names = ['b/text-only', 'c/down', 'f/silent']          # NVIDIA takes no pictures at all
    agents._lists.pop('nvidia', None)
    assert agents.nvidia_pick() == 'c/down', 'a model built for pictures comes before one that only knows text'
    api.server.shutdown()


def test_a_model_that_gets_no_picture_is_handed_the_screen_in_words(iris, monkeypatch):
    from iris import sight
    api = _Nvidia()
    api.names, api.reply = ['c/down'], '@click 40,30\n@done'
    monkeypatch.setattr(agents, '_nvidia', lambda: (api.base, 'k'))
    monkeypatch.setattr(sight, 'describe', lambda shot: 'THE SCREEN IN WORDS\nbutton "OK" 40,30')
    app = iris.start(agent='nvidia', auto_fallback=False)
    assert iris.run('Drück OK')[3] == 'fertig'
    sent = api.bodies[-1]['messages'][0]['content']
    assert [part['type'] for part in sent] == ['text'], 'no picture goes to a model that refuses pictures'
    assert 'button "OK" 40,30' in sent[0]['text'] and 'screenshot is attached' not in sent[0]['text']
    assert any(event[0] == 'click' for event in iris.input.calls), iris.input.calls
    assert any('Bildschirm als Text' in str(row) for row in app.store.logs())

    agents._sees.clear()
    api.names = ['a/sees', 'c/down']                           # pictures work again: back to the screenshot, by itself
    agents._lists.pop('nvidia', None)
    assert iris.run('Drück OK')[3] == 'fertig'
    sent = api.bodies[-1]
    assert sent['model'] == 'a/sees' and [part['type'] for part in sent['messages'][0]['content']] == ['text', 'image_url']
    assert 'screenshot is attached' in sent['messages'][0]['content'][0]['text']
    api.server.shutdown()


def test_the_screen_in_words_names_a_real_button_and_reads_real_text(tmp_path, monkeypatch):
    """A real window of another program: its button is found by name, its label is read, both where they really are."""
    import ctypes, subprocess, time
    pytest.importorskip('comtypes')
    pytest.importorskip('winrt.windows.media.ocr')
    from iris import sight
    window = subprocess.Popen([sys.executable, '-c', (
        'import sys\nfrom PySide6.QtWidgets import *\nfrom PySide6.QtCore import Qt\na = QApplication(sys.argv)\n'
        # Other windows change the orientation Windows OCR infers. Keep a real window on a plain
        # background, with a distinct title so recognising the title cannot satisfy the label check.
        'bg = QWidget(); bg.setStyleSheet("background: white"); bg.showFullScreen()\n'
        'w = QWidget(); w.setWindowTitle("Iris OCR fixture"); w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)\n'
        'w.setStyleSheet("background: white; color: black; font-size: 22px")\n'
        'box = QVBoxLayout(w); box.addWidget(QLabel("Kontostand Sichttest")); box.addWidget(QPushButton("Absenden"))\n'
        'w.setGeometry(300, 300, 460, 170); w.show(); w.raise_(); a.exec()')])
    try:
        user32, hwnd, deadline = ctypes.windll.user32, 0, time.time() + 15
        while not hwnd and time.time() < deadline:
            time.sleep(.1)
            hwnd = user32.FindWindowW(None, 'Iris OCR fixture')
        assert hwnd, 'the test window did not open'
        time.sleep(.6)
        monkeypatch.setattr(sight, '_windows', lambda: (hwnd,))
        shot = capture.grab(tmp_path / 'screen.jpg')
        box = ctypes.wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(box))
        (left, top), (right, bottom) = shot.to_picture(box.left, box.top), shot.to_picture(box.right, box.bottom)
        inside = lambda line: left < int(line.rsplit(' ', 1)[1].split(',')[0]) < right and top < int(line.rsplit(',', 1)[1]) < bottom
        words = sight.describe(shot).splitlines()
        button = [line for line in words if line.startswith('button "Absenden"')]
        assert button and inside(button[0]), words[:12]
        label = [line for line in words if line.startswith('"') and 'Sichttest' in line]
        assert label and inside(label[0]), [line for line in words if line.startswith('"')][:40]
        assert int(label[0].rsplit(',', 1)[1]) < int(button[0].rsplit(',', 1)[1]), 'the label sits above the button'
    finally:
        window.kill()


def test_nvidia_without_a_key_is_shown_as_not_set_up(monkeypatch):
    monkeypatch.setattr(agents, '_nvidia', lambda: None)
    row = next(a for a in agents.detect(refresh=True) if a['id'] == 'nvidia')
    assert not row['logged_in'] and agents.model_choices('nvidia') == []
    agents._cache.update(at=0.0, list=None)


# ---------------------------------------------------------------- setup

@pytest.fixture
def setup_program(monkeypatch, tmp_path):
    import importlib.util, pathlib, tempfile
    spec = importlib.util.spec_from_file_location('installer', pathlib.Path(__file__).parent.parent / 'packaging' / 'installer.py')
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    target, temp = tmp_path / 'Programs' / 'App', tmp_path / 'temp'
    (target / 'sub').mkdir(parents=True)
    temp.mkdir()
    (target / 'app.exe').write_bytes(b'old')
    (target / 'sub' / 'lib.dll').write_bytes(b'old')
    monkeypatch.setattr(installer, 'TARGET', target)
    monkeypatch.setattr(tempfile, 'tempdir', str(temp))
    return installer, target, temp


@pytest.fixture
def scanner(setup_program):
    """Keeps the program file loaded: Windows then refuses to delete it but lets it move, as with a scanner or the
    uninstaller itself."""
    import ctypes, shutil, sys
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32')
    kernel.LoadLibraryExW.restype = wintypes.HMODULE
    kernel.FreeLibrary.argtypes = [wintypes.HMODULE]
    program = setup_program[1] / 'app.exe'
    shutil.copy(sys.executable, program)
    module = kernel.LoadLibraryExW(str(program), None, 0x20)     # as an image, without running it
    assert module
    held = [module]
    release = lambda: held and kernel.FreeLibrary(held.pop())
    yield release
    release()


def test_setup_clears_the_folder_while_the_program_is_held(setup_program, scanner):
    installer, target, _ = setup_program
    installer.clear(target)
    assert not target.exists()
    target.mkdir()
    (target / 'app.exe').write_bytes(b'new')                     # an update can write the same name at once
    assert (target / 'app.exe').read_bytes() == b'new'


def test_uninstall_cleanup_keeps_trying_and_spares_a_new_install(setup_program, scanner):
    import subprocess, time
    installer, target, temp = setup_program
    trash = installer.clear(target)
    job = subprocess.Popen(installer.cleanup_command(target, trash), creationflags=0x08000000)
    try:
        time.sleep(5)                                            # the first round is over, the file is still held
        target.mkdir(exist_ok=True)
        (target / 'app.exe').write_bytes(b'new')
        scanner()
        deadline = time.time() + 15
        while trash.exists() and time.time() < deadline:
            time.sleep(.2)
        assert not trash.exists()
        time.sleep(3.5)                                          # one more round
        assert (target / 'app.exe').read_bytes() == b'new'
    finally:
        subprocess.run(['taskkill', '/PID', str(job.pid), '/T', '/F'], capture_output=True, creationflags=0x08000000)


def test_the_screen_in_words_looks_past_a_window_of_iris_itself(qt, monkeypatch):
    """After a typed request Iris's own window can still be the one in front: the program below it is what counts."""
    import ctypes
    from PySide6.QtWidgets import QWidget
    from iris import sight
    own = QWidget()
    own.setWindowTitle('Iris eigenes Fenster')
    own.show()
    try:
        monkeypatch.setattr(ctypes.windll.user32, 'GetForegroundWindow', lambda: int(own.winId()))
        front = sight._windows()[0]
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(front, ctypes.byref(pid))
        assert front and pid.value != os.getpid()
    finally:
        own.close()


# ---- updates ----------------------------------------------------------------
def _release(version='9.0.0', digest=None, body='', name=None):
    from iris import updates
    asset = {'name': name or updates.ASSET, 'url': 'https://api.example/asset/1', 'size': 5}
    if digest:
        asset['digest'] = 'sha256:' + digest
    return {'tag_name': 'v' + version, 'html_url': 'https://example/release', 'body': body, 'assets': [asset]}


def test_update_versions_compare_by_number_not_by_text():
    from iris import updates
    assert updates.number('v2.10.1') == (2, 10, 1)
    assert updates.newer({'version': '2.10.0'}, '2.9.9') and not updates.newer({'version': '2.9.9'}, '2.10.0')
    assert not updates.newer({'version': '2.4.0'}, '2.4.0') and not updates.newer(None, '1.0')


def test_update_reads_the_release_and_its_checksum(monkeypatch):
    import hashlib
    from iris import updates
    monkeypatch.setattr(updates, 'REPO', 'someone/project')
    sha = hashlib.sha256(b'setup').hexdigest()
    asked = []
    info = updates.latest(lambda url: asked.append(url) or _release(digest=sha))
    assert asked == ['https://api.github.com/repos/someone/project/releases/latest']
    assert info == {'version': '9.0.0', 'page': 'https://example/release', 'url': 'https://api.example/asset/1', 'size': 5, 'sha256': sha}
    # no digest from GitHub: the one checksum in the release text counts, in any letter case
    assert updates.latest(lambda url: _release(body=f'SHA-256 of the setup:\n`{sha.upper()}`'))['sha256'] == sha
    # two different checksums in the text: none is trusted
    assert updates.latest(lambda url: _release(body=f'{sha} and {"0" * 64}'))['sha256'] == ''


def test_update_check_gives_up_quietly(monkeypatch):
    from iris import updates
    assert updates.latest(lambda url: _release()) is None                     # switched off: REPO is empty in tests
    monkeypatch.setattr(updates, 'REPO', 'someone/project')

    def offline(url):
        raise OSError('no network')
    assert updates.latest(offline) is None
    assert updates.latest(lambda url: _release(name='other-file.zip')) is None    # release without the setup file
    assert updates.latest(lambda url: {'message': 'Not Found'}) is None
    assert updates.latest(lambda url: dict(_release(), tag_name='nightly')) is None


def test_update_download_is_kept_only_if_the_checksum_matches(tmp_path):
    import hashlib, io
    from iris import updates
    data = b'setup file'
    info = {'version': '9.0.0', 'url': 'u', 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    (tmp_path / 'left-over.exe').write_bytes(b'old')
    path = updates.download(info, tmp_path, opener=lambda url: io.BytesIO(data))
    assert path.read_bytes() == data and path.name.endswith('-9.0.0.exe')
    assert [f.name for f in tmp_path.iterdir()] == [path.name]                  # the earlier download is gone
    for bad in (dict(info, sha256='0' * 64), dict(info, size=3), dict(info, sha256='')):
        with pytest.raises(ValueError):
            updates.download(bad, tmp_path, opener=lambda url: io.BytesIO(data))
        assert list(tmp_path.iterdir()) == []                                   # nothing that could be started by mistake


def test_update_over_http_keeps_the_token_away_from_the_storage_host(tmp_path, monkeypatch):
    """Against a local server: release, redirect to the file, checksum. The token goes to the API only."""
    import hashlib, http.server, threading
    from iris import updates
    data = b'x' * 3000
    seen = {}

    class Server(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            seen[self.path] = (self.headers.get('Authorization'), self.headers.get('User-Agent'))
            if self.path == '/blob':
                self.send_response(200)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(302)
                self.send_header('Location', '/blob')
                self.end_headers()

    server = http.server.HTTPServer(('127.0.0.1', 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(updates, '_token', lambda: 'geheim')
        info = {'version': '9.0.0', 'url': f'http://127.0.0.1:{server.server_port}/asset', 'size': len(data),
                'sha256': hashlib.sha256(data).hexdigest()}
        assert updates.download(info, tmp_path).read_bytes() == data
    finally:
        server.shutdown()
        server.server_close()
    assert seen['/asset'][0] == 'Bearer geheim' and seen['/blob'][0] is None
    assert all('python' not in agent.lower() and updates.__version__ not in agent for _, agent in seen.values())
