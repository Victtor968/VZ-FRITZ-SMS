"""Admin-only, bounded ephemeral panel sessions; reuse the 0.4.0 runtime guards.

No entity, service, polling, Recorder event, credential, or SMS persistence is added.
The frontend is untrusted: all mutation targets and previews are bound server-side.
"""
from __future__ import annotations

from functools import wraps
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from . import _one, _state, settings
from .const import CONF_ENABLE_READ, CONF_ENABLE_SEND, CONF_VERIFIED_SEND, CONF_ENABLE_DELETE, CONF_ENABLE_MANUAL_SEND
from .router import RouterError, SendPreflightError, PREFLIGHT_REASONS, RouterAuthError, SendUncertain, JournalCapacityError, JOURNAL_THRESHOLD,deletion_index, deletion_selection, validate_target, validate_message

TTL=300
MAX_SESSIONS=8
MAX_PREPARATIONS=32


def clean(value: object, single=False) -> str:
    if not isinstance(value,str):return ''
    value=value.replace('\r\n','\n').replace('\r','\n')
    value=''.join(c if c in '\n\t' or unicodedata.category(c) not in {'Cc','Cf','Cs'} else '�' for c in value)
    return ' '.join(value.split()) if single else value


def first(row, keys):
    return next((row[k] for k in keys if isinstance(row.get(k), str) and row[k]), '')


def public_row(key, row):
    raw = {
        'sender': first(row, ('sender', 'from')),
        'recipient': first(row, ('recipient', 'receiver', 'to')),
        'date': first(row, ('date', 'timestamp', 'time')),
        'text': first(row, ('text', 'message', 'body', 'content')),
    }
    sanitized = any(
        c not in '\r\n\t' and unicodedata.category(c) in {'Cc', 'Cf', 'Cs'}
        for value in raw.values() for c in value
    )
    return {
        'key': key, 'direction': row.get('direction', 'unknown'),
        **{field: clean(value, field != 'text') for field, value in raw.items()},
        'controlsReplaced': sanitized,
    }


def strict_bool(value):
    if type(value) is not bool:
        raise vol.Invalid('Expected boolean')
    return value


@dataclass
class Session:
    owner:Any
    runtime:Any
    expires:float
    rows:dict=field(default_factory=dict)
    previous:dict|None=None
    intent:dict|None=None
    ready:bool=False
    expiry:Any=None
    generation:int=0
    in_flight:bool=False


def bounded_prepare(method):
    @wraps(method)
    async def prepare(self, owner, *args, **kwargs):
        key = id(owner)
        pending = self.preparing
        if pending.get(key, 0) >= 2 or sum(pending.values()) >= MAX_SESSIONS:
            raise RouterError('Troppe anteprime in corso')
        pending[key] = pending.get(key, 0) + 1
        try:
            return await method(self, owner, *args, **kwargs)
        finally:
            pending[key] -= 1
            if not pending[key]:
                del pending[key]
    return prepare


def matches_token(expected, supplied):
    return (type(supplied) is str and supplied.isascii()
            and secrets.compare_digest(expected, supplied))


