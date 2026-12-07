import unittest,tempfile,json
from pathlib import Path
from scripts.storage_v16 import estimate
from scripts.check_compose_v16 import verify
from market_v15.backup_v16 import snapshot,inventory,restore
from unittest.mock import patch

class V16Tests(unittest.TestCase):
    def test_capacity(self):
        r=estimate(2,50,200,90,3,2,.25)
        self.assertEqual(r["raw_gb_per_day"],1.728)
        self.assertEqual(r["parquet_primary_gb"],51.84)
        self.assertEqual(r["aggregate_capacity_gb"],140.544)
        for args in ((2,0,200,90,3,2,.25),(2,50,200,90,0,2,.25),(2,50,200,90,3,2,1)):
            with self.assertRaises(ValueError):estimate(*args)
    def test_snapshot_integrity_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"state";src.mkdir();(src/"paper.sqlite").write_bytes(b"test fixture, not a database")
            dst=root/"backup";m=snapshot(src,dst)
            self.assertEqual(inventory(dst/"state"),m["files"])
            with self.assertRaises(ValueError):snapshot(src,dst)
            with self.assertRaises(ValueError):snapshot(src,src/"inside")
            (dst/"state"/"paper.sqlite").write_bytes(b"tamper")
            with self.assertRaisesRegex(ValueError,"integrity"):restore(dst,root/"restore")
    def test_backup_busy(self):
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"state";src.mkdir();(src/"paper.sqlite").write_bytes(b"test")
            with (src/".runner.lock").open("w") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):snapshot(src,root/"backup")
    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"state";src.mkdir();(root/"elsewhere").write_text("private")
            (src/"paper.sqlite").symlink_to(root/"elsewhere")
            with self.assertRaises(ValueError):inventory(src)
    def test_compose_guards(self):
        services={s:{} for s in ("db","bootstrap","terminal","worker","monitor","paper-report-init","paper-v15")}
        services["terminal"]={"ports":[{"host_ip":"127.0.0.1","published":"8000","target":8000}],
            "environment":{"DATABASE_URL":"postgresql://sklubs_app:ci@db/trading"},
            "volumes":[{"target":"/data/v15-reports","source":"reports","read_only":True}]}
        services["paper-v15"]={"network_mode":"none","read_only":True,"cap_drop":["ALL"],
            "volumes":[{"target":"/state","source":"state","type":"volume"},{"target":"/reports","source":"reports","type":"volume"}]}
        d={"services":services,"networks":{"backend":{"internal":True}}}
        self.assertTrue(verify(d)["private_volume"])
        services["paper-v15"]["environment"]={"DATABASE_URL":"unsafe"}
        with self.assertRaises(ValueError):verify(d)
        del services["paper-v15"]["environment"]
        services["terminal"]["ports"][0]["host_ip"]="0.0.0.0"
        with self.assertRaises(ValueError):verify(d)
