"""PylotCSS (`style.pcss` / `user.pcss`) parser, `@media` matcher, RGB565 converter & Web compiler.

100% pure Python (zero `re`, zero `pathlib`) for MicroPython ESP32 AND CPython parity.
"""

from pylotos.ui import theme

_TYPE_ALIASES = {
    "screen": "screen",
    "grid": "grid",
    "row": "row",
    "col": "col",
    "card": "card",
    "divider": "divider",
    "metric": "metric",
    "gauge": "gauge",
    "progressbar": "progress",
    "progress": "progress",
    "sparkline": "sparkline",
    "statusbadge": "badge",
    "badge": "badge",
    "keyvalue": "kv",
    "kv": "kv",
    "button": "button",
    "switch": "switch",
    "slider": "slider",
    "numberfield": "number",
    "number": "number",
    "select": "select",
    "textfield": "text",
    "text": "text",
    "listview": "list",
    "list": "list",
    "canvasbox": "canvas",
    "canvas": "canvas",
}

_INT_PROPS = {"cols", "gap", "padding", "height", "border_width", "border_radius", "row_h"}

_VAR_TO_PALETTE = {
    "--bg": "bg",
    "--bar": "bar_bg",
    "--bar-bg": "bar_bg",
    "--surface": "surface",
    "--selected": "selected",
    "--selected-fg": "selected_fg",
    "--border": "border",
    "--focus": "focus",
    "--edit": "edit",
    "--accent": "accent",
    "--cyan": "cyan",
    "--gold": "gold",
    "--gold-hi": "gold_hi",
    "--white": "white",
    "--title": "white",
    "--text": "text",
    "--muted": "muted",
    "--green": "green",
    "--red": "red",
    "--ok": "ok",
    "--warn": "warn",
    "--err": "err",
    "--info": "info",
}

_VAR_TO_WEB = {
    "--bg": "bg",
    "--bar": "bar",
    "--bar-bg": "bar",
    "--surface": "surface",
    "--border": "border",
    "--text": "text",
    "--title": "title",
    "--white": "title",
    "--muted": "muted",
    "--accent": "accent",
    "--focus": "focus",
}

_WEB_TYPE_SELECTORS = {
    "grid": ".pui-grid",
    "row": ".pui-row",
    "col": ".pui-stack",
    "card": ".pui-card",
    "divider": ".pui-div",
    "button": ".pui-btn",
    "screen": "",
}


def hex_to_rgb565(color_str):
    """Convert `#RGB` or `#RRGGBB` hex string to 16-bit RGB565 int, or `None` if invalid."""
    if not isinstance(color_str, str):
        return None
    s = color_str.strip()
    if not s.startswith("#"):
        return None
    hx = s[1:]
    if len(hx) == 3:
        hx = hx[0] * 2 + hx[1] * 2 + hx[2] * 2
    elif len(hx) != 6:
        return None
    try:
        r = int(hx[0:2], 16)
        g = int(hx[2:4], 16)
        b = int(hx[4:6], 16)
    except ValueError:
        return None
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def _hex_luma(color_str):
    s = str(color_str or "").strip()
    if not s.startswith("#"):
        return 255
    hx = s[1:]
    if len(hx) == 3:
        hx = hx[0] * 2 + hx[1] * 2 + hx[2] * 2
    if len(hx) != 6:
        return 255
    try:
        r = int(hx[0:2], 16)
        g = int(hx[2:4], 16)
        b = int(hx[4:6], 16)
    except ValueError:
        return 255
    return (r * 30 + g * 59 + b * 11) // 100


def expand_vars(val, vars_dict):
    """Substitute `var(--name[, fallback])` references using `vars_dict`."""
    if not isinstance(val, str) or "var(" not in val:
        return val
    out = val
    for _pass in range(4):
        idx = out.find("var(")
        if idx < 0:
            break
        end = out.find(")", idx)
        if end < 0:
            break
        inner = out[idx + 4 : end].strip()
        fallback = None
        if "," in inner:
            vname, fb = inner.split(",", 1)
            vname = vname.strip()
            fallback = fb.strip()
        else:
            vname = inner
        rep = vars_dict.get(vname)
        if rep is None:
            rep = fallback if fallback is not None else out[idx : end + 1]
        out = out[:idx] + str(rep) + out[end + 1 :]
    return out


