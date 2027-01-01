"use strict";
const FLOW_STEPS = [
  ["music", "Музика", "Інструментал або пісня з вашого тексту"],
  ["voice", "Голос", "Запис по фразах і розбір дублів"],
  ["sound", "Звучання", "Зведення вокалу, баланс і майстеринг"],
  ["export", "Експорт", "Готовий файл для прослуховування й публікації"],
];
const FLOW = { step: 0 };
function flowOn() {
  return UIP.flow === true || (UIP.flow !== false && homeLevel() === "beginner");
}
function flowHasVoice() {
  return S.B && tracksAll().some((t) => t.recorded || (t.kind === "vocals" && t.has_audio));
}
function flowAuto() {
  if (!S.B) return 0;
  if (flowHasVoice()) return Math.max(FLOW.step, 2);
  return Math.max(FLOW.step, 1);
}
function flowActions(k) {
  const a = [];
  if (k === "music") {
    if (!S.B) {
      a.push(["Створити інструментал", () => homeFocus(), true]);
      a.push(["Пісня з мого тексту", () => openSongBuilder(), false]);
      a.push(["Відкрити проєкт", () => show("projects"), false]);
    } else {
      if (HMJ.last && HMJ.last.pid === S.pid) a.push(["Інший варіант", () => homeRunArrange(HMJ.last.req), false]);
      a.push(["Послухати", () => { if (!S.playing) { seek(0); play(); } }, false]);
      a.push(["Далі: голос →", () => flowGo(1), true]);
    }
  } else if (k === "voice") {
    a.push(["Заспівати мій текст…", () => openSing(), true]);
    a.push(["Записати свій голос", () => flowRecord(), false]);
    a.push(["Пропустити (без голосу)", () => flowGo(2), false]);
  } else if (k === "sound") {
    if (flowHasVoice()) a.push(["Звести вокал", () => vocalAutoMix(), true]);
    a.push(["Вирівняти баланс", () => openMixAssistant(), !flowHasVoice()]);
    a.push(["Майстеринг", () => openMastering(), false]);
    a.push(["Далі: експорт →", () => flowGo(3), false]);
  } else if (k === "export") {
    if (typeof openReleaseKit === "function") a.push(["Готово до випуску…", () => openReleaseKit(), false]);
    a.push(["Експортувати", () => { const b = $("#export-btn"); if (b) b.click(); }, true]);
  }
  return a;
}
function flowRecord() {
  openRecorder();
  setTimeout(() => { REC.tab = "phr"; renderRecorder(); }, 60);
}
function flowLayout() {
  if (homeLevel() !== "beginner" || !flowOn() || !S.B || typeof applyLayout !== "function") return;
  const keep = UIP.layout ? { ...UIP.layout } : null;
  const k = FLOW_STEPS[FLOW.step][0];
  applyLayout({ ...(keep || {}), side: k === "sound", dock: k === "sound", tab: k === "sound" ? "fx" : undefined }, { silent: true });
  UIP.layout = keep;
  FLOW.laid = true;
}
function flowGo(i) {
  FLOW.step = Math.max(0, Math.min(FLOW_STEPS.length - 1, i));
  flowRender();
  flowLayout();
}
function flowRender() {
  let bar = $("#flow-bar");
  const proj = $("#view-project");
  if (!proj) return;
  if (!flowOn() || !S.B) {
    if (bar) bar.hidden = true;
    return;
  }
  if (!bar) {
    bar = document.createElement("div");
    bar.id = "flow-bar";
    bar.className = "flow-bar";
    bar.setAttribute("role", "navigation");
    bar.setAttribute("aria-label", tr("Сценарій пісні"));
    const top = proj.querySelector(".ed-top");
    (top || proj.firstElementChild).after(bar);
  }
  bar.hidden = false;
  const cur = FLOW.step, done = flowAuto();
  const acts = flowActions(FLOW_STEPS[cur][0]);
  bar.innerHTML = `<ol class="flow-steps">${FLOW_STEPS.map(([k, l], i) => `<li><button class="flow-st ${i === cur ? "on" : ""} ${i < done && i !== cur ? "done" : ""}" data-fi="${i}" aria-current="${i === cur ? "step" : "false"}"><i>${i < done && i !== cur ? "✓" : i + 1}</i>${escapeHtml(tr(l))}</button></li>`).join("")}</ol>
    <div class="flow-now"><span class="muted small">${escapeHtml(tr(FLOW_STEPS[cur][2]))}</span>${acts.map(([l, , p], i) => `<button class="btn sm ${p ? "primary" : "ghost"}" data-fa="${i}">${escapeHtml(tr(l))}</button>`).join("")}</div>
    <button class="flow-x" data-fx title="${escapeHtml(tr("Сховати сценарій (Вигляд → Сценарій пісні)"))}" aria-label="${escapeHtml(tr("Сховати сценарій"))}">&times;</button>`;
  $$("[data-fi]", bar).forEach((b) => b.onclick = () => flowGo(+b.dataset.fi));
  $$("[data-fa]", bar).forEach((b) => b.onclick = () => acts[+b.dataset.fa][1]());
  $("[data-fx]", bar).onclick = () => { UIP.flow = false; saveUI(); flowRender(); toast(tr("Сценарій пісні сховано. Повернути: «Вигляд» → «Сценарій пісні».")); };
}
function flowStart() {
  UIP.flow = true;
  saveUI();
  FLOW.step = 0;
  if (S.B) flowRender();
  else toast(tr("Крок 1 — музика. Опишіть її або виберіть жанр і натисніть «Створити»."));
}
async function postCompare(el, last) {
  const at = S.playBeat || 0, was = S.playing;
  stopPlay();
  await openProject(S.pid === last.pid ? last.prev : last.pid);
  seek(at);
  if (was) play();
  document.body.appendChild(el);
}
async function checkOriginal() {
  const list = [];
  for (const t of tracksAll()) {
    const g = (S.mix.gens || []).find((x) => x.id === t.id), role = g && g.arr && g.arr.role;
    if (mt(t.id).mute || /drums|perc|fx|pad|bass/.test(role || "") || t.kind === "drums" || t.kind === "bass") continue;
    const top = {};
    for (const n of typeof arranged === "function" ? arranged(t) : t.notes || []) if (top[n[0]] == null || n[2] > top[n[0]]) top[n[0]] = n[2];
    const line = Object.entries(top).map(([a, p]) => [+a, p]);
    if (line.length > 8) list.push([t, line]);
  }
  if (!list.length) return toast(tr("У проєкті немає мелодій, які можна перевірити."), true);
  const r = await api.post("/api/arrange/originality", { lines: list.map((x) => x[1]) });
  if (r.error) return toast(r.error, true);
  const bad = list.filter((_, i) => r.matches[i] > 0).map((x) => tr(x[0].name));
  if (bad.length) toast(`${tr("Є фрагменти, схожі на відомі мелодії")}: ${bad.join(", ")}. ${tr("Змініть кілька нот або створіть інший варіант цієї партії.")}`, true);
  else toast(`${tr(r.shared ? "Збігів не знайдено ні серед відомих мелодій, ні у спільній базі. Відомих мелодій" : "Збігів не знайдено. Порівняно з відомими мелодіями")}: ${r.songs}. ${tr("Це допоміжна перевірка, вона не охоплює всіх пісень світу.")}`);
}
function producerSaid() {
  const m = (S.mix && S.mix.arr && S.mix.arr.meta) || {};
  return m.producer && m.producer.before ? m.producer : null;
}
function producerShow() {
  const p = producerSaid();
  if (!p) return;
  const line = (x) => [`${tr("Приємність")} ${x.joy.toFixed(1)}`, `${tr("Чистота")} ${x.clean.toFixed(1)}`, x.like != null ? `${tr("Схожість на жанр")} ${Math.round(x.like * 100)}%` : ""].filter(Boolean).join(" · ");
  sgModal("sg-producer", tr("Автопродюсер"), `<p>${tr("Програма прослухала композицію, склала вказівки й сама їх виконала. Після кожної вказівки вона слухала результат і лишала зміну, лише якщо ставало краще.")}</p>
    <p><b>${tr("Спочатку")}:</b> ${escapeHtml(line(p.before))}</p>
    ${p.steps.length ? `<ol>${p.steps.map((x) => { const [a, b] = x.what.split(": "); return `<li>${escapeHtml(tr(x.why))} → <b>${escapeHtml(tr(a))}${b ? `: ${escapeHtml(tr(b))}` : ""}</b></li>`; }).join("")}</ol><p><b>${tr("Стало")}:</b> ${escapeHtml(line(p.after))}</p>` : `<p>${tr("Жодна перевірена зміна не покращила звучання, тому композиція лишилася як є.")}</p>`}`);
}
function postCreateBar() {
  let el = $("#pc-bar");
  if (el) el.remove();
  const last = HMJ.last;
  if (!last || last.pid !== S.pid) return;
  el = document.createElement("div");
  el.id = "pc-bar";
  el.className = "pc-bar";
  el.innerHTML = `<b>${escapeHtml(tr("Готово"))}: <span data-notr>${escapeHtml(last.title || "")}</span></b>
    <button class="btn sm primary" data-pc="play">▶ ${escapeHtml(tr("Слухати"))}</button>
    <button class="btn sm ghost" data-pc="alt" data-hint="${escapeHtml(tr("Ще одна композиція з тими самими налаштуваннями. Ця лишиться в проєктах"))}">${escapeHtml(tr("Інший варіант"))}</button>
    ${last.info && last.info.live ? "" : `<button class="btn sm" data-pc="living" data-hint="${escapeHtml(tr("Зіграти цей проєкт наживо й зберегти готовим файлом для платформ. У проєкті лишаються тільки ноти"))}">✨ ${escapeHtml(tr("Записати наживо"))}</button>`}
    ${producerSaid() ? `<button class="btn sm ghost" data-pc="prod" data-hint="${escapeHtml(tr("Що автопродюсер почув і які вказівки виконав"))}">🎧 ${escapeHtml(tr("Автопродюсер"))}</button>` : ""}
    ${typeof livingTracks === "function" && livingTracks().length ? `<button class="btn sm ghost" data-pc="lvsw" data-hint="${escapeHtml(tr("Перемкнути між нотами проєкту й живим звучанням, не зупиняючи музику"))}">${escapeHtml(tr(livingIsOn() ? "Ноти" : "Живе"))} ⇄</button>` : ""}
    <button class="btn sm ghost" data-pc="sing" data-hint="${escapeHtml(tr("Вставте текст, а програма заспіває його під цю музику окремою доріжкою"))}">${escapeHtml(tr("Заспівати мій текст"))}</button>
    <button class="btn sm ghost" data-pc="voice">${escapeHtml(tr("Записати голос"))}</button>
    ${typeof tasteRate === "function" ? `<button class="btn sm ghost" data-pc="up" aria-label="${escapeHtml(tr("Подобається"))}" data-hint="${escapeHtml(tr("Подобається: наступні композиції трохи частіше будуть схожими"))}">👍</button><button class="btn sm ghost" data-pc="down" aria-label="${escapeHtml(tr("Не подобається"))}" data-hint="${escapeHtml(tr("Не подобається: схожі варіанти траплятимуться рідше"))}">👎</button>` : ""}
    <button class="btn sm ghost" data-pc="more">${escapeHtml(tr("Ще"))} ▾</button>
    <button class="pc-x" data-pc="edit" aria-label="${escapeHtml(tr("Закрити й редагувати"))}" data-hint="${escapeHtml(tr("Закрити й редагувати"))}">&times;</button>`;
  document.body.appendChild(el);
  el.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-pc]");
    if (!b) return;
    const k = b.dataset.pc;
    if (k === "play") { if (S.playing) stopPlay(); else { seek(0); play(); } b.textContent = S.playing ? "■ " + tr("Стоп") : "▶ " + tr("Слухати"); return; }
    if (k === "alt") { el.remove(); return homeRunArrange(last.req); }
    if (k === "up" || k === "down") {
      $$("[data-pc='up'],[data-pc='down']", el).forEach((x) => x.remove());
      return tasteRate(last.pid, k === "up" ? 1 : -1);
    }
    if (k === "more") {
      const items = [];
      if (last.prev) items.push([tr(S.pid === last.pid ? "Порівняти з попереднім" : "Повернутися до нового"), () => postCompare(el, last)]);
      if (typeof coaImproveMelody === "function" && typeof coaLeadAndChorus === "function" && coaLeadAndChorus()) items.push([tr("Нова мелодія приспіву"), () => coaImproveMelody(b)]);
      items.push([tr("Переписати партії…"), () => { const x = MENUS["Інструменти"]().find((i) => i && menuName(i) === "Переписати партії"); if (x) x[1](); }]);
      items.push([tr("Перевірити на збіги з відомими мелодіями"), () => checkOriginal().catch((x) => toast(x.message, true))]);
      items.push([tr("Прослухати й покращити…"), () => openDoctor()]);
      items.push([tr("Експортувати"), () => $("#export-btn").click()]);
      if (typeof proStats === "function" && proStats()) items.push(null, [proStats(), () => {}]);
      return menu(e, items);
    }
    if (k === "prod") return producerShow();
    if (k === "lvsw") { livingSwitch(!livingIsOn()); b.textContent = `${tr(livingIsOn() ? "Ноти" : "Живе")} ⇄`; return; }
    if (k === "living") { el.remove(); return openLiving(); }
    if (k === "sing") { el.remove(); return openSing(); }
    if (k === "voice") { el.remove(); FLOW.step = 1; flowRender(); return flowRecord(); }
    if (k === "edit") el.remove();
  });
}
(function flowInit() {
  const _open = openProject;
  openProject = async function() {
    const r = await _open.apply(this, arguments);
    const pc = $("#pc-bar");
    if (pc && (!HMJ.last || (S.pid !== HMJ.last.pid && S.pid !== HMJ.last.prev))) pc.remove();
    FLOW.step = flowAuto();
    flowRender();
    flowLayout();
    return r;
  };
  const _show = show;
  show = function(v) {
    const r = _show.apply(this, arguments);
    if (v !== "project") { const pc = $("#pc-bar"); if (pc) pc.remove(); }
    return r;
  };
  const _apply = applyLevel;
  applyLevel = function() {
    _apply.apply(this, arguments);
    if (typeof S !== "undefined" && S && S.B) {
      flowRender();
      if (homeLevel() === "beginner" && flowOn()) flowLayout();
      else if (FLOW.laid && UIP.layout && typeof applyLayout === "function") {
        FLOW.laid = false;
        applyLayout(UIP.layout, { silent: true });
      }
    }
  };
  const _view = MENUS["Вигляд"];
  MENUS["Вигляд"] = () => _view().concat([[(flowOn() ? "✓ " : "") + tr("Сценарій пісні"), () => { UIP.flow = !flowOn(); saveUI(); flowRender(); }]]);
})();
