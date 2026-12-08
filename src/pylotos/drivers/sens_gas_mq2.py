"""Clean-room MIT MQ-2 ADC gas/smoke sensor driver with non-blocking warmup (<= 4 KiB)."""

import time


def _now_ms():
    return time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.monotonic() * 1000)


class MQ2GasSensor:
    """MQ-2 analog + optional digital comparator gas/smoke reader (non-blocking warmup)."""

    def __init__(self, ao_pin=1, do_pin=None, warmup_s=20, threshold_raw=1800, now_ms_fn=None):
        self.ao_pin = ao_pin
        self.do_pin = do_pin
        self.warmup_s = max(0, int(warmup_s))
        self.threshold_raw = int(threshold_raw)
        self._now_ms = now_ms_fn or _now_ms
        self._start_ms = self._now_ms()
        self._raw = 420
        self._alarm_override = None
        self._adc = None
        if not hasattr(ao_pin, "read"):
            try:
                import machine  # type: ignore

                self._adc = machine.ADC(machine.Pin(int(ao_pin)))
            except Exception:
                self._adc = None
        else:
            self._adc = ao_pin

    def inject(self, raw, alarm=None):
        self._raw = max(0, min(4095, int(raw)))
        self._alarm_override = None if alarm is None else bool(alarm)

    def warmed_up(self):
        if self.warmup_s <= 0:
            return True
        return (self._now_ms() - self._start_ms) >= (self.warmup_s * 1000)

    def read(self):
        raw = self._raw
        if self._adc is not None and hasattr(self._adc, "read"):
            try:
                raw = max(0, min(4095, int(self._adc.read())))
            except Exception:
                pass
        ratio = round(raw / 4095.0, 4)
        ppm_est = round((ratio ** 1.6) * 2000.0, 1)
        if self._alarm_override is not None:
            alarm = self._alarm_override
        elif hasattr(self.do_pin, "value"):
            alarm = not bool(self.do_pin.value())
        else:
            alarm = raw >= self.threshold_raw
        return {
            "raw": raw,
            "ratio": ratio,
            "ppm_est": ppm_est,
            "alarm": bool(alarm),
            "warmed_up": self.warmed_up(),
        }

    def deinit(self):
        self._alarm_override = None
