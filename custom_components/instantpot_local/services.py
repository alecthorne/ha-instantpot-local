"""The start_cooking action."""

import probatio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .api import PotBusyError, PotError
from .const import CONF_ALLOW_START, DOMAIN
from .coordinator import InstantPotCoordinator
from .vendor.instantpot_local.protocol import Preset

SERVICE_START = "start_cooking"

# A DIY program needs a list of steps, so it cannot be started by name.
PROGRAMS = [preset.name.lower() for preset in Preset if preset is not Preset.DIY]
MINUTES = probatio.All(probatio.Coerce(int), probatio.Range(min=1, max=1440))

START_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Required("program"): probatio.In(PROGRAMS),
        probatio.Required("cook_time"): MINUTES,
        probatio.Optional("pressure", default="high"): probatio.In(["low", "high"]),
        probatio.Optional("adjust", default="normal"): probatio.In(
            ["less", "normal", "more"]
        ),
        probatio.Optional("keep_warm", default=False): cv.boolean,
        probatio.Optional("delay_time"): MINUTES,
    }
)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""

    async def _start(call: ServiceCall) -> None:
        entry = hass.config_entries.async_get_entry(call.data[ATTR_CONFIG_ENTRY_ID])
        if (
            entry is None
            or entry.domain != DOMAIN
            or entry.state is not ConfigEntryState.LOADED
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="not_loaded"
            )
        if not entry.options.get(CONF_ALLOW_START, False):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="start_not_allowed"
            )
        coordinator: InstantPotCoordinator = entry.runtime_data
        try:
            status = await coordinator.pot.async_start(
                call.data["program"],
                cook_time=call.data["cook_time"],
                pressure=call.data["pressure"],
                adjust=call.data["adjust"],
                keep_warm=call.data["keep_warm"],
                delay_time=call.data.get("delay_time"),
            )
        except PotBusyError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="busy"
            ) from err
        except PotError as err:
            # The command may have arrived even though the reply did not.
            await coordinator.async_request_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        coordinator.async_set_updated_data(status)

    hass.services.async_register(DOMAIN, SERVICE_START, _start, START_SCHEMA)
