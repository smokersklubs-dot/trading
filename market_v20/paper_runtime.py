"""REFERENCE IMPLEMENTATION (BUG-009): the single paper runtime is `trader/`; its quote
execution (fill_model="quote") was merged from paper_stream. Kept as a tested reference.

Persistent, deterministic V20 paper replay; no network, broker or order credentials.

One SQLite transaction per aligned completed historical bar. This new engine
does not modify V15/V16 synthetic source fences. It is not a wall-clock feed.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import sqlite3
from decimal import Decimal as D, ROUND_DOWN, localcontext
from pathlib import Path
from market_v18.alpha import digest
from .rules import catalog, flags, NAMES, WARMUP
from .data import INTERVALS, load, valid_review, MAX_ROWS
from .__main__ import private

ENGINE="v20-persistent-paper-1"
SYMBOLS=("BTC","ETH")
DAY=86400
INITIAL=D("10000")
Q=D("0.00000001")
FENCES={"live_orders":False,"live_connected":False,"promotion_allowed":False,
        "real_capital_eur":0,"independent_review_completed":False}
RULES={x["id"]:x for x in catalog()}
# Fixed conservative experimental limits; no runtime configuration by AI.
LIMITS={"slot_entry_eur":"500","max_exposure_fraction":"0.60",
        "max_symbol_fraction":"0.30","drawdown_halt_fraction":"0.10",
        "daily_loss_halt_fraction":"0.03","consecutive_loss_quarantine":3}
MAX_EVENTS=50000

def dec(v): return D(str(v))
def fmt(v): return format(v,"f")
def floor(v): return v.quantize(Q,rounding=ROUND_DOWN)
def utc_day(ts): return dt.datetime.fromtimestamp(ts,dt.timezone.utc).date().isoformat()
def canonical(v): return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False)

def config(selection,interval,cost,source,source_records=None):
    if not isinstance(selection,dict) or not 1<=len(selection)<=10:
        raise ValueError("Select 1–10 fixed policies")
    if any(not isinstance(k,str) or not isinstance(v,str) or v not in RULES or RULES[v]["bot"]!=k for k,v in selection.items()):
        raise ValueError("One registered policy per research group")
    if type(interval) is not int or interval not in INTERVALS:
        raise ValueError("Interval")
    if not isinstance(cost,(tuple,list)) or len(cost)!=2 or any(type(x) is not int or not 0<=x<=200 for x in cost):
        raise ValueError("Explicit fee and slippage bps")
    if source=="synthetic_fixture":
        if source_records is not None: raise ValueError("Synthetic identity")
    elif source=="operator_reviewed_local_replay":
        if not isinstance(source_records,dict) or set(source_records)!=set(SYMBOLS): raise ValueError("Source records")
        for s in SYMBOLS: valid_review(source_records[s],s,interval)
        if source_records["BTC"]["venue"]!=source_records["ETH"]["venue"]: raise ValueError("Same venue")
        # No claim of independent rights verification or strategy qualification.
        if any(m["source"]=="synthetic_fixture" for m in source_records.values()): raise ValueError("Mixed source")
    else: raise ValueError("External live source prohibited")
    return {"engine":ENGINE,"selection":dict(sorted(selection.items())),"interval_min":interval,
            "cost_bps_per_side":list(cost),"source":source,"source_records":source_records,
            "limits":dict(LIMITS),"initial_eur":"10000",**FENCES}

def validate_config(c):
    if not isinstance(c,dict): raise ValueError("Config")
    expected=config(c["selection"],c["interval_min"],c["cost_bps_per_side"],c["source"],c["source_records"])
    if digest(c)!=digest(expected): raise ValueError("Config mismatch")
    return expected

def series_hash(series,step):
    if not isinstance(series,dict) or set(series)!=set(SYMBOLS): raise ValueError("Asset scope")
    n=len(series["BTC"])
    if not WARMUP<n<=MAX_ROWS or len(series["ETH"])!=n: raise ValueError("Aligned row budget")
    h=hashlib.sha256()
    previous=None
    for i in range(n):
        ts=series["BTC"][i][0]
        if type(ts) is not int or ts<0 or ts>4102444800 or ts%step or (previous is not None and ts!=previous+step):
            raise ValueError("Gap or invalid timestamp")
        previous=ts
        for s in SYMBOLS:
            row=series[s][i]
            if len(row)!=6 or row[0]!=ts or type(row[0]) is not int: raise ValueError("Alignment")
            if any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e12 for x in row[1:]):
                raise ValueError("Invalid bar")
            _,o,hi,lo,cl,v=row
            if not 1e-8<=lo<=min(o,cl)<=max(o,cl)<=hi or v<=0: raise ValueError("OHLCV")
            h.update(canonical([s,list(row)]).encode()+b"\n")
    return h.hexdigest()

def initial(c):
    return {"cursor":WARMUP,"cash":fmt(INITIAL),"peak":fmt(INITIAL),
            "equity":fmt(INITIAL),"realized":"0","fees":"0","slippage":"0",
            "positions":{},"marks":{},"halted":False,"halt_reason":None,
            "day":None,"day_start_equity":fmt(INITIAL),"day_start_fees":"0",
            "day_start_realized":"0","daily_loss_halted":False,"max_drawdown":"0",
            "orders":0,"bots":{b:{"loss_streak":0,"quarantined":False,
             "realized":"0","fees":"0","orders":0,"closed":0} for b in c["selection"]}}

def value(s,marks):
    return dec(s["cash"])+sum((dec(p["qty"])*marks[p["symbol"]] for p in s["positions"].values()),D(0))

def exposures(s,marks):
    v={x:D(0) for x in SYMBOLS}
    for p in s["positions"].values(): v[p["symbol"]]+=dec(p["qty"])*marks[p["symbol"]]
    return v

def risk(s,eq):
    peak=max(dec(s["peak"]),eq)
    dd=1-eq/peak
    s["peak"]=fmt(peak);s["max_drawdown"]=fmt(max(dec(s["max_drawdown"]),dd))
    if dd>=dec(LIMITS["drawdown_halt_fraction"]):
        s["halted"]=True;s["halt_reason"]="drawdown"
    if eq<=dec(s["day_start_equity"])*(1-dec(LIMITS["daily_loss_halt_fraction"])):
        s["daily_loss_halted"]=True
    return dd

def signal(rows,i,ident):
    item=RULES[ident];n=item["window_bars"]
    return flags(rows[i-n-1:i],n)[NAMES.index(item["rule"])]

def advance(c,series,s):
    """Pure state transition; caller commits it and events atomically."""
    i=s["cursor"];ts=series["BTC"][i][0]
    op={a:dec(series[a][i][1]) for a in SYMBOLS}
    close={a:dec(series[a][i][4]) for a in SYMBOLS}
    fee,slip=(D(x)/10000 for x in c["cost_bps_per_side"])
    day=utc_day(ts)
    events=[]
    def emit(kind,**data): events.append({"kind":kind,"bar_index":i,"bar_open_utc":ts,**data})
    def add(s_,k,x): s_[k]=fmt(dec(s_[k])+x)
    if s["day"]!=day:
        s["day"]=day;s["day_start_equity"]=s["equity"];s["day_start_fees"]=s["fees"]
        s["day_start_realized"]=s["realized"];s["daily_loss_halted"]=False
    eq=value(s,op);risk(s,eq)
    slots=[(b,a,f"{b}:{a}",ident) for b,ident in c["selection"].items() for a in SYMBOLS]
    # Only past closed observations are available at the open.
    wishes={}
    for b,a,k,ident in slots:
        held=k in s["positions"]
        bits=signal(series[a],i,ident)
        desired=bool(bits & (2 if held else 1))
        stop=s["halted"] or s["daily_loss_halted"] or s["bots"][b]["quarantined"]
        wishes[k]=desired and not stop
        emit("decision",bot=b,symbol=a,policy=ident,signal_bits=bits,
             input_last_bar_utc=series[a][i-1][0],held=held,
             intent=("hold" if wishes[k] else "sell") if held else ("buy" if wishes[k] else "abstain"),
             reason=("risk_or_quarantine" if stop else "registered_rule"),
             expected_net_return=None,forecast_status="not_calibrated")
    sold=set()
    for b,a,k,ident in slots:
        if k not in s["positions"] or (wishes[k] and not s["bots"][b]["quarantined"]): continue
        p=s["positions"].pop(k);q=dec(p["qty"]);fill=op[a]*(1-slip)
        notional=q*fill;f=notional*fee;net=notional-f
        pnl=net-dec(p["cost_basis"]);sl=q*(op[a]-fill)
        add(s,"cash",net);add(s,"fees",f);add(s,"slippage",sl);add(s,"realized",pnl)
        bot=s["bots"][b];add(bot,"fees",f);add(bot,"realized",pnl)
        bot["orders"]+=1;bot["closed"]+=1;s["orders"]+=1;sold.add(a)
        bot["loss_streak"]=bot["loss_streak"]+1 if pnl<0 else 0
        if bot["loss_streak"]>=LIMITS["consecutive_loss_quarantine"] and not bot["quarantined"]:
            bot["quarantined"]=True;emit("quarantine",bot=b,reason="consecutive_realized_losses")
        emit("paper_fill",bot=b,symbol=a,policy=ident,side="sell",qty=fmt(q),
             price=fmt(fill),reference_open=fmt(op[a]),fee_eur=fmt(f),slippage_eur=fmt(sl),
             cash_delta_eur=fmt(net),realized_pnl_eur=fmt(pnl))
    for b,a,k,ident in slots:
        if k in s["positions"] or not wishes[k]: continue
        eq=value(s,op);risk(s,eq)
        exp=exposures(s,op)
        budget=min(dec(LIMITS["slot_entry_eur"]),dec(s["cash"]),
                   max(D(0),eq*dec(LIMITS["max_exposure_fraction"])-sum(exp.values())),
                   max(D(0),eq*dec(LIMITS["max_symbol_fraction"])-exp[a]))
        reason=None
        if s["halted"] or s["daily_loss_halted"] or s["bots"][b]["quarantined"]: reason="risk_or_quarantine"
        elif a in sold: reason="symbol_exit_same_bar"
        elif budget<D("10"): reason="cash_or_exposure_cap"
        if reason:
            emit("refusal",bot=b,symbol=a,policy=ident,reason=reason);continue
        fill=op[a]*(1+slip);q=floor(budget/(fill*(1+fee)))
        if q<=0:
            emit("refusal",bot=b,symbol=a,policy=ident,reason="quantity_rounding");continue
        notional=q*fill;f=notional*fee;cost=notional+f;sl=q*(fill-op[a])
        # Include costs in post-fill equity for the prospective marked caps.
        post_eq=eq-cost+q*op[a]
        if sum(exp.values())+q*op[a]>post_eq*dec(LIMITS["max_exposure_fraction"]) or exp[a]+q*op[a]>post_eq*dec(LIMITS["max_symbol_fraction"]):
            emit("refusal",bot=b,symbol=a,policy=ident,reason="post_cost_exposure_cap");continue
        if cost>dec(s["cash"]): raise ValueError("Insufficient cash invariant")
        add(s,"cash",-cost);add(s,"fees",f);add(s,"slippage",sl)
        s["positions"][k]={"bot":b,"symbol":a,"policy":ident,"qty":fmt(q),"cost_basis":fmt(cost),"entry_bar":i}
        bot=s["bots"][b];add(bot,"fees",f);bot["orders"]+=1;s["orders"]+=1
        emit("paper_fill",bot=b,symbol=a,policy=ident,side="buy",qty=fmt(q),
             price=fmt(fill),reference_open=fmt(op[a]),fee_eur=fmt(f),slippage_eur=fmt(sl),
             cash_delta_eur=fmt(-cost),realized_pnl_eur="0")
    eq=value(s,close);dd=risk(s,eq)
    unrealized=sum((dec(p["qty"])*close[p["symbol"]]-dec(p["cost_basis"]) for p in s["positions"].values()),D(0))
    if dec(s["cash"])<0 or eq<=0 or abs(eq-INITIAL-dec(s["realized"])-unrealized)>D("0.00000001"):
        raise ValueError("Accounting invariant")
    s["marks"]={k:fmt(v) for k,v in close.items()};s["equity"]=fmt(eq);s["cursor"]=i+1
    # Close marks available only after this bar, not for the above decisions.
    emit("mark",equity_eur=fmt(eq),cash_eur=s["cash"],realized_eur=s["realized"],
         unrealized_eur=fmt(unrealized),drawdown=fmt(dd),halted=s["halted"],
         daily_loss_halted=s["daily_loss_halted"],fees_eur=s["fees"],
         day=day,day_pnl_eur=fmt(eq-dec(s["day_start_equity"])),
         day_fees_eur=fmt(dec(s["fees"])-dec(s["day_start_fees"])),
         day_realized_eur=fmt(dec(s["realized"])-dec(s["day_start_realized"])),
         bar_close_utc=ts+c["interval_min"]*60)
    return events

class Paper:
    def __init__(self,path,c,series):
        self.c=validate_config(c);self.series=series
        self.n=len(series["BTC"]);self.step=c["interval_min"]*60
        self.identity={"config":self.c,"series_sha256":series_hash(series,self.step),"bars":self.n}
        self.id=digest(self.identity)
        self.path=private(path)
        if not self.path.parent.is_dir(): raise ValueError("Existing private parent required")
        if not self.path.exists():
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        elif not self.path.is_file(): raise ValueError("SQLite path")
        if os.name=="posix" and self.path.stat().st_mode & 0o077: raise ValueError("Private SQLite permissions required")
        self.db=sqlite3.connect(self.path,timeout=5,isolation_level=None)
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("CREATE TABLE IF NOT EXISTS checkpoint (singleton INTEGER PRIMARY KEY CHECK(singleton=1), session TEXT NOT NULL, state TEXT NOT NULL, sha TEXT NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS events (bar INTEGER NOT NULL, ordinal INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(bar,ordinal))")
            self.db.execute("CREATE TABLE IF NOT EXISTS daily (day TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            row=self.db.execute("SELECT session FROM checkpoint").fetchone()
            if row is None:
                if self.db.execute("SELECT count(*) FROM events").fetchone()[0] or self.db.execute("SELECT count(*) FROM daily").fetchone()[0]: raise ValueError("Orphan journal")
                s=initial(c);self.db.execute("INSERT INTO checkpoint VALUES(1,?,?,?)",(self.id,canonical(s),digest(s)))
            else: self._state()
            self.db.commit()
        except BaseException:
            self.db.rollback();self.db.close();raise
    def _state(self):
        session,raw,sha=self.db.execute("SELECT session,state,sha FROM checkpoint WHERE singleton=1").fetchone()
        s=json.loads(raw)
        if session!=self.id or digest(s)!=sha: raise ValueError("Session or checkpoint mismatch")
        if type(s["cursor"]) is not int or not WARMUP<=s["cursor"]<=self.n:
            raise ValueError("Checkpoint cursor")
        last=self.db.execute("SELECT max(bar) FROM events").fetchone()[0]
        if last!=(s["cursor"]-1 if s["cursor"]>WARMUP else None): raise ValueError("Journal cursor mismatch")
        return s
    def tick(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            s=self._state()
            if s["cursor"]==self.n: self.db.commit();return False
            if self.db.execute("SELECT count(*) FROM events").fetchone()[0]>=MAX_EVENTS: raise ValueError("Pilot journal budget")
            with localcontext() as ctx:
                ctx.prec=50
                ev=advance(self.c,self.series,s)
            if self.db.execute("SELECT count(*) FROM events").fetchone()[0]+len(ev)>MAX_EVENTS: raise ValueError("Pilot journal budget")
            for j,e in enumerate(ev):
                self.db.execute("INSERT INTO events VALUES(?,?,?)",(e["bar_index"],j,canonical(e)))
            mark=ev[-1]
            self.db.execute("INSERT INTO daily VALUES(?,?) ON CONFLICT(day) DO UPDATE SET payload=excluded.payload",(mark["day"],canonical(mark)))
            self.db.execute("UPDATE checkpoint SET state=?,sha=? WHERE singleton=1",(canonical(s),digest(s)))
            self.db.commit();return True
        except BaseException: self.db.rollback();raise
    def run(self,steps):
        if type(steps) is not int or not 1<=steps<=5000: raise ValueError("Step budget")
        for _ in range(steps):
            if not self.tick(): break
        return self.report()
    def report(self):
        self.db.execute("BEGIN")
        try:
            s=self._state()
            day=self.db.execute("SELECT payload FROM daily ORDER BY day DESC LIMIT 1").fetchone()
            counts={}
            for (raw,) in self.db.execute("SELECT payload FROM events"):
                kind=json.loads(raw)["kind"];counts[kind]=counts.get(kind,0)+1
            r={"engine":ENGINE,"session_id":self.id,"source":self.c["source"],
               "mode":"offline_persistent_paper_replay","processed_bars":s["cursor"]-WARMUP,
               "total_eligible_bars":self.n-WARMUP,"complete":s["cursor"]==self.n,
               "initial_eur":fmt(INITIAL),"equity_eur":s["equity"],"cash_eur":s["cash"],
               "realized_eur":s["realized"],"unrealized_eur":fmt(dec(s["equity"])-INITIAL-dec(s["realized"])),
               "net_pnl_eur":fmt(dec(s["equity"])-INITIAL),"fees_eur":s["fees"],
               "slippage_eur":s["slippage"],"orders":s["orders"],"positions":s["positions"],
               "bots":s["bots"],"halted":s["halted"],"halt_reason":s["halt_reason"],
               "max_drawdown_fraction":s["max_drawdown"],"event_counts":counts,
               "latest_day":json.loads(day[0]) if day else None,
               "note":"Historical next-open proxy; not live fills. Open exposure remains marked at last close; daily mark may be partial. No calibrated forecast or financial qualification.",**FENCES}
            self.db.commit();return r
        except BaseException: self.db.rollback();raise
    def close(self): self.db.close()
    def __enter__(self): return self
    def __exit__(self,*args): self.close()

def fixture():
    # Deterministic fictional market: trend, reversal and recovery, no actual prices.
    out={}
    for j,s in enumerate(SYMBOLS):
        rows=[];prev=100.+20*j
        for i in range(150):
            d=(.004 if i<75 or i>=105 else -.004)
            cl=prev*(1+d);o=prev
            rows.append((1704067200+i*DAY,o,max(o,cl)*1.001,min(o,cl)*.999,cl,10.+j))
            prev=cl
        out[s]=rows
    return out

def demo_config(): return config({"trend":"momentum:8","cross":"dual_sma:12"},1440,(10,5),"synthetic_fixture")

def main():
    p=argparse.ArgumentParser(description="Persistent V20 offline paper replay")
    p.add_argument("--db",required=True)
    p.add_argument("--steps",type=int,default=200)
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("demo")
    a=sub.add_parser("replay")
    for x in ("config","approved-id","btc","eth"): a.add_argument("--"+x,required=True)
    a.add_argument("--confirm-reviewed",action="store_true")
    args=p.parse_args()
    if args.cmd=="demo": c,series=demo_config(),fixture()
    else:
        if not args.confirm_reviewed: p.error("Independent source and experiment review required")
        path=private(args.config)
        if not path.is_file() or path.stat().st_size>128*1024: p.error("Config budget")
        c=validate_config(json.loads(path.read_bytes()))
        if c["source"]!="operator_reviewed_local_replay" or digest(c)!=args.approved_id: p.error("Reviewed replay config hash required")
        series={s:load(private(getattr(args,s.lower())),c["source_records"][s],s,c["interval_min"]) for s in SYMBOLS}
    with Paper(args.db,c,series) as engine: print(json.dumps(engine.run(args.steps),indent=2,allow_nan=False))
if __name__=="__main__":main()
