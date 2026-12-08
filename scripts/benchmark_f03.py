"""Compare exact F02 baseline against current code in independent subprocesses."""
import json,re,subprocess,sys,tempfile,tarfile,io
from pathlib import Path

BASELINE="659710827424a4214ba00c398639d496a964ca0d"
RUN="""import json,time
from quant_studio.advanced import fixture,features
from quant_studio.lab import ranking
bars=fixture(360)
t=time.perf_counter(); f=features(bars); feature_time=time.perf_counter()-t
t=time.perf_counter(); r=ranking(bars); rank_time=time.perf_counter()-t
print(json.dumps({"feature_s":feature_time,"rank_s":rank_time,"features":f,"ranking":r},allow_nan=False))
"""
def run(root):
    result=subprocess.run([sys.executable,"-c",RUN],cwd=root,capture_output=True,text=True,check=True,timeout=240)
    return json.loads(result.stdout)
def main():
    root=Path(__file__).resolve().parents[1]
    raw=subprocess.check_output(["git","archive","--format=tar",BASELINE],cwd=root)
    with tempfile.TemporaryDirectory() as temp:
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            tar.extractall(temp,filter="data")
        old=run(temp)
    new=run(root)
    assert old["features"]==new["features"],"Indicator results changed"
    assert old["ranking"]==new["ranking"],"Ranking results changed"
    print("F03_BENCHMARK "+json.dumps({"bars":360,"strategies":20,"exact_parity":True,
        "features_before_s":old["feature_s"],"features_after_s":new["feature_s"],
        "ranking_before_s":old["rank_s"],"ranking_after_s":new["rank_s"],
        "ranking_speedup":old["rank_s"]/new["rank_s"]}))
if __name__=="__main__":main()
