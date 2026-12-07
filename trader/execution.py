"""Synthetic quote execution inside the existing trader wallet.

This module owns no wallet, journal, loop or network connection. One QuoteBatch
is used for every intention considered on one observed BTC/ETH quote. Trader
owns event ordering, durable intentions, risk gates and the atomic Store commit;
it must reject old/replayed quote events before constructing another batch.

Quote inputs are explicitly synthetic; this helper never derives a quote from
a trade candle or treats a historical-data review as permission for real quotes.
The timing constants retain the paper_stream reference assumptions. Risk exits
remain pending until an admissible quote has enough depth; there is no invented
liquidation or partial fill. Marking and fills use the supplied portfolio only.
"""
from copy import deepcopy
from decimal import Decimal as D, InvalidOperation, ROUND_DOWN
import math
import re

from market_v20.tournament import SYMBOLS
from . import portfolio as pf

MAX_QUOTE_AGE = 120
INTENT_TTL = 30
MIN_DELAY = 1
MAX_TIMESTAMP = 4102444800
MAX_INPUTS = 20000
_ENVELOPE = {"source", "seq", "observed_s", "kind", "payload"}
_QUOTE = {"bid", "ask", "bid_qty", "ask_qty"}
_INTENT = {"bot", "symbol", "side", "created_s", "reason"}


def _timestamp(value, label):
    if type(value) is not int or not 0 <= value <= MAX_TIMESTAMP:
        raise ValueError(label)
    return value


def _fraction(value, label, *, upper=D(1)):
    try:
        result = pf.dec(value)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(label) from None
    if not result.is_finite() or not 0 < result <= upper:
        raise ValueError(label)
    return result


def _configuration(cfg):
    if not isinstance(cfg, dict) or cfg.get("source") != "synthetic_fixture":
        raise ValueError("Quote execution requires synthetic_fixture configuration")
    for name in ("fee_bps", "slippage_bps"):
        if type(cfg.get(name)) is not int or not 0 <= cfg[name] <= 200:
            raise ValueError("Invalid " + name)
    caps = {name: _fraction(cfg.get(name), "Invalid " + name)
            for name in ("max_exposure", "symbol_cap", "correlated_exposure_cap",
                         "correlation_threshold")}
    caps["slot_fraction"] = _fraction(cfg.get("slot_fraction"), "Invalid slot_fraction", upper=D(".25"))
    return caps


