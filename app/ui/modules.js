"use strict";
const SEP = { st: null, poll: 0, waiters: [] };
async function sepStatus() {
  SEP.st = await api.get("/api/modules/separation").catch(() => null);
  return SEP.st;
}
function sepBanner() {
  const home = $("#view-home");
  if (!home) return;
  let b = $("#sep-banner");
  const st = SEP.st;
  if (!st || (st.ready && !st.running)) { if (b) b.remove(); return; }
  if (!b) {
    b = document.createElement("div");
    b.id = "sep-banner";
    b.className = "sep-banner";
    const setup = $(".setup", home);
    (setup || home).before(b);
  }
  if (st.running) {
    b.innerHTML = `<div><b>${tr("Встановлюю модуль розбору пісні")}</b><span class="muted small">${escapeHtml(tr(st.stage || ""))} · ${Math.round((st.progress || 0) * 100)}%. ${tr("Тим часом можна працювати: створювати біти, записувати, зводити.")}</span><div class="pbar"><div style="width:${Math.round((st.progress || 0) * 100)}%"></div></div></div>`;
  } else {
    b.innerHTML = `<div><b>${tr("Модуль розбору пісні на доріжки ще не встановлено")}</b><span class="muted small">${st.error ? `<span class="warn">${tr("Минула спроба не вдалася")}: ${escapeHtml(st.error.split("\n").pop().slice(0, 140))}</span> ` : ""}${tr("Без нього працює все, крім розділення готової пісні: проєкти з нуля, стеми, запис, біти, зведення. Модуль займає близько")} ${st.gpu ? tr("2,5 ГБ (з прискоренням відеокартою)") : tr("250 МБ")} ${tr("і встановлюється у фоні.")}</span></div>
      <div class="sep-act">${st.gpu ? `<label class="chk small" data-hint="Розділення на відеокарті NVIDIA у 5–10 разів швидше, але завантаження більше"><input type="checkbox" id="sep-gpu" checked> ${tr("відеокарта NVIDIA")}</label>` : ""}<button class="btn primary" id="sep-go">${tr("Встановити зараз")}</button></div>`;
    $("#sep-go", b).onclick = () => sepInstall($("#sep-gpu", b) ? $("#sep-gpu", b).checked : null);
  }
}
async function sepInstall(gpu) {
  await api.post("/api/modules/separation/install", { gpu });
  sepWatch();
}
function sepWatch() {
  clearInterval(SEP.poll);
  SEP.poll = setInterval(async () => {
    const st = await sepStatus();
    if (!st) return;
    sepBanner();
    const m = document.getElementById("sep-modal");
    if (m && !m.hidden) sepModalPaint(m);
    if (!st.running) {
      clearInterval(SEP.poll);
      if (st.ready) {
        await loadSystem();
        toast(tr("Модуль розбору пісні встановлено. Тепер можна розділяти готові пісні на доріжки."));
        SEP.waiters.splice(0).forEach((f) => f(true));
      } else if (st.error) {
        SEP.waiters.splice(0).forEach((f) => f(false));
      }
    }
  }, 1000);
}
function sepModalPaint(m) {
  const st = SEP.st || {};
  const body = $("#sep-body", m);
  if (!body) return;
  if (st.running) body.innerHTML = `<p>${escapeHtml(tr(st.stage || ""))}</p><div class="pbar"><div style="width:${Math.round((st.progress || 0) * 100)}%"></div></div><p class="muted small">${Math.round((st.progress || 0) * 100)}% · ${tr("Розбір почнеться сам, щойно модуль буде готовий. Вікно можна закрити — встановлення триватиме у фоні.")}</p>`;
  else if (st.error) body.innerHTML = `<p class="warn">${tr("Не вдалося встановити")}: ${escapeHtml(st.error.split("\n").slice(-2).join(" ").slice(0, 300))}</p><p class="muted small">${tr("Перевірте інтернет і спробуйте ще раз.")}</p><div class="modal-actions"><button class="btn primary" id="sep-retry">${tr("Спробувати ще раз")}</button></div>`;
  const rt = $("#sep-retry", m);
  if (rt) rt.onclick = () => sepInstall(null);
}
async function sepEnsure() {
  const st = await sepStatus();
  if (!st || st.ready) return true;
  return new Promise((resolve) => {
    SEP.waiters.push(resolve);
    const m = careModalBox("sep-modal", "Модуль розбору пісні", `<p>${tr("Щоб розділити готову пісню на вокал, барабани, бас та інші доріжки, потрібен модуль розділення. Він встановлюється один раз.")}</p>
      <div id="sep-body"><p class="muted small">${tr("Розмір")}: ${st.gpu ? tr("близько 2,5 ГБ з прискоренням відеокартою NVIDIA або 250 МБ без нього") : tr("близько 250 МБ")}.</p>
      ${st.gpu ? `<label class="chk"><input type="checkbox" id="sep-gpu2" checked> ${tr("Використовувати відеокарту NVIDIA (у 5–10 разів швидше)")}</label>` : ""}
      <div class="modal-actions"><button class="btn ghost" data-k="x">${tr("Скасувати")}</button><button class="btn primary" id="sep-go2">${tr("Встановити й розібрати")}</button></div></div>`);
    const go = $("#sep-go2", m);
    if (st.running) sepModalPaint(m);
    if (go) go.onclick = () => { sepInstall($("#sep-gpu2", m) ? $("#sep-gpu2", m).checked : null); sepModalPaint(m); };
    const x = $("[data-k=x]", m);
    if (x) x.addEventListener("click", () => { const i = SEP.waiters.indexOf(resolve); if (i >= 0) SEP.waiters.splice(i, 1); resolve(false); });
    if (st.running) sepWatch();
  });
}
(function sepHooks() {
  const guard = (btn, needs, run) => {
    if (!btn) return;
    btn.addEventListener("click", async (e) => {
      if (btn.dataset.sepOk === "1") { delete btn.dataset.sepOk; return; }
      if (!needs()) return;
      const st = SEP.st || await sepStatus();
      if (!st || st.ready) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (await sepEnsure()) { btn.dataset.sepOk = "1"; run(); }
    }, true);
  };
  guard($("#go-btn"), () => S.mode === "mix" && S.files.length === 1, () => $("#go-btn").click());
  guard($("#path-go"), () => S.mode === "mix" && !/[\\/]$/.test($("#path-input").value.trim()), () => $("#path-go").click());
  sepStatus().then((st) => { sepBanner(); if (st && st.running) sepWatch(); });
})();

