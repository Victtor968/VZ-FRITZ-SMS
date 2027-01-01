"""Independent tests for panel_api, panel_host and notify on a real Core, loopback only.

The only substitution is create_client: production refuses loopback addresses, so
the real RouterClient is pointed at a synthetic TLS router.
"""
import asyncio
import socket
import tempfile
import unittest
from unittest.mock import AsyncMock, patch
from pathlib import Path

import voluptuous as vol
from aiohttp import web, ClientSession
from homeassistant import loader
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.setup import async_setup_component

from custom_components import vz_fritz_sms as integration
from custom_components.vz_fritz_sms import config_flow, panel_api, panel_host
from custom_components.vz_fritz_sms.router import RouterClient, RouterError, SendUncertain, SendUncertainAuth, SendPreflightError
from tests.check_sms_management_runtime import ManagementMock
from tests.test_protocol import make_tls, SECRET, PASSWORD, TARGET


class PureTests(unittest.TestCase):
    def test_clean_and_strict_bool(self):
        for value in (None, 7, b"x"):
            self.assertEqual(panel_api.clean(value), "")
        self.assertEqual(panel_api.clean("a\n b", True), "a b")
        self.assertIs(panel_api.strict_bool(False), False)
        for value in (0, 1, "true", None):
            with self.assertRaises(vol.Invalid):
                panel_api.strict_bool(value)


class RealCorePanelTests(unittest.IsolatedAsyncioTestCase):
    web_stack = True

    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        context, self.pin = make_tls(self.tmp.name)
        self.mock = ManagementMock()
        app = web.Application()
        app.router.add_route("*", "/{any:.*}", self.mock.handle)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=context)
        await site.start()
        base = "https://127.0.0.1:%d" % site._server.sockets[0].getsockname()[1]
        self.session = ClientSession()
        self.addAsyncCleanup(self.session.close)

        def create(hass, data):
            client = RouterClient(base, bytes.fromhex(data["certificate_sha256"]), data["username"],
                                data["password"], data["token"], self.session,
                                lock=integration._state(hass)["io_lock"])
            integration._track_block_time(hass, client)
            return client

        for module in (integration, config_flow):
            patcher = patch.object(module, "create_client", create)
            patcher.start()
            self.addCleanup(patcher.stop)

        self.hass = hass = HomeAssistant(self.tmp.name)
        hass.config.skip_pip = True
        loader.async_setup(hass)
        self.addAsyncCleanup(hass.async_stop, force=True)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        core = {"homeassistant": {}, "http": {"server_host": "127.0.0.1", "server_port": self.port}}
        if self.web_stack:
            core.update({"websocket_api": {}, "config": {}, "api": {}})
        self.assertTrue(await async_from_config_dict(core, hass))

    async def start_frontend(self):
        for domain in ("websocket_api", "frontend", "notify"):
            self.assertTrue(await async_setup_component(self.hass, domain, {}), domain)

    async def configure(self):
        hass = self.hass
        flow = await hass.config_entries.flow.async_init("vz_fritz_sms", context={"source": "user"})
        configure = hass.config_entries.flow.async_configure
        await configure(flow["flow_id"], {"host": "192.168.10.3", "certificate_sha256": self.pin.hex()})
        await configure(flow["flow_id"], {"username": "synthetic", "password": PASSWORD, "token": SECRET})
        await configure(flow["flow_id"], {"enable_send": True, "enable_read": True})
        result = await configure(flow["flow_id"], {"target": TARGET})
        await hass.async_block_till_done()
        self.entry = result["result"]
        self.assertEqual(self.entry.state.value, "loaded")

    async def set_options(self, **options):
        self.hass.config_entries.async_update_entry(self.entry, options={**self.entry.options, **options})
        await self.hass.async_block_till_done()

    async def user(self, name, group=GROUP_ID_ADMIN):
        return await self.hass.auth.async_create_user(name, group_ids=[group])


