"""Real HA Core, isolated TLS fixture, native actions and regression checks."""
import asyncio, tempfile, shutil, pathlib
from unittest.mock import patch
from aiohttp import web, ClientSession
from homeassistant.core import HomeAssistant, Context
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER, GROUP_ID_READ_ONLY
from homeassistant.setup import async_setup_component
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from tests.test_protocol import make_tls, MockRouter, SECRET, PASSWORD, TARGET

async def main():
    with tempfile.TemporaryDirectory() as root:
        pathlib.Path(root,'custom_components').mkdir()
        shutil.copytree('/candidate/custom_components/vz_fritz_sms',pathlib.Path(root,'custom_components/vz_fritz_sms'))
        ctx,pin=make_tls(root); mock=MockRouter(); app=web.Application();app.router.add_route('*','/{any:.*}',mock.handle)
        runner=web.AppRunner(app,access_log=None);await runner.setup();site=web.TCPSite(runner,'127.0.0.1',0,ssl_context=ctx);await site.start()
        base='https://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1]);hass=HomeAssistant(root);hass.config.skip_pip=True
        from homeassistant import loader
        loader.async_setup(hass)
        from homeassistant.bootstrap import async_from_config_dict
        assert await async_from_config_dict({'homeassistant':{'country':'IT','time_zone':'Europe/Rome','currency':'EUR'}},hass)
        admin=await hass.auth.async_create_user('Synthetic admin',group_ids=[GROUP_ID_ADMIN]); ordinary=await hass.auth.async_create_user('Synthetic user',group_ids=[GROUP_ID_USER]);ro=await hass.auth.async_create_user('Synthetic read-only',group_ids=[GROUP_ID_READ_ONLY]); ac=Context(user_id=admin.id)
        async with ClientSession() as session:
            try:
                assert await async_setup_component(hass,'homeassistant',{});assert await async_setup_component(hass,'notify',{})
                from custom_components import vz_fritz_sms as integration
                from custom_components.vz_fritz_sms import config_flow
                from custom_components.vz_fritz_sms.router import RouterClient
                def create_client(h,d): return RouterClient(base,bytes.fromhex(d['certificate_sha256']),d['username'],d['password'],d['token'],session,lock=integration._state(h)['io_lock'])
                async def action(name,data=None,context=ac):
                    return await hass.services.async_call('vz_fritz_sms',name,data or {},blocking=True,return_response=True,context=context)
                async def send(eid,context=ac):
                    return await hass.services.async_call('notify','send_message',{'entity_id':eid,'message':'Synthetic message'},blocking=True,context=context)
                async def rejected(fn):
                    try:await fn()
                    except (HomeAssistantError,Unauthorized):return
                    raise AssertionError('action unexpectedly succeeded')
                async def menu(entry,name):
                    f=await hass.config_entries.options.async_init(entry.entry_id);assert f['type']=='menu';r=await hass.config_entries.options.async_configure(f['flow_id'],{'next_step_id':name});return f['flow_id'],r
                async def opts(entry,enable,target=TARGET):
                    fid,r=await menu(entry,'settings');assert r['step_id']=='settings';r=await hass.config_entries.options.async_configure(fid,{'enable_send':enable,'enable_read':True,'target':target});assert r['type']=='create_entry'
                async def verify(entry,confirm=True):
                    fid,r=await menu(entry,'verify');assert r['type']=='form';return await hass.config_entries.options.async_configure(fid,{'confirm':confirm})
                async def create(host,secret,enable=True):
                    f=await hass.config_entries.flow.async_init('vz_fritz_sms',context={'source':'user'});
                    if f['type']=='abort':return f
                    fid=f['flow_id'];r=await hass.config_entries.flow.async_configure(fid,{'host':host,'certificate_sha256':pin.hex()});assert r['step_id']=='credentials'
                    r=await hass.config_entries.flow.async_configure(fid,{'username':'synthetic','password':PASSWORD,'token':secret});assert r['step_id']=='features'
                    r=await hass.config_entries.flow.async_configure(fid,{'enable_send':enable,'enable_read':True});
                    if enable:r=await hass.config_entries.flow.async_configure(fid,{'target':TARGET})
                    assert r['type']=='create_entry';await hass.async_block_till_done();return r
                with patch.object(integration,'create_client',create_client),patch.object(config_flow,'create_client',create_client):
                    result=await create('192.168.10.3','AAAAAAAAAAAAAAAA');entry=result['result'];assert entry.state.value=='loaded'
                    budget=integration._state(hass)['budget'];now=6000;budget._clock=lambda:now;budget._monotonic=lambda:now
                    eid=hass.states.async_entity_ids('notify')[0]
                    assert hass.states.get(eid).state=='unavailable' and not mock.sends
                    before=len(mock.calls)
                    try: await send(eid)
                    except (HomeAssistantError,Unauthorized): pass
                    assert len(mock.calls)==before;print('PENDING_NOTIFY_NO_EFFECT PASS')
                    assert not hass.services.has_service('vz_fritz_sms','test_send') and not hass.services.has_service('vz_fritz_sms','read_journal')
                    r=await verify(entry,False);assert r['type']=='form' and 'confirm' in r['errors'];assert len(mock.calls)==before
                    r=await verify(entry);assert r['type']=='form' and 'base' in r['errors'];assert not mock.sends and not integration.settings(entry).get('verified_send')
                    assert (await action('delivery_status'))['last_outcome']=='uncertain'; print('WRONG_TOTP_BLOCKED_AND_PENDING PASS')
                    # Recover with real reconfigure, same identity, verified flag still false.
                    flow=await hass.config_entries.flow.async_init('vz_fritz_sms',context={'source':'reconfigure','entry_id':entry.entry_id});assert flow['step_id']=='reconfigure'
                    r=await hass.config_entries.flow.async_configure(flow['flow_id'],{'host':entry.data['host'],'certificate_sha256':pin.hex()});assert r['step_id']=='credentials'
                    r=await hass.config_entries.flow.async_configure(flow['flow_id'],{'username':'synthetic','password':PASSWORD,'token':SECRET});assert r['type']=='abort';await hass.async_block_till_done();assert not integration.settings(entry).get('verified_send')
                    now+=61
                    result=await verify(entry);assert result['type']=='create_entry';await hass.async_block_till_done();assert len(mock.sends)==1 and integration.settings(entry)['verified_send'];assert hass.states.get(eid).state!='unavailable';print('MANUAL_TEST_VERIFIES_AND_UNLOCKS_NOTIFY PASS')
                    before=len(mock.calls);fid,r=await menu(entry,'verify');assert r['type']=='abort';assert len(mock.calls)==before
                    fid,r=await menu(entry,'journal');assert r['step_id']=='journal';text=next(k.default() for k in r['data_schema'].schema if k.schema=='journal');assert 'Messaggio sintetico' in text;old=dict(entry.options)
                    r=await hass.config_entries.options.async_configure(fid,{'journal':'synthetic edit'});assert r['type']=='abort' and entry.options==old;print('INBOX_OPTIONS_VIEW_DISCARDS_TEXT PASS')
                    before=len(mock.calls);await rejected(lambda:send(eid,Context(user_id=ro.id)));assert len(mock.calls)==before
                    await rejected(lambda:send(eid));assert len(mock.sends)==1
                    # Reload does not reset durable quota.
                    assert await hass.config_entries.async_reload(entry.entry_id);await hass.async_block_till_done();await rejected(lambda:send(eid));assert len(mock.sends)==1; print('RELOAD_DURABLE_QUOTA PASS')
                    now+=61;assert await hass.config_entries.async_reload(entry.entry_id);await hass.async_block_till_done();await send(eid,Context(user_id=ordinary.id));assert len(mock.sends)==2; print('ORDINARY_AUTHORIZED_NOTIFY PASS')
                    # Queued native action rejected when disabled after it entered old client's lock.
                    now+=61;assert await hass.config_entries.async_reload(entry.entry_id);await hass.async_block_till_done();old=entry.runtime_data
                    await old.client._lock.acquire();t=asyncio.create_task(rejected(lambda:send(eid)))
                    try:
                        for _ in range(100):
                            if old.client._lock._waiters: break
                            await asyncio.sleep(.01)
                        assert old.client._lock._waiters
                        before=sum(d.get('page')=='smsSendMsg' for _,d in mock.calls);await opts(entry,False);assert not integration.settings(entry)['enable_send']
                    finally:old.client._lock.release()
                    await asyncio.wait_for(t,10);await hass.async_block_till_done();assert len(mock.sends)==2 and sum(d.get('page')=='smsSendMsg' for _,d in mock.calls)==before; assert not integration.settings(entry)['verified_send'];print('POST_QUEUE_REVOCATION_ZERO_SEND PASS')
                    # Re-enable requires a new manual test; alternate address cannot duplicate router.
                    await opts(entry,True);await hass.async_block_till_done();assert hass.states.get(eid).state=='unavailable';assert not integration.settings(entry)['verified_send'];dup=await create('192.168.10.4',SECRET);assert dup['type']=='abort'; print('REENABLE_PENDING_AND_DUPLICATE_BLOCK PASS')
                    fid,r=await menu(entry,'verify');assert r['type']=='form';before=len(mock.sends)
                    await opts(entry,True,'+39000000001');await hass.async_block_till_done();r=await hass.config_entries.options.async_configure(fid,{'confirm':True});assert r['type']=='abort' and r['reason']=='configuration_changed' and len(mock.sends)==before;print('STALE_CONFIRMATION_REJECTED PASS')
                    await opts(entry,True,TARGET);await hass.async_block_till_done()
                    fid,r=await menu(entry,'verify');assert r['type']=='form';assert await hass.config_entries.async_reload(entry.entry_id);await hass.async_block_till_done();r=await hass.config_entries.options.async_configure(fid,{'confirm':True});assert r['type']=='abort' and r['reason']=='configuration_changed';print('RELOAD_INVALIDATES_OLD_FORM PASS')
                    fid,r=await menu(entry,'verify');assert r['type']=='form';old=dict(entry.options);hass.config_entries.async_update_entry(entry,options={**old,'target':'+39000000001'});hass.config_entries.async_update_entry(entry,options=old);r=await hass.config_entries.options.async_configure(fid,{'confirm':True});assert r['type']=='abort';await hass.async_block_till_done();print('ABA_INVALIDATES_OLD_FORM PASS')
                    assert await hass.config_entries.async_unload(entry.entry_id);assert not hass.services.has_service('vz_fritz_sms','read_journal') and not hass.services.has_service('vz_fritz_sms','test_send');assert hass.services.has_service('vz_fritz_sms','delivery_status'); print('UNLOAD_SAFE_ACTIONS PASS')
                    mock.mode='bad_login';await hass.config_entries.async_setup(entry.entry_id);await hass.async_block_till_done();assert entry.state.value in ('setup_error','setup_retry');assert len(mock.sends)==before; print('SETUP_BAD_AUTH_NOT_LOADED PASS',entry.state.value)
                    mock.mode='normal';flows=hass.config_entries.flow.async_progress_by_handler('vz_fritz_sms');reauth=next((x for x in flows if x.get('context',{}).get('source')=='reauth'),None);assert reauth is not None, 'no reauth flow'
                    r=await hass.config_entries.flow.async_configure(reauth['flow_id'],{'username':'synthetic','password':PASSWORD,'token':SECRET});assert r['type']=='abort';await hass.async_block_till_done();assert entry.state.value=='loaded' and not integration.settings(entry)['verified_send'];print('REAUTH_RECOVERY_PENDING_PASS')
                    now+=4000;result=await verify(entry);assert result['type']=='create_entry';await hass.async_block_till_done();assert integration.settings(entry)['verified_send'];now+=61;mock.mode='bad_otp';before=len(mock.sends);await rejected(lambda:send(eid));await hass.async_block_till_done();assert len(mock.sends)==before and not integration.settings(entry)['verified_send'] and hass.states.get(eid).state=='unavailable';print('OTP_REJECTION_PERSISTENTLY_INVALIDATES_NOTIFY PASS')
                    assert not any('delete' in d for p,d in mock.calls)
            finally:await hass.async_stop(force=True);await runner.cleanup()
if __name__=='__main__':asyncio.run(main())
