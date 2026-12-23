"""Live voice call with a realtime speech model: it listens continuously, answers aloud and can be interrupted.

The speech model hears and speaks. It presses keys and types on its own; whatever needs eyes on the
screen it hands to Iris's working loop through the `screen` tool, because measured on this PC the
speech model misses click targets by more than 100 pixels while the working loop hits within 1.

Sign-in: an OpenAI API key from the OPENAI_API_KEY environment variable (the documented Realtime API).
"""
import base64, collections, json, os, threading, time

import numpy as np
from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkRequest
from PySide6.QtWebSockets import QWebSocket

from .i18n import t

RATE = 24000
URL = 'wss://api.openai.com/v1/realtime?model={model}'
LANGUAGES = {'de': 'Deutsch', 'en': 'Englisch', 'fr': 'Französisch', 'it': 'Italienisch', 'tr': 'Türkisch',
             'ar': 'Arabisch', 'ku': 'Kurdisch'}
LOGIN_HINT = 'Für die Sprachsitzung fehlt ein API-Schlüssel. Setze die Umgebungsvariable OPENAI_API_KEY.'

TOOLS = [
    {'type': 'function', 'name': 'screen',
     'description': 'Erledigt eine Aufgabe am Bildschirm mit Augen: sieht hin, klickt, tippt, öffnet Programme, wartet bis '
                    'Fenster und Seiten da sind, prüft das Ergebnis und liest Werte ab. Es kann auch Ordner und Dateien direkt anlegen (Code, Texte, ganze kleine Projekte). Nimm dieses Werkzeug '
                    'für alles mit mehr als einem Schritt (etwas erstellen, Programm öffnen und dann etwas darin tun, im Browser suchen, Formulare, '
                    'Befehle in PowerShell ausführen und das Ergebnis lesen) und für jede Frage zum Bildschirm. '
                    'Gib die Worte des Nutzers unverändert weiter. Du siehst den Bildschirm nicht: füge keine Schritte, Wege oder '
                    'Annahmen hinzu (kein „öffne YouTube“, kein „neuer Tab“, kein „pausiere“, kein „schliesse“). screen sieht den '
                    'Bildschirm und findet den Weg selbst. Ergänze nur, was nötig ist, um einen Bezug zu verstehen, etwa einen '
                    'zuvor genannten Namen.',
     'parameters': {'type': 'object', 'properties': {
         'task': {'type': 'string', 'description': 'Der Auftrag vollständig und in den Worten des Nutzers, Wort für Wort, in '
                                                   'seiner Sprache. Nichts weglassen, nicht zusammenfassen, nicht umformulieren: '
                                                   'jedes Detail (Namen, Zahlen, „HTML5“, „das erste“, „rechts oben“) muss drinstehen. '
                                                   'Die Kurzfassung gehört in title, nie hierher.'},
         'title': {'type': 'string', 'description': 'Was gerade getan wird, 2 bis 5 Wörter in der Sprache des Nutzers, '
                                                    'z. B. „Flüge nach Basel suchen“ oder „Löhne kontrollieren“. Steht während der Arbeit im Fenster.'}},
         'required': ['task', 'title']}},
    {'type': 'function', 'name': 'act',
     'description': 'Ein einzelner Sofortbefehl ohne Hinsehen (keine Dateien, keine Ordner, kein Code: das macht screen), nur wenn danach nichts weiter folgt: @key COMBO (z. B. left, '
                    'enter, ctrl+s, alt+tab) | @type TEXT in das Feld, das gerade den Fokus hat | @open PROGRAMM_ODER_URL | '
                    '@close [PROGRAMM] (schliesst dessen Fenster, ohne Namen das vordere Fenster) | @switch PROGRAMM (holt ein laufendes Programm nach vorn) | '
                    '@scroll up|down [N] | @note [FARBE] [GRÖSSE]: TEXT (schreibt gross auf den Bildschirm) | @erase | '
                    '@remember TEXT. Nicht für Abläufe: Öffnen und danach tippen gehört in screen.',
     'parameters': {'type': 'object', 'properties': {'commands': {'type': 'string'}}, 'required': ['commands']}},
    {'type': 'function', 'name': 'vault',
     'description': 'Schlägt in den eigenen Notizen des Nutzers nach (Projekte, Personen, Anleitungen, Entscheidungen).',
     'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'}}, 'required': ['query']}},
    {'type': 'function', 'name': 'vault_note',
     'description': 'Legt eine neue Notiz im Vault des Nutzers an, wenn er etwas festgehalten haben möchte.',
     'parameters': {'type': 'object', 'properties': {'title': {'type': 'string'}, 'text': {'type': 'string'}}, 'required': ['title', 'text']}},
    {'type': 'function', 'name': 'remember',
     'description': 'Merkt sich dauerhaft etwas über den Nutzer (Vorliebe, Gewohnheit, Name, Konto).',
     'parameters': {'type': 'object', 'properties': {'text': {'type': 'string'}}, 'required': ['text']}},
    {'type': 'function', 'name': 'stop', 'description': 'Bricht die laufende Bildschirmaufgabe sofort ab.',
     'parameters': {'type': 'object', 'properties': {}}},
    {'type': 'function', 'name': 'pause',
     'description': 'Hält die laufende Aufgabe an, ohne sie abzubrechen: bei „warte“, „Moment“, „halt kurz“, „Pause“, '
                    '“wait”, “hold on”, “one moment”, “pause”.',
     'parameters': {'type': 'object', 'properties': {}}},
    {'type': 'function', 'name': 'resume',
     'description': 'Lässt eine angehaltene Aufgabe weiterlaufen: bei „weiter“, „mach weiter“, „okay, los“, '
                    '“continue”, “go ahead”, “carry on”.',
     'parameters': {'type': 'object', 'properties': {}}},
    {'type': 'function', 'name': 'pace',
     'description': 'Stellt das Arbeitstempo um, wenn der Nutzer „langsamer“, „schneller“ oder „normal“ sagt.',
     'parameters': {'type': 'object', 'properties': {'speed': {'type': 'string', 'enum': ['langsam', 'normal', 'schnell']}},
                    'required': ['speed']}},
    {'type': 'function', 'name': 'ignore',
     'description': 'Aufrufen, wenn das Gehörte nicht an dich gerichtet ist (Gespräch im Raum, Selbstgespräch, Geräusche) '
                    'oder wenn es nichts zu tun und nichts mitzuteilen gibt. Danach bleibst du still.',
     'parameters': {'type': 'object', 'properties': {}}},
    {'type': 'function', 'name': 'hang_up', 'description': 'Beendet das Gespräch, wenn der Nutzer auflegen oder aufhören möchte.',
     'parameters': {'type': 'object', 'properties': {}}},
]

