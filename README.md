<img src="custom_components/berbel/brand/logo@2x.png" alt="berbel BLE" height="96">

# berbel Skyline Edge - Home Assistant Integration

A Home Assistant integration for **berbel Skyline Edge** range hoods over Bluetooth LE.

> Fork of [dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha). The original wrote
> fixed 31-byte frames to the hood's full-state characteristic, which reset the fan whenever a light
> changed, and the other way round. Fan control never worked reliably that way. This version
> drives the hood the way the berbel app does: with remote key presses. Protocol background:
> [tfohlmeister/berbel-remote](https://github.com/tfohlmeister/berbel-remote/blob/main/REVERSE_ENGINEERING.md).

## Features

- **Fan:** levels 1, 2, 3 and Power (25/50/75/100 %). The hood ignores fan keys while it is
  raised, so turning the fan on lowers the hood first (this can be turned off in the options).
  Turning it off stops the fan completely, skipping after-run.
- **Lights:** the effect (ambient) light and the down lights, each with on/off and a colour
  temperature from 2700 to 6500 K.
- **Lift:** Raise and Lower buttons, a lift position sensor (0 % top, 100 % lowered) and a
  "moving" sensor.
- **After-run:** a binary sensor.
- **Scenes:** named combinations of lift, fan and both lights, each exposed as a `scene`
  entity (ideal for KNX scenes). Managed under the hood's device page with **Add scene**;
  six defaults are created on first setup (Cooking, Max cooking, Chill cooking, Ambient,
  Light, All off). Order when applied: lower, lights, fan, then raise.
- **Switch-on defaults** (Configure): fan level (default 2) and the colour temperature each
  light switches on with (default 3000 K).
- **Service** `berbel.press_button`: sends any raw remote key code.

Everything is local. The hood accepts only one BLE connection at a time, so close the
berbel app while Home Assistant is connected. The integration releases the connection
after 20 s idle.

## Protocol summary

| Characteristic | Use |
|---|---|
| `f006f004` | key press: write `00 <code>`, wait ~0.5 s, write `00 00` |
| `f006f005` | status bitmask frame (fallback) |
| `f006f006` | full state, **read only**: byte 0 lift motion, 1 position, 4/5 light brightness, 16 fan, 17 after-run |
| `f006f007` | settings: byte 6/7 = colour temperature of down/effect light, 0 cold to 250 warm |

Key codes: `02`/`03`/`04`/`05` fan 1/2/3/P (hood must be lowered), `0C` after-run/level 0,
`06` effect light, `0A` down lights, `09` raise, `0D` lower.

## 📋 Requirements

- **Home Assistant**: 2026.9 or newer
- **Bluetooth**: Built-in Bluetooth or USB Bluetooth adapter
- **Device**: Berbel Skyline Edge Base range hood

## 🚀 Installation

### Marketplace (recommended)

1. In Home Assistant, open **Settings → Marketplace**
2. Open the menu → **Custom repositories**, add `https://github.com/tak289/berbel-ha` as type **Integration**
3. Install **berbel hood (BLE)** and restart Home Assistant

Requires Home Assistant 2026.9 or newer. Updates are offered for tagged releases.

### Manual

1. Download the latest release
2. Copy `custom_components/berbel` into your Home Assistant `config/custom_components/` folder
3. Restart Home Assistant

### Migrating from dirkbloessl/berbel-ha

Remove the old repository from the Marketplace first. This integration keeps the domain `berbel`
and the unique IDs of the fan and lights, so existing entities and automations carry over.

## ⚙️ Configuration

### Automatic Discovery (Recommended)

1. Go to **Settings** → **Devices & Services**
2. Your Berbel Skyline Edge Base should appear in "Discovered" devices
3. Click "Configure" and follow the setup wizard

### Manual Setup

1. Go to **Settings** → **Devices & Services** → **Add Integration**
2. Search for "Berbel"
3. Select your device from the list
4. Complete the configuration

## 📱 Usage Examples

### Basic Fan Control
```yaml
# Turn fan on (level 1)
service: fan.turn_on
target:
  entity_id: fan.berbel_fan

# Set specific speed (33% = level 1, 66% = level 2, 100% = level 3)
service: fan.set_percentage
target:
  entity_id: fan.berbel_fan
data:
  percentage: 66
```

### Light Control
```yaml
# Turn on top light with 75% brightness and warm white
service: light.turn_on
target:
  entity_id: light.berbel_light_top
data:
  color_temp_kelvin: 3000  # warm white

# Turn on both lights
service: light.turn_on
target:
  entity_id: 
    - light.berbel_light_top
    - light.berbel_light_bottom
```

### Automation Examples
```yaml
# Turn on lights when cooking
automation:
  - alias: "Kitchen Hood Lights On"
    trigger:
      platform: state
      entity_id: binary_sensor.kitchen_motion
      to: 'on'
    action:
      service: light.turn_on
      target:
        entity_id: 
          - light.berbel_light_top
          - light.berbel_light_bottom

# Auto fan when high humidity
automation:
  - alias: "Kitchen Hood Auto Fan"
    trigger:
      platform: numeric_state
      entity_id: sensor.kitchen_humidity
      above: 70
    action:
      service: fan.set_percentage
      target:
        entity_id: fan.berbel_fan
      data:
        percentage: 66  # Level 2
```

## 🔧 Services

### `berbel.press_button`
Send a raw remote key code, for example `3` for fan level 2:
```yaml
service: berbel.press_button
data:
  code: 3
```

## 🐛 Troubleshooting

### Connection Issues
- Ensure the range hood is powered on and within Bluetooth range
- Check that no other device is connected to the range hood
- Try restarting the Bluetooth service: `sudo systemctl restart bluetooth`

- Check for interference from other Bluetooth devices
- Ensure stable power supply to the range hood

### Debug Logging
Add to your `configuration.yaml`:
```yaml
logger:
  default: warning
  logs:
    custom_components.berbel: debug
```

## 🔄 Version History

### v0.3.0
- Control by remote key presses instead of full-state writes; the fan now works
- Power level, automatic lowering before fan start, complete stop on fan off
- Colour temperature for both lights through the settings characteristic
- Lift buttons, position and moving sensors, `berbel.press_button` service

### v0.1.0
- Initial release by dirkbloessl

## 🤝 Contributing

Contributions are welcome! Please read the contributing guidelines before submitting pull requests.

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## ⚠️ Disclaimer

This integration is not officially affiliated with or endorsed by berbel Ablufttechnik GmbH. It is an independent, community-driven project.

Use at your own risk. The developer is not responsible for any damage to your device or property.
## 🧪 Development

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check . && ruff format --check . && mypy custom_components/berbel
pytest
```

### Releasing

Bump `version` in `custom_components/berbel/manifest.json`, merge, then push a tag `vX.Y.Z`
(`vX.Y.Z-beta.N` for a pre-release). The release workflow checks that the tag matches the manifest.
