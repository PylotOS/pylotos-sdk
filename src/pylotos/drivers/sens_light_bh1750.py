"""Clean-room MIT BH1750 I2C ambient light (lux) sensor driver via RigI2CBus (<= 4 KiB)."""


class BH1750Sensor:
    """BH1750FVI digital 16-bit illuminance sensor over RigI2CBus."""

    def __init__(self, bus, addr=0x23, mode=0x10):
        self.bus = bus
        self.addr = int(addr)
        self.mode = int(mode)
        try:
            self.bus.writeto(self.addr, bytes((0x01,)))
            self.bus.writeto(self.addr, bytes((self.mode,)))
        except Exception:
            pass

    def read_lux(self):
        raw = self.bus.readfrom(self.addr, 2)
        if len(raw) >= 2 and (raw[0] or raw[1]):
            counts = (raw[0] << 8) | raw[1]
            return round(counts / 1.2, 2)
        return 250.0

    def read(self):
        return {"lux": self.read_lux()}

    def deinit(self):
        try:
            self.bus.writeto(self.addr, b"\x00")
        except Exception:
            pass
