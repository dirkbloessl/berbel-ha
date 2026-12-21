"""Data update coordinator for the berbel integration."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
import time

from bleak.backends.device import BLEDevice
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothCallbackMatcher,
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .berbel_ble import BerbelClient, BerbelState
from .berbel_ble.const import (
    BTN_COOK_LIGHT,
    BTN_EFFECT_LIGHT,
    BTN_LOWER,
    BTN_POSTRUN,
    BTN_RAISE,
    DIM_ATTEMPTS,
    DIM_FLOOR,
    DIM_MIN_HOLD,
    DIM_RATE,
    DIM_START,
    DIM_TOLERANCE,
    FAN_LEVEL_BUTTONS,
    SETTINGS_COOK_TEMP,
    SETTINGS_EFFECT_TEMP,
    TEMP_MAX,
)
from .const import (
    ACTIVE_AFTER_COMMAND,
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
    FAN_RETRY_INTERVAL,
    FAN_START_TIMEOUT,
    LOWER_TIMEOUT,
    MAX_POLL_FAILURES,
    NOT_ADVERTISING_REPAIR_DELAY,
    POLL_RELEASE,
    RECONNECT_DELAY,
    STATE_SETTLE,
    UPDATE_INTERVAL_ACTIVE,
    UPDATE_INTERVAL_IDLE,
)
from .scene_model import HoodScene

_LOGGER = logging.getLogger(__name__)

type BerbelConfigEntry = ConfigEntry[BerbelCoordinator]


def _frames(state: BerbelState) -> tuple[str, str, str]:
    return state.raw_status, state.raw_state, state.raw_settings


def _next_dim_direction(before: int, after: int | None) -> bool | None:
    """Direction of the next long press, from what the last one did."""
    if not after:
        return None
    if after != before:
        return after < before  # it alternates
    if before >= 255 - DIM_TOLERANCE:
        return False  # was already at the top: it went up
    if before <= DIM_FLOOR + DIM_TOLERANCE:
        return True  # was already at the bottom: it went down
    return None


class BerbelCoordinator(DataUpdateCoordinator[BerbelState]):
    """Polls the hood and serialises all commands on one BLE connection."""

    config_entry: BerbelConfigEntry

    def __init__(self, hass: HomeAssistant, entry: BerbelConfigEntry, address: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{address}",
            update_interval=timedelta(seconds=UPDATE_INTERVAL_IDLE),
        )
        self.address = address
        self.device_type: str | None = None
        self.client = BerbelClient(entry.title or DOMAIN)
        self.client.on_state = self._async_hood_state
        self.client.on_disconnect = self._async_connection_lost
        self.client.keep_connected = self.keep_connected
        self._reconnect_timer: CALLBACK_TYPE | None = None
        # Direction of the next long press on each light key (top: ambient), once known.
        self._dim_up_next: dict[bool, bool | None] = {True: None, False: None}
        self._failures = 0
        self._active_until = 0.0
        self._repair_timer: CALLBACK_TYPE | None = None
        self.hood_present = True

    @callback
    def async_start(self) -> None:
        """Track whether the hood is advertising; called once after setup."""
        entry = self.config_entry
        entry.async_on_unload(
            bluetooth.async_track_unavailable(
                self.hass, self._async_unavailable, self.address, connectable=True
            )
        )
        entry.async_on_unload(
            bluetooth.async_register_callback(
                self.hass,
                self._async_advertisement,
                BluetoothCallbackMatcher(address=self.address, connectable=True),
                BluetoothScanningMode.PASSIVE,
            )
        )

    @property
    def _issue_id(self) -> str:
        return f"not_advertising_{self.config_entry.entry_id}"

    @callback
    def _async_unavailable(self, _info: BluetoothServiceInfoBleak) -> None:
        if self.hood_present:
            _LOGGER.info("berbel hood is not advertising any more, marking it unavailable")
            self.hood_present = False
            self.async_update_listeners()
            # The hood can stop advertising for good until its Bluetooth button
            # is pressed; tell the user if it stays away.
            self._cancel_repair_timer()
            self._repair_timer = async_call_later(
                self.hass, NOT_ADVERTISING_REPAIR_DELAY, self._async_create_repair
            )

    @callback
    def _async_create_repair(self, _now: object) -> None:
        self._repair_timer = None
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="not_advertising",
            translation_placeholders={"name": self.config_entry.title},
        )

    @callback
    def _cancel_repair_timer(self) -> None:
        if self._repair_timer is not None:
            self._repair_timer()
            self._repair_timer = None

    @callback
    def async_clear_repair(self) -> None:
        self._cancel_repair_timer()
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)

    @callback
    def _async_advertisement(
        self, _info: BluetoothServiceInfoBleak, _change: BluetoothChange
    ) -> None:
        if not self.hood_present:
            _LOGGER.info("berbel hood is advertising again")
            self.hood_present = True
            self.async_clear_repair()
            self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _async_hood_state(self, state: BerbelState) -> None:
        """The hood indicated a change (panel, remote, app or our own command)."""
        if self.data is not None and _frames(self.data) == _frames(state):
            return  # the hood repeats unchanged frames every few seconds
        _LOGGER.debug("Hood reported %s", state)
        self._adapt_interval(state)
        self.async_set_updated_data(state)

    @callback
    def _async_connection_lost(self) -> None:
        if not self.keep_connected or self._reconnect_timer is not None:
            return
        self._reconnect_timer = async_call_later(self.hass, RECONNECT_DELAY, self._async_reconnect)

    @callback
    def _async_reconnect(self, _now: object) -> None:
        self._reconnect_timer = None
        if self.hood_present:
            self.hass.async_create_task(self.async_request_refresh())

    @property
    def keep_connected(self) -> bool:
        return bool(self.config_entry.options.get(CONF_KEEP_CONNECTED, DEFAULT_KEEP_CONNECTED))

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

    def _adapt_interval(self, state: BerbelState) -> None:
        """Poll faster while something is happening, slowly when idle."""
        active = (
            bool(state.fan_level)
            or state.postrun_active
            or state.moving
            or time.monotonic() < self._active_until
        )
        seconds = UPDATE_INTERVAL_ACTIVE if active else UPDATE_INTERVAL_IDLE
        if self.update_interval != timedelta(seconds=seconds):
            _LOGGER.debug("Polling every %d s", seconds)
            self.update_interval = timedelta(seconds=seconds)

    async def _async_update_data(self) -> BerbelState:
        try:
            if not self.hood_present:
                # Not advertising: don't try to connect, wait for the next advertisement.
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="not_reachable",
                    translation_placeholders={"address": self.address},
                )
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
                if time.monotonic() >= self._active_until:
                    # Plain poll: free the hood for the berbel app right away.
                    self.client.release_after(POLL_RELEASE)
        except Exception as err:
            self._failures += 1
            if self.data is not None and self.hood_present and self._failures < MAX_POLL_FAILURES:
                _LOGGER.debug("Update failed (%d), keeping last state: %s", self._failures, err)
                return self.data
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        self._failures = 0
        self._adapt_interval(state)
        return state

    async def _press_and_read(self, code: int, hold: float | None = None) -> BerbelState:
        ble = self._ble_device()
        if hold is None:
            await self.client.press(ble, code)
        else:
            await self.client.press(ble, code, hold)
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
        self._active_until = time.monotonic() + ACTIVE_AFTER_COMMAND
        if state is not None:
            self._adapt_interval(state)
            self.async_set_updated_data(state)

    # ---- primitives (caller holds the client lock) -----------------------

    async def _fan_level(self, level: int) -> BerbelState:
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
            _LOGGER.debug("Lowering hood before starting the fan")
            await self._lift(lower=True, current=current)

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

    async def _lift(self, lower: bool, current: BerbelState | None = None) -> BerbelState:
        """Drive the lift to an end position and wait until it stops there."""
        ble = self._ble_device()
        if current is None:
            current = await self.client.read_state(ble)
        at_target = current.lowered if lower else current.position == 0
        if at_target and not current.moving:
            return current
        moving_right_way = current.moving_down if lower else current.moving_up
        if not moving_right_way:
            await self.client.press(ble, BTN_LOWER if lower else BTN_RAISE)
        deadline = time.monotonic() + LOWER_TIMEOUT
        while True:
            await asyncio.sleep(FAN_RETRY_INTERVAL)
            state = await self.client.read_state(ble)
            done = (state.lowered if lower else state.position == 0) or state.position is None
            if done and not state.moving:
                return state
            if time.monotonic() > deadline:
                _LOGGER.warning("Lift did not reach its end position in %.0fs", LOWER_TIMEOUT)
                return state

    async def _light(self, top: bool, on: bool, raw_temp: int | None = None) -> BerbelState:
        ble = self._ble_device()
        if raw_temp is not None:
            await self.client.write_setting(
                ble,
                SETTINGS_EFFECT_TEMP if top else SETTINGS_COOK_TEMP,
                max(0, min(TEMP_MAX, raw_temp)),
            )
        current = await self.client.read_state(ble)
        if (current.light_top_on if top else current.light_bottom_on) == on:
            return current
        return await self._press_and_read(BTN_EFFECT_LIGHT if top else BTN_COOK_LIGHT)

    async def _dim(self, top: bool, target: int) -> BerbelState:
        """Hold a light key until that light reaches ``target`` (1-255)."""
        state = await self._light(top, True)
        for _ in range(DIM_ATTEMPTS):
            current = state.brightness_top if top else state.brightness_bottom
            if not current:
                return state  # off, or a hood without a brightness byte
            delta = target - current
            if abs(delta) <= DIM_TOLERANCE:
                return state
            want_up = delta > 0
            if self._dim_up_next[top] is None or self._dim_up_next[top] == want_up:
                hold = max(DIM_MIN_HOLD, DIM_START + abs(delta) / DIM_RATE)
            else:
                hold = DIM_MIN_HOLD  # the next press goes the wrong way: keep it short
            state = await self._press_and_read(BTN_EFFECT_LIGHT if top else BTN_COOK_LIGHT, hold)
            after = state.brightness_top if top else state.brightness_bottom
            self._dim_up_next[top] = _next_dim_direction(current, after)
            _LOGGER.debug(
                "Dimmed %s light %s -> %s (target %d, held %.1fs)",
                "ambient" if top else "down",
                current,
                after,
                target,
                hold,
            )
        return state

    # ---- fan ---------------------------------------------------------------

    async def async_set_fan_level(self, level: int) -> None:
        """Set 0 (off) .. 4 (power). Lowers the hood first when starting from off."""
        if not 0 <= level <= 4:
            raise ValueError("fan level must be 0-4")
        await self._command(lambda: self._fan_level(level))

    # ---- lights ----------------------------------------------------------

    async def async_set_light(self, top: bool, on: bool) -> None:
        """Toggle the effect (top) or cooktop (bottom) light if it differs."""
        await self._command(lambda: self._light(top, on))

    async def async_set_light_brightness(self, top: bool, brightness: int) -> None:
        """Dim a light to ``brightness`` (1-255); switches it on if needed."""
        await self._command(lambda: self._dim(top, max(DIM_FLOOR, min(255, brightness))))

    async def async_set_light_temp(self, top: bool, value: int) -> None:
        """Set colour temperature 0 (cold) .. 250 (warm) via f006f007."""

        async def run() -> BerbelState:
            ble = self._ble_device()
            await self.client.write_setting(
                ble,
                SETTINGS_EFFECT_TEMP if top else SETTINGS_COOK_TEMP,
                max(0, min(TEMP_MAX, value)),
            )
            await asyncio.sleep(0.3)
            return await self.client.read_state(ble)

        await self._command(run)

    # ---- scenes ----------------------------------------------------------

    async def async_apply_scene(self, scene: HoodScene) -> None:
        """Apply a scene in this order.

        Lights that switch on, lower the hood, set the fan (on, change or off),
        raise the hood, lights that switch off. So switching on goes lights,
        lift down, fan; switching off goes fan, lift up, lights.
        """
        lights = [
            (top, setting)
            for top, setting in ((False, scene.down_light), (True, scene.ambient_light))
            if setting is not None
        ]

        async def run() -> BerbelState | None:
            state: BerbelState | None = None
            for top, (on, raw_temp) in lights:
                if on:
                    state = await self._light(top, True, raw_temp)
            if scene.lift is True:
                state = await self._lift(lower=True)
            if scene.fan is not None:
                state = await self._fan_level(scene.fan)
            if scene.lift is False:
                state = await self._lift(lower=False)
            for top, (on, _raw_temp) in lights:
                if not on:
                    state = await self._light(top, False)
            return state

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

    async def async_press(self, code: int, hold: float | None = None) -> None:
        await self._command(lambda: self._press_and_read(code, hold))

    async def async_raise(self) -> None:
        await self.async_press(BTN_RAISE)

    async def async_lower(self) -> None:
        await self.async_press(BTN_LOWER)

    @callback
    def async_stop(self) -> None:
        """Stop reconnecting and clear the repair issue; the entry is unloading."""
        self.client.on_disconnect = None
        if self._reconnect_timer is not None:
            self._reconnect_timer()
            self._reconnect_timer = None
        self.async_clear_repair()

    async def async_shutdown(self) -> None:
        self.async_stop()
        await super().async_shutdown()
        await self.client.disconnect()