def resolve_color(palette, val, fallback=None, vars_dict=None):
    """Resolve `#hex`, int RGB565, `var(--token)`, or semantic palette name."""
    if val is None or val == "":
        return fallback
    if vars_dict and isinstance(val, str):
        val = expand_vars(val, vars_dict)
    if isinstance(val, int) and not isinstance(val, bool):
        if palette.get("mono"):
            return theme.WHITE if val != theme.BLACK else theme.BLACK
        return val
    s = str(val).strip()
    if not s:
        return fallback
    low = s.lower()
    if low == "black":
        return theme.BLACK
    if low == "white":
        return theme.WHITE
    if s.startswith("#"):
        if palette.get("mono"):
            return theme.BLACK if _hex_luma(s) < 90 else theme.WHITE
        rgb = hex_to_rgb565(s)
        return rgb if rgb is not None else fallback
    if low in palette:
        return palette[low]
    return fallback


def _strip_quotes(val):
    s = str(val or "").strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


def _parse_int_px(val):
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    if isinstance(val, float):
        return int(val)
    s = str(val or "").strip().lower()
    if s.endswith("px"):
        s = s[:-2].strip()
    try:
        return int(float(s))
    except Exception:
        return None


def _strip_comments(text):
    out = []
    i = 0
    n = len(text)
    quote = ""
    while i < n:
        ch = text[i]
        if quote:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1
                out.append(text[i])
            elif ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            if end < 0:
                break
            i = end + 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _split_top_level(text, sep):
    parts = []
    buf = []
    quote = ""
    paren = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1
                buf.append(text[i])
            elif ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "(":
            paren += 1
        elif ch == ")" and paren > 0:
            paren -= 1
        if ch == sep and paren == 0:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_decls(body):
    decls = []
    for item in _split_top_level(body, ";"):
        colon = item.find(":")
        if colon <= 0:
            continue
        raw_k = item[:colon].strip()
        raw_v = item[colon + 1 :].strip()
        if not raw_k:
            continue
        if raw_k.startswith("--"):
            decls.append((raw_k, _strip_quotes(raw_v)))
        else:
            key = raw_k.lower().replace("-", "_")
            decls.append((key, _strip_quotes(raw_v)))
    return decls


def _find_matching_brace(text, open_idx):
    depth = 0
    i = open_idx
    n = len(text)
    quote = ""
    while i < n:
        ch = text[i]
        if quote:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _parse_single_selector(sel):
    s = sel.strip()
    if not s:
        return None
    if s == ":root":
        return {"raw": s, "root": True, "spec": 0}
    if s == "*":
        return {"raw": s, "root": False, "spec": 0, "any": True, "id": None, "cls": None, "type": None}
    if s.startswith("#"):
        nid = s[1:].strip()
        return {"raw": s, "root": False, "spec": 100, "any": False, "id": nid, "cls": None, "type": None} if nid else None
    if s.startswith("."):
        cname = s[1:].strip()
        return {"raw": s, "root": False, "spec": 10, "any": False, "id": None, "cls": cname, "type": None} if cname else None
    if "." in s:
        t_part, c_part = s.split(".", 1)
        t_norm = _TYPE_ALIASES.get(t_part.strip().lower())
        c_name = c_part.strip()
        if t_norm and c_name:
            return {"raw": s, "root": False, "spec": 11, "any": False, "id": None, "cls": c_name, "type": t_norm}
    t_norm = _TYPE_ALIASES.get(s.lower())
    if t_norm:
        return {"raw": s, "root": False, "spec": 1, "any": False, "id": None, "cls": None, "type": t_norm}
    return None


def _parse_rules_block(text, media_query, out_rules, order_box):
    i = 0
    n = len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        brace = text.find("{", i)
        if brace < 0:
            break
        header = text[i:brace].strip()
        end = _find_matching_brace(text, brace)
        if end < 0:
            break
        body = text[brace + 1 : end]
        i = end + 1
        if not header:
            continue
        if header.lower().startswith("@media"):
            sub_q = header[6:].strip()
            combined_q = sub_q if not media_query else "({}) and ({})".format(media_query, sub_q)
            _parse_rules_block(body, combined_q, out_rules, order_box)
            continue
        if header.startswith("@"):
            continue
        decls = _parse_decls(body)
        if not decls:
            continue
        for raw_sel in _split_top_level(header, ","):
            parsed_sel = _parse_single_selector(raw_sel)
            if parsed_sel is not None:
                order_box[0] += 1
                out_rules.append({
                    "media": media_query,
                    "sel": parsed_sel,
                    "decls": decls,
                    "order": order_box[0],
                })


