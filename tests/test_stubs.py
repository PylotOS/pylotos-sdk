"""Verify C-module `.pyi` type stubs parse cleanly and cover all PylotOS Phase 2A exports."""

from __future__ import annotations

import ast
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"


def _stub_functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}


def test_hal_pyi_complete() -> None:
    funcs = _stub_functions(SRC_DIR / "hal.pyi")
    required = {
        "board_info", "has_cap", "describe", "mem_info", "bus_info", "buf_hash",
        "display_info", "display_backlight", "display_sleep", "display_fill", "display_blit",
        "display_stream", "display_emit_frame", "display_emit_snap", "display_encode_rle",
        "boot_splash", "boot_splash_progress",
        "power_status", "power_off", "vibrate", "power_vibrate", "power_set_charge_ma",
        "pm_configure", "pm_locks", "light_sleep", "deep_sleep",
        "i2c_init", "i2c_recover", "i2c_scan", "i2c_writeto", "i2c_readfrom",
        "i2c_writeto_mem", "i2c_readfrom_mem",
        "input_poll", "input_matrix", "input_info", "boot_btn_pressed", "beep",
        "nvs_get_str", "nvs_set_str", "nvs_erase",
        "sd_init", "sd_deinit", "sd_info", "sd_readblocks", "sd_writeblocks",
        "mdns_start", "mdns_stop",
        "coredump_info", "coredump_read", "coredump_erase",
    }
    assert required <= funcs, f"Missing hal.pyi stubs: {sorted(required - funcs)}"


def test_sys_ota_pyi_complete() -> None:
    funcs = _stub_functions(SRC_DIR / "sys_ota.pyi")
    required = {
        "status", "confirm_boot", "rollback", "boot_fail_inc", "boot_fail_clear",
        "stage_pull", "stage_push", "update_recovery",
        "flash_recovery_begin", "flash_recovery_write", "flash_recovery_finish", "flash_recovery_abort",
        "http_get",
    }
    assert required <= funcs, f"Missing sys_ota.pyi stubs: {sorted(required - funcs)}"


def test_sys_web_pyi_complete() -> None:
    funcs = _stub_functions(SRC_DIR / "sys_web.pyi")
    required = {
        "start", "stop", "status",
        "admin_start", "admin_stop", "admin_poll_req", "admin_reply",
        "ssh_start", "ssh_stop", "ssh_status", "ssh_connected",
        "ssh_read", "ssh_write", "ssh_win_size", "ssh_close_session",
        "publish_ui", "poll_event",
        "generate_self_signed", "install_cert",
        "acme_configure", "acme_renew_now", "acme_status",
    }
    assert required <= funcs, f"Missing sys_web.pyi stubs: {sorted(required - funcs)}"
