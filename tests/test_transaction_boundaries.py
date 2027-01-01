"""Synthetic TLS outcomes and revocation tests with a real durable attempt store."""
import asyncio, pathlib, tempfile, unittest
from aiohttp import web, ClientSession
from tests.test_protocol import make_tls, MockRouter, SECRET, PASSWORD, TARGET
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.router import RouterClient, RouterError, SendUncertain, RouterAuthError, SendUncertainAuth

class PausingRouter(MockRouter):
    def __init__(self):super().__init__();self.reached=asyncio.Event();self.release=asyncio.Event();self.pause='final'
    async def handle(self,request):
        d=dict(await request.post()) if request.method=='POST' else dict(request.query)
        result=await super().handle(request)
        if (self.pause=='final' and 'confirmed' in d) or (self.pause=='second' and 'second_apply' in d and 'confirmed' not in d) or (self.pause=='logout' and 'logout' in d):
            self.reached.set();await self.release.wait()
        return result

class BoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory();tls,pin=make_tls(self.tmp.name)
        self.mock=PausingRouter();app=web.Application();app.router.add_route('*','/{any:.*}',self.mock.handle)
        self.runner=web.AppRunner(app,access_log=None);await self.runner.setup();site=web.TCPSite(self.runner,'127.0.0.1',0,ssl_context=tls);await site.start()
        self.session=ClientSession();self.c=RouterClient('https://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1]),pin,'synthetic',PASSWORD,SECRET,self.session);self.b=AttemptBudget(pathlib.Path(self.tmp.name,'attempts.db'));self.allowed=True
    async def asyncTearDown(self):self.mock.release.set();await self.session.close();await self.runner.cleanup();self.tmp.cleanup()
    def guard(self):
        if not self.allowed:raise RouterError('disabled')
    def send(self):return self.c.send_sms(TARGET,'Synthetic canary',guard=self.guard,reserve=self.b.reserve,settle=self.b.settle)
    async def test_cancel_after_final_is_durably_uncertain(self):
        task=asyncio.create_task(self.send());await asyncio.wait_for(self.mock.reached.wait(),5);task.cancel()
        with self.assertRaises(asyncio.CancelledError):await asyncio.wait_for(task,5)
        self.assertEqual(len(self.mock.sends),1);self.assertEqual((await self.b.status())['last_outcome'],'uncertain');self.assertFalse(self.mock.auth)
        with self.assertRaises(RouterError):await self.b.reserve()
    async def test_revoke_after_intermediate_prevents_final(self):
        self.mock.pause='second';task=asyncio.create_task(self.send());await asyncio.wait_for(self.mock.reached.wait(),5);self.allowed=False;self.mock.release.set()
        with self.assertRaises(SendUncertain):await asyncio.wait_for(task,5)
        self.assertFalse(any('confirmed' in d for _,d in self.mock.calls));self.assertEqual(len(self.mock.sends),0);self.assertEqual((await self.b.status())['last_outcome'],'uncertain')
    async def test_revoke_before_lock_no_reserve_or_transport(self):
        await self.c._lock.acquire();t=asyncio.create_task(self.send());await asyncio.sleep(0);self.allowed=False;self.c._lock.release()
        with self.assertRaises(RouterError):await t
        self.assertEqual(self.mock.calls,[]);self.assertEqual((await self.b.status())['last_outcome'],'none')
    async def test_accepted_status_distinct_from_delivery(self):
        self.mock.pause='none';await self.send();self.assertEqual((await self.b.status())['last_outcome'],'router_accepted');self.assertEqual(len(self.mock.sends),1)

    async def test_inbox_revoked_during_logout_no_return(self):
        self.mock.pause='logout';t=asyncio.create_task(self.c.read_journal(guard=self.guard));await asyncio.wait_for(self.mock.reached.wait(),5);self.allowed=False;self.mock.release.set()
        with self.assertRaises(RouterError):await t
        self.assertFalse(self.mock.auth)
    async def test_settle_failure_after_accept_is_uncertain(self):
        self.mock.pause='none'
        async def fail(ident,state):raise RouterError('synthetic store error')
        with self.assertRaisesRegex(SendUncertain,'non reinviare'):
            await self.c.send_sms(TARGET,'Synthetic canary',guard=self.guard,reserve=self.b.reserve,settle=fail)
        self.assertEqual(len(self.mock.sends),1);self.assertEqual((await self.b.status())['last_outcome'],'uncertain')
    async def test_settle_failure_does_not_mask_auth_error(self):
        self.mock.pause='none';self.mock.mode='bad_login'
        async def fail(ident,state):raise RouterError('synthetic store error')
        with self.assertRaises(RouterAuthError):await self.c.send_sms(TARGET,'Synthetic canary',guard=self.guard,reserve=self.b.reserve,settle=fail)
        self.assertEqual(len(self.mock.sends),0);self.assertEqual((await self.b.status())['last_outcome'],'uncertain')
    async def test_wrong_otp_uncertain_and_auth_failure(self):
        self.mock.pause='none';self.mock.mode='bad_otp'
        with self.assertRaises(SendUncertainAuth):await self.send()
        self.assertEqual(len(self.mock.sends),0);self.assertEqual((await self.b.status())['last_outcome'],'uncertain')

    async def test_unavailable_otp_does_not_revoke(self):
        self.mock.mode='otp_unavailable'
        revoked=[]
        with self.assertRaises(SendUncertain) as caught:
            await self.c.send_sms(TARGET,'LAB',reserve=self.b.reserve,settle=self.b.settle,
                                  on_auth_error=lambda:revoked.append(True))
        self.assertNotIsInstance(caught.exception, SendUncertainAuth)
        self.assertEqual(revoked,[])
        self.assertEqual(self.mock.sends,[])
        self.assertEqual((await self.b.status())['last_outcome'],'uncertain')

    async def test_malformed_login_and_info_never_revoke(self):
        from unittest.mock import AsyncMock, patch
        from xml.etree import ElementTree as ET
        from tests.test_protocol import CH, SID
        initial=ET.fromstring(f'<SessionInfo><Challenge>{CH}</Challenge><BlockTime>0</BlockTime></SessionInfo>')
        for xml in ('','<SID>bad</SID>', '<SID>0000000000000000</SID><BlockTime>4</BlockTime>',
                    '<SID x="a">0000000000000000</SID><BlockTime>4</BlockTime>',
                    '<SID>0000000000000000<x/></SID><BlockTime>4</BlockTime>',
                    '<SID>0000000000000000</SID><SID>other</SID><BlockTime>4</BlockTime>',
                    '<SID>0000000000000000</SID><x:SID xmlns:x="urn:synthetic">other</x:SID><BlockTime>4</BlockTime>',
                    f'<SID>{SID}</SID><BlockTime>4</BlockTime>',
                    '<SID>0000000000000000</SID><SID>other</SID>',
                    '<SID>0000000000000000</SID><BlockTime>0</BlockTime><BlockTime>60</BlockTime>',
                    '<SID>0000000000000000</SID><BlockTime>0<x/>60</BlockTime>', f'<SID>{SID}</SID>'):
            login=ET.fromstring(f'<SessionInfo>{xml}</SessionInfo>')
            answers=[initial,login,{'googleauth':{'isConfigured':'false'}},None]
            revoked=[]
            with patch.object(self.c,'_request',AsyncMock(side_effect=answers)):
                with self.assertRaises(RouterError) as caught:
                    await self.c.check(on_auth_error=lambda:revoked.append(True))
            self.assertNotIsInstance(caught.exception,RouterAuthError)
            from custom_components.vz_fritz_sms.router import RouterLoginBlockedError
            self.assertEqual(isinstance(caught.exception, RouterLoginBlockedError),
                             xml == '<SID>0000000000000000</SID><BlockTime>4</BlockTime>')
            self.assertEqual(revoked,[])
            self.assertIsNone(self.c._sid)
