"""F07 event-driven paper simulator. No exchange client or real order route.
All financial balances are decimal strings, prices/fills are simulated.
"""
from copy import deepcopy
from decimal import Decimal as D, ROUND_DOWN, ROUND_UP, InvalidOperation, localcontext

HOUR=3600000
Q=D("0.00000001")
FEE=D("0.001")
SLIP=D("0.0005")
ENTRY=D("0.10")
EXPOSURE_LIMIT=D("0.15")
DRAWDOWN=D("0.05")
QUOTE_AGE=10000
BAR_DELAY=30000
SIGNAL_AGE=30000
DEMO_BARS=180
ENGINE="f07-decimal-demo-1"

def fmt(v):
    return format(v,"f")

def amount(v,rounding=ROUND_DOWN):
    return v.quantize(Q,rounding=rounding)

def price(v):
    if not isinstance(v,str) or not 1<=len(v)<=40:raise ValueError("Invalid price encoding")
    x=D(v)
    if not x.is_finite() or not Q<=x<=D("1000000000000"):raise ValueError("Invalid price")
    return x

def new_state():
    return {"engine":ENGINE,"mode":"synthetic_event_replay","status":"running","reason":None,
            "initial":"10000.00000000","cash":"10000.00000000","qty":"0.00000000",
            "cost_basis":"0.00000000","realized_pnl":"0.00000000","fees":"0.00000000",
            "equity":"10000.00000000","peak":"10000.00000000","drawdown_pct":"0",
            "exposure_pct":"0","last_bid":None,"last_quote_ts":None,"last_bar_ts":None,
            "last_received":None,"closes":[],"pending":None,"cursor":0,"fills":0}

def halt(s,reason):
    s["status"]="halted";s["reason"]=reason;s["pending"]=None

def mark(s,bid):
    cash,qty=D(s["cash"]),D(s["qty"])
    value=amount(qty*bid);equity=cash+value;peak=max(D(s["peak"]),equity)
    drawdown=1-equity/peak
    exposure=value/equity if equity>0 else D(1)
    s.update(equity=fmt(equity),peak=fmt(peak),
             drawdown_pct=fmt(max(D(s["drawdown_pct"]),100*drawdown)),
             exposure_pct=fmt(100*exposure),last_bid=fmt(bid))
    if drawdown>=DRAWDOWN:halt(s,"drawdown_limit")
    elif exposure>EXPOSURE_LIMIT:halt(s,"marked_exposure_limit")

def execute_quote(s,bid,ask,ts):
    pending=s["pending"]
    if pending is None or ts<=pending["observed_at"]:return None
    if ts-pending["observed_at"]>SIGNAL_AGE:
        halt(s,"signal_expired");return None
    cash,qty=D(s["cash"]),D(s["qty"])
    side=pending["side"];s["pending"]=None
    if side=="BUY" and qty==0:
        p=ask*(1+SLIP)
        budget=min(cash,D(s["equity"])*ENTRY)
        if budget<=2*Q:return None
        q=amount((budget-2*Q)/(p*(1+FEE)))
        if q<=0:return None
        cost=amount(q*p,ROUND_UP);fee=amount(cost*FEE,ROUND_UP)
        if cost+fee>budget or cost+fee>cash:raise ValueError("Insufficient budget")
        cash-=cost+fee;qty=q;s["cost_basis"]=fmt(cost+fee)
    elif side=="SELL" and qty>0:
        p=bid*(1-SLIP);q=qty
        proceeds=amount(q*p);fee=amount(proceeds*FEE,ROUND_UP)
        if proceeds<fee:raise ValueError("Invalid sale proceeds")
        cash+=proceeds-fee;qty=D(0)
        s["realized_pnl"]=fmt(D(s["realized_pnl"])+proceeds-fee-D(s["cost_basis"]))
        s["cost_basis"]=fmt(D(0))
    else:return None
    s["cash"]=fmt(cash);s["qty"]=fmt(qty);s["fees"]=fmt(D(s["fees"])+fee);s["fills"]+=1
    return {"side":side,"qty":fmt(q),"price":fmt(p),"fee":fmt(fee),"ts":ts,
            "signal_observed_at":pending["observed_at"],"simulated":True}

