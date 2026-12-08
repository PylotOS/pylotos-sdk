"""Pixel-accurate RGB565 / 1-bit OLED / Round GC9A01 & 6-input 30-board simulator (`pylotos_sim.mock_hal`)."""

from __future__ import annotations

import struct
import sys
import types
import zlib
from collections.abc import Callable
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
class VirtualHardwareState:
    """Simulated virtual peripherals, I2C bus responders, and 25Hz telemetry batching."""

    i2c_devices: dict[int, dict[int, bytes]] = field(
        default_factory=lambda: {
            0: {
                0x28: b"\x00",
                0x38: b"\x00",
                0x3C: b"\x00",
                0x44: b"\x67\x00\x00\x78\x00\x00",
                0x51: b"\x00",
                0x5F: b"\x00",
                0x70: b"\x00",
                0x76: b"\x55\x00\x00\x20\x00\x00\x30\x00",
            },
            1: {
                0x3C: b"\x00",
                0x43: b"\x00",
                0x44: b"\x67\x00\x00\x78\x00\x00",
                0x51: b"\x00",
                0x5F: b"\x00",
                0x70: b"\x00",
                0x76: b"\x55\x00\x00\x20\x00\x00\x30\x00",
            },
        }
    )
    i2c_bus_pins: dict[int, tuple[int, int, int]] = field(default_factory=dict)
    mux_channel: int = 0
    _pending_telemetry: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)
    _last_flush_ms: int = -1000

    def record_telemetry(
        self, alias: str, kind: str, value: Any, now_ms: int | None = None
    ) -> None:
        ts = int(now_ms) if now_ms is not None else 0
        self._pending_telemetry[(str(alias), str(kind))] = {
            "alias": str(alias),
            "kind": str(kind),
            "value": value,
            "ts_ms": ts,
        }

    def drain_telemetry(
        self, now_ms: int | None = None, *, min_interval_ms: int = 40, force: bool = False
    ) -> list[dict[str, Any]]:
        ts = int(now_ms) if now_ms is not None else (self._last_flush_ms + min_interval_ms)
        if not force and (ts - self._last_flush_ms) < min_interval_ms:
            return []
        if not self._pending_telemetry:
            return []
        out = list(self._pending_telemetry.values())
        self._pending_telemetry.clear()
        self._last_flush_ms = ts
        return out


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
    virtual_hw: VirtualHardwareState = field(default_factory=VirtualHardwareState)
    backlight: int = 85
    display_sleeping: bool = False

    def __post_init__(self) -> None:
        self._orig_preset = dict(self.preset)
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


_BUILTIN_OVERLAYS: dict[str, dict[str, str]] = {
    "cardputer_adv_cap_lora1262": {
        "id": "cardputer_adv_cap_lora1262",
        "name": "Cardputer ADV Cap LoRa-1262",
        "subsystem": "rf",
        "driver": "sx1262",
        "port": "ext_cap",
    },
    "grove_nfc_ws1850s": {
        "id": "grove_nfc_ws1850s",
        "name": "M5Stack RFID2 Unit (WS1850S)",
        "subsystem": "nfc",
        "driver": "ws1850s",
        "port": "grove_a",
    },
    "grove_gnss_uart": {
        "id": "grove_gnss_uart",
        "name": "Grove GPS/GNSS Unit",
        "subsystem": "gnss",
        "driver": "uart_gnss",
        "port": "grove_a",
    },
    "m5stack_lan_w5500": {
        "id": "m5stack_lan_w5500",
        "name": "M5Stack LAN Base/Module (W5500 SPI Ethernet)",
        "subsystem": "eth",
        "driver": "w5500",
        "port": "mbus",
    },
    "grove_can_twai": {
        "id": "grove_can_twai",
        "name": "M5Stack CAN Unit (Native TWAI Transceiver)",
        "subsystem": "can",
        "driver": "twai",
        "port": "grove_b",
    },
    "grove_rs485_unit": {
        "id": "grove_rs485_unit",
        "name": "M5Stack RS485 Unit (Hardware DE/RE Half-Duplex)",
        "subsystem": "rs485",
        "driver": "uart_rs485",
        "port": "grove_c",
    },
}


def _modbus_crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xA001) if (crc & 1) else (crc >> 1)
    return crc & 0xFFFF


def _modbus_rtu_frame(uid: int, fc: int, pdu: bytes) -> bytes:
    body = bytes((uid & 0xFF, fc & 0xFF)) + bytes(pdu)
    return body + struct.pack("<H", _modbus_crc16(body))


def _mk_sub(name: str, attrs: dict[str, Any]) -> types.ModuleType:
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    return m


def _derive_caps(preset: dict[str, Any], inp: dict[str, Any]) -> list[str]:
    w = int(preset["width"])
    h = int(preset["height"])
    caps = list(preset.get("caps") or ["wifi", "ble"])
    for flag, cap in (
        (w > 0 and h > 0, "display"),
        (bool(preset.get("psram")), "psram"),
        (bool(inp.get("keyboard")), "keyboard"),
        (bool(inp.get("touch")), "touch"),
    ):
        if flag and cap not in caps:
            caps.append(cap)
    return caps


