"""Clean-room MIT 50Hz PWM Servo driver with safe teardown (<= 4 KiB)."""


class ServoPWM:
    """SG90 / MG996R 50Hz servo actuator with bounded angle and safe-off deinit."""

    def __init__(self, pin=4, ledc_timer=0, min_us=500, max_us=2500, on_telemetry=None):
        self.pin = pin
        self.ledc_timer = int(ledc_timer)
        self.min_us = int(min_us)
        self.max_us = int(max_us)
        self.on_telemetry = on_telemetry
        self._angle = 90.0
        self._pwm = None
        self._active = True

    def angle(self, deg):
        clamped = max(0.0, min(180.0, float(deg)))
        self._angle = clamped
        pulse_us = self.min_us + (self.max_us - self.min_us) * (clamped / 180.0)
        if hasattr(self.pin, "duty_ns"):
            self.pin.duty_ns(int(pulse_us * 1000))
        if self.on_telemetry is not None:
            self.on_telemetry("servo_angle", clamped)
        return clamped

    def current_angle(self):
        return self._angle

    def deinit(self):
        self._active = False
        if hasattr(self.pin, "duty_ns"):
            try:
                self.pin.duty_ns(0)
            except Exception:
                pass
        if self.on_telemetry is not None:
            self.on_telemetry("servo_off", 0.0)
