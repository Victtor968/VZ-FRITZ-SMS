"""Local FRITZ!Box SMS client. Protocol reference: pyfritzsms 0.1.4 (Apache-2.0).
Session authentication follows AVM's published version=2 challenge specification.
Selective deletion is experimental; never bulk delete, retry, or log payloads.
"""
from __future__ import annotations
import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import re
import unicodedata
from xml.etree import ElementTree as ET
from typing import Literal
import aiohttp
import pyotp

_LOGGER = logging.getLogger(__name__)


class RouterError(RuntimeError):
    """Safe user-facing error; no remote response or secrets."""

class RouterBlockTimeError(RouterError):
    """The router requested an authentication pause."""

    def __init__(self, message, block_time):
        super().__init__(message)
        # The deadline permits only a fresh unauthenticated challenge check,
        # never credentials until the router explicitly reports BlockTime 0.
        self.seconds = min(int(block_time), 3600) if re.fullmatch(r"[1-9][0-9]{0,9}", block_time) else 900


class RouterLoginBlockedError(RouterBlockTimeError):
    """A credential POST returned zero SID and an explicit positive BlockTime."""


class RouterLoginConfirmationRequired(RouterError):
    """Automatic login suspended after an explicit blocked credential POST."""


class JournalCapacityError(RouterError):
    """The journal is larger than the managed size: no partial snapshot is ever used."""


def _block_time(tree, *, missing):
    """Only one plain direct BlockTime is a verified value."""
    if tree.tag != "SessionInfo":
        return ""
    fields = [element for element in tree.iter()
              if element.tag.rsplit("}", 1)[-1] == "BlockTime"]
    if not fields:
        return missing
    if len(fields) != 1 or fields[0] not in tree.findall("BlockTime") or len(fields[0]) or fields[0].attrib:
        return ""
    return fields[0].text or ""


class RouterUnavailableError(RouterError):
    """Transport failure: no usable response, distinct from a malformed one."""


# Fixed local categories for translated diagnostics, never remote or user data.
PreflightReason = Literal['other', 'connection', 'journal_full', 'journal_unavailable',
                          'journal_unreadable', 'clock_hold', 'quota', 'quota_store', 'previous_changed', 'session_margin', 'session_margin_reserved', 'reply_changed', 'block_time', 'login_confirmation_required']
PREFLIGHT_REASONS = frozenset({'other', 'connection', 'journal_full', 'journal_unavailable', 'journal_unreadable',
                               'clock_hold', 'quota', 'quota_store', 'previous_changed', 'session_margin', 'session_margin_reserved', 'reply_changed', 'block_time', 'login_confirmation_required'})


