from contextlib import closing
import asyncio, pathlib, sqlite3, tempfile, unittest
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.router import RouterError, journal_fields

class BudgetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.tmp.name,'attempts.db');self.now=6000
    async def asyncTearDown(self): self.tmp.cleanup()
    def budget(self):
        b=AttemptBudget(self.path);b._clock=lambda:self.now;b._monotonic=lambda:self.now;return b
    async def test_reserve_persists_across_instances_and_rollback(self):
        b=self.budget();i=await b.reserve();await b.settle(i,'router_accepted');self.assertEqual((await self.budget().status())['last_outcome'],'router_accepted')
        with self.assertRaises(RouterError):await self.budget().reserve()
        self.now+=59
        with self.assertRaises(RouterError):await self.budget().reserve()
        self.now+=1;await self.budget().reserve();self.now-=100
        with self.assertRaises(RouterError):await self.budget().reserve()
    async def test_hourly_limit_and_window(self):
        for _ in range(5):
            b=self.budget();i=await b.reserve();await b.settle(i,'not_started');self.now+=60
        with self.assertRaises(RouterError): await self.budget().reserve()
        self.now=9600;await self.budget().reserve()
    async def test_concurrent_atomic_reservation(self):
        result=await asyncio.gather(*(self.budget().reserve() for _ in range(12)),return_exceptions=True)
        self.assertEqual(sum(type(x) is int for x in result),1)
        self.assertEqual(sum(isinstance(x,RouterError) for x in result),11)
    async def test_abandoned_attempt_uncertain(self):
        await self.budget().reserve();self.assertEqual((await self.budget().status())['last_outcome'],'uncertain')
    async def test_corrupt_database_fail_closed(self):
        self.path.write_bytes(b'not a database')
        with self.assertRaises(RouterError):await self.budget().reserve()
        self.assertEqual(self.path.read_bytes(),b'not a database')
    async def test_schema_metadata_only(self):
        b=self.budget();i=await b.reserve();await b.settle(i,'uncertain')
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual([x[1] for x in db.execute('pragma table_info(attempts)')],['id','at','state'])
            self.assertEqual(db.execute('select state from attempts').fetchall(),[('uncertain',)])
    async def test_missing_initialized_database_fail_closed(self):
        b=self.budget();i=await b.reserve();await b.settle(i,'router_accepted');self.path.unlink();self.now+=3601
        with self.assertRaises(RouterError):await self.budget().reserve()
        with self.assertRaises(RouterError):await self.budget().status()
        self.assertFalse(self.path.exists())
    async def test_status_fresh_does_not_create_storage(self):
        b=self.budget();self.assertEqual((await b.status())['last_outcome'],'none');self.assertFalse(self.path.exists());self.assertFalse(b.marker.exists())
    async def test_schema_missing_fail_closed(self):
        b=self.budget();await b.reserve()
        with closing(sqlite3.connect(self.path)) as conn, conn:conn.execute('DROP TABLE attempts')
        self.now+=3601
        with self.assertRaises(RouterError):await self.budget().reserve()
    async def test_clock_jump_forward_during_runtime_fail_closed(self):
        b=self.budget();b._monotonic=lambda:6000;await b.reserve();self.now+=4000
        with self.assertRaises(RouterError):await b.reserve()
    async def test_settle_replay_identical_only(self):
        b=self.budget();i=await b.reserve();await b.settle(i,'router_accepted');await b.settle(i,'router_accepted')
        with self.assertRaises(RouterError):await b.settle(i,'uncertain')
    async def test_legacy_schema_migration_preserves_quota(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))")
            conn.execute("INSERT INTO attempts(at,state) VALUES (?,?)",(self.now,'router_accepted'))
        b=self.budget();self.assertEqual((await b.status())['last_outcome'],'router_accepted')
        with self.assertRaises(RouterError):await b.reserve()
        self.assertTrue(b.marker.exists());self.now+=60
        # The v2 clock contract is intentionally stricter for historical v1
        # ledgers: no trustworthy elapsed time exists until an hour passes.
        with self.assertRaisesRegex(RouterError,'migrazione'):await b.reserve()
        self.assertEqual((await b.status())['attempt_id'],1)
        self.now+=3599
        with self.assertRaisesRegex(RouterError,'attesa prudenziale'):await self.budget().reserve()
        self.now+=1;self.assertEqual(await self.budget().reserve(),2)
    def test_journal_strict_schema(self):
        for obj in ([{'text':None}],[{'text':'x','direction':'unexpected'}],[{'text':'x','direction':'incoming','outgoing':True}],[{'text':'x','body':'y'}]):
            with self.assertRaises(RouterError):journal_fields(obj)
        self.assertEqual(journal_fields([{'text':'','ignored':'x'}]),[{'text':'','direction':'unknown'}])
