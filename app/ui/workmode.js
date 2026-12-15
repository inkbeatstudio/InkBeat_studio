"use strict";
const AUTO_LEVELS = [
  ["auto", "Сама", "Програма сама вирівнює баланс нових композицій і зводить щойно записаний вокал. Усе скасовується Ctrl+Z"],
  ["suggest", "Пропонує", "Програма вирівнює баланс нових композицій, а після запису голосу пропонує звести вокал — ви вирішуєте"],
  ["manual", "Вручну", "Нічого не змінюється без вашої команди: композиції створюються без вирівнювання гучності, вокал не зводиться"],
];
const PERF_PROFILES = [
  ["light", "Легкий", "Для слабкого ноутбука: без анімацій, стабільний звук із більшою затримкою, один варіант композиції замість чотирьох"],
  ["balanced", "Збалансований", "Рекомендовано для більшості комп'ютерів"],
  ["quality", "Якість", "Для потужного комп'ютера: 10 варіантів композиції на вибір і мінімальна затримка"],
];
const PERF_SET = {
  light: { motion: false, autoCompact: true, arrQuality: "fast", latency: "safe" },
  balanced: { motion: true, autoCompact: true, arrQuality: "studio", latency: "normal" },
  quality: { motion: true, autoCompact: true, arrQuality: "ultimate", latency: "low" },
};
const LEVEL_AUTO = { beginner: "auto", assisted: "suggest", pro: "suggest" };
function autoLevel() {
  if (AUTO_LEVELS.some((x) => x[0] === UIP.autoLvl)) return UIP.autoLvl;
  return LEVEL_AUTO[typeof homeLevel === "function" ? homeLevel() : "assisted"] || "suggest";
}
function setAutoLevel(k) {
  if (!AUTO_LEVELS.some((x) => x[0] === k)) return;
  UIP.autoLvl = k;
  saveUI();
}
function perfProfile() {
  if (PERF_PROFILES.some((x) => x[0] === UIP.perf)) return UIP.perf;
  const k = Object.keys(PERF_SET).find((p) => {
    const s = PERF_SET[p], a = UIP.audio || {};
    return !!UIP.motion === s.motion && (UIP.arrQuality || "studio") === s.arrQuality && (a.latency || "normal") === s.latency;
  });
  return k || "custom";
}
function perfSuggest() {
  const mem = navigator.deviceMemory || 8, cores = navigator.hardwareConcurrency || 4;
  return mem <= 4 || cores <= 2 ? "light" : mem >= 16 && cores >= 12 ? "quality" : "balanced";
}
async function setPerfProfile(k) {
  const s = PERF_SET[k];
  if (!s) return;
  const a = UIP.audio = UIP.audio || {};
  const latOld = a.latency || "normal";
  UIP.perf = k;
  UIP.motion = s.motion;
  UIP.autoCompact = s.autoCompact;
  UIP.arrQuality = s.arrQuality;
  a.latency = s.latency;
  saveUI();
  if (typeof applyLook === "function") applyLook();
  if (latOld !== s.latency && typeof audioRestart === "function" && typeof S !== "undefined" && S.audio && S.audio.ctx) await audioRestart().catch(() => {});
  const q = { fast: "Швидко", studio: "Студія", ultimate: "Максимум" }[s.arrQuality];
  const l = { low: "Мінімальна", normal: "Збалансована", safe: "Стабільна" }[s.latency];
  toast(`${tr("Профіль")}: ${tr(PERF_PROFILES.find((x) => x[0] === k)[1])}. ${tr("Анімації")}: ${tr(s.motion ? "увімк." : "вимк.")} · ${tr("Режим затримки")}: ${tr(l)} · ${tr("Якість композиції")}: ${tr(q)}.`);
}
function wmSeg(name, list, cur) {
  return `<div class="seg set-seg wm-seg" data-wm="${name}" role="radiogroup">${list.map(([k, l, h]) => `<button data-v="${k}" role="radio" aria-checked="${k === cur}" class="${k === cur ? "active" : ""}" data-hint="${escapeHtml(tr(h))}">${escapeHtml(tr(l))}</button>`).join("")}</div>`;
}
function wmDesc(list, cur) {
  const d = list.find((x) => x[0] === cur);
  return d ? tr(d[2]) : tr("Налаштування змінено вручну — жоден профіль не відповідає їм повністю.");
}
function wmSection() {
  const al = autoLevel(), pf = perfProfile(), sug = perfSuggest();
  return `${setHead("Автоматизація", "Скільки програма робить сама. Не залежить від режиму роботи.")}
    ${wmSeg("auto", AUTO_LEVELS, al)}<p class="muted small" data-wmd="auto">${escapeHtml(wmDesc(AUTO_LEVELS, al))}</p>
    ${setHead("Продуктивність", "Набір налаштувань під ваш комп'ютер. Окремі параметри можна змінити далі вручну.")}
    ${wmSeg("perf", PERF_PROFILES, pf)}<p class="muted small" data-wmd="perf">${escapeHtml(wmDesc(PERF_PROFILES, pf))}</p>
    <p class="muted small">${escapeHtml(tr("Для цього комп'ютера рекомендовано"))}: <b>${escapeHtml(tr(PERF_PROFILES.find((x) => x[0] === sug)[1]))}</b></p>`;
}
function wmBind(box) {
  box.addEventListener("click", async (e) => {
    const b = e.target.closest(".wm-seg [data-v]");
    if (!b) return;
    const seg = b.closest(".wm-seg"), kind = seg.dataset.wm;
    $$("[data-v]", seg).forEach((x) => { x.classList.toggle("active", x === b); x.setAttribute("aria-checked", x === b); });
    if (kind === "auto") setAutoLevel(b.dataset.v);
    else await setPerfProfile(b.dataset.v);
    const d = box.querySelector(`[data-wmd="${kind}"]`);
    if (d) d.textContent = wmDesc(kind === "auto" ? AUTO_LEVELS : PERF_PROFILES, b.dataset.v);
  });
}
function wmVocals() {
  if (typeof S === "undefined" || !S.B || typeof tracksAll !== "function") return new Set();
  return new Set(tracksAll().filter((t) => t.recorded && t.kind === "vocals").map((t) => t.id));
}
function wmAfterRecord(before) {
  const now = wmVocals();
  const fresh = [...now].filter((id) => !before.has(id));
  if (!fresh.length || typeof vocalAutoMix !== "function") return;
  const music = tracksAll().some((t) => !now.has(t.id) && !(mt(t.id) || {}).mute);
  if (!music) return;
  const lvl = autoLevel();
  if (lvl === "auto") setTimeout(() => vocalAutoMix(), 400);
  else if (lvl === "suggest") toast(tr("Вокал записано. Звести його з музикою: еквалайзер, компресор, де-есер і гучність?"), false, [tr("Звести вокал"), () => vocalAutoMix()]);
}
const TIPS = { hidden: new Set(), t: 0, sig: "" };
function tipsOn() {
  if (UIP.tips === true || UIP.tips === false) return UIP.tips;
  return typeof homeLevel === "function" && homeLevel() === "assisted";
}
function tipsRender() {
  clearTimeout(TIPS.t);
  const old = document.getElementById("tips-bar");
  const v = document.getElementById("view-project");
  if (!v || typeof S === "undefined" || !S.B || !tipsOn() || typeof prAnalyse !== "function" || document.getElementById("flow-bar")) { if (old) old.remove(); return; }
  let list = [];
  try {
    list = prAnalyse().filter((x) => x.lvl !== "ok" && !TIPS.hidden.has(S.pid + "|" + x.t));
  } catch (e) {
    list = [];
  }
  const order = { high: 0, mid: 1, low: 2 };
  list.sort((a, b) => order[a.lvl] - order[b.lvl]);
  if (!list.length) { if (old) old.remove(); return; }
  const x = list[0];
  const sig = S.pid + "|" + x.t + "|" + list.length;
  if (old && TIPS.sig === sig) return;
  TIPS.sig = sig;
  const bar = old || document.createElement("div");
  bar.id = "tips-bar";
  bar.className = "tips-bar tips-" + x.lvl;
  bar.setAttribute("role", "status");
  bar.innerHTML = `<span class="tips-k">${escapeHtml(tr("Порада"))}</span><b>${escapeHtml(x.t)}</b><span class="tips-d small">${escapeHtml(x.d)}</span>
    <span class="tips-act">${x.go != null ? `<button class="btn ghost sm" data-tp="go">${escapeHtml(tr("Показати"))}</button>` : ""}${list.length > 1 ? `<button class="btn ghost sm" data-tp="all">${escapeHtml(tr("Усі поради"))} (${list.length})</button>` : ""}<button class="btn ghost sm" data-tp="skip" data-hint="${escapeHtml(tr("Більше не показувати цю пораду в цьому проєкті"))}">${escapeHtml(tr("Зрозуміло"))}</button><button class="x" data-tp="off" aria-label="${escapeHtml(tr("Вимкнути поради"))}" data-hint="${escapeHtml(tr("Вимкнути поради (Вигляд → Поради під час роботи)"))}">&times;</button></span>`;
  bar.onclick = (e) => {
    const k = e.target.closest("[data-tp]");
    if (!k) return;
    const a = k.dataset.tp;
    if (a === "go") { seek(x.go); if (typeof scrollToBeat === "function") scrollToBeat(x.go); }
    if (a === "all") openProducer();
    if (a === "skip") { TIPS.hidden.add(S.pid + "|" + x.t); TIPS.sig = ""; tipsRender(); }
    if (a === "off") { UIP.tips = false; saveUI(); tipsRender(); toast(tr("Поради вимкнено. Повернути: «Вигляд» → «Поради під час роботи».")); }
  };
  if (!old) {
    const top = v.querySelector(".ed-top");
    if (top) top.after(bar);
    else v.prepend(bar);
    if (typeof layout === "function") setTimeout(() => { layout(); draw(); }, 0);
  }
}
function tipsLater() {
  clearTimeout(TIPS.t);
  TIPS.t = setTimeout(tipsRender, 1500);
}
function proStats() {
  const last = typeof HMJ !== "undefined" && HMJ.last;
  if (!last || !last.info || typeof homeLevel !== "function" || homeLevel() !== "pro") return "";
  const i = last.info, h = i.hook && typeof i.hook === "object" ? i.hook.score : i.hook;
  return [i.genre, i.key, i.bpm ? Math.round(i.bpm) + " BPM" : "", "seed " + i.seed, i.candidates ? `${tr("кандидатів")}: ${i.candidates}` : "", h != null && isFinite(+h) ? `${tr("хук")} ${(+h).toFixed(2)}` : ""].filter(Boolean).join(" · ");
}
(function wmInit() {
  const _post = api.post;
  api.post = function(url, body) {
    if (body && typeof body === "object" && !(body instanceof FormData) && /^\/api\/arrange\/(generate|songbuilder)$/.test(url) && body.auto_balance === undefined) body = { ...body, auto_balance: autoLevel() !== "manual" };
    return _post.call(this, url, body);
  };
  if (typeof setUi === "function") {
    const _ui = setUi;
    setUi = function(box) {
      _ui(box);
      const row = document.createElement("div");
      row.className = "set-sec wm-sec";
      row.innerHTML = wmSection();
      const lv = box.querySelector(".hm-level");
      const after = lv ? lv.closest(".set-sec") : null;
      if (after) after.after(row);
      else box.insertBefore(row, box.children[1] || null);
      wmBind(row);
    };
  }
  for (const name of ["saveTake", "saveAllTakes"]) {
    if (typeof window[name] !== "function") continue;
    const f = window[name];
    window[name] = async function() {
      const before = wmVocals();
      const r = await f.apply(this, arguments);
      try { wmAfterRecord(before); } catch (e) {}
      return r;
    };
  }
  const _edit = afterEdit;
  afterEdit = function() {
    const r = _edit.apply(this, arguments);
    if (tipsOn()) tipsLater();
    return r;
  };
  const _open = openProject;
  openProject = async function() {
    const r = await _open.apply(this, arguments);
    TIPS.sig = "";
    tipsLater();
    return r;
  };
  const _apply = applyLevel;
  applyLevel = function() {
    _apply.apply(this, arguments);
    if (typeof S !== "undefined" && S && S.B) tipsRender();
  };
  const _view = MENUS["Вигляд"];
  MENUS["Вигляд"] = () => _view().concat([[(tipsOn() ? "✓ " : "") + tr("Поради під час роботи"), () => { UIP.tips = !tipsOn(); saveUI(); TIPS.sig = ""; tipsRender(); }]]);
})();
