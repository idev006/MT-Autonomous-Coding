"""Synthetic P01 spike only: no production security or provider integration."""
import json
import sqlite3
import struct
from collections import deque
from contextlib import contextmanager
from uuid import uuid4

MAX_FRAME = 1024 * 1024


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError('duplicate key')
        result[k] = v
    return result


def reject_constant(value):
    raise ValueError('nonfinite number')


def validate(value, depth=0):
    import math
    if depth > 32:
        raise ValueError('nesting')
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('nonfinite number')
    if isinstance(value, dict):
        for v in value.values():
            validate(v, depth + 1)
    elif isinstance(value, list):
        for v in value:
            validate(v, depth + 1)


def decode_frame(frame):
    if len(frame) < 4:
        raise ValueError('header')
    n = struct.unpack('>I', frame[:4])[0]
    if not 0 < n <= MAX_FRAME or len(frame) != n + 4:
        raise ValueError('length')
    try:
        obj = json.loads(frame[4:].decode('utf-8'), object_pairs_hook=unique,
                         parse_constant=reject_constant)
        validate(obj)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError('invalid JSON') from exc
    if not isinstance(obj, dict):
        raise ValueError('object required')
    return obj


class Journal:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS head(project TEXT PRIMARY KEY, epoch TEXT NOT NULL, seq INTEGER NOT NULL, state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(project TEXT, seq INTEGER, id TEXT UNIQUE, state TEXT, PRIMARY KEY(project,seq));
        CREATE TABLE IF NOT EXISTS receipts(project TEXT, key TEXT, digest TEXT, seq INTEGER, PRIMARY KEY(project,key));''')

    @contextmanager
    def tx(self, write=False):
        self.db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            if self.db.in_transaction:
                self.db.execute('ROLLBACK')
            raise

    def start(self, project):
        self.db.execute('INSERT OR IGNORE INTO head VALUES (?,?,0,?)', (project,str(uuid4()),'READY'))

    def change(self, project, key, expected, state, fail=False):
        digest = json.dumps([expected,state], separators=(',',':'))
        with self.tx(True):
            prior = self.db.execute('SELECT digest,seq FROM receipts WHERE project=? AND key=?',(project,key)).fetchone()
            if prior:
                if prior[0] != digest:
                    raise ValueError('idempotency conflict')
                return prior[1]
            seq, = self.db.execute('SELECT seq FROM head WHERE project=?',(project,)).fetchone()
            if seq != expected:
                raise ValueError('stale revision')
            seq += 1
            self.db.execute('UPDATE head SET seq=?,state=? WHERE project=?',(seq,state,project))
            self.db.execute('INSERT INTO events VALUES (?,?,?,?)',(project,seq,str(uuid4()),state))
            self.db.execute('INSERT INTO receipts VALUES (?,?,?,?)',(project,key,digest,seq))
            if fail:
                raise RuntimeError('injected failure')
            return seq

    def snapshot(self, project):
        with self.tx():
            return self.db.execute('SELECT epoch,seq,state FROM head WHERE project=?',(project,)).fetchone()

    def replay(self, project, epoch, after, limit=100):
        with self.tx():
            e, head = self.db.execute('SELECT epoch,seq FROM head WHERE project=?',(project,)).fetchone()
            if e != epoch or not 0 <= after <= head or not 1 <= limit <= 100:
                raise ValueError('resync required')
            return self.db.execute('SELECT seq,id,state FROM events WHERE project=? AND seq>? ORDER BY seq LIMIT ?', (project,after,limit)).fetchall()

    def close(self):
        self.db.close()


class TransientBuffer:
    def __init__(self, count=256, budget=8*1024*1024):
        self.items=deque(); self.size=0; self.dropped=0
        self.count=count; self.budget=budget
    def push(self, data: bytes):
        if len(data)>self.budget or len(data)>MAX_FRAME:
            self.dropped+=1; return
        while self.items and (len(self.items)>=self.count or self.size+len(data)>self.budget):
            self.size-=len(self.items.popleft()); self.dropped+=1
        self.items.append(data); self.size+=len(data)
