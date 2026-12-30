"""Local control of the 2018 Instant Pot Smart WiFi.

Wraps the instantpot-local library by Fabien Carrion
(https://github.com/gkfabs/InstantPot). Licensed under GPL-3.0.
"""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .api import Pot
from .const import CONF_BOOTSTRAP_KEY, CONF_DEVICE_ID, CONF_PROTOCOL, DOMAIN
from .coordinator import InstantPotConfigEntry, InstantPotCoordinator
from .services import async_setup_services

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: InstantPotConfigEntry) -> bool:
    """Set up one pot."""
    pot = Pot(
        hass,
        host=entry.data[CONF_HOST],
        port=entry.data[CONF_PORT],
        device_id=entry.data[CONF_DEVICE_ID],
        protocol=entry.data[CONF_PROTOCOL],
        mac=entry.data[CONF_MAC],
        key=entry.data[CONF_BOOTSTRAP_KEY],
    )
    coordinator = InstantPotCoordinator(hass, entry, pot)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: InstantPotConfigEntry) -> bool:
    """Unload one pot."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
