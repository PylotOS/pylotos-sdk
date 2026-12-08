"""Clean-room MIT MAX7219 8x8 LED matrix SPI driver (<= 4 KiB)."""


def _make_out(pin):
    if pin is None:
        return None
    if hasattr(pin, "value"):
        return pin
    try:
        import machine  # type: ignore

        return machine.Pin(int(pin), machine.Pin.OUT)
    except Exception:
        return None


class MAX7219Matrix:
    """MAX7219 cascaded 8x8 dot-matrix LED display driver."""

    def __init__(self, spi=None, cs_pin=5, sck_pin=None, mosi_pin=None, cascades=1, brightness=4):
        self.spi = spi
        self.cascades = max(1, int(cascades))
        self.width = self.cascades * 8
        self.height = 8
        self._cs = _make_out(cs_pin)
        self._sck = _make_out(sck_pin)
        self._mosi = _make_out(mosi_pin)
        self._rows = [bytearray(self.cascades) for _ in range(8)]
        self._brightness = max(0, min(15, int(brightness)))
        self._shutdown = False
        self._write_all(0x09, 0x00)
        self._write_all(0x0B, 0x07)
        self._write_all(0x0F, 0x00)
        self._write_all(0x0C, 0x01)
        self.set_brightness(self._brightness)

    def _tx_word(self, reg, val):
        if self.spi is not None and hasattr(self.spi, "write"):
            self.spi.write(bytes((reg & 0xFF, val & 0xFF)))
            return
        if self._sck is not None and self._mosi is not None:
            word = ((reg & 0xFF) << 8) | (val & 0xFF)
            for bit in range(15, -1, -1):
                self._sck.value(0)
                self._mosi.value((word >> bit) & 1)
                self._sck.value(1)

    def _write_all(self, reg, val):
        if self._cs is not None:
            self._cs.value(0)
        for _ in range(self.cascades):
            self._tx_word(reg, val)
        if self._cs is not None:
            self._cs.value(1)

    def set_brightness(self, level):
        self._brightness = max(0, min(15, int(level)))
        self._write_all(0x0A, self._brightness)

    def fill(self, val=0):
        b = 0xFF if val else 0x00
        for row in self._rows:
            for i in range(self.cascades):
                row[i] = b

    def pixel(self, x, y, on=1):
        ix, iy = int(x), int(y)
        if 0 <= ix < self.width and 0 <= iy < self.height:
            mod = ix >> 3
            bit = 0x80 >> (ix & 7)
            if on:
                self._rows[iy][mod] |= bit
            else:
                self._rows[iy][mod] &= ~bit

    def get_pixel(self, x, y):
        ix, iy = int(x), int(y)
        if 0 <= ix < self.width and 0 <= iy < self.height:
            return 1 if (self._rows[iy][ix >> 3] & (0x80 >> (ix & 7))) else 0
        return 0

    def show(self):
        for y in range(8):
            if self._cs is not None:
                self._cs.value(0)
            for mod in range(self.cascades):
                self._tx_word(y + 1, self._rows[y][mod])
            if self._cs is not None:
                self._cs.value(1)

    def deinit(self):
        self.fill(0)
        self.show()
        self._shutdown = True
        self._write_all(0x0C, 0x00)
