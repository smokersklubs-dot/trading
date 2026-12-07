"""Durable paced synthetic paper runner: atomic cursor, wallet and ledger."""
import json,sqlite3,os,time,fcntl,signal,tempfile
from pathlib import Path
from decimal import Decimal as D,localcontext
from market_v8.events import canonical
from market_v8.store import safe_root,verify,MAX_ROWS,fsync_dir
from market_v9.journal import digest
from market_v11.fixtures import scenario
from market_v13.engine import Replay
from quant_studio.multi_bot_v12 import reserved,exposure,marked
from .archive import Archive
from .stream import ENGINE,SYMBOL,PROFILE,Signals,process,pack,unpack,freeze

def atomic(path,obj):
    path=Path(path);fd,name=tempfile.mkstemp(prefix=".status-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),0o644);f.write(canonical(obj));f.flush();os.fsync(f.fileno())
        os.replace(name,path);fsync_dir(path.parent)
    finally:
        if os.path.exists(name):os.unlink(name)

def checkpoint_hash(sid,manifest,cursor,revision,status,wallet):
    return digest({"session":sid,"manifest":manifest,"engine":ENGINE,"cursor":cursor,
        "revision":revision,"status":status,"wallet":wallet})

class Runner:
    def __init__(self,root):
        self.root=safe_root(root);self.root.chmod(0o700);self.lock=None;self.db=None;self.poisoned=False
        try:
            fd=os.open(self.root/".runner.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
            self.lock=os.fdopen(fd,"w");fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            p=self.root/"paper.sqlite"
            if p.is_symlink():raise ValueError("Unsafe checkpoint")
            self.db=sqlite3.connect(p,timeout=10)
            self.db.execute("PRAGMA journal_mode=WAL");self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA max_page_count=65536")
            self.db.executescript("""CREATE TABLE IF NOT EXISTS checkpoint(
              id INTEGER PRIMARY KEY CHECK(id=1), session TEXT NOT NULL, manifest TEXT NOT NULL,
              engine TEXT NOT NULL, cursor INTEGER NOT NULL, revision INTEGER NOT NULL,
              status TEXT NOT NULL, wallet TEXT NOT NULL, wallet_hash TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS ledger(revision INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                event TEXT NOT NULL, PRIMARY KEY(revision,ordinal));""")
            self.db.commit()
            query="SELECT session,manifest,engine,cursor,revision,status,wallet,wallet_hash FROM checkpoint WHERE id=1"
            row=self.db.execute(query).fetchone()
            if row is None:
                self.initialize();row=self.db.execute(query).fetchone()
            sid,h,engine,self.cursor,self.revision,self.status,wallet,wh=row
            w=json.loads(wallet)
            if engine!=ENGINE or checkpoint_hash(sid,h,self.cursor,self.revision,self.status,w)!=wh:
                raise ValueError("Checkpoint version or hash mismatch")
            self.sid,self.manifest=sid,h
            self.events,manifests=verify(self.root/"archive"/"parquet"/sid)
            if digest(manifests)!=h or any(e["source"]!="synthetic_fixture" or e["symbol"]!=SYMBOL for e in self.events):
                raise ValueError("Archive identity mismatch")
            if not 0<=self.cursor<=len(self.events) or self.status not in ("ready","running","completed","fault"):
                raise ValueError("Invalid checkpoint")
            if (self.status=="completed")!=(self.cursor==len(self.events)):raise ValueError("Terminal checkpoint mismatch")
            self.signals=self.rebuild(self.cursor)
            self.r=unpack(w)
            with localcontext() as ctx:
                ctx.prec=50;self.r.account()
            if self.r.rows:raise ValueError("Checkpoint violates risk/accounting invariants")
        except Exception:
            self.close();raise
    def rebuild(self,cursor):
        signals=Signals()
        with localcontext() as ctx:
            ctx.prec=50
            for e in self.events[:cursor]:signals.consume(e)
        return signals
    def initialize(self):
        archive=self.root/"archive"
        if archive.exists():raise ValueError("Incomplete initialization: review archive before retry")
        a=Archive(archive)
        try:
            events=scenario(SYMBOL);sid=events[0]["session"]
            for i in range(0,len(events),MAX_ROWS):
                a.append(events[i:i+MAX_ROWS]);a.flush(sid)
            h=a.export(sid)["manifest_sha256"]
        finally:a.close()
        w=pack(Replay([SYMBOL],PROFILE))
        wh=checkpoint_hash(sid,h,0,0,"ready",w)
        with self.db:self.db.execute("INSERT INTO checkpoint VALUES (1,?,?,?,?,?,?,?,?)",(sid,h,ENGINE,0,0,"ready",canonical(w).decode(),wh))
        fsync_dir(self.root)
    def commit(self,cursor,status):
        w=pack(self.r);rev=self.revision+1
        wh=checkpoint_hash(self.sid,self.manifest,cursor,rev,status,w)
        with self.db:
            row=self.db.execute("SELECT revision FROM checkpoint WHERE id=1").fetchone()
            if row[0]!=self.revision:raise ValueError("Checkpoint revision changed")
            self.db.executemany("INSERT INTO ledger VALUES (?,?,?)",[(rev,i,canonical(e).decode()) for i,e in enumerate(self.r.rows)])
            self.db.execute("UPDATE checkpoint SET cursor=?,revision=?,status=?,wallet=?,wallet_hash=? WHERE id=1",
                (cursor,rev,status,canonical(w).decode(),wh))
        self.cursor,self.revision,self.status=cursor,rev,status
        self.r.rows.clear();self.r.curve.clear()
    def advance(self,limit):
        if self.poisoned:raise RuntimeError("Checkpoint write failed; close and reopen before retry")
        if self.status in ("completed","fault"):return
        if type(limit) is not int or not 1<=limit<=1024:raise ValueError("Invalid batch")
        start=self.cursor;prior=json.loads(canonical(pack(self.r)));end=min(start+limit,len(self.events))
        try:
            for e in self.events[start:end]:process(self.r,self.signals,e)
        except (ValueError,TypeError,KeyError,ArithmeticError):
            self.r=unpack(prior);freeze(self.r,"invalid_observation")
            try:self.commit(start,"fault")
            except Exception:
                self.poisoned=True;raise
            self.signals=self.rebuild(start);return
        try:self.commit(end,"completed" if end==len(self.events) else "running")
        except Exception:
            self.poisoned=True;raise
    def report(self):
        with localcontext() as ctx:
            ctx.prec=50;s=self.r.s
            bs=[{k:b[k] for k in ("id","strategy","symbol","qty","reserved","pending","fees","realized","signals","entries","closed","refusals","unresolved")}|{"marked":str(marked(s,b))} for b in self.r.bots]
            events=[json.loads(row[0]) for row in self.db.execute("SELECT event FROM ledger ORDER BY revision DESC,ordinal DESC LIMIT 30")]
            return {"schema":1,"engine":ENGINE,"mode":"paced_synthetic_replay","source":"synthetic_fixture",
                "session":self.sid,"manifest_sha256":self.manifest,"cursor":self.cursor,"total":len(self.events),
                "revision":self.revision,"status":self.status,"published_ns":str(time.time_ns()),"live_orders":False,
                "live_connected":False,"execution_allowed":False,"provider_authorized":False,
                "cash":s["cash"],"equity":s["equity"],"reserved":str(reserved(s)),"free_cash":str(D(s["cash"])-reserved(s)),
                "marked_exposure":str(exposure(s)),"max_drawdown_pct":s["max_drawdown_pct"],"global_halt":s["global_halt"],
                "global_reason":s["global_reason"],"counts":dict(self.r.stats),"bots":bs,"recent":events,
                "context":self.signals.context(),"virtual_time_ns":str(self.events[self.cursor-1]["recv_ns"]) if self.cursor else None,
                "note":"Archived synthetic events, not current prices. Restart resumes only this verified fictional archive. Observed delay includes source clock offset; not measured venue RTT."}
    def close(self):
        if self.db is not None:self.db.close();self.db=None
        if self.lock is not None:self.lock.close();self.lock=None

def serve(root,reports,pace_ms=100,warmup_batch=512,paced_batch=2,max_batches=None,stay=True):
    if not 10<=pace_ms<=1000 or not 1<=warmup_batch<=1024 or not 1<=paced_batch<=64:raise ValueError("Pacing bounds")
    if max_batches is not None and not 1<=max_batches<=100000:raise ValueError("Batch limit")
    reports=Path(reports);reports.mkdir(parents=True,exist_ok=True)
    if reports.is_symlink():raise ValueError("Unsafe report directory")
    stop=False
    def handler(*args):
        nonlocal stop;stop=True
    previous={sig:signal.signal(sig,handler) for sig in (signal.SIGTERM,signal.SIGINT)}
    r=None
    try:
        r=Runner(root);n=0
        while not stop:
            atomic(reports/"latest.json",r.report())
            if r.status in ("fault","completed"):
                if not stay:break
                time.sleep(1);continue
            if max_batches is not None and n>=max_batches:break
            r.advance(paced_batch if r.signals.ready else warmup_batch);n+=1
            if r.signals.ready:time.sleep(pace_ms/1000)
        atomic(reports/"latest.json",r.report())
        return r.report()
    finally:
        if r:r.close()
        for sig,old in previous.items():signal.signal(sig,old)
