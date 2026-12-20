"""BLE client for berbel hoods: sends remote button presses, reads status."""
from __future__ import annotations

import asyncio
import logging

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import BUTTON_HOLD, CHAR_BUTTON, CHAR_DEVICE_TYPE, CHAR_SETTINGS, CHAR_STATE, CHAR_STATUS
from .models import BerbelState

_LOGGER = logging.getLogger(__name__)

IDLE_DISCONNECT = 20.0  # release the hood so the berbel app can connect in between


class BerbelClient:
    """Holds one BLE connection to a hood and releases it when idle.

    Callers must hold ``lock`` around a sequence of calls.
    """

    def __init__(self, name: str) -> None:
        self._name = name
        self._client: BleakClient | None = None
        self._idle: asyncio.TimerHandle | None = None
        self.lock = asyncio.Lock()

    async def _connected(self, ble_device: BLEDevice) -> BleakClient:
        if self._idle:
            self._idle.cancel()
            self._idle = None
        if self._client is None or not self._client.is_connected:
            _LOGGER.debug("Connecting to %s", ble_device.address)
            self._client = await establish_connection(
                BleakClientWithServiceCache, ble_device, self._name, max_attempts=3
            )
        self._idle = asyncio.get_running_loop().call_later(
            IDLE_DISCONNECT, lambda: asyncio.create_task(self.disconnect())
        )
        return self._client

    async def disconnect(self) -> None:
        if self._idle:
            self._idle.cancel()
            self._idle = None
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.disconnect()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Disconnect error: %s", err)

    async def _run(self, ble_device: BLEDevice, func):
        try:
            return await func(await self._connected(ble_device))
        except Exception:
            await self.disconnect()
            raise

    async def read_state(self, ble_device: BLEDevice) -> BerbelState:
        async def _read(client: BleakClient) -> BerbelState:
            status = await client.read_gatt_char(CHAR_STATUS)
            try:
                state = await client.read_gatt_char(CHAR_STATE)
            except Exception:  # noqa: BLE001 - diagnostics only
                state = b""
            try:
                settings = await client.read_gatt_char(CHAR_SETTINGS)
            except Exception:  # noqa: BLE001 - diagnostics only
                settings = b""
            result = BerbelState.from_frames(bytes(status), bytes(state), bytes(settings))
            _LOGGER.debug("Status %s state %s -> %s", result.raw_status, result.raw_state, result)
            return result

        return await self._run(ble_device, _read)

    async def read_device_type(self, ble_device: BLEDevice) -> str:
        async def _read(client: BleakClient) -> str:
            raw = await client.read_gatt_char(CHAR_DEVICE_TYPE)
            return bytes(raw).split(b"\0")[0].decode(errors="replace").strip()

        return await self._run(ble_device, _read)

    async def press(self, ble_device: BLEDevice, code: int, hold: float = BUTTON_HOLD) -> None:
        async def _press(client: BleakClient) -> None:
            _LOGGER.debug("Pressing button 0x%02x", code)
            await client.write_gatt_char(CHAR_BUTTON, bytes([0x00, code]), response=True)
            await asyncio.sleep(hold)
            await client.write_gatt_char(CHAR_BUTTON, b"\x00\x00", response=True)

        await self._run(ble_device, _press)

    async def write_setting(self, ble_device: BLEDevice, index: int, value: int) -> None:
        """Read f006f007, change one byte, write the whole array back."""

        async def _write(client: BleakClient) -> None:
            data = bytearray(await client.read_gatt_char(CHAR_SETTINGS))
            if len(data) <= index:
                raise ValueError(f"settings frame too short ({len(data)} bytes)")
            data[index] = value
            _LOGGER.debug("Writing settings %s", data.hex())
            await client.write_gatt_char(CHAR_SETTINGS, bytes(data), response=True)

        await self._run(ble_device, _write)
