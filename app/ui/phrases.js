"use strict";
const PHR = { list: [], cur: 0, rec: null, star: {} };
function phrGuide() {
  const syl = (S.mix && S.mix.syl) || {};
  const withSyl = tracksAll().find((t) => syl[t.id] && syl[t.id].length && arranged(t).length && !t.recorded);
  return withSyl || guideTrack();
}
function phrJoin(parts) {
  let out = "";
  for (const p of parts) {
    const s = String(p || "").trim();
    if (!s) continue;
    if (out.endsWith("-")) out = out.slice(0, -1) + s;
    else out += (out ? " " : "") + s;
  }
  return out.replace(/-$/, "");
}
function phrBuild() {
  const bpb = S.B.timing.bpb, t = phrGuide(), out = [];
  if (t) {
    const notes = arranged(t).slice().sort((x, y) => x[0] - y[0]);
    const syl = ((S.mix.syl || {})[t.id] || []).slice().sort((x, y) => x[0] - y[0]);
    let cur = null;
    for (const n of notes) {
      const gap = cur ? n[0] - cur.b : 0;
      if (!cur || gap >= 0.75 || n[0] - cur.a >= bpb * 4) {
        if (cur) out.push(cur);
        cur = { a: n[0], b: n[0] + n[1] };
      } else cur.b = Math.max(cur.b, n[0] + n[1]);
    }
    if (cur) out.push(cur);
    for (const p of out) p.text = phrJoin(syl.filter((s) => s[0] >= p.a - 0.05 && s[0] < p.b - 0.02).map((s) => s[1]));
    PHR.src = t.name;
  } else {
    const end = Math.max(bpb * 2, Math.min(arrEnd(), bpb * 128));
    for (let a = 0; a < end; a += bpb * 2) out.push({ a, b: Math.min(end, a + bpb * 2), text: "" });
    PHR.src = null;
  }
  PHR.list = out;
  PHR.cur = Math.min(PHR.cur, Math.max(0, out.length - 1));
  return out;
}
function phrTakes(i) {
  return REC.takes.filter((tk) => tk.phr === i);
}
function phrBest(i) {
  const tks = phrTakes(i);
  if (!tks.length) return null;
  const star = tks.find((tk) => PHR.star[i] === tk.id);
  if (star) return star;
  const scored = tks.filter((tk) => tk.acc != null);
  if (scored.length) return scored.reduce((a, b) => (b.acc > a.acc ? b : a));
  return tks[tks.length - 1];
}
function phrBar(b) {
  return Math.floor(b / S.B.timing.bpb) + 1;
}
function renderPhraseTab(box) {
  if (!PHR.list.length) phrBuild();
  const L = PHR.list, i = PHR.cur, p = L[i], nxt = L[i + 1], o = recOpts();
  const done = L.filter((_, k) => phrTakes(k).length).length;
  box.innerHTML = `<p class="muted small">${PHR.src ? `${tr("Фрази взято з мелодії")} «${escapeHtml(PHR.src)}».` : tr("Мелодії-орієнтира немає — пісню поділено на шматки по два такти.")} ${tr("Кожну фразу можна записувати по колу скільки завгодно разів; найкращі дублі складуться в одну доріжку.")}</p>
    <div class="phr-now">
      <div class="phr-n">${tr("Фраза")} ${i + 1} ${tr("з")} ${L.length} · ${tr("такти")} ${phrBar(p.a)}–${phrBar(Math.max(p.a, p.b - 0.01))}</div>
      <div class="phr-text" style="font-size:${o.lyricSize}px">${escapeHtml(p.text || "♪")}</div>
      ${nxt ? `<div class="phr-next muted small">${tr("Далі")}: ${escapeHtml(nxt.text || "♪")}</div>` : ""}
      <div class="phr-ctl"><button class="btn ghost sm" id="phr-prev" ${i ? "" : "disabled"}>← ${tr("Попередня")}</button>
        <button class="rec-btn ${REC.cur ? "on" : ""}" id="phr-go" data-hint="Записати цю фразу по колу: кожне коло — новий дубль. Ще раз — зупинити"><i></i></button>
        <button class="btn ghost sm" id="phr-next" ${nxt ? "" : "disabled"}>${tr("Наступна")} →</button></div>
      <canvas id="rec-guide" class="phr-guide"></canvas>
    </div>
    <div class="phr-list">${L.map((q, k) => {
      const tks = phrTakes(k), best = phrBest(k);
      return `<div class="phr-row ${k === i ? "on" : ""}" data-pi="${k}"><b>${k + 1}</b><span class="phr-t">${escapeHtml(q.text || "♪")}</span><span class="phr-tk">${tks.map((tk) => `<button class="chip sm ${best && best.id === tk.id ? "best" : ""}" data-ptk="${tk.id}" data-hint="Клік — послухати з піснею, Shift+клік — вибрати для збірки">${tk.n}${tk.acc != null ? ` · ${tk.acc}%` : ""}${PHR.star[k] === tk.id ? " ★" : ""}</button>`).join("")}</span></div>`;
    }).join("")}</div>
    <div class="row-end"><span class="muted small">${tr("Записано фраз")}: ${done} ${tr("з")} ${L.length}</span><button class="btn ghost sm" id="phr-re" data-hint="Заново знайти фрази, якщо мелодію змінено">${tr("Оновити фрази")}</button><button class="btn ghost sm" id="phr-coach" ${phrBest(i) && phrBest(i).trace ? "" : "disabled"} data-hint="Вокальний тренер: розбір найкращого дубля цієї фрази">${tr("Розбір")}</button><button class="btn ghost sm" id="phr-mix" ${tracksAll().some((t) => t.recorded) ? "" : "disabled"} data-hint="Підібрати вокалу ефекти (еквалайзер, де-есер, компресор, ревер) і гучність відносно музики">${tr("Звести вокал")}</button><button class="btn primary sm" id="phr-comp" ${done ? "" : "disabled"} data-hint="Зберегти дублі в проєкт і зібрати з найкращого дубля кожної фрази одну партію">${tr("Зібрати найкращі дублі")}</button></div>`;
  const pick = (k) => {
    if (REC.cur) return;
    PHR.cur = k;
    const q = PHR.list[k];
    setLoop(Math.max(0, q.a - 0.25), q.b + 0.5, true);
    S.playBeat = Math.max(0, q.a - 0.25);
    if (typeof draw === "function") draw();
    renderPhraseTab(box);
  };
  $("#phr-prev", box).onclick = () => pick(PHR.cur - 1);
  $("#phr-next", box).onclick = () => pick(PHR.cur + 1);
  $$("[data-pi]", box).forEach((r) => r.onclick = (e) => { if (!e.target.closest("[data-ptk]")) pick(+r.dataset.pi); });
  $$("[data-ptk]", box).forEach((b) => b.onclick = (e) => {
    const tk = REC.takes.find((x) => x.id === b.dataset.ptk);
    if (!tk) return;
    if (e.shiftKey) {
      PHR.star[tk.phr] = PHR.star[tk.phr] === tk.id ? null : tk.id;
      renderPhraseTab(box);
    } else playTake(tk, true);
  });
  $("#phr-go", box).onclick = () => {
    if (REC.cur) {
      recStop();
      PHR.rec = null;
      return;
    }
    const q = PHR.list[PHR.cur];
    setLoop(Math.max(0, q.a - 0.25), q.b + 0.5, true);
    PHR.rec = PHR.cur;
    recStart();
  };
  $("#phr-re", box).onclick = () => { phrBuild(); renderPhraseTab(box); };
  $("#phr-comp", box).onclick = () => phrAssemble();
  $("#phr-mix", box).onclick = () => vocalAutoMix();
  $("#phr-coach", box).onclick = () => { const tk = phrBest(PHR.cur); if (tk && typeof openCoach === "function") openCoach(tk); };
}
async function phrAssemble() {
  const use = PHR.list.map((q, k) => ({ q, tk: phrBest(k) })).filter((x) => x.tk);
  if (!use.length) return;
  if (REC.takes.length < 2) {
    const tk = REC.takes[0];
    if (tk) await saveTake(tk, document.createElement("button"));
    return;
  }
  const res = await saveAllTakes();
  if (!res) return;
  const idOf = new Map(res.takes.map((tk, k) => [tk.id, res.ids[k]]));
  for (const x of use) {
    const id = idOf.get(x.tk.id);
    if (id) compSelect(id, Math.max(0, x.q.a - 0.25), x.q.b + 0.5);
  }
  setLoop(0, 0, false);
  toast(`${tr("Зібрано")} ${use.length} ${tr("фраз з найкращих дублів. Будь-який шматок можна замінити інструментом «Збірка» (B).")}`);
}
(function phrHook() {
  const stop = recStop;
  recStop = function() {
    stop();
    PHR.rec = null;
  };
  const mk = makeTake;
  makeTake = function(cur, endBeat) {
    const tk = mk(cur, endBeat);
    if (tk && PHR.rec != null) tk.phr = PHR.rec;
    return tk;
  };
})();
