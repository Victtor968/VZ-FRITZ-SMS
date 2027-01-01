"""Capacity, proven not-started diagnostics and retained uncertain risk.

Synthetic data only: real SQLite ledgers and the existing loopback TLS fixture.
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import Mock, PropertyMock, patch

from aiohttp import web

from custom_components import vz_fritz_sms as sms
from custom_components.vz_fritz_sms import config_flow as cf
from custom_components.vz_fritz_sms import panel_api
from custom_components.vz_fritz_sms.router import (
    PREFLIGHT_REASONS, JournalCapacityError, RouterError, RouterUnavailableError,
    SendPreflightError, journal_fields,
)
from tests import test_council_checkpoints as ck
from tests.test_protocol import PASSWORD, SECRET, TARGET
from tests.test_selective_delete import row

CANARY = "CANARY-PRIVATE-TEXT"
OTHER_BOOT = "11111111-2222-3333-4444-555555555555"


class FaultRouter(ck.JournalRouter):
    """JournalRouter with an explicit HTTP 500 for selected requests."""

    def __init__(self):
        super().__init__()
        self.fail = lambda path, fields: False

    async def handle(self, request):
        fields = dict(await request.post()) if request.method == "POST" else dict(request.query)
        if request.path == "/garbled":
            self.calls.append((request.path, fields))
            return web.Response(text="{not json", content_type="application/json")
        if self.fail(request.path, fields):
            self.calls.append((request.path, fields))
            return web.Response(status=500)
        return await super().handle(request)


def rows(count, **extra):
    return [dict(row(i), **extra) for i in range(1, count + 1)]


class Harness(unittest.IsolatedAsyncioTestCase):
    """Borrow the checkpoint fixture without re-running its tests."""
    asyncTearDown = ck.Checkpoints.asyncTearDown
    native = ck.Checkpoints.native
    queued = ck.Checkpoints.queued
    demote = ck.Checkpoints.demote
    pages = ck.Checkpoints.pages
    no_mutation = ck.Checkpoints.no_mutation

    async def asyncSetUp(self):
        with patch.object(ck, "JournalRouter", FaultRouter):
            await ck.Checkpoints.asyncSetUp(self)
        self.hass.config.language = "it"
        self.hass.config_entries = Mock()
        self.hass.config_entries.async_get_entry.return_value = self.entry
        self.entry.async_start_reauth = Mock()
        auth = dict(host="192.168.10.3", certificate_sha256="f" * 64, username="synthetic",
                    password=PASSWORD, token=SECRET)
        self.entry.data.update(auth)
        self.runtime.data.update(auth)
        self.wall = 10000
        self.b._clock = self.b._monotonic = lambda: self.wall
        self.enterContext(patch.object(cf.VZFritzSMSOptions, "config_entry",
                                       new_callable=PropertyMock, return_value=self.entry))

    def options_flow(self):
        flow = cf.VZFritzSMSOptions()
        flow.hass = self.hass
        for name in ("async_show_form", "async_show_menu", "async_create_entry", "async_abort"):
            self.enterContext(patch.object(flow, name, new=lambda **kw: kw))
        return flow

    def unverified(self):
        self.entry.options["verified_send"] = self.runtime.options["verified_send"] = False

    def elapse(self):
        """Advance the durable quota clock beyond the one minute spacing."""
        self.wall += 61

    def stored(self):
        if not self.b.path.is_file():
            return []
        with closing(sqlite3.connect(self.b.path)) as db:
            return db.execute("SELECT id,at,state FROM attempts ORDER BY id").fetchall()

    async def attempt(self, outcome):
        ident = await self.b.reserve()
        if outcome != "reserved":
            await self.b.settle(ident, outcome)
        self.wall += 61
        return ident

    def send_posts(self):
        return self.pages().count("smsSendMsg")


class JournalCapacity(Harness):
    def test_type_separates_capacity_from_malformed(self):
        self.assertEqual(len(journal_fields(rows(100))), 100)
        with self.assertRaises(JournalCapacityError):
            journal_fields(rows(101))
        for malformed in (None, {}, "x" * 101, [{"unexpected": True}]):
            with self.assertRaises(RouterError) as caught:
                journal_fields(malformed)
            self.assertNotIsInstance(caught.exception, JournalCapacityError)

    async def load_through_websocket(self):
        connection = Mock(user=self.user, subscriptions={})
        await panel_api.respond(self.panel, connection, {"id": 7}, "load")
        return connection

    async def test_panel_load_fixed_code_without_data_or_operations(self):
        self.mock.rows = rows(101, text=CANARY)
        connection = await self.load_through_websocket()
        connection.send_result.assert_not_called()
        connection.send_error.assert_called_once_with(
            7, "sms_capacity_exceeded",
            "Registro SMS oltre la capacità gestita: usa l’interfaccia nativa FRITZ!Box.")
        self.assertNotIn(CANARY, str(connection.mock_calls))
        self.assertEqual(self.panel.sessions, {})
        self.assertEqual(self.pages(), ["smsList"])
        self.assertFalse(self.mock.auth)
        self.no_mutation()
        self.assertEqual(self.stored(), [])
        self.assertEqual((await self.ledger.status())["generation"], 0)

    async def test_panel_load_positive_and_ordinary_error_stays_generic(self):
        self.mock.rows = rows(100)
        connection = await self.load_through_websocket()
        connection.send_error.assert_not_called()
        self.assertEqual(len(connection.send_result.call_args.args[1]["messages"]), 100)
        self.mock.rows = [{"unexpected": CANARY}]
        connection = await self.load_through_websocket()
        self.assertEqual(connection.send_error.call_args.args[1], "sms_unavailable")
        self.assertNotIn(CANARY, str(connection.mock_calls))

    async def test_revoked_during_read_learns_nothing_about_capacity(self):
        self.mock.rows = rows(101)

        def revoke(fields):
            if fields.get("page") == "smsList":
                self.demote()

        self.mock.after = revoke
        connection = await self.load_through_websocket()
        self.assertEqual(connection.send_error.call_args.args[1], "sms_unavailable")
        self.assertEqual(self.pages(), ["smsList"])  # The oversize journal really was read.
        self.assertFalse(self.user.is_admin)
        self.assertEqual(self.panel.sessions, {})
        self.no_mutation()

    async def test_native_read_views_name_the_cause(self):
        self.native()
        self.mock.rows = rows(101, text=CANARY)
        for step in ("journal", "received", "sent", "other", "delete_select", "reply_select"):
            self.mock.calls.clear()
            result = await getattr(self.options_flow(), "async_step_" + step)()
            self.assertEqual(result, {"reason": "journal_capacity_exceeded"}, step)
            self.assertEqual(self.pages(), ["smsList"], step)
        self.no_mutation()
        self.assertEqual(self.stored(), [])

    async def test_confirmations_prepared_earlier_never_mutate_after_growth(self):
        snapshot = journal_fields(self.mock.rows, full_snapshot=True)
        previous = await self.ledger.status()
        self.mock.rows = rows(101)
        result = await self.runtime.delete_selected(snapshot, [1], previous)
        self.assertEqual((result["status"], result["confirmed"]), ("unavailable", 0))
        with self.assertRaises(SendPreflightError) as caught:
            await self.runtime.send_manual(TARGET, "LAB", (None, "none"))
        self.assertEqual(caught.exception.reason, "journal_full")
        self.no_mutation()
        self.assertEqual(await self.ledger.status(), previous)


class VerificationOutcome(Harness):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.unverified()

    async def open(self):
        flow = self.options_flow()
        self.assertEqual((await flow.async_step_verify())["step_id"], "verify")
        return flow

    async def submit(self, flow=None):
        flow = flow or await self.open()
        return flow, await flow.async_step_verify({"confirm": True})

    async def rejected(self, key, flow=None):
        flow, result = await self.submit(flow)
        self.assertEqual(result.get("errors"), {"base": key})
        self.assertEqual(self.send_posts(), 0)
        self.assertEqual(self.mock.sends, [])
        calls = list(self.mock.calls)
        self.assertEqual((await flow.async_step_verify({"confirm": True}))["reason"], "test_reopen")
        self.assertEqual(self.mock.calls, calls)

    async def test_full_journal_is_explicit_then_quota_then_normal_path(self):
        self.mock.rows = rows(100)
        await self.rejected("test_not_started_journal_full")
        self.assertEqual(self.pages(), ["smsList"])
        self.assertEqual([state for _, _, state in self.stored()], ["not_started"])
        self.mock.rows = rows(99)
        await self.rejected("test_not_started_quota")
        self.elapse()
        _, result = await self.submit()
        self.assertIs(result["data"]["verified_send"], True)
        self.assertEqual(self.mock.sends, ["VZ FRITZ SMS: test autorizzato"])
        self.assertEqual((await self.b.status())["last_outcome"], "router_accepted")

    async def test_journal_not_obtained_is_not_called_unreadable(self):
        self.mock.fail = lambda path, fields: fields.get("page") == "smsList"
        await self.rejected("test_not_started_journal_unavailable")
        self.mock.fail = lambda path, fields: False
        self.mock.rows = [{"unexpected": True}]
        self.elapse()
        await self.rejected("test_not_started_journal_unreadable")

    async def test_login_transport_failure_versus_other_login_refusal(self):
        self.mock.fail = lambda path, fields: path == "/login_sid.lua"
        await self.rejected("test_not_started_connection")
        self.mock.fail = lambda path, fields: False
        self.mock.mode = "blocked"
        self.elapse()
        await self.rejected("test_not_started_block_time")
        self.entry.async_start_reauth.assert_not_called()

    async def test_rejected_credentials_revoke_and_are_proven_not_started(self):
        self.mock.mode = "bad_login"
        await self.rejected("test_not_started_auth")
        self.entry.async_start_reauth.assert_called_once_with(self.hass)
        self.assertFalse(self.runtime.active)

    async def test_clock_hold(self):
        # Import a genuine legacy active hold before the ledger has been observed.
        from custom_components.vz_fritz_sms.budget import _CREATE,_CLOCK_CREATE,_MARKER,_QUOTA_CREATE,_TIME_CREATE
        with closing(sqlite3.connect(self.b.path)) as db,db:
            db.execute(_CREATE);db.execute(_CLOCK_CREATE)
            db.execute("INSERT INTO attempts(at,state) VALUES (?,'router_accepted')",(self.wall,))
            db.execute('INSERT INTO clock_guard VALUES (1,?,?,?,?,?)',(OTHER_BOOT,self.wall,self.wall,self.wall+86400,1))
            db.execute("UPDATE sqlite_sequence SET seq=2 WHERE name='attempts'")
            db.execute('DROP TABLE clock_guard')
            db.execute(_QUOTA_CREATE);db.execute(_TIME_CREATE)
            db.execute('INSERT INTO quota_time VALUES(1,0)')
            db.execute('INSERT INTO quota_clock VALUES(1,?,?,?,?,?,?)',(OTHER_BOOT,self.wall,0,86400,0,0))
            db.execute('PRAGMA user_version=4')
        self.b.marker.write_bytes(_MARKER)
        flow=self.options_flow()
        await flow.async_step_verify()
        before = self.stored()
        blocked = await flow.async_step_verify()
        self.assertEqual(blocked["step_id"], "verify_wait")
        self.assertEqual(blocked["menu_options"], ["init"])
        self.assertEqual(blocked["description_placeholders"], {"wait_minutes": "1440"})
        self.assertNotIn("errors", blocked)
        self.assertEqual((await flow.async_step_verify({"confirm": True}))["reason"], "test_reopen")
        self.assertEqual(self.stored(), before)
        self.assertEqual(self.mock.calls, [])
        self.assertEqual(self.mock.sends, [])
        self.assertEqual(self.send_posts(), 0)
        initial = self.options_flow()
        self.wall += 61
        waiting = await initial.async_step_verify()
        self.assertEqual(waiting["step_id"], "verify_wait")
        self.assertEqual(waiting["description_placeholders"], {"wait_minutes": "1439"})
        self.assertEqual(waiting["menu_options"], ["init"])
        self.assertEqual((await initial.async_step_verify_wait({"confirm": True}))["step_id"], "verify_wait")
        self.assertEqual((await initial.async_step_verify({"confirm": True}))["reason"], "test_reopen")
        self.assertEqual(self.stored(), before)
        self.assertEqual(self.mock.calls, [])
        self.wall += 86400
        reopened = await initial.async_step_verify()
        self.assertEqual(reopened["step_id"], "verify")
        self.assertIs(reopened["data_schema"]({})["confirm"], False)
        self.assertEqual(self.send_posts(), 0)
        initial = self.options_flow()
        await initial.async_step_verify()
        with patch.object(self.runtime, "send_sms", side_effect=SendPreflightError("synthetic", "clock_hold")), patch.object(self.runtime, "clock_hold_seconds", side_effect=RouterError("synthetic unavailable")):
            unavailable = await initial.async_step_verify({"confirm": True})
        self.assertEqual(unavailable["reason"], "quota_unavailable")
        self.assertEqual(self.send_posts(), 0)
        race = self.options_flow()
        await race.async_step_verify()
        with patch.object(self.runtime, "send_sms", side_effect=SendPreflightError("synthetic", "clock_hold")), patch.object(self.runtime, "clock_hold_seconds", return_value=61):
            waiting = await race.async_step_verify({"confirm": True})
        self.assertEqual(waiting["step_id"], "verify_wait")
        self.assertEqual(waiting["description_placeholders"], {"wait_minutes": "2"})
        self.assertEqual((await race.async_step_verify({"confirm": True}))["reason"], "test_reopen")
        self.assertEqual(self.send_posts(), 0)

    async def test_changed_previous_outcome_and_invalid_ledger(self):
        await self.attempt("router_accepted")
        flow = await self.open()
        await self.attempt("not_started")
        before = self.stored()
        await self.rejected("test_not_started_previous_changed", flow)
        flow = await self.open()
        self.b.marker.write_bytes(b"synthetic damage")
        await self.rejected("test_not_started_quota_store", flow)
        self.assertEqual(self.stored(), before)
        self.assertEqual(self.mock.calls, [])

    async def test_configuration_retired_after_preview(self):
        flow = await self.open()
        self.runtime.active = False
        await self.rejected("test_not_started", flow)
        self.assertEqual(self.mock.calls, [])
        self.assertEqual(self.stored(), [])

    async def test_admin_revoked_while_queued(self):
        self.native()
        flow = await self.open()
        result = await self.queued(flow.async_step_verify({"confirm": True}), self.demote)
        self.assertEqual(result["errors"], {"base": "test_not_started"})
        self.assertEqual(self.mock.calls, [])
        self.assertEqual(self.stored(), [])
        self.no_mutation()

    async def test_revoked_during_preflight_cannot_learn_journal_capacity(self):
        self.native()
        for count in (99, 100, 101):
            self.user.is_admin = True
            self.mock.rows = rows(count)
            self.mock.calls.clear()
            self.mock.after = lambda fields: self.demote() if fields.get("page") == "smsList" else None
            await self.rejected("test_not_started")
            self.assertEqual(self.pages(), ["smsList"])
            self.no_mutation()
            self.assertEqual(self.stored()[-1][2], "not_started")
            self.elapse()
        self.user.is_admin = True
        self.mock.after = lambda fields: None
        await self.rejected("test_not_started_journal_full")
        self.assertEqual([state for _, _, state in self.stored()], ["not_started"] * 4)

    async def test_revoked_during_logout_cannot_learn_journal_capacity(self):
        self.native()
        self.mock.rows = rows(100)
        self.mock.pause = "logout"
        flow = await self.open()
        import asyncio
        task = asyncio.create_task(self.submit(flow))
        try:
            await asyncio.wait_for(self.mock.reached.wait(), 5)
            self.demote()
        finally:
            self.mock.release.set()
        _, result = await asyncio.wait_for(task, 5)
        self.assertEqual(result["errors"], {"base": "test_not_started"})
        self.assertEqual(self.stored()[-1][2], "not_started")
        self.no_mutation()

    async def assert_incomplete(self, state):
        flow, result = await self.submit()
        self.assertEqual(result["errors"], {"base": "test_incomplete"})
        self.assertEqual((await self.b.status())["last_outcome"], state)
        calls = list(self.mock.calls)
        repeated = await flow.async_step_verify({"confirm": True})
        # Credential revocation changes the entry; either way nothing is replayed.
        self.assertIn(repeated["reason"], ("test_reopen", "configuration_changed"))
        self.assertEqual(self.mock.calls, calls)

    async def test_lost_reply_after_first_post_is_uncertain_not_unavailable(self):
        self.mock.fail = lambda path, fields: "apply" in fields
        await self.assert_incomplete("uncertain")
        self.assertEqual(self.send_posts(), 1)
        self.entry.async_start_reauth.assert_not_called()

    async def test_rejected_totp_after_post_is_uncertain_and_revokes(self):
        self.mock.mode = "bad_otp"
        await self.assert_incomplete("uncertain")
        self.entry.async_start_reauth.assert_called_once_with(self.hass)
        self.assertFalse(self.runtime.active)

    async def test_retired_after_acceptance_is_never_reported_as_not_started(self):
        def retire(fields):
            if "confirmed" in fields:
                self.runtime.active = False

        self.mock.after = retire
        await self.assert_incomplete("router_accepted")
        self.assertEqual(len(self.mock.sends), 1)

    async def test_manual_confirmation_uses_the_same_proven_categories(self):
        self.entry.options["verified_send"] = self.runtime.options["verified_send"] = True
        for mode, count, reason in (("normal", 100, "manual_not_started_journal_full"),
                                    ("bad_login", 1, "manual_not_started_auth")):
            self.mock.mode, self.mock.rows = mode, rows(count)
            self.elapse()
            flow = self.options_flow()
            await flow.async_step_compose()
            await flow.async_step_compose({"recipient": TARGET, "message": "LAB"})
            result = await flow.async_step_manual_confirm({"review": "LAB", "confirm": True})
            self.assertEqual(result, {"reason": reason})
        self.assertEqual(self.send_posts(), 0)


class PreflightTyping(Harness):
    async def test_status_other_than_200_is_unavailable_for_reads_too(self):
        self.mock.fail = lambda path, fields: fields.get("page") == "smsList"
        with self.assertRaises(RouterUnavailableError):
            await self.runtime.read_journal()

    async def test_uninterpretable_reply_is_malformed_not_unavailable(self):
        original = self.c.session.request

        def garbled(method, url, **kwargs):
            if (kwargs.get("data") or {}).get("page") == "smsList":
                return original(method, url.replace("/data.lua", "/garbled"), **kwargs)
            return original(method, url, **kwargs)

        with patch.object(self.c.session, "request", garbled):
            with self.assertRaises(RouterError) as caught:
                await self.runtime.read_journal()
            self.assertNotIsInstance(caught.exception, RouterUnavailableError)
            with self.assertRaises(SendPreflightError) as caught:
                await self.runtime.send_manual(TARGET, "LAB", (None, "none"))
        self.assertEqual(caught.exception.reason, "journal_unreadable")
        self.no_mutation()

    async def test_manual_retired_before_confirmation_stays_generic_not_started(self):
        flow = self.options_flow()
        await flow.async_step_compose()
        await flow.async_step_compose({"recipient": TARGET, "message": "LAB"})
        self.runtime.active = False
        result = await flow.async_step_manual_confirm({"review": "LAB", "confirm": True})
        self.assertEqual(result, {"reason": "manual_not_started"})
        self.assertEqual(self.mock.calls, [])
        self.assertEqual(self.stored(), [])

    def test_every_category_is_translated_identically(self):
        base = Path(sms.__file__).parent
        strings, english, italian = (json.loads((base / name).read_text(encoding="utf-8"))["options"]
                                     for name in ("strings.json", "translations/en.json", "translations/it.json"))
        self.assertEqual(strings, english)
        errors = {cf.not_started_key("test_not_started", SendPreflightError("x", r)) for r in PREFLIGHT_REASONS}
        aborts = {cf.not_started_key("manual_not_started", SendPreflightError("x", r)) for r in PREFLIGHT_REASONS}
        for catalogue in (english, italian):
            self.assertLessEqual(errors | {"test_not_started_auth"}, set(catalogue["error"]))
            self.assertLessEqual(aborts | {"manual_not_started_auth", "journal_capacity_exceeded"},
                                 set(catalogue["abort"]))


class RetainedRisk(Harness):
    async def uncertain_then_not_started(self):
        first = await self.attempt("uncertain")
        second = await self.attempt("not_started")
        status = await self.b.status()
        self.assertEqual((status["attempt_id"], status["last_outcome"], status["review_outcome"]),
                         (second, "not_started", "uncertain"))
        return first, second

    async def test_stale_projection_rejected_then_exact_pair_accepted(self):
        first, second = await self.uncertain_then_not_started()
        before = self.stored()
        for stale in ((second, "not_started"), (first, "uncertain"), (None, "none")):
            with self.assertRaises(SendPreflightError) as caught:
                await self.b.reserve(stale)
            self.assertEqual(caught.exception.reason, "previous_changed")
            self.assertEqual(self.stored(), before)
        third = await self.b.reserve((second, "uncertain"))
        self.assertEqual(self.stored()[:2], before)
        self.assertEqual(self.stored()[2], (third, self.wall, "reserved"))

    async def test_older_interrupted_reservation_remains_a_risk(self):
        await self.attempt("reserved")
        await self.attempt("router_accepted")
        status = await self.b.status()
        self.assertEqual((status["last_outcome"], status["review_outcome"]),
                         ("router_accepted", "uncertain"))

    async def test_native_previews_show_risk_not_only_the_last_row(self):
        await self.uncertain_then_not_started()
        self.unverified()
        flow = self.options_flow()
        form = await flow.async_step_verify()
        self.assertEqual(form["step_id"], "verify_uncertain")
        self.assertEqual("⚠", form["description_placeholders"]["previous"])
        self.entry.options["verified_send"] = self.runtime.options["verified_send"] = True
        flow = self.options_flow()
        await flow.async_step_compose()
        form = await flow.async_step_compose({"recipient": TARGET, "message": "LAB"})
        self.assertEqual(form["step_id"], "manual_confirm_uncertain")
        self.assertEqual("⚠", form["description_placeholders"]["previous"])
        result = await flow.async_step_manual_confirm({"review": "LAB", "confirm": True})
        self.assertEqual(result, {"reason": "manual_accepted"})
        self.assertEqual(self.mock.sends, ["LAB"])

    async def test_panel_preview_shows_risk_and_binds_it(self):
        await self.uncertain_then_not_started()
        await self.panel.load(self.owner)
        preview = await self.panel.prepare_send(self.owner, TARGET, "LAB", None)
        self.assertEqual(preview["previous"], "uncertain")
        result = await self.panel.confirm_send(self.owner, preview["token"], True)
        self.assertEqual(result["status"], "router_accepted")
        self.assertEqual([state for _, _, state in self.stored()],
                         ["uncertain", "not_started", "router_accepted"])

    async def test_notify_needs_no_consent_and_keeps_quota(self):
        await self.uncertain_then_not_started()
        await self.notify.async_send_message("LAB")
        self.assertEqual(self.mock.sends, ["LAB"])
        with self.assertRaises(sms.HomeAssistantError) as caught:
            await self.notify.async_send_message("LAB")
        self.assertEqual(caught.exception.translation_key, "notify_quota")
        self.assertEqual(self.mock.sends, ["LAB"])

    async def test_retention_limit_of_the_projection(self):
        """Expired attempts stop consuming quota, but unresolved risk is retained."""
        first = await self.attempt("uncertain")
        known = await self.attempt("router_accepted")
        self.wall += 86400
        self.assertEqual((await self.b.status())["review_outcome"], "uncertain")
        latest = await self.attempt("not_started")
        self.assertGreater(latest, known)
        status = await self.b.status()
        self.assertEqual((status["last_outcome"], status["review_outcome"]), ("not_started", "uncertain"))
        self.assertEqual([(i, state) for i, _, state in self.stored()], [(first, "uncertain"), (latest, "not_started")])


if __name__ == "__main__":
    unittest.main()
