"""The tournament cash ledger uses the robot's Decimal conventions (audit 2026-12, item 2).

A fill computed by the offline tournament must equal, to the last digit, the fill the
paper robot's wallet (trader/portfolio.py) books for the same price, budget and costs.
"""
import json,unittest
from decimal import Decimal as D
from market_v18.alpha import digest
from market_v20.tournament import simulate,regimes,run,SYMBOLS,INITIAL,ENGINE,ACCOUNTING
from market_v20.fixtures import fixture,known_effect,spec
from trader import portfolio as pf

def one_round_trip(r):
    sig={s:{"x":bytearray(len(r[s]))} for s in SYMBOLS}
    for s in SYMBOLS:sig[s]["x"][60]=1
    return sig

class DecimalLedgerTests(unittest.TestCase):
    def test_round_trip_matches_robot_wallet_exactly(self):
        r=fixture();cost=(10,5)
        a=simulate(r,one_round_trip(r),{"a":"x"},50,100,cost,regimes(r["BTC"],1440))
        p=pf.new(INITIAL)
        for s in sorted(SYMBOLS):
            self.assertIsNotNone(pf.buy(p,"a",s,r[s][60][1],INITIAL/2,*cost,60))
        for s in sorted(SYMBOLS):
            self.assertIsNotNone(pf.sell(p,"a",s,r[s][61][1],*cost,61,"exit"))
        exact=a["ledger_exact"]
        self.assertEqual(exact["accounting"],ACCOUNTING)
        self.assertEqual(D(exact["ending_eur"]),D(p["cash"]))
        self.assertEqual(D(exact["fees_eur"]),D(p["fees"]))
        self.assertEqual(D(exact["slippage_eur"]),D(p["slippage"]))
        self.assertEqual(D(exact["net_trade_pnl_eur"]),D(p["realized"]))
        self.assertEqual(a["orders"],p["orders"])
        self.assertEqual(a["ending_eur"],float(D(p["cash"])))

    def test_quantities_are_floored_never_rounded_up(self):
        # A buy never spends more than its budget: the floored quantity leaves at most
        # one 1e-8 unit of dust per position in cash, never a negative balance.
        r=fixture()
        a=simulate(r,one_round_trip(r),{"a":"x"},50,100,(0,0),regimes(r["BTC"],1440))
        dust=sum(r[s][60][1]*1e-8 for s in SYMBOLS)
        self.assertGreaterEqual(a["min_cash_eur"],0)
        self.assertLessEqual(a["min_cash_eur"],dust)

    def test_full_run_reconciles_and_stays_json_safe(self):
        r=known_effect();p=spec(r);a=run(p,digest(p),r,synthetic=True)
        self.assertEqual(a["engine"],ENGINE)
        json.dumps(a,allow_nan=False)
        for x in [a["ensemble"]["normal"],a["ensemble"]["stress"],a["benchmark_stress"]]+[y["stress"] for y in a["forward_selected_only"]]:
            self.assertEqual(D(x["ledger_exact"]["ending_eur"]),D(INITIAL)+D(x["ledger_exact"]["net_trade_pnl_eur"]))
            self.assertIsInstance(x["ending_eur"],float)
            self.assertIsInstance(x["metrics"]["net_trade_pnl_eur"],float)

if __name__=="__main__":unittest.main()
