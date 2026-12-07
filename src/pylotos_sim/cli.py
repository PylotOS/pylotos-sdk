"""Pixel-accurate async 30-board simulator CLI & HTML5 preview server (`pylotos-sim`).

Runs a real `asyncio` event loop executing both declarative `ui.App` (`@app.every`
timers, reactive widgets, themes, notifications) and imperative `async def run(cv)`
scripts concurrently with a live dual-pane Hardware Canvas + Responsive Web preview.
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
from pathlib import Path
from typing import Any

from pylotos_sim.mock_hal import BOARD_PRESETS, SimEnvironment, install_sim

_KEY_MAP = {
    "up": 0x101,
    "down": 0x102,
    "left": 0x103,
    "right": 0x104,
    "enter": 0x0D,
    "ok": 0x0D,
    "esc": 0x1B,
    "back": 0x1B,
    "backspace": 0x08,
    "tab": 0x09,
    "home": 0x105,
}


def load_script_target(script_path: Path) -> tuple[str, Any]:
    """Execute a PylotOS app script and return `('app', ui.App)` or `('run', fn)`."""
    ns: dict[str, Any] = {"__name__": "__main__", "__file__": str(script_path)}
    exec(compile(script_path.read_text(encoding="utf-8"), str(script_path), "exec"), ns)
    for key in ("app", "APP"):
        if key in ns:
            return ("app", ns[key])
    for key in ("run", "main"):
        if key in ns and callable(ns[key]):
            return ("run", ns[key])
    raise RuntimeError(
        f"Script {script_path} must define `app = ui.App(...)` or `async def run(cv)` / `def main(cv)`."
    )


def _sim_html(board_id: str, preset: dict[str, Any]) -> str:
    w = int(preset["width"])
    h = int(preset["height"])
    zoom = 3 if (w > 0 and w <= 160) else (2 if w > 0 else 1)
    is_round = preset.get("shape") == "round"
    inp = preset.get("input", {})
    bezel_rad = "50%" if is_round else "12px"
    info_json = json.dumps(
        {
            "board_id": board_id,
            "board_name": preset["board_name"],
            "chip": preset["chip"],
            "width": w,
            "height": h,
            "zoom": zoom,
            "controller": preset["controller"],
            "color_mode": preset["color_mode"],
            "shape": preset["shape"],
            "input": inp,
        }
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PylotOS Simulator — {preset['board_name']}</title>
<style>
:root{{--bg:#0B1120;--panel:#0F172A;--surf:#1E293B;--bdr:#334155;--txt:#CBD5E1;--acc:#38BDF8;--gold:#F59E0B}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--txt);font:14px/1.4 system-ui,-apple-system,sans-serif}}
.wrap{{max-width:1320px;margin:0 auto;padding:16px;display:grid;grid-template-columns:minmax(320px,auto) 1fr;gap:18px;align-items:start}}
@media(max-width:900px){{.wrap{{grid-template-columns:1fr}}}}
.card{{background:var(--panel);border:1px solid var(--bdr);border-radius:14px;padding:14px}}
.hdr{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:12px}}
.title{{font-weight:700;color:#F8FAFC;font-size:15px}}
.sub{{font-size:12px;color:#94A3B8}}
.bezel{{display:inline-flex;padding:12px;background:#020617;border:2px solid #334155;border-radius:{bezel_rad};box-shadow:0 12px 32px rgba(0,0,0,.45)}}
canvas{{display:block;image-rendering:pixelated;border-radius:{'50%' if is_round else '4px'};cursor:{'crosshair' if inp.get('touch') else 'default'}}}
.ctrls{{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}}
button,select{{background:var(--surf);color:#F8FAFC;border:1px solid var(--bdr);border-radius:8px;padding:6px 10px;cursor:pointer;font:12px system-ui}}
button:hover{{border-color:var(--acc)}}
.pui-shell{{background:var(--pui-bg,#0B1120);color:var(--pui-text,#CBD5E1);border:1px solid var(--pui-border,#334155);border-radius:12px;padding:14px}}
.pui-hdr{{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}}
.pui-title{{font-weight:700;font-size:16px;color:var(--pui-title,#F8FAFC)}}
.pui-sub{{font-size:12px;color:var(--pui-muted,#94A3B8)}}
.pui-tabs{{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}}
.pui-tab{{background:var(--pui-surface,#1E293B);color:var(--pui-text,#CBD5E1);border:1px solid var(--pui-border,#334155)}}
.pui-tab.active{{border-color:var(--pui-accent,#38BDF8);color:var(--pui-accent,#38BDF8)}}
.pui-grid{{display:grid;grid-template-columns:repeat(var(--pui-cols,2),minmax(0,1fr));gap:10px}}
.pui-stack{{display:flex;flex-direction:column;gap:10px}}
.pui-card{{background:var(--pui-surface,#1E293B);border:1px solid var(--pui-border,#334155);border-radius:10px;padding:10px}}
.pui-ctitle{{font-size:12px;color:var(--pui-muted,#94A3B8);margin-bottom:6px}}
.pui-mval{{font-size:22px;font-weight:700;color:var(--pui-title,#F8FAFC)}}
.pui-munit{{font-size:12px;margin-left:4px}}
.pui-ctrl-top,.pui-kv{{display:flex;justify-content:space-between;align-items:center;gap:8px}}
.pui-pill{{display:inline-flex;align-items:center;padding:2px 8px;border:1px solid;border-radius:999px;font-size:11px}}
.pui-toast{{margin-top:10px;padding:8px 10px;border:1px solid;border-radius:8px;background:var(--pui-bar,#0F172A);font-size:13px}}
.pui-sw{{width:38px;height:20px;border-radius:999px;position:relative}}.pui-sw.on{{background:#10B981}}
.pui-pbar{{height:8px;background:var(--pui-bar,#0F172A);border-radius:4px;overflow:hidden}}.pui-pfill{{height:100%}}
</style></head><body>
<div class="wrap">
  <div class="card">
    <div class="hdr">
      <div><div class="title">{preset['board_name']}</div>
      <div class="sub">{board_id} · {preset['chip']} · {w}x{h} {preset['controller']} ({preset['color_mode']})</div></div>
      <select id="themeSel" title="Switch Theme">
        <option value="dark">Dark (Aviator)</option>
        <option value="light">Light</option>
        <option value="high_contrast">High Contrast</option>
      </select>
    </div>
    <div style="text-align:center"><div class="bezel">
      <canvas id="lcd" width="{max(w, 240)}" height="{max(h, 80)}" style="width:{max(w, 240) * zoom}px;height:{max(h, 80) * zoom}px"></canvas>
    </div></div>
    <div class="ctrls" id="hwCtrls">
      <button data-key="up">Up</button>
      <button data-key="down">Down</button>
      <button data-key="left">Left</button>
      <button data-key="right">Right</button>
      <button data-key="enter">Enter / OK</button>
      <button data-key="esc">Esc / Back</button>
      <button data-key="tab">Tab</button>
      <button id="snapBtn">Download PNG</button>
    </div>
  </div>
  <div class="card">
    <div class="hdr"><div class="title">Responsive Web Dashboard</div><div class="sub">Shared ui_renderer.js</div></div>
    <div id="simWeb"></div>
  </div>
</div>
<script src="/ui_renderer.js"></script>
<script>
const SPEC = {info_json};
const cv = document.getElementById('lcd');
const ctx = cv.getContext('2d');
const webHost = document.getElementById('simWeb');
async function sendInput(payload) {{
  await fetch('/api/sim/input', {{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(payload)}});
  refreshAll();
}}
document.querySelectorAll('[data-key]').forEach(b => b.addEventListener('click', () => sendInput({{kind:'key', key:b.dataset.key}})));
document.getElementById('themeSel').addEventListener('change', e => sendInput({{kind:'theme', theme:e.target.value}}));
document.getElementById('snapBtn').addEventListener('click', () => {{ const a=document.createElement('a'); a.href='/api/sim/frame.png?t='+Date.now(); a.download=SPEC.board_id+'.png'; a.click(); }});
window.addEventListener('keydown', e => {{
  if (['INPUT','SELECT','TEXTAREA'].includes(document.activeElement.tagName)) return;
  const map = {{ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Enter:'enter',Escape:'esc',Tab:'tab',Backspace:'backspace'}};
  if (map[e.key]) {{ e.preventDefault(); sendInput({{kind:'key', key:map[e.key]}}); }}
  else if (e.key.length === 1) {{ sendInput({{kind:'char', ch:e.key}}); }}
}});
let dragging = false;
function canvasXY(ev) {{
  const r = cv.getBoundingClientRect();
  return [Math.round((ev.clientX - r.left) * cv.width / r.width), Math.round((ev.clientY - r.top) * cv.height / r.height)];
}}
if (SPEC.input && SPEC.input.touch) {{
  cv.addEventListener('pointerdown', e => {{ dragging = true; const [x,y]=canvasXY(e); sendInput({{kind:'touch', action:'down', x, y}}); }});
  cv.addEventListener('pointermove', e => {{ if (!dragging) return; const [x,y]=canvasXY(e); sendInput({{kind:'touch', action:'move', x, y}}); }});
  window.addEventListener('pointerup', e => {{ if (!dragging) return; dragging = false; const [x,y]=canvasXY(e); sendInput({{kind:'touch', action:'up', x, y}}); }});
}}
async function refreshFrame() {{
  const img = new Image();
  img.onload = () => {{ ctx.imageSmoothingEnabled = false; ctx.clearRect(0,0,cv.width,cv.height); ctx.drawImage(img,0,0); }};
  img.src = '/api/sim/frame.png?t=' + Date.now();
}}
async function refreshWeb() {{
  const r = await fetch('/api/ui/state');
  const m = await r.json();
  if (m && m.screens) {{
    window.PylotUIRenderer.mount(webHost, m, async ev => {{
      await fetch('/api/ui/event', {{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify(ev)}});
      refreshAll();
    }});
  }}
}}
async function refreshAll() {{ await Promise.all([refreshFrame(), refreshWeb()]); }}
refreshAll();
setInterval(refreshAll, 350);
</script></body></html>"""


