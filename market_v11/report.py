"""Verified V8 archives -> immutable sequential research report."""
import os
from collections import Counter
from market_v8.store import verify
from market_v9.journal import digest,persist
from market_v9.scanner import ENGINE as SCANNER_ENGINE,CONFIG as SCANNER_CONFIG
from .features import PERIODS,REQUIRED,STRATEGIES
from .portfolio import compare,ENGINE,PROFILE,HOLD,RISK,INITIAL,WAIT_NS

def analyze(paths,authorized=False):
    if not 1<=len(paths)<=2:raise ValueError("Select 1–2 distinct market archives")
    markets=[];inputs=[];rows=[]
    for path in paths:
        events,manifests=verify(path)
        first=events[0]
        if first["source"]!="synthetic_fixture" and (not authorized or not os.getenv("SKLUBS_V11_RESEARCH_PERMISSION_KRAKEN","").strip()):
            raise ValueError("Operator-reviewed V11 research rights required")
        d=compare(events)
        m={"symbol":first["symbol"],"source":first["source"],"session":first["session"],
           "complete":d["complete"],"reason":d["reason"],"input_events":len(events),
           "bars":d["bars"],"regimes":dict(Counter(x["regime"] for x in d["contexts"])),
           "evaluation_start_ns":d.get("evaluation_start_ns"),"evaluation_end_ns":d.get("evaluation_end_ns"),
           "last_context":next((x for x in reversed(d["contexts"]) if x["context"] is not None),None),
           "portfolios":[]}
        for p in d["portfolios"]:
            # Display bounded curve, retain detailed decision ledger separately.
            curve=p["curve"];stride=max(1,(len(curve)+119)//120)
            view=curve[::stride]
            if view and view[-1]!=curve[-1]:view.append(curve[-1])
            m["portfolios"].append({k:v for k,v in p.items() if k not in ("rows","curve")} | {"curve":view})
            rows.extend({"symbol":m["symbol"],"source":m["source"],"session":m["session"],**r} for r in p["rows"])
        markets.append(m);inputs.append({"symbol":m["symbol"],"source":m["source"],"session":m["session"],"manifest_sha256":digest(manifests)})
    if len({m["symbol"] for m in markets})!=len(markets) or len({m["source"] for m in markets})!=1:raise ValueError("Distinct markets and common source required")
    markets.sort(key=lambda x:x["symbol"]);inputs.sort(key=lambda x:x["symbol"])
    rows.sort(key=lambda x:(int(x["observed_ns"]),x["symbol"],x["strategy"]))
    config={"engine":ENGINE,"periods":list(PERIODS),"required_bars":{str(k):v for k,v in REQUIRED.items()},
      "strategies":list(STRATEGIES),"scalp_scanner":SCANNER_ENGINE,"scalp_config":SCANNER_CONFIG,"profile":PROFILE,
      "hold_seconds":HOLD,"risk":RISK,"initial":str(INITIAL),"wait_ns":WAIT_NS,"evaluation":"first_fully_warmed_minute_per_market"}
    request={"engine":ENGINE,"config":config,"inputs":inputs,"as_of_ns":"offline_full_capture"}
    ident=digest(request)
    summary={"schema":1,"id":ident,**request,"source":markets[0]["source"],"mode":"offline_intraday_research",
        "live_connected":False,"live_orders":False,"execution_allowed":False,"markets":markets,
        "observations":len(rows),"portfolio_count":sum(len(x["portfolios"]) for x in markets),
        "recent":rows[-20:],
        "note":"Separate virtual capital for each strategy and market; common per-market evaluation window and execution assumptions. Mark-to-bid equity, not liquidation value. No summing across portfolios; unresolved positions retain marked exposure. Fictional data do not establish profitability."}
    return ident,summary,rows

def run(paths,root,authorized=False):
    return persist(root,*analyze(paths,authorized))
