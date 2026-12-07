"""Local fictional study and news revision acceptance; no external API calls."""
import json,tempfile,time
from pathlib import Path
from market_v17.learning import analyze
from market_v17.news import Journal,synthetic_feed
from market_v8.events import NS
from market_v9.journal import persist,verify_run
def main():
    t=time.perf_counter()
    root=Path("history/intelligence-v17");root.mkdir(parents=True,exist_ok=True)
    ident,report,rows=analyze()
    r=persist(root,ident,report,rows)
    assert r==verify_run(root/ident)
    assert all(not x["execution_allowed"] for x in rows)
    assert not r["study"]["promotion_allowed"]
    with tempfile.TemporaryDirectory() as d,Journal(Path(d)/"news.sqlite") as j:
        a=1700000010*NS
        assert j.ingest(synthetic_feed(),"fed",a)==1
        assert j.ingest(synthetic_feed(),"fed",a+NS)==0
        assert j.ingest(synthetic_feed("Fictional correction: inflation"),"fed",a+2*NS)==1
        assert not j.asof(a-1)
        assert j.asof(a+NS)[0]["topics"]==["monetary_policy"]
        assert j.asof(a+2*NS)[0]["topics"]==["inflation"]
    out={"source":"synthetic_fixture","study":r["study"],"news_point_in_time_passed":True,
         "data_api_calls":0,"paid_ai_calls":0,"elapsed_seconds":round(time.perf_counter()-t,4),"live_orders":False}
    Path("v17-intelligence-evidence.json").write_text(json.dumps(out,indent=2))
    print("V17_BENCHMARK "+json.dumps(out,allow_nan=False))
if __name__=="__main__":main()