class PanelController:
    def __init__(self,hass):
        self.preparing = {}
        self.enabled = True
        self.hass=hass;self.sessions={};self.clock=time.monotonic;self.loading=set();self.subscription_key=('vz_fritz_sms_panel',id(self))

    def _drop(self,key,*,from_disconnect=False):
        old=self.sessions.pop(key,None)
        if old is not None:
            if old.expiry is not None:old.expiry.cancel()
            if not from_disconnect and hasattr(old.owner,'subscriptions'):old.owner.subscriptions.pop(self.subscription_key,None)
            old.rows.clear();old.intent=None

    def retire_runtime(self,runtime):
        for key,s in list(self.sessions.items()):
            if s.runtime is runtime:self._drop(key)

    async def _authorize_mutation(self,owner,s):
        try:await self.authorize(owner)
        except Unauthorized:raise RouterError('Autorizzazione amministratore revocata') from None
        self._still(owner,s)
        if not s.in_flight:
            raise RouterError('Conferma scaduta')
        return s.expires - self.clock()

    async def _authorize_load(self, owner, session):
        await self.authorize(owner)
        if (self.sessions.get(id(owner)) is not session or self.clock() >= session.expires
                or session.runtime is not self._runtime()):
            raise RouterError('Sessione scaduta: aggiorna')

    def _expire(self,key,session,*,from_disconnect=False):
        if self.sessions.get(key) is session:self._drop(key,from_disconnect=from_disconnect)

    def _prune(self):
        for key,s in list(self.sessions.items()):
            if s.expires<=self.clock() or not s.runtime.is_current():self._drop(key)

    def _runtime(self):
        runtime=_one(self.hass).runtime_data
        if runtime is None or not runtime.is_current():
            raise RouterError('Configurazione SMS non disponibile')
        return runtime

    async def authorize(self,owner):
        if not self.enabled:
            raise RouterError('Plancia non disponibile')
        user=getattr(owner,'user',None)
        if user is None:
            raise Unauthorized()
        current=await self.hass.auth.async_get_user(user.id)
        if current is None or not current.is_active or not current.is_admin:
            raise Unauthorized()

    def _session(self,owner):
        self._prune();s=self.sessions.get(id(owner))
        if s is None or s.owner is not owner or not s.ready or s.runtime is not self._runtime():
            raise RouterError('Sessione scaduta: aggiorna il registro')
        return s

    def _still(self,owner,s):
        if self._session(owner) is not s:
            raise RouterError('Registro cambiato: aggiorna')

    def _new_intent(self,owner,s,intent):
        self._still(owner,s)
        token=secrets.token_urlsafe(24);s.intent={**intent,'token':token};return token

    async def load(self,owner):
        self._prune();runtime=self._runtime();key=id(owner)
        if key in self.loading or len(self.loading)>=MAX_SESSIONS or (key in self.sessions and self.sessions[key].in_flight):
            raise RouterError('Caricamento od operazione già in corso')
        self._drop(key)
        if len(self.sessions)>=MAX_SESSIONS:
            raise RouterError('Troppe sessioni: chiudi o attendi')
        s=Session(owner,runtime,self.clock()+TTL);self.sessions[key]=s;self.loading.add(key)
        try:
            if hasattr(owner,'subscriptions'):
                owner.subscriptions[self.subscription_key]=lambda:self._expire(key,s,from_disconnect=True)
            s.expiry=self.hass.loop.call_later(TTL,self._expire,key,s)
            await self._authorize_load(owner, s)
            cfg=settings(runtime.entry);read=cfg.get(CONF_ENABLE_READ) is True
            delete=read and cfg.get(CONF_ENABLE_DELETE) is True
            notify_enabled=all(cfg.get(k) is True for k in (CONF_ENABLE_SEND,CONF_VERIFIED_SEND))
            manual=notify_enabled and cfg.get(CONF_ENABLE_MANUAL_SEND) is True
            clock_hold=0
            transition=0
            quota_unavailable=False
            if notify_enabled:
                try:
                    clock_hold=await runtime.clock_hold_seconds()
                    transition=runtime.quota_transition_seconds
                except RouterError:quota_unavailable=True
                manual=manual and not quota_unavailable and clock_hold==0
                await self._authorize_load(owner,s)
            ledger=_state(self.hass)['delete_ledger'];previous=None
            try:previous=await ledger.status()
            except RouterError:delete=False
            rows=await runtime.read_journal(full_snapshot=True, authorize=lambda:self._authorize_load(owner, s)) if read else []
            journal_warning=('full' if len(rows)>=JOURNAL_THRESHOLD else 'near' if len(rows)>=JOURNAL_THRESHOLD-10 else 'none')
            if journal_warning=='full':
                manual=False  # Router preflight remains authoritative even if UI is stale.
            if delete:
                current=await runtime.deletion_status()
                if current!=previous:
                    raise RouterError('Registro cambiato: aggiorna')
                try:deletion_index(rows)
                except RouterError:delete=False
            await self._authorize_load(owner, s)
            s.rows={secrets.token_urlsafe(24):row for row in rows};s.previous=previous;s.ready=True
            return {'readEnabled':read,'manualEnabled':manual,'deleteEnabled':delete,'clockHoldSeconds':clock_hold,'quotaTransitionSeconds':transition,'quotaUnavailable':quota_unavailable,'journalWarning':journal_warning,'messages':[public_row(k,r) for k,r in s.rows.items()], 'expiresIn':max(0,int(s.expires-self.clock())), 'previousDelete':({k:previous[k] for k in ('confirmed','uncertain','remaining','status')} if previous else {'status':'store_unavailable','confirmed':None,'uncertain':None,'remaining':None})}
        except BaseException:
            if self.sessions.get(key) is s:self._drop(key)
            raise
        finally:self.loading.discard(key)

    def _prepare_generation(self,s):
        if s.in_flight:
            raise RouterError('Operazione già in corso')
        s.intent = None
        if s.generation >= MAX_PREPARATIONS:
            self._expire(id(s.owner), s)
            raise RouterError('Limite anteprime raggiunto: aggiorna')
        s.generation += 1
        return s.generation

    @bounded_prepare
    async def prepare_send(self,owner,recipient,text,reply_key):
        s=self._session(owner)
        generation=self._prepare_generation(s)
        await self.authorize(owner)
        self._still(owner,s)
        if generation != s.generation:
            raise RouterError('Anteprima superata')
        s.runtime.guard('manual')
        target=validate_target(recipient);validate_message(text);reply=None
        if reply_key is not None:
            s.runtime.guard('read');row=s.rows.get(reply_key)
            if row is None or row.get('direction')!='incoming' or validate_target(row.get('sender'))!=target:
                raise RouterError('Mittente non verificabile')
            digest=deletion_index(list(s.rows.values()))[row['uid']];reply=(row['uid'],digest)
        previous=await s.runtime.budget.status();await self.authorize(owner);self._still(owner,s);s.runtime.guard('manual')
        if generation!=s.generation or s.in_flight:
            raise RouterError('Anteprima superata')
        token=self._new_intent(owner,s,{'kind':'send','target':target,'message':text,'previous':(previous['attempt_id'],previous['review_outcome']),'reply':reply})
        return {'token':token,'recipient':target,'text':text,'previous':previous['review_outcome']}

    @bounded_prepare
    async def prepare_delete(self,owner,keys):
        s=self._session(owner)
        generation=self._prepare_generation(s)
        await self.authorize(owner)
        self._still(owner,s)
        if generation != s.generation:
            raise RouterError('Anteprima superata')
        s.runtime.guard('delete')
        if not isinstance(keys,list) or not 1<=len(keys)<=10 or any(type(k) is not str or k not in s.rows for k in keys) or len(set(keys))!=len(keys):
            raise RouterError('Selezione non valida')
        rows=list(s.rows.values());uids=[s.rows[k]['uid'] for k in keys];deletion_selection(rows,uids)
        previous=await s.runtime.deletion_status();await self.authorize(owner);self._still(owner,s);s.runtime.guard('delete')
        if previous!=s.previous:
            raise RouterError('Registro cambiato: aggiorna')
        if generation!=s.generation or s.in_flight:
            raise RouterError('Anteprima superata')
        token=self._new_intent(owner,s,{'kind':'delete','uids':uids,'previous':previous})
        return {'token':token,'messages':[public_row(k,s.rows[k]) for k in keys],'previous':{k:previous[k] for k in ('confirmed','uncertain','remaining','status')}}

    def _consume(self,owner,kind,token,confirm):
        s=self._session(owner);intent=s.intent
        if confirm is not True or intent is None or intent['kind']!=kind or not matches_token(intent['token'],token):
            raise RouterError('Conferma non valida o scaduta')
        s.intent=None  # before any await, single use; independent runtime ledger prevents stale parallel intents
        s.runtime.guard('manual' if kind=='send' else 'delete')
        s.in_flight=True
        return s,intent

    async def confirm_send(self,owner,token,confirm):
        await self.authorize(owner);s,intent=self._consume(owner,'send',token,confirm)
        try:
            await s.runtime.send_manual(intent['target'],intent['message'],intent['previous'],intent['reply'],authorize=lambda:self._authorize_mutation(owner,s))
        except SendPreflightError as err:
            reason = err.reason if isinstance(err.reason, str) and err.reason in PREFLIGHT_REASONS else 'other'
            result = {'status':'not_started','reason':reason,'message':str(err)}
            if reason == 'quota' and type(err.wait_seconds) is int and 0 < err.wait_seconds <= 86400:
                result['waitSeconds'] = err.wait_seconds
            return result
        except SendUncertain:return {'status':'uncertain','message':'Invio non confermato; verifica il registro, non ritentare automaticamente.'}
        except RouterAuthError:return {'status':'not_started','reason':'auth','message':'Invio non iniziato. Verifica autorizzazioni e quota.'}
        except RouterError:return {'status':'not_started','reason':'other','message':'Invio non iniziato. Verifica autorizzazioni e quota.'}
        finally:self._expire(id(owner),s)
        return {'status':'router_accepted','message':'Accettato dal router; consegna non verificata.'}

    async def confirm_delete(self,owner,token,confirm):
        await self.authorize(owner);s,intent=self._consume(owner,'delete',token,confirm)
        rows=list(s.rows.values())
        try:out=await s.runtime.delete_selected(rows,intent['uids'],intent['previous'],authorize=lambda:self._authorize_mutation(owner,s))
        finally:self._expire(id(owner),s)
        return {**out,'message':'Controlla il registro prima di ogni altra operazione.'}

    async def cancel(self,owner,token):
        await self.authorize(owner);s=self._session(owner)
        if s.intent is not None and matches_token(s.intent['token'],token):s.intent=None
        return {'cancelled':True}


