"""Shared fixtures. Every test gets its own IRIS_HOME, so the real settings and data stay untouched."""
import json, pathlib, sys, time

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

OPEN_KEY, STOP_KEY = 'ctrl+alt+shift+f9', 'ctrl+alt+shift+f10'      # not used by other programs
FAKE = [sys.executable, str(ROOT / 'tests' / 'fake_agent.py')]


def pump(ms=20):
    """Run the Qt event loop for a moment.

    Sleeps with time.sleep, which lets Iris's worker threads run. QTest.qWait keeps the
    interpreter lock while it waits and slowed a worker from 0.1 s to 27 s.
    """
    deadline = time.time() + ms / 1000
    while True:
        QApplication.processEvents()
        if time.time() >= deadline:
            return
        time.sleep(0.005)


def wait_until(condition, timeout=10.0, what='condition'):
    """Keep the Qt event loop running until condition() is true; fail the test after timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return
        pump(20)
    raise AssertionError(f'Timed out after {timeout}s waiting for {what}')


@pytest.fixture(autouse=True)
def german_interface():
    """The tests check German texts; the app default is English. A test that wants English sets it itself."""
    from iris import i18n
    i18n.set_language('de')


@pytest.fixture(autouse=True)
def known_programs():
    """A fixed program list instead of asking Windows in every test."""
    import time
    from iris import agents, control
    agents._limits.clear()
    agents._sees.clear()
    agents._lists.pop('nvidia', None)
    agents._nvidia = lambda: None               # no test talks to NVIDIA unless it says so
    control._apps.update(at=time.time() + 3600, found={'Claude': 'shell:AppsFolder\\Claude!App', 'Orca': 'C:\\x\\Orca.lnk',
                                                       'Visual Studio Code': 'shell:AppsFolder\\VSCode', 'Brave': 'C:\\x\\Brave.lnk'})


@pytest.fixture(autouse=True)
def no_update_check(monkeypatch):
    """No test asks GitHub for releases unless it switches the feature on itself."""
    from iris import updates
    monkeypatch.setattr(updates, 'REPO', '')


@pytest.fixture(scope='session')
def qt():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


class Harness:
    """One running Iris with a scripted agent and recorded (not real) pointer and keyboard."""

    def __init__(self, qt, home, monkeypatch):
        self.qt, self.home, self.monkeypatch, self.app = qt, home, monkeypatch, None
        self.box = home / 'agent'
        self.box.mkdir()
        self.settings = {'agent': 'custom', 'custom_cmd': FAKE, 'auto_fallback': False, 'max_steps': 4,
                         'agent_timeout': 30, 'hotkey': OPEN_KEY, 'stop_hotkey': STOP_KEY, 'speak': False,
                         'cues': False, 'onboarded': True, 'voice_mode': 'dictation', 'memory_engine': 'notes', 'display': 0, 'ui_language': 'de', 'language': 'de-CH'}
        monkeypatch.setenv('IRIS_HOME', str(home))
        monkeypatch.setenv('IRIS_FAKE_PLAN', str(self.box / 'plan.json'))
        self.plan('@done')

    def plan(self, *replies, exit_code=0):
        for old in list(self.box.glob('prompt_*.md')) + list(self.box.glob('meta_*.json')):
            old.unlink()
        (self.box / 'plan.json').write_text(json.dumps({'replies': list(replies), 'exit': exit_code}), encoding='utf-8')

    def start(self, input_backend=None, transcriber=None, onboarding=False, call_factory=None, taskbar=False, **overrides):
        from iris import control
        from iris.app import IrisApp
        (self.home / 'config.json').write_text(json.dumps(dict(self.settings, **overrides)), encoding='utf-8')
        self.input = input_backend or control.RecordingInput()
        self.app = IrisApp(self.qt, self.input, transcriber, tray=False, onboarding=onboarding, call_factory=call_factory,
                           taskbar=taskbar)
        self.statuses, self.modes = [], []
        self.app.engine.status.connect(self.statuses.append)
        self.app.engine.task_finished.connect(lambda *a: self.modes.append('finished'))
        pump(60)
        return self.app

    def prompts(self):
        return [p.read_text(encoding='utf-8') for p in sorted(self.box.glob('prompt_*.md'))]

    def meta(self, n=1):
        return json.loads((self.box / f'meta_{n}.json').read_text(encoding='utf-8'))

    def run(self, text, timeout=20):
        """Submit a request and wait until Iris is idle again. Returns the stored task row."""
        task_id = self.app.submit(text)
        wait_until(lambda: self.app.store.task(task_id)[3] not in ('wartet', 'läuft') and not self.app.engine.busy,
                   timeout, f'task {text!r} to finish')
        pump(40)
        return self.app.store.task(task_id)

    def saved(self):
        return json.loads((self.home / 'config.json').read_text(encoding='utf-8'))

    def close(self):
        if self.app:
            self.app.shutdown()
            pump(40)


@pytest.fixture
def iris(qt, tmp_path, monkeypatch):
    harness = Harness(qt, tmp_path, monkeypatch)
    yield harness
    harness.close()
