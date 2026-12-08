"""Synthetic acceptance checks for the existing wallet's quote execution path."""
from copy import deepcopy
from decimal import Decimal as D, ROUND_DOWN
import unittest

from trader import config, portfolio as pf
from trader.execution import QuoteBatch, INTENT_TTL, MAX_QUOTE_AGE, MIN_DELAY


def quote(ts=101, seq=1, **btc):
    return {"source": "synthetic_fixture", "seq": seq, "observed_s": ts, "kind": "quote",
            "payload": {
                "BTC": {"bid": 100, "ask": 101, "bid_qty": 1000, "ask_qty": 1000, **btc},
                "ETH": {"bid": 10, "ask": 10.1, "bid_qty": 10000, "ask_qty": 10000}}}


def intent(bot="trend", side="BUY", created=100, symbol="BTC", reason="rule_entry"):
    return {"bot": bot, "symbol": symbol, "side": side, "created_s": created, "reason": reason}


class QuoteExecutionTests(unittest.TestCase):
    def setUp(self):
        self.p = pf.new("10000")
        pf.mark(self.p, {"BTC": 100, "ETH": 10})
        self.cfg = config.build("synthetic_fixture", 1440)

    def seed(self, bot="trend", symbol="BTC", budget="500", ts=1):
        return pf.buy(self.p, bot, symbol, 100 if symbol == "BTC" else 10,
                      D(budget), 0, 0, ts)

    def test_exact_costs_spread_bid_marks_and_round_trip_reconciliation(self):
        batch = QuoteBatch(quote(), now_s=101)
        fill = batch.fill(self.p, self.cfg, intent(), budget="500")["fill"]
        with pf.ctx():
            price = D("101.0505")
            qty = (D(500) / (price * D("1.001"))).quantize(pf.Q, rounding=ROUND_DOWN)
            fee = qty * price * D(".001")
            cost = qty * price + fee
            self.assertEqual(D(fill["price"]), price)
            self.assertEqual(D(fill["qty"]), qty)
            self.assertEqual(D(fill["fee"]), fee)
            self.assertEqual(D(fill["cost"]), cost)
            self.assertEqual(D(self.p["cash"]), D(10000) - cost)
            self.assertEqual(pf.marked(self.p), qty * 100)
            self.assertEqual(pf.equity(self.p), D(10000) - cost + qty * 100)
            self.assertEqual(D(self.p["slippage"]), qty * D(".0505"))
            self.assertEqual(fill["intent_created_s"], 100)
            self.assertEqual(fill["ts"], 101)
            self.assertEqual(self.p["positions"]["trend|BTC"]["entry_ts"], 101)
            sell = QuoteBatch(quote(103, 2, bid=120, ask=121), now_s=103).fill(
                self.p, self.cfg, intent(side="SELL", created=102, reason="rule_exit"))["fill"]
            proceeds = qty * D("119.94") * D(".999")
            self.assertEqual(D(sell["price"]), D("119.94"))
            self.assertEqual(D(sell["proceeds"]), proceeds)
            self.assertEqual(D(sell["pnl"]), proceeds - cost)
            self.assertEqual(D(self.p["cash"]), D(10000) + D(self.p["realized"]))
            self.assertEqual(D(self.p["fees"]), fee + qty * D("119.94") * D(".001"))
            self.assertEqual(D(self.p["slippage"]), qty * D(".1105"))
        self.assertEqual(self.p["orders"], 2)
        self.assertEqual(self.p["positions"], {})
        pf.reconcile(self.p)

    def test_minimum_delay_expiry_and_exact_boundaries(self):
        self.assertEqual((INTENT_TTL, MIN_DELAY, MAX_QUOTE_AGE), (30, 1, 120))
        deferred = QuoteBatch(quote(100), now_s=100).fill(self.p, self.cfg, intent())
        self.assertEqual(deferred["status"], "deferred")
        self.assertEqual(self.p["orders"], 0)
        expired = QuoteBatch(quote(131), now_s=131).fill(self.p, self.cfg, intent())
        self.assertEqual(expired["status"], "expired")
        fill = QuoteBatch(quote(130), now_s=130).fill(self.p, self.cfg, intent())
        self.assertEqual(fill["status"], "filled")

    def test_delayed_delivery_does_not_resurrect_expired_intent(self):
        result = QuoteBatch(quote(101), now_s=131).fill(self.p, self.cfg, intent())
        self.assertEqual(result["status"], "expired")
        self.assertEqual(self.p["orders"], 0)

    def test_buy_depth_is_shared_across_bots_no_partial_fill(self):
        batch = QuoteBatch(quote(ask_qty=8), now_s=101)
        one = batch.fill(self.p, self.cfg, intent(), budget="500")
        self.assertEqual(one["status"], "filled")
        before = deepcopy(self.p)
        two = batch.fill(self.p, self.cfg, intent(bot="cross"), budget="500")
        self.assertEqual(two["reason"], "insufficient_ask_depth")
        self.assertEqual(self.p, before)
        with pf.ctx():
            self.assertEqual(batch.remaining["BTC"]["ask"], D(8) - D(one["fill"]["qty"]))
        # The same failed intention cannot be shrunk on the same observation.
        self.assertEqual(batch.fill(self.p, self.cfg, intent(bot="cross"), budget="1"), two)

    def test_sell_depth_is_shared_and_failed_risk_exit_keeps_position(self):
        self.seed()
        self.seed("cross", ts=2)
        batch = QuoteBatch(quote(bid_qty=8), now_s=101)
        first = batch.fill(self.p, self.cfg, intent(side="SELL", reason="risk_exit"))
        self.assertEqual(first["status"], "filled")
        before = deepcopy(self.p)
        second = batch.fill(self.p, self.cfg, intent(bot="cross", side="SELL", reason="risk_exit"))
        self.assertEqual(second["reason"], "insufficient_bid_depth")
        self.assertTrue(second["retryable"])
        self.assertEqual(self.p, before)
        self.assertEqual(self.p["positions"]["cross|BTC"]["qty"], "5.00000000")
        self.assertEqual(batch.remaining["BTC"]["bid"], D(3))

    def test_risk_exit_does_not_expire_and_ordinary_exit_does(self):
        self.seed()
        batch = QuoteBatch(quote(131, bid_qty=1), now_s=131)
        regular = intent(side="SELL", reason="rule_exit")
        self.assertEqual(batch.fill(self.p, self.cfg, regular)["status"], "expired")
        promoted = {**regular, "reason": "risk_exit"}
        blocked = batch.fill(self.p, self.cfg, promoted)
        self.assertEqual(blocked["reason"], "insufficient_bid_depth")
        self.assertTrue(blocked["retryable"])
        self.assertIn("trend|BTC", self.p["positions"])
        later = QuoteBatch(quote(140, 2), now_s=140).fill(self.p, self.cfg, promoted)
        self.assertEqual(later["status"], "filled")
        self.assertEqual(self.p["positions"], {})

    def test_risk_exit_still_needs_later_quote(self):
        self.seed()
        result = QuoteBatch(quote(100), now_s=100).fill(
            self.p, self.cfg, intent(side="SELL", reason="risk_exit"))
        self.assertEqual(result["status"], "deferred")
        self.assertIn("trend|BTC", self.p["positions"])

    def test_stale_future_external_and_malformed_quotes_cannot_mutate_wallet(self):
        self.seed()
        before = deepcopy(self.p)
        cases = []
        for field, value in (("bid", 0), ("ask", -1), ("ask", float("nan")),
                             ("bid_qty", float("inf")), ("ask_qty", True),
                             ("ask_qty", 0), ("ask", 99), ("bid", "100"),
                             ("ask_qty", 10 ** 400)):
            cases.append((quote(**{field: value}), 101))
        external = quote(); external["source"] = "reviewed_history"; cases.append((external, 101))
        missing = quote(); del missing["payload"]["ETH"]; cases.append((missing, 101))
        wrong_symbol = quote(); wrong_symbol["payload"]["DOGE"] = wrong_symbol["payload"].pop("ETH"); cases.append((wrong_symbol, 101))
        wrong_time = quote(); wrong_time["observed_s"] = True; cases.append((wrong_time, 101))
        wrong_seq = quote(); wrong_seq["seq"] = True; cases.append((wrong_seq, 101))
        extra_field = quote(); extra_field["payload"]["BTC"]["last"] = 100; cases.append((extra_field, 101))
        cases.extend(((quote(101), 222), (quote(102), 101)))
        for event, now in cases:
            with self.subTest(event=event, now=now):
                with self.assertRaises(ValueError):
                    QuoteBatch(event, now_s=now)
                self.assertEqual(self.p, before)
        # Exactly 120 seconds old is the preserved reference boundary.
        QuoteBatch(quote(101), now_s=221).mark(self.p)
        self.assertEqual(self.p, before)

    def test_post_cost_caps_use_bid_equity_including_spread_and_fees(self):
        # Existing ETH exposure plus the candidate BTC passes the cap against
        # pre-cost equity, but the bid/ask spread reduces the post-cost equity.
        self.seed(symbol="ETH", budget="5000")
        cfg = config.build("synthetic_fixture", 1440, {"slot_fraction": ".25", "max_exposure": ".60"})
        batch = QuoteBatch(quote(ask=200), now_s=101)
        before = deepcopy(self.p)
        result = batch.fill(self.p, cfg, intent(), budget="1500")
        self.assertEqual(result["reason"], "post_cost_exposure_cap")
        self.assertEqual(self.p, before)
        self.assertEqual(batch.remaining["BTC"]["ask"], D(1000))

    def test_post_cost_symbol_and_correlation_caps(self):
        self.seed(budget="2500")
        cfg = config.build("synthetic_fixture", 1440, {"slot_fraction": ".25"})
        # BTC marked amount is < 3000 EUR, but > 30% of post-cost equity.
        result = QuoteBatch(quote(ask=200), now_s=101).fill(
            self.p, cfg, intent(bot="cross"), budget="900")
        self.assertEqual(result["reason"], "post_cost_symbol_cap")
        self.p = pf.new("10000"); pf.mark(self.p, {"BTC": 100, "ETH": 10})
        self.seed(symbol="ETH", budget="4000")
        result = QuoteBatch(quote(ask=200), now_s=101).fill(
            self.p, cfg, intent(), budget="900", market={"correlation": .9})
        self.assertEqual(result["reason"], "post_cost_correlated_exposure_cap")

    def test_same_intent_cannot_fill_twice_even_after_exit_and_new_quote(self):
        original = intent()
        first_batch = QuoteBatch(quote(), now_s=101)
        first = first_batch.fill(self.p, self.cfg, original)
        before = deepcopy(self.p)
        remaining = first_batch.remaining
        self.assertEqual(first_batch.fill(self.p, self.cfg, original)["status"], "duplicate")
        self.assertEqual(self.p, before)
        self.assertEqual(first_batch.remaining, remaining)
        self.assertEqual(QuoteBatch(quote(103, 2), now_s=103).fill(
            self.p, self.cfg, intent(side="SELL", created=102, reason="rule_exit"))["status"], "filled")
        self.assertEqual(QuoteBatch(quote(105, 3), now_s=105).fill(self.p, self.cfg, original)["status"], "duplicate")
        self.assertEqual(self.p["positions"], {})
        self.assertEqual(self.p["orders"], 2)
        self.assertIn(first["fill"]["order_id"], self.p["filled_ids"])

    def test_no_same_quote_symbol_reentry(self):
        self.seed()
        batch = QuoteBatch(quote(), now_s=101)
        self.assertEqual(batch.fill(self.p, self.cfg, intent(side="SELL", reason="rule_exit"))["status"], "filled")
        result = batch.fill(self.p, self.cfg, intent(bot="cross"))
        self.assertEqual(result["reason"], "symbol_exit_same_quote")
        self.assertEqual(self.p["positions"], {})

    def test_invalid_intents_costs_and_budgets_are_refused_before_mutation(self):
        batch = QuoteBatch(quote(), now_s=101)
        before = deepcopy(self.p)
        for field, value in (("symbol", "BTC/EUR"), ("side", "buy"), ("bot", "trend|BTC"),
                             ("created_s", True), ("created_s", 102), ("reason", "risk_exit")):
            with self.subTest(field=field):
                with self.assertRaises(ValueError):
                    batch.fill(self.p, self.cfg, {**intent(), field: value})
                self.assertEqual(self.p, before)
        for name, value in (("source", "real"), ("fee_bps", -1), ("slippage_bps", True),
                            ("symbol_cap", "NaN"), ("slot_fraction", "1")):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    batch.fill(self.p, {**self.cfg, name: value}, intent())
                self.assertEqual(self.p, before)
        for budget in ("NaN", "Infinity", -1):
            with self.assertRaises(ValueError):
                batch.fill(self.p, self.cfg, intent(), budget=budget)
        with self.assertRaises(ValueError):
            batch.fill(self.p, self.cfg, intent(), market={"correlation": float("nan")})

    def test_corrupted_wallet_does_not_commit_fill_or_consume_depth(self):
        self.p["cash"] = "10001"
        before = deepcopy(self.p)
        batch = QuoteBatch(quote(), now_s=101)
        with self.assertRaises(ValueError):
            batch.fill(self.p, self.cfg, intent())
        self.assertEqual(self.p, before)
        self.assertEqual(batch.remaining["BTC"]["ask"], D(1000))

    def test_quote_batch_cannot_create_or_switch_to_another_wallet(self):
        batch = QuoteBatch(quote(), now_s=101)
        batch.mark(self.p)
        with self.assertRaises(ValueError):
            batch.mark(pf.new("10000"))


if __name__ == "__main__":
    unittest.main()
