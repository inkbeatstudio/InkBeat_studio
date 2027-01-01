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
    <p class="muted small sga-lead">Повноцінний проєкт, який можна правити нота за нотою: MIDI-партії, інструменти, ефекти й мікс. Працює без інтернету.</p>
    <div class="sga-row">
      <label data-hint="Кількість долей у такті. 3/4 — вальс і багато кінематографічної музики, 4/4 — більшість сучасних пісень, 6/8 і 12/8 — пісні з «гойдалкою» на три (балади, фолк, блюз, шафл). Темп і тут вказується в четвертних, як у більшості музичних програм">Розмір <select id="sga-meter">${["2/4", "3/4", "4/4", "5/4", "7/4", "6/8", "12/8"].map((v) => `<option value="${v}" ${arrMeterVal(a.meter) === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label data-hint="Наскільки щільно й гучно звучать кульмінації. Ліворуч — спокійніше, праворуч — потужніше">Енергія <input type="range" id="sga-energy" min="0.2" max="1" step="0.05" value="${a.energy ?? 0.75}"></label>
      <label data-hint="Скільки варіантів композиції скласти й порівняти перед вибором найкращого. Швидко — один варіант. Студія — 10, найкращі два ще й порівнюються за звучанням. Максимум — 24, за звучанням порівнюються три; це довше">Якість <select id="sga-quality"><option value="fast">${tr("Швидко")}</option><option value="studio" ${(a.quality || "studio") === "studio" ? "selected" : ""}>${tr("Студія")}</option><option value="ultimate" ${a.quality === "ultimate" ? "selected" : ""}>${tr("Максимум")}</option></select></label>
      <label data-hint="Створити кілька різних варіантів одразу — кожен окремим проєктом">Варіантів <select id="sga-var">${[1, 2, 3].map((n) => `<option value="${n}" ${(a.variants || 1) === n ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      ${typeof coaVoiceSelect === "function" ? coaVoiceSelect("sga-voice", a.voice) + coaWhoSelect("sga-who", a.composer) : ""}
    </div>
    <details class="sga-more"><summary>Більше налаштувань</summary>
    <div class="sga-row">
      <label data-hint="Скільки партій і деталей: контрмелодії, арпеджіо, збивки, варіації">Насиченість <input type="range" id="sga-complex" min="0" max="1" step="0.05" value="${a.complexity ?? 0.55}"></label>
      <label data-hint="Природні мікровідхилення часу й сили удару, як у живого музиканта. 0 — ідеально рівно">Живість <input type="range" id="sga-human" min="0" max="1" step="0.05" value="${a.humanize ?? 0.5}"></label>
      <label data-hint="Найкращий — записані інструменти з пакетів звуків (рояль, струнні, гітари, баси, живі ударні), якщо їх встановлено. Легкий — лише вбудовані звуки: менше пам'яті й навантаження на процесор">Звук інструментів <select id="sga-sound"><option value="best">${tr("Найкращий")}</option><option value="light" ${a.sound === "light" ? "selected" : ""}>${tr("Легкий")}</option></select></label>
      <label data-hint="Підняти тональність в останньому приспіві на пів тону або тон — класичний прийом поп-музики й балад, щоб фінал прозвучав яскравіше. «Авто» — інколи, для пісенних стилів, якщо приспівів кілька">Підйом у фіналі <select id="sga-mod"><option value="auto">${tr("Авто")}</option><option value="on" ${a.modulate === "on" ? "selected" : ""}>${tr("Так")}</option><option value="off" ${a.modulate === "off" ? "selected" : ""}>${tr("Ні")}</option></select></label>
    </div>
    <div class="sg-chips sga-roles"><span class="muted small">Партії</span>${ARG.roles.map(([k, n]) => `<button class="chip ${off.has(k) ? "" : "on"}" data-arole="${k}" data-hint="${escapeHtml(tr("Натисніть, щоб увімкнути або вимкнути цю партію"))}">${escapeHtml(n)}</button>`).join("")}</div>
    <label class="sga-voc" data-hint="Після створення проєкту відкриється вікно, де можна написати текст і вибрати голос. Модуль «Створення пісень» заспіває його поверх вашого аранжування, а вокал стане окремою аудіодоріжкою — усі інші партії залишаться MIDI"><input type="checkbox" id="sga-voc" ${a.vocal ? "checked" : ""}> Додати вокал (аудіодоріжкою)</label>
    <div class="sg-row sga-q">
      <label class="sga-voc" data-hint="InkBeat пам'ятає короткі описи ваших попередніх композицій (лише на цьому комп'ютері) і відкидає варіанти, надто схожі на них"><input type="checkbox" id="sga-hist" ${a.history === false ? "" : "checked"}> ${tr("Не повторювати попередні ідеї")}</label>
      <label class="sga-voc" data-hint="Програма пам'ятає ваші оцінки 👍 і 👎 (лише на цьому комп'ютері) і серед кандидатів трохи частіше вибирає схожі на ті, що сподобалися"><input type="checkbox" id="sga-taste" ${a.taste === false ? "" : "checked"}> ${tr("Враховувати мій смак")} <span class="muted small" id="sga-taste-st"></span></label>
      <button class="btn ghost sm" id="sga-tclear" data-hint="Забути всі оцінки 👍 і 👎. Самі проєкти не змінюються">${tr("Забути мої оцінки")}</button>
      <button class="btn ghost sm" id="sga-hclear" data-hint="Забути описи попередніх композицій. Самі проєкти не видаляються">${tr("Очистити історію ідей")}</button>
    </div>
    </details>
    <div class="sga-actions"><button class="btn ghost sm" id="sga-plan" data-hint="Показати форму, акорди й інструменти до створення проєкту">Переглянути план</button><button class="btn sm" id="sga-surprise" data-hint="Один натиск: InkBeat сам вибере жанр, настрій, темп, тональність, форму й інструменти та створить редагований проєкт. Тривалість, якість і кількість варіантів беруться з налаштувань вище">Здивуй мене</button><span class="muted small" id="sga-planinfo"></span></div>
    <div id="sga-preview" class="sga-preview" hidden></div>
  </div>`;
}

function arrRequest(st, m) {
  const a = st.arr || (st.arr = {});
  Object.assign(a, { meter: $("#sga-meter", m).value, energy: +$("#sga-energy", m).value, complexity: +$("#sga-complex", m).value, humanize: +$("#sga-human", m).value,
    variants: +$("#sga-var", m).value, sound: $("#sga-sound", m).value, quality: $("#sga-quality", m).value, modulate: $("#sga-mod", m).value, voice: ($("#sga-voice", m) || {}).value || "", composer: ($("#sga-who", m) || {}).value || "", history: $("#sga-hist", m).checked, taste: $("#sga-taste", m).checked, vocal: $("#sga-voc", m).checked, exclude: ARG.roles.map(([k]) => k).filter((k) => !$(`[data-arole="${k}"]`, m).classList.contains("on")) });
  const preset = st.preset != null && typeof SG_PRESETS !== "undefined" ? SG_PRESETS[st.preset].n : null;
  const seedV = $("#sgg-seed", m).value;
  return { prompt: $("#sgg-prompt", m).value.trim(), preset, title: $("#sgg-title", m).value.trim(), bpm: +$("#sgg-bpm", m).value || null, key: $("#sgg-key", m).value || null,
    seconds: +$("#sgg-dur", m).value, meter: arrMeterVal(a.meter).split("/").map(Number), energy: a.energy, complexity: a.complexity, humanize: a.humanize, variants: a.variants, sound: a.sound, exclude: a.exclude,
    quality: a.quality, modulate: a.modulate === "on" ? true : a.modulate === "off" ? false : null, history: a.history, voice: a.voice || null, composer: a.composer || null, taste: a.taste !== false, seed: seedV === "" ? null : +seedV, exact: seedV !== "" };
}

function arrTasteStatus(m) {
  const el = $("#sga-taste-st", m);
  if (!el) return;
  api.get("/api/taste").then((t) => {
    el.textContent = t.ratings ? `(${t.likes} 👍 · ${t.dislikes} 👎${t.need ? ` · ${tr("ще")} ${t.need} ${tr("оцінки — і почне діяти")}` : ""})` : `(${tr("оцінок ще немає")})`;
  }).catch(() => {});
}
function arrBind(st, m) {
  arrTasteStatus(m);
  $$("[data-arole]", m).forEach((b) => b.onclick = () => { b.classList.toggle("on"); $("#sga-preview", m).hidden = true; });
  $("#sga-plan", m).onclick = () => arrPreview(st, m);
  $("#sga-surprise", m).onclick = () => arrGo(st, m, true);
  $("#sga-tclear", m).onclick = async () => {
    if (!(await inkConfirm(tr("Забути мої оцінки?"), `<p>${escapeHtml(tr("Програма перестане враховувати ваші 👍 і 👎, доки ви не оціните нові варіанти."))}</p>`, tr("Забути")))) return;
    await api.post("/api/taste", { reset: true }).catch(() => null);
    try { localStorage.removeItem("inkbeat.taste.rated"); } catch (e) {}
    arrTasteStatus(m);
    toast(tr("Оцінки забуто."));
  };
  $("#sga-hclear", m).onclick = async () => {
    const r = await api.post("/api/arrange/history/clear", {}).catch((e) => ({ error: e.message }));
    toast(r.error ? r.error : `${tr("Історію ідей очищено")}: ${r.removed}.`, !!r.error);
  };
}

async function arrPreview(st, m) {
  const req = arrRequest(st, m), box = $("#sga-preview", m), info = $("#sga-planinfo", m);
  info.textContent = tr("Складаю план…");
  const r = await api.post("/api/arrange/plan", req).catch((e) => ({ error: e.message }));
  info.textContent = "";
  if (r.error) return toast(r.error, true);
  const total = r.sections.reduce((s, x) => s + x.bars, 0) || 1;
  const mm = Math.floor(r.seconds / 60), ss = String(Math.round(r.seconds % 60)).padStart(2, "0");
  box.innerHTML = `<div class="sga-meta"><b>${escapeHtml(tr(r.genre_name))}</b> · ${r.bpm} BPM${r.pulse ? ` (${tr("пульс")} ${Math.round(r.pulse)})` : ""} · ${escapeHtml(r.key)} · ${r.meter.numerator}/${r.meter.denominator} · ${mm}:${ss} · ${tr("варіант")} №${r.seed}${r.modulation ? ` · ${tr("останній приспів вище на")} ${r.modulation.semitones === 1 ? tr("пів тону") : tr("тон")}` : ""}</div>
    <div class="sga-tl">${r.sections.map((s) => `<div class="sga-sec" style="flex:${s.bars};background:${s.color}" title="${escapeHtml(`${tr(s.name)}: ${s.bars} ${tr("тактів")} · ${s.roles.map((x) => tr((ARG.roles.find((y) => y[0] === x) || [x, x])[1])).join(", ")}`)}"><span>${escapeHtml(tr(s.name))}</span><i>${s.bars}</i><u style="height:${Math.round(s.energy * 100)}%"></u></div>`).join("")}</div>
    <div class="muted small">${tr("Акорди")}: ${r.chords.map(escapeHtml).join(" · ")}${r.chords.length >= 16 ? " …" : ""}</div>
    <div class="sga-insts">${r.roles.map((x) => `<span><b>${escapeHtml(tr(x.name))}</b> ${escapeHtml(tr(x.inst || ""))}</span>`).join("")}</div>
    ${arrSoundsHtml(r)}
    <div class="muted small">${tr("Щоб отримати ту саму форму й акорди, впишіть цей номер у поле «Номер варіанта».")}</div>`;
  box.hidden = false;
  st.arrSeed = r.seed;
  const ib = $("#sga-snd-go", box);
  if (ib) ib.onclick = () => arrInstallSounds(r.sounds.filter((x) => !x.installed), st, m);
}

function arrSoundsHtml(r) {
  if (r.sound === "light" || !r.sounds || !r.sounds.length) return "";
  const need = r.sounds.filter((x) => !x.installed), have = r.sounds.filter((x) => x.installed);
  const nm = (x) => x.items.length > 1 ? tr("Оркестрові струнні — секція") : tr(x.items[0].name);
  const mb = Math.round(need.reduce((a, x) => a + x.size, 0) / 1048576);
  return `<div class="sga-snd">
    ${have.length ? `<div class="small">✓ ${tr("Записані інструменти")}: ${have.map((x) => `${escapeHtml(tr(ARG.roles.find((y) => y[0] === x.role)?.[1] || x.role))} — ${escapeHtml(nm(x))}`).join("; ")}</div>` : ""}
    ${need.length ? `<div class="small">${tr("Для цього стилю є записані інструменти вищої якості")}: ${need.map((x) => `${escapeHtml(tr(ARG.roles.find((y) => y[0] === x.role)?.[1] || x.role))} — ${escapeHtml(nm(x))}`).join("; ")}.</div>
      <div class="sga-snd-row"><button class="btn sm" id="sga-snd-go" data-hint="${escapeHtml(tr("Звуки завантажуються один раз із відкритих бібліотек (вільні ліцензії) і далі працюють без інтернету в усіх проєктах. Їх можна видалити в «Браузері звуків» → «Мої пакети»"))}">${tr("Встановити")} (${mb} ${tr("МБ")})</button><span class="muted small" id="sga-snd-st"></span></div>` : ""}
  </div>`;
}

async function arrInstallSounds(list, st, m) {
  const btn = $("#sga-snd-go", m), stx = $("#sga-snd-st", m);
  if (!list.length) return;
  btn.disabled = true;
  const groups = new Map();
  for (const x of list) for (const it of x.items) { if (!groups.has(it.pack)) groups.set(it.pack, new Set()); groups.get(it.pack).add(it.inst); }
  const packs = [...groups.entries()];
  try {
    for (let k = 0; k < packs.length; k++) {
      const [pack, only] = packs[k];
      const r = await api.post("/api/content/install", { pack, only: [...only] });
      if (r.error) throw new Error(r.error);
      for (;;) {
        await new Promise((x) => setTimeout(x, 700));
        const j = await api.get(`/api/process/${r.job}`);
        stx.textContent = `${tr("Встановлюю звуки")} ${k + 1}/${packs.length}… ${Math.round((j.progress || 0) * 100)}%`;
        if (j.status === "done") break;
        if (j.status === "error") throw new Error(j.error || tr("Не вдалося."));
      }
    }
    toast(tr("Записані інструменти встановлено. Вони вже працюватимуть у новому проєкті."));
    await arrPreview(st, m);
  } catch (e) {
    toast(tr("Не вдалося встановити") + ": " + e.message, true);
    btn.disabled = false;
    stx.textContent = "";
  }
}

function arrMeterVal(v) {
  if (typeof v === "number") return v === 6 ? "6/8" : `${v}/4`;
  return ["2/4", "3/4", "4/4", "5/4", "7/4", "6/8", "12/8"].includes(v) ? v : "4/4";
}

async function arrGo(st, m, surprise = false) {
  let req = arrRequest(st, m);
  if (surprise) req = { ...req, prompt: "", preset: null, title: req.title, bpm: null, key: null, meter: [4, 4], energy: null, complexity: null, exclude: [], surprise: true, seed: null, exact: false };
  else if (!req.prompt && req.preset == null) return toast("Опишіть стиль або виберіть готовий стиль, або натисніть «Здивуй мене».", true);
  if (!surprise && st.arrSeed && req.seed == null && !$("#sga-preview", m).hidden) { req.seed = st.arrSeed; req.exact = true; }
  if (req.composer && typeof coaEnsure === "function" && !(await coaEnsure())) return;
  const res = $("#sgg-res", m);
  res.hidden = true;
  let jid = null, stop = false;
  const upd = sgBusy(m, "Створюю редагований проєкт…", () => { stop = true; if (jid) api.post(`/api/process/${jid}/cancel`, {}).catch(() => {}); });
  upd(0, "Створюю редагований проєкт…");
  try {
    const r = await api.post("/api/arrange/generate", { ...req, auto_balance: false, soundprint: typeof autoLevel !== "function" || autoLevel() !== "manual" });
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
      ${list.map((p, i) => `<div class="sga-res-row"><span>${escapeHtml(p.title)} <span class="muted small">${escapeHtml(tr(p.genre))} · ${p.bpm} BPM · ${escapeHtml(p.key)} · №${p.seed}${p.candidates > 1 ? ` · ${tr("найкращий із")} ${p.candidates}` : ""}${p.heard > 1 ? ` · ${tr("звучання порівняно")}` : ""}</span></span><button class="btn ${i === 0 ? "primary" : "ghost"} sm" data-open="${escapeHtml(p.pid)}">${tr("Відкрити")}</button></div>`).join("")}
      ${warn.length ? `<details class="muted small"><summary>${tr("Що замінено")} (${warn.length})</summary>${[...new Set(warn)].map((w) => `<div>${escapeHtml(tr(w))}</div>`).join("")}</details>` : ""}`;
    res.hidden = false;
    $$("[data-open]", res).forEach((b) => b.onclick = () => arrOpen(b.dataset.open, m, st));
    if (list.length === 1) arrOpen(list[0].pid, m, st);
  } catch (e) {
    sgBusy(m, null);
    toast(e.message, true);
  }
}

const ARP = { busy: false, heavy: false, vox: false };
async function arrOpen(pid, m, st, name) {
  if (m) m.hidden = true;
  const own = !PREP.on || PREP.folded;
  if (own) prepOpen({ name: name || "", stages: PREP_STAGES.slice(1) });
  ARP.busy = true;
  const voc = st && st.arr && st.arr.vocal;
  try {
    prepStep("sounds", 0, "Відкриваю проєкт…");
    await openProject(pid);
    prepName((S.B && S.B.project.title) || name);
    await loadInstrumentBuffers(null, (a, b) => prepStep("sounds", b ? 0.1 + 0.9 * a / b : 1, "Завантажую звуки інструментів…")).catch((e) => console.warn(e));
    prepStep("level", 0, "Слухаю кожну партію окремо…");
    await arrAutoGain(false, (f, t) => prepStep("level", f, t)).catch((e) => console.warn(e));
    if (ARP.vox) { arrVocalSpace(); ARP.vox = false; }
    prepStep("polish", 0, "Аналізую мікс…");
    if (typeof docAfterCreate === "function") await docAfterCreate((f, t) => prepStep("polish", f, t));
    prepStep("ready", 0, "Готую звук до відтворення…");
    if (ARP.heavy) await arrLighten((f) => prepStep("ready", 0.8 * f, "Готую синтезатори, щоб відтворення не переривалося…")).catch((e) => console.warn(e));
    prepStep("ready", 0.85, "Зберігаю проєкт…");
    if (typeof flushMix === "function") await flushMix().catch((e) => console.warn(e));
    prepStep("ready", 1, "Готово");
  } finally {
    ARP.heavy = false;
    ARP.busy = false;
    if (S.pid === pid) { S.playBeat = 0; draw(); updatePos(); }
    prepClose();
  }
  if (voc) openArrVocal({ prompt: st.prompt, lang: st.lang });
}

const ARG_REF = {
  pop: { lufs: -13.5, style: "neutral", c: [[25, -9], [40, 4.5], [60, 8], [100, 9], [200, 4], [400, 2.5], [1000, -2.5], [2500, -4.5], [5000, -5.5], [10000, -10], [16000, -13]] },
  rnb: { lufs: -14, style: "warm", c: [[25, -6.5], [40, 4], [60, 9], [100, 9.5], [200, 6], [400, 0.5], [1000, -2], [2500, -4], [5000, -7.5], [10000, -11], [16000, -13.5]] },
  rock: { lufs: -13, style: "neutral", c: [[25, -10.5], [40, 1], [60, 5.5], [100, 7], [200, 3], [400, 0], [1000, -2], [2500, -1], [5000, -5], [10000, -9], [16000, -11.5]] },
  folk: { lufs: -15, style: "warm", c: [[25, -9], [40, -1.5], [60, 6], [100, 8.5], [200, 7.5], [400, 4], [1000, -2.5], [2500, -6], [5000, -9], [10000, -12], [16000, -16]] },
  ballad: { lufs: -15.5, style: "warm", c: [[25, -8], [40, 2], [60, 8], [100, 9], [200, 6], [400, 4.5], [1000, -1.5], [2500, -5.5], [5000, -9.5], [10000, -11.5], [16000, -16.5]] },
  cine: { lufs: -15, style: "wide", c: [[25, -9.5], [40, 2], [60, 5.5], [100, 7.5], [200, 3], [400, 1.5], [1000, -1], [2500, -4], [5000, -6], [10000, -8.5], [16000, -11.5]] },
  lofi: { lufs: -14.5, style: "warm", c: [[25, -7.5], [40, 3], [60, 7.5], [100, 7.5], [200, 6], [400, 3.5], [1000, -2], [2500, -5], [5000, -9], [10000, -13], [16000, -18.5]] },
  house: { lufs: -12.5, style: "neutral", c: [[25, -6.5], [40, 6.5], [60, 9], [100, 8.5], [200, 4], [400, 2.5], [1000, -2], [2500, -4.5], [5000, -6.5], [10000, -7.5], [16000, -9]] },
  techno: { lufs: -12.5, style: "neutral", c: [[25, -10.5], [40, 0], [60, 9.5], [100, 9], [200, 2.5], [400, -0.5], [1000, -4], [2500, -4], [5000, -2.5], [10000, -5], [16000, -7.5]] },
  trance: { lufs: -12.5, style: "wide", c: [[25, -7], [40, 5.5], [60, 8], [100, 7], [200, 4], [400, 3], [1000, -2], [2500, -5.5], [5000, -5.5], [10000, -4.5], [16000, -8]] },
  trap: { lufs: -13, style: "neutral", c: [[25, 3.5], [40, 11], [60, 12], [100, 11], [200, 3.5], [400, 0.5], [1000, -3], [2500, -5], [5000, -6.5], [10000, -8.5], [16000, -10]] },
  dnb: { lufs: -12.5, style: "neutral", c: [[25, -6], [40, 6.5], [60, 11], [100, 10.5], [200, 3.5], [400, 0.5], [1000, -3.5], [2500, -3], [5000, -4.5], [10000, -5], [16000, -7.5]] },
  dubstep: { lufs: -12.5, style: "neutral", c: [[25, 0], [40, 7.5], [60, 9.5], [100, 7], [200, 2.5], [400, 1.5], [1000, -2.5], [2500, -3], [5000, -3.5], [10000, -4], [16000, -5.5]] },
  latin: { lufs: -13, style: "neutral", c: [[25, -8], [40, 3.5], [60, 9], [100, 9], [200, 4.5], [400, 1.5], [1000, -3], [2500, -5], [5000, -5], [10000, -11], [16000, -16.5]] },
  afro: { lufs: -13.5, style: "warm", c: [[25, -10], [40, 1.5], [60, 8], [100, 8.5], [200, 4.5], [400, 0.5], [1000, -2], [2500, -4.5], [5000, -4.5], [10000, -8], [16000, -10.5]] },
};

const ARG_PEAK_GAP = { perc: 8, fx: 6, counter: 4, pad: 3, arp: 3, chords: 0, lead: 1 };

function arrRefCurve(arch) {
  const R = ARG_REF[arch] || ARG_REF.pop, c = R.c;
  const at = (f) => {
    if (f <= c[0][0]) return c[0][1];
    for (let i = 1; i < c.length; i++) if (f <= c[i][0]) { const t = Math.log(f / c[i - 1][0]) / Math.log(c[i][0] / c[i - 1][0]); return c[i - 1][1] + (c[i][1] - c[i - 1][1]) * t; }
    return c[c.length - 1][1];
  };
  const v = THIRD.map(at), mean = v.slice(6, 26).reduce((a, b) => a + b, 0) / 20;
  return v.map((x) => x - mean);
}

function arrRefWindow(buf, sec = 16) {
  const sr = buf.sampleRate, L = buf.getChannelData(0), R = buf.numberOfChannels > 1 ? buf.getChannelData(1) : L;
  const win = Math.min(L.length, Math.floor(sec * sr)), hop = sr;
  let best = 0, be = -1;
  for (let s = 0; s + win <= L.length; s += hop) {
    let e = 0;
    for (let i = s; i < s + win; i += 64) e += L[i] * L[i] + R[i] * R[i];
    if (e > be) { be = e; best = s; }
  }
  const out = new AudioBuffer({ numberOfChannels: Math.min(2, buf.numberOfChannels), length: win, sampleRate: sr });
  for (let c = 0; c < out.numberOfChannels; c++) out.copyToChannel(buf.getChannelData(c).subarray(best, best + win), c);
  return out;
}

async function arrRefTarget(file) {
  const ab = await file.arrayBuffer();
  const ctx = new OfflineAudioContext(2, 128, 44100);
  const buf = await ctx.decodeAudioData(ab);
  if (buf.duration < 8) throw new Error(tr("Пісня-зразок має бути довшою за 8 секунд."));
  const part = arrRefWindow(buf);
  const lufs = lufsOf(part);
  if (!Number.isFinite(lufs) || lufs < -60) throw new Error(tr("У пісні-зразку майже немає звуку."));
  return { name: file.name, curve: thirdOctave(part, 30), lufs, clean: Math.min(ARG_REF_LOUD, lufs) };
}

const ARG_REF_LOUD = -8;

async function arrMixRef(opts = {}) {
  if (!S.mix || !S.B) return;
  const arch = opts.arch || (S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.arch) || "pop";
  const own = !opts.ref && !opts.arch && S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.tone;
  const R0 = ARG_REF[arch] || ARG_REF.pop, ref = opts.ref || (own && own.curve && own.curve.length === THIRD.length ? { curve: own.curve, lufs: own.lufs, clean: Math.max(-15, Math.min(-12.5, own.lufs)) } : null);
  const R = Object.assign({}, R0, ref ? { lufs: ref.clean } : {}, Number.isFinite(opts.lufs) ? { lufs: opts.lufs } : {});
  const secs = (S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.sections) || [];
  const bpb = S.B.timing.bpb, hot = secs.length ? secs.reduce((a, b) => (b.energy > a.energy ? b : a)) : null;
  const from = hot ? hot.start_bar * bpb : 0, to = hot ? Math.min(hot.start_bar * bpb + 16 * bpb, (hot.start_bar + hot.bars) * bpb) : Math.min(arrEnd(), 32 * bpb);
  const keep = (S.mix.master.fx || []).filter((f) => !String(f.preset || "").startsWith("Мастеринг") && f.preset !== "Під жанр" && f.preset !== "Під зразок" && !["Тепліше", "Master: делікатно"].includes(f.preset));
  const vol0 = S.mix.master.vol || 0;
  S.mix.master.vol = 0;
  const raw = await renderMixQuick([], from, to);
  const dark = S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.mood === "dark";
  const mine = thirdOctave(raw, 30), target = ref ? ref.curve : arrRefCurve(arch).map((v, i) => v + (dark ? (THIRD[i] < 220 ? 1 : THIRD[i] > 2500 ? -1.2 * Math.min(2.4, Math.log2(THIRD[i] / 2500) + 0.6) : 0) : 0));
  const rawd = target.map((t, i) => t - mine[i]);
  const diff = rawd.map((_, i) => {
    let s = 0, n = 0;
    for (let k = Math.max(0, i - 1); k <= Math.min(rawd.length - 1, i + 1); k++) { const w = k === i ? 2 : 1; s += rawd[k] * w; n += w; }
    return Math.max(-9, Math.min(9, s / n));
  });
  const amt = opts.amount ?? 0.75;
  const g = (f) => {
    const x = Math.log2(f / THIRD[0]) * 3, i = Math.max(0, Math.min(THIRD.length - 1, Math.floor(x))), t = Math.max(0, Math.min(1, x - i));
    const a = diff[i], b = diff[Math.min(THIRD.length - 1, i + 1)];
    return Math.max(-4.5, Math.min(4.5, (a + (b - a) * t) * amt));
  };
  const eq = Plugins.newFx("eq", null);
  eq.preset = ref ? "Під зразок" : "Під жанр";
  eq.params.bands = [
    { type: "highpass", f: 25, g: 0, q: 0.71, on: true },
    { type: "lowshelf", f: 58, g: +g(48).toFixed(1), q: 0.7, on: true },
    { type: "peaking", f: 105, g: +g(105).toFixed(1), q: 1.4, on: true },
    { type: "peaking", f: 190, g: +g(190).toFixed(1), q: 1.4, on: true },
    { type: "peaking", f: 320, g: +g(320).toFixed(1), q: 1.4, on: true },
    { type: "peaking", f: 560, g: +g(560).toFixed(1), q: 1.1, on: true },
    { type: "peaking", f: 1400, g: +g(1400).toFixed(1), q: 0.9, on: true },
    { type: "peaking", f: 3500, g: +g(3500).toFixed(1), q: 0.9, on: true },
    { type: "peaking", f: 7000, g: +g(7000).toFixed(1), q: 1, on: true },
    { type: "highshelf", f: 11000, g: +g(12500).toFixed(1), q: 0.7, on: true },
  ];
  const pre = [eq].concat(keep);
  const base = await masterOver(raw, pre);
  const L0 = lufsOf(base);
  let off = Math.max(-12, Math.min(14, R.lufs - L0 + 1)), L1 = L0, chain = null, last = base;
  for (let k = 0; k < 5; k++) {
    chain = pre.concat(masterChain(R.style, off).filter((f) => f.type !== "eq"));
    const out = await masterOver(raw, chain);
    last = out;
    L1 = lufsOf(out);
    if (Math.abs(R.lufs - L1) < 0.4) break;
    off = Math.max(-12, Math.min(14, off + (R.lufs - L1) * 1.15));
  }
  if (!Number.isFinite(L1)) { S.mix.master.vol = vol0; return null; }
  const FQ = [0, 48, 105, 190, 320, 560, 1400, 3500, 7000, 12500];
  let devNow = arrCurveDev(target, thirdOctave(last, 30));
  for (let pass = 0; pass < 2; pass++) {
    const fin = thirdOctave(last, 30), d2 = arrSmooth(target.map((t, i) => Math.max(-9, Math.min(9, t - fin[i]))), 1);
    const m2 = d2.slice(6, 26).reduce((a, b) => a + b, 0) / 20;
    const at = (f) => {
      const x = Math.log2(f / THIRD[0]) * 3, i = Math.max(0, Math.min(THIRD.length - 1, Math.floor(x))), t = Math.max(0, Math.min(1, x - i));
      return (d2[i] + (d2[Math.min(THIRD.length - 1, i + 1)] - d2[i]) * t) - m2;
    };
    const old = eq.params.bands.map((b) => b.g);
    eq.params.bands.forEach((b, i) => { if (i > 0) b.g = +Math.max(-6, Math.min(6, b.g + at(FQ[i]) * amt)).toFixed(1); });
    let c2 = pre.concat(masterChain(R.style, off).filter((f) => f.type !== "eq")), o2 = await masterOver(raw, c2), L2 = lufsOf(o2);
    if (Number.isFinite(L2) && Math.abs(R.lufs - L2) >= 0.4) {
      const off2 = Math.max(-12, Math.min(14, off + (R.lufs - L2) * 0.95));
      const c3 = pre.concat(masterChain(R.style, off2).filter((f) => f.type !== "eq")), o3 = await masterOver(raw, c3), L3 = lufsOf(o3);
      if (Number.isFinite(L3)) { c2 = c3; o2 = o3; L2 = L3; off = off2; }
    }
    const dv = Number.isFinite(L2) ? arrCurveDev(target, thirdOctave(o2, 30)) : Infinity;
    if (dv < devNow - 0.05) { chain = c2; last = o2; L1 = L2; devNow = dv; }
    else { eq.params.bands.forEach((b, i) => { b.g = old[i]; }); break; }
  }
  S.mix.master.fx = chain;
  S.mix.arr = S.mix.arr || {};
  S.mix.arr.mixref = Object.assign({ arch, lufs: +L1.toFixed(1), eq: eq.params.bands.map((b) => b.g) }, ref ? { ref: ref.name, ref_lufs: +ref.lufs.toFixed(1) } : {});
  saveMix();
  if (typeof renderDock === "function") renderDock();
  return { lufs: L1, bands: eq.params.bands, low: eq.params.bands[1].g, mid: (eq.params.bands[5].g + eq.params.bands[6].g) / 2, high: eq.params.bands[9].g, dev0: arrCurveDev(target, mine), dev1: devNow };
}

function arrSmooth(v, r = 2) {
  return v.map((_, i) => {
    let s = 0, n = 0;
    for (let k = Math.max(0, i - r); k <= Math.min(v.length - 1, i + r); k++) { const w = k === i ? 2 : 1; s += v[k] * w; n += w; }
    return s / n;
  });
}

function arrCurveDev(a, b) {
  const d = arrSmooth(a.map((x, i) => x - b[i]));
  const c = d.slice(2, d.length - 1);
  const m = c.reduce((x, y) => x + y, 0) / c.length;
  return Math.sqrt(c.reduce((x, y) => x + (y - m) * (y - m), 0) / c.length);
}

function arrBandPow(buf) {
  const N = 8192, sr = buf.sampleRate, L = buf.getChannelData(0), R = buf.numberOfChannels > 1 ? buf.getChannelData(1) : L;
  const acc = new Float64Array(N / 2);
  const step = Math.max(N / 2, Math.floor((L.length - N) / 24));
  let fr = 0;
  for (let s = 0; s + N < L.length; s += step) {
    const re = new Float64Array(N), im = new Float64Array(N);
    for (let i = 0; i < N; i++) re[i] = (L[s + i] + R[s + i]) * 0.5 * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / N));
    fft(re, im);
    for (let k = 0; k < N / 2; k++) acc[k] += re[k] * re[k] + im[k] * im[k];
    fr++;
  }
  return THIRD.map((fc) => {
    const a = fc / Math.pow(2, 1 / 6), b = fc * Math.pow(2, 1 / 6);
    let s = 0, n = 0;
    for (let k = Math.max(1, Math.floor(a * N / sr)); k <= Math.min(N / 2 - 1, Math.ceil(b * N / sr)); k++) { s += acc[k]; n++; }
    return (n ? s / n * (b - a) : 0) / Math.max(1, fr) + 1e-20;
  });
}

