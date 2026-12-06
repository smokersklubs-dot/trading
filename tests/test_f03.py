import unittest,subprocess,tempfile
from pathlib import Path
from statistics import mean
from math import sqrt
from paper_engine import Candle,simulate
from quant_studio.advanced import fixture,features
from quant_studio.strategies import STRATEGIES,prepared_signal
from quant_studio.lab import ranking,run,CATALOG
from quant_studio.os_queue import prepare,execute
from quant_studio.os_worker import execute_bounded

class F03Tests(unittest.TestCase):
    def test_prepared_strategies_exact(self):
        bars=fixture(100)
        candles=[Candle(b.ts,b.open,b.close) for b in bars]
        closes=[b.close for b in bars]
        for name,s in STRATEGIES.items():
            ref=simulate(candles,signal=s.signal,warmup=s.warmup)
            actual=simulate(candles,signal=prepared_signal(name,closes),warmup=s.warmup)
            self.assertEqual(ref,actual,name)
    def test_rolling_exact(self):
        bars=fixture(90);p=14;f=features(bars,p=p)
        t=[(b.high+b.low+b.close)/3 for b in bars]
        c=[b.close for b in bars]
        for i in range(p-1,len(bars)):
            w=t[i+1-p:i+1];m=mean(w);den=.015*mean(abs(x-mean(w)) for x in w)
            self.assertEqual(f["CCI"][i],(w[-1]-m)/den if den else 0.)
            w=c[i+1-p:i+1]
            self.assertEqual(f["UlcerIndex"][i],sqrt(mean((100*(x/max(w[:j+1])-1))**2 for j,x in enumerate(w))))
    def test_shared_ranking(self):
        bars=fixture(100);rows={r["id"]:r for r in ranking(bars)}
        for name in [*STRATEGIES,*CATALOG]:
            result=run(bars,name)
            self.assertEqual(rows[name],{k:result[k] for k in rows[name] if k!="id"}|{"id":name})
    def test_queue_windows(self):
        bars=fixture(150);meta={"interval_ms":3600000,"source":"fixture"}
        q={"dataset":"demo","entry":{"mode":"all","rules":[["close",">",0]]},"exit":{"mode":"all","rules":[["close","<",0]]},"train":60,"test":30}
        payload=prepare(bars,meta,q)
        self.assertEqual((payload["train"],payload["test"]),(60,30))
        result=execute(bars,meta,payload)
        self.assertEqual(len(result["result"]["folds"]),3)
        self.assertEqual(result,execute_bounded(bars,meta,payload))
        with self.assertRaises(ValueError):prepare(bars,meta,q|{"train":200})
    def test_worker_deadline(self):
        bars=fixture(100)
        with self.assertRaises(subprocess.TimeoutExpired):
            execute_bounded(bars,{}, {},timeout=.001)

class LocalSetupTests(unittest.TestCase):
    def test_no_secret_overwrite(self):
        from scripts.setup_local import initialize
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.assertTrue(initialize(root))
            env=(root/".env").read_text()
            self.assertTrue((root/"history").is_dir())
            self.assertFalse(initialize(root))
            self.assertEqual((root/".env").read_text(),env)
            self.assertNotEqual(env.splitlines()[0].split("=")[1],env.splitlines()[1].split("=")[1])
