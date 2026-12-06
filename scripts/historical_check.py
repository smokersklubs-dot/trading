"""Reproduce the fixed Maketo historical experiment with exact content identity."""
import json,sys,tempfile
from pathlib import Path
from urllib.request import Request,urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from quant_studio.data_center import load_maketo
from paper_engine import simulate
BLOB="0dc3c851bb643ae9606f253c064d86f7e171d705"
URL="https://api.github.com/repos/Maketocom/bitcoin-historical-returns/git/blobs/"+BLOB
def main():
    import base64
    req=Request(URL,headers={"Accept":"application/vnd.github+json","User-Agent":"SKLUBS-Research-Verification"})
    with urlopen(req,timeout=30) as resp:
        response=json.loads(resp.read(2_000_000))
    if response["sha"]!=BLOB or response["encoding"]!="base64": raise ValueError("Unexpected blob response")
    raw=base64.b64decode(response["content"])
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"maketo.csv";path.write_bytes(raw)
        bars,source=load_maketo(path,expected_blob=BLOB)
        r=simulate(bars,interval=86400000)
    assert len(bars)==1096
    assert abs(r["equity"]-9529.865074598061)<.01, r["equity"]
    assert abs(r["max_drawdown_pct"]-5.409296780012318)<.01
    assert r["halted"] and len(r["orders"])==14
    print(json.dumps({"source":source,"metrics":{k:r[k] for k in ("initial","equity","return_pct","max_drawdown_pct","fees","halted","benchmark_pct")},"orders":len(r["orders"])},indent=2,allow_nan=False))
if __name__=="__main__": main()
