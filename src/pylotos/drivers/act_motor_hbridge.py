"""Clean-room MIT L298N / dual H-bridge DC motor driver with safe-off deinit (<= 4 KiB)."""


def _make_out(pin):
    if pin is None:
        return None
    if hasattr(pin, "value"):
        return pin
    try:
        import machine  # type: ignore

        return machine.Pin(int(pin), machine.Pin.OUT)
    except Exception:
        return None


class HBridgeMotor:
    """IN1/IN2 + optional ENA PWM DC motor driver supporting -100..+100% drive and active brake."""

    def __init__(self, in1=4, in2=5, ena=None, ledc_timer=2, on_telemetry=None):
        self.ledc_timer = int(ledc_timer)
        self.on_telemetry = on_telemetry
        self._in1 = _make_out(in1)
        self._in2 = _make_out(in2)
        self._ena = ena
        self._pwm = None
        if hasattr(ena, "duty_u16") or hasattr(ena, "duty"):
            self._pwm = ena
        elif ena is not None:
            try:
                import machine  # type: ignore

                self._pwm = machine.PWM(machine.Pin(int(ena)), freq=1000)
            except Exception:
                self._pwm = None
        self._speed = 0
        self._braking = False
        self.stop(brake=False)

    def _set_in(self, a, b):
        if self._in1 is not None:
            self._in1.value(a)
        if self._in2 is not None:
            self._in2.value(b)

    def _set_duty_pct(self, pct):
        if self._pwm is None:
            return
        if hasattr(self._pwm, "duty_u16"):
            self._pwm.duty_u16(int(65535 * pct / 100))
        elif hasattr(self._pwm, "duty"):
            self._pwm.duty(int(1023 * pct / 100))

    def drive(self, speed_pct):
        clamped = max(-100, min(100, int(speed_pct)))
        self._speed = clamped
        self._braking = False
        if clamped > 0:
            self._set_in(1, 0)
            self._set_duty_pct(clamped)
        elif clamped < 0:
            self._set_in(0, 1)
            self._set_duty_pct(-clamped)
        else:
            self._set_in(0, 0)
            self._set_duty_pct(0)
        if self.on_telemetry is not None:
            self.on_telemetry("motor_speed", clamped)
        return clamped

    def stop(self, brake=False):
        self._speed = 0
        self._braking = bool(brake)
        if brake:
            self._set_in(1, 1)
            self._set_duty_pct(100)
        else:
            self._set_in(0, 0)
            self._set_duty_pct(0)
        if self.on_telemetry is not None:
            self.on_telemetry("motor_speed", 0)

    def speed(self):
        return self._speed

    def deinit(self):
        self.stop(brake=False)
        if self._pwm is not None and hasattr(self._pwm, "deinit"):
            try:
                self._pwm.deinit()
            except Exception:
                pass
