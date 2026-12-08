"""Clean-room MIT analog joystick and navigation button input drivers (<= 4 KiB)."""


class AnalogJoystick:
    """KY-023 XY ADC1 + Push button reader."""

    def __init__(self, vrx_pin=1, vry_pin=2, sw_pin=4):
        self.vrx_pin = vrx_pin
        self.vry_pin = vry_pin
        self.sw_pin = sw_pin
        self._x = 0.5
        self._y = 0.5
        self._pressed = False

    def inject(self, x, y, pressed=False):
        self._x = max(0.0, min(1.0, float(x)))
        self._y = max(0.0, min(1.0, float(y)))
        self._pressed = bool(pressed)

    def read(self):
        x = self._x
        y = self._y
        if hasattr(self.vrx_pin, "read"):
            x = max(0.0, min(1.0, float(self.vrx_pin.read()) / 4095.0))
        if hasattr(self.vry_pin, "read"):
            y = max(0.0, min(1.0, float(self.vry_pin.read()) / 4095.0))
        btn = (not bool(self.sw_pin.value())) if hasattr(self.sw_pin, "value") else self._pressed
        return (x, y, btn)

    def deinit(self):
        self._pressed = False


class NavButtons:
    """Digital tactile button / 5-way navigation switch helper."""

    def __init__(self, pins=None):
        self.pins = dict(pins or {})
        self._state = {k: False for k in self.pins}

    def inject(self, name, pressed):
        self._state[str(name)] = bool(pressed)

    def read(self):
        out = {}
        for k, pin in self.pins.items():
            if hasattr(pin, "value"):
                out[k] = not bool(pin.value())
            else:
                out[k] = bool(self._state.get(k, False))
        return out

    def deinit(self):
        self._state.clear()
