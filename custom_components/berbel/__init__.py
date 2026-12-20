"""The berbel hood integration (BLE, button-code based)."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv

from .const import CONF_AUTO_LOWER, DEFAULT_AUTO_LOWER, DOMAIN
from .coordinator import BerbelCoordinator

PLATFORMS = [Platform.FAN, Platform.LIGHT, Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]

SERVICE_PRESS = "press_button"
PRESS_SCHEMA = vol.Schema({vol.Required("code"): vol.All(vol.Coerce(int), vol.Range(min=1, max=0xFF))})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    address = entry.data[CONF_ADDRESS].upper()
    coordinator = BerbelCoordinator(
        hass,
        address,
        entry.title or "berbel",
        entry.options.get(CONF_AUTO_LOWER, DEFAULT_AUTO_LOWER),
    )
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))

    if not hass.services.has_service(DOMAIN, SERVICE_PRESS):

        async def press(call: ServiceCall) -> None:
            """Press a raw remote button code on every configured hood."""
            for coord in hass.data[DOMAIN].values():
                await coord.async_press(call.data["code"])

        hass.services.async_register(DOMAIN, SERVICE_PRESS, press, schema=PRESS_SCHEMA)
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: BerbelCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.client.disconnect()
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_PRESS)
    return unload_ok
