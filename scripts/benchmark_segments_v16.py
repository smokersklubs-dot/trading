"""Measured >50k-event synthetic-only segmented storage/strategy replay."""
import json,sys,time
from pathlib import Path
from market_v16.segments import Epoch,ROWS
from market_v16.bridge import dense_fixture,replay
from market_v16.tail import Consumer

def main():
    root=Path(sys.argv[1]);t=time.perf_counter()
    with Epoch(root) as a:
        if a.meta() is not None:raise ValueError("New benchmark path required")
        batch=[];consumer=None;restarted=False;ingest_only=0.0;state=root.parent/(root.name+"-paper-state")
        try:
            for e in dense_fixture():
                batch.append(e)
                if len(batch)==ROWS:
                    t0=time.perf_counter();a.append(batch);a.flush();ingest_only+=time.perf_counter()-t0;batch=[]
                    if consumer is None:consumer=Consumer(root,state)
                    assert consumer.step() and consumer.cursor==a.meta()["published"]
                    if consumer.cursor>=50000 and not restarted:
                        before=consumer.report();consumer.close();consumer=Consumer(root,state)
                        assert before==consumer.report();restarted=True
            t0=time.perf_counter()
            if batch:a.append(batch)
            a.flush(force=True);m=a.meta();ingest_only+=time.perf_counter()-t0
            while consumer.step():pass
            incremental=consumer.report()
            assert incremental["status"]=="completed" and restarted
        finally:
            if consumer:consumer.close()
    ingest=time.perf_counter()-t;t=time.perf_counter()
    with Epoch(root) as a:r=replay(a)
    elapsed=time.perf_counter()-t
    assert r["events"]==64802 and r["segments"]>1 and r["warmup_ready"]
    assert r["closed_bars"]["14400"]==2
    assert r["virtual_hours"]==9 and r["computed_signals"]>0
    assert r["live_orders"] is False
    assert incremental["cursor"]==r["events"] and incremental["chain"]==r["chain"]
    for key in ("equity","reserved","exposure","computed_signals","buy_fills","sell_fills","journal_rows","ledger_sha256"):
        assert incremental[key]==r[key],(key,incremental[key],r[key])
    r["incremental_checkpoint_restart_exact"]=True;r["incremental_offline_ledger_parity"]=True
    r["incremental_revisions"]=incremental["revision"];r["storage_write_seconds"]=round(ingest_only,4)
    r.update(archive_bytes=m["bytes"],ingest_seconds=round(ingest,4),replay_seconds=round(elapsed,4),ingest_events_per_second=round(r["events"]/ingest_only,2),pipeline_events_per_second=round(r["events"]/ingest,2))
    Path("closure-segments-report.json").write_text(json.dumps(r,indent=2))
    print("CLOSURE_SEGMENTS "+json.dumps(r,allow_nan=False))
if __name__=="__main__":main()
