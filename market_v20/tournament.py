"""Fixed chronological offline tournament. Synthetic CI only.

A shared cash ledger is simulated, never connected to the runtime wallet.
"""
import math,statistics as st
from collections import defaultdict
from decimal import Decimal as D,ROUND_DOWN,localcontext
from market_v18.alpha import digest
from .rules import catalog,build,GROUPS,WARMUP
from .data import INTERVALS,MAX_ROWS,valid_review
from . import evidence

DAY=86400
INITIAL=10000.
FENCES={"execution_allowed":False,"promotion_allowed":False,"live_orders":False,
        "live_connected":False,"independent_review_completed":False}
SYMBOLS=("BTC","ETH")
ENGINE="v20-tournament-6"
ATR_BARS=14
# Ledger arithmetic matches trader/portfolio.py: Decimal at 50 digits, prices taken
# from their shortest float repr, quantities floored to 1e-8. Statistics stay float.
Q=D("0.00000001")
ACCOUNTING="decimal_prec50_qty_1e-8_round_down"
def dec(x):return D(repr(x)) if isinstance(x,float) else D(str(x))

def valid_profile(profile):
    """Optional risk profile, fixed in the plan hash: trend filter on entries and risk-sized stops."""
    if profile is None: return None
    if not isinstance(profile,dict) or set(profile)!={"trend_days","risk_bps","stop_atr_x10"}: raise ValueError("Risk profile")
    for k,lo,hi in (("trend_days",5,400),("risk_bps",10,200),("stop_atr_x10",5,100)):
        if type(profile[k]) is not int or not lo<=profile[k]<=hi: raise ValueError("Risk profile "+k)
    return {**profile,"atr_bars":ATR_BARS}

def make_plan(reviews,interval,start,split,end,prior_trials,*,cost_bps=None,cost_reference=None,additional_planned_trials=0,profile=None):
    if not isinstance(reviews,dict) or set(reviews)!=set(SYMBOLS) or type(interval) is not int or interval not in INTERVALS:
        raise ValueError("Market scope")
    for s in SYMBOLS: valid_review(reviews[s],s,interval)
    if reviews["BTC"]["venue"]!=reviews["ETH"]["venue"]: raise ValueError("Same venue")
    if any(type(x) is not int or x<0 or x%DAY for x in (start,split,end)) or split-start<90*DAY or end-split<180*DAY:
        raise ValueError("Require UTC day boundaries, >=90d development and >=180d forward")
    if (end-start)//(interval*60)+WARMUP>MAX_ROWS: raise ValueError("Pilot row budget")
    if type(prior_trials) is not int or not 120<=prior_trials<=1000000:
        raise ValueError("Prior trial count")
    synthetic=all(m["source"]=="synthetic_fixture" for m in reviews.values())
    if cost_bps is None and synthetic:
        cost_bps=(10,5);cost_reference="synthetic test assumptions"
    if not isinstance(cost_bps,(list,tuple)) or len(cost_bps)!=2 or any(type(x) is not int or not 0<=x<=200 for x in cost_bps):
        raise ValueError("Explicit nonnegative fee/slippage bps per side required")
    if not isinstance(cost_reference,str) or not 1<=len(cost_reference.strip())<=500:
        raise ValueError("Cost evidence/assumption reference required")
    if type(additional_planned_trials) is not int or not 0<=additional_planned_trials<=1000000:
        raise ValueError("Additional planned trials")
    return {"engine":ENGINE,"interval_min":interval,"start":start,"split":split,"end":end,
            "source_records":reviews,"prior_trials":prior_trials,"catalog":catalog(),
            "normal_cost_bps_per_side":list(cost_bps),"stress_cost_bps_per_side":[2*x for x in cost_bps],
            "cost_reference":cost_reference,"additional_planned_trials":additional_planned_trials,
            "risk_profile":valid_profile(profile),
            "initial_eur":INITIAL,"drawdown_halt":.10,"development_min_orders":20,
            "primary_test":"fixed_development_selected_ensemble_vs_cash_and_buy_hold",
            "multiplicity_budget":prior_trials+120+11+additional_planned_trials,
            "hac_lags":[5,10,20],**FENCES}

