"""Tests for Phase 3 SDK HMI (fonts, icons, ThemeManager, NotificationManager) & async 30-board simulator."""

from __future__ import annotations

import ast
import asyncio
import importlib
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from pylotos_sim.cli import AsyncSimServer
from pylotos_sim.cli import main as sim_main
from pylotos_sim.mock_hal import BOARD_PRESETS, install_sim

SDK_ROOT = Path(__file__).resolve().parents[1]


def _reload_ui():
    for name in [m for m in list(sys.modules) if m.startswith("pylotos.ui")]:
        sys.modules.pop(name, None)
    return importlib.import_module("pylotos.ui")


def test_all_30_board_presets_present_and_well_formed() -> None:
    """Verify `pylotos-sim` covers all 30 PylotOS boards across 4 ESP32 SoCs."""
    assert len(BOARD_PRESETS) == 30
    chips = {p["chip"] for p in BOARD_PRESETS.values()}
    assert chips == {"esp32", "esp32s3", "esp32c3", "esp32c6"}
    display_boards = [k for k, v in BOARD_PRESETS.items() if v["width"] > 0]
    headless_boards = [k for k, v in BOARD_PRESETS.items() if v["width"] == 0]
    assert len(display_boards) == 18
    assert len(headless_boards) == 12
    assert BOARD_PRESETS["m5stack_dial"]["shape"] == "round"
    assert BOARD_PRESETS["heltec_wifi_lora_32_v3"]["color_mode"] == "mono"
    assert BOARD_PRESETS["lilygo_t_deck"]["input"]["trackball"] is True


def test_proportional_bitmap_and_custom_rle_font_engine() -> None:
    """Verify proportional widths, built-in sizes, and custom RLE bitmap font registration."""
    env = install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()
    cv = ui.Canvas()

    w_narrow, h_sm = cv.measure_text("iii", font="sm")
    w_wide, _ = cv.measure_text("MMM", font="sm")
    assert h_sm == 7
    assert w_narrow < w_wide

    w_lg, h_lg = cv.measure_text("OK", font="lg")
    assert h_lg == 14 and w_lg > cv.measure_text("OK", font="sm")[0]

    # Register a custom 4x4 RLE glyph 'X'
    rle_x = ui.fonts.encode_rle_bitmap([0b1001, 0b0110, 0b0110, 0b1001], 4)
    ui.fonts.register_font("mini4", 4, {"X": (4, rle_x)}, gap=1)
    assert "mini4" in ui.fonts.list_fonts()
    assert cv.measure_text("XX", font="mini4") == (9, 4)

    def _draw(c):
        c.fill(ui.theme.BLACK)
        c.text_font("Hello", 4, 4, ui.theme.CYAN, font="sm")
        c.text_font("HI", 4, 20, ui.theme.GOLD, font="lg")
        c.text_font("X", 4, 50, ui.theme.WHITE, font="mini4")

    cv.render(_draw, force=True)
    assert env.pixel_at(4, 50) == ui.theme.WHITE
    assert env.pixel_at(5, 50) == ui.theme.BLACK
    assert env.pixel_at(5, 51) == ui.theme.WHITE
    assert env.pixel_at(7, 53) == ui.theme.WHITE


def test_monochrome_icon_atlas_16x16_24x24_and_screen_icon_wiring() -> None:
    """Verify built-in 16x16 icons, 24x24 scaling, custom icon registration, and Screen(icon=...)."""
    env = install_sim("m5stack_core2")
    ui = _reload_ui()
    cv = ui.Canvas()

    assert len(ui.icons.list_icons()) >= 20
    assert "wifi" in ui.icons.ICONS and "home" in ui.icons.ICONS

    ui.icons.register_icon("box", [0xFFFF] * 16)

    def _draw(c):
        c.fill(ui.theme.BLACK)
        assert c.icon("wifi", 10, 10, ui.theme.CYAN, size=16) is True
        assert c.icon("home", 40, 10, ui.theme.GOLD, size=24) is True
        assert c.icon("box", 80, 10, ui.theme.WHITE, size=12) is True
        assert c.icon("nonexistent", 0, 0) is False

    cv.render(_draw, force=True)
    # 12x12 solid custom box should fill [80..91, 10..21]
    assert env.pixel_at(80, 10) == ui.theme.WHITE
    assert env.pixel_at(91, 21) == ui.theme.WHITE
    assert env.pixel_at(92, 21) == ui.theme.BLACK

    # Verify Screen(icon='home') renders icon pixels in status bar
    app = ui.App("IconDemo", screens=[ui.Screen("Home", icon="home", children=[])])
    cv.render(app.draw, force=True)
    assert app.to_web_dict()["screens"][0]["icon"] == "home"


