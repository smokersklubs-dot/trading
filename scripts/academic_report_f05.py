"""Pinned academic snapshot; exploratory comparison only, source provenance incomplete.
No raw series or data files published in Git.
"""
import csv,io,json,hashlib,sys
from datetime import datetime,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.inspect_academic_f05 import metadata,get
from quant_studio.advanced import Bar
from quant_studio.warehouse import check,snapshot
from quant_studio.warehouse_report import compare

SOURCES={
 "BITCOIN24.csv":("BTC","045ba9fa3e3560a9b07572996204f3ed39bfbf32874ee92524984eadd1ac8f9b"),
 "ETHEREUM.csv":("ETH","af808f016a1f8a462acc6999cd793379e80221332c107a039402997a9c0ff94f"),
 "LITECOIN24.csv":("LTC","a179f7a9bc7e565d83d6b1b6d0440991faa93da383da67658dd32d166828847c")}
INTERVAL=86400000
CITATION="Mahapatro, Susrita (2025), Cryptocurrency dataset, Mendeley Data V2, doi:10.17632/5tv4bmrrf8.2, https://data.mendeley.com/datasets/5tv4bmrrf8/2"
def parse(raw):
    rows=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    bars=[]
    for row in rows:
        day=datetime.strptime(row["Date"].strip(),"%d-%m-%Y").replace(tzinfo=timezone.utc)
        values=[float(row[k].strip().replace(",","")) for k in ("Open","High","Low","Close","Volume")]
        bars.append(Bar(int(day.timestamp()*1000),*values))
    bars.sort(key=lambda x:x.ts)
    check(bars,INTERVAL)
    return bars
def main():
    items=[]
    for f in metadata():
        name=f.get("filename") or f.get("name")
        if name not in SOURCES:continue
        asset,expected=SOURCES[name]
        url=f.get("content_details",{}).get("download_url") or f.get("download_url")
        raw=get(url,2_000_000)
        digest=hashlib.sha256(raw).hexdigest()
        if digest!=expected:raise ValueError("Pinned file changed: "+name)
        bars=parse(raw)
        ident,_,meta=snapshot(bars,asset=asset,quote="UNKNOWN",venue="unverified academic series",interval=INTERVAL,
            source=CITATION,license_ref="CC BY 4.0 (declared by repository)",permission_ref="Published research dataset; exploratory comparison only; upstream rights and execution provenance not established",
            volume_unit="reported_unknown",raw_sha256=digest)
        items.append((asset,bars,meta|{"snapshot_id":ident}))
        print("F05_VERIFIED "+json.dumps({"asset":asset,"count":len(bars),"first":bars[0].ts,"last":bars[-1].ts,"sha256":digest}))
    if {a for a,_,_ in items}!={"BTC","ETH","LTC"} or len(items)!=3:raise ValueError("Missing or duplicated series")
    report=compare(items)
    report["warning"]+=" Quote currency, upstream data venue, volume unit and daily cutoff not independently verified; date labels normalized to UTC for comparison only. Volume-dependent rules are exploratory, not validated VWAP or execution research. No commercial integration."
    path=Path("f05-academic-report.json");path.write_text(json.dumps(report,indent=2,allow_nan=False))
    print("F05_COMMON "+json.dumps({k:report[k] for k in ("first","last","count_per_dataset","development_count","evaluation_count","evaluation_first")}))
    for d in report["datasets"]:
        print("F05_RESULT "+json.dumps({"asset":d["dataset"],"losses":d["evaluation_loss_count"],"halts":d["evaluation_risk_halts"],"baseline":d["evaluation_baseline"],"evaluation":d["evaluation"]},allow_nan=False))
if __name__=="__main__":main()
