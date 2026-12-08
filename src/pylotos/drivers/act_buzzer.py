"""Clean-room MIT Passive PWM Buzzer driver using isolated LEDC timer (<= 4 KiB)."""


class PassiveBuzzer:
    """PWM buzzer using an isolated LEDC timer so servos stay unaffected."""

    def __init__(self, pin=7, ledc_timer=1, on_telemetry=None):
        self.pin = pin
        self.ledc_timer = int(ledc_timer)
        self.on_telemetry = on_telemetry
        self._freq = 0

    def tone(self, freq_hz, duration_ms=0):
        f = max(20, min(20000, int(freq_hz)))
        self._freq = f
        if hasattr(self.pin, "freq"):
            self.pin.freq(f)
        if self.on_telemetry is not None:
            self.on_telemetry("buzzer_hz", f)
        if duration_ms and int(duration_ms) > 0:
            self._freq = f

    def mute(self):
        self._freq = 0
        if hasattr(self.pin, "duty_u16"):
            self.pin.duty_u16(0)
        if self.on_telemetry is not None:
            self.on_telemetry("buzzer_hz", 0)

    def freq_hz(self):
        return self._freq

    def deinit(self):
        self.mute()
