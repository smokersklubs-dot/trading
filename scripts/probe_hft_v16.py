"""Native accounting regression: isolated simulation only. Never import in production."""
import json,math
from pathlib import Path
import hftbacktest as h
from hftbacktest.order import PARTIALLY_FILLED
from market_v8.events import NS
from market_v10.hft_adapter import convert
from scripts.probe_hft_v13 import fixture,START
def main():
    data,_=convert(fixture())
    asset=(h.BacktestAsset().data(data).linear_asset(1.).constant_order_latency(100_000_000,100_000_000)
        .risk_adverse_queue_model().partial_fill_exchange().trading_value_fee_model(0.001,0.001)
        .tick_size(.0001).lot_size(.0001))
    bt=h.HashMapMarketDepthBacktest([asset]);report={"scope":"synthetic_only","checks":[],"promotion_allowed":False,"passed":False}
    def at(sec):
        target=START+int(sec*NS);now=int(bt.current_timestamp)
        assert target>now
        assert bt.elapse(target-now)==0
    def check(pos,balance,fee):
        s=bt.state_values(0)
        row={"position":float(bt.position(0)),"balance":float(s.balance),"fees":float(s.fee),"num_trades":int(s.num_trades)}
        report["checks"].append(row)
        assert math.isclose(row["position"],pos,abs_tol=1e-8),row
        assert math.isclose(row["balance"],balance,abs_tol=1e-8),row
        assert math.isclose(row["fees"],fee,abs_tol=1e-8),row
    try:
        assert bt.elapse(300_000_000)==0
        assert bt.submit_buy_order(0,1,100.,1.,h.GTX,h.LIMIT,True)==0
        assert bt.submit_buy_order(0,2,99.,.5,h.GTC,h.LIMIT,True)==0
        assert bt.cancel(0,2,True)==0
        assert bt.orders(0).get(2).status==h.CANCELED
        at(2.3);check(0,0,0)
        at(3.3);check(.4,-40,.04)
        assert bt.orders(0).get(1).status==PARTIALLY_FILLED
        at(4.3);check(1,-100,.1)
        assert bt.orders(0).get(1).status==h.FILLED
        assert abs(float(bt.orders(0).get(1).leaves_qty))<1e-8
        at(5.3);check(1,-100,.1)
        assert bt.submit_buy_order(0,3,101.,.5,h.GTC,h.LIMIT,True)==0
        at(6.3);check(1.5,-150.5,.1505)
        report["passed"]=True
    finally:
        bt.close();Path("hft-v16-candidate.json").write_text(json.dumps(report,indent=2))
        print("V16_HFT_CANDIDATE "+json.dumps(report))
if __name__=="__main__":main()
