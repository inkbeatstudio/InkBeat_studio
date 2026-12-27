"use strict";
const PREP = { on: false, kind: "", stage: 0, folded: false, play: false, t0: 0, eta: 0, timer: 0, pct: 0, seen: "" };
const PREP_STAGES = [
  ["compose", "Складаю композицію", 28],
  ["sounds", "Завантажую інструменти", 12],
  ["level", "Вирівнюю гучність партій", 22],
  ["polish", "Аналізую й покращую звучання", 30],
  ["ready", "Готую до прослуховування", 8],
];
function prepEl() {
  let el = document.getElementById("prep");
  if (!el) {
    el = document.createElement("div");
    el.id = "prep";
    el.className = "prep";
    el.hidden = true;
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-labelledby", "prep-t");
    el.innerHTML = `<div class="prep-card" tabindex="-1">
      <div class="prep-eq" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></div>
      <h2 id="prep-t"></h2><p class="prep-name" id="prep-n" data-notr></p>
      <div class="prep-row"><b id="prep-p" data-notr>0%</b><span id="prep-e" class="muted small"></span></div>
      <div class="hm-bar"><i id="prep-b"></i></div>
      <p class="prep-now" id="prep-s" aria-live="polite"></p>
      <ol class="prep-list" id="prep-l"></ol>
      <div class="prep-act"><button class="btn ghost sm" id="prep-fold">${escapeHtml(tr("Згорнути"))}</button><button class="btn ghost sm" id="prep-stop">${escapeHtml(tr("Скасувати"))}</button><button class="btn ghost sm" id="prep-now-open" hidden>${escapeHtml(tr("Не чекати й відкрити"))}</button></div></div>`;
    document.body.appendChild(el);
    $("#prep-fold", el).onclick = () => { PREP.folded = true; el.hidden = true; document.body.classList.remove("prep-on"); };
    $("#prep-stop", el).onclick = () => { if (PREP.stop) PREP.stop(); };
    $("#prep-now-open", el).onclick = () => prepClose(true);
  }
  return el;
}
addEventListener("keydown", (e) => {
  if (!PREP.on || PREP.folded) return;
  const el = document.getElementById("prep");
  if (e.key === "F11" || (el && el.contains(e.target) && ["Enter", " ", "Tab"].includes(e.key))) { e.stopPropagation(); return; }
  e.preventDefault();
  e.stopImmediatePropagation();
}, true);
function prepOpen(o = {}) {
  const el = prepEl();
  PREP.on = true;
  PREP.kind = o.kind || "create";
  PREP.folded = false;
  PREP.play = false;
  PREP.pct = 0;
  PREP.stage = 0;
  PREP.t0 = performance.now();
  PREP.eta = o.eta || 0;
  PREP.stop = o.stop || null;
  PREP.list = o.stages || PREP_STAGES;
  $("#prep-t", el).textContent = tr(o.title || "Готую вашу пісню");
  $("#prep-n", el).textContent = o.name || "";
  $("#prep-s", el).textContent = "";
  $("#prep-now-open", el).hidden = true;
  $("#prep-l", el).hidden = PREP.list.length < 2;
  $("#prep-l", el).innerHTML = PREP.list.map(([, l]) => `<li><i></i><span>${escapeHtml(tr(l))}</span></li>`).join("");
  prepStep(PREP.list[0][0], 0);
  const show = () => {
    if (!PREP.on || PREP.folded) return;
    el.hidden = false;
    document.body.classList.add("prep-on");
    $(".prep-card", el).focus({ preventScroll: true });
  };
  clearTimeout(PREP.late);
  if (o.delay) PREP.late = setTimeout(show, o.delay);
  else show();
  clearInterval(PREP.timer);
  PREP.timer = setInterval(prepClock, 1000);
  prepClock();
}
function prepName(name) {
  if (PREP.on) $("#prep-n", prepEl()).textContent = name || "";
}
function prepClock() {
  const el = prepEl(), sec = (performance.now() - PREP.t0) / 1000, left = PREP.eta - sec;
  $("#prep-e", el).textContent = PREP.eta && left > 3 ? `${tr("Лишилося приблизно")} ${left < 90 ? Math.ceil(left / 5) * 5 + " " + tr("с") : Math.round(left / 60) + " " + tr("хв")}` : sec > 4 ? `${tr("Минуло")} ${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")}` : "";
  const stage = PREP.list[PREP.stage][0];
  if (stage !== "compose" && performance.now() - (PREP.moved || PREP.t0) > 25000) $("#prep-now-open", el).hidden = false;
}
function prepStep(id, f = 0, text = "") {
  if (!PREP.on) return;
  const i = PREP.list.findIndex((x) => x[0] === id);
  if (i < 0 || i < PREP.stage) return;
  const el = prepEl(), all = PREP.list.reduce((a, x) => a + x[2], 0), before = PREP.list.slice(0, i).reduce((a, x) => a + x[2], 0);
  PREP.stage = i;
  const pct = Math.min(100, Math.max(PREP.pct, 100 * (before + PREP.list[i][2] * Math.max(0, Math.min(1, f))) / all));
  const mark = `${id}|${Math.round(pct)}|${text}`;
  if (mark !== PREP.seen) { PREP.seen = mark; PREP.moved = performance.now(); $("#prep-now-open", el).hidden = true; }
  PREP.pct = pct;
  $("#prep-p", el).textContent = Math.floor(pct) + "%";
  $("#prep-b", el).style.width = Math.max(2, pct) + "%";
  $("#prep-s", el).textContent = text ? tr(text) : "";
  [...$("#prep-l", el).children].forEach((li, k) => { li.className = k < i ? "done" : k === i ? "now" : ""; if (k === i) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current"); });
  const compose = id === "compose";
  $("#prep-fold", el).hidden = !compose;
  $("#prep-stop", el).hidden = !(compose && PREP.stop);
}
function prepClose(early) {
  if (!PREP.on) return;
  PREP.on = false;
  clearInterval(PREP.timer);
  clearTimeout(PREP.late);
  prepEl().hidden = true;
  document.body.classList.remove("prep-on");
  if (early) return;
  if (PREP.play) { PREP.play = false; play(); }
}
async function prepSounds(pid) {
  if (PREP.on || (typeof BG !== "undefined" && BG.mode) || !S.B || !S.mix) return;
  if (!tracksAll().some((t) => { const m = mt(t.id); return m && m.inst && ["multi", "sampler", "drums"].includes(m.inst.type); })) return;
  prepOpen({ kind: "open", title: "Відкриваю проєкт", name: S.B.project.title || "", delay: 500, stages: [["sounds", "Завантажую інструменти", 100]] });
  const mine = PREP.t0, live = () => PREP.on && PREP.t0 === mine;
  try {
    await loadInstrumentBuffers(null, (a, b) => { if (live() && S.pid === pid) prepStep("sounds", b ? a / b : 1, "Завантажую звуки інструментів…"); });
  } catch (e) {
    console.warn(e);
  }
  if (live()) prepClose();
}
