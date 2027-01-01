"""LAB only. Exercise Runtime, panel and Notify against the existing TLS fixture."""
import asyncio
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import web
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError, Unauthorized

from custom_components import vz_fritz_sms as sms
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.notify import FritzSMSNotify, POLICY_CONTROL
from custom_components.vz_fritz_sms.panel_api import PanelController
from custom_components.vz_fritz_sms.router import (
    RouterError, SendPreflightError, SendUncertain, deletion_index, journal_fields,
)
from tests import test_transaction_boundaries as fixtures
from tests.test_selective_delete import row


class JournalRouter(fixtures.PausingRouter):
    def __init__(self):
        super().__init__()
        self.pause = "none"
        self.rows = [row(1)]
        self.deletes = []
        self.after = lambda fields: None

    async def handle(self, request):
        fields = dict(await request.post()) if request.method == "POST" else {}
        if fields.get("page") == "smsList":
            self.calls.append((request.path, fields))
            assert self.auth
            if "delete" in fields:
                uid = int(fields["messageId"])
                self.deletes.append(uid)
                self.rows = [r for r in self.rows if r["uid"] != uid]
                result = web.json_response({"data": {"delete": "ok"}})
            else:
                result = web.json_response({"data": {"smsListData": {"messages": self.rows}}})
        else:
            result = await super().handle(request)
        self.after(fields)
        return result


