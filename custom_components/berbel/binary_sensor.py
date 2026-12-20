"""Binary sensors for berbel hoods."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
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
    async_add_entities([BerbelPostrun(coordinator, "postrun"), BerbelMoving(coordinator, "moving")])


class BerbelPostrun(BerbelEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:fan-clock"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.postrun_active if self.coordinator.data else None


class BerbelMoving(BerbelEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.MOVING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.moving if self.coordinator.data else None
