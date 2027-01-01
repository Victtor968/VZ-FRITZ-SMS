"""Real HA Core WebSocket checks, HTTPS mock only, no route to real router."""
import asyncio,tempfile,pathlib,shutil,json,yaml
from unittest.mock import patch
from aiohttp import web,ClientSession
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.auth.const import GROUP_ID_ADMIN,GROUP_ID_USER
from homeassistant import loader
from homeassistant.bootstrap import async_from_config_dict
from tests.test_protocol import make_tls,SECRET,PASSWORD,TARGET
from tests.check_sms_management_runtime import ManagementMock

async def main():
  with tempfile.TemporaryDirectory() as root:
    pathlib.Path(root,'custom_components').mkdir();shutil.copytree('/candidate/custom_components/vz_fritz_sms',pathlib.Path(root,'custom_components/vz_fritz_sms'))
    tls,pin=make_tls(root);mock=ManagementMock();app=web.Application();app.router.add_route('*','/{any:.*}',mock.handle);runner=web.AppRunner(app,access_log=None);await runner.setup();site=web.TCPSite(runner,'127.0.0.1',0,ssl_context=tls);await site.start();base='https://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1]);hass=HomeAssistant(root);hass.config.skip_pip=True;loader.async_setup(hass)
    try:
      demo=yaml.safe_load(pathlib.Path('/candidate/examples/alarm-demo.yaml').read_text())
      variables=demo['automation'][0]['variables']
      assert variables['sms_target']=='' and demo['input_boolean']['vz_sms_demo_enabled']['initial'] is False
      variables['sms_target']='notify.sms_fritz_box'
      assert await async_from_config_dict({'homeassistant':{},'http':{'server_host':'127.0.0.1','server_port':8123},'websocket_api':{},'config':{},'api':{},**demo},hass)
      await hass.async_start();admin=await hass.auth.async_create_user('Synthetic admin',group_ids=[GROUP_ID_ADMIN]);ordinary=await hass.auth.async_create_user('Synthetic ordinary',group_ids=[GROUP_ID_USER]);assert await async_setup_component(hass,'notify',{})
      from custom_components import vz_fritz_sms as i
      from custom_components.vz_fritz_sms import config_flow as cf
      from custom_components.vz_fritz_sms.router import RouterClient
      from custom_components.vz_fritz_sms.panel_api import register_ws
      async with ClientSession() as session:
        def create(h,d):return RouterClient(base,bytes.fromhex(d['certificate_sha256']),d['username'],d['password'],d['token'],session,lock=i._state(h)['io_lock'])
        with patch.object(i,'create_client',create),patch.object(cf,'create_client',create):
          f=await hass.config_entries.flow.async_init('vz_fritz_sms',context={'source':'user'});fid=f['flow_id'];await hass.config_entries.flow.async_configure(fid,{'host':'192.168.10.3','certificate_sha256':pin.hex()});await hass.config_entries.flow.async_configure(fid,{'username':'synthetic','password':PASSWORD,'token':SECRET});await hass.config_entries.flow.async_configure(fid,{'enable_send':True,'enable_read':True});r=await hass.config_entries.flow.async_configure(fid,{'target':TARGET});await hass.async_block_till_done();entry=r['result'];assert entry.state.value=='loaded'
          controller=register_ws(hass);i._state(hass)['panel_controller']=controller
          async def connect(user):
            t=hass.auth.async_create_access_token(await hass.auth.async_create_refresh_token(user,client_id='http://127.0.0.1:8123/'));ws=await session.ws_connect('http://127.0.0.1:8123/api/websocket');assert (await ws.receive_json())['type']=='auth_required';await ws.send_json({'type':'auth','access_token':t});assert (await ws.receive_json())['type']=='auth_ok';return ws
          a=await connect(admin);b=await connect(ordinary);c=await connect(admin);seq=0
          async def ws(w,action,**kw):
            nonlocal seq;seq+=1;await w.send_json({'id':seq,'type':'vz_fritz_sms/panel_'+action,**kw});result=await w.receive_json(timeout=10);assert result['id']==seq;return result
          def ok(result):assert result['success'],result.get('error');return result['result']
          try:
            assert not (await ws(b,'load'))['success'];assert not mock.deletes and not mock.sends
            state=ok(await ws(a,'load'));assert state['readEnabled'] and not state['deleteEnabled'] and not state['manualEnabled'] and len(state['messages'])==3
            # The translated sanitization flag is the only new permitted public field.
            assert all(set(m)=={'key','direction','sender','recipient','date','text','controlsReplaced'} and m['controlsReplaced'] is False for m in state['messages'])
            original = mock.records[2]['text'];mock.records[2]['text']='Synthetic\u202e control'
            flagged=ok(await ws(a,'load'))['messages']
            assert len(flagged)==3 and sum(m['controlsReplaced'] is True for m in flagged)==1
            assert any(m['controlsReplaced'] is True and m['text']=='Synthetic� control' for m in flagged)
            assert mock.records[2]['text']=='Synthetic\u202e control' and not mock.deletes and not mock.sends
            mock.records[2]['text']=original;state=ok(await ws(a,'load'))
            assert all(m['controlsReplaced'] is False for m in state['messages'])
            print('WS_SANITIZATION_METADATA_STRICT_AND_READ_ONLY_PASS',flush=True)
            k=state['messages'][0]['key'];assert not (await ws(a,'prepare_delete',keys=[k]))['success'];assert not (await ws(a,'prepare_send',recipient=TARGET,text='test',replyKey=None))['success'];assert not mock.deletes and not mock.sends
            print('WS_ADMIN_ONLY_READONLY_DEFAULT_PASS',flush=True)
            # Enable capabilities through the existing native option flow on the mock.
            budget=i._state(hass)['budget'];now=6000;budget._clock=lambda:now;budget._monotonic=lambda:now
            async def menu(name):
                f=await hass.config_entries.options.async_init(entry.entry_id);return await hass.config_entries.options.async_configure(f['flow_id'],{'next_step_id':name})
            f=await menu('settings');r=await hass.config_entries.options.async_configure(f['flow_id'],{'enable_read':True,'enable_send':True,'target':TARGET,'enable_delete':True,'enable_manual_send':True});assert r['type']=='create_entry';await hass.async_block_till_done()
            f=await menu('verify');r=await hass.config_entries.options.async_configure(f['flow_id'],{'confirm':True});assert r['type']=='create_entry';await hass.async_block_till_done();assert len(mock.sends)==1;now+=61
            # Real HA principal revoked after the WS token is consumed, before the router lock releases.
            revoked=await hass.auth.async_create_user('Synthetic revocable admin',group_ids=[GROUP_ID_ADMIN]);d=await connect(revoked)
            try:
                await ws(d,'load');pending=ok(await ws(d,'prepare_send',recipient=TARGET,text='Revoked queued SMS',replyKey=None))
                lock=i._state(hass)['io_lock'];await lock.acquire()
                try:
                    task=asyncio.create_task(ws(d,'confirm_send',token=pending['token'],confirm=True))
                    for _ in range(100):
                        if any(s.owner.user.id==revoked.id and s.in_flight for s in controller.sessions.values()):break
                        await asyncio.sleep(.01)
                    else:raise AssertionError('confirmation never queued')
                    await hass.auth.async_update_user(revoked,group_ids=[GROUP_ID_USER])
                finally:lock.release()
                result=await task;assert not result['success'] or result['result']['status']=='not_started',result
                assert len(mock.sends)==1 and not mock.deletes
                print('WS_REVOKED_ADMIN_WHILE_QUEUED_ZERO_MUTATION_PASS',flush=True)
            finally:await d.close()
            # Disconnect cleanup frees the private snapshot without waiting for TTL.
            ephemeral=await connect(admin);await ws(ephemeral,'load');before=len(controller.sessions);await ephemeral.close()
            for _ in range(100):
                if len(controller.sessions)<before:break
                await asyncio.sleep(.01)
            assert len(controller.sessions)<before
            print('WS_DISCONNECT_PURGES_SESSION_PASS',flush=True)
            state=ok(await ws(a,'load'));keys=[m['key'] for m in state['messages']];del_token=ok(await ws(a,'prepare_delete',keys=[keys[1],keys[2]]))['token']
            assert not (await ws(c,'confirm_delete',token=del_token,confirm=True))['success'];assert not (await ws(b,'confirm_delete',token=del_token,confirm=True))['success'];assert not (await ws(a,'confirm_delete',token=del_token,confirm='false'))['success'];assert not mock.deletes
            result=ok(await ws(a,'confirm_delete',token=del_token,confirm=True));assert result['confirmed']==2 and mock.deletes==[11,12] and [m['uid'] for m in mock.records]==[10]
            assert not (await ws(a,'confirm_delete',token=del_token,confirm=True))['success'];assert mock.deletes==[11,12];print('WS_SELECTIVE_TOKEN_OWNER_STRICT_BOOL_AND_ONE_SHOT_PASS',flush=True)
            st=ok(await ws(a,'load'));reply=st['messages'][0]['key'];assert not (await ws(a,'prepare_send',recipient='+39000000002',text='test',replyKey=reply))['success'];send=ok(await ws(a,'prepare_send',recipient='+39000000001',text='Synthetic answer',replyKey=reply));assert len(mock.sends)==1
            assert not (await ws(a,'confirm_send',token=send['token'],confirm='false'))['success'];assert len(mock.sends)==1
            ok(await ws(a,'confirm_send',token=send['token'],confirm=True));assert mock.sends[-1]==('+39000000001','Synthetic answer') and len(mock.sends)==2;assert not (await ws(a,'confirm_send',token=send['token'],confirm=True))['success'];print('WS_REPLY_TARGET_AND_TEXT_BOUND_PASS',flush=True)
            now+=61;state=ok(await ws(a,'load'));send=ok(await ws(a,'prepare_send',recipient='+39000000002',text='Synthetic compose',replyKey=None));await hass.config_entries.async_reload(entry.entry_id);await hass.async_block_till_done();assert not controller.sessions;assert not (await ws(a,'confirm_send',token=send['token'],confirm=True))['success'];assert len(mock.sends)==2;print('WS_RELOAD_REVOKES_PENDING_CONFIRMATION_PASS',flush=True)
            # Run the published example YAML as real HA automation against the mock.
            await hass.async_block_till_done();eid='input_boolean.vz_sms_demo_alarm'
            assert hass.states.get(eid) is not None, hass.states.async_entity_ids('input_boolean');assert hass.states.get(eid).state=='off';before=len(mock.sends)
            await hass.services.async_call('input_boolean','turn_on',{'entity_id':eid},blocking=True)
            await hass.async_block_till_done()
            assert len(mock.sends)==before and hass.states.is_state('input_boolean.vz_sms_demo_enabled','off')
            await hass.services.async_call('input_boolean','turn_off',{'entity_id':eid},blocking=True)
            await hass.services.async_call('input_boolean','turn_on',{'entity_id':'input_boolean.vz_sms_demo_enabled'},blocking=True)
            await hass.services.async_call('input_boolean','turn_on',{'entity_id':eid},blocking=True)
            await hass.async_block_till_done()
            for _ in range(50):
                if len(mock.sends)==before+1:break
                await asyncio.sleep(.1)
            assert len(mock.sends)==before+1 and mock.sends[-1]==(TARGET,'VZ SMS: allarme virtuale attivato. Esempio dimostrativo.'), {'before':before,'after':len(mock.sends),'notify':hass.states.get('notify.sms_fritz_box').state if hass.states.get('notify.sms_fritz_box') else None,'automations':[(e,hass.states.get(e).state) for e in hass.states.async_entity_ids('automation')],'switch':hass.states.get(eid).state}
            await hass.services.async_call('input_boolean','turn_off',{'entity_id':eid},blocking=True)
            await hass.async_block_till_done();assert len(mock.sends)==before+1
            print('DEMO_FAKE_ALARM_ONE_SYNTHETIC_NOTIFY_PASS',flush=True)
            # With sending revoked the demo switch still works, but no Notify mutation follows.
            f=await menu('settings');r=await hass.config_entries.options.async_configure(f['flow_id'],{'enable_read':True,'enable_send':False,'target':TARGET,'enable_delete':False,'enable_manual_send':False});assert r['type']=='create_entry';await hass.async_block_till_done();now+=61
            await hass.services.async_call('input_boolean','turn_on',{'entity_id':eid},blocking=True);await hass.async_block_till_done();await asyncio.sleep(.2)
            assert len(mock.sends)==before+1;print('DEMO_SEND_DISABLED_ZERO_NOTIFY_PASS',flush=True)


          finally:await a.close();await b.close();await c.close()
    finally:await hass.async_stop(force=True);await runner.cleanup()
if __name__=='__main__':asyncio.run(main())
