"use strict";
const ARG = { roles: [["drums", "Барабани"], ["perc", "Перкусія"], ["bass", "Бас"], ["chords", "Акорди"], ["pad", "Пад"], ["arp", "Арпеджіо"], ["lead", "Мелодія"], ["counter", "Контрмелодія"], ["fx", "Переходи"]],
  target: { drums: 0, bass: -1.5, chords: -7, pad: -11, lead: -4, arp: -10, counter: -10, perc: -11, fx: -12 } };

function arrHydrate(mix) {
  if (!mix || typeof Plugins === "undefined") return false;
  let changed = false;
  const fill = (list) => {
    for (const fx of list || []) {
      if (fx && fx.params == null && Plugins.FX[fx.type]) {
        fx.params = Plugins.newFx(fx.type, fx.preset).params;
        if (fx.source && "source" in fx.params) fx.params.source = fx.source;
        changed = true;
      }
    }
  };
  for (const id in mix.tracks || {}) {
    const m = mix.tracks[id];
    fill(m.fx);
    if (m.inst && m.inst.type === "synth" && !m.inst.params) {
      m.inst.params = Plugins.presetByName(m.inst.preset) || Plugins.presetByName("Плак");
      if (!Plugins.presetByName(m.inst.preset)) m.inst.preset = "Плак";
      changed = true;
    }
  }
  for (const b of mix.buses || []) fill(b.fx);
  if (mix.master) fill(mix.master.fx);
  return changed;
}

