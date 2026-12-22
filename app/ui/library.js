"use strict";
const SLIB = { items: [], genres: [], loaded: 0, buf: new Map(), notes: new Map(), kits: new Map(), ready: new Map(), dec: null, poll: 0 };
const LIB_ROLE = [
  ["", "Усе"], ["oneshot", "Удари"], ["drums", "Лупи ударних"], ["bass", "808 і бас"], ["chords", "Акорди"], ["melody", "Мелодії"], ["vox", "Вокал"], ["fx", "Ефекти"], ["full", "Готові біти"],
];
const LIB_ROLE_OF = { kick: "oneshot", snare: "oneshot", clap: "oneshot", hat: "oneshot", open: "oneshot", crash: "oneshot", ride: "oneshot", perc: "oneshot",
  drums: "drums", top: "drums", perc_loop: "drums", "808": "bass", bass: "bass", stab: "chords", chords: "chords", pad: "chords", melody: "melody", arp: "melody",
  vox: "vox", vox_loop: "vox", fx: "fx", full: "full" };
const LIB_SYN = { boombap: "boombap", afrobeat: "afro", amapiano: "afro", etno: "909", cinematic: "808", rnb: "lofi", pop: "909", jazz: "acoustic", rock: "rock", lofi: "lofi",
  trap: "trap", drill: "drill", phonk: "phonk", house: "house", techno: "techno", dnb: "dnb", reggaeton: "reggaeton", synthwave: "synthwave" };

