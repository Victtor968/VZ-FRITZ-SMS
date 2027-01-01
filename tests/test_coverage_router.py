"""Independent branch tests for router.py. Synthetic data, loopback TLS only."""
import asyncio
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing

from aiohttp import web, ClientSession, ClientResponse

from custom_components.vz_fritz_sms import router as r
from custom_components.vz_fritz_sms.budget import AttemptBudget, DeletionLedger
from tests.test_protocol import make_tls, SECRET, PASSWORD, TARGET, SID
from tests.test_selective_delete import DeleteMock, row

LIMIT = 262144


class FaultMock(DeleteMock):
    """DeleteMock plus explicit per-step wire faults and a working send dialogue."""

    def __init__(self):
        super().__init__()
        self.fault = {}
        self.final_sends = []
        self.list_reads = 0
        self.on_list = None

    async def handle(self, request):
        data = dict(await request.post()) if request.method == "POST" else dict(request.query)
        path = request.path
        if path == "/raw":
            return await self.raw(request)
        if path == "/login_sid.lua" and "logout" in data and self.fault.get("logout"):
            self.calls.append((path, data.copy()))
            return web.Response(status=500)
        if path == "/data.lua" and data.get("page") == "smsList" and "delete" not in data:
            self.list_reads += 1
            if self.on_list:
                self.on_list(self.list_reads)
            if "list" in self.fault:
                self.calls.append((path, data.copy()))
                return web.json_response(self.fault["list"])
        if path == "/data.lua" and data.get("page") == "smsSendMsg":
            self.calls.append((path, data.copy()))
            if "confirmed" in data:
                self.final_sends.append(data["newMessage"])
                return web.json_response({"data": {"second_apply": "ok"}})
            if "second_apply" in data:
                self.second = True
                return web.json_response(
                    {"data": {"second_apply": self.fault.get("second", "twofactor")}})
            return web.json_response({"data": {"new_uid": "42"}})
        if path == "/twofactor.lua":
            if "tfa_googleauth" in data and "err" in self.fault:
                self.calls.append((path, data.copy()))
                return web.json_response({"err": self.fault["err"]})
            if "tfa_active" in data and "active" in self.fault:
                self.calls.append((path, data.copy()))
                return web.json_response(self.fault["active"])
        return await super().handle(request)

    async def raw(self, request):
        body = self.fault["body"]
        response = web.StreamResponse()
        response.content_length = len(body)
        await response.prepare(request)
        for start in range(0, len(body), self.fault.get("chunk", len(body))):
            await response.write(body[start:start + self.fault.get("chunk", len(body))])
            await asyncio.sleep(0.01)
        await response.write_eof()
        return response


class BufferedResponse(ClientResponse):
    """Scheduling control only: hand over the response once the real body arrived."""

    async def start(self, connection):
        await super().start(connection)
        await self.content.wait_eof()
        return self


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        context, self.pin = make_tls(self.tmp.name)
        self.mock = FaultMock()
        app = web.Application()
        app.router.add_route("*", "/{any:.*}", self.mock.handle)
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        self.addAsyncCleanup(self.runner.cleanup)
        site = web.TCPSite(self.runner, "127.0.0.1", 0, ssl_context=context)
        await site.start()
        self.base = "https://127.0.0.1:%d" % site._server.sockets[0].getsockname()[1]
        self.session = ClientSession()
        self.addAsyncCleanup(self.session.close)
        self.client = r.RouterClient(self.base, self.pin, "synthetic", PASSWORD, SECRET, self.session)
        self.ledger = DeletionLedger(self.tmp.name + "/delete.sqlite3")

    def paths(self, key):
        return [d for _, d in self.mock.calls if key in d]


