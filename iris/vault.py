"""Access to the user's Obsidian vault: find notes that fit a question, and add new notes.

Reading skips everything that looks like credentials (by folder or file name) and blanks out
secret-looking values in the text it returns, because what Iris reads here is sent to a model.
Writing only ever creates new files in the vault's `iris` folder; existing notes are never changed.
"""
import math, pathlib, re, time

SKIP_PATH = re.compile(r'credential|secret|passw|token|\.env|private[-_ ]?key|apikey|api[-_ ]key|wallet|seed', re.I)
SECRET = re.compile(
    r'(sk-[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{20,}|gh[ousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{12,}|xox[abp]-[A-Za-z0-9\-]{10,}'
    r'|eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}|-----BEGIN [A-Z ]*PRIVATE KEY-----'
    r'|(?i:(?:passwor[dt]|kennwort|secret|token|api[-_ ]?key|bearer)\s*[:=]\s*)\S{6,}|\b[A-Za-z0-9+/]{48,}={0,2})')
WORD = re.compile(r'[\wäöüÄÖÜß]{3,}')
STOP = set('der die das den dem des und oder ein eine einen einer mit von für auf aus bei über unter nach vor ist sind war '
           'wie was wer wo wann welche welcher welchen welches ich du mein dein meine meinen nicht auch noch schon mal '
           'schau nach bitte the and for with from that this what which how who where when are was'.split())


class Vault:
    def __init__(self, folder):
        self.folder = pathlib.Path(folder) if folder else None
        self._cache = {}                              # path -> (mtime, text)

    @property
    def ready(self):
        return bool(self.folder and self.folder.is_dir())

    def _notes(self):
        for path in self.folder.rglob('*.md'):
            relative = path.relative_to(self.folder).as_posix()
            if SKIP_PATH.search(relative) or '/.' in '/' + relative:
                continue
            yield path, relative

    def _text(self, path):
        try:
            mtime = path.stat().st_mtime
            cached = self._cache.get(path)
            if cached and cached[0] == mtime:
                return cached[1]
            if path.stat().st_size > 400_000:
                return ''
            text = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            return ''
        self._cache[path] = (mtime, text)
        return text

    def search(self, query, limit=4, snippet=1400):
        """Notes that fit the query best: [(relative path, passages)].

        Words that are rare in the vault weigh more than common ones, and a word in the file name counts extra.
        """
        if not self.ready:
            return []
        words = list(dict.fromkeys(w.lower() for w in WORD.findall(query) if w.lower() not in STOP))
        if not words:
            return []
        notes = []
        for path, relative in self._notes():
            text = self._text(path)
            if text:
                low = text.lower()
                counts = [low.count(w) for w in words]
                if any(counts) or any(w in relative.lower() for w in words):
                    notes.append((relative, text, counts))
        if not notes:
            return []
        total = max(len(self._cache), 1)
        weight = [math.log(1 + total / (1 + sum(1 for _r, _t, counts in notes if counts[i]))) for i in range(len(words))]

        def score(note):
            relative, _text, counts = note
            return sum(weight[i] * (min(counts[i], 9) ** 0.5 + 2 * (words[i] in relative.lower())) for i in range(len(words)))

        best = sorted(notes, key=score, reverse=True)[:limit]
        return [(relative, self._passages(text, words, weight, snippet)) for relative, text, _counts in best]

    @staticmethod
    def _passages(text, words, weight, budget):
        """The paragraphs of a note that answer the query, in their original order, secrets blanked.

        One excerpt from the top of the note was not enough: the fact asked for often sits further down,
        and the agent then went looking for the file by other means.
        """
        blocks = [b.strip() for b in re.split(r'\n\s*\n|\n(?=[-*#] )', text) if b.strip()]
        value = [sum(weight[i] for i, w in enumerate(words) if w in block.lower()) for block in blocks]
        chosen, used = [], 0
        for i in sorted(range(len(blocks)), key=lambda i: -value[i]):
            if not value[i] or used >= budget:
                break
            chosen.append(i)
            used += min(len(blocks[i]), 500)
        return SECRET.sub('[entfernt]', '\n…\n'.join(blocks[i][:500] for i in sorted(chosen)))

    def answer(self, query):
        """Search result as text for the model."""
        if not self.ready:
            return 'Kein Vault-Ordner eingestellt (Einstellungen → Gedächtnis).'
        found = self.search(query)
        if not found:
            return f'Im Vault steht nichts zu „{query}“.'
        return '\n\n'.join(f'[{relative}]\n{excerpt}' for relative, excerpt in found)

    def add_note(self, title, text):
        """Create a new note in <vault>/iris/. Never overwrites: a second note with the same title gets a number."""
        if not self.ready:
            raise OSError('Kein Vault-Ordner eingestellt')
        folder = self.folder / 'iris'
        folder.mkdir(exist_ok=True)
        slug = re.sub(r'[^\w\-äöüÄÖÜß]+', '-', title.strip())[:60].strip('-') or 'notiz'
        base = f"{time.strftime('%Y-%m-%d')}-{slug}"
        path, n = folder / f'{base}.md', 1
        while path.exists():
            n += 1
            path = folder / f'{base}-{n}.md'
        path.write_text(f"---\ntype: note\nsource: iris\ndate: {time.strftime('%Y-%m-%d')}\n---\n\n# {title.strip()}\n\n{text.strip()}\n",
                        encoding='utf-8')
        return path