def _split_and_terms(clause):
    """Split a media OR-clause by whitespace-surrounded `and` outside parens/quotes."""
    terms = []
    cur = []
    paren = 0
    quote = ""
    i = 0
    s = clause.strip()
    n = len(s)
    while i < n:
        ch = s[i]
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            cur.append(ch)
            i += 1
            continue
        if ch == "(":
            paren += 1
        elif ch == ")" and paren > 0:
            paren -= 1
        if (
            paren == 0
            and i + 5 <= n
            and s[i : i + 5].lower() == " and "
            or (paren == 0 and s[i].isspace() and s[i + 1 : i + 5].lower() == "and(")
        ):
            if s[i : i + 5].lower() == " and ":
                t = "".join(cur).strip()
                if t:
                    terms.append(t)
                cur = []
                i += 5
                continue
        cur.append(ch)
        i += 1
    tail = "".join(cur).strip()
    if tail:
        terms.append(tail)
    return terms


def _eval_media_term(term, ctx):
    t = term.strip()
    neg = False
    if t.lower().startswith("not "):
        neg = True
        t = t[4:].strip()
    if t.startswith("(") and t.endswith(")"):
        t = t[1:-1].strip()
    if not t:
        res = True
    elif ":" not in t:
        tok = t.lower()
        w = int(ctx.get("width", 0) or 0)
        h = int(ctx.get("height", 0) or 0)
        if tok == "round":
            res = str(ctx.get("shape", "")).lower() == "round" or str(ctx.get("display", "")).lower() == "round"
        elif tok == "mono":
            res = str(ctx.get("color", "")).lower() == "mono"
        elif tok in ("tui", "mobile", "tablet", "desktop", "hardware"):
            res = str(ctx.get("target", "hardware")).lower() == tok
        elif tok == "web":
            res = str(ctx.get("target", "")).lower() in ("web", "mobile", "tablet", "desktop")
        elif tok == "portrait":
            res = h > w
        elif tok == "landscape":
            res = w >= h
        elif tok == "screen" or tok == "all":
            res = True
        else:
            res = str(ctx.get("display", "")).lower() == tok
    else:
        feat, val = t.split(":", 1)
        feat = feat.strip().lower()
        val = _strip_quotes(val.strip()).lower()
        w = int(ctx.get("width", 0) or 0)
        h = int(ctx.get("height", 0) or 0)
        tgt = str(ctx.get("target", "hardware")).lower()
        if feat == "display":
            res = str(ctx.get("display", "")).lower() == val
        elif feat == "target":
            if val == "web":
                res = tgt in ("web", "mobile", "tablet", "desktop")
            else:
                res = tgt == val
        elif feat == "color":
            res = str(ctx.get("color", "")).lower() == val
        elif feat == "shape":
            res = str(ctx.get("shape", "")).lower() == val
        elif feat == "orientation":
            cur_o = "portrait" if h > w else "landscape"
            res = str(ctx.get("orientation", cur_o)).lower() == val
        elif feat == "input":
            res = str(ctx.get("input", "")).lower() == val
        elif feat == "theme":
            res = str(ctx.get("theme", "dark")).lower() == val
        elif feat in ("max-width", "min-width", "max-height", "min-height"):
            px = _parse_int_px(val)
            if px is None:
                res = False
            elif feat == "max-width":
                res = w <= px
            elif feat == "min-width":
                res = w >= px
            elif feat == "max-height":
                res = h <= px
            else:
                res = h >= px
        else:
            res = False
    return (not res) if neg else res


def matches_media(query, ctx):
    """Return True if PylotCSS `@media` query matches display/target context `ctx`."""
    if not query:
        return True
    q = str(query).strip()
    if not q:
        return True
    for clause in _split_top_level(q, ","):
        terms = _split_and_terms(clause)
        if not terms:
            continue
        ok = True
        for term in terms:
            if not _eval_media_term(term, ctx):
                ok = False
                break
        if ok:
            return True
    return False


def _sel_matches_comp(sel, comp):
    if sel.get("root"):
        return False
    if sel.get("any"):
        return True
    if sel["id"] is not None:
        return comp.id == sel["id"]
    c_type = str(getattr(comp, "kind", "") or "").lower()
    if sel["type"] is not None and sel["type"] != c_type:
        return False
    if sel["cls"] is not None:
        cls_raw = str(getattr(comp, "cls", "") or "")
        if not cls_raw:
            return False
        classes = cls_raw.split()
        if sel["cls"] not in classes:
            return False
    return True


