"""Fixed causal prequential ablation, synthetic-only; no policy edits."""
from decimal import Decimal as D
from importlib.metadata import version
import math
from market_v8.events import NS
from market_v9.journal import digest
from .fixtures import frames,N
from .sources import CATALOG
GROUPS=("price_only","price_flow","price_derivatives","all")
DEV=480
STOP=720
ENGINE="v17-flow-prequential-1"

def features(previous,current):
    s=current["spot"];d=current["perpetual"];book=s["book"]
    if not previous or not book or not previous["spot"]["book"] or not d["derivative"] or not d["liquidations"]:return None
    oi=d["derivative"];liq=d["liquidations"]
    if any(x is None for x in (s["signed_imbalance"],s["side_coverage"],oi["oi_change_pct"],oi["funding_rate_next"],oi["mark_index_basis_bps"])):return None
    a,b=D(previous["spot"]["book"]["mid"]),D(book["mid"])
    base={"last_mid_return_bps":float((b/a-1)*10000),"spread_bps":book["spread_bps"]}
    flow={"trade_imbalance":s["signed_imbalance"],"side_coverage":s["side_coverage"],"book_imbalance":book["imbalance"]}
    derivatives={"oi_change_pct":oi["oi_change_pct"],"funding_next_bps":float(D(oi["funding_rate_next"])*10000),
       "mark_index_basis_bps":oi["mark_index_basis_bps"],"observed_liq_delta":float(D(liq["observed_short"])-D(liq["observed_long"]))}
    out={"price_only":base,"price_flow":base|flow,"price_derivatives":base|derivatives,"all":base|flow|derivatives}
    if not all(math.isfinite(v) for x in out.values() for v in x.values()):raise ValueError("Nonfinite feature")
    return out

def evaluate(data,development=DEV,stop=STOP):
    from river import preprocessing,linear_model,drift
    if type(development) is not int or type(stop) is not int or not 20<=development<stop<=STOP:raise ValueError("Study bounds")
    if version("river")!="0.23.0":raise ValueError("Unexpected River version")
    models={g:preprocessing.StandardScaler() | linear_model.LogisticRegression() for g in GROUPS}
    detectors={g:drift.ADWIN(delta=.002) for g in GROUPS}
    sums={g:{"n":0,"brier":0.0,"logloss":0.0,"correct":0,"drift":0} for g in GROUPS}
    previous=None;pending=None;rows=[];counts={"development_labels":0,"forward_labels":0,"missing_features":0,"boundary_excluded":0,"final_unlabeled":0}
    seen=0
    for i,f in enumerate(data):
        if i>=stop:raise ValueError("Reserved window must not reach evaluator")
        if f["spot"]["native_unit"]!="base" or f["perpetual"]["native_unit"]!="base":raise ValueError("Fixture units")
        now=int(f["observed_ns"])
        if previous is not None and now-int(previous["observed_ns"])!=NS:raise ValueError("Noncontiguous observation grid")
        mid=D(f["spot"]["book"]["mid"])
        if pending:
            j,x,p,old_mid,old_ns=pending
            if now<=old_ns:raise ValueError("Label not yet observable")
            y=int(mid>old_mid)
            phase="development" if i<development else "forward" if j>=development else "boundary"
            if phase=="boundary":counts["boundary_excluded"]+=1
            else:
                counts[phase+"_labels"]+=1
                for g in GROUPS:
                    prob=p[g];err=int((prob>=.5)!=bool(y))
                    if phase=="forward":
                        v=sums[g];v["n"]+=1;v["brier"]+=(prob-y)**2
                        clipped=min(1-1e-12,max(1e-12,prob));v["logloss"]-=math.log(clipped if y else 1-clipped)
                        v["correct"]+=1-err
                    detectors[g].update(err)
                    if phase=="forward" and detectors[g].drift_detected:sums[g]["drift"]+=1
                    models[g].learn_one(x[g],bool(y))
                rows.append({"kind":"label","phase":phase,"prediction_ns":str(old_ns),"label_observed_ns":str(now),"up":y,"predictions":p,"execution_allowed":False})
        x=features(previous,f)
        if x is None:
            counts["missing_features"]+=1;pending=None
        else:
            p={g:float(models[g].predict_proba_one(x[g]).get(True,.5)) for g in GROUPS}
            if not all(math.isfinite(v) and 0<=v<=1 for v in p.values()):raise ValueError("Invalid prediction")
            pending=(i,x,p,mid,now)
        previous=f;seen+=1
    if seen!=stop:raise ValueError("Incomplete preregistered window")
    counts["final_unlabeled"]=int(pending is not None)
    if not counts["forward_labels"]:raise ValueError("No forward labels")
    results=[]
    for g,v in sums.items():
        n=v["n"];results.append({"model":g,"labels":n,"brier":round(v["brier"]/n,8),
            "logloss":round(v["logloss"]/n,8),"accuracy":round(v["correct"]/n,8),"drift_alerts":v["drift"]})
    base=results[0]
    for v in results:v["brier_improvement_vs_price"]=round(base["brier"]-v["brier"],8)
    detector=drift.ADWIN(delta=.002);alerts=[]
    for i in range(1024):
        detector.update(0 if i<512 else 1)
        if detector.drift_detected:alerts.append(i)
    return {"counts":counts,"models":results,"known_shift_probe_alert_indices":alerts,"reserved_evaluated":False,"promotion_allowed":False},rows

def analyze():
    data=list(frames(STOP));result,rows=evaluate(data)
    config={"engine":ENGINE,"river_version":version("river"),"seed":1701,"development_frames":DEV,
        "forward_frames":STOP-DEV,"reserved_frames":N-STOP,"horizon":"next_observed_mid_1s",
        "model":"StandardScaler + LogisticRegression","online_update":"predict, wait for next label, score then learn",
        "fixed_groups":list(GROUPS),"no_parameter_selection":True}
    req={"engine":ENGINE,"config":config,"inputs":[{"source":"synthetic_fixture","frames":STOP,"sha256":digest(data)}],"as_of_ns":"offline_synthetic_prequential"}
    ident=digest(req)
    summary={"schema":1,"id":ident,**req,"mode":"offline_market_intelligence","source":"synthetic_fixture",
        "live_orders":False,"live_connected":False,"execution_allowed":False,"promotion_allowed":False,
        "paid_data_api":False,"paid_ai_calls":0,"new_data_subscription_cost_eur":0,"observations":len(rows),
        "sources":CATALOG,"recent_frames":data[-12:],"last":data[-1],"study":result,
        "note":"Fictional regime change. Direction-prediction metrics are not net trading P&L. Online forward updates are declared prequential; no selection on forward block or reserved block."}
    return ident,summary,rows
