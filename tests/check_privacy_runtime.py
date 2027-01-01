"""Synthetic inbox privacy in real isolated HA Recorder and state/log sinks."""
from contextlib import closing
import asyncio, json, logging, pathlib, shutil, sqlite3, tempfile
from unittest.mock import patch
from aiohttp import web, ClientSession
from homeassistant.core import HomeAssistant, Context
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER, GROUP_ID_READ_ONLY
from homeassistant.setup import async_setup_component
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from tests.test_protocol import make_tls, MockRouter, SECRET, PASSWORD, TARGET

INBOX='SYNTHETIC_INBOX_CANARY_7384';NUMBER='SYNTHETIC_NUMBER_CANARY_7384';OUT='SYNTHETIC_OUTBOX_CANARY_7384';MARK='SYNTHETIC_RECORDER_CONTROL_7384'
NATIVE='LAB_NATIVE_891271'
WS_TEXT='LAB_WEBSOCKET_392847'
MANUAL_NUMBER='+390000891271'

class Router(MockRouter):
    poll_text = INBOX
    async def handle(self,request):
        data=dict(await request.post()) if request.method=='POST' else dict(request.query)
        result=await super().handle(request)
        if data.get('page')=='smsList':
            return web.json_response({'data':{'smsListData':{'messages':[{'text':self.poll_text,'sender':NUMBER,'direction':'incoming'}]}}})
        return result
class CountLog(logging.Handler):
    def __init__(self):super().__init__();self.inbox=0;self.number=0;self.out=0;self.extra=[NATIVE,WS_TEXT,MANUAL_NUMBER];self.leaks=0
    def emit(self,r):
        s=self.format(r);self.inbox+=INBOX in s;self.number+=NUMBER in s;self.out+=OUT in s;self.leaks+=any(c in s for c in self.extra)

def count_db(path,canaries):
    out=dict.fromkeys(canaries,0)
    with closing(sqlite3.connect(path)) as db, db:
        names=[x[0] for x in db.execute("select name from sqlite_master where type='table'")]
        for name in names:
            if not name.replace('_','').isalnum():continue
            for row in db.execute('select * from '+name):
                for value in row:
                    if isinstance(value,bytes):value=value.decode('utf-8','replace')
                    if isinstance(value,str):
                        for c in canaries:out[c]+=c in value
    return out

