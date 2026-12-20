"""Drive the coordinator logic against a simulated Skyline Edge Base."""
import asyncio, sys
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import custom_components.berbel.coordinator as C
from custom_components.berbel.berbel_ble.models import BerbelState

C.FAN_RETRY_INTERVAL = 0.01; C.STATE_SETTLE = 0.0; C.FAN_START_TIMEOUT = 2.0; C.LOWER_TIMEOUT = 2.0

class FakeHood:
    def __init__(self, raised=True):
        self.raised, self.moving_ticks, self.fan, self.postrun = raised, 0, 0, False
        self.top = self.bottom = False; self.presses = []; self.f006 = True; self.settings = bytearray(25)
    def frame(self):
        f = bytearray(13)
        if self.fan == 1: f[0] |= 0x10
        if self.fan == 2: f[1] |= 0x01
        if self.fan == 3: f[1] |= 0x10
        if self.fan == 4: f[2] |= 0x09
        if self.top: f[2] |= 0x10
        if self.bottom: f[4] |= 0x10
        if self.postrun: f[5] |= 0x90
        if self.moving_ticks: f[6] |= 0x01
        return bytes(f)
    def state(self):
        st = bytearray(31)
        st[0] = 4 if self.moving_ticks else 1
        st[1] = 0x00 if self.raised and not self.moving_ticks else (0x30 if self.moving_ticks else 0x56)
        st[4] = 0xff if self.bottom else 0; st[5] = 0xff if self.top else 0
        st[16] = self.fan; st[17] = 1 if self.postrun else 0
        return bytes(st)
    async def read_state(self, ble):
        if self.moving_ticks:
            self.moving_ticks -= 1
            if not self.moving_ticks: self.raised = False
        return BerbelState.from_frames(self.frame(), self.state() if self.f006 else b"", bytes(self.settings))
    async def write_setting(self, ble, idx, val):
        self.settings[idx] = val
    async def press(self, ble, code, hold=0):
        self.presses.append(code)
        if code in (2, 3, 4, 5) and not self.raised and not self.moving_ticks:
            self.fan, self.postrun = code - 1, False
        elif code == 0x0C and self.fan:
            if self.postrun: self.fan, self.postrun = 0, False
            else: self.fan, self.postrun = 1, True
        elif code == 0x0D and self.raised: self.moving_ticks = 3
        elif code == 0x06: self.top = not self.top
        elif code == 0x0A: self.bottom = not self.bottom

def make(hood, auto_lower=True):
    c = C.BerbelCoordinator.__new__(C.BerbelCoordinator)
    c.auto_lower = auto_lower; c.client = hood; hood.lock = asyncio.Lock()
    c._ble_device = lambda: object(); c.data = None
    c.async_set_updated_data = lambda s: setattr(c, "data", s)
    return c

async def main():
    h = FakeHood(raised=True); c = make(h)
    await c.async_set_fan_level(2)
    assert c.data.fan_level == 2 and not h.raised and h.presses == [0xd, 3], (c.data, h.presses); print("start from raised ok", [hex(p) for p in h.presses])
    assert c.data.position == 100 and c.data.lowered
    h.presses.clear(); await c.async_set_fan_level(4); assert c.data.fan_level == 4 and h.presses == [5]
    h.presses.clear(); await c.async_set_fan_level(0)
    assert c.data.fan_level == 0 and h.presses == [0x0C, 0x0C], h.presses; print("off ok (two presses)")
    h.presses.clear(); await c.async_set_fan_level(0); assert h.presses == []
    await c.async_set_light(True, True); await c.async_set_light(True, True)
    assert h.top and h.presses == [6]; await c.async_set_light(False, False); assert h.presses == [6]
    print("lights ok")
    h2 = FakeHood(raised=True); c2 = make(h2, auto_lower=False); await c2.async_set_fan_level(1)
    assert c2.data.fan_level == 0 and h2.presses[0] == 2 and 0xd not in h2.presses; print("auto_lower off ok")
    h3 = FakeHood(raised=True); h3.f006 = False; c3 = make(h3); await c3.async_set_fan_level(3)
    assert c3.data.fan_level == 3, h3.presses; print("fallback without f006 ok", [hex(p) for p in h3.presses])
    await c.async_set_light_temp(True, 300); assert h.settings[7] == 250 and c.data.temp_top == 250
    await c.async_set_light_temp(False, 100); assert h.settings[6] == 100 and c.data.temp_bottom == 100
    from custom_components.berbel.light import raw_to_kelvin, kelvin_to_raw
    assert raw_to_kelvin(0) == 6500 and raw_to_kelvin(250) == 2700 and kelvin_to_raw(2700) == 250 and kelvin_to_raw(6500) == 0
    print("colour temp ok")
    h.postrun = True; h.fan = 1; h.presses.clear(); await c.async_set_fan_level(1)
    assert h.presses == [2] and not h.postrun; print("cancel postrun ok")
    assert BerbelState.from_frames(bytes.fromhex("00000000000000000000000000")).fan_level == 0
    assert BerbelState.from_frames(b"\x11"*13).fan_level == 0
    print("ALL OK")
asyncio.run(main())
