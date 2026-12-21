"""Config flow tests."""

import asyncio
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.berbel import config_flow
from custom_components.berbel.config_flow import is_berbel_hood
from custom_components.berbel.const import CONF_AUTO_LOWER, DOMAIN

from . import HOOD_ADDRESS, OTHER_ADDRESS, service_info

DISCOVERED = "custom_components.berbel.config_flow.async_discovered_service_info"


def entry(address: str = HOOD_ADDRESS) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=address.lower(),
        data={CONF_ADDRESS: address},
        title="SKE_X",
    )


def test_is_berbel_hood() -> None:
    assert is_berbel_hood(service_info())
    assert is_berbel_hood(service_info(name="SKE_X", manufacturer_data={}))
    assert not is_berbel_hood(service_info(name="Other", manufacturer_data={}))


async def test_bluetooth_discovery(
    hass: HomeAssistant, mock_connect: AsyncMock, mock_setup_entry: AsyncMock
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_ADDRESS] == HOOD_ADDRESS
    assert result["result"].unique_id == HOOD_ADDRESS.lower()


async def test_bluetooth_discovery_cannot_connect_then_recovers(
    hass: HomeAssistant, mock_connect: AsyncMock, mock_setup_entry: AsyncMock
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    mock_connect.side_effect = TimeoutError
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    mock_connect.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_bluetooth_discovery_not_supported(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_BLUETOOTH},
        data=service_info(name="Other", manufacturer_data={}),
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"


async def test_bluetooth_discovery_already_configured(hass: HomeAssistant) -> None:
    entry().add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=service_info()
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow(
    hass: HomeAssistant, mock_connect: AsyncMock, mock_setup_entry: AsyncMock
) -> None:
    with patch(DISCOVERED, return_value=[service_info()]):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        mock_connect.side_effect = TimeoutError
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: HOOD_ADDRESS}
        )
        assert result["errors"] == {"base": "cannot_connect"}

        mock_connect.side_effect = None
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: HOOD_ADDRESS}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "SKE_X"


async def test_user_flow_no_devices(hass: HomeAssistant) -> None:
    entry().add_to_hass(hass)
    with patch(
        DISCOVERED,
        return_value=[service_info(), service_info(OTHER_ADDRESS, "Other", {})],
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_reconfigure(
    hass: HomeAssistant, mock_connect: AsyncMock, mock_setup_entry: AsyncMock
) -> None:
    config_entry = entry()
    config_entry.add_to_hass(hass)
    with patch(DISCOVERED, return_value=[service_info(), service_info(OTHER_ADDRESS)]):
        result = await config_entry.start_reconfigure_flow(hass)
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "reconfigure"

        mock_connect.side_effect = TimeoutError
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: OTHER_ADDRESS}
        )
        assert result["errors"] == {"base": "cannot_connect"}

        mock_connect.side_effect = None
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: OTHER_ADDRESS}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.unique_id == OTHER_ADDRESS.lower()
    assert config_entry.data[CONF_ADDRESS] == OTHER_ADDRESS


async def test_reconfigure_to_configured_hood(hass: HomeAssistant) -> None:
    config_entry = entry()
    config_entry.add_to_hass(hass)
    entry(OTHER_ADDRESS).add_to_hass(hass)
    with patch(DISCOVERED, return_value=[service_info(), service_info(OTHER_ADDRESS)]):
        result = await config_entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_ADDRESS: OTHER_ADDRESS}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reconfigure_no_devices(hass: HomeAssistant) -> None:
    config_entry = entry()
    config_entry.add_to_hass(hass)
    with patch(DISCOVERED, return_value=[]):
        result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_options_flow(hass: HomeAssistant) -> None:
    config_entry = entry()
    config_entry.add_to_hass(hass)
    with patch("custom_components.berbel.async_setup_entry", return_value=True):
        result = await hass.config_entries.options.async_init(config_entry.entry_id)
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_AUTO_LOWER: False,
                "fan_start_level": "3",
                "down_light_kelvin": 4000,
                "ambient_light_kelvin": 2700,
                "keep_connected": True,
            },
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {
        CONF_AUTO_LOWER: False,
        "fan_start_level": 3,
        "down_light_kelvin": 4000,
        "ambient_light_kelvin": 2700,
        "keep_connected": True,
    }


async def test_connection_test_releases_connection() -> None:
    with patch.object(config_flow, "BerbelClient") as client_cls:
        client = client_cls.return_value
        client.lock = asyncio.Lock()
        client.read_state = AsyncMock()
        client.disconnect = AsyncMock()
        await config_flow._test_connection(service_info())
    client.read_state.assert_awaited_once()
    client.disconnect.assert_awaited_once()
