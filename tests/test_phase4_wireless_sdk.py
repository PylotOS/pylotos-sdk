"""Phase 4 SDK tests: hal.pyi stubs, pylotos.wireless async/NDEF/framing, and pylotos_sim mocks."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

import pytest

from pylotos_sim.mock_hal import install_sim

SDK_ROOT = Path(__file__).resolve().parents[1]


def test_hal_pyi_contains_all_phase4_wireless_and_ecosystem_stubs() -> None:
    """Ensure hal.pyi parses cleanly and declares all Phase 4 subsystems and functions."""
    pyi = SDK_ROOT / "src" / "hal.pyi"
    tree = ast.parse(pyi.read_text(encoding="utf-8"), filename=str(pyi))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    for expected in (
        "net",
        "ble",
        "espnow",
        "rf",
        "nfc",
        "ir",
        "gnss",
        "ieee802154",
        "wireless_reset_app_handles",
        "audio_open",
        "audio_write",
        "audio_read_into",
        "audio_close",
        "ulp_info",
        "ulp_load",
        "ulp_run",
        "usb_info",
        "can_init",
        "can_send",
        "can_recv_into",
        "can",
        "rs485",
        "wired_reset_app_handles",
    ):
        assert expected in names, f"Missing {expected} in hal.pyi"


def test_wireless_and_wired_modules_micropython_ast_compatibility() -> None:
    """Ensure src/pylotos/wireless.py and wired.py contain zero CPython-only imports or methods."""
    for mod_name in ("wireless.py", "wired.py"):
        src = (SDK_ROOT / "src" / "pylotos" / mod_name).read_text(encoding="utf-8")
        assert "from __future__ import" not in src
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                assert node.attr not in ("removeprefix", "removesuffix", "isascii")


def test_pylotos_sim_wireless_loopback_ndef_and_crypto() -> None:
    """Verify pylotos-sim Phase 4 wireless loopback, NDEF decode, keyed framing, and audio/ULP."""
    env = install_sim("heltec_wifi_lora_32_v3")
    import hal
    from pylotos import wireless

    # EU868 regulatory check + zero-copy RF loopback
    hal.rf.open()
    hal.rf.set_region("EU868")
    with pytest.raises(OSError):
        hal.rf.set_freq(915000000)
    assert hal.rf.set_freq(868300000) is True
    assert hal.rf.send(b"hello-lora") == 10

    rx_buf = bytearray(32)
    meta: dict = {}
    n = asyncio.run(wireless.recv_rf_into(rx_buf, meta=meta, poll_ms=1, timeout_ms=50))
    assert n == 10 and bytes(rx_buf[:n]) == b"hello-lora"
    assert meta["rssi"] == -42 and meta["snr"] == 9

    # ESP-NOW loopback
    hal.espnow.open()
    hal.espnow.send(b"\x02\x50\x59\x4c\x4f\x54", b"ping")
    en_meta: dict = {}
    en_n = asyncio.run(wireless.recv_espnow_into(rx_buf, meta=en_meta, poll_ms=1, timeout_ms=50))
    assert en_n == 4 and bytes(rx_buf[:4]) == b"ping"

    # NFC async tag poll
    uid = bytearray(8)
    ulen = asyncio.run(wireless.poll_nfc_into(uid, poll_ms=1, timeout_ms=50))
    assert ulen == 4 and bytes(uid[:4]) == b"\x04\xab\xcd\x12"

    # NDEF URI & Text decoding
    uri_rec = bytes([0xD1, 0x01, 12, ord("U"), 0x04]) + b"pylotos.org"
    assert wireless.decode_ndef_record(uri_rec) == {"type": "uri", "value": "https://pylotos.org"}
    txt_rec = bytes([0xD1, 0x01, 8, ord("T"), 0x02]) + b"enHello"
    assert wireless.decode_ndef_record(txt_rec) == {"type": "text", "lang": "en", "value": "Hello"}

    # Keyed replay-protected LoRa/ESP-NOW framing
    key = b"0123456789abcdef"
    framed = wireless.pack_frame(key, 42, b"telemetry")
    seq, plain = wireless.unpack_frame(key, framed, min_seq=40)
    assert seq == 42 and plain == b"telemetry"
    with pytest.raises(ValueError, match="replayed"):
        wireless.unpack_frame(key, framed, min_seq=43)
    tampered = bytearray(framed)
    tampered[5] ^= 0xFF
    with pytest.raises(ValueError, match="MIC mismatch"):
        wireless.unpack_frame(key, bytes(tampered))

    # Audio, ULP shared RAM, soft-reset cleanup
    assert hal.audio_open(16000, 1, False, 75) is True
    assert hal.audio_write(b"\x00\x01" * 16) == 32
    assert hal.audio_close() is True
    hal.ulp_write_shared(3, 0xCAFEBABE)
    assert hal.ulp_read_shared(3) == 0xCAFEBABE
    assert hal.wireless_reset_app_handles() >= 2
    assert env.wireless["app_handles"] == 0  # type: ignore[attr-defined]


def test_pylotos_sim_wired_failover_can_filter_rs485_dmx_and_obd2() -> None:
    """Verify wired Ethernet/USB-NCM failover, CAN acceptance filter, RS-485 DMX512 & OBD-II helpers."""
    install_sim("m5stack_cores3")
    import hal
    from pylotos import wired

    # Multi-interface priority & hot-plug failover (`eth_spi` 100 > `usb_ncm` 80 > `wifi_sta` 50)
    assert hal.net.active_route() == "wifi_sta"
    assert hal.net.attach_eth("w5500", port="mbus", cs=5) is True
    assert hal.net.active_route() == "eth_spi"
    assert hal.net.attach_usb_ncm() is True
    assert hal.net.active_route() == "eth_spi"
    assert hal.net.detach_eth() is True
    assert hal.net.active_route() == "usb_ncm"

    # Bridge interface access policy & static IP
    assert hal.net.set_bridge_ifaces(["eth_spi", "usb_ncm"]) is True
    ifaces = hal.net.interfaces()
    assert ifaces["usb_ncm"]["bridge_allowed"] is True
    assert ifaces["wifi_sta"]["bridge_allowed"] is False
    assert hal.net.set_static_ip("usb_ncm", "192.168.7.5", "255.255.255.0", "192.168.7.1") is True
    assert hal.net.interfaces()["usb_ncm"]["ip"] == "192.168.7.5"

    # Unified hal.can + acceptance filter + OBD-II Mode 0x01 decoding
    assert hal.can.open("twai", tx=2, rx=1, bitrate=500000) is True
    assert hal.can.set_filter(0x7E8, 0x7F8) is True
    assert hal.can.send(0x123, b"\x01\x02") is True  # filtered out
    assert hal.can.send(0x7E8, bytes((4, 0x41, 0x0C, 0x1F, 0x40, 0, 0, 0))) is True
    buf = bytearray(64)
    res = asyncio.run(wired.recv_can_into(buf, poll_ms=1, timeout_ms=50))
    assert res is not None
    arb_id, n, ext = res
    assert arb_id == 0x7E8 and n == 8 and ext is False
    assert wired.decode_obd2_pid(buf[:n]) == {"pid": 0x0C, "name": "engine_rpm", "value": 2000, "unit": "rpm"}
    assert wired.format_can_frame(0x7E8, b"\x04\x41") == "7E8 [2] 04 41"

    # Hardware DE/RE RS-485 + ANSI E1.11 DMX512 framing
    assert hal.rs485.open(uart=1, tx=17, rx=16, de=21, baudrate=250000, stop_bits=2) is True
    dmx = wired.pack_dmx512_frame([255, 128, -5, 999])
    assert dmx == bytes((0x00, 255, 128, 0, 255))
    assert hal.rs485.tx_break(92, 12) is True
    assert hal.rs485.write(dmx, 50) == 5
    rx485 = bytearray(16)
    got = asyncio.run(wired.read_rs485_into(rx485, poll_ms=1, timeout_ms=50))
    assert got == 5 and bytes(rx485[:5]) == dmx

    # Soft-reset releases HAL_OWNER_APP (can + rs485), while HAL_OWNER_OS (net) stays alive
    assert hal.wired_reset_app_handles() == 2
    assert hal.can.stats()["active"] is False
    assert hal.rs485.stats()["active"] is False
    assert hal.net.active_route() == "usb_ncm"
