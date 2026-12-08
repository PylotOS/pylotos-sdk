"""Clean-room MIT HC-SR04 Ultrasonic sensor driver: 25ms timeout + 60ms ping gap (<= 4 KiB)."""

import time


def _now_ms():
    return time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.monotonic() * 1000)


class HCSR04Sensor:
    """Non-blocking HC-SR04 rangefinder with bounded 25000us echo timeout."""

    def __init__(
        self,
        trig_pin=4,
        echo_pin=7,
        timeout_us=25000,
        min_gap_ms=60,
        now_ms_fn=None,
        pulse_fn=None,
    ):
        self.trig_pin = trig_pin
        self.echo_pin = echo_pin
        self.timeout_us = int(timeout_us)
        self.min_gap_ms = int(min_gap_ms)
        self._now_ms = now_ms_fn or _now_ms
        self._pulse_fn = pulse_fn
        self._cached_cm = 42.5
        self._last_ping_ms = -self.min_gap_ms - 1
        self.ping_count = 0

    def inject_cm(self, cm_val):
        self._cached_cm = None if cm_val is None else float(cm_val)

    def distance_cm(self):
        now = self._now_ms()
        if (now - self._last_ping_ms) < self.min_gap_ms:
            return self._cached_cm
        self._last_ping_ms = now
        self.ping_count += 1
        if self._pulse_fn is not None:
            dur_us = self._pulse_fn(self.timeout_us)
            if dur_us is None or dur_us < 0 or dur_us > self.timeout_us:
                self._cached_cm = None
                return None
            self._cached_cm = round((dur_us * 0.0343) / 2.0, 2)
        return self._cached_cm

    def deinit(self):
        pass
