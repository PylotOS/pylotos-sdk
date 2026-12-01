"""High-level `asyncio` Wireless SDK helpers over PylotOS C HAL (`pylotos.wireless`).

MicroPython-compatible zero-copy helpers for:
- `await recv_rf_into(buf)` / `await recv_espnow_into(buf)` cooperative packet reception
- `await poll_nfc_into(uid_buf)` non-blocking ISO14443A tag scanning
- Pure-Python NDEF Text / URI record decoder (`decode_ndef_record`)
- Compact authenticated packet framing with replay counter (`pack_frame` / `unpack_frame`)
"""

import asyncio
import hashlib
import struct

import hal

_URI_PREFIXES = (
    "",
    "http://www.",
    "https://www.",
    "http://",
    "https://",
    "tel:",
    "mailto:",
)


async def recv_rf_into(buf, meta=None, poll_ms=10, timeout_ms=0):
    """Cooperatively wait for a packet on `hal.rf` into pre-allocated `buf` (zero-copy)."""
    elapsed = 0
    while True:
        n = hal.rf.recv_into(buf, meta)
        if n > 0:
            return n
        if timeout_ms > 0 and elapsed >= timeout_ms:
            return 0
        await asyncio.sleep_ms(poll_ms) if hasattr(asyncio, "sleep_ms") else await asyncio.sleep(poll_ms / 1000.0)
        elapsed += poll_ms


async def recv_espnow_into(buf, meta=None, poll_ms=10, timeout_ms=0):
    """Cooperatively wait for an ESP-NOW packet into pre-allocated `buf` (zero-copy)."""
    elapsed = 0
    while True:
        n = hal.espnow.recv_into(buf, meta)
        if n > 0:
            return n
        if timeout_ms > 0 and elapsed >= timeout_ms:
            return 0
        await asyncio.sleep_ms(poll_ms) if hasattr(asyncio, "sleep_ms") else await asyncio.sleep(poll_ms / 1000.0)
        elapsed += poll_ms


async def poll_nfc_into(uid_buf, poll_ms=50, timeout_ms=0):
    """Cooperatively poll `hal.nfc` for an ISO14443A tag UID into `uid_buf`."""
    elapsed = 0
    while True:
        n = hal.nfc.poll_tag_into(uid_buf)
        if n > 0:
            return n
        if timeout_ms > 0 and elapsed >= timeout_ms:
            return 0
        await asyncio.sleep_ms(poll_ms) if hasattr(asyncio, "sleep_ms") else await asyncio.sleep(poll_ms / 1000.0)
        elapsed += poll_ms


def decode_ndef_record(raw):
    """Decode a single short-record NDEF Text (`T`) or URI (`U`) record from `bytes`."""
    if not raw or len(raw) < 4:
        raise ValueError("short NDEF record")
    hdr = raw[0]
    sr = (hdr & 0x10) != 0
    il = (hdr & 0x08) != 0
    type_len = raw[1]
    idx = 2
    if sr:
        pay_len = raw[idx]
        idx += 1
    else:
        if len(raw) < idx + 4:
            raise ValueError("truncated NDEF length")
        pay_len = struct.unpack(">I", raw[idx : idx + 4])[0]
        idx += 4
    id_len = 0
    if il:
        id_len = raw[idx]
        idx += 1
    rtype = bytes(raw[idx : idx + type_len])
    idx += type_len + id_len
    payload = bytes(raw[idx : idx + pay_len])

    if rtype == b"U" and payload:
        code = payload[0]
        prefix = _URI_PREFIXES[code] if code < len(_URI_PREFIXES) else ""
        return {"type": "uri", "value": prefix + payload[1:].decode("utf-8", "replace")}
    if rtype == b"T" and payload:
        lang_len = payload[0] & 0x3F
        lang = payload[1 : 1 + lang_len].decode("utf-8", "replace")
        text = payload[1 + lang_len :].decode("utf-8", "replace")
        return {"type": "text", "lang": lang, "value": text}
    return {"type": "raw", "record_type": rtype, "payload": payload}


def _tag8(key, seq, payload):
    h = hashlib.sha256()
    h.update(bytes(key))
    h.update(struct.pack("<I", seq & 0xFFFFFFFF))
    h.update(bytes(payload))
    return h.digest()[:8]


def pack_frame(key, seq, payload):
    """Wrap `payload` with a 32-bit monotonic sequence number and 64-bit keyed MIC tag."""
    p = bytes(payload)
    hdr = struct.pack("<I", int(seq) & 0xFFFFFFFF)
    return hdr + p + _tag8(key, seq, p)


def unpack_frame(key, frame, min_seq=0):
    """Verify keyed MIC tag and replay counter, returning `(seq, payload_bytes)`."""
    if not frame or len(frame) < 12:
        raise ValueError("short wireless frame")
    seq = struct.unpack("<I", frame[:4])[0]
    payload = bytes(frame[4:-8])
    tag = bytes(frame[-8:])
    if tag != _tag8(key, seq, payload):
        raise ValueError("wireless frame MIC mismatch")
    if seq < min_seq:
        raise ValueError("replayed wireless frame")
    return seq, payload
