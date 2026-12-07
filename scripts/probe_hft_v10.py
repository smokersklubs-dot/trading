"""Actual HftBacktest offline depth parity and simulated order smoke.
Run only in disposable isolated test environment; no keys or network at runtime.
"""
import json,math
from bisect import bisect_right
from importlib.metadata import version
from pathlib import Path
import hftbacktest as h
from market_v9.fixtures import scenario
from market_v10.hft_adapter import convert
from market_v8.events import NS

def main():
    data,observed=convert(scenario("BTC/USD","rebound"))
    asset=(h.BacktestAsset().data(data).linear_asset(1.).constant_order_latency(250_000_000,250_000_000)
           .risk_adverse_queue_model().partial_fill_exchange().trading_value_fee_model(0.001,0.001)
           .tick_size(.0001).lot_size(.0001))
    bt=h.HashMapMarketDepthBacktest([asset]);checks=0;times=[r[0] for r in observed]
    try:
        # Match local BBO only after the actual local receipt timestamp.
        while bt.elapse(NS)==0:
            t=int(bt.current_timestamp);i=bisect_right(times,t)-1
            if i>=0:
                depth=bt.depth(0)
                assert math.isclose(depth.best_bid,observed[i][1],abs_tol=.00011)
                assert math.isclose(depth.best_ask,observed[i][2],abs_tol=.00011)
                checks+=1
        assert checks>=60
    finally:bt.close()
    report={"scope":"synthetic_only","version":version("hftbacktest"),"converted_rows":len(data),
      "local_bbo_checks":checks,"local_bbo_parity":True,"queue_model":"risk_adverse_configured",
      "exchange_model":"partial_fill_configured","order_fill_parity":False,"market_connection":False}
    Path("hft-v10-probe.json").write_text(json.dumps(report,indent=2))
    print("V10_HFT_PROBE "+json.dumps(report))
if __name__=="__main__":main()
