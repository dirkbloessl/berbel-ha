"""Shared test fixtures."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    return


@pytest.fixture(autouse=True)
def bluetooth_mocked(mock_bluetooth) -> None:
    """Keep Home Assistant's Bluetooth stack from touching real adapters."""
    return


@pytest.fixture
def mock_connect() -> Generator[AsyncMock]:
    """Patch the connection test used by the config flow."""
    with patch("custom_components.berbel.config_flow._test_connection") as mock:
        yield mock


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Do not set up the entry after the flow creates it."""
    with patch("custom_components.berbel.async_setup_entry", return_value=True) as mock:
        yield mock
