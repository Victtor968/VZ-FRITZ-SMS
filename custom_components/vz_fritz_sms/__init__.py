"""VZ FRITZ SMS: safe lifecycle, explicit verified sending and durable quota."""
from __future__ import annotations

import asyncio
import logging
import time

from homeassistant.components.http import KEY_HASS_USER
try:
    from homeassistant.helpers.http import current_request
except ImportError:
    from homeassistant.components.http import current_request
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform, CONF_HOST, CONF_USERNAME, CONF_PASSWORD, CONF_TOKEN, CONF_TARGET
from homeassistant.core import HassJob, HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, Unauthorized, ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.service import async_register_admin_service
import voluptuous as vol

from .budget import AttemptBudget, DeletionLedger
from .const import (DOMAIN, CONF_FINGERPRINT, CONF_ENABLE_READ, CONF_ENABLE_SEND, CONF_ENABLE_DELETE, CONF_ENABLE_MANUAL_SEND,
                    CONF_VERIFIED_SEND, SERVICE_STATUS, CONF_QUOTA_PROFILE, CONF_POLL_INTERVAL, POLL_INTERVALS)
from .router import RouterClient, RouterIOLock, RouterError, RouterAuthError, RouterLoginBlockedError, RouterLoginConfirmationRequired, SendPreflightError, validate_host, validate_pin, validate_target, validate_credentials, _finish_locked

_LOGGER=logging.getLogger(__name__)
PLATFORMS = [Platform.NOTIFY]
CONFIG_SCHEMA=cv.config_entry_only_config_schema(DOMAIN)


def settings(entry: ConfigEntry) -> dict:
    """Only explicitly permitted options override defaults, never credentials."""
    return {**entry.data, **{k:v for k,v in entry.options.items() if k in
                           (CONF_ENABLE_READ, CONF_ENABLE_SEND, CONF_ENABLE_DELETE, CONF_ENABLE_MANUAL_SEND, CONF_TARGET, CONF_VERIFIED_SEND, CONF_QUOTA_PROFILE, CONF_POLL_INTERVAL)}}


def create_client(hass: HomeAssistant, data: dict) -> RouterClient:
    try:
        host=validate_host(data[CONF_HOST]);pin=validate_pin(data[CONF_FINGERPRINT]);validate_credentials(data[CONF_USERNAME],data[CONF_PASSWORD],data[CONF_TOKEN])
    except (KeyError,TypeError,AttributeError):raise RouterError("Configurazione router non valida") from None
    client = RouterClient(f'https://{host}', pin, data[CONF_USERNAME], data[CONF_PASSWORD],
                          data[CONF_TOKEN], async_get_clientsession(hass), lock=_state(hass)["io_lock"])
    _track_block_time(hass, client)
    return client


def _track_block_time(hass, client, *, automatic=False):
    def remember(seconds):
        state = _state(hass)
        state["poll_block_until"] = max(state.get("poll_block_until", 0), time.monotonic() + seconds)
    def clear():
        _state(hass)["poll_block_until"] = 0
    def require_confirmation():
        state = _state(hass)
        state["login_confirmation_required"] = True
        for entry in state["entries"].values():
            entry.runtime_data._refresh_entities()
            entry.async_start_reauth(hass)

    def before_login():
        if automatic and _state(hass).get("login_confirmation_required"):
            raise RouterLoginConfirmationRequired("Manual router access confirmation required")

    client.on_block_time = remember
    client.on_block_clear = clear
    client.on_login_blocked = require_confirmation if automatic else (lambda: None)
    client.before_login = before_login


_AUTH_FIELDS=(CONF_HOST,CONF_FINGERPRINT,CONF_USERNAME,CONF_PASSWORD,CONF_TOKEN)

def same_router_auth(left: dict, right: dict) -> bool:
    """Compare only router identity and credentials in memory, never log them."""
    return all(k in left and k in right and left[k]==right[k] for k in _AUTH_FIELDS)


def _native_admin(hass):
    """Snapshot the Options HTTP actor before queuing. Core can also run flows internally."""
    request = current_request.get(None)
    if request is None:
        return None
    user_id = getattr(request.get(KEY_HASS_USER), "id", None)

    async def authorize():
        user = await hass.auth.async_get_user(user_id) if user_id else None
        if not user or not user.is_active or not user.is_admin:
            raise RouterError("Autorizzazione amministratore revocata")

    return authorize


