"""The hood lift as a cover: open = raised, closed = lowered (working position)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import CoverEntity, CoverEntityFeature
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
    async_add_entities([BerbelLift(entry.runtime_data, "lift")])


class BerbelLift(BerbelEntity, CoverEntity):
    """Each key press runs the lift to its end position; there is no known stop key."""

    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE

    @property
    def current_cover_position(self) -> int | None:
        data = self.coordinator.data
        if data is None or data.position is None:
            return None
        return 100 - data.position

    @property
    def is_closed(self) -> bool | None:
        return self.coordinator.data.lowered if self.coordinator.data else None

    @property
    def is_opening(self) -> bool | None:
        return self.coordinator.data.moving_up if self.coordinator.data else None

    @property
    def is_closing(self) -> bool | None:
        return self.coordinator.data.moving_down if self.coordinator.data else None

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self.coordinator.async_raise()

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self.coordinator.async_lower()
