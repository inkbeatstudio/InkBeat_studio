"use strict";
const DOC = { busy: false, last: null };
const DOC_EQ = "Перевірка звучання";
const docDb = (p) => 10 * Math.log10(p + 1e-20);

function docArch() {
  const a = S.mix && S.mix.arr;
  return (a && a.meta && a.meta.arch) || (a && a.mixref && a.mixref.arch) || "pop";
}

function docWindow() {
  const L = arrEnd(), bpb = S.B.timing.bpb;
  const hot = (S.B.sections || []).slice().sort((a, b) => (b.energy || 0) - (a.energy || 0))[0];
  if (hot && hot.end > hot.start) return [hot.start, Math.min(hot.end, hot.start + 8 * bpb, L)];
  const P = period(), span = Math.min(L, 24 / P), from = Math.max(0, L / 2 - span / 2);
  return [from, Math.min(L, from + span)];
}

function docIdx(lo, hi) {
  const out = [];
  THIRD.forEach((f, i) => { if (f >= lo && f <= hi) out.push(i); });
  return out;
}

function docSum(p, idx) {
  return idx.reduce((a, i) => a + p[i], 0);
}

function docStereo(buf) {
  const L = buf.getChannelData(0), R = buf.numberOfChannels > 1 ? buf.getChannelData(1) : L, sr = buf.sampleRate;
  const a = Math.exp(-2 * Math.PI * 150 / sr);
  let lr = 0, ll = 0, rr = 0, lm = 0, ls = 0, yl = 0, yr = 0, zl = 0, zr = 0, pk = 0;
  for (let i = 0; i < L.length; i++) {
    const l = L[i], r = R[i];
    lr += l * r; ll += l * l; rr += r * r;
    yl = (1 - a) * l + a * yl; yr = (1 - a) * r + a * yr;
    zl = (1 - a) * yl + a * zl; zr = (1 - a) * yr + a * zr;
    const m = (zl + zr) / 2, s = (zl - zr) / 2;
    lm += m * m; ls += s * s;
    const al = Math.abs(l), ar = Math.abs(r);
    if (al > pk) pk = al;
    if (ar > pk) pk = ar;
  }
  return { corr: lr / Math.sqrt(ll * rr + 1e-20), lowSide: docDb(ls) - docDb(lm), lowPow: lm / Math.max(1, L.length), peak: 20 * Math.log10(pk + 1e-9) };
}

function docWidth(buf) {
  const L = buf.getChannelData(0), R = buf.numberOfChannels > 1 ? buf.getChannelData(1) : L, sr = buf.sampleRate;
  const a = Math.exp(-2 * Math.PI * 300 / sr);
  let m1 = 0, m2 = 0, s1 = 0, s2 = 0, em = 0, es = 0;
  for (let i = 0; i < L.length; i++) {
    const m = (L[i] + R[i]) / 2, s = (L[i] - R[i]) / 2;
    m1 = (1 - a) * m + a * m1; const hm = m - m1; m2 = (1 - a) * hm + a * m2; const om = hm - m2;
    s1 = (1 - a) * s + a * s1; const hs = s - s1; s2 = (1 - a) * hs + a * s2; const os = hs - s2;
    em += om * om; es += os * os;
  }
  return docDb(es) - docDb(em);
}

const DOC_SPACE = [-26, -8];

async function docRefs(arch) {
  try {
    const r = await api.get(`/api/doctor/refs?arch=${encodeURIComponent(arch)}`);
    return r && r.target && Array.isArray(r.target.curve) && r.target.curve.length === THIRD.length ? r.target : null;
  } catch (e) { return null; }
}

function docRestore(snap) {
  S.mix = JSON.parse(snap);
  _tracksKey = "";
  _arrCache.clear();
}

async function docWide(fix, from, to, mx, refT) {
  const lo = refT ? refT.width - 4 : -19;
  const w0 = mx.st.width;
  if (!Number.isFinite(w0) || w0 >= lo) return null;
  const it = { id: "narrow", title: tr("Мікс звучить вузько"), detail: refT ? `${tr("Ваші пісні-еталони ширші")}: ${docFmt(refT.width)} ${tr("дБ сторін")}.` : tr("Майже все звучить по центру, як у моно: немає відчуття простору між інструментами."), action: tr("Акордам, падам і арпеджіо розширено стерео, підголоски й перкусію розведено ліворуч і праворуч."), unit: tr("дБ сторін відносно центру"), before: w0, status: "found", better: "up" };
  if (!fix) return it;
  const snap = JSON.stringify(S.mix);
  for (const t of tracksAll()) {
    const m = mt(t.id), role = docRole(t);
    if (!m || m.mute) continue;
    if (["pad", "chords", "arp"].includes(role)) {
      m.fx = m.fx || [];
      const st = m.fx.find((f) => f.type === "stereo");
      if (st) st.params.width = Math.max(st.params.width ?? 1, 1.4); else m.fx.push(Plugins.newFx("stereo", "Широко"));
    }
    if (["counter", "perc", "arp"].includes(role) && Math.abs(m.pan || 0) < 0.4) m.pan = (m.pan || 0) < 0 || role === "counter" ? -0.4 : 0.4;
  }
  _arrCache.clear(); _tracksKey = "";
  const mx2 = await docMix(from, to);
  if (mx2.st.width > w0 + 1.5 && mx2.st.corr >= 0.2) { it.status = "fixed"; it.after = mx2.st.width; return Object.assign(it, { mx: mx2 }); }
  docRestore(snap);
  it.status = "kept"; it.after = w0;
  return it;
}

