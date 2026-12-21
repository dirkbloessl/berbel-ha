<img src="custom_components/berbel/brand/logo@2x.png" alt="berbel BLE" height="96">

# berbel hood (BLE) for Home Assistant

[![Validate](https://github.com/dirkbloessl/berbel-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/dirkbloessl/berbel-ha/actions/workflows/validate.yml)
[![Tests](https://github.com/dirkbloessl/berbel-ha/actions/workflows/tests.yml/badge.svg)](https://github.com/dirkbloessl/berbel-ha/actions/workflows/tests.yml)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5)

Control a **berbel Skyline Edge** range hood from Home Assistant over Bluetooth. You get the fan, both
lights with colour temperature, the hood lift, and scenes that combine all of them. Everything runs
locally, with no cloud and no extra hardware beyond a Bluetooth adapter or an ESPHome Bluetooth proxy.

> Community project, not affiliated with or endorsed by berbel Ablufttechnik GmbH.
> Based on [dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha) (see
> [Differences from the original](#differences-from-the-original)).

## Supported devices

| Hood | Status | Fan | Lights | Lift |
|---|---|---|---|---|
| Skyline Edge Base | **Supported**, tested | ✓ | ✓ down light and ambient light, brightness and colour temperature | ✓ |
| Skyline Edge Play | Not confirmed yet; same device family as the Base, so it most likely works | ? | ? | ? |
| Other berbel hoods that work with the berbel app, such as Skyline Frame or hoods with sound | Not supported yet | | | |

Other models are added when owners share a capture of their hood, see
[Adding support for your hood](#adding-support-for-your-hood). Until a model is confirmed, the
integration only sets up hoods that advertise berbel's Bluetooth ID, and it only sends the keys that
were verified on a Skyline Edge Base.

## Features

| Entity | What it does |
|---|---|
| **Fan** | Off, levels 1, 2, 3 and Power (25 / 50 / 75 / 100 %). Preset **After-run** starts the hood's after-run. Turning the fan on lowers the hood first, because the hood ignores fan commands while it is raised. |
| **Down light** | On/off, brightness, colour temperature 2700 to 6500 K |
| **Ambient light** | On/off, brightness, colour temperature 2700 to 6500 K |
| **Lift** (cover) | Open = all the way up, close = all the way down into the working position, with position and opening/closing state |
| **Scenes** | Your own combinations of lift, fan and lights, one `scene` entity each, see [Scenes](#scenes) |
| **After-run** (binary sensor) | On while the hood is in after-run |
| **Filter saturation** | How full the odour filter is, in %, as the hood reports it (0 % = clean) |
| *Lift moving* | Diagnostic sensor, disabled by default |

Plus a diagnostics download, and English and German translations.

## What you can do with it

- Start the fan at your preferred level and lower the hood with one tap, or from a voice assistant.
- Put cooking, ambient and off states on a wall switch or KNX scene, see [Scenes](#scenes).
- Turn the ambient light on in the evening with a warm colour, as part of your lighting scenes.
- Notice when the hood is still in after-run before you leave the house.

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
2. Open the menu (⋮) → **Custom repositories**, add `https://github.com/dirkbloessl/berbel-ha`,
   type **Integration**.
3. Search for **berbel hood (BLE)**, install it and restart Home Assistant.

Updates are offered for every tagged release.

### Manual

1. Download the latest [release](https://github.com/dirkbloessl/berbel-ha/releases).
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

A scene is applied step by step: lights that switch on, lower the hood, set the fan, raise the
hood, lights that switch off. Switching on therefore goes *lights, hood down, fan*, and switching
off goes *fan, hood up, lights*.

These six scenes are created when the hood is first added. You can change or delete them.

| Scene | Hood | Fan | Down light | Ambient light |
|---|---|---|---|---|
| Cooking | down | 2 | on, 5000 K | on, 5000 K |
| Max cooking | down | Power | on, 5000 K | on, 5000 K |
| Chill cooking | down | 1 | on, 5000 K | on, 5000 K |
| Ambient | unchanged | unchanged | off | on, 2700 K |
| Light | unchanged | unchanged | on, 2700 K | on, 2700 K |
| All off | up | off | off | off |

### Example: KNX scene to hood scene

Create an automation with a **KNX telegram** trigger on your scene group address (with a
condition on the scene number if one address carries several scenes), and this action:

```yaml
action: scene.turn_on
target:
  entity_id: scene.berbel_hood_cooking
```

## How data is updated

While Home Assistant is connected, the hood reports every change by itself, whether it comes from
its panel, the remote or Home Assistant, and Home Assistant shows it within a second.

By default the connection is only held briefly, so that the berbel app can still connect: after a
plain poll for 2 seconds, after a command for 20 seconds. In between, the hood is polled every
60 seconds while it is idle, and every 15 seconds while the fan, after-run or lift is active and
for two minutes after a command. Changes then show up within 15 to 60 seconds.

With the option **Keep connected for live updates**, Home Assistant holds the connection all the
time and shows every change at once. A dropped connection is reopened after 5 seconds. The berbel
app cannot connect while this option is on.

While the hood stops advertising (out of range, switched off, or the app is connected) the
integration does not try to connect and shows the entities as unavailable.

## Known limitations

- The hood takes only one Bluetooth connection. While the berbel app is connected, Home Assistant
  cannot reach the hood, and while Home Assistant is connected the app cannot connect. The remote
  keeps working either way.
- The lift has no stop command: open and close always run to the end position (about 18 seconds).
- The hood ignores fan keys while it is raised, so starting the fan lowers it first.
- The lights are dimmed the way the remote does it, by holding their key, so a brightness change
  takes a few seconds and lands within a few percent of the target. The hood dims no lower than
  about half brightness; a lower setting gives the lowest level.
- Power, favourite and the other keys of the remote are not available, because their effect is not
  verified.
- Fault messages are not shown yet, because no fault has been captured so far. The filter
  saturation value follows the published protocol notes and has only been seen at 0 %.

## Troubleshooting

- **"Not reachable over Bluetooth" or the entities are unavailable:** the hood can stop sending
  Bluetooth signals after a while. Press the **Bluetooth button** on the hood; no new pairing is
  needed. If the hood stays silent for 15 minutes, Home Assistant shows a repair notice with this
  hint, and the notice disappears when the hood is back. Other causes: the hood is out of range or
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

The protocol, with how each detail was verified, is described in [docs/PROTOCOL.md](docs/PROTOCOL.md).
Background:
[tfohlmeister/berbel-remote](https://github.com/tfohlmeister/berbel-remote/blob/main/REVERSE_ENGINEERING.md).

## Adding support for your hood

Support for another model needs to know which Bluetooth characteristics it has and which bytes
change when you use it. A small script collects exactly that. It **only reads** from the hood, it
never writes, so it cannot change or damage anything.

1. Disable the berbel integration in Home Assistant (if installed) and close the berbel app,
   because the hood accepts only one connection.
2. On a computer or Raspberry Pi with Bluetooth near the hood, with Python 3.11 or newer:

   ```bash
   python3 -m pip install bleak
   curl -O https://raw.githubusercontent.com/dirkbloessl/berbel-ha/main/tools/berbel_capture.py
   python3 berbel_capture.py scan
   python3 berbel_capture.py capture --device 1 --watch 180
   ```

3. During the 180 seconds, use the **remote** one function at a time (each fan level, after-run,
   each light, the lift, special features such as sound or colours) and type a short note with
   Enter each time, for example `fan 2` or `light on`.
4. Open `berbel-capture.json`, check it, and attach it to a
   [New hood model](https://github.com/dirkbloessl/berbel-ha/issues/new?template=new_model.yml) issue
   together with the exact model name.

The script replaces the Bluetooth address, removes serial numbers and masks any bytes equal to the
address. All berbel hoods with the berbel app use Bluetooth Low Energy, so there is no USB or other
protocol to capture. Features such as sound or RGB lights become entities once their bytes are
known.

## Differences from the original

[dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha) wrote fixed frames to the hood's
full-state record, so switching a light reset the fan and the other way round, and the fan never
worked reliably. This fork:

- controls the hood through remote key presses, so the fan works, including Power and after-run
- adds colour temperature, the lift cover, scenes and configurable defaults
- discovers hoods by berbel's Bluetooth manufacturer ID
- follows current Home Assistant practice, with a test suite and Marketplace packaging, and
  tracks the [quality scale](custom_components/berbel/quality_scale.yaml) with Gold as the target

It keeps the domain `berbel` and the IDs of the fan and lights. Existing automations keep working
after you remove the original from the Marketplace and install this one.

## Removal

1. Go to **Settings → Devices & services → berbel hood (BLE)**, open the menu (⋮) of the entry and
   choose **Delete**. This removes the hood, its entities and its scenes.
2. To remove the code as well, open **Settings → Marketplace**, find **berbel hood (BLE)** and
   choose **Remove**, then restart Home Assistant.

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

Versions follow [semantic versioning](https://semver.org): major for changes that need action from
users, minor for features and new models, patch for fixes. Move the *Unreleased* entries in
[CHANGELOG.md](CHANGELOG.md) into a new version section, bump `version` in
`custom_components/berbel/manifest.json`, merge, and push a tag `vX.Y.Z` (`vX.Y.Z-beta.N` for a
pre-release). The release workflow checks the tag against the manifest and the changelog, and
publishes the changelog section as release notes with a zip for manual installation.

## Credits

- [dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha), the original integration
- [tfohlmeister/berbel-remote](https://github.com/tfohlmeister/berbel-remote), the protocol
  reverse engineering

berbel is a trademark of berbel Ablufttechnik GmbH. This project is not affiliated with berbel and
uses no berbel logos.

## License

MIT, see [LICENSE](LICENSE).
