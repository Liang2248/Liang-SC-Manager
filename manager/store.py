from dataclasses import replace
import json
from pathlib import Path
import sqlite3

from .paths import require_local


class Store:
    def __init__(self, directory: Path):
        require_local(directory, missing=True).mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(require_local(directory / 'userdata.sqlite', missing=True))
        self.db.execute('CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)')
        self.db.execute('CREATE TABLE IF NOT EXISTS links (replay TEXT, bank TEXT, decision TEXT,'
                        ' title TEXT, PRIMARY KEY(replay,bank))')
        self.db.execute('ATTACH DATABASE ? AS cache', (str(require_local(directory / 'cache.sqlite', missing=True)),))
        self.db.execute('CREATE TABLE IF NOT EXISTS cache.summary (id TEXT PRIMARY KEY, stamp TEXT, data TEXT)')
        self.db.commit()

    def get(self, key, default=None):
        row = self.db.execute('SELECT value FROM settings WHERE name=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)', (key, json.dumps(value, ensure_ascii=False)))

    def group(self, prefix):
        return {key[len(prefix):]: json.loads(value) for key, value in self.db.execute(
            'SELECT name,value FROM settings WHERE substr(name,1,?)=?', (len(prefix), prefix))}

    def summaries(self, entries):
        stamps = {entry.identity: 'v2:' + entry.stamp for entry in entries}
        return {key: json.loads(data) for key, stamp, data in self.db.execute(
            'SELECT id,stamp,data FROM cache.summary') if stamps.get(key) == stamp}

    def cache(self, values):
        with self.db:
            self.db.executemany('INSERT OR REPLACE INTO cache.summary VALUES (?,?,?)',
                                [(entry.identity, 'v2:' + entry.stamp, json.dumps(data, ensure_ascii=False))
                                 for entry, data in values if not data.get('error')])

    def clear(self):
        with self.db:
            self.db.execute('DELETE FROM cache.summary')
        self.db.execute('VACUUM cache')

    def links(self):
        return {(rid, bid): (decision, title) for rid, bid, decision, title in self.db.execute('SELECT * FROM links')}

    def link(self, replay, bank, decision, title):
        with self.db:
            if decision:
                self.db.execute('INSERT OR REPLACE INTO links VALUES (?,?,?,?)', (replay, bank, decision, title))
            else:
                self.db.execute('DELETE FROM links WHERE replay=? AND bank=?', (replay, bank))

    def apply_identities(self, library):
        origins = self.group('origin:')
        if not origins:
            return
        for entries in (library.replays, library.saves):
            occupied = {entry.identity for entry in entries}
            for index, entry in enumerate(entries):
                origin = origins.get(entry.identity)
                if origin and origin not in occupied:
                    entries[index] = replace(entry, identity=origin)
                    occupied.add(origin)

    def close(self):
        self.db.close()
