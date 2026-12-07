"""Causal observation-time scanner over normalized V8 events.

One evaluation on the first received trade of each UTC observation second.
A signal is a research observation, never an order or probability of profit.
"""
from collections import Counter,deque
from decimal import Decimal as D, localcontext
from market_v8.events import NS,check,canonical
from market_v8.book import Book

ENGINE="v9-observation-scanner-1"
CONFIG={"history_seconds":35,"return_short_seconds":5,"return_long_seconds":30,
        "max_trade_silence_seconds":3,"max_book_age_seconds":2,"max_venue_delay_seconds":2,
        "crash_pct":3.0,"short_drop_pct":1.0,"rebound_pct":0.6,"momentum_pct":0.5,
        "volume_ratio":1.5,"imbalance_min":0.10,"spread_max_bps":20.0}
MAX_EVENTS=50000

def dec(v):return D(str(v))
def num(x):return round(float(x),6) if x is not None else None
def pct(a,b):return (a/b-1)*100

class Scanner:
    def __init__(self,max_events=MAX_EVENTS):
        if type(max_events) is not int or not 1<=max_events<=5_000_000:raise ValueError("Scanner event budget")
        self.max_events=max_events
        self.identity=None;self.seq=0;self.last_recv=-1;self.start=None
        self.book=Book();self.book_recv=None;self.book_venue=None
        self.trades=deque();self.last_id=None;self.last_trade_recv=None
        self.last_sample=None;self.fatal=None;self.terminal=False;self.clean_end=False
        self.rows=[]
    def record(self,e,status,reasons,metrics=None,flags=None,score=None):
        row={"source":e["source"],"symbol":e["symbol"],"session":e["session"],
             "seq":e["seq"],"observed_ns":str(e["recv_ns"]),"status":status,
             "reasons":reasons,"metrics":metrics or {},"flags":flags or [],
             "score":score,"execution_allowed":False}
        self.rows.append(row);return row
    def fail(self,e,reason):
        self.fatal=reason;self.book.invalidate();self.book_recv=None
        self.trades.clear()
        return self.record(e,"refused",[reason])
    def consume(self,e):
        check(e)
        ident=(e["source"],e["symbol"],e["session"])
        if self.terminal:raise ValueError("Events after terminal marker")
        if self.seq>=self.max_events or e["seq"]!=self.seq+1 or e["recv_ns"]<self.last_recv:
            raise ValueError("Sequence or observation clock mismatch")
        if self.identity is None:
            if e["kind"]!="start" or e["payload"]["reason"]!="connected":raise ValueError("Missing start marker")
            self.identity=ident
        elif ident!=self.identity or e["kind"]=="start":raise ValueError("Unexpected capture identity")
        self.seq=e["seq"];self.last_recv=e["recv_ns"];t=e["recv_ns"];kind=e["kind"]
        if kind=="start":
            self.start=t;return None
        if kind in ("gap","end"):
            self.terminal=True
            self.clean_end=kind=="end" and e["payload"]["reason"]=="completed" and not self.fatal and self.book.verified>0
            self.book.invalidate()
            return self.record(e,"refused",["capture_gap" if kind=="gap" else "capture_closed"]+([self.fatal] if self.fatal else []))
        if self.fatal:return None # first failure is journaled; session cannot recover without new snapshot/session.
        if e["event_ns"] is not None and not 0<=t-e["event_ns"]<=CONFIG["max_venue_delay_seconds"]*NS:
            return self.fail(e,"stale_or_skewed_event")
        if kind.startswith("book_"):
            try:self.book.apply(e)
            except ValueError:return self.fail(e,"invalid_book_checksum_or_snapshot")
            self.book_recv=t;self.book_venue=e["event_ns"];return None
        if kind!="trade":raise ValueError("Unexpected event type")
        p=e["payload"];tid=p["trade_id"]
        if self.last_id is not None and tid<=self.last_id:return self.fail(e,"duplicate_or_reordered_trade")
        self.last_id=tid
        if self.last_trade_recv is not None and t-self.last_trade_recv>CONFIG["max_trade_silence_seconds"]*NS:
            self.trades.clear();self.start=t
            self.record(e,"refused",["trade_silence_reset"])
        self.last_trade_recv=t
        with localcontext() as ctx:
            ctx.prec=50
            price,qty=D(p["price"]),D(p["qty"])
            self.trades.append((t,price,qty))
            while self.trades and self.trades[0][0]<t-38*NS:self.trades.popleft()
            if len(self.trades)>100000:return self.fail(e,"recent_trade_budget")
            if self.last_sample==t//NS:return None
            self.last_sample=t//NS
            return self.evaluate(e,price)
    def evaluate(self,e,price):
        t=e["recv_ns"];trades=list(self.trades)
        reasons=[];flags=[];m={"price":str(price),"ret5_pct":None,"ret30_pct":None,"acceleration_pp":None,
                              "max_drop30_pct":None,"rebound_pct":None,"volume_ratio":None,"imbalance":None,"spread_bps":None,"book_age_ms":None}
        # Only prior observed trades, including exact boundary anchor if available.
        def anchor(seconds):
            at=t-seconds*NS
            return next((p for ts,p,q in reversed(trades) if ts<=at and at-ts<=2*NS),None)
        p5,p30=anchor(5),anchor(30)
        r5=pct(price,p5) if p5 else None;r30=pct(price,p30) if p30 else None
        accel=r5-r30/6 if r5 is not None and r30 is not None else None
        peak=None;worst=D(0);trough=None
        for ts,p,q in trades:
            if ts<t-30*NS:continue
            peak=p if peak is None else max(peak,p)
            drop=(1-p/peak)*100
            if drop>worst:worst=drop;trough=p
        rebound=pct(price,trough) if trough else D(0)
        m.update(ret5_pct=num(r5),ret30_pct=num(r30),acceleration_pp=num(accel),max_drop30_pct=num(worst),rebound_pct=num(rebound))
        # Six complete trailing 5-second reference windows, excluding the current one.
        # Missing trades in any reference window mean unavailable baseline, not a made-up zero.
        buckets=[D(0)]*7;counts=[0]*7
        for ts,p,q in trades:
            lag=t-ts
            if 0<=lag<35*NS:
                i=lag//(5*NS);buckets[i]+=q;counts[i]+=1
        ratio=buckets[0]*6/sum(buckets[1:]) if all(counts[1:]) and sum(buckets[1:])>0 else None
        m["volume_ratio"]=num(ratio)
        if t-self.start<35*NS or p5 is None or p30 is None or ratio is None:
            reasons.append("insufficient_contiguous_history")
        crash=worst>=dec(CONFIG["crash_pct"]) or (r5 is not None and r5<=-dec(CONFIG["short_drop_pct"]))
        if crash:flags.append("crash")
        if crash and rebound>=dec(CONFIG["rebound_pct"]):flags.append("rebound_observed")
        if ratio is not None and ratio>=dec(CONFIG["volume_ratio"]):flags.append("volume_anomaly")
        if accel is not None and accel>0:flags.append("positive_acceleration")
        imbalance=None;spread=None
        if not self.book.valid or self.book_recv is None:
            reasons.append("book_unavailable")
        else:
            age=t-self.book_recv
            m["book_age_ms"]=num(D(age)/1_000_000)
            if age>CONFIG["max_book_age_seconds"]*NS or (self.book_venue is not None and t-self.book_venue>CONFIG["max_book_age_seconds"]*NS):
                reasons.append("stale_book")
            bids,asks=self.book.levels("bids"),self.book.levels("asks")
            b,a=D(bids[0][0]),D(asks[0][0])
            spread=(a-b)*20000/(a+b)
            bv=sum(D(q) for _,q in bids);av=sum(D(q) for _,q in asks)
            imbalance=(bv-av)/(bv+av)
            m.update(spread_bps=num(spread),imbalance=num(imbalance))
            if spread>dec(CONFIG["spread_max_bps"]):reasons.append("wide_spread")
            if imbalance>=dec(CONFIG["imbalance_min"]):flags.append("bid_imbalance")
            elif imbalance<=-dec(CONFIG["imbalance_min"]):flags.append("ask_imbalance")
        rebound_pattern=crash and rebound>=dec(CONFIG["rebound_pct"]) and r5 is not None and r5>0
        momentum_pattern=not crash and r5 is not None and r5>=dec(CONFIG["momentum_pct"]) and accel is not None and accel>0
        if not (rebound_pattern or momentum_pattern):reasons.append("fall_without_recovery" if crash else "no_candidate_pattern")
        if ratio is None or ratio<dec(CONFIG["volume_ratio"]):reasons.append("volume_not_confirmed")
        if imbalance is None or imbalance<dec(CONFIG["imbalance_min"]):reasons.append("book_not_supportive")
        if reasons:return self.record(e,"refused",reasons,m,flags)
        pattern="rebound_candidate" if rebound_pattern else "momentum_candidate"
        flags.append(pattern)
        # Heuristic priority, NOT confidence, expected return or calibrated probability.
        magnitude=rebound if rebound_pattern else r5
        score=num(min(D(100),D(30)*min(D(1),magnitude/2)+D(30)*min(D(1),ratio/3)+D(25)*max(D(0),imbalance)+D(15)*max(D(0),1-spread/20)))
        return self.record(e,"candidate",[],m,flags,score)

