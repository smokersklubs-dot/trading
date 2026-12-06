"""V4 causal OHLCV indicators. Standard definitions or explicitly named variants."""
from dataclasses import dataclass
from math import isfinite, sqrt, log
from statistics import mean, pstdev
from .indicators import INDICATORS, ema, sma

@dataclass(frozen=True)
class Bar:
    ts:int
    open:float
    high:float
    low:float
    close:float
    volume:float

def validate(bars, interval):
    if not bars or type(interval) is not int or interval<=0: raise ValueError("Invalid dataset")
    for i,b in enumerate(bars):
        if type(b.ts) is not int or b.ts<0 or not all(isfinite(x) for x in (b.open,b.high,b.low,b.close,b.volume)):
            raise ValueError("Nonfinite OHLCV")
        if not 0<b.low<=min(b.open,b.close)<=max(b.open,b.close)<=b.high or b.volume<0:
            raise ValueError("Invalid OHLCV")
        if i and b.ts-bars[i-1].ts!=interval: raise ValueError("Gap or duplicate")

def roll(x,p,f):
    return [None if i+1<p else f(x[i+1-p:i+1]) for i in range(len(x))]

def smooth(x,p,alpha):
    out=[None]*len(x)
    if len(x)>=p:
        out[p-1]=mean(x[:p])
        for i in range(p,len(x)): out[i]=out[i-1]+alpha*(x[i]-out[i-1])
    return out

def div(a,b): return a/b if b else 0.

def _cci_window(w):
    m=mean(w)
    return div(w[-1]-m,.015*mean(abs(x-m) for x in w))

def _ulcer_window(w):
    peak=w[0]; losses=[]
    for x in w:
        peak=max(peak,x)
        losses.append((100*(x/peak-1))**2)
    return sqrt(mean(losses))

def features(bars,interval=3600000,p=14):
    validate(bars,interval)
    if type(p) is not int or not 2<=p<=200: raise ValueError("Invalid period")
    c=[b.close for b in bars]; h=[b.high for b in bars]; l=[b.low for b in bars]; v=[b.volume for b in bars]
    n=len(c); t=[(a+b+d)/3 for a,b,d in zip(h,l,c)]
    tr=[h[0]-l[0]]+[max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(1,n)]
    atr=smooth(tr,p,1/p); mid=sma(c,p); e=ema(c,p)
    hi=roll(h,p,max); lo=roll(l,p,min)
    st=[None if a is None else 100*div(c[i]-b,a-b) for i,(a,b) in enumerate(zip(hi,lo))]
    obv=[0.]; ad=[div(2*c[0]-h[0]-l[0],h[0]-l[0])*v[0]]
    for i in range(1,n):
        obv.append(obv[-1]+v[i]*((c[i]>c[i-1])-(c[i]<c[i-1])))
        ad.append(ad[-1]+div(2*c[i]-h[i]-l[i],h[i]-l[i])*v[i])
    flow=[div(2*b.close-b.high-b.low,b.high-b.low)*b.volume for b in bars]
    vp=[a*b for a,b in zip(t,v)]
    vwap=[None if i+1<p or sum(v[i+1-p:i+1])==0 else sum(vp[i+1-p:i+1])/sum(v[i+1-p:i+1]) for i in range(n)]
    mfi=[None]*n
    for i in range(p,n):
        pos=sum(vp[j] for j in range(i-p+1,i+1) if t[j]>t[j-1])
        neg=sum(vp[j] for j in range(i-p+1,i+1) if t[j]<t[j-1])
        mfi[i]=50. if pos==neg==0 else 100. if neg==0 else 100-100/(1+pos/neg)
    returns=[0.]+[log(c[i]/c[i-1]) for i in range(1,n)]
    vol=roll(returns[1:],p,pstdev); vol=[None]+vol
    # Supertrend: Wilder ATR, recursive final bands; initial bearish direction.
    supertrend=[None]*n; direction=[None]*n; fu=fl=None; bull=False
    for i,a in enumerate(atr):
        if a is None: continue
        u=(h[i]+l[i])/2+3*a; d=(h[i]+l[i])/2-3*a
        if fu is None: fu,fl=u,d
        else:
            fu=u if u<fu or c[i-1]>fu else fu
            fl=d if d>fl or c[i-1]<fl else fl
            if bull and c[i]<fl: bull=False
            elif not bull and c[i]>fu: bull=True
        supertrend[i]=fl if bull else fu; direction[i]=1 if bull else -1
    base={k:f(c) for k,f in INDICATORS.items()}
    extra={
      "ATR":atr,"NATR":[None if a is None else 100*a/c[i] for i,a in enumerate(atr)],
      "Stochastic":st,"WilliamsR":[None if a is None else a-100 for a in st],
      "Donchian":{"upper":hi,"lower":lo,"middle":[None if a is None else (a+b)/2 for a,b in zip(hi,lo)]},
      "RollingVWAP":vwap,"OBV":obv,"ADL":ad,"MFI":mfi,
      "CMF":[None if i+1<p or sum(v[i+1-p:i+1])==0 else sum(flow[i+1-p:i+1])/sum(v[i+1-p:i+1]) for i in range(n)],
      "CCI":roll(t,p,_cci_window),
      "WMA":roll(c,p,lambda w:sum((i+1)*x for i,x in enumerate(w))/(p*(p+1)/2)),
      "StdDev":roll(c,p,pstdev),"ZScore":roll(c,p,lambda w:div(w[-1]-mean(w),pstdev(w))),
      "Momentum":[None if i<p else c[i]-c[i-p] for i in range(n)],
      "LogReturn":[None]+returns[1:],"HistoricalVolatility":vol,
      "VolumeSMA":roll(v,p,mean),"RelativeVolume":[None if i+1<p or sum(v[i+1-p:i+1])==0 else v[i]/mean(v[i+1-p:i+1]) for i in range(n)],
      "PriceChannelWidth":[None if a is None else 100*(a-b)/c[i] for i,(a,b) in enumerate(zip(hi,lo))],
      "Keltner":{"middle":e,"upper":[None if a is None else a+2*b for a,b in zip(e,atr)],"lower":[None if a is None else a-2*b for a,b in zip(e,atr)]},
      "Supertrend":{"line":supertrend,"direction":direction},
      "EfficiencyRatio":[None if i<p else div(abs(c[i]-c[i-p]),sum(abs(c[j]-c[j-1]) for j in range(i-p+1,i+1))) for i in range(n)],
      "UlcerIndex":roll(c,p,_ulcer_window)
    }
    return {**base,**extra}

def fixture(n=360):
    from math import sin
    def price(i): return 100+i*.025+6*sin(i/9)+3*sin(i/23)
    return [Bar(i*3600000,price(i),max(price(i),price(i+1))+0.5,min(price(i),price(i+1))-0.5,price(i+1),100+20*sin(i/7)) for i in range(n)]
