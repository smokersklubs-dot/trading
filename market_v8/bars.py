"""Offline bar construction from one bounded, validated capture.
No empty bars, forward fill, interpolated volume or cross-session stitching.
"""
from decimal import Decimal,localcontext
from .events import NS,check

INTERVALS=(1,5,60,180,300,900,1800,3600,14400,86400)

def aggregate(events):
    if not events or events[0]["kind"]!="start" or events[-1]["kind"]!="end" or any(e["kind"]=="gap" for e in events):
        raise ValueError("Only a cleanly closed single observation session is eligible")
    first,last=events[0],events[-1];previous=-1;ids=set();trades=[]
    for i,e in enumerate(events,1):
        check(e)
        if e["seq"]!=i or any(e[k]!=first[k] for k in ("source","symbol","session")) or e["recv_ns"]<previous:raise ValueError("Capture sequence/clock mismatch")
        previous=e["recv_ns"]
        if e["kind"]=="trade":
            if e["event_ns"]>e["recv_ns"] or e["event_ns"]<first["recv_ns"]:raise ValueError("Trade clock outside observed session")
            tid=e["payload"]["trade_id"]
            if tid in ids:raise ValueError("Duplicate trade in session")
            ids.add(tid);trades.append(e)
    # Trade event order, not file arrival order. Tie-break by provider trade ID.
    trades.sort(key=lambda e:(e["event_ns"],e["payload"]["trade_id"]))
    out={}
    with localcontext() as ctx:
        ctx.prec=50
        for period in INTERVALS:
            w=period*NS;groups={}
            for e in trades:
                t=e["event_ns"]//w*w
                if t<first["recv_ns"] or t+w>last["recv_ns"]:continue
                p,q=Decimal(e["payload"]["price"]),Decimal(e["payload"]["qty"])
                if t not in groups:groups[t]=[p,p,p,p,q,1]
                else:
                    g=groups[t];g[1]=max(g[1],p);g[2]=min(g[2],p);g[3]=p;g[4]+=q;g[5]+=1
            out[str(period)]=[{"start_ns":t,"open":str(g[0]),"high":str(g[1]),"low":str(g[2]),"close":str(g[3]),"volume":str(g[4]),"trades":g[5],
                                "quality":"observed_window_only"} for t,g in sorted(groups.items())]
    return out
