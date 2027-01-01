"""Panel controller tests: synthetic only, no network/production data."""
import asyncio,unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from homeassistant.exceptions import Unauthorized
from custom_components.vz_fritz_sms import panel_api as p
from custom_components.vz_fritz_sms.router import RouterError,RouterAuthError,SendPreflightError,PREFLIGHT_REASONS,journal_fields
from tests.test_selective_delete import row

class PanelSessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hass=SimpleNamespace(loop=asyncio.get_running_loop(),auth=SimpleNamespace(async_get_user=AsyncMock()))
        self.admin=SimpleNamespace(id='synthetic-admin',is_active=True,is_admin=True);self.other=SimpleNamespace(id='synthetic-other',is_active=True,is_admin=False)
        self.owner=SimpleNamespace(user=self.admin,subscriptions={});self.other_owner=SimpleNamespace(user=self.other,subscriptions={})
        self.hass.auth.async_get_user.side_effect=lambda id:self.admin if id==self.admin.id else self.other
        self.config={'enable_read':True,'enable_send':True,'verified_send':True,'enable_delete':True,'enable_manual_send':True}
        self.prev={'generation':0,'status':'none','confirmed':0,'uncertain':0,'remaining':0}
        self.rows=journal_fields([dict(row(1),sender='+39000000001'),row(2,'outgoing'),dict(row(3),status=5)],full_snapshot=True)
        self.runtime=SimpleNamespace(entry=SimpleNamespace(data={},options=self.config),is_current=lambda:True,guard=self.guard,read_journal=AsyncMock(return_value=self.rows),deletion_status=AsyncMock(return_value=self.prev),budget=SimpleNamespace(status=AsyncMock(return_value={'attempt_id':None,'last_outcome':'none','review_outcome':'none'})),clock_hold_seconds=AsyncMock(return_value=0),quota_transition_seconds=0,send_manual=AsyncMock(),delete_selected=AsyncMock(return_value={'status':'confirmed','confirmed':1,'uncertain':0,'remaining':0}))
        self.controller=p.PanelController(self.hass);self.controller._runtime=lambda:self.runtime
        self.patch=patch.object(p,'_state',return_value={'delete_ledger':SimpleNamespace(status=AsyncMock(return_value=self.prev))});self.patch.start()
    async def asyncTearDown(self):
        self.patch.stop()
        for k in list(self.controller.sessions):self.controller._drop(k)
    def guard(self,kind):
        flags={'read':self.config['enable_read'],'delete':self.config['enable_read'] and self.config['enable_delete'],'manual':self.config['enable_manual_send'] and self.config['enable_send'] and self.config['verified_send']}
        if not flags[kind]:raise RouterError('disabled')
    async def test_admin_and_public_fields(self):
        with self.assertRaises(Unauthorized):await self.controller.load(self.other_owner)
        self.runtime.read_journal.assert_not_awaited()
        loaded=await self.controller.load(self.owner);self.assertEqual(len(loaded['messages']),3)
        self.assertEqual(set(loaded['messages'][0]),{'key','direction','sender','recipient','date','text','controlsReplaced'})
        self.assertNotIn('uid',loaded['messages'][0]);self.assertNotIn('generation',loaded['previousDelete'])
    async def test_transition_is_informative(self):
        self.runtime.quota_transition_seconds=125
        result=await self.controller.load(self.owner)
        self.assertEqual(result['quotaTransitionSeconds'],125)
        self.assertTrue(result['manualEnabled'])
        self.assertEqual(result['clockHoldSeconds'],0)

    async def test_one_shot_delete_and_no_cross_connection(self):
        keys=[m['key'] for m in (await self.controller.load(self.owner))['messages']];d=await self.controller.prepare_delete(self.owner,[keys[0]])
        with self.assertRaises(RouterError):await self.controller.confirm_delete(SimpleNamespace(user=self.admin),d['token'],True)
        with self.assertRaises(RouterError):await self.controller.confirm_delete(self.owner,d['token'],'false')
        self.runtime.delete_selected.assert_not_awaited()
        await self.controller.confirm_delete(self.owner,d['token'],True);self.runtime.delete_selected.assert_awaited_once()
        self.assertEqual(self.runtime.delete_selected.await_args.args[1],[1])
        with self.assertRaises(RouterError):await self.controller.confirm_delete(self.owner,d['token'],True)
        self.runtime.delete_selected.assert_awaited_once()
    async def test_readonly_and_unknown_direction(self):
        keys=[m['key'] for m in (await self.controller.load(self.owner))['messages']]
        with self.assertRaises(RouterError):await self.controller.prepare_delete(self.owner,[keys[2]])
        self.config['enable_delete']=False;self.config['enable_manual_send']=False
        with self.assertRaises(RouterError):await self.controller.prepare_delete(self.owner,[keys[0]])
        with self.assertRaises(RouterError):await self.controller.prepare_send(self.owner,'+39000000002','test',None)
        self.runtime.send_manual.assert_not_awaited();self.runtime.delete_selected.assert_not_awaited()
    async def test_reply_id_and_preview_bound(self):
        key=(await self.controller.load(self.owner))['messages'][0]['key']
        with self.assertRaises(RouterError):await self.controller.prepare_send(self.owner,'+39000000002','test',key)
        out=await self.controller.prepare_send(self.owner,'+39000000001','test',key)
        await self.controller.confirm_send(self.owner,out['token'],True)
        self.assertEqual(self.runtime.send_manual.await_args.args[:3],('+39000000001','test',(None,'none')))
        self.assertEqual(self.runtime.send_manual.await_args.args[3][0],1)
    async def test_refresh_or_revoked_admin_invalidates_intent(self):
        key=(await self.controller.load(self.owner))['messages'][0]['key'];out=await self.controller.prepare_delete(self.owner,[key]);await self.controller.load(self.owner)
        with self.assertRaises(RouterError):await self.controller.confirm_delete(self.owner,out['token'],True)
        self.admin.is_admin=False
        with self.assertRaises(Unauthorized):await self.controller.load(self.owner)
        self.runtime.delete_selected.assert_not_awaited()
    async def test_uncertain_previous_snapshot_not_reused(self):
        key=(await self.controller.load(self.owner))['messages'][0]['key'];self.runtime.deletion_status.return_value={**self.prev,'generation':1,'status':'uncertain','uncertain':1}
        with self.assertRaises(RouterError):await self.controller.prepare_delete(self.owner,[key])
        self.runtime.delete_selected.assert_not_awaited()
    async def test_expired_session(self):
        key=(await self.controller.load(self.owner))['messages'][0]['key'];self.controller.clock=lambda:float('inf')
        with self.assertRaises(RouterError):await self.controller.prepare_delete(self.owner,[key])
        self.assertEqual(self.controller.sessions,{})


    async def test_revocation_and_expiry_rechecked_after_queue(self):
        for mode in ('revoked','expired','disconnect'):
            self.admin.is_active=True;self.controller.clock=lambda:0
            await self.controller.load(self.owner)
            intent=await self.controller.prepare_send(self.owner,'+39000000002','test',None)
            entered=asyncio.Event();resume=asyncio.Event();mutations=[]
            async def queued(*args,authorize):
                entered.set();await resume.wait();await authorize();mutations.append(1)
            self.runtime.send_manual.side_effect=queued
            task=asyncio.create_task(self.controller.confirm_send(self.owner,intent['token'],True))
            await entered.wait()
            if mode=='revoked':self.admin.is_active=False
            elif mode=='expired':self.controller.clock=lambda:301
            else:
                callback=self.owner.subscriptions.pop(self.controller.subscription_key);callback()
            resume.set();result=await task
            self.assertEqual(result['status'],'not_started');self.assertEqual(mutations,[])
        self.controller.clock=lambda:0;self.admin.is_active=True

    async def test_preflight_reason_whitelist(self):
        for reason in (*PREFLIGHT_REASONS, 'PRIVATE_CANARY', None, []):
            await self.controller.load(self.owner)
            intent = await self.controller.prepare_send(self.owner, '+39000000002', 'test', None)
            self.runtime.send_manual.side_effect = SendPreflightError('historical diagnostic', reason)
            result = await self.controller.confirm_send(self.owner, intent['token'], True)
            self.assertEqual(result['status'], 'not_started')
            self.assertEqual(result['reason'], reason if isinstance(reason,str) and reason in PREFLIGHT_REASONS else 'other')
            self.assertEqual(result['message'], 'historical diagnostic')
            with self.assertRaises(RouterError):
                await self.controller.confirm_send(self.owner, intent['token'], True)
        await self.controller.load(self.owner)
        intent = await self.controller.prepare_send(self.owner, '+39000000002', 'test', None)
        self.runtime.send_manual.side_effect = SendPreflightError('synthetic quota', 'quota', wait_seconds=17)
        result = await self.controller.confirm_send(self.owner, intent['token'], True)
        self.assertEqual(result, {'status':'not_started','reason':'quota','message':'synthetic quota','waitSeconds':17})
        await self.controller.load(self.owner)
        intent = await self.controller.prepare_send(self.owner, '+39000000002', 'test', None)
        self.runtime.send_manual.side_effect = RouterAuthError('historical auth diagnostic')
        result = await self.controller.confirm_send(self.owner, intent['token'], True)
        self.assertEqual((result['status'], result['reason']), ('not_started', 'auth'))
        self.runtime.delete_selected.assert_not_awaited()

    async def test_no_concurrent_load_and_disconnect_releases_session(self):
        start=asyncio.Event();release=asyncio.Event()
        async def read(**kw):start.set();await release.wait();return self.rows
        self.runtime.read_journal.side_effect=read
        task=asyncio.create_task(self.controller.load(self.owner));await start.wait()
        with self.assertRaises(RouterError):await self.controller.load(self.owner)
        self.assertEqual(len(self.controller.loading),1)
        self.owner.subscriptions.pop(self.controller.subscription_key)()
        release.set()
        with self.assertRaises(RouterError):await task
        self.assertEqual(self.controller.loading,set());self.assertEqual(self.controller.sessions,{})
        self.runtime.read_journal.side_effect=None
        await self.controller.load(self.owner)
        self.controller.retire_runtime(self.runtime)
        self.assertEqual(self.controller.sessions,{});self.assertEqual(self.owner.subscriptions,{})

    async def test_concurrent_prepare_only_latest(self):
        await self.controller.load(self.owner)
        entered=asyncio.Event();resume=asyncio.Event();calls=0
        async def status():
            nonlocal calls
            calls+=1
            if calls==1:entered.set();await resume.wait()
            return {'attempt_id':None,'last_outcome':'none','review_outcome':'none'}
        self.runtime.budget.status.side_effect=status
        one=asyncio.create_task(self.controller.prepare_send(self.owner,'+39000000002','first',None));await entered.wait()
        two=await self.controller.prepare_send(self.owner,'+39000000002','second',None);resume.set()
        with self.assertRaises(RouterError):await one
        await self.controller.confirm_send(self.owner,two['token'],True)
        self.assertEqual(self.runtime.send_manual.await_args.args[1],'second')

    async def test_explicit_ledger_unavailable_and_normalization(self):
        self.runtime.deletion_status.side_effect=RouterError('unavailable')
        self.patch.stop()
        with patch.object(p,'_state',return_value={'delete_ledger':SimpleNamespace(status=AsyncMock(side_effect=RouterError('unavailable')))}):
            result=await self.controller.load(self.owner)
        self.patch.start()
        self.assertTrue(result['readEnabled']);self.assertFalse(result['deleteEnabled'])
        self.assertEqual(result['previousDelete']['status'],'store_unavailable')
        self.assertGreater(result['expiresIn'],0)
        self.assertEqual(result['previousDelete'], {'status':'store_unavailable','confirmed':None,'uncertain':None,'remaining':None})
        self.assertEqual(p.clean('a\r\nb'),'a\nb')
        self.assertEqual(p.clean('a\u202eb'),'a�b')
        self.assertEqual(p.public_row('key', {'text':'a\u202eb'})['text'], 'a�b')
        self.assertIs(p.public_row('key', {'text':'a\u202eb'})['controlsReplaced'], True)
        self.assertIs(p.public_row('key', {'text':'a�b'})['controlsReplaced'], False)
        self.assertEqual(p.public_row('key', {'text':'a\u200db'})['text'], 'a�b')
        self.assertIs(p.public_row('key', {'text':'a\u200db'})['controlsReplaced'], True)

    async def test_alias_reply_and_invalid_tokens(self):
        raw = row(1)
        raw.pop('sender')
        raw['from'] = '+39000000001'
        raw['direction'] = 'incoming'  # explicit evidence; alias is not verified firmware schema
        self.runtime.read_journal.return_value = journal_fields([raw], full_snapshot=True)
        message = (await self.controller.load(self.owner))['messages'][0]
        self.assertEqual((message['sender'], message['direction']), (raw['from'], 'incoming'))
        preview = await self.controller.prepare_send(self.owner, raw['from'], 'alias', message['key'])
        with self.assertRaises(RouterError):
            await self.controller.confirm_send(self.owner, 'è'*32, True)
        await self.controller.cancel(self.owner, preview['token'])
        with self.assertRaises(RouterError):
            await self.controller.confirm_send(self.owner, preview['token'], True)
        self.runtime.send_manual.assert_not_awaited()

    async def test_bounded_prepare_and_cancel_cleanup(self):
        await self.controller.load(self.owner)
        both = asyncio.Event()
        async def hold():
            if self.runtime.budget.status.await_count == 2:
                both.set()
            await asyncio.Event().wait()
        self.runtime.budget.status.side_effect = hold
        tasks = [asyncio.create_task(self.controller.prepare_send(
            self.owner, '+39000000002', text, None)) for text in ('one','two')]
        try:
            await asyncio.wait_for(both.wait(), 2)
            with self.assertRaisesRegex(RouterError,'Troppe'):
                await self.controller.prepare_delete(self.owner, list(self.controller.sessions[id(self.owner)].rows)[:1])
            self.assertEqual(self.runtime.deletion_status.await_count, 1)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        self.assertEqual(self.controller.preparing, {})
        self.runtime.budget.status.side_effect = None
        preview = await self.controller.prepare_send(self.owner, '+39000000002','three',None)
        self.assertEqual(preview['text'], 'three')

    async def test_session_limit_and_stale_disconnect(self):
        owners = [SimpleNamespace(user=self.admin, subscriptions={}) for _ in range(p.MAX_SESSIONS)]
        for owner in owners:
            await self.controller.load(owner)
        with self.assertRaisesRegex(RouterError, 'Troppe'):
            await self.controller.load(self.owner)
        callback = owners[0].subscriptions[self.controller.subscription_key]
        await self.controller.load(owners[0])
        callback()
        self.assertTrue(self.controller._session(owners[0]).ready)
        self.controller.retire_runtime(self.runtime)
        self.assertTrue(all(not owner.subscriptions for owner in owners))
        self.assertEqual(self.controller.sessions, {})

    async def test_staged_ws_command_returns_no_payload(self):
        from unittest.mock import Mock
        connection = Mock()
        self.controller.enabled = False
        await p.respond(self.controller,connection,{'id':91},'load')
        connection.send_result.assert_not_called()
        self.assertEqual(connection.send_error.call_args.args[:2], (91,'sms_unavailable'))
        self.runtime.read_journal.assert_not_awaited()

    async def test_global_prepare_limit(self):
        owners = [SimpleNamespace(user=self.admin, subscriptions={}) for _ in range(p.MAX_SESSIONS-1)]
        for owner in owners:
            await self.controller.load(owner)
        saturated = asyncio.Event()
        async def hold():
            if self.runtime.budget.status.await_count == p.MAX_SESSIONS:
                saturated.set()
            await asyncio.Event().wait()
        self.runtime.budget.status.side_effect = hold
        tasks = [asyncio.create_task(self.controller.prepare_send(
            owner, '+39000000002','lab',None)) for owner in owners+[owners[0]]]
        try:
            await asyncio.wait_for(saturated.wait(),2)
            with self.assertRaisesRegex(RouterError,'Troppe'):
                await self.controller.prepare_send(owners[-1],'+39000000002','blocked',None)
            self.assertEqual(self.runtime.budget.status.await_count,p.MAX_SESSIONS)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
        self.assertEqual(self.controller.preparing,{})

    async def test_preview_limit_revokes_last_token_before_storage(self):
        await self.controller.load(self.owner)
        for _ in range(p.MAX_PREPARATIONS):
            last = await self.controller.prepare_send(self.owner,'+39000000002','lab',None)
        with self.assertRaisesRegex(RouterError, 'Limite'):
            await self.controller.prepare_send(self.owner,'+39000000002','blocked',None)
        self.assertEqual(self.runtime.budget.status.await_count,p.MAX_PREPARATIONS)
        with self.assertRaises(RouterError):
            await self.controller.confirm_send(self.owner,last['token'],True)
        self.runtime.send_manual.assert_not_awaited()
        self.assertEqual(self.owner.subscriptions,{})
        self.assertEqual(self.controller.sessions,{})

    async def test_clock_hold_disables_send_not_read_or_delete(self):
        self.runtime.clock_hold_seconds.return_value=125
        result=await self.controller.load(self.owner)
        self.assertEqual(result['clockHoldSeconds'],125)
        self.assertFalse(result['manualEnabled'])
        self.assertTrue(result['readEnabled']);self.assertTrue(result['deleteEnabled'])
        self.assertFalse(result['quotaUnavailable'])
        self.runtime.send_manual.assert_not_awaited()

    async def test_quota_status_error_does_not_hide_register(self):
        self.runtime.clock_hold_seconds.side_effect=RouterError('synthetic quota unavailable')
        result=await self.controller.load(self.owner)
        self.assertTrue(result['quotaUnavailable']);self.assertFalse(result['manualEnabled'])
        self.assertTrue(result['readEnabled']);self.assertTrue(result['deleteEnabled'])
        self.runtime.send_manual.assert_not_awaited()

    async def test_capacity_warning_at_90_and_full_blocks_manual_not_delete(self):
        for count,warning,manual in ((89,'none',True),(90,'near',True),(99,'near',True),(100,'full',False)):
            self.runtime.read_journal.return_value=journal_fields([row(x+1) for x in range(count)],full_snapshot=True)
            result=await self.controller.load(self.owner)
            self.assertEqual((result['journalWarning'],result['manualEnabled']),(warning,manual))
            self.assertTrue(result['readEnabled']);self.assertTrue(result['deleteEnabled'])
            self.assertEqual(len(result['messages']),count)
        self.runtime.send_manual.assert_not_awaited()
        self.runtime.delete_selected.assert_not_awaited()

    async def test_notify_only_load_observes_quota_without_enabling_manual(self):
        self.config['enable_manual_send']=False
        self.runtime.clock_hold_seconds.return_value=125
        result=await self.controller.load(self.owner)
        self.assertEqual(result['clockHoldSeconds'],125)
        self.assertFalse(result['manualEnabled'])
        self.assertTrue(result['readEnabled']);self.assertTrue(result['deleteEnabled'])
        self.runtime.clock_hold_seconds.assert_awaited_once()
        self.runtime.send_manual.assert_not_awaited()
        self.runtime.clock_hold_seconds.reset_mock(return_value=True)
        self.runtime.clock_hold_seconds.return_value=0
        result=await self.controller.load(self.owner)
        self.assertFalse(result['manualEnabled'])
        self.assertEqual(result['clockHoldSeconds'],0)
        self.runtime.clock_hold_seconds.assert_awaited_once()
        self.config['enable_send']=False
        self.runtime.clock_hold_seconds.reset_mock()
        result=await self.controller.load(self.owner)
        self.assertFalse(result['manualEnabled'])
        self.runtime.clock_hold_seconds.assert_not_awaited()
