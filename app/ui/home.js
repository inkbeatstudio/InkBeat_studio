"use strict";
const HOME_LEVELS = [
  ["beginner", "Простий", "Лише потрібні кнопки, зрозумілі назви й підказка наступного кроку"],
  ["assisted", "Звичайний", "Повний редактор, ноти й мікшер, короткі меню"],
  ["pro", "Повний", "Усі панелі, параметри й повні меню"],
];
const HOME = { projects: [], drafts: 0 };
function homeLevel() {
  return ["beginner", "assisted", "pro"].includes(UIP.level) ? UIP.level : "assisted";
}
function applyLevel() {
  const lvl = homeLevel();
  for (const [k] of HOME_LEVELS) document.body.classList.toggle("lvl-" + k, k === lvl);
  $$(".hm-level button").forEach((b) => b.classList.toggle("on", b.dataset.lvl === lvl));
  const d = HOME_LEVELS.find((x) => x[0] === lvl);
  const simple = $("#hm-simple");
  if (simple) simple.checked = lvl === "beginner";
  $$(".hm-level-desc").forEach((e) => { e.textContent = tr(d[2]); });
  levelMoreButton();
  levelLabels(lvl);
  if (typeof S !== "undefined" && S) {
    if (lvl === "beginner" && S.showInfo === undefined) S.showInfo = true;
    if (lvl === "beginner" && (S.dockTab === "pitch" || S.dockTab === "ver")) {
      S.dockTab = "fx";
      if (S.view === "project" && typeof renderDock === "function") renderDock();
    }
  }
  setTimeout(() => dispatchEvent(new Event("resize")), 0);
}
const LVL_RENAME = [
  ['#tab-project label:has(+ .numbox #s-bpm)', "Темп (BPM)", "Швидкість музики (BPM)"],
  ['#tab-project .group:has(#s-grid) > h5', "Квантизація", "Вирівняти ритм"],
  ['#tab-project label:has(#s-q-val)', "Сила", "Наскільки вирівняти"],
];
function levelLabels(lvl) {
  for (const [sel, base, easy] of LVL_RENAME) {
    let el = null;
    try {
      el = document.querySelector(sel);
    } catch (e) {
      el = null;
    }
    if (!el) continue;
    const node = [...el.childNodes].find((n) => n.nodeType === 3 && n.textContent.trim());
    if (!node) continue;
    node.textContent = tr(lvl === "beginner" ? easy : base) + (/\s$/.test(node.textContent) ? " " : "");
  }
}
function levelMoreButton() {
  const rec = document.getElementById("t-rec");
  if (!rec || document.getElementById("lvl-more")) return;
  const b = document.createElement("button");
  b.id = "lvl-more";
  b.className = "chip-toggle lvl-beginner-only";
  b.textContent = tr("Усі інструменти");
  b.dataset.hint = "Показати всі інструменти редактора (звичайний вигляд)";
  b.onclick = () => setLevel("assisted");
  rec.after(b);
}
function setLevel(lvl, quiet) {
  if (!HOME_LEVELS.some((x) => x[0] === lvl)) return;
  UIP.level = lvl;
  if (lvl !== "beginner") UIP.levelFull = lvl;
  saveUI();
  applyLevel();
  if (!quiet) toast(`${tr("Режим")}: ${tr(HOME_LEVELS.find((x) => x[0] === lvl)[1])}. ${tr("Проєкти й налаштування не змінюються.")}`);
}
function homeLevelPicker() {
  return `<div class="hm-level" role="radiogroup" aria-label="Режим роботи">${HOME_LEVELS.map(([k, l]) => `<button role="radio" data-lvl="${k}">${l}</button>`).join("")}</div>`;
}
function homeAgo(t) {
  if (!t) return "";
  const s = Date.now() / 1000 - t;
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} ${tr("хв тому")}`;
  if (s < 86400) return `${Math.round(s / 3600)} ${tr("год тому")}`;
  if (s < 86400 * 7) return `${Math.round(s / 86400)} ${tr("дн. тому")}`;
  return new Date(t * 1000).toLocaleDateString();
}
function homeRecentList() {
  const pins = new Set(UIP.pins || []), hidden = new Set(UIP.recentHidden || []);
  const all = HOME.projects.filter((p) => !hidden.has(p.id));
  all.sort((a, b) => (pins.has(b.id) - pins.has(a.id)) || ((b.modified || 0) - (a.modified || 0)));
  return all.slice(0, homeLevel() === "pro" ? 10 : 6);
}
function homeRenderRecent() {
  const box = $("#hm-recent");
  if (!box) return;
  const list = homeRecentList(), pins = new Set(UIP.pins || []);
  const hiddenN = (UIP.recentHidden || []).filter((id) => HOME.projects.some((p) => p.id === id)).length;
  if (!HOME.projects.length) {
    box.innerHTML = `<div class="hm-empty">${escapeHtml(tr("Тут з'являться ваші останні проєкти."))}</div>`;
    return;
  }
  box.innerHTML = list.map((p) => `<div class="hm-proj ${pins.has(p.id) ? "pinned" : ""}" data-pid="${escapeHtml(p.id)}">
      <button class="hm-proj-open" data-k="open"><b data-notr>${escapeHtml(p.title)}</b><span class="muted small">${escapeHtml(p.kind === "audio" ? tr("розбір аудіо") : tr("MIDI-проєкт"))} · ${escapeHtml(homeAgo(p.modified))}${p.kind === "audio" ? ` · ${Math.round(p.bpm)} BPM · ${escapeHtml(p.key || "")}` : ""}</span></button>
      <button class="hm-ico" data-k="pin" title="${escapeHtml(tr(pins.has(p.id) ? "Відкріпити" : "Закріпити вгорі"))}" aria-label="${escapeHtml(tr(pins.has(p.id) ? "Відкріпити" : "Закріпити вгорі"))}"><svg viewBox="0 0 16 16" width="14" height="14"><path d="M6 2h4l-.6 4 2.6 2.4V10H8.8L8 14l-.8-4H4V8.4L6.6 6z" fill="${pins.has(p.id) ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg></button>
      ${DESK.on ? `<button class="hm-ico" data-k="folder" title="${escapeHtml(tr("Показати в провіднику"))}" aria-label="${escapeHtml(tr("Показати в провіднику"))}"><svg viewBox="0 0 16 16" width="14" height="14"><path d="M2 4.5h4l1.2 1.5H14V12.5H2z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg></button>` : ""}
      <button class="hm-ico" data-k="hide" title="${escapeHtml(tr("Прибрати зі списку (проєкт не видаляється)"))}" aria-label="${escapeHtml(tr("Прибрати зі списку (проєкт не видаляється)"))}">&times;</button>
    </div>`).join("") + `<div class="hm-recent-foot"><button class="btn ghost sm" data-k="all">${escapeHtml(tr("Усі проєкти"))}</button>${hiddenN ? `<button class="btn ghost sm" data-k="unhide">${escapeHtml(tr("Показати приховані"))} (${hiddenN})</button>` : ""}</div>`;
}
async function homeRefresh() {
  HOME.projects = await api.get("/api/projects").catch(() => HOME.projects);
  homeRenderRecent();
  let drafts = typeof recAll === "function" ? await recAll().catch(() => []) : [];
  if (Array.isArray(HOME.projects) && HOME.projects.length) {
    const ids = new Set(HOME.projects.map((p) => p.id));
    for (const d of drafts.filter((x) => !ids.has(x.pid))) await recDel(d.pid).catch(() => {});
    drafts = drafts.filter((x) => ids.has(x.pid));
  }
  HOME.drafts = drafts.length;
  const banner = $("#hm-restore");
  if (banner) {
    banner.hidden = !drafts.length;
    if (drafts.length) banner.querySelector(".hm-restore-text").setAttribute("data-notr", "");
    if (drafts.length) banner.querySelector(".hm-restore-text").textContent = drafts.length === 1 ? `${tr("Є незбережені зміни в проєкті")} «${drafts[0].name || drafts[0].pid}»` : `${tr("Є незбережені зміни в проєктах:")} ${drafts.length}`;
  }
}
function homeAnalyze() {
  document.body.classList.add("hm-an");
  const v = $("#view-home");
  if (v) v.scrollTop = 0;
  if (typeof setMode === "function") setMode("mix");
}
function homeAnalyzeBack() {
  document.body.classList.remove("hm-an");
  const v = $("#view-home");
  if (v) v.scrollTop = 0;
}
const HM_MOODS = [["", "Будь-який"], ["енергійний", "Енергійний"], ["спокійний", "Спокійний"], ["радісний", "Радісний"], ["сумний", "Сумний"], ["темний", "Темний"], ["мрійливий", "Мрійливий"]];
const HM_KEYS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"].flatMap((n) => [n + " major", n + " minor"]);
const HM_DUR = [[60, "1 хв"], [90, "1,5 хв"], [120, "2 хв"], [180, "3 хв"]];
const HM_MODES = [
  ["fast", "Швидко", "Одна композиція й коротка перевірка звуку. Для слабкого комп'ютера або щоб швидко знайти ідею"],
  ["studio", "Збалансовано", "6 варіантів, найкращі порівнюються за звуком, далі повна перевірка міксу"],
  ["ultimate", "Найкраще", "14 варіантів, найкращі прослуховуються в повній якості, далі повна перевірка міксу. Якщо встановлено нотний модуль, мелодію й бас також пише він, а програма лишає кращий варіант"],
];
const HM_CHIPS = [["Трап", "Трап", "trap"], ["Хіп-хоп", "Хіп-хоп", "hiphop"], ["Стара школа", "Хіп-хоп: стара школа", "hiphop_old"], ["Нова школа", "Хіп-хоп: нова школа", "hiphop_new"], ["Поп", "Український поп-хіт", "ua_pop"], ["Поп-реп", "Мелодійний поп-реп", "ua_poprap"], ["Поп-хаус", "Меланхолійний поп-хаус", "ua_pophouse"], ["Ремікс", "Танцювальний ремікс", "ua_slap"], ["Інді-поп", "Інді-поп, нова хвиля", "ua_wave"], ["R&B", "Ліричний R&B", "rnb"], ["Лоу-фай", "Лоу-фай хіп-хоп", "lofi"], ["Рок", "Рок", "rock"], ["Хаус", "Клубний хаус", "house"], ["Балада", "ballad", "ballad"], ["Фонк", "Фонк", "phonk"], ["Драм-енд-бейс", "Драм-енд-бейс", "dnb"], ["DnB драйв", "Драм-енд-бейс: драйв", "dnb_rave"], ["Трап + DnB", "Трап + драм-енд-бейс", "dnb_trap"], ["Дабстеп", "Дабстеп", "dubstep"], ["Драмстеп", "Драмстеп: DnB + дабстеп", "drumstep"], ["Оркестр", "Кіно і трейлер", "cinematic"], ["Етно", "Етно-електроніка", "ethno"]];
const HM_IDEAS = ["сумний трап зі скрипкою, 2 хвилини", "спокійний лоу-фай для навчання, фортепіано", "енергійний рок із гітарами, 140 BPM", "романтична балада на фортепіано", "темний фонк, 1 хвилина", "епічна музика для відео про гори", "літній хаус для вечірки", "український поп, весело й швидко"];
function homeMode() {
  if (HM_MODES.some((x) => x[0] === UIP.arrQuality)) return UIP.arrQuality;
  return { light: "fast", balanced: "studio", quality: "ultimate" }[typeof perfSuggest === "function" ? perfSuggest() : "balanced"] || "studio";
}
function homeModeTime(k) {
  const t = (UIP.hmTime || {})[k];
  if (!t) return "";
  return t < 90 ? `≈ ${Math.max(5, Math.round(t / 5) * 5)} ${tr("с")}` : `≈ ${Math.round(t / 60)} ${tr("хв")}`;
}
function homeModesHtml() {
  const cur = homeMode();
  return HM_MODES.map(([k, l, h]) => `<button class="hm-md ${k === cur ? "on" : ""}" data-qmode="${k}" role="radio" aria-checked="${k === cur}" data-hint="${escapeHtml(tr(h))}"><b>${escapeHtml(tr(l))}</b><span data-notr>${escapeHtml(homeModeTime(k))}</span></button>`).join("");
}
function homeInstHtml() {
  const st = UIP.hmInst || {};
  const names = typeof SG_PRESETS !== "undefined" ? SG_PRESETS.map((x) => x.n) : [];
  const who = typeof coaWhoSelect === "function";
  return `<label class="hm-ask" for="hm-q">${escapeHtml(tr("Яку музику створити?"))}</label>
    <textarea id="hm-q" rows="2" maxlength="500" spellcheck="false" placeholder="${escapeHtml(tr("Наприклад"))}: ${escapeHtml(tr(HM_IDEAS[Math.floor(Math.random() * HM_IDEAS.length)]))}">${escapeHtml(st.text || "")}</textarea>
    <div class="hm-chips" aria-label="${escapeHtml(tr("Жанр"))}">${HM_CHIPS.map(([n, p, id]) => `<button class="chip" data-gchip="${escapeHtml(p)}" data-gid="${id}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <div class="hm-know small" id="hm-know" aria-live="polite"></div>
    <div class="hm-go"><button class="btn primary hm-create" data-k="inst-go">${escapeHtml(tr("Створити"))}</button>
      <button class="btn ghost hm-surprise" data-k="surprise" data-hint="${escapeHtml(tr("Жанр, настрій, темп і тональність програма вибере сама. Вийде редагований інструментал"))}">${escapeHtml(tr("Здивуй мене"))}</button>
      <button class="btn ghost" data-k="auto" data-hint="${escapeHtml(tr("Нічого не треба робити: програма вигадає пісню або візьме ваш опис, вибере найкращий варіант, автопродюсер його доведе, і відкриється готовий проєкт із нотами"))}">🪄 ${escapeHtml(tr("Усе автоматично"))}</button>
      <div class="hm-modes" id="hm-modes" role="radiogroup" aria-label="${escapeHtml(tr("Якість"))}">${homeModesHtml()}</div></div>
    <div class="hm-inst-run" id="hm-run" hidden><div class="hm-bar"><i></i></div><span class="small" id="hm-run-t"></span><button class="btn ghost sm" data-k="inst-stop">${escapeHtml(tr("Скасувати"))}</button></div>
    <details class="hm-adv" id="hm-adv" ${UIP.hmAdv ? "open" : ""}><summary>${escapeHtml(tr("Більше налаштувань"))} <span class="muted small" id="hm-adv-n"></span></summary>
      <div class="hm-adv-grid">
        <label>${escapeHtml(tr("Жанр"))}<select id="hm-genre"><option value="">${escapeHtml(tr("З опису"))}</option><option value="ballad" ${st.genre === "ballad" ? "selected" : ""}>${escapeHtml(tr("Балада"))}</option>${names.map((n) => `<option value="${escapeHtml(n)}" ${st.genre === n ? "selected" : ""}>${escapeHtml(tr(n))}</option>`).join("")}</select></label>
        <label>${escapeHtml(tr("Тривалість"))}<select id="hm-dur"><option value="0">${escapeHtml(tr("З опису або 2 хв"))}</option>${HM_DUR.map(([v, l]) => `<option value="${v}" ${st.dur === v ? "selected" : ""}>${escapeHtml(tr(l))}</option>`).join("")}</select></label>
        ${who ? coaVoiceSelect("hm-voice", st.voice) + coaWhoSelect("hm-who", st.who, true) : ""}
        <label>${escapeHtml(tr("Темп (BPM)"))}<input type="number" id="hm-bpm" min="40" max="220" step="1" placeholder="${escapeHtml(tr("авто"))}" value="${st.bpm || ""}"></label>
        <label>${escapeHtml(tr("Тональність"))}<select id="hm-key"><option value="">${escapeHtml(tr("авто"))}</option>${HM_KEYS.map((k) => `<option value="${k}" ${st.key === k ? "selected" : ""}>${k}</option>`).join("")}</select></label>
        <label data-hint="${escapeHtml(tr("Однаковий номер з тими самими налаштуваннями дає ту саму композицію"))}">${escapeHtml(tr("Номер варіанта"))}<input type="number" id="hm-seed" min="0" step="1" placeholder="${escapeHtml(tr("випадковий"))}" value="${st.seed != null && st.seed !== "" ? st.seed : ""}"></label>
      </div>
      <div class="hm-moods" role="radiogroup" aria-label="${escapeHtml(tr("Настрій"))}"><span class="muted small">${escapeHtml(tr("Настрій"))}</span>${HM_MOODS.map(([k, l]) => `<button class="chip ${(st.mood || "") === k ? "on" : ""}" data-mood="${k}" role="radio" aria-checked="${(st.mood || "") === k}">${escapeHtml(tr(l))}</button>`).join("")}</div>
      <label class="chk hm-vox" data-hint="${escapeHtml(tr("Головну мелодію буде вимкнено (доріжка лишається, її можна ввімкнути), а акордам, падам і підголоскам прибрано трохи частот, на яких звучить голос. Так готовий мінус не заважатиме вокалу"))}"><input type="checkbox" id="hm-vox" ${st.vox ? "checked" : ""}> ${escapeHtml(tr("Мінус під вокал: звільнити місце для голосу"))}</label>
      <div class="hm-inst-act"><button class="btn ghost sm" data-k="inst-ref" data-hint="${escapeHtml(tr("Програма слухає готову пісню: темп, тональність, форму, акорди, ритм ударних і які інструменти де грають. Потім пише нову пісню за цим планом — усі ноти заново, мелодія своя"))}">${escapeHtml(tr("За зразком пісні…"))}</button><button class="btn ghost sm" data-k="inst-learn" data-hint="${escapeHtml(tr("Ваші пісні: програма послухає їх і писатиме нові в такому самому стилі"))}">${escapeHtml(tr("Мій стиль…"))}</button><button class="btn ghost sm" data-k="inst-adv" data-hint="${escapeHtml(tr("Розмір, енергія, які партії грають, кілька варіантів одразу"))}">${escapeHtml(tr("Розширені налаштування…"))}</button><button class="btn ghost sm" data-k="inst-reset">${escapeHtml(tr("Скинути"))}</button></div>
      <div class="hm-snd small" id="hm-snd" hidden></div>
    </details>`;
}
function homeAdvCount() {
  const el = $("#hm-adv-n"), st = UIP.hmInst || {};
  if (!el) return;
  const n = ["genre", "dur", "voice", "who", "bpm", "key", "mood", "vox"].filter((k) => st[k]).length + (st.seed !== "" && st.seed != null ? 1 : 0);
  el.textContent = n ? `${tr("змінено")}: ${n}` : "";
}
const HMU = { seq: 0, timer: 0 };
const HM_ROLE = { drums: "ударних", perc: "перкусії", bass: "басу", lead: "мелодії", pad: "паду", arp: "арпеджіо", chords: "акордів", counter: "підголоска", fx: "переходів" };
async function homeUnderstand() {
  const box = $("#hm-know"), st = UIP.hmInst || {};
  if (!box) return;
  const text = homePrompt(st), seq = ++HMU.seq;
  const mark = (id) => $$("[data-gchip]").forEach((b) => b.classList.toggle("on", id === b.dataset.gid));
  homeAdvCount();
  if (!text.trim() && !st.genre) { mark(null); box.textContent = tr("Опишіть своїми словами або натисніть жанр. Вийде готовий проєкт: кожну ноту, інструмент і ефект можна змінити."); return; }
  const r = await api.post("/api/arrange/understand", { prompt: text, preset: st.genre || null, soft_preset: !st.pin }).catch(() => null);
  if (seq !== HMU.seq || !r || r.error) return;
  const out = [];
  mark(r.genre_id);
  out.push(r.fusion && r.fusion.length > 1 ? r.fusion.map((x) => tr(x.name)).join(" + ") : r.genre ? tr(r.genre) : tr("жанр вибере програма"));
  if (r.mode || st.key) out.push(st.key || tr(r.mode === "minor" ? "мінор" : "мажор"));
  else if (r.key) out.push(r.key);
  if (st.bpm || r.bpm) out.push(`${st.bpm || r.bpm} BPM`);
  const sec = st.dur || r.seconds || 120;
  out.push(`${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, "0")}`);
  const v = st.voice || r.voice, vn = typeof COA_VOICES !== "undefined" && COA_VOICES.find((x) => x[0] === v);
  if (v && vn) out.push(`${tr("мелодія")}: ${tr(vn[1]).toLowerCase()}`);
  if (r.exclude && r.exclude.length) out.push(`${tr("без")}: ${r.exclude.map((x) => tr(HM_ROLE[x] || x)).join(", ")}`);
  box.innerHTML = `<b>${escapeHtml(tr("Зрозуміло"))}:</b> ${out.map((x) => `<span class="hm-kn">${escapeHtml(x)}</span>`).join("")}`;
}
function homeUnderstandSoon() {
  clearTimeout(HMU.timer);
  HMU.timer = setTimeout(homeUnderstand, 220);
}
function homePrompt(st) {
  return [st.text, st.mood].filter(Boolean).join(", ");
}
function homeFocus(text) {
  show("home");
  homeAnalyzeBack();
  const q = $("#hm-q");
  if (!q) return;
  if (text) { q.value = text; UIP.hmInst = { ...(UIP.hmInst || {}), text }; saveUI(); homeUnderstand(); }
  q.focus();
}
const HMS = { busy: false, seq: 0 };
async function homeSoundsRefresh() {
  const box = $("#hm-snd");
  if (!box || HMS.busy) return;
  const seq = ++HMS.seq;
  const genre = (UIP.hmInst || {}).genre || "";
  let r;
  try {
    r = await api.post("/api/arrange/sound_needs", { preset: genre });
  } catch (e) {
    return;
  }
  if (seq !== HMS.seq || HMS.busy) return;
  const allBtn = r.all_count ? `<button class="btn sm ghost" data-k="snd-all" data-hint="${escapeHtml(tr("Завантажити записані інструменти й ударні для всіх жанрів одразу. Далі будь-який жанр створюється без очікування і без інтернету"))}">${escapeHtml(tr("Усі жанри"))} (${Math.max(1, Math.round(r.all_size / 1048576))} ${escapeHtml(tr("МБ"))})</button>` : "";
  const bindAll = () => {
    const b = box.querySelector("[data-k='snd-all']");
    if (b) b.onclick = async () => {
      const a = await api.post("/api/arrange/sound_needs", { all: true }).catch(() => null);
      if (a && a.need && a.need.length) homeInstallSounds(a.need);
    };
  };
  if (!r.need || !r.need.length) {
    box.hidden = !allBtn;
    box.innerHTML = allBtn ? `<span>${escapeHtml(tr("Для цього жанру все вже встановлено. Можна одразу завантажити звуки й для решти жанрів"))}</span>${allBtn}<span class="muted" id="hm-snd-st"></span>` : "";
    bindAll();
    return;
  }
  const mb = Math.max(1, Math.round(r.size / 1048576));
  const names = r.need.slice(0, 4).map((x) => escapeHtml(tr(x.name))).join(", ") + (r.need.length > 4 ? "…" : "");
  box.hidden = false;
  const upd = r.need.every((x) => x.update);
  const head = upd ? "Для встановлених ударних є оновлення: кожен удар звучить трохи інакше, як у живого барабанщика" : genre ? "Для цього жанру є записані живі інструменти. Вони завантажаться самі, коли натиснете «Створити», або встановіть їх зараз" : "Записані живі інструменти звучать краще за вбудовані й завантажуються самі під час створення";
  box.innerHTML = `<span>${escapeHtml(tr(head))}: ${names}</span>
    <button class="btn sm" data-k="snd-go" data-hint="${escapeHtml(tr("Звуки завантажуються один раз із відкритих бібліотек (вільні ліцензії) і далі працюють без інтернету в усіх проєктах. Їх можна видалити в «Браузері звуків» → «Мої пакети»"))}">${escapeHtml(tr(upd ? "Оновити" : "Встановити"))} (${mb} ${escapeHtml(tr("МБ"))})</button>${allBtn}<span class="muted" id="hm-snd-st"></span>`;
  box.querySelector("[data-k='snd-go']").onclick = () => homeInstallSounds(r.need);
  bindAll();
}
async function homeInstallSounds(need) {
  if (HMS.busy) return;
  HMS.busy = true;
  const box = $("#hm-snd"), btn = box && box.querySelector("[data-k='snd-go']"), st = $("#hm-snd-st");
  if (btn) btn.disabled = true;
  const groups = new Map();
  for (const x of need) {
    if (!groups.has(x.pack)) groups.set(x.pack, []);
    groups.get(x.pack).push(x.inst);
  }
  const packs = [...groups.entries()];
  try {
    for (let k = 0; k < packs.length; k++) {
      const [pack, only] = packs[k];
      const r = await api.post("/api/content/install", { pack, only });
      if (r.error) throw new Error(r.error);
      for (;;) {
        await new Promise((x) => setTimeout(x, 700));
        const j = await api.get(`/api/process/${r.job}`);
        if (st) st.textContent = `${tr("Встановлюю звуки")} ${k + 1}/${packs.length}… ${Math.round((j.progress || 0) * 100)}%`;
        if (j.status === "done") break;
        if (j.status === "error" || j.status === "cancelled") throw new Error(j.error || tr("Не вдалося."));
      }
    }
    toast(tr("Записані інструменти встановлено. Вони вже працюватимуть у новому проєкті."));
  } catch (e) {
    toast(tr("Не вдалося встановити") + ": " + e.message, true);
  } finally {
    HMS.busy = false;
    homeSoundsRefresh();
  }
}
const HMJ = { job: null, stop: false, last: null };
async function homeFromSong(req, show) {
  const o = await api.get("/api/song/options").catch(() => ({}));
  if (!o.ready) throw new Error(tr("Модуль пісень ще не встановлено. Його можна встановити в «Налаштування» → «Додаткові модулі», або виберіть інше в полі «Хто складає»."));
  const p = typeof SG_PRESETS !== "undefined" && SG_PRESETS.find((x) => x.n === req.preset);
  const know = await api.post("/api/arrange/understand", { prompt: req.prompt || "", preset: req.preset || null, soft_preset: !!req.soft_preset }).catch(() => ({}));
  const body = { task: "text2music", instrumental: true, lyrics: "", title: "", prompt: [p && p.p ? p.p[0] : "", know.genre || "", req.prompt || ""].filter(Boolean).join(", ") || "instrumental music",
    duration: Math.max(15, Math.min(285, Math.round(req.seconds || know.seconds || req.default_seconds || 120))), bpm: req.bpm || know.bpm || null, key: req.key || know.key || null, steps: req.quality === "ultimate" ? 20 : req.quality === "fast" ? 8 : 12,
    seed: req.seed ?? Math.floor(Math.random() * 1e9), analyze: false, enrich: !!o.plan_ready, tier: (typeof sgTierPick === "function" && sgTierPick()) || (o.device && o.device.recommended) || "eco" };
  const step = (a, b) => (f, j) => { if (j && j.status === "cancelled") throw new Error(tr("Створення скасовано.")); show(a + b * f, tr("Модуль складає чернетку…")); };
  const r = await sgJob("/api/song/generate", body, step(0.02, 0.48), (id) => { HMJ.job = id; });
  return sgConvert(r, (f, t) => show(0.5 + 0.48 * f, t), (id) => { HMJ.job = id; });
}
async function homeRunArrange(req, url = "/api/arrange/generate") {
  if (HMJ.job) return toast(tr("Композиція вже створюється."), true);
  if (makerFits(req, url)) {
    const way = await makerNeed();
    if (!way) return;
    if (way === "live") url = "/api/make";
  }
  const like = !!(req.like && typeof homeFromLike === "function" && LIKE.file);
  const song = !like && req.composer === "song";
  const t0 = performance.now();
  if (!song && !like && req.composer && typeof coaEnsure === "function" && !(await coaEnsure())) return;
  const box = $("#hm-run"), bar = box && box.querySelector(".hm-bar i"), txt = $("#hm-run-t");
  const show = (f, t) => {
    prepStep("compose", f, t || "Створюю…");
    if (!box) return;
    box.hidden = false;
    bar.style.width = Math.round(Math.max(0.03, f) * 100) + "%";
    txt.textContent = tr(t || "Створюю…");
  };
  const mode = req.quality || "studio";
  prepOpen({ name: req.title || "", eta: !song && !like && url === "/api/arrange/generate" ? (UIP.hmTime || {})[mode] || 0 : 0, stages: song || like || url === "/api/make" ? PREP_STAGES.map((x) => x[0] === "compose" ? [x[0], x[1], 300] : x) : PREP_STAGES,
    stop: () => { HMJ.stop = true; if (HMJ.job && HMJ.job !== "song" && HMJ.job !== "like") api.post(`/api/process/${HMJ.job}/cancel`, {}).catch(() => {}); } });
  HMJ.stop = false;
  show(0.02, "Створюю композицію…");
  $$("[data-k='inst-go'],[data-k='surprise'],[data-k='auto']").forEach((b) => b.disabled = true);
  try {
    let p;
    if (like) {
      HMJ.job = "like";
      p = await homeFromLike(req, show);
    } else if (song) {
      HMJ.job = "song";
      p = await homeFromSong(req, show);
    } else {
      const pick = HMJ.pick;
      HMJ.pick = null;
      const body = { ...req, ...(pick || {}), ...(typeof phrasesBody === "function" ? phrasesBody(req, url, pick) : {}), auto_balance: false, soundprint: typeof autoLevel !== "function" || autoLevel() !== "manual" };
      if (!pick && !body.composer && body.quality === "ultimate" && typeof coaReady === "function") {
        const c = await coaReady().catch(() => null);
        if (c && c.ready) body.composer = "best";
      }
      const r = await api.post(url, body);
      if (r.error) throw new Error(r.error);
      HMJ.job = r.job;
      let j;
      for (;;) {
        await new Promise((x) => setTimeout(x, 300));
        j = await api.get(`/api/process/${r.job}`);
        show(j.progress || 0, j.stage);
        if (j.status === "done") break;
        if (j.status === "cancelled") { toast(tr("Створення скасовано.")); return; }
        if (j.status === "error") throw new Error(j.error || tr("Не вдалося."));
      }
      p = j.result.projects[0];
    }
    const finish = async () => {
      const prev = HMJ.last;
      HMJ.last = { req, pid: p.pid, title: p.title, info: p, prev: prev && prev.req === req ? prev.pid : null };
      ARP.vox = !!(req.vox || (!req.pid && (UIP.hmInst || {}).vox));
      await arrOpen(p.pid, null, null, p.title);
      if (like) await likeTone();
      const miss = (p.fallbacks || []).filter((x) => /не завантажено|не вдалося підготувати/.test(x));
      if (miss.length) toast(miss.map(tr).join(" "), true);
      if (p.originality && p.originality.matches) toast(tr("У мелодії є фрагмент, схожий на відому пісню. Змініть кілька нот або створіть інший варіант."), true);
      if (typeof postCreateBar === "function") postCreateBar();
    };
    if (PREP.folded && S.view === "project") {
      prepClose(true);
      toast(`${tr("Нова композиція готова")}: ${p.title || ""}`, false, [tr("Відкрити"), () => finish().catch((e) => toast(e.message, true))]);
      return;
    }
    await finish();
    if (!song && !like && url === "/api/arrange/generate") {
      const k = mode, sec = (performance.now() - t0) / 1000, was = (UIP.hmTime || {})[k];
      UIP.hmTime = { ...(UIP.hmTime || {}), [k]: Math.round(was ? 0.5 * was + 0.5 * sec : sec) };
      saveUI();
    }
  } catch (e) {
    toast(e.message, true);
  } finally {
    HMJ.job = null;
    prepClose(true);
    if (box) box.hidden = true;
    const md = $("#hm-modes");
    if (md) md.innerHTML = homeModesHtml();
    $$("[data-k='inst-go'],[data-k='surprise'],[data-k='auto']").forEach((b) => b.disabled = false);
  }
}
function homeTitle(text) {
  const t = String(text || "").split(/[,.;\n]/).map((x) => x.trim()).find((x) => x && !/^\d/.test(x)) || "";
  return t.length > 2 ? (t[0].toUpperCase() + t.slice(1)).slice(0, 48).trim() : "";
}
function homeInstReq() {
  const st = UIP.hmInst || {};
  const req = { preset: st.genre || null, soft_preset: !st.pin, prompt: homePrompt(st), default_seconds: 120, quality: homeMode(), variants: 1, sound: "best", taste: true, history: true };
  if (st.dur) req.seconds = st.dur;
  if (st.voice) req.voice = st.voice;
  if (st.who) req.composer = st.who;
  if (+st.bpm >= 40 && +st.bpm <= 220) req.bpm = +st.bpm;
  if (st.key) req.key = st.key;
  if (st.seed !== "" && st.seed != null && isFinite(+st.seed)) req.seed = Math.max(0, Math.floor(+st.seed));
  if (!req.preset) req.surprise = true;
  const name = homeTitle(st.text);
  if (name) req.title = name;
  return req;
}
const HREF = { info: null, pid: null };
async function homeRefOpen() {
  let list = [];
  try { list = (await api.get("/api/projects")).filter((p) => p.kind === "audio" && (p.mode === "mix" || p.mode === "stems")); } catch (e) {}
  const m = careModalBox("ref-modal", tr("Нова пісня за зразком"), `<p class="muted">${escapeHtml(tr("Виберіть розібрану пісню. Програма візьме з неї план — темп, тональність, форму, акорди, ритм ударних і де вступають інструменти — і напише нову пісню: усі ноти заново, мелодія своя."))}</p>
    <div class="arr-row"><label>${escapeHtml(tr("Пісня-зразок"))}<select id="ref-pid">${list.length ? list.map((p) => `<option value="${escapeHtml(p.id)}" data-notr>${escapeHtml(p.title)}</option>`).join("") : `<option value="">${escapeHtml(tr("Ще немає розібраних пісень"))}</option>`}</select></label>
    <button class="btn ghost sm" id="ref-new" data-hint="${escapeHtml(tr("Відкрити «Розбір пісні»: виберіть mp3 чи wav, програма розкладе її на доріжки й ноти. Потім поверніться сюди"))}">${escapeHtml(tr("Розібрати нову пісню…"))}</button></div>
    <div id="ref-info" class="small"></div>
    <div class="arr-row"><label>${escapeHtml(tr("Жанр нової пісні"))}<select id="ref-genre"></select></label></div>
    <label class="chk" data-hint="${escapeHtml(tr("Нова пісня йтиме в тому самому темпі, що й зразок"))}"><input type="checkbox" id="ref-tempo" checked> ${escapeHtml(tr("Той самий темп"))}</label>
    <label class="chk" data-hint="${escapeHtml(tr("Та сама тональність і та сама послідовність акордів. Без галочки — нова гармонія"))}"><input type="checkbox" id="ref-chords" checked> ${escapeHtml(tr("Та сама тональність і акорди"))}</label>
    <label class="chk" data-hint="${escapeHtml(tr("Бочка, малий барабан і хай-хет грають той самий ритм, що й у зразку; брейки в кінці частин — нові"))}"><input type="checkbox" id="ref-drums" checked> ${escapeHtml(tr("Ритм ударних як у зразку"))}</label>
    <label class="chk" data-hint="${escapeHtml(tr("Бас грає в тому самому ритмі, що й у зразку, але на акордах нової пісні"))}"><input type="checkbox" id="ref-bass" checked> ${escapeHtml(tr("Ритм басу як у зразку"))}</label>
    <label class="chk" data-hint="${escapeHtml(tr("Дрібні зсуви від сітки, від яких ритм «дихає», і співвідношення гучності інструментів"))}"><input type="checkbox" id="ref-feel" checked> ${escapeHtml(tr("Грув і баланс як у зразку"))}</label>
    <label class="chk" data-hint="${escapeHtml(tr("Там, де у зразку співають, звучатиме нова інструментальна мелодія. Вона не повторює мелодію зразка"))}"><input type="checkbox" id="ref-melody" checked> ${escapeHtml(tr("Нова мелодія там, де співають"))}</label>
    <div class="row-end"><button class="btn primary" id="ref-go" disabled>${escapeHtml(tr("Створити"))}</button></div>`);
  const sel = $("#ref-pid", m), info = $("#ref-info", m), gsel = $("#ref-genre", m), go = $("#ref-go", m);
  const load = async () => {
    HREF.info = null;
    go.disabled = true;
    if (!sel.value) { info.textContent = ""; gsel.innerHTML = ""; return; }
    info.textContent = tr("Слухаю пісню…");
    try {
      const r = await api.get(`/api/arrange/reference/${encodeURIComponent(sel.value)}`);
      if (r.error) throw new Error(r.error);
      HREF.info = r;
      const names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
      const inst = Object.keys(r.kinds || {}).map((k) => tr(({ vocals: "вокал", drums: "ударні", percussion: "перкусія", bass: "бас", guitar: "гітара", piano: "клавішні", synth: "синтезатор", strings: "струнні", pad: "пед", other: "інше", brass: "мідні", woodwinds: "дерев'яні духові", backing: "бек-вокал", fx: "ефекти" })[k] || k)).join(", ");
      info.innerHTML = `<b>${Math.round(r.bpm)} BPM · ${names[r.key.tonic]} ${r.key.mode === "minor" ? "minor" : "major"} · ${Math.round(r.seconds / 60 * 10) / 10} ${escapeHtml(tr("хв"))}</b><br>${escapeHtml(tr("Форма"))}: ${r.form.map((x) => escapeHtml(tr(x))).join(" → ")}<br>${escapeHtml(tr("Інструменти"))}: ${escapeHtml(inst || tr("не визначено"))}`;
      const first = new Set(r.genres.map((g) => g.id));
      gsel.innerHTML = r.genres.map((g, i) => `<option value="${g.id}">${escapeHtml(tr(g.name))}${i === 0 ? " — " + escapeHtml(tr("найближчий")) : ""}</option>`).join("") + `<option disabled>──────</option>` + r.all.filter((g) => !first.has(g.id)).map((g) => `<option value="${g.id}">${escapeHtml(tr(g.name))}</option>`).join("");
      go.disabled = false;
    } catch (e) { info.textContent = tr("Не вдалося прослухати пісню") + ": " + e.message; }
  };
  sel.onchange = load;
  $("#ref-new", m).onclick = () => { m.hidden = true; homeAnalyze(); };
  go.onclick = () => {
    if (!HREF.info) return;
    m.hidden = true;
    homeRunArrange({ pid: sel.value, genre: gsel.value, keep_tempo: $("#ref-tempo", m).checked, keep_chords: $("#ref-chords", m).checked, keep_key: $("#ref-chords", m).checked,
      keep_drums: $("#ref-drums", m).checked, keep_bass: $("#ref-bass", m).checked, keep_feel: $("#ref-feel", m).checked, melody: $("#ref-melody", m).checked, quality: homeMode() }, "/api/arrange/reference");
  };
  load();
}
const HLN = { timer: 0, busy: false };
async function homeLearnOpen(genre) {
  let list = [], st;
  try {
    list = (await api.get("/api/projects")).filter((p) => p.kind === "audio" && (p.mode === "mix" || p.mode === "stems"));
    st = await api.get("/api/arrange/learn");
  } catch (e) { return toast(e.message, true); }
  const cur = (UIP.hmInst || {}).genre, byName = st.all.find((g) => g.name === cur);
  const pick = genre || "auto";
  const m = careModalBox("learn-modal", tr("Мій стиль"), `<p class="muted">${escapeHtml(tr("Дайте програмі послухати ваші пісні: від 3, краще 10–30. Програма розпізнає жанр, темп, тональність, акорди, форму та інструменти й вивчить манеру мелодій, ритм, баланс і тембр. Самі мелодії не копіюються."))}</p>
    <div class="ln-drop"><button class="btn primary" id="ln-dir">${escapeHtml(tr("Вибрати папку з піснями"))}</button><button class="btn" id="ln-file">${escapeHtml(tr("Вибрати файли"))}</button><button class="btn" id="ln-midi" data-hint="${escapeHtml(tr("Точні ноти найкраще вчать мелодій. Підійдуть файли .mid або архів .zip із ними"))}">${escapeHtml(tr("Додати MIDI"))}</button><button class="btn ghost" id="ln-duel" data-hint="${escapeHtml(tr("Програма грає два приспіви, ви вибираєте кращий. Так вона вчиться вашого смаку"))}">${escapeHtml(tr("Навчити слух"))}</button></div>
    <label class="chk" data-hint="${escapeHtml(tr("Розібрані доріжки однієї пісні займають сотні мегабайтів. Без галочки після вивчення лишаються тільки знання, самі доріжки видаляються"))}"><input type="checkbox" id="ln-keep"> ${escapeHtml(tr("Залишати розібрані доріжки в проєктах"))}</label>
    <div class="arr-row"><label>${escapeHtml(tr("Жанр"))}<select id="ln-genre"><option value="auto">${escapeHtml(tr("Визначити автоматично"))}</option>${st.all.map((g) => `<option value="${g.id}" ${g.id === pick ? "selected" : ""}>${escapeHtml(tr(g.name))}</option>`).join("")}</select></label></div>
    <div id="ln-jobs" class="small" aria-live="polite"></div>
    <div id="ln-ask" class="small"></div>
    <div id="ln-have" class="small"></div>
    <div id="ln-mid" class="small"></div>
    <details ${list.length ? "" : "hidden"}><summary>${escapeHtml(tr("Пісні, які вже розібрано"))}</summary>
    <div id="ln-list" class="ln-list">${list.length ? list.map((p) => `<label class="chk"><input type="checkbox" value="${escapeHtml(p.id)}"> <span data-notr>${escapeHtml(p.title)}</span></label>`).join("") : `<span class="muted small">${escapeHtml(tr("Ще немає розібраних пісень"))}</span>`}</div><div class="row-end"><button class="btn ghost" id="ln-auto" ${list.length ? "" : "disabled"} data-hint="${escapeHtml(tr("Програма сама визначить жанр кожної розібраної пісні й додасть її куди треба. Помилилася — приберіть пісню з жанру хрестиком"))}">${escapeHtml(tr("Вивчити всі"))}</button><button class="btn" id="ln-go">${escapeHtml(tr("Вивчити вибрані"))}</button></div></details>
    <input type="file" id="ln-files" accept="${LIKE_EXT}" multiple hidden><input type="file" id="ln-folder" webkitdirectory multiple hidden><input type="file" id="ln-midis" accept=".mid,.midi,.zip" multiple hidden>
    <label class="chk" data-hint="${escapeHtml(tr("Точний розбір у кілька разів довший. Для навчання зазвичай досить швидкого"))}"><input type="checkbox" id="ln-exact" ${UIP.lnExact ? "checked" : ""}> ${escapeHtml(tr("Точніший, але повільніший розбір"))}</label>
    <label class="chk" data-hint="${escapeHtml(tr("Без галочки «Створити» працює за вбудованими правилами жанру"))}"><input type="checkbox" id="ln-on" ${st.on ? "checked" : ""}> ${escapeHtml(tr("Використовувати вивчене під час створення"))}</label>
    <p class="muted small">${escapeHtml(tr("Кожна пісня розбирається кілька хвилин або довше. Вікно можна закрити: робота триває, а якщо вимкнути програму, її можна буде продовжити."))}</p>
    <div id="ln-src"></div>`);
  mysSources(m);
  $("#ln-exact", m).onchange = (e) => { UIP.lnExact = e.target.checked; saveUI(); };
  const gsel = $("#ln-genre", m), have = $("#ln-have", m), jobs = $("#ln-jobs", m), go = $("#ln-go", m);
  const show = () => {
    const gs = gsel.value === "auto" ? st.genres : st.genres.filter((x) => x.id === gsel.value), n = gs.reduce((a, g) => a + g.count, 0);
    have.innerHTML = `<b>${escapeHtml(n >= st.need ? tr("Стиль вивчено") : tr("Ще не вивчено"))}</b> · ${escapeHtml(tr("пісень"))}: ${n}${n < st.need ? ` ${escapeHtml(tr("з"))} ${st.need}` : ""}` + gs.map((g) => `<div class="ln-g"><span class="muted">${escapeHtml(tr(g.name))} · ${g.bpm} BPM</span><div class="ln-songs">${g.songs.map((x) => `<span class="chip ${x.info && !x.sure ? "ln-q" : ""}"><button class="ln-open" data-card="${escapeHtml(x.pid)}" data-notr>${escapeHtml(x.title)}</button> <button class="x" data-g="${escapeHtml(g.id)}" data-del="${escapeHtml(x.pid)}" aria-label="${escapeHtml(tr("Прибрати"))}">&times;</button></span>`).join("")}</div></div>`).join("");
    if (n >= st.need) have.insertAdjacentHTML("beforeend", `<p>${escapeHtml(tr("Щоб створити пісню в цьому стилі, натисніть на головній «Мій стиль», а потім «Створити»."))}</p>`);
    have.querySelectorAll("[data-card]").forEach((b) => { b.onclick = () => songCard(b.dataset.card, st, (r) => { Object.assign(st, r); show(); }); });
    have.querySelectorAll("[data-del]").forEach((b) => { b.onclick = async () => { const r = await api.post("/api/arrange/learn", { genre: b.dataset.g, remove: b.dataset.del }).catch((e) => ({ error: e.message })); if (r.error) return toast(r.error, true); Object.assign(st, r); show(); }; });
    const mg = (st.midi || []).filter((x) => gsel.value === "auto" || x.id === gsel.value), box = $("#ln-mid", m);
    box.innerHTML = mg.length ? `<b>${escapeHtml(tr("Мелодії з MIDI"))}</b>` + mg.map((g) => `<div class="ln-g"><span class="muted">${escapeHtml(tr(g.name))} · ${g.count} · ${escapeHtml(g.active ? tr("враховується") : tr("потрібно від 3 файлів"))}</span> <button class="btn ghost sm" data-mg="${escapeHtml(g.id)}">${escapeHtml(tr("Забути всі"))}</button><details><summary>${escapeHtml(tr("Файли"))}</summary><div class="ln-songs">${g.files.map((x) => `<span class="chip"><span data-notr>${escapeHtml(x.title)}</span> <button class="x" data-g="${escapeHtml(g.id)}" data-mid="${escapeHtml(x.id)}" aria-label="${escapeHtml(tr("Прибрати"))}">&times;</button></span>`).join("")}</div></details></div>`).join("") : "";
    const drop = async (genre2, id) => { const r = await api.post("/api/arrange/learn", { genre: genre2, midi: id }).catch((e) => ({ error: e.message })); if (r.error) return toast(tr(r.error), true); Object.assign(st, r); show(); };
    box.querySelectorAll("[data-mid]").forEach((b) => { b.onclick = () => drop(b.dataset.g, b.dataset.mid); });
    box.querySelectorAll("[data-mg]").forEach((b) => { b.onclick = () => drop(b.dataset.mg, true); });
    MYS.ready = !!st.style_ready;
    mysPlace();
    const run = (st.jobs || []).filter((j) => j.status === "queued" || j.status === "running"), bad = (st.jobs || []).filter((j) => j.status === "error");
    const live = run.find((j) => j.status === "running");
    jobs.innerHTML = (run.length ? `${escapeHtml(tr("Розбираю пісні"))}: ${run.length}${live ? ` · <span data-notr>${escapeHtml(live.title || "")}</span> ${Math.round(live.progress * 100)}%` : ""}` : "") + (bad.length ? `<div>${escapeHtml(tr("Не вдалося розібрати"))}: ${bad.length}</div>` : "") + (st.stopped ? `<div>${escapeHtml(tr("Розбір перервано, залишилося пісень"))}: ${st.stopped} <button class="btn sm" id="ln-resume">${escapeHtml(tr("Продовжити"))}</button></div>` : "");
    const rs = $("#ln-resume", m);
    if (rs) rs.onclick = async () => { rs.disabled = true; const r = await api.post("/api/arrange/learn", { resume: true, model: UIP.lnExact ? "best" : "6" }).catch((e) => ({ error: e.message })); if (r.error) toast(r.error, true); refresh(); };
  };
  const ask = async () => {
    const box = $("#ln-ask", m);
    if (UIP.lnAsked || box.dataset.on || !st.genres.length) return;
    box.dataset.on = "1";
    const r = await api.get("/api/arrange/sources").catch(() => null);
    if (!r || !r.commons.ready || r.commons.on) return;
    box.innerHTML = `<div class="ln-offer"><b>${escapeHtml(tr("Поділитися вивченим з усіма?"))}</b><p>${escapeHtml(tr("Програма розумнішає для всіх, коли люди діляться знаннями. Ідуть лише числа: ритми, акорди, кроки мелодії, баланс звуку. Самі пісні, їхні назви та ваше ім'я лишаються у вас."))}</p><button class="btn sm primary" data-v="1">${escapeHtml(tr("Поділитися"))}</button> <button class="btn sm ghost" data-v="">${escapeHtml(tr("Ні, дякую"))}</button></div>`;
    box.querySelectorAll("[data-v]").forEach((b) => { b.onclick = async () => {
      UIP.lnAsked = true; saveUI(); box.innerHTML = "";
      if (!b.dataset.v) return;
      const x = await api.post("/api/arrange/sources", { share: true }).catch((e) => ({ error: e.message }));
      toast(x.error ? tr(x.error) : tr("Дякую! Знання надсилаються у фоні."), !!x.error);
    }; });
  };
  let left = 0;
  const refresh = async () => {
    clearTimeout(HLN.timer);
    if (m.hidden || !m.isConnected) return;
    try { st = await api.get("/api/arrange/learn"); show(); ask(); } catch (e) { console.warn(e); }
    if ((st.jobs || []).some((j) => j.status === "queued" || j.status === "running")) { left = 20; HLN.timer = setTimeout(refresh, 2000); }
    else if (left > 0) { left -= 1; HLN.timer = setTimeout(refresh, 3000); }
  };
  gsel.onchange = show;
  $("#ln-on", m).onchange = async (e) => { const r = await api.post("/api/arrange/learn", { on: e.target.checked }).catch((x) => ({ error: x.message })); if (r.error) return toast(r.error, true); Object.assign(st, r); show(); };
  const send = async (inp) => {
    const files = [...inp.files];
    inp.value = "";
    if (!files.length || HLN.busy) return;
    HLN.busy = true;
    const known = new Set(st.genres.flatMap((g) => g.songs.map((x) => String(x.title).toLowerCase())).concat((st.jobs || []).filter((j) => j.status === "queued" || j.status === "running").map((j) => String(j.title || "").toLowerCase())));
    const r = await mysSend(files, gsel.value, $("#ln-keep", m).checked, (i, n, name) => { jobs.textContent = `${tr("Передаю пісню")} ${i + 1} ${tr("з")} ${n}: ${name}`; }, known);
    HLN.busy = false;
    if (!r.found) toast(tr("У вибраному місці немає пісень."), true);
    else toast(`${tr("Додано в чергу пісень")}: ${r.ok}.` + (r.same ? ` ${tr("Уже були або понад 60")}: ${r.same}.` : "") + (r.bad ? ` ${tr("Не вдалося прочитати")}: ${r.bad}.` : ""), !r.ok && !!r.bad);
    refresh();
  };
  const midi = async (inp) => {
    const files = [...inp.files];
    inp.value = "";
    if (!files.length || HLN.busy) return;
    HLN.busy = true;
    const line = $("#ln-mid", m);
    try {
      const r = await mysMidi(files, gsel.value, (p, s) => { line.textContent = `${tr(s || "Вивчаю MIDI…")} ${Math.round(p * 100)}%`; });
      if (!r) toast(tr("Виберіть файли MIDI."), true);
      else {
        st.midi = r.midi;
        toast(`${tr("Вивчено файлів MIDI")}: ${r.ok}.` + (r.same ? ` ${tr("Уже були")}: ${r.same}.` : "") + (r.failed ? ` ${tr("Не підійшло")}: ${r.failed}. ${tr(r.bad[0].error)}` : ""), !r.ok && !r.same);
      }
    } catch (e) { toast(tr(e.message), true); }
    HLN.busy = false;
    show();
  };
  $("#ln-midi", m).onclick = () => { if (gsel.value === "auto") { gsel.focus(); return toast(tr("Виберіть жанр: для MIDI його треба вказати самому."), true); } $("#ln-midis", m).click(); };
  $("#ln-midis", m).onchange = (e) => midi(e.target);
  $("#ln-dir", m).onclick = () => $("#ln-folder", m).click();
  $("#ln-duel", m).onclick = () => { m.hidden = true; openDuel(); };
  $("#ln-file", m).onclick = () => $("#ln-files", m).click();
  $("#ln-folder", m).onchange = (e) => send(e.target);
  $("#ln-files", m).onchange = (e) => send(e.target);
  $("#ln-auto", m).onclick = async () => {
    if (HLN.busy) return;
    HLN.busy = true;
    go.disabled = true;
    try {
      const r = await sgJob("/api/arrange/learn", { auto: true }, (f, j) => { jobs.textContent = `${tr(j.stage || "Вивчаю пісні…")} ${Math.round(f * 100)}%`; });
      const n = Object.values(r.added || {}).reduce((a, b) => a + b, 0), top = Object.keys(r.added || {})[0];
      if (top) gsel.value = "auto";
      toast(n ? `${tr("Розподілено пісень")}: ${n}. ${tr("Жанрів")}: ${Object.keys(r.added).length}.` : tr("Нових розібраних пісень немає."));
    } catch (e) { toast(e.message, true); }
    HLN.busy = false;
    go.disabled = false;
    refresh();
  };
  go.onclick = async () => {
    const pids = $$("#ln-list input:checked", m).map((x) => x.value);
    if (!pids.length) return toast(tr("Виберіть хоча б одну пісню."), true);
    if (HLN.busy) return;
    HLN.busy = true;
    go.disabled = true;
    try {
      const r = await sgJob("/api/arrange/learn", { genre: gsel.value, pids }, (f, j) => { jobs.textContent = `${tr(j.stage || "Вивчаю пісні…")} ${Math.round(f * 100)}%`; });
      $$("#ln-list input:checked", m).forEach((x) => { x.checked = false; });
      if (r.failed && r.failed.length) toast(`${tr("Не вдалося вивчити пісень")}: ${r.failed.length}. ${tr(r.failed[0].error)}`, true);
      else toast(tr("Пісні вивчено."));
    } catch (e) { toast(e.message, true); }
    HLN.busy = false;
    go.disabled = false;
    refresh();
  };
  show();
  refresh();
}
function homeCreate() {
  if (typeof openSongStudio === "function") openSongStudio({ task: "arrange" });
}
function homeVoice() {
  if (typeof wizVoice === "function") {
    wizVoice();
    const m = $("#wiz-modal");
    const back = m && m.querySelector("#wiz-back");
    if (back) back.onclick = () => { m.hidden = true; };
  }
}
function homeBindInst() {
  const q = $("#hm-q"), adv = $("#hm-adv");
  q.addEventListener("input", () => { UIP.hmInst = { ...(UIP.hmInst || {}), text: q.value, pin: false }; homeUnderstandSoon(); });
  q.addEventListener("blur", () => saveUI());
  q.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("[data-k='inst-go']").click(); } });
  adv.addEventListener("toggle", () => { UIP.hmAdv = adv.open; saveUI(); });
  homeUnderstand();
}
function homeBuild() {
  const home = $("#view-home");
  if (!home || $("#hm")) return;
  const sec = document.createElement("section");
  sec.id = "hm";
  sec.className = "hm";
  const card = (k, t, d) => `<button class="hm-card" data-k="${k}"><b>${escapeHtml(tr(t))}</b><span>${escapeHtml(tr(d))}</span></button>`;
  sec.innerHTML = `<div class="hm-restore" id="hm-restore" hidden><span class="hm-restore-text"></span><button class="btn ghost sm" data-k="recovery">${escapeHtml(tr("Центр відновлення"))}</button></div>
    <section class="hm-inst" id="hm-inst">${homeInstHtml()}</section>
    <div class="hm-tasks">${card("sbuild", "Пісня з мого тексту", "Ваш текст → музика й мелодія, яку легко заспівати")}${card("voice", "Записати голос", "Під свій мінус, новий біт або метроном")}${card("analyze", "Розібрати пісню", "Готова пісня → окремі доріжки, ноти й акорди")}${card("teach", "Навчити на піснях", "Ваші завантажені пісні → жанр, акорди, стиль і нові пісні в ньому")}</div>
    <div class="hm-recent-wrap"><h3>${escapeHtml(tr("Останні проєкти"))}</h3><div id="hm-recent" class="hm-recent"></div></div>
    <div class="hm-more">
      <button class="btn ghost sm" data-k="duel">${escapeHtml(tr("Навчити слух"))}</button>
      <button class="btn ghost sm" data-k="open">${escapeHtml(tr("Усі проєкти"))}</button>
      <button class="btn ghost sm" data-k="new">${escapeHtml(tr("Порожній проєкт"))}</button>
      <button class="btn ghost sm" data-k="demo">${escapeHtml(tr("Демопроєкт"))}</button>
      <button class="btn ghost sm" data-k="pad">${escapeHtml(tr("Лончпад"))}</button>
      <button class="btn ghost sm" data-k="beatbox">${escapeHtml(tr("Бітбокс і лупи"))}</button>
      <button class="btn ghost sm" data-k="tools">${escapeHtml(tr("Усі інструменти…"))}</button>
      <label class="hm-simple" data-hint="${escapeHtml(tr("Простий вигляд показує в редакторі лише потрібне й веде кроками: музика → голос → звучання → експорт. Проєкти не змінюються"))}"><input type="checkbox" id="hm-simple"> ${escapeHtml(tr("Простий вигляд редактора"))}</label>
    </div>`;
  home.insertBefore(sec, home.firstElementChild);
  const back = document.createElement("div");
  back.className = "hm-anback";
  back.innerHTML = `<button class="btn ghost sm" data-k="back">← ${escapeHtml(tr("На головну"))}</button><b>${escapeHtml(tr("Розбір аудіо"))}</b><span class="muted small">${escapeHtml(tr("Перетягніть пісню або стеми в поле нижче"))}</span>`;
  sec.after(back);
  back.querySelector("[data-k=back]").onclick = homeAnalyzeBack;
  document.body.classList.add("hm-on");
  const inst = $("#hm-inst", sec);
  inst.addEventListener("change", (e) => {
    if (e.target.id === "hm-q") return;
    const prevGenre = (UIP.hmInst || {}).genre || "";
    UIP.hmInst = { ...(UIP.hmInst || {}), pin: !!(UIP.hmInst || {}).pin || $("#hm-genre", sec).value !== ((UIP.hmInst || {}).genre || ""), genre: $("#hm-genre", sec).value, dur: +$("#hm-dur", sec).value, bpm: $("#hm-bpm", sec).value, key: $("#hm-key", sec).value, seed: $("#hm-seed", sec).value, vox: !!($("#hm-vox", sec) || {}).checked, voice: ($("#hm-voice", sec) || {}).value || "", who: ($("#hm-who", sec) || {}).value || "" };
    saveUI();
    if (prevGenre !== UIP.hmInst.genre) homeSoundsRefresh();
    homeUnderstandSoon();
  });
  homeBindInst();
  $("#hm-simple", sec).onchange = (e) => setLevel(e.target.checked ? "beginner" : UIP.levelFull || "assisted");
  homeSoundsRefresh();
  sec.addEventListener("contextmenu", (e) => {
    const row = e.target.closest(".hm-proj");
    if (!row) return;
    e.preventDefault();
    const pid = row.dataset.pid, pinned = (UIP.pins || []).includes(pid);
    const run = (k) => () => { const b = row.querySelector(`[data-k="${k}"]`); if (b) b.click(); };
    menu(e, [
      [tr("Відкрити"), run("open")],
      [pinned ? tr("Відкріпити") : tr("Закріпити вгорі"), run("pin")],
      [tr("Показати в папці"), run("folder")],
      null,
      [tr("Прибрати зі списку"), run("hide")],
    ]);
  });
  sec.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.qmode) {
      UIP.arrQuality = b.dataset.qmode;
      saveUI();
      $("#hm-modes", sec).innerHTML = homeModesHtml();
      return;
    }
    if (b.dataset.gchip) {
      const g = (UIP.hmInst || {}).genre === b.dataset.gchip ? "" : b.dataset.gchip;
      $("#hm-genre", sec).value = g;
      UIP.hmInst = { ...(UIP.hmInst || {}), genre: g, pin: !!g };
      saveUI();
      homeSoundsRefresh();
      return homeUnderstand();
    }
    if (b.dataset.mood != null) {
      UIP.hmInst = { ...(UIP.hmInst || {}), mood: b.dataset.mood };
      saveUI();
      $$("[data-mood]", sec).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", x === b); });
      return homeUnderstand();
    }
    const k = b.dataset.k, row = b.closest(".hm-proj");
    if (row) {
      const pid = row.dataset.pid;
      if (k === "open") return openProject(pid);
      if (k === "pin") {
        const s = new Set(UIP.pins || []);
        s.has(pid) ? s.delete(pid) : s.add(pid);
        UIP.pins = [...s];
        saveUI();
        return homeRenderRecent();
      }
      if (k === "hide") {
        UIP.recentHidden = [...new Set([...(UIP.recentHidden || []), pid])];
        saveUI();
        homeRenderRecent();
        return toast(tr("Прибрано зі списку. Проєкт лишився на диску — його видно в «Усі проєкти»."));
      }
      if (k === "folder") return api.post(`/api/project/${encodeURIComponent(pid)}/reveal`, {}).catch((x) => toast(x.message, true));
    }
    if (k === "all") return show("projects");
    if (k === "unhide") {
      UIP.recentHidden = [];
      saveUI();
      return homeRenderRecent();
    }
    if (k === "auto") return homeAuto();
    if (k === "surprise") return homeRunArrange({ surprise: true, prompt: "", preset: null, seconds: (UIP.hmInst || {}).dur || 120, quality: homeMode(), variants: 1, sound: "best", taste: true, history: true });
    if (k === "inst-go") return homeRunArrange({ ...homeInstReq(), like: typeof LIKE !== "undefined" && !!LIKE.file });
    if (k === "inst-stop") {
      if (HMJ.job) api.post(`/api/process/${HMJ.job}/cancel`, {}).catch(() => {});
      return;
    }
    if (k === "inst-adv") return homeCreate();
    if (k === "inst-reset") {
      UIP.hmInst = { text: $("#hm-q", sec).value };
      saveUI();
      inst.innerHTML = homeInstHtml();
      homeSoundsRefresh();
      return homeBindInst();
    }
    if (k === "tools") return openAllTools();
    if (k === "inst-ref") return homeRefOpen();
    if (k === "inst-learn") return homeLearnOpen();
    if (k === "analyze") return homeAnalyze();
    if (k === "teach") return homeLearnOpen();
    if (k === "duel") return openDuel();
    if (k === "voice") return homeVoice();
    if (k === "new") return $("#mode-new").click();
    if (k === "open") return show("projects");
    if (k === "demo") return wizExplore();
    if (k === "sbuild") return openSongBuilder();
    if (k === "pad") return $("#mode-pad").click();
    if (k === "beatbox") return $("#mode-beatbox").click();
    if (k === "recovery") return openRecovery();
  });
  applyLevel();
  homeRefresh();
}
addEventListener("load", () => { const md = $("#hm-modes"); if (md) md.innerHTML = homeModesHtml(); });
function firstRun() {
  if (UIP.wizDone) return;
  UIP.wizDone = true;
  if (!UIP.level) setLevel("beginner", true);
  saveUI();
  const q = $("#hm-q");
  if (q) q.focus();
}
(function homeInit() {
  homeBuild();
  const _show = show;
  show = function(v) {
    const r = _show.apply(this, arguments);
    if (v === "home") homeRefresh();
    else document.body.classList.remove("hm-an");
    return r;
  };
  const _setUi = setUi;
  setUi = function(box) {
    _setUi(box);
    const row = document.createElement("div");
    row.className = "set-sec";
    row.innerHTML = `${setHead("Режим роботи", "Впливає лише на те, скільки панелей і параметрів видно. Проєкти, ноти, ефекти й історія не змінюються; перемикати можна будь-коли.")}${homeLevelPicker()}<p class="muted small hm-level-desc"></p>`;
    box.insertBefore(row, box.children[1] || null);
    row.addEventListener("click", (e) => {
      const b = e.target.closest("[data-lvl]");
      if (b) setLevel(b.dataset.lvl);
    });
    applyLevel();
  };
  const _view = MENUS["Вигляд"];
  MENUS["Вигляд"] = () => {
    const a = _view();
    const cur = homeLevel();
    return a.concat([null], HOME_LEVELS.map(([k, l]) => [(k === cur ? "✓ " : "") + tr("Режим") + ": " + tr(l), () => setLevel(k)]));
  };
  const _open = openProject;
  openProject = async function() {
    const r = await _open.apply(this, arguments);
    applyLevel();
    return r;
  };
  const _wiz = openWizard;
  openWizard = function() {
    _wiz.apply(this, arguments);
    const m = $("#wiz-modal");
    const lead = m && m.querySelector(".wiz-lead");
    if (!lead || m.querySelector(".wiz-level")) return;
    const row = document.createElement("div");
    row.className = "wiz-level";
    row.innerHTML = `<span class="muted small">${escapeHtml(tr("Ваш досвід (можна змінити пізніше):"))}</span>${homeLevelPicker()}`;
    lead.before(row);
    row.addEventListener("click", (e) => {
      const b = e.target.closest("[data-lvl]");
      if (b) setLevel(b.dataset.lvl, true);
    });
    applyLevel();
  };
})();
