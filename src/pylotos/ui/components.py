"""Declarative, reactive Dashboard & App UI components (`pylotos.ui.components`).

Every widget renders natively to physical ESP32 displays (TFT, Round GC9A01, 1-bit OLED)
AND serializes cleanly to JSON for the native C `:80`/`:443` Web Dashboard and
`pylotos.org/apps/` Studio without writing a single line of HTML/CSS/JS.
"""

from pylotos.ui import theme
from pylotos.ui.state import Binding


def _val(src, default=""):
    if isinstance(src, Binding):
        return src.get()
    if callable(src):
        try:
            return src()
        except Exception:
            return default
    return default if src is None else src


def _set_val(src, value, on_change=None):
    if isinstance(src, Binding):
        src.set(value)
    if callable(on_change):
        on_change(value)


def _fmt_num(v):
    if isinstance(v, float):
        if v == int(v):
            return str(int(v))
        return "{:.1f}".format(v)
    return str(v)


class Component:
    """Base class for all layout, visualization, and interactive widgets."""

    kind = "component"
    focusable = False
    editable = False

    def __init__(self, id=None):
        self.id = id
        self.last_rect = None  # (x, y, w, h) updated during render for touch hit-testing

    def iter_children(self):
        return ()

    def measure_h(self, prof, w):
        return prof.row_h

    def draw(self, cv, x, y, w, h, ctx):
        pass

    def handle_input(self, action, payload, app):
        return False

    def handle_touch(self, etype, tx, ty, app):
        return False

    def handle_web_event(self, evt, app):
        return False

    def to_web_dict(self):
        return {"type": self.kind, "id": self.id}


# --- Layout Containers ---


class Screen(Component):
    """Top-level tab/page containing a vertical stack of dashboard & control widgets."""

    kind = "screen"

    def __init__(self, title, children=None, id=None, icon=""):
        super().__init__(id=id)
        self.title = str(title or "Screen")
        self.icon = str(icon or "")
        self.children = list(children or [])

    def iter_children(self):
        return self.children

    def to_web_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "icon": self.icon,
            "children": [c.to_web_dict() for c in self.children],
        }


