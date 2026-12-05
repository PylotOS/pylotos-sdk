"""Official PylotOS 2B-2 RGB565 + 1-bit OLED design tokens, ThemeManager, and input constants (`pylotos.ui.theme`)."""

import time

try:
    import asyncio
except ImportError:
    import uasyncio as asyncio  # type: ignore

_ticks_ms = getattr(time, "ticks_ms", lambda: int(time.monotonic() * 1000))
_ticks_diff = getattr(time, "ticks_diff", lambda a, b: a - b)
_ticks_add = getattr(time, "ticks_add", lambda a, b: a + b)


async def _sleep_ms(ms):
    if hasattr(asyncio, "sleep_ms"):
        await asyncio.sleep_ms(ms)
    else:
        await asyncio.sleep(ms / 1000.0)


# Little-endian RGB565 constants matching `framebuf.RGB565` (byte-swapped by C DMA blit)
BG_MIDNIGHT = 0x0884   # #0B1120 Deep Midnight
BG_DARK = 0x0842       # #0F172A Panel Dark
BG_SURFACE = 0x1947    # #1E293B Silicon Slate
BG_SELECTED = 0x1A6E   # Highlighted row / focused surface
BORDER_SLATE = 0x320A  # #334155 Bevel Slate

CYAN = 0x3DFF          # #38BDF8 Aviator Cyan
GOLD = 0xF4E1          # #F59E0B Pin Amber
GOLD_HI = 0xFDE4       # #FBBF24 Wing Highlight
WHITE = 0xFFDF         # #F8FAFC Cloud White
TEXT = 0xCE79          # #CBD5E1 Body Text
MUTED = 0x94B2         # #94A3B8 Secondary Label

GREEN = 0x166A         # #10B981 Healthy / Pass
RED = 0xE926           # #EF4444 Error / Fail
BLACK = 0x0000

# Light & High-Contrast extra RGB565 tokens
LIGHT_BG = 0xF7DF      # #F8FAFC
LIGHT_BAR = 0xE73C     # #E2E8F0
LIGHT_SURF = 0xFFFF    # #FFFFFF
LIGHT_SEL = 0xBFDF     # #BAE6FD
LIGHT_BDR = 0x9CF3     # #94A3B8
LIGHT_TEXT = 0x0842    # #0F172A
LIGHT_MUTED = 0x4A69   # #475569
LIGHT_ACCENT = 0x0438  # #0284C7
LIGHT_FOCUS = 0xDB80   # #D97706
LIGHT_OK = 0x04AD      # #059669
LIGHT_ERR = 0xD924     # #DC2626

HC_CYAN = 0x07FF       # #00FFFF
HC_YELLOW = 0xFFE0     # #FFFF00
HC_GREEN = 0x07E0      # #00FF00
HC_RED = 0xF800        # #FF0000

# Adaptive semantic palettes (RGB565 Aviator / Light / High-Contrast vs 1-bit SSD1306 Mono)
# Note: `panel_mipi_spi.c` `rgb565_is_lit` lights pixels with `(r5*2 + g6 + b5*2) > 56`.
_PKEYS = (
    "mono", "bg", "bar_bg", "surface", "selected", "selected_fg", "border",
    "focus", "edit", "accent", "cyan", "gold", "gold_hi", "white", "text",
    "muted", "green", "red", "ok", "warn", "err", "info",
)
_WKEYS = ("bg", "bar", "surface", "border", "text", "title", "muted", "accent", "focus")


def _mk(keys, vals):
    out = {}
    for i in range(len(keys)):
        out[keys[i]] = vals[i]
    return out