def _is_hardware_only_clause(clause):
    low = clause.lower()
    for needle in ("display:", "color:", "shape:", "input:", "round", "mono", "target: hardware", "target: tui"):
        if needle in low:
            return True
    if low.strip() in ("hardware", "tui"):
        return True
    return False


def _clause_to_web_container(clause):
    c = clause.strip()
    if not c or _is_hardware_only_clause(c):
        return None
    terms = _split_and_terms(c)
    out = []
    for term in terms:
        t = term.strip()
        if t.startswith("(") and t.endswith(")"):
            inner = t[1:-1].strip()
        else:
            inner = t
        if ":" not in inner:
            tok = inner.lower()
            if tok == "mobile":
                out.append("(max-width: 420px)")
            elif tok == "tablet":
                out.append("(min-width: 421px) and (max-width: 780px)")
            elif tok == "desktop":
                out.append("(min-width: 781px)")
            elif tok == "web":
                continue
            else:
                return None
        else:
            feat, val = inner.split(":", 1)
            feat = feat.strip().lower()
            val = _strip_quotes(val.strip()).lower()
            if feat == "target":
                if val == "mobile":
                    out.append("(max-width: 420px)")
                elif val == "tablet":
                    out.append("(min-width: 421px) and (max-width: 780px)")
                elif val == "desktop":
                    out.append("(min-width: 781px)")
                elif val == "web":
                    continue
                else:
                    return None
            elif feat in ("max-width", "min-width", "max-height", "min-height"):
                px = _parse_int_px(val)
                if px is None:
                    return None
                out.append("({}: {}px)".format(feat, px))
            elif feat in ("display", "color", "shape", "input", "theme"):
                return None
            else:
                out.append("({})".format(inner))
    if not out:
        return ""
    return "@container " + " and ".join(out)


def _selector_to_web(sel, scope):
    if sel.get("root"):
        return scope
    if sel.get("any"):
        return "{} .pui-card, {} .pui-ctrl, {} .pui-btn".format(scope, scope, scope)
    if sel["id"] is not None:
        return '{} [data-pui-node="{}"]'.format(scope, sel["id"].replace('"', ""))
    if sel["type"] is not None and sel["cls"] is not None:
        t_sel = _WEB_TYPE_SELECTORS.get(sel["type"], '[data-pui-type="{}"]'.format(sel["type"]))
        return "{} {}.pui-cls-{}".format(scope, t_sel, sel["cls"]) if t_sel else scope
    if sel["cls"] is not None:
        return "{} .pui-cls-{}".format(scope, sel["cls"])
    if sel["type"] is not None:
        if sel["type"] == "screen":
            return scope
        t_sel = _WEB_TYPE_SELECTORS.get(sel["type"], '[data-pui-type="{}"]'.format(sel["type"]))
        return "{} {}".format(scope, t_sel)
    return None


def _decls_to_web_css(decls, is_root):
    lines = []
    for key, raw_v in decls:
        val = str(raw_v or "").strip()
        if not val:
            continue
        if is_root or key.startswith("--"):
            if key.startswith("--"):
                pui_k = _VAR_TO_WEB.get(key)
                if pui_k:
                    lines.append("--pui-{}:{};".format(pui_k, val))
                lines.append("{}:{};".format(key, val))
            continue
        if key == "display" and val.lower() == "none":
            lines.append("display:none !important;")
        elif key == "cols":
            n = _parse_int_px(val)
            if n and n >= 1:
                lines.append("--pui-cols:{};grid-template-columns:repeat({},minmax(0,1fr));".format(n, n))
        elif key == "direction":
            lines.append("flex-direction:{};".format("column" if val.lower() == "column" else "row"))
        elif key == "gap":
            px = _parse_int_px(val)
            lines.append("gap:{};".format("{}px".format(px) if px is not None else val))
        elif key == "padding":
            px = _parse_int_px(val)
            lines.append("padding:{};".format("{}px".format(px) if px is not None else val))
        elif key == "background":
            lines.append("background:{};".format(val))
        elif key == "color":
            lines.append("color:{};".format(val))
        elif key == "border_color":
            lines.append("border-color:{};".format(val))
        elif key == "border_width":
            px = _parse_int_px(val)
            lines.append("border-width:{};".format("{}px".format(px) if px is not None else val))
        elif key == "border_radius":
            px = _parse_int_px(val)
            lines.append("border-radius:{};".format("{}px".format(px) if px is not None else val))
        elif key == "accent":
            lines.append("border-top-color:{};color:{};".format(val, val))
    return "".join(lines)


