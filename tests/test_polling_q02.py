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
        await self.hass.config_entries.async_reload(self.entry.entry_id)
        runtime = self.entry.runtime_data
        poller = runtime.poller
        with patch.object(runtime.client,"poll_journal") as call:
            await poller.async_refresh()
            call.assert_not_called()
        self.hass.data["vz_fritz_sms"].pop("poll_block_until")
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