def _new_sim_state() -> dict[str, Any]:
    return {
        "region": "EU868",
        "freq_hz": 868100000,
        "power_dbm": 14,
        "params": {"sf": 7, "bw_hz": 125000, "cr": 1},
        "rf_queue": [],
        "espnow_queue": [],
        "nfc_tags": [b"\x04\xab\xcd\x12"],
        "ir_tx": [],
        "gnss_fix": {
            "valid": True,
            "quality": 2,
            "sats": 8,
            "lat_e7": 474979120,
            "lon_e7": 190402350,
            "alt_mm": 102000,
        },
        "z_queue": [],
        "audio_open": False,
        "audio_buf": bytearray(),
        "ulp_shared": [0] * 16,
        "can_queue": [],
        "can_active": False,
        "can_driver": "none",
        "can_filter": (0, 0),
        "can_tx_count": 0,
        "can_rx_total": 0,
        "can_bus_off": 0,
        "rs485_active": False,
        "rs485_queue": bytearray(),
        "rs485_tx_bytes": 0,
        "rs485_rx_bytes": 0,
        "rs485_breaks": 0,
        "net_ifaces": {
            "eth_spi": {"present": False, "link_up": False, "has_ip": False, "priority": 100, "ip": "0.0.0.0", "bridge_allowed": True},
            "eth_rmii": {"present": False, "link_up": False, "has_ip": False, "priority": 90, "ip": "0.0.0.0", "bridge_allowed": True},
            "usb_ncm": {"present": False, "link_up": False, "has_ip": False, "priority": 80, "ip": "0.0.0.0", "bridge_allowed": True},
            "wifi_sta": {"present": True, "link_up": True, "has_ip": True, "priority": 50, "ip": "192.168.1.42", "bridge_allowed": True},
            "ppp_uart": {"present": False, "link_up": False, "has_ip": False, "priority": 20, "ip": "0.0.0.0", "bridge_allowed": True},
        },
        "failover_count": 0,
        "last_route": "wifi_sta",
        "app_handles": 0,
    }


