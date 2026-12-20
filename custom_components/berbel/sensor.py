"""Lift position sensor for berbel hoods."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import BerbelEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([BerbelLiftPosition(hass.data[DOMAIN][entry.entry_id], "lift_position")])


class BerbelLiftPosition(BerbelEntity, SensorEntity):
    """0 % = fully raised, 100 % = lowered (working position)."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:arrow-up-down"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.position if self.coordinator.data else None
