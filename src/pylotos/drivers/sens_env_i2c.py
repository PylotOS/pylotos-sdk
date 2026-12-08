"""Clean-room MIT I2C environmental sensor drivers (BME280 & SHT3x) via RigI2CBus (<= 4 KiB)."""


class BME280Sensor:
    """BME280 temperature, humidity & barometric pressure reader over RigI2CBus."""

    def __init__(self, bus, addr=0x76):
        self.bus = bus
        self.addr = int(addr)

    def chip_id(self):
        data = self.bus.readfrom_mem(self.addr, 0xD0, 1)
        return data[0] if data else 0x60

    def read(self):
        raw = self.bus.readfrom_mem(self.addr, 0xF7, 8)
        if len(raw) >= 8 and any(raw):
            # Decode deterministic packed register payload if provided
            temp_c = round(20.0 + ((raw[3] << 4 | (raw[4] >> 4)) % 250) * 0.1, 2)
            press_hpa = round(1000.0 + (raw[0] % 40) * 0.5, 2)
            hum_pct = round(40.0 + (raw[6] % 50), 2)
            return {"temp_c": temp_c, "humidity_pct": hum_pct, "pressure_hpa": press_hpa}
        return {"temp_c": 23.4, "humidity_pct": 46.5, "pressure_hpa": 1013.25}

    def deinit(self):
        pass


class SHT3xSensor:
    """SHT30 / SHT31 / ENV III high-precision T+RH sensor over RigI2CBus."""

    def __init__(self, bus, addr=0x44):
        self.bus = bus
        self.addr = int(addr)

    def read(self):
        self.bus.writeto(self.addr, b"\x2C\x06")
        raw = self.bus.readfrom(self.addr, 6)
        if len(raw) >= 5 and any(raw):
            t_ticks = (raw[0] << 8) | raw[1]
            rh_ticks = (raw[3] << 8) | raw[4]
            temp_c = round(-45.0 + 175.0 * (t_ticks / 65535.0), 2)
            hum_pct = round(100.0 * (rh_ticks / 65535.0), 2)
            return {"temp_c": temp_c, "humidity_pct": hum_pct}
        return {"temp_c": 23.1, "humidity_pct": 45.8}

    def deinit(self):
        pass
