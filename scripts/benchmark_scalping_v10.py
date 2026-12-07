"""Synthetic-only report, no external feed."""
import json,sys,time
from pathlib import Path
from market_v9.fixtures import archive_demo
from market_v9.journal import verify_run
from market_v10.report import run
def main():
    root=Path(sys.argv[1]);paths=archive_demo(root/"scalping-v10-fixtures")
    t=time.perf_counter();r=run(paths,root/"scalping-v10");elapsed=time.perf_counter()-t
    assert verify_run(root/"scalping-v10"/r["id"])==r
    assert r["tested_candidates"]==8 and r["observations"]==24
    out={k:r[k] for k in ("id","source","observations","tested_candidates","omitted_candidates","markets","profiles")}
    out["replay_and_persist_seconds"]=round(elapsed,4)
    Path("scalping-v10-test-report.json").write_text(json.dumps(out,indent=2))
    print("V10_BENCHMARK "+json.dumps(out,allow_nan=False))
if __name__=="__main__":main()
