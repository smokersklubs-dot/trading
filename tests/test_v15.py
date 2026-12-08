import unittest,os
from decimal import Decimal as D,localcontext
from unittest.mock import patch
from market_v8.events import NS
from market_v9.fixtures import scenario
from market_v13.engine import Replay
from market_v15.stream import Signals,process,pack,unpack,freeze,PROFILE,SYMBOL
from market_v15.collector import clock_guard,ClockError,capture
from quant_studio.multi_bot_v12 import reserved
from market_v8.events import canonical
import json

class V15Tests(unittest.TestCase):
    def test_clock_discontinuity(self):
        clock_guard(2*NS,2*NS,NS,NS)
        for args in ((NS-1,2*NS,NS,NS),(2*NS,NS-1,NS,NS),(2*NS,3*NS,NS,NS)):
            with self.assertRaises(ClockError):clock_guard(*args)
    def test_real_capture_denied_before_network(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):capture("must-not-be-created","BTC/USD",60)
        with patch.dict(os.environ,{"SKLUBS_V8_ENABLE_KRAKEN":"1","SKLUBS_MARKET_DATA_PERMISSION_KRAKEN":"review"},clear=True):
            with self.assertRaises(ValueError):capture("must-not-be-created","BTC/USD",60)
    def test_no_trades_without_warmup(self):
        r=Replay([SYMBOL],PROFILE);s=Signals()
        for e in scenario(SYMBOL,"rebound"):process(r,s,e)
        self.assertFalse(s.ready)
        self.assertEqual(D(r.s["cash"]),10000)
        self.assertEqual(r.stats["buy_fill"],0)
    def test_invalid_gap_fails_closed(self):
        r=Replay([SYMBOL],PROFILE);s=Signals()
        with self.assertRaises(ValueError):
            for e in scenario(SYMBOL,"gap"):process(r,s,e)
        self.assertEqual(r.stats["buy_fill"],0)
    def test_state_roundtrip_and_fault_reservation(self):
        with localcontext() as ctx:
            ctx.prec=50
            r=Replay([SYMBOL],PROFILE);r.clock(NS)
            q={"recv":NS,"venue":NS,"seq":1,"bids":[["100","100"]],"asks":[["100.04","100"]],"mid":D("100.02")}
            r.quote(SYMBOL,q);b=r.s["bots"]["btc-scalp"];r.signal(b,2)
            self.assertEqual(reserved(r.s),800)
            a=pack(r);restored=unpack(json.loads(canonical(a)))
            self.assertEqual(pack(restored),a)
            freeze(restored,"test_fault")
            self.assertEqual(reserved(restored.s),0)
            self.assertTrue(restored.s["global_halt"])
            self.assertEqual(D(restored.s["cash"]),10000)
    def test_corrupt_book_rejected(self):
        r=Replay([SYMBOL],PROFILE);s=Signals()
        with self.assertRaises(ValueError):
            for e in scenario(SYMBOL,"bad_checksum"):process(r,s,e)
        self.assertFalse(s.ready)
