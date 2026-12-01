"""Compact proportional bitmap & RLE font engine for MicroPython (`pylotos.ui.fonts`).

Provides:
- Built-in proportional 5x7 ASCII (32..126) glyph table stored in only 475 bytes of ROM.
- Crisp integer-scaled presets: `'sm'` (7px), `'md'` (10px bold/spaced), `'lg'` (14px), `'xl'` (21px).
- Extensible 1-bit RLE bitmap font registration (`encode_rle_bitmap` / `register_font`)
  for custom proportional or Unicode fonts with minimal flash & RAM overhead.
"""

# 5 columns x 7 rows (LSB = top row, bit 6 = bottom row) for ASCII 32..126 (475 bytes)
_FONT_5X7 = (
    b"\x00\x00\x00\x00\x00"  # 32 ' '
    b"\x00\x00\x5f\x00\x00"  # 33 '!'
    b"\x00\x07\x00\x07\x00"  # 34 '"'
    b"\x14\x7f\x14\x7f\x14"  # 35 '#'
    b"\x24\x2a\x7f\x2a\x12"  # 36 '$'
    b"\x23\x13\x08\x64\x62"  # 37 '%'
    b"\x36\x49\x55\x22\x50"  # 38 '&'
    b"\x00\x05\x03\x00\x00"  # 39 "'"
    b"\x00\x1c\x22\x41\x00"  # 40 '('
    b"\x00\x41\x22\x1c\x00"  # 41 ')'
    b"\x14\x08\x3e\x08\x14"  # 42 '*'
    b"\x08\x08\x3e\x08\x08"  # 43 '+'
    b"\x00\x50\x30\x00\x00"  # 44 ','
    b"\x08\x08\x08\x08\x08"  # 45 '-'
    b"\x00\x60\x60\x00\x00"  # 46 '.'
    b"\x20\x10\x08\x04\x02"  # 47 '/'
    b"\x3e\x51\x49\x45\x3e"  # 48 '0'
    b"\x00\x42\x7f\x40\x00"  # 49 '1'
    b"\x42\x61\x51\x49\x46"  # 50 '2'
    b"\x21\x41\x45\x4b\x31"  # 51 '3'
    b"\x18\x14\x12\x7f\x10"  # 52 '4'
    b"\x27\x45\x45\x45\x39"  # 53 '5'
    b"\x3c\x4a\x49\x49\x30"  # 54 '6'
    b"\x01\x71\x09\x05\x03"  # 55 '7'
    b"\x36\x49\x49\x49\x36"  # 56 '8'
    b"\x06\x49\x49\x29\x1e"  # 57 '9'
    b"\x00\x36\x36\x00\x00"  # 58 ':'
    b"\x00\x56\x36\x00\x00"  # 59 ';'
    b"\x08\x14\x22\x41\x00"  # 60 '<'
    b"\x14\x14\x14\x14\x14"  # 61 '='
    b"\x00\x41\x22\x14\x08"  # 62 '>'
    b"\x02\x01\x51\x09\x06"  # 63 '?'
    b"\x32\x49\x79\x41\x3e"  # 64 '@'
    b"\x7e\x11\x11\x11\x7e"  # 65 'A'
    b"\x7f\x49\x49\x49\x36"  # 66 'B'
    b"\x3e\x41\x41\x41\x22"  # 67 'C'
    b"\x7f\x41\x41\x22\x1c"  # 68 'D'
    b"\x7f\x49\x49\x49\x41"  # 69 'E'
    b"\x7f\x09\x09\x09\x01"  # 70 'F'
    b"\x3e\x41\x49\x49\x7a"  # 71 'G'
    b"\x7f\x08\x08\x08\x7f"  # 72 'H'
    b"\x00\x41\x7f\x41\x00"  # 73 'I'
    b"\x20\x40\x41\x3f\x01"  # 74 'J'
    b"\x7f\x08\x14\x22\x41"  # 75 'K'
    b"\x7f\x40\x40\x40\x40"  # 76 'L'
    b"\x7f\x02\x0c\x02\x7f"  # 77 'M'
    b"\x7f\x04\x08\x10\x7f"  # 78 'N'
    b"\x3e\x41\x41\x41\x3e"  # 79 'O'
    b"\x7f\x09\x09\x09\x06"  # 80 'P'
    b"\x3e\x41\x51\x21\x5e"  # 81 'Q'
    b"\x7f\x09\x19\x29\x46"  # 82 'R'
    b"\x46\x49\x49\x49\x31"  # 83 'S'
    b"\x01\x01\x7f\x01\x01"  # 84 'T'
    b"\x3f\x40\x40\x40\x3f"  # 85 'U'
    b"\x1f\x20\x40\x20\x1f"  # 86 'V'
    b"\x3f\x40\x38\x40\x3f"  # 87 'W'
    b"\x63\x14\x08\x14\x63"  # 88 'X'
    b"\x07\x08\x70\x08\x07"  # 89 'Y'
    b"\x61\x51\x49\x45\x43"  # 90 'Z'
    b"\x00\x7f\x41\x41\x00"  # 91 '['
    b"\x02\x04\x08\x10\x20"  # 92 '\'
    b"\x00\x41\x41\x7f\x00"  # 93 ']'
    b"\x04\x02\x01\x02\x04"  # 94 '^'
    b"\x40\x40\x40\x40\x40"  # 95 '_'
    b"\x00\x01\x02\x04\x00"  # 96 '`'
    b"\x20\x54\x54\x54\x78"  # 97 'a'
    b"\x7f\x48\x44\x44\x38"  # 98 'b'
    b"\x38\x44\x44\x44\x20"  # 99 'c'
    b"\x38\x44\x44\x48\x7f"  # 100 'd'
    b"\x38\x54\x54\x54\x18"  # 101 'e'
    b"\x08\x7e\x09\x01\x02"  # 102 'f'
    b"\x0c\x52\x52\x52\x3e"  # 103 'g'
    b"\x7f\x08\x04\x04\x78"  # 104 'h'
    b"\x00\x44\x7d\x40\x00"  # 105 'i'
    b"\x20\x40\x44\x3d\x00"  # 106 'j'
    b"\x7f\x10\x28\x44\x00"  # 107 'k'
    b"\x00\x41\x7f\x40\x00"  # 108 'l'
    b"\x7c\x04\x18\x04\x78"  # 109 'm'
    b"\x7c\x08\x04\x04\x78"  # 110 'n'
    b"\x38\x44\x44\x44\x38"  # 111 'o'
    b"\x7c\x14\x14\x14\x08"  # 112 'p'
    b"\x08\x14\x14\x18\x7c"  # 113 'q'
    b"\x7c\x08\x04\x04\x08"  # 114 'r'
    b"\x48\x54\x54\x54\x20"  # 115 's'
    b"\x04\x3f\x44\x40\x20"  # 116 't'
    b"\x3c\x40\x40\x20\x7c"  # 117 'u'
    b"\x1c\x20\x40\x20\x1c"  # 118 'v'
    b"\x3c\x40\x30\x40\x3c"  # 119 'w'
    b"\x44\x28\x10\x28\x44"  # 120 'x'
    b"\x0c\x50\x50\x50\x3c"  # 121 'y'
    b"\x44\x64\x54\x4c\x44"  # 122 'z'
    b"\x00\x08\x36\x41\x00"  # 123 '{'
    b"\x00\x00\x7f\x00\x00"  # 124 '|'
    b"\x00\x41\x36\x08\x00"  # 125 '}'
    b"\x10\x08\x08\x10\x08"  # 126 '~'
)

