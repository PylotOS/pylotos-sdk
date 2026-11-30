"""CLI preview server for testing PylotOS `pylotos.ui` apps locally on PC (`pylotos-sim`)."""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from pylotos_sim.mock_hal import BOARD_PRESETS, install_sim


def _load_app_from_script(script_path: Path) -> Any:
    ns: dict[str, Any] = {"__name__": "__main__", "__file__": str(script_path)}
    exec(script_path.read_text(encoding="utf-8"), ns)
    for key in ("app", "APP"):
        if key in ns:
            return ns[key]
    raise RuntimeError(f"Script {script_path} must define a top-level `app = ui.App(...)` object.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pylotos-sim",
        description="Preview a PylotOS UI app across all 8 display profiles & responsive Web UI.",
    )
    parser.add_argument("script", type=Path, help="Path to MicroPython app script (defining `app`)")
    parser.add_argument(
        "--board",
        default="m5stack_cardputer_adv",
        choices=sorted(BOARD_PRESETS),
        help="Simulated hardware board profile",
    )
    parser.add_argument("--port", type=int, default=8080, help="Local preview HTTP port")
    args = parser.parse_args(argv)

    env = install_sim(args.board)
    from pylotos.ui.canvas import Canvas

    app = _load_app_from_script(args.script)
    cv = Canvas()
    if cv.present:
        cv.render(app.draw)

    renderer_js = (Path(__file__).resolve().parents[2] / "web" / "ui_renderer.js").read_text(
        encoding="utf-8"
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *a: Any) -> None:
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path.startswith("/api/ui/state"):
                payload = json.dumps(app.to_web_dict()).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
                return
            if self.path == "/ui_renderer.js":
                self._send(200, renderer_js.encode("utf-8"), "application/javascript; charset=utf-8")
                return
            html = (
                "<!doctype html><html><head><meta charset=utf-8>"
                "<meta name=viewport content='width=device-width,initial-scale=1'>"
                "<title>PylotOS Simulator</title>"
                "<style>body{margin:0;background:#0B1120;color:#CBD5E1;font:15px system-ui}"
                "#sim{max-width:1080px;margin:0 auto;padding:16px}</style></head>"
                "<body><div id=sim></div><script src=/ui_renderer.js></script>"
                "<script>const host=document.getElementById('sim');"
                "async function tick(){const r=await fetch('/api/ui/state');"
                "const m=await r.json();window.PylotUIRenderer.mount(host,m,async e=>{"
                "await fetch('/api/ui/event',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(e)});"
                "tick();});}tick();setInterval(tick,1000);</script></body></html>"
            )
            self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self) -> None:
            if self.path == "/api/ui/event":
                ln = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(ln) if ln > 0 else b"{}"
                evt = json.loads(raw.decode("utf-8"))
                app.dispatch_web_event(evt)
                if cv.present:
                    cv.render(app.draw)
                self._send(200, json.dumps({"ok": True, "rev": app.rev}).encode("utf-8"), "application/json")
                return
            self._send(404, b'{"error":"not found"}', "application/json")

    srv = HTTPServer(("127.0.0.1", args.port), Handler)
    print(f"[pylotos-sim] Board={args.board} ({env.preset['width']}x{env.preset['height']}) -> http://127.0.0.1:{args.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
