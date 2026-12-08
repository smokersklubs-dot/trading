"""Synthetic-only measured archive acceptance; no public exchange connections."""
import json,time,sys
from pathlib import Path
from market_v8.pipeline import demo,summarize
def main():
    root=Path(sys.argv[1])
    rows=[]
    for symbol in ("BTC/USD","ETH/USD"):
        t=time.perf_counter();r=demo(root,symbol);write_s=time.perf_counter()-t
        t=time.perf_counter();again=summarize(root/r["session"]);verify_s=time.perf_counter()-t
        assert r==again and r["capture_state"]=="closed_observed_window"
        rows.append({"symbol":symbol,"events":r["events"],"trades":r["trades"],"checksums_ok":r["checksums_ok"],"bytes":r["stored_bytes"],"capture_and_verify_seconds":round(write_s,4),"reverify_seconds":round(verify_s,4),"bar_counts":r["bar_counts"]})
    out={"source":"synthetic_fixture","network_latency_measured":False,"rows":rows}
    Path("market-v8-test-report.json").write_text(json.dumps(out,indent=2))
    print("V8_BENCHMARK "+json.dumps(out))
if __name__=="__main__":main()
