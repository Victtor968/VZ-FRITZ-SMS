"""Non-author TLS replay of Codex security checkpoints (all synthetic)."""
import unittest
from tests import test_council_checkpoints as ck
from tests.test_selective_delete import row
from custom_components.vz_fritz_sms.router import RouterError, SendUncertain, journal_fields
class DotCheckpoints(unittest.IsolatedAsyncioTestCase):
 asyncSetUp=ck.Checkpoints.asyncSetUp
 asyncTearDown=ck.Checkpoints.asyncTearDown
 native=ck.Checkpoints.native
 demote=ck.Checkpoints.demote
 pages=ck.Checkpoints.pages
 def send(self):return self.runtime.send_manual(ck.fixtures.TARGET,'LAB independent',(None,'none'))
 async def test_native_revocation_after_second_delete_preflight(self):
  self.native()
  snapshot=journal_fields(self.mock.rows,full_snapshot=True);seen=0
  def revoke(fields):
   nonlocal seen
   if fields.get('page')=='smsList' and 'delete' not in fields:
    seen+=1
    if seen==2:self.demote()
  self.mock.after=revoke
  result=await self.runtime.delete_selected(snapshot,[1],await self.ledger.status())
  self.assertEqual(seen,2)
  self.assertEqual(self.mock.deletes,[]);self.assertEqual(self.mock.rows,[row(1)])
  self.assertEqual(result,{'status':'unavailable','confirmed':0,'uncertain':0,'remaining':1})
  self.assertEqual((await self.ledger.status())['status'],'unavailable')
  self.assertFalse(self.mock.auth)
 async def test_native_revocation_between_login_challenge_and_post(self):
  self.native()
  def revoke(fields):
   path,last=self.mock.calls[-1]
   if path=='/login_sid.lua' and 'version' in last and 'username' not in last:self.demote()
  self.mock.after=revoke
  with self.assertRaises(RouterError):await self.send()
  self.assertEqual(len(self.mock.calls),1)
  self.assertFalse(any('username' in d for _,d in self.mock.calls))
  self.assertEqual(self.mock.sends,[]);self.assertEqual((await self.b.status())['last_outcome'],'not_started')
 async def test_native_revocation_between_journal_and_apply(self):
  self.native()
  def revoke(fields):
   if fields.get('page')=='smsList':self.demote()
  self.mock.after=revoke
  with self.assertRaises(RouterError):await self.send()
  self.assertEqual(self.pages(),['smsList'])
  self.assertFalse(any('apply' in d for _,d in self.mock.calls))
  self.assertEqual(self.mock.sends,[]);self.assertEqual((await self.b.status())['last_outcome'],'not_started')
 async def test_native_revocation_between_otp_info_and_code_post(self):
  self.native();seen=0
  def revoke(fields):
   nonlocal seen
   if 'tfa_googleauth_info' in fields:
    seen+=1
    if seen==2:self.demote()
  self.mock.after=revoke
  with self.assertRaises(SendUncertain):await self.send()
  self.assertEqual(seen,2);self.assertFalse(any('tfa_googleauth' in d for _,d in self.mock.calls))
  self.assertFalse(any('confirmed' in d for _,d in self.mock.calls))
  self.assertEqual(self.mock.sends,[]);self.assertEqual((await self.b.status())['last_outcome'],'uncertain')
 async def test_native_revocation_after_otp_before_tfa_active(self):
  self.native()
  def revoke(fields):
   if 'tfa_googleauth' in fields:self.demote()
  self.mock.after=revoke
  with self.assertRaises(SendUncertain):await self.send()
  self.assertTrue(any('tfa_googleauth' in d for _,d in self.mock.calls));self.assertFalse(any('tfa_active' in d for _,d in self.mock.calls))
  self.assertEqual(self.mock.sends,[]);self.assertEqual((await self.b.status())['last_outcome'],'uncertain')
