# Runnable Examples Gallery (`examples/`)

All **8 official SDK example programs** are 100% MicroPython-compatible, tested in CI across `pylotos-sim`, and ready to copy directly onto any PylotOS board under `/apps/`.

---

## 1. Smart Thermostat (`examples/smart_thermostat.py`)
- **Focus:** Reactive `ui.State`, `Grid`, `Metric`, `Gauge`, `Sparkline`, `Switch`, `Slider`, `Select`, `TextField`, `@app.every(2000)`.
- **Try it:**
  ```bash
  pylotos-sim examples/smart_thermostat.py --board m5stack_dial --port 8080
  ```
- **Source:** [`examples/smart_thermostat.py`](../examples/smart_thermostat.py)

---

## 2. HMI Themes, Alerts, RLE Fonts & Icons (`examples/hmi_themes_and_alerts.py`)
- **Focus:** Live `ThemeManager` (`dark`, `light`, `high_contrast`), priority-preempting `NotificationManager` (`info`/`ok`/`warn`/`err`), proportional RLE font presets (`sm`/`md`/`lg`/`xl`), and 20 semantic `16×16`/`24×24` icons inside `CanvasBox`.
- **Try it:**
  ```bash
  pylotos-sim examples/hmi_themes_and_alerts.py --board m5stack_core2 --port 8080
  ```
- **Source:** [`examples/hmi_themes_and_alerts.py`](../examples/hmi_themes_and_alerts.py)

---

## 3. OS EventBus, Services & Asymmetric OTA Monitor (`examples/pubsub_service_monitor.py`)
- **Focus:** Subscribing and publishing on `pylotos.events`, inspecting `pylotos.services`, checking `sys_ota.status()` (`asym-v1`), and monitoring live heap headroom (`hal.mem_info()`).
- **Try it:**
  ```bash
  pylotos-sim examples/pubsub_service_monitor.py --board m5stack_cardputer_adv --port 8080
  ```
- **Source:** [`examples/pubsub_service_monitor.py`](../examples/pubsub_service_monitor.py)

---

## 4. LoRa SX1262 Zero-Copy Mesh Messenger (`examples/lora_mesh_messenger.py`)
- **Focus:** `hal.rf` (`SX1262` onboard or `ext_cap` Cap LoRa-1262 `attach`), `EU868` 1% duty-cycle budget (`hal.rf.duty_info()`), `pack_frame`/`unpack_frame` replay-protected MIC framing, and zero-copy `hal.rf.recv_into()`.
- **Try it:**
  ```bash
  pylotos-sim examples/lora_mesh_messenger.py --board lilygo_t_deck --port 8080
  ```
- **Source:** [`examples/lora_mesh_messenger.py`](../examples/lora_mesh_messenger.py)

---

## 5. ESP-NOW Zero-Copy Swarm Radar (`examples/espnow_swarm_radar.py`)
- **Focus:** Connectionless 2.4 GHz `hal.espnow` broadcast/unicast telemetry, zero-copy `recv_into(buf, meta)`, binary struct payloads, and live link-RSSI `Sparkline`.
- **Try it:**
  ```bash
  pylotos-sim examples/espnow_swarm_radar.py --board m5stack_nanoc6 --port 8080
  ```
- **Source:** [`examples/espnow_swarm_radar.py`](../examples/espnow_swarm_radar.py)

---

## 6. NFC / RFID Badge & NDEF Scanner (`examples/nfc_badge_scanner.py`)
- **Focus:** Round `240×240` **M5Stack Dial** (`WS1850S @ 0x28`) & Grove RFID2 / PN532 ISO14443A UID polling (`poll_tag_into`), block 4 read, pure-Python NDEF URI/Text decoding (`decode_ndef_record`), and interactive simulated card tap.
- **Try it:**
  ```bash
  pylotos-sim examples/nfc_badge_scanner.py --board m5stack_dial --port 8080
  ```
- **Source:** [`examples/nfc_badge_scanner.py`](../examples/nfc_badge_scanner.py)

---

## 7. Hardware RMT v2 IR Universal Remote & GNSS Companion (`examples/ir_universal_remote.py`)
- **Focus:** `38 kHz` hardware-carrier NEC IR transmit (`hal.ir.tx_nec`) + streaming C NMEA/UBX fixed-point `lat_e7`/`lon_e7` GNSS viewer (`hal.gnss.poll()`).
- **Try it:**
  ```bash
  pylotos-sim examples/ir_universal_remote.py --board m5stack_cardputer_adv --port 8080
  ```
- **Source:** [`examples/ir_universal_remote.py`](../examples/ir_universal_remote.py)

---

## 8. Core 0 DMA Audio Synth, ULP & CAN Bus (`examples/audio_synth_and_industrial.py`)
- **Focus:** Core 0 I2S 16-bit PCM sine synthesizer (`hal.audio_open`/`audio_write`), ULP shared RTC registers (`hal.ulp_write_shared`/`ulp_read_shared`), and CAN 2.0B / TWAI loopback (`hal.can_send`/`can_recv_into`).
- **Try it:**
  ```bash
  pylotos-sim examples/audio_synth_and_industrial.py --board m5stack_cores3 --port 8080
  ```
- **Source:** [`examples/audio_synth_and_industrial.py`](../examples/audio_synth_and_industrial.py)
