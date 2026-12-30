"""The keypad sound switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import PotError
from .const import DOMAIN
from .coordinator import InstantPotConfigEntry
from .entity import InstantPotEntity

PARALLEL_UPDATES = 0

SOUND = SwitchEntityDescription(
    key="sound", translation_key="sound", entity_category=EntityCategory.CONFIG
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InstantPotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switch."""
    async_add_entities([SoundSwitch(entry.runtime_data, SOUND)])


class SoundSwitch(InstantPotEntity, SwitchEntity):
    """Turns the pot's beeps on or off."""

    @property
    def is_on(self) -> bool:
        """Return whether sound is on."""
        return not self.coordinator.data.is_muted

    async def _set(self, enabled: bool) -> None:
        try:
            await self.coordinator.pot.async_set_sound(enabled)
        except PotError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.coordinator.async_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn sound on."""
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn sound off."""
        await self._set(False)