class AsyncSimServer:
    """Async HTTP server exposing live hardware framebuffer PNG, input injection, and Web UI."""

    def __init__(
        self,
        *,
        board_id: str,
        env: SimEnvironment,
        target_kind: str,
        target: Any,
        cv: Any,
    ) -> None:
        self.board_id = board_id
        self.env = env
        self.target_kind = target_kind
        self.target = target
        self.cv = cv
        self.renderer_js = (Path(__file__).resolve().parents[2] / "web" / "ui_renderer.js").read_text(
            encoding="utf-8"
        )
        self.html = _sim_html(board_id, env.preset).encode("utf-8")
        self._server: asyncio.AbstractServer | None = None
        self.bound_port: int = 0

    async def start(self, host: str = "127.0.0.1", port: int = 8080) -> int:
        self._server = await asyncio.start_server(self._handle_client, host, port)
        sockets = self._server.sockets or []
        self.bound_port = int(sockets[0].getsockname()[1]) if sockets else port
        return self.bound_port

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def _send(self, writer: asyncio.StreamWriter, status: int, body: bytes, ctype: str) -> None:
        reason = "OK" if status == 200 else ("Bad Request" if status == 400 else "Not Found")
        hdr = (
            f"HTTP/1.1 {status} {reason}\r\n"
            f"Content-Type: {ctype}\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"Cache-Control: no-store\r\n"
            f"Connection: close\r\n\r\n"
        ).encode("utf-8")
        writer.write(hdr + body)
        await writer.drain()

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            req_line = await reader.readline()
            if not req_line:
                return
            parts = req_line.decode("utf-8", "ignore").strip().split()
            if len(parts) < 2:
                return
            method, raw_path = parts[0].upper(), parts[1]
            path = raw_path.split("?", 1)[0]
            headers: dict[str, str] = {}
            while True:
                line = await reader.readline()
                if not line or line in (b"\r\n", b"\n"):
                    break
                if b":" in line:
                    k, v = line.decode("utf-8", "ignore").split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            clen = int(headers.get("content-length", "0") or 0)
            body = await reader.readexactly(clen) if clen > 0 else b""

            if method == "GET" and path == "/":
                await self._send(writer, 200, self.html, "text/html; charset=utf-8")
            elif method == "GET" and path == "/ui_renderer.js":
                await self._send(writer, 200, self.renderer_js.encode("utf-8"), "application/javascript; charset=utf-8")
            elif method == "GET" and path == "/api/sim/frame.png":
                await self._send(writer, 200, self.env.to_png(), "image/png")
            elif method == "GET" and path == "/api/sim/info":
                from pylotos.ui.theme import theme_manager

                info = {
                    "board_id": self.board_id,
                    "preset": self.env.preset,
                    "theme": theme_manager.name,
                    "boards_count": len(BOARD_PRESETS),
                    "boards": sorted(BOARD_PRESETS),
                    "stats": getattr(self.cv, "stats", {}),
                }
                await self._send(writer, 200, json.dumps(info).encode("utf-8"), "application/json")
            elif method == "GET" and path == "/api/ui/state":
                doc = self.target.to_web_dict() if self.target_kind == "app" else {"title": self.board_id, "screens": []}
                await self._send(writer, 200, json.dumps(doc).encode("utf-8"), "application/json")
            elif method == "POST" and path == "/api/ui/event":
                evt = json.loads(body.decode("utf-8") or "{}")
                ok = False
                if self.target_kind == "app":
                    ok = bool(self.target.dispatch_web_event(evt))
                    if self.cv.present:
                        self.cv.render(self.target.draw)
                await self._send(writer, 200, json.dumps({"ok": ok}).encode("utf-8"), "application/json")
            elif method == "POST" and path == "/api/sim/input":
                data = json.loads(body.decode("utf-8") or "{}")
                ok = self._inject_input(data)
                await self._send(writer, 200, json.dumps({"ok": ok}).encode("utf-8"), "application/json")
            elif method == "GET" and path == "/api/icd/hw":
                import sys

                hal = sys.modules["hal"]
                snap = {
                    "board": hal.board_info(),
                    "memory": hal.mem_info(),
                    "power": hal.power_status(),
                    "pm_locks": {"active": 0},
                    "bus": hal.bus_info(),
                    "gpio": hal.gpio_snapshot(),
                    "input_matrix": hal.input_matrix(),
                    "tasks": hal.tasks_info(),
                    "radios": {
                        "net": hal.net.status(),
                        "ble": hal.ble.status(),
                        "rf": hal.rf.stats(),
                        "rf_duty": hal.rf.duty_info(),
                    },
                    "wired": {
                        "interfaces": hal.net.interfaces(),
                        "active_route": hal.net.active_route(),
                        "can": hal.can.stats(),
                        "rs485": hal.rs485.stats(),
                    },
                }
                await self._send(writer, 200, json.dumps(snap).encode("utf-8"), "application/json")
            elif method == "POST" and path == "/api/icd/gpio":
                import sys

                hal = sys.modules["hal"]
                req = json.loads(body.decode("utf-8") or "{}")
                act = str(req.get("action", "write")).lower()
                pin = int(req.get("pin", 0))
                try:
                    if act == "mode":
                        res = {"ok": hal.gpio_mode(pin, str(req.get("mode", "in")), str(req.get("pull", "none"))), "pin": pin}
                    elif act == "write":
                        lvl = 1 if int(req.get("level", 0)) else 0
                        res = {"ok": hal.gpio_write(pin, lvl), "pin": pin, "level": lvl}
                    elif act == "adc":
                        res = {"ok": True, "pin": pin, "mv": hal.adc_read_mv(pin)}
                    else:
                        raise ValueError(f"Unsupported GPIO action: {act}")
                    await self._send(writer, 200, json.dumps(res).encode("utf-8"), "application/json")
                except ValueError as exc:
                    await self._send(writer, 400, json.dumps({"error": str(exc)}).encode("utf-8"), "application/json")
            elif method == "POST" and path == "/api/icd/i2c":
                import sys

                hal = sys.modules["hal"]
                req = json.loads(body.decode("utf-8") or "{}")
                act = str(req.get("action", "scan")).lower()
                port = int(req.get("port", 0))
                if act == "scan":
                    addrs = hal.i2c_scan(port)
                    res = {"ok": True, "port": port, "addresses": addrs, "devices": [{"addr": a, "hex": f"0x{a:02X}", "name": ""} for a in addrs]}
                elif act == "recover":
                    res = {"ok": hal.i2c_recover(port), "port": port}
                elif act == "dump":
                    addr = int(req.get("addr", 0))
                    reg = int(req.get("reg", 0))
                    length = max(1, min(256, int(req.get("length", 16))))
                    raw = hal.i2c_readfrom_mem(port, addr, reg, length)
                    res = {"ok": True, "port": port, "addr": addr, "reg": reg, "length": len(raw), "bytes": list(raw), "hex": raw.hex()}
                elif act == "write":
                    addr = int(req.get("addr", 0))
                    reg = int(req.get("reg", 0))
                    data = req.get("data", "")
                    raw = bytes.fromhex(data.replace(" ", "")) if isinstance(data, str) else bytes(int(x) & 0xFF for x in data)
                    hal.i2c_writeto_mem(port, addr, reg, raw)
                    res = {"ok": True, "port": port, "addr": addr, "reg": reg, "written": len(raw)}
                else:
                    await self._send(writer, 400, json.dumps({"error": f"Unsupported I2C action: {act}"}).encode("utf-8"), "application/json")
                    return
                await self._send(writer, 200, json.dumps(res).encode("utf-8"), "application/json")
            else:
                await self._send(writer, 404, b'{"error":"not found"}', "application/json")
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    def _inject_input(self, data: dict[str, Any]) -> bool:
        kind = str(data.get("kind", "") or "").lower()
        if kind == "theme":
            from pylotos.ui.theme import theme_manager

            theme_manager.set_theme(str(data.get("theme", "dark")))
            if self.target_kind == "app":
                self.target.mark_dirty()
                if self.cv.present:
                    self.cv.invalidate()
                    self.cv.render(self.target.draw)
            return True
        if kind == "key":
            kname = str(data.get("key", "") or "").lower()
            code = _KEY_MAP.get(kname)
            if code is None:
                return False
            self.env.push_key(code)
            return True
        if kind == "char":
            ch = str(data.get("ch", "") or "")[:1]
            if not ch:
                return False
            self.env.push_key(ord(ch), ch)
            return True
        if kind == "touch":
            act = str(data.get("action", "down") or "down").lower()
            etype = 3 if act == "down" else (4 if act == "move" else 5)
            self.env.push_touch(etype, int(data.get("x", 0)), int(data.get("y", 0)))
            return True
        return False


