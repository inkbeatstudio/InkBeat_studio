"use strict";
const LIVING = { last: null };
const LIVING_LEVELS = [["soft", "Дбайливо", "Майже ті самі ноти й інструменти, звук стає м'якшим і злитим"], ["live", "Живо", "Темп, акорди й мелодія лишаються вашими, а виконання й тембри створюються заново"], ["free", "Вільно", "Програма більше імпровізує: деякі ноти й інструменти зміняться"]];
function livingMinutes(sec, o) {
  const cores = navigator.hardwareConcurrency ? Math.max(2, Math.min(4, Math.floor(navigator.hardwareConcurrency / 2))) : 2;
  return Math.max(1, Math.round(sec * (o.gpu ? 0.4 : 6.6 / cores) / 60 + 1.5));
}
async function openLiving() {
  if (!S.pid || !S.B) return toast(tr("Спершу відкрийте проєкт."), true);
  const o = await api.get("/api/song/options").catch(() => ({ ready: false }));
  const meta = (S.mix.arr && S.mix.arr.meta) || {};
  const end = Math.max(4, S.B.end_beat || arrEnd() - 16), sec = end * period();
  const st = { level: UIP.living || "live", extra: "" };
  const m = sgModal("sg-living", tr("Живе звучання"), `
    <p>${tr("Програма слухає вашу пісню й створює її звук заново, наче її зіграли й записали в студії. Темп, акорди й мелодія лишаються вашими. Проєкт із нотами не змінюється.")}</p>
    ${o.ready ? "" : `<div class="sg-warn">${tr("Для цього потрібен модуль «Створення пісень» (≈ 6,2 ГБ). Він безкоштовний і працює без інтернету.")} <button class="btn sm" id="lv-inst">${tr(o.running ? "Встановлюється…" : "Встановити модуль")}</button><div id="lv-ibar" hidden></div></div>`}
    <div class="seg" id="lv-seg">${LIVING_LEVELS.map(([k, n, h]) => `<button data-l="${k}" class="${st.level === k ? "active" : ""}" data-hint="${escapeHtml(tr(h))}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <p class="muted small" id="lv-what"></p>
    <details><summary>${tr("Додати побажання")}</summary><label>${tr("Що має звучати, англійською")} <input type="text" id="lv-extra" maxlength="200" placeholder="live strings, warm guitar"></label></details>
    <p class="muted small">${tr("Приблизний час")}: ${livingMinutes(sec, o)} ${tr("хв")}. ${tr("Закрийте браузер та інші програми: створенню потрібно близько 3 ГБ вільної пам'яті.")}</p>
    <div id="lv-bar" hidden></div>
    <div class="row-end"><button class="btn ghost" id="lv-stop" hidden>${tr("Скасувати")}</button><button class="btn primary" id="lv-go" ${o.ready ? "" : "disabled"}>${tr("Оживити пісню")}</button></div>
    <div id="lv-res" hidden></div>`);
  const what = () => { $("#lv-what", m).textContent = tr(LIVING_LEVELS.find((x) => x[0] === st.level)[2]); };
  what();
  $$("[data-l]", m).forEach((b) => b.onclick = () => { st.level = UIP.living = b.dataset.l; saveUI(); $$("[data-l]", m).forEach((x) => x.classList.toggle("active", x === b)); what(); });
  const inst = $("#lv-inst", m);
  const watch = async () => {
    const bar = $("#lv-ibar", m);
    for (;;) {
      const x = await api.get("/api/song/options").catch(() => null);
      if (m.hidden || !document.body.contains(bar)) return;
      if (x && x.ready) { m.hidden = true; return openLiving(); }
      if (x && !x.running) { inst.disabled = false; inst.textContent = tr("Встановити модуль"); bar.hidden = true; return; }
      if (x) sgBar(bar, x.progress || 0, "Встановлюю модуль…");
      await new Promise((r) => setTimeout(r, 1500));
    }
  };
  if (inst) {
    if (o.running) { inst.disabled = true; watch(); }
    inst.onclick = async () => {
      inst.disabled = true;
      const r = await api.post("/api/modules/extra/song/install", {}).catch((e) => ({ error: e.message }));
      if (r.error) { inst.disabled = false; return toast(r.error, true); }
      watch();
    };
  }
  let jid = null;
  $("#lv-stop", m).onclick = () => { if (jid) api.post(`/api/process/${jid}/cancel`, {}).catch(() => {}); $("#lv-stop", m).disabled = true; };
  $("#lv-go", m).onclick = async () => {
    const go = $("#lv-go", m), stop = $("#lv-stop", m), bar = $("#lv-bar", m), pid = S.pid, title = S.B.project.title;
    go.disabled = true;
    stopPlay();
    m.style.backdropFilter = "none";
    try {
      sgBar(bar, 0, "Записую звук пісні…");
      const buf = await renderMixQuick(S.mix.master.fx, 0, end);
      const up = await sgVoiceUpload(DSP.encodeWav(buf), "song.wav");
      const seed = Math.floor(Math.random() * 1e9);
      const r = await sgJob(`/api/project/${pid}/living`, { src_id: up.id, level: st.level, extra: $("#lv-extra", m).value.trim(), seed, bpm: Math.round(60 / period()), genre: meta.genre || "", meta: { key: meta.key || null, meter: meta.meter || null, mood: meta.mood || null }, title: `${title} (${tr("живе звучання")})` },
        (f) => { stop.hidden = false; sgBar(bar, f, f < 0.15 ? "Готую модуль…" : f < 0.97 ? "Створюю живий звук…" : "Зводжу гучність…"); }, (j) => { jid = j; stop.disabled = false; });
      LIVING.last = r;
      const res = $("#lv-res", m);
      res.hidden = false;
      res.innerHTML = `<b>${escapeHtml(r.name)}</b><div class="sg-orig"><span class="muted small">${tr("Живе звучання")}</span><audio controls src="${r.url}"></audio></div>
        <div class="sg-orig"><span class="muted small">${tr("Ваш проєкт, як він звучав")}</span><audio controls src="/api/song/src/${encodeURIComponent(up.id)}"></audio></div>
        <div class="row-end"><button class="btn ghost sm" id="lv-track" data-hint="${escapeHtml(tr("Готовий звук ляже окремою доріжкою, а партії проєкту буде вимкнено. Ноти нікуди не зникнуть"))}">${tr("Додати доріжкою в проєкт")}</button><button class="btn sm" id="lv-save">${tr("Зберегти файл…")}</button></div>`;
      $("#lv-save", m).onclick = async () => { const x = await api.post("/api/song/reveal", { name: decodeURIComponent(r.url.split("/").pop()) }).catch((e) => ({ error: e.message })); toast(x.error || `${tr("Збережено")}: ${x.path}`, !!x.error); };
      $("#lv-track", m).onclick = () => livingTrack(m, pid, r);
      go.textContent = tr("Ще варіант");
    } catch (e) { toast(e.message, true); }
    jid = null;
    m.style.backdropFilter = "";
    stop.hidden = true;
    bar.hidden = true;
    go.disabled = false;
  };
}
async function livingTrack(m, pid, r) {
  if (S.pid !== pid) return toast(tr("Спершу відкрийте проєкт, з якого створено цей звук."), true);
  const x = await api.post(`/api/project/${pid}/living/track`, { name: decodeURIComponent(r.url.split("/").pop()) }).catch((e) => ({ error: e.message }));
  if (x.error) return toast(x.error, true);
  const old = tracksAll().map((t) => t.id);
  if (typeof flushMix === "function") await flushMix();
  await openProject(pid);
  pushUndo(tr("живе звучання"));
  old.forEach((id) => { if (mt(id)) mt(id).mute = true; });
  saveMix();
  applyGains();
  draw();
  if (typeof renderHeads === "function") renderHeads();
  m.hidden = true;
  toast(tr("Готово. Партії проєкту вимкнено, грає живе звучання. Увімкніть їх кнопкою M, якщо захочете повернутися."));
}
(function livingInit() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([[tr("Живе звучання…"), needProject(() => openLiving())]]);
})();
