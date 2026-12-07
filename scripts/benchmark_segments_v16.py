"""Measured >50k-event synthetic-only segmented storage/strategy replay."""
import json,sys,time
from pathlib import Path
from market_v16.segments import Epoch,ROWS
from market_v16.bridge import dense_fixture,replay

def main():
    root=Path(sys.argv[1]);t=time.perf_counter()
    with Epoch(root) as a:
        if a.meta() is not None:raise ValueError("New benchmark path required")
        batch=[]
        for e in dense_fixture():
            batch.append(e)
            if len(batch)==ROWS:a.append(batch);a.flush();batch=[]
        if batch:a.append(batch)
        a.flush(force=True);m=a.meta()
    ingest=time.perf_counter()-t;t=time.perf_counter()
    with Epoch(root) as a:r=replay(a)
    elapsed=time.perf_counter()-t
    assert r["events"]==64802 and r["segments"]>1 and r["warmup_ready"]
    assert r["closed_bars"]["14400"]==2
    assert r["virtual_hours"]==9 and r["computed_signals"]>0
    assert r["live_orders"] is False
    r.update(archive_bytes=m["bytes"],ingest_seconds=round(ingest,4),replay_seconds=round(elapsed,4),ingest_events_per_second=round(r["events"]/ingest,2))
    Path("closure-segments-report.json").write_text(json.dumps(r,indent=2))
    print("CLOSURE_SEGMENTS "+json.dumps(r,allow_nan=False))
if __name__=="__main__":main()
