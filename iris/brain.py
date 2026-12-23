"""Iris's long-term memory, built on mem0.

After every request mem0 distils what is worth keeping (facts about the user, preferences, how a task
was solved) and merges it with what it already knows. Before a request the memories that fit it are
looked up and handed to the model.

Everything stays on this PC except the distilling step: the vector index is a local Qdrant folder,
the embeddings come from the local Ollama model, and the distilling runs through the direct API
that Iris uses anyway. mem0's own usage telemetry is switched off.

If mem0, Ollama or the API key is missing, Iris falls back to the plain note list in its database.
"""
import os, pathlib, threading

os.environ.setdefault('MEM0_TELEMETRY', 'False')           # no usage data to mem0's servers

from .i18n import t  # noqa: E402

USER = 'iris-user'
EMBED_MODEL, EMBED_DIMS = 'bge-m3', 1024
RULES = ('Halte nur fest, was auch in späteren Sitzungen nützt: Vorlieben und Gewohnheiten des Nutzers, Namen, Konten und '
         'Programme, die er verwendet, wiederkehrende Abläufe und wie eine Aufgabe erfolgreich gelöst wurde. '
         'Keine Passwörter, Schlüssel oder Einmalcodes. Keine einzelnen Klick-Koordinaten. In der Sprache des Nutzers, je ein kurzer Satz.')


