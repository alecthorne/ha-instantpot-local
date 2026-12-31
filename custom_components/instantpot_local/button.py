"""The cancel button."""

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import PotError
from .const import DOMAIN
from .coordinator import InstantPotConfigEntry
from .entity import InstantPotEntity

PARALLEL_UPDATES = 1

CANCEL = ButtonEntityDescription(key="cancel", translation_key="cancel")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InstantPotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the button."""
    async_add_entities([CancelButton(entry.runtime_data, CANCEL)])


class CancelButton(InstantPotEntity, ButtonEntity):
    """Stops cooking."""

    async def async_press(self) -> None:
        """Send the stop command."""
        try:
            status = await self.coordinator.pot.async_cancel()
        except PotError as err:
            # The command may have arrived even though the reply did not.
            await self.coordinator.async_request_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self.coordinator.async_set_updated_data(status)