class ValidationTests(unittest.TestCase):
    def test_host_rejects_non_string_and_accepts_private(self):
        for value in (None, 3232235521, b"192.168.1.1"):
            with self.assertRaisesRegex(r.RouterError, "IPv4"):
                r.validate_host(value)
        self.assertEqual(r.validate_host("10.1.2.3"), "10.1.2.3")

    def test_pin_normalises_or_rejects(self):
        expected = bytes(range(32))
        colon = ":".join("%02X" % byte for byte in expected)
        self.assertEqual(r.validate_pin(colon), expected)
        self.assertEqual(r.validate_pin(colon.replace(":", " ")), expected)
        for value in (None, expected, "ab" * 31, "zz" * 32, "ab" * 33):
            with self.assertRaisesRegex(r.RouterError, "SHA-256"):
                r.validate_pin(value)

    def test_credentials_bounds_and_totp_shapes(self):
        self.assertEqual(r.validate_credentials("u" * 256, "p" * 1024, "jbsw y3dp ehpk 3pxp"), SECRET)
        for user, password in ((None, "p"), ("  ", "p"), ("u" * 257, "p"), ("u", None),
                               ("u", ""), ("u", "p" * 1025)):
            with self.assertRaisesRegex(r.RouterAuthError, "Credenziali"):
                r.validate_credentials(user, password, SECRET)
        # not text, too short, bad alphabet, and a length base32 itself refuses
        # "MFRGGZDF" is valid base32: only the minimum-length rule can reject it.
        for secret in (None, 12, "MFRGGZDF", "ABC", "1" * 16, "A" * 17):
            with self.assertRaisesRegex(r.RouterAuthError, "TOTP"):
                r.validate_credentials("u", "p", secret)

    def test_utf16_limit_is_enforced_by_the_character_filter(self):
        """Astral and surrogate characters never reach the UTF-16 length check."""
        r.validate_message("a" * 70)
        for value in ("a" * 68 + "\U00010000", "\U00020000" * 36, "\ud800"):
            with self.assertRaisesRegex(r.RouterError, "non supportati"):
                r.validate_message(value)

    def test_duplicate_json_keys(self):
        self.assertEqual(json.loads('{"a":1,"b":2}', object_pairs_hook=r.unique_fields), {"a": 1, "b": 2})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            json.loads('{"sid":1,"sid":2}', object_pairs_hook=r.unique_fields)

    def test_challenge_rejects_wrong_version_and_rounds(self):
        for value in ("1$10$aabb$10$ccdd", "2$0$aabb$10$ccdd", "2$10$abc$10$ccdd", None):
            with self.assertRaisesRegex(r.RouterError, "PBKDF2"):
                r.challenge_response(value, "synthetic")
        self.assertTrue(r.challenge_response("2$10$aabb$10$ccdd", "synthetic").startswith("ccdd$"))

    def test_journal_rejects_untrusted_shapes(self):
        cases = (
            (["text"], "messaggio router"),
            ([{"text": 1.5}], "messaggio router"),
            ([{"text": "x" * 1001}], "messaggio router"),
            ([{"text": "a", "incoming": 1}], "Direzione"),
        )
        for messages, error in cases:
            with self.assertRaisesRegex(r.RouterError, error):
                r.journal_fields(messages)
        self.assertEqual(r.journal_fields([{"text": "a", "incoming": True}])[0]["direction"], "incoming")

    def test_snapshot_digest_refuses_unserialisable_unknown_field(self):
        for value in (float("nan"), object()):
            with self.assertRaisesRegex(r.RouterError, "non verificabile"):
                r.journal_fields([{"text": "a", "extra": value}], full_snapshot=True)
            self.assertNotIn("extra", r.journal_fields([{"text": "a", "extra": value}])[0])

    def test_deletion_index_requires_bounded_complete_rows(self):
        good = r.journal_fields([row(1)], full_snapshot=True)
        self.assertEqual(list(r.deletion_index(good)), [1])
        for messages in (None, good * 101):
            with self.assertRaisesRegex(r.RouterError, "Registro non verificabile"):
                r.deletion_index(messages)
        for broken in ({"date": ""}, {"date": 1}, {"text": 1}, {"status": "6"}):
            with self.assertRaisesRegex(r.RouterError, "Schema"):
                r.deletion_index([dict(good[0], **broken)])
        for digest in (None, 5, "f" * 63, "G" * 64):
            with self.assertRaisesRegex(r.RouterError, "Impronta"):
                r.deletion_index([dict(good[0], _snapshot_digest=digest)])

    def test_client_requires_https_and_full_pin(self):
        for base, pin in (("http://192.168.1.1", b"x" * 32), ("https://192.168.1.1", b"x" * 31)):
            with self.assertRaisesRegex(r.RouterError, "HTTPS"):
                r.RouterClient(base, pin, "u", "p", SECRET, None)


