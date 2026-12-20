"""Diagnostics download for berbel hoods (Bluetooth address redacted)."""

from __future__ import annotations

import dataclasses
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import HomeAssistant

from .coordinator import BerbelConfigEntry

TO_REDACT = {CONF_ADDRESS, CONF_NAME, "title", "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BerbelConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    state = coordinator.data
    return {
        "entry": async_redact_data(
            {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            TO_REDACT,
        ),
        "scenes": {s.title: dict(s.data) for s in entry.subentries.values()},
        "model": coordinator.device_type,
        "hood_present": coordinator.hood_present,
        "last_update_success": coordinator.last_update_success,
        "state": dataclasses.asdict(state) if state else None,
    }
