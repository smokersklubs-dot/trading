import unittest
from decimal import Decimal as D
from reporting.report import build,window,markdown,from_v12_view
from quant_studio import multi_bot_v12 as m

DAY0=1796601600  # 2026-12-07T00:00:00Z
def snap(ts,eq,fees="0",cash=None,source="synthetic_fixture",**kw):
    return {"ts":ts,"source":source,"initial_eur":"10000","equity_eur":eq,"cash_eur":cash or eq,"fees_eur":fees,**kw}

class ReportTests(unittest.TestCase):
    def test_window(self):
        self.assertEqual(window("daily","2026-12-07"),(DAY0,DAY0+86400))
        self.assertEqual(window("weekly","2026-12-07"),(DAY0-6*86400,DAY0+86400))
        s,e=window("monthly","2026-12-07");self.assertEqual((e-s)//86400,31)
        s,e=window("monthly","2027-02-10");self.assertEqual((e-s)//86400,28)

    def test_no_data_is_not_zero(self):
        r=build([],"daily","2026-12-07")
        self.assertEqual(r["data_status"],"no_data")
        for f in ("period_pnl_eur","cumulative_pnl_eur","current_equity_eur","period_fees_eur"):
            self.assertIsNone(r[f])
        self.assertIn("not available",markdown(r))
        self.assertNotIn("| 0 |",markdown(r))

    def test_equity_series_is_observed_snapshots_only(self):
        snaps=[snap(DAY0,"10000"),snap(DAY0+3600,"9990","1"),snap(DAY0+90000,"9000","2")]
        r=build(snaps,"daily","2026-12-07")
        self.assertEqual([x["ts"] for x in r["equity_series"]],[DAY0,DAY0+3600])
        self.assertEqual(r["equity_series"][-1],{"ts":DAY0+3600,"equity_eur":"9990","fees_eur":"1"})
        self.assertEqual(build([],"daily","2026-12-07")["equity_series"],[])

    def test_missing_baseline(self):
        r=build([snap(DAY0+3600,"10050")],"daily","2026-12-07",now=DAY0+4000)
        self.assertIsNone(r["period_pnl_eur"]);self.assertEqual(r["cumulative_pnl_eur"],"50")
        self.assertEqual(r["data_status"],"partial")

    def test_period_and_cumulative(self):
        s=[snap(DAY0-60,"10100","3"),snap(DAY0+80000,"10040","5.5")]
        r=build(s,"daily","2026-12-07",now=DAY0+80100,services={"api":"ok"},research=[])
        self.assertEqual(r["period_pnl_eur"],"-60");self.assertEqual(r["cumulative_pnl_eur"],"40")
        self.assertEqual(r["period_fees_eur"],"2.5");self.assertEqual(r["data_status"],"complete")
        self.assertFalse(r["execution_allowed"]);self.assertTrue(r["source_is_simulation"])

    def test_missing_sections_make_report_partial(self):
        s=[snap(DAY0-60,"10100","3"),snap(DAY0+80000,"10040","5.5")]
        r=build(s,"daily","2026-12-07",now=DAY0+80100)
        self.assertEqual(r["data_status"],"partial")
        self.assertEqual({m["field"] for m in r["missing"]},{"services","ai_research"})

    def test_stale_and_guards(self):
        r=build([snap(DAY0-60,"10000"),snap(DAY0+60,"10000")],"daily","2026-12-07",now=DAY0+86000)
        self.assertEqual(r["data_status"],"stale")
        with self.assertRaises(ValueError): build([snap(DAY0,"1"),snap(DAY0,"1")],"daily","2026-12-07")
        with self.assertRaises(ValueError): build([snap(DAY0,"1"),snap(DAY0+1,"1",source="real_time_paper")],"daily","2026-12-07")
        with self.assertRaises(ValueError): build([snap(DAY0,"1",cash="-1")],"daily","2026-12-07")
        with self.assertRaises(ValueError): build([{**snap(DAY0,"1"),"source":"unlabelled"}],"daily","2026-12-07")

    def test_v12_shared_wallet_integration(self):
        s=m.new_state()
        for i,(sym,strat) in enumerate((("BTC/USD","trend_continuation"),("ETH/USD","scalp_v9"))):
            s,_=m.control(s,"create_bot",{"id":f"b{i}","name":f"Bot {i}","strategy":strat,"symbol":sym,"allocation_bps":800,"priority":10-i})
            s,_=m.control(s,"activate",bot_id=f"b{i}")
        s,_=m.control(s,"start")
        snaps=[from_v12_view(m.view(s),DAY0-10)];events=[]
        for k in range(6):
            s,rows=m.control(s,"advance",count=12);events+=rows
            snaps.append(from_v12_view(m.view(s),DAY0+1000*(k+1),events=rows))
        r=build(snaps,"daily","2026-12-07",now=DAY0+7000)
        v=m.view(s)
        self.assertEqual(D(r["current_equity_eur"]),D(v["equity"]))
        self.assertEqual(D(r["period_pnl_eur"]),D(v["equity"])-D("10000"))
        self.assertEqual(D(r["period_fees_eur"]),D(v["fees"]))
        self.assertEqual(r["orders"],sum(1 for e in events if e["kind"] in ("buy_fill","sell_fill")))
        self.assertEqual(r["refused_opportunities"],sum(1 for e in events if e["kind"]=="refused"))
        # Bot P&L ranking reconciles with total P&L (single shared wallet, no double counting).
        self.assertEqual(sum(D(b["cumulative_pnl_eur"]) for b in r["bot_ranking"]),D(v["equity"])-D("10000"))

if __name__=="__main__":unittest.main()
