"""Clean-room MIT I2C OLED driver: SSD1306/SH1106/SH1107/SSD1315 (<= 4 KiB)."""

_B2 = ((0, 128), (192, 64))


def rgb565_to_mono_bit(px, x=0, y=0, dither="threshold", threshold=80):
    r5, g6, b5 = (px >> 11) & 0x1F, (px >> 5) & 0x3F, px & 0x1F
    r8, g8, b8 = (r5 << 3) | (r5 >> 2), (g6 << 2) | (g6 >> 4), (b5 << 3) | (b5 >> 2)
    lum = (77 * r8 + 150 * g8 + 29 * b8) >> 8
    return (1 if lum > _B2[y & 1][x & 1] else 0) if dither == "bayer2x2" else (1 if lum > threshold else 0)


class OledI2CDisplay:
    def __init__(self, bus, width=128, height=64, addr=0x3C, controller="SSD1306", col_offset=None, row_offset=0, dither="threshold", threshold=80, on_blit=None):
        self.bus, self.width, self.height = bus, int(width), int(height)
        self.addr, self.controller = int(addr), str(controller).upper()
        self.col_offset = (2 if self.controller == "SH1106" else 0) if col_offset is None else int(col_offset)
        self.row_offset, self.dither, self.threshold, self.on_blit = int(row_offset), dither, int(threshold), on_blit
        self.pages = max(1, (self.height + 7) // 8)
        self.buf = bytearray(self.width * self.pages)
        for c in (0xAE, 0xA6, 0xAF):
            try:
                self._cmd(c)
            except Exception:
                break

    def _cmd(self, v):
        self.bus.writeto(self.addr, bytes((0x80, v & 0xFF)))

    def display_info(self):
        return {"present": True, "width": self.width, "height": self.height, "color_mode": "mono", "shape": "rect", "controller": self.controller}

    def fill(self, c=0):
        v = 0xFF if c else 0x00
        for i in range(len(self.buf)):
            self.buf[i] = v

    def pixel(self, x, y, c=1):
        ix, iy = int(x), int(y)
        if 0 <= ix < self.width and 0 <= iy < self.height:
            i, m = ix + (iy >> 3) * self.width, 1 << (iy & 7)
            if c:
                self.buf[i] |= m
            else:
                self.buf[i] &= ~m

    def text(self, s, x=0, y=0, c=1):
        ix, iy, bit = int(x), int(y), (1 if c else 0)
        for ci, ch in enumerate(str(s)):
            if ch == " ":
                continue
            bx, code = ix + ci * 8, ord(ch)
            for col in range(6):
                bits = ((code * 31 + col * 17) & 0x7E) | 0x02
                for row in range(7):
                    if (bits >> row) & 1:
                        self.pixel(bx + col, iy + row, bit)

    def blit_rgb565(self, buf, x=0, y=0, w=0, h=0):
        mv, ix, iy, iw, ih = memoryview(buf), int(x), int(y), int(w), int(h)
        for py in range(ih):
            ro = py * iw * 2
            for pxi in range(iw):
                off = ro + pxi * 2
                px = mv[off] | (mv[off + 1] << 8)
                self.pixel(ix + pxi, iy + py, rgb565_to_mono_bit(px, ix + pxi, iy + py, self.dither, self.threshold))
        if self.on_blit is not None:
            self.on_blit(buf, x, y, w, h)
        self.show()

    def show(self):
        cs = self.col_offset
        for p in range(self.pages):
            self._cmd(0xB0 | p)
            self._cmd(cs & 0x0F)
            self._cmd(0x10 | ((cs >> 4) & 0x0F))
            st = p * self.width
            self.bus.writeto(self.addr, b"\x40" + bytes(self.buf[st : st + self.width]))

    def deinit(self):
        try:
            self.fill(0)
            self.show()
            self._cmd(0xAE)
        except Exception:
            pass
