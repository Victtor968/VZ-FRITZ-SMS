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
    self.path = self.path.parent / (self.path.name + '.case')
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
    self.path = self.path.parent / (self.path.name + '.case')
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
    self.path = self.path.parent / (self.path.name + '.case')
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
  with self.assertRaisesRegex(RouterError,'Integrità'):self.budget()._clock_hold_seconds()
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
  # A new object in the same process must still reject the old snapshot.
  with self.assertRaisesRegex(RouterError,'Integrità'):self.budget()._reserve()
  del b
  with self.assertRaisesRegex(RouterError,'Integrità'):self.budget()._reserve()
  # A genuinely new process on the same simulated boot. The import-only
  # harness (when Core is absent) substitutes no SQLite or witness behavior.
  import subprocess,sys
  code = """
import sys
if sys.argv[5] == 'offline':
    from tests.check_sms_q01_mutations import install_import_only_stubs
    install_import_only_stubs()
from custom_components.vz_fritz_sms.budget import AttemptBudget
budget = AttemptBudget(sys.argv[1])
budget._clock = lambda: float(sys.argv[2])
budget._monotonic = lambda: float(sys.argv[3])
budget._boot_id = lambda: sys.argv[4]
print(budget._reserve())
"""
  mode='core' if 'homeassistant' in sys.modules else 'offline'
  restarted=subprocess.run([sys.executable,'-c',code,str(self.path),str(self.wall),
                            str(self.mono),self.boot,mode],capture_output=True,text=True,
                           check=True,timeout=15)
  self.assertEqual(restarted.stdout.strip(),'2')
  self.assertEqual(self.rows()[-1][0],2)
  with self.assertRaisesRegex(RouterError,'Integrità'):self.budget()._status()

 def test_hot_restore_state_regression_blocks_settlement(self):
  b=self.budget()
  ident=b._reserve()
  older=self.path.read_bytes()
  b._settle(ident,'router_accepted')
  self.path.write_bytes(older)
  with self.assertRaisesRegex(RouterError,'Integrità'):b._settle(ident,'not_started')
  self.assertEqual(self.rows()[0][2],'reserved')

 def test_shared_lineage_both_winners_and_repeated_race(self):
  from concurrent.futures import ThreadPoolExecutor
  from custom_components.vz_fritz_sms.router import SendPreflightError
  first=self.budget()
  first._reserve()
  alias=self.path.parent/'alias'
  alias.symlink_to(self.path.parent,target_is_directory=True)
  second=AttemptBudget(alias/self.path.name)
  second._clock=lambda:self.wall
  second._monotonic=lambda:self.mono
  second._boot_id=lambda:self.boot
  self.assertEqual(second._status()['attempt_id'],1)
  self.assertEqual(second.path,first.path)
  for winner, loser in ((first,second),(second,first)):
   self.advance(3600)
   ident=winner._reserve()
   winner._settle(ident,'not_started')
   with self.assertRaises(SendPreflightError) as err:loser._reserve()
   self.assertEqual(err.exception.reason,'quota')
  def reserve(b):
   try:return b._reserve()
   except SendPreflightError as err:return err.reason
  with ThreadPoolExecutor(2) as pool:
   for _ in range(20):
    self.advance(86400)
    outcomes=[f.result() for f in (pool.submit(reserve,first),pool.submit(reserve,second))]
    self.assertEqual(outcomes.count('quota'),1)
    self.assertEqual(sum(type(x) is int for x in outcomes),1)

 def test_shared_hot_restore_and_external_write(self):
  import subprocess,sys
  first=self.budget()
  first._settle(first._reserve(),'not_started')
  older=self.path.read_bytes()
  second=self.budget()
  self.advance(60)
  second._settle(second._reserve(),'not_started')
  latest=self.path.read_bytes()
  self.path.write_bytes(older)
  for client in (first,second,self.budget()):
   with self.assertRaisesRegex(RouterError,'Integrità'):client._status()
  self.path.write_bytes(latest)
  for client in (first,second):
   with self.assertRaisesRegex(RouterError,'Integrità'):client._status()
  fresh=self.budget()
  self.assertEqual(fresh._status()['attempt_id'],2)
  subprocess.run([sys.executable,'-c',
    "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); c.execute(\"UPDATE attempts SET state='uncertain' WHERE id=2\"); c.commit(); c.close()",
    str(self.path)],check=True)
  with self.assertRaisesRegex(RouterError,'Integrità'):fresh._status()

 def test_shared_failed_commit_does_not_publish_snapshot(self):
  first=self.budget()
  first._reserve()
  second=self.budget()
  self.advance(60)
  before=self.rows()
  connect=second._connect
  def no_wait(mode='rw'):
   conn=connect(mode)
   conn.execute('PRAGMA busy_timeout=0')
   return conn
  second._connect=no_wait
  # The independent SQLite reader holds a shared lock: BEGIN IMMEDIATE and
  # INSERT can succeed, but COMMIT must fail with SQLITE_BUSY.
  with closing(sqlite3.connect(self.path)) as reader:
   reader.execute('BEGIN')
   self.assertEqual(reader.execute('SELECT COUNT(*) FROM attempts').fetchone()[0],1)
   with self.assertRaisesRegex(RouterError,'non disponibile'):second._reserve()
  self.assertEqual(self.rows(),before)
  self.assertEqual(first._status()['attempt_id'],1)
  original=self.path.read_bytes()
  # Forge exactly the failed reservation; it has never been committed by
  # this process and therefore must not be accepted as a known snapshot.
  with closing(sqlite3.connect(self.path)) as conn,conn:
   conn.execute("INSERT INTO attempts(at,state) VALUES (?, 'reserved')",(self.wall,))
  with self.assertRaisesRegex(RouterError,'Integrità'):self.budget()._status()
  self.path.write_bytes(original)
  second._connect=connect
  self.assertEqual(second._reserve(),2)
  self.assertEqual(first._status()['attempt_id'],2)

 def test_shared_reader_during_writer_commit(self):
  from concurrent.futures import ThreadPoolExecutor
  import threading
  first=self.budget()
  first._reserve()
  second=self.budget()
  self.advance(60)
  committing=threading.Event()
  connect=second._connect
  def instrument(mode='rw'):
   conn=connect(mode)
   conn.set_trace_callback(lambda sql: committing.set() if sql=='COMMIT' else None)
   return conn
  second._connect=instrument
  with ThreadPoolExecutor(1) as pool:
   reader=first._connect()
   try:
    reader.execute('BEGIN')
    version=first._validate(reader)
    first._observe(reader,version)
    pending=pool.submit(second._reserve)
    self.assertTrue(committing.wait(2))
    # Read a real old SQLite snapshot while COMMIT is waiting for us.
    first._observe(reader,version)
    self.assertEqual(reader.execute('SELECT MAX(id) FROM attempts').fetchone()[0],1)
   finally:
    reader.close()
   self.assertEqual(pending.result(timeout=5),2)
  self.assertEqual(first._status()['attempt_id'],2)

 def test_canonical_path_failure_is_sanitized(self):
  from unittest.mock import patch
  b=self.budget()
  with patch.object(Path,'resolve',side_effect=OSError('synthetic path canary')):
   with self.assertRaisesRegex(RouterError,'^Registro quota SMS non disponibile$'):
    b._reserve()
  self.assertFalse(self.path.exists())
  self.assertEqual(b._reserve(),1)

if __name__=='__main__':unittest.main()
