# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html):

- **major** for changes that need action from users, such as removed entities or options
- **minor** for new features and newly supported hoods
- **patch** for fixes

## [Unreleased]

## [1.1.3] - 2026-12-21

### Fixed

- The device shows its full model, for example "Skyline Edge Base", with the hood's whole type
  string as model ID. Before, the type was cut off at the first field.
- README: the supported devices table lists brightness for the lights.

## [1.1.2] - 2026-12-21

### Changed

- The brightness slider keeps the chosen value for 10 seconds after dimming instead of 5, so it
  does not jump while the hood settles.

## [1.1.1] - 2026-12-21

### Changed

- New icon and logo: a ceiling hood with a light band all around, on a dark tile, without text.

### Fixed

- The brightness slider keeps the chosen value while the hood dims, and for a few seconds after,
  instead of jumping back to intermediate values.

## [1.1.0] - 2026-12-21

### Added

- Protocol documentation for contributors in `docs/PROTOCOL.md` (#9).
- Live updates: while connected, the hood's own change reports are used, so changes from the
  panel or the remote show up within a second (#6).
- Option "Keep connected for live updates" to hold the connection all the time (off by default,
  because the berbel app cannot connect meanwhile).
- Brightness for both lights: the integration holds the light key like the remote does and stops
  when the hood reports the wanted brightness.

### Removed

- The *Raise hood* and *Lower hood* buttons and the *Lift position* sensor. They were disabled by
  default since the lift cover replaced them, which carries the position and both directions; the
  `berbel.press_button` action still sends any key. Existing entries are removed on update. As
  they were disabled by default, this is a minor release.

## [1.0.0] - 2026-12-20

First release of this fork. It replaces the original control method, so the fan works.

### Added

- Fan with four speeds (1, 2, 3, Power) and an *After-run* preset. Starting the fan lowers the
  hood first, because the hood ignores fan keys while it is raised.
- Colour temperature (2700 to 6500 K) for the down light and the ambient light.
- Lift as a cover entity with position and opening/closing state.
- Scenes as config sub-entries, with six default scenes (Cooking, Max cooking, Chill cooking,
  Ambient, Light, All off) that can be changed or deleted. Switching on runs lights, hood down,
  fan; switching off runs fan, hood up, lights.
- Options for the fan start level, the colour temperatures used when switching lights on, and
  automatic lowering.
- After-run binary sensor, filter saturation sensor, and diagnostic sensors for lift position
  and movement.
- Automatic discovery by berbel's Bluetooth manufacturer ID, reconfiguration flow,
  diagnostics download with redacted identifiers, availability from Bluetooth advertisements.
- Repair notice when the hood stops advertising for 15 minutes, with the hint to press its
  Bluetooth button; it clears itself when the hood is back.
- English and German translations, icon translations.
- Read-only capture script (`tools/berbel_capture.py`) and issue templates to add new models.
- Marketplace packaging, brand images, CI (hassfest, Marketplace validation, ruff, mypy,
  pytest with coverage), Dependabot, release workflow.

### Changed

- The hood is controlled with remote-control key presses instead of writing the full-state
  record, which reset other functions and could crash the hood.
- Adaptive polling: every 60 s while idle, every 15 s while the fan, after-run or lift is
  active and for two minutes after a command. The connection is released quickly after
  plain polls, so the berbel app can still connect.
- Bluetooth operations time out after 10 s, reads are retried once on a new connection after a
  short pause (for example when the adapter is busy scanning), key presses are never repeated and
  always released.
- Requires Home Assistant 2026.9 or newer.

### Removed

- The `berbel.press_button` action of the 0.x development versions. Sending unverified key
  codes to unknown models is unsafe; all verified keys are available as entities.

## [0.1.0] - 2025

Original integration by [dirkbloessl](https://github.com/dirkbloessl/berbel-ha).

[Unreleased]: https://github.com/dirkbloessl/berbel-ha/compare/v1.1.3...HEAD
[1.1.3]: https://github.com/dirkbloessl/berbel-ha/compare/v1.1.2...v1.1.3
[1.1.2]: https://github.com/dirkbloessl/berbel-ha/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/dirkbloessl/berbel-ha/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/dirkbloessl/berbel-ha/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/dirkbloessl/berbel-ha/releases/tag/v1.0.0
