"""Binary sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import InstantPotConfigEntry
from .entity import InstantPotEntity
from .vendor.instantpot_local.protocol import PotStatus

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PotBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a binary sensor."""

    value: Callable[[PotStatus], bool]


BINARY_SENSORS = (
    PotBinarySensorDescription(
        key="lid",
        translation_key="lid",
        device_class=BinarySensorDeviceClass.OPENING,
        value=lambda s: s.lid_is_open,
    ),
    PotBinarySensorDescription(
        key="burning",
        translation_key="burning",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value=lambda s: s.is_burning,
    ),
    PotBinarySensorDescription(
        key="saute_heating",
        translation_key="saute_heating",
        entity_registry_enabled_default=False,
        value=lambda s: s.is_saute_heating,
    ),
    PotBinarySensorDescription(
        key="yogurt_done",
        translation_key="yogurt_done",
        entity_registry_enabled_default=False,
        value=lambda s: s.is_yogurt_done,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InstantPotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors."""
    async_add_entities(
        PotBinarySensor(entry.runtime_data, item) for item in BINARY_SENSORS
    )


class PotBinarySensor(InstantPotEntity, BinarySensorEntity):
    """An on/off flag from the pot's status."""

    entity_description: PotBinarySensorDescription

    @property
    def is_on(self) -> bool:
        """Return the flag."""
        return self.entity_description.value(self.coordinator.data)
