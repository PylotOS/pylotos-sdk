"""Milestone M1 regression tests covering P0-SDK-1..5, P0-10, W1-W9, simulator cleanup & docs site."""

from __future__ import annotations

import ast
import asyncio
import gc
import importlib
import json
import os
import shutil
import subprocess
import sys
import types
import warnings
from pathlib import Path

import pytest

from pylotos_sim.cli import load_script_target
from pylotos_sim.mock_hal import install_sim

SDK_ROOT = Path(__file__).resolve().parents[1]
if str(SDK_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(SDK_ROOT / "tools"))

from build_docs_site import build_docs_site  # noqa: E402


def _reload_ui():
    for key in list(sys.modules.keys()):
        if key == "pylotos.ui" or key.startswith("pylotos.ui."):
            sys.modules.pop(key, None)
    return importlib.import_module("pylotos.ui")


def test_p0_sdk_1_package_json_includes_all_frozen_pylotos_modules() -> None:
    """`package.json` mip manifest lists all 30 runtime `.py` files under `src/pylotos/`."""
    doc = json.loads((SDK_ROOT / "package.json").read_text(encoding="utf-8"))
    actual = sorted(
        p.relative_to(SDK_ROOT / "src").as_posix()
        for p in (SDK_ROOT / "src" / "pylotos").rglob("*.py")
    )
    assert len(actual) == 30

    urls = doc["urls"]
    dsts = [dst for dst, _src in urls]
    assert set(dsts) == set(actual)
    for req in (
        "pylotos/ui/fonts.py",
        "pylotos/ui/icons.py",
        "pylotos/ui/notifications.py",
        "pylotos/wireless.py",
        "pylotos/wired.py",
        "pylotos/rig.py",
        "pylotos/drivers/__init__.py",
    ):
        assert req in dsts
    for dst, src in urls:
        assert src == f"github:PylotOS/pylotos-sdk/src/{dst}"
        assert (SDK_ROOT / "src" / dst).is_file()


def test_p0_sdk_2_mark_all_read_and_hmi_themes_example_button() -> None:
    """`NotificationManager.mark_all_read()` works directly and via `examples/hmi_themes_and_alerts.py`."""
    install_sim("m5stack_core2")
    ui = _reload_ui()

    nm = ui.NotificationManager()
    nm.push("First", level="info")
    nm.push("Second", level="warn")
    assert nm.unread_count == 2
    assert hasattr(nm, "mark_all_read")
    nm.mark_all_read()
    assert nm.unread_count == 0

    kind, app = load_script_target(SDK_ROOT / "examples" / "hmi_themes_and_alerts.py")
    assert kind == "app"
    info_btn = next(
        w for w in app._widgets_by_id.values() if getattr(w, "label", "") == "Info Toast"
    )
    mark_btn = next(
        w for w in app._widgets_by_id.values() if getattr(w, "label", "") == "Mark All Read"
    )
    assert app.dispatch_web_event({"id": info_btn.id, "type": "click"}) is True
    assert app.notifications.unread_count >= 1
    assert app.dispatch_web_event({"id": mark_btn.id, "type": "click"}) is True
    assert app.notifications.unread_count == 0
    assert app.state.unread == 0