def _attach_core_hal(
    hal_mod: types.ModuleType,
    env: SimEnvironment,
    caps: list[str],
    inp: dict[str, Any],
) -> None:
    preset = env.preset

    hal_mod.board_info = lambda: {  # type: ignore[attr-defined]
        "board_id": env.board_id,
        "board_name": preset["board_name"],
        "chip": preset["chip"],
        "hw_revision": "sim",
        "kernel_version": "0.1.0-sim",
        "caps": list(caps),
    }
    hal_mod.has_cap = lambda c: c in caps  # type: ignore[attr-defined]
    def _display_info():
        p = env.preset
        cw = int(p["width"])
        ch = int(p["height"])
        return {
            "present": cw > 0 and ch > 0,
            "controller": p["controller"],
            "width": cw,
            "height": ch,
            "color_mode": p["color_mode"],
            "shape": p["shape"],
        }

    hal_mod.display_info = _display_info  # type: ignore[attr-defined]
    hal_mod.input_info = lambda: dict(inp)  # type: ignore[attr-defined]

    def _blit(buf, x, y, bw, bh):
        cw = int(env.preset["width"])
        env.blits.append((x, y, bw, bh))
        mv = memoryview(buf)
        for row in range(bh):
            src_off = row * bw * 2
            dst_off = ((y + row) * cw + x) * 2
            env.screen[dst_off : dst_off + bw * 2] = mv[src_off : src_off + bw * 2]

    def _display_attach(
        controller: str,
        width: int,
        height: int,
        *,
        color_mode: str = "mono",
        shape: str = "rect",
        bus: str = "i2c",
        addr: int = 0x3C,
        **_extra: Any,
    ) -> bool:
        _ = (bus, addr)
        env.preset = {
            **env.preset,
            "width": int(width),
            "height": int(height),
            "color_mode": color_mode,
            "shape": shape,
            "controller": controller,
        }
        env.screen = bytearray(int(width) * int(height) * 2)
        return True

    def _display_detach() -> bool:
        env.preset = dict(env._orig_preset)
        ow = int(env.preset["width"])
        oh = int(env.preset["height"])
        env.screen = bytearray(ow * oh * 2) if (ow > 0 and oh > 0) else bytearray()
        return True

    hal_mod.display_blit = _blit  # type: ignore[attr-defined]
    hal_mod.display_attach = _display_attach  # type: ignore[attr-defined]
    hal_mod.display_detach = _display_detach  # type: ignore[attr-defined]
    hal_mod.display_fill = lambda _c: None  # type: ignore[attr-defined]
    hal_mod.display_backlight = lambda pct: setattr(env, "backlight", int(pct))  # type: ignore[attr-defined]
    hal_mod.display_sleep = lambda en=True: (setattr(env, "display_sleeping", bool(en)) or True)  # type: ignore[attr-defined]
    hal_mod.input_poll = lambda: env.input_queue.pop(0) if env.input_queue else None  # type: ignore[attr-defined]
    hal_mod.boot_btn_pressed = lambda: False  # type: ignore[attr-defined]
    hal_mod.beep = lambda f=880, ms=45, v=40: env.beeps.append((f, ms, v))  # type: ignore[attr-defined]
    hal_mod.power_status = lambda: {"present": True, "battery_mv": 4050, "battery_pct": 88, "charging": False}  # type: ignore[attr-defined]
    hal_mod.mem_info = lambda: {  # type: ignore[attr-defined]
        "heap_free_bytes": 196 * 1024,
        "heap_min_free_bytes": 160 * 1024,
        "psram_free_bytes": (6 * 1024 * 1024) if env.preset.get("psram") else 0,
    }
    hal_mod.pm_configure = lambda max_mhz=240, min_mhz=80, light_sleep=False: {  # type: ignore[attr-defined]
        "max_mhz": int(max_mhz or 240),
        "min_mhz": int(min_mhz or 80),
        "light_sleep": bool(light_sleep),
    }
    hal_mod.pm_locks = lambda dump=False: {"enabled": True, "locks": []}  # type: ignore[attr-defined]
    hal_mod.light_sleep = lambda ms=100: int(ms)  # type: ignore[attr-defined]
    hal_mod.deep_sleep = lambda ms=0: None  # type: ignore[attr-defined]
    hal_mod.vibrate = lambda pct=50, duration_ms=40: True  # type: ignore[attr-defined]
    hal_mod.coredump_info = lambda: {"enabled": True, "present": False, "size": 0, "format": "elf"}  # type: ignore[attr-defined]
    hal_mod.coredump_read = lambda offset=0, length=64: b""  # type: ignore[attr-defined]
    hal_mod.coredump_erase = lambda: True  # type: ignore[attr-defined]
    hal_mod.sd_init = lambda freq_khz=16000: {"mounted": True, "size_mb": 16384}  # type: ignore[attr-defined]
    hal_mod.sd_info = lambda: {"present": "sdcard" in caps, "mounted": "sdcard" in caps, "size_mb": 16384}  # type: ignore[attr-defined]
    hal_mod.mdns_start = lambda hostname, instance_name=None, services=None: True  # type: ignore[attr-defined]
    hal_mod.mdns_stop = lambda: True  # type: ignore[attr-defined]

    def _board_i2c_buses() -> list[dict[str, Any]]:
        bid = env.board_id
        if bid == "m5stack_cores3":
            return [
                {"port": 0, "sda": 12, "scl": 11, "initialized_at_boot": True},
                {"port": 1, "sda": 2, "scl": 1, "initialized_at_boot": False},
            ]
        if bid == "m5stack_core2":
            return [
                {"port": 0, "sda": 21, "scl": 22, "initialized_at_boot": True},
                {"port": 1, "sda": 32, "scl": 33, "initialized_at_boot": False},
            ]
        if bid == "m5stack_cardputer_adv":
            return [
                {"port": 0, "sda": 8, "scl": 9, "initialized_at_boot": True},
                {"port": 1, "sda": 2, "scl": 1, "initialized_at_boot": False},
            ]
        if bid == "m5stack_dial":
            return [
                {"port": 0, "sda": 11, "scl": 12, "initialized_at_boot": True},
                {"port": 1, "sda": 13, "scl": 15, "initialized_at_boot": False},
            ]
        if bid == "seeed_xiao_esp32s3":
            return [{"port": 1, "sda": 5, "scl": 6, "initialized_at_boot": False}]
        return [{"port": 0, "sda": 21, "scl": 22, "initialized_at_boot": False}]

    hal_mod.bus_info = lambda: {"i2c_buses": _board_i2c_buses()}  # type: ignore[attr-defined]

    def _i2c_init(port=0, sda=-1, scl=-1, freq=400000):
        env.virtual_hw.i2c_bus_pins[int(port)] = (int(sda), int(scl), int(freq))
        return True

    def _i2c_scan(port=0):
        devs = env.virtual_hw.i2c_devices.get(int(port), {})
        return sorted(devs.keys())

    def _i2c_writeto(port, addr, buf):
        p, a = int(port), int(addr)
        raw = bytes(buf)
        if a == 0x70 and len(raw) >= 1:
            env.virtual_hw.mux_channel = raw[0]
        env.virtual_hw.i2c_devices.setdefault(p, {})[a] = raw
        return len(raw)

    def _i2c_readfrom(port, addr, nbytes):
        p, a, n = int(port), int(addr), int(nbytes)
        val = env.virtual_hw.i2c_devices.get(p, {}).get(a, b"")
        return (val + b"\x00" * n)[:n]

    def _i2c_writeto_mem(port, addr, reg, buf):
        _ = reg
        return _i2c_writeto(port, addr, buf)

    def _i2c_readfrom_mem(port, addr, reg, nbytes):
        p, a, r, n = int(port), int(addr), int(reg), int(nbytes)
        if a == 0x76 and r == 0xD0:
            return b"\x60"[:n]
        return _i2c_readfrom(p, a, n)

    hal_mod.i2c_init = _i2c_init  # type: ignore[attr-defined]
    hal_mod.i2c_recover = lambda port=0: True  # type: ignore[attr-defined]
    hal_mod.i2c_scan = _i2c_scan  # type: ignore[attr-defined]
    hal_mod.i2c_writeto = _i2c_writeto  # type: ignore[attr-defined]
    hal_mod.i2c_readfrom = _i2c_readfrom  # type: ignore[attr-defined]
    hal_mod.i2c_writeto_mem = _i2c_writeto_mem  # type: ignore[attr-defined]
    hal_mod.i2c_readfrom_mem = _i2c_readfrom_mem  # type: ignore[attr-defined]


