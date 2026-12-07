/* PylotOS Shared Responsive 2B-2 Web Dashboard Renderer (window.PylotUIRenderer). */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.PylotUIRenderer = factory();
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const TK = "bg bar surface border text title muted accent focus".split(" ");
  const mkT = (s) => {
    const o = {};
    s.split(" ").forEach((v, i) => (o[TK[i]] = "#" + v));
    return o;
  };
  const THEMES = {
    dark: mkT("0B1120 0F172A 1E293B 334155 CBD5E1 F8FAFC 94A3B8 38BDF8 F59E0B"),
    light: mkT("F8FAFC E2E8F0 FFFFFF CBD5E1 1E293B 0F172A 64748B 0284C7 D97706"),
    high_contrast: mkT("000000 000000 0A0A0A FFFFFF FFFFFF FFFFFF 00FFFF 00FFFF FFFF00"),
  };
  const D0 = THEMES.dark;
  const ACCENTS = {
    cyan: D0.accent, gold: D0.focus, gold_hi: "#FBBF24", green: "#10B981", ok: "#10B981",
    warn: "#FBBF24", red: "#EF4444", err: "#EF4444", info: D0.accent, white: D0.title, muted: D0.muted,
  };

  const ICON_PATHS = {
    home: "M3 10.5L12 3l9 7.5V20h-6v-6H9v6H3z",
    wifi: "M2 8.5a14 14 0 0 1 20 0M5.5 12a9 9 0 0 1 13 0M9 15.5a4 4 0 0 1 6 0M12 19h.01",
    ble: "M7 7l10 10-5 5V2l5 5L7 17",
    battery: "M2 7h17v10H2zM21 10v4",
    bolt: "M13 2L4 14h7l-1 8 9-12h-7z",
    cpu: "M7 7h10v10H7zM9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3",
    temp: "M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0z",
    settings: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12 2v3M12 19v3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M2 12h3M19 12h3",
    apps: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
    terminal: "M4 5h16v14H4zM7 9l3 3-3 3M12 15h5",
    shield: "M12 2l8 4v6c0 5-3.4 8.5-8 10-4.6-1.5-8-5-8-10V6z",
    bell: "M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M10 21h4",
    cloud: "M6 19h11a4 4 0 0 0 1-7.9A5.5 5.5 0 0 0 7.2 9.5 4 4 0 0 0 6 19z",
    sd: "M6 3h9l3 3v15H6zM10 6v4M13 6v4",
    play: "M6 4l14 8-14 8z",
    check: "M4 12l5 5 11-11",
    warn: "M12 3L2 20h20zM12 9v5M12 17h.01",
    error: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM9 9l6 6M15 9l-6 6",
    chart: "M4 20h16M7 16v-5M12 16V8M17 16v-9",
    info: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM12 11v5M12 7h.01",
    lock: "M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4",
  };

  const EM = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" };
  const E = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => EM[c]);
  const AC = (k) => {
    const v = ACCENTS[String(k || "cyan").toLowerCase()];
    return typeof v === "string" ? v : D0.accent;
  };
  const D = (c, b, x = "") => `<div class="pui-${c}"${x}>${b}</div>`;
  const S = (c, b, x = "") => `<span class="pui-${c}"${x}>${b}</span>`;
  const K = (n) => (n.children || []).map(renderNodeHtml).join("");
  const A = (a, id, x = "") => ` data-pui-act="${a}" data-pui-id="${id}"${x}`;
  const NA = (n) => ` min="${E(n.min ?? 0)}" max="${E(n.max ?? 100)}" step="${E(n.step ?? 1)}" value="${E(n.value ?? 0)}"`;

  function clsList(n) {
    return String((n && n.cls) || "")
      .trim()
      .split(/\s+/)
      .filter((c) => /^[A-Za-z0-9_-]+$/.test(c))
      .map((c) => "pui-cls-" + c)
      .join(" ");
  }

  function inlineStyleCss(n) {
    const st = n && typeof n.style === "object" ? n.style : null;
    if (!st) return "";
    const out = [];
    const safeVal = (v) => String(v == null ? "" : v).replace(/[;<>"']/g, "").trim();
    if (st.display) out.push("display:" + safeVal(st.display));
    if (st.color) out.push("color:" + safeVal(st.color));
    if (st.background) out.push("background:" + safeVal(st.background));
    if (st.border_color || st["border-color"]) out.push("border-color:" + safeVal(st.border_color || st["border-color"]));
    const bw = st.border_width ?? st["border-width"];
    if (bw !== undefined && bw !== null && bw !== "") out.push("border-width:" + (typeof bw === "number" ? bw + "px" : safeVal(bw)));
    const br = st.border_radius ?? st["border-radius"];
    if (br !== undefined && br !== null && br !== "") out.push("border-radius:" + (typeof br === "number" ? br + "px" : safeVal(br)));
    const pad = st.padding;
    if (pad !== undefined && pad !== null && pad !== "") out.push("padding:" + (typeof pad === "number" ? pad + "px" : safeVal(pad)));
    const gap = st.gap;
    if (gap !== undefined && gap !== null && gap !== "") out.push("gap:" + (typeof gap === "number" ? gap + "px" : safeVal(gap)));
    if (st.accent) out.push("border-top-color:" + safeVal(st.accent));
    return out.join(";");
  }

  function nodeAttr(n, baseStyle = "") {
    const id = n && n.id ? ` data-pui-node="${E(n.id)}"` : "";
    const tp = n && n.type ? ` data-pui-type="${E(n.type)}"` : "";
    const stParts = [];
    if (baseStyle) stParts.push(baseStyle);
    const extraSt = inlineStyleCss(n);
    if (extraSt) stParts.push(extraSt);
    const st = stParts.length ? ` style="${E(stParts.join(";"))}"` : "";
    return `${id}${tp}${st}`;
  }

  function withCls(baseClass, n) {
    const extra = clsList(n);
    return extra ? `${baseClass} ${extra}` : baseClass;
  }

  function iconSvg(name, size) {
    const d = ICON_PATHS[String(name || "").trim().toLowerCase()];
    if (typeof d !== "string") return "";
    const z = +(size || 14);
    return `<svg class="pui-ico" width="${z}" height="${z}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px;margin-right:5px"><path d="${d}"/></svg>`;
  }

  const R = {
    __proto__: null,
    grid: (n) => D(withCls("grid", n), K(n), nodeAttr(n, `--pui-cols:${Math.max(1, +(n.cols || 2))}`)),
    row: (n) => D(withCls("row", n), K(n), nodeAttr(n)),
    col: (n) => D(withCls("stack", n), K(n), nodeAttr(n)),
    card: (n, _, ac) => D(withCls("card", n), (n.title ? D("ctitle", E(n.title)) : "") + D("stack", K(n)), nodeAttr(n, n.accent ? `border-top:2px solid ${ac}` : "")),
    divider: (n) => D(withCls("div", n), E(n.label || ""), nodeAttr(n)),
    metric: (n, _, ac) => D(withCls("card", n), D("ctitle", E(n.label)) + D("mval", E(n.value) + S("munit", E(n.unit || ""), ` style="color:${ac}"`)) + (n.trend ? D("mtrend", E(n.trend)) : ""), nodeAttr(n, `border-top:2px solid ${ac}`)),
    gauge: (n, _, ac) => {
      const mn = +(n.min || 0), mx = +(n.max || 100), v = +(n.value || 0);
      const dash = Math.round(Math.max(0, Math.min(1, mx === mn ? 0 : (v - mn) / (mx - mn))) * 126);
      const p = (c, x = "") => `<path d="M16 62 A44 44 0 0 1 104 62" fill="none" stroke="${c}" stroke-width="10" stroke-linecap="round"${x}/>`;
      return D(withCls("card pui-gauge", n), D("ctitle", E(n.label)) + `<svg width="120" height="72" viewBox="0 0 120 72">${p("#334155")}${p(ac, ` stroke-dasharray="${dash} 140"`)}</svg>` + D("mval", E(n.value) + S("munit", E(n.unit || "")), ' style="font-size:1.3rem;margin-top:-18px"'), nodeAttr(n, `border-top:2px solid ${ac}`));
    },
    progress: (n, _, ac) => {
      const pct = Math.max(0, Math.min(100, Math.round((100 * +(n.value || 0)) / (+(n.max || 100) || 1))));
      return D(withCls("ctrl", n), D("ctrl-top", S("lbl", E(n.label)) + S("sub", pct + "%")) + D("pbar", D("pfill", "", ` style="width:${pct}%;background:${ac}"`)), nodeAttr(n));
    },
    sparkline: (n, _, ac) => {
      const pts = Array.isArray(n.data) ? n.data.map(Number).filter(Number.isFinite) : [];
      const mn = pts.length ? Math.min(...pts) : 0, mx = pts.length ? Math.max(...pts) : 1, sp = mx - mn || 1;
      const d = pts.map((v, i) => `${i ? "L" : "M"}${((pts.length > 1 ? i / (pts.length - 1) : 0.5) * 200).toFixed(1)},${(52 - ((v - mn) / sp) * 44).toFixed(1)}`).join(" ");
      return D(withCls("card", n), D("ctrl-top", S("ctitle", E(n.label), ' style="margin:0"') + S("kv-v", `${E(pts.length ? pts[pts.length - 1] : "--")} ${E(n.unit || "")}`, ` style="color:${ac}"`)) + `<svg viewBox="0 0 200 56" style="width:100%;height:54px;display:block" preserveAspectRatio="none"><path d="${d}" fill="none" stroke="${ac}" stroke-width="2.5" stroke-linejoin="round"/></svg>`, nodeAttr(n));
    },
    badge: (n) => {
      const c = AC(n.tone || "info");
      return D(withCls("kv", n), S("kv-k", E(n.label)) + S("pill", E(n.text), ` style="color:${c};border-color:${c}"`), nodeAttr(n));
    },
    kv: (n) => D(withCls("kv", n), S("kv-k", E(n.label)) + S("kv-v", E(n.value)), nodeAttr(n)),
    button: (n, id) => `<button type="button" class="${withCls(`pui-btn pui-btn-${E(n.variant || "primary")}`, n)}"${A("click", id)}${nodeAttr(n)}>${E(n.label)}</button>`,
    switch: (n, id) => D(withCls("ctrl-top", n), S("lbl", E(n.label)) + `<button type="button" class="pui-sw${n.value ? " on" : ""}"${A("toggle", id, ` data-pui-val="${n.value ? 0 : 1}"`)}></button>`, nodeAttr(n)),
    slider: (n, id) => D(withCls("ctrl", n), D("ctrl-top", S("lbl", E(n.label)) + S("kv-v", E(n.value) + E(n.unit || ""), ` data-pui-val-lbl="${id}"`)) + `<input type="range"${NA(n)}${A("slider", id, ` data-pui-unit="${E(n.unit || "")}"`)}>`, nodeAttr(n)),
    select: (n, id) => D(withCls("ctrl", n), S("lbl", E(n.label)) + `<select${A("change", id)}>${(n.options || []).map((o) => `<option value="${E(o)}"${String(o) === String(n.value) ? " selected" : ""}>${E(o)}</option>`).join("")}</select>`, nodeAttr(n)),
    number: (n, id) => D(withCls("ctrl", n), S("lbl", E(n.label)) + `<input type="number"${NA(n)}${A("number", id)}>`, nodeAttr(n)),
    text: (n, id) => D(withCls("ctrl", n), S("lbl", E(n.label)) + `<input type="${n.password ? "password" : "text"}" value="${E(n.value || "")}" placeholder="${E(n.placeholder || "")}"${A("text", id)}>`, nodeAttr(n)),
    list: (n, id) => D(withCls("stack", n), (n.items || []).map((it, i) => `<button type="button" class="pui-btn pui-btn-secondary" style="display:flex;justify-content:space-between"${A("select", id, ` data-pui-val="${i}"`)}><span>${E(it.label || it)}</span>${S("sub", E(it.value || ""))}</button>`).join(""), nodeAttr(n)),
  };

  function renderNodeHtml(n) {
    const fn = n && typeof n === "object" && R[n.type];
    return fn ? fn(n, E(n.id || ""), AC(n.accent)) : "";
  }

  function renderModelHtml(model) {
    const m = model || {};
    const tn = String(m.theme || "dark").toLowerCase();
    const tok = { ...(THEMES[tn] && THEMES[tn].bg ? THEMES[tn] : D0), ...(m.theme_tokens || {}) };
    const screens = Array.isArray(m.screens) ? m.screens : [];
    const idx = Math.max(0, Math.min(screens.length - 1, +(m.active_screen || 0)));
    const cur = screens[idx], b = m.board || {};
    const sub = [b.hostname || b.board_id || "", b.chip || "", b.display || "", b.input || ""].filter(Boolean).join(" · ");
    const nf = m.notifications && typeof m.notifications === "object" ? m.notifications : null;
    const unread = nf && +(nf.unread || 0) > 0 ? +nf.unread : 0;
    const wc = AC("warn");
    const badge = unread ? S("pill", iconSvg("bell", 12) + unread, ` style="color:${wc};border-color:${wc}"`) : "";
    const tabs = screens.length > 1
      ? D("tabs", screens.map((s, i) => `<button type="button" class="pui-tab${i === idx ? " active" : ""}" data-pui-tab="${i}">${iconSvg(s.icon, 13)}${E(s.title || "Tab " + (i + 1))}</button>`).join(""))
      : "";
    const body = cur && Array.isArray(cur.children) && cur.children.length
      ? cur.children.map(renderNodeHtml).join("")
      : D("empty", "No active UI widgets.");
    const act = nf && nf.active ? nf.active : null;
    const tMsg = act ? act.message : m.toast;
    const tLvl = act ? String(act.level || "info") : "info";
    const tc = AC(tLvl);
    const toast = tMsg
      ? D("toast", iconSvg((act && act.icon) || "bell", 14) + E(tMsg), ` data-pui-level="${E(tLvl)}" style="border-color:${tc};color:${tc}"`)
      : "";
    const rawCss = typeof m.custom_css === "string" ? m.custom_css.replace(/<\/style/gi, "") : "";
    const styleEl = rawCss ? `<style data-pui-custom="1">${rawCss}</style>` : "";
    return D(
      withCls("shell", cur),
      styleEl + D("hdr", `<div>${D("title", E(m.title || "PylotOS"))}${D("sub", E(sub))}</div>${badge}`) + tabs + D("stack", body) + toast,
      `${cur && cur.id ? ` data-pui-node="${E(cur.id)}"` : ""} data-pui-theme="${E(tn)}" style="${TK.map((k) => `--pui-${k}:${E(tok[k])}`).join(";")}"`
    );
  }

  function mount(container, model, onEvent) {
    if (!container) return;
    container.innerHTML = renderModelHtml(model);
    if (typeof onEvent !== "function") return;
    container.querySelectorAll("[data-pui-tab]").forEach((el) =>
      el.addEventListener("click", () => onEvent({ id: "__screen__", type: "screen", value: +el.dataset.puiTab }))
    );
    container.querySelectorAll("[data-pui-act]").forEach((el) => {
      const act = el.dataset.puiAct, id = el.dataset.puiId;
      if (act === "click") el.addEventListener("click", () => onEvent({ id, type: "click", value: true }));
      else if (act === "toggle") el.addEventListener("click", () => onEvent({ id, type: "change", value: el.dataset.puiVal === "1" }));
      else if (act === "select") el.addEventListener("click", () => onEvent({ id, type: "select", value: +el.dataset.puiVal }));
      else if (act === "slider" || act === "number" || act === "change" || act === "text") {
        if (act === "slider") {
          el.addEventListener("input", () => {
            const lbl = container.querySelector(`[data-pui-val-lbl="${id}"]`);
            if (lbl) lbl.textContent = el.value + (el.dataset.puiUnit || "");
          });
        }
        const isNum = act === "slider" || act === "number";
        el.addEventListener("change", () => onEvent({ id, type: "change", value: isNum ? +el.value : el.value }));
      }
    });
  }

  return { ACCENTS, THEMES, ICON_PATHS, iconSvg, renderNodeHtml, renderModelHtml, mount };
});
