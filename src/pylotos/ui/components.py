"""Declarative, reactive Dashboard & App UI components (`pylotos.ui.components`).

Every widget renders natively to physical ESP32 displays (TFT, Round GC9A01, 1-bit OLED)
AND serializes cleanly to JSON for the native C `:80`/`:443` Web Dashboard and
`pylotos.org/apps/` Studio without writing a single line of HTML/CSS/JS.
"""

from pylotos.ui import css, theme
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


def _fmt_num(v):
    if isinstance(v, float):
        if v == int(v):
            return str(int(v))
        return "{:.1f}".format(v)
    return str(v)


def _web_children(children):
    return [c.to_web_dict() for c in children]


def _stack_h(children, prof, w, gap):
    vis = [ch for ch in children if not ch._is_hidden()]
    total = 0
    for i, ch in enumerate(vis):
        total += ch.measure_h(prof, w)
        if i + 1 < len(vis):
            total += gap
    return total


def _stack_draw(children, cv, x, y, w, gap, ctx):
    cy = y
    for ch in children:
        if ch._is_hidden():
            ch.last_rect = None
            continue
        ch_h = ch.measure_h(cv.profile, w)
        ch.last_rect = (x, cy, w, ch_h)
        ch.draw(cv, x, cy, w, ch_h, ctx)
        cy += ch_h + gap


def _schedule_coro(coro, app):
    async def _run():
        try:
            await coro
        except Exception:
            pass
        finally:
            app.mark_dirty()

    runner = _run()
    try:
        task = theme.asyncio.create_task(runner)
        tasks = getattr(app, "_bg_tasks", None)
        if tasks is not None and hasattr(task, "add_done_callback"):
            tasks.add(task)
            task.add_done_callback(tasks.discard)
    except RuntimeError:
        if hasattr(theme.asyncio, "run"):
            theme.asyncio.run(runner)
        else:
            if hasattr(runner, "close"):
                runner.close()
            if hasattr(coro, "close"):
                coro.close()


class Component:
    """Base class for all layout, visualization, and interactive widgets."""

    kind = "component"
    focusable = False
    editable = False

    def __init__(self, id=None, cls="", style=None):
        self.id = id
        self.cls = str(cls or "").strip()
        self.style = dict(style) if isinstance(style, dict) else {}
        self._rstyle = {}
        self._svars = {}
        self.last_rect = None  # (x, y, w, h) updated during render for touch hit-testing

    def _is_hidden(self):
        return str(self._rstyle.get("display", "")).lower() == "none"

    def _style_text(self, prop, fallback):
        v = self._rstyle.get(prop)
        return str(v) if (v is not None and v != "") else fallback

    def _style_color(self, pal, prop, fallback):
        v = self._rstyle.get(prop)
        if v is None or v == "":
            return fallback
        return css.resolve_color(pal, v, fallback=fallback, vars_dict=self._svars)

    def _with_web_meta(self, d):
        if self.cls:
            d["cls"] = self.cls
        if self.style:
            d["style"] = self.style
        return d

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
        return self._with_web_meta({"type": self.kind, "id": self.id})


# --- Layout Containers ---


