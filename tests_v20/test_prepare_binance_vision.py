import io,json,os,re,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest import mock
from market_v18.alpha import digest
from market_v20 import prepare_binance_vision as bv
from market_v20.data import load

EVIDENCE=b"fictional owner decision, unit test only"
TERMS=b"fictional terms copy, unit test only"
ROOT=Path(__file__).resolve().parents[1]

def review(**k):
    r={"schema":bv.SCHEMA,"provider":bv.PROVIDER,"venue":bv.VENUE,"symbols":dict(bv.SYMBOLS),"interval":"1d","start_month":"2025-08","end_month_exclusive":"2025-09","scope":"private_offline_research","terms_version":bv.TERMS_VERSION,"terms_sha256":bv.sha(TERMS),"permission_sha256":bv.sha(EVIDENCE),"rights_review_ref":"Synthetic unit test; no actual authorization","noncommercial_accepted":True,"no_live_use_accepted":True,"no_redistribution_accepted":True,"geography_reviewed":True,"cost_eur":0}
    r.update(k);return r
def klines(month,interval,unit=None,drop=None,zero=None,header=False,price="100.00000000"):
    step=bv.INTERVALS[interval]*60;start=bv.month_start(month);end=bv.month_start(bv.next_month(month))
    unit=unit or (1000000 if month>=bv.MICRO_FROM else 1000)
    lines=[",".join(bv.VISION_HEADER)] if header else []
    for i,ts in enumerate(range(start,end,step)):
        if i==drop:continue
        trades="0" if i==zero else "42"
        lines.append(",".join([str(ts*unit),price,"110.00000000","99.00000000","105.00000000","1.50000000",str((ts+step)*unit-1),"157.5",trades,"0.7","73.5","0"]))
    return ("\n".join(lines)+"\n").encode()
def archive(name,data):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as z:z.writestr(name,data)
    return buf.getvalue()
def downloader(month,interval,corrupt=False,calls=None):
    files={}
    for s in bv.SYMBOLS.values():
        name=f"{s}-{interval}-{month}";raw=archive(name+".csv",klines(month,interval))
        files[f"{s}/{interval}/{name}.zip"]=raw
        files[f"{s}/{interval}/{name}.zip.CHECKSUM"]=f"{bv.sha(b'x' if corrupt else raw)}  {name}.zip\n".encode()
    def get(path,budget):
        if calls is not None:calls.append(path)
        return files[path]
    return get

class ReviewGateTests(unittest.TestCase):
    def test_complete_owner_review_passes(self):
        r=review();a,b=bv.validate_review(r,EVIDENCE,TERMS,digest(r))
        self.assertEqual(b-a,31*86400)
    def test_each_missing_decision_or_mismatch_is_refused(self):
        bad=[("noncommercial_accepted",False),("no_live_use_accepted",False),("no_redistribution_accepted",False),("geography_reviewed",False),("cost_eur",1),("venue","kraken"),("scope","production"),("terms_version","other"),("interval","1m"),("end_month_exclusive","2099-01"),("start_month","2025-09"),("end_month_exclusive","2028-01")]
        for k,v in bad:
            r=review(**{k:v})
            with self.assertRaises(ValueError,msg=k):bv.validate_review(r,EVIDENCE,TERMS,digest(r))
        r=review()
        for e,t,i in ((b"other",TERMS,digest(r)),(EVIDENCE,b"other",digest(r)),(EVIDENCE,TERMS,"bad"),(b"",TERMS,digest(r))):
            with self.assertRaises(ValueError):bv.validate_review(r,e,t,i)
        extra={**r,"live":False}
        with self.assertRaises(ValueError):bv.validate_review(extra,EVIDENCE,TERMS,digest(extra))