async function docWet(from, to) {
  const bs = (S.mix.buses || []).filter((b) => (b.kind === "reverb" || b.kind === "delay") && !b.mute);
  if (!bs.length) return null;
  const full = lufsOf(await renderMixQuick([], from, to));
  bs.forEach((b) => { b.mute = true; });
  _arrCache.clear(); _tracksKey = "";
  let dry;
  try { dry = lufsOf(await renderMixQuick([], from, to)); } finally { bs.forEach((b) => { b.mute = false; }); _arrCache.clear(); _tracksKey = ""; }
  const d = Math.pow(10, full / 10) - Math.pow(10, dry / 10);
  return d > 0 ? Math.max(-40, 10 * Math.log10(d) - dry) : -40;
}

async function docSpace(fix, from, to, arch, prog) {
  const range = DOC_SPACE;
  if (prog) prog(0.82, "Слухаю простір: ревер і кімнату…");
  const w0 = await docWet(from, to);
  if (w0 == null || !Number.isFinite(w0) || (w0 >= range[0] && w0 <= range[1])) return null;
  const dry = w0 < range[0];
  const it = { id: dry ? "dry" : "wet", title: tr(dry ? "Мікс звучить сухо" : "Забагато ревербу"), detail: tr(dry ? "Інструменти звучать без простору, ніби кожен записаний окремо в коробці. Саме це часто видає штучний трек." : "Ревер і дилей розмивають мікс: удари й ноти втрачають чіткість."),
    action: tr(dry ? "Шинам «Ревер» і «Кімната» додано гучності." : "Шинам ревербу й дилею зменшено гучність."), unit: tr("дБ відлуння відносно прямого звуку"), before: w0, status: "found" };
  if (!fix) return it;
  const snap = JSON.stringify(S.mix);
  const step = dry ? Math.min(6, range[0] + 4 - w0) : -Math.min(6, w0 - range[1] + 2);
  for (const b of S.mix.buses || []) if ((b.kind === "reverb" || b.kind === "delay") && !b.mute) b.vol = +Math.max(-24, Math.min(6, (b.vol || 0) + step)).toFixed(1);
  _arrCache.clear(); _tracksKey = "";
  const w1 = await docWet(from, to);
  const d0 = dry ? range[0] - w0 : w0 - range[1], d1 = w1 == null ? d0 : dry ? Math.max(0, range[0] - w1) : Math.max(0, w1 - range[1]);
  const over = dry ? w1 > range[1] + 0.3 : w1 < range[0] - 0.3;
  if (Number.isFinite(w1) && d1 < d0 - 0.2 && !over) { it.status = "fixed"; it.after = w1; return it; }
  docRestore(snap);
  it.status = "kept"; it.after = w0;
  return it;
}

function docPhoneRatio(x) {
  const hi = docSum(x.p, docIdx(250, 1600)), lo = docSum(x.p, docIdx(30, 200));
  return lo > 0 ? docDb(hi) - docDb(lo) : 0;
}

async function docPhone(fix, from, to, tr0) {
  const b = tr0.filter((x) => x.role === "bass").sort((p, q) => q.lufs - p.lufs)[0];
  if (!b) return null;
  const r0 = docPhoneRatio(b);
  if (r0 > -15 || (b.m.fx || []).some((f) => f.type === "drive" && f.on !== false)) return null;
  const it = { id: "phone", title: tr("Бас зникне на телефоні"), detail: tr("Бас майже весь нижче 200 Гц. Маленькі динаміки телефона й ноутбука такого низу не відтворюють, тож бас там не буде чути."), action: tr("Басу додано теплу сатурацію: з'явилися обертони, які чути на будь-якому динаміку, а сам низ не змінився."), unit: tr("дБ обертонів відносно низу"), before: r0, status: "found", better: "up" };
  if (!fix) return it;
  const snap = JSON.stringify(S.mix);
  b.m.fx = b.m.fx || [];
  const at = b.m.fx.findIndex((f) => f.type === "stereo" || f.type === "duck");
  const f = Plugins.newFx("drive", "Теплий бас");
  if (at >= 0) b.m.fx.splice(at, 0, f); else b.m.fx.push(f);
  _arrCache.clear(); _tracksKey = "";
  let buf;
  try { buf = await renderTrackQuick(b.t, from, to); } catch (e) { buf = null; }
  const r1 = buf ? docPhoneRatio({ p: arrBandPow(buf) }) : r0;
  if (r1 > r0 + 3) { it.status = "fixed"; it.after = r1; return it; }
  docRestore(snap);
  it.status = "kept"; it.after = r0;
  return it;
}

function docPunch(buf) {
  const L = buf.getChannelData(0), R = buf.numberOfChannels > 1 ? buf.getChannelData(1) : L, sr = buf.sampleRate;
  const a = Math.exp(-2 * Math.PI * 120 / sr), hop = Math.max(1, Math.round(sr * 0.01));
  let y1 = 0, y2 = 0, acc = 0, n = 0;
  const fr = [];
  for (let i = 0; i < L.length; i++) {
    const x = (L[i] + R[i]) / 2;
    y1 = (1 - a) * x + a * y1; y2 = (1 - a) * y1 + a * y2;
    acc += y2 * y2;
    if (++n === hop) { fr.push(acc / hop); acc = 0; n = 0; }
  }
  if (fr.length < 20) return 0;
  const s = fr.slice().sort((p, q) => p - q);
  return docDb(s[Math.floor(s.length * 0.95)]) - docDb(s[Math.floor(s.length * 0.5)]);
}

