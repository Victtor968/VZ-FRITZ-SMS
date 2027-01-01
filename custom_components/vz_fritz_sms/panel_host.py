"""Register a local, admin-only panel in full HA frontend environments."""
from pathlib import Path
from homeassistant.components import http,panel_custom
from .panel_api import register_ws
from . import _state

PANEL_PATH='vz-fritz-sms'
STATIC='/vz_fritz_sms_panel_052_lab2'

async def async_register(hass):
    root=Path(__file__).parent/'frontend'
    # The native OptionsFlow remains functional even without the optional panel.
    if not {'frontend','http','websocket_api'}.issubset(hass.config.components):return False
    if not all((root/name).is_file() for name in ('vz-sms-panel.js','vz-sms-host.js','vz-sms-i18n.js')):return False
    await hass.http.async_register_static_paths([http.StaticPathConfig(STATIC,str(root),cache_headers=False)])
    # Core has no public WS unregister. Keep even a partially registered
    # command set inert until the final awaited setup step has succeeded.
    state = _state(hass)
    controller = register_ws(hass, enabled=False)
    await panel_custom.async_register_panel(hass,PANEL_PATH,'vz-sms-host',sidebar_title='SMS',sidebar_icon='mdi:message-text-outline',module_url=STATIC+'/vz-sms-host.js',require_admin=True,config={},trust_external=False)
    state['panel_controller'] = controller
    controller.enabled = True
    return True
