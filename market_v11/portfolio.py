"""One sequential virtual portfolio per market/strategy. No real orders."""
from decimal import Decimal as D,localcontext
from collections import Counter
from market_v8.events import NS
from market_v10.replay import sweep,rounded,fmt
from .features import build,STRATEGIES

ENGINE="v11-sequential-observed-1"
INITIAL=D("10000")
PROFILE={"id":"common","latency_ms":250,"fee_bps":10,"slippage_bps":5,"depth_fraction":"0.25"}
HOLD={"scalp_v9":5,"trend_continuation":900,"range_reversion":600,"reversal_research":900}
RISK={"entry_fraction":"0.10","max_marked_exposure":"0.15","max_drawdown":"0.05","position_stop_pct":"0.7","position_target_pct":"1.0"}
WAIT_NS=1500_000_000;DAY=86400*NS
def num(x):return round(float(x),6)

def simulate(quotes,signals,strategy,start,end):
    """Causal merge of observations and signal times, no overlapping fills.
    Mark-to-bid equity, one pending action, one position, no leverage.
    """
    if strategy not in HOLD or end<=start:raise ValueError("Invalid portfolio request")
    with localcontext() as ctx:
        ctx.prec=50
        cash=INITIAL;qty=D(0);basis=D(0);fees=D(0);realized=D(0);peak=INITIAL;maxdd=D(0)
        bid=None;entry_time=None;pending=None;halted=False;halt_reason=None;rows=[];curve=[];closed=0;wins=0;losses=0;durations=[]
        refusals=Counter();entries=0;partial_entries=0;partial_exits=0;exits=0;last_quote=None
        signal_list=[s for s in signals if s["strategy"]==strategy]
        def record(t,kind,**extra):rows.append({"observed_ns":str(t),"kind":kind,"strategy":strategy,"execution_allowed":False,**extra})
        def refuse(t,reason,**extra):
            refusals[reason]+=1;record(t,"refused",reason=reason,**extra)
        def request(t,side,reason):
            return {"side":side,"decision":t,"target":t+PROFILE["latency_ms"]*1_000_000,"reason":reason}
        def mark():
            return cash+qty*bid if bid is not None else cash
        def risk(t):
            nonlocal peak,maxdd,halted,halt_reason,pending
            eq=mark();peak=max(peak,eq);dd=1-eq/peak;maxdd=max(maxdd,dd)
            exposure=qty*bid/eq if bid is not None and eq>0 else D(0)
            if not halted and (dd>=D(RISK["max_drawdown"]) or exposure>D(RISK["max_marked_exposure"])):
                halted=True;halt_reason="drawdown" if dd>=D(RISK["max_drawdown"]) else "exposure"
                if pending and pending["side"]=="BUY":refuse(t,"risk_halt_cancelled_entry");pending=None
                record(t,"risk_halt",reason=halt_reason,equity=fmt(eq))
            return eq
        # Preserve local observation sequence; signal cannot fill at its own timestamp.
        seq=[(q["recv"],0,q) for q in quotes if start<=q["recv"]<end]
        seq.extend((int(s["observed_ns"]),1,s) for s in signal_list if start<=int(s["observed_ns"])<end)
        seq.sort(key=lambda x:(x[0],x[2]["seq"],x[1]))
        last_curve_bucket=None
        for t,kind,item in seq:
            if pending and t>pending["target"]+WAIT_NS:
                side=pending["side"];refuse(t,"entry_timeout" if side=="BUY" else "exit_timeout")
                pending=None
                if side=="SELL":halted=True;halt_reason="unresolved_exit_timeout"
            if kind==1:
                if halted:refuse(t,"portfolio_halted",signal_seq=item["seq"])
                elif qty>0 or pending:refuse(t,"portfolio_busy",signal_seq=item["seq"])
                elif last_quote is None or t-last_quote["recv"]>2*NS or t-last_quote["venue"]>2*NS:refuse(t,"stale_book",signal_seq=item["seq"])
                elif t//DAY*DAY+DAY-t< (HOLD[strategy]+10)*NS:refuse(t,"utc_session_cutoff",signal_seq=item["seq"])
                else:
                    pending=request(t,"BUY","strategy_signal");record(t,"entry_signal",signal_seq=item["seq"])
                continue
            q=item
            if q["venue"] is None or not 0<=t-q["venue"]<=2*NS:
                refuse(t,"invalid_quote_timestamp");halted=True;halt_reason="invalid_quote_timestamp";pending=None
                continue
            if last_quote is not None and t-last_quote["recv"]>3*NS and (qty>0 or pending):
                halted=True;halt_reason="quote_silence";pending=None
                record(t,"risk_halt",reason=halt_reason)
            bid=D(q["bids"][0][0]);ask=D(q["asks"][0][0]);last_quote=q
            eq=risk(t)
            if pending and t>=pending["target"] and t>pending["decision"]:
                order=pending;pending=None
                if order["side"]=="BUY":
                    if halted:refuse(t,"portfolio_halted")
                    elif (ask-bid)*20000/(ask+bid)>20:refuse(t,"entry_spread_too_wide")
                    elif t//DAY*DAY+DAY-t<(HOLD[strategy]+10)*NS:refuse(t,"utc_session_cutoff")
                    else:
                        budget=min(cash,eq*D(RISK["entry_fraction"]))
                        target=rounded(budget/((ask+bid)/2))
                        fill=sweep(q["asks"],target,"BUY",PROFILE,budget)
                        if not fill["qty"]:refuse(t,"no_entry_liquidity")
                        else:
                            basis=fill["gross"]+fill["fee"];cash-=basis;qty=fill["qty"];fees+=fill["fee"]
                            if cash<0 or basis>budget:raise ValueError("Cash invariant")
                            entries+=1;entry_time=t;partial_entries+=int(fill["remaining"]>0)
                            record(t,"entry_fill",decision_ns=str(order["decision"]),qty=fmt(qty),cost=fmt(basis),fee=fmt(fill["fee"]),cash=fmt(cash),partial=fill["remaining"]>0)
                elif qty>0:
                    fill=sweep(q["bids"],qty,"SELL",PROFILE)
                    sold=fill["qty"]
                    if sold>0:
                        allocation=basis*sold/qty;proceeds=fill["gross"]-fill["fee"];pnl=proceeds-allocation
                        cash+=proceeds;qty-=sold;basis-=allocation;realized+=pnl;fees+=fill["fee"];exits+=1
                        record(t,"exit_fill",decision_ns=str(order["decision"]),qty=fmt(sold),proceeds=fmt(proceeds),fee=fmt(fill["fee"]),realized_pnl=fmt(pnl),reason=order["reason"],remaining_qty=fmt(qty))
                    if qty>0:
                        partial_exits+=1;halted=True;halt_reason="unresolved_partial_exit"
                        record(t,"unresolved",reason=halt_reason,remaining_qty=fmt(qty))
                    else:
                        # Compare complete episode proceeds to original entry basis.
                        closed+=1;durations.append((t-entry_time)/NS)
                        wins+=int(pnl>0);losses+=int(pnl<0);basis=D(0);entry_time=None
            eq=risk(t)
            # Once risk halts, exit attempt permitted unless an earlier exit already failed.
            if qty>0 and pending is None and halt_reason not in ("unresolved_partial_exit","unresolved_exit_timeout","invalid_quote_timestamp","quote_silence"):
                ret=100*(qty*bid/basis-1)
                reason=None
                if halted:reason="risk_exit"
                elif t//DAY!=entry_time//DAY or DAY-t%DAY<=10*NS:reason="utc_session_exit"
                elif ret<=-D(RISK["position_stop_pct"]):reason="observed_stop"
                elif ret>=D(RISK["position_target_pct"]):reason="observed_target"
                elif t-entry_time>=HOLD[strategy]*NS:reason="max_hold"
                if reason:pending=request(t,"SELL",reason);record(t,"exit_signal",reason=reason)
            bucket=t//(60*NS)
            if last_curve_bucket!=bucket:
                curve.append({"ns":str(t),"equity":num(eq)});last_curve_bucket=bucket
        if pending:refuse(end,"capture_ended_pending_"+pending["side"].lower())
        eq=mark();unrealized=qty*bid-basis if qty and bid is not None else D(0)
        if abs(eq-(INITIAL+realized+unrealized))>D("1e-35"):raise ValueError("Portfolio accounting mismatch")
        if qty:record(end,"unresolved",reason="capture_ended_with_position",remaining_qty=fmt(qty))
        curve.append({"ns":str(end),"equity":num(eq)})
        return {"strategy":strategy,"initial":fmt(INITIAL),"cash":fmt(cash),"position_qty":fmt(qty),"equity":fmt(eq),
          "marked_return_pct":num(100*(eq/INITIAL-1)),"realized_pnl":fmt(realized),"unrealized_pnl":fmt(unrealized),"fees":fmt(fees),
          "max_drawdown_pct":num(100*maxdd),"signals":len(signal_list),"entries":entries,"closed":closed,"wins":wins,"losses":losses,
          "partial_entries":partial_entries,"partial_exits":partial_exits,"exit_fills":exits,"unresolved":bool(qty),
          "halted":halted,"halt_reason":halt_reason,"mean_closed_hold_seconds":num(sum(durations)/len(durations)) if durations else None,
          "refusals":dict(refusals),"curve":curve,"rows":rows}

def compare(events):
    data=build(events)
    if not data["complete"]:return {**data,"portfolios":[]}
    # Common evaluation start = first minute with fully warmed context, same for scalping.
    ready=next((int(x["observed_ns"]) for x in data["contexts"] if x["context"] is not None),None)
    if ready is None:return {**data,"portfolios":[],"reason":"insufficient_four_hour_context"}
    end=events[-1]["recv_ns"]
    signals=[s for s in data["signals"] if ready<=int(s["observed_ns"])<end]
    portfolios=[simulate(data["quotes"],signals,s,ready,end) for s in ("scalp_v9",*STRATEGIES)]
    return {**data,"portfolios":portfolios,"evaluation_start_ns":str(ready),"evaluation_end_ns":str(end)}
