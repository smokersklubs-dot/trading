"""Capture, verify and summarize bounded sessions. No order execution."""
import hashlib,json,os,time,tempfile,shutil
from collections import Counter
from decimal import Decimal
from pathlib import Path
from .events import Envelope,NS,canonical,normalize,SYMBOLS
from .book import Book,crc
from .bars import aggregate,INTERVALS
from .store import Writer,verify,fsync_dir,flush_file,safe_root,MAX_ROWS

MAX_EVENTS=50000
MAX_LOGICAL=64*1024*1024
MAX_ROOT_BYTES=2*1024**3
MAX_SESSIONS=64

class Capture:
    def __init__(self,root,source,symbol,clock=time.time_ns):
        self.root=safe_root(root);self.env=Envelope(source,symbol);self.clock=clock
        self.book=Book();self.pending=[];self.last_flush=time.monotonic();self.total=0;self.logical_bytes=0
        self.started=False;self.finished=False;self.seen=set();self.last_trade=None;self.last_recv=-1
        self.writer=Writer(self.root,self.env.session)
    def accept(self,events,terminal=False):
        if self.finished:raise ValueError("Capture closed")
        if self.total+len(events)>MAX_EVENTS-(0 if terminal else 1):raise ValueError("Event budget exhausted")
        size=sum(len(canonical(e)) for e in events)
        if self.logical_bytes+size>MAX_LOGICAL-(0 if terminal else 1024):raise ValueError("Logical data budget exhausted")
        for e in events:
            if e["recv_ns"]<self.last_recv:raise ValueError("Observation clock moved backwards")
            self.last_recv=e["recv_ns"]
            if e["event_ns"] is not None and not 0<=e["recv_ns"]-e["event_ns"]<=10*NS:raise ValueError("Clock skew or stale event")
            if e["kind"]=="trade":
                tid=e["payload"]["trade_id"]
                if tid in self.seen or (self.last_trade is not None and tid<=self.last_trade):raise ValueError("Duplicate or reordered trade ID")
                self.seen.add(tid);self.last_trade=tid
            self.book.apply(e)
        # Entire provider batch validated before publication.
        self.pending.extend(events);self.total+=len(events);self.logical_bytes+=size
        while len(self.pending)>=MAX_ROWS:
            self.writer.append(self.pending[:MAX_ROWS]);del self.pending[:MAX_ROWS]
        if time.monotonic()-self.last_flush>=5:self.flush()
    def flush(self):
        if self.pending:self.writer.append(self.pending);self.pending=[]
        self.last_flush=time.monotonic()
    def start(self,t):
        self.accept([self.env.make("start",t,{"reason":"connected"})]);self.started=True
    def message(self,msg,t):
        checkpoint=self.env.seq
        try:
            rows=normalize(msg,self.env,t)
            self.accept(rows)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
            # Do not attempt to continue a partially validated provider batch.
            if self.total==checkpoint:self.env.seq=checkpoint
            raise
    def finish(self,reason,t):
        if not self.finished:
            kind="end" if reason=="completed" else "gap"
            # For clock rollback, maintain ordering and label gap, not fictitious venue time.
            t=max(t,self.last_recv)
            self.accept([self.env.make(kind,t,{"reason":reason})],terminal=True)
            self.flush();self.finished=True
    def close(self):self.writer.close()

