"""V12 deterministic synthetic shared-wallet supervisor. No broker or network."""
from copy import deepcopy
from decimal import Decimal as D,localcontext,ROUND_DOWN
import re
ENGINE="v12-shared-wallet-demo-1"
INITIAL=D("10000");Q=D(".00000001")
FEE=D(".001");SLIP=D(".0005");HAIRCUT=D(".25")
GLOBAL_BUDGET=D(".25");GLOBAL_EXPOSURE=D(".30");MAX_DD=D(".05")
SYMBOL_CAP=D(".15");SYMBOLS=("BTC/USD","ETH/USD")
STRATEGIES={"scalp_v9":3,"trend_continuation":10,"range_reversion":7,"reversal_research":10}
TICKS=72;LATENCY_MS=250;STEP_MS=1000;MAX_BOTS=8

def fmt(x):return format(x,"f")
def floor(x):return x.quantize(Q,rounding=ROUND_DOWN)
def new_state():
    return {"engine":ENGINE,"mode":"synthetic_multi_bot","status":"ready","reason":None,"tick":0,
      "cash":fmt(INITIAL),"peak":fmt(INITIAL),"equity":fmt(INITIAL),"max_drawdown_pct":"0",
      "bots":{},"quotes":{},"global_halt":False,"global_reason":None}

def add_bot(s,config):
    if s["status"]!="ready" or s["tick"]:raise ValueError("Configure before starting")
    if set(config)!={"id","name","strategy","symbol","allocation_bps","priority"}:raise ValueError("Invalid bot configuration")
    ident=config["id"]
    if not isinstance(ident,str) or not re.fullmatch(r"[a-z0-9-]{1,24}",ident) or ident in s["bots"] or len(s["bots"])>=MAX_BOTS:
        raise ValueError("Invalid/duplicate bot or bot limit")
    if not isinstance(config["name"],str) or not 1<=len(config["name"].strip())<=40:raise ValueError("Invalid name")
    if config["strategy"] not in STRATEGIES or config["symbol"] not in SYMBOLS:raise ValueError("Unknown strategy or market")
    if type(config["allocation_bps"]) is not int or not 100<=config["allocation_bps"]<=1000 or type(config["priority"]) is not int or not 1<=config["priority"]<=100:raise ValueError("Invalid allocation or priority")
    if sum(x["allocation_bps"] for x in s["bots"].values())+config["allocation_bps"]>10000:raise ValueError("Allocation total exceeds capital")
    s["bots"][ident]={**config,"status":"paused","qty":"0","basis":"0","reserved":"0","pending":None,
        "entry_tick":None,"fees":"0","realized":"0","episode_pnl":"0","entries":0,"closed":0,"wins":0,"losses":0,
        "refusals":0,"partial_entries":0,"partial_exits":0,"unresolved":False}
def active_positions(s):return [b for b in s["bots"].values() if D(b["qty"])>0]
def reserved(s):return sum((D(b["reserved"]) for b in s["bots"].values()),D(0))
def marked(s,b):
    if not D(b["qty"]):return D(0)
    return D(b["qty"])*D(s["quotes"][b["symbol"]]["bid"])
def exposure(s):return sum((marked(s,b) for b in active_positions(s)),D(0))
def emit(rows,s,kind,b=None,**extra):
    rows.append({"tick":s["tick"],"observed_ms":s["tick"]*STEP_MS,"kind":kind,
        "bot_id":b["id"] if b else None,"symbol":b["symbol"] if b else None,
        "execution_allowed":False,**extra})
def refuse(s,rows,b,reason):
    b["refusals"]+=1;emit(rows,s,"refused",b,reason=reason)
def cancel(s,rows,b,reason):
    if b["pending"] and b["pending"]["side"]=="BUY":
        b["pending"]=None;b["reserved"]="0";emit(rows,s,"reservation_released",b,reason=reason)
def halt(s,rows,reason):
    if not s["global_halt"]:
        s["global_halt"]=True;s["global_reason"]=reason
        emit(rows,s,"global_halt",reason=reason)
    for b in s["bots"].values():cancel(s,rows,b,reason)
def account(s,rows):
    cash=D(s["cash"]);r=reserved(s);value=exposure(s);eq=cash+value
    if cash<0 or r<0 or r>cash:raise ValueError("Shared wallet reservation invariant")
    owners=[b for b in s["bots"].values() if D(b["qty"]) or b["pending"]]
    if len({b["symbol"] for b in owners})!=len(owners):raise ValueError("Duplicate market ownership")
    for b in s["bots"].values():
        if D(b["reserved"])<0 or (D(b["reserved"])>0)!=bool(b["pending"] and b["pending"]["side"]=="BUY"):raise ValueError("Reservation consistency")
        if D(b["qty"])<0 or D(b["basis"])<0 or (D(b["qty"])==0 and D(b["basis"])!=0):raise ValueError("Position consistency")
    realized=sum((D(b["realized"]) for b in s["bots"].values()),D(0))
    latent=sum((marked(s,b)-D(b["basis"]) for b in s["bots"].values()),D(0))
    if abs(eq-(INITIAL+realized+latent))>D("1e-35"):raise ValueError("Accounting reconciliation")
    peak=max(D(s["peak"]),eq);dd=1-eq/peak
    s["equity"]=fmt(eq);s["peak"]=fmt(peak)
    s["max_drawdown_pct"]=fmt(max(D(s["max_drawdown_pct"]),dd*100))
    if dd>=MAX_DD:halt(s,rows,"global_drawdown")
    elif value>eq*GLOBAL_EXPOSURE:halt(s,rows,"global_marked_exposure")
    elif any(marked(s,b)>eq*SYMBOL_CAP for b in active_positions(s)):halt(s,rows,"symbol_marked_exposure")
    return eq

