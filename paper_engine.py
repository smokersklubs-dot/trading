"""Offline, single-asset spot backtest. No exchange order API."""
from dataclasses import dataclass
from math import isfinite
from statistics import mean

@dataclass(frozen=True)
class Candle:
    ts: int
    open: float
    close: float

def simulate(candles, capital=10000., fast=5, slow=20, fee=.001,
             slippage=.0005, exposure=.10, max_drawdown=.05, interval=3600000, signal=None, warmup=None, audit=False):
    if not (isfinite(capital) and capital>0 and 1<=fast<slow and
            0<=fee<1 and 0<=slippage<1 and 0<exposure<=1 and
            0<max_drawdown<1 and interval>0):
        raise ValueError("Invalid configuration")
    warmup = slow if warmup is None else warmup
    if not isinstance(warmup,int) or warmup<1:
        raise ValueError('Invalid warmup')
    if len(candles)<warmup+1:
        raise ValueError("Insufficient candles")
    for i,c in enumerate(candles):
        if not all(isfinite(p) and p>0 for p in (c.open,c.close)):
            raise ValueError("Invalid price")
        if i and c.ts-candles[i-1].ts!=interval:
            raise ValueError("Missing or duplicate candle")
    cash, qty, peak, dd, fees=capital,0.,capital,0.,0.
    halted=False
    risk_event=None
    pending=None
    closes=[]
    ledger=[]
    curve=[]
    for c in candles:
        # Open is observed before fill; signals use only previous closes.
        equity=cash+qty*c.open
        peak=max(peak,equity)
        dd=max(dd,1-equity/peak)
        if audit and not halted and dd>=max_drawdown:
            risk_event=dict(ts=c.ts,stage="open",equity=equity,peak=peak,drawdown_pct=100*dd,exposure_pct=100*qty*c.open/equity)
        halted=halted or dd>=max_drawdown
        action="SELL" if halted and qty>0 else pending
        if action=="BUY" and not halted and qty==0:
            price=c.open*(1+slippage)
            budget=min(cash,equity*exposure)
            units=budget/(price*(1+fee))
            commission=units*price*fee
            cash-=units*price+commission
            qty+=units
            fees+=commission
            ledger.append(dict(ts=c.ts,side="BUY",price=price,qty=units,fee=commission))
        elif action=="SELL" and qty>0:
            price=c.open*(1-slippage)
            commission=qty*price*fee
            cash+=qty*price-commission
            fees+=commission
            ledger.append(dict(ts=c.ts,side="SELL",price=price,qty=qty,fee=commission))
            qty=0.
        equity=cash+qty*c.close
        peak=max(peak,equity)
        dd=max(dd,1-equity/peak)
        if audit and not halted and dd>=max_drawdown:
            risk_event=dict(ts=c.ts,stage="close",equity=equity,peak=peak,drawdown_pct=100*dd,exposure_pct=100*qty*c.close/equity)
        halted=halted or dd>=max_drawdown
        curve.append(dict(ts=c.ts,equity=equity))
        closes.append(c.close)
        pending=None
        if len(closes)>=warmup and not halted:
            bullish=(mean(closes[-fast:])>mean(closes[-slow:])) if signal is None else signal(tuple(closes), qty>0)
            if bullish is None: continue
            if type(bullish) is not bool: raise ValueError('Invalid signal')
            if bullish and qty==0: pending="BUY"
            if not bullish and qty>0: pending="SELL"
    result=dict(mode="paper_backtest",initial=capital,cash=cash,position=qty,
                equity=equity,return_pct=100*(equity/capital-1),
                max_drawdown_pct=100*dd,fees=fees,halted=halted,
                benchmark_pct=100*(candles[-1].close/candles[0].open-1),
                orders=ledger,curve=curve)
    if audit: result['risk_event']=risk_event
    return result
