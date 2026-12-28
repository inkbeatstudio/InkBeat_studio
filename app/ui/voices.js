"use strict";
const VOX = { list: [], ready: false, sung: [], audio: null, playing: "" };
async function voxLoad(pid) {
  const r = await api.get("/api/voices" + (pid ? `?pid=${encodeURIComponent(pid)}` : "")).catch(() => null);
  if (r && r.voices) Object.assign(VOX, { list: r.voices, ready: !!(r.module && r.module.ready), sung: r.sung || [] });
  return VOX;
}
function voxHush() {
  if (VOX.audio) { VOX.audio.pause(); VOX.audio = null; }
  VOX.playing = "";
  $$("[data-vplay]").forEach((b) => { b.textContent = "▶"; });
}
function voxPlay(id) {
  const same = VOX.playing === id;
  voxHush();
  if (same) return;
  VOX.playing = id;
  VOX.audio = new Audio(`/api/voices/${encodeURIComponent(id)}/audio`);
  VOX.audio.onended = voxHush;
  $$(`[data-vplay="${id}"]`).forEach((b) => { b.textContent = "❚❚"; });
  VOX.audio.play().catch((e) => { voxHush(); toast(e.message, true); });
}
function voxRow(v, on, pick) {
  return `<div class="idea ${on ? "on" : ""}" data-vrow="${escapeHtml(v.id)}"><button class="btn" data-vplay="${escapeHtml(v.id)}" aria-label="${escapeHtml(tr("Слухати"))}">▶</button>
    <div class="idea-t"><b data-notr>${escapeHtml(v.name)}</b><div class="muted small">${escapeHtml([tr(v.high ? "вищий голос" : "нижчий голос"), tr(v.kind === "made" ? "створений програмою" : "записаний"), `${Math.round(v.seconds)} ${tr("с")}`].join(" · "))}</div></div>
    <button class="btn ghost sm" data-vren="${escapeHtml(v.id)}">${escapeHtml(tr("Назвати"))}</button><button class="btn ghost sm" data-vdel="${escapeHtml(v.id)}">${escapeHtml(tr("Видалити"))}</button>
    ${pick ? `<button class="btn ${on ? "" : "primary"}" data-vpick="${escapeHtml(v.id)}">${escapeHtml(tr(on ? "Вибрано" : "Вибрати"))}</button>` : ""}</div>`;
}
function voxBind(box, redraw, pick) {
  $$("[data-vplay]", box).forEach((b) => { b.onclick = () => voxPlay(b.dataset.vplay); });
  $$("[data-vren]", box).forEach((b) => { b.onclick = async () => {
    const v = VOX.list.find((x) => x.id === b.dataset.vren), n = await inkPrompt(tr("Як назвати голос?"), v ? v.name : "");
    if (!n) return;
    const r = await api.post(`/api/voices/${b.dataset.vren}`, { name: n }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(tr(r.error), true);
    VOX.list = r.voices;
    redraw();
  }; });
  $$("[data-vdel]", box).forEach((b) => { b.onclick = async () => {
    const v = VOX.list.find((x) => x.id === b.dataset.vdel);
    if (!v || !(await inkConfirm(tr("Видалити голос"), `<p>«${escapeHtml(v.name)}»</p>`, tr("Видалити"), true))) return;
    voxHush();
    const r = await api.post(`/api/voices/${v.id}`, { remove: true }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(tr(r.error), true);
    VOX.list = r.voices;
    if (UIP.voxId === v.id) { UIP.voxId = ""; saveUI(); }
    redraw();
  }; });
  $$("[data-vpick]", box).forEach((b) => { b.onclick = () => { voxHush(); pick(b.dataset.vpick); }; });
}
async function voxSaveTrack(t) {
  await voxLoad(S.pid);
  const made = VOX.sung.includes(t.id);
  const m = careModalBox("vox-save", tr("Зберегти цей голос"), `<p class="muted">${escapeHtml(tr("Програма запам'ятає тембр голосу з цієї доріжки. Потім ним можна співати інші пісні або замінювати голос у готовому вокалі."))}</p>
    <label>${escapeHtml(tr("Назва голосу"))} <input id="vx-name" maxlength="40" value="${escapeHtml(`${tr("Голос")} ${VOX.list.length + 1}`)}"></label>
    ${made ? "" : `<label class="chk"><input type="checkbox" id="vx-ok"> ${escapeHtml(tr("Це мій голос або власник голосу дав згоду на його використання"))}</label>`}
    <p class="small" id="vx-st"></p><div class="row-end"><button class="btn primary" id="vx-go">${escapeHtml(tr("Зберегти голос"))}</button></div>`);
  $("#vx-go", m).onclick = async () => {
    if (!made && !$("#vx-ok", m).checked) return toast(tr("Підтвердьте, що це ваш голос або що власник голосу дав згоду."), true);
    const fd = new FormData();
    fd.append("pid", S.pid);
    fd.append("track", t.id);
    fd.append("name", $("#vx-name", m).value);
    if (!made) fd.append("consent", "1");
    $("#vx-go", m).disabled = true;
    try {
      await voxJob(fd, (s) => { $("#vx-st", m).textContent = s; });
      m.hidden = true;
      toast(tr("Голос збережено. Вибрати його можна у вікні «Заспівати мій текст»."));
    } catch (e) { toast(tr(e.message), true); $("#vx-go", m).disabled = false; }
  };
}
async function voxJob(fd, say) {
  const r = await fetch("/api/voices", { method: "POST", body: fd }).then((x) => x.json()).catch(() => ({ error: "Не вдалося передати запис." }));
  if (r.error) throw new Error(r.error);
  for (;;) {
    await new Promise((x) => setTimeout(x, 400));
    const j = await api.get(`/api/process/${r.job}`);
    say(`${tr(j.stage || "Зберігаю голос…")} ${Math.round((j.progress || 0) * 100)}%`);
    if (j.status === "done") { await voxLoad(S.pid); return j.result.voice; }
    if (j.status === "error") throw new Error(j.error || "Не вдалося.");
    if (j.status === "cancelled") throw new Error("Скасовано.");
  }
}
function voxAddBox(m, done) {
  const box = $("#vx-new", m), st = {};
  box.innerHTML = `<details><summary>${escapeHtml(tr("Додати голос із запису"))}</summary>${sgVoiceHtml()}
    <label class="chk"><input type="checkbox" id="vx-split"> ${escapeHtml(tr("У записі є музика: спершу відділити голос"))}</label>
    <label class="chk"><input type="checkbox" id="vx-own"> ${escapeHtml(tr("Це мій голос або власник голосу дав згоду на його використання"))}</label>
    <div class="row"><input id="vx-nn" maxlength="40" placeholder="${escapeHtml(tr("Назва голосу"))}"><button class="btn" id="vx-add">${escapeHtml(tr("Зберегти голос"))}</button><span class="small" id="vx-as"></span></div></details>`;
  $("#sgv-box", box).hidden = false;
  $(".sg-hum-tip", box).hidden = true;
  sgVoiceBox(st, box);
  $("#vx-add", box).onclick = async () => {
    if (!(st.voice && st.voice.id)) return toast(tr("Запишіть 15–30 секунд співу або виберіть файл."), true);
    if (!$("#vx-own", box).checked) return toast(tr("Підтвердьте, що це ваш голос або що власник голосу дав згоду."), true);
    const fd = new FormData();
    fd.append("ref_id", st.voice.id);
    fd.append("consent", "1");
    fd.append("name", $("#vx-nn", box).value || tr("Мій голос"));
    if ($("#vx-split", box).checked) fd.append("split", "1");
    $("#vx-add", box).disabled = true;
    try { const v = await voxJob(fd, (s) => { $("#vx-as", box).textContent = s; }); done(v); } catch (e) { toast(tr(e.message), true); $("#vx-add", box).disabled = false; }
  };
}
function voxNeed() {
  return VOX.ready ? "" : `<div class="sg-warn soft">${escapeHtml(tr("Щоб голос звучав точно як збережений, потрібен безкоштовний модуль «Мій голос» (≈ 2,6 ГБ). Без нього програма лише наблизить тембр."))} <button class="btn ghost sm" data-voxset>${escapeHtml(tr("Встановити"))}</button></div>`;
}
function voxSetBind(m) {
  const b = $("[data-voxset]", m);
  if (b) b.onclick = () => { m.hidden = true; openSettings("extra"); };
}
async function openVoices(o = {}) {
  await voxLoad(S.pid);
  const t = o.track || null;
  const m = careModalBox("vox-modal", t ? `${tr("Змінити голос")}: ${t.name}` : tr("Мої голоси"), `<p class="muted">${escapeHtml(tr(t ? "Мелодія, слова й ритм лишаться, зміниться лише голос. Нова доріжка додасться поруч, стара вимкнеться." : "Збережені голоси можна використовувати в будь-якій пісні: усі пісні одним голосом або кожну іншим."))}</p>
    ${voxNeed()}<div class="ideas" id="vx-list"></div><div id="vx-new"></div><p class="small" id="vx-pr" aria-live="polite"></p>`);
  voxSetBind(m);
  const draw = () => {
    $("#vx-list", m).innerHTML = VOX.list.length ? VOX.list.map((v) => voxRow(v, !t && UIP.voxId === v.id, true)).join("") : `<p class="muted small">${escapeHtml(tr("Ще немає збережених голосів. Заспівайте текст у проєкті й натисніть у меню вокальної доріжки «Зберегти цей голос» або додайте запис нижче."))}</p>`;
    voxBind(m, draw, async (id) => {
      if (!t) { UIP.voxId = UIP.voxId === id ? "" : id; saveUI(); if (o.pick) { m.hidden = true; return o.pick(id); } return draw(); }
      await voxSwap(t, id, m);
    });
  };
  draw();
  voxAddBox(m, () => { draw(); voxAddBox(m, draw); });
}
function voxRetire(ids) {
  for (const id of ids) mt(id).mute = true;
  vmDrop(new Set(ids.map((id) => { const t = findT(id); return t ? baseId(t) : id; })));
  rebuildStrips();
  saveMix();
}
async function voxSwap(t, id, m) {
  if (!VOX.ready) return toast(tr("Щоб змінити голос готової доріжки, встановіть модуль «Мій голос»: «Налаштування» → «Додаткові модулі»."), true);
  const pr = $("#vx-pr", m), v = VOX.list.find((x) => x.id === id);
  $$("[data-vpick]", m).forEach((b) => { b.disabled = true; });
  try {
    pr.textContent = tr("Готую доріжку…");
    stopPlay();
    await flushMix();
    const buf = await renderMixQuick([], 0, arrEnd(), (x) => x.id === t.id);
    if (!buf || buf.length < buf.sampleRate) throw new Error("Доріжка порожня або закоротка.");
    const fd = new FormData();
    fd.append("file", DSP.encodeWav(buf), "track.wav");
    fd.append("voice_id", id);
    fd.append("steps", String(typeof perfSuggest === "function" && perfSuggest() === "light" ? 10 : 25));
    fd.append("start", String(-S.B.timing.pad));
    fd.append("name", `${t.name.split(" — ")[0]} — ${v ? v.name : ""}`.slice(0, 60));
    const r = await fetch(`/api/project/${S.pid}/voice_track`, { method: "POST", body: fd }).then((x) => x.json());
    if (r.error) throw new Error(r.error);
    for (;;) {
      await new Promise((x) => setTimeout(x, 800));
      const j = await api.get(`/api/process/${r.job}`);
      pr.textContent = `${tr("Співаю вибраним голосом…")} ${Math.round((j.progress || 0) * 100)}%`;
      if (j.status === "done") break;
      if (j.status === "error") throw new Error(j.error || "Не вдалося.");
      if (j.status === "cancelled") throw new Error("Скасовано.");
    }
    pushUndo(tr("змінити голос"));
    m.hidden = true;
    await reloadProject();
    voxRetire([t.id]);
    const fresh = tracksAll().filter((x) => x.recorded && x.kind === "vocals" && !(S.mix.clones || []).some((c) => c.id === x.id)).pop();
    if (fresh) { S.sel = fresh.id; await vocalAutoMix(); saveMix(); draw(); }
    toast(tr("Голос змінено. Стара доріжка лишилася вимкненою, порівняйте їх кнопками M."));
  } catch (e) { toast(tr(e.message), true); }
  pr.textContent = "";
  $$("[data-vpick]", m).forEach((b) => { b.disabled = false; });
}
(function voicesInit() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Мої голоси…", () => openVoices()]]);
  const items = sgTrackItems;
  sgTrackItems = function(t) {
    const out = items(t);
    if (t.has_audio && (typeof rgRoleOf !== "function" || rgRoleOf(t) === "vocals")) out.push(["Змінити голос…", () => openVoices({ track: t })], ["Зберегти цей голос…", () => voxSaveTrack(t)]);
    return out;
  };
})();
