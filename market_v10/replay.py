"""Bounded causal microstructure + independent spot round-trip experiments.
No live feed, order routes, leverage, account keys or profitability estimate.
"""
from bisect import bisect_left
from collections import Counter,deque
from decimal import Decimal as D,localcontext,ROUND_DOWN
from market_v8.events import NS,check
from market_v8.book import Book
from market_v9.scanner import Scanner,CONFIG as SCAN_CONFIG

ENGINE="v10-observed-book-sweep-1"
Q=D("0.00000001")
MAX_TRIALS=128
PROFILES=(
 {"id":"latency_low","latency_ms":50,"fee_bps":10,"slippage_bps":2,"depth_fraction":"0.25"},
 {"id":"reference","latency_ms":250,"fee_bps":10,"slippage_bps":5,"depth_fraction":"0.25"},
 {"id":"stress","latency_ms":1000,"fee_bps":15,"slippage_bps":10,"depth_fraction":"0.10"},
)
BUDGET=D("100");HOLD_NS=5*NS;WAIT_NS=1500_000_000

def fmt(x):return format(x,"f")
def rounded(x):return x.quantize(Q,rounding=ROUND_DOWN)
def n(x):return round(float(x),6)
def pct(a,b):return (a/b-1)*100

def micro(book,trades,t):
    """Available top ten levels and preceding observed aggressor trade flow."""
    if not book.valid:return None
    bids,asks=book.levels("bids"),book.levels("asks")
    bid,bq=map(D,bids[0]);ask,aq=map(D,asks[0]);mid=(bid+ask)/2
    bv=sum(D(q) for _,q in bids);av=sum(D(q) for _,q in asks)
    buy=sum(q for ts,q,side in trades if t-ts<=5*NS and side=="buy")
    sell=sum(q for ts,q,side in trades if t-ts<=5*NS and side=="sell")
    return {"mid":fmt(mid),"microprice":fmt((ask*bq+bid*aq)/(bq+aq)),
      "spread_bps":n((ask-bid)*10000/mid),"depth_imbalance":n((bv-av)/(bv+av)),
      "bid_depth_qty":fmt(bv),"ask_depth_qty":fmt(av),
      "bid_depth_notional":fmt(sum(D(p)*D(q) for p,q in bids)),
      "ask_depth_notional":fmt(sum(D(p)*D(q) for p,q in asks)),
      "aggressive_buy_qty_5s":fmt(buy),"aggressive_sell_qty_5s":fmt(sell),
      "signed_trade_imbalance_5s":n((buy-sell)/(buy+sell)) if buy+sell else None,
      "available_bid_levels":len(bids),"available_ask_levels":len(asks)}

def timeline(events):
    if not 1<=len(events)<=50000:raise ValueError("Event budget")
    s=Scanner();book=Book();trades=deque();quotes=[];candidates=[]
    with localcontext() as ctx:
        ctx.prec=50
        for e in events:
            row=s.consume(e)
            t=e["recv_ns"];kind=e["kind"]
            if s.fatal:
                book.invalidate();continue
            if kind in ("start","end","gap"):book.invalidate();trades.clear()
            elif kind.startswith("book_"):
                book.apply(e)
                if book.valid:
                    bids,asks=book.levels("bids"),book.levels("asks")
                    quotes.append({"seq":e["seq"],"recv":t,"venue":e["event_ns"],
                                   "bids":bids,"asks":asks,"mid":(D(bids[0][0])+D(asks[0][0]))/2})
            elif kind=="trade":
                if trades and t-trades[-1][0]>3*NS:trades.clear()
                trades.append((t,D(e["payload"]["qty"]),e["payload"]["side"]))
            while trades and t-trades[0][0]>5*NS:trades.popleft()
            if row and row["status"]=="candidate":
                m=micro(book,trades,t)
                if m is None:raise ValueError("Scanner candidate without book")
                candidates.append({"seq":row["seq"],"observed_ns":str(t),"score":row["score"],
                    "flags":row["flags"],"scanner_metrics":row["metrics"],"microstructure":m})
    return {"source":events[0]["source"],"symbol":events[0]["symbol"],"session":events[0]["session"],
            "complete":s.clean_end,"fatal":s.fatal,"events":len(events),
            "quotes":quotes,"candidates":candidates,"end_ns":events[-1]["recv_ns"]}

def sweep(levels,qty,side,profile,budget=None):
    """Single visible-book counterfactual, cap liquidity by haircut.
    Cancel unfilled residual immediately. No resting orders or queue model.
    """
    if side not in ("BUY","SELL"):raise ValueError("Invalid side")
    fee_rate=D(profile["fee_bps"])/10000;slip=D(profile["slippage_bps"])/10000
    fraction=D(profile["depth_fraction"]);remaining=qty;gross=D(0);fees=D(0);notional=D(0);fills=[]
    for p,q in levels:
        p=D(p);available=rounded(D(q)*fraction)
        px=p*(1+slip if side=="BUY" else 1-slip)
        take=min(remaining,available)
        if budget is not None:take=min(take,rounded(max(D(0),budget-gross-fees)/(px*(1+fee_rate))))
        take=rounded(take)
        if take<=0:continue
        value=take*px;fee=value*fee_rate
        gross+=value;fees+=fee;notional+=take*p;remaining-=take
        fills.append({"qty":fmt(take),"displayed_price":fmt(p),"simulated_price":fmt(px),"fee":fmt(fee)})
        if remaining<=0:break
    done=qty-remaining
    return {"qty":done,"remaining":remaining,"gross":gross,"fee":fees,"displayed_notional":notional,"levels":fills}