def book(t,symbol):
    """Fictional 1s quote stream. Not actual market prices; intentional shock at tick 40."""
    scale=D(100 if symbol=="BTC/USD" else 10)
    factor=D("1")+D(t%12)*D(".0005")
    if 40<=t<48 and symbol=="BTC/USD":factor=D(".30")
    if t>=60 and symbol=="ETH/USD":factor=D(".97")
    mid=scale*factor
    return {"bid":fmt(mid*D(".9998")),"ask":fmt(mid*D("1.0002")),
        "bid_qty":fmt(D("1000")),"ask_qty":fmt(D("1000")),"observed_ms":t*STEP_MS}
def fixture_signal(b,t):
    # Explicit fixture intents exercise arbitration; NOT V9/V11 strategy outputs.
    return t in (2,3,7,12,17,22,32,39,41,49,60) and (b["strategy"]!="range_reversion" or t%2==0)
def request(s,rows,b,eq):
    if s["global_halt"]:return refuse(s,rows,b,"global_halted")
    if b["status"]!="active":return refuse(s,rows,b,"bot_not_active")
    if D(b["qty"]) or b["pending"]:return refuse(s,rows,b,"bot_busy")
    if any(x["symbol"]==b["symbol"] and (D(x["qty"])>0 or x["pending"]) for x in s["bots"].values() if x["id"]!=b["id"]):
        return refuse(s,rows,b,"market_conflict")
    q=s["quotes"].get(b["symbol"])
    if not q or s["tick"]*STEP_MS-q["observed_ms"]>2000:return refuse(s,rows,b,"stale_quote")
    # Conservative reserve includes fees, marked positions and other reservations.
    target=floor(eq*D(b["allocation_bps"])/10000)
    free=D(s["cash"])-reserved(s)
    capacity=max(D(0),eq*GLOBAL_BUDGET-exposure(s)-reserved(s))
    if target>free or target>capacity:return refuse(s,rows,b,"global_budget")
    if target<=0:return refuse(s,rows,b,"no_budget")
    b["reserved"]=fmt(target);b["pending"]={"side":"BUY","decision_ms":s["tick"]*STEP_MS,"due_ms":s["tick"]*STEP_MS+LATENCY_MS}
    emit(rows,s,"reserved",b,amount=fmt(target),free_cash=fmt(free-target))
def fill(s,rows,b):
    p=b["pending"]
    if not p:return
    q=s["quotes"][b["symbol"]];t=s["tick"]*STEP_MS
    if t<p["due_ms"] or q["observed_ms"]<=p["decision_ms"]:return
    if t-q["observed_ms"]>2000:
        if p["side"]=="BUY":cancel(s,rows,b,"stale_quote")
        else:b["pending"]=None;b["unresolved"]=True;halt(s,rows,"unresolved_exit")
        return
    b["pending"]=None
    if p["side"]=="BUY":
        cap=D(b["reserved"]);b["reserved"]="0"
        if s["global_halt"] or b["status"]!="active":return refuse(s,rows,b,"entry_cancelled")
        # Recheck marked cap at fill, after all current quotes and risk evaluation.
        eq=D(s["cash"])+exposure(s)
        if exposure(s)+reserved(s)+cap>eq*GLOBAL_BUDGET or cap>D(s["cash"])-reserved(s):
            return refuse(s,rows,b,"budget_changed")
        price=D(q["ask"])*(1+SLIP)
        target=floor(cap/(price*(1+FEE)));qty=min(target,floor(D(q["ask_qty"])*HAIRCUT))
        if not qty:return refuse(s,rows,b,"no_liquidity")
        fee=qty*price*FEE;cost=qty*price+fee
        if cost>cap:raise ValueError("Reservation exceeded")
        s["cash"]=fmt(D(s["cash"])-cost);b["qty"]=fmt(qty);b["basis"]=fmt(cost)
        b["fees"]=fmt(D(b["fees"])+fee);b["entries"]+=1;b["entry_tick"]=s["tick"];b["episode_pnl"]="0"
        b["partial_entries"]+=int(qty<target)
        emit(rows,s,"buy_fill",b,qty=fmt(qty),price=fmt(price),fee=fmt(fee),cost=fmt(cost),decision_ms=p["decision_ms"],released=fmt(cap-cost))
    else:
        qty=D(b["qty"])
        if not qty:return
        sold=min(qty,floor(D(q["bid_qty"])*HAIRCUT));price=D(q["bid"])*(1-SLIP)
        if sold:
            fee=sold*price*FEE;proceeds=sold*price-fee;allocation=D(b["basis"])*sold/qty
            pnl=proceeds-allocation
            s["cash"]=fmt(D(s["cash"])+proceeds);b["qty"]=fmt(qty-sold);b["basis"]=fmt(D(b["basis"])-allocation)
            b["realized"]=fmt(D(b["realized"])+pnl);b["episode_pnl"]=fmt(D(b["episode_pnl"])+pnl);b["fees"]=fmt(D(b["fees"])+fee)
            emit(rows,s,"sell_fill",b,qty=fmt(sold),price=fmt(price),fee=fmt(fee),proceeds=fmt(proceeds),decision_ms=p["decision_ms"])
        if D(b["qty"]):
            b["partial_exits"]+=1;b["unresolved"]=True;halt(s,rows,"unresolved_exit")
            emit(rows,s,"unresolved",b,remaining_qty=b["qty"])
        else:
            b["closed"]+=1;b["wins"]+=int(D(b["episode_pnl"])>0);b["losses"]+=int(D(b["episode_pnl"])<0)
            b["basis"]="0";b["entry_tick"]=None
