import unittest,tempfile,os
from pathlib import Path
from unittest.mock import patch
from market_v8.store import Writer
from market_v9.journal import verify_run
from market_v11.fixtures import scenario
from market_v11.report import run,analyze

class Reports(unittest.TestCase):
    def archive(self,root,source="synthetic_fixture"):
        events=[{**x,"source":source} for x in scenario("BTC/USD",120)]
        w=Writer(root,events[0]["session"])
        try:w.append(events)
        finally:w.close()
        return w.path
    def test_short_report_idempotency(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=self.archive(root/"input");out=root/"out"
            a=run([path],out)
            self.assertEqual(a,run([path],out))
            self.assertEqual(a,verify_run(out/a["id"]))
            self.assertEqual(a["portfolio_count"],0)
            self.assertEqual(a["markets"][0]["reason"],"insufficient_four_hour_context")
            with (out/a["id"]/"decisions.jsonl").open("ab") as f:f.write(b"x")
            with self.assertRaises(ValueError):verify_run(out/a["id"])
    def test_permission(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            path=self.archive(d,"kraken")
            with self.assertRaises(ValueError):analyze([path],authorized=True)
