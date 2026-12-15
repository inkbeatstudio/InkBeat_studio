"use strict";
(function () {
  const A = (a, d, s, r) => ({ a, d, s, r });
  const O = (type, oct, gain, detune) => ({ type, oct: oct || 0, gain, detune: detune || 0 });
  const F = (type, cutoff, q, env, keytrack) => ({ type, cutoff, q, env, keytrack });
  const base = (o) => Object.assign({
    osc: [O("sawtooth", 0, 0.6)], unison: 1, spread: 0, sub: 0, noise: 0,
    fm: { ratio: 1, index: 0, decay: 0.3, sustain: 0 },
    filter: F("lowpass", 4e3, 0.8, 0, 0.3), amp: A(5e-3, 0.3, 0.7, 0.2), fenv: A(5e-3, 0.3, 0.3, 0.2),
    pitchEnv: { semi: 0, decay: 0.05 }, drive: 0, gain: 0.3, mono: false
  }, o);
  const P = Plugins.SYNTH_PRESETS;
  P["Трап і дрилл"] = {
    "Темні дзвони": base({ osc: [O("sine", 0, 0.7), O("sine", 1, 0.2)], fm: { ratio: 3.01, index: 2.2, decay: 0.9, sustain: 0.04 }, filter: F("lowpass", 6000, 0.5, 0, 0), amp: A(1e-3, 2.2, 0, 1.2), gain: 0.26 }),
    "Трап-флейта": base({ osc: [O("sine", 0, 0.8), O("triangle", 1, 0.08)], noise: 0.05, filter: F("lowpass", 2600, 0.6, 0.2, 0.4), fenv: A(0.04, 0.3, 0.6, 0.2), amp: A(0.06, 0.3, 0.85, 0.25), gain: 0.34, mono: true }),
    "Моторошне піаніно": base({ osc: [O("sine", 0, 0.75), O("triangle", 1, 0.12)], fm: { ratio: 1.005, index: 1.4, decay: 0.8, sustain: 0.05 }, filter: F("lowpass", 3200, 0.5, 0, 0.4), amp: A(2e-3, 2.4, 0, 0.9), gain: 0.32 }),
    "Дрилл-стрінги": base({ osc: [O("sawtooth", 0, 0.4, -6), O("sawtooth", 0, 0.4, 6)], unison: 3, spread: 16, filter: F("lowpass", 2100, 0.8, 0.5, 0.3), fenv: A(0.05, 0.3, 0.5, 0.3), amp: A(0.04, 0.3, 0.8, 0.35), gain: 0.18 }),
    "Хор-стаб": base({ osc: [O("sawtooth", 0, 0.35, -7), O("sawtooth", 0, 0.35, 7)], unison: 3, spread: 12, filter: F("bandpass", 1000, 1.4, 0.8, 0.2), fenv: A(0.01, 0.3, 0.2, 0.2), amp: A(0.01, 0.4, 0.3, 0.3), gain: 0.32 }),
    "Арпеджіо-плак": base({ osc: [O("square", 0, 0.45), O("sawtooth", 1, 0.2)], filter: F("lowpass", 900, 2, 3.5, 0.4), fenv: A(1e-3, 0.12, 0, 0.08), amp: A(1e-3, 0.3, 0, 0.15), gain: 0.3 }),
    "Ковзний 808": base({ osc: [O("sine", 0, 1), O("triangle", 0, 0.06)], filter: F("lowpass", 2800, 0.5, 0, 0), pitchEnv: { semi: 7, decay: 0.04 }, amp: A(2e-3, 2, 0.55, 0.4), drive: 0.55, gain: 0.46, mono: true }),
    "Сирена": base({ osc: [O("sawtooth", 0, 0.5), O("square", 0, 0.3, 14)], filter: F("lowpass", 1600, 3, 0.6, 0.3), pitchEnv: { semi: -12, decay: 0.6 }, amp: A(0.01, 0.6, 0.6, 0.4), drive: 0.3, gain: 0.2, mono: true })
  };
  P["Фонк"] = {
    "Фонк-ковбел": base({ osc: [O("square", 0, 0.5), O("square", 0, 0.4, 702)], filter: F("bandpass", 1400, 2, 0.5, 0.6), fenv: A(1e-3, 0.15, 0.2, 0.1), amp: A(1e-3, 0.45, 0, 0.15), drive: 0.4, gain: 0.28 }),
    "Мемфіс-бас": base({ osc: [O("sine", 0, 1), O("square", 0, 0.12)], filter: F("lowpass", 1400, 0.7, 0, 0), pitchEnv: { semi: 12, decay: 0.05 }, amp: A(2e-3, 1, 0.6, 0.25), drive: 0.9, gain: 0.4, mono: true }),
    "Фонк-лід": base({ osc: [O("sawtooth", 0, 0.5), O("sawtooth", 0, 0.4, 10)], filter: F("lowpass", 2600, 2.2, 1.4, 0.3), fenv: A(2e-3, 0.2, 0.3, 0.15), amp: A(2e-3, 0.25, 0.6, 0.15), drive: 0.6, gain: 0.2, mono: true }),
    "Касетний хор": base({ osc: [O("sawtooth", 0, 0.35, -9), O("triangle", 0, 0.35, 9)], unison: 2, spread: 14, noise: 0.03, filter: F("bandpass", 850, 1.2, 0, 0.2), amp: A(0.2, 0.5, 0.85, 0.6), gain: 0.3 })
  };
  P["Синтвейв і ретро"] = {
    "Синтвейв-лід": base({ osc: [O("sawtooth", 0, 0.45, -6), O("sawtooth", 0, 0.45, 6)], unison: 2, spread: 12, filter: F("lowpass", 3400, 1.4, 0.8, 0.3), fenv: A(5e-3, 0.4, 0.5, 0.3), amp: A(8e-3, 0.3, 0.85, 0.35), gain: 0.2 }),
    "Ретро-бас (пульсуючий)": base({ osc: [O("sawtooth", 0, 0.6), O("square", -1, 0.35)], filter: F("lowpass", 420, 3, 2.4, 0.2), fenv: A(1e-3, 0.14, 0.15, 0.08), amp: A(1e-3, 0.2, 0.6, 0.06), gain: 0.38, mono: true }),
    "Полісинт 80-х": base({ osc: [O("sawtooth", 0, 0.4, -5), O("square", 0, 0.3, 5)], unison: 2, spread: 10, filter: F("lowpass", 2200, 1, 1.2, 0.3), fenv: A(0.01, 0.6, 0.4, 0.4), amp: A(0.01, 0.6, 0.75, 0.5), gain: 0.2 }),
    "Брас 80-х": base({ osc: [O("sawtooth", 0, 0.45, -8), O("sawtooth", 0, 0.45, 8)], unison: 2, spread: 12, filter: F("lowpass", 1000, 1.2, 2.6, 0.4), fenv: A(0.03, 0.3, 0.4, 0.2), amp: A(0.02, 0.3, 0.8, 0.2), gain: 0.22 }),
    "Аналоговий дзвін": base({ osc: [O("triangle", 0, 0.6), O("sine", 2, 0.2)], fm: { ratio: 7, index: 0.8, decay: 0.6, sustain: 0 }, filter: F("lowpass", 7000, 0.5, 0, 0), amp: A(1e-3, 1.8, 0, 0.8), gain: 0.3 }),
    "Ігрова консоль (пульс)": base({ osc: [O("square", 0, 0.55), O("square", 1, 0.12)], filter: F("lowpass", 9000, 0.5, 0, 0), amp: A(1e-3, 0.15, 0.7, 0.05), gain: 0.22, mono: true }),
    "Ігровий бас (трикутник)": base({ osc: [O("triangle", 0, 1)], filter: F("lowpass", 6000, 0.5, 0, 0), amp: A(1e-3, 0.1, 0.9, 0.04), gain: 0.42, mono: true })
  };
  P["Хаус і техно"] = {
    "Деп-хаус акорд": base({ osc: [O("sawtooth", 0, 0.4, -6), O("sawtooth", 0, 0.4, 6)], unison: 2, spread: 8, filter: F("lowpass", 1100, 1.4, 1.6, 0.3), fenv: A(2e-3, 0.3, 0.15, 0.2), amp: A(2e-3, 0.45, 0.2, 0.25), gain: 0.25 }),
    "Техно-рамбл": base({ osc: [O("sine", 0, 0.9), O("sawtooth", 0, 0.15)], noise: 0.04, filter: F("lowpass", 260, 1.5, 0.6, 0), fenv: A(2e-3, 0.3, 0.3, 0.3), amp: A(3e-3, 0.5, 0.5, 0.4), drive: 0.5, gain: 0.38, mono: true }),
    "Рейв-стаб": base({ osc: [O("sawtooth", 0, 0.4, -12), O("square", 0, 0.35, 12), O("sawtooth", 1, 0.2)], unison: 3, spread: 22, filter: F("lowpass", 2600, 1, 1.4, 0.3), fenv: A(1e-3, 0.25, 0.2, 0.2), amp: A(1e-3, 0.4, 0.2, 0.25), drive: 0.25, gain: 0.2 }),
    "Ейсід-лід": base({ osc: [O("square", 0, 0.7)], filter: F("lowpass", 600, 10, 3.5, 0.3), fenv: A(1e-3, 0.2, 0.1, 0.1), amp: A(2e-3, 0.25, 0.7, 0.08), drive: 0.35, gain: 0.26, mono: true }),
    "Мінімал-блип": base({ osc: [O("sine", 0, 0.8)], fm: { ratio: 2, index: 2.5, decay: 0.05, sustain: 0 }, filter: F("lowpass", 5000, 1, 0, 0), amp: A(1e-3, 0.18, 0, 0.08), gain: 0.38 }),
    "Транс-пад": base({ osc: [O("sawtooth", 0, 0.35, -14), O("sawtooth", 0, 0.35, 14), O("sawtooth", 1, 0.15, 3)], unison: 4, spread: 26, filter: F("lowpass", 4200, 0.6, 0.3, 0.2), fenv: A(0.6, 1, 0.7, 1), amp: A(0.5, 1, 0.9, 1.5), gain: 0.14 })
  };
  P["Лоу-фай і джаз"] = {
    "Джазовий орган": base({ osc: [O("sine", 0, 0.5), O("sine", 1, 0.3), O("sine", 2, 0.2), O("sine", -1, 0.25)], filter: F("lowpass", 5000, 0.5, 0, 0), amp: A(5e-3, 0.1, 1, 0.06), drive: 0.15, gain: 0.22 }),
    "Теплі клавіші": base({ osc: [O("sine", 0, 0.8), O("triangle", 1, 0.1)], fm: { ratio: 1, index: 0.8, decay: 0.5, sustain: 0.1 }, noise: 0.008, filter: F("lowpass", 2400, 0.6, 0, 0.3), amp: A(3e-3, 1.8, 0.1, 0.5), gain: 0.36 }),
    "Вібрафон (м'який)": base({ osc: [O("sine", 0, 0.85), O("sine", 2, 0.06)], fm: { ratio: 4, index: 0.3, decay: 0.3, sustain: 0.02 }, filter: F("lowpass", 6000, 0.5, 0, 0), amp: A(2e-3, 3.4, 0.03, 1.4), gain: 0.32 }),
    "Ностальгійний пад": base({ osc: [O("triangle", 0, 0.5, -10), O("sawtooth", 0, 0.25, 10)], noise: 0.025, filter: F("lowpass", 900, 0.7, 0.2, 0.1), amp: A(0.8, 1, 0.85, 2), drive: 0.12, gain: 0.26 }),
    "Аплайт-бас": base({ osc: [O("triangle", 0, 0.8), O("sine", 0, 0.3)], noise: 0.012, filter: F("lowpass", 600, 0.8, 1, 0.3), fenv: A(2e-3, 0.15, 0.1, 0.15), amp: A(3e-3, 0.9, 0.15, 0.15), gain: 0.46, mono: true }),
    "Гітара лоу-фай": base({ osc: [O("triangle", 0, 0.6), O("sawtooth", 0, 0.25, 4)], filter: F("lowpass", 1700, 0.9, 1.2, 0.5), fenv: A(1e-3, 0.25, 0.05, 0.2), amp: A(1e-3, 1, 0, 0.3), gain: 0.32 })
  };
  P["Етніка"] = {
    "Ситар (синт)": base({ osc: [O("sawtooth", 0, 0.5), O("sawtooth", 0, 0.3, 9)], fm: { ratio: 2, index: 1.2, decay: 0.5, sustain: 0.2 }, filter: F("bandpass", 1800, 2.5, 1.4, 0.6), fenv: A(1e-3, 0.4, 0.3, 0.3), amp: A(1e-3, 2, 0.1, 0.5), gain: 0.3 }),
    "Кото": base({ osc: [O("triangle", 0, 0.7), O("sine", 2, 0.15)], fm: { ratio: 3, index: 0.9, decay: 0.12, sustain: 0 }, filter: F("lowpass", 4200, 1, 1, 0.5), fenv: A(1e-3, 0.3, 0, 0.2), amp: A(1e-3, 1.2, 0, 0.4), gain: 0.34 }),
    "Дудук (синт)": base({ osc: [O("sawtooth", 0, 0.4), O("triangle", 0, 0.4, 3)], noise: 0.025, filter: F("bandpass", 900, 1.6, 0.4, 0.6), fenv: A(0.08, 0.3, 0.8, 0.2), amp: A(0.12, 0.3, 0.9, 0.3), gain: 0.42, mono: true }),
    "Бандура (синт)": base({ osc: [O("triangle", 0, 0.6), O("sawtooth", 0, 0.2, 5), O("sine", 1, 0.15)], filter: F("lowpass", 2600, 1, 1.4, 0.5), fenv: A(1e-3, 0.3, 0.05, 0.3), amp: A(1e-3, 2.2, 0, 0.8), gain: 0.32 }),
    "Сопілка": base({ osc: [O("sine", 0, 0.85), O("sine", 1, 0.08)], noise: 0.07, filter: F("lowpass", 4200, 0.6, 0, 0.4), amp: A(0.05, 0.2, 0.85, 0.15), gain: 0.34, mono: true }),
    "Трембіта (синт)": base({ osc: [O("sawtooth", 0, 0.5), O("sawtooth", 0, 0.3, 6)], noise: 0.015, filter: F("lowpass", 700, 1.2, 1.2, 0.4), fenv: A(0.15, 0.4, 0.6, 0.4), amp: A(0.18, 0.4, 0.9, 0.5), gain: 0.28, mono: true }),
    "Калімба (дерев'яна)": base({ osc: [O("sine", 0, 0.9)], fm: { ratio: 5.4, index: 0.9, decay: 0.04, sustain: 0 }, noise: 0.01, filter: F("lowpass", 5000, 0.6, 0, 0), amp: A(1e-3, 0.7, 0, 0.25), gain: 0.42 }),
    "Стіл-гітара (гавайська)": base({ osc: [O("triangle", 0, 0.6), O("sine", 1, 0.25)], filter: F("lowpass", 3000, 0.8, 0.3, 0.5), pitchEnv: { semi: -1, decay: 0.15 }, amp: A(5e-3, 2, 0.3, 0.6), gain: 0.32 })
  };
  P["Органи"] = {
    "Церковний орган": base({ osc: [O("sine", 0, 0.45), O("sine", 1, 0.3), O("sine", -1, 0.35), O("triangle", 2, 0.12)], filter: F("lowpass", 6000, 0.4, 0, 0), amp: A(0.06, 0.2, 1, 0.4), gain: 0.2 }),
    "Рок-орган": base({ osc: [O("sine", 0, 0.5), O("sine", 1, 0.35), O("square", 2, 0.08)], filter: F("lowpass", 4500, 0.7, 0, 0), amp: A(5e-3, 0.1, 1, 0.06), drive: 0.45, gain: 0.2 }),
    "Регі-орган (бабл)": base({ osc: [O("sine", 0, 0.6), O("sine", 1, 0.3)], filter: F("lowpass", 3000, 1, 0.8, 0.3), fenv: A(2e-3, 0.12, 0.2, 0.06), amp: A(2e-3, 0.18, 0.2, 0.05), gain: 0.32 }),
    "Ретро-орган (Farfisa)": base({ osc: [O("square", 0, 0.4), O("square", 1, 0.2)], filter: F("lowpass", 3500, 0.8, 0, 0.3), amp: A(5e-3, 0.1, 0.9, 0.05), gain: 0.22 })
  };
  P["Кіно й атмосфери"] = {
    "Епічні струнні": base({ osc: [O("sawtooth", 0, 0.4, -7), O("sawtooth", 0, 0.4, 7), O("sawtooth", -1, 0.2)], unison: 4, spread: 20, filter: F("lowpass", 2800, 0.6, 0.4, 0.4), fenv: A(0.4, 0.8, 0.6, 0.8), amp: A(0.45, 0.8, 0.9, 1.2), gain: 0.14 }),
    "Темний дрон": base({ osc: [O("sawtooth", -1, 0.4), O("sine", 0, 0.4, 5)], noise: 0.03, filter: F("lowpass", 500, 2, 0.4, 0), fenv: A(3, 3, 0.5, 3), amp: A(2.5, 2, 0.9, 4), gain: 0.26 }),
    "Кришталевий пад": base({ osc: [O("sine", 0, 0.45), O("sine", 2, 0.2, 6)], fm: { ratio: 4, index: 1.2, decay: 2, sustain: 0.3 }, filter: F("lowpass", 8000, 0.5, 0, 0), amp: A(0.8, 2, 0.8, 2.5), gain: 0.22 }),
    "Напруга (трилер)": base({ osc: [O("sawtooth", 0, 0.4, -25), O("sawtooth", 0, 0.4, 25)], unison: 2, spread: 30, filter: F("bandpass", 700, 3, 1, 0.2), fenv: A(2, 2, 0.6, 2), amp: A(1.5, 1, 0.9, 2), gain: 0.18 }),
    "Хор (ооо)": base({ osc: [O("triangle", 0, 0.4, -5), O("triangle", 0, 0.4, 5)], unison: 3, spread: 10, filter: F("bandpass", 600, 1.4, 0, 0.2), amp: A(0.45, 0.6, 0.9, 1), gain: 0.36 }),
    "Глибокий удар (кіно)": base({ osc: [O("sine", -1, 1), O("sawtooth", -2, 0.2)], noise: 0.3, pitchEnv: { semi: 24, decay: 0.2 }, filter: F("lowpass", 1800, 0.7, 0, 0), amp: A(1e-3, 2.5, 0, 1.5), drive: 0.6, gain: 0.45 })
  };

  const NEW_KITS = [["phonk", "Фонк"], ["drill", "Дрилл"], ["boombap", "Бум-бек"], ["house", "Хаус"], ["techno", "Техно"], ["dnb", "Драм-н-бейс"], ["reggaeton", "Регетон"], ["synthwave", "Синтвейв (80-ті)"], ["afro", "Афро"], ["jersey", "Джерсі-клаб"], ["minimal", "Мінімал"], ["chip", "8-біт"]];
  const at = DRUM_KITS.findIndex((k) => k[0] === "design");
  DRUM_KITS.splice(at < 0 ? DRUM_KITS.length : at, 0, ...NEW_KITS);
  NEW_KITS.forEach(([k]) => KIT_SYN.add(k));
  const NK = new Set(NEW_KITS.map((k) => k[0]));
  const baseKit = kitSynth;
  kitSynth = function (ctx, out, kit, note, vel, t0, pad) {
    if (!NK.has(kit)) return baseKit(ctx, out, kit, note, vel, t0, pad);
    const v = (0.25 + 0.75 * vel) * (pad.vol ?? 1), tune = Math.pow(2, (pad.tune || 0) / 12), dk = pad.decay ?? 1;
    let dest = out;
    const shape = (amt) => { const ws = ctx.createWaveShaper(), c = new Float32Array(1024); for (let i = 0; i < 1024; i++) { const x = i * 2 / 1023 - 1; c[i] = Math.tanh(x * (1 + amt * 6)); } ws.curve = c; return ws; };
    if (kit === "phonk") { const ws = shape(0.5); ws.connect(dest); dest = ws; }
    if (kit === "chip") { const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 9000; lp.connect(dest); dest = lp; }
    if (kit === "boombap") { const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 7000; lp.Q.value = 0.5; const ws = shape(0.25); ws.connect(lp); lp.connect(dest); dest = ws; }
    if (pad.pan) { const pn = ctx.createStereoPanner(); pn.pan.value = pad.pan; pn.connect(dest); dest = pn; }
    const env = (g, peak, dur, a = 1e-3) => { g.gain.setValueAtTime(0, t0); g.gain.linearRampToValueAtTime(peak * v, t0 + a); g.gain.exponentialRampToValueAtTime(8e-4, t0 + a + dur * dk); };
    const noise = (dur, type, freq, q, gain, a) => {
      const s = ctx.createBufferSource(), len = Math.min(3, dur * dk + 0.1);
      const b = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * len), ctx.sampleRate), d = b.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      s.buffer = b;
      const f = ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq * tune; f.Q.value = q;
      const g = ctx.createGain(); s.connect(f);
      if (type === "highpass") { const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = Math.min(16e3, Math.max(freq * 1.9, 8e3)) * tune; lp.Q.value = 0.5; f.connect(lp); lp.connect(g); } else f.connect(g);
      g.connect(dest);
      const hatLike = type === "highpass" && freq >= 6000;
      if (hatLike) {
        const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.frequency.value = Math.min(12e3, freq * 1.05) * tune; bp.Q.value = 0.9;
        const hp = ctx.createBiquadFilter(); hp.type = "highpass"; hp.frequency.value = freq * 0.8 * tune; hp.Q.value = 0.7;
        const mg = ctx.createGain(); bp.connect(hp); hp.connect(mg); mg.connect(dest);
        for (const hz of [205.3, 304.4, 369.6, 522.7, 540, 800]) { const o = ctx.createOscillator(); o.type = "square"; o.frequency.value = hz * 1.5 * tune; o.connect(bp); o.start(t0); o.stop(t0 + len); }
        env(mg, gain * 0.45, dur * 0.85, a);
      }
      env(g, hatLike ? gain * 0.6 : gain, dur, a); s.start(t0); s.stop(t0 + len);
    };
    const tone = (f0, f1, dur, gain, type = "sine", sweep = 0.6, drive = 0) => {
      const o = ctx.createOscillator(); o.type = type;
      const g = ctx.createGain();
      o.frequency.setValueAtTime(f0 * tune, t0);
      o.frequency.exponentialRampToValueAtTime(Math.max(20, f1 * tune), t0 + Math.max(0.005, dur * sweep));
      let node = o;
      if (drive) { const ws = shape(drive); o.connect(ws); node = ws; }
      node.connect(g); g.connect(dest); env(g, gain, dur);
      o.start(t0); o.stop(t0 + dur * dk + 0.1);
    };
    const clap = (gain, spread = 0.011, freq = 1300, tail = 0.22) => {
      for (let i = 0; i < 3; i++) {
        const tt = t0 + i * spread, s = ctx.createBufferSource(), b = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * 0.4), ctx.sampleRate), d = b.getChannelData(0);
        for (let j = 0; j < d.length; j++) d[j] = Math.random() * 2 - 1;
        s.buffer = b;
        const f = ctx.createBiquadFilter(); f.type = "bandpass"; f.frequency.value = freq * tune; f.Q.value = 1.1;
        const g = ctx.createGain(); s.connect(f); f.connect(g); g.connect(dest);
        g.gain.setValueAtTime(0, tt); g.gain.linearRampToValueAtTime(gain * v * (i === 2 ? 1 : 0.7), tt + 1e-3);
        g.gain.exponentialRampToValueAtTime(8e-4, tt + (i === 2 ? tail * dk : 0.02)); s.start(tt); s.stop(tt + 0.4);
      }
    };
    const toms = (m, dur, gain, type = "sine") => { const f = ({ 41: 70, 43: 85, 45: 100, 47: 125, 48: 150, 50: 180 }[note] || 120) * m; tone(f * 1.5, f, dur, gain, type, 0.3); };
    const bell = (f1, f2, dur, g) => { tone(f1, f1, dur, g, "square", 1); tone(f2, f2, dur, g, "square", 1); };
    const g = kitGroup(note);
    const K = {
      phonk: { kick: () => tone(80, 38, 1.1, 1, "sine", 0.15, 0.7), snare: () => { tone(260, 190, 0.1, 0.4, "triangle"); noise(0.2, "highpass", 1800, 0.7, 0.6); }, clap: () => clap(0.95, 0.01, 1200, 0.26), hat: () => noise(0.04, "highpass", 8500, 1.3, 0.3), openhat: () => noise(0.32, "highpass", 8000, 1.3, 0.27), crash: () => noise(1.6, "highpass", 5500, 0.5, 0.22), ride: () => noise(0.8, "bandpass", 7000, 3, 0.18), tom: () => toms(1, 0.5, 0.7), rim: () => tone(1700, 1600, 0.03, 0.5, "square"), bell: () => bell(800, 540, 0.5, 0.32), perc: () => bell(800, 540, 0.35, 0.28) },
      drill: { kick: () => tone(65, 32, 2, 1, "sine", 0.08, 0.45), snare: () => { tone(300, 230, 0.07, 0.35, "triangle"); noise(0.13, "highpass", 2600, 0.9, 0.62); clap(0.3, 0.006, 1600, 0.12); }, clap: () => clap(0.85, 0.008, 1500, 0.18), hat: () => noise(0.03, "highpass", 10500, 1.6, 0.3), openhat: () => noise(0.26, "highpass", 10000, 1.6, 0.25), crash: () => noise(1.6, "highpass", 6500, 0.5, 0.2), ride: () => noise(0.8, "bandpass", 8500, 3, 0.18), tom: () => toms(0.9, 0.7, 0.7, "sine"), rim: () => tone(2100, 2000, 0.02, 0.5, "square"), bell: () => bell(820, 560, 0.25, 0.25), perc: () => noise(0.05, "bandpass", 4500, 5, 0.35) },
      boombap: { kick: () => { tone(105, 50, 0.32, 1, "sine", 0.3, 0.3); noise(0.02, "lowpass", 1800, 0.7, 0.35); }, snare: () => { tone(190, 160, 0.12, 0.45, "triangle"); noise(0.24, "bandpass", 1900, 0.6, 0.7); }, clap: () => clap(0.7, 0.013, 1200, 0.2), hat: () => noise(0.06, "bandpass", 7500, 1, 0.26), openhat: () => noise(0.35, "bandpass", 7000, 1, 0.22), crash: () => noise(1.3, "highpass", 4500, 0.6, 0.2), ride: () => noise(0.8, "bandpass", 6000, 3, 0.16), tom: () => toms(1.1, 0.35, 0.6), rim: () => tone(1500, 1400, 0.035, 0.45, "square"), bell: () => tone(700, 700, 0.3, 0.2, "triangle", 1), perc: () => noise(0.08, "bandpass", 2600, 3, 0.3) },
      house: { kick: () => { tone(160, 48, 0.32, 1, "sine", 0.18, 0.2); noise(0.01, "highpass", 3000, 0.7, 0.3); }, snare: () => { tone(200, 180, 0.1, 0.4, "triangle"); noise(0.18, "highpass", 1800, 0.6, 0.5); }, clap: () => clap(0.85, 0.012, 1250, 0.25), hat: () => noise(0.045, "highpass", 9000, 1.2, 0.28), openhat: () => noise(0.22, "highpass", 8500, 1.2, 0.27), crash: () => noise(1.5, "highpass", 6000, 0.6, 0.22), ride: () => noise(1, "bandpass", 8000, 2.5, 0.2), tom: () => toms(1.3, 0.3, 0.6), rim: () => tone(1700, 1600, 0.03, 0.5, "square"), bell: () => bell(800, 540, 0.3, 0.25), perc: () => tone(600, 400, 0.12, 0.4, "triangle", 0.5) },
      techno: { kick: () => { tone(190, 44, 0.5, 1, "sine", 0.14, 0.6); noise(0.012, "highpass", 2800, 0.7, 0.35); }, snare: () => { tone(230, 200, 0.08, 0.35, "triangle"); noise(0.16, "highpass", 2400, 0.8, 0.5); }, clap: () => clap(0.8, 0.009, 1400, 0.3), hat: () => noise(0.03, "highpass", 10500, 1.5, 0.28), openhat: () => noise(0.16, "highpass", 9500, 1.5, 0.26), crash: () => noise(1.3, "highpass", 7000, 0.5, 0.2), ride: () => { noise(0.9, "bandpass", 9000, 3.5, 0.18); tone(4200, 4200, 0.6, 0.04, "sine", 1); }, tom: () => toms(1.2, 0.35, 0.65, "triangle"), rim: () => tone(2200, 2100, 0.02, 0.5, "square"), bell: () => bell(900, 610, 0.2, 0.22), perc: () => tone(1800, 600, 0.05, 0.35, "square", 0.4) },
      dnb: { kick: () => { tone(210, 55, 0.22, 1, "sine", 0.18, 0.3); noise(0.012, "highpass", 3500, 0.7, 0.4); }, snare: () => { tone(240, 200, 0.1, 0.5, "triangle"); noise(0.17, "highpass", 1700, 0.7, 0.75); }, clap: () => clap(0.7, 0.008, 1500, 0.15), hat: () => noise(0.035, "highpass", 9500, 1.3, 0.28), openhat: () => noise(0.22, "highpass", 9000, 1.3, 0.25), crash: () => noise(1.6, "highpass", 6000, 0.5, 0.22), ride: () => noise(0.9, "bandpass", 8000, 3, 0.2), tom: () => toms(1.4, 0.3, 0.6), rim: () => tone(1900, 1800, 0.025, 0.5, "square"), bell: () => bell(850, 580, 0.25, 0.24), perc: () => noise(0.06, "bandpass", 3500, 4, 0.35) },
      reggaeton: { kick: () => tone(120, 46, 0.45, 1, "sine", 0.2, 0.35), snare: () => { tone(320, 260, 0.06, 0.4, "triangle"); noise(0.12, "highpass", 2400, 0.9, 0.55); }, clap: () => clap(0.8, 0.008, 1500, 0.15), hat: () => noise(0.04, "highpass", 9000, 1.4, 0.28), openhat: () => noise(0.24, "highpass", 8500, 1.4, 0.24), crash: () => noise(1.4, "highpass", 6000, 0.5, 0.2), ride: () => noise(0.7, "bandpass", 8000, 3, 0.18), tom: () => toms(1.3, 0.25, 0.65, "triangle"), rim: () => tone(1800, 1700, 0.03, 0.55, "square"), bell: () => bell(780, 520, 0.25, 0.24), perc: () => { tone(450, 300, 0.1, 0.45, "triangle", 0.4); noise(0.03, "bandpass", 3000, 2, 0.2); } },
      synthwave: { kick: () => { tone(130, 50, 0.4, 1, "sine", 0.25, 0.2); noise(0.02, "lowpass", 2500, 0.7, 0.3); }, snare: () => { tone(180, 150, 0.15, 0.5, "triangle"); noise(0.55, "bandpass", 1900, 0.5, 0.75); noise(0.4, "highpass", 4000, 0.6, 0.3); }, clap: () => clap(0.9, 0.012, 1100, 0.45), hat: () => noise(0.05, "highpass", 8000, 1, 0.26), openhat: () => noise(0.4, "highpass", 7500, 1, 0.24), crash: () => noise(2.2, "highpass", 4500, 0.5, 0.25), ride: () => noise(1.2, "bandpass", 6500, 3, 0.2), tom: () => { const f = ({ 41: 80, 43: 95, 45: 110, 47: 135, 48: 160, 50: 190 }[note] || 120); tone(f * 2.2, f, 0.6, 0.75, "sine", 0.5); noise(0.05, "lowpass", 2000, 0.7, 0.2); }, rim: () => tone(1500, 1400, 0.04, 0.45, "square"), bell: () => tone(1050, 1050, 0.6, 0.2, "triangle", 1), perc: () => noise(0.1, "bandpass", 2400, 3, 0.3) },
      afro: { kick: () => tone(95, 55, 0.3, 0.95, "sine", 0.35), snare: () => { tone(350, 280, 0.06, 0.4, "triangle"); noise(0.1, "bandpass", 3000, 1.2, 0.45); }, clap: () => clap(0.7, 0.014, 1400, 0.16), hat: () => noise(0.07, "bandpass", 7000, 2.5, 0.28), openhat: () => noise(0.3, "highpass", 6500, 1.5, 0.24), crash: () => noise(1.3, "highpass", 5000, 0.5, 0.2), ride: () => tone(2400, 2400, 0.4, 0.16, "triangle", 1), tom: () => { const f = ({ 41: 150, 43: 180, 45: 210, 47: 270, 48: 330, 50: 390 }[note] || 250); tone(f * 1.2, f, 0.22, 0.7, "sine", 0.4); }, rim: () => tone(1250, 1150, 0.05, 0.5, "triangle"), bell: () => { tone(1300, 1300, 0.3, 0.3, "triangle", 1); tone(1950, 1950, 0.15, 0.12, "sine", 1); }, perc: () => { const f = 280 + (note % 12) * 55; tone(f * 1.25, f, 0.14, 0.55, "triangle", 0.4); noise(0.02, "bandpass", 4000, 2, 0.15); } },
      jersey: { kick: () => tone(150, 45, 0.35, 1, "sine", 0.15, 0.4), snare: () => { tone(280, 240, 0.06, 0.4, "triangle"); noise(0.12, "highpass", 2200, 0.8, 0.5); }, clap: () => clap(0.9, 0.007, 1600, 0.14), hat: () => noise(0.03, "highpass", 10000, 1.5, 0.28), openhat: () => noise(0.18, "highpass", 9500, 1.5, 0.25), crash: () => noise(1.2, "highpass", 6500, 0.5, 0.2), ride: () => noise(0.6, "bandpass", 8500, 3, 0.17), tom: () => toms(1.2, 0.25, 0.65), rim: () => tone(1900, 1800, 0.025, 0.5, "square"), bell: () => bell(820, 550, 0.2, 0.24), perc: () => { noise(0.1, "bandpass", 2500, 1.5, 0.35); tone(900, 500, 0.08, 0.3, "square", 0.4); } },
      minimal: { kick: () => tone(140, 50, 0.25, 0.95, "sine", 0.15), snare: () => noise(0.1, "bandpass", 3000, 2, 0.45), clap: () => clap(0.6, 0.01, 1600, 0.12), hat: () => noise(0.025, "highpass", 11000, 2, 0.24), openhat: () => noise(0.12, "highpass", 10500, 2, 0.22), crash: () => noise(1, "highpass", 7000, 0.6, 0.16), ride: () => tone(5200, 5200, 0.3, 0.06, "sine", 1), tom: () => toms(1.6, 0.18, 0.5, "sine"), rim: () => tone(2400, 2300, 0.015, 0.45, "square"), bell: () => tone(1600, 1600, 0.15, 0.18, "sine", 1), perc: () => tone(1100 + (note % 12) * 90, 700, 0.05, 0.35, "sine", 0.3) },
      chip: { kick: () => tone(220, 40, 0.18, 0.9, "square", 0.6), snare: () => { tone(400, 200, 0.06, 0.25, "square", 0.5); noise(0.12, "highpass", 3000, 0.5, 0.45); }, clap: () => noise(0.1, "bandpass", 2000, 1, 0.5), hat: () => noise(0.03, "highpass", 9000, 0.6, 0.25), openhat: () => noise(0.15, "highpass", 8000, 0.6, 0.22), crash: () => noise(0.8, "highpass", 5000, 0.5, 0.2), ride: () => noise(0.4, "highpass", 7000, 0.5, 0.15), tom: () => toms(1.5, 0.15, 0.5, "triangle"), rim: () => tone(1800, 1800, 0.02, 0.35, "square", 1), bell: () => tone(1200, 1200, 0.15, 0.2, "square", 1), perc: () => tone(800 + (note % 12) * 70, 300, 0.05, 0.3, "square", 0.5) }
    }[kit];
    (K[g] || K.perc)();
  };
})();
