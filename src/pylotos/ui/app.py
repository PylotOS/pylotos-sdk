"""Declarative, reactive multi-display & 6-input Application Runtime (`pylotos.ui.app`)."""

try:
    import asyncio
except ImportError:
    import uasyncio as asyncio  # type: ignore

import time

import hal
from pylotos.ui import theme
from pylotos.ui.canvas import Canvas
from pylotos.ui.components import Screen
from pylotos.ui.notifications import NotificationManager
from pylotos.ui.profile import DisplayProfile, InputProfile
from pylotos.ui.state import State
from pylotos.ui.widgets import ConfirmDialog, TextInputModal, draw_footer, draw_status_bar

_ticks_ms = getattr(time, "ticks_ms", lambda: int(time.monotonic() * 1000))
_ticks_diff = getattr(time, "ticks_diff", lambda a, b: a - b)
_ticks_add = getattr(time, "ticks_add", lambda a, b: a + b)


async def _sleep_ms(ms):
    if hasattr(asyncio, "sleep_ms"):
        await asyncio.sleep_ms(ms)
    else:
        await asyncio.sleep(ms / 1000.0)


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

    def __init__(self, title="PylotOS App", screens=None, state=None, shell=None, poll_ms=25):
        self.title = str(title or "PylotOS App")
        self.state = state if isinstance(state, State) else State()
        self.screens = list(screens or [])
        if not self.screens:
            self.screens = [Screen("Main", children=[])]
        self.shell = shell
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
        self.input_profile = InputProfile.detect()
        self.display_profile = DisplayProfile.detect()

        self._index_tree()
        self.state.subscribe(self._on_state_change)
        theme.theme_manager.subscribe(self._on_theme_change)

    def _on_theme_change(self, _name):
        self.mark_dirty()

    def _index_tree(self):
        self._widgets_by_id = {}
        self._focus_lists = []
        counter = [0]

        def _walk(node, flist):
            if not node.id:
                node.id = "w_{}".format(counter[0])
                counter[0] += 1
            self._widgets_by_id[node.id] = node
            if getattr(node, "focusable", False):
                flist.append(node)
            for ch in node.iter_children():
                _walk(ch, flist)

        for idx, scr in enumerate(self.screens):
            if not scr.id:
                scr.id = "scr_{}".format(idx)
            fl = []
            for ch in scr.iter_children():
                _walk(ch, fl)
            self._focus_lists.append(fl)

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
        self.mark_dirty()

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
                self.set_screen((self.active_screen + delta) % len(self.screens))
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
                self.set_screen((self.active_screen + 1) % len(self.screens))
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
                    self.set_screen((self.active_screen + 1) % len(self.screens))
                    return True
                if code == theme.KEY_RIGHT:
                    self.set_screen((self.active_screen - 1) % len(self.screens))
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
            if code in (theme.KEY_DOWN, theme.KEY_RIGHT):
                fw.handle_input("inc", None, self)
                return True
            if code in (theme.KEY_UP, theme.KEY_LEFT):
                fw.handle_input("dec", None, self)
                return True
            if code in (theme.KEY_ENTER, theme.KEY_ESC, theme.KEY_BACKSPACE):
                self.editing = False
                self.mark_dirty()
                return True
            return False

        # 6. Navigation mode (1-button, 3-button, Rotary, QWERTY, Trackball)
        if code == theme.KEY_DOWN or ch in ("j", "."):
            self._move_focus(1)
            return True
        if code == theme.KEY_UP or ch in ("k", ";"):
            self._move_focus(-1)
            return True
        if code == theme.KEY_TAB:
            if len(self.screens) > 1:
                self.set_screen((self.active_screen + 1) % len(self.screens))
            else:
                self._move_focus(1)
            return True
        if code == theme.KEY_RIGHT:
            if fw is not None and getattr(fw, "editable", False):
                fw.handle_input("inc", None, self)
                return True
            if len(self.screens) > 1:
                self.set_screen((self.active_screen + 1) % len(self.screens))
                return True
        if code == theme.KEY_LEFT:
            if fw is not None and getattr(fw, "editable", False):
                fw.handle_input("dec", None, self)
                return True
            if len(self.screens) > 1:
                self.set_screen((self.active_screen - 1) % len(self.screens))
                return True
        if code == theme.KEY_ENTER:
            if fw is not None:
                if getattr(fw, "editable", False) and self.input_profile.primary in (
                    "single_btn", "rotary", "rotary_touch", "buttons"
                ):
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
        return {
            "rev": self.rev,
            "title": self.title,
            "theme": theme.theme_manager.name,
            "theme_tokens": theme.theme_manager.web_tokens(),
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

    def _flatten_leaf_widgets(self, scr):
        out = []

        def _rec(node):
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
        pal = cv.palette
        if self._modal is not None:
            self._modal.draw(cv)
            return

        cv.fill(pal["bg"])
        scr = self.screens[self.active_screen]
        hdr_title = scr.title if len(self.screens) == 1 else "{} ({}/{})".format(
            scr.title, self.active_screen + 1, len(self.screens)
        )
        queued_cnt = max(0, self.notifications.pending_count - (1 if self.notifications.active() else 0))
        top_h = draw_status_bar(cv, hdr_title, icon=getattr(scr, "icon", ""), badge_count=queued_cnt)
        mode = "edit" if self.editing else "nav"
        hint = self.input_profile.hint_for(mode, compact=cv.width < 200)
        foot_h = draw_footer(cv, hint)

        ctx = _RenderCtx(self)
        top = top_h + (2 if top_h else 1)
        bot = cv.height - foot_h - (2 if foot_h else 1)
        view_h = max(12, bot - top)

        # Micro OLED (72x40): page one leaf widget cleanly at a time
        if cv.profile.kind == "micro_mono":
            leaves = self._flatten_leaf_widgets(scr)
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
        gap = 2 if pal["mono"] else 4
        # First pass: compute vertical layout & ensure focused widget is visible
        y_layout = 0
        positions = []
        for ch in scr.children:
            lx, rx = cv.profile.safe_x_bounds(top, top + view_h)
            if cv.profile.is_round:
                est_y = top + y_layout - self.scroll_y
                lx, rx = cv.profile.safe_x_bounds(max(top, est_y), min(bot, est_y + 28))
            cw = max(24, rx - lx)
            ch_h = ch.measure_h(cv.profile, cw)
            positions.append((ch, lx, y_layout, cw, ch_h))
            y_layout += ch_h + gap

        total_h = max(0, y_layout - gap)
        # Keep focused widget scrolled into view on band 0
        fw = self.focused_widget()
        if fw is not None and getattr(cv, "is_first_band", True):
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

        for ch, lx, cy, cw, ch_h in positions:
            sy = top + cy - self.scroll_y
            if sy + ch_h <= top or sy >= bot:
                continue
            if cv.profile.is_round:
                lx, rx = cv.profile.safe_x_bounds(max(top, sy), min(bot, sy + ch_h))
                cw = max(24, rx - lx)
            ch.last_rect = (lx, sy, cw, ch_h)
            ch.draw(cv, lx, sy, cw, ch_h, ctx)

        # Leveled notification / toast overlay
        act = self.notifications.active()
        if act is not None and act.get("message"):
            msg = act["message"]
            lvl_col = pal.get(act.get("level", "info"), pal["focus"])
            has_ico = bool(act.get("icon")) and hasattr(cv, "icon") and cv.width >= 120
            ico_pad = 14 if has_ico else 0
            tw = min(cv.width - 12, len(msg) * 8 + 12 + ico_pad)
            tx = (cv.width - tw) // 2
            ty = bot - 16
            cv.fill_rect(tx, ty, tw, 15, pal["bar_bg"])
            cv.rect(tx, ty, tw, 15, lvl_col)
            if has_ico:
                cv.icon(act["icon"], tx + 4, ty + 2, lvl_col, size=10)
            cv.text(msg, tx + 6 + ico_pad, ty + 3, lvl_col, max_chars=max(4, (tw - 8 - ico_pad) // 8))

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
            if self.shell is not None and getattr(self.shell, "active_ui_app", None) is self:
                self.shell.active_ui_app = None
                if hasattr(self.shell, "web_svc"):
                    self.shell.web_svc.publish_system_snapshot()
