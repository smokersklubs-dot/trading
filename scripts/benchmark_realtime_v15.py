"""Nine-hour synthetic replay: exact restart, transaction rollback, deterministic ledger."""
import json,sys,time,sqlite3
from pathlib import Path
from decimal import Decimal as D,localcontext
from market_v13.engine import Replay
from market_v15.stream import Signals,process,pack,SYMBOL,PROFILE
from market_v15.runner import Runner

def stable(r):
    return {k:v for k,v in r.report().items() if k!="published_ns"}
def main():
    root=Path(sys.argv[1]);t=time.perf_counter();r=Runner(root)
    try:
        # Stop just before full warmup; then step until a reservation exists.
        while r.cursor<28800:r.advance(min(1024,28800-r.cursor))
        assert not r.signals.ready
        while not D(r.report()["reserved"]) and r.cursor<len(r.events):
            r.advance(1)
            assert r.status!="fault"
        before=stable(r);assert D(before["reserved"])>0 and before["context"]["warmup_ready"]
        # Inject a real database transaction abort before checkpoint UPDATE.
        # Ledger insert and cursor/state must roll back together.
        r.db.execute("CREATE TRIGGER test_abort BEFORE UPDATE ON checkpoint BEGIN SELECT RAISE(ABORT,'test rollback'); END")
        r.db.commit()
        try:r.advance(2)
        except sqlite3.IntegrityError:pass
        else:raise AssertionError("Expected rollback")
        r.close();r=Runner(root)
        assert stable(r)==before
        r.db.execute("DROP TRIGGER test_abort");r.db.commit()
        reserved_checkpoint=before["cursor"]
        while not D(r.report()["marked_exposure"]) and r.cursor<len(r.events):
            r.advance(1);assert r.status!="fault"
        position=stable(r);assert D(position["marked_exposure"])>0
        r.close();r=Runner(root)
        assert stable(r)==position
        position_checkpoint=position["cursor"]
        while r.status not in ("completed","fault"):r.advance(1024)
        assert r.status=="completed"
        final=stable(r)
        # Compare with an uninterrupted in-memory run on exactly the same event sequence.
        baseline=Replay([SYMBOL],PROFILE);signals=Signals()
        for e in r.events:process(baseline,signals,e)
        assert pack(r.r)==pack(baseline)
        ledger=[json.loads(row[0]) for row in r.db.execute("SELECT event FROM ledger ORDER BY revision,ordinal")]
        assert ledger==baseline.rows
        assert final["context"]["closed_bars"]["14400"]==2
        assert final["context"]["observations"]["trade"]==16200
        out={"source":"synthetic_fixture","events":final["cursor"],"virtual_hours":9,
          "warmup_ready":final["context"]["warmup_ready"],"closed_bars":final["context"]["closed_bars"],
          "reserved_checkpoint":reserved_checkpoint,"reserved_amount":before["reserved"],
          "position_checkpoint":position_checkpoint,"position_marked":position["marked_exposure"],
          "transaction_rollback_exact":True,"reservation_restart_exact":True,"position_restart_exact":True,
          "uninterrupted_wallet_parity":True,"uninterrupted_ledger_parity":True,
          "journal_rows":len(ledger),"final_equity":final["equity"],"counts":final["counts"],
          "remaining_exposure":final["marked_exposure"],"remaining_reserve":final["reserved"],
          "observed_delay_p95_ms":final["context"]["observed_delay_p95_ms"],
          "elapsed_seconds":round(time.perf_counter()-t,4),"live_orders":False}
        Path("realtime-v15-report.json").write_text(json.dumps(out,indent=2))
        print("V15_BENCHMARK "+json.dumps(out,allow_nan=False))
    finally:r.close()
if __name__=="__main__":main()
