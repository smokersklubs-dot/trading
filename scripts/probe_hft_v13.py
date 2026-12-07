"""Native HftBacktest simulated order lifecycle on a fixed fictional L2 fixture."""
import json,math
from pathlib import Path
from importlib.metadata import version
import hftbacktest as h
from market_v8.events import NS,Envelope
from market_v8.book import crc
from market_v10.hft_adapter import convert
START=1700000100*NS

def fixture():
    e=Envelope("synthetic_fixture","BTC/USD");out=[e.make("start",START,{"reason":"connected"})]
    bids=[["100.0000","2.0000"]];asks=[["101.0000","3.0000"]]
    out.append(e.make("book_snapshot",START+1_000_000,{"bids":bids,"asks":asks,"checksum":crc(asks,bids)},START))
    for i,side,price,qty in ((1,"buy","101.0000","0.1"),(2,"sell","100.0000","1"),(3,"sell","100.0000","1.4"),(4,"sell","100.0000","1"),(5,"sell","100.0000","3"),(6,"buy","101.0000","0.1"),(7,"buy","101.0000","0.1"),(8,"buy","101.0000","0.1")):
        t=START+i*NS
        out.append(e.make("trade",t+1_000_000,{"trade_id":i,"price":price,"qty":qty,"side":side},t))
    out.append(e.make("end",START+9*NS,{"reason":"completed"}));return out

def main():
    data,_=convert(fixture())
    asset=(h.BacktestAsset().data(data).linear_asset(1.).constant_order_latency(100_000_000,100_000_000)
           .risk_adverse_queue_model().partial_fill_exchange().trading_value_fee_model(0.001,0.001)
           .tick_size(.0001).lot_size(.0001))
    bt=h.HashMapMarketDepthBacktest([asset])
    report={"version":version("hftbacktest"),"source":"synthetic_fixture","queue_model":"risk_adverse",
            "exchange_model":"partial_fill","native_v13_fill_parity":False,"live_orders":False,"checkpoints":[]}
    try:
        assert bt.elapse(300_000_000)==0
        assert math.isclose(bt.depth(0).best_bid,100)
        assert bt.submit_buy_order(0,1,100.,1.,h.GTX,h.LIMIT,True)==0
        assert bt.orders(0).get(1).status==h.NEW
        assert bt.submit_buy_order(0,2,99.,.5,h.GTC,h.LIMIT,True)==0
        assert bt.cancel(0,2,True)==0
        report["separate_cancel_confirmed"]=bool(bt.orders(0).get(2).status==h.CANCELED)
        assert report["separate_cancel_confirmed"]
        def at(offset):
            now=int(bt.current_timestamp);target=START+int(offset*NS)
            assert target>now,(target,now)
            assert bt.elapse(target-now)==0
            return float(bt.position(0))
        for offset in (2.3,3.3,4.3,5.3):
            pos=at(offset);o=bt.orders(0).get(1)
            row={"requested_offset_s":offset,"observed_offset_s":(int(bt.current_timestamp)-START)/NS,
                 "position":pos,"status":int(o.status),"leaves_qty":float(o.leaves_qty),
                 "last_exec_qty":float(o.exec_qty),"cancellable":bool(o.cancellable)}
            report["checkpoints"].append(row)
            print("V13_HFT_CHECKPOINT "+json.dumps(row))
        checks=[x["position"] for x in report["checkpoints"]]
        assert abs(checks[0])<1e-8,checks
        assert all(0<=x<=1.00000001 for x in checks) and checks==sorted(checks),checks
        assert any(0<x<1 for x in checks),checks
        prior=checks[-1];report["passive_final_position"]=prior
        report["passive_full_fill"]=math.isclose(prior,1,abs_tol=1e-8)
        o=bt.orders(0).get(1)
        if not report["passive_full_fill"]:
            report["remaining_qty_before_cancel"]=float(o.leaves_qty)
            # Do not assume a complete fill. Confirm the residual lifecycle.
            assert math.isclose(float(o.leaves_qty),1-prior,abs_tol=1e-8)
            assert o.cancellable
            assert bt.cancel(0,1,True)==0
            report["residual_cancel_confirmed"]=bool(bt.orders(0).get(1).status==h.CANCELED)
            assert report["residual_cancel_confirmed"]
        else:
            report["residual_cancel_confirmed"]=None
            assert o.status==h.FILLED
        # Separate marketable limit in the native backtester, not a real order.
        assert bt.submit_buy_order(0,3,101.,.5,h.GTC,h.LIMIT,True)==0
        after=at(6.3)
        report["marketable_limit_fill_qty"]=after-prior
        report["native_fees"]=float(bt.state_values(0).fee)
        assert math.isclose(after-prior,.5,abs_tol=1e-8)
        assert report["native_fees"]>0
        report["lifecycle_probe_passed"]=True
    finally:
        bt.close()
        Path("hft-v13-probe.json").write_text(json.dumps(report,indent=2))
        print("V13_HFT_PROBE "+json.dumps(report))
if __name__=="__main__":main()
