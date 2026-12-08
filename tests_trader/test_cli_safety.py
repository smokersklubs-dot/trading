"""Synthetic operator-path regressions: immutable settings and observed history."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trader import config, engine, market, store
from trader.__main__ import main


class CliSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"session.db"

    def invoke(self,*args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=main(list(args))
        return code,out.getvalue()

    def test_cli_resume_preserves_mode_and_publishes_process_only_heartbeat(self):
        code,_=self.invoke("run","--db",str(self.db),"--synthetic","demo-effect",
                           "--execution-mode","bid_ask_fixture","--max-bars","3")
        self.assertEqual(code,0)
        with contextlib.closing(store.Store(self.db,readonly=True)) as st:
            before=st.load()
        self.invoke("run","--db",str(self.db),"--synthetic","demo-effect","--max-bars","0")
        with contextlib.closing(store.Store(self.db,readonly=True)) as st:
            self.assertEqual(st.load(),before)
        beat=json.loads(Path(str(self.db)+".heartbeat.json").read_text())
        self.assertFalse(beat["connected_live"])
        self.assertEqual(beat["source"],"synthetic_fixture")
        self.assertEqual(beat["mode"],"waiting_for_bars")
        self.assertIs(type(beat["updated_at"]),int)
        # A normal CLI return releases the session writer.
        with contextlib.closing(store.Store(self.db)) as st:st.acquire_writer()

    def test_cli_refuses_cost_or_execution_changes_without_modifying_session(self):
        self.invoke("run","--db",str(self.db),"--synthetic","demo-effect","--max-bars","2")
        with contextlib.closing(store.Store(self.db,readonly=True)) as st:before=st.load()
        for flag,value in (("--execution-mode","bid_ask_fixture"),("--fee-bps","11")):
            with self.subTest(flag=flag),self.assertRaisesRegex(ValueError,"immutable"):
                self.invoke("run","--db",str(self.db),"--synthetic","demo-effect",flag,value)
            with contextlib.closing(store.Store(self.db)) as st:
                st.acquire_writer();self.assertEqual(st.load(),before)

    def test_follow_refuses_changed_processed_history(self):
        original=market.synthetic("demo-effect")
        changed=copy.deepcopy(original)
        row=list(changed.series["BTC"][100]);row[4]*=1.01
        changed.series["BTC"][100]=tuple(row)
        with patch("trader.__main__.feed_from",side_effect=[original,changed]),patch("trader.__main__.time.sleep"):
            with self.assertRaisesRegex(ValueError,"Processed history changed"):
                self.invoke("run","--db",str(self.db),"--follow","5","--max-bars","2")
        with contextlib.closing(store.Store(self.db)) as st:
            st.acquire_writer();_,s=st.load()
            self.assertEqual(s["stats"]["bars"],2)
            self.assertEqual(s["history_sha"],engine.history_sha(original,s["cursor_ts"]))

    def test_direct_constructor_cannot_commit_a_disallowed_quote_source(self):
        f=market.synthetic("demo-effect")
        cfg=config.build(f.source,f.interval_min,{"execution_mode":"bid_ask_fixture"})
        # Simulate a caller bypassing config.build, never use actual market data.
        f.source="historical_replay";cfg["source"]=f.source
        with contextlib.closing(store.Store(self.db)) as st:
            with self.assertRaisesRegex(ValueError,"synthetic fixtures only"):
                engine.Trader(st,f,cfg)
            self.assertEqual(st.load(),(None,None))
            self.assertIsNone(st.meta("config"));self.assertIsNone(st.meta("feed"))
        with contextlib.closing(store.Store(self.db)) as other:other.acquire_writer()


if __name__=="__main__":unittest.main()
