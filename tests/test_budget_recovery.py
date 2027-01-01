"""Crash, clock and missing-file recovery of the durable ledgers. Synthetic data only."""
from contextlib import closing
import pathlib, shutil, sqlite3, tempfile, unittest

from custom_components.vz_fritz_sms.budget import AttemptBudget, DeletionLedger
from custom_components.vz_fritz_sms.router import RouterError

MARKER=b"VZ-SMS-QUOTA-v1\n"
SCHEMA="CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))"
NOW=6000


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.dir=pathlib.Path(self.tmp.name);self.path=self.dir/'attempts.db';self.now=NOW

    def budget(self,path=None):
        b=AttemptBudget(path or self.path);b._clock=lambda:self.now;b._monotonic=lambda:self.now;return b

    def seed(self,path,count=801):
        """Committed ledger: ids 1..count, one per second, newest 100 s old."""
        rows=[(i,float(NOW-100-count+i),'router_accepted') for i in range(1,count+1)]
        with closing(sqlite3.connect(path)) as db, db:
            db.execute(SCHEMA);db.execute('PRAGMA user_version=1')
            db.executemany('INSERT INTO attempts VALUES (?,?,?)',rows)
        return rows

    def rows(self,path):
        with closing(sqlite3.connect(path)) as db:
            return db.execute('SELECT id,at,state FROM attempts ORDER BY id').fetchall()

    def files(self):
        return {p.name:p.read_bytes() for p in self.dir.iterdir() if p.is_file()}


class HotJournal(Base):
    def crashed_copy(self,name,*,marker=True):
        """Snapshot DB and journal of a writer stopped mid-transaction, after spill."""
        source=self.dir/(name+'.source');self.seed(source);committed=source.read_bytes()
        target=self.dir/name;journal=self.dir/(name+'-journal')
        db=sqlite3.connect(source,isolation_level=None)
        try:
            db.execute('PRAGMA cache_size=1');db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE');db.execute('DELETE FROM attempts')
            db.executemany("INSERT INTO attempts(at,state) VALUES (?,'not_started')",[(float(NOW),)]*20000)
            shutil.copyfile(source,target);shutil.copyfile(str(source)+'-journal',journal)
            db.execute('ROLLBACK')
        finally:db.close()
        # Prove the fixture: uncommitted pages on disk, and read-only cannot read it.
        self.assertNotEqual(target.read_bytes(),committed)
        probe=self.dir/(name+'.probe');shutil.copyfile(target,probe);shutil.copyfile(journal,str(probe)+'-journal')
        with closing(sqlite3.connect(probe.as_uri()+'?mode=ro',uri=True)) as ro:
            with self.assertRaises(sqlite3.OperationalError):ro.execute('SELECT COUNT(*) FROM attempts').fetchone()
        if marker:(self.dir/(name+'.initialized')).write_bytes(MARKER)
        return target,journal

    async def test_status_recovers_and_preserves_every_row(self):
        path,journal=self.crashed_copy('attempts.db')
        status=await self.budget(path).status()
        self.assertEqual(status,{'last_outcome':'router_accepted','review_outcome':'router_accepted','attempt_id':801,'attempt_unix':NOW-100.0})
        self.assertFalse(journal.exists())
        self.assertEqual(self.rows(path),[(i,float(NOW-901+i),'router_accepted') for i in range(1,802)])

    async def test_reserve_after_recovery_keeps_quota(self):
        path,_=self.crashed_copy('attempts.db')
        with self.assertRaisesRegex(RouterError,'cinque tentativi'):await self.budget(path).reserve()
        self.assertEqual(len(self.rows(path)),801)

    async def test_marker_missing_hot_journal_recovers_without_reset(self):
        path,_=self.crashed_copy('attempts.db',marker=False)
        self.assertEqual((await self.budget(path).status())['attempt_id'],801)
        self.assertFalse((self.dir/'attempts.db.initialized').exists())
        with self.assertRaisesRegex(RouterError,'cinque tentativi'):await self.budget(path).reserve()
        self.assertEqual(len(self.rows(path)),801)
        self.assertEqual((self.dir/'attempts.db.initialized').read_bytes(),MARKER)


