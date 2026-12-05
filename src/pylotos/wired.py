"""High-level `asyncio` Wired Network & Industrial Fieldbus SDK helpers (`pylotos.wired`).

MicroPython-compatible zero-copy helpers for:
- `await recv_can_into(buf, timeout_ms)` cooperative `hal.can` frame reception
- `await read_rs485_into(buf, timeout_ms)` cooperative `hal.rs485` half-duplex reception
- `pack_dmx512_frame(channels)` ANSI E1.11 DMX512 slot frame builder (`0x00` start code + up to 512 slots)
- `decode_obd2_pid(data)` SAE J1979 Mode `0x01` PID decoder (RPM, speed, coolant temp, throttle, load)
- `format_can_frame(arb_id, data, extended=False)` human-readable candump formatter
"""

import asyncio

import hal


async def _poll_into(fn, buf, poll_ms, timeout_ms, empty=0):
    elapsed = 0
    while True:
        res = fn(buf, 0)
        if res is not None and (empty is None or res > 0):
            return res
        if timeout_ms > 0 and elapsed >= timeout_ms:
            return empty
        if hasattr(asyncio, "sleep_ms"):
            await asyncio.sleep_ms(poll_ms)
        else:
            await asyncio.sleep(poll_ms / 1000.0)
        elapsed += poll_ms


async def recv_can_into(buf, poll_ms=5, timeout_ms=0):
    """Cooperatively wait for a CAN/TWAI frame on `hal.can` into pre-allocated `buf` (zero-copy)."""
    return await _poll_into(hal.can.recv_into, buf, poll_ms, timeout_ms, None)


async def read_rs485_into(buf, poll_ms=5, timeout_ms=0):
    """Cooperatively wait for bytes on `hal.rs485` into pre-allocated `buf` (zero-copy)."""
    return await _poll_into(hal.rs485.read_into, buf, poll_ms, timeout_ms, 0)


def pack_dmx512_frame(channels, start_code=0x00):
    """Build a valid DMX512 payload (`start_code` + up to 512 clamped 0..255 channel slots)."""
    n = len(channels)
    if n > 512:
        n = 512
    out = bytearray(1 + n)
    out[0] = int(start_code) & 0xFF
    for i in range(n):
        v = int(channels[i])
        if v < 0:
            v = 0
        elif v > 255:
            v = 255
        out[1 + i] = v
    return bytes(out)


_OBD2_PIDS = {
    0x0C: ("engine_rpm", "rpm", 1, 4, 0, True),
    0x0D: ("vehicle_speed", "km/h", 1, 1, 0, False),
    0x05: ("coolant_temp", "C", 1, 1, -40, False),
    0x11: ("throttle_pct", "%", 100, 255, 0, False),
    0x04: ("engine_load", "%", 100, 255, 0, False),
}


def decode_obd2_pid(data):
    """Decode an SAE J1979 OBD-II Mode 0x01 response frame (`[len, 0x41, pid, A, B, ...]`)."""
    if not data or len(data) < 4:
        raise ValueError("short OBD-II frame")
    if data[1] != 0x41:
        raise ValueError("not OBD-II mode 0x01 response")
    pid = data[2]
    a = data[3]
    b = data[4] if len(data) > 4 else 0
    name, unit, mul, div, off, two = _OBD2_PIDS.get(pid, ("raw", "", 1, 1, 0, False))
    raw = ((a << 8) | b) if two else a
    return {"pid": pid, "name": name, "value": (raw * mul) // div + off, "unit": unit}


def format_can_frame(arb_id, data, extended=False):
    """Format a CAN frame as a compact `candump`-style string."""
    id_str = "%08X" % (int(arb_id) & 0x1FFFFFFF) if extended else "%03X" % (int(arb_id) & 0x7FF)
    hex_bytes = " ".join("%02X" % b for b in data)
    return "%s [%d] %s" % (id_str, len(data), hex_bytes)