def _attach_net_hal(
    hal_mod: types.ModuleType,
    preset: dict[str, Any],
    sim_w: dict[str, Any],
) -> Callable[[], str]:
    def _active_route() -> str:
        best_name = "none"
        best_prio = -1
        for nm, st in sim_w["net_ifaces"].items():
            if st["present"] and st["link_up"] and st["has_ip"] and st["priority"] > best_prio:
                best_prio = st["priority"]
                best_name = nm
        if best_name != sim_w["last_route"] and sim_w["last_route"] != "none" and best_name != "none":
            sim_w["failover_count"] += 1
        sim_w["last_route"] = best_name
        return best_name

    def _net_attach_eth(driver="w5500", **kw):
        is_rmii = driver in ("lan8720", "ip101", "rtl8201", "dp83848", "ksz8041")
        if is_rmii and preset["chip"] != "esp32":
            raise OSError(95, "RMII EMAC requires classic esp32")
        st = sim_w["net_ifaces"]["eth_rmii" if is_rmii else "eth_spi"]
        st["present"] = st["link_up"] = st["has_ip"] = True
        st["ip"] = "10.10.0.25" if kw.get("dhcp", True) else st["ip"]
        _active_route()
        return True

    def _net_detach_eth():
        for key in ("eth_spi", "eth_rmii"):
            st = sim_w["net_ifaces"][key]
            st["present"] = st["link_up"] = st["has_ip"] = False
            st["ip"] = "0.0.0.0"
        _active_route()
        return True

    def _net_attach_usb_ncm():
        if preset["chip"] != "esp32s3":
            raise OSError(95, "USB-NCM requires esp32s3 USB-OTG")
        st = sim_w["net_ifaces"]["usb_ncm"]
        st["present"] = st["link_up"] = st["has_ip"] = True
        st["ip"] = "192.168.7.2"
        _active_route()
        return True

    def _net_set_priority(iface, prio):
        if iface not in sim_w["net_ifaces"]:
            raise ValueError(f"unknown net interface: {iface}")
        sim_w["net_ifaces"][iface]["priority"] = int(prio)
        _active_route()
        return True

    def _net_set_bridge_ifaces(ifaces):
        allowed = set(ifaces)
        for nm, st in sim_w["net_ifaces"].items():
            st["bridge_allowed"] = nm in allowed
        return True

    def _net_set_static_ip(iface, ipv4, netmask, gateway):
        _ = (netmask, gateway)
        if iface not in sim_w["net_ifaces"]:
            raise ValueError(f"unknown net interface: {iface}")
        st = sim_w["net_ifaces"][iface]
        st["ip"] = str(ipv4)
        st["has_ip"] = bool(ipv4 and ipv4 != "0.0.0.0")
        _active_route()
        return True

    hal_mod.net = _mk_sub(  # type: ignore[attr-defined]
        "hal.net",
        {
            "coex": lambda _p="balance": True,
            "twt": lambda _en=True, _w=1000, _m=10: True,
            "status": lambda: {
                "owner": "os",
                "wifi6_twt": preset["chip"] == "esp32c6",
                "coex": True,
                "active_route": _active_route(),
            },
            "attach_eth": _net_attach_eth,
            "detach_eth": _net_detach_eth,
            "attach_usb_ncm": _net_attach_usb_ncm,
            "set_priority": _net_set_priority,
            "set_bridge_ifaces": _net_set_bridge_ifaces,
            "set_static_ip": _net_set_static_ip,
            "interfaces": lambda: {k: dict(v) for k, v in sim_w["net_ifaces"].items()},
            "active_route": _active_route,
        },
    )
    return _active_route


def _attach_wireless_hal(
    hal_mod: types.ModuleType,
    preset: dict[str, Any],
    sim_w: dict[str, Any],
) -> None:
    def _rf_send(data, _to=2000):
        b = bytes(data)
        sim_w["rf_queue"].append((b, -42, 9))
        return len(b)

    def _rf_recv_into(buf, meta=None):
        if not sim_w["rf_queue"]:
            return 0
        pkt, rssi, snr = sim_w["rf_queue"].pop(0)
        n = min(len(pkt), len(buf))
        buf[:n] = pkt[:n]
        if isinstance(meta, dict):
            meta["rssi"] = rssi
            meta["snr"] = snr
        return n

    def _rf_set_freq(hz):
        if sim_w["region"] == "EU868" and not (863000000 <= hz <= 870000000):
            raise OSError(1, "EU868 frequency out of band")
        sim_w["freq_hz"] = int(hz)
        return True

    def _espnow_send(mac, data):
        b = bytes(data)
        sim_w["espnow_queue"].append((bytes(mac), b, -38))
        return len(b)

    def _espnow_recv_into(buf, meta=None):
        if not sim_w["espnow_queue"]:
            return 0
        src, pkt, rssi = sim_w["espnow_queue"].pop(0)
        n = min(len(pkt), len(buf))
        buf[:n] = pkt[:n]
        if isinstance(meta, dict):
            meta["src"] = src
            meta["rssi"] = rssi
        return n

    def _nfc_poll_into(buf):
        if not sim_w["nfc_tags"]:
            return 0
        uid = sim_w["nfc_tags"].pop(0)
        n = min(len(uid), len(buf))
        buf[:n] = uid[:n]
        return n

    def _nfc_read_block(block, buf):
        # Block 4 returns a valid NDEF URI record (`https://sdk.pylotos.org`) for demos
        sample = bytes([0xD1, 0x01, 16, ord("U"), 0x04]) + b"sdk.pylotos.org"
        padded = sample + b"\x00" * max(0, len(buf) - len(sample))
        n = min(len(padded), len(buf))
        buf[:n] = padded[:n] if block == 4 else b"\x00" * n
        return n

    hal_mod.ble = _mk_sub(  # type: ignore[attr-defined]
        "hal.ble",
        {
            "coded_phy": lambda _en=True, _s8=True: True,
            "status": lambda: {"stack": "nimble", "enabled": True, "coded_phy": preset["chip"] != "esp32"},
        },
    )
    hal_mod.espnow = _mk_sub(  # type: ignore[attr-defined]
        "hal.espnow",
        {
            "open": lambda: (sim_w.__setitem__("app_handles", sim_w["app_handles"] + 1) or True),
            "close": lambda: True,
            "add_peer": lambda _m, _ch=0, _lmk=None: True,
            "del_peer": lambda _m: True,
            "send": _espnow_send,
            "recv_into": _espnow_recv_into,
            "stats": lambda: {"active": True, "queued": len(sim_w["espnow_queue"])},
        },
    )
    hal_mod.rf = _mk_sub(  # type: ignore[attr-defined]
        "hal.rf",
        {
            "open": lambda: (sim_w.__setitem__("app_handles", sim_w["app_handles"] + 1) or True),
            "attach": lambda _drv, **_kw: (sim_w.__setitem__("app_handles", sim_w["app_handles"] + 1) or True),
            "detach": lambda: True,
            "set_region": lambda r: (sim_w.__setitem__("region", str(r).upper()) or True),
            "duty_info": lambda: {"region": sim_w["region"], "max_dbm": 14, "used_ms": 0, "budget_ms": 36000},
            "set_freq": _rf_set_freq,
            "set_power": lambda dbm: (sim_w.__setitem__("power_dbm", int(dbm)) or True),
            "set_param": lambda k, v: (sim_w["params"].__setitem__(k, int(v)) or True),
            "get_param": lambda k: sim_w["params"][k],
            "send": _rf_send,
            "start_rx": lambda _win=0: True,
            "recv_into": _rf_recv_into,
            "sleep": lambda _warm=True: True,
            "wakeup": lambda: True,
            "stats": lambda: {"active": True, "queued": len(sim_w["rf_queue"])},
        },
    )
    hal_mod.nfc = _mk_sub(  # type: ignore[attr-defined]
        "hal.nfc",
        {
            "open": lambda: True,
            "attach": lambda _drv, **_kw: True,
            "detach": lambda: True,
            "poll_tag_into": _nfc_poll_into,
            "read_block": _nfc_read_block,
            "write_block": lambda _b, _d: True,
            "sleep": lambda: True,
        },
    )
    hal_mod.ir = _mk_sub(  # type: ignore[attr-defined]
        "hal.ir",
        {
            "open": lambda *_a, **_kw: True,
            "close": lambda: True,
            "tx_nec": lambda a, c: (sim_w["ir_tx"].append((a, c)) or True),
            "tx_pulses": lambda p, _c=38000: (sim_w["ir_tx"].append(bytes(p)) or True),
            "rx_into": lambda _buf: 0,
        },
    )
    hal_mod.gnss = _mk_sub(  # type: ignore[attr-defined]
        "hal.gnss",
        {
            "open": lambda *_a, **_kw: True,
            "close": lambda: True,
            "poll": lambda: dict(sim_w["gnss_fix"]),
        },
    )
    hal_mod.ieee802154 = _mk_sub(  # type: ignore[attr-defined]
        "hal.ieee802154",
        {
            "open": lambda *_a, **_kw: True,
            "close": lambda: True,
            "send": lambda f: (sim_w["z_queue"].append(bytes(f)) or len(f)),
            "recv_into": lambda buf, _m=None: 0,
        },
    )


