"""Declarative, reactive multi-display & 6-input Application Runtime (`pylotos.ui.app`)."""

import hal
from pylotos.ui import theme
from pylotos.ui.canvas import Canvas
from pylotos.ui.components import Screen
from pylotos.ui.css import StyleSheet
from pylotos.ui.notifications import NotificationManager
from pylotos.ui.profile import DisplayProfile, InputProfile
from pylotos.ui.state import State
from pylotos.ui.theme import _sleep_ms, _ticks_diff, _ticks_ms
from pylotos.ui.widgets import ConfirmDialog, TextInputModal, draw_footer, draw_status_bar

_EDIT_KEYS = {
    theme.KEY_DOWN: "inc",
    theme.KEY_RIGHT: "inc",
    theme.KEY_UP: "dec",
    theme.KEY_LEFT: "dec",
}
_NAV_KEYS = {theme.KEY_DOWN: 1, theme.KEY_UP: -1}
_NAV_CHARS = {"j": 1, ".": 1, "k": -1, ";": -1}
_LR_KEYS = {theme.KEY_RIGHT: ("inc", 1), theme.KEY_LEFT: ("dec", -1)}
_EDIT_PRIMARIES = ("single_btn", "rotary", "rotary_touch", "buttons")


class _RenderCtx:
    """Lightweight per-frame focus & edit state passed to widgets during draw."""

    def __init__(self, app):
        self.app = app

    def is_focused(self, widget):
        return self.app.focused_widget() is widget

    def is_editing(self, widget):
        return self.app.editing and self.app.focused_widget() is widget


