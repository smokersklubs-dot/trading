"""Read-only incremental catalog -> persistent paper checkpoint.
Synthetic-only acceptance; no external source promotion, network, or orders.
The writer and consumer can operate concurrently on a local POSIX filesystem.
"""
import json,sqlite3,os,fcntl,hashlib
from pathlib import Path
from decimal import Decimal as D, localcontext
from market_v8.events import canonical
from market_v8.store import db,safe_root
from market_v9.journal import digest
from market_v9.scanner import Scanner
from market_v13.engine import Replay
from market_v15.stream import Signals,process,pack,unpack,freeze,PROFILE
from quant_studio.multi_bot_v12 import reserved,exposure
from .segments import Epoch,ZERO,MAX_EVENTS

ENGINE="v16-segment-tail-pilot-1"

class Reader:
    def __init__(self,root):
        self.root=Path(root)
        self.dir=self.root/"segments";p=self.root/"epoch.sqlite"
        if self.root.is_symlink() or self.dir.is_symlink() or p.is_symlink() or not p.is_file():raise ValueError("Unsafe epoch catalog")
        self.sql=self.con=None
        try:
            self.sql=sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)
            self.sql.execute("PRAGMA query_only=ON")
            self.con=db()
        except Exception:self.close();raise
    def meta(self):return Epoch.meta(self)
    def next(self,cursor,chain):
        # A committed manifest is visible only after the writer fsyncs and renames its files.
        self.sql.execute("BEGIN")
        try:
            m=self.meta()
            if not m or m["source"]!="synthetic_fixture" or m["symbol"]!="BTC/USD":raise ValueError("Synthetic BTC source required")
            if not 0<=cursor<=m["published"]<=m["accepted"]<=MAX_EVENTS:raise ValueError("Invalid catalog cursor")
            row=self.sql.execute("SELECT manifest FROM segments WHERE first=?",(cursor+1,)).fetchone()
        finally:self.sql.rollback()
        if cursor==m["published"]:
            if row or chain!=m["chain"]:raise ValueError("Catalog head mismatch")
            return m,None,[]
        if not row:raise ValueError("Missing committed segment")
        expected=json.loads(row[0])
        if expected["first"]!=cursor+1 or expected["last"]>m["published"] or expected["previous_manifest"]!=chain or any(expected[k]!=m[k] for k in ("session","source","symbol")):
            raise ValueError("Segment chain or identity mismatch")
        manifest,raw=Epoch.read_segment(self,self.dir/f'{cursor+1:020d}',expected)
        return m,manifest,[json.loads(v) for v in raw]
    def close(self):
        if self.con is not None:self.con.close();self.con=None
        if self.sql is not None:self.sql.close();self.sql=None

def fresh_signals():
    s=Signals();s.scanner=Scanner(max_events=MAX_EVENTS);return s

