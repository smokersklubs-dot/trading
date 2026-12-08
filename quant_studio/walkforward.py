"""Bounded chronological experiments: independent fold portfolios, no live trading."""
from math import isfinite
from statistics import mean
from paper_engine import Candle,simulate
from .advanced import validate
from .lab import flat,compile_rules

def compile_blocks(data,block):
    if not isinstance(block,dict) or set(block)!={"mode","rules"} or block["mode"] not in ("all","any"):
        raise ValueError("Invalid block")
    rules=block["rules"]
    if not isinstance(rules,list) or not 1<=len(rules)<=8: raise ValueError("1–8 rules required")
    # compile_rules returns an entry condition when held=False.
    checks=[compile_rules(data,r,r) for r in rules]
    def check(closes):
        values=[f(closes,False) for f in checks]
        if any(v is None for v in values): return None
        return all(values) if block["mode"]=="all" else any(values)
    return check

def evaluate(bars,entry,exit,period=14,interval=3600000,**config):
    validate(bars,interval)
    if not 30<=len(bars)<=5000: raise ValueError("30–5000 bars required per experiment")
    data=flat(bars,interval,period)
    a,b=compile_blocks(data,entry),compile_blocks(data,exit)
    def signal(c,held):
        v=b(c) if held else a(c)
        return None if v is None else not v if held else v
    r=simulate([Candle(x.ts,x.open,x.close) for x in bars],signal=signal,warmup=1,interval=interval,**config)
    r["closed_trades"]=sum(x["side"]=="SELL" for x in r["orders"])
    return r

def walkforward(bars,entry,exit,train=180,test=90,periods=(10,14,20),interval=3600000):
    validate(bars,interval)
    if type(train) is not int or type(test) is not int or not 60<=train<=2000 or not 30<=test<=1000:
        raise ValueError("Invalid windows")
    if len(bars)<train+test or len(bars)>5000 or not 1<=len(periods)<=8 or any(type(p) is not int or not 2<=p<=50 for p in periods):
        raise ValueError("Invalid data or grid")
    folds=[]
    for start in range(0,len(bars)-train-test+1,test):
        if len(folds)>=30: break
        cut=start+train; end=cut+test
        candidates=[]
        for p in periods:
            r=evaluate(bars[start:cut],entry,exit,p,interval)
            eligible=r["closed_trades"]>=3 and not r["halted"]
            # descriptive return minus drawdown, not a financial recommendation
            candidates.append({"period":p,"score":r["return_pct"]-r["max_drawdown_pct"],"eligible":eligible})
        eligible=[x for x in candidates if x["eligible"]]
        winner=max(eligible,key=lambda x:x["score"]) if eligible else None
        result=evaluate(bars[cut:end],entry,exit,winner["period"],interval) if winner else None
        folds.append({"train_first":bars[start].ts,"train_last":bars[cut-1].ts,"test_first":bars[cut].ts,"test_last":bars[end-1].ts,
                      "selected":winner,"candidates":candidates,"test":result})
    returns=[f["test"]["return_pct"] for f in folds if f["test"] is not None]
    return {"folds":folds,"evaluated_folds":len(returns),"mean_test_return_pct":mean(returns) if returns else None,
            "note":"Independent fold capital; no compounding; no final untouched holdout."}

def compare_datasets(datasets,entry,exit):
    return [{"dataset":label,"interval_ms":interval,"result":walkforward(bars,entry,exit,interval=interval)}
            for label,bars,interval in datasets]
