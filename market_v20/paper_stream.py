"""REFERENCE IMPLEMENTATION (BUG-009): the single paper runtime is `trader/`; its quote
execution (fill_model="quote") was merged from paper_stream. Kept as a tested reference.

Incremental, synthetic-only observation-driven V20 paper pilot.

No external network or exchange orders. The observation clock is not wall time.
A rule evaluated at a completed candle never executes at that candle's past open.
"""
import argparse
import copy
import datetime as dt
import json
import math
import os
import sqlite3
from decimal import Decimal as D, localcontext
from pathlib import Path
from market_v18.alpha import digest
from .paper_runtime import (SYMBOLS,INITIAL,LIMITS,FENCES,RULES,config,validate_config,
                            initial,value,exposures,dec,fmt,floor,canonical,utc_day)
from .rules import WARMUP,flags,NAMES
from .__main__ import private

ENGINE="v20-observed-paper-1"
MAX_INPUTS=20000
MAX_QUOTE_AGE=120
MAX_BAR_LAG=30
INTENT_TTL=30
MIN_DELAY=1

def stream_config(selection,interval,cost):
    return {"engine":ENGINE,"policy":config(selection,interval,cost,"synthetic_fixture"),
            "max_quote_age_s":MAX_QUOTE_AGE,"max_bar_lag_s":MAX_BAR_LAG,
            "intent_ttl_s":INTENT_TTL,"min_delay_s":MIN_DELAY,**FENCES}

def validate(c):
    p=validate_config(c["policy"])
    if p["source"]!="synthetic_fixture": raise ValueError("Synthetic source only")
    expected=stream_config(p["selection"],p["interval_min"],p["cost_bps_per_side"])
    if digest(c)!=digest(expected): raise ValueError("Stream configuration mismatch")
    return expected

def new_state(c):
    s=initial(c["policy"])
    s.pop("cursor")
    s.update({"seq":0,"clock":None,"last_bar":None,"last_quote":None,
              "history":{a:[] for a in SYMBOLS},"pending":{},"fault":None,
              "journal_head":"0"*64,"counts":{},"days":{},"manual_halt":False})
    return s

def positive(x):
    return type(x) in (int,float) and math.isfinite(x) and 1e-8<=x<=1e12

def validate_event(e,step):
    if not isinstance(e,dict) or set(e)!={"source","seq","observed_s","kind","payload"}:
        raise ValueError("Event envelope")
    if e["source"]!="synthetic_fixture": raise ValueError("External source refused")
    if type(e["seq"]) is not int or not 1<=e["seq"]<=MAX_INPUTS: raise ValueError("Sequence")
    t=e["observed_s"]
    if type(t) is not int or not 0<=t<=4102444800: raise ValueError("Observation timestamp")
    p=e["payload"];kind=e["kind"]
    if not isinstance(p,dict): raise ValueError("Event payload")
    if kind=="bar":
        if set(p)!=set(SYMBOLS): raise ValueError("Aligned candle pair")
        for a in SYMBOLS:
            r=p[a]
            if not isinstance(r,list) or len(r)!=6 or type(r[0]) is not int or r[0]<0 or r[0]%step:
                raise ValueError("Candle shape")
            if not all(positive(x) for x in r[1:]) or not r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2]:
                raise ValueError("Candle values")
            if not r[0]+step<=t<=r[0]+step+MAX_BAR_LAG:
                raise ValueError("Candle not closed or too old")
        if p["BTC"][0]!=p["ETH"][0]: raise ValueError("Candle alignment")
    elif kind=="quote":
        if set(p)!=set(SYMBOLS): raise ValueError("Aligned quote pair")
        for q in p.values():
            if not isinstance(q,dict) or set(q)!={"bid","ask","bid_qty","ask_qty"} or not all(positive(x) for x in q.values()) or q["bid"]>q["ask"]:
                raise ValueError("Quote values")
    elif kind in ("heartbeat","halt"):
        if p: raise ValueError("Control payload")
    else: raise ValueError("Unsupported event kind")

