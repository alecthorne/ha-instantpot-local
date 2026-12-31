"""Shared entity code."""

from homeassistant.const import CONF_MAC
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import InstantPotCoordinator


class InstantPotEntity(CoordinatorEntity[InstantPotCoordinator]):
    """Base entity."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: InstantPotCoordinator, description: EntityDescription
    ) -> None:
        """Attach the entity to the pot's device."""
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        assert entry.unique_id is not None
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            manufacturer="Instant Pot",
            model="Smart WiFi",
            name="Instant Pot",
        )
        if mac := entry.data[CONF_MAC]:
            self._attr_device_info["connections"] = {(CONNECTION_NETWORK_MAC, mac)}
