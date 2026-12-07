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
    bt=h.HashMapMarketDepthBacktest([asset]);checks=[]
    try:
        assert bt.elapse(300_000_000)==0
        assert math.isclose(bt.depth(0).best_bid,100)
        assert bt.submit_buy_order(0,1,100.,1.,h.GTX,h.LIMIT,True)==0
        assert bt.orders(0).get(1).status==h.NEW
        # A separate passive order below the market is cancelled before eligible trades.
        assert bt.submit_buy_order(0,2,99.,.5,h.GTC,h.LIMIT,True)==0
        assert bt.cancel(0,2,True)==0
        assert bt.orders(0).get(2).status==h.CANCELED
        def at(offset):
            now=int(bt.current_timestamp);target=START+int(offset*NS)
            assert target>now,(target,now)
            assert bt.elapse(target-now)==0
            return float(bt.position(0))
        p1=at(2.3);checks.append(p1)
        p2=at(3.3);checks.append(p2)
        p3=at(4.3);checks.append(p3)
        p5=at(5.3);checks.append(p5)
        assert abs(p1)<1e-8,checks
        assert all(0<=x<=1.00000001 for x in checks) and checks==sorted(checks),checks
        assert any(0<x<1 for x in checks),checks
        assert math.isclose(p5,1,abs_tol=1e-8),checks
        assert bt.orders(0).get(1).status==h.FILLED
        assert bt.submit_buy_order(0,3,101.,.5,h.GTC,h.LIMIT,True)==0
        p4=at(6.3)
        assert math.isclose(p4,1.5,abs_tol=1e-8),p4
        fees=float(bt.state_values(0).fee)
        assert fees>0
    finally:bt.close()
    r={"version":version("hftbacktest"),"source":"synthetic_fixture","queue_model":"risk_adverse","exchange_model":"partial_fill",
       "passive_positions_after_prints":checks,"passive_partial_position":next(x for x in checks if 0<x<1),"passive_final_position":p5,
       "cancel_confirmed":True,"position_after_marketable_limit":p4,"native_fees":fees,
       "native_v13_fill_parity":False,"live_orders":False}
    Path("hft-v13-probe.json").write_text(json.dumps(r,indent=2))
    print("V13_HFT_PROBE "+json.dumps(r))
if __name__=="__main__":main()
