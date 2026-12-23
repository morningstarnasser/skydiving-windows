"""Reply language between agent and Iris.

Plain lines are shown and spoken to the user. Lines starting with @ are commands:

  @status TEXT                      short text for the working pill
  @move X,Y                         move the pointer
  @click X,Y [left|right|middle] [double]
  @confirm X,Y: WHAT                marks the target, waits a few seconds for the user to object, then clicks
  @drag X1,Y1 X2,Y2
  @scroll up|down|left|right [N] [X,Y]
  @type TEXT
  @key COMBO                        e.g. enter, ctrl+s, alt+tab
  @sleep MS
  @open TARGET                      program, file or URL
  @draw line X1,Y1,X2,Y2 [COLOR]
  @draw arrow X1,Y1,X2,Y2 [COLOR]
  @draw box X1,Y1,X2,Y2 [COLOR]
  @draw circle CX,CY,R [COLOR]
  @draw label X,Y: TEXT
  @note [COLOR] [SIZE]: TEXT        large text on the screen; a new note replaces the last one
  @erase                            remove all drawings
  @remember TEXT                    store a note in permanent memory
  @vault QUERY                      look something up in the user's notes; the result comes with the next step
  @vaultnote TITLE: TEXT            save a new note in the user's vault
  @close [PROGRAM]                  close the windows of a program, or the window in front
  @switch PROGRAM                   bring a running program or window to the front
  @folder PATH                      create a folder
  @file PATH ... @endfile           create a file; every line between the two is its content, exactly as written
  @think                            ask for another turn with more time to reason before acting
  @look                             ask for a fresh screenshot
  @done                             task complete

Coordinates are picture pixels of the screenshot the agent received.
The old form IRIS:TYPE|text, IRIS:KEY|enter, IRIS:CLICK|x,y is still accepted.
"""
import re
from dataclasses import dataclass, field

ACTIONS = {'move', 'click', 'confirm', 'drag', 'scroll', 'type', 'key', 'sleep', 'open', 'close', 'switch'}
VERBS = ACTIONS | {'status', 'draw', 'note', 'erase', 'remember', 'vault', 'vaultnote', 'look', 'done', 'folder', 'file',
                   'endfile', 'think'}
COLORS = {'pink': '#FF5FA2', 'red': '#FF4D5E', 'yellow': '#FFD84D', 'green': '#4ADE80',
          'blue': '#5AB8FF', 'white': '#FFFFFF', 'black': '#111111', 'orange': '#FF9F43'}
_NUM = r'-?\d+(?:\.\d+)?'
_PT = re.compile(rf'({_NUM})\s*,\s*({_NUM})')


class CommandError(ValueError):
    pass


@dataclass
class Command:
    verb: str
    args: dict = field(default_factory=dict)
    raw: str = ''

    @property
    def is_action(self):
        return self.verb in ACTIONS


def _points(text, n):
    pts = [(float(a), float(b)) for a, b in _PT.findall(text)]
    if len(pts) < n:
        raise CommandError(f'braucht {n} Koordinate(n) X,Y')
    return pts


def _numbers(text, n):
    vals = [float(v) for v in re.findall(_NUM, text)]
    if len(vals) < n:
        raise CommandError(f'braucht {n} Zahlen')
    return vals


def _color(text, default='#FF5FA2'):
    for word in reversed(text.replace(',', ' ').split()):
        w = word.lower()
        if w in COLORS:
            return COLORS[w]
        if re.fullmatch(r'#[0-9a-fA-F]{6}', word):
            return word
    return default