async def main():
  with tempfile.TemporaryDirectory() as root:
    pathlib.Path(root,'custom_components').mkdir();shutil.copytree('/candidate/custom_components/vz_fritz_sms',pathlib.Path(root,'custom_components/vz_fritz_sms'))
    tls,pin=make_tls(root);mock=Router();app=web.Application();app.router.add_route('*','/{any:.*}',mock.handle)
    runner=web.AppRunner(app,access_log=None);await runner.setup();site=web.TCPSite(runner,'127.0.0.1',0,ssl_context=tls);await site.start();base='https://127.0.0.1:'+str(site._server.sockets[0].getsockname()[1]);hass=HomeAssistant(root);hass.config.skip_pip=True
    from homeassistant import loader
    from homeassistant.bootstrap import async_from_config_dict
    from homeassistant.components.recorder import get_instance
    loader.async_setup(hass);db=pathlib.Path(root,'fixture.db')
    cap=CountLog();logging.getLogger().addHandler(cap)
    try:
      assert await async_from_config_dict({'homeassistant':{'country':'IT','time_zone':'Europe/Rome','currency':'EUR'},'recorder':{'db_url':f'sqlite:///{db}','commit_interval':1},'http':{'server_host':'127.0.0.1','server_port':8123},'config':{},'websocket_api':{},'api':{},'script':{'audit_read':{'sequence':[{'action':'vz_fritz_sms.read_journal','response_variable':'journal'}]}}},hass)
      await hass.async_start();admin=await hass.auth.async_create_user('Synthetic admin',group_ids=[GROUP_ID_ADMIN]);ctx=Context(user_id=admin.id);ordinary=await hass.auth.async_create_user('Synthetic ordinary',group_ids=[GROUP_ID_USER]);ro=await hass.auth.async_create_user('Synthetic read-only',group_ids=[GROUP_ID_READ_ONLY])
      assert await async_setup_component(hass,'notify',{})
      from custom_components import vz_fritz_sms as i
      from custom_components.vz_fritz_sms import config_flow as cf
      from custom_components.vz_fritz_sms.router import RouterClient
      async with ClientSession() as session:
        def create(h,d):return RouterClient(base,bytes.fromhex(d['certificate_sha256']),d['username'],d['password'],d['token'],session,lock=i._state(h)['io_lock'])
        with patch.object(i,'create_client',create),patch.object(cf,'create_client',create):
          f=await hass.config_entries.flow.async_init('vz_fritz_sms',context={'source':'user'});fid=f['flow_id'];await hass.config_entries.flow.async_configure(fid,{'host':'192.168.10.3','certificate_sha256':pin.hex()});await hass.config_entries.flow.async_configure(fid,{'username':'synthetic','password':PASSWORD,'token':SECRET});await hass.config_entries.flow.async_configure(fid,{'enable_send':True,'enable_read':True});r=await hass.config_entries.flow.async_configure(fid,{'target':TARGET});await hass.async_block_till_done();entry=r['result'];assert entry.state.value=='loaded'
          async def token(user):return hass.auth.async_create_access_token(await hass.auth.async_create_refresh_token(user,client_id='http://127.0.0.1:8123/'))
          tokens=[await token(u) for u in (admin,ordinary,ro)]
          async def post(path,body,t):
            async with session.post('http://127.0.0.1:8123'+path,json=body,headers={'Authorization':'Bearer '+t}) as resp:
                return resp.status,await resp.json() if resp.content_type=='application/json' else {}
          for tok in tokens:
            async with session.get('http://127.0.0.1:8123/api/',headers={'Authorization':'Bearer '+tok}) as response:assert response.status==200,response.status
          from homeassistant.components.trace import DATA_TRACE
          def trace_count():return sum(len(bucket.runs) for bucket in hass.data.get(DATA_TRACE,{}).values())
          traces_before=trace_count()
          path='/api/config/config_entries/options/flow'
          for tok in tokens[1:]:
            status,_=await post(path,{'handler':entry.entry_id},tok);assert status in (401,403),status
          status,form=await post(path,{'handler':entry.entry_id},tokens[0]);assert status==200 and form['type']=='menu';fid=form['flow_id']
          for tok in tokens[1:]:
            status,_=await post(path+'/'+fid,{'next_step_id':'journal'},tok);assert status in (401,403),status
          status,form=await post(path+'/'+fid,{'next_step_id':'journal'},tokens[0]);assert status==200 and form['type']=='form';assert INBOX in json.dumps(form) and NUMBER in json.dumps(form)
          status,form=await post(path+'/'+fid,{'journal':'synthetic edit'},tokens[0]);assert status==200 and form['type']=='abort';assert trace_count()==traces_before;print('HTTP_OPTIONS_ADMIN_ONLY_INBOX_NO_ACTION_TRACE PASS',flush=True)
          status,form=await post(path,{'handler':entry.entry_id},tokens[0]);assert status==200;fid=form['flow_id']
          status,form=await post(path+'/'+fid,{'next_step_id':'management'},tokens[0]);assert status==200 and form['type']=='menu'
          for tok in tokens[1:]:
            for step in ('delete_select','compose','reply_select'):
              status,_=await post(path+'/'+fid,{'next_step_id':step},tok);assert status in (401,403),status
          status,form=await post(path+'/'+fid,{'next_step_id':'delete_select'},tokens[0]);assert status==200 and form['type']=='abort'
          print('HTTP_MANAGEMENT_ADMIN_ONLY_DEFAULT_OFF PASS',flush=True)
          events=[];unsub=hass.bus.async_listen('call_service',lambda e:events.append(e.data))
          hass.states.async_set('sensor.synthetic_positive_control',MARK)
          f=await hass.config_entries.options.async_init(entry.entry_id);r=await hass.config_entries.options.async_configure(f['flow_id'],{'next_step_id':'journal'});out=next(k.default() for k in r['data_schema'].schema if k.schema=='journal');assert INBOX in out and NUMBER in out
          old=dict(entry.options);r=await hass.config_entries.options.async_configure(f['flow_id'],{'journal':out});assert r['type']=='abort' and entry.options==old
          assert not hass.services.has_service('vz_fritz_sms','read_journal') and not hass.services.has_service('vz_fritz_sms','test_send')
          await hass.async_block_till_done(); assert hass.services.has_service('script','audit_read'), 'script action unavailable'; assert hass.states.get('script.audit_read') is not None; before=sum(d.get('page')=='smsList' for _,d in mock.calls)
          try:await hass.services.async_call('script','audit_read',{},blocking=True,context=ctx)
          except (HomeAssistantError,Unauthorized):pass
          await hass.async_block_till_done();after=sum(d.get('page')=='smsList' for _,d in mock.calls)
          assert after==before;print('SCRIPT_ADMIN_CONTEXT_INBOX_READS',after-before,flush=True)
          from homeassistant.components.trace import DATA_TRACE
          traces=[trace.as_extended_dict() for bucket in hass.data.get(DATA_TRACE,{}).values() for trace in bucket.runs.values()]
          if traces:
              text=json.dumps(traces,default=str);assert INBOX not in text and NUMBER not in text;print('DENIED_SCRIPT_NATIVE_TRACE_WITHOUT_INBOX PASS',len(traces),flush=True)
          else:raise AssertionError('INBOX_NATIVE_TRACE_UNVERIFIED_NO_TRACE_CAPTURED')
          budget=i._state(hass)['budget'];now=6000;budget._clock=lambda:now;budget._monotonic=lambda:now
          f=await hass.config_entries.options.async_init(entry.entry_id);r=await hass.config_entries.options.async_configure(f['flow_id'],{'next_step_id':'verify'});r=await hass.config_entries.options.async_configure(f['flow_id'],{'confirm':True});assert r['type']=='create_entry';await hass.async_block_till_done();now+=61
          options=hass.config_entries.options
          form=await options.async_init(entry.entry_id)
          fid=form["flow_id"]
          await options.async_configure(fid,{"next_step_id":"settings"})
          form=await options.async_configure(fid,dict(enable_send=True,enable_read=True,enable_manual_send=True,target=TARGET))
          assert form["type"]=="create_entry"
          await hass.async_block_till_done()
          mock.expected_target=MANUAL_NUMBER
          before=len(mock.sends)
          status,form=await post(path,{"handler":entry.entry_id},tokens[0])
          url=path+"/"+form["flow_id"]
          for body in ({"next_step_id":"management"},{"next_step_id":"compose"},{"recipient":MANUAL_NUMBER,"message":NATIVE}):
              status,form=await post(url,body,tokens[0])
              assert status==200
          assert form["step_id"]=="manual_confirm" and NATIVE in json.dumps(form) and MANUAL_NUMBER in json.dumps(form)
          status,form=await post(url,{"review":NATIVE,"confirm":True},tokens[0])
          assert status==200 and form["reason"]=="manual_accepted" and mock.sends[before:]==[NATIVE]
          now+=61
          assert await hass.config_entries.async_reload(entry.entry_id)
          await hass.async_block_till_done()
          from custom_components.vz_fritz_sms.panel_api import register_ws
          if "panel_controller" not in i._state(hass):
              i._state(hass)["panel_controller"]=register_ws(hass)
          async with session.ws_connect("http://127.0.0.1:8123/api/websocket") as ws:
              assert (await ws.receive_json())["type"]=="auth_required"
              await ws.send_json({"type":"auth","access_token":tokens[0]})
              assert (await ws.receive_json())["type"]=="auth_ok"
              async def command(n,action,**fields):
                  await ws.send_json(dict(id=n,type="vz_fritz_sms/panel_"+action,**fields))
                  reply=await ws.receive_json(timeout=10)
                  assert reply["id"]==n and reply["success"]
                  return reply["result"]
              loaded=await command(1,"load")
              assert loaded["messages"][0]["text"]==INBOX and loaded["messages"][0]["sender"]==NUMBER
              preview=await command(2,"prepare_send",recipient=MANUAL_NUMBER,text=WS_TEXT)
              assert preview["text"]==WS_TEXT and preview["recipient"]==MANUAL_NUMBER and len(preview["token"])==32
              cap.extra.append(preview["token"])
              result=await command(3,"confirm_send",token=preview["token"],confirm=True)
              assert result["status"]=="router_accepted" and mock.sends[before:]==[NATIVE,WS_TEXT]
          now+=61
          mock.expected_target=TARGET
          assert await hass.config_entries.async_reload(entry.entry_id)
          await hass.async_block_till_done()
          eid=hass.states.async_entity_ids('notify')[0];status,_=await post('/api/services/notify/send_message',{'entity_id':eid,'message':OUT},tokens[1]);assert status==200 and mock.sends[-1]==OUT;print('HTTP_ORDINARY_AUTHORIZED_NOTIFY_EFFECT PASS',flush=True)
          hass.config_entries.async_update_entry(entry,options={**entry.options,"poll_interval":"15"})
          await hass.async_block_till_done()
          poller=entry.runtime_data.poller
          observed=[]
          remove=hass.bus.async_listen('vz_fritz_sms_incoming_observed',lambda event:observed.append(event.data))
          cap.extra.append("SYNTHETIC_POLL_CANARY_7384")
          await poller.async_refresh()
          mock.poll_text=cap.extra[-1]
          await poller.async_refresh()
          await hass.async_block_till_done()
          assert observed==[{}]
          remove()
          await hass.async_block_till_done();await get_instance(hass).async_block_till_done();await asyncio.sleep(2);await get_instance(hass).async_block_till_done()
          from custom_components.vz_fritz_sms.diagnostics import async_get_config_entry_diagnostics
          diag=await async_get_config_entry_diagnostics(hass,entry);assert set(diag)=={'read_enabled','send_enabled','send_verified','runtime_active','quota_profile_valid','quota_domotica','quota_available','quota_hold_clear','quota_store_blocked','quota_clock_blocked','polling_active','polling_stale','polling_stopped','polling_stop_reason','login_confirmation_required'} and diag['polling_stop_reason']=='none' and diag['polling_active'] and all(type(v) is bool for k,v in diag.items() if k!='polling_stop_reason');assert all(c not in json.dumps(diag) for c in (INBOX,NUMBER,OUT,SECRET,PASSWORD,TARGET));print('DIAGNOSTICS_ALLOWLIST PASS',flush=True)
          states=json.dumps([s.as_dict() for s in hass.states.async_all()],default=str);bus=json.dumps(events,default=str)
          counts=await asyncio.to_thread(count_db,db,[INBOX,NUMBER,OUT,MARK,'vz_fritz_sms_incoming_observed',*cap.extra]);assert counts[MARK]>0, 'Recorder control not persisted';assert counts['vz_fritz_sms_incoming_observed']>0, 'Polling observation event not persisted';assert INBOX not in states and NUMBER not in states and OUT not in states
          assert INBOX not in bus and NUMBER not in bus and OUT in bus;assert counts[INBOX]==0 and counts[NUMBER]==0 and cap.inbox==0 and cap.number==0
          traces=json.dumps([t.as_extended_dict() for bucket in hass.data.get(DATA_TRACE,{}).values() for t in bucket.runs.values()],default=str)
          assert cap.leaks==0
          for canary in cap.extra:
              assert counts[canary]==0 and all(canary not in sink for sink in (states,bus,traces,json.dumps(diag)))
          print('NATIVE_WS_MANUAL_RECORDER_CANARIES_PASS',flush=True)
          print('INBOX_STATE_EVENT_LOG_RECORDER_ZERO PASS; RECORDER_CONTROL_POSITIVE PASS',flush=True)
          print('NATIVE_OUTBOUND_SERVICE_EVENT_CONTAINS_TEXT',OUT in bus,'RECORDER_OUTBOX_MATCHES',counts[OUT],'OUTBOX_LOG_MATCHES',cap.out,flush=True)
          assert await hass.config_entries.async_unload(entry.entry_id);unsub()
    finally:logging.getLogger().removeHandler(cap);await hass.async_stop(force=True);await runner.cleanup()
if __name__=='__main__':asyncio.run(main())
