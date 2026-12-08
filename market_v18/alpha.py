"""V18 research contract and conservative synthetic daily-return screen.

All calculations are analytical, not order execution. No external I/O or model calls.
The operator must reserve genuinely fresh data and record all prior trials separately.
"""
import datetime as dt
import hashlib
import json
import math
import random
import statistics as st

ENGINE = "v18-alpha-screen-1"
FAMILIES = {
    "momentum": ("lookback_minutes", [15,30,45,60,90,120,180,240,480,1440]),
    "mean_reversion": ("lookback_minutes", [5,10,15,20,30,45,60,90,120,240]),
    "liquidation_rebound": ("confirmation_seconds", [15,30,45,60,90,120,180,300,600,900]),
    "volume_breakout": ("lookback_minutes", [5,10,15,20,30,45,60,90,120,240]),
    "volatility_expansion": ("lookback_minutes", [5,10,15,20,30,45,60,90,120,240]),
    "order_imbalance": ("lookback_seconds", [1,2,3,5,8,10,15,20,30,60]),
    "news_event": ("reaction_window_minutes", [1,2,5,10,15,30,60,120,240,1440]),
    "funding_extremes": ("lookback_hours", [1,2,3,4,6,8,12,16,24,48]),
    "pairs_residual": ("lookback_hours", [1,2,3,4,6,8,12,24,48,72]),
    "spot_future_basis": ("lookback_hours", [1,2,3,4,6,8,12,24,48,72]),
    "passive_market_making": ("quote_lifetime_seconds", [1,2,3,5,8,10,15,20,30,60]),
    "cross_venue_spread": ("observation_window_seconds", [1,2,3,5,8,10,15,20,30,60]),
}
REQUIRED = {
    "momentum": ["closed_bars"], "mean_reversion": ["closed_bars"],
    "liquidation_rebound": ["liquidations","trades","l2","open_interest"],
    "volume_breakout": ["closed_bars","trades"],
    "volatility_expansion": ["closed_bars"],
    "order_imbalance": ["l2","trades"],
    "news_event": ["first_seen_news","closed_bars"],
    "funding_extremes": ["announced_funding","open_interest","closed_bars"],
    "pairs_residual": ["synchronized_bars","point_in_time_universe"],
    "spot_future_basis": ["synchronized_quotes","funding","contract_metadata"],
    "passive_market_making": ["l2","trades","queue_model","latency"],
    "cross_venue_spread": ["synchronized_quotes","venue_costs","latency"],
}
MIN_DAYS, MAX_DAYS, MAX_BATCH = 180, 730, 12
REPS, BLOCKS, ALPHA, SEED = 8191, (5, 10, 20), 0.05, 1801
FENCES = {"source":"synthetic_fixture","live_orders":False,"live_connected":False,
          "execution_allowed":False,"promotion_allowed":False,"paid_data_api":False,
          "paid_ai_calls":0,"independent_review_completed":False}

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()

def catalog():
    return [{"id":f"{family}:{i:02d}", "family":family, "parameters":{param:value},
             "required_data":REQUIRED[family], "status":"hypothesis_only",
             "execution_allowed":False}
            for family,(param,values) in FAMILIES.items()
            for i,value in enumerate(values,1)]

def plan(start, days, candidates, total_trials):
    if not isinstance(start,str):
        raise ValueError("ISO UTC day required")
    parsed=dt.date.fromisoformat(start)
    if parsed.isoformat()!=start:
        raise ValueError("Canonical ISO UTC day required")
    if type(days) is not int or not MIN_DAYS<=days<=MAX_DAYS:
        raise ValueError("Sample day budget")
    parsed+dt.timedelta(days=days-1)
    ids={c["id"] for c in catalog()}
    if not isinstance(candidates,list) or not 1<=len(candidates)<=MAX_BATCH:
        raise ValueError("Batch budget")
    if any(not isinstance(c,str) or c not in ids for c in candidates) or len(set(candidates))!=len(candidates):
        raise ValueError("Unknown or duplicate candidate")
    if type(total_trials) is not int or not len(ids)<=total_trials<=10000:
        raise ValueError("Multiplicity budget must include the complete catalog and prior trials")
    return {"engine":ENGINE,"start":start,"days":days,"candidates":sorted(candidates),
            "total_trials":total_trials,"benchmark":"fixed_synthetic_reference",
            "block_days":list(BLOCKS),"replicates":REPS,"seed":SEED,
            "alpha":ALPHA,"stress_cost_multiplier":2,**FENCES}