def _attach_wired_and_periph_hal(
    hal_mod: types.ModuleType,
    preset: dict[str, Any],
    sim_w: dict[str, Any],
    active_route: Callable[[], str],
) -> None:
    def _can_open(driver=None, **_kw):
        sim_w["can_active"] = True
        sim_w["can_driver"] = str(driver or "twai")
        sim_w["can_filter"] = (0, 0)
        return True

    def _can_close():
        sim_w["can_active"] = False
        sim_w["can_driver"] = "none"
        sim_w["can_queue"].clear()
        return True

    def _can_set_filter(accept_id, accept_mask):
        sim_w["can_filter"] = (int(accept_id), int(accept_mask))
        return True

    def _can_send(arb_id, data, extended=False, rtr=False, fd=False):
        _ = (rtr, fd)
        b = bytes(data)
        if len(b) > 64:
            raise ValueError("CAN payload > 64 bytes")
        sim_w["can_tx_count"] += 1
        acc_id, acc_mask = sim_w["can_filter"]
        if acc_mask == 0 or ((int(arb_id) & acc_mask) == (acc_id & acc_mask)):
            sim_w["can_queue"].append((int(arb_id), b, bool(extended)))
            sim_w["can_rx_total"] += 1
        return True

    def _can_recv_into(buf, timeout_ms=0):
        _ = timeout_ms
        if not sim_w["can_queue"]:
            return None
        aid, data, ext = sim_w["can_queue"].pop(0)
        n = min(len(data), len(buf))
        buf[:n] = data[:n]
        return (aid, n, ext)

    def _rs485_open(**_kw):
        sim_w["rs485_active"] = True
        return True

    def _rs485_close():
        sim_w["rs485_active"] = False
        sim_w["rs485_queue"].clear()
        return True

    def _rs485_write(data, timeout_ms=50):
        _ = timeout_ms
        b = bytes(data)
        sim_w["rs485_tx_bytes"] += len(b)
        sim_w["rs485_queue"].extend(b)
        sim_w["rs485_rx_bytes"] += len(b)
        return len(b)

    def _rs485_read_into(buf, timeout_ms=20):
        _ = timeout_ms
        q = sim_w["rs485_queue"]
        if not q:
            return 0
        n = min(len(q), len(buf))
        buf[:n] = q[:n]
        del q[:n]
        return n

    def _wired_reset_app():
        released = 0
        if sim_w["can_active"]:
            _can_close()
            released += 1
        if sim_w["rs485_active"]:
            _rs485_close()
            released += 1
        return released

    def _reset_app():
        n = sim_w["app_handles"] + _wired_reset_app()
        sim_w["app_handles"] = 0
        sim_w["rf_queue"].clear()
        sim_w["espnow_queue"].clear()
        return n

    hal_mod.can = _mk_sub(  # type: ignore[attr-defined]
        "hal.can",
        {
            "open": _can_open,
            "attach": _can_open,
            "detach": _can_close,
            "close": _can_close,
            "set_filter": _can_set_filter,
            "send": _can_send,
            "recv_into": _can_recv_into,
            "recover": lambda: True,
            "stats": lambda: {
                "active": sim_w["can_active"],
                "driver": sim_w["can_driver"],
                "tx_count": sim_w["can_tx_count"],
                "rx_total": sim_w["can_rx_total"],
                "rx_dropped": 0,
                "bus_off": sim_w["can_bus_off"],
            },
        },
    )
    hal_mod.rs485 = _mk_sub(  # type: ignore[attr-defined]
        "hal.rs485",
        {
            "open": _rs485_open,
            "attach": _rs485_open,
            "detach": _rs485_close,
            "close": _rs485_close,
            "write": _rs485_write,
            "read_into": _rs485_read_into,
            "tx_break": lambda _b=92, _m=12: (sim_w.__setitem__("rs485_breaks", sim_w["rs485_breaks"] + 1) or True),
            "stats": lambda: {
                "active": sim_w["rs485_active"],
                "tx_bytes": sim_w["rs485_tx_bytes"],
                "rx_bytes": sim_w["rs485_rx_bytes"],
                "rx_dropped": 0,
                "framing_errors": 0,
                "parity_errors": 0,
            },
        },
    )
    hal_mod.wireless_reset_app_handles = _reset_app  # type: ignore[attr-defined]
    hal_mod.wired_reset_app_handles = _wired_reset_app  # type: ignore[attr-defined]
    hal_mod.describe = lambda: {  # type: ignore[attr-defined]
        **hal_mod.board_info(),
        "display": hal_mod.display_info(),
        "memory": hal_mod.mem_info(),
        "wired": {
            "active_route": active_route(),
            "failover_count": sim_w["failover_count"],
            "can_active": sim_w["can_active"],
            "rs485_active": sim_w["rs485_active"],
            "rmii_capable": preset["chip"] == "esp32",
            "usb_ncm_capable": preset["chip"] == "esp32s3",
        },
    }
    hal_mod.audio_open = lambda sample_rate=16000, channels=2, enable_rx=False, volume_pct=80: (  # type: ignore[attr-defined]
        sim_w.__setitem__("audio_open", True)
        or sim_w.__setitem__("audio_rate", int(sample_rate))
        or sim_w.__setitem__("audio_rx", bool(enable_rx))
        or True
    )
    hal_mod.audio_write = lambda pcm, timeout_ms=20: (sim_w["audio_buf"].extend(pcm) or len(pcm))  # type: ignore[attr-defined]
    hal_mod.audio_read_into = lambda buf, timeout_ms=20: 0  # type: ignore[attr-defined]
    hal_mod.audio_set_volume = lambda volume_pct: True  # type: ignore[attr-defined]
    hal_mod.audio_close = lambda: (sim_w.__setitem__("audio_open", False) or True)  # type: ignore[attr-defined]
    hal_mod.audio_info = lambda: {  # type: ignore[attr-defined]
        "open": sim_w["audio_open"],
        "full_duplex": bool(sim_w.get("audio_rx", False)),
        "sample_rate": int(sim_w.get("audio_rate", 16000)),
    }
    hal_mod.ulp_info = lambda: {"supported": preset["chip"] in ("esp32s3", "esp32c6"), "enabled": False, "arch": "sim"}  # type: ignore[attr-defined]
    hal_mod.ulp_load = lambda b: len(b)  # type: ignore[attr-defined]
    hal_mod.ulp_run = lambda period_us=1000000, wake_deep_sleep=True: True  # type: ignore[attr-defined]
    hal_mod.ulp_stop = lambda: True  # type: ignore[attr-defined]
    hal_mod.ulp_write_shared = lambda i, v: (sim_w["ulp_shared"].__setitem__(i, int(v)) or True)  # type: ignore[attr-defined]
    hal_mod.ulp_read_shared = lambda i: sim_w["ulp_shared"][i]  # type: ignore[attr-defined]
    hal_mod.usb_info = lambda: {"otg_capable": preset["chip"] == "esp32s3", "mode": "serial_jtag", "edge_ai": False}  # type: ignore[attr-defined]
    hal_mod.can_init = lambda tx_gpio=1, rx_gpio=2, bitrate_bps=500000, listen_only=False: _can_open("twai")  # type: ignore[attr-defined]
    hal_mod.can_deinit = _can_close  # type: ignore[attr-defined]
    hal_mod.can_send = lambda arb_id, data, extended=False, rtr=False, timeout_ms=50: _can_send(arb_id, data, extended, rtr)  # type: ignore[attr-defined]
    hal_mod.can_recv_into = _can_recv_into  # type: ignore[attr-defined]