async function libLoad(force) {
  if (!force && SLIB.items.length && Date.now() - SLIB.loaded < 20000) return SLIB.items;
  if (typeof smpLoad === "function" && typeof SMP !== "undefined") {
    await smpLoad(true).catch(() => {});
    SLIB.items = SMP.items || [];
    SLIB.genres = SMP.genres || [];
  } else {
    const r = await api.get("/api/soundbank").catch(() => ({ items: [], genres: [] }));
    SLIB.items = r.items || [];
    SLIB.genres = r.genres || [];
  }
  SLIB.loaded = Date.now();
  libKits();
  return SLIB.items;
}
function libRole(it) {
  if (it.role) return LIB_ROLE_OF[it.role] || "";
  if (it.kind === "hit" || it.pad) return /ефект|fx|riser|impact/i.test(it.cat + it.name) ? "fx" : "oneshot";
  if (it.kind === "loop") return it.drum ? "drums" : /бас|808/i.test(it.name) ? "bass" : /акорд/i.test(it.name) ? "chords" : "melody";
  if (it.kind === "note") return /808|бас/i.test(it.name) ? "bass" : "chords";
  return "";
}
function libUrl(id, fit) {
  if (fit && (Math.abs(fit.factor - 1) > 1e-3 || fit.semis)) return `/api/soundbank/fit?f=${encodeURIComponent(id)}&factor=${fit.factor}&semis=${fit.semis || 0}`;
  return `/api/soundbank/file?f=${encodeURIComponent(id)}`;
}
function libDecoder() {
  if (!SLIB.dec) { try { SLIB.dec = new OfflineAudioContext(2, 1, 44100); } catch (e) { SLIB.dec = new (window.AudioContext || window.webkitAudioContext)(); } }
  return SLIB.dec;
}
function libBuffer(id, fit) {
  const key = id + (fit ? `|${fit.factor.toFixed(4)}|${fit.semis || 0}` : "");
  if (SLIB.buf.has(key)) return SLIB.buf.get(key);
  const p = fetch(libUrl(id, fit)).then((r) => { if (!r.ok) throw new Error(tr("Звук не знайдено — можливо, набір перестворюється. Спробуйте за хвилину.")); return r.arrayBuffer(); })
    .then((ab) => libDecoder().decodeAudioData(ab));
  SLIB.buf.set(key, p);
  p.catch(() => SLIB.buf.delete(key));
  return p;
}
async function libNotes(id) {
  if (SLIB.notes.has(id)) return SLIB.notes.get(id);
  const r = await api.get(`/api/soundbank/notes?f=${encodeURIComponent(id)}`);
  SLIB.notes.set(id, r);
  return r;
}
function libGenreOf(gid) { return (SLIB.genres || []).find((g) => g.id === gid); }
function libBuilt() { return (SLIB.genres || []).filter((g) => g.built); }
function libKits() {
  if (typeof DRUM_KITS === "undefined" || typeof KIT_SYN === "undefined") return;
  for (const g of libBuilt()) {
    const k = "pk:" + g.id;
    if (!DRUM_KITS.some((x) => x[0] === k)) DRUM_KITS.push([k, `${tr(g.name)} · InkBeat`]);
    KIT_SYN.add(k);
  }
}
function libKitLoad(gid) {
  if (SLIB.kits.has(gid)) return SLIB.kits.get(gid);
  const p = (async () => {
    if (!SLIB.items.length) await libLoad();
    const its = SLIB.items.filter((i) => i.genre === gid && i.kind !== "loop" && i.role);
    const out = {}, tk = (libGenreOf(gid) || {}).takes || {};
    await Promise.all(its.map(async (it) => {
      try {
        const b = await libBuffer(it.id);
        const takes = (await Promise.all((tk[it.id] || []).map((id) => libBuffer(id).catch(() => null)))).filter(Boolean);
        (out[it.role] = out[it.role] || []).push({ b, it, takes });
      } catch (e) {}
    }));
    for (const k of Object.keys(out)) out[k].sort((a, b) => a.it.name.localeCompare(b.it.name, "uk", { numeric: true }));
    SLIB.ready.set(gid, out);
    return out;
  })();
  SLIB.kits.set(gid, p);
  p.catch(() => SLIB.kits.delete(gid));
  return p;
}
function libKitPick(kit, note) {
  const pick = (role, i) => { const a = kit[role]; return a && a.length ? a[Math.min(a.length - 1, i)] : null; };
  if (note === 36) return pick("kick", 0);
  if (note === 35) return pick("kick", 1);
  if (note === 38) return pick("snare", 0);
  if (note === 40) return pick("snare", 1) || pick("snare", 0);
  if (note === 39) return pick("clap", 0) || pick("snare", 0);
  if (note === 37) return (kit.perc || []).find((x) => /Рімшот/.test(x.it.name)) || pick("perc", 0);
  if (note === 42) return pick("hat", 0);
  if (note === 44) return pick("hat", 1) || pick("hat", 0);
  if (note === 46) return pick("open", 0) || pick("hat", 0);
  if (note === 49 || note === 57) return pick("crash", 0);
  if (note === 51 || note === 59 || note === 53) return pick("ride", 0) || pick("crash", 0);
  if ([41, 43, 45, 47, 48, 50].includes(note)) return pick("perc", [41, 43, 45, 47, 48, 50].indexOf(note) % Math.max(1, (kit.perc || []).length)) || pick("kick", 2);
  const all = (kit.perc || []).concat(kit.fx || []);
  return all.length ? all[note % all.length] : pick("kick", 0);
}
function libTakeIdx(e, note, t) {
  const n = 1 + ((e && e.takes) || []).length;
  if (n < 2) return 0;
  const h = Math.sin(Math.round(t * 1000) * 0.6173 + note * 5.113) * 31337.77, r = h - Math.floor(h);
  return Math.min(n - 1, Math.floor(r * n));
}
function libTake(e, note, t) {
  const i = libTakeIdx(e, note, t);
  return i ? e.takes[i - 1] : e.b;
}
function libKitTake(kit, note, t) {
  if (typeof kit !== "string" || !kit.startsWith("pk:")) return 0;
  const ready = SLIB.ready.get(kit.slice(3)), e = ready && libKitPick(ready, note);
  return e ? libTakeIdx(e, note, t) : 0;
}
const LIB_SOFT = { kick: [2600, 9], snare: [2400, 10], clap: [2400, 9], hat: [3500, 8], open: [3500, 8], crash: [3000, 6], ride: [3000, 6], perc: [2500, 8] };
if (typeof kitSynth === "function") {
  const libBaseKit = kitSynth;
  kitSynth = function (ctx, out, kit, note, vel, t0, pad) {
    if (typeof kit !== "string" || !kit.startsWith("pk:")) return libBaseKit(ctx, out, kit, note, vel, t0, pad);
    const gid = kit.slice(3), ready = SLIB.ready.get(gid);
    if (!ready) { libKitLoad(gid); return libBaseKit(ctx, out, LIB_SYN[gid] || "trap", note, vel, t0, pad || {}); }
    const e = libKitPick(ready, note);
    if (!e) return libBaseKit(ctx, out, LIB_SYN[gid] || "trap", note, vel, t0, pad || {});
    const b = libTake(e, note, typeof DSP.voiceAt === "number" ? DSP.voiceAt : t0);
    pad = pad || {};
    const s = ctx.createBufferSource(), g = ctx.createGain();
    s.buffer = b;
    s.playbackRate.value = Math.pow(2, (pad.tune || 0) / 12);
    const v = (0.3 + 0.7 * vel) * (pad.vol ?? 1);
    g.gain.setValueAtTime(v, t0);
    if (pad.decay != null && pad.decay < 0.99) g.gain.setTargetAtTime(0, t0 + 0.02 + b.duration * pad.decay * 0.3, b.duration * pad.decay * 0.2 + 0.01);
    let dest = out;
    if (pad.pan && ctx.createStereoPanner) { const pn = ctx.createStereoPanner(); pn.pan.value = pad.pan; pn.connect(out); dest = pn; }
    const soft = LIB_SOFT[e.it.role];
    if (soft && vel < 0.97) {
      const sh = ctx.createBiquadFilter();
      sh.type = "highshelf";
      sh.frequency.value = soft[0];
      sh.gain.value = -soft[1] * Math.min(1, (0.97 - vel) / 0.67);
      s.connect(sh); sh.connect(g);
    } else s.connect(g);
    g.connect(dest);
    s.start(t0);
  };
}
function libPickerHtml(o) {
  const packs = [...new Set(SLIB.items.map((i) => i.pack))];
  const pname = (p) => { const g = (SLIB.genres || []).find((x) => "genre_" + x.id === p); return g ? tr(g.name) : p === "user" ? tr("Мої семпли") : p === "essentials" ? tr("Базові звуки") : p === "sonicpi" ? "Sonic Pi" : p; };
  return `<div class="modal-card lib-card"><div class="modal-head"><h3>${escapeHtml(o.title || tr("Звук із бібліотеки"))}</h3><button class="x" data-close>&times;</button></div>
    <div class="modal-body">
      <div class="lib-top"><input type="search" id="lib-q" placeholder="${escapeHtml(tr("Пошук: бочка, 808, мелодія, трап…"))}" value="${escapeHtml(SLIB.q || "")}">
        <select id="lib-pack"><option value="">${tr("Усі набори")}</option>${packs.map((p) => `<option value="${escapeHtml(p)}" ${SLIB.pk === p ? "selected" : ""}>${escapeHtml(pname(p))}</option>`).join("")}</select></div>
      <div class="lib-roles">${LIB_ROLE.map(([k, n]) => `<button data-role="${k}" class="${(SLIB.role || "") === k ? "act" : ""}">${tr(n)}</button>`).join("")}</div>
      <div class="lib-list" id="lib-list"></div>
      <p class="muted small" id="lib-st"></p>
    </div></div>`;
}
function libPick(o = {}) {
  return new Promise(async (resolve) => {
    await libLoad();
    let m = document.getElementById("lib-modal");
    if (!m) { m = document.createElement("div"); m.className = "modal"; m.id = "lib-modal"; document.body.appendChild(m); }
    m.innerHTML = libPickerHtml(o);
    m.hidden = false;
    let audio = null;
    const stop = () => { if (audio) { audio.pause(); audio = null; } $$(".lib-play.on", m).forEach((b) => b.classList.remove("on")); };
    const done = (v) => { stop(); m.hidden = true; resolve(v); };
    const draw = () => {
      const q = (SLIB.q || "").toLowerCase().trim(), role = SLIB.role || "", pk = SLIB.pk || "";
      let list = SLIB.items.filter((i) => (!o.filter || o.filter(i)) && (!role || libRole(i) === role) && (!pk || i.pack === pk) && (!q || (i.name + " " + (i.tags || "") + " " + (i.cat || "")).toLowerCase().includes(q)));
      const total = list.length;
      list = list.slice(0, 300);
      const box = $("#lib-list", m);
      if (!SLIB.items.length) {
        const b = (SLIB.genres || []).find((g) => g.building);
        box.innerHTML = `<p class="muted">${b ? `${tr("Набори звуків створюються у фоні")}: ${escapeHtml(tr(b.name))} ${Math.round((b.progress || 0) * 100)}%. ${tr("Перші звуки з'являться за хвилину.")}` : tr("Бібліотека поки порожня. Відкрийте «Бібліотека звуків» → «Жанрові набори…» і створіть набір.")}</p>`;
        return;
      }
      box.innerHTML = list.map((i, k) => `<div class="lib-row" data-k="${k}"><button class="lib-play" data-play="${k}" title="${escapeHtml(tr("Прослухати"))}">▶</button>
        <div class="lib-nm"><b>${escapeHtml(i.name)}</b><span class="muted small">${escapeHtml(i.cat || "")}${i.bpm ? ` · ${i.bpm} BPM` : ""}${i.key ? ` · ${["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][i.key.tonic]} ${i.key.mode === "minor" ? tr("мінор") : tr("мажор")}` : ""}${i.root_name ? ` · ${i.root_name}` : ""}${i.dur ? ` · ${i.dur.toFixed(1)} с` : ""}</span></div>
        ${o.midi && i.has_notes && !i.drum ? `<button class="btn ghost sm" data-midi="${k}" data-hint="${escapeHtml(tr("Поставити як ноти: можна міняти інструмент, тональність і самі ноти"))}">${tr("Як ноти")}</button>` : ""}
        <button class="btn primary sm" data-use="${k}">${tr("Обрати")}</button></div>`).join("");
      $("#lib-st", m).textContent = total > list.length ? `${tr("Показано")} ${list.length} ${tr("з")} ${total}. ${tr("Уточніть пошук.")}` : `${total} ${tr("звуків")}`;
      box._list = list;
    };
    draw();
    const q = $("#lib-q", m);
    q.oninput = () => { SLIB.q = q.value; draw(); };
    $("#lib-pack", m).onchange = (e) => { SLIB.pk = e.target.value; draw(); };
    $$("[data-role]", m).forEach((b) => b.onclick = () => { SLIB.role = b.dataset.role; $$("[data-role]", m).forEach((x) => x.classList.toggle("act", x === b)); draw(); });
    m.onclick = (e) => {
      if (e.target === m || e.target.closest("[data-close]")) return done(null);
      const list = $("#lib-list", m)._list || [];
      const pl = e.target.closest("[data-play]");
      if (pl) {
        const it = list[+pl.dataset.play], was = pl.classList.contains("on");
        stop();
        if (!was && it) { audio = new Audio(libUrl(it.id)); audio.loop = it.kind === "loop"; audio.play().catch(() => {}); pl.classList.add("on"); }
        return;
      }
      const u = e.target.closest("[data-use]");
      if (u) return done({ item: list[+u.dataset.use], midi: false });
      const md = e.target.closest("[data-midi]");
      if (md) return done({ item: list[+md.dataset.midi], midi: true });
    };
    setTimeout(() => q.focus(), 30);
  });
}
async function libPoll() {
  clearTimeout(SLIB.poll);
  try {
    const before = libBuilt().length;
    await libLoad(true);
    const building = (SLIB.genres || []).some((g) => g.building || (!g.built && !g.old));
    if (libBuilt().length !== before && typeof sbxRender === "function" && document.querySelector(".sb2-main")) sbxRender();
    SLIB.poll = setTimeout(libPoll, building ? 15000 : 120000);
  } catch (e) { SLIB.poll = setTimeout(libPoll, 60000); }
}
setTimeout(libPoll, 3000);