def validate_plan(spec):
    if not isinstance(spec,dict):
        raise ValueError("Plan shape")
    try:
        expected=plan(spec["start"],spec["days"],spec["candidates"],spec["total_trials"])
    except (KeyError,TypeError,OverflowError) as e:
        raise ValueError("Plan shape") from e
    if digest(expected)!=digest(spec):
        raise ValueError("Plan contract changed")
    return expected

def proposal(spec, response):
    """Treat RD-Agent/Claude/Codex text as untrusted; no import, code or execution."""
    spec=validate_plan(spec)
    if not isinstance(response,dict) or set(response)!={"schema","plan_id","candidate","rationale"}:
        raise ValueError("Proposal schema")
    if type(response["schema"]) is not int or response["schema"]!=1 or response["plan_id"]!=digest(spec):
        raise ValueError("Proposal schema or plan ID")
    if response["candidate"] not in spec["candidates"]:
        raise ValueError("Outside registered batch")
    r=response["rationale"]
    if not isinstance(r,str) or not 1<=len(r.strip())<=500:
        raise ValueError("Rationale budget")
    return {"proposal_id":digest(response),"candidate":response["candidate"],
            "status":"human_review_required",**FENCES}

def scalar(value, low=-1.0, high=1.0):
    if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
        raise ValueError("Invalid daily fraction")
    return float(value)

def metrics(values):
    equity=peak=1.0
    dd=0.0
    for v in values:
        if v<=-1:
            raise ValueError("Invalid equity path")
        equity*=1+v
        peak=max(peak,equity)
        dd=max(dd,1-equity/peak)
    sigma=st.stdev(values)
    return {"return_pct":100*(equity-1),"max_drawdown_pct":100*dd,
            "daily_mean_bps":10000*st.mean(values),
            "annualized_sharpe_365_iid_descriptive":math.sqrt(365)*st.mean(values)/sigma if sigma>1e-12 else None}

def bootstrap_p(values, block):
    """Approximate one-sided centered circular block bootstrap of mean > 0.

    Fixed block sizes; take worst p across them. Degenerate samples fail closed.
    """
    n=len(values)
    observed=st.mean(values)
    if observed<=0 or st.stdev(values)<=1e-12:
        return 1.0
    centered=[x-observed for x in values]
    doubled=centered+centered
    prefix=[0.]
    for x in doubled:
        prefix.append(prefix[-1]+x)
    sums=[prefix[i+block]-prefix[i] for i in range(n)]
    count, remainder=divmod(n,block)
    tails=[prefix[i+remainder]-prefix[i] for i in range(n)] if remainder else None
    rng=random.Random(SEED+block)
    exceed=0
    threshold=observed*n
    for _ in range(REPS):
        draw=sum(sums[rng.randrange(n)] for _ in range(count))
        if tails is not None:
            draw+=tails[rng.randrange(n)]
        exceed+=draw>=threshold
    return (exceed+1)/(REPS+1)

