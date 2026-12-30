"""Entities and actions, against the simulated pot."""

import json
from pathlib import Path

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.instantpot_local.button import CANCEL, CancelButton
from custom_components.instantpot_local.const import DOMAIN
from custom_components.instantpot_local.diagnostics import (
    async_get_config_entry_diagnostics,
)

ROOT = Path(__file__).parent.parent


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def state(hass, entity_id):
    return hass.states.get(entity_id).state


async def start(hass, entry, **extra):
    data = {
        "config_entry_id": entry.entry_id,
        "program": "manual",
        "cook_time": 75,
        **extra,
    }
    await hass.services.async_call(DOMAIN, "start_cooking", data, blocking=True)


async def test_status(hass, pot, entry):
    pot.command_type, pot.preset, pot.cook = 4, 2, 95
    pot.flags = 0b001000
    await setup(hass, entry)
    assert state(hass, "sensor.instant_pot_state") == "pressure"
    assert state(hass, "sensor.instant_pot_program") == "soup"
    assert state(hass, "sensor.instant_pot_cook_time") == "95"
    assert state(hass, "sensor.instant_pot_error") == "no_error"
    assert state(hass, "binary_sensor.instant_pot_lid") == "off"
    assert state(hass, "binary_sensor.instant_pot_burn_warning") == "on"
    assert state(hass, "switch.instant_pot_sound") == "off"


async def test_unnamed_codes_are_unknown(hass, pot, entry):
    pot.command_type, pot.error = 77, 99
    await setup(hass, entry)
    assert state(hass, "sensor.instant_pot_state") == "unknown"
    assert state(hass, "sensor.instant_pot_error") == "unknown"


async def test_cancel(hass, pot, entry):
    pot.command_type = 3
    await setup(hass, entry)
    assert state(hass, "sensor.instant_pot_state") == "cooking"
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.instant_pot_cancel_cooking"},
        blocking=True,
    )
    assert [c[18] for c in pot.commands] == [0]
    assert state(hass, "sensor.instant_pot_state") == "standby"


async def test_sound(hass, pot, entry):
    await setup(hass, entry)
    for service, expected in (("turn_off", "off"), ("turn_on", "on")):
        await hass.services.async_call(
            "switch", service, {"entity_id": "switch.instant_pot_sound"}, blocking=True
        )
        assert state(hass, "switch.instant_pot_sound") == expected


async def test_start_is_off_by_default(hass, pot, entry):
    await setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await start(hass, entry)
    assert pot.commands == []


async def test_start(hass, pot, entry):
    await setup(hass, entry)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"allow_start": True}
    )
    await start(hass, entry, pressure="low", keep_warm=True)
    [sent] = pot.commands
    assert (sent[14], sent[18], sent[20], sent[33]) == (10, 3, 0, 1)
    assert sent[25:29] == bytes((1, 15, 1, 15))
    assert state(hass, "sensor.instant_pot_state") == "cooking"
    # A second start must not interrupt the first.
    with pytest.raises(ServiceValidationError):
        await start(hass, entry)
    assert len(pot.commands) == 1


async def test_delayed_start(hass, pot, entry):
    hass.config_entries.async_update_entry(entry, options={"allow_start": True})
    await setup(hass, entry)
    await start(hass, entry, delay_time=90)
    assert pot.commands[0][29:31] == bytes((1, 30))
    assert state(hass, "sensor.instant_pot_state") == "delayed_start"


async def test_pot_goes_away_and_comes_back(hass, pot, entry):
    await setup(hass, entry)
    client = entry.runtime_data.pot._client.transport
    port, client.port = client.port, 1
    await entry.runtime_data.async_refresh()
    assert state(hass, "sensor.instant_pot_state") == "unavailable"
    with pytest.raises(HomeAssistantError):
        await CancelButton(entry.runtime_data, CANCEL).async_press()
    client.port = port
    await entry.runtime_data.async_refresh()
    assert state(hass, "sensor.instant_pot_state") == "standby"


async def test_unload_and_diagnostics(hass, pot, entry):
    await setup(hass, entry)
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry))
    assert entry.data["bootstrap_key"] not in text
    assert entry.data["mac"] not in text
    assert "raw_hex" in text
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_bundled_library_is_unmodified():
    bundled = ROOT / "custom_components/instantpot_local/vendor/instantpot_local"
    files = list(bundled.glob("*.py"))
    assert len(files) == 5
    for file in files:
        original = ROOT / "instantpot_local" / file.name
        assert file.read_bytes() == original.read_bytes()
