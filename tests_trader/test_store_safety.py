"""Synthetic persistence failures and session ownership; no external data."""

import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest

from trader.store import ControlConflictError, StaleStateError, Store, WriterLockError


class StoreSafetyTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path=Path(temporary.name)/"session.db"

    def open_store(self,readonly=False):
        store=Store(self.path,readonly=readonly)
        self.addCleanup(store.close)
        return store

    def start_writer(self):
        store=self.open_store()
        store.acquire_writer()
        store.commit(100,{"kill":False},[{"ts":100,"kind":"initial"}],
                     {"ts":100,"equity":"10000"},
                     [("daily","2026-01-01",{"orders":0})],expected_cursor=None)
        return store

    def contents(self,store):
        return {table:store.db.execute("SELECT * FROM "+table+" ORDER BY 1").fetchall()
                for table in ("meta","state","events","snapshots","reports","controls")}

    def test_initialization_failure_rolls_back_metadata_and_state_then_retries(self):
        store=self.open_store()
        store.acquire_writer()
        metadata=(("config",{"capital":10000}),("feed",{"source":"synthetic_fixture"}))
        before=self.contents(store)
        store.db.execute("""CREATE TRIGGER test_initialization_failure BEFORE INSERT ON reports
            BEGIN SELECT RAISE(ABORT,'injected initialization failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError,"injected initialization"):
            store.commit(100,{"kill":False},[{"ts":100,"kind":"initial"}],
                         {"ts":100,"equity":"10000"},
                         [("daily","2026-01-01",{"orders":0})],
                         expected_cursor=None,metadata=metadata)
        self.assertEqual(self.contents(store),before)
        self.assertFalse(store.db.in_transaction)
        store.db.execute("DROP TRIGGER test_initialization_failure")
        store.close()

        # A fresh process/connection can initialize the previously failed session.
        store=self.open_store()
        store.acquire_writer()
        store.commit(100,{"kill":False},[{"ts":100,"kind":"initial"}],
                     {"ts":100,"equity":"10000"},
                     [("daily","2026-01-01",{"orders":0})],
                     expected_cursor=None,metadata=iter(metadata))
        self.assertEqual(store.load(),(100,{"kill":False}))
        self.assertEqual(store.meta("config"),{"capital":10000})
        self.assertEqual(store.meta("feed"),{"source":"synthetic_fixture"})
        self.assertEqual(len(store.events()),1)

    def test_legacy_partial_metadata_must_match_before_initialization_can_resume(self):
        store=self.open_store()
        store.acquire_writer()
        store.set_meta("config",{"capital":10000,"real_money":False})
        original=store.db.execute("SELECT v FROM meta WHERE k='config'").fetchone()[0]
        before=self.contents(store)
        with self.assertRaisesRegex(ValueError,"Existing metadata differs"):
            store.commit(100,{"kill":False},[],expected_cursor=None,
                         metadata=(("feed",{"source":"synthetic_fixture"}),
                                   ("config",{"capital":50000,"real_money":False})))
        self.assertEqual(self.contents(store),before)

        # JSON object key order is immaterial, but old metadata is not rewritten.
        store.commit(100,{"kill":False},[],expected_cursor=None,
                     metadata=(("feed",{"source":"synthetic_fixture"}),
                               ("config",{"real_money":False,"capital":10000})))
        self.assertEqual(store.load(),(100,{"kill":False}))
        self.assertEqual(store.meta("feed"),{"source":"synthetic_fixture"})
        self.assertEqual(store.db.execute("SELECT v FROM meta WHERE k='config'").fetchone()[0],original)
        with self.assertRaises(sqlite3.IntegrityError):
            store.set_meta("config",{"capital":10000,"real_money":False})

    def test_late_write_failure_rolls_back_state_journal_reports_and_control_ack(self):
        store=self.start_writer()
        store.request("kill")
        command=store.pending_controls()[0][0]
        before=self.contents(store)
        store.db.execute("""CREATE TRIGGER test_report_failure BEFORE INSERT ON reports
            WHEN NEW.day='2026-01-02'
            BEGIN SELECT RAISE(ABORT,'injected report write failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError,"injected report"):
            store.commit(200,{"kill":True},[{"ts":200,"kind":"kill"}],
                         {"ts":200,"equity":"10000"},
                         [("daily","2026-01-02",{"orders":0})],
                         expected_cursor=100,applied_controls=[command])
        self.assertFalse(store.db.in_transaction)
        self.assertEqual(self.contents(store),before)

        # A retry applies the command exactly once with its matching journal.
        store.db.execute("DROP TRIGGER test_report_failure")
        store.commit(200,{"kill":True},[{"ts":200,"kind":"kill"}],
                     {"ts":200,"equity":"10000"},
                     [("daily","2026-01-02",{"orders":0})],
                     expected_cursor=100,applied_controls=[command])
        self.assertEqual(store.load(),(200,{"kill":True}))
        self.assertEqual(store.pending_controls(),[])
        self.assertEqual([event["kind"] for event in store.events()],["kill","initial"])
        self.assertEqual(len(store.snapshots()),2)
        self.assertEqual(store.report("daily","2026-01-02"),{"orders":0})

    def test_stale_cursor_and_reinitialization_cannot_overwrite_committed_state(self):
        store=self.start_writer()
        store.commit(200,{"kill":False},[],expected_cursor=100)
        store.request("kill")
        command=store.pending_controls()[0][0]
        before=self.contents(store)
        for expected in (100,None):
            with self.subTest(expected_cursor=expected),self.assertRaises(StaleStateError):
                store.commit(300,{"kill":True},[{"ts":300,"kind":"kill"}],
                             expected_cursor=expected,applied_controls=[command])
            self.assertEqual(self.contents(store),before)

    def test_expected_cursor_is_required_and_none_means_absent_row(self):
        store=self.open_store()
        store.acquire_writer()
        with self.assertRaises(TypeError):
            store.commit(100,{"kill":False},[])
        with self.assertRaises(StaleStateError):
            store.commit(100,{"kill":False},[],expected_cursor=50)
        self.assertEqual(store.load(),(None,None))
        store.commit(100,{"kill":False},[],expected_cursor=None)

    def test_missing_or_previously_applied_control_rejects_the_whole_commit(self):
        store=self.start_writer()
        store.request("kill")
        command=store.pending_controls()[0][0]
        before=self.contents(store)
        with self.assertRaises(ControlConflictError):
            store.commit(200,{"kill":True},[],expected_cursor=100,
                         applied_controls=[command,command+1])
        self.assertEqual(self.contents(store),before)
        store.commit(200,{"kill":True},[],expected_cursor=100,applied_controls=[command])
        before=self.contents(store)
        with self.assertRaises(ControlConflictError):
            store.commit(300,{"kill":False},[],expected_cursor=200,applied_controls=[command])
        self.assertEqual(self.contents(store),before)

    def test_control_connection_stays_usable_and_later_commands_stay_pending(self):
        writer=self.start_writer()
        controls=self.open_store()
        reader=self.open_store(readonly=True)
        controls.request("kill")
        observed=writer.pending_controls()
        controls.request("resume")
        self.assertEqual(reader.load(),(100,{"kill":False}))
        writer.commit(200,{"kill":True},[{"ts":200,"kind":"kill"}],
                      expected_cursor=100,applied_controls=[observed[0][0]])
        self.assertEqual(reader.load(),(200,{"kill":True}))
        self.assertEqual([kind for _,kind,_ in controls.pending_controls()],["resume"])
        with self.assertRaises(WriterLockError):reader.acquire_writer()

    def test_runtime_mutations_require_writer_authority(self):
        store=self.open_store()
        store.request("kill")
        with self.assertRaises(WriterLockError):
            store.commit(100,{},[],expected_cursor=None)
        with self.assertRaises(WriterLockError):store.note([{"ts":100,"kind":"note"}])
        with self.assertRaises(WriterLockError):store.set_meta("config",{})
        self.assertEqual(store.load(),(None,None))
        self.assertEqual(store.events(),[])

    def test_two_store_instances_cannot_own_the_same_session(self):
        first=self.start_writer()
        second=self.open_store()
        with self.assertRaises(WriterLockError):second.acquire_writer()
        first.acquire_writer()  # Idempotent for the current connection only.
        first.close()
        second.acquire_writer()
        second.commit(200,{"kill":True},[],expected_cursor=100)
        lock_path=self.path.with_name(self.path.name+".writer.lock")
        self.assertEqual(stat.S_IMODE(lock_path.stat().st_mode),0o600)
        second.close()
        self.assertTrue(lock_path.is_file())  # Never unlink a live lock inode.

    def test_writer_exclusion_and_release_across_processes(self):
        writer=self.start_writer()
        script="""
import sys
from trader.store import Store, WriterLockError
store=Store(sys.argv[1])
try:
    try:
        store.acquire_writer()
    except WriterLockError:
        print('blocked')
    else:
        print('acquired')
finally:
    store.close()
"""
        def attempt():
            result=subprocess.run([sys.executable,"-c",script,str(self.path)],
                                  cwd=Path(__file__).resolve().parents[1],
                                  capture_output=True,text=True,timeout=15,check=True)
            return result.stdout.strip()
        self.assertEqual(attempt(),"blocked")
        writer.close()
        self.assertEqual(attempt(),"acquired")

    def test_symlink_and_publicly_accessible_lock_files_are_rejected(self):
        store=self.open_store()
        lock_path=self.path.with_name(self.path.name+".writer.lock")
        target=self.path.with_name("unrelated.txt")
        target.write_text("preserve this file")
        lock_path.symlink_to(target)
        with self.assertRaises(WriterLockError):store.acquire_writer()
        self.assertEqual(target.read_text(),"preserve this file")
        lock_path.unlink()
        lock_path.touch(mode=0o600)
        os.chmod(lock_path,0o644)
        with self.assertRaises(WriterLockError):store.acquire_writer()
        os.chmod(lock_path,0o600)
        store.acquire_writer()

    def test_replacing_lock_inode_revokes_writer_authority(self):
        writer=self.start_writer()
        lock_path=self.path.with_name(self.path.name+".writer.lock")
        lock_path.unlink()
        lock_path.touch(mode=0o600)
        with self.assertRaises(WriterLockError):
            writer.commit(200,{"kill":True},[],expected_cursor=100)
        self.assertEqual(writer.load(),(100,{"kill":False}))


if __name__=="__main__":
    unittest.main()