def transition(c,s,e):
    """Pure transition with a known observation only. No unseen fills."""
    validate_event(e,c["policy"]["interval_min"]*60)
    t=e["observed_s"]; step=c["policy"]["interval_min"]*60;kind=e["kind"]
    if e["seq"]!=s["seq"]+1 or (s["clock"] is not None and t<=s["clock"]):
        raise ValueError("Sequence or observation clock")
    out=[]
    def emit(kind,**data):
        out.append({"kind":kind,"seq":e["seq"],"observed_s":t,**data})
    def add(obj,k,v): obj[k]=fmt(dec(obj[k])+v)
    def fault(reason):
        s["fault"]=reason;s["halted"]=True;s["halt_reason"]=reason;s["pending"]={}
        emit("fault",reason=reason,unresolved_positions=len(s["positions"]))
    def equity(m): return value(s,m)
    def risk_check(eq):
        peak=max(dec(s["peak"]),eq);dd=1-eq/peak
        s["peak"]=fmt(peak);s["max_drawdown"]=fmt(max(dec(s["max_drawdown"]),dd))
        if dd>=dec(LIMITS["drawdown_halt_fraction"]) and not s["halted"]:
            s["halted"]=True;s["halt_reason"]="drawdown";emit("risk_halt",reason="drawdown")
        if eq<=dec(s["day_start_equity"])*(1-dec(LIMITS["daily_loss_halt_fraction"])) and not s["daily_loss_halted"]:
            s["daily_loss_halted"]=True;emit("risk_halt",reason="daily_loss")
    def stopped(b):
        return s["halted"] or s["daily_loss_halted"] or s["bots"][b]["quarantined"]
    def queue(k,b,a,ident,side,reason):
        old=s["pending"].get(k)
        if old and old["side"]==side and old["reason"]=="risk_exit": return
        s["pending"][k]={"bot":b,"symbol":a,"policy":ident,"side":side,"created_s":t,"reason":reason}
        emit("intent",bot=b,symbol=a,policy=ident,side=side,reason=reason,expected_net_return=None)
    def risk_exits():
        for k,it in list(s["pending"].items()):
            if it["side"]=="buy" and stopped(it["bot"]):
                del s["pending"][k];emit("refusal",bot=it["bot"],symbol=it["symbol"],reason="risk_or_quarantine")
        for k,p in sorted(s["positions"].items()):
            if stopped(p["bot"]):
                old=s["pending"].get(k)
                # Retain an earlier sell decision; no same-observation creation/fill.
                if old and old["side"]=="sell":
                    old["reason"]="risk_exit"
                else: queue(k,p["bot"],p["symbol"],p["policy"],"sell","risk_exit")
    def finish():
        s["seq"]=e["seq"];s["clock"]=t
        for row in out: s["counts"][row["kind"]]=s["counts"].get(row["kind"],0)+1
        return out
    if s["fault"]: raise ValueError("Stream fault latched")
    if s["last_quote"] is not None and t-s["last_quote"]>MAX_QUOTE_AGE:
        fault("stale_quote");return finish()
    if s["last_bar"] is not None and t>s["last_bar"]+2*step+MAX_BAR_LAG:
        fault("missing_closed_bar");return finish()
    day=utc_day(t)
    if s["day"]!=day:
        # Keep a previous daily stop until its positions have been closed.
        s["daily_loss_halted"]=s["daily_loss_halted"] and bool(s["positions"])
        s["day"]=day;s["day_start_equity"]=s["equity"];s["day_start_fees"]=s["fees"];s["day_start_realized"]=s["realized"]
    for k,it in list(s["pending"].items()):
        if it["reason"]!="risk_exit" and t-it["created_s"]>INTENT_TTL:
            del s["pending"][k];emit("refusal",bot=it["bot"],symbol=it["symbol"],reason="intent_expired")
    if kind=="halt":
        s["halted"]=True;s["manual_halt"]=True;s["halt_reason"]="operator_halt"
        emit("risk_halt",reason="operator_halt");risk_exits()
    elif kind=="bar":
        stamp=e["payload"]["BTC"][0]
        if s["last_bar"] is not None and stamp!=s["last_bar"]+step:
            fault("closed_bar_gap");return finish()
        s["last_bar"]=stamp
        for a in SYMBOLS:
            s["history"][a]=(s["history"][a]+[e["payload"][a]])[-WARMUP:]
        if len(s["history"]["BTC"])>=WARMUP:
            for b,ident in c["policy"]["selection"].items():
                item=RULES[ident];n=item["window_bars"]
                for a in SYMBOLS:
                    k=b+":"+a;held=k in s["positions"]
                    bits=flags(s["history"][a][-n-1:],n)[NAMES.index(item["rule"])]
                    desired=bool(bits & (2 if held else 1)) and not stopped(b)
                    side=("hold" if desired else "sell") if held else ("buy" if desired else "abstain")
                    emit("decision",bot=b,symbol=a,policy=ident,intent=side,
                         signal_bits=bits,input_bar_open_s=stamp,expected_net_return=None)
                    old=s["pending"].get(k)
                    if old and old["reason"]=="risk_exit": continue
                    if old: del s["pending"][k];emit("refusal",bot=b,symbol=a,reason="superseded_intent")
                    if side in ("buy","sell"): queue(k,b,a,ident,side,"registered_rule")
        risk_exits()
    elif kind=="quote":
        q=e["payload"];marks={a:dec(q[a]["bid"]) for a in SYMBOLS}
        depth={a:{side:dec(q[a][side+"_qty"]) for side in ("bid","ask")} for a in SYMBOLS}
        fee,slip=(D(x)/10000 for x in c["policy"]["cost_bps_per_side"])
        s["last_quote"]=t; s["marks"]={a:fmt(v) for a,v in marks.items()}
        risk_check(equity(marks));risk_exits()
        sold=set()
        # One quote snapshot shared across all bots. Consume available depth once.
        pending=sorted(list(s["pending"].items()),key=lambda x:(x[1]["side"]!="sell",x[0]))
        for k,it in pending:
            if k not in s["pending"] or s["pending"][k]!=it: continue
            if t-it["created_s"]<MIN_DELAY: continue
            b,a,ident=it["bot"],it["symbol"],it["policy"];bot=s["bots"][b]
            side=it["side"];reason=None
            if side=="sell":
                if k not in s["positions"]: reason="no_position"
                else:
                    pos=s["positions"][k];qty=dec(pos["qty"]);fill=marks[a]*(1-slip)
                    if qty>depth[a]["bid"]: reason="insufficient_bid_depth"
            else:
                eq=equity(marks);risk_check(eq);risk_exits()
                if k not in s["pending"]: continue
                exp=exposures(s,marks)
                budget=min(dec(LIMITS["slot_entry_eur"]),dec(s["cash"]),
                           max(D(0),eq*dec(LIMITS["max_exposure_fraction"])-sum(exp.values())),
                           max(D(0),eq*dec(LIMITS["max_symbol_fraction"])-exp[a]))
                fill=dec(q[a]["ask"])*(1+slip);qty=floor(budget/(fill*(1+fee)))
                if stopped(b): reason="risk_or_quarantine"
                elif k in s["positions"]: reason="position_exists"
                elif a in sold: reason="symbol_exit_same_quote"
                elif budget<D("10") or qty<=0: reason="cash_or_exposure_cap"
                elif qty>depth[a]["ask"]: reason="insufficient_ask_depth"
                else:
                    cost=qty*fill*(1+fee);post_eq=eq-cost+qty*marks[a]
                    if cost>dec(s["cash"]) or sum(exp.values())+qty*marks[a]>post_eq*dec(LIMITS["max_exposure_fraction"]) or exp[a]+qty*marks[a]>post_eq*dec(LIMITS["max_symbol_fraction"]):
                        reason="post_cost_exposure_cap"
            if reason:
                emit("refusal",bot=b,symbol=a,side=side,reason=reason)
                if it["reason"]!="risk_exit" or reason=="no_position": s["pending"].pop(k,None)
                continue
            f=qty*fill*fee
            if side=="buy":
                cost=qty*fill+f;sl=qty*(fill-dec(q[a]["ask"]));delta=-cost;pnl=D(0)
                depth[a]["ask"]-=qty
                s["positions"][k]={"bot":b,"symbol":a,"policy":ident,"qty":fmt(qty),"cost_basis":fmt(cost),"entry_observed_s":t}
            else:
                sl=qty*(marks[a]-fill);delta=qty*fill-f
                pnl=delta-dec(s["positions"].pop(k)["cost_basis"]);depth[a]["bid"]-=qty;sold.add(a)
                add(s,"realized",pnl);add(bot,"realized",pnl);bot["closed"]+=1
                bot["loss_streak"]=bot["loss_streak"]+1 if pnl<0 else 0
                if bot["loss_streak"]>=LIMITS["consecutive_loss_quarantine"] and not bot["quarantined"]:
                    bot["quarantined"]=True;emit("quarantine",bot=b,reason="consecutive_realized_losses")
            add(s,"cash",delta);add(s,"fees",f);add(s,"slippage",sl);add(bot,"fees",f)
            s["orders"]+=1;bot["orders"]+=1;s["pending"].pop(k,None)
            emit("paper_fill",bot=b,symbol=a,policy=ident,side=side,qty=fmt(qty),price=fmt(fill),
                 fee_eur=fmt(f),cash_delta_eur=fmt(delta),realized_pnl_eur=fmt(pnl),
                 intent_observed_s=it["created_s"],quote_observed_s=t)
        eq=equity(marks);risk_check(eq);risk_exits()
        unrealized=sum((dec(p["qty"])*marks[p["symbol"]]-dec(p["cost_basis"]) for p in s["positions"].values()),D(0))
        if dec(s["cash"])<0 or eq<=0 or abs(eq-INITIAL-dec(s["realized"])-unrealized)>D("0.00000001"):
            raise ValueError("Ledger invariant")
        s["equity"]=fmt(eq)
        s["days"][day]={"day":day,"last_mark_s":t,"equity_eur":fmt(eq),
                       "pnl_eur":fmt(eq-dec(s["day_start_equity"])),
                       "fees_eur":fmt(dec(s["fees"])-dec(s["day_start_fees"])),
                       "coverage":"observed_marks_only_not_full_day"}
        # Bounded report cache, complete raw history remains in journal.
        for old in sorted(s["days"])[:-30]: del s["days"][old]
        emit("mark",equity_eur=fmt(eq),cash_eur=s["cash"],unrealized_eur=fmt(unrealized))
    else:
        emit("heartbeat")
    return finish()

