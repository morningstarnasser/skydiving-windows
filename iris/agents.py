"""Find the agents installed and signed in on this PC and run one turn with them.

Default is Codex. The prompt never travels as a command-line argument: it goes
through stdin or a prompt file, so line breaks and quotes survive the .cmd shims.
"""
import base64, http.client, json, os, pathlib, re, shlex, shutil, subprocess, threading, time, tomllib, urllib.error, urllib.parse, urllib.request

HOME = pathlib.Path.home()
OLLAMA_URL = os.environ.get('IRIS_OLLAMA_URL', 'http://127.0.0.1:11434')
READ_PROMPT = ('Read the file prompt.md in the current directory and follow it exactly. '
               'Your reply must contain only what that file asks for.')
ORDER = ['direct', 'codex', 'claude', 'agy', 'nvidia', 'kimi', 'gemini', 'ollama', 'custom']
HTTP = ('direct', 'nvidia')          # spoken to over an OpenAI-compatible API, without a command-line program
LABELS = {'direct': 'OpenAI-kompatible API direkt (am schnellsten)', 'codex': 'Codex (Kommandozeile)', 'claude': 'Claude Code', 'agy': 'Gemini über Antigravity (agy)', 'nvidia': 'NVIDIA (NIM)', 'kimi': 'Kimi',
          'gemini': 'Gemini CLI', 'ollama': 'Lokale Modelle (Ollama)', 'custom': 'Eigener Befehl'}
_NO_WINDOW = 0x08000000
_cache = {'at': 0.0, 'list': None}


