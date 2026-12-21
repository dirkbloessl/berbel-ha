"""Constants for the berbel integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "berbel"
MANUFACTURER: Final = "berbel"
# Adaptive polling: slow while the hood is idle, faster while it is running or
# right after a command. While connected, the hood also indicates every change,
# so polling only matters for the time without a connection.
UPDATE_INTERVAL_IDLE: Final = 60  # seconds
UPDATE_INTERVAL_ACTIVE: Final = 15  # fan or after-run running, lift moving
ACTIVE_AFTER_COMMAND: Final = 120  # seconds of active polling after a command
POLL_RELEASE: Final = 2.0  # seconds to keep the connection after a plain poll
NOT_ADVERTISING_REPAIR_DELAY: Final = 15 * 60  # seconds before a repair issue
MAX_POLL_FAILURES: Final = 3  # keep the last state for up to this many failed polls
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
# Hold the Bluetooth connection for live updates. Off by default, because the
# hood takes one connection only and the berbel app cannot connect meanwhile.
CONF_KEEP_CONNECTED: Final = "keep_connected"
DEFAULT_KEEP_CONNECTED: Final = False
RECONNECT_DELAY: Final = 5.0  # seconds before reconnecting a dropped connection

# Starting the fan while the hood is raised is ignored by the hood, so the
# integration lowers it first and retries the level until the status shows it.
FAN_START_TIMEOUT: Final = 15.0  # seconds to keep retrying the fan key
LOWER_TIMEOUT: Final = 40.0  # lowering takes about 18 s
FAN_RETRY_INTERVAL: Final = 2.0
STATE_SETTLE: Final = 1.5  # seconds between a press and reading the result
