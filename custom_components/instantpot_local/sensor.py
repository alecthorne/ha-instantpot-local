"""Sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import InstantPotConfigEntry
from .entity import InstantPotEntity
from .vendor.instantpot_local.protocol import ERRORS, PotStatus, Preset

PARALLEL_UPDATES = 0

STATES = {
    "standby": "standby",
    "preparing": "preparing",
    "delayed_execute": "delayed_start",
    "execute": "cooking",
    "pressure": "pressure",
    "half_change": "half_change",
    "keep_warm": "keep_warm",
}


def _state(status: PotStatus) -> str | None:
    # The original app treats "execute" with the keep-warm preset as keep warm.
    if status.command_type == "execute" and status.preset == "keep_warm":
        return "keep_warm"
    return STATES.get(status.command_type)


@dataclass(frozen=True, kw_only=True)
class PotSensorDescription(SensorEntityDescription):
    """Describes a sensor."""

    value: Callable[[PotStatus], str | int | None]


def _minutes(
    key: str, value: Callable[[PotStatus], int], enabled: bool = True
) -> PotSensorDescription:
    return PotSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        entity_registry_enabled_default=enabled,
        value=value,
    )


SENSORS = (
    PotSensorDescription(
        key="state",
        translation_key="state",
        device_class=SensorDeviceClass.ENUM,
        options=list(STATES.values()),
        value=_state,
    ),
    PotSensorDescription(
        key="program",
        translation_key="program",
        device_class=SensorDeviceClass.ENUM,
        options=[preset.name.lower() for preset in Preset],
        value=lambda s: s.preset,
    ),
    _minutes("cook_time", lambda s: s.cook_time),
    _minutes("pressure_time", lambda s: s.pressure_time),
    _minutes("warm_time", lambda s: s.warm_time),
    _minutes("delay_time", lambda s: s.delay_time, enabled=False),
    PotSensorDescription(
        key="error",
        translation_key="error",
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=list(ERRORS.values()),
        value=lambda s: s.error_code,
    ),
    # The unit of the raw temperature bytes is not known, so none is claimed.
    PotSensorDescription(
        key="above_temp",
        translation_key="above_temp",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda s: s.above_temp,
    ),
    PotSensorDescription(
        key="below_temp",
        translation_key="below_temp",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda s: s.below_temp,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InstantPotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(PotSensor(entry.runtime_data, item) for item in SENSORS)


class PotSensor(InstantPotEntity, SensorEntity):
    """A value from the pot's status."""

    entity_description: PotSensorDescription

    @property
    def native_value(self) -> str | int | None:
        """Return the value, or unknown for a code the library cannot name."""
        value = self.entity_description.value(self.coordinator.data)
        options = self.entity_description.options
        if options is not None and value not in options:
            return None
        return value
