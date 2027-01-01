"""Fault injection at integration lifecycle boundaries; Core API is mocked here."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch, PropertyMock
from homeassistant.exceptions import ConfigEntryNotReady
from custom_components import vz_fritz_sms as integration
from custom_components.vz_fritz_sms.config_flow import VZFritzSMSOptions
from custom_components.vz_fritz_sms.router import RouterAuthError


class LifecycleRegressions(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.hass = SimpleNamespace(data={}, config=SimpleNamespace(path=lambda *p: str(Path(self.tmp.name).joinpath(*p))),
            config_entries=SimpleNamespace(async_forward_entry_setups=AsyncMock(), async_unload_platforms=AsyncMock(return_value=True), async_update_entry=Mock()))
        self.entry = self.make_entry('synthetic')
        self.hass.config_entries.async_get_entry=Mock(return_value=self.entry)
        self.client = SimpleNamespace(check=AsyncMock(), read_journal=AsyncMock())

    def make_entry(self, ident):
        return SimpleNamespace(entry_id=ident, data={'enable_read': True, 'enable_send': True, 'target': '+39000000000','host':'192.168.10.3','certificate_sha256':'f'*64,'username':'synthetic','password':'synthetic only','token':'SYNTHETIC'},
            options={'verified_send': True}, modified_at=1, disabled_by=None, runtime_data=None,
            async_on_unload=Mock(), add_update_listener=Mock(), async_start_reauth=Mock())

    async def test_partial_forward_attempts_platform_cleanup(self):
        self.hass.config_entries.async_forward_entry_setups.side_effect = RuntimeError('synthetic forward fault')
        with patch.object(integration, 'create_client', return_value=self.client):
            with self.assertRaises(RuntimeError):
                await integration.async_setup_entry(self.hass, self.entry)
        self.hass.config_entries.async_unload_platforms.assert_awaited_once_with(self.entry, integration.PLATFORMS)
        self.assertFalse(self.entry.runtime_data.active)
        self.assertNotIn(self.entry.entry_id, integration._state(self.hass)['entries'])

    async def test_failed_partial_cleanup_blocks_new_setup(self):
        self.hass.config_entries.async_forward_entry_setups.side_effect = RuntimeError('synthetic forward fault')
        self.hass.config_entries.async_unload_platforms.return_value = False
        with patch.object(integration, 'create_client', return_value=self.client):
            with self.assertRaises(RuntimeError):
                await integration.async_setup_entry(self.hass, self.entry)
            with self.assertRaises(ConfigEntryNotReady) as caught:
                await integration.async_setup_entry(self.hass, self.make_entry('other'))
            self.assertEqual(caught.exception.translation_key, "single_configuration")
            with self.assertRaises(ConfigEntryNotReady) as caught:
                await integration.async_setup_entry(self.hass, self.entry)
            self.assertEqual(caught.exception.translation_key, "unload_incomplete")
        self.assertEqual(self.hass.config_entries.async_forward_entry_setups.await_count, 1)
        self.assertFalse(self.entry.runtime_data.active)

    async def test_failed_unload_retires_runtime(self):
        with patch.object(integration, 'create_client', return_value=self.client):
            self.assertTrue(await integration.async_setup_entry(self.hass, self.entry))
        old = self.entry.runtime_data
        self.hass.config_entries.async_unload_platforms.return_value = False
        self.assertFalse(await integration.async_unload_entry(self.hass, self.entry))
        self.assertFalse(old.is_current())
        self.assertIn(self.entry.entry_id, integration._state(self.hass)['entries'])
        self.hass.config_entries.async_unload_platforms.return_value = True
        self.assertTrue(await integration.async_unload_entry(self.hass, self.entry))
        self.assertNotIn(self.entry.entry_id, integration._state(self.hass)['entries'])

    async def test_journal_auth_failure_invalidates_prior_send_verification(self):
        with patch.object(integration, 'create_client', return_value=self.client):
            self.assertTrue(await integration.async_setup_entry(self.hass, self.entry))
        self.client.read_journal.side_effect = RouterAuthError('synthetic authentication failure')
        flow = VZFritzSMSOptions()
        flow.hass = self.hass
        with patch.object(VZFritzSMSOptions, 'config_entry', new_callable=PropertyMock, return_value=self.entry), patch.object(flow, 'async_abort', return_value={'type':'abort'}):
            await flow.async_step_journal()
        self.hass.config_entries.async_update_entry.assert_called_once_with(self.entry, options={'verified_send': False})
        self.entry.async_start_reauth.assert_called_once_with(self.hass)
        self.assertFalse(self.entry.runtime_data.active)

    async def test_listener_failure_retires_forwarded_runtime(self):
        self.entry.add_update_listener.side_effect = RuntimeError('listener')
        with patch.object(integration, 'create_client', return_value=self.client):
            with self.assertRaisesRegex(RuntimeError,'listener'):
                await integration.async_setup_entry(self.hass,self.entry)
        self.assertFalse(self.entry.runtime_data.active)
        self.hass.config_entries.async_unload_platforms.assert_awaited_once()
        self.assertEqual(integration._state(self.hass)['entries'], {})

    async def test_bad_local_flag_does_not_trigger_reauth(self):
        self.entry.options['enable_send'] = 'true'
        with self.assertRaises(ConfigEntryNotReady):
            await integration.async_setup_entry(self.hass,self.entry)
        self.hass.config_entries.async_update_entry.assert_not_called()
        self.entry.async_start_reauth.assert_not_called()

    async def test_optional_panel_failure_does_not_publish_controller(self):
        from custom_components.vz_fritz_sms import panel_host
        self.hass.config.components = {'frontend','http','websocket_api'}
        self.hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
        controller = SimpleNamespace(enabled=False)
        with patch.object(panel_host,'register_ws',return_value=controller) as register, \
             patch.object(panel_host.panel_custom,'async_register_panel',side_effect=RuntimeError('panel')):
            with self.assertRaisesRegex(RuntimeError,'panel'):
                await panel_host.async_register(self.hass)
        register.assert_called_once_with(self.hass,enabled=False)
        self.assertNotIn('panel_controller',integration._state(self.hass))
        self.assertFalse(controller.enabled)

    async def test_detached_entry_denial_cannot_revoke(self):
        async def detached(*,on_auth_error,before_login):
            before_login()
            self.hass.config_entries.async_get_entry.return_value = None
            on_auth_error()
            raise RouterAuthError('denied')
        self.client.check.side_effect = detached
        with patch.object(integration,'create_client',return_value=self.client):
            with self.assertRaises(ConfigEntryNotReady):
                await integration.async_setup_entry(self.hass,self.entry)
        self.hass.config_entries.async_update_entry.assert_not_called()
        self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()

    async def test_unload_hook_failure_removes_listener(self):
        self.entry.async_on_unload.side_effect = RuntimeError('unload hook')
        with patch.object(integration,'create_client',return_value=self.client):
            with self.assertRaisesRegex(RuntimeError,'unload hook'):
                await integration.async_setup_entry(self.hass,self.entry)
        self.entry.add_update_listener.return_value.assert_called_once_with()
        self.hass.config_entries.async_unload_platforms.assert_awaited_once()
        self.assertFalse(self.entry.runtime_data.active)