function docRole(t) {
  const g = (S.mix.gens || []).find((x) => x.id === t.id);
  if (g && g.arr && g.arr.role) return g.arr.role;
  const k = roleKey(t);
  return k === "vocals" ? "lead" : k === "piano" || k === "guitar" || k === "backing" || k === "other" ? "chords" : k;
}

async function docTracks(from, to, prog) {
  const out = [], list = tracksAll().filter((t) => mt(t.id) && !mt(t.id).mute);
  const jobs = list.map((t) => renderTrackQuick(t, from, to).catch(() => null));
  for (const [k, t] of list.entries()) {
    if (prog) prog(k / Math.max(1, list.length));
    const buf = await jobs[k];
    if (!buf) continue;
    const l = lufsOf(buf);
    if (!(l > -65)) continue;
    const m = mt(t.id), g = Math.pow(10, (m.vol || 0) / 10);
    out.push({ t, m, role: docRole(t), lufs: l + (m.vol || 0), p: arrBandPow(buf).map((x) => x * g), st: docStereo(buf) });
  }
  return out;
}

async function docMix(from, to) {
  const buf = await renderMixQuick(S.mix.master.fx, from, to);
  const st = Object.assign(docStereo(buf), { width: docWidth(buf) }), lufs = lufsOf(buf);
  return { lufs, curve: thirdOctave(buf, 30), p: arrBandPow(buf), st, punch: docPunch(buf), plr: st.peak - lufs };
}

function docRel(curve, target) {
  const d = arrSmooth(curve.map((x, i) => x - target[i])), c = d.slice(6, 26), m = c.reduce((a, b) => a + b, 0) / c.length;
  return d.map((x) => x - m);
}

function docExcess(mx, target, lo, hi) {
  const rel = docRel(mx.curve, target), idx = docIdx(lo, hi);
  return idx.reduce((a, i) => a + rel[i], 0) / idx.length;
}

function docEq(m) {
  m.fx = m.fx || [];
  let f = m.fx.find((x) => x.type === "eq" && x.preset === DOC_EQ);
  if (!f) {
    f = Plugins.newFx("eq", null);
    f.preset = DOC_EQ;
    f.params.bands = [
      { type: "highpass", f: 30, g: 0, q: 0.71, on: false },
      { type: "peaking", f: 315, g: 0, q: 0.9, on: false },
      { type: "peaking", f: 3150, g: 0, q: 1, on: false },
    ];
    m.fx.unshift(f);
  }
  return f;
}

function docNotesFlat(t) {
  const ns = trackNotes(t);
  if (ns.length < 16) return null;
  const v = ns.map((n) => n[3]), mean = v.reduce((a, b) => a + b, 0) / v.length;
  return Math.sqrt(v.reduce((a, b) => a + (b - mean) * (b - mean), 0) / v.length);
}

function docVelShape(t) {
  const bpb = S.B.timing.bpb, ns = editableNotes(t), hats = new Set([42, 44, 46, 51, 59]);
  for (const n of ns) {
    const pos = ((n[0] % bpb) + bpb) % bpb, fr = pos - Math.floor(pos);
    let acc = Math.abs(pos) < 0.02 ? 10 : fr < 0.02 ? 5 : Math.abs(fr - 0.5) < 0.02 ? 0 : -6;
    if (t.is_drums && !hats.has(n[2])) acc = Math.round(acc / 2);
    const h = Math.sin(n[0] * 12.9898 + n[2] * 78.233) * 43758.5453, r = h - Math.floor(h);
    n[3] = Math.max(25, Math.min(127, Math.round(n[3] + acc + (r - 0.5) * 8)));
  }
}

function docSilent(t) {
  const inst = mt(t.id).inst;
  if (!inst || inst.type !== "multi" || inst.drums || !(inst.zones || []).length) return [];
  const has = (p, v) => inst.zones.some((z) => p >= z.lo && p <= z.hi && v >= (z.vlo ?? 0) && v <= (z.vhi ?? 127));
  return trackNotes(t).map((n, i) => (has(n[2], n[3]) ? -1 : i)).filter((i) => i >= 0);
}

function docFixSilent(t) {
  const inst = mt(t.id).inst, ns = editableNotes(t);
  const has = (p, v) => inst.zones.some((z) => p >= z.lo && p <= z.hi && v >= (z.vlo ?? 0) && v <= (z.vhi ?? 127));
  let n = 0;
  for (const x of ns) {
    if (has(x[2], x[3])) continue;
    for (const d of [12, -12, 24, -24]) if (x[2] + d >= 0 && x[2] + d <= 127 && has(x[2] + d, x[3])) { x[2] += d; n++; break; }
  }
  return n;
}

function docOverlaps(t, fix) {
  const ns = fix ? editableNotes(t) : trackNotes(t), by = new Map(), drop = new Set();
  ns.forEach((n) => { if (!by.has(n[2])) by.set(n[2], []); by.get(n[2]).push(n); });
  let c = 0;
  for (const list of by.values()) {
    list.sort((a, b) => a[0] - b[0]);
    let prev = null;
    for (const b of list) {
      if (prev && b[0] - prev[0] < 0.02) { c++; drop.add(b[3] > prev[3] ? prev : b); if (b[3] > prev[3]) prev = b; continue; }
      if (prev && !t.is_drums && prev[0] + prev[1] > b[0] + 1e-4) { c++; if (fix) prev[1] = Math.max(0.01, b[0] - prev[0] - 0.005); }
      prev = b;
    }
  }
  if (fix && drop.size) for (let i = ns.length - 1; i >= 0; i--) if (drop.has(ns[i])) ns.splice(i, 1);
  return c;
}

