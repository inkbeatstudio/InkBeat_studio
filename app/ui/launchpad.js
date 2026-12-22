"use strict";
const IB = {
  db: null,
  async idb() {
    if (IB.db) return IB.db;
    IB.db = await new Promise((res, rej) => {
      const r = indexedDB.open("inkbeat-pads", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("files");
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
    return IB.db;
  },
  async put(key, val) {
    try { const db = await IB.idb(); await new Promise((res, rej) => { const t = db.transaction("files", "readwrite"); t.objectStore("files").put(val, key); t.oncomplete = res; t.onerror = () => rej(t.error); }); } catch (e) {}
  },
  async get(key) {
    try { const db = await IB.idb(); return await new Promise((res) => { const q = db.transaction("files").objectStore("files").get(key); q.onsuccess = () => res(q.result); q.onerror = () => res(null); }); } catch (e) { return null; }
  },
  async del(key) {
    try { const db = await IB.idb(); db.transaction("files", "readwrite").objectStore("files").delete(key); } catch (e) {}
  },
  rec: new WeakMap(),
  async recorder(ctx) {
    if (IB.rec.has(ctx)) return IB.rec.get(ctx);
    const code = `class R extends AudioWorkletProcessor{constructor(){super();this.on=false;this.port.onmessage=(e)=>{this.on=e.data.on}}process(i){const a=i[0];if(this.on&&a&&a.length){const L=a[0],R2=a[1]||a[0];this.port.postMessage({f:currentFrame,l:L.slice(0),r:R2.slice(0)})}return true}}registerProcessor("ib-rec",R);
class O extends AudioWorkletProcessor{constructor(){super();this.lo=0;this.hi=0;this.env=0;this.slow=0;this.hold=0;this.th=0.12;this.port.onmessage=(e)=>{if(e.data.th!=null)this.th=e.data.th}}process(i){const a=i[0];if(!a||!a.length)return true;const x=a[0];let lo=0,hi=0,e=0,prev=this.p||0;for(let k=0;k<x.length;k++){const v=x[k];this.lo+=0.02*(v-this.lo);const h=v-prev;prev=v;lo+=this.lo*this.lo;hi+=h*h;e+=v*v}this.p=prev;e=Math.sqrt(e/x.length);this.slow+=0.02*(e-this.slow);if(this.hold>0)this.hold--;else if(e>this.th&&e>this.slow*2.2){this.hold=20;this.port.postMessage({f:currentFrame,e,lo:Math.sqrt(lo/x.length),hi:Math.sqrt(hi/x.length)})}return true}}registerProcessor("ib-onset",O);`;
    const url = URL.createObjectURL(new Blob([code], { type: "application/javascript" }));
    const p = ctx.audioWorklet.addModule(url);
    IB.rec.set(ctx, p);
    return p;
  },
  midiFile(tracks, bpm) {
    const vlq = (n) => { const b = [n & 127]; while ((n >>= 7)) b.unshift((n & 127) | 128); return b; };
    const str = (s) => [...s].map((c) => c.charCodeAt(0));
    const u32 = (n) => [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
    const tpq = 480, out = [...str("MThd"), ...u32(6), 0, 1, 0, tracks.length + 1, tpq >> 8, tpq & 255];
    const tempo = Math.round(6e7 / bpm);
    const t0 = [0, 255, 81, 3, (tempo >> 16) & 255, (tempo >> 8) & 255, tempo & 255, 0, 255, 47, 0];
    out.push(...str("MTrk"), ...u32(t0.length), ...t0);
    tracks.forEach((tr, i) => {
      const ch = tr.drums ? 9 : i >= 9 ? (i + 1) % 16 : i;
      const ev = [];
      for (const [b, d, p, v] of tr.notes) { ev.push([Math.round(b * tpq), 0x90 | ch, p, Math.max(1, Math.min(127, Math.round(v * 127)))]); ev.push([Math.round((b + d) * tpq), 0x80 | ch, p, 0]); }
      ev.sort((a, b) => a[0] - b[0] || (a[1] & 0xf0) - (b[1] & 0xf0));
      const data = tr.drums ? [] : [0, 0xc0 | ch, (tr.program || 0) & 127];
      let last = 0;
      for (const e of ev) { data.push(...vlq(e[0] - last), e[1], e[2], e[3]); last = e[0]; }
      data.push(0, 255, 47, 0);
      out.push(...str("MTrk"), ...u32(data.length), ...data);
    });
    return new Uint8Array(out);
  },
  bufferFrom(ctx, L, R, sr) {
    const b = ctx.createBuffer(2, L.length, sr);
    b.copyToChannel(L, 0);
    b.copyToChannel(R || L, 1);
    return b;
  },
  async save(blob, name) {
    if (typeof DESK !== "undefined" && DESK.on && S.pid && /\.(mid|txt)$/i.test(name)) {
      const bin = new Uint8Array(await blob.arrayBuffer());
      let s = "";
      for (let i = 0; i < bin.length; i += 0x8000) s += String.fromCharCode.apply(null, bin.subarray(i, i + 0x8000));
      const r = await api.post(`/api/project/${S.pid}/save_bytes`, { name, b64: btoa(s) }).catch((e) => ({ error: e.message }));
      if (!r.error) return toast(`Збережено «${name}» у папці експорту проєкту.`, false, ["Відкрити папку", () => api.post(`/api/project/${S.pid}/open_path`, { path: r.path })]);
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
  },
  async toProject(buf, name, kind) {
    if (!S.pid || !S.B) throw new Error("Спершу відкрийте проєкт.");
    const fd = new FormData();
    fd.append("file", new Blob([DSP.encodeWav(buf)], { type: "audio/wav" }), "pad.wav");
    fd.append("start", String(Math.max(0, (S.playBeat || 0) * period() - S.B.timing.pad)));
    fd.append("name", name);
    fd.append("kind", kind || "other");
    fd.append("transcribe", kind === "drums" ? "1" : "0");
    const r = await fetch(`/api/project/${S.pid}/record`, { method: "POST", body: fd });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || "помилка");
    for (;;) {
      await new Promise((res) => setTimeout(res, 700));
      const st = await api.get(`/api/process/${j.job}`);
      if (st.status === "done") break;
      if (st.status === "error") throw new Error(st.error || "помилка");
    }
    await reloadProject();
  },
  newProject(buf, title) {
    const fd = new FormData();
    fd.append("files", new Blob([DSP.encodeWav(buf)], { type: "audio/wav" }), (title || "Запис") + ".wav");
    fd.append("mode", "mix");
    fd.append("model", S.model || "best");
    fd.append("title", title || "");
    return fetch("/api/upload", { method: "POST", body: fd }).then((r) => r.json()).then((j) => { if (!j.job_id) throw new Error(j.error || "помилка"); startJob(j.job_id, title || "Запис"); });
  },
};

const LP_COLS = ["#ff3b5c", "#ff8a00", "#ffd400", "#7ed957", "#00d1b2", "#2fa8ff", "#8b5cf6", "#ff4fd8"];
const LP_LANES = [["Бочка", 36, "#ff3b5c"], ["Малий", 38, "#ff8a00"], ["Хлопок", 39, "#ffd400"], ["Закр. хет", 42, "#7ed957"], ["Відкр. хет", 46, "#00d1b2"], ["Перкусія", 56, "#2fa8ff"], ["Том", 45, "#8b5cf6"], ["Тарілка", 49, "#ff4fd8"]];
const LP_MODES = [["session", "Сесія", "Запуск лупів по стовпцях і сцен по рядках"], ["drums", "Барабани", "64 пади: чотири набори барабанів по 16 звуків"], ["keys", "Ноти", "Грайте мелодії й акорди — усі ноти в ладі пісні"], ["seq", "Секвенсор", "Покрокові барабани: 8 звуків × 16 кроків"], ["mixer", "Мікшер", "Гучність, вимкнення й соло для кожного стовпця"], ["fx", "Ефекти", "Ефекти, що діють, поки тримаєте пад"]];
const LP_KEYROWS = [["Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6", "Digit7", "Digit8"], ["KeyQ", "KeyW", "KeyE", "KeyR", "KeyT", "KeyY", "KeyU", "KeyI"], ["KeyA", "KeyS", "KeyD", "KeyF", "KeyG", "KeyH", "KeyJ", "KeyK"], ["KeyZ", "KeyX", "KeyC", "KeyV", "KeyB", "KeyN", "KeyM", "Comma"]];
const LP_KEYLAB = [["1", "2", "3", "4", "5", "6", "7", "8"], ["Q", "W", "E", "R", "T", "Y", "U", "I"], ["A", "S", "D", "F", "G", "H", "J", "K"], ["Z", "X", "C", "V", "B", "N", "M", ","]];
const LP_GENRES = {
  trap: { name: "Трап", bpm: 140, kit: "trap", swing: 0, key: 5, scale: "minor" },
  hiphop: { name: "Хіп-хоп", bpm: 92, kit: "lofi", swing: 0.12, key: 2, scale: "minor" },
  house: { name: "Хаус", bpm: 124, kit: "909", swing: 0.05, key: 9, scale: "minor" },
  techno: { name: "Техно", bpm: 132, kit: "electro", swing: 0, key: 7, scale: "minor" },
  dnb: { name: "Драм-н-бейс", bpm: 174, kit: "electro", swing: 0, key: 4, scale: "minor" },
  pop: { name: "Поп", bpm: 112, kit: "rock", swing: 0, key: 0, scale: "major" },
  lofi: { name: "Лоу-фай", bpm: 84, kit: "lofi", swing: 0.18, key: 3, scale: "major" },
  afro: { name: "Афробіт", bpm: 106, kit: "perc", swing: 0.1, key: 10, scale: "minor" },
};
const LP_FX = [["lp", "Фільтр ↓", "Низькочастотний фільтр"], ["hp", "Фільтр ↑", "Високочастотний фільтр"], ["echo", "Ехо 1/8", "Відлуння у ритм"], ["echo4", "Ехо 1/4", "Довге відлуння у ритм"], ["verb", "Реверб", "Простір і хвіст"], ["crush", "Lo-Fi", "Зернистий старий звук"], ["gate8", "Гейт 1/8", "Ритмічне переривання"], ["gate16", "Гейт 1/16", "Швидке переривання"], ["stop", "Стоп плівки", "Звук сповільнюється й зупиняється"], ["killlo", "Без басу", "Прибрати низ"], ["killhi", "Без верху", "Прибрати верх"], ["rise", "Підйом", "Наростання шуму перед дропом"]];

function lpRng(seed) {
  let s = seed >>> 0 || 1;
  return () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return ((s >>> 0) % 10000) / 10000; };
}
const LP_SCALES = [["minor", "Мінор", [0, 2, 3, 5, 7, 8, 10]], ["major", "Мажор", [0, 2, 4, 5, 7, 9, 11]], ["dorian", "Дорійський", [0, 2, 3, 5, 7, 9, 10]], ["phrygian", "Фригійський", [0, 1, 3, 5, 7, 8, 10]], ["lydian", "Лідійський", [0, 2, 4, 6, 7, 9, 11]], ["mixolydian", "Міксолідійський", [0, 2, 4, 5, 7, 9, 10]], ["locrian", "Локрійський", [0, 1, 3, 5, 6, 8, 10]], ["harmonic", "Гармонічний мінор", [0, 2, 3, 5, 7, 8, 11]], ["melodic", "Мелодичний мінор", [0, 2, 3, 5, 7, 9, 11]], ["pmin", "Пентатоніка мінор", [0, 3, 5, 7, 10]], ["pmaj", "Пентатоніка мажор", [0, 2, 4, 7, 9]], ["blues", "Блюз", [0, 3, 5, 6, 7, 10]], ["ukrdor", "Український дорійський", [0, 2, 3, 6, 7, 9, 10]], ["hungarian", "Угорський мінор", [0, 2, 3, 6, 7, 8, 11]], ["phrdom", "Фригійський домінант", [0, 1, 4, 5, 7, 8, 10]], ["hirajoshi", "Хірадзьоші", [0, 2, 3, 7, 8]], ["insen", "Ін-сен", [0, 1, 5, 7, 10]], ["whole", "Цілотоновий", [0, 2, 4, 6, 8, 10]], ["dim", "Зменшений", [0, 2, 3, 5, 6, 8, 9, 11]], ["chromatic", "Усі ноти", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]]];
function lpScale(name) {
  const own = LP_SCALES.find((x) => x[0] === name);
  if (own) return own[2];
  const m = (DSP.SCALES || {})[name] || [1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0];
  return m.map((v, i) => (v ? i : -1)).filter((i) => i >= 0);
}
function lpDeg(root, scale, deg, oct) {
  const sc = lpScale(scale), n = sc.length, o = Math.floor(deg / n), d = ((deg % n) + n) % n;
  return 12 * (oct + 1) + root + sc[d] + 12 * o;
}
function lpGenBank(genre, key, scale) {
  const G = LP_GENRES[genre] || LP_GENRES.trap, R = lpRng(genre.length * 977 + key * 31 + (scale === "major" ? 7 : 3));
  const cols = [];
  const drum = (pitch, steps, vel = 0.9, len = 16) => steps.map((s) => [s / 4, 0.12, pitch, typeof vel === "function" ? vel(s) : vel]).filter((n) => n[0] < len / 4);
  const kickPat = {
    trap: [[0, 10], [0, 7, 10], [0, 3, 10, 14], [0, 7, 10, 13], [0, 6, 10, 11, 14], [0, 3, 6, 10, 12], [0, 2, 7, 10, 11, 15], [0, 4, 8, 12]],
    hiphop: [[0, 10], [0, 7, 10], [0, 3, 8, 10], [0, 7, 9, 13], [0, 6, 10, 14], [0, 3, 7, 10, 14], [0, 2, 8, 10, 13], [0, 4, 8, 12]],
    house: [[0, 4, 8, 12], [0, 4, 8, 12], [0, 4, 8, 12, 14], [0, 4, 8, 11, 12], [0, 4, 7, 8, 12], [0, 3, 4, 8, 12], [0, 4, 8, 12, 15], [0, 2, 4, 8, 10, 12]],
    techno: [[0, 4, 8, 12], [0, 4, 8, 12, 14], [0, 4, 6, 8, 12], [0, 4, 8, 11, 12], [0, 3, 4, 8, 12], [0, 4, 8, 12, 13], [0, 2, 4, 8, 12, 14], [0, 4, 8, 10, 12, 15]],
    dnb: [[0, 10], [0, 10, 11], [0, 7, 10], [0, 2, 10], [0, 10, 13], [0, 6, 10], [0, 3, 10, 11], [0, 2, 7, 10]],
    pop: [[0, 8], [0, 8, 10], [0, 6, 8], [0, 4, 8, 12], [0, 7, 8], [0, 3, 8, 11], [0, 8, 10, 14], [0, 4, 8, 12, 14]],
    lofi: [[0, 9], [0, 7, 9], [0, 3, 9], [0, 7, 10], [0, 9, 14], [0, 6, 9], [0, 3, 7, 9], [0, 4, 9, 12]],
    afro: [[0, 7, 10], [0, 3, 7, 10], [0, 7, 10, 14], [0, 3, 6, 10], [0, 4, 7, 10], [0, 6, 7, 10, 13], [0, 3, 7, 10, 12], [0, 4, 7, 8, 10, 14]],
  }[genre] || [[0, 8]];
  const snareAt = genre === "dnb" ? [4, 12] : genre === "trap" ? [8] : [4, 12];
  const k = kickPat.map((st, i) => ({ name: `Бочка ${i + 1}`, drums: true, bars: 1, notes: drum(36, st, (s) => (s === 0 ? 1 : 0.85)) }));
  cols.push(k);
  cols.push([...Array(8)].map((_, i) => {
    const extra = [[], [], [15], [14, 15], [7, 15], [3, 11], [6, 14, 15], [2, 6, 10, 14, 15]][i];
    const base = genre === "trap" ? [8] : snareAt;
    const notes = drum(i % 2 ? 39 : 38, base, 0.95).concat(drum(i % 2 ? 38 : 39, extra, 0.45));
    if (i >= 5 && genre === "trap") notes.push(...drum(38, [12, 13, 14, 15], (s) => 0.3 + (s - 12) * 0.15));
    return { name: i % 2 ? "Хлопок" : "Малий", drums: true, bars: 1, notes };
  }));
  cols.push([...Array(8)].map((_, i) => {
    const notes = [];
    const div = [2, 2, 1, 1, 1, 1, 0.5, 0.5][i];
    for (let s = 0; s < 16; s += div) {
      const roll = genre === "trap" && i >= 4 && (s >= 12 && s < 14 || (i >= 6 && s >= 6 && s < 7));
      if (roll) { for (let r = 0; r < 3; r++) notes.push([(s + r / 3) / 4, 0.08, 42, 0.5 + r * 0.12]); continue; }
      notes.push([s / 4, 0.08, i >= 3 && s % 8 === 6 ? 46 : 42, s % 4 === 0 ? 0.8 : 0.5 + R() * 0.25]);
    }
    return { name: `Хети ${i + 1}`, drums: true, bars: 1, notes };
  }));
  cols.push([...Array(8)].map((_, i) => {
    const steps = [[3, 11], [2, 6, 10, 14], [5, 13], [1, 7, 9, 15], [3, 6, 11, 14], [0, 3, 6, 9, 12], [2, 5, 8, 11, 14], [1, 3, 5, 7, 9, 11, 13, 15]][i];
    const pitch = [56, 37, 45, 50, 56, 39, 47, 37][i];
    return { name: ["Дзвіночок", "Рімшот", "Томи", "Томи", "Дзвіночок", "Хлопки", "Перкусія", "Шейкер"][i], drums: true, bars: 1, notes: drum(pitch, steps, () => 0.45 + R() * 0.35) };
  }));
  const prog = scale === "major" ? [[0, 4, 5, 3], [0, 5, 3, 4], [5, 3, 0, 4], [0, 3, 4, 4], [3, 4, 0, 5], [0, 2, 3, 4], [5, 4, 3, 4], [0, 4, 3, 4]] : [[0, 5, 2, 6], [0, 3, 4, 4], [0, 6, 5, 6], [5, 6, 0, 0], [0, 2, 5, 4], [3, 4, 0, 0], [0, 5, 3, 4], [5, 3, 0, 6]];
  cols.push(prog.map((pg, i) => {
    const notes = [];
    pg.forEach((deg, bar) => {
      const root = lpDeg(key, scale, deg, 1);
      const rh = [[0, 2.5], [0, 1.5, 2, 3], [0, 0.75, 1.5, 2.5, 3.5], [0, 3], [0, 0.5, 1, 2, 2.5, 3], [0, 1, 2, 3], [0, 0.75, 1.5, 2, 2.75, 3.5], [0, 2]][i];
      rh.forEach((b, j) => notes.push([bar * 4 + b, Math.max(0.2, (rh[j + 1] ?? 4) - b - 0.05), root + (genre === "trap" && j % 3 === 2 ? 12 : 0), j ? 0.75 : 0.95]));
    });
    return { name: `Бас ${i + 1}`, inst: genre === "trap" || genre === "hiphop" ? "808 бас" : "Синт-бас", bars: 4, notes };
  }));
  cols.push(prog.map((pg, i) => {
    const notes = [];
    pg.forEach((deg, bar) => {
      const ch = [0, 2, 4, i >= 4 ? 6 : 7].map((x) => lpDeg(key, scale, deg + x, 3) - (x === 7 ? 12 : 0));
      const hits = [[0], [0, 2], [0, 1.5, 3], [0, 0.75, 2, 2.75], [0], [0, 2.5], [0.5, 1.5, 2.5, 3.5], [0, 1, 2, 3]][i];
      hits.forEach((h, j) => ch.forEach((p) => notes.push([bar * 4 + h, Math.max(0.25, (hits[j + 1] ?? 4) - h - 0.1), p, 0.6])));
    });
    return { name: `Акорди ${i + 1}`, inst: ["Теплий пад", "E-Piano (Rhodes)", "Піаніно (FM)", "Плак", "Теплий пад", "E-Piano (Rhodes)", "Плак", "Піаніно (FM)"][i], bars: 4, notes };
  }));
  cols.push([...Array(8)].map((_, i) => {
    const notes = [], RR = lpRng(31 + i * 17 + key);
    const div = [1, 0.5, 0.5, 0.25, 1, 0.5, 0.25, 0.5][i];
    for (let b = 0; b < 16; b += div) {
      if (i < 4 && RR() < 0.35) continue;
      const deg = i >= 4 ? [0, 2, 4, 7, 4, 2][Math.floor(b / div) % 6] + prog[i][Math.floor(b / 4)] : Math.floor(RR() * 8);
      notes.push([b, div * 0.9, lpDeg(key, scale, deg, 4), 0.55 + RR() * 0.3]);
    }
    return { name: i >= 4 ? `Арпеджіо ${i - 3}` : `Мелодія ${i + 1}`, inst: ["Плак", "Вокальний синт", "Плак", "Плак", "Плак", "Плак", "Вокальний синт", "Плак"][i], bars: 4, notes };
  }));
  cols.push(prog.map((pg, i) => {
    const notes = [];
    pg.forEach((deg, bar) => [0, 4, 7].forEach((x) => notes.push([bar * 4, 3.9, lpDeg(key, scale, deg + x, 2), 0.45])));
    return { name: `Пад ${i + 1}`, inst: "Теплий пад", bars: 4, notes };
  }));
  cols.forEach((col, c) => col.forEach((cl) => Object.assign(cl, { type: "pattern", color: LP_COLS[c] })));
  return { cols, bpm: G.bpm, kit: G.kit, swing: G.swing };
}
function lpKeyPad(code, upper) {
  for (let r = 0; r < 4; r++) {
    const c = LP_KEYROWS[r].indexOf(code);
    if (c >= 0) return [r + (upper ? 0 : 4), c];
  }
  return null;
}
function lpNoteAt(r, c, o) {
  const rs = o.rowStep || 3;
  if (o.layout === "chromatic") return 12 * (o.oct + 1) + o.key + (7 - r) * ({ 2: 4, 3: 5, 4: 7, 8: 8 }[rs] || 5) + c;
  const sc = lpScale(o.scale), deg = (7 - r) * rs + c;
  return 12 * (o.oct + 1) + o.key + sc[deg % sc.length] + 12 * Math.floor(deg / sc.length);
}
function lpDrumNote(r, c) {
  const q = (r < 4 ? 2 : 0) + (c < 4 ? 0 : 1), rr = 3 - (r % 4), cc = c % 4;
  return { q, note: 36 + rr * 4 + cc, idx: rr * 4 + cc };
}
const LP_DRUM_NAMES = { 36: "Бочка", 37: "Рімшот", 38: "Малий", 39: "Хлопок", 40: "Малий 2", 41: "Том низ", 42: "Хет", 43: "Том", 44: "Хет пед.", 45: "Том сер.", 46: "Відкр. хет", 47: "Том", 48: "Том вис.", 49: "Тарілка", 50: "Том вис.", 51: "Райд", 56: "Дзвіночок", 57: "Тарілка 2" };
const LP_DRUM_SET = [36, 37, 38, 39, 42, 44, 46, 49, 41, 43, 45, 47, 51, 56, 50, 57];

const LP = {
  open: false, ctx: null, out: null, comp: null, colG: [], fxIn: null, mode: "session", genre: "trap", pack: null, bank: null, bpm: 140, key: 5, scale: "minor",
  kits: ["trap", "909", "perc", "lofi"], preset: "Плак", oct: 3, layout: "scale", chord: false, playing: false, t0: 0, step: 0, nextT: 0, timer: 0, raf: 0,
  quant: 4, swing: 0, upper: false, showKeys: true, vel: 0.85, velMode: "human", repeat: 0, held: new Map(), heldFx: new Set(),
  col: [], seq: null, seqPage: 0, seqLen: 16, mixRow: 0, rec: null, midiRec: null, hw: null, xy: null, userPads: {}, buffers: new Map(), master: 0.85, lit: new Map(),
  rowStep: 3, arp: "off", arpRate: 0.25, arpNotes: [], arpI: 0, lights: "ripple", lfx: [], launch: "toggle", capBars: 0, capQ: true, hist: [], seqP: null, capRow: {}, midiOut: "", outNotes: new Map(),
};
function lpInit() {
  if (LP.ctx) return;
  LP.ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: "interactive" });
  const C = LP.ctx;
  LP.comp = C.createDynamicsCompressor();
  LP.comp.threshold.value = -10; LP.comp.ratio.value = 4; LP.comp.attack.value = 0.003; LP.comp.release.value = 0.15;
  LP.out = C.createGain(); LP.out.gain.value = LP.master;
  LP.fxIn = C.createGain();
  LP.filter = C.createBiquadFilter(); LP.filter.type = "lowpass"; LP.filter.frequency.value = 20000; LP.filter.Q.value = 0.7;
  LP.hpf = C.createBiquadFilter(); LP.hpf.type = "highpass"; LP.hpf.frequency.value = 10;
  LP.eqLo = C.createBiquadFilter(); LP.eqLo.type = "lowshelf"; LP.eqLo.frequency.value = 180;
  LP.eqHi = C.createBiquadFilter(); LP.eqHi.type = "highshelf"; LP.eqHi.frequency.value = 4000;
  LP.gate = C.createGain();
  LP.crushOn = C.createGain(); LP.crushOn.gain.value = 0;
  LP.dry = C.createGain();
  const crush = C.createWaveShaper();
  const curve = new Float32Array(1024);
  for (let i = 0; i < 1024; i++) { const x = i / 511.5 - 1; curve[i] = Math.round(x * 6) / 6; }
  crush.curve = curve;
  const crushLp = C.createBiquadFilter(); crushLp.type = "lowpass"; crushLp.frequency.value = 3200;
  LP.delay = C.createDelay(2); LP.delayFb = C.createGain(); LP.delayFb.gain.value = 0.45; LP.delaySend = C.createGain(); LP.delaySend.gain.value = 0;
  LP.verb = C.createConvolver(); LP.verbSend = C.createGain(); LP.verbSend.gain.value = 0.08;
  LP.verb.buffer = DSP.makeIR ? DSP.makeIR(C, 2.6, 2.2) : null;
  LP.fxIn.connect(LP.filter); LP.filter.connect(LP.hpf); LP.hpf.connect(LP.eqLo); LP.eqLo.connect(LP.eqHi); LP.eqHi.connect(LP.gate);
  LP.gate.connect(LP.dry); LP.gate.connect(crush); crush.connect(crushLp); crushLp.connect(LP.crushOn);
  LP.dry.connect(LP.comp); LP.crushOn.connect(LP.comp);
  LP.gate.connect(LP.delaySend); LP.delaySend.connect(LP.delay); LP.delay.connect(LP.delayFb); LP.delayFb.connect(LP.delay); LP.delay.connect(LP.comp);
  LP.gate.connect(LP.verbSend); if (LP.verb.buffer) { LP.verbSend.connect(LP.verb); LP.verb.connect(LP.comp); }
  LP.comp.connect(LP.out); LP.out.connect(C.destination);
  LP.an = C.createAnalyser(); LP.an.fftSize = 1024; LP.out.connect(LP.an);
  for (let i = 0; i < 9; i++) { const g = C.createGain(); g.connect(LP.fxIn); LP.colG.push(g); }
  LP.col = [...Array(8)].map(() => ({ play: -1, queue: -1, stopQ: false, start: 0, src: null, vol: 0.8, mute: false, solo: false }));
  lpLoadState();
  if (!LP.bank) lpSetGenre(LP.genre, true);
  if (!LP.seq) LP.seq = LP_LANES.map(() => Array(32).fill(0));
  if (!LP.seqP) LP.seqP = LP_LANES.map(() => Array(32).fill(1));
  lpApplyMix();
  if (DSP.ensureWorklets) DSP.ensureWorklets(C).catch(() => {});
  if (LP.pack) lpLoadPack(LP.pack, true).then(() => lpRestoreUser()).catch(() => { LP.pack = null; lpRestoreUser(); });
  else lpRestoreUser();
}
function lpSaveState() {
  const s = { genre: LP.genre, key: LP.key, scale: LP.scale, bpm: LP.bpm, kits: LP.kits, preset: LP.preset, oct: LP.oct, layout: LP.layout, chord: LP.chord, quant: LP.quant, swing: LP.swing,
    showKeys: LP.showKeys, velMode: LP.velMode, vel: LP.vel, seq: LP.seq, seqP: LP.seqP, seqLen: LP.seqLen, master: LP.master, mode: LP.mode, vols: LP.col.map((c) => c.vol),
    rowStep: LP.rowStep, arp: LP.arp, arpRate: LP.arpRate, lights: LP.lights, launch: LP.launch, capBars: LP.capBars, capQ: LP.capQ, midiOut: LP.midiOut, capRow: LP.capRow,
    pack: LP.pack || null,
    user: Object.fromEntries(Object.entries(LP.userPads).map(([k, v]) => [k, v.type === "pattern" ? { type: "pattern", user: true, name: v.name, drums: v.drums, kit: v.kit, inst: v.inst, bars: v.bars, notes: v.notes, color: v.color } : v.lib ? { lib: v.lib, name: v.name, color: v.color, oneshot: v.oneshot, bpm: v.bpm, bars: v.bars } : { name: v.name, key: v.key, color: v.color, oneshot: v.oneshot }])) };
  try { localStorage.setItem("inkbeat.lp", JSON.stringify(s)); } catch (e) {}
}
function lpLoadState() {
  let s = null;
  try { s = JSON.parse(localStorage.getItem("inkbeat.lp") || "null"); } catch (e) {}
  if (!s) return;
  for (const k of ["genre", "key", "scale", "bpm", "kits", "preset", "oct", "layout", "chord", "quant", "swing", "showKeys", "velMode", "vel", "seq", "seqP", "seqLen", "master", "mode", "rowStep", "arp", "arpRate", "lights", "launch", "capBars", "capQ", "midiOut", "capRow", "pack"]) if (s[k] != null) LP[k] = s[k];
  if (s.vols) s.vols.forEach((v, i) => { if (LP.col[i]) LP.col[i].vol = v; });
  LP.userMeta = s.user || {};
  LP.bank = lpGenBank(LP.genre, LP.key, LP.scale);
}
async function lpRestoreUser() {
  for (const [k, v] of Object.entries(LP.userMeta || {})) {
    if (v.type === "pattern") { const [c, r] = k.split(":").map(Number); if (LP.bank.cols[c]) { LP.userPads[k] = v; LP.bank.cols[c][r] = v; } continue; }
    if (v.lib && typeof libBuffer === "function") {
      try {
        const b = await libBuffer(v.lib);
        if (k.startsWith("drum:")) LP.userPads[k] = { buf: b, name: v.name, lib: v.lib, oneshot: true, color: v.color };
        else { const [c, r] = k.split(":").map(Number); const cl = { type: "audio", buf: b, name: v.name, bars: v.bars || 1, color: v.color, oneshot: v.oneshot, bpm: v.bpm, lib: v.lib }; LP.userPads[k] = cl; if (LP.bank.cols[c]) LP.bank.cols[c][r] = cl; }
      } catch (e) {}
      continue;
    }
    const ab = await IB.get(v.key);
    if (!ab) continue;
    try { await lpAttachAudio(k, ab.slice(0), v.name, v.oneshot, true); } catch (e) {}
  }
  lpPaint();
}
function lpSetGenre(g, keepKey) {
  const G = LP_GENRES[g] || LP_GENRES.trap;
  LP.genre = g;
  LP.pack = null;
  LP.kits = LP.kits.map((k) => (String(k).startsWith("pk:") ? G.kit : k));
  if (!keepKey) { LP.key = G.key; LP.scale = G.scale; }
  LP.bpm = G.bpm; LP.swing = G.swing; LP.kits[0] = G.kit;
  LP.bank = lpGenBank(g, LP.key, LP.scale);
  lpUserToBank();
  lpStopAll(true);
}
function lpUserToBank() {
  for (const k of Object.keys(LP.userPads)) {
    if (k.startsWith("drum:")) continue;
    const [c, r] = k.split(":").map(Number);
    if (LP.bank.cols[c]) LP.bank.cols[c][r] = LP.userPads[k];
  }
}
function lpApplyMix() {
  const anySolo = LP.col.some((c) => c.solo);
  LP.col.forEach((c, i) => {
    const on = !c.mute && (!anySolo || c.solo);
    LP.colG[i].gain.setTargetAtTime(on ? c.vol : 0, LP.ctx.currentTime, 0.015);
  });
  LP.colG[8].gain.value = 0.9;
  LP.out.gain.setTargetAtTime(LP.master, LP.ctx.currentTime, 0.02);
}
function lpBeatDur() { return 60 / LP.bpm; }
function lpNow() { return (LP.ctx.currentTime - LP.t0) / lpBeatDur(); }
function lpStart() {
  if (LP.playing) return;
  LP.ctx.resume();
  LP.playing = true;
  LP.t0 = LP.ctx.currentTime + 0.08;
  LP.step = 0;
  LP.nextT = LP.t0;
  clearInterval(LP.timer);
  LP.timer = setInterval(lpTick, 20);
  lpTick();
  lpPaint();
}
function lpStop() {
  LP.playing = false;
  clearInterval(LP.timer);
  LP.col.forEach((c, i) => lpKill(i));
  lpPaint();
}
function lpKill(i) {
  const c = LP.col[i];
  if (c.src) { try { c.src.stop(); } catch (e) {} c.src = null; }
  c.play = -1; c.queue = -1; c.stopQ = false;
}
function lpStopAll(hard) {
  if (!LP.col.length) return;
  LP.col.forEach((c, i) => { if (hard || !LP.playing) lpKill(i); else if (c.play >= 0 || c.queue >= 0) { c.stopQ = true; c.queue = -1; } });
  lpPaint();
}
function lpInst(name) {
  const real = name === "808 бас" ? "808" : name;
  const p = Plugins.presetByName(real) || Plugins.presetByName("Плак");
  return { type: "synth", preset: real, params: p };
}
const LP_INST = new Map();
const LP_PKS = [["pk:808", "808 бас з набору", "808"], ["pk:stab", "Акорд-стаб з набору", "stab"], ["pk:vox", "Вокал з набору", "vox"]];
function lpPackRole(role, pick) {
  const ready = LP.pack && typeof SLIB !== "undefined" && SLIB.ready.get(LP.pack);
  const list = ready && ready[role];
  if (!list || !list.length) return null;
  return list[Math.min(list.length - 1, pick || 0)];
}
function lpNote(dest, inst, p, v, t, dur) {
  if (inst && inst.type === "lpsample") {
    const x = lpPackRole(inst.role, inst.role === "stab" ? 2 : 0);
    if (!x) return DSP.playNote(LP.ctx, dest, lpInstCached("Плак"), p, v, t, dur, LP.buffers);
    const s = LP.ctx.createBufferSource(), g = LP.ctx.createGain(), root = x.it.root || 60;
    s.buffer = x.b;
    s.playbackRate.value = Math.pow(2, (p - root) / 12);
    g.gain.setValueAtTime(v * 1.1, t);
    g.gain.setTargetAtTime(0, t + Math.max(0.05, dur), 0.08);
    s.connect(g); g.connect(dest);
    s.start(t);
    s.stop(t + Math.max(0.05, dur) + 0.8);
    return;
  }
  DSP.playNote(LP.ctx, dest, inst, p, v, t, dur, LP.buffers);
}
function lpInstCached(name) {
  if (typeof name === "string" && name.startsWith("pk:")) { const x = LP_PKS.find((k) => k[0] === name); return { type: "lpsample", role: x ? x[2] : "stab" }; }
  if (!LP_INST.has(name)) LP_INST.set(name, lpInst(name)); return LP_INST.get(name); }
