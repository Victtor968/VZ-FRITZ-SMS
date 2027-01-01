"""Separate Core scenario, run like check_ha_runtime in the isolated lab."""
import asyncio
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from aiohttp import ClientSession, web
from homeassistant import loader
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from tests.test_protocol import make_tls, MockRouter, PASSWORD, SECRET


async def main():
    with tempfile.TemporaryDirectory() as root:
        domain = "vz_fritz_sms"
        shutil.copytree(Path("/candidate/custom_components", domain), Path(root, "custom_components", domain))
        tls, pin = make_tls(root)
        router = MockRouter()
        app = web.Application()
        app.router.add_route("*", "/{any:.*}", router.handle)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=tls)
        await site.start()
        base = f"https://127.0.0.1:{runner.addresses[0][1]}"
        hass = HomeAssistant(root)
        hass.config.skip_pip = True
        loader.async_setup(hass)
        async with ClientSession() as session:
            try:
                config = {"country": "IT", "time_zone": "Europe/Rome", "currency": "EUR"}
                assert await async_from_config_dict({"homeassistant": config}, hass)
                assert await async_setup_component(hass, "homeassistant", {})
                assert await async_setup_component(hass, "notify", {})
                from custom_components import vz_fritz_sms as sms
                from custom_components.vz_fritz_sms import config_flow as cf

                def local_client(core, data):
                    return sms.RouterClient(base, bytes.fromhex(data["certificate_sha256"]),
                                            data["username"], data["password"], data["token"],
                                            session, lock=sms._state(core)["io_lock"])

                with patch.object(sms, "create_client", local_client), patch.object(cf, "create_client", local_client):
                    manager = hass.config_entries
                    flow = await manager.flow.async_init(domain, context={"source": "user"})

                    async def submit(**data):
                        return await manager.flow.async_configure(flow["flow_id"], data)

                    bad = await submit(host="bad", certificate_sha256="bad")
                    assert bad["errors"] == {"host": "invalid_host", "certificate_sha256": "invalid_certificate"}
                    form = await submit(host="192.168.10.3", certificate_sha256=Path(root, "cert").read_text())
                    assert form["step_id"] == "credentials"
                    credentials = dict(username="synthetic", password=PASSWORD, token=SECRET)
                    bad = await submit(**dict(credentials, token="!"))
                    assert bad["errors"] == {"token": "invalid_token"}
                    assert not router.calls and not manager.async_entries(domain)
                    router.mode = "bad_login"
                    bad = await submit(**credentials)
                    assert bad["errors"] == {"base": "cannot_connect"}
                    assert router.calls and not manager.async_entries(domain)
                    router.mode = "normal"
                    form = await submit(**credentials)
                    assert form["step_id"] == "features"
                    result = await submit(enable_read=True, enable_send=False)
                    assert result["type"] == "create_entry"
                    await hass.async_block_till_done()
                    entry = result["result"]
                    assert manager.async_entries(domain) == [entry] and entry.state.value == "loaded"
                    assert entry.data["certificate_sha256"] == pin.hex()
                    assert entry.data["target"] == "" and entry.data["verified_send"] is False
                    assert sum("tfa_googleauth_info" in data for _, data in router.calls) == 2
                    count = len(router.calls)
                    options = await manager.options.async_init(entry.entry_id)
                    denied = await manager.options.async_configure(options["flow_id"], {"next_step_id": "verify"})
                    assert denied["reason"] == "sending_disabled"
                    assert await manager.async_unload(entry.entry_id)
                    assert not sms._state(hass)["entries"]
                    assert len(router.calls) == count and not router.sends
                    assert not any(path == "/data.lua" for path, _ in router.calls)
                    print("CORE_READ_ONLY_RETRY_AND_UNLOAD PASS")
            finally:
                await hass.async_stop(force=True)
                await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
