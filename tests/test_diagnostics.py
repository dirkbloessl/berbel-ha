"""Diagnostics tests."""

from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant

from custom_components.berbel.diagnostics import async_get_config_entry_diagnostics

from . import HOOD_ADDRESS
from .test_init import setup_hood


async def test_diagnostics_redacts_identifiers(hass: HomeAssistant, mock_hood: AsyncMock) -> None:
    entry = await setup_hood(hass)
    result = await async_get_config_entry_diagnostics(hass, entry)
    text = repr(result)
    assert HOOD_ADDRESS not in text
    assert HOOD_ADDRESS.lower() not in text
    assert "SKE_X" not in text
    assert result["entry"]["data"]["address"] == "**REDACTED**"
    assert result["model"] == "MODEL_X"
    assert result["state"]["position"] == 100
    assert "Cooking" in result["scenes"]
