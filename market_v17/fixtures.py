"""New deterministic fictional observation stream; no downloaded market prices."""
import random
from decimal import Decimal as D
from market_v8.events import NS
from .flow import Flow
START=1701000000*NS
N=960
def frames(n=N):
    if not 2<=n<=N:raise ValueError("Fixture length")
    rng=random.Random(1701);price=D("100");seq=[0,0];spot=Flow();perp=Flow()
    for i in range(n):
        t=START+i*NS
        pressure=rng.choice((-1,1));regime=1 if i<480 else -1
        # The fixture has a deliberately changing relationship. It is not representative evidence.
        spread=D(".02") if i%29 else D(".08")
        def e(which,kind,payload,offset):
            seq[which]+=1
            return {"source":"synthetic_fixture","venue":"SIM","instrument":"BTC/USD" if which==0 else "BTC-PERP",
                "market":"spot" if which==0 else "perpetual","unit":"base","kind":kind,"seq":seq[which],
                "event_ns":t+offset,"recv_ns":t+offset+1_000_000,"payload":payload}
        bids=[[str(price-spread-D(j)*D(".1")),str(5+pressure+j)] for j in range(5)]
        asks=[[str(price+spread+D(j)*D(".1")),str(5-pressure+j)] for j in range(5)]
        spot.consume(e(0,"book",{"bids":bids,"asks":asks},0))
        for j in range(3):
            side="unknown" if (i+j)%31==0 else "buy" if (pressure>0) == (j!=2) else "sell"
            spot.consume(e(0,"trade",{"id":str(i*3+j),"side":side,"price":str(price),"qty":str(D(".1")*(j+1))},(j+1)*20_000_000))
        if i%5==0:
            oi=D(1000+i+pressure*5)
            perp.consume(e(1,"derivative",{"open_interest":str(oi),"funding_rate":str(D(pressure)*D(".0001")),
                "predicted_funding_rate":None,"funding_ns":t+3600*NS,"mark_price":str(price+D(pressure)*D(".02")),"index_price":str(price)},0))
        if i%11==0:
            perp.consume(e(1,"liquidation",{"id":str(i),"side":"sell" if pressure<0 else "buy","price":str(price),"qty":"0.4"},80_000_000))
        obs=t+100_000_000
        yield {"observed_ns":str(obs),"spot":spot.snapshot(obs),"perpetual":perp.snapshot(obs)}
        # Later price is generated after the observed features.
        price+=D(regime*pressure)*D(".03")+D(rng.choice((-1,0,1)))*D(".02")
