"use strict";
const RELKIT = { busy: false, stop: false };
async function rkCover(artist) {
  const has = await fetch(`/api/project/${S.pid}/cover`).then((r) => r.ok).catch(() => false);
  if (has) return;
  COVER.title = S.B.project.title;
  COVER.artist = artist;
  COVER.seed = [...String(S.pid)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 1000003, 7);
  const cv = document.createElement("canvas");
  coverDraw(cv, 3000);
  const blob = await new Promise((r) => cv.toBlob(r, "image/jpeg", 0.92)), fd = new FormData();
  fd.append("file", blob, "cover.jpg");
  const r = await fetch(`/api/project/${S.pid}/cover`, { method: "POST", body: fd });
  if (!r.ok) throw new Error("Не вдалося зберегти обкладинку.");
}
async function rkVideo() {
  const x = bestMoments(30)[0];
  try {
    const p = JSON.parse(localStorage.getItem("inkbeat.video." + S.pid) || "{}");
    p.r0 = x.a;
    p.r1 = x.b;
    localStorage.setItem("inkbeat.video." + S.pid, JSON.stringify(p));
    const g = JSON.parse(localStorage.getItem("inkbeat.video") || "{}");
    Object.assign(g, { fmt: Object.keys(VFMT)[0], all: false, lyrics: !!(S.mix.lyrics || "").trim() });
    if (g.style === "screen") g.style = "studio";
    localStorage.setItem("inkbeat.video", JSON.stringify(g));
  } catch (e) {}
  VS.cover = null;
  await openVideoStudio();
  await vsRecord();
}
function openReleaseKit() {
  if (!S.B || S.view !== "project") return toast("Спершу відкрийте проєкт.", true);
  const vocal = tracksAll().some((t) => VERSIONS.acapella[2](t) && !mt(t.id).mute);
  const m = careModalBox("relkit-modal", tr("Готово до випуску"), `<p class="muted">${escapeHtml(tr("Одна кнопка збере все для публікації: готову пісню, мінус, акапелу, обкладинку й коротке вертикальне відео з найсильнішим моментом."))}</p>
    <label>${escapeHtml(tr("Виконавець"))} <input id="rk-a" value="${escapeHtml(UIP.exArtist || "")}"></label>
    <label class="chk"><input type="checkbox" checked disabled> ${escapeHtml(tr("Пісня: MP3 і WAV"))}</label>
    <label class="chk"><input type="checkbox" id="rk-i" checked> ${escapeHtml(tr(vocal ? "Мінус без голосу" : "Інструментал"))}</label>
    <label class="chk"><input type="checkbox" id="rk-v" ${vocal ? "checked" : "disabled"}> ${escapeHtml(tr("Акапела: лише голос"))}</label>
    <label class="chk"><input type="checkbox" id="rk-c" checked> ${escapeHtml(tr("Обкладинка 3000×3000, якщо її ще немає"))}</label>
    <label class="chk"><input type="checkbox" id="rk-f" checked> ${escapeHtml(tr("Вертикальне відео 30 секунд"))}</label>
    <div class="hm-bar" id="rk-bar" hidden><i></i></div><p class="small" id="rk-st" aria-live="polite"></p>
    <div class="row-end"><button class="btn ghost" id="rk-open" hidden>${escapeHtml(tr("Відкрити папку"))}</button><button class="btn primary" id="rk-go">${escapeHtml(tr("Зібрати все"))}</button></div>`);
  const say = (f, t) => { $("#rk-bar", m).hidden = false; $("#rk-bar i", m).style.width = Math.round(100 * f) + "%"; $("#rk-st", m).textContent = tr(t || ""); };
  $("#rk-open", m).onclick = () => api.post(`/api/project/${S.pid}/open`);
  $("#rk-go", m).onclick = async () => {
    if (RELKIT.busy) return;
    RELKIT.busy = true;
    const go = $("#rk-go", m), artist = $("#rk-a", m).value.trim(), video = $("#rk-f", m).checked, cover = $("#rk-c", m).checked;
    go.disabled = true;
    UIP.exArtist = artist;
    saveUI();
    try {
      stopPlay();
      await flushMix();
      if (cover) { say(0.03, "Малюю обкладинку…"); await rkCover(artist); }
      await renderAll((t, f) => say(0.05 + 0.6 * (f || 0), t || "Зводжу пісню…"));
      if ($("#rk-i", m).checked) { say(0.68, "Записую версію без голосу…"); await renderVersion("instrumental"); }
      if ($("#rk-v", m).checked) { say(0.8, "Записую акапелу…"); await renderVersion("acapella"); }
      say(0.92, "Збираю файли…");
      const meta = { title: S.B.project.title, artist, album: "", year: String(new Date().getFullYear()), genre: (S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.genre_name) || "", isrc: "", comment: "InkBeat", cover: true };
      const r = await api.post(`/api/project/${S.pid}/export`, { use_render: true, mixdown: true, edited: editedMidi(), lang: LANG, daw: { rpp: false, dawproject: false }, meta });
      if (r.error) throw new Error(r.error);
      say(1, "");
      $("#rk-st", m).textContent = `${tr("Файли готові")}: ${r.path}`;
      $("#rk-open", m).hidden = false;
      if (video) { m.hidden = true; toast(`${tr("Файли готові")}. ${tr("Тепер роблю відео…")}`); await rkVideo(); }
    } catch (e) { toast(tr(e.message), true); $("#rk-st", m).textContent = tr("Не вдалося."); }
    RELKIT.busy = false;
    go.disabled = false;
  };
}
(function relkitInit() {
  const file = MENUS["Файл"];
  MENUS["Файл"] = () => {
    const a = file(), i = a.findIndex((x) => x && /Альбом/.test(x[0]));
    a.splice(i < 0 ? a.length : i, 0, ["Готово до випуску…", needProject(openReleaseKit)]);
    return a;
  };
})();
