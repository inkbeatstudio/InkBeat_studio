"use strict";
const MENU_SHORT = {
  "Файл": ["Створити музику", "Новий проєкт з нуля", "Відкрити пісню з диска", "Проєкти", null, "Експорт", "Обкладинка", "Відеостудія: відео для TikTok, YouTube", null, "Зберегти знімок / Історія", "Зберегти копію проєкту", "Експортувати проєкт в архів (.zip)", "Імпортувати проєкт з архіву", "Центр відновлення"],
  "Вигляд": ["Мікшер і ефекти", "Бічна панель", null, "Розкладка: Стандарт", "Розкладка: Ноти + мікшер", "Розкладка: Запис вокалу", "Повернути всі вікна на місце", null, "Тема, кольори, щільність", "Language", "Мова", "Масштаб", null, "Режим:", "Сценарій пісні", "Поради під час роботи", "Правки словами"],
  "Інструменти": ["Змінити словами", "Додати доріжку", "Браузер звуків", null, "Додати партії за акордами", "Переписати партії", "Співавтор: нова мелодія приспіву", "Гармонія: конструктор акордів", "Темп і тональність", null, "Запис вокалу", "Автозведення вокалу", "Майстерня тексту", null, "Прослухати й покращити", "Помічник зведення", "Мастеринг одним кліком", null, "Лончпад", "Бітбокс-студія"],
};
function menuName(x) {
  return x && x[0] ? String(x[0]).replace(/^✓ /, "").replace(/\s{2,}\(.*\)$/, "").replace(/…$/, "").trim() : "";
}
function menuShort(k, all) {
  const want = MENU_SHORT[k];
  if (!want || homeLevel() === "pro") return k === "Інструменти" ? all.concat([null, [tr("Усі інструменти…"), openAllTools]]) : all;
  const out = [];
  for (const w of want) {
    if (w === null) { if (out.length && out[out.length - 1]) out.push(null); continue; }
    const t = tr(w);
    for (const x of all) {
      const n = menuName(x);
      if (n && !out.includes(x) && (n === w || n === t || (n.startsWith(w) || n.startsWith(t)) && !all.some((y) => menuName(y) === w || menuName(y) === t))) { out.push(x); if (!/:$/.test(w)) break; }
    }
  }
  while (out.length && !out[out.length - 1]) out.pop();
  return out.concat([null, [tr("Усі інструменти…"), openAllTools]]);
}
const TOOL_GROUPS = [
  ["Голос і текст", /вокал|голос|караоке|субтитр|тексту|текст пісні|співа/i],
  ["Зведення й майстеринг", /зведен|мастеринг|майстеринг|мікс|пульт|eq |відшліф|покращити|порадник|експертиз|vst/i],
  ["Ударні й ритм", /ударн|барабан|грув|секвенсор|брейк|темпу/i],
  ["Живе виконання", /лончпад|бітбокс|сцен|midi|клавіатур|виступ/i],
  ["Навчання", /вчитель|тренуван|таби|партитур|навчан|урок/i],
  ["Звуки", /браузер|пакет|паки|пошук звуків|ресемпл|семпл/i],
  ["Створення й ноти", /./],
];
const TOOL_ORDER = ["Створення й ноти", "Голос і текст", "Ударні й ритм", "Зведення й майстеринг", "Звуки", "Живе виконання", "Навчання", "Файл", "Правка", "Вигляд", "Налаштування", "Довідка"];
function allTools() {
  const map = new Map(TOOL_ORDER.map((k) => [k, []])), seen = new Set();
  for (const k of Object.keys(MENUS)) {
    let items = [];
    try { items = MENUS[k]() || []; } catch (e) { items = []; }
    for (const x of items) {
      const n = menuName(x);
      if (!n || typeof x[1] !== "function" || seen.has(n)) continue;
      seen.add(n);
      const g = k === "Інструменти" ? TOOL_GROUPS.find((t) => t[1].test(n))[0] : k;
      if (!map.has(g)) map.set(g, []);
      map.get(g).push({ n: menuName([tr(String(x[0]))]), run: x[1] });
    }
  }
  return map;
}
function openAllTools() {
  const map = allTools(), flat = [];
  const m = careModalBox("tools-modal", tr("Усі інструменти"), `<input type="text" id="tl-q" placeholder="${escapeHtml(tr("Що потрібно зробити?"))}" aria-label="${escapeHtml(tr("Пошук"))}"><div id="tl-list" class="tl-list"></div>`);
  m.classList.add("tl");
  $(".modal-card", m).style.width = "min(1080px,96vw)";
  const list = $("#tl-list", m), q = $("#tl-q", m);
  list.innerHTML = [...map].filter(([, v]) => v.length).map(([g, v]) => `<section><h4>${escapeHtml(tr(g))}</h4>${v.map((x) => `<button class="tl-i" data-i="${flat.push(x) - 1}" data-notr>${escapeHtml(x.n)}</button>`).join("")}</section>`).join("") + `<p class="muted" id="tl-none" hidden>${escapeHtml(tr("Нічого не знайдено. Спробуйте інше слово."))}</p>`;
  const filter = () => {
    const w = ckNorm(q.value).split(/\s+/).filter(Boolean);
    let any = false;
    for (const s of $$("section", list)) {
      const head = ckNorm($("h4", s).textContent);
      let n = 0;
      for (const b of $$(".tl-i", s)) {
        const t = ckNorm(b.textContent) + " " + head, ok = w.every((x) => t.includes(x));
        b.hidden = !ok;
        n += ok ? 1 : 0;
      }
      s.hidden = !n;
      any = any || n > 0;
    }
    $("#tl-none", m).hidden = any;
  };
  q.oninput = filter;
  q.onkeydown = (e) => { if (e.key === "Enter") { const b = $$(".tl-i", list).find((x) => !x.hidden && !x.closest("section").hidden); if (b) b.click(); } };
  list.onclick = (e) => {
    const b = e.target.closest(".tl-i");
    if (!b) return;
    m.hidden = true;
    flat[+b.dataset.i].run();
  };
  setTimeout(() => q.focus(), 30);
}
