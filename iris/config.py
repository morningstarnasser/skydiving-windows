"""Settings and data locations. IRIS_HOME overrides the folder (used by the tests)."""
import json, os, pathlib, sys

DEFAULTS = {
    # Agent
    'agent': 'direct', 'model': '', 'models': {}, 'custom_cmd': '', 'max_steps': 30, 'agent_timeout': 180,
    'auto_fallback': True, 'direct_effort': 'low',
    'custom_instructions': '',
    # Shortcuts and window
    'ui_language': 'en', 'theme': 'blue', 'hotkey': 'ctrl+alt+i', 'stop_hotkey': 'ctrl+shift+.', 'keep_focus': True,
    'show_cloud': True, 'autostart': False, 'panel_pos': None, 'check_updates': True, 'update_seen': '',
    # Voice
    'voice_mode': 'live', 'live_model': 'gpt-realtime-2.1', 'live_voice': 'marin', 'live_pause_ms': 600, 'live_turns': 'semantic', 'live_eagerness': 'high',
    'live_echo_gate': 0.05, 'live_speech': False, 'listen_on_open': True,
    'language': 'en-US', 'speak': False, 'cues': True, 'mic_device': '',
    'voice_max_seconds': 30, 'voice_silence_ms': 900, 'voice_wait_seconds': 8, 'mic_seconds': 5,
    # Control
    'do_actions': True, 'cursor_style': 'iris', 'pointer_size': 22, 'cursor_speed': 9000,
    'pointer_quiet_ms': 700, 'takeover_wait_ms': 1500, 'review_ms': 4000, 'click_settle_ms': 150, 'text_event_delay_ms': 12, 'live_app_names': True, 'see_iris': False,
    'display': 'all', 'capture_max_px': 1600,
    # Recordings and memory
    'save_recordings': False, 'recordings_dir': '', 'use_memory': True, 'memory_engine': 'mem0', 'vault_dir': '',
    # State
    'onboarded': False, 'cwd': str(pathlib.Path.home()),
}


def home():
    """Where settings and data live: IRIS_HOME if set, the user's app data folder for the installed app,
    else the folder of the source tree."""
    env = os.environ.get('IRIS_HOME')
    if env:
        return pathlib.Path(env)
    if getattr(sys, 'frozen', False):                    # installed app: the program folder is not for data
        from . import APP_ID
        folder = pathlib.Path(os.environ.get('LOCALAPPDATA', pathlib.Path.home())) / APP_ID
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    return pathlib.Path(__file__).resolve().parent.parent


def data_dir():
    d = home() / 'data'
    d.mkdir(parents=True, exist_ok=True)
    return d


def session_dir():
    d = data_dir() / 'session'
    d.mkdir(parents=True, exist_ok=True)
    return d


def recordings_dir(cfg):
    d = pathlib.Path(cfg.get('recordings_dir') or data_dir() / 'recordings')
    d.mkdir(parents=True, exist_ok=True)
    return d


def path():
    return home() / 'config.json'


def load():
    cfg = dict(DEFAULTS)
    cfg['models'] = dict(DEFAULTS['models'])
    try:
        stored = json.loads(path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        stored = {}
    cfg.update(stored)
    if int(cfg.get('text_event_delay_ms') or 0) < 8:
        cfg['text_event_delay_ms'] = 12      # measured: below 8 ms the Windows 11 editor loses characters
    cfg['models'] = dict(DEFAULTS['models'], **(stored.get('models') or {}))
    if stored.get('model') and stored.get('agent', 'codex') not in (stored.get('models') or {}):
        cfg['models'][stored.get('agent', 'codex')] = stored['model']      # setting from the first PC version
    return cfg


def save(cfg):
    path().parent.mkdir(parents=True, exist_ok=True)
    stored = {k: v for k, v in cfg.items() if not k.startswith('_')}       # keys with _ are run-time only
    path().write_text(json.dumps(stored, indent=2, ensure_ascii=False), encoding='utf-8')
