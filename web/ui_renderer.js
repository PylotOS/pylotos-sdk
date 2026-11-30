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

  function renderModelHtml(model) {
    const m = model || {};
    const screens = Array.isArray(m.screens) ? m.screens : [];
    const activeIdx = Math.max(0, Math.min(screens.length - 1, Number(m.active_screen || 0)));
    const cur = screens[activeIdx];
    const b = m.board || {};
    const sub = [b.hostname || b.board_id || "", b.chip || "", b.display || "", b.input || ""]
      .filter(Boolean)
      .join(" · ");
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
    const toastHtml = m.toast ? '<div class="pui-toast">' + esc(m.toast) + "</div>" : "";
    return (
      '<div class="pui-shell">' +
      '<div class="pui-hdr"><div><div class="pui-title">' +
      esc(m.title || "PylotOS") +
      '</div><div class="pui-sub">' +
      esc(sub) +
      "</div></div></div>" +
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
    renderNodeHtml,
    renderModelHtml,
    mount,
  };
});
