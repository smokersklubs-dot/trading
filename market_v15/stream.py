"""Continuous, causal observation processing using V9/V11/V13 components.
The persisted paper runner accepts only a deterministic synthetic stream.
No real orders; no use of rejected V14 policies.
"""
from collections import Counter
from decimal import Decimal as D,localcontext
from market_v8.events import NS,check,canonical
from market_v8.book import Book
from market_v9.scanner import Scanner
from market_v11.features import ObservedBars,PERIODS,decisions
from market_v13.engine import Replay,PROFILES
from quant_studio.multi_bot_v12 import reserved,exposure,marked,INITIAL

ENGINE="v15-continuous-paper-1"
PROFILE=PROFILES[0]
SYMBOL="BTC/USD"

def pack(r):
    # All monetary state already uses Decimal text. Encode only transient quote mids.
    return {"wallet":r.s,"time_ns":str(r.t),"last":{k:{**v,"mid":str(v["mid"])} for k,v in r.last.items()},
        "invalid":sorted(r.invalid),"counts":dict(r.stats),"latencies":r.latencies[-100:],"bucket":r.bucket}

def unpack(state):
    r=Replay([SYMBOL],PROFILE)
    r.s=state["wallet"];r.t=int(state["time_ns"]);r.last={k:{**v,"mid":D(v["mid"])} for k,v in state["last"].items()}
    r.invalid=set(state["invalid"]);r.stats=Counter(state["counts"]);r.latencies=state["latencies"][:]
    r.bucket=state["bucket"];return r

class Signals:
    def __init__(self):
        self.scanner=Scanner();self.book=Book();self.bars=None;self.ready=False;self.ready_ns=None
        self.last_trade=None;self.delay_samples=[];self.last_book=None;self.counts=Counter()
    def consume(self,e):
        if e["source"]!="synthetic_fixture" or e["symbol"]!=SYMBOL:raise ValueError("Synthetic BTC stream only")
        row=self.scanner.consume(e);t=e["recv_ns"];k=e["kind"];self.counts[k]+=1
        self.scanner.rows.clear()
        if self.scanner.fatal or k=="gap":raise ValueError("Invalid or interrupted capture")
        if k=="start":
            self.bars=ObservedBars(t);return []
        if k=="end":
            if not self.scanner.clean_end:raise ValueError("Invalid terminal marker")
            return []
        if e["event_ns"] is not None:
            self.delay_samples.append((t-e["event_ns"])/1e6)
            if len(self.delay_samples)>2048:del self.delay_samples[:1024]
        if self.bars.last_trade is not None and t-self.bars.last_trade>3*NS:
            raise ValueError("Trade observation gap")
        items=[]
        if k.startswith("book_"):
            self.book.apply(e);bids,asks=self.book.levels("bids"),self.book.levels("asks")
            if self.last_book is not None and t-self.last_book>3*NS:raise ValueError("Book observation gap")
            self.last_book=t
            items.append(("quote",{"recv":t,"venue":e["event_ns"],"seq":e["seq"],"bids":bids,"asks":asks,
                    "mid":(D(bids[0][0])+D(asks[0][0]))/2}))
        if self.bars.advance(t):
            c=self.bars.context();ids,reg=decisions(c)
            if c is not None:
                if not self.ready:self.ready=True;self.ready_ns=t
                items.extend(("signal",{"strategy":s,"seq":e["seq"]}) for s in ids)
        if k=="trade":
            self.bars.trade(t,D(e["payload"]["price"]),D(e["payload"]["qty"]))
            items.append(("trade",e))
        if row and row["status"]=="candidate":items.append(("signal",{"strategy":"scalp_v9","seq":e["seq"]}))
        return items if self.ready else []
    def context(self):
        delays=sorted(self.delay_samples)
        return {"warmup_ready":self.ready,"warmup_ready_ns":str(self.ready_ns) if self.ready_ns is not None else None,
          "closed_bars":{str(k):self.bars.counts[k] if self.bars else 0 for k in PERIODS},
          "observations":dict(self.counts),"observed_delay_p95_ms":delays[(len(delays)*95+99)//100-1] if delays else None}

def process(r,signals,e):
    with localcontext() as ctx:
        ctx.prec=50
        items=signals.consume(e)
        if not signals.ready:return
        t=e["recv_ns"];r.clock(t)
        for k,d in items:
            if k=="quote":r.quote(SYMBOL,d)
            elif k=="trade":r.trade(SYMBOL,d)
            elif k=="signal":
                for b in sorted(r.bots,key=lambda b:(-b["priority"],b["id"])):
                    if b["strategy"]==d["strategy"]:r.signal(b,d["seq"])
        if e["kind"]=="end":
            # finish releases fictional pending orders; open positions stay unresolved.
            r.finish(t)
        r.account()

def freeze(r,reason):
    with localcontext() as ctx:
        ctx.prec=50
        r.halt(reason)
        for b in r.bots:
            if b["pending"]:r.release(b,"cancelled","paper_service_fault")
            if D(b["qty"]):b["unresolved"]=True
        r.account()
