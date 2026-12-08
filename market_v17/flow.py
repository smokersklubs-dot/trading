"""Causal per-instrument microstructure, quantities in native units only."""
from decimal import Decimal as D,localcontext,ROUND_FLOOR
from collections import deque
from market_v8.events import NS,decimal_text,canonical
MAX_WINDOW_EVENTS=20000
MAX_LEVELS=10
MAX_BINS=512

def num(v):return round(float(v),8) if v is not None else None
def text(v):return format(v,"f")
def signed(q,side):return q if side=="buy" else -q if side=="sell" else D(0)

def levels(p):
    if set(p)!={"bids","asks"}:raise ValueError("Book payload")
    result={}
    for side in ("bids","asks"):
        rows=p[side]
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_LEVELS:raise ValueError("Book depth")
        vals=[(D(decimal_text(a)),D(decimal_text(b))) for a,b in rows]
        prices=[a for a,_ in vals]
        if len(set(prices))!=len(prices) or prices!=sorted(prices,reverse=side=="bids"):raise ValueError("Unsorted/duplicate depth")
        result[side]=vals
    if result["bids"][0][0]>=result["asks"][0][0]:raise ValueError("Crossed book")
    return result

class Flow:
    def __init__(self,window_s=5,bucket="0.5"):
        if type(window_s) is not int or not 1<=window_s<=300:raise ValueError("Window")
        self.window=window_s*NS;self.bucket=D(decimal_text(bucket));self.identity=None;self.seq=0;self.t=-1;self.sample_t=-1
        self.trades=deque();self.liq=deque();self.book=None;self.book_t=None
        self.cvd=D(0);self.unknown=D(0);self.oi_prev=None;self.deriv=None;self.deriv_t=None
        self.counts={k:0 for k in ("trade","book","liquidation","derivative")}
    def prune(self,t):
        for buf in (self.trades,self.liq):
            while buf and buf[0][0]<=t-self.window:buf.popleft()
    def consume(self,e):
        ident=tuple(e[k] for k in ("source","venue","instrument","market","unit"))
        if self.identity is None:self.identity=ident
        t=e["recv_ns"];k=e["kind"];p=e["payload"]
        if ident!=self.identity or type(t) is not int or not 0<=e["event_ns"]<=t<2**63 or t<max(self.t,self.sample_t) or e["seq"]!=self.seq+1 or k not in self.counts:raise ValueError("Observation order or identity")
        if t-e["event_ns"]>60*NS:raise ValueError("Stale observation")
        self.t=t;self.seq+=1;self.prune(t);self.counts[k]+=1
        with localcontext() as c:
            c.prec=50
            if k in ("trade","liquidation"):
                if p["side"] not in ("buy","sell","unknown"):raise ValueError("Unknown schema")
                price,qty=D(decimal_text(p["price"])),D(decimal_text(p["qty"]))
                target=self.trades if k=="trade" else self.liq
                if len(target)>=MAX_WINDOW_EVENTS:raise ValueError("Window event budget")
                target.append((t,price,qty,p["side"]))
                if k=="trade":
                    self.cvd+=signed(qty,p["side"])
                    if p["side"]=="unknown":self.unknown+=qty
            elif k=="book":
                self.book=levels(p);self.book_t=t
            else:
                if ident[3]!="perpetual":raise ValueError("Derivative on spot")
                if self.deriv and self.deriv["open_interest"] is not None:self.oi_prev=self.deriv["open_interest"]
                self.deriv={k:p[k] for k in ("open_interest","funding_rate","funding_ns","mark_price","index_price","predicted_funding_rate")}
                self.deriv_t=t
    def snapshot(self,t):
        if type(t) is not int or t<max(self.t,self.sample_t):raise ValueError("Cannot sample past")
        self.sample_t=t
        self.prune(t)
        with localcontext() as c:
            c.prec=50;bins={};vol={s:D(0) for s in ("buy","sell","unknown")}
            for _,p,q,side in self.trades:
                b=(p/self.bucket).to_integral_value(rounding=ROUND_FLOOR)*self.bucket
                if b not in bins:
                    if len(bins)>=MAX_BINS:raise ValueError("Footprint bin budget")
                    bins[b]={s:D(0) for s in vol}
                bins[b][side]+=q;vol[side]+=q
            known=vol["buy"]+vol["sell"];total=known+vol["unknown"]
            footprint=[{"price":text(k),**{s:text(v) for s,v in x.items()},"delta":text(x["buy"]-x["sell"])} for k,x in sorted(bins.items())]
            book=None
            if self.book is not None and 0<=t-self.book_t<=2*NS:
                b,a=self.book["bids"],self.book["asks"];bid,ask=b[0][0],a[0][0];mid=(bid+ask)/2
                bv=sum(q for _,q in b);av=sum(q for _,q in a)
                book={"mid":text(mid),"spread_bps":num((ask-bid)*10000/mid),"imbalance":num((bv-av)/(bv+av)),
                    "bid_depth":text(bv),"ask_depth":text(av),"age_ms":num(D(t-self.book_t)/1000000),
                    "bids":[[text(p),text(q)] for p,q in b],"asks":[[text(p),text(q)] for p,q in a]}
            liq=None
            if self.counts["liquidation"]:
                v={s:D(0) for s in vol}
                for _,p,q,side in self.liq:v[side]+=q
                liq={"observed_long":text(v["sell"]),"observed_short":text(v["buy"]),"unknown_side":text(v["unknown"]),
                     "count":len(self.liq),"coverage":"observed_only_not_proof_of_no_missing_liquidations"}
            deriv=None
            if self.deriv is not None and 0<=t-self.deriv_t<=60*NS:
                d=self.deriv;oi=D(d["open_interest"]) if d["open_interest"] is not None else None
                prev=D(self.oi_prev) if self.oi_prev is not None else None
                basis=(D(d["mark_price"])/D(d["index_price"])-1)*10000 if d["mark_price"] and d["index_price"] else None
                deriv={"open_interest":d["open_interest"],"oi_change_pct":num((oi/prev-1)*100) if oi is not None and prev else None,
                    "funding_rate_next":d["funding_rate"],"funding_ns":str(d["funding_ns"]) if d["funding_ns"] is not None else None,
                    "mark_index_basis_bps":num(basis),"age_ms":num(D(t-self.deriv_t)/1000000)}
            return {"observed_ns":str(t),"native_unit":self.identity[4] if self.identity else None,
                "trade_count":len(self.trades),"buy_qty":text(vol["buy"]),"sell_qty":text(vol["sell"]),"unknown_qty":text(vol["unknown"]),
                "delta":text(vol["buy"]-vol["sell"]),"cvd":text(self.cvd),"unknown_cumulative_qty":text(self.unknown),
                "signed_imbalance":num((vol["buy"]-vol["sell"])/known) if known else None,
                "side_coverage":num(known/total) if total else None,
                "footprint":footprint,"book":book,"liquidations":liq,"derivative":deriv}
