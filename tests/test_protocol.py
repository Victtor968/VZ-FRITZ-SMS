import asyncio, json, ssl, tempfile, unittest, datetime, hashlib
from pathlib import Path
from aiohttp import web, ClientSession
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
import pyotp
from custom_components.vz_fritz_sms.budget import AttemptBudget
from custom_components.vz_fritz_sms.router import RouterClient, RouterError, SendPreflightError, SendUncertain, validate_host, validate_message, validate_target, challenge_response

SECRET='JBSWY3DPEHPK3PXP'; PASSWORD='synthetic only'; TARGET='+39000000000'; SID='0123456789abcd00'; CH='2$10000$5A1711$2000$5A1722'

def make_tls(path):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'isolated-fixture')]); now=datetime.datetime.now(datetime.timezone.utc)
    cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=1)).sign(key,hashes.SHA256())
    Path(path,'cert').write_bytes(cert.public_bytes(serialization.Encoding.PEM)); Path(path,'key').write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(Path(path,'cert'),Path(path,'key'))
    return ctx,cert.fingerprint(hashes.SHA256())

class MockRouter:
    expected_target=TARGET
    def __init__(self):
        self.calls=[]; self.sends=[]; self.mode='normal'; self.auth=False; self.second=False; self.tfa=False; self.inflight=0
    async def handle(self,request):
        d=dict(await request.post()) if request.method=='POST' else dict(request.query)
        self.calls.append((request.path,d.copy())); p=request.path
        if p=='/login_sid.lua':
            if 'logout' in d:
                self.auth=False; self.second=False; self.tfa=False
                return web.Response(text='<SessionInfo><SID>0000000000000000</SID></SessionInfo>')
            if request.method=='GET':
                assert d.get('version')=='2'
                return web.Response(text=f'<SessionInfo><Challenge>{CH}</Challenge><BlockTime>{10 if self.mode=="blocked" else 0}</BlockTime></SessionInfo>')
            assert d['username']=='synthetic' and d['version']=='2'
            if self.mode=='bad_login' or d.get('response')!=challenge_response(CH,PASSWORD):
                return web.Response(text='<SessionInfo><SID>0000000000000000</SID></SessionInfo>')
            self.auth=True
            return web.Response(text=f'<SessionInfo><SID>{SID}</SID></SessionInfo>')
        assert self.auth and d.get('sid')==SID, 'whole SID must be preserved'
        if p=='/twofactor.lua':
            if 'tfa_googleauth_info' in d:
                return web.json_response({'googleauth':{'isConfigured':self.mode!='no_otp','isAvailable':self.mode!='otp_unavailable'}})
            if 'tfa_googleauth' in d:
                self.tfa=self.second and pyotp.TOTP(SECRET).verify(d['tfa_googleauth'],valid_window=1) and self.mode!='bad_otp'
                return web.json_response({'err':0 if self.tfa else 1})
            if 'tfa_active' in d: return web.json_response({'active':self.tfa,'done':self.tfa})
        if p=='/data.lua':
            assert 'delete' not in d and 'messageId' not in d
            if d.get('page')=='smsList':
                if self.mode=='bad_list': return web.json_response({'data':{'smsListData':{'messages':[{'nonsense':'x'}]}}})
                return web.json_response({'data':{'smsListData':{'messages':[{'id':1,'direction':'incoming','sender':'TEST','text':'Messaggio sintetico','internal':'must not appear'},{'id':2,'direction':'outgoing','text':'Sent synthetic'}]}}})
            if d.get('page')=='smsSendMsg':
                assert d.get('recipient')==self.expected_target
                if 'confirmed' in d:
                    assert self.tfa and self.second and d.get('new_uid')=='42'
                    self.sends.append(d['newMessage'])
                    if self.mode=='uncertain_final': return web.json_response({'data':{}})
                    return web.json_response({'data':{'second_apply':'ok'}})
                if 'second_apply' in d:
                    self.second=True; return web.json_response({'data':{'second_apply':'twofactor'}})
                if self.mode=='uncertain_first': return web.json_response({'data':{}})
                return web.json_response({'data':{'new_uid':'42'}})
        return web.Response(status=400)

