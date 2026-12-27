"use strict";
const LD = { act: 0, src: null, n: 0, show: 0, safety: 0, marked: new Set(), quiet: /\/api\/(reports\/log|reports$|process\/[^/]+$|audio\/level|ping|heartbeat)/ };
const LD_WHAT = [
  [/\/api\/modules/, "Перевіряю модулі…"],
  [/\/api\/project\/[^/]+\/mix$/, "Зберігаю проєкт…", "POST"],
  [/\/api\/project\/[^/]+\/mix$/, "Завантажую проєкт…"],
  [/\/api\/project/, "Працюю з проєктом…"],
  [/\/api\/projects/, "Завантажую список проєктів…"],
  [/\/api\/arrange/, "Складаю аранжування…"],
  [/\/api\/(song|gen|sing|cover)/, "Готую створення пісні…"],
  [/\/api\/(analyze|upload|job)/, "Готую розбір пісні…"],
  [/\/api\/(content|packs)/, "Перевіряю пакети звуків…"],
  [/\/api\/(soundbank|library|samples)/, "Завантажую звуки…"],
  [/\/api\/(export|render|mixdown|bounce)/, "Експортую…"],
  [/\/api\/storage/, "Рахую місце на диску…"],
  [/\/api\/updat/, "Перевіряю оновлення…"],
  [/\/api\/reports/, "Готую звіт…"],
  [/\/api\/(system|busy)/, "Перевіряю систему…"],
  [/\/api\/(vst|plugin)/, "Перевіряю плагіни…"],
];
function ldWhat(url, method) {
  const u = url.split("?")[0].replace(/^https?:\/\/[^/]+/, "");
  for (const [re, t, m] of LD_WHAT) if (re.test(u) && (!m || m === method)) return t;
  return "Виконую…";
}
function ldBar() {
  let b = document.getElementById("ld-bar");
  if (!b) {
    b = document.createElement("div");
    b.id = "ld-bar";
    b.setAttribute("role", "status");
    b.setAttribute("aria-live", "polite");
    b.innerHTML = "<i></i><span></span>";
    document.body.appendChild(b);
  }
  return b;
}
function ldLabel() {
  const b = ldBar(), sp = b.querySelector("span");
  const t = tr(LD.what || "Виконую…");
  if (sp && sp.textContent !== t) sp.textContent = t;
}
function ldPick(t) {
  if (!t || !t.closest) return null;
  if (t.closest("canvas, input[type=range], textarea, .modal-body pre")) return null;
  return t.closest("button, .btn, a[href], [role=button], .proj-card, .pcard, .sb-row, .nz-row, .wiz-card, .br-card, .menu-item, li[data-k], [data-p], [data-pp]");
}
function ldOn() {
  document.body.classList.add("ld-on");
  ldLabel();
  if (LD.src && LD.src.isConnected) {
    LD.src.classList.add("ld-wait");
    LD.src.setAttribute("aria-busy", "true");
    LD.marked.add(LD.src);
  }
}
function ldOff() {
  clearTimeout(LD.show);
  clearTimeout(LD.safety);
  document.body.classList.remove("ld-on");
  LD.marked.forEach((el) => { el.classList.remove("ld-wait"); el.removeAttribute("aria-busy"); });
  LD.marked.clear();
}
function ldBegin(what) {
  LD.what = what;
  if (document.body.classList.contains("ld-on")) ldLabel();
  LD.n++;
  if (LD.n === 1) {
    LD.show = setTimeout(ldOn, 350);
    LD.safety = setTimeout(() => { LD.n = 0; ldOff(); }, 120000);
  } else if (document.body.classList.contains("ld-on")) ldOn();
}
function ldEnd() {
  LD.n = Math.max(0, LD.n - 1);
  if (!LD.n) ldOff();
}
(function ldHook() {
  const mark = (t) => { LD.act = performance.now(); LD.src = ldPick(t); };
  document.addEventListener("pointerdown", (e) => { if (e.button === 0) mark(e.target); }, true);
  document.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") mark(document.activeElement); }, true);
  const raw = window.fetch.bind(window);
  const isApi = (url) => /^\/api\//.test(url) || /^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?\/api\//.test(url);
  window.fetch = function(u, o) {
    const url = typeof u === "string" ? u : (u && u.url) || "";
    const p = raw(u, o);
    if (performance.now() - LD.act > 900 || !isApi(url) || LD.quiet.test(url.split("?")[0])) return p;
    ldBegin(ldWhat(url, ((o && o.method) || "GET").toUpperCase()));
    return p.finally(ldEnd);
  };
})();
function ldVeil(title, sub) {
  let v = document.getElementById("ld-veil");
  if (!v) {
    v = document.createElement("div");
    v.id = "ld-veil";
    document.body.appendChild(v);
  }
  v.innerHTML = `<div class="ld-card"><span class="ld-spin"></span><div><b>${escapeHtml(tr(title))}</b>${sub ? `<p class="muted small">${escapeHtml(tr(sub))}</p>` : ""}</div></div>`;
  v.hidden = false;
  const token = (v._tok = (v._tok || 0) + 1);
  requestAnimationFrame(() => { if (v._tok === token) v.classList.add("on"); });
  return () => {
    if (v._tok !== token) return;
    v._tok++;
    v.classList.remove("on");
    setTimeout(() => { if (!v.classList.contains("on")) v.hidden = true; }, 200);
  };
}
(function ldProject() {
  const base = openProject;
  openProject = async function(pid) {
    const quiet = typeof PREP !== "undefined" && PREP.on && !PREP.folded;
    const close = quiet ? () => {} : ldVeil("Відкриваю проєкт…", "Завантажую доріжки, ноти й налаштування мікшера. Великі проєкти відкриваються кілька секунд.");
    try {
      const r = await base.apply(this, arguments);
      if (!quiet && typeof prepSounds === "function") prepSounds(pid);
      return r;
    } catch (e) {
      toast(tr("Не вдалося відкрити проєкт") + (e && e.message ? ": " + e.message : ""), true);
      throw e;
    } finally {
      close();
    }
  };
})();
