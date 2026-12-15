"use strict";
const TASKS = { items: [], open: false, timer: null, seen: new Set(), told: new Set(), known: new Map(), first: true };
const TASK_STATUS = { queued: "У черзі", running: "Виконується", done: "Готово", error: "Помилка", cancelled: "Скасовано", interrupted: "Перервано" };
function taskAgo(t) {
  if (!t) return "";
  const s = Math.max(0, Date.now() / 1000 - t);
  if (s < 60) return "щойно";
  if (s < 3600) return `${Math.round(s / 60)} хв тому`;
  if (s < 86400) return `${Math.round(s / 3600)} год тому`;
  return new Date(t * 1000).toLocaleDateString();
}
function taskDuration(d) {
  const end = d.finished || Date.now() / 1000;
  const s = Math.max(0, end - (d.created || end));
  return s < 60 ? `${Math.round(s)} с` : `${Math.floor(s / 60)} хв ${Math.round(s % 60)} с`;
}
function tasksRender() {
  const btn = document.getElementById("tasks-btn");
  if (!btn) return;
  const active = TASKS.items.filter((d) => d.status === "running" || d.status === "queued");
  const fresh = TASKS.items.filter((d) => (d.status === "error" || d.status === "interrupted") && !TASKS.seen.has(d.id));
  btn.querySelector(".tb-count").textContent = active.length ? String(active.length) : fresh.length ? "!" : "";
  btn.classList.toggle("busy", active.length > 0);
  btn.classList.toggle("alert", !active.length && fresh.length > 0);
  const pane = document.getElementById("tasks-pane");
  if (!pane || !TASKS.open) return;
  const list = pane.querySelector(".tk-list");
  if (!TASKS.items.length) {
    list.innerHTML = `<p class="muted small tk-empty">Тут з'являться довгі операції: розбір пісень, створення проєктів, встановлення звуків, рендер. Їх можна відстежувати й скасовувати з будь-якого екрана.</p>`;
    return;
  }
  list.innerHTML = TASKS.items.slice(0, 40).map((d) => {
    const act = d.status === "running" || d.status === "queued";
    const pct = Math.round((d.progress || 0) * 100);
    const stall = act && d.status === "running" && (d.idle || 0) >= 120;
    const sub = act ? (d.stage || "") : d.status === "done" ? `${taskAgo(d.finished)} · ${taskDuration(d)}` : (d.error || "");
    return `<div class="tk-item st-${d.status}" data-id="${escapeHtml(d.id)}">
      <div class="tk-row"><b>${escapeHtml(d.title || "Обробка")}</b><span class="tk-st">${TASK_STATUS[d.status] || escapeHtml(d.status || "")}</span></div>
      ${d.detail ? `<div class="tk-detail" data-notr>${escapeHtml(d.detail)}</div>` : ""}
      ${act ? `<div class="tk-bar"><i style="width:${pct}%"></i></div>` : ""}
      <div class="tk-row tk-sub"><span>${escapeHtml(sub)}</span><span>${act ? `${pct}% · ${taskDuration(d)}` : ""}</span></div>
      ${stall ? `<div class="small tk-stall">${escapeHtml(tr("Без змін уже"))} ${Math.floor(d.idle / 60)} ${escapeHtml(tr("хв"))}. ${escapeHtml(tr(d.cancellable ? "Деякі кроки довгі без проміжного прогресу; якщо чекати не хочете — скасуйте й повторіть." : "Деякі кроки довгі без проміжного прогресу. Цю задачу не можна скасувати — дочекайтеся завершення."))}</div>` : ""}
      <div class="tk-acts">${act && d.cancellable ? `<button class="btn ghost sm" data-k="cancel">Скасувати</button>` : ""}${d.status === "done" && d.pid ? `<button class="btn ghost sm" data-k="open">Відкрити проєкт</button>` : ""}</div>
    </div>`;
  }).join("");
  for (const d of TASKS.items) if (d.status !== "running" && d.status !== "queued") TASKS.seen.add(d.id);
  try {
    localStorage.setItem("inkbeat.tasks.seen", JSON.stringify([...TASKS.seen].slice(-200)));
  } catch (e) {}
}
function tasksNotify(prev, d) {
  const long = (d.finished || 0) - (d.created || 0) > 15;
  if (d.status === "done" && long) {
    toast(`${tr("Готово")}: ${tr(d.title)}`, false, d.pid ? ["Відкрити", () => openProject(d.pid)] : ["Задачі", tasksToggle]);
  } else if (d.status === "error") {
    toast(`${tr(d.title)}: ${d.error || tr("помилка")}`, true, ["Задачі", tasksToggle]);
  }
}
async function tasksPoll() {
  clearTimeout(TASKS.timer);
  let r = null;
  try {
    r = await api.get("/api/tasks");
  } catch (e) {}
  if (r && Array.isArray(r.tasks)) {
    for (const d of r.tasks) {
      const prev = TASKS.known.get(d.id);
      if (prev && (prev === "running" || prev === "queued") && prev !== d.status) tasksNotify(prev, d);
      TASKS.known.set(d.id, d.status);
    }
    if (TASKS.first) {
      TASKS.first = false;
      const lost = r.tasks.filter((d) => d.status === "interrupted" && !TASKS.seen.has(d.id) && !TASKS.told.has(d.id));
      lost.forEach((d) => TASKS.told.add(d.id));
      try {
        localStorage.setItem("inkbeat.tasks.told", JSON.stringify([...TASKS.told].slice(-200)));
      } catch (e) {}
      if (lost.length) toast(lost.length === 1 ? `${tr("Перервано")}: ${tr(lost[0].title)}` : `${tr("Перервано задач:")} ${lost.length}`, true, ["Задачі", tasksToggle]);
    }
    TASKS.items = r.tasks;
    tasksRender();
  }
  const active = r && r.active > 0;
  TASKS.timer = setTimeout(tasksPoll, active || TASKS.open ? 1500 : 8000);
}
function tasksToggle(force) {
  TASKS.open = typeof force === "boolean" ? force : !TASKS.open;
  if (TASKS.open && typeof NTF !== "undefined" && NTF.open) ntfToggle(false);
  let pane = document.getElementById("tasks-pane");
  if (!TASKS.open) {
    if (pane) pane.remove();
    tasksRender();
    return;
  }
  if (!pane) {
    pane = document.createElement("div");
    pane.id = "tasks-pane";
    pane.className = "tasks-pane";
    pane.innerHTML = `<div class="tk-head"><b>Задачі</b><span class="tk-tools"><button class="btn ghost sm" data-k="clear">Очистити завершені</button><button class="x" data-k="close">&times;</button></span></div><div class="tk-list"></div>`;
    document.body.appendChild(pane);
    pane.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const k = b.dataset.k, item = b.closest(".tk-item");
      if (k === "close") return tasksToggle(false);
      if (k === "clear") {
        await api.post("/api/tasks/clear", {});
        return tasksPoll();
      }
      if (!item) return;
      const d = TASKS.items.find((x) => x.id === item.dataset.id);
      if (!d) return;
      if (k === "cancel") {
        b.disabled = true;
        const r = await api.post(`/api/tasks/${encodeURIComponent(d.id)}/cancel`, {}).catch((x) => ({ error: x.message }));
        if (r && r.error) toast(r.error, true);
        return tasksPoll();
      }
      if (k === "open" && d.pid) {
        tasksToggle(false);
        openProject(d.pid);
      }
    });
  }
  tasksRender();
  tasksPoll();
}
(function tasksInit() {
  try {
    TASKS.seen = new Set(JSON.parse(localStorage.getItem("inkbeat.tasks.seen") || "[]"));
    TASKS.told = new Set(JSON.parse(localStorage.getItem("inkbeat.tasks.told") || "[]"));
  } catch (e) {}
  const help = document.getElementById("help-btn");
  if (!help) return;
  const btn = document.createElement("button");
  btn.id = "tasks-btn";
  btn.className = "tasks-btn";
  btn.dataset.hint = "Задачі: розбір, створення, встановлення й рендер — хід виконання, скасування та історія";
  btn.setAttribute("aria-label", "Задачі");
  btn.innerHTML = `<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M2 3.5h2M6 3.5h8M2 8h2M6 8h8M2 12.5h2M6 12.5h8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" fill="none"/></svg><span class="tb-label">Задачі</span><span class="tb-count"></span>`;
  btn.onclick = () => tasksToggle();
  help.parentNode.insertBefore(btn, help);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && TASKS.open) tasksToggle(false);
  });
  tasksPoll();
})();
