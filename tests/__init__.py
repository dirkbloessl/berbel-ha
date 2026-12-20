"""Tests for the berbel integration."""

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak

# Synthetic identifiers only; never put values from a real hood into tests.
HOOD_ADDRESS = "AA:BB:CC:DD:EE:FF"
OTHER_ADDRESS = "AA:BB:CC:DD:EE:00"


def service_info(
    address: str = HOOD_ADDRESS,
    name: str = "SKE_X",
    manufacturer_data: dict[int, bytes] | None = None,
) -> BluetoothServiceInfoBleak:
    """Build an advertisement as a berbel hood would send it."""
    if manufacturer_data is None:
        manufacturer_data = {0x900C: bytes(6)}
    adv = AdvertisementData(
        local_name=name,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=[],
        tx_power=-127,
        rssi=-60,
        platform_data=(),
    )
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-60,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=[],
        source="local",
        device=BLEDevice(address, name, None),
        advertisement=adv,
        connectable=True,
        time=0,
        tx_power=-127,
    )


__all__ = ["HOOD_ADDRESS", "OTHER_ADDRESS", "service_info"]
