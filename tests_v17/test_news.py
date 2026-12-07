import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from market_v17.news import Journal,parse,synthetic_feed,collect_once,fetch_official
from market_v8.events import NS
T=1700000010*NS
class NewsTests(unittest.TestCase):
    def test_metadata_dedup_and_point_in_time(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"news.sqlite"
            with Journal(p) as j:
                self.assertEqual(j.ingest(synthetic_feed(),"fed",T),1)
                self.assertEqual(j.ingest(synthetic_feed(),"fed",T+NS),0)
                self.assertFalse(j.asof(T-1))
                self.assertEqual(j.asof(T+NS)[0]["first_seen_ns"],str(T))
                self.assertEqual(j.ingest(synthetic_feed("Fictional corrected inflation announcement"),"fed",T+2*NS),1)
                self.assertEqual(j.asof(T+NS)[0]["topics"],["monetary_policy"])
                self.assertEqual(j.asof(T+2*NS)[0]["topics"],["inflation"])
            with Journal(p) as j:
                self.assertEqual(len(j.asof(T+3*NS)),1)
                self.assertEqual(j.db.execute("SELECT count(*) FROM versions").fetchone()[0],2)
    def test_xml_and_external_link_rejected(self):
        for raw in (b'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><rss>&x;</rss>',
                    synthetic_feed().replace(b"www.federalreserve.gov",b"example.com"),
                    synthetic_feed().replace(b"2023",b"2030")):
            with self.assertRaises(ValueError):parse(raw,"fed",T)
    def test_scope_and_paid_data_gate(self):
        review={"source":"fed","scope":"private_news_metadata_research","reviewed":True,"cost_eur":1,"reference":"test"}
        with patch("market_v17.news.build_opener") as opener:
            with self.assertRaises(ValueError):fetch_official("fed",review,"Test test@example.com")
            opener.assert_not_called()
    def test_throttle_and_clock(self):
        with tempfile.TemporaryDirectory() as d,patch("market_v17.news.time.time_ns",return_value=T+NS):
            with Journal(Path(d)/"news.sqlite") as j:
                j.ingest(synthetic_feed(),"fed",T)
                with patch("market_v17.news.fetch_official") as fetch:
                    with self.assertRaises(ValueError):collect_once(j,"fed",{},"test")
                    fetch.assert_not_called()
                with self.assertRaises(ValueError):j.ingest(synthetic_feed(),"fed",T-1)
