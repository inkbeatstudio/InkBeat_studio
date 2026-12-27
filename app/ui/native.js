"use strict";
const NATIVE = { status: null, fx: ["eq", "filter", "drive", "delay", "reverb", "comp", "limiter", "gate", "deess", "dyneq", "transient", "duck", "mbcomp", "stereo", "chorus", "pitchfx", "tremolo", "lofi", "tune", "harm"] };
function nativeFxList(list) {
  return (list || []).map((f) => ({ type: f.type, on: f.on !== false, params: JSON.parse(JSON.stringify(f.params || {})) }));
}
function nativeFxOnly(list) {
  return (list || []).filter((f) => NATIVE.fx.includes(f.type));
}
const NATIVE_SPEC = new WeakMap();
if (typeof libBuffer === "function") {
  const _natLibBuffer = libBuffer;
  libBuffer = function (id, fit) {
    const pr = _natLibBuffer(id, fit);
    if (!fit) pr.then((b) => NATIVE_SPEC.set(b, id)).catch(() => {});
    return pr;
  };
}
function nativeBufferSpecs(ibuf) {
  const m = new Map();
  for (const [k, b] of ibuf || []) {
    const mm = /^(?:drum:[^:]+|multi|sample):(.+)$/.exec(k);
    if (mm && b && !m.has(b)) m.set(b, mm[1]);
  }
  return m;
}
function nativeRecordVoice(inst, pitch, vel, dur, ibuf, specs, SR, tables, mods) {
  const nodes = [], edges = [];
  const param = (v) => {
    const p = { v, ev: [] };
    const api = {
      get value() { return p.v; },
      set value(x) { p.v = x; },
      setValueAtTime(x, t) { p.ev.push(["s", t, x]); return api; },
      linearRampToValueAtTime(x, t) { p.ev.push(["l", t, x]); return api; },
      exponentialRampToValueAtTime(x, t) { p.ev.push(["e", t, x]); return api; },
      setTargetAtTime(x, t, tau) { p.ev.push(["t", t, x, tau]); return api; },
      cancelScheduledValues(t) { p.ev.push(["c", t]); return api; },
      cancelAndHoldAtTime() { throw new Error("hold"); },
      setValueCurveAtTime() { throw new Error("curve"); },
      _p: p,
    };
    return api;
  };
  const OUT = { _id: -1 };
  const mk = (rec, extra, params) => {
    const id = nodes.length;
    nodes.push(rec);
    const n = {
      _id: id,
      connect(dst) {
        if (dst && dst._id !== undefined) edges.push([id, dst._id]);
        else if (dst && dst._p && dst._p.owner !== undefined) edges.push([id, dst._p.owner, dst._p.name]);
        else throw new Error("connect");
        return dst;
      },
      disconnect() {},
    };
    for (const [k, pa] of Object.entries(params || {})) { pa._p.owner = id; pa._p.name = k; rec[k] = pa._p; }
    if (extra) Object.defineProperties(n, Object.getOwnPropertyDescriptors(extra));
    return n;
  };
  const table = (kind, data) => {
    const key = kind + ":" + data;
    let i = tables.findIndex((x) => x.key === key);
    if (i < 0) { tables.push({ key, kind, data }); i = tables.length - 1; }
    return i;
  };
  const round = (x) => Math.round(x * 1e7) / 1e7;
  const ctx = {
    sampleRate: SR * (1 + 1e-12),
    currentTime: 0,
    createOscillator() {
      const f = param(440), d = param(0), rec = { t: "osc", wave: "sine", pw: -1, start: 0, stop: 1e9 };
      return mk(rec, {
        frequency: f, detune: d,
        set type(w) { rec.wave = w; }, get type() { return rec.wave; },
        setPeriodicWave(w) { if (!w || !w._pw) throw new Error("wave"); rec.wave = "custom"; rec.pw = w._pw; },
        start(t) { rec.start = t || 0; }, stop(t) { rec.stop = t; },
      }, { f, d });
    },
    createPeriodicWave(re, im, opt) {
      const data = JSON.stringify([Array.from(re, round), Array.from(im, round), !(opt && opt.disableNormalization)]);
      return { _pw: table("wave", data) + 1 };
    },
    createConstantSource() {
      const o = param(1), rec = { t: "const", start: 0, stop: 1e9 };
      return mk(rec, { offset: o, start(t) { rec.start = t || 0; }, stop(t) { rec.stop = t; } }, { o });
    },
    createGain() {
      const g = param(1);
      return mk({ t: "g" }, { gain: g }, { g });
    },
    createBiquadFilter() {
      const f = param(350), q = param(1), g = param(0), d = param(0), rec = { t: "bq", type: "lowpass" };
      return mk(rec, { frequency: f, Q: q, gain: g, detune: d, set type(x) { rec.type = x; }, get type() { return rec.type; } }, { f, q, g, d });
    },
    createStereoPanner() {
      const pn = param(0);
      return mk({ t: "pan" }, { pan: pn }, { p: pn });
    },
    createWaveShaper() {
      const rec = { t: "ws", curve: -1, os: "none" };
      return mk(rec, {
        set curve(c) { rec.curve = table("curve", JSON.stringify(Array.from(c || [], round))); },
        get curve() { return null; },
        set oversample(v) { rec.os = v; },
        get oversample() { return rec.os; },
      });
    },
    createBuffer(ch, len, sr) {
      const data = Array.from({ length: ch }, () => new Float32Array(len));
      return { _mock: true, numberOfChannels: ch, length: len, sampleRate: sr, duration: len / sr, getChannelData: (c) => data[c], copyToChannel() {} };
    },
    createBufferSource() {
      const rate = param(1), d = param(0), rec = { t: "src", buf: null, loop: false, ls: 0, le: 0, start: 0, off: 0, dur: null, stop: 1e9 };
      return mk(rec, {
        playbackRate: rate,
        detune: d,
        set buffer(b) {
          if (!b) return;
          const spec = !b._mock && (specs.get(b) || NATIVE_SPEC.get(b)) || null;
          rec.buf = { spec, sr: b.sampleRate, len: b.length, ch: b.numberOfChannels, noise: !spec };
        },
        get buffer() { return null; },
        set loop(v) { rec.loop = !!v; },
        get loop() { return rec.loop; },
        set loopStart(v) { rec.ls = v; },
        set loopEnd(v) { rec.le = v; },
        start(t, off, du) { rec.start = t || 0; rec.off = off || 0; if (du !== undefined) rec.dur = du; },
        stop(t) { rec.stop = t; },
      }, { rate, d });
    },
  };
  ctx.destination = OUT;
  const guarded = new Proxy(ctx, { get(o, k) { if (k in o) return o[k]; if (typeof k === "string" && k.startsWith("create")) return () => { throw new Error(k); }; return o[k]; } });
  try {
    DSP.playNote(guarded, OUT, inst, pitch, vel, 0, dur, ibuf, mods || null);
  } catch (e) {
    return null;
  }
  return { nodes, edges };
}
function nativeNeedsVoice(inst) {
  if (!inst) return false;
  if (inst.type === "drums") return true;
  if (inst.type === "multi") return false;
  if (inst.type === "synth") {
    const P = inst.params || {};
    return (P.lfo || []).some((l) => l.on && l.depth > 0) || !!(P.wave && P.wave.on);
  }
  return true;
}
function nativeVoices(plan, ibuf, SR) {
  const specs = nativeBufferSpecs(ibuf);
  for (const t of plan.tracks) {
    if (!nativeNeedsVoice(t.inst) || t.mode === "audio") continue;
    const drums = t.inst.type === "drums";
    const plain = drums && (t.inst.kit === "808" || t.inst.kit === "acoustic" || !t.inst.kit);
    const voices = [], tables = [], cache = new Map();
    let failed = 0;
    t.notes = t.notes.map((n) => {
      const nt0 = (n[0] - plan.from) * plan.period, raw = drums ? null : n[4] || null;
      const mods = raw && (raw.bend || raw.vib) ? Object.fromEntries(["bend", "vib"].filter((k) => raw[k]).map((k) => [k, raw[k].map(([t, c]) => [t - nt0, c])])) : null;
      const take = drums && typeof libKitTake === "function" ? libKitTake(t.inst.kit, n[2], nt0) : 0;
      const key = n[2] + "|" + n[3] + "|" + n[1] + "|" + take + "|" + (mods ? JSON.stringify(mods) : "");
      let idx = cache.get(key);
      if (idx === undefined) {
        DSP.voiceAt = nt0;
        let v;
        try { v = nativeRecordVoice(t.inst, n[2], n[3] / 127, n[1] * plan.period, ibuf, specs, SR, tables, mods); } finally { DSP.voiceAt = undefined; }
        if (!v) { failed++; idx = -1; }
        else {
          const usesSample = v.nodes.some((x) => x.t === "src" && x.buf && !x.buf.noise);
          idx = !plain || usesSample ? voices.push(v) - 1 : -1;
        }
        cache.set(key, idx);
      }
      return idx >= 0 ? [n[0], n[1], n[2], n[3], Object.assign({}, raw || {}, { voice: idx })] : n.slice(0, raw ? 5 : 4);
    });
    if (voices.length) {
      t.voices = voices;
      t.curves = tables.map((x) => x.kind === "curve" ? JSON.parse(x.data) : []);
      t.waves = tables.map((x) => x.kind === "wave" ? JSON.parse(x.data) : null);
    }
    if (failed) t.voice_failed = failed;
  }
  return plan;
}
function nativePlan(from, end) {
  const tracks = [];
  for (const t of tracksAll()) {
    const m = mt(t.id), mode = modeOf(t);
    const withAudio = t.has_audio && (mode === "audio" || mode === "both");
    if (mode === "audio" && !withAudio) continue;
    const cc = typeof ccOf === "function" ? ccOf(t) : null;
    tracks.push({
      id: t.id,
      name: t.name,
      inst: m.inst || null,
      vol: m.vol || 0,
      pan: m.pan || 0,
      mute: !!m.mute,
      solo: !!m.solo,
      out: m.out || "",
      sends: m.sends || {},
      auto: m.auto || {},
      mode,
      fx: nativeFxList(m.fx),
      has_mods: !!(cc && ((cc.pb && cc.pb.length) || (cc["1"] && cc["1"].length))),
      notes: mode === "audio" ? [] : playNotes(t).filter((n) => n[0] >= from && n[0] < end).map((n) => {
        const md = cc && typeof noteMods === "function" ? noteMods(t, n, (b) => (b - from) * period()) : null;
        return md ? [n[0], n[1], n[2], n[3], md] : [n[0], n[1], n[2], n[3]];
      }),
      audio: withAudio ? { key: srcKey(t), clips: (m.clips || []).filter((c) => !c.mute && c.start < end).map((c) => ({ start: c.start, dur: c.dur, src: c.src, gain: c.gain || 0, fi: c.fi || 0, fo: c.fo || 0 })) } : null,
    });
  }
  return {
    format: "inkbeat-render-plan",
    version: 1,
    period: period(),
    bpm: S.B.timing.bpm,
    bpb: S.B.timing.bpb,
    buffer_rate: S.audio && S.audio.ctx ? S.audio.ctx.sampleRate : 0,
    tonic: S.B.key && S.B.key.tonic != null ? S.B.key.tonic : 0,
    mode: S.B.key && S.B.key.mode === "minor" ? "minor" : "major",
    from,
    end,
    master: { vol: S.mix.master.vol || 0, fx: nativeFxList(S.mix.master.fx) },
    buses: (S.mix.buses || []).map((b) => ({ id: b.id, vol: b.vol || 0, pan: b.pan || 0, mute: !!b.mute, fx: nativeFxList(b.fx) })),
    tracks,
  };
}
async function renderPlanWeb(plan, ibuf, SR, abuf) {
  const P = plan.period, from = plan.from, end = plan.end;
  const len = Math.ceil(((end - from) * P + 1) * SR);
  const ctx = new OfflineAudioContext(2, len, SR);
  if (DSP.ensureWorklets) await DSP.ensureWorklets(ctx);
  const strips = {};
  const DEF = { vol: 0, pan: 0, cut: 20000 };
  const valueAt = (pts, b, def) => {
    if (!pts.length) return def;
    if (b <= pts[0][0]) return pts[0][1];
    for (let i = 1; i < pts.length; i++) if (b <= pts[i][0]) {
      const [b0, v0] = pts[i - 1], [b1, v1] = pts[i];
      return v0 + (v1 - v0) * (b - b0) / Math.max(1e-6, b1 - b0);
    }
    return pts[pts.length - 1][1];
  };
  const env = { bpm: plan.bpm || 60 / P, tonic: plan.tonic || 0, mode: plan.mode || "major" };
  const master = new DSP.Strip(ctx, ctx.destination, env);
  master.fader.gain.value = DSP.dbToGain(plan.master.vol || 0);
  master.setFx(nativeFxOnly(plan.master.fx));
  const busSt = {};
  for (const b of plan.buses || []) {
    if (b.mute) continue;
    const st = new DSP.Strip(ctx, master.input, env);
    st.setPan(b.pan || 0);
    st.fader.gain.value = DSP.dbToGain(b.vol || 0);
    st.setFx(nativeFxOnly(b.fx));
    busSt[b.id] = st;
  }
  const anySolo = plan.tracks.some((t) => t.solo);
  for (const m of plan.tracks) {
    if (m.mute || anySolo && !m.solo) continue;
    const clipBuf = m.audio && m.audio.clips.length && abuf ? abuf[m.audio.key] : null;
    const hasInst = m.mode !== "audio" && m.inst && (["synth", "multi", "drums"].includes(m.inst.type) || !!m.voices);
    if (!hasInst && !clipBuf) continue;
    const dest = m.out && busSt[m.out] ? busSt[m.out].input : master.input;
    const st = new DSP.Strip(ctx, dest, env);
    st.setPan(m.pan || 0);
    st.fader.gain.value = DSP.dbToGain(m.vol || 0);
    st.setFx(nativeFxOnly(m.fx));
    const targets = { vol: [st.autoG.gain, (v) => DSP.dbToGain(v)], pan: [st.autoPan.pan, (v) => v], cut: [st.autoCut.frequency, (v) => Math.min(v, SR / 2 - 200)] };
    for (const [k, [param, conv]] of Object.entries(targets)) {
      const pts = m.auto && m.auto[k] || [];
      param.cancelScheduledValues(0);
      param.setValueAtTime(conv(valueAt(pts, from, DEF[k])), 0);
      for (const [b, v] of pts) if (b > from) param.linearRampToValueAtTime(conv(v), (b - from) * P);
    }
    for (const [bid, lvl] of Object.entries(m.sends || {})) if (busSt[bid] && lvl > -60 && m.out !== bid) {
      const g = ctx.createGain();
      g.gain.value = DSP.dbToGain(lvl);
      st.out.connect(g);
      g.connect(busSt[bid].input);
    }
    strips[m.id] = st;
    if (clipBuf) scheduleClips(ctx, m, clipBuf, st.input, from, 0, null, m.audio.clips);
    if (!hasInst) continue;
    const g = ctx.createGain();
    g.gain.value = m.mode === "both" ? 0.7 : 1;
    g.connect(st.input);
    const inst = m.inst;
    for (const n of m.notes) if (n[0] >= from && n[0] < end) DSP.playNote(ctx, g, inst, n[2], n[3] / 127, (n[0] - from) * P, n[1] * P, ibuf, m.inst.type === "drums" ? null : n[4] || null);
  }
  for (const m of plan.tracks) {
    const st = strips[m.id];
    if (!st) continue;
    (st.fxList || []).forEach((fx, i) => {
      if (fx.type !== "duck" || !fx.on) return;
      const n = st.nodes[i], src = strips[fx.params && fx.params.source];
      if (n && n.sc && src) src.post.connect(n.sc);
    });
  }
  return ctx.startRendering();
}
async function nativeAvailable() {
  if (NATIVE.status) return NATIVE.status.available;
  try {
    NATIVE.status = await api.get("/api/native/status");
  } catch (e) {
    NATIVE.status = { available: false };
  }
  return NATIVE.status.available;
}
async function nativeCheck(box) {
  const btn = box.querySelector("button"), out = box.querySelector(".nat-out");
  btn.disabled = true;
  out.textContent = "Рендерю проєкт у браузері…";
  try {
    await loadInstrumentBuffers();
    const end = arrEnd(), plan = nativePlan(0, end);
    if (!plan.tracks.some((t) => t.notes.length || t.audio && t.audio.clips.length)) throw new Error("У проєкті немає MIDI-партій чи аудіокліпів для перевірки.");
    const SR = S.audio && S.audio.ctx ? S.audio.ctx.sampleRate : 44100;
    nativeVoices(plan, S.audio.ibuf, SR);
    const t0 = performance.now();
    const buf = await renderPlanWeb(plan, S.audio.ibuf, SR, S.audio.buffers);
    const webSec = (performance.now() - t0) / 1000;
    out.textContent = "Рендерю те саме нативним ядром і порівнюю…";
    const fd = new FormData();
    fd.append("plan", JSON.stringify(plan));
    fd.append("lang", typeof LANG === "string" ? LANG : "uk");
    fd.append("file", new Blob([DSP.encodeWav(buf)], { type: "audio/wav" }), "web.wav");
    const r = await fetch(`/api/project/${S.pid}/native/check`, { method: "POST", body: fd }).then((x) => x.json());
    if (r.error) throw new Error(r.error);
    const verdict = r.silent ? "Порівнювати нічого: партії мовчать." : r.pass ? "Звук збігається в межах допуску." : "Є помітна різниця — нативне ядро поки не можна використовувати для цього проєкту.";
    const kv = (label, value, unit) => `<span class="nat-kv"><span>${label}</span> <b>${escapeHtml(String(value))}</b>${unit ? ` <span>${unit}</span>` : ""}</span>`;
    out.innerHTML = `<p><b>${escapeHtml(verdict)}</b></p><p>${kv("Різниця гучності:", r.level_diff_db, "дБ")} · ${kv("Найбільша різниця по смугах:", r.band_max_abs_db, "дБ")} · ${kv("Схожість хвилі:", r.correlation)}</p><p>${kv("Браузер:", webSec.toFixed(2), "с")} · ${kv("Нативне ядро:", (+r.native_seconds || 0).toFixed(2), "с")} · ${kv("Нот:", r.notes)}</p>` + (r.warnings && r.warnings.length ? `<ul>${r.warnings.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul>` : "") + `<p class="muted small">${escapeHtml(r.warnings && r.warnings.some((w) => /^Ефект/.test(w)) ? "Ефекти, які нове ядро вже вміє, порівнюються разом зі звуком; ті, що перелічені вище, у цьому порівнянні вимкнені з обох боків." : "Усі ефекти проєкту враховано в порівнянні.")}</p>`;
  } catch (e) {
    out.textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}
async function nativeRenderAll(progress) {
  await loadInstrumentBuffers();
  const SR = 44100, end = arrEnd(), plan = nativePlan(0, end);
  plan.buffer_rate = SR;
  plan.tail = 4;
  progress("Новим ядром: готую схеми звуку…", 0.05);
  nativeVoices(plan, S.audio.ibuf, SR);
  const scSources = new Set();
  for (const t of tracksAll()) for (const f of mt(t.id).fx || []) if (f.type === "duck" && f.on && f.params.source) scSources.add(f.params.source);
  const list = tracksAll().slice().sort((a, b) => (scSources.has(b.id) ? 1 : 0) - (scSources.has(a.id) ? 1 : 0));
  const names = {};
  list.forEach((t, i) => { names[t.id] = `${String(i + 1).padStart(2, "0")} ${t.name}${modeOf(t) === "midi" ? " (instrument)" : ""}`; });
  const busNames = Object.fromEntries((S.mix.buses || []).map((b) => [b.id, b.name]));
  progress("Новим ядром: рендерю всі доріжки, шини й Master…", 0.15);
  const r = await api.post(`/api/project/${S.pid}/native/export`, { plan, names, bus_names: busNames, sr: SR });
  if (r && r.ok && r.peak_fix_db > 0) toast(`Мікс був перевантажений (+${r.peak_fix_db.toFixed(1)} дБ) — гучність зменшено, щоб не було спотворень. Порада: додайте Лімітер на Master.`);
  if (r && r.ok) progress("Новим ядром: готово", 0.95);
  return r;
}
const _natRenderAllWeb = renderAll;
renderAll = async function (progress) {
  if (UIP.nativeExport && await nativeAvailable()) {
    let why = "";
    try {
      const r = await nativeRenderAll(progress);
      if (r && r.ok) return null;
      why = r && r.warnings && r.warnings.length ? r.warnings.slice(0, 2).join("; ") : r && r.error || "";
    } catch (e) {
      why = e.message;
    }
    toast(why ? `Нове ядро цей проєкт поки не відтворить точно (${why}) — рендерю звичним способом.` : "Нове ядро не впоралося — рендерю звичним способом.");
  }
  return _natRenderAllWeb(progress);
};
const _natExportBtn = document.getElementById("export-btn");
if (_natExportBtn) _natExportBtn.addEventListener("click", async () => {
  if (!await nativeAvailable()) return;
  const body = document.getElementById("ex-body");
  if (!body || body.querySelector(".nat-check")) return;
  const box = document.createElement("details");
  box.className = "ex-sec nat-check";
  box.innerHTML = `<summary><b>Нативне ядро</b> <span class="muted small">— експериментально</span></summary><p class="muted small">Порівнює звук MIDI-партій та аудіокліпів цього проєкту з новим швидким ядром рендеру.</p><button class="btn ghost sm">Перевірити на цьому проєкті</button><div class="nat-out small"></div>`;
  box.querySelector("button").onclick = () => nativeCheck(box);
  const act = body.querySelector(".ex-actions");
  body.insertBefore(box, act);
  const opt = document.createElement("label");
  opt.className = "ex-opt nat-exp";
  opt.innerHTML = `<input type="checkbox" ${UIP.nativeExport ? "checked" : ""}> <span><b>Рендерити новим швидким ядром</b> <span class="muted small">— експериментально</span> — доріжки, шини й мікс рахує нове ядро, у кілька разів швидше. Якщо в проєкті є те, чого ядро ще не вміє, програма сама зробить рендер звичним способом і скаже чому.</span>`;
  opt.querySelector("input").onchange = (e) => { UIP.nativeExport = e.target.checked; saveUI(); };
  box.insertBefore(opt, box.querySelector("button"));
  const q = document.createElement("label");
  q.className = "ex-opt nat-quick";
  q.innerHTML = `<input type="checkbox" ${UIP.nativeQuick !== false ? "checked" : ""}> <span><b>${tr("Перевірки й доводку рахувати новим ядром")}</b> — ${tr("вирівнювання гучності, «Прослухати й покращити» і зведення під жанр слухають проєкт у 2–4 рази швидше. Якщо ядро чогось не вміє, програма сама переходить на звичний спосіб.")}</span>`;
  q.querySelector("input").onchange = (e) => { UIP.nativeQuick = e.target.checked; saveUI(); };
  box.insertBefore(q, box.querySelector("button"));
});
async function nativeFreeze(ids) {
  await loadInstrumentBuffers();
  const A = ensureCtx(), SR = A.ctx.sampleRate;
  const plan = nativePlan(0, arrEnd());
  plan.tail = 2;
  const want = new Set(ids);
  for (const t of tracksAll()) if (want.has(t.id)) for (const f of mt(t.id).fx || []) if (f.type === "duck" && f.on && f.params.source) want.add(f.params.source);
  plan.tracks = plan.tracks.filter((t) => want.has(t.id)).map((t) => ({ ...t, mute: false, solo: false }));
  if (!plan.tracks.length) return { ok: false, error: tr("Немає що заморожувати: у вибраних доріжках немає нот чи кліпів.") };
  nativeVoices(plan, A.ibuf, SR);
  const r = await api.post(`/api/project/${S.pid}/native/freeze`, { plan, sr: SR });
  if (!r || !r.ok) return r || { ok: false };
  let n = 0;
  for (const [id, name] of Object.entries(r.tracks || {})) {
    if (!ids.includes(id)) continue;
    S.frozen[id] = await fetchBuffer(A.ctx, `/api/project/${S.pid}/native/freeze/${encodeURIComponent(name)}`);
    n++;
  }
  stopPlay();
  rebuildStrips();
  renderHeads();
  renderDock();
  return { ...r, frozen: n };
}
const _natFreezeWeb = freezeTrack;
freezeTrack = async function (t, quiet) {
  if (UIP.nativeFreeze !== false && await nativeAvailable()) {
    let why = "";
    try {
      const r = await nativeFreeze([t.id]);
      if (r && r.ok && r.frozen) return quiet ? null : toast(`«${t.name}» ${tr("заморожено новим ядром: інструмент і ефекти більше не навантажують процесор під час відтворення. Щоб змінити — «Розморозити».")}`);
      why = r && r.warnings && r.warnings.length ? r.warnings.slice(0, 2).join("; ") : r && r.error || "";
    } catch (e) {
      why = e.message;
    }
    if (why && !quiet) toast(`${tr("Нове ядро цю доріжку поки не відтворить точно")} (${why}) — ${tr("заморожую звичним способом.")}`);
  }
  return _natFreezeWeb(t, quiet);
};
async function nativeFreezeAll() {
  if (!S.B) return;
  const ids = tracksAll().filter((t) => !(S.frozen && S.frozen[t.id])).map((t) => t.id);
  if (!ids.length) return toast(tr("Усі доріжки вже заморожено."));
  if (!await nativeAvailable()) return toast(tr("Нове ядро не встановлено — заморожуйте доріжки по одній через меню ⋯."), true);
  toast(tr("Заморожую всі доріжки новим ядром…"));
  const t0 = performance.now();
  try {
    const r = await nativeFreeze(ids);
    if (r && r.ok) return toast(`${tr("Заморожено доріжок")}: ${r.frozen} ${tr("за")} ${((performance.now() - t0) / 1000).toFixed(1)} ${tr("с. Під час відтворення процесор рахує лише гучність, панораму й шини. Зміни нот чи ефектів не чутно, доки доріжку не розморожено.")}`);
    toast(`${tr("Нове ядро цей проєкт поки не відтворить точно")}: ${(r && (r.warnings || []).slice(0, 2).join("; ")) || (r && r.error) || ""}`, true);
  } catch (e) {
    toast(e.message, true);
  }
}
function nativeUnfreezeAll() {
  if (!S.frozen || !Object.keys(S.frozen).length) return toast(tr("Заморожених доріжок немає."));
  S.frozen = {};
  stopPlay();
  rebuildStrips();
  renderHeads();
  renderDock();
  toast(tr("Усі доріжки розморожено."));
}
(function nativeFreezeMenu() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([null, [tr("Заморозити всі доріжки (менше навантаження)"), needProject(nativeFreezeAll)], [tr("Розморозити всі доріжки"), needProject(nativeUnfreezeAll)]]);
})();
const NATP = { on: false, pending: false, gen: 0, beat0: 0, t0: 0, sent: null, sig: "", dirty: false, dirtyAt: 0, poll: 0, polling: false, under: 0, warned: false, skip: "", avail: null };
async function natPlayAvailable() {
  if (NATP.avail != null) return NATP.avail;
  try {
    NATP.avail = !!(await api.get("/api/native/play/status")).available;
  } catch (e) {
    NATP.avail = false;
  }
  return NATP.avail;
}
function natRate() {
  const r = +((UIP.audio || {}).rate || 0);
  return r >= 8000 ? r : 48000;
}
function natMixSnap() {
  const tracks = {};
  for (const t of tracksAll()) {
    const m = mt(t.id);
    tracks[t.id] = { id: t.id, vol: m.vol || 0, pan: m.pan || 0, mute: !!m.mute, solo: !!m.solo };
  }
  return { tracks, master: S.mix.master.vol || 0 };
}
function natHeavySig(plan) {
  return JSON.stringify({ ...plan, buffer_rate: 0, master: { ...plan.master, vol: 0 }, tracks: plan.tracks.map((t) => ({ ...t, vol: 0, pan: 0, mute: false, solo: false })) });
}
function natUiPlaying(on) {
  $("#t-play").classList.toggle("on", on);
  $("#play-ico").innerHTML = on ? '<path d="M6 4h4v16H6zM14 4h4v16h-4z" fill="currentColor"/>' : '<path d="M7 4l13 8-13 8z" fill="currentColor"/>';
}
function natWanted() {
  return !!(UIP.nativePlay && S.B && !S.metro && !(typeof REC !== "undefined" && REC.open));
}
async function nativePlayStart() {
  const gen = ++NATP.gen;
  NATP.on = true;
  NATP.pending = true;
  S.startBeat = S.playBeat;
  S.playing = true;
  natUiPlaying(true);
  requestAnimationFrame(tick);
  let why = "", sig = "";
  try {
    if (!await natPlayAvailable()) throw new Error(tr("нативний програвач не встановлено"));
    await loadInstrumentBuffers();
    const A = ensureCtx(), SR = natRate();
    const plan = nativePlan(0, arrEnd());
    plan.buffer_rate = SR;
    sig = natHeavySig(plan);
    if (NATP.skip === S.pid + sig) throw null;
    nativeVoices(plan, A.ibuf, SR);
    const r = await api.post(`/api/project/${S.pid}/native/play`, { plan, from: S.playBeat, sr: SR });
    if (gen !== NATP.gen) return;
    if (!r || !r.ok) {
      NATP.skip = S.pid + sig;
      throw new Error(r && r.warnings && r.warnings.length ? r.warnings.slice(0, 2).join("; ") : r && r.error || "");
    }
    NATP.pending = false;
    NATP.sig = sig;
    NATP.beat0 = S.playBeat;
    NATP.t0 = performance.now();
    NATP.sent = natMixSnap();
    NATP.dirty = false;
    NATP.under = 0;
    clearInterval(NATP.poll);
    NATP.poll = setInterval(natPoll, 100);
    return;
  } catch (e) {
    why = e && e.message || "";
  }
  if (gen !== NATP.gen) return;
  NATP.on = false;
  NATP.pending = false;
  S.playing = false;
  if (why) toast(`${tr("Нове ядро цей проєкт поки не відтворить точно")} (${why}) — ${tr("граю звичним способом.")}`);
  _natPlayWeb();
}
function natSync() {
  const snap = natMixSnap(), prev = NATP.sent || { tracks: {}, master: null }, tracks = [];
  for (const [id, m] of Object.entries(snap.tracks)) {
    const o = prev.tracks[id];
    if (!o || o.vol !== m.vol || o.pan !== m.pan || o.mute !== m.mute || o.solo !== m.solo) tracks.push(m);
  }
  const master = snap.master !== prev.master ? snap.master : null;
  if (tracks.length || master != null) {
    NATP.sent = snap;
    api.post("/api/native/play/mix", { tracks, master }).catch(() => {});
  }
  if (NATP.dirty && performance.now() - NATP.dirtyAt > 300) {
    NATP.dirty = false;
    if (natHeavySig(nativePlan(0, arrEnd())) !== NATP.sig) seek(curBeat());
  }
}
async function natPoll() {
  if (!NATP.on || NATP.pending || NATP.polling) return;
  NATP.polling = true;
  const gen = NATP.gen;
  try {
    natSync();
    if (!NATP.on || gen !== NATP.gen) return;
    const st = await api.get("/api/native/play/status");
    if (!NATP.on || gen !== NATP.gen) return;
    if (st.ended) {
      stopPlay();
      S.playBeat = 0;
      draw();
      updatePos();
      return;
    }
    if (!st.playing) {
      stopPlay();
      toast(tr("Нативний програвач зупинився. Вимкніть «Відтворювати новим ядром» у налаштуваннях аудіо, якщо це повторюється."), true);
      return;
    }
    NATP.levels = st.levels || null;
    if (typeof st.beat === "number") {
      const now = performance.now(), est = NATP.beat0 + (now - NATP.t0) / 1000 / period();
      NATP.beat0 = Math.abs(st.beat - est) > 0.5 ? st.beat : est + (st.beat - est) * 0.3;
      NATP.t0 = now;
    }
    if ((st.underruns || 0) > NATP.under) {
      NATP.under = st.underruns;
      if (!NATP.warned && NATP.under >= 3) {
        NATP.warned = true;
        toast(tr("Новому ядру забракло швидкості — могли бути чутні тріски. Закрийте важкі програми або вимкніть «Відтворювати новим ядром»."), true);
      }
    }
  } catch (e) {
  } finally {
    NATP.polling = false;
  }
}
const _natPlayWeb = play;
play = function () {
  if (NATP.on) return;
  if (!natWanted()) return _natPlayWeb();
  nativePlayStart();
};
const _natStopWeb = stopPlay;
stopPlay = function () {
  if (NATP.on) {
    NATP.on = false;
    NATP.pending = false;
    NATP.gen++;
    clearInterval(NATP.poll);
    api.post("/api/native/play/stop", {}).catch(() => {});
    S.playing = false;
    natUiPlaying(false);
  }
  return _natStopWeb();
};
const _natCurBeat = curBeat;
curBeat = function () {
  if (NATP.on) return NATP.pending ? S.playBeat : NATP.beat0 + (performance.now() - NATP.t0) / 1000 / period();
  return _natCurBeat();
};
const _natSaveMix = saveMix;
saveMix = function () {
  if (NATP.on) {
    NATP.dirty = true;
    NATP.dirtyAt = performance.now();
  }
  return _natSaveMix();
};
const NATQ = { off: false, used: 0, why: "" };
async function nativeQuick(masterFx, from, to, pick, opts = {}) {
  await loadInstrumentBuffers();
  const A = ensureCtx(), SR = opts.sr || A.ctx.sampleRate, end = to ?? arrEnd();
  const plan = nativePlan(from, end);
  if (opts.solo) {
    const t = plan.tracks.find((x) => x.id === opts.solo);
    if (!t) return null;
    plan.tracks = [Object.assign(t, { vol: 0, pan: 0, mute: false, solo: false, auto: {}, sends: {}, out: "" })];
    plan.buses = [];
    plan.master = { vol: 0, fx: [] };
  } else {
    plan.master.fx = nativeFxList(masterFx || []);
    if (pick) {
      const keep = new Set(tracksAll().filter((t) => pick(t)).map((t) => t.id));
      if (plan.tracks.some((t) => keep.has(t.id) && (mt(t.id).fx || []).some((f) => f.type === "duck" && f.on && !keep.has(f.params.source)))) return null;
      plan.tracks = plan.tracks.filter((t) => keep.has(t.id));
    }
  }
  if (plan.tracks.some((t) => t.audio)) return null;
  nativeVoices(plan, A.ibuf, SR);
  if (plan.tracks.some((t) => t.voice_failed)) return null;
  const r = await fetch(`/api/project/${S.pid}/native/quick`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ plan, sr: SR }) });
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    NATQ.why = (j.warnings || [j.error || r.status]).join("; ");
    return null;
  }
  const ab = await r.arrayBuffer();
  const buf = await new OfflineAudioContext(2, 1, SR).decodeAudioData(ab);
  NATQ.used++;
  return buf;
}
function natQuickOn() {
  return UIP.nativeQuick !== false && !NATQ.off && !!S.pid;
}
const NATC = { map: new Map(), max: 40, hits: 0, live: 0, wait: [] };
async function natSlot(fn) {
  const cap = Math.max(1, Math.min(4, Math.floor((navigator.hardwareConcurrency || 4) / 2)));
  while (NATC.live >= cap) await new Promise((r) => NATC.wait.push(r));
  NATC.live++;
  try {
    return await fn();
  } finally {
    NATC.live--;
    const n = NATC.wait.shift();
    if (n) n();
  }
}
function natScaled(buf, k) {
  if (Math.abs(k - 1) < 1e-6) return buf;
  const out = new AudioBuffer({ numberOfChannels: buf.numberOfChannels, length: buf.length, sampleRate: buf.sampleRate });
  for (let c = 0; c < buf.numberOfChannels; c++) {
    const a = buf.getChannelData(c), b = out.getChannelData(c);
    for (let i = 0; i < a.length; i++) b[i] = a[i] * k;
  }
  return out;
}
const NAT_LINEAR = new Set(["reverb", "delay", "eq", "filter", "stereo"]);
function natQuickKey(masterFx, from, to, pick) {
  const plan = nativePlan(from, to ?? arrEnd());
  plan.master.fx = nativeFxList(masterFx || []);
  if (pick) {
    const keep = new Set(tracksAll().filter((t) => pick(t)).map((t) => t.id));
    plan.tracks = plan.tracks.filter((t) => keep.has(t.id));
  }
  let gain = 1;
  const one = plan.tracks.length === 1 ? plan.tracks[0] : null;
  if (one && !plan.master.fx.length && (plan.buses || []).every((b) => (b.fx || []).every((f) => f.on === false || NAT_LINEAR.has(f.type)))) {
    gain = Math.pow(10, ((one.vol || 0) + (plan.master.vol || 0)) / 20);
    one.vol = 0;
    plan.master.vol = 0;
  }
  return { key: `${S.pid}|${S.audio && S.audio.ctx ? S.audio.ctx.sampleRate : 0}|${S.audio && S.audio.ibuf ? S.audio.ibuf.size : 0}|${JSON.stringify(plan)}`, gain };
}
async function natCached(k, fn) {
  let hit = NATC.map.get(k.key);
  if (hit) {
    NATC.hits++;
    NATC.map.delete(k.key);
    NATC.map.set(k.key, hit);
  } else {
    hit = { gain: k.gain, job: natSlot(fn) };
    NATC.map.set(k.key, hit);
    hit.job.catch(() => NATC.map.delete(k.key));
    while (NATC.map.size > NATC.max) NATC.map.delete(NATC.map.keys().next().value);
  }
  return natScaled(await hit.job, k.gain / hit.gain);
}
const _natMixQuickWeb = renderMixQuick;
renderMixQuick = async function (masterFx, from = 0, to = null, pick = null) {
  await loadInstrumentBuffers();
  if (tracksAll().some((t) => t.has_audio)) return natMixQuick(masterFx, from, to, pick);
  return natCached(natQuickKey(masterFx, from, to, pick), () => natMixQuick(masterFx, from, to, pick));
};
async function natMixQuick(masterFx, from, to, pick) {
  if (natQuickOn() && await nativeAvailable()) {
    try {
      const b = await nativeQuick(masterFx, from, to, pick);
      if (b) return b;
    } catch (e) {
      NATQ.off = true;
      NATQ.why = e.message;
    }
  }
  return _natMixQuickWeb(masterFx, from, to, pick);
}
const _natTrackQuickWeb = renderTrackQuick;
renderTrackQuick = async function (t, from, end) {
  await loadInstrumentBuffers();
  if (t.has_audio) return natTrackQuick(t, from, end);
  const plan = nativePlan(from, end), me = plan.tracks.find((x) => x.id === t.id);
  if (!me) return natTrackQuick(t, from, end);
  return natCached({ key: `solo|${S.pid}|${S.audio && S.audio.ibuf ? S.audio.ibuf.size : 0}|${from}|${end}|${JSON.stringify([me.inst, me.notes, me.fx])}`, gain: 1 }, () => natTrackQuick(t, from, end));
};
async function natTrackQuick(t, from, end) {
  if (natQuickOn() && await nativeAvailable()) {
    try {
      const b = await nativeQuick([], from, end, null, { solo: t.id, sr: 22050 });
      if (b) return b;
    } catch (e) {
      NATQ.off = true;
      NATQ.why = e.message;
    }
  }
  return _natTrackQuickWeb(t, from, end);
}
const _natLighten = arrLighten;
arrLighten = async function (prog) {
  if (S.mix && UIP.nativeFreeze !== false && await nativeAvailable()) {
    const ids = tracksAll().filter((t) => { const m = mt(t.id); return m && !m.mute && m.inst && m.inst.type === "synth" && !(S.frozen && S.frozen[t.id]); }).map((t) => t.id);
    if (ids.length) {
      if (prog) prog(0.2);
      const r = await nativeFreeze(ids).catch(() => null);
      if (r && r.ok && r.frozen === ids.length) return;
    }
  }
  return _natLighten(prog);
};