class App:
    """Unified PylotOS application shell driving physical displays AND Web Dashboard."""

    def __init__(
        self,
        title="PylotOS App",
        screens=None,
        state=None,
        shell=None,
        poll_ms=25,
        style=None,
        user_style=None,
        rig=None,
    ):
        self.title = str(title or "PylotOS App")
        self.state = state if isinstance(state, State) else State()
        self._placeholder_screen = not bool(screens)
        self.screens = list(screens or [])
        if not self.screens:
            self.screens = [Screen("Main", children=[])]
        self.shell = shell
        self.rig = rig
        self.poll_ms = max(10, int(poll_ms))

        self.active_screen = 0
        self.focus_idx = 0
        self.editing = False
        self.scroll_y = 0
        self.page_idx = 0  # Used on micro_mono (72x40) displays
        self.rev = 1
        self._dirty = True
        self._web_dirty = True
        self._running = False
        self._stop_req = False
        self._modal = None
        self._modal_target = None
        self.notifications = NotificationManager()
        self._timers = []
        self._dragging_widget = None
        self._touch_drag_y = None
        self._widgets_by_id = {}
        self._focus_lists = []
        self._frame_layout = None
        self._frame_leaves = None
        self._bg_tasks = set()
        self.input_profile = InputProfile.detect()
        self.display_profile = DisplayProfile.detect()

        self._stylesheet = StyleSheet()
        self._user_stylesheet = StyleSheet()
        self._merged_sheet = StyleSheet()
        self._style_cache_key = None
        self._styled_palette = None
        self._styled_web_tokens = None
        self._style_vars = {}

        if style:
            self.load_style(style, user=False)
        if user_style:
            self.load_style(user_style, user=True)
        else:
            for cand in ("user.pcss", "/apps/user.pcss"):
                self.load_style(cand, user=True)

        self._index_tree()
        self.state.subscribe(self._on_state_change)

    def _on_theme_change(self, _name):
        self._style_cache_key = None
        self._frame_layout = None
        self.mark_dirty()

    def close(self):
        """Unsubscribe theme/state listeners, deinit attached rig, and drop cached frame layout."""
        theme.theme_manager.unsubscribe(self._on_theme_change)
        self.state.unsubscribe(self._on_state_change)
        self._frame_layout = None
        self._frame_leaves = None
        if self.rig is not None and hasattr(self.rig, "deinit"):
            try:
                self.rig.deinit()
            except Exception:
                pass

    def _index_tree(self):
        self._widgets_by_id = {}
        self._focus_lists = []
        counter = [0]

        def _walk(node, flist, hidden_ancestor=False):
            if not node.id:
                node.id = "w_{}".format(counter[0])
                counter[0] += 1
            self._widgets_by_id[node.id] = node
            hidden_here = hidden_ancestor or node._is_hidden()
            if getattr(node, "focusable", False) and not hidden_here:
                flist.append(node)
            for ch in node.iter_children():
                _walk(ch, flist, hidden_here)

        for idx, scr in enumerate(self.screens):
            if not scr.id:
                scr.id = "scr_{}".format(idx)
            self._widgets_by_id[scr.id] = scr
            fl = []
            for ch in scr.iter_children():
                _walk(ch, fl, scr._is_hidden())
            self._focus_lists.append(fl)

    def add_screen(self, screen):
        """Append a `Screen` (replacing the initial empty placeholder screen if present)."""
        if self._placeholder_screen:
            self.screens = [screen]
            self._placeholder_screen = False
        else:
            self.screens.append(screen)
        self._style_cache_key = None
        self._frame_layout = None
        self._frame_leaves = None
        self._index_tree()
        self.mark_dirty()
        return screen

    def include_screen(self, module_name, fn_name="build_screen", variant_fallback=True):
        """Load a screen module with automatic per-display variant lookup (`<mod>_<kind>.py`)."""
        kind = str(getattr(self.display_profile, "kind", "") or "").lower()
        candidates = (
            ["{}_{}".format(module_name, kind), module_name]
            if (variant_fallback and kind)
            else [module_name]
        )
        last_err = None
        mod = None
        for cand in candidates:
            try:
                m = __import__(cand, None, None, [fn_name])
                if hasattr(m, fn_name):
                    mod = m
                    break
            except ImportError as exc:
                last_err = exc
        if mod is None:
            if last_err is not None:
                raise last_err
            raise ImportError("Screen builder '{}' not found in {}".format(fn_name, module_name))
        fn = getattr(mod, fn_name)
        use_legacy_order = False
        code_obj = getattr(fn, "__code__", None)
        if code_obj is not None:
            vnames = getattr(code_obj, "co_varnames", ())
            if len(vnames) >= 2 and vnames[0] == "app" and vnames[1] in ("st", "state"):
                use_legacy_order = True
        if use_legacy_order:
            scr = fn(self, self.state)
        else:
            try:
                scr = fn(self.state, self)
            except AttributeError as exc:
                msg = str(exc)
                if "'App'" in msg or "'State'" in msg:
                    scr = fn(self, self.state)
                else:
                    raise
        return self.add_screen(scr)

    def load_style(self, css_or_path, user=False):
        """Load a `.pcss` file path or inline PylotCSS text onto the app or user cascade layer."""
        src = str(css_or_path or "")
        if not src.strip():
            return
        if "{" not in src and (src.endswith(".pcss") or src.endswith(".css")):
            try:
                with open(src, "r") as fp:
                    src = fp.read()
            except OSError:
                return
        sheet = self._user_stylesheet if user else self._stylesheet
        sheet.add(src)
        self._style_cache_key = None
        self._frame_layout = None
        self._frame_leaves = None
        self.mark_dirty()

    def _current_merged_sheet(self):
        merged = StyleSheet()
        if not self._stylesheet.is_empty():
            merged.add(self._stylesheet.raw_css)
        if not self._user_stylesheet.is_empty():
            merged.add(self._user_stylesheet.raw_css)
        return merged

    def _apply_styles(self, prof, target="hardware"):
        key = (
            prof.kind,
            prof.width,
            prof.height,
            prof.color_mode,
            prof.shape,
            self.input_profile.primary,
            theme.theme_manager.name,
            self._stylesheet.rev,
            self._user_stylesheet.rev,
            len(self.screens),
            target,
        )
        if self._style_cache_key == key:
            return
        ctx = {
            "display": prof.kind,
            "target": target,
            "color": prof.color_mode,
            "shape": prof.shape,
            "orientation": "portrait" if prof.height > prof.width else "landscape",
            "width": prof.width,
            "height": prof.height,
            "input": self.input_profile.primary,
            "theme": theme.theme_manager.name,
        }
        merged = self._current_merged_sheet()
        self._merged_sheet = merged
        pal, wtok, vdict = merged.resolve_tokens(
            ctx,
            theme.theme_manager.palette_for(prof.mono),
            theme.theme_manager.web_tokens(),
        )
        self._styled_palette = pal
        self._styled_web_tokens = wtok
        self._style_vars = vdict

        def _apply_node(node):
            node._svars = vdict
            node._rstyle = merged.resolve_for(node, ctx, vdict)
            for ch in node.iter_children():
                _apply_node(ch)

        for scr in self.screens:
            _apply_node(scr)

        self._style_cache_key = key
        self._index_tree()
        if self.focus_idx >= len(self._focus_lists[self.active_screen] if self.active_screen < len(self._focus_lists) else []):
            self.focus_idx = 0

    def _on_state_change(self, _k, _v):
        self.mark_dirty()

    def mark_dirty(self):
        self.rev += 1
        self._dirty = True
        self._web_dirty = True

    def stop(self):
        """Request cooperative shutdown of `run_async()`."""
        self._stop_req = True

    def every(self, interval_ms):
        """Decorator registering a periodic sync or async callback (`@app.every(1000)`)."""
        iv = max(50, int(interval_ms))

        def _dec(fn):
            self._timers.append({"fn": fn, "interval_ms": iv, "last_ms": 0})
            return fn

        return _dec

    def notify(self, message, level="info", duration_ms=2500, icon=None, title=""):
        """Enqueue a leveled notification banner (`info`/`ok`/`warn`/`err`) on LCD & Web."""
        nid = self.notifications.push(
            message, level=level, duration_ms=duration_ms, icon=icon, title=title
        )
        self.mark_dirty()
        return nid

    def toast(self, message, duration_ms=2200):
        """Show a non-blocking banner notification on both LCD and Web Dashboard."""
        return self.notify(message, level="info", duration_ms=duration_ms)

    def confirm(self, action, target="", on_result=None, timeout_ms=20000):
        """Open a modal `ConfirmDialog` over the app."""
        self._modal = ConfirmDialog(action, target=target, source="App", timeout_ms=timeout_ms, on_result=on_result)
        self._modal_target = None
        self.mark_dirty()

    def open_text_editor(self, field):
        """Open `TextInputModal` bound to a `TextField` widget."""
        self._modal = TextInputModal(field.label, initial=field.get(), password=field.password)
        self._modal_target = field
        self.mark_dirty()

    def set_screen(self, idx_or_id):
        if isinstance(idx_or_id, int):
            if 0 <= idx_or_id < len(self.screens):
                self.active_screen = idx_or_id
        else:
            for i, s in enumerate(self.screens):
                if s.id == idx_or_id or s.title == idx_or_id:
                    self.active_screen = i
                    break
        self.focus_idx = 0
        self.editing = False
        self.scroll_y = 0
        self.page_idx = 0
        self._frame_layout = None
        self._frame_leaves = None
        self.mark_dirty()

    def _step_screen(self, delta):
        self.set_screen((self.active_screen + delta) % len(self.screens))

    def focused_widget(self):
        fl = self._focus_lists[self.active_screen] if self.active_screen < len(self._focus_lists) else []
        if not fl:
            return None
        if self.focus_idx >= len(fl):
            self.focus_idx = 0
        return fl[self.focus_idx]

    def _move_focus(self, delta):
        fl = self._focus_lists[self.active_screen] if self.active_screen < len(self._focus_lists) else []
        if not fl:
            if len(self.screens) > 1:
                self._step_screen(delta)
            return
        self.focus_idx = (self.focus_idx + delta) % len(fl)
        self.mark_dirty()

    def _find_widget_at(self, tx, ty):
        # Search interactive widgets first, then containers
        fl = self._focus_lists[self.active_screen] if self.active_screen < len(self._focus_lists) else []
        for w in fl:
            r = w.last_rect
            if r is not None:
                rx, ry, rw, rh = r
                if rx <= tx <= rx + rw and ry <= ty <= ry + rh:
                    return w
        return None

    def handle_event(self, evt, cv=None):
        """Route a normalized HAL input tuple `(type, code, ch, mod, x, y)` across all 6 input modes."""
        if not evt:
            return False
        etype, code, ch, _mod, tx, ty = evt

        # 1. Active modal intercepts all physical events
        if self._modal is not None:
            if isinstance(self._modal, TextInputModal):
                res = self._modal.handle_event(evt)
                if res is not None:
                    kind, val = res
                    if kind == "save" and self._modal_target is not None:
                        self._modal_target.set(val, self)
                    self._modal = None
                    self._modal_target = None
                self.mark_dirty()
                return True
            if isinstance(self._modal, ConfirmDialog):
                if self._modal.handle_event(evt) is not None:
                    self._modal = None
                self.mark_dirty()
                return True

        # 2. Touchscreen (Tap, Drag Slider / Scroll, Swipe Tabs)
        if etype == theme.EVT_TOUCH:
            self._touch_drag_y = ty
            prof = cv.profile if cv is not None else self.display_profile
            if prof.show_status_bar and ty < prof.status_h and len(self.screens) > 1:
                self._step_screen(1)
                return True
            hit = self._find_widget_at(tx, ty)
            if hit is not None:
                fl = self._focus_lists[self.active_screen]
                if hit in fl:
                    self.focus_idx = fl.index(hit)
                self._dragging_widget = hit if getattr(hit, "editable", False) else None
                hit.handle_touch(etype, tx, ty, self)
                self.mark_dirty()
                return True
            return False

        if etype == theme.EVT_TOUCH_MOVE:
            if self._dragging_widget is not None:
                self._dragging_widget.handle_touch(etype, tx, ty, self)
                return True
            if self._touch_drag_y is not None:
                dy = self._touch_drag_y - ty
                self._touch_drag_y = ty
                self.scroll_y = max(0, self.scroll_y + dy)
                self.mark_dirty()
                return True
            return False

        if etype == theme.EVT_TOUCH_UP:
            self._dragging_widget = None
            self._touch_drag_y = None
            if len(self.screens) > 1:
                if code == theme.KEY_LEFT:
                    self._step_screen(1)
                    return True
                if code == theme.KEY_RIGHT:
                    self._step_screen(-1)
                    return True
            return False

        if etype != theme.EVT_KEY_DOWN:
            return False

        # 3. Micro OLED (72x40) paging when display is tiny
        prof = cv.profile if cv is not None else self.display_profile
        if prof.kind == "micro_mono" and not self.editing:
            scr = self.screens[self.active_screen]
            items = self._flatten_leaf_widgets(scr)
            if items and code in (theme.KEY_DOWN, theme.KEY_UP):
                delta = 1 if code == theme.KEY_DOWN else -1
                self.page_idx = (self.page_idx + delta) % len(items)
                cur = items[self.page_idx]
                fl = self._focus_lists[self.active_screen]
                if cur in fl:
                    self.focus_idx = fl.index(cur)
                self.mark_dirty()
                return True

        # 4. Global exit / tab switch keys
        if code == theme.KEY_HOME:
            self.stop()
            return True

        fw = self.focused_widget()

        # Keyboard shortcut matching (e.g., Button(shortcut='b'))
        if ch and not self.editing:
            cl = ch.lower()
            for w in self._focus_lists[self.active_screen]:
                if getattr(w, "shortcut", None) == cl:
                    w.handle_input("activate", None, self)
                    return True

        # 5. Two-stage Edit mode (essential for 1-button and Rotary Encoder boards)
        if self.editing and fw is not None:
            act = _EDIT_KEYS.get(code)
            if act is not None:
                fw.handle_input(act, None, self)
                return True
            if code in (theme.KEY_ENTER, theme.KEY_ESC, theme.KEY_BACKSPACE):
                self.editing = False
                self.mark_dirty()
                return True
            return False

        # 6. Navigation mode (1-button, 3-button, Rotary, QWERTY, Trackball)
        mv = _NAV_KEYS.get(code) or _NAV_CHARS.get(ch)
        if mv:
            self._move_focus(mv)
            return True
        if code == theme.KEY_TAB:
            if len(self.screens) > 1:
                self._step_screen(1)
            else:
                self._move_focus(1)
            return True
        lr = _LR_KEYS.get(code)
        if lr is not None:
            if fw is not None and getattr(fw, "editable", False):
                fw.handle_input(lr[0], None, self)
                return True
            if len(self.screens) > 1:
                self._step_screen(lr[1])
                return True
        if code == theme.KEY_ENTER and fw is not None:
            if getattr(fw, "editable", False) and self.input_profile.primary in _EDIT_PRIMARIES:
                self.editing = True
                self.mark_dirty()
            else:
                fw.handle_input("activate", None, self)
            return True
        if code in (theme.KEY_ESC, theme.KEY_BACKSPACE):
            self.stop()
            return True
        return False

    def dispatch_web_event(self, evt):
        """Process a browser UI interaction dict `{'id': ..., 'type': ..., 'value': ...}`."""
        if not isinstance(evt, dict):
            return False
        wid = str(evt.get("id", "") or "")
        etype = str(evt.get("type", "") or "")
        if wid == "__screen__" or etype == "screen":
            self.set_screen(int(evt.get("value", 0)))
            self._sync_web()
            return True
        w = self._widgets_by_id.get(wid)
        if w is None:
            return False
        ok = bool(w.handle_web_event(evt, self))
        self._sync_web()
        return ok

    def to_web_dict(self):
        """Serialize the full reactive UI tree for Core 0 `:80`/`:443` and `:8266` API."""
        binfo = hal.board_info() if hasattr(hal, "board_info") else {}
        dinfo = hal.display_info() if hasattr(hal, "display_info") else {}
        disp_lbl = (
            "{}x{}".format(dinfo.get("width", 0), dinfo.get("height", 0))
            if dinfo.get("present")
            else "Headless"
        )
        now = _ticks_ms()
        notif_dict = self.notifications.to_web_dict(now_ms=now)
        act = notif_dict.get("active")
        toast_s = act["message"] if act else ""
        merged = self._current_merged_sheet()
        web_tokens = theme.theme_manager.web_tokens()
        custom_css = ""
        style_raw = ""
        if not merged.is_empty():
            ctx_web = {
                "display": self.display_profile.kind,
                "target": "web",
                "color": "rgb565",
                "shape": self.display_profile.shape,
                "orientation": "landscape",
                "width": 1024,
                "height": 768,
                "input": self.input_profile.primary,
                "theme": theme.theme_manager.name,
            }
            _, web_tokens, _ = merged.resolve_tokens(
                ctx_web,
                theme.theme_manager.palette_for(False),
                web_tokens,
            )
            custom_css = merged.to_web_css(".pui-shell")
            style_raw = merged.raw_css
        out = {
            "rev": self.rev,
            "title": self.title,
            "theme": theme.theme_manager.name,
            "theme_tokens": web_tokens,
            "active_screen": self.active_screen,
            "toast": toast_s,
            "notifications": notif_dict,
            "board": {
                "board_id": binfo.get("board_id", ""),
                "board_name": binfo.get("board_name", "PylotOS"),
                "chip": binfo.get("chip", ""),
                "display": disp_lbl,
                "input": self.input_profile.primary,
            },
            "screens": [s.to_web_dict() for s in self.screens],
        }
        if custom_css:
            out["custom_css"] = custom_css
        if style_raw:
            out["style_raw"] = style_raw
        return out

    def _flatten_leaf_widgets(self, scr):
        out = []

        def _rec(node):
            if node._is_hidden():
                return
            ch = list(node.iter_children())
            if not ch:
                out.append(node)
            else:
                for c in ch:
                    _rec(c)

        for child in scr.children:
            _rec(child)
        return out

    def draw(self, cv):
        """Render the active screen (or modal) adaptively onto `cv`."""
        self.display_profile = cv.profile
        self._apply_styles(cv.profile, target="hardware")
        prev_pal_ov = getattr(cv, "_palette_override", None)
        cv._palette_override = self._styled_palette
        try:
            pal = cv.palette
            if self._modal is not None:
                self._modal.draw(cv)
                return

            cv.fill(pal["bg"])
            scr = self.screens[self.active_screen]
            scr_title = scr._style_text("title", scr.title)
            hdr_title = scr_title if len(self.screens) == 1 else "{} ({}/{})".format(
                scr_title, self.active_screen + 1, len(self.screens)
            )
            act = self.notifications.active()
            queued_cnt = max(0, self.notifications.pending_count - (1 if act else 0))

            ctx = _RenderCtx(self)
            top_h = cv.profile.status_h if cv.profile.show_status_bar else 0
            foot_h = cv.profile.footer_h if cv.profile.show_footer else 0
            top = top_h + (2 if top_h else 1)
            bot = cv.height - foot_h - (2 if foot_h else 1)
            view_h = max(12, bot - top)
            first_band = getattr(cv, "is_first_band", True)

            # Micro OLED (72x40): page one leaf widget cleanly at a time
            if cv.profile.kind == "micro_mono":
                if first_band or self._frame_leaves is None or self._frame_leaves[0] is not scr:
                    self._frame_leaves = (scr, self._flatten_leaf_widgets(scr))
                leaves = self._frame_leaves[1]
                if leaves:
                    if self.page_idx >= len(leaves):
                        self.page_idx = 0
                    w = leaves[self.page_idx]
                    wh = min(view_h, w.measure_h(cv.profile, cv.width - 2))
                    w.last_rect = (1, top, cv.width - 2, wh)
                    w.draw(cv, 1, top, cv.width - 2, wh, ctx)
                    pg = "{}/{}".format(self.page_idx + 1, len(leaves))
                    cv.text(pg, max(0, cv.width - len(pg) * 8), cv.height - 8, pal["white"])
                return

            # Standard / Wide / Square / Portrait / OLED / Round scrollable vertical stack
            if (
                first_band
                or self._frame_layout is None
                or self._frame_layout[0] is not scr
                or self._frame_layout[1] != (cv.width, cv.height)
            ):
                vis_children = [ch for ch in scr.children if not ch._is_hidden()]
                root_gap = None
                if not pal["mono"] and "--gap" in self._style_vars:
                    try:
                        root_gap = max(0, int(str(self._style_vars["--gap"]).replace("px", "").strip()))
                    except Exception:
                        root_gap = None
                gap = 2 if pal["mono"] else (root_gap if root_gap is not None else 4)
                y_layout = 0
                positions = []
                if cv.profile.is_round:
                    inscr_w = max(24, cv.profile.inscribed_rect()[2])
                    est_heights = [ch.measure_h(cv.profile, inscr_w) for ch in vis_children]
                    est_total_h = sum(est_heights) + gap * max(0, len(est_heights) - 1)
                    y_pad = (
                        max(0, min(view_h - est_total_h, (cv.height - est_total_h) // 2 - top))
                        if est_total_h < view_h
                        else 0
                    )
                    for idx, ch in enumerate(vis_children):
                        est_h = est_heights[idx]
                        est_y = top + y_pad + y_layout - self.scroll_y
                        lx, rx = cv.profile.safe_x_bounds(max(top, est_y), min(bot, est_y + est_h))
                        cw = max(24, rx - lx)
                        ch_h = ch.measure_h(cv.profile, cw)
                        positions.append((ch, lx, y_layout, cw, ch_h))
                        y_layout += ch_h + gap
                    total_h = max(0, y_layout - gap)
                    y_pad = (
                        max(0, min(view_h - total_h, (cv.height - total_h) // 2 - top))
                        if total_h < view_h
                        else 0
                    )
                else:
                    y_pad = 0
                    base_lx, base_rx = cv.profile.safe_x_bounds(top, top + view_h)
                    cw = max(24, base_rx - base_lx)
                    for ch in vis_children:
                        ch_h = ch.measure_h(cv.profile, cw)
                        positions.append((ch, base_lx, y_layout, cw, ch_h))
                        y_layout += ch_h + gap
                    total_h = max(0, y_layout - gap)

                fw = self.focused_widget()
                if fw is not None and first_band:
                    for ch, _lx, cy, _cw, ch_h in positions:
                        if ch is fw or self._contains(ch, fw):
                            if cy < self.scroll_y:
                                self.scroll_y = cy
                            elif cy + ch_h > self.scroll_y + view_h:
                                self.scroll_y = max(0, cy + ch_h - view_h)
                            break
                max_scroll = max(0, total_h - view_h)
                if self.scroll_y > max_scroll:
                    self.scroll_y = max_scroll
                self._frame_layout = (scr, (cv.width, cv.height), positions, y_pad)
            else:
                positions = self._frame_layout[2]
                y_pad = self._frame_layout[3]

            band_top = getattr(cv, "_y_off", 0)
            band_bot = band_top + getattr(cv, "_band_h", cv.height)
            for ch, lx, cy, cw, ch_h in positions:
                sy = top + y_pad + cy - self.scroll_y
                if sy + ch_h <= top or sy >= bot:
                    continue
                if not first_band and (sy + ch_h <= band_top or sy >= band_bot):
                    continue
                if cv.profile.is_round:
                    lx, rx = cv.profile.safe_x_bounds(max(top, sy), min(bot, sy + ch_h))
                    cw = max(24, rx - lx)
                ch.last_rect = (lx, sy, cw, ch_h)
                ch.draw(cv, lx, sy, cw, ch_h, ctx)

            # Mask scroll overflow margins and render fixed top status bar & bottom hint bar on top
            if top_h:
                cv.fill_rect(0, top_h, cv.width, max(0, top - top_h), pal["bg"])
            if foot_h:
                cv.fill_rect(0, bot, cv.width, max(0, cv.height - foot_h - bot), pal["bg"])
            draw_status_bar(cv, hdr_title, icon=getattr(scr, "icon", ""), badge_count=queued_cnt)
            mode = "edit" if self.editing else "nav"
            hint = self.input_profile.hint_for(mode, compact=(cv.width < 200 or cv.profile.is_round))
            draw_footer(cv, hint)

            # Leveled notification / toast overlay
            if act is not None and act.get("message"):
                msg = act["message"]
                lvl_col = pal.get(act.get("level", "info"), pal["focus"])
                has_ico = bool(act.get("icon")) and hasattr(cv, "icon") and cv.width >= 120
                ico_pad = 14 if has_ico else 0
                ty = bot - 16
                if cv.profile.is_round:
                    rlx, rrx = cv.profile.safe_x_bounds(ty, ty + 15)
                    max_tw = max(32, rrx - rlx)
                else:
                    max_tw = max(32, cv.width - 12)
                tw = min(max_tw, len(msg) * 8 + 12 + ico_pad)
                tx = (cv.width - tw) // 2
                cv.fill_rect(tx, ty, tw, 15, pal["bar_bg"])
                cv.rect(tx, ty, tw, 15, lvl_col)
                if has_ico:
                    cv.icon(act["icon"], tx + 4, ty + 2, lvl_col, size=10)
                cv.text(msg, tx + 6 + ico_pad, ty + 3, lvl_col, max_chars=max(4, (tw - 8 - ico_pad) // 8))
        finally:
            cv._palette_override = prev_pal_ov

    def _contains(self, container, target):
        for ch in container.iter_children():
            if ch is target or self._contains(ch, target):
                return True
        return False

    def _sync_web(self):
        self._web_dirty = False
        if self.shell is not None and hasattr(self.shell, "web_svc"):
            try:
                self.shell.web_svc.publish_ui(self.rev, self.to_web_dict())
            except Exception:
                pass

    def _poll_web_events(self):
        if self.shell is None or not hasattr(self.shell, "web_svc"):
            return
        while True:
            evt = self.shell.web_svc.poll_event()
            if evt is None:
                break
            self.dispatch_web_event(evt)

    async def run_async(self, cv=None, should_stop=None):
        """Run the cooperative UI, input, timer, and Web Dashboard sync loop."""
        if cv is None:
            if self.rig is not None:
                disp_info = hal.display_info() if hasattr(hal, "display_info") else {"present": False}
                prim = self.rig.primary_display() if hasattr(self.rig, "primary_display") else None
                if not disp_info.get("present") and prim is not None:
                    cv = Canvas(display_info=prim.display_info(), blit_fn=prim.blit_rgb565)
            if cv is None:
                cv = self.shell.cv if (self.shell is not None and hasattr(self.shell, "cv")) else Canvas()
        self.display_profile = cv.profile
        self.input_profile = InputProfile.detect()
        self._running = True
        self._stop_req = False
        self._dirty = True
        self._web_dirty = True

        if self.shell is not None:
            self.shell.active_ui_app = self
        poll_fn = (
            self.shell.poll_input
            if (self.shell is not None and hasattr(self.shell, "poll_input"))
            else getattr(hal, "input_poll", lambda: None)
        )

        try:
            self.state.subscribe(self._on_state_change)
            theme.theme_manager.subscribe(self._on_theme_change)
            self._sync_web()
            while not self._stop_req:
                if callable(should_stop) and should_stop():
                    break
                if self.shell is not None and getattr(self.shell, "app_stop_requested", False):
                    break

                # 1. Drain physical & remote input events
                while True:
                    evt = poll_fn()
                    if evt is None:
                        break
                    self.handle_event(evt, cv)

                # 2. Drain Core 0 C WebServer / :8266 browser widget events
                self._poll_web_events()

                # 3. Advance timers & notification queue
                now = _ticks_ms()
                if self.notifications.tick(now_ms=now):
                    self.mark_dirty()

                for tm in self._timers:
                    if tm["last_ms"] == 0 or _ticks_diff(now, tm["last_ms"]) >= tm["interval_ms"]:
                        tm["last_ms"] = now
                        res = tm["fn"]()
                        if res is not None and (hasattr(res, "send") or hasattr(res, "__next__")):
                            await res

                # 4. Sync Web Dashboard & render LCD if dirty
                if self._web_dirty:
                    self._sync_web()
                if cv.present and self._dirty:
                    self._dirty = False
                    cv.render(self.draw)

                await _sleep_ms(self.poll_ms)
        finally:
            self._running = False
            theme.theme_manager.unsubscribe(self._on_theme_change)
            self._frame_layout = None
            self._frame_leaves = None
            if self.rig is not None and hasattr(self.rig, "deinit"):
                try:
                    self.rig.deinit()
                except Exception:
                    pass
            if self.shell is not None and getattr(self.shell, "active_ui_app", None) is self:
                self.shell.active_ui_app = None
                if hasattr(self.shell, "web_svc"):
                    self.shell.web_svc.publish_system_snapshot()
