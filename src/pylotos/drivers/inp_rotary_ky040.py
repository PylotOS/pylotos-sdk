"""Clean-room MIT KY-040 Rotary Encoder driver: Gray-code IRQ + 30ms switch debounce (<= 4 KiB)."""

import time

# 16-entry state transition LUT keyed by (prev_ab << 2) | curr_ab
_QUAD_LUT = (0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0)


def _ticks_ms():
    return time.ticks_ms() if hasattr(time, "ticks_ms") else int(time.monotonic() * 1000)


class RotaryKY040:
    """Quadrature encoder reader using Pin IRQs when present and Gray LUT."""

    def __init__(self, clk_pin=1, dt_pin=2, sw_pin=None, debounce_ms=30, now_ms_fn=None):
        self.clk_pin = clk_pin
        self.dt_pin = dt_pin
        self.sw_pin = sw_pin
        self.debounce_ms = int(debounce_ms)
        self._now_ms = now_ms_fn or _ticks_ms
        self._value = 0
        self._pressed = False
        self._last_btn_ms = -1000
        self._prev_ab = 0b11
        self._irqs = []
        self._init_hw()

    def _init_hw(self):
        for pin_obj in (self.clk_pin, self.dt_pin):
            if hasattr(pin_obj, "irq") and hasattr(pin_obj, "value"):
                irq = pin_obj.irq(handler=lambda _p: self._irq_cb())
                self._irqs.append((pin_obj, irq))

    def _irq_cb(self):
        if hasattr(self.clk_pin, "value") and hasattr(self.dt_pin, "value"):
            self.handle_edges(int(bool(self.clk_pin.value())), int(bool(self.dt_pin.value())))

    def handle_edges(self, clk_val, dt_val):
        curr = ((1 if clk_val else 0) << 1) | (1 if dt_val else 0)
        trans = ((self._prev_ab & 3) << 2) | curr
        self._value += _QUAD_LUT[trans]
        self._prev_ab = curr
        return self._value

    def inject_step(self, delta):
        self._value += int(delta)
        return self._value

    def inject_button(self, state, now_ms=None):
        now = self._now_ms() if now_ms is None else int(now_ms)
        if now - self._last_btn_ms < self.debounce_ms:
            return self._pressed
        self._pressed = bool(state)
        self._last_btn_ms = now
        return self._pressed

    def value(self):
        return self._value

    def reset(self, v=0):
        self._value = int(v)

    def pressed(self):
        if hasattr(self.sw_pin, "value"):
            return not bool(self.sw_pin.value())
        return self._pressed

    def deinit(self):
        for pin_obj, _irq in self._irqs:
            try:
                pin_obj.irq(handler=None)
            except Exception:
                pass
        self._irqs.clear()
