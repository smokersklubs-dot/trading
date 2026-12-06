import unittest
from unittest.mock import patch
from quant_studio.data_rights import market_permission,ai_permission
from quant_studio.history import public_bars
from market_data import fetch_closed

class RightsTests(unittest.TestCase):
    @patch.dict("os.environ",{},clear=True)
    def test_public_disabled_by_default(self):
        for f in (public_bars,fetch_closed):
            with self.assertRaisesRegex(ValueError,"Public feed disabled"): f()
    @patch.dict("os.environ",{"SKLUBS_MARKET_DATA_PERMISSION_KRAKEN":"operator-test-reference"},clear=True)
    def test_provider_specific(self):
        self.assertEqual(market_permission("kraken"),"operator-test-reference")
        with self.assertRaises(ValueError):market_permission("coinbase")
    @patch.dict("os.environ",{},clear=True)
    def test_ai_scope(self):
        ai_permission({"source":"synthetic fixture"})
        with self.assertRaises(ValueError):ai_permission({"source":"external data"})
