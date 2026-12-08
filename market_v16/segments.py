"""One logical connection epoch, many immutable physical Parquet segments.

SQLite FULL WAL acknowledges bounded pending rows. Publication precedes index
commit; recovery adopts an exact already-published tail or refuses. No reconnect
stitching and no claim of exchange completeness. Trusted single-owner filesystem.
"""
import os,json,sqlite3,fcntl,hashlib,shutil,tempfile
from pathlib import Path
from market_v8.events import check,canonical
from market_v8.store import db,sha,flush_file,fsync_dir,safe_root
from market_v9.journal import digest

MAX_EVENTS=5_000_000
ROWS=1024
MAX_BYTES=8*1024**2
MAX_PENDING=4096
MAX_PENDING_BYTES=32*1024**2
MAX_SEGMENTS=20000
MAX_FILE=32*1024**2
ZERO="0"*64
MIN_FREE=512*1024**2

def logical(rows):return hashlib.sha256(b"\n".join(x.encode() for x in rows)).hexdigest()

class Epoch:
    def __init__(self,root,quota_gib=8):
        if type(quota_gib) is not int or not 1<=quota_gib<=64:raise ValueError("Quota 1–64 GiB")
        self.root=safe_root(root);self.root.chmod(0o700)
        self.lock=self.sql=self.con=None;self.quota=quota_gib*1024**3
        try:
            self.lock=os.fdopen(os.open(self.root/".epoch.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600),"w")
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.dir=self.root/"segments"
            if self.dir.is_symlink():raise ValueError("Unsafe segment directory")
            self.dir.mkdir(mode=0o700,exist_ok=True)
            p=self.root/"epoch.sqlite"
            if p.is_symlink():raise ValueError("Unsafe epoch WAL")
            self.sql=sqlite3.connect(p,timeout=10)
            self.sql.execute("PRAGMA journal_mode=WAL")
            self.sql.execute("PRAGMA synchronous=FULL")
            self.sql.execute("PRAGMA wal_autocheckpoint=256")
            self.sql.executescript("""CREATE TABLE IF NOT EXISTS meta(
                id INTEGER PRIMARY KEY CHECK(id=1), session TEXT, source TEXT, symbol TEXT,
                accepted INTEGER, published INTEGER, last_recv INTEGER, phase TEXT, chain TEXT, bytes INTEGER, chunks INTEGER);
                CREATE TABLE IF NOT EXISTS pending(seq INTEGER PRIMARY KEY,data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS segments(first INTEGER PRIMARY KEY,manifest TEXT NOT NULL);""")
            self.sql.commit();fsync_dir(self.root)
            self.reopened=self.meta() is not None
            self.con=db()
            self.con.execute("CREATE TABLE staging(seq BIGINT,envelope VARCHAR)")
        except Exception:
            self.close();raise
    def meta(self):
        r=self.sql.execute("SELECT session,source,symbol,accepted,published,last_recv,phase,chain,bytes,chunks FROM meta WHERE id=1").fetchone()
        return dict(zip(("session","source","symbol","accepted","published","last_recv","phase","chain","bytes","chunks"),r)) if r else None
    def budget(self,extra=0):
        m=self.meta();used=m["bytes"] if m else 0
        used+=sum(p.stat().st_size for p in self.root.glob("epoch.sqlite*") if p.is_file())
        if used+extra>=self.quota or shutil.disk_usage(self.root).free<MIN_FREE+extra:raise ValueError("Epoch quota or disk reserve")
    def append(self,events):
        if self.reopened:raise ValueError("Reopened connection epoch cannot accept new events; recover then start a fresh epoch")
        if not 1<=len(events)<=ROWS:raise ValueError("Batch size")
        self.budget(MAX_BYTES)
        with self.sql:
            self.sql.execute("BEGIN IMMEDIATE")
            m=self.meta();first=check(events[0])
            if m is None:
                if first["kind"]!="start" or first["seq"]!=1:raise ValueError("Missing epoch start")
                self.sql.execute("INSERT INTO meta VALUES (1,?,?,?,0,0,-1,'open',?,0,0)",(first["session"],first["source"],first["symbol"],ZERO))
                m=self.meta()
            n=m["accepted"];last=m["last_recv"];phase=m["phase"]
            pending_bytes=self.sql.execute("SELECT coalesce(sum(length(data)),0) FROM pending").fetchone()[0]
            rows=[]
            for e in events:
                check(e);raw=canonical(e).decode()
                if len(raw)>65536:raise ValueError("Envelope size")
                if phase!="open" or e["seq"]!=n+1 or e["recv_ns"]<last or (e["session"],e["source"],e["symbol"])!=(m["session"],m["source"],m["symbol"]):
                    raise ValueError("Epoch sequence, identity or boundary")
                if (n and e["kind"]=="start") or n+1>MAX_EVENTS:raise ValueError("Epoch event budget")
                n+=1;last=e["recv_ns"];pending_bytes+=len(raw);rows.append((n,raw))
                if e["kind"] in ("gap","end"):phase="closed" if e["kind"]=="end" and e["payload"]["reason"]=="completed" else "interrupted"
            if n-m["published"]>MAX_PENDING or pending_bytes>MAX_PENDING_BYTES:raise ValueError("WAL backpressure; flush before append")
            self.sql.executemany("INSERT INTO pending VALUES (?,?)",rows)
            self.sql.execute("UPDATE meta SET accepted=?,last_recv=?,phase=? WHERE id=1",(n,last,phase))
        return n
    def read_segment(self,p,expected=None):
        p=Path(p);f=p/"manifest.json";q=p/"events.parquet"
        if p.is_symlink() or not p.is_dir() or f.is_symlink() or q.is_symlink() or not f.is_file() or not q.is_file() or f.stat().st_size>4096:
            raise ValueError("Unsafe segment files")
        m=json.loads(f.read_bytes());size=q.stat().st_size
        if size>MAX_FILE or size!=m["bytes"] or sha(q)!=m["sha256"]:raise ValueError("Physical hash mismatch")
        if expected is not None and m!=expected:raise ValueError("Catalog/manifest mismatch")
        if m["schema"]!=1 or not 1<=m["rows"]<=ROWS or p.name!=f'{m["first"]:020d}' or m["last"]-m["first"]+1!=m["rows"]:raise ValueError("Segment range")
        rows=self.con.execute("SELECT seq,envelope FROM read_parquet(?) ORDER BY seq LIMIT 1025",[str(q)]).fetchall()
        raw=[v for _,v in rows]
        if len(raw)!=m["rows"] or sum(len(x) for x in raw)>MAX_BYTES or logical(raw)!=m["logical_sha256"]:raise ValueError("Logical hash mismatch")
        for i,(seq,s) in enumerate(rows,m["first"]):
            e=check(json.loads(s))
            if seq!=i or e["seq"]!=i or canonical(e).decode()!=s or (e["session"],e["source"],e["symbol"])!=(m["session"],m["source"],m["symbol"]):raise ValueError("Segment envelope")
        return m,raw
    def flush(self,force=False):
        while True:
            m=self.meta()
            if m is None or m["accepted"]==m["published"]:return
            if not force and m["accepted"]-m["published"]<ROWS:return
            if m["chunks"]>=MAX_SEGMENTS:raise ValueError("Segment count budget")
            self.budget(MAX_FILE)
            rows=[];nbytes=0
            for seq,s in self.sql.execute("SELECT seq,data FROM pending ORDER BY seq LIMIT ?",(ROWS,)):
                if rows and nbytes+len(s)>MAX_BYTES:break
                rows.append((seq,s));nbytes+=len(s)
            first=m["published"]+1
            if not rows or rows[0][0]!=first or any(seq!=first+i for i,(seq,_) in enumerate(rows)):raise ValueError("Missing WAL prefix")
            dest=self.dir/f"{first:020d}";raw=[v for _,v in rows]
            expected={"schema":1,"session":m["session"],"source":m["source"],"symbol":m["symbol"],"first":first,
                "last":rows[-1][0],"rows":len(rows),"previous_manifest":m["chain"],"logical_sha256":logical(raw)}
            if dest.exists():
                manifest,existing=self.read_segment(dest)
                if any(manifest.get(k)!=v for k,v in expected.items()) or existing!=raw:raise ValueError("Uncommitted segment differs from WAL")
            else:
                tmp=Path(tempfile.mkdtemp(prefix=".pending-",dir=self.dir))
                try:
                    p=tmp/"events.parquet";self.con.execute("DELETE FROM staging");self.con.executemany("INSERT INTO staging VALUES (?,?)",rows)
                    quoted=str(p).replace("'","''")
                    self.con.execute("COPY (SELECT * FROM staging ORDER BY seq) TO '"+quoted+"' (FORMAT PARQUET, COMPRESSION ZSTD)")
                    if p.stat().st_size>MAX_FILE:raise ValueError("Physical segment budget")
                    manifest=expected|{"bytes":p.stat().st_size,"sha256":sha(p)}
                    f=tmp/"manifest.json";f.write_bytes(canonical(manifest))
                    flush_file(p);flush_file(f);fsync_dir(tmp);os.rename(tmp,dest);fsync_dir(self.dir)
                finally:
                    if tmp.exists():shutil.rmtree(tmp)
            # Recovery boundary: after filesystem publication before catalog commit.
            self.commit_segment(manifest)
    def commit_segment(self,m):
        with self.sql:
            self.sql.execute("BEGIN IMMEDIATE")
            old=self.meta()
            if old["published"]+1!=m["first"] or old["chain"]!=m["previous_manifest"]:raise ValueError("Catalog changed")
            self.sql.execute("INSERT INTO segments VALUES (?,?)",(m["first"],canonical(m).decode()))
            self.sql.execute("DELETE FROM pending WHERE seq<=?",(m["last"],))
            self.sql.execute("UPDATE meta SET published=?,chain=?,bytes=bytes+?,chunks=chunks+1 WHERE id=1",
                (m["last"],digest(m),m["bytes"]+len(canonical(m)),))
    def recover(self):
        """Close a crashed epoch as interrupted; never invent an end marker."""
        with self.sql:self.sql.execute("UPDATE meta SET phase='interrupted' WHERE phase='open'")
        self.flush(force=True)
        return self.meta()
    def iter_verified(self):
        m=self.meta()
        if m is None or m["phase"]=="open" or m["accepted"]!=m["published"]:raise ValueError("Require sealed, fully published epoch")
        if self.sql.execute("SELECT count(*) FROM pending").fetchone()[0]:raise ValueError("Unexpected pending tail")
        dirs={p.name for p in self.dir.iterdir()}
        chain=ZERO;n=0;last=-1;chunks=0;physical=0;terminal=None
        for first,text in self.sql.execute("SELECT first,manifest FROM segments ORDER BY first"):
            manifest=json.loads(text);name=f"{first:020d}"
            if name not in dirs or first!=n+1 or manifest["previous_manifest"]!=chain:raise ValueError("Broken segment chain")
            dirs.remove(name);seg,raw=self.read_segment(self.dir/name,manifest)
            physical+=seg["bytes"]+len(canonical(seg));chunks+=1;chain=digest(seg)
            for s in raw:
                e=json.loads(s);n+=1
                if terminal or e["recv_ns"]<last or (n==1)!=(e["kind"]=="start") or (e["session"],e["source"],e["symbol"])!=(m["session"],m["source"],m["symbol"]):raise ValueError("Broken epoch boundary")
                if e["kind"] in ("end","gap"):terminal=e["kind"]
                last=e["recv_ns"];yield e
        if dirs or n!=m["accepted"] or last!=m["last_recv"] or chain!=m["chain"] or chunks!=m["chunks"] or physical!=m["bytes"] or (m["phase"]=="closed" and terminal!="end"):
            raise ValueError("Epoch catalog integrity")
    def close(self):
        if self.con is not None:self.con.close();self.con=None
        if self.sql is not None:self.sql.close();self.sql=None
        if self.lock is not None:self.lock.close();self.lock=None
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
