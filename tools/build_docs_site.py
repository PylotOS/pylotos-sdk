#!/usr/bin/env python3
"""Static documentation, tutorial, and interactive examples site builder for `sdk.pylotos.org`.

Zero external dependencies — reads `docs/*.md`, `examples/*.py`, `src/pylotos_sim`,
and `website/` assets to emit a complete GitHub Pages bundle with `CNAME` (`sdk.pylotos.org`).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from pylotos_sim.mock_hal import BOARD_PRESETS  # noqa: E402

DOCS_DIR = REPO_ROOT / "docs"
EXAMPLES_DIR = REPO_ROOT / "examples"
WEBSITE_DIR = REPO_ROOT / "website"
BRAND_DIR = WEBSITE_DIR / "assets" / "brand"

CHIP_LABELS = {
    "esp32": "ESP32",
    "esp32s3": "ESP32-S3",
    "esp32c3": "ESP32-C3",
    "esp32c6": "ESP32-C6",
}

EXAMPLE_CARDS = (
    (
        "smart_thermostat.py",
        "Smart Thermostat",
        "m5stack_dial",
        "Adaptive 8-display climate dashboard with reactive State, Gauge, Sparkline, Slider & @app.every.",
    ),
    (
        "hmi_themes_and_alerts.py",
        "HMI Themes, Fonts & Alerts",
        "m5stack_core2",
        "Runtime ThemeManager (dark/light/high_contrast), priority NotificationManager, RLE fonts & 21 icons.",
    ),
    (
        "pubsub_service_monitor.py",
        "OS EventBus & Services",
        "m5stack_cardputer_adv",
        "Typed pylotos.events PubSub bus, background services status, Asymmetric OTA & heap monitor.",
    ),
    (
        "background_env_service.py",
        "Background Service Daemon",
        "m5stack_atoms3",
        "Dual-mode /apps/services/ SERVICE_MANIFEST daemon + foreground live CO2/Lux telemetry preview.",
    ),
    (
        "app_config_and_policy_demo.py",
        "App Config, Policy & Quota",
        "m5stack_core2",
        "3-layer per-device app_config, runtime policy gate (ALLOW/ASK/DENY) & VFS storage quota check.",
    ),
    (
        "ota_and_coredump_diagnostics.py",
        "Asym-OTA & CoreDump Diag",
        "m5stack_cardputer_adv",
        "Asymmetric Recovery-OTA (asym-v1) status, confirm_boot() & 0x13000 Flash ELF CoreDump inspector.",
    ),
    (
        "power_sleep_and_ulp_monitor.py",
        "esp_pm Sleep & ULP Monitor",
        "m5stack_stickc_plus2",
        "Dynamic Frequency Scaling, Tickless Light Sleep, smooth backlight dim & ULP shared RTC RAM.",
    ),
    (
        "lora_mesh_messenger.py",
        "LoRa SX1262 Zero-Copy Mesh",
        "lilygo_t_deck",
        "hal.rf SX1262 + Cap LoRa attach, EU868 1% duty-cycle budget, replay-protected MIC framing & recv_into.",
    ),
    (
        "subghz_cc1101_and_overlays.py",
        "Sub-GHz CC1101 & Overlays",
        "lilygo_t_embed",
        "Declarative hardware overlays (Cap LoRa-1262, Grove units) & pin-guarded CC1101 Sub-GHz transceiver.",
    ),
    (
        "espnow_swarm_radar.py",
        "ESP-NOW P2P Swarm Radar",
        "m5stack_nanoc6",
        "Connectionless 2.4 GHz peer broadcast/unicast, zero-copy recv_into, binary telemetry & RSSI Sparkline.",
    ),
    (
        "c6_wifi6_twt_and_802154.py",
        "C6 Wi-Fi 6 iTWT & 802.15.4",
        "waveshare_esp32c6_lcd_147",
        "ESP32-C6 triple-radio 2.4 GHz esp_coex, Wi-Fi 6 iTWT, NimBLE Coded PHY (S=8) & raw IEEE 802.15.4.",
    ),
    (
        "nfc_badge_scanner.py",
        "NFC / RFID & NDEF Scanner",
        "m5stack_dial",
        "M5Stack Dial WS1850S & Grove RFID2/PN532 UID scan, block 4 read & pure-Python NDEF URI/Text decoder.",
    ),
    (
        "ir_universal_remote.py",
        "RMT IR Remote & GNSS",
        "m5stack_cardputer_adv",
        "38 kHz hardware-carrier ESP-IDF RMT v2 NEC remote paired with fixed-point C NMEA/UBX GNSS fix viewer.",
    ),
    (
        "audio_synth_and_industrial.py",
        "Core 0 DMA Audio, ULP & CAN",
        "m5stack_cores3",
        "16 kHz PCM sine synthesizer on Core 0 I2S DMA, ULP shared RTC memory & CAN 2.0B / TWAI loopback.",
    ),
    (
        "mqtt_home_assistant_dashboard.py",
        "MQTT + Home Assistant",
        "m5stack_dial",
        "Zero-dependency async MQTT 3.1.1 client with automatic Home Assistant sensor discovery from hal.describe().",
    ),
    (
        "modbus_plc_and_can_gateway.py",
        "Modbus RTU/TCP & CAN PLC",
        "m5stack_core2",
        "Industrial Modbus RTU CRC-16 frame builder/verifier & 500 kbps CAN 2.0B / TWAI PDO gateway.",
    ),
    (
        "ethernet_failover_and_usb_ncm.py",
        "Ethernet Failover & USB-NCM",
        "m5stack_cores3",
        "OS-owned hal.net W5500 SPI Ethernet + ESP32-S3 USB-NCM hot-plug failover, static IP & Bridge policy.",
    ),
    (
        "rs485_modbus_and_dmx512.py",
        "RS-485 DE/RE, DMX512 & CAN OBD-II",
        "m5stack_core2",
        "Hardware DE/RE hal.rs485 Modbus RTU, ANSI E1.11 DMX512 break/MAB & filtered hal.can OBD-II decoder.",
    ),
)


@dataclass(frozen=True)
class SidebarItem:
    """Single sidebar navigation entry parsed from `docs/_Sidebar.md`."""

    label: str
    href: str
    slug: str | None
    external: bool


def slugify_heading(text: str) -> str:
    """Create a URL-safe anchor ID from a Markdown heading."""
    plain = re.sub(r"`([^`]+)`", r"\1", text)
    plain = re.sub(r"[^a-zA-Z0-9\s-]", "", plain).strip().lower()
    return re.sub(r"[\s-]+", "-", plain) or "section"


def rewrite_doc_href(raw_href: str, known_slugs: set[str]) -> str:
    """Rewrite relative Markdown doc/example links into static HTML paths."""
    if raw_href.startswith(("http://", "https://", "mailto:", "#")):
        return raw_href
    base, _, frag = raw_href.partition("#")
    suffix = f"#{frag}" if frag else ""
    stem = base[:-3] if base.endswith(".md") else base
    if stem in known_slugs:
        return f"./{stem}.html{suffix}"
    if stem.startswith("docs/") and stem[5:] in known_slugs:
        return f"./{stem[5:]}.html{suffix}"
    return raw_href


def render_inline_markdown(text: str, known_slugs: set[str]) -> str:
    """Render inline code, links, bold, and italic Markdown safely."""
    code_tokens: list[str] = []

    def _stash_code(match: re.Match[str]) -> str:
        idx = len(code_tokens)
        code_tokens.append(f"<code>{html.escape(match.group(1))}</code>")
        return f"\x00CODE{idx}\x00"

    escaped = re.sub(r"`([^`]+)`", _stash_code, text)
    escaped = html.escape(escaped, quote=False)

    def _replace_link(match: re.Match[str]) -> str:
        label = match.group(1)
        href = rewrite_doc_href(match.group(2).strip(), known_slugs)
        attrs = ' target="_blank" rel="noopener noreferrer"' if href.startswith("http") else ""
        return f'<a href="{html.escape(href, quote=True)}"{attrs}>{label}</a>'

    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _replace_link, escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", escaped)

    for idx, snippet in enumerate(code_tokens):
        escaped = escaped.replace(f"\x00CODE{idx}\x00", snippet)
    return escaped


def markdown_to_html(md_text: str, known_slugs: set[str]) -> str:
    """Convert GitHub-Flavored Markdown into semantic HTML matching `style.css`."""
    lines = md_text.splitlines()
    out: list[str] = []
    i = 0
    total = len(lines)

    while i < total:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines: list[str] = []
            i += 1
            while i < total and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            cls = f' class="language-{html.escape(lang, quote=True)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        if re.fullmatch(r"[-*_]{3,}", stripped):
            out.append("<hr>")
            i += 1
            continue

        heading_match = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            raw_title = heading_match.group(2).strip()
            anchor = slugify_heading(raw_title)
            rendered = render_inline_markdown(raw_title, known_slugs)
            out.append(f'<h{level} id="{anchor}">{rendered}</h{level}>')
            i += 1
            continue

        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < total and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            alert_cls = ""
            if quote_lines and re.match(r"^\[!(WARNING|CAUTION|IMPORTANT)\]$", quote_lines[0]):
                alert_cls = ' class="alert-warning"'
                quote_lines = quote_lines[1:]
            elif quote_lines and re.match(r"^\[!(NOTE|TIP)\]$", quote_lines[0]):
                quote_lines = quote_lines[1:]
            body = "<br>".join(
                render_inline_markdown(ql, known_slugs) for ql in quote_lines if ql
            )
            out.append(f"<blockquote{alert_cls}><p>{body}</p></blockquote>")
            continue

        if "|" in stripped and i + 1 < total and re.match(r"^\|?[\s:-]+\|", lines[i + 1].strip()):
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < total and "|" in lines[i].strip() and lines[i].strip():
                # Protect escaped pipes `\|` inside table cells
                safe_row = lines[i].strip().replace(r"\|", "\x01")
                cells = [c.strip().replace("\x01", "|") for c in safe_row.strip("|").split("|")]
                rows.append(cells)
                i += 1

            thead = "".join(f"<th>{render_inline_markdown(c, known_slugs)}</th>" for c in header_cells)
            tbody_rows = []
            for row in rows:
                tds = "".join(f"<td>{render_inline_markdown(c, known_slugs)}</td>" for c in row)
                tbody_rows.append(f"<tr>{tds}</tr>")
            out.append(
                f'<div class="table-wrap"><table><thead><tr>{thead}</tr></thead>'
                f'<tbody>{"".join(tbody_rows)}</tbody></table></div>'
            )
            continue

        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < total and re.match(r"^[-*]\s+", lines[i].strip()):
                item_text = re.sub(r"^[-*]\s+", "", lines[i].strip())
                items.append(f"<li>{render_inline_markdown(item_text, known_slugs)}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue

        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < total and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{render_inline_markdown(item_text, known_slugs)}</li>")
                i += 1
            out.append(f"<ol>{''.join(items)}</ol>")
            continue

        para_lines: list[str] = []
        while i < total:
            cur = lines[i].strip()
            if (
                not cur
                or cur.startswith(("```", "#", ">"))
                or re.fullmatch(r"[-*_]{3,}", cur)
                or re.match(r"^([-*]|\d+\.)\s+", cur)
                or ("|" in cur and i + 1 < total and re.match(r"^\|?[\s:-]+\|", lines[i + 1].strip()))
            ):
                break
            para_lines.append(cur)
            i += 1
        out.append(f"<p>{render_inline_markdown(' '.join(para_lines), known_slugs)}</p>")

    return "\n".join(out)


def parse_sidebar(sidebar_path: Path, known_slugs: set[str]) -> list[tuple[str, list[SidebarItem]]]:
    """Parse `docs/_Sidebar.md` into titled navigation groups."""
    groups: list[tuple[str, list[SidebarItem]]] = []
    current_title = "SDK Documentation"
    current_items: list[SidebarItem] = []

    for raw_line in sidebar_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("#"):
            if current_items:
                groups.append((current_title, current_items))
                current_items = []
            current_title = line.lstrip("#").strip()
            continue
        link_match = re.match(r"^[-*]\s+\[([^\]]+)\]\(([^)]+)\)", line)
        if link_match:
            label, target = link_match.group(1), link_match.group(2).strip()
            external = target.startswith(("http://", "https://"))
            href = target if external else rewrite_doc_href(target, known_slugs)
            slug = None if external else (target[:-3] if target.endswith(".md") else target)
            current_items.append(SidebarItem(label=label, href=href, slug=slug, external=external))

    if current_items:
        groups.append((current_title, current_items))
    return groups


def render_head(title: str, description: str, root_prefix: str) -> str:
    """Render shared `<head>` tags with PylotOS 2B-2 brand icons & OpenGraph metadata."""
    extra_css = """
  <style>
    .sdk-pill{display:inline-flex;align-items:center;padding:2px 8px;margin-left:8px;border-radius:999px;font-size:0.72rem;font-weight:700;letter-spacing:0.06em;background:rgba(56,189,248,0.16);color:#38BDF8;border:1px solid rgba(56,189,248,0.4)}
    .code-modal-pre{max-height:420px;overflow:auto;background:#020617;border:1px solid #334155;border-radius:10px;padding:14px;font-size:0.82rem;line-height:1.45}
  </style>"""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <meta name="theme-color" content="#0B1120">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="https://sdk.pylotos.org/">
  <meta property="og:image" content="https://sdk.pylotos.org/assets/brand/social-preview-1280x640.png">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="icon" type="image/svg+xml" href="{root_prefix}favicon.svg">
  <link rel="icon" href="{root_prefix}favicon.ico" sizes="any">
  <link rel="apple-touch-icon" href="{root_prefix}apple-touch-icon.png">
  <link rel="manifest" href="{root_prefix}site.webmanifest">
  <link rel="stylesheet" href="{root_prefix}style.css">{extra_css}
</head>"""


def render_navbar(root_prefix: str, active_nav: str) -> str:
    """Render shared responsive top navbar with mobile hamburger drawer for `sdk.pylotos.org`."""
    docs_cls = ' class="active"' if active_nav == "docs" else ""
    ex_cls = ' class="active"' if active_nav == "examples" else ""
    return f"""<header class="site-header" id="site-header">
  <div class="nav-inner">
    <a class="brand-link" href="{root_prefix}index.html" aria-label="PylotOS SDK Home">
      <img src="{root_prefix}assets/brand/pylotos-lockup-dark.svg" alt="PylotOS">
      <span class="sdk-pill">SDK</span>
    </a>
    <button class="nav-toggle" id="nav-toggle" type="button" aria-label="Toggle navigation menu" aria-expanded="false" aria-controls="primary-nav">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true">
        <line x1="3" y1="6" x2="21" y2="6"></line>
        <line x1="3" y1="12" x2="21" y2="12"></line>
        <line x1="3" y1="18" x2="21" y2="18"></line>
      </svg>
    </button>
    <nav class="nav-links" id="primary-nav" aria-label="Primary Navigation">
      <a href="{root_prefix}docs/Getting-Started.html">Quickstart</a>
      <a href="{root_prefix}docs/Home.html"{docs_cls}>Tutorials &amp; Docs</a>
      <a href="{root_prefix}examples/index.html"{ex_cls}>Examples ({len(EXAMPLE_CARDS)})</a>
      <a href="{root_prefix}docs/API-Reference.html">API Reference</a>
      <a href="https://pylotos.org/flash/" target="_blank" rel="noopener noreferrer">Web Flasher</a>
      <a href="https://pylotos.org/" target="_blank" rel="noopener noreferrer">pylotos.org</a>
      <a class="btn btn-secondary btn-sm" href="https://github.com/PylotOS/pylotos-sdk" target="_blank" rel="noopener noreferrer">GitHub</a>
    </nav>
  </div>
</header>
<script>
(() => {{
  const hdr = document.getElementById('site-header');
  const btn = document.getElementById('nav-toggle');
  if (!hdr || !btn) return;
  const setOpen = (open) => {{
    hdr.classList.toggle('nav-open', open);
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }};
  btn.addEventListener('click', () => setOpen(!hdr.classList.contains('nav-open')));
  hdr.querySelectorAll('.nav-links a').forEach((a) => a.addEventListener('click', () => setOpen(false)));
  document.addEventListener('keydown', (e) => {{ if (e.key === 'Escape') setOpen(false); }});
}})();
</script>"""


def render_footer(root_prefix: str) -> str:
    """Render shared footer for `sdk.pylotos.org`."""
    return f"""<footer class="site-footer">
  <div class="container">
    <div class="footer-inner">
      <div>
        <strong>PylotOS Developer SDK</strong> (<code>sdk.pylotos.org</code>) &mdash; Adaptive UI, Zero-Copy Wireless &amp; 30-Board Simulator (MIT License).
      </div>
      <div class="nav-links">
        <a href="{root_prefix}docs/Getting-Started.html">Getting Started</a>
        <a href="{root_prefix}examples/index.html">Examples</a>
        <a href="{root_prefix}docs/API-Reference.html">API Reference</a>
        <a href="https://pylotos.org/" target="_blank" rel="noopener noreferrer">PylotOS Main Site</a>
        <a href="https://pylotos.org/flash/" target="_blank" rel="noopener noreferrer">Web Flasher</a>
        <a href="https://pylotos.org/apps/" target="_blank" rel="noopener noreferrer">App Studio</a>
        <a href="https://github.com/PylotOS/pylotos-sdk" target="_blank" rel="noopener noreferrer">SDK Repo</a>
      </div>
    </div>
    <p class="footer-disclaimer">
      M5Stack and ESP32 are trademarks of their respective owners. PylotOS is an independent open-source project and is not affiliated with or endorsed by M5Stack or Espressif.
    </p>
  </div>
</footer>"""


def build_landing_page() -> str:
    """Build flagship `index.html` landing page for `sdk.pylotos.org`."""
    ex_cards_html: list[str] = []
    for fname, title, board, desc in EXAMPLE_CARDS:
        studio_url = f"https://pylotos.org/apps/?sdk_example={fname}&autorun=1"
        ex_cards_html.append(
            f"""<article class="card">
          <span class="card-badge">{html.escape(board)}</span>
          <h3>{html.escape(title)}</h3>
          <p>{html.escape(desc)}</p>
          <p style="margin-top:12px;">
            <a href="{html.escape(studio_url, quote=True)}" target="_blank" rel="noopener noreferrer">&#9889; Deploy to Board &rarr;</a>
            &middot; <a href="./examples/index.html#{html.escape(fname[:-3])}">Source</a>
            &middot; <a href="./examples/{html.escape(fname)}"><code>.py</code></a>
          </p>
        </article>"""
        )

    board_rows: list[str] = []
    for bid in sorted(BOARD_PRESETS.keys()):
        p = BOARD_PRESETS[bid]
        chip = str(p["chip"])
        chip_lbl = CHIP_LABELS.get(chip, chip.upper())
        w, h = int(p["width"]), int(p["height"])
        res = "Headless (Web UI)" if (w == 0 or h == 0) else f"{w}\u00d7{h} ({p['color_mode']})"
        inp = p.get("input", {})
        modes = [k for k in ("keyboard", "touch", "encoder", "trackball") if inp.get(k)]
        if inp.get("single_btn"):
            modes.append("1-btn")
        elif inp.get("buttons"):
            modes.append("buttons")
        inp_str = ", ".join(modes) if modes else "Web / CLI"
        board_rows.append(
            f'<tr data-chip="{html.escape(chip)}">'
            f"<td><code>{html.escape(bid)}</code></td>"
            f"<td>{html.escape(str(p['board_name']))}</td>"
            f'<td><span class="chip-tag chip-{html.escape(chip)}">{html.escape(chip_lbl)}</span></td>'
            f"<td>{html.escape(res)}</td>"
            f"<td>{html.escape(inp_str)}</td>"
            f"<td><code>pylotos-sim app.py --board {html.escape(bid)}</code></td>"
            "</tr>"
        )

    head = render_head(
        "PylotOS Developer SDK — Adaptive UI, Zero-Copy Wireless & 30-Board Simulator",
        "Official MicroPython SDK, PEP 561 IDE type stubs, zero-copy wireless helpers, tutorials, and 30-board simulator for PylotOS (sdk.pylotos.org).",
        "./",
    )
    navbar = render_navbar("./", "home")
    footer = render_footer("./")

    return f"""{head}
<body>
{navbar}

<main>
  <section class="hero">
    <div class="hero-grid-bg"></div>
    <div class="container hero-inner">
      <div>
        <span class="eyebrow">sdk.pylotos.org &middot; PEP 561 Typed &middot; ESP-IDF v5.5.6 + MicroPython v1.29</span>
        <h1>Build Once in <span class="accent-cyan">MicroPython</span>, Run Across <span class="accent-gold">30 ESP32 Boards</span>.</h1>
        <p class="hero-subtitle">
          <strong>pylotos-sdk</strong> gives you an adaptive 8-display HMI toolkit (<code>pylotos.ui</code>), zero-copy wireless &amp; NDEF helpers (<code>pylotos.wireless</code>), complete IDE <code>.pyi</code> autocomplete for the pure-C HAL, and a pixel-accurate 30-board simulator (<code>pylotos-sim</code>).
        </p>
        <div class="hero-actions">
          <a class="btn btn-primary" href="./docs/Getting-Started.html">&#9889; SDK Quickstart &rarr;</a>
          <a class="btn btn-gold" href="./examples/index.html">&#128187; {len(EXAMPLE_CARDS)} Runnable Examples</a>
          <a class="btn btn-secondary" href="./docs/Tutorial-Wireless-C-HAL-and-Zero-Copy.html">Wireless C HAL Guide</a>
          <a class="btn btn-secondary" href="./docs/API-Reference.html">API Reference</a>
        </div>
        <div class="hero-stats">
          <span class="stat-pill"><strong>8</strong> Display Archetypes</span>
          <span class="stat-pill"><strong>8</strong> Wireless C HAL Subsystems</span>
          <span class="stat-pill"><strong>30</strong> Simulated Boards</span>
        </div>
      </div>

      <div class="hero-visual">
        <div class="mascot-stage">
          <img src="./assets/brand/pylotos-mark.svg" alt="PylotOS Winged Microchip Aviator Mascot">
        </div>
        <div class="terminal-card">
          <div class="terminal-bar">
            <span class="dot dot-red"></span>
            <span class="dot dot-gold"></span>
            <span class="dot dot-cyan"></span>
            <span>pylotos-sdk &middot; simulator</span>
          </div>
          <pre><span class="t-comment"># Install SDK + IDE stubs + 30-board simulator</span>
<span class="t-prompt">$</span> <span class="t-cmd">pip install</span> git+https://github.com/PylotOS/pylotos-sdk.git
<span class="t-prompt">$</span> <span class="t-cmd">pylotos-sim</span> examples/lora_mesh_messenger.py --board lilygo_t_deck
<span class="t-comment"># Dual-pane RGB565 LCD + Web Dashboard live at :8080</span></pre>
        </div>
      </div>
    </div>
  </section>

  <section class="section">
    <div class="container">
      <div class="section-header">
        <span class="eyebrow">SDK Pillars</span>
        <h2 class="section-title">Everything Needed for Modern Embedded Python</h2>
        <p class="section-lead">
          Deterministic C drivers handle ISRs, DMA, bus mutexes, and EU868 duty-cycle limits on Core 0 while your Python code stays concise, typed, and portable.
        </p>
      </div>
      <div class="cards-grid">
        <article class="card">
          <span class="card-badge">pylotos.ui</span>
          <h3>Adaptive 8-Display HMI</h3>
          <p>Reactive <code>State</code>, 20+ widgets, runtime <code>ThemeManager</code> (dark/light/high_contrast), priority <code>NotificationManager</code>, RLE proportional fonts, and 21 semantic icons synced with Core 0 Web UI.</p>
        </article>
        <article class="card">
          <span class="card-badge gold">pylotos.wireless</span>
          <h3>Zero-Copy Wireless C HAL</h3>
          <p>Cooperative <code>asyncio</code> reception (<code>recv_into</code>, 0 B ISR GC!) across LoRa <code>SX1262</code>/<code>CC1101</code>, ESP-NOW, NimBLE Coded PHY, Wi-Fi 6 iTWT, NFC/NDEF, RMT IR, GNSS &amp; <code>802.15.4</code>.</p>
        </article>
        <article class="card">
          <span class="card-badge">PEP 561 .pyi Stubs</span>
          <h3>Full IDE &amp; AI Agent Typing</h3>
          <p>Instant VS Code, Cursor &amp; PyCharm autocomplete for <code>hal</code>, <code>sys_ota</code>, <code>pylotos.events</code>, <code>services</code>, <code>overlays</code>, DMA I2S audio, ULP, CAN/Modbus &amp; MQTT-HA.</p>
        </article>
        <article class="card">
          <span class="card-badge gold">pylotos-sim</span>
          <h3>Browser Preview &amp; Pytest</h3>
          <p>Preview physical displays alongside the responsive Web Dashboard on your laptop, and run sub-second <code>install_sim()</code> unit tests with RF/NFC/CAN loopback queues.</p>
        </article>
      </div>
    </div>
  </section>

  <section id="examples" class="section" style="padding-top: 16px;">
    <div class="container">
      <div class="section-header">
        <span class="eyebrow">Ready-to-Run Code</span>
        <h2 class="section-title">{len(EXAMPLE_CARDS)} Official MicroPython &amp; Simulator Examples</h2>
        <p class="section-lead">
          Every example runs unmodified in <code>pylotos-sim</code> on your workstation and deploys in 1 click to <code>/apps/</code> on real ESP32 hardware.
        </p>
      </div>
      <div class="cards-grid">
        {"".join(ex_cards_html)}
      </div>
    </div>
  </section>

  <section id="simulator-boards" class="section" style="padding-top: 16px;">
    <div class="container">
      <div class="section-header">
        <span class="eyebrow">Simulator Matrix</span>
        <h2 class="section-title">All {len(BOARD_PRESETS)} Simulated Board Presets</h2>
        <p class="section-lead">
          Pass any <code>--board</code> ID below to <code>pylotos-sim</code> or <code>install_sim(board_id)</code>:
        </p>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Board ID</th>
              <th>Hardware Name</th>
              <th>SoC</th>
              <th>Simulated Display</th>
              <th>Simulated Inputs</th>
              <th>CLI Command</th>
            </tr>
          </thead>
          <tbody>
            {"".join(board_rows)}
          </tbody>
        </table>
      </div>
    </div>
  </section>
</main>

{footer}
</body>
</html>
"""


def build_examples_page() -> str:
    """Build interactive `examples/index.html` with 1-click LAN Push, App Studio handoff & copy buttons."""
    head = render_head(
        f"Runnable Examples ({len(EXAMPLE_CARDS)}) — PylotOS Developer SDK",
        f"{len(EXAMPLE_CARDS)} complete MicroPython & pylotos-sim example programs covering adaptive UI, themes, EventBus, services, policy, Asym-OTA, esp_pm, LoRa SX1262, CC1101, overlays, ESP-NOW, Wi-Fi 6 iTWT, 802.15.4, NFC/NDEF, RMT IR, GNSS, Ethernet W5500/USB-NCM failover, RS-485 DE/RE, DMX512, DMA Audio, ULP, MQTT-HA, Modbus & CAN.",
        "../",
    )
    navbar = render_navbar("../", "examples")
    footer = render_footer("../")

    blocks: list[str] = []
    for fname, title, board, desc in EXAMPLE_CARDS:
        src_path = EXAMPLES_DIR / fname
        code = src_path.read_text(encoding="utf-8")
        anchor = fname[:-3]
        cmd = f"pylotos-sim examples/{fname} --board {board} --port 8080"
        studio_url = f"https://pylotos.org/apps/?sdk_example={fname}&autorun=1"
        blocks.append(
            f"""<section id="{html.escape(anchor)}" style="margin-bottom: 36px;">
        <div class="card" style="padding: 22px;">
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
            <div>
              <span class="card-badge">{html.escape(board)}</span>
              <h2 style="margin:8px 0 4px;">{html.escape(title)} (<code>{html.escape(fname)}</code>)</h2>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
              <button class="btn btn-primary btn-sm push-btn" type="button" data-app="{html.escape(anchor)}" data-file="{html.escape(fname)}" data-code-id="code-{html.escape(anchor)}">&#9889; Push to Board</button>
              <a class="btn btn-gold btn-sm" href="{html.escape(studio_url, quote=True)}" target="_blank" rel="noopener noreferrer">Open in App Studio &rarr;</a>
              <button class="btn btn-secondary btn-sm copy-btn" type="button" data-copy-target="code-{html.escape(anchor)}">Copy</button>
              <a class="btn btn-secondary btn-sm" href="./{html.escape(fname)}" download>.py</a>
            </div>
          </div>
          <div class="push-status" id="status-{html.escape(anchor)}" style="display:none;margin:8px 0 4px;font-size:0.84rem;font-family:var(--font-mono);color:#38BDF8;"></div>
          <p style="margin:8px 0 12px;">{html.escape(desc)}</p>
          <pre style="margin-bottom:12px;"><code>{html.escape(cmd)}</code></pre>
          <pre class="code-modal-pre"><code id="code-{html.escape(anchor)}" class="language-python">{html.escape(code)}</code></pre>
        </div>
      </section>"""
        )

    return f"""{head}
<body>
{navbar}

<main class="section">
  <div class="container">
    <div class="section-header">
      <span class="eyebrow">Runnable MicroPython Examples</span>
      <h1 class="section-title">SDK Example Programs ({len(EXAMPLE_CARDS)} Complete Apps)</h1>
      <p class="section-lead">
        100% MicroPython-compatible scripts tested in CI. Push any app straight to a board on your LAN with 1 click, open it in <a href="https://pylotos.org/apps/" target="_blank" rel="noopener noreferrer">App Studio</a> (with Live LCD Mirror &amp; Fleet Logs), or preview locally in <code>pylotos-sim</code>.
      </p>
    </div>

    <section id="quick-deploy-bar" class="card" style="padding:18px 20px;margin-bottom:28px;border-color:rgba(56,189,248,0.45);">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;margin-bottom:12px;">
        <div>
          <strong style="color:var(--pylot-white);font-size:1rem;">&#9889; 1-Click Direct LAN Push (<code>:8266</code>)</strong>
          <span style="color:var(--pylot-muted);font-size:0.86rem;margin-left:8px;">Enter your board hostname or IP once, then click <strong>Push to Board</strong> on any example below.</span>
        </div>
        <span id="qd-conn-pill" class="stat-pill" style="font-size:0.78rem;">Not checked</span>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;">
        <input id="qd-host" type="text" placeholder="pylot-cardputer-adv.local or 192.168.1.x" aria-label="Target board hostname or IP" style="flex:2 1 220px;padding:9px 12px;border-radius:8px;border:1px solid var(--pylot-border);background:var(--pylot-bg);color:var(--pylot-white);font-family:var(--font-mono);font-size:0.88rem;">
        <input id="qd-key" type="password" placeholder="Optional Fleet OTA Key" aria-label="Optional Fleet OTA Key" style="flex:1 1 160px;padding:9px 12px;border-radius:8px;border:1px solid var(--pylot-border);background:var(--pylot-bg);color:var(--pylot-white);font-family:var(--font-mono);font-size:0.88rem;">
        <label style="display:inline-flex;align-items:center;gap:6px;font-size:0.86rem;color:var(--pylot-text);white-space:nowrap;">
          <input id="qd-autorun" type="checkbox" checked> Auto-run
        </label>
        <button id="qd-test-btn" class="btn btn-secondary btn-sm" type="button">Test Board</button>
      </div>
    </section>

    {"".join(blocks)}
  </div>
</main>

{footer}
<script>
(() => {{
  const HOST_KEY = 'pylotos_sdk_quick_host_v1';
  const sessionTokens = new Map();
  const hostInput = document.getElementById('qd-host');
  const keyInput = document.getElementById('qd-key');
  const autoRunChk = document.getElementById('qd-autorun');
  const connPill = document.getElementById('qd-conn-pill');
  const testBtn = document.getElementById('qd-test-btn');

  if (hostInput) {{
    try {{ hostInput.value = localStorage.getItem(HOST_KEY) || 'pylot-cardputer-adv.local'; }} catch (_e) {{ hostInput.value = 'pylot-cardputer-adv.local'; }}
    hostInput.addEventListener('change', () => {{
      try {{ localStorage.setItem(HOST_KEY, hostInput.value.trim()); }} catch (_e) {{}}
    }});
  }}

  async function sha256Hex(data) {{
    const bytes = data instanceof Uint8Array ? data : new TextEncoder().encode(String(data));
    const buf = await crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, '0')).join('');
  }}

  function normalizeHost(raw) {{
    let h = String(raw || '').trim().replace(/^https?:\\/\\//i, '').replace(/\\/.*$/, '');
    if (!h) throw new Error('Enter a board IP or .local hostname first');
    return h.includes(':') ? 'http://' + h : 'http://' + h + ':8266';
  }}

  async function lanFetch(url, init) {{
    return fetch(url, Object.assign({{ mode: 'cors', cache: 'no-store', targetAddressSpace: 'local' }}, init || {{}}));
  }}

  async function ensureToken(base, key, onStatus) {{
    if (sessionTokens.has(base)) return sessionTokens.get(base);
    if (onStatus) onStatus('Connecting to ' + base + ' ...');
    const listResp = await lanFetch(base + '/api/apps/list', {{ method: 'GET' }});
    const info = await listResp.json().catch(() => ({{}}));
    if (!listResp.ok) throw new Error(info.error || 'Board HTTP ' + listResp.status);
    const body = {{ scope: 'sdk.pylotos.org/examples' }};
    if (info.auth_mode === 'key') {{
      if (!key) throw new Error('Board requires Fleet OTA Key (enter it above or use Open in App Studio)');
      body.nonce = info.nonce || '';
      body.auth_digest = await sha256Hex(body.nonce + ':' + key + ':apps-session');
    }} else if (onStatus) {{
      onStatus('Approve LAN App Dev prompt on board once...');
    }}
    const authResp = await lanFetch(base + '/api/apps/auth', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify(body),
    }});
    const authData = await authResp.json().catch(() => ({{}}));
    if (!authResp.ok || !authData.authorized || !authData.token) {{
      throw new Error(authData.error || 'Auth failed (HTTP ' + authResp.status + ')');
    }}
    sessionTokens.set(base, authData.token);
    return authData.token;
  }}

  if (testBtn && connPill) {{
    testBtn.addEventListener('click', async () => {{
      connPill.textContent = 'Checking...';
      try {{
        const base = normalizeHost(hostInput.value);
        try {{ localStorage.setItem(HOST_KEY, hostInput.value.trim()); }} catch (_e) {{}}
        const resp = await lanFetch(base + '/api/apps/list', {{ method: 'GET' }});
        const data = await resp.json().catch(() => ({{}}));
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        connPill.textContent = 'Online (' + (data.auth_mode || 'confirm') + ')';
        connPill.style.color = '#6ee7b7';
      }} catch (err) {{
        connPill.textContent = 'Unreachable — use Open in App Studio or allow Local Network';
        connPill.style.color = '#fca5a5';
      }}
    }});
  }}

  document.querySelectorAll('.push-btn').forEach((btn) => {{
    btn.addEventListener('click', async () => {{
      const appName = btn.dataset.app;
      const codeEl = document.getElementById(btn.dataset.codeId);
      const statusEl = document.getElementById('status-' + appName);
      if (!codeEl) return;
      const setStatus = (msg, ok) => {{
        if (!statusEl) return;
        statusEl.style.display = 'block';
        statusEl.textContent = msg;
        statusEl.style.color = ok === true ? '#6ee7b7' : ok === false ? '#fca5a5' : '#38BDF8';
      }};
      const prevLabel = btn.textContent;
      btn.disabled = true;
      btn.textContent = 'Uploading...';
      try {{
        const base = normalizeHost(hostInput.value);
        try {{ localStorage.setItem(HOST_KEY, hostInput.value.trim()); }} catch (_e) {{}}
        const key = keyInput ? keyInput.value.trim() : '';
        const runFlag = !autoRunChk || autoRunChk.checked;
        let tok = await ensureToken(base, key, (m) => setStatus(m, null));
        const bytes = new TextEncoder().encode(codeEl.textContent);
        const sha = await sha256Hex(bytes);
        const qs = '?path=' + encodeURIComponent(appName + '.py') + (runFlag ? '&run=1&rollback_guard=1' : '');
        const doUpload = async (token) => lanFetch(base + '/api/apps/upload' + qs, {{
          method: 'POST',
          headers: {{
            'Content-Type': 'application/octet-stream',
            'X-Pylot-Token': token,
            'X-Pylot-SHA256': sha,
          }},
          body: bytes,
        }});
        setStatus('Uploading ' + appName + '.py (' + bytes.length + ' B)...', null);
        let resp = await doUpload(tok);
        if (resp.status === 401) {{
          sessionTokens.delete(base);
          tok = await ensureToken(base, key, (m) => setStatus(m, null));
          resp = await doUpload(tok);
        }}
        const res = await resp.json().catch(() => ({{}}));
        if (!resp.ok) throw new Error(res.error || 'Upload HTTP ' + resp.status);
        setStatus('OK: ' + appName + '.py uploaded' + (runFlag ? ' & started!' : '!'), true);
      }} catch (err) {{
        setStatus('Error: ' + (err && err.message ? err.message : String(err)) + ' — tip: try Open in App Studio', false);
      }} finally {{
        btn.disabled = false;
        btn.textContent = prevLabel;
      }}
    }});
  }});

  document.querySelectorAll('.copy-btn').forEach((btn) => {{
    btn.addEventListener('click', async () => {{
      const el = document.getElementById(btn.dataset.copyTarget);
      if (!el) return;
      try {{
        await navigator.clipboard.writeText(el.textContent);
        const prev = btn.textContent;
        btn.textContent = 'Copied!';
        setTimeout(() => {{ btn.textContent = prev; }}, 1400);
      }} catch (_e) {{}}
    }});
  }});
}})();
</script>
</body>
</html>
"""


def build_doc_page(
    slug: str,
    title: str,
    body_html: str,
    sidebar_groups: list[tuple[str, list[SidebarItem]]],
) -> str:
    """Wrap rendered Markdown documentation inside the searchable PylotOS docs shell."""
    sidebar_parts: list[str] = [
        '<input class="docs-search" id="docs-filter" type="search" placeholder="Filter SDK guides..." aria-label="Filter SDK documentation pages">'
    ]
    for group_title, items in sidebar_groups:
        sidebar_parts.append(f'<div class="sidebar-group">{html.escape(group_title)}</div>')
        sidebar_parts.append('<ul class="sidebar-list">')
        for item in items:
            cls = ' class="active"' if item.slug == slug else ""
            ext = ' target="_blank" rel="noopener noreferrer"' if item.external else ""
            sidebar_parts.append(
                f'<li><a href="{html.escape(item.href, quote=True)}"{cls}{ext}>'
                f"{html.escape(item.label)}</a></li>"
            )
        sidebar_parts.append("</ul>")

    head = render_head(
        f"{title} — PylotOS SDK Docs",
        f"PylotOS Developer SDK documentation: {title} (sdk.pylotos.org).",
        "../",
    )
    navbar = render_navbar("../", "docs")
    footer = render_footer("../")

    total_guides = sum(len(items) for _, items in sidebar_groups)
    return f"""{head}
<body>
{navbar}

<div class="docs-shell">
  <aside class="docs-sidebar" id="docs-sidebar" aria-label="SDK Documentation Navigation">
    <button type="button" class="docs-nav-toggle" id="docs-nav-toggle" aria-expanded="false" aria-controls="docs-sidebar-body">
      <span>&#9776; SDK Guides ({total_guides})</span>
      <span class="docs-nav-chevron" aria-hidden="true">&#9662;</span>
    </button>
    <div class="docs-sidebar-body" id="docs-sidebar-body">
      {"".join(sidebar_parts)}
    </div>
  </aside>
  <article class="doc-article">
    {body_html}
  </article>
</div>

{footer}

<script>
(() => {{
  const aside = document.getElementById('docs-sidebar');
  const toggle = document.getElementById('docs-nav-toggle');
  if (aside && toggle) {{
    toggle.addEventListener('click', () => {{
      const open = aside.classList.toggle('open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    }});
  }}
  const input = document.getElementById('docs-filter');
  if (!input) return;
  const links = document.querySelectorAll('.sidebar-list li');
  input.addEventListener('input', () => {{
    const q = input.value.trim().toLowerCase();
    links.forEach((li) => {{
      li.style.display = li.textContent.toLowerCase().includes(q) ? '' : 'none';
    }});
  }});
}})();
</script>
</body>
</html>
"""


def extract_markdown_title(md_text: str, fallback: str) -> str:
    """Extract the first H1 heading from Markdown text."""
    for line in md_text.splitlines():
        match = re.match(r"^#\s+(.*)$", line.strip())
        if match:
            return re.sub(r"[`*_]", "", match.group(1)).strip()
    return fallback.replace("-", " ")


def build_docs_site(output_dir: Path, cname: str | None = None) -> dict[str, int]:
    """Build the complete `sdk.pylotos.org` static website into `output_dir`."""
    if output_dir.exists():
        shutil.rmtree(output_dir)

    docs_out = output_dir / "docs"
    ex_out = output_dir / "examples"
    brand_out = output_dir / "assets" / "brand"
    docs_out.mkdir(parents=True, exist_ok=True)
    ex_out.mkdir(parents=True, exist_ok=True)
    brand_out.mkdir(parents=True, exist_ok=True)

    for asset_name in (
        "pylotos-mark.svg",
        "pylotos-lockup-dark.svg",
        "social-preview-1280x640.png",
        "icon-192.png",
        "icon-512.png",
    ):
        src = BRAND_DIR / asset_name
        if src.is_file():
            shutil.copy2(src, brand_out / asset_name)

    for root_icon in ("favicon.svg", "favicon.ico", "apple-touch-icon.png"):
        src = BRAND_DIR / root_icon
        if src.is_file():
            shutil.copy2(src, output_dir / root_icon)

    shutil.copy2(WEBSITE_DIR / "style.css", output_dir / "style.css")
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")

    # Emit custom domain `CNAME` (`sdk.pylotos.org` by default from `website/CNAME`)
    cname_val = cname
    if cname_val is None and (WEBSITE_DIR / "CNAME").is_file():
        cname_val = (WEBSITE_DIR / "CNAME").read_text(encoding="utf-8").strip()
    if cname_val:
        (output_dir / "CNAME").write_text(cname_val.strip() + "\n", encoding="utf-8")

    manifest = {
        "name": "PylotOS Developer SDK",
        "short_name": "PylotOS SDK",
        "description": "Official MicroPython UI, Wireless & Simulator SDK for PylotOS",
        "theme_color": "#0B1120",
        "background_color": "#0B1120",
        "display": "standalone",
        "icons": [
            {"src": "./assets/brand/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "./assets/brand/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (output_dir / "site.webmanifest").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    (output_dir / "index.html").write_text(build_landing_page(), encoding="utf-8")
    (ex_out / "index.html").write_text(build_examples_page(), encoding="utf-8")

    example_count = 0
    for py_path in sorted(EXAMPLES_DIR.glob("*.py")):
        shutil.copy2(py_path, ex_out / py_path.name)
        example_count += 1

    catalog_items = [
        {"file": fname, "app": fname[:-3], "title": title, "board": board, "description": desc}
        for fname, title, board, desc in EXAMPLE_CARDS
    ]
    (ex_out / "catalog.json").write_text(
        json.dumps({"examples": catalog_items}, indent=2) + "\n", encoding="utf-8"
    )

    md_files = sorted(p for p in DOCS_DIR.glob("*.md") if not p.name.startswith("_"))
    known_slugs = {p.stem for p in md_files}
    sidebar_groups = parse_sidebar(DOCS_DIR / "_Sidebar.md", known_slugs)

    doc_count = 0
    for md_path in md_files:
        raw_md = md_path.read_text(encoding="utf-8")
        title = extract_markdown_title(raw_md, md_path.stem)
        body_html = markdown_to_html(raw_md, known_slugs)
        page_html = build_doc_page(md_path.stem, title, body_html, sidebar_groups)
        (docs_out / f"{md_path.stem}.html").write_text(page_html, encoding="utf-8")
        doc_count += 1

    (docs_out / "index.html").write_text(
        '<!doctype html><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=./Home.html">'
        '<link rel="canonical" href="./Home.html">',
        encoding="utf-8",
    )

    return {"docs": doc_count, "examples": example_count, "boards": len(BOARD_PRESETS)}


def main() -> int:
    """CLI entrypoint for building `sdk.pylotos.org`."""
    parser = argparse.ArgumentParser(description="Build the PylotOS SDK static docs site.")
    parser.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "_site",
        help="Destination directory for static HTML/CSS/assets (default: _site).",
    )
    parser.add_argument(
        "--cname",
        type=str,
        default=None,
        help="Optional custom CNAME override (defaults to website/CNAME = sdk.pylotos.org).",
    )
    args = parser.parse_args()
    summary = build_docs_site(args.out.resolve(), cname=args.cname)
    print(
        f"Built sdk.pylotos.org site in {args.out}: "
        f"{summary['docs']} docs, {summary['examples']} runnable examples, "
        f"{summary['boards']} board presets."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
