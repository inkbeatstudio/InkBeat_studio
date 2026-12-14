"use strict";
const TASTE = { asked: new Set() };
function tasteRated() {
  try { return JSON.parse(localStorage.getItem("inkbeat.taste.rated") || "{}"); } catch (e) { return {}; }
}
function tasteAsk(pid) {
  if (!pid || TASTE.asked.has(pid) || tasteRated()[pid] != null) return;
  TASTE.asked.add(pid);
  let el = document.getElementById("taste-pill");
  if (el) el.remove();
  el = document.createElement("div");
  el.id = "taste-pill";
  el.className = "taste-pill";
  el.innerHTML = `<span>${tr("Як вам цей варіант?")}</span><button data-r="1" data-hint="Подобається: наступні композиції трохи частіше будуть схожими">👍</button><button data-r="-1" data-hint="Не подобається: схожі варіанти траплятимуться рідше">👎</button><button class="x" data-r="0">&times;</button>`;
  document.body.appendChild(el);
  el.querySelectorAll("[data-r]").forEach((b) => b.onclick = async () => {
    const r = +b.dataset.r;
    el.remove();
    if (!r) return;
    try {
      const j = await api.post(`/api/project/${pid}/taste`, { rating: r });
      if (j.error) throw new Error(j.error);
      const all = tasteRated();
      all[pid] = r;
      try { localStorage.setItem("inkbeat.taste.rated", JSON.stringify(all)); } catch (e) {}
      toast(j.need ? `${tr("Дякую! Ще")} ${j.need} ${tr("оцінки — і програма почне враховувати ваш смак.")}` : tr("Дякую! Програма врахує це під час наступних композицій."));
    } catch (e) { toast(e.message, true); }
  });
  setTimeout(() => { if (el.isConnected) el.remove(); }, 45000);
}
(function tasteHook() {
  const open = openProject;
  openProject = async function(pid) {
    const r = await open.apply(this, arguments);
    setTimeout(() => { if (S.pid === pid && S.mix && S.mix.arr) tasteAsk(pid); }, 4000);
    return r;
  };
})();
