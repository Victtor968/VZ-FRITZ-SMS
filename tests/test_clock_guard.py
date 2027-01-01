"""Independent clock continuity, actual SQLite, synthetic wall/mono/boot."""
from contextlib import closing
from pathlib import Path
import tempfile, sqlite3, unittest
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.router import RouterError
B1='00000000-0000-0000-0000-000000000001'
B2='00000000-0000-0000-0000-000000000002'
B3='00000000-0000-0000-0000-000000000003'
class ClockGuard(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'quota.db';self.wall=10000.;self.mono=1000.;self.boot=B1
 def budget(self):
  b=AttemptBudget(self.path);b._clock=lambda:self.wall;b._monotonic=lambda:self.mono;b._boot_id=lambda:self.boot;return b
 def advance(self,seconds):
  self.wall+=seconds;self.mono+=seconds
 def rows(self):
  with closing(sqlite3.connect(self.path)) as db:return db.execute('SELECT id,at,state FROM attempts ORDER BY id').fetchall()
 def settled(self):
  b=self.budget();n=b._reserve();b._settle(n,'not_started');return n
 def test_forward_jump_after_restart_does_not_prune_five_attempts(self):
  for _ in range(5):self.settled();self.advance(60)
  before=self.rows();self.wall+=7200
  with self.assertRaisesRegex(RouterError,'Variazione orologio'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)
  self.advance(86399)
  with self.assertRaisesRegex(RouterError,'attesa prudenziale'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)
  self.advance(1);self.assertEqual(self.settled(),6)
  self.assertEqual(len(self.rows()),1)
 def test_boot_change_restarts_durable_hold_and_preserves_history(self):
  self.settled();before=self.rows();self.boot=B2;self.wall+=7200;self.mono=5
  with self.assertRaisesRegex(RouterError,'riavvio'):self.budget()._reserve()
  self.advance(1800);self.boot=B3;self.mono=1
  with self.assertRaisesRegex(RouterError,'riavvio'):self.budget()._reserve()
  self.advance(86399)
  with self.assertRaisesRegex(RouterError,'attesa prudenziale'):self.budget()._reserve()
  self.assertEqual(before,self.rows())
  self.advance(1);self.assertEqual(self.settled(),2)
 def test_forward_jump_during_hold_restarts_the_hold(self):
  for drift in (3600,-3600):
   with self.subTest(drift=drift):
    for p in self.path.parent.iterdir():p.unlink()
    self.wall=10000.;self.mono=1000.
    self.settled();before=self.rows();self.wall+=3600
    with self.assertRaisesRegex(RouterError,'Variazione'):self.budget()._reserve()
    self.advance(3500);self.wall+=drift
    with self.assertRaisesRegex(RouterError,'attesa prudenziale'):self.budget()._reserve()
    self.assertEqual(self.budget()._clock_hold_seconds(),82900)
    self.advance(82900-1)
    with self.assertRaisesRegex(RouterError,'attesa prudenziale'):self.budget()._reserve()
    self.assertEqual(before,self.rows());self.advance(1)
    self.assertEqual(self.settled(),2)
 def test_small_wall_adjustment_cannot_count_as_elapsed_seconds(self):
  self.settled();before=self.rows()
  self.wall+=65;self.mono+=55
  with self.assertRaisesRegex(RouterError,'attendere almeno un minuto'):self.budget()._reserve()
  self.assertEqual(before,self.rows())
  self.advance(5);self.assertEqual(self.settled(),2)
  self.assertEqual(self.rows()[1][1]-self.rows()[0][1],60)
 def test_invalid_boot_id_or_unavailable_boot_never_creates_attempt(self):
  self.boot='not-a-uuid'
  with self.assertRaisesRegex(RouterError,'Avvio del sistema'):self.budget()._reserve()
  self.assertEqual(self.rows(),[])
  b=self.budget()
  def unavailable():raise OSError('synthetic unavailable')
  b._boot_id=unavailable
  with self.assertRaisesRegex(RouterError,'Registro quota SMS non disponibile'):b._reserve()
  self.assertEqual(self.rows(),[])
 def test_invalid_or_missing_persisted_clock_metadata_fails_closed(self):
  for corrupt in ["DROP TABLE clock_guard","DELETE FROM clock_guard","UPDATE clock_guard SET boot='bad'","UPDATE clock_guard SET not_before=1"]:
   with self.subTest(corrupt=corrupt):
    for p in self.path.parent.iterdir():p.unlink()
    self.settled();prior=self.rows()
    with closing(sqlite3.connect(self.path)) as db,db:db.execute(corrupt)
    original=self.path.read_bytes()
    with self.assertRaisesRegex(RouterError,'orologio quota SMS non valid'):self.budget()._status()
    with self.assertRaisesRegex(RouterError,'orologio quota SMS non valid'):self.budget()._reserve()
    self.assertEqual(self.rows(),prior);self.assertEqual(self.path.read_bytes(),original)
 def test_v2_marker_repair_never_downgrades_or_resets(self):
  self.settled();b=self.budget();b.marker.unlink();self.advance(60)
  self.assertEqual(self.settled(),2);self.assertTrue(b.marker.exists())
  with closing(sqlite3.connect(self.path)) as db:self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],3)
  self.assertEqual(len(self.rows()),2)
  self.assertEqual(set(self.budget()._status()),{'attempt_id','attempt_unix','last_outcome','review_outcome'})
 def test_startup_boot_change_starts_hold_before_any_attempt(self):
  self.settled();before=self.rows();self.boot=B2;self.wall+=120;self.mono=1200
  with self.assertRaisesRegex(RouterError,'1440 min'):self.budget()._initialize_clock()
  self.assertEqual(self.rows(),before)
  self.advance(86400);self.assertEqual(self.settled(),2)
 def test_boot_id_alone_detected_with_coherent_clock_and_higher_monotonic(self):
  self.settled();before=self.rows();self.advance(120);self.boot=B2
  with self.assertRaisesRegex(RouterError,'riavvio'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)
 def test_monotonic_regression_with_coherent_wall_detected(self):
  self.settled();before=self.rows();self.advance(-50)
  with self.assertRaisesRegex(RouterError,'Variazione'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)
 def test_clock_tolerance_boundaries_both_signs(self):
  for drift in (10.1,-10.1):
   with self.subTest(drift=drift):
    for p in self.path.parent.iterdir():p.unlink()
    self.wall=10000.;self.mono=1000.;self.boot=B1
    self.settled();before=self.rows();self.advance(120);self.wall+=drift
    with self.assertRaisesRegex(RouterError,'Variazione'):self.budget()._reserve()
    self.assertEqual(self.rows(),before)
 def test_future_epoch_recovery_only_after_full_hold(self):
  self.settled();self.wall+=86400*365
  with self.assertRaisesRegex(RouterError,'Variazione'):self.budget()._reserve()
  self.advance(86400);self.assertEqual(self.settled(),2);before=self.rows()
  self.wall-=86400*365
  with self.assertRaisesRegex(RouterError,'Variazione'):self.budget()._reserve()
  self.advance(86399)
  with self.assertRaisesRegex(RouterError,'1 min'):self.budget()._reserve()
  self.assertEqual(self.rows(),before);self.advance(1)
  self.assertEqual(self.settled(),3);self.assertEqual(len(self.rows()),1)
  self.assertLess(self.rows()[0][1],before[-1][1])
 def test_startup_fresh_no_files_and_corrupt_existing_blocks(self):
  self.budget()._initialize_clock();self.assertEqual(list(self.path.parent.iterdir()),[])
  self.path.write_bytes(b'bad sqlite');self.budget().marker.write_bytes(b'VZ-SMS-QUOTA-v1\n')
  before=self.path.read_bytes()
  with self.assertRaises(RouterError):self.budget()._initialize_clock()
  self.assertEqual(self.path.read_bytes(),before)
 def test_startup_legacy_marker_missing_preserves_and_starts_hold(self):
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))")
   db.execute("INSERT INTO attempts(at,state) VALUES(9000,'not_started')")
  before=self.rows()
  with self.assertRaisesRegex(RouterError,'migrazione'):self.budget()._initialize_clock()
  self.assertTrue(self.budget().marker.exists());self.assertEqual(self.rows(),before)
  self.advance(86400);self.assertEqual(self.settled(),2)
 def test_startup_valid_same_boot_does_not_create_attempt(self):
  self.settled();before=self.rows()
  self.budget()._initialize_clock()
  self.assertEqual(self.rows(),before);self.advance(60);self.assertEqual(self.settled(),2)

 def test_initialize_missing_database_and_invalid_clock(self):
  import asyncio
  b=self.budget();b.marker.write_bytes(b'VZ-SMS-QUOTA-v1\n')
  with self.assertRaisesRegex(RouterError,'mancante'):asyncio.run(b.initialize_clock())
  b.marker.unlink();self.settled();before=self.rows();self.wall=float('nan')
  with self.assertRaisesRegex(RouterError,'Orologio quota SMS non valido'):asyncio.run(self.budget().initialize_clock())
  self.assertEqual(self.rows(),before)
 def test_clock_status_countdown_is_read_only_and_holds_after_boot(self):
  import asyncio
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),0)
  self.assertEqual(list(self.path.parent.iterdir()),[])
  self.settled();prior=self.rows();self.advance(120);self.boot=B2
  self.assertEqual(self.budget()._clock_hold_seconds(),86400)
  with self.assertRaises(RouterError):self.budget()._initialize_clock()
  self.advance(59);self.assertEqual(self.budget()._clock_hold_seconds(),86341)
  self.assertEqual(self.rows(),prior);self.advance(86341)
  self.assertEqual(self.budget()._clock_hold_seconds(),0)
 def test_clock_status_legacy_missing_and_corrupt(self):
  b=self.budget();b.marker.write_bytes(b'VZ-SMS-QUOTA-v1\n')
  with self.assertRaisesRegex(RouterError,'mancante'):b._clock_hold_seconds()
  b.marker.unlink()
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))")
  self.assertEqual(b._clock_hold_seconds(),86400)
  with closing(sqlite3.connect(self.path)) as db,db:db.execute("INSERT INTO attempts(at,state) VALUES(9000,'not_started')")
  with self.assertRaisesRegex(RouterError,'Integrità'):b._clock_hold_seconds()
  self.assertEqual(self.budget()._clock_hold_seconds(),86400)
  self.path.write_bytes(b'bad sqlite')
  with self.assertRaisesRegex(RouterError,'non disponibile'):self.budget()._clock_hold_seconds()
 def test_clock_status_invalid_clock_fails_closed(self):
  self.settled();before=self.rows();self.mono=float('nan')
  with self.assertRaisesRegex(RouterError,'Orologio quota SMS non valido'):self.budget()._clock_hold_seconds()
  self.assertEqual(self.rows(),before)



 def test_new_year_does_not_reset_rolling_quota(self):
  from datetime import datetime
  from zoneinfo import ZoneInfo
  self.wall=datetime(2026,12,31,23,55,59,tzinfo=ZoneInfo("Europe/Rome")).timestamp()
  for i in range(5):
   self.settled()
   if i<4:self.advance(60)
  prior=self.rows();self.advance(2)
  self.assertEqual(datetime.fromtimestamp(self.wall,ZoneInfo("Europe/Rome")).year,2027)
  with self.assertRaisesRegex(RouterError,"almeno un minuto"):self.budget()._reserve()
  self.assertEqual(self.rows(),prior);self.advance(58)
  with self.assertRaisesRegex(RouterError,"limite orario"):self.budget()._reserve()
  self.assertEqual(self.rows(),prior)

 def test_visible_hold_starts_durably_without_attempt_or_restart(self):
  import asyncio
  self.settled();before=self.rows();self.wall+=7200
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),86400)
  self.assertEqual(self.rows(),before)
  self.advance(59)
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),86341)
  self.assertEqual(self.rows(),before)
  self.advance(86341)
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),0)
  self.assertEqual(self.rows(),before)
  self.assertEqual(self.settled(),2)

 def test_interrupted_observer_reopens_fail_closed_when_jump_persists(self):
  import asyncio
  self.settled();before=self.rows();self.wall+=7200;b=self.budget()
  async def interrupted():raise asyncio.CancelledError()
  b.initialize_clock=interrupted
  with self.assertRaises(asyncio.CancelledError):asyncio.run(b.clock_hold_seconds())
  self.assertEqual(self.rows(),before)
  fresh=self.budget()
  with self.assertRaisesRegex(RouterError,'Variazione orologio'):fresh._initialize_clock()
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),86400)
  with self.assertRaisesRegex(RouterError,'attesa prudenziale'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)

 def test_interrupted_transient_observation_cannot_shorten_rolling_window(self):
  import asyncio
  for i in range(5):
   self.settled()
   if i<4:self.advance(60)
  prior=self.rows();self.wall+=7200;b=self.budget()
  async def interrupted():raise asyncio.CancelledError()
  b.initialize_clock=interrupted
  with self.assertRaises(asyncio.CancelledError):asyncio.run(b.clock_hold_seconds())
  self.wall-=7200 # The same boot and the original wall/monotonic relationship return.
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),0)
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.advance(60)
  with self.assertRaisesRegex(RouterError,'limite orario'):self.budget()._reserve()
  self.assertEqual(self.rows(),prior)

 def test_hot_restore_id_regression_and_restart_limit(self):
  b=self.budget()
  b._settle(b._reserve(),'not_started')
  older=self.path.read_bytes()
  self.advance(60)
  b._settle(b._reserve(),'not_started')
  self.path.write_bytes(older)
  self.advance(60)
  with self.assertRaisesRegex(RouterError,'Integrità'):b._reserve()
  with self.assertRaisesRegex(RouterError,'Integrità'):b._settle(2,'not_started')
  # A complete backup after a Core restart has no independent witness.
  restarted=self.budget()
  self.assertEqual(restarted._reserve(),2)

 def test_hot_restore_state_regression_blocks_settlement(self):
  b=self.budget()
  ident=b._reserve()
  older=self.path.read_bytes()
  b._settle(ident,'router_accepted')
  self.path.write_bytes(older)
  with self.assertRaisesRegex(RouterError,'Integrità'):b._settle(ident,'not_started')
  self.assertEqual(self.rows()[0][2],'reserved')

if __name__=='__main__':unittest.main()
