"use strict";
const MAKER = { ways: [["phrases", "Живі фрази", "Гітари, піаніно та ритми, зіграні людьми: програма підганяє їх під темп і тональність і пише під них бас, ударні та будову. У проєкті все лежить нотами: будь-яку фразу можна порізати, змінити або замінити"], ["notes", "Проєкт із нот", "Програма одразу прописує всю пісню нотами й інструментами: без звукових доріжок і важких модулів. Баланс, тембр і паузи взято зі справжніх записів жанру"], ["live", "Живий запис", "Програма записує пісню живим звуком і розкладає запис на доріжки. Потрібні модулі ≈ 10 ГБ і кілька хвилин; звук окремих доріжок гірший, ніж усієї пісні"]] };
function makerWay() {
  return ["live", "notes"].includes(UIP.makeMode) && UIP.makeRev === 3 ? UIP.makeMode : "phrases";
}
function makerFits(req, url) {
  return makerWay() === "live" && url === "/api/arrange/generate" && !req.like && !req.pid && !req.composer && !req.idea && !HMJ.pick && !req.my_style;
}
async function makerNeed() {
  const o = await api.get("/api/make/options").catch(() => null);
  if (!o || o.ready) return o ? "live" : "notes";
  return new Promise((done) => {
    const gb = (n) => (n / 1e9).toFixed(1).replace(".", ",");
    const m = sgModal("maker-need", tr("Живий запис"), `<p>${tr("Щоб програма сама вигадувала й записувала живу музику, їй один раз потрібно завантажити безкоштовні модулі. Далі все працює без інтернету.")}</p>
      ${o.need.map((x) => `<p><b>${escapeHtml(tr(x.title))}</b> ≈ ${gb(x.size)} ${tr("ГБ")} <span data-mk="${x.key}" class="muted small"></span></p>`).join("")}
      <p class="muted small">${tr("Під час створення потрібно близько 4 ГБ вільної пам'яті: закрийте браузер та інші програми.")}</p>
      <div class="row-end"><button class="btn ghost" id="mk-notes">${tr("Створити проєкт із нот")}</button><button class="btn primary" id="mk-get">${tr("Завантажити")}</button></div>`);
    let ended = false;
    const end = (x) => { if (!ended) { ended = true; m.hidden = true; done(x); } };
    $("#mk-notes", m).onclick = () => end("notes");
    const close = $("[data-close],.modal-x,.x", m);
    if (close) close.addEventListener("click", () => end(null));
    $("#mk-get", m).onclick = async () => {
      $("#mk-get", m).disabled = true;
      for (const x of o.need) {
        const box = $(`[data-mk="${x.key}"]`, m);
        const r = x.running ? {} : await api.post(`/api/modules/extra/${x.key}/install`, {}).catch((e) => ({ error: e.message }));
        if (r.error) { box.textContent = r.error; $("#mk-get", m).disabled = false; return; }
        for (;;) {
          await new Promise((z) => setTimeout(z, 1500));
          if (ended) return;
          const s = await api.get("/api/make/options").catch(() => null);
          if (!s) continue;
          const now = s.need.find((y) => y.key === x.key);
          if (!now) { box.textContent = tr("Готово"); break; }
          box.textContent = now.error || `${Math.round((now.progress || 0) * 100)}%`;
          if (now.error && !now.running) { $("#mk-get", m).disabled = false; return; }
        }
      }
      end("live");
    };
  });
}
function makerDraw() {
  const go = $("#hm .hm-go");
  if (!go) return;
  let box = $("#mk-way");
  if (!box) {
    box = document.createElement("div");
    box.id = "mk-way";
    go.before(box);
  }
  box.innerHTML = `<div class="seg">${MAKER.ways.map(([k, n, h]) => `<button data-mw="${k}" class="${makerWay() === k ? "active" : ""}" data-hint="${escapeHtml(tr(h))}">${escapeHtml(tr(n))}</button>`).join("")}</div><p class="muted small">${escapeHtml(tr(MAKER.ways.find((x) => x[0] === makerWay())[2]))}</p>`;
  $$("[data-mw]", box).forEach((b) => b.onclick = (e) => { e.stopPropagation(); UIP.makeMode = b.dataset.mw; UIP.makeRev = 3; saveUI(); makerDraw(); });
  const live = makerWay() !== "notes";
  for (const x of [$("#hm-modes"), ($("#hm-living") || {}).parentElement, ($("#hm-ideas") || {}).parentElement]) if (x) x.hidden = live;
}
(function makerInit() {
  const bind = homeBindInst;
  homeBindInst = function() { bind(); makerDraw(); };
  addEventListener("load", () => setTimeout(makerDraw, 0));
  const open = arrOpen;
  arrOpen = async function(pid, m, st, name) {
    if (!HMJ.last || HMJ.last.pid !== pid || !HMJ.last.info || !HMJ.last.info.live) return open.apply(this, arguments);
    if (m) m.hidden = true;
    prepStep("sounds", 0, "Відкриваю проєкт…");
    await openProject(pid);
    prepStep("ready", 1, "Готово");
    prepClose();
  };
})();
