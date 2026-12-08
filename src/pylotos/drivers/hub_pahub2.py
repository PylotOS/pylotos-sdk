"""Clean-room MIT PaHub v2.1 / TCA9548A I2C Multiplexer & PaHub2ChannelBus (<= 4 KiB)."""


class PaHub2ChannelBus:
    """RigI2CBus wrapper routing every transfer through a single PaHub mux channel."""

    def __init__(self, parent_bus, mux_addr=0x70, channel=0):
        self.parent_bus = parent_bus
        self.mux_addr = int(mux_addr)
        self.channel = max(0, min(7, int(channel)))

    def _select(self):
        self.parent_bus.writeto(self.mux_addr, bytes((1 << self.channel,)))

    def readfrom(self, addr, nbytes):
        self._select()
        return self.parent_bus.readfrom(addr, nbytes)

    def writeto(self, addr, buf):
        self._select()
        return self.parent_bus.writeto(addr, buf)

    def readfrom_mem(self, addr, memaddr, nbytes):
        self._select()
        return self.parent_bus.readfrom_mem(addr, memaddr, nbytes)

    def writeto_mem(self, addr, memaddr, buf):
        self._select()
        return self.parent_bus.writeto_mem(addr, memaddr, buf)

    def scan(self):
        self._select()
        return [a for a in self.parent_bus.scan() if a != self.mux_addr]


class PaHub2Mux:
    """TCA9548A / PCA9548A 6/8-channel I2C multiplexer."""

    def __init__(self, bus, addr=0x70):
        self.bus = bus
        self.addr = int(addr)
        self._active_mask = 0x00

    def select_channel(self, channel):
        ch = max(0, min(7, int(channel)))
        self._active_mask = 1 << ch
        self.bus.writeto(self.addr, bytes((self._active_mask,)))
        return ch

    def deselect_all(self):
        self._active_mask = 0x00
        self.bus.writeto(self.addr, b"\x00")

    def channel_bus(self, channel):
        return PaHub2ChannelBus(self.bus, self.addr, channel)

    def scan_channel(self, channel):
        prev = self._active_mask
        try:
            self.select_channel(channel)
            return [a for a in self.bus.scan() if a != self.addr]
        finally:
            self._active_mask = prev
            self.bus.writeto(self.addr, bytes((prev,)))

    def deinit(self):
        try:
            self.deselect_all()
        except Exception:
            pass
