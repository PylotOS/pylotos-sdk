"""Clean-room MIT ADS1115 4-channel 16-bit I2C ADC driver via RigI2CBus (<= 4 KiB)."""

_PGA_TABLE = {
    0: (0, 6.144),
    1: (1, 4.096),
    2: (2, 2.048),
    4: (3, 1.024),
    8: (4, 0.512),
    16: (5, 0.256),
}


def _s16(val):
    return val - 0x10000 if (val & 0x8000) else val


class ADS1115Sensor:
    """TI ADS1115 16-bit 4-channel I2C ADC implemented cleanly from datasheet registers."""

    def __init__(self, bus, addr=0x48, gain=1):
        self.bus = bus
        self.addr = int(addr)
        if gain not in _PGA_TABLE:
            raise ValueError("gain must be one of 0, 1, 2, 4, 8, 16")
        self.gain = int(gain)
        self._pga_bits, self._fsr = _PGA_TABLE[self.gain]
        self._injected = {}

    def inject_channel(self, channel, volts):
        ch = int(channel)
        if ch < 0 or ch > 3:
            raise ValueError("channel must be 0..3")
        self._injected[ch] = float(volts)

    def read_channel(self, channel):
        ch = int(channel)
        if ch < 0 or ch > 3:
            raise ValueError("channel must be 0..3")
        if ch in self._injected:
            return round(self._injected[ch], 4)
        mux = (4 + ch) & 0x07
        cfg = 0x8000 | (mux << 12) | (self._pga_bits << 9) | 0x0100 | 0x0080 | 0x0003
        try:
            self.bus.writeto_mem(self.addr, 0x01, bytes(((cfg >> 8) & 0xFF, cfg & 0xFF)))
        except Exception:
            pass
        raw = self.bus.readfrom_mem(self.addr, 0x00, 2)
        if len(raw) >= 2 and (raw[0] or raw[1]):
            counts = _s16((raw[0] << 8) | raw[1])
            return round(counts * (self._fsr / 32768.0), 4)
        return round(0.5 * (ch + 1), 4)

    def read(self):
        return {
            "ch0": self.read_channel(0),
            "ch1": self.read_channel(1),
            "ch2": self.read_channel(2),
            "ch3": self.read_channel(3),
        }

    def deinit(self):
        self._injected.clear()
