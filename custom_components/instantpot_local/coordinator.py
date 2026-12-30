"""Polls the pot."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import Pot, PotAuthError, PotError
from .const import DOMAIN, SCAN_INTERVAL
from .vendor.instantpot_local.protocol import PotStatus

_LOGGER = logging.getLogger(__name__)

type InstantPotConfigEntry = ConfigEntry[InstantPotCoordinator]


class InstantPotCoordinator(DataUpdateCoordinator[PotStatus]):
    """Keep the latest status."""

    config_entry: InstantPotConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: InstantPotConfigEntry, pot: Pot
    ) -> None:
        """Set the polling interval."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.pot = pot

    async def _async_update_data(self) -> PotStatus:
        try:
            return await self.pot.async_status()
        except PotAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="key_refused"
            ) from err
        except PotError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
