import unittest,tempfile
from pathlib import Path
from market_v9.fixtures import scenario
from market_v16.segments import Epoch
from market_v16.tail import Consumer
from market_v8.events import canonical

class TailTests(unittest.TestCase):
    def test_only_committed_prefix_and_restart(self):
        rows=scenario("BTC/USD")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"input";state=Path(d)/"state"
            with Epoch(root) as a:
                a.append(rows[:20])
                with Consumer(root,state) as c:
                    self.assertFalse(c.step())
                    self.assertEqual(c.cursor,0)
                    a.flush(force=True)
                    self.assertTrue(c.step())
                    self.assertEqual(c.cursor,20)
                    before=c.report()
                with Consumer(root,state) as c:
                    self.assertEqual(c.report(),before)
                    self.assertFalse(c.step())
                    a.append(rows[20:]);a.flush(force=True)
                    self.assertTrue(c.step())
                    self.assertEqual(c.status,"completed")
                    self.assertEqual(c.cursor,len(rows))
                    self.assertFalse(c.step())
    def test_interruption_latches(self):
        rows=scenario("BTC/USD")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"input";state=Path(d)/"state"
            with Epoch(root) as a:
                a.append(rows[:20]);a.flush(force=True)
                with Consumer(root,state) as c:
                    self.assertTrue(c.step())
                    a.recover()
                    self.assertFalse(c.step())
                    self.assertEqual(c.status,"fault")
                    self.assertEqual(c.cursor,20)
            with Consumer(root,state) as c:self.assertEqual(c.status,"fault")
