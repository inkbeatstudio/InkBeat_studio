"use strict";
const RING = { live: new Set(), last: new WeakMap(), raf: 0, spin: 1400, C: 2 * Math.PI * 15 };
function ringRead(fill) {
  if (!fill) return null;
  const w = fill.style.width;
  if (w && w.endsWith("%")) return Math.max(0, Math.min(1, parseFloat(w) / 100));
  const m = /scaleX\(([\d.]+)\)/.exec(fill.style.transform || "");
  if (m) return Math.max(0, Math.min(1, parseFloat(m[1])));
  return null;
}
function ringPaint(r) {
  const v = r.shown;
  r.arc.style.strokeDashoffset = (RING.C * (1 - v)).toFixed(2);
  const t = r.indet ? "" : Math.round(v * 100) + "";
  if (r.num.textContent !== t) r.num.textContent = t;
  r.el.classList.toggle("pb-indet", r.indet);
}
function ringTick(now) {
  RING.raf = 0;
  for (const r of RING.live) {
    if (!r.el.isConnected) { RING.live.delete(r); r.mo.disconnect(); continue; }
    const dt = Math.min(100, now - (r.t || now));
    r.t = now;
    const d = r.target - r.shown;
    if (Math.abs(d) > 0.0005) {
      r.shown += d * Math.min(1, dt / 420);
      if (Math.abs(r.target - r.shown) < 0.001) r.shown = r.target;
      ringPaint(r);
    }
    const host = r.el.parentElement;
    if (host) RING.last.set(host, { v: r.shown, at: now });
  }
  if (RING.live.size) RING.raf = requestAnimationFrame(ringTick);
}
function ringUpgrade(pb) {
  if (pb.dataset.ring) return;
  pb.dataset.ring = "1";
  pb.classList.add("pb-ring");
  const fill = pb.querySelector(":scope > div");
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 36 36");
  svg.setAttribute("class", "pb-svg");
  svg.innerHTML = `<circle class="pb-track" cx="18" cy="18" r="15"/><circle class="pb-val" cx="18" cy="18" r="15" stroke-dasharray="${RING.C.toFixed(2)}" stroke-dashoffset="${RING.C.toFixed(2)}"/><circle class="pb-comet" cx="18" cy="18" r="15" stroke-dasharray="14 ${(RING.C - 14).toFixed(2)}"/>`;
  const num = document.createElement("span");
  num.className = "pb-num";
  pb.prepend(svg, num);
  svg.querySelector(".pb-comet").style.animationDelay = `-${Math.round(performance.now() % RING.spin)}ms`;
  const v = ringRead(fill);
  const prev = pb.parentElement && RING.last.get(pb.parentElement);
  const start = prev && performance.now() - prev.at < 4000 && (v == null || v >= prev.v - 0.02) ? prev.v : v || 0;
  const r = { el: pb, fill, arc: svg.querySelector(".pb-val"), num, shown: start, target: v == null ? start : v, indet: v == null, t: 0, mo: null };
  r.mo = new MutationObserver(() => {
    const x = ringRead(r.fill);
    r.indet = x == null;
    if (x == null) return;
    if (x < r.target - 0.05) r.shown = x;
    r.target = x;
    if (!RING.raf) RING.raf = requestAnimationFrame(ringTick);
  });
  if (fill) r.mo.observe(fill, { attributes: true, attributeFilter: ["style"] });
  ringPaint(r);
  RING.live.add(r);
  if (!RING.raf) RING.raf = requestAnimationFrame(ringTick);
}
function ringScan(root) {
  if (!root || root.nodeType !== 1) return;
  if (root.classList.contains("pbar")) ringUpgrade(root);
  root.querySelectorAll(".pbar").forEach(ringUpgrade);
}
new MutationObserver((muts) => {
  for (const mu of muts) for (const n of mu.addedNodes) ringScan(n);
}).observe(document.documentElement, { childList: true, subtree: true });
document.addEventListener("DOMContentLoaded", () => ringScan(document.body));
