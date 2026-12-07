import tempfile,unittest,threading,json
from pathlib import Path
from datetime import datetime,timezone
from market_v8.store import verify
from market_v8.pipeline import summarize
from market_v9.fixtures import scenario
from market_v15.archive import Archive
from market_v15.collector import run_capture

class ArchiveTests(unittest.TestCase):
    def test_wal_prefix_restart_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            rows=scenario("BTC/USD");sid=rows[0]["session"];a=Archive(d)
            try:
                self.assertEqual(a.append(rows[:20]),20)
                self.assertEqual(a.flush(sid,force=True),20)
                self.assertEqual(a.append(rows[:20]),20)
                e=rows[2];bad={**e,"payload":{**e["payload"],"qty":"9"}}
                with self.assertRaises(ValueError):a.append([bad])
            finally:a.close()
            a=Archive(d)
            try:
                self.assertEqual(a.flush(sid,force=True),20)
                a.append(rows[20:]);report=a.export(sid)
                self.assertEqual(report["events"],len(rows))
                self.assertEqual(report["state"],"closed")
                self.assertEqual(verify(Path(d)/"parquet"/sid)[0],rows)
                self.assertEqual(a.export(sid),report)
            finally:a.close()
    def test_interruption_preserves_prefix_no_stitch(self):
        with tempfile.TemporaryDirectory() as d:
            rows=scenario("BTC/USD");sid=rows[0]["session"]
            a=Archive(d)
            try:a.append(rows[:25]);a.flush(sid,force=True)
            finally:a.close()
            a=Archive(d)
            try:
                self.assertEqual(a.interrupt_open(),[sid])
                r=a.export(sid);self.assertEqual(r["state"],"interrupted")
                self.assertEqual(summarize(Path(d)/"parquet"/sid)["capture_state"],"incomplete_or_gap")
                with self.assertRaises(ValueError):a.append(rows[25:26])
            finally:a.close()
    def test_corrupt_published_prefix_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            rows=scenario("BTC/USD");sid=rows[0]["session"];a=Archive(d)
            try:a.append(rows[:20]);a.flush(sid,force=True)
            finally:a.close()
            p=next((Path(d)/"parquet"/sid).glob("*/events.parquet"))
            with p.open("ab") as f:f.write(b"bad")
            a=Archive(d)
            try:
                a.interrupt_open()
                with self.assertRaises(ValueError):a.export(sid)
            finally:a.close()
    def test_real_loopback_disconnect_and_reconnect(self):
        from websockets.sync.server import serve
        from websockets.sync.client import connect
        from market_v8.book import crc
        checksum=crc([["100.04","2.0000"]],[["100.00","3.0000"]])
        def handler(ws):
            channels=[json.loads(ws.recv())["params"]["channel"] for _ in range(2)]
            assert channels==["book","trade"]
            ws.send(json.dumps({"channel":"book","type":"snapshot","data":[{"symbol":"BTC/USD","asks":[{"price":"100.04","qty":"2.0000"}],"bids":[{"price":"100.00","qty":"3.0000"}],"checksum":checksum}]}))
            stamp=datetime.now(timezone.utc).isoformat().replace("+00:00","Z")
            ws.send(json.dumps({"channel":"trade","type":"update","data":[{"symbol":"BTC/USD","trade_id":1,"price":"100.02","qty":"1.0","side":"buy","timestamp":stamp}]}))
            ws.close()
        with tempfile.TemporaryDirectory() as d,serve(handler,"127.0.0.1",0) as server:
            port=server.socket.getsockname()[1]
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                r=run_capture(d,"BTC/USD",15,lambda:connect("ws://127.0.0.1:"+str(port),proxy=None),"synthetic_fixture",max_attempts=2,sleep=lambda _:None)
                self.assertEqual(r["attempts"],2)
                self.assertEqual(len({x["session"] for x in r["captures"]}),2)
                self.assertTrue(all(x["state"]=="interrupted" and x["events"]==4 for x in r["captures"]))
                self.assertFalse(r["paper_connected"])
            finally:server.shutdown();thread.join(2)
