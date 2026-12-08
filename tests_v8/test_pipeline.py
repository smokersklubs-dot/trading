import tempfile,unittest,json,time,threading,os
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from datetime import datetime,timezone
from market_v8.pipeline import demo,Capture,summarize
from market_v8.events import Envelope,NS
from market_v8.store import Writer,verify
from market_v8.book import crc
from market_v8.collector import collect,one_connection,reconnect

class PipelineTests(unittest.TestCase):
    def test_parquet_roundtrip_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            r=demo(d,"BTC/USD")
            self.assertEqual(r["events"],542);self.assertEqual(r["trades"],360)
            self.assertEqual(r["checksums_ok"],180);self.assertEqual(r["gaps"],0)
            self.assertEqual(r["bar_counts"]["1"],180)
            self.assertEqual(r["bar_counts"]["5"],36)
            self.assertEqual(r["bar_counts"]["60"],3)
            self.assertEqual(r["bar_counts"]["3600"],0)
            path=Path(d)/r["session"]
            e,m=verify(path);self.assertEqual(len(e),542)
            self.assertEqual(summarize(path),r)
            p=next(path.glob("*/events.parquet"))
            with p.open("ab") as f:f.write(b"tamper")
            with self.assertRaises(ValueError):verify(path)
    def test_multiple_chunks_and_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            env=Envelope("synthetic_fixture","ETH/USD");w=Writer(d,env.session)
            try:
                a=env.make("start",0,{"reason":"connected"})
                b=env.make("trade",NS,{"trade_id":1,"price":"100","qty":"1","side":"buy"},NS)
                w.append([a]);w.append([b])
                self.assertEqual(len(verify(w.path)[1]),2)
                self.assertEqual(summarize(w.path)["capture_state"],"incomplete_or_gap")
                (w.path/".pending-test").mkdir()
                with self.assertRaises(ValueError):verify(w.path)
            finally:w.close()
    def test_permission_before_network(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{},clear=True):
            with patch("websockets.sync.client.connect") as conn:
                with self.assertRaises(ValueError):collect(d,"BTC/USD",60)
                conn.assert_not_called();self.assertEqual(list(Path(d).iterdir()),[])
    def test_duplicate_invalidates_capture(self):
        with tempfile.TemporaryDirectory() as d:
            cap=Capture(d,"synthetic_fixture","BTC/USD")
            try:
                cap.start(0)
                data={"symbol":"BTC/USD","trade_id":1,"price":Decimal("100.01"),"qty":Decimal("1"),"side":"buy","timestamp":"1970-01-01T00:00:01Z"}
                msg={"channel":"trade","type":"update","data":[data]}
                cap.message(msg,NS+1)
                with self.assertRaises(ValueError):cap.message(msg,NS+2)
                cap.finish("invalid_data",NS+3)
            finally:cap.close()
            r=summarize(cap.writer.path);self.assertEqual(r["gaps"],1);self.assertEqual(sum(r["bar_counts"].values()),0)
    def test_real_loopback_websocket_disconnect(self):
        from websockets.sync.server import serve
        from websockets.sync.client import connect
        asks=[["101.00","1.000"]];bids=[["100.00","2.000"]]
        checksum=crc(asks,bids)
        def handler(ws):
            subscriptions=[json.loads(ws.recv()),json.loads(ws.recv())]
            assert [x["params"]["channel"] for x in subscriptions]==["book","trade"]
            ws.send('{"channel":"book","type":"snapshot","data":[{"symbol":"BTC/USD","asks":[{"price":101.00,"qty":1.000}],"bids":[{"price":100.00,"qty":2.000}],"checksum":'+str(checksum)+'}]}')
            stamp=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
            ws.send(json.dumps({"channel":"trade","type":"update","data":[{"symbol":"BTC/USD","price":100,"qty":1,"trade_id":1,"side":"buy","timestamp":stamp}]}))
            ws.close()
        with tempfile.TemporaryDirectory() as d,serve(handler,"127.0.0.1",0) as server:
            port=server.socket.getsockname()[1]
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            r=one_connection(d,"BTC/USD",lambda:connect("ws://127.0.0.1:"+str(port),proxy=None),5,source="synthetic_fixture")
            self.assertEqual(r["reason"],"disconnect")
            self.assertEqual(r["session"]["checksums_ok"],1)
            self.assertEqual(r["session"]["trades"],1)
            self.assertEqual(r["session"]["gaps"],1)
            self.assertEqual(r["session"]["capture_state"],"incomplete_or_gap")
            server.shutdown();thread.join(2)
    def test_reconnect_separate_sessions(self):
        class Clock:
            t=0
            def mono(self):return self.t
            def ns(self):return int(self.t*NS)
            def sleep(self,x):self.t+=x
        c=Clock()
        class Drop:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def send(self,s):pass
            def recv(self,timeout):c.t+=.1;raise OSError("test disconnect")
        with tempfile.TemporaryDirectory() as d:
            r=reconnect(d,"ETH/USD",Drop,60,c.ns,c.mono,c.sleep,"synthetic_fixture")
            self.assertEqual(r["attempts"],4)
            self.assertEqual(len({s["session"]["session"] for s in r["sessions"]}),4)
            self.assertTrue(all(s["session"]["gaps"]==1 for s in r["sessions"]))
