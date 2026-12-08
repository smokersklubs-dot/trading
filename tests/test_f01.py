import unittest,asyncio
from quant_studio.http_guard import BodyLimit
from quant_studio.advanced import fixture
from quant_studio.paper_stream import Session,step
from dataclasses import replace

class GuardTests(unittest.TestCase):
    def run_guard(self,chunks,headers=()):
        async def scenario():
            messages=iter([{"type":"http.request","body":part,"more_body":i<len(chunks)-1} for i,part in enumerate(chunks)])
            sent=[];called=[]
            async def receive(): return next(messages)
            async def send(msg): sent.append(msg)
            async def app(scope,receive,send):
                called.append((await receive())["body"])
                await send({"type":"http.response.start","status":200,"headers":[]})
            await BodyLimit(app,limit=8)({"type":"http","method":"POST","headers":list(headers)},receive,send)
            return sent[0]["status"],called
        return asyncio.run(scenario())
    def test_fragmented_request(self):
        self.assertEqual(self.run_guard([b"abc",b"def"]),(200,[b"abcdef"]))
    def test_chunked_oversize(self):
        self.assertEqual(self.run_guard([b"12345",b"6789"]),(413,[]))
    def test_declared_oversize(self):
        self.assertEqual(self.run_guard([b""],[(b"content-length",b"100")]),(413,[]))
    def test_invalid_length(self):
        self.assertEqual(self.run_guard([b""],[(b"content-length",b"-1")]),(400,[]))
    def test_mismatch(self):
        self.assertEqual(self.run_guard([b"abc"],[(b"content-length",b"2")]),(400,[]))
    def test_duplicate_length(self):
        self.assertEqual(self.run_guard([b""],[(b"content-length",b"0"),(b"content-length",b"0")]),(400,[]))
    def test_malformed_bar_halts(self):
        b=fixture(1)[0];s=Session();s.pending="BUY"
        with self.assertRaises(ValueError): step(s,replace(b,high=0),b.ts+s.interval)
        self.assertTrue(s.halted);self.assertIsNone(s.pending)
