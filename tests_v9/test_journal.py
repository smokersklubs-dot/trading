import json,tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from market_v8.store import Writer
from market_v8.events import NS
from market_v9.fixtures import archive_demo,scenario,START
from market_v9.journal import run,verify_run,analyze

class JournalTests(unittest.TestCase):
    def test_replay_idempotency_and_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);paths=archive_demo(root/"capture");output=root/"out"
            cut=START+54*NS+500_000_000
            a=run(paths,output,cut);b=run(paths[::-1],output,cut)
            self.assertEqual(a,b);self.assertEqual(a,verify_run(output/a["id"]))
            self.assertEqual(len([p for p in output.iterdir() if p.is_dir()]),1)
            self.assertEqual(a["observations"],a["candidate_observations"]+a["refused_observations"])
            self.assertTrue(a["recent_candidates"])
            self.assertEqual(a["ranking"]["ranked"][0]["symbol"],"BTC/USD")
            self.assertEqual(json.loads((output/"latest.json").read_text()),a)
            with (output/a["id"]/"decisions.jsonl").open("ab") as f:f.write(b"tamper\n")
            with self.assertRaises(ValueError):verify_run(output/a["id"])
    def test_real_source_gate(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            events=[{**e,"source":"kraken"} for e in scenario("BTC/USD")]
            w=Writer(Path(d),events[0]["session"])
            try:w.append(events)
            finally:w.close()
            with self.assertRaises(ValueError):analyze([w.path],authorized=True)
    def test_bad_archive_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path=archive_demo(Path(d))[0]
            p=next(path.glob("*/events.parquet"))
            with p.open("ab") as f:f.write(b"corrupt")
            with self.assertRaises(ValueError):analyze([path])
