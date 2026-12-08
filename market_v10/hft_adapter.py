"""Experimental synthetic-only HftBacktest v2 conversion.
No native live bot constructors, broker, network or real archive support.
"""
from decimal import Decimal as D
from market_v8.book import Book
from market_v9.scanner import scan

def convert(events,tick="0.0001",lot="0.0001"):
    import numpy as np
    import hftbacktest as h
    from hftbacktest.types import event_dtype
    if not events or any(e["source"]!="synthetic_fixture" for e in events):raise ValueError("Synthetic-only HFT experiment")
    if not scan(events)["complete"]:raise ValueError("Clean capture required")
    book=Book();previous={"bids":{},"asks":{}};out=[];last=-1;observed=[]
    def add(flag,e,p,q):
        if D(p)%D(tick) or D(q)%D(lot):raise ValueError("Fixture off tick/lot grid")
        out.append((flag|h.EXCH_EVENT|h.LOCAL_EVENT,e["event_ns"],e["recv_ns"],float(p),float(q),0,0,0.))
    for e in events:
        k=e["kind"]
        if k in ("start","end"):continue
        if e["event_ns"] is None or e["event_ns"]<last:raise ValueError("Missing or reordered venue timestamp")
        last=e["event_ns"]
        if k.startswith("book_"):
            book.apply(e)
            for side,flag in (("bids",h.BUY_EVENT),("asks",h.SELL_EVENT)):
                cur={D(p):(p,q) for p,q in book.levels(side)}
                for key in sorted(previous[side].keys()-cur.keys()):
                    add(h.DEPTH_EVENT|flag,e,previous[side][key][0],"0")
                for key,(p,q) in sorted(cur.items()):
                    if previous[side].get(key)!=(p,q):add(h.DEPTH_EVENT|flag,e,p,q)
                previous[side]=cur
            observed.append((e["recv_ns"],float(book.levels("bids")[0][0]),float(book.levels("asks")[0][0])))
        elif k=="trade":
            p=e["payload"];add(h.TRADE_EVENT|(h.BUY_EVENT if p["side"]=="buy" else h.SELL_EVENT),e,p["price"],p["qty"])
        else:raise ValueError("Unsupported gap")
    return np.array(out,dtype=event_dtype),observed
