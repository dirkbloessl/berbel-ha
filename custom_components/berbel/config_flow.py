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
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
import probatio as vol

from .berbel_ble import BerbelClient
from .berbel_ble.const import KELVIN_COLD, KELVIN_WARM
from .const import (
    BERBEL_MANUFACTURER_ID,
    CONF_AUTO_LOWER,
    CONF_COOK_LIGHT_KELVIN,
    CONF_EFFECT_LIGHT_KELVIN,
    CONF_FAN_START_LEVEL,
    CONF_KEEP_CONNECTED,
    DEFAULT_AUTO_LOWER,
    DEFAULT_FAN_START_LEVEL,
    DEFAULT_KEEP_CONNECTED,
    DEFAULT_LIGHT_KELVIN,
    DOMAIN,
    SUPPORTED_NAME_PREFIXES,
)
from .scene_model import (
    CONF_AMBIENT_LIGHT,
    CONF_AMBIENT_LIGHT_KELVIN,
    CONF_DOWN_LIGHT,
    CONF_DOWN_LIGHT_KELVIN,
    CONF_FAN,
    CONF_LIFT,
    FAN_OPTIONS,
    KEEP,
    LIFT_OPTIONS,
    LIGHT_OPTIONS,
    SUBENTRY_SCENE,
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

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_SCENE: SceneSubentryFlow}


class BerbelOptionsFlow(OptionsFlow):
    """Defaults for switching on, automatic lowering, and the live connection."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            data = {**user_input}
            data[CONF_FAN_START_LEVEL] = int(data[CONF_FAN_START_LEVEL])
            return self.async_create_entry(data=data)
        options = self.config_entry.options
        kelvin = NumberSelector(
            NumberSelectorConfig(
                min=KELVIN_WARM,
                max=KELVIN_COLD,
                step=100,
                unit_of_measurement="K",
                mode=NumberSelectorMode.SLIDER,
            )
        )
        level = SelectSelector(
            SelectSelectorConfig(
                options=[str(level) for level in range(1, 5)],
                translation_key=CONF_FAN_START_LEVEL,
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_FAN_START_LEVEL,
                    default=str(options.get(CONF_FAN_START_LEVEL, DEFAULT_FAN_START_LEVEL)),
                ): level,
                vol.Required(
                    CONF_COOK_LIGHT_KELVIN,
                    default=options.get(CONF_COOK_LIGHT_KELVIN, DEFAULT_LIGHT_KELVIN),
                ): kelvin,
                vol.Required(
                    CONF_EFFECT_LIGHT_KELVIN,
                    default=options.get(CONF_EFFECT_LIGHT_KELVIN, DEFAULT_LIGHT_KELVIN),
                ): kelvin,
                vol.Required(
                    CONF_AUTO_LOWER, default=options.get(CONF_AUTO_LOWER, DEFAULT_AUTO_LOWER)
                ): bool,
                vol.Required(
                    CONF_KEEP_CONNECTED,
                    default=options.get(CONF_KEEP_CONNECTED, DEFAULT_KEEP_CONNECTED),
                ): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)


def _kelvin_selector() -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=KELVIN_WARM,
            max=KELVIN_COLD,
            step=100,
            unit_of_measurement="K",
            mode=NumberSelectorMode.SLIDER,
        )
    )


def _choice(options: list[str], key: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, translation_key=key, mode=SelectSelectorMode.DROPDOWN)
    )


SCENE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): TextSelector(),
        vol.Required(CONF_LIFT, default=KEEP): _choice(LIFT_OPTIONS, CONF_LIFT),
        vol.Required(CONF_FAN, default=KEEP): _choice(FAN_OPTIONS, CONF_FAN),
        vol.Required(CONF_DOWN_LIGHT, default=KEEP): _choice(LIGHT_OPTIONS, "light_mode"),
        vol.Required(CONF_DOWN_LIGHT_KELVIN, default=DEFAULT_LIGHT_KELVIN): _kelvin_selector(),
        vol.Required(CONF_AMBIENT_LIGHT, default=KEEP): _choice(LIGHT_OPTIONS, "light_mode"),
        vol.Required(CONF_AMBIENT_LIGHT_KELVIN, default=DEFAULT_LIGHT_KELVIN): _kelvin_selector(),
    }
)


def _split(user_input: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    data = dict(user_input)
    title = str(data.pop(CONF_NAME)).strip()
    for key in (CONF_DOWN_LIGHT_KELVIN, CONF_AMBIENT_LIGHT_KELVIN):
        data[key] = int(data[key])
    return title, data


class SceneSubentryFlow(ConfigSubentryFlow):
    """Add or edit a hood scene."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        if user_input is not None:
            title, data = _split(user_input)
            return self.async_create_entry(title=title, data=data)
        return self.async_show_form(step_id="user", data_schema=SCENE_SCHEMA)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            title, data = _split(user_input)
            return self.async_update_and_abort(self._get_entry(), subentry, title=title, data=data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                SCENE_SCHEMA, {**subentry.data, CONF_NAME: subentry.title}
            ),
        )
