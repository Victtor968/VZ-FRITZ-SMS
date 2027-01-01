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
 def legacy(self,version,rows,hold=0,cutoff=0,*,incomplete=False):
  from custom_components.vz_fritz_sms.budget import _CREATE,_CLOCK_CREATE,_MARKER
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute(_CREATE);db.executemany('INSERT INTO attempts(at,state) VALUES (?,?)',rows)
   if version>=2:
    db.execute(_CLOCK_CREATE)
    db.execute('INSERT INTO clock_guard VALUES (1,?,?,?,?,?)',(self.boot,self.wall,self.mono,self.mono+hold if hold else 0,cutoff))
   if incomplete:db.execute("UPDATE sqlite_sequence SET seq=seq+1 WHERE name='attempts'")
   db.execute(f'PRAGMA user_version={version}')
  if version:self.budget().marker.write_bytes(_MARKER)

 def v4_hold(self,*,proven=False,hold=86400,logical=0):
  from custom_components.vz_fritz_sms.budget import _QUOTA_CREATE,_TIME_CREATE
  self.legacy(3,[(9000,'not_started')],hold=hold,cutoff=1,incomplete=True)
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute('DROP TABLE clock_guard')
   db.execute(_QUOTA_CREATE);db.execute(_TIME_CREATE)
   db.execute('INSERT INTO quota_time VALUES(1,?)',(None if proven else 0,))
   db.execute('INSERT INTO quota_clock VALUES(1,?,?,?,?,?,?)',(self.boot,self.mono,logical,hold,0,int(proven)))
   db.execute('PRAGMA user_version=4')

 def test_debt_windows_and_capacity(self):
  from custom_components.vz_fritz_sms.router import SendPreflightError
  for profile,hourly,daily in (('prudente',5,20),('domotica',12,30)):
   for n in (0,1,5,7,20,30,31,10**12):
    for retained in sorted({0,min(n,3),min(n,7)}):
     for age in (0,59,60,3599,3600,86399,86400):
      with self.subTest(profile=profile,n=n,retained=retained,age=age):
       self.path=self.path.parent/f'debt-{profile}-{n}-{retained}-{age}.db'
       self.wall=100000.;self.mono=100000.;self.boot=B1
       self.legacy(3,[(9000+i,'uncertain' if i==0 else 'not_started') for i in range(retained)],hold=86400-age,cutoff=retained)
       with closing(sqlite3.connect(self.path)) as db,db:
        db.execute("DELETE FROM sqlite_sequence WHERE name='attempts'")
        db.execute("INSERT INTO sqlite_sequence VALUES('attempts',?)",(n,))
        if retained:
         db.execute('UPDATE attempts SET id=id+?',(n+1,))
         db.execute('UPDATE attempts SET id=id-?',(retained+1,))
         db.execute('UPDATE clock_guard SET cutoff=?',(n,))
       before=self.rows()
       self.boot=B2;self.mono=1.;self.wall+=999999
       b=self.budget();b.profile=profile;b._initialize_clock()
       self.assertEqual(self.rows(),before)
       self.assertEqual(b._clock_hold_seconds(),0)
       with closing(sqlite3.connect(self.path)) as db:
        expected_debt=(n-retained,-age if n>retained else 0) if age<86400 else (0,0)
        self.assertEqual(db.execute('SELECT count,logical FROM quota_debt').fetchone(),expected_debt)
       for window,limit in ((60,1),(3600,hourly),(86400,daily)):
        if n>=limit and age<window:
         with self.assertRaises(SendPreflightError) as err:b._reserve()
         self.assertEqual(err.exception.wait_seconds,window-age)
         self.advance(window-age);age=window
       self.assertEqual(b._reserve(),n+1)
       if retained:self.assertEqual(b._status()['review_outcome'],'uncertain')

 def test_debt_only_checkpoint_and_reboot(self):
  from custom_components.vz_fritz_sms.router import SendPreflightError
  self.legacy(3,[],hold=86400)
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute("INSERT INTO sqlite_sequence VALUES('attempts',30)")
  b=self.budget();b.profile='domotica';b._initialize_clock()
  self.advance(3600);b._initialize_clock()
  self.boot=B2;self.mono=0.;self.wall+=1000000
  b=self.budget();b.profile='domotica';b._initialize_clock()
  with self.assertRaises(SendPreflightError) as err:b._reserve()
  self.assertEqual(err.exception.wait_seconds,82800)
  self.advance(82799)
  with self.assertRaises(SendPreflightError) as err:b._reserve()
  self.assertEqual(err.exception.wait_seconds,1)
  self.advance(1);self.assertEqual(b._reserve(),31)

 def test_debt_fractional_exact_lower_bound(self):
  from custom_components.vz_fritz_sms.router import SendPreflightError
  self.mono=1000.25
  self.legacy(3,[],hold=82800.25)
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute("INSERT INTO sqlite_sequence VALUES('attempts',5)")
  self.boot=B2;self.mono=0.25;self.wall+=999999
  b=self.budget();b._initialize_clock()
  with self.assertRaises(SendPreflightError) as err:b._reserve()
  self.assertEqual(err.exception.wait_seconds,1)
  self.advance(0.125);b._initialize_clock()
  self.boot=B3;self.mono=0.5;b._initialize_clock()
  with self.assertRaises(SendPreflightError) as err:b._reserve()
  self.assertEqual(err.exception.wait_seconds,1)
  self.advance(0.125);self.assertEqual(b._reserve(),6)

 def test_debt_schema_conflicts_fail_closed(self):
  # Real incompatible SQLite schemas must be rejected before reservation or migration.
  for case,sql,error in (
      ('v4_with_old_guard','CREATE TABLE clock_guard(id INTEGER PRIMARY KEY)','Versione quota'),
      ('v3_wrong_guard','ALTER TABLE clock_guard RENAME COLUMN wall TO invalid','Registro orologio'),
      ('v5_wrong_debt','ALTER TABLE quota_debt RENAME COLUMN logical TO invalid','Registro debito')):
   with self.subTest(case=case):
    self.path=self.path.parent/f'{case}.db'
    if case=='v3_wrong_guard':self.legacy(3,[(9000,'not_started')],hold=86400,cutoff=1,incomplete=True)
    else:
     self.v4_hold(proven=True,hold=82800)
     if case=='v5_wrong_debt':self.budget()._initialize_clock()
    with closing(sqlite3.connect(self.path)) as db,db:db.execute(sql)
    before=self.path.read_bytes(); marker=self.budget().marker.read_bytes()
    with self.assertRaisesRegex(RouterError,error):self.budget()._reserve()
    self.assertEqual(self.path.read_bytes(),before)
    self.assertEqual(self.budget().marker.read_bytes(),marker)

 def test_debt_v4_checkpoint_roundoff_is_not_a_blanket_hold(self):
  from custom_components.vz_fritz_sms.router import SendPreflightError
  # Two v4 checkpoints of 1 + .4 ULP could independently round the
  # decreasing hold, yielding a sum one ULP above its original duration.
  self.v4_hold(proven=True,logical=2+0.8*2**-36,hold=86398.0)
  b=self.budget();before=self.rows();b._initialize_clock()
  self.assertEqual(self.rows(),before);self.assertEqual(b._clock_hold_seconds(),0)
  with closing(sqlite3.connect(self.path)) as db:
   self.assertEqual(db.execute('SELECT count,logical FROM quota_debt').fetchone(),(1,0))
  with self.assertRaises(SendPreflightError) as err:b._reserve()
  self.assertEqual(err.exception.wait_seconds,58)
  self.advance(58);self.assertEqual(b._reserve(),3)
  # A larger discrepancy is not legacy floating-point roundoff evidence.
  self.path=self.path.parent/'beyond-roundoff.db'
  self.v4_hold(proven=True,logical=2.001,hold=86398.0)
  b=self.budget();before=self.rows();b._initialize_clock()
  self.assertEqual(b._clock_hold_seconds(),86398);self.assertEqual(self.rows(),before)
  with closing(sqlite3.connect(self.path)) as db:
   self.assertEqual(db.execute('SELECT count,logical FROM quota_debt').fetchone(),(0,0))

 def test_debt_v4_zero_and_unproven_hold(self):
  for hold in (0,86400):
   self.path=self.path.parent/f'v4-zero-{hold}.db'
   self.v4_hold(hold=hold)
   before=self.rows();b=self.budget();b._initialize_clock()
   self.assertEqual(self.rows(),before)
   self.assertEqual(b._clock_hold_seconds(),hold)
   with closing(sqlite3.connect(self.path)) as db:
    self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],5)
    self.assertEqual(db.execute('SELECT count,logical FROM quota_debt').fetchone(),(0,0))

 def test_debt_v4_migration_and_tamper(self):
  self.v4_hold(proven=True,hold=82800)
  before=self.rows();b=self.budget();b._initialize_clock()
  self.assertEqual(self.rows(),before);self.assertEqual(b._clock_hold_seconds(),0)
  with closing(sqlite3.connect(self.path)) as db:
   self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],5)
   self.assertEqual(db.execute('SELECT count,logical FROM quota_debt').fetchone(),(1,-3600))
  self.assertEqual(b._reserve(),3)
  for sql,error in (('UPDATE quota_debt SET count=0,logical=0','Integrità'),
                    ('UPDATE quota_debt SET count=99','debito'),
                    ('UPDATE quota_debt SET logical=1','debito'),
                    ('DELETE FROM quota_debt','debito'),
                    ('PRAGMA user_version=4','Versione')):
   with self.subTest(sql=sql):
    self.path=self.path.parent/(self.path.name+'.case')
    self.v4_hold(proven=True,hold=82800);b=self.budget();b._initialize_clock()
    with closing(sqlite3.connect(self.path)) as db,db:db.execute(sql)
    before=self.path.read_bytes()
    with self.assertRaisesRegex(RouterError,error):self.budget()._reserve()
    self.assertEqual(self.path.read_bytes(),before)

 def test_availability_legacy_complete_and_transition(self):
  for version in (0,1,2,3):
   for count in (0,1,4,5,20):
    self.path=self.path.parent/f'{version}-{count}.db';self.wall=10000.;self.mono=1000.;self.boot=B1
    self.legacy(version,[(self.wall-3600-i*60,'not_started') for i in reversed(range(count))])
    b=self.budget();b.profile='domotica';b._initialize_clock()
    if version<2 and count:
     self.advance(60)
    if version<2 and count>=5:
     with self.assertRaisesRegex(RouterError,'orario'):b._reserve()
     self.advance(3540)
    self.assertEqual(b._reserve(),count+1)
    self.assertEqual(self.rows()[-1][0],count+1)

 def test_availability_logical_oracle(self):
  # Independent elapsed-time oracle: only explicit observed intervals count.
  from custom_components.vz_fritz_sms.router import SendPreflightError
  elapsed=0;reservations=[];b=self.budget()
  for index in range(180):
   delta=(0,59,1,60,3599,1,86400)[index%7]
   self.advance(delta);elapsed+=delta
   b._initialize_clock();b._initialize_clock()
   if index%3==0:
    self.boot=f'00000000-0000-0000-0001-{index:012d}';self.mono=2
    self.wall+=100000 if index%2 else -100
    b=self.budget();b._initialize_clock()
   allowed=all(sum(elapsed-t<w for t in reservations)<limit for w,limit in ((60,1),(3600,5),(86400,20)))
   if allowed:
    ident=b._reserve();reservations.append(elapsed);b._settle(ident,'not_started')
   else:
    with self.assertRaises(SendPreflightError):b._reserve()
   self.assertEqual(b._status()['attempt_id'],len(reservations))

 def test_availability_profile_transition_persists(self):
  import asyncio
  self.legacy(1,[]);b=self.budget();b.profile='domotica'
  b._initialize_clock();self.assertEqual(asyncio.run(b.quota_clock_state()),(0,86400))
  for _ in range(5):
   b._settle(b._reserve(),'not_started');self.advance(60)
  with self.assertRaisesRegex(RouterError,'orario'):b._reserve()
  self.advance(86099);b._initialize_clock();self.boot=B2;self.mono=0.;self.wall+=999999
  b=self.budget();b.profile='domotica';b._initialize_clock()
  self.assertEqual(asyncio.run(b.quota_clock_state()),(0,1))
  self.advance(1);self.assertEqual(asyncio.run(b.quota_clock_state()),(0,0))
  for _ in range(12):
   b._settle(b._reserve(),'not_started');self.advance(60)
  with self.assertRaisesRegex(RouterError,'orario'):b._reserve()

 def test_availability_v2_active_hold_and_pruned_v1(self):
  self.legacy(2,[(9000,'uncertain')],hold=3600,cutoff=1)
  self.advance(1800);b=self.budget();b._initialize_clock()
  self.boot=B2;self.mono=1;b._initialize_clock()
  self.assertEqual(b._clock_hold_seconds(),1800)
  self.advance(1800);self.assertEqual(b._reserve(),2)
  self.assertEqual(b._status()['review_outcome'],'uncertain')
  self.path=self.path.parent/'pruned.db';self.legacy(1,[(9000,'not_started')])
  with closing(sqlite3.connect(self.path)) as db,db:db.execute('DELETE FROM attempts')
  b=self.budget();b._initialize_clock();self.assertEqual(b._clock_hold_seconds(),3600)
  self.advance(3600);self.assertEqual(b._reserve(),2)

 def test_availability_v3_complete_reboot_and_expired_outcome(self):
  from custom_components.vz_fritz_sms.router import SendPreflightError
  for count in (0,1,4,5,20):
   self.path=self.path.parent/f'complete-{count}.db';self.wall=100000.;self.mono=10000.;self.boot=B1
   rows=[(1,'uncertain')]+[(self.wall-3600-i*3600,'not_started') for i in reversed(range(count))]
   self.legacy(3,rows,cutoff=1)
   history=self.rows();self.boot=B2;self.wall+=999999;self.mono=1
   b=self.budget();b._initialize_clock();self.assertEqual(b._clock_hold_seconds(),0)
   self.assertEqual(self.rows(),history)
   if count:
    with self.assertRaises(SendPreflightError) as err:b._reserve()
    self.assertEqual(err.exception.wait_seconds,60);self.advance(60)
   if count==20:
    with self.assertRaises(SendPreflightError) as err:b._reserve()
    self.assertEqual(err.exception.wait_seconds,17940);self.advance(17940)
   self.assertEqual(b._reserve(),count+2)
   self.assertEqual(b._status()['review_outcome'],'uncertain')

 def test_availability_checkpoint_failure_never_credits_downtime(self):
  b=self.budget();b._reserve();self.advance(59)
  connect=b._connect
  def no_wait(mode='rw'):
   conn=connect(mode);conn.execute('PRAGMA busy_timeout=0');return conn
  b._connect=no_wait
  with closing(sqlite3.connect(self.path)) as conn:
   conn.execute('BEGIN');conn.execute('SELECT * FROM attempts').fetchall()
   with self.assertRaisesRegex(RouterError,'non disponibile'):b._initialize_clock()
  self.boot=B2;self.mono=0;self.wall+=86400
  b=self.budget();b._initialize_clock()
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):b._reserve()
  self.advance(59)
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):b._reserve()
  self.advance(1);self.assertEqual(b._reserve(),2)

 def test_availability_checkpoint_exact_and_idle(self):
  from custom_components.vz_fritz_sms.router import SendPreflightError
  b=self.budget();b._settle(b._reserve(),'not_started');self.advance(30)
  b._initialize_clock();b._initialize_clock()
  with self.assertRaises(SendPreflightError) as err:b._reserve()
  self.assertEqual(err.exception.wait_seconds,30)
  self.boot=B2;self.mono=0.;self.wall+=86400;b._initialize_clock()
  self.advance(29)
  with self.assertRaises(SendPreflightError) as err:b._reserve()
  self.assertEqual(err.exception.wait_seconds,1)
  self.advance(1);b._settle(b._reserve(),'not_started')
  self.advance(86400);b._initialize_clock();before=self.path.read_bytes()
  self.advance(300);b._initialize_clock();self.assertEqual(self.path.read_bytes(),before)

 def test_forward_jump_after_restart_does_not_prune_five_attempts(self):
  for _ in range(5):self.settled();self.advance(60)
  before=self.rows();self.wall+=7200
  with self.assertRaisesRegex(RouterError,'limite orario'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)
  self.advance(3299)
  with self.assertRaisesRegex(RouterError,'limite orario'):self.budget()._reserve()
  self.advance(1);self.assertEqual(self.settled(),6)
  self.assertEqual(self.rows()[:5],before)

 def test_boot_change_preserves_proven_age_and_history(self):
  self.settled();before=self.rows();self.advance(30);self.budget()._initialize_clock()
  self.boot=B2;self.wall+=7200;self.mono=5
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.advance(29);self.budget()._initialize_clock();self.boot=B3;self.mono=1
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.assertEqual(before,self.rows());self.advance(1);self.assertEqual(self.settled(),2)

 def test_inherited_hold_preserves_remaining_time_across_wall_and_boot(self):
  self.v4_hold()
  self.advance(3500);self.wall+=3600;self.budget()._initialize_clock()
  self.assertEqual(self.budget()._clock_hold_seconds(),82900)
  self.boot=B2;self.mono=10;self.wall+=90000;self.budget()._initialize_clock()
  self.assertEqual(self.budget()._clock_hold_seconds(),82900)
  self.advance(82899)
  with self.assertRaisesRegex(RouterError,'attesa prudenziale'):self.budget()._reserve()
  self.advance(1);self.assertEqual(self.settled(),3)

 def test_legacy_float_deadline_is_valid_but_overlong_deadline_is_rejected(self):
  import math
  for version,mono,duration in ((2,3000.041237113402,3600),(3,50000.0412371134,86400)):
   for corrupt in (False,True):
    with self.subTest(version=version,corrupt=corrupt):
     self.path=self.path.parent/f'float-{version}-{corrupt}.db';self.wall=10000.;self.mono=mono;self.boot=B1
     self.assertGreater((mono+duration)-mono,duration)
     self.legacy(version,[(9000,'not_started')],hold=duration,cutoff=1,incomplete=version==3)
     if corrupt:
      with closing(sqlite3.connect(self.path)) as db,db:db.execute('UPDATE clock_guard SET not_before=?',(math.nextafter(mono+duration,math.inf),))
     self.boot=B2;self.mono=10.;before=self.path.read_bytes();b=self.budget()
     if corrupt:
      with self.assertRaisesRegex(RouterError,'Dati orologio'):b._initialize_clock()
      self.assertEqual(self.path.read_bytes(),before)
     else:
      b._initialize_clock();self.assertEqual(b._clock_hold_seconds(),duration if version==2 else 0)
      with self.assertRaisesRegex(RouterError,'attesa prudenziale' if version==2 else 'almeno un minuto'):b._reserve()
      self.advance(duration);self.assertEqual(b._reserve(),3 if version==3 else 2)

 def test_availability_complete_v3_hold_recovers_real_capacity(self):
  from custom_components.vz_fritz_sms.router import SendPreflightError
  for boot_changed in (False,True):
   for count in (0,1,5,20):
    with self.subTest(boot_changed=boot_changed,count=count):
     self.path=self.path.parent/f'complete-{boot_changed}-{count}.db';self.wall=10000.;self.mono=1000.;self.boot=B1
     self.legacy(3,[(9000+i,'uncertain' if i==0 else 'not_started') for i in range(count)],hold=86400,cutoff=count)
     self.advance(61)
     if boot_changed:self.boot=B2;self.mono=100.
     b=self.budget();before=self.rows();b._initialize_clock();self.assertEqual(b._clock_hold_seconds(),0);self.assertEqual(self.rows(),before)
     if boot_changed and count:
      with self.assertRaises(SendPreflightError) as err:b._reserve()
      self.assertEqual(err.exception.wait_seconds,60);self.advance(60)
     if count>=5:
      with self.assertRaisesRegex(SendPreflightError,'orario'):b._reserve()
      self.advance(3600-(60 if boot_changed else 61))
     if count>=20:
      with self.assertRaisesRegex(SendPreflightError,'giornaliero'):b._reserve()
      self.advance(82800)
     self.assertEqual(b._reserve(),count+1)
     if count:self.assertEqual(b._status()['review_outcome'],'uncertain')

 def test_availability_settlement_preserves_known_outcome_without_clock(self):
  b=self.budget();ident=b._reserve()
  def lost_boot():raise OSError('synthetic boot unavailable')
  b._boot_id=lost_boot;b._settle(ident,'router_accepted');self.assertEqual(b._status()['last_outcome'],'router_accepted')
  with self.assertRaises(RouterError):b._reserve()
  self.assertEqual(self.rows(),[(ident,self.wall,'router_accepted')])
  b._boot_id=lambda:B1;self.advance(60);self.assertEqual(b._reserve(),ident+1)

 def test_availability_corrupt_legacy_metadata_never_mutates(self):
  # Real SQLite corruption fixtures, no in-memory substitutes for the ledger.
  cases=(('wal',2,"PRAGMA journal_mode=WAL",'Journal quota'),
         ('seq',2,"UPDATE sqlite_sequence SET seq=0 WHERE name='attempts'",'Sequenza quota'),
         ('missing_guard',3,'DELETE FROM clock_guard','Registro orologio'),
         ('bad_boot',3,"UPDATE clock_guard SET boot='invalid'",'Dati orologio'),
         ('regression',3,'UPDATE clock_guard SET mono=2000','Regressione'),
         ('active_attempt',3,'UPDATE clock_guard SET not_before=87400','tentativi durante attesa'),
         ('future',3,'UPDATE attempts SET at=10001','ordine storico'))
  for name,version,sql,error in cases:
   with self.subTest(name=name):
    self.path=self.path.parent/f'{name}.db';self.wall=10000.;self.mono=1000.;self.boot=B1
    self.legacy(version,[(9000,'not_started')])
    with closing(sqlite3.connect(self.path)) as conn,conn:conn.execute(sql)
    before=self.rows();b=self.budget()
    with self.assertRaisesRegex(RouterError,error):b._reserve()
    self.assertEqual(self.rows(),before)
    with closing(sqlite3.connect(self.path)) as conn:self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],version)

 def test_availability_v4_incoherent_stamps_and_overflow_never_mutate(self):
  from custom_components.vz_fritz_sms.budget import _CREATE,_QUOTA_CREATE,_TIME_CREATE,_MARKER
  for name,logical,mono,stamps,error in (
      ('order',100,1100,[90,80],'sequenza incoerente'),
      ('overflow',1e308,1e308,[0,1],'Orologio quota SMS non valido')):
   with self.subTest(name=name):
    self.path=self.path.parent/f'v4-{name}.db';self.wall=10000.;self.mono=mono;self.boot=B1
    with closing(sqlite3.connect(self.path)) as db,db:
     db.execute(_CREATE);db.execute(_QUOTA_CREATE);db.execute(_TIME_CREATE)
     db.executemany("INSERT INTO attempts(at,state) VALUES (?,'not_started')",[(9000,),(9001,)])
     db.executemany('INSERT INTO quota_time VALUES (?,?)',enumerate(stamps,1))
     db.execute('INSERT INTO quota_clock VALUES (1,?,?,?,?,?,?)',(B1,1000,logical,0,0,0));db.execute('PRAGMA user_version=4')
    self.budget().marker.write_bytes(_MARKER);before=self.path.read_bytes()
    with self.assertRaisesRegex(RouterError,error):self.budget()._reserve()
    self.assertEqual(self.path.read_bytes(),before)

 def test_availability_boot_changes_during_single_sample(self):
  b=self.budget();boot=iter((B1,B2));b._boot_id=lambda:next(boot)
  with self.assertRaisesRegex(RouterError,'Avvio del sistema'):b._reserve()
  self.assertEqual(self.rows(),[])
  # No attempt is counted; a consistent boot can migrate the empty ledger.
  b._boot_id=lambda:B2;self.assertEqual(b._reserve(),1)

 def test_availability_incomplete_migration_recheck_fails_closed(self):
  import asyncio
  from unittest.mock import AsyncMock,patch
  self.legacy(1,[(9000,'not_started')]);b=self.budget();before=self.path.read_bytes()
  # Simulate the asynchronous initializer returning without publishing a migration.
  with patch.object(b,'initialize_clock',new=AsyncMock()) as interrupted:
   with self.assertRaisesRegex(RouterError,'non disponibile'):asyncio.run(b.quota_clock_state())
   interrupted.assert_awaited_once()
  self.assertEqual(self.path.read_bytes(),before);b._initialize_clock()
  self.assertEqual(asyncio.run(b.quota_clock_state()),(0,86400))

 def test_availability_unresolved_capacity_is_not_erased_to_send(self):
  from custom_components.vz_fritz_sms.budget import _CREATE,_QUOTA_CREATE,_TIME_CREATE,_MARKER
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute(_CREATE);db.execute(_QUOTA_CREATE);db.execute(_TIME_CREATE)
   db.executemany("INSERT INTO attempts(at,state) VALUES (?,'uncertain')",[(i,) for i in range(1000)])
   db.executemany('INSERT INTO quota_time VALUES (?,?)',[(i,0) for i in range(1,1001)])
   db.execute('INSERT INTO quota_clock VALUES (1,?,?,?,?,?,?)',(B1,self.mono,86400,0,0,0));db.execute('PRAGMA user_version=4')
  self.budget().marker.write_bytes(_MARKER);prior=self.path.read_bytes();b=self.budget()
  with self.assertRaisesRegex(RouterError,'esiti irrisolti'):b._reserve()
  self.assertEqual(self.path.read_bytes(),prior);self.assertEqual(b._status()['review_outcome'],'uncertain')
  self.assertEqual(len(self.rows()),1000)

 def test_small_wall_adjustment_cannot_count_as_elapsed_seconds(self):
  self.settled();before=self.rows()
  self.wall+=65;self.mono+=55
  with self.assertRaisesRegex(RouterError,'attendere almeno un minuto'):self.budget()._reserve()
  self.assertEqual(before,self.rows())
  self.advance(5);self.assertEqual(self.settled(),2)
  self.assertEqual(self.rows()[1][1]-self.rows()[0][1],70)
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
  for corrupt in ["DROP TABLE quota_clock","DELETE FROM quota_clock","UPDATE quota_clock SET boot='bad'","UPDATE quota_clock SET hold=86401","DELETE FROM quota_time","UPDATE quota_time SET logical=NULL","UPDATE quota_clock SET excluded_through=2"]:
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
  with closing(sqlite3.connect(self.path)) as db:self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],5)
  self.assertEqual(len(self.rows()),2)
  self.assertEqual(set(self.budget()._status()),{'attempt_id','attempt_unix','last_outcome','review_outcome'})
 def test_startup_boot_change_preserves_available_capacity(self):
  self.settled();before=self.rows();self.advance(120);self.budget()._initialize_clock()
  self.boot=B2;self.mono=1200;self.budget()._initialize_clock()
  self.assertEqual(self.rows(),before);self.assertEqual(self.settled(),2)

 def test_boot_id_alone_detected_with_coherent_clock_and_higher_monotonic(self):
  self.settled();before=self.rows();self.advance(120);self.boot=B2
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)

 def test_monotonic_regression_with_coherent_wall_detected(self):
  self.settled();before=self.rows();self.advance(-50)
  with self.assertRaisesRegex(RouterError,'Regressione'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)
 def test_clock_tolerance_boundaries_both_signs(self):
  for drift in (10.1,-10.1):
   with self.subTest(drift=drift):
    self.path=self.path.parent/(self.path.name+'.case')
    self.wall=10000.;self.mono=1000.;self.boot=B1
    self.settled();before=self.rows();self.advance(60);self.wall+=drift
    self.assertEqual(self.settled(),2);self.assertEqual(self.rows()[:1],before)

 def test_future_wall_epoch_does_not_change_logical_windows(self):
  self.settled();self.wall+=86400*365
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.advance(86400);self.assertEqual(self.settled(),2);before=self.rows()
  self.wall-=86400*365;self.advance(59)
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.assertEqual(self.rows(),before);self.advance(1);self.assertEqual(self.settled(),3)
  self.assertLess(self.rows()[-1][1],before[-1][1])

 def test_startup_fresh_no_files_and_corrupt_existing_blocks(self):
  self.budget()._initialize_clock();self.assertEqual(list(self.path.parent.iterdir()),[])
  self.path.write_bytes(b'bad sqlite');self.budget().marker.write_bytes(b'VZ-SMS-QUOTA-v1\n')
  before=self.path.read_bytes()
  with self.assertRaises(RouterError):self.budget()._initialize_clock()
  self.assertEqual(self.path.read_bytes(),before)
 def test_startup_legacy_marker_missing_preserves_and_transitions(self):
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))")
   db.execute("INSERT INTO attempts(at,state) VALUES(9000,'not_started')")
  before=self.rows()
  self.budget()._initialize_clock()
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
 def test_inherited_hold_countdown_read_only_after_boot(self):
  import asyncio
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),0)
  self.assertEqual(list(self.path.parent.iterdir()),[])
  self.v4_hold()
  self.budget()._initialize_clock();prior=self.rows();self.advance(120);self.budget()._initialize_clock();self.boot=B2
  original=self.path.read_bytes();self.assertEqual(self.budget()._clock_hold_seconds(),86280)
  self.assertEqual(original,self.path.read_bytes());self.budget()._initialize_clock()
  self.advance(59);self.assertEqual(self.budget()._clock_hold_seconds(),86221)
  self.assertEqual(self.rows(),prior);self.advance(86221)
  self.assertEqual(self.budget()._clock_hold_seconds(),0)

 def test_clock_status_legacy_missing_and_corrupt(self):
  b=self.budget();b.marker.write_bytes(b'VZ-SMS-QUOTA-v1\n')
  with self.assertRaisesRegex(RouterError,'mancante'):b._clock_hold_seconds()
  b.marker.unlink()
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))")
  self.assertIsNone(b._clock_hold_seconds())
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

 def test_wall_correction_keeps_hold_clear_without_attempt(self):
  import asyncio
  self.settled();before=self.rows();self.wall+=7200
  self.assertEqual(asyncio.run(self.budget().clock_hold_seconds()),0)
  self.assertEqual(self.rows(),before)
  self.advance(59)
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.advance(1);self.assertEqual(self.settled(),2)

 def test_wall_jump_status_does_not_need_migration_or_hold(self):
  import asyncio
  self.settled();before=self.rows();self.wall+=7200;b=self.budget()
  async def interrupted():raise asyncio.CancelledError()
  b.initialize_clock=interrupted
  self.assertEqual(asyncio.run(b.clock_hold_seconds()),0)
  self.budget()._initialize_clock()
  with self.assertRaisesRegex(RouterError,'almeno un minuto'):self.budget()._reserve()
  self.assertEqual(self.rows(),before)

 def test_interrupted_transient_observation_cannot_shorten_rolling_window(self):
  import asyncio
  for i in range(5):
   self.settled()
   if i<4:self.advance(60)
  prior=self.rows();self.wall+=7200;b=self.budget()
  async def interrupted():raise asyncio.CancelledError()
  b.initialize_clock=interrupted
  self.assertEqual(asyncio.run(b.clock_hold_seconds()),0)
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
   conn.execute('UPDATE quota_clock SET mono=?,logical=60 WHERE id=1',(self.mono,))
   conn.execute('INSERT INTO quota_time VALUES(2,60)')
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
