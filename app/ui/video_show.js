"use strict";
const VSH_DEF = {
  particles: true, beams: true, pulse: true, shake: false, glow: true, mirror: true, dust: true, trails: true,
  ring: true, poster: true, eq: true, vinyl: true, colors: "track", density: 1, keys: "auto", own: true
};
const VSH = { sprites: new Map(), kicks: null, stars: null, bokeh: null };
const VSH_BGS = {
  dark: "Темний", accent: "Кольоровий", cover: "З обкладинки", aurora: "Полярне сяйво", stars: "Зоряне небо",
  synth: "Ретро-хвиля", bokeh: "Боке", nebula: "Туманність"
};
function vshFx() {
  if (!VS.fx || typeof VS.fx !== "object") VS.fx = {};
  for (const k in VSH_DEF) if (!(k in VS.fx)) VS.fx[k] = VSH_DEF[k];
  return VS.fx;
}
function vshR(i, k) {
  let x = (Math.imul(i | 0, 374761393) + Math.imul(k | 0, 668265263)) | 0;
  x = Math.imul(x ^ (x >>> 13), 1274126177);
  return ((x ^ (x >>> 16)) >>> 0) / 4294967296;
}
function vshHex(c) {
  const h = (c || "#888888").replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((x) => x + x).join("") : h.slice(0, 6), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function vshMix(c, k) {
  const [r, g, b] = vshHex(c);
  const f = (v) => Math.round(v + (255 - v) * k);
  return `rgb(${f(r)},${f(g)},${f(b)})`;
}
function vshSprite(color, soft) {
  const key = color + (soft ? "s" : "");
  let c = VSH.sprites.get(key);
  if (c) return c;
  c = document.createElement("canvas");
  c.width = c.height = 64;
  const x = c.getContext("2d"), [r, g, b] = vshHex(color.startsWith("#") ? color : "#ffffff");
  const gr = x.createRadialGradient(32, 32, 0, 32, 32, 32);
  if (soft) {
    gr.addColorStop(0, `rgba(${r},${g},${b},0.55)`);
    gr.addColorStop(1, `rgba(${r},${g},${b},0)`);
  } else {
    gr.addColorStop(0, "rgba(255,255,255,1)");
    gr.addColorStop(0.18, `rgba(${r},${g},${b},0.95)`);
    gr.addColorStop(0.5, `rgba(${r},${g},${b},0.28)`);
    gr.addColorStop(1, `rgba(${r},${g},${b},0)`);
  }
  x.fillStyle = gr;
  x.fillRect(0, 0, 64, 64);
  if (VSH.sprites.size > 60) VSH.sprites.clear();
  VSH.sprites.set(key, c);
  return c;
}
function vshHidesLayer(l) {
  if (VS.style !== "show" || !vshFx().own || !l) return false;
  if (l.type === "progress" || l.type === "wm") return true;
  return l.type === "text" && (l.dyn === "title" || l.dyn === "artist") && !(l.t1 > 0 && l.t1 < 5);
}
function vshKicks() {
  const key = (S.B._rev || "") + "|" + S.pid + "|" + tracksAll().length;
  if (VSH.kicks && VSH.kicks.key === key) return VSH.kicks.list;
  let list = [];
  for (const t of tracksAll()) {
    if (!t.is_drums || mt(t.id).mute) continue;
    for (const n of arranged(t)) if (n[2] === 35 || n[2] === 36) list.push(n[0]);
  }
  if (list.length < 4) {
    list = [];
    const end = vsEnd();
    for (let b = 0; b < end; b += 1) list.push(b);
  }
  list.sort((a, b) => a - b);
  VSH.kicks = { key, list };
  return list;
}
function vshPulse(beat) {
  const ks = vshKicks();
  let lo = 0, hi = ks.length - 1, best = -1;
  while (lo <= hi) {
    const m = (lo + hi) >> 1;
    if (ks[m] <= beat) { best = m; lo = m + 1; } else hi = m - 1;
  }
  if (best < 0) return 0;
  return Math.exp(-((beat - ks[best]) * period()) / 0.13);
}
function vshVignette(g, W, H, k) {
  const gr = g.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.35, W / 2, H / 2, Math.max(W, H) * 0.75);
  gr.addColorStop(0, "rgba(0,0,0,0)");
  gr.addColorStop(1, `rgba(0,0,0,${k})`);
  g.fillStyle = gr;
  g.fillRect(0, 0, W, H);
}
function vshBg(g, W, H, beat) {
  const u = Math.min(W, H) / 1080, sec = beat * period(), pulse = vshPulse(beat), acc = VS.accent;
  g.fillStyle = "#06070b";
  g.fillRect(0, 0, W, H);
  if (VS.bg === "aurora") {
    const blobs = [[acc, 0.22, 0.18, 0.9], ["#4fd1c5", 0.8, 0.3, 1.1], ["#a78bfa", 0.3, 0.75, 1.0], ["#f472b6", 0.85, 0.85, 0.8]];
    g.globalCompositeOperation = "lighter";
    blobs.forEach(([c, bx, by, sz], i) => {
      const x = W * (bx + 0.12 * Math.sin(sec * 0.13 + i * 1.7)), y = H * (by + 0.08 * Math.cos(sec * 0.11 + i * 2.3));
      const r = Math.max(W, H) * 0.55 * sz * (1 + 0.05 * pulse);
      const gr = g.createRadialGradient(x, y, 0, x, y, r), [cr, cg, cb] = vshHex(c);
      gr.addColorStop(0, `rgba(${cr},${cg},${cb},${0.2 + 0.08 * pulse})`);
      gr.addColorStop(1, `rgba(${cr},${cg},${cb},0)`);
      g.fillStyle = gr;
      g.fillRect(0, 0, W, H);
    });
    g.globalCompositeOperation = "source-over";
    for (let i = 0; i < 3; i++) {
      g.beginPath();
      const y0 = H * (0.18 + i * 0.07);
      for (let x = 0; x <= W; x += 24 * u) {
        const y = y0 + Math.sin(x / (W * 0.22) + sec * 0.4 + i) * 60 * u + Math.sin(x / (W * 0.07) - sec * 0.7) * 14 * u;
        x ? g.lineTo(x, y) : g.moveTo(x, y);
      }
      g.strokeStyle = vsAlpha(i === 1 ? "#4fd1c5" : acc, 0.07 + 0.05 * pulse);
      g.lineWidth = (50 - i * 12) * u;
      g.stroke();
    }
  } else if (VS.bg === "stars" || VS.bg === "nebula") {
    if (VS.bg === "nebula") {
      g.globalCompositeOperation = "lighter";
      [["#a78bfa", 0.3, 0.3], [acc, 0.7, 0.45], ["#60a5fa", 0.45, 0.8]].forEach(([c, bx, by], i) => {
        const x = W * bx + Math.sin(sec * 0.05 + i) * 40 * u, y = H * by, r = Math.max(W, H) * 0.45;
        const gr = g.createRadialGradient(x, y, 0, x, y, r), [cr, cg, cb] = vshHex(c);
        gr.addColorStop(0, `rgba(${cr},${cg},${cb},0.22)`);
        gr.addColorStop(0.5, `rgba(${cr},${cg},${cb},0.07)`);
        gr.addColorStop(1, `rgba(${cr},${cg},${cb},0)`);
        g.fillStyle = gr;
        g.fillRect(0, 0, W, H);
      });
      g.globalCompositeOperation = "source-over";
    }
    const n = 260;
    for (let i = 0; i < n; i++) {
      const depth = 0.3 + vshR(i, 3) * 0.7, x = vshR(i, 1) * W;
      const y = ((vshR(i, 2) * H + sec * 18 * u * depth) % H + H) % H;
      const tw = 0.45 + 0.55 * Math.abs(Math.sin(sec * (0.6 + vshR(i, 4) * 2) + i));
      const s = (0.8 + depth * 2.2) * u;
      g.fillStyle = `rgba(255,255,255,${(0.25 + 0.6 * depth) * tw})`;
      g.fillRect(x, y, s, s);
      if (depth > 0.93) g.drawImage(vshSprite("#cfe3ff"), x - 10 * u, y - 10 * u, 20 * u + s, 20 * u + s);
    }
    const k = Math.floor(sec / 3.7), ph = sec / 3.7 - k;
    if (vshR(k, 9) > 0.45 && ph < 0.35) {
      const sx = vshR(k, 10) * W, sy = vshR(k, 11) * H * 0.4, L = 260 * u, p = ph / 0.35;
      const gr = g.createLinearGradient(sx + L * p, sy + L * 0.4 * p, sx + L * p - L * 0.6, sy + L * 0.4 * p - L * 0.24);
      gr.addColorStop(0, `rgba(255,255,255,${0.9 * (1 - p)})`);
      gr.addColorStop(1, "rgba(255,255,255,0)");
      g.strokeStyle = gr;
      g.lineWidth = 2.5 * u;
      g.beginPath();
      g.moveTo(sx + L * p, sy + L * 0.4 * p);
      g.lineTo(sx + L * p - L * 0.6, sy + L * 0.4 * p - L * 0.24);
      g.stroke();
    }
  } else if (VS.bg === "synth") {
    const hz = H * 0.52;
    const sky = g.createLinearGradient(0, 0, 0, hz);
    sky.addColorStop(0, "#07040f");
    sky.addColorStop(1, vsAlpha("#f472b6", 0.22));
    g.fillStyle = sky;
    g.fillRect(0, 0, W, hz);
    const sr = Math.min(W, H) * 0.24, sx = W / 2, sy = hz - sr * 0.15;
    g.save();
    g.beginPath();
    g.arc(sx, sy, sr * (1 + 0.02 * pulse), 0, Math.PI * 2);
    g.clip();
    const sun = g.createLinearGradient(0, sy - sr, 0, sy + sr);
    sun.addColorStop(0, "#ffd36b");
    sun.addColorStop(0.55, acc);
    sun.addColorStop(1, "#f472b6");
    g.fillStyle = sun;
    g.fillRect(sx - sr, sy - sr, sr * 2, sr * 2);
    g.fillStyle = "#07040f";
    for (let i = 0; i < 7; i++) {
      const yy = sy + sr * (0.05 + i * 0.13), hh = sr * (0.02 + i * 0.012);
      g.fillRect(sx - sr, yy, sr * 2, hh);
    }
    g.restore();
    const floor = g.createLinearGradient(0, hz, 0, H);
    floor.addColorStop(0, "#12051f");
    floor.addColorStop(1, "#05020a");
    g.fillStyle = floor;
    g.fillRect(0, hz, W, H - hz);
    g.strokeStyle = vsAlpha("#f472b6", 0.55 + 0.3 * pulse);
    g.lineWidth = 2 * u;
    const z0 = beat % 1;
    for (let i = 0; i < 18; i++) {
      const z = (i + 1 - z0) / 18, y = hz + (H - hz) * z * z;
      g.globalAlpha = Math.min(1, z * 1.6);
      g.beginPath();
      g.moveTo(0, y);
      g.lineTo(W, y);
      g.stroke();
    }
    g.globalAlpha = 1;
    for (let i = -14; i <= 14; i++) {
      g.beginPath();
      g.moveTo(W / 2 + i * W * 0.02, hz);
      g.lineTo(W / 2 + i * W * 0.22, H);
      g.stroke();
    }
    const glow = g.createLinearGradient(0, hz - 30 * u, 0, hz + 30 * u);
    glow.addColorStop(0, "rgba(244,114,182,0)");
    glow.addColorStop(0.5, vsAlpha("#f472b6", 0.5));
    glow.addColorStop(1, "rgba(244,114,182,0)");
    g.fillStyle = glow;
    g.fillRect(0, hz - 30 * u, W, 60 * u);
  } else if (VS.bg === "bokeh") {
    const cols = [acc, "#4fd1c5", "#a78bfa", "#f472b6", "#60a5fa"];
    g.globalCompositeOperation = "lighter";
    for (let i = 0; i < 26; i++) {
      const c = cols[i % cols.length], depth = 0.3 + vshR(i, 7) * 0.7;
      const r = (60 + vshR(i, 5) * 200) * u * depth * (1 + 0.08 * pulse * depth);
      const x = (vshR(i, 1) * W + Math.sin(sec * 0.2 * depth + i) * 80 * u);
      const y = ((vshR(i, 2) * (H + 400 * u) - sec * 22 * u * depth) % (H + 400 * u) + H + 400 * u) % (H + 400 * u) - 200 * u;
      g.globalAlpha = 0.18 + 0.25 * depth;
      g.drawImage(vshSprite(c, true), x - r, y - r, r * 2, r * 2);
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = "source-over";
  }
  vshVignette(g, W, H, 0.55);
}
function vshNoteColor(n, lo, hi, idx) {
  const mode = vshFx().colors;
  if (mode === "rainbow") return `hsl(${Math.round(((n[2] - lo) / Math.max(1, hi - lo)) * 300 + 180) % 360},95%,62%)`;
  if (mode === "neon") return ["#20c9de", "#9467ff", "#3d85ff", "#ff467d", "#27dba4", "#ffb547"][idx % 6];
  if (mode === "accent") return VS.accent;
  return n[3].color || VS.accent;
}
function vshRgbHex(c) {
  if (c.startsWith("#")) return c;
  const m = c.match(/hsl\((\d+),(\d+)%,(\d+)%\)/);
  if (!m) return "#ffffff";
  const h = +m[1] / 360, s = +m[2] / 100, l = +m[3] / 100;
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
  const f = (t) => {
    t = (t + 1) % 1;
    const v = t < 1 / 6 ? p + (q - p) * 6 * t : t < 0.5 ? q : t < 2 / 3 ? p + (q - p) * (2 / 3 - t) * 6 : p;
    return Math.round(v * 255).toString(16).padStart(2, "0");
  };
  return "#" + f(h + 1 / 3) + f(h) + f(h - 1 / 3);
}
function vshCollect(beat, look) {
  const all = [];
  let lo = 127, hi = 0, ti = 0;
  for (const t of tracksAll()) {
    if (t.is_drums || mt(t.id).mute) continue;
    const ns = arranged(t);
    for (const n of ns) { if (n[2] < lo) lo = n[2]; if (n[2] > hi) hi = n[2]; }
    for (let i = lowerBound(ns, beat - 16); i < ns.length && ns[i][0] <= beat + look; i++) {
      const n = ns[i];
      if (n[0] + n[1] >= beat - 2.5) all.push([n[0], n[1], n[2], t, ti, n[3]]);
    }
    ti++;
  }
  if (lo > hi) { lo = 48; hi = 84; }
  lo = Math.max(21, lo - 2);
  hi = Math.min(108, hi + 2);
  while (hi - lo < 24) { lo = Math.max(21, lo - 1); hi = Math.min(108, hi + 1); if (lo === 21 && hi === 108) break; }
  while (VS_BLACK.includes(lo % 12)) lo--;
  while (VS_BLACK.includes(hi % 12)) hi++;
  return { all, lo, hi };
}
function vshPoster(g, x, y, s, beat, lvl, u) {
  const fx = vshFx(), sec = beat * period();
  if (fx.vinyl) {
    const cx = x + s * 0.72, cy = y + s / 2, r = s * 0.47;
    g.save();
    g.translate(cx, cy);
    g.rotate(sec * 1.4);
    g.fillStyle = "#0c0d10";
    g.beginPath();
    g.arc(0, 0, r, 0, Math.PI * 2);
    g.fill();
    g.strokeStyle = "rgba(255,255,255,0.08)";
    g.lineWidth = Math.max(1, u);
    for (let i = 1; i < 8; i++) { g.beginPath(); g.arc(0, 0, r * (0.42 + i * 0.07), 0, Math.PI * 2); g.stroke(); }
    g.fillStyle = VS.accent;
    g.beginPath();
    g.arc(0, 0, r * 0.3, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = "rgba(255,255,255,0.35)";
    g.fillRect(-r * 0.02, -r * 0.3, r * 0.04, r * 0.18);
    g.fillStyle = "#0c0d10";
    g.beginPath();
    g.arc(0, 0, r * 0.05, 0, Math.PI * 2);
    g.fill();
    g.restore();
  }
  g.save();
  g.shadowColor = vsAlpha(VS.accent, 0.35 + lvl * 0.4);
  g.shadowBlur = (16 + 30 * lvl) * u;
  g.fillStyle = "#000";
  vsRR(g, x, y, s, s, s * 0.08);
  g.fill();
  g.restore();
  vsCoverArt(g, x, y, s, fx.ring ? lvl : 0);
}
function vshCard(g, W, H, fr, ins, box) {
  const fx = vshFx(), u = ins.u, P = period(), beat = fr.beat;
  let lvl = 0;
  for (const t of tracksAll()) lvl = Math.max(lvl, vsLevelAt(t, beat));
  const { x, y, w, h } = box;
  g.save();
  g.fillStyle = "rgba(12,14,20,0.62)";
  vsRR(g, x, y, w, h, 26 * u);
  g.fill();
  g.strokeStyle = vsAlpha(VS.accent, 0.18 + 0.35 * vshPulse(beat) * (fx.pulse ? 1 : 0));
  g.lineWidth = 2 * u;
  vsRR(g, x, y, w, h, 26 * u);
  g.stroke();
  g.restore();
  const pad = 22 * u, ps = h - pad * 2;
  let tx = x + pad;
  if (fx.poster) {
    vshPoster(g, x + pad, y + pad, ps, beat, lvl, u);
    tx = x + pad + ps * (fx.vinyl ? 1.32 : 1) + 26 * u;
  }
  const tw = x + w - pad - tx;
  g.textBaseline = "alphabetic";
  g.fillStyle = "#ffffff";
  g.font = vsFont(800, Math.min(54, h * 0.22 / u) * u);
  g.fillText(vsFit(g, (VS.title || S.B.project.title).toUpperCase(), tw), tx, y + pad + h * 0.2);
  g.fillStyle = "#9ba7ba";
  g.font = vsFont(600, 24 * u);
  if (VS.artist) g.fillText(vsFit(g, VS.artist, tw), tx, y + pad + h * 0.2 + 36 * u);
  const k = Math.max(0, Math.min(1, (beat - fr.r0) / Math.max(1e-6, fr.r1 - fr.r0)));
  if (fx.eq) {
    const n = 28, sp = vsSpectrum(fr, n), bw = tw / n, eh = h * 0.2, ey = y + h * 0.62;
    for (let i = 0; i < n; i++) {
      const v = Math.max(0.06, Math.min(1, sp[i] * 1.5)), bh = v * eh;
      g.fillStyle = i / n <= k ? VS.accent : "rgba(255,255,255,0.22)";
      vsRR(g, tx + i * bw + bw * 0.2, ey - bh, bw * 0.6, bh, bw * 0.3);
      g.fill();
    }
  }
  const by = y + h - pad - 34 * u;
  g.fillStyle = "rgba(255,255,255,0.16)";
  vsRR(g, tx, by, tw, 6 * u, 3 * u);
  g.fill();
  g.fillStyle = "#e0e9ff";
  vsRR(g, tx, by, Math.max(6 * u, tw * k), 6 * u, 3 * u);
  g.fill();
  g.drawImage(vshSprite(VS.accent), tx + tw * k - 14 * u, by - 11 * u, 28 * u, 28 * u);
  g.font = vsFont(600, 20 * u);
  g.fillStyle = "#9ba7ba";
  g.fillText(vsFmtTime((beat - fr.r0) * P), tx, by + 30 * u);
  g.textAlign = "right";
  g.fillText(vsFmtTime((fr.r1 - fr.r0) * P), tx + tw, by + 30 * u);
  g.textAlign = "left";
}
function vshHeader(g, W, H, fr, ins, top, cx0) {
  const u = ins.u, P = period(), dur = (fr.r1 - fr.r0) * P, t = (fr.beat - fr.r0) * P - (VS.intro && dur > 6 ? 2.2 : 0), cx = cx0 || W / 2;
  let y = top;
  g.textAlign = "center";
  g.textBaseline = "alphabetic";
  const brand = (VS.artist || (VS.wm ? "INKBEAT" : "")).toUpperCase();
  if (brand) {
    g.fillStyle = "#e9ecf3";
    g.font = vsFont(600, 26 * u);
    const sp = 10 * u;
    let w = 0;
    for (const ch of brand) w += g.measureText(ch).width + sp;
    let x = cx - (w - sp) / 2;
    g.textAlign = "left";
    for (const ch of brand) { g.fillText(ch, x, y); x += g.measureText(ch).width + sp; }
    g.textAlign = "center";
    y += 72 * u;
  }
  const hook = (VS.hook || "").trim();
  if (hook) {
    const shown = Math.max(0, Math.min(hook.length, Math.floor(t * 30)));
    const txt = hook.slice(0, shown);
    g.font = vsFont(800, (H > W ? 58 : H > W * 0.8 ? 42 : 50) * u);
    const maxW = cx0 ? (W - ins.r - cx) * 2 : W - ins.l - ins.r, lines = [];
    let line = "";
    for (const w of txt.split(/\s+/)) {
      if (line && g.measureText(line + " " + w).width > maxW) { lines.push(line); line = w; } else line = line ? line + " " + w : w;
    }
    lines.push(line);
    const pulse = vshFx().pulse ? vshPulse(fr.beat) : 0;
    g.save();
    g.shadowColor = vsAlpha(VS.accent, 0.5 + 0.4 * pulse);
    g.shadowBlur = (18 + 22 * pulse) * u;
    g.fillStyle = "#ffffff";
    for (const l of lines.slice(0, 2)) { g.fillText(l, cx, y); y += 66 * u; }
    g.restore();
    if (shown < hook.length && Math.floor(t * 4) % 2 === 0) {
      g.fillStyle = VS.accent;
      g.fillRect(cx + g.measureText(lines[lines.length - 1]).width / 2 + 6 * u, y - 66 * u - 44 * u, 5 * u, 50 * u);
    }
  }
  g.textAlign = "left";
  return y;
}
function vshCta(g, W, H, fr, ins, y) {
  const txt = (VS.cta2 || "").trim();
  if (!txt) return;
  const u = ins.u, sec = fr.beat * period();
  g.textAlign = "center";
  g.font = vsFont(700, 30 * u);
  g.fillStyle = "#c7d0de";
  g.fillText(vsFit(g, txt, W - ins.l - ins.r), W / 2, y);
  const bob = Math.sin(sec * 4) * 5 * u;
  g.fillStyle = VS.accent;
  g.beginPath();
  g.moveTo(W / 2 - 14 * u, y + 18 * u + bob);
  g.lineTo(W / 2 + 14 * u, y + 18 * u + bob);
  g.lineTo(W / 2, y + 34 * u + bob);
  g.closePath();
  g.fill();
  g.textAlign = "left";
}
function vshDust(g, W, H, sec, u) {
  g.globalCompositeOperation = "lighter";
  const spr = vshSprite(VS.accent);
  for (let i = 0; i < 70; i++) {
    const d = 0.3 + vshR(i, 21) * 0.7, x = vshR(i, 22) * W + Math.sin(sec * 0.5 * d + i) * 30 * u;
    const y = ((vshR(i, 23) * H - sec * 40 * u * d) % H + H) % H, s = (6 + 14 * d) * u;
    g.globalAlpha = 0.15 + 0.35 * d * (0.5 + 0.5 * Math.sin(sec * 2 + i));
    g.drawImage(spr, x - s / 2, y - s / 2, s, s);
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = "source-over";
}
function vsShow(g, W, H, fr) {
  const fx = vshFx(), beat = fr.beat, P = period(), sec = beat * P;
  const ins = vsInsets(W, H), u = ins.u, vertical = H > W * 1.2, bpb = S.B.timing.bpb;
  const pulse = fx.pulse ? vshPulse(beat) : 0;
  g.save();
  if (fx.shake && pulse > 0.02) g.translate((vshR(Math.floor(sec * 30), 1) - 0.5) * 14 * u * pulse, (vshR(Math.floor(sec * 30), 2) - 0.5) * 14 * u * pulse);
  if (VS.bg in { aurora: 1, stars: 1, synth: 1, bokeh: 1, nebula: 1 }) vshBg(g, W, H, beat);
  else vsBg(g, W, H, beat);
  if (fx.dust) vshDust(g, W, H, sec, u);
  if (pulse > 0.01) {
    g.fillStyle = vsAlpha(VS.accent, 0.07 * pulse);
    g.fillRect(0, 0, W, H);
  }
  const zoom = 1 + 0.018 * pulse;
  g.translate(W / 2, H / 2);
  g.scale(zoom, zoom);
  g.translate(-W / 2, -H / 2);
  let cardH, card, keyH, keyY, top;
  if (vertical) {
    top = vshHeader(g, W, H, fr, ins, ins.t + 10 * u) + 10 * u;
    cardH = 230 * u;
    const cardY = H - ins.b - cardH - ((VS.cta2 || "").trim() ? 60 * u : 0);
    card = { x: ins.l, y: cardY, w: W - ins.l - ins.r, h: cardH };
    keyH = 180 * u;
    keyY = cardY - (fx.mirror ? 90 : 50) * u - keyH;
  } else {
    cardH = 170 * u;
    card = { x: ins.l, y: ins.t, w: Math.min(680 * u, W * (H >= W * 0.95 ? 0.52 : 0.42)), h: cardH };
    const hy = vshHeader(g, W, H, fr, ins, ins.t + 40 * u, (card.x + card.w + W - ins.r) / 2);
    top = Math.max(card.y + cardH, hy - 30 * u) + 24 * u;
    keyH = 150 * u;
    keyY = H - ins.b - keyH - (fx.mirror ? 60 : 10) * u - ((VS.cta2 || "").trim() ? 50 * u : 0);
  }
  const look = vertical ? bpb * 2.2 : bpb * 2;
  const { all, lo, hi } = vshCollect(beat, look);
  const whites = [];
  for (let p = lo; p <= hi; p++) if (!VS_BLACK.includes(p % 12)) whites.push(p);
  const nW = whites.length, kx0 = 0, kw = W / nW, ppb = (keyY - top) / look;
  const wIdx = (p) => whites.findIndex((w) => w >= p);
  const xOf = (p) => VS_BLACK.includes(p % 12) ? kx0 + wIdx(p) * kw - kw * 0.3 : kx0 + wIdx(p) * kw;
  const wOf = (p) => VS_BLACK.includes(p % 12) ? kw * 0.6 : kw;
  const active = new Map();
  const colOf = new Map();
  for (const n of all) {
    const c = vshRgbHex(vshNoteColor(n, lo, hi, n[4]));
    colOf.set(n, c);
    if (beat >= n[0] && beat < n[0] + n[1]) active.set(n[2], { c, n });
  }
  g.save();
  g.beginPath();
  g.rect(0, top - 40 * u, W, keyY - top + 40 * u);
  g.clip();
  for (let b = Math.ceil(beat); b < beat + look + 1; b++) {
    const bar = b % bpb === 0;
    g.fillStyle = bar ? "rgba(255,255,255,0.07)" : "rgba(255,255,255,0.025)";
    g.fillRect(0, keyY - (b - beat) * ppb, W, Math.max(1, u * (bar ? 2 : 1)));
  }
  for (let i = 1; i < nW; i++) {
    if (whites[i] % 12 !== 0 && whites[i] % 12 !== 5) continue;
    g.fillStyle = "rgba(255,255,255,0.04)";
    g.fillRect(i * kw, top, Math.max(1, u), keyY - top);
  }
  if (fx.beams) {
    g.globalCompositeOperation = "lighter";
    for (const [p, a] of active) {
      const x = xOf(p), w = wOf(p), age = (beat - a.n[0]) * P, k = 0.55 + 0.45 * Math.exp(-age / 0.25);
      const gr = g.createLinearGradient(0, keyY, 0, top);
      gr.addColorStop(0, vsAlpha(a.c, 0.5 * k));
      gr.addColorStop(0.6, vsAlpha(a.c, 0.08 * k));
      gr.addColorStop(1, vsAlpha(a.c, 0));
      g.fillStyle = gr;
      g.fillRect(x - w * 0.6, top, w * 2.2, keyY - top);
    }
    g.globalCompositeOperation = "source-over";
  }
  for (const n of all) {
    const c = colOf.get(n), bl = VS_BLACK.includes(n[2] % 12);
    const yb = keyY - (n[0] - beat) * ppb, yt = keyY - (n[0] + n[1] - beat) * ppb;
    if (yt > keyY || yb < top - 40 * u) continue;
    const x = xOf(n[2]) + 3 * u, w = (bl ? kw * 0.6 : kw) - 6 * u, yb2 = Math.min(yb, keyY), h = Math.max(8 * u, yb2 - yt - 2 * u);
    const on = beat >= n[0] && beat < n[0] + n[1];
    if (fx.trails && !on && yb < keyY) {
      const tg = g.createLinearGradient(0, yt - 70 * u, 0, yt);
      tg.addColorStop(0, vsAlpha(c, 0));
      tg.addColorStop(1, vsAlpha(c, 0.22));
      g.fillStyle = tg;
      g.fillRect(x + w * 0.25, yt - 70 * u, w * 0.5, 70 * u);
    }
    if (fx.glow) {
      g.globalCompositeOperation = "lighter";
      g.globalAlpha = on ? 0.9 : 0.45;
      g.drawImage(vshSprite(c, true), x - w * 0.9, yt - w * 0.9, w * 2.8, h + w * 1.8);
      g.globalAlpha = 1;
      g.globalCompositeOperation = "source-over";
    }
    const gr = g.createLinearGradient(x, 0, x + w, 0);
    gr.addColorStop(0, vshMix(c, on ? 0.55 : 0.18));
    gr.addColorStop(0.5, on ? vshMix(c, 0.75) : c);
    gr.addColorStop(1, vshMix(c, on ? 0.45 : 0.05));
    g.fillStyle = gr;
    vsRR(g, x, yt, w, h, Math.min(12 * u, w / 2, h / 2));
    g.fill();
    g.fillStyle = "rgba(255,255,255,0.35)";
    vsRR(g, x + w * 0.18, yt + 4 * u, w * 0.18, Math.max(2 * u, h - 8 * u), w * 0.09);
    g.fill();
  }
  g.restore();
  const neon = g.createLinearGradient(0, keyY - 26 * u, 0, keyY + 6 * u);
  neon.addColorStop(0, vsAlpha("#a855f7", 0));
  neon.addColorStop(0.75, vsAlpha("#a855f7", 0.55 + 0.35 * pulse));
  neon.addColorStop(1, "#e9d5ff");
  g.fillStyle = neon;
  g.fillRect(0, keyY - 26 * u, W, 30 * u);
  for (const [i, p] of whites.entries()) {
    const a = active.get(p), x = kx0 + i * kw, dip = a ? 4 * u : 0;
    const gr = g.createLinearGradient(0, keyY, 0, keyY + keyH);
    if (a) { gr.addColorStop(0, vshMix(a.c, 0.35)); gr.addColorStop(1, a.c); }
    else { gr.addColorStop(0, "#f3f4f8"); gr.addColorStop(0.85, "#d8dbe4"); gr.addColorStop(1, "#b9bdc9"); }
    g.fillStyle = gr;
    vsRR(g, x + u, keyY + dip, kw - 2 * u, keyH - dip, 5 * u);
    g.fill();
    if (a && fx.glow) {
      g.globalCompositeOperation = "lighter";
      g.drawImage(vshSprite(a.c, true), x - kw, keyY - kw, kw * 3, keyH + kw);
      g.globalCompositeOperation = "source-over";
    }
  }
  for (let p = lo; p <= hi; p++) {
    if (!VS_BLACK.includes(p % 12)) continue;
    const a = active.get(p), x = xOf(p), w = kw * 0.6, bh = keyH * 0.62;
    const gr = g.createLinearGradient(0, keyY, 0, keyY + bh);
    if (a) { gr.addColorStop(0, vshMix(a.c, 0.2)); gr.addColorStop(1, a.c); }
    else { gr.addColorStop(0, "#2a2d36"); gr.addColorStop(1, "#0e0f14"); }
    g.fillStyle = gr;
    vsRR(g, x, keyY, w, bh, 4 * u);
    g.fill();
    g.fillStyle = "rgba(255,255,255,0.12)";
    g.fillRect(x + w * 0.15, keyY + bh - 10 * u, w * 0.7, 3 * u);
  }
  if (fx.mirror) {
    const my = keyY + keyH, mh = (vertical ? 80 : 50) * u;
    const mg = g.createLinearGradient(0, my, 0, my + mh);
    mg.addColorStop(0, "rgba(168,85,247,0.22)");
    mg.addColorStop(1, "rgba(168,85,247,0)");
    g.fillStyle = mg;
    g.fillRect(0, my, W, mh);
    for (const [p, a] of active) {
      const rg = g.createLinearGradient(0, my, 0, my + mh);
      rg.addColorStop(0, vsAlpha(a.c, 0.55));
      rg.addColorStop(1, vsAlpha(a.c, 0));
      g.fillStyle = rg;
      g.fillRect(xOf(p), my, wOf(p), mh);
    }
  }
  if (fx.particles) {
    const dens = Math.max(0.3, Math.min(2, +fx.density || 1));
    g.globalCompositeOperation = "lighter";
    const grav = 1500 * u;
    for (const n of all) {
      const age0 = (beat - n[0]) * P;
      if (age0 < 0 || age0 > n[1] * P + 1.4) continue;
      const c = colOf.get(n), cx = xOf(n[2]) + wOf(n[2]) / 2, seed = Math.round(n[0] * 997) * 131 + n[2];
      const spr = vshSprite(c);
      if (age0 < 0.45) {
        const k = age0 / 0.45;
        g.strokeStyle = vsAlpha(c, 0.8 * (1 - k));
        g.lineWidth = 3 * u * (1 - k) + u;
        g.beginPath();
        g.ellipse(cx, keyY, kw * (0.6 + 2.4 * k), kw * (0.2 + 0.7 * k), 0, 0, Math.PI * 2);
        g.stroke();
        const fl = (1 - k) * kw * 3;
        g.drawImage(spr, cx - fl, keyY - fl, fl * 2, fl * 2);
      }
      const burst = Math.round(18 * dens);
      for (let j = 0; j < burst; j++) {
        const life = 0.6 + vshR(seed, j * 3) * 0.7;
        if (age0 > life) continue;
        const ang = -Math.PI / 2 + (vshR(seed, j * 3 + 1) - 0.5) * 2.2, sp = (350 + vshR(seed, j * 3 + 2) * 900) * u;
        const px = cx + Math.cos(ang) * sp * age0, py = keyY + Math.sin(ang) * sp * age0 + 0.5 * grav * age0 * age0;
        const a = 1 - age0 / life, s = (10 + 16 * a) * u;
        g.globalAlpha = a;
        g.drawImage(spr, px - s / 2, py - s / 2, s, s);
        if (j % 3 === 0) {
          const vx = Math.cos(ang) * sp, vy = Math.sin(ang) * sp + grav * age0;
          g.strokeStyle = vsAlpha(c, 0.7 * a);
          g.lineWidth = 2 * u;
          g.beginPath();
          g.moveTo(px, py);
          g.lineTo(px - vx * 0.03, py - vy * 0.03);
          g.stroke();
        }
      }
      const rate = 26 * dens, held = Math.min(n[1] * P, age0);
      const k0 = Math.max(0, Math.floor((age0 - 0.9) * rate)), k1 = Math.floor(held * rate);
      for (let k = k0; k <= k1; k++) {
        const ts = k / rate, age = age0 - ts;
        if (age < 0 || age > 0.9) continue;
        const r1 = vshR(seed, 1000 + k), r2 = vshR(seed, 2000 + k);
        const px = cx + (r1 - 0.5) * wOf(n[2]) * 1.2 + Math.sin(age * 9 + k) * 12 * u;
        const py = keyY - (120 + r2 * 380) * u * age - 10 * u;
        const a = 1 - age / 0.9, s = (8 + 12 * a) * u;
        g.globalAlpha = a * 0.9;
        g.drawImage(spr, px - s / 2, py - s / 2, s, s);
      }
    }
    g.globalAlpha = 1;
    g.globalCompositeOperation = "source-over";
  }
  vsLyrics(g, W, H, fr, ins, top + (keyY - top) * 0.3);
  vshCard(g, W, H, fr, ins, card);
  vshCta(g, W, H, fr, ins, vertical ? card.y + card.h + 44 * u : keyY + keyH + (fx.mirror ? 60 : 10) * u + 36 * u);
  g.restore();
}
function vshPanel() {
  const fx = vshFx();
  const sw = (k, label, hint) => `<label class="vs-chk" data-hint="${escapeHtml(hint)}"><input type="checkbox" data-shfx="${k}" ${fx[k] ? "checked" : ""}> ${label}</label>`;
  const seg = (k, opts) => `<div class="np-seg">${opts.map(([v, l, h]) => `<button type="button" data-shsel="${k}" data-v="${v}" class="${String(fx[k]) === String(v) ? "on" : ""}" data-hint="${escapeHtml(h)}">${l}</button>`).join("")}</div>`;
  return `<div class="vs-sec"><div class="vs-h">Неон-шоу</div>
      <input type="text" id="vs-hook" maxlength="70" placeholder="Текст угорі, напр. «Музика, яку видно»" value="${escapeHtml(VS.hook || "")}" data-hint="Короткий «гачок», що з'являється на початку, наче його друкують. Саме він утримує глядача в перші секунди">
      <input type="text" id="vs-cta2" maxlength="60" placeholder="Підпис унизу, напр. «Повний трек на Spotify»" value="${escapeHtml(VS.cta2 || "")}" data-hint="Заклик під карткою треку зі стрілкою, що підстрибує. Порожньо — не показувати">
      <div class="vs-row"><span class="muted small">Кольори нот</span>${seg("colors", [["track", "Доріжки", "Колір кожної доріжки, як у редакторі"], ["neon", "Неон", "Яскраві неонові кольори по черзі для кожної доріжки"], ["rainbow", "Веселка", "Колір залежить від висоти ноти: від низьких до високих"], ["accent", "Один", "Усі ноти кольором оформлення"]])}</div>
      <div class="vs-row"><span class="muted small">Іскри</span>${seg("density", [["0.5", "Мало", "Спокійно й акуратно"], ["1", "Норма", "Збалансовано"], ["1.8", "Феєрверк", "Максимум іскор — найефектніше, але трохи повільніше збирається"]])}</div>
      <div class="vs-fxgrid">
        ${sw("particles", "Іскри від нот", "Коли нота торкається клавіші, з неї вилітають іскри, а поки нота звучить — здіймаються вогники")}
        ${sw("beams", "Світлові промені", "Від натиснутої клавіші вгору б'є кольоровий промінь")}
        ${sw("glow", "Сяйво нот", "Ноти й клавіші світяться своїм кольором")}
        ${sw("trails", "Шлейф нот", "За нотами тягнеться легкий світловий слід")}
        ${sw("pulse", "Пульс у ритм", "Кадр ледь помітно «дихає» й спалахує на кожен удар бочки")}
        ${sw("shake", "Тремтіння на ударі", "Легке тремтіння кадру на сильних ударах — для енергійних треків")}
        ${sw("dust", "Світлий пил", "Повільні вогники в повітрі на фоні")}
        ${sw("mirror", "Відблиск під клавішами", "Кольорове віддзеркалення натиснутих клавіш")}
        ${sw("poster", "Обкладинка в картці", "Маленька обкладинка пісні в картці треку. Своє зображення додається в розділі «Оформлення»")}
        ${sw("vinyl", "Платівка, що крутиться", "Вінілова платівка виглядає з-за обкладинки й обертається")}
        ${sw("ring", "Світіння обкладинки", "Рамка обкладинки світиться в такт гучності")}
        ${sw("eq", "Еквалайзер у картці", "Смужки спектра, що танцюють під музику й показують, скільки вже зіграно")}
        ${sw("own", "Без дублів з редактора", "Сховати стандартні шари відеоредактора — назву, виконавця, смугу часу й підпис, — бо все це вже є в картці треку. Ваші власні шари залишаються")}
      </div></div>`;
}
function vshBind(p) {
  p.querySelectorAll("[data-shfx]").forEach((el) => el.onchange = () => { vshFx()[el.dataset.shfx] = el.checked; vsSave(); });
  p.querySelectorAll("[data-shsel]").forEach((el) => el.onclick = () => {
    const k = el.dataset.shsel, v = el.dataset.v;
    vshFx()[k] = k === "density" ? +v : v;
    p.querySelectorAll(`[data-shsel="${k}"]`).forEach((b) => b.classList.toggle("on", b === el));
    vsSave();
  });
  for (const [id, k] of [["#vs-hook", "hook"], ["#vs-cta2", "cta2"]]) {
    const el = p.querySelector(id);
    if (!el) continue;
    el.oninput = () => { VS[k] = el.value; vsSave(); };
    el.onkeydown = (e) => e.stopPropagation();
  }
}
