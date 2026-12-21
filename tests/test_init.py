"""Setup, default scenes and scene sub-entries."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.berbel.berbel_ble import BerbelState
from custom_components.berbel.const import (
    DOMAIN,
    MAX_POLL_FAILURES,
    POLL_RELEASE,
    UPDATE_INTERVAL_ACTIVE,
    UPDATE_INTERVAL_IDLE,
)
from custom_components.berbel.scene_model import DEFAULT_SCENES, SUBENTRY_SCENE, HoodScene

from . import HOOD_ADDRESS


async def setup_hood(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=HOOD_ADDRESS.lower(),
        data={CONF_ADDRESS: HOOD_ADDRESS, CONF_NAME: "SKE_X"},
        title="SKE_X",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_creates_default_scenes_once(
    hass: HomeAssistant, mock_hood: AsyncMock, entity_registry: er.EntityRegistry
) -> None:
    entry = await setup_hood(hass)
    assert entry.state is ConfigEntryState.LOADED
    titles = sorted(s.title for s in entry.subentries.values())
    assert titles == sorted(DEFAULT_SCENES)
    assert len(hass.states.async_entity_ids("scene")) == len(DEFAULT_SCENES)

    # Deleting a default scene must stick across reloads.
    subentry_id = next(iter(entry.subentries))
    hass.config_entries.async_remove_subentry(entry, subentry_id)
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(entry.subentries) == len(DEFAULT_SCENES) - 1
    assert len(hass.states.async_entity_ids("scene")) == len(DEFAULT_SCENES) - 1
    scene_entities = [
        e
        for e in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
        if e.domain == "scene"
    ]
    assert len(scene_entities) == len(DEFAULT_SCENES) - 1


async def test_scene_activation(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    with patch.object(entry.runtime_data, "async_apply_scene", AsyncMock()) as apply:
        await hass.services.async_call(
            "scene", "turn_on", {"entity_id": "scene.berbel_hood_cooking"}, blocking=True
        )
    apply.assert_awaited_once_with(HoodScene.from_data(DEFAULT_SCENES["Cooking"]))


async def test_add_and_edit_scene(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_SCENE), context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": " Pasta ",
            "lift": "down",
            "fan": "3",
            "down_light": "on",
            "down_light_kelvin": 3500.0,
            "ambient_light": "keep",
            "ambient_light_kelvin": 3000.0,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    pasta = next(s for s in entry.subentries.values() if s.title == "Pasta")
    assert pasta.data["down_light_kelvin"] == 3500
    assert hass.states.get("scene.berbel_hood_pasta") is not None

    result = await entry.start_subentry_reconfigure_flow(hass, pasta.subentry_id)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {**pasta.data, "name": "Pasta", "fan": "4"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.subentries[pasta.subentry_id].data["fan"] == "4"


async def test_unload(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    mock_hood.disconnect.assert_awaited()


async def test_availability_follows_advertisements(
    hass: HomeAssistant, mock_hood: AsyncMock
) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    assert hass.states.get("fan.berbel_hood_fan").state != "unavailable"

    coordinator._async_unavailable(None)
    await hass.async_block_till_done()
    assert hass.states.get("fan.berbel_hood_fan").state == "unavailable"
    coordinator._async_unavailable(None)  # no duplicate updates

    mock_hood.read_state.reset_mock()
    coordinator._async_advertisement(None, None)
    await hass.async_block_till_done()
    assert hass.states.get("fan.berbel_hood_fan").state != "unavailable"
    mock_hood.read_state.assert_awaited()


async def test_no_connection_attempt_while_not_advertising(
    hass: HomeAssistant, mock_hood: AsyncMock
) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    coordinator._async_unavailable(None)
    mock_hood.read_state.reset_mock()
    await coordinator.async_refresh()
    mock_hood.read_state.assert_not_awaited()
    assert not coordinator.last_update_success


async def test_polling_adapts_to_activity(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    assert coordinator.update_interval == timedelta(seconds=UPDATE_INTERVAL_IDLE)
    mock_hood.release_after.assert_called_with(POLL_RELEASE)

    mock_hood.read_state.return_value = BerbelState(fan_level=2, position=100)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=UPDATE_INTERVAL_ACTIVE)

    mock_hood.read_state.return_value = BerbelState(position=100)
    await coordinator.async_refresh()
    assert coordinator.update_interval == timedelta(seconds=UPDATE_INTERVAL_IDLE)

    # Right after a command the hood is polled faster for a while.
    await coordinator.async_set_light(top=True, on=True)
    assert coordinator.update_interval == timedelta(seconds=UPDATE_INTERVAL_ACTIVE)
    mock_hood.release_after.reset_mock()
    await coordinator.async_refresh()
    mock_hood.release_after.assert_not_called()


async def test_failed_polls_keep_last_state(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    mock_hood.read_state.side_effect = TimeoutError
    for _ in range(MAX_POLL_FAILURES - 1):
        await coordinator.async_refresh()
        assert coordinator.last_update_success
    await coordinator.async_refresh()
    assert not coordinator.last_update_success


async def test_repair_issue_when_hood_stays_silent(
    hass: HomeAssistant, mock_hood: AsyncMock
) -> None:
    entry = await setup_hood(hass)
    coordinator = entry.runtime_data
    issues = ir.async_get(hass)
    issue_id = f"not_advertising_{entry.entry_id}"

    coordinator._async_unavailable(None)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=5))
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is None

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=16))
    await hass.async_block_till_done()
    issue = issues.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "not_advertising"

    coordinator._async_advertisement(None, None)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, issue_id) is None


async def test_unload_removes_repair_issue(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    entry.runtime_data._async_unavailable(None)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=16))
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not ir.async_get(hass).issues


async def test_setup_removes_entities_of_1_0(
    hass: HomeAssistant, mock_hood: AsyncMock, entity_registry: er.EntityRegistry
) -> None:
    legacy = [
        entity_registry.async_get_or_create(platform, DOMAIN, f"{HOOD_ADDRESS}_{key}").entity_id
        for platform, key in (("button", "raise"), ("button", "lower"), ("sensor", "lift_position"))
    ]
    kept = entity_registry.async_get_or_create("sensor", DOMAIN, f"{HOOD_ADDRESS}_other").entity_id
    await setup_hood(hass)
    assert all(entity_registry.async_get(entity_id) is None for entity_id in legacy)
    assert entity_registry.async_get(kept) is not None
    assert not hass.states.async_entity_ids("button")