def screen(spec, approved_id, data):
    spec=validate_plan(spec)
    if approved_id!=digest(spec):
        raise ValueError("Plan hash mismatch")
    if not isinstance(data,dict) or set(data)!={"source","rows"} or data["source"]!="synthetic_fixture":
        raise ValueError("Synthetic input only")
    rows=data["rows"]
    if not isinstance(rows,list) or len(rows)!=spec["days"]:
        raise ValueError("Incomplete daily coverage")
    candidates=spec["candidates"]
    collected={c:([],[]) for c in candidates}
    benchmark=[]
    start=dt.date.fromisoformat(spec["start"])
    for i,row in enumerate(rows):
        if not isinstance(row,dict) or set(row)!={"day","benchmark_net","candidates"}:
            raise ValueError("Daily row shape")
        if row["day"]!=(start+dt.timedelta(days=i)).isoformat():
            raise ValueError("Missing or out-of-order day")
        benchmark.append(scalar(row["benchmark_net"],-.99))
        vals=row["candidates"]
        if not isinstance(vals,dict) or set(vals)!=set(candidates):
            raise ValueError("All registered candidates must be reported")
        for c in candidates:
            v=vals[c]
            if not isinstance(v,dict) or set(v)!={"gross","cost"}:
                raise ValueError("Daily gross/cost required")
            gross=scalar(v["gross"],-.99)
            cost=scalar(v["cost"],0,1)
            if gross-2*cost<=-1:
                raise ValueError("Invalid stressed equity path")
            collected[c][0].append(gross-cost)
            collected[c][1].append(gross-2*cost)
    result=[]
    bm=metrics(benchmark)
    for c in candidates:
        net,stress=collected[c]
        m,s=metrics(net),metrics(stress)
        excess=[a-b for a,b in zip(stress,benchmark)]
        ps={str(b):{"cash":bootstrap_p(stress,b),"benchmark":bootstrap_p(excess,b)} for b in BLOCKS}
        adjusted=min(1.,spec["total_trials"]*max(p for group in ps.values() for p in group.values()))
        reasons=[]
        if m["return_pct"]<=0 or s["return_pct"]<=0:
            reasons.append("nonpositive_net_or_cost_stress")
        if s["return_pct"]<=bm["return_pct"]:
            reasons.append("below_benchmark_under_cost_stress")
        if max(m["max_drawdown_pct"],s["max_drawdown_pct"])>=10:
            reasons.append("drawdown_limit")
        if adjusted>ALPHA:
            reasons.append("insufficient_adjusted_evidence")
        result.append({"candidate":c,"days":spec["days"],"net":m,"double_cost_same_path":s,
                       "block_p_values":ps,"bonferroni_upper_p":adjusted,"reasons":reasons,
                       "screen_result":"synthetic_screen_pass" if not reasons else "rejected",
                       "execution_allowed":False,"promotion_allowed":False})
    return {"plan_id":approved_id,"input_sha256":digest(data),"plan":spec,"benchmark":bm,
            "results":result,"status":"synthetic_evidence_only",**FENCES,
            "limitations":["Synthetic returns are not computed market fills.",
                "Bootstrap is approximate and assumes local stationarity; block sensitivity is not a guarantee.",
                "Double costs on the same path do not rerun fills or strategy behavior.",
                "Trial count and plan creation time require external independent provenance. No independent signoff."]}

def demo():
    """Fabricated known-effect and cost-trap examples, never strategy performance."""
    spec=plan("2024-01-01",180,["momentum:01","mean_reversion:01","volume_breakout:01"],120)
    rng=random.Random(SEED)
    rows=[]
    start=dt.date.fromisoformat(spec["start"])
    for i in range(spec["days"]):
        noise=rng.uniform(-.003,.003)
        rows.append({"day":(start+dt.timedelta(days=i)).isoformat(),"benchmark_net":noise,
                     "candidates":{
                         "momentum:01":{"gross":.002+noise+rng.uniform(-.0002,.0002),"cost":.0002},
                         "mean_reversion:01":{"gross":noise,"cost":.0002},
                         "volume_breakout:01":{"gross":.0007+noise*.1,"cost":.0005}}})
    return screen(spec,digest(spec),{"source":"synthetic_fixture","rows":rows})
