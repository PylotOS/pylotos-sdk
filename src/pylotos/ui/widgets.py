"""Reusable PylotOS UI widgets (`StatusBar`, `FooterHint`, `MenuList`, `TextInputModal`, `ConfirmDialog`).

Automatically adapts to all 8 display archetypes (including 1-bit SSD1306 OLED high-contrast
and 240x240 round GC9A01 chord-safe bounds) and all 6 input control families (including an
on-screen touch keypad inside `TextInputModal`).
"""

import time

import hal
from pylotos.ui import theme
from pylotos.ui.profile import DisplayProfile, InputProfile

try:
    from pylotos.wifi import wifi
except ImportError:
    wifi = None

_ticks_ms = getattr(time, "ticks_ms", lambda: int(time.monotonic() * 1000))
_ticks_diff = getattr(time, "ticks_diff", lambda a, b: a - b)


def _prof(cv):
    p = getattr(cv, "profile", None)
    return p if p is not None else DisplayProfile.detect()


def draw_status_bar(cv, title="PylotOS", icon="", badge_count=0):
    """Draw the top status bar respecting round-display chord margins and 1-bit OLED contrast."""
    prof = _prof(cv)
    pal = prof.palette
    if not prof.show_status_bar:
        return 0
    bar_h = prof.status_h
    cv.fill_rect(0, 0, cv.width, bar_h, pal["bar_bg"])
    cv.hline(0, bar_h - 1, cv.width, pal["border"])

    ty = max(1, (bar_h - 8) // 2)
    left_x, right_x = prof.safe_x_bounds(ty, ty + 8)
    if prof.is_round:
        cv.text_center(title, ty, pal["accent"])
        return bar_h

    right_parts = []
    if badge_count and int(badge_count) > 0:
        right_parts.append("!{}".format(int(badge_count)))
    wf = wifi.status() if wifi is not None else {}
    if wf.get("connected"):
        right_parts.append("WF")
    elif wf.get("connecting"):
        right_parts.append("..")

    if hasattr(hal, "power_status"):
        try:
            pwr = hal.power_status()
            if pwr.get("present") and pwr.get("battery_mv", 0) > 2500:
                pct = int(pwr.get("battery_pct", 0))
                chg = "+" if pwr.get("charging") else "%"
                right_parts.append("{}{}".format(pct, chg))
        except Exception:
            pass

    right_str = " ".join(right_parts)
    right_px = len(right_str) * 8
    if right_str and (right_x - left_x) >= 112:
        rx = right_x - right_px
        col = pal["warn"] if (badge_count and int(badge_count) > 0) else (
            pal["ok"] if wf.get("connected") else pal["gold_hi"]
        )
        cv.text(right_str, rx, ty, col)
    else:
        rx = right_x

    title_x = left_x
    if icon and hasattr(cv, "icon") and bar_h >= 12 and (rx - left_x) >= 64:
        isz = 10 if bar_h < 16 else 12
        iy = max(0, (bar_h - 1 - isz) // 2)
        if cv.icon(icon, title_x, iy, pal["accent"], size=isz):
            title_x += isz + 3

    avail_chars = max(4, (rx - title_x - 4) // 8)
    cv.text(title, title_x, ty, pal["accent"], max_chars=avail_chars)
    return bar_h


def draw_footer(cv, hint):
    """Draw the bottom key-hint bar when screen height permits (`>= 128`)."""
    prof = _prof(cv)
    pal = prof.palette
    if not prof.show_footer:
        return 0
    fh = prof.footer_h
    y = cv.height - fh
    cv.fill_rect(0, y, cv.width, fh, pal["bar_bg"])
    cv.hline(0, y, cv.width, pal["border"])
    ty = y + max(2, (fh - 8) // 2)
    if prof.is_round:
        cv.text_center(hint, ty, pal["muted"])
        return fh
    left_x, right_x = prof.safe_x_bounds(ty, ty + 8)
    max_c = max(4, (right_x - left_x) // 8)
    cv.text(hint, left_x, ty, pal["muted"], max_chars=max_c)
    return fh


class MenuList:
    """Scrollable keyboard-, button-, encoder-, and touch-friendly menu widget."""

    def __init__(self, title, items, footer_hint="Enter:OK  Esc:Back"):
        """Initialize menu with `(label, value_fn_or_str, action_id)` tuples."""
        self.title = title
        self.items = list(items)
        self.footer_hint = footer_hint
        self.index = 0
        self.scroll = 0

    def set_items(self, items):
        """Replace menu rows while preserving valid selection bounds."""
        self.items = list(items)
        if self.index >= len(self.items):
            self.index = max(0, len(self.items) - 1)

    def _visible_metrics(self, cv):
        prof = _prof(cv)
        top = prof.status_h + (2 if prof.show_status_bar else 1)
        bot = cv.height - (prof.footer_h + 1 if prof.show_footer else 1)
        row_h = prof.row_h
        vis = max(1, (bot - top) // row_h)
        return top, row_h, vis

    def handle_event(self, evt, cv=None):
        """Process a normalized `(type, code, ch, mod, x, y)` input tuple."""
        if not evt or not self.items:
            return None
        etype, code, ch, _mod, tx, ty = evt
        n = len(self.items)

        if etype == theme.EVT_TOUCH and cv is not None:
            top, row_h, vis = self._visible_metrics(cv)
            if ty < top:
                return ("back", None)
            idx = self.scroll + (ty - top) // row_h
            if 0 <= idx < min(n, self.scroll + vis):
                self.index = idx
                return ("select", self.items[self.index][2])
            return None

        if etype != theme.EVT_KEY_DOWN:
            return None

        if code == theme.KEY_UP or ch in ("k", ";"):
            self.index = (self.index - 1) % n
        elif code == theme.KEY_DOWN or ch in ("j", "."):
            self.index = (self.index + 1) % n
        elif code == theme.KEY_LEFT:
            return ("left", self.items[self.index][2])
        elif code == theme.KEY_RIGHT:
            return ("right", self.items[self.index][2])
        elif code == theme.KEY_ENTER:
            return ("select", self.items[self.index][2])
        elif code in (theme.KEY_ESC, theme.KEY_BACKSPACE, theme.KEY_HOME):
            return ("back", None)
        return None

    def draw(self, cv):
        """Render the menu header, visible rows, selection pill, and scrollbar."""
        prof = _prof(cv)
        pal = prof.palette
        cv.fill(pal["bg"])
        draw_status_bar(cv, self.title)
        draw_footer(cv, self.footer_hint)

        top, row_h, vis = self._visible_metrics(cv)
        if self.index < self.scroll:
            self.scroll = self.index
        elif self.index >= self.scroll + vis:
            self.scroll = self.index - vis + 1

        for slot in range(vis):
            idx = self.scroll + slot
            if idx >= len(self.items):
                break
            label, val_src, _act = self.items[idx]
            val = val_src() if callable(val_src) else (val_src or "")
            val = str(val)
            ry = top + slot * row_h
            sel = idx == self.index

            lx, rx = prof.safe_x_bounds(ry, ry + row_h - 2)
            row_w = max(16, rx - lx - (4 if len(self.items) > vis and not prof.is_round else 0))

            if sel:
                cv.fill_rect(lx, ry, row_w, max(10, row_h - 2), pal["selected"])
                if not pal["mono"]:
                    cv.fill_rect(lx, ry, 3, max(10, row_h - 2), pal["focus"])

            ty = ry + max(1, (row_h - 2 - 8) // 2)
            val_chars = len(val)
            total_chars = max(4, (row_w - 10) // 8)
            fg_lbl = pal["selected_fg"] if sel else pal["text"]
            fg_val = pal["selected_fg"] if (sel and pal["mono"]) else (pal["gold_hi"] if sel else pal["accent"])

            if val_chars > 0 and total_chars > val_chars + 4:
                vx = lx + row_w - val_chars * 8 - 4
                cv.text(val, vx, ty, fg_val)
                lbl_max = max(3, (vx - lx - 8) // 8)
            else:
                lbl_max = total_chars

            prefix = "> " if (sel and row_w >= 180 and not pal["mono"]) else ""
            cv.text(prefix + str(label), lx + (5 if not pal["mono"] else 2), ty, fg_lbl, lbl_max)

        if len(self.items) > vis and not prof.is_round:
            track_h = max(8, vis * row_h - 4)
            thumb_h = max(6, (track_h * vis) // len(self.items))
            thumb_y = top + ((track_h - thumb_h) * self.scroll) // max(1, len(self.items) - vis)
            cv.vline(cv.width - 3, top, track_h, pal["surface"] if not pal["mono"] else pal["bg"])
            cv.fill_rect(cv.width - 4, thumb_y, 3, thumb_h, pal["accent"])


# Compact on-screen character palette for boards without physical QWERTY keyboards
_CHARSET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_!@#$%&*."
_TOUCH_ROWS = [
    "1234567890",
    "qwertyuiop",
    "asdfghjkl-",
    "zxcvbnm._/",
]


class TextInputModal:
    """Modal text/password editor supporting physical QWERTY, touch mini-keypad, and char wheel."""

    def __init__(self, prompt, initial="", password=False):
        self.prompt = prompt
        self.value = str(initial or "")
        self.password = password
        inp = InputProfile.detect()
        self.has_kbd = inp.keyboard
        self.has_touch = inp.touch
        self.shift = False
        self.picker_idx = 0
        self._extra = ["[DEL]", "[SAVE]", "[ESC]"]
        self._last_w = 240
        self._last_h = 135

    def handle_event(self, evt):
        """Return `('save', text)`, `('cancel', None)`, or `None` while editing."""
        if not evt:
            return None
        etype, code, ch, _mod, tx, ty = evt

        # On-screen touch mini-keypad (Core2 / CoreS3 / CYD / Dial / Waveshare Touch)
        if etype == theme.EVT_TOUCH and self.has_touch:
            key_y0 = 66 if self._last_h >= 200 else 54
            row_h = max(20, (self._last_h - key_y0 - 28) // 5)
            if ty < key_y0:
                return None
            r = (ty - key_y0) // row_h
            if 0 <= r < len(_TOUCH_ROWS):
                row_s = _TOUCH_ROWS[r]
                col_w = max(12, (self._last_w - 12) // len(row_s))
                c = (tx - 6) // col_w
                if 0 <= c < len(row_s) and len(self.value) < 63:
                    char = row_s[c]
                    self.value += char.upper() if self.shift else char
                return None
            # Bottom action bar: [SHF] [SPC] [DEL] [OK] [ESC]
            btn_w = max(24, (self._last_w - 12) // 5)
            bi = (tx - 6) // btn_w
            if bi == 0:
                self.shift = not self.shift
            elif bi == 1 and len(self.value) < 63:
                self.value += " "
            elif bi == 2:
                self.value = self.value[:-1]
            elif bi == 3:
                return ("save", self.value)
            elif bi == 4:
                return ("cancel", None)
            return None

        if etype != theme.EVT_KEY_DOWN:
            return None

        if ch and self.has_kbd:
            if len(self.value) < 63:
                self.value += ch
            return None

        if self.has_kbd:
            if code == theme.KEY_BACKSPACE:
                self.value = self.value[:-1]
            elif code == theme.KEY_DEL:
                self.value = ""
            elif code == theme.KEY_ENTER:
                return ("save", self.value)
            elif code == theme.KEY_ESC:
                return ("cancel", None)
            return None

        total = len(_CHARSET) + len(self._extra)
        if code in (theme.KEY_RIGHT, theme.KEY_DOWN):
            self.picker_idx = (self.picker_idx + 1) % total
        elif code in (theme.KEY_LEFT, theme.KEY_UP):
            self.picker_idx = (self.picker_idx - 1) % total
        elif code == theme.KEY_ESC:
            return ("cancel", None)
        elif code == theme.KEY_ENTER:
            if self.picker_idx < len(_CHARSET):
                if len(self.value) < 63:
                    self.value += _CHARSET[self.picker_idx]
            else:
                act = self._extra[self.picker_idx - len(_CHARSET)]
                if act == "[DEL]":
                    self.value = self.value[:-1]
                elif act == "[SAVE]":
                    return ("save", self.value)
                else:
                    return ("cancel", None)
        return None

    def draw(self, cv):
        """Render text input box plus QWERTY hint, touch mini-keypad, or character wheel."""
        self._last_w = cv.width
        self._last_h = cv.height
        prof = _prof(cv)
        pal = prof.palette
        cv.fill(pal["bg"])
        draw_status_bar(cv, self.prompt)
        footer = InputProfile.detect().hint_for("text", compact=cv.width < 200)
        draw_footer(cv, footer)

        shown = ("*" * len(self.value)) if (self.password and len(self.value) > 1) else self.value
        if self.password and len(self.value) >= 1:
            shown = ("*" * (len(self.value) - 1)) + self.value[-1]
        shown_cursor = shown + "_"

        box_y = prof.status_h + (8 if cv.height > 100 else 3)
        lx, rx = prof.safe_x_bounds(box_y, box_y + 20)
        box_w = max(24, rx - lx)
        box_h = 18 if prof.mono else 22
        cv.fill_rect(lx, box_y, box_w, box_h, pal["surface"])
        cv.rect(lx, box_y, box_w, box_h, pal["accent"])
        max_c = max(4, (box_w - 10) // 8)
        cv.text(shown_cursor[-max_c:], lx + 5, box_y + max(2, (box_h - 8) // 2), pal["white"])

        if self.has_touch and cv.height >= 160:
            key_y0 = 66 if cv.height >= 200 else 54
            row_h = max(20, (cv.height - key_y0 - 28) // 5)
            for r_idx, row_s in enumerate(_TOUCH_ROWS):
                ry = key_y0 + r_idx * row_h
                col_w = max(12, (cv.width - 12) // len(row_s))
                for c_idx, ch_c in enumerate(row_s):
                    kx = 6 + c_idx * col_w
                    cv.fill_rect(kx + 1, ry + 1, col_w - 2, row_h - 2, pal["surface"])
                    cv.rect(kx + 1, ry + 1, col_w - 2, row_h - 2, pal["border"])
                    lbl = ch_c.upper() if self.shift else ch_c
                    cv.text(lbl, kx + max(2, (col_w - 8) // 2), ry + max(2, (row_h - 8) // 2), pal["white"])
            ay = key_y0 + len(_TOUCH_ROWS) * row_h
            acts = [("SHF", pal["gold"] if self.shift else pal["surface"]), ("SPC", pal["surface"]), ("DEL", pal["surface"]), ("OK", pal["ok"]), ("ESC", pal["err"])]
            bw = max(24, (cv.width - 12) // len(acts))
            for i, (albl, acol) in enumerate(acts):
                bx = 6 + i * bw
                cv.fill_rect(bx + 1, ay + 1, bw - 2, row_h - 2, acol)
                fg = pal["bg"] if acol in (pal["ok"], pal["gold"]) and not pal["mono"] else pal["white"]
                cv.text(albl, bx + max(2, (bw - len(albl) * 8) // 2), ay + max(2, (row_h - 8) // 2), fg)
        elif self.has_kbd:
            cv.text("Type on QWERTY keyboard", lx + 2, box_y + box_h + 8, pal["muted"], max_c + 2)
            cv.text("Len: {} chars".format(len(self.value)), lx + 2, box_y + box_h + 22, pal["gold_hi"])
        else:
            total = len(_CHARSET) + len(self._extra)
            y_wheel = box_y + box_h + 8
            wx0, wx1 = prof.safe_x_bounds(y_wheel, y_wheel + 12)
            x_cur = wx0 + 2
            for offset in range(-3, 4):
                idx = (self.picker_idx + offset) % total
                tok = _CHARSET[idx] if idx < len(_CHARSET) else self._extra[idx - len(_CHARSET)]
                if offset == 0:
                    w_tok = len(tok) * 8 + 6
                    cv.fill_rect(x_cur - 2, y_wheel - 2, w_tok, 12, pal["selected"] if pal["mono"] else pal["gold"])
                    cv.text(tok, x_cur + 1, y_wheel, pal["selected_fg"] if pal["mono"] else pal["bg"])
                    x_cur += w_tok + 4
                else:
                    cv.text(tok, x_cur, y_wheel, pal["text"])
                    x_cur += len(tok) * 8 + 6
                if x_cur > wx1 - 10:
                    break


class ConfirmDialog:
    """Non-blocking on-device confirmation modal (`Enter`/`Y` allow, `Esc`/`N` deny)."""

    def __init__(self, action, target="", source="LAN", timeout_ms=30000, on_result=None):
        self.action = str(action or "")
        self.target = str(target or "")
        self.source = str(source or "LAN")
        self.timeout_ms = max(1000, int(timeout_ms))
        self._created_ms = _ticks_ms()
        self._on_result = on_result
        self.result = None
        self._last_w = 240

    def _resolve(self, approved):
        if self.result is None:
            self.result = bool(approved)
            if callable(self._on_result):
                self._on_result(self.result)
        return self.result

    def is_expired(self, now_ms=None):
        """Return True if the confirmation dialog exceeded `timeout_ms`."""
        if self.result is not None:
            return False
        now = _ticks_ms() if now_ms is None else now_ms
        if _ticks_diff(now, self._created_ms) >= self.timeout_ms:
            self._resolve(False)
            return True
        return False

    def handle_event(self, evt, now_ms=None):
        """Process input and return `True` (allow), `False` (deny), or `None` (pending)."""
        if self.result is not None:
            return self.result
        if self.is_expired(now_ms):
            return False
        if not evt:
            return None
        etype, code, ch, _mod, tx, _y = evt
        if etype == theme.EVT_TOUCH:
            return self._resolve(tx < (self._last_w // 2))
        if etype != theme.EVT_KEY_DOWN:
            return None
        c_low = (ch or "").lower()
        if code == theme.KEY_ENTER or c_low == "y":
            return self._resolve(True)
        if code in (theme.KEY_ESC, theme.KEY_BACKSPACE) or c_low == "n":
            return self._resolve(False)
        return None

    def draw(self, cv):
        """Render a high-contrast confirmation card with action metadata and key hints."""
        self._last_w = cv.width
        prof = _prof(cv)
        pal = prof.palette
        cv.fill(pal["bg"])
        draw_status_bar(cv, "Confirm: " + self.source)
        draw_footer(cv, "Enter/Y:Allow  Esc/N:Deny")

        box_y = prof.status_h + 4
        box_h = max(32, cv.height - box_y - prof.footer_h - 4)
        lx, rx = prof.safe_x_bounds(box_y, box_y + box_h)
        box_w = max(48, rx - lx)
        cv.fill_rect(lx, box_y, box_w, box_h, pal["surface"])
        cv.rect(lx, box_y, box_w, box_h, pal["focus"])
        max_c = max(6, (box_w - 8) // 8)
        if not prof.mono:
            cv.fill_rect(lx + 1, box_y + 1, box_w - 2, 14, pal["bar_bg"])
            cv.text("APPROVAL REQUIRED", lx + 4, box_y + 4, pal["gold_hi"], max_c)
            y_cur = box_y + 20
        else:
            cv.text("ALLOW?", lx + 4, box_y + 3, pal["white"], max_c)
            y_cur = box_y + 13
        cv.text("Act: " + self.action, lx + 4, y_cur, pal["white"], max_c)
        if self.target and y_cur + 14 < box_y + box_h:
            cv.text("Tgt: " + self.target, lx + 4, y_cur + 12, pal["accent"], max_c)
        if cv.height >= 160:
            btn_y = box_y + box_h - 32
            half_w = max(24, (box_w - 18) // 2)
            cv.fill_rect(lx + 6, btn_y, half_w, 16, pal["ok"])
            cv.text("ALLOW", lx + 12, btn_y + 4, pal["bg"] if not pal["mono"] else theme.BLACK)
            cv.fill_rect(lx + 12 + half_w, btn_y, half_w, 16, pal["err"])
            cv.text("DENY", lx + 18 + half_w, btn_y + 4, pal["white"])
        rem_s = max(
            0, (self.timeout_ms - _ticks_diff(_ticks_ms(), self._created_ms)) // 1000
        )
        if box_h >= 44:
            cv.text("Timeout: {}s".format(rem_s), lx + 4, box_y + box_h - 11, pal["muted"], max_c)