# Built-in proportional preset styles: (scale_x, scale_y, bold, gap)
_BUILTIN_STYLES = {
    "sm": (1, 1, False, 1),
    "md": (1, 1, True, 1),
    "lg": (2, 2, False, 2),
    "xl": (3, 3, False, 2),
}

# Custom RLE bitmap font registry: name -> {"height": int, "gap": int, "glyphs": {ch: (w, rle_bytes)}}
_CUSTOM_FONTS = {}


def encode_rle_bitmap(rows, width):
    """Encode a list of integer bitmask rows (MSB = x=0) into compact 1-bit RLE bytes.

    Byte format: bit 7 = pixel value (1=on, 0=off), bits 6..0 = run length - 1 (1..128).
    """
    out = bytearray()
    cur_val = -1
    run = 0
    for row in rows:
        for col in range(width):
            bit = 1 if (row & (1 << (width - 1 - col))) else 0
            if bit == cur_val and run < 128:
                run += 1
            else:
                if run > 0:
                    out.append(((cur_val & 1) << 7) | (run - 1))
                cur_val = bit
                run = 1
    if run > 0:
        out.append(((cur_val & 1) << 7) | (run - 1))
    return bytes(out)


def register_font(name, height, glyphs, gap=1):
    """Register a custom RLE bitmap font (`glyphs`: dict mapping char -> `(width, rle_bytes)`)."""
    _CUSTOM_FONTS[str(name)] = {
        "height": max(1, int(height)),
        "gap": max(0, int(gap)),
        "glyphs": dict(glyphs),
    }


def list_fonts():
    """Return all built-in and registered custom font names."""
    out = ["sm", "md", "lg", "xl"]
    for k in _CUSTOM_FONTS:
        if k not in out:
            out.append(k)
    return tuple(out)


