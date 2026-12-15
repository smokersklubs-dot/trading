"""Read-only V20 tournament results. No path from HTTP, no execution, no promotion.

Built-in demos are computed from fictional fixtures. Operator results (from
`python -m market_v20 run`) are read from V20_RESULTS_DIR, a private directory
outside the repository; ids are matched against the listing, never joined from input.
"""
import json,os,re
from functools import lru_cache
from pathlib import Path
from fastapi import APIRouter,Depends,HTTPException
from market_v18.alpha import digest
from market_v20.tournament import run,ENGINE,FENCES
from market_v20.fixtures import fixture,known_effect,spec

MAX_FILES=50;MAX_BYTES=16*1024*1024
STEM=re.compile(r"[A-Za-z0-9_-]{1,64}")
DEMOS={"demo-effect":("Fixture à effet artificiel",known_effect),"demo-mixed":("Fixture mixte",fixture)}

@lru_cache(maxsize=2)
def demo(ident):
    _,make=DEMOS[ident];rows=make();p=spec(rows)
    return run(p,digest(p),rows,synthetic=True)

def private_root():
    v=os.getenv("V20_RESULTS_DIR")
    if not v: return None
    root=Path(v)
    if root.is_symlink() or not root.is_dir(): return None
    return root

def private_files():
    root=private_root()
    if root is None: return {}
    out={}
    for f in sorted(root.glob("*.json"))[:MAX_FILES]:
        if STEM.fullmatch(f.stem) and f.is_file() and not f.is_symlink() and f.stat().st_size<=MAX_BYTES:
            out["private-"+f.stem]=f
    return out

def checked(r):
    if not isinstance(r,dict) or r.get("engine")!=ENGINE or not isinstance(r.get("plan"),dict):
        raise ValueError("Not a V20 tournament result")
    if any(r.get(k) is not False for k in FENCES):
        raise ValueError("Unsafe fences")
    for k in ("development","forward_selected_only"):
        if not isinstance(r.get(k),list): raise ValueError("Result shape")
    return r

def curve(c):
    """Optional chart series; absent or malformed curves become None (older result files)."""
    if not isinstance(c,dict): return None
    out={}
    for k in ("ensemble","benchmark"):
        v=c.get(k)
        if not isinstance(v,list) or not 1<len(v)<=500 or not all(isinstance(x,(int,float)) and not isinstance(x,bool) and x==x and abs(x)!=float("inf") for x in v): return None
        out[k]=[round(float(x),2) for x in v]
    return {"basis":str(c.get("basis",""))[:64],**out}

def num(x):
    return x if isinstance(x,(int,float)) and not isinstance(x,bool) and x==x and abs(x)!=float("inf") else None

def resampling(x):
    """Optional descriptive columns; absent or malformed blocks become None (older result files)."""
    if not isinstance(x,dict): return None
    keys=("sign_flip_p_cash","sign_flip_p_buy_hold","sign_flip_p_cash_budget_adjusted","sign_flip_p_buy_hold_budget_adjusted")
    b=x.get("sharpe_bootstrap_95")
    return {"descriptive_only":True,"days":num(x.get("days")),**{k:num(x.get(k)) for k in keys},
            "sharpe_bootstrap_95":{k:num(b.get(k)) for k in ("low","point","high")} if isinstance(b,dict) else None}

def card(c):
    if not isinstance(c,dict): return None
    hexes=lambda v:v if isinstance(v,str) and re.fullmatch(r"[0-9a-f]{64}",v) else None
    inputs=c.get("inputs") if isinstance(c.get("inputs"),dict) else {}
    return {"engine":str(c.get("engine",""))[:64],"plan_id":hexes(c.get("plan_id")),"code_sha256":hexes(c.get("code_sha256")),
            "python":str(c.get("python",""))[:16],
            "inputs_sha256":{s:hexes(v.get("rows_sha256")) for s,v in inputs.items() if s in ("BTC","ETH") and isinstance(v,dict)}}

def summary(ident,label,r):
    p=r["plan"]
    def perf(x):
        m=x.get("metrics") or {}
        return {"return_pct":x["return_pct"],"max_drawdown_pct":x["max_drawdown_pct"],"orders":x["orders"],
                "fees_eur":x["fees_eur"],"risk_halted":x["risk_halted"],
                **{k:m.get(k) for k in ("win_rate_pct","profit_factor","expectancy_eur","sharpe_annualized","sortino_annualized","closed_trades")}}
    def gate(g): return {"status":g["status"],"reasons":g["reasons"],"adjusted_p_approx":g["adjusted_p_approx"]}
    return {"id":ident,"label":label,"source":r["source"],"synthetic":r["source"]=="synthetic_fixture",
        "plan_id":r["plan_id"],"interval_min":p["interval_min"],"start":p["start"],"split":p["split"],"end":p["end"],
        "cost_bps":p["normal_cost_bps_per_side"],"stress_cost_bps":p["stress_cost_bps_per_side"],"cost_reference":p["cost_reference"],
        "multiplicity_budget":p["multiplicity_budget"],"candidates":len(r["development"]),
        "eligible":sum(1 for x in r["development"] if x.get("eligible")),"selected":r.get("selected",{}),
        "bots_total":10,
        "development":[{"id":x["id"],"bot":x["bot"],"eligible":x["eligible"],"score":x["score"],
            "normal_return_pct":x["normal"]["return_pct"],"stress_return_pct":x["stress"]["return_pct"],"stress_orders":x["stress"]["orders"]} for x in r["development"]],
        "forward":[{"bot":x["bot"],"id":x["id"],"normal":perf(x["normal"]),"stress":perf(x["stress"]),"gate":gate(x["gate"]),"resampling":resampling(x.get("resampling"))} for x in r["forward_selected_only"]],
        "ensemble":{"normal":perf(r["ensemble"]["normal"]),"stress":perf(r["ensemble"]["stress"]),"gate":gate(r["ensemble"]["gate"]),"resampling":resampling(r["ensemble"].get("resampling"))} if r.get("ensemble") else None,
        "run_card":card(r.get("run_card")),
        "benchmark_stress":perf(r["benchmark_stress"]) if r.get("benchmark_stress") else None,
        "equity_curve_stress":curve(r.get("equity_curve_stress")),
        "reserved_fresh_holdout_verified":r.get("reserved_fresh_holdout_verified") is True,
        "limitations":r.get("limitations",[]),**FENCES}

def install_tournament_v20(app,auth):
    router=APIRouter(prefix="/api/tournament-v20",dependencies=[Depends(auth)])
    @router.get("/results")
    def results():
        items=[{"id":k,"label":v[0],"synthetic":True} for k,v in DEMOS.items()]
        items+=[{"id":k,"label":"Résultat opérateur "+k[8:],"synthetic":False} for k in private_files()]
        return {"results":items,"private_dir_configured":private_root() is not None,**FENCES}
    @router.get("/results/{ident}")
    def result(ident:str):
        if ident in DEMOS: return summary(ident,DEMOS[ident][0],demo(ident))
        files=private_files()
        if ident not in files: raise HTTPException(404,"Unknown result")
        try: r=checked(json.loads(files[ident].read_bytes()))
        except (OSError,ValueError,KeyError,TypeError): raise HTTPException(409,"Invalid or unsafe result file")
        try: return summary(ident,"Résultat opérateur "+ident[8:],r)
        except (KeyError,TypeError): raise HTTPException(409,"Incomplete result file")
    app.include_router(router)
