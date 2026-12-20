"""Fan entity for berbel hoods."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.percentage import percentage_to_ranged_value, ranged_value_to_percentage

from .coordinator import BerbelConfigEntry
from .entity import BerbelEntity

PRESET_AFTER_RUN = "after_run"
SPEED_RANGE = (1, 4)  # 1, 2, 3, power


# The coordinator serialises all Bluetooth traffic itself.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BerbelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([BerbelFan(entry.runtime_data, "fan")])


class BerbelFan(BerbelEntity, FanEntity):
    _attr_speed_count = 4
    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
        | FanEntityFeature.PRESET_MODE
    )
    _attr_preset_modes = [PRESET_AFTER_RUN]

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.fan_level > 0 if self.coordinator.data else None

    @property
    def percentage(self) -> int | None:
        if not self.coordinator.data:
            return None
        level = self.coordinator.data.fan_level
        return ranged_value_to_percentage(SPEED_RANGE, level) if level else 0

    @property
    def preset_mode(self) -> str | None:
        data = self.coordinator.data
        return PRESET_AFTER_RUN if data and data.postrun_active else None

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self.coordinator.async_start_after_run()

    async def async_set_percentage(self, percentage: int) -> None:
        level = (
            0
            if percentage == 0
            else max(1, round(percentage_to_ranged_value(SPEED_RANGE, percentage)))
        )
        await self.coordinator.async_set_fan_level(level)

    async def async_turn_on(
        self, percentage: int | None = None, preset_mode: str | None = None, **kwargs: Any
    ) -> None:
        if preset_mode == PRESET_AFTER_RUN:
            await self.coordinator.async_start_after_run()
        elif percentage is None:
            await self.coordinator.async_set_fan_level(self.coordinator.fan_start_level)
        else:
            await self.async_set_percentage(percentage)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_fan_level(0)
