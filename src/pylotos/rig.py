"""PylotOS Hardware Rig Runtime (`pylotos.rig`) — Unified Bus Abstraction, Auto-Attach & Safe Deinit."""

import importlib
import json

import hal
from pylotos.drivers.hub_pahub2 import PaHub2ChannelBus

try:
    import machine  # type: ignore
except ImportError:
    machine = None


class RigI2CBus:
    """Unified I2C bus contract required for every PylotOS peripheral driver."""

    def readfrom(self, addr, nbytes):
        raise NotImplementedError

    def writeto(self, addr, buf):
        raise NotImplementedError

    def readfrom_mem(self, addr, memaddr, nbytes):
        raise NotImplementedError

    def writeto_mem(self, addr, memaddr, buf):
        raise NotImplementedError

    def scan(self):
        raise NotImplementedError


class SharedHALI2C(RigI2CBus):
    """Routes I2C transfers cleanly through C-HAL (`hal.i2c_*`) so shared internal buses never lock."""

    def __init__(self, port=0):
        self.port = int(port)

    def readfrom(self, addr, nbytes):
        return bytes(hal.i2c_readfrom(self.port, int(addr), int(nbytes)))

    def writeto(self, addr, buf):
        hal.i2c_writeto(self.port, int(addr), bytes(buf))
        return len(buf)

    def readfrom_mem(self, addr, memaddr, nbytes):
        return bytes(hal.i2c_readfrom_mem(self.port, int(addr), int(memaddr), int(nbytes)))

    def writeto_mem(self, addr, memaddr, buf):
        hal.i2c_writeto_mem(self.port, int(addr), int(memaddr), bytes(buf))

    def scan(self):
        return list(hal.i2c_scan(self.port))


class MachineI2CBus(RigI2CBus):
    """Pooled I2C bus keyed by (sda, scl); uses hardware I2C on ESP32 or virtual HAL in sim."""

    _pool = {}

    def __new__(cls, sda, scl, freq=400000):
        key = (int(sda), int(scl))
        inst = cls._pool.get(key)
        if inst is None:
            inst = super().__new__(cls)
            inst._initialized = False
            cls._pool[key] = inst
        return inst

    def __init__(self, sda, scl, freq=400000):
        if getattr(self, "_initialized", False):
            return
        self.sda = int(sda)
        self.scl = int(scl)
        self.freq = int(freq)
        self.hal_port = 1
        self._hw_i2c = None
        if machine is not None and hasattr(machine, "I2C") and hasattr(machine, "Pin"):
            self._hw_i2c = machine.I2C(
                1, sda=machine.Pin(self.sda), scl=machine.Pin(self.scl), freq=self.freq
            )
        elif hasattr(hal, "i2c_init"):
            hal.i2c_init(self.hal_port, sda=self.sda, scl=self.scl, freq=self.freq)
        self._initialized = True

    def readfrom(self, addr, nbytes):
        if self._hw_i2c is not None:
            return bytes(self._hw_i2c.readfrom(int(addr), int(nbytes)))
        return bytes(hal.i2c_readfrom(self.hal_port, int(addr), int(nbytes)))

    def writeto(self, addr, buf):
        if self._hw_i2c is not None:
            self._hw_i2c.writeto(int(addr), buf)
            return len(buf)
        hal.i2c_writeto(self.hal_port, int(addr), bytes(buf))
        return len(buf)

    def readfrom_mem(self, addr, memaddr, nbytes):
        if self._hw_i2c is not None:
            return bytes(self._hw_i2c.readfrom_mem(int(addr), int(memaddr), int(nbytes)))
        return bytes(hal.i2c_readfrom_mem(self.hal_port, int(addr), int(memaddr), int(nbytes)))

    def writeto_mem(self, addr, memaddr, buf):
        if self._hw_i2c is not None:
            self._hw_i2c.writeto_mem(int(addr), int(memaddr), buf)
            return
        hal.i2c_writeto_mem(self.hal_port, int(addr), int(memaddr), bytes(buf))

    def scan(self):
        if self._hw_i2c is not None:
            return list(self._hw_i2c.scan())
        return list(hal.i2c_scan(self.hal_port))


