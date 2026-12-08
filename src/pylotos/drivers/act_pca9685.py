"""Clean-room MIT PCA9685 16-channel 12-bit I2C PWM/servo driver via RigI2CBus (<= 4 KiB)."""


class PCA9685Driver:
    """PCA9685 16-channel I2C PWM controller with All-Off sleep teardown."""

    def __init__(self, bus, addr=0x40, freq_hz=50):
        self.bus = bus
        self.addr = int(addr)
        self._freq_hz = int(freq_hz)
        self._channels = [(0, 0)] * 16
        self._sleeping = False
        self.set_freq(self._freq_hz)

    def _w(self, reg, val):
        try:
            self.bus.writeto_mem(self.addr, reg, bytes((val & 0xFF,)))
        except Exception:
            pass

    def set_freq(self, freq_hz):
        hz = max(24, min(1526, int(freq_hz)))
        self._freq_hz = hz
        prescale = max(3, min(255, int(round(25000000.0 / (4096.0 * hz)) - 1)))
        self._w(0x00, 0x10)
        self._w(0xFE, prescale)
        self._w(0x00, 0x20)
        self._sleeping = False
        return prescale

    def set_pwm(self, channel, on, off):
        ch = int(channel)
        if ch < 0 or ch > 15:
            raise ValueError("PCA9685 channel must be 0..15")
        on_v = int(on) & 0x0FFF
        off_v = int(off) & 0x1FFF
        self._channels[ch] = (on_v, off_v)
        payload = bytes((on_v & 0xFF, (on_v >> 8) & 0xFF, off_v & 0xFF, (off_v >> 8) & 0xFF))
        try:
            self.bus.writeto_mem(self.addr, 0x06 + 4 * ch, payload)
        except Exception:
            pass

    def set_duty(self, channel, frac):
        clamped = max(0.0, min(1.0, float(frac)))
        self.set_pwm(channel, 0, int(clamped * 4095))

    def set_servo_angle(self, channel, deg, min_us=500, max_us=2500):
        clamped = max(0.0, min(180.0, float(deg)))
        us = min_us + (max_us - min_us) * (clamped / 180.0)
        ticks = int(us * 4096.0 * self._freq_hz / 1000000.0)
        self.set_pwm(channel, 0, min(4095, max(0, ticks)))
        return clamped

    def channel_state(self, channel):
        return self._channels[int(channel)]

    def deinit(self):
        for ch in range(16):
            self._channels[ch] = (0, 0x1000)
        self._w(0xFD, 0x10)
        self._w(0x00, 0x10)
        self._sleeping = True
