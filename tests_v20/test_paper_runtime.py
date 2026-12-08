import json,sqlite3,tempfile,unittest
from pathlib import Path
from decimal import Decimal as D
from market_v20.paper_runtime import *

class PersistentPaperTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.c=demo_config()
    def tearDown(self): self.tmp.cleanup()
    def test_end_to_end_and_restart(self):
        r=fixture()
        with Paper(self.root/"one.db",self.c,r) as p:
            a=p.run(200);self.assertTrue(a["complete"])
        with Paper(self.root/"split.db",self.c,r) as p:
            p.run(33)
        with Paper(self.root/"split.db",self.c,r) as p:
            b=p.run(200)
            self.assertEqual(a,b);self.assertEqual(b,p.run(1))
            self.assertGreater(b["orders"],4)
            self.assertEqual(b["event_counts"]["paper_fill"],b["orders"])
            self.assertGreater(D(b["fees_eur"]),0)
            self.assertGreaterEqual(D(b["cash_eur"]),0)
            self.assertFalse(b["live_orders"]);self.assertFalse(b["promotion_allowed"])
            self.assertEqual(D(b["net_pnl_eur"]),D(b["realized_eur"])+D(b["unrealized_eur"]))
    def test_gap_and_session(self):
        r=fixture()
        with Paper(self.root/"x.db",self.c,r) as p: p.run(1)
        r2=fixture();r2["BTC"].pop(55)
        with self.assertRaises(ValueError): Paper(self.root/"other.db",self.c,r2)
        r3=fixture();x=r3["ETH"][-1];r3["ETH"][-1]=(x[0],x[1],x[2]*2,x[3],x[4],x[5])
        with self.assertRaisesRegex(ValueError,"Session"): Paper(self.root/"x.db",self.c,r3)
    def test_causal(self):
        r=fixture();r2=fixture()
        for s in SYMBOLS:
            for i in range(60,150):
                x=r2[s][i];r2[s][i]=(x[0],x[1]*2,x[2]*2,x[3]*2,x[4]*2,x[5])
        with Paper(self.root/"a.db",self.c,r) as a,Paper(self.root/"b.db",self.c,r2) as b:
            a.run(11);b.run(11)
            self.assertEqual(a.db.execute("SELECT * FROM events").fetchall(),b.db.execute("SELECT * FROM events").fetchall())
    def test_transaction_rollback(self):
        r=fixture()
        with Paper(self.root/"rollback.db",self.c,r) as p:
            before=p.report()
            p.db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'test failure'); END")
            with self.assertRaises(sqlite3.IntegrityError): p.tick()
            self.assertEqual(before,p.report())
            p.db.execute("DROP TRIGGER fail_event")
            self.assertTrue(p.tick())
    def test_risk_gap(self):
        r=fixture()
        for s in SYMBOLS:
            for i in range(55,150):
                x=r[s][i];r[s][i]=(x[0],x[1]*.1,x[2]*.1,x[3]*.1,x[4]*.1,x[5])
        with Paper(self.root/"risk.db",self.c,r) as p:
            a=p.run(200);self.assertTrue(a["halted"]);self.assertFalse(a["positions"])
            self.assertEqual(a["halt_reason"],"drawdown")
    def test_source_and_config_fences(self):
        with self.assertRaises(ValueError): config({"trend":"momentum:8"},60,(10,5),"live")
        with self.assertRaises(ValueError): config({"trend":"rsi_reversion:8"},60,(10,5),"synthetic_fixture")
        with self.assertRaises(ValueError): validate_config({**self.c,"live_orders":True})
    def test_checkpoint_corruption(self):
        r=fixture()
        with Paper(self.root/"corrupt.db",self.c,r) as p:
            p.run(1);p.db.execute("UPDATE checkpoint SET sha='broken'")
            with self.assertRaisesRegex(ValueError,"checkpoint"): p.report()
    def test_exposure_and_quarantine(self):
        from market_v20 import paper_runtime as m
        r=fixture();c=config({b:next(x["id"] for x in catalog() if x["bot"]==b) for b in set(x["bot"] for x in catalog())},1440,(10,5),"synthetic_fixture")
        s=initial(c)
        with localcontext() as ctx:
            ctx.prec=50
            # Deliberate all-entry fixture tests arbitration rather than market alpha.
            from unittest.mock import patch
            with patch.object(m,"signal",return_value=3):
                ev=advance(c,r,s)
            exp=exposures(s,{a:dec(r[a][WARMUP][1]) for a in SYMBOLS})
            self.assertLessEqual(sum(exp.values()),D("6000"))
            self.assertTrue(any(x["kind"]=="refusal" for x in ev))
            for bot in s["bots"].values(): bot["quarantined"]=True
            ev=advance(c,r,s)
            self.assertFalse(s["positions"])
            self.assertFalse(any(x.get("side")=="buy" for x in ev))
if __name__=="__main__":unittest.main()
