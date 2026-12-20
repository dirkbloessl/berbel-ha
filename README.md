<img src="custom_components/berbel/brand/logo@2x.png" alt="berbel BLE" height="96">

# berbel hood (BLE) for Home Assistant

[![Validate](https://github.com/tak289/berbel-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/tak289/berbel-ha/actions/workflows/validate.yml)
[![Tests](https://github.com/tak289/berbel-ha/actions/workflows/tests.yml/badge.svg)](https://github.com/tak289/berbel-ha/actions/workflows/tests.yml)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5)

Control a **berbel Skyline Edge** range hood from Home Assistant over Bluetooth. You get the fan, both
lights with colour temperature, the hood lift, and scenes that combine all of them. Everything runs
locally, with no cloud and no extra hardware beyond a Bluetooth adapter or an ESPHome Bluetooth proxy.

> Community project, not affiliated with or endorsed by berbel Ablufttechnik GmbH.
> Based on [dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha) (see
> [Differences from the original](#differences-from-the-original)).

## Supported devices

| Hood | Status |
|---|---|
| Skyline Edge Base | Tested |
| Skyline Edge Play | Expected to work for the fan, lights and lift (same protocol), not tested |
| Other berbel hoods with berbel Connect / the berbel app | Unknown, feedback welcome |

## Features

| Entity | What it does |
|---|---|
| **Fan** | Off, levels 1, 2, 3 and Power (25 / 50 / 75 / 100 %). Preset **After-run** starts the hood's after-run. Turning the fan on lowers the hood first, because the hood ignores fan commands while it is raised. |
| **Down light** | On/off with colour temperature 2700 to 6500 K |
| **Ambient light** | On/off with colour temperature 2700 to 6500 K |
| **Lift** (cover) | Open = all the way up, close = all the way down into the working position, with position and opening/closing state |
| **Scenes** | Your own combinations of lift, fan and lights, one `scene` entity each, see [Scenes](#scenes) |
| **After-run** (binary sensor) | On while the hood is in after-run |
| *Lift position, Lift moving* | Diagnostic sensors, disabled by default |
| *Raise hood, Lower hood* | Buttons for the lift keys, disabled by default (the cover replaces them) |

Plus a [`berbel.press_button`](#action-berbelpress_button) action for any key of the berbel remote,
a diagnostics download, and English and German translations.

## Requirements

- Home Assistant **2026.9** or newer
- A Bluetooth adapter that Home Assistant can use, or an
  [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html) near the hood
  with active connections enabled
- The hood accepts **one Bluetooth connection at a time**. While Home Assistant is talking to it,
  the berbel app cannot connect, and the other way round. The integration only connects briefly
  and lets go after 20 seconds of inactivity.

## Installation

### Marketplace (recommended)

1. In Home Assistant open **Settings → Marketplace**.
2. Open the menu (⋮) → **Custom repositories**, add `https://github.com/tak289/berbel-ha`,
   type **Integration**.
3. Search for **berbel hood (BLE)**, install it and restart Home Assistant.

Updates are offered for every tagged release.

### Manual

1. Download the latest [release](https://github.com/tak289/berbel-ha/releases).
2. Copy `custom_components/berbel` into the `custom_components` folder of your Home Assistant
   configuration.
3. Restart Home Assistant.

## Setup

The hood is discovered automatically. Go to **Settings → Devices & services**, where it appears
under *Discovered*. Click **Add**, close the berbel app on your phone, and confirm.

If it isn't discovered, click **Add integration**, search for **berbel hood (BLE)** and pick your
hood from the list. **Reconfigure** on the integration entry lets you point it at another hood, for
example after a replacement.

## Configuration

Open **Settings → Devices & services → berbel hood (BLE) → Configure**:

| Option | Default | Meaning |
|---|---|---|
| Fan level when switched on | 2 | Level used by `fan.turn_on` without a speed |
| Down light colour temperature when switched on | 3000 K | Applied when the light is switched on from off without a colour |
| Ambient light colour temperature when switched on | 3000 K | Same for the ambient light |
| Lower the hood automatically when starting the fan | on | Turn off if you always lower the hood yourself |

## Scenes

Scenes put the hood into a complete state with one action, for example from a wall switch or a
KNX scene. Each scene is a normal Home Assistant `scene` entity on the hood's device.

Manage them on the integration entry: **Add scene** creates one, and each scene has **Reconfigure**
and **Delete**. Per scene you choose:

- **Hood:** down (working position), up (home position) or unchanged
- **Fan:** off, 1, 2, 3, Power or unchanged
- **Down light** and **Ambient light**, separately: on with a colour temperature, off, or unchanged

The scene is applied in a safe order: lower the hood, set the lights, set the fan, and raise the
hood last.

These six scenes are created when the hood is first added. You can change or delete them.

| Scene | Hood | Fan | Down light | Ambient light |
|---|---|---|---|---|
| Cooking | down | 2 | on, 5000 K | on, 5000 K |
| Max cooking | down | Power | on, 5000 K | on, 5000 K |
| Chill cooking | down | 1 | on, 5000 K | on, 5000 K |
| Ambient | unchanged | unchanged | off | on, 2700 K |
| Light | unchanged | unchanged | on, 4000 K | off |
| All off | up | off | off | off |

### Example: KNX scene to hood scene

Create an automation with a **KNX telegram** trigger on your scene group address (with a
condition on the scene number if one address carries several scenes), and this action:

```yaml
action: scene.turn_on
target:
  entity_id: scene.berbel_hood_cooking
```

## Action: `berbel.press_button`

Presses a key of the berbel remote on one hood.

```yaml
action: berbel.press_button
data:
  device_id: <your hood>
  key: fan_2          # or code: 3 for a raw key code
  hold: 0.5           # seconds, optional
```

Keys: `power`, `fan_1`, `fan_2`, `fan_3`, `fan_power`, `after_run`, `ambient_light`, `down_light`,
`raise`, `lower`, `favourite`. `hold` is for long-press functions, because the hood measures how long a
key is held.

## Troubleshooting

- **"Not reachable over Bluetooth" or the entities are unavailable:** the hood is out of range or
  switched off at the mains, or the berbel app is connected. Close the app, then check the hood under
  **Settings → System → Hardware → Bluetooth**. An ESPHome Bluetooth proxy near the kitchen helps
  with range.
- **The fan does not start:** the hood ignores fan commands while it is raised. Keep *Lower the hood
  automatically* switched on, or lower the hood first.
- **Debug logging:**

  ```yaml
  logger:
    logs:
      custom_components.berbel: debug
  ```

- **Diagnostics:** the device page has a **Download diagnostics** button. The file has the
  Bluetooth address redacted. Please attach it to bug reports.

## How it works

The integration drives the hood the same way the berbel app does: it "presses" remote-control
keys over Bluetooth and reads the hood's state. It never writes the hood's full-state record,
because there are reports of that crashing hoods. Colour temperatures are stored in the hood's
settings, which the integration updates one value at a time.

Protocol background:
[tfohlmeister/berbel-remote](https://github.com/tfohlmeister/berbel-remote/blob/main/REVERSE_ENGINEERING.md).

## Differences from the original

[dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha) wrote fixed frames to the hood's
full-state record, so switching a light reset the fan and the other way round, and the fan never
worked reliably. This fork:

- controls the hood through remote key presses, so the fan works, including Power and after-run
- adds colour temperature, the lift cover, scenes and configurable defaults
- discovers hoods by berbel's Bluetooth manufacturer ID
- follows current Home Assistant practice, with a test suite and Marketplace packaging

It keeps the domain `berbel` and the IDs of the fan and lights. Existing automations keep working
after you remove the original from the Marketplace and install this one.

## Contributing

Bug reports and pull requests are welcome. Please never include Bluetooth addresses, raw captures
from your hood or other personal details in issues. Use the diagnostics download, which redacts
them.

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check . && ruff format --check . && mypy custom_components/berbel
pytest --cov=custom_components.berbel
```

### Releasing

Bump `version` in `custom_components/berbel/manifest.json`, merge, and push a tag `vX.Y.Z`
(`vX.Y.Z-beta.N` for a pre-release). The release workflow checks that the tag matches the manifest.

## License

MIT, see [LICENSE](LICENSE).