def _find(names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def _exists(paths):
    return any(pathlib.Path(p).exists() for p in paths)


def ollama_models():
    try:
        with urllib.request.urlopen(OLLAMA_URL + '/api/tags', timeout=3) as r:
            return [m['name'] for m in json.load(r).get('models', [])]
    except (OSError, ValueError):
        return []


def detect(refresh=False, cfg=None):
    """List of dicts: id, label, exe, logged_in, models (Ollama only). Cached for 30 s."""
    if _cache['list'] is not None and not refresh and time.time() - _cache['at'] < 30:
        found = [dict(a) for a in _cache['list']]
    else:
        found = []

        def add(id_, label, exe, logged):
            found.append({'id': id_, 'label': label, 'exe': exe, 'logged_in': bool(exe and logged)})

        add('direct', LABELS['direct'], (_proxy() or (None,))[0], True)
        add('codex', LABELS['codex'], _find(['codex', 'codex.cmd']), _exists([HOME / '.codex' / 'auth.json']))
        add('claude', LABELS['claude'], _find(['claude', 'claude.exe']),
            _exists([HOME / '.claude' / '.credentials.json', HOME / '.claude.json']))
        add('agy', LABELS['agy'], _find(['agy', 'agy.cmd', 'agy.exe']),
            _exists([HOME / 'AppData' / 'Local' / 'agy', HOME / '.antigravity',
                     HOME / 'AppData' / 'Roaming' / 'Antigravity']))
        add('nvidia', LABELS['nvidia'], (_nvidia() or (None,))[0], True)
        add('kimi', LABELS['kimi'], _find(['kimi', 'kimi.exe']),
            _exists([HOME / '.kimi-code' / 'config.toml', HOME / '.kimi-code' / 'credentials']))
        add('gemini', LABELS['gemini'], _find(['gemini', 'gemini.cmd']), _exists([HOME / '.gemini']))
        oll = _find(['ollama', 'ollama.exe'])
        models = ollama_models()
        found.append({'id': 'ollama', 'label': LABELS['ollama'], 'exe': oll or OLLAMA_URL,
                      'logged_in': bool(models), 'models': models})
        _cache.update(at=time.time(), list=[dict(a) for a in found])
    custom = (cfg or {}).get('custom_cmd')
    found.append({'id': 'custom', 'label': LABELS['custom'], 'exe': custom or None,
                  'logged_in': bool(custom)})
    return found


_proxy_refresh = threading.Lock()
_lists = {}                      # name -> (fetched at, list)


def _fresh(name, fetch, max_age):
    """Fetch a model list anew unless the last fetch is younger than max_age seconds."""
    at, items = _lists.get(name, (0.0, []))
    if time.time() - at >= max_age:
        items = fetch()
        _lists[name] = (time.time(), items)
    return list(items)


def _proxy():
    """(base URL, key) of the OpenAI-compatible API for the direct route, or None.

    IRIS_API_BASE and IRIS_API_KEY choose any compatible endpoint (a gateway, a local server);
    without them OPENAI_API_KEY is used against api.openai.com. The key never leaves this module.
    """
    key = (os.environ.get('IRIS_API_KEY') or os.environ.get('OPENAI_API_KEY') or '').strip()
    base = (os.environ.get('IRIS_API_BASE') or 'https://api.openai.com/v1').rstrip('/')
    return (base, key) if key else None


def _nvidia():
    """(base URL, key) of NVIDIA's API, or None. Key from NVIDIA_API_KEY or the file ~/.config/nvidia/api.key."""
    key = os.environ.get('NVIDIA_API_KEY', '').strip()
    if not key:
        try:
            key = (HOME / '.config' / 'nvidia' / 'api.key').read_text(encoding='utf-8').strip()
        except OSError:
            return None
    return ('https://integrate.api.nvidia.com/v1', key) if key else None


def endpoint(agent_id):
    return _nvidia() if agent_id == 'nvidia' else _proxy()


# Entries of NVIDIA's list that cannot hold a conversation: embeddings, filters, translation, detectors.
_NO_CHAT = re.compile(r'embed|guard|safety|nvclip|retriever|translate|detector|starcoder|gliner|decider|decision|rerank|reward|parse|calibration')


def _fetch_nvidia_models():
    try:
        base, key = _nvidia()
        req = urllib.request.Request(base + '/models', headers={'Authorization': 'Bearer ' + key})
        with urllib.request.urlopen(req, timeout=8) as r:
            return sorted({m['id'] for m in json.load(r).get('data', []) if not _NO_CHAT.search(m['id'])})
    except (OSError, ValueError, KeyError, TypeError):
        return []


# a small blue square: enough to learn whether a model takes pictures at all
_PIXELS = 'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAUUlEQVR42u3PMQ0AMAgAMJgt3CGaeyo4SFoHzeqJy14cJyAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgILDvAz5hAjOv37NZAAAAAElFTkSuQmCC'
_sees = {}                       # model -> (checked at, 'yes' | 'no' | 'down', seconds it took)
_checking = threading.Lock()


def _nvidia_try(model, content, timeout):
    """One tiny request: '' when it was answered, else the HTTP status, or 0 when nothing came back."""
    try:
        base, key = _nvidia()
        body = {'model': model, 'max_tokens': 1, 'messages': [{'role': 'user', 'content': content}]}
        req = urllib.request.Request(base + '/chat/completions', data=json.dumps(body).encode(),
                                     headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read()
        return ''
    except urllib.error.HTTPError as e:
        return e.code
    except (OSError, ValueError, TypeError):
        return 0


def check_vision(model, timeout=10):
    """Try an NVIDIA model once, with a tiny picture and, if that is refused, with text alone.

    'yes'    takes pictures
    'words'  takes pictures by design, but NVIDIA is refusing them right now: it answers text
    'text'   never takes pictures, answers text
    'no'     not open to this account, or no chat model
    'down'   does not answer

    Iris hands the last two usable kinds the screen in words (see sight.py). NVIDIA's list does not say which models
    see, and it changes often, so new ones are tried instead of being named here.
    """
    at, known, _took = _sees.get(model, (0.0, '', 0.0))
    if known and time.time() - at < (86400 if known in ('yes', 'no') else 300):
        return known
    began = time.time()
    picture = _nvidia_try(model, [{'type': 'text', 'text': 'ok?'},
                                  {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + _PIXELS}}], timeout)
    result = 'yes'
    if picture != '':
        result = 'down'
        if picture:                                         # it answered, with a refusal: is text alone welcome?
            began = time.time()
            text = _nvidia_try(model, 'ok?', timeout)
            refused = picture in (400, 403, 404, 410, 415, 422)
            result = ('text' if refused else 'words') if text == '' else ('no' if refused else 'down')
    _sees[model] = (time.time(), result, time.time() - began)
    return result


def takes_pictures(agent_id, model):
    """Whether this model can be sent the screenshot. Only NVIDIA models are ever in doubt."""
    return agent_id != 'nvidia' or not model or check_vision(model) == 'yes'


def _check_all(names, wait=False):
    from concurrent.futures import ThreadPoolExecutor
    if _checking.acquire(blocking=wait):               # one round at a time; `wait` queues behind a running one
        try:
            with ThreadPoolExecutor(5) as pool:
                list(pool.map(check_vision, names))
        finally:
            _checking.release()


def nvidia_state(model):
    return _sees.get(model, (0.0, '', 0.0))[1]


def nvidia_checking():
    return _checking.locked()


def nvidia_models(max_age=0):
    """What NVIDIA offers right now, best first: models that see, then those that work from the screen in words
    (the ones built for pictures first), each group fastest first, then the unproven ones.

    Models that are not open to this account are left out. New names are tried in the background, so the list is there
    at once.
    """
    names = _fresh('nvidia', _fetch_nvidia_models, max_age)
    if names:
        threading.Thread(target=_check_all, args=(names,), daemon=True).start()
    rank = {'yes': 0, 'words': 1, 'text': 2, '': 3, 'down': 4}
    return sorted((n for n in names if nvidia_state(n) != 'no'),
                  key=lambda n: (rank[nvidia_state(n)], _sees.get(n, (0, '', 0.0))[2] if rank[nvidia_state(n)] < 3 else 0, n))


def nvidia_pick():
    """The model for 'automatic': the fastest one that has just proven to see. While NVIDIA takes no pictures at all,
    the fastest one that answers text, preferring those built for pictures. '' when none answers."""
    names = _fresh('nvidia', _fetch_nvidia_models, 60)
    if not any(nvidia_state(n) == 'yes' and time.time() - _sees[n][0] < 86400 for n in names):
        _check_all(names, wait=True)
    return next((n for n in nvidia_models(60) if nvidia_state(n) in ('yes', 'words', 'text') and not limited(n)), '')


def _fetch_proxy_routes(timeout=5):
    try:
        base, key = _proxy()
        req = urllib.request.Request(base + '/models', headers={'Authorization': 'Bearer ' + key})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return sorted(m['id'] for m in json.load(r).get('data', []))
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _fetch_agy_models():
    exe = _find(['agy', 'agy.cmd', 'agy.exe'])
    if not exe:
        return []
    try:
        out = subprocess.run([exe, 'models'], capture_output=True, text=True, timeout=30, encoding='utf-8', errors='replace',
                             stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [line.split('\t')[0].strip() for line in out.splitlines() if '\t' in line]


def proxy_routes(max_age=0):
    """Models the OpenAI-compatible API of the direct route offers.

    [] when no key is set or the API cannot be reached.
    """
    with _proxy_refresh:
        return _fresh('proxy', _fetch_proxy_routes, max_age)


def warm_proxy_routes():
    """Refresh a stale catalogue while the user types or speaks. Never send a prompt or screenshot here."""
    if time.time() - _lists.get('proxy', (0, []))[0] < 60 or _proxy_refresh.locked():
        return

    def warm():
        with _proxy_refresh:
            if time.time() - _lists.get('proxy', (0, []))[0] >= 60:
                routes = _fetch_proxy_routes(timeout=1)
                if routes:                            # let the actual request retry a failed prefetch
                    _lists['proxy'] = (time.time(), routes)

    threading.Thread(target=warm, daemon=True).start()


def agy_models(max_age=0):
    """Gemini models the signed-in Antigravity account offers (`agy models`)."""
    return _fresh('agy', _fetch_agy_models, max_age)


def model_choices(agent_id, max_age=0):
    """Models an agent offers right now. Fetched anew on every call unless max_age allows a recent list.

    Models that disappeared upstream are gone from the list, new ones are in it.
    """
    if agent_id == 'ollama':
        return _fresh('ollama', ollama_models, max_age)
    if agent_id == 'agy':
        return agy_models(max_age)
    if agent_id == 'nvidia':
        return nvidia_models(max_age)
    if agent_id in ('codex', 'direct'):
        return sorted(proxy_routes(max_age), key=lambda r: (not r.startswith('codex/'), r))
    if agent_id == 'claude':
        return [r for r in proxy_routes(max_age) if r.startswith('claude/')]
    return []


def model_for(cfg, agent_id):
    """The model chosen for this agent ('' = the agent's own default)."""
    models = cfg.get('models') or {}
    if agent_id in models:
        return models[agent_id] or ''
    return cfg.get('model', '') if agent_id == cfg.get('agent') else ''


def _newest_codex(routes):
    """Highest-numbered codex/gpt-N-sol route, the family the default comes from."""
    best = [(float(m.group(1)), r) for r in routes if (m := re.fullmatch(r'(?:codex/)?gpt-(\d+(?:\.\d+)?)(?:-sol)?', r))]
    return max(best)[1] if best else ''


_limits = {}                     # 'codex/' (whole provider) or a model name -> time until which it is not tried


def note_limit(model, status, body):
    """Remember that a route has no quota left, so the next steps do not run into it again. True if it was a limit.

    A used-up allowance concerns the whole provider ('codex/'), a plain "too many requests" only that model for a minute.
    It is tried again after ten minutes at the latest: a quota can be topped up early.
    """
    text = body.lower()
    spent = any(word in text for word in ('usage_limit', 'usage limit', 'insufficient_quota', 'billing', 'credits'))
    if status not in (402, 429) and not spent:
        return False
    wait = re.search(r'"reset_seconds":\s*(\d+)', body)
    seconds = min(int(wait.group(1)) if wait else (600 if spent else 60), 600)
    provider = model.split('/')[0] + '/' if '/' in model else model
    _limits[provider if spent else model] = time.time() + max(seconds, 5)
    return True


def limited(model):
    """True while a route is known to have no quota left."""
    now = time.time()
    return any(until > now and (model == name or (name.endswith('/') and model.startswith(name))) for name, until in _limits.items())


def best_route(routes, like=''):
    """The newest usable route. Routes without quota are left out.

    Order: the newest model of the same family as `like` (claude/claude-sonnet-...), newest codex/gpt-N-sol, newest
    Claude Sonnet, newest Claude Opus, newest OpenAI gpt model, else the first offered.
    """
    routes = [r for r in routes if not limited(r)]

    def newest(pattern):
        found = [(float(m.group(1).replace('-', '.')), r) for r in routes if (m := re.fullmatch(pattern, r))]
        return max(found)[1] if found else ''
    family = re.fullmatch(r'(.*?claude-[a-z]+-)\d.*', like)
    same = newest(re.escape(family.group(1)) + r'(\d+(?:-\d)?)') if family else ''
    return (same or _newest_codex(routes) or newest(r'claude/claude-sonnet-(\d+(?:-\d)?)') or newest(r'claude/claude-opus-(\d+(?:-\d)?)')
            or newest(r'(?:openai/)?gpt-(\d+(?:\.\d+)?)(?:-[a-z]+)?') or (routes[0] if routes else ''))


def resolve_model(cfg, agent_id, max_age=60):
    """Chosen model if the agent still offers it and it has quota; otherwise a current replacement.

    Returns (model, note). note is '' or a sentence saying what was replaced and why. On the direct route an empty
    choice means "always the newest". An unreachable catalogue never overrides the user's choice, and a used-up quota
    only does when switching automatically is allowed.
    """
    chosen = model_for(cfg, agent_id)
    if not chosen and agent_id != 'direct':
        return '', ''
    offered = model_choices(agent_id, max_age)
    if not chosen:
        return best_route(offered), ''
    if not offered:
        return chosen, ''
    if chosen in offered:
        if agent_id == 'direct' and limited(chosen) and cfg.get('auto_fallback', True):
            other = best_route(offered)
            if other:
                return other, f'Kontingent für {chosen} ist aufgebraucht, nehme {other}'
        return chosen, ''
    replacement = (best_route(offered, like=chosen) if agent_id == 'direct' else _newest_codex(offered) if agent_id == 'codex'
                   else (offered[0] if agent_id == 'ollama' else ''))
    return replacement, f'Modell {chosen} gibt es nicht mehr, nehme {replacement or "das Standardmodell"}'


def available(cfg=None):
    return [a for a in detect(cfg=cfg) if a['logged_in']]


def _custom_argv(cmd, image, prompt_file):
    parts = list(cmd) if isinstance(cmd, (list, tuple)) else [p.strip('"') for p in shlex.split(cmd, posix=False)]
    return [p.replace('{image}', str(image or '')).replace('{prompt_file}', str(prompt_file)) for p in parts]


def build(agent_id, prompt, model=None, image=None, workdir=None, cfg=None):
    """Return (argv, stdin_text) for one non-interactive turn. Writes prompt.md into workdir."""
    cfg = cfg or {}
    workdir = pathlib.Path(workdir or HOME)
    prompt_file = workdir / 'prompt.md'
    prompt_file.write_text(prompt, encoding='utf-8')
    if agent_id == 'custom':
        if not cfg.get('custom_cmd'):
            raise FileNotFoundError('Kein eigener Befehl hinterlegt')
        return _custom_argv(cfg['custom_cmd'], image, prompt_file), prompt
    exe = {a['id']: a['exe'] for a in detect(cfg=cfg)}.get(agent_id)
    if not exe:
        raise FileNotFoundError(f'{agent_id} ist nicht installiert')
    m = ['--model', model] if model else []
    if agent_id == 'codex':
        argv = [exe, 'exec', '--skip-git-repo-check', '--sandbox', 'read-only', '--color', 'never',
                '-C', str(workdir)] + (['-m', model] if model else [])
        if image:
            argv += ['-i', str(image)]
        return argv + ['--', '-'], prompt
    if agent_id == 'claude':
        return [exe, '-p', '--output-format', 'text'] + m, prompt
    if agent_id == 'agy':
        return [exe, '--print', READ_PROMPT, '--output-format', 'text'] + m, None
    if agent_id == 'kimi':
        return [exe, '-p', READ_PROMPT] + (['-m', model] if model else []), None
    if agent_id == 'gemini':
        return [exe, '-p', READ_PROMPT, '--skip-trust'] + (['-m', model] if model else []), None
    raise KeyError(agent_id)


_conn = {'key': None, 'conn': None}


def _drop_connection():
    if _conn['conn'] is not None:
        try:
            _conn['conn'].close()
        except OSError:
            pass
    _conn.update(key=None, conn=None)


def _open_stream(base, key, payload, timeout, fresh=False):
    """POST a chat request on a connection that stays open between turns (saves the TLS handshake every step)."""
    url = urllib.parse.urlsplit(base)
    ident = (url.scheme, url.netloc)
    if fresh or _conn['key'] != ident:
        _drop_connection()
        maker = http.client.HTTPSConnection if url.scheme == 'https' else http.client.HTTPConnection
        _conn.update(key=ident, conn=maker(url.netloc, timeout=timeout))
    conn = _conn['conn']
    conn.request('POST', url.path.rstrip('/') + '/chat/completions', body=payload,
                 headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    return conn.getresponse()


class AgentRun:
    """One cancellable agent turn. run() blocks and returns (returncode, reply text)."""

    def __init__(self, agent_id, prompt, model=None, image=None, workdir=None, cfg=None, on_line=None):
        self.agent_id, self.prompt, self.model, self.image = agent_id, prompt, model, image
        self.workdir, self.cfg, self.on_line = workdir, cfg or {}, on_line
        self.proc = self._resp = None
        self.cancelled = self.limit = False
        self.stderr = ''

    def cancel(self):
        self.cancelled = True
        if self.proc and self.proc.poll() is None:
            subprocess.run(['taskkill', '/PID', str(self.proc.pid), '/T', '/F'],
                           capture_output=True, creationflags=_NO_WINDOW)
        if self._resp:
            try:
                self._resp.close()
            except OSError:
                pass
            if self.agent_id in HTTP:
                _drop_connection()                     # cut the stream in flight

    def run(self, timeout=300):
        if self.agent_id == 'ollama':
            return self._run_ollama(timeout)
        if self.agent_id in HTTP:
            return self._run_direct(timeout)
        argv, stdin_text = build(self.agent_id, self.prompt, self.model, self.image, self.workdir, self.cfg)
        env = dict(os.environ, IRIS_IMAGE=str(self.image or ''), PYTHONIOENCODING='utf-8')
        self.proc = subprocess.Popen(argv, cwd=str(self.workdir) if self.workdir else None, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, encoding='utf-8', errors='replace', creationflags=_NO_WINDOW)
        err, lines = [], []

        def feed():
            try:
                if stdin_text:
                    self.proc.stdin.write(stdin_text)
                self.proc.stdin.close()
            except OSError:
                pass

        threading.Thread(target=feed, daemon=True).start()
        def give_up():
            """The provider keeps reconnecting and nothing has come back: fail now, not at the time limit."""
            if self.proc.poll() is None and not lines:
                was_cancelled = self.cancelled
                self.cancel()
                self.cancelled = was_cancelled

        def watch_errors():
            armed = False
            for line in self.proc.stderr:
                err.append(line)
                if not armed and 'Reconnecting...' in line:
                    armed = True
                    grace = threading.Timer(25, give_up)
                    grace.daemon = True
                    grace.start()

        threading.Thread(target=watch_errors, daemon=True).start()
        timer = threading.Timer(timeout, self.cancel)
        timer.start()
        try:
            for line in self.proc.stdout:
                lines.append(line.rstrip('\r\n'))
                if self.on_line:
                    self.on_line(lines[-1])
            rc = self.proc.wait()
        finally:
            timer.cancel()
        self.stderr = ''.join(err)
        return rc, '\n'.join(lines).strip()

    def _emit_stream(self, pieces):
        """Collect streamed text and hand over every finished line at once, so commands run while the reply arrives."""
        text, pending = [], ''
        for piece in pieces:
            text.append(piece)
            pending += piece
            while '\n' in pending:
                line, pending = pending.split('\n', 1)
                if self.on_line:
                    self.on_line(line)
        if pending and self.on_line:
            self.on_line(pending)
        return ''.join(text).strip()

    def _run_direct(self, timeout):
        """One streamed chat completion against the OpenAI-compatible API: no CLI start-up, about two seconds per turn."""
        proxy = endpoint(self.agent_id)
        if not proxy and self.agent_id == 'nvidia':
            raise FileNotFoundError('Für NVIDIA fehlt der Schlüssel (NVIDIA_API_KEY oder ~/.config/nvidia/api.key)')
        if not proxy:
            raise FileNotFoundError('Kein API-Schlüssel gesetzt (OPENAI_API_KEY oder IRIS_API_KEY)')
        base, key = proxy
        content = [{'type': 'text', 'text': self.prompt}]
        if self.image:
            data = base64.b64encode(pathlib.Path(self.image).read_bytes()).decode()
            content.append({'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + data}})
        model = self.model or (nvidia_pick() if self.agent_id == 'nvidia' else best_route(proxy_routes(max_age=600)))
        if not model:
            raise FileNotFoundError('Bei NVIDIA antwortet im Moment kein Modell')
        body = {'model': model, 'stream': True,
                'messages': [{'role': 'user', 'content': content}]}
        effort = self.cfg.get('direct_effort', 'low')
        if effort and 'gpt' in body['model']:
            body['reasoning_effort'] = effort         # measured: low answers in 1.5 s instead of 3 s, same accuracy

        def pieces():
            for raw in self._resp:
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:') or line == 'data: [DONE]':
                    continue
                try:
                    piece = json.loads(line[5:])['choices'][0].get('delta', {}).get('content')
                except (ValueError, KeyError, IndexError):
                    piece = None
                if piece:
                    yield piece

        payload = None
        for attempt in (1, 2, 3):
            payload = json.dumps(body).encode()
            try:
                self._resp = _open_stream(base, key, payload, min(timeout, 90), fresh=attempt > 1)
                if self._resp.status == 400 and body.pop('reasoning_effort', None):
                    self._resp.read()
                    continue                           # this route does not take the setting: ask again without it
                if self._resp.status >= 400:
                    answer = self._resp.read()[:4000].decode('utf-8', 'replace')
                    self.stderr = f'HTTP {self._resp.status}: {answer[:300]}'
                    self.limit = note_limit(body['model'], self._resp.status, answer)
                    break
                return 0, self._emit_stream(pieces())
            except (OSError, ValueError, AttributeError, http.client.HTTPException) as e:
                # AttributeError: cancel() closes the reply from another thread while this one is reading it
                if isinstance(e, AttributeError) and not self.cancelled:
                    raise
                self.stderr = str(e)
                _drop_connection()
                if self.cancelled or attempt == 3:
                    break                              # a kept connection can have gone stale: try once more, fresh
        return 1, ''

    def _run_ollama(self, timeout):
        model = self.model or next(iter(ollama_models()), None)
        if not model:
            raise FileNotFoundError('Kein lokales Modell gefunden (läuft Ollama?)')
        msg = {'role': 'user', 'content': self.prompt}
        if self.image:
            msg['images'] = [base64.b64encode(pathlib.Path(self.image).read_bytes()).decode()]
        body = json.dumps({'model': model, 'messages': [msg], 'stream': True}).encode()
        req = urllib.request.Request(OLLAMA_URL + '/api/chat', data=body,
                                     headers={'Content-Type': 'application/json'})
        text, pending = [], ''
        try:
            self._resp = urllib.request.urlopen(req, timeout=timeout)
            for raw in self._resp:
                piece = json.loads(raw).get('message', {}).get('content', '')
                text.append(piece)
                pending += piece
                while '\n' in pending and self.on_line:
                    line, pending = pending.split('\n', 1)
                    self.on_line(line)
            if pending and self.on_line:
                self.on_line(pending)
        except (OSError, ValueError) as e:
            if self.cancelled:
                return 1, ''.join(text).strip()
            self.stderr = str(e)
            return 1, ''.join(text).strip()
        return 0, ''.join(text).strip()


def run(agent_id, prompt, model=None, image=None, workdir=None, cfg=None, timeout=300):
    """Blocking helper: (returncode, stdout, stderr)."""
    r = AgentRun(agent_id, prompt, model, image, workdir, cfg)
    rc, out = r.run(timeout)
    return rc, out, r.stderr
