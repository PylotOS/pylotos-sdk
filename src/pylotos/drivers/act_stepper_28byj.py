"""Clean-room MIT 28BYJ-48 ULN2003 4-phase stepper motor driver with safe-off deinit (<= 4 KiB)."""

import time

_HALF_STEPS = (
    (1, 0, 0, 0),
    (1, 1, 0, 0),
    (0, 1, 0, 0),
    (0, 1, 1, 0),
    (0, 0, 1, 0),
    (0, 0, 1, 1),
    (0, 0, 0, 1),
    (1, 0, 0, 1),
)


def _make_out(pin):
    if hasattr(pin, "value"):
        return pin
    try:
        import machine  # type: ignore

        return machine.Pin(int(pin), machine.Pin.OUT)
    except Exception:
        return None


def _sleep_ms(ms):
    if ms <= 0:
        return
    if hasattr(time, "sleep_ms"):
        time.sleep_ms(ms)
    else:
        time.sleep(ms / 1000.0)


class Stepper28BYJ48:
    """28BYJ-48 + ULN2003 half-step stepper controller (4096 half-steps per revolution)."""

    def __init__(self, in1=4, in2=5, in3=6, in4=7, on_telemetry=None):
        self._raw_pins = (in1, in2, in3, in4)
        self._pins = [_make_out(p) for p in self._raw_pins]
        self.on_telemetry = on_telemetry
        self._phase = 0
        self._pos = 0
        self._coils = (0, 0, 0, 0)
        self.release()

    def _apply(self, pat):
        self._coils = tuple(pat)
        for idx in range(4):
            pin = self._pins[idx]
            if pin is not None:
                pin.value(pat[idx])

    def step(self, steps, delay_ms=2):
        n = int(steps)
        direction = 1 if n >= 0 else -1
        for _ in range(abs(n)):
            self._phase = (self._phase + direction) & 7
            self._apply(_HALF_STEPS[self._phase])
            self._pos += direction
            _sleep_ms(int(delay_ms))
        if self.on_telemetry is not None:
            self.on_telemetry("stepper_pos", self._pos)
        return self._pos

    def position(self):
        return self._pos

    def coils(self):
        return self._coils

    def release(self):
        self._apply((0, 0, 0, 0))
        if self.on_telemetry is not None:
            self.on_telemetry("stepper_coils", 0)

    def deinit(self):
        self.release()
