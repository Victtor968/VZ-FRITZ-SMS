"""Opt-in journal observation. Only ephemeral fingerprints and one empty event."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from enum import StrEnum
import hashlib
import hmac
import json
import logging
import secrets
import time

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN
from .router import RouterError, RouterAuthError, RouterBlockTimeError, RouterLoginConfirmationRequired

_LOGGER = logging.getLogger(__name__)


class PollStopReason(StrEnum):
    NONE = "none"
    RETIRED = "retired"
    BLOCK_TIME = "block_time"
    CAPACITY = "capacity"
    AUTH = "auth"
    SYSTEM_DISABLED = "system_disabled"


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
        self.stop_reason = PollStopReason.NONE.value
        self.observation_status = "baseline"

    def start(self):
        self.remove_listener = self.async_add_listener(lambda: None)

    def stop(self, reason=PollStopReason.RETIRED):
        if self.stopped:
            return
        self.stopped = True
        self.stop_reason = reason.value
        if reason in (PollStopReason.BLOCK_TIME, PollStopReason.CAPACITY, PollStopReason.AUTH):
            _LOGGER.warning("Automatic SMS observation stopped")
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
        if self.stopped or self.runtime.entry.pref_disable_polling:
            return
        if (self.runtime.hass.data[DOMAIN].get("login_confirmation_required")
                or time.monotonic() < self.runtime.hass.data[DOMAIN].get("poll_block_until",0)):
            self.stop(PollStopReason.BLOCK_TIME)
            return
        self.task = asyncio.current_task()
        try:
            self.runtime.guard('read')
            def revoke():
                self.stop(PollStopReason.AUTH)
                self.runtime.invalidate_auth(self.runtime.hass)

            messages = await self.runtime.client.poll_journal(
                guard=lambda: self.runtime.guard('read'),
                on_auth_error=revoke)
            if messages is None:
                return
            self.runtime.guard('read')
            current = self.fingerprints(messages)
            if self.seen is None:
                self.seen = set()
            if len(self.seen | current) > 1000:
                # A bounded cache cannot safely forget old identities.
                self.stop(PollStopReason.CAPACITY)
                return
            else:
                changed = not self.baseline_needed and bool(current - self.seen)
                self.baseline_needed = False
                self.seen.update(current)
                if changed:
                    self.hass.bus.async_fire(f'{DOMAIN}_incoming_observed')
            self.observation_status = "observing"
            self.update_interval = self.period
        except RouterLoginConfirmationRequired:
            self.stop(PollStopReason.BLOCK_TIME)
        except RouterBlockTimeError as err:
            state = self.runtime.hass.data[DOMAIN]
            state["poll_block_until"] = max(state.get("poll_block_until", 0), time.monotonic() + err.seconds)
            self.stop(PollStopReason.BLOCK_TIME)
        except RouterAuthError:
            self.stop(PollStopReason.AUTH)
        except (RouterError, TimeoutError):
            self.baseline_needed = True
            self.observation_status = "stale"
            self.update_interval = min(self.update_interval * 2, max(self.period, timedelta(hours=4)))
        finally:
            self.task = None
