"""Microphone recording with live level, speech-to-text, cue tones and spoken replies."""
import threading, wave, winreg
import numpy as np
from PySide6.QtCore import QObject, Signal

RATE = 16000


MIC_BLOCKED = ('Der Mikrofonzugriff ist in Windows ausgeschaltet. Schalte ihn ein unter '
               'Einstellungen → Datenschutz und Sicherheit → Mikrofon.')
MIC_SETTINGS = 'ms-settings:privacy-microphone'
MIC_SILENT = 'Das Mikrofon liefert keinen Ton. Ist es stummgeschaltet oder in Windows deaktiviert?'
_CONSENT = r'Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone'


def mic_blocked():
    """True when Windows denies microphone access for this PC, this user or desktop apps."""
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, _CONSENT), (winreg.HKEY_CURRENT_USER, _CONSENT),
                      (winreg.HKEY_CURRENT_USER, _CONSENT + r'\NonPackaged')):
        try:
            with winreg.OpenKey(root, key) as handle:
                if winreg.QueryValueEx(handle, 'Value')[0] == 'Deny':
                    return True
        except OSError:
            pass
    return False


def mic_devices():
    import sounddevice as sd
    seen, out = set(), []
    for d in sd.query_devices():
        if d.get('max_input_channels', 0) > 0 and d['name'] not in seen:
            seen.add(d['name'])
            out.append(d['name'])
    return out


def _device_index(name):
    if not name:
        return None
    import sounddevice as sd
    for i, d in enumerate(sd.query_devices()):
        if d['name'] == name and d.get('max_input_channels', 0) > 0:
            return i
    return None


class Recorder(QObject):
    """Records until the speaker pauses, stop() is called or max_seconds pass."""
    level = Signal(float)        # 0..1, for the cloud
    finished = Signal(str)       # WAV path, or '' when nothing was captured
    failed = Signal(str)
    _wrap_up = Signal()

    def __init__(self, out_path):
        super().__init__()
        self.out_path, self.stream, self.active = out_path, None, False
        self._wrap_up.connect(self._finish)

    def reset(self, max_seconds=30, silence_ms=1400, wait_seconds=8):
        self._blocks, self._heard, self._quiet, self._total = [], False, 0.0, 0.0
        self._wait, self._peak = wait_seconds, 0.0
        self._noise, self._max, self._silence = 0.004, max_seconds, silence_ms / 1000
        self._cancelled = False

    def start(self, max_seconds=30, silence_ms=1400, device='', wait_seconds=8):
        import sounddevice as sd
        self.reset(max_seconds, silence_ms, wait_seconds)
        try:
            self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype='float32', blocksize=800,
                                         device=_device_index(device), callback=self._on_audio)
            self.stream.start()
        except Exception as e:  # PortAudio raises its own error types
            self.stream = None
            from .i18n import t
            self.failed.emit(MIC_BLOCKED if mic_blocked() else t('Das Mikrofon lässt sich nicht öffnen: ') + str(e))
            return False
        self.active = True
        return True

    def feed(self, block):
        """Process one float32 block. The audio callback uses it; tests call it directly."""
        if not self.active:
            return
        rms = float(np.sqrt(np.mean(np.square(block)))) if len(block) else 0.0
        dur = len(block) / RATE
        self._blocks.append(np.asarray(block, dtype='float32').reshape(-1).copy())
        self._total += dur
        loud = rms > max(0.012, self._noise * 3.5)
        if loud:
            self._heard, self._quiet = True, 0.0
        else:
            self._noise = 0.95 * self._noise + 0.05 * rms
            self._quiet += dur
        self.level.emit(min(1.0, rms * 9))
        self._peak = max(self._peak, rms)
        nothing_yet = not self._heard and self._total >= self._wait
        if (self._heard and self._quiet >= self._silence) or self._total >= self._max or nothing_yet:
            self.active = False
            self._wrap_up.emit()

    def _on_audio(self, indata, _frames, _time, _status):
        self.feed(indata[:, 0])

    def stop(self, cancel=False):
        if self.stream is None and not self.active:
            return
        self._cancelled = cancel
        self.active = False
        self._finish()

    def _finish(self):
        stream, self.stream = self.stream, None
        if stream is not None:
            stream.stop()
            stream.close()
        blocks, self._blocks = getattr(self, '_blocks', None), None
        if blocks is None:
            return
        self.level.emit(0.0)
        if self._cancelled or not self._heard:
            if not self._cancelled and self._peak < 0.0005 and self._total >= 1:
                self.failed.emit(MIC_SILENT)       # digital silence: muted, not merely a quiet room
            self.finished.emit('')
            return
        pcm = (np.clip(np.concatenate(blocks), -1, 1) * 32767).astype('<i2')
        with wave.open(str(self.out_path), 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())
        self.finished.emit(str(self.out_path))


def transcribe(wav_path, language='de-CH'):
    """Speech to text with Google's web recogniser (needs internet). '' if nothing was understood."""
    import speech_recognition as sr
    rec = sr.Recognizer()
    with sr.AudioFile(str(wav_path)) as src:
        audio = rec.record(src)
    try:
        return rec.recognize_google(audio, language=language)
    except (sr.UnknownValueError, sr.RequestError):
        return ''


def _tone(f0, f1, ms):
    t = np.linspace(0, ms / 1000, int(48000 * ms / 1000), endpoint=False)
    freq = np.linspace(f0, f1, t.size)
    env = np.minimum(1, np.minimum(t / 0.012, (t[-1] - t) / 0.06))
    wave_ = np.sin(2 * np.pi * np.cumsum(freq) / 48000) + 0.3 * np.sin(4 * np.pi * np.cumsum(freq) / 48000)
    return (0.16 * env * wave_).astype('float32')


CUES = {'start': _tone(587, 880, 150), 'end': _tone(880, 523, 170)}


def play_cue(name):
    try:
        import sounddevice as sd
        sd.play(CUES[name], 48000)
    except Exception:  # no output device: the cue is optional
        pass


class Speaker:
    """Reads replies aloud through the Windows speech engine, without blocking the UI."""

    def __init__(self):
        self._voice, self._lock = None, threading.Lock()

    def say(self, text):
        threading.Thread(target=self._say, args=(text[:600],), daemon=True).start()

    def _say(self, text):
        try:
            import pythoncom, win32com.client
            pythoncom.CoInitialize()
            with self._lock:
                self._voice = win32com.client.Dispatch('SAPI.SpVoice')
                self._voice.Speak(text, 1 | 2)          # async, cut off what was being said
                self._voice.WaitUntilDone(60000)
        except Exception:  # no speech engine installed: stay silent
            pass

    def hush(self):
        try:
            if self._voice is not None:
                self._voice.Speak('', 1 | 2)
        except Exception:
            pass
