"use strict";
const ACON = { open: false, ev: [], last: 0, timer: null, follow: true, sev: "all", scope: "all", q: "", cutoff: 0, h: 260, max: 3000, show: 600, loaded: false };
const ACON_SEV = { info: "Інфо", success: "Готово", warning: "Увага", error: "Помилка" };
function aconTime(t) {
  const d = new Date(t * 1000);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
}
function aconFiltered() {
  const q = ACON.q.trim().toLowerCase();
  return ACON.ev.filter((e) => e.seq > ACON.cutoff
    && (ACON.sev === "all" || (ACON.sev === "problems" ? e.sev === "error" || e.sev === "warning" : e.sev === ACON.sev))
    && (ACON.scope === "all" || (ACON.scope === "project" ? S.pid && e.pid === S.pid : ACON.scope === "tasks" ? !!e.job : true))
    && (!q || `${e.msg} ${e.title || ""} ${e.kind || ""} ${e.code || ""} ${e.job || ""}`.toLowerCase().includes(q)));
}
function aconRow(e) {
  const meta = [e.title || "", e.job ? `#${e.job}` : "", e.dur != null ? `${e.dur} ${tr("с")}` : "", e.code || ""].filter(Boolean).join(" · ");
  return `<div class="ac-row sev-${e.sev}${e.old ? " old" : ""}" data-seq="${e.seq}"><span class="ac-t">${aconTime(e.t)}</span><span class="ac-sev">${escapeHtml(tr(ACON_SEV[e.sev] || e.sev))}</span><span class="ac-msg">${escapeHtml(e.msg)}${e.progress != null && e.progress > 0 ? ` <i>${Math.round(e.progress * 100)}%</i>` : ""}</span><span class="ac-meta" data-notr>${escapeHtml(meta)}</span></div>`;
}
function aconRender() {
  const pane = document.getElementById("acon");
  if (!pane) return;
  const list = aconFiltered(), body = pane.querySelector(".ac-body");
  const shown = list.slice(-ACON.show);
  const atBottom = body.scrollHeight - body.scrollTop - body.clientHeight < 30;
  body.innerHTML = (list.length > shown.length ? `<div class="ac-more muted small">${escapeHtml(tr("Показано останні"))} ${shown.length} ${escapeHtml(tr("з"))} ${list.length}</div>` : "") + (shown.map(aconRow).join("") || `<div class="ac-empty muted small">${escapeHtml(tr("Подій ще немає. Тут з'являтимуться кроки задач, збереження й помилки — з часом, тривалістю й кодом для діагностики."))}</div>`);
  pane.querySelector(".ac-count").textContent = `${list.length}`;
  pane.querySelector('[data-k="follow"]').classList.toggle("on", ACON.follow);
  if (ACON.follow || atBottom) body.scrollTop = body.scrollHeight;
}
async function aconPoll() {
  clearTimeout(ACON.timer);
  if (!ACON.open) return;
  const r = await api.get(`/api/events?since=${ACON.last}&limit=1000`).catch(() => null);
  if (r && Array.isArray(r.events) && r.events.length) {
    ACON.ev.push(...r.events);
    if (ACON.ev.length > ACON.max) ACON.ev.splice(0, ACON.ev.length - ACON.max);
    ACON.last = r.last;
    aconRender();
  } else if (!ACON.loaded) aconRender();
  ACON.loaded = true;
  ACON.timer = setTimeout(aconPoll, 1000);
}
function aconToggle(force) {
  ACON.open = typeof force === "boolean" ? force : !ACON.open;
  let pane = document.getElementById("acon");
  if (!ACON.open) {
    if (pane) pane.hidden = true;
    clearTimeout(ACON.timer);
    return;
  }
  if (!pane) {
    pane = document.createElement("section");
    pane.id = "acon";
    pane.className = "acon";
    pane.setAttribute("role", "log");
    pane.setAttribute("aria-label", tr("Журнал дій"));
    pane.innerHTML = `<div class="ac-grip" title="${escapeHtml(tr("Потягніть, щоб змінити висоту"))}"></div>
      <div class="ac-bar"><b>${escapeHtml(tr("Журнал дій"))}</b><span class="muted small ac-count"></span>
        <select data-k="sev" aria-label="${escapeHtml(tr("Рівень"))}"><option value="all">${escapeHtml(tr("Усі рівні"))}</option><option value="problems">${escapeHtml(tr("Помилки й попередження"))}</option><option value="error">${escapeHtml(tr("Помилки"))}</option><option value="success">${escapeHtml(tr("Готово"))}</option><option value="info">${escapeHtml(tr("Інфо"))}</option></select>
        <select data-k="scope" aria-label="${escapeHtml(tr("Джерело"))}"><option value="all">${escapeHtml(tr("Усе"))}</option><option value="project">${escapeHtml(tr("Поточний проєкт"))}</option><option value="tasks">${escapeHtml(tr("Лише задачі"))}</option></select>
        <input type="search" data-k="q" placeholder="${escapeHtml(tr("Пошук у журналі"))}" aria-label="${escapeHtml(tr("Пошук у журналі"))}">
        <span class="spacer"></span>
        <button class="btn ghost sm" data-k="follow" title="${escapeHtml(tr("Автоматично прокручувати до нових подій (задачі від цього не зупиняються)"))}">${escapeHtml(tr("Стежити"))}</button>
        <button class="btn ghost sm" data-k="latest">${escapeHtml(tr("До останнього"))}</button>
        <button class="btn ghost sm" data-k="copy">${escapeHtml(tr("Копіювати"))}</button>
        <button class="btn ghost sm" data-k="clearview" title="${escapeHtml(tr("Очистити лише перегляд; самі події лишаються у звіті"))}">${escapeHtml(tr("Очистити перегляд"))}</button>
        <button class="btn ghost sm" data-k="export">${escapeHtml(tr("Зберегти звіт"))}</button>
        <button class="x" data-k="close" aria-label="${escapeHtml(tr("Закрити"))}">&times;</button></div>
      <div class="ac-body" tabindex="0"></div>`;
    document.body.appendChild(pane);
    pane.style.height = `${UIP.aconH || ACON.h}px`;
    pane.addEventListener("change", (e) => {
      const k = e.target.dataset.k;
      if (k === "sev" || k === "scope") {
        ACON[k] = e.target.value;
        aconRender();
      }
    });
    pane.addEventListener("input", (e) => {
      if (e.target.dataset.k === "q") {
        ACON.q = e.target.value;
        aconRender();
      }
    });
    pane.querySelector(".ac-body").addEventListener("scroll", (e) => {
      const b = e.target;
      if (b.scrollHeight - b.scrollTop - b.clientHeight > 60 && ACON.follow) {
        ACON.follow = false;
        pane.querySelector('[data-k="follow"]').classList.remove("on");
      }
    });
    pane.addEventListener("click", async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const k = b.dataset.k;
      if (k === "close") return aconToggle(false);
      if (k === "follow") {
        ACON.follow = !ACON.follow;
        return aconRender();
      }
      if (k === "latest") {
        ACON.follow = true;
        return aconRender();
      }
      if (k === "clearview") {
        ACON.cutoff = ACON.last;
        return aconRender();
      }
      if (k === "copy") {
        const text = aconFiltered().slice(-ACON.show).map((x) => [new Date(x.t * 1000).toLocaleString(), tr(ACON_SEV[x.sev] || x.sev), x.title || x.kind || "", x.msg, x.code || "", x.job ? "#" + x.job : ""].filter(Boolean).join(" · ")).join("\n");
        try {
          await navigator.clipboard.writeText(text);
          toast(tr("Скопійовано події:") + " " + Math.min(aconFiltered().length, ACON.show));
        } catch (err) {
          toast(tr("Не вдалося скопіювати — скористайтеся «Зберегти звіт»."), true);
        }
        return;
      }
      if (k === "export") {
        const a = document.createElement("a");
        a.href = "/api/events/report";
        a.download = "";
        document.body.appendChild(a);
        a.click();
        a.remove();
      }
    });
    const grip = pane.querySelector(".ac-grip");
    grip.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      const y0 = e.clientY, h0 = pane.offsetHeight;
      const mv = (ev) => {
        const h = Math.max(140, Math.min(window.innerHeight - 120, h0 + (y0 - ev.clientY)));
        pane.style.height = `${h}px`;
      };
      const up = () => {
        removeEventListener("pointermove", mv);
        removeEventListener("pointerup", up);
        UIP.aconH = pane.offsetHeight;
        saveUI();
      };
      addEventListener("pointermove", mv);
      addEventListener("pointerup", up);
    });
  }
  pane.hidden = false;
  aconRender();
  aconPoll();
}
(function aconInit() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([null, ["Журнал дій  (Ctrl+Shift+L)", () => aconToggle()]]);
  const view = MENUS["Вигляд"];
  MENUS["Вигляд"] = () => {
    const a = view();
    const i = a.findIndex((x) => x === null);
    a.splice(i < 0 ? a.length : i, 0, [(ACON.open ? "✓ " : "") + "Журнал дій  (Ctrl+Shift+L)", () => aconToggle()]);
    return a;
  };
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.shiftKey && !e.altKey && e.code === "KeyL") {
      e.preventDefault();
      aconToggle();
    } else if (e.key === "Escape" && ACON.open && document.activeElement && document.activeElement.closest && document.activeElement.closest("#acon")) {
      aconToggle(false);
    }
  });
  const _tt = tasksToggle;
  tasksToggle = function(force) {
    _tt(force);
    const head = document.querySelector("#tasks-pane .tk-tools");
    if (head && !head.querySelector('[data-k="journal"]')) {
      const b = document.createElement("button");
      b.className = "btn ghost sm";
      b.dataset.k = "journal";
      b.textContent = tr("Журнал дій");
      b.onclick = (e) => {
        e.stopPropagation();
        tasksToggle(false);
        aconToggle(true);
      };
      head.prepend(b);
    }
  };
})();
