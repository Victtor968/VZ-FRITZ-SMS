"""Minimal opt-in diagnostic metadata; no router data, identities or credentials."""
import time
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from . import settings
from .polling import PollStopReason
from .const import DOMAIN, CONF_ENABLE_READ, CONF_ENABLE_SEND, CONF_VERIFIED_SEND, CONF_QUOTA_PROFILE, CONF_POLL_INTERVAL, POLL_INTERVALS

async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    cfg=settings(entry)
    rt=getattr(entry,'runtime_data',None)
    poller=getattr(rt,'poller',None)
    enabled = cfg.get(CONF_ENABLE_READ) is True and cfg.get(CONF_POLL_INTERVAL, "off") in POLL_INTERVALS[1:]
    state = hass.data.get(DOMAIN, {})
    confirmation_required = bool(state.get("login_confirmation_required"))
    blocked = enabled and (confirmation_required or time.monotonic() < state.get("poll_block_until", 0))
    reason = PollStopReason.BLOCK_TIME.value if blocked else (poller.stop_reason if poller is not None else PollStopReason.NONE.value)
    if enabled and entry.pref_disable_polling and reason == PollStopReason.NONE.value:
        reason = PollStopReason.SYSTEM_DISABLED.value
    runtime_active = bool(rt is not None and rt.is_current())
    return {'polling_active':bool(enabled and runtime_active and poller is not None and not poller.stopped and not blocked and not entry.pref_disable_polling),
            'polling_stop_reason':reason,
            'polling_stale':bool(poller is not None and poller.observation_status=='stale'),
            'polling_stopped':bool(blocked or (poller is not None and poller.stopped)),
            'read_enabled':cfg.get(CONF_ENABLE_READ) is True,
            'send_enabled':cfg.get(CONF_ENABLE_SEND) is True,
            'send_verified':cfg.get(CONF_VERIFIED_SEND) is True,
            'runtime_active':runtime_active,
            'login_confirmation_required':confirmation_required,
            'quota_profile_valid':cfg.get(CONF_QUOTA_PROFILE,'prudente') in ('prudente','domotica'),
            'quota_domotica':cfg.get(CONF_QUOTA_PROFILE)=='domotica',
            'quota_available':bool(rt is not None and rt.quota_available),
            'quota_hold_clear':bool(rt is not None and rt.quota_available),
            'quota_store_blocked':bool(rt is not None and rt.quota_status=='store_error'),
            'quota_clock_blocked':bool(rt is not None and rt.quota_status=='clock_hold')}
