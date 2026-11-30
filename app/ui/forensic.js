"use strict";
const FX = { sid: null, s: null, tid: null, pick: new Set(), an: {}, algos: null, modes: null, jobs: {}, sel: null, art: null, busy: 0, filt: { q: "", cert: { confirmed: 1, probable: 1, hypothesis: 1 }, sev: 1, cat: "", group: "", scope: "track", sort: ["t0", 1], hideDismissed: false } };
const FX_CERT = { confirmed: ["Підтверджено", "c-conf"], probable: ["Ймовірно", "c-prob"], hypothesis: ["Гіпотеза", "c-hyp"] };
const FX_SEV = ["", "Незначна", "Помірна", "Помітна", "Серйозна"];
const FX_STATUS = { found: "Знайдено", dismissed: "Хибне спрацювання", accepted: "Залишити як є", fixed: "Виправлено", review: "Перевірити на слух" };
const FX_TYPE_ALGO = {
  clipping: "declip", true_peak: "tplimit", click: "declick", pop: "depop", crackle: "decrackle", dropout: "dropfill", discontinuity: "declick",
  dc_offset: "dc", hum: "dehum", hiss: "dehiss", noise: "denoise", bandwidth: "bwext", spectral_holes: "specinterp", pre_echo: "transient",
  phase: "phasefix", polarity: "phasefix", lf_phase: "monobass", imbalance: "balance", sibilance: "deess", resonance: "resonance",
  compression: "transient", limiting: "transient", pumping: "dyneq", reverb: "dereverb", warble: "specinterp", pitch_instability: "specinterp",
  robotic: "specatten", spectral_jump: "specinterp", transient_smear: "transient", aliasing: "lowpass", quantization: "dither", bleed: "debleed",
  musical_noise: "denoise"
};
const FX_TABS = [
  ["arts", "Дефекти", "Таблиця всіх знайдених дефектів: сортування, пошук, фільтри, групування. Клік по рядку — перейти до місця на спектрограмі"],
  ["restore", "Відновлення", "Ручна реставрація: оберіть алгоритм, налаштуйте, прослухайте фрагмент і застосуйте до виділення, дефекту або всієї доріжки"],
  ["auto", "Автовідновлення", "Програма складає план виправлень, обробляє копію, повторно вимірює і показує, що змінилось. Ви вирішуєте — прийняти чи відхилити"],
  ["ab", "A/B лабораторія", "Порівняння на слух: оригінал, оброблене, різниця, сліпий тест A/B і тест ABX, вирівнювання гучності, прослуховування смуги й каналу"],
  ["metrics", "Метрики", "Об'єктивні вимірювання до і після: гучність, піки, динаміка, шум, спектральна відстань, збереження атак, зміни по смугах"],
  ["history", "Історія", "Версії кожної доріжки, ланцюжки операцій, скасування окремої обробки, збережені ланцюжки"],
  ["origin", "Походження", "Чесні вимірювання ознак, які іноді пов'язують зі способом створення запису. Без вигаданих відсотків і висновків"],
  ["export", "Експорт", "Зведення, окремі стеми або сигнал різниці у WAV, FLAC, MP3, OGG, M4A з контролем запасу за піком і дизерингом"],
  ["report", "Звіт", "Звіт про перевірку у форматах HTML, PDF, JSON або CSV"],
  ["system", "Система", "Режим обчислень, залежності, моделі, сесії та місце на диску"]
];
function fxP() {
  if (!UIP.fx) UIP.fx = {};
  const d = { tab: "arts", scale: "log", mode: "spec", ch: "mix", rng: 100, overlay: true, heat: false, split: 300, side: 290, tool: "time", params: {}, lastSid: null, full: false, scope: "track", lab: {}, auto: "gentle", exp: {}, w: null, h: null };
  for (const k in d) if (UIP.fx[k] === undefined) UIP.fx[k] = d[k];
  return UIP.fx;
}
function fxSave() {
  clearTimeout(fxSave.t);
  fxSave.t = setTimeout(() => saveUI(), 300);
}
const fxU = (p) => "/api/forensic" + p;
const fxS = (p) => fxU(`/s/${FX.sid}${p}`);
async function fxReq(method, url, body) {
  const r = await fetch(url, { method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}
const fxE = escapeHtml;
const fxN = (v, d = 1, u = "") => v === null || v === undefined || !isFinite(v) ? "—" : (+v).toFixed(d) + u;
const fxTime = (t) => {
  if (!isFinite(t)) return "—";
  const m = Math.floor(t / 60), s = t - m * 60;
  return `${m}:${s < 10 ? "0" : ""}${s.toFixed(3)}`;
};
const fxGB = (v) => `${v} ${typeof LANG !== "undefined" && LANG === "en" ? "GB" : "ГБ"}`;
const fxMB = (v) => `${v} ${typeof LANG !== "undefined" && LANG === "en" ? "MB" : "МБ"}`;
const fxHz = (f) => !isFinite(f) || f === null ? "—" : f >= 1000 ? (f / 1000).toFixed(f >= 10000 ? 1 : 2) + " кГц" : Math.round(f) + " Гц";
function fxTrack(id) {
  return FX.s && FX.s.tracks.find((t) => t.id === (id || FX.tid));
}
function fxKindName(k) {
  const x = FX.s && FX.s.kinds.find((y) => y.id === k);
  return x ? x.name : k;
}
async function fxJob(req, label, opts = {}) {
  const j = await req;
  const id = j.job;
  const job = FX.jobs[id] = { id, label, progress: 0, status: "running", stage: "" };
  FX.busy++;
  fxRenderJobs();
  try {
    while (true) {
      await new Promise((r) => setTimeout(r, opts.fast ? 150 : 350));
      const s = await api.get(fxU(`/job/${id}`));
      Object.assign(job, s);
      fxRenderJobs();
      if (s.status !== "running") break;
    }
    if (job.status === "cancelled") throw new Error("Скасовано.");
    if (job.status === "error") throw new Error(job.error || "Помилка.");
    return job.result;
  } finally {
    FX.busy--;
    delete FX.jobs[id];
    fxRenderJobs();
  }
}
function fxRenderJobs() {
  const el = document.getElementById("fx-status");
  if (!el) return;
  const js = Object.values(FX.jobs);
  if (!js.length) {
    el.classList.remove("busy");
    el.innerHTML = `<span class="muted small">${FX.s ? `Сесія збережена автоматично · ${FX.s.tracks.length} дор. · оригінальні файли не змінюються` : ""}</span><span class="fx-keys-hint muted small" data-hint="Показати всі гарячі клавіші">? — гарячі клавіші</span>`;
    return;
  }
  if (!el.classList.contains("busy")) { el.classList.add("busy"); el.innerHTML = ""; }
  const ids = new Set(js.map((j) => String(j.id)));
  $$(".fx-job", el).forEach((row) => { if (!ids.has(row.dataset.jid)) row.remove(); });
  for (const j of js) {
    let row = el.querySelector(`.fx-job[data-jid="${CSS.escape(String(j.id))}"]`);
    if (!row) {
      row = document.createElement("div");
      row.className = "fx-job";
      row.dataset.jid = String(j.id);
      row.innerHTML = `<span class="fx-spin"></span><b class="fx-jl"></b><span class="muted small fx-js"></span>
        <div class="pbar fx-pbar"><div class="fx-pfill"></div></div><span class="mono small fx-jp">0%</span>
        <button class="btn ghost sm" data-fxcancel="${fxE(String(j.id))}" data-hint="Зупинити цю операцію. Вже збережені версії не зміняться">Скасувати</button>`;
      row._shown = 0;
      el.appendChild(row);
    }
    row._target = Math.max(row._target || 0, Math.min(1, j.progress || 0));
    row._t = performance.now();
    const lab = row.querySelector(".fx-jl"), st = row.querySelector(".fx-js");
    if (lab.textContent !== j.label) lab.textContent = j.label || "";
    if (st.textContent !== (j.stage || "")) st.textContent = j.stage || "";
  }
  if (!FX.jobRaf) FX.jobRaf = requestAnimationFrame(fxJobTick);
}
function fxJobTick() {
  FX.jobRaf = 0;
  const el = document.getElementById("fx-status");
  if (!el || !el.classList.contains("busy")) return;
  const now = performance.now();
  for (const row of $$(".fx-job", el)) {
    const target = row._target || 0, idle = (now - (row._t || now)) / 1000;
    const creep = Math.min(0.06, idle * 0.004) * (1 - target);
    const goal = Math.min(0.995, target + creep);
    row._shown += (goal - row._shown) * 0.08;
    if (row._shown > goal) row._shown = goal;
    row.querySelector(".fx-pfill").style.transform = `scaleX(${row._shown.toFixed(4)})`;
    const pct = Math.floor(row._shown * 100 + 0.5) + "%", pe = row.querySelector(".fx-jp");
    if (pe.textContent !== pct) pe.textContent = pct;
  }
  FX.jobRaf = requestAnimationFrame(fxJobTick);
}
async function openForensic(opts = {}) {
  const P = fxP();
  let m = document.getElementById("fx-modal");
  if (!m) {
    m = document.createElement("div");
    m.className = "modal fx-modal";
    m.id = "fx-modal";
    document.body.appendChild(m);
    m.innerHTML = fxShell();
    fxBindShell(m);
  }
  m.classList.toggle("fx-full", !!P.full);
  m.hidden = false;
  document.addEventListener("keydown", fxKeys, true);
  if (!FX.algos) {
    api.get(fxU("/algos")).then((j) => { FX.algos = j.algos; FX.modes = j.modes; fxRenderPanel(); }).catch((e) => toast("Не вдалося завантажити список алгоритмів: " + e.message, true));
  }
  if (opts.project) return fxNewSession(true);
  if (!FX.sid) {
    const list = await api.get(fxU("/sessions")).catch(() => []);
    const last = P.lastSid && list.find((x) => x.id === P.lastSid);
    if (last) await fxLoad(last.id);
    else fxRender();
  } else {
    await fxReload();
  }
}
function fxClose() {
  const m = document.getElementById("fx-modal");
  if (!m) return;
  if (typeof fxaStop === "function") fxaStop();
  m.hidden = true;
  document.removeEventListener("keydown", fxKeys, true);
}
function fxShell() {
  return `<div class="modal-card fx-card">
  <div class="modal-head fx-head">
    <h3>Аудіоекспертиза і реставрація</h3>
    <div class="fx-sess">
      <select id="fx-sess" data-hint="Сесії перевірки. Кожна сесія зберігається окремо разом з усіма версіями, і її можна відкрити пізніше"></select>
      <button class="btn ghost sm" data-fx="new" data-hint="Почати нову сесію перевірки з чистого аркуша">Нова</button>
      <button class="btn ghost sm" data-fx="rename" data-hint="Перейменувати поточну сесію">Назва…</button>
    </div>
    <div class="fx-hbtns">
      <button class="btn ghost sm" data-fx="undo" data-hint="Скасувати останню зміну (Ctrl+Z)">↶</button>
      <button class="btn ghost sm" data-fx="redo" data-hint="Повторити скасовану зміну (Ctrl+Y)">↷</button>
      <button class="btn sm" data-fx="fixall" id="fx-fixall" hidden data-hint="Виправити все: автовідновлення всіх (або позначених) доріжок, підсумок і перенесення вибраного в проєкт одним натисканням">Виправити все…</button>
      <button class="btn primary sm" data-fx="toproj" id="fx-toproj" hidden data-hint="Перенести поточні версії доріжок у ваш проєкт. У проєкті з'явиться нова версія кожної зміненої доріжки — оригінальна залишиться і її можна повернути у вкладці «Версії»">Прийняти в проєкт</button>
      <button class="btn ghost sm" data-fx="keys" data-hint="Гарячі клавіші цього вікна (?)">?</button>
      <button class="btn ghost sm" data-fx="full" data-hint="Розгорнути вікно на весь екран або повернути звичайний розмір (F)">⛶</button>
    </div>
    <button class="x" data-fx="close" data-hint="Закрити вікно. Сесія збережена — роботу можна продовжити пізніше">&times;</button>
  </div>
  <div class="fx-body" id="fx-body"></div>
  <div class="fx-status" id="fx-status"></div>
  <input type="file" id="fx-in-files" multiple accept="audio/*,.wav,.flac,.mp3,.ogg,.m4a,.aif,.aiff,.opus" hidden>
  <input type="file" id="fx-in-folder" webkitdirectory multiple hidden>
  <input type="file" id="fx-in-zip" accept=".zip" hidden>
</div>`;
}
function fxBindShell(m) {
  const P = fxP();
  const card = m.querySelector(".fx-card");
  if (P.w && P.h && !P.full) Object.assign(card.style, { width: P.w + "px", height: P.h + "px" });
  new ResizeObserver(() => {
    if (m.hidden || m.classList.contains("fx-full") || m.classList.contains("floatm")) return;
    const w = card.offsetWidth, h = card.offsetHeight;
    if (w > 300 && h > 200 && (Math.abs(w - (P.w || 0)) > 3 || Math.abs(h - (P.h || 0)) > 3)) { P.w = w; P.h = h; fxSave(); }
    if (typeof fxvResize === "function") fxvResize();
  }).observe(card);
  m.addEventListener("click", (e) => {
    const b = e.target.closest("[data-fx],[data-fxcancel]");
    if (!b) return;
    if (b.dataset.fxcancel) return fxReq("POST", fxU(`/job/${b.dataset.fxcancel}/cancel`)).catch(() => {});
    const k = b.dataset.fx;
    if (k === "close") fxClose();
    else if (k === "full") fxToggleFull();
    else if (k === "new") fxNewSession();
    else if (k === "rename") fxRename();
    else if (k === "undo") fxUndo();
    else if (k === "redo") fxRedo();
    else if (k === "keys") fxShowKeys();
    else if (k === "toproj") fxToProject();
    else if (k === "fixall") typeof fxFixAll === "function" && fxFixAll();
  });
  m.querySelector("#fx-sess").onchange = (e) => e.target.value && fxLoad(e.target.value);
  m.querySelector("#fx-status").addEventListener("click", (e) => { if (e.target.closest(".fx-keys-hint")) fxShowKeys(); });
  for (const [id, mode] of [["#fx-in-files", "files"], ["#fx-in-folder", "folder"], ["#fx-in-zip", "zip"]]) {
    m.querySelector(id).addEventListener("change", (e) => {
      const fs = [...e.target.files].filter((f) => mode === "zip" || /\.(wav|flac|mp3|ogg|m4a|aiff?|opus|aac|wma)$/i.test(f.name));
      e.target.value = "";
      if (fs.length) fxUpload(fs);
      else toast("Серед вибраних файлів немає аудіо.", true);
    });
  }
  m.addEventListener("dragover", (e) => { if (e.dataTransfer && [...e.dataTransfer.types].includes("Files")) { e.preventDefault(); m.classList.add("fx-drag"); } });
  m.addEventListener("dragleave", (e) => { if (e.target === m || !m.contains(e.relatedTarget)) m.classList.remove("fx-drag"); });
  m.addEventListener("drop", (e) => {
    m.classList.remove("fx-drag");
    if (!e.dataTransfer || !e.dataTransfer.files.length) return;
    e.preventDefault();
    fxUpload([...e.dataTransfer.files]);
  });
}
function fxToggleFull() {
  const P = fxP();
  P.full = !P.full;
  const m = document.getElementById("fx-modal");
  m.classList.toggle("fx-full", P.full);
  const card = m.querySelector(".fx-card");
  if (P.full) Object.assign(card.style, { width: "", height: "" });
  else if (P.w && P.h) Object.assign(card.style, { width: P.w + "px", height: P.h + "px" });
  fxSave();
  setTimeout(() => typeof fxvResize === "function" && fxvResize(), 50);
}
async function fxSessList() {
  const sel = document.getElementById("fx-sess");
  if (!sel) return;
  const list = await api.get(fxU("/sessions")).catch(() => []);
  sel.innerHTML = `<option value="">${list.length ? "— виберіть сесію —" : "Сесій ще немає"}</option>` + list.map((x) => `<option value="${fxE(x.id)}"${x.id === FX.sid ? " selected" : ""}>${fxE(x.title || x.id)} · ${x.tracks} дор. · ${new Date(x.updated * 1000).toLocaleString()}</option>`).join("");
}
async function fxNewSession(fromProject) {
  const s = await fxReq("POST", fxU("/sessions"), {});
  FX.an = {};
  FX.sel = null;
  FX.art = null;
  await fxLoad(s.id);
  if (fromProject) fxImport("project");
}
async function fxLoad(sid) {
  try {
    if (typeof fxaStop === "function") fxaStop();
    FX.sid = sid;
    FX.an = {};
    FX.sel = null;
    FX.art = null;
    FX.s = await api.get(fxU(`/s/${sid}`));
    fxP().lastSid = sid;
    fxSave();
    if (FX.s.recovered) toast("Основний файл сесії був пошкоджений — сесію відновлено з резервної копії.");
    if (!fxTrack(FX.tid)) FX.tid = FX.s.tracks[0] ? FX.s.tracks[0].id : null;
    FX.pick = new Set(FX.s.tracks.map((t) => t.id).filter((id) => id === FX.tid));
    fxRender();
    fxSessList();
  } catch (e) {
    toast("Не вдалося відкрити сесію: " + e.message, true);
    FX.sid = null;
    FX.s = null;
    fxRender();
  }
}
async function fxReload(keepView = true) {
  if (!FX.sid) return;
  FX.s = await api.get(fxU(`/s/${FX.sid}`));
  if (!fxTrack(FX.tid)) FX.tid = FX.s.tracks[0] ? FX.s.tracks[0].id : null;
  for (const id of [...FX.pick]) if (!fxTrack(id)) FX.pick.delete(id);
  fxRenderSide();
  fxRenderHead();
  if (typeof fxvRefresh === "function") fxvRefresh(!keepView);
  fxRenderPanel();
}
async function fxRename() {
  if (!FX.s) return;
  const v = await fxPrompt("Назва сесії", FX.s.title || "");
  if (v === null) return;
  await fxReq("PATCH", fxS(""), { title: v });
  await fxReload();
  fxSessList();
}
function fxPrompt(title, value, hint = "") {
  return new Promise((res) => {
    inkConfirm(title, `${hint ? `<p class="muted">${fxE(hint)}</p>` : ""}<input class="inp" id="fx-prompt" style="width:100%" value="${fxE(value)}">`, "Зберегти").then((ok) => {
      res(ok ? (document.getElementById("fx-prompt") || {}).value || "" : null);
    });
    setTimeout(() => { const i = document.getElementById("fx-prompt"); if (i) { i.focus(); i.select(); } }, 30);
  });
}
function fxRenderHead() {
  const s = FX.s;
  const m = document.getElementById("fx-modal");
  if (!m) return;
  const u = m.querySelector('[data-fx="undo"]'), r = m.querySelector('[data-fx="redo"]');
  if (u) u.disabled = !s || !s.can_undo;
  if (r) r.disabled = !s || !s.can_redo;
  const tp = m.querySelector("#fx-toproj");
  if (tp) tp.hidden = !s || !s.tracks.some((t) => t.link);
  const fa = m.querySelector("#fx-fixall");
  if (fa) fa.hidden = !s || !s.tracks.length;
}
function fxRender() {
  const body = document.getElementById("fx-body");
  if (!body) return;
  const P = fxP();
  fxRenderHead();
  if (!FX.s || !FX.s.tracks.length) {
    body.innerHTML = fxEmpty();
    fxRenderJobs();
    return;
  }
  body.innerHTML = `<aside class="fx-side" id="fx-side" style="width:${P.side}px"></aside><div class="fx-rs-v" data-hint="Потягніть, щоб змінити ширину панелі доріжок"></div>
    <main class="fx-main"><div class="fx-viewwrap" id="fx-viewwrap"></div><div class="fx-rs-h" data-hint="Потягніть, щоб змінити висоту нижньої панелі"></div>
    <section class="fx-panel" id="fx-panel" style="height:${P.split}px"><nav class="fx-tabs" id="fx-tabs"></nav><div class="fx-pbody" id="fx-pbody"></div></section></main>`;
  fxBindResizers(body);
  fxRenderSide();
  if (typeof fxvMount === "function") fxvMount(document.getElementById("fx-viewwrap"));
  fxRenderPanel();
  fxRenderJobs();
}
function fxEmpty() {
  const proj = typeof S !== "undefined" && S.pid && S.B;
  return `<div class="fx-empty">
    <h2>Перевірка і реставрація звуку</h2>
    <p class="muted">Додайте готову пісню, окремі стеми або доріжки з відкритого проєкту. Програма перевірить кожну доріжку на всю довжину і знайде клацання, кліпінг, гул, шум, випадіння, фазові проблеми, обрізані частоти, сліди стиснення, протікання між стемами та інші дефекти. Оригінальні файли ніколи не змінюються — усі зміни зберігаються як нові версії.</p>
    <div class="fx-imp">
      <button class="fx-impb" data-imp="files"><b>Файли…</b><span>Одна пісня або кілька стемів: WAV, FLAC, MP3, OGG, M4A, AIFF</span></button>
      <button class="fx-impb" data-imp="folder"><b>Папка…</b><span>Усі аудіофайли з папки та вкладених папок</span></button>
      <button class="fx-impb" data-imp="zip"><b>Архів ZIP…</b><span>Стеми, запаковані в архів</span></button>
      <button class="fx-impb" data-imp="project"${proj ? "" : " disabled"}><b>Доріжки проєкту</b><span>${proj ? "Усі аудіодоріжки відкритого проєкту в тому вигляді, як вони звучать зараз" : "Спершу відкрийте проєкт у редакторі"}</span></button>
    </div>
    <p class="muted small">Можна також просто перетягнути файли, папку або архів у це вікно.</p>
  </div>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest && e.target.closest("#fx-modal [data-imp]");
  if (b && !b.disabled) fxImport(b.dataset.imp);
});
function fxBindResizers(body) {
  const P = fxP();
  const v = body.querySelector(".fx-rs-v"), h = body.querySelector(".fx-rs-h");
  const drag = (el, fn) => el.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    el.setPointerCapture(e.pointerId);
    const mv = (ev) => fn(ev);
    const up = () => { el.removeEventListener("pointermove", mv); el.removeEventListener("pointerup", up); fxSave(); if (typeof fxvResize === "function") fxvResize(); };
    el.addEventListener("pointermove", mv);
    el.addEventListener("pointerup", up);
  });
  drag(v, (ev) => {
    const r = body.getBoundingClientRect();
    P.side = Math.round(clamp(ev.clientX - r.left, 200, Math.min(520, r.width * 0.45)));
    body.querySelector("#fx-side").style.width = P.side + "px";
  });
  drag(h, (ev) => {
    const r = body.querySelector(".fx-main").getBoundingClientRect();
    P.split = Math.round(clamp(r.bottom - ev.clientY, 120, r.height - 180));
    body.querySelector("#fx-panel").style.height = P.split + "px";
    if (typeof fxvResize === "function") fxvResize();
  });
}
async function fxEnsureSession() {
  if (FX.sid && FX.s) return;
  const s = await fxReq("POST", fxU("/sessions"), {});
  FX.sid = s.id;
  FX.s = s;
  fxP().lastSid = s.id;
  fxSave();
}
async function fxImport(kind) {
  try {
    if (kind === "project") {
      if (typeof S === "undefined" || !S.pid || !S.B) return toast("Спершу відкрийте проєкт у редакторі.", true);
      await fxEnsureSession();
      const sources = {};
      for (const t of S.B.tracks) if (S.mix && S.mix.tracks[t.id]) sources[t.id] = S.mix.tracks[t.id].source || null;
      const r = await fxJob(fxReq("POST", fxS("/add"), { project: S.pid, sources }), "Додаю доріжки проєкту");
      return fxAfterAdd(r);
    }
    if (DESK.on && DESK.api) {
      const p = await deskPaths(() => kind === "folder" ? DESK.api.open_folder() : kind === "zip" ? DESK.api.open_files("zip", true) : DESK.api.open_files("audio", true));
      if (p === null) return document.getElementById(kind === "folder" ? "fx-in-folder" : kind === "zip" ? "fx-in-zip" : "fx-in-files").click();
      if (!p || !p.length) return;
      await fxEnsureSession();
      const r = await fxJob(fxReq("POST", fxS("/add"), { paths: p }), "Додаю файли");
      return fxAfterAdd(r);
    }
    document.getElementById(kind === "folder" ? "fx-in-folder" : kind === "zip" ? "fx-in-zip" : "fx-in-files").click();
  } catch (e) {
    toast("Не вдалося додати: " + e.message, true);
  }
}
async function fxUpload(files) {
  try {
    await fxEnsureSession();
    const fd = new FormData();
    for (const f of files) fd.append("files", f, f.name);
    toast(files.length > 1 ? `Завантажую ${files.length} файлів…` : "Завантажую файл…");
    const r = await fetch(fxS("/add"), { method: "POST", body: fd });
    const j = await r.json();
    if (!r.ok || j.error) throw new Error(j.error || r.statusText);
    const res = await fxJob(Promise.resolve(j), "Додаю файли");
    fxAfterAdd(res);
  } catch (e) {
    toast("Не вдалося додати: " + e.message, true);
  }
}
async function fxAfterAdd(r) {
  if (r.errors && r.errors.length) toast("Деякі файли пропущено: " + r.errors.slice(0, 3).join("; "), true);
  if (!r.added || !r.added.length) return;
  await fxLoad(FX.sid);
  FX.tid = r.added[0];
  FX.pick = new Set(r.added);
  fxRender();
  toast(`Додано доріжок: ${r.added.length}. Запускаю аналіз на всю довжину…`);
  fxAnalyze(r.added);
}
async function fxAnalyze(tids, force = false) {
  if (!FX.s) return;
  tids = tids || FX.s.tracks.map((t) => t.id);
  try {
    const r = await fxJob(fxReq("POST", fxS("/analyze"), { tracks: tids, force }), tids.length > 1 ? `Аналіз ${tids.length} доріжок` : "Аналіз доріжки");
    if (r.errors && r.errors.length) toast("Помилки аналізу: " + r.errors.slice(0, 2).join("; "), true);
    for (const id of tids) for (const k of Object.keys(FX.an)) if (k.startsWith(id + ":")) delete FX.an[k];
    await fxReload();
    const n = FX.s.tracks.filter((t) => tids.includes(t.id)).reduce((a, t) => a + (t.analysis ? t.analysis.n : 0), 0);
    toast(n ? `Аналіз завершено: знайдено ${n} ${n === 1 ? "знахідку" : "знахідок"}. Перегляньте вкладку «Дефекти».` : "Аналіз завершено: дефектів не знайдено.");
  } catch (e) {
    if (e.message !== "Скасовано.") toast("Аналіз не вдався: " + e.message, true);
  }
}
async function fxAnalysis(tid, v) {
  const t = fxTrack(tid);
  if (!t) return null;
  const ver = v === undefined || v === "cur" ? t.cur : v;
  const key = `${tid}:${ver}`;
  if (FX.an[key] !== undefined) return FX.an[key];
  const a = await api.get(fxS(`/t/${tid}/analysis?v=${ver}`)).catch(() => ({}));
  FX.an[key] = a && a.artifacts ? a : null;
  return FX.an[key];
}
function fxRenderSide() {
  const el = document.getElementById("fx-side");
  if (!el || !FX.s) return;
  const kinds = FX.s.kinds;
  el.innerHTML = `<div class="fx-side-top">
      <div class="fx-add"><button class="btn sm" data-imp="files" data-hint="Додати аудіофайли (можна кілька)">+ Файли</button><button class="btn sm" data-imp="folder" data-hint="Додати всі аудіофайли з папки">Папка</button><button class="btn sm" data-imp="zip" data-hint="Додати стеми з архіву ZIP">ZIP</button>
      <button class="btn sm" data-imp="project" data-hint="Додати доріжки з відкритого проєкту — у тому вигляді, як вони звучать зараз"${typeof S !== "undefined" && S.pid ? "" : " disabled"}>Проєкт</button></div>
      <div class="fx-side-acts"><button class="btn primary sm" data-sa="analyze" data-hint="Проаналізувати позначені доріжки (або всі, якщо нічого не позначено) на всю довжину. Уже проаналізовані версії не перераховуються">Аналізувати</button>
      <button class="btn ghost sm" data-sa="reanalyze" data-hint="Перерахувати аналіз заново, навіть якщо він уже є (наприклад, після зміни чутливості в «Система»)">Заново</button>
      <button class="btn ghost sm" data-sa="all" data-hint="Позначити всі доріжки або зняти позначки">Усі</button></div>
    </div>
    <div class="fx-tracks">${FX.s.tracks.map((t) => {
      const a = t.analysis;
      const c = a ? a.counts || {} : null;
      return `<div class="fx-tr${t.id === FX.tid ? " cur" : ""}" data-tid="${t.id}">
        <div class="fx-tr1"><input type="checkbox" data-pk="${t.id}"${FX.pick.has(t.id) ? " checked" : ""} data-hint="Позначити доріжку для групових дій: аналіз, обробка, автовідновлення, експорт">
          <i class="fx-dot" style="background:${t.color}"></i><b class="fx-tn" data-hint="Двічі клацніть, щоб перейменувати">${fxE(t.name)}</b>
          <button class="fx-ms${t.mute ? " on" : ""}" data-tm="mute" data-hint="Вимкнути звук доріжки у зведенні (M)">M</button><button class="fx-ms s${t.solo ? " on" : ""}" data-tm="solo" data-hint="Слухати лише цю доріжку (соло)">S</button></div>
        <div class="fx-tr2"><select data-tk="${t.id}" data-hint="Тип інструмента. Від нього залежать пороги детекторів і безпечні налаштування реставрації. Визначено автоматично: ${fxE(fxKindName(t.kind_auto))}">${kinds.map((k) => `<option value="${k.id}"${k.id === t.kind ? " selected" : ""}>${fxE(k.name)}${k.id === t.kind_auto ? " (авто)" : ""}</option>`).join("")}</select>
          <span class="muted small">${(t.sr / 1000).toFixed(1)} кГц · ${t.channels === 1 ? "моно" : "стерео"} · ${fmtTime(t.duration)}</span></div>
        <div class="fx-tr3"><label data-hint="Гучність доріжки у зведенні та прослуховуванні">Гучн.<input type="range" min="-24" max="12" step="0.5" value="${t.gain_db}" data-tg="gain_db"></label><span class="mono small">${t.gain_db > 0 ? "+" : ""}${(+t.gain_db).toFixed(1)}</span>
          <label data-hint="Панорама: ліворуч / праворуч">Пан.<input type="range" min="-1" max="1" step="0.05" value="${t.pan}" data-tg="pan"></label></div>
        <div class="fx-tr4">${c ? `<span class="fx-b c-conf" data-hint="Підтверджені дефекти">${c.confirmed || 0}</span><span class="fx-b c-prob" data-hint="Ймовірні дефекти">${c.probable || 0}</span><span class="fx-b c-hyp" data-hint="Гіпотези — потрібна перевірка на слух">${c.hypothesis || 0}</span>
          <span class="muted small" data-hint="Інтегральна гучність і справжній пік поточної версії">${fxN(a.lufs, 1, " LUFS")} · ${fxN(a.true_peak, 1, " dBTP")}</span>` : `<span class="muted small">ще не проаналізовано</span>`}
          <span class="fx-ver" data-hint="Поточна версія доріжки. 0 — оригінал">v${t.cur}</span>${t.pending ? `<span class="fx-pend" data-hint="Є результат автовідновлення, що чекає рішення — вкладка «Автовідновлення»">чекає рішення</span>` : ""}${t.link ? `<span class="fx-link" data-hint="Доріжка з проєкту. Кнопка «Прийняти в проєкт» перенесе в нього поточну версію">проєкт</span>` : ""}</div>
      </div>`;
    }).join("")}</div>`;
  el.onclick = (e) => {
    const sa = e.target.closest("[data-sa]");
    if (sa) {
      const sel = FX.pick.size ? [...FX.pick] : FX.s.tracks.map((t) => t.id);
      if (sa.dataset.sa === "analyze") return fxAnalyze(sel);
      if (sa.dataset.sa === "reanalyze") return fxAnalyze(sel, true);
      if (sa.dataset.sa === "all") {
        if (FX.pick.size === FX.s.tracks.length) FX.pick.clear();
        else FX.s.tracks.forEach((t) => FX.pick.add(t.id));
        return fxRenderSide();
      }
    }
    const row = e.target.closest(".fx-tr");
    if (!row) return;
    const tid = row.dataset.tid;
    const tm = e.target.closest("[data-tm]");
    if (tm) {
      const t = fxTrack(tid);
      return fxPatchTrack(tid, { [tm.dataset.tm]: !t[tm.dataset.tm] });
    }
    if (e.target.closest("input,select,label")) return;
    fxSelectTrack(tid);
  };
  el.onchange = (e) => {
    const pk = e.target.dataset.pk;
    if (pk) { e.target.checked ? FX.pick.add(pk) : FX.pick.delete(pk); return; }
    const tk = e.target.dataset.tk;
    if (tk) return fxPatchTrack(tk, { kind: e.target.value }).then(() => toast("Тип змінено. Натисніть «Заново», щоб перерахувати аналіз з новими порогами."));
    const tg = e.target.dataset.tg;
    if (tg) {
      const tid = e.target.closest(".fx-tr").dataset.tid;
      fxPatchTrack(tid, { [tg]: parseFloat(e.target.value) });
    }
  };
  el.oninput = (e) => {
    const tg = e.target.dataset.tg;
    if (!tg) return;
    const tid = e.target.closest(".fx-tr").dataset.tid;
    const t = fxTrack(tid);
    t[tg] = parseFloat(e.target.value);
    if (tg === "gain_db") e.target.closest(".fx-tr3").querySelector(".mono").textContent = (t.gain_db > 0 ? "+" : "") + t.gain_db.toFixed(1);
    if (typeof fxaMixChanged === "function") fxaMixChanged();
  };
  el.ondblclick = async (e) => {
    const n = e.target.closest(".fx-tn");
    if (!n) return;
    const tid = n.closest(".fx-tr").dataset.tid;
    const v = await fxPrompt("Назва доріжки", fxTrack(tid).name);
    if (v) fxPatchTrack(tid, { name: v });
  };
  el.oncontextmenu = (e) => {
    const row = e.target.closest(".fx-tr");
    if (!row) return;
    e.preventDefault();
    const tid = row.dataset.tid, t = fxTrack(tid);
    menu(e, [
      ["Аналізувати заново", () => fxAnalyze([tid], true)],
      ["Перейменувати…", async () => { const v = await fxPrompt("Назва доріжки", t.name); if (v) fxPatchTrack(tid, { name: v }); }],
      ["Зсув у часі…", async () => {
        const v = await fxPrompt("Зсув доріжки, мілісекунди", String(Math.round((t.offset || 0) * 1000)), "Додатне число — доріжка звучить пізніше, від'ємне — раніше. Для синхронізації стемів з точністю до відліку.");
        if (v !== null && isFinite(parseFloat(v))) fxPatchTrack(tid, { offset: parseFloat(v) / 1000 });
      }],
      ["Плавний вступ / згасання…", async () => {
        const v = await fxPrompt("Вступ і згасання, секунди", `${t.fade_in || 0} ${t.fade_out || 0}`, "Два числа через пробіл: тривалість плавного вступу і плавного згасання при експорті.");
        if (v === null) return;
        const [a, b] = v.split(/[\s,;]+/).map(parseFloat);
        fxPatchTrack(tid, { fade_in: isFinite(a) ? a : 0, fade_out: isFinite(b) ? b : 0 });
      }],
      t.cur ? ["Повернути оригінал (версія 0)", () => fxSetVersion(tid, 0)] : null,
      null,
      ["Видалити з сесії…", async () => {
        if (!await inkConfirm("Видалити доріжку з сесії?", `<p>«${fxE(t.name)}» і всі її версії буде прибрано з цієї сесії. Ваш оригінальний файл на диску <b>не зміниться</b>.</p>`, "Видалити", true)) return;
        await fxReq("DELETE", fxS(`/t/${tid}`));
        FX.pick.delete(tid);
        if (FX.tid === tid) FX.tid = null;
        await fxReload(false);
        if (!FX.s.tracks.length) fxRender();
      }]
    ].filter((x, i, a) => x !== null || (a[i - 1] !== null && i)));
  };
}
async function fxPatchTrack(tid, data) {
  try {
    const t = await fxReq("PATCH", fxS(`/t/${tid}`), data);
    Object.assign(fxTrack(tid), t);
    fxRenderSide();
    if (typeof fxaMixChanged === "function") fxaMixChanged();
    if ("name" in data || "kind" in data) fxRenderPanel();
  } catch (e) {
    toast(e.message, true);
  }
}
function fxSelectTrack(tid) {
  if (FX.tid === tid) return;
  FX.tid = tid;
  FX.sel = null;
  FX.art = null;
  if (!FX.pick.size || (FX.pick.size === 1 && !FX.pick.has(tid))) FX.pick = new Set([tid]);
  fxRenderSide();
  if (typeof fxvRefresh === "function") fxvRefresh(true);
  fxRenderPanel();
}
async function fxSetVersion(tid, v) {
  try {
    await fxReq("POST", fxS(`/t/${tid}/version`), { v });
    await fxReload();
    toast(v ? `Поточна версія: ${v}.` : "Повернено оригінал. Усі версії збережені в «Історії».");
  } catch (e) {
    toast(e.message, true);
  }
}
async function fxUndo() {
  if (!FX.s) return;
  const r = await fxReq("POST", fxS("/undo")).catch((e) => toast(e.message, true));
  if (r && r.ok) { toast("Скасовано: " + r.label); await fxReload(); } else if (r) toast("Немає чого скасовувати.");
}
async function fxRedo() {
  if (!FX.s) return;
  const r = await fxReq("POST", fxS("/redo")).catch((e) => toast(e.message, true));
  if (r && r.ok) { toast("Повторено: " + r.label); await fxReload(); } else if (r) toast("Немає чого повторювати.");
}
async function fxToProject() {
  if (!FX.s) return;
  let linked = FX.s.tracks.filter((t) => t.link);
  const pend = linked.filter((t) => t.pending);
  if (pend.length && await inkConfirm("Є результати, що чекають рішення", `<p>Автовідновлення підготувало результати для ${pend.length} дор.: ${pend.map((t) => `<b>${fxE(t.name)}</b>`).join(", ")}. Прийняти їх і перенести в проєкт разом з рештою змін?</p><p class="muted small">«Скасувати» — перенести без них (вони й далі чекатимуть у вкладці «Автовідновлення»).</p>`, "Прийняти й перенести")) {
    try { await fxAcceptAll(pend.map((t) => t.id), true); } catch (e) { return toast(e.message, true); }
    linked = FX.s.tracks.filter((t) => t.link);
  }
  const changed = linked.filter((t) => t.cur !== 0 && !(t.applied && t.applied.v === t.cur));
  if (!changed.length) return toast(FX.s.tracks.some((t) => t.link && t.pending) ? "Спершу прийміть результати у вкладці «Автовідновлення» або натисніть «Виправити все…»." : "Немає змінених доріжок з проєкту, які ще не перенесено.");
  const ok = await inkConfirm("Прийняти зміни в проєкт?", `<p>У проєкт буде перенесено поточні версії доріжок:</p><ul>${changed.map((t) => `<li><b>${fxE(t.name)}</b> — версія ${t.cur}</li>`).join("")}</ul>
    <p class="muted">Для кожної доріжки в проєкті з'явиться нова оброблена версія, і вона одразу почне звучати. Попередній звук не видаляється: його можна повернути у вкладці «Версії» доріжки або через «Правка → Скасувати».</p>`, "Прийняти в проєкт");
  if (!ok) return;
  try {
    const r = await fxJob(fxReq("POST", fxS("/to_project"), { tracks: changed.map((t) => t.id) }), "Переношу зміни в проєкт");
    await fxApplyToEditor(r.done);
    await fxReload();
    if (r.skipped.length) toast("Пропущено: " + r.skipped.map((x) => `${x.name} — ${x.reason}`).join("; "), true);
    if (r.done.length) toast(`Прийнято в проєкт: ${r.done.length} дор. Нові версії вже звучать у редакторі.`);
  } catch (e) {
    toast("Не вдалося перенести: " + e.message, true);
  }
}
async function fxApplyToEditor(done) {
  if (typeof S === "undefined" || !S.pid || !S.mix || !done.length) return;
  const mine = done.filter((d) => d.pid === S.pid);
  if (!mine.length) return;
  if (typeof pushUndo === "function") pushUndo("Реставрація звуку");
  for (const d of mine) {
    for (const t of tracksAll()) {
      if ((t.of || t.id) !== d.base) continue;
      const m = S.mix.tracks[t.id];
      if (m && (m.source || null) === (d.old || null)) m.source = d.vid;
    }
  }
  S.versions = await api.get(`/api/project/${S.pid}/versions`).catch(() => S.versions);
  if (typeof loadAudio === "function") await loadAudio();
  if (typeof afterEdit === "function") afterEdit(true);
  if (typeof saveMix === "function") saveMix();
}
function fxRenderPanel() {
  const tabs = document.getElementById("fx-tabs"), body = document.getElementById("fx-pbody");
  if (!tabs || !body || !FX.s) return;
  const P = fxP();
  tabs.innerHTML = FX_TABS.map(([k, n, h]) => `<button data-tab="${k}"${P.tab === k ? ' class="active"' : ""} data-hint="${fxE(h)}">${n}${k === "auto" && FX.s.tracks.some((t) => t.pending) ? ' <i class="fx-dotp"></i>' : ""}</button>`).join("");
  tabs.onclick = (e) => {
    const b = e.target.closest("[data-tab]");
    if (!b) return;
    P.tab = b.dataset.tab;
    fxSave();
    fxRenderPanel();
  };
  const fn = { arts: fxPanelArts, restore: typeof fxPanelRestore === "function" ? fxPanelRestore : null, auto: typeof fxPanelAuto === "function" ? fxPanelAuto : null,
    ab: typeof fxPanelAB === "function" ? fxPanelAB : null, metrics: typeof fxPanelMetrics === "function" ? fxPanelMetrics : null,
    history: fxPanelHistory, origin: fxPanelOrigin, export: fxPanelExport, report: fxPanelReport, system: fxPanelSystem }[P.tab];
  body.onclick = body.onchange = body.oninput = null;
  if (fn) fn(body);
}
function fxArtStatus(a) {
  return (FX.s.art_status || {})[a.id] || (a.recheck === "усунено" ? "fixed" : a.status || "found");
}
async function fxAllArts() {
  const out = [];
  const tracks = FX.filt.scope === "all" ? FX.s.tracks : FX.s.tracks.filter((t) => t.id === FX.tid);
  for (const t of tracks) {
    const a = await fxAnalysis(t.id);
    if (a) for (const x of a.artifacts) out.push(Object.assign({}, x, { _t: t }));
  }
  return out;
}
function fxArtFilter(list) {
  const f = FX.filt;
  const q = f.q.trim().toLowerCase();
  return list.filter((a) => f.cert[a.certainty] && a.severity >= f.sev && (!f.cat || a.category === f.cat) && (!f.hideDismissed || fxArtStatus(a) !== "dismissed")
    && (!q || [a.name, a.category, a.id, a.explain, a.cause, a._t.name, a.channel].join(" ").toLowerCase().includes(q)));
}
async function fxPanelArts(body) {
  const f = FX.filt;
  const all = await fxAllArts();
  const cats = [...new Set(all.map((a) => a.category))].sort();
  const t = fxTrack();
  const an = t ? await fxAnalysis(t.id) : null;
  if (!an && f.scope === "track") {
    body.innerHTML = `<div class="fx-pempty">Доріжку «${fxE(t ? t.name : "")}» (версія ${t ? t.cur : 0}) ще не проаналізовано. <button class="btn primary sm" data-a="an">Аналізувати</button></div>`;
    body.onclick = (e) => e.target.closest('[data-a="an"]') && fxAnalyze([t.id]);
    return;
  }
  const list = fxArtFilter(all);
  const [sk, sd] = f.sort;
  list.sort((a, b) => {
    const x = sk === "track" ? a._t.name : a[sk], y = sk === "track" ? b._t.name : b[sk];
    return (x === y ? a.t0 - b.t0 : x === null || x === undefined ? 1 : y === null || y === undefined ? -1 : x < y ? -1 : 1) * sd;
  });
  const cols = [["id", "ID"], ["track", "Доріжка"], ["name", "Дефект"], ["category", "Категорія"], ["t0", "Початок"], ["dur", "Тривалість"], ["f_c", "Частоти"], ["level_db", "Рівень"], ["channel", "Канал"], ["severity", "Серйозність"], ["confidence", "Впевненість"], ["certainty", "Достовірність"], ["status", "Статус"]];
  const row = (a) => `<tr class="fx-ar${FX.art && FX.art.id === a.id ? " cur" : ""}${fxArtStatus(a) === "dismissed" ? " dis" : ""}" data-aid="${fxE(a.id)}" data-atid="${a._t.id}">
    <td class="mono small">${fxE(a.id)}</td><td>${fxE(a._t.name)}</td><td><b>${fxE(a.name)}</b></td><td class="muted">${fxE(a.category)}</td>
    <td class="mono">${fxTime(a.t0)}</td><td class="mono">${a.dur >= 1 ? fxN(a.dur, 2, " с") : fxN(a.dur * 1000, 1, " мс")}</td>
    <td class="mono small">${a.f_lo !== null && a.f_lo !== undefined ? `${fxHz(a.f_lo)}–${fxHz(a.f_hi)}` : a.f_c ? fxHz(a.f_c) : "—"}</td><td class="mono">${fxN(a.level_db, 1, " дБ")}</td><td>${fxE(a.channel || "")}</td>
    <td><span class="fx-sev s${a.severity}">${FX_SEV[a.severity] || a.severity}</span></td><td class="mono">${Math.round(a.confidence * 100)}%</td>
    <td><span class="fx-cert ${FX_CERT[a.certainty][1]}">${FX_CERT[a.certainty][0]}</span></td><td class="small">${FX_STATUS[fxArtStatus(a)] || ""}${a.recheck ? ` · <span class="muted">${fxE(a.recheck)}</span>` : ""}</td></tr>
    ${FX.art && FX.art.id === a.id ? `<tr class="fx-adet"><td colspan="13">${fxArtDetails(a)}</td></tr>` : ""}`;
  let rows = "";
  if (f.group) {
    const g = {};
    for (const a of list) (g[f.group === "track" ? a._t.name : a[f.group]] = g[f.group === "track" ? a._t.name : a[f.group]] || []).push(a);
    rows = Object.keys(g).sort().map((k) => `<tr class="fx-grp"><td colspan="13"><b>${fxE(k)}</b> <span class="muted">· ${g[k].length}</span>
      ${f.group === "name" && FX_TYPE_ALGO[g[k][0].type] ? `<button class="btn ghost sm" data-fixgrp="${fxE(g[k][0].type)}" data-hint="Відкрити відновлення для всіх дефектів цієї групи на поточній доріжці">Виправити групу</button>` : ""}</td></tr>${g[k].map(row).join("")}`).join("");
  } else rows = list.map(row).join("");
  body.innerHTML = `<div class="fx-filt">
      <input class="inp" id="fx-q" placeholder="Пошук: назва, категорія, пояснення…" value="${fxE(f.q)}" data-hint="Пошук по назві, категорії, поясненню, причині, доріжці">
      ${Object.entries(FX_CERT).map(([k, [n, c]]) => `<label class="fx-chk ${c}" data-hint="Показувати клас «${n}»"><input type="checkbox" data-cert="${k}"${f.cert[k] ? " checked" : ""}>${n}</label>`).join("")}
      <select id="fx-sev" data-hint="Мінімальна серйозність">${[1, 2, 3, 4].map((v) => `<option value="${v}"${f.sev === v ? " selected" : ""}>≥ ${FX_SEV[v]}</option>`).join("")}</select>
      <select id="fx-cat" data-hint="Лише одна категорія"><option value="">усі категорії</option>${cats.map((c) => `<option${c === f.cat ? " selected" : ""}>${fxE(c)}</option>`).join("")}</select>
      <select id="fx-grp" data-hint="Групувати рядки"><option value="">без групування</option><option value="name"${f.group === "name" ? " selected" : ""}>за типом</option><option value="category"${f.group === "category" ? " selected" : ""}>за категорією</option><option value="track"${f.group === "track" ? " selected" : ""}>за доріжкою</option><option value="certainty"${f.group === "certainty" ? " selected" : ""}>за достовірністю</option></select>
      <div class="seg small" data-hint="Показати дефекти поточної доріжки чи всіх доріжок сесії"><button data-scope="track"${f.scope === "track" ? ' class="active"' : ""}>Ця доріжка</button><button data-scope="all"${f.scope === "all" ? ' class="active"' : ""}>Усі доріжки</button></div>
      <label class="fx-chk" data-hint="Сховати те, що ви позначили як хибне спрацювання"><input type="checkbox" id="fx-hd"${f.hideDismissed ? " checked" : ""}>без хибних</label>
      <span class="muted small">${list.length} / ${all.length}</span>
    </div>
    ${list.length ? `<div class="fx-tbl"><table><thead><tr>${cols.map(([k, n]) => `<th data-sort="${k}"${sk === k ? ` class="s${sd}"` : ""}>${n}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`
      : `<div class="fx-pempty">${all.length ? "Жоден дефект не відповідає фільтрам." : "Дефектів не знайдено. Це добрий знак, але варто також прослухати запис — частина проблем (наприклад, невдалий баланс чи манера виконання) не є технічними дефектами."}</div>`}`;
  const rer = () => fxPanelArts(body);
  body.querySelector("#fx-q").oninput = (e) => { f.q = e.target.value; clearTimeout(rer.t); rer.t = setTimeout(() => { rer(); setTimeout(() => { const q = document.getElementById("fx-q"); if (q) { q.focus(); q.setSelectionRange(q.value.length, q.value.length); } }, 0); }, 250); };
  body.onchange = (e) => {
    const el = e.target;
    if (el.dataset.cert) f.cert[el.dataset.cert] = el.checked ? 1 : 0;
    else if (el.id === "fx-sev") f.sev = +el.value;
    else if (el.id === "fx-cat") f.cat = el.value;
    else if (el.id === "fx-grp") f.group = el.value;
    else if (el.id === "fx-hd") f.hideDismissed = el.checked;
    else return;
    rer();
    if (typeof fxvDraw === "function") fxvDraw();
  };
  body.onclick = async (e) => {
    const sc = e.target.closest("[data-scope]");
    if (sc) { f.scope = sc.dataset.scope; return rer(); }
    const th = e.target.closest("th[data-sort]");
    if (th) { f.sort = [th.dataset.sort, f.sort[0] === th.dataset.sort ? -f.sort[1] : 1]; return rer(); }
    const fg = e.target.closest("[data-fixgrp]");
    if (fg) return fxFixType(fg.dataset.fixgrp);
    const act = e.target.closest("[data-aact]");
    if (act) return fxArtAction(act.dataset.aact, FX.art);
    const tr = e.target.closest(".fx-ar");
    if (!tr) return;
    const a = all.find((x) => x.id === tr.dataset.aid);
    if (!a) return;
    if (a._t.id !== FX.tid) fxSelectTrack(a._t.id);
    FX.art = FX.art && FX.art.id === a.id ? null : a;
    if (FX.art && typeof fxvJump === "function") fxvJump(a);
    rer();
  };
}
function fxFixText(a) {
  const al = a.fix && !/\s/.test(a.fix) && FX.algos && FX.algos.find((x) => x.id === a.fix);
  return al ? `${al.name}. ${al.desc}` : a.fix || "";
}
function fxArtDetails(a) {
  const algo = a.fix_algo || FX_TYPE_ALGO[a.type];
  const al = algo && FX.algos && FX.algos.find((x) => x.id === algo);
  return `<div class="fx-det">
    <div><h4>Що це</h4><p>${fxE(a.explain || "")}</p><h4>Ймовірна причина</h4><p>${fxE(a.cause || "")}</p><h4>Вплив на звучання</h4><p>${fxE(a.impact || "")}</p></div>
    <div><h4>Як виправити</h4><p>${fxE(fxFixText(a))}</p><h4>Можливі побічні ефекти</h4><p>${fxE(a.side_effects || "")}</p>
      <h4>Метод виявлення</h4><p class="muted small">${fxE(a.method || "")}</p>
      <p class="muted small">Час: ${fxTime(a.t0)} – ${fxTime(a.t1)}${a.f_c ? ` · центр ${fxHz(a.f_c)}` : ""}${a.level_db !== null && a.level_db !== undefined ? ` · рівень ${fxN(a.level_db, 1, " дБ")}` : ""} · канал ${fxE(a.channel || "")} · впевненість ${Math.round(a.confidence * 100)}%</p></div>
    <div class="fx-det-acts">
      <button class="btn sm" data-aact="play" data-hint="Прослухати це місце з запасом пів секунди з обох боків">▶ Прослухати</button>
      ${al ? `<button class="btn primary sm" data-aact="fix" data-hint="Відкрити «${fxE(al.name)}» з виділенням саме цього дефекту">Виправити: ${fxE(al.name)}</button>
      <button class="btn sm" data-aact="fixall" data-hint="Відкрити «${fxE(al.name)}» для всіх дефектів цього типу на доріжці">Усі такого типу</button>` : ""}
      <button class="btn ghost sm" data-aact="dismiss" data-hint="Позначити як хибне спрацювання. У звіті буде видно ваше рішення">Хибне</button>
      <button class="btn ghost sm" data-aact="keep" data-hint="Залишити як є: дефект справжній, але виправляти не потрібно (наприклад, художній прийом)">Залишити</button>
      <button class="btn ghost sm" data-aact="review" data-hint="Позначити для перевірки на слух пізніше">Перевірити</button>
      ${fxArtStatus(a) !== "found" ? `<button class="btn ghost sm" data-aact="reset" data-hint="Скинути вашу позначку">Скинути</button>` : ""}
    </div></div>`;
}
async function fxArtAction(k, a) {
  if (!a) return;
  if (k === "play") return typeof fxaPlayRange === "function" && fxaPlayRange(Math.max(0, a.t0 - 0.5), a.t1 + 0.5);
  if (k === "fix") return fxFixArt(a);
  if (k === "fixall") return fxFixType(a.type);
  const st = { dismiss: "dismissed", keep: "accepted", review: "review", reset: null }[k];
  await fxReq("PATCH", fxS(""), { art_status: { [a.id]: st } }).catch((e) => toast(e.message, true));
  FX.s.art_status = FX.s.art_status || {};
  if (st) FX.s.art_status[a.id] = st;
  else delete FX.s.art_status[a.id];
  fxRenderPanel();
  if (typeof fxvDraw === "function") fxvDraw();
}
function fxArtSel(a, padT = 0) {
  const s = { type: "rect", t0: Math.max(0, a.t0 - padT), t1: a.t1 + padT };
  if (a.f_lo !== null && a.f_lo !== undefined) { s.f_lo = a.f_lo; s.f_hi = a.f_hi; }
  return s;
}
function fxFixArt(a) {
  const algo = a.fix_algo || FX_TYPE_ALGO[a.type];
  if (!algo) return toast("Для цього дефекту немає автоматичного інструмента. Скористайтеся порадою з опису.");
  const global = ["dc_offset", "polarity", "imbalance", "bandwidth", "quantization", "hum", "hiss", "noise", "aliasing", "bleed", "lf_phase"].includes(a.type);
  FX.sel = global ? null : fxArtSel(a, ["click", "pop", "discontinuity", "dropout"].includes(a.type) ? 0.01 : 0.05);
  fxP().scope = global ? "track" : "sel";
  FX.restoreAlgo = algo;
  fxP().tab = "restore";
  fxSave();
  if (typeof fxvDraw === "function") fxvDraw();
  fxRenderPanel();
}
async function fxFixType(type) {
  const algo = FX_TYPE_ALGO[type];
  if (!algo) return;
  const an = await fxAnalysis(FX.tid);
  FX.restoreArts = an ? an.artifacts.filter((a) => a.type === type && fxArtStatus(a) !== "dismissed" && fxArtStatus(a) !== "accepted") : [];
  FX.restoreAlgo = algo;
  fxP().scope = FX.restoreArts.length && !["hum", "hiss", "noise", "dc_offset", "polarity", "imbalance", "bandwidth", "quantization", "bleed"].includes(type) ? "group" : "track";
  fxP().tab = "restore";
  fxSave();
  fxRenderPanel();
}
async function fxPanelHistory(body) {
  const s = FX.s, t = fxTrack();
  const chains = await api.get(fxS("/chains")).catch(() => ({}));
  const algoName = (id) => (FX.algos && (FX.algos.find((a) => a.id === id) || {}).name) || id;
  const vers = t ? [...t.versions].reverse() : [];
  const curOps = t ? (t.versions.find((v) => v.v === t.cur) || { ops: [] }).ops : [];
  body.innerHTML = `<div class="fx-cols">
    <div class="fx-col"><h4>Версії «${fxE(t ? t.name : "")}»</h4><p class="muted small">Кожна обробка створює нову версію. Оригінал (версія 0) і всі проміжні версії зберігаються — до будь-якої можна повернутися.</p>
      <div class="fx-vers">${vers.map((v) => `<div class="fx-v${v.v === t.cur ? " cur" : ""}"><b>v${v.v}</b><span>${fxE(v.label)}</span><span class="muted small">${new Date(v.t * 1000).toLocaleTimeString()} · операцій: ${v.ops.length}</span>
        ${v.v === t.cur ? `<span class="fx-tag">поточна</span>` : `<button class="btn ghost sm" data-ver="${v.v}" data-hint="Зробити цю версію поточною. Цю дію теж можна скасувати">Зробити поточною</button>`}</div>`).join("")}</div></div>
    <div class="fx-col"><h4>Ланцюжок поточної версії</h4><p class="muted small">Обробки, з яких складається поточна версія, по порядку від оригіналу. «×» прибирає одну обробку: доріжка заново прораховується з оригіналу без неї, як нова версія.</p>
      ${curOps.length ? `<ol class="fx-ops">${curOps.map((o, i) => `<li><b>${fxE(algoName(o.algo))}</b><span class="muted small">${o.sel ? "виділення" : "уся доріжка"} · ${Object.entries(o.params || {}).slice(0, 4).map(([k, v]) => `${fxE(k)}=${fxE(String(v))}`).join(", ")}</span>
        <button class="x" data-rmop="${i}" data-hint="Прибрати цю обробку з ланцюжка">×</button></li>`).join("")}</ol>
        <div class="fx-row"><button class="btn sm" data-a="savechain" data-hint="Зберегти обробки, застосовані до всієї доріжки, як шаблон для інших доріжок і сесій">Зберегти як ланцюжок…</button></div>` : `<p class="muted">Поточна версія — оригінал без обробок.</p>`}
      <h4>Збережені ланцюжки</h4>${Object.keys(chains).length ? `<div class="fx-chains">${Object.entries(chains).map(([n, ops]) => `<div class="fx-chain"><b>${fxE(n)}</b><span class="muted small">${ops.map((o) => fxE(algoName(o.algo))).join(" → ")}</span>
        <button class="btn ghost sm" data-chain="${fxE(n)}" data-hint="Застосувати ланцюжок до позначених доріжок">Застосувати</button></div>`).join("")}</div>` : `<p class="muted small">Ще немає збережених ланцюжків.</p>`}</div>
    <div class="fx-col"><h4>Історія сесії</h4><p class="muted small">Усі зміни по порядку. Ctrl+Z — скасувати, Ctrl+Y — повторити.</p>
      <ol class="fx-hist">${s.history.map((h, i) => `<li class="${i < s.hpos ? "" : "undone"}"><b>${fxE((fxTrack(h.tid) || {}).name || "")}</b> ${fxE(h.label)} <span class="muted small">v${h.from} → v${h.to}</span></li>`).reverse().join("") || `<li class="muted">Змін ще не було.</li>`}</ol></div></div>`;
  body.onclick = async (e) => {
    const v = e.target.closest("[data-ver]");
    if (v) return fxSetVersion(t.id, +v.dataset.ver);
    const rm = e.target.closest("[data-rmop]");
    if (rm) {
      try {
        await fxJob(fxReq("POST", fxS(`/t/${t.id}/remove_op`), { index: +rm.dataset.rmop }), "Перераховую без обробки");
        await fxReload();
        toast("Обробку прибрано — створено нову версію.");
      } catch (er) { toast(er.message, true); }
      return;
    }
    if (e.target.closest('[data-a="savechain"]')) {
      const n = await fxPrompt("Назва ланцюжка", "Мій ланцюжок", "Буде збережено лише обробки всієї доріжки (без виділених фрагментів).");
      if (!n) return;
      await fxReq("POST", fxS("/chains"), { name: n, track: t.id }).then(() => toast("Ланцюжок збережено.")).catch((er) => toast(er.message, true));
      return fxPanelHistory(body);
    }
    const ch = e.target.closest("[data-chain]");
    if (ch) {
      const tids = FX.pick.size ? [...FX.pick] : [t.id];
      try {
        await fxJob(fxReq("POST", fxS("/chains/apply"), { name: ch.dataset.chain, tracks: tids }), `Ланцюжок «${ch.dataset.chain}»`);
        await fxReload();
        toast("Ланцюжок застосовано.");
      } catch (er) { toast(er.message, true); }
    }
  };
}
async function fxPanelOrigin(body) {
  const t = fxTrack();
  const an = t ? await fxAnalysis(t.id) : null;
  const o = an && an.origin;
  const intro = `<div class="fx-note"><b>Як читати цей розділ.</b> Тут лише виміряні ознаки сигналу, які в наукових публікаціях іноді пов'язують зі способом створення запису. Програма не виносить вердикту і не показує «відсоток ймовірності»: надійної перевіреної моделі для такого висновку в ній немає, а окремі ознаки трапляються і в звичайних записах (гул мережі, синтезатори, кодеки, обробка). Інструменти реставрації не призначені для приховування походження запису і не повинні так використовуватися.</div>`;
  if (!o) { body.innerHTML = intro + `<div class="fx-pempty">Немає даних. Проаналізуйте доріжку.</div>`; return; }
  if (!o.available) { body.innerHTML = intro + `<div class="fx-pempty">${fxE(o.reason || "Вимірювання недоступні.")}</div>`; return; }
  body.innerHTML = intro + `<div class="fx-cols"><div class="fx-col"><table class="fx-kv">
    <tr><td>Стабільні вузькі спектральні піки (1–20 кГц)</td><td class="mono">${o.stationary_count}</td><td class="muted small">Піки, що не зникають у ≥80% 10-секундних вікон незалежно від нот</td></tr>
    <tr><td>Усього кандидатів у піки</td><td class="mono">${o.candidate_peaks}</td><td class="muted small">Піки ≥6 дБ над згладженим спектром</td></tr>
    <tr><td>Регулярний крок між стабільними піками</td><td class="mono">${o.regular_spacing_hz ? fxHz(o.regular_spacing_hz) : "не виявлено"}</td><td class="muted small">Рівний крок іноді лишають модулі підвищення частоти дискретизації в генераторах; так само — деякі синтезатори й обладнання</td></tr>
    <tr><td>Верхня межа спектра</td><td class="mono">${fxHz(o.cutoff_hz)}${o.brickwall ? " (різкий зріз)" : ""}</td><td class="muted small">Різкий зріз типовий для стиснених форматів (MP3, AAC) і ресемплінгу</td></tr>
    <tr><td>Кореляція каналів</td><td class="mono">${fxN(o.stereo_correlation, 3)}</td><td class="muted small">1 — моно, 0 — незалежні канали</td></tr></table>
    <p class="muted small">Метод: ${fxE(o.method || "")}</p></div>
    <div class="fx-col"><h4>Стабільні піки</h4><div class="fx-peaks">${(o.stationary_peaks || []).map((p) => `<span class="mono small" data-pk-hz="${p.hz}">${fxHz(p.hz)} <i class="muted">+${p.prominence_db} дБ</i></span>`).join("") || `<span class="muted">немає</span>`}</div>
    ${(o.notes || []).map((n) => `<p class="muted small">${fxE(n)}</p>`).join("")}</div></div>`;
  body.onclick = (e) => {
    const p = e.target.closest("[data-pk-hz]");
    if (p && typeof fxvShowFreq === "function") fxvShowFreq(+p.dataset.pkHz);
  };
}
function fxPanelExport(body) {
  const P = fxP();
  const E = Object.assign({ what: "mix", source: "cur", format: "wav24", sr: "", dither: true, shaped: false, headroom: "limit", ceiling: -1, bitrate: "320k", stem_mix: false, folder: "", picked: false }, P.exp);
  P.exp = E;
  const lossy = ["mp3", "ogg", "m4a"].includes(E.format);
  const fixed = ["wav16", "flac16", "wav24", "flac24"].includes(E.format);
  body.innerHTML = `<div class="fx-cols"><div class="fx-col">
    <h4>Що експортувати</h4>
    <div class="seg small" data-k="what"><button data-v="mix">Зведення</button><button data-v="stems">Окремі стеми</button><button data-v="diff">Різниця</button><button data-v="all">Усе</button></div>
    <p class="muted small">Зведення враховує гучність, панораму, соло/вимкнення, зсув і плавні вступи доріжок. «Різниця» — що саме прибрала обробка (оригінал мінус поточна версія), для контролю.</p>
    <h4>Джерело</h4><div class="seg small" data-k="source"><button data-v="cur">Поточні версії</button><button data-v="orig">Оригінали</button><button data-v="cand">Кандидати автовідновлення</button></div>
    <label class="fx-chk"><input type="checkbox" data-c="picked"${E.picked ? " checked" : ""}>лише позначені доріжки (${FX.pick.size})</label>
    <label class="fx-chk" data-hint="Застосувати гучність, панораму і фейди до кожного стему окремо"><input type="checkbox" data-c="stem_mix"${E.stem_mix ? " checked" : ""}>стеми з налаштуваннями зведення</label>
  </div><div class="fx-col">
    <h4>Формат</h4><select data-s="format">${[["wav16", "WAV 16 біт"], ["wav24", "WAV 24 біт"], ["wav32f", "WAV 32 біт з плаваючою комою"], ["flac16", "FLAC 16 біт"], ["flac24", "FLAC 24 біт"], ["mp3", "MP3"], ["ogg", "OGG Vorbis"], ["m4a", "M4A (AAC)"]].map(([v, n]) => `<option value="${v}"${E.format === v ? " selected" : ""}>${n}</option>`).join("")}</select>
    ${lossy ? `<label>Бітрейт <select data-s="bitrate">${["128k", "192k", "256k", "320k"].map((b) => `<option${E.bitrate === b ? " selected" : ""}>${b}</option>`).join("")}</select></label><p class="muted small">Стиснені формати втрачають частину звуку. Для архіву й подальшої роботи краще WAV або FLAC.</p>` : ""}
    <label data-hint="Порожньо — без змін. Перетворення частоти використовує високоякісний ресемплер">Частота дискретизації <select data-s="sr"><option value="">як в оригіналі</option>${[44100, 48000, 88200, 96000].map((r) => `<option value="${r}"${+E.sr === r ? " selected" : ""}>${r} Гц</option>`).join("")}</select></label>
    ${fixed ? `<label class="fx-chk" data-hint="Додає дуже тихий шум, щоб при зменшенні розрядності не з'явилися спотворення квантування у тихих місцях"><input type="checkbox" data-c="dither"${E.dither ? " checked" : ""}>дизеринг (TPDF)</label>
      <label class="fx-chk" data-hint="Зсуває шум дизерингу вгору по частотах, де вухо менш чутливе"><input type="checkbox" data-c="shaped"${E.shaped ? " checked" : ""}>формування шуму</label>` : ""}
  </div><div class="fx-col">
    <h4>Запас за піком</h4>
    <div class="seg small" data-k="headroom"><button data-v="limit">Лімітер</button><button data-v="normalize">Зменшити гучність</button><button data-v="none">Не змінювати</button></div>
    <label>Межа справжнього піку <input type="number" step="0.1" min="-12" max="0" value="${E.ceiling}" data-n="ceiling"> dBTP</label>
    <p class="muted small">−1 dBTP — безпечне значення для стрімінгових сервісів. «Лімітер» м'яко притискає лише окремі піки; «Зменшити гучність» опускає весь файл.</p>
    <h4>Куди</h4><div class="fx-row"><input class="inp" data-t="folder" value="${fxE(E.folder)}" placeholder="папка сесії (за замовчуванням)" style="flex:1">${DESK.on ? `<button class="btn ghost sm" data-a="pick">Вибрати…</button>` : ""}</div>
    <p class="muted small">Наявні файли не перезаписуються: до назви додається номер.</p>
    <div class="fx-row"><button class="btn primary" data-a="go">Експортувати</button><span class="muted small" id="fx-exp-res"></span></div>
  </div></div>`;
  for (const g of body.querySelectorAll(".seg[data-k]")) for (const b of g.children) b.classList.toggle("active", E[g.dataset.k] === b.dataset.v);
  body.onclick = async (e) => {
    const b = e.target.closest(".seg[data-k] button");
    if (b) { E[b.parentElement.dataset.k] = b.dataset.v; fxSave(); return fxPanelExport(body); }
    if (e.target.closest('[data-a="pick"]')) {
      const p = await deskPaths(() => DESK.api.open_folder());
      if (p && p[0]) { E.folder = p[0]; fxSave(); fxPanelExport(body); }
      return;
    }
    if (e.target.closest('[data-a="go"]')) {
      const opts = { what: E.what, source: E.source, format: E.format, sr: E.sr || null, dither: E.dither, shaped: E.shaped, headroom: E.headroom, ceiling: E.ceiling, bitrate: E.bitrate, stem_mix: E.stem_mix, folder: E.folder || null, tracks: E.picked && FX.pick.size ? [...FX.pick] : null };
      try {
        const r = await fxJob(fxReq("POST", fxS("/export"), opts), "Експорт");
        const res = body.querySelector("#fx-exp-res");
        if (res) res.innerHTML = `Готово: ${r.files.length} файл(ів). <a href="#" data-open="${fxE(r.folder)}">Відкрити папку</a>${r.notes.length ? `<br>${r.notes.map(fxE).join("<br>")}` : ""}`;
        toast(`Експортовано файлів: ${r.files.length}.`);
      } catch (er) { toast("Експорт не вдався: " + er.message, true); }
      return;
    }
    const o = e.target.closest("[data-open]");
    if (o) { e.preventDefault(); fxReq("POST", fxS("/open"), { path: o.dataset.open }).catch((er) => toast(er.message, true)); }
  };
  body.onchange = (e) => {
    const el = e.target;
    if (el.dataset.c) E[el.dataset.c] = el.checked;
    else if (el.dataset.s) E[el.dataset.s] = el.value;
    else if (el.dataset.n) E[el.dataset.n] = parseFloat(el.value);
    else if (el.dataset.t) E[el.dataset.t] = el.value.trim();
    else return;
    fxSave();
    if (el.dataset.s === "format") fxPanelExport(body);
  };
}
function fxPanelReport(body) {
  body.innerHTML = `<div class="fx-cols"><div class="fx-col"><h4>Звіт про перевірку</h4>
    <p class="muted small">Звіт містить усі доріжки сесії: формат, гучність, піки, рівень шуму, спектрограму, таблицю дефектів з поясненнями, способами виправлення і класом достовірності, а також виміри розділу «Походження». Ваші позначки («хибне», «залишити») теж потрапляють у звіт.</p>
    <div class="fx-repb">
      <button class="fx-impb" data-rep="html"><b>HTML</b><span>Відкривається в будь-якому браузері, зі спектрограмами</span></button>
      <button class="fx-impb" data-rep="pdf"><b>PDF</b><span>Для друку й пересилання</span></button>
      <button class="fx-impb" data-rep="json"><b>JSON</b><span>Повні дані для інших програм</span></button>
      <button class="fx-impb" data-rep="csv"><b>CSV</b><span>Таблиця дефектів для Excel чи Таблиць</span></button>
    </div><label class="fx-chk"><input type="checkbox" id="fx-rep-pick">лише позначені доріжки (${FX.pick.size})</label>
    <div id="fx-rep-res" class="muted small"></div></div></div>`;
  body.onclick = async (e) => {
    const b = e.target.closest("[data-rep]");
    const o = e.target.closest("[data-open],[data-view]");
    if (o) {
      e.preventDefault();
      if (o.dataset.view) return window.open(fxS(`/file?path=${encodeURIComponent(o.dataset.view)}`), "_blank");
      return fxReq("POST", fxS("/open"), { path: o.dataset.open }).catch((er) => toast(er.message, true));
    }
    if (!b) return;
    const tids = body.querySelector("#fx-rep-pick").checked && FX.pick.size ? [...FX.pick] : null;
    const missing = FX.s.tracks.filter((t) => !t.analysis && (!tids || tids.includes(t.id)));
    if (missing.length && !await inkConfirm("Не всі доріжки проаналізовано", `<p>Без аналізу: ${missing.map((t) => fxE(t.name)).join(", ")}. У звіті для них буде позначка «Аналіз не виконано».</p>`, "Усе одно сформувати")) return;
    try {
      const r = await fxJob(fxReq("POST", fxS("/report"), { format: b.dataset.rep, tracks: tids, lang: typeof LANG !== "undefined" ? LANG : "uk" }), "Формую звіт");
      body.querySelector("#fx-rep-res").innerHTML = `Звіт збережено: <b>${fxE(r.name)}</b> (${r.rows} записів) · <a href="#" data-view="${fxE(r.file)}">Відкрити</a> · <a href="#" data-open="${fxE(r.folder)}">Папка</a>`;
    } catch (er) { toast("Звіт не вдався: " + er.message, true); }
  };
}
async function fxPanelSystem(body) {
  body.innerHTML = `<div class="fx-pempty"><span class="fx-spin"></span> Збираю відомості про систему…</div>`;
  let info;
  try { info = await api.get(fxU("/system")); } catch (e) { body.innerHTML = `<div class="fx-pempty">${fxE(e.message)}</div>`; return; }
  const st = FX.s.settings || {};
  const hw = info.hardware;
  const sessions = await api.get(fxU("/sessions")).catch(() => []);
  body.innerHTML = `<div class="fx-cols"><div class="fx-col"><h4>Режим обчислень</h4>
    <table class="fx-kv"><tr><td>Процесор</td><td>${hw.cpu_threads} потоків</td></tr><tr><td>Оперативна пам'ять</td><td>${hw.ram_gb ? fxGB(hw.ram_gb) : "невідомо"}</td></tr>
    <tr><td>Відеокарта</td><td>${hw.gpu ? fxE(hw.gpu) + (hw.gpu_mem_gb ? ` · ${hw.gpu_mem_gb} ГБ` : "") : "не використовується"}</td></tr><tr><td>Вільно на диску</td><td>${fxGB(info.disk_free_gb)}</td></tr>
    <tr><td>Система</td><td>${fxE(info.os)} · Python ${fxE(info.python)}</td></tr></table>
    <div class="seg small" id="fx-dev" data-hint="Як обчислювати. Відеокарта прискорює лише нейромережеві методи; аналіз і більшість реставрації працюють на процесорі">${[["auto", "Авто"], ["cpu", "Процесор"], ["gpu", "Відеокарта"]].map(([v, n]) => `<button data-v="${v}"${(st.device || "auto") === v ? ' class="active"' : ""}${v === "gpu" && !hw.gpu ? " disabled" : ""}>${n}</button>`).join("")}</div>
    <label class="fx-chk" data-hint="Обробка частинами, по одній доріжці, без паралельності. Повільніше, але працює на комп'ютерах з 4 ГБ пам'яті та на дуже довгих файлах"><input type="checkbox" id="fx-low"${st.low_memory ? " checked" : ""}>економія пам'яті</label>
    <label data-hint="Скільки доріжок аналізувати одночасно. 0 — автоматично">Паралельних потоків <input type="number" id="fx-wk" min="0" max="16" value="${st.workers || 0}" style="width:60px"></label>
    <label data-hint="Множник чутливості детекторів. Більше — знаходить слабші дефекти, але більше гіпотез і хибних спрацювань">Чутливість <input type="range" id="fx-sens" min="0.5" max="2" step="0.05" value="${st.sensitivity || 1}"><span class="mono small" id="fx-sens-v">${(+(st.sensitivity || 1)).toFixed(2)}</span></label>
    <p class="muted small">Рекомендований режим для цього комп'ютера: <b>${{ cpu: "процесор", gpu: "відеокарта", low: "економія пам'яті" }[info.recommended_mode]}</b>.</p>
  </div><div class="fx-col"><h4>Залежності</h4><table class="fx-kv">${info.deps.map((d) => `<tr><td><b>${fxE(d.package)}</b>${d.required ? "" : ' <span class="muted small">' + tr("за бажанням") + '</span>'}<br><span class="muted small">${fxE(d.desc)}</span></td>
      <td>${d.installed ? `<span class="fx-ok">встановлено</span> <span class="muted small">${fxE(d.version || "")}</span>` : `<span class="fx-no">немає</span>`}</td><td class="muted small">${fxE(d.license)}</td></tr>`).join("")}</table>
    <p class="muted small">Відсутні необов'язкові пакети лише вимикають окремі можливості: без FFmpeg недоступні MP3/OGG/M4A, без reportlab PDF буде простішим.</p>
  </div><div class="fx-col"><h4>Моделі</h4><p class="muted small">Файли моделей розділення: <b>${fxMB(info.models.total_mb)}</b>.</p><p class="muted small mono">${fxE(info.models.folder)}</p><p class="muted small">Модель завантажується лише при першому використанні нейромережевого методу.</p>
    ${info.models.files.length ? `<table class="fx-kv">${info.models.files.map((f) => `<tr><td class="mono small">${fxE(f.file)}</td><td>${f.size_mb} МБ</td><td><button class="btn ghost sm" data-delm="${fxE(f.file)}" data-hint="Видалити файл моделі, щоб звільнити місце. За потреби його буде завантажено знову">Видалити</button></td></tr>`).join("")}</table>` : `<p class="muted small">Моделей не завантажено.</p>`}
    <h4>Сесії</h4><p class="muted small">Усі сесії: <b>${fxMB(info.sessions_mb)}</b>. <a href="#" data-open="${fxE(info.folder)}">Відкрити папку</a></p>
    <div class="fx-sl">${sessions.map((x) => `<div class="fx-chain"><b>${fxE(x.title || x.id)}</b><span class="muted small">${x.tracks} дор. · ${new Date(x.updated * 1000).toLocaleString()}</span>
      ${x.id === FX.sid ? `<span class="fx-tag">відкрита</span>` : `<button class="btn ghost sm" data-opens="${x.id}">Відкрити</button>`}<button class="x" data-dels="${x.id}" data-hint="Видалити сесію і всі її версії. Оригінальні файли на диску не зміняться">×</button></div>`).join("")}</div>
  </div></div>`;
  const patch = (d) => fxReq("PATCH", fxS(""), d).then((s) => { FX.s.settings = s.settings; }).catch((e) => toast(e.message, true));
  body.onclick = async (e) => {
    const dv = e.target.closest("#fx-dev button");
    if (dv && !dv.disabled) { await patch({ device: dv.dataset.v }); return fxPanelSystem(body); }
    const dm = e.target.closest("[data-delm]");
    if (dm) {
      if (!await inkConfirm("Видалити модель?", `<p>Файл <b>${fxE(dm.dataset.delm)}</b> буде видалено. Його буде завантажено знову при наступному використанні.</p>`, "Видалити", true)) return;
      await fxReq("DELETE", fxU(`/models/${encodeURIComponent(dm.dataset.delm)}`)).catch((er) => toast(er.message, true));
      return fxPanelSystem(body);
    }
    const o = e.target.closest("[data-open]");
    if (o) { e.preventDefault(); return fxReq("POST", fxS("/open"), { path: o.dataset.open }).catch((er) => toast(er.message, true)); }
    const os = e.target.closest("[data-opens]");
    if (os) return fxLoad(os.dataset.opens);
    const ds = e.target.closest("[data-dels]");
    if (ds) {
      if (!await inkConfirm("Видалити сесію?", "<p>Сесію і всі її версії, звіти та експорти в папці сесії буде видалено. Ваші оригінальні файли на диску не зміняться.</p>", "Видалити", true)) return;
      await fxReq("DELETE", fxU(`/s/${ds.dataset.dels}`));
      if (ds.dataset.dels === FX.sid) { FX.sid = null; FX.s = null; fxP().lastSid = null; fxSave(); fxRender(); fxSessList(); return; }
      fxSessList();
      return fxPanelSystem(body);
    }
  };
  body.onchange = (e) => {
    if (e.target.id === "fx-low") patch({ low_memory: e.target.checked });
    if (e.target.id === "fx-wk") patch({ workers: Math.max(0, parseInt(e.target.value) || 0) });
    if (e.target.id === "fx-sens") patch({ sensitivity: parseFloat(e.target.value) });
  };
  body.oninput = (e) => { if (e.target.id === "fx-sens") body.querySelector("#fx-sens-v").textContent = (+e.target.value).toFixed(2); };
}
const FX_KEYS = [
  ["Пробіл", "Відтворити / зупинити"], ["A", "Перемкнути A ↔ B без клацання"], ["D", "Слухати різницю (що прибрала обробка)"], ["L", "Повтор виділеного фрагмента"],
  ["1 … 6", "Інструмент: курсор, час, частоти, прямокутник, пензель, ласо"], ["Колесо", "Масштаб за часом біля курсора"], ["Shift + колесо", "Прокрутка за часом"],
  ["Alt + колесо", "Масштаб за частотою"], ["Середня кнопка / H + тягнути", "Перетягнути вигляд"], ["+ / −", "Збільшити / зменшити"], ["0", "Показати всю доріжку"],
  ["N / P", "Наступний / попередній дефект"], ["Enter", "Відкрити відновлення для виділення"], ["Esc", "Зняти виділення; ще раз — закрити вікно"], ["Delete", "Зняти виділення"],
  ["Ctrl + Z / Ctrl + Y", "Скасувати / повторити"], ["M", "Вимкнути звук поточної доріжки"], ["F", "Повний екран"], ["Home / End", "На початок / кінець"], ["?", "Ця підказка"]
];
function fxShowKeys() {
  inkConfirm("Гарячі клавіші", `<table class="fx-kv">${FX_KEYS.map(([k, v]) => `<tr><td><kbd>${fxE(k)}</kbd></td><td>${fxE(v)}</td></tr>`).join("")}</table>`, "Зрозуміло");
}
function fxKeys(e) {
  const m = document.getElementById("fx-modal");
  if (!m || m.hidden) return;
  if (document.getElementById("ink-confirm") && !document.getElementById("ink-confirm").hidden) return;
  const tg = e.target;
  if (tg && (tg.tagName === "INPUT" && !["checkbox", "range", "radio"].includes(tg.type) || tg.tagName === "TEXTAREA" || tg.tagName === "SELECT" || tg.isContentEditable)) {
    if (e.key === "Escape") tg.blur();
    return;
  }
  const k = e.key, ctrl = e.ctrlKey || e.metaKey;
  let done = true;
  if (ctrl && (k === "z" || k === "Z") && !e.shiftKey) fxUndo();
  else if (ctrl && (k === "y" || k === "Y" || ((k === "z" || k === "Z") && e.shiftKey))) fxRedo();
  else if (ctrl) done = false;
  else if (k === " ") typeof fxaToggle === "function" && fxaToggle();
  else if (k === "a" || k === "A") typeof fxaAB === "function" && fxaAB();
  else if (k === "d" || k === "D") typeof fxaLane === "function" && fxaLane("d");
  else if (k === "l" || k === "L") typeof fxaLoopToggle === "function" && fxaLoopToggle();
  else if (/^[1-6]$/.test(k)) typeof fxvTool === "function" && fxvTool(["pointer", "time", "freq", "rect", "brush", "lasso"][+k - 1]);
  else if (k === "+" || k === "=") typeof fxvZoom === "function" && fxvZoom(0.6);
  else if (k === "-" || k === "_") typeof fxvZoom === "function" && fxvZoom(1 / 0.6);
  else if (k === "0") typeof fxvFit === "function" && fxvFit();
  else if (k === "n" || k === "N") typeof fxvNextArt === "function" && fxvNextArt(1);
  else if (k === "p" || k === "P") typeof fxvNextArt === "function" && fxvNextArt(-1);
  else if (k === "Enter") { if (FX.sel) { fxP().tab = "restore"; fxP().scope = "sel"; fxRenderPanel(); } }
  else if (k === "Escape") { if (FX.sel || FX.art) { FX.sel = null; FX.art = null; typeof fxvDraw === "function" && fxvDraw(); } else fxClose(); }
  else if (k === "Delete" || k === "Backspace") { FX.sel = null; typeof fxvDraw === "function" && fxvDraw(); }
  else if (k === "m" || k === "M") { const t = fxTrack(); if (t) fxPatchTrack(t.id, { mute: !t.mute }); }
  else if (k === "f" || k === "F") fxToggleFull();
  else if (k === "Home") typeof fxaSeek === "function" && fxaSeek(0);
  else if (k === "End") typeof fxaSeek === "function" && fxaSeek((fxTrack() || {}).duration || 0);
  else if (k === "?") fxShowKeys();
  else if (k === "h" || k === "H") typeof fxvTool === "function" && fxvTool("hand");
  else done = false;
  if (done) { e.preventDefault(); e.stopImmediatePropagation(); }
  else if (!ctrl && k.length === 1) e.stopImmediatePropagation();
}
(function fxHook() {
  if (typeof MENUS === "object" && MENUS["Інструменти"]) {
    const prev = MENUS["Інструменти"];
    MENUS["Інструменти"] = () => prev().concat([null, ["Аудіоекспертиза і реставрація…", () => openForensic()]]);
  }
  const noise = document.getElementById("t-noise");
  if (noise && !document.getElementById("t-forensic")) {
    const b = document.createElement("button");
    b.className = "btn ghost";
    b.id = "t-forensic";
    b.dataset.hint = "Аудіоекспертиза і реставрація: глибока перевірка всіх доріжок проєкту на дефекти, спектральний редактор, автовідновлення з порівнянням до/після";
    b.innerHTML = `<svg viewBox="0 0 24 24" width="15" height="15" style="vertical-align:-2px;margin-right:5px"><circle cx="10" cy="10" r="6" fill="none" stroke="currentColor" stroke-width="2"/><path d="M14.5 14.5 20 20M7 10h1.5l1-2.5 1.5 5 1-2.5H13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>Експертиза`;
    b.onclick = () => openForensic({ project: !FX.sid || !(FX.s && FX.s.project && FX.s.project.pid === S.pid) });
    noise.after(b);
  }
})();
