"""Sensors for berbel hoods: filter saturation and lift position."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BerbelConfigEntry
from .entity import BerbelEntity

# The coordinator serialises all Bluetooth traffic itself.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BerbelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            BerbelFilterSaturation(coordinator, "filter_saturation"),
            BerbelLiftPosition(coordinator, "lift_position"),
        ]
    )


class BerbelFilterSaturation(BerbelEntity, SensorEntity):
    """How full the odour filter is, as the hood reports it (0 % = clean)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.filter_saturation if self.coordinator.data else None


class BerbelLiftPosition(BerbelEntity, SensorEntity):
    """0 % = fully raised, 100 % = lowered (working position)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    # The lift cover carries the same position.
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.position if self.coordinator.data else None
