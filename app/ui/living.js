"use strict";
const LIVING = { last: null, saved: new Set() };
const LIVING_LEVELS = [["record", "Готовий запис", "Пісню грають заново живі на слух інструменти. У року, драм-енд-бейсі, дабстепі й техно ударні та бас лишаються точно вашими, решта жанрів звучить заново повністю"], ["soft", "Дбайливо", "Майже ті самі ноти й інструменти, звук стає м'якшим і злитим"], ["live", "Живо", "Темп, акорди й будова лишаються вашими, а виконання й тембри створюються заново"], ["free", "Вільно", "Програма більше імпровізує: деякі ноти й інструменти зміняться"]];
const LIVING_MELODY = [["guide", "Жива за моїм мотивом", "Програма чує ваш мотив і грає його по-своєму, як живий музикант: із підтяжками, паузами й власними нотами. Звучить найприродніше"], ["new", "Зовсім нова", "Акорди, бас і ударні ваші, а мелодію програма вигадує сама"], ["mine", "Точно моя", "Мелодія лишається нота в ноту. Звучить рівніше й більш машинно"]];
const LIVING_PLAYER = [["", "Під жанр"], ["guitar", "Електрогітара"], ["nylon", "Нейлонова гітара"], ["sax", "Саксофон"], ["flute", "Флейта"], ["violin", "Скрипка"], ["piano", "Піаніно"], ["chops", "Вокальні семпли"], ["synth", "Синтезатор"]];
const LIVING_BEAT = [["", "Під жанр", "Рок, драм-енд-бейс, дабстеп і техно зберігають ваш запис і підсилюють його новим звуком, решта жанрів створюється заново"], ["mine", "Мої", "Ударні й бас лишаються точно вашими, оживають лише мелодія та акорди. Жанр упізнається найкраще"], ["live", "Нові", "Програма зіграє заново все, разом із ударними й басом. Звук злитий, але електронні жанри та рок можуть втратити характер"]];
const LIVING_QUIET = 11;
function livingRhythm(t) {
  return /^arr_(drums|perc|bass|fx)(_\d)?$/.test(t.id) || t.kind === "drums" || t.kind === "bass";
}
function livingLeads() {
  return tracksAll().filter((t) => /^arr_(lead|counter)(_\d)?$/.test(t.id) && mt(t.id) && !mt(t.id).mute);
}
async function livingRender(melody, end, part = "whole") {
  const ls = melody === "mine" ? [] : livingLeads(), all = tracksAll(), was = all.map((t) => [mt(t.id), mt(t.id).vol, mt(t.id).mute]);
  try {
    for (const t of all) if (part === "music" && livingRhythm(t) || part === "rhythm" && !livingRhythm(t)) mt(t.id).mute = true;
    for (const t of part === "whole" || part === "music" ? ls : []) {
      const m = mt(t.id);
      if (melody === "new") m.mute = true;
      else m.vol = (m.vol || 0) - LIVING_QUIET;
    }
    return await renderMixQuick(S.mix.master.fx, 0, end);
  } finally {
    for (const [m, v, q] of was) {
      m.vol = v;
      m.mute = q;
    }
  }
}
function livingMinutes(sec, o) {
  const cores = navigator.hardwareConcurrency ? Math.max(2, Math.min(4, Math.floor(navigator.hardwareConcurrency / 2))) : 2;
  const turns = (((S.mix || {}).arr || {}).meta || {}).fusion_way === "turns" ? 1.35 : 1;
  return Math.max(1, Math.round(sec * turns * (o.gpu ? 0.4 : 6.6 / cores) / 60 + 1.5));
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
  const old = $("#pc-bar");
  if (old) old.remove();
  if (!S.pid || !S.B) return livingInstall(o);
  const meta = (S.mix.arr && S.mix.arr.meta) || {};
  const end = Math.max(4, S.B.end_beat || arrEnd() - 16), sec = end * period();
  const leads = livingLeads().length > 0;
  const st = { level: (UIP.livingRev === 2 && UIP.living) || "record", melody: leads ? (UIP.livingRev === 2 && UIP.livingMelody) || "mine" : "mine", player: UIP.livingPlayer || "", beat: UIP.livingBeat || "", takes: Math.max(1, Math.min(3, +UIP.livingTakes || 1)) };
  const m = sgModal("sg-living", tr("Запис наживо"), `
    <p>${tr("Програма бере ваш проєкт із нот і грає його наживо, наче в студії. Вийде один готовий файл, який можна викладати. Проєкт лишається в нотах: зміните їх — запишете пісню знову.")}</p>
    ${o.ready ? "" : `<div class="sg-warn">${tr("Для цього потрібен модуль «Створення пісень» (≈ 6,2 ГБ). Він безкоштовний і працює без інтернету.")} <button class="btn sm" id="lv-inst">${tr(o.running ? "Встановлюється…" : "Встановити модуль")}</button><div id="lv-ibar" hidden></div></div>`}
    <div class="seg" id="lv-seg">${LIVING_LEVELS.map(([k, n, h]) => `<button data-l="${k}" class="${st.level === k ? "active" : ""}" data-hint="${escapeHtml(tr(h))}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <p class="muted small" id="lv-what"></p>
    <div id="lv-fine">${leads ? `<b>${tr("Мелодія")}</b><div class="seg" id="lv-mel">${LIVING_MELODY.map(([k, n, h]) => `<button data-m="${k}" class="${st.melody === k ? "active" : ""}" data-hint="${escapeHtml(tr(h))}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <p class="muted small" id="lv-mwhat"></p>
    <label id="lv-pl">${tr("Чим зіграти мелодію")} <select id="lv-player">${LIVING_PLAYER.map(([k, n]) => `<option value="${k}" ${st.player === k ? "selected" : ""}>${escapeHtml(tr(n))}</option>`).join("")}</select></label>` : ""}
    <b>${tr("Ударні й бас")}</b><div class="seg" id="lv-beat">${LIVING_BEAT.map(([k, n, h]) => `<button data-b="${k}" class="${st.beat === k ? "active" : ""}" data-hint="${escapeHtml(tr(h))}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <p class="muted small" id="lv-bwhat"></p></div>
    <details><summary>${tr("Додати побажання")}</summary><label>${tr("Що має звучати, англійською")} <input type="text" id="lv-extra" maxlength="200" placeholder="live strings, warm guitar"></label></details>
    <b>${tr("Скільки спроб")}</b><div class="seg" id="lv-takes">${[1, 2, 3].map((n) => `<button data-n="${n}" class="${st.takes === n ? "active" : ""}" data-hint="${escapeHtml(tr("Кожна спроба звучить інакше. Програма порівняє їх і поставить найкращу першою, а ви зможете прослухати всі"))}">${n}</button>`).join("")}</div>
    <p class="muted small">${tr("Приблизний час")}: <span id="lv-min">${livingMinutes(sec, o) * st.takes}</span> ${tr("хв")}. ${tr("Закрийте браузер та інші програми: створенню потрібно близько 3 ГБ вільної пам'яті.")}</p>
    ${sec > 285 ? `<div class="sg-warn soft">${tr("Пісня довша за 4 хв 45 с: живе звучання охопить лише цю частину від початку.")}</div>` : ""}
    <div id="lv-bar" hidden></div>
    <div class="row-end"><button class="btn ghost" id="lv-stop" hidden>${tr("Скасувати")}</button><button class="btn primary" id="lv-go" ${o.ready ? "" : "disabled"}>${tr("Записати наживо")}</button></div>
    <div id="lv-res" hidden></div>`);
  const what = () => { $("#lv-what", m).textContent = tr(LIVING_LEVELS.find((x) => x[0] === st.level)[2]); $("#lv-fine", m).hidden = st.level === "record"; };
  what();
  const mwhat = () => {
    if (!leads) return;
    $("#lv-mwhat", m).textContent = tr(LIVING_MELODY.find((x) => x[0] === st.melody)[2]);
    $("#lv-pl", m).hidden = st.melody === "mine";
  };
  mwhat();
  const bwhat = () => { $("#lv-bwhat", m).textContent = tr(LIVING_BEAT.find((x) => x[0] === st.beat)[2]); };
  bwhat();
  $$("[data-b]", m).forEach((b) => b.onclick = () => { st.beat = UIP.livingBeat = b.dataset.b; saveUI(); $$("[data-b]", m).forEach((x) => x.classList.toggle("active", x === b)); bwhat(); });
  $$("[data-m]", m).forEach((b) => b.onclick = () => { st.melody = UIP.livingMelody = b.dataset.m; UIP.livingRev = 2; saveUI(); $$("[data-m]", m).forEach((x) => x.classList.toggle("active", x === b)); mwhat(); });
  $$("[data-n]", m).forEach((b) => b.onclick = () => { st.takes = UIP.livingTakes = +b.dataset.n; saveUI(); $$("[data-n]", m).forEach((x) => x.classList.toggle("active", x === b)); $("#lv-min", m).textContent = livingMinutes(sec, o) * st.takes; });
  if ($("#lv-player", m)) $("#lv-player", m).onchange = (e) => { st.player = UIP.livingPlayer = e.target.value; saveUI(); };
  $$("[data-l]", m).forEach((b) => b.onclick = () => { st.level = UIP.living = b.dataset.l; UIP.livingRev = 2; saveUI(); $$("[data-l]", m).forEach((x) => x.classList.toggle("active", x === b)); what(); });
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
      if (st.level === "record") { st.melody = "mine"; st.beat = ""; }
      const genres = [meta.genre || "", ...(meta.fusion || [])];
      const need = (await api.get(`/api/living/needs?genres=${encodeURIComponent(genres.join(","))}&rhythm=${st.beat}&level=${st.level}`)).beds || ["whole"];
      const beds = {};
      for (const [i, k] of need.entries()) {
        sgBar(bar, 0.02 * i, "Записую звук пісні…");
        beds[k] = (await sgVoiceUpload(DSP.encodeWav(await livingRender(st.melody, end, k)), `${k}.wav`)).id;
      }
      const up = { id: beds.whole || beds.music };
      const seed = LIVING.tried === pid ? Math.floor(Math.random() * 1e9) : null;
      const r = await sgJob(`/api/project/${pid}/living`, { src_id: up.id, beds, rhythm: st.beat || null, level: st.level, melody: st.melody, player: st.melody === "mine" ? "" : st.player, extra: $("#lv-extra", m).value.trim(), seed, bpm: Math.round(60 / period()), genre: meta.genre || "", meta: { key: meta.key || null, meter: meta.meter || null, mood: meta.mood || null, fusion: meta.fusion || null, fusion_way: meta.fusion_way || null, ppq: meta.ppq || null, sections: (meta.sections || []).map((s) => ({ kind: s.kind, start_tick: s.start_tick, end_tick: s.end_tick })) }, beat: period(), takes: st.takes, title: `${title} (${tr("живе звучання")})` },
        (f) => { stop.hidden = false; sgBar(bar, f, f < 0.15 ? "Готую модуль…" : f < 0.6 ? "Створюю живий звук…" : f < 0.97 ? "Перевіряю ритм і гармонію…" : "Зводжу гучність…"); }, (j) => { jid = j; stop.disabled = false; });
      LIVING.last = r;
      LIVING.tried = pid;
      const res = $("#lv-res", m);
      res.hidden = false;
      const rows = r.takes && r.takes.length ? r.takes : [r];
      const base = (x) => decodeURIComponent(x.url.split("/").pop());
      res.innerHTML = `<b>${escapeHtml(r.name)}</b>${rows.map((x, i) => `<div class="lv-take"><div class="sg-orig"><span class="muted small">${rows.length > 1 ? `${tr("Спроба")} ${i + 1}${i ? "" : ` · ${tr("найкраща за оцінкою програми")}`}` : tr("Живе звучання")}</span><audio controls src="${x.url}"></audio></div>
        <div class="row-end"><button class="btn ghost sm" data-track="${i}" data-hint="${escapeHtml(tr("Готовий звук ляже окремою доріжкою, а партії проєкту буде вимкнено. Ноти нікуди не зникнуть"))}">${tr("Поставити доріжкою в проєкт")}</button><button class="btn sm" data-save="${i}">${tr("Зберегти файл…")}</button></div></div>`).join("")}
        <div class="sg-orig"><span class="muted small">${tr(st.melody === "mine" ? "Ваш проєкт, як він звучав" : "Що чула програма")}</span><audio controls src="/api/song/src/${encodeURIComponent(up.id)}"></audio></div>`;
      $$("[data-save]", m).forEach((b) => b.onclick = async () => { const x = await api.post("/api/song/reveal", { name: base(rows[+b.dataset.save]) }).catch((e) => ({ error: e.message })); toast(x.error || `${tr("Збережено")}: ${x.path}`, !!x.error); });
      $$("[data-track]", m).forEach((b) => b.onclick = () => livingTrack(m, pid, rows[+b.dataset.track]));
      go.textContent = tr("Ще варіант");
      if (opts.auto || opts.save) {
        const x = await api.post("/api/song/reveal", { name: base(r), open: false }).catch((e) => ({ error: e.message }));
        toast(x.error || `${tr("Пісня готова й збережена")}: ${x.path}`, !!x.error);
      }
    } catch (e) { toast(e.message, true); }
    jid = null;
    m.style.backdropFilter = "";
    stop.hidden = true;
    bar.hidden = true;
    go.disabled = false;
  };
  if (opts.auto && o.ready) $("#lv-go", m).click();
}
async function homeAuto() {
  const req = homeInstReq();
  const plain = !String(req.prompt || "").trim() && !req.preset && !(req.genres || []).length;
  LIVING.now = true;
  try {
    return await homeRunArrange({ ...(plain ? { surprise: true, prompt: "", preset: null, seconds: (UIP.hmInst || {}).dur || 120, sound: "best", taste: true, history: true } : req), quality: "ultimate", variants: 1 });
  } finally {
    LIVING.now = false;
    const p = HMJ.last && HMJ.last.info;
    if (p && p.live && !LIVING.saved.has(p.song)) {
      LIVING.saved.add(p.song);
      const x = await api.post("/api/song/reveal", { name: `${p.song}`, open: false }).catch((e) => ({ error: e.message }));
      toast(x.error || `${tr("Пісня готова й збережена")}: ${x.path}`, !!x.error);
    }
  }
}
async function livingAuto() {
  if (!(UIP.livingAuto || LIVING.now) || makerWay() === "phrases" || !S.pid || livingTracks().length) return;
  const o = await api.get("/api/song/options").catch(() => ({ ready: false }));
  if (o.ready) return openLiving({ auto: true });
  toast(tr("Запис наживо пропущено: модуль «Створення пісень» ще не встановлено."), true);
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
  const m = sgModal("sg-living", tr("Запис наживо"), `<p>${tr("Програма бере ваш проєкт із нот і грає його наживо, наче в студії. Вийде один готовий файл, який можна викладати. Проєкт лишається в нотах: зміните їх — запишете пісню знову.")}</p>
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
    l.dataset.hint = tr("Коли проєкт буде готовий, програма зіграє його наживо й збереже готовим файлом для платформ. Це додає кілька хвилин. У проєкті лишаються тільки ноти, звукової доріжки не буде");
    l.innerHTML = `<input type="checkbox" id="hm-living" ${UIP.livingAuto ? "checked" : ""}> ✨ ${escapeHtml(tr("Одразу записати пісню наживо готовим файлом"))}`;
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
    if (HMJ.last && HMJ.last !== was && HMJ.last.pid === S.pid && S.view === "project" && !(HMJ.last.info && HMJ.last.info.live)) livingAuto().catch((e) => toast(e.message, true));
    return x;
  };
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([[tr("Записати наживо…"), needProject(() => openLiving())], ...(S.B && livingTracks().length ? [[tr(livingIsOn() ? "Повернутися до нот" : "Увімкнути живе звучання"), () => livingSwitch(!livingIsOn())]] : [])]);
})();
