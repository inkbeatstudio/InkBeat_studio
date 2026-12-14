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
async function vocalAutoMix() {
  if (!S.B) return;
  const ts = vmTargets();
  if (!ts.length) return toast(tr("Не знайдено вокальної доріжки. Виберіть доріжку з записаним голосом."), true);
  const ids = new Set(ts.map((t) => t.id));
  const [from, to] = vmRange(ts);
  const st = vmStyle();
  const saved = ts.map((t) => ({ id: t.id, fx: mt(t.id).fx, vol: mt(t.id).vol }));
  toast(tr("Слухаю вокал і музику…"));
  try {
    for (const t of ts) mt(t.id).fx = [];
    const raw = await renderMixQuick([], from, to, (x) => ids.has(x.id));
    const prof = bandProfile(raw);
    const high = vmVoiceHigh();
    const chain = chainFromPreset(st.chain);
    const ds = Plugins.newFx("deess", high === true ? "Жіночий вокал" : high === false ? "Чоловічий вокал" : null);
    if (high == null) ds.params.freq = 6500;
    ds.params.threshold = prof.high > -9 ? -38 : prof.high > -13 ? -33 : -28;
    const eqAt = chain.findIndex((f) => f.type === "eq");
    chain.splice(eqAt + 1, 0, ds);
    const cp = chain.find((f) => f.type === "comp");
    if (cp) Object.assign(cp, Plugins.newFx("comp", st.comp));
    const eq = chain.find((f) => f.type === "eq");
    if (eq && typeof eqHP === "function") eqHP({ m: { fx: [eq] } }, prof.sub > -18 || prof.bass > -5 ? 120 : 90);
    pushUndo(tr("автозведення вокалу"));
    for (const t of ts) {
      const m = mt(t.id);
      m.fx = chain.map((f) => Object.assign(Plugins.newFx(f.type, null), { params: JSON.parse(JSON.stringify(f.params)), on: f.on !== false, preset: f.preset || null }));
    }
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
    afterEdit(true);
    if (typeof renderDock === "function") renderDock();
    const kind = high === true ? tr("високий голос") : high === false ? tr("низький голос") : tr("голос");
    if (delta > 9) toast(tr("Запис тихий: програма сильно підсилила вокал. Наступного разу додайте «Вхід» у Вокальній студії або підсуньтеся до мікрофона."), true);
    toast(`${tr("Вокал зведено")}: ${tr(st.chain)}, ${tr("де-есер під")} ${kind}, ${tr("гучність")} ${delta >= 0 ? "+" : ""}${delta.toFixed(1)} ${tr("дБ відносно музики")}. ${tr("Скасувати — Ctrl+Z.")}`);
  } catch (e) {
    for (const s0 of saved) { mt(s0.id).fx = s0.fx; mt(s0.id).vol = s0.vol; }
    rebuildStrips();
    toast(tr("Не вдалося звести вокал") + ": " + e.message, true);
  }
}
