"""Offline V8 archive -> reproducible V10 research report."""
import os
from collections import Counter
from market_v8.store import verify
from market_v9.scanner import ENGINE as SCANNER_ENGINE,CONFIG as SCANNER_CONFIG
from market_v9.journal import digest,persist,verify_run
from .replay import research,statistics,ENGINE,PROFILES,BUDGET,HOLD_NS,WAIT_NS,MAX_TRIALS

def analyze(paths,authorized=False):
    if not 1<=len(paths)<=2:raise ValueError("Select 1–2 market archives")
    markets=[];inputs=[];rows=[]
    for path in paths:
        events,manifests=verify(path)
        if events[0]["source"]!="synthetic_fixture" and (not authorized or not os.getenv("SKLUBS_V10_RESEARCH_PERMISSION_KRAKEN","").strip()):
            raise ValueError("Explicit operator-reviewed V10 research rights required")
        r=research(events)
        markets.append({k:v for k,v in r.items() if k!="rows"}|{"profiles":statistics(r["rows"])})
        inputs.append({"source":r["source"],"symbol":r["symbol"],"session":r["session"],"manifest_sha256":digest(manifests)})
        rows.extend({"symbol":r["symbol"],"session":r["session"],"source":r["source"],**x} for x in r["rows"])
    if len({r["symbol"] for r in markets})!=len(markets) or len({r["source"] for r in markets})!=1:raise ValueError("Distinct markets and common source required")
    inputs.sort(key=lambda x:x["symbol"]);markets.sort(key=lambda x:x["symbol"])
    rows.sort(key=lambda x:(int(x["signal_ns"]),x["symbol"],x["profile"]))
    config={"scanner":SCANNER_ENGINE,"scanner_config":SCANNER_CONFIG,"profiles":list(PROFILES),"budget":str(BUDGET),
      "hold_ns":HOLD_NS,"wait_ns":WAIT_NS,"max_trials_per_market":MAX_TRIALS,"scope":"independent_counterfactuals"}
    request={"engine":ENGINE,"config":config,"inputs":inputs,"as_of_ns":"offline_full_capture"}
    ident=digest(request)
    summary={"schema":1,"id":ident,**request,"source":markets[0]["source"],"mode":"offline_scalping_research",
        "live_connected":False,"live_orders":False,"execution_allowed":False,"markets":markets,
        "observations":len(rows),"candidates":sum(m["candidates"] for m in markets),
        "tested_candidates":sum(m["tested"] for m in markets),"omitted_candidates":sum(m["omitted"] for m in markets),
        "profiles":statistics(rows),"recent":rows[-20:],
        "note":"Independent hypothetical round trips, overlapping signals may reuse displayed depth. No aggregate portfolio return. Conditional means exclude unresolved and refused trials. Taker-only observed L2 sweep; not actual fills, exchange arrival, calibrated latency or passive queue simulation."}
    return ident,summary,rows

def run(paths,root,authorized=False):
    return persist(root,*analyze(paths,authorized))
