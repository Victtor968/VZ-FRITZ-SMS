"""Native Core coordinator with the existing isolated TLS router fixture."""
import asyncio
from datetime import timedelta
from unittest.mock import patch

from custom_components.vz_fritz_sms.router import RouterBlockTimeError, RouterError
from tests.test_coverage_panel import RealCorePanelTests


class PollingTests(RealCorePanelTests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.start_frontend()
        await self.configure()

    async def test_native_failed_listener_setup_retires_partial_poller(self):
        from custom_components.vz_fritz_sms.polling import JournalPoller
        partial = []
        def fail_listener(poller, callback, *args, **kwargs):
            partial.append(poller)
            raise RuntimeError("synthetic listener registration failure")
        with patch.object(JournalPoller, "async_add_listener", autospec=True, side_effect=fail_listener):
            await self.set_options(poll_interval="15")
        self.assertEqual(len(partial), 1)
        failed = partial[0]
        self.assertFalse(failed.runtime.active)
        self.assertTrue(failed.stopped)
        self.assertEqual(failed.stop_reason, "retired")
        self.assertIsNone(failed.remove_listener)
        self.assertIsNone(failed.task)
        calls = len(self.mock.calls)
        await failed.async_refresh()
        self.assertEqual(len(self.mock.calls), calls)
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        self.assertEqual(self.entry.state.value, "loaded")
        self.assertIsNot(self.entry.runtime_data.poller, failed)
        self.assertTrue(self.entry.runtime_data.active)

    async def test_native_post_block_stops_setup_retry(self):
        import time

        await self.set_options(verified_send=True)
        self.mock.mode = "blocked_login_post"
        start = len(self.mock.calls)
        started_at = time.monotonic()
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        await self.hass.async_block_till_done()
        calls = self.mock.calls[start:]
        self.assertEqual(len([fields for path, fields in calls
                              if path == "/login_sid.lua" and "response" in fields]), 1)
        self.assertEqual(self.entry.state.value, "setup_error")
        self.assertFalse(self.entry.options["verified_send"])
        state = self.hass.data["vz_fritz_sms"]
        self.assertGreaterEqual(state["poll_block_until"], started_at + 4)
        self.assertTrue(state["login_confirmation_required"])
        state["poll_block_until"] = time.monotonic() - 1
        self.mock.mode = "normal"
        calls = len(self.mock.calls)
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        await self.hass.async_block_till_done()
        self.assertEqual(self.entry.state.value, "setup_error")
        self.assertEqual(len(self.mock.calls), calls)
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

        from tests.test_protocol import PASSWORD, SECRET
        manager = self.hass.config_entries.flow
        form = await manager.async_init("vz_fritz_sms", context={"source": "reconfigure", "entry_id": self.entry.entry_id})
        form = await manager.async_configure(form["flow_id"], {"host": self.entry.data["host"], "certificate_sha256": self.entry.data["certificate_sha256"]})
        result = await manager.async_configure(form["flow_id"], {"username": "synthetic", "password": PASSWORD, "token": SECRET})
        self.assertEqual(result["reason"], "reconfigure_successful")
        await self.hass.async_block_till_done()
        self.assertEqual(self.entry.state.value, "loaded")
        self.assertFalse(state.get("login_confirmation_required", False))
        self.assertFalse(self.entry.options["verified_send"])
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

    async def test_foreground_post_block_prevents_automatic_login_after_deadline(self):
        import time
        from custom_components.vz_fritz_sms.router import RouterLoginBlockedError, RouterLoginConfirmationRequired

        await self.set_options(poll_interval="15", verified_send=True)
        runtime = self.entry.runtime_data
        self.mock.mode = "blocked_login_post"
        with self.assertRaises(RouterLoginBlockedError):
            await runtime.read_journal()
        state = self.hass.data["vz_fritz_sms"]
        self.assertTrue(state["login_confirmation_required"])
        self.assertFalse(runtime.notify_entities[-1].available)
        await self.hass.async_block_till_done()
        self.assertEqual(len(list(self.entry.async_get_active_flows(self.hass, {"reauth"}))), 1)
        from custom_components.vz_fritz_sms.diagnostics import async_get_config_entry_diagnostics
        diag = await async_get_config_entry_diagnostics(self.hass, self.entry)
        self.assertTrue(diag["login_confirmation_required"])
        self.assertFalse(diag["polling_active"])
        state["poll_block_until"] = time.monotonic() - 1
        self.mock.mode = "normal"
        calls = len(self.mock.calls)
        with self.assertRaises(RouterLoginConfirmationRequired):
            await runtime.read_journal()
        from custom_components.vz_fritz_sms.router import SendPreflightError
        prior = await runtime.budget.status()
        for _ in range(2):
            with self.assertRaises(SendPreflightError) as caught:
                await runtime.send_sms("Synthetic")
            self.assertEqual(caught.exception.reason, "login_confirmation_required")
        self.assertEqual(await runtime.budget.status(), prior)
        self.assertEqual(len(list(self.entry.async_get_active_flows(self.hass, {"reauth"}))), 1)
        await runtime.poller.async_refresh()
        self.assertEqual(runtime.poller.stop_reason, "block_time")
        from custom_components.vz_fritz_sms.polling import JournalPoller
        raced = JournalPoller(runtime, 15)
        state["login_confirmation_required"] = False
        async def concurrent_latch(**kwargs):
            state["login_confirmation_required"] = True
            raise RouterLoginConfirmationRequired("synthetic concurrent latch")
        with patch.object(runtime.client, "poll_journal", side_effect=concurrent_latch):
            await raced.async_refresh()
        self.assertEqual(raced.stop_reason, "block_time")
        self.assertTrue(state["login_confirmation_required"])
        self.assertEqual(len(self.mock.calls), calls)
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

    async def test_manual_reconfigure_block_does_not_latch_healthy_runtime(self):
        import time
        from tests.test_protocol import SECRET
        from custom_components.vz_fritz_sms.diagnostics import async_get_config_entry_diagnostics
        await self.set_options(verified_send=True)
        runtime = self.entry.runtime_data
        state = self.hass.data["vz_fritz_sms"]
        data = dict(self.entry.data)
        self.mock.mode = "blocked_login_post"
        manager = self.hass.config_entries.flow
        form = await manager.async_init("vz_fritz_sms", context={"source": "reconfigure", "entry_id": self.entry.entry_id})
        form = await manager.async_configure(form["flow_id"], {"host": data["host"], "certificate_sha256": data["certificate_sha256"]})
        start = len(self.mock.calls)
        result = await manager.async_configure(form["flow_id"], {"username": "synthetic", "password": "synthetic incorrect", "token": SECRET})
        self.assertEqual(result["errors"], {"base": "cannot_connect"})
        self.assertEqual(len([fields for path,fields in self.mock.calls[start:] if path == "/login_sid.lua" and "response" in fields]), 1)
        self.assertFalse(state.get("login_confirmation_required", False))
        self.assertGreater(state["poll_block_until"], time.monotonic())
        self.assertEqual(dict(self.entry.data), data)
        self.assertTrue(self.entry.options["verified_send"])
        manager.async_abort(form["flow_id"])
        self.mock.mode = "normal"
        state["poll_block_until"] = time.monotonic() - 1
        self.assertTrue(runtime.notify_entities[-1].available)
        self.assertFalse((await async_get_config_entry_diagnostics(self.hass,self.entry))["login_confirmation_required"])
        self.assertTrue(await runtime.read_journal())
        self.assertEqual((self.mock.sends,self.mock.deletes),([],[]))

    async def test_queued_setup_rejects_replaced_credentials_before_login(self):
        client = self.entry.runtime_data.client
        before = len(self.mock.calls)
        async with client._lock:
            task = asyncio.create_task(self.hass.config_entries.async_reload(self.entry.entry_id))
            async with asyncio.timeout(5):
                while not client._lock.pending:
                    await asyncio.sleep(.01)
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data,"username":"synthetic changed"})
        await task
        self.assertEqual(self.entry.state.value,"setup_retry")
        self.assertEqual(len(self.mock.calls),before)
        self.assertEqual((self.mock.sends,self.mock.deletes),([],[]))

    async def test_native_bounded_blocktime_with_polling_off_and_safe_recheck(self):
        import time
        self.assertIsNone(self.entry.runtime_data.poller)
        state = self.hass.data["vz_fritz_sms"]
        for mode, seconds in (("malformed_block", 900), ("huge_block", 3600), ("missing_block", 900)):
            self.mock.mode = mode
            start = len(self.mock.calls)
            started_at = time.monotonic()
            with self.assertRaises(RouterBlockTimeError):
                await self.entry.runtime_data.client.check()
            self.assertEqual(self.mock.calls[start:], [("/login_sid.lua", {"version": "2"})])
            self.assertGreaterEqual(state["poll_block_until"], started_at + seconds)
            self.assertLessEqual(state["poll_block_until"] - time.monotonic(), seconds)
            start = len(self.mock.calls)
            await self.hass.config_entries.async_reload(self.entry.entry_id)
            self.assertEqual(len(self.mock.calls), start)
            self.assertEqual(self.entry.state.value, "setup_retry")
            # Simulate the recheck deadline passing; router still withholds clearance.
            state["poll_block_until"] = time.monotonic() - 1
            await self.hass.config_entries.async_reload(self.entry.entry_id)
            self.assertEqual(self.mock.calls[start:], [("/login_sid.lua", {"version": "2"})])
            self.assertEqual(self.entry.state.value, "setup_retry")
            self.assertGreater(state["poll_block_until"], time.monotonic())
            # Only a fresh explicit zero on a valid challenge permits authentication.
            self.mock.mode = "normal"
            state["poll_block_until"] = time.monotonic() - 1
            await self.hass.config_entries.async_reload(self.entry.entry_id)
            self.assertEqual(self.entry.state.value, "loaded")
            self.assertEqual(state["poll_block_until"], 0)
            self.assertIsNone(self.entry.runtime_data.poller)
            self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

    async def test_blocktime_ambiguous_never_sends_credentials_or_clears_pause(self):
        import time
        from unittest.mock import AsyncMock
        from xml.etree import ElementTree as ET
        from tests.test_protocol import CH, SID
        client = self.entry.runtime_data.client
        state = self.hass.data["vz_fritz_sms"]
        cases = (
            "<BlockTime>0</BlockTime><BlockTime>60</BlockTime>",
            "<BlockTime>60</BlockTime><BlockTime>0</BlockTime>",
            "<BlockTime>0</BlockTime><BlockTime>0</BlockTime>",
            "<x><BlockTime>0</BlockTime></x>",
            "<BlockTime>0<x/>60</BlockTime>",
            "<BlockTime>00</BlockTime>",
            "<BlockTime/>",
            "<BlockTime> </BlockTime>",
            "<BlockTime xmlns='urn:synthetic'>0</BlockTime>",
        )
        for field in cases:
            tree = ET.fromstring(f"<SessionInfo><Challenge>{CH}</Challenge>{field}</SessionInfo>")
            with patch.object(client, "_request", AsyncMock(return_value=tree)) as request:
                with self.assertRaises(RouterBlockTimeError):
                    await client.check()
                request.assert_awaited_once_with("GET", "login_sid.lua", params={"version":"2"}, xml=True)
            self.assertGreater(state["poll_block_until"], time.monotonic())
        wrong_root = ET.fromstring(f"<Other><Challenge>{CH}</Challenge><BlockTime>0</BlockTime></Other>")
        with patch.object(client, "_request", AsyncMock(return_value=wrong_root)) as request:
            with self.assertRaises(RouterBlockTimeError):
                await client.check()
            self.assertEqual(request.await_count, 1)
        deadline = state["poll_block_until"]
        for challenge in ("invalid", f"{CH}</Challenge><Challenge>{CH}", f"{CH}<x/>"):
            tree = ET.fromstring(f"<SessionInfo><Challenge>{challenge}</Challenge><BlockTime>0</BlockTime></SessionInfo>")
            with patch.object(client, "_request", AsyncMock(return_value=tree)) as request:
                with self.assertRaises(RouterError):
                    await client.check()
                self.assertEqual(request.await_count, 1)
            self.assertEqual(state["poll_block_until"], deadline)
        nested = ET.fromstring(f"<SessionInfo><x><Challenge>{CH}</Challenge></x><BlockTime>0</BlockTime></SessionInfo>")
        with patch.object(client, "_request", AsyncMock(return_value=nested)) as request:
            with self.assertRaises(RouterError):
                await client.check()
            self.assertEqual(request.await_count, 1)
        self.assertEqual(state["poll_block_until"], deadline)
        valid = ET.fromstring(f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime>0</BlockTime></SessionInfo>")
        for fields in cases:
            post = ET.fromstring(f"<SessionInfo><SID>0000000000000000</SID>{fields}</SessionInfo>")
            revoked = []
            with patch.object(client, "_request", AsyncMock(side_effect=[valid, post])) as request:
                with self.assertRaises(RouterBlockTimeError):
                    await client.check(on_auth_error=lambda: revoked.append(True))
                self.assertEqual(request.await_count, 2)
            self.assertEqual(revoked, [])
            self.assertGreater(state["poll_block_until"], time.monotonic())
        wrong_post = ET.fromstring("<Other><SID>0000000000000000</SID><BlockTime>0</BlockTime></Other>")
        revoked = []
        with patch.object(client, "_request", AsyncMock(side_effect=[valid, wrong_post])) as request:
            with self.assertRaises(RouterBlockTimeError):
                await client.check(on_auth_error=lambda: revoked.append(True))
            self.assertEqual(request.await_count, 2)
        self.assertEqual(revoked, [])
        self.assertGreater(state["poll_block_until"], time.monotonic())
        # A SID with attributes is not authoritative, even if its text is
        # zero and BlockTime is positive. Do not start a reauth latch.
        post = ET.fromstring("<SessionInfo><SID x='unverified'>0000000000000000</SID><BlockTime>4</BlockTime></SessionInfo>")
        with patch.object(client, "_request", AsyncMock(side_effect=[valid,post])) as request:
            with self.assertRaises(RouterBlockTimeError) as caught:
                await client.check()
            self.assertIs(type(caught.exception),RouterBlockTimeError)
            self.assertEqual(request.await_count,2)
        self.assertFalse(state.get("login_confirmation_required", False))
        self.mock.mode = "normal"
        await client.check()
        self.assertEqual(state["poll_block_until"], 0)
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

    async def test_native_ambiguous_blocktime_never_authenticates_and_valid_clear_recovers(self):
        import time
        state = self.hass.data["vz_fritz_sms"]
        client = self.entry.runtime_data.client
        for mode in ("duplicate_block", "reverse_block", "double_zero", "nested_block", "child_block", "wrong_root_block", "attribute_block", "noncanonical_block"):
            with self.subTest(mode=mode):
                self.mock.mode = mode
                start = len(self.mock.calls)
                with self.assertRaises(RouterBlockTimeError):
                    await client.check()
                self.assertEqual(self.mock.calls[start:], [("/login_sid.lua", {"version": "2"})])
                self.assertGreater(state["poll_block_until"] - time.monotonic(), 890)
                self.assertLessEqual(state["poll_block_until"] - time.monotonic(), 900)
        self.mock.mode = "normal"
        await client.check()
        self.assertEqual(state["poll_block_until"], 0)
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        self.assertEqual(self.entry.state.value, "loaded")
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

    async def test_native_polling_baseline_dedup_reload_and_lock(self):
        self.assertIsNone(self.entry.runtime_data.poller)
        await self.set_options(poll_interval="30")
        runtime = self.entry.runtime_data
        poller = runtime.poller
        self.assertEqual(poller.update_interval, timedelta(minutes=30))
        events = []
        remove = self.hass.bus.async_listen("vz_fritz_sms_incoming_observed", events.append)
        self.addCleanup(remove)
        calls = len(self.mock.calls)
        async with runtime.client._lock:
            await poller.async_refresh()
        self.assertEqual(len(self.mock.calls), calls)
        await poller.async_refresh()
        self.assertEqual(events, [])
        self.mock.records.append({"uid": 99, "text": "synthetic", "direction": "incoming"})
        await poller.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual([event.data for event in events], [{}])
        self.mock.records.clear()
        await poller.async_refresh()
        self.mock.records.extend([{"uid": 99, "text": "synthetic", "direction": "incoming"}]*2)
        await poller.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual(len(events), 1)
        self.assertFalse(runtime.budget.path.exists())
        self.assertEqual((self.mock.sends,self.mock.deletes),([],[]))
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        self.assertTrue(poller.stopped)
        new = self.entry.runtime_data.poller
        await new.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual(len(events),1)
        await self.set_options(enable_read=False,poll_interval="off")
        self.assertTrue(new.stopped)

    async def test_polling_backoff_block_and_cancel(self):
        await self.set_options(poll_interval="15")
        runtime = self.entry.runtime_data
        poller = runtime.poller
        with patch.object(runtime.client,"poll_journal",side_effect=RouterError("synthetic")):
            await poller.async_refresh()
        self.assertEqual(poller.update_interval,timedelta(minutes=30))
        await poller.async_refresh()
        self.assertEqual(poller.update_interval,timedelta(minutes=15))
        with patch.object(runtime.client,"poll_journal",side_effect=RouterBlockTimeError("synthetic","600")):
            await poller.async_refresh()
        self.assertTrue(poller.stopped)
        calls = len(self.mock.calls)
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        self.assertEqual(len(self.mock.calls), calls)
        self.assertEqual(self.entry.state.value, "setup_retry")
        with patch.object(runtime.client,"poll_journal") as call:
            await poller.async_refresh()
            call.assert_not_called()
        self.hass.data["vz_fritz_sms"].pop("poll_block_until")
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        runtime = self.entry.runtime_data
        poller = runtime.poller
        started = asyncio.Event()
        async def pending(**kwargs):
            started.set()
            await asyncio.Future()
        with patch.object(runtime.client,"poll_journal",side_effect=pending):
            task=asyncio.create_task(poller.async_refresh())
            async with asyncio.timeout(5):
                await started.wait()
            runtime.retire()
            await asyncio.gather(task,return_exceptions=True)
        self.assertTrue(poller.stopped)
        self.assertIsNone(poller.task)

    async def test_native_invalid_setup_and_system_polling(self):
        from tests.test_protocol import TARGET
        options = self.hass.config_entries.options
        form = await options.async_init(self.entry.entry_id)
        fid = form["flow_id"]
        await options.async_configure(fid, {"next_step_id": "settings"})
        invalid = await options.async_configure(fid, {
            "enable_read": False, "enable_send": True, "target": TARGET,
            "poll_interval": "15"})
        self.assertEqual(invalid["errors"]["poll_interval"], "invalid_poll_interval")
        self.assertIsNone(self.entry.runtime_data.poller)
        calls = len(self.mock.calls)
        await self.set_options(poll_interval="invalid")
        self.assertEqual(len(self.mock.calls), calls)
        self.assertEqual(self.entry.state.value, "setup_retry")
        await self.set_options(poll_interval="15")
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        self.assertEqual(self.entry.state.value, "loaded")
        poller = self.entry.runtime_data.poller
        poller.remove_listener()
        poller.remove_listener = None
        poller.update_interval = timedelta(milliseconds=50)
        done = asyncio.Event()
        async def hook(path, data):
            if data.get("page") == "smsList":
                done.set()
        self.mock.after_request = hook
        poller.start()
        async with asyncio.timeout(5):
            await done.wait()
        async with asyncio.timeout(5):
            while poller.observation_status != "observing":
                await asyncio.sleep(.01)
        self.hass.config_entries.async_update_entry(self.entry, pref_disable_polling=True)
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        new = self.entry.runtime_data.poller
        new.remove_listener()
        new.remove_listener = None
        new.update_interval = timedelta(milliseconds=50)
        done.clear()
        new.start()
        await asyncio.sleep(1.2)
        self.assertFalse(done.is_set())
        await new.async_refresh()
        self.assertFalse(done.is_set())
        from custom_components.vz_fritz_sms.diagnostics import async_get_config_entry_diagnostics
        diag = await async_get_config_entry_diagnostics(self.hass, self.entry)
        self.assertFalse(diag["polling_active"])
        self.assertEqual(diag["polling_stop_reason"], "system_disabled")

    async def test_native_malformed_auth_and_overflow(self):
        from custom_components.vz_fritz_sms.diagnostics import async_get_config_entry_diagnostics
        await self.set_options(poll_interval="15")
        poller = self.entry.runtime_data.poller
        self.mock.mode = "malformed_poll"
        await poller.async_refresh()
        self.assertEqual(poller.observation_status, "stale")
        self.assertEqual(poller.update_interval, timedelta(minutes=30))
        self.assertFalse(self.mock.auth)
        for _ in range(5):
            calls = len(self.mock.calls)
            await poller.async_refresh()
            self.assertEqual(sum(data.get("page") == "smsList" for _, data in self.mock.calls[calls:]), 1)
        self.assertEqual(poller.update_interval, timedelta(hours=4))
        self.mock.mode = "normal"
        for batch in range(10):
            self.mock.records = [{"uid": batch*100+i+1, "direction": "incoming",
                                  "text": "synthetic"} for i in range(100)]
            await poller.async_refresh()
        self.assertFalse(poller.stopped)
        self.mock.records = [{"uid": 1001, "direction": "incoming", "text": "synthetic"}]
        with self.assertLogs("custom_components.vz_fritz_sms.polling", "WARNING") as logs:
            await poller.async_refresh()
            await poller.async_refresh()
        self.assertEqual(len(logs.records), 1)
        self.assertTrue(poller.stopped)
        self.assertEqual(poller.stop_reason, "capacity")
        diag = await async_get_config_entry_diagnostics(self.hass, self.entry)
        self.assertEqual(diag["polling_stop_reason"], "capacity")
        self.assertFalse(diag["polling_active"])
        await self.set_options(verified_send=True, enable_delete=True, enable_manual_send=True)
        poller = self.entry.runtime_data.poller
        self.mock.mode = "bad_login"
        await poller.async_refresh()
        self.assertTrue(poller.stopped)
        self.assertEqual(poller.stop_reason, "auth")
        self.assertFalse(poller.runtime.is_current())
        self.assertFalse(self.entry.options["verified_send"])
        self.assertFalse(self.entry.options["enable_delete"])
        self.assertFalse(self.entry.options["enable_manual_send"])
        self.assertFalse(self.mock.auth)
        # Revocation schedules a Core reload: await the actual fail-closed
        # setup result rather than interrupting the credential check at teardown.
        await self.hass.async_block_till_done()
        self.assertEqual(self.entry.state.value, "setup_error")
        self.assertFalse(poller.runtime.is_current())
        self.assertFalse(self.entry.options["verified_send"])
        self.assertFalse(self.mock.auth)
        self.assertEqual((self.mock.sends, self.mock.deletes), ([], []))

    async def test_native_uid_reuse_and_flags(self):
        await self.set_options(poll_interval="15")
        poller = self.entry.runtime_data.poller
        events = []
        self.addCleanup(self.hass.bus.async_listen("vz_fritz_sms_incoming_observed", events.append))
        self.mock.records = [{"uid": 1, "direction": "incoming", "text": "CANARY_A", "status": 6}]
        await poller.async_refresh()
        self.mock.records[0]["status"] = 5
        await poller.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual(events, [])
        self.mock.records[0]["text"] = "CANARY_B"
        await poller.async_refresh()
        await self.hass.async_block_till_done()
        self.assertEqual([event.data for event in events], [{}])
        self.assertFalse(poller.runtime.budget.path.exists())
        self.assertEqual(self.mock.sends, [])
        self.assertEqual(self.mock.deletes, [])

    async def test_native_blocktime_and_setup_deferral(self):
        from custom_components.vz_fritz_sms.diagnostics import async_get_config_entry_diagnostics
        await self.set_options(poll_interval="15")
        for mode, foreground in (("blocked", True), ("malformed_block", False), ("blocked", False)):
            poller = self.entry.runtime_data.poller
            self.mock.mode = mode
            if foreground:
                with self.assertRaises(RouterBlockTimeError):
                    await poller.runtime.client.read_journal()
                calls = len(self.mock.calls)
                await poller.async_refresh()
                self.assertEqual(len(self.mock.calls), calls)
            else:
                await poller.async_refresh()
            self.assertEqual(poller.stop_reason, "block_time")
            diag = await async_get_config_entry_diagnostics(self.hass, self.entry)
            self.assertFalse(diag["polling_active"])
            self.assertEqual(diag["polling_stop_reason"], "block_time")
            calls = len(self.mock.calls)
            await self.hass.config_entries.async_reload(self.entry.entry_id)
            self.assertEqual(len(self.mock.calls), calls)
            self.assertEqual(self.entry.state.value, "setup_retry")
            self.hass.data["vz_fritz_sms"]["poll_block_until"] = 0
            self.mock.mode = "normal"
            await self.hass.config_entries.async_reload(self.entry.entry_id)
            self.assertEqual(self.entry.state.value, "loaded")

    async def test_native_queued_foreground_and_http_cancellation(self):
        await self.set_options(poll_interval="15")
        poller = self.entry.runtime_data.poller
        client = poller.runtime.client
        started = asyncio.Event()
        release = asyncio.Event()
        async def hook(path, data):
            if path == "/twofactor.lua":
                started.set()
                await release.wait()
        self.mock.after_request = hook
        task = asyncio.create_task(poller.async_refresh())
        async with asyncio.timeout(5):
            await started.wait()
        # A foreground operation queues during an actual TLS request.
        from tests.test_protocol import TARGET
        budget = poller.runtime.budget
        foreground = asyncio.create_task(client.send_sms(
            TARGET, "LAB", reserve=budget.reserve, settle=budget.settle))
        await asyncio.sleep(0)
        first = len(self.mock.calls)
        release.set()
        await asyncio.gather(task, foreground)
        # The poll logs out immediately after the delayed OTP info. The
        # subsequent journal read for the foreground send is expected.
        tail = self.mock.calls[first:]
        logout = next(i for i, (_, data) in enumerate(tail) if data.get("logout") == "1")
        self.assertFalse(any(data.get("page") == "smsList" for _, data in tail[:logout]))
        self.assertEqual(len(self.mock.sends), 1)
        self.assertEqual(poller.update_interval, timedelta(minutes=15))
        self.assertFalse(self.mock.auth)
        started.clear()
        release.clear()
        task = asyncio.create_task(poller.async_refresh())
        async with asyncio.timeout(5):
            await started.wait()
        try:
            task.cancel()
            result = await asyncio.gather(task, return_exceptions=True)
            self.assertIsInstance(result[0], asyncio.CancelledError)
            self.assertFalse(client._lock.locked())
            self.assertFalse(self.mock.auth)
        finally:
            release.set()

    async def test_native_total_timeout_and_cancel_during_logout(self):
        await self.set_options(poll_interval="15")
        poller = self.entry.runtime_data.poller
        client = poller.runtime.client
        started = asyncio.Event()
        release = asyncio.Event()
        async def hook(path, data):
            if data.get("page") == "smsList":
                started.set()
                await release.wait()
        self.mock.after_request = hook
        # Scale the production timeout to avoid a 30-second test. The actual
        # stalled HTTP request and protected logout still run against TLS.
        from custom_components.vz_fritz_sms.router import POLL_READ_TIMEOUT, POLL_LOGOUT_TIMEOUT
        self.assertEqual((POLL_READ_TIMEOUT, POLL_LOGOUT_TIMEOUT), (30, 15))
        with patch("custom_components.vz_fritz_sms.router.POLL_READ_TIMEOUT", 1):
            try:
                async with asyncio.timeout(5):
                    await poller.async_refresh()
                self.assertTrue(started.is_set())
                self.assertEqual(poller.observation_status, "stale")
                self.assertFalse(client._lock.locked())
                self.assertFalse(self.mock.auth)
            finally:
                release.set()
        started.clear()
        release.clear()
        async def logout_hook(path, data):
            if data.get("logout") == "1":
                started.set()
                await release.wait()
        self.mock.after_request = logout_hook
        task = asyncio.create_task(poller.async_refresh())
        try:
            async with asyncio.timeout(5):
                await started.wait()
            task.cancel()
            await asyncio.sleep(0)
            self.assertTrue(client._lock.locked())
            self.assertFalse(task.done())
        finally:
            release.set()
            result = await asyncio.gather(task, return_exceptions=True)
        self.assertIsInstance(result[0], asyncio.CancelledError)
        self.assertFalse(client._lock.locked())
        self.assertFalse(self.mock.auth)

        started.clear()
        release.clear()
        with patch("custom_components.vz_fritz_sms.router.POLL_LOGOUT_TIMEOUT", 0.1):
            try:
                async with asyncio.timeout(5):
                    await poller.async_refresh()
                self.assertTrue(started.is_set())
                self.assertEqual(poller.observation_status, "stale")
                self.assertFalse(client._lock.locked())
                self.assertIsNone(client._sid)
            finally:
                release.set()
        async with asyncio.timeout(5):
            while self.mock.auth:
                await asyncio.sleep(.01)

    async def test_native_queued_before_lock_acquisition_and_legacy_lock(self):
        await self.set_options(poll_interval="15")
        poller = self.entry.runtime_data.poller
        client = poller.runtime.client
        # Both the production lock and explicitly supplied asyncio.Lock
        # must preserve the queued client's priority in the unlock gap.
        for lock in (client._lock, asyncio.Lock()):
            client._lock = lock
            await lock.acquire()
            foreground = asyncio.create_task(client.check())
            await asyncio.sleep(0)
            lock.release()
            calls = len(self.mock.calls)
            self.assertIsNone(await client.poll_journal(
                guard=lambda: None, on_auth_error=lambda: self.fail("unexpected auth failure")))
            self.assertEqual(len(self.mock.calls), calls)
            await foreground
            self.assertFalse(self.mock.auth)
            await poller.async_refresh()
            self.assertEqual(poller.observation_status, "observing")

        # A cancelled legacy waiter cannot cause a false skip. Exercise the
        # actual poll after cancellation, before the waiter task resumes.
        await client._lock.acquire()
        waiter = asyncio.create_task(client._lock.acquire())
        await asyncio.sleep(0)
        waiter.cancel()
        client._lock.release()
        result = await client.poll_journal(guard=lambda: None, on_auth_error=lambda: None)
        await asyncio.gather(waiter, return_exceptions=True)
        self.assertIsInstance(result, list)
        self.assertFalse(self.mock.auth)

    async def test_native_blocktime_arrives_while_setup_queued(self):
        await self.set_options(poll_interval="15")
        client = self.entry.runtime_data.client
        started = asyncio.Event()
        release = asyncio.Event()
        self.mock.mode = "blocked"
        async def hook(path, data):
            if path == "/login_sid.lua" and data.get("version") == "2":
                started.set()
                await release.wait()
        self.mock.after_request = hook
        before = len(self.mock.calls)
        foreground = asyncio.create_task(client.read_journal())
        reload_task = None
        try:
            async with asyncio.timeout(5):
                await started.wait()
                reload_task = asyncio.create_task(self.hass.config_entries.async_reload(self.entry.entry_id))
                while not client._lock.pending:
                    await asyncio.sleep(.01)
        finally:
            release.set()
            result = await asyncio.gather(foreground, return_exceptions=True)
            if reload_task is not None:
                await reload_task
        self.assertIsInstance(result[0], RouterBlockTimeError)
        self.assertEqual(self.entry.state.value, "setup_retry")
        self.assertEqual(len(self.mock.calls), before + 1)
        self.assertFalse(client._lock.locked())
