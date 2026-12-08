import json,unittest
from market_v20.prepare_kraken import select,parse_api,DAY
class AcquisitionTests(unittest.TestCase):
    def test_closed_api(self):
        base=1704067200
        data={"error":[],"result":{"XXBTZEUR":[[base,"1","2","1","2","1.5","3",2],[base+DAY,"2","3","2","3","2.5","4",3]],"last":base}}
        rows=parse_api(json.dumps(data).encode(),"BTC",base+DAY+10)
        self.assertEqual(rows,[[base,"1","2","1","2","3",2]])
        with self.assertRaises(ValueError): parse_api(json.dumps(data).encode(),"ETH",base+DAY+10)
        data["error"]=["EGeneral:error"]
        with self.assertRaises(ValueError): parse_api(json.dumps(data).encode(),"BTC",base+DAY+10)
    def test_window(self):
        base=1704067200
        rows=[[base+i*DAY,1,2,1,2,3,4] for i in range(3)]
        self.assertEqual(select(rows,base+DAY,base+3*DAY,DAY),rows[1:])
        with self.assertRaises(ValueError): select(rows[::2],base,base+3*DAY,DAY)
        with self.assertRaises(ValueError): select(rows,base,base+4*DAY,DAY)
if __name__=="__main__":unittest.main()
