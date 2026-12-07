"""Learning Engine: walk-forward re-selection of the 120 variants on PAST bars only.

At a re-selection point t, each variant is replayed by the V20 engine on the trailing
window ending at the last completed bar (normal and doubled costs). Eligibility mirrors
the tournament's development rule. Zero selection is a valid outcome.
The result is a proposal; it is applied only by operator approval, or automatically in
paper mode when learning_mode == "auto_paper" (journaled either way).
"""
from market_v20.rules import catalog,build,GROUPS,WARMUP
from market_v20.tournament import simulate,regimes,SYMBOLS,INITIAL
from .decision import evidence

def select(series,end,cfg):
    """Choose at most one variant per bot from bars [end-window, end). Never reads bar `end`."""
    step=cfg["interval_min"]*60
    bars=cfg["learning_window_days"]*86400//step
    lo=max(0,end-bars-WARMUP)
    window={s:series[s][lo:end] for s in SYMBOLS}
    n=len(window["BTC"])
    if n<WARMUP+20:return {"selected":{},"evaluated":0,"window":None,"reason":"insufficient_history"}
    if any(b[0]-a[0]!=step for s in SYMBOLS for a,b in zip(window[s],window[s][1:])):
        return {"selected":{},"evaluated":0,"window":None,"reason":"gap_in_window"}
    sig={s:build(window[s]) for s in SYMBOLS};labels=regimes(window["BTC"],cfg["interval_min"])
    normal=(cfg["fee_bps"],cfg["slippage_bps"]);stress=(2*cfg["fee_bps"],2*cfg["slippage_bps"])
    rows=[]
    for item in catalog():
        a=simulate(window,sig,{item["bot"]:item["id"]},WARMUP,n,normal,labels)
        z=simulate(window,sig,{item["bot"]:item["id"]},WARMUP,n,stress,labels)
        ok=not a["risk_halted"] and not z["risk_halted"] and min(a["ending_eur"],z["ending_eur"])>INITIAL and z["orders"]>=cfg["min_dev_orders"]
        score=min(a["return_pct"],z["return_pct"])-max(a["max_drawdown_pct"],z["max_drawdown_pct"])
        rows.append({"id":item["id"],"bot":item["bot"],"eligible":ok,"score":round(score,6),"stress_return_pct":round(z["return_pct"],6),"stress_orders":z["orders"],"_ev":(a,z)})
    chosen={}
    for bot,_ in GROUPS:
        el=sorted((r for r in rows if r["bot"]==bot and r["eligible"]),key=lambda r:(-r["score"],r["id"]))
        if el:chosen[bot]=el[0]["id"]
    win=[window["BTC"][WARMUP][0],window["BTC"][-1][0]]
    ev={r["bot"]:evidence(*r["_ev"],win) for r in rows if chosen.get(r["bot"])==r["id"]}
    for r in rows:r.pop("_ev")
    return {"selected":chosen,"evidence":ev,"evaluated":len(rows),"eligible":sum(r["eligible"] for r in rows),
            "window":[window["BTC"][WARMUP][0],window["BTC"][-1][0]],"top":sorted(rows,key=lambda r:-r["score"])[:10],"reason":None}