class PanelHostTests(RealCorePanelTests):
    async def test_missing_components_register_nothing(self):
        # Bootstrap always loads frontend, so this needs a Core with no components.
        bare = HomeAssistant(self.tmp.name)
        self.addAsyncCleanup(bare.async_stop, force=True)
        self.assertFalse(await panel_host.async_register(bare))
        self.assertNotIn("frontend_panels", bare.data)
        self.assertNotIn(integration.DOMAIN, bare.data)

    async def test_missing_bundle_registers_nothing(self):
        await self.start_frontend()
        state = integration._state(self.hass)
        state.pop("panel_controller", None)
        with tempfile.TemporaryDirectory() as empty, \
                patch.object(panel_host, "__file__", empty + "/panel_host.py"):
            self.assertFalse(await panel_host.async_register(self.hass))
        self.assertNotIn(panel_host.PANEL_PATH, self.hass.data.get("frontend_panels", {}))
        self.assertNotIn("panel_controller", state)
        with tempfile.TemporaryDirectory() as partial:
            frontend = Path(partial) / "frontend"
            frontend.mkdir()
            for name in ("vz-sms-panel.js", "vz-sms-host.js"):
                (frontend / name).touch()
            with patch.object(panel_host, "__file__", str(Path(partial) / "panel_host.py")):
                self.assertFalse(await panel_host.async_register(self.hass))
        self.assertNotIn("panel_controller", state)

    async def test_full_frontend_publishes_admin_only_enabled_panel(self):
        await self.start_frontend()
        await self.configure()
        panel = self.hass.data["frontend_panels"][panel_host.PANEL_PATH]
        self.assertTrue(panel.require_admin)
        self.assertEqual(panel.config["_panel_custom"]["name"], "vz-sms-host")
        self.assertTrue(integration._state(self.hass)["panel_controller"].enabled)


