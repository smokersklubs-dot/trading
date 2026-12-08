"""Market Data Engine: closed, aligned BTC/ETH bars from approved local sources only.

Sources: the fictional V20 fixtures (labelled synthetic_fixture) or operator-reviewed
local files through market_v20.data.load (labelled historical_replay). No download.
Gaps are reported, never filled.
"""
import json,math
from market_v20.data import load
from market_v20.fixtures import fixture,known_effect
from market_v20.tournament import SYMBOLS

SYNTHETIC={"demo-mixed":fixture,"demo-effect":known_effect}

class Feed:
    def __init__(self,source,interval_min,series,label):
        if set(series)!=set(SYMBOLS):raise ValueError("BTC and ETH required")
        self.source=source;self.interval_min=interval_min;self.step=interval_min*60;self.label=label
        self.series=align(series);self.quotes=None;self.quote_label=None
    def __len__(self):return len(self.series["BTC"])
    def ts(self,i):return self.series["BTC"][i][0]

def align(series):
    """Keep only timestamps present for both symbols, chronological. Never invents bars."""
    common=sorted(set(r[0] for r in series["BTC"])&set(r[0] for r in series["ETH"]))
    by={s:{r[0]:r for r in series[s]} for s in SYMBOLS}
    return {s:[by[s][t] for t in common] for s in SYMBOLS}

def synthetic(name):
    if name not in SYNTHETIC:raise ValueError("Unknown synthetic fixture")
    return Feed("synthetic_fixture",1440,SYNTHETIC[name](),"Fixture fictive "+name)

def reviewed(paths,reviews,interval_min):
    series={s:load(paths[s],reviews[s],s,interval_min) for s in SYMBOLS}
    if reviews["BTC"]["venue"]!=reviews["ETH"]["venue"]:raise ValueError("Same venue required")
    return Feed("historical_replay",interval_min,series,"Fichiers revus "+reviews["BTC"]["venue"])

def contiguous_tail(rows,i,step):
    """Number of contiguous bars ending at index i-1 (the last completed bar before i)."""
    n=1 if i>=1 else 0
    while n<i and rows[i-n][0]-rows[i-n-1][0]==step:n+=1
    return n

# ---- quote-based execution (merged from market_v20.paper_stream) --------------------------
# A quote for bar i is an observation of the order book AFTER bar i-1 closed (i.e. at or after
# bar i's open timestamp). Buys fill at ask*(1+slippage), sells at bid*(1-slippage), never more
# than the displayed quantity. A missing, early or stale quote means no fill: never invented.
QUOTE_KEYS={"bid","ask","bid_qty","ask_qty"}

def _positive(x):return type(x) in (int,float) and math.isfinite(x) and 1e-8<=x<=1e12

def check_quote(entry,bar_ts,max_age):
    """Return (quote, None) or (None, reason)."""
    if entry is None:return None,"no_quote"
    if not isinstance(entry,dict) or set(entry)!={"observed_s",*SYMBOLS}:return None,"quote_shape"
    t=entry["observed_s"]
    if type(t) is not int:return None,"quote_shape"
    if t<bar_ts:return None,"quote_before_decision"
    if t-bar_ts>max_age:return None,"stale_quote"
    for sym in SYMBOLS:
        q=entry[sym]
        if not isinstance(q,dict) or set(q)!=QUOTE_KEYS or not all(_positive(v) for v in q.values()) or q["bid"]>q["ask"]:
            return None,"quote_values"
    return entry,None

def attach_quotes(feed,records,label):
    """records: iterable of {"bar_ts":int,"observed_s":int,"BTC":{...},"ETH":{...}}. Duplicates refused."""
    out={}
    for r in records:
        if not isinstance(r,dict) or type(r.get("bar_ts")) is not int:raise ValueError("Quote record")
        if r["bar_ts"] in out:raise ValueError("Duplicate quote for one bar")
        out[r["bar_ts"]]={k:v for k,v in r.items() if k!="bar_ts"}
    feed.quotes=out;feed.quote_label=label
    return feed

def synthetic_quotes(feed,spread_bps=4,depth_units=1000.0,delay_s=30):
    """FICTIONAL book derived from each bar open (tests and demos only, labelled as such)."""
    recs=[]
    for i in range(len(feed)):
        ts=feed.ts(i);r={"bar_ts":ts,"observed_s":ts+delay_s}
        for sym in SYMBOLS:
            o=feed.series[sym][i][1];h=o*spread_bps/20000
            r[sym]={"bid":o-h,"ask":o+h,"bid_qty":depth_units,"ask_qty":depth_units}
        recs.append(r)
    return attach_quotes(feed,recs,"synthetic_quotes")

def load_quotes(path,feed,max_bytes=64*1024*1024):
    """Operator-reviewed local JSON file (list of records). No download."""
    from pathlib import Path
    p=Path(path)
    if p.stat().st_size>max_bytes:raise ValueError("Quote file budget")
    data=json.loads(p.read_bytes())
    if not isinstance(data,list):raise ValueError("Quote file must be a JSON list")
    return attach_quotes(feed,data,"local_reviewed_quotes")
