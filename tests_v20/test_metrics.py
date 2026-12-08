import math,unittest
from market_v20.tournament import simulate,regimes,performance,equity_curve,SYMBOLS,DAY,INITIAL

def rows(closes):
    # Fictional fixture: open of bar i equals close of bar i-1.
    out=[];prev=closes[0]
    for i,c in enumerate(closes):
        out.append((1704067200+i*DAY,prev,max(prev,c)+.1,min(prev,c)-.1,c,10.));prev=c
    return out

class MetricTests(unittest.TestCase):
    def test_round_trips_reconcile_with_ending_equity(self):
        closes=[100,100,110,110,100,100,120,120,90,90]*6
        series={s:rows(closes) for s in SYMBOLS}
        # Enter on even bars, exit on odd bars: many closed round trips.
        sig={s:{"x":bytearray([1 if i%2==0 else 0 for i in range(len(closes))])} for s in SYMBOLS}
        r=simulate(series,sig,{"a":"x"},1,len(closes),(10,5),regimes(series["BTC"],1440))
        m=r["metrics"]
        self.assertEqual(m["closed_trades"],r["orders"]//2)
        self.assertAlmostEqual(INITIAL+m["net_trade_pnl_eur"],r["ending_eur"],places=6)
        self.assertEqual(m["winning_trades"]+m["losing_trades"]+m["flat_trades"],m["closed_trades"])
        self.assertAlmostEqual(m["expectancy_eur"],m["net_trade_pnl_eur"]/m["closed_trades"],places=9)
        self.assertGreater(m["profit_factor"],0)

    def test_no_trades_reports_missing_not_zero(self):
        closes=[100+i for i in range(40)]
        series={s:rows(closes) for s in SYMBOLS}
        sig={s:{"x":bytearray(len(closes))} for s in SYMBOLS}
        r=simulate(series,sig,{"a":"x"},1,len(closes),(10,5),regimes(series["BTC"],1440))
        m=r["metrics"]
        self.assertEqual(m["closed_trades"],0)
        for k in ("win_rate_pct","profit_factor","expectancy_eur","sharpe_annualized","sortino_annualized"):
            self.assertIsNone(m[k],k)

    def test_ratios_known_values(self):
        p=performance([.01,-.01,.02,-.02,.03]*40,[10.,-5.,0.])
        self.assertAlmostEqual(p["profit_factor"],2.)
        self.assertAlmostEqual(p["win_rate_pct"],100/3)
        mean=.006;sd=math.sqrt(sum((x-mean)**2 for x in [.01,-.01,.02,-.02,.03])/5)
        self.assertAlmostEqual(p["sharpe_annualized"],mean/sd*math.sqrt(365))
        down=math.sqrt((.01**2+.02**2)/5)
        self.assertAlmostEqual(p["sortino_annualized"],mean/down*math.sqrt(365))
        self.assertIsNone(performance([.01]*200,[1.,2.])["profit_factor"])  # no losses: undefined, not infinite
        self.assertIsNone(performance([.01]*200,[1.])["sharpe_annualized"])  # zero variance

    def test_equity_curve_rebuilds_daily_compounding(self):
        self.assertEqual(equity_curve([]),[INITIAL])
        self.assertAlmostEqual(equity_curve([.1,-.5])[-1],INITIAL*1.1*.5)
        c=equity_curve([.001]*500,points=120)
        self.assertLessEqual(len(c),121);self.assertEqual(c[0],INITIAL)
        self.assertAlmostEqual(c[-1],INITIAL*1.001**500,places=6)


if __name__=="__main__":unittest.main()
