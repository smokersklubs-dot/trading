import unittest
from market_v8.events import NS
from market_v9.scanner import Scanner,scan,rank_at
from market_v9.fixtures import scenario,START

class V9ScannerTests(unittest.TestCase):
    def test_rebound_and_fall(self):
        a=scan(scenario("BTC/USD","rebound"))
        b=scan(scenario("ETH/USD","fall"))
        self.assertTrue(a["complete"] and b["complete"])
        self.assertTrue(any("crash" in x["flags"] for x in a["rows"]))
        self.assertTrue(any("volume_anomaly" in x["flags"] for x in a["rows"]))
        self.assertTrue(any(x["status"]=="candidate" and "rebound_candidate" in x["flags"] for x in a["rows"]))
        self.assertFalse(any(x["status"]=="candidate" for x in b["rows"]))
        self.assertTrue(any("fall_without_recovery" in x["reasons"] for x in b["rows"]))
        self.assertTrue(all(x["execution_allowed"] is False for x in a["rows"]+b["rows"]))
    def test_prefix_invariance(self):
        events=scenario("BTC/USD","rebound")
        full=scan(events)
        for n in (30,130,165):
            partial=scan(events[:n])
            self.assertEqual(partial["rows"],[r for r in full["rows"] if r["seq"]<=n])
            self.assertFalse(partial["complete"])
    def test_stale_and_wide(self):
        for mode,reason in (("stale","stale_book"),("wide","wide_spread")):
            r=scan(scenario("BTC/USD",mode))
            self.assertTrue(any(reason in x["reasons"] for x in r["rows"]))
            self.assertFalse(any(x["status"]=="candidate" for x in r["rows"]))
    def test_invalid_checksum_latches(self):
        r=scan(scenario("BTC/USD","bad_checksum"))
        self.assertFalse(r["complete"])
        self.assertEqual(r["fatal"],"invalid_book_checksum_or_snapshot")
        self.assertFalse(any(x["status"]=="candidate" for x in r["rows"]))
    def test_gap_excluded(self):
        a=scan(scenario("BTC/USD","gap"))
        b=scan(scenario("ETH/USD","fall"))
        self.assertFalse(a["complete"])
        self.assertIn("capture_gap",a["rows"][-1]["reasons"])
        rank=rank_at([a,b],START+54*NS+500_000_000)
        self.assertEqual(rank["ranked"],[])
        self.assertIn({"symbol":"BTC/USD","reason":"incomplete_capture"},rank["excluded"])
    def test_synced_ranking(self):
        a=scan(scenario("BTC/USD","rebound"));b=scan(scenario("ETH/USD","fall"))
        rank=rank_at([a,b],START+54*NS+500_000_000)
        self.assertEqual([x["symbol"] for x in rank["ranked"]],["BTC/USD"])
        self.assertEqual(rank["excluded"],[{"symbol":"ETH/USD","reason":"latest_observation_refused"}])
        self.assertFalse(rank_at([a,b],START+73*NS)["ranked"])
    def test_sequence_and_identity(self):
        events=scenario("BTC/USD","rebound")
        with self.assertRaises(ValueError):scan(events[:4]+events[5:])
        with self.assertRaises(ValueError):scan(events+[events[-1]])
        bad=events.copy();bad[3]={**bad[3],"symbol":"ETH/USD"}
        with self.assertRaises(ValueError):scan(bad)
    def test_trade_silence_restarts_warmup(self):
        events=scenario("BTC/USD","rebound")
        s=Scanner()
        for e in events[:121]:s.consume(e)
        e=events[121].copy();e["recv_ns"]+=10*NS
        if e["event_ns"] is not None:e["event_ns"]+=10*NS
        s.consume(e)
        # Next trade with a later observation timestamp (maintain local sequence).
        t=events[122].copy();t["recv_ns"]+=10*NS
        if t["event_ns"] is not None:t["event_ns"]+=10*NS
        s.consume(t)
        self.assertTrue(any("trade_silence_reset" in x["reasons"] for x in s.rows))
        self.assertIn("insufficient_contiguous_history",s.rows[-1]["reasons"])