def percentile(values,p):
    if not values:return None
    s=sorted(values)
    return round(s[max(0,(len(s)*p+99)//100-1)],3)

def summarize(path):
    events,manifests=verify(path)
    first,last=events[0],events[-1];book=Book();invalid=0;last_book=None
    for e in events:
        try:book.apply(e)
        except ValueError:invalid+=1
        if book.valid and e["kind"].startswith("book_"):
            last_book={"bids":book.levels("bids"),"asks":book.levels("asks"),"observed_ns":str(e["recv_ns"])}
    counts=Counter(e["kind"] for e in events)
    clean=first["kind"]=="start" and last["kind"]=="end" and counts["start"]==counts["end"]==1 and not counts["gap"] and invalid==0 and book.verified>0
    bars={}
    if clean:
        try:bars=aggregate(events)
        except ValueError:clean=False
    delays=[(e["recv_ns"]-e["event_ns"])/1e6 for e in events if e["event_ns"] is not None and e["recv_ns"]>=e["event_ns"]]
    return {"schema":1,"source":first["source"],"symbol":first["symbol"],"session":first["session"],
        "capture_state":"closed_observed_window" if clean else "incomplete_or_gap",
        "live_connected":False,"live_orders":False,"verified_files":len(manifests),
        "events":len(events),"trades":counts["trade"],"book_updates":counts["book_snapshot"]+counts["book_update"],
        "checksums_ok":book.verified,"checksum_or_book_errors":invalid,"gaps":counts["gap"],
        "stored_bytes":sum(m["bytes"] for m in manifests),"observed_delay_p50_ms":percentile(delays,50),
        "observed_delay_p95_ms":percentile(delays,95),"observed_delay_samples":len(delays),
        "first_recv_ns":str(first["recv_ns"]),"last_recv_ns":str(last["recv_ns"]),
        "last_book":last_book,"bar_counts":{str(k):len(bars.get(str(k),[])) for k in INTERVALS},
        "recent_bars":{k:[{**x,"start_ns":str(x["start_ns"])} for x in v[-12:]] for k,v in bars.items()},
        "note":"Archived capture only; local sequence is not an exchange completeness proof. Observed delay includes clock offset. Empty windows omitted."}

def publish(root,report):
    root=safe_root(root)
    dest=root/("status-"+report["symbol"].replace("/","-")+".json")
    fd,name=tempfile.mkstemp(prefix=".status-",dir=root)
    try:
        with os.fdopen(fd,"wb") as f:
            # Summary is intended for the existing local read-only terminal mount.
            # Raw session directories remain mode 0700.
            os.fchmod(f.fileno(),0o644);f.write(canonical(report));f.flush();os.fsync(f.fileno())
        os.replace(name,dest);fsync_dir(root)
    finally:
        if os.path.exists(name):os.unlink(name)

def check_root_budget(root):
    root=safe_root(root)
    sessions=[p for p in root.iterdir() if p.is_dir()]
    if len(sessions)>=MAX_SESSIONS:raise ValueError("Archive session quota; review retention")
    total=0
    for p in root.rglob("*"):
        if p.is_symlink():raise ValueError("Archive symlink forbidden")
        if p.is_file():total+=p.stat().st_size
        if total>=MAX_ROOT_BYTES-512*1024**2:raise ValueError("Archive quota reserve reached")
    return root

def demo(root,symbol):
    root=check_root_budget(root)
    cap=Capture(root,"synthetic_fixture",symbol)
    # Fictional event times, not current prices. 180 observed seconds, 2 trades per second.
    start=1_700_000_040*NS
    scale=100 if symbol=="BTC/USD" else 10
    try:
        cap.start(start)
        for i in range(180):
            t=start+i*NS
            p=Decimal(scale)+Decimal(i%20)/100
            bid=format(p-Decimal(".01"),"f");ask=format(p+Decimal(".01"),"f")
            bids=[[bid,"1.00000000"]];asks=[[ask,"1.20000000"]]
            if i==0:
                kind="book_snapshot";changes={"bids":bids,"asks":asks}
            else:
                kind="book_update";changes={"bids":[[old_bid,"0"],*bids],"asks":[[old_ask,"0"],*asks]}
            old_bid,old_ask=bid,ask
            cap.accept([cap.env.make(kind,t+1_000_000,{**changes,"checksum":crc(asks,bids)},t)])
            for j in range(2):
                at=t+(j+1)*200_000_000
                cap.accept([cap.env.make("trade",at+3_000_000,{"trade_id":i*2+j,"price":format(p+Decimal(j)/100,"f"),
                  "qty":"0.01000000","side":"buy" if j==0 else "sell"},at)])
        cap.finish("completed",start+180*NS)
    finally:cap.close()
    r=summarize(cap.writer.path);publish(root,r);return r