function arrTonalFit(vols, vol0, spec, target, gens) {
  const ids = Object.keys(vols).filter((id) => spec[id]);
  if (ids.length < 2) return {};
  const lo = 2, hi = THIRD.length - 1;
  const role = Object.fromEntries(gens.map((g) => [g.id, g.arr.role]));
  const vr = (id) => ({ drums: [-0.5, 2], bass: [-3, 1], fx: [-2, 1], perc: [-3, 0], counter: [-3, 0], pad: [-1.5, 2], chords: [-1, 3], arp: [-1.5, 3], lead: [-1, 2] })[role[id]] || [-3, 3];
  const SL = THIRD.map((f) => 1 / (1 + Math.pow(f / 120, 2))), SH = THIRD.map((f) => 1 / (1 + Math.pow(5500 / f, 2)));
  const SM = THIRD.map((f) => Math.exp(-0.5 * Math.pow(Math.log2(f / 280) / 0.7, 2)));
  const P = Object.fromEntries(ids.map((id) => [id, spec[id].map((p) => p * Math.pow(10, (vols[id] - vol0[id]) / 10))]));
  const st = Object.fromEntries(ids.map((id) => [id, { v: 0, l: 0, m: 0, h: 0 }]));
  const cost = () => {
    const dev = [];
    for (let b = lo; b <= hi; b++) {
      let m = 0;
      for (const id of ids) { const x = st[id]; m += P[id][b] * Math.pow(10, (x.v + x.l * SL[b] + x.m * SM[b] + x.h * SH[b]) / 10); }
      dev.push(10 * Math.log10(m) - target[b]);
    }
    const c = dev.reduce((a, x) => a + x, 0) / dev.length;
    let e = 0;
    for (let i = 0; i < dev.length; i++) { const w = i + lo < 4 ? 0.4 : 1; e += w * (dev[i] - c) * (dev[i] - c); }
    let reg = 0;
    for (const id of ids) { const x = st[id]; reg += 0.06 * x.v * x.v + 0.03 * x.l * x.l + 0.03 * x.m * x.m + 0.03 * x.h * x.h; }
    return e / dev.length + reg;
  };
  const span = { v: vr, l: (id) => role[id] === "bass" || role[id] === "drums" ? [-6, 3] : [-9, 2], m: () => [-6, 2], h: (id) => role[id] === "bass" ? [-3, 2] : [-4, 4] };
  for (let it = 0; it < 8; it++) {
    let moved = false;
    for (const id of ids) for (const k of ["v", "l", "m", "h"]) {
      const [a, b] = span[k](id);
      let best = st[id][k], bc = cost();
      const keep = st[id][k];
      for (let x = a; x <= b + 1e-9; x += 0.5) {
        st[id][k] = x;
        const c = cost();
        if (c < bc - 1e-6) { bc = c; best = x; }
      }
      st[id][k] = best;
      if (best !== keep) moved = true;
    }
    if (!moved) break;
  }
  return st;
}

