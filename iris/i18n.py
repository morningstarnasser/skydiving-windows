"""Interface language. The source texts are German; English is the default and is looked up here.

t('Speichern') returns 'Save' while the language is English and the German text itself otherwise.
Texts without an entry (for example what an agent wrote) pass through unchanged.
"""
LANGUAGES = [('en', 'English'), ('de', 'Deutsch')]
_lang = 'en'


def set_language(code):
    global _lang
    _lang = 'de' if str(code).lower().startswith('de') else 'en'


def language():
    return _lang


def t(text):
    return EN.get(text, text) if _lang == 'en' else text


EN = {
    # ---- panel and tray
    'Ich höre zu': 'Listening', 'Verstehe …': 'Understanding …', 'Arbeite …': 'Working …',
    'Anfrage an Iris': 'Request to Iris', 'Antwort schließen': 'Dismiss reply',
    'Stopp (Strg+Umschalt+.)': 'Stop (Ctrl+Shift+.)', 'Sprechen (Strg+D)': 'Talk (Ctrl+D)', 'Iris öffnen': 'Open Iris',
    'Sprechen': 'Talk', 'Stopp': 'Stop', 'Zeichnungen entfernen': 'Clear drawings', 'Einstellungen …': 'Settings …',
    'Sitzungsprotokoll …': 'Session log …', 'Einführung …': 'Introduction …', 'Beenden': 'Quit',
    'Update installieren': 'Install update', 'Nach Updates suchen': 'Check for updates', 'Update auf ': 'Update to ',
    ' installieren': '', 'Version ': 'Version ', 'Lade Version ': 'Downloading version ',
    ' ist da. Rechtsklick auf das Symbol im Infobereich, dann „Update installieren“.':
        ' is available. Right-click the icon in the notification area, then “Install update”.',
    'Du hast die neueste Version (': 'You have the latest version (',
    'Die Suche nach Updates ist fehlgeschlagen. Prüfe die Internetverbindung.': 'Checking for updates failed. Check the internet connection.',
    'Erst wenn die laufende Aufgabe fertig ist.': 'Only once the running task has finished.',
    'Update nicht installiert: ': 'Update not installed: ',
    'Das Release nennt keine Prüfsumme.': 'The release states no checksum.',
    'Die Prüfsumme der heruntergeladenen Datei stimmt nicht.': 'The checksum of the downloaded file does not match.',
    'Einmal am Tag nach einer neuen Version suchen': 'Look for a new version once a day',
    'Fragt GitHub nach dem neuesten Release und sendet nichts über diesen PC. Installiert wird erst auf deinen Klick.':
        'Asks GitHub for the latest release and sends nothing about this PC. Nothing is installed until you click.',
    'Gestoppt': 'Stopped', 'Stumm': 'Muted', 'Verbinde …': 'Connecting …', 'Iris spricht': 'Iris is speaking',
    'Ich habe dich nicht verstanden.': 'I did not catch that.', 'Ich habe nichts gehört.': 'I did not hear anything.',
    'Pausiert, du bist dran': 'Paused, over to you', 'Angehalten, sag „weiter“': 'On hold, say “continue”',
    '? Maus bewegen bricht ab': '? Move the mouse to cancel',
    'Kontingent aufgebraucht, nehme ': 'Quota used up, switching to ', 'Das Kontingent ist aufgebraucht: ': 'The quota is used up: ',
    '. Wähle in den Einstellungen ein anderes Modell.': '. Choose another model in the settings.', 'Übernommen: ': 'Applied: ',
    'Automatisch (bestes, das gerade antwortet)': 'Automatic (best one answering right now)',
    '   ·   ohne Bild, liest den Bildschirm als Text': '   ·   no picture, reads the screen as text',
    '   ·   antwortet gerade nicht': '   ·   not answering right now', '   ·   wird geprüft': '   ·   being checked',
    'Schlüssel aus NVIDIA_API_KEY oder der Datei .config/nvidia/api.key im Benutzerordner': 'Key from NVIDIA_API_KEY or the file .config/nvidia/api.key in your user folder',
    'Automatisch (immer das neueste)': 'Automatic (always the newest)', 'Standardmodell des Agenten': "The agent's default model",
    '   ·   Kontingent aufgebraucht': '   ·   quota used up',
    ' antwortet nicht, versuche ': ' is not answering, trying ',
    'Kein Agent ist erreichbar. Prüfe die Agenten in den Einstellungen.': 'No agent can be reached. Check the agents in the settings.',
    'Ich habe die maximale Schrittzahl erreicht und höre hier auf.': 'I have reached the step limit and stop here.',
    'Das hat nicht geklappt: ': 'That did not work: ',
    'Der Mikrofonzugriff ist in Windows ausgeschaltet. Schalte ihn ein unter Einstellungen → Datenschutz und Sicherheit → Mikrofon.':
        'Microphone access is switched off in Windows. Turn it on under Settings → Privacy & security → Microphone.',
    'Das Mikrofon liefert keinen Ton. Ist es stummgeschaltet oder in Windows deaktiviert?':
        'The microphone delivers no sound. Is it muted or disabled in Windows?',
    'Das Mikrofon lässt sich nicht öffnen: ': 'The microphone cannot be opened: ',
    'Mikrofon oder Lautsprecher lassen sich nicht öffnen: ': 'Microphone or loudspeaker cannot be opened: ',
    'Für die Sprachsitzung fehlt ein API-Schlüssel. Setze die Umgebungsvariable OPENAI_API_KEY.':
        'The voice session needs an API key. Set the OPENAI_API_KEY environment variable.',
    'Der API-Schlüssel wird nicht angenommen. Prüfe OPENAI_API_KEY.': 'The API key was not accepted. Check OPENAI_API_KEY.',
    'Das Sprachmodell hat die Verbindung beendet.': 'The speech model closed the connection.',
    'Verbindung zum Sprachmodell gestört: ': 'Connection to the speech model failed: ',
    'Sprachmodell: ': 'Speech model: ',
    'Kurzbefehl „': 'Shortcut “', '“ ist schon von einem anderen Programm belegt': '” is already taken by another program',
    '“ ist ungültig: ': '” is not valid: ',
    # ---- settings: frame
    'Iris – Einstellungen': 'Iris – Settings', 'Bereiche': 'Sections', 'Speichern': 'Save', 'Schließen': 'Close',
    'Gespeichert': 'Saved', 'Allgemein': 'General', 'Agenten': 'Agents', 'Stimme': 'Voice', 'Steuerung': 'Control',
    'Aufzeichnungen': 'Recordings', 'Gedächtnis': 'Memory', 'Entwickler': 'Developer',
    'Tastenkombination drücken': 'Press a key combination', 'Kurzbefehl aufnehmen': 'Record shortcut',
    'Öffnen und Stoppen brauchen verschiedene Kurzbefehle.': 'Open and stop need different shortcuts.',
    'Der Kurzbefehl „': 'The shortcut “', '“ lässt sich nicht verwenden.': '” cannot be used.',
    # ---- settings: general
    'Kurzbefehle': 'Shortcuts', 'Fenster': 'Window', 'Eigene Anweisungen': 'Custom instructions',
    'Stoppen': 'Stop', 'Öffnet und schließt die Eingabe von überall.': 'Opens and closes Iris from anywhere.',
    'Bricht die laufende Aufgabe ab. Zweimal Esc stoppt ebenfalls.': 'Cancels the running task. Pressing Esc twice stops as well.',
    'Wolke immer anzeigen': 'Always show the cloud', 'Eingabe offen lassen, bis ich sie schließe': 'Keep the composer open until I close it',
    'Ausgeschaltet schließt sich die Eingabe, sobald du in ein anderes Fenster klickst.':
        'When off, the composer closes as soon as you click into another window.',
    'Iris beim Anmelden starten': 'Start Iris when I sign in', 'Wird jeder Anfrage mitgegeben.': 'Sent along with every request.',
    'z. B. Antworte immer auf Schweizer Hochdeutsch und fasse dich kurz.': 'e.g. Always answer briefly and in British English.',
    'Sprache der Oberfläche': 'Interface language', 'Farbschema': 'Colour scheme', 'Blau': 'Blue', 'Pink': 'Pink',
    'Gilt für neu geöffnete Fenster.': 'Applies to windows opened from now on.',
    # ---- settings: agents
    'Agent': 'Agent', 'Modell': 'Model', 'Ablauf': 'Run', 'Neu erkennen': 'Detect again',
    'Iris findet alle Agenten, die auf diesem PC installiert und angemeldet sind.': 'Iris finds every agent that is installed and signed in on this PC.',
    'Modelle werden abgerufen …': 'Fetching models …', 'Modell für den gewählten Agenten': 'Model for the selected agent',
    'Leer lassen für das Standardmodell des Agenten. Für die direkte API stehen hier deren Modelle, bei agy die Gemini-Modelle deines Google-Kontos, bei lokalen Modellen alle Ollama-Modelle. Die Liste wird bei jedem Öffnen und laufend neu abgerufen.':
        "Leave empty for the agent's default model. For the direct API this lists its models, for agy the Gemini models of your Google account, for local models all Ollama models. The list is fetched anew every time and kept current.",
    'Denkaufwand auf der direkten Route': 'Reasoning effort on the direct route',
    'Gilt für GPT-Modelle über die direkte API. Niedrig antwortet am schnellsten.':
        'Applies to GPT models over the direct API. Low answers fastest.',
    'Eigener Befehl': 'Custom command',
    'Die Anfrage kommt über die Standardeingabe; {image} wird durch den Screenshot-Pfad ersetzt.':
        'The request arrives on standard input; {image} is replaced by the screenshot path.',
    'Bei Ausfall automatisch den nächsten angemeldeten Agenten nehmen': 'If an agent fails, switch to the next signed-in one',
    'Höchstzahl Schritte pro Aufgabe': 'Maximum steps per task', 'Zeitlimit pro Schritt': 'Time limit per step',
    'angemeldet': 'signed in', 'nicht eingerichtet': 'not set up', 'nicht gefunden': 'not found', '  (Standard)': '  (default)',
    '“ gibt es nicht mehr und wurde entfernt.': '” no longer exists and was removed.', ' Modelle, gerade abgerufen.': ' models, fetched just now.',
    'Dieser Agent meldet keine Modellliste; ein Name lässt sich frei eintragen.': 'This agent offers no model list; you can type a name.',
    'Niedrig (am schnellsten)': 'Low (fastest)', 'Mittel': 'Medium', 'Hoch': 'High', 'Vorgabe des Modells': "Model's default",
    'OpenAI-kompatible API direkt (am schnellsten)': 'OpenAI-compatible API, direct (fastest)',
    'Codex (Kommandozeile)': 'Codex (command line)', 'Gemini über Antigravity (agy)': 'Gemini via Antigravity (agy)',
    'Lokale Modelle (Ollama)': 'Local models (Ollama)',
    # ---- settings: voice
    'Gespräch': 'Session', 'Spracheingabe': 'Speech input', 'Sprachausgabe': 'Speech output', 'Sprechen startet': 'Talking starts',
    'Beim Öffnen sofort zuhören': 'Listen as soon as Iris opens', 'Iris antwortet zusätzlich gesprochen': 'Iris also answers aloud',
    'Ohne Sprachausgabe handelt Iris still und schreibt nur Wichtiges auf den Bildschirm, wie das Vorbild.':
        'Without speech output Iris acts silently and only writes what matters onto the screen.',
    'Stimme von Iris': "Iris's voice", 'Satzende erkennen': 'Detect end of sentence', 'Reaktionsfreude': 'Eagerness',
    'Feste Pause': 'Fixed pause',
    'Die Sprachsitzung nutzt das Echtzeit-Sprachmodell über deinen OpenAI-API-Schlüssel (OPENAI_API_KEY). Fehlt er, nimmt Iris einzelne Anfragen auf. Mit Lautsprechern statt Kopfhörern musst du etwas lauter sprechen, um Iris zu unterbrechen.':
        'The voice session uses the realtime speech model through your OpenAI API key (OPENAI_API_KEY). Without it Iris records single requests. With loudspeakers instead of headphones, speak a little louder to interrupt Iris.',
    'Sprache': 'Language', 'Mikrofon': 'Microphone', 'Pause, nach der Iris abschickt': 'Pause after which Iris sends',
    'Warten auf den ersten Ton': 'Wait for the first sound', 'Längste Aufnahme': 'Longest recording',
    'Antworten vorlesen': 'Read replies aloud', 'Signaltöne beim Starten und Beenden der Aufnahme': 'Cue tones when listening starts and ends',
    'Standardmikrofon': 'Default microphone',
    'eine Sitzung (Iris hört dauernd zu und lässt sich jederzeit unterbrechen)': 'a session (Iris keeps listening and can be interrupted any time)',
    'eine einzelne Anfrage (aufnehmen, abschicken)': 'a single request (record, send)',
    'am Sinn (Pausen mitten im Satz stören nicht)': 'by meaning (pauses inside a sentence do not matter)',
    'an einer festen Pause': 'by a fixed pause', 'Geduldig': 'Patient', 'Ausgewogen': 'Balanced', 'Sofort': 'Immediate',
    # ---- settings: control
    'Zeiger und Tastatur': 'Pointer and keyboard', 'Bildschirm': 'Screen', 'Iris darf klicken und tippen': 'Iris may click and type',
    'Zeigerstil': 'Pointer style', 'Zeigergrösse': 'Pointer size', 'Systemzeiger': 'System pointer', 'Iris-Zeiger': 'Iris pointer',
    'Systemzeiger: Iris übernimmt deinen Mauszeiger. Iris-Zeiger: dein Zeiger bleibt, wo er ist, und springt nur für den Klick kurz hin.':
        'Iris pointer: Iris has her own pointer; yours stays where it is and only jumps over for the instant of a click. System pointer: Iris takes over your mouse pointer.',
    'Aktionstempo': 'Action speed', 'Bedächtig': 'Deliberate', 'Schnell': 'Fast', 'Eigene Werte': 'Custom values',
    'Bedächtig lässt dich jeden Schritt mitverfolgen, Schnell arbeitet so zügig wie möglich.':
        'Deliberate lets you follow every step, Fast works as quickly as possible.',
    'Zeigertempo': 'Pointer speed', 'Wartezeit, wenn du übernimmst': 'Wait when you take over',
    'Fasst du Maus oder Tastatur an, pausiert Iris sofort und macht erst weiter, wenn du so lange nichts mehr getan hast.':
        'When you touch mouse or keyboard, Iris pauses at once and only goes on after you have been idle this long.',
    'Verzögerung pro Tastendruck': 'Delay per key press', 'Prüfpause vor Senden, Zahlen, Löschen': 'Review pause before sending, paying, deleting',
    'Iris markiert den Klick und wartet so lange. Bewegst du in der Zeit die Maus, klickt sie nicht.':
        'Iris marks the click and waits this long. If you move the mouse meanwhile, she does not click.',
    'Bildschirm, den Iris sieht': 'Screen that Iris sees', 'Alle Bildschirme': 'All screens', 'Größte Bildkante': 'Longest picture edge',
    'Kleinere Bilder sind schneller, größere zeigen mehr Details.': 'Smaller pictures are faster, larger ones show more detail.',
    'Der Agent sieht auch Iris selbst': 'The agent also sees Iris itself', ' (Hauptbildschirm)': ' (main screen)',
    # ---- settings: recordings, memory, developer
    'Aufgaben aufzeichnen': 'Record tasks',
    'Speichert pro Aufgabe die Screenshots jedes Schritts und ein Protokoll mit Anfragen und Befehlen.':
        'Saves the screenshots of every step and a log of requests and commands for each task.',
    'Ordner wählen': 'Choose folder', 'Ordner öffnen': 'Open folder', 'Ordner für Aufzeichnungen': 'Folder for recordings',
    'Iris merkt sich Dinge über Sitzungen hinweg': 'Iris remembers things across sessions', 'Gedächtnis-Technik': 'Memory engine',
    'mem0 (lernt selbst aus jeder Aufgabe, findet nach Bedeutung)': 'mem0 (learns from every task, finds by meaning)',
    'einfache Notizliste': 'plain note list',
    'mem0 hält nach jeder Aufgabe fest, was später nützt: Vorlieben, Konten, Abläufe. Der Index liegt auf diesem PC, die Einbettungen rechnet das lokale Ollama-Modell bge-m3; nur das Zusammenfassen läuft über die direkte API.':
        'After every task mem0 keeps what will be useful later: preferences, accounts, routines. The index stays on this PC and the embeddings come from the local Ollama model bge-m3; only the summarising runs over the direct API.',
    'Noch keine Erinnerungen.': 'No memories yet.', 'Erinnerungen': 'Memories', 'Gedächtnis löschen': 'Clear memory',
    'Vault-Ordner wählen': 'Choose vault folder', 'Vault-Ordner': 'Vault folder',
    'Iris kann in deinen Notizen nachschlagen und neue Notizen im Unterordner „iris“ anlegen; bestehende Notizen ändert sie nie. Ordner und Dateien mit Zugangsdaten werden übersprungen, geheim aussehende Werte geschwärzt.':
        'Iris can look things up in your notes and create new notes in the “iris” subfolder; she never changes existing notes. Folders and files that look like credentials are skipped and secret-looking values are blanked out.',
    'Werkzeuge': 'Tools', 'Einführung erneut zeigen': 'Show the introduction again', 'Sitzungsprotokoll öffnen': 'Open session log',
    'Datenordner öffnen': 'Open data folder',
    'Gedächtnis ist ausgeschaltet.': 'Memory is switched off.', 'mem0 ist aktiv, ': 'mem0 is active, ', ' Erinnerungen.': ' memories.',
    'Einfache Notizliste, ': 'Plain note list, ', ' Notizen.': ' notes.', 'mem0 ist nicht verfügbar (': 'mem0 is not available (',
    '). Iris nutzt die einfache Notizliste.': '). Iris uses the plain note list.',
    # ---- introduction
    'Willkommen bei Iris': 'Welcome to Iris', 'Zurück': 'Back', 'Weiter': 'Next', 'Fertig': 'Done',
    'Bediene deinen PC freihändig – einfach sprechen oder tippen. Iris sieht deinen Bildschirm, klickt und tippt für dich und zeigt dir Dinge direkt auf dem Bildschirm.':
        'Use your PC hands-free: just talk or type. Iris sees your screen, clicks and types for you and shows you things right on the screen.',
    'Wer soll für dich arbeiten?': 'Who should work for you?', 'Iris hat diese Agenten auf deinem PC gefunden.': 'Iris found these agents on your PC.',
    'Die direkte API-Route ist der Standard und am schnellsten. Du kannst den Agenten jederzeit in den Einstellungen wechseln.':
        'The direct API route is the default and the fastest. You can switch agents in the settings at any time.',
    'Kein angemeldeter Agent gefunden. Installiere zum Beispiel Codex oder Claude Code und melde dich dort an.':
        'No signed-in agent found. Install Codex or Claude Code, for example, and sign in there.',
    'Sehen und hören': 'See and hear',
    'Iris braucht dein Mikrofon für die Spracheingabe und einen Blick auf deinen Bildschirm, während sie arbeitet.':
        'Iris needs your microphone for speech and a view of your screen while she works.',
    'Mikrofon prüfen': 'Check microphone', 'Bildschirm prüfen': 'Check screen', 'Windows-Einstellungen öffnen': 'Open Windows settings',
    'Noch nicht geprüft': 'Not checked yet', 'Tippen funktioniert auch ohne Mikrofon.': 'Typing works without a microphone too.',
    'Dein Kurzbefehl': 'Your shortcut',
    'Damit öffnest du Iris von überall. Klick ins Feld und drücke die gewünschte Kombination.':
        'This opens Iris from anywhere. Click into the field and press the combination you want.',
    'Du kannst den Kurzbefehl später in den Einstellungen ändern.': 'You can change the shortcut later in the settings.',
    'Iris ist bereit': 'Iris is ready',
    'Probier eine dieser Anfragen aus oder schließe die Einführung und leg selbst los.': 'Try one of these requests or close the introduction and get started.',
    'Zum Ausprobieren': 'Things to try', 'Gefunden: ': 'Found: ', 'Bildschirm ': 'Screen ', 'Schritt ': 'Step ', ' von ': ' of ', '„': '“', 'Kein Mikrofon gefunden. ': 'No microphone found. ',
    'Aufnahme klappt (': 'Capture works (', 'Aufnahme fehlgeschlagen: ': 'Capture failed: ',
    'Was siehst du gerade auf meinem Bildschirm?': 'What do you see on my screen right now?',
    'Öffne den Rechner und rechne 128 mal 7.': 'Open the calculator and work out 128 times 7.',
    'Kreise ein, wo ich die Lautstärke ändern kann.': 'Circle where I can change the volume.',
    'Merke dir, dass ich Antworten auf Deutsch möchte.': 'Remember that I like short answers.',
    # ---- log window
    'Iris – Sitzungsprotokoll': 'Iris – Session log', 'Sitzungsprotokoll': 'Session log', 'Noch keine Notizen.': 'No notes yet.',
    'Protokoll leeren': 'Clear log', 'Aktualisieren': 'Refresh', 'Zeit': 'Time', 'Anfrage': 'Request', 'Status': 'Status',
    'Antwort': 'Reply', 'Protokoll': 'Log', 'Aufgaben': 'Tasks', 'Notizen': 'Notes',
    'fertig': 'done', 'gestoppt': 'stopped', 'läuft': 'running', 'wartet': 'waiting', 'abgebrochen': 'cut off', 'Fehler': 'failed',
}
