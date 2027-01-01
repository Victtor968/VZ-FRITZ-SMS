"""Notify availability follows the known quota hold: real Core, SQLite and loop timers.

Only wall/monotonic values are synthetic, so 24 hours is not waited for. Expiry
tests leave one second of hold and let the real event-loop timer fire.
"""
import asyncio
from contextlib import closing
import sqlite3
from pathlib import Path
import time
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

from custom_components import vz_fritz_sms as integration
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.router import RouterError
from tests import test_coverage_panel as fixtures

OTHER_BOOT = "00000000-0000-0000-0000-000000000001"


class NotifyQuota(fixtures.RealCorePanelTests):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        await self.start_frontend()
        self.store = Path(self.hass.config.path(".storage", "vz_fritz_sms_attempts.sqlite3"))

    # Fixtures -----------------------------------------------------------------

    def seed(self, boot=None, *, active_hold=None):
        """Historical v3 ledger with complete history or an inherited hold."""
        from custom_components.vz_fritz_sms.budget import _CREATE,_CLOCK_CREATE,_MARKER,_QUOTA_CREATE,_TIME_CREATE
        self.store.parent.mkdir(exist_ok=True)
        ledger=AttemptBudget(self.store)
        actual=ledger._boot_id()
        if active_hold is None:active_hold=boot is not None
        wall,mono=time.time(),time.monotonic()
        with closing(sqlite3.connect(self.store)) as db,db:
            db.execute(_CREATE);db.execute(_CLOCK_CREATE)
            db.execute("INSERT INTO attempts(at,state) VALUES (?,'not_started')",(wall,))
            db.execute('INSERT INTO clock_guard VALUES (1,?,?,?,?,?)',(boot or actual,wall,mono,mono+86400 if active_hold else 0,1 if active_hold else 0))
            if active_hold:db.execute("UPDATE sqlite_sequence SET seq=2 WHERE name='attempts'")
            db.execute('PRAGMA user_version=3')
            if active_hold:
                db.execute('DROP TABLE clock_guard')
                db.execute(_QUOTA_CREATE);db.execute(_TIME_CREATE)
                db.execute('INSERT INTO quota_time VALUES(1,0)')
                db.execute('INSERT INTO quota_clock VALUES(1,?,?,?,?,?,?)',(boot or actual,mono,0,86400,0,0))
                db.execute('PRAGMA user_version=4')
        ledger.marker.write_bytes(_MARKER)

    async def verified_with_inherited_hold(self):
        self.seed(OTHER_BOOT)
        self.wall=self.mono=100000.0
        self.budget=integration._state(self.hass)['budget']
        self.budget._clock=lambda:self.wall
        self.budget._monotonic=lambda:self.mono
        await self.verified()
        self.assert_held(86400)

    async def verified(self):
        await self.configure()
        await self.set_options(verified_send=True)
        self.runtime = self.entry.runtime_data
        self.eid = self.runtime.notify_entities[-1].entity_id
        self.admin = Context(user_id=(await self.user("admin")).id)
        self.runtime.guard("send")  # Any unavailability below is not a permission.

    async def verified_with_clock(self):
        """Verified, available, one accepted SMS at a controllable time."""
        await self.verified()
        self.wall = self.mono = 100000.0
        self.budget = self.runtime.budget
        self.budget._clock = lambda: self.wall
        self.budget._monotonic = lambda: self.mono
        await self.send()
        self.assertEqual(len(self.mock.sends), 1)
        # A real reload must preserve the durable ledger across client replacement.
        self.assertTrue(await self.hass.config_entries.async_reload(self.entry.entry_id))
        self.runtime = self.entry.runtime_data
        self.assert_available()

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds

    async def send(self):
        await self.hass.services.async_call(
            "notify", "send_message", {"entity_id": self.eid, "message": "LAB"}, blocking=True)

    async def status(self):
        return await self.hass.services.async_call(
            integration.DOMAIN, integration.SERVICE_STATUS, {}, blocking=True,
            return_response=True, context=self.admin)

    async def hold_with_one_second_left(self):
        self.assert_held(86400)
        self.advance(86399)
        self.assertEqual((await self.status())["clock_hold_seconds"], 1)
        self.assert_held(1)

    # Observations -------------------------------------------------------------

    def timers(self):
        """Live quota timers of every runtime generation, from the real loop."""
        return [h for h in self.hass.loop._scheduled if not h.cancelled() and any(
            getattr(getattr(a, "target", None), "__func__", None) is integration.Runtime.refresh_quota
            for a in h._args or ())]

    def state(self):
        return self.hass.states.get(self.eid).state

    def assert_available(self):
        self.assertNotEqual(self.state(), "unavailable")
        self.assertEqual(self.timers(), [])

    def assert_held(self, seconds):
        self.assertEqual(self.state(), "unavailable")
        timer, = self.timers()
        remaining = timer.when() - self.hass.loop.time()
        self.assertLessEqual(remaining, seconds)
        self.assertGreater(remaining, seconds - 1 if seconds == 1 else seconds - 30)

    def assert_blocked_without_timer(self):
        self.assertEqual(self.state(), "unavailable")
        if self.runtime.is_current() and self.runtime.quota_status == "store_error":
            self.assert_held(900)
        else:
            self.assertEqual(self.timers(), [])

    async def until(self, condition):
        async with asyncio.timeout(5):
            while not condition():
                await asyncio.sleep(.01)

    async def assert_native_call_is_skipped(self):
        """Core skips an unavailable entity: no error, no router call, no attempt."""
        calls, attempts = len(self.mock.calls), self.store.read_bytes() if self.store.exists() else None
        await self.send()
        self.assertEqual(len(self.mock.calls), calls)
        self.assertEqual(self.store.read_bytes() if self.store.exists() else None, attempts)

    # Startup ------------------------------------------------------------------

    async def test_startup_without_hold_is_available(self):
        self.seed()
        await self.verified()
        self.assert_available()

    async def test_startup_complete_v3_reboot_has_capacity_without_router_send(self):
        self.seed(OTHER_BOOT,active_hold=False)
        self.wall=self.mono=100000.0
        self.budget=integration._state(self.hass)['budget']
        self.budget._clock=lambda:self.wall
        self.budget._monotonic=lambda:self.mono
        await self.verified()
        self.assert_available()
        self.assertEqual(await self.budget.quota_clock_state(),(0,0))
        prior=await self.budget.status()
        calls=len(self.mock.calls)
        with self.assertRaises(HomeAssistantError) as translated:
            await self.send()
        self.assertEqual(translated.exception.translation_key,'notify_quota')
        self.assertEqual(len(self.mock.calls),calls)
        self.assertEqual(await self.budget.status(),prior)
        self.advance(60)
        self.assertEqual((await self.status())['clock_hold_seconds'],0)
        self.assert_available()
        self.assertEqual(self.mock.sends,[])

    async def test_startup_inherited_hold_is_unavailable_with_one_timer(self):
        self.seed(OTHER_BOOT)
        await self.verified()
        self.assert_held(86400)
        await self.assert_native_call_is_skipped()
        self.assertTrue(await self.runtime.read_journal())  # Reading is unaffected.
        # Reload neither resets the durable hold nor leaves the old timer behind.
        self.assertTrue(await self.hass.config_entries.async_reload(self.entry.entry_id))
        self.assertIsNot(self.entry.runtime_data, self.runtime)
        self.assert_held(86400)

    async def test_startup_with_lost_store_is_unavailable_without_timer(self):
        self.seed()
        self.store.unlink()
        await self.verified()
        self.assert_blocked_without_timer()
        await self.assert_native_call_is_skipped()
        self.assertFalse(self.store.exists())

    # Expiry -------------------------------------------------------------------

    async def test_hold_expiry_restores_notify_and_sending(self):
        await self.verified_with_inherited_hold()
        await self.hold_with_one_second_left()
        await self.assert_native_call_is_skipped()
        calls = len(self.mock.calls)
        self.advance(1)
        self.assertEqual(self.state(), "unavailable")  # Only the timer may restore it.
        await self.until(lambda: self.state() != "unavailable")
        self.assertEqual(len(self.mock.calls), calls)  # No router probe on expiry.
        self.assert_available()
        await self.send()
        self.assertEqual(len(self.mock.sends), 1)

    async def test_wall_jump_at_inherited_expiry_does_not_start_new_hold(self):
        await self.verified_with_inherited_hold()
        await self.hold_with_one_second_left()
        old, = self.timers()
        self.advance(1)
        self.wall += 7200
        await self.until(lambda: self.state() != "unavailable")
        self.assert_available()
        self.assertTrue(old.cancelled() or old not in self.timers())
        self.assertEqual(len(self.mock.sends), 0)

    async def test_store_lost_at_expiry_stays_unavailable(self):
        await self.verified_with_inherited_hold()
        await self.hold_with_one_second_left()
        self.store.write_bytes(b"bad sqlite")
        with self.assertLogs(integration.__name__, "WARNING"):
            await self.until(lambda: self.runtime.quota_status == "store_error" and not self.runtime._quota_lock.locked())
        self.assert_blocked_without_timer()

    # Outcomes -----------------------------------------------------------------

    async def test_all_send_entry_points_share_rolling_quota(self):
        await self.configure()
        await self.set_options(enable_manual_send=True)
        self.budget = self.entry.runtime_data.budget
        self.wall = self.mono = 100000.0
        self.budget._clock = lambda: self.wall
        self.budget._monotonic = lambda: self.mono
        admin_user=await self.user("admin")
        self.admin = Context(user_id=admin_user.id)
        owner=type("Owner", (), {"user":admin_user})()
        controller=integration._state(self.hass)["panel_controller"]

        async def panel():
            await controller.load(owner)
            preview=await controller.prepare_send(owner, fixtures.TARGET, "LAB", None)
            return await controller.confirm_send(owner, preview["token"], True)

        async def form(step, data):
            return await self.hass.config_entries.options.async_configure(step["flow_id"], data)

        async def menu(name):
            step = await self.hass.config_entries.options.async_init(self.entry.entry_id)
            return await form(step, {"next_step_id": name})

        async def verify():
            return await form(await menu("verify"), {"confirm": True})

        async def manual():
            step = await form(await menu("management"), {"next_step_id": "compose"})
            review = await form(step, {"recipient": fixtures.TARGET, "message": "LAB"})
            return await form(review, {"review": "LAB", "confirm": True})

        def states():
            with closing(sqlite3.connect(self.store)) as conn:
                return conn.execute("SELECT state FROM attempts ORDER BY id").fetchall()

        self.assertEqual((await verify())["type"], "create_entry")
        await self.hass.async_block_till_done()
        self.eid = self.entry.runtime_data.notify_entities[-1].entity_id
        self.assertEqual(states(), [("router_accepted",)])
        self.advance(59)
        panel_result = await panel()
        self.assertEqual((panel_result["status"], panel_result["reason"], panel_result["waitSeconds"]), ("not_started", "quota", 1))
        manual_result = await manual()
        self.assertEqual(manual_result["reason"], "manual_not_started_quota")
        self.assertEqual(manual_result["description_placeholders"]["wait_seconds"], "1")
        with self.assertRaises(HomeAssistantError) as translated:
            await self.send()
        self.assertEqual(translated.exception.translation_key, "notify_quota")
        self.assertEqual(translated.exception.translation_placeholders, {"wait_seconds": "1"})
        self.assertEqual(len(self.mock.sends), 1)
        self.assertEqual(states(), [("router_accepted",)])
        self.advance(1)
        self.assertEqual((await manual())["reason"], "manual_accepted")
        self.advance(60)
        outcomes = await asyncio.gather(self.send(), self.send(), return_exceptions=True)
        self.assertEqual(sum(result is None for result in outcomes), 1)
        self.assertEqual(sum(isinstance(result, HomeAssistantError) for result in outcomes), 1)
        self.advance(60)
        self.assertEqual((await panel())["status"], "router_accepted")
        self.advance(60)
        await self.send()
        self.assertEqual(len(self.mock.sends), 5)
        self.assertEqual(states(), [("router_accepted",)] * 5)

        # A reload and a fresh verification form must carry the same history.
        self.advance(3359)
        await self.set_options(verified_send=False)
        self.assertIs(self.entry.runtime_data.budget, self.budget)
        result = await verify()
        self.assertEqual(result["errors"], {"base": "test_not_started_quota"})
        self.assertEqual(len(self.mock.sends), 5)
        self.assertEqual(states(), [("router_accepted",)] * 5)
        self.advance(1)
        self.assertEqual((await verify())["type"], "create_entry")
        await self.hass.async_block_till_done()
        self.assertEqual(len(self.mock.sends), 6)
        self.assertEqual(states(), [("router_accepted",)] * 6)

        # Select the higher quota through the actual administrator OptionsFlow.
        flags=dict(enable_read=True,enable_send=True,enable_manual_send=True,target=fixtures.TARGET)
        result=await form(await menu("settings"),dict(flags,quota_profile="domotica"))
        self.assertEqual(result["type"],"create_entry")
        await self.hass.async_block_till_done()
        self.assertIs(self.entry.runtime_data.budget,self.budget)
        self.assertEqual(self.budget.profile,"domotica")
        self.assertEqual(states(),[("router_accepted",)]*6)
        self.advance(60)
        await self.send()
        self.assertEqual(states(),[("router_accepted",)]*7)
        result=await form(await menu("settings"),dict(flags,quota_profile="prudente"))
        self.assertEqual(result["type"],"create_entry")
        await self.hass.async_block_till_done()
        self.assertEqual(self.budget.profile,"prudente")
        self.assertEqual(states(),[("router_accepted",)]*7)

    async def test_hot_loss_of_database_and_marker_stays_blocked_across_reload(self):
        await self.verified_with_clock()
        marker=self.budget.marker
        snapshot=self.store.read_bytes(),marker.read_bytes()
        self.store.unlink()
        marker.unlink()
        with self.assertRaises(HomeAssistantError) as translated:
            await self.status()
        self.assertEqual(translated.exception.translation_key, "quota_status_unavailable")
        self.assert_blocked_without_timer()
        self.assertTrue(await self.hass.config_entries.async_reload(self.entry.entry_id))
        self.runtime=self.entry.runtime_data
        self.assertIs(self.runtime.budget,self.budget)
        self.assert_blocked_without_timer()
        await self.assert_native_call_is_skipped()
        self.assertFalse(self.store.exists())
        self.store.write_bytes(snapshot[0])
        marker.write_bytes(snapshot[1])
        with self.assertRaises(HomeAssistantError) as translated:
            await self.status()
        self.assertEqual(translated.exception.translation_key, "quota_status_unavailable")
        self.assert_blocked_without_timer()

    async def test_store_error_on_send_then_admin_read_after_repair(self):
        await self.verified_with_clock()
        good = self.store.read_bytes()
        self.store.write_bytes(b"bad sqlite")
        with self.assertRaises(HomeAssistantError) as translated:
            await self.send()
        self.assertEqual(translated.exception.translation_key, "notify_quota_store")
        self.assert_blocked_without_timer()
        await self.assert_native_call_is_skipped()
        with self.assertRaises(HomeAssistantError) as translated:
            await self.status()
        self.assertEqual(translated.exception.translation_key, "quota_status_unavailable")
        self.assert_blocked_without_timer()
        self.assertEqual(self.store.read_bytes(), b"bad sqlite")
        self.store.write_bytes(good)
        await self.status()
        self.assert_available()
        self.assertEqual(len(self.mock.sends), 1)

    async def test_store_repair_local_timer_recovers_without_router(self):
        await self.verified_with_clock()
        good = self.store.read_bytes()
        self.store.write_bytes(b"bad sqlite")
        real_timer = integration.async_call_later
        def short_timer(hass, delay, job):
            self.assertEqual(delay, 900)
            return real_timer(hass, 1, job)
        with patch.object(integration, "async_call_later", side_effect=short_timer):
            with self.assertRaises(HomeAssistantError):
                await self.status()
        self.assertEqual(self.runtime.quota_status, "store_error")
        await self.assert_native_call_is_skipped()
        calls = len(self.mock.calls)
        self.store.write_bytes(good)
        await self.until(lambda: self.runtime.quota_status == "clear")
        self.assert_available()
        self.assertEqual(len(self.mock.calls), calls)

    async def test_rate_limit_is_an_explicit_error_not_a_hold(self):
        await self.verified_with_clock()
        with self.assertRaises(HomeAssistantError) as translated:
            await self.send()
        self.assertEqual(translated.exception.translation_key, "notify_quota")
        self.assert_available()

    async def test_manual_send_outcome_updates_notify(self):
        await self.verified_with_clock()
        await self.set_options(enable_manual_send=True)
        previous = await self.budget.status()
        self.wall += 7200
        with self.assertRaisesRegex(RouterError, "almeno un minuto"):
            await self.entry.runtime_data.send_manual(
                fixtures.TARGET, "LAB", (previous["attempt_id"], previous["last_outcome"]))
        self.assert_available()

    async def test_stale_available_state_never_bypasses_the_ledger(self):
        await self.verified_with_clock()
        self.wall += 7200  # Not observed yet: the entity is still available.
        self.assert_available()
        with self.assertRaises(HomeAssistantError) as translated:
            await self.send()
        self.assertEqual(translated.exception.translation_key, "notify_quota")
        self.runtime.quota_available = True  # Even a wrong mirror authorizes nothing.
        with self.assertRaises(HomeAssistantError) as translated:
            await self.send()
        self.assertEqual(translated.exception.translation_key, "notify_quota")
        self.assertEqual(len(self.mock.sends), 1)

    # Concurrency, revocation, cleanup -----------------------------------------

    async def test_concurrent_reads_keep_one_timer(self):
        await self.verified_with_inherited_hold()
        holds = await asyncio.gather(*(self.runtime.clock_hold_seconds() for _ in range(8)))
        self.assertEqual(set(holds), {86400})
        self.assert_held(86400)

    async def test_old_callback_cannot_touch_its_successor(self):
        await self.verified_with_inherited_hold()
        await self.hold_with_one_second_left()
        original = self.budget.quota_clock_state
        entered, release = asyncio.Event(), asyncio.Event()
        stale = []

        async def paused():
            state = await original()
            hold = state[0]
            if not entered.is_set():
                stale.append(hold)
                entered.set()
                await release.wait()
            return state

        old = self.runtime
        with patch.object(self.budget, "quota_clock_state", paused):
            await asyncio.wait_for(entered.wait(), 5)  # Really entered by the timer.
            self.advance(1)
            # The options listener reloads and retires `old`. Do not use
            # async_block_till_done: it would wait for the suspended callback.
            self.hass.config_entries.async_update_entry(
                self.entry, options={**self.entry.options, "enable_manual_send": True})
            await self.until(lambda: getattr(self.entry, "runtime_data", old) is not old
                             and self.entry.runtime_data.active)
            self.assertTrue(old._quota_lock.locked())  # Still suspended.
            self.assert_available()
            release.set()
            await self.until(lambda: not old._quota_lock.locked())
        self.assertEqual(stale, [1])  # It carried a hold and would have re-armed.
        self.assert_available()
        self.assertFalse(old.quota_available)
        calls = len(self.mock.calls)
        await old.refresh_quota()  # A callback starting after revocation.
        self.assert_available()
        self.assertEqual(len(self.mock.calls), calls)

    async def test_unload_and_failed_unload_cancel_timer(self):
        self.seed(OTHER_BOOT)
        await self.verified()
        self.assert_held(86400)
        with patch.object(self.hass.config_entries, "async_unload_platforms", return_value=False):
            self.assertFalse(await integration.async_unload_entry(self.hass, self.entry))
        self.assert_blocked_without_timer()
        self.assertTrue(await integration.async_unload_entry(self.hass, self.entry))
        self.assertEqual(self.timers(), [])

    async def test_auth_revocation_cancels_timer(self):
        self.seed(OTHER_BOOT)
        await self.verified()
        self.assert_held(86400)
        self.runtime.invalidate_auth(self.hass)
        self.assert_blocked_without_timer()
        await self.hass.async_block_till_done()

    async def test_setup_failure_after_arming_cancels_timer(self):
        self.seed(OTHER_BOOT)
        await self.verified()
        armed = []

        def fail(*args):
            armed.extend(self.timers())
            raise RuntimeError("synthetic listener")

        with patch.object(ConfigEntry, "add_update_listener", fail):
            self.assertFalse(await self.hass.config_entries.async_reload(self.entry.entry_id))
        self.assertEqual(len(armed), 1)
        self.assertEqual(self.timers(), [])


    async def test_panel_load_notify_only_observes_hold_without_sending(self):
        await self.verified_with_inherited_hold()
        self.assertFalse(self.entry.options.get('enable_manual_send', False))
        controller = integration._state(self.hass)['panel_controller']
        owner = type('Owner', (), {'user': await self.hass.auth.async_get_user(self.admin.user_id), 'subscriptions': {}})()
        sends = list(self.mock.sends)
        try:
            result = await controller.load(owner)
            self.assertEqual(result['clockHoldSeconds'], 86400)
            self.assertFalse(result['manualEnabled'])
            self.assertTrue(result['readEnabled'])
            self.assertFalse(result['quotaUnavailable'])
            self.assert_held(86400)
            self.assertEqual(self.mock.sends, sends)
            await self.assert_native_call_is_skipped()
        finally:
            controller._drop(id(owner))


if __name__ == "__main__":
    fixtures.unittest.main()