def _build_hal_module(env: SimEnvironment) -> types.ModuleType:
    hal_mod = types.ModuleType("hal")
    inp = dict(env.preset["input"])
    caps = _derive_caps(env.preset, inp)
    sim_w = _new_sim_state()
    env.wireless = sim_w  # type: ignore[attr-defined]
    env.wired = sim_w  # type: ignore[attr-defined]
    _attach_core_hal(hal_mod, env, caps, inp)
    active_route = _attach_net_hal(hal_mod, env.preset, sim_w)
    _attach_wireless_hal(hal_mod, env.preset, sim_w)
    _attach_wired_and_periph_hal(hal_mod, env.preset, sim_w, active_route)
    return hal_mod


def _build_runtime_modules(
    env: SimEnvironment,
) -> tuple[types.ModuleType, types.ModuleType, types.ModuleType]:
    fb_mod = types.ModuleType("framebuf")
    fb_mod.RGB565 = 1  # type: ignore[attr-defined]
    fb_mod.FrameBuffer = SimFrameBuffer  # type: ignore[attr-defined]

    sys_web_mod = types.ModuleType("sys_web")
    sys_web_mod.publish_ui = lambda rev, raw: (env.published_ui.append((rev, bytes(raw))) is None)  # type: ignore[attr-defined]
    sys_web_mod.poll_event = lambda: None  # type: ignore[attr-defined]

    sys_ota_mod = types.ModuleType("sys_ota")
    sys_ota_mod.status = lambda: {  # type: ignore[attr-defined]
        "ota_schema": "asym-v1",
        "running_partition": "ota_0",
        "boot_confirmed": True,
        "boot_fails": 0,
        "recovery_present": True,
    }
    sys_ota_mod.confirm_boot = lambda: None  # type: ignore[attr-defined]
    return fb_mod, sys_web_mod, sys_ota_mod


