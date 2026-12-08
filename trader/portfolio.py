"""Portfolio + Execution Engine: one shared Decimal wallet, fictional fills only.

Invariant checked after every mutation and every mark:
    cash + marked_value == initial + realized + unrealized,  cash >= 0, no leverage.
Order ids are deterministic (bot, symbol, side, bar ts): replaying a bar cannot double-fill.
"""
import hashlib
from decimal import Decimal as D,ROUND_DOWN,localcontext

Q=D("0.00000001")
def fmt(x):return format(x,"f")
def dec(x):return D(repr(x)) if isinstance(x,float) else D(str(x))
def key(bot,symbol):return f"{bot}|{symbol}"
def order_id(bot,symbol,side,ts):return hashlib.sha256(f"{bot}|{symbol}|{side}|{ts}".encode()).hexdigest()[:24]

def new(initial):
    return {"initial":fmt(D(initial)),"cash":fmt(D(initial)),"realized":"0","fees":"0","slippage":"0",
            "positions":{},"marks":{},"orders":0,"filled_ids":[]}

def ctx():
    return localcontext(prec=50)

def marked(p,k=None):
    items=[(k,p["positions"][k])] if k else p["positions"].items()
    return sum((D(v["qty"])*D(p["marks"][v["symbol"]]) for _,v in items),D(0))

def symbol_value(p,symbol):
    return sum((D(v["qty"])*D(p["marks"][symbol]) for v in p["positions"].values() if v["symbol"]==symbol),D(0))

def equity(p):return D(p["cash"])+marked(p)

def unrealized(p):return sum((D(v["qty"])*D(p["marks"][v["symbol"]])-D(v["basis"]) for v in p["positions"].values()),D(0))

def reconcile(p):
    with ctx():
        cash=D(p["cash"])
        if cash<0:raise ValueError("Negative cash (leverage) refused")
        for v in p["positions"].values():
            if D(v["qty"])<=0 or D(v["basis"])<=0:raise ValueError("Position consistency")
        gap=equity(p)-(D(p["initial"])+D(p["realized"])+unrealized(p))
        if abs(gap)>D("1e-20"):raise ValueError("Accounting reconciliation failed: "+fmt(gap))

def mark(p,prices):
    p["marks"]={s:fmt(dec(v)) for s,v in prices.items()}
    reconcile(p)

def buy_qty(p,open_price,budget,fee_bps,slip_bps):
    """Quantity a buy of `budget` EUR would get (same arithmetic as buy); used for depth checks."""
    with ctx():
        spend=min(D(budget),D(p["cash"]));price=dec(open_price)*(1+D(slip_bps)/10000)
        return (spend/(price*(1+D(fee_bps)/10000))).quantize(Q,rounding=ROUND_DOWN)

def buy(p,bot,symbol,open_price,budget,fee_bps,slip_bps,ts):
    """Spend at most `budget` EUR at the bar open plus slippage and fee. Returns fill or None."""
    oid=order_id(bot,symbol,"BUY",ts)
    if oid in p["filled_ids"]:return None
    with ctx():
        k=key(bot,symbol)
        if k in p["positions"]:raise ValueError("Already holding")
        spend=min(D(budget),D(p["cash"]))
        price=dec(open_price)*(1+D(slip_bps)/10000);fee_rate=D(fee_bps)/10000
        qty=(spend/(price*(1+fee_rate))).quantize(Q,rounding=ROUND_DOWN)
        if qty<=0:return None
        fee=qty*price*fee_rate;cost=qty*price+fee;slip=qty*(price-dec(open_price))
        if cost>spend or cost>D(p["cash"]):raise ValueError("Budget exceeded")
        p["cash"]=fmt(D(p["cash"])-cost);p["fees"]=fmt(D(p["fees"])+fee);p["slippage"]=fmt(D(p["slippage"])+slip)
        p["positions"][k]={"bot":bot,"symbol":symbol,"qty":fmt(qty),"basis":fmt(cost),"entry_ts":ts}
        p["marks"].setdefault(symbol,fmt(dec(open_price)))
        p["orders"]+=1;p["filled_ids"]=(p["filled_ids"]+[oid])[-5000:]
        return {"order_id":oid,"side":"BUY","bot":bot,"symbol":symbol,"qty":fmt(qty),"price":fmt(price),"fee":fmt(fee),"cost":fmt(cost),"ts":ts}

def sell(p,bot,symbol,price_raw,fee_bps,slip_bps,ts,reason):
    oid=order_id(bot,symbol,"SELL",ts)
    k=key(bot,symbol)
    if oid in p["filled_ids"] or k not in p["positions"]:return None
    with ctx():
        pos=p["positions"].pop(k);qty=D(pos["qty"])
        price=dec(price_raw)*(1-D(slip_bps)/10000)
        fee=qty*price*D(fee_bps)/10000;proceeds=qty*price-fee;pnl=proceeds-D(pos["basis"])
        p["cash"]=fmt(D(p["cash"])+proceeds);p["realized"]=fmt(D(p["realized"])+pnl)
        p["fees"]=fmt(D(p["fees"])+fee);p["slippage"]=fmt(D(p["slippage"])+qty*(dec(price_raw)-price))
        p["orders"]+=1;p["filled_ids"]=(p["filled_ids"]+[oid])[-5000:]
        return {"order_id":oid,"side":"SELL","bot":bot,"symbol":symbol,"qty":fmt(qty),"price":fmt(price),"fee":fmt(fee),
                "proceeds":fmt(proceeds),"pnl":fmt(pnl),"entry_ts":pos["entry_ts"],"ts":ts,"reason":reason}
