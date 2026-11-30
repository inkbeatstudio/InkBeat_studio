"use strict";
const TB = { m: null, api: null, ids: null, from: 1, to: 16, view: {}, tune: {}, speed: 1, layout: "page", loading: null };
const TB_TUNINGS = {
  guitar: [
    ["std", "Стандартний E A D G B E", [64, 59, 55, 50, 45, 40]],
    ["dropd", "Drop D", [64, 59, 55, 50, 45, 38]],
    ["half", "На півтону нижче", [63, 58, 54, 49, 44, 39]],
    ["dadgad", "DADGAD", [62, 57, 55, 50, 45, 38]],
    ["seven", "7 струн", [64, 59, 55, 50, 45, 40, 35]],
  ],
  bass: [
    ["std", "4 струни E A D G", [43, 38, 33, 28]],
    ["five", "5 струн B E A D G", [43, 38, 33, 28, 23]],
    ["dropd", "Drop D", [43, 38, 33, 26]],
  ],
};
const TB_DUR = { w: 1, h: 2, q: 4, "8": 8, "16": 16 };
const TB_NAMES_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const TB_NAMES_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];
const TB_KS = { 0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", "-1": "F", "-2": "Bb", "-3": "Eb", "-4": "Ab", "-5": "Db", "-6": "Gb" };
const TB_MAXF = 22;

function tbFamily(t) {
  const k = String(t.kind || t.role || "").toLowerCase();
  const p = +t.program || 0;
  if (k === "bass" || (p >= 32 && p <= 39)) return "bass";
  if (k === "guitar" || (p >= 24 && p <= 31)) return "guitar";
  return "";
}
function tbTuning(t) {
  const fam = tbFamily(t);
  if (!fam) return null;
  const list = TB_TUNINGS[fam];
  return (list.find((x) => x[0] === TB.tune[t.id]) || list[0])[2];
}
function tbPitchName(p, fifths) {
  const names = fifths < 0 ? TB_NAMES_FLAT : TB_NAMES_SHARP;
  return names[((p % 12) + 12) % 12] + (Math.floor(p / 12) - 1);
}
function tbFit(p, tun) {
  const lo = Math.min(...tun), hi = Math.max(...tun) + TB_MAXF;
  while (p < lo) p += 12;
  while (p > hi) p -= 12;
  return p;
}
function tbFinger(ps, tun, prev) {
  const want = [...new Set(ps.map((p) => tbFit(p, tun)))].sort((a, b) => b - a).slice(0, tun.length);
  const opts = want.map((p) => tun.map((o, s) => [s, p - o]).filter(([, f]) => f >= 0 && f <= TB_MAXF));
  let best = null, bestCost = Infinity;
  const used = new Set(), pick = [];
  const score = () => {
    const fr = pick.map((x) => x[1]).filter((f) => f > 0);
    const lo = fr.length ? Math.min(...fr) : 0, hi = fr.length ? Math.max(...fr) : 0;
    if (hi - lo > 4) return Infinity;
    const mid = fr.length ? (lo + hi) / 2 : prev;
    return (hi - lo) * 2 + Math.abs(mid - prev) * 0.6 + (fr.reduce((a, f) => a + f, 0) / Math.max(1, fr.length)) * 0.15;
  };
  const walk = (i) => {
    if (i === opts.length) {
      const c = score();
      if (c < bestCost) { bestCost = c; best = pick.map((x, k) => ({ p: want[k], s: x[0], f: x[1] })); }
      return;
    }
    for (const o of opts[i]) {
      if (used.has(o[0])) continue;
      used.add(o[0]); pick.push(o);
      walk(i + 1);
      pick.pop(); used.delete(o[0]);
    }
    if (!opts[i].length) { pick.push([-1, 0]); walk(i + 1); pick.pop(); }
  };
  walk(0);
  if (!best) {
    best = [];
    const free = new Set(tun.map((_, s) => s));
    for (const p of want) {
      let s = [...free].sort((a, b) => Math.abs(p - tun[a] - prev) - Math.abs(p - tun[b] - prev)).find((k) => p - tun[k] >= 0 && p - tun[k] <= TB_MAXF);
      if (s === undefined) continue;
      free.delete(s);
      best.push({ p, s, f: p - tun[s] });
    }
  }
  return best.filter((x) => x.s >= 0);
}
function tbEsc(s) { return String(s).replace(/\\/g, "\\\\").replace(/"/g, '\\"'); }
function tbTrackTex(t, measures, fifths) {
  const tun = TB.view[t.id] !== "score" ? tbTuning(t) : null;
  const prog = Math.max(0, Math.min(127, +t.program || (tun ? (tbFamily(t) === "bass" ? 33 : 25) : 0)));
  const lines = [`\\track ("${tbEsc(t.name)}") { instrument ${prog} }`];
  const show = TB.view[t.id] === "tabs" ? "tabs" : "score tabs";
  lines.push(tun ? `\\staff { ${show} }` : "\\staff { score }");
  if (tun) lines.push(`\\tuning (${tun.map((p) => tbPitchName(p, 1)).join(" ")})`);
  const ps = trackNotes(t).map((n) => n[2]).sort((a, b) => a - b);
  if (ps.length && ps[Math.floor(ps.length / 2)] < 57) lines.push("\\clef F4");
  let prevHand = 3, prevMap = new Map();
  const bars = measures.map((evs) => {
    const out = [];
    for (const e of evs) {
      const dur = TB_DUR[e.type] || 4;
      const dot = e.dot ? "{d}" : "";
      if (!e.ps || !e.ps.length) { out.push(`r.${dur}${dot}`); prevMap = new Map(); continue; }
      let notes;
      if (tun) {
        const fing = tbFinger(e.ps, tun, prevHand);
        if (e.tieStop) for (const n of fing) { const old = prevMap.get(n.p); if (old) { n.s = old.s; n.f = old.f; } }
        const fr = fing.map((n) => n.f).filter((f) => f > 0);
        if (fr.length) prevHand = (Math.min(...fr) + Math.max(...fr)) / 2;
        notes = fing.map((n) => `${n.f}.${n.s + 1}${e.tieStop && prevMap.has(n.p) ? "{t}" : ""}`);
        prevMap = new Map(fing.map((n) => [n.p, n]));
      } else {
        notes = e.ps.map((p) => `${tbPitchName(p, fifths)}${e.tieStop && prevMap.has(p) ? "{t}" : ""}`);
        prevMap = new Map(e.ps.map((p) => [p, { p }]));
      }
      if (!notes.length) { out.push(`r.${dur}${dot}`); continue; }
      out.push(`(${notes.join(" ")}).${dur}${dot}`);
    }
    return out.join(" ") || "r.1";
  });
  lines.push(bars.join(" |\n") + " |");
  return lines.join("\n");
}
function tbTex(ids, fromBar, toBar) {
  const bpb = S.B.timing.bpb, fifths = scKeyFifths();
  const head = [`\\title "${tbEsc(S.B.project.title)}"`, `\\tempo ${Math.max(20, Math.round(S.B.timing.bpm))}`, `\\ts (${bpb} 4)`, `\\ks ${TB_KS[fifths] || "C"}`];
  const parts = ids.map((id) => findT(id)).filter(Boolean).map((t) => tbTrackTex(t, scMeasures(t, fromBar, toBar), fifths));
  return head.join("\n") + "\n" + parts.join("\n");
}
function tbLoad() {
  if (window.alphaTab) return Promise.resolve();
  if (TB.loading) return TB.loading;
  TB.loading = new Promise((res, rej) => {
    const s = document.createElement("script");
    s.src = "/ui/vendor/alphatab/alphaTab.min.js";
    s.onload = () => res();
    s.onerror = () => { TB.loading = null; rej(new Error("Не вдалося завантажити модуль табів. Перезапустіть InkBeat.")); };
    document.head.appendChild(s);
  });
  return TB.loading;
}
function tbDestroy() {
  if (TB.api) { try { TB.api.destroy(); } catch (e) {} TB.api = null; }
}
function tbRender() {
  const m = TB.m, host = $("#tb-score", m), st = $("#tb-state", m);
  if (!TB.ids.length) { tbDestroy(); host.innerHTML = `<div class="dock-empty">Позначте хоча б одну партію.</div>`; return; }
  const tex = tbTex(TB.ids, TB.from, TB.to);
  TB.tex = tex;
  if (!TB.api) {
    host.innerHTML = "";
    const base = location.origin + "/ui/vendor/alphatab/";
    TB.api = new alphaTab.AlphaTabApi(host, {
      core: { fontDirectory: base + "font/", scriptFile: base + "alphaTab.min.js", engine: "svg" },
      display: { layoutMode: TB.layout === "page" ? "page" : "horizontal", scale: 0.95 },
      notation: { elements: { guitarTuning: false } },
      player: { enablePlayer: true, enableCursor: true, enableUserInteraction: true, soundFont: base + "soundfont/sonivox.sf2", scrollElement: $("#tb-scroll", m) },
    });
    TB.api.soundFontLoad.on((e) => { if (e && e.total) st.textContent = `Звуки для програвання: ${Math.round((e.loaded / e.total) * 100)}%`; });
    TB.api.playerReady.on(() => { st.textContent = "Готово. Натисніть ▶ або клацніть ноту, щоб почати з неї."; $("#tb-play", m).disabled = false; });
    TB.api.playerStateChanged.on((e) => { $("#tb-play", m).textContent = e.state === 1 ? "❚❚ Пауза" : "▶ Грати"; });
    TB.api.renderFinished.on(() => { if (!$("#tb-play", m).disabled) st.textContent = "Готово."; });
    TB.api.error.on((e) => { st.textContent = "Помилка: " + (e && e.message || e); });
  }
  TB.api.playbackSpeed = TB.speed;
  try { TB.api.tex(tex); } catch (e) { st.textContent = "Не вдалося побудувати таби: " + e.message; }
}
async function tbSaveBlob(bytes, name, mime) {
  if (DESK.on) {
    let bin = "";
    const u = bytes instanceof Uint8Array ? bytes : new TextEncoder().encode(bytes);
    for (let i = 0; i < u.length; i += 0x8000) bin += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
    const r = await api.post(`/api/project/${S.pid}/save_bytes`, { name, b64: btoa(bin) }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(r.error, true);
    return toast(`Збережено «${name}» у папці експорту проєкту → «Ноти».`, false, ["Відкрити папку", () => api.post(`/api/project/${S.pid}/open_path`, { path: r.path })]);
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: mime }));
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
}
async function openTabs() {
  if (!S.B || S.view !== "project") return toast("Спершу відкрийте проєкт.", true);
  const list = tracksAll().filter((t) => !t.is_drums && trackNotes(t).length);
  if (!list.length) return toast("У проєкті ще немає нот. Спершу розпізнайте ноти доріжок або додайте MIDI-партію.", true);
  if (!TB.ids) {
    const strung = list.filter((t) => tbFamily(t));
    TB.ids = [(S.sel && list.find((t) => t.id === S.sel) || strung[0] || list[0]).id];
  }
  TB.ids = TB.ids.filter((id) => list.some((t) => t.id === id));
  if (!TB.ids.length) TB.ids = [list[0].id];
  if (S.loop && S.loop.on) { TB.from = Math.floor(tmM(S.loop.a) / S.B.timing.bpb) + 1; TB.to = Math.max(TB.from, Math.ceil(tmM(S.loop.b) / S.B.timing.bpb)); }
  else if (!TB.opened) { TB.from = Math.max(1, Math.floor(tmM(S.playBeat) / S.B.timing.bpb) + 1); TB.to = TB.from + 15; }
  TB.opened = true;
  let m = document.getElementById("tabs-modal");
  if (!m) { m = document.createElement("div"); m.className = "modal"; m.id = "tabs-modal"; document.body.appendChild(m); }
  TB.m = m;
  tbDestroy();
  const rowFor = (t) => {
    const fam = tbFamily(t);
    const on = TB.ids.includes(t.id);
    const tune = fam ? `<select class="tb-tune" data-id="${escapeHtml(t.id)}" data-hint="Стрій інструмента. Від нього залежить, на яких ладах і струнах будуть ноти">${TB_TUNINGS[fam].map((x) => `<option value="${x[0]}" ${(TB.tune[t.id] || "std") === x[0] ? "selected" : ""}>${x[1]}</option>`).join("")}</select>` : "";
    const view = fam ? `<select class="tb-view" data-id="${escapeHtml(t.id)}" data-hint="Що показувати для цієї партії: ноти й таби разом, лише таби або лише ноти">${[["both", "Ноти + таби"], ["tabs", "Лише таби"], ["score", "Лише ноти"]].map(([v, n]) => `<option value="${v}" ${(TB.view[t.id] || "both") === v ? "selected" : ""}>${n}</option>`).join("")}</select>` : `<span class="muted small">ноти</span>`;
    return `<div class="tb-row"><label class="chk"><input type="checkbox" value="${escapeHtml(t.id)}" ${on ? "checked" : ""}> ${escapeHtml(t.name)}</label>${view}${tune}</div>`;
  };
  m.innerHTML = `<div class="modal-card tabs-card"><div class="modal-head"><h3>Таби й ноти</h3><button class="x" data-close>&times;</button></div>
    <div class="modal-body">
      <div class="tb-side">
        <div class="tb-parts" data-hint="Позначте партії. Для гітари й баса автоматично підбираються лади й струни — так, щоб рука рухалась якнайменше">${list.map(rowFor).join("")}</div>
        <div class="tb-ctl">
          <label>Такти <input type="number" id="tb-from" min="1" value="${TB.from}"> – <input type="number" id="tb-to" min="1" value="${TB.to}"></label>
          <label data-hint="Сторінка — як у нотному зошиті. Стрічка — один довгий рядок, зручно грати разом із прокруткою">Вигляд <select id="tb-layout"><option value="page" ${TB.layout === "page" ? "selected" : ""}>Сторінка</option><option value="horizontal" ${TB.layout !== "page" ? "selected" : ""}>Стрічка</option></select></label>
        </div>
        <div class="tb-ctl">
          <button class="btn primary sm" id="tb-play" disabled data-hint="Програти таби вбудованими звуками. Курсор показує, яку ноту грати зараз">▶ Грати</button>
          <button class="btn ghost sm" id="tb-stop" data-hint="Зупинити й повернутись на початок">■</button>
          <label data-hint="Швидкість програвання для розучування. Висота нот не змінюється">Темп <select id="tb-speed">${[0.5, 0.6, 0.75, 0.9, 1, 1.25].map((v) => `<option value="${v}" ${v === TB.speed ? "selected" : ""}>${Math.round(v * 100)}%</option>`).join("")}</select></label>
          <label class="chk" data-hint="Клацання метронома під час програвання"><input type="checkbox" id="tb-metro"> Метроном</label>
          <label class="chk" data-hint="Один такт відліку перед початком"><input type="checkbox" id="tb-count"> Відлік</label>
        </div>
        <div class="tb-ctl">
          <button class="btn ghost sm" id="tb-gp" data-hint="Файл Guitar Pro (.gp). Відкривається в Guitar Pro 7/8, TuxGuitar, MuseScore 4 і багатьох застосунках для гітаристів">Guitar Pro ⤓</button>
          <button class="btn ghost sm" id="tb-tex" data-hint="Текстовий запис табів. Його можна редагувати в будь-якому текстовому редакторі">Текст табів ⤓</button>
          <button class="btn ghost sm" id="tb-print" data-hint="Надрукувати або зберегти як PDF">Друк / PDF</button>
        </div>
        <p class="muted small" id="tb-state">Готую таби…</p>
        <p class="muted small">Ноти округлено до шістнадцятих. Барабани сюди не потрапляють — для них є «Ноти барабанів» у піано-ролі.</p>
      </div>
      <div id="tb-scroll" class="tb-scroll"><div id="tb-score" class="tb-score"></div></div>
    </div></div>`;
  const close = () => { tbDestroy(); m.hidden = true; };
  $$("[data-close]", m).forEach((b) => b.onclick = close);
  const sync = () => {
    TB.ids = $$(".tb-parts input:checked", m).map((x) => x.value);
    TB.from = Math.max(1, +$("#tb-from", m).value || 1);
    TB.to = Math.max(TB.from, Math.min(TB.from + 199, +$("#tb-to", m).value || TB.from));
    $$(".tb-tune", m).forEach((s) => TB.tune[s.dataset.id] = s.value);
    $$(".tb-view", m).forEach((s) => TB.view[s.dataset.id] = s.value);
    const lay = $("#tb-layout", m).value;
    if (lay !== TB.layout) { TB.layout = lay; tbDestroy(); }
    tbRender();
  };
  $$(".tb-parts input, .tb-tune, .tb-view, #tb-from, #tb-to, #tb-layout", m).forEach((x) => x.onchange = sync);
  $("#tb-play", m).onclick = () => TB.api && TB.api.playPause();
  $("#tb-stop", m).onclick = () => TB.api && TB.api.stop();
  $("#tb-speed", m).onchange = (e) => { TB.speed = +e.target.value; if (TB.api) TB.api.playbackSpeed = TB.speed; };
  $("#tb-metro", m).onchange = (e) => { if (TB.api) TB.api.metronomeVolume = e.target.checked ? 1 : 0; };
  $("#tb-count", m).onchange = (e) => { if (TB.api) TB.api.countInVolume = e.target.checked ? 1 : 0; };
  const base = () => S.B.project.title.replace(/[\\/:*?"<>|]+/g, "_");
  $("#tb-gp", m).onclick = () => {
    if (!TB.api || !TB.api.score) return;
    try { tbSaveBlob(new alphaTab.exporter.Gp7Exporter().export(TB.api.score, TB.api.settings), `${base()} - таби.gp`, "application/octet-stream"); }
    catch (e) { toast("Не вдалося зберегти: " + e.message, true); }
  };
  $("#tb-tex", m).onclick = () => TB.tex && tbSaveBlob(TB.tex, `${base()} - таби.txt`, "text/plain");
  $("#tb-print", m).onclick = () => TB.api && TB.api.print();
  m.hidden = false;
  try { await tbLoad(); tbRender(); }
  catch (e) { $("#tb-score", m).innerHTML = `<div class="dock-empty">${escapeHtml(e.message)}</div>`; }
}
(function tbMenus() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Таби й ноти з програванням, Guitar Pro…", needProject(openTabs)]]);
})();
