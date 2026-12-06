"""Deterministic replay of exposed F05 evaluation. Never used for proposal selection."""
import json,sys,hashlib
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.academic_report_f05 import SOURCES,INTERVAL,CITATION,parse
from scripts.inspect_academic_f05 import metadata,get
from quant_studio.performance_audit import audit_market

def main():
    items={}
    for f in metadata():
        name=f.get("filename") or f.get("name")
        if name not in SOURCES:continue
        asset,expected=SOURCES[name]
        url=f.get("content_details",{}).get("download_url") or f.get("download_url")
        raw=get(url,2_000_000)
        if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("Pinned file changed")
        if asset in items:raise ValueError("Duplicate asset")
        items[asset]=parse(raw)
    if set(items)!={"BTC","ETH","LTC"}:raise ValueError("Missing source")
    start=max(b[0].ts for b in items.values());end=min(b[-1].ts for b in items.values())
    common={k:[x for x in b if start<=x.ts<=end] for k,b in items.items()}
    if any(len(b)!=2250 for b in common.values()):raise ValueError("F05 window changed")
    reports={k:audit_market(b[1575:],INTERVAL) for k,b in common.items()}
    assert sum(r["negative_count"] for r in reports.values())==26
    assert sum(r["halts"] for r in reports.values())==24
    regimes=Counter()
    for r in reports.values():regimes.update(r["halt_regimes"])
    report={"scope":"exposed evaluation audit only; NEVER a tuning input","source":CITATION,
        "warning":"Academic provenance, quote currency, volume units and cutoff not independently verified. Not an approved operational feed. No raw prices or model calls.",
        "evaluation_start":common["BTC"][1575].ts,"evaluation_count":675,"halt_regimes":dict(regimes),"markets":reports}
    Path("f06-evaluation-audit.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    for k,r in reports.items():
        print("F06_AUDIT "+json.dumps({"asset":k,"losses":r["negative_count"],"halts":r["halts"],"regimes":r["halt_regimes"],"passive_10pct":r["baseline_10pct"]["buy_hold_return_pct"],"passive_full":r["baseline_full_exposure"]["buy_hold_return_pct"]}))
    print("F06_TOTAL "+json.dumps({"losses":26,"halts":24,"regimes":dict(regimes)}))
if __name__=="__main__":main()