class ResponseBoundaryTests(Base):
    async def fetch(self, body, *, chunk=None, xml=False, client=None):
        self.mock.fault["body"] = body
        if chunk:
            self.mock.fault["chunk"] = chunk
        return await (client or self.client)._request("GET", "raw", xml=xml)

    def document(self, size):
        return b'{"pad":"' + b"a" * (size - 10) + b'"}'

    async def test_chunked_body_is_reassembled_up_to_exact_limit(self):
        result = await self.fetch(self.document(LIMIT), chunk=40000)
        self.assertEqual(len(result["pad"]), LIMIT - 10)

    async def test_chunked_oversize_body_rejected(self):
        with self.assertRaisesRegex(r.RouterError, "troppo grande"):
            await self.fetch(self.document(LIMIT + 1), chunk=40000)

    async def test_fully_buffered_oversize_body_rejected(self):
        async with ClientSession(response_class=BufferedResponse, read_bufsize=2 * LIMIT) as session:
            client = r.RouterClient(self.base, self.pin, "synthetic", PASSWORD, SECRET, session)
            with self.assertRaisesRegex(r.RouterError, "troppo grande"):
                await self.fetch(self.document(LIMIT + 1), client=client)
            result = await self.fetch(self.document(LIMIT), client=client)
            self.assertEqual(len(result["pad"]), LIMIT - 10)

    async def test_hostile_xml_and_non_object_json_rejected(self):
        for body in (b'<!DOCTYPE a><a/>', b'<!ENTITY x "y"><a/>', b"<a>\x00</a>"):
            with self.assertRaisesRegex(r.RouterError, "XML"):
                await self.fetch(body, xml=True)
        with self.assertRaisesRegex(r.RouterError, "JSON"):
            await self.fetch(b"[1]")
        self.assertEqual((await self.fetch(b"<a/>", xml=True)).tag, "a")

    async def test_json_sid_is_validated_before_adoption(self):
        await self.fetch(('{"sid":"%s"}' % SID).encode())
        self.assertEqual(self.client._sid, SID)
        with self.assertRaisesRegex(r.RouterError, "Sessione"):
            await self.fetch(b'{"sid":"0000000000000000"}')
        self.assertEqual(self.client._sid, SID)

    async def test_failed_logout_still_forgets_sid_and_releases_lock(self):
        self.mock.fault["logout"] = True
        await self.client.check()
        self.assertEqual(len(self.paths("logout")), 1)
        self.assertIsNone(self.client._sid)
        self.assertFalse(self.client._lock.locked())


class JournalFailureTests(Base):
    async def test_missing_list_is_safe_error_after_logout(self):
        for reply in ({}, {"data": None}):
            self.mock.fault["list"] = reply
            with self.assertRaisesRegex(r.RouterError, "non disponibile"):
                await self.client.read_journal()
            self.assertFalse(self.mock.auth)

    async def test_delete_store_unreadable_before_login(self):
        from unittest.mock import AsyncMock, patch
        snapshot = await self.client.read_journal(full_snapshot=True)
        with patch.object(self.ledger, "status", AsyncMock(side_effect=r.RouterError("synthetic"))), \
             patch.object(self.client, "_login", AsyncMock()) as login:
            result = await self.client.delete_selected(
                snapshot, [10], guard=lambda: None, ledger=self.ledger, expected_generation=0)
        self.assertEqual(result, {"status": "store_unavailable", "confirmed": 0, "uncertain": 0, "remaining": 1})
        login.assert_not_awaited()
        self.assertEqual(self.mock.deletes, [])
        self.assertEqual((await self.ledger.status())["generation"], 0)

    async def test_delete_stops_without_mutation_when_list_missing(self):
        snapshot = await self.client.read_journal(full_snapshot=True)
        self.mock.fault["list"] = {"data": {}}
        result = await self.client.delete_selected(
            snapshot, [10], guard=lambda: None, ledger=self.ledger, expected_generation=0)
        self.assertEqual(result, {"status": "unavailable", "confirmed": 0, "uncertain": 0, "remaining": 1})
        self.assertEqual(self.mock.deletes, [])
        self.assertEqual((await self.ledger.status())["generation"], 0)


