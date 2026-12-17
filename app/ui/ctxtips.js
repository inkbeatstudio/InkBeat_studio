"use strict";
const CTX_TIPS = {
  notes: ["Редактор нот", "Подвійний клік або «Олівець» — нова нота, перетягування — зсунути, край ноти — довжина. Ctrl+C / Ctrl+V копіюють, стрілки зсувають, Q вирівнює по сітці. Смуга внизу — гучність кожної ноти. Правий клік по ноті — більше дій."],
  fx: ["Ефекти доріжки", "Ефекти звучать згори вниз. Порядок змінюється перетягуванням, правий клік по ефекту — вимкнути, копіювати чи видалити. Кнопка «?» біля назви пояснює, що робить ефект."],
  inst: ["Звук доріжки", "Тут вибирають, чим грають ноти: синтезатор, записаний інструмент із пакетів або набір ударних. Зміна звуку не змінює самих нот, тож можна сміливо пробувати."],
  mixer: ["Мікшер", "Повзунок — гучність, коло над ним — панорама (ліво/право), M вимикає канал, S залишає тільки його. «Ревер» і «Дилей» — скільки звуку йде на спільні ефекти простору. Правий клік по каналу — більше дій."],
  launchpad: ["Лончпад", "Кожен пад — звук або луп. Натискайте пади мишею чи клавішами, а кнопка запису збереже вашу гру як доріжку проєкту."],
};
function ctxTipsOn() {
  if (UIP.ctxTips === false) return false;
  return typeof tipsOn === "function" ? tipsOn() : true;
}
function ctxTip(key) {
  const t = CTX_TIPS[key];
  if (!t || !ctxTipsOn()) return;
  const seen = UIP.seenTips || (UIP.seenTips = []);
  if (seen.includes(key) || document.getElementById("ctx-tip")) return;
  seen.push(key);
  saveUI();
  const el = document.createElement("div");
  el.id = "ctx-tip";
  el.className = "ctx-tip";
  el.setAttribute("role", "status");
  el.innerHTML = `<b>${escapeHtml(tr(t[0]))}</b><p>${escapeHtml(tr(t[1]))}</p><div class="ctx-tip-act"><button class="btn sm primary" data-ct="ok">${escapeHtml(tr("Зрозуміло"))}</button><button class="btn ghost sm" data-ct="off">${escapeHtml(tr("Більше не підказувати"))}</button></div>`;
  document.body.appendChild(el);
  el.addEventListener("click", (e) => {
    const b = e.target.closest("[data-ct]");
    if (!b) return;
    if (b.dataset.ct === "off") {
      UIP.ctxTips = false;
      saveUI();
      toast(tr("Підказки при першому відкритті вимкнено. Повернути: «Вигляд» → «Підказки при першому відкритті»."));
    }
    el.remove();
  });
  setTimeout(() => { if (el.isConnected) el.remove(); }, 30000);
}
(function ctxTipsInit() {
  const wrap = (name, key) => {
    const f = window[name];
    if (typeof f !== "function") return;
    window[name] = function () {
      const r = f.apply(this, arguments);
      try { ctxTip(key); } catch (e) {}
      return r;
    };
  };
  wrap("renderNotesTab", "notes");
  wrap("renderFxTab", "fx");
  wrap("renderInstTab", "inst");
  wrap("renderMixerDock", "mixer");
  wrap("openLaunchpad", "launchpad");
  if (typeof MENUS !== "undefined" && MENUS["Вигляд"]) {
    const v = MENUS["Вигляд"];
    MENUS["Вигляд"] = () => v().concat([[(UIP.ctxTips !== false ? "✓ " : "") + tr("Підказки при першому відкритті"), () => {
      UIP.ctxTips = UIP.ctxTips === false;
      if (UIP.ctxTips) UIP.seenTips = [];
      saveUI();
    }]]);
  }
})();
