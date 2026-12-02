"""Verification suite for all 16 runnable SDK examples, .pyi stubs, and sdk.pylotos.org site builder."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from pylotos_sim.cli import load_script_target
from pylotos_sim.mock_hal import install_sim

SDK_ROOT = Path(__file__).resolve().parents[1]
if str(SDK_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(SDK_ROOT / "tools"))

from build_docs_site import EXAMPLE_CARDS, build_docs_site  # noqa: E402


def test_all_pyi_stubs_parse_cleanly() -> None:
    """Ensure every .pyi stub in src/ parses without syntax errors."""
    stubs = sorted((SDK_ROOT / "src").rglob("*.pyi"))
    assert len(stubs) >= 12
    for stub in stubs:
        ast.parse(stub.read_text(encoding="utf-8"), filename=str(stub))


def test_all_eighteen_examples_are_micropython_compatible_and_render_in_sim() -> None:
    """Verify all 18 example scripts avoid CPython-only constructs and render cleanly in pylotos-sim."""
    example_files = sorted((SDK_ROOT / "examples").glob("*.py"))
    assert len(example_files) >= 18
    assert len(EXAMPLE_CARDS) == len(example_files)

    board_map = {fname: board for fname, _t, board, _d in EXAMPLE_CARDS}

    for script in example_files:
        src = script.read_text(encoding="utf-8")
        assert "from __future__ import" not in src, f"{script.name} uses __future__"
        tree = ast.parse(src, filename=str(script))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in (
                    "removeprefix",
                    "removesuffix",
                    "isascii",
                ), f"{script.name} uses CPython-only str.{node.attr}"

        board_id = board_map.get(script.name, "m5stack_cardputer_adv")
        env = install_sim(board_id)
        import pylotos.ui as ui

        kind, target = load_script_target(script)
        assert kind == "app"
        cv = ui.Canvas()
        if env.preset["width"] > 0 and env.preset["height"] > 0:
            cv.render(target.draw)
            assert len(env.blits) > 0, f"{script.name} produced no LCD blits on {board_id}"
        web_doc = target.to_web_dict()
        assert web_doc.get("screens"), f"{script.name} produced empty Web UI screens"


def test_sdk_docs_site_builder_and_cname(tmp_path: Path) -> None:
    """Verify tools/build_docs_site.py builds sdk.pylotos.org with CNAME, 20 docs, and 18 examples."""
    out_dir = tmp_path / "_site"
    summary = build_docs_site(out_dir)
    assert summary["docs"] >= 20
    assert summary["examples"] >= 18
    assert summary["boards"] == 30

    cname_path = out_dir / "CNAME"
    assert cname_path.is_file()
    assert cname_path.read_text(encoding="utf-8").strip() == "sdk.pylotos.org"

    assert (out_dir / "index.html").is_file()
    assert (out_dir / "examples" / "index.html").is_file()
    for expected_doc in (
        "Home.html",
        "Getting-Started.html",
        "Tutorial-UI-HMI-Themes-and-Fonts.html",
        "Tutorial-Simulator-and-Testing.html",
        "Tutorial-Events-Services-and-App-Store.html",
        "Tutorial-Asymmetric-OTA-SD-and-BLE-DFU.html",
        "Tutorial-Security-Policy-and-CoreDump.html",
        "Tutorial-LAN-AI-MCP-Bridge-and-Skills.html",
        "Tutorial-Power-Management-ULP-and-Onboarding.html",
        "Tutorial-Wireless-C-HAL-and-Zero-Copy.html",
        "Tutorial-LoRa-SubGHz-and-ISM-Duty-Cycle.html",
        "Tutorial-WiFi6-BLE-ESPNOW-and-802154.html",
        "Tutorial-NFC-IR-and-GNSS.html",
        "Tutorial-Wired-Network-Ethernet-and-USB-NCM.html",
        "Tutorial-CAN-TWAI-RS485-and-DMX512.html",
        "Tutorial-Audio-USB-OTG-and-Edge-AI.html",
        "Tutorial-Smart-Home-MQTT-and-Industrial-Buses.html",
        "Tutorial-Audio-ULP-Industrial-and-OTA.html",
        "Examples-Gallery.html",
        "API-Reference.html",
    ):
        assert (out_dir / "docs" / expected_doc).is_file(), f"Missing {expected_doc}"

    ex_html = (out_dir / "examples" / "index.html").read_text(encoding="utf-8")
    assert 'id="nav-toggle"' in (out_dir / "index.html").read_text(encoding="utf-8")
    assert 'id="nav-toggle"' in ex_html
    assert 'id="quick-deploy-bar"' in ex_html
    assert "https://pylotos.org/apps/?sdk_example=smart_thermostat.py&amp;autorun=1" in ex_html
    assert "/api/apps/upload" in ex_html
    sdk_gs = (out_dir / "docs" / "Getting-Started.html").read_text(encoding="utf-8")
    assert 'id="nav-toggle"' in sdk_gs
    assert 'id="docs-nav-toggle"' in sdk_gs
    css_text = (out_dir / "style.css").read_text(encoding="utf-8")
    assert "@media (max-width: 640px)" in css_text
    assert ".nav-toggle" in css_text
    assert ".docs-nav-toggle" in css_text
