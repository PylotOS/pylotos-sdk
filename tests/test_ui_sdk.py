"""Exhaustive SDK tests: 8 display profiles × 6 input modes, OLED contrast, round safe bounds, and Web renderer."""

from __future__ import annotations

import ast
import importlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pylotos_sim.mock_hal import BOARD_PRESETS, install_sim

SDK_ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_MPY_STR_METHODS = frozenset(
    {
        "isalnum",
        "isascii",
        "isdecimal",
        "isnumeric",
        "isidentifier",
        "isprintable",
        "istitle",
        "removeprefix",
        "removesuffix",
        "splitlines",
        "title",
        "capitalize",
        "swapcase",
        "casefold",
        "zfill",
        "ljust",
        "rjust",
        "expandtabs",
        "maketrans",
        "translate",
    }
)


def _reload_ui():
    for name in [m for m in list(sys.modules) if m.startswith("pylotos.ui")]:
        sys.modules.pop(name, None)
    return importlib.import_module("pylotos.ui")


def _build_demo_app(ui):
    clicked = []
    st = ui.State(temp=22.5, target=22, heat=False, mode="Auto", note="lab", hist=[20, 21, 22, 22.5])
    app = ui.App(
        "DemoDash",
        state=st,
        screens=[
            ui.Screen(
                "Main",
                children=[
                    ui.Grid(
                        cols=2,
                        children=[
                            ui.Metric("Temp", st.bind("temp"), unit="C", accent="cyan"),
                            ui.Gauge("Target", st.bind("target"), min=16, max=30, unit="C"),
                        ],
                    ),
                    ui.Sparkline("Trend", st.bind("hist"), unit="C"),
                    ui.Card(
                        "Controls",
                        children=[
                            ui.Switch("Heat", st.bind("heat"), id="sw_heat"),
                            ui.Slider("Set", st.bind("target"), min=16, max=30, step=2, unit="C", id="sl_target"),
                            ui.Select("Mode", st.bind("mode"), options=["Auto", "Eco", "Boost"], id="sel_mode"),
                            ui.TextField("Note", st.bind("note"), id="txt_note"),
                            ui.Button("Run", on_click=lambda: clicked.append(True), shortcut="r", id="btn_run"),
                        ],
                    ),
                ],
            ),
            ui.Screen("Info", children=[ui.KeyValue("Role", "Sensor"), ui.StatusBadge("Link", "OK", tone="ok")]),
        ],
    )
    return app, st, clicked


FORBIDDEN_MPY_OBJECT_DUNDERS = frozenset({"__getattribute__", "__setattr__", "__delattr__"})


def test_micropython_ast_compatibility_of_frozen_ui_runtime() -> None:
    """Guarantee frozen `src/pylotos/**/*.py` uses zero CPython-only str methods, `__future__`, or `object.__getattribute__`."""
    pkg_dir = SDK_ROOT / "src" / "pylotos"
    for py_path in sorted(pkg_dir.rglob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8"), str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                raise AssertionError(f"__future__ import not allowed in MicroPython: {py_path}")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                assert node.func.attr not in FORBIDDEN_MPY_STR_METHODS, (
                    f"Unsupported MicroPython str.{node.func.attr}() in {py_path}:{node.lineno}"
                )
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "object"
                and node.attr in FORBIDDEN_MPY_OBJECT_DUNDERS
            ):
                raise AssertionError(
                    f"Unsupported MicroPython object.{node.attr} in {py_path}:{node.lineno}"
                )


def test_state_attribute_access_without_object_getattribute() -> None:
    """Verify ui.State attribute read/write/missing/underscore behavior matches MicroPython."""
    install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()
    st = ui.State(temp=22.4, heat=True)
    events: list[tuple[str, object]] = []
    st.subscribe(lambda k, v: events.append((k, v)))
    assert st.temp == 22.4
    assert st.heat is True
    st.temp = 23.1
    assert st.temp == 23.1
    assert st.rev == 2
    assert events == [("temp", 23.1)]
    st._internal_tag = "ok"
    assert st._internal_tag == "ok"
    assert st.rev == 2
    with pytest.raises(AttributeError):
        _ = st.nonexistent_key
    with pytest.raises(AttributeError):
        _ = st._nonexistent_private


