"""Preregistered expanding chronological selection over actual V9/V11 signal outputs.

Only synthetic source in V14. No held-out score, no changes to V13 risk/execution.
"""
import math
from collections import Counter
from decimal import Decimal as D
from market_v8.events import NS
from market_v8.store import verify
from market_v9.scanner import scan,ENGINE as SCAN_ENGINE,CONFIG as SCAN_CONFIG
from market_v9.journal import digest,persist
from market_v11.features import build,PERIODS,REQUIRED
from market_v11.portfolio import HOLD,RISK
from market_v13.engine import simulate,PROFILES,ENGINE as EXEC_ENGINE,WAIT_NS,TTL_NS,ALLOC_BPS,PRIORITY
from quant_studio.multi_bot_v12 import GLOBAL_BUDGET,GLOBAL_EXPOSURE,SYMBOL_CAP,MAX_DD,INITIAL
from .policy import SPACE,COUNT,BASELINE,validate,ident,filter_items

ENGINE="v14-grid-walk-forward-1"
SEED=42
WINDOW_NAMES=("development_a","development_b","forward_c","reserved_d")
MIN_CLOSED=2
MAX_TRIALS=COUNT
REF=PROFILES[0];STRESS=PROFILES[2]

def prepare(paths):
    if not 1<=len(paths)<=2:raise ValueError("Select 1–2 synthetic V8 sessions")
    symbols=[];starts=[];ends=[];items=[];inputs=[]
    for path in paths:
        events,manifests=verify(path);first=events[0];symbol=first["symbol"]
        if first["source"]!="synthetic_fixture":raise ValueError("V14 accepts synthetic archives only; reviewed real-data protocol pending")
        if symbol in symbols:raise ValueError("Distinct symbols required")
        d=build(events)
        ready=next((int(x["observed_ns"]) for x in d["contexts"] if x["context"] is not None),None)
        if not d["complete"] or ready is None:raise ValueError("Clean capture with full V11 warmup required")
        # Score and context are from the same causal V9/V11 decision sequence.
        scalp={r["seq"]:r["score"] for r in scan(events)["rows"] if r["status"]=="candidate"}
        day={r["seq"]:abs(r["context"]["returns_pct"]["300"])*100 for r in d["contexts"] if r["context"] is not None}
        symbols.append(symbol);starts.append(ready);ends.append(events[-1]["recv_ns"])
        items.extend((q["recv"],symbol,q["seq"],"quote",q) for q in d["quotes"])
        items.extend((e["recv_ns"],symbol,e["seq"],"trade",e) for e in events if e["kind"]=="trade")
        for s in d["signals"]:
            strategy=s["strategy"];seq=s["seq"]
            data={**s,"score":scalp[seq] if strategy=="scalp_v9" else None,
                  "day_move_bps":round(day[seq],6) if strategy!="scalp_v9" else None}
            items.append((int(s["observed_ns"]),symbol,seq,"signal",data))
        inputs.append({"source":first["source"],"symbol":symbol,"session":first["session"],"manifest_sha256":digest(manifests)})
    start,end=max(starts),min(ends)
    if end-start<40*60*NS:raise ValueError("Need at least 40 minutes of common warmed context")
    # Four chronological blocks with at least 10 minutes each; reserve the final block.
    bounds=[start+(end-start)*i//4 for i in range(5)]
    order={"quote":0,"trade":1,"signal":2}
    items.sort(key=lambda x:(x[0],x[1],x[2],order[x[3]],-PRIORITY.get(x[4].get("strategy"),0)))
    windows=[{"name":name,"start_ns":str(bounds[i]),"end_ns":str(bounds[i+1]),
              "role":"reserved_not_evaluated" if i==3 else "chronological_research"} for i,name in enumerate(WINDOW_NAMES)]
    # Don't pass reserved observations to evaluator or export their counts/signal metrics.
    active={name:[x for x in items if bounds[i]<=x[0]<bounds[i+1]]
            for i,name in enumerate(WINDOW_NAMES[:3])}
    config={"engine":ENGINE,"execution_engine":EXEC_ENGINE,"scanner_engine":SCAN_ENGINE,"scanner_config":SCAN_CONFIG,
            "periods":list(PERIODS),"required_bars":{str(k):v for k,v in REQUIRED.items()},
            "grid":SPACE,"grid_size":COUNT,"seed":SEED,"sampler":"GridSampler","n_jobs":1,"optuna_version":"4.6.0",
            "windows":windows,"profiles":[REF,STRESS],"hold":HOLD,"risk":RISK,
            "wallet_limits":[str(x) for x in (GLOBAL_BUDGET,GLOBAL_EXPOSURE,SYMBOL_CAP,MAX_DD)],
            "allocation_bps":ALLOC_BPS,"priority":PRIORITY,"wait_ns":WAIT_NS,"ttl_ns":TTL_NS,"initial":str(INITIAL),
            "baseline":BASELINE,"minimum_closed_forward":MIN_CLOSED,
            "objective":"mean(marked_return_pct - max_drawdown_pct) minus 100 per failed block",
            "reserved_policy":"not evaluated by V14; synthetic fixture previously exposed in V11/V13"}
    request={"engine":ENGINE,"config":config,"inputs":sorted(inputs,key=lambda x:x["symbol"]),"as_of_ns":"offline_preregistered_blocks"}
    return request,sorted(symbols),active

def metrics(r):
    closed=sum(b["closed"] for b in r["bots"])
    unresolved=sum(bool(b["unresolved"]) for b in r["bots"])
    reasons=[]
    if not closed:reasons.append("no_closed_position")
    if unresolved:reasons.append("unresolved_position")
    if r["halted"]:reasons.append("risk_halt")
    vals=[r["return_pct"],r["max_drawdown_pct"]]
    if not all(math.isfinite(x) for x in vals):raise ValueError("Nonfinite result")
    return {"return_pct":vals[0],"drawdown_pct":vals[1],"closed":closed,"unresolved":unresolved,
            "halted":r["halted"],"refused":r["counts"].get("refused",0),"fees":r["fees"],
            "score":round(vals[0]-vals[1]-(100 if reasons else 0),8),"reasons":reasons}

class Evaluator:
    def __init__(self,request,symbols,active):
        self.symbols=symbols;self.active=active
        self.windows={w["name"]:w for w in request["config"]["windows"]}
        self.cache={};self.calls=Counter();self.hits=0
        if set(active)!=set(WINDOW_NAMES[:3]):raise ValueError("Unexpected evaluation windows")
    def evaluate(self,window,p,profile=REF):
        if window not in self.active:raise ValueError("Reserved window is not available")
        if profile not in (REF,STRESS):raise ValueError("Unregistered profile")
        w=self.windows[window];a,z=int(w["start_ns"]),int(w["end_ns"])
        filtered,seqs=filter_items(self.active[window],p)
        key=(window,profile["id"],seqs)
        if key in self.cache:self.hits+=1;return self.cache[key]
        m=metrics(simulate(self.symbols,filtered,a,z,profile))
        self.calls[window]+=1;self.cache[key]=m|{"signals":len(seqs)}
        return self.cache[key]

def run_grid(evaluator,windows,stage):
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study=optuna.create_study(direction="maximize",sampler=optuna.samplers.GridSampler(SPACE,seed=SEED))
    rows=[]
    def objective(trial):
        p={k:trial.suggest_categorical(k,values) for k,values in SPACE.items()}
        p=validate(p)
        results=[{"window":w,**evaluator.evaluate(w,p)} for w in windows]
        score=round(sum(x["score"] for x in results)/len(results),8)
        row={"kind":"trial","stage":stage,"trial":trial.number,"policy_id":ident(p),"policy":p,
             "development":results,"score":score,"development_eligible":all(not x["reasons"] for x in results),
             "execution_allowed":False}
        rows.append(row);return score
    study.optimize(objective,n_trials=MAX_TRIALS,n_jobs=1,show_progress_bar=False)
    if len(rows)!=COUNT or len({r["policy_id"] for r in rows})!=COUNT:raise ValueError("Grid coverage mismatch")
    # No arbitrary lucky tie: canonical policy identity is a deterministic tie breaker.
    ordered=sorted(rows,key=lambda x:(not x["development_eligible"],-x["score"],x["policy_id"]))
    return ordered[0],rows,ordered[:10]

def check_forward(selection,metrics_,baseline,stress):
    reasons=[]
    if not selection["development_eligible"]:reasons.append("development_ineligible")
    if metrics_["closed"]<MIN_CLOSED:reasons.append("insufficient_forward_closures")
    if metrics_["unresolved"] or metrics_["halted"]:reasons.append("forward_risk_or_unresolved")
    if metrics_["return_pct"]<=0:reasons.append("nonpositive_forward_return")
    if metrics_["score"]<baseline["score"]:reasons.append("below_fixed_baseline")
    if stress["closed"]<MIN_CLOSED or stress["unresolved"] or stress["halted"] or stress["return_pct"]<=0:
        reasons.append("stress_gate_failed")
    return reasons

def analyze_prepared(request,symbols,active,approved_id):
    from importlib.metadata import version
    if approved_id!=digest(request):raise ValueError("Preregistered plan hash does not match approval")
    if version("optuna")!="4.6.0":raise ValueError("Unexpected Optuna version")
    ev=Evaluator(request,symbols,active)
    journal=[];folds=[];top=[]
    for stage,development,forward in (("fold_1",["development_a"],"development_b"),
                                       ("fold_2",["development_a","development_b"],"forward_c")):
        selected,rows,top=run_grid(ev,development,stage);journal.extend(rows)
        # Freeze selection before first access to this forward block in this fold.
        p=selected["policy"]
        f=ev.evaluate(forward,p,REF);baseline=ev.evaluate(forward,BASELINE,REF);stress=ev.evaluate(forward,p,STRESS)
        reasons=check_forward(selected,f,baseline,stress)
        row={"kind":"forward","stage":stage,"development_windows":development,"forward_window":forward,
             "policy_id":selected["policy_id"],"policy":p,"development_score":selected["score"],
             "forward":f,"baseline":baseline,"stress":stress,"generalization_gap":round(selected["score"]-f["score"],8),
             "reasons":reasons,"result":"rejected" if reasons else "research_candidate","execution_allowed":False}
        journal.append(row);folds.append(row)
    summary={"schema":1,"id":approved_id,**request,"source":"synthetic_fixture","mode":"offline_strategy_research",
        "execution_allowed":False,"live_orders":False,"live_connected":False,"optuna_version":version("optuna"),
        "observations":len(journal),"policy_count":COUNT,"optimizer_trials":COUNT*2,
        "distinct_simulations":sum(ev.calls.values()),"cache_hits":ev.hits,"simulations_by_window":dict(ev.calls),
        "walk_forward":folds,"development_top":top,"recent":journal[-20:],
        "reserved_evaluated":False,"final_status":"rejected" if any(f["reasons"] for f in folds) else "human_review_required",
        "promotion_allowed":False,"agent_execution_verified":False,
        "note":"Two expanding chronological selection folds on fictional observations already used in V11/V13. Equivalent policies share replay cache. Independent reset wallets per block. Reserved block not evaluated by V14; not a new independent real-market holdout. No automated promotion."}
    return approved_id,summary,journal

def run(paths,root,approved_id):
    req,symbols,active=prepare(paths)
    return persist(root,*analyze_prepared(req,symbols,active,approved_id))
