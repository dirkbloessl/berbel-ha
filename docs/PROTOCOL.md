# berbel BLE protocol

How this integration talks to a berbel hood over Bluetooth Low Energy. It covers only what the
integration uses or has observed. Background and the original reverse engineering:
[tfohlmeister/berbel-remote](https://github.com/tfohlmeister/berbel-remote/blob/main/REVERSE_ENGINEERING.md).

## Safety rules

- **Never write `f006f006`** (state). It holds the hood's whole state, and writing it has been
  reported to crash hoods. The integration only reads it.
- **Change `f006f007` (settings) only as read, change one byte, write the whole array back.**
  Never write a frame built from scratch, and never change its length.
- Control the hood with **key presses** on `f006f004`, the same way the berbel app and the remote do.
- Example frames in this document and in the tests are synthetic. Do not add frames, addresses or
  model strings captured from a specific hood.

## How facts were verified

Every code and offset below carries one of these marks. Add the mark when you add a fact, and
upgrade it when you confirm it on a hood.

| Mark | Meaning |
|---|---|
| **hood** | Tested on a Skyline Edge Base: sent or observed, read back, and the effect seen on the hood |
| **notes** | From the berbel-remote notes (decompiled app or remote), not yet tested here |
| **open** | Seen, meaning not known |

## Discovery

| What | Value | Mark |
|---|---|---|
| Manufacturer ID in the advertisement | `0x900C` (36876) | hood |
| Local name | starts with `SKE` on Skyline Edge hoods | hood |
| Pairing | not needed for any of the operations below | hood |
| Connections | the hood accepts one connection at a time; while the app is connected, nobody else can connect | hood |

A hood can stop advertising for a long time. Pressing its Bluetooth button brings it back. This
was observed once; the cause is not known (**open**).

## Characteristics

All UUIDs end in `-5745-4053-8043-62657262656c`.

| UUID prefix | Name | Access | Use |
|---|---|---|---|
| `f006f001` | Device type | read | ASCII model string in fixed, NUL-padded fields, see below |
| `f006f004` | Key | write with response | remote key presses |
| `f006f005` | Status | read, indicate | bitmask frame, fallback when `f006f006` cannot be read |
| `f006f006` | State | read, indicate, **never write** | whole hood state, preferred source |
| `f006f007` | Settings | read, write (read-modify-write), indicate | user settings such as colour temperatures |

`f006f005`, `f006f006` and `f006f007` support indications. After subscribing, the hood indicates
every change within a second, whether it comes from the panel, the remote or a key press over
Bluetooth, including each step of the lift position (**hood**). It also repeats unchanged frames
every few seconds. The remote keeps working while another device is connected (**hood**).

## Device type (`f006f001`)

36 bytes on a Skyline Edge, in three fixed fields, each padded with NULs (**hood**): the model
(20 bytes, for example `MODEL_X`), the size and line (12 bytes, for example `_090_PLAY`), and a
variant (4 bytes, for example `_ABC`). Joined without the padding this gives `MODEL_X_090_PLAY_ABC`.
The integration shows the model and line as the device model (`Model X Play`) and the joined string
as the model ID. What the variant means is **open**.

## Key presses (`f006f004`)

A press is two writes: `00 <code>`, then after a hold time `00 00` (release). The integration holds
for 0.5 s and always sends the release, even when the press fails. A press is never retried,
because the hood may already have acted on it.

| Code | Key | Effect | Mark |
|---|---|---|---|
| `0x01` | Power | | notes |
| `0x02` | Fan level 1 | | hood |
| `0x03` | Fan level 2 | | hood |
| `0x04` | Fan level 3 | | hood |
| `0x05` | Fan power level | | hood |
| `0x06` | Effect light | toggles the effect (ambient) light | hood |
| `0x09` | Raise | the lift runs to the top by itself | hood |
| `0x0A` | Cooktop light | toggles the down lights | hood |
| `0x0B` | Favourite | | notes |
| `0x0C` | Fan 0 / after-run | first press starts the after-run, a second press stops the fan | hood |
| `0x0D` | Lower | the lift runs to the bottom by itself (about 20 s) | hood |

Behaviour to know:

- **Fan keys are ignored while the hood is raised** (**hood**). Lower it first and wait until the
  lift has stopped.
- **Light keys toggle** (**hood**). Read the state first and press only when it must change.
- Holding the cooktop light key on the remote dims the down lights while it is held, like a
  one-key dimmer: each long press changes direction (brighter, then darker). Byte 4 of the state
  frame follows the brightness (**hood**).
- The same works over Bluetooth with `0x0A` while the down lights are on (**hood**): a hold of up to
  1.0 s toggles the light, longer holds dim it. Dimming starts after about 1.1 s and runs at about
  29 to 31 steps (of 255) per second, for example 2.0 s gave 27 steps, 2.5 s gave 43 and 5.1 s gave
  114. The new brightness appears in byte 4 only after the release. Holding `0x0A` for 3 s while the
  light was off switched it on (**hood**).
- The effect (ambient) light key `0x06` dims the same way, with the same timing and alternating
  direction; its brightness is byte 5 (**hood**).
- Both lights dim no lower than about 130 of 255: a 6.4 s hold from 255 stopped at 130 (**hood**).
- The remote's "A" key and two other keys changed nothing the hood reports (**hood**).

## Status frame (`f006f005`)

13 bytes on a Skyline Edge (**hood**). A frame of only `0x11` bytes arrives right after connecting
and carries no state; ignore it. Bits as `(byte, mask)`:

| Field | Byte | Mask | Mark |
|---|---|---|---|
| Fan level 1 | 0 | `0x10` | hood |
| Fan level 2 | 1 | `0x01` | hood |
| Fan level 3 | 1 | `0x10` | hood |
| Fan power level | 2 | `0x01` | hood |
| Effect light on | 2 | `0x10` | hood |
| Lift moving up | 4 | `0x01` | hood |
| Cooktop light on | 4 | `0x10` | hood |
| After-run active | 5 | `0x90` (both bits) | hood |
| Lift moving down | 6 | `0x01` | hood |

## State frame (`f006f006`, read only)

| Byte | Meaning | Values | Mark |
|---|---|---|---|
| 0 | Lift motion | `1` stopped, `3` up, `4` down, `5` slow up, `6` slow down | hood |
| 1 | Lift position | `0x00` top to `0x56` bottom | hood |
| 4 | Cooktop light brightness | `0` off, `1`-`255` on, changes while dimming | hood |
| 5 | Effect light brightness | `0` off, `>0` on (`0xFF` seen) | hood |
| 16 | Fan level | `0` off, `1`-`3`, `4` power level | hood |
| 17 | After-run | `1` while active | hood |
| 22 | Filter saturation | percent, `0` = clean | notes (reads `0` on a clean filter) |

All other bytes are **open**. A synthetic example, hood lowered, fan level 2, cooktop light on:

```text
byte:  00 01 02 03 04 05 ... 16 17 ... 22
value: 01 56 00 00 ff 00 ... 02 00 ... 00
```

## Settings frame (`f006f007`)

Read, change one byte, write the whole frame back (**hood**). Keep the length exactly as read.

| Byte | Meaning | Values | Mark |
|---|---|---|---|
| 6 | Cooktop light colour temperature | `0` cold (6500 K) to `250` warm (2700 K) | hood |
| 7 | Effect light colour temperature | same scale | hood |
| 8 | Ambient light colour temperature | same scale | notes |

## Adding a fact

1. Capture frames with [`tools/berbel_capture.py`](../tools/berbel_capture.py), which only reads.
2. Change one thing at a time and note which bytes change.
3. Add the fact here with its mark, and a synthetic test frame in `tests/`.
