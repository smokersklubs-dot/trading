"""Causal long/cash research on UTC daily bars; standard library only."""
import csv, datetime as dt, hashlib, io, math, statistics as st
from pathlib import Path
from market_v18.alpha import digest, metrics, bootstrap_p, BLOCKS

RULES=("momentum20","mean_reversion20","breakout20","volatility20")
SYMBOLS=("BTC","ETH")
FENCES={"execution_allowed":False,"promotion_allowed":False,"live_orders":False,"independent_review_completed":False}
def load(path, review):
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>8_000_000: raise ValueError("File budget")
    raw=p.read_bytes()
    required={"symbol","venue","quote","scope","cost_eur","permission_ref","sha256","reviewed"}
    if set(review)!=required or review["symbol"] not in SYMBOLS or review["quote"]!="EUR" or review["scope"]!="private_offline_research" or review["reviewed"] is not True or type(review["cost_eur"]) is not int or review["cost_eur"]!=0 or not isinstance(review["permission_ref"],str) or not review["permission_ref"].strip() or not isinstance(review["venue"],str) or not review["venue"].strip() or review["sha256"]!=hashlib.sha256(raw).hexdigest(): raise ValueError("Exact reviewed provenance required")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8")))
    if reader.fieldnames!=["day","open","high","low","close","volume"]: raise ValueError("CSV schema")
    rows=[]
    for r in reader:
        if None in r or None in r.values(): raise ValueError("CSV shape")
        d=dt.date.fromisoformat(r["day"])
        if d.isoformat()!=r["day"] or (rows and d!=rows[-1][0]+dt.timedelta(days=1)): raise ValueError("UTC continuity")
        o,h,l,c,v=(float(r[k]) for k in ("open","high","low","close","volume"))
        if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0: raise ValueError("Invalid OHLCV")
        rows.append((d,o,h,l,c,v))
    if not 201<=len(rows)<=5000: raise ValueError("Sample budget")
    return rows

def signal(rule, past, held):
    if rule not in RULES or len(past)<21: raise ValueError("Rule or warmup")
    c=past[-1][4]; prev=past[-21:-1]; closes=[x[4] for x in prev]
    avg=st.mean(closes); sigma=st.stdev(closes)
    if rule=="momentum20": return c>closes[0]
    if rule=="mean_reversion20": return c<avg if held else sigma>0 and c<avg-2*sigma
    if rule=="breakout20": return c>min(x[3] for x in prev[-10:]) if held else c>max(x[2] for x in prev)
    return c>avg if held else sigma>0 and c>avg+sigma and past[-1][5]>st.mean(x[5] for x in prev)

def simulate(rows, rule, start, end, fee_bps=10, slip_bps=5, initial=5000.):
    if rule not in RULES+("buy_hold","cash") or not 21<=start<end<=len(rows) or not all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=100 for v in (fee_bps,slip_bps)) or not 0<initial<=10000: raise ValueError("Simulation contract")
    cash=initial; qty=0.; prev_equity=initial; returns=[]; fees=slippage=0.; trades=0
    for i in range(start,end):
        _,o,_,_,c,_=rows[i]
        want=rule=="buy_hold" or (rule in RULES and signal(rule,rows[i-21:i],qty>0))
        if want and qty==0:
            fill=o*(1+slip_bps/10000); qty=cash/(fill*(1+fee_bps/10000))
            fees+=qty*fill*fee_bps/10000; slippage+=qty*(fill-o); cash=0.; trades+=1
        elif not want and qty>0:
            fill=o*(1-slip_bps/10000); fees+=qty*fill*fee_bps/10000; slippage+=qty*(o-fill)
            cash=qty*fill*(1-fee_bps/10000); qty=0.; trades+=1
        # Forced terminal liquidation at last close, with both cost components.
        if i==end-1 and qty>0:
            fill=c*(1-slip_bps/10000); fees+=qty*fill*fee_bps/10000; slippage+=qty*(c-fill)
            cash=qty*fill*(1-fee_bps/10000); qty=0.; trades+=1
        equity=cash+qty*c
        returns.append(equity/prev_equity-1); prev_equity=equity
    return {"metrics":metrics(returns),"daily_net":returns,"fees_eur":fees,"slippage_eur":slippage,"orders_simulated":trades,"ending_eur":prev_equity}

def compare(series, *, start, end, prior_trials=120):
    if set(series)!=set(SYMBOLS) or type(prior_trials) is not int or prior_trials<120 or prior_trials>10000: raise ValueError("Research scope")
    if [r[0] for r in series["BTC"]]!=[r[0] for r in series["ETH"]] or end-start<180: raise ValueError("Aligned evaluation of at least 180 days")
    out=[]
    for sym in SYMBOLS:
        rows=series[sym]
        ref=simulate(rows,"buy_hold",start,end,20,10)
        for rule in RULES:
            normal=simulate(rows,rule,start,end)
            stressed=simulate(rows,rule,start,end,20,10)
            r=stressed["daily_net"]; excess=[a-b for a,b in zip(r,ref["daily_net"])]
            p=min(1.,(prior_trials+len(RULES)*len(SYMBOLS))*max(bootstrap_p(x,b) for x in (r,excess) for b in BLOCKS))
            reasons=[]
            if normal["ending_eur"]<=5000 or stressed["ending_eur"]<=max(5000,ref["ending_eur"]): reasons.append("net_or_benchmark")
            if max(normal["metrics"]["max_drawdown_pct"],stressed["metrics"]["max_drawdown_pct"])>=10: reasons.append("drawdown")
            if p>.05: reasons.append("multiplicity_adjusted_evidence")
            if stressed["orders_simulated"]<20: reasons.append("insufficient_trades")
            out.append({"symbol":sym,"rule":rule,"normal":normal,"stress":stressed,"benchmark":ref,"adjusted_p":p,"reasons":reasons,"screen":"rejected" if reasons else "review_required",**FENCES})
    return {"rows":out,"initial_per_asset_eur":5000,"portfolio_note":"Independent alternatives; do not sum all results. No shared wallet integration.","assumed_cost_bps_per_side":{"fee":10,"slippage":5},"limitations":["Daily bar proxy, no observed fills or spread/depth; cost assumptions not venue quotes.","Not a fresh holdout unless independently documented; all trials including prior attempts must be counted.","No trading recommendation or real execution."],**FENCES}
