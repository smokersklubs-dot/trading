"""Market Data Engine: closed, aligned BTC/ETH bars from approved local sources only.

Sources: the fictional V20 fixtures (labelled synthetic_fixture) or operator-reviewed
local files through market_v20.data.load (labelled historical_replay). No download.
Gaps are reported, never filled.
"""
from market_v20.data import load
from market_v20.fixtures import fixture,known_effect
from market_v20.tournament import SYMBOLS

SYNTHETIC={"demo-mixed":fixture,"demo-effect":known_effect}

class Feed:
    def __init__(self,source,interval_min,series,label):
        if set(series)!=set(SYMBOLS):raise ValueError("BTC and ETH required")
        self.source=source;self.interval_min=interval_min;self.step=interval_min*60;self.label=label
        self.series=align(series)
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