def test_p0_sdk_3_async_button_trigger_and_mqtt_example() -> None:
    """`Button._trigger` executes async `on_click` cleanly (in/out of loop) and preserves sync path."""
    install_sim("m5stack_dial")
    ui = _reload_ui()

    # 1. Sync fast-path outside event loop
    sync_hits: list[str] = []
    app_sync = ui.App(
        "Sync",
        screens=[ui.Screen("S", children=[ui.Button("Hit", on_click=lambda: sync_hits.append("ok"), id="b_sync")])],
    )
    assert app_sync.dispatch_web_event({"id": "b_sync", "type": "click"}) is True
    assert sync_hits == ["ok"]

    # 2. Async callback outside event loop (no RuntimeWarning)
    out_hits: list[str] = []

    async def _out_cb():
        await asyncio.sleep(0)
        out_hits.append("ran")

    app_out = ui.App(
        "Out",
        screens=[ui.Screen("S", children=[ui.Button("Run", on_click=_out_cb, id="b_out")])],
    )
    with warnings.catch_warnings(record=True) as wrec:
        warnings.simplefilter("always")
        assert app_out.dispatch_web_event({"id": "b_out", "type": "click"}) is True
    assert out_hits == ["ran"]
    assert not [w for w in wrec if "was never awaited" in str(w.message)]

    # 3. Async callback inside running event loop (web + physical key) & MQTT example E2E
    async def _in_loop() -> None:
        ran: list[bool] = []
        st = ui.State(done=False)

        async def _async_cb():
            await asyncio.sleep(0)
            ran.append(True)
            st.done = True

        app = ui.App(
            "Async",
            state=st,
            screens=[ui.Screen("S", children=[ui.Button("Go", on_click=_async_cb, id="btn_go")])],
        )
        assert app.dispatch_web_event({"id": "btn_go", "type": "click"}) is True
        assert app.handle_event((ui.theme.EVT_KEY_DOWN, ui.theme.KEY_ENTER, "", 0, 0, 0)) is True
        await asyncio.sleep(0.02)
        assert len(ran) == 2
        assert st.done is True

        kind, mqtt_app = load_script_target(SDK_ROOT / "examples" / "mqtt_home_assistant_dashboard.py")
        assert kind == "app"
        pub_btn = next(
            w for w in mqtt_app._widgets_by_id.values() if getattr(w, "label", "") == "Publish Discovery & State"
        )
        assert mqtt_app.dispatch_web_event({"id": pub_btn.id, "type": "click"}) is True
        await asyncio.sleep(0.05)
        assert mqtt_app.state.published == 1
        assert mqtt_app.state.status == "SYNCED"
        assert mqtt_app.state.entities == 2

    with warnings.catch_warnings(record=True) as wrec2:
        warnings.simplefilter("always")
        asyncio.run(_in_loop())
    assert not [w for w in wrec2 if "was never awaited" in str(w.message)]


def test_p0_sdk_3_raising_async_button_callback_in_and_out_of_loop() -> None:
    """Raising async `Button(on_click=...)` triggers 0 loop exceptions, 0 warnings, drains tasks, and marks dirty."""
    install_sim("m5stack_dial")
    ui = _reload_ui()

    async def _boom():
        await asyncio.sleep(0)
        raise ValueError("async_click_boom")

    # 1. Outside any running event loop: does not crash caller, 0 warnings, still marks dirty
    app_out = ui.App(
        "RaiseOut",
        screens=[ui.Screen("S", children=[ui.Button("Boom", on_click=_boom, id="b_boom_out")])],
    )
    app_out._dirty = False
    with warnings.catch_warnings(record=True) as w_out:
        warnings.simplefilter("always")
        assert app_out.dispatch_web_event({"id": "b_boom_out", "type": "click"}) is True
        assert app_out._widgets_by_id["b_boom_out"]._trigger(app_out) is True
    assert app_out._dirty is True
    assert not w_out

    # 2. Inside a running event loop: 0 unhandled loop exceptions, 0 warnings, _bg_tasks drains, marks dirty
    loop_exceptions: list[dict] = []

    async def _in_loop() -> None:
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, ctx: loop_exceptions.append(ctx))

        app_in = ui.App(
            "RaiseIn",
            screens=[ui.Screen("S", children=[ui.Button("Boom", on_click=_boom, id="b_boom_in")])],
        )
        app_in._dirty = False
        assert app_in.dispatch_web_event({"id": "b_boom_in", "type": "click"}) is True
        await asyncio.sleep(0.02)
        gc.collect()
        assert len(app_in._bg_tasks) == 0
        assert app_in._dirty is True

    with warnings.catch_warnings(record=True) as w_in:
        warnings.simplefilter("always")
        asyncio.run(_in_loop())
        gc.collect()
    assert loop_exceptions == []
    assert not w_in


