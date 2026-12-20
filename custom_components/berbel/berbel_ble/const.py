"""BLE protocol constants for berbel Skyline hoods.

Source: https://github.com/tfohlmeister/berbel-remote/blob/main/REVERSE_ENGINEERING.md
(decompiled de.berbel.plus app) and probing a Skyline Edge Base.
"""

_SUFFIX = "-5745-4053-8043-62657262656c"

CHAR_DEVICE_TYPE = "f006f001" + _SUFFIX  # ASCII model: <model>_<size>_BASE|PLAY_<variant>
CHAR_BUTTON = "f006f004" + _SUFFIX  # write 00 <code>, then 00 00 (release)
CHAR_STATUS = "f006f005" + _SUFFIX  # bitmask status frame (13 bytes on Skyline Edge)
CHAR_SETTINGS = "f006f007" + _SUFFIX  # user settings; bytes 6/7/8 = colour temp cook/effect/ambient
CHAR_STATE = "f006f006" + _SUFFIX  # whole hood state, READ ONLY: writing it can crash the hood

# Remote button codes (same vocabulary as the BFB 7bT remote)
BTN_POWER = 0x01
BTN_FAN_1 = 0x02
BTN_FAN_2 = 0x03
BTN_FAN_3 = 0x04
BTN_FAN_POWER = 0x05
BTN_EFFECT_LIGHT = 0x06  # "top" light (Effektbeleuchtung)
BTN_RAISE = 0x09
BTN_COOK_LIGHT = 0x0A  # "bottom" light (Kochfeld-Beleuchtung)
BTN_FAVOURITE = 0x0B
BTN_POSTRUN = 0x0C  # Leistungsstufe 0 / Nachlauf
BTN_LOWER = 0x0D

# Verified on a Skyline Edge Base: fan 1-3/power, after-run, both lights,
# raise and lower. Power and favourite come from the remote manual only and
# are not used by the integration.
FAN_LEVEL_BUTTONS = {1: BTN_FAN_1, 2: BTN_FAN_2, 3: BTN_FAN_3, 4: BTN_FAN_POWER}

BUTTON_HOLD = 0.5  # seconds between press and release

# Holding a light key dims that light like a one-key dimmer: the
# direction changes with every long press, and the new brightness is reported
# after the release. Measured on a Skyline Edge Base: holds of up to 1.0 s
# toggle the light, dimming starts after about 1.1 s at about 29 to 31 steps per second.
DIM_START = 1.1  # seconds before dimming starts
DIM_RATE = 29.0  # brightness steps (of 255) per second (30-31 short, 28.5 over 5 s)
DIM_MIN_HOLD = 1.3  # never hold shorter, or the press switches the light
DIM_TOLERANCE = 8  # close enough
DIM_FLOOR = 130  # the hood dims no lower than about half (130 of 255)
DIM_ATTEMPTS = 4
GATT_TIMEOUT = 10.0  # seconds for a single read or write

# Status frame bitmasks: (byte index, mask)
ST_FAN_1 = (0, 0x10)
ST_FAN_2 = (1, 0x01)
ST_FAN_3 = (1, 0x10)
ST_FAN_POWER = (2, 0x01)
ST_EFFECT_LIGHT = (2, 0x10)
ST_COOK_LIGHT = (4, 0x10)
ST_MOVING_UP = (4, 0x01)
ST_POSTRUN = (5, 0x90)  # both bits set
ST_MOVING_DOWN = (6, 0x01)

# f006f006 state frame (read only), verified on a Skyline Edge Base
STATE_LIFT = 0  # 1 stopped, 3 up, 4 down, 5 slow up, 6 slow down
LIFT_UP = (3, 5)
LIFT_DOWN = (4, 6)
LIFT_MOVING = LIFT_UP + LIFT_DOWN
STATE_POSITION = 1  # 0x00 top .. 0x56 bottom
LIFT_BOTTOM = 0x56
STATE_COOK_BRIGHTNESS = 4  # down lights
STATE_EFFECT_BRIGHTNESS = 5  # effect / ambient light
STATE_FAN = 16  # 0 off, 1-3, 4 power
STATE_AFTERRUN = 17  # 1 while after-run is active
STATE_FILTER = 22  # filter saturation in % (berbel-remote docs; reads 0 on a clean filter)

# f006f007 settings frame: read, change one byte, write back whole (keep the length)
SETTINGS_COOK_TEMP = 6  # 0 cold .. 250 warm
SETTINGS_EFFECT_TEMP = 7
TEMP_MAX = 250
KELVIN_COLD = 6500
KELVIN_WARM = 2700
