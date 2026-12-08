"""Bounded deterministic hypothesis generation; no arbitrary downloaded code."""
from itertools import product
from concurrent.futures import ProcessPoolExecutor
from .walkforward import walkforward,compile_blocks
from .lab import flat

def proposals(limit=12):
    if type(limit) is not int or not 1<=limit<=24: raise ValueError("Invalid proposal budget")
    entries=[("RSI","<",30),("ZScore","<",-1.5),("CCI","<",-100),("MFI","<",20)]
    filters=[("RelativeVolume",">",.8),("EfficiencyRatio","<",.65),("close",">","RollingVWAP")]
    exits=[("RSI",">",55),("ZScore",">",0)]
    return [{"id":f"factory-{i+1:02}","entry":{"mode":"all","rules":[list(e),list(f)]},"exit":{"mode":"any","rules":[list(x)]}}
            for i,(e,f,x) in enumerate(product(entries,filters,exits))][:limit]

def validate_proposal(candidate,data):
    if not isinstance(candidate,dict) or set(candidate)!={"id","entry","exit"} or not isinstance(candidate["id"],str) or not 1<=len(candidate["id"])<=64:
        raise ValueError("Invalid candidate schema")
    compile_blocks(data,candidate["entry"]);compile_blocks(data,candidate["exit"])
    return candidate

def _job(args):
    bars,interval,candidate=args
    try:
        r=walkforward(bars,candidate["entry"],candidate["exit"],interval=interval)
        return {"id":candidate["id"],"status":"completed","result":r}
    except (ValueError,TypeError,KeyError,OverflowError) as e:
        return {"id":candidate["id"],"status":"rejected","reason":str(e)[:200]}

def farm(bars,candidates,interval=3600000,workers=2):
    if type(workers) is not int or not 1<=workers<=4 or not 1<=len(candidates)<=24 or not 270<=len(bars)<=5000:
        raise ValueError("Research budget exceeded")
    data=flat(bars,interval)
    candidates=[validate_proposal(c,data) for c in candidates]
    if len({c["id"] for c in candidates})!=len(candidates): raise ValueError("Duplicate candidate ID")
    jobs=[(bars,interval,c) for c in candidates]
    if workers==1: return list(map(_job,jobs))
    with ProcessPoolExecutor(max_workers=workers) as pool: return list(pool.map(_job,jobs))
