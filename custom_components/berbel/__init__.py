"""The berbel hood integration (Bluetooth LE, remote key codes)."""

from __future__ import annotations

from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType
import probatio as vol

from .const import ATTR_CODE, CONF_AUTO_LOWER, DEFAULT_AUTO_LOWER, DOMAIN, SERVICE_PRESS_BUTTON
from .coordinator import BerbelConfigEntry, BerbelCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.COVER,
    Platform.FAN,
    Platform.LIGHT,
    Platform.SENSOR,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PRESS_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): cv.string,
        vol.Required(ATTR_CODE): vol.All(vol.Coerce(int), vol.Range(min=1, max=0xFF)),
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's services."""

    async def press_button(call: ServiceCall) -> None:
        coordinator = _coordinator_for_device(hass, call.data["device_id"])
        await coordinator.async_press(call.data[ATTR_CODE])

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
    coordinator = BerbelCoordinator(
        hass,
        entry,
        entry.data[CONF_ADDRESS].upper(),
        entry.options.get(CONF_AUTO_LOWER, DEFAULT_AUTO_LOWER),
    )
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: BerbelConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: BerbelConfigEntry) -> bool:
    """Unload a config entry and release the Bluetooth connection."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.client.disconnect()
    return unload_ok
