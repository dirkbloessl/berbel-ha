"""Config flow for berbel hoods."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
import probatio as vol

from .berbel_ble import BerbelClient
from .const import (
    BERBEL_MANUFACTURER_ID,
    CONF_AUTO_LOWER,
    DEFAULT_AUTO_LOWER,
    DOMAIN,
    SUPPORTED_NAME_PREFIXES,
)

_LOGGER = logging.getLogger(__name__)


def is_berbel_hood(info: BluetoothServiceInfoBleak) -> bool:
    """Return True if the advertisement belongs to a berbel hood."""
    if BERBEL_MANUFACTURER_ID in info.manufacturer_data:
        return True
    name = (info.name or "").upper()
    return name.startswith(SUPPORTED_NAME_PREFIXES)


def _title(info: BluetoothServiceInfoBleak) -> str:
    return info.name or "berbel hood"


async def _test_connection(info: BluetoothServiceInfoBleak) -> None:
    """Connect once and read the status frame; raises on failure."""
    client = BerbelClient(_title(info))
    try:
        async with client.lock:
            await client.read_state(info.device)
    finally:
        await client.disconnect()


class BerbelConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a berbel hood found over Bluetooth."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovery: BluetoothServiceInfoBleak | None = None
        self._candidates: dict[str, BluetoothServiceInfoBleak] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a hood discovered by the Bluetooth integration."""
        await self.async_set_unique_id(format_mac(discovery_info.address))
        self._abort_if_unique_id_configured()
        if not is_berbel_hood(discovery_info):
            return self.async_abort(reason="not_supported")
        self._discovery = discovery_info
        self.context["title_placeholders"] = {"name": _title(discovery_info)}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a discovered hood and test the connection."""
        assert self._discovery is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            if await self._connects(self._discovery):
                return self._create_entry(self._discovery)
            errors["base"] = "cannot_connect"
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={"name": _title(self._discovery)},
            errors=errors,
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick one of the hoods currently in range."""
        errors: dict[str, str] = {}
        if user_input is not None:
            info = self._candidates[user_input[CONF_ADDRESS]]
            await self.async_set_unique_id(format_mac(info.address), raise_on_progress=False)
            self._abort_if_unique_id_configured()
            if await self._connects(info):
                return self._create_entry(info)
            errors["base"] = "cannot_connect"

        configured = self._async_current_ids(include_ignore=False)
        self._candidates = {
            info.address: info
            for info in async_discovered_service_info(self.hass, connectable=True)
            if is_berbel_hood(info) and format_mac(info.address) not in configured
        }
        if not self._candidates:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=self._pick_schema(),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Point an existing entry at another hood, e.g. after replacing it."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            info = self._candidates[user_input[CONF_ADDRESS]]
            await self.async_set_unique_id(format_mac(info.address), raise_on_progress=False)
            if format_mac(info.address) != entry.unique_id:
                self._abort_if_unique_id_configured()
            if await self._connects(info):
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=format_mac(info.address),
                    data_updates={CONF_ADDRESS: info.address, CONF_NAME: _title(info)},
                )
            errors["base"] = "cannot_connect"

        self._candidates = {
            info.address: info
            for info in async_discovered_service_info(self.hass, connectable=True)
            if is_berbel_hood(info)
        }
        if not self._candidates:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self._pick_schema(entry.data.get(CONF_ADDRESS)),
            errors=errors,
        )

    def _pick_schema(self, default: str | None = None) -> vol.Schema:
        choices = {
            address: f"{_title(info)} ({address})" for address, info in self._candidates.items()
        }
        key = (
            vol.Required(CONF_ADDRESS, default=default)
            if default in choices
            else vol.Required(CONF_ADDRESS)
        )
        return vol.Schema({key: vol.In(choices)})

    async def _connects(self, info: BluetoothServiceInfoBleak) -> bool:
        try:
            await _test_connection(info)
        except Exception as err:
            _LOGGER.debug("Connection test failed: %s", err)
            return False
        return True

    def _create_entry(self, info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        return self.async_create_entry(
            title=_title(info),
            data={CONF_ADDRESS: info.address, CONF_NAME: _title(info)},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> BerbelOptionsFlow:
        return BerbelOptionsFlow()


class BerbelOptionsFlow(OptionsFlow):
    """Options: lower the hood automatically before starting the fan."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_AUTO_LOWER, DEFAULT_AUTO_LOWER)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required(CONF_AUTO_LOWER, default=current): bool}),
        )
