"""Reproductions of the two independent reviewer P1 findings."""
import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from homeassistant.exceptions import ConfigEntryNotReady
from custom_components import vz_fritz_sms as integration
from custom_components.vz_fritz_sms.router import RouterAuthError, SendUncertainAuth
from tests import test_transaction_boundaries as fixtures
from tests import test_lifecycle_regression as lf

class AuthenticationCancellation(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.BoundaryTests.asyncSetUp
    asyncTearDown=fixtures.BoundaryTests.asyncTearDown
    guard=fixtures.BoundaryTests.guard

    async def setup_runtime(self):
        self.mock.pause='none'
        Path(self.tmp.name,'.storage').mkdir()
        self.hass=SimpleNamespace(data={},config=SimpleNamespace(path=lambda *p:str(Path(self.tmp.name).joinpath(*p))),config_entries=SimpleNamespace(async_forward_entry_setups=AsyncMock(),async_unload_platforms=AsyncMock(return_value=True),async_update_entry=Mock()))
        self.hass.config_entries.async_update_entry.side_effect=lambda entry,**kwargs:setattr(entry,'options',kwargs['options'])
        self.entry=SimpleNamespace(entry_id='synthetic',data={'enable_read':True,'enable_send':True,'target':fixtures.TARGET,'host':'192.168.10.3','certificate_sha256':'f'*64,'username':'synthetic','password':'synthetic only','token':'SYNTHETIC'},options={'verified_send':True},modified_at=1,disabled_by=None,runtime_data=None,async_on_unload=Mock(),add_update_listener=Mock(),async_start_reauth=Mock())
        self.hass.config_entries.async_get_entry=Mock(return_value=self.entry)
        with patch.object(integration,'create_client',return_value=self.c):
            self.assertTrue(await integration.async_setup_entry(self.hass,self.entry))
        return self.entry.runtime_data

    async def assert_auth_revoked_during_cleanup(self,mode,operation):
        runtime=await self.setup_runtime();self.mock.mode=mode;self.mock.pause='logout';self.mock.reached.clear()
        async def caller():
            try:
                if operation=='read':await runtime.read_journal()
                else:await runtime.send_sms('Synthetic canary')
            except (RouterAuthError,SendUncertainAuth):
                # Simulate the original entrypoint catch; pre-fix cancellation
                # hides this exception and prevents invalidation entirely.
                runtime.invalidate_auth(self.hass)
                raise
        task=asyncio.create_task(caller())
        try:
            await asyncio.wait_for(self.mock.reached.wait(),5)
            task.cancel();await asyncio.sleep(0);task.cancel();await asyncio.sleep(0)
            self.assertFalse(runtime.active)
            self.assertFalse(self.entry.options['verified_send'])
            self.assertTrue(self.c._lock.locked())
        finally:
            self.mock.release.set()
            with self.assertRaises(asyncio.CancelledError):await asyncio.wait_for(task,5)
        self.entry.async_start_reauth.assert_called_once_with(self.hass)
        self.assertEqual(len(self.mock.sends),0)

    async def test_send_bad_totp_cancel_cleanup_revokes(self):
        await self.assert_auth_revoked_during_cleanup('bad_otp','send')

    async def test_read_missing_auth_cancel_cleanup_revokes(self):
        await self.assert_auth_revoked_during_cleanup('no_otp','read')

class StaleSetup(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=lf.LifecycleRegressions.asyncSetUp
    make_entry=lf.LifecycleRegressions.make_entry

    async def test_changed_during_check_cannot_publish_old_client(self):
        async def changed(*,on_auth_error,before_login):
            before_login()
            self.entry.data={**self.entry.data,'enable_read':False}
        self.client.check.side_effect=changed
        with patch.object(integration,'create_client',return_value=self.client):
            with self.assertRaises(ConfigEntryNotReady):await integration.async_setup_entry(self.hass,self.entry)
        self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()
        self.assertIsNone(self.entry.runtime_data)

    async def test_changed_during_forward_retires_and_cleans(self):
        async def changed(*args):self.entry.options={'verified_send':False}
        self.hass.config_entries.async_forward_entry_setups.side_effect=changed
        with patch.object(integration,'create_client',return_value=self.client):
            with self.assertRaises(ConfigEntryNotReady):await integration.async_setup_entry(self.hass,self.entry)
        self.assertFalse(self.entry.runtime_data.active)
        self.hass.config_entries.async_unload_platforms.assert_awaited_once()

    async def test_forwarded_runtime_unavailable_until_complete(self):
        async def forward(*args):
            self.assertFalse(self.entry.runtime_data.is_current())
            with self.assertRaises(fixtures.RouterError):self.entry.runtime_data.guard('send')
        self.hass.config_entries.async_forward_entry_setups.side_effect=forward
        with patch.object(integration,'create_client',return_value=self.client):
            self.assertTrue(await integration.async_setup_entry(self.hass,self.entry))
        self.assertTrue(self.entry.runtime_data.is_current())
