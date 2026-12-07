"""Tests for simulated Remote ICD hardware inspection in `pylotos-sim`."""

from __future__ import annotations

import sys

import pytest

from pylotos_sim.mock_hal import install_sim


def test_sim_icd_gpio_adc_i2c_and_tasks() -> None:
    """Simulated HAL exposes non-intrusive GPIO snapshot, pin guard, ADC, I2C regs, and tasks."""
    install_sim("m5stack_cardputer_adv")
    hal = sys.modules["hal"]

    snap = hal.gpio_snapshot()
    assert snap["max_gpio"] == 49
    assert len(snap["pins"]) == 49

    # Expansion pin (GPIO 1) is writable and ADC-readable
    assert hal.gpio_mode(1, "out") is True
    assert hal.gpio_write(1, 1) is True
    assert hal.adc_read_mv(1) == 3280

    # System pin (GPIO 0) is strictly protected
    with pytest.raises(ValueError, match="system-reserved"):
        hal.gpio_write(0, 1)

    # I2C memory read/write round-trip
    assert 0x34 in hal.i2c_scan(0)
    hal.i2c_writeto_mem(0, 0x34, 0x20, b"\xde\xad")
    assert hal.i2c_readfrom_mem(0, 0x34, 0x20, 2) == b"\xde\xad"

    tasks = hal.tasks_info()
    assert any(t["name"] == "mp_task" for t in tasks)
