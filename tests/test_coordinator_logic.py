"""Coordinator command logic against a simulated hood (no Bluetooth needed)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from custom_components.berbel import coordinator as coord_mod
from custom_components.berbel.berbel_ble.models import BerbelState
from custom_components.berbel.scene_model import (
    DEFAULT_SCENES,
    HoodScene,
    kelvin_to_raw,
    raw_to_kelvin,
)


class FakeHood:
    """Behaves like a Skyline Edge Base as far as the integration can see."""

    def __init__(self, raised: bool = True, full_state: bool = True) -> None:
        self.raised = raised
        self.moving_ticks = 0
        self.moving_up = False
        self.fan = 0
        self.postrun = False
        self.top = False
        self.bottom = False
        self.brightness = 255  # down lights, while on
        self.dim_up = True  # direction of the next long press
        self.top_brightness = 255  # ambient light, while on
        self.top_dim_up = True
        self.holds: list[float] = []
        self.presses: list[int] = []
        self.full_state = full_state
        self.settings = bytearray(25)
        self.lock = asyncio.Lock()

    def status_frame(self) -> bytes:
        frame = bytearray(13)
        if self.fan == 1:
            frame[0] |= 0x10
        if self.fan == 2:
            frame[1] |= 0x01
        if self.fan == 3:
            frame[1] |= 0x10
        if self.fan == 4:
            frame[2] |= 0x09
        if self.top:
            frame[2] |= 0x10
        if self.bottom:
            frame[4] |= 0x10
        if self.postrun:
            frame[5] |= 0x90
        if self.moving_ticks:
            frame[4 if self.moving_up else 6] |= 0x01
        return bytes(frame)

    def state_frame(self) -> bytes:
        state = bytearray(31)
        state[0] = (3 if self.moving_up else 4) if self.moving_ticks else 1
        if self.moving_ticks:
            state[1] = 0x30
        elif not self.raised:
            state[1] = 0x56
        state[4] = self.brightness if self.bottom else 0
        state[5] = self.top_brightness if self.top else 0
        state[16] = self.fan
        state[17] = 1 if self.postrun else 0
        return bytes(state)

    async def read_state(self, _ble: Any) -> BerbelState:
        if self.moving_ticks:
            self.moving_ticks -= 1
            if not self.moving_ticks:
                self.raised = self.moving_up
        return BerbelState.from_frames(
            self.status_frame(),
            self.state_frame() if self.full_state else b"",
            bytes(self.settings),
        )

    async def write_setting(self, _ble: Any, index: int, value: int) -> None:
        self.settings[index] = value

    async def press(self, _ble: Any, code: int, hold: float = 0.5) -> None:
        self.presses.append(code)
        if code == 0x0A and hold > 1.0:
            # One-key dimmer, as measured: starts after 1.1 s, about 29 steps/s, alternates.
            self.holds.append(hold)
            if self.bottom:
                step = round(max(0.0, hold - 1.1) * 29)
                self.brightness = max(
                    130, min(255, self.brightness + (step if self.dim_up else -step))
                )
                self.dim_up = not self.dim_up
            else:
                self.bottom = True
            return
        if code == 0x06 and hold > 1.0:
            self.holds.append(hold)
            if self.top:
                step = round(max(0.0, hold - 1.1) * 29)
                self.top_brightness = max(
                    130, min(255, self.top_brightness + (step if self.top_dim_up else -step))
                )
                self.top_dim_up = not self.top_dim_up
            else:
                self.top = True
            return
        if code in (2, 3, 4, 5) and not self.raised and not self.moving_ticks:
            self.fan, self.postrun = code - 1, False
        elif code == 0x0C and self.fan:
            if self.postrun:
                self.fan, self.postrun = 0, False
            else:
                self.fan, self.postrun = 1, True
        elif code == 0x0D and self.raised and not self.moving_ticks:
            self.moving_ticks, self.moving_up = 3, False
        elif code == 0x09 and not self.raised and not self.moving_ticks:
            self.moving_ticks, self.moving_up = 3, True
        elif code == 0x06:
            self.top = not self.top
        elif code == 0x0A:
            self.bottom = not self.bottom


@pytest.fixture(autouse=True)
def fast_timing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(coord_mod, "FAN_RETRY_INTERVAL", 0.0)
    monkeypatch.setattr(coord_mod, "STATE_SETTLE", 0.0)
    monkeypatch.setattr(coord_mod, "FAN_START_TIMEOUT", 0.2)
    monkeypatch.setattr(coord_mod, "LOWER_TIMEOUT", 0.2)


def make_coordinator(hood: FakeHood, auto_lower: bool = True) -> coord_mod.BerbelCoordinator:
    coordinator = coord_mod.BerbelCoordinator.__new__(coord_mod.BerbelCoordinator)
    coordinator.config_entry = SimpleNamespace(options={"auto_lower": auto_lower})  # type: ignore[assignment]
    coordinator.client = hood  # type: ignore[assignment]
    coordinator.data = None  # type: ignore[assignment]
    coordinator._ble_device = object  # type: ignore[method-assign]
    coordinator._active_until = 0.0
    coordinator.update_interval = None
    coordinator.async_set_updated_data = lambda s: setattr(coordinator, "data", s)  # type: ignore[method-assign]
    return coordinator


async def test_fan_start_lowers_raised_hood_first() -> None:
    hood = FakeHood(raised=True)
    coordinator = make_coordinator(hood)
    await coordinator.async_set_fan_level(2)
    assert hood.presses == [0x0D, 0x03]
    assert coordinator.data.fan_level == 2
    assert coordinator.data.lowered


async def test_fan_level_change_while_running() -> None:
    hood = FakeHood(raised=False)
    hood.fan = 1
    coordinator = make_coordinator(hood)
    await coordinator.async_set_fan_level(4)
    assert hood.presses == [0x05]
    assert coordinator.data.fan_level == 4


async def test_fan_off_presses_until_stopped() -> None:
    hood = FakeHood(raised=False)
    hood.fan = 4
    coordinator = make_coordinator(hood)
    await coordinator.async_set_fan_level(0)
    assert hood.presses == [0x0C, 0x0C]
    assert coordinator.data.fan_level == 0


async def test_fan_off_when_already_off_sends_nothing() -> None:
    hood = FakeHood(raised=False)
    coordinator = make_coordinator(hood)
    await coordinator.async_set_fan_level(0)
    assert hood.presses == []


async def test_same_level_during_after_run_cancels_it() -> None:
    hood = FakeHood(raised=False)
    hood.fan, hood.postrun = 1, True
    coordinator = make_coordinator(hood)
    await coordinator.async_set_fan_level(1)
    assert hood.presses == [0x02]
    assert not hood.postrun


async def test_auto_lower_disabled() -> None:
    hood = FakeHood(raised=True)
    coordinator = make_coordinator(hood, auto_lower=False)
    await coordinator.async_set_fan_level(1)
    assert 0x0D not in hood.presses
    assert coordinator.data.fan_level == 0


async def test_fallback_to_status_frame_without_full_state() -> None:
    hood = FakeHood(raised=True, full_state=False)
    coordinator = make_coordinator(hood)
    await coordinator.async_set_fan_level(3)
    assert coordinator.data.fan_level == 3


async def test_lights_toggle_only_when_needed() -> None:
    hood = FakeHood()
    coordinator = make_coordinator(hood)
    await coordinator.async_set_light(True, True)
    await coordinator.async_set_light(True, True)
    await coordinator.async_set_light(False, False)
    assert hood.presses == [0x06]
    assert hood.top


async def test_colour_temperature_writes_settings_byte() -> None:
    hood = FakeHood()
    coordinator = make_coordinator(hood)
    await coordinator.async_set_light_temp(True, 300)
    await coordinator.async_set_light_temp(False, 100)
    assert hood.settings[7] == 250
    assert hood.settings[6] == 100
    assert coordinator.data.temp_top == 250
    assert coordinator.data.temp_bottom == 100


def test_kelvin_conversion() -> None:
    assert raw_to_kelvin(0) == 6500
    assert raw_to_kelvin(250) == 2700
    assert kelvin_to_raw(2700) == 250
    assert kelvin_to_raw(6500) == 0
    assert kelvin_to_raw(10000) == 0


def test_sync_frame_is_ignored() -> None:
    assert BerbelState.from_frames(b"\x11" * 13).fan_level == 0


def test_option_defaults() -> None:
    coordinator = make_coordinator(FakeHood())
    coordinator.config_entry = SimpleNamespace(options={})  # type: ignore[assignment]
    assert coordinator.auto_lower is True
    assert coordinator.fan_start_level == 2
    assert coordinator.light_kelvin(True) == 3000
    coordinator.config_entry = SimpleNamespace(  # type: ignore[assignment]
        options={"fan_start_level": 4, "down_light_kelvin": 5000}
    )
    assert coordinator.fan_start_level == 4
    assert coordinator.light_kelvin(False) == 5000


async def test_scene_cooking_from_raised_and_off() -> None:
    hood = FakeHood(raised=True)
    coordinator = make_coordinator(hood)
    await coordinator.async_apply_scene(HoodScene.from_data(DEFAULT_SCENES["Cooking"]))
    # lights on, then lower, then fan
    assert hood.presses == [0x0A, 0x06, 0x0D, 0x03]
    assert not hood.raised
    assert hood.top and hood.bottom
    assert hood.fan == 2
    assert hood.settings[6] == hood.settings[7] == kelvin_to_raw(5000)


async def test_scene_all_off_raises_last() -> None:
    hood = FakeHood(raised=False)
    hood.fan, hood.top, hood.bottom = 3, True, True
    coordinator = make_coordinator(hood)
    await coordinator.async_apply_scene(HoodScene.from_data(DEFAULT_SCENES["All off"]))
    # fan off, then raise, then lights off
    assert hood.presses == [0x0C, 0x0C, 0x09, 0x0A, 0x06]
    assert hood.raised
    assert hood.fan == 0
    assert not hood.top
    assert not hood.bottom
    assert coordinator.data.position == 0


async def test_scene_ambient_leaves_fan_and_lift_alone() -> None:
    hood = FakeHood(raised=False)
    hood.fan, hood.bottom = 2, True
    coordinator = make_coordinator(hood)
    await coordinator.async_apply_scene(HoodScene.from_data(DEFAULT_SCENES["Ambient"]))
    assert hood.fan == 2
    assert not hood.raised
    assert hood.top
    assert not hood.bottom
    assert hood.settings[7] == 250
    assert hood.presses == [0x06, 0x0A]  # ambient on first, down light off last


async def test_lift_already_at_target_does_nothing() -> None:
    hood = FakeHood(raised=False)
    coordinator = make_coordinator(hood)
    await coordinator.async_apply_scene(HoodScene(lift=True))
    assert hood.presses == []


def test_scene_from_data_keep_everything() -> None:
    assert HoodScene.from_data({}) == HoodScene()


def test_indicated_state_updates_only_on_change() -> None:
    coordinator = make_coordinator(FakeHood())
    updates = []
    coordinator.async_set_updated_data = updates.append  # type: ignore[method-assign]
    first = BerbelState.from_frames(bytes(13), bytes(31), bytes(25))
    coordinator._async_hood_state(first)
    coordinator.data = first
    coordinator._async_hood_state(BerbelState.from_frames(bytes(13), bytes(31), bytes(25)))
    changed = bytearray(31)
    changed[16] = 1
    coordinator._async_hood_state(BerbelState.from_frames(bytes(13), bytes(changed), bytes(25)))
    assert [u.fan_level for u in updates] == [0, 1]


def _reconnect_coordinator(
    monkeypatch: pytest.MonkeyPatch, keep: bool
) -> tuple[coord_mod.BerbelCoordinator, list[Any], list[Any]]:
    coordinator = make_coordinator(FakeHood())
    coordinator.config_entry = SimpleNamespace(options={"keep_connected": keep})  # type: ignore[assignment]
    coordinator._reconnect_timer = None
    coordinator.hood_present = True
    coordinator.hass = SimpleNamespace(async_create_task=lambda coro: coro.close())  # type: ignore[assignment]
    scheduled: list[Any] = []
    cancelled: list[Any] = []

    def call_later(_hass: Any, _delay: float, action: Any) -> Any:
        scheduled.append(action)
        return lambda: cancelled.append(action)

    monkeypatch.setattr(coord_mod, "async_call_later", call_later)
    return coordinator, scheduled, cancelled


def test_dropped_connection_reconnects_when_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator, scheduled, _ = _reconnect_coordinator(monkeypatch, keep=True)
    refreshed = []

    async def refresh() -> None:
        refreshed.append(True)

    coordinator.async_request_refresh = refresh  # type: ignore[method-assign]
    coordinator._async_connection_lost()
    coordinator._async_connection_lost()  # already scheduled
    assert len(scheduled) == 1
    scheduled[0](None)
    assert coordinator._reconnect_timer is None


def test_dropped_connection_is_left_alone_when_not_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator, scheduled, _ = _reconnect_coordinator(monkeypatch, keep=False)
    coordinator._async_connection_lost()
    assert scheduled == []


def test_stop_cancels_reconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    coordinator, scheduled, cancelled = _reconnect_coordinator(monkeypatch, keep=True)
    coordinator.async_clear_repair = lambda: None  # type: ignore[method-assign]
    coordinator._async_connection_lost()
    coordinator.async_stop()
    assert cancelled == scheduled
    assert coordinator.client.on_disconnect is None


def _dimmer(hood: FakeHood) -> coord_mod.BerbelCoordinator:
    coordinator = make_coordinator(hood)
    coordinator._dim_up_next = {True: None, False: None}
    return coordinator


async def test_dim_learns_the_direction_at_full_brightness() -> None:
    hood = FakeHood()
    hood.bottom, hood.brightness, hood.dim_up = True, 255, True
    coordinator = _dimmer(hood)
    state = await coordinator._dim(False, 128)
    # The first long press went up (no change at 255), the next one down to the target.
    assert abs(state.brightness_bottom - 128) <= 8
    assert len(hood.holds) == 2
    assert all(hold >= 1.3 for hold in hood.holds)


async def test_dim_with_known_direction_needs_one_press() -> None:
    hood = FakeHood()
    hood.bottom, hood.brightness, hood.dim_up = True, 100, True
    coordinator = _dimmer(hood)
    coordinator._dim_up_next[False] = True
    state = await coordinator._dim(False, 200)
    assert abs(state.brightness_bottom - 200) <= 8
    assert len(hood.holds) == 1
    assert coordinator._dim_up_next[False] is False


async def test_dim_wrong_direction_first_takes_a_short_press() -> None:
    hood = FakeHood()
    hood.bottom, hood.brightness, hood.dim_up = True, 100, False
    coordinator = _dimmer(hood)
    coordinator._dim_up_next[False] = False
    state = await coordinator._dim(False, 200)
    assert abs(state.brightness_bottom - 200) <= 8
    assert hood.holds[0] == 1.3


async def test_dim_close_enough_sends_nothing() -> None:
    hood = FakeHood()
    hood.bottom, hood.brightness = True, 130
    coordinator = _dimmer(hood)
    await coordinator._dim(False, 135)
    assert hood.presses == []


async def test_dim_switches_the_light_on_first() -> None:
    hood = FakeHood()
    hood.bottom, hood.brightness, hood.dim_up = False, 255, False
    coordinator = _dimmer(hood)
    state = await coordinator._dim(False, 150)
    assert state.light_bottom_on
    assert abs(state.brightness_bottom - 150) <= 8
    assert hood.presses[0] == 0x0A


def test_next_dim_direction() -> None:
    assert coord_mod._next_dim_direction(100, 150) is False
    assert coord_mod._next_dim_direction(150, 100) is True
    assert coord_mod._next_dim_direction(255, 255) is False
    assert coord_mod._next_dim_direction(200, 200) is None
    assert coord_mod._next_dim_direction(130, 130) is True
    assert coord_mod._next_dim_direction(100, 0) is None


async def test_dim_the_ambient_light() -> None:
    hood = FakeHood()
    hood.top, hood.top_brightness, hood.top_dim_up = False, 255, True
    coordinator = _dimmer(hood)
    state = await coordinator._dim(True, 160)
    assert state.light_top_on
    assert abs(state.brightness_top - 160) <= 8
    assert set(hood.presses) == {0x06}
    assert hood.brightness == 255  # the down light is untouched
