"""Deterministic audit of fixed strategy results. No LLM performs arithmetic."""
from collections import Counter
from math import sqrt
from statistics import mean,pstdev
from paper_engine import Candle
from .lab import flat,_run_prepared,CATALOG,regimes
from .strategies import STRATEGIES
from .warehouse_report import reference
from .advanced import validate

def trade_metrics(orders):
    cost=None; pnl=[]
    for o in orders:
        if o["side"]=="BUY":
            if cost is not None:raise ValueError("Unexpected second buy")
            cost=o["qty"]*o["price"]+o["fee"]
        elif o["side"]=="SELL" and cost is not None:
            pnl.append(o["qty"]*o["price"]-o["fee"]-cost);cost=None
        else:raise ValueError("Invalid order sequence")
    gains=sum(x for x in pnl if x>0);losses=-sum(x for x in pnl if x<0)
    return {"closed_trades":len(pnl),"realized_profit":gains,"realized_loss":losses,
            "profit_factor":gains/losses if losses else None,
            "win_rate":sum(x>0 for x in pnl)/len(pnl) if pnl else None,"open_trade_excluded":cost is not None}

def metrics(result,interval):
    values=[result["initial"]]+[v["equity"] for v in result["curve"]]
    returns=[b/a-1 for a,b in zip(values,values[1:])]
    sigma=pstdev(returns);down=sqrt(mean(min(0,r)**2 for r in returns))
    periods=365*86400000/interval
    return {"sharpe_per_bar":mean(returns)/sigma if sigma else None,
            "sortino_per_bar":mean(returns)/down if down else None,
            "sharpe_annualized_sqrt_time":mean(returns)/sigma*sqrt(periods) if sigma else None,
            "sortino_annualized_sqrt_time":mean(returns)/down*sqrt(periods) if down else None,
            **trade_metrics(result["orders"])}

def audit_market(bars,interval=86400000):
    validate(bars,interval)
    if not 30<=len(bars)<=5000:raise ValueError("30–5000 bars required")
    f=flat(bars,interval); candles=[Candle(b.ts,b.open,b.close) for b in bars]
    labels=regimes(bars,interval)["labels"]; idx={b.ts:i for i,b in enumerate(bars)}
    baseline=reference(bars,exposure=.10); full=reference(bars,exposure=1.)
    output=[]
    for name in sorted([*STRATEGIES,*CATALOG]):
        r=_run_prepared(candles,f,name,None,None,interval,{"audit":True})
        event=r["risk_event"]
        if event is not None:
            i=idx[event["ts"]]-(event["stage"]=="open")
            event={**event,"observable_regime":labels[i] if i>=0 else "warmup"}
        output.append({"id":name,"return_pct":r["return_pct"],"drawdown_pct":r["max_drawdown_pct"],
            "fees":r["fees"],"halted":r["halted"],"halt_event":event,"eligible":r["rank_eligible"],
            "excess_vs_10pct_passive_pct":r["return_pct"]-baseline["buy_hold_return_pct"],**metrics(r,interval)})
    return {"count":len(bars),"first":bars[0].ts,"last":bars[-1].ts,
            "baseline_10pct":baseline,"baseline_full_exposure":full,
            "baseline_full_note":"100% initial passive exposure, entry costs, marked at final close, no risk halt; not risk-matched.",
            "runs":output,"negative_count":sum(x["return_pct"]<0 for x in output),
            "halts":sum(x["halted"] for x in output),
            "halt_regimes":dict(Counter(x["halt_event"]["observable_regime"] for x in output if x["halt_event"])),
            "note":"Regime observed at or before trigger; not a causal explanation. Drawdown measured open/close only. Zero risk-free/target return; sqrt-time annualization is heuristic. Profit factor excludes open positions and is null without realized losses."}
