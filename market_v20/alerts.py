"""Alert register: record each entry signal, then grade it later on bars nobody had seen.

Analysis and alerting only (owner decision 2026-12-15). Nothing here places, sizes or
simulates an order; a watchlist entry is an observation target, never a promoted strategy.
Inputs are operator-reviewed private bar files (hash-pinned, see data.load); the register
is two append-only JSONL files in a private directory outside the repository.
"""
import argparse,hashlib,json,os
from pathlib import Path
from .rules import flags,NAMES,PERIODS,GROUPS
from .data import load
from .tournament import SYMBOLS,FENCES,ATR_BARS,valid_profile
from .__main__ import private,read

SCHEMA="v20-alert-register-1"
HORIZONS=(1,3,5,10)
COST_PCT=.30                 # round trip at the normal cost assumption (2 x (10 + 5) bps)
MIN_SAMPLE=30                # below this, a hit rate is reported but flagged inconclusive
BOTS={r:b for b,rs in GROUPS for r in rs}
UNVALIDATED={"validated":False,"note":"Observation only: no strategy has passed the final gate."}

def watchlist(selection,profile,interval):
    """Rules to observe, with the risk profile used for the stop estimate. Not a promotion."""
    if type(interval) is not int or not isinstance(selection,dict) or not 1<=len(selection)<=10: raise ValueError("Watchlist scope")
    for bot,ident in selection.items():
        rule,_,n=str(ident).partition(":")
        if rule not in NAMES or not n.isdigit() or int(n) not in PERIODS or BOTS[rule]!=bot: raise ValueError("Unknown watchlist rule")
    p=valid_profile(profile)
    if p is None: raise ValueError("Risk profile required")
    return {"schema":SCHEMA,"interval_min":interval,"selection":dict(sorted(selection.items())),"risk_profile":p,**UNVALIDATED,**FENCES}

def from_result(result):
    """Watchlist taken from a tournament result's development selection and plan profile."""
    return watchlist(result["selected"],{k:v for k,v in result["plan"]["risk_profile"].items() if k!="atr_bars"},result["plan"]["interval_min"])

def alert_id(rule,symbol,action_ts):
    return hashlib.sha256(f"{SCHEMA}|{rule}|{symbol}|{action_ts}".encode()).hexdigest()[:24]

def continuous(rows,step):
    return all(b[0]-a[0]==step for a,b in zip(rows,rows[1:]))

def scan(series,wl,existing=()):
    """Entry signals for the bar that follows the last completed bar of `series`.

    Uses completed bars only. An alert is skipped while an earlier alert of the same rule and
    symbol is younger than the longest horizon (no repeated alerts for one move).
    """
    step=wl["interval_min"]*60;p=wl["risk_profile"]
    trend=p["trend_days"]*1440//wl["interval_min"]
    recent={(a["rule"],a["symbol"]):a["action_ts"] for a in sorted(existing,key=lambda a:a["action_ts"])}
    out=[]
    for s in SYMBOLS:
        rows=series[s]
        if len(rows)<max(trend,max(PERIODS)+1,p["atr_bars"]) or not continuous(rows,step): raise ValueError("Complete history required")
        action=rows[-1][0]+step
        closes=[r[4] for r in rows[-trend:]]
        trend_up=rows[-1][4]>sum(closes)/trend
        width=sum(r[2]-r[3] for r in rows[-p["atr_bars"]:])/p["atr_bars"]
        distance=width*p["stop_atr_x10"]/10
        for bot,ident in wl["selection"].items():
            rule,_,n=ident.partition(":");n=int(n)
            entry=flags(rows[-n-1:],n)[NAMES.index(rule)]&1
            if not entry or not trend_up or distance<=0 or distance>=rows[-1][4]: continue
            last=recent.get((ident,s))
            if last is not None and action-last<max(HORIZONS)*step: continue
            out.append({"schema":SCHEMA,"id":alert_id(ident,s,action),"bot":bot,"rule":ident,"symbol":s,
                        "interval_min":wl["interval_min"],"signal_bar_ts":rows[-1][0],"action_ts":action,
                        "reference_close":rows[-1][4],"stop_distance":distance,
                        "stop_estimate":rows[-1][4]-distance,**UNVALIDATED,**FENCES})
    return out

