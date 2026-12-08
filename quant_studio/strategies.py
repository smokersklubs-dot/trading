"""Reviewed in-tree rule definitions. No downloaded executable code."""
from dataclasses import dataclass
from typing import Callable
from .indicators import ema, rsi, roc, bollinger

@dataclass(frozen=True)
class Strategy:
    id: str
    version: str
    warmup: int
    description: str
    signal: Callable
    parameters: tuple
    source: str = "SKLUBS original implementation of standard rules"

def ema_trend(c, held):
    return ema(c,5)[-1]>ema(c,20)[-1]

def momentum(c, held):
    return roc(c,12)[-1]>0

def rsi_reversion(c, held):
    value=rsi(c,14)[-1]
    return value<55 if held else value<30

def band_reversion(c, held):
    b=bollinger(c,20)
    return c[-1]<b["middle"][-1] if held else c[-1]<b["lower"][-1]

STRATEGIES={s.id:s for s in (
    Strategy("ema_trend","1.0",20,"EMA crossover",ema_trend,(("fast",5),("slow",20))),
    Strategy("momentum","1.0",13,"Positive 12-bar ROC",momentum,(("period",12),)),
    Strategy("rsi_reversion","1.0",15,"RSI mean reversion",rsi_reversion,(("period",14),("entry",30),("exit",55))),
    Strategy("band_reversion","1.0",20,"Bollinger mean reversion",band_reversion,(("period",20),("width",2))),
)}


def prepared_signal(strategy_id,closes):
    """Precompute causal indicator series once; equivalent to prefix callbacks."""
    if strategy_id=="ema_trend":
        a,b=ema(closes,5),ema(closes,20)
        def signal(c,held):
            i=len(c)-1
            return a[i]>b[i]
    elif strategy_id=="momentum":
        a=roc(closes,12)
        def signal(c,held): return a[len(c)-1]>0
    elif strategy_id=="rsi_reversion":
        a=rsi(closes,14)
        def signal(c,held): return a[len(c)-1]<(55 if held else 30)
    elif strategy_id=="band_reversion":
        a=bollinger(closes,20)
        def signal(c,held):
            i=len(c)-1
            return c[-1]<a["middle" if held else "lower"][i]
    else:
        raise ValueError("Unknown strategy")
    return signal