def select_i2c_bus(sda, scl, freq=400000):
    """Select SharedHALI2C when (sda, scl) matches a C-HAL boot bus, else pooled MachineI2CBus."""
    if hasattr(hal, "bus_info"):
        try:
            info = hal.bus_info()
            for b in info.get("i2c_buses", []):
                if (int(b.get("sda", -1)), int(b.get("scl", -1))) == (int(sda), int(scl)):
                    if b.get("initialized_at_boot") or b.get("hal_managed"):
                        return SharedHALI2C(int(b.get("port", 0)))
        except Exception:
            pass
    return MachineI2CBus(sda, scl, freq=freq)


def _import_driver_cls(mod_name, cls_name):
    for prefix in ("pylotos.drivers", "_pylotos_drivers"):
        try:
            mod = importlib.import_module(f"{prefix}.{mod_name}")
            return getattr(mod, cls_name)
        except ImportError:
            continue
    raise ImportError(f"Driver {mod_name}.{cls_name} unavailable in pylotos.drivers or _pylotos_drivers")


_SPECS = {
    "generic_ssd1306_128x64": {"cat": "display", "mod": "disp_oled_i2c", "cls": "OledI2CDisplay", "kw": {"width": 128, "height": 64, "controller": "SSD1306", "addr": 0x3C}},
    "generic_sh1106_128x64": {"cat": "display", "mod": "disp_oled_i2c", "cls": "OledI2CDisplay", "kw": {"width": 128, "height": 64, "controller": "SH1106", "addr": 0x3C}},
    "m5_unit_oled": {"cat": "display", "mod": "disp_oled_i2c", "cls": "OledI2CDisplay", "kw": {"width": 128, "height": 64, "controller": "SH1107", "addr": 0x3C}},
    "m5_unit_mini_oled": {"cat": "display", "mod": "disp_oled_i2c", "cls": "OledI2CDisplay", "kw": {"width": 72, "height": 40, "controller": "SSD1315", "addr": 0x3C}},
    "grove_oled_112": {"cat": "display", "mod": "disp_oled_i2c", "cls": "OledI2CDisplay", "kw": {"width": 128, "height": 128, "controller": "SH1107", "addr": 0x3C}},
    "generic_st7789_240x240": {"cat": "display", "mod": "disp_tft_spi", "cls": "TftSpiDisplay", "kw": {"width": 240, "height": 240, "controller": "ST7789", "shape": "rect"}},
    "xiao_round_display": {"cat": "display", "mod": "disp_tft_spi", "cls": "TftSpiDisplay", "kw": {"width": 240, "height": 240, "controller": "GC9A01", "shape": "round"}},
    "generic_gc9a01_240x240": {"cat": "display", "mod": "disp_tft_spi", "cls": "TftSpiDisplay", "kw": {"width": 240, "height": 240, "controller": "GC9A01", "shape": "round"}},
    "generic_rotary_encoder_ky040": {"cat": "encoder", "mod": "inp_rotary_ky040", "cls": "RotaryKY040"},
    "generic_joystick_ky023": {"cat": "input", "mod": "inp_nav_joystick", "cls": "AnalogJoystick"},
    "generic_button": {"cat": "input", "mod": "inp_nav_joystick", "cls": "NavButtons"},
    "m5_unit_cardkb11": {"cat": "input", "mod": "inp_cardkb", "cls": "CardKB", "i2c": 0x5F},
    "generic_servo_sg90": {"cat": "actuator", "mod": "act_servo", "cls": "ServoPWM"},
    "generic_servo_mg996r": {"cat": "actuator", "mod": "act_servo", "cls": "ServoPWM"},
    "generic_ws2812b_ring": {"cat": "actuator", "mod": "act_neopixel", "cls": "NeoPixelStrip"},
    "generic_relay_1ch": {"cat": "actuator", "mod": "act_relay", "cls": "RelayActuator"},
    "generic_buzzer_passive": {"cat": "actuator", "mod": "act_buzzer", "cls": "PassiveBuzzer"},
    "generic_dht11": {"cat": "sensor", "mod": "sens_dht", "cls": "DHTSensor", "kw": {"model": "DHT11"}},
    "generic_dht22": {"cat": "sensor", "mod": "sens_dht", "cls": "DHTSensor", "kw": {"model": "DHT22"}},
    "generic_bme280": {"cat": "sensor", "mod": "sens_env_i2c", "cls": "BME280Sensor", "i2c": 0x76},
    "grove_sht31": {"cat": "sensor", "mod": "sens_env_i2c", "cls": "SHT3xSensor", "i2c": 0x44},
    "m5_unit_env3": {"cat": "sensor", "mod": "sens_env_i2c", "cls": "SHT3xSensor", "i2c": 0x44},
    "m5_hat_env3": {"cat": "sensor", "mod": "sens_env_i2c", "cls": "SHT3xSensor", "i2c": 0x44},
    "m5_unit_env4": {"cat": "sensor", "mod": "sens_env_i2c", "cls": "SHT3xSensor", "i2c": 0x44},
    "generic_hcsr04": {"cat": "sensor", "mod": "sens_hcsr04", "cls": "HCSR04Sensor"},
    "generic_ds18b20": {"cat": "sensor", "mod": "sens_ds18b20", "cls": "DS18B20Sensor"},
    "m5_unit_pahub": {"cat": "hub", "mod": "hub_pahub2", "cls": "PaHub2Mux", "i2c": 0x70},
    "grove_i2c_mux": {"cat": "hub", "mod": "hub_pahub2", "cls": "PaHub2Mux", "i2c": 0x70},
    "generic_ili9341_240x320": {"cat": "display", "mod": "disp_tft_spi", "cls": "TftSpiDisplay", "kw": {"width": 240, "height": 320, "controller": "ILI9341", "shape": "rect"}},
    "generic_hd44780_1602_i2c": {"cat": "aux_display", "mod": "disp_char_hd44780", "cls": "HD44780I2C", "i2c": 0x27},
    "generic_tm1637_4digit": {"cat": "aux_display", "mod": "disp_seg_tm1637", "cls": "TM1637Display"},
    "grove_tm1637": {"cat": "aux_display", "mod": "disp_seg_tm1637", "cls": "TM1637Display"},
    "generic_max7219_8x8": {"cat": "aux_display", "mod": "disp_matrix_max7219", "cls": "MAX7219Matrix"},
    "generic_stepper_28byj48_uln2003": {"cat": "actuator", "mod": "act_stepper_28byj", "cls": "Stepper28BYJ48"},
    "generic_driver_l298n": {"cat": "actuator", "mod": "act_motor_hbridge", "cls": "HBridgeMotor"},
    "generic_pca9685_16ch": {"cat": "actuator", "mod": "act_pca9685", "cls": "PCA9685Driver", "i2c": 0x40},
    "grove_pwm_pca9685": {"cat": "actuator", "mod": "act_pca9685", "cls": "PCA9685Driver", "i2c": 0x40},
    "generic_bh1750": {"cat": "sensor", "mod": "sens_light_bh1750", "cls": "BH1750Sensor", "i2c": 0x23},
    "generic_ina219": {"cat": "sensor", "mod": "sens_power_ina219", "cls": "INA219Sensor", "i2c": 0x40},
    "generic_ads1115": {"cat": "sensor", "mod": "sens_adc_ads1115", "cls": "ADS1115Sensor", "i2c": 0x48},
    "generic_mq2": {"cat": "sensor", "mod": "sens_gas_mq2", "cls": "MQ2GasSensor"},
    "grove_gas_mq2": {"cat": "sensor", "mod": "sens_gas_mq2", "cls": "MQ2GasSensor"},
}


