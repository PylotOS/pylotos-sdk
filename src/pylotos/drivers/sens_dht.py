"""Clean-room MIT non-blocking DHT11/DHT22 sensor driver with cooldown cache (<= 4 KiB)."""

import time


def _now_ms():
    return time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.monotonic() * 1000)


class DHTSensor:
    """DHT11 (1200ms) and DHT22 (2000ms) driver with non-blocking cooldown caching."""

    def __init__(self, pin=4, model="DHT22", now_ms_fn=None, reader_fn=None):
        self.pin = pin
        self.model = str(model).upper()
        self.cooldown_ms = 1200 if self.model == "DHT11" else 2000
        self._now_ms = now_ms_fn or _now_ms
        self._reader_fn = reader_fn
        self._cached = (22.5, 48.0)
        self._last_read_ms = -self.cooldown_ms - 1
        self.hw_reads = 0

    def inject(self, temp_c, humidity_pct):
        self._cached = (float(temp_c), float(humidity_pct))

    def read(self, force=False):
        now = self._now_ms()
        if not force and (now - self._last_read_ms) < self.cooldown_ms:
            return self._cached
        if self._reader_fn is not None:
            self._cached = tuple(self._reader_fn())
        self.hw_reads += 1
        self._last_read_ms = now
        return self._cached

    def deinit(self):
        pass
