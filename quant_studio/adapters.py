"""Explicit offline Freqtrade data exchange and optional TA-Lib reference audit."""
import json
from pathlib import Path
from .advanced import Bar,validate
from .indicators import sma,ema,rsi

def freqtrade_json(path,interval):
    raw=Path(path).read_bytes()
    if len(raw)>100_000_000: raise ValueError("File too large")
    rows=json.loads(raw)
    bars=[Bar(int(t),float(o),float(h),float(l),float(c),float(v)) for t,o,h,l,c,v in rows]
    validate(bars,interval)
    import time
    if bars[-1].ts+interval>int(time.time()*1000): raise ValueError("Unclosed candle")
    return bars

def talib_audit(bars,period=14):
    import numpy as np
    import talib
    c=[b.close for b in bars]; arr=np.array(c,dtype=float)
    pairs={"SMA":(sma(c,period),talib.SMA(arr,timeperiod=period)),
           "EMA":(ema(c,period),talib.EMA(arr,timeperiod=period)),
           "RSI":(rsi(c,period),talib.RSI(arr,timeperiod=period))}
    out={}
    for k,(ours,theirs) in pairs.items():
        diffs=[abs(a-float(b)) for a,b in zip(ours,theirs) if a is not None and np.isfinite(b)]
        out[k]={"matched_samples":len(diffs),"max_abs_error":max(diffs) if diffs else None}
    return out
