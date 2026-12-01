<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="website/assets/brand/readme-banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="website/assets/brand/readme-banner-light.svg">
    <img alt="PylotOS Developer SDK — Adaptive UI, Zero-Copy Wireless & 30-Board Simulator" src="website/assets/brand/readme-banner-dark.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/PylotOS/pylotos-sdk/actions/workflows/ci.yml"><img src="https://github.com/PylotOS/pylotos-sdk/actions/workflows/ci.yml/badge.svg" alt="SDK CI"></a>
  <a href="https://github.com/PylotOS/pylotos-sdk/actions/workflows/pages.yml"><img src="https://github.com/PylotOS/pylotos-sdk/actions/workflows/pages.yml/badge.svg" alt="Docs Pages"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://sdk.pylotos.org/"><img src="https://img.shields.io/badge/SDK_Docs-sdk.pylotos.org-38BDF8.svg" alt="SDK Docs"></a>
  <a href="https://pylotos.org/"><img src="https://img.shields.io/badge/OS_Website-pylotos.org-F59E0B.svg" alt="PylotOS"></a>
</p>

# PylotOS Developer SDK (`pylotos-sdk` · [sdk.pylotos.org](https://sdk.pylotos.org/))

Official MicroPython application toolkit (`pylotos.ui`, `pylotos.wireless`), complete PEP 561 IDE `.pyi` type stubs (`hal`, `sys_ota`, `sys_web`, `pylotos.*`), 30-board pixel-accurate async simulator (`pylotos-sim`), and runnable example suite for **[PylotOS](https://github.com/PylotOS/pylotos)**.

---

## Highlights

- **Adaptive HMI (`pylotos.ui`):** Write your UI **once** across **8 display archetypes** (`0×0` Headless, `72×40` & `128×64` 1-bit OLED, `128×128` Square, `135×240` Portrait, **`240×240` Round GC9A01**, `240×135`..`320×240` TFT) and **6 input modes** (1-Button, 2–3 Buttons, Rotary Encoder, QWERTY + Trackball, Touchscreen, and Core 0 `:80/:443` Web Dashboard). Includes runtime `ThemeManager` (`dark`, `light`, `high_contrast`), priority `NotificationManager`, RLE proportional fonts (`475 B`), and 20 semantic `16×16`/`24×24` icons (`640 B`).
- **Zero-Copy Wireless SDK (`pylotos.wireless` + `hal.*`):** Cooperative `asyncio` reception (`recv_rf_into`, `recv_espnow_into`, `poll_nfc_into`), pure-Python NDEF URI/Text decoder (`decode_ndef_record`), and replay-protected authenticated framing (`pack_frame` / `unpack_frame`) over PylotOS's pure-C Wireless HAL (`hal.net`, `hal.ble`, `hal.espnow`, `hal.rf` SX1262/CC1101 + `EU868` 1% duty-cycle, `hal.nfc`, `hal.ir` RMT v2, `hal.gnss`, `hal.ieee802154`).
- **Complete IDE Autocomplete (`.pyi`):** Full Pylance / Pyright / PyCharm IntelliSense for C HAL core, wireless, Core 0 DMA full-duplex I2S audio, ULP-RISC-V / LP-Core, CAN/TWAI, Modbus, MQTT + Home Assistant discovery, Asymmetric Recovery-OTA (`sys_ota`), OS `EventBus`, `services`, `overlays`, `policy`, and `app_store`.
- **30-Board Async Simulator & `pytest` Loopback (`pylotos-sim`):** Dual-pane live browser preview (zoomed RGB565/1-bit hardware canvas + `ui_renderer.js` Web Dashboard) and headless `install_sim(board_id)` test harness with wireless/NFC/CAN/audio loopback queues.

---

## Install & Quick Start

```bash
pip install git+https://github.com/PylotOS/pylotos-sdk.git

# Clone locally to try all 8 runnable example apps in your browser:
git clone https://github.com/PylotOS/pylotos-sdk.git
cd pylotos-sdk
pip install -e .

pylotos-sim examples/smart_thermostat.py --board m5stack_dial --port 8080
pylotos-sim examples/lora_mesh_messenger.py --board lilygo_t_deck --port 8080
pylotos-sim examples/nfc_badge_scanner.py --board m5stack_dial --port 8080
```

---

## Documentation & Tutorials ([sdk.pylotos.org](https://sdk.pylotos.org/))

All **16 guides** and **16 runnable example programs** are version-controlled under [`docs/`](docs/) and [`examples/`](examples/), and published automatically to **[sdk.pylotos.org](https://sdk.pylotos.org/)**:

- **[SDK Overview & Architecture](docs/Home.md)** · **[Getting Started & IDE Setup](docs/Getting-Started.md)**
- **UI, Simulator & OS Runtime:**
  - [Adaptive UI, Themes, RLE Fonts & Icons (`pylotos.ui`)](docs/Tutorial-UI-HMI-Themes-and-Fonts.md)
  - [30-Board Simulator & Pytest Loopback Harness (`pylotos-sim`)](docs/Tutorial-Simulator-and-Testing.md)
  - [OS EventBus, Background Services & Signed App Store](docs/Tutorial-Events-Services-and-App-Store.md)
- **OTA, Security, AI & Power:**
  - [Asymmetric Recovery-OTA (`asym-v1`), SD Recovery & BLE DFU](docs/Tutorial-Asymmetric-OTA-SD-and-BLE-DFU.md)
  - [Security Hardening, Runtime `policy` Gate & Crash CoreDump](docs/Tutorial-Security-Policy-and-CoreDump.md)
  - [LAN AI MCP Bridge (15 Tools) & Autonomous Agent Skills](docs/Tutorial-LAN-AI-MCP-Bridge-and-Skills.md)
  - [Power Management (`esp_pm`), ULP Coprocessors & Onboarding](docs/Tutorial-Power-Management-ULP-and-Onboarding.md)
- **Wireless C HAL, Audio, USB & Industrial:**
  - [Wireless C HAL Core & Zero-Copy `asyncio` Architecture](docs/Tutorial-Wireless-C-HAL-and-Zero-Copy.md)
  - [LoRa (`SX1262`), `CC1101`, Overlays & `EU868` Duty-Cycle](docs/Tutorial-LoRa-SubGHz-and-ISM-Duty-Cycle.md)
  - [Wi-Fi 6 `iTWT`, NimBLE Coded PHY, ESP-NOW & `IEEE 802.15.4`](docs/Tutorial-WiFi6-BLE-ESPNOW-and-802154.md)
  - [13.56 MHz NFC/NDEF, Hardware RMT v2 IR & Streaming GNSS](docs/Tutorial-NFC-IR-and-GNSS.md)
  - [Core 0 Full-Duplex DMA I2S Audio, USB OTG & Edge AI](docs/Tutorial-Audio-USB-OTG-and-Edge-AI.md)
  - [Smart Home (`MQTT + Home Assistant`), Modbus RTU/TCP & CAN](docs/Tutorial-Smart-Home-MQTT-and-Industrial-Buses.md)
- **[Runnable Examples Gallery (16 Apps)](docs/Examples-Gallery.md)** · **[Complete SDK & C HAL API Reference](docs/API-Reference.md)**

---

## Local Verification & Static Site Build

```bash
ruff check src tests examples tools
pytest -v
python3 tools/build_docs_site.py --out _site
```

## Firmware Integration

`PylotOS/pylotos` includes this repository as a git submodule (`libs/pylotos-sdk`) and freezes **only** `src/pylotos/ui/` and `src/pylotos/wireless.py` into ESP32 ROM (`0 bytes` of microcontroller flash used by `pylotos-sim`, `.pyi` stubs, examples, or `sdk.pylotos.org` documentation).
