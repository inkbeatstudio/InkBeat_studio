"use strict";
const COA = { seed: null, last: null };
function coaTracks() {
  return tracksAll().filter((t) => (!t.has_audio || trackNotes(t).length) && t.id !== "_chords");
}
function coaPayload() {
  return coaTracks().map((t) => ({ id: t.id, program: t.program || 0, drums: !!t.is_drums, notes: trackNotes(t).map((n) => [+n[0].toFixed(5), +n[1].toFixed(5), n[2], n[3] || 90]) }));
}
const COA_VOICES = [["", "Авто"], ["flute", "Флейта"], ["violin", "Скрипка"], ["cello", "Віолончель"], ["sax", "Саксофон"], ["piano", "Фортепіано"], ["guitar", "Гітара"], ["vox", "Вокальний синт"], ["synth", "Синтезатор"], ["bells", "Дзвіночки"]];
const COA_WHO = [["", "Програма"], ["best", "Краще з двох"], ["module", "Нотний модуль"]];
function coaVoiceSelect(id, cur) {
  return `<label data-hint="${escapeHtml(tr("Який інструмент веде головну мелодію. «Авто» вибирає за жанром. Змінити інструмент можна й потім, у готовому проєкті"))}">${escapeHtml(tr("Голос мелодії"))}<select id="${id}">${COA_VOICES.map(([k, n]) => `<option value="${k}" ${(cur || "") === k ? "selected" : ""}>${escapeHtml(tr(n))}</option>`).join("")}</select></label>`;
}
function coaWhoSelect(id, cur, song) {
  return `<label data-hint="${escapeHtml(tr("Хто складає мелодію, бас і підголосок. «Програма» — швидко, за вивченим на піснях. «Нотний модуль» — модуль «Співавтор» пише ноти, а програма сама ставить форму, акорди, ударні, інструменти й мікс; це довше на кілька хвилин. «Краще з двох» — порівнює обидва варіанти кожної частини й лишає кращий. «Модуль пісень» — створює чернетку звуком, а програма розбирає її й перекладає в ноти та інструменти"))}">${escapeHtml(tr("Хто складає"))}<select id="${id}">${COA_WHO.concat(song ? [["song", "Модуль пісень (чернетка → ноти)"]] : []).map(([k, n]) => `<option value="${k}" ${(cur || "") === k ? "selected" : ""}>${escapeHtml(tr(n))}</option>`).join("")}</select></label>`;
}
async function coaEnsure() {
  const x = await coaReady();
  if (!x || x.ready) return true;
  const gb = ((x.size || 7.2e8) / 1e9).toFixed(1).replace(".", ",");
  const m = careModalBox("coa-need", tr("Нотний модуль"), `<p>${escapeHtml(tr("Щоб ноти писав модуль, його треба один раз завантажити"))} (≈ ${gb} ${escapeHtml(tr("ГБ"))}). ${escapeHtml(tr("Він безкоштовний і після встановлення працює без інтернету на процесорі."))}</p><div class="small" id="coa-need-st"></div>
    <div class="row-end"><button class="btn primary" id="coa-need-go">${escapeHtml(tr("Встановити"))}</button></div>`);
  const st = $("#coa-need-st", m), go = $("#coa-need-go", m);
  const watch = async () => {
    go.disabled = true;
    for (;;) {
      const y = await coaReady();
      if (y && y.ready) { st.textContent = tr("Готово. Натисніть «Створити» ще раз."); return; }
      if (y && y.error && !y.running) { st.textContent = y.error; go.disabled = false; return; }
      st.textContent = `${tr("Встановлюю модуль «Співавтор»")}: ${Math.round(((y && y.progress) || 0) * 100)}%`;
      if (m.hidden || !m.isConnected) return;
      await new Promise((r) => setTimeout(r, 1500));
    }
  };
  go.onclick = async () => {
    const r = await api.post("/api/modules/extra/coauthor/install", {}).catch((e) => ({ error: e.message }));
    if (r.error) return toast(r.error, true);
    watch();
  };
  if (x.running) watch();
  return false;
}
async function coaReady() {
  const st = await api.get("/api/modules/extra").catch(() => null);
  return st && st.models && st.models.coauthor ? st.models.coauthor : null;
}
async function openCoauthor(opts = {}) {
  const info = await coaReady();
  const bpb = S.B.timing.bpb;
  const tracks = coaTracks();
  if (!tracks.length) return toast(tr("У проєкті немає MIDI-доріжок."), true);
  const pre = new Set(opts.tid ? [opts.tid] : [...(typeof selMulti === "function" ? selMulti() : [])].concat(S.sel ? [S.sel] : []));
  if (!pre.size) pre.add(tracks.find((t) => !t.is_drums)?.id || tracks[0].id);
  const bar0 = Math.max(1, Math.floor((S.playBeat || 0) / bpb) + 1);
  const m = sgModal("coa-modal", tr("Співавтор: дописати ноти"), `
    <p class="muted small">${tr("Співавтор перепише вибрані такти вибраних доріжок, зважаючи на решту пісні: що звучить до, після й одночасно. Ноти поза тактами не змінюються. Усе скасовується Ctrl+Z.")}</p>
    <div class="coa-install" id="coa-inst" hidden></div>
    <b class="small">${tr("Доріжки")}</b>
    <div class="sg-chips coa-tracks">${tracks.map((t) => `<button class="chip ${pre.has(t.id) ? "on" : ""}" data-t="${escapeHtml(t.id)}">${escapeHtml(tr(t.name))}</button>`).join("")}</div>
    <div class="row"><label>${tr("Від такту")}<input type="number" id="coa-a" min="1" step="1" value="${bar0}"></label><label>${tr("До такту (включно)")}<input type="number" id="coa-b" min="1" step="1" value="${bar0 + 3}"></label>
      <label>${tr("Сміливість")}<select id="coa-t"><option value="0.85">${tr("Обережно")}</option><option value="1" selected>${tr("Звичайно")}</option><option value="1.2">${tr("Сміливо")}</option></select></label></div>
    <div class="pb" id="coa-bar" hidden></div>
    <div class="row-end"><span class="muted small">${tr("До 16 тактів за раз. Щоразу виходить новий варіант.")}</span><button class="btn primary" id="coa-go">${tr("Дописати")}</button></div>`, "coa-card");
  $$(".coa-tracks .chip", m).forEach((b) => b.onclick = () => b.classList.toggle("on"));
  const inst = $("#coa-inst", m), go = $("#coa-go", m);
  const drawInst = (x) => {
    if (!x || x.ready) { inst.hidden = true; go.disabled = false; return; }
    inst.hidden = false;
    go.disabled = true;
    const gb = ((x.size || 7.2e8) / 1e9).toFixed(1).replace(".", ",");
    inst.innerHTML = x.running ? `${tr("Встановлюю модуль «Співавтор»")}: ${Math.round((x.progress || 0) * 100)}%`
      : `${x.error ? `<b>${tr("Не вдалося встановити")}:</b> ${escapeHtml(x.error)}<br>` : ""}${tr("Потрібен модуль «Співавтор: дописати ноти»")} (≈ ${gb} ${tr("ГБ")}). ${tr("Він безкоштовний і після встановлення працює без інтернету на процесорі.")} <button class="btn ghost sm" id="coa-get">${tr("Встановити")}</button>`;
    const b = $("#coa-get", inst);
    if (b) b.onclick = async () => {
      const r = await api.post("/api/modules/extra/coauthor/install", {}).catch((e) => ({ error: e.message }));
      if (r.error) return toast(r.error, true);
      poll();
    };
  };
  const poll = async () => {
    for (;;) {
      const x = await coaReady();
      drawInst(x);
      if (!x || x.ready || !x.running || m.hidden) return;
      await new Promise((r) => setTimeout(r, 1500));
    }
  };
  drawInst(info);
  if (info && info.running) poll();
  go.onclick = async () => {
    const targets = $$(".coa-tracks .chip.on", m).map((b) => b.dataset.t);
    const a = Math.max(1, parseInt($("#coa-a", m).value, 10) || 1), b = Math.max(a, parseInt($("#coa-b", m).value, 10) || a);
    if (!targets.length) return toast(tr("Виберіть хоча б одну доріжку."), true);
    if (b - a + 1 > 16) return toast(tr("За один раз можна дописати до 16 тактів."), true);
    const bar = $("#coa-bar", m);
    go.disabled = true;
    try {
      const r = await sgJob(`/api/project/${S.pid}/coauthor`, { tracks: coaPayload(), targets, from_bar: a - 1, to_bar: b, bpb, temperature: +$("#coa-t", m).value, seed: Math.floor(Math.random() * 1e9) },
        (f) => sgBar(bar, f, f < 0.2 ? "Готую співавтора…" : "Пишу ноти…"));
      coaApply(r.tracks || {}, (a - 1) * bpb, b * bpb);
      bar.hidden = true;
      toast(tr("Ноти дописано. Не сподобалось — Ctrl+Z або «Дописати» ще раз."));
    } catch (e) {
      bar.hidden = true;
      toast(e.message, true);
    }
    go.disabled = false;
  };
}
function coaApply(res, from, to) {
  const ids = Object.keys(res);
  if (!ids.length) return;
  pushUndo("співавтор: дописати ноти");
  for (const id of ids) {
    const t = tracksAll().find((x) => x.id === id);
    if (!t) continue;
    const ns = editableNotes(t);
    const keep = ns.filter((n) => !(n[0] >= from - 1e-6 && n[0] < to - 1e-6));
    ns.length = 0;
    for (const n of keep) ns.push(n);
    for (const n of res[id]) ns.push([n[0], n[1], n[2], n[3]]);
    ns.sort((x, y) => x[0] - y[0] || x[2] - y[2]);
  }
  notesChanged();
}
function coaLeadAndChorus() {
  const meta = S.mix && S.mix.arr && S.mix.arr.meta;
  if (!meta || !meta.sections) return null;
  const g = (S.mix.gens || []).find((x) => x.arr && x.arr.role === "lead");
  const t = g && tracksAll().find((x) => x.id === g.id);
  const ch = meta.sections.filter((x) => x.kind === "chorus" || x.kind === "drop");
  if (!t || !ch.length) return null;
  const bars = Math.min(8, ch[0].bars);
  return { t, ch, bars, key: meta.key || {} };
}
async function coaImproveMelody(btn) {
  const L = coaLeadAndChorus();
  if (!L) return toast(tr("У цьому проєкті немає мелодії приспіву."), true);
  const info = await coaReady();
  if (!info || !info.ready) return openCoauthor({ tid: L.t.id });
  const bpb = S.B.timing.bpb, label = btn ? btn.textContent : "";
  if (btn) btn.disabled = true;
  try {
    const r = await sgJob(`/api/project/${S.pid}/coauthor_melody`, { tracks: coaPayload(), lead: L.t.id, from_bar: L.ch[0].start_bar, to_bar: L.ch[0].start_bar + L.bars, bpb,
      tonic: L.key.tonic || 0, mode: L.key.mode || "minor", variants: 2 }, (f) => { if (btn) btn.textContent = `${tr("Пишу мелодію…")} ${Math.round(f * 100)}%`; });
    if (!r.notes || !r.notes.length) throw new Error(tr("Не вдалося скласти мелодію. Спробуйте ще раз."));
    pushUndo("співавтор: нова мелодія приспіву");
    const ns = editableNotes(L.t);
    const spans = L.ch.filter((c) => c.bars >= L.bars).map((c) => [c.start_bar * bpb, (c.start_bar + L.bars) * bpb]);
    const keep = ns.filter((n) => !spans.some(([a, b]) => n[0] >= a - 1e-6 && n[0] < b - 1e-6));
    ns.length = 0;
    for (const n of keep) ns.push(n);
    for (const [a] of spans) for (const n of r.notes) ns.push([a + n[0], n[1], n[2], n[3]]);
    ns.sort((x, y) => x[0] - y[0] || x[2] - y[2]);
    notesChanged();
    toast(tr("Нову мелодію приспіву вставлено в усі приспіви. Ctrl+Z — повернути попередню, натисніть ще раз — інший варіант."));
  } catch (e) {
    toast(e.message, true);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = label; }
  }
}
(function coaMenus() {
  if (typeof MENUS !== "undefined") {
    const tools = MENUS["Інструменти"];
    MENUS["Інструменти"] = () => tools().concat([["Співавтор: дописати ноти…", needProject(() => openCoauthor())], ["Співавтор: нова мелодія приспіву", needProject(() => coaImproveMelody())]]);
  }
  if (typeof sgTrackItems === "function") {
    const base = sgTrackItems;
    sgTrackItems = function (t) {
      const out = base(t);
      if (!t.has_audio || trackNotes(t).length) out.push(["Співавтор: дописати ноти…", () => openCoauthor({ tid: t.id })]);
      return out;
    };
  }
})();