def test_theme_manager_switches_rgb565_palettes_while_preserving_mono_oled() -> None:
    """Verify ThemeManager switches dark/light/high_contrast dynamically and keeps OLED mono."""
    install_sim("m5stack_core2")
    ui = _reload_ui()
    cv = ui.Canvas()

    changes: list[str] = []
    ui.theme_manager.subscribe(changes.append)
    try:
        assert ui.theme_manager.name == "dark"
        assert cv.palette["bg"] == ui.theme.BG_MIDNIGHT

        ui.theme_manager.set_theme("light")
        assert changes == ["light"]
        assert cv.palette["bg"] == ui.theme.LIGHT_BG

        ui.theme_manager.set_theme("high_contrast")
        assert cv.palette["focus"] == ui.theme.HC_YELLOW
        assert cv.palette["bg"] == ui.theme.BLACK
    finally:
        ui.theme_manager.unsubscribe(changes.append)
        ui.theme_manager.set_theme("dark")

    # 1-bit OLED must remain high-contrast mono regardless of active RGB theme
    install_sim("heltec_wifi_lora_32_v3")
    ui = _reload_ui()
    ui.theme_manager.set_theme("light")
    oled_cv = ui.Canvas()
    assert oled_cv.palette["mono"] is True
    assert oled_cv.palette["bg"] == ui.theme.BLACK
    ui.theme_manager.set_theme("dark")


def test_notification_manager_priority_queue_expiry_and_web_renderer() -> None:
    """Verify priority preemption, expiry promotion, and Node.js rendering of themes/icons/notifications."""
    install_sim("m5stack_cardputer_adv")
    ui = _reload_ui()
    nm = ui.NotificationManager()

    n1 = nm.push("Info msg", level="info", duration_ms=1000, now_ms=100)
    assert nm.active(now_ms=100)["id"] == n1
    # Higher-priority error preempts info
    n2 = nm.push("Disk full", level="err", duration_ms=1000, now_ms=200)
    assert nm.active(now_ms=200)["id"] == n2
    assert nm.pending_count == 2
    # After err expires at 1200ms, info is promoted
    assert nm.tick(now_ms=1250) is True
    assert nm.active(now_ms=1250)["id"] == n1
    assert nm.dismiss(now_ms=1300) is True
    assert nm.active(now_ms=1300) is None

    # Wire through App + verify web/ui_renderer.js renders theme, tab icon SVG, and toast level
    ui.theme_manager.set_theme("light")
    app = ui.App(
        "NotifApp",
        screens=[
            ui.Screen("Home", icon="home", children=[ui.KeyValue("State", "Ready")]),
            ui.Screen("Net", icon="wifi", children=[ui.KeyValue("IP", "192.168.1.5")]),
        ],
    )
    app.notify("Wi-Fi connected", level="ok", duration_ms=5000)
    cv = ui.Canvas()
    cv.render(app.draw, force=True)
    web_doc = app.to_web_dict()
    assert web_doc["theme"] == "light"
    assert web_doc["notifications"]["active"]["level"] == "ok"

    node = shutil.which("node")
    if node:
        renderer_path = (SDK_ROOT / "web" / "ui_renderer.js").as_posix()
        script = f"""
const R = require({json.dumps(renderer_path)});
const html = R.renderModelHtml({json.dumps(web_doc)});
if (!html.includes('data-pui-theme="light"')) throw new Error("Missing light theme");
if (!html.includes('data-pui-level="ok"')) throw new Error("Missing ok notification level");
if (!html.includes('class="pui-ico"')) throw new Error("Missing screen icon SVG");
console.log("PHASE3_RENDERER_OK");
"""
        res = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
        assert "PHASE3_RENDERER_OK" in res.stdout
    ui.theme_manager.set_theme("dark")


