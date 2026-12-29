"use strict";
const DUEL = { now: null, next: null, job: null, audio: null, on: -1, busy: false, run: 0 };
function duelHush() {
  if (DUEL.audio) { DUEL.audio.pause(); DUEL.audio.removeAttribute("src"); DUEL.audio = null; }
  DUEL.on = -1;
  $$("#duel-modal .duel-b").forEach((b) => { b.classList.remove("on"); $("[data-play]", b).textContent = "▶"; });
}
function duelPlay(i) {
  const same = DUEL.on === i, d = DUEL.now;
  duelHush();
  if (same || !d) return;
  const box = $$("#duel-modal .duel-b")[i], a = new Audio(`/api/song/file/${encodeURIComponent(d.pair[i].file)}`);
  DUEL.audio = a;
  DUEL.on = i;
  box.classList.add("on");
  $("[data-play]", box).textContent = "❚❚";
  a.ontimeupdate = () => { const l = $(".idea-line i", box); if (l && a.duration) l.style.width = 100 * a.currentTime / a.duration + "%"; };
  a.onended = () => {
    d.heard = (d.heard || 0) | (1 << i);
    duelHush();
    if (d === DUEL.now && d.heard !== 3) duelPlay(1 - i);
  };
  a.play().catch((e) => { duelHush(); toast(e.message, true); });
}
function duelFetch(genre, say) {
  const run = DUEL.run;
  let mine = null;
  return sgJob("/api/arrange/duel", { genre }, (f, j) => { if (say) say(f, j); }, (id) => { mine = id; if (run === DUEL.run) DUEL.job = id; else api.post(`/api/process/${id}/cancel`, {}).catch(() => {}); }).finally(() => { if (run === DUEL.run && DUEL.job === mine) DUEL.job = null; });
}
function duelWords(st) {
  if (!st.n) return tr("Виберіть кращий із двох. Після 8 виборів програма почне враховувати ваш смак, а після 100 знатиме його добре.");
  const hit = st.hit ? ` ${tr("Програма вже вгадує ваш вибір у")} ${st.hit}% ${tr("випадків")}.` : "";
  return `${tr("Зроблено виборів")}: ${st.n}.${st.need ? ` ${tr("До початку врахування залишилося")}: ${st.need}.` : ` ${tr("Нові пісні вже складаються з урахуванням вашого смаку.")}`}${hit}`;
}
async function openDuel() {
  let st;
  try { st = await api.get("/api/arrange/liking"); } catch (e) { return toast(e.message, true); }
  const m = careModalBox("duel-modal", tr("Навчити слух"), `<p class="muted" id="duel-st" aria-live="polite"></p>
    <div class="arr-row"><label>${escapeHtml(tr("Жанр"))}<select id="duel-g"><option value="">${escapeHtml(tr("Різні, частіше ті, що я люблю"))}</option>${st.all.map((g) => `<option value="${escapeHtml(g.id)}" ${UIP.duelGenre === g.id ? "selected" : ""}>${escapeHtml(tr(g.name))}</option>`).join("")}</select></label></div>
    <div class="hm-bar" id="duel-bar"><i></i></div><p class="small" id="duel-msg" aria-live="polite"></p>
    <div id="duel-box" hidden><p class="small muted" id="duel-what"></p>
      <div class="duel">${[0, 1].map((i) => `<div class="duel-b"><button class="btn" data-play="${i}" aria-label="${escapeHtml(tr("Слухати"))} ${i + 1}">▶</button><b>${escapeHtml(tr(i ? "Другий" : "Перший"))}</b><div class="idea-line"><i></i></div><button class="btn primary" data-win="${i}">${escapeHtml(tr("Цей кращий"))}</button></div>`).join("")}</div>
      <div class="row-end"><button class="btn ghost" id="duel-skip">${escapeHtml(tr("Не можу вибрати"))}</button></div></div>
    <details><summary class="small">${escapeHtml(tr("Налаштування"))}</summary><label class="chk"><input type="checkbox" id="duel-on" ${st.on ? "checked" : ""}> ${escapeHtml(tr("Враховувати мій смак під час створення"))}</label><button class="btn ghost sm" id="duel-reset">${escapeHtml(tr("Забути всі вибори"))}</button></details>`);
  const box = $("#duel-box", m), bar = $("#duel-bar", m), msg = $("#duel-msg", m), gs = $("#duel-g", m), info = () => { $("#duel-st", m).textContent = duelWords(st); };
  const run = ++DUEL.run, live = () => run === DUEL.run && !m.hidden && m.isConnected;
  const stop = () => {
    if (run !== DUEL.run) return;
    DUEL.run++;
    if (DUEL.job) api.post(`/api/process/${DUEL.job}/cancel`, {}).catch(() => {});
    DUEL.job = DUEL.next = DUEL.now = null;
    duelHush();
  };
  new MutationObserver((_, o) => { if (m.hidden) { o.disconnect(); stop(); } }).observe(m, { attributes: true, attributeFilter: ["hidden"] });
  const ahead = () => { const g = gs.value, p = duelFetch(g); p.catch(() => {}); DUEL.next = { g, p }; };
  const show = async () => {
    duelHush();
    DUEL.now = null;
    box.hidden = true;
    bar.hidden = msg.hidden = false;
    $("i", bar).style.width = "3%";
    msg.textContent = tr("Готую два приспіви…");
    try {
      let n = DUEL.next;
      DUEL.next = null;
      if (n && n.g !== gs.value) { if (DUEL.job) api.post(`/api/process/${DUEL.job}/cancel`, {}).catch(() => {}); n = null; }
      if (!live()) return;
      const d = await (n ? n.p : duelFetch(gs.value, (f) => { $("i", bar).style.width = Math.round(Math.max(3, f * 100)) + "%"; }));
      if (!live()) return;
      DUEL.now = d;
      box.hidden = false;
      bar.hidden = msg.hidden = true;
      $("#duel-what", m).textContent = `${tr(d.genre)} · ${d.bpm} BPM. ${tr(d.same ? "Відрізняється лише мелодія." : "Відрізняється все: мелодія, акорди, ритм.")}`;
      $$(".idea-line i", box).forEach((x) => { x.style.width = 0; });
      $$("[data-win]", box).forEach((b) => { b.disabled = false; });
      duelPlay(0);
      ahead();
    } catch (e) {
      if (!live()) return;
      bar.hidden = true;
      msg.innerHTML = `${escapeHtml(tr(e.message))} <button class="btn sm" id="duel-again">${escapeHtml(tr("Спробувати ще раз"))}</button>`;
      $("#duel-again", m).onclick = show;
    }
  };
  const pick = async (win) => {
    const d = DUEL.now;
    if (!d) return;
    DUEL.now = null;
    duelHush();
    $$("[data-win]", box).forEach((b) => { b.disabled = true; });
    const r = await api.post("/api/arrange/duel/pick", { id: d.id, win }).catch((e) => ({ error: e.message }));
    if (!live()) return;
    if (r.error) toast(tr(r.error), true);
    else st = { ...st, ...r, genres: st.genres };
    info();
    show();
  };
  $$("[data-play]", m).forEach((b) => { b.onclick = () => duelPlay(+b.dataset.play); });
  $$("[data-win]", m).forEach((b) => { b.onclick = () => pick(+b.dataset.win); });
  $("#duel-skip", m).onclick = () => pick(null);
  gs.onchange = () => { UIP.duelGenre = gs.value; saveUI(); if (DUEL.now) show(); };
  $("#duel-on", m).onchange = async (e) => { const r = await api.post("/api/arrange/liking", { on: e.target.checked }).catch((x) => ({ error: x.message })); if (r.error) toast(tr(r.error), true); };
  $("#duel-reset", m).onclick = async () => { const r = await api.post("/api/arrange/liking", { reset: true }).catch((x) => ({ error: x.message })); if (r.error) return toast(tr(r.error), true); st = r; info(); toast(tr("Вибори забуто.")); };
  info();
  show();
}
