# PylotOS Developer SDK (`pylotos-sdk`)

Official MicroPython UI/UX & Dashboard library (`pylotos.ui`), IDE type stubs (`hal`, `sys_web`, `sys_ota`, `pylotos.*`), PC simulator (`pylotos-sim`), and responsive 2B-2 Web Dashboard renderer for **[PylotOS](https://github.com/PylotOS/pylotos)**.

Write your application **once** in clean, declarative MicroPython and get a consistent **PylotOS 2B-2 Aviator** experience across:

- **8 Display Archetypes:** Headless (`0×0`), Micro 1-bit OLED (`72×40`), OLED (`128×64`), Square TFT (`128×128`), Portrait TFT (`135×240`), **Round TFT (`240×240` GC9A01)** with chord-safe bounds, Wide Compact TFT (`240×135`..`320×172`), and Standard TFT (`320×240`).
- **6 Input Modes:** 1-Button (`1×` next, `Hold` OK/edit, `2×` back, `3×` home), 2–3 Buttons, Rotary Encoder, Physical QWERTY + Trackball, Capacitive/Resistive Touchscreen (Tap, Drag Slider, Scroll, Swipe Tabs + Touch Keypad), and Desktop / Tablet / Mobile Browsers (`:80` / `:443` + `:8266`).

## Install for VS Code / PyCharm / Cursor

```bash
pip install git+https://github.com/PylotOS/pylotos-sdk.git
```

This gives your IDE:
1. Full IntelliSense / Pylance autocomplete for `import pylotos.ui as ui`, `import hal`, `import sys_web`, and `from pylotos import app_config, bus`.
2. Local `pylotos-sim` browser preview and `pylotos_sim.install_sim(board_id)` pytest harness.

## Quick Example

```python
import pylotos.ui as ui

st = ui.State(temp=22.4, target=22.0, heat=True, mode="Auto", hist=[21.5, 22.0, 22.4])
app = ui.App("Thermostat", state=st, screens=[
    ui.Screen("Overview", children=[
        ui.Grid(cols=2, children=[
            ui.Metric("Room", st.bind("temp"), unit="C", accent="cyan"),
            ui.Gauge("Target", st.bind("target"), min=16, max=30, unit="C", accent="gold"),
        ]),
        ui.Sparkline("Trend", st.bind("hist"), unit="C"),
        ui.Card("Control", children=[
            ui.Switch("Heating", st.bind("heat")),
            ui.Slider("Target", st.bind("target"), min=16, max=30, step=0.5, unit="C"),
            ui.Select("Mode", st.bind("mode"), options=["Auto", "Eco", "Comfort"]),
            ui.Button("Boost", on_click=lambda: app.toast("Boost enabled!")),
        ]),
    ]),
])

async def run(cv):
    await app.run_async(cv)
```

Preview locally on your PC before deploying:

```bash
pylotos-sim examples/smart_thermostat.py --board m5stack_dial --port 8080
```

## Firmware Integration

`PylotOS/pylotos` includes this repository as a git submodule (`libs/pylotos-sdk`) and freezes **only** `src/pylotos/ui/` into firmware ROM (`0 bytes` of flash used by PC simulator or `.pyi` stubs).
