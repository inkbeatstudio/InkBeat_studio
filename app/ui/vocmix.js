"use strict";
function vmStyle() {
  const p = (S.B && S.B.project) || {};
  const txt = `${p.genre_name || ""} ${p.genre || ""} ${p.title || ""}`.toLowerCase();
  if (/реп|трап|дрил|фонк|rap|trap|drill|phonk|хіп|hip/.test(txt)) return { chain: "Реп-вокал", rel: 2, comp: "Вокал: щільно (реп)" };
  if (/балад|кіно|ембієнт|чил|lo-?fi|лоу|ballad|cine|ambient|chill/.test(txt)) return { chain: "Ефірний вокал", rel: 0, comp: "Вокал: м'яко" };
  return { chain: "Поп-вокал", rel: 1, comp: "Вокал: м'яко" };
}
function vmVoiceHigh() {
  const g = typeof guideTrack === "function" ? guideTrack() : null;
  if (!g) return null;
  const ps = arranged(g).map((n) => n[2]).sort((a, b) => a - b);
  return ps.length ? ps[Math.floor(ps.length / 2)] >= 62 : null;
}
function vmTargets() {
  const sel = S.sel && findT(S.sel);
  const comp = typeof compGroup === "function" ? compGroup() : [];
  if (sel && comp.includes(sel.id)) return comp.map(findT).filter(Boolean);
  if (sel && (sel.recorded || sel.kind === "vocals") && sel.has_audio) return [sel];
  if (comp.length) return comp.map(findT).filter(Boolean);
  const rec = tracksAll().filter((t) => t.recorded && t.has_audio && !mt(t.id).mute);
  if (rec.length) return [rec[rec.length - 1]];
  const v = tracksAll().find((t) => t.kind === "vocals" && t.has_audio);
  return v ? [v] : [];
}
function vmRange(ts) {
  const P = period();
  let a = 1e9, b = 0;
  for (const t of ts) for (const c of mt(t.id).clips || []) if (!c.mute) { a = Math.min(a, c.start); b = Math.max(b, c.start + c.dur / P); }
  if (a >= b) return [0, Math.min(arrEnd(), 64)];
  const span = Math.min(b - a, 50 / P);
  const mid = (a + b) / 2;
  return [Math.max(a, mid - span / 2), Math.min(b, mid + span / 2)];
}
const VM_TUNE = { rap: { speed: 18, amount: 0.92, human: 6 }, pop: { speed: 32, amount: 0.95, human: 9 }, soft: { speed: 75, amount: 0.75, human: 18 }, talk: { speed: 60, amount: 0.45, human: 22 } };
function vmPitch(x, sr) {
  const lo = Math.floor(sr / 520), hi = Math.floor(sr / 75), n = x.length - hi;
  let e = 0;
  for (let i = 0; i < n; i++) e += x[i] * x[i];
  if (e < 1e-6) return 0;
  const r = new Float64Array(hi + 2);
  let top = 0;
  for (let k = lo - 1; k <= hi; k++) {
    let s = 0, b = 0;
    for (let i = 0; i < n; i++) { s += x[i] * x[i + k]; b += x[i + k] * x[i + k]; }
    r[k] = s / Math.sqrt(e * b + 1e-12);
    if (k >= lo && r[k] > top) top = r[k];
  }
  if (top < 0.6) return 0;
  for (let k = lo; k < hi; k++) if (r[k] > 0.88 * top && r[k] >= r[k - 1] && r[k] >= r[k + 1]) return sr / k;
  return 0;
}
function vmListen(buf) {
  const sr = buf.sampleRate, a = buf.getChannelData(0), b = buf.numberOfChannels > 1 ? buf.getChannelData(1) : a, hop = Math.round(sr / 100), nf = Math.floor(a.length / hop);
  const db = new Float32Array(nf);
  for (let f = 0; f < nf; f++) {
    let s = 0;
    for (let i = f * hop; i < (f + 1) * hop; i++) { const v = (a[i] + b[i]) * 0.5; s += v * v; }
    db[f] = 10 * Math.log10(s / hop + 1e-12);
  }
  const live = Array.from(db).filter((v) => v > -90).sort((x, y) => x - y);
  if (live.length < 40) return null;
  const q = (p) => live[Math.min(live.length - 1, Math.floor(p * live.length))];
  const top = q(0.95), loud = live.filter((v) => v > top - 18), level = loud[Math.floor(loud.length * 0.6)], floor = q(0.06);
  const dec = Math.max(1, Math.floor(sr / 11025)), sd = sr / dec, w = Math.floor(0.045 * sd), f0 = [];
  const step = Math.max(2, Math.floor(nf / 1500));
  for (let f = 0; f + 6 < nf; f += step) {
    if (db[f] < level - 14) { f0.push(0); continue; }
    const x = new Float32Array(w);
    for (let i = 0; i < w; i++) { let s = 0; for (let k = 0; k < dec; k++) { const j = f * hop + i * dec + k; s += j < a.length ? a[j] + b[j] : 0; } x[i] = s / (2 * dec); }
    f0.push(vmPitch(x, sd));
  }
  const v = f0.filter((x) => x > 0), sorted = v.slice().sort((x, y) => x - y);
  let still = 0, pairs = 0;
  for (let i = 1; i < f0.length; i++) if (f0[i] && f0[i - 1]) { pairs++; if (Math.abs(12 * Math.log2(f0[i] / f0[i - 1])) < 0.35 * Math.max(1, step / 2)) still++; }
  const phr = [];
  let on = -1, last = -1;
  for (let f = 0; f < nf; f++) if (db[f] > Math.max(level - 22, floor + 8)) { if (on < 0) on = f; last = f; } else if (on >= 0 && f - last > 30) { if (last - on > 12) phr.push([on / 100, (last + 1) / 100]); on = -1; }
  if (on >= 0 && last - on > 12) phr.push([on / 100, (last + 1) / 100]);
  return { level, floor, f0: sorted.length ? sorted[Math.floor(sorted.length / 2)] : 0, sung: pairs ? still / pairs : 0, voiced: f0.length ? v.length / f0.length : 0, phrases: phr };
}
function vmCut(t, spans) {
  const P = period(), out = [];
  for (const c of mt(t.id).clips || []) {
    if (c.mute) continue;
    const end = c.start + c.dur / P;
    for (const [a, b] of spans) {
      const x = Math.max(a, c.start), y = Math.min(b, end);
      if (y - x < 0.1) continue;
      out.push({ ...JSON.parse(JSON.stringify(c)), id: uid("c"), start: x, src: (c.src || 0) + (x - c.start) * P, dur: (y - x) * P, fi: 0.02, fo: 0.04 });
    }
  }
  return out;
}
function vmDrop(ids) {
  const gone = (S.mix.clones || []).filter((c) => c.auto && ids.has(c.of));
  for (const c of gone) delete S.mix.tracks[c.id];
  S.mix.clones = (S.mix.clones || []).filter((c) => !gone.includes(c));
  if (gone.length) _tracksKey = "";
}
function vmClone(t, kind, name, clips, over) {
  const id = uid(baseId(t) + "__c");
  S.mix.clones.push({ id, of: baseId(t), name: `${t.name} · ${name}`, color: t.color, auto: kind });
  S.mix.tracks[id] = Object.assign(Plugins.clone(mt(t.id)), { clips, solo: false, mute: false, auto: {}, sends: {} }, over);
  return id;
}
function vmFx(type, preset, over) {
  const f = Plugins.newFx(type, preset || null);
  if (over) Object.assign(f.params, over);
  return f;
}
function vmChorus() {
  const list = typeof secList === "function" ? secList() || [] : [];
  return list.filter((s) => /chorus|drop|hook/.test(s.kind || "") || /приспів|хук|chorus|hook/i.test(s.name_ua || s.name || "")).map((s) => [s.start, s.end]);
}
function vmChain(st, L, prof) {
  const rap = st.chain === "Реп-вокал", soft = st.chain === "Ефірний вокал";
  const mode = L.sung < 0.45 || L.voiced < 0.3 ? "talk" : rap ? "rap" : soft ? "soft" : "pop";
  const f0 = L.f0 || 160, high = f0 >= 190;
  const out = [];
  if (L.floor > L.level - 48 && L.floor < L.level - 16) out.push(vmFx("gate", "Вокал: паузи", { threshold: Math.round(Math.min(L.level - 16, L.floor + 7)), range: 14, hold: 140, release: 260 }));
  out.push(vmFx("tune", "Поп: щільно", VM_TUNE[mode]));
  const eq = vmFx("eq", "Чистий вокал"), B = eq.params.bands, lim = (v, a, b) => Math.round(Math.max(a, Math.min(b, v)) * 2) / 2;
  B[0] = { ...B[0], on: true, f: Math.round(Math.max(75, Math.min(160, f0 * 0.68))) };
  B[2].g = lim(-3 - ((prof.lowmid ?? prof.bass ?? -8) + 8) * 0.4, -6, -1.5);
  B[4].g = lim(2.5 - ((prof.high ?? -14) + 14) * 0.35, 0, 5);
  out.push(eq);
  out.push(vmFx("deess", high ? "Жіночий вокал" : "Чоловічий вокал", { threshold: Math.round(L.level - (prof.high > -11 ? 14 : 9)) }));
  out.push(vmFx("comp", "Вокал: щільно (реп)", { threshold: Math.round(L.level + 1), ratio: 4, knee: 4, attack: 2, release: 60, makeup: 0 }));
  out.push(vmFx("comp", st.comp, { threshold: Math.round(L.level - (rap ? 10 : 7)), ratio: rap ? 3.2 : 2.4, knee: 8, attack: rap ? 8 : 14, release: rap ? 110 : 170, makeup: rap ? 5 : 3.5 }));
  if (!soft) out.push(vmFx("drive", "Вокал: тепло"));
  return { fx: out, mode, high };
}
function vmSpace(m, st, fx) {
  const bus = new Set((S.mix.buses || []).map((b) => b.id)), rap = st.chain === "Реп-вокал", soft = st.chain === "Ефірний вокал";
  if (bus.has("bus_rev")) m.sends = { ...(m.sends || {}), bus_rev: soft ? -12 : rap ? -20 : -15, ...(bus.has("bus_dly") ? { bus_dly: soft ? -20 : rap ? -24 : -21 } : {}) };
  else fx.push(vmFx("delay", rap ? "Слеп-бек" : "Вокал 1/8."), vmFx("reverb", rap ? "Кімната" : soft ? "Зал" : "Плейт (вокал)"));
}
function vmExtras(t, L, from, high, st) {
  const P = period(), got = { dbl: 0, thr: 0 }, base = mt(t.id).vol || 0, hits = [], bpb = S.B.timing.bpb;
  let last = -99;
  L.phrases.forEach(([a, b], i) => {
    const nx = L.phrases[i + 1], gap = nx ? nx[0] - b : 9, end = from + b / P;
    if (gap < 0.8 || b - a < 0.5 || end - last < bpb * 2) return;
    last = end;
    hits.push([from + Math.max(a, b - 0.5) / P, end + 0.05 / P]);
  });
  const tail = vmCut(t, hits.slice(0, 40));
  const hpEq = (f, top) => { const e = vmFx("eq", null); e.params.bands[0] = { ...e.params.bands[0], on: true, f }; e.params.bands[5] = { ...e.params.bands[5], on: true, f: top }; return e; };
  if (tail.length) {
    vmClone(t, "thr", tr("відлуння фраз"), tail, { vol: base - (st.chain === "Реп-вокал" ? 9 : 10), pan: 0, fx: [hpEq(320, 5200), vmFx("delay", "Вокал 1/8.", { sync: true, div: "1/4", feedback: 0.42, pingpong: true, hp: 350, lp: 4800, mix: 1 })] });
    got.thr = tail.length;
  }
  const ch = vmChorus();
  if (ch.length) {
    const dbl = () => vmCut(t, ch);
    if (dbl().length) {
      for (const [pan, det, time] of [[-0.75, -9, 17], [0.75, 8, 26]]) vmClone(t, "dbl", pan < 0 ? tr("дабл ліворуч") : tr("дабл праворуч"), dbl(), { vol: base - 9, pan, fx: [hpEq(high ? 220 : 170, 9500), vmFx("comp", "Вокал: щільно (реп)", { threshold: Math.round(L.level - 12), ratio: 5, makeup: 4 }), vmFx("pitchfx", "Природний дабл", { detune: det, time, mix: 1 })] });
      got.dbl = 2;
    }
  }
  if (got.thr || got.dbl) _tracksKey = "";
  return got;
}
async function vocalAutoMix() {
  if (!S.B) return;
  const ts = vmTargets().filter((t) => !(S.mix.clones || []).some((c) => c.id === t.id && c.auto));
  if (!ts.length) return toast(tr("Не знайдено вокальної доріжки. Виберіть доріжку з записаним голосом."), true);
  const ids = new Set(ts.map((t) => t.id));
  const [from, to] = vmRange(ts);
  const st = vmStyle();
  const saved = JSON.stringify(S.mix);
  toast(tr("Слухаю вокал і музику…"));
  try {
    pushUndo(tr("автозведення вокалу"));
    vmDrop(new Set(ts.map((t) => baseId(t))));
    for (const t of ts) mt(t.id).fx = [];
    rebuildStrips();
    let a = 1e9, b = 0;
    for (const t of ts) for (const c of mt(t.id).clips || []) if (!c.mute) { a = Math.min(a, c.start); b = Math.max(b, c.start + c.dur / period()); }
    if (!(b > a)) [a, b] = [from, to];
    const raw = await renderMixQuick([], a, b, (x) => ids.has(x.id));
    const L = vmListen(raw);
    if (!L) throw new Error(tr("У записі майже немає звуку."));
    const prof = bandProfile(raw), C = vmChain(st, L, prof);
    for (const t of ts) {
      const m = mt(t.id), fx = C.fx.map((f) => Object.assign(Plugins.newFx(f.type, null), { params: JSON.parse(JSON.stringify(f.params)), on: true, preset: f.preset || null }));
      vmSpace(m, st, fx);
      m.fx = fx;
    }
    if (S.mix.arr && !S.mix.arr.vocalSpace && typeof arrVocalSpace === "function") arrVocalSpace(true);
    rebuildStrips();
    const voc = await renderMixQuick([], from, to, (x) => ids.has(x.id));
    const syl = S.mix.syl || {};
    const inst = await renderMixQuick([], from, to, (x) => !ids.has(x.id) && !mt(x.id).mute && !(syl[x.id] && syl[x.id].length) && !(x.kind === "vocals" && !x.recorded));
    const lv = lufsOf(voc), li = lufsOf(inst);
    let delta = 0;
    if (isFinite(lv) && isFinite(li) && li > -60 && lv > -70) {
      delta = Math.max(-18, Math.min(18, li + st.rel - lv));
      for (const t of ts) mt(t.id).vol = Math.max(-40, Math.min(10, Math.round(((mt(t.id).vol || 0) + delta) * 2) / 2));
    }
    const ex = ts.length === 1 ? vmExtras(ts[0], L, a, C.high, st) : { dbl: 0, thr: 0 };
    afterEdit(true);
    if (typeof renderDock === "function") renderDock();
    if (delta > 9) toast(tr("Запис тихий: програма сильно підсилила вокал. Наступного разу додайте «Вхід» у Вокальній студії або підсуньтеся до мікрофона."), true);
    const done = [tr(C.mode === "talk" ? "легкий автотюн для речитативу" : C.mode === "soft" ? "м'який автотюн у тональність" : "автотюн у тональність"), tr("чистка й вирівнювання гучності"), ex.thr ? `${tr("відлуння на кінцях фраз")}: ${ex.thr}` : "", ex.dbl ? tr("дабли в приспівах") : ""].filter(Boolean).join(", ");
    toast(`${tr("Вокал готовий")}: ${done}. ${tr("Скасувати — Ctrl+Z.")}`);
    return { ...L, mode: C.mode, delta, ...ex };
  } catch (e) {
    S.mix = JSON.parse(saved);
    _tracksKey = "";
    rebuildStrips();
    toast(tr("Не вдалося звести вокал") + ": " + e.message, true);
  }
}
