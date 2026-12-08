import tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from market_v8.store import Writer
from market_v9.fixtures import archive_demo,scenario
from market_v9.journal import verify_run
from market_v10.report import run,analyze

class V10Reports(unittest.TestCase):
    def test_report_idempotence_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=archive_demo(root/"inputs");out=root/"out"
            a=run(paths,out);b=run(paths[::-1],out)
            self.assertEqual(a,b);self.assertEqual(a["observations"],24)
            self.assertEqual(verify_run(out/a["id"]),a)
            self.assertEqual(a["tested_candidates"],8)
            self.assertFalse(a["execution_allowed"])
            with (out/a["id"]/"decisions.jsonl").open("ab") as f:f.write(b"tamper\n")
            with self.assertRaises(ValueError):verify_run(out/a["id"])
    def test_real_archive_permission(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            e=[{**x,"source":"kraken"} for x in scenario("BTC/USD")]
            w=Writer(d,e[0]["session"])
            try:w.append(e)
            finally:w.close()
            with self.assertRaises(ValueError):analyze([w.path],authorized=True)
    def test_bad_parquet(self):
        with tempfile.TemporaryDirectory() as d:
            path=archive_demo(Path(d))[0]
            p=next(path.glob("*/events.parquet"))
            with p.open("ab") as f:f.write(b"x")
            with self.assertRaises(ValueError):analyze([path])
