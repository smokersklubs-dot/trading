"""Fixed-strategy chronological evaluation; never select a winner using evaluation data."""
from math import isfinite
from .lab import ranking
from .advanced import validate

def reference(bars,capital=10000.,exposure=.10,fee=.001,slippage=.0005):
    q=capital*exposure/(bars[0].open*(1+slippage)*(1+fee))
    cash=capital*(1-exposure)
    peak=capital; dd=0.
    for b in bars:
        for price in (b.open,b.close):
            e=cash+q*price;peak=max(peak,e);dd=max(dd,1-e/peak)
    return {"cash_return_pct":0.,"buy_hold_initial_exposure_pct":100*exposure,
            "buy_hold_return_pct":100*((cash+q*bars[-1].close)/capital-1),
            "buy_hold_drawdown_pct":100*dd,"note":f"{100*exposure:g}% initial allocation, same entry fee/slippage, no exit, no risk halt; exposure drifts."}

def compare(items):
    if not 2<=len(items)<=8:raise ValueError("2–8 datasets required")
    labels=[i[0] for i in items]
    if len(set(labels))!=len(labels):raise ValueError("Duplicate dataset")
    intervals={m["interval_ms"] for _,_,m in items}
    quotes={m["quote"] for _,_,m in items}
    if len(intervals)!=1 or len(quotes)!=1:raise ValueError("Compare common quote and interval separately")
    interval=next(iter(intervals))
    for _,bars,_ in items:validate(bars,interval)
    start=max(b[0].ts for _,b,_ in items);end=min(b[-1].ts for _,b,_ in items)
    count=(end-start)//interval+1
    if not 120<=count<=5000:raise ValueError("Select common period of 120–5000 candles")
    split=count*7//10
    result=[]
    for ident,bars,meta in items:
        common=[b for b in bars if start<=b.ts<=end]
        if len(common)!=count or common[0].ts!=start or common[-1].ts!=end:raise ValueError("Non-aligned series")
        development=common[:split];evaluation=common[split:]
        # No optimization; fixed 20 definitions evaluated in both segments.
        d=ranking(development,interval);e=ranking(evaluation,interval)
        result.append({"dataset":ident,"source":meta,"development":sorted(d,key=lambda x:x["id"]),
            "evaluation":sorted(e,key=lambda x:x["id"]),"evaluation_baseline":reference(evaluation),
            "evaluation_loss_count":sum(x["return_pct"]<0 for x in e),"evaluation_risk_halts":sum(x["halted"] for x in e)})
    return {"mode":"fixed_strategy_descriptive_research","interval_ms":interval,"first":start,"last":end,"count_per_dataset":count,
            "development_count":split,"evaluation_count":count-split,"evaluation_first":start+split*interval,
            "config":{"capital":10000,"fee":.001,"slippage":.0005,"entry_exposure":.10,"drawdown_halt":.05},
            "warning":"Fixed rules, fresh portfolios and warmup in each split. No untouched final holdout, no recommendation or profitability proof. Composite prices are not execution quotes.",
            "datasets":result}
