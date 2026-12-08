"""Clean-room MIT M5Stack Unit CardKB v1.1 I2C driver (0x5F) (<= 4 KiB)."""


class CardKB:
    """Non-blocking 1-byte QWERTY key reader over RigI2CBus."""

    def __init__(self, bus, addr=0x5F):
        self.bus = bus
        self.addr = int(addr)

    def poll_key(self):
        data = self.bus.readfrom(self.addr, 1)
        if not data:
            return None
        code = data[0]
        if code == 0:
            return None
        return chr(code)

    def deinit(self):
        pass