def validate_plan(plan,approved_id):
    expected=make_plan(plan["source_records"],plan["interval_min"],plan["start"],plan["split"],plan["end"],plan["prior_trials"],cost_bps=plan["normal_cost_bps_per_side"],cost_reference=plan["cost_reference"],additional_planned_trials=plan["additional_planned_trials"],
                  profile=None if plan.get("risk_profile") is None else {k:v for k,v in plan["risk_profile"].items() if k!="atr_bars"})
    if digest(expected)!=digest(plan) or approved_id!=digest(plan):
        raise ValueError("Plan mismatch")
    return expected

def regimes(rows,interval):
    out=["warmup"]*len(rows)
    scale=math.sqrt(interval/1440)
    for i in range(21,len(rows)):
        c=[r[4] for r in rows[i-21:i]]
        rets=[math.log(b/a) for a,b in zip(c,c[1:])]
        move=c[-1]/c[0]-1; dd=1-c[-1]/max(c)
        if dd>.10*math.sqrt(20)*scale: label="crash_proxy"
        elif st.pstdev(rets)>.03*scale: label="high_volatility"
        elif move>.03*math.sqrt(20)*scale: label="bull"
        elif move<-.03*math.sqrt(20)*scale: label="bear"
        else: label="range"
        out[i]=label
    return out

def trend_filter(rows,bars):
    """1 where the last completed close is above the mean of the `bars` closes before bar i. Causal."""
    out=bytearray(len(rows));total=0.
    for i,r in enumerate(rows):
        if i>=bars: out[i]=int(rows[i-1][4]>total/bars);total-=rows[i-bars][4]
        total+=r[4]
    return out

def average_range(rows,n=ATR_BARS):
    """Mean high-low range of the n completed bars before bar i; None during warmup. Causal."""
    out=[None]*len(rows)
    for i in range(n,len(rows)): out[i]=sum(r[2]-r[3] for r in rows[i-n:i])/n
    return out

def risk_inputs(series,profile,interval):
    """Per-symbol entry filter and stop distances for a plan's risk profile (None for legacy plans)."""
    if profile is None: return None,None
    bars=profile["trend_days"]*1440//interval
    return ({s:trend_filter(series[s],bars) for s in SYMBOLS},
            {"risk_bps":profile["risk_bps"],"stop_atr_x10":profile["stop_atr_x10"],"range":{s:average_range(series[s],profile["atr_bars"]) for s in SYMBOLS}})

def simulate(series,signals,selection,start,end,cost,labels,capacity=1,hold=False,delay=0,trend=None,risk=None):
    """Fixed notional entry budgets, shared cash, deterministic sell-before-buy.
    Close drawdown halt latches, exits at next open, no guarantee of stop price.
    delay>0 acts on the signal of `delay` bars earlier (latency stress; descriptive only).
    trend[s][i]==0 blocks new entries at bar i. risk sizes each entry so that a stop at
    stop_atr_x10/10 average ranges below the entry open loses about risk_bps of initial capital;
    the stop fills at its level, or at the open when the bar gaps below it, and a bar that
    touches the stop on the entry bar counts as stopped (pessimistic; a real fill can be worse).
    """
    if not 1<=capacity<=10 or len(selection)>capacity or not 0<=start<end<=len(series["BTC"]):
        raise ValueError("Simulation scope")
    if not isinstance(cost,(tuple,list)) or len(cost)!=2 or any(type(x) is not int or not 0<=x<=400 for x in cost): raise ValueError("Cost scope")
    if type(delay) is not int or not 0<=delay<=3 or (hold and delay): raise ValueError("Delay scope")
    if hold and (trend is not None or risk is not None): raise ValueError("Benchmark scope")
    with localcontext(prec=50):
        return _ledger(series,signals,selection,start,end,cost,labels,capacity,hold,delay,trend,risk)