class Runtime:
    """One generation; old queued requests cannot cross a configuration change."""
    def __init__(self, entry: ConfigEntry, client: RouterClient, budget: AttemptBudget, hass: HomeAssistant) -> None:
        self.entry = entry
        self.hass = hass
        self.client = client
        self.budget = budget
        self.budget.profile = settings(entry).get(CONF_QUOTA_PROFILE, "prudente")
        self.data = dict(entry.data)
        self.options = dict(entry.options)
        self.data_ref=entry.data
        self.options_ref=entry.options
        self.modified_at=entry.modified_at
        self.notify_entities=[]
        self._auth_invalidated=False
        # Last known local quota state; unknown is unavailable. Display only:
        # budget.reserve() alone authorizes an attempt.
        self.quota_available=False
        self.quota_status="unknown"
        self.quota_transition_seconds=0
        self._quota_lock=asyncio.Lock()
        self._cancel_hold=None
        self._retired=False
        self.poller=None
        # Forwarded entities are not operational until setup fully succeeds.
        self.active = False

    def matches_generation(self) -> bool:
        return (self.entry.runtime_data is self and
                self.entry.data is self.data_ref and self.entry.options is self.options_ref and self.entry.modified_at==self.modified_at and
                self.entry.data==self.data and self.entry.options==self.options and self.entry.disabled_by is None)

    def is_current(self) -> bool:
        return self.active and self.matches_generation()

    def _refresh_entities(self) -> None:
        for entity in self.notify_entities:
            if entity.hass is not None and entity.entity_id is not None:
                try:
                    entity.async_write_ha_state()
                except Exception:
                    _LOGGER.warning('SMS state update failed; no sensitive data recorded')

    async def clock_hold_seconds(self) -> int:
        """Read the durable hold and mirror it in Notify; never contacts the router.

        Same contract as budget.clock_hold_seconds(): seconds, or RouterError.
        """
        async with self._quota_lock:  # Results apply in the order they were read.
            try:
                hold,transition=await self.budget.quota_clock_state()
            except RouterError:
                self._apply_quota(None)
                raise
            self.quota_transition_seconds=transition
            self._apply_quota(hold)
            return hold

    def _apply_quota(self, hold: int | None) -> None:
        """Arm at most one timer, for the known wait. None means unreadable store."""
        if self._retired:
            return  # A read finishing after revocation cannot arm or publish.
        self._drop_hold_timer()
        status="store_error" if hold is None else "clock_hold" if hold else "clear"
        if hold is None or hold:
            self._cancel_hold=async_call_later(self.hass,hold if hold else 900,HassJob(self.refresh_quota,'vz_fritz_sms quota hold',cancel_on_shutdown=True))
        available=hold==0
        if available!=self.quota_available or status!=self.quota_status:
            self.quota_status=status
            self.quota_available=available
            self._refresh_entities()

    def _drop_hold_timer(self) -> None:
        if self._cancel_hold is not None:
            self._cancel_hold()
            self._cancel_hold=None

    async def refresh_quota(self, _now=None) -> None:
        """Recompute after setup, an outcome or a scheduled hold/store recheck."""
        if self._retired or not self.notify_entities:
            return
        previous=self.quota_status
        try:
            await self.clock_hold_seconds()
        except RouterError as err:
            if previous!="store_error":
                _LOGGER.warning('SMS Notify unavailable')

    def guard(self, kind: str) -> None:
        if not self.is_current():
            raise RouterError('Configurazione SMS cambiata: richiesta annullata')
        conf = settings(self.entry)
        if kind in ('read','delete') and not conf.get(CONF_ENABLE_READ):
            raise RouterError('Lettura SMS disabilitata')
        if kind == 'delete' and conf.get(CONF_ENABLE_DELETE) is not True:
            raise RouterError('Cancellazione SMS disabilitata')
        if kind == 'manual' and conf.get(CONF_ENABLE_MANUAL_SEND) is not True:
            raise RouterError('Invio manuale SMS disabilitato')
        if kind in ('send','test','manual'):
            if not conf.get(CONF_ENABLE_SEND):
                raise RouterError('Invio SMS disabilitato')
            if kind in ('send','manual') and not conf.get(CONF_VERIFIED_SEND):
                raise RouterError('Invio non verificato: eseguire il test manuale autorizzato')
            if kind == 'test' and conf.get(CONF_VERIFIED_SEND):
                raise RouterError('Invio già verificato; usare Notify per i messaggi autorizzati')

    def _send_guard(self, kind: str) -> None:
        """Same guard, typed for callers: only before any router request."""
        try:
            self.guard(kind)
        except RouterError as err:
            raise SendPreflightError(str(err)) from None

    def retire(self) -> None:
        self.active=False
        self._retired=True
        self.quota_available=False
        self._drop_hold_timer()
        if self.poller is not None:
            self.poller.stop()
        controller=getattr(self.hass,'data',{}).get(DOMAIN,{}).get('panel_controller')
        if controller is not None:controller.retire_runtime(self)
        self._refresh_entities()

    def activate(self) -> None:
        if self._auth_invalidated or not self.matches_generation():
            raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key='configuration_changed')
        self.active=True
        cfg=settings(self.entry)
        interval=cfg.get(CONF_POLL_INTERVAL,"off")
        if cfg.get(CONF_ENABLE_READ) is True and interval in POLL_INTERVALS[1:]:
            from .polling import JournalPoller
            self.poller=JournalPoller(self,int(interval))
            self.poller.start()
        self._refresh_entities()

    def invalidate_auth(self, hass: HomeAssistant) -> None:
        """Revoke matching credentials, even when only options changed in flight."""
        if self._auth_invalidated:
            return
        if hass.config_entries.async_get_entry(self.entry.entry_id) is not self.entry:
            return  # Removed/replaced entry cannot be altered by an old request.
        if not same_router_auth(self.data,self.entry.data):
            return  # Do not invalidate genuinely replaced credentials.
        self._auth_invalidated=True
        self.retire()
        current=getattr(self.entry,'runtime_data',None)
        if current is not None and current is not self and same_router_auth(self.data,current.data):
            current._auth_invalidated=True
            current.retire()
        cfg=settings(self.entry)
        if cfg.get(CONF_VERIFIED_SEND) or cfg.get(CONF_ENABLE_DELETE) or cfg.get(CONF_ENABLE_MANUAL_SEND):
            options={**self.entry.options, CONF_VERIFIED_SEND: False}
            if cfg.get(CONF_ENABLE_DELETE):
                options[CONF_ENABLE_DELETE]=False
            if cfg.get(CONF_ENABLE_MANUAL_SEND):
                options[CONF_ENABLE_MANUAL_SEND]=False
            hass.config_entries.async_update_entry(self.entry, options=options)
        if self.entry.disabled_by is None:
            self.entry.async_start_reauth(hass)

    async def read_journal(self, *, full_snapshot=False, authorize=None) -> list[dict]:
        self.guard('read')
        messages = await self.client.read_journal(
            authorize=authorize or _native_admin(self.hass),
            guard=lambda: self.guard("read"),
            on_auth_error=lambda: self.invalidate_auth(self.hass),
            full_snapshot=full_snapshot,
        )
        self.guard('read')
        return messages

    async def delete_selected(self,messages,uids,expected_status,*,authorize=None):
        self.guard("delete")
        authorize = authorize or _native_admin(self.hass)
        return await self.client.delete_selected(
            messages, uids, guard=lambda: self.guard("delete"),
            ledger=_state(self.hass)["delete_ledger"],
            expected_generation=expected_status["generation"], expected_status=expected_status,
            on_auth_error=lambda: self.invalidate_auth(self.hass),
            authorize=authorize, authorize_readback=authorize,
        )

    async def deletion_status(self):
        self.guard("delete")
        status=await _state(self.hass)["delete_ledger"].status()
        self.guard("delete")
        return status

    async def send_manual(self,target,message,expected_previous,expected_reply=None,*,authorize=None):
        """Admin flow only; manual permission is independent of fixed-target Notify."""
        self._send_guard("manual")
        if expected_previous is None:
            raise SendPreflightError("Conferma invio non valida")
        try:
            await self.client.send_sms(target,message,guard=lambda:self.guard("manual"),
                                       reserve=lambda:self.budget.reserve(expected_previous),settle=self.budget.settle,
                                       on_auth_error=lambda:self.invalidate_auth(self.hass),expected_reply=expected_reply,authorize=authorize or _native_admin(self.hass))
        finally:
            await self.refresh_quota()

    async def send_sms(self, message: str, *, test: bool=False, expected_previous: tuple[int | None, str] | None=None, authorize=None) -> None:
        kind = 'test' if test else 'send'
        self._send_guard(kind)
        if test and expected_previous is None:
            raise SendPreflightError('Conferma di verifica non valida: riaprire il menu')
        target = settings(self.entry)[CONF_TARGET]
        try:
            await self.client.send_sms(target, message, authorize=_native_admin(self.hass) if test else authorize, guard=lambda: self.guard(kind),
                                       reserve=lambda:self.budget.reserve(expected_previous if test else None), settle=self.budget.settle,
                                       on_auth_error=lambda:self.invalidate_auth(self.hass))
        finally:
            await self.refresh_quota()


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    runtime = entry.runtime_data
    if runtime is not None:
        runtime.retire()
    await hass.config_entries.async_reload(entry.entry_id)