def _make_events_mod() -> types.ModuleType:
    ev_mod = types.ModuleType("pylotos.events")
    ev_subs: dict[str, list[Any]] = {}
    ev_last: dict[str, Any] = {
        "wifi.changed": {"connected": True, "ip": "192.168.1.42", "rssi": -54},
        "power.battery": {"battery_pct": 88, "charging": False},
        "ota.state": {"schema": "asym-v1", "confirmed": True},
    }
    ev_stats = {"published": 3, "delivered": 0}

    class _SimSub:
        def __init__(self, topic: str, fn: Any) -> None:
            self.topic = topic
            self._fn = fn

        def unsubscribe(self) -> None:
            lst = ev_subs.get(self.topic, [])
            if self._fn in lst:
                lst.remove(self._fn)

    class _SimEventBus:
        def subscribe(self, topic: str, handler: Any) -> _SimSub:
            ev_subs.setdefault(topic, []).append(handler)
            return _SimSub(topic, handler)

        def unsubscribe(self, topic: str, handler: Any) -> bool:
            lst = ev_subs.get(topic, [])
            if handler in lst:
                lst.remove(handler)
                return True
            return False

        def publish(self, topic: str, payload: Any = None) -> int:
            ev_last[topic] = payload
            ev_stats["published"] += 1
            cnt = 0
            for fn in list(ev_subs.get(topic, [])):
                fn(topic, payload)
                cnt += 1
            ev_stats["delivered"] += cnt
            return cnt

        def last(self, topic: str, default: Any = None) -> Any:
            return ev_last.get(topic, default)

        def topics(self) -> tuple[str, ...]:
            return tuple(sorted(set(ev_last.keys()) | set(ev_subs.keys())))

        def clear(self, topic: str | None = None) -> None:
            if topic is None:
                ev_subs.clear()
                ev_last.clear()
            else:
                ev_subs.pop(topic, None)
                ev_last.pop(topic, None)

        def stats(self) -> dict[str, int]:
            return dict(ev_stats)

    ev_mod.TOPIC_WIFI_CHANGED = "wifi.changed"  # type: ignore[attr-defined]
    ev_mod.TOPIC_POWER_BATTERY = "power.battery"  # type: ignore[attr-defined]
    ev_mod.TOPIC_INPUT_HOTKEY = "input.hotkey"  # type: ignore[attr-defined]
    ev_mod.TOPIC_SENSOR_IMU = "sensor.imu"  # type: ignore[attr-defined]
    ev_mod.TOPIC_OTA_STATE = "ota.state"  # type: ignore[attr-defined]
    ev_mod.TOPIC_APP_STARTED = "app.started"  # type: ignore[attr-defined]
    ev_mod.TOPIC_APP_STOPPED = "app.stopped"  # type: ignore[attr-defined]
    ev_mod.TOPIC_SERVICE_STATE = "service.state"  # type: ignore[attr-defined]
    ev_mod.events = _SimEventBus()  # type: ignore[attr-defined]
    return ev_mod


def _make_services_mod() -> types.ModuleType:
    svc_mod = types.ModuleType("pylotos.services")
    sim_svcs = [
        {"name": "mqtt_ha", "autostart": True, "running": True, "restarts": 0},
        {"name": "env_sampler", "autostart": True, "running": True, "restarts": 0},
    ]

    class _SimServiceMgr:
        def discover(self) -> list[dict[str, Any]]:
            return list(sim_svcs)

        def list_services(self) -> list[dict[str, Any]]:
            return list(sim_svcs)

        def status(self, name: str | None = None) -> dict[str, Any]:
            if name:
                for item in sim_svcs:
                    if item["name"] == name:
                        return dict(item)
                return {"name": name, "running": False}
            return {"count": len(sim_svcs), "running": sum(1 for s in sim_svcs if s["running"])}

    svc_mod.services = _SimServiceMgr()  # type: ignore[attr-defined]
    return svc_mod


def _make_app_config_mod() -> types.ModuleType:
    ac_mod = types.ModuleType("pylotos.app_config")
    ac_store: dict[str, dict[str, Any]] = {}

    def _ac_load(defaults: dict[str, Any] | None = None, app_name: str | None = None) -> dict[str, Any]:
        base = dict(defaults or {})
        base.update(ac_store.get(app_name or "default", {}))
        return base

    def _ac_save(data: dict[str, Any], app_name: str | None = None) -> dict[str, Any]:
        ac_store[app_name or "default"] = dict(data)
        return dict(data)

    ac_mod.load = _ac_load  # type: ignore[attr-defined]
    ac_mod.save = _ac_save  # type: ignore[attr-defined]
    return ac_mod


def _make_policy_mod() -> types.ModuleType:
    pol_mod = types.ModuleType("pylotos.policy")
    pol_mod.ALLOW = "allow"  # type: ignore[attr-defined]
    pol_mod.ASK = "ask"  # type: ignore[attr-defined]
    pol_mod.DENY = "deny"  # type: ignore[attr-defined]

    def _pol_eval(action: str, target: str | None = None, source: str = "lan") -> tuple[str, str]:
        t = str(target or "").lower()
        if source != "local" and any(t.endswith(s) for s in ("_pass", "_key", "_token", "_secret", "_pin")):
            return ("deny", "protected credential cannot be read remotely")
        if source == "local" or action in ("board.describe", "sys.mem", "apps.list", "ota.info"):
            return ("allow", "read-only or local action")
        return ("ask", "on-device confirmation required")

    pol_mod.evaluate = _pol_eval  # type: ignore[attr-defined]
    pol_mod.is_interface_allowed = lambda iface, allowed=None: (  # type: ignore[attr-defined]
        True if not allowed else str(iface) in allowed
    )
    return pol_mod