def next_quote(quotes,times,decision,latency_ms,end_ns):
    target=decision+latency_ms*1_000_000
    i=bisect_left(times,target)
    if i>=len(quotes):return None,"no_later_book_observation"
    q=quotes[i]
    if q["recv"]<=decision or q["recv"]>=end_ns or q["recv"]>target+WAIT_NS:
        return None,"execution_window_expired"
    if q["venue"] is None:return None,"missing_venue_timestamp"
    if not 0<=q["recv"]-q["venue"]<=2*NS:return None,"stale_or_skewed_book"
    return q,None

def episode(candidate,quotes,times,end_ns,profile):
    """Independent 100-unit virtual budget. No summation into a portfolio."""
    with localcontext() as ctx:
        ctx.prec=50
        t=int(candidate["observed_ns"])
        row={"candidate_seq":candidate["seq"],"signal_ns":candidate["observed_ns"],"profile":profile["id"],
             "signal_score":candidate["score"],"microstructure":candidate["microstructure"],
             "status":"refused","reason":None,"execution_allowed":False,"net_pnl":None,"net_return_pct":None}
        q,reason=next_quote(quotes,times,t,profile["latency_ms"],end_ns)
        if reason:return {**row,"reason":reason}
        mid=q["mid"];spread=(D(q["asks"][0][0])-D(q["bids"][0][0]))*10000/mid
        if spread>D(str(SCAN_CONFIG["spread_max_bps"])):return {**row,"reason":"entry_spread_too_wide"}
        # Quantity target uses signal mid and fixed budget; actual quote + fees caps spending.
        target=rounded(BUDGET/D(candidate["microstructure"]["mid"]))
        entry=sweep(q["asks"],target,"BUY",profile,BUDGET)
        if not entry["qty"]:return {**row,"reason":"no_displayed_entry_liquidity"}
        bought=entry["qty"];cost=entry["gross"]+entry["fee"]
        if cost>BUDGET or bought>target:raise ValueError("Budget invariant")
        row.update(status="open_unresolved",reason="exit_unavailable",requested_qty=fmt(target),entry_qty=fmt(bought),
          entry_unfilled_qty=fmt(entry["remaining"]),entry_cost=fmt(cost),entry_fees=fmt(entry["fee"]),
          entry_ns=str(q["recv"]),entry_delay_ms=n(D(q["recv"]-t)/1_000_000),
          entry_vwap=fmt(entry["gross"]/bought),entry_mid=fmt(mid),entry_levels=entry["levels"],
          exit_qty="0",remaining_qty=fmt(bought),exit_fees="0")
        decision=q["recv"]+HOLD_NS
        x,reason=next_quote(quotes,times,decision,profile["latency_ms"],end_ns)
        if reason:return {**row,"reason":"exit_"+reason}
        # Never reject an exit merely because the spread widened: charge observed costs.
        exit=sweep(x["bids"],bought,"SELL",profile)
        sold=exit["qty"]
        row.update(exit_ns=str(x["recv"]),exit_qty=fmt(sold),remaining_qty=fmt(exit["remaining"]),exit_fees=fmt(exit["fee"]),
                   exit_mid=fmt(x["mid"]),exit_levels=exit["levels"],exit_proceeds=fmt(exit["gross"]-exit["fee"]))
        if sold<bought:
            row["reason"]="partial_or_zero_exit_liquidity"
            # No invented liquidation price; partial cash proceeds recorded, no full-trade return.
            return row
        pnl=exit["gross"]-exit["fee"]-cost
        mid_move=bought*(x["mid"]-mid)
        spread_depth=(entry["displayed_notional"]-bought*mid)+(bought*x["mid"]-exit["displayed_notional"])
        slippage=(entry["gross"]-entry["displayed_notional"])+(exit["displayed_notional"]-exit["gross"])
        fees=entry["fee"]+exit["fee"]
        if abs(pnl-(mid_move-spread_depth-slippage-fees))>D("1e-35"):raise ValueError("Cost reconciliation")
        row.update(status="closed",reason=None,exit_vwap=fmt(exit["gross"]/sold),net_pnl=fmt(pnl),
          net_return_pct=n(100*pnl/BUDGET),gross_mid_move=fmt(mid_move),spread_depth_cost=fmt(spread_depth),
          slippage_cost=fmt(slippage),total_fees=fmt(fees),cost_reconciliation=True)
        return row

def research(events):
    t=timeline(events);base={k:t[k] for k in ("source","symbol","session","complete","fatal","events")}
    candidates=t["candidates"]
    if not t["complete"]:
        return {**base,"candidates":len(candidates),"tested":0,"omitted":len(candidates),"rows":[],"reason":"incomplete_or_invalid_capture"}
    selected=candidates[:MAX_TRIALS];quotes=t["quotes"];times=[x["recv"] for x in quotes]
    rows=[episode(c,quotes,times,t["end_ns"],p) for c in selected for p in PROFILES]
    return {**base,"candidates":len(candidates),"tested":len(selected),"omitted":len(candidates)-len(selected),"rows":rows,"reason":None}

def statistics(rows):
    out=[]
    for p in PROFILES:
        rr=[r for r in rows if r["profile"]==p["id"]];closed=[r for r in rr if r["status"]=="closed"]
        returns=[r["net_return_pct"] for r in closed]
        out.append({"profile":p["id"],"trials":len(rr),"closed":len(closed),
            "unresolved":sum(r["status"]=="open_unresolved" for r in rr),"refused":sum(r["status"]=="refused" for r in rr),
            "partial_entry":sum(D(r.get("entry_unfilled_qty","0"))>0 for r in rr),
            "positive_closed":sum(D(r["net_pnl"])>0 for r in closed),
            "negative_closed":sum(D(r["net_pnl"])<0 for r in closed),
            "mean_closed_return_pct":round(sum(returns)/len(returns),6) if returns else None,
            "worst_closed_return_pct":min(returns) if returns else None})
    return out
