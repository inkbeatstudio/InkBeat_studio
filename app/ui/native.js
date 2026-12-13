"use strict";
const NATIVE = { status: null, fx: ["eq", "filter", "drive", "delay", "reverb", "comp", "limiter", "gate", "deess", "dyneq", "transient", "duck", "mbcomp", "stereo", "chorus", "pitchfx", "tremolo", "lofi"] };
function nativeFxList(list) {
  return (list || []).map((f) => ({ type: f.type, on: f.on !== false, params: JSON.parse(JSON.stringify(f.params || {})) }));
}
function nativeFxOnly(list) {
  return (list || []).filter((f) => NATIVE.fx.includes(f.type));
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
  const env = { bpm: plan.bpm || 60 / P };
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
    const hasInst = m.mode !== "audio" && m.inst && ["synth", "multi", "drums"].includes(m.inst.type);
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
    const inst = m.inst.type === "drums" && m.inst.kit !== "808" ? Object.assign({}, m.inst, { kit: "acoustic", pads: Object.fromEntries(Object.entries(m.inst.pads || {}).map(([k, p]) => [k, Object.assign({}, p, { sample: null })])) }) : m.inst;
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
const _natExportBtn = document.getElementById("export-btn");
if (_natExportBtn) _natExportBtn.addEventListener("click", async () => {
  if (!await nativeAvailable()) return;
  const body = document.getElementById("ex-body");
  if (!body || body.querySelector(".nat-check")) return;
  const box = document.createElement("details");
  box.className = "ex-sec nat-check";
  box.innerHTML = `<summary><b>Нативне ядро</b> <span class="muted small">— експериментально</span></summary><p class="muted small">Порівнює звук MIDI-партій та аудіокліпів цього проєкту з новим швидким ядром рендеру. На експорт не впливає.</p><button class="btn ghost sm">Перевірити на цьому проєкті</button><div class="nat-out small"></div>`;
  box.querySelector("button").onclick = () => nativeCheck(box);
  const act = body.querySelector(".ex-actions");
  body.insertBefore(box, act);
});
