/**
 * PylotOS Shared Responsive 2B-2 Web Dashboard Renderer (`window.PylotUIRenderer`).
 *
 * Renders the declarative JSON UI tree emitted by `pylotos.ui.App` (via `:80`/`:443`
 * or `:8266/api/ui/state`) into responsive Desktop, Tablet, and Mobile HTML/SVG cards
 * using the official PylotOS 2B-2 Aviator color tokens.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.PylotUIRenderer = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const ACCENTS = {
    cyan: "#38BDF8",
    gold: "#F59E0B",
    gold_hi: "#FBBF24",
    green: "#10B981",
    ok: "#10B981",
    warn: "#FBBF24",
    red: "#EF4444",
    err: "#EF4444",
    info: "#38BDF8",
    white: "#F8FAFC",
    muted: "#94A3B8",
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function accentColor(name) {
    return ACCENTS[String(name || "cyan").toLowerCase()] || ACCENTS.cyan;
  }

  function renderNodeHtml(n) {
    if (!n || typeof n !== "object") return "";
    const k = n.type;
    const id = esc(n.id || "");
    const ac = accentColor(n.accent);

    if (k === "grid") {
      const cols = Math.max(1, Number(n.cols || 2));
      return (
        '<div class="pui-grid" style="--pui-cols:' +
        cols +
        '">' +
        (n.children || []).map(renderNodeHtml).join("") +
        "</div>"
      );
    }
    if (k === "row") {
      return '<div class="pui-row">' + (n.children || []).map(renderNodeHtml).join("") + "</div>";
    }
    if (k === "col") {
      return '<div class="pui-stack">' + (n.children || []).map(renderNodeHtml).join("") + "</div>";
    }
    if (k === "card") {
      const borderTop = n.accent ? ' style="border-top:2px solid ' + ac + '"' : "";
      return (
        '<div class="pui-card"' +
        borderTop +
        ">" +
        (n.title ? '<div class="pui-ctitle">' + esc(n.title) + "</div>" : "") +
        '<div class="pui-stack">' +
        (n.children || []).map(renderNodeHtml).join("") +
        "</div></div>"
      );
    }
    if (k === "divider") {
      return '<div class="pui-div">' + esc(n.label || "") + "</div>";
    }
    if (k === "metric") {
      return (
        '<div class="pui-card" style="border-top:2px solid ' +
        ac +
        '"><div class="pui-ctitle">' +
        esc(n.label) +
        '</div><div class="pui-mval">' +
        esc(n.value) +
        '<span class="pui-munit" style="color:' +
        ac +
        '">' +
        esc(n.unit || "") +
        "</span></div>" +
        (n.trend ? '<div class="pui-mtrend">' + esc(n.trend) + "</div>" : "") +
        "</div>"
      );
    }
    if (k === "gauge") {
      const mn = Number(n.min || 0);
      const mx = Number(n.max || 100);
      const v = Number(n.value || 0);
      const pct = Math.max(0, Math.min(1, mx === mn ? 0 : (v - mn) / (mx - mn)));
      const dash = Math.round(pct * 126);
      return (
        '<div class="pui-card pui-gauge" style="border-top:2px solid ' +
        ac +
        '"><div class="pui-ctitle">' +
        esc(n.label) +
        '</div><svg width="120" height="72" viewBox="0 0 120 72">' +
        '<path d="M16 62 A44 44 0 0 1 104 62" fill="none" stroke="#334155" stroke-width="10" stroke-linecap="round"/>' +
        '<path d="M16 62 A44 44 0 0 1 104 62" fill="none" stroke="' +
        ac +
        '" stroke-width="10" stroke-linecap="round" stroke-dasharray="' +
        dash +
        ' 140"/></svg><div class="pui-mval" style="font-size:1.3rem;margin-top:-18px">' +
        esc(n.value) +
        '<span class="pui-munit">' +
        esc(n.unit || "") +
        "</span></div></div>"
      );
    }
    if (k === "progress") {
      const pct = Math.max(0, Math.min(100, Math.round((100 * Number(n.value || 0)) / (Number(n.max || 100) || 1))));
      return (
        '<div class="pui-ctrl"><div class="pui-ctrl-top"><span class="pui-lbl">' +
        esc(n.label) +
        '</span><span class="pui-sub">' +
        pct +
        '%</span></div><div class="pui-pbar"><div class="pui-pfill" style="width:' +
        pct +
        "%;background:" +
        ac +
        '"></div></div></div>'
      );
    }
    if (k === "sparkline") {
      const pts = Array.isArray(n.data) ? n.data.map(Number).filter(Number.isFinite) : [];
      const mn = pts.length ? Math.min.apply(null, pts) : 0;
      const mx = pts.length ? Math.max.apply(null, pts) : 1;
      const sp = mx - mn || 1;
      const d = pts
        .map(
          (v, i) =>
            (i ? "L" : "M") +
            ((pts.length > 1 ? i / (pts.length - 1) : 0.5) * 200).toFixed(1) +
            "," +
            (52 - ((v - mn) / sp) * 44).toFixed(1)
        )
        .join(" ");
      const last = pts.length ? pts[pts.length - 1] : "--";
      return (
        '<div class="pui-card"><div class="pui-ctrl-top"><span class="pui-ctitle" style="margin:0">' +
        esc(n.label) +
        '</span><span class="pui-kv-v" style="color:' +
        ac +
        '">' +
        esc(last) +
        " " +
        esc(n.unit || "") +
        '</span></div><svg viewBox="0 0 200 56" style="width:100%;height:54px;display:block" preserveAspectRatio="none"><path d="' +
        d +
        '" fill="none" stroke="' +
        ac +
        '" stroke-width="2.5" stroke-linejoin="round"/></svg></div>'
      );
    }
    if (k === "badge") {
      const bc = accentColor(n.tone || "info");
      return (
        '<div class="pui-kv"><span class="pui-kv-k">' +
        esc(n.label) +
        '</span><span class="pui-pill" style="color:' +
        bc +
        ";border-color:" +
        bc +
        '">' +
        esc(n.text) +
        "</span></div>"
      );
    }
    if (k === "kv") {
      return (
        '<div class="pui-kv"><span class="pui-kv-k">' +
        esc(n.label) +
        '</span><span class="pui-kv-v">' +
        esc(n.value) +
        "</span></div>"
      );
    }
    if (k === "button") {
      return (
        '<button type="button" class="pui-btn pui-btn-' +
        esc(n.variant || "primary") +
        '" data-pui-act="click" data-pui-id="' +
        id +
        '">' +
        esc(n.label) +
        "</button>"
      );
    }
    if (k === "switch") {
      return (
        '<div class="pui-ctrl-top"><span class="pui-lbl">' +
        esc(n.label) +
        '</span><button type="button" class="pui-sw' +
        (n.value ? " on" : "") +
        '" data-pui-act="toggle" data-pui-id="' +
        id +
        '" data-pui-val="' +
        (n.value ? "0" : "1") +
        '"></button></div>'
      );
    }
    if (k === "slider") {
      return (
        '<div class="pui-ctrl"><div class="pui-ctrl-top"><span class="pui-lbl">' +
        esc(n.label) +
        '</span><span class="pui-kv-v" data-pui-val-lbl="' +
        id +
        '">' +
        esc(n.value) +
        esc(n.unit || "") +
        '</span></div><input type="range" min="' +
        esc(n.min != null ? n.min : 0) +
        '" max="' +
        esc(n.max != null ? n.max : 100) +
        '" step="' +
        esc(n.step != null ? n.step : 1) +
        '" value="' +
        esc(n.value != null ? n.value : 0) +
        '" data-pui-act="slider" data-pui-id="' +
        id +
        '" data-pui-unit="' +
        esc(n.unit || "") +
        '"></div>'
      );
    }
    if (k === "select") {
      const opts = (n.options || [])
        .map(
          (o) =>
            '<option value="' +
            esc(o) +
            '"' +
            (String(o) === String(n.value) ? " selected" : "") +
            ">" +
            esc(o) +
            "</option>"
        )
        .join("");
      return (
        '<div class="pui-ctrl"><span class="pui-lbl">' +
        esc(n.label) +
        '</span><select data-pui-act="change" data-pui-id="' +
        id +
        '">' +
        opts +
        "</select></div>"
      );
    }
    if (k === "number") {
      return (
        '<div class="pui-ctrl"><span class="pui-lbl">' +
        esc(n.label) +
        '</span><input type="number" min="' +
        esc(n.min != null ? n.min : 0) +
        '" max="' +
        esc(n.max != null ? n.max : 100) +
        '" step="' +
        esc(n.step != null ? n.step : 1) +
        '" value="' +
        esc(n.value != null ? n.value : 0) +
        '" data-pui-act="number" data-pui-id="' +
        id +
        '"></div>'
      );
    }
    if (k === "text") {
      return (
        '<div class="pui-ctrl"><span class="pui-lbl">' +
        esc(n.label) +
        '</span><input type="' +
        (n.password ? "password" : "text") +
        '" value="' +
        esc(n.value || "") +
        '" placeholder="' +
        esc(n.placeholder || "") +
        '" data-pui-act="text" data-pui-id="' +
        id +
        '"></div>'
      );
    }
    if (k === "list") {
      return (
        '<div class="pui-stack">' +
        (n.items || [])
          .map(
            (it, i) =>
              '<button type="button" class="pui-btn pui-btn-secondary" style="display:flex;justify-content:space-between" data-pui-act="select" data-pui-id="' +
              id +
              '" data-pui-val="' +
              i +
              '"><span>' +
              esc(it.label || it) +
              '</span><span class="pui-sub">' +
              esc(it.value || "") +
              "</span></button>"
          )
          .join("") +
        "</div>"
      );
    }
    return "";
  }

  const THEMES = {
    dark: {
      bg: "#0B1120",
      bar: "#0F172A",
      surface: "#1E293B",
      border: "#334155",
      text: "#CBD5E1",
      title: "#F8FAFC",
      muted: "#94A3B8",
      accent: "#38BDF8",
      focus: "#F59E0B",
    },
    light: {
      bg: "#F8FAFC",
      bar: "#E2E8F0",
      surface: "#FFFFFF",
      border: "#CBD5E1",
      text: "#1E293B",
      title: "#0F172A",
      muted: "#64748B",
      accent: "#0284C7",
      focus: "#D97706",
    },
    high_contrast: {
      bg: "#000000",
      bar: "#000000",
      surface: "#0A0A0A",
      border: "#FFFFFF",
      text: "#FFFFFF",
      title: "#FFFFFF",
      muted: "#00FFFF",
      accent: "#00FFFF",
      focus: "#FFFF00",
    },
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
  };

  function iconSvg(name, size) {
    const key = String(name || "").trim().toLowerCase();
    const d = ICON_PATHS[key];
    if (!d) return "";
    const sz = Number(size || 14);
    return (
      '<svg class="pui-ico" width="' +
      sz +
      '" height="' +
      sz +
      '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
      'stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px;margin-right:5px">' +
      '<path d="' +
      d +
      '"/></svg>'
    );
  }

  function renderModelHtml(model) {
    const m = model || {};
    const themeName = String(m.theme || "dark").toLowerCase();
    const tok = Object.assign({}, THEMES[themeName] || THEMES.dark, m.theme_tokens || {});
    const themeStyle =
      "--pui-bg:" +
      tok.bg +
      ";--pui-bar:" +
      tok.bar +
      ";--pui-surface:" +
      tok.surface +
      ";--pui-border:" +
      tok.border +
      ";--pui-text:" +
      tok.text +
      ";--pui-title:" +
      tok.title +
      ";--pui-muted:" +
      tok.muted +
      ";--pui-accent:" +
      tok.accent +
      ";--pui-focus:" +
      tok.focus;
    const screens = Array.isArray(m.screens) ? m.screens : [];
    const activeIdx = Math.max(0, Math.min(screens.length - 1, Number(m.active_screen || 0)));
    const cur = screens[activeIdx];
    const b = m.board || {};
    const sub = [b.hostname || b.board_id || "", b.chip || "", b.display || "", b.input || ""]
      .filter(Boolean)
      .join(" · ");
    const notif = m.notifications && typeof m.notifications === "object" ? m.notifications : null;
    const unread = notif && Number(notif.unread || 0) > 0 ? Number(notif.unread) : 0;
    const badgeHtml = unread
      ? '<span class="pui-pill" style="color:' +
        accentColor("warn") +
        ";border-color:" +
        accentColor("warn") +
        '">' +
        iconSvg("bell", 12) +
        unread +
        "</span>"
      : "";
    const tabsHtml =
      screens.length > 1
        ? '<div class="pui-tabs">' +
          screens
            .map(
              (s, i) =>
                '<button type="button" class="pui-tab' +
                (i === activeIdx ? " active" : "") +
                '" data-pui-tab="' +
                i +
                '">' +
                iconSvg(s.icon, 13) +
                esc(s.title || "Tab " + (i + 1)) +
                "</button>"
            )
            .join("") +
          "</div>"
        : "";
    const bodyHtml =
      cur && Array.isArray(cur.children) && cur.children.length
        ? cur.children.map(renderNodeHtml).join("")
        : '<div class="pui-empty">No active UI widgets.</div>';
    const actNotif = notif && notif.active ? notif.active : null;
    const toastMsg = actNotif ? actNotif.message : m.toast;
    const toastLevel = actNotif ? String(actNotif.level || "info") : "info";
    const toastCol = accentColor(toastLevel);
    const toastHtml = toastMsg
      ? '<div class="pui-toast" data-pui-level="' +
        esc(toastLevel) +
        '" style="border-color:' +
        toastCol +
        ";color:" +
        toastCol +
        '">' +
        iconSvg((actNotif && actNotif.icon) || "bell", 14) +
        esc(toastMsg) +
        "</div>"
      : "";
    return (
      '<div class="pui-shell" data-pui-theme="' +
      esc(themeName) +
      '" style="' +
      themeStyle +
      '">' +
      '<div class="pui-hdr"><div><div class="pui-title">' +
      esc(m.title || "PylotOS") +
      '</div><div class="pui-sub">' +
      esc(sub) +
      "</div></div>" +
      badgeHtml +
      "</div>" +
      tabsHtml +
      '<div class="pui-stack">' +
      bodyHtml +
      "</div>" +
      toastHtml +
      "</div>"
    );
  }

  function mount(container, model, onEvent) {
    if (!container) return;
    container.innerHTML = renderModelHtml(model);
    if (typeof onEvent !== "function") return;
    container.querySelectorAll("[data-pui-tab]").forEach((el) => {
      el.addEventListener("click", () =>
        onEvent({ id: "__screen__", type: "screen", value: Number(el.dataset.puiTab) })
      );
    });
    container.querySelectorAll("[data-pui-act]").forEach((el) => {
      const act = el.dataset.puiAct;
      const id = el.dataset.puiId;
      if (act === "click") {
        el.addEventListener("click", () => onEvent({ id, type: "click", value: true }));
      } else if (act === "toggle") {
        el.addEventListener("click", () =>
          onEvent({ id, type: "change", value: el.dataset.puiVal === "1" })
        );
      } else if (act === "select") {
        el.addEventListener("click", () =>
          onEvent({ id, type: "select", value: Number(el.dataset.puiVal) })
        );
      } else if (act === "slider") {
        el.addEventListener("input", () => {
          const lbl = container.querySelector('[data-pui-val-lbl="' + id + '"]');
          if (lbl) lbl.textContent = el.value + (el.dataset.puiUnit || "");
        });
        el.addEventListener("change", () => onEvent({ id, type: "change", value: Number(el.value) }));
      } else if (act === "number") {
        el.addEventListener("change", () => onEvent({ id, type: "change", value: Number(el.value) }));
      } else if (act === "change" || act === "text") {
        el.addEventListener("change", () => onEvent({ id, type: "change", value: el.value }));
      }
    });
  }

  return {
    ACCENTS,
    THEMES,
    ICON_PATHS,
    iconSvg,
    renderNodeHtml,
    renderModelHtml,
    mount,
  };
});