function docClusters(t, fix) {
  const ns = fix ? editableNotes(t) : trackNotes(t), groups = new Map();
  ns.forEach((n) => { const k = Math.round(n[0] * 50); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(n); });
  let c = 0;
  for (const g of groups.values()) {
    if (g.length < 3) continue;
    g.sort((a, b) => a[2] - b[2]);
    for (let i = 1; i < g.length; i++) {
      const n = g[i];
      if (n[2] >= 52 || n[2] - g[i - 1][2] > 4) continue;
      if (g.some((x) => x[2] === n[2] + 12)) continue;
      c++;
      if (fix) n[2] += 12;
    }
  }
  return c;
}

function docMidi(fix) {
  const rep = [];
  for (const t of tracksAll()) {
    const m = mt(t.id);
    if (!m || m.mute || t.has_audio && !trackNotes(t).length) continue;
    if (!trackNotes(t).length) continue;
    const role = docRole(t), name = t.name;
    const sd = docNotesFlat(t);
    if (sd !== null && sd < 3) {
      if (fix) docVelShape(t);
      const sd2 = fix ? docNotesFlat(t) : sd;
      rep.push({ tid: t.id, id: "vel", title: `«${name}»: ${tr("усі ноти однакової сили")}`, detail: tr("Однакова сила удару звучить механічно."), action: tr("Додано наголоси на сильних долях і легкі відмінності сили."), before: sd, after: sd2, unit: tr("розкид сили"), status: fix ? "fixed" : "found", better: "up" });
    }
    const sil = docSilent(t);
    if (sil.length) {
      const n = fix ? docFixSilent(t) : 0;
      rep.push({ tid: t.id, id: "silent", title: `«${name}»: ${sil.length} ${tr("нот не звучать")}`, detail: tr("Ноти лежать поза діапазоном записаних семплів інструмента."), action: tr("Ноти перенесено на октаву, де інструмент звучить."), before: sil.length, after: fix ? docSilent(t).length : sil.length, unit: tr("німих нот"), status: fix && n ? "fixed" : fix ? "kept" : "found" });
    }
    const ov = docOverlaps(t, false);
    if (ov) {
      if (fix) docOverlaps(t, true);
      rep.push({ tid: t.id, id: "overlap", title: `«${name}»: ${ov} ${tr("подвоєних або накладених нот")}`, detail: tr("Та сама нота звучить двічі одночасно: це дає фазування, клацання й зайву гучність."), action: tr("Подвоєні ноти прибрано (лишається гучніша), накладені вкорочено до початку наступної."), before: ov, after: fix ? docOverlaps(t, false) : ov, unit: tr("накладень"), status: fix ? "fixed" : "found" });
    }
    if (!t.is_drums && role !== "bass") {
      const cl = docClusters(t, false);
      if (cl) {
        if (fix) docClusters(t, true);
        rep.push({ tid: t.id, id: "cluster", title: `«${name}»: ${tr("щільні акорди внизу")}`, detail: tr("Близькі ноти нижче мі малої октави зливаються в гул."), action: tr("Верхні ноти таких акордів піднято на октаву."), before: cl, after: fix ? docClusters(t, false) : cl, unit: tr("щільних нот"), status: fix ? "fixed" : "found" });
      }
    }
  }
  if (fix) { _arrCache.clear(); _tracksKey = ""; }
  return rep;
}

async function docMidiLevel(from, to) {
  const ids = [...new Set(docMidi(false).map((x) => x.tid))], was = new Map();
  const all = async () => { const bufs = await Promise.all(ids.map((id) => renderMixQuick([], from, to, (t) => t.id === id))); return bufs.map((b) => { const l = lufsOf(b); return { l, pk: lufsOf.lastPeak }; }); };
  (await all()).forEach((x, i) => was.set(ids[i], x));
  const rep = docMidi(true), now = await all();
  for (const [i, id] of ids.entries()) {
    const a = was.get(id), b = now[i];
    if (!(a.l > -69) || !(b.l > -69)) continue;
    const g = Math.min(Math.max(-15, Math.min(15, a.l - b.l)), a.pk + 1 - b.pk);
    if (Math.abs(g) < 0.5) continue;
    const m = mt(id);
    m.vol = +Math.max(-40, Math.min(10, (m.vol || 0) + g)).toFixed(1);
  }
  _arrCache.clear(); _tracksKey = "";
  return rep;
}