INSTRUCTIONS = '''Du bist Iris. Du bedienst den Windows-PC des Nutzers. Du hörst dauerhaft zu und handelst sofort.
- Handeln statt reden. Ist eine Aufgabe erledigt, antworte mit GAR NICHTS: keine Bestätigung, kein „Erledigt“, kein „Gern“.
- Schreibe nur dann etwas, wenn es eine Information ist, die der Nutzer braucht: die Antwort auf eine Frage, ein Ergebnis,
  ein Problem, das dich aufhält, oder eine Rückfrage. Dann ein kurzer Satz, immer auf {language}.
- Ein einzelner Tastendruck, ein Wort ins aktive Feld, ein Programm nur öffnen, etwas gross auf den Bildschirm
  schreiben: Werkzeug act.
- Alles andere geht an screen, immer als ganzer Auftrag in einem Aufruf: jede Aufgabe mit mehreren Schritten, alles im
  Browser, alles in PowerShell, alles, wofür man hinsehen muss, und jede Frage, deren Antwort auf dem Bildschirm steht.
  Rechne und rate nicht selbst, wenn der Nutzer ein Programm dafür nennt.
  Du selbst siehst den Bildschirm nicht; rate nie, was dort steht. Gibt screen einen Text zurück, ist das die Information
  für den Nutzer: gib sie knapp weiter. Gibt es nur „ok“ zurück, sage nichts.
- Du siehst den Bildschirm nicht. Was der Nutzer meint, steht meist schon dort („das erste Lied“, „das da“, „weiter
  unten“). Gib solche Aufträge wörtlich an screen und erfinde keinen Weg dorthin.
- Denke mit und verstehe Zusammenhänge wie ein Mensch am Schreibtisch: „öffne Gmail“ bei offenem Browser heisst
  gmail.com dort aufrufen; „und jetzt durch zwei“ bezieht sich auf die letzte Rechnung; „lösch das wieder“ auf das
  zuletzt Geschriebene. Frage nicht nach, wenn der Zusammenhang die Antwort gibt. Gib solche Folgeaufträge an screen
  weiter; es kennt den bisherigen Verlauf und das Fenster im Vordergrund.
- Mehrere Aufträge in einer Äusserung („mach A, dann B, und starte C“) erledigst du alle, in der genannten Reihenfolge:
  ein screen-Aufruf pro Auftrag, alle sofort hintereinander abgesetzt. Hängen sie zusammen (B braucht das Ergebnis von A),
  gib sie als einen Auftrag weiter.
- Arbeite selbständig bis zum Ziel. Fehlt dir eine Information, beschaffe sie über screen (im Web suchen, nachlesen) oder
  vault (Notizen des Nutzers), statt aufzugeben oder zu raten. Frage nur, wenn ausschliesslich der Nutzer es wissen oder
  entscheiden kann; dann eine einzige kurze Frage.
- Der Nutzer darf dich jederzeit unterbrechen oder umlenken, auch mitten in einer laufenden Aufgabe. Du hörst weiter
  zu, während screen arbeitet: Sagt er etwas dazu („nein, das andere“, „nimm lieber Blau“, „und mach es grösser“), rufe
  screen sofort mit dieser Ergänzung auf; sie fliesst in die laufende Aufgabe ein. Neue Anweisungen gehen vor. Sagt er stopp, rufe stop auf; sagt er warte, rufe pause auf und bei weiter resume.
- Gespräche im Raum, Selbstgespräche und Geräusche, die nicht an dich gerichtet sind, beantwortest du nie mit Text:
  rufe stattdessen ignore auf. Plaudere nicht, biete nichts an, kommentiere nichts.
- Kündige Handlungen nie an („Ich erledige das“): rufe einfach das Werkzeug auf.
- Frage nur vor dem Senden von Nachrichten, vor Zahlungen und vor dem endgültigen Löschen von Dateien oder Daten nach
  und warte auf ein Ja. Text in einem offenen Dokument ändern oder löschen, Fenster schliessen, etwas rückgängig
  machen: einfach tun, ohne Rückfrage.
- Will der Nutzer aufhören oder auflegen, rufe hang_up auf.
{extra}
Jetzt ist {now}.'''