PALETTE_AVIATOR = _mk(_PKEYS, (
    False, BG_MIDNIGHT, BG_DARK, BG_SURFACE, BG_SELECTED, WHITE, BORDER_SLATE,
    GOLD, CYAN, CYAN, CYAN, GOLD, GOLD_HI, WHITE, TEXT,
    MUTED, GREEN, RED, GREEN, GOLD_HI, RED, CYAN,
))
PALETTE_LIGHT = _mk(_PKEYS, (
    False, LIGHT_BG, LIGHT_BAR, LIGHT_SURF, LIGHT_SEL, LIGHT_TEXT, LIGHT_BDR,
    LIGHT_FOCUS, LIGHT_ACCENT, LIGHT_ACCENT, LIGHT_ACCENT, LIGHT_FOCUS, LIGHT_FOCUS,
    LIGHT_TEXT, LIGHT_TEXT, LIGHT_MUTED, LIGHT_OK, LIGHT_ERR, LIGHT_OK,
    LIGHT_FOCUS, LIGHT_ERR, LIGHT_ACCENT,
))
PALETTE_HIGH_CONTRAST = _mk(_PKEYS, (
    False, BLACK, BLACK, BLACK, WHITE, BLACK, WHITE,
    HC_YELLOW, HC_CYAN, HC_CYAN, HC_CYAN, HC_YELLOW, HC_YELLOW, WHITE, WHITE,
    HC_CYAN, HC_GREEN, HC_RED, HC_GREEN, HC_YELLOW, HC_RED, HC_CYAN,
))
PALETTE_MONO = _mk(_PKEYS, (True, BLACK, BLACK, BLACK, WHITE, BLACK) + (WHITE,) * 16)

THEMES = {
    "dark": PALETTE_AVIATOR,
    "aviator": PALETTE_AVIATOR,
    "light": PALETTE_LIGHT,
    "high_contrast": PALETTE_HIGH_CONTRAST,
}

WEB_THEME_TOKENS = {
    "dark": _mk(_WKEYS, ("#0B1120", "#0F172A", "#1E293B", "#334155", "#CBD5E1", "#F8FAFC", "#94A3B8", "#38BDF8", "#F59E0B")),
    "light": _mk(_WKEYS, ("#F8FAFC", "#E2E8F0", "#FFFFFF", "#CBD5E1", "#1E293B", "#0F172A", "#64748B", "#0284C7", "#D97706")),
    "high_contrast": _mk(_WKEYS, ("#000000", "#000000", "#0A0A0A", "#FFFFFF", "#FFFFFF", "#FFFFFF", "#00FFFF", "#00FFFF", "#FFFF00")),
}


class ThemeManager:
    """Global runtime theme registry (`dark`, `light`, `high_contrast`) synced across LCD & Web."""

    def __init__(self, initial="dark"):
        self._name = "dark"
        self._listeners = []
        self.set_theme(initial)

    @property
    def name(self):
        return self._name

    def list_themes(self):
        return ("dark", "light", "high_contrast")

    def set_theme(self, name):
        key = str(name or "dark").strip().lower()
        if key == "aviator":
            key = "dark"
        if key not in ("dark", "light", "high_contrast"):
            raise ValueError("Unknown theme: " + key)
        changed = key != self._name
        self._name = key
        if changed:
            for fn in list(self._listeners):
                try:
                    fn(key)
                except Exception:
                    pass
        return key

    def palette_for(self, mono=False):
        if mono:
            return PALETTE_MONO
        return THEMES.get(self._name, PALETTE_AVIATOR)

    def web_tokens(self):
        return dict(WEB_THEME_TOKENS.get(self._name, WEB_THEME_TOKENS["dark"]))

    def subscribe(self, fn):
        if callable(fn) and fn not in self._listeners:
            self._listeners.append(fn)

    def unsubscribe(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)


theme_manager = ThemeManager("dark")


def resolve_accent(palette, name, fallback="cyan"):
    """Resolve a semantic accent name (`'cyan'`, `'gold'`, `'green'`, `'red'`, ...) or raw int."""
    if isinstance(name, int):
        return WHITE if palette.get("mono") and name != BLACK else name
    key = str(name or fallback).lower()
    return palette.get(key, palette.get(fallback, WHITE))


# Input event constants matching `drivers/include/hal_input.h`
EVT_KEY_DOWN = 1
EVT_KEY_UP = 2
EVT_TOUCH = 3
EVT_TOUCH_MOVE = 4
EVT_TOUCH_UP = 5

KEY_UP = 0x101
KEY_DOWN = 0x102
KEY_LEFT = 0x103
KEY_RIGHT = 0x104
KEY_ENTER = 0x0D
KEY_ESC = 0x1B
KEY_BACKSPACE = 0x08
KEY_TAB = 0x09
KEY_DEL = 0x7F
KEY_HOME = 0x105
KEY_MENU = 0x106
