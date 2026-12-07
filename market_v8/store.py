"""Bounded immutable Parquet chunks. Atomic publication and hash verification.
Single-session writer, POSIX local filesystem; no DB or exchange credentials.
"""
import hashlib,json,os,re,shutil,tempfile,uuid
from pathlib import Path
from .events import canonical,check
MAX_ROWS=1024
MAX_CHUNKS=512
MAX_EVENT_BYTES=65536
MAX_CHUNK_BYTES=64*1024*1024
MAX_CAPTURE_BYTES=512*1024*1024
MAX_LOGICAL=64*1024*1024
MAX_EVENTS=50000
MIN_FREE=256*1024*1024

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def fsync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def flush_file(path):
    with open(path,"rb") as f:os.fsync(f.fileno())
def db():
    import duckdb
    return duckdb.connect(":memory:",config={"threads":2,"memory_limit":"128MB","autoload_known_extensions":False,"autoinstall_known_extensions":False})
def safe_root(root):
    root=Path(root)
    if root.is_symlink():raise ValueError("Archive root cannot be symlink")
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    return root.resolve()

class Writer:
    def __init__(self,root,session):
        self.root=safe_root(root)
        if str(uuid.UUID(session))!=session:raise ValueError("Invalid session")
        self.path=self.root/session;self.path.mkdir(mode=0o700)
        self.session=session;self.last=0;self.bytes=0;self.chunks=0;self.identity=None;self.logical_bytes=0
        self.con=db()
        self.con.execute("CREATE TABLE events(seq BIGINT, source VARCHAR, symbol VARCHAR, kind VARCHAR, event_ns BIGINT, recv_ns BIGINT, envelope VARCHAR)")
    def close(self):self.con.close()
    def append(self,events):
        if not 1<=len(events)<=MAX_ROWS or self.chunks>=MAX_CHUNKS:raise ValueError("Chunk budget")
        rows=[];ident=self.identity;expected=self.last
        for e in events:
            check(e);expected+=1
            if e["session"]!=self.session or e["seq"]!=expected:raise ValueError("Sequence mismatch")
            key=(e["source"],e["symbol"])
            if ident is not None and key!=ident:raise ValueError("Capture identity changed")
            ident=key;raw=canonical(e)
            if len(raw)>MAX_EVENT_BYTES:raise ValueError("Event too large")
            rows.append((e["seq"],e["source"],e["symbol"],e["kind"],e["event_ns"],e["recv_ns"],raw.decode()))
        logical=sum(len(r[6].encode()) for r in rows)
        if expected>MAX_EVENTS or self.logical_bytes+logical>MAX_LOGICAL:raise ValueError('Logical archive budget')
        if shutil.disk_usage(self.path).free<MIN_FREE:raise ValueError("Disk reserve reached")
        temp=Path(tempfile.mkdtemp(prefix=".pending-",dir=self.path))
        try:
            p=temp/"events.parquet";self.con.execute("DELETE FROM events")
            self.con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?)",rows)
            # Quote a locally generated filesystem path; no HTTP-supplied SQL.
            filename=str(p).replace("'","''")
            self.con.execute("COPY (SELECT * FROM events ORDER BY seq) TO '"+filename+"' (FORMAT PARQUET, COMPRESSION ZSTD)")
            size=p.stat().st_size
            if size>MAX_CHUNK_BYTES or self.bytes+size>MAX_CAPTURE_BYTES:raise ValueError("Capture byte budget")
            flush_file(p)
            m={"schema":1,"session":self.session,"source":ident[0],"symbol":ident[1],"first":self.last+1,"last":expected,
               "rows":len(rows),"bytes":size,"sha256":sha(p),"logical_sha256":hashlib.sha256(b"\n".join(r[6].encode() for r in rows)).hexdigest()}
            f=temp/"manifest.json";f.write_bytes(canonical(m));flush_file(f);fsync_dir(temp)
            dest=self.path/f"{self.last+1:020d}"
            if dest.exists():raise ValueError("Immutable chunk collision")
            os.rename(temp,dest);fsync_dir(self.path)
            self.last=expected;self.identity=ident;self.bytes+=size;self.chunks+=1;self.logical_bytes+=logical
            return m
        finally:
            if temp.exists():shutil.rmtree(temp)

def verify(path):
    path=Path(path)
    if path.is_symlink() or not path.is_dir():raise ValueError("Unsafe session path")
    dirs=sorted(path.iterdir())
    if not dirs or len(dirs)>MAX_CHUNKS or any(x.is_symlink() or not re.fullmatch(r"[0-9]{20}",x.name) or not x.is_dir() for x in dirs):
        raise ValueError("Uncommitted or invalid chunk directory")
    events=[];manifests=[];total=0;logical=0
    con=db()
    try:
        for d in dirs:
            f=d/"manifest.json";p=d/"events.parquet"
            if f.is_symlink() or p.is_symlink() or f.stat().st_size>4096:raise ValueError("Unsafe chunk files")
            m=json.loads(f.read_bytes());size=p.stat().st_size;total+=size
            if size>MAX_CHUNK_BYTES or total>MAX_CAPTURE_BYTES or m["bytes"]!=size or sha(p)!=m["sha256"]:raise ValueError("Parquet integrity failure")
            if not 1<=m["rows"]<=MAX_ROWS or m["session"]!=path.name or m["first"]!=len(events)+1 or d.name!=f'{m["first"]:020d}':raise ValueError("Manifest identity failure")
            rows=con.execute("SELECT seq,source,symbol,kind,event_ns,recv_ns,envelope FROM read_parquet(?) ORDER BY seq LIMIT 1025",[str(p)]).fetchall()
            if len(rows)!=m["rows"] or hashlib.sha256(b"\n".join(r[6].encode() for r in rows)).hexdigest()!=m["logical_sha256"]:raise ValueError("Logical integrity failure")
            for r in rows:
                logical+=len(r[6].encode())
                if len(events)>=MAX_EVENTS or logical>MAX_LOGICAL or len(r[6].encode())>MAX_EVENT_BYTES:raise ValueError("Logical archive budget")
                e=check(json.loads(r[6]))
                if tuple(e[k] for k in ("seq","source","symbol","kind","event_ns","recv_ns"))!=r[:6] or e["seq"]!=len(events)+1 or e["session"]!=m["session"] or (e["source"],e["symbol"])!=(m["source"],m["symbol"]):raise ValueError("Column/envelope mismatch")
                if events and ((e["source"],e["symbol"])!=(events[0]["source"],events[0]["symbol"]) or e["recv_ns"]<events[-1]["recv_ns"]):raise ValueError("Capture identity or clock mismatch")
                events.append(e)
            if m["last"]!=len(events):raise ValueError("Manifest range failure")
            manifests.append(m)
    finally:con.close()
    return events,manifests
