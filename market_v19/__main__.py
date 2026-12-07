"""Local-only CLI; no acquisition or automatic disclosure."""
import argparse,json,datetime as dt
from pathlib import Path
from .backtest import load,compare
def main():
    p=argparse.ArgumentParser()
    for x in ("btc","eth","review-btc","review-eth","start","end","output"):
        p.add_argument("--"+x,required=True)
    p.add_argument("--prior-trials",type=int,required=True)
    p.add_argument("--confirm-reviewed",action="store_true")
    a=p.parse_args()
    if not a.confirm_reviewed: p.error("Independent rights review required")
    series={}
    reviews={}
    for s in ("btc","eth"):
        meta=json.loads(Path(getattr(a,"review_"+s)).read_text())
        if meta["symbol"]!=s.upper(): p.error("Symbol mismatch")
        series[s.upper()]=load(getattr(a,s),meta);reviews[s.upper()]=meta
    if reviews["BTC"]["venue"]!=reviews["ETH"]["venue"]: p.error("Same venue required")
    dates=[r[0] for r in series["BTC"]]
    start=dates.index(dt.date.fromisoformat(a.start));end=dates.index(dt.date.fromisoformat(a.end))+1
    result=compare(series,start=start,end=end,prior_trials=a.prior_trials)
    result.update({"source":"operator_supplied_review_record_not_independently_verified","start":a.start,"end":a.end,"input_hashes":{s:m["sha256"] for s,m in reviews.items()}})
    with Path(a.output).open("x") as f: json.dump(result,f,indent=2,allow_nan=False)
if __name__=="__main__": main()
