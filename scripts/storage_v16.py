"""Explicit capacity scenario calculator, not a measured market throughput claim."""
import argparse,json,math
def estimate(markets,events_per_second,bytes_per_event,days,compression,replicas,reserve):
    vals=(markets,events_per_second,bytes_per_event,days,compression,replicas,reserve)
    if not all(type(v) in (int,float) and math.isfinite(v) for v in vals):raise ValueError("Finite numeric inputs required")
    if not 1<=markets<=100 or not 1<=events_per_second<=100000 or not 64<=bytes_per_event<=65536 or not 1<=days<=3650 or not 1<=compression<=20 or not 1<=replicas<=5 or not .1<=reserve<=.8:raise ValueError("Scenario bounds")
    raw=markets*events_per_second*bytes_per_event*86400*days
    parquet=raw/compression
    # Retain one day of raw WAL per market; copies of archive, extra capacity for reserve.
    wal=markets*events_per_second*bytes_per_event*86400
    total=(parquet*replicas+wal)/(1-reserve)
    return {"assumptions":{"markets":markets,"events_per_second_per_market":events_per_second,"bytes_per_event":bytes_per_event,"days":days,"compression_ratio":compression,"archive_copies":replicas,"free_reserve_fraction":reserve},
        "raw_gb_per_day":round(raw/days/1e9,3),"parquet_primary_gb":round(parquet/1e9,3),
        "wal_one_day_gb":round(wal/1e9,3),"aggregate_capacity_gb":round(total/1e9,3),
        "note":"Decimal GB, illustrative only. Archive copies may be on different disks; no index, DB, filesystem, encryption or measured compression overhead included. Measure real authorized samples first."}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--markets",type=int,default=2);p.add_argument("--rate",type=float,default=50);p.add_argument("--bytes",type=int,default=200)
    p.add_argument("--days",type=int,default=90);p.add_argument("--compression",type=float,default=3);p.add_argument("--copies",type=int,default=2);p.add_argument("--reserve",type=float,default=.25)
    a=p.parse_args();print(json.dumps(estimate(a.markets,a.rate,a.bytes,a.days,a.compression,a.copies,a.reserve),indent=2))
