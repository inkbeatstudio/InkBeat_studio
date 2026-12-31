"use strict";
const FZ = { sig: {}, timer: 0, busy: false };
function fzSig(id) {
  const t = findT(id), m = t && mt(id);
  return m ? JSON.stringify([trackNotes(t), m.inst, m.fx, m.mfx, m.clips]) : "";
}
(function freezeWatch() {
  const freeze = nativeFreeze;
  nativeFreeze = async function (ids) {
    const sig = Object.fromEntries(ids.map((id) => [id, fzSig(id)]));
    const r = await freeze(ids);
    if (r && r.ok) for (const id of ids) if (S.frozen[id]) FZ.sig[id] = sig[id];
    return r;
  };
  const edit = afterEdit;
  afterEdit = function () {
    const stale = Object.keys(S.frozen || {}).filter((id) => FZ.sig[id] && FZ.sig[id] !== fzSig(id));
    for (const id of stale) { delete S.frozen[id]; delete FZ.sig[id]; }
    const r = edit.apply(this, arguments);
    if (stale.length) {
      rebuildStrips();
      renderHeads();
      FZ.want = [...new Set([...(FZ.want || []), ...stale])];
      clearTimeout(FZ.timer);
      FZ.timer = setTimeout(fzAgain, 4000);
    }
    return r;
  };
})();
async function fzAgain() {
  if (!S.B || FZ.busy || S.playing || (typeof ARP !== "undefined" && ARP.busy) || (typeof REC !== "undefined" && REC.open)) {
    FZ.timer = setTimeout(fzAgain, 4000);
    return;
  }
  const ids = (FZ.want || []).filter((id) => findT(id) && !S.frozen[id]);
  FZ.want = [];
  if (!ids.length) return;
  FZ.busy = true;
  const pid = S.pid, sig = ids.map(fzSig).join();
  try {
    await nativeFreeze(ids);
    if (S.pid !== pid) return;
    if (ids.map(fzSig).join() !== sig) { for (const id of ids) delete S.frozen[id]; rebuildStrips(); }
  } catch (e) {
    console.warn(e);
  } finally {
    FZ.busy = false;
  }
}
const PV = { list: [], at: 0, sec: null, ids: [], ranges: [], loop: null, busy: false };
const PV_SETS = [["all", "Інший варіант", null], ["lead", "Інша мелодія", ["lead", "counter"]], ["drums", "Інші ударні", ["drums", "perc"]], ["bass", "Інший бас", ["bass"]], ["back", "Інший акомпанемент", ["chords", "pad", "arp"]]];
function pvSource(beat) {
  const P = period(), g = (S.mix.gens || []).find((x) => x.arr);
  const m = g && mt(g.id), c = m && m.clips.find((x) => beat >= x.start - 1e-3 && beat < x.start + x.dur / P - 1e-3);
  return c ? (c.src + (beat - c.start) * P) / P : beat - S.B.timing.pad / P;
}
function pvMeta(i) {
  const s = secList()[i];
  if (!s) return null;
  const at = pvSource((s.start + Math.min(s.end, s.start + 1)) / 2), ppq = S.mix.arr.meta.ppq * 4 / (S.mix.arr.meta.meter.denominator || 4);
  return arrSections().find((x) => at >= x.start_tick / ppq - 1e-3 && at < x.end_tick / ppq - 1e-3) || null;
}
function pvKind(s) {
  return s.arr_kind || s.kind;
}
function pvSame(i) {
  const s = secList()[i];
  return secList().map((x, k) => [x, k]).filter(([x]) => pvKind(x) === pvKind(s)).map(([, k]) => k);
}
function pvInRanges(n) {
  const pad = S.B.timing.pad / S.B.timing.period;
  return PV.ranges.some(([a, b]) => n[0] >= a + pad - 1e-6 && n[0] < b + pad - 1e-6);
}
function pvTake() {
  return PV.ids.map((id) => [id, (S.mix.gens.find((g) => g.id === id) || { notes: [] }).notes.filter(pvInRanges).map((n) => n.slice())]);
}
function pvPut(v) {
  for (const [id, notes] of v) {
    const g = S.mix.gens.find((x) => x.id === id);
    if (!g) continue;
    g.notes = g.notes.filter((n) => !pvInRanges(n)).concat(notes.map((n) => n.slice())).sort((a, b) => a[0] - b[0] || a[2] - b[2]);
    if (mt(id)) mt(id).notes = null;
    g.rev = (g.rev || 0) + 1;
  }
  _tracksKey = "";
}
async function pvMake(idx, roles, opts = {}) {
  if (PV.busy) return false;
  if (!S.mix || !S.mix.arr) { toast(tr("Частини можна замінювати в проєктах, які склала програма."), true); return false; }
  const metas = [...new Map(idx.map((i) => pvMeta(i)).filter(Boolean).map((x) => [x.id, x])).values()];
  if (!metas.length) { toast(tr("Не вдалося знайти цю частину в аранжуванні."), true); return false; }
  const gens = (S.mix.gens || []).filter((g) => g.arr && !g.arr.locked && (!roles || roles.includes(g.arr.role)) && (roles || g.arr.role !== "fx"));
  gens.forEach(arrFold);
  if (!gens.length) { toast(tr("Немає партій, які можна замінити: усі заблоковано або їх немає в проєкті."), true); return false; }
  const same = PV.sec && PV.sec.key === metas.map((x) => x.id).join() + "|" + gens.map((g) => g.id).join() && PV.pid === S.pid;
  if (!same) {
    PV.pid = S.pid;
    PV.ids = gens.map((g) => g.id);
    PV.sec = { key: metas.map((x) => x.id).join() + "|" + PV.ids.join(), idx: idx.slice() };
    const ppq = S.mix.arr.meta.ppq * 4 / (S.mix.arr.meta.meter.denominator || 4);
    PV.ranges = metas.map((x) => [x.start_tick / ppq, x.end_tick / ppq]);
    PV.list = [pvTake()];
    PV.at = 0;
  }
  PV.busy = true;
  if (!opts.quiet) pvBar(true);
  try {
    const pad = S.B.timing.pad / S.B.timing.period, dg = (S.mix.gens || []).find((g) => g.arr && g.arr.role === "drums");
    const role = (id) => (S.mix.gens.find((g) => g.id === id) || { arr: {} }).arr.role;
    const avoid = PV.list.slice(-6).map((v) => v.map(([id, ns]) => [role(id), ns.map((n) => [+(n[0] - pad).toFixed(4), n[2]])]));
    await flushMix();
    const r = await api.post(`/api/project/${S.pid}/arrange/regen`, { roles: [...new Set(gens.map((g) => g.arr.role))], sections: metas.map((x) => x.id), seed: Math.floor(Math.random() * 2e9) + 1, tries: opts.complexity != null ? 1 : 8, avoid,
      complexity: opts.complexity ?? null, kicks: dg ? dg.notes.filter((n) => n[2] === 35 || n[2] === 36).map((n) => n[0] - pad) : null });
    if (r.error) throw new Error(r.error);
    if (!opts.noUndo) pushUndo(tr("інший варіант частини"));
    const by = new Map(r.parts.map((p) => [p.role, p.notes]));
    PV.list.push(PV.ids.map((id) => [id, (by.get(role(id)) || []).map((n) => [+(n[0] + pad).toFixed(5), n[1], n[2], n[3]]).filter(pvInRanges)]));
    PV.at = PV.list.length - 1;
    pvPut(PV.list[PV.at]);
    if (!opts.quiet) { afterEdit(true); pvListen(); }
    return true;
  } catch (e) {
    toast(e.message, true);
    return false;
  } finally {
    PV.busy = false;
    if (!opts.quiet) pvBar();
  }
}
function pvListen() {
  const s = secList()[PV.sec.idx[0]];
  if (!s) return;
  if (S.playing) stopPlay();
  seek(s.start);
  play();
}
function pvGo(d) {
  if (PV.busy || PV.list.length < 2) return;
  const at = S.playBeat, was = S.playing;
  pushUndo(tr("інший варіант частини"));
  PV.at = (PV.at + d + PV.list.length) % PV.list.length;
  pvPut(PV.list[PV.at]);
  if (was) stopPlay();
  afterEdit(true);
  pvBar();
  if (was) { seek(at); play(); } else pvListen();
}
function pvClose() {
  const el = $("#pv-bar");
  if (el) el.remove();
  PV.sec = null;
  PV.list = [];
}
function pvBar(wait) {
  if (!PV.sec) return;
  let el = $("#pv-bar");
  const pc = $("#pc-bar");
  if (pc) pc.remove();
  if (!el) {
    el = document.createElement("div");
    el.id = "pv-bar";
    el.className = "pc-bar";
    document.body.appendChild(el);
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-pv]");
      if (!b) return;
      const k = b.dataset.pv;
      if (k === "prev") pvGo(-1);
      if (k === "next") pvGo(1);
      if (k === "play") { if (S.playing) stopPlay(); else pvListen(); }
      if (k === "more") pvMake(PV.sec.idx, PV.roles);
      if (k === "ok") pvClose();
    });
  }
  const names = PV.sec.idx.map((i) => secList()[i]).filter(Boolean), n = names.length > 1 ? `${tr(names[0].name_ua.replace(/ \d+$/, ""))} ×${names.length}` : names[0] ? tr(names[0].name_ua) : "";
  el.innerHTML = wait ? `<b>${escapeHtml(n)}</b><span class="fx-spin"></span><span class="small">${escapeHtml(tr("Складаю й вибираю кращий варіант…"))}</span>`
    : `<b>${escapeHtml(n)}</b><button class="btn sm ghost" data-pv="prev" aria-label="${escapeHtml(tr("Попередній варіант"))}">◀</button><span class="small">${escapeHtml(PV.at === 0 ? tr("як було") : `${tr("варіант")} ${PV.at}`)} · ${PV.at + 1}/${PV.list.length}</span><button class="btn sm ghost" data-pv="next" aria-label="${escapeHtml(tr("Наступний варіант"))}">▶</button>
      <button class="btn sm ghost" data-pv="play">${escapeHtml(tr("Слухати"))}</button><button class="btn sm ghost" data-pv="more">${escapeHtml(tr("Ще варіант"))}</button><button class="btn sm primary" data-pv="ok">${escapeHtml(tr("Залишити цей"))}</button>`;
}
function pvMenu(e, i) {
  const s = secList()[i];
  if (!s) return;
  const same = pvSame(i), nm = tr(s.name_ua), items = [];
  const run = (idx, roles) => () => { PV.roles = roles; pvMake(idx, roles); };
  if (S.mix && S.mix.arr) {
    items.push([`${tr("Інший варіант")}: ${nm}`, run([i], null)]);
    if (same.length > 1) items.push([`${tr("Інший варіант усіх таких частин")} (${same.length})`, run(same, null)]);
    items.push(null);
    for (const [, l, roles] of PV_SETS.slice(1)) if ((S.mix.gens || []).some((g) => g.arr && roles.includes(g.arr.role))) items.push([tr(l), run([i], roles)]);
    items.push(null);
  }
  items.push([tr("Слухати цю частину"), () => { if (S.playing) stopPlay(); seek(s.start); play(); }]);
  items.push([tr("Змінити словами…"), () => wbFocus(i)]);
  menu(e, items);
}
(function sectionButton() {
  const top = $(".tl-top");
  if (!top) return;
  const b = document.createElement("button");
  b.id = "sec-more";
  b.className = "sec-more";
  b.hidden = true;
  b.innerHTML = `↻ <span>${escapeHtml(tr("Змінити"))}</span>`;
  b.dataset.hint = "Інший варіант цієї частини, інша мелодія, ударні, бас або правка словами. Решта пісні не зміниться";
  top.appendChild(b);
  let idx = -1;
  const place = (e) => {
    if (e.target.closest && e.target.closest("#sec-more")) return;
    const h = topHit(e);
    if (!h || h.kind !== "sec" || !S.mix || S.view !== "project") { b.hidden = true; return; }
    const s = secList()[h.i], w = top.clientWidth, a = Math.max(0, (s.start - scrollBeat()) * S.ppb), z = Math.min(w, (s.end - scrollBeat()) * S.ppb);
    idx = h.i;
    b.hidden = z - a < 34;
    b.classList.toggle("tiny", z - a < 190);
    b.style.left = Math.round(z - (z - a < 190 ? 30 : 96)) + "px";
  };
  top.addEventListener("mousemove", place);
  top.addEventListener("mouseleave", (e) => { if (e.relatedTarget !== b) b.hidden = true; });
  b.addEventListener("mousedown", (e) => e.stopPropagation());
  b.addEventListener("click", (e) => { e.stopPropagation(); b.hidden = true; pvMenu(e, idx); });
})();
const WB = { scope: null, hist: [], hi: 0, busy: false, last: null };
const WB_IDEAS = ["зроби бас гучнішим", "інша мелодія в приспіві", "додай напруги перед приспівом", "заміни мелодію на скрипку", "у куплеті прибери ударні", "трохи швидше", "приспів потужніший", "менше реверу", "додай флейту", "плавне закінчення"];
function wbCtx() {
  return {
    tracks: tracksAll().map((t) => { const m = mt(t.id) || {}, i = m.inst || {}; return { id: t.id, role: (S.mix.gens || []).filter((g) => g.id === t.id && g.arr).map((g) => g.arr.role)[0] || (t.is_drums ? "drums" : t.role === "poly" ? "chords" : t.role) || "", kind: t.kind || "", name: t.name, inst: i.name || i.preset || i.kit || "" }; }),
    sections: secList().map((s, i) => ({ i, kind: pvKind(s), name: s.name_ua })),
  };
}
function wbRanges(sec) {
  return sec && sec.length ? sec.map((i) => secList()[i]).filter(Boolean).map((s) => [s.start, s.end]) : null;
}
function wbNotes(t) {
  const g = (S.mix.gens || []).find((x) => x.id === t.id);
  if (!g) return editableNotes(t);
  arrFold(g);
  return g.notes;
}
function wbEq(m) {
  m.fx = m.fx || [];
  let f = m.fx.find((x) => x.type === "eq" && x.words);
  if (!f) {
    f = Plugins.newFx("eq", null);
    f.words = true;
    f.params.bands = [{ type: "lowshelf", f: 110, g: 0, q: 0.7, on: true }, { type: "highshelf", f: 4500, g: 0, q: 0.7, on: true }];
    const lim = m.fx.findIndex((x) => x.type === "limiter");
    if (lim >= 0) m.fx.splice(lim, 0, f); else m.fx.push(f);
  }
  return f.params.bands;
}
const wbClamp = (v, a, b) => Math.max(a, Math.min(b, v));
function wbRound(v) {
  return `${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(1).replace(".0", "").replace(".", ",")}`;
}
async function wbLoud(id) {
  const secs = secList(), hot = secs.slice().sort((a, b) => (b.energy || 0) - (a.energy || 0))[0], from = hot ? hot.start : 0, to = hot ? Math.min(hot.end, hot.start + 8 * S.B.timing.bpb) : 32;
  return lufsOf(await renderMixQuick([], from, to, (t) => t.id === id));
}
async function wbVoice(voice, role) {
  const meta = S.mix.arr && S.mix.arr.meta || {};
  return sgJob(`/api/project/${S.pid}/arrange/voice`, { voice, role, genre: meta.genre || "", seed: meta.seed || 1 }, (f, j) => wbSay(j && j.stage || "Готую інструмент…"));
}
async function wbTempo(bpm) {
  if (tracksAll().some((t) => t.has_audio)) { openTempoKey(); throw new Error(tr("У проєкті є записаний звук, тому темп змінюється в цьому вікні.")); }
  bpm = wbClamp(Math.round(bpm * 100) / 100, 40, 260);
  (S.mix.gens || []).forEach(arrFold);
  const oP = S.B.timing.period, oPad = S.B.timing.pad, snap = JSON.stringify(S.mix);
  clearTimeout(rebuildTimer);
  pendingPatch = { bpm };
  await doRebuild();
  const nP = S.B.timing.period, nPad = S.B.timing.pad, dp = nPad / nP - oPad / oP;
  S.mix = JSON.parse(snap);
  const mv = (x) => +(x + dp).toFixed(5);
  for (const id in S.mix.tracks) for (const c of S.mix.tracks[id].clips || []) {
    c.src = (c.src + oPad) / oP * nP - nPad;
    c.dur = c.dur / oP * nP;
    c.start = mv(c.start);
  }
  for (const g of S.mix.gens || []) for (const n of g.notes) n[0] = mv(n[0]);
  for (const arr of [S.mix.sections, S.mix.chords]) if (arr) for (const x of arr) { x.start = mv(x.start); x.end = mv(x.end); }
  for (const id in S.mix.tracks) for (const pts of Object.values(S.mix.tracks[id].auto || {})) if (Array.isArray(pts)) for (const p of pts) p[0] = mv(p[0]);
  if (S.mix.arr && S.mix.arr.meta) S.mix.arr.meta.bpm = +(S.mix.arr.meta.bpm * oP / nP).toFixed(4);
  S.mix.timingKey = timingKey();
  S.frozen = {};
  _tracksKey = "";
}
function wbKey(semis) {
  if (tracksAll().some((t) => t.has_audio)) { openTempoKey(); throw new Error(tr("У проєкті є записаний звук, тому тональність змінюється в цьому вікні.")); }
  (S.mix.gens || []).forEach(arrFold);
  for (const g of S.mix.gens || []) if (!g.is_drums && !g.trfx && !(g.arr && ["fx", "drums", "perc"].includes(g.arr.role))) { g.notes.forEach((n) => { n[2] = wbClamp(n[2] + semis, 0, 127); }); g.rev = (g.rev || 0) + 1; }
  ownArrangement();
  for (const c of S.mix.chords) if (c.label !== "N" && c.root != null) { const o = c.root; c.root = (c.root + semis + 1200) % 12; c.label = String(c.label).startsWith(NOTE_NAMES[o]) ? NOTE_NAMES[c.root] + String(c.label).slice(NOTE_NAMES[o].length) : chordName(c.root, c.kind || ""); }
  const meta = S.mix.arr && S.mix.arr.meta;
  if (meta) {
    meta.key.tonic = (meta.key.tonic + semis + 1200) % 12;
    for (const c of meta.chords || []) { c.root = (c.root + semis + 1200) % 12; if (c.bass != null) c.bass = (c.bass + semis + 1200) % 12; }
  }
  _tracksKey = "";
  rebuild({ key_override: { tonic: (S.B.key.tonic + semis + 1200) % 12, mode: S.B.key.mode } }, true);
}
const WB_NAMES = { kick: [35, 36], snare: [38], hats: [42], cymbals: [49] };
async function wbDo(op) {
  const list = op.ids.map(findT).filter(Boolean), R = wbRanges(op.sec), where = op.sec && op.sec.length ? ` · ${op.sec.length > 2 ? tr(secList()[op.sec[0]].name_ua.replace(/ \d+$/, "")) + " ×" + op.sec.length : op.sec.map((i) => tr(secList()[i].name_ua)).join(", ")}` : "";
  const names = list.map((t) => tr(t.name)).join(", "), inR = (b) => !R || R.some(([a, z]) => b >= a - 1e-3 && b < z - 1e-3);
  if (op.pads && op.pads.length && ["vol", "off"].includes(op.op)) {
    const nm = { 36: "бочка", 38: "малий барабан", 42: "хети", 49: "тарілки" }, what = Object.entries(nm).filter(([p]) => op.pads.includes(+p)).map(([, l]) => tr(l)).join(", ");
    const pads = new Set(op.pads), k = Math.pow(10, (op.db || 0) / 24);
    let n = 0;
    for (const t of tracksAll().filter((x) => x.is_drums)) {
      const ns = wbNotes(t);
      if (op.op === "off") { const keep = ns.filter((x) => !(pads.has(x[2]) && inR(x[0]))); n += ns.length - keep.length; ns.splice(0, ns.length, ...keep); }
      else for (const x of ns) if (pads.has(x[2]) && inR(x[0])) { x[3] = Math.round(wbClamp(x[3] * k, 1, 127)); n++; }
      const g = (S.mix.gens || []).find((x) => x.id === t.id);
      if (g) g.rev = (g.rev || 0) + 1;
    }
    _tracksKey = "";
    if (!n) throw new Error(tr("Таких ударів у пісні немає."));
    return `${what}: ${op.op === "off" ? tr("прибрано") : wbRound(op.db) + " " + tr("дБ")}${where}`;
  }
  if (op.op === "vol" || op.op === "power") {
    const tg = list.length ? list : op.op === "power" ? tracksAll().filter((t) => !mt(t.id).mute) : [];
    if (!tg.length && !R) { S.mix.master.vol = +wbClamp((S.mix.master.vol || 0) + op.db, -30, 6).toFixed(1); return `${tr("Уся пісня")}: ${wbRound(op.db)} ${tr("дБ")}`; }
    for (const t of tg.length ? tg : tracksAll()) {
      const m = mt(t.id);
      if (R) docBoost(m, R, op.db); else m.vol = +wbClamp((m.vol || 0) + op.db, -40, 10).toFixed(1);
    }
    return `${names || tr("Усі партії")}: ${wbRound(op.db)} ${tr("дБ")}${where}`;
  }
  if (op.op === "off") {
    if (!R) { for (const t of list) mt(t.id).mute = true; return `${names}: ${tr("вимкнено")}`; }
    for (const t of list) {
      if (t.has_audio) { docBoost(mt(t.id), R, -40); continue; }
      const ns = wbNotes(t);
      const keep = ns.filter((n) => !inR(n[0]));
      ns.splice(0, ns.length, ...keep);
      const g = (S.mix.gens || []).find((x) => x.id === t.id);
      if (g) g.rev = (g.rev || 0) + 1;
    }
    _tracksKey = "";
    return `${names}: ${tr("прибрано")}${where}`;
  }
  if (op.op === "on") {
    for (const t of list) { mt(t.id).mute = false; if (op.alt === "vol") mt(t.id).vol = +wbClamp((mt(t.id).vol || 0) + 2, -40, 10).toFixed(1); }
    return `${names}: ${tr(op.alt === "vol" ? "увімкнено й зроблено гучнішим" : "увімкнено")}`;
  }
  if (op.op === "solo") { for (const t of tracksAll()) mt(t.id).solo = op.ids.includes(t.id); return `${tr("Лише")}: ${names}`; }
  if (op.op === "tone" || op.op === "low") {
    const ms = list.length ? list.map((t) => mt(t.id)) : [S.mix.master], b = op.op === "low" ? 0 : 1, k = list.length ? 1 : 0.5;
    for (const m of ms) { const e = wbEq(m)[b]; e.g = +wbClamp(e.g + op.v * k, -12, 12).toFixed(1); }
    return `${names || tr("Уся пісня")}: ${tr(op.op === "low" ? (op.v > 0 ? "більше низу" : "менше низу") : op.v > 0 ? "яскравіше" : "тепліше")}`;
  }
  if (op.op === "space") {
    const bus = (S.mix.buses || []).find((x) => (x.fx || []).some((f) => f.type === "reverb"));
    if (!bus) throw new Error(tr("У проєкті немає шини з ревербератором."));
    if (!list.length) { bus.vol = +wbClamp((bus.vol || 0) + op.db, -40, 10).toFixed(1); return `${tr("Уся пісня")}: ${tr(op.db > 0 ? "більше простору" : "менше простору")}`; }
    for (const t of list) { const m = mt(t.id); m.sends = m.sends || {}; const v = m.sends[bus.id] ?? -60; m.sends[bus.id] = +wbClamp(v <= -50 ? (op.db > 0 ? -14 : -60) : v + op.db, -60, 3).toFixed(1); }
    return `${names}: ${tr(op.db > 0 ? "більше простору" : "менше простору")}`;
  }
  if (op.op === "pan") { for (const t of list) { const m = mt(t.id); m.pan = +wbClamp(op.abs ? op.v : (m.pan || 0) + op.v, -1, 1).toFixed(2); } return `${names}: ${tr(op.v < 0 ? "ліворуч" : op.v > 0 ? "праворуч" : "по центру")}`; }
  if (op.op === "shift") {
    for (const t of list.filter((x) => !x.is_drums && !x.has_audio)) { for (const n of wbNotes(t)) if (inR(n[0])) n[2] = wbClamp(n[2] + op.semis, 0, 127); const g = (S.mix.gens || []).find((x) => x.id === t.id); if (g) g.rev = (g.rev || 0) + 1; }
    _tracksKey = "";
    return `${names}: ${tr(op.semis > 0 ? "на октаву вище" : "на октаву нижче")}${where}`;
  }
  if (op.op === "tempo") {
    const old = S.B.timing.bpm, bpm = op.bpm || Math.round(old * op.rel) + (Math.round(old * op.rel) === Math.round(old) ? Math.sign(op.rel - 1) : 0);
    await wbTempo(bpm);
    WB.bpm = old;
    return `${tr("Темп")}: ${Math.round(old)} → ${Math.round(S.B.timing.bpm)} BPM`;
  }
  if (op.op === "key") {
    let d = op.semis;
    if (op.to) { const names2 = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"], to = names2.indexOf(op.to.split(" ")[0]); d = ((to - S.B.key.tonic) % 12 + 12) % 12; if (d > 6) d -= 12; }
    if (!d) return tr("Тональність уже така.");
    const was = S.B.key.tonic;
    wbKey(d);
    WB.key = was;
    return `${tr("Тональність")}: ${wbRound(d)} ${tr(Math.abs(d) === 1 ? "півтон" : Math.abs(d) < 5 ? "півтони" : "півтонів")}`;
  }
  if (op.op === "inst") {
    const r = await wbVoice(op.voice, (S.mix.gens || []).filter((g) => g.id === list[0].id && g.arr).map((g) => g.arr.role)[0] || "lead");
    for (const t of list) {
      const m = mt(t.id), a = await wbLoud(t.id).catch(() => -70);
      m.inst = JSON.parse(JSON.stringify(r.inst));
      const g = (S.mix.gens || []).find((x) => x.id === t.id);
      if (g) g.program = r.program || 0;
      if (m.inst.type === "synth" && !m.inst.params) m.inst.params = Plugins.clone(Plugins.presetByName(m.inst.preset));
      if (S.frozen) delete S.frozen[t.id];
      _tracksKey = "";
      await loadInstrumentBuffers();
      const b = await wbLoud(t.id).catch(() => -70);
      if (a > -60 && b > -60) m.vol = +wbClamp((m.vol || 0) + wbClamp(a - b, -12, 12), -40, 10).toFixed(1);
    }
    return `${names}: ${tr(r.name)}`;
  }
  if (op.op === "add") {
    const meta = S.mix.arr && S.mix.arr.meta || {}, out = [], has = new Set((S.mix.gens || []).filter((g) => g.arr).map((g) => g.arr.role));
    const jobs = (op.voices || []).map((v) => [["strings", "choir", "organ"].includes(v) ? "pad" : !has.has("lead") ? "lead" : "counter", v]).concat((op.roles || []).filter((r) => r !== "vocals").map((r) => [r, null]));
    if (!jobs.length) throw new Error(tr("Вокал додається в «Інструменти» → «Запис вокалу…» або «Додати вокал аудіодоріжкою…»."));
    for (const [role, voice] of jobs) {
      wbSay("Складаю нову партію…");
      const v = voice ? await wbVoice(voice, role) : null;
      const r = await api.post(`/api/project/${S.pid}/arrange/add`, { roles: voice && role === "counter" ? [role, "pad"] : [role], preset: meta.genre || "", seed: Math.floor(Math.random() * 2e9) + 1 });
      if (r.error) throw new Error(r.error);
      let p = r.parts.find((x) => x.role === role);
      if (voice && role === "counter" && (!p || p.notes.filter((n) => inR(n[0])).length < 4 * Math.max(2, secList().length))) {
        const pad = r.parts.find((x) => x.role === "pad");
        if (pad) {
          const top = new Map();
          for (const n of pad.notes) { const k = Math.round(n[0] * 8); if (!top.has(k) || top.get(k)[2] < n[2]) top.set(k, n); }
          p = { ...(p || pad), role: "counter", notes: [...top.values()].map((n) => [n[0], n[1], n[2] + (n[2] < 67 ? 12 : 0), Math.min(110, n[3] + 8)]) };
        }
      }
      if (!p) throw new Error(tr("Для цієї пісні така партія вийшла порожньою. Спробуйте інший інструмент."));
      const id = uid("gen"), P = period(), inst = v ? v.inst : p.inst;
      const notes = p.notes.filter((n) => inR(n[0]));
      S.mix.gens = S.mix.gens || [];
      S.mix.gens.push({ id, name: v ? v.name.split(" — ").pop() : tr(p.name), color: p.color, role: p.role, is_drums: p.is_drums, program: v ? v.program : p.program, notes, spec: { type: "arr", role } });
      S.mix.tracks[id] = { vol: p.vol, pan: p.pan, mute: false, solo: false, mode: "midi", fx: p.fx, inst: JSON.parse(JSON.stringify(inst)), source: null, notes: null, clips: [{ id: uid("c"), start: 0, src: -S.B.timing.pad, dur: (arrEnd() + 16) * P, gain: 0, fi: 5e-3, fo: 5e-3, mute: false }] };
      arrHydrate(S.mix);
      const m = S.mix.tracks[id];
      if (m.inst.type === "synth" && !m.inst.params) m.inst.params = Plugins.clone(Plugins.presetByName(m.inst.preset));
      _tracksKey = "";
      await loadInstrumentBuffers();
      const lead = (S.mix.gens || []).find((g) => g.arr && g.arr.role === "lead" && !mt(g.id).mute), a = lead ? await wbLoud(lead.id).catch(() => -70) : -70, b = await wbLoud(id).catch(() => -70);
      const aim = role === "drums" ? 3 : role === "bass" ? 1 : role === "lead" ? 0 : -5;
      if (a > -60 && b > -60) m.vol = +wbClamp(m.vol + a + aim - b, -40, 10).toFixed(1);
      out.push(v ? tr(v.name) : tr(p.name));
    }
    return `${tr("Додано")}: ${out.join(", ")}${where}`;
  }
  if (op.op === "regen" || op.op === "dense") {
    const plays = (s) => (list.length ? list : tracksAll()).some((t) => trackNotes(t).some((n) => n[0] >= s.start - 1e-3 && n[0] < s.end - 1e-3)), idx = op.sec && op.sec.length ? op.sec : secList().map((s, i) => [s, i]).filter(([s]) => plays(s)).map(([, i]) => i), roles = list.length ? [...new Set(list.map((t) => (S.mix.gens || []).filter((g) => g.id === t.id && g.arr).map((g) => g.arr.role)[0]).filter(Boolean))] : null;
    if (list.length && !roles.length) throw new Error(tr("Цю доріжку складено не програмою, тому переписати її не можна."));
    pvClose();
    PV.roles = roles;
    const ok = await pvMake(idx, roles, { quiet: true, noUndo: true, complexity: op.op === "dense" ? op.v : undefined });
    if (!ok) throw new Error("");
    WB.bar = op.op === "regen" && op.sec && op.sec.length;
    return `${names || tr("Усі партії")}: ${tr(op.op === "regen" ? "новий варіант" : op.v < 0.5 ? "простіше" : "насиченіше")}${where}`;
  }
  if (op.op === "tension") {
    const bpb = S.B.timing.bpb, all = secList(), idx = (op.sec && op.sec.length ? op.sec : all.map((s, i) => [s, i]).filter(([s]) => ["chorus", "drop", "hook"].includes(pvKind(s))).map(([, i]) => i)).filter((i) => i > 0);
    if (!idx.length) throw new Error(tr("Немає частини, перед якою додати напругу."));
    const g = trTrack();
    arrFold(g);
    for (const i of idx) {
      const at = all[i].start, len = Math.min(all[i - 1].end - all[i - 1].start, (op.amount > 1 ? 4 : 2) * bpb), a = at - len;
      g.notes = g.notes.filter((n) => n[0] < a - 1e-3 || n[0] >= at + 0.5);
      g.notes.push([a, len, 37, 104], [at - bpb, bpb, 39, 100], [at - bpb, bpb, 42, 86], [at, 2, 36, 100]);
      for (const t of tracksAll()) {
        const m = mt(t.id), role = (S.mix.gens || []).filter((x) => x.id === t.id && x.arr).map((x) => x.arr.role)[0];
        if (role === "bass" || role === "drums") { const ns = wbNotes(t), keep = ns.filter((n) => !(n[0] >= at - bpb / 4 - 1e-3 && n[0] < at - 1e-3)); ns.splice(0, ns.length, ...keep); const q = S.mix.gens.find((x) => x.id === t.id); if (q) q.rev = (q.rev || 0) + 1; }
        if (role === "chords" || role === "pad" || role === "arp") docBoost(m, [[a, a + len / 2]], -2.5);
      }
    }
    g.notes.sort((x, y) => x[0] - y[0]);
    g.rev = (g.rev || 0) + 1;
    _tracksKey = "";
    WB.at = Math.max(0, all[idx[0]].start - 3 * bpb);
    return `${tr("Напруга перед")}: ${idx.length > 2 ? tr(all[idx[0]].name_ua.replace(/ \d+$/, "")) + " ×" + idx.length : idx.map((i) => tr(all[i].name_ua)).join(", ")}`;
  }
  if (op.op === "fade") {
    const secs = secList(), end = secs.length ? secs[secs.length - 1].end : arrEnd(), a = end - 6 * S.B.timing.bpb;
    for (const t of tracksAll()) { const m = mt(t.id); m.auto = m.auto || {}; const pts = (m.auto.vol || []).map((p) => [p[0], p[1]]), v = docVal(pts, a); m.auto.vol = pts.filter((p) => p[0] < a).concat([[a, v], [(a + end) / 2, v - 8], [end - 0.1, -40]]); }
    WB.at = Math.max(0, a - 2 * S.B.timing.bpb);
    return tr("Плавне закінчення додано");
  }
  throw new Error("");
}
function wbSay(text, bad) {
  const el = $("#wb-out");
  if (!el) return;
  el.textContent = text ? tr(text) : "";
  el.classList.toggle("warn", !!bad);
}
function wbFocus(i) {
  WB.scope = i != null ? [i] : null;
  UIP.words = true;
  wbRender();
  const q = $("#wb-q");
  if (q) q.focus();
}
async function wbRun(text) {
  text = String(text || "").trim();
  if (!text || WB.busy || !S.B || !S.mix) return;
  WB.busy = true;
  WB.hist = [text, ...WB.hist.filter((x) => x !== text)].slice(0, 30);
  WB.hi = -1;
  const q = $("#wb-q"), was = S.playing, at0 = S.playBeat;
  if (q) q.disabled = true;
  wbSay("Роблю…");
  try {
    const r = await api.post(`/api/project/${S.pid}/arrange/command`, { text, scope: WB.scope, ...wbCtx() });
    if (r.error) throw new Error(r.error);
    if (!r.ops.length) { wbSay(tr("Не зрозумів. Спробуйте простіше, наприклад") + `: «${tr(WB_IDEAS[Math.floor(Math.random() * WB_IDEAS.length)])}»`, true); return; }
    const done = [], bad = [];
    let changed = false;
    WB.at = null;
    WB.bar = false;
    for (const op of r.ops) {
      if (op.op === "undo") { await undo(); done.push(tr("Скасовано")); continue; }
      if (op.op === "stop") { stopPlay(); done.push(tr("Зупинено")); continue; }
      if (op.op === "play" || op.op === "loop") {
        const s = op.sec && op.sec.length ? secList()[op.sec[0]] : null;
        if (op.op === "loop" && s) S.loop = { on: true, a: s.start, b: s.end };
        WB.at = s ? s.start : 0;
        WB.force = true;
        done.push(`${tr("Граю")}: ${s ? tr(s.name_ua) : tr("з початку")}`);
        continue;
      }
      if (!changed) { pvClose(); stopPlay(); pushUndo(text.slice(0, 40)); changed = true; WB.mark = S.undo[S.undo.length - 1]; }
      const snap = JSON.stringify(S.mix);
      WB.bpm = WB.key = null;
      try {
        done.push(await wbDo(op));
        if (WB.bpm != null) WB.mark.bpm = WB.mark.bpm ?? WB.bpm;
        if (WB.key != null) WB.mark.key = WB.mark.key ?? WB.key;
        if (WB.at == null && op.sec && op.sec.length && op.op !== "tension") WB.at = secList()[op.sec[0]].start;
      } catch (e) {
        S.mix = JSON.parse(snap);
        _tracksKey = "";
        if (e.message) bad.push(e.message);
      }
    }
    if (changed && !done.length) { S.undo.pop(); }
    if (changed) {
      afterEdit(true);
      await loadInstrumentBuffers();
      if (typeof flushMix === "function") await flushMix().catch(() => {});
    }
    for (const x of r.unknown) bad.push(`${tr("не зрозумів")}: «${x}»`);
    wbSay([done.join(" · "), bad.join(" · ")].filter(Boolean).join(" — "), !done.length);
    const un = $("#wb-undo");
    if (un) un.hidden = !(changed && done.length);
    if (done.length && q) q.value = "";
    if (WB.force || (done.length && changed && (was || WB.at != null))) { if (S.playing) stopPlay(); seek(WB.at ?? at0); play(); }
    if (WB.bar) pvBar();
  } catch (e) {
    wbSay(e.message, true);
  } finally {
    WB.busy = false;
    WB.force = false;
    if (q) { q.disabled = false; q.focus(); }
  }
}
(function tempoUndo() {
  const put = async (from, to, base) => {
    const u = S[from][S[from].length - 1];
    if (!u || (u.bpm == null && u.key == null)) return base();
    const now = { bpm: S.B.timing.bpm, key: S.B.key.tonic };
    base();
    const mix = u.state, patch = {};
    if (u.bpm != null) patch.bpm = u.bpm;
    if (u.key != null) patch.key_override = { tonic: u.key, mode: S.B.key.mode };
    const o = S[to][S[to].length - 1];
    if (o) { if (u.bpm != null) o.bpm = now.bpm; if (u.key != null) o.key = now.key; }
    clearTimeout(rebuildTimer);
    pendingPatch = patch;
    await doRebuild();
    S.mix = JSON.parse(mix);
    S.mix.timingKey = timingKey();
    S.frozen = {};
    _tracksKey = "";
    afterEdit(true);
  };
  const u = undo, r = redo;
  undo = function () { pvClose(); return put("undo", "redo", u); };
  redo = function () { pvClose(); return put("redo", "undo", r); };
})();
function wbRender() {
  const proj = $("#view-project");
  let el = $("#word-bar");
  if (!proj || !S.B || UIP.words === false) { if (el) el.hidden = true; return; }
  if (!el) {
    el = document.createElement("div");
    el.id = "word-bar";
    el.className = "word-bar";
    el.innerHTML = `<form><span class="wb-scope" id="wb-scope" hidden></span><input id="wb-q" type="text" autocomplete="off" spellcheck="false" maxlength="300" aria-label="${escapeHtml(tr("Що змінити в пісні"))}"><button class="btn sm primary" type="submit">${escapeHtml(tr("Змінити"))}</button></form>
      <span class="wb-out small" id="wb-out" role="status" aria-live="polite"></span><button class="btn sm ghost" id="wb-undo" hidden>${escapeHtml(tr("Скасувати"))}</button><button class="btn sm ghost" id="wb-ideas" data-hint="${escapeHtml(tr("Приклади того, що можна написати"))}">${escapeHtml(tr("Приклади"))}</button>`;
    ($("#flow-bar") && !$("#flow-bar").hidden ? $("#flow-bar") : proj.querySelector(".ed-top")).after(el);
    const q = $("#wb-q", el);
    q.placeholder = `${tr("Що змінити? Наприклад")}: ${tr(WB_IDEAS[Math.floor(Math.random() * WB_IDEAS.length)])}`;
    $("form", el).onsubmit = (e) => { e.preventDefault(); wbRun(q.value); };
    q.onkeydown = (e) => {
      e.stopPropagation();
      if (e.key === "ArrowUp" && WB.hist.length) { WB.hi = Math.min(WB.hist.length - 1, WB.hi + 1); q.value = WB.hist[WB.hi]; e.preventDefault(); }
      if (e.key === "ArrowDown" && WB.hi >= 0) { WB.hi--; q.value = WB.hi >= 0 ? WB.hist[WB.hi] : ""; e.preventDefault(); }
      if (e.key === "Escape") { WB.scope = null; wbRender(); q.blur(); }
    };
    $("#wb-undo", el).onclick = async () => { await undo(); $("#wb-undo").hidden = true; wbSay("Скасовано"); };
    $("#wb-ideas", el).onclick = (e) => menu(e, WB_IDEAS.map((x) => [tr(x), () => wbRun(tr(x))]).concat([null, [tr("Сховати цей рядок"), () => { UIP.words = false; saveUI(); wbRender(); toast(tr("Рядок правок сховано. Повернути: «Вигляд» → «Правки словами».")); }]]));
    $("#wb-scope", el).onclick = () => { WB.scope = null; wbRender(); };
  }
  el.hidden = false;
  const sc = $("#wb-scope", el), s = WB.scope && secList()[WB.scope[0]];
  sc.hidden = !s;
  if (s) sc.textContent = `${tr(s.name_ua)} ×`;
}
(function wordsInit() {
  const open = openProject;
  openProject = async function () {
    pvClose();
    WB.scope = null;
    FZ.want = [];
    const r = await open.apply(this, arguments);
    wbSay("");
    const un = $("#wb-undo");
    if (un) un.hidden = true;
    wbRender();
    setTimeout(() => { layout(); draw(); }, 0);
    return r;
  };
  const view = MENUS["Вигляд"];
  MENUS["Вигляд"] = () => view().concat([[(UIP.words !== false ? "✓ " : "") + tr("Правки словами"), () => { UIP.words = UIP.words === false; saveUI(); wbRender(); layout(); draw(); }]]);
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Змінити словами…", needProject(() => wbFocus())]]);
})();
