"""Static allocation replay, synchronized data, no live trading or dynamic allocation."""
from math import isfinite,log,sqrt
from statistics import mean,pstdev,correlation
from .advanced import validate

def aligned(datasets,interval):
    if not 2<=len(datasets)<=8: raise ValueError("2–8 assets required")
    values=list(datasets.values())
    for bars in values: validate(bars,interval)
    dates=[b.ts for b in values[0]]
    if any([b.ts for b in bars]!=dates for bars in values[1:]): raise ValueError("Timestamp mismatch")
    if len(dates)<3: raise ValueError("Insufficient bars")
    return dates

def intelligence(datasets,interval):
    aligned(datasets,interval)
    returns={k:[log(b.close/a.close) for a,b in zip(v,v[1:])] for k,v in datasets.items()}
    return {"volatility_per_bar":{k:pstdev(v) for k,v in returns.items()},
            "correlation":{k:{j:correlation(a,b) if pstdev(a)>0 and pstdev(b)>0 else None for j,b in returns.items()} for k,a in returns.items()}}

def simulate_portfolio(datasets,weights,interval,capital=10000.,fee=.001,slippage=.0005):
    dates=aligned(datasets,interval)
    if set(weights)!=set(datasets) or not all(type(w) in (float,int) and isfinite(w) and 0<=w<=1 for w in weights.values()) or sum(weights.values())>1+1e-12:
        raise ValueError("Invalid weights")
    if not (isfinite(capital) and capital>0 and 0<=fee<1 and 0<=slippage<1): raise ValueError("Invalid costs")
    cash=capital*(1-sum(weights.values()))
    units={k:capital*weights[k]/(v[0].open*(1+slippage)*(1+fee)) for k,v in datasets.items()}
    peak=capital; dd=0;curve=[]
    for i,ts in enumerate(dates):
        equity=cash+sum(units[k]*v[i].close for k,v in datasets.items())
        peak=max(peak,equity); dd=max(dd,1-equity/peak)
        curve.append({"ts":ts,"equity":equity})
    return {"initial":capital,"equity":equity,"return_pct":100*(equity/capital-1),"max_drawdown_pct":100*dd,
            "cash":cash,"units":units,"initial_fees":capital*sum(weights.values())*fee/(1+fee),"curve":curve,
            "note":"Static initial allocation; mark-to-close; no rebalance or liquidation."}

def stress(datasets,result,shocks):
    if set(shocks)!=set(datasets) or any(type(x) not in (int,float) or not isfinite(x) or not -1<=x<=5 for x in shocks.values()):
        raise ValueError("Invalid shock")
    value=result["cash"]+sum(result["units"][k]*v[-1].close*(1+shocks[k]) for k,v in datasets.items())
    return {"equity_after_shock":value,"change_pct":100*(value/result["equity"]-1),"scenario":shocks}

def replay(bars,interval,start=0,limit=100):
    validate(bars,interval)
    if type(start) is not int or type(limit) is not int or not 0<=start<len(bars) or not 1<=limit<=500: raise ValueError("Invalid replay window")
    for i in range(start,min(start+limit,len(bars))):
        # Caller only gets the observed candle, never subsequent candles.
        b=bars[i]
        yield {"index":i,"available_at":b.ts+interval,"bar":{"ts":b.ts,"open":b.open,"high":b.high,"low":b.low,"close":b.close,"volume":b.volume}}