class ParseTests(unittest.TestCase):
    def test_microsecond_month_daily_and_optional_header(self):
        for header in (False,True):
            rows=bv.parse_month(klines("2025-08","1d",header=header),"2025-08","1d")
            self.assertEqual(len(rows),31)
            self.assertEqual(rows[0],[bv.month_start("2025-08"),"100.00000000","110.00000000","99.00000000","105.00000000","1.50000000"])
    def test_millisecond_month_before_2025_hourly(self):
        self.assertEqual(len(bv.parse_month(klines("2024-12","1h"),"2024-12","1h")),31*24)
    def test_refuses_wrong_unit_gap_zero_trade_and_bad_values(self):
        cases=[klines("2025-08","1d",unit=1000),klines("2024-12","1d",unit=1000000),klines("2025-08","1d",drop=5),klines("2025-08","1d",zero=3),klines("2025-08","1d",price="120.0"),klines("2025-08","1d",price="1e2"),klines("2025-07","1d")]
        for data in cases:
            with self.assertRaises(ValueError):bv.parse_month(data,"2025-08","1d")
    def test_checksum_and_archive_guards(self):
        raw=archive("BTCEUR-1d-2025-08.csv",b"x")
        self.assertEqual(bv.checksum_digest(f"{bv.sha(raw)}  BTCEUR-1d-2025-08.zip\n".encode(),"BTCEUR-1d-2025-08.zip"),bv.sha(raw))
        with self.assertRaises(ValueError):bv.checksum_digest(f"{bv.sha(raw)}  ETHEUR-1d-2025-08.zip".encode(),"BTCEUR-1d-2025-08.zip")
        with self.assertRaises(ValueError):bv.unzip(raw,"ETHEUR-1d-2025-08.csv")
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:z.writestr("a.csv","1");z.writestr("b.csv","2")
        with self.assertRaises(ValueError):bv.unzip(buf.getvalue(),"a.csv")
        with self.assertRaises(ValueError):bv.fetch("../../etc/passwd",10)

class AcquisitionTests(unittest.TestCase):
    def test_month_then_assembly_feeds_reviewed_loader(self):
        r=review()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"archive";root.mkdir(mode=0o700);calls=[]
            dest=bv.acquire_month(root,r,"2025-08",downloader("2025-08","1d",calls=calls),pause=0)
            self.assertEqual(len(calls),4)
            self.assertTrue(all(c.endswith(".CHECKSUM") for c in calls[0::2]))
            m=json.loads((dest/"manifest.json").read_text())
            self.assertFalse(m["live_orders"]);self.assertEqual(m["inputs"]["BTC"]["bars"],31)
            with self.assertRaises(ValueError):bv.acquire_month(root,r,"2025-08",downloader("2025-08","1d"),pause=0)
            with self.assertRaises(ValueError):bv.acquire_month(root,r,"2025-10",downloader("2025-10","1d"),pause=0)
            out=Path(tmp)/"daily"
            bv.assemble(root,r,b"fictional quality review",out)
            meta=json.loads((out/"ETH.json").read_text())
            self.assertIn("CC BY-NC-SA 4.0",meta["source"])
            rows=load(out/"ETH.csv",meta,"ETH",1440)
            self.assertEqual(len(rows),31);self.assertEqual(rows[0][1:],(100.,110.,99.,105.,1.5))
            self.assertFalse(json.loads((out/"acquisition.json").read_text())["live_orders"])
            (dest/"BTC.csv").write_bytes(b"tampered")
            with self.assertRaises(ValueError):bv.assemble(root,r,b"fictional quality review",Path(tmp)/"invalid")
            self.assertFalse((Path(tmp)/"invalid").exists())
    def test_checksum_mismatch_publishes_nothing(self):
        r=review()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(ValueError):bv.acquire_month(root,r,"2025-08",downloader("2025-08","1d",corrupt=True),pause=0)
            self.assertFalse((root/"2025-08").exists())
    def test_cli_refuses_ci_and_missing_confirmation(self):
        argv=["x","--review","a","--permission-file","b","--terms-file","c","--approved-id","d","--root","e","month","--month","2025-08"]
        for env,args in (({"CI":"true"},argv[:1]+["--confirm-authorized"]+argv[1:]),({"CI":"","GITHUB_ACTIONS":""},argv)):
            with mock.patch.dict(os.environ,env),mock.patch.object(sys,"argv",args),mock.patch("sys.stderr",io.StringIO()):
                with self.assertRaises(SystemExit):bv.main()

class IsolationTests(unittest.TestCase):
    def test_paper_robot_never_reads_binance_vision(self):
        paths=[*ROOT.glob("trader/*.py"),ROOT/"quant_studio/trader_api.py",ROOT/"compose.trader.yaml",*ROOT.glob("market_v20/paper_*.py")]
        self.assertTrue(any(p.name=="engine.py" for p in paths))
        for p in paths:
            if p.exists():self.assertIsNone(re.search(r"binance|prepare_binance_vision|data\.binance\.vision",p.read_text(encoding="utf-8"),re.I),p.name)

if __name__=="__main__":unittest.main()
