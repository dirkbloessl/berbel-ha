#!/usr/bin/env python3
"""Capture what a berbel hood exposes over Bluetooth, to add support for new models.

The script only READS from the hood. It never writes a characteristic, so it
cannot change or damage the hood. It needs Python 3.11+ and ``bleak``:

    python3 -m pip install bleak
    python3 berbel_capture.py scan
    python3 berbel_capture.py capture --device 1 --watch 120

``capture`` writes ``berbel-capture.json``. During ``--watch`` use the remote or
the berbel app (the app only after the capture, the hood takes one connection)
and press Enter to add a note such as "fan 2 on" or "light on". The notes show
which bytes changed for which action, which is what we need to support a model.

Identifiers are removed before anything is written: the Bluetooth address is
replaced, and serial numbers, system IDs and any bytes equal to the address
are masked. Please still look through the file before you attach it to an
issue.

Stop Home Assistant's berbel integration (or disable the config entry) and
close the berbel app first, because the hood accepts only one connection.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
from datetime import UTC, datetime
import json
import sys
import time
from typing import Any

try:
    from bleak import BleakClient, BleakScanner
    from bleak.backends.device import BLEDevice
    from bleak.backends.scanner import AdvertisementData
except ImportError:  # pragma: no cover - only for people running the script
    sys.exit("This script needs bleak: python3 -m pip install bleak")

VERSION = 1
BERBEL_MANUFACTURER_ID = 0x900C
NAME_PREFIXES = ("SKE", "BERBEL")
BERBEL_UUID_SUFFIX = "-5745-4053-8043-62657262656c"
# Device Information characteristics that identify a single device
PRIVATE_CHARACTERISTICS = {
    "00002a23-0000-1000-8000-00805f9b34fb": "system id",
    "00002a25-0000-1000-8000-00805f9b34fb": "serial number",
}
REDACTED_ADDRESS = "XX:XX:XX:XX:XX:XX"


def is_berbel(device: BLEDevice, adv: AdvertisementData) -> bool:
    name = (adv.local_name or device.name or "").upper()
    return BERBEL_MANUFACTURER_ID in adv.manufacturer_data or name.startswith(NAME_PREFIXES)


class Redactor:
    """Masks the hood's address wherever it appears in captured bytes."""

    def __init__(self, address: str) -> None:
        self.address = address
        raw = bytes.fromhex(address.replace(":", "").replace("-", "")) if ":" in address else b""
        self.patterns = [p for p in (raw, raw[::-1]) if len(p) == 6]

    def data(self, value: bytes) -> str:
        out = bytearray(value)
        for pattern in self.patterns:
            start = out.find(pattern)
            while start != -1:
                out[start : start + 6] = b"\xff" * 6
                start = out.find(pattern, start + 6)
        return out.hex(" ")

    def text(self, value: str) -> str:
        return value.replace(self.address, REDACTED_ADDRESS).replace(
            self.address.lower(), REDACTED_ADDRESS
        )


def ascii_view(value: bytes) -> str:
    return "".join(chr(b) if 32 <= b < 127 else "." for b in value)


async def scan(seconds: float) -> list[tuple[BLEDevice, AdvertisementData]]:
    found = await BleakScanner.discover(timeout=seconds, return_adv=True)
    hoods = [(d, a) for d, a in found.values() if is_berbel(d, a)]
    hoods.sort(key=lambda item: item[1].rssi, reverse=True)
    return hoods


async def cmd_scan(args: argparse.Namespace) -> None:
    print(f"Scanning {args.scan_time:.0f} s for berbel hoods ...")
    hoods = await scan(args.scan_time)
    if not hoods:
        print("No berbel hood found. Is it powered, in range and not connected to the app?")
        return
    for index, (device, adv) in enumerate(hoods, 1):
        print(f"  {index}: {adv.local_name or device.name or '?'}  RSSI {adv.rssi} dBm")
    print("\nNext: berbel_capture.py capture --device <number> --watch 120")


def advertisement(adv: AdvertisementData, redact: Redactor) -> dict[str, Any]:
    return {
        "local_name": adv.local_name,
        "manufacturer_data": {
            f"0x{company:04x}": redact.data(value)
            for company, value in adv.manufacturer_data.items()
        },
        "service_uuids": sorted(adv.service_uuids),
        "service_data": {uuid: redact.data(v) for uuid, v in adv.service_data.items()},
        "tx_power": adv.tx_power,
    }


async def read_all(client: BleakClient, redact: Redactor) -> list[dict[str, Any]]:
    services = []
    for service in client.services:
        chars = []
        for char in service.characteristics:
            entry: dict[str, Any] = {
                "uuid": char.uuid,
                "description": char.description,
                "properties": sorted(char.properties),
                "descriptors": [d.uuid for d in char.descriptors],
            }
            if "read" in char.properties:
                if char.uuid in PRIVATE_CHARACTERISTICS:
                    entry["value"] = f"<{PRIVATE_CHARACTERISTICS[char.uuid]} removed>"
                else:
                    try:
                        value = bytes(await client.read_gatt_char(char))
                        entry["length"] = len(value)
                        entry["value"] = redact.data(value)
                        entry["ascii"] = redact.text(ascii_view(value))
                    except Exception as err:
                        entry["error"] = type(err).__name__
            chars.append(entry)
        services.append({"uuid": service.uuid, "description": service.description, "chars": chars})
    return services


