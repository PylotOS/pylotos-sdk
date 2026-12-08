"""Clean-room MIT HD44780 I2C PCF8574 character LCD driver via RigI2CBus (<= 4 KiB)."""

_ROW_OFFSETS = (0x00, 0x40, 0x14, 0x54)


class HD44780I2C:
    """16x2 / 20x4 HD44780 character LCD driven over a PCF8574 I2C backpack."""

    def __init__(self, bus, addr=0x27, cols=16, rows=2):
        self.bus = bus
        self.addr = int(addr)
        self.cols = int(cols)
        self.rows = int(rows)
        self._bl = 0x08
        self._cursor = [0, 0]
        self._lines = [" " * self.cols for _ in range(self.rows)]
        self._init_lcd()

    def _write_pcf(self, val):
        try:
            self.bus.writeto(self.addr, bytes((val & 0xFF,)))
        except Exception:
            pass

    def _pulse(self, data):
        self._write_pcf(data | 0x04 | self._bl)
        self._write_pcf((data & ~0x04) | self._bl)

    def _send(self, val, mode=0):
        hi = (val & 0xF0) | mode | self._bl
        lo = ((val << 4) & 0xF0) | mode | self._bl
        self._pulse(hi)
        self._pulse(lo)

    def _cmd(self, cmd):
        self._send(cmd, 0)

    def _init_lcd(self):
        for nib in (0x30, 0x30, 0x30, 0x20):
            self._pulse(nib)
        self._cmd(0x28)
        self._cmd(0x0C)
        self._cmd(0x06)
        self.clear()

    def clear(self):
        self._cmd(0x01)
        self._cursor = [0, 0]
        self._lines = [" " * self.cols for _ in range(self.rows)]

    def move_to(self, col, row):
        c = max(0, min(self.cols - 1, int(col)))
        r = max(0, min(self.rows - 1, int(row)))
        self._cursor = [c, r]
        self._cmd(0x80 | (_ROW_OFFSETS[r] + c))

    def putstr(self, text):
        for ch in str(text):
            if ch == "\n":
                self.move_to(0, (self._cursor[1] + 1) % self.rows)
                continue
            self._send(ord(ch) & 0xFF, 0x01)
            c, r = self._cursor
            line = self._lines[r]
            self._lines[r] = line[:c] + ch + line[c + 1 :]
            c += 1
            if c >= self.cols:
                c = 0
                r = (r + 1) % self.rows
                self._cmd(0x80 | (_ROW_OFFSETS[r] + c))
            self._cursor = [c, r]

    def lines(self):
        return list(self._lines)

    def set_backlight(self, on):
        self._bl = 0x08 if on else 0x00
        self._write_pcf(self._bl)

    def deinit(self):
        self.clear()
        self.set_backlight(False)