def parse_line(line):
    """One @line -> Command. Raises CommandError with a reason the agent can read."""
    body = line.strip()[1:].strip()
    verb, _, rest = body.partition(' ')
    verb, rest = verb.lower(), rest.strip()
    if verb not in VERBS:
        raise CommandError(f'unbekannter Befehl @{verb}')
    a = {}
    if verb in ('folder', 'file'):
        if not rest:
            raise CommandError(f'@{verb} braucht einen Pfad')
        a['path'] = rest.strip().strip('"')
    elif verb == 'vaultnote':
        title, sep, text = rest.partition(':')
        if not sep or not title.strip() or not text.strip():
            raise CommandError('@vaultnote TITEL: TEXT')
        a['title'], a['text'] = title.strip(), text.strip()
    elif verb == 'close':
        a['text'] = rest.strip().strip('"')              # nothing named: the window in front
    elif verb in ('status', 'type', 'remember', 'open', 'vault', 'switch'):
        if not rest:
            raise CommandError(f'@{verb} braucht Text')
        a['text'] = rest
    elif verb == 'move':
        a['x'], a['y'] = _points(rest, 1)[0]
    elif verb == 'click':
        a['x'], a['y'] = _points(rest, 1)[0]
        words = _PT.sub(' ', rest).lower().split()
        a['button'] = next((w for w in words if w in ('left', 'right', 'middle')), 'left')
        a['double'] = 'double' in words
    elif verb == 'confirm':
        head, _sep, what = rest.partition(':')
        a['x'], a['y'] = _points(head, 1)[0]
        a['text'] = what.strip() or 'Aktion'
    elif verb == 'drag':
        (a['x'], a['y']), (a['x2'], a['y2']) = _points(rest, 2)[:2]
    elif verb == 'scroll':
        words = _PT.sub(' ', rest).lower().split()
        a['direction'] = next((w for w in words if w in ('up', 'down', 'left', 'right')), None)
        if not a['direction']:
            raise CommandError('@scroll braucht up, down, left oder right')
        a['amount'] = next((int(w) for w in words if w.isdigit()), 3)
        pts = _PT.findall(rest)
        if pts:
            a['x'], a['y'] = float(pts[0][0]), float(pts[0][1])
    elif verb == 'key':
        if not rest:
            raise CommandError('@key braucht eine Taste')
        a['combo'] = rest.lower().replace(' ', '')
    elif verb == 'sleep':
        a['ms'] = min(int(_numbers(rest, 1)[0]), 10000)
    elif verb == 'note':
        head, sep, text = rest.partition(':')
        if not sep:
            head, text = '', rest
        if not text.strip():
            raise CommandError('@note [FARBE] [GRÖSSE]: TEXT')
        sizes = [int(w) for w in head.split() if w.isdigit()]
        a['text'], a['color'] = text.strip(), _color(head, '#FFFFFF')
        a['size'] = max(16, min(sizes[0], 200)) if sizes else 44
    elif verb == 'draw':
        shape, _, spec = rest.partition(' ')
        shape = shape.lower()
        a['shape'] = shape
        if shape == 'label':
            pos, sep, text = spec.partition(':')
            if not sep or not text.strip():
                raise CommandError('@draw label X,Y: TEXT')
            a['x'], a['y'] = _points(pos, 1)[0]
            a['text'], a['color'] = text.strip(), _color(pos)
        elif shape in ('line', 'arrow', 'box'):
            a['x'], a['y'], a['x2'], a['y2'] = _numbers(spec, 4)[:4]
            a['color'] = _color(spec)
        elif shape == 'circle':
            a['x'], a['y'], a['r'] = _numbers(spec, 3)[:3]
            a['color'] = _color(spec)
        else:
            raise CommandError('@draw kennt line, arrow, box, circle, label')
    return Command(verb, a, line.strip())


_LEGACY = {'IRIS:TYPE|': '@type ', 'IRIS:KEY|': '@key ', 'IRIS:CLICK|': '@click '}


def parse(reply):
    """Agent reply -> (commands, prose, errors). Code fences and list bullets are ignored."""
    cmds, prose, errors = [], [], []
    for line in reply.splitlines():
        s = line.strip()
        if s.startswith('```'):
            continue
        s = re.sub(r'^[-*•]\s+(?=@)', '', s)
        for old, new in _LEGACY.items():
            if s.startswith(old):
                s = new + s[len(old):]
        if s.startswith('@') and s[1:].split(' ')[0].lower() in VERBS:
            try:
                cmds.append(parse_line(s))
            except CommandError as e:
                errors.append(f'{s}: {e}')
        elif s:
            prose.append(s)
    return cmds, '\n'.join(prose), errors
