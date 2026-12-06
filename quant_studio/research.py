"""Deterministic comparative research over synthetic or caller-provided data."""
from math import sin
from decimal import Decimal
from paper_engine import Candle, simulate
from .strategies import STRATEGIES,prepared_signal
from .indicators import INDICATORS

def fixture(n=360):
    def price(i): return 100+i*.025+6*sin(i/9)+3*sin(i/23)
    return [Candle(i*3600000,price(i),price(i+1)) for i in range(n)]

def compare(candles, ids=None, **config):
    ids=list(STRATEGIES) if ids is None else ids
    results={}
    for id in ids:
        s=STRATEGIES[id]
        results[id]=simulate(candles,signal=prepared_signal(id,[b.close for b in candles]),warmup=s.warmup,**config)
    return results

def holdout(candles, fraction=.7, **config):
    if not .5<=fraction<=.8: raise ValueError("Invalid split")
    cut=int(Decimal(len(candles))*Decimal(str(fraction)))
    # Independent portfolios, warmup inside each segment; no parameter selection.
    return {"split":cut,"development":compare(candles[:cut],**config),
            "holdout":compare(candles[cut:],**config)}

def report():
    c=fixture()
    closes=[v.close for v in c]
    return {"source":"synthetic fixture; not market data","closes":closes,"opens":[v.open for v in c],
            "indicators":{k:f(closes) for k,f in INDICATORS.items()},
            "strategies":[{"id":s.id,"version":s.version,"description":s.description,"parameters":dict(s.parameters),"source":s.source} for s in STRATEGIES.values()],
            "results":compare(c),"validation":holdout(c)}
