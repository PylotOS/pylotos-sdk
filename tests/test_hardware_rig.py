"""Comprehensive Hardware Rig SDK, Clean-Room Drivers, Zero-Reflash Shim, and All-18 HIL Tests."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import os
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from pylotos_sim.mock_hal import install_sim

SDK_ROOT = Path(__file__).resolve().parents[1]
DRIVERS_DIR = SDK_ROOT / "src" / "pylotos" / "drivers"
COMPAT_PATH = SDK_ROOT / "src" / "_pylotos_rig_compat.py"
HW_HIL_DIR = SDK_ROOT.parent / "pylotos-hardware" / "tests" / "hil"
HW_EXAMPLES_DIR = SDK_ROOT.parent / "pylotos-hardware" / "examples"


def test_clean_room_driver_byte_budgets_and_i2c_contract() -> None:
    driver_files = sorted(DRIVERS_DIR.glob("*.py"))
    assert len(driver_files) == 25
    for p in driver_files:
        raw = p.read_text(encoding="utf-8")
        size = p.stat().st_size
        assert size <= 4096, f"{p.name} exceeds 4096 bytes ({size})"
        assert "machine.I2C" not in raw and "SoftI2C" not in raw, f"{p.name} violates RigI2CBus contract"

    compat_size = COMPAT_PATH.stat().st_size
    assert compat_size < 3072, f"_pylotos_rig_compat.py exceeds 3072 bytes ({compat_size})"


def test_headless_xiao_s3_unlocked_by_external_oled_sh1107_and_gc9a01_plus_app_lifecycle() -> None:
    env = install_sim("seeed_xiao_esp32s3")
    from pylotos.rig import Rig
    from pylotos.ui.app import App
    from pylotos.ui.canvas import Canvas
    from pylotos.ui.components import Screen, StatusBadge

    assert sys.modules["hal"].display_info()["present"] is False

    rig = Rig({
        "schemaVersion": "1.0",
        "boardId": "seeed_xiao_esp32s3",
        "attachments": [
            {
                "attachmentId": "ext_oled",
                "peripheralId": "m5_unit_oled",
                "alias": "ext_oled",
                "i2cAddress": "0x3C",
                "pins": {"sda": 5, "scl": 6},
                "enabled": True,
            },
            {
                "attachmentId": "relay",
                "peripheralId": "generic_relay_1ch",
                "alias": "relay",
                "pins": {"out": 4},
                "enabled": True,
            },
        ],
    })
    assert sys.modules["hal"].display_info()["present"] is True
    assert sys.modules["hal"].display_info()["width"] == 128

    disp = rig.display("ext_oled")
    assert disp.controller == "SH1107"
    blitted: list[tuple[int, int, int, int]] = []
    orig_blit = disp.blit_rgb565

    def _spy_blit(buf, x, y, w, h):
        blitted.append((x, y, w, h))
        orig_blit(buf, x, y, w, h)

    cv = Canvas(display_info=disp.display_info(), blit_fn=_spy_blit)
    cv.render(lambda c: (c.fill(0), c.text("TEMP 23C", 4, 8, 0xFFFF)))
    assert len(blitted) > 0

    # Test 1-bit luminance formula parity (Y = (77*R8 + 150*G8 + 29*B8) >> 8)
    from pylotos.drivers.disp_oled_i2c import rgb565_to_mono_bit

    # Pure bright green -> Y >> 8 > 80 -> 1; deep blue -> Y = 29*255>>8 = 28 <= 80 -> 0
    assert rgb565_to_mono_bit(0x07E0, dither="threshold", threshold=80) == 1
    assert rgb565_to_mono_bit(0x001F, dither="threshold", threshold=80) == 0
    assert rgb565_to_mono_bit(0x001F, x=0, y=0, dither="bayer2x2") == 1  # threshold 0 on (0,0)

    # Test App(rig=...) auto-deinits rig on exit
    relay = rig.actuator("relay")
    relay.on()
    assert relay.state() is True

    app = App(title="Thermostat", screens=[Screen("Home", children=[StatusBadge("Status", "OK", tone="ok")])], rig=rig)
    ticks = 0

    def _stop_after_one() -> bool:
        nonlocal ticks
        ticks += 1
        return ticks > 1

    asyncio.run(app.run_async(cv=cv, should_stop=_stop_after_one))
    assert rig.is_deinitialized() is True
    assert relay.state() is False
    assert sys.modules["hal"].display_info()["present"] is False  # detached back to headless!
    _ = env


def test_shared_hal_i2c_bus_selection_and_pahub2_channel_bus() -> None:
    install_sim("m5stack_cores3")
    from pylotos.drivers.hub_pahub2 import PaHub2ChannelBus, PaHub2Mux
    from pylotos.rig import MachineI2CBus, SharedHALI2C, select_i2c_bus

    # CoreS3 internal bus G12/G11 MUST select SharedHALI2C(port=0)
    int_bus = select_i2c_bus(12, 11)
    assert isinstance(int_bus, SharedHALI2C)
    assert int_bus.port == 0

    # CoreS3 external Port A G2/G1 is not boot-initialized -> pooled MachineI2CBus
    ext1 = select_i2c_bus(2, 1)
    ext2 = select_i2c_bus(2, 1)
    assert isinstance(ext1, MachineI2CBus)
    assert ext1 is ext2

    mux = PaHub2Mux(ext1, addr=0x70)
    ch3 = mux.channel_bus(3)
    assert isinstance(ch3, PaHub2ChannelBus)
    assert 0x44 in ch3.scan()
    assert 0x70 not in ch3.scan()
    mux.deinit()


def test_realtime_nonblocking_drivers_and_25hz_telemetry_batching() -> None:
    env = install_sim("seeed_xiao_esp32s3")
    from pylotos.drivers.act_buzzer import PassiveBuzzer
    from pylotos.drivers.act_neopixel import NeoPixelStrip
    from pylotos.drivers.act_servo import ServoPWM
    from pylotos.drivers.inp_rotary_ky040 import RotaryKY040
    from pylotos.drivers.sens_dht import DHTSensor
    from pylotos.drivers.sens_ds18b20 import DS18B20Sensor
    from pylotos.drivers.sens_hcsr04 import HCSR04Sensor

    # KY-040 Gray-code LUT + 30ms debounce
    fake_now = [100]

    class _FakePin:
        def __init__(self):
            self.cb = None
            self._v = 1

        def value(self):
            return self._v

        def irq(self, handler=None):
            self.cb = handler
            return "irq"

    clk, dt = _FakePin(), _FakePin()
    enc = RotaryKY040(clk, dt, debounce_ms=30, now_ms_fn=lambda: fake_now[0])
    assert clk.cb is not None
    enc.handle_edges(0, 1)  # 11 -> 01 = +1 (CW)
    assert enc.value() == 1
    enc.reset(0)
    enc._prev_ab = 0b11
    enc.handle_edges(1, 0)  # 11 -> 10 = -1 (CCW)
    assert enc.value() == -1
    assert enc.inject_button(True, now_ms=100) is True
    assert enc.inject_button(False, now_ms=110) is True  # ignored inside 30ms debounce!
    assert enc.inject_button(False, now_ms=135) is False  # accepted after 30ms!
    enc.deinit()
    assert clk.cb is None

    # DHT11 (1200ms) / DHT22 (2000ms) cooldown cache
    t_dht = [5000]
    dht = DHTSensor(pin=4, model="DHT22", now_ms_fn=lambda: t_dht[0])
    dht.inject(24.0, 50.0)
    assert dht.read() == (24.0, 50.0)
    assert dht.hw_reads == 1
    assert dht.read() == (24.0, 50.0)
    assert dht.hw_reads == 1  # cached within 2000ms!
    t_dht[0] = 7001
    dht.read()
    assert dht.hw_reads == 2

    # HC-SR04 25ms timeout -> returns None on out-of-range / timeout, + 60ms gap
    t_us = [100]
    us_timeout = HCSR04Sensor(
        trig_pin=4, echo_pin=7, timeout_us=25000, min_gap_ms=60,
        now_ms_fn=lambda: t_us[0], pulse_fn=lambda _t: None,
    )
    assert us_timeout.distance_cm() is None
    assert us_timeout.ping_count == 1
    assert us_timeout.distance_cm() is None
    assert us_timeout.ping_count == 1  # throttled inside 60ms!

    # DS18B20 2-phase 750ms state machine never sleeps
    t_ds = [1000]
    ds = DS18B20Sensor(pin=4, convert_ms=750, now_ms_fn=lambda: t_ds[0])
    ds.inject_temp(26.75)
    assert ds.start_conversion() is True
    assert ds.is_ready() is False
    assert ds.read_celsius() is None
    t_ds[0] = 1750
    assert ds.is_ready() is True
    assert ds.read_celsius() == 26.75

    # Safe-off teardowns + 25Hz telemetry batching
    vhw = env.virtual_hw
    sv = ServoPWM(pin=4, ledc_timer=0, on_telemetry=lambda k, v: vhw.record_telemetry("servo", k, v, 1000))
    sv.angle(195)
    assert sv.current_angle() == 180.0
    bz = PassiveBuzzer(pin=7, ledc_timer=1, on_telemetry=lambda k, v: vhw.record_telemetry("buz", k, v, 1005))
    bz.tone(880)
    px = NeoPixelStrip(pin=8, count=4, on_telemetry=lambda k, v: vhw.record_telemetry("ring", k, v, 1010))
    px.fill((200, 100, 50))
    px.write()

    # Rapid updates before 40ms window don't flush until 40ms elapses
    vhw._last_flush_ms = 990
    assert vhw.drain_telemetry(now_ms=1015, min_interval_ms=40) == []
    batch = vhw.drain_telemetry(now_ms=1030, min_interval_ms=40)
    assert len(batch) == 3

    sv.deinit()
    bz.deinit()
    px.deinit()
    assert bz.freq_hz() == 0
    assert all(p == (0, 0, 0) for p in px.pixels())


def test_zero_reflash_compat_shim_fallback_without_pylotos_rig() -> None:
    install_sim("seeed_xiao_esp32s3")
    saved_rig = sys.modules.get("pylotos.rig")
    sys.modules["pylotos.rig"] = None  # type: ignore[assignment]
    try:
        from _pylotos_rig_compat import Rig as CompatRig

        rig = CompatRig({
            "schemaVersion": "1.0",
            "boardId": "seeed_xiao_esp32s3",
            "attachments": [
                {
                    "attachmentId": "oled",
                    "peripheralId": "generic_ssd1306_128x64",
                    "pins": {"sda": 5, "scl": 6},
                    "enabled": True,
                }
            ],
        })
        assert 0x3C in rig.i2c_scan("oled")
        rig.display("oled").text("ZERO REFLASH", 0, 0, 1)
        rig.deinit()
        assert rig.is_deinitialized() is True
    finally:
        if saved_rig is not None:
            sys.modules["pylotos.rig"] = saved_rig
        else:
            sys.modules.pop("pylotos.rig", None)


def test_all_18_flagship_hil_scripts_pass_on_mock_hal(monkeypatch) -> None:
    if not HW_HIL_DIR.is_dir():
        pytest.skip(f"Skipping cross-repo HIL suite; sibling repo missing: {HW_HIL_DIR}")
    test_dirs = sorted(
        d for d in HW_HIL_DIR.iterdir()
        if d.is_dir() and not d.name.startswith("__") and not d.name.startswith(".")
    )
    assert len(test_dirs) >= 18

    monkeypatch.syspath_prepend(str(HW_HIL_DIR))

    passed_ids: list[str] = []
    for tdir in test_dirs:
        pid = tdir.name
        hw_cfg = json.loads((HW_EXAMPLES_DIR / pid / "hardware.json").read_text(encoding="utf-8"))
        board_id = str(hw_cfg["boardId"])
        install_sim(board_id)

        old_cwd = os.getcwd()
        os.chdir(HW_EXAMPLES_DIR / pid)
        try:
            script_path = tdir / f"test_{pid}.py"
            spec = importlib.util.spec_from_file_location(f"hil_test_{pid}", script_path)
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

            buf = io.StringIO()
            with redirect_stdout(buf):
                payload = mod.run_hil()

            stdout_text = buf.getvalue()
            marker_line = next(
                (line for line in stdout_text.splitlines() if line.startswith("@@PYLOT_HIL_RESULT ")),
                None,
            )
            assert marker_line is not None, f"{pid} did not emit @@PYLOT_HIL_RESULT"
            parsed = json.loads(marker_line.split(" ", 1)[1])
            assert parsed["peripheral_id"] == pid
            assert parsed["passed"] is True, f"{pid} failed: {parsed}"
            assert all(c["passed"] for c in parsed["checks"])
            assert payload["passed"] is True
            passed_ids.append(pid)
        finally:
            os.chdir(old_cwd)

    assert len(passed_ids) == 18


def test_m4_extended_clean_room_drivers_and_ili9341() -> None:
    install_sim("seeed_xiao_esp32s3")
    from pylotos.drivers.sens_gas_mq2 import MQ2GasSensor
    from pylotos.rig import Rig

    rig = Rig({
        "schemaVersion": "1.0",
        "boardId": "seeed_xiao_esp32s3",
        "attachments": [
            {"attachmentId": "ili", "peripheralId": "generic_ili9341_240x320", "pins": {"cs": 2, "dc": 3, "rst": 4}, "enabled": True},
            {"attachmentId": "lcd", "peripheralId": "generic_hd44780_1602_i2c", "pins": {"sda": 5, "scl": 6}, "enabled": True},
            {"attachmentId": "seg", "peripheralId": "generic_tm1637_4digit", "pins": {"clk": 7, "dio": 8}, "enabled": True},
            {"attachmentId": "mat", "peripheralId": "generic_max7219_8x8", "pins": {"cs": 9}, "enabled": True},
            {"attachmentId": "stp", "peripheralId": "generic_stepper_28byj48_uln2003", "pins": {"in1": 1, "in2": 2, "in3": 3, "in4": 4}, "enabled": True},
            {"attachmentId": "mot", "peripheralId": "generic_driver_l298n", "pins": {"in1": 10, "in2": 11, "ena": 12}, "enabled": True},
            {"attachmentId": "pca", "peripheralId": "generic_pca9685_16ch", "pins": {"sda": 5, "scl": 6}, "enabled": True},
            {"attachmentId": "lux", "peripheralId": "generic_bh1750", "pins": {"sda": 5, "scl": 6}, "enabled": True},
            {"attachmentId": "pwr", "peripheralId": "generic_ina219", "pins": {"sda": 5, "scl": 6}, "enabled": True},
            {"attachmentId": "adc", "peripheralId": "generic_ads1115", "pins": {"sda": 5, "scl": 6}, "enabled": True},
            {"attachmentId": "gas", "peripheralId": "generic_mq2", "pins": {"ao": 1}, "enabled": True},
        ],
    })

    # ILI9341 attaches primary display without aux displays overriding it
    assert sys.modules["hal"].display_info()["present"] is True
    assert sys.modules["hal"].display_info()["controller"] == "ILI9341"
    assert (sys.modules["hal"].display_info()["width"], sys.modules["hal"].display_info()["height"]) == (240, 320)

    lcd = rig.display("lcd")
    lcd.move_to(0, 0)
    lcd.putstr("PYLOTOS RIG")
    assert lcd.lines()[0].startswith("PYLOTOS RIG")

    seg = rig.display("seg")
    seg.show_number(42, colon=True)
    assert len(seg.segments()) == 4
    seg.clear()
    assert seg.segments() == b"\x00\x00\x00\x00"

    mat = rig.display("mat")
    mat.pixel(3, 4, 1)
    assert mat.get_pixel(3, 4) == 1
    mat.show()

    stp = rig.actuator("stp")
    assert stp.step(4, delay_ms=0) == 4
    assert stp.step(-2, delay_ms=0) == 2

    mot = rig.actuator("mot")
    assert mot.drive(75) == 75
    assert mot.drive(-40) == -40
    mot.stop(brake=True)
    assert mot.speed() == 0

    pca = rig.actuator("pca")
    assert pca.set_servo_angle(0, 90) == 90.0
    pca.set_duty(1, 0.5)
    assert pca.channel_state(1)[1] > 0

    assert rig.sensor("lux").read()["lux"] > 0
    ina = rig.sensor("pwr").read()
    assert ina["bus_v"] > 0 and "current_ma" in ina and "power_mw" in ina
    ads = rig.sensor("adc")
    ads.inject_channel(2, 1.65)
    assert ads.read()["ch2"] == 1.65

    now_box = [1000]
    mq2 = MQ2GasSensor(ao_pin=1, warmup_s=20, now_ms_fn=lambda: now_box[0])
    assert mq2.warmed_up() is False
    now_box[0] = 22000
    assert mq2.warmed_up() is True
    mq2.inject(2400)
    gas_res = mq2.read()
    assert gas_res["alarm"] is True and gas_res["warmed_up"] is True
    mq2.deinit()

    _gas_rig = rig.sensor("gas").read()
    assert "ppm_est" in _gas_rig

    rig.deinit()
    assert rig.is_deinitialized() is True
    assert stp.coils() == (0, 0, 0, 0)
    assert mot.speed() == 0
    assert pca._sleeping is True
    assert sys.modules["hal"].display_info()["present"] is False


def test_rig_supports_m5_unit_env3_sht3x() -> None:
    install_sim("m5stack_core_basic")
    from pylotos.rig import Rig

    rig = Rig({
        "schemaVersion": "1.0",
        "boardId": "m5stack_core_basic",
        "attachments": [
            {
                "attachmentId": "env3",
                "peripheralId": "m5_unit_env3",
                "alias": "env3",
                "pins": {"sda": 21, "scl": 22},
                "i2cAddress": 0x44,
                "enabled": True,
            }
        ],
    })
    try:
        env3 = rig.sensor("env3")
        reading = env3.read()
        assert "temp_c" in reading and "humidity_pct" in reading
    finally:
        rig.deinit()


