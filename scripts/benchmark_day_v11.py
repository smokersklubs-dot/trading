"""Measured nine-hour synthetic benchmark. Not a real performance forecast."""
import json,sys,time
from pathlib import Path
from market_v11.fixtures import archive_demo
from market_v11.report import run
from market_v9.journal import verify_run
def main():
    root=Path(sys.argv[1]);paths=archive_demo(root/"day-trading-v11-fixtures")
    t=time.perf_counter();r=run(paths,root/"day-trading-v11");elapsed=time.perf_counter()-t
    assert verify_run(root/"day-trading-v11"/r["id"])==r
    assert r["portfolio_count"]==8 and r["source"]=="synthetic_fixture"
    out={"id":r["id"],"source":r["source"],"portfolio_count":r["portfolio_count"],"observations":r["observations"],"replay_seconds":round(elapsed,4),"markets":[]}
    for m in r["markets"]:
        assert m["bars"]["14400"]==2
        assert int(m["evaluation_end_ns"])-int(m["evaluation_start_ns"])<=3600*10**9
        assert len(m["portfolios"])==4
        out["markets"].append({k:m[k] for k in ("symbol","input_events","bars","regimes","evaluation_start_ns","evaluation_end_ns")}|
          {"portfolios":[{k:p[k] for k in ("strategy","signals","entries","closed","wins","losses","marked_return_pct","max_drawdown_pct","fees","unresolved","mean_closed_hold_seconds","halted")} for p in m["portfolios"]]})
    assert sum(p["entries"] for m in out["markets"] for p in m["portfolios"])>0
    Path("day-v11-test-report.json").write_text(json.dumps(out,indent=2))
    print("V11_BENCHMARK "+json.dumps(out,allow_nan=False))
if __name__=="__main__":main()
