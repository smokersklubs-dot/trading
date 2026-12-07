"""Synthetic-only comparison with actual algorithm-generated signals."""
import json,sys,time
from pathlib import Path
from market_v11.fixtures import archive_demo
from market_v13.research import run
from market_v9.journal import verify_run
def main():
    root=Path(sys.argv[1]);paths=archive_demo(root/"execution-v13-fixtures")
    t=time.perf_counter();r=run(paths,root/"execution-v13");elapsed=time.perf_counter()-t
    assert verify_run(root/"execution-v13"/r["id"])==r
    assert r["computed_signals"]>0 and len(r["profiles"])==3
    assert all(sum(b["signals"] for b in p["bots"])==r["computed_signals"] for p in r["profiles"])
    assert r["profiles"][0]["counts"].get("buy_fill",0)>0
    assert r["profiles"][1]["counts"].get("limit_resting",0)>0
    out={k:r[k] for k in ("id","source","coverage","computed_signals","observations","start_ns","end_ns")}
    out["profiles"]=[{k:p[k] for k in ("profile","equity","cash","reserved","marked_exposure","max_drawdown_pct","return_pct","halted","halt_reason","counts","fees","mean_entry_delay_ms")}|
        {"bots":[{k:b[k] for k in ("id","strategy","symbol","signals","entries","closed","unresolved","realized","latent")} for b in p["bots"]]} for p in r["profiles"]]
    out["replay_seconds"]=round(elapsed,4)
    Path("execution-v13-report.json").write_text(json.dumps(out,indent=2))
    print("V13_BENCHMARK "+json.dumps(out,allow_nan=False))
if __name__=="__main__":main()
