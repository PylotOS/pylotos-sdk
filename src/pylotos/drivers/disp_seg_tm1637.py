"""Clean-room MIT TM1637 4-digit 7-segment display driver (2-wire, NOT I2C, <= 4 KiB)."""

_GLYPHS = {
    "0": 0x3F, "1": 0x06, "2": 0x5B, "3": 0x4F, "4": 0x66,
    "5": 0x6D, "6": 0x7D, "7": 0x07, "8": 0x7F, "9": 0x6F,
    "A": 0x77, "B": 0x7C, "C": 0x39, "D": 0x5E, "E": 0x79,
    "F": 0x71, "H": 0x76, "L": 0x38, "P": 0x73, "U": 0x3E,
    "O": 0x3F, "-": 0x40, "_": 0x08, " ": 0x00,
}


def _make_out(pin):
    if hasattr(pin, "value"):
        return pin
    try:
        import machine  # type: ignore

        return machine.Pin(int(pin), machine.Pin.OUT)
    except Exception:
        return None


class TM1637Display:
    """TM1637 4-digit 7-segment LED controller using custom 2-wire CLK/DIO protocol."""

    def __init__(self, clk_pin=5, dio_pin=6, brightness=5):
        self.clk_pin = clk_pin
        self.dio_pin = dio_pin
        self._clk = _make_out(clk_pin)
        self._dio = _make_out(dio_pin)
        self._brightness = max(0, min(7, int(brightness)))
        self._on = True
        self._segs = bytearray(4)
        self._colon = False

    def _set_clk(self, v):
        if self._clk is not None:
            self._clk.value(1 if v else 0)

    def _set_dio(self, v):
        if self._dio is not None:
            self._dio.value(1 if v else 0)

    def _start(self):
        self._set_dio(1)
        self._set_clk(1)
        self._set_dio(0)
        self._set_clk(0)

    def _stop(self):
        self._set_clk(0)
        self._set_dio(0)
        self._set_clk(1)
        self._set_dio(1)

    def _write_byte(self, b):
        for i in range(8):
            self._set_clk(0)
            self._set_dio((b >> i) & 1)
            self._set_clk(1)
        self._set_clk(0)
        self._set_clk(1)

    def _flush(self):
        self._start()
        self._write_byte(0x40)
        self._stop()
        self._start()
        self._write_byte(0xC0)
        for idx in range(4):
            val = self._segs[idx]
            if idx == 1 and self._colon:
                val |= 0x80
            self._write_byte(val)
        self._stop()
        self._start()
        ctrl = (0x88 | self._brightness) if self._on else 0x80
        self._write_byte(ctrl)
        self._stop()

    def set_brightness(self, level):
        self._brightness = max(0, min(7, int(level)))
        self._on = True
        self._flush()

    def show_segments(self, segs, colon=False):
        self._colon = bool(colon)
        for i in range(4):
            self._segs[i] = int(segs[i]) & 0xFF if i < len(segs) else 0
        self._on = True
        self._flush()

    def show_number(self, num, colon=False):
        s = ("    " + str(int(num)))[-4:]
        self.show_text(s, colon=colon)

    def show_text(self, text, colon=False):
        raw = str(text).upper()
        padded = ("    " + raw)[-4:] if len(raw) < 4 else raw[:4]
        segs = [_GLYPHS.get(ch, 0x00) for ch in padded]
        self.show_segments(segs, colon=colon)

    def segments(self):
        return bytes(self._segs)

    def clear(self):
        self._segs[:] = b"\x00\x00\x00\x00"
        self._colon = False
        self._flush()

    def deinit(self):
        self._segs[:] = b"\x00\x00\x00\x00"
        self._colon = False
        self._on = False
        self._flush()
