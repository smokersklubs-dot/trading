"""Decision context: market regime, volatility and correlation from CLOSED bars only.

Every function reads rows[:i] (bars strictly before the bar being traded at its open).
Nothing here forecasts a return: evidence comes from the in-sample development window
used by the learning engine and is labelled as such.
"""
import math,statistics as st
from market_v20.tournament import regimes,INITIAL

def _rets(rows,i,n):
    c=[r[4] for r in rows[i-n-1:i]]
    return [math.log(b/a) for a,b in zip(c,c[1:])]

def regime(rows,i,interval,tail):
    """Same labels as the V20 tournament (bull, bear, range, high_volatility, crash_proxy)."""
    if tail<22 or i<21:return None
    # regimes() labels index k from rows[k-21:k]; the trailing dummy row is never read.
    return regimes(rows[i-21:i]+[rows[i-1]],interval)[-1]

def vol_ratio(rows,i,tail,short=20,long=120):
    """Recent realised volatility relative to its longer baseline; None if history is short."""
    if tail<long+1 or i<long+1:return None
    lo=st.pstdev(_rets(rows,i,long))
    return None if lo<=0 else st.pstdev(_rets(rows,i,short))/lo

def correlation(a,b,i,tail,n=60):
    if tail<n+1 or i<n+1:return None
    x=_rets(a,i,n);y=_rets(b,i,n)
    sx,sy=st.pstdev(x),st.pstdev(y)
    if sx<=0 or sy<=0:return None
    mx,my=sum(x)/n,sum(y)/n
    return sum((p-mx)*(q-my) for p,q in zip(x,y))/(n*sx*sy)

def evidence(normal,stress,window):
    """In-sample development evidence for a selected variant (never a forecast)."""
    m=normal["metrics"];notional=INITIAL/2          # V20 simulate: one slot per symbol, capacity 1
    r=lambda v:None if v is None else round(v,6)
    return {"basis":"in_sample_development_window","window":window,
            "return_pct":r(normal["return_pct"]),"stress_return_pct":r(stress["return_pct"]),
            "max_drawdown_pct":r(max(normal["max_drawdown_pct"],stress["max_drawdown_pct"])),
            "closed_trades":m["closed_trades"],"win_rate_pct":r(m["win_rate_pct"]),
            "profit_factor":r(m["profit_factor"]),
            "net_per_trade_pct":r(None if m["expectancy_eur"] is None else 100*m["expectancy_eur"]/notional),
            "average_loss_pct":r(None if m["average_loss_eur"] is None else 100*m["average_loss_eur"]/notional),
            "regime_bar_bps":{k:r(v["mean_bar_return_bps"]) for k,v in normal["regimes"].items()},
            "regime_bars":{k:v["bars"] for k,v in normal["regimes"].items()}}

def regime_unfavourable(ev,label,min_bars):
    """True only when the variant LOST in this regime over enough in-sample bars."""
    if not ev or not label:return False
    bars=ev.get("regime_bars",{}).get(label,0);bps=ev.get("regime_bar_bps",{}).get(label)
    return bars>=min_bars and bps is not None and bps<0