async function docRun(opts = {}) {
  if (DOC.busy || !S.B || !S.mix) return null;
  DOC.busy = true;
  const fix = opts.fix !== false, prog = opts.progress || (() => {});
  try {
    if (S.playing) stopPlay();
    await loadInstrumentBuffers();
    const [from, to] = docWindow(), arch = docArch(), base = arrRefCurve(arch), R = ARG_REF[arch] || ARG_REF.pop;
    const refT = await docRefs(arch);
    const target = refT ? base.map((v, i) => 0.5 * v + 0.5 * refT.curve[i]) : base;
    if (fix) pushUndo("перевірка й покращення звучання");
    const rep = fix ? await docMidiLevel(from, to) : docMidi(false);
    prog(0.05, "Слухаю кожну партію окремо…");
    let tr0 = await docTracks(from, to, (f) => prog(0.05 + 0.3 * f, "Слухаю кожну партію окремо…"));
    prog(0.36, "Слухаю мікс…");
    let mx = await docMix(from, to);
    const first = mx;
    const steps = [];
    const step = (item, when, apply, score, o = {}) => steps.push({ item, when, apply, score, o });
    const nonBass = (x) => !["drums", "perc", "bass"].includes(x.role);
    step({ id: "mud", title: tr("Каламуть на 200–500 Гц"), detail: tr("Забагато нижньої середини: мікс звучить глухо й «картонно»."), action: tr("Найгучнішим у цій зоні партіям зменшено 315 Гц."), unit: tr("дБ понад баланс жанру") },
      () => docExcess(mx, target, 200, 500) > 2,
      () => {
        const idx = docIdx(200, 500), ex = docExcess(mx, target, 200, 500);
        const c = tr0.filter(nonBass).sort((a, b) => docSum(b.p, idx) - docSum(a.p, idx));
        const top = c.length ? docDb(docSum(c[0].p, idx)) : 0;
        c.filter((x) => docDb(docSum(x.p, idx)) > top - 6).slice(0, 3).forEach((x) => { const b = docEq(x.m).params.bands[1]; Object.assign(b, { on: true, g: +(-Math.min(4.5, ex + 0.5)).toFixed(1), f: 315 }); });
      }, (m) => docExcess(m, target, 200, 500));
    step({ id: "harsh", title: tr("Різкість на 2–5 кГц"), detail: tr("Забагато верхньої середини: від такого міксу втомлюються вуха."), action: tr("Акомпанементу, що найбільше дає цю зону, зменшено 3 кГц; мелодію не змінено."), unit: tr("дБ понад баланс жанру") },
      () => docExcess(mx, target, 2000, 5000) > 2.5,
      () => {
        const idx = docIdx(2000, 5000), ex = docExcess(mx, target, 2000, 5000);
        const c = tr0.filter((x) => x.role !== "lead" && x.role !== "bass").sort((a, b) => docSum(b.p, idx) - docSum(a.p, idx));
        c.slice(0, 2).forEach((x) => { const b = docEq(x.m).params.bands[2]; Object.assign(b, { on: true, g: +(-Math.min(4, ex)).toFixed(1), f: 3150 }); });
      }, (m) => docExcess(m, target, 2000, 5000));
    const lowIdx = docIdx(25, 100);
    const overlap = (tr) => {
      const b = tr.filter((x) => x.role === "bass" || x.role === "drums").reduce((a, x) => a + docSum(x.p, lowIdx), 0);
      const o = tr.filter(nonBass).reduce((a, x) => a + docSum(x.p, lowIdx), 0);
      return b > 0 ? docDb(o) - docDb(b) : -99;
    };
    step({ id: "lowmud", title: tr("Зайвий низ у партіях без басу"), detail: tr("Акорди, пади й мелодії заходять на територію басу й бочки."), action: tr("Цим партіям додано зріз нижче 100 Гц."), unit: tr("дБ відносно басу й бочки"), tracks: true },
      () => overlap(tr0) > -10,
      () => tr0.filter(nonBass).filter((x) => docDb(docSum(x.p, lowIdx)) > docDb(tr0.filter((y) => y.role === "bass" || y.role === "drums").reduce((a, y) => a + docSum(y.p, lowIdx), 0)) - 16)
        .forEach((x) => { const b = docEq(x.m).params.bands[0]; Object.assign(b, { on: true, f: x.role === "lead" ? 120 : 100 }); }),
      (m, tr) => overlap(tr));
    step({ id: "bassmono", title: tr("Бас і бочка не в центрі"), detail: tr("Низ у стерео розмивається й погано звучить у моно та на телефонах."), action: tr("Басу й бочці звужено стерео до моно."), unit: tr("дБ сторін на низу") },
      () => mx.st.lowSide > -14 && tr0.some((x) => (x.role === "bass" || x.role === "drums") && x.st.lowSide > -14),
      () => tr0.filter((x) => (x.role === "bass" || x.role === "drums") && x.st.lowSide > -14).forEach((x) => {
        x.m.fx = x.m.fx || [];
        const s = x.m.fx.find((f) => f.type === "stereo");
        if (s) s.params.width = Math.min(s.params.width ?? 1, x.role === "bass" ? 0 : 0.6); else x.m.fx.push(Plugins.newFx("stereo", "Моно"));
      }), (m) => m.st.lowSide);
    const bassT = tr0.find((x) => x.role === "bass"), drT = tr0.find((x) => x.role === "drums");
    step({ id: "duck", title: tr("Бас і бочка б'ються"), detail: tr("Бочка губиться під басом."), action: tr("На бас додано сайдчейн від барабанів, щоб бочка пробивалась."), unit: tr("дБ удару на низу"), better: "up" },
      () => bassT && drT && !(bassT.m.fx || []).some((f) => f.type === "duck"),
      () => { const f = Plugins.newFx("duck", "Бас під бочку"); f.params.source = drT.t.id; bassT.m.fx = bassT.m.fx || []; bassT.m.fx.push(f); },
      (m) => -m.punch, { min: 0.2 });
    const leadT = tr0.filter((x) => x.role === "lead").sort((a, b) => b.lufs - a.lufs)[0], presIdx = docIdx(1000, 4000);
    const leadGap = (m, tr) => {
      const l = tr.find((x) => leadT && x.t.id === leadT.t.id);
      if (!l) return 0;
      const lp = docSum(l.p, presIdx), rest = tr.filter((x) => x !== l).reduce((a, x) => a + docSum(x.p, presIdx), 0);
      return docDb(rest) - docDb(lp);
    };
    step({ id: "lead", title: tr("Мелодію погано чути"), detail: tr("У зоні розбірливості 1–4 кГц акомпанемент гучніший за мелодію."), action: tr("Мелодію зроблено гучнішою (не більше ніж на 3 дБ)."), unit: tr("дБ акомпанементу над мелодією"), tracks: true },
      () => leadT && leadGap(mx, tr0) > 3,
      () => { leadT.m.vol = +((leadT.m.vol || 0) + Math.min(3, leadGap(mx, tr0) - 1.5)).toFixed(1); },
      (m, tr) => leadGap(m, tr));
    step({ id: "mono", title: tr("Мікс розвалюється в моно"), detail: tr("Ліва й права сторони надто різні: на телефоні чи в колонці частина звуку зникне."), action: tr("Найширшим партіям трохи звужено стерео."), unit: tr("кореляція"), better: "up" },
      () => mx.st.corr < 0.2,
      () => tr0.forEach((x) => { const s = (x.m.fx || []).find((f) => f.type === "stereo"); if (s && (s.params.width ?? 1) > 1.2) s.params.width = 1.15; }),
      (m) => -m.st.corr, { min: 0.03 });
    step({ id: "peak", title: tr("Піки майже до 0 dBFS"), detail: tr("Лімітер пропускає короткі піки майже до нуля: після стиснення в MP3 чи на стримінгу можливі тріски."), action: tr("Стелю лімітера на Master опущено."), unit: "dBFS" },
      () => mx.st.peak > -0.6 && (S.mix.master.fx || []).some((f) => f.type === "limiter" && f.on !== false),
      () => {
        const lims = (S.mix.master.fx || []).filter((f) => f.type === "limiter" && f.on !== false), l = lims[lims.length - 1];
        l.params.ceiling = +Math.max(-6, (l.params.ceiling ?? -1) - (mx.st.peak + 1) - 0.3).toFixed(1);
      }, (m) => m.st.peak, { min: 0.3 });
    for (const s of steps) {
      if (!s.when()) continue;
      const it = Object.assign({ status: "found" }, s.item);
      const sc = (m, tr) => s.score(m, tr);
      it.before = s.item.better === "up" ? -sc(mx, tr0) : sc(mx, tr0);
      if (fix) {
        const snap = JSON.stringify(S.mix), dev0 = arrCurveDev(target, mx.curve);
        prog(0.4 + 0.45 * (steps.indexOf(s) / steps.length), `${tr("Виправляю")}: ${it.title.charAt(0).toLowerCase()}${it.title.slice(1)}`);
        s.apply();
        _arrCache.clear(); _tracksKey = "";
        const mx2 = await docMix(from, to), tr2 = s.item.tracks ? await docTracks(from, to) : tr0;
        const b = sc(mx, tr0), a = sc(mx2, tr2);
        it.after = s.item.better === "up" ? -a : a;
        if (a < b - (s.o.min ?? 0.3) && arrCurveDev(target, mx2.curve) < dev0 + 0.6) { it.status = "fixed"; mx = mx2; if (s.item.tracks) tr0 = tr2; else tr0 = await docTracks(from, to); }
        else { S.mix = JSON.parse(snap); _tracksKey = ""; _arrCache.clear(); it.status = "kept"; }
      }
      rep.push(it);
    }
    const con = opts.lite ? null : await docContrast(fix, (f, t) => prog(f, t));
    if (con) rep.push(con);
    if (con && con.status === "fixed") mx = await docMix(from, to);
    const wide = opts.lite ? null : await docWide(fix, from, to, mx, refT);
    if (wide) { if (wide.mx) mx = wide.mx; delete wide.mx; rep.push(wide); }
    const sp = opts.lite ? null : await docSpace(fix, from, to, arch, (f, t) => prog(f, t));
    if (sp) rep.push(sp);
    if (sp && sp.status === "fixed") mx = await docMix(from, to);
    const ph = opts.lite ? null : await docPhone(fix, from, to, tr0);
    if (ph) rep.push(ph);
    if (ph && ph.status === "fixed") mx = await docMix(from, to);
    const dev = arrCurveDev(target, mx.curve), loud = Math.abs(mx.lufs - R.lufs), lim = (S.mix.master.fx || []).some((f) => f.type === "limiter");
    if (dev > 3.5 || loud > 1.5 || !lim || mx.plr < 5) {
      const it = { id: "master", title: tr("Мастеринг не в балансі"), detail: `${tr("Гучність")} ${docFmt(mx.lufs)} LUFS (${tr("ціль")} ${docFmt(R.lufs)}), ${tr("запас динаміки")} ${docFmt(mx.plr)} ${tr("дБ")}, ${tr("відхилення тембру від жанру")} ${docFmt(dev)} ${tr("дБ")}.`, action: tr("Тембр і гучність Master підігнано під жанр; якщо мікс пересжатий, ціль гучності знижено."), unit: tr("дБ відхилення тембру"), before: dev, status: "found" };
      if (fix) {
        prog(0.88, it.title);
        const snap = JSON.stringify(S.mix);
        const want = mx.plr < 5 ? Math.min(R.lufs, mx.lufs - (6 - mx.plr)) : undefined;
        const r = await arrMixRef({ arch, amount: 0.6, lufs: want });
        _arrCache.clear(); _tracksKey = "";
        const mx2 = r ? await docMix(from, to) : null;
        const goal = Number.isFinite(want) ? want : R.lufs;
        const gain = mx2 ? (arrCurveDev(target, mx.curve) - arrCurveDev(target, mx2.curve)) + (Math.abs(mx.lufs - goal) - Math.abs(mx2.lufs - goal)) + (!lim ? 1 : 0) : -1;
        const ok = mx2 && gain > 0.3 && arrCurveDev(target, mx2.curve) <= dev + 0.5 && mx2.st.peak <= Math.max(mx.st.peak, -0.6) + 0.05 && mx2.plr >= Math.min(mx.plr, 6) - 0.3;
        if (ok) { it.status = "fixed"; it.after = arrCurveDev(target, mx2.curve); mx = mx2; }
        else { S.mix = JSON.parse(snap); _tracksKey = ""; _arrCache.clear(); it.status = "kept"; it.after = dev; }
      }
      rep.push(it);
    }
    prog(1, "Готово");
    const res = { at: Date.now(), fix, arch, refs: refT ? { n: refT.n, same: refT.same, titles: refT.titles } : null, items: rep, before: { lufs: first.lufs, dev: arrCurveDev(target, first.curve), corr: first.st.corr }, after: { lufs: mx.lufs, dev: arrCurveDev(target, mx.curve), corr: mx.st.corr } };
    DOC.last = res;
    S.mix.doctor = { at: res.at, fixed: rep.filter((x) => x.status === "fixed").length, found: rep.length };
    if (fix) {
      saveMix();
      afterEdit(true);
      if (typeof applyGains === "function") applyGains();
    }
    return res;
  } finally {
    DOC.busy = false;
  }
}

