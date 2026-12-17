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
      a.push(["Створити інструментал", () => { show("home"); const g = $("#hm-genre"); if (g) g.focus(); }, true]);
      a.push(["Пісня з мого тексту", () => openSongBuilder(), false]);
      a.push(["Відкрити проєкт", () => show("projects"), false]);
    } else {
      if (HMJ.last && HMJ.last.pid === S.pid) a.push(["Інший варіант", () => homeRunArrange(HMJ.last.req), false]);
      a.push(["Послухати", () => { if (!S.playing) { seek(0); play(); } }, false]);
      a.push(["Далі: голос →", () => flowGo(1), true]);
    }
  } else if (k === "voice") {
    a.push(["Записати по фразах", () => flowRecord(), true]);
    a.push(["Пропустити (без голосу)", () => flowGo(2), false]);
  } else if (k === "sound") {
    if (flowHasVoice()) a.push(["Звести вокал", () => vocalAutoMix(), true]);
    a.push(["Вирівняти баланс", () => openMixAssistant(), !flowHasVoice()]);
    a.push(["Майстеринг", () => openMastering(), false]);
    a.push(["Далі: експорт →", () => flowGo(3), false]);
  } else if (k === "export") {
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
  else toast(tr("Крок 1 — музика. Виберіть жанр і настрій та натисніть «Створити» або «Здивуй мене»."));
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
    ${last.prev ? `<button class="btn sm ghost" data-pc="ab" data-hint="${escapeHtml(tr("Перемкнутися на попередній варіант і послухати з того самого місця"))}">${escapeHtml(tr("Порівняти з попереднім"))}</button>` : ""}
    ${typeof coaImproveMelody === "function" && typeof coaLeadAndChorus === "function" && coaLeadAndChorus() ? `<button class="btn sm ghost" data-pc="melody" data-hint="${escapeHtml(tr("Нейромережа-співавтор напише іншу мелодію приспіву з урахуванням акордів і басу. Ctrl+Z повертає попередню"))}">${escapeHtml(tr("Нова мелодія приспіву"))}</button>` : ""}
    <button class="btn sm ghost" data-pc="voice">${escapeHtml(tr("Записати голос"))} →</button>
    <button class="btn sm ghost" data-pc="edit">${escapeHtml(tr("Редагувати"))}</button>${typeof proStats === "function" && proStats() ? `<span class="pc-stats small muted" data-notr>${escapeHtml(proStats())}</span>` : ""}`;
  document.body.appendChild(el);
  el.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-pc]");
    if (!b) return;
    const k = b.dataset.pc;
    if (k === "play") { if (S.playing) stopPlay(); else { seek(0); play(); } b.textContent = S.playing ? "■ " + tr("Стоп") : "▶ " + tr("Слухати"); return; }
    if (k === "alt") { el.remove(); return homeRunArrange(last.req); }
    if (k === "ab") {
      const at = S.playBeat || 0, was = S.playing;
      const target = S.pid === last.pid ? last.prev : last.pid;
      stopPlay();
      await openProject(target);
      seek(at);
      if (was) play();
      b.textContent = tr(S.pid === last.pid ? "Порівняти з попереднім" : "Повернутися до нового");
      document.body.appendChild(el);
      return;
    }
    if (k === "melody") return coaImproveMelody(b);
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
