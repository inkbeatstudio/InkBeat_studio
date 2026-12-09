"use strict";
const ARG = { roles: [["drums", "Барабани"], ["perc", "Перкусія"], ["bass", "Бас"], ["chords", "Акорди"], ["pad", "Пад"], ["arp", "Арпеджіо"], ["lead", "Мелодія"], ["counter", "Контрмелодія"], ["fx", "Переходи"]],
  target: { drums: 0, bass: -1.5, chords: -7, pad: -11, lead: -4, arp: -10, counter: -10, perc: -11, fx: -12 } };

function arrHydrate(mix) {
  if (!mix || typeof Plugins === "undefined") return false;
  let changed = false;
  const fill = (list) => {
    for (const fx of list || []) {
      if (fx && fx.params == null && Plugins.FX[fx.type]) {
        fx.params = Plugins.newFx(fx.type, fx.preset).params;
        if (fx.source && "source" in fx.params) fx.params.source = fx.source;
        changed = true;
      }
    }
  };
  for (const id in mix.tracks || {}) {
    const m = mix.tracks[id];
    fill(m.fx);
    if (m.inst && m.inst.type === "synth" && !m.inst.params) {
      m.inst.params = Plugins.presetByName(m.inst.preset) || Plugins.presetByName("Плак");
      if (!Plugins.presetByName(m.inst.preset)) m.inst.preset = "Плак";
      changed = true;
    }
  }
  for (const b of mix.buses || []) fill(b.fx);
  if (mix.master) fill(mix.master.fx);
  return changed;
}

