import copy,json,tempfile,unittest
from pathlib import Path
from market_v18.alpha import digest
from market_v20.prepare_cryptohft import *

def review(evidence=b"fictional rights test only"):
    return {"schema":SCHEMA,"provider":"CryptoHFTData","venue":VENUE,"symbols":dict(SYMBOLS),"start_day":"2025-08-01","end_day_exclusive":"2025-08-02","scope":"private_offline_research","permission_sha256":sha(evidence),"rights_review_ref":"Synthetic unit test; no actual authorization","upstream_rights_reviewed":True,"private_aggregation_permitted":True,"units_reviewed":True,"time_basis":"provider_received_time_ns","cost_eur":0}
class PreparationTests(unittest.TestCase):
    def test_rights_gate(self):
        e=b"fictional rights test only";r=review(e)
        self.assertEqual(validate_review(r,e,digest(r))[1]-validate_review(r,e,digest(r))[0],DAY)
        for k,v in (("upstream_rights_reviewed",False),("private_aggregation_permitted",False),("venue","wrong"),("cost_eur",1),("end_day_exclusive","2026-09-23")):
            x={**r,k:v}
            with self.assertRaises(ValueError):validate_review(x,e,digest(x))
        with self.assertRaises(ValueError):validate_review(r,b"other",digest(r))
        with self.assertRaises(ValueError):validate_review(r,e,"bad")
    def test_aggregate(self):
        h=epoch("2025-08-01")
        rows=[(h*NS+1,h*1000,"BTCEUR",10,"100","0.1"),(h*NS+2,h*1000,"BTCEUR",11,"110","0.2"),(h*NS+3,h*1000,"BTCEUR",12,"99","0.3")]
        a=aggregate_hour(rows,"BTCEUR",h,9)
        self.assertEqual(a["bar"],[h,"100","110","99","99","0.6"])
        self.assertEqual(a["ticks"],3)
        for rr in ([],rows[:1]+rows[2:],rows+[rows[-1]],list(reversed(rows)),[(h*NS+1,h*NS,"BTCEUR",10,"100","1")],[(h*NS+1,h*1000,"BTCUSDT",10,"100","1")]):
            with self.assertRaises(ValueError):aggregate_hour(rr,"BTCEUR",h,9)
    def test_assembly(self):
        r=review();day=r["start_day"];stamp=epoch(day)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/day;d.mkdir();m={"schema":"v20-cryptohft-day-1","plan_id":digest(r),"day":day,"venue":VENUE,"inputs":{},"live_orders":False}
            for a,s in SYMBOLS.items():
                rows=[[stamp+h*HOUR,"100","110","99","105","0.5"] for h in range(24)]
                raw=encode(rows);put(d/(a+".csv"),raw)
                hours=[{"object":f"{VENUE}/{day}/{h:02d}/{s}_trades.parquet","download_sha256":"a"*64,"ticks":1,"first_id":h,"last_id":h} for h in range(24)]
                m["inputs"][a]={"hours":hours,"csv_sha256":sha(raw),"first_id":0,"last_id":23}
            put_json(d/"manifest.json",m)
            assemble(root,r,1440,b"fictional quality review",root/"daily")
            self.assertEqual(load(root/"daily/BTC.csv",json.loads((root/"daily/BTC.json").read_text()),"BTC",1440),[(stamp,100.,110.,99.,105.,12.)])
            assemble(root,r,60,b"fictional quality review",root/"hourly")
            self.assertEqual(len(load(root/"hourly/ETH.csv",json.loads((root/"hourly/ETH.json").read_text()),"ETH",60)),24)
            (d/"BTC.csv").write_bytes(b"bad")
            with self.assertRaises(ValueError):assemble(root,r,60,b"fictional review",root/"invalid")
            self.assertFalse((root/"invalid").exists())
if __name__=="__main__":unittest.main()
