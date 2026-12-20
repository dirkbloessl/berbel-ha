"""Buttons for the hood lift."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .berbel_ble.const import BTN_LOWER, BTN_RAISE
from .const import DOMAIN
from .entity import BerbelEntity

# key, button code, icon. Each lift key runs to the end position by itself.
BUTTONS = [
    ("raise", BTN_RAISE, "mdi:arrow-up-bold"),
    ("lower", BTN_LOWER, "mdi:arrow-down-bold"),
]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(BerbelButton(coordinator, key, code, icon) for key, code, icon in BUTTONS)


class BerbelButton(BerbelEntity, ButtonEntity):
    def __init__(self, coordinator, key: str, code: int, icon: str) -> None:
        super().__init__(coordinator, key)
        self._code = code
        self._attr_icon = icon

    async def async_press(self) -> None:
        await self.coordinator.async_press(self._code)
