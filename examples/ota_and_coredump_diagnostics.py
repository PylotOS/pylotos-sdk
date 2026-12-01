"""Asymmetric Recovery-OTA (`asym-v1`) & Flash ELF Core Dump Diagnostics.

Demonstrates Phase 1 & Phase 2A OS resilience APIs:
- Inspecting `sys_ota.status()` (`ota_schema`, `running_partition`, `boot_confirmed`, `boot_fails`)
- Inspecting Flash ELF Core Dump (`0x13000`) status via `hal.coredump_info()` & `coredump_erase()`
- Checking microSD offline recovery readiness (`hal.sd_info()`)

Run locally:
    pylotos-sim examples/ota_and_coredump_diagnostics.py --board m5stack_cardputer_adv --port 8080
"""

import hal
import pylotos.ui as ui
import sys_ota

st = ui.State(
    schema="asym-v1",
    slot="ota_0",
    confirmed="YES",
    boot_fails=0,
    cd_state="CLEAN",
    sd_ready="NO",
)


def _refresh():
    ota = sys_ota.status()
    st.schema = str(ota.get("ota_schema", "asym-v1"))
    st.slot = str(ota.get("running_partition", "ota_0"))
    st.confirmed = "YES" if ota.get("boot_confirmed", True) else "PENDING"
    st.boot_fails = int(ota.get("boot_fails", 0))

    cd = hal.coredump_info()
    if cd.get("present"):
        st.cd_state = "ELF ({} B)".format(cd.get("size", 0))
    else:
        st.cd_state = "CLEAN"

    sd = hal.sd_info()
    st.sd_ready = "MOUNTED" if sd.get("mounted") else "ABSENT"


def _confirm_now():
    sys_ota.confirm_boot()
    _refresh()
    app.notify("Boot health confirmed (ota_0)", level="ok", icon="check")


def _clear_coredump():
    hal.coredump_erase()
    _refresh()
    app.notify("Flash coredump partition erased", level="info", icon="shield")


_refresh()

app = ui.App(
    "OTA & Crash Diag",
    state=st,
    screens=[
        ui.Screen(
            "Asym-OTA",
            icon="cloud",
            children=[
                ui.StatusBadge(
                    "Boot Gate",
                    st.bind("confirmed"),
                    tone=lambda: "ok" if st.confirmed == "YES" else "warn",
                ),
                ui.Card(
                    "Partition State",
                    children=[
                        ui.KeyValue("Schema", st.bind("schema")),
                        ui.KeyValue("Active Slot", st.bind("slot")),
                        ui.KeyValue("Boot Fails", st.bind("boot_fails")),
                        ui.KeyValue("SD Recovery", st.bind("sd_ready")),
                        ui.Button("Confirm Boot Health", on_click=_confirm_now, shortcut="c"),
                    ],
                ),
            ],
        ),
        ui.Screen(
            "CoreDump",
            icon="shield",
            children=[
                ui.StatusBadge(
                    "0x13000 ELF",
                    st.bind("cd_state"),
                    tone=lambda: "ok" if st.cd_state == "CLEAN" else "err",
                ),
                ui.Card(
                    "Crash Partition (52 KiB)",
                    children=[
                        ui.Button("Refresh Status", on_click=_refresh, shortcut="r"),
                        ui.Button("Erase CoreDump", on_click=_clear_coredump, shortcut="e"),
                    ],
                ),
            ],
        ),
    ],
)


async def run(cv):
    await app.run_async(cv)
