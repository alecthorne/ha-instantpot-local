"""Diagnostics download."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant

from .const import CONF_BOOTSTRAP_KEY, CONF_DEVICE_ID
from .coordinator import InstantPotConfigEntry

TO_REDACT = {CONF_BOOTSTRAP_KEY, CONF_DEVICE_ID, CONF_HOST, CONF_MAC}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: InstantPotConfigEntry
) -> dict[str, Any]:
    """Return the decoded status and settings, without the key or addresses."""
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "status": entry.runtime_data.data.as_dict(),
    }