function arrApplyTone(id, x) {
  const m = mt(id);
  if (!m) return;
  m.fx = (m.fx || []).filter((f) => f.preset !== "Тембр під жанр");
  if (Math.abs(x.l) < 0.25 && Math.abs(x.h) < 0.25 && Math.abs(x.m || 0) < 0.25) return;
  const eq = Plugins.newFx("eq", null);
  eq.preset = "Тембр під жанр";
  eq.params.bands = [
    { type: "highpass", f: 30, g: 0, q: 0.71, on: false },
    { type: "lowshelf", f: 120, g: +x.l.toFixed(1), q: 0.7, on: Math.abs(x.l) >= 0.25 },
    { type: "peaking", f: 280, g: +(x.m || 0).toFixed(1), q: 0.9, on: Math.abs(x.m || 0) >= 0.25 },
    { type: "peaking", f: 2500, g: 0, q: 1, on: false },
    { type: "highshelf", f: 5500, g: +x.h.toFixed(1), q: 0.7, on: Math.abs(x.h) >= 0.25 },
    { type: "lowpass", f: 18000, g: 0, q: 0.71, on: false },
  ];
  m.fx.push(eq);
}

const ARG_REF_NAMES = [["pop", "Поп"], ["rnb", "R&B"], ["rock", "Рок"], ["folk", "Фолк, акустика"], ["ballad", "Балада"], ["cine", "Кіно, оркестр"], ["lofi", "Лоу-фай, чилаут"], ["house", "Хаус"], ["techno", "Техно"], ["trance", "Транс, EDM"], ["trap", "Трап, реп"], ["dnb", "Драм-н-бейс"], ["dubstep", "Бас-музика"], ["latin", "Латина, реґетон"], ["afro", "Афробітс"]];

