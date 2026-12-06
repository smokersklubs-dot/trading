"""Causal indicators aligned to input close prices; None during warmup."""
from math import isfinite, sqrt
from statistics import mean

def _check(values, period):
    if type(period) is not int or period<1 or any(not isfinite(x) or x<=0 for x in values):
        raise ValueError("Invalid period or close price")

def sma(values, period=20):
    _check(values,period)
    return [None if i+1<period else mean(values[i+1-period:i+1]) for i in range(len(values))]

def ema(values, period=20):
    _check(values,period)
    result=[None]*len(values)
    if len(values)>=period:
        result[period-1]=mean(values[:period])
        alpha=2/(period+1)
        for i in range(period,len(values)):
            result[i]=alpha*values[i]+(1-alpha)*result[i-1]
    return result

def rsi(values, period=14):
    _check(values,period)
    result=[None]*len(values)
    if len(values)<=period: return result
    changes=[b-a for a,b in zip(values,values[1:])]
    gain=mean(max(d,0) for d in changes[:period])
    loss=mean(max(-d,0) for d in changes[:period])
    for i in range(period,len(values)):
        if i>period:
            d=changes[i-1]
            gain=(gain*(period-1)+max(d,0))/period
            loss=(loss*(period-1)+max(-d,0))/period
        result[i]=50. if gain==loss==0 else 100. if loss==0 else 100-100/(1+gain/loss)
    return result

def roc(values, period=12):
    _check(values,period)
    return [None if i<period else 100*(v/values[i-period]-1) for i,v in enumerate(values)]

def bollinger(values, period=20, width=2.):
    _check(values,period)
    if not isfinite(width) or width<=0: raise ValueError("Invalid width")
    middle=sma(values,period)
    upper=[]; lower=[]
    for i,m in enumerate(middle):
        dev=None if m is None else sqrt(mean((v-m)**2 for v in values[i+1-period:i+1]))
        upper.append(None if dev is None else m+width*dev)
        lower.append(None if dev is None else m-width*dev)
    return {"middle":middle,"upper":upper,"lower":lower}

def macd(values, fast=12, slow=26, signal=9):
    _check(values,fast); _check(values,slow); _check(values,signal)
    if fast>=slow: raise ValueError("fast must be < slow")
    f,s=ema(values,fast),ema(values,slow)
    line=[None if b is None else a-b for a,b in zip(f,s)]
    valid=line[slow-1:]
    sig=[None]*len(values)
    if len(valid)>=signal:
        start=slow+signal-2
        sig[start]=mean(valid[:signal])
        alpha=2/(signal+1)
        for i in range(start+1,len(values)): sig[i]=alpha*line[i]+(1-alpha)*sig[i-1]
    return {"line":line,"signal":sig,"histogram":[None if b is None else a-b for a,b in zip(line,sig)]}

INDICATORS={"SMA":sma,"EMA":ema,"RSI":rsi,"ROC":roc,"Bollinger":bollinger,"MACD":macd}
