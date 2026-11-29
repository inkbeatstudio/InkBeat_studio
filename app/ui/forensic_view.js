"use strict";
const FXV = { t0: 0, t1: 10, fmin: 20, fmax: 22050, img: null, imgB: null, imgKey: "", wave: null, ov: null, req: 0, hover: null, drag: null, wipe: 0.5, pv: null };
const FXV_TOOLS = [["pointer", "Курсор", "Клік — перемістити відтворення; клік по дефекту — вибрати його"], ["time", "Час", "Виділення проміжку часу на всіх частотах"],
  ["freq", "Частоти", "Виділення смуги частот на всю довжину"], ["rect", "Прямокутник", "Виділення області час × частота"],
  ["brush", "Пензель", "Малювання області вільної форми. Розмір — повзунок поруч"], ["lasso", "Ласо", "Обведення області довільним контуром"], ["hand", "Рука", "Перетягування вигляду (H)"]];
function fxvMount(el) {
  const P = fxP();
  el.innerHTML = `<div class="fxv-tools">
      <div class="seg small" id="fxv-tool">${FXV_TOOLS.map(([k, n, h], i) => `<button data-tool="${k}" data-hint="${fxE(h)}${i < 6 ? ` (${i + 1})` : ""}">${n}</button>`).join("")}</div>
      <label class="fxv-brush" data-hint="Розмір пензля"><input type="range" id="fxv-bs" min="4" max="80" value="${P.brush || 18}"></label>
      <div class="seg small" id="fxv-scale" data-hint="Шкала частот: логарифмічна — як чує вухо; лінійна — для вузьких тонів угорі; мел — перцептивна">${[["log", "Лог"], ["lin", "Лін"], ["mel", "Мел"]].map(([k, n]) => `<button data-v="${k}">${n}</button>`).join("")}</div>
      <div class="seg small" id="fxv-mode" data-hint="Що показувати: енергію (спектр), фазову когерентність, стереокартину (червоне — ліво, синє — право, зелене — протифаза) або різницю між версіями">${[["spec", "Спектр"], ["phase", "Фаза"], ["stereo", "Стерео"], ["diff", "Різниця"]].map(([k, n]) => `<button data-v="${k}">${n}</button>`).join("")}</div>
      <select id="fxv-ch" data-hint="Канал для показу">${[["mix", "Сума L+R"], ["L", "Лівий"], ["R", "Правий"], ["S", "Різниця L−R (Side)"]].map(([k, n]) => `<option value="${k}">${n}</option>`).join("")}</select>
      <select id="fxv-ver" data-hint="Яку версію показувати"></select>
      <label data-hint="Динамічний діапазон кольорів спектрограми">Діапазон<input type="range" id="fxv-rng" min="50" max="140" step="5" value="${P.rng}"></label>
      <label class="fx-chk" data-hint="Показувати знайдені дефекти поверх спектрограми"><input type="checkbox" id="fxv-ovl"${P.overlay ? " checked" : ""}>дефекти</label>
      <label class="fx-chk" data-hint="Теплова карта щільності дефектів у часі (зверху)"><input type="checkbox" id="fxv-heat"${P.heat ? " checked" : ""}>теплова карта</label>
      <label class="fx-chk" data-hint="Порівняння до/після шторкою: ліворуч від повзунка — оригінал, праворуч — поточна версія. Тягніть білу лінію"><input type="checkbox" id="fxv-wipe"${P.wipeOn ? " checked" : ""}>до / після</label>
    </div>
    <div class="fxv-area" id="fxv-area">
      <canvas id="fxv-ov" class="fxv-ovc" data-hint="Огляд усієї доріжки. Клік або перетягування — перейти до місця"></canvas>
      <div class="fxv-ruler"><canvas id="fxv-ruler"></canvas></div>
      <div class="fxv-wavebox"><canvas id="fxv-wave"></canvas></div>
      <div class="fxv-specbox" id="fxv-specbox"><canvas id="fxv-spec"></canvas><canvas id="fxv-top"></canvas><div class="fxv-faxis" id="fxv-faxis"></div><div class="fxv-hover" id="fxv-hover" hidden></div><div class="fxv-load" id="fxv-load" hidden><span class="fx-spin"></span></div></div>
    </div>
    <div class="fxv-trans" id="fxv-trans"></div>`;
  fxvBind();
  fxvSyncControls();
  fxvRefresh(true);
  if (typeof fxaMountTransport === "function") fxaMountTransport(document.getElementById("fxv-trans"));
}
function fxvSyncControls() {
  const P = fxP();
  const set = (id, v) => { const g = document.getElementById(id); if (g) for (const b of g.children) b.classList.toggle("active", b.dataset.v === v || b.dataset.tool === v); };
  set("fxv-tool", P.tool);
  set("fxv-scale", P.scale);
  set("fxv-mode", P.mode);
  const ch = document.getElementById("fxv-ch");
  if (ch) ch.value = P.ch;
  const bs = document.querySelector(".fxv-brush");
  if (bs) bs.hidden = P.tool !== "brush";
  const t = fxTrack();
  const vs = document.getElementById("fxv-ver");
  if (vs && t) {
    const opts = [["cur", `Поточна (v${t.cur})`]].concat(t.versions.filter((v) => v.v !== t.cur).map((v) => [String(v.v), `v${v.v} · ${v.label}`]));
    if (t.pending) opts.push(["cand", "Кандидат автовідновлення"]);
    if (!opts.some((o) => o[0] === FXV.ver)) FXV.ver = "cur";
    vs.innerHTML = opts.map(([v, n]) => `<option value="${v}"${FXV.ver === v ? " selected" : ""}>${fxE(n)}</option>`).join("");
  }
}
function fxvTool(k) {
  fxP().tool = k;
  fxSave();
  fxvSyncControls();
  const top = document.getElementById("fxv-top");
  if (top) top.style.cursor = k === "hand" ? "grab" : k === "pointer" ? "default" : "crosshair";
}
function fxvBind() {
  const P = fxP();
  const area = document.getElementById("fxv-area").parentElement;
  area.querySelector(".fxv-tools").onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const g = b.parentElement.id;
    if (g === "fxv-tool") return fxvTool(b.dataset.tool);
    if (g === "fxv-scale") { P.scale = b.dataset.v; FXV.fmin = P.scale === "lin" ? 0 : 20; }
    else if (g === "fxv-mode") {
      P.mode = b.dataset.v;
      if (P.mode === "diff" && fxTrack() && fxTrack().cur === 0 && !fxTrack().pending) toast("Різниця покаже, що змінила обробка. Ця доріжка ще не оброблялась — зображення буде порожнім.");
    } else return;
    fxSave();
    fxvSyncControls();
    fxvLoad();
  };
  area.querySelector(".fxv-tools").onchange = (e) => {
    const id = e.target.id;
    if (id === "fxv-ch") P.ch = e.target.value;
    else if (id === "fxv-ver") { FXV.ver = e.target.value; FXV.ov = null; fxvLoadOverview(); }
    else if (id === "fxv-rng") P.rng = +e.target.value;
    else if (id === "fxv-ovl") { P.overlay = e.target.checked; fxSave(); return fxvDraw(); }
    else if (id === "fxv-heat") { P.heat = e.target.checked; fxSave(); return fxvDraw(); }
    else if (id === "fxv-wipe") P.wipeOn = e.target.checked;
    else if (id === "fxv-bs") { P.brush = +e.target.value; fxSave(); return; }
    else return;
    fxSave();
    fxvLoad();
  };
  const top = document.getElementById("fxv-top");
  top.addEventListener("wheel", fxvWheel, { passive: false });
  top.addEventListener("pointerdown", fxvDown);
  top.addEventListener("pointermove", fxvMove);
  top.addEventListener("pointerleave", () => { FXV.hover = null; document.getElementById("fxv-hover").hidden = true; fxvDraw(); });
  top.addEventListener("dblclick", (e) => {
    const a = fxvArtAt(e);
    if (a) { FX.art = a; fxvJump(a); fxRenderPanel(); }
  });
  top.addEventListener("contextmenu", fxvContext);
  const ov = document.getElementById("fxv-ov");
  const ovGo = (e) => {
    const t = fxTrack();
    if (!t) return;
    const r = ov.getBoundingClientRect();
    const c = (e.clientX - r.left) / r.width * t.duration;
    const w = FXV.t1 - FXV.t0;
    FXV.t0 = clamp(c - w / 2, 0, Math.max(0, t.duration - w));
    FXV.t1 = FXV.t0 + w;
    fxvDraw();
    fxvLoadSoon();
  };
  ov.addEventListener("pointerdown", (e) => {
    ov.setPointerCapture(e.pointerId);
    ovGo(e);
    const mv = (ev) => ovGo(ev);
    const up = () => { ov.removeEventListener("pointermove", mv); ov.removeEventListener("pointerup", up); };
    ov.addEventListener("pointermove", mv);
    ov.addEventListener("pointerup", up);
  });
  document.getElementById("fxv-wave").addEventListener("pointerdown", (e) => {
    const r = e.target.getBoundingClientRect();
    typeof fxaSeek === "function" && fxaSeek(FXV.t0 + (e.clientX - r.left) / r.width * (FXV.t1 - FXV.t0));
  });
  document.getElementById("fxv-ruler").addEventListener("pointerdown", (e) => {
    const r = e.target.getBoundingClientRect();
    typeof fxaSeek === "function" && fxaSeek(FXV.t0 + (e.clientX - r.left) / r.width * (FXV.t1 - FXV.t0));
  });
  fxvTool(P.tool);
}
function fxvResize() {
  clearTimeout(fxvResize.t);
  fxvResize.t = setTimeout(() => { fxvLoad(); fxvLoadOverview(); }, 120);
}
function fxvRefresh(reset) {
  const t = fxTrack();
  if (!t || !document.getElementById("fxv-spec")) return;
  if (reset || FXV.tid !== t.id) {
    FXV.tid = t.id;
    FXV.t0 = 0;
    FXV.t1 = t.duration;
    FXV.fmin = fxP().scale === "lin" ? 0 : 20;
    FXV.fmax = t.sr / 2;
    FXV.ver = "cur";
  }
  FXV.t1 = Math.min(FXV.t1, t.duration);
  FXV.ov = null;
  FXV.arts = null;
  fxvSyncControls();
  fxvLoad();
  fxvLoadOverview();
  fxvLoadArts();
}
async function fxvLoadArts() {
  const t = fxTrack();
  if (!t) return;
  const v = FXV.ver === "cur" || !FXV.ver ? t.cur : FXV.ver === "cand" ? null : +FXV.ver;
  if (v === null) {
    const rep = await api.get(fxS(`/t/${t.id}/pending`)).catch(() => ({}));
    FXV.arts = rep.artifacts_after || [];
  } else {
    const a = await fxAnalysis(t.id, v);
    FXV.arts = a ? a.artifacts : [];
  }
  fxvDraw();
}
function fxvCanvas(id) {
  const c = document.getElementById(id);
  if (!c) return null;
  const r = c.parentElement.getBoundingClientRect();
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const w = Math.max(16, Math.round(r.width)), h = Math.max(16, Math.round(c.id === "fxv-ov" ? 46 : r.height));
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
    c.style.width = w + "px";
    c.style.height = h + "px";
  }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { c, g, w, h, dpr };
}
function fxvVer() {
  const t = fxTrack();
  return !FXV.ver || FXV.ver === "cur" ? "cur" : FXV.ver;
}
function fxvSpecUrl(v, w, h, extra = "") {
  const P = fxP(), t = fxTrack();
  return fxS(`/t/${t.id}/spec?v=${v}&t0=${FXV.t0.toFixed(4)}&t1=${FXV.t1.toFixed(4)}&w=${w}&h=${h}&scale=${P.scale}&mode=${P.mode}&ch=${P.ch}&rng=${P.rng}&fmin=${FXV.fmin}&fmax=${FXV.fmax}${P.mode === "diff" ? `&vb=0` : ""}&k=${t.cur}${extra}`);
}
function fxvLoadSoon() {
  clearTimeout(fxvLoadSoon.t);
  fxvLoadSoon.t = setTimeout(fxvLoad, 140);
}
function fxvImg(url) {
  return new Promise((res, rej) => {
    const im = new Image();
    im.onload = () => res(im);
    im.onerror = async () => {
      const r = await fetch(url).catch(() => null);
      const j = r ? await r.json().catch(() => ({})) : {};
      rej(new Error(j.error || "Не вдалося побудувати спектрограму."));
    };
    im.src = url;
  });
}
async function fxvLoad() {
  const t = fxTrack();
  const box = document.getElementById("fxv-specbox");
  if (!t || !box) return;
  const P = fxP();
  const cs = fxvCanvas("fxv-spec");
  fxvCanvas("fxv-top");
  if (!cs) return;
  const W = Math.min(2400, Math.round(cs.w * cs.dpr)), H = Math.min(1400, Math.round(cs.h * cs.dpr));
  const id = ++FXV.req;
  const view = { t0: FXV.t0, t1: FXV.t1, fmin: FXV.fmin, fmax: FXV.fmax, scale: P.scale };
  const ld = document.getElementById("fxv-load");
  const lt = setTimeout(() => { if (ld && id === FXV.req) ld.hidden = false; }, 250);
  fxvLoadWave();
  try {
    const v = fxvVer();
    const jobs = [fxvImg(fxvSpecUrl(v, W, H))];
    if (P.wipeOn && P.mode !== "diff") jobs.push(fxvImg(fxvSpecUrl(0, W, H)));
    const [im, imB] = await Promise.all(jobs);
    if (id !== FXV.req) return;
    FXV.img = { im, view };
    FXV.imgB = imB ? { im: imB, view } : null;
    fxvDraw();
  } catch (e) {
    if (id === FXV.req) toast(e.message, true);
  } finally {
    clearTimeout(lt);
    if (ld && id === FXV.req) ld.hidden = true;
  }
}
async function fxvLoadWave() {
  const t = fxTrack();
  const cw = fxvCanvas("fxv-wave");
  if (!t || !cw) return;
  const key = `${t.id}:${fxvVer()}:${t.cur}:${FXV.t0}:${FXV.t1}:${cw.w}`;
  if (FXV.waveKey === key) return fxvDrawWave();
  const r = await api.get(fxS(`/t/${t.id}/wave?v=${fxvVer()}&t0=${FXV.t0}&t1=${FXV.t1}&w=${cw.w}`)).catch(() => null);
  if (!r) return;
  FXV.wave = r;
  FXV.waveKey = key;
  fxvDrawWave();
}
async function fxvLoadOverview() {
  const t = fxTrack();
  const c = fxvCanvas("fxv-ov");
  if (!t || !c) return;
  const url = fxS(`/t/${t.id}/overview?v=${fxvVer()}&w=${Math.round(c.w * c.dpr)}&h=${Math.round(46 * c.dpr)}&k=${t.cur}`);
  try {
    FXV.ov = await fxvImg(url);
    fxvDrawOverview();
  } catch (e) {
  }
}
function fxvX(t, w) { return (t - FXV.t0) / (FXV.t1 - FXV.t0) * w; }
function fxvT(x, w) { return FXV.t0 + x / w * (FXV.t1 - FXV.t0); }
function fxvYn(f, v) {
  v = v || { fmin: FXV.fmin, fmax: FXV.fmax, scale: fxP().scale };
  const mel = (x) => 2595 * Math.log10(1 + x / 700);
  if (v.scale === "lin") return 1 - (f - v.fmin) / (v.fmax - v.fmin);
  if (v.scale === "mel") return 1 - (mel(f) - mel(v.fmin)) / (mel(v.fmax) - mel(v.fmin));
  const lo = Math.max(v.fmin, 1);
  return 1 - Math.log(Math.max(f, 1e-3) / lo) / Math.log(v.fmax / lo);
}
function fxvF(yn) {
  const P = fxP(), q = 1 - yn;
  if (P.scale === "lin") return FXV.fmin + q * (FXV.fmax - FXV.fmin);
  if (P.scale === "mel") {
    const mel = (x) => 2595 * Math.log10(1 + x / 700), imel = (m) => 700 * (10 ** (m / 2595) - 1);
    return imel(mel(FXV.fmin) + q * (mel(FXV.fmax) - mel(FXV.fmin)));
  }
  const lo = Math.max(FXV.fmin, 1);
  return lo * (FXV.fmax / lo) ** q;
}
function fxvDraw() {
  const cs = fxvCanvas("fxv-spec"), ct = fxvCanvas("fxv-top");
  if (!cs || !ct) return;
  const { g, w, h } = cs;
  g.fillStyle = "#07080b";
  g.fillRect(0, 0, w, h);
  const P = fxP();
  const drawImg = (I, clipX0, clipX1) => {
    if (!I) return;
    const v = I.view;
    const sx0 = (FXV.t0 - v.t0) / (v.t1 - v.t0), sx1 = (FXV.t1 - v.t0) / (v.t1 - v.t0);
    const same = v.fmin === FXV.fmin && v.fmax === FXV.fmax && v.scale === P.scale;
    const iw = I.im.naturalWidth, ih = I.im.naturalHeight;
    g.save();
    g.beginPath();
    g.rect(clipX0, 0, clipX1 - clipX0, h);
    g.clip();
    g.imageSmoothingEnabled = true;
    if (same) {
      const dx0 = -sx0 / (sx1 - sx0) * w, dw = w / (sx1 - sx0);
      g.drawImage(I.im, 0, 0, iw, ih, dx0, 0, dw, h);
    } else {
      const y0 = fxvYn(v.fmax) * h, y1 = fxvYn(v.fmin) * h;
      const dx0 = -sx0 / (sx1 - sx0) * w, dw = w / (sx1 - sx0);
      if (isFinite(y0) && isFinite(y1)) g.drawImage(I.im, 0, 0, iw, ih, dx0, y0, dw, y1 - y0);
    }
    g.restore();
  };
  if (P.wipeOn && FXV.imgB && P.mode !== "diff") {
    const xw = FXV.wipe * w;
    drawImg(FXV.imgB, 0, xw);
    drawImg(FXV.img, xw, w);
  } else drawImg(FXV.img, 0, w);
  fxvDrawAxis(h);
  fxvDrawTop(ct);
  fxvDrawWave();
  fxvDrawRuler();
  fxvDrawOverview();
}
function fxvDrawAxis(h) {
  const el = document.getElementById("fxv-faxis");
  if (!el) return;
  const P = fxP();
  const ticks = P.scale === "lin" ? [0, 2000, 4000, 6000, 8000, 10000, 12000, 14000, 16000, 18000, 20000, 22000, 24000, 30000, 40000] : [30, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 15000, 20000, 30000, 40000];
  el.innerHTML = ticks.filter((f) => f >= FXV.fmin && f <= FXV.fmax).map((f) => `<span style="top:${(fxvYn(f) * h).toFixed(1)}px">${f >= 1000 ? f / 1000 + "k" : f}</span>`).join("");
}
function fxvArtColor(a, alpha) {
  const st = fxArtStatus(a);
  if (st === "dismissed") return `rgba(140,145,160,${alpha * 0.6})`;
  if (st === "fixed") return `rgba(74,222,128,${alpha})`;
  return a.certainty === "confirmed" ? `rgba(255,93,108,${alpha})` : a.certainty === "probable" ? `rgba(255,181,71,${alpha})` : `rgba(120,170,255,${alpha})`;
}
function fxvVisibleArts() {
  if (!FXV.arts) return [];
  const f = FX.filt;
  return FXV.arts.filter((a) => f.cert[a.certainty] && a.severity >= f.sev && (!f.cat || a.category === f.cat) && (!f.hideDismissed || fxArtStatus(a) !== "dismissed"));
}
function fxvArtRect(a, w, h) {
  let x0 = fxvX(a.t0, w), x1 = fxvX(a.t1, w);
  if (x1 - x0 < 3) { const c = (x0 + x1) / 2; x0 = c - 1.5; x1 = c + 1.5; }
  let y0 = 0, y1 = h;
  if (a.f_lo !== null && a.f_lo !== undefined && a.f_hi) {
    y0 = clamp(fxvYn(a.f_hi) * h, 0, h);
    y1 = clamp(fxvYn(Math.max(a.f_lo, FXV.fmin || 1)) * h, 0, h);
    if (y1 - y0 < 3) { const c = (y0 + y1) / 2; y0 = c - 1.5; y1 = c + 1.5; }
  }
  return [x0, y0, x1, y1];
}
function fxvDrawTop(ct) {
  const { g, w, h } = ct;
  g.clearRect(0, 0, w, h);
  const P = fxP();
  const arts = fxvVisibleArts();
  if (P.heat && arts.length) {
    const bins = Math.max(20, Math.round(w / 6));
    const d = new Float32Array(bins);
    for (const a of arts) {
      const b0 = Math.floor(clamp((a.t0 - FXV.t0) / (FXV.t1 - FXV.t0), 0, 0.9999) * bins), b1 = Math.floor(clamp((a.t1 - FXV.t0) / (FXV.t1 - FXV.t0), 0, 0.9999) * bins);
      if (a.t1 < FXV.t0 || a.t0 > FXV.t1) continue;
      for (let b = b0; b <= b1; b++) d[b] += a.severity * (a.certainty === "confirmed" ? 1 : a.certainty === "probable" ? 0.6 : 0.3);
    }
    const mx = Math.max(...d) || 1;
    for (let b = 0; b < bins; b++) {
      if (!d[b]) continue;
      const v = d[b] / mx;
      g.fillStyle = `rgba(255,${Math.round(200 - 160 * v)},60,${0.15 + 0.55 * v})`;
      g.fillRect(b / bins * w, 0, w / bins + 0.5, 10);
      g.fillStyle = `rgba(255,${Math.round(200 - 160 * v)},60,${0.05 + 0.12 * v})`;
      g.fillRect(b / bins * w, 10, w / bins + 0.5, h - 10);
    }
  }
  if (P.overlay) {
    for (const a of arts) {
      if (a.t1 < FXV.t0 || a.t0 > FXV.t1) continue;
      const [x0, y0, x1, y1] = fxvArtRect(a, w, h);
      const cur = FX.art && FX.art.id === a.id;
      g.fillStyle = fxvArtColor(a, cur ? 0.28 : 0.12);
      g.fillRect(x0, y0, x1 - x0, y1 - y0);
      g.strokeStyle = fxvArtColor(a, cur ? 1 : 0.75);
      g.lineWidth = cur ? 2 : 1;
      g.setLineDash(a.certainty === "hypothesis" ? [4, 3] : []);
      g.strokeRect(x0 + 0.5, y0 + 0.5, x1 - x0 - 1, y1 - y0 - 1);
      g.setLineDash([]);
      if (x1 - x0 > 46 || cur) {
        g.fillStyle = fxvArtColor(a, 1);
        g.font = "11px " + getComputedStyle(document.body).fontFamily;
        g.fillText(a.name, x0 + 3, Math.max(12, y0 + 12));
      }
    }
  }
  const s = FX.sel;
  if (s) {
    g.save();
    g.fillStyle = "rgba(79,209,197,.16)";
    g.strokeStyle = "rgba(79,209,197,.95)";
    g.lineWidth = 1.5;
    if (s.type === "rect") {
      const x0 = s.t0 !== undefined ? fxvX(s.t0, w) : 0, x1 = s.t1 !== undefined ? fxvX(s.t1, w) : w;
      const y0 = s.f_hi ? fxvYn(s.f_hi) * h : 0, y1 = s.f_lo ? fxvYn(Math.max(s.f_lo, 1)) * h : h;
      g.fillRect(x0, y0, x1 - x0, y1 - y0);
      g.strokeRect(x0, y0, x1 - x0, y1 - y0);
    } else if (s.type === "poly" && s.poly.length) {
      g.beginPath();
      s.poly.forEach(([t, f], i) => (i ? g.lineTo : g.moveTo).call(g, fxvX(t, w), fxvYn(f) * h));
      g.closePath();
      g.fill();
      g.stroke();
    } else if (s.type === "brush") {
      const tsec = (FXV.t1 - FXV.t0) / w;
      for (const [t, f, r] of s.brush) {
        const rx = r[0] / tsec;
        const ry = Math.abs(fxvYn(f * 2 ** r[1]) - fxvYn(f)) * h;
        g.beginPath();
        g.ellipse(fxvX(t, w), fxvYn(f) * h, Math.max(1, rx), Math.max(1, ry), 0, 0, Math.PI * 2);
        g.fill();
      }
    }
    g.restore();
  }
  if (P.wipeOn && FXV.imgB && P.mode !== "diff") {
    const x = FXV.wipe * w;
    g.fillStyle = "#fff";
    g.fillRect(x - 1, 0, 2, h);
    g.fillStyle = "rgba(0,0,0,.6)";
    g.fillRect(x - 46, 4, 40, 16);
    g.fillRect(x + 6, 4, 40, 16);
    g.fillStyle = "#fff";
    g.font = "11px sans-serif";
    g.fillText("до", x - 34, 16);
    g.fillText("після", x + 12, 16);
  }
  const pos = typeof fxaPos === "function" ? fxaPos() : null;
  if (pos !== null && pos >= FXV.t0 && pos <= FXV.t1) {
    const x = fxvX(pos, w);
    g.fillStyle = "#ffb547";
    g.fillRect(x - 0.75, 0, 1.5, h);
  }
  if (FXV.hover) {
    g.strokeStyle = "rgba(255,255,255,.25)";
    g.lineWidth = 1;
    g.beginPath();
    g.moveTo(FXV.hover.x + 0.5, 0);
    g.lineTo(FXV.hover.x + 0.5, h);
    g.moveTo(0, FXV.hover.y + 0.5);
    g.lineTo(w, FXV.hover.y + 0.5);
    g.stroke();
  }
}
function fxvDrawWave() {
  const c = fxvCanvas("fxv-wave");
  if (!c) return;
  const { g, w, h } = c;
  g.fillStyle = "#0b0c10";
  g.fillRect(0, 0, w, h);
  const W = FXV.wave;
  const t = fxTrack();
  if (W && t && FXV.waveKey && FXV.waveKey.endsWith(`:${FXV.t0}:${FXV.t1}:${w}`)) {
    const n = W.length;
    let pk = 0;
    for (const ch of W) for (let i = 0; i < ch.max.length; i++) pk = Math.max(pk, ch.max[i], -ch.min[i]);
    const zoom = pk > 1e-4 ? Math.min(40, Math.max(1, 0.92 / pk)) : 1;
    W.forEach((ch, k) => {
      const mid = h * (k + 0.5) / n, amp = (h / n / 2 - 2) * zoom;
      g.fillStyle = k ? "rgba(120,170,255,.75)" : "rgba(79,209,197,.8)";
      for (let i = 0; i < ch.max.length; i++) {
        const y0 = mid - ch.max[i] * amp, y1 = mid - ch.min[i] * amp;
        g.fillRect(i * w / ch.max.length, y0, Math.max(1, w / ch.max.length), Math.max(1, y1 - y0));
      }
      if (zoom < 1.05) {
        g.fillStyle = "rgba(255,93,108,.5)";
        g.fillRect(0, mid - amp, w, 0.5);
        g.fillRect(0, mid + amp, w, 0.5);
      }
    });
    if (zoom >= 1.05) {
      g.fillStyle = "rgba(139,145,163,.9)";
      g.font = "10px sans-serif";
      g.fillText(`×${zoom.toFixed(zoom < 10 ? 1 : 0)} (пік ${(20 * Math.log10(pk)).toFixed(1)} дБFS)`, 4, 11);
    }
  }
  const s = FX.sel;
  if (s && s.type === "rect" && s.t0 !== undefined) {
    g.fillStyle = "rgba(79,209,197,.15)";
    g.fillRect(fxvX(s.t0, w), 0, fxvX(s.t1, w) - fxvX(s.t0, w), h);
  }
  const pos = typeof fxaPos === "function" ? fxaPos() : null;
  if (pos !== null && pos >= FXV.t0 && pos <= FXV.t1) {
    g.fillStyle = "#ffb547";
    g.fillRect(fxvX(pos, w) - 0.75, 0, 1.5, h);
  }
}
function fxvDrawRuler() {
  const c = fxvCanvas("fxv-ruler");
  if (!c) return;
  const { g, w, h } = c;
  g.clearRect(0, 0, w, h);
  const span = FXV.t1 - FXV.t0;
  const steps = [0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300];
  const st = steps.find((s) => s / span * w >= 70) || 600;
  g.fillStyle = "#8b91a3";
  g.font = "10.5px " + getComputedStyle(document.body).fontFamily;
  g.strokeStyle = "#2f3442";
  for (let t = Math.ceil(FXV.t0 / st) * st; t <= FXV.t1; t += st) {
    const x = fxvX(t, w);
    g.beginPath();
    g.moveTo(x + 0.5, h - 6);
    g.lineTo(x + 0.5, h);
    g.stroke();
    const m = Math.floor(t / 60), s = t - m * 60;
    g.fillText(st < 1 ? `${m}:${s.toFixed(st < 0.01 ? 3 : st < 0.1 ? 2 : 1).padStart(st < 0.01 ? 6 : st < 0.1 ? 5 : 4, "0")}` : `${m}:${String(Math.round(s)).padStart(2, "0")}`, x + 3, h - 6);
  }
}
function fxvDrawOverview() {
  const c = fxvCanvas("fxv-ov");
  const t = fxTrack();
  if (!c || !t) return;
  const { g, w, h } = c;
  g.fillStyle = "#07080b";
  g.fillRect(0, 0, w, h);
  if (FXV.ov) g.drawImage(FXV.ov, 0, 0, w, h);
  if (FXV.arts && fxP().overlay) {
    for (const a of fxvVisibleArts()) {
      g.fillStyle = fxvArtColor(a, 0.9);
      g.fillRect(a.t0 / t.duration * w, h - 5, Math.max(1.5, (a.t1 - a.t0) / t.duration * w), 5);
    }
  }
  const x0 = FXV.t0 / t.duration * w, x1 = FXV.t1 / t.duration * w;
  g.fillStyle = "rgba(0,0,0,.45)";
  g.fillRect(0, 0, x0, h);
  g.fillRect(x1, 0, w - x1, h);
  g.strokeStyle = "#ffb547";
  g.lineWidth = 1.5;
  g.strokeRect(x0 + 0.5, 0.5, Math.max(2, x1 - x0) - 1, h - 1);
  const pos = typeof fxaPos === "function" ? fxaPos() : null;
  if (pos !== null) { g.fillStyle = "#fff"; g.fillRect(pos / t.duration * w, 0, 1, h); }
}
function fxvZoom(f, tc) {
  const t = fxTrack();
  if (!t) return;
  tc = tc === undefined ? (FXV.t0 + FXV.t1) / 2 : tc;
  const w = clamp((FXV.t1 - FXV.t0) * f, 0.01, t.duration);
  const a = (tc - FXV.t0) / (FXV.t1 - FXV.t0);
  FXV.t0 = clamp(tc - a * w, 0, Math.max(0, t.duration - w));
  FXV.t1 = FXV.t0 + w;
  fxvDraw();
  fxvLoadSoon();
}
function fxvFit() {
  const t = fxTrack();
  if (!t) return;
  FXV.t0 = 0;
  FXV.t1 = t.duration;
  FXV.fmin = fxP().scale === "lin" ? 0 : 20;
  FXV.fmax = t.sr / 2;
  fxvDraw();
  fxvLoad();
}
function fxvWheel(e) {
  e.preventDefault();
  const t = fxTrack();
  if (!t) return;
  const r = e.currentTarget.getBoundingClientRect();
  const x = e.clientX - r.left, y = e.clientY - r.top;
  const d = e.deltaY || e.deltaX;
  if (e.altKey) {
    const fc = fxvF(y / r.height);
    const k = d > 0 ? 1.25 : 0.8;
    const P = fxP();
    if (P.scale === "lin") {
      FXV.fmin = clamp(fc - (fc - FXV.fmin) * k, 0, t.sr / 2 - 50);
      FXV.fmax = clamp(fc + (FXV.fmax - fc) * k, FXV.fmin + 50, t.sr / 2);
    } else {
      const lo = Math.max(FXV.fmin, 10);
      FXV.fmin = clamp(fc * (lo / fc) ** k, 10, t.sr / 2 / 2);
      FXV.fmax = clamp(fc * (FXV.fmax / fc) ** k, FXV.fmin * 1.5, t.sr / 2);
    }
    fxvDraw();
    return fxvLoadSoon();
  }
  if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
    const span = FXV.t1 - FXV.t0;
    const dt = (d > 0 ? 1 : -1) * span * 0.12;
    FXV.t0 = clamp(FXV.t0 + dt, 0, Math.max(0, t.duration - span));
    FXV.t1 = FXV.t0 + span;
    fxvDraw();
    return fxvLoadSoon();
  }
  fxvZoom(d > 0 ? 1.25 : 0.8, fxvT(x, r.width));
}
function fxvPt(e) {
  const r = document.getElementById("fxv-top").getBoundingClientRect();
  const x = clamp(e.clientX - r.left, 0, r.width), y = clamp(e.clientY - r.top, 0, r.height);
  return { x, y, w: r.width, h: r.height, t: fxvT(x, r.width), f: fxvF(y / r.height) };
}
function fxvArtAt(e) {
  const p = fxvPt(e);
  let best = null, ba = Infinity;
  for (const a of fxvVisibleArts()) {
    const [x0, y0, x1, y1] = fxvArtRect(a, p.w, p.h);
    if (p.x >= x0 - 2 && p.x <= x1 + 2 && p.y >= y0 - 2 && p.y <= y1 + 2) {
      const ar = (x1 - x0) * (y1 - y0);
      if (ar < ba) { ba = ar; best = a; }
    }
  }
  return best;
}
function fxvDown(e) {
  const P = fxP();
  const top = e.currentTarget;
  const p = fxvPt(e);
  if (P.wipeOn && FXV.imgB && Math.abs(p.x - FXV.wipe * p.w) < 6) {
    top.setPointerCapture(e.pointerId);
    const mv = (ev) => { FXV.wipe = clamp(fxvPt(ev).x / p.w, 0.02, 0.98); fxvDraw(); };
    const up = () => { top.removeEventListener("pointermove", mv); top.removeEventListener("pointerup", up); };
    top.addEventListener("pointermove", mv);
    top.addEventListener("pointerup", up);
    return;
  }
  const tool = e.button === 1 ? "hand" : P.tool;
  if (e.button === 2) return;
  e.preventDefault();
  top.setPointerCapture(e.pointerId);
  const t = fxTrack();
  if (tool === "pointer") {
    const a = fxvArtAt(e);
    if (a) { FX.art = a; fxRenderPanel(); }
    typeof fxaSeek === "function" && fxaSeek(p.t);
    fxvDraw();
    return;
  }
  let mv;
  if (tool === "hand") {
    const v0 = { t0: FXV.t0, t1: FXV.t1, fmin: FXV.fmin, fmax: FXV.fmax };
    top.style.cursor = "grabbing";
    mv = (ev) => {
      const q = fxvPt(ev);
      const span = v0.t1 - v0.t0;
      FXV.t0 = clamp(v0.t0 - (ev.clientX - e.clientX) / p.w * span, 0, Math.max(0, t.duration - span));
      FXV.t1 = FXV.t0 + span;
      fxvDraw();
    };
  } else if (tool === "time" || tool === "freq" || tool === "rect") {
    mv = (ev) => {
      const q = fxvPt(ev);
      const s = { type: "rect" };
      if (tool !== "freq") { s.t0 = Math.max(0, Math.min(p.t, q.t)); s.t1 = Math.min(t.duration, Math.max(p.t, q.t)); }
      else { s.t0 = 0; s.t1 = t.duration; }
      if (tool !== "time") { s.f_lo = Math.max(0, Math.min(p.f, q.f)); s.f_hi = Math.min(t.sr / 2, Math.max(p.f, q.f)); }
      FX.sel = s;
      fxvDraw();
    };
  } else if (tool === "lasso") {
    FX.sel = { type: "poly", poly: [[p.t, p.f]] };
    mv = (ev) => {
      const q = fxvPt(ev);
      const last = FX.sel.poly[FX.sel.poly.length - 1];
      if (Math.abs(fxvX(last[0], p.w) - q.x) + Math.abs(fxvYn(last[1]) * p.h - q.y) > 4) FX.sel.poly.push([q.t, q.f]);
      fxvDraw();
    };
  } else if (tool === "brush") {
    if (!FX.sel || FX.sel.type !== "brush" || !e.shiftKey) FX.sel = { type: "brush", brush: [] };
    const r = P.brush || 18;
    const add = (q) => {
      const rt = r * (FXV.t1 - FXV.t0) / q.w;
      const fTop = fxvF(Math.max(0, q.y - r) / q.h);
      const ro = Math.max(0.02, Math.abs(Math.log2(fTop / Math.max(q.f, 1))));
      FX.sel.brush.push([q.t, q.f, [rt, ro]]);
      fxvDraw();
    };
    add(p);
    mv = (ev) => add(fxvPt(ev));
  }
  const up = () => {
    top.removeEventListener("pointermove", mv);
    top.removeEventListener("pointerup", up);
    fxvTool(P.tool);
    if (tool === "hand") return fxvLoad();
    if (FX.sel && FX.sel.type === "rect" && FX.sel.t1 - FX.sel.t0 < 0.002 && !(FX.sel.f_hi - FX.sel.f_lo > 1)) { FX.sel = null; typeof fxaSeek === "function" && fxaSeek(p.t); }
    if (FX.sel && FX.sel.type === "poly" && FX.sel.poly.length < 3) FX.sel = null;
    fxvDraw();
    fxvSelInfo();
  };
  top.addEventListener("pointermove", mv);
  top.addEventListener("pointerup", up);
}
function fxvSelInfo() {
  const el = document.getElementById("fxa-selinfo");
  if (!el) return;
  const s = FX.sel;
  if (!s) { el.textContent = "Виділення немає"; return; }
  if (s.type === "rect") el.textContent = `${fxTime(s.t0)} – ${fxTime(s.t1)} (${(s.t1 - s.t0).toFixed(3)} с)${s.f_hi ? ` · ${fxHz(s.f_lo)}–${fxHz(s.f_hi)}` : ""}`;
  else if (s.type === "poly") el.textContent = `Ласо: ${s.poly.length} точок`;
  else el.textContent = `Пензель: ${s.brush.length} мазків (Shift — додати)`;
  if (fxP().tab === "restore") fxRenderPanel();
}
let _fxvProbeT = 0;
function fxvMove(e) {
  const p = fxvPt(e);
  FXV.hover = p;
  fxvDraw();
  const box = document.getElementById("fxv-hover");
  const a = fxvArtAt(e);
  const html = (db) => `<b>${fxTime(p.t)}</b> · <b>${fxHz(p.f)}</b>${db ? ` · ${db.db} дБ${db.note ? ` · ${fxE(db.note)}` : ""}` : ""}${a ? `<br><span class="${FX_CERT[a.certainty][1]}">${fxE(a.name)}</span> · ${FX_CERT[a.certainty][0]} · ${FX_SEV[a.severity]}<br><span class="muted">${fxE((a.explain || "").slice(0, 120))}</span>` : ""}`;
  box.innerHTML = html(FXV.probe && Math.abs(FXV.probe.t - p.t) < (FXV.t1 - FXV.t0) / 200 && Math.abs(Math.log2(FXV.probe.f / p.f)) < 0.05 ? FXV.probe : null);
  box.hidden = false;
  const bw = box.offsetWidth;
  box.style.left = (p.x + 14 + bw > p.w ? p.x - bw - 10 : p.x + 14) + "px";
  box.style.top = Math.min(p.y + 14, p.h - box.offsetHeight - 4) + "px";
  const now = performance.now();
  if (now - _fxvProbeT > 140) {
    _fxvProbeT = now;
    const t = fxTrack();
    api.get(fxS(`/t/${t.id}/probe?v=${fxvVer()}&t=${p.t.toFixed(4)}&f=${p.f.toFixed(1)}&ch=${fxP().ch}`)).then((r) => {
      FXV.probe = r;
      if (FXV.hover && FXV.hover.t === p.t) box.innerHTML = html(r);
    }).catch(() => {});
  }
}
function fxvContext(e) {
  e.preventDefault();
  const p = fxvPt(e);
  const a = fxvArtAt(e);
  const items = [];
  if (a) {
    items.push([`«${a.name}» — деталі`, () => { FX.art = a; fxP().tab = "arts"; fxRenderPanel(); fxvDraw(); }]);
    if (FX_TYPE_ALGO[a.type]) items.push(["Виправити цей дефект…", () => fxFixArt(a)]);
    items.push(["Прослухати дефект", () => typeof fxaPlayRange === "function" && fxaPlayRange(Math.max(0, a.t0 - 0.5), a.t1 + 0.5)]);
    items.push(null);
  }
  if (FX.sel) {
    items.push(["Відновити виділене…", () => { fxP().tab = "restore"; fxP().scope = "sel"; fxRenderPanel(); }]);
    items.push(["Приглушити виділене", () => { FX.restoreAlgo = "specatten"; fxP().tab = "restore"; fxP().scope = "sel"; fxRenderPanel(); }]);
    items.push(["Заповнити виділене з сусідніх ділянок", () => { FX.restoreAlgo = "specinterp"; fxP().tab = "restore"; fxP().scope = "sel"; fxRenderPanel(); }]);
    items.push(["Слухати виділене", () => typeof fxaPlaySel === "function" && fxaPlaySel()]);
    items.push(["Наблизити до виділення", () => fxvZoomSel()]);
    items.push(["Зняти виділення", () => { FX.sel = null; fxvDraw(); fxvSelInfo(); }]);
    items.push(null);
  }
  items.push(["Відтворити звідси", () => typeof fxaPlayFrom === "function" && fxaPlayFrom(p.t)]);
  items.push(["Показати всю доріжку  (0)", () => fxvFit()]);
  menu(e, items);
}
function fxvZoomSel() {
  const s = FX.sel;
  if (!s) return;
  let t0, t1, f0, f1;
  if (s.type === "rect") { t0 = s.t0; t1 = s.t1; f0 = s.f_lo; f1 = s.f_hi; }
  else if (s.type === "poly") { t0 = Math.min(...s.poly.map((x) => x[0])); t1 = Math.max(...s.poly.map((x) => x[0])); f0 = Math.min(...s.poly.map((x) => x[1])); f1 = Math.max(...s.poly.map((x) => x[1])); }
  else { t0 = Math.min(...s.brush.map((x) => x[0] - x[2][0])); t1 = Math.max(...s.brush.map((x) => x[0] + x[2][0])); }
  const pad = Math.max(0.02, (t1 - t0) * 0.15);
  const t = fxTrack();
  FXV.t0 = Math.max(0, t0 - pad);
  FXV.t1 = Math.min(t.duration, t1 + pad);
  if (f0 && f1 && f1 > f0) { FXV.fmin = Math.max(fxP().scale === "lin" ? 0 : 10, f0 / 1.4); FXV.fmax = Math.min(t.sr / 2, f1 * 1.4); }
  fxvDraw();
  fxvLoad();
}
function fxvJump(a) {
  const t = fxTrack();
  if (!t || !document.getElementById("fxv-spec")) return;
  const d = Math.max(a.t1 - a.t0, 0.002);
  const w = clamp(d * 6, 0.15, Math.max(0.15, t.duration));
  const c = (a.t0 + a.t1) / 2;
  FXV.t0 = clamp(c - w / 2, 0, Math.max(0, t.duration - w));
  FXV.t1 = Math.min(t.duration, FXV.t0 + w);
  FX.sel = fxArtSel(a);
  fxvDraw();
  fxvLoad();
  fxvSelInfo();
  typeof fxaSeek === "function" && fxaSeek(Math.max(0, a.t0 - 0.3));
}
function fxvShowFreq(f) {
  const t = fxTrack();
  if (!t) return;
  FXV.fmin = Math.max(fxP().scale === "lin" ? 0 : 20, f / 1.5);
  FXV.fmax = Math.min(t.sr / 2, f * 1.5);
  FX.sel = { type: "rect", t0: 0, t1: t.duration, f_lo: f * 0.98, f_hi: f * 1.02 };
  fxvDraw();
  fxvLoad();
}
function fxvNextArt(dir) {
  const arts = fxvVisibleArts().slice().sort((a, b) => a.t0 - b.t0);
  if (!arts.length) return toast("Немає дефектів для переходу.");
  const ref = FX.art ? FX.art.t0 : (typeof fxaPos === "function" && fxaPos() !== null ? fxaPos() : FXV.t0);
  let a = dir > 0 ? arts.find((x) => x.t0 > ref + 1e-4 && (!FX.art || x.id !== FX.art.id)) : arts.slice().reverse().find((x) => x.t0 < ref - 1e-4);
  if (!a) a = dir > 0 ? arts[0] : arts[arts.length - 1];
  FX.art = Object.assign({}, a, { _t: fxTrack() });
  fxvJump(a);
  if (fxP().tab === "arts") fxRenderPanel();
}
function fxvApiSel(s) {
  s = s || FX.sel;
  if (!s) return null;
  if (s.type === "rect") {
    const o = { t0: s.t0, t1: s.t1 };
    if (s.f_hi && s.f_lo !== undefined) { o.f_lo = s.f_lo; o.f_hi = s.f_hi; }
    return o;
  }
  if (s.type === "poly") return { poly: s.poly };
  if (s.type === "brush") return { brush: s.brush };
  return null;
}
