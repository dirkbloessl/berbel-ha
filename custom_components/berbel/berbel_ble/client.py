"""BLE client for berbel hoods: sends remote button presses, reads status."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging

from bleak import BleakClient
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import (
    BUTTON_HOLD,
    CHAR_BUTTON,
    CHAR_DEVICE_TYPE,
    CHAR_SETTINGS,
    CHAR_STATE,
    CHAR_STATUS,
    GATT_TIMEOUT,
)
from .models import BerbelState

_LOGGER = logging.getLogger(__name__)

RETRY_DELAY = 0.5
IDLE_DISCONNECT = 20.0  # release the hood so the berbel app can connect in between
# The hood indicates changes on these, whatever caused them (panel, remote, app, us).
NOTIFY_CHARS = (CHAR_STATUS, CHAR_STATE, CHAR_SETTINGS)


class BerbelClient:
    """Holds one BLE connection to a hood and releases it when idle.

    Callers must hold ``lock`` around a sequence of calls.
    """

    def __init__(self, name: str) -> None:
        self._name = name
        self._client: BleakClient | None = None
        self._idle: asyncio.TimerHandle | None = None
        self._idle_task: asyncio.Task[None] | None = None
        self.lock = asyncio.Lock()
        # Last frame seen per characteristic, from reads and indications.
        self._frames: dict[str, bytes] = {}
        # Called with the decoded state whenever the hood indicates a change.
        self.on_state: Callable[[BerbelState], None] | None = None
        # Called when the connection drops without us closing it.
        self.on_disconnect: Callable[[], None] | None = None
        # Keep the connection open for live updates; blocks the berbel app.
        self.keep_connected = False

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    async def _connected(self, ble_device: BLEDevice) -> BleakClient:
        self._cancel_idle()
        if self._client is None or not self._client.is_connected:
            _LOGGER.debug("Connecting to %s", ble_device.address)
            client = await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self._name,
                disconnected_callback=self._disconnected,
                max_attempts=3,
            )
            self._client = client
            await self._subscribe(client)
        return self._client

    async def _subscribe(self, client: BleakClient) -> None:
        """Ask the hood to indicate changes; a hood without them is only polled."""
        for uuid in NOTIFY_CHARS:
            try:
                await client.start_notify(uuid, self._indication)
            except Exception as err:
                _LOGGER.debug("No indications on %s: %s", uuid[:8], err)

    def _indication(self, char: BleakGATTCharacteristic, data: bytearray) -> None:
        uuid = char.uuid.lower()
        if uuid not in NOTIFY_CHARS:
            return
        self._frames[uuid] = bytes(data)
        if CHAR_STATUS not in self._frames or self.on_state is None:
            return
        self.on_state(self._state())

    def _state(self) -> BerbelState:
        return BerbelState.from_frames(
            self._frames.get(CHAR_STATUS, b""),
            self._frames.get(CHAR_STATE, b""),
            self._frames.get(CHAR_SETTINGS, b""),
        )

    def _disconnected(self, client: BleakClient) -> None:
        if client is not self._client:
            return  # we closed it ourselves, or an older connection
        _LOGGER.debug("Connection to the hood dropped")
        self._client = None
        self._cancel_idle()
        if self.on_disconnect is not None:
            self.on_disconnect()

    def _cancel_idle(self) -> None:
        if self._idle:
            self._idle.cancel()
            self._idle = None

    def release_after(self, delay: float = IDLE_DISCONNECT) -> None:
        """Disconnect after ``delay`` seconds without traffic."""
        self._cancel_idle()
        if self.keep_connected:
            return
        if self._client is not None:
            self._idle = asyncio.get_running_loop().call_later(delay, self._start_idle_disconnect)

    def _start_idle_disconnect(self) -> None:
        self._idle = None
        self._idle_task = asyncio.get_running_loop().create_task(self._idle_disconnect())

    async def _idle_disconnect(self) -> None:
        # An operation that is running now schedules its own release afterwards.
        if not self.lock.locked():
            await self.disconnect()

    async def disconnect(self) -> None:
        self._cancel_idle()
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.disconnect()
            except Exception as err:
                _LOGGER.debug("Disconnect error: %s", err)

    async def _run(self, ble_device: BLEDevice, func, retry: bool = True):
        """Run ``func`` on a connection; reconnect and retry once if allowed.

        Only operations that are safe to repeat (reads, settings writes) retry.
        """
        attempts = 2 if retry else 1
        for attempt in range(attempts):
            try:
                result = await func(await self._connected(ble_device))
            except Exception as err:
                await self.disconnect()
                if attempt + 1 >= attempts:
                    raise
                _LOGGER.debug("Retrying after error: %r", err)
                # e.g. BlueZ "InProgress" while the adapter is busy scanning
                await asyncio.sleep(RETRY_DELAY)
            else:
                self.release_after()
                return result
        raise AssertionError("unreachable")  # pragma: no cover

    @staticmethod
    async def _read(client: BleakClient, uuid: str) -> bytes:
        async with asyncio.timeout(GATT_TIMEOUT):
            return bytes(await client.read_gatt_char(uuid))

    @staticmethod
    async def _write(client: BleakClient, uuid: str, data: bytes) -> None:
        async with asyncio.timeout(GATT_TIMEOUT):
            await client.write_gatt_char(uuid, data, response=True)

    async def read_state(self, ble_device: BLEDevice) -> BerbelState:
        async def _read(client: BleakClient) -> BerbelState:
            status = await self._read(client, CHAR_STATUS)
            state: bytes
            settings: bytes
            try:
                state = await self._read(client, CHAR_STATE)
            except Exception:
                state = b""
            try:
                settings = await self._read(client, CHAR_SETTINGS)
            except Exception:
                settings = b""
            self._frames[CHAR_STATUS] = status
            if state:
                self._frames[CHAR_STATE] = state
            if settings:
                self._frames[CHAR_SETTINGS] = settings
            result = BerbelState.from_frames(status, state, settings)
            _LOGGER.debug("Status %s state %s -> %s", result.raw_status, result.raw_state, result)
            return result

        return await self._run(ble_device, _read)

    async def read_device_type(self, ble_device: BLEDevice) -> str:
        async def _read(client: BleakClient) -> str:
            raw = await self._read(client, CHAR_DEVICE_TYPE)
            return raw.split(b"\0")[0].decode(errors="replace").strip()

        return await self._run(ble_device, _read)

    async def press(self, ble_device: BLEDevice, code: int, hold: float = BUTTON_HOLD) -> None:
        async def _press(client: BleakClient) -> None:
            _LOGGER.debug("Pressing button 0x%02x", code)
            await self._write(client, CHAR_BUTTON, bytes([0x00, code]))
            try:
                await asyncio.sleep(hold)
            finally:
                # Always release, so a failed or cancelled press never leaves a key held.
                await self._write(client, CHAR_BUTTON, b"\x00\x00")

        # A press is not repeated: the hood may have acted on the first one.
        await self._run(ble_device, _press, retry=False)

    async def write_setting(self, ble_device: BLEDevice, index: int, value: int) -> None:
        """Read f006f007, change one byte, write the whole array back."""

        async def _write(client: BleakClient) -> None:
            data = bytearray(await self._read(client, CHAR_SETTINGS))
            if len(data) <= index:
                raise ValueError(f"settings frame too short ({len(data)} bytes)")
            data[index] = value
            _LOGGER.debug("Writing settings %s", data.hex())
            await self._write(client, CHAR_SETTINGS, bytes(data))

        await self._run(ble_device, _write)