class Screen(Component):
    """Top-level tab/page containing a vertical stack of dashboard & control widgets."""

    kind = "screen"

    def __init__(self, title, children=None, id=None, icon="", cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.title = str(title or "Screen")
        self.icon = str(icon or "")
        self.children = list(children or [])

    def iter_children(self):
        return self.children

    def to_web_dict(self):
        return self._with_web_meta({
            "id": self.id,
            "title": self.title,
            "icon": self.icon,
            "children": _web_children(self.children),
        })


class Grid(Component):
    """Responsive grid collapsing gracefully to 1 column on narrow screens (< 180px) & mobile."""

    kind = "grid"

    def __init__(self, children=None, cols=2, gap=4, id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.children = list(children or [])
        self.cols = max(1, int(cols or 2))
        self.gap = max(1, int(gap))

    def iter_children(self):
        return self.children

    def _visible_children(self):
        return [ch for ch in self.children if not ch._is_hidden()]

    def _eff_cols(self, prof, w, vis_count=None):
        n = len(self._visible_children()) if vis_count is None else vis_count
        if n <= 0:
            return 1
        max_c = 1 if w < 150 else prof.max_grid_cols
        raw_cols = self._rstyle.get("cols")
        want = int(raw_cols) if (isinstance(raw_cols, int) and raw_cols >= 1) else self.cols
        if self.kind == "row" and str(self._rstyle.get("direction", "")).lower() == "column":
            return 1
        return max(1, min(want, max_c, n))

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        vis = self._visible_children()
        if not vis:
            return 0
        c = self._eff_cols(prof, w, len(vis))
        raw_gap = self._rstyle.get("gap")
        gap = 1 if prof.mono else (int(raw_gap) if isinstance(raw_gap, int) and raw_gap >= 0 else self.gap)
        col_w = max(24, (w - gap * (c - 1)) // c)
        total = 0
        i = 0
        while i < len(vis):
            row_items = vis[i : i + c]
            rh = max(it.measure_h(prof, col_w) for it in row_items)
            total += rh + (gap if i + c < len(vis) else 0)
            i += c
        return total

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        vis = self._visible_children()
        if not vis:
            return
        prof = cv.profile
        c = self._eff_cols(prof, w, len(vis))
        raw_gap = self._rstyle.get("gap")
        gap = 1 if prof.mono else (int(raw_gap) if isinstance(raw_gap, int) and raw_gap >= 0 else self.gap)
        col_w = max(24, (w - gap * (c - 1)) // c)
        cy = y
        i = 0
        while i < len(vis):
            row_items = vis[i : i + c]
            rh = max(it.measure_h(prof, col_w) for it in row_items)
            for j, it in enumerate(row_items):
                ix = x + j * (col_w + gap)
                it.last_rect = (ix, cy, col_w, rh)
                it.draw(cv, ix, cy, col_w, rh, ctx)
            cy += rh + gap
            i += c

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "grid",
            "id": self.id,
            "cols": self.cols,
            "children": _web_children(self.children),
        })


class Row(Grid):
    """Horizontal row of widgets (auto-wraps to 1 column on narrow OLED/portrait screens)."""

    kind = "row"

    def __init__(self, children=None, gap=4, id=None, cls="", style=None):
        items = list(children or [])
        super().__init__(children=items, cols=max(1, len(items)), gap=gap, id=id, cls=cls, style=style)

    def to_web_dict(self):
        return self._with_web_meta({"type": "row", "id": self.id, "children": _web_children(self.children)})


class Col(Component):
    """Vertical column container."""

    kind = "col"

    def __init__(self, children=None, gap=3, id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.children = list(children or [])
        self.gap = max(1, int(gap))

    def iter_children(self):
        return self.children

    def _eff_gap(self, prof):
        if prof.mono:
            return 1
        rg = self._rstyle.get("gap")
        return int(rg) if isinstance(rg, int) and rg >= 0 else self.gap

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return _stack_h(self.children, prof, w, self._eff_gap(prof))

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        _stack_draw(self.children, cv, x, y, w, self._eff_gap(cv.profile), ctx)

    def to_web_dict(self):
        return self._with_web_meta({"type": "col", "id": self.id, "children": _web_children(self.children)})


class Card(Component):
    """Elevated surface panel grouping related telemetry or controls with optional title."""

    kind = "card"

    def __init__(self, title="", children=None, accent=None, id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.title = str(title or "")
        self.children = list(children or [])
        self.accent = accent

    def iter_children(self):
        return self.children

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        rp = self._rstyle.get("padding")
        pad = 2 if prof.mono else (max(1, int(rp)) if isinstance(rp, int) and rp >= 0 else 4)
        inner_w = max(16, w - pad * 2)
        ttl = self._style_text("title", self.title)
        rg = self._rstyle.get("gap")
        gap = 1 if prof.mono else (int(rg) if isinstance(rg, int) and rg >= 0 else 3)
        return pad * 2 + (11 if ttl else 0) + _stack_h(self.children, prof, inner_w, gap)

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        rp = self._rstyle.get("padding")
        pad = 2 if pal["mono"] else (max(1, int(rp)) if isinstance(rp, int) and rp >= 0 else 4)
        bg = self._style_color(pal, "background", pal["surface"])
        bdr = self._style_color(pal, "border_color", pal["border"])
        rad = self._rstyle.get("border_radius")
        r = max(0, int(rad)) if isinstance(rad, int) else 2
        cv.rrect(x, y, w, h, r, bg, fill=True)
        cv.rrect(x, y, w, h, r, bdr, fill=False)
        eff_acc = self._rstyle.get("accent") or self.accent
        if eff_acc and not pal["mono"]:
            cv.hline(x + 1, y, w - 2, css.resolve_color(pal, eff_acc, pal["cyan"], self._svars))
        cy = y + pad
        ttl = self._style_text("title", self.title)
        if ttl:
            cv.text(ttl, x + pad, cy, self._style_color(pal, "color", pal["muted"]), max_chars=max(4, (w - pad * 2) // 8))
            cy += 11
        rg = self._rstyle.get("gap")
        gap = 1 if pal["mono"] else (int(rg) if isinstance(rg, int) and rg >= 0 else 3)
        _stack_draw(self.children, cv, x + pad, cy, max(16, w - pad * 2), gap, ctx)

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "card",
            "id": self.id,
            "title": self.title,
            "accent": self.accent or "",
            "children": _web_children(self.children),
        })


class Divider(Component):
    """Horizontal section divider with optional label."""

    kind = "divider"

    def __init__(self, label="", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label or "")

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        lbl = self._style_text("label", self.label)
        return 10 if lbl else 5

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        lbl = self._style_text("label", self.label)
        if lbl:
            cv.text(lbl, x, y + 1, self._style_color(pal, "color", pal["muted"]), max_chars=max(3, w // 8))
            lx = x + min(w, len(lbl) * 8 + 4)
            if lx < x + w - 4:
                cv.hline(lx, y + 5, x + w - lx, self._style_color(pal, "border_color", pal["border"]))
        else:
            cv.hline(x, y + 2, w, self._style_color(pal, "border_color", pal["border"]))

    def to_web_dict(self):
        return self._with_web_meta({"type": "divider", "id": self.id, "label": self.label})


# --- Dashboard Data Visualizations ---


class Metric(Component):
    """KPI card displaying a label, bold (2x scaled on TFT) value, unit, and optional trend."""

    kind = "metric"

    def __init__(self, label, value, unit="", trend="", accent="cyan", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label)
        self._value = value
        self.unit = str(unit or "")
        self._trend = trend
        self.accent = accent

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        if prof.kind == "micro_mono":
            return 22
        if prof.mono:
            return 26
        return 42 if (prof.allow_scaled_text and w >= 88) else 30

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        ac = css.resolve_color(pal, self._rstyle.get("accent") or self.accent, pal["cyan"], self._svars)
        val_s = _fmt_num(_val(self._value, "--"))
        bg = self._style_color(pal, "background", pal["surface"])
        bdr = self._style_color(pal, "border_color", pal["border"])
        rad = self._rstyle.get("border_radius")
        r = max(0, int(rad)) if isinstance(rad, int) else 2
        cv.rrect(x, y, w, h, r, bg, fill=True)
        cv.rrect(x, y, w, h, r, bdr, fill=False)
        if not pal["mono"]:
            cv.fill_rect(x + 1, y + 1, w - 2, 2, ac)
        pad = 2 if pal["mono"] else 5
        max_c = max(3, (w - pad * 2) // 8)
        lbl = self._style_text("label", self.label)
        cv.text(lbl, x + pad, y + (2 if pal["mono"] else 5), pal["muted"], max_chars=max_c)
        val_col = self._style_color(pal, "color", pal["white"])
        if cv.profile.allow_scaled_text and w >= 88 and len(val_s) * 16 + len(self.unit) * 8 + pad * 2 <= w:
            cv.text_scaled(val_s, x + pad, y + 17, val_col, scale=2)
            if self.unit:
                cv.text(self.unit, x + pad + len(val_s) * 16 + 2, y + 23, ac)
        else:
            comb = (val_s + " " + self.unit).strip() if self.unit else val_s
            cv.text(comb, x + pad, y + (12 if pal["mono"] else 16), val_col, max_chars=max_c)

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "metric",
            "id": self.id,
            "label": self.label,
            "value": _val(self._value, "--"),
            "unit": self.unit,
            "trend": str(_val(self._trend, "")),
            "accent": self.accent,
        })


class Gauge(Component):
    """Semi-circular dial gauge (falls back to compact bar on micro OLED)."""

    kind = "gauge"

    def __init__(self, label, value, min=0, max=100, unit="%", accent="gold", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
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
        if self._is_hidden():
            return 0
        if prof.mono:
            return 24
        return 46 if w >= 92 else 34

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        ac = css.resolve_color(pal, self._rstyle.get("accent") or self.accent, pal["gold"], self._svars)
        pct = self._pct()
        val_s = _fmt_num(_val(self._value, 0)) + self.unit
        bg = self._style_color(pal, "background", pal["surface"])
        bdr = self._style_color(pal, "border_color", pal["border"])
        cv.rrect(x, y, w, h, 2, bg, fill=True)
        cv.rrect(x, y, w, h, 2, bdr, fill=False)
        pad = 2 if pal["mono"] else 4
        lbl = self._style_text("label", self.label)
        val_col = self._style_color(pal, "color", pal["white"])
        cv.text(lbl, x + pad, y + 3, pal["muted"], max_chars=max(3, (w - pad * 2) // 8))
        if pal["mono"] or h < 42:
            cv.progress_bar(x + pad, y + 13, w - pad * 2, 7, pct, fg=ac)
            if h >= 30:
                cv.text(val_s, x + pad, y + 22, val_col, max_chars=max(3, (w - pad * 2) // 8))
        else:
            r = min(22, (w - 14) // 2, h - 18)
            cv.gauge_arc(x + w // 2, y + h - 12, r, pct, fg=ac)
            vx = x + max(pad, (w - len(val_s) * 8) // 2)
            cv.text(val_s, vx, y + h - 11, val_col, max_chars=max(3, (w - pad * 2) // 8))

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "gauge",
            "id": self.id,
            "label": self.label,
            "value": _val(self._value, 0),
            "min": self.min,
            "max": self.max,
            "unit": self.unit,
            "accent": self.accent,
        })


class ProgressBar(Component):
    """Labeled horizontal progress bar."""

    kind = "progress"

    def __init__(self, label, value, max=100, accent="cyan", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label)
        self._value = value
        self.max = max
        self.accent = accent

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return 20 if prof.mono else 24

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        v = float(_val(self._value, 0))
        pct = max(0, min(100, int((v * 100) / (float(self.max) or 1.0))))
        pct_s = "{}%".format(pct)
        lbl = self._style_text("label", self.label)
        fg = css.resolve_color(pal, self._rstyle.get("accent") or self.accent, pal["cyan"], self._svars)
        cv.text(lbl, x, y + 1, self._style_color(pal, "color", pal["text"]), max_chars=max(3, (w - len(pct_s) * 8 - 4) // 8))
        cv.text(pct_s, x + max(0, w - len(pct_s) * 8), y + 1, pal["muted"])
        cv.progress_bar(x, y + 11, w, 8 if pal["mono"] else 10, pct, fg=fg)

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "progress",
            "id": self.id,
            "label": self.label,
            "value": _val(self._value, 0),
            "max": self.max,
            "accent": self.accent,
        })


class Sparkline(Component):
    """Live mini time-series chart with latest value readout."""

    kind = "sparkline"

    def __init__(self, label, data, unit="", accent="cyan", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label)
        self._data = data
        self.unit = str(unit or "")
        self.accent = accent

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return 26 if prof.mono else 38

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        ac = css.resolve_color(pal, self._rstyle.get("accent") or self.accent, pal["cyan"], self._svars)
        pts = _val(self._data, []) or []
        last_s = (_fmt_num(pts[-1]) + self.unit) if pts else "--"
        lbl = self._style_text("label", self.label)
        cv.text(lbl, x, y + 1, self._style_color(pal, "color", pal["muted"]), max_chars=max(3, (w - len(last_s) * 8 - 4) // 8))
        cv.text(last_s, x + max(0, w - len(last_s) * 8), y + 1, ac)
        cv.sparkline(x, y + 11, w, max(12, h - 12), pts, col=ac)

    def to_web_dict(self):
        pts = _val(self._data, []) or []
        return self._with_web_meta({
            "type": "sparkline",
            "id": self.id,
            "label": self.label,
            "data": list(pts),
            "unit": self.unit,
            "accent": self.accent,
        })


class StatusBadge(Component):
    """Labeled semantic status pill (`ok` | `warn` | `err` | `info`)."""

    kind = "badge"

    def __init__(self, label, text, tone="info", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label)
        self._text = text
        self._tone = tone

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return 14 if prof.mono else 18

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        txt = str(_val(self._text, ""))
        tn = str(_val(self._tone, "info"))
        bw = len(txt) * 8 + 8
        lbl = self._style_text("label", self.label)
        cv.text(lbl, x, y + 3, self._style_color(pal, "color", pal["muted"]), max_chars=max(3, (w - bw - 4) // 8))
        fg = css.resolve_color(pal, self._rstyle.get("accent") or tn, pal["info"], self._svars)
        cv.badge(txt, x + max(0, w - bw), y + 1, fg=fg)

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "badge",
            "id": self.id,
            "label": self.label,
            "text": str(_val(self._text, "")),
            "tone": str(_val(self._tone, "info")),
        })


class KeyValue(Component):
    """Compact key-value telemetry row."""

    kind = "kv"

    def __init__(self, label, value, accent="white", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label)
        self._value = value
        self.accent = accent

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return 12 if prof.mono else 16

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        pal = cv.palette
        v = str(_val(self._value, ""))
        vx = x + max(0, w - len(v) * 8)
        lbl = self._style_text("label", self.label)
        cv.text(lbl, x, y + 2, pal["muted"], max_chars=max(3, (vx - x - 4) // 8))
        val_col = self._style_color(pal, "color", css.resolve_color(pal, self._rstyle.get("accent") or self.accent, pal["white"], self._svars))
        cv.text(v, vx, y + 2, val_col, max_chars=max(3, w // 8))

    def to_web_dict(self):
        return self._with_web_meta({"type": "kv", "id": self.id, "label": self.label, "value": str(_val(self._value, ""))})


# --- Interactive 6-Input Controls ---


class Button(Component):
    """Action button supporting Enter/Click/Tap/Web Click and optional keyboard shortcut."""

    kind = "button"
    focusable = True

    def __init__(self, label, on_click=None, variant="primary", shortcut=None, id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label)
        self.on_click = on_click
        self.variant = str(variant or "primary")
        self.shortcut = str(shortcut).lower() if shortcut else None

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return 14 if prof.mono else (20 if (prof.is_round and prof.height <= 240) else 22)

    def _trigger(self, app):
        if callable(self.on_click):
            res = self.on_click()
            if res is not None and (hasattr(res, "send") or hasattr(res, "__next__")):
                _schedule_coro(res, app)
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
        if self._is_hidden():
            return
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
            default_bg = pal["cyan"] if self.variant == "primary" else (pal["red"] if self.variant == "danger" else pal["surface"])
            default_fg = pal["bg"] if self.variant == "primary" else pal["white"]
            bg = self._style_color(pal, "background", default_bg)
            fg = self._style_color(pal, "color", default_fg)
            bdr = pal["focus"] if foc else self._style_color(pal, "border_color", pal["border"])
            rad = self._rstyle.get("border_radius")
            r = max(0, int(rad)) if isinstance(rad, int) else 3
            cv.rrect(x, y, w, h, r, bg, fill=True)
            cv.rrect(x, y, w, h, r, bdr, fill=False)
            if foc:
                cv.rect(x + 1, y + 1, w - 2, h - 2, pal["focus"])
        lbl = self._style_text("label", self.label)
        max_c = max(3, (w - 2) // 8)
        if len(lbl) > max_c:
            lbl = lbl[: max(1, max_c - 1)] + "~"
        tx = x + max(1, (w - len(lbl) * 8) // 2)
        cv.text(lbl, tx, y + max(2, (h - 8) // 2), fg)

    def to_web_dict(self):
        return self._with_web_meta({"type": "button", "id": self.id, "label": self.label, "variant": self.variant})


class _Control(Component):
    """Shared focus/edit highlight and value commit plumbing for interactive form rows."""

    focusable = True

    def __init__(self, label, value, on_change=None, id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self.label = str(label)
        self._value = value
        self.on_change = on_change

    def _commit(self, val, app):
        if isinstance(self._value, Binding):
            self._value.set(val)
        else:
            self._value = val
        if callable(self.on_change):
            self.on_change(val)
        app.mark_dirty()
        return True

    def _draw_row(self, cv, x, y, w, h, ctx, val_s, val_col, ed=False, top=False):
        pal = cv.palette
        foc = ctx.is_focused(self)
        if foc:
            cv.fill_rect(x, y, w, h, pal["selected"])
            if not pal["mono"]:
                cv.fill_rect(x, y, 3, h, pal["edit"] if ed else pal["focus"])
        elif self._rstyle.get("background") and not pal["mono"]:
            cv.fill_rect(x, y, w, h, self._style_color(pal, "background", pal["surface"]))
        ty = (y + 2) if top else (y + max(2, (h - 8) // 2))
        vw = len(val_s) * 8
        lbl = self._style_text("label", self.label)
        lbl_col = pal["selected_fg"] if foc else self._style_color(pal, "color", pal["text"])
        cv.text(
            lbl,
            x + 5,
            ty,
            lbl_col,
            max_chars=max(3, (w - vw - 10) // 8),
        )
        cv.text(
            val_s,
            x + max(2, w - vw - 4),
            ty,
            pal["selected_fg"] if (foc and pal["mono"]) else val_col,
        )
        return foc


class Switch(_Control):
    """Boolean toggle switch controllable via Enter/Click/Left/Right/Tap/Web."""

    kind = "switch"

    def __init__(self, label, value=False, on_change=None, id=None, cls="", style=None):
        super().__init__(label, value, on_change=on_change, id=id, cls=cls, style=style)

    def get(self):
        return bool(_val(self._value, False))

    def set(self, val, app):
        return self._commit(bool(val), app)

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return super().measure_h(prof, w)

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
        if self._is_hidden():
            return
        pal = cv.palette
        on = self.get()
        self._draw_row(cv, x, y, w, h, ctx, "[ON]" if on else "[--]", pal["ok"] if on else pal["muted"])

    def to_web_dict(self):
        return self._with_web_meta({"type": "switch", "id": self.id, "label": self.label, "value": self.get()})


class Slider(_Control):
    """Numeric range slider supporting 1-btn wrap edit, rotary turn, keyboard L/R, touch drag, and Web."""

    kind = "slider"
    editable = True

    def __init__(self, label, value=0, min=0, max=100, step=1, unit="", on_change=None, id=None, cls="", style=None):
        super().__init__(label, value, on_change=on_change, id=id, cls=cls, style=style)
        self.min = min
        self.max = max
        self.step = step if step else 1
        self.unit = str(unit or "")

    def get(self):
        return _val(self._value, self.min)

    def set(self, val, app):
        v = max(self.min, min(self.max, val))
        if isinstance(self.step, int) and isinstance(self.min, int):
            v = int(round(v))
        else:
            v = round(float(v), 2)
        return self._commit(v, app)

    def step_by(self, delta, app, wrap=False):
        cur = self.get()
        nv = cur + delta * self.step
        if wrap and nv > self.max:
            nv = self.min
        elif wrap and nv < self.min:
            nv = self.max
        return self.set(nv, app)

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return 22 if prof.mono else (26 if (prof.is_round and prof.height <= 240) else 28)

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
        if self._is_hidden():
            return
        pal = cv.palette
        ed = ctx.is_editing(self)
        v = self.get()
        vs = (_fmt_num(v) + self.unit) + ("*" if ed else "")
        foc = self._draw_row(cv, x, y, w, h, ctx, vs, pal["gold_hi"], ed=ed, top=True)
        span = float(self.max - self.min) or 1.0
        pct = max(0, min(100, int(((float(v) - self.min) / span) * 100)))
        bar_fg = theme.BLACK if (foc and pal["mono"]) else (pal["edit"] if ed else css.resolve_color(pal, self._rstyle.get("accent"), pal["accent"], self._svars))
        bar_bg = theme.WHITE if (foc and pal["mono"]) else pal["bg"]
        bar_y = y + (12 if h <= 26 else 13)
        bar_h = 7 if pal["mono"] else (9 if h <= 26 else 10)
        cv.progress_bar(x + 5, bar_y, max(12, w - 10), bar_h, pct, fg=bar_fg, bg=bar_bg)

    def to_web_dict(self):
        return self._with_web_meta({
            "type": self.kind,
            "id": self.id,
            "label": self.label,
            "value": self.get(),
            "min": self.min,
            "max": self.max,
            "step": self.step,
            "unit": self.unit,
        })


class NumberField(Slider):
    """Numeric stepper widget (same 6-input semantics as Slider, renders `<input type=number>` on Web)."""

    kind = "number"


class Select(_Control):
    """Multi-option selector cycling cleanly on 1-button, rotary, keyboard, touch, and Web."""

    kind = "select"
    editable = True

    def __init__(self, label, value=None, options=None, on_change=None, id=None, cls="", style=None):
        self.options = list(options or [])
        super().__init__(
            label,
            value if value is not None else (self.options[0] if self.options else ""),
            on_change=on_change,
            id=id,
            cls=cls,
            style=style,
        )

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
        return self._commit(val, app)

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return super().measure_h(prof, w)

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
        if self._is_hidden():
            return
        pal = cv.palette
        ed = ctx.is_editing(self)
        cur = self.get()
        self._draw_row(
            cv,
            x,
            y,
            w,
            h,
            ctx,
            "<{}>".format(cur) if ed else str(cur),
            pal["edit"] if ed else css.resolve_color(pal, self._rstyle.get("accent"), pal["accent"], self._svars),
            ed=ed,
        )

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "select",
            "id": self.id,
            "label": self.label,
            "value": self.get(),
            "options": list(self.options),
        })


class TextField(_Control):
    """Editable text/password field opening adaptive `TextInputModal` on-device and `<input>` on Web."""

    kind = "text"

    def __init__(self, label, value="", password=False, placeholder="", on_change=None, id=None, cls="", style=None):
        super().__init__(label, value, on_change=on_change, id=id, cls=cls, style=style)
        self.password = bool(password)
        self.placeholder = str(placeholder or "")

    def get(self):
        return str(_val(self._value, "") or "")

    def set(self, val, app):
        return self._commit(str(val or ""), app)

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        return super().measure_h(prof, w)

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
        if self._is_hidden():
            return
        raw = self.get()
        shown = ("*" * len(raw)) if (self.password and raw) else (raw or self.placeholder or "...")
        max_v = max(4, (w // 2) // 8)
        if len(shown) > max_v:
            shown = shown[: max(1, max_v - 1)] + "~"
        self._draw_row(cv, x, y, w, h, ctx, shown, css.resolve_color(cv.palette, self._rstyle.get("accent"), cv.palette["accent"], self._svars))

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "text",
            "id": self.id,
            "label": self.label,
            "value": "" if self.password else self.get(),
            "password": self.password,
            "placeholder": self.placeholder,
        })


class ListView(Component):
    """Selectable list of items (`[(label, badge), ...]` or `[str, ...]`)."""

    kind = "list"
    focusable = True
    editable = True

    def __init__(self, items=None, on_select=None, id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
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
        if self._is_hidden():
            return 0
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
        if self._is_hidden():
            return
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
            fg = pal["selected_fg"] if sel else self._style_color(pal, "color", pal["text"])
            cv.text(lbl, x + 4, ry + 2, fg, max_chars=max(3, (w - len(val) * 8 - 10) // 8))
            if val:
                cv.text(val, x + max(2, w - len(val) * 8 - 4), ry + 2, pal["accent"])

    def to_web_dict(self):
        return self._with_web_meta({
            "type": "list",
            "id": self.id,
            "items": [{"label": lbl, "value": val} for lbl, val in self._norm_items()],
        })


class CanvasBox(Component):
    """Escape hatch allowing custom `Canvas` pixel drawing inside any declarative `ui.App`."""

    kind = "canvas"

    def __init__(self, height=48, draw=None, label="", id=None, cls="", style=None):
        super().__init__(id=id, cls=cls, style=style)
        self._height = max(16, int(height))
        self._draw_fn = draw
        self.label = str(label or "Custom Canvas")

    def measure_h(self, prof, w):
        if self._is_hidden():
            return 0
        rh = self._rstyle.get("height")
        target_h = max(16, int(rh)) if isinstance(rh, int) else self._height
        return min(target_h, max(18, prof.height - 24)) if prof.present else target_h

    def draw(self, cv, x, y, w, h, ctx):
        if self._is_hidden():
            return
        if callable(self._draw_fn):
            self._draw_fn(cv, x, y, w, h)

    def to_web_dict(self):
        lbl = self._style_text("label", self.label)
        return self._with_web_meta({"type": "kv", "id": self.id, "label": lbl, "value": "[On-Device Canvas]"})
