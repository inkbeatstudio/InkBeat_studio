"use strict";
function regText(r) {
  if (!r.on) return tr("Вимкнено: програма нічого не надсилає і порівнює мелодії лише на цьому комп'ютері.");
  const net = r.online === false ? tr("Зараз немає зв'язку, відбитки чекають у черзі й підуть самі.") : r.online ? tr("Зв'язок є.") : tr("Перевіряю зв'язок…");
  return [net, `${tr("Надіслано")}: ${r.sent}. ${tr("У черзі")}: ${r.waiting}.`, r.songs != null ? `${tr("Усього мелодій у базі")}: ${r.songs}.` : ""].filter(Boolean).join(" ");
}
async function regBox(box) {
  const r = await api.get("/api/registry").catch(() => null);
  if (!r || !r.ready || !box.isConnected) return;
  const row = document.createElement("div");
  row.className = "set-sec";
  row.innerHTML = `${setHead("Спільна база мелодій", "Щоб у різних людей не повторювалися однакові мелодії.")}
    <label class="check"><input type="checkbox" id="reg-on" ${r.on ? "checked" : ""}> ${escapeHtml(tr("Порівнювати нові мелодії зі спільною базою"))}</label>
    <p class="muted small">${escapeHtml(tr("На сервер ідуть лише числові відбитки мелодії та випадковий номер встановлення. Ноти, звук, тексти й назви не надсилаються."))}</p>
    <p class="muted small" id="reg-st">${escapeHtml(regText(r))}</p>
    <div class="row"><button class="btn sm ghost" id="reg-sync">${escapeHtml(tr("Надіслати чергу зараз"))}</button><button class="btn sm ghost" id="reg-forget">${escapeHtml(tr("Видалити мої відбитки з бази"))}</button></div>`;
  box.appendChild(row);
  const act = async (body, ok) => {
    const x = await api.post("/api/registry", body).catch((e) => ({ error: e.message }));
    if (x.error) return toast(tr(x.error), true);
    $("#reg-st", row).textContent = regText(x);
    if (ok) toast(tr(ok));
  };
  for (let k = 0, x = r; x.on && x.online == null && k < 8; k++) {
    setTimeout(async () => {
      const el = $("#reg-st", row);
      if (!el || !row.isConnected || el.dataset.ok) return;
      const n = await api.get("/api/registry").catch(() => null);
      if (n && (n.online != null || !n.on)) { el.dataset.ok = "1"; el.textContent = regText(n); }
    }, 1000 * (k + 1));
  }
  $("#reg-on", row).onchange = (e) => act({ on: e.target.checked });
  $("#reg-sync", row).onclick = () => act({ sync: true });
  $("#reg-forget", row).onclick = () => act({ forget: true }, "Ваші відбитки видалено зі спільної бази.");
}
async function regLate() {
  const r = await api.get("/api/registry").catch(() => null);
  if (!r || !r.ready) return;
  if (r.on && !UIP.regTold) {
    UIP.regTold = true;
    saveUI();
    toast(tr("Нові мелодії порівнюються зі спільною базою, щоб не повторювалися в різних людей. Надсилаються лише числові відбитки. Вимкнути можна в «Налаштування» → «Інтерфейс»."));
  }
  if (!r.late.length) return;
  const names = r.late.map((x) => `«${x.title || tr("Без назви")}»`).join(", ");
  toast(`${tr("Поки не було інтернету, хтось уже створив схожу мелодію")}: ${names}. ${tr("Змініть кілька нот або створіть інший варіант мелодії.")}`, true);
  api.post("/api/registry", { seen: true }).catch(() => {});
}
(function regInit() {
  if (typeof setUi === "function") {
    const _ui = setUi;
    setUi = function(box) { _ui(box); regBox(box); };
  }
  setTimeout(regLate, 9000);
  setInterval(regLate, 300000);
})();
