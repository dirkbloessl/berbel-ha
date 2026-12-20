"""The berbel hood integration (Bluetooth LE, remote key codes)."""

from __future__ import annotations

from types import MappingProxyType

from homeassistant.config_entries import ConfigSubentry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType
import probatio as vol

from .berbel_ble.const import BUTTON_HOLD, KEYS
from .const import (
    ATTR_CODE,
    ATTR_HOLD,
    ATTR_KEY,
    CONF_SCENES_CREATED,
    DOMAIN,
    SERVICE_PRESS_BUTTON,
)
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

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PRESS_SCHEMA = vol.All(
    vol.Schema(
        {
            vol.Required("device_id"): cv.string,
            vol.Exclusive(ATTR_KEY, "key"): vol.In(KEYS),
            vol.Exclusive(ATTR_CODE, "key"): vol.All(vol.Coerce(int), vol.Range(min=1, max=0xFF)),
            vol.Optional(ATTR_HOLD, default=BUTTON_HOLD): vol.All(
                vol.Coerce(float), vol.Range(min=0.1, max=10)
            ),
        }
    ),
    cv.has_at_least_one_key(ATTR_KEY, ATTR_CODE),
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's services."""

    async def press_button(call: ServiceCall) -> None:
        coordinator = _coordinator_for_device(hass, call.data["device_id"])
        code = KEYS[call.data[ATTR_KEY]] if ATTR_KEY in call.data else call.data[ATTR_CODE]
        await coordinator.async_press(code, call.data[ATTR_HOLD])

    hass.services.async_register(DOMAIN, SERVICE_PRESS_BUTTON, press_button, schema=PRESS_SCHEMA)
    return True


def _coordinator_for_device(hass: HomeAssistant, device_id: str) -> BerbelCoordinator:
    device = dr.async_get(hass).async_get(device_id)
    if device is not None:
        for entry_id in device.config_entries:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is not None and entry.domain == DOMAIN and hasattr(entry, "runtime_data"):
                coordinator: BerbelCoordinator = entry.runtime_data
                return coordinator
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="invalid_device",
        translation_placeholders={"device_id": device_id},
    )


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
        await entry.runtime_data.client.disconnect()
    return unload_ok
