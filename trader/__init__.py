"""SKLUBS Autonomous Trader — paper simulation only.

Connects the existing engines into one loop: closed-bar market feed (V20 import /
synthetic fixture), the 120 V20 rule variants, a shared Decimal wallet for the 10
bot groups, fictional execution, a common risk engine, persistence, learning
(walk-forward re-selection), a news risk filter (V17 journal) and daily reports.

Fixed fences: no network, no exchange credentials, no real order route, no leverage.
"""
FENCES={"execution_allowed":False,"real_money":False,"leverage":False,"live_orders":False,"network":False}
ENGINE="sklubs-autonomous-paper-1"
