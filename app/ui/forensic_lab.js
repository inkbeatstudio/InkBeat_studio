"use strict";
const FXA = { ctx: null, cache: new Map(), playing: false, startCtx: 0, startPos: 0, pos: 0, lane: "b", loop: null, nodes: [], lanes: {}, preview: null, match: { a: 1, b: 1, d: 1 }, matchInfo: "", raf: 0, gen: 0, abx: null, blind: null };
function fxaLab() {
  const P = fxP();
  P.lab = Object.assign({ a: "0", b: "auto", scope: "track", chan: "st", band: false, lo: 200, hi: 4000, match: true, vol: 0.9, follow: true }, P.lab || {});
  return P.lab;
}
function fxaCtx() {
  if (!FXA.ctx) {
    const low = FX.s && FX.s.settings && FX.s.settings.low_memory;
    FXA.ctx = new (window.AudioContext || window.webkitAudioContext)(low ? { sampleRate: 22050 } : {});
  }
  if (FXA.ctx.state === "suspended") FXA.ctx.resume();
  return FXA.ctx;
}
function fxaVerOf(t, v) {
  if (v === "auto") return t.pending ? "cand" : String(t.cur);
  if (v === "cur") return String(t.cur);
  if (v === "cand") return t.pending ? "cand" : String(t.cur);
  return t.versions.some((x) => String(x.v) === String(v)) ? String(v) : "0";
}
function fxaUrl(t, lane) {
  const L = fxaLab();
  if (FXA.preview && FXA.preview.tid === t.id) return fxS(`/preview/${FXA.preview.id}/${lane}`);
  const va = fxaVerOf(t, L.a), vb = fxaVerOf(t, L.b);
  const tag = t.pending ? Math.round(t.pending.t) : 0;
  if (lane === "a") return fxS(`/t/${t.id}/audio?v=${va}&k=${tag}`);
  if (lane === "b") return fxS(`/t/${t.id}/audio?v=${vb}&k=${tag}`);
  return fxS(`/t/${t.id}/diff?a=${va}&b=${vb}&k=${tag}`);
}
async function fxaBuf(url) {
  if (FXA.cache.has(url)) {
    const p = FXA.cache.get(url);
    FXA.cache.delete(url);
    FXA.cache.set(url, p);
    return p;
  }
  const p = (async () => {
    const r = await fetch(url);
    if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || "Не вдалося завантажити звук."); }
    const ab = await r.arrayBuffer();
    return await fxaCtx().decodeAudioData(ab);
  })();
  FXA.cache.set(url, p);
  p.catch(() => FXA.cache.delete(url));
  const max = FX.s && FX.s.settings && FX.s.settings.low_memory ? 4 : 10;
  while (FXA.cache.size > max) FXA.cache.delete(FXA.cache.keys().next().value);
  return p;
}
function fxaTracks() {
  const L = fxaLab();
  if (FXA.preview) return [fxTrack(FXA.preview.tid)].filter(Boolean);
  if (L.scope === "track") return [fxTrack()].filter(Boolean);
  const ts = FX.s.tracks;
  const solo = ts.some((t) => t.solo);
  const act = ts.filter((t) => !t.mute && (!solo || t.solo));
  const stems = act.filter((t) => t.kind !== "mix");
  return stems.length ? stems : act;
}
function fxaDur() {
  if (FXA.preview) return FXA.preview.t1;
  const ts = fxaTracks();
  return ts.reduce((m, t) => Math.max(m, t.duration + (FXA.preview ? 0 : (t.offset || 0))), 0);
}
function fxaPos() {
  if (!FXA.playing) return FXA.pos;
  let p = FXA.startPos + (FXA.ctx.currentTime - FXA.startCtx);
  if (FXA.loop && p > FXA.loop[1]) p = FXA.loop[0] + ((p - FXA.loop[0]) % (FXA.loop[1] - FXA.loop[0]));
  return p;
}
function fxaStop() {
  if (FXA.playing) FXA.pos = fxaPos();
  FXA.playing = false;
  FXA.gen++;
  const ctx = FXA.ctx;
  for (const n of FXA.nodes) {
    try {
      if (n.gain && ctx) { n.gain.setTargetAtTime(0, ctx.currentTime, 0.006); }
      if (n.stop) n.stop(ctx ? ctx.currentTime + 0.04 : 0);
    } catch (e) {
    }
  }
  const old = FXA.nodes;
  setTimeout(() => old.forEach((n) => { try { n.disconnect(); } catch (e) {} }), 120);
  FXA.nodes = [];
  FXA.lanes = {};
  cancelAnimationFrame(FXA.raf);
  fxaUI();
  if (typeof fxvDraw === "function") fxvDraw();
}
function fxaChanGains(mode) {
  return { st: [1, 0, 0, 1], L: [1, 1, 0, 0], R: [0, 0, 1, 1], M: [0.5, 0.5, 0.5, 0.5], S: [0.5, -0.5, -0.5, 0.5] }[mode] || [1, 0, 0, 1];
}
async function fxaPlay(from) {
  const L = fxaLab();
  const ctx = fxaCtx();
  const gen = ++FXA.gen;
  const tracks = fxaTracks();
  if (!tracks.length) return toast("Немає доріжок для відтворення (усі вимкнені?).", true);
  const lanes = FXA.abx || FXA.blind ? ["a", "b"] : ["a", "b", "d"];
  fxaStatus("Завантажую звук…");
  let bufs;
  try {
    bufs = await Promise.all(tracks.map(async (t) => {
      const o = {};
      for (const ln of lanes) o[ln] = await fxaBuf(fxaUrl(t, ln));
      return { t, o };
    }));
  } catch (e) {
    fxaStatus("");
    return toast(e.message, true);
  }
  if (gen !== FXA.gen) return;
  fxaStatus("");
  if (FXA.playing) fxaStop();
  FXA.gen = gen;
  await fxaComputeMatch(bufs);
  const dur = fxaDur();
  let pos = from === undefined ? FXA.pos : from;
  if (FXA.loop) pos = clamp(pos, FXA.loop[0], FXA.loop[1] - 0.01);
  if (pos >= dur - 0.01) pos = FXA.preview ? FXA.preview.t0 : 0;
  const now = ctx.currentTime + 0.04;
  const master = ctx.createGain();
  master.gain.value = L.vol;
  const hp = ctx.createBiquadFilter();
  hp.type = "highpass";
  hp.frequency.value = L.band ? L.lo : 5;
  hp.Q.value = 0.707;
  const lp = ctx.createBiquadFilter();
  lp.type = "lowpass";
  lp.frequency.value = L.band ? L.hi : ctx.sampleRate / 2 - 10;
  lp.Q.value = 0.707;
  const split = ctx.createChannelSplitter(2), merge = ctx.createChannelMerger(2);
  const cg = fxaChanGains(L.chan);
  const mx = [0, 1, 2, 3].map((i) => { const g = ctx.createGain(); g.gain.value = cg[i]; return g; });
  master.connect(hp);
  hp.connect(lp);
  lp.connect(split);
  split.connect(mx[0], 0); mx[0].connect(merge, 0, 0);
  split.connect(mx[1], 0); mx[1].connect(merge, 0, 1);
  split.connect(mx[2], 1); mx[2].connect(merge, 0, 0);
  split.connect(mx[3], 1); mx[3].connect(merge, 0, 1);
  merge.connect(ctx.destination);
  FXA.nodes.push(master, hp, lp, split, merge, ...mx);
  FXA.chain = { master, hp, lp, mx };
  const cur = fxaResolveLane(FXA.lane);
  for (const ln of lanes) {
    const g = ctx.createGain();
    g.gain.value = ln === cur ? FXA.match[ln] || 1 : 0;
    g.connect(master);
    FXA.lanes[ln] = g;
    FXA.nodes.push(g);
  }
  for (const { t, o } of bufs) {
    const off = FXA.preview ? FXA.preview.t0 : (L.scope === "track" ? 0 : t.offset || 0);
    for (const ln of lanes) {
      const b = o[ln];
      const src = ctx.createBufferSource();
      src.buffer = b;
      const tg = ctx.createGain();
      tg.gain.value = L.scope === "track" && !FXA.preview ? 1 : 10 ** ((t.gain_db || 0) / 20);
      let last = tg;
      if (ctx.createStereoPanner && L.scope !== "track" && !FXA.preview) {
        const pn = ctx.createStereoPanner();
        pn.pan.value = t.pan || 0;
        tg.connect(pn);
        last = pn;
        FXA.nodes.push(pn);
      }
      src.connect(tg);
      last.connect(FXA.lanes[ln]);
      if (FXA.loop) {
        src.loop = true;
        src.loopStart = Math.max(0, FXA.loop[0] - off);
        src.loopEnd = Math.max(src.loopStart + 0.01, FXA.loop[1] - off);
      }
      const rel = pos - off;
      if (rel >= 0) { if (rel < b.duration || FXA.loop) src.start(now, Math.min(rel, b.duration - 0.001)); }
      else src.start(now - rel, 0);
      FXA.nodes.push(src, tg);
    }
  }
  FXA.playing = true;
  FXA.startCtx = now;
  FXA.startPos = pos;
  FXA.pos = pos;
  fxaUI();
  const tick = () => {
    if (!FXA.playing || gen !== FXA.gen) return;
    const p = fxaPos();
    if (!FXA.loop && p >= dur) { FXA.pos = FXA.preview ? FXA.preview.t0 : 0; fxaStop(); return; }
    if (L.follow && !FXA.preview && typeof FXV !== "undefined" && fxTrack() && L.scope !== "never") {
      const span = FXV.t1 - FXV.t0;
      if ((p > FXV.t1 || p < FXV.t0) && span < fxTrack().duration - 0.01) {
        FXV.t0 = clamp(p - span * 0.05, 0, Math.max(0, fxTrack().duration - span));
        FXV.t1 = FXV.t0 + span;
        fxvLoadSoon();
      }
    }
    if (typeof fxvDraw === "function") fxvDraw();
    const el = document.getElementById("fxa-pos");
    if (el) el.textContent = fxTime(p);
    FXA.raf = requestAnimationFrame(tick);
  };
  FXA.raf = requestAnimationFrame(tick);
}
function fxaResolveLane(ln) {
  if (ln === "x" && FXA.abx) return FXA.abx.x;
  if ((ln === "1" || ln === "2") && FXA.blind) return FXA.blind.map[ln];
  return ln;
}
async function fxaComputeMatch(bufs) {
  const L = fxaLab();
  FXA.match = { a: 1, b: 1, d: 1 };
  FXA.matchInfo = "";
  if (!L.match && !FXA.abx && !FXA.blind) return;
  const rms = (ln) => {
    let s = 0, n = 0;
    for (const { o } of bufs) {
      const b = o[ln];
      for (let c = 0; c < b.numberOfChannels; c++) {
        const d = b.getChannelData(c);
        const step = Math.max(1, Math.floor(d.length / 400000));
        for (let i = 0; i < d.length; i += step) { s += d[i] * d[i]; n++; }
      }
    }
    return n ? Math.sqrt(s / n) : 0;
  };
  let la, lb;
  const t = bufs.length === 1 ? bufs[0].t : null;
  if (t && !FXA.preview && fxaLab().scope === "track") {
    try {
      const va = fxaVerOf(t, L.a), vb = fxaVerOf(t, L.b);
      const [A, B] = await Promise.all([api.get(fxS(`/t/${t.id}/levels?v=${va}`)), api.get(fxS(`/t/${t.id}/levels?v=${vb}`))]);
      la = A.lufs; lb = B.lufs;
      FXA.matchInfo = "за LUFS";
    } catch (e) {
    }
  }
  if (!isFinite(la) || !isFinite(lb) || la === null || lb === null) {
    const ra = rms("a"), rb = rms("b");
    if (!ra || !rb) return;
    la = 20 * Math.log10(ra);
    lb = 20 * Math.log10(rb);
    FXA.matchInfo = "за RMS";
  }
  const ref = Math.min(la, lb);
  FXA.match.a = 10 ** ((ref - la) / 20);
  FXA.match.b = 10 ** ((ref - lb) / 20);
  FXA.matchInfo = `різниця ${(lb - la > 0 ? "+" : "") + (lb - la).toFixed(1)} дБ вирівняна ${FXA.matchInfo}`;
}
function fxaLane(ln) {
  FXA.lane = ln;
  if (FXA.playing && FXA.chain) {
    const ctx = FXA.ctx, now = ctx.currentTime;
    const tgt = fxaResolveLane(ln);
    for (const k in FXA.lanes) {
      const g = FXA.lanes[k].gain;
      g.cancelScheduledValues(now);
      g.setValueAtTime(g.value, now);
      g.setTargetAtTime(k === tgt ? FXA.match[k] || 1 : 0, now, 0.012);
    }
  } else if (!FXA.playing) fxaPlay();
  fxaUI();
}
function fxaAB() {
  if (FXA.abx) return fxaLane(FXA.lane === "a" ? "b" : "a");
  if (FXA.blind) return fxaLane(FXA.lane === "1" ? "2" : "1");
  fxaLane(FXA.lane === "b" ? "a" : "b");
}
function fxaToggle() {
  if (FXA.playing) fxaStop();
  else fxaPlay();
}
function fxaSeek(t) {
  const was = FXA.playing;
  if (was) fxaStop();
  FXA.pos = Math.max(0, t);
  if (was) fxaPlay(FXA.pos);
  else { fxaUI(); if (typeof fxvDraw === "function") fxvDraw(); }
}
function fxaPlayFrom(t) {
  fxaStop();
  FXA.pos = t;
  fxaPlay(t);
}
function fxaPlayRange(t0, t1) {
  FXA.preview = null;
  FXA.loop = [t0, t1];
  fxaStop();
  fxaPlay(t0);
}
function fxaSelRange() {
  const s = FX.sel;
  if (!s) return null;
  if (s.type === "rect") return [s.t0, s.t1];
  if (s.type === "poly") return [Math.min(...s.poly.map((p) => p[0])), Math.max(...s.poly.map((p) => p[0]))];
  return [Math.min(...s.brush.map((b) => b[0] - b[2][0])), Math.max(...s.brush.map((b) => b[0] + b[2][0]))];
}
function fxaPlaySel() {
  const r = fxaSelRange();
  if (!r) return toast("Спершу виділіть фрагмент на спектрограмі.");
  const L = fxaLab();
  if (FX.sel.type === "rect" && FX.sel.f_hi) { L.band = true; L.lo = Math.max(20, FX.sel.f_lo); L.hi = FX.sel.f_hi; }
  fxaPlayRange(r[0], Math.max(r[1], r[0] + 0.05));
}
function fxaLoopToggle() {
  if (FXA.loop) FXA.loop = null;
  else {
    const r = fxaSelRange();
    if (!r) return toast("Виділіть фрагмент для повтору (інструмент «Час», клавіша 2).");
    FXA.loop = [r[0], Math.max(r[1], r[0] + 0.05)];
  }
  if (FXA.playing) fxaPlay(fxaPos());
  fxaUI();
}
function fxaMixChanged() {
  if (FXA.playing && fxaLab().scope !== "track") { clearTimeout(fxaMixChanged.t); fxaMixChanged.t = setTimeout(() => fxaPlay(fxaPos()), 200); }
}
function fxaApplyChain() {
  if (!FXA.chain) return;
  const L = fxaLab(), ctx = FXA.ctx, now = ctx.currentTime;
  FXA.chain.hp.frequency.setTargetAtTime(L.band ? L.lo : 5, now, 0.02);
  FXA.chain.lp.frequency.setTargetAtTime(L.band ? L.hi : ctx.sampleRate / 2 - 10, now, 0.02);
  const cg = fxaChanGains(L.chan);
  FXA.chain.mx.forEach((g, i) => g.gain.setTargetAtTime(cg[i], now, 0.015));
  FXA.chain.master.gain.setTargetAtTime(L.vol, now, 0.02);
}
function fxaStatus(s) {
  const el = document.getElementById("fxa-msg");
  if (el) el.textContent = s;
}
function fxaMountTransport(el) {
  el.innerHTML = `<button class="btn sm fxa-play" id="fxa-play" data-hint="Відтворити / зупинити (Пробіл)">▶</button>
    <span class="mono fxa-pos" id="fxa-pos">0:00.000</span>
    <div class="seg small" id="fxa-lanes"><button data-ln="a" data-hint="Слухати A — за замовчуванням оригінал (A перемикає A↔B без клацання)">A</button><button data-ln="b" data-hint="Слухати B — за замовчуванням поточна версія або кандидат автовідновлення">B</button><button data-ln="d" data-hint="Слухати різницю: лише те, що змінила обробка (D)">Δ</button></div>
    <button class="btn ghost sm" id="fxa-loop" data-hint="Повторювати виділений фрагмент (L)">⟲</button>
    <div class="seg small" id="fxa-scope" data-hint="Слухати лише вибрану доріжку чи зведення всіх активних доріжок з гучністю, панорамою, соло і вимкненням"><button data-v="track">Доріжка</button><button data-v="mix">Мікс</button></div>
    <label class="fx-chk" data-hint="Вирівняти гучність A і B, щоб порівняння було чесним: голосніше завжди здається кращим"><input type="checkbox" id="fxa-match">рівна гучність</label>
    <select id="fxa-chan" data-hint="Який канал слухати">${[["st", "Стерео"], ["L", "Лише лівий"], ["R", "Лише правий"], ["M", "Mid (L+R)"], ["S", "Side (L−R)"]].map(([v, n]) => `<option value="${v}">${n}</option>`).join("")}</select>
    <label class="fx-chk" data-hint="Слухати лише смугу частот (налаштування — у вкладці «A/B лабораторія» або виділенням частот)"><input type="checkbox" id="fxa-band">смуга</label>
    <input type="range" id="fxa-vol" min="0" max="1.2" step="0.01" data-hint="Гучність прослуховування">
    <span class="muted small" id="fxa-msg"></span>
    <span class="muted small fxa-sel" id="fxa-selinfo">Виділення немає</span>
    <div class="fxa-zoom"><button class="btn ghost sm" data-z="in" data-hint="Збільшити (+)">+</button><button class="btn ghost sm" data-z="out" data-hint="Зменшити (−)">−</button><button class="btn ghost sm" data-z="fit" data-hint="Уся доріжка (0)">⤢</button><button class="btn ghost sm" data-z="sel" data-hint="Наблизити до виділення">⌖</button></div>`;
  el.onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.id === "fxa-play") return fxaToggle();
    if (b.dataset.ln) { if (FXA.preview && b.dataset.ln) return fxaLane(b.dataset.ln); return fxaLane(b.dataset.ln); }
    if (b.id === "fxa-loop") return fxaLoopToggle();
    if (b.parentElement.id === "fxa-scope") { fxaLab().scope = b.dataset.v; FXA.preview = null; fxSave(); if (FXA.playing) fxaPlay(fxaPos()); return fxaUI(); }
    const z = b.dataset.z;
    if (z === "in") fxvZoom(0.6);
    if (z === "out") fxvZoom(1 / 0.6);
    if (z === "fit") fxvFit();
    if (z === "sel") fxvZoomSel();
  };
  el.onchange = (e) => {
    const L = fxaLab();
    if (e.target.id === "fxa-match") { L.match = e.target.checked; if (FXA.playing) fxaPlay(fxaPos()); }
    if (e.target.id === "fxa-chan") { L.chan = e.target.value; fxaApplyChain(); }
    if (e.target.id === "fxa-band") { L.band = e.target.checked; fxaApplyChain(); }
    fxSave();
  };
  el.oninput = (e) => { if (e.target.id === "fxa-vol") { fxaLab().vol = +e.target.value; fxaApplyChain(); fxSave(); } };
  fxaUI();
  fxvSelInfo();
}
function fxaUI() {
  const L = fxaLab();
  const pl = document.getElementById("fxa-play");
  if (!pl) return;
  pl.textContent = FXA.playing ? "■" : "▶";
  pl.classList.toggle("primary", FXA.playing);
  const ln = FXA.abx ? FXA.lane : FXA.lane;
  for (const b of document.querySelectorAll("#fxa-lanes button")) b.classList.toggle("active", b.dataset.ln === ln);
  const lb = document.getElementById("fxa-lanes");
  if (lb) lb.hidden = !!(FXA.abx || FXA.blind);
  document.getElementById("fxa-loop").classList.toggle("on", !!FXA.loop);
  for (const b of document.querySelectorAll("#fxa-scope button")) b.classList.toggle("active", b.dataset.v === L.scope);
  document.getElementById("fxa-match").checked = !!L.match;
  document.getElementById("fxa-chan").value = L.chan;
  document.getElementById("fxa-band").checked = !!L.band;
  document.getElementById("fxa-vol").value = L.vol;
  document.getElementById("fxa-pos").textContent = fxTime(fxaPos());
  const msg = document.getElementById("fxa-msg");
  if (msg && FXA.preview) msg.innerHTML = `<b>Попереднє прослуховування</b> ${fxTime(FXA.preview.t0)}–${fxTime(FXA.preview.t1)} · <a href="#" id="fxa-pvx">вийти</a>`;
  else if (msg && FXA.matchInfo && L.match && FXA.playing) msg.textContent = FXA.matchInfo;
  else if (msg && !FXA.preview) msg.textContent = "";
  const x = document.getElementById("fxa-pvx");
  if (x) x.onclick = (e) => { e.preventDefault(); fxaExitPreview(); };
  const ab = document.getElementById("fxl-abstate");
  if (ab) fxLabState(ab);
}
function fxaExitPreview() {
  FXA.preview = null;
  FXA.loop = null;
  fxaStop();
  FXA.pos = FXV.t0 || 0;
  fxaUI();
}
function fxAlgo(id) {
  return FX.algos && FX.algos.find((a) => a.id === id);
}
function fxParams(id) {
  const P = fxP(), a = fxAlgo(id);
  const out = {};
  for (const p of (a && a.params) || []) out[p.k] = p.default;
  return Object.assign(out, (P.params || {})[id] || {});
}
function fxParamInput(p, v) {
  const id = `fxp-${p.k}`;
  if (p.type === "select") return `<select id="${id}" data-pk="${p.k}">${p.options.map(([ov, on]) => `<option value="${fxE(ov)}"${String(v) === String(ov) ? " selected" : ""}>${fxE(on)}</option>`).join("")}</select>`;
  if (p.type === "toggle") return `<input type="checkbox" id="${id}" data-pk="${p.k}"${v ? " checked" : ""}>`;
  if (p.type === "track") return `<select id="${id}" data-pk="${p.k}"><option value="">— виберіть доріжку —</option>${FX.s.tracks.filter((t) => t.id !== FX.tid).map((t) => `<option value="${t.id}"${v === t.id ? " selected" : ""}>${fxE(t.name)}</option>`).join("")}</select>`;
  const disp = p.pct ? `${Math.round(v * 100)}%` : `${+(+v).toFixed(p.step < 0.01 ? 3 : p.step < 1 ? 2 : 0)}${p.unit ? " " + p.unit : ""}`;
  return `<input type="range" id="${id}" data-pk="${p.k}" min="${p.min}" max="${p.max}" step="${p.step}" value="${v}"><span class="mono small fxp-v">${disp}</span>`;
}
function fxRestoreGroupSels(arts) {
  const pad = (a) => ["click", "pop", "discontinuity", "dropout", "clipping", "true_peak"].includes(a.type) ? 0.01 : 0.08;
  const rs = arts.map((a) => [Math.max(0, a.t0 - pad(a)), a.t1 + pad(a), a]).sort((x, y) => x[0] - y[0]);
  const out = [];
  for (const r of rs) {
    const l = out[out.length - 1];
    if (l && r[0] <= l.t1 + 0.3 && !(r[2].f_lo !== null && r[2].f_lo !== undefined)) l.t1 = Math.max(l.t1, r[1]);
    else {
      const s = { t0: r[0], t1: r[1] };
      if (r[2].f_lo !== null && r[2].f_lo !== undefined && r[2].f_hi) { s.f_lo = r[2].f_lo; s.f_hi = r[2].f_hi; }
      out.push(s);
    }
  }
  return out;
}
function fxPanelRestore(body) {
  const P = fxP();
  if (!FX.algos) { body.innerHTML = `<div class="fx-pempty"><span class="fx-spin"></span> Завантаження…</div>`; return; }
  const id = FX.restoreAlgo || P.lastAlgo || "declick";
  const a = fxAlgo(id) || FX.algos[0];
  P.lastAlgo = a.id;
  const pr = fxParams(a.id);
  const groups = {};
  for (const x of FX.algos) (groups[x.group] = groups[x.group] || []).push(x);
  const t = fxTrack();
  const arts = FX.restoreArts && FX.restoreArts.length && FX.restoreArts[0].track === t.id ? FX.restoreArts : null;
  const scopes = [["sel", "Виділення", !!FX.sel, "Обробити лише виділену область. Межі плавно змішуються з необробленим звуком"], ["art", "Вибраний дефект", !!FX.art, "Лише вибраний у таблиці дефект"],
    ["group", `Група дефектів${arts ? ` (${arts.length})` : ""}`, !!arts, "Усі дефекти вибраного типу на доріжці — кожен окремо, решта звуку не змінюється"], ["track", "Уся доріжка", true, "Обробити доріжку повністю"],
    ["picked", `Позначені доріжки (${FX.pick.size})`, FX.pick.size > 0, "Ту саму обробку — для всіх позначених доріжок"]];
  if (!scopes.find((s) => s[0] === P.scope && s[2])) P.scope = FX.sel ? "sel" : "track";
  body.innerHTML = `<div class="fx-rest">
    <div class="fx-alist">${Object.entries(groups).map(([g, xs]) => `<div class="fx-ag"><h5>${fxE(g)}</h5>${xs.map((x) => `<button class="fx-ai${x.id === a.id ? " cur" : ""}" data-algo="${x.id}" data-hint="${fxE(x.desc)}">${fxE(x.name)}${x.experimental ? ' <i class="fx-exp">експерим.</i>' : ""}</button>`).join("")}</div>`).join("")}</div>
    <div class="fx-aform"><h4>${fxE(a.name)}${a.experimental ? ' <span class="fx-exp">експериментально</span>' : ""}</h4><p class="muted small">${fxE(a.desc)}</p>
      ${a.experimental ? `<div class="fx-note warn">Експериментальний метод може додавати нові, неоригінальні деталі або спотворення. Обов'язково порівняйте результат на слух і з різницею.</div>` : ""}
      <div class="fx-params">${(a.params || []).map((p) => `<div class="fx-prm" data-hint="${fxE(p.hint || "")}"><label for="fxp-${p.k}">${fxE(p.label)}</label><div>${fxParamInput(p, pr[p.k])}</div>${p.hint ? `<span class="muted small">${fxE(p.hint)}</span>` : ""}</div>`).join("") || `<p class="muted small">Параметрів немає — алгоритм налаштовується автоматично.</p>`}</div>
      ${(a.id === "denoise" || a.id === "dehiss") && pr.profile ? `<p class="fx-note">Відбиток шуму береться з поточного виділення часу${FX.sel && FX.sel.type === "rect" ? `: <b>${fxTime(FX.sel.t0)}–${fxTime(FX.sel.t1)}</b>` : " — виділіть ділянку, де звучить лише шум"}. Обробка застосовується до області, вибраної нижче.</p>` : ""}
      <button class="btn ghost sm" data-ra="reset" data-hint="Повернути параметри цього алгоритму до стандартних">Стандартні параметри</button>
    </div>
    <div class="fx-arun"><h4>Де застосувати</h4>
      <div class="fx-scopes">${scopes.map(([k, n, ok, h]) => `<label class="fx-chk${ok ? "" : " dis"}" data-hint="${fxE(h)}"><input type="radio" name="fx-scope" value="${k}"${P.scope === k ? " checked" : ""}${ok ? "" : " disabled"}>${fxE(n)}</label>`).join("")}</div>
      <p class="muted small" id="fx-scope-info">${P.scope === "sel" && FX.sel ? fxE(document.getElementById("fxa-selinfo") ? document.getElementById("fxa-selinfo").textContent : "") : P.scope === "art" && FX.art ? `${fxE(FX.art.name)} · ${fxTime(FX.art.t0)}` : ""}</p>
      <div class="fx-row"><button class="btn sm" data-ra="preview" data-hint="Обробити короткий фрагмент (виділення або 10 секунд від курсора) і прослухати до/після/різницю. Доріжка не змінюється">▶ Прослухати фрагмент</button>
      <button class="btn primary sm" data-ra="apply" data-hint="Застосувати і створити нову версію. Скасувати — Ctrl+Z">Застосувати</button></div>
      <div id="fx-pvres" class="small"></div>
      <p class="muted small">Оригінал не змінюється: кожне застосування — нова версія доріжки, яку можна скасувати або прибрати з ланцюжка у вкладці «Історія».</p>
    </div></div>`;
  body.onclick = async (e) => {
    const al = e.target.closest("[data-algo]");
    if (al) { FX.restoreAlgo = al.dataset.algo; return fxPanelRestore(body); }
    const ra = e.target.closest("[data-ra]");
    if (!ra) return;
    if (ra.dataset.ra === "reset") { delete P.params[a.id]; fxSave(); return fxPanelRestore(body); }
    const params = fxParams(a.id);
    if (a.id === "debleed" && params.mode === "ref" && !params.source) return toast("Виберіть доріжку-джерело, з якої протікає звук.", true);
    if ((a.id === "denoise" || a.id === "dehiss") && params.profile) {
      if (!FX.sel || FX.sel.type !== "rect" || FX.sel.t1 - FX.sel.t0 < 0.1) return toast("Для відбитка шуму виділіть інструментом «Час» ділянку довшу за 0,1 с, де звучить лише шум.", true);
      params.profile_t = [FX.sel.t0, FX.sel.t1];
    }
    let sels = null, tracks = [t.id];
    if (P.scope === "sel") sels = [fxvApiSel()];
    else if (P.scope === "art") sels = [fxvApiSel(fxArtSel(FX.art, ["click", "pop", "discontinuity", "dropout"].includes(FX.art.type) ? 0.01 : 0.05))];
    else if (P.scope === "group") {
      sels = fxRestoreGroupSels(arts);
      if (sels.length > 60) { sels = null; toast(`Дефектів забагато (${arts.length}) для окремої обробки — алгоритм буде застосовано до всієї доріжки, він сам знайде проблемні місця.`); }
    } else if (P.scope === "picked") tracks = [...FX.pick];
    if (ra.dataset.ra === "preview") {
      const sel = sels && sels.length === 1 ? sels[0] : sels ? sels[0] : null;
      const st = sel ? null : Math.max(0, fxaPos() || FXV.t0 || 0);
      try {
        const r = await fxJob(fxReq("POST", fxS("/preview"), { track: t.id, algo: a.id, params, sel, t0: st, t1: st === null ? null : Math.min(t.duration, st + 10) }), "Прослуховування: " + a.name, { fast: true });
        fxaStop();
        FXA.preview = { id: r.id, tid: t.id, t0: r.t0, t1: r.t1 };
        FXA.loop = [r.t0, r.t1];
        FXA.lane = "b";
        fxaPlay(r.t0);
        const pv = body.querySelector("#fx-pvres");
        if (pv) pv.innerHTML = `Фрагмент ${fxTime(r.t0)}–${fxTime(r.t1)} грає по колу. <b>A</b> — до, <b>B</b> — після, <b>Δ</b> — що прибрано. Гучність: ${fxN(r.lufs_a, 1)} → ${fxN(r.lufs_b, 1)} LUFS · рівень різниці ${fxN(r.diff && r.diff.residual_db, 1, " дБ")}${r.info && r.info.fixed !== undefined ? ` · виправлено місць: ${r.info.fixed}` : ""}${r.info && r.info.hum_hz ? ` · гул ${fxN(r.info.hum_hz, 2)} Гц` : ""}${r.info && r.info.repeat ? ` · заповнено повтором з пісні: ${r.info.repeat}` : ""}`;
      } catch (er) { toast("Прослуховування не вдалося: " + er.message, true); }
      return;
    }
    try {
      fxaExitPreview();
      const r = await fxJob(fxReq("POST", fxS("/process"), { tracks, algo: a.id, params, sels }), a.name);
      FXA.cache.clear();
      await fxReload();
      const info = r.done.map((d) => d.info || {}).find((x) => x.fixed !== undefined || x.hum_hz || x.repeat);
      toast(`${a.name}: готово${info && info.fixed !== undefined ? `, виправлено місць: ${info.fixed}` : ""}${info && info.hum_hz ? `, гул ${info.hum_hz.toFixed(2)} Гц` : ""}${info && info.repeat ? `, заповнено повтором з пісні: ${info.repeat}` : ""}. Порівняйте A/B і перевірте аналізом.`, false, ["Аналізувати", () => fxAnalyze(tracks)]);
    } catch (er) { toast("Обробка не вдалася: " + er.message, true); }
  };
  const store = (el) => {
    const p = (a.params || []).find((x) => x.k === el.dataset.pk);
    if (!p) return;
    const v = p.type === "toggle" ? el.checked : p.type === "range" ? parseFloat(el.value) : el.value;
    P.params[a.id] = Object.assign({}, P.params[a.id] || {}, { [p.k]: v });
    fxSave();
    if (p.type === "range") el.parentElement.querySelector(".fxp-v").textContent = p.pct ? `${Math.round(v * 100)}%` : `${+v.toFixed(p.step < 0.01 ? 3 : p.step < 1 ? 2 : 0)}${p.unit ? " " + p.unit : ""}`;
  };
  body.oninput = (e) => { if (e.target.dataset.pk) store(e.target); };
  body.onchange = (e) => {
    if (e.target.dataset.pk) { store(e.target); if (e.target.type === "checkbox" || e.target.tagName === "SELECT") fxPanelRestore(body); return; }
    if (e.target.name === "fx-scope") { P.scope = e.target.value; fxSave(); fxPanelRestore(body); }
  };
}
async function fxPanelAuto(body) {
  const P = fxP(), t = fxTrack();
  if (!FX.modes) { body.innerHTML = `<div class="fx-pempty"><span class="fx-spin"></span></div>`; return; }
  const an = t ? await fxAnalysis(t.id) : null;
  const rep = t && t.pending ? await api.get(fxS(`/t/${t.id}/pending`)).catch(() => null) : null;
  const typeName = (ty) => { const x = (an && an.artifacts.find((y) => y.type === ty)) || (rep && (rep.artifacts_after || []).concat(rep.artifacts_before || []).find((y) => y.type === ty)); return x ? x.name : ty; };
  const pendAll = fxPendingTracks();
  let html = (pendAll.length ? `<div class="fx-note warn fx-pendbar"><b>Чекають рішення: ${pendAll.length} дор.</b> <span class="muted small">${pendAll.map((t) => fxE(t.name)).join(", ")}</span>
      <span class="fx-row" style="margin:6px 0 0"><button class="btn primary sm" data-au="acceptall" data-hint="Прийняти результати автовідновлення всіх доріжок як нові версії">Прийняти всі (${pendAll.length})</button>
      <button class="btn ghost sm" data-au="rejectall" data-hint="Відкинути всі результати — доріжки не зміняться">Відхилити всі</button></span></div>` : "")
    + `<div class="fx-cols"><div class="fx-col"><h4>Режим</h4><div class="fx-modes">${Object.entries(FX.modes).map(([k, m]) => `<label class="fx-mode${P.auto === k ? " cur" : ""}"><input type="radio" name="fx-am" value="${k}"${P.auto === k ? " checked" : ""}><b>${fxE(m.name)}</b><span class="muted small">${fxE(m.desc)}</span></label>`).join("")}</div>
    <div class="fx-row"><button class="btn sm" data-au="plan" data-hint="Скласти план виправлень для поточної доріжки без змін звуку"${an ? "" : " disabled"}>Скласти план</button>
    <button class="btn primary sm" data-au="run" data-hint="Обробити копію поточної доріжки за планом, повторно проаналізувати і порівняти. Якщо аналізу ще немає, його буде виконано спочатку">Запустити для «${fxE(t ? t.name : "")}»</button>
    <button class="btn sm" data-au="runall" data-hint="Те саме для всіх позначених доріжок, кожна за своїм планом"${FX.pick.size > 1 ? "" : " disabled"}>Для позначених (${FX.pick.size})</button></div>
    <div class="fx-row"><button class="btn primary" data-au="fixall" data-hint="Обробити всі (або позначені) доріжки, показати підсумок і одним натисканням перенести вибране в проєкт">Виправити все й прийняти в проєкт</button></div>
    ${an ? "" : `<p class="muted small">Поточну версію ще не проаналізовано: план можна скласти після аналізу, а «Запустити» проаналізує доріжку автоматично.</p>`}
    <p class="muted small">Порядок роботи: план → обробка копії → повторний аналіз усієї доріжки → перевірка на нові дефекти → порівняння метрик. Доріжка не змінюється, доки ви не натиснете «Прийняти».</p></div>
    <div class="fx-col fx-col2" id="fx-auto-r">`;
  if (rep && rep.compare) {
    const c = rep.compare, b = rep.before || {}, af = rep.after || {};
    const nt = c.new_types || [];
    const removed = (rep.artifacts_before || []).filter((x) => x.recheck === "усунено").length;
    html += `<h4>Результат: ${fxE((FX.modes[rep.mode] || {}).name || "")}</h4>
      ${nt.length ? `<div class="fx-note warn"><b>Увага: після обробки з'явились нові дефекти:</b> ${nt.map((x) => fxE(typeName(x))).join(", ")}. Прослухайте кандидата і порівняйте з оригіналом, перш ніж приймати.</div>` : `<div class="fx-note ok">Нових дефектів після обробки не виявлено.</div>`}
      <table class="fx-kv"><tr><th></th><th>До</th><th>Після</th></tr>
      <tr><td>Підтверджені</td><td>${b.confirmed || 0}</td><td>${af.confirmed || 0}</td></tr><tr><td>Ймовірні</td><td>${b.probable || 0}</td><td>${af.probable || 0}</td></tr><tr><td>Гіпотези</td><td>${b.hypothesis || 0}</td><td>${af.hypothesis || 0}</td></tr>
      <tr><td>Гучність</td><td>${fxN(c.a.lufs, 1, " LUFS")}</td><td>${fxN(c.b.lufs, 1, " LUFS")}</td></tr><tr><td>Справжній пік</td><td>${fxN(c.a.true_peak, 2, " dBTP")}</td><td>${fxN(c.b.true_peak, 2, " dBTP")}</td></tr>
      <tr><td>Рівень шуму</td><td>${fxN(c.a.noise_floor, 1, " дБ")}</td><td>${fxN(c.b.noise_floor, 1, " дБ")}</td></tr></table>
      <p class="small">Усунено знахідок: <b>${removed}</b> з ${(rep.artifacts_before || []).length} · спектральна схожість ${fxN(c.spectral_similarity, 3)} · збереження атак ${fxN(c.transient_preservation, 3)} · рівень різниці ${fxN(c.difference && c.difference.residual_db, 1, " дБ")}</p>
      <details><summary>Застосовані кроки (${rep.applied.length})${rep.skipped.length ? ` · пропущено ${rep.skipped.length}` : ""}</summary><ol>${rep.applied.map((s) => `<li><b>${fxE((fxAlgo(s.algo) || {}).name || s.algo)}</b> — ${fxE(s.reason)}${s.info && s.info.fixed !== undefined ? ` (місць: ${s.info.fixed})` : ""}</li>`).join("")}${rep.skipped.map((s) => `<li class="muted">${fxE((fxAlgo(s.algo) || {}).name || s.algo)} — пропущено: ${fxE(s.error)}</li>`).join("")}</ol></details>
      <details><summary>Перевірка кожної знахідки</summary><table class="fx-kv">${(rep.artifacts_before || []).map((x) => `<tr><td>${fxE(x.name)}</td><td class="mono small">${fxTime(x.t0)}</td><td class="${x.recheck === "усунено" ? "fx-ok" : "fx-no"}">${fxE(x.recheck || "")}</td></tr>`).join("")}</table></details>
      <div class="fx-row"><button class="btn sm" data-au="listen" data-hint="Слухати A — поточна версія, B — кандидат. Перемикання клавішею A">▶ Слухати A/B</button><button class="btn sm" data-au="spec" data-hint="Показати спектрограму кандидата">Спектр кандидата</button>
      <button class="btn primary sm" data-au="accept" data-hint="Прийняти результат як нову версію доріжки">Прийняти</button><button class="btn ghost sm" data-au="reject" data-hint="Відкинути кандидата. Доріжка залишиться без змін">Відхилити</button></div>`;
  } else if (FX.autoPlan && FX.autoPlan.tid === t.id && FX.autoPlan.mode === P.auto) {
    const st = FX.autoPlan.steps;
    html += `<h4>План для «${fxE(t.name)}»</h4>${st.length ? `<table class="fx-kv"><tr><th></th><th>Крок</th><th>Причина</th><th>Знахідок</th></tr>${st.map((s, i) => `<tr><td><input type="checkbox" data-step="${i}"${s.off ? "" : " checked"}></td><td><b>${fxE((fxAlgo(s.algo) || {}).name || s.algo)}</b></td><td>${fxE(s.reason)}</td><td>${s.artifacts.length}</td></tr>`).join("")}</table>
      <p class="muted small">Зніміть позначку з кроку, щоб пропустити його.</p>` : `<p>За цим режимом виправляти нічого не потрібно${an && an.artifacts.length ? ": решта знахідок — гіпотези або незначні. Спробуйте «Розширене відновлення» або ручне відновлення." : "."}</p>`}`;
  } else html += `<div class="fx-pempty">${t && t.pending ? "Завантаження результату…" : "Тут з'явиться план або результат автовідновлення."}</div>`;
  html += `</div></div>`;
  body.innerHTML = html;
  body.onchange = (e) => {
    if (e.target.name === "fx-am") { P.auto = e.target.value; fxSave(); FX.autoPlan = null; return fxPanelAuto(body); }
    if (e.target.dataset.step !== undefined) FX.autoPlan.steps[+e.target.dataset.step].off = !e.target.checked;
  };
  body.onclick = async (e) => {
    const b = e.target.closest("[data-au]");
    if (!b || b.disabled) return;
    const k = b.dataset.au;
    if (k === "fixall") return fxFixAll();
    if (k === "acceptall") return fxAcceptAll().catch((er) => toast(er.message, true));
    if (k === "rejectall") return fxRejectAll().catch((er) => toast(er.message, true));
    try {
      if (k === "plan") {
        const r = await fxReq("POST", fxS("/auto/plan"), { track: t.id, mode: P.auto });
        FX.autoPlan = { tid: t.id, mode: P.auto, steps: r.steps };
        return fxPanelAuto(body);
      }
      if (k === "run" || k === "runall") {
        const tids = k === "run" ? [t.id] : [...FX.pick];
        const steps = k === "run" && FX.autoPlan && FX.autoPlan.tid === t.id && FX.autoPlan.mode === P.auto ? { [t.id]: FX.autoPlan.steps.filter((s) => !s.off) } : null;
        if (steps && !steps[t.id].length) return toast("Не вибрано жодного кроку.", true);
        const r = await fxJob(fxReq("POST", fxS("/auto/run"), { tracks: tids, mode: P.auto, steps }), FX.modes[P.auto].name);
        FX.autoPlan = null;
        FXA.cache.clear();
        await fxReload();
        const empty = r.done.filter((d) => d.empty);
        if (empty.length === r.done.length) return toast(`За режимом «${FX.modes[P.auto].name}» виправляти нічого не потрібно${empty.length > 1 ? "" : ": залишились лише гіпотези або незначні знахідки"}. Спробуйте розширений режим або ручне відновлення.`);
        if (empty.length) toast(`Без змін: ${empty.map((d) => d.name).join(", ")} — за цим режимом нічого виправляти.`);
        return toast("Готово. Перевірте результат, прослухайте A/B і вирішіть — прийняти чи відхилити.");
      }
      if (k === "listen") { const L = fxaLab(); L.a = "cur"; L.b = "cand"; L.scope = "track"; FXA.preview = null; fxaStop(); FXA.lane = "b"; return fxaPlay(FXV.t0 || 0); }
      if (k === "spec") { FXV.ver = "cand"; fxvSyncControls(); fxvLoad(); fxvLoadOverview(); return fxvLoadArts(); }
      if (k === "accept") {
        fxaStop();
        await fxReq("POST", fxS(`/t/${t.id}/accept`));
        FXA.cache.clear();
        FXV.ver = "cur";
        fxaLab().b = "auto";
        await fxReload();
        return toast(t.link ? "Результат прийнято як нову версію. Щоб перенести його в проєкт, натисніть «Прийняти в проєкт» угорі." : "Результат прийнято як нову версію доріжки.");
      }
      if (k === "reject") {
        fxaStop();
        await fxReq("POST", fxS(`/t/${t.id}/reject`));
        FXV.ver = "cur";
        await fxReload();
        return toast("Кандидата відхилено. Доріжка без змін.");
      }
    } catch (er) { toast(er.message, true); }
  };
}
function fxVerOptions(t, v, withAuto) {
  const o = [];
  if (withAuto) o.push(["auto", t.pending ? "Кандидат (автовідновлення)" : `Поточна (v${t.cur})`]);
  o.push(["cur", `Поточна (v${t.cur})`]);
  for (const x of t.versions) o.push([String(x.v), `v${x.v} · ${x.label}`]);
  if (t.pending) o.push(["cand", "Кандидат автовідновлення"]);
  return o.map(([k, n]) => `<option value="${k}"${String(v) === k ? " selected" : ""}>${fxE(n)}</option>`).join("");
}
function fxLabState(el) {
  if (FXA.abx) {
    const x = FXA.abx;
    el.innerHTML = x.i < x.n ? `<b>ABX: спроба ${x.i + 1} з ${x.n}</b> · правильних: ${x.ok}<div class="fx-row"><button class="btn sm${FXA.lane === "a" ? " primary" : ""}" data-lb="a">A</button><button class="btn sm${FXA.lane === "b" ? " primary" : ""}" data-lb="b">B</button><button class="btn sm${FXA.lane === "x" ? " primary" : ""}" data-lb="x">X</button>
      <span class="muted small">X — це A чи B?</span><button class="btn ghost sm" data-lb="ansa">X = A</button><button class="btn ghost sm" data-lb="ansb">X = B</button><button class="btn ghost sm" data-lb="stop">Завершити</button></div>`
      : `<b>ABX завершено: ${x.ok} з ${x.n}</b> · ймовірність вгадати випадково: ${(fxBinomP(x.ok, x.n) * 100).toFixed(1)}%. ${fxBinomP(x.ok, x.n) < 0.05 ? "Різницю чутно впевнено." : "Статистично надійної різниці на слух не виявлено."}<div class="fx-row"><button class="btn ghost sm" data-lb="stop">Закрити</button></div>`;
  } else if (FXA.blind) {
    const b = FXA.blind;
    el.innerHTML = b.choice ? `<b>Ви обрали варіант ${b.choice}</b> — це <b>${b.map[b.choice] === "a" ? "A (" + fxE(b.na) + ")" : "B (" + fxE(b.nb) + ")"}</b>.<div class="fx-row"><button class="btn ghost sm" data-lb="stop">Закрити</button><button class="btn ghost sm" data-lb="blind">Ще раз</button></div>`
      : `<b>Сліпе порівняння.</b> Варіанти 1 і 2 — це A і B у випадковому порядку, гучність вирівняна.<div class="fx-row"><button class="btn sm${FXA.lane === "1" ? " primary" : ""}" data-lb="1">Варіант 1</button><button class="btn sm${FXA.lane === "2" ? " primary" : ""}" data-lb="2">Варіант 2</button>
      <span class="muted small">Що звучить краще?</span><button class="btn ghost sm" data-lb="pick1">Кращий 1</button><button class="btn ghost sm" data-lb="pick2">Кращий 2</button><button class="btn ghost sm" data-lb="stop">Скасувати</button></div>`;
  } else el.innerHTML = "";
}
function fxBinomP(k, n) {
  let p = 0;
  const c = (n2, k2) => { let r = 1; for (let i = 1; i <= k2; i++) r = r * (n2 - k2 + i) / i; return r; };
  for (let i = k; i <= n; i++) p += c(n, i) / 2 ** n;
  return p;
}
function fxPanelAB(body) {
  const L = fxaLab(), t = fxTrack();
  const verName = (v) => { const o = fxaVerOf(t, v); return o === "cand" ? "кандидат" : `v${o}`; };
  body.innerHTML = `<div class="fx-cols"><div class="fx-col"><h4>Що порівнювати</h4>
      <label>A <select id="fxl-a">${fxVerOptions(t, L.a)}</select></label><label>B <select id="fxl-b">${fxVerOptions(t, L.b, true)}</select></label>
      <p class="muted small">Δ (різниця) — це B мінус A після вирівнювання затримки й полярності: чутно лише те, що змінилось. Якщо в різниці чути музику, а не лише дефекти — обробка зачепила корисний звук.</p>
      <div class="fx-row"><button class="btn sm" data-lb="pa">▶ A</button><button class="btn sm" data-lb="pb">▶ B</button><button class="btn sm" data-lb="pd">▶ Δ</button><button class="btn ghost sm" data-lb="stopp">■</button></div>
      <label class="fx-chk" data-hint="Під час відтворення вигляд прокручується за курсором"><input type="checkbox" id="fxl-follow"${L.follow ? " checked" : ""}>слідувати за курсором</label>
    </div><div class="fx-col"><h4>Смуга і канал</h4>
      <label class="fx-chk"><input type="checkbox" id="fxl-band"${L.band ? " checked" : ""}>слухати лише смугу</label>
      <label>від <input type="number" id="fxl-lo" min="20" max="20000" value="${Math.round(L.lo)}" style="width:80px"> Гц</label><label>до <input type="number" id="fxl-hi" min="40" max="24000" value="${Math.round(L.hi)}" style="width:80px"> Гц</label>
      <div class="fx-row">${[["Бас", 20, 150], ["Низ-середина", 150, 600], ["Середина", 600, 2500], ["Присутність", 2500, 6000], ["Верх", 6000, 20000]].map(([n, a, b]) => `<button class="btn ghost sm" data-bd="${a},${b}">${n}</button>`).join("")}<button class="btn ghost sm" data-bd="sel" data-hint="Взяти смугу з виділення на спектрограмі">з виділення</button></div>
      <label>Канал <select id="fxl-chan">${[["st", "Стерео"], ["L", "Лише лівий"], ["R", "Лише правий"], ["M", "Mid (сума)"], ["S", "Side (різниця каналів)"]].map(([v, n]) => `<option value="${v}"${L.chan === v ? " selected" : ""}>${n}</option>`).join("")}</select></label>
      <label>Що звучить <select id="fxl-scope"><option value="track"${L.scope === "track" ? " selected" : ""}>лише вибрана доріжка (стем)</option><option value="mix"${L.scope === "mix" ? " selected" : ""}>зведення всіх активних доріжок</option></select></label>
    </div><div class="fx-col"><h4>Тести на слух</h4>
      <p class="muted small"><b>Сліпий A/B</b>: програма ховає, де A, а де B, — ви обираєте кращий варіант, не знаючи, що це. <b>ABX</b>: X — випадково A або B; вгадайте кілька разів поспіль. Якщо результат не кращий за випадковий, різниця на слух непомітна.</p>
      <div class="fx-row"><button class="btn sm" data-lb="blind">Сліпий A/B</button><button class="btn sm" data-lb="abx" data-hint="10 спроб">ABX (10 спроб)</button></div>
      <div id="fxl-abstate" class="fx-abstate"></div>
      <p class="muted small">Порівнюються ${fxE(verName(L.a))} і ${fxE(verName(L.b))} доріжки «${fxE(t.name)}». Гучність у тестах вирівнюється завжди.</p>
    </div></div>`;
  fxLabState(body.querySelector("#fxl-abstate"));
  body.onchange = (e) => {
    const id = e.target.id;
    if (id === "fxl-a") L.a = e.target.value;
    else if (id === "fxl-b") L.b = e.target.value;
    else if (id === "fxl-band") L.band = e.target.checked;
    else if (id === "fxl-lo") L.lo = clamp(+e.target.value, 20, 20000);
    else if (id === "fxl-hi") L.hi = clamp(+e.target.value, 40, 24000);
    else if (id === "fxl-chan") L.chan = e.target.value;
    else if (id === "fxl-follow") L.follow = e.target.checked;
    else if (id === "fxl-scope") { L.scope = e.target.value; FXA.preview = null; }
    fxSave();
    if (["fxl-a", "fxl-b", "fxl-scope"].includes(id) && FXA.playing) fxaPlay(fxaPos());
    else fxaApplyChain();
    fxaUI();
  };
  body.onclick = (e) => {
    const bd = e.target.closest("[data-bd]");
    if (bd) {
      if (bd.dataset.bd === "sel") {
        if (!FX.sel || FX.sel.type !== "rect" || !FX.sel.f_hi) return toast("Виділіть смугу частот інструментом «Частоти» або «Прямокутник».");
        L.lo = Math.max(20, FX.sel.f_lo); L.hi = FX.sel.f_hi;
      } else [L.lo, L.hi] = bd.dataset.bd.split(",").map(Number);
      L.band = true;
      fxSave();
      fxaApplyChain();
      return fxPanelAB(body);
    }
    const b = e.target.closest("[data-lb]");
    if (!b) return;
    const k = b.dataset.lb;
    if (k === "pa" || k === "pb" || k === "pd") { FXA.preview = null; FXA.lane = k[1]; if (FXA.playing) fxaLane(k[1]); else fxaPlay(); return; }
    if (k === "stopp") return fxaStop();
    if (k === "blind") {
      fxaStop();
      FXA.abx = null;
      FXA.preview = null;
      const r = Math.random() < 0.5;
      FXA.blind = { map: { 1: r ? "a" : "b", 2: r ? "b" : "a" }, choice: null, na: verName(L.a), nb: verName(L.b) };
      FXA.lane = "1";
      fxaPlay();
    } else if (k === "abx") {
      fxaStop();
      FXA.blind = null;
      FXA.preview = null;
      FXA.abx = { n: 10, i: 0, ok: 0, x: Math.random() < 0.5 ? "a" : "b" };
      FXA.lane = "a";
      fxaPlay();
    } else if (k === "1" || k === "2" || k === "a" || k === "b" || k === "x") fxaLane(k);
    else if (k === "pick1" || k === "pick2") { FXA.blind.choice = k[4]; }
    else if (k === "ansa" || k === "ansb") {
      const x = FXA.abx;
      if (x.x === k[3]) x.ok++;
      x.i++;
      x.x = Math.random() < 0.5 ? "a" : "b";
      if (x.i >= x.n) fxaStop();
      else if (FXA.lane === "x") fxaLane("x");
    } else if (k === "stop") { FXA.abx = null; FXA.blind = null; FXA.lane = "b"; fxaStop(); }
    fxaUI();
    fxLabState(body.querySelector("#fxl-abstate"));
  };
}
async function fxPanelMetrics(body) {
  const t = fxTrack();
  const M = FX.metrics && FX.metrics.tid === t.id ? FX.metrics : null;
  const va = M ? M.a : "0", vb = M ? M.b : (t.pending ? "cand" : "cur");
  const row = (n, a, b, d = 1, u = "", better = 0, hint = "") => {
    const dv = isFinite(a) && isFinite(b) && a !== null && b !== null ? b - a : null;
    const cls = dv === null || !better || Math.abs(dv) < 0.05 ? "" : (dv * better > 0 ? "fx-ok" : "fx-no");
    return `<tr data-hint="${fxE(hint)}"><td>${n}</td><td class="mono">${fxN(a, d, u)}</td><td class="mono">${fxN(b, d, u)}</td><td class="mono ${cls}">${dv === null ? "—" : (dv > 0 ? "+" : "") + dv.toFixed(d)}</td></tr>`;
  };
  let html = `<div class="fx-row"><label>A <select id="fxm-a">${fxVerOptions(t, va)}</select></label><label>B <select id="fxm-b">${fxVerOptions(t, vb)}</select></label><button class="btn primary sm" data-m="go">Виміряти</button>
    <span class="muted small">Обидві версії вимірюються повністю. Для коротких звуків частина метрик може бути недоступна.</span></div>`;
  if (M && M.r) {
    const c = M.r, A = c.a, B = c.b;
    const bands = c.bands_hz.map((bh, i) => [bh, c.band_change_db[i]]);
    const mx = Math.max(1, ...bands.map(([, v]) => Math.abs(v || 0)));
    html += `<div class="fx-cols"><div class="fx-col"><table class="fx-kv"><tr><th>Метрика</th><th>A</th><th>B</th><th>Зміна</th></tr>
      ${row("Інтегральна гучність, LUFS", A.lufs, B.lufs, 1, "", 0, "За стандартом ITU-R BS.1770 / EBU R128")}
      ${row("Макс. короткочасна, LUFS", A.lufs_short_max, B.lufs_short_max, 1)}
      ${row("Діапазон гучності (LRA), LU", A.lra, B.lra, 1, "", 1, "Наскільки змінюється гучність протягом треку")}
      ${row("Справжній пік, dBTP", A.true_peak, B.true_peak, 2, "", -1, "Пік із 4-кратною передискретизацією — враховує піки між відліками")}
      ${row("RMS, дБFS", A.rms, B.rms, 1)}
      ${row("Пік-фактор, дБ", A.crest, B.crest, 1, "", 1, "Різниця між піком і середнім рівнем. Менше — більше стиснення")}
      ${row("Динамічний діапазон, дБ", A.dynamic_range, B.dynamic_range, 1, "", 1)}
      ${row("Рівень шуму, дБFS", A.noise_floor, B.noise_floor, 1, "", -1, "5-й процентиль рівня активних кадрів")}
      ${row("Пік до гучності (PLR), дБ", A.plr, B.plr, 1, "", 1)}
      ${row("Кореляція каналів", A.stereo_corr, B.stereo_corr, 3)}</table></div>
      <div class="fx-col"><table class="fx-kv"><tr><th>Схожість A і B</th><th></th></tr>
      <tr data-hint="${fxE(c.explain.spectral_distance_db)}"><td>Спектральна відстань</td><td class="mono">${fxN(c.spectral_distance_db, 2, " дБ")}</td></tr>
      <tr data-hint="${fxE(c.explain.frame_spectral_distance_db)}"><td>Відстань по кадрах (медіана)</td><td class="mono">${fxN(c.frame_spectral_distance_db, 2, " дБ")}</td></tr>
      <tr data-hint="${fxE(c.explain.spectral_similarity)}"><td>Спектральна схожість</td><td class="mono">${fxN(c.spectral_similarity, 4)}</td></tr>
      <tr data-hint="${fxE(c.explain.transient_preservation)}"><td>Збереження атак</td><td class="mono">${fxN(c.transient_preservation, 4)}</td></tr>
      <tr data-hint="${fxE(c.explain.difference)}"><td>Рівень різниці</td><td class="mono">${fxN(c.difference.residual_db, 1, " дБ")}${c.difference.lag_samples ? ` · зсув ${c.difference.lag_samples} відл.` : ""}${c.difference.polarity < 0 ? " · полярність інвертована" : ""}</td></tr>
      ${c.artifacts_a ? `<tr><td>Дефекти A (підтв./ймов./гіп.)</td><td class="mono">${c.artifacts_a.confirmed}/${c.artifacts_a.probable}/${c.artifacts_a.hypothesis}</td></tr><tr><td>Дефекти B</td><td class="mono">${c.artifacts_b.confirmed}/${c.artifacts_b.probable}/${c.artifacts_b.hypothesis}</td></tr>` : `<tr><td colspan="2" class="muted small">Кількість дефектів порівнюється, коли обидві версії проаналізовано.</td></tr>`}
      </table></div>
      <div class="fx-col"><h4>Зміна по смугах (B − A)</h4><div class="fx-bands">${bands.map(([[lo, hi], v]) => `<div class="fx-band"><span class="muted small">${fxHz(lo)}–${fxHz(hi)}</span><div class="fx-bar"><i style="${(v || 0) >= 0 ? "left:50%" : `right:50%`};width:${Math.abs(v || 0) / mx * 50}%" class="${(v || 0) >= 0 ? "up" : "dn"}"></i></div><span class="mono small">${v === null ? "—" : (v > 0 ? "+" : "") + v.toFixed(2)} дБ</span></div>`).join("")}</div>
      <h4>Короткочасна гучність</h4><canvas id="fxm-st" height="110"></canvas><p class="muted small"><span style="color:#4fd1c5">■</span> A · <span style="color:#ffb547">■</span> B</p></div></div>`;
  } else html += `<div class="fx-pempty">Виберіть дві версії і натисніть «Виміряти».</div>`;
  body.innerHTML = html;
  if (M && M.r) {
    const cv = body.querySelector("#fxm-st");
    const w = cv.parentElement.clientWidth;
    cv.width = w;
    const g = cv.getContext("2d");
    const sa = M.r.short_term_a || [], sb = M.r.short_term_b || [];
    const all = sa.concat(sb).filter((x) => isFinite(x) && x > -70);
    if (all.length) {
      const lo = Math.min(...all) - 1, hi = Math.max(...all) + 1, n = Math.max(sa.length, sb.length);
      for (const [s, col] of [[sa, "#4fd1c5"], [sb, "#ffb547"]]) {
        g.strokeStyle = col;
        g.lineWidth = 1.4;
        g.beginPath();
        s.forEach((v, i) => { const x = i / Math.max(1, n - 1) * w, y = 105 - (clamp(v, lo, hi) - lo) / (hi - lo) * 100; i ? g.lineTo(x, y) : g.moveTo(x, y); });
        g.stroke();
      }
      g.fillStyle = "#8b91a3";
      g.font = "10px sans-serif";
      g.fillText(`${hi.toFixed(0)} LUFS`, 2, 10);
      g.fillText(`${lo.toFixed(0)}`, 2, 106);
    }
  }
  body.onclick = async (e) => {
    if (!e.target.closest('[data-m="go"]')) return;
    const a = body.querySelector("#fxm-a").value, b = body.querySelector("#fxm-b").value;
    try {
      const r = await fxJob(fxReq("POST", fxS(`/t/${t.id}/compare`), { a: a === "cand" || a === "cur" ? a : +a, b: b === "cand" || b === "cur" ? b : +b }), "Вимірювання");
      FX.metrics = { tid: t.id, a, b, r };
      fxPanelMetrics(body);
    } catch (er) { toast("Вимірювання не вдалося: " + er.message, true); }
  };
}

function fxPendingTracks(tids) {
  return FX.s ? FX.s.tracks.filter((t) => t.pending && (!tids || tids.includes(t.id))) : [];
}
async function fxAcceptAll(tids, quiet) {
  const pend = fxPendingTracks(tids);
  if (!pend.length) return [];
  fxaStop();
  const r = await fxJob(fxReq("POST", fxS("/accept_all"), { tracks: pend.map((t) => t.id) }), "Приймаю результати");
  FXA.cache.clear();
  if (typeof FXV !== "undefined") FXV.ver = "cur";
  await fxReload();
  if (r.errors && r.errors.length) toast("Не вдалося прийняти: " + r.errors.join("; "), true);
  if (!quiet) toast(`Прийнято як нові версії: ${r.done.length} дор.${FX.s.tracks.some((t) => t.link) ? " Щоб перенести їх у проєкт, натисніть «Прийняти в проєкт» угорі." : ""}`);
  return r.done.map((d) => d.track);
}
async function fxRejectAll() {
  const pend = fxPendingTracks();
  if (!pend.length) return;
  if (!await inkConfirm("Відхилити всі результати?", `<p>Буде відкинуто результати автовідновлення для ${pend.length} дор. Самі доріжки не зміняться.</p>`, "Відхилити всі", true)) return;
  fxaStop();
  await fxReq("POST", fxS("/reject_all"), {});
  if (typeof FXV !== "undefined") FXV.ver = "cur";
  await fxReload();
  toast("Результати відхилено. Доріжки без змін.");
}
function fxWideConfirm(title, html, ok) {
  const p = inkConfirm(title, html, ok);
  const card = document.querySelector("#ink-confirm .modal-card");
  if (card) card.style.width = "min(820px,95vw)";
  const body = document.querySelector("#ink-confirm .ic-text");
  if (body) Object.assign(body.style, { maxHeight: "62vh", overflow: "auto" });
  return p;
}
async function fxFixAll() {
  if (!FX.s || !FX.s.tracks.length) return toast("Спершу додайте доріжки.");
  const P = fxP();
  const tracks = FX.pick.size ? FX.s.tracks.filter((t) => FX.pick.has(t.id)) : FX.s.tracks;
  const modes = FX.modes || {};
  const mode0 = P.auto === "experimental" ? "advanced" : P.auto || "gentle";
  const ok = await fxWideConfirm("Виправити все й прийняти в проєкт", `<p>Програма перевірить і обробить <b>${tracks.length}</b> дор.${FX.pick.size ? " (позначені)" : " (усі)"}: кожну за своїм планом. Потім покаже підсумок, і ви вирішите, що перенести в проєкт. Поки ви не підтвердите, проєкт не зміниться.</p>
    <div class="fx-modes">${["gentle", "advanced"].map((k) => `<label class="fx-mode${mode0 === k ? " cur" : ""}"><input type="radio" name="fx-fa-mode" value="${k}"${mode0 === k ? " checked" : ""}><b>${fxE((modes[k] || {}).name || k)}</b><span class="muted small">${fxE((modes[k] || {}).desc || "")}</span></label>`).join("")}</div>
    <p class="muted small">Експериментальний режим тут недоступний: його результат варто перевіряти на слух вручну у вкладці «Автовідновлення».</p>`, "Почати");
  if (!ok) return;
  const sel = document.querySelector('#ink-confirm input[name="fx-fa-mode"]:checked');
  const mode = sel ? sel.value : mode0;
  P.auto = mode;
  fxSave();
  let r;
  try {
    r = await fxJob(fxReq("POST", fxS("/auto/run"), { tracks: tracks.map((t) => t.id), mode }), (modes[mode] || {}).name || "Автовідновлення");
  } catch (e) {
    return toast("Автовідновлення не вдалося: " + e.message, true);
  }
  FXA.cache.clear();
  await fxReload();
  const rows = r.done.map((d) => {
    const t = fxTrack(d.track) || { name: d.name || d.track };
    if (d.empty) return { id: d.track, html: `<tr><td></td><td><b>${fxE(t.name)}</b></td><td colspan="3" class="muted">виправляти нічого не потрібно</td></tr>`, sel: false, empty: true };
    const rp = d.report, b = rp.before || {}, a = rp.after || {};
    const nt = (rp.compare && rp.compare.new_types) || [];
    const names = [...new Set(rp.applied.map((x) => (fxAlgo(x.algo) || {}).name || x.algo))];
    const ntNames = nt.map((ty) => { const x = (rp.artifacts_after || []).find((y) => y.type === ty); return x ? x.name : ty; });
    const okRow = !nt.length;
    return { id: d.track, sel: okRow, html: `<tr><td><input type="checkbox" data-fa="${d.track}"${okRow ? " checked" : ""}></td><td><b>${fxE(t.name)}</b></td>
      <td class="mono">${b.confirmed || 0}/${b.probable || 0} → ${a.confirmed || 0}/${a.probable || 0}</td><td class="small">${fxE(names.join(", ")) || "—"}</td>
      <td class="small">${nt.length ? `<span class="fx-no">нові: ${fxE(ntNames.join(", "))}</span>` : `<span class="fx-ok">нових немає</span>`}</td></tr>` };
  });
  const work = rows.filter((x) => !x.empty);
  if (!work.length) return toast(`За режимом «${(modes[mode] || {}).name || mode}» виправляти нічого не потрібно. Спробуйте розширений режим або ручне відновлення.`);
  const linked = FX.s.tracks.some((t) => t.link);
  const go = await fxWideConfirm("Підсумок автовідновлення", `<p>Позначте доріжки, які перенести${linked ? " в проєкт" : " як нові версії"}. Доріжки, де після обробки з'явились нові дефекти, не позначені — прослухайте їх окремо у вкладці «Автовідновлення».</p>
    <table class="fx-kv"><tr><th></th><th>Доріжка</th><th>Знахідки підтв./ймов.: до → після</th><th>Що зроблено</th><th>Перевірка</th></tr>${rows.map((x) => x.html).join("")}</table>
    <p class="muted small">Непозначені результати не пропадуть: вони чекатимуть рішення у вкладці «Автовідновлення». Усе прийняте можна повернути у вкладці «Версії» доріжки в проєкті або через «Правка → Скасувати».</p>`, linked ? "Прийняти позначені в проєкт" : "Прийняти позначені");
  const chosen = [...document.querySelectorAll("#ink-confirm input[data-fa]")].filter((c) => c.checked).map((c) => c.dataset.fa);
  if (!go) return toast("Результати чекають рішення у вкладці «Автовідновлення».");
  if (!chosen.length) return toast("Нічого не позначено. Результати чекають рішення у вкладці «Автовідновлення».");
  const acc = await fxAcceptAll(chosen, true);
  if (!acc.length) return;
  const toProj = acc.filter((id) => (fxTrack(id) || {}).link);
  if (!toProj.length) return toast(`Прийнято як нові версії: ${acc.length} дор.`);
  try {
    const t2 = await fxJob(fxReq("POST", fxS("/to_project"), { tracks: toProj }), "Переношу зміни в проєкт");
    await fxApplyToEditor(t2.done);
    await fxReload();
    if (t2.skipped.length) toast("Пропущено: " + t2.skipped.map((x) => `${x.name} — ${x.reason}`).join("; "), true);
    toast(`Готово: ${t2.done.length} дор. перенесено в проєкт і вже звучать у редакторі.`);
  } catch (e) {
    toast("Не вдалося перенести: " + e.message, true);
  }
}