function arrPanelHtml(st) {
  const a = st.arr || {};
  const off = new Set(a.exclude || []);
  return `<div id="sga-panel" class="sga" hidden>
    <p class="muted small">InkBeat складе повноцінний редагований проєкт: форму пісні, гармонію, MIDI-ноти кожної партії, інструменти (записані фортепіано, струнні, гітари й ударні з вбудованої бібліотеки та синтезатори), ефекти, шини ревербератора й дилея та автоматизацію. Усе можна правити нота за нотою. Працює без інтернету й без додаткових модулів.</p>
    <div class="sga-row">
      <label data-hint="Кількість долей у такті. 3/4 — вальс і багато кінематографічної музики, 4/4 — більшість сучасних пісень">Розмір <select id="sga-meter">${[2, 3, 4, 5, 6, 7].map((n) => `<option value="${n}" ${(a.meter || 4) === n ? "selected" : ""}>${n}/4</option>`).join("")}</select></label>
      <label data-hint="Наскільки щільно й гучно звучать кульмінації. Ліворуч — спокійніше, праворуч — потужніше">Енергія <input type="range" id="sga-energy" min="0.2" max="1" step="0.05" value="${a.energy ?? 0.75}"></label>
      <label data-hint="Скільки партій і деталей: контрмелодії, арпеджіо, збивки, варіації">Насиченість <input type="range" id="sga-complex" min="0" max="1" step="0.05" value="${a.complexity ?? 0.55}"></label>
      <label data-hint="Природні мікровідхилення часу й сили удару, як у живого музиканта. 0 — ідеально рівно">Живість <input type="range" id="sga-human" min="0" max="1" step="0.05" value="${a.humanize ?? 0.5}"></label>
      <label data-hint="Створити кілька різних варіантів одразу — кожен окремим проєктом">Варіантів <select id="sga-var">${[1, 2, 3].map((n) => `<option value="${n}" ${(a.variants || 1) === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
    </div>
    <div class="sg-chips sga-roles"><span class="muted small">Партії</span>${ARG.roles.map(([k, n]) => `<button class="chip ${off.has(k) ? "" : "on"}" data-arole="${k}" data-hint="${escapeHtml(tr("Натисніть, щоб увімкнути або вимкнути цю партію"))}">${escapeHtml(n)}</button>`).join("")}</div>
    <div class="sga-actions"><button class="btn ghost sm" id="sga-plan" data-hint="Показати форму, акорди й інструменти до створення проєкту">Переглянути план</button><span class="muted small" id="sga-planinfo"></span></div>
    <div id="sga-preview" class="sga-preview" hidden></div>
  </div>`;
}

function arrRequest(st, m) {
  const a = st.arr || (st.arr = {});
  Object.assign(a, { meter: +$("#sga-meter", m).value, energy: +$("#sga-energy", m).value, complexity: +$("#sga-complex", m).value, humanize: +$("#sga-human", m).value,
    variants: +$("#sga-var", m).value, exclude: ARG.roles.map(([k]) => k).filter((k) => !$(`[data-arole="${k}"]`, m).classList.contains("on")) });
  const preset = st.preset != null && typeof SG_PRESETS !== "undefined" ? SG_PRESETS[st.preset].n : null;
  const seedV = $("#sgg-seed", m).value;
  return { prompt: $("#sgg-prompt", m).value.trim(), preset, title: $("#sgg-title", m).value.trim(), bpm: +$("#sgg-bpm", m).value || null, key: $("#sgg-key", m).value || null,
    seconds: +$("#sgg-dur", m).value, meter: [a.meter, 4], energy: a.energy, complexity: a.complexity, humanize: a.humanize, variants: a.variants, exclude: a.exclude,
    seed: seedV === "" ? null : +seedV };
}

function arrBind(st, m) {
  $$("[data-arole]", m).forEach((b) => b.onclick = () => { b.classList.toggle("on"); $("#sga-preview", m).hidden = true; });
  $("#sga-plan", m).onclick = () => arrPreview(st, m);
}

async function arrPreview(st, m) {
  const req = arrRequest(st, m), box = $("#sga-preview", m), info = $("#sga-planinfo", m);
  info.textContent = tr("Складаю план…");
  const r = await api.post("/api/arrange/plan", req).catch((e) => ({ error: e.message }));
  info.textContent = "";
  if (r.error) return toast(r.error, true);
  const total = r.sections.reduce((s, x) => s + x.bars, 0) || 1;
  const mm = Math.floor(r.seconds / 60), ss = String(Math.round(r.seconds % 60)).padStart(2, "0");
  box.innerHTML = `<div class="sga-meta"><b>${escapeHtml(tr(r.genre_name))}</b> · ${r.bpm} BPM · ${escapeHtml(r.key)} · ${r.meter.numerator}/4 · ${mm}:${ss} · ${tr("варіант")} №${r.seed}</div>
    <div class="sga-tl">${r.sections.map((s) => `<div class="sga-sec" style="flex:${s.bars};background:${s.color}" title="${escapeHtml(`${tr(s.name)}: ${s.bars} ${tr("тактів")} · ${s.roles.map((x) => tr((ARG.roles.find((y) => y[0] === x) || [x, x])[1])).join(", ")}`)}"><span>${escapeHtml(tr(s.name))}</span><i>${s.bars}</i><u style="height:${Math.round(s.energy * 100)}%"></u></div>`).join("")}</div>
    <div class="muted small">${tr("Акорди")}: ${r.chords.map(escapeHtml).join(" · ")}${r.chords.length >= 16 ? " …" : ""}</div>
    <div class="sga-insts">${r.roles.map((x) => `<span><b>${escapeHtml(tr(x.name))}</b> ${escapeHtml(tr(x.inst || ""))}</span>`).join("")}</div>
    <div class="muted small">${tr("Щоб отримати ту саму форму й акорди, впишіть цей номер у поле «Варіант».")}</div>`;
  box.hidden = false;
  st.arrSeed = r.seed;
}

async function arrGo(st, m) {
  const req = arrRequest(st, m);
  if (!req.prompt && req.preset == null) return toast("Опишіть стиль або виберіть готовий стиль.", true);
  if (st.arrSeed && req.seed == null && !$("#sga-preview", m).hidden) req.seed = st.arrSeed;
  const res = $("#sgg-res", m);
  res.hidden = true;
  const upd = sgBusy(m, "Створюю редагований проєкт…");
  upd(0, "Створюю редагований проєкт…");
  try {
    const r = await api.post("/api/arrange/generate", req);
    if (r.error) throw new Error(r.error);
    let j;
    for (;;) {
      await new Promise((x) => setTimeout(x, 400));
      j = await api.get(`/api/process/${r.job}`);
      upd(j.progress || 0, j.stage || "Створюю редагований проєкт…");
      if (j.status === "done") break;
      if (j.status === "error") throw new Error(j.error || tr("Не вдалося."));
    }
    sgBusy(m, null);
    const list = j.result.projects;
    const warn = list.flatMap((p) => p.fallbacks || []);
    res.innerHTML = `<b>${tr("Готово")}: ${list.length === 1 ? tr("проєкт створено") : `${list.length} ${tr("проєкти")}`}</b>
      ${list.map((p, i) => `<div class="sga-res-row"><span>${escapeHtml(p.title)} <span class="muted small">${escapeHtml(tr(p.genre))} · ${p.bpm} BPM · ${escapeHtml(p.key)} · №${p.seed}</span></span><button class="btn ${i === 0 ? "primary" : "ghost"} sm" data-open="${escapeHtml(p.pid)}">${tr("Відкрити")}</button></div>`).join("")}
      ${warn.length ? `<details class="muted small"><summary>${tr("Що замінено")} (${warn.length})</summary>${[...new Set(warn)].map((w) => `<div>${escapeHtml(tr(w))}</div>`).join("")}</details>` : ""}`;
    res.hidden = false;
    $$("[data-open]", res).forEach((b) => b.onclick = () => arrOpen(b.dataset.open, m));
    if (list.length === 1) arrOpen(list[0].pid, m);
  } catch (e) {
    sgBusy(m, null);
    toast(e.message, true);
  }
}

async function arrOpen(pid, m) {
  if (m) m.hidden = true;
  await openProject(pid);
  setTimeout(() => arrAutoGain().catch((e) => console.warn(e)), 300);
}

async function arrAutoGain(force) {
  if (!S.mix || !S.mix.arr || (S.mix.arr.balanced && !force)) return;
  if (arrHydrate(S.mix)) saveMix();
  const gens = (S.mix.gens || []).filter((g) => g.arr);
  if (!gens.length) return;
  const secs = (S.B.sections || []).slice();
  const hot = secs.slice().sort((a, b) => (b.energy || 0) - (a.energy || 0))[0];
  const from = hot ? hot.start : 0, to = Math.min(hot ? hot.end : 16, from + 8 * S.B.timing.bpb);
  const t0 = toast(tr("Вирівнюю гучність партій за вимірюванням…"));
  const meas = {};
  for (const g of gens) {
    const buf = await renderMixQuick([], from, to, (t) => t.id === g.id);
    const l = lufsOf(buf);
    if (l > -69) meas[g.id] = l;
  }
  const ref = gens.find((g) => g.arr.role === "drums" && meas[g.id] != null) || gens.find((g) => meas[g.id] != null);
  if (!ref) return;
  const base = meas[ref.id] - (ARG.target[ref.arr.role] || 0);
  for (const g of gens) {
    if (meas[g.id] == null) continue;
    const m = mt(g.id), want = base + (ARG.target[g.arr.role] ?? -8);
    m.vol = Math.max(-30, Math.min(6, +(m.vol + (want - meas[g.id])).toFixed(1)));
  }
  const all = await renderMixQuick([], from, to);
  const L = lufsOf(all);
  if (L > -69) S.mix.master.vol = Math.max(-18, Math.min(6, +((S.mix.master.vol || 0) + (-13 - L)).toFixed(1)));
  S.mix.arr.balanced = true;
  saveMix();
  applyGains();
  if (typeof renderHeads === "function") renderHeads();
  toast(tr("Гучність партій вирівняно: кожну партію виміряно окремо й зведено за жанровим балансом."));
}

function arrSections() {
  const meta = S.mix && S.mix.arr && S.mix.arr.meta;
  return meta ? meta.sections : [];
}

function openArrRegen(opts = {}) {
  if (!S.mix || !S.mix.arr) return toast("Цей проєкт створено не генератором партій. Скористайтеся «Додати партії».", true);
  const gens = (S.mix.gens || []).filter((g) => g.arr);
  const secs = arrSections();
  const pre = opts.tid ? [opts.tid] : gens.filter((g) => !g.arr.locked).map((g) => g.id);
  const m = sgModal("arr-regen", tr("Перегенерувати партії"), `
    <p class="muted small">${tr("Нові ноти будуються на тих самих акордах, формі й темпі. Інструменти, ефекти, гучність і ваші інші партії не змінюються. Будь-яку зміну можна скасувати Ctrl+Z.")}</p>
    <label>${tr("Де")} <select id="arr-scope"><option value="">${tr("Уся пісня")}</option>${secs.map((s) => `<option value="${s.id}" ${opts.sec === s.id ? "selected" : ""}>${escapeHtml(tr(s.name_ua))} (${tr("такт")} ${s.start_bar + 1}–${s.start_bar + s.bars})</option>`).join("")}</select></label>
    <div class="sg-chips arr-parts">${gens.map((g) => `<button class="chip ${pre.includes(g.id) ? "on" : ""}" data-g="${g.id}" ${g.arr.locked ? "disabled" : ""} data-hint="${escapeHtml(g.arr.locked ? tr("Партію заблоковано — розблокуйте її в меню доріжки") : tr("Перегенерувати цю партію"))}">${g.arr.locked ? "🔒 " : ""}${escapeHtml(tr(g.name))}</button>`).join("")}</div>
    <label data-hint="${escapeHtml(tr("Більше деталей, варіацій і контрмелодій або простіші партії"))}">${tr("Насиченість")} <input type="range" id="arr-cx" min="0" max="1" step="0.05" value="${S.mix.arr.meta.complexity ?? 0.55}"></label>
    <div class="row-end"><button class="btn primary" id="arr-go">${tr("Перегенерувати")}</button></div>`, "arr-card");
  $$("[data-g]", m).forEach((b) => b.onclick = () => b.classList.toggle("on"));
  $("#arr-go", m).onclick = async () => {
    const ids = $$("[data-g].on", m).map((b) => b.dataset.g);
    if (!ids.length) return toast("Виберіть хоча б одну партію.", true);
    const sec = $("#arr-scope", m).value || null;
    const roles = ids.map((id) => gens.find((g) => g.id === id).arr.role);
    const r = await api.post(`/api/project/${S.pid}/arrange/regen`, { roles, sections: sec ? [sec] : null, seed: Math.floor(Math.random() * 2e9) + 1, complexity: +$("#arr-cx", m).value }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(r.error, true);
    arrApply(r, ids, gens);
    m.hidden = true;
  };
}

function arrApply(r, ids, gens) {
  pushUndo("перегенерація партій");
  const pad = S.B.timing.pad / S.B.timing.period;
  const inR = (b) => r.ranges.some(([a, z]) => b >= a + pad - 1e-6 && b < z + pad - 1e-6);
  let n = 0;
  for (const p of r.parts) {
    const g = gens.find((x) => x.arr.role === p.role && ids.includes(x.id));
    if (!g || g.arr.locked) continue;
    g.notes = g.notes.filter((x) => !inR(x[0])).concat(p.notes.map((x) => [+(x[0] + pad).toFixed(5), x[1], x[2], x[3]])).sort((a, b) => a[0] - b[0] || a[2] - b[2]);
    g.rev = (g.rev || 0) + 1;
    n++;
  }
  _tracksKey = "";
  afterEdit(true);
  toast(`${tr("Перегенеровано партій")}: ${n}. ${tr("Не сподобалось — Ctrl+Z повертає попередній варіант.")}`);
}

function arrToggleLock(g) {
  pushUndo(g.arr.locked ? "розблокування партії" : "блокування партії");
  g.arr.locked = !g.arr.locked;
  afterEdit();
  toast(g.arr.locked ? tr("Партію заблоковано: перегенерація її не змінить.") : tr("Партію розблоковано."));
}

function arrTrackItems(t) {
  const g = S.mix && (S.mix.gens || []).find((x) => x.id === t.id && x.arr);
  const out = [];
  if (g && S.mix.arr) {
    out.push([tr("Перегенерувати партію…"), () => openArrRegen({ tid: g.id })]);
    out.push([g.arr.locked ? tr("Розблокувати партію") : tr("Заблокувати партію від перегенерації"), () => arrToggleLock(g)]);
  }
  return out;
}

function openArrAdd() {
  const has = new Set((S.mix && S.mix.gens || []).filter((g) => g.arr).map((g) => g.arr.role));
  const opts = typeof SG_PRESETS !== "undefined" ? SG_PRESETS.map((p, i) => `<option value="${escapeHtml(p.n)}">${escapeHtml(tr(p.n))}</option>`).join("") : "";
  const m = sgModal("arr-add", tr("Додати партії"), `
    <p class="muted small">${tr("InkBeat складе нові MIDI-партії за акордами, тактами й секціями цього проєкту — і для створених тут проєктів, і для розібраних пісень. Кожна партія стане окремою доріжкою з інструментом і ефектами.")}</p>
    <label>${tr("Стиль")} <select id="arr-add-st">${opts}</select></label>
    <div class="sg-chips arr-parts">${ARG.roles.map(([k, n]) => `<button class="chip ${["bass", "chords", "drums"].includes(k) && !has.has(k) ? "on" : ""}" data-r="${k}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <div class="row-end"><button class="btn primary" id="arr-add-go">${tr("Додати")}</button></div>`, "arr-card");
  $$("[data-r]", m).forEach((b) => b.onclick = () => b.classList.toggle("on"));
  $("#arr-add-go", m).onclick = async () => {
    const roles = $$("[data-r].on", m).map((b) => b.dataset.r);
    if (!roles.length) return toast("Виберіть, які партії додати.", true);
    const btn = $("#arr-add-go", m);
    btn.disabled = true;
    const r = await api.post(`/api/project/${S.pid}/arrange/add`, { roles, preset: $("#arr-add-st", m).value, seed: Math.floor(Math.random() * 2e9) + 1 }).catch((e) => ({ error: e.message }));
    btn.disabled = false;
    if (r.error) return toast(r.error, true);
    pushUndo("нові партії");
    if (!S.mix.gens) S.mix.gens = [];
    const P = period();
    for (const p of r.parts) {
      const id = uid("gen");
      S.mix.gens.push({ id, name: `${tr(p.name)} · ${tr(r.genre)}`, color: p.color, role: p.role, is_drums: p.is_drums, program: p.program, notes: p.notes, spec: { type: "arr", role: p.role } });
      S.mix.tracks[id] = { vol: p.vol, pan: p.pan, mute: false, solo: false, mode: "midi", fx: p.fx, inst: p.inst, source: null, notes: null,
        clips: [{ id: uid("c"), start: 0, src: -S.B.timing.pad, dur: (arrEnd() + 16) * P, gain: 0, fi: 5e-3, fo: 5e-3, mute: false }] };
      if (p.glide) S.mix.tracks[id].mfx = [{ type: "glide", on: true, time: 0.07 }];
    }
    arrHydrate(S.mix);
    _tracksKey = "";
    m.hidden = true;
    afterEdit(true);
    await loadInstrumentBuffers();
    toast(`${tr("Додано партій")}: ${r.parts.length}.${r.fallbacks && r.fallbacks.length ? " " + r.fallbacks.map(tr).join(" ") : ""}`);
  };
}

(function arrMenus() {
  if (typeof MENUS === "undefined") return;
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Додати партії за акордами…", needProject(() => openArrAdd())], ["Перегенерувати партії…", needProject(() => openArrRegen())]]);
})();