def _intent(intent, now_s):
    if not isinstance(intent, dict) or not _INTENT <= set(intent):
        raise ValueError("Intent fields")
    if not isinstance(intent["bot"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", intent["bot"]):
        raise ValueError("Intent bot")
    if intent["symbol"] not in SYMBOLS or intent["side"] not in ("BUY", "SELL"):
        raise ValueError("Intent symbol/side")
    created = _timestamp(intent["created_s"], "Intent timestamp")
    if created > now_s:
        raise ValueError("Future intention")
    if not isinstance(intent["reason"], str) or not 1 <= len(intent["reason"]) <= 200:
        raise ValueError("Intent reason")
    if intent["reason"] == "risk_exit" and intent["side"] != "SELL":
        raise ValueError("Risk exit must be a sell")
    return "quote:" + str(created)


def _result(status, reason=None, **extra):
    return {"status": status, "reason": reason, **extra}


class QuoteBatch:
    """Apply one validated quote to one caller-owned portfolio.

    ``mark(p)`` is also used before the caller evaluates portfolio risk. ``fill``
    marks again defensively and never bypasses the caller's entry risk gates.
    It returns ``filled`` with a ``fill`` dict, ``deferred`` before the minimum
    delay, ``expired``, ``duplicate``, or ``refused`` with a reason. A refused
    risk exit with ``retryable=True`` must remain pending in Trader.

    Shared depth and the same-quote re-entry guard last for this batch. The
    existing portfolio's filled_ids provide intention-level idempotence; the
    caller's durable quote cursor is still required across restarts/replays.
    """

    def __init__(self, event, *, now_s, symbols=SYMBOLS):
        if tuple(symbols) != tuple(SYMBOLS):
            raise ValueError("Only the fixed BTC/ETH quote pair is supported")
        if not isinstance(event, dict) or set(event) != _ENVELOPE:
            raise ValueError("Quote event envelope")
        if event["source"] != "synthetic_fixture":
            raise ValueError("External quote source refused")
        if event["kind"] != "quote":
            raise ValueError("Expected quote event")
        if type(event["seq"]) is not int or not 1 <= event["seq"] <= MAX_INPUTS:
            raise ValueError("Quote sequence")
        observed = _timestamp(event["observed_s"], "Quote observation timestamp")
        now = _timestamp(now_s, "Execution observation timestamp")
        if observed > now:
            raise ValueError("Future quote")
        if now - observed > MAX_QUOTE_AGE:
            raise ValueError("Stale quote")
        quotes = event["payload"]
        if not isinstance(quotes, dict) or set(quotes) != set(SYMBOLS):
            raise ValueError("Aligned BTC/ETH quotes required")
        for quote in quotes.values():
            if not isinstance(quote, dict) or set(quote) != _QUOTE:
                raise ValueError("Quote fields")
            if any(type(x) not in (int, float) or not 1e-8 <= x <= 1e12 or not math.isfinite(x)
                   for x in quote.values()):
                raise ValueError("Quote values")
            if quote["bid"] > quote["ask"]:
                raise ValueError("Crossed quote")
        self.observed_s, self.now_s, self.seq = observed, now, event["seq"]
        self._quotes = {s: {k: pf.dec(v) for k, v in q.items()} for s, q in quotes.items()}
        self._remaining = {s: {side: q[side + "_qty"] for side in ("bid", "ask")}
                           for s, q in self._quotes.items()}
        self._sold = set()
        self._outcomes = {}
        self._wallet = None

    @property
    def marks(self):
        return {s: q["bid"] for s, q in self._quotes.items()}

    @property
    def remaining(self):
        return deepcopy(self._remaining)

    def mark(self, p):
        """Mark the shared wallet to the observed bids, with atomic validation."""
        if self._wallet is not None and self._wallet is not p:
            raise ValueError("Quote batch already bound to another portfolio")
        if any(v.get("symbol") not in SYMBOLS for v in p["positions"].values()):
            raise ValueError("Position outside quoted symbols")
        candidate = deepcopy(p)
        pf.mark(candidate, self.marks)
        p["marks"] = candidate["marks"]
        self._wallet = p

    def fill(self, p, cfg, intent, *, budget=None, market=None):
        """Fill one intention all-or-none; all costs and quantities are Decimal."""
        caps = _configuration(cfg)
        idempotency_key = _intent(intent, self.now_s)
        if market is not None and not isinstance(market, dict):
            raise ValueError("Market context")
        correlation = (market or {}).get("correlation")
        if correlation is not None:
            try:
                correlation = pf.dec(correlation)
            except (InvalidOperation, ValueError, TypeError):
                raise ValueError("Correlation") from None
            if isinstance((market or {}).get("correlation"), bool) or not correlation.is_finite() or not -1 <= correlation <= 1:
                raise ValueError("Correlation")
        if budget is not None:
            try:
                budget = pf.dec(budget)
            except (InvalidOperation, ValueError, TypeError):
                raise ValueError("Budget") from None
            if not budget.is_finite() or budget < 0:
                raise ValueError("Budget")
        self.mark(p)
        bot, symbol, side = (intent[x] for x in ("bot", "symbol", "side"))
        oid = pf.order_id(bot, symbol, side, idempotency_key)
        if oid in p["filled_ids"]:
            return _result("duplicate", "intent_already_filled")
        risk_exit = side == "SELL" and intent["reason"] == "risk_exit"
        # A caller may promote a pending ordinary SELL after a risk halt. Its
        # earlier expiry/refusal must not erase the new risk-exit obligation.
        if oid in self._outcomes and not risk_exit:
            return deepcopy(self._outcomes[oid])

        def finish(result):
            self._outcomes[oid] = deepcopy(result)
            return result

        def refuse(reason):
            return finish(_result("refused", reason, retryable=risk_exit and reason != "no_position"))

        if not risk_exit and self.now_s - intent["created_s"] > INTENT_TTL:
            return finish(_result("expired", "intent_expired"))
        if self.observed_s - intent["created_s"] < MIN_DELAY:
            return _result("deferred", "minimum_delay", retryable=True)
        k = pf.key(bot, symbol)
        quote = self._quotes[symbol]
        with pf.ctx():
            candidate = deepcopy(p)
            if side == "SELL":
                if k not in p["positions"]:
                    return refuse("no_position")
                qty = D(p["positions"][k]["qty"])
                if qty > self._remaining[symbol]["bid"]:
                    return refuse("insufficient_bid_depth")
                fill = pf.sell(candidate, bot, symbol, quote["bid"], cfg["fee_bps"],
                               cfg["slippage_bps"], self.observed_s, intent["reason"],
                               idempotency_key=idempotency_key)
                depth_side = "bid"
            else:
                if k in p["positions"]:
                    return refuse("position_exists")
                if symbol in self._sold:
                    return refuse("symbol_exit_same_quote")
                eq = pf.equity(p)
                if eq <= 0:
                    return refuse("no_equity")
                slot = eq * caps["slot_fraction"]
                spend = min(slot if budget is None else budget, slot, D(p["cash"]))
                price = quote["ask"] * (1 + D(cfg["slippage_bps"]) / 10000)
                fee_rate = D(cfg["fee_bps"]) / 10000
                qty = (spend / (price * (1 + fee_rate))).quantize(pf.Q, rounding=ROUND_DOWN)
                if qty <= 0:
                    return refuse("no_budget")
                if qty > self._remaining[symbol]["ask"]:
                    return refuse("insufficient_ask_depth")
                cost = qty * price * (1 + fee_rate)
                added = qty * quote["bid"]
                post_equity = eq - cost + added
                exposure = pf.marked(p) + added
                if post_equity <= 0 or exposure > post_equity * caps["max_exposure"]:
                    return refuse("post_cost_exposure_cap")
                if pf.symbol_value(p, symbol) + added > post_equity * caps["symbol_cap"]:
                    return refuse("post_cost_symbol_cap")
                if (correlation is not None and correlation >= caps["correlation_threshold"]
                        and exposure > post_equity * caps["correlated_exposure_cap"]):
                    return refuse("post_cost_correlated_exposure_cap")
                fill = pf.buy(candidate, bot, symbol, quote["ask"], spend,
                              cfg["fee_bps"], cfg["slippage_bps"], self.observed_s,
                              idempotency_key=idempotency_key)
                depth_side = "ask"
            if fill is None:
                raise ValueError("Unexpected missing quote fill")
            if D(fill["qty"]) != qty:
                raise ValueError("Quote quantity differs from wallet fill")
            pf.reconcile(candidate)
            fill.update(intent_created_s=intent["created_s"], quote_observed_s=self.observed_s,
                        quote_seq=self.seq, bid=pf.fmt(quote["bid"]), ask=pf.fmt(quote["ask"]),
                        execution_model="synthetic_bid_ask")
            p.clear()
            p.update(candidate)
            self._remaining[symbol][depth_side] -= qty
            if side == "SELL":
                self._sold.add(symbol)
            return finish(_result("filled", fill=fill))
