"""Clean-room MIT Relay actuator driver with safe-off teardown (<= 4 KiB)."""


class RelayActuator:
    """Digital relay output forcing OFF on deinit."""

    def __init__(self, pin=4, active_high=True, on_telemetry=None):
        self.pin = pin
        self.active_high = bool(active_high)
        self.on_telemetry = on_telemetry
        self._state = False

    def _drive(self, val):
        self._state = bool(val)
        raw = (1 if self._state else 0) if self.active_high else (0 if self._state else 1)
        if hasattr(self.pin, "value"):
            self.pin.value(raw)
        if self.on_telemetry is not None:
            self.on_telemetry("relay", self._state)

    def on(self):
        self._drive(True)

    def off(self):
        self._drive(False)

    def state(self):
        return self._state

    def deinit(self):
        self.off()
