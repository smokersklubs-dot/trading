"""A closed research search space. No policy can set costs, capital or risk."""
from itertools import product
from market_v8.events import NS
from market_v9.journal import digest

GROUPS={
 "all":("scalp_v9","trend_continuation","range_reversion","reversal_research"),
 "scalp":("scalp_v9",),
 "intraday":("trend_continuation","range_reversion","reversal_research"),
 "trend_reversal":("trend_continuation","reversal_research")
}
SPACE={"group":list(GROUPS),"cooldown_s":[0,15,60,180],"scalp_min_score":[0,55,65,75],"day_min_move_bps":[0,10,30]}
COUNT=192
BASELINE={"group":"all","cooldown_s":0,"scalp_min_score":0,"day_min_move_bps":0}
def validate(p):
    if not isinstance(p,dict) or set(p)!=set(SPACE):raise ValueError("Only declared research fields allowed")
    for k,values in SPACE.items():
        if type(p[k]) is not type(values[0]) or p[k] not in values:raise ValueError("Parameter outside fixed search space")
    return dict(p)
def factory():
    keys=list(SPACE)
    return [dict(zip(keys,v)) for v in product(*(SPACE[k] for k in keys))]
def ident(p):return digest(validate(p))
def filter_items(items,p):
    p=validate(p);out=[];last={};signals=[]
    for item in items:
        t,symbol,seq,kind,data=item
        if kind!="signal":out.append(item);continue
        strategy=data["strategy"];k=(symbol,strategy)
        if strategy not in GROUPS[p["group"]]:continue
        if strategy=="scalp_v9":
            if data["score"]<p["scalp_min_score"]:continue
        elif data["day_move_bps"]<p["day_min_move_bps"]:continue
        if k in last and t-last[k]<p["cooldown_s"]*NS:continue
        last[k]=t;out.append(item);signals.append((symbol,seq,strategy))
    return out,tuple(signals)