const XMC = { t: 0, shown: false };
async function xmChipWatch() {
  clearTimeout(XMC.t);
  const sm = document.getElementById("set-modal");
  if (XMM.open || (sm && !sm.hidden)) {
    const c = document.getElementById("xm-chip");
    if (c) c.remove();
    XMC.t = setTimeout(xmChipWatch, 1500);
    return;
  }
  const st = await api.get("/api/modules/extra").catch(() => null);
  let chip = document.getElementById("xm-chip");
  const a = st && st.auto;
  if (!a || !a.running || !a.current) {
    if (chip) chip.remove();
    if (XMC.shown && a && !a.running) {
      XMC.shown = false;
      toast(a.errors && a.errors.length ? tr("Частину модулів не вдалося встановити — подробиці в Налаштування → Додаткові модулі.") : tr("Усі додаткові модулі встановлено."), !!(a.errors && a.errors.length));
    }
    XMC.t = setTimeout(xmChipWatch, a && a.enabled ? 30000 : 120000);
    return;
  }
  XMC.shown = true;
  if (!chip) {
    chip = document.createElement("button");
    chip.id = "xm-chip";
    chip.type = "button";
    chip.onclick = () => openSettings("extra");
    document.body.appendChild(chip);
  }
  const pct = Math.round((a.progress || 0) * 100);
  chip.dataset.hint = tr("Програма у фоні встановлює модулі для найвищої якості. Можна працювати далі. Натисніть, щоб подивитися подробиці або вимкнути автовстановлення");
  chip.innerHTML = `<span class="fx-spin"></span><span>${tr("Встановлюю")} «${escapeHtml(tr(a.title))}»</span><b>${pct}%</b>${a.total ? `<em>${Math.min(a.done + 1, a.total)}/${a.total}</em>` : ""}`;
  chip.setAttribute("aria-label", `${tr("Встановлюю")} ${tr(a.title)} ${pct}%`);
  XMC.t = setTimeout(xmChipWatch, 2000);
}
const XMM = { t: 0, skip: false, open: false };
function xmmMissing(st) {
  if (!st) return [];
  const miss = [];
  if (st.sounds === false) miss.push("sounds");
  if (!st.engine) miss.push("engine");
  for (const k of st.install || st.order || Object.keys(st.models)) if (st.models[k] && !st.models[k].ready) miss.push(k);
  return miss;
}
async function xmmStart() {
  const busy = () => !UIP.wizDone || !!document.querySelector(".modal:not([hidden])");
  const first = busy();
  const st = await api.get("/api/modules/extra").catch(() => null);
  if (!st || !st.auto || !st.auto.enabled || XMM.skip) { setTimeout(xmChipWatch, 3000); return; }
  if (!xmmMissing(st).length) { setTimeout(xmChipWatch, 30000); return; }
  if (!st.auto.running) await api.post("/api/modules/extra/auto/on", {}).catch(() => {});
  if (first || busy()) { XMM.skip = true; setTimeout(xmChipWatch, 3000); return; }
  XMM.order = ["sounds", "engine", ...(st.install || st.order || Object.keys(st.models))];
  XMM.titles = Object.fromEntries(XMM.order.map((k) => [k, k === "engine" ? tr("Обчислювальний рушій") : k === "sounds" ? tr("Звуки для інструменталу") : tr(st.models[k].title)]));
  XMM.wasMissing = new Set(xmmMissing(st));
  xmmShow();
  xmmTick();
}
function xmmShow() {
  let m = document.getElementById("xm-modal");
  if (!m) {
    m = document.createElement("div");
    m.id = "xm-modal";
    m.className = "modal xm-modal";
    m.innerHTML = `<div class="modal-card"><div class="modal-head"><h3>${tr("Встановлюю модулі InkBeat")}</h3></div><div class="modal-body">
      <p>${tr("Зачекайте, будь ласка, поки програма встановить усе потрібне. Це робиться один раз — після цього всі можливості InkBeat працюватимуть повністю, навіть без інтернету.")}</p>
      <div class="pbar xm-total"><div></div></div><div class="xm-sum muted small"></div>
      <div class="xm-rows"></div>
      <p class="muted small">${tr("Не закривайте програму. Якщо зв'язок обірветься, наступного разу завантаження продовжиться з місця зупинки.")}</p>
      <div class="modal-actions"><button class="btn ghost sm" id="xm-skip" data-hint="${escapeHtml(tr("Сховати це вікно й почати працювати. Модулі й далі встановлюватимуться у фоні, а функції, яким вони потрібні, запрацюють, щойно все завантажиться"))}">${tr("Працювати, поки встановлюється")}</button><button class="btn primary sm" id="xm-retry" hidden>${tr("Спробувати ще раз")}</button></div>
    </div></div>`;
    document.body.appendChild(m);
    m.querySelector("#xm-skip").onclick = () => { XMM.skip = true; m.hidden = true; XMM.open = false; xmChipWatch(); };
    m.querySelector("#xm-retry").onclick = async () => { m.querySelector("#xm-retry").hidden = true; await api.post("/api/modules/extra/auto/on", {}).catch(() => {}); xmmTick(); };
  }
  m.hidden = false;
  XMM.open = true;
}
async function xmmTick() {
  clearTimeout(XMM.t);
  if (!XMM.open) return;
  const st = await api.get("/api/modules/extra").catch(() => null);
  const m = document.getElementById("xm-modal");
  if (!st || !m) { XMM.t = setTimeout(xmmTick, 2000); return; }
  const a = st.auto || {}, miss = new Set(xmmMissing(st));
  const rows = XMM.order.filter((k) => XMM.wasMissing.has(k));
  let sum = 0;
  m.querySelector(".xm-rows").innerHTML = rows.map((k) => {
    const done = !miss.has(k), cur = a.running && a.current === k;
    const err = !done && !a.running && (k === "engine" ? !st.engine : k === "sounds" ? !!st.sounds_error : st.models[k] && st.models[k].error);
    const pr = done ? 1 : cur ? (k === "engine" ? a.engine_progress || a.progress || 0 : a.progress || 0) : 0;
    sum += pr;
    const state = done ? `<span class="ok">${tr("Готово")}</span>` : cur ? `${Math.round(pr * 100)}%` : err ? `<span class="warn">${tr("Не вдалося")}</span>` : `<span class="muted">${tr("У черзі")}</span>`;
    return `<div class="xm-row ${done ? "done" : cur ? "cur" : ""}"><span class="xm-dot">${done ? "✓" : cur ? '<span class="fx-spin"></span>' : "•"}</span><span class="xm-name">${escapeHtml(XMM.titles[k] || k)}</span><span class="xm-st">${state}</span></div>`;
  }).join("");
  const total = rows.length ? sum / rows.length : 1;
  m.querySelector(".xm-total > div").style.width = Math.round(total * 100) + "%";
  m.querySelector(".xm-sum").textContent = `${tr("Загалом")}: ${Math.round(total * 100)}% · ${rows.length - [...miss].filter((k) => XMM.wasMissing.has(k)).length} ${tr("з")} ${rows.length}`;
  if (!miss.size) {
    m.hidden = true;
    XMM.open = false;
    toast(tr("Усі модулі встановлено — InkBeat готовий до роботи на повну."));
    return;
  }
  if (!a.running) {
    m.querySelector("#xm-retry").hidden = false;
    m.querySelector(".xm-sum").textContent += " · " + tr("частину модулів не вдалося встановити. Перевірте інтернет і натисніть «Спробувати ще раз».");
  }
  XMM.t = setTimeout(xmmTick, 1000);
}
setTimeout(xmmStart, 1500);
