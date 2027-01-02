"use strict";
const IDEA_KIND = { main: "Як у жанрі", drive: "Потужніший", deep: "Глибший і спокійніший" };
const IDEA = { job: null, stop: false, audio: null, playing: -1 };
function ideasOn() { return UIP.ideas !== false; }
function ideasFit(req, url) {
  return ideasOn() && !(typeof makerWay === "function" && makerWay() !== "notes") && url === "/api/arrange/generate" && !req.pid && !req.composer && !(req.like && typeof LIKE !== "undefined" && LIKE.file) && req.seed == null;
}
function ideasHush() {
  if (IDEA.audio) { IDEA.audio.pause(); IDEA.audio.removeAttribute("src"); IDEA.audio = null; }
  IDEA.playing = -1;
  $$("#ideas-modal [data-play]").forEach((b) => { b.textContent = "▶"; b.setAttribute("aria-label", tr("Слухати")); b.closest(".idea").classList.remove("on"); });
}
function ideasPlay(i, file) {
  const same = IDEA.playing === i;
  ideasHush();
  if (same) return;
  const a = new Audio(`/api/song/file/${encodeURIComponent(file)}`), b = $(`#ideas-modal [data-play="${i}"]`);
  IDEA.audio = a;
  IDEA.playing = i;
  b.textContent = "❚❚";
  b.setAttribute("aria-label", tr("Пауза"));
  b.closest(".idea").classList.add("on");
  a.ontimeupdate = () => { const l = $(".idea-line i", b.closest(".idea")); if (l && a.duration) l.style.width = 100 * a.currentTime / a.duration + "%"; };
  a.onended = ideasHush;
  a.play().catch((e) => { ideasHush(); toast(e.message, true); });
}
function ideasAsk(req) {
  return new Promise((done) => {
    const m = careModalBox("ideas-modal", tr("Виберіть приспів"), `<p class="muted" id="ideas-tip">${escapeHtml(tr("Програма складе три різні приспіви. Послухайте й виберіть найкращий: з нього вийде вся пісня. Програма запам'ятає ваш вибір і наступного разу складе ближче до вашого смаку."))}</p>
      <div class="hm-bar" id="ideas-bar"><i></i></div><p class="small" id="ideas-st" aria-live="polite"></p>
      <div class="ideas" id="ideas-list"></div>
      <div class="row-end"><button class="btn ghost" id="ideas-skip">${escapeHtml(tr("Скласти без вибору"))}</button><button class="btn" id="ideas-more" disabled>${escapeHtml(tr("Ще три"))}</button></div>`);
    let over = false;
    const end = (v) => {
      if (over) return;
      over = true;
      IDEA.stop = true;
      if (IDEA.job) api.post(`/api/process/${IDEA.job}/cancel`, {}).catch(() => {});
      ideasHush();
      m.hidden = true;
      done(v);
    };
    m.onclick = (e) => { if (e.target.dataset.k === "x") end(null); };
    m.onkeydown = (e) => { if (e.key === "Escape") { e.stopPropagation(); end(null); } };
    const bar = $("#ideas-bar", m), st = $("#ideas-st", m), list = $("#ideas-list", m), more = $("#ideas-more", m), skip = $("#ideas-skip", m);
    const make = async () => {
      ideasHush();
      more.disabled = true;
      bar.hidden = st.hidden = false;
      list.innerHTML = "";
      IDEA.stop = false;
      try {
        const r = await sgJob("/api/arrange/ideas", { ...req, count: 3 }, (f, j) => { $("i", bar).style.width = Math.round(Math.max(0.03, f) * 100) + "%"; st.textContent = tr(j.stage || "Складаю варіанти…"); }, (id) => { IDEA.job = id; });
        IDEA.job = null;
        if (over) return;
        bar.hidden = st.hidden = true;
        list.innerHTML = r.ideas.map((x, i) => `<div class="idea"><button class="btn" data-play="${i}" aria-label="${escapeHtml(tr("Слухати"))}">▶</button>
          <div class="idea-t"><b>${escapeHtml(tr(IDEA_KIND[x.flavor] || "Приспів"))}</b> <span class="muted small">${escapeHtml(tr(x.genre))} · ${x.bpm} BPM · ${escapeHtml(x.key)}</span>
          <div class="small">${escapeHtml([x.chords, x.lead].filter(Boolean).map(tr).join(" · "))}</div><div class="idea-line"><i></i></div></div>
          <button class="btn primary" data-take="${i}">${escapeHtml(tr("Обрати"))}</button></div>`).join("");
        $$("[data-play]", list).forEach((b) => { b.onclick = () => ideasPlay(+b.dataset.play, r.ideas[+b.dataset.play].file); });
        $$("[data-take]", list).forEach((b) => { b.onclick = () => {
          const x = r.ideas[+b.dataset.take];
          api.post("/api/arrange/ideas/pick", { seed: x.seed, others: r.ideas.filter((y) => y !== x).map((y) => y.seed) }).catch(() => {});
          end({ seed: x.seed, flavor: x.flavor, shift: x.shift, exact: true, idea: true });
        }; });
        more.disabled = false;
        $("[data-play]", list).focus();
      } catch (e) {
        IDEA.job = null;
        if (over) return;
        console.warn(e);
        toast(tr("Не вдалося підготувати приспіви для вибору, складаю пісню одразу."), true);
        end({});
      }
    };
    more.onclick = make;
    skip.onclick = () => end({});
    make();
  });
}
(function ideasInit() {
  const run = homeRunArrange;
  homeRunArrange = async function(req, url = "/api/arrange/generate") {
    if (HMJ.job || HMJ.asking) return HMJ.asking ? undefined : run(req, url);
    HMJ.pick = null;
    if (ideasFit(req, url)) {
      HMJ.asking = true;
      let got = null;
      try { got = await ideasAsk(req); } finally { HMJ.asking = false; }
      if (!got) return;
      HMJ.pick = got.seed != null ? got : null;
    }
    return run(req, url);
  };
  const place = () => {
    const go = $("#hm .hm-go");
    if (!go || $("#hm-ideas")) return;
    const l = document.createElement("label");
    l.className = "chk hm-ideas";
    l.dataset.hint = tr("Спершу програма складе три короткі приспіви. Ви послухаєте, виберете найкращий, і лише тоді вона напише всю пісню");
    l.innerHTML = `<input type="checkbox" id="hm-ideas" ${ideasOn() ? "checked" : ""}> ${escapeHtml(tr("Спершу дати три приспіви на вибір"))}`;
    go.after(l);
    $("input", l).onchange = (e) => { UIP.ideas = e.target.checked; saveUI(); };
  };
  const bind = homeBindInst;
  homeBindInst = function() { bind(); place(); };
  addEventListener("load", () => setTimeout(place, 0));
})();