def step(s,rows):
    if s["status"]!="running":raise ValueError("Session not running")
    s["tick"]+=1;t=s["tick"]
    s["quotes"]={sym:book(t,sym) for sym in SYMBOLS}
    account(s,rows)
    ordered=sorted(s["bots"].values(),key=lambda b:(-b["priority"],b["id"]))
    # Sell actions first, then buys; no duplicate market ownership; one shared wallet.
    for side in ("SELL","BUY"):
        for b in ordered:
            if b["pending"] and b["pending"]["side"]==side:fill(s,rows,b);account(s,rows)
    for b in ordered:
        if D(b["qty"]) and not b["pending"] and not b["unresolved"]:
            if s["global_halt"] or b["status"]=="stopped" or t-b["entry_tick"]>=STRATEGIES[b["strategy"]] or t>=TICKS-3:
                b["pending"]={"side":"SELL","decision_ms":t*STEP_MS,"due_ms":t*STEP_MS+LATENCY_MS}
                emit(rows,s,"exit_requested",b,reason="risk_or_stop_or_hold")
    if t<TICKS-4:
        for b in ordered:
            if fixture_signal(b,t):request(s,rows,b,account(s,rows))
    account(s,rows)
    if t>=TICKS:
        for b in ordered:
            cancel(s,rows,b,"capture_end")
            if D(b["qty"]):
                b["unresolved"]=True;b["pending"]=None;emit(rows,s,"unresolved",b,remaining_qty=b["qty"],reason="capture_end")
        s["status"]="completed"
        emit(rows,s,"completed")
def control(state,action,config=None,bot_id=None,count=None):
    s=deepcopy(state);rows=[]
    with localcontext() as ctx:
        ctx.prec=50
        if action=="create_bot":
            add_bot(s,config);emit(rows,s,"bot_created",s["bots"][config["id"]])
        elif action=="start":
            if s["status"]!="ready" or not s["bots"] or s["global_halt"]:raise ValueError("Create bots before starting; no global halt")
            s["status"]="running";emit(rows,s,"started")
        elif action=="advance":
            if type(count) is not int or not 1<=count<=12:raise ValueError("Advance 1–12 ticks")
            for _ in range(count):
                step(s,rows)
                if s["status"]=="completed":break
        elif action in ("activate","pause","stop"):
            if s["status"]=="completed" or bot_id not in s["bots"]:raise ValueError("Unknown bot or completed session")
            b=s["bots"][bot_id]
            if b["status"]=="stopped":raise ValueError("Stopped bot is latched")
            if action=="activate":
                if s["global_halt"]:raise ValueError("Global halt latched")
                b["status"]="active"
            else:
                b["status"]="paused" if action=="pause" else "stopped";cancel(s,rows,b,action)
            emit(rows,s,"bot_"+action,b)
        elif action=="global_stop":
            if s["status"]=="completed":raise ValueError("Session completed")
            halt(s,rows,"operator_global_stop")
        else:raise ValueError("Unknown command")
        account(s,rows)
    return s,rows

def view(state):
    s=deepcopy(state)
    with localcontext() as ctx:
        ctx.prec=50
        s["reserved"]=fmt(reserved(s));s["free_cash"]=fmt(D(s["cash"])-reserved(s))
        s["marked_exposure"]=fmt(exposure(s));s["fees"]=fmt(sum((D(b["fees"]) for b in s["bots"].values()),D(0)));s["realized"]=fmt(sum((D(b["realized"]) for b in s["bots"].values()),D(0)))
        s["unrealized"]=fmt(sum((marked(s,b)-D(b["basis"]) for b in s["bots"].values()),D(0)))
        for b in s["bots"].values():b["marked_value"]=fmt(marked(s,b));b["unrealized"]=fmt(marked(s,b)-D(b["basis"]))
    return s
