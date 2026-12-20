"""Binary sensors for berbel hoods."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import BerbelEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([BerbelPostrun(coordinator, "postrun"), BerbelMoving(coordinator, "moving")])


class BerbelPostrun(BerbelEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:fan-clock"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.postrun_active if self.coordinator.data else None


class BerbelMoving(BerbelEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.MOVING

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.moving if self.coordinator.data else None
