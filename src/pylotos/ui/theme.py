"""Official PylotOS 2B-2 RGB565 + 1-bit OLED design tokens, ThemeManager, and input constants (`pylotos.ui.theme`)."""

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

PALETTE_LIGHT = {
    "mono": False,
    "bg": LIGHT_BG,
    "bar_bg": LIGHT_BAR,
    "surface": LIGHT_SURF,
    "selected": LIGHT_SEL,
    "selected_fg": LIGHT_TEXT,
    "border": LIGHT_BDR,
    "focus": LIGHT_FOCUS,
    "edit": LIGHT_ACCENT,
    "accent": LIGHT_ACCENT,
    "cyan": LIGHT_ACCENT,
    "gold": LIGHT_FOCUS,
    "gold_hi": LIGHT_FOCUS,
    "white": LIGHT_TEXT,
    "text": LIGHT_TEXT,
    "muted": LIGHT_MUTED,
    "green": LIGHT_OK,
    "red": LIGHT_ERR,
    "ok": LIGHT_OK,
    "warn": LIGHT_FOCUS,
    "err": LIGHT_ERR,
    "info": LIGHT_ACCENT,
}

PALETTE_HIGH_CONTRAST = {
    "mono": False,
    "bg": BLACK,
    "bar_bg": BLACK,
    "surface": BLACK,
    "selected": WHITE,
    "selected_fg": BLACK,
    "border": WHITE,
    "focus": HC_YELLOW,
    "edit": HC_CYAN,
    "accent": HC_CYAN,
    "cyan": HC_CYAN,
    "gold": HC_YELLOW,
    "gold_hi": HC_YELLOW,
    "white": WHITE,
    "text": WHITE,
    "muted": HC_CYAN,
    "green": HC_GREEN,
    "red": HC_RED,
    "ok": HC_GREEN,
    "warn": HC_YELLOW,
    "err": HC_RED,
    "info": HC_CYAN,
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

THEMES = {
    "dark": PALETTE_AVIATOR,
    "aviator": PALETTE_AVIATOR,
    "light": PALETTE_LIGHT,
    "high_contrast": PALETTE_HIGH_CONTRAST,
}

WEB_THEME_TOKENS = {
    "dark": {
        "bg": "#0B1120",
        "bar": "#0F172A",
        "surface": "#1E293B",
        "border": "#334155",
        "text": "#CBD5E1",
        "title": "#F8FAFC",
        "muted": "#94A3B8",
        "accent": "#38BDF8",
        "focus": "#F59E0B",
    },
    "light": {
        "bg": "#F8FAFC",
        "bar": "#E2E8F0",
        "surface": "#FFFFFF",
        "border": "#CBD5E1",
        "text": "#1E293B",
        "title": "#0F172A",
        "muted": "#64748B",
        "accent": "#0284C7",
        "focus": "#D97706",
    },
    "high_contrast": {
        "bg": "#000000",
        "bar": "#000000",
        "surface": "#0A0A0A",
        "border": "#FFFFFF",
        "text": "#FFFFFF",
        "title": "#FFFFFF",
        "muted": "#00FFFF",
        "accent": "#00FFFF",
        "focus": "#FFFF00",
    },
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
