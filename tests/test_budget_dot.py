"""Dot independent synthetic ledger verification. No hardware/network."""
import os, pathlib, sqlite3, tempfile, unittest
from contextlib import closing
from unittest.mock import patch
from custom_components.vz_fritz_sms.budget import AttemptBudget, DeletionLedger
from custom_components.vz_fritz_sms.router import RouterError
MARKER=b'VZ-SMS-QUOTA-v1\n'
SCHEMA="CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))"
DELETE_SCHEMA='CREATE TABLE last_delete (generation INTEGER NOT NULL,status TEXT NOT NULL,confirmed INTEGER NOT NULL,uncertain INTEGER NOT NULL,remaining INTEGER NOT NULL)'
OUT={'status':'uncertain','confirmed':0,'uncertain':1,'remaining':0}
class Integrity(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=pathlib.Path(self.tmp.name)/'ledger.db'
 def files(self):
  return {p.name:p.read_bytes() for p in self.path.parent.iterdir() if p.is_file()}
 def seed(self,sql,version=1,rows=()):
  with closing(sqlite3.connect(self.path)) as db, db:
   db.execute(sql)
   db.execute(f'PRAGMA user_version={version}')
   for stmt,params in rows:db.execute(stmt,params)
  self.path.with_name(self.path.name+'.initialized').write_bytes(MARKER)
 def blocked(self,call,msg):
  before=self.files()
  with self.assertRaisesRegex(RouterError,msg):call()
  self.assertEqual(self.files(),before)
 def test_invalid_quota_version_schema_constraint_count_and_rows(self):
  cases=[
   (SCHEMA,4,[], 'Versione'),
   ('CREATE TABLE attempts(id INTEGER PRIMARY KEY, at REAL, state TEXT)',1,[],'Schema'),
   ("CREATE TABLE attempts(id INTEGER PRIMARY KEY, at REAL NOT NULL, state TEXT NOT NULL)",1,[],'Vincoli'),
   (SCHEMA,1,[("INSERT INTO attempts(at,state) VALUES (?,?)",(float(i),'router_accepted')) for i in range(1001)],'Registro quota'),
   (SCHEMA,1,[("INSERT INTO attempts(id,at,state) VALUES (?,?,?)",(-1,5000.,'router_accepted'))],'Dati quota')]
  for sql,version,rows,msg in cases:
   with self.subTest(msg=msg):
    for p in self.path.parent.iterdir():p.unlink()
    self.seed(sql,version,rows)
    self.blocked(AttemptBudget(self.path)._status,msg)
 def test_marker_missing_db_and_settle_invalid(self):
  b=AttemptBudget(self.path);b.marker.write_bytes(MARKER)
  self.blocked(b._reserve,'mancante')
  self.blocked(lambda:b._settle(1,'router_accepted'),'non disponibile')
  self.blocked(lambda:b._settle(1,'reserved'),'non valido')
 def test_marker_creation_collision_preserves_existing_marker(self):
  b=AttemptBudget(self.path);b.marker.write_bytes(MARKER)
  self.assertFalse(b._write_marker());self.assertEqual(b.marker.read_bytes(),MARKER)
  self.assertFalse(self.path.exists())
 def test_marker_race_create_and_remove_blocks_without_db(self):
  b=AttemptBudget(self.path);original=os.open
  def race(path,flags,*args,**kwargs):
   if pathlib.Path(path)==b.marker and flags & os.O_EXCL:
    fd=original(path,flags,*args,**kwargs);os.close(fd);b.marker.unlink()
    raise FileExistsError('simulated competing marker creation/removal')
   return original(path,flags,*args,**kwargs)
  with patch('custom_components.vz_fritz_sms.budget.os.open',side_effect=race):
   self.blocked(b._reserve,'Indicatore quota non disponibile')
 def test_marker_race_competing_valid_creation_fails_closed(self):
  b=AttemptBudget(self.path);original=os.open
  def race(path,flags,*args,**kwargs):
   if pathlib.Path(path)==b.marker and flags & os.O_EXCL:
    fd=original(path,flags,*args,**kwargs);os.write(fd,MARKER);os.close(fd)
    raise FileExistsError('competing marker persisted')
   return original(path,flags,*args,**kwargs)
  with patch('custom_components.vz_fritz_sms.budget.os.open',side_effect=race):
   with self.assertRaisesRegex(RouterError,'Inizializzazione quota'):b._reserve()
  self.assertEqual(b.marker.read_bytes(),MARKER);self.assertFalse(self.path.exists())
 def test_schema_initialization_collision_preserves_other_table(self):
  b=AttemptBudget(self.path);original=b._connect
  def collision(mode='rw'):
   if mode=='rwc':
    with closing(sqlite3.connect(self.path)) as db, db:db.execute(SCHEMA);db.execute("INSERT INTO attempts(at,state) VALUES(5000,'router_accepted')")
   return original(mode)
  with patch.object(b,'_connect',side_effect=collision):
   with self.assertRaisesRegex(RouterError,'non disponibile'):b._reserve()
  with closing(sqlite3.connect(self.path)) as db, db:self.assertEqual(db.execute('SELECT at,state FROM attempts').fetchall(),[(5000.0,'router_accepted')])
  self.assertEqual(b.marker.read_bytes(),MARKER)
 def test_delete_ledger_invalid_schema_version_count_and_state(self):
  cases=[
   (DELETE_SCHEMA,2,[(1,'confirmed',1,0,0)],'Registro esito'),
   ('CREATE TABLE last_delete(generation INTEGER,status TEXT,confirmed INTEGER,uncertain INTEGER,remaining INTEGER)',1,[(1,'confirmed',1,0,0)],'Schema esito'),
   (DELETE_SCHEMA,1,[],'Registro esito'),
   (DELETE_SCHEMA,1,[(1,'bogus',0,1,0)],'Registro esito')]
  for sql,version,rows,msg in cases:
   with self.subTest(msg=msg):
    for p in self.path.parent.iterdir():p.unlink()
    self.seed(sql,version,[('INSERT INTO last_delete VALUES(?,?,?,?,?)',r) for r in rows])
    self.blocked(DeletionLedger(self.path)._delete_status,msg)
 def test_delete_missing_marker_or_db_and_no_implicit_creation(self):
  d=DeletionLedger(self.path);d.marker.write_bytes(MARKER)
  self.blocked(d._delete_status,'mancante')
  self.blocked(lambda:d._delete_write(0,OUT,True),'mancante')
  d.marker.unlink()
  self.blocked(lambda:d._delete_write(1,OUT,True),'non valido')
  self.blocked(lambda:d._delete_write(1,OUT,False),'non valido')
  self.seed(DELETE_SCHEMA,1,[('INSERT INTO last_delete VALUES(?,?,?,?,?)',(0,'none',0,0,0))])
  d.marker.unlink()
  self.blocked(d._delete_status,'non inizializzato')
  self.blocked(lambda:d._delete_write(0,OUT,True),'non valido')
 def test_corrupt_storage_in_native_status_and_update(self):
  self.path.write_bytes(b'not a SQLite database');d=DeletionLedger(self.path);d.marker.write_bytes(MARKER)
  self.blocked(d._delete_status,'non disponibile')
  self.blocked(lambda:d._delete_write(0,OUT,True),'non registrabile')
  self.blocked(lambda:AttemptBudget(self.path)._settle(1,'uncertain'),'non registrabile')
 def test_attempt_corrupt_status_blocks(self):
  self.path.write_bytes(b'not a SQLite database')
  b=AttemptBudget(self.path);b.marker.write_bytes(MARKER)
  self.blocked(b._status,'non disponibile')
 def test_delete_stale_generation_and_count_change_preserve_outcome(self):
  d=DeletionLedger(self.path);first=d._delete_write(0,OUT,True)
  self.assertEqual(first,1)
  self.assertEqual(d._delete_status(),{'generation':1,**OUT})
  self.blocked(lambda:d._delete_write(0,OUT,True),'Esito precedente cambiato')
  self.blocked(lambda:d._delete_write(1,{'status':'confirmed','confirmed':2,'uncertain':0,'remaining':0},False),'Contatori esito')
  self.assertEqual(d._delete_status(),{'generation':1,**OUT})
  self.assertEqual(d._delete_write(1,{'status':'confirmed','confirmed':1,'uncertain':0,'remaining':0},False),1)
  self.assertEqual(d._delete_status()['confirmed'],1)
 def test_delete_unexpected_post_update_outcome_rolls_back(self):
  d=DeletionLedger(self.path);self.assertEqual(d._delete_write(0,OUT,True),1)
  with closing(sqlite3.connect(self.path)) as db,db:
   db.execute("CREATE TRIGGER synthetic_change AFTER UPDATE ON last_delete WHEN NEW.status='confirmed' BEGIN UPDATE last_delete SET status='uncertain',confirmed=0,uncertain=1,remaining=0; END")
  self.blocked(lambda:d._delete_write(1,{'status':'confirmed','confirmed':1,'uncertain':0,'remaining':0},False),'Esito cancellazione incoerente')
  self.assertEqual(d._delete_status(),{'generation':1,**OUT})

if __name__=='__main__':unittest.main()
