"""One-shot verification intent and durable previous-attempt compare."""
from contextlib import closing
import pathlib,sqlite3,tempfile,unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock,PropertyMock,patch
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.config_flow import VZFritzSMSOptions
from custom_components.vz_fritz_sms.router import RouterError,SendUncertain

class DurableIntent(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=pathlib.Path(self.tmp.name,'attempts.db');self.now=6000
    def budget(self):
        b=AttemptBudget(self.path);b._clock=lambda:self.now;b._monotonic=lambda:self.now;return b
    async def test_old_verification_forms_blocked_even_after_quota_window(self):
        b=self.budget();i=await b.reserve((None,'none'));await b.settle(i,'uncertain');self.now+=61
        with self.assertRaises(RouterError):await self.budget().reserve((None,'none'))
        self.assertEqual((await self.budget().status())['last_outcome'],'uncertain')
        # New explicit confirmation bound to observed prior outcome can reserve.
        j=await self.budget().reserve((i,'uncertain'));self.assertNotEqual(i,j)
        self.assertEqual((await self.budget().status())['attempt_id'],j)
    async def test_legacy_marker_failure_after_version_commit_recovers_records(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, state TEXT NOT NULL CHECK(state IN ('reserved','not_started','uncertain','router_accepted')))")
            conn.execute("INSERT INTO attempts(at,state) VALUES (?,?)",(self.now,'router_accepted'))
        conn.close();b=self.budget()
        with patch.object(b,'_write_marker',side_effect=OSError('synthetic interruption')):
            with self.assertRaises(RouterError):await b.reserve()
        self.assertFalse(b.marker.exists())
        with closing(sqlite3.connect(self.path)) as conn, conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],1)
            self.assertEqual(conn.execute('SELECT state FROM attempts').fetchall(),[('router_accepted',)])
        conn.close()
        self.now+=61;new=self.budget()
        with self.assertRaisesRegex(RouterError,'almeno un minuto'):await new.reserve()
        self.assertTrue(new.marker.exists())
        self.assertEqual((await new.status())['attempt_id'],1)
        self.now+=86400;self.assertEqual(await self.budget().reserve(),2)

class VerifyFlow(unittest.IsolatedAsyncioTestCase):
    def test_native_reason_keys_are_distinct(self):
        from custom_components.vz_fritz_sms.config_flow import not_started_key
        from custom_components.vz_fritz_sms.router import SendPreflightError
        for reason in ("session_margin", "session_margin_reserved", "reply_changed", "block_time"):
            for prefix in ("manual_not_started", "test_not_started"):
                self.assertEqual(not_started_key(prefix, SendPreflightError("synthetic", reason)),
                                 prefix + "_" + reason)
        for reason in ("other", "PRIVATE_CANARY", None, []):
            self.assertEqual(not_started_key("manual_not_started", SendPreflightError("synthetic", reason)), "manual_not_started")

    async def test_uncertain_confirmation_cannot_resubmit_same_form(self):
        runtime=SimpleNamespace(guard=Mock(),clock_hold_seconds=AsyncMock(return_value=0),budget=SimpleNamespace(status=AsyncMock(return_value={'attempt_id':8,'last_outcome':'not_started','review_outcome':'uncertain'})),send_sms=AsyncMock(side_effect=SendUncertain('synthetic uncertain')),invalidate_auth=Mock())
        entry=SimpleNamespace(runtime_data=runtime,data={'enable_send':True,'target':'+39000000000'},options={'verified_send':False},modified_at=1)
        flow=VZFritzSMSOptions();flow.hass=SimpleNamespace(config=SimpleNamespace(language='it'))
        with patch.object(VZFritzSMSOptions,'config_entry',new_callable=PropertyMock,return_value=entry),patch.object(flow,'async_show_form',side_effect=lambda **kw:kw),patch.object(flow,'async_abort',side_effect=lambda **kw:kw):
            initial=await flow.async_step_verify();self.assertEqual(initial['step_id'],'verify_uncertain');self.assertEqual('⚠',initial['description_placeholders']['previous']);self.assertEqual(initial['description_placeholders']['recipient'],'+39000000000')
            result=await flow.async_step_verify_uncertain({'confirm':True});self.assertEqual(result['errors']['base'],'test_incomplete')
            repeated=await flow.async_step_verify({'confirm':True});self.assertEqual(repeated['reason'],'test_reopen')
        runtime.send_sms.assert_awaited_once_with('VZ FRITZ SMS: test autorizzato',test=True,expected_previous=(8,'uncertain'))