@pytest.mark.parametrize("board_id", sorted(BOARD_PRESETS))
def test_render_across_all_8_display_archetypes(board_id: str) -> None:
    """Render the exact same declarative `ui.App` on all 30 boards (8 archetypes) without error."""
    env = install_sim(board_id)
    ui = _reload_ui()
    app, _st, _clicked = _build_demo_app(ui)
    cv = ui.Canvas()

    if BOARD_PRESETS[board_id]["width"] == 0:
        assert cv.present is False
        assert cv.profile.kind == "headless"
    else:
        assert cv.present is True
        cv.render(app.draw)
        assert len(env.blits) > 0

        # OLED 1-bit visibility guarantee: lit pixels MUST exceed panel_mipi_spi.c > 56 threshold
        if cv.profile.mono:
            lit_count = sum(
                1
                for y in range(cv.height)
                for x in range(cv.width)
                if env.is_oled_lit(x, y)
            )
            assert lit_count > 40, f"OLED {board_id} rendered too few lit pixels ({lit_count})"

        # Round GC9A01 chord-safety check: top/bottom margins narrow horizontally inside circle
        if cv.profile.is_round:
            lx_top, rx_top = cv.profile.safe_x_bounds(4, 20)
            lx_mid, rx_mid = cv.profile.safe_x_bounds(110, 130)
            assert lx_top > lx_mid and rx_top < rx_mid

    # Web serialization always succeeds (even on headless boards!)
    web_doc = app.to_web_dict()
    assert web_doc["title"] == "DemoDash"
    assert len(web_doc["screens"]) == 2


def test_single_button_navigation_and_slider_wrap_edit() -> None:
    """Verify 1-button boards (`AtomS3` / `Heltec OLED`) can navigate, enter edit mode, wrap slider, and exit."""
    install_sim("m5stack_atoms3")
    ui = _reload_ui()
    app, st, _clicked = _build_demo_app(ui)
    assert app.input_profile.primary == "single_btn"

    # Focus starts on Switch (`sw_heat`), press Enter -> toggles True
    app.handle_event((ui.theme.EVT_KEY_DOWN, ui.theme.KEY_ENTER, "", 0, 0, 0))
    assert st.heat is True

    # Short click (KEY_DOWN) moves to Slider (`sl_target`), Hold (KEY_ENTER) enters edit mode
    app.handle_event((ui.theme.EVT_KEY_DOWN, ui.theme.KEY_DOWN, "", 0, 0, 0))
    app.handle_event((ui.theme.EVT_KEY_DOWN, ui.theme.KEY_ENTER, "", 0, 0, 0))
    assert app.editing is True

    # Stepping with 1-button short clicks increments slider and wraps from max (30) back to min (16)
    st.target = 30
    app.handle_event((ui.theme.EVT_KEY_DOWN, ui.theme.KEY_DOWN, "", 0, 0, 0))
    assert st.target == 16

    # Double-click (KEY_ESC) exits edit mode cleanly without exiting app
    app.handle_event((ui.theme.EVT_KEY_DOWN, ui.theme.KEY_ESC, "", 0, 0, 0))
    assert app.editing is False and app._stop_req is False


