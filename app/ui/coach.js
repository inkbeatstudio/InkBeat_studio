"use strict";
function coachStats(tk) {
  const g = typeof guideTrack === "function" ? guideTrack() : null;
  if (!g || !tk.trace || tk.trace.length < 30) return null;
  const notes = arranged(g).slice().sort((a, b) => a[0] - b[0]);
  const per = new Map(), devs = [];
  let voiced = 0, inside = 0;
  for (const [b, f] of tk.trace) {
    const n = guideNoteAt(b);
    if (!n) continue;
    inside++;
    if (f == null) continue;
    voiced++;
    const d = (((f - n[2]) % 12) + 18) % 12 - 6;
    devs.push({ d, p: n[2] });
    const k = n[0] + ":" + n[2];
    if (!per.has(k)) per.set(k, { n, ds: [], first: null });
    const e = per.get(k);
    e.ds.push(d);
    if (e.first == null && Math.abs(d) < 0.5) e.first = b - n[0];
  }
  if (devs.length < 20) return null;
  const mean = (xs) => xs.reduce((a, x) => a + x, 0) / Math.max(1, xs.length);
  const cents = devs.map((x) => x.d * 100);
  const inTune = cents.filter((c) => Math.abs(c) <= 30).length / cents.length;
  const close = cents.filter((c) => Math.abs(c) <= 50).length / cents.length;
  const bias = mean(cents.filter((c) => Math.abs(c) <= 100));
  const ps = devs.map((x) => x.p).sort((a, b) => a - b), med = ps[Math.floor(ps.length / 2)];
  const hiBias = mean(devs.filter((x) => x.p > med && Math.abs(x.d) <= 1).map((x) => x.d * 100));
  const loBias = mean(devs.filter((x) => x.p <= med && Math.abs(x.d) <= 1).map((x) => x.d * 100));
  const P = period();
  const lags = [...per.values()].filter((e) => e.first != null && e.n[1] >= 0.4).map((e) => e.first * P * 1000);
  const lag = lags.length >= 4 ? lags.slice().sort((a, b) => a - b)[Math.floor(lags.length / 2)] : null;
  const worst = [...per.values()].filter((e) => e.ds.length >= 6).map((e) => ({ p: e.n[2], b: e.n[0], dev: mean(e.ds.map((d) => Math.abs(d) * 100)), bias: mean(e.ds.map((d) => d * 100)) }))
    .sort((a, b) => b.dev - a.dev).slice(0, 3).filter((x) => x.dev > 40);
  const used = notes.filter((n) => tk.trace.length && n[0] >= tk.trace[0][0] - 0.1 && n[0] <= tk.trace[tk.trace.length - 1][0]);
  return { inTune, close, bias, hiBias, loBias, lag, worst, coverage: voiced / Math.max(1, inside), notes: used.length };
}
function coachTips(s) {
  const t = [];
  if (s.inTune >= 0.8) t.push(tr("Інтонація впевнена: більшість звуку точно в нотах."));
  else if (s.close >= 0.75) t.push(tr("Ноти правильні, але часто не «в центрі». Потягніть кожну довгу ноту під тюнер у вкладці «Запис», поки стрілка не стоятиме в зеленій зоні."));
  else t.push(tr("Мелодія ще не сіла. Спершу проспівайте фразу кілька разів разом з мелодією-орієнтиром у навушниках, а потім записуйте."));
  if (s.bias > 15) t.push(tr("Загалом ви трохи завищуєте. Співайте м'якше, без натиску на кінцях фраз."));
  else if (s.bias < -15) t.push(tr("Загалом ви трохи занижуєте. Допомагає більше опори на видиху і «світліший» звук, ніби усміхаєтеся."));
  if (s.hiBias < -20 && s.hiBias < s.loBias - 15) t.push(tr("На високих нотах звук провисає донизу. Не тягніться горлом — краще трохи гучніше й на опорі; можна тимчасово перенести мелодію нижче («Тональність»)."));
  if (s.loBias < -25 && s.loBias < s.hiBias - 15) t.push(tr("Низькі ноти звучать нижче, ніж треба. Можливо, мелодія лежить низько для вашого голосу — спробуйте підняти тональність."));
  if (s.lag != null && s.lag > 90) t.push(`${tr("Ви влучаєте в ноту в середньому через")} ${Math.round(s.lag)} ${tr("мс після її початку. Уявляйте ноту заздалегідь і починайте склад точно на долю — увімкніть метроном.")}`);
  if (s.coverage < 0.6) t.push(tr("Частину фрази програма не почула голосу: можливо, запис тихий або є паузи там, де мелодія звучить. Додайте «Вхід» або співайте ближче до мікрофона."));
  return t;
}
function openCoach(tk) {
  const s = coachStats(tk);
  const nm = (p) => NOTE_NAMES[(p % 12 + 12) % 12] + (Math.floor(p / 12) - 1);
  const pct = (x) => Math.round(x * 100) + "%";
  const sgn = (x) => (x > 0 ? "+" : "") + Math.round(x);
  const body = !s ? `<p>${tr("Для розбору потрібна мелодія-орієнтир (оригінальний вокал або мелодія під ваш текст) і щонайменше кілька секунд співу в дублі.")}</p>`
    : `<div class="coach-grid">
        <div><b>${pct(s.inTune)}</b><span class="muted small">${tr("точно в нотах (±30 центів)")}</span></div>
        <div><b>${pct(s.close)}</b><span class="muted small">${tr("близько (±50 центів)")}</span></div>
        <div><b>${sgn(s.bias)} ${tr("ц")}</b><span class="muted small">${tr("загальний зсув: + вище, − нижче")}</span></div>
        <div><b>${s.lag == null ? "—" : Math.round(s.lag) + " " + tr("мс")}</b><span class="muted small">${tr("запізнення входу в ноту")}</span></div>
      </div>
      ${s.worst.length ? `<p class="small"><b>${tr("Найважчі ноти")}:</b> ${s.worst.map((w) => `${nm(w.p)} (${tr("такт")} ${Math.floor(w.b / S.B.timing.bpb) + 1}, ${w.bias > 0 ? tr("вище") : tr("нижче")} ${tr("в середньому на")} ${Math.round(w.dev)} ${tr("ц")})`).join("; ")}</p>` : ""}
      <ul class="coach-tips">${coachTips(s).map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
      <p class="muted small">${tr("Розбір за висотою голосу під час запису. Це підказка для тренування, а не оцінка таланту: тембр, емоцію й подачу програма не оцінює.")}</p>`;
  sgModal("coach-modal", `${tr("Вокальний тренер")}: ${tr("дубль")} ${tk.n}`, body);
}
(function coachHook() {
  const onp = recOnPitch;
  recOnPitch = function(d) {
    onp(d);
    const cur = REC.cur;
    if (!cur || !S.B || !S.playing || !S.audio) return;
    const P = period(), lag = ((recOpts().latency || 0) + 35) / 1e3, b = curBeat() - lag / P;
    if (b < cur.punch) return;
    (cur._tr || (cur._tr = [])).push([b, d.f == null ? null : d.f]);
    if (cur._tr.length > 2e4) cur._tr.splice(0, 5e3);
  };
  const mk = makeTake;
  makeTake = function(cur, endBeat) {
    const tk = mk(cur, endBeat);
    if (tk && cur && cur._tr) tk.trace = cur._tr.filter((x) => endBeat == null || x[0] <= endBeat);
    return tk;
  };
  const rt = renderTakes;
  renderTakes = function() {
    rt();
    const box = $("#rec-takes");
    if (!box) return;
    const rows = box.querySelectorAll(".take");
    REC.takes.forEach((tk, i) => {
      const row = rows[i];
      if (!row || !tk.trace || row.querySelector("[data-coach]")) return;
      const b = document.createElement("button");
      b.className = "btn ghost sm";
      b.dataset.coach = tk.id;
      b.dataset.hint = tr("Розбір дубля: де ви влучаєте в ноти, куди зсувається голос і що потренувати");
      b.textContent = tr("Розбір");
      b.onclick = () => openCoach(tk);
      const x = row.querySelector(".x");
      row.insertBefore(b, x);
    });
  };
})();