class Grid(Component):
    """Responsive grid collapsing gracefully to 1 column on narrow screens (< 180px) & mobile."""

    kind = "grid"

    def __init__(self, children=None, cols=2, gap=4, id=None):
        super().__init__(id=id)
        self.children = list(children or [])
        self.cols = max(1, int(cols or 2))
        self.gap = max(1, int(gap))

    def iter_children(self):
        return self.children

    def _eff_cols(self, prof, w):
        if not self.children:
            return 1
        max_c = 1 if w < 150 else prof.max_grid_cols
        return max(1, min(self.cols, max_c, len(self.children)))

    def measure_h(self, prof, w):
        if not self.children:
            return 0
        c = self._eff_cols(prof, w)
        gap = 1 if prof.mono else self.gap
        col_w = max(24, (w - gap * (c - 1)) // c)
        total = 0
        i = 0
        while i < len(self.children):
            row_items = self.children[i : i + c]
            rh = max(it.measure_h(prof, col_w) for it in row_items)
            total += rh + (gap if i + c < len(self.children) else 0)
            i += c
        return total

    def draw(self, cv, x, y, w, h, ctx):
        if not self.children:
            return
        prof = cv.profile
        c = self._eff_cols(prof, w)
        gap = 1 if prof.mono else self.gap
        col_w = max(24, (w - gap * (c - 1)) // c)
        cy = y
        i = 0
        while i < len(self.children):
            row_items = self.children[i : i + c]
            rh = max(it.measure_h(prof, col_w) for it in row_items)
            for j, it in enumerate(row_items):
                ix = x + j * (col_w + gap)
                it.last_rect = (ix, cy, col_w, rh)
                it.draw(cv, ix, cy, col_w, rh, ctx)
            cy += rh + gap
            i += c

    def to_web_dict(self):
        return {
            "type": "grid",
            "id": self.id,
            "cols": self.cols,
            "children": [c.to_web_dict() for c in self.children],
        }


class Row(Grid):
    """Horizontal row of widgets (auto-wraps to 1 column on narrow OLED/portrait screens)."""

    kind = "row"

    def __init__(self, children=None, gap=4, id=None):
        items = list(children or [])
        super().__init__(children=items, cols=max(1, len(items)), gap=gap, id=id)

    def to_web_dict(self):
        return {
            "type": "row",
            "id": self.id,
            "children": [c.to_web_dict() for c in self.children],
        }


class Col(Component):
    """Vertical column container."""

    kind = "col"

    def __init__(self, children=None, gap=3, id=None):
        super().__init__(id=id)
        self.children = list(children or [])
        self.gap = max(1, int(gap))

    def iter_children(self):
        return self.children

    def measure_h(self, prof, w):
        gap = 1 if prof.mono else self.gap
        total = 0
        for i, ch in enumerate(self.children):
            total += ch.measure_h(prof, w)
            if i + 1 < len(self.children):
                total += gap
        return total

    def draw(self, cv, x, y, w, h, ctx):
        gap = 1 if cv.profile.mono else self.gap
        cy = y
        for ch in self.children:
            ch_h = ch.measure_h(cv.profile, w)
            ch.last_rect = (x, cy, w, ch_h)
            ch.draw(cv, x, cy, w, ch_h, ctx)
            cy += ch_h + gap

    def to_web_dict(self):
        return {
            "type": "col",
            "id": self.id,
            "children": [c.to_web_dict() for c in self.children],
        }


class Card(Component):
    """Elevated surface panel grouping related telemetry or controls with optional title."""

    kind = "card"

    def __init__(self, title="", children=None, accent=None, id=None):
        super().__init__(id=id)
        self.title = str(title or "")
        self.children = list(children or [])
        self.accent = accent

    def iter_children(self):
        return self.children

    def measure_h(self, prof, w):
        pad = 2 if prof.mono else 4
        inner_w = max(16, w - pad * 2)
        h = pad * 2 + (11 if self.title else 0)
        gap = 1 if prof.mono else 3
        for i, ch in enumerate(self.children):
            h += ch.measure_h(prof, inner_w)
            if i + 1 < len(self.children):
                h += gap
        return h

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        pad = 2 if pal["mono"] else 4
        cv.rrect(x, y, w, h, 2, pal["surface"], fill=True)
        cv.rrect(x, y, w, h, 2, pal["border"], fill=False)
        if self.accent and not pal["mono"]:
            cv.hline(x + 1, y, w - 2, theme.resolve_accent(pal, self.accent))
        cy = y + pad
        if self.title:
            cv.text(self.title, x + pad, cy, pal["muted"], max_chars=max(4, (w - pad * 2) // 8))
            cy += 11
        gap = 1 if pal["mono"] else 3
        inner_w = max(16, w - pad * 2)
        for ch in self.children:
            ch_h = ch.measure_h(cv.profile, inner_w)
            ch.last_rect = (x + pad, cy, inner_w, ch_h)
            ch.draw(cv, x + pad, cy, inner_w, ch_h, ctx)
            cy += ch_h + gap

    def to_web_dict(self):
        return {
            "type": "card",
            "id": self.id,
            "title": self.title,
            "accent": self.accent or "",
            "children": [c.to_web_dict() for c in self.children],
        }


class Divider(Component):
    """Horizontal section divider with optional label."""

    kind = "divider"

    def __init__(self, label="", id=None):
        super().__init__(id=id)
        self.label = str(label or "")

    def measure_h(self, prof, w):
        return 10 if self.label else 5

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        if self.label:
            cv.text(self.label, x, y + 1, pal["muted"], max_chars=max(3, w // 8))
            lx = x + min(w, len(self.label) * 8 + 4)
            if lx < x + w - 4:
                cv.hline(lx, y + 5, x + w - lx, pal["border"])
        else:
            cv.hline(x, y + 2, w, pal["border"])

    def to_web_dict(self):
        return {"type": "divider", "id": self.id, "label": self.label}


# --- Dashboard Data Visualizations ---


class Metric(Component):
    """KPI card displaying a label, bold (2x scaled on TFT) value, unit, and optional trend."""

    kind = "metric"

    def __init__(self, label, value, unit="", trend="", accent="cyan", id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._value = value
        self.unit = str(unit or "")
        self._trend = trend
        self.accent = accent

    def measure_h(self, prof, w):
        if prof.kind == "micro_mono":
            return 22
        if prof.mono:
            return 26
        return 42 if (prof.allow_scaled_text and w >= 88) else 30

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        ac = theme.resolve_accent(pal, self.accent)
        val_s = _fmt_num(_val(self._value, "--"))
        cv.rrect(x, y, w, h, 2, pal["surface"], fill=True)
        cv.rrect(x, y, w, h, 2, pal["border"], fill=False)
        if not pal["mono"]:
            cv.fill_rect(x + 1, y + 1, w - 2, 2, ac)
        pad = 2 if pal["mono"] else 5
        max_c = max(3, (w - pad * 2) // 8)
        cv.text(self.label, x + pad, y + (2 if pal["mono"] else 5), pal["muted"], max_chars=max_c)
        if cv.profile.allow_scaled_text and w >= 88 and len(val_s) * 16 + len(self.unit) * 8 + pad * 2 <= w:
            cv.text_scaled(val_s, x + pad, y + 17, pal["white"], scale=2)
            if self.unit:
                cv.text(self.unit, x + pad + len(val_s) * 16 + 2, y + 23, ac)
        else:
            comb = (val_s + " " + self.unit).strip() if self.unit else val_s
            cv.text(comb, x + pad, y + (12 if pal["mono"] else 16), pal["white"], max_chars=max_c)

    def to_web_dict(self):
        return {
            "type": "metric",
            "id": self.id,
            "label": self.label,
            "value": _val(self._value, "--"),
            "unit": self.unit,
            "trend": str(_val(self._trend, "")),
            "accent": self.accent,
        }


class Gauge(Component):
    """Semi-circular dial gauge (falls back to compact bar on micro OLED)."""

    kind = "gauge"

    def __init__(self, label, value, min=0, max=100, unit="%", accent="gold", id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._value = value
        self.min = min
        self.max = max
        self.unit = str(unit or "")
        self.accent = accent

    def _pct(self):
        v = float(_val(self._value, self.min))
        span = float(self.max - self.min) or 1.0
        return max(0, min(100, int(((v - self.min) / span) * 100)))

    def measure_h(self, prof, w):
        if prof.mono:
            return 24
        return 46 if w >= 92 else 34

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        ac = theme.resolve_accent(pal, self.accent)
        pct = self._pct()
        val_s = _fmt_num(_val(self._value, 0)) + self.unit
        cv.rrect(x, y, w, h, 2, pal["surface"], fill=True)
        cv.rrect(x, y, w, h, 2, pal["border"], fill=False)
        pad = 2 if pal["mono"] else 4
        cv.text(self.label, x + pad, y + 3, pal["muted"], max_chars=max(3, (w - pad * 2) // 8))
        if pal["mono"] or h < 42:
            cv.progress_bar(x + pad, y + 13, w - pad * 2, 7, pct, fg=ac)
            if h >= 30:
                cv.text(val_s, x + pad, y + 22, pal["white"], max_chars=max(3, (w - pad * 2) // 8))
        else:
            r = min(22, (w - 14) // 2, h - 18)
            cv.gauge_arc(x + w // 2, y + h - 12, r, pct, fg=ac)
            vx = x + max(pad, (w - len(val_s) * 8) // 2)
            cv.text(val_s, vx, y + h - 11, pal["white"], max_chars=max(3, (w - pad * 2) // 8))

    def to_web_dict(self):
        return {
            "type": "gauge",
            "id": self.id,
            "label": self.label,
            "value": _val(self._value, 0),
            "min": self.min,
            "max": self.max,
            "unit": self.unit,
            "accent": self.accent,
        }


class ProgressBar(Component):
    """Labeled horizontal progress bar."""

    kind = "progress"

    def __init__(self, label, value, max=100, accent="cyan", id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._value = value
        self.max = max
        self.accent = accent

    def measure_h(self, prof, w):
        return 20 if prof.mono else 24

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        v = float(_val(self._value, 0))
        pct = max(0, min(100, int((v * 100) / (float(self.max) or 1.0))))
        pct_s = "{}%".format(pct)
        cv.text(self.label, x, y + 1, pal["text"], max_chars=max(3, (w - len(pct_s) * 8 - 4) // 8))
        cv.text(pct_s, x + max(0, w - len(pct_s) * 8), y + 1, pal["muted"])
        cv.progress_bar(x, y + 11, w, 8 if pal["mono"] else 10, pct, fg=theme.resolve_accent(pal, self.accent))

    def to_web_dict(self):
        return {
            "type": "progress",
            "id": self.id,
            "label": self.label,
            "value": _val(self._value, 0),
            "max": self.max,
            "accent": self.accent,
        }


class Sparkline(Component):
    """Live mini time-series chart with latest value readout."""

    kind = "sparkline"

    def __init__(self, label, data, unit="", accent="cyan", id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._data = data
        self.unit = str(unit or "")
        self.accent = accent

    def measure_h(self, prof, w):
        return 26 if prof.mono else 38

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        ac = theme.resolve_accent(pal, self.accent)
        pts = _val(self._data, []) or []
        last_s = (_fmt_num(pts[-1]) + self.unit) if pts else "--"
        cv.text(self.label, x, y + 1, pal["muted"], max_chars=max(3, (w - len(last_s) * 8 - 4) // 8))
        cv.text(last_s, x + max(0, w - len(last_s) * 8), y + 1, ac)
        cv.sparkline(x, y + 11, w, max(12, h - 12), pts, col=ac)

    def to_web_dict(self):
        pts = _val(self._data, []) or []
        return {
            "type": "sparkline",
            "id": self.id,
            "label": self.label,
            "data": list(pts),
            "unit": self.unit,
            "accent": self.accent,
        }


class StatusBadge(Component):
    """Labeled semantic status pill (`ok` | `warn` | `err` | `info`)."""

    kind = "badge"

    def __init__(self, label, text, tone="info", id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._text = text
        self._tone = tone

    def measure_h(self, prof, w):
        return 14 if prof.mono else 18

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        txt = str(_val(self._text, ""))
        tn = str(_val(self._tone, "info"))
        bw = len(txt) * 8 + 8
        cv.text(self.label, x, y + 3, pal["muted"], max_chars=max(3, (w - bw - 4) // 8))
        cv.badge(txt, x + max(0, w - bw), y + 1, fg=theme.resolve_accent(pal, tn))

    def to_web_dict(self):
        return {
            "type": "badge",
            "id": self.id,
            "label": self.label,
            "text": str(_val(self._text, "")),
            "tone": str(_val(self._tone, "info")),
        }


class KeyValue(Component):
    """Compact key-value telemetry row."""

    kind = "kv"

    def __init__(self, label, value, accent="white", id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._value = value
        self.accent = accent

    def measure_h(self, prof, w):
        return 12 if prof.mono else 16

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        v = str(_val(self._value, ""))
        vx = x + max(0, w - len(v) * 8)
        cv.text(self.label, x, y + 2, pal["muted"], max_chars=max(3, (vx - x - 4) // 8))
        cv.text(v, vx, y + 2, theme.resolve_accent(pal, self.accent), max_chars=max(3, w // 8))

    def to_web_dict(self):
        return {"type": "kv", "id": self.id, "label": self.label, "value": str(_val(self._value, ""))}


# --- Interactive 6-Input Controls ---


class Button(Component):
    """Action button supporting Enter/Click/Tap/Web Click and optional keyboard shortcut."""

    kind = "button"
    focusable = True

    def __init__(self, label, on_click=None, variant="primary", shortcut=None, id=None):
        super().__init__(id=id)
        self.label = str(label)
        self.on_click = on_click
        self.variant = str(variant or "primary")
        self.shortcut = str(shortcut).lower() if shortcut else None

    def measure_h(self, prof, w):
        return 14 if prof.mono else 22

    def _trigger(self, app):
        if callable(self.on_click):
            self.on_click()
        app.mark_dirty()
        return True

    def handle_input(self, action, payload, app):
        if action == "activate":
            return self._trigger(app)
        return False

    def handle_touch(self, etype, tx, ty, app):
        if etype == theme.EVT_TOUCH:
            return self._trigger(app)
        return False

    def handle_web_event(self, evt, app):
        return self._trigger(app)

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        foc = ctx.is_focused(self)
        if pal["mono"]:
            if foc:
                cv.fill_rect(x, y, w, h, theme.WHITE)
                fg = theme.BLACK
            else:
                cv.rect(x, y, w, h, theme.WHITE)
                fg = theme.WHITE
        else:
            bg = pal["cyan"] if self.variant == "primary" else (pal["red"] if self.variant == "danger" else pal["surface"])
            fg = pal["bg"] if self.variant == "primary" else pal["white"]
            cv.rrect(x, y, w, h, 3, bg, fill=True)
            cv.rrect(x, y, w, h, 3, pal["focus"] if foc else pal["border"], fill=False)
            if foc:
                cv.rect(x + 1, y + 1, w - 2, h - 2, pal["focus"])
        lbl = self.label
        max_c = max(3, (w - 8) // 8)
        if len(lbl) > max_c:
            lbl = lbl[: max(1, max_c - 1)] + "~"
        tx = x + max(2, (w - len(lbl) * 8) // 2)
        cv.text(lbl, tx, y + max(2, (h - 8) // 2), fg)

    def to_web_dict(self):
        return {"type": "button", "id": self.id, "label": self.label, "variant": self.variant}


class Switch(Component):
    """Boolean toggle switch controllable via Enter/Click/Left/Right/Tap/Web."""

    kind = "switch"
    focusable = True

    def __init__(self, label, value=False, on_change=None, id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._value = value
        self.on_change = on_change

    def get(self):
        return bool(_val(self._value, False))

    def set(self, val, app):
        nv = bool(val)
        if not isinstance(self._value, Binding):
            self._value = nv
        _set_val(self._value, nv, self.on_change)
        app.mark_dirty()
        return True

    def handle_input(self, action, payload, app):
        if action == "activate":
            return self.set(not self.get(), app)
        if action == "inc":
            return self.set(True, app)
        if action == "dec":
            return self.set(False, app)
        return False

    def handle_touch(self, etype, tx, ty, app):
        if etype == theme.EVT_TOUCH:
            return self.set(not self.get(), app)
        return False

    def handle_web_event(self, evt, app):
        return self.set(bool(evt.get("value", not self.get())), app)

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        foc = ctx.is_focused(self)
        on = self.get()
        if foc:
            cv.fill_rect(x, y, w, h, pal["selected"])
            if not pal["mono"]:
                cv.fill_rect(x, y, 3, h, pal["focus"])
        fg = pal["selected_fg"] if foc else pal["text"]
        pill = "[ON]" if on else "[--]"
        pw = len(pill) * 8
        ty = y + max(2, (h - 8) // 2)
        cv.text(self.label, x + 5, ty, fg, max_chars=max(3, (w - pw - 10) // 8))
        pcol = pal["selected_fg"] if (foc and pal["mono"]) else (pal["ok"] if on else pal["muted"])
        cv.text(pill, x + max(2, w - pw - 4), ty, pcol)

    def to_web_dict(self):
        return {"type": "switch", "id": self.id, "label": self.label, "value": self.get()}


class Slider(Component):
    """Numeric range slider supporting 1-btn wrap edit, rotary turn, keyboard L/R, touch drag, and Web."""

    kind = "slider"
    focusable = True
    editable = True

    def __init__(self, label, value=0, min=0, max=100, step=1, unit="", on_change=None, id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._value = value
        self.min = min
        self.max = max
        self.step = step if step else 1
        self.unit = str(unit or "")
        self.on_change = on_change

    def get(self):
        return _val(self._value, self.min)

    def set(self, val, app):
        v = max(self.min, min(self.max, val))
        if isinstance(self.step, int) and isinstance(self.min, int):
            v = int(round(v))
        else:
            v = round(float(v), 2)
        if not isinstance(self._value, Binding):
            self._value = v
        _set_val(self._value, v, self.on_change)
        app.mark_dirty()
        return True

    def step_by(self, delta, app, wrap=False):
        cur = self.get()
        nv = cur + delta * self.step
        if wrap and nv > self.max:
            nv = self.min
        elif wrap and nv < self.min:
            nv = self.max
        return self.set(nv, app)

    def measure_h(self, prof, w):
        return 22 if prof.mono else 28

    def handle_input(self, action, payload, app):
        wrap = app.input_profile.primary == "single_btn"
        if action == "inc":
            return self.step_by(1, app, wrap=wrap)
        if action == "dec":
            return self.step_by(-1, app, wrap=wrap)
        return False

    def handle_touch(self, etype, tx, ty, app):
        if etype in (theme.EVT_TOUCH, theme.EVT_TOUCH_MOVE) and self.last_rect:
            rx, _ry, rw, _rh = self.last_rect
            bar_x = rx + 4
            bar_w = max(8, rw - 8)
            frac = max(0.0, min(1.0, (tx - bar_x) / float(bar_w)))
            raw = self.min + frac * (self.max - self.min)
            snapped = self.min + round((raw - self.min) / float(self.step)) * self.step
            return self.set(snapped, app)
        return False

    def handle_web_event(self, evt, app):
        try:
            return self.set(float(evt.get("value", self.get())), app)
        except Exception:
            return False

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        foc = ctx.is_focused(self)
        ed = ctx.is_editing(self)
        if foc:
            cv.fill_rect(x, y, w, h, pal["selected"])
            if not pal["mono"]:
                cv.fill_rect(x, y, 3, h, pal["edit"] if ed else pal["focus"])
        fg = pal["selected_fg"] if foc else pal["text"]
        v = self.get()
        vs = (_fmt_num(v) + self.unit) + ("*" if ed else "")
        cv.text(self.label, x + 5, y + 2, fg, max_chars=max(3, (w - len(vs) * 8 - 10) // 8))
        cv.text(vs, x + max(2, w - len(vs) * 8 - 4), y + 2, pal["selected_fg"] if (foc and pal["mono"]) else pal["gold_hi"])
        span = float(self.max - self.min) or 1.0
        pct = max(0, min(100, int(((float(v) - self.min) / span) * 100)))
        bar_fg = theme.BLACK if (foc and pal["mono"]) else (pal["edit"] if ed else pal["accent"])
        bar_bg = theme.WHITE if (foc and pal["mono"]) else pal["bg"]
        cv.progress_bar(x + 5, y + 13, max(12, w - 10), 7 if pal["mono"] else 10, pct, fg=bar_fg, bg=bar_bg)

    def to_web_dict(self):
        return {
            "type": "slider",
            "id": self.id,
            "label": self.label,
            "value": self.get(),
            "min": self.min,
            "max": self.max,
            "step": self.step,
            "unit": self.unit,
        }


class NumberField(Slider):
    """Numeric stepper widget (same 6-input semantics as Slider, renders `<input type=number>` on Web)."""

    kind = "number"

    def to_web_dict(self):
        d = super().to_web_dict()
        d["type"] = "number"
        return d


class Select(Component):
    """Multi-option selector cycling cleanly on 1-button, rotary, keyboard, touch, and Web."""

    kind = "select"
    focusable = True
    editable = True

    def __init__(self, label, value=None, options=None, on_change=None, id=None):
        super().__init__(id=id)
        self.label = str(label)
        self.options = list(options or [])
        self._value = value if value is not None else (self.options[0] if self.options else "")
        self.on_change = on_change

    def get(self):
        cur = _val(self._value, "")
        if not cur and self.options:
            return self.options[0]
        return cur

    def set(self, val, app):
        if self.options and val not in self.options:
            for opt in self.options:
                if str(opt) == str(val):
                    val = opt
                    break
        if not isinstance(self._value, Binding):
            self._value = val
        _set_val(self._value, val, self.on_change)
        app.mark_dirty()
        return True

    def cycle(self, delta, app):
        if not self.options:
            return False
        cur = self.get()
        idx = self.options.index(cur) if cur in self.options else 0
        return self.set(self.options[(idx + delta) % len(self.options)], app)

    def handle_input(self, action, payload, app):
        if action in ("inc", "activate"):
            return self.cycle(1, app)
        if action == "dec":
            return self.cycle(-1, app)
        return False

    def handle_touch(self, etype, tx, ty, app):
        if etype == theme.EVT_TOUCH:
            return self.cycle(1, app)
        return False

    def handle_web_event(self, evt, app):
        return self.set(evt.get("value", self.get()), app)

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        foc = ctx.is_focused(self)
        ed = ctx.is_editing(self)
        if foc:
            cv.fill_rect(x, y, w, h, pal["selected"])
            if not pal["mono"]:
                cv.fill_rect(x, y, 3, h, pal["edit"] if ed else pal["focus"])
        fg = pal["selected_fg"] if foc else pal["text"]
        vs = "<{}>".format(self.get()) if ed else str(self.get())
        ty = y + max(2, (h - 8) // 2)
        cv.text(self.label, x + 5, ty, fg, max_chars=max(3, (w - len(vs) * 8 - 10) // 8))
        vcol = pal["selected_fg"] if (foc and pal["mono"]) else (pal["edit"] if ed else pal["accent"])
        cv.text(vs, x + max(2, w - len(vs) * 8 - 4), ty, vcol)

    def to_web_dict(self):
        return {
            "type": "select",
            "id": self.id,
            "label": self.label,
            "value": self.get(),
            "options": list(self.options),
        }


class TextField(Component):
    """Editable text/password field opening adaptive `TextInputModal` on-device and `<input>` on Web."""

    kind = "text"
    focusable = True

    def __init__(self, label, value="", password=False, placeholder="", on_change=None, id=None):
        super().__init__(id=id)
        self.label = str(label)
        self._value = value
        self.password = bool(password)
        self.placeholder = str(placeholder or "")
        self.on_change = on_change

    def get(self):
        return str(_val(self._value, "") or "")

    def set(self, val, app):
        sv = str(val or "")
        if not isinstance(self._value, Binding):
            self._value = sv
        _set_val(self._value, sv, self.on_change)
        app.mark_dirty()
        return True

    def handle_input(self, action, payload, app):
        if action == "activate":
            app.open_text_editor(self)
            return True
        return False

    def handle_touch(self, etype, tx, ty, app):
        if etype == theme.EVT_TOUCH:
            app.open_text_editor(self)
            return True
        return False

    def handle_web_event(self, evt, app):
        return self.set(evt.get("value", ""), app)

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        foc = ctx.is_focused(self)
        if foc:
            cv.fill_rect(x, y, w, h, pal["selected"])
            if not pal["mono"]:
                cv.fill_rect(x, y, 3, h, pal["focus"])
        fg = pal["selected_fg"] if foc else pal["text"]
        raw = self.get()
        shown = ("*" * len(raw)) if (self.password and raw) else (raw or self.placeholder or "...")
        ty = y + max(2, (h - 8) // 2)
        max_v = max(4, (w // 2) // 8)
        if len(shown) > max_v:
            shown = shown[: max(1, max_v - 1)] + "~"
        cv.text(self.label, x + 5, ty, fg, max_chars=max(3, (w - len(shown) * 8 - 10) // 8))
        cv.text(shown, x + max(2, w - len(shown) * 8 - 4), ty, pal["selected_fg"] if (foc and pal["mono"]) else pal["accent"])

    def to_web_dict(self):
        return {
            "type": "text",
            "id": self.id,
            "label": self.label,
            "value": "" if self.password else self.get(),
            "password": self.password,
            "placeholder": self.placeholder,
        }


class ListView(Component):
    """Selectable list of items (`[(label, badge), ...]` or `[str, ...]`)."""

    kind = "list"
    focusable = True
    editable = True

    def __init__(self, items=None, on_select=None, id=None):
        super().__init__(id=id)
        self._items = items or []
        self.on_select = on_select
        self.selected = 0

    def _norm_items(self):
        raw = _val(self._items, []) or []
        out = []
        for it in raw:
            if isinstance(it, dict):
                out.append((str(it.get("label", "")), str(it.get("value", ""))))
            elif isinstance(it, (tuple, list)) and len(it) >= 2:
                out.append((str(it[0]), str(it[1])))
            else:
                out.append((str(it), ""))
        return out

    def measure_h(self, prof, w):
        n = max(1, min(6, len(self._norm_items())))
        return n * max(12, prof.row_h - 2)

    def handle_input(self, action, payload, app):
        items = self._norm_items()
        if not items:
            return False
        if action == "inc":
            self.selected = (self.selected + 1) % len(items)
            app.mark_dirty()
            return True
        if action == "dec":
            self.selected = (self.selected - 1) % len(items)
            app.mark_dirty()
            return True
        if action == "activate":
            if callable(self.on_select):
                self.on_select(self.selected, items[self.selected][0])
            app.mark_dirty()
            return True
        return False

    def handle_touch(self, etype, tx, ty, app):
        items = self._norm_items()
        if etype == theme.EVT_TOUCH and self.last_rect and items:
            _rx, ry, _rw, rh = self.last_rect
            row_h = max(12, rh // len(items))
            idx = max(0, min(len(items) - 1, (ty - ry) // row_h))
            self.selected = idx
            if callable(self.on_select):
                self.on_select(idx, items[idx][0])
            app.mark_dirty()
            return True
        return False

    def handle_web_event(self, evt, app):
        items = self._norm_items()
        idx = int(evt.get("value", 0))
        if 0 <= idx < len(items):
            self.selected = idx
            if callable(self.on_select):
                self.on_select(idx, items[idx][0])
            app.mark_dirty()
            return True
        return False

    def draw(self, cv, x, y, w, h, ctx):
        pal = cv.palette
        items = self._norm_items()
        if not items:
            return
        row_h = max(12, cv.profile.row_h - 2)
        foc = ctx.is_focused(self)
        for i, (lbl, val) in enumerate(items[:6]):
            ry = y + i * row_h
            sel = foc and i == self.selected
            if sel:
                cv.fill_rect(x, ry, w, row_h - 1, pal["selected"])
            fg = pal["selected_fg"] if sel else pal["text"]
            cv.text(lbl, x + 4, ry + 2, fg, max_chars=max(3, (w - len(val) * 8 - 10) // 8))
            if val:
                cv.text(val, x + max(2, w - len(val) * 8 - 4), ry + 2, pal["accent"])

    def to_web_dict(self):
        return {
            "type": "list",
            "id": self.id,
            "items": [{"label": lbl, "value": val} for lbl, val in self._norm_items()],
        }


class CanvasBox(Component):
    """Escape hatch allowing custom `Canvas` pixel drawing inside any declarative `ui.App`."""

    kind = "canvas"

    def __init__(self, height=48, draw=None, label="", id=None):
        super().__init__(id=id)
        self._height = max(16, int(height))
        self._draw_fn = draw
        self.label = str(label or "Custom Canvas")

    def measure_h(self, prof, w):
        return min(self._height, max(18, prof.height - 24)) if prof.present else self._height

    def draw(self, cv, x, y, w, h, ctx):
        if callable(self._draw_fn):
            self._draw_fn(cv, x, y, w, h)

    def to_web_dict(self):
        return {"type": "kv", "id": self.id, "label": self.label, "value": "[On-Device Canvas]"}