function openArrMixRef() {
  if (!S.pid || !S.B) return toast("Спершу відкрийте проєкт.", true);
  const cur = (S.mix.arr && S.mix.arr.meta && S.mix.arr.meta.arch) || (S.mix.arr && S.mix.arr.mixref && S.mix.arr.mixref.arch) || "pop";
  const m = sgModal("arr-mixref", tr("Зведення під жанр або зразок"), `
    <p class="muted small">${tr("InkBeat зведе фрагмент проєкту, виміряє баланс частот і гучність і порівняє їх із типовим балансом вибраного жанру. На Master стане еквалайзер «Під жанр», компресор і лімітер із потрібною гучністю. Поточні ефекти мастерингу буде замінено; Ctrl+Z повертає.")}</p>
    <div class="sg-row">
      <label>${tr("Жанр")} <select id="amr-arch">${ARG_REF_NAMES.map(([k, n]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${escapeHtml(tr(n))}</option>`).join("")}</select></label>
      <label data-hint="${escapeHtml(tr("Наскільки сильно наближати тембр до жанрового балансу. 50–70% — природно, 100% — максимально"))}">${tr("Сила підгонки")} <input type="range" id="amr-amt" min="0.2" max="1" step="0.05" value="0.6"></label>
    </div>
    <div class="sg-row">
      <span class="muted small">${tr("Ціль")}:</span>
      <label class="sg-radio"><input type="radio" name="amr-to" value="genre" checked> ${tr("типовий звук жанру")}</label>
      <label class="sg-radio"><input type="radio" name="amr-to" value="ref"> ${tr("пісня-зразок")}</label>
      <label class="btn ghost sm" id="amr-pick" data-hint="${escapeHtml(tr("Готова пісня, на звучання якої треба орієнтуватися: MP3, WAV, FLAC. InkBeat бере найгучніші 16 секунд і вимірює баланс частот і гучність. Самі звуки зі зразка не використовуються"))}">${tr("Вибрати файл…")} <input type="file" id="amr-file" accept="audio/*" hidden></label>
      <span class="muted small" id="amr-refst"></span>
    </div>
    <div class="muted small" id="amr-st"></div>
    <div class="row-end"><button class="btn primary" id="amr-go">${tr("Підігнати")}</button></div>`, "arr-card");
  let ref = null;
  $("#amr-file", m).onchange = async (ev) => {
    const f = ev.target.files && ev.target.files[0];
    if (!f) return;
    const rs = $("#amr-refst", m);
    rs.textContent = tr("Вимірюю зразок…");
    try {
      ref = await arrRefTarget(f);
      $$("input[name=amr-to]", m).forEach((x) => { x.checked = x.value === "ref"; });
      rs.textContent = `${ref.name} · ${ref.lufs.toFixed(1)} LUFS` + (ref.clean > ref.lufs + 0.05 ? ` (${tr("для чистого звуку ціль")} ${ref.clean.toFixed(1)} LUFS)` : "");
    } catch (e) { ref = null; rs.textContent = e.message; }
  };
  $("#amr-go", m).onclick = async () => {
    const st = $("#amr-st", m), b = $("#amr-go", m);
    b.disabled = true;
    st.textContent = tr("Зводжу й вимірюю…");
    try {
      const toRef = ($("input[name=amr-to]:checked", m) || {}).value === "ref";
      if (toRef && !ref) throw new Error(tr("Спершу виберіть файл пісні-зразка."));
      if (S.playing) stopPlay();
      pushUndo(toRef ? "зведення під зразок" : "зведення під жанр");
      const r = await arrMixRef({ arch: $("#amr-arch", m).value, amount: +$("#amr-amt", m).value, ref: toRef ? ref : null });
      if (!r) throw new Error(tr("Не вдалося виміряти звук проєкту."));
      afterEdit(true);
      const sg = (x) => (x >= 0 ? "+" : "") + x.toFixed(1);
      st.textContent = `${tr("Готово")}: ${tr("низ")} ${sg(r.low)} ${tr("дБ")}, ${tr("середина")} ${sg(r.mid)} ${tr("дБ")}, ${tr("верх")} ${sg(r.high)} ${tr("дБ")}, ${r.lufs.toFixed(1)} LUFS. ${tr("Відхилення тембру від цілі")}: ${r.dev0.toFixed(1)} → ${r.dev1.toFixed(1)} ${tr("дБ")}.`;
    } catch (e) { st.textContent = e.message; }
    b.disabled = false;
  };
}

function arrVocalSpace(quiet) {
  if (!S.mix || !S.mix.arr) return 0;
  let n = 0;
  for (const t of tracksAll()) {
    const g = (S.mix.gens || []).find((x) => x.id === t.id), role = g && g.arr && g.arr.role, m = mt(t.id);
    if (!m || !role) continue;
    const thin = role === "lead" && (g.notes || []).length < 1.5 * arrEnd() / S.B.timing.bpb;
    if (role === "lead" && !thin) { m.mute = true; n++; continue; }
    if (["lead", "chords", "pad", "arp", "counter"].includes(role) && !(m.fx || []).some((f) => f.type === "eq" && f.preset === "Місце для голосу")) {
      m.fx = m.fx || [];
      m.fx.push(Plugins.newFx("eq", "Місце для голосу"));
      n++;
    }
  }
  if (n) {
    S.mix.arr.vocalSpace = true;
    _arrCache.clear(); _tracksKey = "";
    saveMix();
    if (typeof renderHeads === "function") renderHeads();
    if (!quiet) toast(tr("Мінус під вокал: головну мелодію вимкнено, акомпанементу звільнено місце для голосу. Мелодію можна ввімкнути кнопкою M на доріжці."));
  }
  return n;
}

async function arrLighten(prog) {
  if (!S.mix || typeof freezeTrack !== "function") return;
  const list = tracksAll().filter((t) => { const m = mt(t.id); return m && !m.mute && m.inst && m.inst.type === "synth" && !(S.frozen && S.frozen[t.id]); });
  if (!list.length) return toast(tr("Синтезаторних партій, які варто заморозити, немає."));
  for (let i = 0; i < list.length; i++) { if (prog) prog(i / list.length, list[i].name); await freezeTrack(list[i], !!prog); }
  if (ARP.busy) return;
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
  const m = sgModal("arr-vocal", tr("Додати вокал"), `
    <p class="muted small">${tr("Модуль «Створення пісень» заспіває ваш текст поверх цього аранжування: InkBeat передасть йому звук проєкту, темп, тональність і розмір, потім відокремить голос і покладе його окремою аудіодоріжкою «Вокал (аудіо)». Ноти, інструменти й ефекти інших партій не змінюються. Вокал — це звук, а не ноти: його можна різати, зсувати, обробляти ефектами й автотюном.")}</p>
    ${opt.ready ? "" : `<div class="sg-warn">${tr("Модуль «Створення пісень» ще не встановлено.")} <button class="btn ghost sm" id="av-set">${tr("Відкрити модулі")}</button></div>`}
    <label>${tr("Голос і звучання")} <textarea id="av-prompt" rows="3" data-hint="${escapeHtml(tr("Опис англійською працює найточніше: жанр, голос, подача. Кнопки нижче додають підказку про голос"))}">${escapeHtml(prompt)}</textarea></label>
    <div class="sg-chips"><span class="muted small">${tr("Голос")}</span>${sgChips(SG_VOICE, "vo")}</div>
    <label>${tr("Текст пісні")} <textarea id="av-lyrics" rows="9" placeholder="[verse]&#10;…&#10;&#10;[chorus]&#10;…" data-hint="${escapeHtml(tr("Позначки [verse], [chorus], [bridge] допомагають розкласти текст по частинах пісні. Порожні частини стануть програшами"))}">${escapeHtml(st.lyrics)}</textarea></label>
    <div class="sg-chips">${SG_TAGS.map(([n, tg]) => `<button class="chip tg" data-tag="${tg}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <div class="sg-row">
      <label>${tr("Мова співу")} <select id="av-lang">${(opt.langs || []).map(([k, n]) => `<option value="${k}" ${lang === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("")}</select></label>
      <label data-hint="${escapeHtml(tr("Праворуч — програма точніше тримається вашого аранжування (темп, акорди, форма), ліворуч — вільніше співає, але вокал може розійтися з партіями"))}">${tr("Близькість до аранжування")} <input type="range" id="av-str" min="0.3" max="0.8" step="0.05" value="${st.strength}"></label>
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
      toast(tr("Вокал додано окремою аудіодоріжкою. Повну створену пісню можна послухати в Студії пісень.") + (Math.abs(j.result.shift_ms) > 5 ? ` ${tr("Зсув для збігу з тактами")}: ${j.result.shift_ms} ${tr("мс")}.` : ""));
    } catch (e) {
      bar.hidden = true;
      toast(e.message, true);
    }
    stop.hidden = true;
    go.disabled = false;
  };
}

