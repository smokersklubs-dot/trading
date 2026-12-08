import unittest
from dataclasses import replace
from quant_studio.advanced import fixture
from quant_studio.warehouse import read_csv,canonical,snapshot,combine,resample,identity,check
from quant_studio.warehouse_report import compare

HOUR=3600000
def meta(bars):
    return snapshot(bars,asset="DEMO",quote="USD",venue="fixture",interval=HOUR,source="synthetic fixture",
        license_ref="test",permission_ref="test",volume_unit="base")

class WarehouseTests(unittest.TestCase):
    def test_roundtrip(self):
        bars=fixture(48);ident,raw,m=meta(bars)
        self.assertEqual(read_csv(raw,HOUR),bars)
        self.assertEqual(identity(raw,m),ident)
        self.assertNotEqual(identity(raw,m|{"quote":"EUR"}),ident)
    def test_bad_rows(self):
        b=fixture(10)
        with self.assertRaises(ValueError):read_csv(canonical(b[:3]+b[4:]),HOUR)
        with self.assertRaises(ValueError):read_csv(canonical(b[:3]+[b[2]]+b[3:]),HOUR)
        with self.assertRaises(ValueError):read_csv(canonical([replace(b[0],volume=float("nan"))]),HOUR)
        with self.assertRaises(ValueError):check(b,HOUR,now_ms=0)
    def test_sync(self):
        b=fixture(48)
        self.assertEqual(combine(b[:30],b[20:],HOUR),b)
        with self.assertRaises(ValueError):combine(b[:30],[replace(b[29],volume=0)]+b[30:],HOUR)
        with self.assertRaises(ValueError):combine(b[:30],b[31:],HOUR)
    def test_downsample(self):
        b=fixture(48)
        r=resample(b,HOUR,24*HOUR)
        self.assertEqual(len(r),2)
        self.assertEqual((r[0].open,r[0].close,r[0].high,r[0].low,r[0].volume),(b[0].open,b[23].close,max(x.high for x in b[:24]),min(x.low for x in b[:24]),sum(x.volume for x in b[:24])))
        with self.assertRaises(ValueError):resample(b[1:],HOUR,24*HOUR)
        with self.assertRaises(ValueError):resample(b,HOUR,60000)
    def test_comparison(self):
        b=fixture(180);a=meta(b)[2]
        r=compare([("A",b,a),("B",b[10:],a)])
        self.assertEqual(r["count_per_dataset"],170)
        self.assertEqual(r["evaluation_count"],51)
        self.assertEqual(len(r["datasets"][0]["evaluation"]),20)
        self.assertEqual(r["datasets"][0]["evaluation"],r["datasets"][1]["evaluation"])
    def test_mixed_intervals_rejected(self):
        b=fixture(180);a=meta(b)[2]
        with self.assertRaises(ValueError):compare([("A",b,a),("B",b,a|{"interval_ms":86400000})])