class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory(); ctx,self.pin=make_tls(self.tmp.name)
        self.mock=MockRouter(); app=web.Application(); app.router.add_route('*','/{any:.*}',self.mock.handle)
        self.runner=web.AppRunner(app,access_log=None); await self.runner.setup()
        site=web.TCPSite(self.runner,'127.0.0.1',0,ssl_context=ctx); await site.start()
        self.base='https://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1]); self.session=ClientSession()
        self.client=RouterClient(self.base,self.pin,'synthetic',PASSWORD,SECRET,self.session)
        self.now=6000
        self.budget=AttemptBudget(Path(self.tmp.name, "attempts.db"))
        self.budget._clock=self.budget._monotonic=lambda:self.now
        self.budget._boot_id=lambda:"aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    def send(self,target,message):
        return self.client.send_sms(target,message,reserve=self.budget.reserve,settle=self.budget.settle)
    async def asyncTearDown(self):
        await self.session.close(); await self.runner.cleanup(); self.tmp.cleanup()
    async def test_reservation_required_no_fallback(self):
        for kwargs in ({}, {"reserve": self.budget.reserve}, {"settle": self.budget.settle}):
            with self.assertRaises(TypeError):
                await self.client.send_sms(TARGET, "LAB", **kwargs)
        for reserve, settle in ((None, self.budget.settle), (self.budget.reserve, None)):
            with self.assertRaisesRegex(SendPreflightError, "Registro quota"):
                await self.client.send_sms(TARGET, "LAB", reserve=reserve, settle=settle)
        for invalid in (None, False, 0, -1):
            async def reserve():
                return invalid
            with self.assertRaisesRegex(SendPreflightError, "Prenotazione quota"):
                await self.client.send_sms(TARGET, "LAB", reserve=reserve, settle=self.budget.settle)
        self.assertEqual(self.mock.calls, [])
        self.assertFalse(self.budget.path.exists())

    async def test_durable_boundaries_across_clients_and_restart(self):
        await self.send(TARGET, "LAB")
        self.now += 59
        calls = list(self.mock.calls)
        with self.assertRaisesRegex(SendPreflightError, "almeno un minuto"):
            await self.send(TARGET, "LAB")
        self.assertEqual(self.mock.calls, calls)
        self.now += 1
        for _ in range(4):
            await self.send(TARGET, "LAB")
            self.now += 60
        self.assertEqual(len(self.mock.sends), 5)
        # Reconstruct both objects without using any process-local history.
        self.client = RouterClient(self.base, self.pin, "synthetic", PASSWORD, SECRET, self.session)
        self.budget = AttemptBudget(self.budget.path)
        self.budget._clock = self.budget._monotonic = lambda: self.now
        self.budget._boot_id = lambda: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        calls = list(self.mock.calls)
        self.now = 9599
        with self.assertRaisesRegex(SendPreflightError, "limite orario"):
            await self.send(TARGET, "LAB")
        self.assertEqual(self.mock.calls, calls)
        self.now = 9600
        await self.send(TARGET, "LAB")
        self.assertEqual(len(self.mock.sends), 6)
        self.assertEqual((await self.budget.status())["last_outcome"], "router_accepted")

    async def test_independent_clients_cannot_race_sqlite_quota(self):
        other = RouterClient(self.base, self.pin, "synthetic", PASSWORD, SECRET, self.session)
        ledger = AttemptBudget(self.budget.path)
        ledger._clock = ledger._monotonic = lambda: self.now
        ledger._boot_id = self.budget._boot_id
        # Initialize before racing to specifically exercise BEGIN IMMEDIATE.
        await self.budget.reserve()
        self.now += 60
        results = await asyncio.gather(
            self.send(TARGET, "LAB"),
            other.send_sms(TARGET, "LAB", reserve=ledger.reserve, settle=ledger.settle),
            return_exceptions=True)
        self.assertEqual(sum(result is None for result in results), 1)
        errors = [result for result in results if isinstance(result, SendPreflightError)]
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0].reason, "quota")
        self.assertEqual(self.mock.sends, ["LAB"])
        self.assertEqual(sum("apply" in d for _, d in self.mock.calls), 1)

    async def test_independent_clients_forced_winners_and_repeated_race(self):
        other = RouterClient(self.base, self.pin, "synthetic", PASSWORD, SECRET, self.session)
        ledger = AttemptBudget(self.budget.path.parent / "." / self.budget.path.name)
        ledger._clock = ledger._monotonic = lambda: self.now
        ledger._boot_id = self.budget._boot_id
        await self.budget.reserve()
        async def send(client, budget, reserve):
            return await client.send_sms(TARGET, "LAB", reserve=reserve, settle=budget.settle)
        for winner in (0, 1, None, None, None, None):
            self.now += 86400
            before = len(self.mock.sends)
            reserved = asyncio.Event()
            budgets = (self.budget, ledger)
            clients = (self.client, other)
            def reserve_for(index):
                async def reserve(expected=None):
                    if winner is not None and index != winner:
                        await reserved.wait()
                    try:
                        return await budgets[index].reserve(expected)
                    finally:
                        if index == winner:
                            reserved.set()
                return reserve
            results = await asyncio.gather(
                *(send(client, budget, reserve_for(index))
                  for index, (client, budget) in enumerate(zip(clients, budgets))),
                return_exceptions=True)
            self.assertEqual(sum(result is None for result in results), 1)
            errors = [result for result in results if isinstance(result, SendPreflightError)]
            self.assertEqual([err.reason for err in errors], ["quota"])
            if winner is not None:
                self.assertIsNone(results[winner])
            self.assertEqual(len(self.mock.sends), before+1)
            self.assertFalse(self.mock.auth)

    async def test_check_has_no_sms(self):
        await self.client.check(); self.assertEqual(self.mock.sends,[]); self.assertFalse(any(d.get('page') for _,d in self.mock.calls)); self.assertFalse(self.mock.auth)
    async def test_journal_preserves_both_messages_no_delete(self):
        m=await self.client.read_journal(); self.assertEqual([x['direction'] for x in m],['incoming','outgoing']); self.assertEqual(m[0]['text'],'Messaggio sintetico'); self.assertNotIn('internal',m[0]); self.assertFalse(self.mock.auth)
    async def test_send_2fa_exact_one_no_delete(self):
        await self.send(TARGET,'Prova sintetica'); self.assertEqual(self.mock.sends,['Prova sintetica']); self.assertFalse(self.mock.auth); self.assertFalse(any('delete' in d for _,d in self.mock.calls))
    async def test_uncertain_send_no_retry(self):
        self.mock.mode='uncertain_final';
        with self.assertRaises(SendUncertain): await self.send(TARGET,'Prova')
        self.assertEqual(self.mock.sends,['Prova']); self.assertFalse(self.mock.auth)
        calls = list(self.mock.calls)
        with self.assertRaisesRegex(SendPreflightError, "almeno un minuto"):
            await self.send(TARGET,'Prova')
        self.assertEqual(self.mock.calls, calls)
        self.assertEqual(self.mock.sends,['Prova'])
        self.assertEqual((await self.budget.status())["last_outcome"], "uncertain")
    async def test_uncertain_initial_no_confirmation(self):
        self.mock.mode='uncertain_first'
        with self.assertRaises(SendUncertain): await self.send(TARGET,'Prova')
        self.assertEqual(self.mock.sends,[]); self.assertFalse(self.mock.auth)
    async def test_wrong_cert_fails_before_login(self):
        c=RouterClient(self.base,b'\0'*32,'synthetic',PASSWORD,SECRET,self.session)
        with self.assertRaises(RouterError): await c.check()
        self.assertEqual(self.mock.calls,[])
    async def test_invalid_login(self):
        self.mock.mode='bad_login'
        with self.assertRaises(RouterError): await self.client.check()
        self.assertFalse(any(p=='/data.lua' for p,d in self.mock.calls)); self.assertFalse(self.mock.auth)
    async def test_blocktime(self):
        self.mock.mode='blocked'
        with self.assertRaises(RouterError): await self.client.check()
        self.assertEqual(len(self.mock.calls),1)
    async def test_missing_totp_no_send(self):
        self.mock.mode='no_otp'
        with self.assertRaises(RouterError): await self.send(TARGET,'Prova')
        self.assertFalse(any(d.get('page')=='smsSendMsg' for _,d in self.mock.calls)); self.assertFalse(self.mock.auth)
    async def test_invalid_totp_no_send_and_logout(self):
        self.mock.mode='bad_otp'
        with self.assertRaises(SendUncertain): await self.send(TARGET,'Prova')
        self.assertEqual(self.mock.sends,[]); self.assertFalse(self.mock.auth)
    async def test_bad_journal(self):
        self.mock.mode='bad_list'
        with self.assertRaises(RouterError): await self.client.read_journal()
        self.assertFalse(self.mock.auth)
    async def test_parallel_read_and_send(self):
        a,b=await asyncio.gather(self.client.read_journal(),self.send(TARGET,'Prova'))
        self.assertEqual(len(a),2); self.assertEqual(self.mock.sends,['Prova']); self.assertFalse(self.mock.auth)
    async def test_invalid_input_no_network(self):
        for target,msg in [('1234','Prova'),(TARGET,'x'*71),(TARGET,''),(TARGET,'☀️'),(TARGET,'😀')]:
            with self.assertRaises(RouterError): await self.send(target,msg)
        self.assertEqual(self.mock.calls,[])
    def test_limit_and_host(self):
        validate_message('è'*70); self.assertEqual(validate_host('192.168.178.1'),'192.168.178.1')
        for host in ['8.8.8.8','example.com','127.0.0.1','192.168.178.1:443','https://192.168.178.1']:
            with self.assertRaises(RouterError): validate_host(host)
    def test_official_pbkdf2_vector(self):
        expectation=hashlib.pbkdf2_hmac('sha256',hashlib.pbkdf2_hmac('sha256',b'1example!',bytes.fromhex('5A1711'),10000),bytes.fromhex('5A1722'),2000).hex()
        self.assertEqual(challenge_response(CH,'1example!'),'5A1722$'+expectation)
        with self.assertRaises(RouterError): challenge_response('legacy','password')

if __name__=='__main__': unittest.main()
