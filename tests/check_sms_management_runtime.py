"""HA Core native OptionsFlow and TLS mock; all data synthetic, no external network."""
import asyncio,tempfile,shutil,pathlib
from homeassistant.data_entry_flow import InvalidData
from unittest.mock import patch
from aiohttp import web,ClientSession
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from tests.test_protocol import make_tls,MockRouter,SECRET,PASSWORD,TARGET,SID,CH
from tests.test_selective_delete import DeleteMock,row
class ManagementMock(DeleteMock):
    def __init__(self):
        super().__init__()
        self.after_request = None
        self.records=[dict(row(10),sender="+39000000001"),dict(row(11,"outgoing"),receiver=TARGET),row(12)]
    async def handle(self,request):
        d=dict(await request.post()) if request.method=="POST" else dict(request.query)
        if request.path=="/login_sid.lua" and request.method=="POST" and self.mode=="blocked_login_post":
            self.calls.append((request.path,d.copy()))
            return web.Response(text="<SessionInfo><SID>0000000000000000</SID><BlockTime>4</BlockTime></SessionInfo>")
        if request.path=="/data.lua" and d.get("page")=="smsList" and self.mode=="malformed_poll":
            self.calls.append((request.path,d.copy()))
            return web.json_response({"data": {}})
        if request.path=="/login_sid.lua" and request.method=="GET" and d.get("version")=="2" and self.mode in ("malformed_block", "huge_block", "missing_block", "duplicate_block", "reverse_block", "double_zero", "nested_block", "child_block", "wrong_root_block", "attribute_block", "noncanonical_block"):
            self.calls.append((request.path,d.copy()))
            return web.Response(text={
                "malformed_block": "<SessionInfo><BlockTime>invalid</BlockTime></SessionInfo>",
                "huge_block": "<SessionInfo><BlockTime>9999999999</BlockTime></SessionInfo>",
                "missing_block": f"<SessionInfo><Challenge>{CH}</Challenge></SessionInfo>",
                "duplicate_block": f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime>0</BlockTime><BlockTime>60</BlockTime></SessionInfo>",
                "reverse_block": f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime>60</BlockTime><BlockTime>0</BlockTime></SessionInfo>",
                "double_zero": f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime>0</BlockTime><BlockTime>0</BlockTime></SessionInfo>",
                "nested_block": f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime>0</BlockTime><Extra><BlockTime>60</BlockTime></Extra></SessionInfo>",
                "child_block": f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime>0<x/>60</BlockTime></SessionInfo>",
                "wrong_root_block": f"<Wrong><Challenge>{CH}</Challenge><BlockTime>0</BlockTime></Wrong>",
                "attribute_block": f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime x='0'>0</BlockTime></SessionInfo>",
                "noncanonical_block": f"<SessionInfo><Challenge>{CH}</Challenge><BlockTime>00</BlockTime></SessionInfo>",
            }[self.mode])
        if request.path=="/data.lua" and d.get("page")=="smsSendMsg":
            assert self.auth and d.get("sid")==SID
            if 'confirmed' in d:
                assert self.tfa and self.second and d.get("new_uid")=="42"
                self.sends.append((d["recipient"],d["newMessage"]))
                return web.json_response({"data":{"second_apply":"ok"}})
            if 'second_apply' in d:
                self.second=True;return web.json_response({"data":{"second_apply":"twofactor"}})
            return web.json_response({"data":{"new_uid":"42"}})
        response = await super().handle(request)
        if self.after_request is not None:
            await self.after_request(request.path, d)
        return response

