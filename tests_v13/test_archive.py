import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
from market_v8.store import Writer
from market_v11.fixtures import scenario
from market_v13.research import analyze

class ArchiveTests(unittest.TestCase):
    def test_permission_and_integrity(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            e=[{**x,"source":"kraken"} for x in scenario("BTC/USD",120)]
            w=Writer(d,e[0]["session"])
            try:w.append(e)
            finally:w.close()
            with self.assertRaisesRegex(ValueError,"rights"):analyze([w.path],authorized=True)
            p=next(w.path.glob("*/events.parquet"))
            with p.open("ab") as f:f.write(b"x")
            with self.assertRaises(ValueError):analyze([w.path])