def apply_event(state,event,now):
    """Pure transition; malformed, stale, future or out-of-order input latches a stop.
    now is provided by trusted driver (virtual clock for synthetic replay).
    No fill from a candle close or a quote at/before signal observation.
    """
    s=deepcopy(state)
    if s["status"]!="running":raise ValueError("Session is not running")
    fill=None;kind=event.get("kind") if isinstance(event,dict) else None
    try:
        with localcontext() as ctx:
            ctx.prec=40
            if type(now) is not int or now<0 or (s["last_received"] is not None and now<s["last_received"]):raise ValueError("Nonmonotonic observation clock")
            if kind=="bar":
                if set(event)!={"kind","ts","close"}:raise ValueError("Invalid bar schema")
                ts=event["ts"];c=price(event["close"])
                if type(ts) is not int or ts<0 or ts%HOUR or ts+HOUR>now:raise ValueError("Unclosed or unaligned candle")
                if now-(ts+HOUR)>BAR_DELAY:halt(s,"stale_bar")
                elif s["last_bar_ts"] is not None and ts!=s["last_bar_ts"]+HOUR:halt(s,"candle_gap_or_duplicate")
                elif s["pending"] is not None:halt(s,"missing_execution_quote")
                else:
                    s["last_bar_ts"]=ts;s["closes"]=(s["closes"]+[fmt(c)])[-20:]
                    if len(s["closes"])==20:
                        values=list(map(D,s["closes"]))
                        bull=sum(values[-5:])*4>sum(values)
                        qty=D(s["qty"])
                        side="BUY" if bull and qty==0 else "SELL" if not bull and qty>0 else None
                        if side:s["pending"]={"side":side,"observed_at":now,"bar_ts":ts}
            elif kind=="quote":
                if set(event)!={"kind","ts","bid","ask"}:raise ValueError("Invalid quote schema")
                ts=event["ts"];bid=price(event["bid"]);ask=price(event["ask"])
                if type(ts) is not int or ts<0 or ts>now or bid>ask or (ask-bid)/bid>D(".02"):raise ValueError("Invalid quote")
                if now-ts>QUOTE_AGE:halt(s,"stale_quote")
                elif s["last_quote_ts"] is not None and ts<=s["last_quote_ts"]:halt(s,"nonmonotonic_quote")
                else:
                    s["last_quote_ts"]=ts;mark(s,bid)
                    if s["status"]=="running":
                        if s["pending"] and now-s["pending"]["observed_at"]>SIGNAL_AGE:halt(s,"signal_expired")
                        else:
                            fill=execute_quote(s,bid,ask,ts)
                            if fill:mark(s,bid)
            elif kind=="watchdog":
                if set(event)!={"kind"}:raise ValueError("Invalid watchdog")
                if s["last_quote_ts"] is None or now-s["last_quote_ts"]>QUOTE_AGE:halt(s,"quote_timeout")
                elif s["last_bar_ts"] is None or now-(s["last_bar_ts"]+HOUR)>HOUR+BAR_DELAY:halt(s,"bar_timeout")
                elif s["pending"] and now-s["pending"]["observed_at"]>SIGNAL_AGE:halt(s,"signal_expired")
            else:raise ValueError("Unknown event")
            s["last_received"]=now
    except (ValueError,TypeError,KeyError,InvalidOperation,ArithmeticError):
        s=deepcopy(state);halt(s,"invalid_event");fill=None
    detail={"kind":kind,"observed_at":now,"status":s["status"],"reason":s["reason"],
            "equity":s["equity"],"cash":s["cash"],"qty":s["qty"],"pending":s["pending"]}
    if fill:detail["fill"]=fill
    return s,detail

def demo_event(cursor):
    """Reproducible fictional OHLC close then fictional quote 1 second later.
    A virtual hour passes per bar; this is accelerated replay, not market prices.
    """
    if type(cursor) is not int or not 0<=cursor<2*DEMO_BARS:raise ValueError("Demo complete")
    i=cursor//2
    # Fixed integer cents: trending + oscillating; platform-independent.
    cents=10000+i*8+((i%40) if i%40<20 else (40-i%40))*35
    c=D(cents)/100
    close_time=(i+1)*HOUR
    if cursor%2==0:return {"kind":"bar","ts":i*HOUR,"close":fmt(c)},close_time
    t=close_time+1000
    return {"kind":"quote","ts":t,"bid":fmt(c*D(".9998")),"ask":fmt(c*D("1.0002"))},t

def advance(state,count):
    if type(count) is not int or not 1<=count<=40:raise ValueError("Advance 1–40 events")
    if state["status"]!="running":raise ValueError("Session is not running")
    s=deepcopy(state);events=[]
    for _ in range(count):
        if s["status"]!="running":break
        e,now=demo_event(s["cursor"])
        s,detail=apply_event(s,e,now)
        s["cursor"]+=1
        detail["cursor"]=s["cursor"];detail["event"]=e
        if s["cursor"]==2*DEMO_BARS and s["status"]=="running":
            s["status"]="completed";s["pending"]=None;detail["status"]="completed"
        events.append(detail)
    return s,events

def control(state,action):
    s=deepcopy(state)
    if action=="pause" and s["status"]=="running":
        s["status"]="paused";s["pending"]=None
    elif action=="resume" and s["status"]=="paused":
        s["status"]="running";s["reason"]=None
    elif action=="stop" and s["status"] in {"running","paused"}:
        halt(s,"operator_kill_switch")
    elif action=="test_stale" and s["status"]=="running":
        # Explicit synthetic stale-quote fault; exercise the actual guard.
        e,t=demo_event(1 if not s["cursor"] else min(2*DEMO_BARS-1,(s["cursor"]-1)//2*2+1))
        now=max(t+QUOTE_AGE+1,s["last_received"] or 0)
        s,detail=apply_event(s,e,now)
        detail["injected_demo_fault"]=True;detail["event"]=e;detail["cursor"]=s["cursor"]
        return s,[detail]
    else:raise ValueError("Invalid session transition")
    return s,[{"kind":action,"status":s["status"],"reason":s["reason"],"equity":s["equity"],"cash":s["cash"],"qty":s["qty"],"cursor":s["cursor"]}]
