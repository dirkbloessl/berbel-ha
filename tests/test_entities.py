"""Entity behaviour: services map to the right coordinator calls."""

import time
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
import pytest

from custom_components.berbel.berbel_ble.models import BerbelState
from custom_components.berbel.scene_model import kelvin_to_raw

from .test_init import setup_hood

FAN = "fan.berbel_hood_fan"
DOWN = "light.berbel_hood_down_light"
AMBIENT = "light.berbel_hood_ambient_light"
LIFT = "cover.berbel_hood_lift"


async def call(hass: HomeAssistant, domain: str, service: str, entity: str, **data) -> None:
    await hass.services.async_call(domain, service, {"entity_id": entity, **data}, blocking=True)


async def test_fan_services(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    with (
        patch.object(coordinator, "async_set_fan_level", AsyncMock()) as level,
        patch.object(coordinator, "async_start_after_run", AsyncMock()) as after_run,
    ):
        await call(hass, "fan", "turn_on", FAN)
        level.assert_awaited_with(2)
        await call(hass, "fan", "turn_on", FAN, percentage=100)
        level.assert_awaited_with(4)
        await call(hass, "fan", "set_percentage", FAN, percentage=0)
        level.assert_awaited_with(0)
        await call(hass, "fan", "turn_off", FAN)
        level.assert_awaited_with(0)
        await call(hass, "fan", "turn_on", FAN, preset_mode="after_run")
        await call(hass, "fan", "set_preset_mode", FAN, preset_mode="after_run")
        assert after_run.await_count == 2


async def test_fan_state(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    entry.runtime_data.async_set_updated_data(BerbelState(fan_level=1, postrun_active=True))
    await hass.async_block_till_done()
    state = hass.states.get(FAN)
    assert state.state == "on"
    assert state.attributes["percentage"] == 25
    assert state.attributes["preset_mode"] == "after_run"


async def test_light_services(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    with (
        patch.object(coordinator, "async_set_light", AsyncMock()) as switch,
        patch.object(coordinator, "async_set_light_temp", AsyncMock()) as temp,
    ):
        await call(hass, "light", "turn_on", DOWN)
        temp.assert_awaited_with(False, kelvin_to_raw(3000))
        switch.assert_awaited_with(False, True)
        await call(hass, "light", "turn_on", AMBIENT, color_temp_kelvin=6500)
        temp.assert_awaited_with(True, 0)
        await call(hass, "light", "turn_off", AMBIENT)
        switch.assert_awaited_with(True, False)

        coordinator.async_set_updated_data(BerbelState(light_bottom_on=True, temp_bottom=0))
        await hass.async_block_till_done()
        temp.reset_mock()
        switch.reset_mock()
        await call(hass, "light", "turn_on", DOWN)  # already on: no default applied
        temp.assert_not_awaited()
        switch.assert_not_awaited()
    assert hass.states.get(DOWN).attributes["color_temp_kelvin"] == 6500


async def test_cover(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    assert hass.states.get(LIFT).state == "closed"
    coordinator.async_set_updated_data(BerbelState(position=40, moving_up=True))
    await hass.async_block_till_done()
    state = hass.states.get(LIFT)
    assert state.state == "opening"
    assert state.attributes["current_position"] == 60
    with (
        patch.object(coordinator, "async_raise", AsyncMock()) as up,
        patch.object(coordinator, "async_lower", AsyncMock()) as down,
    ):
        await call(hass, "cover", "open_cover", LIFT)
        await call(hass, "cover", "close_cover", LIFT)
    up.assert_awaited_once()
    down.assert_awaited_once()


async def test_filter_saturation(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    frame = bytearray(31)
    frame[22] = 37
    entry.runtime_data.async_set_updated_data(BerbelState.from_frames(bytes(13), bytes(frame)))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.berbel_hood_filter_saturation").state == "37"
    assert BerbelState.from_frames(bytes(13), bytes(20)).filter_saturation is None


async def test_down_light_brightness(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    coordinator.async_set_updated_data(
        BerbelState(
            light_bottom_on=True, brightness_bottom=200, light_top_on=True, brightness_top=255
        )
    )
    await hass.async_block_till_done()
    assert hass.states.get(DOWN).attributes["brightness"] == 200
    with (
        patch.object(coordinator, "async_set_light_brightness", AsyncMock()) as dim,
        patch.object(coordinator, "async_set_light", AsyncMock()) as switch,
    ):
        await call(hass, "light", "turn_on", DOWN, brightness=100)
        dim.assert_awaited_with(False, 100)
        await call(hass, "light", "turn_on", AMBIENT, brightness=50)
        dim.assert_awaited_with(True, 50)
        switch.assert_not_awaited()  # dimming switches on by itself


async def test_brightness_action_reaches_the_coordinator(
    hass: HomeAssistant, mock_hood: AsyncMock
) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    with patch.object(coordinator, "_dim", AsyncMock(return_value=BerbelState())) as dim:
        await coordinator.async_set_light_brightness(True, 300)
        dim.assert_awaited_once_with(True, 255)
        await coordinator.async_set_light_brightness(False, 1)
        dim.assert_awaited_with(False, 130)  # the hood dims no lower


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_slider_holds_the_chosen_brightness(
    hass: HomeAssistant, mock_hood: AsyncMock
) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    coordinator.async_set_updated_data(BerbelState(light_bottom_on=True, brightness_bottom=255))
    await hass.async_block_till_done()
    seen: list[int | None] = []

    async def dim(_top: bool, _brightness: int) -> None:
        # The hood reports an intermediate value while the key is held.
        coordinator.async_set_updated_data(BerbelState(light_bottom_on=True, brightness_bottom=200))
        await hass.async_block_till_done()
        seen.append(hass.states.get(DOWN).attributes["brightness"])

    with patch.object(coordinator, "async_set_light_brightness", side_effect=dim):
        await call(hass, "light", "turn_on", DOWN, brightness=150)
    assert seen == [150]
    assert hass.states.get(DOWN).attributes["brightness"] == 150  # still held
    with patch("custom_components.berbel.light.time.monotonic", return_value=time.monotonic() + 60):
        light = hass.data["light"].get_entity(DOWN)
        light._release_wanted()
        await hass.async_block_till_done()
    assert hass.states.get(DOWN).attributes["brightness"] == 200
