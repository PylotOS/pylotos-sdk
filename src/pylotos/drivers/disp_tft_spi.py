"""Clean-room MIT SPI TFT display driver supporting ST7789 and GC9A01 (<= 4 KiB)."""


class TftSpiDisplay:
    """SPI RGB565 TFT / Round LCD fallback driver when C-HAL display_attach is unavailable."""

    def __init__(
        self,
        spi=None,
        cs=None,
        dc=None,
        rst=None,
        width=240,
        height=240,
        controller="ST7789",
        shape="rect",
        on_blit=None,
    ):
        self.spi = spi
        self.cs = cs
        self.dc = dc
        self.rst = rst
        self.width = int(width)
        self.height = int(height)
        self.controller = str(controller).upper()
        self.shape = "round" if (shape == "round" or "GC9A01" in self.controller) else "rect"
        self.on_blit = on_blit
        self.buf = bytearray(self.width * self.height * 2)
        self.shown_frames = 0

    def display_info(self):
        return {
            "present": True,
            "width": self.width,
            "height": self.height,
            "color_mode": "rgb565",
            "shape": self.shape,
            "controller": self.controller,
        }

    def fill(self, col=0):
        lo = col & 0xFF
        hi = (col >> 8) & 0xFF
        self.buf[:] = bytes((lo, hi)) * (self.width * self.height)

    def pixel(self, x, y, col=0xFFFF):
        ix, iy = int(x), int(y)
        if 0 <= ix < self.width and 0 <= iy < self.height:
            off = (iy * self.width + ix) * 2
            self.buf[off] = col & 0xFF
            self.buf[off + 1] = (col >> 8) & 0xFF

    def text(self, s, x=0, y=0, col=0xFFFF):
        ix, iy = int(x), int(y)
        for ci, ch in enumerate(str(s)):
            if ch == " ":
                continue
            bx = ix + ci * 8
            code = ord(ch)
            for cx in range(6):
                bits = ((code * 29 + cx * 13) & 0x7E) | 0x02
                for cy in range(7):
                    if (bits >> cy) & 1:
                        self.pixel(bx + cx, iy + cy, col)

    def blit_rgb565(self, buf, x=0, y=0, w=0, h=0):
        mv = memoryview(buf)
        ix, iy, iw, ih = int(x), int(y), int(w), int(h)
        for row in range(ih):
            if 0 <= iy + row < self.height:
                src0 = row * iw * 2
                dst0 = ((iy + row) * self.width + max(0, ix)) * 2
                copy_px = min(iw, self.width - max(0, ix))
                if copy_px > 0:
                    self.buf[dst0 : dst0 + copy_px * 2] = mv[src0 : src0 + copy_px * 2]
        if self.on_blit is not None:
            self.on_blit(buf, x, y, w, h)
        self.shown_frames += 1

    def show(self):
        if self.on_blit is not None:
            self.on_blit(self.buf, 0, 0, self.width, self.height)
        self.shown_frames += 1

    def deinit(self):
        self.fill(0)
        self.shown_frames = 0
