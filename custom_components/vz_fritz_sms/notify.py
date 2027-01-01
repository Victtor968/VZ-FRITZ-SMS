"""Native notification entity; sending remains unavailable until manual verification."""
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components.notify import NotifyEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from .const import CONF_ENABLE_SEND, DOMAIN
from . import settings
from .router import RouterError, RouterAuthError, SendUncertainAuth, SendUncertain, SendPreflightError, PREFLIGHT_REASONS

PARALLEL_UPDATES = 1

async def async_setup_entry(hass,entry,async_add_entities):
    if settings(entry).get(CONF_ENABLE_SEND):
        async_add_entities([FritzSMSNotify(entry)])

class FritzSMSNotify(NotifyEntity):
    _attr_has_entity_name=True
    _attr_icon='mdi:message-text'
    _attr_name=None
    _attr_should_poll=False

    def __init__(self,entry):
        self.entry=entry
        self.runtime=entry.runtime_data
        self._attr_unique_id=entry.entry_id
        self._attr_device_info=DeviceInfo(identifiers={(DOMAIN,entry.entry_id)},name="SMS FRITZ!Box",manufacturer="AVM",model="FRITZ!Box SMS")
        self._auth_failed=False
        self.runtime.notify_entities.append(self)

    @property
    def available(self):
        if self._auth_failed or self.runtime.hass.data.get(DOMAIN, {}).get("login_confirmation_required"):return False
        try:self.runtime.guard("send")
        except RouterError:return False
        # Last known local hold/store state, not router reachability or delivery.
        return self.runtime.quota_available

    async def async_send_message(self,message,title=None):
        if title:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key='notify_title')
        # Entity context may be replaced by another service call during the wait.
        user_id = getattr(self._context, "user_id", None)
        entity_id = self.entity_id

        async def authorize():
            if user_id is None:
                return  # Core automations without a user context.
            user = await self.hass.auth.async_get_user(user_id)
            if (not user or not user.is_active or self.entity_id != entity_id
                    or not user.permissions.check_entity(entity_id, POLICY_CONTROL)):
                raise RouterError("Autorizzazione Notify revocata")

        try:
            await self.runtime.send_sms(message, authorize=authorize)
        except (RouterAuthError,SendUncertainAuth) as err:
            self._auth_failed=True
            self.async_write_ha_state()
            self.runtime.invalidate_auth(self.hass)
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="notify_uncertain_auth" if isinstance(err, SendUncertainAuth) else "notify_auth") from None
        except RouterError as err:
            key = "notify_failed"
            if isinstance(err, SendUncertain):
                key = "notify_uncertain"
            elif isinstance(err, SendPreflightError) and isinstance(err.reason, str) and err.reason in PREFLIGHT_REASONS:
                key = "notify_" + err.reason
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=key, translation_placeholders={"wait_seconds":str(err.wait_seconds) if err.wait_seconds is not None else "—"} if key == "notify_quota" else None) from None