class Checkpoints(unittest.IsolatedAsyncioTestCase):
    asyncTearDown = fixtures.BoundaryTests.asyncTearDown

    async def asyncSetUp(self):
        with patch.object(fixtures, "PausingRouter", JournalRouter):
            await fixtures.BoundaryTests.asyncSetUp(self)
        self.user = SimpleNamespace(id="actor", is_active=True, is_admin=True,
                                    permissions=SimpleNamespace(check_entity=Mock(return_value=True)))
        self.hass = SimpleNamespace(
            loop=asyncio.get_running_loop(), data={},
            auth=SimpleNamespace(async_get_user=AsyncMock(return_value=self.user)),
            config=SimpleNamespace(path=lambda *parts: str(Path(self.tmp.name, parts[-1]))),
        )
        self.entry = SimpleNamespace(
            entry_id="lab", data={"target": fixtures.TARGET}, modified_at=1, disabled_by=None,
            options=dict(enable_send=True, verified_send=True, enable_manual_send=True,
                         enable_read=True, enable_delete=True),
        )
        self.runtime = self.entry.runtime_data = sms.Runtime(self.entry, self.c, self.b, self.hass)
        self.runtime.active = True
        state = sms._state(self.hass)
        state["entries"]["lab"] = self.entry
        self.ledger = state["delete_ledger"]
        self.panel = PanelController(self.hass)
        self.now = 0
        self.panel.clock = lambda: self.now
        self.owner = SimpleNamespace(user=self.user, subscriptions={})
        self.addCleanup(self.panel.retire_runtime, self.runtime)
        self.notify = FritzSMSNotify(self.entry)
        self.notify.hass = self.hass
        self.notify.entity_id = "notify.lab"
        self.notify.async_set_context(Context(user_id=self.user.id))

    def native(self):
        token = sms.current_request.set({sms.KEY_HASS_USER: self.user})
        self.addCleanup(sms.current_request.reset, token)

    async def queued(self, operation, revoke):
        async with self.c._lock:
            task = asyncio.create_task(operation)
            async with asyncio.timeout(3):
                while not self.c._lock._waiters:
                    if task.done():
                        self.fail("operation did not reach router lock")
                    await asyncio.sleep(0)
            revoke()
        return await asyncio.wait_for(task, 5)

    def demote(self):
        self.user.is_admin = False

    def pages(self):
        return [d["page"] for _, d in self.mock.calls if "page" in d]

    def no_mutation(self):
        self.assertNotIn("smsSendMsg", self.pages())
        self.assertEqual(self.mock.sends, [])
        self.assertEqual(self.mock.deletes, [])

    async def test_native_queued_send_read_delete_and_verification(self):
        self.native()
        snapshot = journal_fields(self.mock.rows, full_snapshot=True)
        for operation in (self.runtime.read_journal(),
                          self.runtime.send_manual(fixtures.TARGET, "LAB", (None, "none"))):
            self.user.is_admin = True
            with self.assertRaises(RouterError):
                await self.queued(operation, self.demote)
        self.user.is_admin = True
        prior = await self.ledger.status()
        result = await self.queued(self.runtime.delete_selected(snapshot, [1], prior), self.demote)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(await self.ledger.status(), prior)
        self.user.is_admin = True
        self.entry.options["verified_send"] = self.runtime.options["verified_send"] = False
        with self.assertRaises(RouterError):
            await self.queued(self.runtime.send_sms("LAB", test=True, expected_previous=(None, "none")), self.demote)
        self.assertEqual(self.mock.calls, [])
        self.assertEqual((await self.b.status())["last_outcome"], "none")
        self.no_mutation()

    async def test_native_delete_positive(self):
        self.native()
        snapshot = await self.runtime.read_journal(full_snapshot=True)
        result = await self.runtime.delete_selected(snapshot, [1], await self.ledger.status())
        self.assertEqual(result["confirmed"], 1)
        self.assertEqual(self.mock.deletes, [1])
        self.assertEqual(self.mock.rows, [])
        self.assertEqual(self.pages(), ["smsList"] * 5)

    async def test_queued_notify_uses_original_actor_and_current_control(self):
        self.demote()
        def revoke():
            self.user.permissions.check_entity.return_value = False
            self.notify.async_set_context(Context())
        with self.assertRaises(HomeAssistantError):
            await self.queued(self.notify.async_send_message("LAB"), revoke)
        self.user.permissions.check_entity.assert_called_with("notify.lab", POLICY_CONTROL)
        self.assertEqual(self.mock.calls, [])
        self.no_mutation()

    async def test_ordinary_notify(self):
        self.demote()
        await self.notify.async_send_message("LAB")
        self.user.permissions.check_entity.assert_called_with("notify.lab", POLICY_CONTROL)
        self.assertEqual(self.mock.sends, ["LAB"])
        self.assertEqual(self.pages(), ["smsList"] + ["smsSendMsg"] * 3)

    async def test_userless_automation_with_99_rows(self):
        self.notify.async_set_context(Context(parent_id="automation"))
        self.mock.rows = [row(i) for i in range(1, 100)]
        await self.notify.async_send_message("LAB")
        self.assertEqual(self.mock.sends, ["LAB"])
        self.assertEqual(self.pages(), ["smsList"] + ["smsSendMsg"] * 3)
        self.assertEqual(self.mock.deletes, [])

    async def test_ws_queued_load_revoked_before_login(self):
        with self.assertRaises(Unauthorized):
            await self.queued(self.panel.load(self.owner), self.demote)
        self.assertEqual(self.panel.sessions, {})
        self.assertEqual(self.mock.calls, [])
        self.no_mutation()

    async def intent(self):
        await self.panel.load(self.owner)
        preview = await self.panel.prepare_send(self.owner, fixtures.TARGET, "LAB", None)
        self.mock.calls.clear()
        return self.panel.confirm_send(self.owner, preview["token"], True)

    async def test_ws_t299_no_reservation_or_io(self):
        operation = await self.intent()
        self.now = 299
        result = await operation
        self.assertEqual((result["status"], result["reason"]), ("not_started", "session_margin"))
        self.assertEqual(self.mock.calls, [])
        self.assertEqual((await self.b.status())["last_outcome"], "none")
        self.no_mutation()

    async def test_ws_margin_exact_boundary(self):
        operation = await self.intent()
        self.now = 200
        result = await operation
        self.assertEqual((result["status"], result["reason"]), ("not_started", "session_margin"))
        self.assertIsNone((await self.b.status())["attempt_id"])
        self.assertEqual(self.mock.calls, [])
        operation = await self.intent()
        self.now = 399
        self.assertEqual((await operation)["status"], "router_accepted")
        self.assertEqual(self.mock.sends, ["LAB"])
        self.assertEqual((await self.b.status())["attempt_id"], 1)

    async def test_ws_margin_lost_during_preflight(self):
        operation = await self.intent()
        def advance(fields):
            if fields.get("page") == "smsList":
                self.now = 299
        self.mock.after = advance
        result = await operation
        self.assertEqual((result["status"], result["reason"]), ("not_started", "session_margin_reserved"))
        self.assertEqual(self.pages(), ["smsList"])
        self.assertEqual((await self.b.status())["last_outcome"], "not_started")
        self.assertEqual((await self.b.status())["attempt_id"], 1)
        self.no_mutation()

    async def test_ws_expiry_after_apply_is_durable(self):
        operation = await self.intent()
        def expire(fields):
            if "apply" in fields:
                self.now = 301
        self.mock.after = expire
        self.assertEqual((await operation)["status"], "uncertain")
        self.assertEqual(self.pages(), ["smsList", "smsSendMsg"])
        self.assertEqual(self.mock.sends, [])
        reopened = AttemptBudget(Path(self.tmp.name, "attempts.db"))
        self.assertEqual((await reopened.status())["last_outcome"], "uncertain")

    async def test_native_revocation_after_second_apply_stops_before_otp_info(self):
        self.native()
        def revoke(fields):
            if "second_apply" in fields:
                self.demote()
        self.mock.after = revoke
        with self.assertRaises(SendUncertain):
            await self.runtime.send_manual(fixtures.TARGET, "LAB", (None, "none"))
        self.assertEqual(self.pages(), ["smsList", "smsSendMsg", "smsSendMsg"])
        self.assertEqual(sum("tfa_googleauth_info" in d for _, d in self.mock.calls), 1)
        self.assertEqual(self.mock.sends, [])
        self.assertEqual((await self.b.status())["last_outcome"], "uncertain")

    async def test_full_notify_no_apply_or_eviction(self):
        self.mock.rows = [row(i) for i in range(1, 101)]
        with self.assertRaises(HomeAssistantError) as translated:
            await self.notify.async_send_message("LAB")
        self.assertEqual(translated.exception.translation_key, "notify_journal_full")
        self.assertEqual(self.pages(), ["smsList"])
        self.assertEqual(len(self.mock.rows), 100)
        self.no_mutation()

    async def test_unreadable_manual_journal(self):
        self.native()
        self.mock.rows = [{"unexpected": True}]
        with self.assertRaisesRegex(SendPreflightError, "illeggibile"):
            await self.runtime.send_manual(fixtures.TARGET, "LAB", (None, "none"))
        self.assertEqual(self.pages(), ["smsList"])
        self.no_mutation()

    async def test_reply_uses_one_fresh_snapshot(self):
        self.native()
        digest = deletion_index(journal_fields(self.mock.rows, full_snapshot=True))[1]
        await self.runtime.send_manual(fixtures.TARGET, "LAB", (None, "none"), (1, digest))
        self.assertEqual(self.pages(), ["smsList"] + ["smsSendMsg"] * 3)
        self.assertEqual(self.mock.sends, ["LAB"])

    async def test_native_revocation_after_delete_blocks_readback_and_next_uid(self):
        self.native()
        self.mock.rows.append(row(2))
        snapshot = journal_fields(self.mock.rows, full_snapshot=True)
        def revoke(fields):
            if "delete" in fields:
                self.demote()
        self.mock.after = revoke
        result = await self.runtime.delete_selected(snapshot, [1, 2], await self.ledger.status())
        self.assertEqual(self.pages(), ["smsList"] * 3)
        self.assertEqual(self.mock.deletes, [1])
        self.assertEqual(self.mock.rows, [row(2)])
        self.assertEqual(result, dict(status="uncertain", confirmed=0, uncertain=1, remaining=1))
        self.assertEqual((await self.ledger.status())["status"], "uncertain")

    async def test_notify_demoted_after_otp_no_final_request(self):
        self.demote()
        def revoke(fields):
            if "tfa_active" in fields:
                self.user.permissions.check_entity.return_value = False
        self.mock.after = revoke
        with self.assertRaises(HomeAssistantError):
            await self.notify.async_send_message("LAB")
        self.assertTrue(any("tfa_active" in d for _, d in self.mock.calls))
        self.assertFalse(any("confirmed" in d for _, d in self.mock.calls))
        self.assertEqual(self.mock.sends, [])
        self.assertEqual((await self.b.status())["last_outcome"], "uncertain")

    async def test_ws_delete_insufficient_margin(self):
        key = (await self.panel.load(self.owner))["messages"][0]["key"]
        preview = await self.panel.prepare_delete(self.owner, [key])
        self.mock.calls.clear()
        self.now = 299
        result = await self.panel.confirm_delete(self.owner, preview["token"], True)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(self.mock.calls, [])
        self.no_mutation()

    async def test_ws_full_after_preview_does_not_use_stale_count(self):
        operation = await self.intent()
        self.mock.rows = [row(i) for i in range(1, 101)]
        result = await operation
        self.assertEqual(result["status"], "not_started")
        self.assertIn("pieno", result["message"])
        self.assertEqual(self.pages(), ["smsList"])
        self.no_mutation()
