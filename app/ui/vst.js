"use strict";
const VSTS = { list: [], loaded: false, available: true, folders: [], defaults: [] };
async function vstLoad() {
  try {
    const j = await api.get("/api/vst");
    VSTS.list = j.plugins || [];
    VSTS.available = j.available;
    VSTS.folders = j.folders || [];
    VSTS.defaults = j.default || [];
    VSTS.loaded = true;
  } catch (e) {
  }
  return VSTS;
}
vstLoad();
const vstKey = (p) => `${p.path}::${p.name || ""}`;
const vstFx = () => VSTS.list.filter((p) => !p.error && !p.instrument);
const vstInst = () => VSTS.list.filter((p) => !p.error && p.instrument);
function vstByKey(k) {
  return VSTS.list.find((p) => vstKey(p) === k);
}
async function vstWait(jid, onProg) {
  for (;;) {
    await new Promise((r) => setTimeout(r, 600));
    const j = await api.get(`/api/process/${jid}`);
    if (onProg) onProg(j.progress || 0);
    if (j.status !== "running") {
      if (j.status !== "done") throw new Error(j.error || "помилка");
      return j.result;
    }
  }
}
async function vstEdit(key, state) {
  const p = vstByKey(key);
  if (!p) throw new Error("Виберіть плагін.");
  toast(`Відкриваю вікно «${p.name}». Налаштуйте звук і закрийте вікно плагіна — налаштування збережуться.`);
  const r = await api.post("/api/vst/edit", { path: p.path, name: p.name || null, state: state || null });
  const res = await vstWait(r.job);
  return res.state;
}
async function openVstManager() {
  await vstLoad();
  const modal = $("#vst-modal"), box = $("#vst-body");
  const fx = vstFx(), inst = vstInst(), bad = VSTS.list.filter((p) => p.error);
  const row = (p) => `<div class="lib-row"><b>${escapeHtml(p.name)}</b><span class="muted small">${escapeHtml(p.vendor || "")}</span><span class="tag">${p.instrument ? "інструмент" : "ефект"}</span></div>`;
  box.innerHTML = !VSTS.available ? `<p class="warn">Модуль VST ще не встановлено. Оновіть програму з архіву або запустіть інсталятор InkBeat-Setup ще раз (проєкти залишаться).</p>` : `
    <p class="muted">InkBeat працює з плагінами формату <b>VST3</b>: ефекти (FabFilter, Waves, Valhalla, iZotope…) і інструменти (Serum, Vital, Kontakt, Spitfire…). Старі плагіни лише у форматі VST2 (.dll) не підтримуються, але більшість виробників ставлять VST3 разом із VST2.</p>
    <div class="vst-top"><button class="btn primary sm" id="vst-scan">Знайти плагіни</button><button class="btn ghost sm" id="vst-rescan" data-hint="Перевірити всі плагіни заново, навіть знайомі">Пересканувати все</button><button class="btn ghost sm" id="vst-add">Додати папку…</button><span class="muted small" id="vst-st">${VSTS.list.length ? `Знайдено: ${fx.length} ефектів, ${inst.length} інструментів` : "Ще не шукали"}</span></div>
    <div class="pbar" id="vst-pb" hidden><div id="vst-bar"></div></div>
    <div class="muted small">Папки пошуку: ${VSTS.defaults.concat(VSTS.folders).map((f) => `<span class="kbd">${escapeHtml(f)}</span>${VSTS.folders.includes(f) ? ` <button class="link" data-rmf="${escapeHtml(f)}">прибрати</button>` : ""}`).join(" ")}</div>
    <div class="vst-cols"><div><h4 class="br-cat">Ефекти (${fx.length})</h4><div class="lib-list">${fx.map(row).join("") || '<div class="empty small">Немає</div>'}</div></div>
    <div><h4 class="br-cat">Інструменти (${inst.length})</h4><div class="lib-list">${inst.map(row).join("") || '<div class="empty small">Немає</div>'}</div></div></div>
    ${bad.length ? `<details class="muted small"><summary>Не вдалося завантажити: ${bad.length}</summary>${bad.map((p) => `<div>${escapeHtml(p.name)} — ${escapeHtml(p.error)}</div>`).join("")}</details>` : ""}
    <p class="muted small">Як користуватися: <b>ефект</b> — вкладка «Обробка звуку» → «VST-плагін»; <b>інструмент</b> — вкладка «Інструмент (MIDI)» → «VST-інструмент».</p>`;
  const scan = async (force) => {
    $("#vst-pb").hidden = false;
    $("#vst-st").textContent = "Шукаю й перевіряю плагіни… Кожен відкривається окремо, тож перший раз це може зайняти кілька хвилин.";
    try {
      const r = await api.post("/api/vst/scan", { force });
      await vstWait(r.job, (p) => $("#vst-bar").style.width = p * 100 + "%");
      toast("Пошук плагінів завершено.");
    } catch (e) {
      toast("Помилка пошуку: " + e.message, true);
    }
    openVstManager();
  };
  if ($("#vst-scan")) {
    $("#vst-scan").onclick = () => scan(false);
    $("#vst-rescan").onclick = () => scan(true);
    $("#vst-add").onclick = async () => {
      let f = null;
      if (DESK.on) {
        const p = await DESK.api.open_folder();
        f = p && p[0];
      } else f = (prompt("Шлях до папки з VST3-плагінами:", "C:\\\\Program Files\\\\Common Files\\\\VST3") || "").trim();
      if (!f) return;
      try {
        await api.post("/api/vst/folders", { folder: f });
        scan(false);
      } catch (e) {
        toast(e.message, true);
      }
    };
    $$("[data-rmf]", box).forEach((b) => b.onclick = async () => {
      await api.post("/api/vst/folders", { folder: b.dataset.rmf, remove: true });
      openVstManager();
    });
  }
  modal.hidden = false;
}
PROC.vst = {
  name: "VST-плагін",
  icon: "⧉",
  desc: "Обробити запис будь-яким вашим VST3-ефектом (FabFilter, Waves, Valhalla, iZotope…). Виберіть плагін, натисніть «Вікно плагіна», налаштуйте звук і закрийте вікно — далі прослухайте фрагмент і застосуйте.",
  params: () => [{ k: "plugin", label: "Плагін", options: [["", vstFx().length ? "— виберіть —" : "— немає (Інструменти → VST-плагіни) —"]].concat(vstFx().map((p) => [vstKey(p), `${p.name}${p.vendor ? " · " + p.vendor : ""}`])) }, { k: "mix", label: "Mix", min: 0, max: 1, step: 0.01, pct: true, unit: "%", hint: "Скільки обробленого звуку (паралельна обробка)" }],
  defaults: () => window.__vstP = { plugin: S.lastVst || "", mix: 1, state: null, stateKey: null },
  presets: {}
};
const _openProcessV = openProcess;
openProcess = function(op, opts) {
  _openProcessV(op, opts);
  if (op !== "vst") return;
  const ctls = $("#proc-ctls");
  if (!ctls) return;
  if (!vstFx().length) {
    ctls.insertAdjacentHTML("beforebegin", `<p class="warn">Плагіни ще не знайдено. <button class="link" id="vst-find">Знайти VST-плагіни</button></p>`);
    $("#vst-find").onclick = () => {
      $("#proc-modal").hidden = true;
      openVstManager();
    };
    return;
  }
  const btn = document.createElement("button");
  btn.className = "btn ghost";
  btn.id = "vst-open-ed";
  btn.textContent = "Вікно плагіна…";
  btn.dataset.hint = "Відкрити рідне вікно плагіна: крутіть ручки, вибирайте пресети, потім закрийте вікно";
  ctls.after(btn);
  const st = document.createElement("span");
  st.className = "muted small";
  st.id = "vst-ed-st";
  btn.after(st);
  const P = window.__vstP;
  const sel = ctls.querySelector("select");
  if (sel) sel.addEventListener("change", () => {
    if (P.stateKey !== sel.value) {
      P.state = null;
      st.textContent = "";
    }
    S.lastVst = sel.value;
  });
  btn.onclick = async () => {
    const key = sel ? sel.value : "";
    if (!key) return toast("Виберіть плагін.", true);
    btn.disabled = true;
    st.textContent = " Вікно плагіна відкрито — після налаштування закрийте його.";
    try {
      const state = await vstEdit(key, P.stateKey === key ? P.state : null);
      P.state = state;
      P.stateKey = key;
      P.label = (vstByKey(key) || {}).name;
      st.textContent = " Налаштування збережено. Натисніть «Прослухати».";
      sel.dispatchEvent(new Event("change"));
    } catch (e) {
      toast("Плагін: " + e.message, true);
      st.textContent = "";
    }
    btn.disabled = false;
  };
};
const _renderInstTabV = renderInstTab;
renderInstTab = function(el, T) {
  _renderInstTabV(el, T);
  if (!T || !T.t || T.master) return;
  const m = T.m, cur = m.vst || {};
  const box = document.createElement("div");
  box.className = "vst-inst";
  const list = vstInst();
  box.innerHTML = `<h4 class="br-cat">VST-інструмент</h4>
    ${list.length ? `<div class="vst-row"><select id="vi-sel"><option value="">— виберіть інструмент —</option>${list.map((p) => `<option value="${escapeHtml(vstKey(p))}" ${cur.plugin === vstKey(p) ? "selected" : ""}>${escapeHtml(p.name)}${p.vendor ? " · " + escapeHtml(p.vendor) : ""}</option>`).join("")}</select>
      <button class="btn ghost sm" id="vi-ed" data-hint="Відкрити вікно інструмента: вибрати пресет, налаштувати звук">Налаштувати звук…</button>
      <button class="btn primary sm" id="vi-render" data-hint="Зіграти всі ноти цієї доріжки вибраним VST-інструментом і додати результат новою аудіодоріжкою">Записати партію</button></div>
      <p class="muted small" id="vi-st">${cur.state ? "Звук налаштовано." : "Виберіть інструмент і налаштуйте звук у його вікні."} Ноти доріжки зіграє ваш інструмент (Serum, Vital, Kontakt…), а результат з'явиться новою аудіодоріжкою.</p>` : `<p class="muted small">VST-інструментів не знайдено. <button class="link" id="vi-find">Знайти VST-плагіни</button></p>`}`;
  el.appendChild(box);
  if (!list.length) {
    $("#vi-find", box).onclick = openVstManager;
    return;
  }
  $("#vi-sel", box).onchange = (e) => {
    m.vst = { plugin: e.target.value, state: null };
    saveMix();
  };
  $("#vi-ed", box).onclick = async () => {
    const key = $("#vi-sel", box).value;
    if (!key) return toast("Виберіть інструмент.", true);
    try {
      $("#vi-st", box).textContent = "Вікно інструмента відкрито — налаштуйте звук і закрийте його.";
      const state = await vstEdit(key, m.vst && m.vst.plugin === key ? m.vst.state : null);
      m.vst = { plugin: key, state };
      saveMix();
      $("#vi-st", box).textContent = "Звук налаштовано. Тепер «Записати партію».";
    } catch (e) {
      toast("Плагін: " + e.message, true);
    }
  };
  $("#vi-render", box).onclick = async () => {
    const key = $("#vi-sel", box).value, p = vstByKey(key);
    if (!p) return toast("Виберіть інструмент.", true);
    const P = period(), pad = S.B.timing.pad;
    const notes = arranged(T.t).map((n) => [n[0] * P - pad, n[1] * P, n[2], n[3]]);
    if (!notes.length) return toast("На доріжці немає нот.", true);
    const btn = $("#vi-render", box);
    btn.disabled = true;
    btn.textContent = "Граю…";
    try {
      await flushMix();
      const r = await api.post(`/api/project/${S.pid}/vstrender`, { path: p.path, name: p.name || null, state: m.vst && m.vst.plugin === key ? m.vst.state : null, notes, duration: arrEnd() * P - pad + 3, track_name: `${p.name} · ${T.t.name}` });
      await vstWait(r.job, (f) => btn.textContent = `Граю… ${Math.round(f * 100)}%`);
      m.mute = true;
      await flushMix();
      await reloadProject();
      toast(`Партію зіграно інструментом «${p.name}» — нова доріжка внизу. MIDI-доріжку вимкнено (M), щоб не дублювалась.`);
    } catch (e) {
      toast("Не вдалося: " + e.message, true);
      btn.disabled = false;
      btn.textContent = "Записати партію";
    }
  };
};
(function vstMenus() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([null, ["VST-плагіни…", openVstManager]]);
})();
async function vstWear(tid, body) {
  const r = await api.post("/api/plugins/sample", body);
  if (r.error) throw new Error(r.error);
  const x = await vstWait(r.job);
  const inst = { type: "multi", name: x.name, zones: x.zones, drums: false, src: x.src, params: { gain: 1, attack: 1, release: 1, vel: 0.7, tune: 0 } };
  await sbxBuffers(inst);
  pushUndo("інструмент із плагіна");
  mt(tid).inst = inst;
  saveMix();
  await flushMix();
  return x.name;
}
const _renderInstTabP = renderInstTab;
renderInstTab = function(el, T) {
  _renderInstTabP(el, T);
  const box = $(".vst-inst", el);
  if (!box || !T || !T.t || !vstInst().length) return;
  const d = document.createElement("div");
  d.className = "vst-row";
  d.innerHTML = `<button class="btn primary sm" id="vi-notes" data-hint="${escapeHtml(tr("Програма зніме звук вибраного плагіна й гратиме ним ноти цієї доріжки. Ноти лишаються нотами, звукової доріжки не буде"))}">${tr("Грати ноти цим звуком")}</button><span id="vi-bank"></span>`;
  box.appendChild(d);
  const run = async (b, body) => {
    b.disabled = true;
    const was = b.textContent;
    b.textContent = tr("Знімаю звук…");
    try {
      const n = await vstWear(T.t.id, body);
      toast(`${tr("Тепер ноти грає")}: ${n}`);
      if (typeof renderDock === "function") renderDock();
    } catch (e) { toast(e.message, true); }
    b.disabled = false;
    b.textContent = was;
  };
  $("#vi-notes", d).onclick = (e) => {
    const key = ($("#vi-sel", box) || {}).value, p = key && vstByKey(key), st = T.m.vst || {};
    if (!p) return toast(tr("Виберіть інструмент."), true);
    run(e.target, { path: p.path, name: p.name || null, state: st.plugin === key ? st.state : null, title: p.name });
  };
  api.get("/api/plugins/patches").then((x) => {
    const g = Object.entries(x.groups || {}), at = $("#vi-bank", d);
    if (!g.length || !at) return;
    at.innerHTML = `<select id="vi-patch"><option value="">${tr("Готові звуки Surge XT")}</option>${g.map(([k, v]) => `<optgroup label="${escapeHtml(k)}">${v.map((n) => `<option value="${escapeHtml(`${k}/${n}`)}">${escapeHtml(n)}</option>`).join("")}</optgroup>`).join("")}</select>`;
    $("#vi-patch", at).onchange = (e) => { if (e.target.value) run($("#vi-notes", d), { patch: e.target.value }); };
  }).catch(() => {});
};
async function vstAutoBox(box) {
  const s = await api.get("/api/plugins/free").catch(() => null);
  if (!s || !s.supported) return;
  const d = document.createElement("div");
  d.id = "vst-auto";
  d.className = "vst-free";
  const draw = (x) => {
    d.innerHTML = `<h4 class="br-cat">${tr("Програма встановлює сама")}</h4><div class="vst-free-list">${x.plugins.map((p) => `<div class="lib-row"><b>${escapeHtml(p.title)}</b><span class="muted small">${escapeHtml(tr(p.what))} · ${Math.round(p.size / 1e6)} ${tr("МБ")} · ${escapeHtml(p.license)}</span><span class="spacer"></span>${p.error ? `<span class="warn small">${escapeHtml(tr(p.error))}</span>` : ""}${p.running ? `<span class="muted small">${Math.round(p.progress * 100)}%</span>` : p.installed ? `<span class="ok small">${tr("Встановлено")}</span><button class="link" data-pr="${p.id}">${tr("Видалити")}</button>` : `<button class="btn sm" data-pi="${p.id}">${tr("Встановити")}</button>`}</div>`).join("")}</div>`;
    $$("[data-pi]", d).forEach((b) => b.onclick = async () => {
      const r = await api.post(`/api/plugins/free/${b.dataset.pi}/install`, {}).catch((e) => ({ error: e.message }));
      if (r.error) return toast(r.error, true);
      vstWait(r.job).then(() => toast(tr("Плагін готовий до роботи."))).catch((e) => toast(e.message, true));
      watch();
    });
    $$("[data-pr]", d).forEach((b) => b.onclick = async () => {
      const r = await api.post(`/api/plugins/free/${b.dataset.pr}/remove`, {}).catch((e) => ({ error: e.message }));
      if (r.error) return toast(r.error, true);
      await vstLoad();
      draw(await api.get("/api/plugins/free"));
    });
  };
  const watch = async () => {
    for (;;) {
      await new Promise((r) => setTimeout(r, 900));
      if (!document.body.contains(d) || $("#vst-modal").hidden) return;
      const x = await api.get("/api/plugins/free").catch(() => null);
      if (!x) continue;
      draw(x);
      if (!x.plugins.some((p) => p.running)) return vstLoad();
    }
  };
  draw(s);
  box.prepend(d);
  if (s.plugins.some((p) => p.running)) watch();
}
const VST_FREE = [
  ["Vital", "Синтезатор з хвильовими таблицями: сучасні баси, ліди й пади", "https://vital.audio"],
  ["Ample Guitar M Lite", "Жива акустична гітара з боєм і перебором. Потрібна безкоштовна реєстрація на сайті виробника", "https://www.amplesound.net/en/index.asp"],
  ["Ample Bass P Lite", "Бас-гітара зі слайдами. Потрібна безкоштовна реєстрація на сайті виробника", "https://www.amplesound.net/en/index.asp"],
  ["MT Power Drum Kit", "Живі барабани. Під час першого запуску просить код, який безкоштовно видає сайт виробника", "https://www.powerdrumkit.com"],
  ["TAL-NoiseMaker", "Аналоговий синт у стилі 80-х: прості, теплі звуки", "https://tal-software.com/products/tal-noisemaker"],
  ["Dexed", "FM-синтезатор у стилі Yamaha DX7: електропіаніно, дзвони, баси", "https://asb2m10.github.io/dexed/"],
  ["OB-Xd", "Віртуальний аналоговий синт у стилі Oberheim", "https://www.discodsp.com/obxd/"],
  ["Odin 2", "Напівмодульний синтезатор з великою бібліотекою пресетів", "https://thewavewarden.com/odin2"],
];
const _openVstManagerF = openVstManager;
openVstManager = async function() {
  await _openVstManagerF();
  const box = $("#vst-body");
  if (!box || $("#vst-free", box)) return;
  vstAutoBox(box);
  const have = (n) => VSTS.list.some((p) => !p.error && (p.name || "").toLowerCase().replace(/[^a-z0-9]/g, "").includes(n.toLowerCase().replace(/[^a-z0-9]/g, "")));
  const j = await api.get("/api/vst").catch(() => ({}));
  const d = document.createElement("div");
  d.id = "vst-free";
  d.className = "vst-free";
  d.innerHTML = `${j.vst2 ? `<p class="warn small">${tr("Знайдено")} ${j.vst2} ${tr("файлів старого формату VST2. InkBeat працює з VST3 — більшість виробників дають безкоштовно й VST3-версію: перевстановіть плагін і поставте галочку VST3.")}</p>` : ""}
    <h4 class="br-cat">${tr("Інші безкоштовні плагіни: ставляться з сайту виробника")}</h4>
    <div class="vst-free-list">${VST_FREE.map(([n, dsc, url]) => `<div class="lib-row"><b>${escapeHtml(n)}</b><span class="muted small">${escapeHtml(tr(dsc))}</span><span class="spacer"></span>${have(n) ? `<span class="ok small">${tr("встановлено")}</span>` : `<a class="btn ghost sm" href="${url}" target="_blank" rel="noopener" data-hint="${escapeHtml(tr("Відкрити офіційний сайт. Після встановлення натисніть «Знайти плагіни»"))}">${tr("Завантажити")}</a>`}</div>`).join("")}</div>
    <p class="muted small">${tr("Порада: під час встановлення залишайте стандартну папку VST3 — тоді InkBeat знайде плагін сам. Якщо плагін зависає чи падає, програма продовжить працювати: кожен плагін запускається окремо.")}</p>`;
  box.appendChild(d);
};