class SendPreflightError(RouterError):
    """Safe diagnostic before any SMS mutation."""

    def __init__(self, message: str, reason: PreflightReason = 'other', *, wait_seconds: int | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.wait_seconds = wait_seconds if type(wait_seconds) is int and 0 < wait_seconds <= 86400 else None


# Conservative LAB threshold, not a firmware capacity guarantee.
JOURNAL_THRESHOLD = 100
REQUEST_TIMEOUT = 15
POLL_READ_TIMEOUT = 30
POLL_LOGOUT_TIMEOUT = 15
# Six requests from apply through confirmed, allowing timeout rounding and slack.
SEND_MARGIN = 6 * (REQUEST_TIMEOUT + 1) + 4
DELETE_MARGIN = 2 * (REQUEST_TIMEOUT + 1) + 4  # delete and readback


async def _permit(guard, authorize=None, *, margin=0):
    """Refresh actor first, then check runtime synchronously. WS returns seconds left."""
    remaining = await authorize() if authorize is not None else None
    guard()
    if remaining is not None and remaining <= margin:
        raise SendPreflightError("Tempo insufficiente: aggiorna il registro e riconferma", "session_margin")


class RouterAuthError(RouterError):
    """Authentication denied; reconfiguration is required."""

class SendUncertain(RouterError):
    """Request may have been accepted: never retry automatically."""

class SendUncertainAuth(SendUncertain):
    """Operation uncertain and credentials or TOTP rejected."""

LOCAL = tuple(ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
SID = re.compile(r'[0-9a-fA-F]{16}\Z')
ALLOWED_FIELDS = frozenset({'id','uid','messageId','date','time','timestamp','sender','recipient','receiver','number','phoneNumber','name','message','text','body','content','direction','type','status','read','unread','incoming','outgoing','sent','received','from','to','isRead','isIncoming','isOutgoing'})

def validate_host(host: str) -> str:
    if not isinstance(host,str):
        raise RouterError("Indirizzo IPv4 locale richiesto")
    try:
        address = ipaddress.IPv4Address(host)
    except (ValueError,TypeError) as err:
        raise RouterError('Indirizzo IPv4 locale richiesto') from None
    if not any(address in net for net in LOCAL):
        raise RouterError('Indirizzo IPv4 locale richiesto')
    return str(address)

def validate_pin(pin: str) -> bytes:
    if not isinstance(pin,str):
        raise RouterError("Impronta SHA-256 non valida")
    cleaned = pin.replace(':','').replace(' ','')
    if not re.fullmatch(r'[0-9a-fA-F]{64}',cleaned):
        raise RouterError('Impronta SHA-256 non valida')
    return bytes.fromhex(cleaned)

def validate_target(target: str) -> str:
    if not isinstance(target,str) or not re.fullmatch(r'\+[1-9][0-9]{7,14}',target):
        raise RouterError('Numero internazionale completo richiesto')
    return target

def validate_credentials(username,password,secret):
    if not isinstance(username,str) or not username.strip() or len(username)>256 or not isinstance(password,str) or not password or len(password)>1024:
        raise RouterAuthError('Credenziali router non valide')
    if not isinstance(secret,str):
        raise RouterAuthError('Segreto TOTP non valido')
    secret=secret.replace(' ','').upper()
    try:
        if not re.fullmatch(r'[A-Z2-7]{16,128}',secret):
            raise ValueError
        base64.b32decode(secret+'='*((-len(secret))%8))
    except (ValueError,TypeError):raise RouterAuthError('Segreto TOTP non valido') from None
    return secret


def unique_fields(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs):
        raise ValueError('duplicate JSON key')
    return result

def validate_message(message: str) -> None:
    if not isinstance(message,str) or not message.strip() or len(message)>70:
        raise RouterError('SMS vuoto o superiore a 70 caratteri')
    if any(ord(c)>0xffff or unicodedata.category(c) in {'Cs','So','Cf'} or (unicodedata.category(c)=='Cc' and c not in '\n\r') or c in '\ufe0e\ufe0f' for c in message):
        raise RouterError('SMS contiene caratteri non supportati')
    # Accepted characters are BMP non-surrogates: each consumes one UTF-16 unit.
    # The length check above therefore also bounds UTF-16 to 70 units.

def parse_sid(sid: object) -> str:
    if not isinstance(sid,str) or not SID.fullmatch(sid) or sid=='0000000000000000':
        raise RouterError('Sessione router non valida')
    return sid

def challenge_response(challenge: str, password: str) -> str:
    try:
        version, rounds1, salt1, rounds2, salt2 = challenge.split('$')
        if version!='2' or not all(1 <= int(r) <= 1_000_000 for r in (rounds1,rounds2)) or not all(re.fullmatch(r'[0-9a-fA-F]{2,128}',s) and len(s)%2==0 for s in (salt1,salt2)):
            raise ValueError
        h1=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt1),int(rounds1))
        h2=hashlib.pbkdf2_hmac('sha256',h1,bytes.fromhex(salt2),int(rounds2))
        return salt2+'$'+h2.hex()
    except (ValueError,TypeError,AttributeError):
        raise RouterError('Challenge PBKDF2 non valido; nessun fallback MD5') from None