const ARG_FX_LOUD = -18;
function arrFxKit(g) {
  const src = g.arr.role === "fx" && mt(g.id) && mt(g.id).inst && mt(g.id).inst.src;
  return !!src && src.kind === "pack" && src.pack === "fxkit";
}
async function arrAutoGain(force, prog) {
  if (!S.mix || !S.mix.arr || (S.mix.arr.balanced && !force)) return;
  if (arrHydrate(S.mix)) saveMix();
  const gens = (S.mix.gens || []).filter((g) => g.arr);
  if (!gens.length) return;
  const secs = (S.B.sections || []).slice();
  const hot = secs.slice().sort((a, b) => (b.energy || 0) - (a.energy || 0))[0];
  const from = hot ? hot.start : 0, to = Math.min(hot ? hot.end : 16, from + 8 * S.B.timing.bpb);
  const quiet = ARP.busy;
  if (!quiet) toast(tr("Вирівнюю гучність партій за вимірюванням…"));
  const meas = {}, spec = {}, vol0 = {}, peak = {};
  let heard = 0;
  const bufs = await Promise.all(gens.map((g) => renderMixQuick([], from, to, (t) => t.id === g.id).then((x) => { heard++; if (prog) prog(0.6 * heard / gens.length, `${tr("Прослухано партій")}: ${heard} ${tr("з")} ${gens.length}`); return x; })));
  for (const [k, g] of gens.entries()) {
    const buf = bufs[k];
    const l = lufsOf(buf);
    if (l > -69) { meas[g.id] = l; peak[g.id] = lufsOf.lastPeak; spec[g.id] = arrBandPow(buf); vol0[g.id] = mt(g.id).vol; }
  }
  const ref = gens.find((g) => g.arr.role === "drums" && meas[g.id] != null) || gens.find((g) => meas[g.id] != null);
  if (!ref) return;
  const aim = Object.assign({}, ARG.target, (S.mix.arr.meta && S.mix.arr.meta.role_targets) || {});
  const base = meas[ref.id] - (aim[ref.arr.role] || 0);
  const vols = {};
  for (const g of gens) {
    if (meas[g.id] == null) continue;
    vols[g.id] = mt(g.id).vol + (base + (aim[g.arr.role] ?? -8) - meas[g.id]);
  }
  const kits = new Set(gens.filter(arrFxKit).map((g) => g.id));
  const arch = (S.mix.arr.meta && S.mix.arr.meta.arch) || "pop";
  const dv = arrTonalFit(vols, vol0, spec, arrRefCurve(arch), gens);
  for (const id in dv) { vols[id] += dv[id].v; arrApplyTone(id, dv[id]); }
  S.mix.arr.tonal = dv;
  if (ref.arr.role === "drums") {
    const at = (g) => peak[g.id] + vols[g.id] - vol0[g.id], top0 = at(ref);
    for (const g of gens) {
      if (meas[g.id] == null || g === ref || g.arr.role === "bass" || kits.has(g.id)) continue;
      const over = at(g) - (top0 - (ARG_PEAK_GAP[g.arr.role] ?? 3));
      if (over > 0) vols[g.id] -= over;
    }
  }
  for (const id of kits) vols[id] = base + (aim.fx ?? 0) - ARG_FX_LOUD;
  const top = Math.max(...Object.values(vols));
  const shift = top > 6 ? top - 6 : 0;
  for (const id in vols) mt(id).vol = Math.max(-30, Math.min(6, +(vols[id] - shift).toFixed(1)));
  if (prog) prog(0.65, "Зводжу партії разом…");
  const tq = performance.now();
  const all = await renderMixQuick([], from, to);
  const load = (performance.now() - tq) / 1000 / Math.max(0.5, (to - from) * period());
  const L = lufsOf(all);
  if (L > -69) S.mix.master.vol = Math.max(-18, Math.min(6, +((S.mix.master.vol || 0) + (-13 - L)).toFixed(1)));
  S.mix.arr.balanced = true;
  saveMix();
  applyGains();
  if (typeof renderHeads === "function") renderHeads();
  let mref = null;
  if (prog) prog(0.8, "Підганяю тембр і гучність під жанр…");
  try { mref = await arrMixRef(); } catch (e) { console.warn(e); }
  if (!quiet) toast(tr("Гучність партій вирівняно: кожну партію виміряно окремо й зведено за жанровим балансом.") + (mref ? ` ${tr("Тембр і гучність підігнано під жанр")}: ${mref.lufs.toFixed(1)} LUFS.` : ""));
  const synths = tracksAll().filter((t) => mt(t.id) && mt(t.id).inst && mt(t.id).inst.type === "synth").length;
  if (synths && (load > 0.35 || (navigator.hardwareConcurrency || 8) <= 4) && ARP.busy) ARP.heavy = true;
  else if (synths && (load > 0.45 || (navigator.hardwareConcurrency || 8) <= 4)) {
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
  const m = sgModal("arr-regen", tr("Переписати партії"), `
    <p class="muted small">${tr("Нові ноти будуються на тих самих акордах, формі й темпі. Інструменти, ефекти, гучність і ваші інші партії не змінюються. Бас і 808 ідуть за бочкою з поточної партії барабанів, разом із вашими правками. Будь-яку зміну можна скасувати Ctrl+Z.")}</p>
    <label>${tr("Де")} <select id="arr-scope"><option value="">${tr("Уся пісня")}</option>${secs.map((s) => `<option value="${s.id}" ${opts.sec === s.id ? "selected" : ""}>${escapeHtml(tr(s.name_ua))} (${tr("такт")} ${s.start_bar + 1}–${s.start_bar + s.bars})</option>`).join("")}</select></label>
    <div class="sg-chips arr-parts">${gens.map((g) => `<button class="chip ${pre.includes(g.id) ? "on" : ""}" data-g="${g.id}" ${g.arr.locked ? "disabled" : ""} data-hint="${escapeHtml(g.arr.locked ? tr("Партію заблоковано — розблокуйте її в меню доріжки") : tr("Переписати цю партію"))}">${g.arr.locked ? "🔒 " : ""}${escapeHtml(tr(g.name))}</button>`).join("")}</div>
    <label data-hint="${escapeHtml(tr("Більше деталей, варіацій і контрмелодій або простіші партії"))}">${tr("Насиченість")} <input type="range" id="arr-cx" min="0" max="1" step="0.05" value="${S.mix.arr.meta.complexity ?? 0.55}"></label>
    <div class="row-end"><button class="btn primary" id="arr-go">${tr("Переписати")}</button></div>`, "arr-card");
  $$("[data-g]", m).forEach((b) => b.onclick = () => b.classList.toggle("on"));
  $("#arr-go", m).onclick = async () => {
    const ids = $$("[data-g].on", m).map((b) => b.dataset.g);
    if (!ids.length) return toast("Виберіть хоча б одну партію.", true);
    const sec = $("#arr-scope", m).value || null;
    const roles = [...new Set(ids.map((id) => gens.find((g) => g.id === id).arr.role))];
    const dg = (S.mix.gens || []).find((g) => g.arr && g.arr.role === "drums");
    if (dg) arrFold(dg);
    const kicks = dg ? dg.notes.filter((n) => n[2] === 35 || n[2] === 36).map((n) => n[0]) : null;
    const r = await api.post(`/api/project/${S.pid}/arrange/regen`, { roles, kicks, sections: sec ? [sec] : null, seed: Math.floor(Math.random() * 2e9) + 1, complexity: +$("#arr-cx", m).value }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(r.error, true);
    arrApply(r, ids, gens);
    m.hidden = true;
  };
}

function arrFold(g) {
  const m = mt(g.id);
  if (!m || !m.notes) return;
  g.notes = Plugins.clone(m.notes);
  m.notes = null;
  g.rev = (g.rev || 0) + 1;
}
function arrApply(r, ids, gens) {
  pushUndo("переписування партій");
  const pad = S.B.timing.pad / S.B.timing.period;
  const inR = (b) => r.ranges.some(([a, z]) => b >= a + pad - 1e-6 && b < z + pad - 1e-6);
  let n = 0;
  const jobs = [], done = new Set();
  for (const p of r.parts) for (const g of gens) if (g.arr.role === p.role && ids.includes(g.id) && !done.has(g.id) && (g.arr.spans || !jobs.some(([x]) => x.role === p.role))) {
    done.add(g.id);
    const mine = (b) => !g.arr.spans || g.arr.spans.some(([a, z]) => b >= a - 1e-6 && b < z - 1e-6);
    jobs.push([{ ...p, notes: p.notes.filter((x) => mine(x[0])) }, g]);
  }
  for (const [p, g] of jobs) {
    if (g.arr.locked) continue;
    arrFold(g);
    g.notes = g.notes.filter((x) => !inR(x[0])).concat(p.notes.map((x) => [+(x[0] + pad).toFixed(5), x[1], x[2], x[3]])).sort((a, b) => a[0] - b[0] || a[2] - b[2]);
    g.rev = (g.rev || 0) + 1;
    const m = mt(g.id);
    if (m && (p.cc || m.ccFor)) {
      const cc = { ...(m.cc || {}) };
      for (const k of ["pb", "1"]) {
        const old = (cc[k] || []).filter((e) => !inR(e[0])), add = ((p.cc || {})[k] || []).map((e) => [+(e[0] + pad).toFixed(5), e[1]]);
        cc[k] = old.concat(add).sort((a, b) => a[0] - b[0]);
        if (!cc[k].length) delete cc[k];
      }
      m.cc = cc;
    }
    n++;
  }
  _tracksKey = "";
  afterEdit(true);
  toast(`${tr("Переписано партій")}: ${n}. ${tr("Не сподобалось — Ctrl+Z повертає попередній варіант.")}`);
}

function arrToggleLock(g) {
  pushUndo(g.arr.locked ? "розблокування партії" : "блокування партії");
  g.arr.locked = !g.arr.locked;
  afterEdit();
  toast(g.arr.locked ? tr("Партію заблоковано: переписування її не змінить.") : tr("Партію розблоковано."));
}

function arrTrackItems(t) {
  const g = S.mix && (S.mix.gens || []).find((x) => x.id === t.id && x.arr);
  const out = [];
  if (g && S.mix.arr) {
    out.push([tr("Переписати партію…"), () => openArrRegen({ tid: g.id })]);
    out.push([g.arr.locked ? tr("Розблокувати партію") : tr("Заблокувати партію від переписування"), () => arrToggleLock(g)]);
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
  MENUS["Інструменти"] = () => tools().concat([["Зведення під жанр або зразок…", needProject(() => openArrMixRef())], ["Полегшити відтворення: заморозити синтезатори", needProject(() => arrLighten())], ["Додати партії за акордами…", needProject(() => openArrAdd())], ["Переписати партії…", needProject(() => openArrRegen())], ["Додати вокал аудіодоріжкою…", needProject(() => openArrVocal())]]);
})();