def test_p0_sdk_4_lock_icon_parity_and_policy_demo_example() -> None:
    """`"lock"` icon exists in both `icons.py` and `web/ui_renderer.js`, and all 18 examples use valid icons."""
    env = install_sim("m5stack_core2")
    ui = _reload_ui()

    assert "lock" in ui.icons.ICONS
    assert "lock" in ui.icons.list_icons()
    assert len(ui.icons.ICONS["lock"]) == 32

    cv = ui.Canvas()
    cv.render(lambda c: (c.fill(ui.theme.BLACK), c.icon("lock", 10, 10, ui.theme.CYAN, size=16)), force=True)
    lit = sum(
        1
        for y in range(10, 26)
        for x in range(10, 26)
        if env.pixel_at(x, y) == ui.theme.CYAN
    )
    assert lit > 20

    if shutil.which("node"):
        renderer_js = (SDK_ROOT / "web" / "ui_renderer.js").as_posix()
        out = subprocess.check_output(
            [
                "node",
                "-e",
                f"const R = require({renderer_js!r}); "
                "console.log(JSON.stringify({keys: Object.keys(R.ICON_PATHS), svg: R.iconSvg('lock', 16)}));",
            ],
            text=True,
        )
        parsed = json.loads(out)
        assert "lock" in parsed["keys"]
        assert '<path d="' in parsed["svg"]
        assert set(parsed["keys"]) == set(ui.icons.ICONS.keys())

    # End-to-end `examples/app_config_and_policy_demo.py`
    kind, app = load_script_target(SDK_ROOT / "examples" / "app_config_and_policy_demo.py")
    assert kind == "app"
    for prefix in ("Test ALLOW", "Test ASK", "Test DENY"):
        btn = next(
            w for w in app._widgets_by_id.values() if getattr(w, "label", "").startswith(prefix)
        )
        assert app.dispatch_web_event({"id": btn.id, "type": "click"}) is True
    assert app.state.last_decision.startswith("DENY")
    cv.render(app.draw, force=True)
    model = app.to_web_dict()
    for scr in model["screens"]:
        if scr.get("icon"):
            assert scr["icon"] in ui.icons.ICONS
    act = model["notifications"]["active"]
    if act and act.get("icon"):
        assert act["icon"] in ui.icons.ICONS

    # AST scan across all 18 examples for icon="..." keyword arguments
    for path in sorted((SDK_ROOT / "examples").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "icon" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        if kw.value.value:
                            assert kw.value.value in ui.icons.ICONS, f"{path.name}: unknown icon {kw.value.value!r}"


def test_p0_sdk_5_kernel_pyi_stubs_exports_and_syntax() -> None:
    """Kernel `.pyi` stubs parse cleanly and export all expected public symbols."""
    expected: dict[str, set[str]] = {
        "policy.pyi": {
            "ALLOW", "ASK", "DENY", "HARD_DENIED_KEYS", "ALLOW_ACTIONS", "ASK_ACTIONS",
            "PolicyEngine", "policy", "evaluate", "is_interface_allowed",
        },
        "app_config.pyi": {"load", "save", "get_active_app", "set_active_app", "AppConfigHandle"},
        "services.pyi": {"ServiceContext", "ServiceManager", "services"},
        "app_store.pyi": {
            "get_root", "set_root", "list_apps", "vfs_stats", "apps_usage_bytes", "check_quota",
            "read_app_config", "write_app_config", "update_app_config", "rollback_app", "delete_app",
            "verify_catalog_signature", "filter_catalog", "install_pylot_app_bundle",
            "install_from_catalog", "AtomicFileWriter", "AppLogBuffer", "log_buf",
        },
    }
    for fname, req in expected.items():
        path = SDK_ROOT / "src" / "pylotos" / fname
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names: set[str] = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names.add(node.target.id)
        missing = req - names
        assert not missing, f"{fname} missing exports: {sorted(missing)}"


def test_p0_10_app_theme_listener_lifecycle_and_close() -> None:
    """Constructing `App` without `run_async` leaks 0 listeners; `run_async` subscribes/unsubscribes cleanly."""
    install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()
    base_len = len(ui.theme_manager._listeners)

    try:
        apps = [ui.App(f"Static{i}", screens=[ui.Screen("S", children=[])]) for i in range(5)]
        assert len(ui.theme_manager._listeners) == base_len
        apps[0].close()
        apps[0].close()  # idempotent
        assert len(ui.theme_manager._listeners) == base_len
        assert apps[0]._on_state_change not in apps[0].state._listeners

        app = ui.App("Lifecycle", screens=[ui.Screen("S", children=[])])
        seen_dirty: list[bool] = []
        themes = ["light", "dark"]

        @app.every(50)
        def _tick():
            assert app._on_theme_change in ui.theme_manager._listeners
            app._dirty = False
            ui.theme_manager.set_theme(themes.pop(0))
            seen_dirty.append(app._dirty)
            app.stop()

        for _ in range(2):
            asyncio.run(app.run_async(cv=ui.Canvas()))
            assert app._on_theme_change not in ui.theme_manager._listeners
            assert len(ui.theme_manager._listeners) == base_len

        assert seen_dirty == [True, True]
    finally:
        ui.theme_manager.set_theme("dark")


def test_w1_prepacked_icons_and_draw_icon_scaled_unscaled() -> None:
    """`ICONS` stores static 32-byte ROM literals; `draw_icon` renders exact bounds across strip bands."""
    env = install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()

    # AST check: ICONS dict values must be static bytes constants (zero top-level _pack16 calls)
    tree = ast.parse((SDK_ROOT / "src" / "pylotos" / "ui" / "icons.py").read_text(encoding="utf-8"))
    icons_assign = next(
        n for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ICONS" for t in n.targets)
    )
    assert isinstance(icons_assign.value, ast.Dict)
    for v in icons_assign.value.values:
        assert isinstance(v, ast.Constant) and isinstance(v.value, bytes) and len(v.value) == 32

    for data in ui.icons.ICONS.values():
        assert isinstance(data, bytes) and len(data) == 32

    ui.icons.register_icon("chk_i", [0x8001] + [0] * 14 + [0x8001])
    ui.icons.register_icon("solid_b", b"\xff" * 32)
    assert ui.icons.draw_icon(None, "lock", 0, 0) is False
    assert ui.icons.draw_icon(ui.Canvas(), "no_such_icon", 0, 0) is False

    cv = ui.Canvas()

    def _draw(c):
        c.fill(ui.theme.BLACK)
        c.icon("chk_i", 10, 10, ui.theme.CYAN, size=16)
        c.icon("solid_b", 40, 30, ui.theme.GOLD, size=24)
        c.icon("solid_b", 80, 60, ui.theme.GREEN, size=8)

    cv.render(_draw, force=True)
    # Corners set, interior & right/bottom overshoot clear
    for px, py in ((10, 10), (25, 10), (10, 25), (25, 25)):
        assert env.pixel_at(px, py) == ui.theme.CYAN
    assert env.pixel_at(11, 11) == ui.theme.BLACK
    assert env.pixel_at(26, 10) == ui.theme.BLACK
    assert env.pixel_at(10, 26) == ui.theme.BLACK

    # Scaled size=24 exact bounds [40..63, 30..53]
    assert env.pixel_at(40, 30) == ui.theme.GOLD
    assert env.pixel_at(63, 53) == ui.theme.GOLD
    assert env.pixel_at(64, 30) == ui.theme.BLACK
    assert env.pixel_at(40, 54) == ui.theme.BLACK

    # Downscaled size=8 exact bounds [80..87, 60..67]
    assert env.pixel_at(80, 60) == ui.theme.GREEN
    assert env.pixel_at(87, 67) == ui.theme.GREEN
    assert env.pixel_at(88, 60) == ui.theme.BLACK
    assert env.pixel_at(80, 68) == ui.theme.BLACK


def test_w6_gauge_arc_integer_lut_determinism() -> None:
    """`Canvas.gauge_arc` uses ROM integer LUT (no `import math`) with deterministic multi-band output."""
    tree = ast.parse((SDK_ROOT / "src" / "pylotos" / "ui" / "canvas.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(a.name != "math" for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module != "math"

    env = install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()
    cv = ui.Canvas()

    def _counts(pct: int) -> tuple[int, int, int, int]:
        cv.render(
            lambda c: (
                c.fill(ui.theme.BLACK),
                c.gauge_arc(120, 90, 30, pct, fg=ui.theme.GOLD, bg=ui.theme.BORDER_SLATE),
            ),
            force=True,
        )
        fg_l = fg_r = bg_l = bg_r = 0
        for y in range(55, 95):
            for x in range(85, 156):
                px = env.pixel_at(x, y)
                if px == ui.theme.GOLD:
                    if x < 120:
                        fg_l += 1
                    elif x > 120:
                        fg_r += 1
                elif px == ui.theme.BORDER_SLATE:
                    if x < 120:
                        bg_l += 1
                    elif x > 120:
                        bg_r += 1
        return fg_l, fg_r, bg_l, bg_r

    fg_l, fg_r, bg_l, bg_r = _counts(0)
    assert fg_l + fg_r == 0 and bg_l + bg_r > 20

    fg_l, fg_r, bg_l, bg_r = _counts(50)
    assert fg_l > 10 and bg_r > 10

    fg_l, fg_r, bg_l, bg_r = _counts(100)
    assert fg_l + fg_r > 20 and bg_l + bg_r == 0
    snap1 = bytes(env.screen)

    # Determinism check
    _counts(100)
    assert bytes(env.screen) == snap1

    # r < 6 is a safe no-op
    cv.render(lambda c: (c.fill(ui.theme.BLACK), c.gauge_arc(120, 90, 5, 50)), force=True)
    assert all(b == 0 for b in env.screen)


def test_w4_app_draw_multiband_layout_cache_scroll_and_screen_switch() -> None:
    """Non-PSRAM strip canvas caches layout on band 0 and updates cleanly on scroll & screen switch."""
    env = install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()
    cv = ui.Canvas()
    assert cv._band_h < cv.height  # confirm multi-band strip canvas

    calls = [0]
    first_btn = ui.Button("Item 0", id="b0")
    orig_measure = first_btn.measure_h

    def _counted_measure(prof, w):
        calls[0] += 1
        return orig_measure(prof, w)

    first_btn.measure_h = _counted_measure
    items = [first_btn] + [ui.Button(f"Item {i}", id=f"b{i}") for i in range(1, 7)]
    alt_btn = ui.Button("Alt Screen", id="b_alt")
    app = ui.App(
        "CacheTest",
        screens=[ui.Screen("Main", children=items), ui.Screen("Second", children=[alt_btn])],
    )

    cv.render(app.draw, force=True)
    assert calls[0] == 1  # measured once on band 0, NOT 9x!
    snap0 = bytes(env.screen)
    assert first_btn.last_rect is not None

    # Move focus to bottom item so auto-scroll advances
    app.focus_idx = len(items) - 1
    cv.render(app.draw, force=True)
    assert calls[0] == 2
    assert app.scroll_y > 0
    assert bytes(env.screen) != snap0
    assert items[-1].last_rect is not None
    assert 0 <= items[-1].last_rect[1] < cv.height

    # Switch to screen 1
    app.set_screen(1)
    cv.render(app.draw, force=True)
    assert app.scroll_y == 0
    assert alt_btn.last_rect is not None
    assert bytes(env.screen) != snap0


def test_w5_text_input_modal_keypad_geometry_parity() -> None:
    """`TextInputModal` touch keypad draw and hit-test share identical `_keypad_geom` coordinates."""
    install_sim("m5stack_core2")
    ui = _reload_ui()
    from pylotos.ui.widgets import _keypad_geom

    # Verify both height branches (h >= 200 and 160 <= h < 200)
    assert _keypad_geom(320, 240)[0] == 66
    assert _keypad_geom(320, 170)[0] == 54

    cv = ui.Canvas()
    modal = ui.TextInputModal("Secret", initial="")
    cv.render(modal.draw, force=True)

    key_y0, row_h, col_w, btn_w = _keypad_geom(cv.width, cv.height)
    # Tap row 0 col 0 ('1'), row 1 col 0 ('q'), row 2 col 0 ('a'), row 3 col 0 ('z')
    for r in range(4):
        tx = 6 + col_w // 2
        ty = key_y0 + r * row_h + row_h // 2
        assert modal.handle_event((ui.theme.EVT_TOUCH, 0, "", 0, tx, ty)) is None
    ay = key_y0 + 4 * row_h + row_h // 2
    # Shift -> 'A' -> Space -> Del -> OK
    assert modal.handle_event((ui.theme.EVT_TOUCH, 0, "", 0, 6 + btn_w // 2, ay)) is None
    assert modal.handle_event((ui.theme.EVT_TOUCH, 0, "", 0, 6 + col_w // 2, key_y0 + 2 * row_h + row_h // 2)) is None
    assert modal.handle_event((ui.theme.EVT_TOUCH, 0, "", 0, 6 + btn_w + btn_w // 2, ay)) is None
    assert modal.handle_event((ui.theme.EVT_TOUCH, 0, "", 0, 6 + 2 * btn_w + btn_w // 2, ay)) is None
    res = modal.handle_event((ui.theme.EVT_TOUCH, 0, "", 0, 6 + 3 * btn_w + btn_w // 2, ay))
    assert res == ("save", "1qazA")

    # ESC button on fresh modal
    modal2 = ui.TextInputModal("Cancel", initial="x")
    cv.render(modal2.draw, force=True)
    res2 = modal2.handle_event((ui.theme.EVT_TOUCH, 0, "", 0, 6 + 4 * btn_w + btn_w // 2, ay))
    assert res2 == ("cancel", None)


def test_w8_wireless_wired_poll_into_timeouts_and_obd2_table() -> None:
    """Shared `_poll_into` timeout semantics and all `decode_obd2_pid` table entries work accurately."""
    env = install_sim("m5stack_cores3")
    from pylotos import wired, wireless

    env.wireless["nfc_tags"].clear()
    assert asyncio.run(wireless.recv_rf_into(bytearray(16), poll_ms=1, timeout_ms=2)) == 0
    assert asyncio.run(wireless.recv_espnow_into(bytearray(16), poll_ms=1, timeout_ms=2)) == 0
    assert asyncio.run(wireless.poll_nfc_into(bytearray(8), poll_ms=1, timeout_ms=2)) == 0
    assert asyncio.run(wired.recv_can_into(bytearray(16), poll_ms=1, timeout_ms=2)) is None
    assert asyncio.run(wired.read_rs485_into(bytearray(16), poll_ms=1, timeout_ms=2)) == 0

    assert wired.decode_obd2_pid(bytes([4, 0x41, 0x0C, 0x1F, 0x40])) == {
        "pid": 0x0C, "name": "engine_rpm", "value": 2000, "unit": "rpm",
    }
    assert wired.decode_obd2_pid(bytes([3, 0x41, 0x0D, 88])) == {
        "pid": 0x0D, "name": "vehicle_speed", "value": 88, "unit": "km/h",
    }
    assert wired.decode_obd2_pid(bytes([3, 0x41, 0x05, 130])) == {
        "pid": 0x05, "name": "coolant_temp", "value": 90, "unit": "C",
    }
    assert wired.decode_obd2_pid(bytes([3, 0x41, 0x11, 255])) == {
        "pid": 0x11, "name": "throttle_pct", "value": 100, "unit": "%",
    }
    assert wired.decode_obd2_pid(bytes([3, 0x41, 0x04, 128])) == {
        "pid": 0x04, "name": "engine_load", "value": 50, "unit": "%",
    }
    assert wired.decode_obd2_pid(bytes([3, 0x41, 0x2F, 77])) == {
        "pid": 0x2F, "name": "raw", "value": 77, "unit": "",
    }
    with pytest.raises(ValueError):
        wired.decode_obd2_pid(b"\x01\x41\x0C")
    with pytest.raises(ValueError):
        wired.decode_obd2_pid(b"\x04\x42\x0C\x00")


def test_sim_font8x8_import_ordering_and_mock_hal_describe() -> None:
    """`pylotos_sim.font8x8` works before `install_sim()` without importing `hal`; `hal.describe()` stays intact."""
    probe = (
        "import sys, pylotos_sim.font8x8 as f8; "
        "assert 'hal' not in sys.modules; "
        "pts = []; f8.draw_char_8x8(lambda x, y, c: pts.append((x, y, c)), 'A', 0, 0, 1); "
        "assert len(pts) > 5; "
        "assert 'hal' not in sys.modules; "
        "assert len(f8._FONT_5X7) == 475"
    )
    env_vars = dict(os.environ)
    env_vars["PYTHONPATH"] = str(SDK_ROOT / "src")
    subprocess.run([sys.executable, "-c", probe], env=env_vars, check=True)

    env = install_sim("m5stack_cores3")
    import hal
    from pylotos.ui.fonts import _FONT_5X7 as UI_FONT
    from pylotos_sim import font8x8

    assert font8x8._FONT_5X7 == UI_FONT
    assert env.wireless is env.wired
    d_s3 = hal.describe()
    assert {"board_id", "display", "memory", "wired"} <= set(d_s3)
    assert d_s3["wired"]["usb_ncm_capable"] is True
    assert d_s3["wired"]["rmii_capable"] is False

    install_sim("m5stack_core2")
    d_c2 = sys.modules["hal"].describe()
    assert d_c2["wired"]["rmii_capable"] is True
    assert d_c2["wired"]["usb_ncm_capable"] is False

    with pytest.raises(ValueError):
        install_sim("nonexistent_board_xyz")

    # Verify sys_ota setdefault preservation
    orig_ota = sys.modules.get("sys_ota")
    sentinel = types.ModuleType("sys_ota")
    sys.modules["sys_ota"] = sentinel
    try:
        install_sim("m5stack_cardputer_adv")
        assert sys.modules["sys_ota"] is sentinel
    finally:
        if orig_ota is not None:
            sys.modules["sys_ota"] = orig_ota
        else:
            sys.modules.pop("sys_ota", None)


def test_docs_site_board_matrix_keyboard_trackball_and_examples_readme(tmp_path: Path) -> None:
    """Docs site board matrix shows `keyboard`/`trackball` and `examples/README.md` lists all 18 scripts."""
    out_dir = tmp_path / "_site"
    build_docs_site(out_dir)
    index_html = (out_dir / "index.html").read_text(encoding="utf-8")

    # Locate Cardputer ADV and T-Deck rows inside the 30-board simulator matrix table
    table_html = index_html[index_html.index('id="simulator-boards"') :]
    cp_pos = table_html.index("<td><code>m5stack_cardputer_adv</code></td>")
    cp_row = table_html[cp_pos : table_html.index("</tr>", cp_pos)]
    assert "keyboard" in cp_row

    td_pos = table_html.index("<td><code>lilygo_t_deck</code></td>")
    td_row = table_html[td_pos : table_html.index("</tr>", td_pos)]
    assert "keyboard" in td_row
    assert "trackball" in td_row
    assert "touch" in td_row

    readme = (SDK_ROOT / "examples" / "README.md").read_text(encoding="utf-8")
    assert "18" in readme.splitlines()[0]
    examples = sorted(p.name for p in (SDK_ROOT / "examples").glob("*.py"))
    assert len(examples) == 18
    for name in examples:
        assert name in readme, f"examples/README.md missing {name}"


def test_w9_ui_renderer_js_all_widgets_and_themes() -> None:
    """`web/ui_renderer.js` passes `node --check`, exports all UMD symbols, and renders all 18 widgets."""
    if not shutil.which("node"):
        return
    js_path = SDK_ROOT / "web" / "ui_renderer.js"
    subprocess.run(["node", "--check", str(js_path)], check=True)

    script = r"""
const R = require(process.argv[1]);
const keys = Object.keys(R).sort();
const expected = ["ACCENTS","ICON_PATHS","THEMES","iconSvg","mount","renderModelHtml","renderNodeHtml"];
if (JSON.stringify(keys) !== JSON.stringify(expected)) throw new Error("Export mismatch: " + keys);
if (R.renderNodeHtml(null) !== "" || R.renderNodeHtml({type: "toString"}) !== "" || R.renderNodeHtml({type: "__proto__"}) !== "") {
  throw new Error("Prototype safety failed");
}
const model = {
  title: "AllWidgets",
  theme: "dark",
  active_screen: 0,
  board: { board_id: "m5stack_core2", chip: "esp32", display: "320x240", input: "touch" },
  notifications: { unread: 2, active: { message: "Alert!", level: "warn", icon: "lock" } },
  screens: [
    {
      title: "Main",
      icon: "lock",
      children: [
        { type: "grid", cols: 2, children: [
          { type: "metric", id: "m1", label: "Temp", value: 23, unit: "C", trend: "+1", accent: "cyan" },
          { type: "gauge", id: "g1", label: "Load", value: 50, min: 0, max: 100, unit: "%", accent: "gold" },
        ]},
        { type: "row", children: [{ type: "kv", id: "k1", label: "Host", value: "node1" }] },
        { type: "col", children: [{ type: "divider", id: "d1", label: "Controls" }] },
        { type: "card", id: "c1", title: "Panel", accent: "cyan", children: [
          { type: "progress", id: "p1", label: "Sync", value: 75, max: 100, accent: "ok" },
          { type: "sparkline", id: "sp1", label: "RSSI", data: [-60, -55, -50], unit: "dBm", accent: "cyan" },
          { type: "badge", id: "bg1", label: "Gate", text: "OK", tone: "ok" },
          { type: "button", id: "bt1", label: "Go", variant: "primary" },
          { type: "switch", id: "sw1", label: "Relay", value: true },
          { type: "slider", id: "sl1", label: "Dim", value: 40, min: 0, max: 100, step: 5, unit: "%" },
          { type: "number", id: "nu1", label: "Port", value: 8080, min: 1, max: 65535, step: 1 },
          { type: "select", id: "se1", label: "Mode", value: "Auto", options: ["Auto", "Manual"] },
          { type: "text", id: "tx1", label: "Pass", value: "", password: true, placeholder: "secret" },
          { type: "list", id: "li1", items: [{ label: "Item A", value: "1" }] },
        ]},
      ],
    },
    { title: "Second", icon: "settings", children: [] },
  ],
};
for (const tn of ["dark", "light", "high_contrast"]) {
  const html = R.renderModelHtml({ ...model, theme: tn });
  for (const tok of [
    `data-pui-theme="${tn}"`, 'pui-card', 'pui-gauge', 'pui-pbar', 'pui-sw on', 'pui-ico',
    'data-pui-level="warn"', 'type="password"', 'data-pui-act="click"', 'data-pui-act="toggle"',
    'data-pui-act="slider"', 'data-pui-act="number"', 'data-pui-act="change"',
    'data-pui-act="text"', 'data-pui-act="select"', 'data-pui-tab="1"',
  ]) {
    if (!html.includes(tok)) throw new Error(`Missing token ${tok} in theme ${tn}`);
  }
}
const xssHtml = R.renderModelHtml({
  ...model,
  theme_tokens: { bg: '#000" onmouseover="alert(1)', accent: '<svg/onload=1>' },
});
if (!xssHtml.includes('--pui-bg:#000&quot; onmouseover=&quot;alert(1);')) {
  throw new Error("theme_tokens quote escaping failed: " + xssHtml);
}
if (!xssHtml.includes('--pui-accent:&lt;svg/onload=1&gt;;')) {
  throw new Error("theme_tokens angle bracket escaping failed: " + xssHtml);
}
if (xssHtml.includes('" onmouseover="')) {
  throw new Error("theme_tokens style attribute breakout detected");
}
console.log("OK");
"""
    res = subprocess.run(["node", "-e", script, str(js_path)], capture_output=True, text=True, check=True)
    assert res.stdout.strip() == "OK"