class DeleteDurabilityTests(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.snapshot = await self.client.read_journal(full_snapshot=True)

    def delete(self, ids, **kwargs):
        kwargs.setdefault("guard", lambda: None)
        return self.client.delete_selected(
            self.snapshot, ids, ledger=self.ledger, expected_generation=0, **kwargs)

    async def test_change_between_reservation_and_post(self):
        original = self.ledger.reserve

        async def reserve(*args):
            generation = await original(*args)
            self.mock.records[2]["text"] = "Arrived during disk write"
            return generation

        self.ledger.reserve = reserve
        result = await self.delete([10])
        self.assertEqual(result["status"], "changed")
        self.assertEqual(self.mock.deletes, [])
        self.assertEqual(await self.ledger.status(), dict(result, generation=1))

    async def test_outcome_write_failure_after_delete_stays_uncertain(self):
        async def record(*args):
            raise r.RouterError("synthetic storage failure")

        self.ledger.record = record
        result = await self.delete([10, 11])
        self.assertEqual(result, {"status": "uncertain", "confirmed": 0, "uncertain": 1, "remaining": 1})
        self.assertEqual(self.mock.deletes, [10])
        self.assertEqual((await self.ledger.status())["status"], "uncertain")

    async def test_settlement_failure_before_post_reports_uncertain(self):
        original = self.ledger.reserve
        allowed = True

        async def reserve(*args):
            nonlocal allowed
            generation = await original(*args)
            allowed = False
            return generation

        async def record(*args):
            raise r.RouterError("synthetic storage failure")

        def guard():
            if not allowed:
                raise r.RouterError("revoked")

        self.ledger.reserve, self.ledger.record = reserve, record
        result = await self.delete([10, 11], guard=guard)
        self.assertEqual(result, {"status": "uncertain", "confirmed": 0, "uncertain": 1, "remaining": 1})
        self.assertEqual(self.mock.deletes, [])

    async def test_failed_reservation_returns_unavailable(self):
        async def reserve(*args):
            raise r.RouterError("synthetic storage failure")

        self.ledger.reserve = reserve
        result = await self.delete([10])
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(self.mock.deletes, [])
        self.assertFalse(self.mock.auth)

    async def cancel_failing_reserve(self, corrupt):
        entered, release = asyncio.Event(), asyncio.Event()
        original = self.ledger.reserve

        async def reserve(*args):
            if corrupt:
                await original(*args)
                with closing(sqlite3.connect(self.ledger.path)) as connection, connection:
                    connection.execute("PRAGMA user_version=9")
            entered.set()
            await release.wait()
            raise r.RouterError("synthetic storage failure")

        self.ledger.reserve = reserve
        task = asyncio.create_task(self.delete([10]))
        await asyncio.wait_for(entered.wait(), 5)
        task.cancel()
        await asyncio.sleep(0)
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        self.assertEqual(self.mock.deletes, [])
        self.assertFalse(self.mock.auth)
        self.assertFalse(self.client._lock.locked())

    async def test_cancel_while_reservation_fails_leaves_ledger_untouched(self):
        await self.cancel_failing_reserve(False)
        self.assertEqual((await self.ledger.status())["generation"], 0)

    async def test_cancel_survives_unreadable_ledger_during_settlement(self):
        await self.cancel_failing_reserve(True)
        with self.assertRaises(r.RouterError):
            await self.ledger.status()


class SendTests(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.settled = []

    async def reserve(self):
        return 7

    async def settle(self, ident, outcome):
        self.settled.append((ident, outcome))

    def send(self, **kwargs):
        kwargs.setdefault("reserve", self.reserve)
        kwargs.setdefault("settle", self.settle)
        return self.client.send_sms(TARGET, "Prova", **kwargs)

    async def test_positive_control_and_stale_rate_window_is_pruned(self):
        budget = AttemptBudget(self.tmp.name + "/attempts.sqlite3")
        now = 6000
        budget._clock = budget._monotonic = lambda: now
        for _ in range(5):
            ident = await budget.reserve()
            await budget.settle(ident, "not_started")
            now += 60
        now = 92640
        async def settle(ident, outcome):
            await budget.settle(ident, outcome)
            await self.settle(ident, outcome)
        await self.send(reserve=budget.reserve, settle=settle)
        self.assertEqual(self.mock.final_sends, ["Prova"])
        self.assertEqual(self.settled, [(6, "router_accepted")])
        with closing(sqlite3.connect(budget.path)) as conn:
            self.assertEqual(conn.execute("SELECT id,state FROM attempts").fetchall(),
                             [(6, "router_accepted")])

    async def assert_uncertain(self, key, value):
        self.mock.fault[key] = value
        with self.assertRaises(r.SendUncertain):
            await self.send()
        self.assertEqual(self.mock.final_sends, [])
        self.assertEqual(self.settled, [(7, "uncertain")])
        self.assertFalse(self.mock.auth)

    async def test_missing_second_step_never_confirms(self):
        await self.assert_uncertain("second", "unexpected")
        self.assertEqual(self.paths("tfa_googleauth"), [])

    async def test_unverifiable_totp_reply_never_confirms(self):
        await self.assert_uncertain("err", "0")
        self.assertEqual(self.paths("tfa_active"), [])

    async def test_inactive_second_factor_never_confirms(self):
        await self.assert_uncertain("active", {"active": True, "done": False})
        self.assertEqual(self.paths("confirmed"), [])

    async def test_reservation_error_is_preserved_without_network(self):
        error = r.SendPreflightError("synthetic quota diagnostic")

        async def reserve():
            raise error

        with self.assertRaises(r.SendPreflightError) as caught:
            await self.send(reserve=reserve)
        self.assertIs(caught.exception, error)
        self.assertEqual(self.mock.calls, [])
        self.assertEqual(self.settled, [])

    async def test_cancel_during_failing_reservation(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def reserve():
            entered.set()
            await release.wait()
            raise r.RouterError("synthetic storage failure")

        task = asyncio.create_task(self.send(reserve=reserve))
        await asyncio.wait_for(entered.wait(), 5)
        task.cancel()
        await asyncio.sleep(0)
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        self.assertEqual((self.mock.calls, self.settled), ([], []))
        self.assertFalse(self.client._lock.locked())
        # A failed reservation leaves no second, volatile quota to clear.
        budget = AttemptBudget(self.tmp.name + "/attempts.sqlite3")
        await self.send(reserve=budget.reserve, settle=budget.settle)
        self.assertEqual(self.mock.final_sends, ["Prova"])
        self.assertEqual((await budget.status())["last_outcome"], "router_accepted")

    async def test_process_interrupt_with_failed_settlement(self):
        """Preserve an original process interruption if durable settlement also fails."""
        class Interrupt(BaseException):
            pass

        calls = []

        def guard():
            calls.append(1)
            if len(calls) == 2:  # after the reservation, before any network
                raise Interrupt()

        async def settle(ident, outcome):
            self.settled.append((ident, outcome))
            raise r.RouterError("synthetic storage failure")

        with self.assertRaises(Interrupt):
            await self.send(guard=guard, settle=settle)
        self.assertEqual(self.settled, [(7, "not_started")])
        self.assertEqual(self.mock.calls, [])
        self.assertFalse(self.client._lock.locked())


if __name__ == "__main__":
    unittest.main()