def _ledger(series,signals,selection,start,end,cost,labels,capacity,hold,delay,trend,risk):
    fee,slip=(D(x)/10000 for x in cost)
    slots=sorted((bot,s,ident) for bot,ident in selection.items() for s in SYMBOLS)
    if hold and len(slots)!=2: raise ValueError("Benchmark scope")
    initial=dec(INITIAL);zero=D(0);halt=D("0.10")
    budget=initial/(2*capacity)
    qty={k:zero for k in slots}; cash=initial; fees=slippage=zero;orders=0
    peak=prev=initial; dd=zero; halted=False; max_exposure=zero; min_cash=initial
    day_equity=initial; daily=[]; counts=defaultdict(int); sums=defaultdict(float)
    by_bot=defaultdict(lambda:{"orders":0,"fees_eur":zero,"slippage_eur":zero})
    basis={k:zero for k in slots}; trade_pnls=[]
    stop={k:None for k in slots}; stop_exits=0
    risk_eur=None if risk is None else initial*risk["risk_bps"]/10000
    def trade(k,raw,buy,i=None):
        nonlocal cash,fees,slippage,orders
        price=dec(raw)
        if buy:
            spend=min(budget,cash)
            fill=price*(1+slip); q=spend/(fill*(1+fee)); level=None
            if risk is not None:
                width=risk["range"][k[1]][i]
                if width is None or width<=0: return
                distance=dec(width)*risk["stop_atr_x10"]/10; level=price-distance
                if level<=0: return
                q=min(q,risk_eur/distance)
            q=q.quantize(Q,rounding=ROUND_DOWN)
            if q<=0: return
            stop[k]=level
            f=q*fill*fee; outlay=q*fill+f; sl=q*(fill-price)
            if outlay>spend: raise ValueError("Budget exceeded")
            cash-=outlay;qty[k]=q;basis[k]=outlay
        else:
            q=qty[k];fill=price*(1-slip);f=q*fill*fee;sl=q*(price-fill)
            proceeds=q*fill-f;cash+=proceeds;qty[k]=zero;stop[k]=None
            trade_pnls.append(proceeds-basis[k]);basis[k]=zero
        fees+=f;slippage+=sl;orders+=1
        b=by_bot[k[0]];b["orders"]+=1;b["fees_eur"]+=f;b["slippage_eur"]+=sl
    for i in range(start,end):
        wants={}
        for k in slots:
            bot,s,ident=k
            flags=3 if hold else (signals[s][ident][i-delay] if i-delay>=0 else 0)
            if trend is not None and qty[k]==0 and not trend[s][i]: flags&=2
            wants[k]=not halted and bool(flags & (2 if qty[k]>0 else 1))
        for k in slots:
            if qty[k]>0 and not wants[k]: trade(k,series[k[1]][i][1],False)
        for k in slots:
            if qty[k]==0 and wants[k]: trade(k,series[k[1]][i][1],True,i)
        for k in slots:
            if qty[k]>0 and stop[k] is not None and dec(series[k[1]][i][3])<=stop[k]:
                trade(k,min(dec(series[k[1]][i][1]),stop[k]),False);stop_exits+=1
        if i==end-1:
            for k in slots:
                if qty[k]>0: trade(k,series[k[1]][i][4],False)
        exposure=sum((qty[k]*dec(series[k[1]][i][4]) for k in slots if qty[k]>0),zero)
        equity=cash+exposure
        if cash<0 or equity<=0 or exposure>equity or not equity.is_finite():
            raise ValueError("Cash ledger invariant")
        peak=max(peak,equity);dd=max(dd,1-equity/peak)
        if not hold and dd>=halt: halted=True
        max_exposure=max(max_exposure,exposure/equity);min_cash=min(min_cash,cash)
        ret=float(equity/prev-1);label=labels[i];counts[label]+=1;sums[label]+=ret;prev=equity
        ts=series["BTC"][i][0]
        if i==end-1 or series["BTC"][i+1][0]//DAY!=ts//DAY:
            daily.append(float(equity/day_equity-1));day_equity=equity
    # Every slot is flat after the last bar, so cash must equal initial plus closed-trade P&L exactly.
    if any(qty.values()) or cash!=initial+sum(trade_pnls,zero):
        raise ValueError("Cash ledger reconciliation")
    activity={bot:{"orders":v["orders"],"fees_eur":float(v["fees_eur"]),"slippage_eur":float(v["slippage_eur"])} for bot,v in by_bot.items()}
    pnls=[float(x) for x in trade_pnls]
    metrics=performance(daily,pnls);metrics["net_trade_pnl_eur"]=float(sum(trade_pnls,zero))
    return {"ending_eur":float(prev),"return_pct":float(100*(prev/initial-1)),"max_drawdown_pct":float(100*dd),
            "fees_eur":float(fees),"slippage_eur":float(slippage),"orders":orders,"stop_exits":stop_exits,"risk_halted":halted,
            "min_cash_eur":float(min_cash),"max_marked_exposure_pct":float(100*max_exposure),
            "ledger_exact":{"accounting":ACCOUNTING,"ending_eur":format(prev,"f"),"fees_eur":format(fees,"f"),
                            "slippage_eur":format(slippage,"f"),"net_trade_pnl_eur":format(sum(trade_pnls,zero),"f")},
            "daily_returns":daily,"bot_activity":activity,"metrics":metrics,
            "regimes":{k:{"bars":v,"mean_bar_return_bps":10000*sums[k]/v} for k,v in counts.items()}}