class Brain:
    """mem0 behind a small interface. All calls are safe when mem0 is not available."""

    def __init__(self, store, data_dir, agents_module=None, enabled=True, mode='mem0'):
        self.store, self.dir, self._agents = store, pathlib.Path(data_dir) / 'mem0', agents_module
        self.enabled, self._mem, self._lock, self.problem = enabled, None, threading.Lock(), ''
        self.mode, self._pending, self._known = mode, [], None
        self.pick_model = None                 # set by the app: the model chosen in the settings

    def warm(self):
        """Load mem0 in the background so the first request does not wait for it."""
        if self.enabled and self.mode == 'mem0':
            threading.Thread(target=self.known, kwargs={'refresh': True}, daemon=True).start()

    # ---- set-up ---------------------------------------------------------------
    def _load(self):
        """Create the mem0 instance on first use. Returns it, or None with self.problem set."""
        if self._mem is not None or self.problem or not self.enabled or self.mode != 'mem0':
            return self._mem
        with self._lock:
            if self._mem is not None or self.problem:
                return self._mem
            try:
                from . import agents
                agents = self._agents or agents
                proxy = agents._proxy()
                if not proxy:
                    raise RuntimeError('kein API-Schlüssel gesetzt')
                if EMBED_MODEL not in ' '.join(agents.ollama_models()):
                    raise RuntimeError(f'das lokale Einbettungsmodell {EMBED_MODEL} fehlt (ollama pull {EMBED_MODEL})')
                from mem0 import Memory
                self.dir.mkdir(parents=True, exist_ok=True)
                base, key = proxy
                self._mem = Memory.from_config({
                    'llm': {'provider': 'openai', 'config': {'model': agents.best_route(agents.proxy_routes(max_age=600)) or 'gpt-4o-mini', 'api_key': key,
                                                             'openai_base_url': base, 'temperature': 0}},
                    'embedder': {'provider': 'openai', 'config': {'model': EMBED_MODEL, 'api_key': 'ollama',
                                                                  'openai_base_url': agents.OLLAMA_URL + '/v1',
                                                                  'embedding_dims': EMBED_DIMS}},
                    'vector_store': {'provider': 'qdrant', 'config': {'path': str(self.dir / 'qdrant'), 'on_disk': True,
                                                                      'collection_name': 'iris',
                                                                      'embedding_model_dims': EMBED_DIMS}},
                    'history_db_path': str(self.dir / 'history.db'),
                    'custom_instructions': RULES,
                })
            except Exception as e:                  # mem0 and its back ends raise many different types
                self.problem = f'{type(e).__name__}: {e}'[:300]
        return self._mem

    @property
    def active(self):
        return self._load() is not None

    def status(self):
        if not self.enabled:
            return t('Gedächtnis ist ausgeschaltet.')
        if self.mode != 'mem0':
            return f"{t('Einfache Notizliste, ')}{len(self.store.memory())}{t(' Notizen.')}"
        if self.active:
            return f"{t('mem0 ist aktiv, ')}{len(self.all())}{t(' Erinnerungen.')}"
        return t('mem0 ist nicht verfügbar (') + self.problem + t('). Iris nutzt die einfache Notizliste.')

    # ---- use --------------------------------------------------------------------
    @staticmethod
    def _texts(result):
        rows = result.get('results', result) if isinstance(result, dict) else result
        return [r.get('memory', '') for r in rows or [] if r.get('memory')]

    def known(self, refresh=False):
        """Everything remembered, from a cache that learning keeps current."""
        if self._known is None or refresh:
            self._known = self.all()
        return list(self._known)

    def recall(self, query, limit=8):
        """Memories for a request. Never blocks a request for long.

        Up to 30 memories are simply all handed over (no look-up, no delay). Beyond that the ones that
        fit the request are searched by meaning, with 1.5 seconds at most; measured, a search takes about one.
        """
        if not self.enabled:
            return []
        if self.mode != 'mem0' or self._mem is None:
            return self.store.memory()[-30:]              # mem0 off or still loading
        known = self.known()
        if len(known) <= 30 or not query.strip():
            return known[-30:]
        found = []

        def search():
            try:
                with self._lock:
                    found.extend(self._texts(self._mem.search(query, top_k=limit, filters={'user_id': USER}, threshold=0.3)))
            except Exception as e:
                self.problem_last = str(e)

        worker = threading.Thread(target=search, daemon=True)
        worker.start()
        worker.join(1.5)
        return found or known[-limit:]

    def learn(self, request, outcome, wait=False):
        """Distil a finished request in the background and merge it into what is known."""
        if not self.enabled or not request.strip():
            return None
        worker = threading.Thread(target=self._learn, args=(request, outcome), daemon=True)
        self._pending.append(worker)
        worker.start()
        if wait:
            worker.join()
        return worker

    def _learn(self, request, outcome):
        mem = self._load()
        if mem is None:
            return
        try:
            model = self.pick_model() if self.pick_model else ''
            config = getattr(getattr(mem, 'llm', None), 'config', None)
            if model and config is not None:
                config.model = model                   # follow the settings and leave out a route without quota
            with self._lock:
                mem.add([{'role': 'user', 'content': request},
                         {'role': 'assistant', 'content': outcome or 'erledigt'}], user_id=USER)
        except Exception as e:
            self.problem_last = str(e)
        self.known(refresh=True)

    def remember(self, text):
        """Store a note exactly as given (the user asked for it, or the agent used @remember)."""
        self.store.remember(text)
        mem = self._load()
        if mem is not None:
            try:
                with self._lock:
                    mem.add(text, user_id=USER, infer=False)
            except Exception as e:
                self.problem_last = str(e)
        self._known = None

    def all(self):
        mem = self._load()
        if mem is None:
            return self.store.memory()
        try:
            with self._lock:
                return self._texts(mem.get_all(filters={'user_id': USER}, top_k=500))
        except Exception:
            return self.store.memory()

    def clear(self):
        self.store.clear_memory()
        mem = self._load()
        if mem is not None:
            try:
                with self._lock:
                    mem.delete_all(user_id=USER)
            except Exception as e:
                self.problem_last = str(e)
        self._known = None

    def settle(self, timeout=30):
        """Wait for background learning to finish (used on shutdown and in tests)."""
        for worker in self._pending:
            worker.join(timeout)
        self._pending = []

    def close(self):
        self.settle(10)
        if self._mem is not None:
            try:
                self._mem.close()
            except Exception:
                pass
            self._mem = None
