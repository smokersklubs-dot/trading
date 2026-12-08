import unittest,json
from decimal import Decimal
from market_v8.events import Envelope,normalize,timestamp_ns,decimal_text,NS,check
from market_v8.book import Book,crc
from market_v8.bars import aggregate

# Numerical fixture from the official Kraken WS v2 checksum guide.
ASKS=[["45285.2","0.00100000"],["45286.4","1.54571953"],["45286.6","1.54571109"],["45289.6","1.54560911"],["45290.2","0.15890660"],["45291.8","1.54553491"],["45294.7","0.04454749"],["45296.1","0.35380000"],["45297.5","0.09945542"],["45299.5","0.18772827"]]
BIDS=[["45283.5","0.10000000"],["45283.4","1.54582015"],["45282.1","0.10000000"],["45281.0","0.10000000"],["45280.3","1.54592586"],["45279.0","0.07990000"],["45277.6","0.03310103"],["45277.5","0.30000000"],["45277.3","1.54602737"],["45276.6","0.15445238"]]

class V8Core(unittest.TestCase):
    def test_official_checksum(self):
        self.assertEqual(crc(ASKS,BIDS),3310070434)
        env=Envelope("synthetic_fixture","BTC/USD");b=Book()
        e=env.make("book_snapshot",0,{"asks":ASKS,"bids":BIDS,"checksum":3310070434})
        b.apply(e);self.assertTrue(b.valid)
        asks=[["45284.0","0.12340000"],*ASKS[:9]]
        update=env.make("book_update",1,{"asks":[["45284.0","1.00000000"],["45284.0","0.12340000"]],"bids":[],"checksum":crc(asks,BIDS)})
        b.apply(update);self.assertEqual(b.levels("asks"),asks)
        b.apply(env.make("book_update",2,{"asks":[["45284.0","0"]],"bids":[],"checksum":crc(ASKS[:9],BIDS)}))
        self.assertEqual(b.levels("asks"),ASKS[:9])
    def test_bad_checksum_and_snapshot(self):
        env=Envelope("synthetic_fixture","BTC/USD");b=Book()
        snap=env.make("book_snapshot",0,{"asks":ASKS,"bids":BIDS,"checksum":3310070434})
        b.apply(snap)
        with self.assertRaises(ValueError):b.apply(env.make("book_update",1,{"asks":[],"bids":[],"checksum":0}))
        self.assertFalse(b.valid);self.assertEqual(b.levels("asks"),[])
        with self.assertRaises(ValueError):b.apply(env.make("book_update",2,{"asks":ASKS,"bids":BIDS,"checksum":3310070434}))
        b.apply(snap);self.assertTrue(b.valid)
    def test_decimal_and_ns(self):
        self.assertEqual(decimal_text(Decimal("0.10000000")),"0.10000000")
        self.assertEqual(decimal_text(Decimal("1.0E-7")),"0.00000010")
        self.assertEqual(timestamp_ns("1970-01-01T00:00:00.123456789Z"),123456789)
        for value in (float("nan"),-1,"NaN","1e99","0","0.0000000000000000001"):
            with self.assertRaises(ValueError):decimal_text(value)
    def test_normalize_trade(self):
        env=Envelope("synthetic_fixture","BTC/USD")
        msg=json.loads('{"channel":"trade","type":"update","data":[{"symbol":"BTC/USD","price":100.1200,"qty":0.00100,"side":"buy","trade_id":7,"timestamp":"1970-01-01T00:00:01.000000001Z"}]}',parse_float=Decimal)
        e=normalize(msg,env,2*NS)[0]
        self.assertEqual(e["payload"]["price"],"100.1200")
        self.assertEqual(e["event_ns"],NS+1)
        with self.assertRaises(ValueError):normalize({**msg,"type":"snapshot"},env,2*NS)
        with self.assertRaises(ValueError):check({**e,"schema":True})
    def fixture(self):
        env=Envelope("synthetic_fixture","BTC/USD")
        out=[env.make("start",0,{"reason":"connected"})]
        for tid,t,price,qty in ((1,100,"10.2","0.1"),(2,200,"9.1","0.2"),(3,300,"11.1","0.3"),(4,2*NS+100,"8.0","0.4")):
            out.append(env.make("trade",t+50,{"trade_id":tid,"price":price,"qty":qty,"side":"buy"},t))
        out.append(env.make("end",5*NS,{"reason":"completed"}));return out
    def test_bars(self):
        out=aggregate(self.fixture())
        self.assertEqual(len(out["1"]),2) # 1-second empty bucket omitted
        self.assertEqual(out["1"][0]["volume"],"0.6")
        self.assertEqual(out["1"][0]["open"],"10.2")
        self.assertEqual(out["1"][0]["close"],"11.1")
        self.assertEqual(out["5"][0]["trades"],4)
        self.assertEqual(out["60"],[])
    def test_gaps_and_duplicates(self):
        e=self.fixture()
        with self.assertRaises(ValueError):aggregate(e[:-1])
        with self.assertRaises(ValueError):aggregate(e[:2]+e[3:])
        changed=[*e];changed[2]={**changed[2],"payload":{**changed[2]["payload"],"trade_id":1}}
        with self.assertRaises(ValueError):aggregate(changed)
