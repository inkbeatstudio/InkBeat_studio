"use strict";
const NTF = { items: [], open: false, acts: new Map(), keyed: new Map(), max: 120 };
const NTF_SEV = { info: "Інформація", success: "Готово", warning: "Увага", error: "Помилка" };
const NTF_LIFE = { info: 4000, success: 4000, warning: 8000, error: 12000 };
function ntfLoad() {
  try {
    const a = JSON.parse(localStorage.getItem("inkbeat.notif") || "[]");
    if (Array.isArray(a)) NTF.items = a.filter((x) => x && x.msg).slice(0, NTF.max);
  } catch (e) {}
}
function ntfSave() {
  try {
    localStorage.setItem("inkbeat.notif", JSON.stringify(NTF.items.slice(0, NTF.max).map(({ id, msg, sev, t, read, count, key, sticky, resolved, label }) => ({ id, msg, sev, t, read, count, key, sticky, resolved, label }))));
  } catch (e) {}
}
function ntfGuessSev(msg, err) {
  if (err) return "error";
  const m = String(msg || "").toLowerCase();
  if (/^(готово|збережено|відновлено|done|saved)|збережено\.?$|відновлено\.?$|готово[.!]?$/.test(m)) return "success";
  if (/не вдалося|помилк|увага|failed|warning/.test(m)) return "warning";
  return "info";
}
function ntfQuiet() {
  return typeof REC !== "undefined" && REC && !!REC.cur;
}
function ntfRecord(msg, sev, action, opts) {
  const now = Date.now();
  let it = null;
  if (opts.key) it = NTF.items.find((x) => x.key === opts.key && !x.resolved);
  if (!it) it = NTF.items.find((x) => x.msg === msg && x.sev === sev && now - x.t < 120000);
  if (it) {
    it.count = (it.count || 1) + (it.msg === msg ? 1 : 0);
    it.msg = msg;
    it.t = now;
    it.read = false;
    NTF.items = [it, ...NTF.items.filter((x) => x !== it)];
  } else {
    it = { id: now.toString(36) + Math.random().toString(36).slice(2, 6), msg, sev, t: now, read: false, count: 1, key: opts.key || null, sticky: !!opts.sticky };
    NTF.items.unshift(it);
    NTF.items = NTF.items.slice(0, NTF.max);
  }
  if (action) {
    NTF.acts.set(it.id, action);
    it.label = action[0];
  }
  ntfSave();
  ntfBadge();
  if (NTF.open) ntfRender();
  return it;
}
function ntfResolve(key) {
  let changed = false;
  for (const it of NTF.items) if (it.key === key && !it.resolved) {
    it.resolved = true;
    it.sticky = false;
    changed = true;
  }
  for (const t of document.querySelectorAll(`#toasts .toast[data-key="${CSS.escape(key)}"]`)) t.remove();
  if (changed) {
    ntfSave();
    ntfBadge();
    if (NTF.open) ntfRender();
  }
}
function ntfUnread() {
  return NTF.items.filter((x) => !x.read).length;
}
function ntfBadge() {
  const b = document.getElementById("ntf-btn");
  if (!b) return;
  const n = ntfUnread(), crit = NTF.items.some((x) => x.sticky && !x.resolved);
  b.querySelector(".tb-count").textContent = n ? String(n > 99 ? "99+" : n) : "";
  b.classList.toggle("alert", crit || NTF.items.some((x) => !x.read && x.sev === "error"));
  b.setAttribute("aria-label", n ? `${tr("Сповіщення")}: ${n} ${tr("непрочитаних")}` : tr("Сповіщення"));
}
toast = function(msg, err = false, action = null, opts = {}) {
  if (typeof err === "object" && err !== null) {
    opts = err;
    err = false;
  }
  const sev = opts.sev || ntfGuessSev(msg, err);
  const it = ntfRecord(String(msg), sev, action, opts);
  if (ntfQuiet() && sev !== "error" && !opts.sticky) return it;
  const box = $("#toasts");
  if (opts.key) for (const old of box.querySelectorAll(`.toast[data-key="${CSS.escape(opts.key)}"]`)) old.remove();
  for (const old of box.querySelectorAll(`.toast[data-nid="${CSS.escape(it.id)}"]`)) old.remove();
  const t = document.createElement("div");
  t.className = `toast sev-${sev}` + (sev === "error" ? " err" : "");
  t.setAttribute("role", sev === "error" || sev === "warning" ? "alert" : "status");
  if (opts.key) t.dataset.key = opts.key;
  t.dataset.nid = it.id;
  const text = document.createElement("span");
  text.className = "toast-text";
  text.textContent = msg;
  t.appendChild(text);
  if (action) {
    const b = document.createElement("button");
    b.className = "toast-act";
    b.textContent = action[0];
    b.onclick = () => {
      t.remove();
      it.read = true;
      ntfSave();
      ntfBadge();
      action[1]();
    };
    t.appendChild(b);
  }
  const x = document.createElement("button");
  x.className = "toast-x";
  x.innerHTML = "&times;";
  x.title = tr("Сховати (подію збережено в сповіщеннях)");
  x.setAttribute("aria-label", tr("Закрити повідомлення"));
  x.onclick = () => t.remove();
  t.appendChild(x);
  box.appendChild(t);
  while (box.children.length > 5) box.firstElementChild.remove();
  if (opts.sticky) return it;
  let life = (opts.life || NTF_LIFE[sev]) + (action ? 5000 : 0);
  let timer = setTimeout(() => t.remove(), life);
  t.addEventListener("mouseenter", () => clearTimeout(timer));
  t.addEventListener("focusin", () => clearTimeout(timer));
  t.addEventListener("mouseleave", () => {
    clearTimeout(timer);
    timer = setTimeout(() => t.remove(), 2500);
  });
  return it;
};
function ntfAgo(t) {
  const s = (Date.now() - t) / 1000;
  if (s < 60) return tr("щойно");
  if (s < 3600) return `${Math.round(s / 60)} ${tr("хв тому")}`;
  if (s < 86400) return `${Math.round(s / 3600)} ${tr("год тому")}`;
  return new Date(t).toLocaleString();
}
function ntfRender() {
  const pane = document.getElementById("ntf-pane");
  if (!pane) return;
  const filter = pane.dataset.filter || "all";
  const list = NTF.items.filter((x) => filter === "all" || (filter === "unread" ? !x.read : x.sev === "error" || x.sev === "warning"));
  pane.querySelectorAll("[data-f]").forEach((b) => b.classList.toggle("on", b.dataset.f === filter));
  const box = pane.querySelector(".tk-list");
  if (!list.length) {
    box.innerHTML = `<p class="muted small tk-empty">${escapeHtml(tr(filter === "all" ? "Сповіщень немає. Тут зберігаються всі повідомлення програми, навіть ті, що ви закрили." : "Нічого не знайдено."))}</p>`;
    return;
  }
  box.innerHTML = list.map((x) => `<div class="tk-item nt-item sev-${x.sev} ${x.read ? "read" : "unread"} ${x.sticky && !x.resolved ? "crit" : ""}" data-id="${x.id}">
      <div class="tk-row"><span class="nt-sev">${x.msg.startsWith(NTF_SEV[x.sev] || "\u0000") ? "" : escapeHtml(tr(NTF_SEV[x.sev] || x.sev))}${x.count > 1 ? ` ×${x.count}` : ""}</span><span class="tk-st">${escapeHtml(ntfAgo(x.t))}</span></div>
      <div class="nt-msg">${escapeHtml(x.msg)}</div>
      <div class="tk-acts">${NTF.acts.has(x.id) ? `<button class="btn ghost sm" data-k="act">${escapeHtml(NTF.acts.get(x.id)[0])}</button>` : ""}${x.read ? "" : `<button class="btn ghost sm" data-k="read">${escapeHtml(tr("Прочитано"))}</button>`}${x.sticky && !x.resolved ? "" : `<button class="btn ghost sm" data-k="del">${escapeHtml(tr("Видалити"))}</button>`}</div>
    </div>`).join("");
}
function ntfToggle(force) {
  NTF.open = typeof force === "boolean" ? force : !NTF.open;
  let pane = document.getElementById("ntf-pane");
  if (!NTF.open) {
    if (pane) pane.remove();
    return;
  }
  if (typeof tasksToggle === "function" && typeof TASKS !== "undefined" && TASKS.open) tasksToggle(false);
  if (!pane) {
    pane = document.createElement("div");
    pane.id = "ntf-pane";
    pane.className = "tasks-pane ntf-pane";
    pane.setAttribute("role", "dialog");
    pane.setAttribute("aria-label", tr("Сповіщення"));
    pane.innerHTML = `<div class="tk-head"><b>${escapeHtml(tr("Сповіщення"))}</b><span class="tk-tools"><button class="btn ghost sm" data-k="readall">${escapeHtml(tr("Усі прочитано"))}</button><button class="btn ghost sm" data-k="clear">${escapeHtml(tr("Очистити"))}</button><button class="x" data-k="close" aria-label="${escapeHtml(tr("Закрити"))}">&times;</button></span></div>
      <div class="nt-filter"><button class="on" data-f="all">${escapeHtml(tr("Усі"))}</button><button data-f="unread">${escapeHtml(tr("Непрочитані"))}</button><button data-f="problems">${escapeHtml(tr("Помилки й попередження"))}</button></div>
      <div class="tk-list"></div>`;
    document.body.appendChild(pane);
    pane.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.f) {
        pane.dataset.filter = b.dataset.f;
        return ntfRender();
      }
      const k = b.dataset.k, row = b.closest(".nt-item"), it = row && NTF.items.find((x) => x.id === row.dataset.id);
      if (k === "close") return ntfToggle(false);
      if (k === "readall") NTF.items.forEach((x) => { x.read = true; });
      if (k === "clear") NTF.items = NTF.items.filter((x) => x.sticky && !x.resolved);
      if (it && k === "read") it.read = true;
      if (it && k === "del") NTF.items = NTF.items.filter((x) => x !== it);
      if (it && k === "act") {
        it.read = true;
        ntfToggle(false);
        NTF.acts.get(it.id)[1]();
      }
      ntfSave();
      ntfBadge();
      ntfRender();
    });
  }
  ntfRender();
}
(function ntfInit() {
  ntfLoad();
  for (const x of NTF.items) if (x.sticky && !x.resolved) {
    x.sticky = false;
    x.resolved = true;
  }
  const anchor = document.getElementById("help-btn");
  if (!anchor) return;
  const btn = document.createElement("button");
  btn.id = "ntf-btn";
  btn.className = "tasks-btn ntf-btn";
  btn.dataset.hint = "Сповіщення: усі повідомлення програми, навіть закриті — з пошуком помилок і непрочитаного";
  btn.innerHTML = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M4 11V7.2a4 4 0 0 1 8 0V11l1.2 1.4H2.8zM6.6 13.6a1.5 1.5 0 0 0 2.8 0" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round"/></svg><span class="tb-count"></span>`;
  btn.onclick = () => ntfToggle();
  anchor.parentNode.insertBefore(btn, anchor);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && NTF.open) ntfToggle(false);
  });
  ntfBadge();
})();
