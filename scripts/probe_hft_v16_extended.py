"""Additional native synthetic order accounting gates. Failure remains a blocker."""
import json,math
from pathlib import Path
import hftbacktest as h
from hftbacktest.order import PARTIALLY_FILLED,IOC
from market_v8.events import NS,Envelope
from market_v8.book import crc
from market_v10.hft_adapter import convert
from scripts.probe_hft_v13 import fixture,START

def engine(events):
    data,_=convert(events)
    asset=(h.BacktestAsset().data(data).linear_asset(1.).constant_order_latency(100_000_000,100_000_000)
        .risk_adverse_queue_model().partial_fill_exchange().trading_value_fee_model(0.001,0.001)
        .tick_size(.0001).lot_size(.0001))
    return h.HashMapMarketDepthBacktest([asset])
def at(bt,sec):
    delta=START+int(sec*NS)-int(bt.current_timestamp)
    assert delta>0 and bt.elapse(delta)==0
def account(bt):
    s=bt.state_values(0)
    return {"position":float(bt.position(0)),"balance":float(s.balance),"fees":float(s.fee),"num_trades":int(s.num_trades)}
def equal(r,position,balance,fees):
    return all(math.isclose(r[k],v,abs_tol=1e-8) for k,v in (("position",position),("balance",balance),("fees",fees)))
def multilevel():
    e=Envelope("synthetic_fixture","BTC/USD");out=[e.make("start",START,{"reason":"connected"})]
    bids=[["99.9900","5.0000"]];asks=[["100.0400","1.0000"],["100.0500","1.0000"],["100.0600","1.0000"]]
    out.append(e.make("book_snapshot",START+1_000_000,{"bids":bids,"asks":asks,"checksum":crc(asks,bids)},START))
    for i in range(1,9):
        t=START+i*NS
        out.append(e.make("trade",t+1_000_000,{"trade_id":i,"price":"100.0400","qty":"0.1000","side":"buy"},t))
    out.append(e.make("end",START+9*NS,{"reason":"completed"}));return out
def main():
    report={"scope":"synthetic_only","promotion_allowed":False,"tests":{}}
    bt=engine(fixture())
    try:
        assert bt.elapse(300_000_000)==0
        assert bt.submit_buy_order(0,1,100.,2.,h.GTX,h.LIMIT,True)==0
        at(bt,3.3);before=account(bt)
        assert bt.orders(0).get(1).status==PARTIALLY_FILLED
        assert bt.cancel(0,1,True)==0
        at(bt,4.3);after=account(bt)
        report["tests"]["partial_then_cancel"]={"before":before,"after":after,"passed":equal(before,.4,-40,.04) and before==after and bt.orders(0).get(1).status==h.CANCELED}
    finally:bt.close()
    bt=engine(multilevel())
    try:
        assert bt.elapse(300_000_000)==0
        assert bt.submit_buy_order(0,1,100.06,2.5,IOC,h.LIMIT,True)==0
        at(bt,1.3);actual=account(bt)
        report["tests"]["ioc_multilevel"]={"actual":actual,"expected":{"position":2.5,"balance":-250.12,"fees":.25012},"passed":equal(actual,2.5,-250.12,.25012)}
    finally:bt.close()
    report["passed"]=all(x["passed"] for x in report["tests"].values())
    Path("hft-v16-extended.json").write_text(json.dumps(report,indent=2))
    print("V16_HFT_EXTENDED "+json.dumps(report))
    assert report["passed"],"Native HFT broad execution accounting gate failed"
if __name__=="__main__":main()
