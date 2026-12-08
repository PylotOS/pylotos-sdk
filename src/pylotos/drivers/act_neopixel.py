"""Clean-room MIT NeoPixel / WS2812B LED strip/ring driver with safe clear (<= 4 KiB)."""


class NeoPixelStrip:
    """WS2812B RGB controller with configurable max brightness cap."""

    def __init__(self, pin=4, count=12, max_brightness=0.35, on_telemetry=None):
        self.pin = pin
        self.count = max(1, int(count))
        self.max_brightness = max(0.05, min(1.0, float(max_brightness)))
        self.on_telemetry = on_telemetry
        self._pixels = [(0, 0, 0)] * self.count

    def _scale(self, rgb):
        f = self.max_brightness
        return (
            max(0, min(255, int(rgb[0] * f))),
            max(0, min(255, int(rgb[1] * f))),
            max(0, min(255, int(rgb[2] * f))),
        )

    def fill(self, rgb):
        scaled = self._scale(rgb)
        self._pixels = [scaled] * self.count

    def set_pixel(self, idx, rgb):
        i = int(idx)
        if 0 <= i < self.count:
            self._pixels[i] = self._scale(rgb)

    def write(self):
        if self.on_telemetry is not None:
            self.on_telemetry("neopixel", list(self._pixels))

    def pixels(self):
        return list(self._pixels)

    def deinit(self):
        self._pixels = [(0, 0, 0)] * self.count
        self.write()
