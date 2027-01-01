"""Minimal opt-in diagnostic metadata; no router data, identities or credentials."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from . import settings
from .const import CONF_ENABLE_READ, CONF_ENABLE_SEND, CONF_VERIFIED_SEND

async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict:
    cfg=settings(entry)
    rt=getattr(entry,'runtime_data',None)
    return {'read_enabled':cfg.get(CONF_ENABLE_READ) is True,
            'send_enabled':cfg.get(CONF_ENABLE_SEND) is True,
            'send_verified':cfg.get(CONF_VERIFIED_SEND) is True,
            'runtime_active':bool(rt is not None and rt.is_current())}
