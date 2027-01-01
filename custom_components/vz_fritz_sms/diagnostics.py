"""Minimal opt-in diagnostic metadata; no router data, identities or credentials."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from . import settings
from .const import CONF_ENABLE_READ, CONF_ENABLE_SEND, CONF_VERIFIED_SEND, CONF_QUOTA_PROFILE

async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    cfg=settings(entry)
    rt=getattr(entry,'runtime_data',None)
    return {'read_enabled':cfg.get(CONF_ENABLE_READ) is True,
            'send_enabled':cfg.get(CONF_ENABLE_SEND) is True,
            'send_verified':cfg.get(CONF_VERIFIED_SEND) is True,
            'runtime_active':bool(rt is not None and rt.is_current()),
            'quota_profile_valid':cfg.get(CONF_QUOTA_PROFILE,'prudente') in ('prudente','domotica'),
            'quota_domotica':cfg.get(CONF_QUOTA_PROFILE)=='domotica',
            'quota_available':bool(rt is not None and rt.quota_available)}
