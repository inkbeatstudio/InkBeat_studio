"use strict";
const FITBAR = {
  transport: {
    row: ".transport",
    steps: [
      { cls: "fb-tight" },
      { cls: "fb-icons" },
      { hide: ["#t-tk"] },
      { hide: ["#t-gen"] },
      { hide: ["#t-harm"] },
      { hide: ["#t-kb"] },
      { hide: ["#t-mck"] },
      { hide: ["#t-split", "#t-dup", "#t-del"] },
      { hide: ["#t-ana"] },
      { hide: ["#t-undo", "#t-redo"] },
      { cls: "fb-novol" },
      { hide: ["#listen-seg"] },
    ],
    names: {
      "#t-tk": "Темп і тональність пісні…",
      "#t-gen": "Генератор партій…",
      "#t-harm": "Гармонія…",
      "#t-ana": "Аналізатор…",
      "#t-kb": "Клавіатура / MIDI-клавіатура…",
      "#t-mck": "Перевірка міксу…",
      "#t-split": "Розрізати по курсору (S)",
      "#t-dup": "Дублювати кліпи (Ctrl+D)",
      "#t-del": "Видалити кліпи (Delete)",
      "#t-undo": "Скасувати (Ctrl+Z)",
      "#t-redo": "Повторити (Ctrl+Y)",
    },
  },
  top: {
    row: ".ed-top",
    steps: [
      { cls: "fb-tight" },
      { cls: "fb-icons" },
      { hide: ["#t-lib"] },
      { hide: ["#t-hist"] },
      { hide: ["#dl-midi"] },
      { hide: ["#t-forensic"] },
      { cls: "fb-ro3" },
      { cls: "fb-ro2" },
    ],
    names: { "#t-lib": "Бібліотека…", "#t-hist": "Історія…", "#dl-midi": "Завантажити MIDI", "#t-forensic": "Експертиза й реставрація…" },
  },
};
function fbMore(cfg, row) {
  let b = row.querySelector(":scope > .fb-more");
  if (!b) {
    b = document.createElement("button");
    b.type = "button";
    b.className = "tbtn sm fb-more";
    b.textContent = "⋯";
    b.dataset.hint = tr("Ще: кнопки, яким зараз не вистачило місця в рядку");
    b.onclick = (e) => {
      e.stopPropagation();
      const r = b.getBoundingClientRect();
      menu({ clientX: r.left, clientY: r.bottom + 4 }, fbItems(cfg, row));
    };
    const anchor = cfg === FITBAR.transport ? row.querySelector(":scope > .spacer") : row.querySelector(".ed-actions #export-btn");
    if (anchor) anchor.before(b);
    else row.appendChild(b);
  }
  return b;
}
function fbItems(cfg, row) {
  const out = [];
  for (const sel of Object.keys(cfg.names)) {
    const el = row.querySelector(sel);
    if (el && el.classList.contains("fb-hid")) out.push([tr(cfg.names[sel]), () => el.click()]);
  }
  const seg = row.querySelector("#listen-seg");
  if (seg && seg.classList.contains("fb-hid")) {
    if (out.length) out.push(null);
    seg.querySelectorAll("button").forEach((b) => out.push([(b.classList.contains("active") ? "✓ " : "") + tr("Слухати") + ": " + b.textContent.trim(), () => b.click()]));
  }
  return out;
}
function fbOver(row) {
  return row.scrollWidth > row.clientWidth + 1;
}
function fbFit(cfg) {
  const row = document.querySelector(cfg.row);
  if (!row || !row.offsetParent) return;
  const more = fbMore(cfg, row);
  for (const s of cfg.steps) {
    if (s.cls) row.classList.remove(s.cls);
    for (const sel of s.hide || []) row.querySelectorAll(sel).forEach((el) => el.classList.remove("fb-hid"));
  }
  more.hidden = true;
  for (const s of cfg.steps) {
    if (!fbOver(row)) break;
    if (s.cls) row.classList.add(s.cls);
    if (s.hide) {
      more.hidden = false;
      for (const sel of s.hide) row.querySelectorAll(sel).forEach((el) => el.classList.add("fb-hid"));
    }
  }
}
function fbFitAll() {
  fbFit(FITBAR.transport);
  fbFit(FITBAR.top);
}
(function fbInit() {
  let raf = 0;
  const go = () => {
    cancelAnimationFrame(raf);
    raf = requestAnimationFrame(fbFitAll);
  };
  addEventListener("resize", go);
  const ro = typeof ResizeObserver === "function" ? new ResizeObserver(go) : null;
  const watch = () => {
    for (const c of [FITBAR.transport, FITBAR.top]) {
      const r = document.querySelector(c.row);
      if (r && ro && !r.dataset.fbWatch) {
        r.dataset.fbWatch = "1";
        ro.observe(r);
      }
    }
    go();
  };
  watch();
  new MutationObserver(go).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  const pv = document.getElementById("view-project");
  if (pv) new MutationObserver(watch).observe(pv, { attributes: true, attributeFilter: ["hidden"] });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(go);
})();