class StyleSheet:
    """Compiled PylotCSS ruleset with `:root` token cascade, `@media` queries & caching."""

    def __init__(self, css_text=""):
        self.rules = []
        self._raw_parts = []
        self._order = [0]
        self.rev = 0
        if css_text:
            self.add(css_text)

    @property
    def raw_css(self):
        return "\n".join(self._raw_parts)

    def is_empty(self):
        return len(self.rules) == 0

    def add(self, css_text):
        src = str(css_text or "")
        if not src.strip():
            return
        self._raw_parts.append(src)
        cleaned = _strip_comments(src)
        _parse_rules_block(cleaned, "", self.rules, self._order)
        self.rev += 1

    def resolve_tokens(self, ctx, base_palette, base_web_tokens):
        """Resolve `:root` tokens for `ctx` into `(palette_dict, web_tokens_dict, vars_dict)`."""
        pal = dict(base_palette)
        wtok = dict(base_web_tokens)
        vars_dict = {}
        is_mono = bool(pal.get("mono"))

        for rule in self.rules:
            if not rule["sel"].get("root"):
                continue
            if not matches_media(rule["media"], ctx):
                continue
            for k, v in rule["decls"]:
                if k.startswith("--"):
                    vars_dict[k] = v

        # Expand var(--...) inside vars_dict and map onto palette & web tokens
        resolved_vars = {}
        for k, v in vars_dict.items():
            resolved_vars[k] = expand_vars(v, vars_dict)

        for k, rv in resolved_vars.items():
            wk = _VAR_TO_WEB.get(k)
            if wk and rv:
                wtok[wk] = rv
            pk = _VAR_TO_PALETTE.get(k)
            if pk and rv:
                col = resolve_color(pal, rv, fallback=None, vars_dict=resolved_vars)
                if col is not None:
                    if not is_mono or pk in ("white", "text", "muted", "accent", "focus", "border", "ok", "warn", "err"):
                        pal[pk] = col

        return pal, wtok, resolved_vars

    def resolve_for(self, comp, ctx, vars_dict=None):
        """Compute resolved style dictionary for `comp` sorted by CSS specificity + order."""
        vdict = vars_dict or {}
        matched = []
        for rule in self.rules:
            sel = rule["sel"]
            if sel.get("root"):
                continue
            if not _sel_matches_comp(sel, comp):
                continue
            if not matches_media(rule["media"], ctx):
                continue
            matched.append((sel["spec"], rule["order"], rule["decls"]))

        matched.sort(key=lambda it: (it[0], it[1]))
        out = {}
        for _spec, _order, decls in matched:
            for k, v in decls:
                if k.startswith("--"):
                    continue
                val = expand_vars(v, vdict)
                if k in _INT_PROPS:
                    px = _parse_int_px(val)
                    out[k] = px if px is not None else val
                else:
                    out[k] = val

        inline = getattr(comp, "style", None)
        if isinstance(inline, dict) and inline:
            for raw_k, raw_v in inline.items():
                k = str(raw_k).strip().lower().replace("-", "_")
                val = expand_vars(raw_v, vdict) if isinstance(raw_v, str) else raw_v
                if k in _INT_PROPS:
                    px = _parse_int_px(val)
                    out[k] = px if px is not None else val
                else:
                    out[k] = _strip_quotes(val) if isinstance(val, str) else val
        return out

    def to_web_css(self, scope=".pui-shell"):
        """Compile PylotCSS rules into scoped browser CSS (`@container` for mobile/tablet/desktop)."""
        if not self.rules:
            return ""
        chunks = []
        for rule in self.rules:
            wsel = _selector_to_web(rule["sel"], scope)
            if not wsel:
                continue
            body = _decls_to_web_css(rule["decls"], rule["sel"].get("root"))
            if not body:
                continue
            css_rule = "{}{{{}}}".format(wsel, body)
            mq = rule["media"]
            if not mq:
                chunks.append(css_rule)
                continue
            for clause in _split_top_level(mq, ","):
                wc = _clause_to_web_container(clause)
                if wc is None:
                    continue
                if wc == "":
                    chunks.append(css_rule)
                else:
                    chunks.append("{}{{{}}}".format(wc, css_rule))
        joined = "\n".join(chunks)
        # Defensively strip </style> sequences if present in literal content
        low = joined.lower()
        while "</style" in low:
            idx = low.index("</style")
            joined = joined[:idx] + joined[idx + 7 :]
            low = joined.lower()
        return joined


def parse_pcss(css_text):
    """Parse a PylotCSS string into a `StyleSheet` object."""
    return StyleSheet(css_text)