function arrPanelHtml(st) {
  const a = st.arr || {};
  const off = new Set(a.exclude || []);
  return `<div id="sga-panel" class="sga" hidden>
    <p class="muted small">InkBeat складе повноцінний редагований проєкт: форму пісні, гармонію, MIDI-ноти кожної партії, інструменти (записані фортепіано, струнні, гітари й ударні з вбудованої бібліотеки та синтезатори), ефекти, шини ревербератора й дилея та автоматизацію. Усе можна правити нота за нотою. Працює без інтернету й без додаткових модулів.</p>
    <div class="sga-row">
      <label data-hint="Кількість долей у такті. 3/4 — вальс і багато кінематографічної музики, 4/4 — більшість сучасних пісень, 6/8 і 12/8 — пісні з «гойдалкою» на три (балади, фолк, блюз, шафл). Темп і тут вказується в четвертних, як у більшості музичних програм">Розмір <select id="sga-meter">${["2/4", "3/4", "4/4", "5/4", "7/4", "6/8", "12/8"].map((v) => `<option value="${v}" ${arrMeterVal(a.meter) === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label data-hint="Наскільки щільно й гучно звучать кульмінації. Ліворуч — спокійніше, праворуч — потужніше">Енергія <input type="range" id="sga-energy" min="0.2" max="1" step="0.05" value="${a.energy ?? 0.75}"></label>
      <label data-hint="Скільки партій і деталей: контрмелодії, арпеджіо, збивки, варіації">Насиченість <input type="range" id="sga-complex" min="0" max="1" step="0.05" value="${a.complexity ?? 0.55}"></label>
      <label data-hint="Природні мікровідхилення часу й сили удару, як у живого музиканта. 0 — ідеально рівно">Живість <input type="range" id="sga-human" min="0" max="1" step="0.05" value="${a.humanize ?? 0.5}"></label>
      <label data-hint="Створити кілька різних варіантів одразу — кожен окремим проєктом">Варіантів <select id="sga-var">${[1, 2, 3].map((n) => `<option value="${n}" ${(a.variants || 1) === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
    </div>
    <div class="sg-chips sga-roles"><span class="muted small">Партії</span>${ARG.roles.map(([k, n]) => `<button class="chip ${off.has(k) ? "" : "on"}" data-arole="${k}" data-hint="${escapeHtml(tr("Натисніть, щоб увімкнути або вимкнути цю партію"))}">${escapeHtml(n)}</button>`).join("")}</div>
    <label class="sga-voc" data-hint="Гібрид: після створення проєкту відкриється вікно, де можна написати текст і вибрати голос. Модуль «Генерація пісень» заспіває його поверх вашого аранжування, а вокал стане окремою аудіодоріжкою — усі інші партії залишаться MIDI"><input type="checkbox" id="sga-voc" ${a.vocal ? "checked" : ""}> Додати вокал аудіодоріжкою (гібрид)</label>
    <div class="sga-actions"><button class="btn ghost sm" id="sga-plan" data-hint="Показати форму, акорди й інструменти до створення проєкту">Переглянути план</button><span class="muted small" id="sga-planinfo"></span></div>
    <div id="sga-preview" class="sga-preview" hidden></div>
  </div>`;
}

function arrRequest(st, m) {
  const a = st.arr || (st.arr = {});
  Object.assign(a, { meter: $("#sga-meter", m).value, energy: +$("#sga-energy", m).value, complexity: +$("#sga-complex", m).value, humanize: +$("#sga-human", m).value,
    variants: +$("#sga-var", m).value, vocal: $("#sga-voc", m).checked, exclude: ARG.roles.map(([k]) => k).filter((k) => !$(`[data-arole="${k}"]`, m).classList.contains("on")) });
  const preset = st.preset != null && typeof SG_PRESETS !== "undefined" ? SG_PRESETS[st.preset].n : null;
  const seedV = $("#sgg-seed", m).value;
  return { prompt: $("#sgg-prompt", m).value.trim(), preset, title: $("#sgg-title", m).value.trim(), bpm: +$("#sgg-bpm", m).value || null, key: $("#sgg-key", m).value || null,
    seconds: +$("#sgg-dur", m).value, meter: arrMeterVal(a.meter).split("/").map(Number), energy: a.energy, complexity: a.complexity, humanize: a.humanize, variants: a.variants, exclude: a.exclude,
    seed: seedV === "" ? null : +seedV };
}

function arrBind(st, m) {
  $$("[data-arole]", m).forEach((b) => b.onclick = () => { b.classList.toggle("on"); $("#sga-preview", m).hidden = true; });
  $("#sga-plan", m).onclick = () => arrPreview(st, m);
}

async function arrPreview(st, m) {
  const req = arrRequest(st, m), box = $("#sga-preview", m), info = $("#sga-planinfo", m);
  info.textContent = tr("Складаю план…");
  const r = await api.post("/api/arrange/plan", req).catch((e) => ({ error: e.message }));
  info.textContent = "";
  if (r.error) return toast(r.error, true);
  const total = r.sections.reduce((s, x) => s + x.bars, 0) || 1;
  const mm = Math.floor(r.seconds / 60), ss = String(Math.round(r.seconds % 60)).padStart(2, "0");
  box.innerHTML = `<div class="sga-meta"><b>${escapeHtml(tr(r.genre_name))}</b> · ${r.bpm} BPM${r.pulse ? ` (${tr("пульс")} ${Math.round(r.pulse)})` : ""} · ${escapeHtml(r.key)} · ${r.meter.numerator}/${r.meter.denominator} · ${mm}:${ss} · ${tr("варіант")} №${r.seed}</div>
    <div class="sga-tl">${r.sections.map((s) => `<div class="sga-sec" style="flex:${s.bars};background:${s.color}" title="${escapeHtml(`${tr(s.name)}: ${s.bars} ${tr("тактів")} · ${s.roles.map((x) => tr((ARG.roles.find((y) => y[0] === x) || [x, x])[1])).join(", ")}`)}"><span>${escapeHtml(tr(s.name))}</span><i>${s.bars}</i><u style="height:${Math.round(s.energy * 100)}%"></u></div>`).join("")}</div>
    <div class="muted small">${tr("Акорди")}: ${r.chords.map(escapeHtml).join(" · ")}${r.chords.length >= 16 ? " …" : ""}</div>
    <div class="sga-insts">${r.roles.map((x) => `<span><b>${escapeHtml(tr(x.name))}</b> ${escapeHtml(tr(x.inst || ""))}</span>`).join("")}</div>
    <div class="muted small">${tr("Щоб отримати ту саму форму й акорди, впишіть цей номер у поле «Варіант».")}</div>`;
  box.hidden = false;
  st.arrSeed = r.seed;
}

function arrMeterVal(v) {
  if (typeof v === "number") return v === 6 ? "6/8" : `${v}/4`;
  return ["2/4", "3/4", "4/4", "5/4", "7/4", "6/8", "12/8"].includes(v) ? v : "4/4";
}

async function arrGo(st, m) {
  const req = arrRequest(st, m);
  if (!req.prompt && req.preset == null) return toast("Опишіть стиль або виберіть готовий стиль.", true);
  if (st.arrSeed && req.seed == null && !$("#sga-preview", m).hidden) req.seed = st.arrSeed;
  const res = $("#sgg-res", m);
  res.hidden = true;
  let jid = null, stop = false;
  const upd = sgBusy(m, "Створюю редагований проєкт…", () => { stop = true; if (jid) api.post(`/api/process/${jid}/cancel`, {}).catch(() => {}); });
  upd(0, "Створюю редагований проєкт…");
  try {
    const r = await api.post("/api/arrange/generate", req);
    if (r.error) throw new Error(r.error);
    jid = r.job;
    if (stop) api.post(`/api/process/${jid}/cancel`, {}).catch(() => {});
    let j;
    for (;;) {
      await new Promise((x) => setTimeout(x, 300));
      j = await api.get(`/api/process/${r.job}`);
      upd(j.progress || 0, j.stage || "Створюю редагований проєкт…");
      if (j.status === "done") break;
      if (j.status === "cancelled") { sgBusy(m, null); toast(tr("Створення скасовано, незавершені проєкти видалено.")); return; }
      if (j.status === "error") throw new Error(j.error || tr("Не вдалося."));
    }
    sgBusy(m, null);
    const list = j.result.projects;
    const warn = list.flatMap((p) => p.fallbacks || []);
    res.innerHTML = `<b>${tr("Готово")}: ${list.length === 1 ? tr("проєкт створено") : `${list.length} ${tr("проєкти")}`}</b>
      ${list.map((p, i) => `<div class="sga-res-row"><span>${escapeHtml(p.title)} <span class="muted small">${escapeHtml(tr(p.genre))} · ${p.bpm} BPM · ${escapeHtml(p.key)} · №${p.seed}</span></span><button class="btn ${i === 0 ? "primary" : "ghost"} sm" data-open="${escapeHtml(p.pid)}">${tr("Відкрити")}</button></div>`).join("")}
      ${warn.length ? `<details class="muted small"><summary>${tr("Що замінено")} (${warn.length})</summary>${[...new Set(warn)].map((w) => `<div>${escapeHtml(tr(w))}</div>`).join("")}</details>` : ""}`;
    res.hidden = false;
    $$("[data-open]", res).forEach((b) => b.onclick = () => arrOpen(b.dataset.open, m, st));
    if (list.length === 1) arrOpen(list[0].pid, m, st);
  } catch (e) {
    sgBusy(m, null);
    toast(e.message, true);
  }
}

async function arrOpen(pid, m, st) {
  if (m) m.hidden = true;
  await openProject(pid);
  const voc = st && st.arr && st.arr.vocal;
  setTimeout(async () => {
    await arrAutoGain().catch((e) => console.warn(e));
    if (voc) openArrVocal({ prompt: st.prompt, lang: st.lang });
  }, 300);
}

async function arrLighten() {
  if (!S.mix || typeof freezeTrack !== "function") return;
  const list = tracksAll().filter((t) => { const m = mt(t.id); return m && !m.mute && m.inst && m.inst.type === "synth" && !(S.frozen && S.frozen[t.id]); });
  if (!list.length) return toast(tr("Синтезаторних партій, які варто заморозити, немає."));
  for (const t of list) await freezeTrack(t);
  toast(`${tr("Заморожено партій")}: ${list.length}. ${tr("Щоб змінити звук партії — меню ⋯ доріжки → «Розморозити».")}`);
}

function arrVocalStyle(o) {
  const meta = S.mix && S.mix.arr && S.mix.arr.meta;
  const pr = typeof SG_PRESETS !== "undefined" && meta ? SG_PRESETS.find((x) => x.n === meta.genre_name) : null;
  return { prompt: (pr && pr.p[0]) || (o && o.prompt) || (meta && meta.prompt) || "", lang: (pr && pr.lang) || (o && o.lang) || "uk" };
}

async function openArrVocal(o = {}) {
  if (!S.pid || !S.B) return toast("Спершу відкрийте проєкт.", true);
  const opt = await api.get("/api/song/options").catch(() => ({ ready: false, langs: [] }));
  const st = SGS.vocal = Object.assign({ lyrics: "", strength: 0.55, steps: 8 }, SGS.vocal || {});
  const def = arrVocalStyle(o);
  const prompt = st.pid === S.pid && st.prompt ? st.prompt : def.prompt;
  const lang = st.lang || def.lang;
  const m = sgModal("arr-vocal", tr("Додати вокал (гібрид)"), `
    <p class="muted small">${tr("Модуль «Генерація пісень» заспіває ваш текст поверх цього аранжування: InkBeat передасть йому звук проєкту, темп, тональність і розмір, потім відокремить голос і покладе його окремою аудіодоріжкою «Вокал (аудіо, згенерований)». Ноти, інструменти й ефекти інших партій не змінюються. Вокал — це звук, а не ноти: його можна різати, зсувати, обробляти ефектами й автотюном.")}</p>
    ${opt.ready ? "" : `<div class="sg-warn">${tr("Модуль «Генерація пісень» ще не встановлено.")} <button class="btn ghost sm" id="av-set">${tr("Відкрити модулі")}</button></div>`}
    <label>${tr("Голос і звучання")} <textarea id="av-prompt" rows="3" data-hint="${escapeHtml(tr("Опис англійською працює найточніше: жанр, голос, подача. Кнопки нижче додають підказку про голос"))}">${escapeHtml(prompt)}</textarea></label>
    <div class="sg-chips"><span class="muted small">${tr("Голос")}</span>${sgChips(SG_VOICE, "vo")}</div>
    <label>${tr("Текст пісні")} <textarea id="av-lyrics" rows="9" placeholder="[verse]&#10;…&#10;&#10;[chorus]&#10;…" data-hint="${escapeHtml(tr("Позначки [verse], [chorus], [bridge] допомагають розкласти текст по частинах пісні. Порожні частини стануть програшами"))}">${escapeHtml(st.lyrics)}</textarea></label>
    <div class="sg-chips">${SG_TAGS.map(([n, tg]) => `<button class="chip tg" data-tag="${tg}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <div class="sg-row">
      <label>${tr("Мова співу")} <select id="av-lang">${(opt.langs || []).map(([k, n]) => `<option value="${k}" ${lang === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("")}</select></label>
      <label data-hint="${escapeHtml(tr("Праворуч — модель точніше тримається вашого аранжування (темп, акорди, форма), ліворуч — вільніше співає, але вокал може розійтися з партіями"))}">${tr("Близькість до аранжування")} <input type="range" id="av-str" min="0.3" max="0.8" step="0.05" value="${st.strength}"></label>
      <label data-hint="${escapeHtml(tr("Більше кроків — чистіший звук, але довше"))}">${tr("Якість")} <select id="av-steps"><option value="8">${tr("Швидко")}</option><option value="12" ${st.steps == 12 ? "selected" : ""}>${tr("Краще")}</option><option value="20" ${st.steps == 20 ? "selected" : ""}>${tr("Найкраще")}</option></select></label>
    </div>
    ${(S.mix.gens || []).some((g) => g.arr && g.arr.role === "lead") ? `<label data-hint="${escapeHtml(tr("MIDI-мелодія і вокал часто співають різне. Доріжку буде лише вимкнено кнопкою M — її можна ввімкнути будь-коли"))}"><input type="checkbox" id="av-mute" checked> ${tr("Вимкнути MIDI-мелодію, щоб не заважала вокалу")}</label>` : ""}
    <div id="av-bar" hidden></div>
    <div class="row-end"><span class="muted small sg-legal">${tr("Створюйте лише те, на що маєте право: не копіюйте чужі пісні й голоси.")}</span><button class="btn ghost" id="av-stop" hidden>${tr("Скасувати")}</button><button class="btn primary" id="av-go" ${opt.ready ? "" : "disabled"}>${tr("Заспівати")}</button></div>`, "arr-card");
  const ta = $("#av-lyrics", m), pr = $("#av-prompt", m);
  $$(".chip.vo", m).forEach((b) => b.onclick = () => { const en = b.dataset.en; if (!pr.value.includes(en)) pr.value = (pr.value.trim().replace(/,\s*$/, "") + (pr.value.trim() ? ", " : "") + en); });
  $$("[data-tag]", m).forEach((b) => b.onclick = () => {
    const p0 = ta.selectionStart || ta.value.length, ins = (p0 && ta.value[p0 - 1] !== "\n" ? "\n" : "") + b.dataset.tag + "\n";
    ta.value = ta.value.slice(0, p0) + ins + ta.value.slice(p0);
    ta.focus(); ta.selectionStart = ta.selectionEnd = p0 + ins.length;
  });
  const sb = $("#av-set", m);
  if (sb) sb.onclick = () => { m.hidden = true; openSettings("extra"); };
  let jid = null;
  $("#av-stop", m).onclick = () => { if (jid) api.post(`/api/process/${jid}/cancel`, {}).catch(() => {}); $("#av-stop", m).disabled = true; };
  $("#av-go", m).onclick = async () => {
    Object.assign(st, { pid: S.pid, prompt: pr.value.trim(), lyrics: ta.value.trim(), lang: $("#av-lang", m).value, strength: +$("#av-str", m).value, steps: +$("#av-steps", m).value });
    if (st.lyrics.length < 4) return toast("Напишіть текст пісні — без нього вокалу не буде.", true);
    const go = $("#av-go", m), stop = $("#av-stop", m), bar = $("#av-bar", m);
    go.disabled = true;
    try {
      sgBar(bar, 0, "Записую звук аранжування…");
      const end = Math.max(4, S.B.end_beat || arrEnd() - 16);
      const buf = await renderMixQuick(S.mix.master.fx, 0, end);
      const up = await sgVoiceUpload(DSP.encodeWav(buf), "arrangement.wav");
      const r = await api.post(`/api/project/${S.pid}/arrange/vocal`, { src_id: up.id, prompt: st.prompt, lyrics: st.lyrics, lang: st.lang, strength: st.strength, steps: st.steps, tier: sgTierPick() || null });
      if (r.error) throw new Error(r.error);
      jid = r.job;
      stop.hidden = false; stop.disabled = false;
      let j;
      for (;;) {
        await new Promise((x) => setTimeout(x, 800));
        j = await api.get(`/api/process/${jid}`);
        sgBar(bar, j.progress || 0, j.stage || "Співаю за вашим текстом поверх аранжування…");
        if (j.status === "done") break;
        if (j.status === "cancelled") { bar.hidden = true; stop.hidden = true; go.disabled = false; return toast(tr("Скасовано.")); }
        if (j.status === "error") throw new Error(j.error || tr("Не вдалося."));
      }
      bar.hidden = true;
      m.hidden = true;
      const muteLead = $("#av-mute", m) && $("#av-mute", m).checked;
      pushUndo("вокал аудіодоріжкою");
      await reloadProject();
      if (muteLead) {
        const lg = (S.mix.gens || []).find((g) => g.arr && g.arr.role === "lead");
        if (lg) { mt(lg.id).mute = true; saveMix(); await flushMix(); draw(); }
      }
      toast(tr("Вокал додано окремою аудіодоріжкою. Повну згенеровану пісню можна послухати в Студії пісень.") + (Math.abs(j.result.shift_ms) > 5 ? ` ${tr("Зсув для збігу з тактами")}: ${j.result.shift_ms} ${tr("мс")}.` : ""));
    } catch (e) {
      bar.hidden = true;
      toast(e.message, true);
    }
    stop.hidden = true;
    go.disabled = false;
  };
}

async function arrAutoGain(force) {
  if (!S.mix || !S.mix.arr || (S.mix.arr.balanced && !force)) return;
  if (arrHydrate(S.mix)) saveMix();
  const gens = (S.mix.gens || []).filter((g) => g.arr);
  if (!gens.length) return;
  const secs = (S.B.sections || []).slice();
  const hot = secs.slice().sort((a, b) => (b.energy || 0) - (a.energy || 0))[0];
  const from = hot ? hot.start : 0, to = Math.min(hot ? hot.end : 16, from + 8 * S.B.timing.bpb);
  const t0 = toast(tr("Вирівнюю гучність партій за вимірюванням…"));
  const meas = {};
  for (const g of gens) {
    const buf = await renderMixQuick([], from, to, (t) => t.id === g.id);
    const l = lufsOf(buf);
    if (l > -69) meas[g.id] = l;
  }
  const ref = gens.find((g) => g.arr.role === "drums" && meas[g.id] != null) || gens.find((g) => meas[g.id] != null);
  if (!ref) return;
  const base = meas[ref.id] - (ARG.target[ref.arr.role] || 0);
  const vols = {};
  for (const g of gens) {
    if (meas[g.id] == null) continue;
    vols[g.id] = mt(g.id).vol + (base + (ARG.target[g.arr.role] ?? -8) - meas[g.id]);
  }
  const top = Math.max(...Object.values(vols));
  const shift = top > 6 ? top - 6 : 0;
  for (const id in vols) mt(id).vol = Math.max(-30, Math.min(6, +(vols[id] - shift).toFixed(1)));
  const tq = performance.now();
  const all = await renderMixQuick([], from, to);
  const load = (performance.now() - tq) / 1000 / Math.max(0.5, (to - from) * period());
  const L = lufsOf(all);
  if (L > -69) S.mix.master.vol = Math.max(-18, Math.min(6, +((S.mix.master.vol || 0) + (-13 - L)).toFixed(1)));
  S.mix.arr.balanced = true;
  saveMix();
  applyGains();
  if (typeof renderHeads === "function") renderHeads();
  toast(tr("Гучність партій вирівняно: кожну партію виміряно окремо й зведено за жанровим балансом."));
  const synths = tracksAll().filter((t) => mt(t.id) && mt(t.id).inst && mt(t.id).inst.type === "synth").length;
  if (synths && (load > 0.45 || (navigator.hardwareConcurrency || 8) <= 4)) {
    toast(tr("Процесор може не встигати відтворювати всі синтезатори одночасно. Заморозити їх у готовий звук? Ноти залишаться, розморозити можна будь-коли."), false, [tr("Заморозити"), () => arrLighten()]);
  }
}

function arrSections() {
  const meta = S.mix && S.mix.arr && S.mix.arr.meta;
  return meta ? meta.sections : [];
}

function openArrRegen(opts = {}) {
  if (!S.mix || !S.mix.arr) return toast("Цей проєкт створено не генератором партій. Скористайтеся «Додати партії».", true);
  const gens = (S.mix.gens || []).filter((g) => g.arr);
  const secs = arrSections();
  const pre = opts.tid ? [opts.tid] : gens.filter((g) => !g.arr.locked).map((g) => g.id);
  const m = sgModal("arr-regen", tr("Перегенерувати партії"), `
    <p class="muted small">${tr("Нові ноти будуються на тих самих акордах, формі й темпі. Інструменти, ефекти, гучність і ваші інші партії не змінюються. Бас і 808 ідуть за бочкою з поточної партії барабанів, разом із вашими правками. Будь-яку зміну можна скасувати Ctrl+Z.")}</p>
    <label>${tr("Де")} <select id="arr-scope"><option value="">${tr("Уся пісня")}</option>${secs.map((s) => `<option value="${s.id}" ${opts.sec === s.id ? "selected" : ""}>${escapeHtml(tr(s.name_ua))} (${tr("такт")} ${s.start_bar + 1}–${s.start_bar + s.bars})</option>`).join("")}</select></label>
    <div class="sg-chips arr-parts">${gens.map((g) => `<button class="chip ${pre.includes(g.id) ? "on" : ""}" data-g="${g.id}" ${g.arr.locked ? "disabled" : ""} data-hint="${escapeHtml(g.arr.locked ? tr("Партію заблоковано — розблокуйте її в меню доріжки") : tr("Перегенерувати цю партію"))}">${g.arr.locked ? "🔒 " : ""}${escapeHtml(tr(g.name))}</button>`).join("")}</div>
    <label data-hint="${escapeHtml(tr("Більше деталей, варіацій і контрмелодій або простіші партії"))}">${tr("Насиченість")} <input type="range" id="arr-cx" min="0" max="1" step="0.05" value="${S.mix.arr.meta.complexity ?? 0.55}"></label>
    <div class="row-end"><button class="btn primary" id="arr-go">${tr("Перегенерувати")}</button></div>`, "arr-card");
  $$("[data-g]", m).forEach((b) => b.onclick = () => b.classList.toggle("on"));
  $("#arr-go", m).onclick = async () => {
    const ids = $$("[data-g].on", m).map((b) => b.dataset.g);
    if (!ids.length) return toast("Виберіть хоча б одну партію.", true);
    const sec = $("#arr-scope", m).value || null;
    const roles = ids.map((id) => gens.find((g) => g.id === id).arr.role);
    const dg = (S.mix.gens || []).find((g) => g.arr && g.arr.role === "drums");
    const kicks = dg ? dg.notes.filter((n) => n[2] === 35 || n[2] === 36).map((n) => n[0]) : null;
    const r = await api.post(`/api/project/${S.pid}/arrange/regen`, { roles, kicks, sections: sec ? [sec] : null, seed: Math.floor(Math.random() * 2e9) + 1, complexity: +$("#arr-cx", m).value }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(r.error, true);
    arrApply(r, ids, gens);
    m.hidden = true;
  };
}

function arrApply(r, ids, gens) {
  pushUndo("перегенерація партій");
  const pad = S.B.timing.pad / S.B.timing.period;
  const inR = (b) => r.ranges.some(([a, z]) => b >= a + pad - 1e-6 && b < z + pad - 1e-6);
  let n = 0;
  for (const p of r.parts) {
    const g = gens.find((x) => x.arr.role === p.role && ids.includes(x.id));
    if (!g || g.arr.locked) continue;
    g.notes = g.notes.filter((x) => !inR(x[0])).concat(p.notes.map((x) => [+(x[0] + pad).toFixed(5), x[1], x[2], x[3]])).sort((a, b) => a[0] - b[0] || a[2] - b[2]);
    g.rev = (g.rev || 0) + 1;
    n++;
  }
  _tracksKey = "";
  afterEdit(true);
  toast(`${tr("Перегенеровано партій")}: ${n}. ${tr("Не сподобалось — Ctrl+Z повертає попередній варіант.")}`);
}

function arrToggleLock(g) {
  pushUndo(g.arr.locked ? "розблокування партії" : "блокування партії");
  g.arr.locked = !g.arr.locked;
  afterEdit();
  toast(g.arr.locked ? tr("Партію заблоковано: перегенерація її не змінить.") : tr("Партію розблоковано."));
}

function arrTrackItems(t) {
  const g = S.mix && (S.mix.gens || []).find((x) => x.id === t.id && x.arr);
  const out = [];
  if (g && S.mix.arr) {
    out.push([tr("Перегенерувати партію…"), () => openArrRegen({ tid: g.id })]);
    out.push([g.arr.locked ? tr("Розблокувати партію") : tr("Заблокувати партію від перегенерації"), () => arrToggleLock(g)]);
  }
  return out;
}

function openArrAdd() {
  const has = new Set((S.mix && S.mix.gens || []).filter((g) => g.arr).map((g) => g.arr.role));
  const opts = typeof SG_PRESETS !== "undefined" ? SG_PRESETS.map((p, i) => `<option value="${escapeHtml(p.n)}">${escapeHtml(tr(p.n))}</option>`).join("") : "";
  const m = sgModal("arr-add", tr("Додати партії"), `
    <p class="muted small">${tr("InkBeat складе нові MIDI-партії за акордами, тактами й секціями цього проєкту — і для створених тут проєктів, і для розібраних пісень. Кожна партія стане окремою доріжкою з інструментом і ефектами.")}</p>
    <label>${tr("Стиль")} <select id="arr-add-st">${opts}</select></label>
    <div class="sg-chips arr-parts">${ARG.roles.map(([k, n]) => `<button class="chip ${["bass", "chords", "drums"].includes(k) && !has.has(k) ? "on" : ""}" data-r="${k}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <div class="row-end"><button class="btn primary" id="arr-add-go">${tr("Додати")}</button></div>`, "arr-card");
  $$("[data-r]", m).forEach((b) => b.onclick = () => b.classList.toggle("on"));
  $("#arr-add-go", m).onclick = async () => {
    const roles = $$("[data-r].on", m).map((b) => b.dataset.r);
    if (!roles.length) return toast("Виберіть, які партії додати.", true);
    const btn = $("#arr-add-go", m);
    btn.disabled = true;
    const r = await api.post(`/api/project/${S.pid}/arrange/add`, { roles, preset: $("#arr-add-st", m).value, seed: Math.floor(Math.random() * 2e9) + 1 }).catch((e) => ({ error: e.message }));
    btn.disabled = false;
    if (r.error) return toast(r.error, true);
    pushUndo("нові партії");
    if (!S.mix.gens) S.mix.gens = [];
    const P = period();
    for (const p of r.parts) {
      const id = uid("gen");
      S.mix.gens.push({ id, name: `${tr(p.name)} · ${tr(r.genre)}`, color: p.color, role: p.role, is_drums: p.is_drums, program: p.program, notes: p.notes, spec: { type: "arr", role: p.role } });
      S.mix.tracks[id] = { vol: p.vol, pan: p.pan, mute: false, solo: false, mode: "midi", fx: p.fx, inst: p.inst, source: null, notes: null,
        clips: [{ id: uid("c"), start: 0, src: -S.B.timing.pad, dur: (arrEnd() + 16) * P, gain: 0, fi: 5e-3, fo: 5e-3, mute: false }] };
      if (p.glide) S.mix.tracks[id].mfx = [{ type: "glide", on: true, time: 0.07 }];
    }
    arrHydrate(S.mix);
    _tracksKey = "";
    m.hidden = true;
    afterEdit(true);
    await loadInstrumentBuffers();
    toast(`${tr("Додано партій")}: ${r.parts.length}.${r.fallbacks && r.fallbacks.length ? " " + r.fallbacks.map(tr).join(" ") : ""}`);
  };
}

(function arrMenus() {
  if (typeof MENUS === "undefined") return;
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Полегшити відтворення: заморозити синтезатори", needProject(() => arrLighten())], ["Додати партії за акордами…", needProject(() => openArrAdd())], ["Перегенерувати партії…", needProject(() => openArrRegen())], ["Додати вокал аудіодоріжкою (гібрид)…", needProject(() => openArrVocal())]]);
})();
