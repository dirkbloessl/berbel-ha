"""Data update coordinator for the berbel integration."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import time

from bleak.backends.device import BLEDevice
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .berbel_ble import BerbelClient, BerbelState
from .berbel_ble.const import (
    BTN_COOK_LIGHT,
    BTN_EFFECT_LIGHT,
    BTN_LOWER,
    BTN_POSTRUN,
    BTN_RAISE,
    FAN_LEVEL_BUTTONS,
    SETTINGS_COOK_TEMP,
    SETTINGS_EFFECT_TEMP,
    TEMP_MAX,
)
from .const import (
    CONF_AUTO_LOWER,
    CONF_COOK_LIGHT_KELVIN,
    CONF_EFFECT_LIGHT_KELVIN,
    CONF_FAN_START_LEVEL,
    DEFAULT_AUTO_LOWER,
    DEFAULT_FAN_START_LEVEL,
    DEFAULT_LIGHT_KELVIN,
    DOMAIN,
    FAN_RETRY_INTERVAL,
    FAN_START_TIMEOUT,
    LOWER_TIMEOUT,
    STATE_SETTLE,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type BerbelConfigEntry = ConfigEntry[BerbelCoordinator]


class BerbelCoordinator(DataUpdateCoordinator[BerbelState]):
    """Polls the hood and serialises all commands on one BLE connection."""

    config_entry: BerbelConfigEntry

    def __init__(self, hass: HomeAssistant, entry: BerbelConfigEntry, address: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{address}",
            update_interval=timedelta(seconds=UPDATE_INTERVAL),
        )
        self.address = address
        self.device_type: str | None = None
        self.client = BerbelClient(entry.title or DOMAIN)
        self._failures = 0

    @property
    def auto_lower(self) -> bool:
        return bool(self.config_entry.options.get(CONF_AUTO_LOWER, DEFAULT_AUTO_LOWER))

    @property
    def fan_start_level(self) -> int:
        return int(self.config_entry.options.get(CONF_FAN_START_LEVEL, DEFAULT_FAN_START_LEVEL))

    def light_kelvin(self, top: bool) -> int:
        key = CONF_EFFECT_LIGHT_KELVIN if top else CONF_COOK_LIGHT_KELVIN
        return int(self.config_entry.options.get(key, DEFAULT_LIGHT_KELVIN))

    def _ble_device(self) -> BLEDevice:
        device = bluetooth.async_ble_device_from_address(self.hass, self.address, connectable=True)
        if device is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="not_reachable",
                translation_placeholders={"address": self.address},
            )
        return device

    async def _async_update_data(self) -> BerbelState:
        try:
            async with self.client.lock:
                ble = self._ble_device()
                if self.device_type is None:
                    try:
                        self.device_type = await self.client.read_device_type(ble)
                        _LOGGER.debug("Hood model: %s", self.device_type)
                    except Exception as err:
                        _LOGGER.debug("Could not read device type: %s", err)
                        self.device_type = ""
                state = await self.client.read_state(ble)
        except Exception as err:
            self._failures += 1
            if self.data is not None and self._failures < 3:
                _LOGGER.debug("Update failed (%d), keeping last state: %s", self._failures, err)
                return self.data
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self._failures = 0
        return state

    async def _press_and_read(self, code: int) -> BerbelState:
        ble = self._ble_device()
        await self.client.press(ble, code)
        await asyncio.sleep(STATE_SETTLE)
        return await self.client.read_state(ble)

    async def _command(self, func) -> None:
        try:
            async with self.client.lock:
                state = await func()
        except HomeAssistantError:
            raise
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        if state is not None:
            self.async_set_updated_data(state)

    # ---- fan -------------------------------------------------------------

    async def async_set_fan_level(self, level: int) -> None:
        """Set 0 (off) .. 4 (power). Lowers the hood first when starting from off."""
        if not 0 <= level <= 4:
            raise ValueError("fan level must be 0-4")

        async def run() -> BerbelState:
            ble = self._ble_device()
            current = await self.client.read_state(ble)
            if level == current.fan_level and not (level and current.postrun_active):
                return current
            if level == 0:
                # First press of 0x0C drops to level 1 with postrun, the second
                # stops the fan. Press until the hood reports it off.
                state = current
                for _ in range(3):
                    state = await self._press_and_read(BTN_POSTRUN)
                    if state.fan_level == 0:
                        break
                return state

            code = FAN_LEVEL_BUTTONS[level]
            if current.fan_level == 0 and self.auto_lower and current.lowered is not True:
                # The hood acknowledges but ignores fan keys while raised.
                _LOGGER.info("Lowering hood before starting the fan")
                if not current.moving:
                    await self.client.press(ble, BTN_LOWER)
                await self._wait_lowered(ble)

            state = await self._press_and_read(code)
            deadline = time.monotonic() + FAN_START_TIMEOUT
            while state.fan_level != level and time.monotonic() < deadline:
                await asyncio.sleep(FAN_RETRY_INTERVAL)
                state = await self.client.read_state(ble)
                if state.fan_level == level or state.moving:
                    continue
                state = await self._press_and_read(code)
            if state.fan_level != level:
                _LOGGER.warning("Fan reports level %d, wanted %d", state.fan_level, level)
            return state

        await self._command(run)

    async def _wait_lowered(self, ble) -> BerbelState:
        deadline = time.monotonic() + LOWER_TIMEOUT
        while True:
            await asyncio.sleep(FAN_RETRY_INTERVAL)
            state = await self.client.read_state(ble)
            if (state.lowered or state.lowered is None) and not state.moving:
                return state
            if time.monotonic() > deadline:
                _LOGGER.warning("Hood not reported lowered after %.0fs", LOWER_TIMEOUT)
                return state

    # ---- lights ----------------------------------------------------------

    async def async_set_light(self, top: bool, on: bool) -> None:
        """Toggle the effect (top) or cooktop (bottom) light if it differs."""

        async def run() -> BerbelState:
            current = await self.client.read_state(self._ble_device())
            if (current.light_top_on if top else current.light_bottom_on) == on:
                return current
            return await self._press_and_read(BTN_EFFECT_LIGHT if top else BTN_COOK_LIGHT)

        await self._command(run)

    async def async_set_light_temp(self, top: bool, value: int) -> None:
        """Set colour temperature 0 (cold) .. 250 (warm) via f006f007."""
        value = max(0, min(TEMP_MAX, value))

        async def run() -> BerbelState:
            ble = self._ble_device()
            await self.client.write_setting(
                ble, SETTINGS_EFFECT_TEMP if top else SETTINGS_COOK_TEMP, value
            )
            await asyncio.sleep(0.3)
            return await self.client.read_state(ble)

        await self._command(run)

    # ---- raw buttons -----------------------------------------------------

    async def async_start_after_run(self) -> None:
        """Switch a running fan to after-run (one press of the level-0 key)."""

        async def run() -> BerbelState:
            current = await self.client.read_state(self._ble_device())
            if current.postrun_active:
                return current
            if current.fan_level == 0:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="after_run_fan_off"
                )
            return await self._press_and_read(BTN_POSTRUN)

        await self._command(run)

    async def async_press(self, code: int) -> None:
        await self._command(lambda: self._press_and_read(code))

    async def async_raise(self) -> None:
        await self.async_press(BTN_RAISE)

    async def async_lower(self) -> None:
        await self.async_press(BTN_LOWER)

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        await self.client.disconnect()
