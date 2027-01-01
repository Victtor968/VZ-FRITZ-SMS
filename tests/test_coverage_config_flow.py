"""Flow decisions and effects at the HA form and router boundaries."""
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, PropertyMock, patch

import voluptuous as vol
try:
    from probatio.error import MultipleInvalid as ProbatioInvalid
except ImportError:
    ProbatioInvalid = vol.Invalid

from custom_components import vz_fritz_sms as sms
from custom_components.vz_fritz_sms import config_flow as cf
from custom_components.vz_fritz_sms.router import journal_fields
from tests import test_lifecycle_regression as fixtures
from tests.test_protocol import make_tls, SECRET, TARGET, PASSWORD
from tests.test_selective_delete import row


def fields(**kwargs):
    """Expose HA result arguments without starting a flow manager."""
    return kwargs


class FlowCases(unittest.IsolatedAsyncioTestCase):
    make_entry = fixtures.LifecycleRegressions.make_entry

    async def asyncSetUp(self):
        await fixtures.LifecycleRegressions.asyncSetUp(self)
        self.hass.config.language = "en"
        self.entry.options.update(enable_manual_send=True, enable_delete=True)
        self.client.send_sms = AsyncMock()
        self.client.delete_selected = AsyncMock()
        self.state = sms._state(self.hass)
        self.runtime = sms.Runtime(self.entry, self.client, self.state["budget"], self.hass)
        self.entry.runtime_data = self.runtime
        self.runtime.activate()
        self.enterContext(patch.object(cf.VZFritzSMSOptions, "config_entry",
                                       new_callable=PropertyMock, return_value=self.entry))
        self.flow = self.bind(cf.VZFritzSMSOptions())
        self.user = self.bind(cf.VZFritzSMSFlow())
        self.user.context = {"source": "user", "unique_id": "single-router"}
        self.factory = self.enterContext(patch.object(cf, "create_client", return_value=self.client))

    def bind(self, flow):
        flow.hass = self.hass
        for name in ("async_show_form", "async_create_entry", "async_abort"):
            self.enterContext(patch.object(flow, name, new=fields))
        return flow

    def no_writes(self):
        self.client.send_sms.assert_not_called()
        self.client.delete_selected.assert_not_called()

    def registry(self, entries):
        """Model HA's distinct unique-ID lookup and domain-wide entry list."""
        def check_unique():
            if any(entry.unique_id == self.user.context["unique_id"] for entry in entries):
                raise AssertionError("Unexpected matching unique ID in fixture")

        self.enterContext(patch.object(self.user, "_async_current_entries", return_value=entries))
        return self.enterContext(patch.object(self.user, "_abort_if_unique_id_configured",
                                              side_effect=check_unique))

    def test_pem_and_selector(self):
        _, pin = make_tls(self.tmp.name)
        pem = Path(self.tmp.name, "cert").read_text()
        self.assertEqual(cf.normalize_certificate(pem), pin.hex())
        for invalid in (None, "x" * 16001, pem + pem,
                        "-----BEGIN CERTIFICATE-----\n====\n-----END CERTIFICATE-----",
                        "-----BEGIN CERTIFICATE-----\nA\n-----END CERTIFICATE-----",
                        "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----"):
            with self.assertRaises(cf.RouterError):
                cf.normalize_certificate(invalid)
        schema = cf.features_schema()
        self.assertEqual(schema({}), {"enable_read": False, "enable_send": False})
        for value in (1, "true", None):
            with self.assertRaises((vol.Invalid, ProbatioInvalid)):
                schema({"enable_send": value})

    async def test_invalid_identity_retry_and_duplicate_at_router_boundary(self):
        invalid = await self.user._router_step("user", {"host": "bad", "certificate_sha256": "bad"})
        self.assertEqual(invalid["errors"], {"host": "invalid_host", "certificate_sha256": "invalid_certificate"})
        self.assertEqual(invalid["data_schema"]({})["certificate_sha256"], "")
        # Direct inner guard for an existing entry without a matching unique ID.
        self.entry.unique_id = None
        check = self.registry([self.entry])
        result = await self.user._router_step("user", self.entry.data)
        check.assert_called_once_with()
        self.assertEqual(result["reason"], "already_configured")
        self.factory.assert_not_called()

    async def test_credentials_retry_then_read_only(self):
        check = self.registry([])
        step = await self.user.async_step_user(self.entry.data)
        check.assert_called_once_with()
        self.assertEqual(step["step_id"], "credentials")
        credentials = dict(username="synthetic", password=PASSWORD, token=SECRET)
        result = await self.user.async_step_credentials(dict(credentials, username=" ", token="!"))
        self.assertEqual(result["errors"], {"base": "missing_credentials", "token": "invalid_token"})
        self.factory.assert_not_called()
        self.client.check.side_effect = [cf.RouterError("offline"), None]
        retry = await self.user.async_step_credentials(credentials)
        self.assertEqual(retry["errors"], {"base": "cannot_connect"})
        for missing in ("password", "token"):
            with self.assertRaises((vol.Invalid, ProbatioInvalid)):
                retry["data_schema"]({k: v for k, v in credentials.items() if k != missing})
        features = await self.user.async_step_credentials(credentials)
        result = await self.user.async_step_features(features["data_schema"]({"enable_read": True}))
        self.assertEqual(self.client.check.await_count, 2)
        self.assertEqual(result["data"], {**credentials, "host": self.entry.data["host"],
                         "certificate_sha256": "f" * 64, "enable_read": True, "enable_send": False,
                         "target": "", "verified_send": False})
        self.no_writes()

    async def test_initial_flow_cannot_clear_other_entry_login_latch(self):
        self.state["login_confirmation_required"] = True
        self.user._pending = {"host": self.entry.data["host"], "certificate_sha256": "f" * 64}
        credentials = dict(username="synthetic", password=PASSWORD, token=SECRET)
        with patch.object(self.user, "_async_current_entries", return_value=[self.entry]):
            denied = await self.user.async_step_credentials(credentials)
        self.assertEqual(denied["reason"], "already_configured")
        self.assertTrue(self.state["login_confirmation_required"])
        self.factory.assert_not_called()
        with patch.object(self.user, "_async_current_entries", side_effect=[[], [self.entry]]):
            raced = await self.user.async_step_credentials(credentials)
        self.assertEqual(raced["reason"], "already_configured")
        self.assertTrue(self.state["login_confirmation_required"])
        with patch.object(self.user, "_async_current_entries", return_value=[]):
            allowed = await self.user.async_step_credentials(credentials)
        self.assertEqual(allowed["step_id"], "features")
        self.assertNotIn("login_confirmation_required", self.state)
        self.no_writes()

    async def test_reconfigure_changes_before_and_during_check(self):
        self.user.context = {"source": "reconfigure"}
        router = dict(host=self.entry.data["host"], certificate_sha256="f" * 64)

        async def change():
            self.entry.modified_at += 1

        with patch.object(self.user, "_get_reconfigure_entry", return_value=self.entry), \
             patch.object(self.user, "async_update_reload_and_abort") as update:
            await self.user.async_step_reconfigure()
            bad = await self.user.async_step_reconfigure(dict(host="192.168.10.4", certificate_sha256="a"*64))
            self.assertEqual(bad["errors"], {"host": "same_router"})
            await change()
            stale = await self.user.async_step_reconfigure(router)
            self.assertEqual(stale["reason"], "configuration_changed")
            self.factory.assert_not_called()
            await self.user.async_step_reconfigure()
            form = await self.user.async_step_reconfigure(router)
            self.assertEqual(form["step_id"], "credentials")
            self.state["login_confirmation_required"] = True
            self.client.check.side_effect = change
            stale = await self.user.async_step_credentials(dict(username="lab", password=PASSWORD, token=SECRET))
            self.assertEqual(stale["reason"], "configuration_changed")
            self.client.check.assert_awaited_once_with()
            self.assertTrue(self.state["login_confirmation_required"])
            update.assert_not_called()

    async def test_recipient_and_settings_validation(self):
        self.user._pending = {"enable_send": True}
        invalid = await self.user.async_step_recipient({"target": "abc"})
        self.assertEqual(invalid["errors"], {"target": "invalid_recipient"})
        result = await self.user.async_step_recipient({"target": TARGET})
        self.assertEqual(result["data"], dict(enable_send=True, target=TARGET, verified_send=False))
        await self.flow.async_step_settings()
        flags = dict(enable_read=False, enable_send=True, target="bad")
        invalid = await self.flow.async_step_settings(flags)
        self.assertEqual(invalid["errors"], {"target": "invalid_recipient"})
        invalid_profile = await self.flow.async_step_settings(dict(flags, target=TARGET, quota_profile=[]))
        self.assertEqual(invalid_profile["errors"], {"quota_profile": "invalid_quota_profile"})
        for interval in ("5","30",[],True):
            invalid_poll = await self.flow.async_step_settings(dict(flags,target=TARGET,poll_interval=interval))
            self.assertEqual(invalid_poll["errors"], {"poll_interval":"invalid_poll_interval"})
        for interval in ("15","30","60"):
            enabled = await self.flow.async_step_settings(dict(flags,target=TARGET,enable_read=True,poll_interval=interval))
            self.assertEqual(enabled["data"]["poll_interval"],interval)
        self.entry.modified_at += 1
        stale = await self.flow.async_step_settings(dict(flags, target=TARGET))
        self.assertEqual(stale["reason"], "configuration_changed")
        await self.flow.async_step_settings()
        result = await self.flow.async_step_settings(dict(flags, enable_send=False, target="",
                                                          enable_manual_send=True, enable_delete=True, quota_profile="domotica"))
        self.assertEqual(result["data"], dict(quota_profile="domotica", poll_interval="off", enable_read=False, enable_send=False, target="",
                                              enable_manual_send=False, enable_delete=False, verified_send=False))
        self.no_writes()

    async def test_runtime_removed_before_verification_consent(self):
        self.entry.options = {"verified_send": False}
        runtime = sms.Runtime(self.entry, self.client, self.state["budget"], self.hass)
        self.entry.runtime_data = runtime
        runtime.activate()
        initial = await self.flow.async_step_verify()
        self.assertEqual(initial["step_id"], "verify")
        runtime.retire()
        self.entry.runtime_data = None
        result = await self.flow.async_step_verify({"confirm": True})
        self.assertEqual(result["reason"], "configuration_changed")
        self.assertIsNone((await runtime.budget.status())["attempt_id"])
        self.no_writes()

    async def test_unavailable_quota_refuses_verification_before_consent(self):
        self.entry.options["verified_send"] = False
        self.runtime = sms.Runtime(self.entry, self.client, self.state["budget"], self.hass)
        self.entry.runtime_data = self.runtime
        self.runtime.activate()
        with patch.object(self.runtime.budget, "status", side_effect=cf.RouterError("synthetic storage unavailable")) as status:
            result = await self.flow.async_step_verify()
        self.assertEqual(result["reason"], "quota_unavailable")
        status.assert_awaited_once_with()
        self.no_writes()

    async def test_offline_options_and_disabled_send(self):
        self.entry.runtime_data = None
        self.assertEqual((await self.flow.async_step_verify())["reason"], "already_verified")
        self.entry.options["verified_send"] = False
        for name, reason in (("journal", "journal_unavailable"), ("sent", "journal_unavailable"),
                             ("delete_select", "delete_unavailable"), ("reply_select", "manual_unavailable"),
                             ("verify", "quota_unavailable")):
            result = await getattr(self.flow, "async_step_" + name)()
            self.assertEqual(result["reason"], reason)
        self.entry.options["enable_send"] = False
        self.assertEqual((await self.flow.async_step_verify())["reason"], "sending_disabled")
        self.client.read_journal.assert_not_called()
        self.no_writes()

    async def test_other_view_filters_and_closes_without_rereading(self):
        self.client.read_journal.return_value = journal_fields(
            [row(1, text="hidden"), dict(row(2, text="visible"), status=5, date="T-unknown")]
        )
        result = await self.flow.async_step_other()
        text = result["data_schema"]({})["journal"]
        self.assertIn("? · T-unknown", text)
        self.assertIn("visible", text)
        self.assertNotIn("hidden", text)
        result = await self.flow.async_step_other({"journal": "edited"})
        self.assertEqual(result["reason"], "journal_closed")
        self.client.read_journal.assert_awaited_once()
        self.assertEqual(cf.format_journal([]), "∅")
        self.no_writes()

    async def test_filtered_auth_failure_revokes_permissions(self):
        self.client.read_journal.side_effect = cf.RouterAuthError("denied")
        self.assertEqual((await self.flow.async_step_received())["reason"], "journal_unavailable")
        self.client.read_journal.assert_awaited_once()
        self.assertFalse(self.runtime.active)
        self.entry.async_start_reauth.assert_called_once_with(self.hass)
        self.hass.config_entries.async_update_entry.assert_called_once_with(
            self.entry, options=dict(verified_send=False, enable_delete=False, enable_manual_send=False)
        )
        self.no_writes()

    async def test_delete_status_and_ineligible_rows(self):
        ledger = self.state["delete_ledger"]
        with patch.object(ledger, "status", side_effect=cf.RouterError("offline")) as status:
            self.assertEqual((await self.flow.async_step_delete_status())["reason"], "delete_status_store_error")
            status.assert_awaited_once_with()
        self.client.read_journal.return_value = journal_fields([dict(row(1), status=5)], full_snapshot=True)
        self.assertEqual((await self.flow.async_step_delete_select())["reason"], "nothing_to_delete")
        self.client.read_journal.assert_awaited_once()
        self.no_writes()

    async def test_delete_rejects_bad_tokens_then_consumes_failed_attempt(self):
        messages = journal_fields([row(1)], full_snapshot=True)
        self.client.read_journal.return_value = messages
        previous = dict(generation=2, status="partial", confirmed=1, uncertain=1, remaining=0)
        with patch.object(self.state["delete_ledger"], "status", return_value=previous) as status:
            result = await self.flow.async_step_delete_select()
        self.assertEqual(status.await_count, 2)
        self.assertEqual(result["step_id"], "delete_select")
        token, = self.flow._delete_choices
        for invalid in ([], ["foreign"], [token, token]):
            result = await self.flow.async_step_delete_select({"selection": invalid})
            self.assertEqual(result["errors"], {"selection": "invalid_selection"})
        result = await self.flow.async_step_delete_select({"selection": [token]})
        self.assertEqual(result["description_placeholders"],
                         {"count":"1", "previous":"◐", "confirmed":"1", "uncertain":"1", "remaining":"0"})
        self.no_writes()
        self.client.delete_selected.side_effect = cf.RouterError("unavailable")
        consent = dict(review=cf.format_journal(messages), confirm=True)
        result = await self.flow.async_step_delete_confirm(consent)
        self.assertEqual(result["reason"], "delete_unavailable")
        self.assertEqual(self.flow._delete_messages, [])
        self.assertEqual((await self.flow.async_step_delete_confirm(consent))["reason"], "configuration_changed")
        self.assertEqual((await self.flow.async_step_delete_select({"selection": [token]}))["reason"],
                         "configuration_changed")
        self.client.delete_selected.assert_awaited_once()
        self.assertEqual(self.client.delete_selected.await_args.args, (messages, [1]))
        self.assertEqual(self.client.delete_selected.await_args.kwargs["expected_status"], previous)

    async def test_reply_eligibility_invalid_token_and_stale_form(self):
        records = [row(1, "outgoing"), row(2)]
        self.client.read_journal.return_value = journal_fields(records, full_snapshot=True)
        result = await self.flow.async_step_reply_select()
        self.assertEqual(result["reason"], "nothing_to_reply")
        self.assertEqual((await self.flow.async_step_reply_compose())["reason"], "configuration_changed")
        records.append(dict(row(3), sender=TARGET))
        self.client.read_journal.return_value = journal_fields(records, full_snapshot=True)
        await self.flow.async_step_reply_select()
        token, = self.flow._reply_choices
        invalid = await self.flow.async_step_reply_select({"reply": "foreign"})
        self.assertEqual(invalid["errors"], {"reply": "invalid_selection"})
        self.entry.modified_at += 1
        stale = await self.flow.async_step_reply_select({"reply": token})
        self.assertEqual(stale["reason"], "configuration_changed")
        self.assertEqual(self.client.read_journal.await_count, 2)
        self.no_writes()

    async def test_manual_uncertain_no_replay(self):
        previous = dict(attempt_id=5, last_outcome="not_started", review_outcome="uncertain")
        with patch.object(self.runtime.budget, "status", return_value=previous) as status:
            await self.flow.async_step_compose()
            status.assert_awaited_once_with()
        self.assertEqual(self.flow._manual_previous, (5, "uncertain"))
        form = dict(recipient=TARGET, message="Synthetic")
        invalid = await self.flow.async_step_compose(dict(form, recipient="bad"))
        self.assertEqual(invalid["errors"], {"base": "manual_invalid"})
        confirm = await self.flow.async_step_compose(form)
        self.assertEqual(confirm["description_placeholders"]["recipient"], TARGET)
        self.no_writes()
        self.client.send_sms.side_effect = cf.SendUncertain("lost")
        consent = dict(review=form["message"], confirm=True)
        self.assertEqual((await self.flow.async_step_manual_confirm(consent))["reason"], "manual_uncertain")
        self.assertEqual(self.flow._manual_message, "")
        self.assertEqual((await self.flow.async_step_manual_confirm(consent))["reason"], "configuration_changed")
        self.assertEqual((await self.flow.async_step_compose(form))["reason"], "configuration_changed")
        self.client.send_sms.assert_awaited_once()
        self.assertEqual(self.client.send_sms.await_args.args, (TARGET, form["message"]))
