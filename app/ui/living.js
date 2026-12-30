"use strict";
const LIVING = { last: null };
const LIVING_LEVELS = [["soft", "Дбайливо", "Майже ті самі ноти й інструменти, звук стає м'якшим і злитим"], ["live", "Живо", "Темп, акорди й мелодія лишаються вашими, а виконання й тембри створюються заново"], ["free", "Вільно", "Програма більше імпровізує: деякі ноти й інструменти зміняться"]];
function livingMinutes(sec, o) {
  const cores = navigator.hardwareConcurrency ? Math.max(2, Math.min(4, Math.floor(navigator.hardwareConcurrency / 2))) : 2;
  return Math.max(1, Math.round(sec * (o.gpu ? 0.4 : 6.6 / cores) / 60 + 1.5));
}
function livingTracks() {
  return tracksAll().filter((t) => t.recorded && String(t.name || "").startsWith("Живе звучання"));
}
function livingIsOn() {
  return !!(S.mix && S.mix.living && S.mix.living.on);
}
function livingSwitch(on, id = null) {
  const lv = livingTracks();
  if (!lv.length) return false;
  const cur = S.mix.living && lv.some((t) => t.id === S.mix.living.id) ? S.mix.living : null;
  const st = S.mix.living = Object.assign({ on: false, id: lv[lv.length - 1].id }, cur || {});
  if (id) st.id = id;
  if (on && !(cur && cur.on)) {
    st.mute = Object.fromEntries(tracksAll().filter((t) => !lv.includes(t)).map((t) => [t.id, !!mt(t.id).mute]));
    st.fx = (S.mix.master.fx || []).map((f) => !!f.on);
    st.vol = S.mix.master.vol || 0;
  }
  if (on) {
    for (const t of tracksAll()) mt(t.id).mute = t.id !== st.id;
    (S.mix.master.fx || []).forEach((f) => { f.on = false; });
    S.mix.master.vol = 0;
  } else {
    for (const t of tracksAll()) mt(t.id).mute = lv.includes(t) ? true : !!(st.mute || {})[t.id];
    (S.mix.master.fx || []).forEach((f, i) => { f.on = st.fx && st.fx[i] != null ? st.fx[i] : true; });
    S.mix.master.vol = st.vol || 0;
  }
  st.on = !!on;
  saveMix();
  if (typeof rebuildStrips === "function") rebuildStrips();
  applyGains();
  draw();
  if (typeof renderHeads === "function") renderHeads();
  if (typeof renderDock === "function") renderDock();
  return true;
}
async function openLiving(opts = {}) {
  const o = await api.get("/api/song/options").catch(() => ({ ready: false }));
  if (o.ready && (!S.pid || !S.B || S.view !== "project")) return toast(tr("Спершу відкрийте проєкт."), true);
  if (o.ready && livingIsOn()) livingSwitch(false);
  if (!S.pid || !S.B) return livingInstall(o);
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
    ${sec > 285 ? `<div class="sg-warn soft">${tr("Пісня довша за 4 хв 45 с: живе звучання охопить лише цю частину від початку.")}</div>` : ""}
    <div id="lv-bar" hidden></div>
    <div class="row-end"><button class="btn ghost" id="lv-stop" hidden>${tr("Скасувати")}</button><button class="btn primary" id="lv-go" ${o.ready ? "" : "disabled"}>${tr("Оживити пісню")}</button></div>
    <div id="lv-res" hidden></div>`);
  const what = () => { $("#lv-what", m).textContent = tr(LIVING_LEVELS.find((x) => x[0] === st.level)[2]); };
  what();
  $$("[data-l]", m).forEach((b) => b.onclick = () => { st.level = UIP.living = b.dataset.l; saveUI(); $$("[data-l]", m).forEach((x) => x.classList.toggle("active", x === b)); what(); });
  livingInstallBind(m, o, () => openLiving(opts));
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
        (f) => { stop.hidden = false; sgBar(bar, f, f < 0.15 ? "Готую модуль…" : f < 0.6 ? "Створюю живий звук…" : f < 0.97 ? "Перевіряю ритм і гармонію…" : "Зводжу гучність…"); }, (j) => { jid = j; stop.disabled = false; });
      LIVING.last = r;
      const res = $("#lv-res", m);
      res.hidden = false;
      res.innerHTML = `<b>${escapeHtml(r.name)}</b><div class="sg-orig"><span class="muted small">${tr("Живе звучання")}</span><audio controls src="${r.url}"></audio></div>
        <div class="sg-orig"><span class="muted small">${tr("Ваш проєкт, як він звучав")}</span><audio controls src="/api/song/src/${encodeURIComponent(up.id)}"></audio></div>
        <div class="row-end"><button class="btn ghost sm" id="lv-track" data-hint="${escapeHtml(tr("Готовий звук ляже окремою доріжкою, а партії проєкту буде вимкнено. Ноти нікуди не зникнуть"))}">${tr("Додати доріжкою в проєкт")}</button><button class="btn sm" id="lv-save">${tr("Зберегти файл…")}</button></div>`;
      $("#lv-save", m).onclick = async () => { const x = await api.post("/api/song/reveal", { name: decodeURIComponent(r.url.split("/").pop()) }).catch((e) => ({ error: e.message })); toast(x.error || `${tr("Збережено")}: ${x.path}`, !!x.error); };
      $("#lv-track", m).onclick = () => livingTrack(m, pid, r);
      go.textContent = tr("Ще варіант");
      if (opts.auto) await livingTrack(m, pid, r);
    } catch (e) { toast(e.message, true); }
    jid = null;
    m.style.backdropFilter = "";
    stop.hidden = true;
    bar.hidden = true;
    go.disabled = false;
  };
  if (opts.auto && o.ready) $("#lv-go", m).click();
}
async function livingAuto() {
  if (!UIP.livingAuto || !S.pid || livingTracks().length) return;
  const o = await api.get("/api/song/options").catch(() => ({ ready: false }));
  if (o.ready) return openLiving({ auto: true });
  toast(tr("Живе звучання пропущено: модуль «Створення пісень» ще не встановлено."), true);
}
function livingInstallBind(m, o, next) {
  const inst = $("#lv-inst", m);
  const watch = async () => {
    const bar = $("#lv-ibar", m);
    for (;;) {
      const x = await api.get("/api/song/options").catch(() => null);
      if (m.hidden || !document.body.contains(bar)) return;
      if (x && x.ready) { m.hidden = true; return next(); }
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
}
function livingInstall(o) {
  const m = sgModal("sg-living", tr("Живе звучання"), `<p>${tr("Програма слухає вашу пісню й створює її звук заново, наче її зіграли й записали в студії. Темп, акорди й мелодія лишаються вашими. Проєкт із нотами не змінюється.")}</p>
    <div class="sg-warn">${tr("Для цього потрібен модуль «Створення пісень» (≈ 6,2 ГБ). Він безкоштовний і працює без інтернету.")} <button class="btn sm" id="lv-inst">${tr(o.running ? "Встановлюється…" : "Встановити модуль")}</button><div id="lv-ibar" hidden></div></div>`);
  livingInstallBind(m, o, () => toast(tr("Модуль встановлено. Тепер пісні можна оживляти.")));
}
async function livingTrack(m, pid, r) {
  if (S.pid !== pid) return toast(tr("Спершу відкрийте проєкт, з якого створено цей звук."), true);
  const x = await api.post(`/api/project/${pid}/living/track`, { name: decodeURIComponent(r.url.split("/").pop()) }).catch((e) => ({ error: e.message }));
  if (x.error) return toast(x.error, true);
  if (typeof flushMix === "function") await flushMix();
  await openProject(pid);
  livingSwitch(true, x.track);
  if (typeof flushMix === "function") await flushMix();
  m.hidden = true;
  toast(tr("Готово: тепер грає живе звучання. Повернутися до нот можна кнопкою «Ноти ⇄»."));
  if (typeof postCreateBar === "function") postCreateBar();
}
(function livingInit() {
  const place = () => {
    const go = $("#hm .hm-go");
    if (!go || $("#hm-living")) return;
    const l = document.createElement("label");
    l.className = "chk hm-ideas";
    l.dataset.hint = tr("Коли пісня буде готова, програма одразу створить її звук заново, наче її зіграли в студії. Це додає кілька хвилин. Ноти лишаться в проєкті");
    l.innerHTML = `<input type="checkbox" id="hm-living" ${UIP.livingAuto ? "checked" : ""}> ✨ ${escapeHtml(tr("Одразу створити живе звучання"))}`;
    go.after(l);
    $("input", l).onchange = async (e) => {
      UIP.livingAuto = e.target.checked;
      saveUI();
      if (!e.target.checked) return;
      const o = await api.get("/api/song/options").catch(() => null);
      if (o && !o.ready) livingInstall(o);
    };
  };
  const bind = homeBindInst;
  homeBindInst = function() { bind(); place(); };
  addEventListener("load", () => setTimeout(place, 0));
  const run = homeRunArrange;
  homeRunArrange = async function(req, url) {
    const was = HMJ.last;
    const x = await run.apply(this, arguments);
    if (HMJ.last && HMJ.last !== was && HMJ.last.pid === S.pid && S.view === "project") livingAuto().catch((e) => toast(e.message, true));
    return x;
  };
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([[tr("Живе звучання…"), needProject(() => openLiving())], ...(S.B && livingTracks().length ? [[tr(livingIsOn() ? "Повернутися до нот" : "Увімкнути живе звучання"), () => livingSwitch(!livingIsOn())]] : [])]);
})();
