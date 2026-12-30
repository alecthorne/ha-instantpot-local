"""Setup screens, against the simulated pot."""

import pytest
from conftest import KEY, MAC_TEXT, PASSWORD, SSID

from custom_components.instantpot_local.const import DOMAIN

WIFI = {"ssid": SSID, "password": PASSWORD}


async def start(hass, host=None):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["errors"] == {}
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": host} if host else {}
    )


@pytest.mark.parametrize("host", [None, "127.0.0.1"])
async def test_setup(hass, pot, host):
    result = await start(hass, host)
    assert result["step_id"] == "wifi"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], WIFI)
    assert result["type"] == "create_entry"
    assert result["data"]["bootstrap_key"] == KEY.hex()
    assert result["data"]["mac"] == MAC_TEXT
    assert PASSWORD not in str(result["data"])
    await hass.async_block_till_done()
    assert hass.states.get("sensor.instant_pot_state").state == "standby"


@pytest.mark.parametrize(
    ("device_id", "error"), [(0, "invalid_auth"), (123456, "registered")]
)
async def test_refused_key_then_retry(hass, pot, device_id, error):
    pot.device_id = device_id
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**WIFI, "password": "wrong"}
    )
    assert result["errors"] == {"base": error}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], WIFI)
    assert result["type"] == "create_entry"


async def test_other_midea_device_is_ignored(hass, pot):
    pot.serial = b"0000AC11100020010000000000000000"
    assert (await start(hass))["errors"] == {"base": "not_found"}
    assert (await start(hass, "127.0.0.1"))["errors"] == {"base": "cannot_connect"}


async def test_already_configured(hass, pot, entry):
    result = await start(hass)
    assert result["reason"] == "already_configured"


async def test_reauth(hass, pot, entry):
    """A key the pot refuses at startup leads to the repair screen."""
    good = pot.key
    pot.key = bytes(32)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state.value == "setup_error"
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], WIFI)
    assert result["errors"] == {"base": "invalid_auth"}
    pot.key = good
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], WIFI)
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.state.value == "loaded"


async def test_reconfigure(hass, pot, entry):
    hass.config_entries.async_update_entry(entry, data={**entry.data, "port": 1})
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1"}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["port"] == pot.tcp.getsockname()[1]


async def test_reconfigure_other_pot(hass, pot, entry):
    pot.mac = bytes.fromhex("020000000002")
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1"}
    )
    assert result["reason"] == "wrong_device"
