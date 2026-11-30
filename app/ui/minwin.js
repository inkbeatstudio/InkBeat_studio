"use strict";
const MW = { items: new Map(), timer: 0, chime: null };
const MW_SPIN = ".fx-spin,.ld-spin,.stages li.now i,.sb2-play.busy,.mw-busy,[aria-busy='true']";
const MW_SPIN_MS = 800;
const MW_SHEEN_MS = 1600;
function mwTitle(m) {
  const h = m.querySelector(".modal-head h3, .fx-title, h3");
  let t = "";
  if (h) {
    const c = h.cloneNode(true);
    c.querySelectorAll("button, .qh, .qh-btn, [data-qh]").forEach((x) => x.remove());
    t = c.textContent.replace(/\s+/g, " ").replace(/\s*\?\s*$/, "").trim();
  }
  return t || tr("Вікно");
}
function mwCanMin(m) {
  return m && m.id && !["close-modal", "ink-confirm", "xm-modal"].includes(m.id) && !m.classList.contains("no-min");
}
function mwDecorate(m) {
  if (!mwCanMin(m)) return;
  const card = m.querySelector(":scope > .modal-card");
  const head = card && card.querySelector(".modal-head");
  if (!head || head.querySelector(".mw-btn")) return;
  const b = document.createElement("button");
  b.className = "mw-btn";
  b.type = "button";
  b.textContent = "–";
  b.dataset.hint = tr("Згорнути вікно на панель унизу. Усе, що в ньому відбувається, продовжиться у фоні, а коли робота завершиться, з'явиться сповіщення");
  b.onclick = (e) => { e.stopPropagation(); mwMinimize(m); };
  const anchor = head.querySelector(".mf-btn") || head.querySelector(".x,[data-close],[data-nz='close']");
  if (anchor) anchor.before(b);
  else head.appendChild(b);
}
function mwMinimize(m) {
  if (!mwCanMin(m)) return;
  const it = MW.items.get(m.id) || { id: m.id, el: m, busy: false, since: 0, done: false, prog: null };
  it.title = mwTitle(m);
  it.done = false;
  MW.items.set(m.id, it);
  m.dataset.minimized = "1";
  m.hidden = true;
  mwProbe(it);
  mwRender();
  mwLoop();
}
function mwRestore(id) {
  const it = MW.items.get(id);
  if (!it) return;
  MW.items.delete(id);
  delete it.el.dataset.minimized;
  it.el.hidden = false;
  if (typeof mfApply === "function") mfApply(it.el, true);
  mwRender();
}
async function mwCloseWin(id) {
  const it = MW.items.get(id);
  if (!it) return;
  if (it.busy && !await inkConfirm(tr("Закрити вікно?"), "<p>" + escapeHtml(tr("У вікні ще йде робота. Якщо закрити його, вона може перерватися.")) + "</p>", tr("Закрити"), true)) return;
  MW.items.delete(id);
  delete it.el.dataset.minimized;
  it.el.hidden = false;
  const x = it.el.querySelector(".modal-head .x, .modal-head [data-close], [data-nz='close']");
  if (x) x.click();
  else it.el.hidden = true;
  mwRender();
}
function mwVisibleIn(el, root) {
  for (let n = el; n && n !== root; n = n.parentElement) if (n.hidden || (n.style && n.style.display === "none")) return false;
  return true;
}
function mwProbe(it) {
  const m = it.el;
  let spin = [...m.querySelectorAll(MW_SPIN)].some((e) => mwVisibleIn(e, m));
  if (!spin) spin = [...m.querySelectorAll("button:disabled")].some((b) => /…|\.\.\./.test(b.textContent) && mwVisibleIn(b, m));
  let prog = null;
  for (const bar of m.querySelectorAll(".pbar > div, .fx-pfill, progress")) {
    if (!mwVisibleIn(bar, m)) continue;
    let v = null;
    if (bar.tagName === "PROGRESS") v = bar.max ? bar.value / bar.max : null;
    else if (bar.style.transform && /scaleX/.test(bar.style.transform)) v = parseFloat(bar.style.transform.replace(/[^\d.]/g, ""));
    else if (/%$/.test(bar.style.width)) v = parseFloat(bar.style.width) / 100;
    if (v != null && isFinite(v) && v > 0.001 && v < 0.999) prog = Math.max(prog || 0, v);
  }
  const busy = spin || prog != null;
  const was = it.busy;
  it.prog = prog;
  if (busy && !was) it.since = Date.now();
  it.busy = busy;
  if (was && !busy && Date.now() - it.since > 1200) mwFinished(it);
}
function mwFinished(it) {
  it.done = true;
  toast(`«${it.title}» — ${tr("готово")}`, false, [tr("Відкрити"), () => mwRestore(it.id)]);
  mwChime();
  try {
    if (document.hidden && "Notification" in window && Notification.permission === "granted") new Notification("InkBeat", { body: `«${it.title}» — ${tr("готово")}` });
  } catch (e) {}
}
function mwChime() {
  try {
    const ctx = typeof ensureCtx === "function" ? ensureCtx().ctx : null;
    if (!ctx) return;
    const t = ctx.currentTime + 0.02;
    [[880, 0], [1318.5, 0.12]].forEach(([f, d]) => {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = "sine";
      o.frequency.value = f;
      g.gain.setValueAtTime(0, t + d);
      g.gain.linearRampToValueAtTime(0.06, t + d + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.45);
      o.connect(g).connect(ctx.destination);
      o.start(t + d);
      o.stop(t + d + 0.5);
    });
  } catch (e) {}
}
function mwLoop() {
  clearInterval(MW.timer);
  if (!MW.items.size) return;
  MW.timer = setInterval(() => {
    if (!MW.items.size) { clearInterval(MW.timer); return; }
    for (const it of MW.items.values()) mwProbe(it);
    mwRender();
  }, 600);
}
function mwRender() {
  let d = document.getElementById("mw-dock");
  if (!MW.items.size) { if (d) d.remove(); return; }
  if (!d) {
    d = document.createElement("div");
    d.id = "mw-dock";
    d.addEventListener("click", (e) => {
      const x = e.target.closest("[data-mwx]");
      if (x) { e.stopPropagation(); return mwCloseWin(x.dataset.mwx); }
      const c = e.target.closest("[data-mw]");
      if (c) mwRestore(c.dataset.mw);
    });
    document.body.appendChild(d);
  }
  const want = [...MW.items.keys()].join("|");
  if (d.dataset.ids !== want) {
    d.dataset.ids = want;
    d.innerHTML = [...MW.items.values()].map((it) => `<div class="mw-chip" data-mw="${escapeHtml(it.id)}"><span class="mw-ico"></span><span class="mw-t"></span><span class="mw-p mono"></span><button class="mw-x" data-mwx="${escapeHtml(it.id)}" data-hint="${escapeHtml(tr("Закрити вікно"))}">×</button><i class="mw-bar"><b></b></i></div>`).join("");
  }
  for (const it of MW.items.values()) {
    const c = d.querySelector(`[data-mw="${CSS.escape(it.id)}"]`);
    if (!c) continue;
    const st = it.busy ? "busy" : it.done ? "done" : "idle";
    if (c.dataset.st !== st) {
      c.dataset.st = st;
      c.querySelector(".mw-ico").innerHTML = st === "busy" ? '<span class="fx-spin"></span>' : st === "done" ? "✓" : "▢";
    }
    const t = c.querySelector(".mw-t");
    if (t.textContent !== it.title) t.textContent = it.title;
    const p = it.busy && it.prog != null ? Math.round(it.prog * 100) + "%" : it.busy ? tr("працює") : it.done ? tr("готово") : "";
    const pe = c.querySelector(".mw-p");
    if (pe.textContent !== p) pe.textContent = p;
    c.dataset.hint = st === "busy" ? tr("Тут іде робота у фоні. Натисніть, щоб розгорнути вікно") : st === "done" ? tr("Робота завершена. Натисніть, щоб відкрити результат") : tr("Згорнуте вікно. Натисніть, щоб розгорнути");
    const bar = c.querySelector(".mw-bar b");
    bar.style.transform = `scaleX(${it.busy && it.prog != null ? it.prog : it.done ? 1 : 0})`;
    c.classList.toggle("indet", it.busy && it.prog == null);
  }
}
function mwSync(root) {
  const now = performance.now();
  const sp = `-${Math.round(now % MW_SPIN_MS)}ms`, sh = `-${Math.round(now % MW_SHEEN_MS)}ms`;
  const nodes = root.matches ? [root, ...root.querySelectorAll("*")] : [];
  for (const el of nodes) {
    if (el.matches(MW_SPIN) || el.classList.contains("loading-audio")) el.style.setProperty("--sp", sp);
    if (el.classList.contains("pbar") || el.classList.contains("mw-bar")) el.style.setProperty("--sh", sh);
    if (el.parentElement && el.parentElement.classList.contains("pbar") && !el.classList.contains("pb-live")) {
      el.classList.add("pb-hold");
      requestAnimationFrame(() => requestAnimationFrame(() => { el.classList.remove("pb-hold"); el.classList.add("pb-live"); }));
    }
  }
}
new MutationObserver((muts) => {
  for (const mu of muts) {
    if (mu.type === "childList") {
      for (const n of mu.addedNodes) if (n.nodeType === 1) {
        mwSync(n);
        if (n.classList && n.classList.contains("modal")) mwDecorate(n);
        else {
          const m = n.closest && n.closest(".modal");
          if (m) mwDecorate(m);
        }
      }
    } else if (mu.type === "attributes" && mu.target.classList && mu.target.classList.contains("modal")) {
      const m = mu.target;
      if (!m.hidden) {
        mwDecorate(m);
        if (MW.items.has(m.id)) { MW.items.delete(m.id); delete m.dataset.minimized; mwRender(); }
      }
    }
  }
}).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["hidden"] });
document.querySelectorAll(".modal").forEach((m) => mwDecorate(m));
mwSync(document.body);
