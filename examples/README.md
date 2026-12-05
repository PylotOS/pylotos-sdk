# PylotOS SDK Runnable Examples (`examples/` — 18 Complete Apps)

Every script in this folder is **100% MicroPython-compatible** and runs unmodified on:
1. **Your PC in a browser** via the 30-board pixel-accurate `pylotos-sim` simulator (`pip install -e .`).
2. **All 30 physical ESP32 / ESP32-S3 / ESP32-C3 / ESP32-C6 boards** under `/apps/<name>.py` (or `/apps/services/` for background daemons).

| Example Script | Key Subsystems Demonstrated | Recommended `--board` |
| :--- | :--- | :--- |
| [`smart_thermostat.py`](smart_thermostat.py) | Reactive `ui.State`, `Metric`, `Gauge`, `Sparkline`, `Slider`, `@app.every` | `m5stack_dial` |
| [`hmi_themes_and_alerts.py`](hmi_themes_and_alerts.py) | `ThemeManager` (`dark`/`light`/`high_contrast`), `NotificationManager`, RLE fonts & 21 icons | `m5stack_core2` |
| [`pubsub_service_monitor.py`](pubsub_service_monitor.py) | Typed OS `EventBus`, declarative `pylotos.services`, Asymmetric OTA & heap monitor | `m5stack_cardputer_adv` |
| [`background_env_service.py`](background_env_service.py) | Dual-mode `/apps/services/` `SERVICE_MANIFEST` daemon + live dashboard | `m5stack_atoms3` |
| [`app_config_and_policy_demo.py`](app_config_and_policy_demo.py) | 3-layer per-device `app_config`, `policy` (`ALLOW`/`ASK`/`DENY`) & VFS `app_store` quota | `m5stack_core2` |
| [`ota_and_coredump_diagnostics.py`](ota_and_coredump_diagnostics.py) | Asymmetric Recovery-OTA (`asym-v1`), `confirm_boot()` & `0x13000` ELF CoreDump | `m5stack_cardputer_adv` |
| [`power_sleep_and_ulp_monitor.py`](power_sleep_and_ulp_monitor.py) | `esp_pm` DFS + Tickless Light Sleep, backlight dimming & ULP shared RTC RAM | `m5stack_stickc_plus2` |
| [`lora_mesh_messenger.py`](lora_mesh_messenger.py) | `hal.rf` `SX1262` LoRa, `EU868` 1% duty-cycle & replay-protected MIC framing | `lilygo_t_deck` |
| [`subghz_cc1101_and_overlays.py`](subghz_cc1101_and_overlays.py) | Declarative `overlays` (`cardputer_adv_cap_lora1262`) & `CC1101` Sub-GHz | `lilygo_t_embed` |
| [`espnow_swarm_radar.py`](espnow_swarm_radar.py) | `hal.espnow` P2P zero-copy swarm telemetry & live RSSI `Sparkline` | `m5stack_nanoc6` |
| [`c6_wifi6_twt_and_802154.py`](c6_wifi6_twt_and_802154.py) | ESP32-C6 Wi-Fi 6 `iTWT`, NimBLE 5.3 Coded PHY & raw `IEEE 802.15.4` | `waveshare_esp32c6_lcd_147` |
| [`nfc_badge_scanner.py`](nfc_badge_scanner.py) | `hal.nfc` (`WS1850S`/`PN532`) UID scan + block 4 NDEF URI/Text decoder | `m5stack_dial` |
| [`ir_universal_remote.py`](ir_universal_remote.py) | Hardware ESP-IDF RMT v2 `38 kHz` NEC remote + fixed-point `hal.gnss` viewer | `m5stack_cardputer_adv` |
| [`audio_synth_and_industrial.py`](audio_synth_and_industrial.py) | Core 0 DMA I2S PCM sine synthesizer, ULP RTC registers & CAN/TWAI loopback | `m5stack_cores3` |
| [`mqtt_home_assistant_dashboard.py`](mqtt_home_assistant_dashboard.py) | Zero-dep async MQTT 3.1.1 + Home Assistant Auto-Discovery (`pylotos.mqtt_ha`) | `m5stack_dial` |
| [`modbus_plc_and_can_gateway.py`](modbus_plc_and_can_gateway.py) | Industrial Modbus RTU (`CRC-16`) & CAN 2.0B / TWAI fieldbus gateway | `m5stack_core2` |
| [`ethernet_failover_and_usb_ncm.py`](ethernet_failover_and_usb_ncm.py) | `hal.net` `W5500` Ethernet, ESP32-S3 USB-NCM, failover & Bridge filter | `m5stack_cores3` |
| [`rs485_modbus_and_dmx512.py`](rs485_modbus_and_dmx512.py) | Hardware DE/RE `hal.rs485` Modbus RTU, DMX512 break & filtered `hal.can` OBD-II | `m5stack_core2` |

Full tutorials and API docs: **[sdk.pylotos.org](https://sdk.pylotos.org/)**.
