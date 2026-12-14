"use strict";
const HOME_LEVELS = [
  ["beginner", "Початківець", "Покрокові сценарії, зрозумілі назви, автоматичні параметри"],
  ["assisted", "З допомогою", "Редактор, ноти й мікшер з підказками та рекомендаціями"],
  ["pro", "Професійний", "Усі параметри, моделі, маршрутизація й плагіни"],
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
  b.dataset.hint = "Показати всі інструменти редактора (режим «З допомогою»)";
  b.onclick = () => setLevel("assisted");
  rec.after(b);
}
function setLevel(lvl, quiet) {
  if (!HOME_LEVELS.some((x) => x[0] === lvl)) return;
  UIP.level = lvl;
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
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} хв тому`;
  if (s < 86400) return `${Math.round(s / 3600)} год тому`;
  if (s < 86400 * 7) return `${Math.round(s / 86400)} дн. тому`;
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
  const drafts = typeof recAll === "function" ? await recAll().catch(() => []) : [];
  HOME.drafts = drafts.length;
  const banner = $("#hm-restore");
  if (banner) {
    banner.hidden = !drafts.length;
    if (drafts.length) banner.querySelector(".hm-restore-text").setAttribute("data-notr", "");
      banner.querySelector(".hm-restore-text").textContent = drafts.length === 1 ? `${tr("Є незбережені зміни в проєкті")} «${drafts[0].name || drafts[0].pid}»` : `${tr("Є незбережені зміни в проєктах:")} ${drafts.length}`;
  }
}
function homeAnalyze() {
  const target = $("#view-home .hero");
  if (target) target.scrollIntoView({ behavior: UIP.motion ? "smooth" : "auto", block: "start" });
  if (typeof setMode === "function") setMode("mix");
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
function homeBuild() {
  const home = $("#view-home");
  if (!home || $("#hm")) return;
  const sec = document.createElement("section");
  sec.id = "hm";
  sec.className = "hm";
  sec.innerHTML = `<div class="hm-top">
      <div class="hm-id"><h1>InkBeat Studio</h1><p class="lead">${escapeHtml(tr("Музична студія на вашому комп'ютері: створюйте редаговані композиції, розбирайте пісні на доріжки й ноти, записуйте та зводьте голос. Працює без інтернету."))}</p></div>
      <div class="hm-mode"><span class="muted small">${escapeHtml(tr("Режим роботи"))}</span>${homeLevelPicker()}<span class="muted small hm-level-desc"></span></div>
    </div>
    <div class="hm-restore" id="hm-restore" hidden><span class="hm-restore-text"></span><button class="btn ghost sm" data-k="recovery">${escapeHtml(tr("Центр відновлення"))}</button></div>
    <div class="hm-main">
      <button class="hm-card hm-create" data-k="create"><span class="hm-n">1</span><b>${escapeHtml(tr("Створити музику"))}</b><span>${escapeHtml(tr("Опишіть жанр і настрій або натисніть «Здивуй мене» — вийде редагований проєкт з нотами, інструментами й міксом."))}</span><em class="lvl-hint">${escapeHtml(tr("Підходить, навіть якщо ви не знаєте теорії музики."))}</em></button>
      <button class="hm-card hm-analyze" data-k="analyze"><span class="hm-n">2</span><b>${escapeHtml(tr("Розібрати аудіо"))}</b><span>${escapeHtml(tr("Готова пісня або стеми → окремі доріжки, MIDI-ноти, темп, тональність і акорди."))}</span><em class="lvl-hint">${escapeHtml(tr("Перетягніть файл у поле нижче або натисніть сюди."))}</em></button>
      <button class="hm-card hm-voice" data-k="voice"><span class="hm-n">3</span><b>${escapeHtml(tr("Записати голос"))}</b><span>${escapeHtml(tr("Під свій мінус, під новий біт або під метроном: дублі, відлік, природна обробка."))}</span><em class="lvl-hint">${escapeHtml(tr("Знадобиться мікрофон; навушники допоможуть уникнути відлуння."))}</em></button>
    </div>
    <div class="hm-quick">
      <button class="btn ghost" data-k="new">${escapeHtml(tr("Порожній проєкт"))}</button>
      <button class="btn ghost" data-k="open">${escapeHtml(tr("Відкрити проєкт"))}</button>
      <button class="btn ghost" data-k="demo">${escapeHtml(tr("Спробувати демопроєкт"))}</button>
      <button class="btn ghost" data-k="song">${escapeHtml(tr("Пісня з тексту"))}</button>
      <button class="btn ghost" data-k="sbuild" data-hint="${escapeHtml(tr("Текст пісні → форма, інструментал і вокальна мелодія під ваш голос з підписаними складами. Усе редагується нотами"))}">${escapeHtml(tr("Мелодія й мінус під мій текст"))}</button>
      <button class="btn ghost" data-k="pad">${escapeHtml(tr("Лончпад"))}</button>
      <button class="btn ghost" data-k="beatbox">${escapeHtml(tr("Бітбокс і лупи"))}</button>
      <button class="btn ghost lvl-pro-only" data-k="settings">${escapeHtml(tr("Налаштування"))}</button>
    </div>
    <div class="hm-recent-wrap"><h3>${escapeHtml(tr("Останні проєкти"))}</h3><div id="hm-recent" class="hm-recent"></div></div>
    <h2 class="hm-sep">${escapeHtml(tr("Розібрати аудіо"))}</h2>`;
  home.insertBefore(sec, home.firstElementChild);
  document.body.classList.add("hm-on");
  sec.addEventListener("click", async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.dataset.lvl) return setLevel(b.dataset.lvl);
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
    if (k === "create") return homeCreate();
    if (k === "analyze") return homeAnalyze();
    if (k === "voice") return homeVoice();
    if (k === "new") return $("#mode-new").click();
    if (k === "open") return show("projects");
    if (k === "demo") return wizExplore();
    if (k === "song") return $("#mode-song").click();
    if (k === "sbuild") return openSongBuilder();
    if (k === "pad") return $("#mode-pad").click();
    if (k === "beatbox") return $("#mode-beatbox").click();
    if (k === "settings") return openSettings("ui");
    if (k === "recovery") return openRecovery();
  });
  applyLevel();
  homeRefresh();
}
(function homeInit() {
  homeBuild();
  const _show = show;
  show = function(v) {
    const r = _show.apply(this, arguments);
    if (v === "home") homeRefresh();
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
