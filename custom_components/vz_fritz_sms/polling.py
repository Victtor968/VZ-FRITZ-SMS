"""Opt-in journal observation. Only ephemeral fingerprints and one empty event."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import hashlib
import hmac
import json
import logging
import secrets
import time

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN
from .router import RouterError, RouterAuthError, RouterBlockTimeError

_LOGGER = logging.getLogger(__name__)


class JournalPoller(DataUpdateCoordinator):
    def __init__(self, runtime, minutes):
        super().__init__(runtime.hass, _LOGGER, name=DOMAIN,
                         config_entry=runtime.entry, update_interval=timedelta(minutes=minutes),
                         always_update=False)
        self.runtime = runtime
        self.period = timedelta(minutes=minutes)
        self.key = secrets.token_bytes(32)
        self.seen = None
        self.baseline_needed = True
        self.task = None
        self.remove_listener = None
        self.stopped = False
        self.observation_status = "baseline"

    def start(self):
        self.remove_listener = self.async_add_listener(lambda: None)

    def stop(self):
        self.stopped = True
        self.observation_status = "stopped"
        self.seen = None
        if self.remove_listener is not None:
            self.remove_listener()
            self.remove_listener = None
        if self.task is not None and self.task is not asyncio.current_task():
            self.task.cancel()

    def fingerprints(self, messages):
        result = set()
        for item in messages:
            if item.get('direction') != 'incoming':
                continue
            # Exclude mutable read/status flags. UID reuse with changed
            # immutable message fields is a distinct observation.
            identity = [item.get(k) for k in ('uid','id','messageId','date','time','timestamp','sender','from')]
            identity.append(next(item[k] for k in ('text','message','body','content') if k in item))
            result.add(hmac.digest(self.key, json.dumps(identity).encode(), hashlib.sha256))
        return result

    async def _async_update_data(self):
        if self.stopped or time.monotonic() < self.runtime.hass.data[DOMAIN].get("poll_block_until",0):
            return
        self.task = asyncio.current_task()
        try:
            self.runtime.guard('read')
            messages = await self.runtime.client.poll_journal(
                guard=lambda: self.runtime.guard('read'),
                on_auth_error=lambda: self.runtime.invalidate_auth(self.runtime.hass))
            if messages is None:
                return
            self.runtime.guard('read')
            current = self.fingerprints(messages)
            if self.seen is None:
                self.seen = set()
            if len(self.seen | current) > 1000:
                # A bounded cache cannot safely forget old identities.
                self.stop()
                return
            else:
                changed = not self.baseline_needed and bool(current - self.seen)
                self.baseline_needed = False
                self.seen.update(current)
                if changed:
                    self.hass.bus.async_fire(f'{DOMAIN}_incoming_observed')
            self.observation_status = "observing"
            self.update_interval = self.period
        except RouterBlockTimeError as err:
            self.runtime.hass.data[DOMAIN]["poll_block_until"] = time.monotonic() + err.seconds
            self.stop()
        except RouterAuthError:
            self.stop()
        except (RouterError, TimeoutError):
            self.baseline_needed = True
            self.observation_status = "stale"
            self.update_interval = min(self.update_interval * 2, max(self.period, timedelta(hours=4)))
        finally:
            self.task = None
