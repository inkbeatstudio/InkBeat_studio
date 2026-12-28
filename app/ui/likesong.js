"use strict";
const LIKE = { file: null, pid: null, name: "", tone: null, id: "" };
const LIKE_EXT = ".mp3,.wav,.flac,.ogg,.opus,.m4a,.aac,.mp4,.webm,.aif,.aiff,.wma,.mov,.mkv";
const LIKE_PLAIN = /\.(mp3|wav|flac|ogg|aif|aiff)$/i;
function likeKey(f) { return `${f.name}|${f.size}|${f.lastModified || 0}`; }
async function likeDecode(file) {
  const ctx = new OfflineAudioContext(2, 128, 44100);
  return ctx.decodeAudioData(await file.arrayBuffer());
}
async function likePick(file) {
  if (!file) return;
  Object.assign(LIKE, { file, pid: null, name: file.name.replace(/\.[^.]+$/, ""), tone: null, id: likeKey(file) });
  likeRender();
}
function likeRender() {
  const box = $("#hm-like");
  if (!box) return;
  if (!LIKE.file) { box.innerHTML = ""; box.hidden = true; return; }
  box.hidden = false;
  box.innerHTML = `<span>${escapeHtml(tr("Зразок"))}: <b data-notr>${escapeHtml(LIKE.name)}</b></span><span class="muted">${escapeHtml(tr("Натисніть «Створити»: програма послухає пісню й напише нову в такому стилі. Мелодія буде своя."))}</span><button class="btn sm ghost" id="hm-like-x">${escapeHtml(tr("Прибрати зразок"))}</button>`;
  $("#hm-like-x", box).onclick = () => { LIKE.file = null; likeRender(); };
}
async function likeAnalyze(step, onJob) {
  UIP.likeSeen = UIP.likeSeen || {};
  const known = UIP.likeSeen[LIKE.id];
  let buf = null;
  try { buf = await likeDecode(LIKE.file); } catch (e) { buf = null; }
  if (buf) {
    if (buf.duration < 20) throw new Error(tr("Зразок закороткий: потрібно хоча б 20 секунд музики."));
    try {
      const part = arrRefWindow(buf), lufs = lufsOf(part);
      if (Number.isFinite(lufs) && lufs > -60) LIKE.tone = { name: LIKE.name, curve: thirdOctave(part, 30), lufs, clean: Math.min(ARG_REF_LOUD, lufs) };
    } catch (e) { console.warn(e); }
  }
  if (known) {
    const r = await api.get(`/api/arrange/reference/${encodeURIComponent(known)}`).catch(() => null);
    if (r && !r.error) return { pid: known, info: r };
  }
  const fd = new FormData();
  if (buf && !LIKE_PLAIN.test(LIKE.file.name)) fd.append("files", DSP.encodeWav(buf), LIKE.name + ".wav");
  else fd.append("files", LIKE.file, LIKE.file.name);
  fd.append("mode", "mix");
  fd.append("model", S.model || "best");
  fd.append("title", LIKE.name);
  step(0.01, "Передаю пісню-зразок…");
  const j = await fetch("/api/upload", { method: "POST", body: fd }).then((x) => x.json()).catch(() => ({ error: "Не вдалося передати файл." }));
  if (j.error) throw new Error(tr(j.error));
  for (;;) {
    await new Promise((x) => setTimeout(x, 800));
    if (HMJ.stop) { await api.post(`/api/job/${j.job_id}/cancel`, {}).catch(() => {}); throw new Error(tr("Створення скасовано.")); }
    const s = await api.get(`/api/job/${j.job_id}`);
    if (s.status === "error") throw new Error(s.error || tr("Не вдалося прослухати пісню-зразок. Спробуйте інший файл або збережіть його як MP3."));
    if (s.status === "cancelled") throw new Error(tr("Створення скасовано."));
    step(0.02 + 0.93 * (s.progress || 0), s.stage || "Слухаю пісню-зразок…");
    if (s.status === "done") {
      const info = await api.get(`/api/arrange/reference/${encodeURIComponent(s.project_id)}`);
      if (info.error) throw new Error(info.error);
      UIP.likeSeen = Object.fromEntries([...Object.entries(UIP.likeSeen), [LIKE.id, s.project_id]].slice(-30));
      saveUI();
      return { pid: s.project_id, info };
    }
  }
}
async function homeFromLike(req, show) {
  const got = await likeAnalyze((f, t) => show(0.7 * f, t), null);
  const i = got.info;
  const know = await api.post("/api/arrange/understand", { prompt: req.prompt || "", preset: req.soft_preset ? null : req.preset || null }).catch(() => ({}));
  show(0.72, `${tr("Почув")}: ${Math.round(i.bpm)} BPM, ${tr(i.genres && i.genres[0] ? i.genres[0].name : "")}`);
  const body = { pid: got.pid, prompt: req.prompt || "", genre: know.genre_id || (i.genres && i.genres[0] ? i.genres[0].id : null), keep_tempo: true, keep_key: true, keep_chords: true, keep_drums: true, keep_bass: true, keep_feel: true, melody: true,
    match_sounds: true, quality: req.quality };
  const res = await sgJob("/api/arrange/reference", body, (f, j) => show(0.73 + 0.26 * f, (j && j.stage) || "Пишу нову пісню в цьому стилі…"), (id) => { HMJ.job = id; });
  return res.projects[0];
}
async function likeTone() {
  if (!LIKE.tone || typeof arrMixRef !== "function") return;
  try { await arrMixRef({ ref: LIKE.tone, amount: 0.45 }); if (typeof flushMix === "function") await flushMix(); } catch (e) { console.warn(e); }
}
(function likeInit() {
  const place = () => {
    const go = $("#hm .hm-go");
    if (!go || $("#hm-like-add")) return;
    const b = document.createElement("button");
    b.id = "hm-like-add";
    b.className = "btn ghost";
    b.textContent = tr("За піснею-зразком…");
    b.dataset.hint = tr("Додайте готову пісню будь-якого виконавця: MP3, WAV, FLAC, M4A, OGG або відео. Програма послухає її й створить нову пісню в такому стилі. Можна просто перетягнути файл на поле опису");
    const inp = document.createElement("input");
    inp.type = "file";
    inp.id = "hm-like-file";
    inp.hidden = true;
    inp.accept = "audio/*,video/*," + LIKE_EXT;
    const line = document.createElement("div");
    line.id = "hm-like";
    line.className = "hm-like small";
    line.hidden = true;
    go.insertBefore(b, go.children[1] || null);
    go.after(line);
    line.after(inp);
    b.onclick = () => inp.click();
    inp.onchange = () => { likePick(inp.files[0]); inp.value = ""; };
    const zone = $("#hm-q");
    for (const ev of ["dragenter", "dragover"]) zone.addEventListener(ev, (e) => { if ([...(e.dataTransfer ? e.dataTransfer.types : [])].includes("Files")) { e.preventDefault(); zone.classList.add("over"); } });
    for (const ev of ["dragleave", "drop"]) zone.addEventListener(ev, () => zone.classList.remove("over"));
    zone.addEventListener("drop", (e) => { const f = e.dataTransfer && e.dataTransfer.files[0]; if (f) { e.preventDefault(); likePick(f); } });
  };
  place();
  if (typeof homeBuild === "function") { const _b = homeBuild; homeBuild = function() { const r = _b.apply(this, arguments); place(); likeRender(); return r; }; }
})();
