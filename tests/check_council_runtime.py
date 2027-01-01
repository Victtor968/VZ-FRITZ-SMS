"""Dot LAB only. Real Core HTTP and entity service, synthetic loopback TLS router."""
import asyncio
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from aiohttp import ClientSession, web
from homeassistant import loader
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_READ_ONLY, GROUP_ID_USER
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from tests.test_council_checkpoints import JournalRouter
from tests.test_protocol import make_tls, PASSWORD, SECRET, TARGET


async def run(root):
    shutil.copytree(Path("custom_components/vz_fritz_sms"), Path(root, "custom_components/vz_fritz_sms"))
    tls, pin = make_tls(root)
    router = JournalRouter()
    app = web.Application()
    app.router.add_route("*", "/{any:.*}", router.handle)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=tls)
    await site.start()
    base = "https://127.0.0.1:" + str(site._server.sockets[0].getsockname()[1])
    hass = HomeAssistant(root)
    hass.config.skip_pip = True
    loader.async_setup(hass)
    try:
        assert await async_from_config_dict({
            "homeassistant": {"country": "IT", "time_zone": "Europe/Rome", "currency": "EUR"},
            "http": {"server_host": "127.0.0.1", "server_port": 8123}, "config": {}, "api": {},
        }, hass)
        await hass.async_start()
        assert await async_setup_component(hass, "notify", {})
        from custom_components import vz_fritz_sms as sms
        from custom_components.vz_fritz_sms import config_flow

        async with ClientSession() as session:
            def create(h, data):
                return sms.RouterClient(base, pin, data["username"], data["password"], data["token"],
                                        session, lock=sms._state(h)["io_lock"])

            with patch.object(sms, "create_client", create), patch.object(config_flow, "create_client", create):
                flow = hass.config_entries.flow
                fid = (await flow.async_init(sms.DOMAIN, context={"source": "user"}))["flow_id"]
                await flow.async_configure(fid, {"host": "192.168.10.3", "certificate_sha256": pin.hex()})
                await flow.async_configure(fid, {"username": "synthetic", "password": PASSWORD, "token": SECRET})
                await flow.async_configure(fid, {"enable_send": True, "enable_read": True})
                entry = (await flow.async_configure(fid, {"target": TARGET}))["result"]
                await hass.async_block_till_done()
                await exercise(hass, session, entry, router, sms._state(hass))
                assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        await hass.async_stop(force=True)
        await runner.cleanup()


async def exercise(hass, session, entry, router, state):
    async def actor(group):
        user = await hass.auth.async_create_user("LAB", group_ids=[group])
        refresh = await hass.auth.async_create_refresh_token(user, client_id="http://127.0.0.1:8123/")
        return user, hass.auth.async_create_access_token(refresh)

    async def post(path, body, token):
        async with session.post("http://127.0.0.1:8123/api/" + path, json=body,
                                headers={"Authorization": "Bearer " + token}) as response:
            return response.status, await response.json() if response.content_type == "application/json" else {}

    async def queued(operation, user, group):
        lock = state["io_lock"]
        before = (len(router.calls), len(router.sends), len(router.deletes))
        async with lock:
            task = asyncio.create_task(operation)
            async with asyncio.timeout(5):
                while not lock._waiters:
                    assert not task.done(), "HTTP operation never queued"
                    await asyncio.sleep(.01)
            await hass.auth.async_update_user(user, group_ids=[group])
        response = await asyncio.wait_for(task, 10)
        assert before == (len(router.calls), len(router.sends), len(router.deletes))
        return response

    path = "config/config_entries/options/flow"

    async def menu(token, *steps):
        status, form = await post(path, {"handler": entry.entry_id}, token)
        assert status == 200 and form["type"] == "menu"
        url = path + "/" + form["flow_id"]
        for step in steps:
            status, form = await post(url, {"next_step_id": step}, token)
            assert status == 200 and form["step_id"] == step
        return url, form

    now = 6000
    state["budget"]._clock = state["budget"]._monotonic = lambda: now
    _, admin = await actor(GROUP_ID_ADMIN)
    for step, values in [
        ("settings", {"enable_send": True, "enable_read": True, "enable_manual_send": True,
                      "enable_delete": True, "target": TARGET}),
        ("verify", {"confirm": True}),
    ]:
        url, _ = await menu(admin, step)
        status, form = await post(url, values, admin)
        assert status == 200 and form["type"] == "create_entry"
        await hass.async_block_till_done()
    assert len(router.sends) == 1
    now += 61

    for step in ("compose", "delete_select"):
        user, token = await actor(GROUP_ID_ADMIN)
        url, form = await menu(token, "management", step)
        if step == "compose":
            data = {"recipient": TARGET, "message": "LAB"}
            expected = "manual_not_started"
        else:
            field = next(item for item in form["data_schema"] if item["name"] == "selection")
            data = {"selection": [field["selector"]["select"]["options"][0]["value"]]}
            expected = "delete_result_unavailable"
        status, form = await post(url, data, token)
        assert status == 200 and form["step_id"] in ("manual_confirm", "delete_confirm")
        field = next(item for item in form["data_schema"] if item["name"] == "review")
        review = field.get("description", {}).get("suggested_value") or field.get("suggested_value")
        assert isinstance(review,str), (field.keys(), field.get("description", {}).keys())
        assert review
        status, form = await queued(post(url, {"confirm": True, "review": review}, token), user, GROUP_ID_USER)
        assert status == 200 and form["reason"] == expected
        assert (await post(path, {"handler": entry.entry_id}, token))[0] in (401, 403)

    ordinary, token = await actor(GROUP_ID_USER)
    service = "services/notify/send_message"
    data = {"entity_id": hass.states.async_entity_ids("notify")[0], "message": "LAB"}
    status, _ = await queued(post(service, data, token), ordinary, GROUP_ID_READ_ONLY)
    assert status >= 400
    assert len(router.sends) == 1 and not router.deletes
    _, fresh = await actor(GROUP_ID_USER)
    assert (await post(service, data, fresh))[0] == 200
    assert len(router.sends) == 2 and router.sends[-1] == "LAB" and not router.deletes
    print("Core LAB queued revocation and positive controls PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(run(directory))
