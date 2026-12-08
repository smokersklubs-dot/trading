"""Daily risk regression tests using only deterministic fictional portfolios."""
import copy
import os
import tempfile
import unittest
from decimal import Decimal as D

from trader import config, portfolio as pf, risk, store


def new_state():
    p=pf.new("10000")
    pf.mark(p,{"BTC":100,"ETH":10})
    return {
        "portfolio":p,"peak":"10000","max_drawdown_pct":"0",
        "day":None,"day_start_equity":"10000","daily_block":False,
        "halt":None,"kill":False,
        "bots":{
            "trend":{"status":"active"},
            "quarantined":{"status":"disabled","disabled_reason":"drift_consecutive_losses"},
        },
    }


def carried_position(state):
    """A fictional 30% BTC allocation acquired before the test's first day."""
    pf.buy(state["portfolio"],"trend","BTC",100,D("3000"),0,0,1)
    pf.mark(state["portfolio"],{"BTC":100,"ETH":10})


class DailyRiskTests(unittest.TestCase):
    def setUp(self):
        self.cfg=config.build("synthetic_fixture",1440)

    def close(self,state,price,day,events):
        pf.mark(state["portfolio"],{"BTC":price,"ETH":10})
        risk.evaluate_close(state,self.cfg,events,day)

    def test_daily_bar_counts_its_first_close_loss_at_the_exact_limit(self):
        state=new_state();carried_position(state);events=[]
        risk.begin_day(state,"2026-01-02")
        self.close(state,90,"2026-01-02",events)
        self.assertEqual(D(state["day_start_equity"]),D("10000"))
        self.assertEqual(pf.equity(state["portfolio"]),D("9700"))
        self.assertTrue(state["daily_block"])
        self.assertIsNone(state["halt"])
        self.assertEqual(events,[{"kind":"risk_block","reason":"daily_loss_limit"}])
        self.assertEqual(risk.entry_refusal(state,self.cfg,"trend","BTC",None,True),"daily_loss_limit")

    def test_intraday_first_bar_loss_latches_through_recovery(self):
        state=new_state();carried_position(state);events=[]
        risk.begin_day(state,"2026-01-02")
        self.close(state,89,"2026-01-02",events)
        risk.begin_day(state,"2026-01-02")
        self.close(state,100,"2026-01-02",events)
        self.assertEqual(D(state["day_start_equity"]),D("10000"))
        self.assertTrue(state["daily_block"])
        self.assertEqual(len(events),1)

    def test_intraday_losses_accumulate_from_the_previous_close(self):
        state=new_state();carried_position(state);events=[]
        risk.begin_day(state,"2026-01-02")
        self.close(state,95,"2026-01-02",events)
        self.assertFalse(state["daily_block"])
        risk.begin_day(state,"2026-01-02")
        self.close(state,90,"2026-01-02",events)
        self.assertTrue(state["daily_block"])
        self.assertEqual(D(state["day_start_equity"]),D("10000"))

    def test_overnight_gap_and_sale_are_measured_against_previous_close(self):
        state=new_state();carried_position(state);events=[]
        risk.begin_day(state,"2026-01-01")
        self.close(state,110,"2026-01-01",events)
        risk.begin_day(state,"2026-01-02")
        # A next-open fictional exit retains the whole overnight drop in equity.
        pf.sell(state["portfolio"],"trend","BTC",90,10,5,2,"rule_exit")
        self.close(state,90,"2026-01-02",events)
        self.assertEqual(D(state["day_start_equity"]),D("10300"))
        self.assertLess(pf.equity(state["portfolio"]),D("9700"))
        self.assertTrue(state["daily_block"])
        self.assertEqual(state["portfolio"]["positions"],{})

    def test_first_fill_fees_and_slippage_count_even_with_flat_prices(self):
        for fee,slippage in ((200,0),(0,200),(200,200)):
            with self.subTest(fee_bps=fee,slippage_bps=slippage):
                state=new_state();events=[]
                # This test tightens the daily cap; no production limit changes.
                cfg=config.build("synthetic_fixture",60,{"daily_loss_limit":"0.001"})
                risk.begin_day(state,"2026-01-02")
                pf.buy(state["portfolio"],"trend","BTC",100,D("1000"),fee,slippage,2)
                pf.mark(state["portfolio"],{"BTC":100,"ETH":10})
                risk.evaluate_close(state,cfg,events,"2026-01-02")
                with pf.ctx():
                    loss=D("10000")-pf.equity(state["portfolio"])
                    costs=D(state["portfolio"]["fees"])+D(state["portfolio"]["slippage"])
                self.assertEqual(loss,costs)
                self.assertGreater(loss,D("10"))
                self.assertTrue(state["daily_block"])

    def test_new_day_resets_only_daily_block_and_uses_previous_equity(self):
        state=new_state();carried_position(state);events=[]
        risk.begin_day(state,"2026-01-02")
        self.close(state,50,"2026-01-02",events)
        self.assertEqual(state["halt"],"global_drawdown")
        self.assertTrue(state["daily_block"])
        state["kill"]=True
        before=copy.deepcopy(state)
        risk.begin_day(state,"2026-01-03")
        self.assertEqual(D(state["day_start_equity"]),D("8500"))
        self.assertFalse(state["daily_block"])
        for key in state.keys()-{"day","day_start_equity","daily_block"}:
            self.assertEqual(state[key],before[key],key)
        self.assertEqual(risk.entry_refusal(state,self.cfg,"trend","BTC",None,True),"operator_kill_switch")
        state["kill"]=False
        self.assertEqual(risk.entry_refusal(state,self.cfg,"trend","BTC",None,True),"global_halted")
        self.close(state,50,"2026-01-03",events)
        self.assertFalse(state["daily_block"])
        self.assertEqual(sum(e["kind"]=="global_halt" for e in events),1)

    def test_restart_preserves_daily_reference_and_an_existing_block(self):
        for closed_price,blocked in ((95,False),(89,True)):
            with self.subTest(blocked=blocked),tempfile.TemporaryDirectory() as directory:
                state=new_state();carried_position(state);events=[]
                risk.begin_day(state,"2026-01-02")
                self.close(state,closed_price,"2026-01-02",events)
                path=os.path.join(directory,"risk.db")
                db=store.Store(path)
                try:
                    db.acquire_writer()
                    db.commit(100,state,[],expected_cursor=None)
                finally:
                    db.close()
                db=store.Store(path)
                try:
                    db.acquire_writer()
                    cursor,restored=db.load()
                finally:
                    db.close()
                self.assertEqual(cursor,100)
                self.assertEqual(restored,state)
                risk.begin_day(restored,"2026-01-02")
                self.assertEqual(D(restored["day_start_equity"]),D("10000"))
                self.assertEqual(restored["daily_block"],blocked)
                resumed_events=[]
                self.close(restored,90,"2026-01-02",resumed_events)
                self.assertTrue(restored["daily_block"])
                self.assertEqual(len(resumed_events),0 if blocked else 1)

    def test_close_without_begin_day_is_rejected_without_state_mutation(self):
        for saved_day,close_day in ((None,"2026-01-02"),(None,None),("2026-01-01","2026-01-02")):
            with self.subTest(saved_day=saved_day,close_day=close_day):
                state=new_state();state["day"]=saved_day
                before=copy.deepcopy(state);events=[]
                with self.assertRaisesRegex(ValueError,"begin_day"):
                    risk.evaluate_close(state,self.cfg,events,close_day)
                self.assertEqual(state,before)
                self.assertEqual(events,[])

    def test_day_regression_and_invalid_dates_cannot_reset_the_daily_block(self):
        state=new_state();carried_position(state)
        risk.begin_day(state,"2026-01-02")
        self.close(state,90,"2026-01-02",[])
        for day in ("2026-01-01",None,"2026-02-30","20260103"):
            with self.subTest(day=day):
                before=copy.deepcopy(state)
                with self.assertRaises(ValueError):risk.begin_day(state,day)
                self.assertEqual(state,before)


if __name__=="__main__":unittest.main()