def performance(daily,trade_pnls):
    """Round-trip and daily-return statistics. Undefined values are None, never 0 or inf.
    Crypto trades every calendar day, so daily ratios are annualized with sqrt(365)."""
    n=len(trade_pnls)
    wins=[x for x in trade_pnls if x>0];losses=[x for x in trade_pnls if x<0]
    gross_win=sum(wins);gross_loss=-sum(losses)
    out={"closed_trades":n,"winning_trades":len(wins),"losing_trades":len(losses),
         "flat_trades":n-len(wins)-len(losses),"net_trade_pnl_eur":sum(trade_pnls),
         "gross_profit_eur":gross_win,"gross_loss_eur":gross_loss,
         "win_rate_pct":100*len(wins)/n if n else None,
         "profit_factor":gross_win/gross_loss if gross_loss>0 else None,
         "expectancy_eur":sum(trade_pnls)/n if n else None,
         "average_win_eur":gross_win/len(wins) if wins else None,
         "average_loss_eur":-gross_loss/len(losses) if losses else None,
         "sharpe_annualized":None,"sortino_annualized":None,"daily_observations":len(daily)}
    if n and len(daily)>=2:
        mean=st.mean(daily);sd=st.pstdev(daily)
        downside=math.sqrt(sum(min(0.,x)**2 for x in daily)/len(daily))
        if sd>1e-12: out["sharpe_annualized"]=mean/sd*math.sqrt(365)
        if downside>1e-12: out["sortino_annualized"]=mean/downside*math.sqrt(365)
    return out

def hac_p(values,lag):
    # Approximate asymptotic one-sided HAC mean test, not exact inference.
    n=len(values)
    if n<180 or lag>=n: return 1.
    mean=st.mean(values)
    if mean<=0: return 1.
    x=[v-mean for v in values]
    variance=sum(v*v for v in x)/n
    for k in range(1,lag+1):
        variance+=2*(1-k/(lag+1))*sum(x[j]*x[j-k] for j in range(k,n))/n
    if not math.isfinite(variance) or variance<=1e-20: return 1.
    return .5*math.erfc(mean/math.sqrt(variance/n)/math.sqrt(2))