function docSections() {
  const meta = S.mix && S.mix.arr && S.mix.arr.meta, bpb = S.B.timing.bpb;
  const secs = (meta && meta.sections) || [];
  return secs.map((s) => ({ kind: s.kind, a: s.start_bar * bpb, b: (s.start_bar + s.bars) * bpb }));
}

function docVal(pts, x) {
  if (!pts.length) return 0;
  if (x <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (x <= pts[i][0]) { const [a, va] = pts[i - 1], [b, vb] = pts[i]; return b > a ? va + (vb - va) * (x - a) / (b - a) : vb; }
  return pts[pts.length - 1][1];
}

function docBoost(m, ranges, db) {
  m.auto = m.auto || {};
  let pts = (m.auto.vol || []).map((p) => [p[0], p[1]]);
  for (const [a, b] of ranges) {
    const v = (x) => docVal(pts, x);
    const edge = [[a - 0.01, v(a - 0.01)], [a, v(a) + db], [b - 0.01, v(b - 0.01) + db], [b, v(b)]];
    const inside = pts.filter((p) => p[0] > a && p[0] < b - 0.01).map((p) => [p[0], p[1] + db]);
    const outside = pts.filter((p) => p[0] < a - 0.01 - 1e-6 || p[0] > b + 1e-6);
    pts = outside.concat(edge, inside).sort((x, y) => x[0] - y[0]);
  }
  const out = [];
  for (const p of pts) {
    const q = [+p[0].toFixed(3), +Math.max(-40, Math.min(6, p[1])).toFixed(2)];
    if (out.length && Math.abs(out[out.length - 1][0] - q[0]) < 1e-6) out[out.length - 1] = q; else out.push(q);
  }
  m.auto.vol = out;
}

async function docContrast(fix, prog) {
  const secs = docSections();
  const verse = secs.find((s) => s.kind === "verse"), chorus = secs.find((s) => s.kind === "chorus" || s.kind === "drop");
  if (!verse || !chorus) return null;
  const bpb = S.B.timing.bpb;
  const win = (s) => { const mid = s.a + Math.max(0, (s.b - s.a) / 2 - 2 * bpb); return [mid, Math.min(s.b, mid + 4 * bpb)]; };
  const meas = async () => {
    const [va, vb] = win(verse), [ca, cb] = win(chorus);
    const [bv, bc] = await Promise.all([renderMixQuick([], va, vb), renderMixQuick([], ca, cb)]), v = lufsOf(bv), c = lufsOf(bc);
    return c - v;
  };
  if (prog) prog(0.8, "Порівнюю куплет і приспів…");
  const d0 = await meas();
  if (!Number.isFinite(d0) || d0 >= 1.2) return null;
  const it = { id: "contrast", title: tr("Приспів не виділяється"), detail: tr("Приспів звучить майже так само гучно й щільно, як куплет, тож пісня не «відкривається»."), action: tr("Усім партіям у приспівах додано гучності через автоматизацію, тихі куплети не змінено."), unit: tr("дБ різниці приспів − куплет"), before: d0, status: "found", better: "up" };
  if (!fix) return it;
  const snap = JSON.stringify(S.mix);
  const ranges = secs.filter((s) => s.kind === "chorus" || s.kind === "drop").map((s) => [s.a, s.b]);
  const add = +Math.min(3, 2 - d0).toFixed(1);
  for (const t of tracksAll()) {
    const m = mt(t.id);
    if (!m || m.mute || docRole(t) === "fx") continue;
    docBoost(m, ranges, add);
  }
  _arrCache.clear(); _tracksKey = "";
  const d1 = await meas();
  if (Number.isFinite(d1) && d1 > d0 + 0.5) { it.status = "fixed"; it.after = d1; }
  else { S.mix = JSON.parse(snap); _tracksKey = ""; _arrCache.clear(); it.status = "kept"; it.after = d0; }
  return it;
}

function docFmt(x) {
  if (x == null || !Number.isFinite(x)) return "—";
  const v = Math.abs(x) >= 10 || Number.isInteger(x) ? x.toFixed(0) : x.toFixed(1);
  return typeof LANG !== "undefined" && LANG === "en" ? v : v.replace(".", ",");
}

function docReportHtml(r) {
  if (!r.items.length) return `<p>${tr("Проблем не знайдено: баланс частот, низ, стерео, мелодія й ноти в нормі.")}</p>`;
  const st = { fixed: tr("виправлено"), kept: tr("не виправлено: зміна не покращила звук"), found: tr("знайдено") };
  return `<div class="doc-list">${r.items.map((x) => `<div class="doc-it doc-${x.status}"><div class="doc-h"><b>${escapeHtml(x.title)}</b><span class="doc-st">${st[x.status]}</span></div>
      <div class="muted small">${escapeHtml(x.detail)} ${x.action ? escapeHtml((x.status === "fixed" ? "" : tr("Виправлення") + ": ") + x.action) : ""}</div>
      ${x.before != null ? `<div class="small doc-num">${escapeHtml(x.unit || "")}: ${docFmt(x.before)}${x.after != null ? ` → ${docFmt(x.after)}` : ""}</div>` : ""}</div>`).join("")}</div>
    ${r.refs ? `<p class="small">${tr("Еталон")}: ${r.refs.n} ${tr("ваших розібраних пісень")}${r.refs.same ? ` (${tr("того самого стилю")}: ${r.refs.same})` : ""} — <span data-notr>${escapeHtml(r.refs.titles.join(", "))}</span>. ${tr("Баланс частот і ширина стерео порівнюються з ними й з жанром.")}</p>` : ""}
    <p class="muted small">${tr("Відхилення тембру від балансу жанру")}: ${docFmt(r.before.dev)} → ${docFmt(r.after.dev)} ${tr("дБ")} · ${tr("гучність")} ${docFmt(r.before.lufs)} → ${docFmt(r.after.lufs)} LUFS · ${tr("сумісність з моно")} ${docFmt(r.before.corr)} → ${docFmt(r.after.corr)}. ${r.fix ? tr("Усе скасовується одним Ctrl+Z.") : ""}</p>`;
}

function openDoctor() {
  if (!S.B || !S.mix) return toast(tr("Спершу відкрийте проєкт."), true);
  const auto = UIP.docAuto !== false;
  const m = sgModal("doc-modal", tr("Прослухати й покращити"), `
    <p class="muted small">${tr("InkBeat прослухає найгучнішу частину пісні: кожну партію окремо й увесь мікс. Він перевірить ноти (сила, німі й накладені ноти, щільні акорди внизу), баланс частот, низ, стерео, розбірливість мелодії та мастеринг. Кожне виправлення перевіряється повторним прослуховуванням і залишається, лише якщо звук справді покращився.")}</p>
    <label class="sg-radio" data-hint="${escapeHtml(tr("Після створення редагованого проєкту перевірка запускається сама"))}"><input type="checkbox" id="doc-auto" ${auto ? "checked" : ""}> ${tr("Перевіряти автоматично після створення")}</label>
    <div id="doc-bar" hidden></div>
    <div id="doc-res">${DOC.last && DOC.last.pid === S.pid ? docReportHtml(DOC.last) : ""}</div>
    <div class="row-end"><button class="btn ghost" id="doc-check">${tr("Лише перевірити")}</button><button class="btn primary" id="doc-go">${tr("Перевірити й виправити")}</button></div>`, "doc-card");
  $("#doc-auto", m).onchange = (e) => { UIP.docAuto = e.target.checked; saveUI(); };
  const run = async (fix) => {
    const bar = $("#doc-bar", m), res = $("#doc-res", m);
    const up = sgBusy(m, tr("Слухаю проєкт…"));
    try {
      const r = await docRun({ fix, progress: (f, t) => { sgBar(bar, f, t); up(f, t); } });
      sgBusy(m, null);
      bar.hidden = true;
      if (!r) return;
      r.pid = S.pid;
      res.innerHTML = docReportHtml(r);
    } catch (e) { sgBusy(m, null); bar.hidden = true; toast(e.message, true); }
  };
  $("#doc-check", m).onclick = () => run(false);
  $("#doc-go", m).onclick = () => run(true);
}

async function docAfterCreate(progress) {
  if (UIP.docAuto === false || !S.mix || !S.mix.arr) return;
  try {
    const r = await docRun({ fix: true, lite: typeof homeMode === "function" && homeMode() === "fast", progress: progress || (() => {}) });
    if (!r) return;
    r.pid = S.pid;
    const n = r.items.filter((x) => x.status === "fixed").length;
    if (ARP.busy) return;
    toast(n ? `${tr("Перевірка звучання: виправлено")} ${n} ${tr("з")} ${r.items.length}. ${tr("Подробиці — «Інструменти» → «Прослухати й покращити…».")}` : tr("Перевірка звучання: проблем, які варто виправляти, не знайдено."));
  } catch (e) { console.warn(e); }
}

(function docMenus() {
  if (typeof MENUS === "undefined") return;
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Прослухати й покращити…", needProject(openDoctor)]]);
})();
