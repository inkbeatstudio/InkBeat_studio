"use strict";
const SGS = { song: null, lastSong: null };
const SG_STYLES = [
  ["Поп", "pop, catchy, polished production"], ["Рок", "rock, electric guitars, live drums"], ["Хіп-хоп", "hip hop, punchy drums, 808 bass"],
  ["Трап", "trap, 808, rolling hi-hats, dark"], ["Електронна", "electronic, edm, synth leads, four on the floor"], ["Лоу-фай", "lo-fi, chill, warm, vinyl texture"],
  ["Фолк", "folk, acoustic guitar, organic"], ["Балада", "ballad, piano, emotional, slow"], ["Джаз", "jazz, upright bass, brushed drums, saxophone"],
  ["Фанк", "funk, slap bass, rhythmic guitar, groovy"], ["R&B", "r&b, smooth, soulful"], ["Метал", "metal, heavy distorted guitars, double kick"],
  ["Кіно", "cinematic, orchestral, epic, strings, brass"], ["Ембієнт", "ambient, atmospheric pads, spacious"], ["Регі", "reggae, offbeat guitar, relaxed"],
  ["Етно", "ethnic, folk instruments, traditional"],
];
const SG_VOICE = [["Жіночий вокал", "female vocals"], ["Чоловічий вокал", "male vocals"], ["Дует", "duet, male and female vocals"], ["Хор", "choir"], ["Реп", "rap vocals"], ["Шепіт", "breathy, intimate vocals"]];
const SG_MOOD = [["Весела", "happy, uplifting"], ["Сумна", "sad, melancholic"], ["Енергійна", "energetic, powerful"], ["Спокійна", "calm, gentle"], ["Темна", "dark, tense"], ["Романтична", "romantic, tender"]];
const SG_TAGS = [["Вступ", "[intro]"], ["Куплет", "[verse]"], ["Передприспів", "[pre-chorus]"], ["Приспів", "[chorus]"], ["Бридж", "[bridge]"], ["Програш", "[inst]"], ["Кінцівка", "[outro]"]];
const SG_IDEAS = [
  ["Осінній Київ", "сумна пісня про осінній Київ і прогулянки під дощем, інді-поп, жіночий вокал, акустична гітара"],
  ["Літо й море", "весела літня пісня про море й друзів, поп, яскравий приспів, чоловічий вокал"],
  ["Дорога додому", "щемлива балада про дорогу додому після довгої розлуки, піаніно й струнні"],
  ["Нічне місто", "темний трап про нічне місто й неонові вогні, реп, 808 бас"],
  ["Перше кохання", "ніжна романтична пісня про перше кохання, лоу-фай, тихий вокал"],
  ["Сила й віра", "енергійний рок-гімн про силу, віру й перемогу, потужні гітари, хор у приспіві"],
];
const SG_TIERS = [["eco", "Легкий", "Найменше пам'яті й найшвидше на слабкому комп'ютері: стиснутий модуль, 8 кроків"],
  ["standard", "Стандарт", "Точніший модуль і 12 кроків: чистіший звук. Потрібно від 10 ГБ оперативної пам'яті або відеокарта від 4 ГБ"],
  ["best", "Найкращий", "Повна точність, 20 кроків і найкращий модуль для текстів. Потрібна відеокарта від 16 ГБ або від 24 ГБ оперативної пам'яті"]];
const SG_TST = { ok: "", slow: "на процесорі", risky: "може не потягнути" };
function sgTierPick() {
  try { return localStorage.getItem("inkbeat.sgTier") || ""; } catch (e) { return ""; }
}
function sgTierSave(t) {
  try { localStorage.setItem("inkbeat.sgTier", t); } catch (e) {}
}
const SG_KEYS = ["C major", "G major", "D major", "A major", "E major", "F major", "Bb major", "Eb major", "A minor", "E minor", "B minor", "D minor", "G minor", "C minor", "F# minor"];

