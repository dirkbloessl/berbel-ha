"""The berbel hood integration (Bluetooth LE, remote key codes)."""

from __future__ import annotations

from types import MappingProxyType

from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback

from .const import CONF_SCENES_CREATED
from .coordinator import BerbelConfigEntry, BerbelCoordinator
from .scene_model import DEFAULT_SCENES, SUBENTRY_SCENE

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.COVER,
    Platform.FAN,
    Platform.LIGHT,
    Platform.SCENE,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    """Set up a hood from a config entry."""
    _async_create_default_scenes(hass, entry)
    coordinator = BerbelCoordinator(
        hass,
        entry,
        entry.data[CONF_ADDRESS].upper(),
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


@callback
def _async_create_default_scenes(hass: HomeAssistant, entry: BerbelConfigEntry) -> None:
    """Add the default scenes once; afterwards they belong to the user."""
    if entry.data.get(CONF_SCENES_CREATED):
        return
    for title, data in DEFAULT_SCENES.items():
        hass.config_entries.async_add_subentry(
            entry,
            ConfigSubentry(
                data=MappingProxyType(data),
                subentry_type=SUBENTRY_SCENE,
                title=title,
                unique_id=None,
            ),
        )
    hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_SCENES_CREATED: True})


async def _async_reload(hass: HomeAssistant, entry: BerbelConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    """Unload a config entry and release the Bluetooth connection."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        entry.runtime_data.async_clear_repair()
        await entry.runtime_data.client.disconnect()
    return unload_ok
