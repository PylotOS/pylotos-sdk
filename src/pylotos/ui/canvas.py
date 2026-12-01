"""Adaptive `framebuf.RGB565` display canvas with dirty-band strip composition and UI primitives."""

import gc
import math
import time

import hal
from pylotos.ui import theme
from pylotos.ui.profile import DisplayProfile

try:
    import framebuf  # type: ignore
except ImportError:
    framebuf = None

_ticks_ms = getattr(time, "ticks_ms", lambda: int(time.monotonic() * 1000))
_ticks_diff = getattr(time, "ticks_diff", lambda a, b: a - b)

STRIP_HEIGHT = 16


def _hash_slice(buf, off, length):
    """Return a 32-bit FNV-1a hash of `buf[off : off + length]`."""
    fn = getattr(hal, "buf_hash", None)
    if fn is not None:
        return int(fn(buf, off, length))
    h = 2166136261
    mv = memoryview(buf)[off : off + length]
    for b in mv:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


class Canvas:
    """Resolution-adaptive RGB565 drawing surface backed by C DMA `hal.display_blit`.

    Uses a compact 16-row strip buffer on boards without PSRAM and a full-frame
    buffer when PSRAM is available. Exposes `profile` (`DisplayProfile`) and
    `palette` (`PALETTE_AVIATOR` or `PALETTE_MONO` for 1-bit SSD1306 OLEDs) plus
    band-safe dashboard primitives (`line`, `rrect`, `badge`, `gauge_arc`,
    `sparkline`, `text_scaled`).
    """

    def __init__(self, display_info=None):
        info = display_info if display_info is not None else (
            hal.display_info() if hasattr(hal, "display_info") else {"present": False}
        )
        self.profile = DisplayProfile.detect(info)
        self.present = bool(self.profile.present) and framebuf is not None
        self.width = self.profile.width
        self.height = self.profile.height
        self.controller = self.profile.controller
        self.compact = self.width < 180 or self.height < 160
        self._y_off = 0
        self._strip_h = min(STRIP_HEIGHT, self.height) if self.height > 0 else STRIP_HEIGHT
        self._band_h = self.height
        self.buf = None
        self._mv = None
        self.fb = None
        self._band_hashes = []
        self.frame_seq = 0
        self._last_draw_fn = None
        self._glyph_buf = None
        self._glyph_fb = None
        self.stats = {
            "frames": 0,
            "pushed": 0,
            "skipped": 0,
            "last_ms": 0,
            "band_h": 0,
            "strip_h": self._strip_h,
            "buf_bytes": 0,
        }

        if self.present and self.width > 0 and self.height > 0:
            gc.collect()
            full_bytes = self.width * self.height * 2
            has_psram = bool(hal.has_cap("psram")) if hasattr(hal, "has_cap") else False
            if has_psram:
                try:
                    self.buf = bytearray(full_bytes)
                    self._band_h = self.height
                except MemoryError:
                    self.buf = None
            if self.buf is None:
                self._band_h = self._strip_h
                self.buf = bytearray(self.width * self._band_h * 2)
            self._mv = memoryview(self.buf)
            self.fb = framebuf.FrameBuffer(
                self.buf, self.width, self._band_h, framebuf.RGB565
            )
            num_bands = (self.height + self._strip_h - 1) // self._strip_h
            self._band_hashes = [None] * num_bands
            self.stats["band_h"] = self._band_h
            self.stats["buf_bytes"] = len(self.buf)

    @property
    def palette(self):
        """Return active theme palette for this canvas profile."""
        return self.profile.palette

    @property
    def is_first_band(self):
        """Return True on the top band of a render pass (once per frame)."""
        return self._y_off == 0

    def invalidate(self):
        """Forget cached band hashes so the next render pushes every band."""
        for i in range(len(self._band_hashes)):
            self._band_hashes[i] = None

    def render(self, draw_fn, force=False):
        """Invoke `draw_fn(canvas)` and DMA-flush only changed 16-row bands."""
        if not self.present or self.fb is None:
            return
        self._last_draw_fn = draw_fn
        t0 = _ticks_ms()
        row_bytes = self.width * 2
        strip_h = self._strip_h
        pushed = 0
        skipped = 0

        if self._band_h == self.height:
            self._y_off = 0
            draw_fn(self)
            bi = 0
            y0 = 0
            while y0 < self.height:
                sh = min(strip_h, self.height - y0)
                off = y0 * row_bytes
                nbytes = sh * row_bytes
                h = _hash_slice(self.buf, off, nbytes)
                if force or self._band_hashes[bi] != h:
                    hal.display_blit(self._mv[off : off + nbytes], 0, y0, self.width, sh)
                    self._band_hashes[bi] = h
                    pushed += 1
                else:
                    skipped += 1
                y0 += strip_h
                bi += 1
        else:
            bi = 0
            y0 = 0
            while y0 < self.height:
                sh = min(self._band_h, self.height - y0)
                self._y_off = y0
                draw_fn(self)
                nbytes = sh * row_bytes
                h = _hash_slice(self.buf, 0, nbytes)
                if force or self._band_hashes[bi] != h:
                    hal.display_blit(self.buf, 0, y0, self.width, sh)
                    self._band_hashes[bi] = h
                    pushed += 1
                else:
                    skipped += 1
                y0 += self._band_h
                bi += 1
            self._y_off = 0

        self.stats["frames"] += 1
        self.stats["pushed"] += pushed
        self.stats["skipped"] += skipped
        self.stats["last_ms"] = max(0, _ticks_diff(_ticks_ms(), t0))
        if pushed > 0 or self.frame_seq == 0:
            self.frame_seq += 1

    def capture_bands(self, draw_fn, on_band):
        """Draw without LCD DMA writes and invoke `on_band(mv, x, y, w, h)` per band."""
        if not self.present or self.fb is None:
            return False
        row_bytes = self.width * 2
        strip_h = self._strip_h
        if self._band_h == self.height:
            self._y_off = 0
            draw_fn(self)
            y0 = 0
            while y0 < self.height:
                sh = min(strip_h, self.height - y0)
                off = y0 * row_bytes
                on_band(self._mv[off : off + sh * row_bytes], 0, y0, self.width, sh)
                y0 += strip_h
        else:
            y0 = 0
            while y0 < self.height:
                sh = min(self._band_h, self.height - y0)
                self._y_off = y0
                draw_fn(self)
                on_band(self._mv[0 : sh * row_bytes], 0, y0, self.width, sh)
                y0 += self._band_h
            self._y_off = 0
        return True

    def fill(self, col=None):
        """Fill the active frame/band with `col` (defaults to palette background)."""
        if self.fb is not None:
            self.fb.fill(self.palette["bg"] if col is None else col)

    def pixel(self, x, y, col):
        """Draw a single pixel clipped to the active strip band."""
        if self.fb is not None:
            ix = int(x)
            ry = int(y) - self._y_off
            if 0 <= ix < self.width and 0 <= ry < self._band_h:
                if hasattr(self.fb, "pixel"):
                    self.fb.pixel(ix, ry, col)
                else:
                    self.fb.fill_rect(ix, ry, 1, 1, col)

    def rect(self, x, y, w, h, col):
        """Draw a 1-pixel outline rectangle."""
        if self.fb is not None and w > 0 and h > 0:
            ry = int(y) - self._y_off
            if ry + h <= 0 or ry >= self._band_h:
                return
            self.fb.rect(int(x), ry, int(w), int(h), col)

    def fill_rect(self, x, y, w, h, col):
        """Draw a solid filled rectangle."""
        if self.fb is not None and w > 0 and h > 0:
            ry = int(y) - self._y_off
            if ry + h <= 0 or ry >= self._band_h:
                return
            self.fb.fill_rect(int(x), ry, int(w), int(h), col)

    def rrect(self, x, y, w, h, r, col, fill=False):
        """Draw a crisp rounded rectangle (band-safe, integer-only)."""
        if self.fb is None or w <= 0 or h <= 0:
            return
        x = int(x)
        y = int(y)
        w = int(w)
        h = int(h)
        if y - self._y_off + h <= 0 or y - self._y_off >= self._band_h:
            return
        r = max(0, min(int(r), w // 2, h // 2))
        if r <= 1:
            if fill:
                self.fill_rect(x, y, w, h, col)
            else:
                self.rect(x, y, w, h, col)
            return
        if fill:
            self.fill_rect(x + 1, y, w - 2, h, col)
            self.fill_rect(x, y + 1, w, h - 2, col)
        else:
            self.hline(x + 1, y, w - 2, col)
            self.hline(x + 1, y + h - 1, w - 2, col)
            self.vline(x, y + 1, h - 2, col)
            self.vline(x + w - 1, y + 1, h - 2, col)

    def hline(self, x, y, w, col):
        """Draw a 1-pixel horizontal line."""
        if self.fb is not None and w > 0:
            ry = int(y) - self._y_off
            if 0 <= ry < self._band_h:
                self.fb.hline(int(x), ry, int(w), col)

    def vline(self, x, y, h, col):
        """Draw a 1-pixel vertical line."""
        if self.fb is not None and h > 0:
            ry = int(y) - self._y_off
            if ry + h <= 0 or ry >= self._band_h:
                return
            self.fb.vline(int(x), ry, int(h), col)

    def line(self, x0, y0, x1, y1, col):
        """Draw a band-clipped Bresenham line."""
        if self.fb is None:
            return
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        lo_y = y0 if y0 < y1 else y1
        hi_y = y1 if y1 > y0 else y0
        if hi_y < self._y_off or lo_y >= self._y_off + self._band_h:
            return
        if hasattr(self.fb, "line"):
            self.fb.line(x0, y0 - self._y_off, x1, y1 - self._y_off, col)
            return
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.pixel(x0, y0, col)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def text(self, s, x, y, col=None, max_chars=0):
        """Draw 8x8 crisp monospace text, optionally truncating to `max_chars`."""
        if self.fb is None or not s:
            return
        ry = int(y) - self._y_off
        if ry + 8 <= 0 or ry >= self._band_h:
            return
        txt = str(s)
        if max_chars > 0 and len(txt) > max_chars:
            txt = txt[: max(1, max_chars - 1)] + "~"
        self.fb.text(txt, int(x), ry, self.palette["white"] if col is None else col)

    def text_scaled(self, s, x, y, col=None, scale=2, max_chars=0):
        """Draw crisp integer-scaled text (e.g., 2x = 16x16) using zero extra font ROM."""
        if self.fb is None or not s:
            return
        scale = max(1, int(scale))
        if scale == 1 or not hasattr(self.fb, "pixel"):
            self.text(s, x, y, col=col, max_chars=max_chars)
            return
        txt = str(s)
        if max_chars > 0 and len(txt) > max_chars:
            txt = txt[: max(1, max_chars - 1)] + "~"
        char_h = 8 * scale
        ry = int(y) - self._y_off
        if ry + char_h <= 0 or ry >= self._band_h:
            return
        if self._glyph_fb is None and framebuf is not None:
            self._glyph_buf = bytearray(8 * 8 * 2)
            self._glyph_fb = framebuf.FrameBuffer(self._glyph_buf, 8, 8, framebuf.RGB565)
        if self._glyph_fb is None or not hasattr(self._glyph_fb, "pixel"):
            self.text(txt, x, y, col=col)
            return
        fg = self.palette["white"] if col is None else col
        cx = int(x)
        for ch in txt:
            self._glyph_fb.fill(0)
            self._glyph_fb.text(ch, 0, 0, 0xFFFF)
            for gy in range(8):
                py = int(y) + gy * scale
                if py + scale <= self._y_off or py >= self._y_off + self._band_h:
                    continue
                for gx in range(8):
                    if self._glyph_fb.pixel(gx, gy):
                        self.fill_rect(cx + gx * scale, py, scale, scale, fg)
            cx += 8 * scale

    def text_center(self, s, y, col=None):
        """Draw horizontally centered 8x8 text inside the safe chord at row `y`."""
        txt = str(s)
        left, right = self.profile.safe_x_bounds(y, y + 8)
        avail_w = max(8, right - left)
        max_c = max(1, avail_w // 8)
        if len(txt) > max_c:
            txt = txt[: max(1, max_c - 1)] + "~"
        x = left + max(0, (avail_w - len(txt) * 8) // 2)
        self.text(txt, x, y, col)

    def measure_text(self, s, font="sm"):
        """Return `(width_px, height_px)` for proportional/RLE bitmap text."""
        from pylotos.ui import fonts

        return fonts.measure_text(s, font=font)

    def text_font(self, s, x, y, col=None, font="sm", max_width=0):
        """Draw proportional bitmap/RLE text (`'sm'`, `'md'`, `'lg'`, `'xl'`, or custom font)."""
        from pylotos.ui import fonts

        return fonts.draw_text(self, s, x, y, col=col, font=font, max_width=max_width)

    def icon(self, name, x, y, col=None, size=16):
        """Draw a monochrome 16x16 / 24x24 icon from the built-in icon atlas."""
        from pylotos.ui import icons

        return icons.draw_icon(self, name, x, y, col=col, size=size)

    def badge(self, s, x, y, fg=None, bg=None):
        """Draw a compact pill status badge and return its pixel width."""
        txt = str(s or "")
        w = len(txt) * 8 + 8
        h = 12
        bg_c = self.palette["surface"] if bg is None else bg
        fg_c = self.palette["accent"] if fg is None else fg
        if self.palette["mono"]:
            self.rect(x, y, w, h, theme.WHITE)
            self.text(txt, x + 4, y + 2, theme.WHITE)
        else:
            self.rrect(x, y, w, h, 2, bg_c, fill=True)
            self.rrect(x, y, w, h, 2, fg_c, fill=False)
            self.text(txt, x + 4, y + 2, fg_c)
        return w

    def progress_bar(self, x, y, w, h, pct, fg=None, bg=None):
        """Draw a clean bordered progress bar (`pct` in `0..100`)."""
        pct = max(0, min(100, int(pct)))
        fg_c = self.palette["accent"] if fg is None else fg
        bg_c = self.palette["surface"] if bg is None else bg
        self.fill_rect(x, y, w, h, bg_c)
        self.rect(x, y, w, h, self.palette["border"])
        inner_w = max(0, ((w - 2) * pct) // 100)
        if inner_w > 0:
            self.fill_rect(x + 1, y + 1, inner_w, max(1, h - 2), fg_c)

    def gauge_arc(self, cx, cy, r, pct, fg=None, bg=None):
        """Draw a 180-degree semi-circular dashboard gauge arc (band-safe)."""
        if self.fb is None or r < 6:
            return
        if (cy + 3) < self._y_off or (cy - r - 3) >= self._y_off + self._band_h:
            return
        pct = max(0, min(100, int(pct)))
        fg_c = self.palette["gold"] if fg is None else fg
        bg_c = self.palette["border"] if bg is None else bg
        steps = 20
        filled = (steps * pct) // 100
        prev_x = None
        prev_y = None
        for i in range(steps + 1):
            ang = math.pi * (1.0 - (i / float(steps)))
            px = int(cx + math.cos(ang) * r)
            py = int(cy - math.sin(ang) * r)
            if prev_x is not None:
                col = fg_c if i <= filled else bg_c
                self.line(prev_x, prev_y, px, py, col)
                if not self.palette["mono"]:
                    self.line(prev_x, prev_y + 1, px, py + 1, col)
            prev_x = px
            prev_y = py

    def sparkline(self, x, y, w, h, values, col=None):
        """Draw an auto-scaled polyline sparkline inside `(x, y, w, h)`."""
        if self.fb is None or w < 8 or h < 6 or not values:
            return
        if (y + h) < self._y_off or y >= self._y_off + self._band_h:
            return
        nums = []
        for v in values:
            try:
                nums.append(float(v))
            except Exception:
                pass
        if not nums:
            return
        c = self.palette["accent"] if col is None else col
        self.rect(x, y, w, h, self.palette["border"])
        mn = min(nums)
        mx = max(nums)
        span = (mx - mn) or 1.0
        n = len(nums)
        inner_w = max(1, w - 4)
        inner_h = max(1, h - 4)
        px0 = None
        py0 = None
        for i, val in enumerate(nums):
            px = x + 2 + ((i * inner_w) // max(1, n - 1)) if n > 1 else (x + w // 2)
            py = y + h - 2 - int(((val - mn) / span) * inner_h)
            if px0 is not None:
                self.line(px0, py0, px, py, c)
            else:
                self.pixel(px, py, c)
            px0 = px
            py0 = py
