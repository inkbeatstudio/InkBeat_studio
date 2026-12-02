"use strict";
const RG_ROLES = [
  ["drums", "Барабани", 0, ["живі акустичні барабани з брейками", "трап-біт з роллами хетів", "мінімалістичний хаус-біт"]],
  ["bass", "Бас", 33, ["фанковий слеп-бас із пропусками", "глибокий 808 з глайдами", "м'який бас на контрабасі"]],
  ["guitar", "Гітара", 27, ["акустична гітара перебором", "важкі перевантажені рифи", "чиста гітара з дилеєм"]],
  ["piano", "Клавішні", 0, ["ніжне піаніно акордами", "електропіаніно Rhodes", "яскравий поп-синт акордами"]],
  ["strings", "Струнні", 48, ["тепла струнна група в приспіві", "драматичні віолончелі", "піцикато струнних"]],
  ["synth", "Синтезатор", 81, ["повітряний пад на фоні", "яскравий лід-синт з арпеджіо", "темний аналоговий синт"]],
  ["brass", "Духові", 61, ["потужна духова секція", "м'яка труба соло", "саксофон у стилі соул"]],
  ["vocals", "Вокал", 53, ["жіночий вокал, ніжний", "чоловічий вокал, з хрипотою", "бек-вокал і гармонії"]],
  ["other", "Інше", 81, ["етнічна сопілка", "дзвіночки й челеста", "хор на фоні"]],
];
const RG_OF_KIND = { drums: "drums", percussion: "drums", bass: "bass", guitar: "guitar", piano: "piano", keys: "piano", strings: "strings", pad: "synth", synth: "synth", brass: "brass", woodwinds: "brass", vocals: "vocals", backing: "vocals" };
const RG_FAMILY = { bass: ["bass"], piano: ["piano"], guitar: ["guitar"], strings: ["strings"], synth: ["synth", "pad"], brass: ["brass", "woodwinds"], other: ["other", "woodwinds"] };
const RG_KIND = { bass: "bass", piano: "piano", guitar: "guitar", strings: "strings", synth: "synth", brass: "brass", other: "other" };
function rgRoleOf(t) {
  if (!t) return "synth";
  if (t.is_drums) return "drums";
  return RG_OF_KIND[t.kind] || RG_OF_KIND[t.role] || "other";
}
function rgRole(k) { return RG_ROLES.find((r) => r[0] === k) || RG_ROLES[RG_ROLES.length - 1]; }
async function openRegen(opts = {}) {
  if (!S.B || !S.pid) return toast("Спершу відкрийте проєкт.", true);
  const t = opts.tid ? tracksAll().find((x) => x.id === opts.tid) : null;
  const o = await api.get("/api/song/options").catch(() => ({ ready: false }));
  const loop = S.loop && S.loop.on;
  const st = Object.assign({ role: rgRoleOf(t), method: "audio", strength: 0.6, scope: loop ? "loop" : "all", tier: sgTierPick() || (o.device && o.device.recommended) || "eco" }, openRegen.last || {}, opts.tid ? { role: rgRoleOf(t) } : {});
  const title = t ? `${tr("Перегенерувати доріжку")} «${escapeHtml(t.name)}»` : tr("Нова доріжка з описом");
  const dv = o.device;
  const m = sgModal("rg-modal", title, `
    <p class="muted">${t ? tr("InkBeat прослухає решту пісні (без цієї доріжки) і створить для неї нову партію в тому самому темпі й тональності. Стара доріжка лишиться в проєкті вимкненою — її можна повернути або видалити.") : tr("InkBeat прослухає пісню і допише нову доріжку в тому самому темпі й тональності — за вашим описом.")}</p>
    <div class="rg-roles seg" id="rg-role">${RG_ROLES.map(([k, n]) => `<button data-role="${k}">${tr(n)}</button>`).join("")}</div>
    <label>${tr("Опис")} <textarea id="rg-desc" rows="2" maxlength="500" placeholder="${escapeHtml(tr("Наприклад: фанковий слеп-бас із пропусками"))}" data-hint="${escapeHtml(tr("Яким має бути звучання: інструмент, манера гри, настрій. Чим конкретніше, тим краще"))}">${escapeHtml(st.desc || "")}</textarea></label>
    <div class="sg-chips" id="rg-ideas"></div>
    <div class="rg-vocal" hidden><label>${tr("Текст для вокалу")} <textarea id="rg-lyr" rows="4" placeholder="[verse]&#10;…" data-hint="${escapeHtml(tr("Позначки [verse], [chorus] задають структуру. Порожньо — вокал без слів"))}">${escapeHtml(st.lyrics || "")}</textarea></label></div>
    <div class="sg-row">
      <label data-hint="${escapeHtml(tr("Звук — нейромережа створює справжній запис нової партії. Ноти — швидка MIDI-партія, яку можна правити й озвучити будь-яким інструментом"))}">${tr("Спосіб")} <select id="rg-method"><option value="audio">${tr("Звук (нейромережа)")}</option><option value="notes">${tr("Ноти (швидко)")}</option></select></label>
      <label>${tr("Де")} <select id="rg-scope"><option value="all">${tr("Уся пісня")}</option><option value="loop" ${loop ? "" : "disabled"}>${tr("Виділений цикл")}${loop ? "" : ` (${tr("не виділено")})`}</option></select></label>
      <label class="rg-aud" data-hint="${escapeHtml(tr("Праворуч — нова партія точніше тримається гармонії й ритму пісні; ліворуч — більше свободи й несподіванок"))}">${tr("Тримати пісню")} <input type="range" id="rg-str" min="0.3" max="0.85" step="0.05" value="${st.strength}"> <b id="rg-strv"></b></label>
      ${dv ? `<label class="rg-aud">${tr("Режим")} <select id="rg-tier">${SG_TIERS.map(([k, n]) => `<option value="${k}" ${st.tier === k ? "selected" : ""}>${tr(n)}${k === dv.recommended ? ` · ${tr("рекомендовано")}` : dv.tiers[k].status === "risky" ? ` · ${tr("може не потягнути")}` : ""}</option>`).join("")}</select></label>` : ""}
      <label class="rg-aud" data-hint="${escapeHtml(tr("Однаковий номер дає той самий результат. Порожньо — щоразу новий варіант"))}">${tr("Варіант")} <input type="number" id="rg-seed" min="0" placeholder="${escapeHtml(tr("Новий"))}"></label>
    </div>
    <div id="rg-warn" class="sg-warn soft" hidden></div>
    <div id="rg-bar" hidden></div>
    <div class="row-end"><span class="muted small">${tr("Нова доріжка з'явиться окремо — оригінал не зміниться. Усе скасовується Ctrl+Z.")}</span><button class="btn primary" id="rg-go">${t ? tr("Перегенерувати") : tr("Додати доріжку")}</button></div>`, "rg-card");
  const warn = $("#rg-warn", m);
  const refresh = () => {
    $$("#rg-role button", m).forEach((b) => b.classList.toggle("active", b.dataset.role === st.role));
    $("#rg-ideas", m).innerHTML = `<span class="muted small">${tr("Ідеї")}</span>` + rgRole(st.role)[3].map((x) => `<button class="chip" data-rgi="${escapeHtml(tr(x))}">${escapeHtml(tr(x))}</button>`).join("");
    $$("[data-rgi]", m).forEach((b) => b.onclick = () => { $("#rg-desc", m).value = b.dataset.rgi; });
    $(".rg-vocal", m).hidden = !(st.role === "vocals" && st.method === "audio");
    $$(".rg-aud", m).forEach((x) => x.hidden = st.method !== "audio");
    $("#rg-method", m).value = st.method;
    let w = "";
    if (st.method === "audio" && !o.ready) w = tr("Для способу «Звук» потрібен модуль «Генерація пісень» (≈ 6 ГБ): «Налаштування» → «Додаткові модулі». Спосіб «Ноти» працює одразу.");
    else if (st.method === "audio" && dv) w = (o.warns || {})[st.tier] || "";
    if (st.method === "notes" && st.role === "vocals") w = tr("Вокал можна створити лише способом «Звук».");
    warn.hidden = !w;
    warn.textContent = w;
  };
  $$("#rg-role button", m).forEach((b) => b.onclick = () => { st.role = b.dataset.role; refresh(); });
  $("#rg-method", m).onchange = (e) => { st.method = e.target.value; refresh(); };
  $("#rg-scope", m).value = st.scope;
  const strv = () => $("#rg-strv", m).textContent = Math.round(+$("#rg-str", m).value * 100) + "%";
  $("#rg-str", m).oninput = strv; strv();
  if ($("#rg-tier", m)) $("#rg-tier", m).onchange = (e) => { st.tier = e.target.value; refresh(); };
  refresh();
  $("#rg-go", m).onclick = async () => {
    Object.assign(st, { desc: $("#rg-desc", m).value.trim(), lyrics: $("#rg-lyr", m).value, scope: $("#rg-scope", m).value, strength: +$("#rg-str", m).value });
    openRegen.last = { method: st.method, strength: st.strength, tier: st.tier };
    const btn = $("#rg-go", m), bar = $("#rg-bar", m);
    const from = st.scope === "loop" && S.loop && S.loop.on ? S.loop.a : 0;
    const to = st.scope === "loop" && S.loop && S.loop.on ? S.loop.b : arrEnd();
    btn.disabled = true;
    try {
      if (st.method === "notes") await rgNotes(st, t, from, to, bar);
      else await rgAudio(st, t, from, to, bar, o);
      m.hidden = true;
    } catch (e) {
      bar.hidden = true;
      toast(e.message, true);
    }
    btn.disabled = false;
  };
}
async function rgAudio(st, t, from, to, bar, o) {
  if (!o.ready) throw new Error(tr("Потрібен модуль «Генерація пісень»: «Налаштування» → «Додаткові модулі»."));
  if (st.role === "vocals" && !st.lyrics.trim() && !st.desc) throw new Error(tr("Напишіть текст для вокалу або опишіть, яким має бути голос."));
  const secs = (to - from) * period();
  if (secs > 285) throw new Error(tr("Пісня довша за 4:45 — виділіть циклом частину, для якої створити доріжку."));
  if (secs < 5) throw new Error(tr("Фрагмент закороткий: виділіть щонайменше 5 секунд."));
  sgBar(bar, 0.02, tr("Готую звук пісні…"));
  stopPlay();
  await flushMix();
  const buf = await renderMixQuick([], from, to, (x) => !t || x.id !== t.id);
  const blob = new Blob([DSP.encodeWav(buf)], { type: "audio/wav" });
  const fd = new FormData();
  fd.append("file", blob, "context.wav");
  fd.append("role", st.role);
  fd.append("desc", st.desc || "");
  fd.append("lyrics", st.role === "vocals" ? st.lyrics : "");
  fd.append("lang", (S.B.project && S.B.project.lang) || "uk");
  fd.append("style", (S.B.project && S.B.project.style) || "");
  fd.append("bpm", String(Math.round(S.B.timing.bpm)));
  if (S.B.key && S.B.key.name) fd.append("key", S.B.key.name);
  fd.append("strength", String(st.strength));
  fd.append("tier", st.tier || "eco");
  const seed = $("#rg-seed") && $("#rg-seed").value;
  fd.append("seed", seed === "" || seed == null ? String(Math.floor(Math.random() * 1e9)) : String(seed));
  fd.append("start", String(from * period() - S.B.timing.pad));
  fd.append("name", `${tr(rgRole(st.role)[1])} · ${t ? tr("новий варіант") : (st.desc || tr("нова")).slice(0, 30)}`);
  const r = await fetch(`/api/project/${S.pid}/regen_track`, { method: "POST", body: fd }), j = await r.json();
  if (!r.ok || j.error) throw new Error(j.error || tr("Не вдалося"));
  for (;;) {
    await new Promise((res) => setTimeout(res, 800));
    const p = await api.get(`/api/process/${j.job}`);
    const f = p.progress || 0;
    sgBar(bar, f, f < 0.12 ? tr("Завантажую модель…") : f < 0.68 ? tr("Створюю нову партію…") : f < 0.9 ? tr("Виділяю доріжку…") : tr("Додаю в проєкт…"));
    if (p.status === "done") break;
    if (p.status === "error") throw new Error(p.error || tr("Не вдалося"));
  }
  if (t) {
    pushUndo("перегенерувати доріжку");
    mt(t.id).mute = true;
  }
  await reloadProject();
  toast(t ? tr("Нову партію додано окремою доріжкою, а стару вимкнено. Порівняйте кнопками M і видаліть зайве.") : tr("Нову доріжку додано в проєкт."));
}
async function rgNotes(st, t, from, to, bar) {
  if (st.role === "vocals") throw new Error(tr("Вокал можна створити лише способом «Звук»."));
  const accomp = await api.get("/api/modules/extra").then((x) => x.models && x.models.accomp && x.models.accomp.ready).catch(() => false);
  const mel = sgMelodyTracks().filter((x) => !t || x.id !== t.id);
  if (st.role === "drums" || !accomp || !mel.length) {
    if (t) mt(t.id).mute = true;
    document.getElementById("rg-modal").hidden = true;
    openGenerator();
    toast(st.role === "drums" ? tr("Барабани за нотами створює Генератор партій: виберіть стиль і натисніть «Створити доріжку».") : tr("Для нот за мелодією встановіть модуль «Акомпанемент до мелодії». А поки — Генератор партій за акордами пісні."));
    return;
  }
  const src = mel.find((x) => x.kind === "vocals" || x.role === "lead") || mel.sort((a, b) => trackNotes(b).length - trackNotes(a).length)[0];
  const notes = trackNotes(src).filter((n) => n[0] >= from && n[0] < to).map((n) => [n[0], n[1], n[2], n[3] || 90]);
  if (!notes.length) throw new Error(tr("У вибраному фрагменті немає нот мелодії."));
  const program = rgRole(st.role)[2];
  const r = await sgJob(`/api/project/${S.pid}/accomp`, { notes, program: src.program || 0, from_beat: from, to_beat: to }, (f) => sgBar(bar, f, tr("Пишу партію…")));
  const want = RG_FAMILY[st.role] || [];
  const all = (r.parts || []).filter((p) => p.kind !== "drums");
  let parts = all.filter((p) => want.includes(p.kind));
  if (!parts.length) parts = all.slice().sort((a, b) => (b.notes || []).length - (a.notes || []).length).slice(0, 1);
  if (!parts.length) throw new Error(tr("Не вдалося скласти партію. Спробуйте ще раз — щоразу виходить новий варіант."));
  parts = parts.map((p) => Object.assign({}, p, { kind: RG_KIND[st.role] || p.kind, program, name: `${tr(rgRole(st.role)[1])} · ${(st.desc || tr("нова")).slice(0, 30)}` }));
  if (t) {
    pushUndo("перегенерувати доріжку");
    mt(t.id).mute = true;
  }
  sgAddTracks(parts, tr(rgRole(st.role)[1]));
  bar.hidden = true;
  toast(t ? tr("Нову партію додано окремою MIDI-доріжкою, а стару вимкнено.") : tr("Нову MIDI-доріжку додано — її можна правити у вкладці «Ноти»."));
}
(function rgMenus() {
  if (typeof MENUS === "undefined") return;
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([null, ["Додати доріжку з описом…", needProject(() => openRegen())]]);
})();
