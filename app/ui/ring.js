"use strict";
const RING = { live: new Set(), raf: 0 };
function ringRead(fill) {
  if (!fill) return null;
  const w = fill.style.width;
  if (w && w.endsWith("%")) return Math.max(0, Math.min(1, parseFloat(w) / 100));
  const m = /scaleX\(([\d.]+)\)/.exec(fill.style.transform || "");
  if (m) return Math.max(0, Math.min(1, parseFloat(m[1])));
  return null;
}
function ringHasOwnPct(r) {
  let t = "";
  for (const n of [r.wrap.previousElementSibling, r.wrap.nextElementSibling]) if (n && !n.classList.contains("pb-line")) t += n.textContent || "";
  return /\d\s*%/.test(t);
}
function ringPaint(r) {
  const v = ringRead(r.fill);
  r.el.classList.toggle("pb-indet", v == null);
  const t = v == null || ringHasOwnPct(r) ? "" : Math.round(v * 100) + "%";
  if (r.pct.textContent !== t) r.pct.textContent = t;
}
function ringTick() {
  RING.raf = 0;
  for (const r of RING.live) {
    if (!r.wrap.isConnected) { RING.live.delete(r); r.mo.disconnect(); continue; }
    if (r.dirty) { r.dirty = false; ringPaint(r); }
  }
}
function ringUpgrade(pb) {
  if (pb.dataset.ring || pb.closest(".pb-line") || pb.classList.contains("xm-total")) return;
  pb.dataset.ring = "1";
  const fill = pb.querySelector(":scope > div");
  const wrap = document.createElement("div");
  wrap.className = "pb-line";
  const pct = document.createElement("span");
  pct.className = "pb-pct";
  pb.replaceWith(wrap);
  wrap.append(pb, pct);
  const r = { el: pb, fill, wrap, pct, dirty: true, mo: null };
  r.mo = new MutationObserver(() => {
    r.dirty = true;
    if (!RING.raf) RING.raf = requestAnimationFrame(ringTick);
  });
  if (fill) r.mo.observe(fill, { attributes: true, attributeFilter: ["style"] });
  if (wrap.parentElement) r.mo.observe(wrap.parentElement, { childList: true, subtree: true, characterData: true });
  RING.live.add(r);
  ringPaint(r);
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
