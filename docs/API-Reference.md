# Complete SDK & C HAL API Reference

Quick-lookup reference for every module shipped in `pylotos-sdk` and exposed by the PylotOS C HAL (`ESP-IDF v5.5.6 + MicroPython v1.29.0`).

---

## 1. `pylotos.ui` — Adaptive UI, Themes, Fonts & Notifications

| Symbol | Signature / Usage |
| :--- | :--- |
| `ui.State(**initial)` | Reactive key-value store; `st.bind("key")` creates a two-way `Binding`. |
| `ui.App(title, screens, state=None, poll_ms=25)` | Main application shell (`await app.run_async(cv)`, `@app.every(ms)`, `app.notify(...)`, `app.toast(...)`, `app.confirm(...)`, `app.set_screen(...)`). |
| **Layout Containers** | `Screen(title, children, icon="")`, `Grid(children, cols=2, gap=4)`, `Card(title, children)`, `Row(children)`, `Col(children)`, `Divider()`. |
| **Data Widgets** | `Metric(label, value, unit="", accent="cyan")`, `Gauge(label, value, min, max, unit="")`, `Sparkline(label, values, unit="")`, `ProgressBar(label, value, max=100)`, `StatusBadge(label, value, tone="ok")`, `KeyValue(key, value)`, `ListView(items)`, `CanvasBox(height=48, draw=fn, label="")`. |
| **Interactive Controls** | `Button(label, on_click, shortcut="")`, `Switch(label, binding)`, `Slider(label, binding, min, max, step=1, unit="")`, `Select(label, binding, options, on_change=None)`, `TextField(label, binding, password=False)`, `NumberField(label, binding, min, max, step=1)`. |
| `ui.theme_manager` | `set_theme("dark" \| "light" \| "high_contrast")`, `palette_for(mono=False)`, `web_tokens()`, `subscribe(fn)`. |
| `ui.NotificationManager` | `push(msg, level="info", duration_ms=2500, icon=None, title="")`, `active()`, `history()`, `mark_read()` / `mark_all_read()`, `dismiss(nid=None)`, `unread_count`. |
| `ui.fonts` | `draw_text(cv, text, x, y, col=None, font="sm"\|"md"\|"lg"\|"xl", max_width=0)`, `measure_text(text, font="sm")`, `encode_rle_bitmap(rows, width)`, `register_font(name, height, glyphs, gap=1)`. |
| `ui.icons` | `draw_icon(cv, name, x, y, col=None, size=16)` — 21 built-in icons (`home`, `wifi`, `ble`, `battery`, `bolt`, `cpu`, `temp`, `settings`, `apps`, `terminal`, `shield`, `bell`, `cloud`, `sd`, `play`, `check`, `warn`, `error`, `chart`, `info`, `lock`). |

---

## 2. `pylotos.wireless` — Async Zero-Copy, NDEF & Crypto Framing

| Function | Signature & Behavior |
| :--- | :--- |
| `recv_rf_into` | `await recv_rf_into(buf, meta=None, poll_ms=10, timeout_ms=0) -> int` — Zero-copy `hal.rf` packet await. |
| `recv_espnow_into` | `await recv_espnow_into(buf, meta=None, poll_ms=10, timeout_ms=0) -> int` — Zero-copy `hal.espnow` packet await. |
| `poll_nfc_into` | `await poll_nfc_into(uid_buf, poll_ms=50, timeout_ms=0) -> int` — Cooperative ISO14443A UID scan. |
| `decode_ndef_record` | `decode_ndef_record(raw: bytes \| bytearray) -> dict` — Decodes NDEF Short-Record URI (`U`) and Text (`T`) payloads. |
| `pack_frame` | `pack_frame(key: bytes, seq: int, payload: bytes) -> bytes` — Prepends `u32` sequence and appends 64-bit SHA-256 keyed MIC tag. |
| `unpack_frame` | `unpack_frame(key: bytes, frame: bytes \| memoryview, min_seq: int = 0) -> tuple[int, bytes]` — Verifies MIC & monotonic replay window. |