def changed_bytes(old: bytes, new: bytes) -> list[int]:
    length = max(len(old), len(new))
    return [
        i
        for i in range(length)
        if (old[i] if i < len(old) else None) != (new[i] if i < len(new) else None)
    ]


async def watch(
    client: BleakClient, seconds: float, interval: float, redact: Redactor
) -> list[dict[str, Any]]:
    """Poll the readable berbel characteristics and record every change."""
    timeline: list[dict[str, Any]] = []
    start = time.monotonic()

    def stamp() -> float:
        return round(time.monotonic() - start, 2)

    readable = [
        c
        for s in client.services
        for c in s.characteristics
        if c.uuid.endswith(BERBEL_UUID_SUFFIX) and "read" in c.properties
    ]
    notifying = [
        c
        for s in client.services
        for c in s.characteristics
        if c.uuid.endswith(BERBEL_UUID_SUFFIX) and {"notify", "indicate"} & set(c.properties)
    ]

    def on_notify(char: Any, data: bytearray) -> None:
        timeline.append(
            {
                "t": stamp(),
                "event": "notification",
                "uuid": char.uuid,
                "value": redact.data(bytes(data)),
            }
        )

    for char in notifying:
        try:
            await client.start_notify(char, on_notify)
        except Exception as err:
            timeline.append(
                {
                    "t": stamp(),
                    "event": "notify_failed",
                    "uuid": char.uuid,
                    "error": type(err).__name__,
                }
            )

    loop = asyncio.get_running_loop()
    notes: asyncio.Queue[str] = asyncio.Queue()

    def read_notes() -> None:
        for line in sys.stdin:
            loop.call_soon_threadsafe(notes.put_nowait, line.strip())

    loop.run_in_executor(None, read_notes)
    print(
        f"Watching for {seconds:.0f} s. Use the remote; type a note and press Enter, e.g. 'fan 2'."
    )

    last: dict[str, bytes] = {}
    while time.monotonic() - start < seconds:
        while not notes.empty():
            note = notes.get_nowait()
            timeline.append({"t": stamp(), "event": "note", "text": note})
            print(f"  [{stamp():7.2f}] note: {note}")
        for char in readable:
            try:
                value = bytes(await client.read_gatt_char(char))
            except Exception as err:
                timeline.append(
                    {
                        "t": stamp(),
                        "event": "read_failed",
                        "uuid": char.uuid,
                        "error": type(err).__name__,
                    }
                )
                continue
            previous = last.get(char.uuid)
            if previous != value:
                entry = {
                    "t": stamp(),
                    "event": "changed",
                    "uuid": char.uuid,
                    "value": redact.data(value),
                }
                if previous is not None:
                    entry["changed_bytes"] = changed_bytes(previous, value)
                    print(f"  [{stamp():7.2f}] {char.uuid[:8]} bytes {entry['changed_bytes']}")
                timeline.append(entry)
                last[char.uuid] = value
        await asyncio.sleep(interval)

    for char in notifying:
        with contextlib.suppress(Exception):
            await client.stop_notify(char)
    return timeline


async def cmd_capture(args: argparse.Namespace) -> dict[str, Any]:
    hoods = await scan(args.scan_time)
    if not hoods:
        sys.exit("No berbel hood found.")
    if not 1 <= args.device <= len(hoods):
        sys.exit(f"--device must be between 1 and {len(hoods)}, see 'scan'.")
    device, adv = hoods[args.device - 1]
    redact = Redactor(device.address)
    result: dict[str, Any] = {
        "capture_version": VERSION,
        "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "address": REDACTED_ADDRESS,
        "advertisement": advertisement(adv, redact),
        "user_notes": args.notes,
    }
    print(f"Connecting to {adv.local_name or device.name} ...")
    async with BleakClient(device) as client:
        print("Reading all characteristics (read only) ...")
        result["services"] = await read_all(client, redact)
        if args.watch:
            result["timeline"] = await watch(client, args.watch, args.interval, redact)
    return result


def write_capture(args: argparse.Namespace, result: dict[str, Any]) -> None:
    with open(args.output, "w", encoding="utf-8") as out:
        json.dump(result, out, indent=2)
    print(f"\nWrote {args.output}. Please look through it, then attach it to a 'New hood model'")
    print("issue together with your hood's exact model name from the type plate or manual.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scan-time", type=float, default=10.0, help="seconds to scan")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("scan", help="list berbel hoods in range")
    capture = sub.add_parser("capture", help="read everything the hood exposes (read only)")
    capture.add_argument("--device", type=int, default=1, help="number from 'scan'")
    capture.add_argument("--watch", type=float, default=0, help="seconds to record changes")
    capture.add_argument("--interval", type=float, default=1.0, help="seconds between reads")
    capture.add_argument("--notes", default="", help="free text, e.g. the model and features")
    capture.add_argument("--output", default="berbel-capture.json")
    args = parser.parse_args()
    if args.command == "scan":
        asyncio.run(cmd_scan(args))
    else:
        write_capture(args, asyncio.run(cmd_capture(args)))


if __name__ == "__main__":
    main()
