"""Entirely fictional deterministic fixtures for tests and the terminal demo. NOT market data."""
import math
from .tournament import SYMBOLS,DAY,make_plan

def fixture():
    # Entirely fictional deterministic mixed paths, NOT market candles.
    return {s:[(1704067200+i*DAY,100+i*.05+math.sin(i/9+j)*4,105+i*.05+math.sin(i/9+j)*4,95+i*.05+math.sin(i/9+j)*4,100+i*.05+math.sin(i/9+j)*4+math.sin(i/4),10+math.sin(i/3)) for i in range(360)] for j,s in enumerate(SYMBOLS)}
def known_effect():
    # Deliberately impossible-to-infer-from-market fixture: a recurring dip
    # always recovers at a known next open. Exercises positive selection only.
    out={}
    for s in SYMBOLS:
        rows=[]; previous=100.
        for i in range(360):
            c=90. if i%5==0 else 100.
            o=previous
            rows.append((1704067200+i*DAY,o,max(o,c)+.2,min(o,c)-.2,c,10.))
            previous=c
        out[s]=rows
    return out

def review(s):
    return {"symbol":s,"venue":"fixture","quote":"EUR","interval_min":1440,"format":"canonical","source":"synthetic_fixture","scope":"private_offline_research","cost_eur":0,"sha256":"0"*64,"reviewed":True,"permission_ref":"fictional test"}
def spec(series):
    t=series["BTC"]
    return make_plan({s:review(s) for s in SYMBOLS},1440,t[50][0],t[150][0],t[-1][0]+DAY,120)