---

## 3. `hal` — Pure-C Hardware Abstraction Layer

### Core Board, Display, Power, Storage & Diagnostics
- **Discovery & Memory:** `board_info()`, `has_cap(name)`, `describe()`, `mem_info()`, `bus_info()`, `buf_hash(buf)`.
- **Display & Input:** `display_info()`, `display_blit(buf, x, y, w, h)`, `display_fill(rgb565)`, `display_backlight(pct)`, `display_sleep(enable)`, `input_info()`, `input_poll()`, `boot_btn_pressed()`.
- **Power & `esp_pm`:** `power_status()`, `power_off()`, `vibrate(pct, duration_ms)`, `pm_configure(max_mhz, min_mhz, light_sleep)`, `pm_locks(dump=False)`, `light_sleep(ms)`, `deep_sleep(ms)`, `beep(freq_hz, duration_ms, volume_pct)`.
- **Shared I2C, SD, mDNS & Core Dump:** `i2c_init(...)`, `i2c_scan(port)`, `i2c_recover(port)`, `sd_init()`, `sd_info()`, `mdns_start(hostname, ...)`, `coredump_info()`, `coredump_read(offset, length)`, `coredump_erase()`.

### Phase 4 Wireless & Wired C HAL Submodules (`hal.<subsys>`)
- **`hal.net` (`HAL_OWNER_OS`):** `coex(prefer)`, `twt(enable, wake_interval_ms=1000, min_wake_ms=10)`, `status()`, `attach_eth(driver, *, port=None, spi_host=1, cs=-1, irq=-1, rst=-1, mdc=23, mdio=18, phy_addr=1, dhcp=True)`, `detach_eth()`, `attach_usb_ncm()`, `set_priority(iface, priority)`, `set_bridge_ifaces(ifaces)`, `set_static_ip(iface, ipv4, netmask, gateway)`, `interfaces()`, `active_route()`.
- **`hal.ble`:** `coded_phy(enable, s8_long_range=True)`, `status()`.
- **`hal.espnow`:** `open()`, `close()`, `add_peer(mac, channel=0, lmk=None)`, `del_peer(mac)`, `send(mac, data)`, `recv_into(buf, meta=None)`, `stats()`, `stream()`.
- **`hal.rf` (`SX1262`, `CC1101`):** `open()`, `attach(driver, *, port=None, ...)`, `detach()`, `set_region(region)`, `duty_info()`, `set_freq(freq_hz)`, `set_power(dbm)`, `set_param(key, val)`, `get_param(key)`, `send(payload, timeout_ms=2000)`, `start_rx(window_ms=0)`, `recv_into(buf, meta=None)`, `sleep(warm_start=True)`, `wakeup()`, `stats()`, `stream()`.
- **`hal.nfc` (`WS1850S`, `MFRC522`, `PN532`):** `open()`, `attach(driver, *, port=None, addr=0x28, ...)`, `detach()`, `poll_tag_into(uid_buf)`, `read_block(block, buf)`, `write_block(block, data)`, `sleep()`.
- **`hal.ir` (ESP-IDF RMT v2):** `open(tx_gpio=-1, rx_gpio=-1, carrier_hz=38000)`, `close()`, `tx_nec(addr, cmd)`, `tx_pulses(pulses_u16, carrier_hz=38000)`, `rx_into(buf)`, `stream()`.
- **`hal.gnss` (NMEA-0183 / UBX-NAV-PVT):** `open(uart_port=1, rx_gpio=-1, tx_gpio=-1, baudrate=9600)`, `close()`, `poll()`, `stream()`.
- **`hal.ieee802154` (ESP32-C6):** `open(channel, pan_id=0x1234, short_addr=0x0001)`, `close()`, `send(frame)`, `recv_into(buf, meta=None)`, `stream()`.
- **`hal.can` (`HAL_OWNER_APP`, TWAI + SPI `MCP2515`/`MCP2518FD`):** `open/attach(driver="twai", *, tx=-1, rx=-1, bitrate=500000, listen_only=False, port=None, spi_host=-1, cs=-1, irq=-1)`, `detach/close()`, `set_filter(accept_id, accept_mask)`, `send(arb_id, data, extended=False, rtr=False, fd=False)`, `recv_into(buf, timeout_ms=0)`, `recover()`, `stats()`.
- **`hal.rs485` (`HAL_OWNER_APP`, Hardware DE/RE + DMX512):** `open/attach(*, uart=1, tx=-1, rx=-1, de=-1, baudrate=9600, parity=0, stop_bits=1, turnaround=0, port=None)`, `detach/close()`, `write(data, timeout_ms=50)`, `read_into(buf, timeout_ms=20)`, `tx_break(break_us=92, mab_us=12)`, `stats()`.
- **`pylotos.wired` Helpers:** `await recv_can_into(buf, poll_ms=5, timeout_ms=0)`, `await read_rs485_into(buf, poll_ms=5, timeout_ms=0)`, `pack_dmx512_frame(channels, start_code=0x00)`, `decode_obd2_pid(data)`, `format_can_frame(arb_id, data, extended=False)`.
- **Lifecycle Cleanup:** `hal.wireless_reset_app_handles() -> int`, `hal.wired_reset_app_handles() -> int`.

