"""Pixel-accurate RGB565 / 1-bit OLED / Round GC9A01 & 6-input 30-board simulator (`pylotos_sim.mock_hal`)."""

from __future__ import annotations

import struct
import sys
import types
import zlib
from dataclasses import dataclass, field
from typing import Any

from pylotos_sim.boards import BOARD_PRESETS
from pylotos_sim.font8x8 import draw_char_8x8


def _png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(payload, zlib.crc32(chunk_type)) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", crc)


def encode_png(width: int, height: int, rgb24: bytes) -> bytes:
    """Encode an RGB888 buffer into a valid standard PNG byte stream (pure stdlib)."""
    row_bytes = width * 3
    raw = bytearray((row_bytes + 1) * height)
    dst = 0
    for y in range(height):
        raw[dst] = 0
        dst += 1
        src = y * row_bytes
        raw[dst : dst + row_bytes] = rgb24[src : src + row_bytes]
        dst += row_bytes
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


class SimFrameBuffer:
    """In-memory RGB565 FrameBuffer matching MicroPython's `framebuf.FrameBuffer`."""

    def __init__(self, buf: bytearray, width: int, height: int, fmt: int) -> None:
        self.buf = buf
        self.w = width
        self.h = height
        self.fmt = fmt
        self.text_calls: list[tuple[str, int, int, int]] = []

    def _set_px(self, x: int, y: int, c: int) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            off = (y * self.w + x) * 2
            self.buf[off] = c & 0xFF
            self.buf[off + 1] = (c >> 8) & 0xFF

    def pixel(self, x: int, y: int, c: int | None = None) -> int | None:
        if c is None:
            if 0 <= x < self.w and 0 <= y < self.h:
                off = (y * self.w + x) * 2
                return self.buf[off] | (self.buf[off + 1] << 8)
            return 0
        self._set_px(int(x), int(y), int(c))
        return None

    def fill(self, c: int) -> None:
        lo = c & 0xFF
        hi = (c >> 8) & 0xFF
        pair = bytes((lo, hi))
        self.buf[: self.w * self.h * 2] = pair * (self.w * self.h)

    def fill_rect(self, x: int, y: int, w: int, h: int, c: int) -> None:
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.w, int(x) + int(w))
        y1 = min(self.h, int(y) + int(h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes((c & 0xFF, (c >> 8) & 0xFF)) * (x1 - x0)
        for py in range(y0, y1):
            off = (py * self.w + x0) * 2
            self.buf[off : off + len(row)] = row

    def rect(self, x: int, y: int, w: int, h: int, c: int) -> None:
        self.hline(x, y, w, c)
        self.hline(x, y + h - 1, w, c)
        self.vline(x, y, h, c)
        self.vline(x + w - 1, y, h, c)

    def hline(self, x: int, y: int, w: int, c: int) -> None:
        self.fill_rect(x, y, w, 1, c)

    def vline(self, x: int, y: int, h: int, c: int) -> None:
        self.fill_rect(x, y, 1, h, c)

    def line(self, x0: int, y0: int, x1: int, y1: int, c: int) -> None:
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self._set_px(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def text(self, s: str, x: int, y: int, c: int = 0xFFFF) -> None:
        txt = str(s)
        ix, iy, ic = int(x), int(y), int(c)
        self.text_calls.append((txt, ix, iy, ic))
        for ci, ch in enumerate(txt):
            draw_char_8x8(self._set_px, ch, ix + ci * 8, iy, ic)


@dataclass
class SimEnvironment:
    """Simulated ESP32 display framebuffer, input event queue, and UI publication capture."""

    board_id: str
    preset: dict[str, Any]
    screen: bytearray = field(default_factory=bytearray)
    input_queue: list[tuple[int, int, str, int, int, int]] = field(default_factory=list)
    blits: list[tuple[int, int, int, int]] = field(default_factory=list)
    beeps: list[tuple[int, int, int]] = field(default_factory=list)
    published_ui: list[tuple[int, bytes]] = field(default_factory=list)
    backlight: int = 85
    display_sleeping: bool = False

    def __post_init__(self) -> None:
        w = int(self.preset["width"])
        h = int(self.preset["height"])
        self.screen = bytearray(w * h * 2) if (w > 0 and h > 0) else bytearray()

    def pixel_at(self, x: int, y: int) -> int:
        w = int(self.preset["width"])
        off = (y * w + x) * 2
        return self.screen[off] | (self.screen[off + 1] << 8)

    def is_oled_lit(self, x: int, y: int) -> bool:
        """Match exact `panel_mipi_spi.c` `rgb565_is_lit` threshold (`> 56`)."""
        px = self.pixel_at(x, y)
        r5 = (px >> 11) & 0x1F
        g6 = (px >> 5) & 0x3F
        b5 = px & 0x1F
        return (r5 * 2 + g6 + b5 * 2) > 56

    def to_rgb24(self, *, apply_mono: bool = True, apply_round_mask: bool = True) -> bytes:
        """Convert the simulated RGB565 screen buffer into RGB888 matching physical hardware."""
        w = int(self.preset["width"])
        h = int(self.preset["height"])
        if w <= 0 or h <= 0:
            return b""
        is_mono = apply_mono and self.preset.get("color_mode") == "mono"
        is_round = apply_round_mask and self.preset.get("shape") == "round"
        cx = w / 2.0
        cy = h / 2.0
        r2 = (min(w, h) / 2.0) ** 2

        out = bytearray(w * h * 3)
        scr = self.screen
        for y in range(h):
            dy2 = (y + 0.5 - cy) ** 2 if is_round else 0.0
            row_px = y * w
            for x in range(w):
                dst = (row_px + x) * 3
                if is_round and ((x + 0.5 - cx) ** 2 + dy2) > r2:
                    continue  # black mask outside circular GC9A01 glass
                off = (row_px + x) * 2
                px = scr[off] | (scr[off + 1] << 8)
                r5 = (px >> 11) & 0x1F
                g6 = (px >> 5) & 0x3F
                b5 = px & 0x1F
                if is_mono:
                    if (r5 * 2 + g6 + b5 * 2) > 56:
                        # Crisp cyan-white SSD1306 OLED phosphor
                        out[dst] = 224
                        out[dst + 1] = 247
                        out[dst + 2] = 255
                else:
                    out[dst] = (r5 << 3) | (r5 >> 2)
                    out[dst + 1] = (g6 << 2) | (g6 >> 4)
                    out[dst + 2] = (b5 << 3) | (b5 >> 2)
        return bytes(out)

    def to_png(self, *, apply_mono: bool = True, apply_round_mask: bool = True) -> bytes:
        """Export the live simulated display framebuffer as a valid PNG byte string."""
        w = int(self.preset["width"])
        h = int(self.preset["height"])
        if w <= 0 or h <= 0:
            # Render a clean 240x80 headless status placeholder PNG
            bg = bytes((11, 17, 32)) * (240 * 80)
            return encode_png(240, 80, bg)
        return encode_png(w, h, self.to_rgb24(apply_mono=apply_mono, apply_round_mask=apply_round_mask))

    def push_key(self, code: int, ch: str = "") -> None:
        self.input_queue.append((1, code, ch, 0, 0, 0))

    def push_touch(self, etype: int, x: int, y: int, code: int = 0x0D) -> None:
        self.input_queue.append((etype, code, "", 0, x, y))


def install_sim(board_id: str = "m5stack_cardputer_adv") -> SimEnvironment:
    """Register simulated `hal`, `framebuf`, and `sys_web` modules in `sys.modules`."""
    if board_id not in BOARD_PRESETS:
        raise ValueError(f"Unknown board preset: {board_id!r}. Available: {sorted(BOARD_PRESETS)}")
    preset = BOARD_PRESETS[board_id]
    env = SimEnvironment(board_id=board_id, preset=preset)

    w = int(preset["width"])
    h = int(preset["height"])
    inp = dict(preset["input"])
    caps = list(preset.get("caps") or ["wifi", "ble"])
    if w > 0 and h > 0 and "display" not in caps:
        caps.append("display")
    if preset.get("psram") and "psram" not in caps:
        caps.append("psram")
    if inp.get("keyboard") and "keyboard" not in caps:
        caps.append("keyboard")
    if inp.get("touch") and "touch" not in caps:
        caps.append("touch")

    hal_mod = types.ModuleType("hal")
    hal_mod.board_info = lambda: {
        "board_id": board_id,
        "board_name": preset["board_name"],
        "chip": preset["chip"],
        "hw_revision": "sim",
        "kernel_version": "0.1.0-sim",
        "caps": list(caps),
    }
    hal_mod.has_cap = lambda c: c in caps
    hal_mod.display_info = lambda: {
        "present": w > 0 and h > 0,
        "controller": preset["controller"],
        "width": w,
        "height": h,
        "color_mode": preset["color_mode"],
        "shape": preset["shape"],
    }
    hal_mod.input_info = lambda: dict(inp)

    def _blit(buf, x, y, bw, bh):
        env.blits.append((x, y, bw, bh))
        mv = memoryview(buf)
        for row in range(bh):
            src_off = row * bw * 2
            dst_off = ((y + row) * w + x) * 2
            env.screen[dst_off : dst_off + bw * 2] = mv[src_off : src_off + bw * 2]

    hal_mod.display_blit = _blit
    hal_mod.display_fill = lambda _c: None
    hal_mod.display_backlight = lambda pct: setattr(env, "backlight", int(pct))
    hal_mod.display_sleep = lambda en=True: (setattr(env, "display_sleeping", bool(en)) or True)
    hal_mod.input_poll = lambda: env.input_queue.pop(0) if env.input_queue else None
    hal_mod.boot_btn_pressed = lambda: False
    hal_mod.beep = lambda f=880, ms=45, v=40: env.beeps.append((f, ms, v))
    hal_mod.power_status = lambda: {"present": True, "battery_mv": 4050, "battery_pct": 88, "charging": False}
    hal_mod.mem_info = lambda: {
        "heap_free_bytes": 196 * 1024,
        "heap_min_free_bytes": 160 * 1024,
        "psram_free_bytes": (6 * 1024 * 1024) if preset.get("psram") else 0,
    }
    hal_mod.describe = lambda: {**hal_mod.board_info(), "display": hal_mod.display_info(), "memory": hal_mod.mem_info()}
    hal_mod.pm_configure = lambda max_mhz=240, min_mhz=80, light_sleep=False: True
    hal_mod.pm_locks = lambda: {"enabled": True, "locks": []}
    hal_mod.coredump_info = lambda: {"enabled": False, "present": False, "size": 0}

    fb_mod = types.ModuleType("framebuf")
    fb_mod.RGB565 = 1
    fb_mod.FrameBuffer = SimFrameBuffer

    sys_web_mod = types.ModuleType("sys_web")
    sys_web_mod.publish_ui = lambda rev, raw: (env.published_ui.append((rev, bytes(raw))) is None)
    sys_web_mod.poll_event = lambda: None

    sys.modules["hal"] = hal_mod
    sys.modules["framebuf"] = fb_mod
    sys.modules["sys_web"] = sys_web_mod
    return env
