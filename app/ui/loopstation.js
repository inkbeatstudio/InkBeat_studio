"use strict";
const LS_TR = 5;
const LS_COLORS = ["#ff3b5c", "#ffb547", "#7ed957", "#2fa8ff", "#c084fc"];
const LS_KINDS = { kick: ["Бочка", 36, "#ff3b5c"], snare: ["Малий", 38, "#ffb547"], hat: ["Хет", 42, "#7ed957"], open: ["Відкр. хет", 46, "#2fa8ff"], c1: ["Свій звук 1", 39, "#c084fc"], c2: ["Свій звук 2", 37, "#00d1b2"] };
const LS_CLASSES = ["kick", "snare", "hat", "open", "c1", "c2"];
const LS_TARGETS = [[39, "Хлопок"], [37, "Рімшот"], [56, "Дзвіночок"], [45, "Том"], [41, "Том низ"], [49, "Тарілка"], [51, "Райд"], [44, "Хет педаль"], [40, "Малий 2"], [36, "Бочка 2"]];
const LS_INFX = [["sub", "Суб-бас", "Підсилює низ голосу — бочки стають важчими"], ["comp", "Компресор", "Вирівнює гучність, звук щільніший"], ["dist", "Дисторшн", "Перевантажений, брудний звук"], ["robot", "Робот", "Металевий голос робота"], ["radio", "Радіо", "Вузька смуга, як зі старого приймача"], ["lofi", "Lo-Fi", "Зернистий цифровий звук"], ["delay", "Ехо", "Відлуння в ритм"], ["verb", "Реверб", "Простір і хвіст"]];
const LS_TFX = [["none", "Без ефекту"], ["lp", "Фільтр ↓"], ["hp", "Фільтр ↑"], ["echo", "Ехо"], ["verb", "Реверб"], ["crush", "Lo-Fi"], ["radio", "Радіо"], ["gate", "Стаккато 1/8"], ["gate16", "Стаккато 1/16"]];
const LS_GUIDES = [["", "Вимк."], ["hiphop", "Хіп-хоп"], ["trap", "Трап"], ["house", "Хаус"], ["dnb", "Драм-н-бейс"], ["lofi", "Лоу-фай"]];

function lsFeatures(x, i0, n, sr) {
  const a1 = 1 - Math.exp((-2 * Math.PI * 150) / sr), a2 = 1 - Math.exp((-2 * Math.PI * 1500) / sr);
  let l1 = 0, l2 = 0, e = 0, e1 = 0, e2 = 0, z = 0, prev = x[i0] || 0;
  const end = Math.min(x.length, i0 + n);
  for (let i = i0; i < end; i++) {
    const v = x[i];
    l1 += a1 * (v - l1); l2 += a2 * (v - l2);
    e += v * v; e1 += l1 * l1; e2 += l2 * l2;
    if ((v >= 0) !== (prev >= 0)) z++;
    prev = v;
  }
  const m = Math.max(1, end - i0);
  return { lo: e > 0 ? e1 / e : 0, mid: e > 0 ? e2 / e : 0, zcr: z / m, rms: Math.sqrt(e / m) };
}
function lsFFT(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const a = i + k, b = a + len / 2, xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr;
        re[b] = re[a] - xr; im[b] = im[a] - xi; re[a] += xr; im[a] += xi;
        const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t;
      }
    }
  }
}
const LS_MEL = new Map();
function lsMel(n, sr) {
  const key = n + ":" + sr;
  if (LS_MEL.has(key)) return LS_MEL.get(key);
  const nb = n / 2 + 1, nm = 24, mel = (f) => 2595 * Math.log10(1 + f / 700), inv = (m) => 700 * (Math.pow(10, m / 2595) - 1);
  const lo = mel(80), hi = mel(Math.min(sr / 2, 11000)), pts = [];
  for (let i = 0; i < nm + 2; i++) pts.push((inv(lo + ((hi - lo) * i) / (nm + 1)) / (sr / 2)) * (nb - 1));
  const bank = [];
  for (let m = 1; m <= nm; m++) {
    const w = new Float32Array(nb);
    for (let k = 0; k < nb; k++) {
      if (k > pts[m - 1] && k <= pts[m]) w[k] = (k - pts[m - 1]) / Math.max(1e-9, pts[m] - pts[m - 1]);
      else if (k > pts[m] && k < pts[m + 1]) w[k] = (pts[m + 1] - k) / Math.max(1e-9, pts[m + 1] - pts[m]);
    }
    bank.push(w);
  }
  LS_MEL.set(key, bank);
  return bank;
}
function lsStart(x, i0, sr) {
  const end = Math.min(x.length, i0 + Math.round(sr * 0.012));
  let pk = 0;
  for (let i = i0; i < end; i++) pk = Math.max(pk, Math.abs(x[i]));
  for (let i = i0; i < end; i++) if (Math.abs(x[i]) >= pk * 0.3) return Math.max(i0, i - 24);
  return i0;
}
function lsVec(x, i0, sr, win) {
  const N = 1 << Math.round(Math.log2(0.0107 * sr)), hop = N >> 1, s0 = lsStart(x, i0, sr), W = Math.max(N, Math.round(win * sr));
  const bank = lsMel(N, sr), nb = N / 2 + 1, cs = [], cents = [], rolls = [], flats = [];
  const re = new Float32Array(N), im = new Float32Array(N);
  for (let f = s0; f === s0 || f + N <= s0 + W; f += hop) {
    for (let k = 0; k < N; k++) { const v = x[f + k] || 0; re[k] = v * (0.5 - 0.5 * Math.cos((2 * Math.PI * k) / (N - 1))); im[k] = 0; }
    lsFFT(re, im);
    const P = new Float32Array(nb);
    let tot = 0, cen = 0, lg = 0;
    for (let k = 0; k < nb; k++) { P[k] = re[k] * re[k] + im[k] * im[k] + 1e-12; tot += P[k]; cen += k * P[k]; lg += Math.log(P[k]); }
    let acc = 0, roll = nb - 1;
    for (let k = 0; k < nb; k++) { acc += P[k]; if (acc >= tot * 0.85) { roll = k; break; } }
    const me = bank.map((w) => { let e = 0; for (let k = 0; k < nb; k++) if (w[k]) e += w[k] * P[k]; return Math.log(e + 1e-10); });
    const c = [];
    for (let j = 1; j <= 12; j++) { let v = 0; for (let m = 0; m < me.length; m++) v += me[m] * Math.cos((Math.PI * j * (m + 0.5)) / me.length); c.push(v / me.length); }
    cs.push(c); cents.push(cen / tot / nb); rolls.push(roll / nb); flats.push(Math.exp(lg / nb) / (tot / nb));
    if (f + hop + N > x.length) break;
  }
  const mean = (a) => a.reduce((s, v) => s + v, 0) / a.length;
  const out = [];
  for (let j = 0; j < 12; j++) out.push(mean(cs.map((c) => c[j])));
  for (let j = 0; j < 12; j++) { const m = out[j]; out.push(Math.sqrt(mean(cs.map((c) => (c[j] - m) ** 2)))); }
  out.push(mean(cents), mean(rolls), mean(flats));
  const ft = lsFeatures(x, s0, W, sr);
  out.push(ft.lo, ft.mid, ft.zcr);
  let e1 = 0, e2 = 0;
  const h = s0 + (W >> 1);
  for (let i = s0; i < Math.min(x.length, s0 + W); i++) { if (i < h) e1 += x[i] * x[i]; else e2 += x[i] * x[i]; }
  out.push(e1 > 0 ? Math.min(2, e2 / e1) : 0);
  return out;
}
function lsFit(ex) {
  if (!ex || !ex.length) return null;
  const d = ex[0].v.length, mu = new Array(d).fill(0), sd = new Array(d).fill(0);
  for (const e of ex) e.v.forEach((v, i) => (mu[i] += v / ex.length));
  for (const e of ex) e.v.forEach((v, i) => (sd[i] += (v - mu[i]) ** 2 / ex.length));
  for (let i = 0; i < d; i++) sd[i] = Math.sqrt(sd[i]) || 1;
  return { mu, sd, ex: ex.map((e) => ({ c: e.c, z: e.v.map((v, i) => (v - mu[i]) / sd[i]) })) };
}
function lsKnn(m, v, skip) {
  const z = v.map((x, i) => (x - m.mu[i]) / m.sd[i]);
  const ds = m.ex.map((e, i) => ({ c: e.c, i, d: i === skip ? Infinity : Math.sqrt(e.z.reduce((s, x, j) => s + (x - z[j]) ** 2, 0)) })).filter((x) => x.d < Infinity).sort((a, b) => a.d - b.d);
  const k = Math.min(ds.length, 3), vote = {};
  let tot = 0;
  for (let i = 0; i < k; i++) { const w = 1 / (ds[i].d + 0.05); vote[ds[i].c] = (vote[ds[i].c] || 0) + w; tot += w; }
  let best = null;
  for (const c in vote) if (!best || vote[c] > vote[best]) best = c;
  return { c: best, conf: tot ? vote[best] / tot : 0 };
}
function lsLoo(m) {
  if (!m || m.ex.length < 3) return null;
  let ok = 0;
  m.ex.forEach((e, i) => { const r = lsKnn({ mu: m.mu, sd: m.sd, ex: m.ex }, e.z.map((z, j) => z * m.sd[j] + m.mu[j]), i); if (r.c === e.c) ok++; });
  return ok / m.ex.length;
}
function lsModelReady() {
  const M = LS.model;
  if (!M || !LS.set.useModel) return false;
  const cnt = {};
  for (const e of M.acc) cnt[e.c] = (cnt[e.c] || 0) + 1;
  return Object.values(cnt).filter((n) => n >= 2).length >= 2;
}
function lsFitted(kind) {
  LS.fits = LS.fits || {};
  if (!LS.fits[kind]) LS.fits[kind] = lsFit((LS.model || {})[kind]);
  return LS.fits[kind];
}
function lsPredict(x, i0, sr, kind) {
  if (typeof LS === "undefined" || !lsModelReady()) return null;
  const m = lsFitted(kind);
  if (!m) return null;
  const win = kind === "acc" ? 0.045 : kind === "w12" ? 1536 / sr : 512 / sr;
  return lsKnn(m, lsVec(x, i0, sr, win)).c;
}
function lsClassify(f) {
  if (f.lo > 0.4 && f.zcr < 0.08) return "kick";
  if (f.mid < 0.07 || (f.zcr > 0.3 && f.lo < 0.05)) return f.long ? "open" : "hat";
  return "snare";
}
function lsOnsets(x, sr, opt) {
  const o = Object.assign({ hop: 256, gap: 0.07, sens: 1 }, opt || {});
  const hop = o.hop, nf = Math.floor(x.length / hop), env = new Float32Array(nf);
  let peak = 0;
  for (let f = 0; f < nf; f++) {
    let s = 0;
    for (let i = f * hop; i < (f + 1) * hop; i++) s += x[i] * x[i];
    env[f] = Math.sqrt(s / hop);
    if (env[f] > peak) peak = env[f];
  }
  if (peak < 3e-3) return [];
  const thr = peak * 0.12 / o.sens, gapF = Math.ceil((o.gap * sr) / hop), out = [];
  let last = -1e9;
  for (let f = 1; f < nf; f++) {
    let avg = 0;
    for (let k = Math.max(0, f - 4); k < f; k++) avg += env[k];
    avg /= Math.max(1, Math.min(4, f));
    if (env[f] > thr && env[f] > avg * 1.8 + 1e-4 && f - last >= gapF) {
      let i0 = f * hop;
      for (let k = Math.max(0, i0 - hop); k < i0 + hop && k < x.length; k++) if (Math.abs(x[k]) > env[f] * 0.5) { i0 = Math.max(0, k - 32); break; }
      const ft = lsFeatures(x, i0, Math.round(sr * 0.025), sr);
      let pk = 0, dur = 0;
      for (let k = f; k < Math.min(nf, f + 6); k++) pk = Math.max(pk, env[k]);
      for (let k = f; k < nf && env[k] > pk * 0.25; k++) dur++;
      ft.long = (dur * hop) / sr > 0.18;
      out.push({ t: i0 / sr, kind: lsPredict(x, i0, sr, "acc") || lsClassify(ft), vel: Math.max(0.3, Math.min(1, pk / peak)), f: ft });
      last = f;
    }
  }
  return out;
}
function lsQuant(hits, len, beat, div) {
  const g = beat / (div || 4), steps = Math.max(1, Math.round(len / g));
  const seen = new Set();
  return hits.map((h) => {
    const s = Math.round(h.t / g) % steps;
    return Object.assign({}, h, { t: s * g, s });
  }).filter((h) => { const k = h.s + h.kind; if (seen.has(k)) return false; seen.add(k); return true; });
}
function lsBpmFromLen(len) {
  let best = null;
  for (const bars of [1, 2, 4, 8, 16]) {
    const bpm = (bars * 4 * 60) / len;
    if (bpm < 60 || bpm > 180) continue;
    const d = Math.abs(Math.log(bpm / 100));
    if (!best || d < best.d) best = { bpm, bars, d };
  }
  return best || { bpm: Math.max(40, Math.min(240, 240 / len)), bars: 1 };
}
function lsNextState(st, after) {
  if (st === "empty") return "rec";
  if (st === "rec") return after === "dub" ? "dub" : "play";
  if (st === "play") return "dub";
  if (st === "dub") return "play";
  if (st === "stop") return "play";
  return st;
}
function lsSeam(data, n, x) {
  const out = new Float32Array(n);
  out.set(data.subarray(0, n));
  const X = Math.min(x, data.length - n, Math.floor(n / 4));
  for (let i = 0; i < X; i++) { const w = i / X; out[i] = data[i] * w + data[n + i] * (1 - w); }
  return out;
}

