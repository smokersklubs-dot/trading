"""Twenty distinct public long/cash rule templates, six fixed windows each."""
import math
import statistics as st

PERIODS=(8,12,16,24,32,48)
GROUPS=(
 ("trend",("momentum","sma_trend")),
 ("cross",("dual_sma","trend_pullback")),
 ("breakout",("donchian","range_breakout")),
 ("volume",("volume_breakout","volume_trend")),
 ("volatility",("band_expansion","quiet_breakout")),
 ("mean_reversion",("band_reversion","rsi_reversion")),
 ("range",("range_reversion","oversold_bounce")),
 ("candles",("inside_break","candle_reversal")),
 ("structure",("higher_lows","channel_mid")),
 ("acceleration",("return_acceleration","range_expansion")),
)
NAMES=tuple(r for _,rs in GROUPS for r in rs)
WARMUP=max(PERIODS)+1

def catalog():
    return [{"id":f"{r}:{n}","rule":r,"window_bars":n,"bot":b}
            for b,rs in GROUPS for r in rs for n in PERIODS]

def flags(history, n):
    # history ends at the last COMPLETED candle; preceding n candles define reference.
    if n not in PERIODS or len(history)!=n+1:
        raise ValueError("rule history")
    p=history[:-1]; t=history[-1]
    c=t[4]; o=t[1]; last=p[-1]; prev=last[4]
    closes=[r[4] for r in p]
    avg=st.mean(closes); sd=st.pstdev(closes)
    half=n//2
    fast=st.mean(closes[-half:]); slow=st.mean(closes[:half])
    top=max(r[2] for r in p); low=min(r[3] for r in p)
    mid=(top+low)/2; width=top-low
    vol=st.mean(r[5] for r in p)
    ranges=[r[2]-r[3] for r in p]
    atr=st.mean(ranges); cur_range=t[2]-t[3]
    changes=[b-a for a,b in zip(closes,closes[1:]+[c])]
    up=sum(max(0,x) for x in changes); down=sum(max(0,-x) for x in changes)
    rsi=100*up/(up+down) if up+down else 50
    positive=c>closes[0]
    green=c>o
    rising=fast>slow
    high_vol=vol>0 and t[5]>1.5*vol
    inside=last[2]<p[-2][2] and last[3]>p[-2][3]
    first_change=closes[half-1]/closes[0]-1
    second_change=c/closes[half-1]-1
    rules=(
      (positive,positive),
      (c>avg,c>avg),
      (fast>slow and c>fast,fast>slow),
      (rising and prev<fast and c>prev and c>slow,c>slow),
      (c>top,c>min(r[3] for r in p[-half:])),
      (width>0 and c>top+.1*width,c>mid),
      (c>top and high_vol,c>mid),
      (high_vol and c>avg and green,c>avg),
      (sd>0 and c>avg+2*sd,c>avg),
      (atr>0 and st.mean(ranges[-half:])<.7*st.mean(ranges[:half]) and c>top,c>mid),
      (sd>0 and c<avg-2*sd,c<avg),
      (rsi<30,rsi<55),
      (width>0 and c<low+.2*width,c<mid),
      (sd>0 and prev<avg-sd and c>prev,c<avg),
      (inside and c>last[2],c>last[3]),
      (last[4]<last[1] and green and c>last[1] and o<last[4],c>avg),
      (min(r[3] for r in p[-half:])>min(r[3] for r in p[:half]) and c>fast,c>fast),
      (width>0 and c>mid+.2*width,c>mid),
      (second_change>max(0,first_change) and c>fast,c>avg),
      (atr>0 and cur_range>2*atr and green and c>last[2],c>fast),
    )
    return tuple(int(bool(e))+2*int(bool(k)) for e,k in rules)

def build(rows):
    # Byte per bar/candidate, computed causally. No future-derived thresholds.
    out={}
    for n in PERIODS:
        buffers=[bytearray(len(rows)) for _ in NAMES]
        for i in range(n+1,len(rows)):
            for buf,v in zip(buffers,flags(rows[i-n-1:i],n)):
                buf[i]=v
        out.update({f"{name}:{n}":b for name,b in zip(NAMES,buffers)})
    return out
