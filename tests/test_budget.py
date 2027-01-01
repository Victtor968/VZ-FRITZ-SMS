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
        # The v3 clock contract is intentionally stricter for historical v1
        # ledgers: no trustworthy elapsed time exists until 24 hours pass.
        with self.assertRaisesRegex(RouterError,'attesa prudenziale'):await b.reserve()
        self.assertEqual((await b.status())['attempt_id'],1)
        self.now+=86339
        with self.assertRaisesRegex(RouterError,'attesa prudenziale'):await self.budget().reserve()
        self.now+=1;self.assertEqual(await self.budget().reserve(),2)
    async def test_competing_transaction_cannot_read_before_writer_commit(self):
        import threading
        first=self.budget()
        await first.reserve()
        self.now+=60
        second=self.budget()
        first_read=threading.Event()
        release=threading.Event()
        second_begin=threading.Event()
        second_read=threading.Event()
        def instrument(budget, label):
            connect=budget._connect
            def wrapped(mode='rw'):
                conn=connect(mode)
                def trace(sql):
                    if label=="second" and sql.startswith("BEGIN"):
                        second_begin.set()
                    if sql.startswith("SELECT MAX(at)"):
                        if label=="first":
                            first_read.set()
                            release.wait(5)
                        else:
                            second_read.set()
                conn.set_trace_callback(trace)
                return conn
            budget._connect=wrapped
        instrument(first,"first")
        instrument(second,"second")
        task1=asyncio.create_task(first.reserve())
        task2=None
        try:
            self.assertTrue(await asyncio.to_thread(first_read.wait,5))
            task2=asyncio.create_task(second.reserve())
            self.assertTrue(await asyncio.to_thread(second_begin.wait,5))
            self.assertFalse(await asyncio.to_thread(second_read.wait,.15))
        finally:
            release.set()
            outcomes=await asyncio.gather(task1,*([] if task2 is None else [task2]),return_exceptions=True)
        self.assertEqual(outcomes[0],2)
        self.assertIsInstance(outcomes[1],RouterError)
        self.assertTrue(second_read.is_set())

    async def test_daily_boundaries_and_profile_changes(self):
        b=self.budget()
        for hour in range(4):
            for minute in range(5):
                self.now=6000+hour*3600+minute*60
                ident=await b.reserve()
                await b.settle(ident,'not_started')
        self.now=6000+86399
        with self.assertRaisesRegex(RouterError,'giornaliero'):await b.reserve()
        b.profile='domotica'
        await b.settle(await b.reserve(),'not_started')
        b.profile='prudente'
        self.now+=60
        with self.assertRaisesRegex(RouterError,'giornaliero'):await b.reserve()
        # A separate verified fresh ledger exercises all 30 attempts at once.
        b=AttemptBudget(self.path.with_name('domotica.db'))
        b._clock=b._monotonic=lambda:self.now
        b._boot_id=self.budget()._boot_id
        b.profile='domotica'
        start=self.now
        for hour in range(3):
            for minute in range(12 if hour<2 else 6):
                self.now=start+hour*3600+minute*60
                await b.settle(await b.reserve(),'not_started')
            if hour<2:
                self.now+=60
                with self.assertRaisesRegex(RouterError,'orario'):await b.reserve()
        self.now=start+86399
        with self.assertRaisesRegex(RouterError,'giornaliero'):await b.reserve()
        self.now+=1
        await b.reserve()
        b.profile='prudente'
        self.now+=60
        with self.assertRaisesRegex(RouterError,'giornaliero'):await b.reserve()

    async def test_unknown_profile_and_hot_loss_latch(self):
        b=self.budget()
        for profile in ('unknown',[],None):
            b.profile=profile
            with self.assertRaisesRegex(RouterError,'Profilo'):await b.reserve()
            with self.assertRaisesRegex(RouterError,'Profilo'):await b.clock_hold_seconds()
        b.profile='prudente'
        await b.reserve()
        original=self.path.read_bytes()
        marker=b.marker.read_bytes()
        self.path.unlink();b.marker.unlink()
        with self.assertRaisesRegex(RouterError,'Integrità'):await b.reserve()
        self.path.write_bytes(original);b.marker.write_bytes(marker)
        with self.assertRaisesRegex(RouterError,'Integrità'):await b.status()

    async def test_empty_legacy_migration_and_live_schema_rollback(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))")
            conn.execute('PRAGMA user_version=1')
        b=self.budget()
        with self.assertRaisesRegex(RouterError,'migrazione'):await b.reserve()
        self.now+=86399
        with self.assertRaisesRegex(RouterError,'attesa'):await b.reserve()
        self.now+=1
        self.assertEqual(await b.reserve(),1)
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('PRAGMA user_version=2')
        with self.assertRaisesRegex(RouterError,'Versione'):await b.reserve()

    async def test_v2_history_is_quarantined_without_changing_id_or_outcome(self):
        b=self.budget()
        await b.settle(await b.reserve(),'uncertain')
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute('PRAGMA user_version=2')
        # A live process must reject the downgrade. Model a historical v2
        # installation at a distinct path, with the same rows and marker.
        with self.assertRaises(RouterError):
            await self.budget().status()
        historical=self.path.with_name('historical-v2.db')
        historical.write_bytes(self.path.read_bytes())
        historical.with_name(historical.name+'.initialized').write_bytes(b.marker.read_bytes())
        self.path=historical
        b=self.budget()
        original=await b.status()
        self.assertEqual(await b.clock_hold_seconds(),86400)
        self.assertEqual(await b.status(),original)
        self.now+=86399
        with self.assertRaisesRegex(RouterError,'attesa'):await b.reserve()
        self.assertEqual(await b.status(),original)
        self.now+=1
        self.assertEqual(await b.reserve(),2)

    async def test_fresh_invalid_clock_and_stale_intent_preserve_safe_initialization(self):
        b=self.budget()
        now=self.now
        self.now=float('nan')
        with self.assertRaisesRegex(RouterError,'Orologio'):await b.reserve()
        self.now=now
        with self.assertRaisesRegex(RouterError,'migrazione'):await b.reserve()
        self.assertEqual((await b.status())['last_outcome'],'none')
        b=AttemptBudget(self.path.with_name('stale.db'))
        b._clock=b._monotonic=lambda:self.now
        b._boot_id=self.budget()._boot_id
        with self.assertRaisesRegex(RouterError,'Ultimo esito'):await b.reserve((1,'uncertain'))
        self.assertEqual(await b.reserve((None,'none')),1)

    def test_journal_strict_schema(self):
        for obj in ([{'text':None}],[{'text':'x','direction':'unexpected'}],[{'text':'x','direction':'incoming','outgoing':True}],[{'text':'x','body':'y'}]):
            with self.assertRaises(RouterError):journal_fields(obj)
        self.assertEqual(journal_fields([{'text':'','ignored':'x'}]),[{'text':'','direction':'unknown'}])