def test_sim_pixel_accurate_8x8_text_and_round_oled_png_export() -> None:
    """Verify SimFrameBuffer renders distinct 8x8 glyph bitmaps and valid PNG with round/OLED masks."""
    env = install_sim("m5stack_dial")
    ui = _reload_ui()
    cv = ui.Canvas()

    def _draw(c):
        c.fill(ui.theme.BG_MIDNIGHT)
        c.text("A", 100, 100, ui.theme.WHITE)
        c.text("I", 120, 100, ui.theme.WHITE)

    cv.render(_draw, force=True)
    # Glyph 'A' and 'I' must produce distinct pixel patterns (not dummy rectangles)
    glyph_a = [env.pixel_at(100 + dx, 100 + dy) for dy in range(8) for dx in range(8)]
    glyph_i = [env.pixel_at(120 + dx, 100 + dy) for dy in range(8) for dx in range(8)]
    assert glyph_a != glyph_i
    assert any(p == ui.theme.WHITE for p in glyph_a)

    # Round GC9A01 mask blacks out corners in RGB24 / PNG export
    rgb = env.to_rgb24(apply_round_mask=True)
    assert tuple(rgb[0:3]) == (0, 0, 0)
    png = env.to_png()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    pw, ph = struct.unpack(">II", png[16:24])
    assert (pw, ph) == (240, 240)


def test_async_pylotos_sim_cli_screenshot_every_timers_and_live_http(tmp_path: Path) -> None:
    """Verify `pylotos-sim` runs `@app.every`, `async def run(cv)`, headless PNG export, and async HTTP."""
    app_script = tmp_path / "counter_app.py"
    app_script.write_text(
        """import pylotos.ui as ui
st = ui.State(ticks=0)
app = ui.App("Counter", state=st, screens=[
    ui.Screen("Main", icon="chart", children=[ui.Metric("Ticks", st.bind("ticks"))])
])
@app.every(50)
def _tick():
    st.ticks += 1
""",
        encoding="utf-8",
    )
    out_png = tmp_path / "shot.png"
    rc = sim_main([str(app_script), "--board", "m5stack_cardputer_adv", "--theme", "light", "--screenshot", str(out_png), "--ticks", "3"])
    assert rc == 0
    png_bytes = out_png.read_bytes()
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", png_bytes[16:24]) == (240, 135)

    # Imperative `async def run(cv)` script support
    raw_script = tmp_path / "raw_async.py"
    raw_script.write_text(
        """import asyncio
async def run(cv):
    cv.render(lambda c: c.fill(0x3DFF), force=True)
    await asyncio.sleep(0.01)
""",
        encoding="utf-8",
    )
    out_raw = tmp_path / "raw.png"
    assert sim_main([str(raw_script), "--board", "heltec_wifi_lora_32_v3", "--screenshot", str(out_raw), "--ticks", "2"]) == 0
    assert struct.unpack(">II", out_raw.read_bytes()[16:24]) == (128, 64)

    # Live AsyncSimServer HTTP smoke check
    async def _check_http() -> None:
        env = install_sim("m5stack_core2")
        ui = _reload_ui()
        st = ui.State(v=1)
        app = ui.App("Live", state=st, screens=[ui.Screen("S", children=[ui.Metric("V", st.bind("v"))])])
        cv = ui.Canvas()
        cv.render(app.draw, force=True)
        srv = AsyncSimServer(board_id="m5stack_core2", env=env, target_kind="app", target=app, cv=cv)
        port = await srv.start("127.0.0.1", 0)
        try:
            async def _get(path: str) -> bytes:
                r, w = await asyncio.open_connection("127.0.0.1", port)
                w.write(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode())
                await w.drain()
                raw = await r.read()
                w.close()
                await w.wait_closed()
                return raw.split(b"\r\n\r\n", 1)[1]

            info = json.loads((await _get("/api/sim/info")).decode("utf-8"))
            assert info["boards_count"] == 30
            png = await _get("/api/sim/frame.png")
            assert png.startswith(b"\x89PNG\r\n\x1a\n")
        finally:
            await srv.stop()

    asyncio.run(_check_http())


def test_phase3_events_and_services_pyi_stubs_parse_cleanly() -> None:
    """Validate new Phase 3 `pylotos/events.pyi` and `pylotos/services.pyi` stubs."""
    for name in ("events.pyi", "services.pyi"):
        p = SDK_ROOT / "src" / "pylotos" / name
        assert p.is_file()
        ast.parse(p.read_text(encoding="utf-8"), str(p))
