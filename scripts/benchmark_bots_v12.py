"""Deterministic shared-capital synthetic arbitration stress, no network."""
import json,time
from pathlib import Path
from quant_studio.multi_bot_v12 import new_state,control,view,TICKS

def main():
    s=new_state();events=[];start=time.perf_counter()
    def apply(action,**kw):
        nonlocal s
        s,rows=control(s,action,**kw);events.extend(rows)
    for ident,strategy,symbol,priority in [
        ("trend","trend_continuation","BTC/USD",90),("scalp","scalp_v9","BTC/USD",70),
        ("range","range_reversion","ETH/USD",60),("reversal","reversal_research","ETH/USD",80)]:
        apply("create_bot",config={"id":ident,"name":ident,"strategy":strategy,"symbol":symbol,"allocation_bps":1000,"priority":priority})
        apply("activate",bot_id=ident)
    apply("start")
    for _ in range(TICKS//12):apply("advance",count=12)
    v=view(s)
    out={"source":"scripted_fixture_intents","ticks":s["tick"],"bots":len(s["bots"]),
         "events":len(events),"state":v,"entries":sum(b["entries"] for b in s["bots"].values()),
         "closed":sum(b["closed"] for b in s["bots"].values()),"refusals":sum(b["refusals"] for b in s["bots"].values()),
         "conflicts":sum(x.get("reason")=="market_conflict" for x in events),
         "reservations":sum(x["kind"]=="reserved" for x in events),
         "replay_seconds":round(time.perf_counter()-start,6),"live_orders":False}
    assert out["conflicts"]>0 and out["entries"]>0 and v["global_halt"]
    assert s["status"]=="completed"
    Path("bots-v12-test-report.json").write_text(json.dumps(out,indent=2,allow_nan=False))
    print("V12_BENCHMARK "+json.dumps({k:v for k,v in out.items() if k!="state"}|{"global_reason":s["global_reason"],"drawdown_pct":s["max_drawdown_pct"],"cash":s["cash"],"equity":s["equity"],"bots_summary":{k:{j:b[j] for j in ("entries","closed","refusals","unresolved","realized","fees")} for k,b in s["bots"].items()}}))
if __name__=="__main__":main()
