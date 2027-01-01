"""Deterministic cancellation boundaries with no real router or SMS."""
import asyncio
import sys
import unittest
from tests import test_transaction_boundaries as fixtures
from tests.test_transaction_boundaries import TARGET, RouterError


class CancellationRegressions(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.BoundaryTests.asyncSetUp
    asyncTearDown = fixtures.BoundaryTests.asyncTearDown
    guard = fixtures.BoundaryTests.guard

    async def cancel_twice(self, task):
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.sleep(0)
        self.assertFalse(task.done(), 'transaction cleanup escaped the router lock')
        self.assertTrue(self.c._lock.locked())

    async def test_cancel_during_reservation_settles_without_network(self):
        reached, release = asyncio.Event(), asyncio.Event()
        async def reserve_slow():
            ident = await self.b.reserve()
            reached.set()
            await release.wait()
            return ident
        task = asyncio.create_task(self.c.send_sms(TARGET, 'Synthetic canary', guard=self.guard, reserve=reserve_slow, settle=self.b.settle))
        try:
            await asyncio.wait_for(reached.wait(), 5)
            await self.cancel_twice(task)
        finally:
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, 5)
        self.assertEqual(self.mock.calls, [])
        self.assertEqual((await self.b.status())['last_outcome'], 'not_started')
        with self.assertRaises(RouterError):
            await self.b.reserve()

    async def test_cancel_during_settlement_keeps_lock_until_durable(self):
        reached, release = asyncio.Event(), asyncio.Event()
        self.mock.pause = 'none'
        async def settle_slow(ident, state):
            reached.set()
            await release.wait()
            await self.b.settle(ident, state)
        task = asyncio.create_task(self.c.send_sms(TARGET, 'Synthetic canary', guard=self.guard, reserve=self.b.reserve, settle=settle_slow))
        try:
            await asyncio.wait_for(reached.wait(), 5)
            await self.cancel_twice(task)
        finally:
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, 5)
        self.assertEqual(len(self.mock.sends), 1)
        self.assertEqual((await self.b.status())['last_outcome'], 'router_accepted')
        self.assertFalse(self.mock.auth)
        with self.assertRaises(RouterError):
            await self.b.reserve()

    async def test_cancel_during_read_logout_does_not_release_lock(self):
        self.mock.pause='logout'
        task=asyncio.create_task(self.c.read_journal(guard=self.guard))
        try:
            await asyncio.wait_for(self.mock.reached.wait(),5)
            await self.cancel_twice(task)
        finally:
            self.mock.release.set()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task,5)
        self.assertFalse(self.mock.auth)
        self.assertEqual(len(self.mock.sends),0)

    async def test_process_crash_after_router_accept_preserves_uncertain_quota(self):
        self.mock.pause='none'
        child = """
import asyncio, os, sys
from aiohttp import ClientSession
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.router import RouterClient
from tests.test_protocol import SECRET,PASSWORD,TARGET
async def main():
    base,pin,path=sys.argv[1:]
    budget=AttemptBudget(path)
    async with ClientSession() as session:
        c=RouterClient(base,bytes.fromhex(pin),'synthetic',PASSWORD,SECRET,session)
        async def crash(ident,state):
            os._exit(77 if state=='router_accepted' else 78)
        await c.send_sms(TARGET,'Synthetic canary',reserve=budget.reserve,settle=crash)
asyncio.run(main())
"""
        process=await asyncio.create_subprocess_exec(sys.executable,'-c',child,self.c.base,self.c.fingerprint.fingerprint.hex(),str(self.b.path),stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.DEVNULL)
        self.assertEqual(await asyncio.wait_for(process.wait(),10),77)
        self.assertEqual(len(self.mock.sends),1)
        self.assertFalse(self.mock.auth)
        restarted=type(self.b)(self.b.path)
        self.assertEqual((await restarted.status())['last_outcome'],'uncertain')
        with self.assertRaises(RouterError):
            await restarted.reserve()
