import json,os,tempfile,threading,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from market_v8.events import Envelope,NS
from market_v8.book import crc
from market_v9.fixtures import scenario
from market_v16.segments import Epoch
from market_v16.collector import run_capture,capture
from market_v16.bridge import replay

class SegmentTests(unittest.TestCase):
    def test_one_epoch_multiple_segments(self):
        rows=scenario("BTC/USD")
        with tempfile.TemporaryDirectory() as d,patch("market_v16.segments.ROWS",16):
            with Epoch(d) as a:
                for i in range(0,len(rows),16):
                    a.append(rows[i:i+16]);a.flush()
                a.flush(force=True)
                self.assertGreater(a.meta()["chunks"],1)
                self.assertEqual(list(a.iter_verified()),rows)
                self.assertEqual(a.meta()["accepted"],a.meta()["published"])
            with Epoch(d) as a:self.assertEqual(list(a.iter_verified()),rows)
    def test_crash_between_rename_and_catalog_commit(self):
        rows=scenario("BTC/USD")
        with tempfile.TemporaryDirectory() as d:
            with Epoch(d) as a:
                a.append(rows[:20])
                with patch.object(a,"commit_segment",side_effect=OSError("test interrupted catalog commit")):
                    with self.assertRaises(OSError):a.flush(force=True)
                self.assertEqual(a.meta()["published"],0)
                self.assertEqual(len(list(a.dir.iterdir())),1)
            with Epoch(d) as a:
                self.assertEqual(a.recover()["phase"],"interrupted")
                self.assertEqual(list(a.iter_verified()),rows[:20])
                with self.assertRaises(ValueError):a.append(rows[20:21])
                with self.assertRaises(ValueError):replay(a)
    def test_sealed_recovery_and_corruption(self):
        rows=scenario("BTC/USD")
        with tempfile.TemporaryDirectory() as d:
            with Epoch(d) as a:
                a.append(rows)
                with patch.object(a,"commit_segment",side_effect=OSError("test")):
                    with self.assertRaises(OSError):a.flush(force=True)
            with Epoch(d) as a:
                self.assertEqual(a.recover()["phase"],"closed")
                self.assertEqual(list(a.iter_verified()),rows)
                q=next(a.dir.glob("*/events.parquet"))
                with q.open("ab") as f:f.write(b"tamper")
                with self.assertRaises(ValueError):list(a.iter_verified())
    def test_identity_gap_and_source_fence(self):
        rows=scenario("BTC/USD")
        with tempfile.TemporaryDirectory() as d:
            with Epoch(d) as a:
                a.append(rows[:5])
                with self.assertRaises(ValueError):a.append(rows[6:7])
                self.assertEqual(a.meta()["accepted"],5)
                a.append(rows[5:])
                a.flush(force=True)
                self.assertEqual(len(list(a.iter_verified())),len(rows))
        with tempfile.TemporaryDirectory() as d:
            with Epoch(d) as a:
                a.append([{**e,"source":"kraken"} for e in rows])
                a.flush(force=True)
                with self.assertRaisesRegex(ValueError,"not approved"):replay(a)
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):capture("must-not-be-created","BTC/USD",60,8)
    def test_one_socket_across_rotation(self):
        from websockets.sync.server import serve
        from websockets.sync.client import connect
        calls=[]
        checksum=crc([["100.04","2.0000"]],[["100.00","3.0000"]])
        def handler(ws):
            calls.append(1)
            assert [json.loads(ws.recv())["params"]["channel"] for _ in range(2)]==["book","trade"]
            ws.send(json.dumps({"channel":"book","type":"snapshot","data":[{"symbol":"BTC/USD","asks":[{"price":"100.04","qty":"2.0000"}],"bids":[{"price":"100.00","qty":"3.0000"}],"checksum":checksum}]}))
            for i in range(6):
                stamp=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
                ws.send(json.dumps({"channel":"trade","type":"update","data":[{"symbol":"BTC/USD","trade_id":i,"price":"100.02","qty":"1.0","side":"buy","timestamp":stamp}]}))
            ws.close()
        with tempfile.TemporaryDirectory() as d,patch("market_v16.segments.ROWS",2),serve(handler,"127.0.0.1",0) as server:
            port=server.socket.getsockname()[1]
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                r=run_capture(d,"BTC/USD",10,lambda:connect("ws://127.0.0.1:"+str(port),proxy=None),"synthetic_fixture")
                self.assertEqual(len(calls),1)
                self.assertEqual(r["epoch"]["phase"],"interrupted")
                self.assertEqual(r["epoch"]["accepted"],9)
                self.assertGreater(r["epoch"]["chunks"],1)
                with Epoch(d) as a:
                    rows=list(a.iter_verified())
                    self.assertEqual(len(rows),9)
                    self.assertEqual(rows[-1]["kind"],"gap")
            finally:server.shutdown();thread.join(2)
