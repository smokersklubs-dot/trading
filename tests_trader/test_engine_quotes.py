"""Trader integration acceptance using fictional fixtures and disposable SQLite.

These are execution/persistence checks, not historical strategy performance.
No source acquisition, exchange connection, remote deployment or real orders.
"""
from copy import deepcopy
from decimal import Decimal as D
from pathlib import Path
import sqlite3
import tempfile
import unittest

from market_v20.fixtures import known_effect
from trader import config, engine, market, portfolio as pf, store
from trader.execution import INTENT_TTL, MAX_QUOTE_AGE


def synthetic_feed(series=None):
    return market.Feed("synthetic_fixture", 1440, series or known_effect(),
                       "Fictional quote integration acceptance")


def normalized_state(state):
    result = deepcopy(state)
    result.pop("created_at", None)  # Wall-clock construction time is not replay input.
    return result


def observed_quote(trader, *, stamp=None, seq=None, depth=1000):
    """Explicit fictional observations based on the already-closed fixture bar."""
    state = trader.state
    payload = {}
    for symbol in ("BTC", "ETH"):
        close = trader.feed.series[symbol][state["cursor_index"]][4]
        payload[symbol] = {"bid": close * .9995, "ask": close * 1.0005,
                           "bid_qty": depth, "ask_qty": depth}
    return {"source": "synthetic_fixture", "kind": "quote", "payload": payload,
            "seq": state["quote_seq"] + 1 if seq is None else seq,
            "observed_s": state["last_event_s"] + 1 if stamp is None else stamp}


class TraderQuoteIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def open_store(self, name="trader", readonly=False):
        result = store.Store(self.root / (name + ".db"), readonly=readonly)
        self.addCleanup(result.close)
        return result

    def session(self, name="trader", feed=None, mode="bid_ask_fixture"):
        feed = feed or synthetic_feed()
        persistence = self.open_store(name)
        cfg = config.build(feed.source, feed.interval_min, {"execution_mode": mode})
        return persistence, engine.Trader(persistence, feed, cfg)

    def all_events(self, persistence):
        return list(reversed(persistence.events(100000)))

    def fills(self, persistence):
        return [event for event in self.all_events(persistence)
                if event["kind"] in ("buy_fill", "sell_fill")]

    def contents(self, persistence):
        return {table: persistence.db.execute("SELECT * FROM " + table + " ORDER BY 1").fetchall()
                for table in ("meta", "state", "events", "snapshots", "reports", "controls")}

    def assert_replays_equal(self, first_store, first, second_store, second):
        self.assertEqual(normalized_state(first.state), normalized_state(second.state))
        self.assertEqual(self.all_events(first_store), self.all_events(second_store))
        self.assertEqual(first_store.snapshots(), second_store.snapshots())
        for kind in ("daily", "weekly", "monthly"):
            days = first_store.report_days(1000, kind=kind)
            self.assertEqual(days, second_store.report_days(1000, kind=kind))
            for day in days:
                self.assertEqual(first_store.report(kind, day), second_store.report(kind, day))

    def test_end_to_end_has_one_reconciled_ledger_and_only_later_quote_fills(self):
        persistence, trader = self.session()
        start = trader.state["cursor_index"] + 1
        processed = trader.run()
        self.assertEqual(processed, len(trader.feed) - start)
        self.assertFalse(trader.state["quote_due"])
        self.assertEqual(trader.state["quote_seq"], processed)
        self.assertEqual(persistence.load()[1], trader.state)
        fills = self.fills(persistence)
        self.assertGreater(len(fills), 0)
        ids = [fill["order_id"] for fill in fills]
        self.assertEqual(len(ids), len(set(ids)))
        p = trader.state["portfolio"]
        with pf.ctx():
            pf.reconcile(p)
            self.assertEqual(pf.equity(p), D(10000) + D(p["realized"]) + pf.unrealized(p))
            self.assertEqual(D(p["fees"]), sum((D(fill["fee"]) for fill in fills), D(0)))
            self.assertEqual(D(p["realized"]), sum((D(bot["realized"]) for bot in trader.state["bots"].values()), D(0)))
        self.assertEqual(p["orders"], len(fills))
        self.assertEqual(p["orders"], trader.state["stats"]["entries"] + trader.state["stats"]["exits"])
        for fill in fills:
            self.assertGreaterEqual(fill["intent_created_s"], fill["decision_basis_ts"] + trader.feed.step)
            self.assertGreaterEqual(fill["quote_observed_s"], fill["intent_created_s"] + 1)
            self.assertEqual(fill["ts"], fill["quote_observed_s"])
            self.assertEqual(fill["execution_model"], "synthetic_bid_ask")
        for snapshot in persistence.snapshots():
            self.assertEqual(snapshot["source"], "synthetic_fixture")
            self.assertEqual(D(snapshot["initial_eur"]), D(10000))
            self.assertGreaterEqual(D(snapshot["cash_eur"]), 0)
        view = engine.view(persistence)
        self.assertEqual(view["execution_mode"], "bid_ask_fixture")
        self.assertEqual(view["source"], "synthetic_fixture")
        self.assertFalse(view["execution_allowed"])
        self.assertFalse(view["real_money"])
        self.assertFalse(view["feed"]["connected_live"])

    def test_current_closed_bar_drives_decision_but_cannot_fill_itself(self):
        series = known_effect()
        changed = deepcopy(series)
        # Index 120 is the first decision bar after the unchanged 120-day warmup.
        for symbol in changed:
            ts, opening, _, _, _, volume = changed[symbol][120]
            changed[symbol][120] = (ts, opening, 100.2, 99.8, 100., volume)
        first_store, first = self.session("original", synthetic_feed(series))
        second_store, second = self.session("changed", synthetic_feed(changed))
        self.assertEqual(first.state["selection"], second.state["selection"])
        self.assertEqual(first.state["cursor_index"], 119)
        first.step(120)
        second.step(120)
        decisions = [e for e in self.all_events(first_store) if e["kind"] == "decision"]
        changed_decisions = [e for e in self.all_events(second_store) if e["kind"] == "decision"]
        self.assertTrue([e for e in decisions if e["intent"] == "buy"])
        self.assertFalse([e for e in changed_decisions if e["intent"] == "buy"])
        for decision in decisions:
            self.assertEqual(decision["decision_basis_ts"], series["BTC"][120][0])
            self.assertEqual(decision["ts"], series["BTC"][120][0] + first.feed.step)
            self.assertEqual(decision["fill_at"], "next_observed_quote")
        self.assertEqual(first.state["portfolio"]["orders"], 0)
        self.assertEqual(second.state["portfolio"]["orders"], 0)
        self.assertTrue(first.state["quote_due"])
        self.assertTrue(first.state["pending_intents"])

    def test_future_bars_cannot_change_processed_decisions_or_fills(self):
        series = known_effect()
        future = deepcopy(series)
        cut = 135
        for symbol in future:
            future[symbol] = future[symbol][:cut] + [
                (r[0], r[1] * 3, r[2] * 3, r[3] * 3, r[4] * 3, r[5] * 2)
                for r in future[symbol][cut:]]
        first_store, first = self.session("past", synthetic_feed(series))
        second_store, second = self.session("future", synthetic_feed(future))
        first.run(cut - 120)
        second.run(cut - 120)
        self.assertTrue(self.fills(first_store))
        self.assertEqual(first.state["cursor_index"], cut - 1)
        self.assert_replays_equal(first_store, first, second_store, second)

    def test_quote_commit_failure_restores_memory_wallet_controls_and_exact_retry(self):
        baseline_store, baseline = self.session("baseline")
        failed_store, failed = self.session("failed")
        for persistence, trader in ((baseline_store, baseline), (failed_store, failed)):
            trader.step(trader.state["cursor_index"] + 1)
            persistence.request("resume")
        event = observed_quote(failed)
        before_state = deepcopy(failed.state)
        before_tables = self.contents(failed_store)
        failed_store.db.execute("""CREATE TRIGGER acceptance_quote_failure BEFORE INSERT ON reports
            BEGIN SELECT RAISE(ABORT,'injected quote commit failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected quote commit"):
            failed.process_quote(event, now_s=event["observed_s"])
        self.assertEqual(failed.state, before_state)
        self.assertEqual(self.contents(failed_store), before_tables)
        self.assertFalse(failed_store.db.in_transaction)
        self.assertEqual([kind for _, kind, _ in failed_store.pending_controls()], ["resume"])
        failed_store.db.execute("DROP TRIGGER acceptance_quote_failure")
        failed.process_quote(event, now_s=event["observed_s"])
        baseline.process_quote(event, now_s=event["observed_s"])
        self.assertTrue(self.fills(failed_store))
        self.assertEqual(failed_store.pending_controls(), [])
        self.assertEqual(len([e for e in self.all_events(failed_store) if e["kind"] == "resumed"]), 1)
        self.assert_replays_equal(baseline_store, baseline, failed_store, failed)

    def test_next_open_commit_failure_also_restores_memory_controls_and_exact_retry(self):
        baseline_store, baseline = self.session("baseline", mode="next_open")
        failed_store, failed = self.session("failed", mode="next_open")
        for persistence, trader in ((baseline_store, baseline), (failed_store, failed)):
            trader.run(1)
            persistence.request("resume")
        i = failed.state["cursor_index"] + 1
        before_state = deepcopy(failed.state)
        before_tables = self.contents(failed_store)
        failed_store.db.execute("""CREATE TRIGGER acceptance_bar_failure BEFORE INSERT ON reports
            BEGIN SELECT RAISE(ABORT,'injected bar commit failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected bar commit"):
            failed.step(i)
        self.assertEqual(failed.state, before_state)
        self.assertEqual(self.contents(failed_store), before_tables)
        self.assertFalse(failed_store.db.in_transaction)
        failed_store.db.execute("DROP TRIGGER acceptance_bar_failure")
        failed.step(i)
        baseline.step(i)
        self.assertTrue(self.fills(failed_store))
        self.assertEqual(failed_store.pending_controls(), [])
        self.assert_replays_equal(baseline_store, baseline, failed_store, failed)

    def test_closed_bar_commit_failure_restores_pending_intents_and_control(self):
        baseline_store, baseline = self.session("baseline")
        failed_store, failed = self.session("failed")
        baseline_store.request("kill")
        failed_store.request("kill")
        i = failed.state["cursor_index"] + 1
        before_state = deepcopy(failed.state)
        before_tables = self.contents(failed_store)
        failed_store.db.execute("""CREATE TRIGGER acceptance_closed_bar_failure BEFORE INSERT ON snapshots
            BEGIN SELECT RAISE(ABORT,'injected closed bar failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected closed bar"):
            failed.step(i)
        self.assertEqual(failed.state, before_state)
        self.assertEqual(self.contents(failed_store), before_tables)
        self.assertEqual([kind for _, kind, _ in failed_store.pending_controls()], ["kill"])
        failed_store.db.execute("DROP TRIGGER acceptance_closed_bar_failure")
        failed.step(i)
        baseline.step(i)
        self.assertTrue(failed.state["kill"])
        self.assertEqual(failed_store.pending_controls(), [])
        self.assert_replays_equal(baseline_store, baseline, failed_store, failed)

    def test_restart_between_closed_bar_and_due_quote_replays_identically(self):
        baseline_store, baseline = self.session("baseline")
        interrupted_store, interrupted = self.session("interrupted")
        baseline.run(6)
        interrupted.run(5)
        previous_orders = interrupted.state["portfolio"]["orders"]
        interrupted.step(interrupted.state["cursor_index"] + 1)
        self.assertTrue(interrupted.state["quote_due"])
        self.assertTrue([x for x in interrupted.state["pending_intents"] if x["side"] == "BUY"])
        self.assertEqual(interrupted.state["portfolio"]["orders"], previous_orders)
        persisted = deepcopy(interrupted.state)
        interrupted_store.close()
        reopened = self.open_store("interrupted")
        restarted = engine.Trader(reopened, synthetic_feed())
        self.assertEqual(restarted.state, persisted)
        self.assertEqual(restarted.run(0), 0)  # Finish the durable due quote only.
        self.assertFalse(restarted.state["quote_due"])
        self.assertEqual(restarted.state["quote_seq"], 6)
        self.assert_replays_equal(baseline_store, baseline, reopened, restarted)

    def test_stale_duplicate_out_of_order_and_skipped_quotes_leave_everything_unchanged(self):
        persistence, trader = self.session()
        trader.step(trader.state["cursor_index"] + 1)
        first = observed_quote(trader)
        trader.process_quote(first, now_s=first["observed_s"])
        persistence.request("kill")
        before_state = deepcopy(trader.state)
        before_tables = self.contents(persistence)
        old_seq = observed_quote(trader, seq=first["seq"])
        same_time = observed_quote(trader, stamp=first["observed_s"])
        older_time = observed_quote(trader, stamp=first["observed_s"] - 1)
        skipped_seq = observed_quote(trader, seq=first["seq"] + 2)
        stale = observed_quote(trader)
        external = observed_quote(trader); external["source"] = "unauthorized_source"
        future = observed_quote(trader)
        cases = [(deepcopy(first), first["observed_s"]),
                 (old_seq, old_seq["observed_s"]), (same_time, same_time["observed_s"]),
                 (older_time, older_time["observed_s"]), (skipped_seq, skipped_seq["observed_s"]),
                 (stale, stale["observed_s"] + MAX_QUOTE_AGE + 1),
                 (external, external["observed_s"]), (future, future["observed_s"] - 1)]
        for event, now in cases:
            with self.subTest(event=event, now=now):
                with self.assertRaises(ValueError):
                    trader.process_quote(event, now_s=now)
                self.assertEqual(trader.state, before_state)
                self.assertEqual(self.contents(persistence), before_tables)
        self.assertEqual([kind for _, kind, _ in persistence.pending_controls()], ["kill"])

    def test_learning_approval_between_bar_and_quote_refuses_old_variant_entries(self):
        persistence, trader = self.session()
        original_selection = dict(trader.state["selection"])
        self.assertTrue(original_selection)
        replacement = {
            bot: next(item["id"] for item in engine.VARIANTS.values()
                      if item["bot"] == bot and item["id"] != previous)
            for bot, previous in original_selection.items()}
        # A fictional reviewed proposal is test input. The real closed-bar
        # transition persists it alongside intentions from the old selection.
        trader.state["learning"]["proposal"] = {
            "ts": trader.state["cursor_ts"], "selected": replacement,
            "evidence": {}, "reason": "fictional acceptance proposal"}
        trader.step(trader.state["cursor_index"] + 1)
        pending = deepcopy(trader.state["pending_intents"])
        self.assertTrue(pending)
        self.assertTrue(all(item["side"] == "BUY" for item in pending))
        self.assertTrue(all(item["variant"] == original_selection[item["bot"]] for item in pending))
        before_portfolio = deepcopy(trader.state["portfolio"])
        previous_applied = trader.state["learning"]["applied"]
        persistence.request("approve_learning")
        event = observed_quote(trader)
        # Hold the fictional bid marks fixed so the complete unchanged wallet,
        # including its marks, can be compared after refusing the old entries.
        for symbol, values in event["payload"].items():
            values["bid"] = float(before_portfolio["marks"][symbol])
            values["ask"] = values["bid"] * 1.001
        trader.process_quote(event, now_s=event["observed_s"])
        self.assertEqual(trader.state["selection"], replacement)
        self.assertEqual(trader.state["learning"]["applied"], previous_applied + 1)
        self.assertIsNone(trader.state["learning"]["proposal"])
        self.assertEqual(trader.state["portfolio"], before_portfolio)
        self.assertEqual(trader.state["pending_intents"], [])
        self.assertEqual(self.fills(persistence), [])
        refusals = [e for e in self.all_events(persistence)
                    if e["kind"] == "refused" and e["reason"] == "selection_changed"]
        self.assertEqual(len(refusals), len(pending))
        self.assertEqual(trader.state["stats"]["refusals"]["selection_changed"], len(pending))
        applied = [e for e in self.all_events(persistence) if e["kind"] == "selection_applied"]
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0]["how"], "operator_approved")
        self.assertEqual(persistence.pending_controls(), [])
        self.assertEqual(persistence.load()[1], trader.state)

    def test_quote_at_exact_closed_bar_time_cannot_overwrite_snapshot_or_consume_control(self):
        persistence, trader = self.session()
        trader.step(trader.state["cursor_index"] + 1)
        self.assertTrue(trader.state["quote_due"])
        self.assertEqual(trader.state["quote_seq"], 0)
        closed = trader.state["last_event_s"]
        self.assertEqual(persistence.snapshots()[-1]["ts"], closed)
        persistence.request("kill")
        before_state = deepcopy(trader.state)
        before_tables = self.contents(persistence)
        event = observed_quote(trader, stamp=closed)
        with self.assertRaisesRegex(ValueError, "advance sequence and event time"):
            trader.process_quote(event, now_s=closed)
        self.assertEqual(trader.state, before_state)
        self.assertEqual(self.contents(persistence), before_tables)
        self.assertTrue(trader.state["quote_due"])
        self.assertEqual(trader.state["quote_seq"], 0)
        self.assertFalse(trader.state["kill"])
        self.assertEqual([kind for _, kind, _ in persistence.pending_controls()], ["kill"])

    def test_kill_with_missing_depth_keeps_risk_exits_past_ttl_until_eligible_quote(self):
        persistence, trader = self.session()
        trader.step(trader.state["cursor_index"] + 1)
        first = observed_quote(trader)
        trader.process_quote(first, now_s=first["observed_s"])
        positions = deepcopy(trader.state["portfolio"]["positions"])
        self.assertTrue(positions)
        original_orders = trader.state["portfolio"]["orders"]
        controls = self.open_store()
        controls.request("kill")
        kill_quote = observed_quote(trader, depth=1e-8)
        trader.process_quote(kill_quote, now_s=kill_quote["observed_s"])
        created = kill_quote["observed_s"]
        self.assertTrue(trader.state["kill"])
        self.assertEqual(controls.pending_controls(), [])
        self.assertEqual(trader.state["portfolio"]["positions"], positions)
        self.assertEqual(trader.state["portfolio"]["orders"], original_orders)
        for delta in (1, INTENT_TTL + 1):
            no_depth = observed_quote(trader, stamp=created + delta, depth=1e-8)
            trader.process_quote(no_depth, now_s=no_depth["observed_s"])
            self.assertEqual(trader.state["portfolio"]["positions"], positions)
            self.assertEqual(trader.state["portfolio"]["orders"], original_orders)
            pending = trader.state["pending_intents"]
            self.assertEqual(len(pending), len(positions))
            for item in pending:
                self.assertEqual(item["side"], "SELL")
                self.assertEqual(item["reason"], "risk_exit")
                self.assertEqual(item["created_s"], created)
        available = observed_quote(trader, stamp=created + INTENT_TTL + 2)
        trader.process_quote(available, now_s=available["observed_s"])
        self.assertTrue(trader.state["kill"])
        self.assertEqual(trader.state["portfolio"]["positions"], {})
        self.assertEqual(trader.state["pending_intents"], [])
        exits = [e for e in self.fills(persistence) if e["kind"] == "sell_fill"]
        self.assertEqual(len(exits), len(positions))
        for fill in exits:
            self.assertEqual(fill["intent_created_s"], created)
            self.assertEqual(fill["quote_observed_s"], available["observed_s"])
            self.assertEqual(fill["reason"], "risk_exit")
        pf.reconcile(trader.state["portfolio"])

    def test_second_trader_is_excluded_but_control_connection_remains_usable(self):
        first_store, first = self.session()
        competing = self.open_store()
        before = deepcopy(first.state)
        with self.assertRaises(store.WriterLockError):
            engine.Trader(competing, synthetic_feed())
        self.assertEqual(first.state, before)
        competing.request("kill")
        first.step(first.state["cursor_index"] + 1)
        self.assertTrue(first.state["kill"])
        self.assertEqual(competing.pending_controls(), [])
        first_store.close()
        resumed = engine.Trader(competing, synthetic_feed())
        self.assertTrue(resumed.state["kill"])
        self.assertTrue(resumed.state["quote_due"])

    def test_bid_ask_configuration_cannot_activate_a_non_synthetic_source(self):
        with self.assertRaisesRegex(ValueError, "synthetic fixtures only"):
            config.build("historical_replay", 1440, {"execution_mode": "bid_ask_fixture"})


if __name__ == "__main__":
    unittest.main()
