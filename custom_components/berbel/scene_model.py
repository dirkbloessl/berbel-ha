"""Hood scenes: stored as config subentries, applied by the coordinator."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from .berbel_ble.const import KELVIN_COLD, KELVIN_WARM, TEMP_MAX

SUBENTRY_SCENE: Final = "scene"

CONF_LIFT: Final = "lift"
CONF_FAN: Final = "fan"
CONF_DOWN_LIGHT: Final = "down_light"
CONF_DOWN_LIGHT_KELVIN: Final = "down_light_kelvin"
CONF_AMBIENT_LIGHT: Final = "ambient_light"
CONF_AMBIENT_LIGHT_KELVIN: Final = "ambient_light_kelvin"

KEEP: Final = "keep"
LIFT_OPTIONS: Final = [KEEP, "down", "up"]
FAN_OPTIONS: Final = [KEEP, "off", "1", "2", "3", "4"]
LIGHT_OPTIONS: Final = [KEEP, "on", "off"]

COLD: Final = 5000
MIDDLE: Final = 4000
WARM: Final = 2700


def kelvin_to_raw(kelvin: int) -> int:
    """Map 2700-6500 K to the hood's 250 (warm) .. 0 (cold) scale."""
    kelvin = max(KELVIN_WARM, min(KELVIN_COLD, kelvin))
    return round((KELVIN_COLD - kelvin) * TEMP_MAX / (KELVIN_COLD - KELVIN_WARM))


def raw_to_kelvin(raw: int) -> int:
    return round(KELVIN_COLD - (KELVIN_COLD - KELVIN_WARM) * min(raw, TEMP_MAX) / TEMP_MAX)


@dataclass(frozen=True)
class HoodScene:
    """None means: leave unchanged."""

    lift: bool | None = None  # True = lowered, False = raised
    fan: int | None = None  # 0 off, 1-3, 4 power
    down_light: tuple[bool, int] | None = None  # (on, raw colour temperature)
    ambient_light: tuple[bool, int] | None = None

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> HoodScene:
        lift = data.get(CONF_LIFT, KEEP)
        fan = data.get(CONF_FAN, KEEP)
        return cls(
            lift=None if lift == KEEP else lift == "down",
            fan=None if fan == KEEP else (0 if fan == "off" else int(fan)),
            down_light=_light(data, CONF_DOWN_LIGHT, CONF_DOWN_LIGHT_KELVIN),
            ambient_light=_light(data, CONF_AMBIENT_LIGHT, CONF_AMBIENT_LIGHT_KELVIN),
        )


def _light(data: Mapping[str, Any], key: str, kelvin_key: str) -> tuple[bool, int] | None:
    mode = data.get(key, KEEP)
    if mode == KEEP:
        return None
    return (mode == "on", kelvin_to_raw(int(data.get(kelvin_key, 3000))))


def _scene(
    lift: str = KEEP,
    fan: str = KEEP,
    down: str = KEEP,
    down_k: int = 3000,
    ambient: str = KEEP,
    ambient_k: int = 3000,
) -> dict[str, Any]:
    return {
        CONF_LIFT: lift,
        CONF_FAN: fan,
        CONF_DOWN_LIGHT: down,
        CONF_DOWN_LIGHT_KELVIN: down_k,
        CONF_AMBIENT_LIGHT: ambient,
        CONF_AMBIENT_LIGHT_KELVIN: ambient_k,
    }


# Created once when a hood is set up; users edit or delete them afterwards.
DEFAULT_SCENES: Final[dict[str, dict[str, Any]]] = {
    "Cooking": _scene("down", "2", "on", COLD, "on", COLD),
    "Max cooking": _scene("down", "4", "on", COLD, "on", COLD),
    "Chill cooking": _scene("down", "1", "on", COLD, "on", COLD),
    "Ambient": _scene(down="off", ambient="on", ambient_k=WARM),
    "Light": _scene(down="on", down_k=MIDDLE, ambient="off"),
    "All off": _scene("up", "off", "off", 3000, "off", 3000),
}
