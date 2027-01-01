"""Reservation and settlement with real SQLite, before any network transport."""
import asyncio
from pathlib import Path
import tempfile
import unittest

from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.router import RouterClient, RouterUnavailableError, SendPreflightError


class ReservationPolicy(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name, "quota.sqlite3")
        self.now = 6000
        self.budget = self.ledger()
        # Isolate the transport boundary. Login deliberately fails before apply.
        self.client = RouterClient.__new__(RouterClient)
        self.client._lock = asyncio.Lock()
        self.client._sid = None
        # __new__ bypasses normal initialization; model its default no-op guard.
        self.client.before_login = lambda: None
        self.client._login = self.unavailable
        self.logins = 0

    def ledger(self):
        budget = AttemptBudget(self.path)
        budget._clock = budget._monotonic = lambda: self.now
        budget._boot_id = lambda: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        return budget

    async def unavailable(self, guard, authorize):
        self.assertTrue(self.client._lock.locked())
        self.assertEqual((await self.budget.status())["last_outcome"], "uncertain")
        self.logins += 1
        raise RouterUnavailableError("synthetic transport failure")

    async def send(self, reason):
        with self.assertRaises(SendPreflightError) as caught:
            await self.client.send_sms("+39000000000", "LAB",
                                       reserve=self.budget.reserve, settle=self.budget.settle)
        self.assertEqual(caught.exception.reason, reason)

    async def test_block_time_consumes_one_reserved_attempt(self):
        from custom_components.vz_fritz_sms.router import RouterBlockTimeError

        async def blocked(guard, authorize):
            self.logins += 1
            raise RouterBlockTimeError("synthetic block", "4")

        self.client._login = blocked
        await self.send("block_time")
        self.assertEqual(self.logins, 1)
        self.assertEqual((await self.budget.status())["attempt_id"], 1)
        self.assertEqual((await self.budget.status())["last_outcome"], "not_started")
        await self.send("quota")
        self.assertEqual(self.logins, 1)

    async def test_cancelled_invalid_reservation_never_settles_another_id(self):
        entered, release = asyncio.Event(), asyncio.Event()
        await self.budget.reserve()  # ID 1 must survive a malformed bool result.

        async def reserve():
            entered.set()
            await release.wait()
            return True

        settlements = []

        async def settle(ident, outcome):
            settlements.append((ident, outcome))
            await self.budget.settle(ident, outcome)

        task = asyncio.create_task(self.client.send_sms(
            "+39000000000", "LAB", reserve=reserve, settle=settle))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            task.cancel()
            await asyncio.sleep(0)
        finally:
            release.set()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        self.assertEqual(settlements, [])
        self.assertEqual(self.logins, 0)
        self.assertEqual((await self.budget.status())["last_outcome"], "uncertain")
        self.assertFalse(self.client._lock.locked())

    async def test_guard_revoked_under_lock_never_reserves(self):
        from custom_components.vz_fritz_sms.router import RouterError
        revoked=False
        def guard():
            if revoked:
                raise RouterError("synthetic authorization revoked")
        async with self.client._lock:
            task=asyncio.create_task(self.client.send_sms(
                "+39000000000","LAB",guard=guard,
                reserve=self.budget.reserve,settle=self.budget.settle))
            async with asyncio.timeout(5):
                while not self.client._lock._waiters:
                    await asyncio.sleep(0)
            revoked=True
        with self.assertRaises(SendPreflightError):
            await asyncio.wait_for(task,5)
        self.assertEqual(self.logins,0)
        self.assertFalse(self.path.exists())

    async def test_cancelled_committed_reservation_counts_without_login(self):
        entered, release = asyncio.Event(), asyncio.Event()
        async def reserve():
            ident=await self.budget.reserve()
            entered.set()
            await release.wait()
            return ident
        task=asyncio.create_task(self.client.send_sms(
            "+39000000000","LAB",reserve=reserve,settle=self.budget.settle))
        try:
            await asyncio.wait_for(entered.wait(),5)
            task.cancel()
            await asyncio.sleep(0)
        finally:
            release.set()
        result,=await asyncio.wait_for(asyncio.gather(task,return_exceptions=True),5)
        self.assertIsInstance(result,asyncio.CancelledError)
        self.assertEqual(self.logins,0)
        self.assertEqual((await self.budget.status())["last_outcome"],"not_started")
        await self.send("quota")

    async def test_not_started_counts_against_both_windows(self):
        await self.send("connection")
        self.assertEqual((await self.budget.status())["last_outcome"], "not_started")
        self.now += 59
        await self.send("quota")
        self.assertEqual(self.logins, 1)
        self.now += 1
        for _ in range(4):
            await self.send("connection")
            self.now += 60
        self.assertEqual(self.logins, 5)
        self.budget = self.ledger()
        self.now = 9599
        await self.send("quota")
        self.assertEqual(self.logins, 5)
        self.now += 1
        await self.send("connection")
        self.assertEqual(self.logins, 6)
        self.assertEqual((await self.budget.status())["last_outcome"], "not_started")

    async def test_settlement_holds_lock_and_next_send_sees_spent_attempt(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def settle(ident, outcome):
            self.assertTrue(self.client._lock.locked())
            entered.set()
            await release.wait()
            await self.budget.settle(ident, outcome)

        first = asyncio.create_task(self.client.send_sms(
            "+39000000000", "LAB", reserve=self.budget.reserve, settle=settle))
        second = None
        try:
            await asyncio.wait_for(entered.wait(), 5)
            self.assertEqual((await self.budget.status())["last_outcome"], "uncertain")
            second = asyncio.create_task(self.send("quota"))
            async with asyncio.timeout(5):
                while not self.client._lock._waiters:
                    self.assertFalse(second.done())
                    await asyncio.sleep(0)
            self.assertEqual(self.logins, 1)
        finally:
            release.set()
            with self.assertRaises(SendPreflightError) as caught:
                await asyncio.wait_for(first, 5)
            self.assertEqual(caught.exception.reason, "connection")
            if second is not None:
                await asyncio.wait_for(second, 5)
        self.assertEqual((await self.budget.status())["last_outcome"], "not_started")
        self.assertEqual(self.logins, 1)
        self.assertFalse(self.client._lock.locked())