async def respond(controller,connection,msg,method,*args):
    try:
        if not controller.enabled:
            raise RouterError('Plancia non disponibile')
        out=await getattr(controller,method)(connection,*args)
    except JournalCapacityError:
        # Fixed code and text only; the router client already rechecked the actor.
        connection.send_error(msg['id'],'sms_capacity_exceeded','Registro SMS oltre la capacità gestita: usa l’interfaccia nativa FRITZ!Box.');return
    except (RouterError,HomeAssistantError,KeyError,AttributeError,TypeError):
        connection.send_error(msg['id'],'sms_unavailable','Operazione SMS non disponibile: aggiorna e controlla il registro.');return
    connection.send_result(msg['id'],out)


def register_ws(hass, *, enabled=True):
    controller=PanelController(hass)
    controller.enabled=enabled
    opaque=vol.All(str,vol.Length(min=32,max=32))
    @websocket_api.websocket_command({vol.Required('type'):'vz_fritz_sms/panel_load'})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def load(h,c,m):await respond(controller,c,m,'load')
    @websocket_api.websocket_command({vol.Required('type'):'vz_fritz_sms/panel_prepare_send',vol.Required('recipient'):vol.All(str,vol.Length(max=16)),vol.Required('text'):vol.All(str,vol.Length(max=70)),vol.Optional('replyKey',default=None):vol.Any(None,opaque)})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def prepare_send(h,c,m):await respond(controller,c,m,'prepare_send',m['recipient'],m['text'],m['replyKey'])
    @websocket_api.websocket_command({vol.Required('type'):'vz_fritz_sms/panel_prepare_delete',vol.Required('keys'):vol.All(vol.Length(min=1,max=10),[opaque])})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def prepare_delete(h,c,m):await respond(controller,c,m,'prepare_delete',m['keys'])
    @websocket_api.websocket_command({vol.Required('type'):'vz_fritz_sms/panel_confirm_send',vol.Required('token'):opaque,vol.Required('confirm'):strict_bool})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def confirm_send(h,c,m):await respond(controller,c,m,'confirm_send',m['token'],m['confirm'])
    @websocket_api.websocket_command({vol.Required('type'):'vz_fritz_sms/panel_confirm_delete',vol.Required('token'):opaque,vol.Required('confirm'):strict_bool})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def confirm_delete(h,c,m):await respond(controller,c,m,'confirm_delete',m['token'],m['confirm'])
    @websocket_api.websocket_command({vol.Required('type'):'vz_fritz_sms/panel_cancel',vol.Required('token'):opaque})
    @websocket_api.require_admin
    @websocket_api.async_response
    async def cancel(h,c,m):await respond(controller,c,m,'cancel',m['token'])
    for command in (load,prepare_send,prepare_delete,confirm_send,confirm_delete,cancel):websocket_api.async_register_command(hass,command)
    return controller
