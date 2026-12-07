"""Persistence: SQLite (WAL, synchronous=FULL). One transaction per processed bar:
state + cursor + journal events + snapshot commit together or not at all, so a crash
or restart resumes exactly after the last committed bar. The journal is append-only.
"""
import json,sqlite3,time
from pathlib import Path

SCHEMA="""
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1),cursor INTEGER,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,ts INTEGER NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(ts INTEGER PRIMARY KEY,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports(kind TEXT NOT NULL,day TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(kind,day));
CREATE TABLE IF NOT EXISTS controls(seq INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,arg TEXT,at INTEGER NOT NULL,applied INTEGER NOT NULL DEFAULT 0);
CREATE TRIGGER IF NOT EXISTS events_append_only BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append-only'); END;
"""
CONTROLS=("kill","resume","approve_learning","reject_learning","reactivate_bot","pause_bot")

class Store:
    def __init__(self,path,readonly=False):
        p=Path(path)
        if p.is_symlink():raise ValueError("Unsafe database path")
        if readonly:
            if not p.is_file():raise FileNotFoundError("No trader database")
            self.db=sqlite3.connect(f"file:{p.resolve().as_posix()}?mode=ro",uri=True,timeout=10)
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            self.db=sqlite3.connect(p,timeout=10)
            self.db.execute("PRAGMA journal_mode=WAL");self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript(SCHEMA);self.db.commit()
    def close(self):self.db.close()
    def meta(self,k):
        r=self.db.execute("SELECT v FROM meta WHERE k=?",(k,)).fetchone();return json.loads(r[0]) if r else None
    def set_meta(self,k,v):
        with self.db:self.db.execute("INSERT INTO meta(k,v) VALUES(?,?)",(k,json.dumps(v,allow_nan=False)))
    def load(self):
        r=self.db.execute("SELECT cursor,body FROM state WHERE id=1").fetchone()
        return (r[0],json.loads(r[1])) if r else (None,None)
    def commit(self,cursor,state,events,snapshot=None,reports=()):
        with self.db:
            self.db.execute("INSERT INTO state(id,cursor,body) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET cursor=excluded.cursor,body=excluded.body",
                            (cursor,json.dumps(state,allow_nan=False)))
            self.db.executemany("INSERT INTO events(ts,kind,body) VALUES(?,?,?)",
                                [(e["ts"],e["kind"],json.dumps(e,allow_nan=False)) for e in events])
            if snapshot:self.db.execute("INSERT OR REPLACE INTO snapshots(ts,body) VALUES(?,?)",(snapshot["ts"],json.dumps(snapshot,allow_nan=False)))
            for kind,day,body in reports:
                self.db.execute("INSERT OR REPLACE INTO reports(kind,day,body) VALUES(?,?,?)",(kind,day,json.dumps(body,allow_nan=False)))
    def note(self,events):
        """Append operational events (e.g. feed staleness) without touching the trading state."""
        with self.db:self.db.executemany("INSERT INTO events(ts,kind,body) VALUES(?,?,?)",
                                         [(e["ts"],e["kind"],json.dumps(e,allow_nan=False)) for e in events])
    def request(self,kind,arg=None):
        if kind not in CONTROLS:raise ValueError("Unknown control")
        with self.db:self.db.execute("INSERT INTO controls(kind,arg,at) VALUES(?,?,?)",(kind,arg,int(time.time())))
    def pending_controls(self):
        return self.db.execute("SELECT seq,kind,arg FROM controls WHERE applied=0 ORDER BY seq").fetchall()
    def mark_controls(self,seqs):
        if seqs:
            with self.db:self.db.executemany("UPDATE controls SET applied=1 WHERE seq=?",[(s,) for s in seqs])
    def events(self,limit=200,kinds=None,exclude=None):
        if kinds:w=" WHERE kind IN (%s)"%",".join("?"*len(kinds));args=tuple(kinds)
        elif exclude:w=" WHERE kind NOT IN (%s)"%",".join("?"*len(exclude));args=tuple(exclude)
        else:w="";args=()
        return [json.loads(r[0]) for r in self.db.execute("SELECT body FROM events"+w+" ORDER BY seq DESC LIMIT ?",(*args,limit))]
    def snapshots(self,since=None):
        q="SELECT body FROM snapshots"+(" WHERE ts>=?" if since is not None else "")+" ORDER BY ts"
        return [json.loads(r[0]) for r in self.db.execute(q,(since,) if since is not None else ())]
    def report(self,kind,day):
        r=self.db.execute("SELECT body FROM reports WHERE kind=? AND day=?",(kind,day)).fetchone();return json.loads(r[0]) if r else None
    def report_days(self,limit=60,kind="daily"):
        return [r[0] for r in self.db.execute("SELECT day FROM reports WHERE kind=? ORDER BY day DESC LIMIT ?",(kind,limit))]