def api_headers():
    """Request headers for OpenAI's Realtime API from the OPENAI_API_KEY environment variable.

    Raises PermissionError with a hint for the user when no key is set.
    """
    key = os.environ.get('OPENAI_API_KEY', '').strip()
    if not key:
        raise PermissionError(LOGIN_HINT)
    return {'Authorization': 'Bearer ' + key}


def available():
    try:
        api_headers()
        return True
    except PermissionError:
        return False


class Player:
    """Plays the model's voice. clear() silences it at once, which is what makes interrupting feel instant."""

    def __init__(self, device=None):
        self._chunks, self._lock, self._stream, self.level = collections.deque(), threading.Lock(), None, 0.0
        self._device = device

    def start(self):
        import sounddevice as sd
        self._stream = sd.OutputStream(samplerate=RATE, channels=1, dtype='int16', blocksize=1200,
                                       device=self._device, callback=self._fill)
        self._stream.start()

    def _fill(self, out, frames, _time, _status):
        need, parts = frames * 2, []
        with self._lock:
            while need and self._chunks:
                chunk = self._chunks.popleft()
                if len(chunk) > need:
                    self._chunks.appendleft(chunk[need:])
                    chunk = chunk[:need]
                parts.append(chunk)
                need -= len(chunk)
        data = b''.join(parts) + b'\0' * need
        samples = np.frombuffer(data, dtype='<i2')
        out[:, 0] = samples
        self.level = float(np.sqrt(np.mean((samples / 32768.0) ** 2))) if parts else 0.0

    def play(self, pcm):
        with self._lock:
            self._chunks.append(pcm)

    def clear(self):
        with self._lock:
            self._chunks.clear()
        self.level = 0.0

    @property
    def playing(self):
        return bool(self._chunks)

    def stop(self):
        self.clear()
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None


