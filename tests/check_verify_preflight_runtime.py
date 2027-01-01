"""LAB only. Real Core options flow, translations, service and WebSocket; synthetic TLS router."""
import asyncio
import re
import json
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from aiohttp import ClientSession, web
from homeassistant import loader
from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.translation import async_get_translations

from tests.test_council_checkpoints import JournalRouter
from tests.test_protocol import make_tls, PASSWORD, SECRET, TARGET
from tests.test_selective_delete import row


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
            "http": {"server_host": "127.0.0.1", "server_port": 8123},
            "config": {}, "api": {}, "websocket_api": {},
        }, hass)
        await hass.async_start()
        from custom_components import vz_fritz_sms as sms
        from custom_components.vz_fritz_sms import config_flow
        from custom_components.vz_fritz_sms.panel_api import register_ws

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
                sms._state(hass)["panel_controller"] = register_ws(hass)
                await exercise(hass, session, entry, router, sms._state(hass))
                assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        await hass.async_stop(force=True)
        await runner.cleanup()


async def exercise(hass, session, entry, router, state):
    budget = state["budget"]
    now = 6000
    boot = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    budget._clock = budget._monotonic = lambda: now
    budget._boot_id = lambda: boot

    def elapse(seconds=61):
        nonlocal now
        now += seconds

    def send_posts():
        return sum(fields.get("page") == "smsSendMsg" for _, fields in router.calls)

    async def actor(group):
        user = await hass.auth.async_create_user("LAB", group_ids=[group])
        refresh = await hass.auth.async_create_refresh_token(user, client_id="http://127.0.0.1:8123/")
        return user, hass.auth.async_create_access_token(refresh)

    admin, token = await actor(GROUP_ID_ADMIN)

    async def step(name):
        form = await hass.config_entries.options.async_init(entry.entry_id)
        return await hass.config_entries.options.async_configure(form["flow_id"], {"next_step_id": name})

    async def submit(form, values=None):
        return await hass.config_entries.options.async_configure(
            form["flow_id"], {"confirm": True} if values is None else values)

    async def status():
        return await hass.services.async_call(
            "vz_fritz_sms", "delivery_status", {}, blocking=True, return_response=True,
            context=Context(user_id=admin.id))

    async def rejected(key, *, sends=0):
        form = await step("verify")
        result = await submit(form)
        assert result["type"] == "form" and result["errors"] == {"base": key}, (key, result)
        assert send_posts() == sends
        repeated = await submit(form)
        assert repeated["reason"] == "test_reopen", repeated
        assert not entry.options.get("verified_send") and send_posts() == sends

    # Every new key resolves through Core's own translation loader.
    for language in ("en", "it"):
        loaded = await async_get_translations(hass, language, "options", ["vz_fritz_sms"])
        assert "⚠" in loaded["component.vz_fritz_sms.options.step.verify.description"]
        assert ("esito incerto" if language == "it" else "uncertain outcome") in loaded["component.vz_fritz_sms.options.step.verify.description"]
        assert "✓" in loaded["component.vz_fritz_sms.options.step.manual_confirm.description"]
        assert "◐" in loaded["component.vz_fritz_sms.options.step.delete_confirm.description"]
        for suffix in ("error.test_not_started_journal_full", "error.test_not_started_clock_hold",
                       "abort.journal_capacity_exceeded", "abort.manual_not_started_quota"):
            assert loaded["component.vz_fritz_sms.options." + suffix], (language, suffix)

    # Exercise every native catalog entry through Core's real loader.
    from tests.check_native_i18n import flatten
    catalogs = {language: json.loads(Path(
        f"custom_components/vz_fritz_sms/translations/{language}.json").read_text())
        for language in ("en", "it")}
    for category in catalogs["en"]:
        for language in ("en", "it", "de"):
            catalog = catalogs["it" if language == "it" else "en"]
            expected = flatten(catalog[category])
            full = flatten(catalog)
            loaded = await async_get_translations(hass, language, category, ["vz_fritz_sms"])
            for suffix, value in expected.items():
                key = f"component.vz_fritz_sms.{category}.{suffix}"
                assert key in loaded and loaded[key], (language, key)
                value = re.sub(r"%key:component::vz_fritz_sms::([^%]+)%",
                               lambda match: full[match[1].replace("::", ".")], value)
                assert loaded[key] == value, (language, key)
    for language in ("en", "it"):
        loaded = await async_get_translations(hass, language, "options", ["vz_fritz_sms"])
        sentence = "Esito precedente incerto." if language == "it" else "Previous outcome uncertain."
        for consent_step in ("verify", "manual_confirm", "delete_confirm"):
            prefix = f"component.vz_fritz_sms.options.step.{consent_step}"
            assert loaded[prefix + "_uncertain.description"].startswith(sentence)
            assert not loaded[prefix + ".description"].startswith(sentence)

    # Custom integration native catalogs and unsupported-language English fallback.
    for category, suffix in (
        ("services", "delivery_status.name"),
        ("services", "delivery_status.description"),
        ("exceptions", "notify_title.message"),
        ("exceptions", "notify_uncertain_auth.message"),
        ("config", "abort.reauth_successful"),
        ("selector", "poll_interval.options.off"),
    ):
        key = f"component.vz_fritz_sms.{category}.{suffix}"
        texts = {}
        for language in ("en", "it", "de"):
            loaded = await async_get_translations(hass, language, category, ["vz_fritz_sms"])
            texts[language] = loaded[key]
        assert texts["en"] and texts["it"] and texts["it"] != texts["en"], key
        assert texts["de"] == texts["en"], key

    router.rows = [row(i) for i in range(1, 101)]
    await rejected("test_not_started_journal_full")
    assert (await status())["last_outcome"] == "not_started"
    print("CORE_VERIFY_FULL_JOURNAL_EXPLICIT_ZERO_SEND PASS")

    router.rows = [row(i) for i in range(1, 102)]
    assert (await step("journal"))["reason"] == "journal_capacity_exceeded"
    ws = await session.ws_connect("http://127.0.0.1:8123/api/websocket")
    try:
        assert (await ws.receive_json())["type"] == "auth_required"
        await ws.send_json({"type": "auth", "access_token": token})
        assert (await ws.receive_json())["type"] == "auth_ok"
        await ws.send_json({"id": 1, "type": "vz_fritz_sms/panel_load"})
        reply = await ws.receive_json(timeout=10)
        assert not reply["success"] and reply["error"]["code"] == "sms_capacity_exceeded", reply
        assert set(reply["error"]) == {"code", "message"} and "result" not in reply
    finally:
        await ws.close()
    assert send_posts() == 0 and not router.deletes
    print("CORE_CAPACITY_OPTIONS_AND_WS_NO_OPERATION PASS")

    router.rows = [row(1)]
    elapse()
    # Persist the observed age before simulating a host reboot. The complete
    # ledger retains capacity and opening consent performs no router call.
    await budget.initialize_clock()
    old_boot, boot = boot, "11111111-2222-3333-4444-555555555555"
    assert boot != old_boot
    await budget.initialize_clock()
    calls=len(router.calls)
    before=await budget.status()
    available=await step("verify")
    assert available["type"]=="form" and available["step_id"]=="verify",available
    assert await budget.clock_hold_seconds()==0
    assert await budget.status()==before and len(router.calls)==calls and send_posts()==0
    elapse(86400)
    print("CORE_VERIFY_REBOOT_CAPACITY_ZERO_SEND PASS")

    # Administrator revoked over the real options HTTP endpoint while queued.
    path = "http://127.0.0.1:8123/api/config/config_entries/options/flow"
    revocable, other = await actor(GROUP_ID_ADMIN)

    async def post(url, body):
        async with session.post(url, json=body, headers={"Authorization": "Bearer " + other}) as response:
            return response.status, await response.json()

    _, menu = await post(path, {"handler": entry.entry_id})
    url = path + "/" + menu["flow_id"]
    assert (await post(url, {"next_step_id": "verify"}))[1]["step_id"] == "verify"
    calls = len(router.calls)
    lock = state["io_lock"]
    async with lock:
        task = asyncio.create_task(post(url, {"confirm": True}))
        async with asyncio.timeout(5):
            while not lock._waiters:
                assert not task.done(), "verification never queued"
                await asyncio.sleep(.01)
        await hass.auth.async_update_user(revocable, group_ids=[GROUP_ID_USER])
    code, result = await asyncio.wait_for(task, 10)
    assert code == 200 and result["errors"] == {"base": "test_not_started"}, result
    assert len(router.calls) == calls and send_posts() == 0
    print("CORE_VERIFY_REVOKED_WHILE_QUEUED_ZERO_SEND PASS")

    # A full-journal diagnostic must not survive revocation during cleanup.
    revocable, other = await actor(GROUP_ID_ADMIN)
    _, menu = await post(path, {"handler": entry.entry_id})
    url = path + "/" + menu["flow_id"]
    assert (await post(url, {"next_step_id": "verify"}))[1]["step_id"] == "verify"
    router.rows = [row(i) for i in range(1, 101)]
    router.pause = "logout"
    router.reached.clear()
    router.release.clear()
    task = asyncio.create_task(post(url, {"confirm": True}))
    try:
        await asyncio.wait_for(router.reached.wait(), 5)
        await hass.auth.async_update_user(revocable, group_ids=[GROUP_ID_USER])
    finally:
        router.release.set()
        router.pause = "none"
    code, result = await asyncio.wait_for(task, 10)
    assert code == 200 and result["errors"] == {"base": "test_not_started"}, result
    assert (await status())["last_outcome"] == "not_started"
    assert send_posts() == 0 and not router.sends and not router.deletes
    print("CORE_VERIFY_REVOKED_DURING_FULL_JOURNAL_LOGOUT_NO_DISCLOSURE PASS")

    elapse()
    router.rows = [row(1)]
    router.mode = "uncertain_final"
    form = await step("verify")
    result = await submit(form)
    assert result["errors"] == {"base": "test_incomplete"}, result
    assert len(router.sends) == 1
    assert (await status())["last_outcome"] == "uncertain"
    posts = send_posts()
    assert (await submit(form))["reason"] == "test_reopen" and send_posts() == posts
    print("CORE_VERIFY_UNCERTAIN_NOT_REPLAYED PASS")

    router.mode = "normal"
    router.rows = [row(i) for i in range(1, 101)]
    elapse()
    await rejected("test_not_started_journal_full", sends=posts)
    seen = await status()
    assert (seen["last_outcome"], seen["review_outcome"]) == ("not_started", "uncertain"), seen
    print("CORE_LATER_NOT_STARTED_KEEPS_RISK PASS")

    router.rows = [row(1)]
    elapse()
    form = await step("verify")
    assert form["step_id"] == "verify_uncertain", form
    assert form["description_placeholders"]["previous"] == "⚠", form
    result = await submit(form)
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()
    assert entry.options["verified_send"] is True and len(router.sends) == 2
    print("CORE_VERIFY_NORMAL_PATH_AFTER_REJECTIONS PASS")

    for enabled in (False, True):
        form = await step("settings")
        assert (await submit(form, {"enable_read": True, "enable_send": enabled,
                                    "target": TARGET}))["type"] == "create_entry"
        await hass.async_block_till_done()
    assert entry.options["verified_send"] is False
    elapse()
    router.mode = "bad_otp"
    result = await submit(await step("verify"))
    assert result["errors"] == {"base": "test_incomplete"}, result
    await hass.async_block_till_done()
    assert entry.options["verified_send"] is False and len(router.sends) == 2
    assert any(flow["context"]["source"] == "reauth" for flow in hass.config_entries.flow.async_progress())
    print("CORE_VERIFY_UNCERTAIN_AUTH_REVOKES PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        asyncio.run(run(directory))
