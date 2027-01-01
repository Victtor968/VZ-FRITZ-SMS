"""Authentication denial after options or credentials changed during 2FA."""
import asyncio,unittest
from unittest.mock import patch
from homeassistant.exceptions import ConfigEntryAuthFailed
from custom_components import vz_fritz_sms as integration
from custom_components.vz_fritz_sms.router import RouterAuthError
from tests import test_lifecycle_regression as lf
from tests import test_review_p1_regression as p1
from custom_components.vz_fritz_sms.router import SendUncertainAuth

class StaleAuthentication(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=p1.AuthenticationCancellation.asyncSetUp
    asyncTearDown=p1.AuthenticationCancellation.asyncTearDown
    guard=p1.AuthenticationCancellation.guard
    setup_runtime=p1.AuthenticationCancellation.setup_runtime

    async def scenario(self,changed_credentials):
        runtime=await self.setup_runtime()
        original=self.c._post
        reached,release=asyncio.Event(),asyncio.Event()
        async def paused(name,params):
            if 'tfa_googleauth' in params:
                reached.set();await release.wait()
            return await original(name,params)
        self.c._post=paused;self.mock.mode='bad_otp'
        task=asyncio.create_task(runtime.send_sms('Synthetic canary'))
        try:
            await asyncio.wait_for(reached.wait(),5)
            if changed_credentials:self.entry.data={**self.entry.data,'token':'DIFFERENT-SYNTHETIC'}
            self.entry.options={'enable_read':False,'verified_send':True}
        finally:
            release.set()
            with self.assertRaises(SendUncertainAuth):await asyncio.wait_for(task,5)
        self.assertEqual(len(self.mock.sends),0)
        self.assertEqual(self.entry.options['verified_send'],changed_credentials)
        self.assertFalse(self.entry.options['enable_read'])
        if changed_credentials:self.entry.async_start_reauth.assert_not_called()
        else:self.entry.async_start_reauth.assert_called_once_with(self.hass)

    async def test_old_2fa_failure_revokes_current_same_auth_configuration(self):
        await self.scenario(False)

    async def test_old_2fa_failure_does_not_invalidate_replaced_credentials(self):
        await self.scenario(True)

class SetupAuthentication(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=lf.LifecycleRegressions.asyncSetUp
    make_entry=lf.LifecycleRegressions.make_entry

    async def test_setup_denial_invalidates_verified_flag(self):
        self.client.check.side_effect=RouterAuthError('synthetic denial')
        with patch.object(integration,'create_client',return_value=self.client):
            with self.assertRaises(ConfigEntryAuthFailed):
                await integration.async_setup_entry(self.hass,self.entry)
        self.hass.config_entries.async_update_entry.assert_called_once_with(self.entry,options={'verified_send':False})
        self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()

    async def test_setup_denial_revokes_delete_and_manual_even_without_verified(self):
        self.entry.options={'verified_send':False,'enable_delete':True,'enable_manual_send':True}
        self.client.check.side_effect=RouterAuthError('synthetic denial')
        with patch.object(integration,'create_client',return_value=self.client):
            with self.assertRaises(ConfigEntryAuthFailed):await integration.async_setup_entry(self.hass,self.entry)
        self.hass.config_entries.async_update_entry.assert_called_once_with(self.entry,options={'verified_send':False,'enable_delete':False,'enable_manual_send':False})

    async def test_cancelled_setup_revokes_before_logout(self):
        self.entry.options={'verified_send':False,'enable_delete':True,'enable_manual_send':True}
        async def denied_then_cancel(*,on_auth_error,before_login):
            before_login()
            on_auth_error();raise asyncio.CancelledError()
        self.client.check.side_effect=denied_then_cancel
        with patch.object(integration,'create_client',return_value=self.client):
            with self.assertRaises(asyncio.CancelledError):await integration.async_setup_entry(self.hass,self.entry)
        self.hass.config_entries.async_update_entry.assert_called_once_with(self.entry,options={'verified_send':False,'enable_delete':False,'enable_manual_send':False})

    async def test_invalidated_runtime_cannot_activate_after_forward(self):
        async def late_revocation(*args):self.entry.runtime_data._auth_invalidated=True
        self.hass.config_entries.async_forward_entry_setups.side_effect=late_revocation
        with patch.object(integration,'create_client',return_value=self.client):
            from homeassistant.exceptions import ConfigEntryNotReady
            with self.assertRaises(ConfigEntryNotReady):await integration.async_setup_entry(self.hass,self.entry)
        self.assertFalse(self.entry.runtime_data.active)
        self.hass.config_entries.async_unload_platforms.assert_awaited_once()
