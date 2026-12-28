"use strict";
const SING = { job: null };
const SING_VOICES = [["Жіночий", "expressive female lead vocals, clear diction"], ["Чоловічий", "expressive male lead vocals, clear diction"], ["Дует", "duet, male and female vocals"], ["Реп", "male rap vocals, tight rhythmic flow"], ["Ніжний", "soft intimate breathy female vocals"], ["Низький чоловічий", "deep low male vocals, warm baritone"], ["Дзвінкий дівочий", "bright youthful female pop vocals, clear high tone"], ["Глибокий жіночий", "rich low female vocals, warm alto, soulful"], ["Хрипкий чоловічий", "raspy gritty male vocals, emotional"], ["М'який чоловічий", "soft gentle male vocals, airy tenor"], ["Жіночий реп", "female rap vocals, confident flow"], ["Мелодійний реп", "melodic male rap vocals, autotune, half sung"], ["Рок", "powerful rock vocals, strong belting"], ["Хор", "lush choir vocals, many voices"]];
function singText(text) { return String(text || "").replace(/\[[^\]]*\]/g, "").trim(); }
async function openSing() {
  if (!S.pid || !S.B) return toast("Спершу відкрийте проєкт.", true);
  const o = await api.get("/api/song/options").catch(() => ({ ready: false, langs: [] }));
  const st = SGS.sing = Object.assign({ lyrics: "", voice: SING_VOICES[UIP.singStyle] ? UIP.singStyle : 0, lang: "uk", takes: 0 }, SGS.sing || {});
  if (!st.lyrics && S.mix && S.mix.lyrics) st.lyrics = typeof S.mix.lyrics === "string" ? S.mix.lyrics : "";
  const gpu = o.device && o.device.recommended && o.device.recommended !== "eco", tk = st.takes || (gpu ? 2 : 1);
  const m = sgModal("sing-modal", tr("Заспівати мій текст"), `
    <p class="muted small">${escapeHtml(tr("Вставте текст і виберіть голос. Програма заспіває його під цей проєкт і покладе голос окремою доріжкою. Ноти й інструменти не зміняться, лише трохи звільниться місце для голосу."))}</p>
    ${o.ready ? "" : `<div class="sg-warn">${escapeHtml(tr("Для співу потрібен модуль «Створення пісень». Його треба встановити один раз."))} <button class="btn sm primary" id="sn-set">${escapeHtml(tr("Встановити"))}</button></div>`}
    <label>${escapeHtml(tr("Текст пісні"))}<textarea id="sn-text" rows="10" placeholder="${escapeHtml(tr("Розділяйте куплети й приспів порожнім рядком. Приспів, який повторюється, достатньо написати один раз."))}">${escapeHtml(st.lyrics)}</textarea></label>
    <div class="sg-row"><button class="btn sm ghost" id="sn-write" ${o.plan_ready ? "" : "hidden"}>${escapeHtml(tr("Скласти текст за мене"))}</button><span class="muted small" id="sn-info"></span></div>
    <div class="sg-chips" role="radiogroup" aria-label="${escapeHtml(tr("Голос"))}"><span class="muted small">${escapeHtml(tr("Голос"))}</span>${SING_VOICES.map((v, i) => `<button class="chip ${i === st.voice ? "on" : ""}" data-sv="${i}" role="radio" aria-checked="${i === st.voice}">${escapeHtml(tr(v[0]))}</button>`).join("")}</div>
    <div class="sg-chips" id="sn-vox"></div><div id="sn-voxneed"></div>
    <div class="sg-row"><label>${escapeHtml(tr("Мова співу"))} <select id="sn-lang">${(o.langs || []).map(([k, n]) => `<option value="${k}" ${st.lang === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("")}</select></label>
      <label data-hint="${escapeHtml(tr("Програма заспіває кілька разів і залишить спробу, яка найточніше лягає в акорди й частини пісні. Кожна спроба займає стільки ж часу"))}">${escapeHtml(tr("Спроб"))} <select id="sn-takes">${[1, 2, 3].map((n) => `<option ${n === tk ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
    <div id="sn-bar" hidden></div>
    <div class="row-end"><button class="btn sm ghost" id="sn-more">${escapeHtml(tr("Докладні налаштування…"))}</button><button class="btn ghost" id="sn-stop" hidden>${escapeHtml(tr("Скасувати"))}</button><button class="btn primary" id="sn-go" ${o.ready ? "" : "disabled"}>${escapeHtml(tr("Заспівати"))}</button></div>`, "arr-card");
  const ta = $("#sn-text", m), bar = $("#sn-bar", m), go = $("#sn-go", m), stop = $("#sn-stop", m);
  const info = () => {
    const parts = singText(ta.value).split(/\n\s*\n/).filter((x) => x.trim()).length, lines = singText(ta.value).split("\n").filter((x) => x.trim()).length;
    const slots = (typeof secList === "function" ? secList() : []).filter((s) => /verse|chorus|drop|bridge|hook/.test(s.kind || "")).length;
    $("#sn-info", m).textContent = lines ? `${tr("Рядків")}: ${lines}, ${tr("частин")}: ${parts}. ${tr("Частин зі співом у пісні")}: ${slots}.${parts > slots + 1 ? " " + tr("Тексту забагато для цієї тривалості: частина рядків звучатиме швидко. Скоротіть текст або зробіть пісню довшою.") : ""}` : "";
  };
  ta.oninput = info;
  info();
  const saved = () => {
    const box = $("#sn-vox", m), cur = VOX.list.some((v) => v.id === UIP.voxId) ? UIP.voxId : "";
    box.innerHTML = `<span class="muted small">${escapeHtml(tr("Мої голоси"))}</span>${VOX.list.map((v) => `<button class="chip ${cur === v.id ? "on" : ""}" data-vx="${escapeHtml(v.id)}" data-notr>${escapeHtml(v.name)}</button>`).join("")}<button class="chip" data-vxall>${escapeHtml(tr(VOX.list.length ? "Прослухати й додати…" : "Додати голос…"))}</button>`;
    $("#sn-voxneed", m).innerHTML = cur ? voxNeed() : "";
    voxSetBind(m);
    $$("[data-sv]", m).forEach((x) => { const on = !cur && +x.dataset.sv === st.voice; x.classList.toggle("on", on); x.setAttribute("aria-checked", on); });
    $$("[data-vx]", box).forEach((b) => { b.onclick = () => { UIP.voxId = cur === b.dataset.vx ? "" : b.dataset.vx; saveUI(); saved(); }; });
    $("[data-vxall]", box).onclick = () => { keep(); m.hidden = true; openVoices({ pick: () => openSing() }); };
  };
  const keep = () => { Object.assign(st, { lyrics: ta.value.trim(), lang: $("#sn-lang", m).value || "uk", takes: +$("#sn-takes", m).value }); if (S.mix) { S.mix.lyrics = st.lyrics; saveMix(); } };
  $$("[data-sv]", m).forEach((b) => b.onclick = () => { st.voice = UIP.singStyle = +b.dataset.sv; UIP.voxId = ""; saveUI(); saved(); $$("[data-sv]", m).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", x === b); }); });
  voxLoad(S.pid).then(() => { if (!m.hidden) saved(); });
  if ($("#sn-set", m)) $("#sn-set", m).onclick = () => { m.hidden = true; openSettings("extra"); };
  $("#sn-more", m).onclick = () => { keep(); SGS.vocal = Object.assign(SGS.vocal || {}, { lyrics: st.lyrics }); m.hidden = true; openArrVocal(); };
  stop.onclick = () => { if (SING.job) api.post(`/api/process/${SING.job}/cancel`, {}).catch(() => {}); stop.disabled = true; };
  $("#sn-write", m).onclick = async () => {
    const q = singText(ta.value).slice(0, 200) || `${S.B.project.title || ""}, ${(S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.genre_name) || ""}`;
    $("#sn-write", m).disabled = true;
    try {
      const r = await sgJob("/api/song/plan", { query: q, instrumental: false, duration: Math.min(240, Math.round(arrEnd() * period())), lang: $("#sn-lang", m).value || "uk", seed: Math.floor(Math.random() * 1e9) }, (f) => sgBar(bar, f, "Пишу текст…"));
      if (!r.lyrics) throw new Error(tr("Не вдалося скласти текст. Спробуйте ще раз — щоразу виходить новий варіант."));
      ta.value = r.lyrics;
      info();
    } catch (e) { toast(e.message, true); }
    bar.hidden = true;
    $("#sn-write", m).disabled = false;
  };
  go.onclick = async () => {
    keep();
    if (singText(st.lyrics).length < 12) return toast(tr("Напишіть хоча б один куплет."), true);
    go.disabled = true;
    try {
      const j = await singRun(st, (f, t) => sgBar(bar, f, t), () => { stop.hidden = false; stop.disabled = false; });
      m.hidden = true;
      await singPlace(j);
    } catch (e) { toast(e.message, true); }
    bar.hidden = true;
    stop.hidden = true;
    go.disabled = false;
  };
}
async function singRun(st, step, started) {
  await voxLoad(S.pid);
  const mine = VOX.list.find((v) => v.id === UIP.voxId) || null;
  const who = mine ? SING_VOICES[mine.high ? 0 : 1][1] : SING_VOICES[st.voice][1];
  step(0.01, "Готую музику проєкту для співу…");
  const end = Math.max(4, S.B.end_beat || arrEnd());
  const vox = new Set(tracksAll().filter((t) => t.kind === "vocals" || (S.mix.clones || []).some((c) => c.id === t.id && c.auto)).map((t) => t.id));
  const buf = await renderMixQuick(S.mix.master.fx, 0, end, vox.size ? (t) => !vox.has(t.id) && !mt(t.id).mute : null);
  const up = await sgVoiceUpload(DSP.encodeWav(buf), "arrangement.wav");
  const style = arrVocalStyle({}).prompt.replace(/\b(male|female)\b[^,]*vocals?[^,]*,?\s*/gi, "");
  const mood = S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.mood === "dark" ? ", dark mood" : "";
  const r = await api.post(`/api/project/${S.pid}/arrange/vocal`, { src_id: up.id, voice_id: mine ? mine.id : undefined, voice_steps: typeof perfSuggest === "function" && perfSuggest() === "light" ? 10 : 25, name: mine ? `${tr("Вокал")} — ${mine.name}` : tr("Вокал"), prompt: `${who}, ${style}${mood}, studio quality lead vocal`, lyrics: st.lyrics, lang: st.lang, strength: 0.6, steps: 12, takes: st.takes || 1, tier: sgTierPick() || null });
  if (r.error) throw new Error(tr(r.error));
  SING.job = r.job;
  if (started) started();
  for (;;) {
    await new Promise((x) => setTimeout(x, 800));
    const j = await api.get(`/api/process/${r.job}`);
    step(j.progress || 0, j.stage || "Співаю…");
    if (j.status === "done") return j.result;
    if (j.status === "cancelled") throw new Error(tr("Скасовано."));
    if (j.status === "error") throw new Error(j.error || tr("Не вдалося."));
  }
}
async function singPlace(res) {
  const lead = (S.mix.gens || []).find((g) => g.arr && g.arr.role === "lead"), was = lead ? { mute: !!mt(lead.id).mute, vol: mt(lead.id).vol || 0 } : null;
  pushUndo(tr("вокал аудіодоріжкою"));
  await reloadProject();
  const t = tracksAll().find((x) => x.id === res.track) || tracksAll().filter((x) => x.recorded && x.kind === "vocals").pop();
  if (t) voxRetire(tracksAll().filter((x) => x.id !== t.id && x.recorded && x.kind === "vocals" && !(S.mix.clones || []).some((c) => c.id === x.id)).map((x) => x.id));
  if (t) { S.sel = t.id; }
  await vocalAutoMix();
  if (lead && was && !was.mute) { mt(lead.id).mute = false; mt(lead.id).vol = Math.max(-40, was.vol - 4); }
  saveMix();
  if (typeof flushMix === "function") await flushMix().catch(() => {});
  draw();
  const fit = res.score ? Math.round(100 * res.score.fit) : 0;
  toast(`${tr("Вокал готовий і лежить окремою доріжкою. Ноти музики не змінилися")}.${fit ? ` ${tr("Влучність у ноти")}: ${fit}%.` : ""} ${tr("Не подобається голос чи подача — заспівайте ще раз: попередня спроба лишиться вимкненою.")}`, false, t && !VOX.list.some((v) => v.id === UIP.voxId) ? [tr("Запам'ятати голос"), () => voxSaveTrack(t)] : undefined);
}
(function singInit() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Заспівати мій текст…", needProject(() => openSing())]]);
})();
