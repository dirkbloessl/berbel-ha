"""BLE client: frames on the wire, connection reuse and release."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from bleak.backends.device import BLEDevice
import pytest

from custom_components.berbel.berbel_ble import client as client_mod
from custom_components.berbel.berbel_ble.client import BerbelClient
from custom_components.berbel.berbel_ble.const import (
    CHAR_BUTTON,
    CHAR_DEVICE_TYPE,
    CHAR_SETTINGS,
    CHAR_STATE,
    CHAR_STATUS,
)
from custom_components.berbel.berbel_ble.models import model_name, parse_device_type

from . import HOOD_ADDRESS

DEVICE = BLEDevice(HOOD_ADDRESS, "SKE_X", None)


@pytest.fixture
def bleak() -> MagicMock:
    state = bytearray(31)
    state[16] = 3
    frames = {
        CHAR_STATUS: bytearray(13),
        CHAR_STATE: state,
        CHAR_SETTINGS: bytearray(25),
        CHAR_DEVICE_TYPE: bytearray(b"MODEL_X\0\0"),
    }
    mock = MagicMock()
    mock.is_connected = True
    mock.read_gatt_char = AsyncMock(side_effect=lambda uuid: frames[uuid])
    mock.write_gatt_char = AsyncMock()
    mock.disconnect = AsyncMock()
    mock.start_notify = AsyncMock()
    with patch.object(client_mod, "establish_connection", AsyncMock(return_value=mock)):
        yield mock


async def test_read_state_and_reuse_connection(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    state = await client.read_state(DEVICE)
    assert state.fan_level == 3
    await client.read_state(DEVICE)
    assert client_mod.establish_connection.await_count == 1  # type: ignore[attr-defined]
    assert await client.read_device_type(DEVICE) == "MODEL_X"
    await client.disconnect()
    bleak.disconnect.assert_awaited_once()


async def test_optional_frames_may_fail(bleak: MagicMock) -> None:
    def read(uuid: str) -> bytearray:
        if uuid == CHAR_STATUS:
            return bytearray(13)
        raise OSError("not readable")

    bleak.read_gatt_char.side_effect = read
    client = BerbelClient("hood")
    state = await client.read_state(DEVICE)
    await client.disconnect()
    assert state.raw_state == ""
    assert state.raw_settings == ""


async def test_press_writes_press_and_release(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    with patch.object(client_mod.asyncio, "sleep", AsyncMock()):
        await client.press(DEVICE, 0x03)
    await client.disconnect()
    writes = [c.args for c in bleak.write_gatt_char.await_args_list]
    assert writes == [(CHAR_BUTTON, b"\x00\x03"), (CHAR_BUTTON, b"\x00\x00")]


async def test_write_setting_is_read_modify_write(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    await client.write_setting(DEVICE, 7, 200)
    await client.disconnect()
    uuid, data = bleak.write_gatt_char.await_args.args
    assert uuid == CHAR_SETTINGS
    assert len(data) == 25
    assert data[7] == 200
    assert CHAR_STATE not in [c.args[0] for c in bleak.write_gatt_char.await_args_list]


async def test_write_setting_rejects_short_frame(bleak: MagicMock) -> None:
    bleak.read_gatt_char.side_effect = lambda uuid: bytearray(3)
    with pytest.raises(ValueError):
        await BerbelClient("hood").write_setting(DEVICE, 7, 1)
    bleak.disconnect.assert_awaited()  # failures drop the connection


async def test_disconnect_errors_are_swallowed(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    await client.read_state(DEVICE)
    bleak.disconnect.side_effect = OSError
    await client.disconnect()
    await client.disconnect()  # nothing connected any more


async def test_reads_retry_once_with_a_new_connection(bleak: MagicMock) -> None:
    frames = bleak.read_gatt_char.side_effect
    calls = {"n": 0}

    def flaky(uuid: str) -> bytearray:
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError
        return frames(uuid)

    bleak.read_gatt_char.side_effect = flaky
    client = BerbelClient("hood")
    state = await client.read_state(DEVICE)
    await client.disconnect()
    assert state.fan_level == 3
    assert client_mod.establish_connection.await_count == 2  # type: ignore[attr-defined]


async def test_press_is_not_repeated_but_always_released(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    with (
        patch.object(client_mod.asyncio, "sleep", AsyncMock(side_effect=TimeoutError)),
        pytest.raises(TimeoutError),
    ):
        await client.press(DEVICE, 0x03)
    writes = [c.args for c in bleak.write_gatt_char.await_args_list]
    assert writes == [(CHAR_BUTTON, b"\x00\x03"), (CHAR_BUTTON, b"\x00\x00")]
    assert not client.connected


async def test_idle_release(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    await client.read_state(DEVICE)
    assert client.connected
    client.release_after(0)
    await asyncio.sleep(0.01)
    await asyncio.sleep(0)
    assert not client.connected
    bleak.disconnect.assert_awaited_once()


async def test_idle_release_waits_for_running_operation(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    await client.read_state(DEVICE)
    async with client.lock:
        client.release_after(0)
        await asyncio.sleep(0.01)
        assert client.connected
    await client.disconnect()


def _indicate(bleak: MagicMock, uuid: str, data: bytes) -> None:
    """Deliver an indication the way bleak does, through the subscribed handler."""
    handlers = {c.args[0]: c.args[1] for c in bleak.start_notify.await_args_list}
    handlers[uuid](SimpleNamespace(uuid=uuid), bytearray(data))


async def test_indications_report_the_new_state(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    seen = []
    client.on_state = seen.append
    await client.read_state(DEVICE)
    subscribed = {c.args[0] for c in bleak.start_notify.await_args_list}
    assert subscribed == {CHAR_STATUS, CHAR_STATE, CHAR_SETTINGS}

    state = bytearray(31)
    state[1] = 0x56
    state[4] = 0x80
    state[16] = 2
    _indicate(bleak, CHAR_STATE, bytes(state))
    await client.disconnect()
    assert len(seen) == 1
    assert seen[0].fan_level == 2
    assert seen[0].light_bottom_on
    assert seen[0].position == 100


async def test_indication_before_any_read_waits_for_status(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    seen = []
    client.on_state = seen.append
    await client.read_device_type(DEVICE)  # connects and subscribes, reads no state
    _indicate(bleak, CHAR_SETTINGS, bytes(25))
    assert seen == []
    _indicate(bleak, CHAR_STATUS, bytes(13))
    await client.disconnect()
    assert len(seen) == 1


async def test_unknown_indication_is_ignored(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    seen = []
    client.on_state = seen.append
    await client.read_state(DEVICE)
    client._indication(SimpleNamespace(uuid=CHAR_BUTTON), bytearray(2))  # type: ignore[arg-type]
    await client.disconnect()
    assert seen == []


async def test_hood_without_indications_still_works(bleak: MagicMock) -> None:
    bleak.start_notify.side_effect = OSError("not supported")
    client = BerbelClient("hood")
    state = await client.read_state(DEVICE)
    await client.disconnect()
    assert state.fan_level == 3


async def test_keep_connected_never_releases(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    client.keep_connected = True
    await client.read_state(DEVICE)
    client.release_after(0)
    await asyncio.sleep(0.01)
    assert client.connected
    await client.disconnect()


async def test_dropped_connection_is_reported(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    dropped = []
    client.on_disconnect = lambda: dropped.append(True)
    await client.read_state(DEVICE)
    callback = client_mod.establish_connection.await_args.kwargs[  # type: ignore[attr-defined]
        "disconnected_callback"
    ]
    callback(object())  # an older connection: ignored
    assert dropped == []
    callback(bleak)
    assert dropped == [True]
    assert not client.connected


async def test_own_disconnect_is_not_reported(bleak: MagicMock) -> None:
    client = BerbelClient("hood")
    dropped = []
    client.on_disconnect = lambda: dropped.append(True)
    await client.read_state(DEVICE)
    callback = client_mod.establish_connection.await_args.kwargs[  # type: ignore[attr-defined]
        "disconnected_callback"
    ]
    await client.disconnect()
    callback(bleak)
    assert dropped == []


def test_parse_device_type_joins_padded_fields() -> None:
    raw = b"MODEL_X" + b"\0" * 13 + b"_090_PLAY" + b"\0" * 3 + b"_ABC"
    assert parse_device_type(raw) == "MODEL_X_090_PLAY_ABC"
    assert parse_device_type(b"MODEL_X\0\0\0") == "MODEL_X"
    assert parse_device_type(b"") == ""


def test_model_name() -> None:
    assert model_name("SKYLINE_EDGE_090_BASE_ABC") == "Skyline Edge Base"
    assert model_name("MODEL_X_090_PLAY") == "Model X Play"
    assert model_name("MODEL_X") is None
    assert model_name("") is None
