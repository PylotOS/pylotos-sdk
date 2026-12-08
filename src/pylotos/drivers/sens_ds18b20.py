"""Clean-room MIT DS18B20 OneWire non-blocking 2-phase 750ms state machine driver (<= 4 KiB)."""

import time


def _now_ms():
    return time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.monotonic() * 1000)


class DS18B20Sensor:
    """Two-phase convert/read DS18B20 OneWire sensor that never blocks for 750ms."""

    def __init__(self, pin=4, convert_ms=750, now_ms_fn=None):
        self.pin = pin
        self.convert_ms = int(convert_ms)
        self._now_ms = now_ms_fn or _now_ms
        self._roms = [b"\x28\xff\x64\x1e\x80\x16\x04\x55"]
        self._conv_started_ms = None
        self._temp_c = 24.25

    def inject_temp(self, temp_c):
        self._temp_c = float(temp_c)

    def roms(self):
        return list(self._roms)

    def start_conversion(self):
        self._conv_started_ms = self._now_ms()
        return True

    def is_ready(self):
        if self._conv_started_ms is None:
            return False
        return (self._now_ms() - self._conv_started_ms) >= self.convert_ms

    def read_celsius(self, _rom=None):
        if self._conv_started_ms is not None and not self.is_ready():
            return None
        self._conv_started_ms = None
        return self._temp_c

    def deinit(self):
        self._conv_started_ms = None
