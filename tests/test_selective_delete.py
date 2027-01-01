"""Simulated firmware contract only. Never accesses a real router."""
from contextlib import closing
import asyncio, copy, unittest
from aiohttp import web
from custom_components.vz_fritz_sms.router import RouterClient, RouterError, journal_fields, deletion_index, deletion_selection
from tests import test_protocol as tp
from custom_components.vz_fritz_sms.budget import AttemptBudget, DeletionLedger
MockRouter=tp.MockRouter
SID=tp.SID

def row(uid,direction="incoming",text="Synthetic message"):
    return {"uid":uid,"date":"2026-01-01T10:00:00+01:00","status":6 if direction=="incoming" else 0,"text":text,("sender" if direction=="incoming" else "receiver"):"LAB"}
class DeleteMock(MockRouter):
    def __init__(self):
        super().__init__();self.records=[row(10),row(11,"outgoing"),row(12)];self.deletes=[];self.send_requests=0;self.fail_uid=None;self.fail_mode=None
    async def handle(self,request):
        d=dict(await request.post()) if request.method=="POST" else dict(request.query)
        if request.path=="/data.lua" and d.get("page")=="smsList":
            self.calls.append((request.path,d.copy()))
            assert self.auth and d.get("sid")==SID
            if "delete" in d:
                assert set(d)=={"sid","page","messageId","delete"} and d["delete"]==""
                uid=int(d["messageId"]);self.deletes.append(uid)
                if self.fail_uid==uid and self.fail_mode=="bad_ack":
                    return web.json_response({"data":{"delete":"error"}})
                if self.fail_uid==uid and self.fail_mode=="fake_ok":
                    return web.json_response({"data":{"delete":"ok"}})
                self.records=[r for r in self.records if r["uid"]!=uid]
                if self.fail_uid==uid and self.fail_mode=="lost_response":
                    return web.Response(status=500)
                if self.fail_uid==uid and self.fail_mode=="extra_removed":
                    self.records=self.records[1:]
                return web.json_response({"data":{"delete":"ok"}})
            assert set(d)=={"sid","page"}
            return web.json_response({"data":{"smsListData":{"messages":self.records}}})
        if d.get("page")=="smsSendMsg":
            self.send_requests+=1
            return web.Response(status=500)
        return await super().handle(request)

class SelectionTests(unittest.TestCase):
    def test_uid_reject_zero_bool_missing_duplicate_conflict(self):
        for records in ([row(0)],[row(True)],[{"date":"x","text":"x","status":6}],[row(1),row(1)],[dict(row(1),messageId=2)]):
            with self.assertRaises(RouterError):deletion_index(journal_fields(records,full_snapshot=True))
    def test_selection_bounds_unverified_and_duplicate(self):
        records=journal_fields([row(x) for x in range(1,12)]+[dict(row(99),status=5)],full_snapshot=True)
        for ids in ([],[100],[1,1],[True],list(range(1,12)),[99]):
            with self.assertRaises(RouterError):deletion_selection(records,ids)

    def test_capacity_exact_and_max_batch(self):
        full=journal_fields([row(x) for x in range(1,101)],full_snapshot=True)
        self.assertEqual(len(deletion_selection(full,list(range(1,11)))),100)
        with self.assertRaises(RouterError):deletion_selection(full,list(range(1,12)))
        with self.assertRaises(RouterError):journal_fields([row(x) for x in range(1,102)])

class SelectiveDeleteTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await self.session.close(); await self.runner.cleanup(); self.tmp.cleanup()
    async def delete(self,snapshot,ids):
        return await self.c.delete_selected(snapshot,ids,guard=lambda:None,ledger=self.ledger,expected_generation=(await self.ledger.status())["generation"])
    async def asyncSetUp(self):
        import tempfile
        from tests.test_protocol import make_tls, SECRET, PASSWORD
        from aiohttp import ClientSession
        self.tmp=tempfile.TemporaryDirectory()
        self.budget=AttemptBudget(self.tmp.name+"/attempts.sqlite3")
        self.ledger=DeletionLedger(self.tmp.name+"/delete.sqlite3")
        ctx,pin=make_tls(self.tmp.name)
        self.mock=DeleteMock()
        app=web.Application();app.router.add_route("*","/{any:.*}",self.mock.handle)
        self.runner=web.AppRunner(app,access_log=None);await self.runner.setup()
        site=web.TCPSite(self.runner,"127.0.0.1",0,ssl_context=ctx);await site.start()
        port=site._server.sockets[0].getsockname()[1]
        self.session=ClientSession()
        self.c=RouterClient(f"https://127.0.0.1:{port}",pin,"synthetic",PASSWORD,SECRET,self.session)
    async def test_only_selected_and_verified(self):
        snapshot=await self.c.read_journal(full_snapshot=True)
        r=await self.delete(snapshot,[10,11])
        self.assertEqual(r,{"confirmed":2,"uncertain":0,"remaining":0,"status":"confirmed"})
        self.assertEqual(self.mock.deletes,[10,11])
        self.assertEqual([x["uid"] for x in self.mock.records],[12])
        self.assertFalse(self.mock.auth)
    async def test_authorize_revoked_while_waiting_and_during_batch(self):
        snapshot=await self.c.read_journal(full_snapshot=True)
        allowed=True
        async def authorize():
            if not allowed or self.mock.deletes:raise RouterError("revoked")
        await self.c._lock.acquire()
        try:
            task=asyncio.create_task(self.c.delete_selected(snapshot,[10,11],guard=lambda:None,ledger=self.ledger,expected_generation=0,authorize=authorize))
            await asyncio.sleep(0)
            allowed=False
        finally:self.c._lock.release()
        result=await task
        self.assertEqual(result['confirmed'],0);self.assertEqual(self.mock.deletes,[])
        allowed=True
        result=await self.c.delete_selected(snapshot,[10,11],guard=lambda:None,ledger=self.ledger,expected_generation=0,authorize=authorize)
        self.assertEqual(result,dict(status='partial',confirmed=1,remaining=1,uncertain=0))
        self.assertEqual(await self.ledger.status(),dict(result,generation=1))
        self.assertEqual(self.mock.deletes,[10])

    async def test_stale_snapshot_no_mutation(self):
        snapshot=await self.c.read_journal(full_snapshot=True);self.mock.records[0]["text"]="Changed"
        self.assertEqual((await self.delete(snapshot,[10]))["status"],"changed")
        self.assertEqual(self.mock.deletes,[])
    async def test_same_id_reused_no_mutation(self):
        snapshot=await self.c.read_journal(full_snapshot=True);self.mock.records[0]["date"]="2026-01-02T10:00:00+01:00"
        self.assertEqual((await self.delete(snapshot,[10]))["status"],"changed")
        self.assertEqual(self.mock.deletes,[])
    async def test_fake_ok_stops(self):
        self.mock.fail_uid=10;self.mock.fail_mode="fake_ok"
        r=await self.delete(await self.c.read_journal(full_snapshot=True),[10,11])
        self.assertEqual(r["uncertain"],1);self.assertEqual(r["remaining"],1);self.assertEqual(self.mock.deletes,[10])
    async def test_lost_response_stops_after_prior_success(self):
        self.mock.fail_uid=11;self.mock.fail_mode="lost_response"
        r=await self.delete(await self.c.read_journal(full_snapshot=True),[10,11,12])
        self.assertEqual(r,{"confirmed":1,"uncertain":1,"remaining":1,"status":"uncertain"})
        self.assertEqual(self.mock.deletes,[10,11]);self.assertEqual([m["uid"] for m in self.mock.records],[12])
    async def test_unrelated_change_stops(self):
        self.mock.fail_uid=10;self.mock.fail_mode="extra_removed"
        r=await self.delete(await self.c.read_journal(full_snapshot=True),[10,12])
        self.assertEqual(r["confirmed"],0);self.assertEqual(r["uncertain"],1);self.assertEqual(self.mock.deletes,[10])
    async def test_revoked_before_post(self):
        snapshot=await self.c.read_journal(full_snapshot=True)
        def guard():raise RouterError("Disabled")
        r=await self.c.delete_selected(snapshot,[10],guard=guard,ledger=self.ledger,expected_generation=0)
        self.assertEqual(r["status"],"unavailable");self.assertEqual(self.mock.deletes,[])

    async def test_reply_identity_changed_prevents_sms(self):
        snap=await self.c.read_journal(full_snapshot=True)
        digest=deletion_index(snap)[10]
        self.mock.records[0]["text"]="Synthetic replacement"
        with self.assertRaises(RouterError) as caught:
            await self.c.send_sms("+39000000000","Synthetic reply",reserve=self.budget.reserve,settle=self.budget.settle,expected_reply=(10,digest))
        self.assertEqual(caught.exception.reason, "reply_changed")
        self.assertEqual(self.mock.send_requests,0)
        self.assertEqual((await self.budget.status())["last_outcome"], "not_started")

    async def test_parallel_old_confirmation_after_bad_ack(self):
        snap=await self.c.read_journal(full_snapshot=True)
        self.mock.fail_uid=10;self.mock.fail_mode="bad_ack"
        async def submit():return await self.c.delete_selected(snap,[10],guard=lambda:None,ledger=self.ledger,expected_generation=0)
        outcomes=await asyncio.gather(submit(),submit())
        self.assertEqual(self.mock.deletes,[10])
        self.assertEqual({o['status'] for o in outcomes},{'uncertain','changed'})
        self.assertEqual((await DeletionLedger(self.ledger.path).status())['uncertain'],1)

    async def test_unprojected_field_changes_block_delete(self):
        snap=await self.c.read_journal(full_snapshot=True)
        self.mock.records[2]['unknown_generation']='changed'
        self.assertEqual((await self.delete(snap,[10]))['status'],'changed')
        self.assertEqual(self.mock.deletes,[])

    async def test_unprojected_reply_field_change(self):
        snap=await self.c.read_journal(full_snapshot=True)
        self.mock.records[0]['unknown_generation']='changed'
        with self.assertRaises(RouterError) as caught:await self.c.send_sms("+39000000000","Synthetic reply",reserve=self.budget.reserve,settle=self.budget.settle,expected_reply=(10,deletion_index(snap)[10]))
        self.assertEqual(caught.exception.reason, "reply_changed")
        self.assertEqual(self.mock.send_requests,0)
        self.assertEqual((await self.budget.status())["last_outcome"], "not_started")

    async def test_cancel_after_delete_persists_uncertain(self):
        snapshot=await self.c.read_journal(full_snapshot=True)
        reached=asyncio.Event();original=self.c._post
        async def pause(name,params):
            reply=await original(name,params)
            if 'delete' in params:
                reached.set();await asyncio.Event().wait()
            return reply
        self.c._post=pause
        task=asyncio.create_task(self.delete(snapshot,[10,11]))
        await asyncio.wait_for(reached.wait(),5);task.cancel()
        with self.assertRaises(asyncio.CancelledError):await asyncio.wait_for(task,5)
        self.assertEqual(self.mock.deletes,[10]);self.assertFalse(self.c._lock.locked());self.assertFalse(self.mock.auth)
        status=await DeletionLedger(self.ledger.path).status()
        self.assertEqual((status['confirmed'],status['uncertain'],status['remaining']),(0,1,1))

    async def test_revocation_between_two_deletes(self):
        snapshot=await self.c.read_journal(full_snapshot=True)
        original=self.ledger.record;allowed=True
        async def revoke(generation,outcome):
            nonlocal allowed
            await original(generation,outcome)
            if outcome['confirmed']==1:allowed=False
        self.ledger.record=revoke
        def guard():
            if not allowed:raise RouterError('Revoked')
        result=await self.c.delete_selected(snapshot,[10,11],guard=guard,ledger=self.ledger,expected_generation=0)
        self.assertEqual(result,dict(status='partial',confirmed=1,remaining=1,uncertain=0))
        self.assertEqual(await self.ledger.status(),dict(result,generation=1))
        self.assertEqual(self.mock.deletes,[10])

    async def test_revocation_after_reserve_settles_without_post(self):
        snap=await self.c.read_journal(full_snapshot=True)
        original=self.ledger.reserve;allowed=True
        async def revoke(expected,outcome):
            nonlocal allowed
            gen=await original(expected,outcome);allowed=False;return gen
        self.ledger.reserve=revoke
        def guard():
            if not allowed:raise RouterError('Revoked')
        result=await self.c.delete_selected(snap,[10,11],guard=guard,ledger=self.ledger,expected_generation=0)
        status=await self.ledger.status()
        self.assertEqual(result,{k:status[k] for k in result});self.assertEqual(result['status'],'unavailable');self.assertEqual(self.mock.deletes,[])

    async def test_cancel_during_reserve_settles_without_post(self):
        snap=await self.c.read_journal(full_snapshot=True);reached=asyncio.Event();release=asyncio.Event();original=self.ledger.reserve
        async def slow(expected,outcome):
            generation=await original(expected,outcome);reached.set();await release.wait();return generation
        self.ledger.reserve=slow
        task=asyncio.create_task(self.delete(snap,[10,11]));await asyncio.wait_for(reached.wait(),5);task.cancel();await asyncio.sleep(0);release.set()
        with self.assertRaises(asyncio.CancelledError):await asyncio.wait_for(task,5)
        self.assertEqual(self.mock.deletes,[]);self.assertEqual((await self.ledger.status())['status'],'unavailable')

    async def test_previous_outcome_same_generation_changed_blocks(self):
        snap=await self.c.read_journal(full_snapshot=True)
        generation=await self.ledger.reserve(0,{'status':'uncertain','confirmed':0,'uncertain':1,'remaining':1})
        previous=await self.ledger.status()
        await self.ledger.record(generation,{'status':'unavailable','confirmed':0,'uncertain':0,'remaining':2})
        result=await self.c.delete_selected(snap,[10],guard=lambda:None,ledger=self.ledger,expected_generation=generation,expected_status=previous)
        self.assertEqual(result['status'],'changed');self.assertEqual(self.mock.deletes,[])

    async def test_ledger_contradictory_outcome_rejected(self):
        import sqlite3
        await self.ledger.reserve(0,{'status':'uncertain','confirmed':0,'uncertain':1,'remaining':0})
        with closing(sqlite3.connect(self.ledger.path)) as conn, conn:conn.execute("UPDATE last_delete SET status='confirmed'")
        with self.assertRaises(RouterError):await self.ledger.status()

    async def test_setup_check_auth_callback_precedes_cancelled_logout(self):
        reached=asyncio.Event();release=asyncio.Event();denied=[]
        async def deny(*, guard):
            guard()
            raise __import__('custom_components.vz_fritz_sms.router',fromlist=['RouterAuthError']).RouterAuthError('synthetic denial')
        async def pause_logout():reached.set();await release.wait()
        self.c._login=deny;self.c._logout=pause_logout
        task=asyncio.create_task(self.c.check(on_auth_error=lambda:denied.append(True)))
        await asyncio.wait_for(reached.wait(),5);self.assertEqual(denied,[True]);task.cancel();release.set()
        with self.assertRaises(asyncio.CancelledError):await asyncio.wait_for(task,5)
        self.assertFalse(self.c._lock.locked())