def gate(normal,stress,benchmark,budget):
    values=stress["daily_returns"]; ref=benchmark["daily_returns"]
    if len(values)!=len(ref): raise ValueError("Unaligned daily comparisons")
    excess=[a-b for a,b in zip(values,ref)]
    ps={str(k):{"cash":hac_p(values,k),"buy_hold":hac_p(excess,k)} for k in (5,10,20)}
    p=min(1.,budget*max(p for g in ps.values() for p in g.values()))
    reasons=[]
    if normal["ending_eur"]<=INITIAL or stress["ending_eur"]<=max(INITIAL,benchmark["ending_eur"]): reasons.append("net_or_benchmark")
    if normal["risk_halted"] or stress["risk_halted"] or max(normal["max_drawdown_pct"],stress["max_drawdown_pct"])>=10: reasons.append("risk")
    if stress["orders"]<20: reasons.append("insufficient_orders")
    if p>.05: reasons.append("insufficient_adjusted_evidence")
    return {"adjusted_p_approx":p,"hac_p":ps,"reasons":reasons,
            "status":"rejected" if reasons else "independent_review_required",**FENCES}

def robustness(delayed,stress):
    """+1 bar latency under stressed costs. Descriptive only: never used to select or promote.
    A strategy whose edge vanishes when it acts one bar later relies on unrealistic timing."""
    return {"basis":"stress_costs_signal_one_bar_late","descriptive_only":True,
            "ending_eur":delayed["ending_eur"],"return_pct":delayed["return_pct"],
            "max_drawdown_pct":delayed["max_drawdown_pct"],"orders":delayed["orders"],
            "risk_halted":delayed["risk_halted"],
            "return_change_vs_stress_pct_points":delayed["return_pct"]-stress["return_pct"],
            "survives":delayed["ending_eur"]>INITIAL and not delayed["risk_halted"] and delayed["max_drawdown_pct"]<10}

def equity_curve(daily,points=120):
    """End-of-day equity rebuilt from the engine's own daily returns, evenly thinned for charts.
    Display only: never an input to selection or gates."""
    eq=[INITIAL]
    for x in daily: eq.append(eq[-1]*(1+x))
    if len(eq)<=points+1: return eq
    idx=sorted({round(i*(len(eq)-1)/points) for i in range(points+1)})
    return [eq[i] for i in idx]

def compact(r):
    return {k:v for k,v in r.items() if k!="daily_returns"}