async def run_sim_async(
    script_path: Path,
    *,
    board_id: str = "m5stack_cardputer_adv",
    port: int = 8080,
    theme_name: str = "dark",
    screenshot: Path | None = None,
    ticks: int = 3,
) -> int:
    """Run the async simulator either interactively (HTTP preview) or headlessly (`--screenshot`)."""
    env = install_sim(board_id)
    from pylotos.ui.canvas import Canvas
    from pylotos.ui.theme import theme_manager

    theme_manager.set_theme(theme_name)
    kind, target = load_script_target(script_path)
    cv = Canvas()

    async def _run_target(stop_evt: asyncio.Event) -> None:
        if kind == "app":
            await target.run_async(cv=cv, should_stop=stop_evt.is_set)
        else:
            res = target(cv)
            if inspect.isawaitable(res):
                await res

    if screenshot is not None:
        stop_evt = asyncio.Event()
        task = asyncio.create_task(_run_target(stop_evt))
        for _ in range(max(1, int(ticks))):
            await asyncio.sleep(0.04)
        stop_evt.set()
        if kind == "app":
            target.stop()
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except TimeoutError:
            task.cancel()
        if kind == "app" and cv.present:
            cv.render(target.draw, force=True)
        screenshot.parent.mkdir(parents=True, exist_ok=True)
        screenshot.write_bytes(env.to_png())
        return 0

    stop_evt = asyncio.Event()
    srv = AsyncSimServer(board_id=board_id, env=env, target_kind=kind, target=target, cv=cv)
    bound = await srv.start("127.0.0.1", port)
    print(
        f"[pylotos-sim] Board={board_id} ({env.preset['width']}x{env.preset['height']} "
        f"{env.preset['controller']}) theme={theme_name} -> http://127.0.0.1:{bound}"
    )
    app_task = asyncio.create_task(_run_target(stop_evt))
    try:
        while not app_task.done():
            await asyncio.sleep(0.1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        stop_evt.set()
        if kind == "app":
            target.stop()
        if not app_task.done():
            app_task.cancel()
        await srv.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pylotos-sim",
        description="Pixel-accurate async PylotOS simulator across all 30 boards & responsive Web UI.",
    )
    parser.add_argument("script", nargs="?", type=Path, help="Path to MicroPython app script")
    parser.add_argument(
        "--board",
        default="m5stack_cardputer_adv",
        choices=sorted(BOARD_PRESETS),
        help="Simulated hardware board profile (all 30 PylotOS boards supported)",
    )
    parser.add_argument("--port", type=int, default=8080, help="Local preview HTTP port")
    parser.add_argument(
        "--theme",
        default="dark",
        choices=("dark", "light", "high_contrast"),
        help="Initial UI theme",
    )
    parser.add_argument(
        "--screenshot",
        type=Path,
        default=None,
        help="Headless mode: run --ticks async ticks, export PNG screenshot, and exit",
    )
    parser.add_argument("--ticks", type=int, default=3, help="Async ticks before --screenshot capture")
    parser.add_argument("--list-boards", action="store_true", help="List all 30 supported boards and exit")
    args = parser.parse_args(argv)

    if args.list_boards:
        for bid in sorted(BOARD_PRESETS):
            p = BOARD_PRESETS[bid]
            print(f"{bid:32s} {p['chip']:8s} {p['width']}x{p['height']} {p['controller']}")
        return 0

    if args.script is None:
        parser.error("script path is required unless --list-boards is specified")

    try:
        return asyncio.run(
            run_sim_async(
                args.script,
                board_id=args.board,
                port=args.port,
                theme_name=args.theme,
                screenshot=args.screenshot,
                ticks=args.ticks,
            )
        )
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