function lpHit(dest, kit, pitch, vel, t) {
  const pad = LP.userPads["drum:" + kit + ":" + pitch];
  if (pad && pad.buf) return lpPlayBuf(dest, pad.buf, vel, t);
  if (KIT_SYN.has(kit)) kitSynth(LP.ctx, dest, kit, pitch, vel, t, {});
  else DSP.playNote(LP.ctx, dest, { type: "drums", kit, pads: {} }, pitch, vel, t, 0.2, LP.buffers);
}
function lpPlayBuf(dest, buf, vel, t, loop, rate) {
  const s = LP.ctx.createBufferSource(), g = LP.ctx.createGain();
  s.buffer = buf; s.loop = !!loop; g.gain.value = vel;
  if (rate && Math.abs(rate - 1) > 1e-4) s.playbackRate.value = rate;
  s.connect(g); g.connect(dest); s.start(t);
  return s;
}
function lpPlayClipNotes(i, cl, from, to, base) {
  const len = cl.bars * 4, dest = LP.colG[i];
  for (const [b, d, p, v, kit] of cl.notes) {
    let k = Math.floor((from - base - b) / len);
    for (let beat = base + b + Math.max(0, k) * len; beat < to; beat += len) {
      if (beat < from) continue;
      const sw = LP.swing && Math.abs(((b * 4) % 2) - 1) < 1e-6 ? LP.swing * 0.25 : 0;
      const t = LP.t0 + (beat + sw) * lpBeatDur();
      if (cl.drums) lpHit(dest, kit || cl.kit || LP.kits[0], p, v, t);
      else lpNote(dest, lpInstCached(cl.inst || LP.preset), p, v * 0.8, t, d * lpBeatDur());
      lpLog(cl.drums ? "drums" : cl.inst || LP.preset, beat, d, p, v, !!cl.drums);
    }
  }
}
function lpLog(name, beat, d, p, v, drums) {
  const R = LP.midiRec;
  if (!R) return;
  if (String(name).startsWith("pk:")) name = (LP_PKS.find((k) => k[0] === name) || [0, "Семпл з набору"])[1];
  const b = beat - R.b0;
  if (b < 0) return;
  const tr = R.tracks[name] || (R.tracks[name] = { name, drums, notes: [] });
  tr.notes.push([+b.toFixed(4), Math.max(0.05, d), p, v]);
}
function lpHist(drums, p, v, inst, kit, t) {
  const e = { t: t ?? LP.ctx.currentTime, d: drums ? 0.12 : 0.5, p, v, drums, inst, kit };
  LP.hist.push(e);
  const lim = LP.ctx.currentTime - 180;
  while (LP.hist.length && (LP.hist[0].t < lim || LP.hist.length > 4000)) LP.hist.shift();
  return e;
}
function lpCaptureNotes(hist, o) {
  const bd = o.bd, ev = hist.filter((e) => e.t <= o.now + 0.05).sort((a, b) => a.t - b.t);
  if (!ev.length) return null;
  let i = ev.length - 1;
  while (i > 0 && ev[i].t - ev[i - 1].t < o.gap * bd && ev[ev.length - 1].t - ev[i - 1].t < 32 * bd) i--;
  const seg = ev.slice(i);
  const toBeat = (t) => (o.t0 != null ? (t - o.t0) / bd : (t - seg[0].t) / bd);
  let b0 = toBeat(seg[0].t);
  b0 = o.t0 != null ? Math.floor(b0 / 4 + 1e-6) * 4 : Math.round(b0 * 4) / 4;
  const span = toBeat(seg[seg.length - 1].t) + 0.25 - b0;
  const bars = o.bars || [1, 2, 4, 8].find((n) => n * 4 >= span - 1e-6) || 8;
  const L = bars * 4, parts = [];
  for (const drums of [true, false]) {
    const part = seg.filter((e) => e.drums === drums && toBeat(e.t) - b0 < L + 0.125);
    if (!part.length) continue;
    const notes = part.map((e) => {
      let b = toBeat(e.t) - b0;
      if (o.quant) b = Math.round(b * 4) / 4;
      b = ((b % L) + L) % L;
      const n = [+b.toFixed(4), Math.max(0.1, Math.min(L, e.d)), e.p, e.v];
      if (drums && e.kit) n.push(e.kit);
      return n;
    }).sort((a, b) => a[0] - b[0]);
    parts.push({ drums, bars, notes, inst: part[0].inst, kit: part[0].kit });
  }
  return parts;
}
function lpCapture() {
  const parts = lpCaptureNotes(LP.hist, { bd: lpBeatDur(), now: LP.ctx.currentTime, gap: 4, t0: LP.playing ? LP.t0 : null, bars: LP.capBars, quant: LP.capQ });
  if (!parts || !parts.length) return toast("Ще нічого не зіграно в режимах «Барабани» чи «Ноти». Пограйте — і натисніть «Захопити» (P): зігране стане лупом.", true);
  const names = [];
  for (const pt of parts) {
    const col = pt.drums ? 3 : 6;
    const row = LP.capRow[col] = (((LP.capRow[col] ?? 8) - 1) + 8) % 8;
    const cl = { type: "pattern", user: true, name: pt.drums ? "★ Мій біт" : "★ Моя партія", drums: pt.drums, kit: pt.drums ? pt.kit || LP.kits[0] : undefined, inst: pt.drums ? undefined : pt.inst || LP.preset, bars: pt.bars, notes: pt.notes, color: LP_COLS[col] };
    LP.userPads[`${col}:${row}`] = cl;
    LP.bank.cols[col][row] = cl;
    if (!LP.playing) lpStart();
    LP.col[col].queue = row; LP.col[col].stopQ = false;
    names.push(`${pt.drums ? "біт" : "партію"} (${pt.bars} такт., стовпець ${col + 1})`);
  }
  lpSaveState();
  lpPaint(true);
  toast(`Захоплено ${names.join(" і ")} — уже грає в такт. Правий клік по паду в «Сесії» поверне вбудований луп.`);
}
function lpArpSeq() {
  const uniq = [...new Map(LP.arpNotes.map((n) => [n.p, n])).values()];
  const up = uniq.slice().sort((a, b) => a.p - b.p);
  if (LP.arp === "down") return up.reverse();
  if (LP.arp === "updown") return up.length > 2 ? up.concat(up.slice(1, -1).reverse()) : up;
  if (LP.arp === "played") return uniq;
  if (LP.arp === "oct") return up.concat(up.map((n) => Object.assign({}, n, { p: n.p + 12 })));
  if (LP.arp === "random") return [up[Math.floor(Math.random() * up.length)]];
  return up;
}
function lpVoice(p, v, t, inst) {
  const g = LP.ctx.createGain();
  g.connect(LP.colG[8]);
  lpNote(g, inst, p, v * 0.8, t, 8);
  return g;
}
function lpRelease(gs) {
  const t = LP.ctx.currentTime;
  for (const g of gs || []) { g.gain.setTargetAtTime(0, t, 0.08); setTimeout(() => { try { g.disconnect(); } catch (e) {} }, 1500); }
}
function lpChordOf(base) {
  if (!LP.chord) return [base];
  const sc = lpScale(LP.scale), rel = ((base - LP.key) % 12 + 12) % 12, di = sc.indexOf(rel);
  return [0, 2, 4].map((x, i) => (di < 0 ? base + [0, 4, 7][i] : lpDeg(LP.key, LP.scale, di + x, Math.floor((base - LP.key) / 12) - 1)));
}
function lpOut(on, p, v, drums) {
  if (!LP.midiOut || !LP.hw || !LP.hw.acc) return;
  const o = [...LP.hw.acc.outputs.values()].find((x) => x.id === LP.midiOut);
  if (!o) return;
  const ch = drums ? 9 : 0;
  try { o.send(on ? [0x90 | ch, p, Math.max(1, Math.round(v * 127))] : [0x80 | ch, p, 0]); if (on && drums) o.send([0x80 | ch, p, 0], performance.now() + 90); } catch (e) {}
}
function lpTick() {
  if (!LP.playing) return;
  const ahead = LP.ctx.currentTime + 0.12, bd = lpBeatDur();
  const from = (LP.nextT - LP.t0) / bd, to = (ahead - LP.t0) / bd;
  if (to <= from) return;
  const q = LP.quant || 0.25;
  const nextQ = Math.ceil(from / q - 1e-9) * q;
  LP.col.forEach((c, i) => {
    if ((c.queue >= 0 || c.stopQ) && (q <= 0.25 || (nextQ >= from && nextQ < to))) {
      const at = q <= 0.25 ? from : nextQ;
      if (c.src) { try { c.src.stop(LP.t0 + at * bd); } catch (e) {} c.src = null; }
      if (c.stopQ) { c.play = -1; c.stopQ = false; }
      if (c.queue >= 0) {
        c.play = c.queue; c.start = at; c.queue = -1;
        const cl = LP.bank.cols[i][c.play];
        if (cl && cl.type === "audio") c.src = lpPlayBuf(LP.colG[i], cl.buf, 0.9, LP.t0 + at * bd, !cl.oneshot, cl.bpm && !cl.oneshot ? LP.bpm / cl.bpm : 1), cl.oneshot && (c.src.onended = () => { if (c.play >= 0 && LP.bank.cols[i][c.play] === cl) { c.play = -1; lpPaint(); } });
      }
      lpPaint();
    }
    if (c.play >= 0) {
      const cl = LP.bank.cols[i][c.play];
      if (cl && cl.type === "pattern") lpPlayClipNotes(i, cl, Math.max(from, c.start), to, c.start);
    }
  });
  if (LP.mode === "seq" || LP.seqOn) lpSeqTick(from, to);
  for (const [k, h] of LP.held) if (h.repeat && LP.repeat) {
    for (let b = Math.ceil(from / LP.repeat) * LP.repeat; b < to; b += LP.repeat) if (b > h.at + 1e-6) h.fire(LP.t0 + b * bd, b);
  }
  if (LP.arp !== "off" && LP.arpNotes.length) {
    const rate = LP.arpRate, inst = lpInstCached(LP.preset);
    for (let b = Math.ceil(from / rate - 1e-9) * rate; b < to; b += rate) {
      const seq = lpArpSeq();
      if (!seq.length) break;
      const n = seq[LP.arpI++ % seq.length], t = LP.t0 + b * bd;
      lpNote(LP.colG[8], inst, n.p, n.v * 0.8, t, rate * bd * 0.85);
      lpLog(LP.preset, b, rate * 0.85, n.p, n.v, false);
      const e = lpHist(false, n.p, n.v, LP.preset, null, t);
      e.d = rate * 0.85;
    }
  }
  LP.nextT = ahead;
}
function lpSeqTick(from, to) {
  const n = LP.seqLen, sd = 0.25, bd = lpBeatDur();
  for (let s = Math.ceil(from / sd - 1e-9); s * sd < to; s++) {
    const idx = ((s % n) + n) % n;
    const sw = s % 2 ? LP.swing * sd : 0;
    const t = LP.t0 + (s * sd + sw) * bd;
    LP_LANES.forEach(([, pitch], lane) => {
      const v = LP.seq[lane][idx];
      const pr = LP.seqP && LP.seqP[lane] ? LP.seqP[lane][idx] : 1;
      if (v && (pr >= 1 || Math.random() < pr)) { lpHit(LP.colG[8], LP.kits[0], pitch, v === 2 ? 1 : 0.7, t); lpLog("drums", s * sd, 0.12, pitch, v === 2 ? 1 : 0.7, true); }
    });
  }
}
function lpVel(r) {
  if (LP.velMode === "fixed") return LP.vel;
  if (LP.velMode === "pos" && r != null) return Math.max(0.2, Math.min(1, r));
  return Math.max(0.2, Math.min(1, LP.vel + (Math.random() - 0.5) * 0.18));
}
function lpPadDown(r, c, velPos, src) {
  LP.ctx.resume();
  const key = r + ":" + c, m = LP.mode, now = LP.ctx.currentTime + 0.005;
  if (m === "session") {
    const col = LP.col[c], cl = LP.bank.cols[c][r];
    if (!cl) return;
    if (!LP.playing) lpStart();
    if (LP.launch === "gate") { col.queue = r; col.stopQ = false; LP.held.set(key, { gate: true }); }
    else if (col.play === r && LP.quant > 0 && LP.launch === "toggle") { col.stopQ = true; col.queue = -1; }
    else { col.queue = r; col.stopQ = false; }
    if (LP.quant === 0) { LP.nextT = LP.ctx.currentTime; }
    lpLight(r, c, cl.color);
    lpPaint();
    return;
  }
  if (m === "drums") {
    const { q, note, idx } = lpDrumNote(r, c), kit = LP.kits[q] || "trap", v = lpVel(velPos);
    const pitch = q === 3 ? LP_DRUM_SET[idx] : note;
    const pp = lpPackPad(kit, q, idx);
    if (pp) {
      const fire = (t, b) => { lpPlayBuf(LP.colG[8], pp.b, v * (pp.mel ? 0.9 : 1), t, false, pp.rate); lpLog("drums", b ?? lpBeatNow(), 0.12, pitch, v, true); lpHist(true, pitch, v, null, kit, t); };
      fire(now);
      LP.held.set(key, { repeat: true, at: LP.playing ? lpNow() : 0, fire });
      lpFlash(r, c);
      lpLight(r, c, ["#ff8a00", "#2fa8ff", "#7ed957", "#ff4fd8"][q]);
      return;
    }
    const fire = (t, b) => { lpHit(LP.colG[8], kit, pitch, v, t); lpLog("drums", b ?? lpBeatNow(), 0.12, pitch, v, true); lpHist(true, pitch, v, null, kit, t); lpOut(true, pitch, v, true); };
    fire(now);
    LP.held.set(key, { repeat: true, at: LP.playing ? lpNow() : 0, fire });
    lpFlash(r, c);
    lpLight(r, c, ["#ff8a00", "#2fa8ff", "#7ed957", "#ff4fd8"][q]);
    return;
  }
  if (m === "keys") {
    const base = lpNoteAt(r, c, LP), v = lpVel(velPos), inst = lpInstCached(LP.preset), notes = lpChordOf(base);
    lpFlash(r, c);
    lpLight(r, c, ((base - LP.key) % 12 + 12) % 12 === 0 ? "#8b5cf6" : "#2fa8ff");
    if (LP.arp !== "off") {
      notes.forEach((p) => LP.arpNotes.push({ p, v, key }));
      if (!LP.playing) lpStart();
      LP.held.set(key, { repeat: false, arp: true, notes });
      lpPaint();
      return;
    }
    const fire = (t, b) => notes.forEach((p) => { lpNote(LP.colG[8], inst, p, v * 0.8, t, LP.repeat * lpBeatDur() * 0.9); lpLog(LP.preset, b ?? lpBeatNow(), LP.repeat, p, v, false); const e = lpHist(false, p, v, LP.preset, null, t); e.d = LP.repeat; });
    let voices = null, hist = null;
    if (LP.repeat) fire(now);
    else { voices = notes.map((p) => lpVoice(p, v, now, inst)); hist = notes.map((p) => lpHist(false, p, v, LP.preset, null, now)); notes.forEach((p) => lpOut(true, p, v, false)); }
    LP.held.set(key, { repeat: true, at: LP.playing ? lpNow() : 0, fire, b0: lpBeatNow(), notes, v, rep: !!LP.repeat, voices, hist });
    lpPaint();
    return;
  }
  if (m === "seq") {
    const step = LP.seqPage * 8 + c;
    if (step >= LP.seqLen) return;
    LP.seq[7 - r][step] = (LP.seq[7 - r][step] + 1) % 3;
    if (!LP.seq[7 - r][step] && LP.seqP) LP.seqP[7 - r][step] = 1;
    if (LP.seq[7 - r][step]) lpHit(LP.colG[8], LP.kits[0], LP_LANES[7 - r][1], 0.8, now);
    lpSaveState();
    lpPaint();
    return;
  }
  if (m === "mixer") {
    const col = LP.col[c];
    if (r === 7) col.mute = !col.mute;
    else if (r === 6) col.solo = !col.solo;
    else col.vol = [1, 0.85, 0.7, 0.55, 0.4, 0.2][r];
    lpApplyMix();
    lpSaveState();
    lpPaint();
    return;
  }
  if (m === "fx") {
    if (c < 4) { LP.xy = { r, c }; lpXY(); }
    else { const f = LP_FX[(r % 6) * 2 + (c % 2)]; if (r < 6 && f) { LP.heldFx.add(f[0]); lpFxOn(f[0]); } }
    LP.held.set(key, { repeat: false });
    lpPaint();
  }
}
function lpPackLayout(ready, q) {
  const take = (role, n) => (ready[role] || []).slice(0, n);
  if (q === 0) return [...take("kick", 5), ...take("snare", 3), ...take("clap", 3), ...take("hat", 3), ...take("open", 2)].slice(0, 16);
  if (q === 1) return [...take("perc", 4), ...take("crash", 1), ...take("ride", 1), ...take("vox", 3), ...take("fx", 7)].slice(0, 16);
  return null;
}
function lpPackPad(kit, q, idx) {
  if (typeof kit !== "string" || !kit.startsWith("pk:") || typeof SLIB === "undefined") return null;
  const gid = kit.slice(3), ready = SLIB.ready.get(gid);
  if (!ready) { libKitLoad(gid).then(() => lpPaint()).catch(() => {}); return null; }
  if (q >= 2) {
    const role = q === 2 ? "808" : "stab", list = ready[role] || [];
    const x = role === "stab" ? list.find((y) => /Дзвін/.test(y.it.name)) || list[0] : list[0];
    if (!x) return null;
    return { b: x.b, rate: Math.pow(2, idx / 12), mel: true, name: `${role === "808" ? "808" : tr("Дзвін")} ${["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][((x.it.root || 36) + idx) % 12]}` };
  }
  const lay = lpPackLayout(ready, q), x = lay && lay[idx];
  return x ? { b: x.b, rate: 1, name: x.it.name.split(" · ").slice(1).join(" · ") } : null;
}
async function lpLoadPack(gid, quiet) {
  if (typeof libLoad !== "function") return;
  await libLoad();
  const g = libGenreOf(gid), its = SLIB.items.filter((i) => i.genre === gid);
  if (!its.length) return quiet || toast(tr("Цей набір ще не створено. Він з'явиться сам у фоні, або створіть його у «Бібліотека звуків» → «Жанрові набори…»."), true);
  if (!quiet) toast(`${tr("Ставлю набір")} «${tr(g ? g.name : gid)}» ${tr("на лончпад…")}`);
  const by = (roles) => its.filter((i) => roles.includes(i.role));
  const lists = [by(["drums"]), by(["top", "perc_loop", "full"]), by(["bass"]), by(["chords"]), by(["melody", "arp"]), by(["vox_loop", "pad"]), by(["stab"]).concat(by(["808"])), by(["fx"]).concat(by(["vox"]))];
  const cols = lists.map(() => Array(8).fill(null));
  const short = (n) => n.split(" · ").slice(1, 2).join("").replace(/\s*\(.*\)$/, "");
  await Promise.all(lists.flatMap((list, c) => list.slice(0, 8).map(async (it, r) => {
    try {
      const b = await libBuffer(it.id);
      const loop = it.kind === "loop";
      cols[c][r] = { type: "audio", buf: b, name: short(it.name), bars: loop ? it.bars || Math.max(1, Math.round(b.duration / (240 / (it.bpm || LP.bpm)))) : 1, color: LP_COLS[c], oneshot: !loop, bpm: loop ? it.bpm : null, lib: it.id };
    } catch (e) {}
  })));
  LP.bank = { cols, bpm: g ? g.bpm : LP.bpm, kit: "pk:" + gid, swing: 0 };
  LP.pack = gid;
  if (g) LP.bpm = g.bpm;
  const ki = its.find((i) => i.key);
  if (ki) { LP.key = ki.key.tonic; LP.scale = ki.key.mode === "major" ? "major" : "minor"; }
  LP.kits = ["pk:" + gid, "pk:" + gid, "pk:" + gid, "pk:" + gid];
  await libKitLoad(gid).catch(() => {});
  lpUserToBank();
  lpStopAll(true);
  if (!quiet) lpSaveState();
  if (LP.m && !LP.m.hidden) { lpRenderSide(); lpPaint(true); }
  if (!quiet) toast(`${tr("Набір на лончпаді")}: ${tr("стовпці — лупи ударних, хети й готовий біт, бас, акорди, мелодії, вокал і пади, стаби й 808, ефекти. У режимі «Барабани» — удари набору, внизу праворуч перкусія й ефекти, вгорі 808 і дзвін по нотах.")}`);
}
function lpRateUpdate() {
  LP.col.forEach((c, i) => {
    const cl = c.play >= 0 ? LP.bank.cols[i][c.play] : null;
    if (c.src && cl && cl.type === "audio" && cl.bpm && !cl.oneshot) c.src.playbackRate.setTargetAtTime(LP.bpm / cl.bpm, LP.ctx.currentTime, 0.02);
  });
}
async function lpLibPick(slot) {
  if (typeof libPick !== "function") return;
  const isDrum = slot.startsWith("drum:");
  const r = await libPick({ title: isDrum ? tr("Звук для пада") : tr("Луп або звук для пада"), midi: !isDrum, filter: isDrum ? (i) => i.kind !== "loop" : null });
  if (!r || !r.item) return;
  const it = r.item, short = it.name.split(" · ").slice(1, 2).join("").replace(/\s*\(.*\)$/, "") || it.name;
  try {
    if (isDrum) {
      const b = await libBuffer(it.id);
      LP.userPads[slot] = { buf: b, name: short, lib: it.id, oneshot: true, color: "#ff4fd8" };
    } else {
      const [c, rr] = slot.split(":").map(Number);
      let cl;
      if (r.midi) {
        const nd = await libNotes(it.id);
        let semis = 0;
        if (nd.key) { semis = ((LP.key - nd.key.tonic) % 12 + 12) % 12; if (semis > 6) semis -= 12; }
        cl = { type: "pattern", user: true, name: "★ " + short, inst: LP.preset, bars: nd.bars || 4, notes: (nd.notes || []).map((n) => [n[0], n[1], n[2] + semis, n[3]]), color: LP_COLS[c] };
      } else {
        const b = await libBuffer(it.id), loop = it.kind === "loop";
        cl = { type: "audio", buf: b, name: short, bars: loop ? it.bars || Math.max(1, Math.round(b.duration / (240 / (it.bpm || LP.bpm)))) : 1, color: LP_COLS[c], oneshot: !loop, bpm: loop ? it.bpm : null, lib: it.id };
      }
      LP.userPads[slot] = cl;
      LP.bank.cols[c][rr] = cl;
    }
    lpSaveState();
    lpPaint();
    toast(`«${short}» ${tr("тепер на паді")}${r.midi ? tr(" — як ноти, що грають вибраним синтезатором у тональності лончпада") : ""}.`);
  } catch (e) { toast(e.message, true); }
}
function lpBeatNow() { return LP.playing ? lpNow() : (LP.ctx.currentTime - (LP.free0 || (LP.free0 = LP.ctx.currentTime))) / lpBeatDur(); }
function lpPadUp(r, c) {
  const key = r + ":" + c, h = LP.held.get(key);
  LP.held.delete(key);
  if (LP.mode === "fx") {
    if (c < 4) { if (![...LP.held.keys()].some((k) => +k.split(":")[1] < 4)) { LP.xy = null; lpXY(); } }
    else { const f = LP_FX[(r % 6) * 2 + (c % 2)]; if (f && LP.heldFx.has(f[0])) { LP.heldFx.delete(f[0]); lpFxOff(f[0]); } }
    lpPaint();
  }
  if (h && h.gate && LP.mode === "session") {
    const col = LP.col[c];
    if (col.queue === r) col.queue = -1;
    else if (col.play === r) { if (LP.quant === 0) lpKill(c); else col.stopQ = true; }
  }
  if (h && h.arp) { LP.arpNotes = LP.arpNotes.filter((n) => n.key !== key); if (!LP.arpNotes.length) LP.arpI = 0; }
  if (h && h.voices) { lpRelease(h.voices); h.notes.forEach((p) => lpOut(false, p, 0, false)); }
  if (h && h.hist) { const d = Math.max(0.1, (LP.ctx.currentTime - h.hist[0].t) / lpBeatDur()); h.hist.forEach((e) => e.d = d); }
  if (LP.mode === "keys" && h && h.notes && !h.rep && !h.arp && LP.midiRec) {
    const d = Math.max(0.1, lpBeatNow() - h.b0);
    h.notes.forEach((p) => lpLog(LP.preset, h.b0, d, p, h.v, false));
  }
  if (h) lpPaint();
}
function lpXY() {
  const C = LP.ctx, t = C.currentTime;
  if (!LP.xy) { LP.filter.frequency.setTargetAtTime(20000, t, 0.05); LP.filter.Q.setTargetAtTime(0.7, t, 0.05); return; }
  const x = LP.xy.c / 3, y = 1 - LP.xy.r / 7;
  LP.filter.frequency.setTargetAtTime(160 * Math.pow(110, x), t, 0.04);
  LP.filter.Q.setTargetAtTime(0.7 + y * 14, t, 0.04);
}
function lpFxOn(f) {
  const C = LP.ctx, t = C.currentTime, bd = lpBeatDur();
  if (f === "lp") LP.filter.frequency.setTargetAtTime(500, t, 0.15);
  if (f === "hp") LP.hpf.frequency.setTargetAtTime(1500, t, 0.15);
  if (f === "echo" || f === "echo4") { LP.delay.delayTime.setValueAtTime(f === "echo" ? bd / 2 : bd, t); LP.delaySend.gain.setTargetAtTime(0.65, t, 0.01); }
  if (f === "verb") LP.verbSend.gain.setTargetAtTime(0.9, t, 0.05);
  if (f === "crush") { LP.crushOn.gain.setTargetAtTime(1, t, 0.01); LP.dry.gain.setTargetAtTime(0, t, 0.01); }
  if (f === "gate8" || f === "gate16") {
    const per = bd / (f === "gate8" ? 2 : 4);
    LP.gate.gain.cancelScheduledValues(t);
    for (let k = 0; k < 256; k++) { LP.gate.gain.setValueAtTime(1, t + k * per); LP.gate.gain.setValueAtTime(0, t + k * per + per * 0.5); }
  }
  if (f === "stop") { LP.out.gain.setTargetAtTime(0, t, 0.35); LP.filter.frequency.setTargetAtTime(300, t, 0.3); }
  if (f === "killlo") LP.eqLo.gain.setTargetAtTime(-30, t, 0.02);
  if (f === "killhi") LP.eqHi.gain.setTargetAtTime(-30, t, 0.02);
  if (f === "rise") {
    const n = C.createBufferSource(), g = C.createGain(), bp = C.createBiquadFilter();
    const len = C.sampleRate * 8, b = C.createBuffer(1, len, C.sampleRate), d = b.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    n.buffer = b; bp.type = "bandpass"; bp.Q.value = 2;
    bp.frequency.setValueAtTime(300, t); bp.frequency.exponentialRampToValueAtTime(9000, t + 8);
    g.gain.setValueAtTime(0.001, t); g.gain.exponentialRampToValueAtTime(0.35, t + 8);
    n.connect(bp); bp.connect(g); g.connect(LP.comp); n.start(t);
    LP.riser = { n, g };
  }
}
function lpFxOff(f) {
  const C = LP.ctx, t = C.currentTime;
  if (f === "lp") LP.filter.frequency.setTargetAtTime(20000, t, 0.1);
  if (f === "hp") LP.hpf.frequency.setTargetAtTime(10, t, 0.1);
  if (f === "echo" || f === "echo4") LP.delaySend.gain.setTargetAtTime(0, t, 0.02);
  if (f === "verb") LP.verbSend.gain.setTargetAtTime(0.08, t, 0.3);
  if (f === "crush") { LP.crushOn.gain.setTargetAtTime(0, t, 0.01); LP.dry.gain.setTargetAtTime(1, t, 0.01); }
  if (f === "gate8" || f === "gate16") { LP.gate.gain.cancelScheduledValues(t); LP.gate.gain.setValueAtTime(1, t); }
  if (f === "stop") { LP.out.gain.setTargetAtTime(LP.master, t, 0.05); LP.filter.frequency.setTargetAtTime(20000, t, 0.05); }
  if (f === "killlo") LP.eqLo.gain.setTargetAtTime(0, t, 0.02);
  if (f === "killhi") LP.eqHi.gain.setTargetAtTime(0, t, 0.02);
  if (f === "rise" && LP.riser) { LP.riser.g.gain.setTargetAtTime(0, t, 0.05); try { LP.riser.n.stop(t + 0.3); } catch (e) {} LP.riser = null; }
}
function lpLight(r, c, color) {
  if (LP.lights === "off") return;
  LP.lfx.push({ r, c, color, t: performance.now(), seed: (Math.random() * 997) | 0 });
  if (LP.lfx.length > 24) LP.lfx.shift();
}
function lpLightMap(kind, fx, now) {
  const map = new Map(), life = 650;
  for (const e of fx) {
    const k = (now - e.t) / life;
    if (k < 0 || k >= 1) continue;
    const rad = k * 9, fade = 1 - k;
    for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) {
      if (r === e.r && c === e.c) continue;
      let a = 0;
      if (kind === "ripple") a = Math.max(0, 1 - Math.abs(Math.hypot(r - e.r, c - e.c) - rad) / 1.1) * fade;
      else if (kind === "cross") { const d = r === e.r ? Math.abs(c - e.c) : c === e.c ? Math.abs(r - e.r) : -1; a = d >= 0 && Math.abs(d - rad) < 1.2 ? fade : 0; }
      else if (kind === "spark") { const d = Math.hypot(r - e.r, c - e.c), h = (r * 31 + c * 17 + e.seed) % 9; a = d < 1 + k * 4 && h < 3 ? fade * (1 - h / 4) : 0; }
      else if (kind === "column") a = c === e.c ? Math.max(0, 1 - Math.abs(Math.abs(r - e.r) - rad) / 1.3) * fade : 0;
      if (a > 0.04) { const o = map.get(r * 8 + c); if (!o || o.a < a) map.set(r * 8 + c, { a, color: e.color }); }
    }
  }
  return map;
}
function lpLightFrame() {
  const now = performance.now();
  LP.lfx = LP.lfx.filter((e) => now - e.t < 650);
  if (!LP.lfx.length && !LP.lightOn) return;
  const map = LP.lfx.length ? lpLightMap(LP.lights, LP.lfx, now) : new Map();
  LP.lightMap = map;
  LP.lightOn = map.size > 0;
  if (LP.m && !LP.m.hidden) $$(".lp-pad", LP.m).forEach((el) => {
    const o = map.get(+el.dataset.r * 8 + +el.dataset.c);
    if (o) { el.style.setProperty("--fxa", o.a.toFixed(3)); el.style.setProperty("--fxc", o.color); }
    else if (el.style.getPropertyValue("--fxa")) el.style.removeProperty("--fxa");
  });
  if (LP.hw && LP.hw.outs.length && now - (LP.hwT || 0) > 45) { LP.hwT = now; lpHwPaint(); }
}
function lpFlash(r, c) {
  const el = LP.m && LP.m.querySelector(`.lp-pad[data-r="${r}"][data-c="${c}"]`);
  if (!el) return;
  el.classList.remove("hit");
  void el.offsetWidth;
  el.classList.add("hit");
}
function lpScene(r) {
  if (LP.mode === "session") {
    if (!LP.playing) lpStart();
    LP.col.forEach((c, i) => { if (LP.bank.cols[i][r]) { c.queue = r; c.stopQ = false; } else if (c.play >= 0) c.stopQ = true; });
    if (LP.quant === 0) LP.nextT = LP.ctx.currentTime;
    lpPaint();
  } else if (LP.mode === "seq") {
    const lane = 7 - r;
    LP.seq[lane] = LP.seq[lane].map(() => 0);
    lpSaveState(); lpPaint();
  } else if (LP.mode === "keys" || LP.mode === "drums") {
    const all = ["session", "drums", "keys", "seq", "mixer", "fx"];
    if (all[r]) lpMode(all[r]);
  } else if (LP.mode === "mixer") {
    const c = LP.col[r];
    if (c) { c.mute = !c.mute; lpApplyMix(); lpPaint(); }
  }
}
function lpMode(m) {
  for (const k of [...LP.held.keys()]) { const [r, c] = k.split(":").map(Number); lpPadUp(r, c); }
  LP.mode = m;
  LP.seqOn = LP.seqOn || m === "seq";
  lpSaveState();
  lpPaint(true);
}
function lpColorOf(r, c) {
  const m = LP.mode, beat = LP.playing ? lpNow() : 0;
  if (m === "session") {
    const cl = LP.bank.cols[c][r], col = LP.col[c];
    if (!cl) return { color: "#1a1d26", cls: "" };
    if (col.play === r) return { color: cl.color, cls: col.stopQ ? "blink" : "play" };
    if (col.queue === r) return { color: cl.color, cls: "blink" };
    return { color: cl.color, cls: "dim" + (cl.type === "audio" || cl.user ? " own" : "") };
  }
  if (m === "drums") {
    const { q, idx } = lpDrumNote(r, c), qc = ["#ff8a00", "#2fa8ff", "#7ed957", "#ff4fd8"][q];
    const held = LP.held.has(r + ":" + c);
    return { color: qc, cls: held ? "on" : idx === 0 || idx === 2 ? "mid" : "dim" };
  }
  if (m === "keys") {
    const n = lpNoteAt(r, c, LP), rel = ((n - LP.key) % 12 + 12) % 12, root = rel === 0, inScale = lpScale(LP.scale).includes(rel);
    const held = LP.held.has(r + ":" + c);
    return { color: root ? "#8b5cf6" : inScale ? "#2fa8ff" : "#3a3f4b", cls: held ? "on" : root ? "mid" : inScale ? "dim" : "dim off" };
  }
  if (m === "seq") {
    const lane = 7 - r, step = LP.seqPage * 8 + c, v = step < LP.seqLen ? LP.seq[lane][step] : -1;
    const ph = LP.playing && Math.floor(beat * 4) % LP.seqLen === step;
    if (v < 0) return { color: "#101218", cls: "off" };
    const pr = LP.seqP ? LP.seqP[lane][step] : 1;
    return { color: v ? LP_LANES[lane][2] : ph ? "#ffffff" : step % 4 === 0 ? "#2a2f3b" : "#1a1d26", cls: (v === 2 ? "on" : v ? "mid" : "dim") + (ph ? " head" : "") + (v && pr < 1 ? " prob" : "") };
  }
  if (m === "mixer") {
    const col = LP.col[c];
    if (r === 7) return { color: col.mute ? "#ff3b5c" : "#3a1a22", cls: col.mute ? "on" : "dim" };
    if (r === 6) return { color: col.solo ? "#2fa8ff" : "#16263a", cls: col.solo ? "on" : "dim" };
    const lvl = [1, 0.85, 0.7, 0.55, 0.4, 0.2][r];
    return { color: LP_COLS[c], cls: col.vol >= lvl - 1e-6 ? "mid" : "off" };
  }
  if (m === "fx") {
    if (c < 4) { const on = LP.xy && LP.xy.r === r && LP.xy.c === c; return { color: `hsl(${200 + c * 30},90%,${45 + (7 - r) * 3}%)`, cls: on ? "on" : "dim" }; }
    const f = LP_FX[(r % 6) * 2 + (c % 2)];
    if (r >= 6 || !f || c > 5) return { color: "#101218", cls: "off" };
    return { color: ["#ff8a00", "#ffd400", "#00d1b2", "#00d1b2", "#8b5cf6", "#ff4fd8", "#ff3b5c", "#ff3b5c", "#7ed957", "#2fa8ff", "#2fa8ff", "#ffffff"][(r % 6) * 2 + (c % 2)], cls: LP.heldFx.has(f[0]) ? "on" : "dim" };
  }
  return { color: "#1a1d26", cls: "" };
}
function lpPadLabel(r, c) {
  const m = LP.mode;
  if (m === "session") { const cl = LP.bank.cols[c][r]; if (!cl) return ""; if (cl.type === "audio" || typeof tr !== "function") return cl.name; const mm = /^(.*?)(\s\d+)?$/.exec(cl.name); return tr(mm[1]) + (mm[2] || ""); }
  if (m === "drums") { const { q, idx, note } = lpDrumNote(r, c), p = q === 3 ? LP_DRUM_SET[idx] : note; const pp = lpPackPad(LP.kits[q], q, idx); return (LP.userPads["drum:" + LP.kits[q] + ":" + p] ? "★ " : "") + (pp ? pp.name : LP_DRUM_NAMES[p] || ""); }
  if (m === "keys") { const n = lpNoteAt(r, c, LP); return ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][n % 12] + (Math.floor(n / 12) - 1); }
  if (m === "seq") { const step = LP.seqPage * 8 + c, pr = LP.seqP ? LP.seqP[7 - r][step] : 1; if (LP.seq[7 - r][step] && pr < 1) return Math.round(pr * 100) + "%"; return c === 0 ? LP_LANES[7 - r][0] : ""; }
  if (m === "mixer") return r === 7 ? "Вимк." : r === 6 ? "Соло" : r === 0 ? `${Math.round(LP.col[c].vol * 100)}%` : "";
  if (m === "fx") { if (c < 4) return r === 0 && c === 0 ? "XY фільтр" : ""; const f = LP_FX[(r % 6) * 2 + (c % 2)]; return r < 6 && c < 6 && f ? f[1] : ""; }
  return "";
}
function lpSideLabel(r) {
  if (LP.mode === "session") return "▶";
  if (LP.mode === "seq") return "✕";
  if (LP.mode === "mixer") return LP.col[r] && LP.col[r].mute ? "M" : "·";
  return ["▦", "◉", "♪", "▤", "☰", "✺", "", ""][r] || "";
}
function lpPaint(full) {
  if (!LP.m || LP.m.hidden) { lpHwPaint(); return; }
  const grid = $("#lp-grid", LP.m);
  if (full || !grid.children.length) {
    let h = `<div class="lp-top">${LP_MODES.map(([k, n, d]) => `<button class="lp-round ${LP.mode === k ? "act" : ""}" data-mode="${k}" data-hint="${escapeHtml(d)}"><i>${escapeHtml(n)}</i></button>`).join("")}<div class="lp-navs"><button class="lp-round nav" data-nav="up" data-hint="↑ Вгору: октава вище (Ноти), попередня сторінка (Секвенсор)">▲</button><button class="lp-round nav" data-nav="down" data-hint="↓ Вниз: октава нижче, наступна сторінка">▼</button></div><div class="lp-navs"><button class="lp-round nav" data-nav="left" data-hint="← Попередній жанр (Сесія), набір (Барабани), тональність (Ноти)">◀</button><button class="lp-round nav" data-nav="right" data-hint="→ Наступний жанр, набір чи тональність">▶</button></div></div><div class="lp-logo">ink</div>`;
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) h += `<button class="lp-pad" data-r="${r}" data-c="${c}"><span class="lp-lab"></span><span class="lp-key"></span></button>`;
      h += `<button class="lp-scene" data-scene="${r}" data-hint="F${r + 1}. Сесія: запустити весь рядок (сцену). Секвенсор: очистити звук. Мікшер: вимкнути стовпець. Барабани й Ноти: швидкий перехід у режим"><span></span><em>F${r + 1}</em></button>`;
    }
    grid.innerHTML = h;
  }
  $$(".lp-round[data-mode]", grid).forEach((b) => b.classList.toggle("act", b.dataset.mode === LP.mode));
  $$(".lp-pad", grid).forEach((el) => {
    const r = +el.dataset.r, c = +el.dataset.c, { color, cls } = lpColorOf(r, c);
    el.style.setProperty("--pc", color);
    el.className = "lp-pad " + cls + (LP.held.has(r + ":" + c) ? " held" : "");
    el.firstChild.textContent = lpPadLabel(r, c);
    const kr = LP.upper ? r : r - 4;
    el.lastChild.textContent = LP.showKeys && kr >= 0 && kr < 4 ? LP_KEYLAB[kr][c] : "";
  });
  $$(".lp-scene", grid).forEach((el) => { const r = +el.dataset.scene; el.firstChild.textContent = lpSideLabel(r); el.classList.toggle("act", LP.mode === "session" && LP.col.some((c) => c.queue === r)); });
  grid.style.setProperty("--beat", lpBeatDur() + "s");
  const st = $("#lp-state", LP.m);
  if (st) st.textContent = `${LP.playing ? "▶" : "■"} ${Math.round(LP.bpm)} BPM · ${["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][LP.key]} ${LP.scale === "major" ? "мажор" : "мінор"}${LP.mode === "keys" ? ` · октава ${LP.oct}` : ""}${LP.mode === "seq" ? ` · кроки ${LP.seqPage * 8 + 1}–${Math.min(LP.seqLen, LP.seqPage * 8 + 8)}` : ""} · ${LP.upper ? "клавіатура: верхні ряди" : "клавіатура: нижні ряди"}`;
  const rb = $("#lp-rec", LP.m);
  if (rb) rb.classList.toggle("on", !!LP.rec);
  lpHwPaint();
}
function lpLoop() {
  if (!LP.open) return;
  if (LP.playing && LP.m && !LP.m.hidden) {
    const b = Math.floor(lpNow() * 4);
    if (b !== LP.lastB) { LP.lastB = b; if (LP.mode === "seq" || LP.mode === "session") lpPaint(); }
    const beat = lpNow();
    LP.m.style.setProperty("--ph", String(beat % 1));
  }
  lpLightFrame();
  const cv = $("#lp-scope", LP.m);
  if (cv && LP.an) {
    const g = cv.getContext("2d"), w = cv.width, h = cv.height, d = new Uint8Array(LP.an.fftSize);
    LP.an.getByteTimeDomainData(d);
    g.clearRect(0, 0, w, h);
    g.strokeStyle = "#ffb547"; g.lineWidth = 2; g.beginPath();
    for (let i = 0; i < d.length; i += 4) { const x = (i / d.length) * w, y = (d[i] / 255) * h; i ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke();
  }
  LP.raf = requestAnimationFrame(lpLoop);
}
async function lpAttachAudio(slot, ab, name, oneshot, silent) {
  const buf = await LP.ctx.decodeAudioData(ab.slice ? ab.slice(0) : ab);
  if (slot.startsWith("drum:")) { LP.userPads[slot] = { buf, name, key: "lp:" + slot, oneshot: true, color: "#ff4fd8" }; }
  else {
    const [c, r] = slot.split(":").map(Number);
    const beats = buf.duration / lpBeatDur(), bars = Math.max(1, Math.round(beats / 4));
    const cl = { type: "audio", buf, name: name.replace(/\.[^.]+$/, "").slice(0, 18), bars, color: LP_COLS[c], oneshot: !!oneshot || beats < 2, key: "lp:" + slot };
    LP.userPads[slot] = cl;
    LP.bank.cols[c][r] = cl;
  }
  if (!silent) { await IB.put("lp:" + slot, ab); lpSaveState(); toast(`Звук «${name}» прив'язано до пада.`); }
  lpPaint();
}
function lpPadMenu(e, r, c) {
  e.preventDefault();
  if (LP.mode === "seq") {
    const step = LP.seqPage * 8 + c, lane = 7 - r;
    if (step >= LP.seqLen) return;
    if (!LP.seq[lane][step]) LP.seq[lane][step] = 1;
    const ps = [1, 0.75, 0.5, 0.25], cur = LP.seqP[lane][step];
    LP.seqP[lane][step] = ps[(ps.indexOf(cur) + 1) % ps.length];
    lpSaveState(); lpPaint();
    return toast(`Крок ${step + 1}: звучить з імовірністю ${Math.round(LP.seqP[lane][step] * 100)}%.`);
  }
  if (LP.mode !== "session" && LP.mode !== "drums") return;
  const dn = lpDrumNote(r, c);
  const slot = LP.mode === "session" ? `${c}:${r}` : "drum:" + LP.kits[dn.q] + ":" + (dn.q === 3 ? LP_DRUM_SET[dn.idx] : dn.note);
  const pick = (oneshot) => {
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = "audio/*";
    inp.onchange = async () => { const f = inp.files[0]; if (f) try { await lpAttachAudio(slot, await f.arrayBuffer(), f.name, oneshot); } catch (er) { toast("Не вдалося прочитати файл.", true); } };
    inp.click();
  };
  const items = [["Звук із бібліотеки InkBeat…", () => lpLibPick(slot)], ["Завантажити луп (повторюється в темп)…", () => pick(false)], ["Завантажити разовий звук…", () => pick(true)]];
  if (LP.mode === "session" && LP.rec && LP.rec.last) items.push(["Вставити останній запис виступу", () => lpAttachBuffer(slot, LP.rec.last, "Запис")]);
  if (LP.userPads[slot]) items.push(null, ["Повернути вбудований звук", () => { delete LP.userPads[slot]; IB.del("lp:" + slot); if (LP.pack) { lpSaveState(); lpLoadPack(LP.pack, true); return; } LP.bank = lpGenBank(LP.genre, LP.key, LP.scale); lpUserToBank(); lpSaveState(); lpPaint(); }]);
  const cur = LP.mode === "session" && LP.bank.cols[c][r];
  if (cur && cur.type === "pattern") items.push(["Зберегти луп як MIDI-файл", () => IB.save(new Blob([IB.midiFile([{ drums: !!cur.drums, notes: cur.notes.map((n) => n.slice(0, 4)) }], LP.bpm)], { type: "audio/midi" }), (cur.name || "Луп").replace(/[★\s]+/g, " ").trim() + ".mid")]);
  menu(e, items);
}
async function lpAttachBuffer(slot, buf, name) {
  const wav = DSP.encodeWav(buf);
  await lpAttachAudio(slot, wav.buffer ? wav.buffer : await new Blob([wav]).arrayBuffer(), name, false);
}
async function lpRecToggle() {
  if (LP.rec) {
    const R = LP.rec;
    LP.rec = null;
    R.node.port.postMessage({ on: false });
    R.node.disconnect();
    const n = R.chunks.reduce((a, c) => a + c.l.length, 0);
    if (n < LP.ctx.sampleRate * 0.5) { lpPaint(); return toast("Запис занадто короткий.", true); }
    const L = new Float32Array(n), Rr = new Float32Array(n);
    let o = 0;
    for (const c of R.chunks) { L.set(c.l, o); Rr.set(c.r, o); o += c.l.length; }
    const buf = IB.bufferFrom(LP.ctx, L, Rr, LP.ctx.sampleRate);
    LP.recLast = buf;
    const midi = LP.midiRec;
    LP.midiRec = null;
    lpPaint();
    lpAfterRec(buf, midi);
    return;
  }
  await IB.recorder(LP.ctx);
  const node = new AudioWorkletNode(LP.ctx, "ib-rec", { numberOfInputs: 1, numberOfOutputs: 0, channelCount: 2, channelCountMode: "explicit" });
  LP.out.connect(node);
  const R = { node, chunks: [] };
  node.port.onmessage = (e) => R.chunks.push(e.data);
  node.port.postMessage({ on: true });
  LP.rec = R;
  LP.midiRec = { b0: lpBeatNow(), tracks: {} };
  if (!LP.playing && LP.mode === "session") toast("Запис іде. Запускайте лупи й грайте — усе, що звучить, записується.");
  lpPaint();
}
function lpAfterRec(buf, midi, title) {
  const nm = title || "Лончпад";
  const tracks = Object.values((midi && midi.tracks) || {}).filter((t) => t.notes.length);
  const secs = buf.duration.toFixed(1);
  const m = document.createElement("div");
  m.className = "modal"; m.id = "lp-after";
  m.innerHTML = `<div class="modal-card sg-card"><div class="modal-head"><h3>${escapeHtml(nm)} · ${secs} с</h3><button class="x" data-close>&times;</button></div><div class="modal-body">
    <audio controls src="${URL.createObjectURL(new Blob([DSP.encodeWav(buf)], { type: "audio/wav" }))}"></audio>
    <p class="muted small">Записано звук${tracks.length ? ` і ${tracks.reduce((a, t) => a + t.notes.length, 0)} нот у ${tracks.length} партіях` : ""}. Що з ним зробити?</p>
    <div class="lp-after">
      <button class="btn primary" data-a="proj" ${S.pid && S.B ? "" : "disabled"} data-hint="Аудіодоріжкою у відкритий проєкт, від позиції курсора">У відкритий проєкт</button>
      <button class="btn ghost" data-a="midi" ${S.pid && S.B && tracks.length ? "" : "disabled"} data-hint="Кожна партія — окремою MIDI-доріжкою: ноти можна редагувати">Ноти в проєкт (MIDI)</button>
      <button class="btn ghost" data-a="new" data-hint="Створити новий проєкт і розкласти запис на доріжки">Новий проєкт</button>
      <button class="btn ghost" data-a="wav">Зберегти WAV</button>
      <button class="btn ghost" data-a="mid" ${tracks.length ? "" : "disabled"}>Зберегти MIDI</button>
    </div></div></div>`;
  document.body.appendChild(m);
  const close = () => m.remove();
  $$("[data-close]", m).forEach((b) => b.onclick = close);
  $$("[data-a]", m).forEach((b) => b.onclick = async () => {
    const a = b.dataset.a;
    b.disabled = true;
    try {
      if (a === "proj") { await IB.toProject(buf, nm, "other"); toast("Запис додано в проєкт."); close(); }
      if (a === "midi") {
        const p0 = S.playBeat || 0;
        const made = sgAddTracks(tracks.map((t) => ({ kind: t.drums ? "drums" : /бас/i.test(t.name) ? "bass" : /пад|акорд/i.test(t.name) ? "pad" : "synth", drums: t.drums, name: t.drums ? "Барабани" : t.name, program: t.drums ? 0 : /бас/i.test(t.name) ? 38 : /пад/i.test(t.name) ? 89 : 81, notes: t.notes.map((n) => [n[0] + p0, n[1], n[2], Math.round(n[3] * 127)]) })), "Лончпад");
        toast(`Додано ${made.length} MIDI-доріжок.`); close();
      }
      if (a === "new") { close(); await IB.newProject(buf, nm); }
      if (a === "wav") IB.save(new Blob([DSP.encodeWav(buf)], { type: "audio/wav" }), nm + ".wav");
      if (a === "mid") IB.save(new Blob([IB.midiFile(tracks.map((t) => ({ drums: t.drums, program: 0, notes: t.notes })), LP.bpm)], { type: "audio/midi" }), nm + ".mid");
    } catch (er) { toast(er.message, true); }
    b.disabled = false;
  });
}
const LP_MODELS = [
  [/LPX|Launchpad X/i, { name: "Launchpad X", hdr: [0, 32, 41, 2, 12], prog: [14, 1], live: [14, 0], rgb: 3, top: 91 }],
  [/LPMiniMK3|MiniMK3|Launchpad Mini MK3/i, { name: "Launchpad Mini MK3", hdr: [0, 32, 41, 2, 13], prog: [14, 1], live: [14, 0], rgb: 3, top: 91 }],
  [/LPProMK3|ProMK3|Launchpad Pro MK3/i, { name: "Launchpad Pro MK3", hdr: [0, 32, 41, 2, 14], prog: [14, 1], live: [14, 0], rgb: 3, top: 91 }],
  [/Launchpad MK2/i, { name: "Launchpad MK2", hdr: [0, 32, 41, 2, 24], prog: [34, 0], live: null, rgb: 11, top: 104 }],
  [/Launchpad Pro/i, { name: "Launchpad Pro", hdr: [0, 32, 41, 2, 16], prog: [44, 3], live: [44, 0], rgb: 11, top: 91 }],
  [/Launchpad|LPMini/i, { name: "Launchpad", legacy: true, top: 104 }],
  [/APC\s?MINI(?!.*mk2)/i, { name: "APC mini", apc: true }],
];
function lpModelOf(name) {
  if (/DAW|DIN|MIDIIN[23]|MIDIOUT[23]/i.test(name || "")) return null;
  const m = LP_MODELS.find(([re]) => re.test(name || ""));
  return m ? m[1] : null;
}
function lpSysex(o, M, body) { try { o.send([0xf0, ...M.hdr, ...body, 0xf7]); return true; } catch (e) { return false; } }
async function lpHwConnect() {
  if (LP.hw || !navigator.requestMIDIAccess) return;
  let acc = null, sysex = true;
  try { acc = await navigator.requestMIDIAccess({ sysex: true }); } catch (e) { sysex = false; try { acc = await navigator.requestMIDIAccess(); } catch (e2) { return; } }
  const bind = () => {
    const old = LP.hw;
    LP.hw = { acc, sysex, ins: [], outs: [], gen: [] };
    for (const i of acc.inputs.values()) {
      const M = lpModelOf(i.name);
      if (M) { i.onmidimessage = (e) => lpHwMsg(e, M); LP.hw.ins.push({ port: i, M }); }
      else if (!/DAW|MIDIIN[23]/i.test(i.name || "")) { i.onmidimessage = lpGenMsg; LP.hw.gen.push(i); }
    }
    for (const o of acc.outputs.values()) {
      const M = lpModelOf(o.name);
      if (!M) continue;
      LP.hw.outs.push({ port: o, M });
      if (M.prog && sysex && !(old && old.outs.some((x) => x.port.id === o.id))) { lpSysex(o, M, M.prog); setTimeout(() => { LP.lit.clear(); lpHwPaint(); }, 150); }
    }
    LP.lit.clear();
    lpHwStatus();
    lpHwPaint();
  };
  acc.onstatechange = bind;
  bind();
}
function lpHwStatus() {
  const s = LP.m && $("#lp-hw", LP.m);
  if (!s || !LP.hw) return;
  const names = [...new Set(LP.hw.outs.map((x) => x.M.name).concat(LP.hw.ins.map((x) => x.M.name)))];
  const gen = LP.hw.gen.map((i) => i.name).filter(Boolean);
  let t = names.length ? `Підключено: ${names.join(", ")}.` + (LP.hw.sysex ? " Програмний режим і точні кольори вмикаються самі." : " Дозвольте програмі керувати MIDI-пристроями (SysEx), щоб кольори були точними; інакше увімкніть на контролері режим Programmer вручну.") : "Фізичний Launchpad не знайдено — грайте мишею, пальцями чи клавіатурою.";
  if (gen.length) t += ` Інші MIDI-пристрої (${gen.join(", ")}) теж грають: ноти — у режимі «Ноти», пади від C2 — у решті режимів.`;
  s.textContent = t;
}
function lpGenMsg(e) {
  const [st, d1, d2] = e.data, type = st & 0xf0;
  if (type !== 0x90 && type !== 0x80) return;
  const on = type === 0x90 && d2 > 0;
  if (LP.mode === "keys") {
    LP.genHeld = LP.genHeld || new Map();
    if (on) {
      const inst = lpInstCached(LP.preset), v = d2 / 127;
      const g = lpVoice(d1, v, LP.ctx.currentTime + 0.003, inst);
      LP.genHeld.set(d1, { g, e: lpHist(false, d1, v, LP.preset, null) });
      lpLog(LP.preset, lpBeatNow(), 0.5, d1, v, false);
    } else { const h = LP.genHeld.get(d1); if (h) { lpRelease([h.g]); h.e.d = Math.max(0.1, (LP.ctx.currentTime - h.e.t) / lpBeatDur()); LP.genHeld.delete(d1); } }
    return;
  }
  const i = d1 - 36;
  if (i < 0 || i > 63) return;
  const r = 7 - Math.floor(i / 8), c = i % 8;
  if (on) lpPadDown(r, c, d2 / 127, "midi"); else lpPadUp(r, c);
}
function lpHwMsg(e, M) {
  const [st, d1, d2] = e.data, type = st & 0xf0;
  if (type !== 0x90 && type !== 0x80 && type !== 0xb0) return;
  const on = type !== 0x80 && d2 > 0;
  let r = -1, c = -1, scene = -1, top = -1;
  if (M.apc) {
    if (type === 0xb0) return;
    if (d1 <= 63) { r = 7 - Math.floor(d1 / 8); c = d1 % 8; }
    else if (d1 >= 82 && d1 <= 89) scene = d1 - 82;
    else if (d1 >= 64 && d1 <= 71) top = d1 - 64;
  } else if (M.legacy) {
    if (type === 0xb0) { if (d1 >= 104 && d1 <= 111) top = d1 - 104; }
    else { const row = d1 >> 4, col = d1 & 15; if (row < 8 && col < 8) { r = row; c = col; } else if (row < 8 && col === 8) scene = row; }
  } else {
    if (type === 0xb0 && d1 >= M.top && d1 < M.top + 8) top = d1 - M.top;
    else if (d1 % 10 === 9 && d1 >= 19 && d1 <= 89) scene = 8 - Math.floor(d1 / 10);
    else if (type !== 0xb0) { const row = Math.floor(d1 / 10), col = (d1 % 10) - 1; if (row >= 1 && row <= 8 && col >= 0 && col <= 7) { r = 8 - row; c = col; } }
  }
  if (r >= 0) { if (on) lpPadDown(r, c, M.legacy || M.apc || M.rgb === 11 ? null : d2 / 127, "hw"); else lpPadUp(r, c); return; }
  if (!on) return;
  if (scene >= 0) lpScene(scene);
  if (top >= 0) {
    if (top < 4) lpNav(["up", "down", "left", "right"][top]);
    else if (top === 7) lpCapture();
    else lpMode(["session", "keys", "drums"][top - 4]);
  }
}
const LP_PAL = [["#ff3b5c", 5], ["#ff8a00", 9], ["#ffd400", 13], ["#7ed957", 21], ["#00d1b2", 33], ["#2fa8ff", 41], ["#8b5cf6", 49], ["#ff4fd8", 53], ["#ffffff", 3], ["#3a3f4b", 1]];
function lpRgb(hex) {
  if (/^#[0-9a-f]{6}$/i.test(hex)) return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const m = /hsl\((\d+),(\d+)%,(\d+)%\)/.exec(hex || "");
  if (!m) return [255, 255, 255];
  const h = +m[1] / 360, sat = +m[2] / 100, l = +m[3] / 100, q = l < 0.5 ? l * (1 + sat) : l + sat - l * sat, p2 = 2 * l - q;
  const f = (t) => { t = (t + 1) % 1; return t < 1 / 6 ? p2 + (q - p2) * 6 * t : t < 0.5 ? q : t < 2 / 3 ? p2 + (q - p2) * (2 / 3 - t) * 6 : p2; };
  return [f(h + 1 / 3), f(h), f(h - 1 / 3)].map((x) => Math.round(x * 255));
}
function lpPalIdx(hex) {
  const a = lpRgb(hex);
  let best = 0, bd = 1e9;
  LP_PAL.forEach(([c, v]) => { const b = lpRgb(c), d = (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2; if (d < bd) { bd = d; best = v; } });
  return best;
}
function lpCellLed(r, c) {
  const { color, cls } = lpColorOf(r, c);
  const off = /off/.test(cls) || color === "#1a1d26" || color === "#101218";
  let rgb = off ? [0, 0, 0] : lpRgb(color);
  const k = off ? 0 : /\bon\b|held|play/.test(cls) ? 1 : /mid|head/.test(cls) ? 0.55 : 0.2;
  rgb = rgb.map((x) => x * k);
  const fx = LP.lightMap && LP.lightMap.get(r * 8 + c);
  if (fx && fx.a > 0.15) { const f = lpRgb(fx.color); rgb = rgb.map((x, i) => Math.max(x, f[i] * fx.a)); }
  return { rgb, blink: /blink/.test(cls), pulse: /play/.test(cls), off: rgb.every((x) => x < 6), color };
}
function lpLegacyVel(rgb) {
  const [r, g] = rgb, mx = Math.max(r, g);
  if (mx < 20) return 12;
  const R = Math.min(3, Math.round((r / 255) * 3)), G = Math.min(3, Math.round((g / 255) * 3));
  return (G << 4) | R | 12;
}
function lpApcVel(rgb, blink) {
  const [r, g] = rgb;
  if (Math.max(r, g, rgb[2]) < 20) return 0;
  const v = r > 150 && g > 120 ? 5 : r > g ? 3 : 1;
  return blink ? v + 1 : v;
}
function lpHwPaint() {
  if (!LP.hw || !LP.hw.outs.length) return;
  for (const { port: o, M } of LP.hw.outs) {
    const rgbList = [];
    for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) {
      const L = lpCellLed(r, c);
      if (M.apc || M.legacy) {
        const note = M.apc ? (7 - r) * 8 + c : r * 16 + c, v = M.apc ? lpApcVel(L.rgb, L.blink) : lpLegacyVel(L.rgb);
        const key = o.id + ":" + note + ":" + v;
        if (LP.lit.get(o.id + ":" + note) === key) continue;
        LP.lit.set(o.id + ":" + note, key);
        try { o.send([0x90, note, v]); } catch (e) {}
        continue;
      }
      const note = 10 * (8 - r) + c + 1;
      const anim = (L.blink || L.pulse) && !L.off;
      const val = anim ? "a" + (L.blink ? 1 : 2) + lpPalIdx(L.color) : L.rgb.map((x) => Math.round(x / (M.rgb === 11 ? 4.05 : 2.01))).join(",");
      const key = o.id + ":" + note + ":" + val;
      if (LP.lit.get(o.id + ":" + note) === key) continue;
      LP.lit.set(o.id + ":" + note, key);
      if (anim || !LP.hw.sysex) {
        const v = L.off ? 0 : lpPalIdx(L.color);
        try {
          if (L.blink && !L.off) { o.send([0x90, note, 0]); o.send([0x91, note, v]); }
          else if (L.pulse && !L.off) o.send([0x92, note, v]);
          else o.send([0x90, note, v]);
        } catch (e) {}
      } else {
        const q = L.rgb.map((x) => Math.round(x / (M.rgb === 11 ? 4.05 : 2.01)));
        rgbList.push(M.rgb === 3 ? [3, note, ...q] : [note, ...q]);
      }
    }
    if (rgbList.length) for (let i = 0; i < rgbList.length; i += 40) lpSysex(o, M, [M.rgb, ...rgbList.slice(i, i + 40).flat()]);
    if (M.apc) continue;
    const tops = [0, 1, 2, 3].map(() => 3).concat([LP.mode === "session" ? 9 : 1, LP.mode === "keys" ? 9 : 1, LP.mode === "drums" ? 9 : 1, 5]);
    tops.forEach((v, i) => {
      const cc = (M.top || 104) + i, key = o.id + ":t" + cc + ":" + v;
      if (LP.lit.get(o.id + ":t" + cc) === key) return;
      LP.lit.set(o.id + ":t" + cc, key);
      try { o.send([0xb0, cc, M.legacy ? [0x1d, 0x1d, 0x1d, 0x1d, LP.mode === "session" ? 0x3c : 0x1d, LP.mode === "keys" ? 0x3c : 0x1d, LP.mode === "drums" ? 0x3c : 0x1d, 0x0f][i] : v]); } catch (e) {}
    });
  }
}
function lpHwEnter() {
  if (!LP.hw || !LP.hw.sysex) return;
  for (const { port: o, M } of LP.hw.outs) if (M.prog) lpSysex(o, M, M.prog);
  LP.lit.clear();
  setTimeout(lpHwPaint, 150);
}
function lpHwRelease() {
  if (!LP.hw) return;
  for (const { port: o, M } of LP.hw.outs) {
    if (M.apc || M.legacy) { for (let n = 0; n < 128; n++) { try { o.send([0x90, n, 0]); } catch (e) {} } continue; }
    for (let n = 11; n <= 99; n++) { try { o.send([0x90, n, 0]); o.send([0xb0, n, 0]); } catch (e) {} }
    if (M.live && LP.hw.sysex) lpSysex(o, M, M.live);
  }
  LP.lit.clear();
}
function lpNav(d) {
  if (LP.mode === "keys") { LP.oct = Math.max(0, Math.min(7, LP.oct + (d === "up" ? 1 : d === "down" ? -1 : 0))); if (d === "left") LP.key = (LP.key + 11) % 12; if (d === "right") LP.key = (LP.key + 1) % 12; }
  else if (LP.mode === "seq") { const pages = Math.ceil(LP.seqLen / 8); LP.seqPage = (LP.seqPage + (d === "down" || d === "right" ? 1 : pages - 1)) % pages; }
  else if (LP.mode === "drums") { if (d === "right" || d === "left") { const ks = DRUM_KITS.map((k) => k[0]).filter((k) => k !== "song"); const i = ks.indexOf(LP.kits[0]); LP.kits[0] = ks[(i + (d === "right" ? 1 : ks.length - 1)) % ks.length]; toast(`Набір: ${(DRUM_KITS.find((k) => k[0] === LP.kits[0]) || [0, LP.kits[0]])[1]}`); } }
  else if (LP.mode === "session") { const g = Object.keys(LP_GENRES); if (d === "right" || d === "left") { const i = g.indexOf(LP.genre); lpSetGenre(g[(i + (d === "right" ? 1 : g.length - 1)) % g.length]); lpRenderSide(); toast(`Жанр: ${LP_GENRES[LP.genre].name}`); } }
  lpSaveState();
  lpPaint();
}
function lpKey(e, down) {
  if (!LP.open || !LP.m || LP.m.hidden || typingIn(e.target)) return;
  if (document.querySelector(".modal:not([hidden]):not(#lp-modal) .modal-card")) return;
  const code = e.code;
  if (code === "ShiftLeft" || code === "ShiftRight") { if (LP.upper !== down) { LP.upper = down; lpPaint(); } return; }
  if (!down && LP.heldKeys && LP.heldKeys.has(code)) { const p = LP.heldKeys.get(code); LP.heldKeys.delete(code); lpPadUp(p[0], p[1]); return; }
  if (!down) return;
  if (e.repeat) { e.preventDefault(); return; }
  const pad = lpKeyPad(code, e.shiftKey || LP.upperLock);
  if (pad && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    (LP.heldKeys || (LP.heldKeys = new Map())).set(code, pad);
    lpPadDown(pad[0], pad[1], null, "kb");
    return;
  }
  const fn = /^F([1-8])$/.exec(e.key);
  if (fn) { e.preventDefault(); lpScene(+fn[1] - 1); return; }
  if (code === "Space") { e.preventDefault(); e.stopImmediatePropagation(); LP.playing ? lpStop() : lpStart(); return; }
  if (code === "Tab") { e.preventDefault(); const ks = LP_MODES.map((x) => x[0]); lpMode(ks[(ks.indexOf(LP.mode) + (e.shiftKey ? ks.length - 1 : 1)) % ks.length]); return; }
  if (code === "Backquote") { e.preventDefault(); LP.upperLock = !LP.upperLock; LP.upper = LP.upperLock; lpPaint(); return; }
  if (code === "Backspace") { e.preventDefault(); lpStopAll(false); return; }
  if (code === "Enter") { e.preventDefault(); lpRecToggle(); return; }
  if (code === "KeyP") { e.preventDefault(); lpCapture(); return; }
  if (code === "Escape") { e.preventDefault(); lpClose(); return; }
  const nav = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right" }[code];
  if (nav) { e.preventDefault(); lpNav(nav); return; }
  if (code === "Minus" || code === "Equal") { e.preventDefault(); LP.bpm = Math.max(50, Math.min(200, LP.bpm + (code === "Equal" ? 1 : -1))); lpRateUpdate(); lpRenderSide(); lpPaint(); }
}
document.addEventListener("keydown", (e) => lpKey(e, true), true);
document.addEventListener("keyup", (e) => lpKey(e, false), true);
window.addEventListener("blur", () => { if (LP.heldKeys) { for (const [, p] of LP.heldKeys) lpPadUp(p[0], p[1]); LP.heldKeys.clear(); } LP.upper = false; });
function lpRenderSide() {
  const box = $("#lp-side", LP.m);
  if (!box) return;
  const keys = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
  const kitOpt = (v) => DRUM_KITS.filter((k) => k[0] !== "song").map(([k, n]) => `<option value="${k}" ${v === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("");
  const presets = (LP.pack ? `<optgroup label="${escapeHtml(tr("Звуки набору"))}">${LP_PKS.map(([k, n]) => `<option value="${k}" ${LP.preset === k ? "selected" : ""}>${escapeHtml(tr(n))}</option>`).join("")}</optgroup>` : "")
    + Object.entries(Plugins.SYNTH_PRESETS).map(([g, o]) => `<optgroup label="${escapeHtml(g)}">${Object.keys(o).map((n) => `<option ${LP.preset === n ? "selected" : ""}>${escapeHtml(n)}</option>`).join("")}</optgroup>`).join("");
  const built = typeof libBuilt === "function" ? libBuilt() : [];
  const bld = typeof SLIB !== "undefined" ? (SLIB.genres || []).find((g) => g.building) : null;
  box.innerHTML = `
    <div class="lp-sec lp-lib"><b>Бібліотека звуків</b>
      ${built.length ? `<div class="lp-row"><label data-hint="Жанровий набір InkBeat: справжні семпли, лупи й готові біти">Набір <select id="lp-pack"><option value="">— ${escapeHtml(tr("вбудовані лупи лончпада"))} —</option>${built.map((g) => `<option value="${g.id}" ${LP.pack === g.id ? "selected" : ""}>${escapeHtml(tr(g.name))} · ${g.bpm} BPM</option>`).join("")}</select></label></div>
      <p class="muted small">${tr("Набір займає всі пади: лупи у «Сесії», удари в «Барабанах», 808 і вокал у «Нотах». Правий клік по паду — будь-який інший звук чи луп із бібліотеки.")}</p>`
      : `<p class="muted small">${bld ? `${tr("Набори звуків створюються у фоні")}: ${escapeHtml(tr(bld.name))} ${Math.round((bld.progress || 0) * 100)}%.` : tr("Набори звуків ще не створені: вони з'являться самі у фоні за кілька хвилин після запуску програми.")}</p>`}
    </div>
    <div class="lp-sec"><b>Транспорт</b>
      <div class="lp-row"><button class="btn ${LP.playing ? "primary" : "ghost"} sm" id="lp-play" data-hint="Пробіл">${LP.playing ? "■ Стоп" : "▶ Старт"}</button><button class="btn ghost sm lp-recb" id="lp-rec" data-hint="Enter: записати все, що звучить, — звук і ноти">● Запис</button><button class="btn ghost sm" id="lp-stopall" data-hint="Backspace: зупинити всі лупи в кінці такту">Зупинити лупи</button></div>
      <div class="lp-row"><label>Темп <input type="number" id="lp-bpm" min="50" max="200" value="${Math.round(LP.bpm)}" data-hint="Клавіші − і = змінюють темп на 1"></label><label data-hint="Коли саме стартує запущений луп: з наступного такту, долі або одразу">Старт <select id="lp-q"><option value="4" ${LP.quant === 4 ? "selected" : ""}>З такту</option><option value="1" ${LP.quant === 1 ? "selected" : ""}>З долі</option><option value="0" ${LP.quant === 0 ? "selected" : ""}>Одразу</option></select></label></div>
      <label data-hint="Зсув кожної парної шістнадцятої — живіший, «розкачаний» ритм">Свінг <input type="range" id="lp-swing" min="0" max="0.4" step="0.02" value="${LP.swing}"></label>
      <label>Гучність <input type="range" id="lp-master" min="0" max="1" step="0.01" value="${LP.master}"></label>
      <canvas id="lp-scope" width="260" height="46"></canvas>
    </div>
    <div class="lp-sec"><b>Звучання</b>
      <div class="lp-row"><label data-hint="Готовий набір лупів у сесії. Стрілки ← → теж перемикають жанр">Жанр <select id="lp-genre">${Object.entries(LP_GENRES).map(([k, g]) => `<option value="${k}" ${LP.genre === k ? "selected" : ""}>${escapeHtml(g.name)}</option>`).join("")}</select></label></div>
      <div class="lp-row"><label>Тональність <select id="lp-key">${keys.map((k, i) => `<option value="${i}" ${LP.key === i ? "selected" : ""}>${k}</option>`).join("")}</select></label><label>Лад <select id="lp-scale">${LP_SCALES.map(([k, n]) => `<option value="${k}" ${LP.scale === k ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
      <label data-hint="Інструмент для режиму «Ноти»">Синтезатор <select id="lp-preset">${presets}</select></label>
      <div class="lp-row"><label data-hint="«Лад» — лише ноти тональності, кожен ряд вище на кварту, як на справжньому Launchpad. «Хроматично» — усі ноти">Розкладка <select id="lp-layout"><option value="scale" ${LP.layout === "scale" ? "selected" : ""}>Лад</option><option value="chromatic" ${LP.layout === "chromatic" ? "selected" : ""}>Хроматично</option></select></label><label class="chk" data-hint="Кожен пад грає тризвук від своєї ноти"><input type="checkbox" id="lp-chord" ${LP.chord ? "checked" : ""}> Акорди</label></div>
      <div class="lp-row"><label data-hint="На скільки ступенів вищий кожен наступний ряд у режимі «Ноти». Кварта — як на Launchpad і гітарі">Ряди <select id="lp-rows">${[[3, "Через кварту"], [4, "Через квінту"], [2, "Через терцію"], [8, "Підряд"]].map(([v, n]) => `<option value="${v}" ${LP.rowStep === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      <label data-hint="Утримуйте кілька падів у «Нотах» — вони граються по черзі в темп">Арпеджіатор <select id="lp-arp">${[["off", "Вимк."], ["up", "Вгору"], ["down", "Вниз"], ["updown", "Вгору-вниз"], ["played", "Як натиснуто"], ["oct", "Дві октави"], ["random", "Випадково"]].map(([v, n]) => `<option value="${v}" ${LP.arp === v ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
      <div class="lp-row"><label>Крок арпеджіо <select id="lp-arpr">${[[0.5, "1/8"], [0.25, "1/16"], [1 / 3, "1/8 тріоль"], [0.125, "1/32"], [1, "1/4"]].map(([v, n]) => `<option value="${v}" ${Math.abs(LP.arpRate - v) < 1e-6 ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
      <div class="lp-row"><label>Набір 1 <select data-kit="0">${kitOpt(LP.kits[0])}</select></label><label>Набір 2 <select data-kit="1">${kitOpt(LP.kits[1])}</select></label></div>
      <div class="lp-row"><label>Набір 3 <select data-kit="2">${kitOpt(LP.kits[2])}</select></label><label data-hint="Верхня права чверть: тарілки, томи, райд і перкусія з цього набору">Набір 4 <select data-kit="3">${kitOpt(LP.kits[3])}</select></label></div>
    </div>
    <div class="lp-sec"><b>Гра</b>
      <div class="lp-row"><label data-hint="Утримуйте пад — звук повторюється в такт обраною долею">Повтор нот <select id="lp-rep"><option value="0">Вимк.</option><option value="0.5" ${LP.repeat === 0.5 ? "selected" : ""}>1/8</option><option value="0.25" ${LP.repeat === 0.25 ? "selected" : ""}>1/16</option><option value="0.125" ${LP.repeat === 0.125 ? "selected" : ""}>1/32</option><option value="0.3333333" ${Math.abs(LP.repeat - 1 / 3) < 1e-3 ? "selected" : ""}>1/8 тріоль</option></select></label>
      <label data-hint="Як сильно звучить удар з клавіатури чи мишки">Сила <select id="lp-velm"><option value="human" ${LP.velMode === "human" ? "selected" : ""}>Жива</option><option value="fixed" ${LP.velMode === "fixed" ? "selected" : ""}>Однакова</option><option value="pos" ${LP.velMode === "pos" ? "selected" : ""}>Від місця натиску</option></select></label></div>
      <div class="lp-row"><label>Кроків <select id="lp-len">${[8, 16, 24, 32].map((n) => `<option ${LP.seqLen === n ? "selected" : ""}>${n}</option>`).join("")}</select></label><label class="chk" data-hint="Секвенсор грає навіть в інших режимах"><input type="checkbox" id="lp-seqon" ${LP.seqOn ? "checked" : ""}> Секвенсор завжди</label></div>
      <div class="lp-row"><label data-hint="Перемикач — натиснули: грає, ще раз: стоп. Перезапуск — повторне натискання починає луп спочатку. Утримання — грає, поки тримаєте пад">Запуск лупів <select id="lp-launch"><option value="toggle" ${LP.launch === "toggle" ? "selected" : ""}>Перемикач</option><option value="trigger" ${LP.launch === "trigger" ? "selected" : ""}>Перезапуск</option><option value="gate" ${LP.launch === "gate" ? "selected" : ""}>Утримання</option></select></label>
      <label data-hint="Анімація світла навколо натиснутого пада — на екрані й на справжньому Launchpad">Світло <select id="lp-lights">${[["ripple", "Хвиля"], ["cross", "Хрест"], ["column", "Стовпець"], ["spark", "Іскри"], ["off", "Вимк."]].map(([v, n]) => `<option value="${v}" ${LP.lights === v ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
      <label class="chk"><input type="checkbox" id="lp-keys" ${LP.showKeys ? "checked" : ""}> Показувати клавіші на падах</label>
      <div class="lp-row"><label data-hint="Куди ще надсилати ноти, які ви граєте: зовнішній синтезатор або інша музична програма через віртуальний MIDI-кабель">MIDI-вихід <select id="lp-mout"><option value="">Немає</option></select></label></div>
    </div>
    <div class="lp-sec"><b>Захоплення</b>
      <p class="muted small">Програма весь час запам'ятовує, що ви граєте в «Барабанах» і «Нотах». Сподобалось — натисніть «Захопити»: останній фрагмент стане лупом у «Сесії» й одразу заграє в такт. Записувати заздалегідь не треба.</p>
      <div class="lp-row"><button class="btn primary sm" id="lp-cap" data-hint="P або кнопка Capture MIDI на Launchpad X">⟲ Захопити (P)</button>
      <label data-hint="Скільки тактів узяти. «Авто» — усе від останньої паузи, округлено до 1, 2, 4 чи 8 тактів">Тактів <select id="lp-capb">${[[0, "Авто"], [1, "1"], [2, "2"], [4, "4"], [8, "8"]].map(([v, n]) => `<option value="${v}" ${LP.capBars === v ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      <label class="chk" data-hint="Вирівняти захоплені ноти по сітці 1/16"><input type="checkbox" id="lp-capq" ${LP.capQ ? "checked" : ""}> По сітці</label></div>
    </div>
    <div class="lp-sec lp-help"><b>Клавіатура</b>
      <p>Нижні 4 ряди падів — це ряди клавіш <kbd>1</kbd>…<kbd>8</kbd>, <kbd>Q</kbd>…<kbd>I</kbd>, <kbd>A</kbd>…<kbd>K</kbd>, <kbd>Z</kbd>…<kbd>,</kbd>. Затисніть <kbd>Shift</kbd> — ці ж клавіші грають верхні 4 ряди; <kbd>\`</kbd> закріплює верхню половину.</p>
      <p><kbd>F1</kbd>…<kbd>F8</kbd> — кнопки праворуч (сцени), <kbd>Tab</kbd> — режим, стрілки — октава, сторінка, жанр чи набір, <kbd>Пробіл</kbd> — старт/стоп, <kbd>Enter</kbd> — запис, <kbd>P</kbd> — захопити зігране, <kbd>Backspace</kbd> — зупинити лупи, <kbd>−</kbd>/<kbd>=</kbd> — темп. У «Секвенсорі» правий клік по кроку задає ймовірність.</p>
      <p>Правий клік по будь-якому паду в «Сесії» чи «Барабанах» — свій звук із файлу (позначається ★). Файл можна й просто перетягнути на пад. Фізичний Launchpad підхоплюється сам у програмному режимі (Programmer mode).</p>
      <p class="muted small" id="lp-hw"></p>
    </div>`;
  const on = (id, ev, fn) => { const el = $(id, box); if (el) el[ev] = fn; };
  on("#lp-play", "onclick", () => { LP.playing ? lpStop() : lpStart(); lpRenderSide(); });
  on("#lp-rec", "onclick", () => lpRecToggle());
  on("#lp-stopall", "onclick", () => lpStopAll(false));
  on("#lp-bpm", "onchange", (e) => { LP.bpm = Math.max(50, Math.min(200, +e.target.value || 120)); lpRateUpdate(); lpSaveState(); lpPaint(); });
  on("#lp-q", "onchange", (e) => { LP.quant = +e.target.value; lpSaveState(); });
  on("#lp-swing", "oninput", (e) => { LP.swing = +e.target.value; lpSaveState(); });
  on("#lp-master", "oninput", (e) => { LP.master = +e.target.value; lpApplyMix(); lpSaveState(); });
  on("#lp-genre", "onchange", (e) => { lpSetGenre(e.target.value); lpSaveState(); lpRenderSide(); lpPaint(true); });
  on("#lp-pack", "onchange", (e) => { if (e.target.value) lpLoadPack(e.target.value); else { lpSetGenre(LP.genre); lpSaveState(); lpRenderSide(); lpPaint(true); } });
  on("#lp-key", "onchange", (e) => { LP.key = +e.target.value; lpSetGenre(LP.genre, true); lpSaveState(); lpPaint(true); });
  on("#lp-scale", "onchange", (e) => { LP.scale = e.target.value; lpSetGenre(LP.genre, true); lpSaveState(); lpPaint(true); });
  on("#lp-preset", "onchange", (e) => { LP.preset = e.target.value; lpSaveState(); });
  on("#lp-layout", "onchange", (e) => { LP.layout = e.target.value; lpSaveState(); lpPaint(); });
  on("#lp-chord", "onchange", (e) => { LP.chord = e.target.checked; lpSaveState(); });
  on("#lp-rep", "onchange", (e) => { LP.repeat = +e.target.value; });
  on("#lp-velm", "onchange", (e) => { LP.velMode = e.target.value; lpSaveState(); });
  on("#lp-len", "onchange", (e) => { LP.seqLen = +e.target.value; LP.seqPage = 0; lpSaveState(); lpPaint(); });
  on("#lp-seqon", "onchange", (e) => { LP.seqOn = e.target.checked; });
  on("#lp-keys", "onchange", (e) => { LP.showKeys = e.target.checked; lpSaveState(); lpPaint(); });
  on("#lp-rows", "onchange", (e) => { LP.rowStep = +e.target.value; lpSaveState(); lpPaint(); });
  on("#lp-arp", "onchange", (e) => { LP.arp = e.target.value; LP.arpNotes = []; lpSaveState(); });
  on("#lp-arpr", "onchange", (e) => { LP.arpRate = +e.target.value; lpSaveState(); });
  on("#lp-launch", "onchange", (e) => { LP.launch = e.target.value; lpSaveState(); });
  on("#lp-lights", "onchange", (e) => { LP.lights = e.target.value; lpSaveState(); });
  on("#lp-cap", "onclick", () => lpCapture());
  on("#lp-capb", "onchange", (e) => { LP.capBars = +e.target.value; lpSaveState(); });
  on("#lp-capq", "onchange", (e) => { LP.capQ = e.target.checked; lpSaveState(); });
  $$("[data-kit]", box).forEach((s) => s.onchange = () => { LP.kits[+s.dataset.kit] = s.value; lpSaveState(); });
  lpHwStatus();
  const mo = $("#lp-mout", box);
  if (mo && LP.hw) {
    for (const o of LP.hw.acc.outputs.values()) { if (lpModelOf(o.name)) continue; const op = document.createElement("option"); op.value = o.id; op.textContent = o.name; op.selected = o.id === LP.midiOut; mo.appendChild(op); }
  }
  if (mo) mo.onchange = () => { LP.midiOut = mo.value; lpSaveState(); if (!LP.hw) lpHwConnect(); };
}
function lpClose() {
  if (!LP.m) return;
  LP.m.hidden = true;
  LP.open = false;
  cancelAnimationFrame(LP.raf);
  if (LP.heldKeys) LP.heldKeys.clear();
  if (LP.rec) lpRecToggle();
  lpStop();
  lpHwRelease();
  if (LP.arpNotes.length) LP.arpNotes = [];
}
function openLaunchpad() {
  lpInit();
  LP.open = true;
  let m = document.getElementById("lp-modal");
  if (!m) {
    m = document.createElement("div");
    m.className = "modal lp-modal";
    m.id = "lp-modal";
    m.innerHTML = `<div class="modal-card lp-card"><div class="modal-head"><h3>Лончпад</h3><span class="muted small" id="lp-state"></span><button class="x" data-close>&times;</button></div>
      <div class="modal-body lp-body"><div class="lp-dev"><div class="lp-grid" id="lp-grid"></div></div><div class="lp-side" id="lp-side"></div></div></div>`;
    document.body.appendChild(m);
    $("[data-close]", m).onclick = lpClose;
    const grid = $("#lp-grid", m);
    const at = (e) => { const el = e.target.closest(".lp-pad"); return el ? [+el.dataset.r, +el.dataset.c, el] : null; };
    const ptr = new Map();
    grid.addEventListener("pointerdown", (e) => {
      const p = at(e);
      if (p) {
        if (e.button === 2) return;
        e.preventDefault();
        const rc = p[2].getBoundingClientRect(), vp = 1 - (e.clientY - rc.top) / rc.height;
        ptr.set(e.pointerId, p);
        grid.setPointerCapture(e.pointerId);
        lpPadDown(p[0], p[1], 0.35 + vp * 0.65, "ptr");
        return;
      }
      const sc = e.target.closest(".lp-scene");
      if (sc) { lpScene(+sc.dataset.scene); return; }
      const md = e.target.closest("[data-mode]");
      if (md) { lpMode(md.dataset.mode); return; }
      const nv = e.target.closest("[data-nav]");
      if (nv) lpNav(nv.dataset.nav);
    });
    const up = (e) => { const p = ptr.get(e.pointerId); if (p) { ptr.delete(e.pointerId); lpPadUp(p[0], p[1]); } };
    grid.addEventListener("pointerup", up);
    grid.addEventListener("pointercancel", up);
    grid.addEventListener("contextmenu", (e) => { const p = at(e); if (p) lpPadMenu(e, p[0], p[1]); else e.preventDefault(); });
    grid.addEventListener("dragover", (e) => { if (e.target.closest(".lp-pad")) e.preventDefault(); });
    grid.addEventListener("drop", async (e) => {
      const p = at(e);
      const f = e.dataTransfer.files && e.dataTransfer.files[0];
      if (!p || !f) return;
      e.preventDefault();
      if (LP.mode !== "session") lpMode("session");
      try { await lpAttachAudio(`${p[1]}:${p[0]}`, await f.arrayBuffer(), f.name, false); } catch (er) { toast("Не вдалося прочитати файл.", true); }
    });
  }
  LP.m = m;
  m.hidden = false;
  lpRenderSide();
  lpPaint(true);
  if (LP.hw) lpHwEnter(); else lpHwConnect();
  cancelAnimationFrame(LP.raf);
  LP.raf = requestAnimationFrame(lpLoop);
  if (!localStorage.getItem("inkbeat.lp.tip")) { localStorage.setItem("inkbeat.lp.tip", "1"); toast("Натисніть будь-який кольоровий пад або клавіші 1…8, Q…I, A…K, Z…, — луп стартує з наступного такту. Tab перемикає режими."); }
}
(function lpMenus() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([null, ["Лончпад: пади, лупи, барабани, секвенсор…", () => openLaunchpad()]]);
  const b = document.getElementById("mode-pad");
  if (b) b.addEventListener("click", () => openLaunchpad());
})();