const LS = {
  open: false, ctx: null, master: null, out: null, an: null, tracks: [], bpm: 0, M: 0, t0: 0, running: false,
  mic: null, micSrc: null, inNode: null, tap: null, ring: null, ringN: 0, ringHead: -1, level: 0, sel: 0,
  set: { quant: "bar", first: "free", after: "play", count: true, metro: false, metroVol: 0.5, monitor: false, gate: 0.01, autoStart: false, autoThr: 0.06,
    lat: null, fx: [], live: false, liveKit: "trap", liveDry: true, liveRec: "both", guide: "", guideVol: 0.6, auto: true, pedal: {}, device: "", fixedBpm: 90, reps: 4, liveSens: 1,
    react: "fast", useModel: true, c1Note: 39, c2Note: 37, fb: 1, fade: 0, stopAt: "now", capBars: 2, capK: 1, scenes: [null, null, null, null] },
  rec: null, raf: 0, timer: 0, guideBank: null, lastLive: "", trainer: { kick: 0, snare: 0, hat: 0 }, perf: null,
};
function lsLoadSet() {
  try { Object.assign(LS.set, JSON.parse(localStorage.getItem("inkbeat.ls") || "{}")); } catch (e) {}
  if (!Array.isArray(LS.set.fx)) LS.set.fx = [];
  if (!Array.isArray(LS.set.scenes)) LS.set.scenes = [null, null, null, null];
  LS_KINDS.c1[1] = LS.set.c1Note || 39;
  LS_KINDS.c2[1] = LS.set.c2Note || 37;
  lsLoadModel();
}
function lsSaveSet() { try { localStorage.setItem("inkbeat.ls", JSON.stringify(LS.set)); } catch (e) {} }
function lsInit() {
  if (LS.ctx) return;
  lsLoadSet();
  const C = LS.ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: "interactive" });
  LS.out = C.createGain(); LS.out.gain.value = 0.9;
  const lim = C.createDynamicsCompressor(); lim.threshold.value = -3; lim.ratio.value = 12; lim.attack.value = 0.002; lim.release.value = 0.1;
  LS.master = C.createGain();
  LS.master.connect(lim); lim.connect(LS.out); LS.out.connect(C.destination);
  LS.an = C.createAnalyser(); LS.an.fftSize = 2048; LS.master.connect(LS.an);
  LS.click = C.createGain(); LS.click.gain.value = LS.set.metroVol; LS.click.connect(LS.out);
  LS.guideBus = C.createGain(); LS.guideBus.gain.value = LS.set.guideVol; LS.guideBus.connect(LS.master);
  LS.drumBus = C.createGain(); LS.drumBus.connect(LS.master);
  LS.tracks = [...Array(LS_TR)].map((_, i) => lsNewTrack(i));
  LS.ringN = C.sampleRate * 150;
  LS.ring = new Float32Array(LS.ringN);
}
function lsNewTrack(i) {
  const C = LS.ctx, g = C.createGain(), p = C.createStereoPanner ? C.createStereoPanner() : C.createGain(), fx = C.createGain();
  fx.connect(p); p.connect(g); g.connect(LS.master);
  return { i, name: `Луп ${i + 1}`, state: "empty", buf: null, rbuf: null, len: 0, org: 0, src: null, srcG: null, g, p, fx, fxNodes: [], vol: 0.85, pan: 0, mute: false, rev: false, rate: 1, oneshot: false, tfx: "none", tfxAmt: 0.6, undo: [], redo: [], kind: "voice", peaks: null, recFrom: 0, dubFrom: 0 };
}
async function lsWorklets() {
  if (LS.wk) return LS.wk;
  const code = `class T extends AudioWorkletProcessor{process(i){const a=i[0];if(a&&a.length)this.port.postMessage({f:currentFrame,d:a[0].slice(0)});return true}}registerProcessor("ls-tap",T);
class G extends AudioWorkletProcessor{constructor(){super();this.th=0.01;this.g=0;this.lv=0;this.n=0;this.env=0;this.slow=0;this.hold=0;this.acc=null;this.sens=1;this.early=4;this.port.onmessage=(e)=>{if(e.data.th!=null)this.th=e.data.th;if(e.data.sens!=null)this.sens=e.data.sens;if(e.data.early)this.early=e.data.early}}
process(i,o){const a=i[0],y=o[0];if(!a||!a.length){return true}const x=a[0];let s=0,pk=0;for(let k=0;k<x.length;k++){s+=x[k]*x[k];const v=Math.abs(x[k]);if(v>pk)pk=v}const r=Math.sqrt(s/x.length);
const open=r>this.th;for(let k=0;k<x.length;k++){this.g+=(open?0.02:0.0008)*((open?1:0)-this.g);const v=x[k]*this.g;for(let c=0;c<y.length;c++)y[c][k]=v}
this.lv=Math.max(this.lv*0.95,pk);if(++this.n%8===0)this.port.postMessage({lv:this.lv,f:currentFrame});
this.slow+=0.03*(r-this.slow);if(this.hold>0)this.hold--;
if(this.acc){this.acc.push(x.slice(0));if(this.acc.length===this.early)this.port.postMessage({hit:this.acc.slice(),f:this.af,early:1});if(this.acc.length>=24){this.port.postMessage({hit:this.acc,f:this.af,full:1});this.acc=null}}
else if(this.hold<=0&&r>0.02/this.sens&&r>this.slow*2.4){this.acc=[x.slice(0)];this.af=currentFrame;this.hold=Math.ceil(0.07*sampleRate/128)}
return true}}registerProcessor("ls-in",G);`;
  LS.wk = LS.ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], { type: "application/javascript" })));
  return LS.wk;
}
function lsLatency() {
  if (LS.set.lat != null) return LS.set.lat / 1000;
  const base = (LS.ctx.outputLatency || LS.ctx.baseLatency || 0.01) + (LS.inLat || 0.012);
  const extra = typeof recOpts === "function" ? (recOpts().latency || 0) / 1000 : 0;
  return base + extra;
}
async function lsCalibrate(btn) {
  if (!(await lsMicOn())) return;
  const C = LS.ctx, sr = C.sampleRate, t0 = C.currentTime + 0.4, gap = 0.45, n = 7, mon = LS.set.monitor;
  LS.set.monitor = false; lsRoute();
  if (btn) { btn.disabled = true; btn.textContent = "Слухаю клацання…"; }
  for (let k = 0; k < n; k++) {
    const o = C.createOscillator(), g = C.createGain(), t = t0 + k * gap;
    o.frequency.value = 1400;
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.9, t + 0.0008); g.gain.exponentialRampToValueAtTime(0.001, t + 0.03);
    o.connect(g); g.connect(C.destination); o.start(t); o.stop(t + 0.04);
  }
  await new Promise((r) => setTimeout(r, (t0 - C.currentTime + n * gap + 0.6) * 1000));
  LS.set.monitor = mon; lsRoute();
  const ds = [];
  for (let k = 0; k < n; k++) {
    const T = t0 + k * gap, f0 = Math.round(T * sr), w = lsRead(f0, Math.round(gap * 0.9 * sr));
    let pk = 0, noise = 0;
    for (let i = 0; i < w.length; i++) pk = Math.max(pk, Math.abs(w[i]));
    for (let i = 0; i < Math.round(0.004 * sr); i++) noise = Math.max(noise, Math.abs(w[i]));
    if (pk < 0.02 || pk < noise * 4) continue;
    const i = w.findIndex((v) => Math.abs(v) >= pk * 0.35);
    if (i > 0) ds.push((i / sr) * 1000);
  }
  if (btn) btn.disabled = false;
  ds.sort((a, b) => a - b);
  const med = ds[ds.length >> 1], spread = ds.length ? ds[Math.min(ds.length - 1, Math.floor(ds.length * 0.8))] - ds[Math.floor(ds.length * 0.2)] : 99;
  if (ds.length < 4 || spread > 12 || !(med > 2 && med < 500)) {
    if (btn) btn.textContent = "Виміряти автоматично";
    return toast("Не вдалося почути клацання. Зніміть навушники, зробіть звук гучнішим, піднесіть мікрофон до динаміків і спробуйте ще раз.", true);
  }
  LS.set.lat = Math.round(med);
  lsSaveSet();
  if (btn) btn.textContent = `Готово: ${LS.set.lat} мс`;
  toast(`Затримку виміряно: ${LS.set.lat} мс. Тепер записані лупи лягатимуть точно в такт.`);
  if (LS.tab === "set") setTimeout(() => lsTab("set"), 1200);
}
async function lsMicOn() {
  if (LS.mic) return true;
  try {
    await lsWorklets();
    const cons = { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 };
    if (LS.set.device) cons.deviceId = { exact: LS.set.device };
    let st;
    try { st = await navigator.mediaDevices.getUserMedia({ audio: cons }); } catch (e) { delete cons.deviceId; st = await navigator.mediaDevices.getUserMedia({ audio: cons }); }
    LS.mic = st;
    try { const lt = st.getAudioTracks()[0].getSettings().latency; LS.inLat = lt > 0 && lt < 0.5 ? lt : 0; } catch (e) { LS.inLat = 0; }
    LS.micT0 = LS.ctx.currentTime;
    const C = LS.ctx;
    LS.micSrc = C.createMediaStreamSource(st);
    LS.inNode = new AudioWorkletNode(C, "ls-in", { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] });
    LS.inNode.port.postMessage({ th: LS.set.gate, sens: LS.set.liveSens });
    LS.inNode.port.onmessage = lsInMsg;
    LS.fxOut = C.createGain();
    LS.voiceTap = C.createGain();
    LS.drumTap = C.createGain();
    LS.monitor = C.createGain();
    LS.tap = new AudioWorkletNode(C, "ls-tap", { numberOfInputs: 1, numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit" });
    LS.tap.port.onmessage = (e) => { const { f, d } = e.data, N = LS.ringN; for (let k = 0; k < d.length; k++) LS.ring[(f + k) % N] = d[k]; LS.ringHead = f + d.length; };
    LS.micSrc.connect(LS.inNode);
    lsBuildInFx();
    LS.fxOut.connect(LS.voiceTap); LS.voiceTap.connect(LS.tap);
    LS.drumBus.connect(LS.drumTap); LS.drumTap.connect(LS.tap);
    LS.fxOut.connect(LS.monitor); LS.monitor.connect(LS.master);
    lsRoute();
    st.getAudioTracks()[0].onended = () => { LS.mic = null; toast("Мікрофон відключено.", true); lsRender(); };
    lsRender();
    return true;
  } catch (e) {
    toast("Немає доступу до мікрофона. Дозвольте його в налаштуваннях системи або браузера й спробуйте ще раз.", true);
    return false;
  }
}
function lsMicOff() {
  if (!LS.mic) return;
  LS.mic.getTracks().forEach((t) => t.stop());
  try { LS.micSrc.disconnect(); LS.inNode.disconnect(); LS.tap.disconnect(); LS.fxOut.disconnect(); LS.drumBus.disconnect(LS.drumTap); } catch (e) {}
  LS.mic = null;
}
function lsRoute() {
  if (!LS.mic) return;
  const t = LS.ctx.currentTime, s = LS.set;
  LS.monitor.gain.setTargetAtTime(s.monitor && !(s.live && !s.liveDry) ? 1 : 0, t, 0.02);
  LS.voiceTap.gain.setTargetAtTime(s.live && s.liveRec === "drums" ? 0 : 1, t, 0.01);
  LS.drumTap.gain.setTargetAtTime(s.live && s.liveRec !== "voice" ? 1 : 0, t, 0.01);
  LS.click.gain.setTargetAtTime(s.metroVol, t, 0.02);
  LS.guideBus.gain.setTargetAtTime(s.guideVol, t, 0.02);
  LS.inNode.port.postMessage({ th: s.gate, sens: s.liveSens, early: s.react === "acc" ? 12 : 4 });
}
function lsShaper(fn) {
  const c = new Float32Array(2048);
  for (let i = 0; i < 2048; i++) c[i] = fn(i / 1023.5 - 1);
  const w = LS.ctx.createWaveShaper(); w.curve = c; w.oversample = "2x";
  return w;
}
function lsBuildInFx() {
  const C = LS.ctx;
  try { LS.inNode.disconnect(); } catch (e) {}
  (LS.inFxNodes || []).forEach((n) => { try { n.disconnect(); } catch (e) {} if (n.stop) try { n.stop(); } catch (e) {} });
  LS.inFxNodes = [];
  let head = LS.inNode;
  const add = (a, b) => { head.connect(a); head = b || a; LS.inFxNodes.push(a); if (b && b !== a) LS.inFxNodes.push(b); };
  for (const f of LS.set.fx) {
    if (f === "sub") { const n = C.createBiquadFilter(); n.type = "lowshelf"; n.frequency.value = 110; n.gain.value = 10; add(n); }
    if (f === "comp") { const n = C.createDynamicsCompressor(); n.threshold.value = -24; n.ratio.value = 5; n.attack.value = 0.003; n.release.value = 0.12; const g = C.createGain(); g.gain.value = 1.8; n.connect(g); add(n, g); }
    if (f === "dist") { const n = lsShaper((x) => Math.tanh(x * 6) * 0.6); add(n); }
    if (f === "robot") {
      const g = C.createGain(); g.gain.value = 0;
      const o = C.createOscillator(); o.frequency.value = 55; o.type = "sine"; o.connect(g.gain); o.start();
      const m = C.createGain(); m.gain.value = 2.2; g.connect(m); add(g, m); LS.inFxNodes.push(o);
    }
    if (f === "radio") { const b = C.createBiquadFilter(); b.type = "bandpass"; b.frequency.value = 1700; b.Q.value = 1.2; const s = lsShaper((x) => Math.tanh(x * 3)); b.connect(s); add(b, s); }
    if (f === "lofi") { const s = lsShaper((x) => Math.round(x * 8) / 8); const l = C.createBiquadFilter(); l.type = "lowpass"; l.frequency.value = 3800; s.connect(l); add(s, l); }
    if (f === "delay" || f === "verb") {
      const sum = C.createGain(), wet = C.createGain();
      head.connect(sum);
      if (f === "delay") { const d = C.createDelay(2), fb = C.createGain(); d.delayTime.value = (LS.bpm ? 60 / LS.bpm : 0.5) / 2; fb.gain.value = 0.35; head.connect(d); d.connect(fb); fb.connect(d); d.connect(wet); wet.gain.value = 0.45; LS.inFxNodes.push(d, fb); }
      else { const v = C.createConvolver(); v.buffer = DSP.makeIR(C, 2.2, 2.4); head.connect(v); v.connect(wet); wet.gain.value = 0.5; LS.inFxNodes.push(v); }
      wet.connect(sum); LS.inFxNodes.push(sum, wet); head = sum;
    }
  }
  head.connect(LS.fxOut);
}
function lsInMsg(e) {
  const d = e.data;
  if (d.lv != null) {
    LS.level = d.lv;
    if (LS.armAuto && d.lv > LS.set.autoThr) { const tr = LS.tracks[LS.armAuto.i]; LS.armAuto = null; lsBeginRec(tr, LS.ctx.currentTime - 0.03); }
    return;
  }
  if (d.hit) {
    const n = d.hit.reduce((a, b) => a + b.length, 0), x = new Float32Array(n), sr = LS.ctx.sampleRate;
    let o = 0;
    for (const b of d.hit) { x.set(b, o); o += b.length; }
    if (d.early) {
      if (!LS.set.live) return;
      const f = lsFeatures(x, 0, n, sr), kind = lsPredict(x, 0, sr, LS.set.react === "acc" ? "w12" : "w4") || lsClassify(f);
      const vel = Math.max(0.35, Math.min(1, f.rms * 6));
      lsDrum(LS.ctx, LS.drumBus, LS.set.liveKit, LS_KINDS[kind][1], vel, LS.ctx.currentTime + 0.002);
      LS.liveFlash = { kind, at: performance.now() };
      return;
    }
    if (LS.trainArm) { lsAddExample(LS.trainArm.c, x, sr); return; }
    const kind = lsPredict(x, 0, sr, "acc") || lsClassify(lsFeatures(x, 0, Math.min(n, 512), sr));
    LS.lastLive = kind;
    LS.trainer[kind] = (LS.trainer[kind] || 0) + 1;
    if (!LS.set.live) LS.liveFlash = { kind, at: performance.now() };
  }
}
function lsAddExample(c, x, sr) {
  LS.model = LS.model || { sr, w4: [], w12: [], acc: [] };
  const r4 = (a) => a.map((v) => Math.round(v * 1e4) / 1e4);
  LS.model.w4.push({ c, v: r4(lsVec(x.subarray(0, 512), 0, sr, 512 / sr)) });
  LS.model.w12.push({ c, v: r4(lsVec(x.subarray(0, 1536), 0, sr, 1536 / sr)) });
  LS.model.acc.push({ c, v: r4(lsVec(x, 0, sr, 0.045)) });
  LS.fits = {};
  LS.liveFlash = { kind: c, at: performance.now() };
  if (--LS.trainArm.left <= 0) { LS.trainArm = null; toast(`Приклади для «${LS_KINDS[c][0]}» записано.`); }
  lsSaveModel();
  if (LS.tab === "abc") lsTrainRender();
}
function lsSaveModel() { try { localStorage.setItem("inkbeat.ls.model", JSON.stringify(LS.model)); } catch (e) {} }
function lsLoadModel() { try { LS.model = JSON.parse(localStorage.getItem("inkbeat.ls.model") || "null"); } catch (e) { LS.model = null; } LS.fits = {}; }
function lsDrum(ctx, dest, kit, note, vel, t) {
  if (KIT_SYN.has(kit)) kitSynth(ctx, dest, kit, note, vel, t, {});
  else DSP.playNote(ctx, dest, { type: "drums", kit, pads: {} }, note, vel, t, 0.25, new Map());
}
function lsRead(f0, n) {
  const N = LS.ringN, out = new Float32Array(n);
  for (let k = 0; k < n; k++) out[k] = LS.ring[(((f0 + k) % N) + N) % N];
  return out;
}
function lsBeat() { return LS.bpm ? 60 / LS.bpm : 0; }
function lsGrid(t, kind) {
  if (!LS.running) return t;
  const q = kind || LS.set.quant, b = lsBeat();
  const unit = q === "loop" && LS.M ? LS.M : q === "bar" && b ? b * 4 : q === "beat" && b ? b : 0;
  if (!unit) return t;
  const k = Math.ceil((t - LS.t0 - 0.03) / unit);
  return LS.t0 + Math.max(0, k) * unit;
}
function lsHasAny() { return LS.tracks.some((t) => t.buf); }
async function lsPress(i) {
  lsInit();
  LS.ctx.resume();
  const tr = LS.tracks[i];
  LS.sel = i;
  if (tr.state === "empty" || tr.state === "armed") {
    if (tr.state === "armed") { tr.state = "empty"; LS.armAuto = null; LS.pendingRec = null; return lsRender(); }
    if (!(await lsMicOn())) return;
    const now = LS.ctx.currentTime;
    if (!LS.running && !lsHasAny()) {
      if (LS.set.first !== "free") {
        LS.bpm = LS.set.fixedBpm;
        lsStartClock(now + 0.05);
        const bars = +LS.set.first, beat = lsBeat(), cin = LS.set.count ? beat * 4 : 0;
        const at = LS.t0 + cin;
        tr.state = "armed";
        tr.autoEnd = at + bars * 4 * beat;
        lsSchedRec(tr, at);
        return lsRender();
      }
      if (LS.set.autoStart) { tr.state = "armed"; LS.armAuto = { i }; return lsRender(); }
      lsBeginRec(tr, now);
      return;
    }
    if (!LS.running) lsStartClock(now + 0.05);
    if (LS.set.autoStart && !LS.M) { tr.state = "armed"; LS.armAuto = { i }; return lsRender(); }
    tr.state = "armed";
    lsSchedRec(tr, lsGrid(now));
    return lsRender();
  }
  if (tr.state === "rec") return lsEndRec(tr, LS.ctx.currentTime);
  if (tr.oneshot && tr.buf) { lsPlayOnce(tr); return; }
  const nx = lsNextState(tr.state, LS.set.after);
  if (nx === "dub") return lsBeginDub(tr);
  if (tr.state === "dub") return lsEndDub(tr, "play");
  if (nx === "play") { lsPlay(tr); return lsRender(); }
}
function lsSchedRec(tr, at) {
  LS.pendingRec = LS.pendingRec || new Map();
  LS.pendingRec.set(tr.i, at);
  const wait = Math.max(0, (at - LS.ctx.currentTime) * 1000 - 5);
  setTimeout(() => { if (tr.state === "armed" && LS.pendingRec && LS.pendingRec.get(tr.i) === at) { LS.pendingRec.delete(tr.i); lsBeginRec(tr, at); } }, wait);
}
function lsBeginRec(tr, at) {
  tr.state = "rec";
  tr.recFrom = at;
  if (!LS.running && !LS.M) LS.freeStart = at;
  if (tr.autoEnd) { const end = tr.autoEnd; tr.autoEnd = 0; setTimeout(() => { if (tr.state === "rec") lsEndRec(tr, end); }, Math.max(0, (end - LS.ctx.currentTime) * 1000)); }
  else if (LS.M) {
    const lim = 8;
    setTimeout(() => { if (tr.state === "rec" && tr.recFrom === at) lsEndRec(tr, at + lim * LS.M); }, (at - LS.ctx.currentTime + lim * LS.M) * 1000);
  }
  lsRender();
}
function lsEndRec(tr, press) {
  if (tr.state !== "rec") return;
  const a = tr.recFrom;
  let end;
  if (!LS.M) {
    end = Math.max(a + 0.25, press);
    const len = end - a;
    if (len > 60) end = a + 60;
    if (LS.set.first === "free" || !LS.bpm) LS.bpm = lsBpmFromLen(end - a).bpm;
    LS.M = end - a;
    if (!LS.running) lsStartClock(end);
    else LS.t0 = a;
  } else {
    const k = Math.max(1, Math.round((press - a) / LS.M));
    end = a + k * LS.M;
  }
  tr.state = "fin";
  tr.finAt = end;
  lsRender();
  const lat = lsLatency(), sr = LS.ctx.sampleRate, X = Math.round(sr * 0.012);
  const wait = Math.max(0, (end + lat - LS.ctx.currentTime) * 1000 + 40 + (X / sr) * 1000);
  setTimeout(() => {
    const n = Math.round((end - a) * sr), f0 = Math.round((a + lat) * sr);
    const raw = lsRead(f0, n + X);
    const data = lsSeam(raw, n, X);
    lsSetBuf(tr, data, false);
    tr.org = a;
    tr.len = end - a;
    tr.state = "stop";
    lsPlay(tr);
    if (LS.set.after === "dub") lsBeginDub(tr, end);
    lsAutoSave();
    lsRender();
  }, wait);
}
function lsSetBuf(tr, data, keepUndo) {
  if (tr.buf && !keepUndo) { tr.undo.push(tr.buf); if (tr.undo.length > 12) tr.undo.shift(); tr.redo = []; }
  const b = LS.ctx.createBuffer(1, data.length, LS.ctx.sampleRate);
  b.copyToChannel(data, 0);
  tr.buf = b;
  tr.rbuf = null;
  tr.peaks = null;
}
function lsBufOf(tr) {
  if (!tr.rev) return tr.buf;
  if (!tr.rbuf) { const d = tr.buf.getChannelData(0).slice().reverse(); tr.rbuf = LS.ctx.createBuffer(1, d.length, LS.ctx.sampleRate); tr.rbuf.copyToChannel(d, 0); }
  return tr.rbuf;
}
function lsStartClock(t) {
  LS.running = true;
  LS.t0 = t;
  LS.nextClick = t;
  clearInterval(LS.timer);
  LS.timer = setInterval(lsTick, 25);
}
function lsTick() {
  if (!LS.running) return;
  const C = LS.ctx, ahead = C.currentTime + 0.12, b = lsBeat();
  if (!b) return;
  if (LS.nextClick < C.currentTime - 0.2) LS.nextClick = LS.t0 + Math.ceil((C.currentTime - LS.t0) / b) * b;
  while (LS.nextClick < ahead) {
    const t = LS.nextClick, n = Math.round((t - LS.t0) / b), down = ((n % 4) + 4) % 4 === 0;
    const counting = LS.tracks.some((x) => x.state === "armed") && LS.set.count && !lsHasAny();
    if (LS.set.metro || counting) lsClick(t, down);
    if (LS.set.guide && (lsHasAny() || LS.tracks.some((x) => x.state === "rec"))) lsGuide(t, n);
    LS.beatN = n;
    LS.nextClick += b;
  }
}
function lsClick(t, down) {
  const C = LS.ctx, o = C.createOscillator(), g = C.createGain();
  o.frequency.value = down ? 1760 : 1180;
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(down ? 0.9 : 0.5, t + 0.002); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.05);
  o.connect(g); g.connect(LS.click); o.start(t); o.stop(t + 0.06);
}
function lsGuide(t, n) {
  if (!LS.guideBank || LS.guideBank.g !== LS.set.guide) {
    const bank = typeof lpGenBank === "function" ? lpGenBank(LS.set.guide, 0, "minor") : null;
    LS.guideBank = { g: LS.set.guide, kit: bank ? bank.kit : "trap", notes: bank ? [bank.cols[0][1], bank.cols[1][0], bank.cols[2][1]].flatMap((c) => c.notes) : [] };
  }
  const beatIn = ((n % 4) + 4) % 4, b = lsBeat();
  for (const [bb, , p, v] of LS.guideBank.notes) if (bb >= beatIn && bb < beatIn + 1) lsDrum(LS.ctx, LS.guideBus, LS.guideBank.kit, p, v * 0.8, t + (bb - beatIn) * b);
}
function lsPhase(tr, t) {
  const L = tr.len / tr.rate;
  return ((((t - tr.org) % L) + L) % L) * tr.rate;
}
function lsPlay(tr, at) {
  if (!tr.buf) return;
  const C = LS.ctx, t = at || C.currentTime + 0.01;
  if (!LS.running) { lsStartClock(t); tr.org = t; }
  lsStopSrc(tr, t);
  const s = C.createBufferSource(), g = C.createGain();
  s.buffer = lsBufOf(tr); s.loop = true; s.playbackRate.value = tr.rate;
  g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(1, t + 0.006);
  s.connect(g); g.connect(tr.fx);
  let off = lsPhase(tr, t);
  if (tr.rev) off = (tr.len - off) % tr.len;
  s.start(t, off);
  tr.src = s; tr.srcG = g;
  if (tr.state !== "dub") tr.state = "play";
  lsApply(tr);
}
function lsPlayOnce(tr) {
  const C = LS.ctx, s = C.createBufferSource(), t = lsGrid(C.currentTime, "beat");
  s.buffer = lsBufOf(tr); s.playbackRate.value = tr.rate; s.connect(tr.fx); s.start(t);
  tr.state = "play"; lsApply(tr); lsRender();
  s.onended = () => { if (tr.state === "play" && !tr.src) { tr.state = "stop"; lsRender(); } };
}
function lsStopSrc(tr, t, fade) {
  if (!tr.src) return;
  const s = tr.src, g = tr.srcG, at = Math.max(t || 0, LS.ctx.currentTime), fd = Math.max(0.008, fade || 0);
  g.gain.cancelScheduledValues(at); g.gain.setValueAtTime(g.gain.value || 1, at); g.gain.linearRampToValueAtTime(0, at + fd);
  try { s.stop(at + fd + 0.01); } catch (e) {}
  tr.src = null; tr.srcG = null;
}
function lsStop(tr, at) {
  if (tr.state === "dub") lsEndDub(tr, "stop");
  if (tr.state === "rec" || tr.state === "armed") { tr.state = tr.buf ? "stop" : "empty"; LS.armAuto = null; if (LS.pendingRec) LS.pendingRec.delete(tr.i); }
  lsStopSrc(tr, at, LS.set.fade);
  if (tr.buf) tr.state = "stop";
  lsRender();
}
function lsBeginDub(tr, at, mode) {
  if (tr.rev || tr.rate !== 1) { toast("Щоб дописувати шари, вимкніть реверс і поверніть звичайну швидкість.", true); return; }
  if (!LS.mic) return lsMicOn().then((ok) => ok && lsBeginDub(tr, at, mode));
  if (!tr.src) lsPlay(tr);
  tr.state = "dub";
  tr.dubMode = mode || "dub";
  tr.dubFrom = at || LS.ctx.currentTime;
  lsRender();
}
function lsEndDub(tr, next) {
  if (tr.state !== "dub") return;
  const a = tr.dubFrom, b = LS.ctx.currentTime, lat = lsLatency(), sr = LS.ctx.sampleRate;
  tr.state = next === "stop" ? "stop" : "play";
  if (next === "stop") lsStopSrc(tr);
  lsRender();
  if (b - a < 0.05) return;
  setTimeout(() => {
    const n = Math.round((b - a) * sr), add = lsRead(Math.round((a + lat) * sr), n);
    const old = tr.buf.getChannelData(0), L = old.length, out = old.slice();
    const p0 = Math.round(lsPhase(tr, a) * sr), fade = Math.min(256, n >> 2), fb = tr.dubMode === "replace" ? 0 : LS.set.fb == null ? 1 : LS.set.fb;
    for (let k = 0; k < n; k++) {
      const w = k < fade ? k / fade : k > n - fade ? (n - k) / fade : 1;
      const pos = (p0 + k) % L;
      out[pos] = out[pos] * (1 - (1 - fb) * w) + add[k] * w;
    }
    let pk = 0;
    for (let k = 0; k < L; k++) pk = Math.max(pk, Math.abs(out[k]));
    if (pk > 0.98) for (let k = 0; k < L; k++) out[k] = Math.tanh(out[k]);
    lsSwap(tr, out);
  }, lat * 1000 + 80);
}
function lsSwap(tr, data, keepUndo) {
  lsSetBuf(tr, data, keepUndo);
  if (tr.src) lsPlay(tr);
  lsAutoSave();
  lsRender();
}
function lsUndo(tr, redo) {
  const from = redo ? tr.redo : tr.undo, to = redo ? tr.undo : tr.redo;
  if (!from.length) return toast(redo ? "Нічого повертати." : "Нічого скасовувати.");
  if (tr.buf) to.push(tr.buf);
  const b = from.pop();
  tr.buf = b; tr.rbuf = null; tr.peaks = null;
  if (b) { tr.len = b.length / LS.ctx.sampleRate; if (!LS.M) { LS.M = tr.len; LS.bpm = LS.bpm || lsBpmFromLen(tr.len).bpm; } if (tr.state === "empty") { tr.state = "stop"; tr.org = LS.running ? LS.t0 : 0; } if (tr.src) lsPlay(tr); }
  else { lsStopSrc(tr); tr.state = "empty"; }
  lsAutoSave();
  lsRender();
}
function lsClear(tr) {
  if (tr.state === "dub" || tr.state === "rec") lsStop(tr);
  lsStopSrc(tr);
  if (tr.buf) { tr.undo.push(tr.buf); tr.redo = []; }
  tr.buf = null; tr.rbuf = null; tr.peaks = null; tr.state = "empty";
  if (!lsHasAny()) { LS.M = 0; if (LS.set.first === "free") LS.bpm = 0; LS.running = false; clearInterval(LS.timer); }
  lsAutoSave();
  lsRender();
}
function lsAll() {
  LS.ctx.resume();
  const any = LS.tracks.some((t) => t.src);
  if (any) { LS.tracks.forEach((t) => { if (t.state === "dub") lsEndDub(t, "stop"); lsStopSrc(t); if (t.buf) t.state = "stop"; }); LS.running = false; clearInterval(LS.timer); }
  else if (lsHasAny()) {
    const t0 = LS.ctx.currentTime + 0.06;
    lsStartClock(t0);
    LS.tracks.forEach((t) => { if (t.buf) { t.org = t0; if (!t.oneshot) lsPlay(t, t0); } });
  }
  lsRender();
}
function lsApply(tr) {
  const C = LS.ctx, t = C.currentTime;
  tr.g.gain.setTargetAtTime(tr.mute ? 0 : tr.vol, t, 0.015);
  if (tr.p.pan) tr.p.pan.setTargetAtTime(tr.pan, t, 0.02);
  if (tr.src) tr.src.playbackRate.setValueAtTime(tr.rate, t);
}
function lsChain(C, tr, input, dest, bpm) {
  const a = tr.tfxAmt, nodes = [];
  let head = input;
  const add = (n) => { head.connect(n); head = n; nodes.push(n); };
  const beat = bpm ? 60 / bpm : 0.5;
  if (tr.tfx === "lp") { const f = C.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = 18000 * Math.pow(0.012, a); f.Q.value = 2 + a * 6; add(f); }
  if (tr.tfx === "hp") { const f = C.createBiquadFilter(); f.type = "highpass"; f.frequency.value = 40 * Math.pow(100, a); f.Q.value = 1 + a * 4; add(f); }
  if (tr.tfx === "radio") { const f = C.createBiquadFilter(); f.type = "bandpass"; f.frequency.value = 1600; f.Q.value = 0.8 + a * 3; add(f); }
  if (tr.tfx === "crush") {
    const c = new Float32Array(1024), st = Math.max(2, Math.round(16 - a * 13));
    for (let i = 0; i < 1024; i++) c[i] = Math.round((i / 511.5 - 1) * st) / st;
    const w = C.createWaveShaper(); w.curve = c; add(w);
    const f = C.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = 9000 - a * 6000; add(f);
  }
  if (tr.tfx === "gate" || tr.tfx === "gate16") {
    const g = C.createGain(); g.gain.value = 1 - a * 0.5;
    const o = C.createOscillator(); o.type = "square"; o.frequency.value = (1 / beat) * (tr.tfx === "gate" ? 2 : 4);
    const d = C.createGain(); d.gain.value = a * 0.5; o.connect(d); d.connect(g.gain); o.start(0);
    add(g); nodes.push(o);
  }
  if (tr.tfx === "echo" || tr.tfx === "verb") {
    const sum = C.createGain(), wet = C.createGain();
    head.connect(sum);
    if (tr.tfx === "echo") { const d = C.createDelay(2), fb = C.createGain(); d.delayTime.value = beat * 0.75; fb.gain.value = 0.25 + a * 0.4; head.connect(d); d.connect(fb); fb.connect(d); d.connect(wet); nodes.push(d, fb); }
    else { const v = C.createConvolver(); v.buffer = DSP.makeIR(C, 1.5 + a * 2.5, 2.2); head.connect(v); v.connect(wet); nodes.push(v); }
    wet.gain.value = a * 0.8; wet.connect(sum); nodes.push(sum, wet);
    head = sum;
  }
  head.connect(dest);
  return nodes;
}
function lsSetFx(tr) {
  try { tr.fx.disconnect(); } catch (e) {}
  tr.fxNodes.forEach((n) => { try { n.disconnect(); } catch (e) {} if (n.stop) try { n.stop(); } catch (e) {} });
  tr.fxNodes = lsChain(LS.ctx, tr, tr.fx, tr.p, LS.bpm);
}
function lsPeaks(tr, n) {
  if (tr.peaks && tr.peaks.length === n) return tr.peaks;
  const d = tr.buf.getChannelData(0), out = new Float32Array(n), step = d.length / n;
  let mx = 1e-6;
  for (let i = 0; i < n; i++) { let m = 0; for (let k = Math.floor(i * step); k < Math.floor((i + 1) * step); k++) { const v = Math.abs(d[k]); if (v > m) m = v; } out[i] = m; if (m > mx) mx = m; }
  for (let i = 0; i < n; i++) out[i] /= mx;
  tr.peaks = out;
  return out;
}
function lsDraw() {
  if (!LS.open) return;
  const m = LS.m, C = LS.ctx, now = C.currentTime;
  $$(".ls-unit", m).forEach((u) => {
    const tr = LS.tracks[+u.dataset.i], cv = u.querySelector("canvas"), g = cv.getContext("2d"), W = cv.width, H = cv.height, cx = W / 2, cy = H / 2, R = W / 2 - 8;
    g.clearRect(0, 0, W, H);
    g.lineWidth = 6; g.strokeStyle = "rgba(255,255,255,.07)"; g.beginPath(); g.arc(cx, cy, R, 0, Math.PI * 2); g.stroke();
    const col = LS_COLORS[tr.i];
    if (tr.buf) {
      const pk = lsPeaks(tr, 120);
      g.strokeStyle = col; g.globalAlpha = 0.55; g.lineWidth = 2; g.beginPath();
      for (let k = 0; k < pk.length; k++) {
        const an = (k / pk.length) * Math.PI * 2 - Math.PI / 2, r0 = R - 14, r1 = r0 - 4 - pk[k] * 22;
        g.moveTo(cx + Math.cos(an) * r0, cy + Math.sin(an) * r0); g.lineTo(cx + Math.cos(an) * r1, cy + Math.sin(an) * r1);
      }
      g.stroke(); g.globalAlpha = 1;
    }
    let prog = 0;
    if (tr.src && tr.len) prog = lsPhase(tr, now) / tr.len;
    else if (tr.state === "rec") prog = LS.M ? ((now - tr.recFrom) % LS.M) / LS.M : ((now - tr.recFrom) % 4) / 4;
    else if (tr.state === "armed" && LS.running && lsBeat()) prog = ((now - LS.t0) / (lsBeat() * 4)) % 1;
    if (tr.rev && tr.src) prog = 1 - prog;
    if (prog > 0 || tr.state === "rec") {
      g.strokeStyle = tr.state === "rec" ? "#ff3b5c" : tr.state === "dub" ? "#ffd400" : tr.state === "armed" ? "#ff8a00" : col;
      g.lineWidth = 6; g.lineCap = "round"; g.beginPath(); g.arc(cx, cy, R, -Math.PI / 2, -Math.PI / 2 + prog * Math.PI * 2); g.stroke();
      const an = -Math.PI / 2 + prog * Math.PI * 2;
      g.fillStyle = "#fff"; g.beginPath(); g.arc(cx + Math.cos(an) * R, cy + Math.sin(an) * R, 4, 0, Math.PI * 2); g.fill();
    }
    const t = u.querySelector(".ls-time");
    const pend = tr.state === "armed" && LS.pendingRec && LS.pendingRec.get(tr.i);
    if (t && pend && lsBeat() && pend - now > 0.05) { t.textContent = String(Math.ceil((pend - now) / lsBeat())); t.classList.add("cnt"); }
    else if (t) t.classList.remove("cnt");
    if (t && !(pend && pend - now > 0.05)) t.textContent = tr.state === "rec" ? (now - tr.recFrom).toFixed(1) + " с" : tr.len ? tr.len.toFixed(2) + " с" + (LS.M ? ` · ${Math.max(1, Math.round(tr.len / LS.M))}×` : "") : "";
    u.dataset.state = tr.state;
  });
  const meter = $("#ls-meter", m);
  if (meter) meter.style.setProperty("--lv", Math.min(1, Math.sqrt(LS.level)).toFixed(3));
  const bar = $("#ls-bar", m);
  if (bar) {
    const b = lsBeat(), pos = LS.running && b ? (now - LS.t0) / b : 0;
    bar.style.setProperty("--p", LS.M ? (((now - LS.t0) % LS.M + LS.M) % LS.M) / LS.M : 0);
    const led = $("#ls-led", m);
    if (led) led.classList.toggle("on", LS.running && b && pos % 1 < 0.15);
    const bn = $("#ls-beatn", m);
    if (bn) bn.textContent = LS.running && b ? `${Math.floor(pos / 4) + 1}.${(Math.floor(pos) % 4) + 1}` : "—";
  }
  const lf = LS.liveFlash;
  $$(".ls-lamp", m).forEach((l) => l.classList.toggle("on", !!lf && performance.now() - lf.at < 160 && (l.dataset.k === lf.kind || (l.dataset.k === "hat" && lf.kind === "open"))));
  if (lf && LS.tab === "abc") $$(".ls-cnt", m).forEach((c) => c.textContent = LS.trainer[c.dataset.k] || 0);
  const scope = $("#ls-scope", m);
  if (scope) {
    const g = scope.getContext("2d"), w = scope.width, h = scope.height, d = new Uint8Array(512);
    LS.an.getByteTimeDomainData(d);
    g.clearRect(0, 0, w, h); g.strokeStyle = "#7ed957"; g.lineWidth = 1.5; g.beginPath();
    for (let i = 0; i < d.length; i++) { const x = (i / d.length) * w, y = (d[i] / 255) * h; i ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke();
  }
  LS.raf = requestAnimationFrame(lsDraw);
}
const LS_STATE_UA = { empty: "Порожньо", armed: "Чекаю…", rec: "Запис", fin: "Замикаю луп…", play: "Грає", dub: "Дописую", stop: "Пауза" };
function lsUnit(tr) {
  return `<div class="ls-unit" data-i="${tr.i}" data-state="${tr.state}" style="--c:${LS_COLORS[tr.i]}">
    <div class="ls-uhead"><input class="ls-name" value="${escapeHtml(tr.name)}" data-hint="Назва лупа — так буде названо доріжку в проєкті"><span class="ls-kbd">${tr.i + 1}</span></div>
    <div class="ls-ring"><canvas width="168" height="168"></canvas><button class="ls-big" data-a="press" data-hint="Клавіша ${tr.i + 1}. Порожній → запис. Запис → грати${LS.set.after === "dub" ? " (або дописувати)" : ""}. Грає → дописати шар. Дописую → грати"><b>${tr.state === "dub" && tr.dubMode === "replace" ? "Заміна" : LS_STATE_UA[tr.state]}</b><span class="ls-time"></span></button></div>
    <div class="ls-btns">
      <button data-a="stop" data-hint="Shift+${tr.i + 1} або Q W E R T: зупинити / продовжити">■</button>
      <button data-a="undo" data-hint="Ctrl+Z: скасувати останній шар">↶</button>
      <button data-a="redo" data-hint="Ctrl+Shift+Z: повернути шар">↷</button>
      <button data-a="clear" data-hint="A S D F G: стерти луп (можна повернути через ↶)">✕</button>
      <button data-a="more" data-hint="Барабани з голосу, у проєкт, файл, копія…">⋯</button>
    </div>
    <label class="ls-fader" data-hint="Гучність лупа"><input type="range" min="0" max="1.2" step="0.01" value="${tr.vol}" data-k="vol"><span>${Math.round(tr.vol * 100)}</span></label>
    <label class="ls-pan" data-hint="Панорама: ліворуч — праворуч">L <input type="range" min="-1" max="1" step="0.05" value="${tr.pan}" data-k="pan"> R</label>
    <div class="ls-tog">
      <button data-t="mute" class="${tr.mute ? "on" : ""}" data-hint="Заглушити (луп продовжує йти в такт)">M</button>
      <button data-t="rev" class="${tr.rev ? "on" : ""}" data-hint="Грати задом наперед">⇄</button>
      <button data-t="rate" data-hint="Швидкість: ½ — удвічі повільніше й нижче, 2× — швидше й вище">${tr.rate === 1 ? "1×" : tr.rate === 0.5 ? "½" : "2×"}</button>
      <button data-t="oneshot" class="${tr.oneshot ? "on" : ""}" data-hint="Разовий: грає один раз на кожне натискання (для фраз і вставок)">1⟳</button>
    </div>
    <div class="ls-tfx"><select data-k="tfx" data-hint="Ефект на цьому лупі">${LS_TFX.map(([k, n]) => `<option value="${k}" ${tr.tfx === k ? "selected" : ""}>${n}</option>`).join("")}</select><input type="range" min="0" max="1" step="0.01" value="${tr.tfxAmt}" data-k="tfxAmt" data-hint="Сила ефекту"></div>
  </div>`;
}
function lsRender() {
  if (!LS.m) return;
  const box = $("#ls-units", LS.m);
  if (box) {
    const focus = document.activeElement && document.activeElement.closest(".ls-unit") && document.activeElement.matches("input[type=range],select,.ls-name");
    if (!focus) box.innerHTML = LS.tracks.map(lsUnit).join("");
    else LS.tracks.forEach((tr) => { const u = box.querySelector(`.ls-unit[data-i="${tr.i}"] .ls-big b`); if (u) u.textContent = tr.state === "dub" && tr.dubMode === "replace" ? "Заміна" : LS_STATE_UA[tr.state]; });
  }
  const info = $("#ls-info", LS.m);
  if (info) info.textContent = LS.bpm ? `${Math.round(LS.bpm * 10) / 10} BPM${LS.M ? ` · луп ${LS.M.toFixed(2)} с · ${lsBpmFromLen(LS.M).bars} такт.` : ""}` : "Темп задасть перший луп";
  const mic = $("#ls-mic", LS.m);
  if (mic) { mic.classList.toggle("on", !!LS.mic); mic.textContent = LS.mic ? "🎙 Мікрофон увімкнено" : "🎙 Увімкнути мікрофон"; }
  $$(".ls-scn", LS.m).forEach((b) => b.classList.toggle("has", !!LS.set.scenes[+b.dataset.scn]));
  const all = $("#ls-all", LS.m);
  if (all) all.textContent = LS.tracks.some((t) => t.src) ? "■ Зупинити все" : "▶ Запустити все";
  const pr = $("#ls-perf", LS.m);
  if (pr) pr.classList.toggle("on", !!LS.perf);
  const lv = $("#ls-live", LS.m), mt = $("#ls-metro", LS.m);
  if (lv) lv.classList.toggle("act", !!LS.set.live);
  if (mt) mt.classList.toggle("act", !!LS.set.metro);
}
function lsSettingsHtml() {
  const s = LS.set;
  const kitOpt = DRUM_KITS.filter((k) => k[0] !== "song").map(([k, n]) => `<option value="${k}" ${s.liveKit === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("");
  return `<div class="ls-panel">
    <div class="ls-sec"><b>Запис</b>
      <label data-hint="Вільно — темп задасть довжина першого лупа (натиснули — записали — натиснули). Або фіксована кількість тактів у заданому темпі з відліком">Перший луп <select data-s="first"><option value="free" ${s.first === "free" ? "selected" : ""}>Вільна довжина</option>${[1, 2, 4, 8].map((n) => `<option value="${n}" ${String(s.first) === String(n) ? "selected" : ""}>${n} такт${n === 1 ? "" : n < 5 ? "и" : "ів"}</option>`).join("")}</select></label>
      <label data-hint="Темп для фіксованої довжини, метронома й ритм-гіда, поки немає лупа. «Тап» — настукайте темп мишкою">Темп <span class="ls-row0"><input type="number" min="50" max="200" data-s="fixedBpm" value="${s.fixedBpm}"><button class="btn ghost sm" id="ls-tap">Тап</button></span></label>
      <label data-hint="З якого моменту починається й закінчується запис наступних лупів: точно в такт, з долі чи одразу">Прив'язка <select data-s="quant"><option value="bar" ${s.quant === "bar" ? "selected" : ""}>До такту</option><option value="beat" ${s.quant === "beat" ? "selected" : ""}>До долі</option><option value="loop" ${s.quant === "loop" ? "selected" : ""}>До початку лупа</option><option value="off" ${s.quant === "off" ? "selected" : ""}>Одразу</option></select></label>
      <label data-hint="Що робити після запису: просто грати або одразу дописувати наступний шар">Після запису <select data-s="after"><option value="play" ${s.after === "play" ? "selected" : ""}>Грати</option><option value="dub" ${s.after === "dub" ? "selected" : ""}>Дописувати шар</option></select></label>
      <label class="chk" data-hint="Чотири клацання перед записом у фіксованому темпі"><input type="checkbox" data-s="count" ${s.count ? "checked" : ""}> Відлік</label>
      <label class="chk" data-hint="Запис першого лупа починається сам, щойно ви почнете звучати — без затримки від натискання"><input type="checkbox" data-s="autoStart" ${s.autoStart ? "checked" : ""}> Старт від звуку</label>
      <label data-hint="Наскільки голосно треба почати, щоб стартував запис">Поріг старту <input type="range" min="0.01" max="0.3" step="0.005" data-s="autoThr" value="${s.autoThr}"></label>
      <label data-hint="Компенсація затримки звукової карти. Якщо записані лупи трохи відстають — збільште; якщо поспішають — зменште. Порожньо = автоматично">Затримка, мс <input type="number" min="0" max="400" data-s="lat" value="${s.lat == null ? "" : s.lat}" placeholder="авто ${Math.round(lsLatency() * 1000)}"></label>
      <div class="ls-row"><button class="btn ghost sm" id="ls-cal" data-hint="Програма кілька разів клацне в динаміки й послухає мікрофоном, скільки часу минає. Робіть без навушників, у тиші">Виміряти автоматично</button></div>
      <label data-hint="Скільки старих шарів лишається при кожному дописуванні. 100% — нічого не згасає; менше — давні шари поступово тихнуть, як на плівковому лупері">Старі шари при дописуванні <input type="range" min="0.3" max="1" step="0.05" data-s="fb" value="${s.fb == null ? 1 : s.fb}"></label>
      <label data-hint="Коли зупиняти луп кнопками Q–T: одразу або в кінці його кола, щоб фраза дограла">Зупинка лупа <select data-s="stopAt"><option value="now" ${s.stopAt !== "end" ? "selected" : ""}>Одразу</option><option value="end" ${s.stopAt === "end" ? "selected" : ""}>В кінці кола</option></select></label>
      <label data-hint="Плавне згасання при зупинці замість різкого обриву">Згасання при зупинці <select data-s="fade">${[[0, "Без згасання"], [0.5, "0,5 с"], [1, "1 с"], [2, "2 с"], [4, "4 с"]].map(([v, n]) => `<option value="${v}" ${+s.fade === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      <label data-hint="Скільки брати кнопкою «Захопити» (P), коли лупів ще немає: стільки тактів у вибраному темпі до моменту натискання">Захопити без лупів <select data-s="capBars">${[1, 2, 4, 8].map((n) => `<option value="${n}" ${+s.capBars === n ? "selected" : ""}>${n} такт.</option>`).join("")}</select></label>
      <label data-hint="Скільки брати кнопкою «Захопити», коли вже є основний луп: одне його коло чи кілька">Захопити з лупами <select data-s="capK">${[1, 2, 4].map((n) => `<option value="${n}" ${+s.capK === n ? "selected" : ""}>${n} × основний луп</option>`).join("")}</select></label>
    </div>
    <div class="ls-sec"><b>Мікрофон</b>
      <label>Пристрій <select id="ls-dev"><option value="">Типовий</option></select></label>
      <label data-hint="Тихі шуми кімнати нижче цього рівня не потрапляють у запис">Шумоприглушення <input type="range" min="0" max="0.08" step="0.002" data-s="gate" value="${s.gate}"></label>
      <label class="chk" data-hint="Чути свій голос у навушниках. Без навушників буде свист — вмикайте лише в навушниках"><input type="checkbox" data-s="monitor" ${s.monitor ? "checked" : ""}> Чути себе (лише в навушниках)</label>
      <div class="ls-fxrow" data-hint="Ефекти на голос — записуються в луп">${LS_INFX.map(([k, n, d]) => `<button class="${s.fx.includes(k) ? "on" : ""}" data-infx="${k}" data-hint="${escapeHtml(d)}">${n}</button>`).join("")}</div>
    </div>
    <div class="ls-sec"><b>Ритм</b>
      <label class="chk"><input type="checkbox" data-s="metro" ${s.metro ? "checked" : ""}> Метроном (M)</label>
      <label>Гучність клацання <input type="range" min="0" max="1" step="0.01" data-s="metroVol" value="${s.metroVol}"></label>
      <label data-hint="Тихий готовий біт, під який легше тримати темп. У запис не потрапляє">Ритм-гід <select data-s="guide">${LS_GUIDES.map(([k, n]) => `<option value="${k}" ${s.guide === k ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      <label>Гучність гіда <input type="range" min="0" max="1" step="0.01" data-s="guideVol" value="${s.guideVol}"></label>
    </div>
    <div class="ls-sec"><b>Живі барабани з голосу</b>
      <label class="chk" data-hint="Кожен ваш удар голосом одразу звучить справжнім барабаном: «б» — бочка, «пф»/«к» — малий, «ц»/«тс» — хет"><input type="checkbox" data-s="live" ${s.live ? "checked" : ""}> Увімкнути</label>
      <label>Набір <select data-s="liveKit">${kitOpt}</select></label>
      <label class="chk" data-hint="Чути свій голос разом із барабанами (у навушниках)"><input type="checkbox" data-s="liveDry" ${s.liveDry ? "checked" : ""}> І голос теж</label>
      <label data-hint="Що потрапляє в луп під час запису">У луп записувати <select data-s="liveRec"><option value="both" ${s.liveRec === "both" ? "selected" : ""}>Голос і барабани</option><option value="drums" ${s.liveRec === "drums" ? "selected" : ""}>Лише барабани</option><option value="voice" ${s.liveRec === "voice" ? "selected" : ""}>Лише голос</option></select></label>
      <label data-hint="Більше — реагує на тихіші удари; менше — лише на чіткі">Чутливість <input type="range" min="0.4" max="3" step="0.1" data-s="liveSens" value="${s.liveSens}"></label>
      <label data-hint="Швидка — барабан звучить майже одночасно з голосом (≈11 мс). Точна — програма слухає довше (≈32 мс) і рідше плутає звуки">Реакція <select data-s="react"><option value="fast" ${s.react !== "acc" ? "selected" : ""}>Швидка</option><option value="acc" ${s.react === "acc" ? "selected" : ""}>Точна</option></select></label>
      <p class="muted small">Щоб розпізнавання підлаштувалося саме під ваш голос, навчіть його у вкладці «Абетка бітбоксу».</p>
    </div>
    <div class="ls-sec"><b>Педаль і сесія</b>
      <p class="muted small">MIDI-педаль або контролер: натисніть «Навчити», потім педаль.</p>
      <div class="ls-learn">${[...Array(LS_TR)].map((_, i) => `<button data-learn="t${i}">${i + 1} ${s.pedal["t" + i] ? "✓" : ""}</button>`).join("")}<button data-learn="all">Усі ${s.pedal.all ? "✓" : ""}</button><button data-learn="undo">↶ ${s.pedal.undo ? "✓" : ""}</button></div>
      <label class="chk" data-hint="Лупи зберігаються на цьому комп'ютері й повертаються при наступному відкритті"><input type="checkbox" data-s="auto" ${s.auto ? "checked" : ""}> Автозбереження сесії</label>
      <div class="ls-row"><button class="btn ghost sm" id="ls-new">Нова сесія</button></div>
    </div>
  </div>`;
}
function lsAbcHtml() {
  const L = [["kick", "Бочка", "«б» або «п» — коротко, губами, без голосу. Уявіть, що задуваєте свічку закритими губами.", "#ff3b5c"], ["snare", "Малий барабан", "«пф» — губи разом, різкий видих, або «к» язиком. Звук гострий і шумний.", "#ffb547"], ["hat", "Хет", "«ц» або «тс» — кінчиком язика за зубами. Тихо й швидко; довге «тсссс» — відкритий хет.", "#7ed957"]];
  return `<div class="ls-abc">
    <p>Увімкніть мікрофон і пробуйте звуки — лампа загориться на той барабан, який розпізнано. Так ви навчитеся звучати чітко, а «Живі барабани» й «Барабани з голосу» працюватимуть точніше.</p>
    <div class="ls-lamps">${L.map(([k, n, d, c]) => `<div class="ls-lampc" style="--c:${c}"><div class="ls-lamp" data-k="${k}"></div><b>${n}</b><span class="ls-cnt" data-k="${k}">0</span><p>${d}</p></div>`).join("")}</div>
    <div class="ls-row"><button class="btn primary" id="ls-abc-mic">🎙 Увімкнути мікрофон</button><button class="btn ghost" id="ls-abc-reset">Скинути лічильники</button></div>
    <h4>Навчити свої звуки</h4>
    <p class="muted small">Кожен звучить по-своєму. Запишіть по 6 прикладів кожного звуку — програма запам'ятає саме ваш тембр і розпізнаватиме точніше: і для «Живих барабанів», і для «Барабанів з голосу». Можна додати два власні звуки (клік язиком, свист, «ка» тощо) і призначити їм будь-який барабан.</p>
    <div id="ls-train"></div>
    <h4>Базові ритми</h4>
    <div class="ls-pat"><b>Класика:</b> <code>Б ц П ц | Б Б П ц</code> — Б бочка, П малий, ц хет.</div>
    <div class="ls-pat"><b>Хіп-хоп:</b> <code>Б . ц Б | П . ц . | . Б ц Б | П . ц .</code></div>
    <div class="ls-pat"><b>Хаус:</b> <code>Б ц П ц | Б ц П ц</code> — бочка на кожну долю, хет між ними.</div>
    <h4>Як побудувати трек у лупстанції</h4>
    <ol><li>Луп 1 — бочка й малий (1–2 такти). Його довжина задасть темп.</li><li>Луп 2 — хети й дрібна перкусія поверх.</li><li>Луп 3 — бас: тягніть «ммм» або «вум» низьким голосом, увімкніть «Суб-бас».</li><li>Луп 4 — мелодія чи підголоски, з «Ехо» чи «Реверб».</li><li>Луп 5 — фрази, «разовий» режим для вставок. Вимикайте й вмикайте лупи — так будується куплет і приспів.</li></ol>
  </div>`;
}
function lsOpenDrums(tr) {
  if (!tr.buf) return toast("Спершу запишіть луп.", true);
  const sr = LS.ctx.sampleRate, d = tr.buf.getChannelData(0);
  let hits = lsOnsets(d, sr);
  if (!hits.length) return toast("Не знайдено ударів — луп занадто тихий або без чітких звуків.", true);
  const m = document.createElement("div");
  m.className = "modal"; m.id = "ls-drums";
  const kitOpt = DRUM_KITS.filter((k) => k[0] !== "song").map(([k, n]) => `<option value="${k}" ${LS.set.liveKit === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("");
  m.innerHTML = `<div class="modal-card sg-card"><div class="modal-head"><h3>Барабани з голосу · ${escapeHtml(tr.name)}</h3><button class="x" data-close>&times;</button></div><div class="modal-body">
    <p class="muted small">Кожен удар голосом визначено як бочку, малий чи хет. Клацніть по удару, щоб змінити його тип. Потім послухайте й виберіть, куди покласти результат.</p>
    <div class="ls-hits" id="lsd-hits"></div>
    <div class="ls-row"><label>Набір <select id="lsd-kit">${kitOpt}</select></label><label class="chk" data-hint="Вирівняти удари по сітці 1/16 — ритм стане рівним, як у драм-машини"><input type="checkbox" id="lsd-q" ${LS.bpm ? "checked" : ""} ${LS.bpm ? "" : "disabled"}> Вирівняти по сітці</label><label data-hint="Більше — знаходить тихіші удари">Чутливість <input type="range" id="lsd-sens" min="0.5" max="3" step="0.1" value="1"></label></div>
    <div class="ls-row"><button class="btn ghost" id="lsd-play">▶ Послухати</button></div>
    <div class="lp-after">
      <button class="btn primary" data-a="replace">Замінити голос барабанами</button>
      <button class="btn ghost" data-a="free">На вільний луп</button>
      <button class="btn ghost" data-a="midi" ${S.pid && S.B ? "" : "disabled"} data-hint="Ноти барабанів окремою MIDI-доріжкою в проєкт — можна змінити набір і редагувати удари">Ноти в проєкт (MIDI)</button>
      <button class="btn ghost" data-a="mid">Зберегти MIDI</button>
    </div></div></div>`;
  document.body.appendChild(m);
  const close = () => { if (prev) try { prev.stop(); } catch (e) {} m.remove(); };
  $("[data-close]", m).onclick = close;
  let prev = null;
  const order = LS_CLASSES.filter((k) => !k.startsWith("c") || (LS.model && LS.model.acc.some((e) => e.c === k)));
  const cur = () => ($("#lsd-q", m).checked && LS.bpm ? lsQuant(hits, tr.len, 60 / LS.bpm, 4) : hits);
  const draw = () => {
    const H = cur();
    $("#lsd-hits", m).innerHTML = `<div class="ls-hitbar">${H.map((h, i) => `<button class="ls-hit" data-j="${i}" style="left:${(h.t / tr.len) * 100}%;--c:${LS_KINDS[h.kind][2]}" title="${LS_KINDS[h.kind][0]}">${LS_KINDS[h.kind][0][0]}</button>`).join("")}</div>
      <div class="muted small">${order.map((k) => `${LS_KINDS[k][0]}: ${H.filter((h) => h.kind === k).length}`).join(" · ")}</div>`;
    $$(".ls-hit", m).forEach((b) => b.onclick = () => {
      const h = cur()[+b.dataset.j], src = hits.find((x) => Math.abs(x.t - h.t) < 1e-6 && x.kind === h.kind) || hits.reduce((a, x) => (Math.abs(x.t - h.t) < Math.abs(a.t - h.t) ? x : a));
      src.kind = order[(order.indexOf(src.kind) + 1) % order.length];
      draw();
    });
  };
  draw();
  $("#lsd-q", m).onchange = draw;
  $("#lsd-sens", m).onchange = (e) => { hits = lsOnsets(d, sr, { sens: +e.target.value }); draw(); };
  const render = async () => {
    const kit = $("#lsd-kit", m).value, n = Math.round(tr.len * sr);
    const oc = new OfflineAudioContext(1, n, sr), bus = oc.createGain();
    bus.gain.value = 0.9; bus.connect(oc.destination);
    for (const h of cur()) lsDrum(oc, bus, kit, LS_KINDS[h.kind][1], h.vel, h.t);
    const b = await oc.startRendering();
    return b.getChannelData(0);
  };
  $("#lsd-play", m).onclick = async () => {
    if (prev) { try { prev.stop(); } catch (e) {} prev = null; return; }
    const data = await render(), b = LS.ctx.createBuffer(1, data.length, sr);
    b.copyToChannel(data, 0);
    prev = LS.ctx.createBufferSource(); prev.buffer = b; prev.loop = true; prev.connect(LS.master); prev.start();
  };
  $$("[data-a]", m).forEach((b) => b.onclick = async () => {
    const a = b.dataset.a;
    try {
      if (a === "replace" || a === "free") {
        const data = await render();
        let dst = tr;
        if (a === "free") { dst = LS.tracks.find((t) => t.state === "empty"); if (!dst) return toast("Немає вільного лупа — зітріть один або замініть цей.", true); dst.org = tr.org; dst.len = tr.len; }
        lsSetBuf(dst, data, false);
        dst.kind = "drums";
        dst.name = a === "free" ? `Барабани ${dst.i + 1}` : dst.name;
        if (tr.src || a === "free") lsPlay(dst); else dst.state = "stop";
        lsAutoSave(); lsRender(); close();
        toast(a === "free" ? "Барабани на вільному лупі — грають у такт із голосом." : "Голос замінено барабанами. ↶ поверне голос.");
      }
      if (a === "midi" || a === "mid") {
        const bpm = LS.bpm || 120, bt = 60 / bpm;
        const notes = cur().map((h) => [h.t / bt, 0.25, LS_KINDS[h.kind][1], h.vel]);
        if (a === "mid") IB.save(new Blob([IB.midiFile([{ drums: true, notes }], bpm)], { type: "audio/midi" }), `${tr.name}.mid`);
        else {
          const p0 = S.playBeat || 0, reps = Math.max(1, LS.set.reps || 1), L = tr.len / bt, all = [];
          for (let r = 0; r < reps; r++) for (const n of notes) all.push([p0 + r * L + n[0], n[1], n[2], Math.round(n[3] * 127)]);
          sgAddTracks([{ kind: "drums", drums: true, name: "Бітбокс-барабани", notes: all }], "Бітбокс");
          toast(`Додано MIDI-доріжку барабанів (${reps} повтори лупа).`); close();
        }
      }
    } catch (er) { toast(er.message, true); }
  });
}
async function lsMix(reps, only) {
  const list = LS.tracks.filter((t) => t.buf && !t.mute && (!only || only === t));
  if (!list.length) throw new Error("Немає записаних лупів.");
  const sr = LS.ctx.sampleRate, L = Math.max(...list.map((t) => t.len / t.rate)), dur = L * reps + (only ? 0 : 1.5);
  const oc = new OfflineAudioContext(2, Math.ceil(dur * sr), sr), bus = oc.createGain();
  bus.connect(oc.destination);
  const ref = LS.t0 || 0;
  for (const tr of list) {
    const s = oc.createBufferSource(), g = oc.createGain(), p = oc.createStereoPanner(), fx = oc.createGain();
    s.buffer = lsBufOf(tr); s.loop = !tr.oneshot; s.playbackRate.value = tr.rate;
    g.gain.value = tr.vol; p.pan.value = tr.pan;
    s.connect(fx); lsChain(oc, tr, fx, p, LS.bpm); p.connect(g); g.connect(bus);
    let off = only ? 0 : lsPhase(tr, ref);
    if (tr.rev) off = (tr.len - off) % tr.len;
    s.start(0, off);
    if (!tr.oneshot) s.stop(L * reps);
  }
  return oc.startRendering();
}
function lsExport() {
  if (!lsHasAny()) return toast("Спершу запишіть хоча б один луп.", true);
  const m = document.createElement("div");
  m.className = "modal"; m.id = "ls-exp";
  m.innerHTML = `<div class="modal-card sg-card"><div class="modal-head"><h3>Експорт бітбокс-треку</h3><button class="x" data-close>&times;</button></div><div class="modal-body">
    <p class="muted small">Зведення — усі незаглушені лупи разом, з ефектами, гучністю й панорамою. Стеми — кожен луп окремою доріжкою, щоб далі міксувати в студії.</p>
    <label>Скільки разів повторити найдовший луп <input type="number" id="lse-reps" min="1" max="64" value="${LS.set.reps}"></label>
    <div class="lp-after">
      <button class="btn primary" data-a="proj" ${S.pid && S.B ? "" : "disabled"}>Зведення в проєкт</button>
      <button class="btn ghost" data-a="stems" ${S.pid && S.B ? "" : "disabled"} data-hint="Кожен луп — окремою аудіодоріжкою; барабанні лупи розпізнаються як барабани">Стеми в проєкт</button>
      <button class="btn ghost" data-a="new" data-hint="Новий проєкт із зведенням: його можна розкласти на доріжки й дописати вокал">Новий проєкт</button>
      <button class="btn ghost" data-a="wav">Зберегти WAV</button>
      <button class="btn ghost" data-a="swav">Стеми у WAV</button>
    </div><p class="muted small" id="lse-st"></p></div></div>`;
  document.body.appendChild(m);
  $("[data-close]", m).onclick = () => m.remove();
  $$("[data-a]", m).forEach((b) => b.onclick = async () => {
    const reps = Math.max(1, Math.min(64, +$("#lse-reps", m).value || 4)), st = $("#lse-st", m);
    LS.set.reps = reps; lsSaveSet();
    $$("[data-a]", m).forEach((x) => x.disabled = true);
    try {
      const a = b.dataset.a;
      if (a === "proj") { st.textContent = "Зводжу…"; await IB.toProject(await lsMix(reps), "Бітбокс", "other"); toast("Бітбокс додано в проєкт."); m.remove(); }
      if (a === "new") { st.textContent = "Зводжу…"; const buf = await lsMix(reps); m.remove(); await IB.newProject(buf, "Бітбокс"); }
      if (a === "wav") { st.textContent = "Зводжу…"; IB.save(new Blob([DSP.encodeWav(await lsMix(reps))], { type: "audio/wav" }), "Бітбокс.wav"); st.textContent = "Готово."; }
      if (a === "stems" || a === "swav") {
        const list = LS.tracks.filter((t) => t.buf && !t.mute);
        for (const [k, tr] of list.entries()) {
          st.textContent = `Луп ${k + 1} з ${list.length}…`;
          const L = Math.max(...list.map((t) => t.len / t.rate)), r = Math.max(1, Math.round((L * reps) / (tr.len / tr.rate)));
          const buf = await lsMix(r, tr);
          if (a === "stems") await IB.toProject(buf, tr.name, tr.kind === "drums" ? "drums" : "other");
          else IB.save(new Blob([DSP.encodeWav(buf)], { type: "audio/wav" }), `${tr.name}.wav`);
        }
        toast(a === "stems" ? `Додано ${list.length} доріжок у проєкт.` : "Стеми збережено.");
        if (a === "stems") m.remove(); else st.textContent = "Готово.";
      }
    } catch (er) { toast(er.message, true); st.textContent = ""; }
    $$("[data-a]", m).forEach((x) => x.disabled = false);
  });
}
async function lsPerfToggle() {
  if (LS.perf) {
    const R = LS.perf;
    LS.perf = null;
    R.node.port.postMessage({ on: false }); R.node.disconnect();
    const n = R.chunks.reduce((a, c) => a + c.l.length, 0);
    lsRender();
    if (n < LS.ctx.sampleRate) return toast("Запис занадто короткий.", true);
    const L = new Float32Array(n), Rr = new Float32Array(n);
    let o = 0;
    for (const c of R.chunks) { L.set(c.l, o); Rr.set(c.r, o); o += c.l.length; }
    const buf = IB.bufferFrom(LS.ctx, L, Rr, LS.ctx.sampleRate);
    lpAfterRec(buf, null, "Бітбокс-виступ");
    return;
  }
  await IB.recorder(LS.ctx);
  const node = new AudioWorkletNode(LS.ctx, "ib-rec", { numberOfInputs: 1, numberOfOutputs: 0, channelCount: 2, channelCountMode: "explicit" });
  LS.master.connect(node);
  const R = { node, chunks: [] };
  node.port.onmessage = (e) => R.chunks.push(e.data);
  node.port.postMessage({ on: true });
  LS.perf = R;
  toast("Запис виступу: усе, що звучить, — вмикання, вимикання, ефекти. Натисніть ще раз, щоб завершити.");
  lsRender();
}
let lsSaveT = 0;
function lsAutoSave() {
  if (!LS.set.auto) return;
  clearTimeout(lsSaveT);
  lsSaveT = setTimeout(lsSaveSession, 1500);
}
async function lsSaveSession() {
  const data = { bpm: LS.bpm, M: LS.M, sr: LS.ctx.sampleRate, tracks: LS.tracks.map((t) => ({ name: t.name, len: t.len, vol: t.vol, pan: t.pan, mute: t.mute, rev: t.rev, rate: t.rate, oneshot: t.oneshot, tfx: t.tfx, tfxAmt: t.tfxAmt, kind: t.kind, data: t.buf ? t.buf.getChannelData(0).slice() : null })) };
  await IB.put("ls:session", data);
}
async function lsLoadSession() {
  const d = await IB.get("ls:session");
  if (!d || !d.tracks || !d.tracks.some((t) => t.data)) return false;
  LS.bpm = d.bpm || 0; LS.M = d.M || 0;
  d.tracks.forEach((s, i) => {
    const tr = LS.tracks[i];
    if (!tr) return;
    Object.assign(tr, { name: s.name, vol: s.vol, pan: s.pan, mute: s.mute, rev: s.rev, rate: s.rate || 1, oneshot: s.oneshot, tfx: s.tfx || "none", tfxAmt: s.tfxAmt ?? 0.6, kind: s.kind || "voice" });
    if (s.data) {
      let data = s.data;
      if (d.sr && d.sr !== LS.ctx.sampleRate) { const r = LS.ctx.sampleRate / d.sr, n = Math.round(data.length * r), o = new Float32Array(n); for (let k = 0; k < n; k++) { const x = k / r, j = Math.floor(x), f = x - j; o[k] = (data[j] || 0) * (1 - f) + (data[j + 1] || 0) * f; } data = o; }
      lsSetBuf(tr, data, true); tr.len = data.length / LS.ctx.sampleRate; tr.org = 0; tr.state = "stop";
    }
    lsSetFx(tr); lsApply(tr);
  });
  return true;
}
function lsNewSession() {
  LS.tracks.forEach((t) => { lsStopSrc(t); t.undo = []; t.redo = []; });
  LS.tracks.forEach((t, i) => { const n = lsNewTrack(i); t.g.disconnect(); LS.tracks[i] = n; });
  LS.M = 0; LS.bpm = 0; LS.running = false; clearInterval(LS.timer);
  IB.del("ls:session");
  lsRender();
}
async function lsMidi() {
  if (LS.midi || !navigator.requestMIDIAccess) return;
  try {
    LS.midi = await navigator.requestMIDIAccess();
    const bind = () => { for (const i of LS.midi.inputs.values()) if (!/launchpad/i.test(i.name || "")) i.onmidimessage = lsMidiMsg; };
    LS.midi.onstatechange = bind; bind();
  } catch (e) {}
}
function lsMidiMsg(e) {
  if (!LS.open) return;
  const [st, d1, d2] = e.data, ty = st & 0xf0;
  if (!((ty === 0x90 || ty === 0xb0) && d2 > 0)) return;
  const id = `${ty}:${d1}`;
  if (LS.learn) { LS.set.pedal[LS.learn] = id; toast("Педаль призначено."); LS.learn = null; lsSaveSet(); lsTab(LS.tab); return; }
  const act = Object.keys(LS.set.pedal).find((k) => LS.set.pedal[k] === id);
  if (!act) return;
  if (act === "all") lsAll();
  else if (act === "undo") lsUndo(LS.tracks[LS.sel]);
  else lsPress(+act.slice(1));
}
function lsKey(e) {
  if (!LS.open || !LS.m || LS.m.hidden || typingIn(e.target)) return;
  if (document.querySelector(".modal:not([hidden]):not(#ls-modal) .modal-card")) return;
  if (e.repeat) return;
  const c = e.code, num = /^Digit([1-5])$/.exec(c);
  const row = (r) => r.indexOf(c);
  if (num && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); const i = +num[1] - 1; if (e.shiftKey) lsToggleStop(i); else lsPress(i); return; }
  const qi = row(["KeyQ", "KeyW", "KeyE", "KeyR", "KeyT"]);
  if (qi >= 0 && !e.ctrlKey && !e.metaKey) { e.preventDefault(); lsToggleStop(qi); return; }
  const ci = row(["KeyA", "KeyS", "KeyD", "KeyF", "KeyG"]);
  if (ci >= 0 && !e.ctrlKey && !e.metaKey) { e.preventDefault(); LS.sel = ci; lsClear(LS.tracks[ci]); return; }
  if (c === "KeyZ" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); e.stopImmediatePropagation(); lsUndo(LS.tracks[LS.sel], e.shiftKey); return; }
  if (c === "KeyY" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); e.stopImmediatePropagation(); lsUndo(LS.tracks[LS.sel], true); return; }
  if (c === "Space") { e.preventDefault(); e.stopImmediatePropagation(); lsAll(); return; }
  if (c === "KeyM") { e.preventDefault(); LS.set.metro = !LS.set.metro; lsSaveSet(); toast(LS.set.metro ? "Метроном увімкнено." : "Метроном вимкнено."); if (LS.set.metro && !LS.running && LS.set.fixedBpm) { LS.bpm = LS.bpm || LS.set.fixedBpm; lsStartClock(LS.ctx.currentTime + 0.05); } if (LS.tab === "set") lsTab("set"); lsRender(); return; }
  if (c === "KeyL") { e.preventDefault(); LS.set.live = !LS.set.live; lsSaveSet(); lsRoute(); toast(LS.set.live ? "Живі барабани увімкнено: «б» — бочка, «пф» чи «к» — малий, «ц» — хет." : "Живі барабани вимкнено."); if (LS.set.live) lsMicOn(); lsRender(); return; }
  if (c === "Enter") { e.preventDefault(); lsPerfToggle(); return; }
  if (c === "KeyP") { e.preventDefault(); lsCapture(); return; }
  const fk = /^F([1-4])$/.exec(e.key);
  if (fk) { e.preventDefault(); if (e.shiftKey) lsSceneSave(+fk[1] - 1); else lsSceneLoad(+fk[1] - 1); return; }
  if (c === "Escape") { e.preventDefault(); lsClose(); }
}
function lsToggleStop(i) {
  const tr = LS.tracks[i];
  LS.sel = i;
  if (!tr.buf) return;
  if (tr.src || tr.state === "dub") {
    let at = 0;
    if (LS.set.stopAt === "end" && tr.len && tr.state !== "dub") at = LS.ctx.currentTime + (tr.len - lsPhase(tr, LS.ctx.currentTime)) / tr.rate - Math.max(0.008, LS.set.fade || 0);
    lsStop(tr, at);
  } else { lsPlay(tr); lsRender(); }
}
function lsSceneSave(i) {
  LS.set.scenes[i] = LS.tracks.map((t) => ({ on: !!t.src || t.state === "dub", vol: t.vol, mute: t.mute }));
  lsSaveSet();
  toast(`Сцену ${i + 1} запам'ятовано: які лупи грають і їхня гучність.`);
  lsRender();
}
function lsSceneLoad(i) {
  const sc = LS.set.scenes[i];
  if (!sc) return toast(`Сцена ${i + 1} порожня. Увімкніть потрібні лупи й натисніть Shift+F${i + 1} або правий клік по кнопці сцени.`);
  const C = LS.ctx, now = C.currentTime;
  const at = LS.running && LS.M && LS.set.quant !== "off" ? LS.t0 + Math.ceil((now - LS.t0 + 0.02) / LS.M) * LS.M : now + 0.02;
  setTimeout(() => {
    sc.forEach((st, k) => {
      const tr = LS.tracks[k];
      if (!tr || !tr.buf) return;
      tr.vol = st.vol; tr.mute = st.mute; lsApply(tr);
      if (st.on && !tr.src && tr.state !== "dub") lsPlay(tr, at);
      else if (!st.on && (tr.src || tr.state === "dub")) { if (tr.state === "dub") lsEndDub(tr, "stop"); lsStopSrc(tr, at, LS.set.fade); tr.state = "stop"; }
    });
    lsRender();
  }, Math.max(0, (at - now) * 1000 - 60));
  LS.sceneAt = { i, at };
  toast(at - now > 0.1 ? `Сцена ${i + 1} — з початку наступного лупа.` : `Сцена ${i + 1}.`);
}
async function lsCapture() {
  if (!LS.mic || LS.ringHead < 0) return toast("Увімкніть мікрофон: тоді програма весь час пам'ятає останні 2,5 хвилини, і щойно зігране можна одразу перетворити на луп.", true);
  const tr = LS.tracks.find((t) => t.state === "empty");
  if (!tr) return toast("Немає вільного лупа — зітріть один (A–G).", true);
  const C = LS.ctx, sr = C.sampleRate, now = C.currentTime, lat = lsLatency();
  let len, end;
  if (LS.M && LS.running) { len = LS.M * Math.max(1, LS.set.capK || 1); end = LS.t0 + Math.floor((now - LS.t0) / LS.M + 0.02) * LS.M; }
  else if (LS.running && LS.bpm) { const bar = 240 / LS.bpm; len = bar * (LS.set.capBars || 2); end = LS.t0 + Math.floor((now - LS.t0) / bar + 0.02) * bar; }
  else { const bpm = LS.set.fixedBpm || 90; len = (240 / bpm) * (LS.set.capBars || 2); end = now; if (!LS.bpm) LS.bpm = bpm; }
  const a = end - len;
  if (a < (LS.micT0 || 0) || now - a > LS.ringN / sr - 2) return toast("Замало записано: мікрофон увімкнено зовсім недавно. Пограйте ще трохи й спробуйте знову.", true);
  await new Promise((r) => setTimeout(r, Math.max(0, (end + lat - C.currentTime) * 1000) + 60));
  const n = Math.round(len * sr), X = Math.round(sr * 0.012), data = lsSeam(lsRead(Math.round((a + lat) * sr), n + X), n, X);
  let e = 0;
  for (let i = 0; i < n; i += 4) e += data[i] * data[i];
  if (Math.sqrt(e / (n / 4)) < 0.002) return toast("За цей час було тихо — нема що захоплювати.", true);
  lsSetBuf(tr, data, false);
  tr.len = len; tr.org = a; tr.name = `Захоплено ${tr.i + 1}`;
  if (!LS.M) { LS.M = len; if (!LS.running) lsStartClock(a); }
  lsPlay(tr);
  lsAutoSave();
  lsRender();
  toast(`Щойно зігране (${len.toFixed(1)} с) стало лупом ${tr.i + 1} і вже грає в такт.`);
}
document.addEventListener("keydown", lsKey, true);
function lsTab(t) {
  LS.tab = t;
  $$(".ls-tabs button", LS.m).forEach((b) => b.classList.toggle("act", b.dataset.tab === t));
  const pane = $("#ls-pane", LS.m);
  $("#ls-station", LS.m).hidden = t !== "loop";
  pane.hidden = t === "loop";
  if (t === "set") { pane.innerHTML = lsSettingsHtml(); lsBindSettings(pane); }
  if (t === "abc") {
    pane.innerHTML = lsAbcHtml();
    $("#ls-abc-mic", pane).onclick = () => lsMicOn();
    $("#ls-abc-reset", pane).onclick = () => { LS.trainer = { kick: 0, snare: 0, hat: 0 }; $$(".ls-cnt", pane).forEach((c) => c.textContent = "0"); };
    lsTrainRender();
  }
}
function lsTrainRender() {
  const box = LS.m && $("#ls-train", LS.m);
  if (!box) return;
  const M = LS.model || { acc: [] }, cnt = {};
  for (const e of M.acc) cnt[e.c] = (cnt[e.c] || 0) + 1;
  const fit = lsFit(M.acc), loo = fit && Object.keys(cnt).length >= 2 ? lsLoo(fit) : null, ready = lsModelReady();
  const tgt = (c) => `<select data-tgt="${c}">${LS_TARGETS.map(([n, nm]) => `<option value="${n}" ${LS_KINDS[c][1] === n ? "selected" : ""}>${escapeHtml(nm)}</option>`).join("")}</select>`;
  box.innerHTML = `<div class="ls-trows">${LS_CLASSES.map((c) => {
    const k = cnt[c] || 0, arm = LS.trainArm && LS.trainArm.c === c;
    return `<div class="ls-trow ${arm ? "arm" : ""}" style="--c:${LS_KINDS[c][2]}"><b>${escapeHtml(LS_KINDS[c][0])}</b>${c === "c1" || c === "c2" ? `<span class="muted small">звучить як</span> ${tgt(c)}` : ""}
      <span class="ls-dots">${[...Array(Math.max(6, k))].map((_, i) => `<i class="${i < k ? "on" : ""}"></i>`).join("")}</span>
      <button class="btn ${arm ? "primary" : "ghost"} sm" data-train="${c}">${arm ? `Звучіть! Лишилось ${LS.trainArm.left}` : k ? "● Ще 6" : "● Записати 6"}</button>
      ${k ? `<button class="btn ghost sm" data-untrain="${c}" title="Стерти приклади">✕</button>` : ""}</div>`;
  }).join("")}</div>
    <p class="${loo != null && loo < 0.8 ? "ls-warn" : "muted"} small">${loo != null ? `Точність на ваших прикладах: ${Math.round(loo * 100)}% (кожен приклад перевірено на решті).${loo < 0.8 ? " Звуки схожі між собою — зробіть їх виразнішими або запишіть більше прикладів." : ""}` : "Запишіть хоча б по 2 приклади двох різних звуків — і програма почне розпізнавати за вашими зразками."}</p>
    <div class="ls-row"><label class="chk"><input type="checkbox" id="ls-use" ${LS.set.useModel ? "checked" : ""} ${fit ? "" : "disabled"}> Розпізнавати за моїми зразками${ready ? " ✓" : ""}</label>${fit ? `<button class="btn ghost sm" id="ls-untrain-all">Стерти всі зразки</button>` : ""}</div>`;
  $$("[data-train]", box).forEach((b) => b.onclick = async () => {
    const c = b.dataset.train;
    if (LS.trainArm && LS.trainArm.c === c) { LS.trainArm = null; return lsTrainRender(); }
    if (!(await lsMicOn())) return;
    LS.trainArm = { c, left: 6 };
    lsTrainRender();
  });
  $$("[data-untrain]", box).forEach((b) => b.onclick = () => {
    const c = b.dataset.untrain;
    for (const k of ["w4", "w12", "acc"]) LS.model[k] = LS.model[k].filter((e) => e.c !== c);
    LS.fits = {}; lsSaveModel(); lsTrainRender();
  });
  $$("[data-tgt]", box).forEach((sel) => sel.onchange = () => { const c = sel.dataset.tgt; LS_KINDS[c][1] = +sel.value; LS.set[c + "Note"] = +sel.value; lsSaveSet(); });
  const use = $("#ls-use", box);
  if (use) use.onchange = () => { LS.set.useModel = use.checked; lsSaveSet(); lsTrainRender(); };
  const all = $("#ls-untrain-all", box);
  if (all) all.onclick = () => { if (!all.dataset.sure) { all.dataset.sure = "1"; all.textContent = "Точно стерти? Натисніть ще раз"; return; } LS.model = null; LS.fits = {}; lsSaveModel(); lsTrainRender(); };
}
function lsBindSettings(p) {
  $$("[data-s]", p).forEach((el) => {
    const k = el.dataset.s;
    el[el.type === "range" ? "oninput" : "onchange"] = () => {
      let v = el.type === "checkbox" ? el.checked : el.type === "range" || el.type === "number" ? (el.value === "" ? null : +el.value) : el.value;
      if (k === "first" && v !== "free") v = +v;
      LS.set[k] = v;
      if (k === "fixedBpm" && !lsHasAny()) LS.bpm = 0;
      if (k === "guide") LS.guideBank = null;
      if (k === "live" && v) lsMicOn();
      lsSaveSet(); lsRoute();
    };
  });
  $$("[data-infx]", p).forEach((b) => b.onclick = () => {
    const k = b.dataset.infx, fx = LS.set.fx;
    const i = fx.indexOf(k);
    if (i >= 0) fx.splice(i, 1); else fx.push(k);
    b.classList.toggle("on", i < 0);
    lsSaveSet();
    if (LS.mic) lsBuildInFx();
  });
  $$("[data-learn]", p).forEach((b) => b.onclick = () => { LS.learn = b.dataset.learn; lsMidi(); toast("Натисніть педаль або кнопку на MIDI-контролері…"); });
  const tap = $("#ls-tap", p);
  if (tap) tap.onclick = () => {
    const t = performance.now();
    LS.taps = (LS.taps || []).filter((x) => t - x < 2500).concat(t);
    if (LS.taps.length >= 2) {
      const d = LS.taps.slice(-5), iv = (d[d.length - 1] - d[0]) / (d.length - 1), bpm = Math.round(60000 / iv);
      if (bpm >= 50 && bpm <= 200) { LS.set.fixedBpm = bpm; if (!lsHasAny()) LS.bpm = 0; lsSaveSet(); const inp = $('[data-s="fixedBpm"]', p); if (inp) inp.value = bpm; }
    }
    lsClick(LS.ctx.currentTime + 0.005, LS.taps.length % 4 === 1);
  };
  const cal = $("#ls-cal", p);
  if (cal) cal.onclick = () => lsCalibrate(cal);
  const nb = $("#ls-new", p);
  nb.onclick = () => {
    if (!nb.dataset.sure && lsHasAny()) { nb.dataset.sure = "1"; nb.textContent = "Стерти всі лупи? Натисніть ще раз"; setTimeout(() => { nb.dataset.sure = ""; nb.textContent = "Нова сесія"; }, 3000); return; }
    lsNewSession();
    nb.dataset.sure = ""; nb.textContent = "Нова сесія";
    toast("Нова сесія: усі лупи порожні.");
  };
  const dev = $("#ls-dev", p);
  if (navigator.mediaDevices && navigator.mediaDevices.enumerateDevices) navigator.mediaDevices.enumerateDevices().then((ds) => {
    ds.filter((d) => d.kind === "audioinput" && d.deviceId !== "default").forEach((d, i) => { const o = document.createElement("option"); o.value = d.deviceId; o.textContent = d.label || `Мікрофон ${i + 1}`; o.selected = d.deviceId === LS.set.device; dev.appendChild(o); });
  });
  dev.onchange = () => { LS.set.device = dev.value; lsSaveSet(); if (LS.mic) { lsMicOff(); lsMicOn(); } };
}
function lsUnitEvents(box) {
  box.addEventListener("click", (e) => {
    const u = e.target.closest(".ls-unit");
    if (!u) return;
    const tr = LS.tracks[+u.dataset.i];
    LS.sel = tr.i;
    const a = e.target.closest("[data-a]"), t = e.target.closest("[data-t]");
    if (a) {
      const k = a.dataset.a;
      if (k === "press") lsPress(tr.i);
      if (k === "stop") lsToggleStop(tr.i);
      if (k === "undo") lsUndo(tr);
      if (k === "redo") lsUndo(tr, true);
      if (k === "clear") lsClear(tr);
      if (k === "more") lsMore(e, tr);
    }
    if (t) {
      const k = t.dataset.t;
      if (k === "rate") { if (tr.state === "dub") return; tr.rate = tr.rate === 1 ? 2 : tr.rate === 2 ? 0.5 : 1; }
      else { if (k === "rev" && tr.state === "dub") return; tr[k] = !tr[k]; }
      if (tr.src && (k === "rev" || k === "rate")) lsPlay(tr);
      lsApply(tr);
      lsAutoSave();
      lsRender();
    }
  });
  box.addEventListener("input", (e) => {
    const u = e.target.closest(".ls-unit"), k = e.target.dataset.k;
    if (!u || !k) return;
    const tr = LS.tracks[+u.dataset.i];
    if (k === "tfx") return;
    tr[k] = +e.target.value;
    if (k === "vol") e.target.nextElementSibling.textContent = Math.round(tr.vol * 100);
    if (k === "tfxAmt") lsSetFx(tr);
    lsApply(tr);
    lsAutoSave();
  });
  box.addEventListener("change", (e) => {
    const u = e.target.closest(".ls-unit");
    if (!u) return;
    const tr = LS.tracks[+u.dataset.i];
    if (e.target.dataset.k === "tfx") { tr.tfx = e.target.value; lsSetFx(tr); lsAutoSave(); }
    if (e.target.classList.contains("ls-name")) { tr.name = e.target.value.trim().slice(0, 40) || `Луп ${tr.i + 1}`; lsAutoSave(); }
  });
}
function lsMore(e, tr) {
  const items = [];
  if (tr.buf) {
    items.push(["Барабани з голосу…", () => lsOpenDrums(tr)]);
    items.push(["Замінити шар (записати поверх, стираючи старе)", () => { if (tr.state === "dub") return; lsBeginDub(tr, null, "replace"); }]);
    items.push(["Почати з початку", () => { if (!tr.buf) return; tr.org = LS.ctx.currentTime + 0.01; lsPlay(tr, tr.org); lsRender(); }]);
    items.push(["Вкоротити вдвічі (перша половина)", () => { const d = tr.buf.getChannelData(0); if (d.length < LS.ctx.sampleRate * 0.25) return; tr.len /= 2; lsSwap(tr, d.slice(0, Math.floor(d.length / 2))); }]);
    items.push(["Подвоїти довжину (повторити луп)", () => { const d = tr.buf.getChannelData(0), o = new Float32Array(d.length * 2); o.set(d); o.set(d, d.length); lsSwap(tr, o); tr.len *= 2; }]);
    items.push(["Нормалізувати гучність", () => { const d = tr.buf.getChannelData(0); let p = 0; for (const v of d) p = Math.max(p, Math.abs(v)); if (p > 1e-4) lsSwap(tr, d.map((v) => (v / p) * 0.89)); }]);
    const free = LS.tracks.find((t) => t.state === "empty");
    if (free) items.push([`Копіювати на луп ${free.i + 1}`, () => { lsSetBuf(free, tr.buf.getChannelData(0).slice(), true); free.len = tr.len; free.org = tr.org; free.kind = tr.kind; free.name = tr.name + " (копія)"; free.state = "stop"; lsRender(); lsAutoSave(); }]);
    items.push(null);
    items.push(["Луп у проєкт", async () => { try { await IB.toProject(await lsMix(Math.max(1, LS.set.reps), tr), tr.name, tr.kind === "drums" ? "drums" : "other"); toast("Луп додано в проєкт."); } catch (er) { toast(er.message, true); } }]);
    items.push(["Зберегти WAV", async () => IB.save(new Blob([DSP.encodeWav(await lsMix(1, tr))], { type: "audio/wav" }), `${tr.name}.wav`)]);
  }
  if (typeof libPick === "function") items.push(["Луп або звук із бібліотеки InkBeat…", () => lsFromLib(tr)]);
  items.push(["Завантажити звук із файлу…", () => {
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = "audio/*";
    inp.onchange = async () => {
      const f = inp.files[0];
      if (!f) return;
      try {
        lsPutAudio(tr, await LS.ctx.decodeAudioData(await f.arrayBuffer()), f.name.replace(/\.[^.]+$/, ""));
      } catch (er) { toast("Не вдалося прочитати файл.", true); }
    };
    inp.click();
  }]);
  menu(e, items);
}
function lsPutAudio(tr, b, name, bpm) {
  const d = new Float32Array(b.length);
  for (let c = 0; c < b.numberOfChannels; c++) { const x = b.getChannelData(c); for (let k = 0; k < d.length; k++) d[k] += x[k] / b.numberOfChannels; }
  let data = d;
  if (LS.M) { const L = Math.max(1, Math.round(b.duration / LS.M)) * LS.M, n = Math.round(L * LS.ctx.sampleRate); data = new Float32Array(n); data.set(d.subarray(0, n)); }
  lsSetBuf(tr, data, false);
  tr.len = data.length / LS.ctx.sampleRate;
  if (!LS.M) { LS.M = tr.len; LS.bpm = bpm || LS.bpm || lsBpmFromLen(tr.len).bpm; }
  tr.org = LS.running ? LS.t0 : LS.ctx.currentTime;
  tr.name = String(name || "Звук").slice(0, 30);
  tr.state = "stop";
  lsRender(); lsAutoSave();
}
async function lsFromLib(t) {
  const r = await libPick({ title: t.i != null ? `${tr("Звук для лупа")} ${t.i + 1}` : tr("Звук із бібліотеки") });
  if (!r || !r.item) return;
  const it = r.item, loop = it.kind === "loop" && it.bpm;
  const fit = loop && LS.M && LS.bpm && Math.abs(it.bpm - LS.bpm) > 0.5 ? { factor: it.bpm / LS.bpm, semis: 0 } : null;
  try {
    toast(fit ? `${tr("Підганяю луп під темп")} ${Math.round(LS.bpm)} BPM…` : tr("Завантажую звук…"));
    const res = await fetch(libUrl(it.id, fit));
    if (!res.ok) throw new Error(tr("Звук не знайдено — можливо, набір перестворюється. Спробуйте за хвилину."));
    const b = await LS.ctx.decodeAudioData(await res.arrayBuffer());
    if (!loop && LS.M && b.duration > LS.M) return toast(tr("Звук довший за луп — оберіть коротший або спершу запишіть довший перший луп."), true);
    lsPutAudio(t, b, it.name.split(" · ").slice(1, 2).join("") || it.name, loop ? it.bpm : null);
    if (it.role === "drums" || it.role === "full" || it.role === "top" || it.role === "perc_loop") t.kind = "drums";
    lsRender();
  } catch (er) { toast(er.message, true); }
}
function lsClose() {
  if (!LS.m) return;
  if (LS.perf) lsPerfToggle();
  LS.tracks.forEach((t) => { if (t.state === "dub") lsEndDub(t, "stop"); if (t.state === "rec" || t.state === "armed") lsStop(t); lsStopSrc(t); if (t.buf) t.state = "stop"; });
  LS.running = false; clearInterval(LS.timer);
  lsMicOff();
  if (LS.set.auto && lsHasAny()) lsSaveSession();
  cancelAnimationFrame(LS.raf);
  LS.open = false;
  LS.m.hidden = true;
}
async function openBeatbox() {
  lsInit();
  LS.ctx.resume();
  LS.open = true;
  let m = document.getElementById("ls-modal");
  if (!m) {
    m = document.createElement("div");
    m.className = "modal ls-modal"; m.id = "ls-modal";
    m.innerHTML = `<div class="modal-card ls-card"><div class="modal-head"><h3>Бітбокс-студія</h3>
      <div class="ls-tabs"><button data-tab="loop" class="act">Лупстанція</button><button data-tab="set">Налаштування</button><button data-tab="abc">Абетка бітбоксу</button></div><button class="x" data-close>&times;</button></div>
      <div class="modal-body ls-body">
        <div id="ls-station">
          <div class="ls-lcd">
            <button class="btn ghost sm" id="ls-mic" data-hint="Мікрофон потрібен для запису. Найкраще — у навушниках, щоб лупи не потрапляли назад у мікрофон">🎙 Увімкнути мікрофон</button>
            <div class="ls-meter" id="ls-meter" data-hint="Рівень мікрофона. Жовтий — добре, червоний — занадто голосно"><i></i></div>
            <div class="ls-scr"><span id="ls-led" class="ls-ledd"></span><b id="ls-beatn">—</b><span id="ls-info"></span></div>
            <div class="ls-bar" id="ls-bar" data-hint="Позиція в основному лупі"><i></i></div>
            <canvas id="ls-scope" width="180" height="40"></canvas>
          </div>
          <div class="ls-units" id="ls-units"></div>
          <div class="ls-foot">
            <button class="btn primary" id="ls-all" data-hint="Пробіл">▶ Запустити все</button>
            <button class="btn ghost lp-recb" id="ls-perf" data-hint="Enter: записати виступ наживо — як вмикаєте й вимикаєте лупи">● Записати виступ</button>
            <button class="btn ghost" id="ls-exp" data-hint="Зведення або окремі лупи — у проєкт, новий проєкт чи файл">Експорт…</button>
            <button class="btn ghost" id="ls-live" data-hint="L: голос одразу звучить барабанами">🥁 Живі барабани</button>
            <button class="btn ghost" id="ls-metro" data-hint="M: метроном">⏱ Метроном</button>
            <button class="btn ghost" id="ls-cap" data-hint="P: програма весь час пам'ятає, що ви звучали. Натисніть — і останнє коло (або кілька тактів) стане лупом. Записувати заздалегідь не треба">⟲ Захопити</button>
            <span class="ls-scenes" data-hint="Сцени: клік — увімкнути збережений набір лупів з початку наступного кола (F1–F4). Правий клік або Shift+клік — запам'ятати, які лупи грають зараз (Shift+F1–F4)">${[0, 1, 2, 3].map((i) => `<button class="ls-scn" data-scn="${i}">С${i + 1}</button>`).join("")}</span>
            <span class="ls-keys muted small"><kbd>1</kbd>–<kbd>5</kbd> запис/грати/дописати · <kbd>Q</kbd>–<kbd>T</kbd> стоп · <kbd>A</kbd>–<kbd>G</kbd> стерти · <kbd>Ctrl+Z</kbd> скасувати шар · <kbd>Пробіл</kbd> усі · <kbd>M</kbd> метроном · <kbd>L</kbd> живі барабани · <kbd>P</kbd> захопити щойно зігране · <kbd>F1</kbd>–<kbd>F4</kbd> сцени · <kbd>Enter</kbd> запис виступу</span>
          </div>
        </div>
        <div id="ls-pane" hidden></div>
      </div></div>`;
    document.body.appendChild(m);
    $("[data-close]", m).onclick = lsClose;
    $$(".ls-tabs button", m).forEach((b) => b.onclick = () => lsTab(b.dataset.tab));
    $("#ls-mic", m).onclick = () => (LS.mic ? (lsMicOff(), lsRender()) : lsMicOn());
    $("#ls-all", m).onclick = lsAll;
    $("#ls-perf", m).onclick = lsPerfToggle;
    $("#ls-exp", m).onclick = lsExport;
    $("#ls-live", m).onclick = () => lsKey({ code: "KeyL", target: document.body, preventDefault() {}, stopImmediatePropagation() {} });
    $("#ls-metro", m).onclick = () => lsKey({ code: "KeyM", target: document.body, preventDefault() {}, stopImmediatePropagation() {} });
    lsUnitEvents($("#ls-units", m));
    $("#ls-cap", m).onclick = () => lsCapture();
    $$(".ls-scn", m).forEach((b) => {
      b.onclick = (e) => (e.shiftKey ? lsSceneSave(+b.dataset.scn) : lsSceneLoad(+b.dataset.scn));
      b.oncontextmenu = (e) => { e.preventDefault(); lsSceneSave(+b.dataset.scn); };
    });
  }
  LS.m = m;
  m.hidden = false;
  if (!lsHasAny() && LS.set.auto) { if (await lsLoadSession()) toast("Відновлено попередню сесію. «Нова сесія» в налаштуваннях почне з чистого аркуша."); }
  LS.tracks.forEach((t) => { if (!t.fxNodes.length) lsSetFx(t); lsApply(t); });
  lsTab("loop");
  lsRender();
  lsMidi();
  cancelAnimationFrame(LS.raf);
  LS.raf = requestAnimationFrame(lsDraw);
  if (!localStorage.getItem("inkbeat.ls.tip")) { localStorage.setItem("inkbeat.ls.tip", "1"); toast("Натисніть велику кнопку першого лупа (або клавішу 1), заграйте ритм і натисніть ще раз — луп замкнеться й гратиме. Найкраще в навушниках."); }
}
(function lsMenus() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Бітбокс-студія і лупстанція…", () => openBeatbox()]]);
  const b = document.getElementById("mode-beatbox");
  if (b) b.addEventListener("click", () => openBeatbox());
})();
