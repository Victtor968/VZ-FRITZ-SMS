"""Installation-wide, fail-closed durable quota, no recipient or message data.

Recovery: the only automatic repair is SQLite's own rollback of a hot journal
beside an existing database. Nothing here recreates, truncates or resets a ledger.

Manual procedure when sending or status stays blocked:
1. Stop Home Assistant. Copy the database, its "-journal" file (if any) and the
   ".initialized" marker together; never delete or rename any of them in place.
2. Preserve the clock metadata. Quota age advances only on a verified boot
   using monotonic elapsed time. Unknown downtime receives no credit. Incomplete history may retain a justified safety hold. Never edit rows or clock metadata.
3. Inspect only a second copy (PRAGMA quick_check; SELECT * FROM attempts).
4. Database valid and present but marker truncated: write exactly the line
   VZ-SMS-QUOTA-v1 (with final newline) to the marker. Never do this without the
   database.
5. Database missing, empty or corrupt: there is no supported unlock. Restoring an
   older backup loses recent attempts, so check the router log and wait at least
   24 hours before sending.
"""
from __future__ import annotations

import asyncio
import hashlib
from fractions import Fraction
import threading
from functools import wraps
import math
import os
import re
import sqlite3
import time
from pathlib import Path

from .router import RouterError, SendPreflightError

_STATES = frozenset({"reserved", "not_started", "uncertain", "router_accepted"})
_MARKER = b"VZ-SMS-QUOTA-v1\n"
_CLOCK_CREATE = "CREATE TABLE clock_guard (id INTEGER PRIMARY KEY CHECK(id=1), boot TEXT NOT NULL, wall REAL NOT NULL, mono REAL NOT NULL, not_before REAL NOT NULL, cutoff INTEGER NOT NULL)"
_BOOT_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_CLOCK_HOLD = 86400
_QUOTA_CREATE = "CREATE TABLE quota_clock (id INTEGER PRIMARY KEY, boot TEXT NOT NULL, mono REAL NOT NULL, logical REAL NOT NULL, hold REAL NOT NULL, transition REAL NOT NULL, excluded_through INTEGER NOT NULL)"
_DEBT_CREATE = "CREATE TABLE quota_debt (id INTEGER PRIMARY KEY, count INTEGER NOT NULL, logical REAL NOT NULL)"
_TIME_CREATE = "CREATE TABLE quota_time (id INTEGER PRIMARY KEY, logical REAL)"
QUOTA_PROFILES = {"prudente": (5, 20), "domotica": (12, 30)}
_CREATE = "CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))"
# One statement, one snapshot: the latest row and whether any retained row is still unresolved.
_LATEST = "SELECT id,at,state,EXISTS(SELECT 1 FROM attempts WHERE state IN ('reserved','uncertain')) FROM attempts ORDER BY id DESC LIMIT 1"


def _round_up(value):
    """Round a logical timestamp toward younger age, never older."""
    rounded=float(value)
    return math.nextafter(rounded,math.inf) if rounded<value else rounded


def _outcomes(row) -> tuple[str, str]:
    """(last_outcome, review_outcome): a later row never hides a retained risk."""
    if row is None:
        return 'none', 'none'
    last = 'uncertain' if row[2] == 'reserved' else row[2]
    return last, 'uncertain' if row[3] else last


def _serialized(method):
    @wraps(method)
    def locked(self, *args, **kwargs):
        with self._witness_lock:
            try:
                self._bind_lineage()
            except (OSError, RuntimeError):
                raise RouterError('Registro quota SMS non disponibile') from None
            return method(self, *args, **kwargs)
    return locked


class _Lineage:
    """Shared committed snapshots for one canonical file throughout Core lifetime."""

    def __init__(self):
        self.accepted = ()
        self.observe_lock = threading.Lock()
        self.commit_lock = threading.Lock()


# One installation ledger in production. Keep its witness even across reloads
# and object replacements; only a process restart loses this volatile state.
_LINEAGES: dict[Path, _Lineage] = {}
_LINEAGES_LOCK = threading.Lock()