class Stream:
    def __init__(self,path,c,create=True):
        self.c=validate(c);self.id=digest(self.c);self.path=private(path)
        if not self.path.parent.is_dir(): raise ValueError("Existing private parent required")
        if not self.path.exists():
            if not create: raise ValueError("No existing session")
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        if not self.path.is_file() or (os.name=="posix" and self.path.stat().st_mode&0o077):
            raise ValueError("Private database required")
        self.db=sqlite3.connect(self.path,timeout=5,isolation_level=None)
        try:
            self.db.execute("PRAGMA journal_mode=WAL");self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("CREATE TABLE IF NOT EXISTS checkpoint (singleton INTEGER PRIMARY KEY CHECK(singleton=1), session TEXT NOT NULL,state TEXT NOT NULL,sha TEXT NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS observations (seq INTEGER PRIMARY KEY,input TEXT NOT NULL,output TEXT NOT NULL,head TEXT NOT NULL)")
            row=self.db.execute("SELECT session FROM checkpoint").fetchone()
            if not row:
                if not create or self.db.execute("SELECT count(*) FROM observations").fetchone()[0]: raise ValueError("Missing checkpoint")
                s=new_state(self.c);self.db.execute("INSERT INTO checkpoint VALUES(1,?,?,?)",(self.id,canonical(s),digest(s)))
            self._state();self._verify_locked();self.db.commit()
        except BaseException: self.db.rollback();self.db.close();raise
    def _state(self):
        session,raw,sha=self.db.execute("SELECT session,state,sha FROM checkpoint WHERE singleton=1").fetchone()
        s=json.loads(raw)
        if session!=self.id or digest(s)!=sha: raise ValueError("Session or checkpoint mismatch")
        row=self.db.execute("SELECT seq,head FROM observations ORDER BY seq DESC LIMIT 1").fetchone()
        if (tuple(row) if row else (0,"0"*64))!=(s["seq"],s["journal_head"]):
            raise ValueError("Journal checkpoint mismatch")
        return s
    def _verify_locked(self):
        s=self._state();head="0"*64;last=0
        for seq,raw,out,h in self.db.execute("SELECT seq,input,output,head FROM observations ORDER BY seq"):
            if seq!=last+1: raise ValueError("Journal gap")
            head=digest([head,json.loads(raw),json.loads(out)])
            if h!=head: raise ValueError("Journal digest mismatch")
            last=seq
        if last!=s["seq"] or head!=s["journal_head"]: raise ValueError("Journal chain")
        return last
    def consume(self,e):
        # Validate before accessing sequence or storage; invalid inputs fail closed
        # through the explicit fault checkpoint below.
        self.db.execute("BEGIN IMMEDIATE")
        try:
            s=self._state()
            if s["fault"]: raise ValueError("Stream fault latched")
            try:
                validate_event(e,self.c["policy"]["interval_min"]*60)
                seq=e["seq"]
                if seq<=s["seq"]:
                    old=self.db.execute("SELECT input FROM observations WHERE seq=?",(seq,)).fetchone()
                    if old and old[0]==canonical(e): self.db.commit();return "duplicate"
                    raise ValueError("Conflicting duplicate")
                if seq!=s["seq"]+1: raise ValueError("Sequence gap")
                # Do not keep a partially mutated state if a transition raises.
                next_s=copy.deepcopy(s)
                with localcontext() as ctx:
                    ctx.prec=50;out=transition(self.c,next_s,e)
            except ValueError as exc:
                # The invalid observation is not accepted. The last valid marks
                # and positions stay visible; a separate persistent fault stops trading.
                s["fault"]=str(exc);s["halted"]=True;s["halt_reason"]="invalid_input";s["pending"]={}
                self.db.execute("UPDATE checkpoint SET state=?,sha=? WHERE singleton=1",(canonical(s),digest(s)))
                self.db.commit();return "faulted"
            head=digest([s["journal_head"],e,out]);next_s["journal_head"]=head
            self.db.execute("INSERT INTO observations VALUES(?,?,?,?)",(seq,canonical(e),canonical(out),head))
            self.db.execute("UPDATE checkpoint SET state=?,sha=? WHERE singleton=1",(canonical(next_s),digest(next_s)))
            self.db.commit();return "faulted" if next_s["fault"] else "accepted"
        except BaseException: self.db.rollback();raise
    def report(self,recent_limit=0):
        if type(recent_limit) is not int or not 0<=recent_limit<=40: raise ValueError("Recent journal limit")
        self.db.execute("BEGIN")
        try:
            s=self._state()
            with localcontext() as ctx:
                ctx.prec=50
                eq=dec(s["equity"]);real=dec(s["realized"])
                bots=[]
                for b,data in s["bots"].items():
                    unreal=sum((dec(p["qty"])*dec(s["marks"][p["symbol"]])-dec(p["cost_basis"]) for p in s["positions"].values() if p["bot"]==b),D(0))
                    bots.append({"bot":b,"policy":self.c["policy"]["selection"][b],**data,
                                 "unrealized_eur":fmt(unreal),"net_pnl_eur":fmt(dec(data["realized"])+unreal)})
                bots.sort(key=lambda x:(-dec(x["net_pnl_eur"]),x["bot"]))
                r={"engine":ENGINE,"mode":"incremental_synthetic_paper","source":"synthetic_fixture","session":self.id,
                   "observations":s["seq"],"observation_clock_s":s["clock"],"last_quote_s":s["last_quote"],"last_closed_bar_open_s":s["last_bar"],
                   "initial_eur":fmt(INITIAL),"equity_eur":fmt(eq) if s["last_quote"] is not None else None,
                   "cash_eur":s["cash"],"net_pnl_eur":fmt(eq-INITIAL) if s["last_quote"] is not None else None,
                   "realized_eur":s["realized"],"unrealized_eur":fmt(eq-INITIAL-real) if s["last_quote"] is not None else None,
                   "fees_eur":s["fees"],"orders":s["orders"],"positions":s["positions"],"pending":s["pending"],
                   "halted":s["halted"],"halt_reason":s["halt_reason"],"fault":s["fault"],
                   "marks_stale":bool(s["fault"]),"max_drawdown_fraction":s["max_drawdown"],
                   "bot_ranking_descriptive":bots,"daily_marks":list(s["days"].values()),"event_counts":s["counts"],
                   "journal_head":s["journal_head"],"note":"Synthetic observed quotes only; not a wall-clock or actual market service. No automatic promotion.",**FENCES}
            if recent_limit:
                rows=[]
                for seq,raw in self.db.execute("SELECT seq,output FROM observations ORDER BY seq DESC LIMIT 80"):
                    for ordinal,event in reversed(list(enumerate(json.loads(raw)))):
                        if event["kind"] not in ("decision","intent","paper_fill","refusal","risk_halt","quarantine","fault"): continue
                        rows.append({"id":f"{seq}:{ordinal}",**event})
                        if len(rows)>=recent_limit:break
                    if len(rows)>=recent_limit:break
                r["recent"]=rows
            self.db.commit();return r
        except BaseException:self.db.rollback();raise
    def verify(self):
        self.db.execute("BEGIN")
        try: count=self._verify_locked();self.db.commit();return count
        except BaseException:self.db.rollback();raise
    def close(self):self.db.close()
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