def _make_overlays_mod() -> types.ModuleType:
    ov_mod = types.ModuleType("pylotos.overlays")
    ov_mod.BUILTIN_OVERLAYS = _BUILTIN_OVERLAYS  # type: ignore[attr-defined]
    ov_mod.load_overlays = lambda base_dir=None: dict(_BUILTIN_OVERLAYS)  # type: ignore[attr-defined]
    ov_mod.apply_overlay = lambda oid, base_dir=None, persist=False: dict(_BUILTIN_OVERLAYS.get(oid, {"id": oid}))  # type: ignore[attr-defined]
    ov_mod.remove_overlay = lambda oid: True  # type: ignore[attr-defined]
    return ov_mod


def _make_app_store_mod() -> types.ModuleType:
    st_mod = types.ModuleType("pylotos.app_store")
    st_mod.vfs_stats = lambda: {"total_bytes": 4194304, "free_bytes": 3670016, "used_bytes": 524288}  # type: ignore[attr-defined]
    st_mod.apps_usage_bytes = lambda: 32768  # type: ignore[attr-defined]
    st_mod.check_quota = lambda extra_bytes=0, quota_kb=512: {  # type: ignore[attr-defined]
        "ok": True,
        "used_bytes": 32768,
        "limit_bytes": int(quota_kb or 512) * 1024,
    }
    return st_mod


def _make_mqtt_ha_mod(board_id: str) -> types.ModuleType:
    mq_mod = types.ModuleType("pylotos.mqtt_ha")
    mq_mod.build_ha_discovery_messages = lambda node_id=None, prefix="homeassistant": [  # type: ignore[attr-defined]
        (f"{prefix}/sensor/pylotos_{node_id or board_id}/heap_free/config", '{"name":"Heap Free"}'),
        (f"{prefix}/sensor/pylotos_{node_id or board_id}/uptime_s/config", '{"name":"Uptime"}'),
    ]

    class _SimMqttHa:
        def __init__(self, host: str = "192.168.1.10", port: int = 1883, **kw: Any) -> None:
            self.host = host
            self.port = port
            self.node_id = kw.get("node_id") or board_id
            self.connected = False

        async def connect(self) -> bool:
            self.connected = True
            return True

        async def publish_discovery(self) -> int:
            return 2

        async def publish(self, topic: str, payload: Any, retain: bool = False) -> None:
            _ = (topic, payload, retain)

        async def close(self) -> None:
            self.connected = False

    mq_mod.MqttHaService = _SimMqttHa  # type: ignore[attr-defined]
    return mq_mod


def _make_modbus_mod() -> types.ModuleType:
    mb_mod = types.ModuleType("pylotos.modbus")
    mb_mod.modbus_crc16 = _modbus_crc16  # type: ignore[attr-defined]
    mb_mod.build_read_holding_pdu = lambda addr, cnt: struct.pack(">HH", addr & 0xFFFF, cnt & 0xFFFF)  # type: ignore[attr-defined]
    mb_mod.build_rtu_frame = _modbus_rtu_frame  # type: ignore[attr-defined]
    return mb_mod


def _install_kernel_fallbacks(board_id: str) -> None:
    factories: dict[str, Callable[[], types.ModuleType]] = {
        "pylotos.events": _make_events_mod,
        "pylotos.services": _make_services_mod,
        "pylotos.app_config": _make_app_config_mod,
        "pylotos.policy": _make_policy_mod,
        "pylotos.overlays": _make_overlays_mod,
        "pylotos.app_store": _make_app_store_mod,
        "pylotos.mqtt_ha": lambda: _make_mqtt_ha_mod(board_id),
        "pylotos.modbus": _make_modbus_mod,
    }
    for name, factory in factories.items():
        if name not in sys.modules:
            sys.modules[name] = factory()


def _rebind_pylotos_modules(
    hal_mod: types.ModuleType,
    fb_mod: types.ModuleType,
    sys_web_mod: types.ModuleType,
) -> None:
    for mname, mod in list(sys.modules.items()):
        if mod is not None and mname.startswith("pylotos."):
            if hasattr(mod, "hal"):
                mod.hal = hal_mod  # type: ignore[attr-defined]
            if hasattr(mod, "framebuf"):
                mod.framebuf = fb_mod  # type: ignore[attr-defined]
            if hasattr(mod, "sys_web"):
                mod.sys_web = sys_web_mod  # type: ignore[attr-defined]


def install_sim(board_id: str = "m5stack_cardputer_adv") -> SimEnvironment:
    """Register simulated `hal`, `framebuf`, and `sys_web` modules in `sys.modules`."""
    if board_id not in BOARD_PRESETS:
        raise ValueError(f"Unknown board preset: {board_id!r}. Available: {sorted(BOARD_PRESETS)}")
    env = SimEnvironment(board_id=board_id, preset=BOARD_PRESETS[board_id])
    hal_mod = _build_hal_module(env)
    fb_mod, sys_web_mod, sys_ota_mod = _build_runtime_modules(env)

    sys.modules["hal"] = hal_mod
    sys.modules["framebuf"] = fb_mod
    sys.modules["sys_web"] = sys_web_mod
    sys.modules.setdefault("sys_ota", sys_ota_mod)

    _install_kernel_fallbacks(board_id)
    _rebind_pylotos_modules(hal_mod, fb_mod, sys_web_mod)
    return env
