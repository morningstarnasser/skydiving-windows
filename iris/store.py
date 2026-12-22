"""Tasks, session log and permanent memory in one SQLite file."""
import sqlite3, threading, time


class Store:
    def __init__(self, db_path):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.executescript('''
            CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, text TEXT, agent TEXT,
                status TEXT, created REAL, finished REAL, reply TEXT, voice INTEGER);
            CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY, ts REAL, task INTEGER,
                kind TEXT, text TEXT);
            CREATE TABLE IF NOT EXISTS memory(id INTEGER PRIMARY KEY, ts REAL, text TEXT);
        ''')
        # A task still marked running was cut off by a crash or by quitting.
        self._run("UPDATE tasks SET status='abgebrochen' WHERE status IN ('läuft','wartet')")

    def _run(self, sql, args=()):
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _all(self, sql, args=()):
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def add_task(self, text, agent, voice=False):
        return self._run('INSERT INTO tasks(text,agent,status,created,voice) VALUES(?,?,?,?,?)',
                         (text, agent, 'wartet', time.time(), int(voice))).lastrowid

    def set_task(self, task_id, status, reply=None):
        done = time.time() if status not in ('wartet', 'läuft') else None
        self._run('UPDATE tasks SET status=?, reply=COALESCE(?,reply), finished=? WHERE id=?',
                  (status, reply, done, task_id))

    def task(self, task_id):
        rows = self._all('SELECT id,text,agent,status,created,finished,reply,voice FROM tasks WHERE id=?',
                         (task_id,))
        return rows[0] if rows else None

    def tasks(self, limit=200):
        return self._all('SELECT id,text,agent,status,created,finished,reply,voice FROM tasks '
                         'ORDER BY id DESC LIMIT ?', (limit,))

    def history(self, limit=50):
        """Distinct earlier requests, newest first, for the Up key in the composer."""
        seen, out = set(), []
        for (text,) in self._all('SELECT text FROM tasks ORDER BY id DESC LIMIT 400'):
            if text not in seen:
                seen.add(text)
                out.append(text)
        return out[:limit]

    def log(self, kind, text, task=None):
        self._run('INSERT INTO log(ts,task,kind,text) VALUES(?,?,?,?)', (time.time(), task, kind, text))

    def logs(self, limit=500):
        return list(reversed(self._all('SELECT ts,task,kind,text FROM log ORDER BY id DESC LIMIT ?', (limit,))))

    def clear_log(self):
        self._run('DELETE FROM log')

    def remember(self, text):
        text = text.strip()
        if text and text not in self.memory():
            self._run('INSERT INTO memory(ts,text) VALUES(?,?)', (time.time(), text))

    def memory(self):
        return [t for (t,) in self._all('SELECT text FROM memory ORDER BY id')]

    def clear_memory(self):
        self._run('DELETE FROM memory')

    def close(self):
        with self._lock:
            self._db.close()
