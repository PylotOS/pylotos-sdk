# PylotOS SDK Runnable Examples (`examples/`)

Every script in this folder is **100% MicroPython-compatible** and runs unmodified on:
1. **Your PC in a browser** via the 30-board pixel-accurate `pylotos-sim` simulator (`pip install -e .`).
2. **All 30 physical ESP32 / ESP32-S3 / ESP32-C3 / ESP32-C6 boards** under `/apps/<name>.py` (deployable via the browser App Studio at `pylotos.org/apps/`, the LAN `:8266` API, or the AI `deploy_app` MCP tool).

## Example Catalog

| Example Script | Key Subsystems Demonstrated | Recommended `--board` Preset |
| :--- | :--- | :--- |
| [`smart_thermostat.py`](smart_thermostat.py) | Reactive `ui.State`, `Metric`, `Gauge`, `Sparkline`, `Slider`, `@app.every` across 8 display archetypes & 6 inputs | `m5stack_dial` / `m5stack_cardputer_adv` |
| [`hmi_themes_and_alerts.py`](hmi_themes_and_alerts.py) | `ThemeManager` (`dark`, `light`, `high_contrast`), priority `NotificationManager`, RLE fonts (`sm`..`xl`), 20 semantic icons | `m5stack_core2` |
| [`pubsub_service_monitor.py`](pubsub_service_monitor.py) | Typed OS `EventBus` (`pylotos.events`), declarative `pylotos.services`, Asymmetric OTA `sys_ota.status()`, heap monitor | `m5stack_cardputer_adv` |
| [`lora_mesh_messenger.py`](lora_mesh_messenger.py) | `hal.rf` (`SX1262` + Cap LoRa `attach`), `EU868` 1% duty-cycle (`duty_info()`), `pack_frame`/`unpack_frame`, zero-copy `recv_into` | `heltec_wifi_lora_32_v3` / `lilygo_t_deck` |
| [`espnow_swarm_radar.py`](espnow_swarm_radar.py) | `hal.espnow` P2P broadcast/unicast, zero-copy `recv_into`, authenticated framing, live RSSI `Sparkline` | `m5stack_nanoc6` / `m5stack_atoms3` |
| [`nfc_badge_scanner.py`](nfc_badge_scanner.py) | `hal.nfc` (`WS1850S` / `PN532` / `MFRC522`), `poll_tag_into`, block 4 NDEF URI/Text decoder (`decode_ndef_record`) | `m5stack_dial` |
| [`ir_universal_remote.py`](ir_universal_remote.py) | `hal.ir` ESP-IDF RMT v2 `38 kHz` NEC remote (`tx_nec`) + `hal.gnss` fixed-point `lat_e7`/`lon_e7` satellite fix | `m5stack_cardputer_adv` |
| [`audio_synth_and_industrial.py`](audio_synth_and_industrial.py) | Core 0 DMA I2S `hal.audio_open`/`audio_write`, ULP shared RAM (`hal.ulp_*`), and CAN/TWAI (`hal.can_*`) | `m5stack_cores3` |

## Quick Launch in `pylotos-sim`

```bash
pip install -e .
pylotos-sim examples/lora_mesh_messenger.py --board lilygo_t_deck --port 8080
```

Full step-by-step tutorials and API documentation are hosted at **[sdk.pylotos.org](https://sdk.pylotos.org/)**.
