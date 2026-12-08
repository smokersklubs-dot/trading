"""Causal observation replay: actual V9/V11 decisions, V12 wallet rules.
Separate offline driver, not a live or persistent V12 session.
"""
from collections import Counter
from decimal import Decimal as D,localcontext
from market_v8.events import NS
from market_v10.replay import sweep,rounded,fmt
from market_v11.portfolio import HOLD,RISK,DAY
from quant_studio.multi_bot_v12 import (new_state,add_bot,reserved,exposure,marked,INITIAL,
    GLOBAL_BUDGET,GLOBAL_EXPOSURE,SYMBOL_CAP,MAX_DD)

ENGINE="v13-observed-shared-1"
WAIT_NS=2500_000_000
TTL_NS=8*NS
PROFILES=(
 {"id":"market_reference","entry":"market","latency_ms":250,"fee_bps":10,"slippage_bps":5,"depth_fraction":"0.25"},
 {"id":"limit_reference","entry":"limit","latency_ms":250,"fee_bps":10,"slippage_bps":5,"depth_fraction":"0.25"},
 {"id":"market_stress","entry":"market","latency_ms":1000,"fee_bps":15,"slippage_bps":10,"depth_fraction":"0.10"},
)
PRIORITY={"scalp_v9":80,"trend_continuation":70,"reversal_research":60,"range_reversion":50}
ALLOC_BPS=800
def num(x):return round(float(x),6)
def queue_trade(ahead,remaining,quantity,fraction):
    """Only matching aggressive volume reduces queue ahead; no cancellation credit."""
    used=min(ahead,quantity)
    return ahead-used,min(remaining,rounded((quantity-used)*fraction))