class AttemptBudget:
    """An attempt is reserved before any send. A missing initialized DB fails closed."""
    _track_integrity=True

    def __init__(self,path: str | Path) -> None:
        self.path=Path(path)
        self.marker=self.path.with_name(self.path.name+'.initialized')
        self.profile="prudente"
        self._initialized=False
        self._integrity_lost=False
        self._highest_version=0
        self._witness_lock=threading.RLock()
        self._lineage = None
        self._clock=time.time
        self._monotonic=time.monotonic
        self._boot_id=lambda:Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()

    def _bind_lineage(self):
        # Resolve once on the SQLite worker, never during HA object setup.
        if self._lineage is None:
            self.path = self.path.resolve()
            self.marker = self.path.with_name(self.path.name + '.initialized')
            with _LINEAGES_LOCK:
                self._lineage = _LINEAGES.setdefault(self.path, _Lineage())

    def _snapshot(self, conn, version):
        rows=conn.execute('SELECT id,at,state FROM attempts ORDER BY id').fetchall()
        guard=self._read_quota_clock(conn) if version>=4 else self._read_clock_guard(conn) if version>=2 else None
        if version>=4:
            guard=(guard,conn.execute('SELECT id,logical FROM quota_time ORDER BY id').fetchall())
        if version==5:
            guard=(guard,self._read_debt(conn))
        sequence=conn.execute("SELECT seq FROM sqlite_sequence WHERE name='attempts'").fetchall()
        return (sequence,hashlib.sha256(repr((version,rows,guard,sequence)).encode()).digest())

    def _observe(self, conn, version):
        snapshot=self._snapshot(conn,version)
        lineage = self._lineage
        with lineage.observe_lock:
            if lineage.accepted and snapshot not in lineage.accepted:
                self._integrity_lost=True
                raise RouterError('Integrità quota SMS compromessa: invio bloccato')
            if not lineage.accepted:
                lineage.accepted = (snapshot,)

    def _commit(self, conn):
        version=conn.execute('PRAGMA user_version').fetchone()[0]
        snapshot=self._snapshot(conn,version)
        lineage = self._lineage
        # SQLite owns transaction ordering. Readers must remain able to observe
        # the previous snapshot while COMMIT is waiting for their read lock.
        with lineage.commit_lock:
            with lineage.observe_lock:
                previous = lineage.accepted
                lineage.accepted = (*previous, snapshot)
            try:
                conn.commit()
            except BaseException:
                with lineage.observe_lock:
                    lineage.accepted = previous
                raise
            with lineage.observe_lock:
                lineage.accepted = (snapshot,)
            self._highest_version=max(self._highest_version,version)

    def _check_files(self) -> None:
        """Run before SQLite opens: it would discard a journal of a lost or empty DB."""
        if self._track_integrity and (self._initialized or self._lineage.accepted) and not self.path.exists() and not self.marker.exists():
            self._integrity_lost=True
        if self._integrity_lost:
            raise RouterError('Integrità quota SMS compromessa: invio bloccato')
        if self.path.exists():
            self._initialized=True
        journal=self.path.with_name(self.path.name+'-journal').exists()
        if self.path.is_file():
            if self.path.stat().st_size==0:
                raise RouterError('Database SMS vuoto: invio bloccato, conservare i file')
        elif journal:
            raise RouterError('Journal SMS senza database: invio bloccato, conservare i file')

    def _marker_present(self) -> bool:
        try:
            with self.marker.open('rb') as handle: raw=handle.read(len(_MARKER)+1)
        except FileNotFoundError:return False
        if raw!=_MARKER:
            raise RouterError('Indicatore quota SMS non valido: invio bloccato')
        self._initialized=True
        return True

    def _write_marker(self) -> bool:
        try:fd=os.open(self.marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        except FileExistsError:
            if not self._marker_present():
                raise RouterError('Indicatore quota non disponibile')
            return False
        with os.fdopen(fd,'wb') as handle:
            handle.write(_MARKER);handle.flush();os.fsync(handle.fileno())
        # Persist creation in directory, where supported (Linux HA is the target).
        fd=os.open(self.marker.parent,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
        return True

    def _connect(self,mode: str='rw') -> sqlite3.Connection:
        conn=sqlite3.connect(self.path.resolve().as_uri()+'?mode='+mode,uri=True,timeout=3.0,isolation_level=None)
        try:
            if mode!='ro':conn.execute('PRAGMA synchronous=EXTRA' if self._track_integrity else 'PRAGMA synchronous=FULL')
        except BaseException:
            conn.close()
            raise
        return conn

    def _validate(self,conn: sqlite3.Connection,*,legacy: bool=False) -> int:
        version=conn.execute('PRAGMA user_version').fetchone()[0]
        if conn.execute('PRAGMA journal_mode').fetchone()[0]!='delete':
            raise RouterError('Journal quota SMS non valido')
        if version not in ((0,1,2,3,4,5) if legacy else (1,2,3,4,5)):
            raise RouterError('Versione quota SMS non valida')
        columns=[(r[1],r[2],r[3],r[5]) for r in conn.execute('PRAGMA table_info(attempts)')]
        if columns!=[('id','INTEGER',0,1),('at','REAL',1,0),('state','TEXT',1,0)]:
            raise RouterError('Schema quota SMS non valido')
        schema=conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='attempts'").fetchone()
        if not schema or "AUTOINCREMENT" not in schema[0].upper() or "CHECK(state IN ('reserved','not_started','uncertain','router_accepted'))" not in schema[0]:
            raise RouterError('Vincoli quota SMS non validi')
        count=conn.execute('SELECT COUNT(*) FROM attempts').fetchone()[0]
        if count>1000:
            raise RouterError('Registro quota SMS non valido')
        for ident,at,state in conn.execute('SELECT id,at,state FROM attempts'):
            if type(ident) is not int or ident<=0 or type(at) not in (int,float) or not math.isfinite(at) or at<0 or state not in _STATES:
                raise RouterError('Dati quota SMS non validi')
        sequence=conn.execute("SELECT seq FROM sqlite_sequence WHERE name='attempts'").fetchall()
        maximum=conn.execute('SELECT COALESCE(MAX(id),0) FROM attempts').fetchone()[0]
        if len(sequence)>1 or (not sequence and maximum) or (sequence and (type(sequence[0][0]) is not int or sequence[0][0]<maximum)):
            raise RouterError('Sequenza quota SMS non valida')
        if version<self._highest_version:
            raise RouterError('Versione quota SMS non valida')
        if version<4 and conn.execute("SELECT 1 FROM sqlite_master WHERE name IN ('quota_clock','quota_time')").fetchone():
            raise RouterError('Versione quota SMS non valida')
        if version>=4 and conn.execute("SELECT 1 FROM sqlite_master WHERE name='clock_guard'").fetchone():
            raise RouterError('Versione quota SMS non valida')
        if version<5 and conn.execute("SELECT 1 FROM sqlite_master WHERE name='quota_debt'").fetchone():
            raise RouterError('Versione quota SMS non valida')
        if version>=4:
            self._read_quota_clock(conn)
            if version==5:
                self._read_debt(conn)
        elif version>=2:
            self._read_clock_guard(conn)
        self._highest_version=max(self._highest_version,version)
        return version

    def _read_clock_guard(self,conn):
        columns=[(r[1],r[2],r[3],r[5]) for r in conn.execute('PRAGMA table_info(clock_guard)')]
        if columns!=[('id','INTEGER',0,1),('boot','TEXT',1,0),('wall','REAL',1,0),('mono','REAL',1,0),('not_before','REAL',1,0),('cutoff','INTEGER',1,0)]:
            raise RouterError('Registro orologio quota SMS non valido')
        rows=conn.execute('SELECT id,boot,wall,mono,not_before,cutoff FROM clock_guard').fetchall()
        if len(rows)!=1:
            raise RouterError('Registro orologio quota SMS non valido')
        ident,boot,wall,mono,not_before,cutoff=rows[0]
        if ident!=1 or not isinstance(boot,str) or not _BOOT_ID.fullmatch(boot) or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in (wall,mono,not_before)) or (not_before!=0 and not_before<mono) or type(cutoff) is not int or cutoff<0 or cutoff>(conn.execute('SELECT COALESCE(MAX(id),0) FROM attempts').fetchone()[0]):
            raise RouterError('Dati orologio quota SMS non validi')
        return boot,wall,mono,not_before,cutoff

    def _trusted_boot(self):
        boot=self._boot_id()
        if not isinstance(boot,str) or not _BOOT_ID.fullmatch(boot):
            raise RouterError('Avvio del sistema non verificabile: invio bloccato')
        return boot

    def _read_quota_clock(self, conn):
        guard_columns=[(r[1],r[2],r[3],r[5]) for r in conn.execute('PRAGMA table_info(quota_clock)')]
        time_columns=[(r[1],r[2],r[3],r[5]) for r in conn.execute('PRAGMA table_info(quota_time)')]
        if guard_columns!=[('id','INTEGER',0,1),('boot','TEXT',1,0),('mono','REAL',1,0),('logical','REAL',1,0),('hold','REAL',1,0),('transition','REAL',1,0),('excluded_through','INTEGER',1,0)] or time_columns!=[('id','INTEGER',0,1),('logical','REAL',0,0)]:
            raise RouterError('Registro orologio quota SMS non valido')
        rows=conn.execute('SELECT * FROM quota_clock').fetchall()
        if len(rows)!=1:
            raise RouterError('Registro orologio quota SMS non valido')
        ident,boot,mono,logical,hold,transition,excluded=rows[0]
        if ident!=1 or not isinstance(boot,str) or not _BOOT_ID.fullmatch(boot) or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in (mono,logical,hold,transition)) or hold>86400 or transition>86400:
            raise RouterError('Dati orologio quota SMS non validi')
        sequence=conn.execute("SELECT COALESCE(MAX(seq),0) FROM sqlite_sequence WHERE name='attempts'").fetchone()[0]
        if type(excluded) is not int or excluded<0 or excluded>sequence:
            raise RouterError('Dati orologio quota SMS non validi: esclusione incoerente')
        attempt_ids=conn.execute('SELECT id FROM attempts ORDER BY id').fetchall()
        times=conn.execute('SELECT id,logical FROM quota_time ORDER BY id').fetchall()
        if attempt_ids!=[(i,) for i,_ in times] or any((t is None)!=(i<=excluded) or (t is not None and (type(t) not in (int,float) or not math.isfinite(t) or t>logical)) for i,t in times):
            raise RouterError('Dati orologio quota SMS non validi: prenotazioni incoerenti')
        stamps=[t for _,t in times if t is not None]
        if stamps!=sorted(stamps):
            raise RouterError('Dati orologio quota SMS non validi: sequenza incoerente')
        return boot,mono,logical,hold,transition,excluded

    def _read_debt(self,conn):
        columns=[(r[1],r[2],r[3],r[5]) for r in conn.execute('PRAGMA table_info(quota_debt)')]
        if columns!=[('id','INTEGER',0,1),('count','INTEGER',1,0),('logical','REAL',1,0)]:
            raise RouterError('Registro debito quota SMS non valido')
        rows=conn.execute('SELECT id,count,logical FROM quota_debt LIMIT 2').fetchall()
        missing=self._missing_attempts(conn)
        if len(rows)!=1:
            raise RouterError('Registro debito quota SMS non valido')
        ident,count,stamp=rows[0]
        if (ident!=1 or type(count) is not int or not 0<=count<=missing
                or type(stamp) not in (int,float) or not math.isfinite(stamp)
                or not -86400<=stamp<=0 or (not count and stamp!=0)):
            raise RouterError('Dati debito quota SMS non validi')
        return count,stamp

    def _missing_attempts(self,conn):
        return conn.execute("SELECT COALESCE((SELECT seq FROM sqlite_sequence WHERE name='attempts'),0)-(SELECT COUNT(*) FROM attempts)").fetchone()[0]

    def _create_debt(self,conn,count=0,stamp=0):
        conn.execute(_DEBT_CREATE)
        conn.execute('INSERT INTO quota_debt VALUES(1,?,?)',(count,stamp if count else 0))
        conn.execute('PRAGMA user_version=5')

    def _migrate_v4(self,conn):
        _,_,logical,hold,transition,cutoff=self._read_quota_clock(conn)
        # A v3 hold migrated by v4 excluded every retained attempt. An
        # hourly-only transition or a hold without that evidence is preserved.
        maximum=conn.execute('SELECT COALESCE(MAX(id),0) FROM attempts').fetchone()[0]
        # Legacy v4 rounded logical and hold separately at each checkpoint.
        # Allow a bounded 1 us drift in their sum; clamping the resulting stamp
        # to zero never credits unproven age, even inside that tolerance.
        if hold and not transition and cutoff==maximum and Fraction(logical)+Fraction(hold)<=86400+Fraction(1,1000000):
            stamp=min(0,_round_up(Fraction(logical)+Fraction(hold)-86400))
            conn.execute('UPDATE quota_time SET logical=?',(stamp,))
            conn.execute('UPDATE quota_clock SET hold=0, excluded_through=0 WHERE id=1')
            self._create_debt(conn,self._missing_attempts(conn),stamp)
        else:
            self._create_debt(conn)

    def _clock_sample(self):
        boot=self._trusted_boot()
        now=self._clock();mono=self._monotonic()
        if not math.isfinite(now) or not math.isfinite(mono) or now<0 or mono<0:
            raise RouterError('Orologio quota SMS non valido')
        if self._trusted_boot()!=boot:
            raise RouterError('Avvio del sistema non verificabile: invio bloccato')
        return boot,now,mono

    def _migrate_clock(self,conn,version,boot,mono,fresh):
        rows=conn.execute('SELECT id,at FROM attempts ORDER BY id').fetchall()
        hold=0;transition=0 if fresh or version==3 else 86400
        cutoff=0;reference=None;recovered_age=None
        if version>=2:
            previous,wall0,mono0,deadline,cutoff=self._read_clock_guard(conn)
            duration=3600 if version==2 else 86400
            # Compare the same floating-point addition used by the legacy writer.
            # Subtraction may exceed the duration by one ULP for a valid deadline.
            if deadline and deadline>mono0+duration:
                raise RouterError('Dati orologio quota SMS non validi')
            if previous==boot:
                if mono<mono0:
                    raise RouterError('Regressione orologio monotono quota SMS')
                reference=wall0+(mono-mono0)
            hold=min(duration,max(0,deadline-(mono if previous==boot else mono0))) if deadline else 0
        elif not fresh:
            # A gap in AUTOINCREMENT proves historical rows may have been pruned.
            seq=conn.execute("SELECT seq FROM sqlite_sequence WHERE name='attempts'").fetchone()
            if seq and seq[0]!=len(rows):
                hold=3600
        eligible=[at for i,at in rows if i>cutoff]
        if version>=2:
            if deadline and eligible:
                raise RouterError('Dati orologio quota SMS non validi: tentativi durante attesa')
            if version==3 and hold:
                # All historical attempts share the minimum proven age.
                # Missing IDs are a conservative upper bound, including gaps
                # from AUTOINCREMENT, without inventing outcomes.
                anchor=mono if previous==boot else mono0
                recovered_age=max(0,-_round_up(Fraction(deadline)-Fraction(anchor)-duration))
                hold=0;cutoff=0
            ordered=eligible==sorted(eligible)
            if (not ordered and (version==3 or reference is not None)) or (reference is not None and eligible and eligible[-1]>reference):
                raise RouterError('Dati orologio quota SMS non validi: ordine storico')
            if reference is None and eligible and ordered:
                reference=eligible[-1]
        conn.execute(_QUOTA_CREATE);conn.execute(_TIME_CREATE)
        for ident,at in rows:
            if recovered_age is not None:
                stamp=-recovered_age
            elif version==3 and ident<=cutoff:
                stamp=None
            elif version==2 and ident<=cutoff:
                # The earlier epoch was excluded by a legacy hourly hold.
                stamp=-max(3600-hold,reference-eligible[0] if eligible and reference is not None else 0)
            else:
                stamp=at-reference if reference is not None else 0
            conn.execute('INSERT INTO quota_time VALUES(?,?)',(ident,stamp))
        if version>=2:
            conn.execute('DROP TABLE clock_guard')
        conn.execute('INSERT INTO quota_clock VALUES(1,?,?,?,?,?,?)',(boot,mono,0,hold,transition,cutoff if version==3 else 0))
        self._create_debt(conn,self._missing_attempts(conn) if recovered_age is not None else 0,-recovered_age if recovered_age is not None else 0)
        return 0,hold,transition

    def _guard_clock(self,conn,version,boot,mono,*,fresh=False,write=True,force=False):
        if version<4:
            return self._migrate_clock(conn,version,boot,mono,fresh)
        if version==4:
            self._migrate_v4(conn)
        previous,mono0,logical,hold,transition,_excluded=self._read_quota_clock(conn)
        if previous==boot and mono<mono0:
            raise RouterError('Regressione orologio monotono quota SMS')
        delta=mono-mono0 if previous==boot else 0
        debt_count,debt_stamp=self._read_debt(conn)
        active=hold or transition or (debt_count and Fraction(logical)-Fraction(debt_stamp)<86400) or conn.execute('SELECT 1 FROM quota_time WHERE logical>? LIMIT 1',(-_round_up(86400-Fraction(logical)),)).fetchone()
        exact=Fraction(logical)+(Fraction(mono)-Fraction(mono0) if previous==boot else 0)
        if not math.isfinite(logical+delta):
            raise RouterError('Orologio quota SMS non valido')
        logical=-_round_up(-exact)
        hold=max(0,hold-delta);transition=max(0,transition-delta)
        if write and (force or active or previous!=boot):
            conn.execute('UPDATE quota_clock SET boot=?,mono=?,logical=?,hold=?,transition=? WHERE id=1',(boot,mono,logical,hold,transition))
        return logical,hold,transition

    def _open_reservation(self) -> tuple[sqlite3.Connection,bool]:
        self._check_files()
        present=self._marker_present()
        if present:
            if not self.path.is_file():
                raise RouterError('Database quota SMS inizializzato mancante: invio bloccato')
            return self._connect(),False
        if self.path.is_file():
            # Migration from 0.3.0: validate existing schema, never discard records.
            conn=self._connect()
            try:
                conn.execute('BEGIN IMMEDIATE');version=self._validate(conn,legacy=True)
                self._observe(conn,version)
                # Commit validated legacy data first. If process dies before
                # marker publication, reopening the v1 DB is idempotent.
                if version==0:conn.execute('PRAGMA user_version=1')
                self._commit(conn);self._write_marker()
            except BaseException:conn.close();raise
            return conn,False
        if not self._write_marker():
            raise RouterError('Inizializzazione quota SMS in corso, invio bloccato')
        self._initialized=True
        conn=self._connect('rwc')
        try:
            conn.execute('BEGIN IMMEDIATE');conn.execute(_CREATE);conn.execute('PRAGMA user_version=1')
        except BaseException:conn.close();raise
        return conn,True

    @_serialized
    def _initialize_clock(self) -> None:
        """Migrate or checkpoint after acquiring the write lock; no reservation."""
        try:
            self._check_files()
            marker=self._marker_present()
            if not self.path.is_file():
                if marker:
                    raise RouterError('Database quota SMS inizializzato mancante')
                return
            conn=self._connect('rw')
            try:
                conn.execute('BEGIN IMMEDIATE');version=self._validate(conn,legacy=not marker)
                self._observe(conn,version)
                if not marker:
                    if version==0:conn.execute('PRAGMA user_version=1')
                    self._commit(conn);self._write_marker()
                    conn.execute('BEGIN IMMEDIATE');version=self._validate(conn)
                    self._observe(conn,version)
                boot,_,mono=self._clock_sample()
                self._guard_clock(conn,version,boot,mono)
                self._commit(conn)
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Registro quota SMS non disponibile: invio bloccato') from None

    async def initialize_clock(self) -> None:
        return await asyncio.to_thread(self._initialize_clock)

    @_serialized
    def _clock_state(self) -> tuple[int,int] | None:
        """Read only the remaining wait, never the boot identifier or payload."""
        try:
            self._check_files();marker=self._marker_present()
            if not self.path.is_file():
                if marker:
                    raise RouterError('Database quota SMS inizializzato mancante')
                self._clock_sample()
                return 0,0
            conn=self._connect('rw')
            try:
                conn.execute('PRAGMA query_only=ON')
                conn.execute('BEGIN')
                version=self._validate(conn,legacy=not marker)
                self._observe(conn,version)
                boot,_,mono=self._clock_sample()
                if version<5:
                    # Startup migration publishes the authoritative state.
                    return None
                _,hold,transition=self._guard_clock(conn,version,boot,mono,write=False)
                return math.ceil(hold),math.ceil(transition)
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Registro quota SMS non disponibile') from None

    def _clock_hold_seconds(self) -> int | None:
        state=self._clock_state()
        return state[0] if state is not None else None

    async def quota_clock_state(self) -> tuple[int,int]:
        self._limits()
        state=await asyncio.to_thread(self._clock_state)
        if state is None:
            await self.initialize_clock()
            state=await asyncio.to_thread(self._clock_state)
        if state is None:
            raise RouterError('Registro quota SMS non disponibile')
        return state

    async def clock_hold_seconds(self) -> int:
        hold,_=await self.quota_clock_state()
        return hold

    def _limits(self):
        if not isinstance(self.profile,str) or self.profile not in QUOTA_PROFILES:
            raise RouterError('Profilo quota SMS non valido: invio bloccato')
        return QUOTA_PROFILES[self.profile]

    @_serialized
    def _reserve(self, expected: tuple[int | None, str] | None = None) -> int:
        self._limits()
        try:
            conn,fresh=self._open_reservation()
            try:
                if not fresh:conn.execute('BEGIN IMMEDIATE')
                version=self._validate(conn)
                if not fresh:
                    self._observe(conn,version)
                try:
                    boot,now,mono=self._clock_sample()
                except (RouterError,OSError):
                    if fresh:self._commit(conn)
                    raise
                logical,hold,transition=self._guard_clock(conn,version,boot,mono,fresh=fresh,force=True)
                try:
                    if hold:
                        raise SendPreflightError(f'Orologio quota SMS: attesa prudenziale ancora in corso ({math.ceil(hold/60)} min)', 'clock_hold')
                    if expected is not None:
                        row=conn.execute(_LATEST).fetchone()
                        previous=(row[0] if row else None, _outcomes(row)[1])
                        if previous != expected:
                            raise SendPreflightError('Ultimo esito SMS cambiato: riaprire la verifica e controllare il registro', 'previous_changed')
                    day_cutoff=-_round_up(86400-Fraction(logical))
                    stamps=[r[0] for r in conn.execute('SELECT logical FROM quota_time WHERE logical>? ORDER BY logical DESC',(day_cutoff,))]
                    count,stamp=self._read_debt(conn)
                    stamps.extend([stamp]*min(count,30))
                    stamps.sort(reverse=True)
                    hourly,daily=self._limits()
                    if transition:hourly=min(hourly,5)
                    for window,limit,message in ((60,1,'attendere almeno un minuto tra tentativi'),(3600,hourly,'limite orario raggiunto'),(86400,daily,'limite giornaliero raggiunto')):
                        if len(stamps)>=limit and Fraction(logical)-Fraction(stamps[limit-1])<window:
                            wait=math.ceil(Fraction(stamps[limit-1])+window-Fraction(logical))
                            raise SendPreflightError(f'Quota SMS: {message}; attendere {wait} s', 'quota', wait_seconds=wait)
                except SendPreflightError:
                    self._commit(conn)
                    raise
                # Retain unresolved outcomes even after quota expiry, and preserve
                # the latest outcome until the next successful reservation.
                conn.execute("DELETE FROM attempts WHERE id IN (SELECT id FROM quota_time WHERE logical IS NULL OR logical<=?) AND state NOT IN ('reserved','uncertain')",(day_cutoff,))
                conn.execute('DELETE FROM quota_time WHERE id NOT IN (SELECT id FROM attempts)')
                if conn.execute('SELECT COUNT(*) FROM attempts').fetchone()[0]>=1000:
                    raise RouterError('Registro quota SMS non valido: esiti irrisolti')
                cur=conn.execute('INSERT INTO attempts(at,state) VALUES (?,?)',(now,'reserved'))
                ident=int(cur.lastrowid)
                conn.execute('INSERT INTO quota_time VALUES(?,?)',(ident,logical))
                self._commit(conn)
                return ident
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Registro quota SMS non disponibile: invio bloccato') from None

    async def reserve(self, expected: tuple[int | None, str] | None = None) -> int:
        return await asyncio.to_thread(self._reserve, expected)

    @_serialized
    def _settle(self,ident:int,state:str) -> None:
        if state not in _STATES-{'reserved'}:
            raise RouterError('Esito SMS non valido')
        try:
            self._check_files()
            if not self._marker_present() or not self.path.is_file():
                raise RouterError('Registro esito SMS non disponibile')
            conn=self._connect()
            try:
                conn.execute('BEGIN IMMEDIATE');version=self._validate(conn)
                self._observe(conn,version)
                # Settlement records authoritative evidence of an already
                # counted attempt. It must not depend on a working clock.
                # The independent periodic checkpoint ages quota windows.
                row=conn.execute('SELECT state FROM attempts WHERE id=?',(ident,)).fetchone()
                if row is None or row[0] not in ('reserved',state):
                    raise RouterError('Registro esito SMS incoerente')
                if row[0]=='reserved':conn.execute('UPDATE attempts SET state=? WHERE id=?',(state,ident))
                self._commit(conn)
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Esito SMS non registrabile: controllare il registro router, non reinviare') from None

    async def settle(self,ident:int,state:str) -> None:
        await asyncio.to_thread(self._settle,ident,state)

    @_serialized
    def _status(self) -> dict:
        try:
            self._check_files()
            marker=self._marker_present()
            if not self.path.is_file():
                if marker:
                    raise RouterError('Database quota SMS inizializzato mancante')
                row=None
            else:
                # A read-only open cannot roll back a hot journal. Open read-write
                # (never create) and forbid statements that change data.
                conn=self._connect('rw')
                try:
                    conn.execute('PRAGMA query_only=ON')
                    conn.execute('BEGIN')
                    self._observe(conn,self._validate(conn,legacy=not marker))
                    row=conn.execute(_LATEST).fetchone()
                finally:conn.close()
            last,review=_outcomes(row)
            return {'last_outcome':last,'review_outcome':review,'attempt_id':row[0] if row else None,'attempt_unix':row[1] if row else None}
        except (sqlite3.Error,OSError):
            raise RouterError('Registro esito SMS non disponibile') from None

    async def status(self) -> dict:
        return await asyncio.to_thread(self._status)