class Rig:
    """Instantiates HardwareRigConfig peripherals, arbitrates buses, and tears down cleanly."""

    def __init__(self, config):
        self.config = dict(config or {})
        self.board_id = str(self.config.get("boardId", ""))
        self._attachments = {}
        self._instances = {}
        self._buses = {}
        self._order = []
        self._attached_hal_display = False
        self._deinitialized = False

        for att in self.config.get("attachments", []):
            if not att.get("enabled", True):
                continue
            key = str(att.get("alias") or att["attachmentId"])
            self._attachments[key] = att
            self._attachments[str(att["attachmentId"])] = att

        # Auto-attach external display on headless boards immediately if present in rig
        for att in self.config.get("attachments", []):
            if not att.get("enabled", True):
                continue
            spec = _SPECS.get(str(att.get("peripheralId", "")))
            if spec and spec.get("cat") == "display":
                self._ensure(str(att.get("alias") or att["attachmentId"]))
                break

    @classmethod
    def from_file(cls, path="hardware.json"):
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh))

    def _resolve_i2c(self, att):
        pins = att.get("pins", {})
        sda = int(pins.get("sda", 5))
        scl = int(pins.get("scl", 6))
        parent = select_i2c_bus(sda, scl)
        if "muxChannel" in att and att["muxChannel"] is not None:
            mux_addr_raw = att.get("muxAddress", "0x70")
            mux_addr = int(mux_addr_raw, 16) if isinstance(mux_addr_raw, str) else int(mux_addr_raw)
            return PaHub2ChannelBus(parent, mux_addr=mux_addr, channel=int(att["muxChannel"]))
        return parent

    def _parse_addr(self, att, default):
        raw = att.get("i2cAddress")
        if raw is None:
            return default
        return int(raw, 16) if isinstance(raw, str) else int(raw)

    def _ensure(self, alias):
        if alias in self._instances:
            return self._instances[alias]
        att = self._attachments.get(alias)
        if att is None:
            raise KeyError(f"Unknown hardware rig attachment alias: {alias!r}")

        canonical = str(att.get("alias") or att["attachmentId"])
        if canonical in self._instances:
            self._instances[alias] = self._instances[canonical]
            return self._instances[canonical]

        pid = str(att["peripheralId"])
        spec = _SPECS.get(pid)
        if spec is None:
            raise KeyError(f"No driver registered for peripheralId: {pid!r}")

        cls = _import_driver_cls(spec["mod"], spec["cls"])
        pins = att.get("pins", {})
        kw = dict(spec.get("kw", {}))

        if spec["cat"] == "display":
            if spec["mod"] == "disp_oled_i2c":
                bus = self._resolve_i2c(att)
                self._buses[canonical] = bus
                kw["addr"] = self._parse_addr(att, int(kw.get("addr", 0x3C)))
                inst = cls(bus=bus, **kw)
            else:
                inst = cls(cs=pins.get("cs"), dc=pins.get("dc"), rst=pins.get("rst"), **kw)
            try:
                cur_info = hal.display_info() if hasattr(hal, "display_info") else {"present": False}
                if not cur_info.get("present") and hasattr(hal, "display_attach"):
                    di = inst.display_info()
                    hal.display_attach(
                        di["controller"],
                        di["width"],
                        di["height"],
                        color_mode=di["color_mode"],
                        shape=di["shape"],
                        bus="i2c" if spec["mod"] == "disp_oled_i2c" else "spi",
                        addr=int(kw.get("addr", 0x3C)),
                    )
                    self._attached_hal_display = True
            except Exception:
                pass
        elif "i2c" in spec:
            bus = self._resolve_i2c(att)
            self._buses[canonical] = bus
            addr = self._parse_addr(att, int(spec["i2c"]))
            inst = cls(bus=bus, addr=addr, **kw)
        elif pid in ("generic_tm1637_4digit", "grove_tm1637"):
            inst = cls(clk_pin=pins.get("clk", 5), dio_pin=pins.get("dio", 6))
        elif pid == "generic_max7219_8x8":
            inst = cls(cs_pin=pins.get("cs", 5), sck_pin=pins.get("sck", pins.get("clk")), mosi_pin=pins.get("mosi", pins.get("din")))
        elif pid == "generic_stepper_28byj48_uln2003":
            inst = cls(in1=pins.get("in1", 4), in2=pins.get("in2", 5), in3=pins.get("in3", 6), in4=pins.get("in4", 7))
        elif pid == "generic_driver_l298n":
            inst = cls(in1=pins.get("in1", 4), in2=pins.get("in2", 5), ena=pins.get("ena"), ledc_timer=att.get("ledcTimer", 2))
        elif pid in ("generic_mq2", "grove_gas_mq2"):
            inst = cls(ao_pin=pins.get("ao", pins.get("sig", 1)), do_pin=pins.get("do"))
        elif pid == "generic_rotary_encoder_ky040":
            inst = cls(clk_pin=pins.get("clk", 1), dt_pin=pins.get("dt", 2), sw_pin=pins.get("sw", 4))
        elif pid == "generic_joystick_ky023":
            inst = cls(vrx_pin=pins.get("vrx", 1), vry_pin=pins.get("vry", 2), sw_pin=pins.get("sw", 4))
        elif pid == "generic_button":
            inst = cls(pins=pins)
        elif pid in ("generic_servo_sg90", "generic_servo_mg996r"):
            inst = cls(pin=pins.get("pwm", 4), ledc_timer=att.get("ledcTimer", 0))
        elif pid == "generic_buzzer_passive":
            inst = cls(pin=pins.get("pwm", 7), ledc_timer=att.get("ledcTimer", 1))
        elif pid == "generic_ws2812b_ring":
            inst = cls(pin=pins.get("din", 4))
        elif pid == "generic_relay_1ch":
            inst = cls(pin=pins.get("out", 4))
        elif pid in ("generic_dht11", "generic_dht22"):
            inst = cls(pin=pins.get("data", 4), **kw)
        elif pid == "generic_hcsr04":
            inst = cls(trig_pin=pins.get("trig", 4), echo_pin=pins.get("echo", 7))
        elif pid == "generic_ds18b20":
            inst = cls(pin=pins.get("data", 4))
        else:
            inst = cls(**kw)

        self._instances[canonical] = inst
        self._instances[alias] = inst
        self._order.append(canonical)
        return inst

    def display(self, alias):
        return self._ensure(alias)

    def primary_display(self):
        for key, att in self._attachments.items():
            spec = _SPECS.get(str(att.get("peripheralId", "")))
            if spec and spec.get("cat") == "display":
                return self._ensure(key)
        return None

    def sensor(self, alias):
        return self._ensure(alias)

    def actuator(self, alias):
        return self._ensure(alias)

    def input(self, alias):
        return self._ensure(alias)

    def encoder(self, alias):
        return self._ensure(alias)

    def hub(self, alias):
        return self._ensure(alias)

    def i2c_scan(self, alias):
        inst = self._ensure(alias)
        bus = getattr(inst, "bus", None) or self._buses.get(alias)
        if bus is None:
            att = self._attachments[alias]
            bus = self._resolve_i2c(att)
        return list(bus.scan())

    def deinit(self):
        if self._deinitialized:
            return
        for canonical in reversed(self._order):
            inst = self._instances.get(canonical)
            if inst is not None and hasattr(inst, "deinit"):
                try:
                    inst.deinit()
                except Exception:
                    pass
        if self._attached_hal_display and hasattr(hal, "display_detach"):
            try:
                hal.display_detach()
            except Exception:
                pass
            self._attached_hal_display = False
        self._instances.clear()
        self._deinitialized = True

    def is_deinitialized(self):
        return self._deinitialized

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.deinit()


__all__ = ["MachineI2CBus", "PaHub2ChannelBus", "Rig", "RigI2CBus", "SharedHALI2C", "select_i2c_bus"]