def _state(hass: HomeAssistant) -> dict:
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = {'entries':{}, 'budget':AttemptBudget(hass.config.path('.storage', 'vz_fritz_sms_attempts.sqlite3')), 'delete_ledger':DeletionLedger(hass.config.path('.storage', 'vz_fritz_sms_delete.sqlite3')), 'io_lock':RouterIOLock(), 'setup_lock':asyncio.Lock(), 'cleanup_pending':set()}
    return hass.data[DOMAIN]


async def _manual_admin(hass: HomeAssistant, call: ServiceCall) -> None:
    user = await hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
    if not user or not user.is_active or not user.is_admin or call.context.parent_id:
        raise Unauthorized(context=call.context)


def _one(hass: HomeAssistant) -> ConfigEntry:
    entries=list(_state(hass)['entries'].values())
    if len(entries)!=1:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key='configuration_unavailable')
    return entries[0]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register actions independently of active entries; unavailable is explicit."""
    state=_state(hass)
    try:
        # Start any durable clock quarantine at Core startup, not at the first
        # notification. A quota error must not hide read/delete functionality.
        await state['budget'].initialize_clock()
    except RouterError:
        _LOGGER.warning('SMS send quota on hold or unavailable')

    async def checkpoint(_event=None):
        try:
            await state['budget'].initialize_clock()
        except RouterError:
            _LOGGER.warning('SMS quota checkpoint unavailable')

    async def periodic_checkpoint(_now):
        await checkpoint()
        if not state.get('quota_checkpoint_stopped'):
            state['quota_checkpoint_cancel']=async_call_later(hass,300,periodic_checkpoint)

    async def stop_checkpoint(event):
        state['quota_checkpoint_stopped']=True
        state['quota_checkpoint_cancel']()
        await checkpoint(event)

    state['quota_checkpoint_cancel']=async_call_later(hass,300,periodic_checkpoint)
    hass.bus.async_listen_once('homeassistant_stop',stop_checkpoint)

    async def status(call: ServiceCall) -> dict:
        await _manual_admin(hass,call)
        # Explicit admin read: also realigns Notify, e.g. after a store repair.
        for entry in list(_state(hass)['entries'].values()):
            await entry.runtime_data.refresh_quota()
        try:
            budget=_state(hass)['budget']
            result=await budget.status()
            hold,transition=await budget.quota_clock_state()
            return {**result,'clock_hold_seconds':hold,'quota_transition_seconds':transition}
        except RouterError:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="quota_status_unavailable") from None

    async_register_admin_service(hass,DOMAIN,SERVICE_STATUS,status,schema=vol.Schema({}),supports_response=SupportsResponse.ONLY)
    # Optional native frontend, isolated from the existing OptionsFlow and Notify.
    if {'frontend','http','websocket_api'}.issubset(hass.config.components):
        try:
            from .panel_host import async_register
            await async_register(hass)
        except Exception:
            _LOGGER.warning('SMS panel unavailable; use native configuration')
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    state=_state(hass)
    async with state["setup_lock"]:
        # One physical-router configuration per HA installation: prevents alias-IP quota bypass.
        if any(k != entry.entry_id for k in state['entries']):
            raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key='single_configuration')
        if entry.entry_id in state['cleanup_pending']:
            # Never reactivate an entry over a potentially half-loaded platform.
            if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
                raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key='unload_incomplete')
            state['cleanup_pending'].discard(entry.entry_id)
            state['entries'].pop(entry.entry_id, None)
        # Capture the configuration generation before the first network await.
        data_ref,options_ref,modified=entry.data,entry.options,entry.modified_at
        data_copy,options_copy=dict(data_ref),dict(options_ref)
        def attached():
            return hass.config_entries.async_get_entry(entry.entry_id) is entry and entry.disabled_by is None

        def current():
            return (attached() and entry.data is data_ref and entry.options is options_ref and
                    entry.modified_at==modified and entry.disabled_by is None and
                    entry.data==data_copy and entry.options==options_copy)
        def revoke_setup_auth():
            if not attached() or not same_router_auth(data_copy,entry.data):return
            if any(settings(entry).get(k) for k in (CONF_VERIFIED_SEND,CONF_ENABLE_DELETE,CONF_ENABLE_MANUAL_SEND)):
                revoked={**entry.options,CONF_VERIFIED_SEND:False}
                for key in (CONF_ENABLE_DELETE,CONF_ENABLE_MANUAL_SEND):
                    if settings(entry).get(key):revoked[key]=False
                hass.config_entries.async_update_entry(entry,options=revoked)
        try:
            cfg=settings(entry)
            for k in (CONF_ENABLE_READ,CONF_ENABLE_SEND,CONF_ENABLE_DELETE,CONF_ENABLE_MANUAL_SEND,CONF_VERIFIED_SEND):
                if k in cfg and type(cfg[k]) is not bool:
                    raise RouterError("Configurazione SMS non valida")
            interval=cfg.get(CONF_POLL_INTERVAL,"off")
            if interval not in POLL_INTERVALS or (interval!="off" and cfg.get(CONF_ENABLE_READ) is not True):
                raise RouterError("invalid_poll_interval")
            if cfg.get(CONF_ENABLE_SEND):validate_target(cfg.get(CONF_TARGET))
            try:
                client=create_client(hass,data_copy)
            except RouterAuthError:
                raise RouterError("Configurazione locale non valida") from None
            def check_block_time():
                if not attached() or not same_router_auth(data_copy,entry.data):
                    raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="credentials_changed")
                if state.get("login_confirmation_required"):
                    raise RouterLoginConfirmationRequired("Manual router access confirmation required")
                if time.monotonic() < state.get("poll_block_until", 0):
                    raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="poll_block_time")
            check_block_time()
            _track_block_time(hass, client, automatic=True)
            await client.check(on_auth_error=revoke_setup_auth, before_login=check_block_time)
        except (RouterAuthError, RouterLoginBlockedError, RouterLoginConfirmationRequired) as err:
            if not attached() or not same_router_auth(data_copy,entry.data):
                raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key='credentials_changed') from None
            revoke_setup_auth()
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key='login_blocked' if isinstance(err, (RouterLoginBlockedError, RouterLoginConfirmationRequired)) else 'notify_auth') from None
        except RouterError:
            raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key='router_unavailable') from None
        if not current():
            raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key='configuration_changed')
        entry.runtime_data=Runtime(entry,client,state['budget'],hass)
        state['entries'][entry.entry_id]=entry
        try:
            await hass.config_entries.async_forward_entry_setups(entry,PLATFORMS)
            # Known before activation, so Notify never flashes available.
            await entry.runtime_data.refresh_quota()
            if not attached():
                raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key='configuration_removed')
            entry.runtime_data.activate()
            remove_listener = entry.add_update_listener(_reload)
            try:
                entry.async_on_unload(remove_listener)
            except BaseException:
                remove_listener()
                raise
        except BaseException:
            entry.runtime_data.retire()
            state['cleanup_pending'].add(entry.entry_id)
            # A partial platform setup may already have registered entities.
            # Do not release the singleton slot until cleanup is confirmed.
            task,_ = await _finish_locked(hass.config_entries.async_unload_platforms(entry, PLATFORMS))
            try:
                removed=task.result()
            except (Exception, asyncio.CancelledError):
                removed=False
            if removed:
                state['cleanup_pending'].discard(entry.entry_id)
                state['entries'].pop(entry.entry_id,None)
            raise
        return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    state=_state(hass)
    async with state['setup_lock']:
        # Retire first, even if unload cannot complete: fail closed.
        runtime=getattr(entry,'runtime_data',None)
        if runtime is not None:
            runtime.retire()
        state['cleanup_pending'].add(entry.entry_id)
        if not await hass.config_entries.async_unload_platforms(entry,PLATFORMS):
            return False
        state['cleanup_pending'].discard(entry.entry_id)
        state['entries'].pop(entry.entry_id,None)
        return True
