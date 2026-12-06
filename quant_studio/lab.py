"""Safe declarative research rules, optimization, chronological evaluation."""
from math import isfinite, sqrt
from statistics import mean, pstdev
from paper_engine import Candle, simulate
from .advanced import features, validate
from .strategies import STRATEGIES, prepared_signal
import operator

# Rules: left feature, operator, right feature or number. No eval or executable user code.
OPS={">":operator.gt,"<":operator.lt,">=":operator.ge,"<=":operator.le}
CATALOG={
 "supertrend":(("Supertrend.direction",">",0),("Supertrend.direction","<",0)),
 "macd":(("MACD.histogram",">",0),("MACD.histogram","<=",0)),
 "donchian":(("close",">","Donchian.middle"),("close","<","Donchian.middle")),
 "vwap":(("close",">","RollingVWAP"),("close","<","RollingVWAP")),
 "wma":(("close",">","WMA"),("close","<","WMA")),
 "cci_reversion":(("CCI","<",-100),("CCI",">",0)),
 "stochastic_reversion":(("Stochastic","<",20),("Stochastic",">",65)),
 "williams_reversion":(("WilliamsR","<",-80),("WilliamsR",">",-35)),
 "mfi_reversion":(("MFI","<",20),("MFI",">",55)),
 "zscore_reversion":(("ZScore","<",-1.5),("ZScore",">",0)),
 "keltner_reversion":(("close","<","Keltner.lower"),("close",">","Keltner.middle")),
 "cmf":(("CMF",">",0.1),("CMF","<",0)),
 "momentum_absolute":(("Momentum",">",0),("Momentum","<=",0)),
 "volume_breakout":(("RelativeVolume",">",1.25),("RelativeVolume","<",0.8)),
 "efficiency_trend":(("EfficiencyRatio",">",0.65),("EfficiencyRatio","<",0.25)),
 "rsi_trend":(("RSI",">",60),("RSI","<",45))
}
def flat(bars,interval=3600000,period=14):
    f=features(bars,interval,period)
    out={"close":[b.close for b in bars]}
    for k,v in f.items():
        if isinstance(v,dict): out.update({k+"."+n:a for n,a in v.items()})
        else: out[k]=v
    return out

def compile_rules(data,entry,exit):
    def checked(rule):
        if not isinstance(rule,(list,tuple)) or len(rule)!=3: raise ValueError("Invalid rule")
        left,op,right=rule
        if not isinstance(left,str) or left not in data or op not in OPS: raise ValueError("Unknown rule")
        if isinstance(right,str):
            if right not in data: raise ValueError("Unknown feature")
        elif type(right) not in (int,float) or not isfinite(right): raise ValueError("Invalid threshold")
        def condition(i):
            a=data[left][i]; b=data[right][i] if isinstance(right,str) else right
            return None if a is None or b is None else OPS[op](a,b)
        return condition
    enter,leave=checked(entry),checked(exit)
    def signal(closes,held):
        val=(leave if held else enter)(len(closes)-1)
        return None if val is None else not val if held else val
    return signal

def run(bars,strategy=None,entry=None,exit=None,period=14,interval=3600000,**config):
    validate(bars,interval)
    if len(bars)>5000: raise ValueError("Prototype maximum: 5000 bars")
    candles=[Candle(b.ts,b.open,b.close) for b in bars]
    data=None if strategy in STRATEGIES else flat(bars,interval,period)
    return _run_prepared(candles,data,strategy,entry,exit,interval,config)

def _run_prepared(candles,data,strategy,entry,exit,interval,config):
    if strategy in STRATEGIES:
        s=STRATEGIES[strategy]; signal=prepared_signal(strategy,[b.close for b in candles]); warmup=s.warmup
    else:
        if strategy is not None: entry,exit=CATALOG[strategy]
        signal=compile_rules(data,entry,exit); warmup=1
    r=simulate(candles,signal=signal,warmup=warmup,interval=interval,**config)
    values=[r["initial"]]+[v["equity"] for v in r["curve"]]
    returns=[b/a-1 for a,b in zip(values,values[1:]) if a>0]
    sd=pstdev(returns) if len(returns)>1 else 0
    r["sharpe_per_bar"]=mean(returns)/sd if sd else None
    r["closed_trades"]=sum(x["side"]=="SELL" for x in r["orders"])
    r["rank_eligible"]=r["closed_trades"]>=3 and not r["halted"] and r["sharpe_per_bar"] is not None
    return r

def ranking(bars,interval=3600000):
    validate(bars,interval)
    if len(bars)>5000: raise ValueError("Prototype maximum: 5000 bars")
    data=flat(bars,interval)
    candles=[Candle(b.ts,b.open,b.close) for b in bars]
    out=[]
    for name in [*STRATEGIES,*CATALOG]:
        r=_run_prepared(candles,data,name,None,None,interval,{})
        out.append({k:r[k] for k in ("return_pct","max_drawdown_pct","fees","sharpe_per_bar","closed_trades","rank_eligible","halted")}|{"id":name})
    return sorted(out,key=lambda v:(v["rank_eligible"],v["sharpe_per_bar"] if v["sharpe_per_bar"] is not None else -float("inf")),reverse=True)

def optimize(bars,entry,exit,periods=(10,14,20),interval=3600000):
    """One fixed 70/30 chronological split. Never tune using holdout."""
    validate(bars,interval)
    if len(bars)<120 or not 1<=len(periods)<=12 or any(type(p) is not int or not 2<=p<=50 for p in periods):
        raise ValueError("Insufficient data or invalid grid")
    cut=len(bars)*7//10
    train,test=bars[:cut],bars[cut:]
    candidates=[]
    for p in periods:
        r=run(train,entry=entry,exit=exit,period=p,interval=interval)
        candidates.append({"period":p,"score":r["sharpe_per_bar"],"eligible":r["rank_eligible"],"return_pct":r["return_pct"]})
    qualified=[x for x in candidates if x["eligible"]]
    if not qualified: return {"selected":None,"development":candidates,"holdout":None,"split":cut}
    best=max(qualified,key=lambda x:x["score"])
    result=run(test,entry=entry,exit=exit,period=best["period"],interval=interval)
    return {"selected":best["period"],"development":candidates,"holdout":result,"split":cut}

def regimes(bars,interval=3600000):
    f=flat(bars,interval)
    out=[]
    for i,b in enumerate(bars):
        e=f["EMA"][i]; v=f["NATR"][i]; efficiency=f["EfficiencyRatio"][i]
        if e is None or v is None or efficiency is None: name="warmup"
        elif v>=3: name="high_volatility"
        elif efficiency>=.55: name="uptrend" if b.close>e else "downtrend"
        else: name="range"
        out.append(name)
    return {"labels":out,"changes":[{"ts":bars[i].ts,"from":out[i-1],"to":out[i]} for i in range(1,len(out)) if out[i]!=out[i-1]]}
