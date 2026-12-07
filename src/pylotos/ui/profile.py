"""Hardware-adaptive display & input profile detection (`pylotos.ui.profile`).

Covers all 8 PylotOS display archetypes (headless, 72x40 micro OLED, 128x64 OLED,
128x128 square TFT, 135x240 portrait TFT, 240x240 round GC9A01, 240x135/320x172
compact wide TFT, 320x240 standard TFT) and all 6 input control families.
"""

import hal
from pylotos.ui import theme


def _isqrt(n):
    """Pure integer square root (works in both MicroPython and CPython)."""
    if n <= 0:
        return 0
    x = n
    y = (x + 1) // 2
    while y < x:
        x = y
        y = (x + n // x) // 2
    return x


class DisplayProfile:
    """Normalized geometry, color mode, safe chord margins, and layout density."""

    def __init__(self, width=0, height=0, controller="NONE", color_mode=None, shape=None):
        self.width = int(width or 0)
        self.height = int(height or 0)
        self.controller = str(controller or "NONE").upper()
        self.present = self.width > 0 and self.height > 0

        if color_mode is None:
            self.color_mode = (
                "none"
                if not self.present
                else ("mono" if "SSD1306" in self.controller or "OLED" in self.controller else "rgb565")
            )
        else:
            self.color_mode = str(color_mode).lower()

        if shape is None:
            self.shape = "round" if "GC9A01" in self.controller else "rect"
        else:
            self.shape = str(shape).lower()

        self.mono = self.color_mode == "mono"
        self.is_round = self.shape == "round"

        # Classify into 8 ergonomic display archetypes
        if not self.present:
            self.kind = "headless"
        elif self.mono and (self.width <= 80 or self.height <= 48):
            self.kind = "micro_mono"
        elif self.mono:
            self.kind = "oled_mono"
        elif self.is_round:
            self.kind = "round"
        elif self.width <= 132 and self.height <= 132:
            self.kind = "square_xs"
        elif self.height > self.width:
            self.kind = "portrait_sm"
        elif self.height <= 176:
            self.kind = "wide_sm"
        else:
            self.kind = "standard"

        # Responsive sizing metrics
        self.show_status_bar = self.present and self.height >= 60
        self.status_h = (
            0
            if not self.show_status_bar
            else (
                12
                if self.mono
                else (max(34, int(min(self.width, self.height) * 0.15)) if self.is_round else 16)
            )
        )
        self.show_footer = self.present and self.height >= 128
        self.footer_h = (
            0
            if not self.show_footer
            else (max(28, int(min(self.width, self.height) * 0.125)) if self.is_round else 13)
        )
        if self.is_round:
            self.max_grid_cols = 1 if self.width < 180 else (2 if self.width < 360 else 3)
        else:
            self.max_grid_cols = 1 if self.width < 180 else (2 if self.width < 300 else 3)
        self.row_h = (
            11
            if self.kind == "micro_mono"
            else (
                13
                if self.mono
                else (18 if self.height <= 140 else (20 if (self.is_round and self.height <= 240) else 22))
            )
        )
        self.pad = 1 if self.kind == "micro_mono" else (2 if self.mono else 4)
        self.allow_scaled_text = (not self.mono) and self.width >= 128 and self.height >= 128

    @property
    def palette(self):
        """Return active semantic RGB565 palette (or high-contrast mono for 1-bit OLEDs)."""
        return theme.theme_manager.palette_for(self.mono)

    @classmethod
    def detect(cls, info=None):
        if info is None:
            info = hal.display_info() if hasattr(hal, "display_info") else {"present": False}
        if not info.get("present", False):
            return cls(0, 0, "NONE", "none", "rect")
        return cls(
            width=info.get("width", 0),
            height=info.get("height", 0),
            controller=info.get("controller", "NONE"),
            color_mode=info.get("color_mode"),
            shape=info.get("shape"),
        )

    def _round_safe_radius(self):
        r = min(self.width, self.height) // 2
        bezel = max(4, min(6, r // 24))
        return max(8, r - bezel)

    def inscribed_rect(self):
        """Return `(x, y, w, h)` of the largest axis-aligned safe square inside a round display."""
        if not self.present:
            return (0, 0, 0, 0)
        if not self.is_round:
            m = self.pad
            return (m, m, max(16, self.width - m * 2), max(16, self.height - m * 2))
        r_safe = self._round_safe_radius()
        half = _isqrt(2 * r_safe * r_safe) // 2
        cx = self.width // 2
        cy = self.height // 2
        return (cx - half, cy - half, half * 2, half * 2)

    def safe_x_bounds(self, y0, y1=None):
        """Return `(left_x, right_x)` guaranteed inside physical glass (crucial for round GC9A01)."""
        if not self.present:
            return (0, 0)
        if not self.is_round:
            m = self.pad
            return (m, max(m + 8, self.width - m))
        if y1 is None:
            y1 = y0 + 16
        cx = self.width // 2
        cy = self.height // 2
        # Pick the vertical endpoint farthest from center for conservative chord width
        dy = max(abs(int(y0) - cy), abs(int(y1) - cy))
        r_safe = self._round_safe_radius()
        if dy >= r_safe:
            half = max(24, r_safe // 3)
        else:
            half = _isqrt(r_safe * r_safe - dy * dy)
            if half < 24:
                half = 24
        left = max(4, cx - half)
        right = min(self.width - 4, cx + half)
        return (left, max(left + 16, right))

    def content_rect(self):
        """Return `(x, y, w, h)` usable area between status bar and footer."""
        top = self.status_h + (2 if self.show_status_bar else 0)
        bot = self.height - self.footer_h - (2 if self.show_footer else 0)
        if self.is_round:
            ix, _iy, iw, _ih = self.inscribed_rect()
            return (ix, top, max(16, iw), max(16, bot - top))
        left, right = self.safe_x_bounds(top, bot)
        return (left, top, max(16, right - left), max(16, bot - top))


_HINTS = {
    "edit": {
        "single_btn": ("1x:Step Hold:OK 2x:Esc", "1x:+ Hold:OK"),
        "rotary": ("Turn:Adj Click:Done", "Turn:Adj OK"),
        "touch": ("Drag/Tap  Top:Back",),
        "keyboard": ("L/R:Adj Enter:OK Esc", "L/R Enter"),
        "": ("Up/Dn:Adj Enter:OK",),
    },
    "text": {
        "keyboard": ("Type Enter:OK Esc",),
        "touch": ("Tap Keys  OK/DEL", "Tap OK/DEL"),
        "single_btn": ("1x:Char Hold:Pick 2x:Esc",),
        "": ("Turn:Char Click:Pick", "Turn Click"),
    },
    "nav": {
        "single_btn": ("1x:Next Hold:OK 2x:Back", "1x:Dn Hold:OK"),
        "rotary": ("Turn:Move Click:OK", "Turn Click"),
        "touch": ("Tap:Act Swipe:Tab", "Tap / Swipe"),
        "keyboard": ("Arrows:Move Enter:OK Tab:Next", "Ent:OK Tab"),
        "buttons": ("Up/Dn:Move A:OK Hold:Esc", "A:OK B/C:Mv"),
        "": ("Web UI :80 / API :8266",),
    },
}


class InputProfile:
    """Normalized board input capabilities and context-sensitive footer hint generator."""

    def __init__(
        self,
        keyboard=False,
        touch=False,
        encoder=False,
        trackball=False,
        buttons=0,
        single_btn=False,
    ):
        self.keyboard = bool(keyboard)
        self.touch = bool(touch)
        self.encoder = bool(encoder)
        self.trackball = bool(trackball)
        self.buttons = int(buttons or 0)
        self.single_btn = bool(single_btn)

        if self.keyboard:
            self.primary = "keyboard"
        elif self.encoder and self.touch:
            self.primary = "rotary_touch"
        elif self.encoder:
            self.primary = "rotary"
        elif self.touch:
            self.primary = "touch"
        elif self.single_btn or self.buttons == 1:
            self.primary = "single_btn"
        elif self.buttons >= 2:
            self.primary = "buttons"
        else:
            self.primary = "web_only"

    @classmethod
    def detect(cls, info=None):
        if info is None and hasattr(hal, "input_info"):
            try:
                info = hal.input_info()
            except Exception:
                info = None
        if isinstance(info, dict):
            return cls(
                keyboard=info.get("keyboard", False),
                touch=info.get("touch", False),
                encoder=info.get("encoder", False),
                trackball=info.get("trackball", False),
                buttons=info.get("buttons", 0),
                single_btn=info.get("single_btn", False),
            )
        has_cap = getattr(hal, "has_cap", lambda _c: False)
        binfo = hal.board_info() if hasattr(hal, "board_info") else {}
        bid = str(binfo.get("board_id", "")).lower()
        enc = ("dial" in bid) or ("t_embed" in bid)
        tb = "t_deck" in bid
        kbd = bool(has_cap("keyboard"))
        tch = bool(has_cap("touch"))
        three_btn = ("core_basic" in bid) or ("fire" in bid) or ("stickc" in bid)
        sbtn = (not kbd) and (not enc) and (not tch) and (not three_btn)
        return cls(
            keyboard=kbd,
            touch=tch,
            encoder=enc,
            trackball=tb,
            buttons=3 if three_btn else 1,
            single_btn=sbtn,
        )

    def hint_for(self, mode="nav", compact=False):
        """Return concise board-accurate control hint for `nav`, `edit`, or `text` mode."""
        p = self.primary
        if p == "rotary_touch":
            p = "touch" if mode == "text" else "rotary"
        tbl = _HINTS.get(mode, _HINTS["nav"])
        pair = tbl.get(p, tbl[""])
        return pair[1] if (compact and len(pair) > 1) else pair[0]
