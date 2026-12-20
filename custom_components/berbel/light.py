"""Light entities for berbel hoods: on/off, colour temperature, brightness of the down lights."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .berbel_ble.const import KELVIN_COLD, KELVIN_WARM
from .coordinator import BerbelConfigEntry
from .entity import BerbelEntity
from .scene_model import kelvin_to_raw, raw_to_kelvin


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BerbelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            BerbelLight(coordinator, "light_top", top=True),
            BerbelLight(coordinator, "light_bottom", top=False),
        ]
    )


class BerbelLight(BerbelEntity, LightEntity):
    _attr_color_mode = ColorMode.COLOR_TEMP
    _attr_supported_color_modes = {ColorMode.COLOR_TEMP}
    _attr_min_color_temp_kelvin = KELVIN_WARM
    _attr_max_color_temp_kelvin = KELVIN_COLD

    def __init__(self, coordinator, key: str, top: bool) -> None:
        super().__init__(coordinator, key)
        self._top = top

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        if not data:
            return None
        return data.light_top_on if self._top else data.light_bottom_on

    @property
    def brightness(self) -> int | None:
        data = self.coordinator.data
        if not data:
            return None
        return data.brightness_top if self._top else data.brightness_bottom

    @property
    def color_temp_kelvin(self) -> int | None:
        data = self.coordinator.data
        raw = None if not data else (data.temp_top if self._top else data.temp_bottom)
        return None if raw is None else raw_to_kelvin(raw)

    async def async_turn_on(self, **kwargs: Any) -> None:
        kelvin = kwargs.get(ATTR_COLOR_TEMP_KELVIN)
        if kelvin is None and not self.is_on:
            kelvin = self.coordinator.light_kelvin(self._top)
        if kelvin is not None:
            await self.coordinator.async_set_light_temp(self._top, kelvin_to_raw(kelvin))
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        if brightness is not None and not self._top:
            # Dimming switches the light on first; the ambient light has no dimming.
            await self.coordinator.async_set_down_light_brightness(brightness)
        elif not self.is_on:
            await self.coordinator.async_set_light(self._top, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_light(self._top, False)