def scan(events):
    if not events or len(events)>MAX_EVENTS:raise ValueError("Capture event budget")
    engine=Scanner()
    for e in events:engine.consume(e)
    source,symbol,session=engine.identity
    return {"source":source,"symbol":symbol,"session":session,"complete":engine.clean_end,
            "fatal":engine.fatal,"first_ns":str(events[0]["recv_ns"]),"last_ns":str(events[-1]["recv_ns"]),
            "event_count":len(events),"rows":engine.rows}

def rank_at(results,cutoff):
    """Retrospective quality gate, synchronized as-of ranking; never extrapolate."""
    if type(cutoff) is not int or len({r["source"] for r in results})!=1:raise ValueError("Mixed source or invalid cutoff")
    ranked=[];excluded=[]
    for r in results:
        reason=None
        if not r["complete"]:reason="incomplete_capture"
        elif not int(r["first_ns"])<=cutoff<int(r["last_ns"]):reason="outside_observed_window"
        else:
            row=next((x for x in reversed(r["rows"]) if int(x["observed_ns"])<=cutoff),None)
            if not row or cutoff-int(row["observed_ns"])>2*NS:reason="stale_observation"
            elif row["status"]!="candidate":reason="latest_observation_refused"
            elif row["metrics"]["book_age_ms"]+(cutoff-int(row["observed_ns"]))/1e6>2000:reason="stale_observation"
            else:ranked.append(row)
        if reason:excluded.append({"symbol":r["symbol"],"reason":reason})
    return {"as_of_ns":str(cutoff),"ranked":sorted(ranked,key=lambda x:(-x["score"],x["symbol"])),"excluded":excluded}