class MissingOrDamaged(Base):
    async def assert_blocked_untouched(self,ledger_call,message):
        before=self.files()
        with self.assertRaisesRegex(RouterError,message):await ledger_call()
        self.assertEqual(self.files(),before)

    async def test_orphan_journal_never_starts_a_new_ledger(self):
        (self.dir/'attempts.db-journal').write_bytes(b'synthetic journal')
        for marker in (False,True):
            if marker:(self.dir/'attempts.db.initialized').write_bytes(MARKER)
            await self.assert_blocked_untouched(self.budget().status,'senza database')
            await self.assert_blocked_untouched(self.budget().reserve,'senza database')
        await self.assert_blocked_untouched(lambda:self.budget().settle(1,'uncertain'),'senza database')

    async def test_empty_database_keeps_its_journal(self):
        self.path.write_bytes(b'');(self.dir/'attempts.db-journal').write_bytes(b'synthetic journal')
        (self.dir/'attempts.db.initialized').write_bytes(MARKER)
        await self.assert_blocked_untouched(self.budget().status,'vuoto')
        await self.assert_blocked_untouched(self.budget().reserve,'vuoto')

    async def test_truncated_marker_stays_blocked_until_manual_repair(self):
        rows=self.seed(self.path,3);marker=self.dir/'attempts.db.initialized'
        for partial in (b'',MARKER[:5]):
            marker.write_bytes(partial)
            await self.assert_blocked_untouched(self.budget().status,'Indicatore')
            await self.assert_blocked_untouched(self.budget().reserve,'Indicatore')
        marker.write_bytes(MARKER)
        self.assertEqual((await self.budget().status())['attempt_id'],3)
        self.assertEqual(self.rows(self.path),rows)

    async def test_healthy_status_does_not_write(self):
        self.seed(self.path,3);(self.dir/'attempts.db.initialized').write_bytes(MARKER)
        before=self.files();await self.budget().status();self.assertEqual(self.files(),before)

    async def test_deletion_ledger_orphan_journal_blocks_first_use(self):
        path=self.dir/'delete.db';(self.dir/'delete.db-journal').write_bytes(b'synthetic journal')
        ledger=DeletionLedger(path)
        await self.assert_blocked_untouched(ledger.status,'senza database')
        outcome={'status':'uncertain','confirmed':0,'uncertain':1,'remaining':0}
        await self.assert_blocked_untouched(lambda:ledger.reserve(0,outcome),'senza database')


class Clock(Base):
    async def accepted(self,budget):
        ident=await budget.reserve();await budget.settle(ident,'router_accepted');return ident

    async def test_rollback_after_restart_blocks_and_preserves(self):
        await self.accepted(self.budget());before=self.rows(self.path);self.now-=5000
        with self.assertRaisesRegex(RouterError,'orologio'):await self.budget().reserve()
        self.assertEqual(self.rows(self.path),before)

    async def test_forward_jump_then_correction_stays_blocked_after_restart(self):
        self.now+=86400;await self.accepted(self.budget());before=self.rows(self.path);self.now=NOW
        with self.assertRaisesRegex(RouterError,'orologio'):await self.budget().reserve()
        self.assertEqual(self.rows(self.path),before)

    async def test_runtime_jump_does_not_prune_history(self):
        budget=self.budget();mono=[NOW];budget._monotonic=lambda:mono[0]
        await self.accepted(budget);before=self.rows(self.path);self.now+=7200;mono[0]+=60
        with self.assertRaisesRegex(RouterError,'Variazione orologio'):await budget.reserve()
        self.assertEqual(self.rows(self.path),before)

    async def test_invalid_clock_blocks_without_writing(self):
        await self.accepted(self.budget());before=self.rows(self.path)
        for bad in (float('nan'),float('inf'),-1.0):
            budget=self.budget();budget._clock=lambda value=bad:value
            with self.assertRaisesRegex(RouterError,'Orologio'):await budget.reserve()
        self.assertEqual(self.rows(self.path),before)


if __name__=='__main__':
    unittest.main()