### Phase 4 Audio, ULP, USB & Legacy CAN Helpers
- **Audio:** `audio_open(sample_rate=16000, channels=2, enable_rx=False, volume_pct=80)`, `audio_write(pcm, timeout_ms=20)`, `audio_read_into(buf, timeout_ms=20)`, `audio_set_volume(pct)`, `audio_close()`, `audio_info()`.
- **ULP:** `ulp_info()`, `ulp_load(binary)`, `ulp_run(period_us=1000000, wake_deep_sleep=True)`, `ulp_stop()`, `ulp_write_shared(idx, val)`, `ulp_read_shared(idx)`.
- **USB & CAN:** `usb_info()`, `can_init(tx_gpio, rx_gpio, bitrate_bps=500000, listen_only=False)`, `can_deinit()`, `can_send(arb_id, data, extended=False, rtr=False, timeout_ms=50)`, `can_recv_into(buf, timeout_ms=0)`.

---

## 4. OS Services, OTA & Simulator Modules

- **`sys_ota`:** `status()`, `confirm_boot()`, `rollback()`, `stage_pull(url, sha256, image_size=0, reboot=False, sig="")`, `stage_push(sha256, token, ...)`, `update_recovery(url, sha256)`, `flash_recovery_begin/write/finish/abort()`.
- **`pylotos.events`:** `events.subscribe(topic, fn)`, `events.publish(topic, payload)`, `await events.wait_for(topic, timeout_ms)`, `events.last(topic, default)`.
- **`pylotos.services`:** `services.discover()`, `await services.start(name)`, `await services.stop(name)`, `services.status(name=None)`.
- **`pylotos.overlays`:** `load_overlays()`, `validate_overlay(doc)`, `apply_overlay(id, persist=False)`, `remove_overlay(id)`.
- **`pylotos.policy`:** `evaluate(action, target=None, source="lan", iface=None) -> (ALLOW | ASK | DENY, reason)`, `is_interface_allowed(iface, allowed_ifaces=None) -> bool`.
- **`pylotos.mqtt_ha` & `pylotos.modbus` & `pylotos.ble_dfu`:** `MqttHaService`, `ModbusTcpClient`, `build_rtu_frame`, `parse_rtu_frame`, `BleDfuSession`.
- **`pylotos_sim`:** `install_sim(board_id) -> SimEnvironment`, `BOARD_PRESETS` (30 boards), and CLI `pylotos-sim <script.py> --board <board_id> --port 8080`.
