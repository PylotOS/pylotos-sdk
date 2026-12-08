"""Tests for PylotCSS (`style.pcss`/`user.pcss`), per-display `include_screen`, and `.ppkg` packaging."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

from pylotos_sim.mock_hal import install_sim
from pylotos_sim.pkg import pack_app_dir, unpack_ppkg


def _ui():
    return importlib.import_module("pylotos.ui")


def test_hex_to_rgb565_and_specificity_cascade() -> None:
    install_sim("m5stack_core2")
    ui = _ui()
    assert ui.hex_to_rgb565("#38BDF8") == ui.theme.CYAN
    assert ui.hex_to_rgb565("#000") == 0
    assert ui.hex_to_rgb565("#FFF") == 0xFFFF
    assert ui.hex_to_rgb565("invalid") is None

    sheet = ui.parse_pcss(
        """
        :root { --accent: #10B981; --surface: #112233; }
        * { padding: 2; }
        Card { background: var(--surface); gap: 3; }
        .alert { border-color: #F59E0B; gap: 5; }
        Card.alert { border-color: #EF4444; }
        #hero_card { padding: 8; border-color: #38BDF8; }
        """
    )
    ctx = {
        "display": "standard",
        "target": "hardware",
        "color": "rgb565",
        "shape": "rect",
        "width": 320,
        "height": 240,
        "input": "touch",
        "theme": "dark",
    }
    pal, wtok, vars_dict = sheet.resolve_tokens(
        ctx, ui.theme.theme_manager.palette_for(False), ui.theme.theme_manager.web_tokens()
    )
    assert pal["accent"] == ui.hex_to_rgb565("#10B981")
    assert wtok["surface"] == "#112233"

    card = ui.Card("Telemetry", id="hero_card", cls="alert", style={"gap": 9})
    resolved = sheet.resolve_for(card, ctx, vars_dict)
    assert resolved["background"] == "#112233"
    assert resolved["border_color"] == "#38BDF8"  # #id wins over Card.alert and .alert
    assert resolved["padding"] == 8
    assert resolved["gap"] == 9  # inline style wins over class/type


def test_pcss_media_overrides_round_mono_and_focus_skip() -> None:
    css_src = """
    :root { --bar: #0F172A; }
    @media (display: round) {
      #scr_home { title: "Dial"; }
      #btn_hidden { display: none; }
      #grid_kpi { cols: 1; }
      #lbl_temp { label: "Temp"; }
    }
    @media (color: mono) {
      Sparkline, CanvasBox { display: none; }
      Card { padding: 1; }
    }
    @media (max-width: 160px) {
      Row { direction: column; }
    }
    @media (target: web) {
      :root { --accent: #22C55E; }
      #card_main { padding: 12; }
    }
    @media (target: mobile) {
      #grid_kpi { cols: 1; }
    }
    """

    install_sim("m5stack_dial")  # 240x240 round GC9A01
    ui = _ui()
    btn_hide = ui.Button("HiddenOnRound", id="btn_hidden")
    btn_keep = ui.Button("OK", id="btn_keep")
    metric = ui.Metric("Outside Temperature", 23.5, unit="C", id="lbl_temp")
    grid = ui.Grid([metric, ui.Metric("Hum", 45, unit="%", id="m_hum")], cols=2, id="grid_kpi")
    row = ui.Row([btn_hide, btn_keep], id="row_act")
    spark = ui.Sparkline("Hist", [20, 21, 22], id="sp_1")
    scr = ui.Screen("Long Home Title", [grid, row, spark], id="scr_home")
    app = ui.App("Media Demo", screens=[scr], style=css_src, user_style="#btn_keep { label: 'GO'; }")

    cv = ui.Canvas()
    app.draw(cv)

    assert scr._style_text("title", scr.title) == "Dial"
    assert btn_hide._is_hidden() is True
    assert btn_hide not in app._focus_lists[0]
    assert btn_keep in app._focus_lists[0]
    assert btn_keep._style_text("label", btn_keep.label) == "GO"  # user.pcss override applied
    assert grid._eff_cols(cv.profile, 200) == 1
    assert metric._style_text("label", metric.label) == "Temp"

    web_dict = app.to_web_dict()
    assert web_dict["theme_tokens"]["accent"] == "#22C55E"
    assert "@container (max-width: 420px)" in web_dict["custom_css"]
    assert '[data-pui-node="grid_kpi"]' in web_dict["custom_css"]
    assert "display: round" not in web_dict["custom_css"].lower()

    app.close()

    # Check 1-bit OLED mono hide rule & narrow max-width column stacking
    install_sim("heltec_wifi_lora_32_v3")  # 128x64 mono SSD1306
    cv_oled = ui.Canvas()
    app.draw(cv_oled)
    assert spark._is_hidden() is True
    assert spark.measure_h(cv_oled.profile, 120) == 0
    assert row._eff_cols(cv_oled.profile, 120) == 1
    app.close()


def test_modular_include_screen_per_display_variant_and_ppkg(tmp_path: Path) -> None:
    app_dir = tmp_path / "smart_node"
    screens_dir = app_dir / "screens"
    screens_dir.mkdir(parents=True)
    (screens_dir / "__init__.py").write_text("", encoding="utf-8")
    (screens_dir / "overview.py").write_text(
        "from pylotos import ui\n"
        "def build_screen(st, app):\n"
        "    return ui.Screen('Standard Overview', [ui.Metric('Temp', st.bind('t'), id='m_std')], id='scr_ov')\n",
        encoding="utf-8",
    )
    (screens_dir / "overview_round.py").write_text(
        "from pylotos import ui\n"
        "def build_screen(st, app):\n"
        "    return ui.Screen('RoundDial', [ui.Gauge('Temp', st.bind('t'), id='g_rnd')], id='scr_ov')\n",
        encoding="utf-8",
    )
    (app_dir / "style.pcss").write_text(":root { --accent: #38BDF8; }\n", encoding="utf-8")
    (app_dir / "manifest.json").write_text(
        json.dumps({"id": "smart_node", "name": "Smart Node", "version": "1.0.0", "screens": ["overview"]}),
        encoding="utf-8",
    )
    (app_dir / "ui.design.json").write_text('{"schema": 1}', encoding="utf-8")
    (app_dir / "main.py").write_text(
        "from pylotos import ui\napp = ui.App('Smart Node')\napp.include_screen('screens.overview')\n",
        encoding="utf-8",
    )

    sys.path.insert(0, str(app_dir))
    try:
        install_sim("m5stack_dial")
        ui = _ui()
        app_rnd = ui.App("Test Round")
        scr_rnd = app_rnd.include_screen("screens.overview")
        assert scr_rnd.title == "RoundDial"
        assert scr_rnd.children[0].id == "g_rnd"
        app_rnd.close()

        for mod_name in [m for m in list(sys.modules) if m == "screens" or m.startswith("screens.")]:
            sys.modules.pop(mod_name, None)

        install_sim("m5stack_core2")
        app_std = ui.App("Test Std")
        scr_std = app_std.include_screen("screens.overview")
        assert scr_std.title == "Standard Overview"
        assert scr_std.children[0].id == "m_std"
        app_std.close()
    finally:
        if str(app_dir) in sys.path:
            sys.path.remove(str(app_dir))
        for mod_name in [m for m in list(sys.modules) if m == "screens" or m.startswith("screens.")]:
            sys.modules.pop(mod_name, None)

    ppkg_path = tmp_path / "smart_node.ppkg"
    pkg = pack_app_dir(app_dir, out_path=ppkg_path, include_design=False)
    assert pkg["format"] == "pylot-app-v2"
    assert "screens/overview.py" in pkg["files"]
    assert "screens/overview_round.py" in pkg["files"]
    assert "style.pcss" in pkg["files"]
    assert "ui.design.json" not in pkg["files"]

    out_dir = tmp_path / "extracted"
    written = unpack_ppkg(ppkg_path, out_dir)
    assert len(written) == len(pkg["files"])
    assert (out_dir / "screens" / "overview_round.py").is_file()

    # Corrupt checksum raises ValueError
    tampered = json.loads(ppkg_path.read_text(encoding="utf-8"))
    tampered["files"]["style.pcss"]["content"] = "/* tampered */"
    bad_pkg = tmp_path / "bad.ppkg"
    bad_pkg.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        unpack_ppkg(bad_pkg, tmp_path / "bad_out")


def test_include_screen_supports_canonical_and_legacy_signatures(tmp_path: Path) -> None:
    app_dir = tmp_path / "compat_pkg"
    screens_dir = app_dir / "screens"
    screens_dir.mkdir(parents=True)
    (screens_dir / "__init__.py").write_text("", encoding="utf-8")
    (screens_dir / "canonical.py").write_text(
        "from pylotos import ui\n"
        "def build_screen(st, app):\n"
        "    return ui.Screen('Canonical', [ui.Switch('Relay K1', st.bind('ch1'), id='sw_c')], id='scr_c')\n",
        encoding="utf-8",
    )
    (screens_dir / "legacy.py").write_text(
        "from pylotos import ui\n"
        "def build_screen(app, st):\n"
        "    return ui.Screen('Legacy', [ui.Switch('Relay K1', st.bind('ch1'), id='sw_l')], id='scr_l')\n",
        encoding="utf-8",
    )
    (screens_dir / "broken.py").write_text(
        "def build_screen(st, app):\n"
        "    return object().non_existent_attr\n",
        encoding="utf-8",
    )

    sys.path.insert(0, str(app_dir))
    try:
        install_sim("m5stack_core_basic")
        ui = _ui()
        app = ui.App("Compat Test", state={"ch1": True})
        scr_c = app.include_screen("screens.canonical", variant_fallback=False)
        scr_l = app.include_screen("screens.legacy", variant_fallback=False)
        assert scr_c.title == "Canonical"
        assert scr_c.children[0].id == "sw_c"
        assert scr_l.title == "Legacy"
        assert scr_l.children[0].id == "sw_l"
        with pytest.raises(AttributeError):
            app.include_screen("screens.broken", variant_fallback=False)
        app.close()
    finally:
        if str(app_dir) in sys.path:
            sys.path.remove(str(app_dir))
        for mod_name in [m for m in list(sys.modules) if m == "screens" or m.startswith("screens.")]:
            sys.modules.pop(mod_name, None)

