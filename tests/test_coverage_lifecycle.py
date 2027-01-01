"""Lifecycle fault injection with the existing isolated entry fixture."""
import importlib.util
import sys
import unittest
from contextvars import ContextVar
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

from homeassistant.components import http
from homeassistant.core import Context
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady, HomeAssistantError, Unauthorized

from custom_components import vz_fritz_sms as sms
from custom_components.vz_fritz_sms import panel_host
from tests import test_lifecycle_regression as fixtures
from tests.test_protocol import SECRET, TARGET


class Lifecycle(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.LifecycleRegressions.asyncSetUp
    make_entry = fixtures.LifecycleRegressions.make_entry

    async def test_legacy_request_import_keeps_original_actor(self):
        # Emulate the older export location in an independent module namespace.
        requests = ContextVar("legacy_request")
        spec = importlib.util.spec_from_file_location(sms.__name__ + ".legacy", sms.__file__,
                                                     submodule_search_locations=None)
        legacy = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"homeassistant.helpers.http": None}), patch.object(
            http, "current_request", requests, create=True
        ):
            spec.loader.exec_module(legacy)
        requests.set({sms.KEY_HASS_USER: SimpleNamespace(id="first")})
        lookup = AsyncMock(return_value=SimpleNamespace(is_active=True, is_admin=False))
        self.hass.auth = SimpleNamespace(async_get_user=lookup)
        authorize = legacy._native_admin(self.hass)
        requests.set({sms.KEY_HASS_USER: SimpleNamespace(id="second")})
        with self.assertRaises(sms.RouterError):
            await authorize()
        lookup.assert_awaited_once_with("first")

    async def test_client_construction_and_local_rejections(self):
        session = object()
        with patch.object(sms, "async_get_clientsession", return_value=session) as acquire:
            with self.assertRaisesRegex(sms.RouterError, "Configurazione router"):
                sms.create_client(self.hass, {})
            with self.assertRaises(ConfigEntryNotReady) as caught:
                await sms.async_setup_entry(self.hass, self.entry)
            self.assertEqual(caught.exception.translation_key, "router_unavailable")
            acquire.assert_not_called()
            self.hass.config_entries.async_update_entry.assert_not_called()
            self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()
            client = sms.create_client(self.hass, dict(self.entry.data, token=SECRET))
            acquire.assert_called_once_with(self.hass)
            self.assertEqual(client.base, "https://" + self.entry.data["host"])
            self.assertIs(client.session, session)
            self.assertIs(client._lock, sms._state(self.hass)["io_lock"])
            self.assertEqual(client.fingerprint.fingerprint, bytes.fromhex("ff" * 32))

    async def test_setup_post_block_requires_manual_reauthentication(self):
        self.client.check.side_effect = sms.RouterLoginBlockedError("synthetic", "4")
        with patch.object(sms, "create_client", return_value=self.client):
            with self.assertRaises(ConfigEntryAuthFailed) as caught:
                await sms.async_setup_entry(self.hass, self.entry)
        self.assertEqual(caught.exception.translation_key, "login_blocked")
        self.client.check.assert_awaited_once()
        self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()
        self.hass.config_entries.async_update_entry.assert_called_once()
        self.assertFalse(self.hass.config_entries.async_update_entry.call_args.kwargs["options"]["verified_send"])

    def runtime(self, **options):
        self.entry.options = {**self.entry.options, **options}
        self.client.send_sms = AsyncMock()
        runtime = sms.Runtime(self.entry, self.client, sms._state(self.hass)["budget"], self.hass)
        self.entry.runtime_data = runtime
        runtime.activate()
        return runtime

    async def test_guards_block_before_client(self):
        runtime = self.runtime(enable_read=False, enable_manual_send=True)
        with self.assertRaisesRegex(sms.RouterError, "Lettura"):
            await runtime.read_journal()
        self.client.read_journal.assert_not_awaited()
        with self.assertRaisesRegex(sms.RouterError, "già verificato"):
            await runtime.send_sms("lab", test=True, expected_previous=(None, "none"))
        with self.assertRaisesRegex(sms.RouterError, "Conferma invio"):
            await runtime.send_manual(TARGET, "lab", None)
        self.client.send_sms.assert_not_awaited()
        runtime = self.runtime(verified_send=False)
        with self.assertRaisesRegex(sms.RouterError, "Conferma di verifica"):
            await runtime.send_sms("lab", test=True)
        self.client.send_sms.assert_not_awaited()
        await runtime.send_sms("lab", test=True, expected_previous=(None, "none"))
        self.client.send_sms.assert_awaited_once()
        self.assertEqual(self.client.send_sms.await_args.args, (self.entry.data["target"], "lab"))
        runtime = self.runtime(enable_send=False)
        with self.assertRaisesRegex(sms.RouterError, "Invio SMS disabilitato"):
            await runtime.send_sms("lab")
        self.client.send_sms.assert_not_awaited()

    async def test_refresh_continues_after_failure(self):
        runtime = self.runtime()
        detached, broken, ready = Mock(), Mock(), Mock()
        detached.hass = None
        broken.async_write_ha_state.side_effect = ValueError("private-canary")
        runtime.notify_entities.extend([detached, broken, ready])
        with self.assertLogs(sms.__name__, "WARNING") as logs:
            runtime.retire()
        detached.async_write_ha_state.assert_not_called()
        broken.async_write_ha_state.assert_called_once_with()
        ready.async_write_ha_state.assert_called_once_with()
        self.assertFalse(runtime.active)
        self.assertEqual(len(logs.records), 1)
        self.assertNotIn("private-canary", logs.output[0])

    async def test_removed_then_disabled_entry_and_matching_successor(self):
        old = self.runtime()
        manager = self.hass.config_entries
        manager.async_get_entry.return_value = None
        old.invalidate_auth(self.hass)
        manager.async_update_entry.assert_not_called()
        self.entry.async_start_reauth.assert_not_called()
        manager.async_get_entry.return_value = self.entry
        current = self.runtime(enable_delete=True, enable_manual_send=True)
        self.entry.disabled_by = "user"
        old.invalidate_auth(self.hass)
        self.assertFalse(old.active)
        self.assertFalse(current.active)
        self.entry.disabled_by = None
        with self.assertRaises(ConfigEntryNotReady) as caught:
            current.activate()
        self.assertEqual(caught.exception.translation_key, "configuration_changed")
        manager.async_update_entry.assert_called_once_with(
            self.entry, options=dict(verified_send=False, enable_delete=False, enable_manual_send=False)
        )
        self.entry.async_start_reauth.assert_not_called()

    async def test_reload_and_unload_without_runtime(self):
        manager = self.hass.config_entries
        manager.async_reload = AsyncMock()
        await sms._reload(self.hass, self.entry)
        manager.async_reload.assert_awaited_once_with(self.entry.entry_id)
        self.assertTrue(await sms.async_unload_entry(self.hass, self.entry))
        manager.async_unload_platforms.assert_awaited_once_with(self.entry, sms.PLATFORMS)
        self.assertFalse(sms._state(self.hass)["cleanup_pending"])

    async def test_removal_during_forward_cleanup_exception_then_retry(self):
        manager = self.hass.config_entries
        state = sms._state(self.hass)

        async def detach(entry, platforms):
            manager.async_get_entry.return_value = None

        manager.async_forward_entry_setups.side_effect = detach
        manager.async_unload_platforms.side_effect = [RuntimeError("cleanup"), True]
        self.entry.options = {}
        with patch.object(sms, "create_client", return_value=self.client):
            with self.assertRaises(ConfigEntryNotReady) as translated:
                await sms.async_setup_entry(self.hass, self.entry)
            self.assertEqual(translated.exception.translation_key, "configuration_removed")
            old = self.entry.runtime_data
            self.assertFalse(old.active)
            self.assertEqual(state["cleanup_pending"], {self.entry.entry_id})
            self.assertIs(state["entries"][self.entry.entry_id], self.entry)
            manager.async_get_entry.return_value = self.entry
            manager.async_forward_entry_setups.side_effect = None
            self.assertTrue(await sms.async_setup_entry(self.hass, self.entry))
        self.assertEqual(manager.async_unload_platforms.await_args_list,
                         [call(self.entry, sms.PLATFORMS)] * 2)
        self.assertEqual(self.client.check.await_count, 2)
        self.assertFalse(state["cleanup_pending"])
        self.assertTrue(self.entry.runtime_data.is_current())
        self.assertFalse(old.active)
        self.entry.add_update_listener.assert_called_once_with(sms._reload)

    async def test_singleton_requires_exactly_one_entry(self):
        entries = sms._state(self.hass)["entries"]
        with self.assertRaises(HomeAssistantError):
            sms._one(self.hass)
        entries["a"] = self.entry
        self.assertIs(sms._one(self.hass), self.entry)
        entries["b"] = self.make_entry("b")
        with self.assertRaises(HomeAssistantError):
            sms._one(self.hass)

    async def test_status_survives_optional_failures_and_checks_actor_before_budget(self):
        self.hass.config.components = {"frontend", "http", "websocket_api"}
        user = SimpleNamespace(is_active=True, is_admin=True)
        self.hass.auth = SimpleNamespace(async_get_user=AsyncMock(return_value=user))
        budget = sms._state(self.hass)["budget"]
        self.hass.bus=SimpleNamespace(async_listen_once=Mock())
        with patch.object(sms, "async_call_later", return_value=Mock()), \
             patch.object(budget, "initialize_clock", side_effect=sms.RouterError("clock")) as clock, \
             patch.object(panel_host, "async_register", side_effect=RuntimeError("panel")) as panel, \
             patch.object(sms, "async_register_admin_service") as register, \
             self.assertLogs(sms.__name__, "WARNING") as logs:
            self.assertTrue(await sms.async_setup(self.hass, {}))
        self.assertEqual(len(logs.records), 2)
        clock.assert_awaited_once_with()
        panel.assert_awaited_once_with(self.hass)
        register.assert_called_once()
        self.assertEqual(register.call_args.args[1:3], (sms.DOMAIN, sms.SERVICE_STATUS))
        handler = register.call_args.args[3]
        with patch.object(budget, "status", side_effect=[sms.RouterError("offline"), {"remaining": 3}]) as status, \
             patch.object(budget, "quota_clock_state", return_value=(7, 0)) as hold:
            for context in (Context(), Context(user_id="admin", parent_id="parent")):
                with self.assertRaises(Unauthorized):
                    await handler(SimpleNamespace(context=context))
            status.assert_not_awaited()
            direct = SimpleNamespace(context=Context(user_id="admin"))
            with self.assertRaises(HomeAssistantError) as translated:
                await handler(direct)
            self.assertEqual(translated.exception.translation_key, "quota_status_unavailable")
            hold.assert_not_awaited()
            self.assertEqual(await handler(direct), {"remaining": 3, "clock_hold_seconds": 7, "quota_transition_seconds": 0})
            self.assertEqual(status.await_count, 2)
            hold.assert_awaited_once_with()

    async def test_no_frontend_keeps_status(self):
        self.hass.config.components = set()
        self.hass.bus=SimpleNamespace(async_listen_once=Mock())
        with patch.object(sms, "async_call_later", return_value=Mock()), \
             patch.object(panel_host, "async_register") as panel, \
             patch.object(sms, "async_register_admin_service") as register:
            self.assertTrue(await sms.async_setup(self.hass, {}))
        panel.assert_not_awaited()
        register.assert_called_once()
        self.assertEqual(register.call_args.args[2], sms.SERVICE_STATUS)

    async def test_quota_checkpoint_lifecycle(self):
        self.hass.config.components=set()
        self.hass.bus=SimpleNamespace(async_listen_once=Mock())
        budget=sms._state(self.hass)['budget']
        cancel=Mock()
        with patch.object(sms,'async_register_admin_service'), patch.object(sms,'async_call_later',return_value=cancel) as timer, patch.object(budget,'initialize_clock',side_effect=[None,None,sms.RouterError('synthetic'),None]) as checkpoint:
            self.assertTrue(await sms.async_setup(self.hass,{}))
            callback=timer.call_args.args[2]
            await callback(None)
            self.assertEqual(timer.call_count,2)
            stop=self.hass.bus.async_listen_once.call_args.args[1]
            with self.assertLogs(sms.__name__,'WARNING'):
                await stop(None)
            cancel.assert_called_once()
            await callback(None)
            self.assertEqual(timer.call_count,2)
            self.assertEqual(checkpoint.await_count,4)
