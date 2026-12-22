"use strict";
const POL = { strength: 0.8, prompt: "", url: null, seed: null };
function polPrompt() {
  const name = (S.B && S.B.project && (S.B.project.genre_name || S.B.project.genre)) || "";
  const pre = typeof SG_PRESETS !== "undefined" ? SG_PRESETS.find((p) => p.n === name) : null;
  const base = pre && pre.p && pre.p[0] ? pre.p[0].split(",").slice(0, 6).join(",") : "";
  return (base ? base + ", " : "") + "polished professional mix, clear punchy drums, warm full low end, wide stereo, hi-fi";
}
async function openPolish() {
  if (!S.B || !S.pid) return;
  const o = await api.get("/api/song/options").catch(() => ({ ready: false }));
  const lyr = ((S.mix && S.mix.lyrics) || "").trim();
  const voc = tracksAll().some((t) => t.kind === "vocals" || t.role === "vocals" || /вокал/i.test(t.name || ""));
  if (!POL.prompt) POL.prompt = polPrompt();
  const need = !o.ready ? `<div class="sg-warn">${tr("Для відшліфованої версії потрібен модуль «Генерація пісень».")} <button class="btn ghost sm" id="pol-set">${tr("Додаткові модулі…")}</button></div>` : "";
  const slow = o.ready && !o.gpu ? `<p class="sg-warn soft">${tr("Потужної відеокарти немає, тож рахуватиметься на процесорі — кілька хвилин на хвилину музики.")}</p>` : "";
  const m = sgModal("pol-modal", "Відшліфована версія", `${need}
    <p>${tr("Модуль генерації пісень прослухає ваш мікс і створить нову, «відшліфовану» версію звучання. Це окремий аудіофайл — ваш проєкт не зміниться.")}</p>
    <div class="pol-warn"><b>${tr("Що може змінитися")}</b><ul>
      <li>${tr("звучання інструментів і зведення — заради цього все й робиться;")}</li>
      <li>${tr("дрібні ноти, ритмічні деталі й переходи;")}</li>
      <li>${tr("вокал: тембр, а інколи слова й мелодія;")}</li>
      <li>${tr("кінцівка й загальна тривалість.")}</li></ul>
      <b>${tr("Що не зміниться")}</b><ul><li>${tr("ваш редагований проєкт: ноти, інструменти, ефекти й мікс лишаються як є;")}</li><li>${tr("відшліфовану версію не можна правити нотами — це готовий звук.")}</li></ul></div>
    <label data-hint="Праворуч — ближче до вашого міксу, ліворуч — більше нового звучання">${tr("Схожість з оригіналом")} <input type="range" id="pol-str" min="0.55" max="0.92" step="0.01" value="${POL.strength}"> <b id="pol-strv"></b></label>
    <label data-hint="Англійською модель розуміє найточніше">${tr("Яким має бути звучання")} <input type="text" id="pol-prompt" maxlength="600" value="${escapeHtml(POL.prompt)}"></label>
    ${voc ? `<p class="muted small">${lyr ? tr("Текст пісні буде взято з Майстерні тексту.") : tr("Текст пісні не знайдено в Майстерні тексту — вокал може стати неточним. Краще спершу додайте текст.")}</p>` : ""}
    <label class="pol-ok"><input type="checkbox" id="pol-ok"> ${tr("Я розумію, що звучання й деталі зміняться, а проєкт лишиться без змін")}</label>
    ${slow}<div id="pol-bar" hidden></div>
    <div class="row-end"><button class="btn primary" id="pol-go" ${o.ready ? "" : "disabled"}>${tr("Створити відшліфовану версію")}</button></div>
    <div id="pol-res" hidden></div>`, "pol-card");
  const sv = $("#pol-strv", m), si = $("#pol-str", m);
  const show = () => { sv.textContent = Math.round(si.value * 100) + "%"; };
  si.oninput = show; show();
  const ps = $("#pol-set", m);
  if (ps) ps.onclick = () => { m.hidden = true; openSettings("extra"); };
  $("#pol-go", m).onclick = async () => {
    if (!$("#pol-ok", m).checked) return toast(tr("Поставте позначку, що ви розумієте, що звучання зміниться."), true);
    POL.strength = +si.value;
    POL.prompt = $("#pol-prompt", m).value.trim() || polPrompt();
    const go = $("#pol-go", m), bar = $("#pol-bar", m), res = $("#pol-res", m);
    go.disabled = true;
    res.hidden = true;
    try {
      sgBar(bar, 0, tr("Записую ваш мікс…"));
      stopPlay();
      const end = Math.max(4, S.B.end_beat || arrEnd() - 16);
      const buf = await renderMixQuick(S.mix.master.fx, 0, end);
      const wav = DSP.encodeWav(buf);
      if (POL.url) URL.revokeObjectURL(POL.url);
      POL.url = URL.createObjectURL(wav);
      const up = await sgVoiceUpload(wav, "mix.wav");
      const tm = S.B.timing || {};
      const bpb = tm.bpb || 4;
      POL.seed = Math.floor(Math.random() * 1e9);
      const body = { task: "cover", src_id: up.id, title: `${S.B.project.title || "InkBeat"} (${tr("відшліфована")})`, prompt: POL.prompt,
        lyrics: voc ? lyr : "", instrumental: !voc || !lyr, lang: /[a-z]/i.test(lyr) && !/[а-яіїєґ]/i.test(lyr) ? "en" : "uk",
        bpm: tm.bpm ? Math.round(bpb === 6 || bpb === 12 ? tm.bpm / 2 : tm.bpm) : null, key: S.B.key && S.B.key.name ? S.B.key.name : null,
        strength: POL.strength, steps: 8, seed: POL.seed, analyze: false, tier: typeof sgTierPick === "function" ? sgTierPick() || null : null };
      const r = await sgJob("/api/song/generate", body, (f) => sgBar(bar, f, f < 0.15 ? tr("Завантажую модель…") : tr("Шліфую звучання…")));
      bar.hidden = true;
      res.hidden = false;
      res.innerHTML = `<div class="pol-ab"><div><b>A</b> ${tr("Ваш мікс")}<audio controls src="${POL.url}"></audio></div><div><b>B</b> ${tr("Відшліфована версія")}<audio controls src="${r.url}"></audio></div></div>
        <p class="muted small">${tr("Порівняйте на однаковій гучності: нова версія може бути гучнішою, а гучніше завжди здається кращим.")}</p>
        <div class="row-end"><button class="btn ghost sm" id="pol-again">${tr("Інший варіант")}</button><button class="btn sm" id="pol-open" data-hint="Відкрити відшліфовану версію як окремий проєкт для розбору й зведення">${tr("Відкрити як новий проєкт")}</button></div>`;
      const auds = $$("audio", res);
      auds.forEach((a, i) => a.onplay = () => auds.forEach((b, j) => { if (j !== i) b.pause(); }));
      $("#pol-again", res).onclick = () => { go.disabled = false; go.click(); };
      $("#pol-open", res).onclick = async () => {
        const j = await api.post("/api/analyze_path", { paths: [r.path], mode: "mix", model: S.model || "best", title: r.name }).catch((e) => ({ error: e.message }));
        if (j.error) return toast(j.error, true);
        m.hidden = true;
        startJob(j.job_id, r.name);
      };
      toast(tr("Відшліфовану версію створено. Ваш проєкт не змінено."));
    } catch (e) { bar.hidden = true; toast(e.message, true); }
    go.disabled = !o.ready;
  };
}