async def main():
  with tempfile.TemporaryDirectory() as root:
    pathlib.Path(root,"custom_components").mkdir();shutil.copytree("/candidate/custom_components/vz_fritz_sms",pathlib.Path(root,"custom_components/vz_fritz_sms"))
    ctx,pin=make_tls(root);mock=ManagementMock();app=web.Application();app.router.add_route("*","/{any:.*}",mock.handle)
    runner=web.AppRunner(app,access_log=None);await runner.setup();site=web.TCPSite(runner,"127.0.0.1",0,ssl_context=ctx);await site.start()
    base="https://127.0.0.1:"+str(site._server.sockets[0].getsockname()[1]);hass=HomeAssistant(root);hass.config.skip_pip=True
    from homeassistant import loader
    from homeassistant.bootstrap import async_from_config_dict
    loader.async_setup(hass)
    assert await async_from_config_dict({"homeassistant":{"country":"IT","time_zone":"Europe/Rome","currency":"EUR"}},hass)
    async with ClientSession() as session:
      try:
        assert await async_setup_component(hass,"homeassistant",{});assert await async_setup_component(hass,"notify",{})
        from custom_components import vz_fritz_sms as i
        from custom_components.vz_fritz_sms import config_flow as cf
        from custom_components.vz_fritz_sms.router import RouterClient
        def create_client(h,d):return RouterClient(base,bytes.fromhex(d["certificate_sha256"]),d["username"],d["password"],d["token"],session,lock=i._state(h)["io_lock"])
        with patch.object(i,"create_client",create_client),patch.object(cf,"create_client",create_client):
          f=await hass.config_entries.flow.async_init("vz_fritz_sms",context={"source":"user"});fid=f["flow_id"]
          await hass.config_entries.flow.async_configure(fid,{"host":"192.168.10.3","certificate_sha256":pin.hex()})
          await hass.config_entries.flow.async_configure(fid,{"username":"synthetic","password":PASSWORD,"token":SECRET})
          await hass.config_entries.flow.async_configure(fid,{"enable_send":True,"enable_read":True})
          result=await hass.config_entries.flow.async_configure(fid,{"target":TARGET});entry=result["result"];await hass.async_block_till_done();assert entry.state.value=="loaded"
          budget=i._state(hass)["budget"]; now=6000;budget._clock=lambda:now;budget._monotonic=lambda:now
          async def menu(name,sub=None):
            f=await hass.config_entries.options.async_init(entry.entry_id);f=await hass.config_entries.options.async_configure(f["flow_id"],{"next_step_id":name})
            if sub is not None:
                assert f["type"]=="menu";f=await hass.config_entries.options.async_configure(f["flow_id"],{"next_step_id":sub})
            return f
          async def form(f,data):return await hass.config_entries.options.async_configure(f["flow_id"],data)
          def default(f,field):return next(k.default() for k in f["data_schema"].schema if k.schema==field)
          def preview(f):
              return next(k.description["suggested_value"] for k in f["data_schema"].schema if k.schema=="review")
          def choices(f,field):return next(v.config["options"] for k,v in f["data_schema"].schema.items() if k.schema==field)
          assert not i.settings(entry).get("enable_delete") and not i.settings(entry).get("enable_manual_send")
          assert (await menu("management","delete_select"))["type"]=="abort"
          assert (await menu("management","compose"))["type"]=="abort"
          assert not mock.deletes and not mock.sends
          assert (await menu("management","delete_status"))["reason"]=="delete_status_none"
          print("DEFAULT_OFF_NO_MUTATION PASS")
          f=await menu("management","received");assert "↓" in default(f,"journal");assert "Sent synthetic" not in default(f,"journal")
          f=await menu("management","sent");assert "↑" in default(f,"journal")
          print("FILTERED_NATIVE_VIEWS PASS")
          f=await menu("settings");r=await form(f,{"enable_send":True,"enable_read":True,"enable_delete":True,"enable_manual_send":True,"target":TARGET});assert r["type"]=="create_entry";await hass.async_block_till_done()
          f=await menu("verify");r=await form(f,{"confirm":True});assert r["type"]=="create_entry";await hass.async_block_till_done()
          assert len(mock.sends)==1 and mock.sends[0][0]==TARGET
          now+=61
          print("FIXED_NOTIFY_VERIFICATION_PRESERVED PASS")
          f=await menu("management","delete_select");assert f["step_id"]=="delete_select";opts=choices(f,"selection");assert len(opts)==3 and all(not x["value"].isdigit() for x in opts)
          f=await form(f,{"selection":[opts[1]["value"],opts[2]["value"]]});assert f["step_id"]=="delete_confirm" and not mock.deletes
          try:await form(f,{"confirm":"false","review":preview(f)});raise AssertionError("string confirmation accepted")
          except InvalidData:pass
          assert not mock.deletes
          f=await form(f,{"confirm":False,"review":preview(f)});assert f["type"]=="form" and not mock.deletes
          original=preview(f)
          try:await form(f,{"confirm":True});raise AssertionError("missing preview accepted")
          except InvalidData:pass
          f=await form(f,{"confirm":True,"review":"Tampered preview"})
          assert f["errors"]=={"review":"preview_changed"} and preview(f)==original and not mock.deletes
          f=await form(f,{"confirm":True,"review":original});assert f["type"]=="abort" and mock.deletes==[11,12] and [m["uid"] for m in mock.records]==[10]
          status=await menu("management","delete_status");assert status["reason"]=="delete_status_confirmed" and status["description_placeholders"]["confirmed"]=="2"
          print("SELECTIVE_MULTI_NATIVE_CONFIRM PASS")
          # Interleave a synthetic competing ledger reservation after the journal read.
          ledger=i._state(hass)['delete_ledger'];runtime=entry.runtime_data
          original=runtime.read_journal
          async def interleaved(*,full_snapshot=False):
            result=await original(full_snapshot=full_snapshot)
            previous=await ledger.status()
            await ledger.reserve(previous['generation'],{'status':'uncertain','confirmed':0,'uncertain':1,'remaining':0})
            return result
          with patch.object(runtime,'read_journal',interleaved):
            stale=await menu("management","delete_select")
          assert stale['type']=='abort' and stale['reason']=='configuration_changed' and mock.deletes==[11,12]
          print("DELETE_SNAPSHOT_OUTCOME_INTERLEAVING_BLOCKED PASS")
          f=await menu("management","delete_select")
          opts=choices(f,"selection")
          f=await form(f,{"selection":[opts[0]["value"]]})
          assert f["step_id"]=="delete_confirm_uncertain"
          f=await form(f,{"confirm":False,"review":preview(f)})
          assert f["step_id"]=="delete_confirm_uncertain" and mock.deletes==[11,12]
          f=await menu("management","compose");f=await form(f,{"recipient":"+39000000002","message":"Synthetic new SMS"});assert f["step_id"]=="manual_confirm" and len(mock.sends)==1
          try:await form(f,{"confirm":"false","review":preview(f)});raise AssertionError("string confirmation accepted")
          except InvalidData:pass
          assert len(mock.sends)==1
          f=await form(f,{"confirm":False,"review":preview(f)});assert f["type"]=="form" and len(mock.sends)==1
          original=preview(f)
          try:await form(f,{"confirm":True});raise AssertionError("missing preview accepted")
          except InvalidData:pass
          f=await form(f,{"confirm":True,"review":"Tampered preview"})
          assert f["errors"]=={"review":"preview_changed"} and preview(f)==original and len(mock.sends)==1
          f=await form(f,{"confirm":True,"review":original});assert f["type"]=="abort" and mock.sends[-1]==("+39000000002","Synthetic new SMS") and len(mock.sends)==2
          print("MANUAL_SEND_EXACT_TARGET_AND_TEXT PASS")
          print("STRICT_BOOLEAN_REJECTED_BY_CORE PASS")
          now+=61;assert await hass.config_entries.async_reload(entry.entry_id);await hass.async_block_till_done()
          mock.records[0]["from"]=mock.records[0].pop("sender")
          f=await menu("management","reply_select");assert f["type"]=="abort" and f["reason"]=="nothing_to_reply" and len(mock.sends)==2
          print("UNVERIFIED_ALIAS_REFUSED_BY_CORE PASS")
          mock.records[0]["direction"]="incoming"
          f=await menu("management","reply_select");opts=choices(f,"reply");assert len(opts)==1;f=await form(f,{"reply":opts[0]["value"]});assert f["step_id"]=="reply_compose"
          f=await form(f,{"message":"Synthetic answer"});assert f["step_id"]=="manual_confirm"
          f=await form(f,{"confirm":True,"review":"modified"})
          assert f["errors"]=={"review":"preview_changed"} and len(mock.sends)==2
          f=await form(f,{"confirm":True,"review":preview(f)});assert f["type"]=="abort" and mock.sends[-1]==("+39000000001","Synthetic answer") and len(mock.sends)==3
          assert all(not hass.services.has_service("vz_fritz_sms",n) for n in ("delete","delete_sms","send_manual","read_journal"))
          print("REPLY_EXACT_SENDER_AND_NO_NEW_SERVICES PASS")
          now+=61
          budget=entry.runtime_data.budget
          ident=await budget.reserve()
          await budget.settle(ident,"uncertain")
          f=await menu("management","compose")
          f=await form(f,{"recipient":"+39000000002","message":"Synthetic new SMS"})
          assert f["step_id"]=="manual_confirm_uncertain"
          f=await form(f,{"confirm":False,"review":preview(f)})
          assert f["step_id"]=="manual_confirm_uncertain" and len(mock.sends)==3
          # A reconfiguration form opened before an option mutation must not overwrite it.
          stale=await hass.config_entries.flow.async_init('vz_fritz_sms',context={'source':'reconfigure','entry_id':entry.entry_id})
          assert stale['step_id']=='reconfigure'
          stale=await hass.config_entries.flow.async_configure(stale['flow_id'],{'host':entry.data['host'],'certificate_sha256':entry.data['certificate_sha256']})
          assert stale['step_id']=='credentials'
          hass.config_entries.async_update_entry(entry,options={**entry.options,'enable_delete':False})
          await hass.async_block_till_done()
          denied=await hass.config_entries.flow.async_configure(stale['flow_id'],{'username':'synthetic','password':PASSWORD,'token':SECRET})
          assert denied['type']=='abort' and denied['reason']=='configuration_changed' and i.settings(entry)['enable_delete'] is False
          print("STALE_RECONFIGURE_BLOCKED PASS")
          status=await menu("management","delete_status");assert status["reason"]=="delete_status_uncertain" and status["description_placeholders"]["uncertain"]=="1"
          print("DELETION_OUTCOME_VISIBLE_WHEN_DISABLED PASS")
      finally:
        await hass.async_stop(force=True);await runner.cleanup()
if __name__=="__main__":asyncio.run(main())
