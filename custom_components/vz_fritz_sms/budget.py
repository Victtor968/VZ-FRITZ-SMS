"""Installation-wide, fail-closed durable quota, no recipient or message data.

Recovery: the only automatic repair is SQLite's own rollback of a hot journal
beside an existing database. Nothing here recreates, truncates or resets a ledger.

Manual procedure when sending or status stays blocked:
1. Stop Home Assistant. Copy the database, its "-journal" file (if any) and the
   ".initialized" marker together; never delete or rename any of them in place.
2. Check the host clock (NTP). A persistent monotonic guard prevents a wall
   clock jump or host reboot from shortening the quota. It holds sends for 24
   monotonic hours after a discontinuity or migration of any preexisting v1/v2 ledger;
   host reboot or monotonic regression restarts the hold; wall correction
   on the same monotonic boot preserves its deadline. Do not edit rows or clock metadata.
   After a complete elapsed hold, the earlier attempt epoch is considered
   expired for quota only; last outcome is preserved until the next attempt.
   This also recovers a journal dated in the future after a clock correction.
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
QUOTA_PROFILES = {"prudente": (5, 20), "domotica": (12, 30)}
_CREATE = "CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))"
# One statement, one snapshot: the latest row and whether any retained row is still unresolved.
_LATEST = "SELECT id,at,state,EXISTS(SELECT 1 FROM attempts WHERE state IN ('reserved','uncertain')) FROM attempts ORDER BY id DESC LIMIT 1"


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
        self._schema_v3=False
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
        guard=self._read_clock_guard(conn) if version>=2 else None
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
        snapshot=self._snapshot(conn,conn.execute('PRAGMA user_version').fetchone()[0])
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
            if mode!='ro':conn.execute('PRAGMA synchronous=FULL')
        except BaseException:
            conn.close()
            raise
        return conn

    def _validate(self,conn: sqlite3.Connection,*,legacy: bool=False) -> int:
        version=conn.execute('PRAGMA user_version').fetchone()[0]
        if version not in ((0,1,2,3) if legacy else (1,2,3)):
            raise RouterError('Versione quota SMS non valida')
        columns=[(r[1],r[2],r[3],r[5]) for r in conn.execute('PRAGMA table_info(attempts)')]
        if columns!=[('id','INTEGER',0,1),('at','REAL',1,0),('state','TEXT',1,0)]:
            raise RouterError('Schema quota SMS non valido')
        schema=conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='attempts'").fetchone()
        if not schema or "CHECK(state IN ('reserved','not_started','uncertain','router_accepted'))" not in schema[0]:
            raise RouterError('Vincoli quota SMS non validi')
        count=conn.execute('SELECT COUNT(*) FROM attempts').fetchone()[0]
        if count>1000:
            raise RouterError('Registro quota SMS non valido')
        for ident,at,state in conn.execute('SELECT id,at,state FROM attempts'):
            if type(ident) is not int or ident<=0 or type(at) not in (int,float) or not math.isfinite(at) or at<0 or state not in _STATES:
                raise RouterError('Dati quota SMS non validi')
        if self._schema_v3 and version<3:
            raise RouterError('Versione quota SMS non valida')
        if version>=2:
            self._read_clock_guard(conn)
        if version==3:
            self._schema_v3=True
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

    def _guard_clock(self,conn,version,now,mono,*,fresh=False):
        # Clock identity is local metadata, never returned or logged.
        boot=self._trusted_boot()
        if version<3:
            # Historical ledgers have an unknown daily window, even if empty.
            cutoff=conn.execute('SELECT COALESCE(MAX(id),0) FROM attempts').fetchone()[0]
            hold=0 if fresh else mono+_CLOCK_HOLD
            if version<2:
                conn.execute(_CLOCK_CREATE)
            else:
                conn.execute('DELETE FROM clock_guard')
            conn.execute('INSERT INTO clock_guard VALUES(1,?,?,?,?,?)',(boot,now,mono,hold,cutoff))
            conn.execute('PRAGMA user_version=3')
            if hold:
                self._commit(conn)
                self._schema_v3=True
                raise SendPreflightError('Orologio quota SMS: attendere 24 ore prudenziali dopo la migrazione (1440 min)', 'clock_hold')
            return now,cutoff
        previous_boot,wall0,mono0,hold,cutoff=self._read_clock_guard(conn)
        jump=abs((now-wall0)-(mono-mono0))>10
        if previous_boot==boot and mono>=mono0 and hold and jump:
            # All attempts before this hold are already covered by its cutoff.
            # Re-anchor wall time without changing the monotonic deadline.
            conn.execute('UPDATE clock_guard SET wall=?,mono=?,not_before=? WHERE id=1',
                         (now,mono,hold if mono<hold else 0))
            if mono<hold:
                self._commit(conn)
                raise SendPreflightError(f'Orologio quota SMS: attesa prudenziale ancora in corso ({math.ceil((hold-mono)/60)} min)', 'clock_hold')
            return now,cutoff
        if previous_boot!=boot or mono<mono0 or jump:
            # Record the new reference and a durable hold before denying the
            # attempt. A new boot or monotonic regression restarts the hold. Restarting HA
            # (or the host) cannot clear it.
            cutoff=conn.execute('SELECT COALESCE(MAX(id),0) FROM attempts').fetchone()[0]
            conn.execute('UPDATE clock_guard SET boot=?,wall=?,mono=?,not_before=?,cutoff=? WHERE id=1',(boot,now,mono,mono+_CLOCK_HOLD,cutoff))
            self._commit(conn)
            raise SendPreflightError('Variazione orologio o riavvio rilevato: invio bloccato per 24 ore prudenziali (1440 min)', 'clock_hold')
        if hold and mono<hold:
            raise SendPreflightError(f'Orologio quota SMS: attesa prudenziale ancora in corso ({math.ceil((hold-mono)/60)} min)', 'clock_hold')
        if hold:
            conn.execute('UPDATE clock_guard SET not_before=0 WHERE id=1')
        # Use the same monotonic reference throughout the boot. Small allowed
        # wall-clock corrections cannot artificially shorten the quota window.
        return wall0+(mono-mono0),cutoff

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
        """Prime the hold at HA startup without reserving or pruning attempts."""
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
                now=self._clock();mono=self._monotonic()
                if not math.isfinite(now) or not math.isfinite(mono) or now<0 or mono<0:
                    raise RouterError('Orologio quota SMS non valido')
                self._guard_clock(conn,version,now,mono)
                self._commit(conn)
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Registro quota SMS non disponibile: invio bloccato') from None

    async def initialize_clock(self) -> None:
        return await asyncio.to_thread(self._initialize_clock)

    @_serialized
    def _clock_hold_seconds(self) -> int:
        """Read only the remaining wait, never the boot identifier or payload."""
        try:
            self._check_files();marker=self._marker_present()
            if not self.path.is_file():
                if marker:
                    raise RouterError('Database quota SMS inizializzato mancante')
                return 0
            conn=self._connect('rw')
            try:
                conn.execute('PRAGMA query_only=ON')
                conn.execute('BEGIN')
                version=self._validate(conn,legacy=not marker)
                self._observe(conn,version)
                if version<3:
                    return _CLOCK_HOLD
                now=self._clock();mono=self._monotonic();boot=self._trusted_boot()
                if not math.isfinite(now) or not math.isfinite(mono) or now<0 or mono<0:
                    raise RouterError('Orologio quota SMS non valido')
                previous_boot,wall0,mono0,hold,_=self._read_clock_guard(conn)
                if previous_boot!=boot or mono<mono0 or abs((now-wall0)-(mono-mono0))>10:
                    return _CLOCK_HOLD
                return max(0,math.ceil(hold-mono))
            finally:conn.close()
        except (sqlite3.Error,OSError):
            raise RouterError('Registro quota SMS non disponibile') from None

    async def clock_hold_seconds(self) -> int:
        self._limits()
        # A visible full hold can mean a new discontinuity rather than an
        # existing timer. Latch it durably before telling the UI to wait.
        hold=await asyncio.to_thread(self._clock_hold_seconds)
        if hold==_CLOCK_HOLD:
            try:
                await self.initialize_clock()
            except SendPreflightError:
                pass  # The guard committed the new hold, or it is still active.
            hold=await asyncio.to_thread(self._clock_hold_seconds)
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
                now=self._clock();mono=self._monotonic()
                if not math.isfinite(now) or not math.isfinite(mono) or now<0 or mono<0:
                    if fresh:self._commit(conn)
                    raise RouterError('Orologio quota SMS non valido')
                try:
                    now,cutoff=self._guard_clock(conn,version,now,mono,fresh=fresh)
                except (RouterError,OSError):
                    if fresh:self._commit(conn)
                    raise
                if expected is not None:
                    row=conn.execute(_LATEST).fetchone()
                    previous=(row[0] if row else None, _outcomes(row)[1])
                    if previous != expected:
                        if fresh:self._commit(conn)
                        raise SendPreflightError('Ultimo esito SMS cambiato: riaprire la verifica e controllare il registro', 'previous_changed')
                latest=conn.execute('SELECT MAX(at) FROM attempts WHERE id>?',(cutoff,)).fetchone()[0]
                if latest is not None and (now<latest or now-latest<60):
                    raise SendPreflightError(f'Quota SMS: attendere almeno un minuto tra tentativi ({math.ceil(latest+60-now)} s residui)', 'quota', wait_seconds=math.ceil(latest+60-now))
                hourly, daily=self._limits()
                if conn.execute('SELECT COUNT(*) FROM attempts WHERE id>? AND at > ?', (cutoff,now-3600,)).fetchone()[0]>=hourly:
                    at=conn.execute('SELECT at FROM attempts WHERE id>? ORDER BY at DESC LIMIT 1 OFFSET ?', (cutoff,hourly-1)).fetchone()[0]
                    raise SendPreflightError(f'Quota SMS: limite orario raggiunto; attendere {math.ceil((at+3600-now)/60)} min', 'quota', wait_seconds=math.ceil(at+3600-now))
                if conn.execute('SELECT COUNT(*) FROM attempts WHERE id>? AND at > ?', (cutoff,now-86400,)).fetchone()[0]>=daily:
                    at=conn.execute('SELECT at FROM attempts WHERE id>? ORDER BY at DESC LIMIT 1 OFFSET ?', (cutoff,daily-1)).fetchone()[0]
                    raise SendPreflightError(f'Quota SMS: limite giornaliero raggiunto; attendere {math.ceil((at+86400-now)/60)} min', 'quota', wait_seconds=math.ceil(at+86400-now))
                # Preserve most recent old reservation conservatively during pruning.
                conn.execute("DELETE FROM attempts WHERE (id <= ? OR at <= ?) AND (state!='reserved' OR id<>(SELECT MAX(id) FROM attempts))",(cutoff,now-86400))
                cur=conn.execute('INSERT INTO attempts(at,state) VALUES (?,?)',(now,'reserved')); ident=int(cur.lastrowid);self._commit(conn);self._schema_v3=True;return ident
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
                conn.execute('BEGIN IMMEDIATE');self._observe(conn,self._validate(conn))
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
