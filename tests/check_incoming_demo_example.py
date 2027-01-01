"""Real HA Core acceptance of optional incoming demo; empty synthetic events only."""
import asyncio
import tempfile
from pathlib import Path

import yaml
from homeassistant import loader
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.components.persistent_notification.helpers import _async_get_or_create_notifications
from homeassistant.core import HomeAssistant


async def exercise(path):
    with tempfile.TemporaryDirectory() as root:
        hass = HomeAssistant(root)
        hass.config.skip_pip = True
        loader.async_setup(hass)
        cfg = yaml.safe_load(path.read_text())
        expected = cfg['automation'][0]['actions'][0]['data']
        assert cfg['automation'][0]['initial_state'] is False
        assert cfg['automation'][0]['triggers'] == [{'trigger': 'event', 'event_type': 'vz_fritz_sms_incoming_observed'}]
        assert cfg['automation'][0]['actions'][0]['action'] == 'persistent_notification.create'
        try:
            assert await async_from_config_dict({'homeassistant': {}, 'http': {'server_host': '127.0.0.1', 'server_port': 8123}, 'websocket_api': {}, 'persistent_notification': {}, **cfg}, hass)
            await hass.async_start()
            await hass.async_block_till_done()
            [entity] = hass.states.async_entity_ids('automation')
            assert hass.states.is_state(entity, 'off')
            calls = []
            rm = hass.bus.async_listen('call_service', lambda ev: calls.append(ev.data))
            notifications = _async_get_or_create_notifications(hass)
            def count():
                return sum(c['domain'] == 'persistent_notification' and c['service'] == 'create' for c in calls)
            def check_no_writes():
                assert not any(c['domain'] in {'vz_fritz_sms', 'notify', 'alarm_control_panel'} for c in calls)
            try:
                hass.bus.async_fire('vz_fritz_sms_incoming_observed', {})
                await hass.async_block_till_done()
                assert count() == 0 and expected['notification_id'] not in notifications
                await hass.services.async_call('automation', 'turn_on', {'entity_id': entity}, blocking=True)
                await hass.async_block_till_done()
                hass.bus.async_fire('unrelated_synthetic_event', {})
                await hass.async_block_till_done()
                assert count() == 0
                for i in range(1, 3):
                    hass.bus.async_fire('vz_fritz_sms_incoming_observed', {})
                    await hass.async_block_till_done()
                    assert count() == i
                    assert set(notifications) == {expected['notification_id']}
                    assert notifications[expected['notification_id']]['message'] == expected['message']
                    assert notifications[expected['notification_id']]['title'] == expected['title']
                    check_no_writes()
                await hass.services.async_call('automation', 'turn_off', {'entity_id': entity}, blocking=True)
                await hass.async_block_till_done()
                hass.bus.async_fire('vz_fritz_sms_incoming_observed', {})
                await hass.async_block_till_done()
                assert count() == 2
                check_no_writes()
            finally:
                rm()
            print(f'{path.name}: OFF default, unrelated event ignored, two events one fixed-ID local notice, off again; zero SMS service calls PASS')
        finally:
            await hass.async_stop(force=True)


async def main():
    for path in (Path('examples/incoming-observation-demo.yaml'), Path('examples/incoming-observation-demo.en.yaml')):
        await exercise(path)

if __name__ == '__main__':
    asyncio.run(main())