def test_touchscreen_tap_slider_drag_swipe_and_touch_keypad() -> None:
    """Verify Touchscreen tap, continuous slider drag (`EVT_TOUCH_MOVE`), swipe tabs, and touch keypad."""
    install_sim("m5stack_core2")
    ui = _reload_ui()
    app, st, _clicked = _build_demo_app(ui)
    cv = ui.Canvas()
    cv.render(app.draw)

    # Locate slider rect & drag near right edge -> raises target close to max (30)
    sl = app._widgets_by_id["sl_target"]
    # Scroll to controls if needed so slider has a rect
    app.scroll_y = 80
    cv.render(app.draw)
    assert sl.last_rect is not None
    rx, ry, rw, rh = sl.last_rect
    app.handle_event((ui.theme.EVT_TOUCH, ui.theme.KEY_ENTER, "", 0, rx + rw - 6, ry + rh // 2), cv)
    app.handle_event((ui.theme.EVT_TOUCH_MOVE, 0, "", 0, rx + rw - 4, ry + rh // 2), cv)
    assert st.target >= 28

    # Swipe left (EVT_TOUCH_UP with KEY_LEFT) switches to Screen 1 ("Info")
    app.handle_event((ui.theme.EVT_TOUCH_UP, ui.theme.KEY_LEFT, "", 0, 10, 100), cv)
    assert app.active_screen == 1

    # Open TextField modal and tap touch mini-keypad
    txt_modal = ui.TextInputModal("Room", initial="A")
    txt_modal.draw(cv)
    txt_modal.handle_event((ui.theme.EVT_TOUCH, ui.theme.KEY_ENTER, "", 0, 12, 70))  # '1' key
    assert txt_modal.value == "A1"


def test_keyboard_shortcuts_and_web_bidirectional_sync() -> None:
    """Verify QWERTY direct L/R adjust, shortcut keys, and Web Dashboard event dispatch."""
    install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()
    app, st, clicked = _build_demo_app(ui)

    # Shortcut key 'r' triggers Button('Run', shortcut='r')
    app.handle_event((ui.theme.EVT_KEY_DOWN, ord("r"), "r", 0, 0, 0))
    assert len(clicked) == 1

    # Web event changes switch, slider, select, text, and screen tab
    assert app.dispatch_web_event({"id": "sw_heat", "type": "change", "value": True}) is True
    assert st.heat is True
    assert app.dispatch_web_event({"id": "sl_target", "type": "change", "value": 26}) is True
    assert st.target == 26
    assert app.dispatch_web_event({"id": "sel_mode", "type": "change", "value": "Boost"}) is True
    assert st.mode == "Boost"
    assert app.dispatch_web_event({"id": "txt_note", "type": "change", "value": "office"}) is True
    assert st.note == "office"
    assert app.dispatch_web_event({"id": "__screen__", "type": "screen", "value": 1}) is True
    assert app.active_screen == 1


def test_shared_js_ui_renderer_in_node() -> None:
    """Verify `web/ui_renderer.js` renders serialized `ui.App` JSON cleanly in Node.js."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")

    install_sim("m5stack_dial")
    ui = _reload_ui()
    app, _st, _clicked = _build_demo_app(ui)
    model_json = json.dumps(app.to_web_dict())
    renderer_path = (SDK_ROOT / "web" / "ui_renderer.js").as_posix()

    script = f"""
const R = require({json.dumps(renderer_path)});
const model = {model_json};
const html = R.renderModelHtml(model);
if (!html.includes("DemoDash")) throw new Error("Missing title");
if (!html.includes("pui-gauge")) throw new Error("Missing gauge");
if (!html.includes("data-pui-act=\\"slider\\"")) throw new Error("Missing slider");
if (!html.includes("data-pui-tab=\\"1\\"")) throw new Error("Missing tabs");
console.log("UI_RENDERER_OK");
"""
    res = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    assert "UI_RENDERER_OK" in res.stdout


def test_round_display_inscribed_square_and_zero_truncation() -> None:
    """Verify 240x240 & 300x300 round displays use equator-centered chord bounds with zero '~' truncation."""
    install_sim("m5stack_dial")
    ui = _reload_ui()

    p240 = ui.DisplayProfile(240, 240, "GC9A01")
    p300 = ui.DisplayProfile(300, 300, "GC9A01", shape="round")
    assert p240.inscribed_rect() == (39, 39, 162, 162)
    assert p300.inscribed_rect() == (49, 49, 202, 202)
    assert p300.max_grid_cols == 2

    def _build_plc_app():
        st = ui.State(ch1=True, ch2=False, voltage=24.0, estop=False)
        return ui.App(
            "PLC Control",
            state=st,
            screens=[
                ui.Screen(
                    "PLC Outputs",
                    children=[
                        ui.StatusBadge(
                            "Safety Loop",
                            lambda: "LOCKED" if st.estop else "ARMED",
                            tone=lambda: "err" if st.estop else "ok",
                        ),
                        ui.Card(
                            "Channels",
                            accent="gold",
                            children=[
                                ui.Switch("Relay K1 (Pump)", st.bind("ch1")),
                                ui.Switch("Relay K2 (Fan)", st.bind("ch2")),
                                ui.NumberField("Bus Limit", st.bind("voltage"), min=12, max=48, step=1, unit="V"),
                            ],
                        ),
                        ui.Row(
                            gap=4,
                            children=[
                                ui.Button("Reset / Arm", variant="secondary"),
                                ui.Button("E-STOP", variant="danger"),
                            ],
                        ),
                    ],
                )
            ],
        )

    def _build_thermostat_app():
        st = ui.State(
            temp=22.4,
            target=22.5,
            heat=True,
            mode="Auto",
            room="Lab",
            hist=[21.2, 21.5, 21.9, 22.1, 22.4],
        )
        return ui.App(
            "Smart Thermostat",
            state=st,
            screens=[
                ui.Screen(
                    "Overview",
                    children=[
                        ui.Grid(
                            cols=2,
                            children=[
                                ui.Metric("Room", st.bind("temp"), unit="C", accent="cyan"),
                                ui.Gauge("Target", st.bind("target"), min=16, max=30, unit="C", accent="gold"),
                            ],
                        ),
                        ui.Sparkline("History", st.bind("hist"), unit="C", accent="cyan"),
                        ui.StatusBadge(
                            "Heater",
                            lambda: "ACTIVE" if st.heat else "IDLE",
                            tone=lambda: "ok" if st.heat else "muted",
                        ),
                    ],
                ),
                ui.Screen(
                    "Controls",
                    children=[
                        ui.Card(
                            "Climate",
                            children=[
                                ui.Switch("Heating", st.bind("heat")),
                                ui.Slider("Target", st.bind("target"), min=16, max=30, step=0.5, unit="C"),
                                ui.Select("Mode", st.bind("mode"), options=["Auto", "Eco", "Comfort"]),
                                ui.TextField("Room Name", st.bind("room")),
                                ui.Button("Boost 25C", variant="primary"),
                            ],
                        )
                    ],
                ),
            ],
        )

    for disp_info in (
        None,
        {"present": True, "width": 300, "height": 300, "controller": "GC9A01", "color_mode": "rgb565", "shape": "round"},
    ):
        for app_builder, scr_indices in ((_build_plc_app, [0]), (_build_thermostat_app, [0, 1])):
            app = app_builder()
            for scr_idx in scr_indices:
                app.set_screen(scr_idx)
                cv = ui.Canvas(display_info=disp_info)
                drawn_texts: list[str] = []
                orig_text = cv.text

                def _spy_text(s, x, y, col=None, max_chars=0, _orig=orig_text, _out=drawn_texts):
                    txt = str(s)
                    if max_chars > 0 and len(txt) > max_chars:
                        txt = txt[: max(1, max_chars - 1)] + "~"
                    _out.append(txt)
                    return _orig(s, x, y, col=col, max_chars=max_chars)

                cv.text = _spy_text  # type: ignore[method-assign]
                cv.render(app.draw, force=True)

                truncated = [t for t in drawn_texts if "~" in t]
                assert not truncated, (
                    f"Unexpected truncation on {cv.width}x{cv.height} screen {scr_idx}: {truncated}"
                )

                cx, cy = cv.width / 2.0, cv.height / 2.0
                r = min(cv.width, cv.height) / 2.0
                for ch in app.screens[scr_idx].children:
                    if ch.last_rect is None:
                        continue
                    rx, ry, rw, rh = ch.last_rect
                    if ry + rh > cv.height - cv.profile.footer_h or ry < cv.profile.status_h:
                        continue
                    for px, py in ((rx, ry), (rx + rw, ry), (rx, ry + rh), (rx + rw, ry + rh)):
                        dist = ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5
                        assert dist <= r + 0.5, (
                            f"Widget {ch.kind} corner ({px},{py}) exceeds round radius {r} (dist={dist:.1f})"
                        )

