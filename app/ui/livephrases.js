"use strict";
const LPH = { busy: false };
const LPH_WAYS = [["as", "Як зіграно", "Фраза звучить так, як її зіграв музикант"], ["breath", "З паузами", "Фраза ціла, але в кінці кожного четвертого такту робить паузу"], ["turn", "Інший порядок тактів", "Цілі такти міняються місцями лише там, де звучать ті самі акорди. Якщо таких тактів немає, фраза лишається як була"]];
function phrasesBody(req, url, pick) {
  if (url !== "/api/arrange/generate" || pick || req.pid || req.like || req.idea || req.composer || req.my_style || makerWay() !== "phrases") return {};
  return { way: "phrases", authors: !!UIP.lphAuthors };
}
function lphOf(t) {
  const g = t && (S.mix && S.mix.gens || []).find((x) => x.id === t.id);
  return g && g.arr && g.arr.phrase && g.arr.phrase.id ? g : null;
}
function lphAll() {
  return (S.mix && S.mix.gens || []).filter((g) => g.arr && g.arr.phrase && g.arr.phrase.id);
}
function lphMeta() {
  const m = (S.mix && S.mix.arr && S.mix.arr.meta) || {};
  return { bpm: m.bpm, key: (m.key || {}).tonic, mode: (m.key || {}).mode, genres: [m.genre, ...(m.fusion || [])].filter(Boolean), sections: (m.sections || []).map((s) => ({ kind: s.kind, start_bar: s.start_bar, bars: s.bars })) };
}
function lphHero() {
  const g = lphAll().find((x) => x.arr.role === "chords") || lphAll()[0];
  return (S.mix.arr.meta.phrase || {}).id || (g && g.arr.phrase.id);
}
const lphWhere = (g) => g.arr.role === "lead" ? "loud" : g.arr.role === "perc" ? "lively" : "all";
async function lphSet(g, id, way, seed) {
  const r = await sgJob("/api/phrases/line", { ...lphMeta(), id, hero: lphHero(), way, seed, where: lphWhere(g) });
  if (!r.notes.length) throw new Error(tr("Для цієї партії не вийшло жодної ноти. Спробуйте інший спосіб."));
  await sbxBuffers(r.inst);
  pushUndo("жива фраза");
  const m = mt(g.id);
  m.inst = r.inst;
  m.notes = null;
  g.notes = r.notes;
  g.arr.ref = r.ref;
  g.arr.phrase = { ...r.phrase, seed };
  _arrCache.clear();
  _tracksKey = "";
  afterEdit(true);
  saveMix();
  if (typeof flushMix === "function") await flushMix();
  return r;
}
async function lphSolo(g) {
  const s = (S.B.sections || []).find((x) => g.notes.some((n) => n[0] >= x.start && n[0] < x.end));
  stopPlay();
  seek(s ? s.start : 0);
  play();
}
function lphOpen(tid) {
  const g0 = lphAll().find((x) => x.id === tid) || lphAll()[0];
  if (!g0) return toast(tr("У цьому проєкті немає живих фраз. Створіть пісню способом «Живі фрази»."), true);
  const m = sgModal("lph", tr("Змінити фразу"), `<div class="seg" id="lph-t">${lphAll().map((g) => `<button data-t="${g.id}">${escapeHtml(tr(g.name))}</button>`).join("")}</div>
    <p id="lph-n" class="muted small"></p>
    <b>${tr("Як грати")}</b><div class="seg" id="lph-w">${LPH_WAYS.map(([k, n, h]) => `<button data-w="${k}" data-hint="${escapeHtml(tr(h))}">${escapeHtml(tr(n))}</button>`).join("")}</div>
    <p id="lph-h" class="muted small"></p>
    <div class="row-end"><button class="btn ghost" id="lph-p">▶ ${tr("Слухати")}</button><button class="btn primary" id="lph-x" data-hint="${escapeHtml(tr("Взяти іншу живу фразу, яка пасує до цих акордів і темпу"))}">${tr("Інша фраза")}</button></div>
    <p class="muted small">${tr("Усе лишається нотами: відкрийте піаноролл і переставляйте такти або вкорочуйте їх. Скасувати будь-яку зміну — Ctrl+Z.")}</p>
    <details id="lph-c"><summary>${tr("Хто зіграв і яка ліцензія")}</summary><div class="small"></div></details>`);
  let g = g0;
  const seen = {};
  const now = () => lphAll().find((x) => x.id === g.id) || g;
  const draw = async () => {
    g = now();
    const f = g.arr.phrase, drums = g.arr.role === "perc";
    $$("[data-t]", m).forEach((b) => b.classList.toggle("active", b.dataset.t === g.id));
    $$("[data-w]", m).forEach((b) => { b.classList.toggle("active", b.dataset.w === f.way); b.hidden = drums && b.dataset.w === "turn"; });
    $("#lph-h", m).textContent = tr((LPH_WAYS.find((x) => x[0] === f.way) || LPH_WAYS[0])[2]);
    const c = await api.post("/api/phrases/credits", { ids: lphAll().map((x) => x.arr.phrase.id) }).catch(() => ({ rows: [] }));
    const one = c.rows.find((x) => x.id === f.id);
    $("#lph-n", m).textContent = one ? `«${one.name}» — ${one.user}` : "";
    $("#lph-c div", m).innerHTML = c.rows.map((x) => `<p>«${escapeHtml(x.name)}» — ${escapeHtml(x.user)}, ${x.url ? `<a href="${escapeHtml(x.url)}" target="_blank" rel="noopener">Freesound</a>, ` : ""}${escapeHtml(tr(x.license))}${x.need ? ` · <b>${tr("вкажіть автора під час публікації")}</b>` : ""}</p>`).join("");
  };
  const act = async (fn) => {
    if (LPH.busy) return;
    LPH.busy = true;
    m.classList.add("busy");
    $$("button", m).forEach((b) => b.disabled = true);
    try { await fn(); } catch (e) { toast(tr(e.message), true); }
    LPH.busy = false;
    m.classList.remove("busy");
    $$("button", m).forEach((b) => b.disabled = false);
    await draw();
  };
  const roll = () => 1 + Math.floor(Math.random() * 1e6);
  $$("[data-t]", m).forEach((b) => b.onclick = () => { g = lphAll().find((x) => x.id === b.dataset.t); draw(); });
  $$("[data-w]", m).forEach((b) => b.onclick = () => act(async () => { await lphSet(now(), now().arr.phrase.id, b.dataset.w, now().arr.phrase.seed || roll()); await lphSolo(now()); }));
  $("#lph-p", m).onclick = () => { if (S.playing) stopPlay(); else lphSolo(now()); };
  $("#lph-x", m).onclick = () => act(async () => {
    const x = now(), used = seen[x.id] = seen[x.id] || lphAll().map((y) => y.arr.phrase.id);
    const r = await api.post("/api/phrases/match", { ...lphMeta(), hero: lphHero(), drums: x.arr.role === "perc", seed: roll(), authors: !!UIP.lphAuthors, skip: used });
    if (r.error) throw new Error(r.error);
    if (!r.rows.length) { seen[x.id] = null; throw new Error("Інших фраз під ці акорди й темп поки немає. Дозвольте фрази з авторами на головній — вибір буде більший."); }
    used.push(r.rows[0].id);
    await lphSet(x, r.rows[0].id, x.arr.phrase.way, roll());
    await lphSolo(now());
  });
  draw();
}
async function lphLibrary() {
  const s = await api.get("/api/phrases").catch(() => null);
  if (!s) return;
  const mb = Math.round(s.size / 1e6);
  const m = sgModal("lph-lib", tr("Бібліотека живих фраз"), `<p>${tr("Усього фраз")}: <b>${s.total}</b>. ${tr("Без зазначення автора")}: <b>${s.free}</b>. ${tr("На вашому комп'ютері")}: <b id="lphl-n">${s.here}</b>.</p>
    <p class="muted small">${tr("Потрібні фрази програма завантажує сама, коли створює пісню. Щоб працювати без інтернету, завантажте всю бібліотеку.")} (${mb} ${tr("МБ")})</p><div id="lphl-b" hidden></div>
    <b>${tr("Мої семпли")}: <span id="lphl-m">${s.mine}</span></b><p class="muted small">${tr("Додайте теку зі своїми лупами. Програма визначить темп, тональність та акорди й братиме їх насамперед. Файли лишаються на вашому комп'ютері. Ліцензію своїх лупів перевіряйте самі.")}</p><div id="lphl-f"></div>
    <div class="row-end"><button class="btn" id="lphl-a">${tr("Додати теку…")}</button><button class="btn primary" id="lphl-g" ${s.here >= s.total ? "disabled" : ""}>${tr("Завантажити всі фрази")}</button></div>`);
  const folders = (rows) => {
    $("#lphl-f", m).innerHTML = rows.map((f, i) => `<div class="row"><span class="small">${escapeHtml(f)}</span><button class="btn sm ghost" data-i="${i}">${tr("Прибрати")}</button></div>`).join("");
    $$("[data-i]", m).forEach((b) => b.onclick = () => mine({ folder: rows[+b.dataset.i], remove: true }));
  };
  const mine = async (body) => {
    $("#lphl-a", m).disabled = true;
    $("#lphl-b", m).hidden = false;
    try {
      const r = await sgJob("/api/phrases/mine", body, (f) => sgBar($("#lphl-b", m), f, "Слухаю ваші семпли…"));
      $("#lphl-m", m).textContent = r.mine;
      folders(r.folders);
      if (!body.remove) toast(`${tr("Підійшло ваших семплів")}: ${r.mine} ${tr("із")} ${r.seen}`);
    } catch (e) { toast(tr(e.message), true); }
    $("#lphl-a", m).disabled = false;
    $("#lphl-b", m).hidden = true;
  };
  folders(s.folders);
  $("#lphl-a", m).onclick = async () => {
    const r = DESK.on && DESK.api && DESK.api.open_folder ? await DESK.api.open_folder().catch(() => null) : null;
    const f = Array.isArray(r) ? r[0] : r && r.path || r;
    if (typeof f === "string" && f) mine({ folder: f });
    else if (!DESK.on) toast(tr("Вибір теки працює у вікні програми."), true);
  };
  $("#lphl-g", m).onclick = async () => {
    $("#lphl-g", m).disabled = true;
    $("#lphl-b", m).hidden = false;
    try { const r = await sgJob("/api/phrases/all", {}, (f) => sgBar($("#lphl-b", m), f, "Завантажую живі фрази…")); $("#lphl-n", m).textContent = r.here; toast(tr("Усі фрази на вашому комп'ютері.")); } catch (e) { toast(tr(e.message), true); $("#lphl-g", m).disabled = false; }
    $("#lphl-b", m).hidden = true;
  };
}
(function lphInit() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([...(S.B && lphAll().length ? [[tr("Змінити фразу…"), () => lphOpen()]] : []), [tr("Бібліотека живих фраз…"), lphLibrary]]);
  const items = sgTrackItems;
  sgTrackItems = function(t) {
    const out = items.apply(this, arguments);
    return lphOf(t) ? [[tr("Змінити фразу…"), () => lphOpen(t.id)], ...out] : out;
  };
  const bar = postCreateBar;
  postCreateBar = function() {
    bar.apply(this, arguments);
    const el = $("#pc-bar"), at = el && $("[data-pc='alt']", el);
    if (!at || !lphAll().length) return;
    const b = document.createElement("button");
    b.className = "btn sm";
    b.textContent = `🎸 ${tr("Змінити фразу")}`;
    b.onclick = (e) => { e.stopPropagation(); lphOpen(); };
    at.after(b);
  };
  const way = makerDraw;
  makerDraw = function() {
    way.apply(this, arguments);
    const box = $("#mk-way");
    if (!box || makerWay() !== "phrases") return;
    const l = document.createElement("label");
    l.className = "chk";
    l.dataset.hint = tr("Ліцензія таких фраз просить указати автора, коли ви публікуєте пісню. Програма сама складе список");
    l.innerHTML = `<input type="checkbox" ${UIP.lphAuthors ? "checked" : ""}> ${escapeHtml(tr("Більше фраз: із зазначенням авторів"))}`;
    $("input", l).onchange = (e) => { UIP.lphAuthors = e.target.checked; saveUI(); };
    box.appendChild(l);
  };
})();
