"""Self-contained pixel-accurate 8x8 ASCII glyph rasterizer for `SimFrameBuffer.text()`."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_FONT_5X7_CACHE: bytes | None = None


def _get_font_5x7() -> bytes:
    """Lazily load `_FONT_5X7` from `pylotos.ui.fonts` without triggering `hal` import."""
    global _FONT_5X7_CACHE
    if _FONT_5X7_CACHE is not None:
        return _FONT_5X7_CACHE

    fonts_mod = sys.modules.get("pylotos.ui.fonts")
    if fonts_mod is not None and hasattr(fonts_mod, "_FONT_5X7"):
        _FONT_5X7_CACHE = fonts_mod._FONT_5X7
        return _FONT_5X7_CACHE

    if "hal" in sys.modules:
        from pylotos.ui.fonts import _FONT_5X7

        _FONT_5X7_CACHE = _FONT_5X7
        return _FONT_5X7_CACHE

    # Pre-`install_sim()` fallback: load sibling `pylotos/ui/fonts.py` directly
    # without executing `pylotos/ui/__init__.py` (which eagerly imports `hal`).
    fonts_path = Path(__file__).resolve().parents[1] / "pylotos" / "ui" / "fonts.py"
    spec = importlib.util.spec_from_file_location("_pylotos_ui_fonts_data", fonts_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot locate pylotos.ui.fonts at {fonts_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _FONT_5X7_CACHE = mod._FONT_5X7
    return _FONT_5X7_CACHE


def __getattr__(name: str):
    if name == "_FONT_5X7":
        return _get_font_5x7()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def draw_char_8x8(set_px, ch: str, x: int, y: int, col: int) -> None:
    """Rasterize a readable 8x8 glyph (5x7 bitmap centered in an 8x8 cell) via `set_px`."""
    code = ord(ch)
    if code < 32 or code > 126:
        code = 63  # '?'
    if code == 32:
        return
    font = _get_font_5x7()
    base = (code - 32) * 5
    for cx in range(5):
        bits = font[base + cx]
        if not bits:
            continue
        px = x + 1 + cx
        for cy in range(7):
            if bits & (1 << cy):
                set_px(px, y + cy, col)