class DeletionLedger(AttemptBudget):
    """One durable outcome only: generation and bounded counts, never UID or text."""
    _track_integrity=False
    _delete_states=frozenset({'none','uncertain','confirmed','partial','changed','unavailable'})
    _empty={'generation':0,'status':'none','confirmed':0,'uncertain':0,'remaining':0}

    def _read_delete(self,conn):
        if conn.execute('PRAGMA user_version').fetchone()[0]!=1:
            raise RouterError('Registro esito cancellazione non valido')
        columns=[(r[1],r[2],r[3],r[5]) for r in conn.execute('PRAGMA table_info(last_delete)')]
        if columns!=[('generation','INTEGER',1,0),('status','TEXT',1,0),('confirmed','INTEGER',1,0),('uncertain','INTEGER',1,0),('remaining','INTEGER',1,0)]:
            raise RouterError('Schema esito cancellazione non valido')
        rows=conn.execute('SELECT generation,status,confirmed,uncertain,remaining FROM last_delete').fetchall()
        if len(rows)!=1:
            raise RouterError('Registro esito cancellazione non valido')
        r=dict(zip(self._empty,rows[0]))
        if type(r['generation']) is not int or r['generation']<0 or r['status'] not in self._delete_states or any(type(r[k]) is not int or not 0<=r[k]<=10 for k in ('confirmed','uncertain','remaining')) or sum(r[k] for k in ('confirmed','uncertain','remaining'))>10 or r['uncertain']>1:
            raise RouterError('Registro esito cancellazione non valido')
        n,c,u,m=r['generation'],r['confirmed'],r['uncertain'],r['remaining'];state=r['status']
        if (n==0 and r!=self._empty) or (n>0 and (state=='none' or not 1<=c+u+m<=10)) or (state=='uncertain' and u!=1) or (state!='uncertain' and u!=0) or (state=='confirmed' and (not c or m)) or (state=='partial' and (not c or not m)) or (state in ('changed','unavailable') and not m):
            raise RouterError('Contatori esito cancellazione incoerenti')
        return r

    def _delete_status(self):
        try:
            self._check_files()
            marker=self._marker_present()
            if not self.path.is_file():
                if marker:
                    raise RouterError('Registro esito cancellazione mancante')
                return dict(self._empty)
            if not marker:
                raise RouterError('Registro esito cancellazione non inizializzato')
            # Read-write permits SQLite to recover a hot rollback journal.
            conn=self._connect('rw')
            try:return self._read_delete(conn)
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Registro esito cancellazione non disponibile') from None

    async def status(self):return await asyncio.to_thread(self._delete_status)

    def _delete_write(self,expected,outcome,reserve):
        try:
            self._check_files()
            present=self._marker_present()
            if not present:
                if self.path.is_file() or not reserve or expected!=0 or not self._write_marker():
                    raise RouterError('Registro esito cancellazione non valido')
                conn=self._connect('rwc')
                try:
                    conn.execute('BEGIN IMMEDIATE')
                    conn.execute('CREATE TABLE last_delete (generation INTEGER NOT NULL,status TEXT NOT NULL,confirmed INTEGER NOT NULL,uncertain INTEGER NOT NULL,remaining INTEGER NOT NULL)')
                    conn.execute("INSERT INTO last_delete VALUES(0,'none',0,0,0)")
                    conn.execute('PRAGMA user_version=1');conn.commit()
                finally:conn.close()
            if not self.path.is_file():
                raise RouterError('Registro esito cancellazione mancante')
            conn=self._connect()
            try:
                conn.execute('BEGIN IMMEDIATE');r=self._read_delete(conn)
                if r['generation']!=expected:
                    raise RouterError('Esito precedente cambiato: riaprire il registro')
                generation=expected+int(reserve)
                if not reserve and (sum(r[k] for k in ('confirmed','uncertain','remaining'))!=sum(outcome[k] for k in ('confirmed','uncertain','remaining')) or outcome['confirmed']<r['confirmed']):
                    raise RouterError('Contatori esito cancellazione incoerenti')
                conn.execute('UPDATE last_delete SET generation=?,status=?,confirmed=?,uncertain=?,remaining=?',(generation,outcome['status'],outcome['confirmed'],outcome['uncertain'],outcome['remaining']))
                if self._read_delete(conn)!={"generation":generation,**outcome}:
                    raise RouterError("Esito cancellazione incoerente")
                conn.commit();return generation
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Esito cancellazione non registrabile') from None

    async def reserve(self,expected,outcome):return await asyncio.to_thread(self._delete_write,expected,outcome,True)
    async def record(self,generation,outcome):return await asyncio.to_thread(self._delete_write,generation,outcome,False)
