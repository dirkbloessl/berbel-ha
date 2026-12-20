"""Hood scenes as Home Assistant scene entities."""

from __future__ import annotations

from typing import Any

from homeassistant.components.scene import Scene
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BerbelConfigEntry, BerbelCoordinator
from .entity import BerbelEntity
from .scene_model import SUBENTRY_SCENE, HoodScene

# The coordinator serialises all Bluetooth traffic itself.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BerbelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    scenes = {
        subentry.subentry_id: BerbelScene(coordinator, subentry)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_SCENE
    }
    # Scenes share the hood's device, so they are not attached to their
    # sub-entry; remove entities whose scene was deleted ourselves.
    registry = er.async_get(hass)
    wanted = {scene.unique_id for scene in scenes.values()}
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (
            reg_entry.domain == "scene"
            and reg_entry.unique_id.startswith(f"{coordinator.address}_scene_")
            and reg_entry.unique_id not in wanted
        ):
            registry.async_remove(reg_entry.entity_id)
    async_add_entities(scenes.values())


class BerbelScene(BerbelEntity, Scene):
    """Applies lift, fan and light settings in one go."""

    _attr_icon = "mdi:stove"

    def __init__(self, coordinator: BerbelCoordinator, subentry: ConfigSubentry) -> None:
        super().__init__(coordinator, f"scene_{subentry.subentry_id}")
        self._attr_translation_key = None
        self._attr_name = subentry.title
        self._scene = HoodScene.from_data(subentry.data)

    async def async_activate(self, **kwargs: Any) -> None:
        await self.coordinator.async_apply_scene(self._scene)
