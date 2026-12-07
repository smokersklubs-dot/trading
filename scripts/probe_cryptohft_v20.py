"""No-key, metadata-only CryptoHFTData coverage probe; never downloads market files."""
import argparse,json,re,time
from urllib.request import build_opener,Request,ProxyHandler,HTTPRedirectHandler
from market_v20.__main__ import private,write
from market_v18.alpha import digest

EXCHANGES=("kraken_spot","binance_spot","okx_spot","bybit_spot","bitget_spot")
KINDS=("trades","orderbook")
PAIR_NAMES={"BTC/EUR":{"BTCEUR","XBTEUR","BTC/EUR","XBT/EUR","BTC-EUR","XBT-EUR","XXBTZEUR"},"ETH/EUR":{"ETHEUR","ETH/EUR","ETH-EUR","XETHZEUR"}}
MAX_BYTES=2*1024*1024
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError("Unexpected redirect")
def parse(raw,exchange,kind):
    if len(raw)>MAX_BYTES:raise ValueError("Catalog size")
    r=json.loads(raw)
    if not isinstance(r,dict) or r.get("exchange")!=exchange or r.get("data_type")!=kind or not isinstance(r.get("symbols"),list):raise ValueError("Catalog identity")
    symbols=r["symbols"]
    if len(symbols)>50000 or type(r.get("count")) is not int or r["count"]!=len(symbols) or any(not isinstance(x,str) or not 1<=len(x)<=80 for x in symbols):raise ValueError("Catalog shape")
    return {"exchange":exchange,"data_type":kind,"symbol_count":len(symbols),"exact_name_candidates":{pair:sorted(set(symbols)&names) for pair,names in PAIR_NAMES.items()},"response_sha256":digest(r)}
def fetch(exchange,kind):
    if exchange not in EXCHANGES or kind not in KINDS:raise ValueError("Catalog scope")
    url="https://api.cryptohftdata.com/v1/symbols?exchange="+exchange+"&data_type="+kind
    with build_opener(ProxyHandler({}),NoRedirect()).open(Request(url,headers={"Accept":"application/json","User-Agent":"SKLUBS-local-catalog/1"}),timeout=15) as r:
        return parse(r.read(MAX_BYTES+1),exchange,kind)
def main():
    p=argparse.ArgumentParser(description="Metadata-only EUR pair discovery, no credentials")
    p.add_argument("--output",required=True);p.add_argument("--confirm-metadata-only",action="store_true")
    a=p.parse_args()
    if not a.confirm_metadata_only:p.error("Explicit discovery confirmation required")
    rows=[]
    for e in EXCHANGES:
        for k in KINDS:
            try:rows.append(fetch(e,k))
            except (OSError,ValueError,TypeError,KeyError) as exc:rows.append({"exchange":e,"data_type":k,"error":type(exc).__name__})
            time.sleep(1)
    result={"scope":"public_catalog_metadata_only","checked_ns":str(time.time_ns()),"rows":rows,"market_files_downloaded":0,"rights_independently_verified":False,"live_orders":False,"note":"Symbol names are candidates, not proof of correct pair, complete coverage, upstream rights or live feed. No raw market data acquired."}
    write(a.output,result);print(json.dumps({"requests":len(rows),"successful":sum("error" not in r for r in rows),"market_files_downloaded":0}))
    if all("error" in r for r in rows):raise SystemExit(2)
if __name__=="__main__":main()
