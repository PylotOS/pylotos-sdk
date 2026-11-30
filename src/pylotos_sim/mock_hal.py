"""Pixel-accurate RGB565 / 1-bit OLED & 6-input board simulator for VS Code and pytest."""

from __future__ import annotations

import sys
import types
from dataclasses import dataclass, field
from typing import Any

BOARD_PRESETS: dict[str, dict[str, Any]] = {
    "m5stack_cardputer_adv": {
        "board_name": "M5Stack Cardputer ADV",
        "chip": "esp32s3",
        "width": 240,
        "height": 135,
        "controller": "ST7789V2",
        "color_mode": "rgb565",
        "shape": "rect",
        "psram": False,
        "input": {"keyboard": True, "touch": False, "encoder": False, "trackball": False, "buttons": 1, "single_btn": False},
    },
    "m5stack_core2": {
        "board_name": "M5Stack Core2",
        "chip": "esp32",
        "width": 320,
        "height": 240,
        "controller": "ILI9342C",
        "color_mode": "rgb565",
        "shape": "rect",
        "psram": True,
        "input": {"keyboard": False, "touch": True, "encoder": False, "trackball": False, "buttons": 0, "single_btn": False},
    },
    "m5stack_dial": {
        "board_name": "M5Stack Dial",
        "chip": "esp32s3",
        "width": 240,
        "height": 240,
        "controller": "GC9A01",
        "color_mode": "rgb565",
        "shape": "round",
        "psram": False,
        "input": {"keyboard": False, "touch": True, "encoder": True, "trackball": False, "buttons": 1, "single_btn": False},
    },
    "m5stack_atoms3": {
        "board_name": "M5Stack AtomS3",
        "chip": "esp32s3",
        "width": 128,
        "height": 128,
        "controller": "GC9107",
        "color_mode": "rgb565",
        "shape": "rect",
        "psram": False,
        "input": {"keyboard": False, "touch": False, "encoder": False, "trackball": False, "buttons": 1, "single_btn": True},
    },
    "m5stack_stickc_plus2": {
        "board_name": "M5Stack StickC Plus2",
        "chip": "esp32",
        "width": 135,
        "height": 240,
        "controller": "ST7789V2",
        "color_mode": "rgb565",
        "shape": "rect",
        "psram": True,
        "input": {"keyboard": False, "touch": False, "encoder": False, "trackball": False, "buttons": 3, "single_btn": False},
    },
    "heltec_wifi_lora_32_v3": {
        "board_name": "Heltec WiFi LoRa 32 V3",
        "chip": "esp32s3",
        "width": 128,
        "height": 64,
        "controller": "SSD1306",
        "color_mode": "mono",
        "shape": "rect",
        "psram": False,
        "input": {"keyboard": False, "touch": False, "encoder": False, "trackball": False, "buttons": 1, "single_btn": True},
    },
    "generic_esp32c3_oled_042": {
        "board_name": "ESP32-C3 0.42 OLED",
        "chip": "esp32c3",
        "width": 72,
        "height": 40,
        "controller": "SSD1306",
        "color_mode": "mono",
        "shape": "rect",
        "psram": False,
        "input": {"keyboard": False, "touch": False, "encoder": False, "trackball": False, "buttons": 1, "single_btn": True},
    },
    "m5stack_nanoc6": {
        "board_name": "M5Stack NanoC6 (Headless)",
        "chip": "esp32c6",
        "width": 0,
        "height": 0,
        "controller": "NONE",
        "color_mode": "none",
        "shape": "rect",
        "psram": False,
        "input": {"keyboard": False, "touch": False, "encoder": False, "trackball": False, "buttons": 1, "single_btn": True},
    },
}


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

    def text(self, s: str, x: int, y: int, c: int = 0xFFFF) -> None:
        self.text_calls.append((str(s), int(x), int(y), int(c)))
        # Draw a minimal 6x6 block glyph signature so pixel checks & screenshots see crisp text
        for ci, ch in enumerate(str(s)):
            if ch != " ":
                gx = int(x) + ci * 8
                self.fill_rect(gx + 1, int(y) + 1, 5, 6, c)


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
    caps = ["wifi", "ble"]
    if w > 0 and h > 0:
        caps.append("display")
    if preset.get("psram"):
        caps.append("psram")
    if inp.get("keyboard"):
        caps.append("keyboard")
    if inp.get("touch"):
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
    hal_mod.display_backlight = lambda _p: None
    hal_mod.input_poll = lambda: env.input_queue.pop(0) if env.input_queue else None
    hal_mod.boot_btn_pressed = lambda: False
    hal_mod.beep = lambda f=880, ms=45, v=40: env.beeps.append((f, ms, v))
    hal_mod.power_status = lambda: {"present": True, "battery_mv": 4050, "battery_pct": 88, "charging": False}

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
