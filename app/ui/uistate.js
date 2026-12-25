"use strict";
(function uiState() {
  const STAMP = "inkbeat.stamp";
  const snap = () => {
    const out = {};
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k.startsWith("inkbeat.") && k !== STAMP) out[k] = localStorage.getItem(k);
    }
    return out;
  };
  const text = (o) => JSON.stringify(Object.keys(o).sort().map((k) => [k, o[k]]));
  let last = "";
  try {
    const x = new XMLHttpRequest();
    x.open("GET", "/api/ui_state", false);
    x.send();
    const r = x.status === 200 ? JSON.parse(x.responseText) : null;
    if (r && r.stamp > +(localStorage.getItem(STAMP) || 0)) {
      Object.keys(snap()).forEach((k) => { if (!(k in r.keys)) localStorage.removeItem(k); });
      Object.entries(r.keys).forEach(([k, v]) => localStorage.setItem(k, v));
      localStorage.setItem(STAMP, String(r.stamp));
      last = text(snap());
    }
  } catch (e) {
    console.warn(e);
  }
  const push = (leaving) => {
    try {
      const keys = snap(), now = text(keys);
      if (now === last || !Object.keys(keys).length) return;
      const stamp = Date.now(), body = JSON.stringify({ stamp, keys });
      last = now;
      localStorage.setItem(STAMP, String(stamp));
      if (leaving && navigator.sendBeacon) { navigator.sendBeacon("/api/ui_state", new Blob([body], { type: "application/json" })); return; }
      fetch("/api/ui_state", { method: "POST", headers: { "Content-Type": "application/json" }, body }).then((r) => { if (!r.ok) last = ""; }).catch(() => { last = ""; });
    } catch (e) {
      console.warn(e);
    }
  };
  setInterval(push, 3000);
  addEventListener("pagehide", () => push(true));
})();