def grade(alert,rows,horizon,cost_pct=COST_PCT):
    """Outcome of one alert at one horizon, from the open of its action bar.

    hit: close after `horizon` bars is above the entry open by more than the round-trip cost
    and the stop was not touched. miss: stop touched, or below the entry by more than the cost.
    Missing evidence is `unable` with a reason, never a zero return.
    """
    if horizon not in HORIZONS: raise ValueError("Horizon")
    step=alert["interval_min"]*60;base={"alert_id":alert["id"],"horizon_bars":horizon}
    index={r[0]:i for i,r in enumerate(rows)}
    i=index.get(alert["action_ts"])
    if i is None:
        reason="action_bar_not_yet_available" if not rows or rows[-1][0]<alert["action_ts"] else "missing_action_bar"
        return {**base,"status":"unable","reason":reason}
    window=rows[i:i+horizon]
    if len(window)<horizon: return {**base,"status":"unable","reason":"insufficient_forward_bars"}
    if not continuous(window,step): return {**base,"status":"unable","reason":"gap_in_forward_bars"}
    entry=window[0][1];stop=entry-alert["stop_distance"]
    ret=100*(window[-1][4]/entry-1);touched=any(r[3]<=stop for r in window)
    outcome="miss" if touched or ret<-cost_pct else "hit" if ret>cost_pct else "neutral"
    return {**base,"status":"completed","outcome":outcome,"entry_open":entry,"return_pct":ret,
            "stop_touched":touched,"cost_pct":cost_pct,"graded_through_ts":window[-1][0]}

def grade_all(alerts,series,done=()):
    """New completed grades only; grades already in the register are never rewritten."""
    seen={(o["alert_id"],o["horizon_bars"]) for o in done}
    out=[]
    for a in alerts:
        for h in HORIZONS:
            if (a["id"],h) in seen: continue
            g=grade(a,series[a["symbol"]],h)
            if g["status"]=="completed": out.append(g)
    return out

def scorecard(alerts,outcomes):
    """Per rule and horizon. Undefined rates are None; small samples are flagged inconclusive."""
    rule={a["id"]:a["rule"] for a in alerts};table={}
    for o in outcomes:
        if o["alert_id"] not in rule: continue
        t=table.setdefault((rule[o["alert_id"]],o["horizon_bars"]),{"hit":0,"miss":0,"neutral":0,"returns":[]})
        t[o["outcome"]]+=1;t["returns"].append(o["return_pct"])
    rows=[]
    for (ident,h),t in sorted(table.items()):
        n=len(t["returns"])
        rows.append({"rule":ident,"horizon_bars":h,"graded":n,"hit":t["hit"],"miss":t["miss"],"neutral":t["neutral"],
                     "hit_rate_pct":100*t["hit"]/n if n else None,"mean_return_pct":sum(t["returns"])/n if n else None,
                     "conclusive":n>=MIN_SAMPLE})
    graded={(o["alert_id"],o["horizon_bars"]) for o in outcomes}
    pending=sum(1 for a in alerts for h in HORIZONS if (a["id"],h) not in graded)
    return {"schema":SCHEMA,"alerts":len(alerts),"pending_grades":pending,"min_sample":MIN_SAMPLE,"rows":rows,**UNVALIDATED,**FENCES}

def read_lines(path):
    p=Path(path)
    if not p.exists(): return []
    if p.is_symlink() or not p.is_file() or p.stat().st_size>64*1024*1024: raise ValueError("Register file")
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]

def append_lines(path,items):
    if not items: return
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
    with os.fdopen(fd,"a") as f:
        for x in items: f.write(json.dumps(x,sort_keys=True,allow_nan=False)+"\n")

def update(register,series,wl):
    """One pass: grade what can now be graded, then record new alerts. Returns what was added."""
    root=private(register)
    if not root.is_dir(): raise ValueError("Existing private register directory required")
    alerts=read_lines(root/"alerts.jsonl");outcomes=read_lines(root/"outcomes.jsonl")
    grades=grade_all(alerts,series,outcomes);append_lines(root/"outcomes.jsonl",grades)
    known={a["id"] for a in alerts}
    new=[a for a in scan(series,wl,alerts) if a["id"] not in known];append_lines(root/"alerts.jsonl",new)
    return {"new_alerts":new,"new_grades":grades,"scorecard":scorecard(alerts+new,outcomes+grades)}

def main():
    parser=argparse.ArgumentParser(description="Private alert register: analysis and alerting only, no orders")
    for x in ("watchlist","review-btc","review-eth","btc","eth","register"): parser.add_argument("--"+x,required=True)
    parser.add_argument("--confirm-reviewed",action="store_true")
    args=parser.parse_args()
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"): parser.error("Real data prohibited in CI")
    if not args.confirm_reviewed: parser.error("Operator data review required")
    w=read(args.watchlist);wl=watchlist(w["selection"],{k:v for k,v in w["risk_profile"].items() if k!="atr_bars"},w["interval_min"])
    reviews={"BTC":read(args.review_btc),"ETH":read(args.review_eth)}
    series={s:load(private(getattr(args,s.lower())),reviews[s],s,wl["interval_min"]) for s in SYMBOLS}
    r=update(args.register,series,wl)
    print(json.dumps({"new_alerts":r["new_alerts"],"new_grades":len(r["new_grades"]),"scorecard":r["scorecard"]},indent=2,allow_nan=False))

if __name__=="__main__": main()