class Replay:
    def __init__(self,symbols,profile):
        self.p=profile;self.delay=profile["latency_ms"]*1_000_000
        self.s=new_state();self.rows=[];self.t=0;self.stats=Counter();self.latencies=[]
        self.last={};self.curve=[];self.bucket=None;self.invalid=set()
        for symbol in sorted(symbols):
            for strategy,priority in PRIORITY.items():
                # V12 ID length contract; use stable short IDs.
                ident=symbol[:3].lower()+"-"+{"scalp_v9":"scalp","trend_continuation":"trend","range_reversion":"range","reversal_research":"reversal"}[strategy]
                add_bot(self.s,{"id":ident,"name":ident,"strategy":strategy,"symbol":symbol,
                    "allocation_bps":ALLOC_BPS,"priority":priority})
                b=self.s["bots"][ident];b["status"]="active";b["entry_ns"]=None;b["signals"]=0
        self.s["status"]="running"
    @property
    def bots(self):return self.s["bots"].values()
    def event(self,kind,b=None,**kw):
        self.stats[kind]+=1
        self.rows.append({"observed_ns":str(self.t),"profile":self.p["id"],"kind":kind,
            "bot_id":b["id"] if b else None,"symbol":b["symbol"] if b else None,
            "strategy":b["strategy"] if b else None,"execution_allowed":False,**kw})
    def refuse(self,b,reason):
        b["refusals"]+=1;self.event("refused",b,reason=reason)
    def release(self,b,kind,reason):
        old=b["pending"];amount=b["reserved"];b["pending"]=None;b["reserved"]="0"
        self.event(kind,b,reason=reason,released=amount,order_side=old["side"] if old else None)
    def cancel_request(self,b,reason):
        o=b["pending"]
        if not o or o["side"]!="BUY":return
        if o["phase"]!="resting":
            self.release(b,"cancelled",reason);return
        if o.get("cancel_due") is None:
            o["cancel_due"]=self.t+self.delay;o["cancel_reason"]=reason
            self.event("cancel_requested",b,reason=reason,effective_after_ns=str(o["cancel_due"]))
    def halt(self,reason):
        if not self.s["global_halt"]:
            self.s["global_halt"]=True;self.s["global_reason"]=reason;self.event("global_halt",reason=reason)
        for b in self.bots:self.cancel_request(b,reason)
    def account(self):
        s=self.s;cash=D(s["cash"]);r=reserved(s);value=exposure(s);eq=cash+value
        if cash<0 or r<0 or r>cash:raise ValueError("Shared wallet invariant")
        owners=[b for b in self.bots if D(b["qty"]) or b["pending"]]
        if len({b["symbol"] for b in owners})!=len(owners):raise ValueError("Duplicate market ownership")
        for b in self.bots:
            if D(b["qty"])<0 or D(b["basis"])<0 or D(b["reserved"])<0 or (not D(b["qty"]) and D(b["basis"])):
                raise ValueError("Position invariant")
            if bool(D(b["reserved"]))!=bool(b["pending"] and b["pending"]["side"]=="BUY"):raise ValueError("Reservation invariant")
        realized=sum((D(b["realized"]) for b in self.bots),D(0))
        latent=sum((marked(s,b)-D(b["basis"]) for b in self.bots),D(0))
        if abs(eq-(INITIAL+realized+latent))>D("1e-35"):raise ValueError("Ledger mismatch")
        peak=max(D(s["peak"]),eq);dd=1-eq/peak
        s["peak"]=fmt(peak);s["equity"]=fmt(eq);s["max_drawdown_pct"]=fmt(max(D(s["max_drawdown_pct"]),dd*100))
        if dd>=MAX_DD:self.halt("global_drawdown")
        elif value>eq*GLOBAL_EXPOSURE:self.halt("global_exposure")
        elif any(marked(s,b)>eq*SYMBOL_CAP for b in owners):self.halt("symbol_exposure")
        if value+r>eq*GLOBAL_BUDGET:
            for b in self.bots:self.cancel_request(b,"entry_budget_changed")
        return eq
    def valid_quote(self,q):
        return q is not None and q["venue"] is not None and 0<=self.t-q["recv"]<=2*NS and 0<=self.t-q["venue"]<=2*NS
    def clock(self,t):
        if t<self.t:raise ValueError("Replay clock reversed")
        self.t=t
        for b in self.bots:
            o=b["pending"]
            if o:
                if o["phase"]=="waiting" and t>o["due"]+WAIT_NS:
                    side=o["side"];self.release(b,"expired","no_timely_quote")
                    if side=="SELL":b["unresolved"]=True;self.halt("unresolved_exit")
                elif o["phase"]=="resting":
                    if o.get("cancel_due") is None and t>=o["expires"]:
                        # Time-based synthetic request; the first later observation can confirm it.
                        o["cancel_due"]=o["expires"]+self.delay;o["cancel_reason"]="ttl"
                        self.event("cancel_requested",b,reason="ttl",effective_after_ns=str(o["cancel_due"]))
                    if o.get("cancel_due") is not None and t>=o["cancel_due"]:
                        self.release(b,"expired" if o["cancel_reason"]=="ttl" else "cancelled",o["cancel_reason"])
            if (D(b["qty"]) or b["pending"]) and b["symbol"] in self.last and t-self.last[b["symbol"]]["recv"]>3*NS:
                self.invalid.add(b["symbol"]);self.halt("quote_silence")
                if b["pending"]:self.release(b,"cancelled","invalid_observation")
                if D(b["qty"]):b["unresolved"]=True
    def signal(self,b,seq):
        b["signals"]+=1;self.event("strategy_signal",b,signal_seq=seq)
        if self.s["global_halt"]:return self.refuse(b,"global_halt")
        if D(b["qty"]) or b["pending"]:return self.refuse(b,"bot_busy")
        if any(x is not b and x["symbol"]==b["symbol"] and (D(x["qty"]) or x["pending"]) for x in self.bots):
            return self.refuse(b,"market_conflict")
        q=self.last.get(b["symbol"])
        if not self.valid_quote(q):return self.refuse(b,"stale_quote")
        if DAY-self.t%DAY<(HOLD[b["strategy"]]+15)*NS:return self.refuse(b,"utc_cutoff")
        eq=self.account()
        if self.s["global_halt"]:return self.refuse(b,"global_halt")
        cap=rounded(eq*D(ALLOC_BPS)/10000)
        if cap<=0 or cap>D(self.s["cash"])-reserved(self.s) or cap+reserved(self.s)+exposure(self.s)>eq*GLOBAL_BUDGET:
            return self.refuse(b,"budget")
        b["reserved"]=fmt(cap)
        b["pending"]={"side":"BUY","phase":"waiting","decision":self.t,"due":self.t+self.delay,
                      "limit":q["bids"][0][0],"signal_mid":fmt(q["mid"])}
        self.event("reserved",b,amount=fmt(cap),signal_seq=seq,entry_type=self.p["entry"])
    def buy(self,b,qty,gross,fee,method,o,**kw):
        if qty<=0:return
        cost=gross+fee;cap=D(b["reserved"])
        if cost>cap or cost>D(self.s["cash"]):raise ValueError("Fill exceeds reserve")
        self.s["cash"]=fmt(D(self.s["cash"])-cost);b["reserved"]=fmt(cap-cost)
        if not D(b["qty"]):
            b["entries"]+=1;b["entry_ns"]=self.t;b["episode_pnl"]="0"
        b["qty"]=fmt(D(b["qty"])+qty);b["basis"]=fmt(D(b["basis"])+cost);b["fees"]=fmt(D(b["fees"])+fee)
        self.latencies.append(num(D(self.t-o["decision"])/1_000_000))
        self.event("buy_fill",b,method=method,qty=fmt(qty),gross=fmt(gross),fee=fmt(fee),cost=fmt(cost),
            delay_ms=self.latencies[-1],decision_ns=str(o["decision"]),**kw)
    def entry_quote(self,b,q,o):
        if self.s["global_halt"]:return self.release(b,"cancelled","global_halt")
        eq=self.account()
        if b["pending"] is not o:return
        if exposure(self.s)+reserved(self.s)>eq*GLOBAL_BUDGET:return self.release(b,"cancelled","budget_changed")
        bid,ask=D(q["bids"][0][0]),D(q["asks"][0][0])
        if (ask-bid)*10000/q["mid"]>20:return self.release(b,"cancelled","wide_spread")
        if DAY-self.t%DAY<(HOLD[b["strategy"]]+15)*NS:return self.release(b,"cancelled","utc_cutoff")
        cap=D(b["reserved"])
        if self.p["entry"]=="market":
            target=rounded(cap/D(o["signal_mid"]));f=sweep(q["asks"],target,"BUY",self.p,cap)
            if f["qty"]:
                self.buy(b,f["qty"],f["gross"],f["fee"],"market",o,levels=f["levels"])
                if f["remaining"]:b["partial_entries"]+=1;self.event("partial_fill",b,remaining_qty=fmt(f["remaining"]),side="BUY")
            else:self.refuse(b,"no_entry_liquidity")
            self.release(b,"entry_completed","ioc_remainder_cancelled")
        else:
            price=D(o["limit"]);levels={D(p):D(v) for p,v in q["bids"]}
            if price>=ask or price not in levels:return self.release(b,"cancelled","post_only_or_missing_level")
            qty=rounded(cap/(price*(1+D(self.p["fee_bps"])/10000)))
            if not qty:return self.release(b,"cancelled","no_quantity")
            o.update(phase="resting",ahead=fmt(levels[price]),remaining=fmt(qty),accepted=self.t,
                     accepted_venue=q["venue"],expires=self.t+TTL_NS,cancel_due=None,displayed=fmt(levels[price]))
            self.event("limit_resting",b,limit=fmt(price),queue_ahead=o["ahead"],qty=fmt(qty))
    def trade(self,symbol,e):
        q=self.last.get(symbol)
        if not self.valid_quote(q) or symbol in self.invalid:return
        p=e["payload"]
        for b in self.bots:
            o=b["pending"]
            if b["symbol"]!=symbol or not o or o["phase"]!="resting":continue
            if self.t<=o["accepted"] or e["event_ns"]<=o["accepted_venue"] or not 0<=self.t-e["event_ns"]<=2*NS:continue
            if p["side"]!="sell" or D(p["price"])!=D(o["limit"]):continue
            if D(o["limit"]) not in {D(p) for p,_ in q["bids"]}:continue
            # One owner per symbol. No reuse of the same aggressor print.
            ahead,qty=queue_trade(D(o["ahead"]),D(o["remaining"]),D(p["qty"]),D(self.p["depth_fraction"]))
            o["ahead"]=fmt(ahead)
            self.event("queue_progress",b,ahead=o["ahead"],trade_qty=p["qty"],trade_seq=e["seq"])
            price=D(o["limit"]);rate=D(self.p["fee_bps"])/10000
            qty=min(qty,rounded(D(b["reserved"])/(price*(1+rate))))
            if qty:
                gross=qty*price;self.buy(b,qty,gross,gross*rate,"limit",o,trade_seq=e["seq"],queue_ahead=o["ahead"])
                o["remaining"]=fmt(D(o["remaining"])-qty)
                if D(o["remaining"])<=0 or rounded(D(b["reserved"])/(price*(1+rate)))<=0:self.release(b,"entry_completed","limit_filled")
                else:b["partial_entries"]+=1;self.event("partial_fill",b,remaining_qty=o["remaining"],side="BUY")
            self.account()
    def quote(self,symbol,q):
        if not self.valid_quote(q):
            self.invalid.add(symbol);self.halt("invalid_quote")
            for b in self.bots:
                if b["symbol"]==symbol:
                    if b["pending"]:self.release(b,"cancelled","invalid_quote")
                    if D(b["qty"]):b["unresolved"]=True
            return
        self.last[symbol]=q;self.s["quotes"][symbol]={"bid":q["bids"][0][0]}
        self.account()
        for b in sorted(self.bots,key=lambda x:(-x["priority"],x["id"])):
            if b["symbol"]!=symbol or symbol in self.invalid:continue
            o=b["pending"]
            if o and o["phase"]=="resting":
                level=D(o["limit"]);levels={D(p):D(v) for p,v in q["bids"]}
                # No inferred fills from vanishing depth or crossing; request cancel.
                if level not in levels or level>=D(q["asks"][0][0]):self.cancel_request(b,"level_unobservable")
                # Reductions without matching prints do not advance the queue;
                # added displayed depth is conservatively counted ahead.
                else:
                    o["ahead"]=fmt(D(o["ahead"])+max(D(0),levels[level]-D(o["displayed"])))
                    o["displayed"]=fmt(levels[level])
                continue
            if o and self.t>=o["due"] and self.t>o["decision"]:
                if o["side"]=="BUY":self.entry_quote(b,q,o)
                else:self.sell(b,q,o)
                self.account()
            if D(b["qty"]) and not b["pending"] and not b["unresolved"]:
                ret=100*(marked(self.s,b)/D(b["basis"])-1)
                reason=("risk_exit" if self.s["global_halt"] else "utc_exit" if DAY-self.t%DAY<=10*NS else
                        "stop" if ret<=-D(RISK["position_stop_pct"]) else "target" if ret>=D(RISK["position_target_pct"]) else
                        "max_hold" if self.t-b["entry_ns"]>=HOLD[b["strategy"]]*NS else None)
                if reason:
                    b["pending"]={"side":"SELL","phase":"waiting","decision":self.t,"due":self.t+self.delay}
                    self.event("exit_requested",b,reason=reason)
        self.account()
        bucket=self.t//(60*NS)
        if bucket!=self.bucket:self.curve.append({"ns":str(self.t),"equity":num(D(self.s["equity"]))});self.bucket=bucket
    def sell(self,b,q,o):
        qty=D(b["qty"]);f=sweep(q["bids"],qty,"SELL",self.p);sold=f["qty"];b["pending"]=None
        if sold:
            allocation=D(b["basis"])*sold/qty;proceeds=f["gross"]-f["fee"];pnl=proceeds-allocation
            self.s["cash"]=fmt(D(self.s["cash"])+proceeds);b["qty"]=fmt(qty-sold);b["basis"]=fmt(D(b["basis"])-allocation)
            b["realized"]=fmt(D(b["realized"])+pnl);b["episode_pnl"]=fmt(D(b["episode_pnl"])+pnl);b["fees"]=fmt(D(b["fees"])+f["fee"])
            self.event("sell_fill",b,qty=fmt(sold),fee=fmt(f["fee"]),proceeds=fmt(proceeds),decision_ns=str(o["decision"]),
                       delay_ms=num(D(self.t-o["decision"])/1_000_000),levels=f["levels"])
        if D(b["qty"]):
            b["unresolved"]=True;b["partial_exits"]+=1;self.halt("unresolved_exit");self.event("unresolved",b,remaining_qty=b["qty"])
        else:
            b["closed"]+=1;b["basis"]="0";b["entry_ns"]=None
            b["wins"]+=int(D(b["episode_pnl"])>0);b["losses"]+=int(D(b["episode_pnl"])<0)
    def finish(self,end):
        self.clock(end)
        for b in self.bots:
            if b["pending"]:self.release(b,"archive_end","simulation_terminated")
            if D(b["qty"]):b["unresolved"]=True;self.event("unresolved",b,remaining_qty=b["qty"],reason="archive_end")
        eq=self.account();self.curve.append({"ns":str(end),"equity":num(eq)})
        bots=[]
        for b in self.bots:
            bots.append({k:b[k] for k in ("id","strategy","symbol","signals","entries","closed","wins","losses","refusals","partial_entries","partial_exits","unresolved","fees","realized","qty")}|{"latent":fmt(marked(self.s,b)-D(b["basis"]))})
        return {"profile":self.p["id"],"initial":fmt(INITIAL),"equity":fmt(eq),"cash":self.s["cash"],"reserved":fmt(reserved(self.s)),
            "marked_exposure":fmt(exposure(self.s)),"max_drawdown_pct":num(D(self.s["max_drawdown_pct"])),
            "return_pct":num(100*(eq/INITIAL-1)),"halted":self.s["global_halt"],"halt_reason":self.s["global_reason"],
            "counts":dict(self.stats),"bots":bots,"fees":fmt(sum(D(b["fees"]) for b in bots)),
            "mean_entry_delay_ms":round(sum(self.latencies)/len(self.latencies),3) if self.latencies else None,
            "curve":self.curve,"rows":self.rows}

def simulate(symbols,items,start,end,profile):
    with localcontext() as ctx:
        ctx.prec=50
        r=Replay(symbols,profile)
        for t,symbol,seq,kind,data in items:
            if not start<=t<end:continue
            r.clock(t)
            if kind=="quote":r.quote(symbol,data)
            elif kind=="trade":r.trade(symbol,data)
            elif kind=="signal":
                for b in r.bots:
                    if b["symbol"]==symbol and b["strategy"]==data["strategy"]:r.signal(b,seq)
            else:raise ValueError("Unknown observation")
        return r.finish(end)
