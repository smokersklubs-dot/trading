"""Run card and resampling statistics for the V20 tournament (audit 2026-12, item 7).

Everything here is descriptive: it never selects, gates or promotes a strategy.
Resampling is seeded from the approved plan id, so the same plan and inputs
always give the same numbers; no wall clock or global random state is used.
"""
import hashlib,math,platform,random,statistics as st
from pathlib import Path
from market_v18.alpha import digest

RESAMPLES=2000
BLOCK_DAYS=10
MIN_DAYS=30
CODE_FILES=("tournament.py","rules.py","data.py","evidence.py")

def code_sha256():
    """Hash of the engine source with line endings normalized (same on Windows and CI)."""
    h=hashlib.sha256()
    root=Path(__file__).resolve().parent
    for name in CODE_FILES:
        h.update(name.encode()+b"\0"+(root/name).read_bytes().replace(b"\r\n",b"\n")+b"\0")
    return h.hexdigest()

def rows_sha256(rows):
    return digest([list(r) for r in rows])

def run_card(engine,accounting,plan_id,series,start,split,end):
    """What exactly ran: plan, the rows actually read, code and interpreter."""
    return {"engine":engine,"accounting":accounting,"plan_id":plan_id,
            "inputs":{s:{"rows":len(r),"first_ts":r[0][0],"last_ts":r[-1][0],"rows_sha256":rows_sha256(r)} for s,r in sorted(series.items())},
            "bars":{"development":[start,split],"forward":[split,end]},
            "code_sha256":code_sha256(),"python":platform.python_version(),
            "resampling":{"resamples":RESAMPLES,"block_days":BLOCK_DAYS,"seed_basis":"sha256(plan_id|label)"},
            "deterministic":True}

def rng(plan_id,label):
    return random.Random(int(hashlib.sha256(f"{plan_id}|{label}".encode()).hexdigest()[:16],16))

def sharpe(values):
    if len(values)<2: return None
    sd=st.pstdev(values)
    return None if sd<=1e-12 else st.mean(values)/sd*math.sqrt(365)

def sign_flip_p(values,r,n=RESAMPLES):
    """One-sided randomization test of a positive mean (H0: returns symmetric around 0).
    Ignores autocorrelation; read together with the HAC tests, not instead of them."""
    if len(values)<MIN_DAYS: return None
    observed=sum(values)
    if observed<=0: return 1.
    hits=sum(1 for _ in range(n) if sum(v if r.random()<.5 else -v for v in values)>=observed)
    return (hits+1)/(n+1)

def block_bootstrap_sharpe(values,r,n=RESAMPLES,block=BLOCK_DAYS):
    """Moving-block bootstrap 95% interval of the annualized daily Sharpe ratio."""
    if len(values)<MIN_DAYS or sharpe(values) is None: return None
    m=len(values);block=min(block,m);out=[]
    for _ in range(n):
        sample=[]
        while len(sample)<m:
            i=r.randrange(m-block+1);sample.extend(values[i:i+block])
        s=sharpe(sample[:m])
        out.append(0. if s is None else s)
    out.sort()
    return {"low":out[int(.025*n)],"high":out[int(.975*n)-1],"point":sharpe(values)}

def resampling(plan_id,label,daily,benchmark_daily,budget):
    """Descriptive extra columns. p-values shown raw and with the plan's multiplicity budget."""
    if len(daily)!=len(benchmark_daily): raise ValueError("Unaligned daily comparisons")
    excess=[a-b for a,b in zip(daily,benchmark_daily)]
    p_cash=sign_flip_p(daily,rng(plan_id,label+"|cash"))
    p_bh=sign_flip_p(excess,rng(plan_id,label+"|buy_hold"))
    adj=lambda p:None if p is None else min(1.,budget*p)
    return {"basis":"stress_daily_returns","descriptive_only":True,"days":len(daily),
            "sign_flip_p_cash":p_cash,"sign_flip_p_buy_hold":p_bh,
            "sign_flip_p_cash_budget_adjusted":adj(p_cash),"sign_flip_p_buy_hold_budget_adjusted":adj(p_bh),
            "sharpe_bootstrap_95":block_bootstrap_sharpe(daily,rng(plan_id,label+"|sharpe"))}