class PanelWebSocketTests(RealCorePanelTests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.start_frontend()
        await self.configure()
        self.controller = integration._state(self.hass)["panel_controller"]
        self.seq = 0
        await self.hass.async_start()
        self.url = "http://127.0.0.1:%d/api/websocket" % self.port

    async def connect(self, user):
        token = self.hass.auth.async_create_access_token(
            await self.hass.auth.async_create_refresh_token(user, client_id="http://127.0.0.1/"))
        socket = await self.session.ws_connect(self.url)
        self.addAsyncCleanup(socket.close)
        self.assertEqual((await socket.receive_json())["type"], "auth_required")
        await socket.send_json({"type": "auth", "access_token": token})
        self.assertEqual((await socket.receive_json())["type"], "auth_ok")
        return socket

    async def call(self, socket, action, **data):
        self.seq += 1
        await socket.send_json({"id": self.seq, "type": "vz_fritz_sms/panel_" + action, **data})
        reply = await socket.receive_json(timeout=10)
        self.assertEqual(reply["id"], self.seq)
        return reply

    async def ok(self, socket, action, **data):
        reply = await self.call(socket, action, **data)
        self.assertTrue(reply["success"], reply.get("error"))
        return reply["result"]

    async def test_commands_enforce_admin_and_schema_then_send(self):
        admin = await self.connect(await self.user("admin"))
        ordinary = await self.connect(await self.user("ordinary", GROUP_ID_USER))
        token = "t" * 32
        commands = (("load", {}), ("prepare_send", {"recipient": TARGET, "text": "x"}),
                    ("prepare_delete", {"keys": [token]}), ("confirm_send", {"token": token, "confirm": True}),
                    ("confirm_delete", {"token": token, "confirm": True}), ("cancel", {"token": token}))
        for action, data in commands:
            self.assertEqual((await self.call(ordinary, action, **data))["error"]["code"], "unauthorized")
        for value in (1, "true"):
            reply = await self.call(admin, "confirm_send", token=token, confirm=value)
            self.assertEqual(reply["error"]["code"], "invalid_format")
        self.assertEqual((await self.call(admin, "cancel", token=token))["error"]["code"], "sms_unavailable")
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

        await self.set_options(enable_delete=True, enable_manual_send=True, verified_send=True)
        budget = integration._state(self.hass)["budget"]
        budget._clock = budget._monotonic = lambda: 100000.0
        loaded = await self.ok(admin, "load")
        if loaded["clockHoldSeconds"]:
            budget._clock = budget._monotonic = lambda: 186400.0
            loaded = await self.ok(admin, "load")
        self.assertTrue(loaded["manualEnabled"] and loaded["deleteEnabled"])
        preview = await self.ok(admin, "prepare_send", recipient=TARGET, text="Synthetic panel")
        self.assertEqual(await self.ok(admin, "cancel", token=preview["token"]), {"cancelled": True})
        self.assertFalse((await self.call(admin, "confirm_send", token=preview["token"], confirm=True))["success"])
        preview = await self.ok(admin, "prepare_send", recipient=TARGET, text="Synthetic panel")
        sent = await self.ok(admin, "confirm_send", token=preview["token"], confirm=True)
        self.assertEqual(sent["status"], "router_accepted")
        self.assertEqual(self.mock.sends, [(TARGET, "Synthetic panel")])

        keys = [m["key"] for m in (await self.ok(admin, "load"))["messages"]]
        preview = await self.ok(admin, "prepare_delete", keys=[keys[0]])
        done = await self.ok(admin, "confirm_delete", token=preview["token"], confirm=True)
        self.assertEqual((done["status"], self.mock.deletes), ("confirmed", [10]))

    async def test_unverifiable_rows_hide_delete_but_keep_reading(self):
        await self.set_options(enable_delete=True)
        self.mock.records.append({"text": "No identifier", "direction": "incoming"})
        loaded = await self.ok(await self.connect(await self.user("admin")), "load")
        self.assertEqual(len(loaded["messages"]), 4)
        self.assertTrue(loaded["readEnabled"])
        self.assertFalse(loaded["deleteEnabled"])
        self.assertEqual(self.mock.deletes, [])

    async def test_ledger_moves_during_load_discards_snapshot(self):
        await self.set_options(enable_delete=True)
        ledger = integration._state(self.hass)["delete_ledger"]

        runtime = self.entry.runtime_data
        original = runtime.read_journal

        async def read(**kwargs):
            rows = await original(**kwargs)
            await ledger.reserve(0, {"status": "uncertain", "confirmed": 0, "uncertain": 1, "remaining": 0})
            return rows

        runtime.read_journal = read
        owner = type("Owner", (), {"user": await self.user("admin")})()
        with self.assertRaisesRegex(RouterError, "Registro cambiato"):
            await self.controller.load(owner)
        self.assertEqual(self.controller.sessions, {})


class PanelControllerTests(RealCorePanelTests):
    """Direct controller calls for interleavings a WebSocket client cannot time."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.start_frontend()
        await self.configure()
        await self.set_options(enable_delete=True)
        self.controller = integration._state(self.hass)["panel_controller"]
        # Core makes the first account the owner, which stays admin regardless of group.
        await self.user("instance owner")
        self.admin = await self.user("admin")
        self.owner = self.make_owner()

    def make_owner(self, user=None):
        return type("Owner", (), {"user": user or self.admin})()

    async def test_owner_without_user_and_without_subscriptions(self):
        with self.assertRaises(Unauthorized):
            await self.controller.load(type("Anonymous", (), {})())
        self.assertEqual(self.controller.sessions, {})
        loaded = await self.controller.load(self.owner)
        self.assertEqual(len(loaded["messages"]), 3)
        self.controller.retire_runtime(self.entry.runtime_data)
        self.assertEqual(self.controller.sessions, {})

    async def test_disabled_controller_refuses_before_reading(self):
        calls = len(self.mock.calls)
        self.controller.enabled = False
        with self.assertRaisesRegex(RouterError, "Plancia non disponibile"):
            await self.controller.load(self.owner)
        self.assertEqual((self.controller.sessions, len(self.mock.calls)), ({}, calls))

    async def test_changed_ledger_and_invalid_confirmation_name_their_cause(self):
        await self.controller.load(self.owner)
        key = next(iter(self.controller.sessions[id(self.owner)].rows))
        preview = await self.controller.prepare_delete(self.owner, [key])
        with self.assertRaisesRegex(RouterError, "Conferma non valida"):
            await self.controller.confirm_delete(self.owner, preview["token"], False)
        await integration._state(self.hass)["delete_ledger"].reserve(
            0, {"status": "uncertain", "confirmed": 0, "uncertain": 1, "remaining": 0})
        with self.assertRaisesRegex(RouterError, "Registro cambiato"):
            await self.controller.prepare_delete(self.owner, [key])
        self.assertIsNone(self.controller.sessions[id(self.owner)].intent)
        self.assertEqual(self.mock.deletes, [])

    async def test_retiring_another_runtime_keeps_session(self):
        await self.controller.load(self.owner)
        self.controller.retire_runtime(object())
        self.assertIn(id(self.owner), self.controller.sessions)

    async def test_stale_expiry_callback_keeps_replacement(self):
        await self.controller.load(self.owner)
        old = self.controller.sessions[id(self.owner)]
        await self.controller.load(self.owner)
        new = self.controller.sessions[id(self.owner)]
        self.controller._expire(id(self.owner), old)
        self.assertIs(self.controller.sessions[id(self.owner)], new)

    async def test_retired_runtime_is_refused(self):
        self.entry.runtime_data.retire()
        with self.assertRaisesRegex(RouterError, "non disponibile"):
            await self.controller.load(self.owner)
        self.assertEqual(self.controller.sessions, {})

    async def test_unready_session_and_replaced_session_are_refused(self):
        await self.controller.load(self.owner)
        session = self.controller.sessions[id(self.owner)]
        session.ready = False
        with self.assertRaisesRegex(RouterError, "Sessione scaduta"):
            await self.controller.cancel(self.owner, "x")
        session.ready = True
        with self.assertRaisesRegex(RouterError, "Registro cambiato"):
            self.controller._still(self.owner, object())

    async def test_mutation_authorisation_needs_an_in_flight_confirmation(self):
        await self.controller.load(self.owner)
        session = self.controller.sessions[id(self.owner)]
        with self.assertRaisesRegex(RouterError, "Conferma scaduta"):
            await self.controller._authorize_mutation(self.owner, session)
        session.in_flight = True
        self.assertGreater(await self.controller._authorize_mutation(self.owner, session), 0)
        with self.assertRaisesRegex(RouterError, "già in corso"):
            await self.controller.load(self.owner)
        with self.assertRaisesRegex(RouterError, "già in corso"):
            await self.controller.prepare_delete(self.owner, [next(iter(session.rows))])
        await self.hass.auth.async_update_user(self.admin, group_ids=[GROUP_ID_USER])
        with self.assertRaisesRegex(RouterError, "revocata"):
            await self.controller._authorize_mutation(self.owner, session)

    async def interleave(self, kind, phase, during):
        """Run `during` while a preparation is suspended in the given real await."""
        await self.set_options(enable_manual_send=True, verified_send=True)
        await self.controller.load(self.owner)
        session = self.controller.sessions[id(self.owner)]
        key = next(k for k, v in session.rows.items() if v["uid"] == 10)
        runtime = self.entry.runtime_data
        entered, release = asyncio.Event(), asyncio.Event()
        if phase == "authorize":
            target, name = self.controller, "authorize"
        elif kind == "send":
            target, name = runtime.budget, "status"
        else:
            target, name = runtime, "deletion_status"
        original = getattr(target, name)

        async def paused(*args):
            result = await original(*args)
            if not entered.is_set():
                entered.set()
                await release.wait()
            return result

        with patch.object(target, name, paused):
            if kind == "send":
                pending = self.controller.prepare_send(self.owner, TARGET, "lab", None)
            else:
                pending = self.controller.prepare_delete(self.owner, [key])
            task = asyncio.create_task(pending)
            await asyncio.wait_for(entered.wait(), 5)
            during(session)
            release.set()
            with self.assertRaisesRegex(RouterError, "superata"):
                await asyncio.wait_for(task, 5)
        self.assertIsNone(session.intent)
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

    @staticmethod
    def newer(session):
        session.generation += 1

    async def test_send_superseded_during_authorisation(self):
        await self.interleave("send", "authorize", self.newer)

    async def test_delete_superseded_during_authorisation(self):
        await self.interleave("delete", "authorize", self.newer)

    async def test_delete_superseded_during_ledger_read(self):
        await self.interleave("delete", "storage", self.newer)

    async def test_send_refused_when_confirmation_started(self):
        await self.interleave("send", "storage", lambda s: setattr(s, "in_flight", True))

    async def test_invalid_delete_selections(self):
        await self.controller.load(self.owner)
        key = next(iter(self.controller.sessions[id(self.owner)].rows))
        for keys in (None, [], [key] * 11, [1], ["unknown"], [key, key]):
            with self.assertRaisesRegex(RouterError, "Selezione"):
                await self.controller.prepare_delete(self.owner, keys)
        self.assertIsNotNone((await self.controller.prepare_delete(self.owner, [key]))["token"])
        self.assertEqual(self.mock.deletes, [])

    async def test_reply_refused_for_unknown_key_and_outgoing_row(self):
        await self.set_options(enable_manual_send=True, verified_send=True)
        await self.controller.load(self.owner)
        rows = self.controller.sessions[id(self.owner)].rows
        outgoing = next(k for k, v in rows.items() if v["direction"] == "outgoing")
        for key in ("unknown", outgoing):
            with self.assertRaisesRegex(RouterError, "Mittente"):
                await self.controller.prepare_send(self.owner, TARGET, "lab", key)
        self.assertEqual(self.mock.sends, [])


class NotifyTests(RealCorePanelTests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.start_frontend()
        await self.configure()

    def entity(self):
        return self.entry.runtime_data.notify_entities[-1]

    async def notify(self, message="Synthetic notify", context=None, **extra):
        await self.hass.services.async_call(
            "notify", "send_message", {"entity_id": self.entity().entity_id, "message": message, **extra},
            blocking=True, context=context)

    async def verify(self):
        await self.set_options(verified_send=True)
        budget = integration._state(self.hass)["budget"]
        budget._clock = budget._monotonic = lambda: 100000.0
        if await budget.clock_hold_seconds():
            budget._clock = budget._monotonic = lambda: 186400.0

    async def test_unverified_entity_is_unavailable_and_sends_nothing(self):
        self.assertFalse(self.entity().available)
        self.assertEqual(self.hass.states.get(self.entity().entity_id).state, "unavailable")
        with self.assertRaises(HomeAssistantError) as translated:
            await self.entity().async_send_message("x")
        self.assertEqual(translated.exception.translation_key, "notify_other")
        self.assertEqual(self.mock.sends, [])

    async def test_admin_context_sends_once_and_title_is_refused(self):
        await self.verify()
        self.assertTrue(self.entity().available)
        with self.assertRaises(HomeAssistantError) as rejected:
            await self.notify(title="No")
        self.assertEqual(rejected.exception.translation_key, "notify_title")
        self.assertEqual(self.mock.sends, [])
        await self.notify(context=Context(user_id=(await self.user("admin")).id))
        self.assertEqual(self.mock.sends, [(TARGET, "Synthetic notify")])

    async def test_unknown_user_context_is_refused(self):
        await self.verify()
        entity = self.entity()
        entity.async_set_context(Context(user_id="synthetic-unknown"))
        with self.assertRaises(HomeAssistantError) as translated:
            await entity.async_send_message("x")
        self.assertEqual(translated.exception.translation_key, "notify_other")
        self.assertEqual(self.mock.sends, [])

    async def test_denied_login_latches_entity_and_revokes_sending(self):
        await self.verify()
        entity = self.entity()
        client = self.entry.runtime_data.client
        client.password = "synthetic wrong"
        with self.assertRaises(HomeAssistantError) as translated:
            await entity.async_send_message("x")
        self.assertEqual(translated.exception.translation_key, "notify_auth")
        await self.hass.async_block_till_done()
        self.assertFalse(entity.available)
        self.assertFalse(self.entry.options["verified_send"])
        self.assertEqual(self.mock.sends, [])

    async def test_send_disabled_creates_no_entity(self):
        await self.set_options(enable_send=False)
        self.assertEqual(self.entry.runtime_data.notify_entities, [])


    async def test_notify_translated_uncertain_and_preflight_errors(self):
        await self.verify()
        entity = self.entity()
        for error, key in (
            (SendUncertain("uncertain"), "notify_uncertain"),
            (SendPreflightError("blocked", "quota"), "notify_quota"),
            (SendPreflightError("blocked", "quota", wait_seconds=17), "notify_quota"),
            (SendPreflightError("blocked", "quota", wait_seconds="PRIVATE_CANARY"), "notify_quota"),
            (SendPreflightError("blocked", "session_margin"), "notify_session_margin"),
            (SendPreflightError("blocked", "session_margin_reserved"), "notify_session_margin_reserved"),
            (SendPreflightError("blocked", "reply_changed"), "notify_reply_changed"),
            (SendPreflightError("blocked", "block_time"), "notify_block_time"),
            (SendPreflightError("unknown reason", "PRIVATE_CANARY"), "notify_failed"),
            (SendPreflightError("malformed reason", None), "notify_failed"),
            (SendUncertainAuth("uncertain auth"), "notify_uncertain_auth"),
        ):
            with patch.object(entity.runtime, "send_sms", new=AsyncMock(side_effect=error)):
                with self.assertRaises(HomeAssistantError) as caught:
                    await entity.async_send_message("Synthetic")
                self.assertEqual(caught.exception.translation_domain, integration.DOMAIN)
                self.assertEqual(caught.exception.translation_key, key)
                if key == "notify_quota":
                    self.assertEqual(caught.exception.translation_placeholders, {"wait_seconds": str(error.wait_seconds) if error.wait_seconds is not None else "—"})
            self.assertEqual(self.mock.sends, [])
        original_runtime = entity.runtime
        self.assertFalse(entity.available)
        self.assertFalse(self.entry.options["verified_send"])
        await self.hass.async_block_till_done()
        self.assertTrue(original_runtime._retired)
        self.assertIsNot(self.entry.runtime_data, original_runtime)
        self.assertEqual(self.entry.state.value, "loaded")
        self.assertFalse(self.entry.options["verified_send"])
        self.assertFalse(self.entity().available)
        self.assertEqual(self.mock.sends, [])


if __name__ == "__main__":
    unittest.main()
