"""Constants for the berbel integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "berbel"
MANUFACTURER: Final = "berbel"
UPDATE_INTERVAL: Final = 30  # seconds
BERBEL_MANUFACTURER_ID: Final = 0x900C  # advertisement manufacturer data, as the berbel app filters
SUPPORTED_NAME_PREFIXES: Final = ("SKE", "BERBEL")

CONF_AUTO_LOWER: Final = "auto_lower"
DEFAULT_AUTO_LOWER: Final = True
CONF_FAN_START_LEVEL: Final = "fan_start_level"
DEFAULT_FAN_START_LEVEL: Final = 2
CONF_COOK_LIGHT_KELVIN: Final = "down_light_kelvin"
CONF_EFFECT_LIGHT_KELVIN: Final = "ambient_light_kelvin"
DEFAULT_LIGHT_KELVIN: Final = 3000
CONF_SCENES_CREATED: Final = "scenes_created"

# Starting the fan while the hood is raised is ignored by the hood, so the
# integration lowers it first and retries the level until the status shows it.
FAN_START_TIMEOUT: Final = 15.0  # seconds to keep retrying the fan key
LOWER_TIMEOUT: Final = 40.0  # lowering takes about 18 s
FAN_RETRY_INTERVAL: Final = 2.0
STATE_SETTLE: Final = 1.5  # seconds between a press and reading the result

SERVICE_PRESS_BUTTON: Final = "press_button"
ATTR_CODE: Final = "code"
ATTR_KEY: Final = "key"
ATTR_HOLD: Final = "hold"
