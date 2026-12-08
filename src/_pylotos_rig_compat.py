"""Zero-Reflash compat Rig shim (< 3 KiB)."""

import importlib
import json

import hal

_I2C_MODS = ("disp_oled_i2c", "inp_cardkb", "sens_env_i2c", "hub_pahub2")


def _load_map():
    for p in ("_pylotos_drivers", "pylotos.drivers"):
        try:
            return dict(getattr(importlib.import_module(p), "DRIVER_MAP", {}))
        except ImportError:
            pass
    return {}


def _imp(m, c):
    for p in ("_pylotos_drivers", "pylotos.drivers"):
        try:
            return getattr(importlib.import_module(f"{p}.{m}"), c)
        except ImportError:
            pass
    raise ImportError(m)


class SharedHALI2C:
    def __init__(self, p=0):
        self.port = int(p)

    def readfrom(self, a, n):
        return bytes(hal.i2c_readfrom(self.port, int(a), int(n)))

    def writeto(self, a, b):
        hal.i2c_writeto(self.port, int(a), bytes(b))
        return len(b)

    def readfrom_mem(self, a, r, n):
        return bytes(hal.i2c_readfrom_mem(self.port, int(a), int(r), int(n)))

    def writeto_mem(self, a, r, b):
        hal.i2c_writeto_mem(self.port, int(a), int(r), bytes(b))

    def scan(self):
        return list(hal.i2c_scan(self.port))


def _bus(a):
    p = a.get("pins", {})
    s, c = int(p.get("sda", 5)), int(p.get("scl", 6))
    bs = hal.bus_info().get("i2c_buses", ()) if hasattr(hal, "bus_info") else ()
    for b in bs:
        if (b.get("sda"), b.get("scl")) == (s, c) and b.get("initialized_at_boot"):
            return SharedHALI2C(b.get("port", 0))
    if hasattr(hal, "i2c_init"):
        hal.i2c_init(1, sda=s, scl=c, freq=400000)
    return SharedHALI2C(1)


class CompatDisplayApp:
    def __init__(self, disp):
        self.display = disp

    def blit(self, buf, x, y, w, h):
        self.display.blit_rgb565(buf, x, y, w, h)


class Rig:
    def __init__(self, cfg):
        self.cfg, self._a, self._i, self._d = cfg or {}, {}, {}, False
        self._map = _load_map()
        for a in self.cfg.get("attachments", ()):
            if a.get("enabled", True):
                k = str(a.get("alias") or a["attachmentId"])
                self._a[k] = self._a[str(a["attachmentId"])] = a

    @classmethod
    def from_file(cls, path="hardware.json"):
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh))

    def _get(self, k):
        if k not in self._i:
            a = self._a[k]
            m, c = self._map[a["peripheralId"]]
            self._i[k] = _imp(m, c)(bus=_bus(a)) if m in _I2C_MODS else _imp(m, c)()
        return self._i[k]

    display = sensor = actuator = input = encoder = hub = _get

    def i2c_scan(self, k):
        return _bus(self._a[k]).scan()

    def deinit(self):
        for v in reversed(list(self._i.values())):
            if hasattr(v, "deinit"):
                try:
                    v.deinit()
                except Exception:
                    pass
        self._i.clear()
        self._d = True

    def is_deinitialized(self):
        return self._d