class Consumer:
    def __init__(self,archive,state):
        a=Path(archive).resolve();s=Path(state).resolve()
        if a==s or a.is_relative_to(s) or s.is_relative_to(a):raise ValueError("Separate private consumer state required")
        self.reader=self.lock=self.sql=None;self.poisoned=False
        try:
            self.reader=Reader(archive);m=self.reader.meta()
            if not m or m["source"]!="synthetic_fixture" or m["symbol"]!="BTC/USD":raise ValueError("External input not approved")
            self.session=m["session"];root=safe_root(state);root.chmod(0o700)
            self.lock=os.fdopen(os.open(root/".consumer.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600),"w")
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            p=root/"paper.sqlite"
            if p.is_symlink():raise ValueError("Unsafe checkpoint")
            self.sql=sqlite3.connect(p,timeout=10)
            self.sql.execute("PRAGMA journal_mode=WAL");self.sql.execute("PRAGMA synchronous=FULL")
            self.sql.execute("PRAGMA max_page_count=65536")
            self.sql.executescript("""CREATE TABLE IF NOT EXISTS checkpoint(
              id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, sha TEXT NOT NULL);
              CREATE TABLE IF NOT EXISTS ledger(revision INTEGER,ordinal INTEGER,event TEXT,PRIMARY KEY(revision,ordinal));""")
            self.sql.commit()
            row=self.sql.execute("SELECT body,sha FROM checkpoint WHERE id=1").fetchone()
            if row is None:
                self.cursor=0;self.chain=ZERO;self.revision=0;self.status="running";self.r=Replay(["BTC/USD"],PROFILE)
                self.signals=fresh_signals()
                body=self.body(0,ZERO,0,"running")
                with self.sql:self.sql.execute("INSERT INTO checkpoint VALUES (1,?,?)",(canonical(body).decode(),digest(body)))
            else:
                body=json.loads(row[0])
                if digest(body)!=row[1] or body["engine"]!=ENGINE or body["session"]!=self.session or body["status"] not in ("running","completed","fault"):
                    raise ValueError("Checkpoint identity or hash")
                self.cursor=body["cursor"];self.chain=body["chain"];self.revision=body["revision"];self.status=body["status"]
                self.r=unpack(body["wallet"])
                self.signals=self.rebuild()
                with localcontext() as ctx:
                    ctx.prec=50;self.r.account()
                if self.r.rows:raise ValueError("Checkpoint risk/accounting mismatch")
        except Exception:self.close();raise
    def rebuild(self):
        s=fresh_signals();cursor=0;chain=ZERO
        with localcontext() as ctx:
            ctx.prec=50
            while cursor<self.cursor:
                m,manifest,rows=self.reader.next(cursor,chain)
                if manifest is None or manifest["last"]>self.cursor:raise ValueError("Checkpoint prefix unavailable")
                for e in rows:s.consume(e)
                cursor=manifest["last"];chain=digest(manifest)
        if chain!=self.chain:raise ValueError("Checkpoint chain mismatch")
        return s
    def body(self,cursor,chain,revision,status):
        return {"engine":ENGINE,"session":self.session,"cursor":cursor,"chain":chain,"revision":revision,"status":status,"wallet":pack(self.r)}
    def commit(self,cursor,chain,status):
        revision=self.revision+1;body=self.body(cursor,chain,revision,status)
        try:
            with self.sql:
                self.sql.executemany("INSERT INTO ledger VALUES (?,?,?)",[(revision,i,canonical(e).decode()) for i,e in enumerate(self.r.rows)])
                self.sql.execute("UPDATE checkpoint SET body=?,sha=? WHERE id=1",(canonical(body).decode(),digest(body)))
        except Exception:self.poisoned=True;raise
        self.cursor,self.chain,self.revision,self.status=cursor,chain,revision,status
        self.r.rows.clear();self.r.curve.clear()
        if len(self.r.latencies)>100:del self.r.latencies[:-100]
    def step(self):
        if self.poisoned:raise RuntimeError("Checkpoint failed; close and reopen")
        if self.status!="running":return False
        prior=json.loads(canonical(pack(self.r)))
        try:
            m,manifest,events=self.reader.next(self.cursor,self.chain)
            if m["session"]!=self.session or m["phase"]=="interrupted":raise ValueError("Interrupted epoch")
            if manifest is None:return False
            for e in events:process(self.r,self.signals,e)
            status="running"
            if events[-1]["kind"]=="end":
                if m["phase"]!="closed" or m["accepted"]!=manifest["last"] or not self.signals.scanner.clean_end:raise ValueError("Unsealed terminal event")
                status="completed"
        except (ValueError,TypeError,KeyError,ArithmeticError):
            self.r=unpack(prior);freeze(self.r,"segment_input_fault")
            self.commit(self.cursor,self.chain,"fault")
            self.signals=self.rebuild();return False
        self.commit(manifest["last"],digest(manifest),status)
        return True
    def report(self):
        ledger=hashlib.sha256();n=0
        for row in self.sql.execute("SELECT event FROM ledger ORDER BY revision,ordinal"):
            ledger.update(row[0].encode()+b"\n");n+=1
        with localcontext() as ctx:
            ctx.prec=50
            return {"engine":ENGINE,"source":"synthetic_fixture","session":self.session,"cursor":self.cursor,
                "chain":self.chain,"revision":self.revision,"status":self.status,"warmup_ready":self.signals.ready,
                "equity":self.r.s["equity"],"reserved":str(reserved(self.r.s)),"exposure":str(exposure(self.r.s)),
                "computed_signals":self.r.stats["strategy_signal"],"buy_fills":self.r.stats["buy_fill"],"sell_fills":self.r.stats["sell_fill"],
                "journal_rows":n,"ledger_sha256":ledger.hexdigest(),"live_orders":False,"live_connected":False,
                "note":"Synthetic committed-segment consumer. No real market clock/watchdog, not deployed."}
    def close(self):
        if self.sql is not None:self.sql.close();self.sql=None
        if self.lock is not None:self.lock.close();self.lock=None
        if self.reader is not None:self.reader.close();self.reader=None
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
