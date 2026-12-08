"""Actual bounded synthetic study; no live data or model calls."""
import json,time,sys
from pathlib import Path
from market_v11.fixtures import archive_demo
from market_v14.lab import prepare,analyze_prepared
from market_v14.proposals import packet,review
from market_v9.journal import digest,persist,verify_run
def main():
    root=Path(sys.argv[1]);paths=archive_demo(root/"research-v14-fixtures")
    t=time.perf_counter();req,symbols,active=prepare(paths)
    plan=digest(req)
    r=persist(root/"research-v14",*analyze_prepared(req,symbols,active,plan))
    assert verify_run(root/"research-v14"/plan)==r
    assert r["optimizer_trials"]==384 and r["policy_count"]==192 and r["observations"]==386
    assert not r["reserved_evaluated"] and not r["promotion_allowed"]
    assert "reserved_d" not in r["simulations_by_window"]
    agent=packet(r,"quant-researcher")
    assert "walk_forward" not in agent and "inputs" not in agent
    example={"schema":1,"plan_id":plan,"policy":r["development_top"][0]["policy"],"rationale":"Synthetic schema test; not model-generated"}
    assert review(example,r)["status"]=="human_review_required"
    out={k:r[k] for k in ("id","source","optuna_version","policy_count","optimizer_trials","distinct_simulations","cache_hits","simulations_by_window","observations","walk_forward","final_status","reserved_evaluated","promotion_allowed","agent_execution_verified")}
    out["elapsed_seconds"]=round(time.perf_counter()-t,4)
    Path("research-v14-report.json").write_text(json.dumps(out,indent=2,allow_nan=False))
    print("V14_BENCHMARK "+json.dumps(out,allow_nan=False))
if __name__=="__main__":main()