def journal_fields(messages: object, *, full_snapshot=False) -> list[dict]:
    if not isinstance(messages,list):
        raise RouterError('Formato registro SMS non riconosciuto')
    if len(messages)>JOURNAL_THRESHOLD:
        raise JournalCapacityError('Registro SMS oltre la capacità gestita: usare l’interfaccia nativa FRITZ!Box')
    result=[]
    for msg in messages:
        if not isinstance(msg,dict):
            raise RouterError('Formato messaggio router non riconosciuto')
        item={}
        for k,v in msg.items():
            if k not in ALLOWED_FIELDS:
                continue
            if type(v) not in (str,int,bool,type(None)) or (isinstance(v,str) and len(v)>1000):
                raise RouterError('Formato messaggio router non riconosciuto')
            item[k]=v
        texts=[item[k] for k in ('message','text','body','content') if k in item]
        if not texts or any(not isinstance(v,str) for v in texts) or len(set(texts)) != 1:
            raise RouterError('Formato testo messaggio non riconosciuto')
        if 'direction' in item and item['direction'] not in ('incoming','outgoing'):
            raise RouterError('Direzione messaggio non riconosciuta')
        evidence=set(); negative=set()
        for k,d in (('incoming','incoming'),('isIncoming','incoming'),('outgoing','outgoing'),('isOutgoing','outgoing')):
            if k in item:
                if type(item[k]) is not bool:
                    raise RouterError('Direzione messaggio non riconosciuta')
                if item[k]: evidence.add(d)
                else: negative.add(d)
        if 'direction' in item: evidence.add(item['direction'])
        # FRITZ!Box 6850 LTE: read-only firmware evidence 2026-12-31,
        # matched 99 received (status 6, sender) and one known sent test
        # (status 0, receiver) against the native UI. Restrict this mapping
        # to the observed schema; other numeric values remain unverifiable.
        observed_schema=(type(item.get('uid')) is int and isinstance(item.get('date'),str)
                         and isinstance(item.get('text'),str) and type(item.get('status')) is int)
        if 'receiver' in item and not isinstance(item['receiver'],str):
            raise RouterError('Formato destinatario non riconosciuto')
        # Do not let an alias expand numeric firmware inference beyond the
        # physically verified sender/receiver schema.
        if observed_schema:
            if item['status']==6 and isinstance(item.get('sender'),str) and item['sender'] and 'receiver' not in item:
                evidence.add('incoming')
            elif item['status']==0 and isinstance(item.get('receiver'),str) and item['receiver'] and 'sender' not in item:
                evidence.add('outgoing')
        if len(evidence)>1 or evidence.intersection(negative):
            raise RouterError('Direzione messaggio contraddittoria')
        for aliases in (('sender','from'),('recipient','receiver','to')):
            values=[item[k] for k in aliases if k in item and item[k] not in ('',None)]
            if any(not isinstance(v,str) for v in values) or len(set(values))>1:
                raise RouterError('Mittente o destinatario contraddittorio')
        item['direction']=next(iter(evidence),'unknown')
        if item['direction']=='incoming' and item.get('sender') in (None, '') and item.get('from'):
            item['sender']=item['from']
        if full_snapshot:
            # Include every raw field and the original direction, even fields not
            # allowed in the UI. Retain only the digest in this ephemeral flow.
            try:
                item['_snapshot_digest']=hashlib.sha256(json.dumps(msg,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
            except (TypeError,ValueError,RecursionError):
                raise RouterError('Formato registro non verificabile') from None
        result.append(item)
    return result


MAX_DELETE_BATCH = 10

def deletion_index(messages: list[dict]) -> dict[int,str]:
    """Conservative whole-journal fingerprint, memory only; never expose or persist."""
    if not isinstance(messages,list) or len(messages)>JOURNAL_THRESHOLD:
        raise RouterError("Registro non verificabile per cancellazione")
    result={}
    for item in messages:
        uid=item.get('uid') if isinstance(item,dict) else None
        if type(uid) is not int or not 1<=uid<=2147483647 or uid in result:
            raise RouterError("Identificativo messaggio non verificabile")
        for alias in ('id','messageId'):
            if alias in item and (type(item[alias]) is not int or item[alias]!=uid):
                raise RouterError("Identificativo messaggio contraddittorio")
        if not isinstance(item.get('date'),str) or not item['date'] or not isinstance(item.get('text'),str) or type(item.get('status')) is not int:
            raise RouterError("Schema registro non verificabile per cancellazione")
        digest=item.get('_snapshot_digest')
        if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):
            raise RouterError('Impronta integrale del messaggio mancante')
        result[uid]=digest
    return result

def deletion_selection(messages: list[dict], uids: list[int]) -> dict[int,str]:
    index=deletion_index(messages)
    if not isinstance(uids,list) or not 1<=len(uids)<=MAX_DELETE_BATCH or any(type(i) is not int or i not in index for i in uids) or len(set(uids))!=len(uids):
        raise RouterError("Selezione cancellazione non valida")
    selected=set(uids)
    for entry in messages:
        if entry['uid'] in selected and entry.get('direction') not in ('incoming','outgoing'):
            raise RouterError("Direzione non verificata: messaggio non cancellabile")
    return index


async def _finish_locked(awaitable):
    """Drain a durable operation despite repeated caller cancellation.

    Never use this for sending HTTP commands: only for reservation and cleanup.
    Returning the task and cancellation separately preserves both its outcome
    and cancellation semantics, while the caller continues to own the lock.
    """
    task = asyncio.create_task(awaitable)
    interrupted = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as err:
            interrupted = err
        except Exception:
            # The completed task's exception is retrieved by its owner below.
            break
    return task, interrupted

class RouterIOLock(asyncio.Lock):
    """Expose queued foreground requests without inspecting asyncio internals."""

    def __init__(self):
        super().__init__()
        self.pending = 0

    async def acquire(self):
        self.pending += 1
        try:
            return await super().acquire()
        finally:
            self.pending -= 1


class _PollYield(Exception):
    """Foreground I/O is waiting; end the observation without backoff."""


class RouterClient:
    def __init__(self, base: str, pin: bytes, username: str, password: str, secret: str, session: aiohttp.ClientSession, *, lock: asyncio.Lock | None = None):
        self.base=base.rstrip('/')
        if not self.base.startswith('https://') or len(pin)!=32:
            raise RouterError('HTTPS con certificato verificato richiesto')
        self.fingerprint=aiohttp.Fingerprint(pin)
        self.username=username
        self.password=password
        self.otp=pyotp.TOTP(validate_credentials(username,password,secret))
        self.session=session
        self._sid=None
        self.on_block_time = lambda seconds: None
        self.on_block_clear = lambda: None
        self.on_login_blocked = lambda: None
        self.before_login = lambda: None
        self._lock=lock if lock is not None else RouterIOLock()

    async def _request(self, method: str, name: str, *, data=None, params=None, xml=False):
        try:
            async with self.session.request(method,self.base+'/'+name,data=data,params=params,ssl=self.fingerprint,allow_redirects=False,timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)) as resp:
                if resp.status!=200:
                    raise RouterUnavailableError('Risposta router non disponibile')
                raw=await resp.content.read(262145)
                if len(raw)>262144 or not resp.content.at_eof():
                    # read(n) may return before EOF; do not assume one chunk is full body.
                    buf=bytearray(raw)
                    async for chunk in resp.content.iter_chunked(8192):
                        buf.extend(chunk)
                        if len(buf)>262144:
                            raise RouterError('Risposta router troppo grande')
                    raw=bytes(buf)
                if len(raw)>262144:
                    raise RouterError('Risposta router troppo grande')
                if xml:
                    decoded=raw.decode('utf-8-sig')
                    if '\x00' in decoded or '<!DOCTYPE' in decoded.upper() or '<!ENTITY' in decoded.upper():
                        raise RouterError('Risposta XML non valida')
                    return ET.fromstring(decoded)
                result=json.loads(raw,object_pairs_hook=unique_fields)
                if not isinstance(result,dict):
                    raise RouterError('Risposta JSON non valida')
                if 'sid' in result:
                    self._sid=parse_sid(result['sid'])
                return result
        except (aiohttp.ClientError,asyncio.TimeoutError):
            raise RouterUnavailableError('Errore di rete o certificato router') from None
        except (ValueError,ET.ParseError,UnicodeError,RecursionError):
            raise RouterError('Risposta router non interpretabile') from None

    def _raise_block_time(self, message, value):
        error = RouterBlockTimeError(message, value)
        self.on_block_time(error.seconds)
        raise error

    async def _login(self,guard=lambda:None,authorize=None,*,after_challenge=lambda:None):
        await _permit(guard, authorize)
        self._sid=None
        self.before_login()
        tree=await self._request('GET','login_sid.lua',params={'version':'2'},xml=True)
        block_time = _block_time(tree, missing='')
        if block_time != '0':
            self._raise_block_time('Router temporaneamente blocca gli accessi', block_time)
        after_challenge()
        challenges = list(tree.iter('Challenge'))
        if len(challenges) != 1 or challenges[0] not in tree.findall('Challenge') or len(challenges[0]):
            raise RouterError('Challenge PBKDF2 non valido; nessun fallback MD5')
        challenge=tree.findtext('Challenge','')
        response=await asyncio.to_thread(challenge_response,challenge,self.password)
        await _permit(guard, authorize)
        self.on_block_clear()
        tree=await self._request('POST','login_sid.lua',data={'version':'2','username':self.username,'response':response},xml=True)
        sid = tree.findtext('SID')
        block_time = _block_time(tree, missing='0')
        if block_time != '0':
            if (sid == '0000000000000000' and re.fullmatch(r"[1-9][0-9]{0,9}", block_time)
                    and len(tree.findall('SID')) == 1
                    and sum(element.tag.rsplit('}', 1)[-1] == 'SID' for element in tree.iter()) == 1 and not len(tree.find('SID'))
                    and not tree.find('SID').attrib):
                error = RouterLoginBlockedError('Accesso non confermato con pausa di autenticazione', block_time)
                self.on_block_time(error.seconds)
                self.on_login_blocked()
                raise error
            self._raise_block_time('Risposta di accesso non verificabile', block_time)
        if tree.tag != 'SessionInfo' or len(tree.findall('SID')) != 1:
            raise RouterError('Risposta di accesso non verificabile')
        if sid == '0000000000000000':
            raise RouterAuthError('Accesso router negato')
        self._sid = parse_sid(sid)

    async def _logout(self):
        sid,self._sid=self._sid,None
        if sid:
            try:
                await self._request('GET','login_sid.lua',params={'sid':sid,'logout':'1'},xml=True)
            except RouterError:
                pass
        self._sid=None

    async def _logout_locked(self):
        task, interrupted=await _finish_locked(self._logout())
        task.result()
        if interrupted is not None:
            raise interrupted

    async def _post(self,name,params):
        return await self._request('POST',name,data={'sid':parse_sid(self._sid),**params})

    async def _otp_info(self,guard=lambda:None,authorize=None):
        await _permit(guard, authorize)
        reply=await self._post('twofactor.lua',{'tfa_googleauth_info':'','no_sidrenew':''})
        info=reply.get('googleauth')
        if not isinstance(info,dict) or type(info.get('isConfigured')) is not bool:
            raise RouterError('Configurazione secondo fattore non verificabile')
        if not info['isConfigured']:
            raise RouterAuthError('Secondo fattore non configurato')
        return info

    async def check(self,*,on_auth_error=lambda:None,before_login=lambda:None):
        async with self._lock:
            before_login()
            try:
                await self._login(guard=before_login)
                await self._otp_info(guard=before_login)
            except RouterAuthError:
                on_auth_error()
                raise
            finally:
                await self._logout_locked()

    async def read_journal(self, *, guard=lambda:None, on_auth_error=lambda:None, full_snapshot=False, authorize=None):
        async with self._lock:
            guard()
            oversize=None
            try:
                await self._login(guard, authorize)
                await self._otp_info(guard, authorize)
                await _permit(guard, authorize)
                reply=await self._post('data.lua',{'page':'smsList'})
                try:
                    msgs=journal_fields(reply['data']['smsListData']['messages'],full_snapshot=full_snapshot)
                    guard()
                except (KeyError,TypeError):
                    raise RouterError('Registro SMS non disponibile') from None
                except JournalCapacityError as err:
                    oversize,msgs=err,[]
            except RouterAuthError:
                # Revoke the current generation before cancellation can hide
                # the authentication failure during logout.
                on_auth_error()
                raise
            finally:
                await self._logout_locked()
            await _permit(guard, authorize)  # A configuration can be revoked while logout awaits network.
            # Even the size is journal metadata: report it only to a still-authorized actor.
            if oversize is not None:
                raise oversize
            return msgs

    def _io_queued(self):
        if isinstance(self._lock, RouterIOLock):
            return bool(self._lock.pending)
        # Compatibility with an explicitly supplied standard asyncio.Lock.
        waiters = getattr(self._lock, "_waiters", ())
        return any(not waiter.cancelled() for waiter in (waiters or ()))

    async def _poll_logout(self):
        try:
            async with asyncio.timeout(POLL_LOGOUT_TIMEOUT):
                await self._logout()
        except TimeoutError:
            return False
        return True

    async def poll_journal(self, *, guard, on_auth_error):
        """Skip queued I/O; 45s maximum (30s read + 15s protected logout)."""
        if self._lock.locked() or self._io_queued():
            return None

        def poll_guard():
            guard()
            if self._io_queued():
                raise _PollYield
        async with self._lock:
            try:
                async with asyncio.timeout(POLL_READ_TIMEOUT):
                    await self._login(poll_guard, after_challenge=poll_guard)
                    await self._otp_info(poll_guard)
                    poll_guard()
                    reply=await self._post('data.lua',{'page':'smsList'})
                    poll_guard()
                    try:
                        messages=journal_fields(reply['data']['smsListData']['messages'])
                    except (KeyError,TypeError):
                        raise RouterError('Registro SMS non disponibile') from None
            except _PollYield:
                return None
            except RouterAuthError:
                on_auth_error()
                raise
            finally:
                task, interrupted = await _finish_locked(self._poll_logout())
                cleanup_complete = task.result()
                if interrupted is not None:
                    raise interrupted
            if not cleanup_complete:
                raise TimeoutError
            guard()
            return messages

    async def _delete_journal_index(self,guard,authorize=None):
        await _permit(guard, authorize)
        reply=await self._post('data.lua',{'page':'smsList'})
        try:
            messages=journal_fields(reply['data']['smsListData']['messages'],full_snapshot=True)
        except (KeyError,TypeError):
            raise RouterError("Registro non verificabile per cancellazione") from None
        guard()
        return deletion_index(messages)

    async def delete_selected(self,messages,uids,*,guard,ledger,expected_generation,expected_status=None,on_auth_error=lambda:None,authorize=None,authorize_readback=None):
        """One checked mutation per UID. No atomic router compare-and-delete is known."""
        expected=deletion_selection(messages,uids)
        confirmed=0
        generation=None
        reservation_started=False
        # All local requests are serialized including durable outcome updates.
        async with self._lock:
            in_flight=False
            def result(status,uncertain=0):
                if confirmed and status in ('unavailable', 'changed'):
                    status = 'partial'
                return {"confirmed":confirmed,"uncertain":uncertain,"remaining":len(uids)-confirmed-uncertain,"status":status}
            async def store(awaitable):
                task,interrupted=await _finish_locked(awaitable)
                try: value=task.result()
                except BaseException:
                    if interrupted is not None:
                        raise interrupted from None
                    raise
                if interrupted is not None:
                    raise interrupted
                return value
            try:
                await _permit(guard, authorize, margin=DELETE_MARGIN)
                try:
                    prior=await ledger.status()
                except RouterError:
                    return result('store_unavailable')
                if prior['generation']!=expected_generation or (expected_status is not None and prior!=expected_status):
                    return result('changed')
                await self._login(guard, authorize)
                await self._otp_info(guard, authorize)
                for uid in uids:
                    if await self._delete_journal_index(guard, authorize)!=expected:
                        if generation is not None:await store(ledger.record(generation,result('changed')))
                        return result('changed')
                    guard()
                    # Invalidate every prior confirmation before the first POST.
                    # Record uncertainty durably before each individual mutation.
                    if generation is None:
                        reservation_started=True
                        generation=await store(ledger.reserve(expected_generation,result('uncertain',1)))
                    else:
                        await store(ledger.record(generation,result('uncertain',1)))
                    # The durable write awaited disk; repeat preflight before POST.
                    if await self._delete_journal_index(guard, authorize)!=expected:
                        await store(ledger.record(generation,result('changed')))
                        return result('changed')
                    await _permit(guard, authorize, margin=DELETE_MARGIN)
                    in_flight=True
                    reply=await self._post('data.lua',{'page':'smsList','messageId':uid,'delete':''})
                    data=reply.get('data')
                    if not isinstance(data,dict) or data.get('delete')!='ok':
                        return result('uncertain',1)
                    after=dict(expected);del after[uid]
                    if await self._delete_journal_index(guard, authorize_readback)!=after:
                        return result('uncertain',1)
                    # Save before reporting physical confirmation. A storage error
                    # leaves the earlier uncertain outcome and stops the batch.
                    previous=confirmed
                    confirmed+=1
                    try:await store(ledger.record(generation,result('confirmed' if confirmed==len(uids) else 'partial')))
                    except RouterError:
                        confirmed=previous
                        raise
                    expected=after
                    in_flight=False
                return result('confirmed')
            except asyncio.CancelledError:
                # No mutation was started if the second preflight was interrupted.
                # The durable write may have completed before cancellation; settle
                # only our reservation, while still holding the shared I/O lock.
                if not in_flight and reservation_started:
                    async def settle_cancel():
                        current=await ledger.status()
                        if current['generation']==expected_generation+1 and current['status']=='uncertain':
                            await ledger.record(current['generation'],result('unavailable'))
                    cleanup,interrupted=await _finish_locked(settle_cancel())
                    try:cleanup.result()
                    except (RouterError,asyncio.CancelledError):pass
                raise
            except RouterError as err:
                if isinstance(err,RouterAuthError):on_auth_error()
                if not in_flight and generation is not None:
                    try:await store(ledger.record(generation,result('unavailable')))
                    except RouterError:
                        # Unable to settle the durable provisional result: stay conservative.
                        return result('uncertain',1)
                return result('uncertain' if in_flight else 'unavailable',int(in_flight))
            finally:
                await self._logout_locked()

    async def _send_preflight(self, guard, authorize, expected_reply):
        await _permit(guard, authorize)
        try:
            response = await self._post("data.lua", {"page": "smsList"})
            raw = response["data"]["smsListData"]["messages"]
            if isinstance(raw, list) and len(raw) >= JOURNAL_THRESHOLD:
                raise SendPreflightError("Registro SMS pieno o oltre la soglia prudenziale di 100: invio bloccato", 'journal_full')
            rows = journal_fields(raw, full_snapshot=expected_reply is not None)
            if expected_reply is not None:
                uid, digest = expected_reply
                if deletion_index(rows).get(uid) != digest:
                    raise SendPreflightError("Messaggio di origine cambiato: nessun SMS inviato", "reply_changed")
        except (SendPreflightError, RouterAuthError):
            raise
        except RouterUnavailableError:
            raise SendPreflightError("Registro SMS non disponibile: invio bloccato", 'journal_unavailable') from None
        except (RouterError, KeyError, TypeError):
            raise SendPreflightError("Registro SMS illeggibile: invio bloccato", 'journal_unreadable') from None
        # The local lock cannot prevent inbound traffic between this read and apply.

    async def send_sms(self,target,message,*,reserve,settle,guard=lambda:None,on_auth_error=lambda:None,expected_reply=None,authorize=None):
        """Require a reservation/settlement pair from the attempt ledger."""
        validate_target(target); validate_message(message)
        if not callable(reserve) or not callable(settle):
            raise SendPreflightError("Registro quota SMS richiesto", "quota_store")
        async with self._lock:
            try:
                await _permit(guard, authorize, margin=SEND_MARGIN)  # Recheck after the I/O queue, before reservation.
                self.before_login()
            except RouterLoginConfirmationRequired:
                raise SendPreflightError("Manual router access confirmation required", "login_confirmation_required") from None
            except SendPreflightError:
                raise
            except RouterError as err:
                raise SendPreflightError(str(err)) from None
            attempt=None
            sent_request=False
            outcome='not_started'
            cancelled=False
            original_error=False
            recheck_preflight=False
            reserving=True
            try:
                reservation, interrupted = await _finish_locked(reserve())
                try:
                    attempt=reservation.result()
                except (Exception, asyncio.CancelledError):
                    if interrupted is not None:
                        # If the store failed, preserve cancellation.
                        raise interrupted from None
                    raise
                if type(attempt) is not int or attempt <= 0:
                    attempt=None
                    if interrupted is not None:
                        raise interrupted
                    raise SendPreflightError("Prenotazione quota SMS non valida", "quota_store")
                if interrupted is not None:
                    # A committed reservation counts even when no SMS started.
                    raise interrupted
                reserving=False
                guard()
                await self._login(guard, authorize)
                await self._otp_info(guard, authorize)
                await self._send_preflight(guard, authorize, expected_reply)
                base={'page':'smsSendMsg','recipient':target,'newMessage':message}
                await _permit(guard, authorize, margin=SEND_MARGIN)  # Synchronous runtime guard follows user check immediately.
                sent_request=True
                outcome='uncertain'
                first=await self._post('data.lua',{**base,'apply':'true'})
                uid=first.get('data',{}).get('new_uid') if isinstance(first.get('data'),dict) else None
                if type(uid) not in (int,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',str(uid)):
                    raise SendUncertain('Esito non confermato; verificare il registro, non reinviare')
                step={**base,'new_uid':str(uid),'second_apply':''}
                await _permit(guard, authorize)
                second=await self._post('data.lua',step)
                if second.get('data',{}).get('second_apply')!='twofactor':
                    raise SendUncertain('Esito non confermato; verificare il registro, non reinviare')
                info=await self._otp_info(guard, authorize)
                if info.get('isAvailable') is not True:
                    raise RouterError('Secondo fattore non disponibile')
                await _permit(guard, authorize)
                reply=await self._post('twofactor.lua',{'tfa_googleauth':self.otp.now(),'no_sidrenew':''})
                if type(reply.get('err')) is not int or reply['err'] not in (0, 1):
                    raise RouterError('Risposta secondo fattore non verificabile')
                if reply['err'] == 1:
                    raise RouterAuthError('Secondo fattore non valido')
                await _permit(guard, authorize)
                reply=await self._post('twofactor.lua',{'tfa_active':'','no_sidrenew':''})
                if reply.get('active') is not True or reply.get('done') is not True:
                    raise RouterError('Secondo fattore non completato')
                await _permit(guard, authorize)  # Revalidate again immediately before final confirmation.
                final=await self._post('data.lua',{**step,'confirmed':'','twofactor':''})
                if final.get('data',{}).get('second_apply')!='ok':
                    raise SendUncertain('Esito non confermato; verificare il registro, non reinviare')
                outcome='router_accepted'
            except asyncio.CancelledError:
                cancelled=True
                # Preserve cancellation semantics; durable reserved/uncertain state
                # is queryable even if the caller disappears.
                raise
            except Exception as err:
                original_error=True
                if isinstance(err,RouterAuthError):
                    on_auth_error()  # Synchronous fail-closed revocation under the router lock.
                if reserving and isinstance(err,RouterError):
                    if isinstance(err,SendPreflightError):
                        raise  # Keep the precise durable quota diagnostic.
                    raise SendPreflightError(str(err), 'quota_store') from None
                if sent_request:
                    if isinstance(err,RouterAuthError):
                        raise SendUncertainAuth('Esito non confermato; secondo fattore da verificare. Non reinviare') from None
                    raise SendUncertain('Esito SMS non confermato: controllare registro; nessun retry') from None
                if isinstance(err, (RouterBlockTimeError, RouterLoginConfirmationRequired)):
                    err = SendPreflightError("Router temporaneamente blocca gli accessi", "block_time")
                if isinstance(err, SendPreflightError):
                    if err.reason == "session_margin":
                        err = SendPreflightError(str(err), "session_margin_reserved")
                    recheck_preflight=True
                    # Native options map failures to generic translated outcomes.
                    # Only fixed local diagnostics, never the SMS or router response.
                    _LOGGER.warning("SMS send preflight rejected (%s)", err.reason if isinstance(err.reason, str) and err.reason in PREFLIGHT_REASONS else "other")
                    raise err from None
                if isinstance(err,RouterAuthError): raise
                if isinstance(err,RouterUnavailableError):
                    raise SendPreflightError('Invio non iniziato: router non raggiungibile o certificato non verificato', 'connection') from None
                raise SendPreflightError('Invio non iniziato: connessione, autorizzazione o autenticazione non riuscita') from None
            except BaseException:
                # Preserve process interruption even if durable settlement fails.
                original_error=True
                raise
            finally:
                async def cleanup():
                    try:
                        await self._logout()
                    finally:
                        if attempt is not None:
                            await settle(attempt,outcome)

                # The shared router lock must remain held until logout and the
                # durable outcome finish, even if the caller cancels again.
                cleanup_task, interrupted = await _finish_locked(cleanup())
                try:
                    cleanup_task.result()
                except (Exception, asyncio.CancelledError):
                    if not cancelled and not original_error and interrupted is None:
                        # A normal return from the send body necessarily passed
                        # apply; every earlier exit is an exception or cancellation.
                        raise SendUncertain("Esito locale non salvato: non reinviare; controllare registro e quota") from None
                    # Preserve original error/cancellation; reserved remains uncertain.
                if interrupted is not None:
                    raise interrupted
                if recheck_preflight:
                    # The diagnostic can reveal journal metadata. Recheck after
                    # logout and durable settlement, immediately before disclosure.
                    try:
                        await _permit(guard, authorize)
                    except RouterError:
                        raise SendPreflightError("Invio non iniziato: autorizzazione non più valida") from None
