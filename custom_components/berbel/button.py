"""Buttons for the hood lift."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .berbel_ble.const import BTN_LOWER, BTN_RAISE
from .coordinator import BerbelConfigEntry
from .entity import BerbelEntity

# key, button code, icon. Each lift key runs to the end position by itself.
BUTTONS = [
    ("raise", BTN_RAISE, "mdi:arrow-up-bold"),
    ("lower", BTN_LOWER, "mdi:arrow-down-bold"),
]


# The coordinator serialises all Bluetooth traffic itself.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BerbelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(BerbelButton(coordinator, key, code, icon) for key, code, icon in BUTTONS)


class BerbelButton(BerbelEntity, ButtonEntity):
    # Superseded by the lift cover; kept for automations that press the keys.
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, key: str, code: int, icon: str) -> None:
        super().__init__(coordinator, key)
        self._code = code
        self._attr_icon = icon

    async def async_press(self) -> None:
        await self.coordinator.async_press(self._code)
