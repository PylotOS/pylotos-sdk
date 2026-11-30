"""Official PylotOS 2B-2 RGB565 + 1-bit OLED design tokens and input constants (`pylotos.ui.theme`)."""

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

# Adaptive semantic palettes (RGB565 Aviator vs 1-bit SSD1306 high-contrast Mono)
# Note: `panel_mipi_spi.c` `rgb565_is_lit` lights pixels with `(r5*2 + g6 + b5*2) > 56`.
PALETTE_AVIATOR = {
    "mono": False,
    "bg": BG_MIDNIGHT,
    "bar_bg": BG_DARK,
    "surface": BG_SURFACE,
    "selected": BG_SELECTED,
    "selected_fg": WHITE,
    "border": BORDER_SLATE,
    "focus": GOLD,
    "edit": CYAN,
    "accent": CYAN,
    "cyan": CYAN,
    "gold": GOLD,
    "gold_hi": GOLD_HI,
    "white": WHITE,
    "text": TEXT,
    "muted": MUTED,
    "green": GREEN,
    "red": RED,
    "ok": GREEN,
    "warn": GOLD_HI,
    "err": RED,
    "info": CYAN,
}

PALETTE_MONO = {
    "mono": True,
    "bg": BLACK,
    "bar_bg": BLACK,
    "surface": BLACK,
    "selected": WHITE,
    "selected_fg": BLACK,
    "border": WHITE,
    "focus": WHITE,
    "edit": WHITE,
    "accent": WHITE,
    "cyan": WHITE,
    "gold": WHITE,
    "gold_hi": WHITE,
    "white": WHITE,
    "text": WHITE,
    "muted": WHITE,
    "green": WHITE,
    "red": WHITE,
    "ok": WHITE,
    "warn": WHITE,
    "err": WHITE,
    "info": WHITE,
}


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
