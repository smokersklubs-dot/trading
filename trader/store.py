"""SQLite persistence with one session writer and atomic control application.

The runtime claims ``acquire_writer()`` before loading its initial state and keeps
that lock until ``close()``. Independent control/read connections remain usable.
State, journal, snapshots, reports, initial metadata and control acknowledgements
commit together.
"""
import fcntl
import json
import os
import sqlite3
import stat
import time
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


class WriterLockError(RuntimeError):
    """The connection does not own the exclusive runtime session lock."""


class StaleStateError(RuntimeError):
    """The persisted cursor no longer matches the state being updated."""


class ControlConflictError(RuntimeError):
    """A control requested for acknowledgement is not pending."""


class Store:
    def __init__(self,path,readonly=False):
        self.db=None
        self._closed=False
        self._readonly=readonly
        self._writer_fd=None
        self._writer_pid=None
        p=Path(path)
        if p.is_symlink():raise ValueError("Unsafe database path")
        if readonly:
            if not p.is_file():raise FileNotFoundError("No trader database")
            self.path=p.resolve()
            self.db=sqlite3.connect(self.path.as_uri()+"?mode=ro",uri=True,timeout=10)
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            self.path=p.resolve()
            self.db=sqlite3.connect(self.path,timeout=10)
            self.db.execute("PRAGMA journal_mode=WAL");self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript(SCHEMA);self.db.commit()
        self._lock_path=self.path.with_name(self.path.name+".writer.lock")

    def acquire_writer(self):
        """Claim the session non-blockingly, before reading runtime state.

        Merely opening a writable Store does not claim it: the API/CLI can still
        enqueue controls while a runtime is active. The lock file is never
        unlinked, because doing so could create two independently locked inodes.
        """
        if self._readonly or self._closed:
            raise WriterLockError("A writable, open Store is required")
        if self._writer_fd is not None:
            if self._writer_pid==os.getpid():
                self._require_writer()
                return
            # A fork inherits the descriptor, not authority to use the parent's
            # SQLite connection. Closing this copy must not unlock the parent.
            self.release_writer()
            raise WriterLockError("Open a new Store after fork")
        flags=os.O_RDWR|os.O_CREAT|os.O_CLOEXEC|os.O_NOFOLLOW
        try:
            fd=os.open(self._lock_path,flags,0o600)
        except OSError as exc:
            raise WriterLockError("Cannot open private writer lock") from exc
        try:
            info=os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid()
                    or info.st_mode&0o077 or info.st_nlink!=1):
                raise WriterLockError("Unsafe writer lock file")
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise WriterLockError("Another runtime already owns this session") from exc
            self._writer_fd=fd
            self._writer_pid=os.getpid()
            self._require_writer()
        except BaseException:
            self._writer_fd=None
            self._writer_pid=None
            os.close(fd)
            raise

    def _require_writer(self):
        if (self._closed or self._readonly or self._writer_fd is None
                or self._writer_pid!=os.getpid()):
            raise WriterLockError("Call acquire_writer() before loading runtime state")
        info=os.fstat(self._writer_fd)
        try:
            current=os.stat(self._lock_path,follow_symlinks=False)
        except OSError as exc:
            raise WriterLockError("Writer lock file was removed") from exc
        if (not stat.S_ISREG(current.st_mode) or current.st_uid!=os.geteuid()
                or current.st_mode&0o077 or current.st_nlink!=1
                or (current.st_dev,current.st_ino)!=(info.st_dev,info.st_ino)):
            raise WriterLockError("Writer lock file changed")

    def release_writer(self):
        fd=self._writer_fd
        pid=self._writer_pid
        self._writer_fd=None
        self._writer_pid=None
        if fd is not None:
            try:
                if pid==os.getpid():fcntl.flock(fd,fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def close(self):
        try:
            if not self._closed and self.db is not None:self.db.close()
        finally:
            self._closed=True
            self.release_writer()

    def __del__(self):
        try:self.close()
        except Exception:pass

    def meta(self,k):
        r=self.db.execute("SELECT v FROM meta WHERE k=?",(k,)).fetchone();return json.loads(r[0]) if r else None
    def set_meta(self,k,v):
        self._require_writer()
        with self.db:self.db.execute("INSERT INTO meta(k,v) VALUES(?,?)",(k,json.dumps(v,allow_nan=False)))
    def load(self):
        r=self.db.execute("SELECT cursor,body FROM state WHERE id=1").fetchone()
        return (r[0],json.loads(r[1])) if r else (None,None)
    def commit(self,cursor,state,events,snapshot=None,reports=(),*,expected_cursor,applied_controls=(),metadata=()):
        """Atomically persist one transition from ``expected_cursor``.

        ``None`` expects an absent state row, not an unrestricted overwrite.
        Callers must supply the cursor they loaded before applying a transition.
        Only the exact pending control IDs supplied here are acknowledged; a
        command received later remains pending for the next transition.
        Metadata is inserted atomically with initial state. Identical existing
        values support recovery from legacy partial initialization; a different
        value is refused rather than overwritten.
        """
        self._require_writer()
        if self.db.in_transaction:
            raise RuntimeError("Cannot nest a runtime commit in another transaction")
        seqs=tuple(applied_controls)
        if any(type(s) is not int or s<=0 for s in seqs) or len(set(seqs))!=len(seqs):
            raise ValueError("Control acknowledgements must be unique positive IDs")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            previous=self.db.execute("SELECT cursor FROM state WHERE id=1").fetchone()
            matches=(previous is None and expected_cursor is None) or (
                previous is not None and expected_cursor is not None and previous[0]==expected_cursor)
            if not matches:
                raise StaleStateError("Persisted cursor differs from expected cursor")
            for key,value in metadata:
                if type(key) is not str or not key:
                    raise ValueError("Metadata keys must be nonempty strings")
                encoded=json.dumps(value,allow_nan=False,sort_keys=True,separators=(",",":"))
                existing=self.db.execute("SELECT v FROM meta WHERE k=?",(key,)).fetchone()
                if existing is None:
                    self.db.execute("INSERT INTO meta(k,v) VALUES(?,?)",(key,encoded))
                elif json.dumps(json.loads(existing[0]),allow_nan=False,sort_keys=True,separators=(",",":"))!=encoded:
                    raise ValueError("Existing metadata differs: "+key)
            for seq in seqs:
                changed=self.db.execute("UPDATE controls SET applied=1 WHERE seq=? AND applied=0",(seq,))
                if changed.rowcount!=1:
                    raise ControlConflictError("Control is missing or already applied")
            self.db.execute("INSERT INTO state(id,cursor,body) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET cursor=excluded.cursor,body=excluded.body",
                            (cursor,json.dumps(state,allow_nan=False)))
            self.db.executemany("INSERT INTO events(ts,kind,body) VALUES(?,?,?)",
                                [(e["ts"],e["kind"],json.dumps(e,allow_nan=False)) for e in events])
            if snapshot is not None:self.db.execute("INSERT OR REPLACE INTO snapshots(ts,body) VALUES(?,?)",(snapshot["ts"],json.dumps(snapshot,allow_nan=False)))
            for kind,day,body in reports:
                self.db.execute("INSERT OR REPLACE INTO reports(kind,day,body) VALUES(?,?,?)",(kind,day,json.dumps(body,allow_nan=False)))
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise
    def note(self,events):
        """Append operational events (e.g. feed staleness) without touching the trading state."""
        self._require_writer()
        with self.db:self.db.executemany("INSERT INTO events(ts,kind,body) VALUES(?,?,?)",
                                         [(e["ts"],e["kind"],json.dumps(e,allow_nan=False)) for e in events])
    def request(self,kind,arg=None):
        if kind not in CONTROLS:raise ValueError("Unknown control")
        with self.db:self.db.execute("INSERT INTO controls(kind,arg,at) VALUES(?,?,?)",(kind,arg,int(time.time())))
    def pending_controls(self):
        return self.db.execute("SELECT seq,kind,arg FROM controls WHERE applied=0 ORDER BY seq").fetchall()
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
