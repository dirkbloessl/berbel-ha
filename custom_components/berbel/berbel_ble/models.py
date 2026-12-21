"""Data model and status parsing for berbel hoods."""

from __future__ import annotations

import dataclasses

from .const import (
    LIFT_BOTTOM,
    LIFT_DOWN,
    LIFT_UP,
    SETTINGS_COOK_TEMP,
    SETTINGS_EFFECT_TEMP,
    ST_COOK_LIGHT,
    ST_EFFECT_LIGHT,
    ST_FAN_1,
    ST_FAN_2,
    ST_FAN_3,
    ST_FAN_POWER,
    ST_MOVING_DOWN,
    ST_MOVING_UP,
    ST_POSTRUN,
    STATE_AFTERRUN,
    STATE_COOK_BRIGHTNESS,
    STATE_EFFECT_BRIGHTNESS,
    STATE_FAN,
    STATE_FILTER,
    STATE_LIFT,
    STATE_POSITION,
)


def _bit(frame: bytes, field: tuple[int, int], all_bits: bool = False) -> bool:
    idx, mask = field
    if len(frame) <= idx:
        return False
    if all_bits:
        return frame[idx] & mask == mask
    return frame[idx] & mask != 0


def parse_device_type(raw: bytes) -> str:
    """Join the NUL-padded fields of f006f001 into one string.

    The hood sends fixed-width fields, each padded with NULs, for example
    ``MODEL_X`` + NULs, ``_090_PLAY`` + NULs, ``_ABC``; this gives ``MODEL_X_090_PLAY_ABC``.
    """
    parts = [p.decode(errors="replace").strip(" _") for p in raw.split(b"\0")]
    return "_".join(p for p in parts if p)


def model_name(device_type: str) -> str | None:
    """A readable model, e.g. ``SKYLINE_EDGE_090_BASE_X`` -> ``Skyline Edge Base``.

    The words before the size are the model, the word after it the line (Base or Play). Returns
    None when the string has no size.
    """
    tokens = device_type.split("_")
    for i, token in enumerate(tokens):
        if token.isdigit() and i > 0:
            words = tokens[:i] + tokens[i + 1 : i + 2]
            return " ".join(w.capitalize() for w in words)
    return None


@dataclasses.dataclass
class BerbelState:
    """Decoded hood state."""

    fan_level: int = 0  # 0 off, 1-3, 4 = power
    light_top_on: bool = False  # effect light
    light_bottom_on: bool = False  # cooktop / down lights
    postrun_active: bool = False
    moving_up: bool = False
    moving_down: bool = False
    position: int | None = None  # 0 = top, 100 = bottom (lowered)
    temp_top: int | None = None  # 0 cold .. 250 warm
    temp_bottom: int | None = None
    filter_saturation: int | None = None  # %
    brightness_top: int | None = None  # 0 off, 1-255
    brightness_bottom: int | None = None
    raw_status: str = ""
    raw_state: str = ""
    raw_settings: str = ""

    @property
    def moving(self) -> bool:
        return self.moving_up or self.moving_down

    @property
    def lowered(self) -> bool | None:
        return None if self.position is None else self.position >= 95

    @classmethod
    def from_frames(cls, status: bytes, state: bytes = b"", settings: bytes = b"") -> BerbelState:
        """Decode f006f006 (preferred), falling back to the f006f005 bitmask frame."""
        if status and all(b == 0x11 for b in status):  # sync frame after connect
            status = b""
        result = cls(
            raw_status=bytes(status).hex(),
            raw_state=bytes(state).hex(),
            raw_settings=bytes(settings).hex(),
        )

        if len(state) > STATE_AFTERRUN:
            result.fan_level = min(state[STATE_FAN], 4)
            result.postrun_active = state[STATE_AFTERRUN] == 1
            result.light_bottom_on = state[STATE_COOK_BRIGHTNESS] > 0
            result.light_top_on = state[STATE_EFFECT_BRIGHTNESS] > 0
            result.brightness_bottom = state[STATE_COOK_BRIGHTNESS]
            result.brightness_top = state[STATE_EFFECT_BRIGHTNESS]
            result.moving_up = state[STATE_LIFT] in LIFT_UP
            result.moving_down = state[STATE_LIFT] in LIFT_DOWN
            result.position = min(100, round(state[STATE_POSITION] * 100 / LIFT_BOTTOM))
            if len(state) > STATE_FILTER:
                result.filter_saturation = min(100, state[STATE_FILTER])
        else:
            if _bit(status, ST_FAN_POWER):
                result.fan_level = 4
            elif _bit(status, ST_FAN_3):
                result.fan_level = 3
            elif _bit(status, ST_FAN_2):
                result.fan_level = 2
            elif _bit(status, ST_FAN_1):
                result.fan_level = 1
            result.light_top_on = _bit(status, ST_EFFECT_LIGHT)
            result.light_bottom_on = _bit(status, ST_COOK_LIGHT)
            result.postrun_active = _bit(status, ST_POSTRUN, all_bits=True)
            result.moving_down = _bit(status, ST_MOVING_DOWN)
            result.moving_up = _bit(status, ST_MOVING_UP) and not result.moving_down

        if len(settings) > SETTINGS_EFFECT_TEMP:
            result.temp_bottom = settings[SETTINGS_COOK_TEMP]
            result.temp_top = settings[SETTINGS_EFFECT_TEMP]
        return result
