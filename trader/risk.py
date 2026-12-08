"""Risk Engine: one gate for every entry, latched halts, bot drift disabling.

Halts and disabled bots never clear themselves: only an operator command does.
A close-based drawdown halt exits at the next open; it does not guarantee a stop price.
"""
from datetime import date
from decimal import Decimal as D
from . import portfolio as pf

def begin_day(state,day):
    """Capture the UTC day's equity BEFORE its first fill or market-price update.

    The previous close is the reference for carried positions, so an overnight
    gap and the first bar's execution costs count towards the daily loss limit.
    Repeated calls on the same day (including after restart) preserve both the
    reference and the daily latch. Only the daily latch resets on a new day;
    global halts, operator controls and disabled bots remain untouched.
    """
    if not isinstance(day,str) or date.fromisoformat(day).isoformat()!=day:
        raise ValueError("Risk day must be a UTC date in YYYY-MM-DD format")
    previous=state["day"]
    if previous==day:return
    if previous is not None and day<previous:
        raise ValueError("Risk day cannot move backwards")
    with pf.ctx():start=pf.equity(state["portfolio"])
    state["day"]=day
    state["day_start_equity"]=pf.fmt(start)
    state["daily_block"]=False

def evaluate_close(state,cfg,events,day):
    """After marking at a bar close: drawdown, daily loss and peak bookkeeping.

    The caller must use begin_day before mutating this day's portfolio. Taking
    a missing reference here would silently erase the first bar's losses.
    """
    if day is None or state["day"]!=day:
        raise ValueError("begin_day must run before this day's fills and marks")
    with pf.ctx():
        p=state["portfolio"];eq=pf.equity(p)
        peak=max(D(state["peak"]),eq);state["peak"]=pf.fmt(peak)
        dd=1-eq/peak if peak>0 else D(0)
        state["max_drawdown_pct"]=pf.fmt(max(D(state["max_drawdown_pct"]),dd*100))
        if dd>=D(cfg["drawdown_halt"]) and not state["halt"]:
            state["halt"]="global_drawdown";events.append({"kind":"global_halt","reason":"global_drawdown","drawdown_pct":pf.fmt(dd*100)})
        start=D(state["day_start_equity"])
        if start>0 and start-eq>=start*D(cfg["daily_loss_limit"]) and not state["daily_block"]:
            state["daily_block"]=True;events.append({"kind":"risk_block","reason":"daily_loss_limit"})

def entry_refusal(state,cfg,bot,symbol,news_block,data_ok,market=None):
    """Return a reason string to refuse a new entry, or None to allow it.
    `market` carries closed-bar context: vol_ratio per symbol, BTC/ETH correlation, regime, evidence."""
    m=market or {}
    p=state["portfolio"];b=state["bots"][bot]
    if state["kill"]:return "operator_kill_switch"
    if state["halt"]:return "global_halted"
    if b["status"]!="active":return "bot_"+b["status"]
    if not data_ok:return "data_gap_or_stale"
    if state["daily_block"]:return "daily_loss_limit"
    if news_block:return "news_risk:"+news_block
    vr=(m.get("vol_ratio") or {}).get(symbol)
    if vr is not None and vr>float(cfg["vol_spike_ratio"]):return "excessive_volatility"
    if cfg["regime_filter"] and m.get("regime_unfavourable"):return "regime_unfavourable"
    eq=pf.equity(p);budget=eq*D(cfg["slot_fraction"])
    if budget<=0:return "no_budget"
    if budget>D(p["cash"]):return "insufficient_cash"
    # Caps are checked against post-cost equity (fees and slippage reduce equity on entry).
    post=eq-budget*D(cfg["fee_bps"]+cfg["slippage_bps"])/10000
    if pf.marked(p)+budget>post*D(cfg["max_exposure"]):return "max_exposure"
    if pf.symbol_value(p,symbol)+budget>post*D(cfg["symbol_cap"]):return "symbol_cap"
    c=m.get("correlation")
    if c is not None and c>=float(cfg["correlation_threshold"]) and pf.marked(p)+budget>post*D(cfg["correlated_exposure_cap"]):
        return "correlated_exposure"
    return None

def must_exit(state,bot):
    return bool(state["kill"] or state["halt"] or state["bots"][bot]["status"] in ("disabled","stopped"))

def after_trade(state,cfg,fill,events):
    """Drift detection on closed trades: consecutive losses or bot loss limit disables the bot."""
    b=state["bots"][fill["bot"]];pnl=D(fill["pnl"])
    b["realized"]=pf.fmt(D(b["realized"])+pnl);b["closed"]+=1
    if pnl>0:b["wins"]+=1;b["consecutive_losses"]=0
    elif pnl<0:b["losses"]+=1;b["consecutive_losses"]+=1
    reason=None
    if b["consecutive_losses"]>=cfg["max_consecutive_losses"]:reason="drift_consecutive_losses"
    elif D(b["realized"])<=-D(state["portfolio"]["initial"])*D(cfg["bot_loss_limit"]):reason="drift_bot_loss_limit"
    if reason and b["status"]=="active":
        b["status"]="disabled";b["disabled_reason"]=reason
        events.append({"kind":"bot_disabled","bot":fill["bot"],"reason":reason})
