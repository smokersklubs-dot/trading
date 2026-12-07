"""Observation-time closed bars, no interpolation or future information."""
from collections import deque,Counter
from decimal import Decimal as D,localcontext
from market_v8.events import NS
from market_v10.replay import timeline

PERIODS=(60,300,900,1800,3600,14400)
REQUIRED={60:6,300:3,900:2,1800:2,3600:2,14400:2}
STRATEGIES=("trend_continuation","range_reversion","reversal_research")
def pct(a,b):return (a/b-1)*100
def number(x):return round(float(x),6)

class ObservedBars:
    def __init__(self,start):
        self.start=start
        self.current={p:None for p in PERIODS}
        self.closed={p:deque(maxlen=32) for p in PERIODS}
        self.counts=Counter()
        self.last_trade=None
    def advance(self,t):
        """Close prior buckets before incorporating a newly observed trade."""
        minute=False
        for p in PERIODS:
            bar=self.current[p];width=p*NS;bucket=t//width*width
            if bar is None or bucket==bar["start"]:continue
            self.current[p]=None
            if bar["start"]>=self.start and bar["start"]+width<=t and bucket==bar["start"]+width:
                h=self.closed[p]
                if h and h[-1]["start"]+width!=bar["start"]:h.clear()
                h.append(bar);self.counts[p]+=1
                minute=minute or p==60
            else:self.closed[p].clear()
        # Clear old context even when no active bucket exists.
        for p in PERIODS:
            h=self.closed[p]
            if h and t//(p*NS)*p*NS-h[-1]["start"]>p*NS:h.clear()
        return minute
    def trade(self,t,price,qty):
        if self.last_trade is not None and t-self.last_trade>3*NS:
            # A missing observation interval invalidates warmup, not filled with zeros.
            for p in PERIODS:self.current[p]=None;self.closed[p].clear()
            self.start=t
        self.last_trade=t
        for p in PERIODS:
            start=t//(p*NS)*p*NS
            b=self.current[p]
            if b is None:
                self.current[p]={"start":start,"open":price,"high":price,"low":price,"close":price,"volume":qty}
            else:
                if b["start"]!=start:raise ValueError("Advance required before trade")
                b["high"]=max(b["high"],price);b["low"]=min(b["low"],price);b["close"]=price;b["volume"]+=qty
    def context(self):
        if any(len(self.closed[p])<REQUIRED[p] for p in PERIODS):return None
        returns={p:pct(self.closed[p][-1]["close"],self.closed[p][-REQUIRED[p]]["close"]) for p in PERIODS}
        m=list(self.closed[60]);prior=m[-6:-1]
        low=min(b["low"] for b in prior);high=max(b["high"] for b in prior)
        close=m[-1]["close"];prev=m[-2]["close"];last_return=pct(close,prev)
        position=(close-low)/(high-low) if high>low else D(".5")
        regime="uptrend" if returns[300]>D(".12") and returns[900]>D(".1") else "downtrend" if returns[300]<D("-.12") and returns[900]<D("-.1") else "range"
        return {"returns_pct":{str(p):number(v) for p,v in returns.items()},
          "regime":regime,"last_1m_pct":number(last_return),"range_position":number(position),
          "prior_5m_low":str(low),"prior_5m_high":str(high),"close":str(close),
          "context_last_close_ns":{str(p):str(self.closed[p][-1]["start"]+p*NS) for p in PERIODS}}

def decisions(context):
    if context is None:return [],"warming_up"
    r=context["returns_pct"];last=context["last_1m_pct"];pos=context["range_position"];reg=context["regime"]
    out=[]
    if reg=="uptrend" and r["3600"]>0 and r["14400"]>0 and last>0 and pos>=.7:out.append("trend_continuation")
    if reg=="range" and abs(r["900"])<.6 and pos<=.35 and last>0:out.append("range_reversion")
    if r["300"]<-.15 and last>.12 and pos>=.35:out.append("reversal_research")
    return out,reg

def build(events):
    # V10 reuses V9 validation, source and causal order. Reject entire invalid archive for research.
    validated=timeline(events)
    if not validated["complete"]:return {"complete":False,"reason":"invalid_or_incomplete_capture","signals":[],"contexts":[],"bars":{},"quotes":[]}
    b=ObservedBars(events[0]["recv_ns"]);signals=[];contexts=[]
    with localcontext() as ctx:
        ctx.prec=50
        for e in events:
            t=e["recv_ns"];k=e["kind"]
            if k in ("start","end","gap"):continue
            # Detect silence before producing any decision at a new observation.
            if b.last_trade is not None and t-b.last_trade>3*NS:
                for p in PERIODS:b.current[p]=None;b.closed[p].clear()
                b.start=t
            if b.advance(t):
                c=b.context();ids,reg=decisions(c)
                row={"observed_ns":str(t),"seq":e["seq"],"regime":reg,"context":c,"strategies":ids}
                contexts.append(row)
                for ident in ids:signals.append({"strategy":ident,"observed_ns":str(t),"seq":e["seq"]})
            if k=="trade":b.trade(t,D(e["payload"]["price"]),D(e["payload"]["qty"]))
        # No new signals at end marker; last open bars are deliberately excluded.
    signals.extend({"strategy":"scalp_v9","observed_ns":c["observed_ns"],"seq":c["seq"]} for c in validated["candidates"])
    signals.sort(key=lambda x:(int(x["observed_ns"]),x["seq"],x["strategy"]))
    return {"complete":True,"reason":None,"signals":signals,"contexts":contexts,"bars":{str(p):b.counts[p] for p in PERIODS},"quotes":validated["quotes"]}
