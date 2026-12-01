"""LoRa SX1262 Zero-Copy Messenger with EU868 1% Duty-Cycle & Replay Guard.

Demonstrates Phase 4W-1 `hal.rf` & `pylotos.wireless`:
- Opening onboard `SX1262` (`heltec_wifi_lora_32_v3`, `lilygo_t_deck`) or runtime `attach()`
- Regional `EU868` band & 1% sliding-window duty-cycle inspection (`hal.rf.duty_info()`)
- Replay-protected authenticated packet framing (`pack_frame` / `unpack_frame`)
- Zero-allocation packet reception into a pre-allocated `bytearray` (`hal.rf.recv_into`)

Run locally:
    pylotos-sim examples/lora_mesh_messenger.py --board heltec_wifi_lora_32_v3 --port 8080
    pylotos-sim examples/lora_mesh_messenger.py --board lilygo_t_deck --port 8080
"""

import hal
import pylotos.ui as ui
from pylotos import wireless

SHARED_KEY = b"pylotos-lora-key"
_rx_buf = bytearray(256)
_rx_meta = {}

st = ui.State(
    freq_mhz=868.1,
    sf=7,
    tx_seq=0,
    rx_seq=0,
    last_msg="(none)",
    rssi=0,
    snr=0,
    duty_rem_s=36.0,
    draft="Hello Mesh!",
)


def _init_radio():
    try:
        hal.rf.open()
    except OSError:
        # Fallback for expansion-port boards (e.g. Cardputer ADV Cap LoRa-1262)
        hal.rf.attach(
            "sx1262",
            port="ext_cap",
            rf_sw_port=0,
            rf_sw_addr=0x43,
            rf_sw_pin=0,
            dio2_sw=False,
        )
    hal.rf.set_region("EU868")
    hal.rf.set_freq(int(st.freq_mhz * 1000000))
    hal.rf.set_power(14)
    hal.rf.set_param("sf", int(st.sf))
    hal.rf.start_rx(0)
    _sync_duty()


def _sync_duty():
    info = hal.rf.duty_info()
    used = int(info.get("used_ms", 0))
    budget = int(info.get("budget_ms", 36000))
    st.duty_rem_s = round(max(0, budget - used) / 1000.0, 1)


def _send_frame():
    seq = st.tx_seq + 1
    frame = wireless.pack_frame(SHARED_KEY, seq, st.draft.encode("utf-8"))
    try:
        hal.rf.send(frame)
        st.tx_seq = seq
        _sync_duty()
        app.notify("TX #{} ({} B)".format(seq, len(frame)), level="ok", icon="wifi")
    except OSError as exc:
        app.notify("TX blocked: {}".format(exc), level="warn", icon="warn")


def _on_sf_change(val):
    hal.rf.set_param("sf", int(val))
    app.toast("LoRa SF{}".format(val))


_init_radio()

app = ui.App(
    "LoRa Mesh",
    state=st,
    screens=[
        ui.Screen(
            "Transceiver",
            icon="wifi",
            children=[
                ui.Grid(
                    cols=2,
                    children=[
                        ui.Metric("RSSI", st.bind("rssi"), unit="dBm", accent="cyan"),
                        ui.Metric("Air Budget", st.bind("duty_rem_s"), unit="s", accent="gold"),
                    ],
                ),
                ui.Card(
                    "Compose & Loopback",
                    children=[
                        ui.KeyValue("Last RX", st.bind("last_msg")),
                        ui.TextField("Message", st.bind("draft")),
                        ui.Select("Spreading", st.bind("sf"), options=[7, 8, 9, 10, 12], on_change=_on_sf_change),
                        ui.Button("Transmit Signed Frame", on_click=_send_frame, shortcut="t"),
                    ],
                ),
            ],
        ),
    ],
)


@app.every(150)
def _poll_rx():
    n = hal.rf.recv_into(_rx_buf, _rx_meta)
    if n <= 0:
        return
    try:
        seq, plain = wireless.unpack_frame(SHARED_KEY, memoryview(_rx_buf)[:n], min_seq=st.rx_seq + 1)
        st.rx_seq = seq
        st.rssi = int(_rx_meta.get("rssi", 0))
        st.snr = int(_rx_meta.get("snr", 0))
        st.last_msg = "#{} {}".format(seq, plain.decode("utf-8", "replace"))
    except ValueError as exc:
        app.notify("Dropped frame: {}".format(exc), level="err", icon="shield")


async def run(cv):
    try:
        await app.run_async(cv)
    finally:
        hal.rf.sleep(True)
