"""Durable WAL -> bounded immutable Parquet segments, no overwrite or stitching.

V8 chunk format reused within each logical connection session. A separate
SQLite WAL is the source of truth for acknowledged batches. A reconnect
starts a new session, never fabricates continuity. Disk quotas are strict.
"""
import json,sqlite3,os,uuid,shutil
from pathlib import Path
from market_v8.events import check,canonical
from market_v8.store import Writer,verify,MAX_ROWS,MAX_EVENTS,MAX_LOGICAL,safe_root
from market_v9.journal import digest

MAX_DB=1024**3
MAX_TOTAL=4*1024**3
MAX_SESSIONS=128
class Archive:
    def __init__(self,root):
        self.root=safe_root(root);self.root.chmod(0o700)
        p=self.root/"capture.sqlite"
        if p.is_symlink():raise ValueError("Unsafe WAL")
        self.db=sqlite3.connect(p,timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""CREATE TABLE IF NOT EXISTS sessions(
            id TEXT PRIMARY KEY, source TEXT NOT NULL, symbol TEXT NOT NULL, count INTEGER NOT NULL,
            logical_bytes INTEGER NOT NULL, last_recv INTEGER NOT NULL, state TEXT NOT NULL,
            manifest_hash TEXT);
            CREATE TABLE IF NOT EXISTS events(
              session TEXT NOT NULL REFERENCES sessions(id), seq INTEGER NOT NULL, data TEXT NOT NULL,
              PRIMARY KEY(session,seq));""")
        self.db.commit()
    def budget(self):
        total=0
        for p in self.root.rglob("*"):
            if p.is_symlink():raise ValueError("Symlink in archive")
            if p.is_file():total+=p.stat().st_size
            if total>MAX_TOTAL-64*1024**2:raise ValueError("Archive disk quota")
        if (self.root/"capture.sqlite").stat().st_size>=MAX_DB or shutil.disk_usage(self.root).free<256*1024**2:
            raise ValueError("WAL disk reserve")
    def append(self,events):
        if not 1<=len(events)<=MAX_ROWS:raise ValueError("Batch budget")
        self.budget()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            first=check(events[0]);sid=first["session"]
            row=self.db.execute("SELECT source,symbol,count,logical_bytes,last_recv,state FROM sessions WHERE id=?",(sid,)).fetchone()
            if row is None:
                if self.db.execute("SELECT count(*) FROM sessions").fetchone()[0]>=MAX_SESSIONS:raise ValueError("Session quota")
                if first["kind"]!="start" or first["seq"]!=1:raise ValueError("New session must start at one")
                row=(first["source"],first["symbol"],0,0,-1,"open")
                self.db.execute("INSERT INTO sessions VALUES (?,?,?,?,?,?,?,NULL)",(sid,*row))
            source,symbol,n,size,last,state=row
            for event in events:
                e=check(event);raw=canonical(e).decode()
                if len(raw.encode())>65536:raise ValueError("Envelope budget")
                if (e["session"],e["source"],e["symbol"])!=(sid,source,symbol):raise ValueError("Session identity")
                if e["seq"]<=n:
                    previous=self.db.execute("SELECT data FROM events WHERE session=? AND seq=?",(sid,e["seq"])).fetchone()
                    if not previous or previous[0]!=raw:raise ValueError("Conflicting duplicate")
                    continue
                if state!="open" or e["seq"]!=n+1 or e["recv_ns"]<last:raise ValueError("Gap or sealed session")
                if (n>0 and e["kind"]=="start") or n+1>MAX_EVENTS or size+len(raw.encode())>MAX_LOGICAL:
                    raise ValueError("Session boundary or budget")
                self.db.execute("INSERT INTO events VALUES (?,?,?)",(sid,e["seq"],raw))
                n+=1;size+=len(raw.encode());last=e["recv_ns"]
                if e["kind"] in ("end","gap"):state="closed" if e["kind"]=="end" else "interrupted"
            self.db.execute("UPDATE sessions SET count=?,logical_bytes=?,last_recv=?,state=? WHERE id=?",(n,size,last,state,sid))
        return n
    def interrupt_open(self):
        # Recovery fence; does not inject a fake provider event.
        with self.db:
            rows=self.db.execute("SELECT id FROM sessions WHERE state='open'").fetchall()
            self.db.execute("UPDATE sessions SET state='interrupted' WHERE state='open'")
        return [r[0] for r in rows]
    def export(self,sid):
        if str(uuid.UUID(sid))!=sid:raise ValueError("Invalid session UUID")
        row=self.db.execute("SELECT count,state,manifest_hash FROM sessions WHERE id=?",(sid,)).fetchone()
        if not row or row[1]=="open":raise ValueError("Seal before exporting")
        root=self.root/"parquet";root.mkdir(mode=0o700,exist_ok=True)
        p=root/sid
        if p.exists():
            events,manifests=verify(p)
        else:
            # Stage whole V8 session; on crash retain staging for explicit review.
            stage=self.root/("stage-"+sid);stage.mkdir(mode=0o700)
            w=Writer(stage,sid)
            try:
                cur=self.db.execute("SELECT data FROM events WHERE session=? ORDER BY seq",(sid,))
                while batch:=cur.fetchmany(MAX_ROWS):
                    w.append([json.loads(r[0]) for r in batch])
            finally:w.close()
            events,manifests=verify(w.path)
            from market_v8.store import fsync_dir
            os.rename(w.path,p);fsync_dir(root);stage.rmdir();fsync_dir(self.root)
        if len(events)!=row[0]:raise ValueError("Export count mismatch")
        cur=self.db.execute("SELECT data FROM events WHERE session=? ORDER BY seq",(sid,))
        for e,r in zip(events,cur,strict=True):
            if canonical(e).decode()!=r[0]:raise ValueError("Export/WAL mismatch")
        h=digest(manifests)
        if row[2] is not None and row[2]!=h:raise ValueError("Manifest changed")
        with self.db:self.db.execute("UPDATE sessions SET manifest_hash=? WHERE id=?",(h,sid))
        return {"session":sid,"events":row[0],"state":row[1],"manifest_sha256":h}
    def close(self):self.db.close()
