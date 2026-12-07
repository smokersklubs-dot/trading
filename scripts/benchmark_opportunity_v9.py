"""Measure offline replay + journal on fictional markets only."""
import json,time,sys
from pathlib import Path
from market_v8.events import NS
from market_v9.fixtures import archive_demo,START
from market_v9.journal import run,verify_run

def main():
    root=Path(sys.argv[1])
    paths=archive_demo(root/"opportunity-v9-fixtures")
    t=time.perf_counter();report=run(paths,root/"opportunity-v9",START+54*NS+500_000_000);elapsed=time.perf_counter()-t
    assert verify_run(root/"opportunity-v9"/report["id"])==report
    out={k:report[k] for k in ("id","source","observations","candidate_observations","refused_observations","markets","ranking")}
    out["replay_and_persist_seconds"]=round(elapsed,4);out["events"]=sum(r["event_count"] for r in report["markets"])
    assert report["ranking"]["ranked"][0]["symbol"]=="BTC/USD"
    assert report["candidate_observations"]>0
    Path("opportunity-v9-test-report.json").write_text(json.dumps(out,indent=2))
    print("V9_BENCHMARK "+json.dumps(out,allow_nan=False))
if __name__=="__main__":main()
