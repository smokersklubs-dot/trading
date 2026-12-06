"""Explicit operator declarations; these do not verify legal permission."""
import os

def market_permission(exchange):
    if exchange not in {"kraken","coinbase"}:
        raise ValueError("Unsupported exchange")
    ref=os.environ.get("SKLUBS_MARKET_DATA_PERMISSION_"+exchange.upper(),"").strip()
    if not ref:
        raise ValueError("Public feed disabled: verify research-use rights and configure the provider permission reference")
    return ref

def ai_permission(source):
    if source.get("source")=="synthetic fixture":
        return
    if not os.environ.get("SKLUBS_AI_DATA_PERMISSION","").strip():
        raise ValueError("Real data AI use disabled: verify model-use rights and configure permission reference")