def _builtin_glyph_span(ch):
    code = ord(ch)
    if code < 32 or code > 126:
        code = 63  # '?'
    if code == 32:
        return (0, 0, 3)  # space advance
    base = (code - 32) * 5
    first = 5
    last = -1
    for i in range(5):
        if _FONT_5X7[base + i]:
            if i < first:
                first = i
            last = i
    if last < first:
        return (base, 0, 3)
    return (base + first, last - first + 1, last - first + 1)


def measure_text(text, font="sm"):
    """Return `(width_px, height_px)` for `text` rendered with `font`."""
    s = str(text or "")
    if font in _CUSTOM_FONTS:
        f = _CUSTOM_FONTS[font]
        gap = f["gap"]
        glyphs = f["glyphs"]
        w = 0
        for idx, ch in enumerate(s):
            g = glyphs.get(ch) or glyphs.get("?")
            gw = g[0] if g is not None else 4
            w += gw + (gap if idx > 0 else 0)
        return (w, f["height"])

    sx, sy, bold, gap = _BUILTIN_STYLES.get(str(font or "sm"), _BUILTIN_STYLES["sm"])
    extra = 1 if bold else 0
    w = 0
    for idx, ch in enumerate(s):
        _off, cols, adv = _builtin_glyph_span(ch)
        cw = (cols * sx + extra) if cols > 0 else (adv * sx)
        w += cw + (gap if idx > 0 else 0)
    return (w, 7 * sy)


def _draw_rle_glyph(cv, x, y, width, height, rle_bytes, col):
    band_top = getattr(cv, "_y_off", 0)
    band_bot = band_top + getattr(cv, "_band_h", cv.height)
    if y + height <= band_top or y >= band_bot:
        return
    px_idx = 0
    total = width * height
    for b in rle_bytes:
        val = (b >> 7) & 1
        cnt = (b & 0x7F) + 1
        if val:
            end = min(total, px_idx + cnt)
            p = px_idx
            while p < end:
                gy = p // width
                gx = p - gy * width
                py = y + gy
                run_in_row = min(end - p, width - gx)
                if band_top <= py < band_bot:
                    if run_in_row == 1:
                        cv.pixel(x + gx, py, col)
                    else:
                        cv.hline(x + gx, py, run_in_row, col)
                p += run_in_row
        px_idx += cnt
        if px_idx >= total:
            break


def draw_text(cv, text, x, y, col=None, font="sm", max_width=0):
    """Render proportional bitmap/RLE text onto `cv` (band-safe) and return pixel width."""
    if cv is None or getattr(cv, "fb", None) is None or not text:
        return 0
    s = str(text)
    fg = cv.palette["white"] if col is None else col
    x = int(x)
    y = int(y)
    cx = x
    limit = (x + int(max_width)) if max_width and max_width > 0 else 0

    if font in _CUSTOM_FONTS:
        f = _CUSTOM_FONTS[font]
        fh = f["height"]
        gap = f["gap"]
        glyphs = f["glyphs"]
        band_top = getattr(cv, "_y_off", 0)
        band_bot = band_top + getattr(cv, "_band_h", cv.height)
        if y + fh <= band_top or y >= band_bot:
            return measure_text(s, font)[0]
        for idx, ch in enumerate(s):
            g = glyphs.get(ch) or glyphs.get("?")
            if g is None:
                cx += 4 + gap
                continue
            gw, rle = g
            if limit and idx > 0 and (cx + gw) > limit:
                break
            _draw_rle_glyph(cv, cx, y, gw, fh, rle, fg)
            cx += gw + gap
        return max(0, cx - x - (gap if cx > x else 0))

    sx, sy, bold, gap = _BUILTIN_STYLES.get(str(font or "sm"), _BUILTIN_STYLES["sm"])
    h = 7 * sy
    band_top = getattr(cv, "_y_off", 0)
    band_bot = band_top + getattr(cv, "_band_h", cv.height)
    if y + h <= band_top or y >= band_bot:
        return measure_text(s, font)[0]

    extra = 1 if bold else 0
    for idx, ch in enumerate(s):
        off, cols, adv = _builtin_glyph_span(ch)
        cw = (cols * sx + extra) if cols > 0 else (adv * sx)
        if limit and idx > 0 and (cx + cw) > limit:
            break
        if cols > 0:
            for c_i in range(cols):
                bits = _FONT_5X7[off + c_i]
                if not bits:
                    continue
                gx = cx + c_i * sx
                for row in range(7):
                    if bits & (1 << row):
                        py = y + row * sy
                        if py + sy <= band_top or py >= band_bot:
                            continue
                        if sx == 1 and sy == 1 and not bold:
                            cv.pixel(gx, py, fg)
                        else:
                            cv.fill_rect(gx, py, sx + extra, sy, fg)
        cx += cw + gap
    return max(0, cx - x - (gap if cx > x else 0))