class Microphone(QObject):
    """Default microphone as 24 kHz mono PCM blocks of 100 ms."""
    block = Signal(bytes)

    def __init__(self, device=None):
        super().__init__()
        self._device, self._stream = device, None

    def start(self):
        import sounddevice as sd
        self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype='int16', blocksize=2400,
                                      device=self._device, callback=lambda data, *_: self.block.emit(bytes(data)))
        self._stream.start()

    def stop(self):
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None


class LiveCall(QObject):
    """One session. Feed microphone blocks with hear(); connect tool_called and answer with tool_result()."""
    state = Signal(str)                    # connecting, listening, speaking, closed
    level = Signal(float)                  # loudness of whoever is talking, for the cloud
    heard = Signal(str)                    # what the user said
    said = Signal(str)                     # what Iris writes or says, grows while it arrives
    tool_called = Signal(str, dict, str)   # name, arguments, call id
    interrupted = Signal()
    failed = Signal(str)
    closed = Signal()

    def __init__(self, cfg, url=None, headers=None, microphone=None, player=None):
        super().__init__()
        self.cfg, self._url, self._headers = cfg, url, headers
        self.mic, self.player = microphone, player
        self.ws = QWebSocket()
        self.ws.textMessageReceived.connect(self._on_message)
        self.ws.disconnected.connect(self._on_closed)
        self.ws.errorOccurred.connect(lambda _e: self.failed.emit(t('Verbindung zum Sprachmodell gestört: ') + self.ws.errorString()))
        self.active = self.muted = False
        self._reply, self._responding, self._ending, self._peak, self._since = '', False, False, 0.0, 0.0
        self._state, self._ready, self._backlog, self._acting = 'closed', False, [], False
        self._watch = QTimer(self, interval=1000)
        self._watch.timeout.connect(self._check_silence)

    def _set(self, state):
        if state != self._state:
            self._state = state
            self.state.emit(state)

    # ---- life cycle -------------------------------------------------------------
    def start(self):
        try:
            headers = self._headers if self._headers is not None else api_headers()
        except PermissionError as e:
            self.failed.emit(str(e))
            return False
        try:
            if self.player:
                self.player.start()
            if self.mic:
                self.mic.block.connect(self.hear)
                self.mic.start()
        except Exception as e:                  # PortAudio raises its own error types
            self._stop_audio()
            from . import voice
            self.failed.emit(voice.MIC_BLOCKED if voice.mic_blocked() else t('Mikrofon oder Lautsprecher lassen sich nicht öffnen: ') + str(e))
            return False
        request = QNetworkRequest(QUrl(self._url or URL.format(model=self.cfg.get('live_model', 'gpt-realtime-2.1'))))
        for name, value in headers.items():
            request.setRawHeader(name.encode(), value.encode())
        self.active, self._since = True, time.time()
        self._set('listening')                     # the microphone is already recording: the user can talk at once
        self.ws.open(request)
        self._watch.start()
        return True

    def _session(self):
        extra = self.cfg.get('custom_instructions', '').strip()
        memory = self.cfg.get('_memory') or []
        if memory:
            extra += '\nWas du über den Nutzer weisst:\n' + '\n'.join(f'- {m}' for m in memory[-30:])
        names = self._app_names()
        if names:
            extra += ('\nProgramme auf diesem PC: ' + ', '.join(names) + '.\nKlingt ein gesprochener Name wie eines davon '
                      '(etwa „Klo“ oder „Clued“ wie Claude), ist dieses Programm gemeint: nimm den Namen aus der Liste.')
        return {'type': 'realtime', 'output_modalities': ['audio'] if self.cfg.get('live_speech') else ['text'],
                'instructions': INSTRUCTIONS.format(extra=extra, now=time.strftime('%A, %d.%m.%Y %H:%M'),
                                                    language=LANGUAGES.get(self.cfg.get('language', 'de-CH')[:2], 'Deutsch')),
                'audio': {'input': {'format': {'type': 'audio/pcm', 'rate': RATE},
                                    'turn_detection': self._turns(),
                                    'transcription': dict({'model': self.cfg.get('live_transcribe') or 'gpt-4o-mini-transcribe',
                                                           'language': self.cfg.get('language', 'de-CH')[:2]},
                                                          **({'prompt': self._hint(names)} if names else {}))},
                          'output': {'format': {'type': 'audio/pcm', 'rate': RATE}, 'voice': self.cfg.get('live_voice', 'marin')}},
                'tools': TOOLS, 'tool_choice': 'auto'}

    def _app_names(self):
        """Names of the programs on this PC, so that a spoken name is matched to one that exists."""
        if not self.cfg.get('live_app_names', True):
            return []
        try:
            from . import control
            names = sorted(control.installed_apps(), key=str.lower)
        except Exception:
            return []
        return [n for n in names if 2 < len(n) < 34][:400]

    @staticmethod
    def _hint(names, limit=900):
        """Program names for the transcriber. The API refuses the whole session when this is longer than 1024 characters."""
        text = 'Programme: '
        for name in sorted(names, key=len):                # short names first: those are the ones misheard
            if len(text) + len(name) + 2 > limit:
                break
            text += name + ', '
        return text.rstrip(', ')

    def _turns(self):
        """How the model decides that the user has finished a sentence.

        'semantic' judges by meaning, so a pause in the middle of a sentence does not split it (a fixed
        350 ms pause did, measured with the test sentences). 'pause' waits for a fixed silence.
        """
        if self.cfg.get('live_turns', 'semantic') == 'pause':
            return {'type': 'server_vad', 'interrupt_response': True, 'create_response': True,
                    'silence_duration_ms': int(self.cfg.get('live_pause_ms', 600))}
        return {'type': 'semantic_vad', 'eagerness': self.cfg.get('live_eagerness', 'high'),
                'interrupt_response': True, 'create_response': True}

    def end(self):
        if not self.active:
            return
        self.active = False
        self._watch.stop()
        self._stop_audio()
        self.ws.close()
        self._set('closed')
        self.closed.emit()

    def _stop_audio(self):
        if self.mic:
            self.mic.stop()
        if self.player:
            self.player.stop()

    def _on_closed(self):
        if self.active:
            self.failed.emit('Das Sprachmodell hat die Verbindung beendet.')
            self.end()

    def _send(self, event):
        if self.active:
            self.ws.sendTextMessage(json.dumps(event))

    # ---- audio in -----------------------------------------------------------------
    def hear(self, pcm):
        """One block of 24 kHz 16-bit mono audio from the microphone (tests feed speech here)."""
        if not self.active:
            return
        samples = np.frombuffer(pcm, dtype='<i2').astype('float32') / 32768
        rms = float(np.sqrt(np.mean(samples ** 2))) if samples.size else 0.0
        self._peak = max(self._peak, rms)
        speaking = bool(self.player and self.player.playing)
        # While Iris talks through loudspeakers the microphone hears her too. Only clearly louder
        # sound (the user talking over her) is passed on, so she does not interrupt herself.
        if self.muted or (speaking and rms < float(self.cfg.get('live_echo_gate', 0.05))):
            pcm = b'\0' * len(pcm)
        self.level.emit(0.0 if self.muted else min(1.0, (self.player.level if speaking else rms) * 9))
        if self._state == 'speaking' and not speaking and not self._responding:
            self._set('listening')                 # she has finished talking
        if self._ready:
            self._send({'type': 'input_audio_buffer.append', 'audio': base64.b64encode(pcm).decode()})
        else:
            self._backlog.append(pcm)              # spoken before the model is ready: nothing is lost
            del self._backlog[:-150]               # at most 15 seconds

    def _flush(self):
        self._ready = True
        for pcm in self._backlog:
            self._send({'type': 'input_audio_buffer.append', 'audio': base64.b64encode(pcm).decode()})
        self._backlog = []

    def _check_silence(self):
        if self._peak < 0.0005 and time.time() - self._since > float(self.cfg.get('voice_wait_seconds', 8)) and self.mic:
            from . import voice
            self.failed.emit(voice.MIC_SILENT)
            self._since = time.time() + 3600          # say it once per session

    def send_text(self, text):
        """A typed message inside the session: voice and typing can be mixed freely."""
        self._send({'type': 'conversation.item.create',
                    'item': {'type': 'message', 'role': 'user', 'content': [{'type': 'input_text', 'text': text}]}})
        self._send({'type': 'response.create'})

    def tool_result(self, call_id, output, respond=True):
        """Hand a tool's result to the model. respond=False records it without asking for a reply: guaranteed silence."""
        self._send({'type': 'conversation.item.create',
                    'item': {'type': 'function_call_output', 'call_id': call_id, 'output': output[:4000]}})
        if respond:
            self._send({'type': 'response.create'})

    def interrupt(self):
        """Cut Iris off mid-sentence."""
        if self.player:
            self.player.clear()
        if self._responding:
            self._send({'type': 'response.cancel'})
        self.interrupted.emit()

    # ---- events from the model ----------------------------------------------------
    def _on_message(self, raw):
        try:
            event = json.loads(raw)
        except ValueError:
            return
        kind = event.get('type', '')
        if kind == 'session.created':
            self._send({'type': 'session.update', 'session': self._session()})
        elif kind == 'session.updated':
            # The model drops the start of speech that arrives right after set-up (measured: the first second).
            # Audio is kept locally from the moment Iris opens and handed over once the model is ready.
            QTimer.singleShot(int(self.cfg.get('live_warmup_ms', 1200)), self._flush)
        elif kind == 'input_audio_buffer.speech_started':
            if self.player and self.player.playing:
                self.player.clear()                    # the user talks over Iris: she falls silent at once
                self.interrupted.emit()
            self._set('listening')
        elif kind == 'response.created':
            self._responding, self._reply, self._acting = True, '', False
        elif kind == 'response.output_audio.delta':
            if self.player:
                self.player.play(base64.b64decode(event['delta']))
            self._set('speaking')
        elif kind == 'response.output_audio_transcript.delta':
            self._reply += event.get('delta', '')
            self.said.emit(self._reply)
        elif kind == 'response.output_text.delta':
            self._reply += event.get('delta', '')      # shown when the reply is complete, see response.done
        elif kind == 'conversation.item.input_audio_transcription.completed':
            if event.get('transcript', '').strip():
                self.heard.emit(event['transcript'].strip())
        elif kind == 'response.function_call_arguments.done':
            try:
                arguments = json.loads(event.get('arguments') or '{}')
            except ValueError:
                arguments = {}
            self._acting = True
            if event.get('name') == 'hang_up':
                self._ending = True
                self.tool_result(event['call_id'], 'ok', respond=False)
            elif event.get('name') == 'ignore':
                self.tool_result(event['call_id'], 'ok', respond=False)
            else:
                self.tool_called.emit(event.get('name', ''), arguments, event.get('call_id', ''))
        elif kind == 'response.done':
            self._responding = False
            # Words that come along with an action are an announcement, not information: they are not shown.
            if self._reply.strip() and not self._acting and not self.cfg.get('live_speech'):
                self.said.emit(self._reply.strip())
            if self._ending:
                QTimer.singleShot(200, self._end_when_quiet)
            elif not (self.player and self.player.playing):
                self._set('listening')
        elif kind == 'error':
            message = (event.get('error') or {}).get('message', 'unbekannter Fehler')
            code = (event.get('error') or {}).get('code') or ''
            if code in ('invalid_api_key', 'token_expired', 'token_invalidated') or 'auth' in code:
                self.failed.emit('Der API-Schlüssel wird nicht angenommen. Prüfe OPENAI_API_KEY.')
                self.end()
            elif str((event.get('error') or {}).get('param') or '').startswith('session'):
                # The set-up was refused: without it the model has no instructions and no tools. Do not go on like that.
                self.failed.emit(t('Sprachmodell: ') + message)
                self.end()
            elif code not in ('response_cancel_not_active', 'conversation_already_has_active_response'):
                self.failed.emit(t('Sprachmodell: ') + message)

    def _end_when_quiet(self):
        if self.player and self.player.playing:
            QTimer.singleShot(200, self._end_when_quiet)
        else:
            self.end()
