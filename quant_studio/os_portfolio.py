"""Scheduled allocation simulation, next-open rebalancing, no real orders."""
from math import isfinite
from .portfolio import aligned

def rebalance(datasets,weights,interval,every=30,capital=10000.,fee=.001,slippage=.0005):
    dates=aligned(datasets,interval)
    if type(every) is not int or not 1<=every<=365:raise ValueError("Invalid rebalance interval")
    if set(weights)!=set(datasets) or any(type(w) not in (int,float) or not isfinite(w) or w<0 or w>1 for w in weights.values()) or sum(weights.values())>1:
        raise ValueError("Invalid weights")
    if not (isfinite(capital) and capital>0 and 0<=fee<1 and 0<=slippage<1):raise ValueError("Invalid costs")
    cash=capital; units={k:0. for k in datasets};curve=[];ledger=[];peak=capital;dd=0
    for i,ts in enumerate(dates):
        prices={k:v[i].open for k,v in datasets.items()}
        equity=cash+sum(units[k]*prices[k] for k in units)
        peak=max(peak,equity);dd=max(dd,1-equity/peak)
        if i%every==0:
            # Target weights fixed in advance. Sell before buy. Budget scales buys to cash.
            targets={k:equity*weights[k]/prices[k] for k in units}
            for k in sorted(units):
                q=max(0.,units[k]-targets[k])
                if q>1e-12:
                    p=prices[k]*(1-slippage);cost=q*p*fee
                    cash+=q*p-cost;units[k]-=q;ledger.append({"ts":ts,"asset":k,"side":"SELL","qty":q,"fee":cost})
            needs={k:max(0.,targets[k]-units[k]) for k in units}
            total=sum(needs[k]*prices[k]*(1+slippage)*(1+fee) for k in units)
            scale=min(1.,cash/total) if total>0 else 0.
            for k in sorted(units):
                q=needs[k]*max(0.,scale)
                if q>1e-12:
                    p=prices[k]*(1+slippage);cost=q*p*fee
                    cash-=q*p+cost;units[k]+=q;ledger.append({"ts":ts,"asset":k,"side":"BUY","qty":q,"fee":cost})
        equity=cash+sum(units[k]*v[i].close for k,v in datasets.items())
        peak=max(peak,equity);dd=max(dd,1-equity/peak)
        curve.append({"ts":ts,"equity":equity})
    return {"initial":capital,"equity":equity,"return_pct":100*(equity/capital-1),"max_drawdown_pct":100*dd,
            "cash":cash,"units":units,"curve":curve,"orders":ledger,"fees":sum(x["fee"] for x in ledger),
            "note":"Scheduled target-weight rebalancing; no adaptive optimizer or live execution."}