def demo_config():
    return stream_config({"trend":"momentum:8","cross":"dual_sma:12"},1,(10,5))

def fixture_events():
    """Fictional 150 minute trend, reversal and recovery, quotes after close."""
    prev={"BTC":100.,"ETH":120.};seq=0
    for i in range(150):
        stamp=1704067200+i*60;bar={};quote={}
        for j,a in enumerate(SYMBOLS):
            o=prev[a];cl=o*(1+(.004 if i<75 or i>=105 else -.004));prev[a]=cl
            bar[a]=[stamp,o,max(o,cl)*1.001,min(o,cl)*.999,cl,10.+j]
            quote[a]={"bid":cl*.9995,"ask":cl*1.0005,"bid_qty":100.,"ask_qty":100.}
        for kind,payload,t in (("bar",bar,stamp+60),("quote",quote,stamp+61)):
            seq+=1;yield {"source":"synthetic_fixture","seq":seq,"observed_s":t,"kind":kind,"payload":payload}

def main():
    p=argparse.ArgumentParser(description="Incremental synthetic V20 paper pilot")
    p.add_argument("--db",required=True);p.add_argument("--steps",type=int,default=300)
    p.add_argument("command",choices=("demo","status","verify"))
    args=p.parse_args()
    if not 1<=args.steps<=300:p.error("Demo step budget")
    with Stream(args.db,demo_config(),create=args.command=="demo") as engine:
        if args.command=="demo":
            start=engine.report()["observations"]
            for e in list(fixture_events())[start:start+args.steps]:
                if engine.consume(e)=="faulted":break
        elif args.command=="verify": print("Verified observations:",engine.verify(),file=__import__("sys").stderr)
        print(json.dumps(engine.report(),indent=2,allow_nan=False))
if __name__=="__main__":main()