def run(plan,approved_id,series,synthetic=False):
    p=validate_plan(plan,approved_id)
    if set(series)!=set(SYMBOLS) or type(synthetic) is not bool: raise ValueError("Input scope")
    ts=[r[0] for r in series["BTC"]]
    if ts!=[r[0] for r in series["ETH"]] or len(ts)>MAX_ROWS: raise ValueError("Alignment")
    step=p["interval_min"]*60
    if any(b-a!=step for a,b in zip(ts,ts[1:])): raise ValueError("Gaps")
    start=ts.index(p["start"]);split=ts.index(p["split"]);end=ts.index(p["end"]-step)+1
    profile=p["risk_profile"]
    if start<max(WARMUP,0 if profile is None else max(profile["trend_days"]*1440//p["interval_min"],profile["atr_bars"])): raise ValueError("Warmup")
    normal_cost=p["normal_cost_bps_per_side"];stress_cost=p["stress_cost_bps_per_side"]
    # Freeze the development selection before calculating forward features.
    dev={s:series[s][:split] for s in SYMBOLS}
    sig={s:build(dev[s]) for s in SYMBOLS};labels=regimes(dev["BTC"],p["interval_min"])
    trend,risk=risk_inputs(dev,profile,p["interval_min"]);extra={"trend":trend,"risk":risk}
    development=[];chosen={}
    for item in catalog():
        ident=item["id"];bot=item["bot"]
        normal=simulate(dev,sig,{bot:ident},start,split,normal_cost,labels,**extra)
        stress=simulate(dev,sig,{bot:ident},start,split,stress_cost,labels,**extra)
        eligible=not normal["risk_halted"] and not stress["risk_halted"] and min(normal["ending_eur"],stress["ending_eur"])>INITIAL and stress["orders"]>=20
        score=min(normal["return_pct"],stress["return_pct"])-max(normal["max_drawdown_pct"],stress["max_drawdown_pct"])
        development.append({**item,"eligible":eligible,"score":score,"normal":compact(normal),"stress":compact(stress)})
    for bot,_ in GROUPS:
        eligible=[r for r in development if r["bot"]==bot and r["eligible"]]
        if eligible: chosen[bot]=sorted(eligible,key=lambda r:(-r["score"],r["id"]))[0]["id"]
    del sig,dev
    full={s:series[s][:end] for s in SYMBOLS}
    sig={s:build(full[s]) for s in SYMBOLS};labels=regimes(full["BTC"],p["interval_min"])
    trend,risk=risk_inputs(full,profile,p["interval_min"]);extra={"trend":trend,"risk":risk}
    benchmark=simulate(full,sig,{"benchmark":"buy_hold"},split,end,stress_cost,labels,hold=True)
    benchmark_normal=simulate(full,sig,{"benchmark":"buy_hold"},split,end,normal_cost,labels,hold=True)
    forward=[]
    for bot,ident in sorted(chosen.items()):
        n=simulate(full,sig,{bot:ident},split,end,normal_cost,labels,**extra)
        z=simulate(full,sig,{bot:ident},split,end,stress_cost,labels,**extra)
        lat=simulate(full,sig,{bot:ident},split,end,stress_cost,labels,delay=1,**extra)
        forward.append({"bot":bot,"id":ident,"normal":compact(n),"stress":compact(z),
                        "gate":gate(n,z,benchmark,p["multiplicity_budget"]),"latency_stress":robustness(lat,z),
                        "resampling":evidence.resampling(approved_id,ident,z["daily_returns"],benchmark["daily_returns"],p["multiplicity_budget"])})
    n=simulate(full,sig,chosen,split,end,normal_cost,labels,capacity=10,**extra)
    z=simulate(full,sig,chosen,split,end,stress_cost,labels,capacity=10,**extra)
    lat=simulate(full,sig,chosen,split,end,stress_cost,labels,capacity=10,delay=1,**extra)
    development.sort(key=lambda r:(not r["eligible"],-r["score"],r["id"]))
    forward.sort(key=lambda r:(-r["stress"]["return_pct"],r["id"]))
    return {"engine":ENGINE,"source":"synthetic_fixture" if synthetic else "operator_reviewed_local_not_independently_verified",
            "plan_id":approved_id,"plan":p,"development":development,"selected":chosen,
            "forward_selected_only":forward,"forward_ranking_descriptive_only":True,"benchmark_stress":compact(benchmark),"benchmark_normal":compact(benchmark_normal),
            "ensemble":{"normal":compact(n),"stress":compact(z),"gate":gate(n,z,benchmark,p["multiplicity_budget"]),"latency_stress":robustness(lat,z),
                        "resampling":evidence.resampling(approved_id,"ensemble",z["daily_returns"],benchmark["daily_returns"],p["multiplicity_budget"])},
            "run_card":evidence.run_card(ENGINE,ACCOUNTING,approved_id,full,start,split,end),
            "equity_curve_stress":{"basis":"end_of_day_from_daily_returns","ensemble":equity_curve(z["daily_returns"]),"benchmark":equity_curve(benchmark["daily_returns"])},
            "reserved_fresh_holdout_verified":False,**FENCES,
            "limitations":["Sign-flip and block-bootstrap columns are descriptive, seeded from the plan id, and never gate or select.",
                "With a risk profile: stops are an intrabar proxy (fill at the level, or at the open on a gap); real fills can be worse.",
                "Bar-open fill proxy; no depth or actual fills. Latency only as a descriptive +1 bar stress.",
                "Fixed entry budgets; marked exposure can move between opens. Halt is next-open, not a guaranteed stop.",
                "HAC inference is approximate; fresh external timestamped plan, all prior trials and independent review required.",
                "Offline shared cash ledger only. No runtime wallet, scheduler, RD-Agent or actual market acquisition."]}
