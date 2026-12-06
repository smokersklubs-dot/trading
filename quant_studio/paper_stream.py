"""Closed-candle streaming simulation. No exchange client, no network orders."""
from dataclasses import dataclass,field
from math import isfinite
from statistics import mean
from .advanced import validate

@dataclass
class Session:
    interval:int=3600000
    cash:float=10000.
    qty:float=0.
    closes:list=field(default_factory=list)
    orders:list=field(default_factory=list)
    last_ts:int|None=None
    pending:str|None=None
    peak:float=10000.
    halted:bool=False
    paused:bool=False

def step(s,bar,now_ms,live=False):
    try:
        validate([bar],s.interval)
    except (ValueError,TypeError):
        s.halted=True;s.pending=None
        raise
    if type(now_ms) is not int or bar.ts+s.interval>now_ms:
        raise ValueError("Candle not closed")
    if live and now_ms-(bar.ts+s.interval)>2*s.interval:
        s.halted=True;s.pending=None;raise ValueError("Stale feed; halted")
    if s.last_ts is not None and bar.ts-s.last_ts!=s.interval:
        s.halted=True;s.pending=None;raise ValueError("Gap or duplicate; halted")
    if s.paused:raise ValueError("Session paused")
    if len(s.closes)>=5000:raise ValueError("Session limit reached")
    eq=s.cash+s.qty*bar.open;s.peak=max(s.peak,eq)
    s.halted=s.halted or 1-eq/s.peak>=.05
    action="SELL" if s.halted and s.qty>0 else s.pending
    if action=="BUY" and not s.halted and s.qty==0:
        p=bar.open*1.0005;q=min(s.cash,eq*.1)/(p*1.001);f=q*p*.001
        s.cash-=q*p+f;s.qty=q;s.orders.append({"ts":bar.ts,"side":"BUY","qty":q,"price":p,"fee":f})
    elif action=="SELL" and s.qty>0:
        p=bar.open*.9995;f=s.qty*p*.001
        s.cash+=s.qty*p-f;s.orders.append({"ts":bar.ts,"side":"SELL","qty":s.qty,"price":p,"fee":f});s.qty=0.
    eq=s.cash+s.qty*bar.close;s.peak=max(s.peak,eq);s.halted=s.halted or 1-eq/s.peak>=.05
    s.last_ts=bar.ts;s.closes.append(bar.close);s.pending=None
    if len(s.closes)>=20 and not s.halted:
        bullish=mean(s.closes[-5:])>mean(s.closes[-20:])
        if bullish and s.qty==0:s.pending="BUY"
        elif not bullish and s.qty>0:s.pending="SELL"
    return {"ts":bar.ts,"equity":eq,"cash":s.cash,"qty":s.qty,"halted":s.halted,"orders":len(s.orders)}
