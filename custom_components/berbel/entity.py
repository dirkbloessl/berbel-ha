"""Base entity for the berbel integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import BerbelCoordinator


class BerbelEntity(CoordinatorEntity[BerbelCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: BerbelCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            manufacturer=MANUFACTURER,
            model=coordinator.device_type or "Skyline Edge",
            name="berbel hood",
        )