async function sgJob(url, body, onProgress, onJob) {
  const r = await api.post(url, body);
  if (r.error) throw new Error(r.error);
  if (onJob) onJob(r.job);
  for (;;) {
    await new Promise((res) => setTimeout(res, 700));
    const j = await api.get(`/api/process/${r.job}`);
    if (onProgress) onProgress(j.progress || 0, j);
    if (j.status === "done") return j.result;
    if (j.status === "error") throw new Error(j.error || "Не вдалося.");
    if (j.status === "cancelled") throw new Error(tr("Створення скасовано."));
  }
}
function sgModal(id, title, body, cls = "") {
  let m = document.getElementById(id);
  if (!m) { m = document.createElement("div"); m.className = "modal"; m.id = id; document.body.appendChild(m); }
  m.innerHTML = `<div class="modal-card sg-card ${cls}"><div class="modal-head"><h3>${title}</h3><button class="x" data-close>&times;</button></div><div class="modal-body">${body}</div></div>`;
  $$("[data-close]", m).forEach((b) => b.onclick = () => m.hidden = true);
  m.hidden = false;
  return m;
}
function sgBusy(m, text, onCancel) {
  const body = $(".modal-body", m);
  let note = $(".sg-busy-note", m);
  if (!text) {
    m.classList.remove("sg-busy");
    if (note) note.remove();
    $$("[data-busy-off]", m).forEach((x) => { x.disabled = false; delete x.dataset.busyOff; });
    return null;
  }
  m.classList.add("sg-busy");
  $$("input, select, textarea, button", body).forEach((x) => { if (!x.disabled && !x.closest(".sg-busy-note")) { x.disabled = true; x.dataset.busyOff = "1"; } });
  if (!note) {
    note = document.createElement("div");
    note.className = "sg-busy-note";
    body.prepend(note);
  }
  if (!note.firstChild) note.innerHTML = `<div class="sg-busy-head"><div class="pbar"><div style="width:0%"></div></div><div><b class="sg-busy-t"></b><div class="muted small">${tr("Поки йде створення, налаштування заблоковано. Вікно можна згорнути — про готовність прийде сповіщення.")}</div></div></div>`;
  if (onCancel && !note.querySelector(".sg-busy-x")) {
    const x = document.createElement("button");
    x.className = "btn ghost sm sg-busy-x";
    x.textContent = tr("Скасувати");
    x.title = tr("Зупинити створення. Незавершені проєкти буде видалено");
    x.onclick = () => { x.disabled = true; x.textContent = tr("Скасовую…"); onCancel(); };
    note.querySelector(".sg-busy-head").append(x);
  }
  return (f, t) => {
    note.querySelector(".pbar > div:last-child").style.width = `${Math.round(f * 100)}%`;
    const b = note.querySelector(".sg-busy-t"), s = tr(t || text);
    if (b.textContent !== s) b.textContent = s;
  };
}
function sgBar(el, f, text) {
  el.hidden = false;
  if (!el.querySelector(":scope > .pb-row")) el.innerHTML = `<div class="pb-row"><div class="pbar"><div style="width:0%"></div></div><div class="muted small pb-txt"></div></div>`;
  el.querySelector(".pbar > div:last-child").style.width = `${Math.round(f * 100)}%`;
  const t = el.querySelector(".pb-txt"), s = tr(text);
  if (t.textContent !== s) t.textContent = s;
}
const SG_KIND = { drums: "drums", bass: "bass", piano: "keys", guitar: "keys", strings: "pad", pad: "pad", brass: "lead", woodwinds: "lead", synth: "lead", other: "lead", fx: "lead" };
function sgAddTracks(parts, prefix) {
  if (!parts.length) return [];
  pushUndo("нові MIDI-доріжки");
  if (!S.mix.gens) S.mix.gens = [];
  const P = period(), made = [];
  for (const part of parts) {
    const d = NEW_TRACKS[SG_KIND[part.kind] || "lead"];
    const id = uid("gen");
    const g = { id, name: `${prefix} · ${part.name}`, color: d.color, role: d.role, is_drums: !!part.drums, program: part.drums ? 0 : (part.program ?? d.program), notes: part.notes.map((n) => [Math.max(0, n[0]), Math.max(0.03, n[1]), n[2], n[3] || 90]), user: true };
    S.mix.gens.push(g);
    const inst = part.drums ? { type: "drums", kit: S.B.tracks.some((t) => t.has_audio && t.is_drums) ? "song" : "acoustic", pads: {} } : Plugins.defaultInstrument({ role: d.role, kind: d.role === "pad" ? "chords" : "" });
    const end = Math.max(arrEnd(), S.B.end_beat || 0, ...g.notes.map((n) => n[0] + n[1]), 16);
    S.mix.tracks[id] = { vol: 0, pan: 0, mute: false, solo: false, mode: "midi", fx: [], inst, source: null, notes: null,
      clips: [{ id: uid("c"), start: 0, src: -S.B.timing.pad, dur: end * P + 8 * P, gain: 0, fi: 5e-3, fo: 5e-3, mute: false }] };
    made.push(g);
  }
  _tracksKey = "";
  S.sel = made[0].id;
  S.dockTab = "notes";
  afterEdit(true);
  loadInstrumentBuffers();
  if (typeof showDock === "function") showDock(true);
  return made;
}
function sgPedal(notes, pedal) {
  if (!pedal || !pedal.length) return notes;
  return notes.map((n) => {
    const end = n[0] + n[1];
    const p = pedal.find((q) => end >= q[0] && end < q[1]);
    return p ? [n[0], Math.max(n[1], p[1] - n[0]), n[2], n[3]] : n;
  });
}
async function sgPianoNotes(t) {
  if (!t || !t.has_audio) return toast("Виберіть доріжку із записом фортепіано чи клавішних.", true);
  const m = sgModal("sg-piano", "Точні ноти фортепіано", `<p>Доріжка «${escapeHtml(t.name)}» буде записана в MIDI разом із силою натиску кожної ноти. Найкраще працює на чистому фортепіано; на синтезаторах і органі — трохи гірше.</p>
    <label class="chk" data-hint="Якщо піаніст тримав педаль, ноти звучать довше, ніж натиснуті клавіші. З цією галочкою тривалість нот подовжується до відпускання педалі — звучить природніше"><input type="checkbox" id="sgp-pedal" checked> Врахувати педаль (довші ноти, як звучало)</label>
    <div id="sgp-bar" hidden></div><div class="row-end"><button class="btn primary" id="sgp-go">Розпізнати</button></div>`);
  $("#sgp-go", m).onclick = async () => {
    const btn = $("#sgp-go", m), bar = $("#sgp-bar", m);
    btn.disabled = true;
    try {
      const r = await sgJob(`/api/project/${S.pid}/piano_notes`, { base: baseId(t), source: mt(t.id).source }, (f) => sgBar(bar, f, "Розпізнаю ноти…"));
      const notes = $("#sgp-pedal", m).checked ? sgPedal(r.notes, r.pedal) : r.notes;
      if (!notes.length) throw new Error("Нот не знайдено. Перевірте, що на доріжці справді фортепіано.");
      sgAddTracks([{ kind: "piano", name: t.name, program: 0, notes }], "Фортепіано (точно)");
      m.hidden = true;
      toast(`Готово: ${notes.length} нот. Відкрито у вкладці «Ноти».`);
    } catch (e) { toast(e.message, true); bar.hidden = true; }
    btn.disabled = false;
  };
}
function sgMelodyTracks() { return tracksAll().filter((t) => !t.is_drums && trackNotes(t).length); }
const ACC = { ids: [], pick: null, seed: 1, res: null };
function accDrop() {
  if (!ACC.ids.length) return;
  stopPlay();
  S.mix.gens = S.mix.gens.filter((g) => !ACC.ids.includes(g.id));
  for (const id of ACC.ids) delete S.mix.tracks[id];
  if (ACC.ids.includes(S.sel)) S.sel = null;
  ACC.ids = [];
  _tracksKey = "";
  afterEdit(true);
}
function accKeys() {
  const names = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"];
  return `<option value="auto">Визначити за мелодією</option>` + ["major", "minor"].flatMap((md) => names.map((n) => `<option value="${n} ${md}">${n} ${tr(md === "major" ? "мажор" : "мінор")}</option>`)).join("");
}
function accRender(m) {
  const r = ACC.res, out = $("#sga-out", m);
  if (!r) { out.innerHTML = ""; return; }
  out.innerHTML = `<div class="acc-key">${tr("Тональність")}: <b>${escapeHtml(r.key.replace(" major", " " + tr("мажор")).replace(" minor", " " + tr("мінор")))}</b> · ${r.bars} ${tr(r.bars === 1 ? "такт" : "тактів")}</div>
    <div class="acc-chords">${r.chords.map((c) => `<span class="acc-ch" style="flex:${c.len}">${escapeHtml(c.label)}</span>`).join("")}</div>
    <div class="acc-vars">${r.variants.map((v) => `<div class="acc-var ${ACC.pick === v.id ? "on" : ""}" data-v="${v.id}"><div class="acc-vh"><b>${v.id}</b> ${escapeHtml(tr(v.name))}</div><p class="muted small">${escapeHtml(tr(v.about))}</p><p class="small">${v.parts.map((x) => escapeHtml(tr(x.name))).join(" · ") || tr("порожньо")}</p><button class="btn sm ${ACC.pick === v.id ? "primary" : ""}" data-play="${v.id}">▶ ${ACC.pick === v.id ? tr("Звучить") : tr("Слухати")}</button></div>`).join("")}</div>
    <div class="row-end"><button class="btn ghost sm" id="sga-more" data-hint="Ті самі акорди, інший малюнок партій">Інші варіанти</button><button class="btn ghost sm" id="sga-drop" ${ACC.ids.length ? "" : "disabled"}>Прибрати супровід</button><button class="btn primary sm" id="sga-keep" ${ACC.ids.length ? "" : "disabled"}>${tr("Залишити")} ${ACC.pick || ""}</button></div>`;
  $$("[data-play]", out).forEach((b) => b.onclick = () => {
    const v = r.variants.find((x) => x.id === b.dataset.play);
    if (!v || !v.parts.length) return toast(tr("Цей варіант порожній для вибраного стилю."), true);
    accDrop();
    const made = sgAddTracks(v.parts, `${tr("Супровід")} ${v.id}`);
    ACC.ids = made.map((g) => g.id);
    ACC.pick = v.id;
    accRender(m);
    seek(r.origin);
    if (!S.playing) play();
  });
  $("#sga-more", out).onclick = () => { ACC.seed += 1; accMake(m); };
  $("#sga-drop", out).onclick = () => { accDrop(); ACC.pick = null; accRender(m); };
  $("#sga-keep", out).onclick = () => {
    const n = ACC.ids.length;
    ACC.ids = [];
    ACC.pick = null;
    m.hidden = true;
    toast(`${tr("Супровід залишено")}: ${n} ${tr("доріжок")}.`);
  };
}
function accNotes(m) {
  const t = findT($("#sga-t", m).value);
  let notes = arranged(t).map((n) => [n[0], n[1], n[2], n[3] || 90]);
  let a = 0, b = 0;
  if ($("#sga-r", m).value === "loop" && S.loop && S.loop.on) { a = S.loop.a; b = S.loop.b; notes = notes.filter((n) => n[0] >= a && n[0] < b); }
  return { t, notes, a, b };
}
async function accMake(m) {
  const { notes } = accNotes(m);
  if (!notes.length) return toast(tr("У вибраному фрагменті немає нот."), true);
  const hr = $("#sga-hr", m).value;
  try {
    const r = await api.post(`/api/project/${S.pid}/accomp_abc`, { notes, preset: $("#sga-st", m).value, key: $("#sga-k", m).value, seed: ACC.seed, per_bar: hr === "auto" ? null : Number(hr), hint: S.B.key && S.B.key.tonic != null ? { tonic: S.B.key.tonic, mode: S.B.key.mode } : null });
    if (r.error) throw new Error(r.error);
    const was = ACC.pick;
    ACC.res = r;
    if (was && ACC.ids.length) {
      accDrop();
      ACC.pick = null;
      accRender(m);
      const b = $(`[data-play="${was}"]`, m);
      if (b) b.click();
    } else accRender(m);
  } catch (e) { toast(e.message, true); }
}
function openAccomp() {
  const list = sgMelodyTracks();
  if (!list.length) return toast("Потрібна доріжка з нотами мелодії. Розпізнайте ноти вокалу чи створіть мелодію.", true);
  const pre = list.find((t) => t.id === S.sel) || list.find((t) => t.role === "lead" || t.kind === "vocals") || list[0];
  const loop = S.loop && S.loop.on;
  ACC.ids = []; ACC.pick = null; ACC.res = null; ACC.seed = 1 + Math.floor(Math.random() * 1000);
  const styles = (typeof SG_PRESETS !== "undefined" ? SG_PRESETS : []).map((p) => p.n);
  const m = sgModal("sg-acc", "Акомпанемент до мелодії", `<p>Виберіть мелодію — InkBeat підбере до неї акорди й складе три варіанти супроводу. Слухайте A, B і C прямо в пісні й залиште той, що подобається.</p>
    <label>Мелодія <select id="sga-t" data-hint="Доріжка, під яку пишеться супровід. Сама мелодія не змінюється">${list.map((t) => `<option value="${escapeHtml(t.id)}" ${t.id === pre.id ? "selected" : ""}>${escapeHtml(t.name)}</option>`).join("")}</select></label>
    <label>Фрагмент <select id="sga-r" data-hint="Супровід пишеться від першого такту з нотами до останнього"><option value="loop" ${loop ? "selected" : ""} ${loop ? "" : "disabled"}>Виділений цикл${loop ? "" : " (не виділено)"}</option><option value="all" ${loop ? "" : "selected"}>Уся мелодія</option></select></label>
    <label>Стиль <select id="sga-st" data-hint="Від стилю залежать ритм барабанів, басу й акордів">${styles.map((n) => `<option value="${escapeHtml(n)}">${escapeHtml(tr(n))}</option>`).join("")}</select></label>
    <label>Тональність <select id="sga-k" data-hint="Зазвичай визначається правильно. Якщо акорди звучать чужо — виберіть тональність вручну">${accKeys()}</select></label>
    <label>Акорди <select id="sga-hr" data-hint="Як часто змінюються акорди"><option value="auto">Як підказує мелодія</option><option value="1">Один на такт</option><option value="2">Два на такт</option></select></label>
    <div class="row-end"><button class="btn primary" id="sga-abc">Скласти три варіанти</button></div>
    <div id="sga-out" class="acc-out"></div>
    <details class="acc-mod"><summary>Супровід модулем «Акомпанемент до мелодії»</summary><p class="muted small">Окремий модуль пише супровід повільніше, зате щоразу зовсім по-іншому: бас, акорди й підголоски окремими MIDI-доріжками. Приблизно хвилина роботи на 10–20 секунд музики без відеокарти.</p>
    <div id="sga-bar" hidden></div><div class="row-end"><button class="btn" id="sga-go">Дописати супровід модулем</button></div></details>`);
  $("#sga-abc", m).onclick = () => accMake(m);
  const closeX = $("[data-close]", m);
  if (closeX) closeX.addEventListener("click", () => { if (ACC.ids.length) { accDrop(); ACC.pick = null; } });
  $("#sga-go", m).onclick = async () => {
    const { t, notes, a, b } = accNotes(m), bar = $("#sga-bar", m), btn = $("#sga-go", m);
    if (!notes.length) return toast("У вибраному фрагменті немає нот.", true);
    btn.disabled = true;
    try {
      const r = await sgJob(`/api/project/${S.pid}/accomp`, { notes, program: t.program || 0, from_beat: a, to_beat: b }, (f) => sgBar(bar, f, "Пишу супровід…"));
      if (!r.parts.length) throw new Error("Цього разу супровід вийшов порожнім. Спробуйте ще раз.");
      const made = sgAddTracks(r.parts, "Супровід");
      m.hidden = true;
      toast(`Додано ${made.length} доріжок супроводу.`);
    } catch (e) { toast(e.message, true); bar.hidden = true; }
    btn.disabled = false;
  };
}
async function openTagger() {
  const m = sgModal("sg-tags", "Жанр, настрій та інструменти", `<p>InkBeat прослухає пісню й підкаже жанр, настрій і головні інструменти. Знадобиться для назви, опису під час публікації та пошуку схожих звуків.</p><div id="sgt-out" class="sgt-out"></div><div id="sgt-bar" hidden></div>`);
  const out = $("#sgt-out", m), bar = $("#sgt-bar", m);
  try {
    const r = await sgJob(`/api/project/${S.pid}/tags`, {}, (f) => sgBar(bar, f, "Слухаю пісню…"));
    bar.hidden = true;
    out.innerHTML = r.tags.map((g) => `<div class="sgt-g"><b>${escapeHtml(g.name)}</b><div>${g.top.filter((x, i) => i === 0 || x.p >= 0.12).map((x) => `<span class="sgt-chip" style="--p:${Math.round(x.p * 100)}%">${escapeHtml(x.name)} <i>${Math.round(x.p * 100)}%</i></span>`).join("")}</div></div>`).join("")
      + `<div class="row-end"><button class="btn ghost sm" id="sgt-copy" data-hint="Скопіювати як хештеги — для опису в соцмережах">Копіювати як хештеги</button></div>`;
    $("#sgt-copy", m).onclick = () => {
      const txt = r.tags.flatMap((g) => g.top.slice(0, 2).filter((x, i) => i === 0 || x.p >= 0.2).map((x) => "#" + x.name.replace(/[\s/&-]+/g, ""))).join(" ");
      navigator.clipboard.writeText(txt).then(() => toast("Скопійовано: " + txt));
    };
  } catch (e) { bar.hidden = true; out.innerHTML = `<p class="warn">${escapeHtml(e.message)}</p>`; }
}
function openSoundSearch() {
  const m = sgModal("sg-search", "Пошук звуків за описом", `<p>Опишіть звук словами — InkBeat знайде схожі семпли у вашій бібліотеці та доріжки у ваших проєктах.</p>
    <div class="sgs-row"><input type="text" id="sgs-q" placeholder="Наприклад: темний бас, весела акустична гітара, хор, вибух…" data-hint="Пишіть як відчуваєте: «м'який теплий пад», «агресивний дисторшн», «жіночий голос». Англійські слова розуміються найточніше, але українська теж працює">
      <select id="sgs-s" data-hint="Де шукати"><option value="all">Усюди</option><option value="samples">Моя бібліотека семплів</option><option value="stems">Доріжки моїх проєктів</option></select>
      <button class="btn primary" id="sgs-go">Шукати</button></div>
    <div class="sgs-hints">${["темний бас", "весела гітара", "жіночий вокал", "оркестр", "клавішні", "барабанний луп", "синтезатор", "ембієнт"].map((x) => `<button class="chip" data-q="${x}">${x}</button>`).join("")}</div>
    <div id="sgs-bar" hidden></div><div id="sgs-out" class="sgs-out"></div>
    <p class="muted small">Перший пошук довший: InkBeat один раз «прослуховує» всі ваші звуки. Далі — миттєво, повторно слухаються лише нові файли.</p>`, "sgs-card");
  const go = async () => {
    const q = $("#sgs-q", m).value.trim();
    if (!q) return;
    const bar = $("#sgs-bar", m), out = $("#sgs-out", m);
    out.innerHTML = "";
    try {
      const r = await sgJob("/api/sound_search", { text: q, scope: $("#sgs-s", m).value }, (f) => sgBar(bar, f, "Слухаю звуки…"));
      bar.hidden = true;
      if (!r.hits.length) { out.innerHTML = `<div class="dock-empty">Нічого не знайдено. Додайте семпли в бібліотеку або створіть проєкти.</div>`; return; }
      const top = r.hits[0].score || 1;
      out.innerHTML = r.hits.map((h, i) => {
        const url = h.type === "sample" ? `/api/library/sample/${encodeURIComponent(h.id.slice(4))}` : `/api/project/${encodeURIComponent(h.pid)}/audio/${encodeURIComponent(h.tid)}`;
        return `<div class="sgs-hit"><button class="btn ghost sm" data-play="${i}" data-url="${escapeHtml(url)}" data-hint="Прослухати">▶</button><div class="sgs-name"><b>${escapeHtml(h.type === "sample" ? h.label : h.label.split(" → ")[1] || h.label)}</b><span class="muted small">${h.type === "sample" ? "Бібліотека семплів" : "Проєкт «" + escapeHtml(h.label.split(" → ")[0]) + "»"}</span></div><div class="sgs-score" title="Наскільки схоже"><i style="width:${Math.max(6, Math.round((h.score / top) * 100))}%"></i></div>${h.type === "stem" ? `<button class="btn ghost sm" data-open="${escapeHtml(h.pid)}" data-hint="Відкрити цей проєкт">Відкрити</button>` : ""}</div>`;
      }).join("");
      let au = null;
      $$("[data-play]", out).forEach((b) => b.onclick = () => {
        if (au) { au.pause(); if (au._b === b) { au = null; b.textContent = "▶"; return; } au._b.textContent = "▶"; }
        au = new Audio(b.dataset.url); au._b = b; b.textContent = "■";
        au.onended = () => { b.textContent = "▶"; au = null; };
        au.play().catch(() => toast("Не вдалося відтворити файл.", true));
      });
      $$("[data-open]", out).forEach((b) => b.onclick = () => { m.hidden = true; openProject(b.dataset.open); });
    } catch (e) { bar.hidden = true; out.innerHTML = `<p class="warn">${escapeHtml(e.message)}</p>`; }
  };
  $("#sgs-go", m).onclick = go;
  $("#sgs-q", m).onkeydown = (e) => { if (e.key === "Enter") go(); };
  $$("[data-q]", m).forEach((b) => b.onclick = () => { $("#sgs-q", m).value = b.dataset.q; go(); });
  setTimeout(() => $("#sgs-q", m).focus(), 50);
}
function sgChips(list, cls) { return list.map(([n, en]) => `<button class="chip ${cls}" data-en="${escapeHtml(en)}">${escapeHtml(n)}</button>`).join(""); }
const SGV = { rec: null, chunks: [], stream: null, t0: 0, tick: 0 };
async function sgVoiceUpload(blob, name) {
  const fd = new FormData();
  fd.append("file", blob, name);
  const r = await fetch("/api/song/upload", { method: "POST", body: fd }).then((x) => x.json()).catch(() => ({ error: "Не вдалося передати запис." }));
  if (r.error) throw new Error(r.error);
  return r;
}
async function sgVoiceToWav(blob) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  try {
    const buf = await ctx.decodeAudioData(await blob.arrayBuffer());
    return DSP.encodeWav(buf);
  } finally { ctx.close(); }
}
function sgVoiceStop() {
  clearInterval(SGV.tick);
  if (SGV.rec && SGV.rec.state !== "inactive") SGV.rec.stop();
  if (SGV.stream) SGV.stream.getTracks().forEach((t) => t.stop());
  SGV.stream = null;
}
function sgVoiceBox(st, m) {
  const box = $("#sgv-box", m), stat = $("#sgv-stat", m), recB = $("#sgv-rec", m), play = $("#sgv-play", m);
  const show = () => {
    const v = st.voice;
    stat.textContent = v ? `Запис готовий: ${v.seconds.toFixed(1)} с.` : "Запису ще немає.";
    play.hidden = !v || !v.url;
    if (v && v.url) play.src = v.url;
  };
  const take = async (blob, name, local) => {
    stat.textContent = "Передаю запис…";
    try {
      const r = await sgVoiceUpload(blob, name);
      st.voice = { id: r.id, seconds: r.seconds, url: local };
      if (r.seconds > 60) toast("Запис довший за хвилину — для мелодії буде використано його повністю, для тембру лише перші 30 секунд.");
    } catch (e) { toast(e.message, true); }
    show();
  };
  recB.onclick = async () => {
    if (SGV.rec && SGV.rec.state === "recording") { sgVoiceStop(); return; }
    try {
      SGV.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch (e) { return toast("Немає доступу до мікрофона. Дозвольте його в браузері або виберіть готовий файл.", true); }
    SGV.chunks = [];
    SGV.rec = new MediaRecorder(SGV.stream);
    SGV.rec.ondataavailable = (e) => e.data.size && SGV.chunks.push(e.data);
    SGV.rec.onstop = async () => {
      recB.textContent = "● Записати";
      recB.classList.remove("rec-on");
      const raw = new Blob(SGV.chunks, { type: SGV.rec.mimeType || "audio/webm" });
      if ((performance.now() - SGV.t0) < 3000) { stat.textContent = "Запис закороткий — потрібно щонайменше 3 секунди."; return; }
      let wav;
      try { wav = await sgVoiceToWav(raw); } catch (e) { return toast("Браузер не зміг розібрати запис. Спробуйте ще раз або виберіть файл.", true); }
      take(wav, "voice.wav", URL.createObjectURL(wav));
    };
    SGV.t0 = performance.now();
    SGV.rec.start();
    recB.textContent = "■ Зупинити";
    recB.classList.add("rec-on");
    SGV.tick = setInterval(() => {
      const t = (performance.now() - SGV.t0) / 1000;
      stat.textContent = `Іде запис: ${t.toFixed(0)} с`;
      if (t >= 120) sgVoiceStop();
    }, 250);
  };
  $("#sgv-file", m).onchange = (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (f) take(f, f.name, URL.createObjectURL(f));
  };
  box.hidden = false;
  show();
}
function sgVoiceHtml() {
  return `<div id="sgv-box" class="sg-vbox" hidden>
        <p class="muted small sg-hum-tip">Наспівайте мелодію 10–60 секунд: можна словами, складами «ла-ла» або просто мугикати. Записуйте в тиші, ближче до мікрофона, без музики на фоні. Темп і тональність запису збережуться в пісні.</p>
        <p class="muted small sg-tim-tip">Заспівайте 15–30 секунд своїм звичайним голосом, без музики на фоні. Використовуйте лише власний голос або голос людини, яка дала на це згоду.</p>
        <div class="row"><button class="btn ghost sm" id="sgv-rec" data-hint="Почати або зупинити запис з мікрофона (до 2 хвилин)">● Записати</button>
          <label class="btn ghost sm sg-file" data-hint="Готовий запис: WAV, MP3, FLAC, OGG або M4A">Вибрати файл <input type="file" id="sgv-file" accept="audio/*" hidden></label>
          <span class="muted small" id="sgv-stat"></span></div>
        <audio id="sgv-play" controls hidden></audio>
      </div>`;
}
function sgMineHtml(fast) {
  return `<div id="sgm-opts" class="sg-mine" hidden>
        <div id="sgm-need" class="sg-warn soft" hidden></div>
        <div class="row">
          <label data-hint="Якщо ваш голос значно нижчий або вищий за вокал пісні, програма зсуне його на октаву — тональність пісні не зміниться">Висота <select id="sgm-shift"><option value="auto">Авто</option><option value="0">Як у пісні</option><option value="-12">На октаву нижче</option><option value="12">На октаву вище</option></select></label>
          <label data-hint="Більше кроків — чистіший і точніший голос, але довше. На процесорі хвилина вокалу в якості «Швидко» займає приблизно 3–6 хвилин">Якість голосу <select id="sgm-steps"><option value="10" ${fast ? "selected" : ""}>Швидко</option><option value="25" ${fast ? "" : "selected"}>Добре</option><option value="40">Найкраще</option></select></label>
        </div>
        <label class="sg-consent"><input type="checkbox" id="sgm-ok"> Це мій голос або власник голосу дав згоду на його використання</label>
      </div>`;
}
function sgMineNeed(o, m, onReady) {
  const box = $("#sgm-need", m), v = o.voice || {};
  if (v.ready) { box.hidden = true; return true; }
  box.hidden = false;
  const gb = ((v.size || 2.6e9) / 1e9).toFixed(1).replace(".", ",");
  const draw = (x) => {
    box.innerHTML = x.running ? `Встановлюю модуль «Мій голос»: ${Math.round((x.progress || 0) * 100)}%. Можна закрити це вікно — встановлення продовжиться у фоні.`
      : `${x.error ? `<b>Не вдалося встановити:</b> ${escapeHtml(x.error)}<br>` : ""}Щоб пісня співалася вашим голосом, потрібен модуль «Мій голос» (≈ ${gb} ГБ). Він безкоштовний, працює без інтернету після встановлення і на процесорі. <button class="btn ghost sm" id="sgm-inst">Встановити</button>`;
    const b = $("#sgm-inst", box);
    if (b) b.onclick = async () => {
      const r = await api.post("/api/modules/extra/voice/install", {}).catch((e) => ({ error: e.message }));
      if (r.error) return toast(r.error, true);
      poll();
    };
  };
  const poll = async () => {
    for (;;) {
      const j = await api.get("/api/song/options").catch(() => null);
      const x = (j && j.voice) || {};
      if (x.ready) { box.hidden = true; o.voice = x; toast("Модуль «Мій голос» встановлено."); if (onReady) onReady(); return; }
      draw(x);
      if (!x.running || !document.body.contains(box)) return;
      await new Promise((r) => setTimeout(r, 1500));
    }
  };
  draw(v);
  if (v.running) poll();
  return false;
}
function sgMineArgs(m) {
  return { consent: $("#sgm-ok", m).checked, shift: $("#sgm-shift", m).value, steps: +$("#sgm-steps", m).value };
}
async function openSongStudio(opts = {}) {
  const o = await api.get("/api/song/options").catch(() => ({ ready: false, gpu: false, langs: [] }));
  const inProj = S.view === "project" && S.B;
  const st = SGS.song = Object.assign({ task: "text2music", vocal: true }, SGS.song || {}, opts);
  if (st.task === "repaint") st.task = "text2music";
  if (!st.coverFrom) st.coverFrom = inProj ? "proj" : "file";
  if (!inProj) st.coverFrom = "file";
  const warn = !o.ready ? `<div class="sg-warn">Модуль «Створення пісень» ще не встановлено. ${o.running ? `Зараз завантажується: ${Math.round((o.progress || 0) * 100)}%.` : o.gpu ? "Він встановлюється автоматично; стан — у Налаштування → Додаткові модулі." : "На цьому комп'ютері немає відповідної відеокарти, тому модуль не встановлюється автоматично. Його можна встановити вручну в Налаштування → Додаткові модулі (≈ 6 ГБ), але створення без відеокарти триватиме дуже довго."} <button class="btn ghost sm" id="sgg-set">Відкрити модулі</button></div>`
    : !o.gpu && !o.device ? `<div class="sg-warn soft">Потужної відеокарти немає (найшвидше — NVIDIA від 6 ГБ відеопам'яті), тож створення буде повільним: InkBeat рахуватиме на процесорі й зберігатиме модуль у стиснутому вигляді, щоб вистачило пам'яті. Відеокарти з меншим обсягом пам'яті (до 3,5 ГБ) не використовуються — на них створення часто аварійно зупиняється. Почніть з 20–30 секунд і якості «Швидко»; вікно можна згорнути — про готовність прийде сповіщення.</div>` : "";
  const slow = o.ready && !o.gpu;
  const idea = `<div class="sg-idea">
      <div class="sg-idea-head"><b>Пісня з одного рядка</b><span class="muted small">Опишіть, про що пісня, — InkBeat сам напише текст із куплетами й приспівом, підбере стиль, темп і тональність. Усе можна підправити перед створенням.</span></div>
      <div class="sg-idea-row"><input type="text" id="sgi-q" maxlength="600" placeholder="Наприклад: сумна пісня про осінній Київ, інді-поп, жіночий вокал" value="${escapeHtml(st.query || "")}" data-hint="Про що пісня, настрій, жанр, голос. Мову співу й тривалість беруть з полів нижче">
        <button class="btn ghost" id="sgi-plan" data-hint="Скласти текст і стиль, показати їх для правки, нічого ще не створюючи">Скласти</button>
        <button class="btn primary" id="sgi-auto" data-hint="Скласти пісню й одразу створити музику — нічого не треба заповнювати">Скласти й створити</button></div>
      <div class="sg-chips"><span class="muted small">Ідеї</span>${SG_IDEAS.map(([n, q]) => `<button class="chip" data-idea="${escapeHtml(q)}">${escapeHtml(n)}</button>`).join("")}</div>
      <div id="sgi-need" class="sg-warn soft" hidden></div>
      <div id="sgi-bar" hidden></div>
      ${slow ? `<p class="muted small sg-idea-tip">На цьому комп'ютері все рахується на процесорі: текст складається приблизно 1–3 хвилини, музика — кілька хвилин на кожну хвилину пісні. Для першої спроби поставте 30–60 секунд${o.ram && o.ram < 12 ? " і закрийте браузер та інші важкі програми — оперативної пам'яті небагато" : ""}. Вікно можна згорнути — про готовність прийде сповіщення.</p>` : ""}
    </div>`;
  const dv = o.device || null;
  if (!st.tier) st.tier = sgTierPick() || (dv && dv.recommended) || "eco";
  const tierBox = dv ? `<details class="sg-tierw"><summary>Швидкість і ваш комп'ютер <span class="muted small" id="sgt-cur"></span></summary><div class="sg-tier">
      <div class="sg-tier-dev"><b>Ваш комп'ютер:</b> ${escapeHtml(dv.cpu)} · ${dv.ram_total} ГБ пам'яті${dv.gpu ? ` · ${escapeHtml(dv.gpu.name)}${dv.gpu.vram ? ` ${dv.gpu.vram} ГБ` : ""}` : ""}<span class="muted small">${escapeHtml(dv.note)}</span></div>
      <div class="seg sg-tiers" id="sgt-seg">${SG_TIERS.map(([k, n, h]) => { const t = dv.tiers[k]; return `<button data-tier="${k}" data-hint="${escapeHtml(h)}" class="st-${t.status}">${n}${k === dv.recommended ? ' <i class="sg-rec">рекомендовано</i>' : SG_TST[t.status] ? ` <i class="sg-ts">${SG_TST[t.status]}</i>` : ""}</button>`; }).join("")}</div>
      <div id="sgt-warn" class="sg-warn soft" hidden></div>
    </div></details>` : "";
  const m = sgModal("sg-song", st.task === "arrange" ? "Розширені налаштування" : "Модуль пісень", `
    <div class="seg sg-modes" id="sgg-mode" data-hint="Що створити">
      <button data-task="arrange" data-hint="Редагований проєкт: MIDI-ноти, інструменти, семпли, ефекти й автоматизація — усе можна правити. Працює без додаткових модулів і без інтернету">Редагований проєкт</button>
      <button data-task="text2music" data-v="1">Пісня з вокалом</button>
      <button data-task="text2music" data-v="0">Інструментал (аудіо)</button>
      <button data-task="cover" data-hint="Нова версія пісні в іншому стилі: та сама мелодія й структура, нове звучання. Можна взяти відкритий проєкт або будь-який аудіофайл">Кавер на пісню</button>
      <button data-task="hum" data-hint="Наспівайте або насвистіть мелодію — InkBeat зробить з неї повноцінну пісню з аранжуванням у вибраному стилі">З мого наспіву</button>
    </div>
    ${warn}${idea}${tierBox}
    ${sgPresetsHtml()}
    ${typeof arrPanelHtml === "function" ? arrPanelHtml(st) : ""}
    <div class="sg-row sg-coversrc">
      <span class="muted small">Пісня для кавера:</span>
      ${inProj ? `<label class="sg-radio"><input type="radio" name="sgc-from" value="proj" ${st.coverFrom === "proj" ? "checked" : ""}> Відкритий проєкт «${escapeHtml(S.B.project.title || "")}»</label>` : ""}
      <label class="sg-radio"><input type="radio" name="sgc-from" value="file" ${st.coverFrom === "file" ? "checked" : ""}> Аудіофайл</label>
      <label class="btn ghost sm sg-file" id="sgc-pick" data-hint="MP3, WAV, FLAC, OGG або M4A. Береться до 4:45 від початку">Вибрати пісню <input type="file" id="sgc-file" accept="audio/*" hidden></label>
      <span class="muted small" id="sgc-stat">${st.coverSrc ? escapeHtml(`${st.coverSrc.name} · ${Math.round(st.coverSrc.seconds)} с`) : ""}</span>
    </div>
    <div class="sg-voice">
      <div class="sg-voice-row">
        <label class="sg-tim sg-vonly" data-hint="Голос у пісні буде схожий за характером на ваш запис: висота, подача, тембр. Це наближення, а не точна копія голосу"><input type="checkbox" id="sgg-tim" ${st.timbre ? "checked" : ""}> Наблизити голос до мого запису</label>
        <label class="sg-mine-on sg-vonly" data-hint="Після створення пісні вокал буде перезаспівано вашим голосом: програма відділить голос від музики, перетворить його за вашим записом і зведе назад. Займає додатковий час"><input type="checkbox" id="sgg-mine" ${st.mine ? "checked" : ""}> Заспівати моїм голосом</label>
      </div>
      ${sgVoiceHtml()}
      ${sgMineHtml(dv && dv.recommended === "eco")}
    </div>
    <div class="sg-grid">
      <div class="sg-col">
        <label>Назва <input type="text" id="sgg-title" maxlength="80" value="${escapeHtml(st.title || "")}" placeholder="Нова пісня"></label>
        <label>Стиль і звучання <textarea id="sgg-prompt" rows="3" placeholder="Наприклад: енергійний поп-рок, жіночий вокал, яскраві гітари, 120 BPM" data-hint="Опишіть жанр, інструменти, настрій і голос. Кнопки нижче додають підказки, які програма розуміє найточніше">${escapeHtml(st.prompt || "")}</textarea></label>
        <label class="sg-enr" data-hint="${o.plan_ready ? "Перед створенням програма розгорне ваш короткий опис у детальний: інструменти, настрій, темп, тональність. Саме так працює «Пісня з одного рядка», тому звучання виходить багатшим, особливо в інструменталках. Додає 30–90 секунд на процесорі" : "Потрібен модуль «Пісня з одного рядка» — його можна встановити кнопкою у блоці вгорі"}"><input type="checkbox" id="sgg-enr" ${o.plan_ready ? (st.enrich === false ? "" : "checked") : "disabled"}> Розгорнути опис автоматично${o.plan_ready ? "" : " (потрібен модуль «Пісня з одного рядка»)"}</label>
        <div class="sg-chips"><span class="muted small">Жанр</span>${sgChips(SG_STYLES, "st")}</div>
        <div class="sg-chips sg-vonly"><span class="muted small">Голос</span>${sgChips(SG_VOICE, "vo")}</div>
        <div class="sg-chips"><span class="muted small">Настрій</span>${sgChips(SG_MOOD, "mo")}</div>
      </div>
      <div class="sg-col sg-vonly">
        <label>Текст пісні <textarea id="sgg-lyrics" rows="11" placeholder="[verse]&#10;Перший рядок куплету&#10;Другий рядок&#10;&#10;[chorus]&#10;Рядки приспіву…" data-hint="Кожен рядок — окрема фраза. Позначки в квадратних дужках задають структуру: куплет, приспів, бридж. Натисніть кнопку нижче, щоб вставити позначку там, де стоїть курсор">${escapeHtml(st.lyrics || "")}</textarea></label>
        <div class="sg-chips">${SG_TAGS.map(([n, tg]) => `<button class="chip tg" data-tag="${tg}" data-hint="Вставити позначку ${tg}">${n}</button>`).join("")}</div>
        <label>Мова співу <select id="sgg-lang">${(o.langs || []).map(([k, n]) => `<option value="${k}" ${(st.lang || "uk") === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("")}</select></label>
      </div>
    </div>
    <div class="sg-row">
      <label data-hint="Тривалість результату. Коротші фрагменти створюються швидше — зручно для пошуку ідеї">Тривалість <input type="range" id="sgg-dur" min="15" max="285" step="5" value="${st.duration || 90}"> <b id="sgg-durv"></b></label>
      <label data-hint="Темп у ударах за хвилину. «Авто» — програма вибере сама">Темп <input type="number" id="sgg-bpm" min="40" max="220" placeholder="Авто" value="${st.bpm || ""}"></label>
      <label>Тональність <select id="sgg-key"><option value="">Авто</option>${SG_KEYS.map((k) => `<option ${st.key === k ? "selected" : ""}>${k}</option>`).join("")}</select></label>
      <label data-hint="Більше кроків — чистіший звук, але довше">Якість <select id="sgg-steps"><option value="8">Швидко</option><option value="12" ${st.steps == 12 ? "selected" : ""}>Краще</option><option value="20" ${st.steps == 20 ? "selected" : ""}>Найкраще</option></select></label>
      <label data-hint="Однаковий номер з тими самими налаштуваннями дає той самий результат. Порожньо — щоразу новий варіант">Номер варіанта <input type="number" id="sgg-seed" min="0" placeholder="Новий" value="${st.seed ?? ""}"></label>
    </div>
    <div class="sg-row sg-cover"><label data-hint="Ліворуч — більше нового стилю, праворуч — ближче до оригіналу. Для наспіву 40–60% зазвичай дають найкращий баланс між мелодією й звучанням">Схожість з оригіналом <input type="range" id="sgg-str" min="0.2" max="0.9" step="0.05" value="${st.strength || 0.5}"> <b id="sgg-strv"></b></label></div>
    <div id="sgg-bar" hidden></div>
    <div id="sgg-res" class="sg-res" hidden></div>
    <label class="chk sg-auto" data-hint="Щойно звук готовий, програма сама розбере його й відкриє проєкт: ноти, інструменти, ефекти й мікс, які можна змінювати. Аудіофайл теж лишиться. Без галочки — лише аудіо"><input type="checkbox" id="sgg-auto" ${st.auto === false ? "" : "checked"}> Одразу зробити редагований проєкт</label>
    <div class="row-end"><span class="muted small sg-legal">Створюйте лише те, на що маєте право: не копіюйте чужі пісні й голоси.</span><button class="btn primary" id="sgg-go" ${o.ready ? "" : "disabled"}>Створити</button></div>`, "song-card");
  const setMode = () => {
    $$("#sgg-mode button", m).forEach((b) => b.classList.toggle("active", b.dataset.task === st.task && (st.task !== "text2music" || +b.dataset.v === (st.vocal ? 1 : 0))));
    const vocalOn = st.task !== "text2music" || st.vocal;
    $$(".sg-vonly", m).forEach((x) => x.hidden = !vocalOn);
    $(".sg-cover", m).hidden = st.task !== "cover" && st.task !== "hum";
    $(".sg-coversrc", m).hidden = st.task !== "cover";
    $("#sgc-pick", m).hidden = st.coverFrom !== "file";
    $("#sgc-stat", m).hidden = st.coverFrom !== "file";
    $("#sgg-dur", m).closest("label").hidden = st.task !== "text2music" && st.task !== "arrange";
    const arr = st.task === "arrange";
    const ap = $("#sga-panel", m);
    if (ap) ap.hidden = !arr;
    for (const sel of [".sg-idea", ".sg-tierw", ".sg-voice", ".sg-enr", ".sg-col.sg-vonly"]) { const el = $(sel, m); if (el) el.classList.toggle("sga-hide", arr); }
    const wq = $(".sg-warn:not(.soft)", m);
    if (wq) wq.classList.toggle("sga-hide", arr);
    $("#sgg-steps", m).closest("label").classList.toggle("sga-hide", arr);
    $$(".sg-chips.sg-vonly", m).forEach((x) => x.classList.toggle("sga-hide", arr));
    const go = $("#sgg-go", m);
    $(".sg-auto", m).classList.toggle("sga-hide", arr);
    go.textContent = tr(arr ? "Створити проєкт" : "Створити");
    go.disabled = arr ? false : !o.ready;
    if (arr) return;
    const hum = st.task === "hum", tim = vocalOn && !hum && $("#sgg-tim", m).checked, mine = vocalOn && $("#sgg-mine", m).checked;
    $(".sg-tim", m).hidden = hum || !vocalOn;
    $(".sg-mine-on", m).hidden = !vocalOn;
    $(".sg-hum-tip", m).hidden = !hum;
    $(".sg-tim-tip", m).hidden = hum || !(tim || mine);
    $("#sgm-opts", m).hidden = !mine;
    if (mine) sgMineNeed(o, m);
    if (hum || tim || mine) sgVoiceBox(st, m); else $("#sgv-box", m).hidden = true;
  };
  $("#sgg-tim", m).onchange = () => { st.timbre = $("#sgg-tim", m).checked; setMode(); };
  $$('input[name="sgc-from"]', m).forEach((r) => r.onchange = () => { st.coverFrom = r.value; setMode(); });
  $("#sgc-file", m).onchange = async (e) => {
    const f = e.target.files[0];
    e.target.value = "";
    if (!f) return;
    const stat = $("#sgc-stat", m);
    stat.textContent = tr("Передаю пісню…");
    try {
      const r = await sgVoiceUpload(f, f.name);
      st.coverSrc = { id: r.id, seconds: r.seconds, name: f.name };
      stat.textContent = `${f.name} · ${Math.round(r.seconds)} с`;
      if (r.seconds > 285) toast("Пісня довша за 4:45 — для кавера буде взято перші 4 хвилини 45 секунд.");
    } catch (err) { stat.textContent = ""; toast(err.message, true); }
  };
  $("#sgg-mine", m).onchange = () => { st.mine = $("#sgg-mine", m).checked; setMode(); };
  const obs = new MutationObserver(() => { if (m.hidden) { sgVoiceStop(); obs.disconnect(); } });
  obs.observe(m, { attributes: true, attributeFilter: ["hidden"] });
  $$("#sgg-mode button", m).forEach((b) => b.onclick = () => { if (b.disabled) return; st.task = b.dataset.task; if (b.dataset.v) st.vocal = b.dataset.v === "1"; setMode(); });
  const durv = () => { const v = +$("#sgg-dur", m).value; $("#sgg-durv", m).textContent = `${Math.floor(v / 60)}:${String(v % 60).padStart(2, "0")}`; };
  $("#sgg-dur", m).oninput = durv; durv();
  const strv = () => $("#sgg-strv", m).textContent = Math.round(+$("#sgg-str", m).value * 100) + "%";
  $("#sgg-str", m).oninput = strv; strv();
  $$(".chip[data-en]", m).forEach((b) => b.onclick = () => {
    const ta = $("#sgg-prompt", m), v = ta.value.trim();
    ta.value = v ? (v.includes(b.dataset.en) ? v : v.replace(/[,\s]+$/, "") + ", " + b.dataset.en) : b.dataset.en;
    b.classList.add("on");
  });
  $$(".chip[data-tag]", m).forEach((b) => b.onclick = () => {
    const ta = $("#sgg-lyrics", m), p = ta.selectionStart ?? ta.value.length;
    const before = ta.value.slice(0, p), ins = (before && !before.endsWith("\n") ? "\n\n" : "") + b.dataset.tag + "\n";
    ta.value = before + ins + ta.value.slice(p);
    ta.focus(); ta.selectionStart = ta.selectionEnd = p + ins.length;
  });
  const sb = $("#sgg-set", m);
  if (sb) sb.onclick = () => { m.hidden = true; openSettings("extra"); };
  setMode();
  const tierWarn = $("#sgt-warn", m);
  const setTier = (k, user) => {
    if (!dv) return;
    st.tier = k;
    if (user) sgTierSave(k);
    $$("#sgt-seg button", m).forEach((b) => b.classList.toggle("active", b.dataset.tier === k));
    const t = dv.tiers[k], pl = (o.planners || {})[t.planner], w = (o.warns || {})[k] || "";
    let html = w ? escapeHtml(w) : "";
    if (k !== dv.recommended && t.status === "risky") html = `<b>${escapeHtml(tr("Обережно:"))}</b> ` + html;
    if (pl && !pl.ready && t.planner !== "song_plan") {
      html += `${html ? "<br>" : ""}${escapeHtml(tr("Для цього режиму є кращий модуль для текстів"))} (≈ ${(pl.size / 1e9).toFixed(1)} ГБ). ${pl.running ? `${escapeHtml(tr("Встановлюється:"))} ${Math.round((pl.progress || 0) * 100)}%` : `<button class="btn ghost sm" id="sgt-inst">${escapeHtml(tr("Встановити"))}</button> <span class="muted small">${escapeHtml(tr("Поки її немає, використовується менша."))}</span>`}`;
    }
    tierWarn.hidden = !html;
    tierWarn.innerHTML = html;
    tierWarn.classList.toggle("risky", t.status === "risky");
    const cur = $("#sgt-cur", m), tn = SG_TIERS.find((x) => x[0] === k);
    if (cur && tn) cur.textContent = `· ${tr(tn[1])}`;
    if (t.status === "risky") $(".sg-tierw", m).open = true;
    const ib = $("#sgt-inst", tierWarn);
    if (ib) ib.onclick = async () => {
      const r = await api.post(`/api/modules/extra/${t.planner}/install`, {}).catch((e) => ({ error: e.message }));
      if (r && r.error) return toast(r.error, true);
      pl.running = true;
      setTier(st.tier);
      const poll = async () => {
        const op = await api.get("/api/song/options").catch(() => null);
        if (!op || !document.body.contains(tierWarn)) return;
        o.planners = op.planners;
        setTier(st.tier);
        if (op.planners[t.planner] && op.planners[t.planner].running) setTimeout(poll, 2000);
      };
      setTimeout(poll, 1500);
    };
    if (user) $("#sgg-steps", m).value = String(t.steps);
  };
  if (dv) {
    $$("#sgt-seg button", m).forEach((b) => b.onclick = () => setTier(b.dataset.tier, true));
    setTier(st.tier, false);
  }
  const need = $("#sgi-need", m);
  const showNeed = (op) => {
    const ready = op.plan_ready;
    need.hidden = ready;
    $("#sgi-plan", m).disabled = $("#sgi-auto", m).disabled = !ready;
    if (ready) return;
    need.innerHTML = op.plan_running
      ? `Встановлюю модуль для складання пісень: ${Math.round((op.plan_progress || 0) * 100)}%. Можна закрити це вікно — встановлення продовжиться у фоні.`
      : `${op.plan_error ? `<span class="warn">${escapeHtml(op.plan_error)}</span> ` : ""}Для складання пісні з одного рядка потрібен додатковий модуль (≈ ${(op.plan_size / 1e9).toFixed(1)} ГБ${op.ready ? "" : " і модуль «Створення пісень» ≈ 6 ГБ"}). Він безкоштовний, працює без інтернету після встановлення і на слабких комп'ютерах. <button class="btn ghost sm" id="sgi-inst">Встановити</button>`;
    const ib = $("#sgi-inst", need);
    if (ib) ib.onclick = async () => {
      const r = await api.post("/api/modules/extra/song_plan/install", {}).catch((e) => ({ error: e.message }));
      if (r && r.error) return toast(r.error, true);
      pollNeed();
    };
  };
  const pollNeed = async () => {
    const op = await api.get("/api/song/options").catch(() => null);
    if (!op || !document.body.contains(need)) return;
    showNeed(op);
    if (op.plan_running || (!op.plan_ready && op.running)) setTimeout(pollNeed, 1500);
    else if (op.plan_ready && !o.plan_ready) { o.plan_ready = true; o.ready = op.ready; $("#sgg-go", m).disabled = !op.ready; toast("Модель для складання пісень встановлено."); }
  };
  showNeed(o);
  if (o.plan_running) pollNeed();
  $$("[data-idea]", m).forEach((b) => b.onclick = () => { $("#sgi-q", m).value = b.dataset.idea; $("#sgi-q", m).focus(); });
  const fillPlan = (r) => {
    st.task = "text2music";
    st.vocal = !r.instrumental;
    $("#sgg-title", m).value = r.title || "";
    $("#sgg-prompt", m).value = r.prompt || "";
    st.planned = r.prompt || "";
    $("#sgg-lyrics", m).value = r.lyrics || "";
    $("#sgg-bpm", m).value = r.bpm || "";
    const ks = $("#sgg-key", m);
    if (r.key && ![...ks.options].some((x) => x.value === r.key)) ks.add(new Option(r.key, r.key));
    ks.value = r.key || "";
    setMode();
  };
  const runPlan = async (thenCreate, keepQ) => {
    const q = (keepQ || $("#sgi-q", m).value).trim();
    if (q.length < 3) return toast("Опишіть пісню хоча б кількома словами: про що вона, настрій і жанр.", true);
    st.query = q;
    const bar = $("#sgi-bar", m);
    const vocal = keepQ ? true : st.task !== "text2music" ? true : st.vocal;
    const upd = sgBusy(m, keepQ ? "Пишу текст під стиль…" : "Складаю пісню…");
    upd(0, "Складаю пісню…");
    let r;
    try {
      r = await sgJob("/api/song/plan", { query: q, tier: st.tier, instrumental: !vocal, duration: +$("#sgg-dur", m).value, lang: $("#sgg-lang", m).value || "uk", seed: Math.floor(Math.random() * 1e9) },
        (f) => { const t = f < 0.15 ? "Готую модуль…" : vocal ? "Пишу текст і підбираю стиль…" : "Підбираю стиль, темп і тональність…"; sgBar(bar, f, t); upd(f, t); });
    } catch (e) { sgBusy(m, null); bar.hidden = true; toast(e.message, true); return; }
    sgBusy(m, null);
    $("#sgi-plan", m).disabled = $("#sgi-auto", m).disabled = !o.plan_ready;
    try {
      bar.hidden = true;
      if (keepQ) {
        if (!r.lyrics) throw new Error(tr("Не вдалося скласти текст. Спробуйте ще раз — щоразу виходить новий варіант."));
        if (!$("#sgg-title", m).value.trim()) $("#sgg-title", m).value = r.title || "";
        $("#sgg-lyrics", m).value = r.lyrics;
        if (st.task === "text2music" && !st.vocal) { st.vocal = true; setMode(); }
        if (r.mixed_lang) toast("У тексті трапилися російські літери. Перевірте текст і виправте, або натисніть «Скласти» ще раз.", true);
        else toast("Текст складено під вибраний стиль. Перегляньте його й натисніть «Створити».");
        const pi = $(".sg-pinfo", m);
        if (pi) pi.hidden = true;
        return;
      }
      fillPlan(r);
      if (r.mixed_lang) toast("У тексті трапилися російські літери. Перевірте текст і виправте, або натисніть «Скласти» ще раз.", true);
      if (thenCreate && !r.mixed_lang) $("#sgg-go", m).click();
      else toast(r.lyrics ? "Пісню складено: перегляньте текст і стиль, змініть що хочете й натисніть «Створити»." : "Стиль складено. Натисніть «Створити».");
    } catch (e) { bar.hidden = true; toast(e.message, true); }
  };
  sgPresetsBind(st, m, o, { setMode, lyricsFor: (q) => runPlan(false, q) });
  $("#sgi-plan", m).onclick = () => runPlan(false);
  $("#sgi-auto", m).onclick = () => runPlan(true);
  $("#sgi-q", m).onkeydown = (e) => { if (e.key === "Enter") runPlan(false); };
  if (typeof arrBind === "function") arrBind(st, m);
  $("#sgg-go", m).onclick = async () => {
    if (st.task === "arrange") return arrGo(st, m);
    const btn = $("#sgg-go", m), bar = $("#sgg-bar", m), res = $("#sgg-res", m);
    Object.assign(st, { title: $("#sgg-title", m).value.trim(), prompt: $("#sgg-prompt", m).value.trim(), lyrics: $("#sgg-lyrics", m).value, lang: $("#sgg-lang", m).value,
      duration: +$("#sgg-dur", m).value, bpm: +$("#sgg-bpm", m).value || null, key: $("#sgg-key", m).value || null, steps: +$("#sgg-steps", m).value,
      seed: $("#sgg-seed", m).value === "" ? null : +$("#sgg-seed", m).value, strength: +$("#sgg-str", m).value });
    if (!st.prompt) return toast("Опишіть стиль: жанр, інструменти, настрій.", true);
    if (st.task === "text2music" && st.vocal && !st.lyrics.trim()) return toast("Напишіть текст пісні або виберіть «Інструментал (аудіо)».", true);
    const vocalOn = st.task !== "text2music" || st.vocal;
    const hum = st.task === "hum", tim = !hum && vocalOn && $("#sgg-tim", m).checked, mine = vocalOn && $("#sgg-mine", m).checked;
    if ((hum || tim) && !(st.voice && st.voice.id)) return toast(hum ? "Спершу наспівайте мелодію або виберіть файл із записом." : "Запишіть свій голос або вимкніть «Наблизити голос до мого запису».", true);
    const ma = sgMineArgs(m);
    if (mine) {
      if (!(o.voice && o.voice.ready)) return toast("Спершу встановіть модуль «Мій голос» або вимкніть «Заспівати моїм голосом».", true);
      if (!(st.voice && st.voice.id)) return toast("Запишіть 15–30 секунд свого співу — за ним програма перезаспіває вокал.", true);
      if (!ma.consent) return toast("Підтвердьте, що це ваш голос або що власник голосу дав згоду.", true);
    }
    const coverProj = st.task === "cover" && inProj && st.coverFrom === "proj";
    if (st.task === "cover" && !coverProj && !st.coverSrc) return toast("Виберіть пісню для кавера: аудіофайл або відкритий проєкт.", true);
    const body = { task: hum ? "cover" : st.task, title: st.title || (st.task === "cover" ? `${coverProj ? S.B.project.title : (st.coverSrc.name || "").replace(/\.[^.]+$/, "")} (кавер)` : ""), prompt: st.prompt,
      lyrics: st.task === "text2music" && !st.vocal ? "" : st.lyrics, instrumental: st.task === "text2music" && !st.vocal, lang: st.lang,
      duration: st.duration, bpm: st.bpm, key: st.key, steps: st.steps, seed: st.seed ?? Math.floor(Math.random() * 1e9), strength: st.strength, analyze: false, tier: st.tier };
    if (hum) { body.src_id = st.voice.id; body.title = st.title || "Пісня з наспіву"; }
    else if (coverProj) body.pid = S.pid;
    else if (st.task === "cover") body.src_id = st.coverSrc.id;
    if (tim || mine) body.ref_id = st.voice.id;
    if (mine) Object.assign(body, { my_voice: true, consent: true, voice_shift: ma.shift, voice_steps: ma.steps });
    if (st.task === "text2music" && !st.vocal) {
      const form = sgPresetForm(st, st.duration);
      if (form) body.form = form;
    }
    st.enrich = $("#sgg-enr", m).checked;
    if (st.enrich && o.plan_ready && st.prompt !== st.planned) body.enrich = true;
    const auto = $("#sgg-auto", m).checked;
    st.auto = auto;
    res.hidden = true;
    const upd = sgBusy(m, "Створюю пісню…");
    upd(0, "Готую створення…");
    try {
      const r = await sgJob("/api/song/generate", body, (f) => { const t = body.enrich && f < 0.2 ? "Розгортаю опис стилю…" : f < (body.enrich ? 0.3 : 0.15) ? "Готую модуль…" : mine && f >= 0.5 ? (f < 0.65 ? "Відділяю вокал…" : "Співаю вашим голосом…") : "Створюю музику…"; sgBar(bar, f, t); upd(f, t); });
      sgBusy(m, null);
      bar.hidden = true;
      SGS.lastSong = r;
      res.hidden = false;
      const canMine = vocalOn && !r.orig_url && o.voice && o.voice.ready;
      res.innerHTML = `<b>${escapeHtml(r.name)}</b> <span class="muted small">варіант №${body.seed}</span><audio controls src="${r.url}"></audio>
        ${r.orig_url ? `<div class="sg-orig"><span class="muted small">Той самий варіант з голосом, який створила програма:</span><audio controls src="${r.orig_url}"></audio></div>` : ""}
        ${r.enriched ? `<div class="sg-enr-res"><span class="muted small">Розгорнутий опис, за яким створено пісню${r.enriched.bpm ? ` · ${r.enriched.bpm} BPM` : ""}${r.enriched.key ? ` · ${escapeHtml(r.enriched.key)}` : ""}:</span><div class="small">${escapeHtml(r.enriched.prompt)}</div><button class="btn ghost sm" id="sgg-enr-use" data-hint="Записати цей опис у поле «Стиль і звучання», щоб доопрацювати або повторити">Підставити в поле</button></div>` : ""}
        <div id="sgm-bar" hidden></div>
        <div class="row-end">${canMine ? `<button class="btn ghost sm" id="sgg-mine-go" data-hint="Перезаспівати вокал цієї пісні вашим голосом. Оригінал залишиться">Заспівати моїм голосом</button>` : ""}<button class="btn ghost sm" id="sgg-again" data-hint="Ті самі налаштування, інший варіант">Ще варіант</button><button class="btn ghost sm" id="sgg-keep" data-hint="Запам'ятати номер варіанта, щоб доопрацьовувати саме його">Залишити цей варіант</button><button class="btn primary sm" id="sgg-open" data-hint="Розкласти пісню на доріжки, ноти й акорди та відкрити як звичайний проєкт">Відкрити як проєкт</button><button class="btn sm" id="sgg-edit" data-hint="Розібрати результат і скласти за ним редагований проєкт: той самий темп, тональність, акорди, форма й ритм ударних, але кожна партія — MIDI-ноти з інструментами, які можна правити. Мелодія й бас переносяться нота в ноту, наскільки їх удалося розпізнати">Зробити редагований проєкт</button></div>`;
      $("#sgg-again", m).onclick = () => { $("#sgg-seed", m).value = ""; $("#sgg-go", m).click(); };
      const eu = $("#sgg-enr-use", m);
      if (eu) eu.onclick = () => {
        $("#sgg-prompt", m).value = r.enriched.prompt;
        st.planned = r.enriched.prompt;
        if (r.enriched.bpm && !$("#sgg-bpm", m).value) $("#sgg-bpm", m).value = r.enriched.bpm;
        const ks = $("#sgg-key", m);
        if (r.enriched.key && !ks.value) { if (![...ks.options].some((x) => x.value === r.enriched.key)) ks.add(new Option(r.enriched.key, r.enriched.key)); ks.value = r.enriched.key; }
        toast("Опис підставлено в поле «Стиль і звучання».");
      };
      const mg = $("#sgg-mine-go", m);
      if (mg) mg.onclick = async () => {
        const a = sgMineArgs(m);
        if (!$("#sgg-mine", m).checked) { $("#sgg-mine", m).checked = true; st.mine = true; setMode(); }
        if (!(st.voice && st.voice.id)) return toast("Запишіть 15–30 секунд свого співу вище, а потім натисніть кнопку ще раз.", true);
        if (!a.consent) return toast("Підтвердьте, що це ваш голос або що власник голосу дав згоду.", true);
        const mb = $("#sgm-bar", m), up2 = sgBusy(m, "Співаю вашим голосом…");
        up2(0, "Готую перетворення голосу…");
        try {
          const x = await sgJob("/api/voice/sing", { name: decodeURIComponent(r.url.split("/").pop()), ref_id: st.voice.id, consent: true, shift: a.shift, steps: a.steps },
            (f) => { const t = f < 0.3 ? "Відділяю вокал…" : "Співаю вашим голосом…"; sgBar(mb, f, t); up2(f, t); });
          sgBusy(m, null);
          mb.hidden = true;
          r.orig_url = r.url; r.orig_name = r.name; Object.assign(r, { url: x.url, path: x.path, name: x.name });
          $("audio", res).src = x.url;
          mg.remove();
          $("#sgm-bar", m).insertAdjacentHTML("beforebegin", `<div class="sg-orig"><span class="muted small">Той самий варіант з голосом, який створила програма:</span><audio controls src="${r.orig_url}"></audio></div>`);
          toast("Готово: пісня тепер співається вашим голосом.");
        } catch (e) { sgBusy(m, null); mb.hidden = true; toast(e.message, true); }
      };
      $("#sgg-keep", m).onclick = () => { $("#sgg-seed", m).value = body.seed; toast(`Номер варіанта ${body.seed} збережено в полі «Номер варіанта».`); };
      $("#sgg-edit", m).onclick = () => sgToProject(m, r);
      $("#sgg-open", m).onclick = async () => {
        const j = await api.post("/api/analyze_path", { paths: [r.path], mode: "mix", model: S.model || "best", title: r.name }).catch((e) => ({ error: e.message }));
        if (j.error) return toast(j.error, true);
        m.hidden = true;
        startJob(j.job_id, r.name);
      };
      if (auto) sgToProject(m, r);
      else toast("Пісню створено. Прослухайте результат у цьому вікні.");
    } catch (e) { sgBusy(m, null); bar.hidden = true; toast(e.message, true); }
    btn.disabled = !o.ready;
  };
}
async function sgConvert(r, step, onJob) {
  step(0.01, "Розбираю результат на доріжки й ноти…");
  const j = await api.post("/api/analyze_path", { paths: [r.path], mode: "mix", model: S.model || "best", title: r.name });
  if (j.error) throw new Error(j.error);
  let pid = null;
  for (;;) {
    await new Promise((x) => setTimeout(x, 800));
    const s = await api.get(`/api/job/${j.job_id}`);
    if (s.status === "error") throw new Error(s.error || tr("Не вдалося розібрати результат."));
    if (s.status === "cancelled") throw new Error(tr("Розбір скасовано."));
    step(0.02 + 0.68 * (s.progress || 0), s.stage || "Розбираю результат на доріжки й ноти…");
    if (s.status === "done") { pid = s.project_id; break; }
  }
  step(0.71, "Визначаю жанр і план пісні…");
  const info = await api.get(`/api/arrange/reference/${encodeURIComponent(pid)}`);
  if (info.error) throw new Error(info.error);
  const genre = info.genres && info.genres[0] ? info.genres[0].id : null;
  const res = await sgJob("/api/arrange/reference", { pid, genre, keep_tempo: true, keep_chords: true, keep_key: true, keep_drums: true, melody: true, exact: true, quality: typeof homeMode === "function" ? homeMode() : "studio" },
    (f) => step(0.72 + 0.27 * f, f < 0.15 ? "Пишу партії за планом результату…" : "Збираю проєкт: інструменти, ефекти, мікс…"), onJob);
  const p = res.projects[0], ex = p.exact || {};
  toast(tr(ex.lead && ex.bass ? "Готово: мелодію й бас перенесено нотами, решту партій складено за планом результату." : ex.lead ? "Готово: мелодію перенесено нотами. Бас розпізнати не вдалося, тому його складено заново." : ex.bass ? "Готово: бас перенесено нотами. Мелодію розпізнати не вдалося, тому її складено заново." : "Готово, але мелодію й бас розпізнати не вдалося: їх складено заново за планом результату."));
  return p;
}
async function sgToProject(m, r) {
  const bar = $("#sgm-bar", m), up = sgBusy(m, "Складаю редагований проєкт…");
  try {
    const p = await sgConvert(r, (f, t) => { sgBar(bar, f, t); up(f, t); });
    sgBusy(m, null);
    bar.hidden = true;
    await arrOpen(p.pid, m, null);
  } catch (e) { sgBusy(m, null); bar.hidden = true; toast(e.message, true); }
}
async function openMyVoice(t) {
  if (!S.B || !S.pid || !t) return;
  const o = await api.get("/api/song/options").catch(() => ({}));
  const st = SGS.myVoice = SGS.myVoice || {};
  const loop = S.loop && S.loop.on;
  const dv = o.device || null;
  const m = sgModal("mv-modal", `${tr("Заспівати моїм голосом")} «${escapeHtml(t.name)}»`, `
    <p class="muted small">InkBeat перезаспіває цю доріжку вашим голосом: мелодія, слова й ритм залишаться, а тембр стане вашим. Найкраще працює з чистим вокалом без музики. Нова доріжка додасться окремо, а оригінал вимкнеться.</p>
    <div class="sg-voice">${sgVoiceHtml()}${sgMineHtml(dv && dv.recommended === "eco")}</div>
    <div class="row"><label data-hint="Уся доріжка або лише виділений цикл">Де <select id="mv-scope"><option value="all">Уся доріжка</option><option value="loop" ${loop ? "selected" : ""} ${loop ? "" : "disabled"}>Виділений цикл${loop ? "" : " (не виділено)"}</option></select></label></div>
    <div id="mv-bar" hidden></div>
    <div class="row-end"><button class="btn primary" id="mv-go">Заспівати</button></div>`, "mv-card");
  $(".sg-hum-tip", m).hidden = true;
  $("#sgm-opts", m).hidden = false;
  sgMineNeed(o, m);
  sgVoiceBox(st, m);
  $("#mv-go", m).onclick = async () => {
    const a = sgMineArgs(m), btn = $("#mv-go", m), bar = $("#mv-bar", m);
    if (!(o.voice && o.voice.ready)) return toast("Спершу встановіть модуль «Мій голос».", true);
    if (!(st.voice && st.voice.id)) return toast("Запишіть 15–30 секунд свого співу або виберіть файл.", true);
    if (!a.consent) return toast("Підтвердьте, що це ваш голос або що власник голосу дав згоду.", true);
    const per = period(), useLoop = $("#mv-scope", m).value === "loop" && loop;
    const from = useLoop ? S.loop.a : 0, to = useLoop ? S.loop.b : arrEnd();
    btn.disabled = true;
    try {
      sgBar(bar, 0.02, "Готую доріжку…");
      stopPlay();
      await flushMix();
      const buf = await renderMixQuick([], from, to, (x) => x.id === t.id);
      if (!buf || buf.length < buf.sampleRate) throw new Error(tr("Доріжка порожня або закоротка."));
      const fd = new FormData();
      fd.append("file", DSP.encodeWav(buf), "track.wav");
      fd.append("ref_id", st.voice.id);
      fd.append("consent", "1");
      fd.append("shift", a.shift);
      fd.append("steps", String(a.steps));
      fd.append("start", String(Math.max(0, from * per - S.B.timing.pad)));
      fd.append("name", `${t.name} — ${tr("мій голос")}`);
      const r = await fetch(`/api/project/${S.pid}/voice_track`, { method: "POST", body: fd }).then((x) => x.json());
      if (r.error) throw new Error(r.error);
      for (;;) {
        await new Promise((res) => setTimeout(res, 800));
        const j = await api.get(`/api/process/${r.job}`);
        sgBar(bar, j.progress || 0, (j.progress || 0) < 0.1 ? "Готую модуль…" : "Співаю вашим голосом…");
        if (j.status === "done") break;
        if (j.status === "error") throw new Error(j.error || "Не вдалося.");
      }
      bar.hidden = true;
      pushUndo("заспівати моїм голосом");
      mt(t.id).mute = true;
      m.hidden = true;
      await reloadProject();
      toast("Нову доріжку з вашим голосом додано, а оригінал вимкнено. Порівняйте кнопками M.");
    } catch (e) { bar.hidden = true; toast(e.message, true); }
    btn.disabled = false;
  };
}
function sgTrackItems(t) {
  const out = typeof arrTrackItems === "function" ? arrTrackItems(t) : [];
  if (typeof openRegen === "function") out.push(["Переписати доріжку…", () => openRegen({ tid: t.id })]);
  if (t.has_audio && (typeof rgRoleOf !== "function" || rgRoleOf(t) === "vocals")) out.push(["Заспівати моїм голосом…", () => openMyVoice(t)]);
  if (t.has_audio) {
    out.push(["Точні ноти фортепіано (з педаллю)…", () => sgPianoNotes(t)]);
  }
  if (t.has_audio && t.is_drums && !t.drum_part) out.push(["Розкласти ударні на окремі доріжки…", () => sgSplitDrums(t)]);
  return out;
}
async function sgSplitDrums(t) {
  const m = sgModal("sg-drsplit", "Розкласти ударні на доріжки", `<p>${escapeHtml(tr("Доріжка"))} «${escapeHtml(t.name)}» ${escapeHtml(tr("розкладеться на окремі аудіодоріжки: бочка, малий барабан, томи, хай-хет і тарілки. Для кожної одразу будуть ноти ударних. Оригінальна доріжка залишиться, але звук у неї буде вимкнено, щоб ударні не звучали двічі."))}</p>
    <p class="muted small">${escapeHtml(tr("Потрібен модуль «Точні барабани». На процесорі пісня на 3 хвилини розкладається приблизно 2–5 хвилин."))}</p>
    <div id="sgd-bar" hidden></div><div class="row-end"><button class="btn primary" id="sgd-go">${escapeHtml(tr("Розкласти"))}</button></div>`);
  $("#sgd-go", m).onclick = async () => {
    const btn = $("#sgd-go", m), bar = $("#sgd-bar", m);
    btn.disabled = true;
    try {
      stopPlay();
      await flushMix();
      const r = await sgJob(`/api/project/${S.pid}/split_drums`, { tid: t.id, base: baseId(t), source: mt(t.id).source }, (f) => sgBar(bar, f, "Розкладаю ударні…"));
      await reloadProject();
      mt(t.id).mute = true;
      if (typeof flushMix === "function") await flushMix(); else saveMix();
      draw();
      m.hidden = true;
      toast(`${tr("Готово")}: ${r.tracks.map((x) => tr(x.name)).join(", ")}. ${tr("Звук оригінальної доріжки вимкнено.")}`);
    } catch (e) { toast(e.message, true); bar.hidden = true; }
    btn.disabled = false;
  };
}
(function sgMenus() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([null, ["Модуль пісень: кавер, наспів, вокал…", () => openSongStudio({ task: "cover" })],
    ["Акомпанемент до мелодії…", needProject(openAccomp)], ["Відшліфована версія…", needProject(openPolish)], ["Автозведення вокалу", needProject(vocalAutoMix)], ["Перевірити на збіги з відомими мелодіями", needProject(checkOriginal)], ["Порадник продюсера…", needProject(openProducer)], ["Жанр, настрій та інструменти…", needProject(openTagger)], ["Пошук звуків за описом…", () => openSoundSearch()]]);
  const file = MENUS["Файл"];
  MENUS["Файл"] = () => { const a = file(); a.splice(1, 0, ["Створити музику…", () => homeFocus()]); return a; };
  const b = document.getElementById("mode-song");
  if (b) b.addEventListener("click", () => homeFocus());
})();
