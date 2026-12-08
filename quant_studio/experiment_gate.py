"""Operator-approved, development-only declarative research. No arbitrary code execution."""
import hashlib,json,re
from statistics import mean
from .advanced import validate
from .lab import flat
from .factory import validate_proposal
from .walkforward import walkforward
from .os_queue import fingerprint

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def validate_spec(spec,bars,interval):
    if not isinstance(spec,dict) or set(spec)!={"id","scope","hypothesis","train","test","periods","candidates"} or spec["scope"]!="development_only":
        raise ValueError("Invalid experiment schema/scope")
    if not isinstance(spec["id"],str) or not re.fullmatch(r"[a-z0-9-]{1,64}",spec["id"]):raise ValueError("Invalid experiment ID")
    if not isinstance(spec["hypothesis"],str) or not 1<=len(spec["hypothesis"])<=1000:raise ValueError("Invalid hypothesis")
    train,test=spec["train"],spec["test"]
    if type(train) is not int or type(test) is not int or not 60<=train<=2000 or not 30<=test<=1000 or len(bars)<train+test:
        raise ValueError("Invalid development windows")
    periods=spec["periods"]
    if not isinstance(periods,list) or not 1<=len(periods)<=3 or any(type(p) is not int or not 2<=p<=50 for p in periods) or len(set(periods))!=len(periods):
        raise ValueError("Invalid parameter budget")
    c=spec["candidates"]
    if not isinstance(c,list) or not 1<=len(c)<=8:raise ValueError("Candidate budget")
    data=flat(bars,interval)
    for proposal in c:validate_proposal(proposal,data)
    if len({x["id"] for x in c})!=len(c):raise ValueError("Duplicate candidate ID")

def prepare(spec,bars,interval,cutoff):
    validate(bars,interval)
    if type(cutoff) is not int or cutoff%interval:raise ValueError("Invalid development cutoff")
    if bars[-1].ts+interval!=cutoff or len(bars)>5000:raise ValueError("Only a separated development file ending at the cutoff is accepted")
    dev=list(bars)
    validate_spec(spec,dev,interval)
    return dev,{"proposal_sha256":digest(spec),"development_sha256":fingerprint(dev),"cutoff_exclusive":cutoff,"interval_ms":interval,
               "candidate_count":len(spec["candidates"]),"development_count":len(dev),"scope":"development_only"}

def execute(spec,bars,interval,cutoff,approval):
    dev,request=prepare(spec,bars,interval,cutoff)
    if not isinstance(approval,dict) or set(approval)!={"request","operator_reference","decision"} or approval["decision"]!="approved_for_development_simulation" or approval["request"]!=request or not isinstance(approval["operator_reference"],str) or not approval["operator_reference"].strip():
        raise ValueError("Human operator approval missing or does not match exact proposal/data")
    rows=[]
    for c in spec["candidates"]:
        r=walkforward(dev,c["entry"],c["exit"],train=spec["train"],test=spec["test"],periods=tuple(spec["periods"]),interval=interval)
        folds=[f["test"] for f in r["folds"] if f["test"] is not None]
        rows.append({"id":c["id"],"fold_count":len(r["folds"]),"evaluated_folds":len(folds),
                    "mean_return_pct":mean(x["return_pct"] for x in folds) if folds else None,
                    "max_fold_drawdown_pct":max((x["max_drawdown_pct"] for x in folds),default=None),
                    "risk_halts":sum(x["halted"] for x in folds)})
    return {"request":request,"results":rows,"promotion":"human_review_required","note":"Development-only exploratory folds, no final holdout, no automatic strategy selection."}
