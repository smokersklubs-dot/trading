import unittest,json
from dataclasses import replace
from unittest.mock import patch
from paper_engine import Candle,simulate
from quant_studio.advanced import fixture
from quant_studio.performance_audit import audit_market,trade_metrics
from quant_studio.experiment_gate import prepare,execute
from quant_studio.kraken_history import normalize_archive,normalize_rest,sync

H=3600000
class F06Tests(unittest.TestCase):
    def test_trace_open_and_parity(self):
        bars=[Candle(0,100,100),Candle(H,100,100),Candle(2*H,20,20)]
        cfg=dict(signal=lambda c,h:True,warmup=1,fee=0,slippage=0)
        ref=simulate(bars,**cfg);aud=simulate(bars,audit=True,**cfg)
        e=aud.pop("risk_event")
        self.assertEqual(ref,aud);self.assertEqual(e["stage"],"open");self.assertEqual(e["ts"],2*H)
        self.assertAlmostEqual(e["drawdown_pct"],8.)
    def test_trace_close(self):
        bars=[Candle(0,100,100),Candle(H,100,20),Candle(2*H,20,20)]
        r=simulate(bars,audit=True,signal=lambda c,h:True,warmup=1,fee=0,slippage=0)
        self.assertEqual(r["risk_event"]["stage"],"close")
        self.assertEqual(r["risk_event"]["ts"],H)
    def test_profit_factor(self):
        o=[{"side":"BUY","qty":1,"price":100,"fee":1},{"side":"SELL","qty":1,"price":112,"fee":1},
           {"side":"BUY","qty":1,"price":100,"fee":1},{"side":"SELL","qty":1,"price":97,"fee":1},
           {"side":"BUY","qty":1,"price":100,"fee":1}]
        m=trade_metrics(o);self.assertEqual(m["closed_trades"],2)
        self.assertEqual(m["profit_factor"],2);self.assertTrue(m["open_trade_excluded"])
        self.assertIsNone(trade_metrics([])["profit_factor"])
    def test_audit_fixed_rules(self):
        from quant_studio.lab import ranking
        b=fixture(100);a=audit_market(b,H);rows={x["id"]:x for x in ranking(b,H)}
        self.assertEqual(len(a["runs"]),20)
        for x in a["runs"]:
            self.assertEqual(x["return_pct"],rows[x["id"]]["return_pct"])
            self.assertEqual(x["halted"],rows[x["id"]]["halted"])
            self.assertEqual(x["sharpe_per_bar"],rows[x["id"]]["sharpe_per_bar"])
    def test_development_gate(self):
        b=fixture(120);spec={"id":"test","scope":"development_only","hypothesis":"synthetic test","train":60,"test":30,"periods":[14],"candidates":[{"id":"a","entry":{"mode":"all","rules":[["close",">",0]]},"exit":{"mode":"all","rules":[["close","<",0]]}}]}
        cutoff=120*H
        _,req=prepare(spec,b,H,cutoff)
        with self.assertRaises(ValueError):execute(spec,b,H,cutoff,{})
        with self.assertRaises(ValueError):prepare(spec,fixture(121),H,cutoff)
        approval={"request":req,"operator_reference":"CI fixture only","decision":"approved_for_development_simulation"}
        result=execute(spec,b,H,cutoff,approval)
        self.assertEqual(result["results"][0]["fold_count"],2)
        with self.assertRaises(ValueError):execute(spec|{"hypothesis":"changed"},b,H,cutoff,approval)
        with self.assertRaises(ValueError):execute(spec,[*b[:-1],replace(b[-1],volume=b[-1].volume+1)],H,cutoff,approval)
    def test_kraken_archive(self):
        raw=b"0,10,12,9,11,3,2\n3600,11,13,10,12,5,4\n"
        b=normalize_archive(raw,H,2*H);self.assertEqual(b[1].volume,5)
        with self.assertRaises(ValueError):normalize_archive(raw.replace(b"3600",b"7200"),H,4*H)
    def test_kraken_rest_closed(self):
        pair="XXBTZUSD";raw=json.dumps({"error":[],"result":{pair:[[0,"10","12","9","11","10","3",2],[3600,"11","13","10","12","12","5",4]],"last":3600}}).encode()
        b=normalize_rest(raw,pair,H,H)
        self.assertEqual(len(b),1);self.assertEqual(b[0].volume,3)
        with self.assertRaises(ValueError):normalize_rest(raw,pair,H,5*H)
    @patch.dict("os.environ",{},clear=True)
    def test_network_disabled(self):
        with patch("quant_studio.kraken_history.urlopen") as network:
            with self.assertRaises(ValueError):sync(None,"unused")
            network.assert_not_called()
