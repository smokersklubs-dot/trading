"""Translate verified archives to actual V9/V11 decision stream."""
import os
from market_v8.store import verify
from market_v9.journal import digest,persist
from market_v11.features import build
from .engine import simulate,PROFILES,ENGINE,TTL_NS,WAIT_NS,ALLOC_BPS,PRIORITY
from market_v11.portfolio import HOLD,RISK
from market_v11.features import PERIODS,REQUIRED
from market_v9.scanner import ENGINE as SCANNER_ENGINE,CONFIG as SCANNER_CONFIG
from quant_studio.multi_bot_v12 import GLOBAL_BUDGET,GLOBAL_EXPOSURE,SYMBOL_CAP,MAX_DD

def prepare(captures):
    if not 1<=len(captures)<=2:raise ValueError("Select 1–2 distinct captures")
    symbols=[];starts=[];ends=[];items=[];coverage=[]
    for events in captures:
        symbol=events[0]["symbol"]
        if symbol in symbols:raise ValueError("Duplicate market")
        d=build(events)
        ready=next((int(x["observed_ns"]) for x in d["contexts"] if x["context"] is not None),None)
        if not d["complete"] or ready is None:raise ValueError("Complete capture and full V11 warmup required")
        symbols.append(symbol);starts.append(ready);ends.append(events[-1]["recv_ns"])
        items.extend((q["recv"],symbol,q["seq"],"quote",q) for q in d["quotes"])
        items.extend((e["recv_ns"],symbol,e["seq"],"trade",e) for e in events if e["kind"]=="trade")
        items.extend((int(s["observed_ns"]),symbol,s["seq"],"signal",s) for s in d["signals"])
        coverage.append({"symbol":symbol,"events":len(events),"bars":d["bars"]})
    start=max(starts);end=min(ends)
    if start>=end:raise ValueError("No common observed evaluation window")
    items=[x for x in items if start<=x[0]<end]
    # Per-market sequence, then kind; priority only among signals at the same causal observation.
    order={"quote":0,"trade":1,"signal":2}
    items.sort(key=lambda x:(x[0],x[1],x[2],order[x[3]],-PRIORITY.get(x[4].get("strategy"),0)))
    return sorted(symbols),items,start,end,sorted(coverage,key=lambda x:x["symbol"])

def analyze(paths,authorized=False):
    if not 1<=len(paths)<=2:raise ValueError("Select 1–2 archives")
    captures=[];inputs=[]
    for path in paths:
        events,manifests=verify(path);first=events[0]
        if first["source"]!="synthetic_fixture" and (not authorized or not os.getenv("SKLUBS_V13_RESEARCH_PERMISSION_KRAKEN","").strip()):
            raise ValueError("Reviewed V13 research rights required")
        captures.append(events);inputs.append({"source":first["source"],"symbol":first["symbol"],"session":first["session"],"manifest_sha256":digest(manifests)})
    if len({x["source"] for x in inputs})!=1:raise ValueError("Mixed source")
    symbols,items,start,end,coverage=prepare(captures)
    inputs.sort(key=lambda x:x["symbol"]);results=[];rows=[]
    for profile in PROFILES:
        r=simulate(symbols,items,start,end,profile);rows.extend(r.pop("rows"))
        curve=r["curve"];stride=max(1,(len(curve)+119)//120);r["curve"]=curve[::stride]
        if r["curve"][-1]!=curve[-1]:r["curve"].append(curve[-1])
        results.append(r)
    config={"profiles":list(PROFILES),"ttl_ns":TTL_NS,"wait_ns":WAIT_NS,"allocation_bps":ALLOC_BPS,"priority":PRIORITY,
            "signal_source":"market_v11.features.build (includes V9 candidates)","scope":"shared_wallet_per_profile",
            "scanner":SCANNER_ENGINE,"scanner_config":SCANNER_CONFIG,"periods":list(PERIODS),"required_bars":{str(k):v for k,v in REQUIRED.items()},
            "hold":HOLD,"risk":RISK,"wallet_limits":[str(x) for x in (GLOBAL_BUDGET,GLOBAL_EXPOSURE,SYMBOL_CAP,MAX_DD)]}
    req={"engine":ENGINE,"config":config,"inputs":inputs,"as_of_ns":"offline_common_window"};ident=digest(req)
    summary={"schema":1,"id":ident,**req,"source":inputs[0]["source"],"mode":"offline_execution_research",
        "live_orders":False,"live_connected":False,"execution_allowed":False,"coverage":coverage,
        "start_ns":str(start),"end_ns":str(end),"computed_signals":sum(x[3]=="signal" for x in items),
        "profiles":results,"observations":len(rows),
        "recent":sorted(rows,key=lambda x:(int(x["observed_ns"]),x["profile"]))[-20:],
        "recent_by_profile":{p["id"]:[x for x in rows if x["profile"]==p["id"]][-20:] for p in PROFILES},
        "note":"One independent shared wallet per execution profile. Actual V9/V11 algorithm outputs on archived data, not V12 scripted intents. Observed L2 and conservative passive approximation; no actual fills, exchange arrival, market impact or live execution."}
    return ident,summary,rows
def run(paths,root,authorized=False):return persist(root,*analyze(paths,authorized))
