"use strict";
const RCV = { db: null, draftT: null, retryT: null, wait: 2000, failing: false, inflight: null, dirty: 0 };
function recOpen() {
  if (RCV.db) return Promise.resolve(RCV.db);
  return new Promise((resolve) => {
    let req;
    try {
      req = indexedDB.open("inkbeat-recovery", 1);
    } catch (e) {
      return resolve(null);
    }
    req.onupgradeneeded = () => req.result.createObjectStore("drafts", { keyPath: "pid" });
    req.onsuccess = () => resolve(RCV.db = req.result);
    req.onerror = () => resolve(null);
    req.onblocked = () => resolve(null);
  });
}
async function recTx(mode, fn) {
  const db = await recOpen();
  if (!db) return null;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction("drafts", mode), st = tx.objectStore("drafts");
      const r = fn(st);
      tx.oncomplete = () => resolve(r && "result" in r ? r.result : null);
      tx.onerror = tx.onabort = () => resolve(null);
    } catch (e) {
      resolve(null);
    }
  });
}
const recPut = (d) => recTx("readwrite", (st) => st.put(d));
const recGet = (pid) => recTx("readonly", (st) => st.get(pid));
const recAll = () => recTx("readonly", (st) => st.getAll()).then((x) => x || []);
const recDel = (pid) => recTx("readwrite", (st) => st.delete(pid));
const recClear = () => recTx("readwrite", (st) => st.clear());
function recHomeSync() {
  if (typeof homeRefresh === "function") homeRefresh().catch(() => {});
}
async function recDelIfOlder(pid, t) {
  const d = await recGet(pid);
  if (d && d.t <= t) await recDel(pid);
}
function recDraftNow() {
  RCV.draftT = null;
  if (!S.pid || !S.mix) return;
  const pid = S.pid, name = S.B && S.B.project ? S.B.project.title : pid;
  RCV.dirty = Date.now();
  recPut({ pid, name, t: RCV.dirty, mix: JSON.stringify(S.mix) });
}
function recMarkDirty() {
  clearTimeout(RCV.draftT);
  RCV.draftT = setTimeout(recDraftNow, 250);
}
function recState(failing, msg) {
  if (failing && !RCV.failing && typeof ntfRecord === "function") ntfRecord(tr("Зміни проєкту не записано. Програма повторює спроби; поки що вони збережені в резервній копії."), "error", ["Центр відновлення", openRecovery], { key: "save-fail", sticky: true });
  if (!failing && RCV.failing && typeof ntfResolve === "function") ntfResolve("save-fail");
  RCV.failing = failing;
  let el = document.getElementById("save-state");
  if (!failing) {
    RCV.shut = false;
    if (el) el.remove();
    return;
  }
  if (RCV.shut) return;
  if (!el) {
    el = document.createElement("div");
    el.id = "save-state";
    el.className = "save-state";
    el.innerHTML = `<span class="ss-dot"></span><span class="ss-text"></span><button class="btn ghost sm" data-ss="retry">${tr("Повторити зараз")}</button><button class="btn ghost sm ss-x" data-ss="close" aria-label="${tr("Закрити")}" data-hint="${tr("Сховати повідомлення. Програма й далі пробуватиме зберегти зміни у фоні, а в резервній копії вони вже є")}">✕</button>`;
    el.querySelector("[data-ss='retry']").onclick = () => mixSync(S.pid).catch(() => {});
    el.querySelector("[data-ss='close']").onclick = () => { RCV.shut = true; el.remove(); };
    document.body.appendChild(el);
  }
  el.querySelector(".ss-text").textContent = msg || tr("Зміни не збережено — повторюю. Вони вже записані в резервну копію й не загубляться.");
}
async function mixSync(pid, strict) {
  if (!pid || pid !== S.pid || !S.mix) return;
  clearTimeout(RCV.retryT);
  clearTimeout(RCV.draftT);
  const t = Date.now(), body = JSON.stringify(S.mix);
  try {
    const r = await fetch(`/api/project/${pid}/mix`, { method: "POST", headers: { "Content-Type": "application/json" }, body });
    if (!r.ok) {
      const j = await r.json().catch(() => ({}));
      throw new Error(j.error || `HTTP ${r.status}`);
    }
    RCV.wait = 2000;
    if (RCV.failing) {
      recState(false);
      toast("Зміни збережено.");
    }
    await recDelIfOlder(pid, t);
  } catch (e) {
    recDraftNow();
    recState(true, e && e.message ? `${tr("Зміни не збережено")} (${e.message}) — ${tr("повторюю. Вони вже записані в резервну копію й не загубляться.")}` : null);
    RCV.retryT = setTimeout(() => mixSync(pid).catch(() => {}), RCV.wait);
    RCV.wait = Math.min(30000, RCV.wait * 2);
    if (strict) throw new Error("Не вдалося зберегти зміни проєкту. Спробуйте ще раз за мить.");
  }
}
async function recCheckDraft(pid) {
  if (RCV.asking) return;
  const d = await recGet(pid);
  if (!d || pid !== S.pid) return;
  RCV.asking = true;
  try {
    await recAskDraft(pid, d);
  } finally {
    RCV.asking = false;
  }
}
async function recAskDraft(pid, d) {
  if (d.mix === JSON.stringify(S.mix)) return recDel(pid);
  const when = new Date(d.t).toLocaleString();
  const ok = await inkConfirm("Незбережені зміни", `<p><span>${escapeHtml("Для цього проєкту знайдено зміни від")}</span> <b>${escapeHtml(when)}</b><span>${escapeHtml(", які не встигли записатися — наприклад, програма закрилася або зв'язок з нею переривався.")}</span></p><p class="muted small">${escapeHtml("Якщо відмовитися, ці зміни не зникнуть: вони збережуться як знімок «Незбережені зміни» в історії проєкту.")}</p>`, "Відновити зміни");
  if (pid !== S.pid) return;
  try {
    if (ok) {
      await api.post(`/api/project/${pid}/snapshots`, { label: "Перед відновленням незбережених змін" }).catch(() => {});
      const r = await fetch(`/api/project/${pid}/mix`, { method: "POST", headers: { "Content-Type": "application/json" }, body: d.mix });
      if (!r.ok) throw new Error("Не вдалося відновити зміни.");
      await recDel(pid);
      await reloadProject();
      toast("Незбережені зміни відновлено.");
    } else {
      await api.post(`/api/project/${pid}/snapshots`, { label: `${tr("Незбережені зміни")} (${when})`, mix: JSON.parse(d.mix) });
      await recDel(pid);
      toast("Зміни збережено як знімок в історії проєкту.");
    }
  } catch (e) {
    toast(e.message, true);
  }
}
async function recCheckServer(pid) {
  const r = await api.get(`/api/project/${pid}/recovery`).catch(() => null);
  if (!r || pid !== S.pid || !r.events || !r.events.length) return;
  const ev = r.events[0];
  const how = ev.source === "prev" ? tr("з попередньої збереженої версії") : ev.source === "snapshot" ? `${tr("зі знімка")} «${ev.label || ""}»` : "";
  if (how) toast(`${tr("Файл проєкту був пошкоджений — проєкт відновлено")} ${how}${tr(". Пошкоджену копію збережено: Файл → Центр відновлення.")}`, true, ["Центр відновлення", openRecovery]);
  else toast("Файл проєкту пошкоджений, і відновити його автоматично не вдалося. Відкрийте Файл → Центр відновлення.", true, ["Центр відновлення", openRecovery]);
  api.post(`/api/project/${pid}/recovery/ack`, {}).catch(() => {});
}
async function recAfterOpen(pid) {
  await recCheckServer(pid);
  await recCheckDraft(pid);
}
async function openRecovery() {
  let m = document.getElementById("rec-modal");
  if (!m) {
    m = document.createElement("div");
    m.className = "modal";
    m.id = "rec-modal";
    m.innerHTML = `<div class="modal-card" style="width:min(620px,94vw)"><div class="modal-head"><h3>Центр відновлення</h3><button class="x" data-k="close">&times;</button></div><div class="modal-body rec-body"></div></div>`;
    document.body.appendChild(m);
    m.addEventListener("click", (e) => {
      if (e.target === m || e.target.dataset.k === "close") {
        m.hidden = true;
        recHomeSync();
      }
    });
  }
  const body = m.querySelector(".rec-body");
  body.innerHTML = `<p class="muted">Завантаження…</p>`;
  m.hidden = false;
  const drafts = (await recAll()).sort((a, b) => b.t - a.t);
  const info = S.pid ? await api.get(`/api/project/${S.pid}/recovery`).catch(() => null) : null;
  const tasks = typeof TASKS !== "undefined" ? TASKS.items.filter((d) => d.status === "interrupted") : [];
  const fmt = (t) => new Date(t).toLocaleString();
  let h = `<p class="muted small">Програма зберігає зміни проєкту через півсекунди після кожної дії, тримає резервну копію незбережених змін у вікні програми, попередню версію файлу проєкту та автоматичні знімки кожні 10 хвилин роботи.</p>`;
  h += `<h4>Незбережені зміни</h4>`;
  h += drafts.length ? drafts.map((d) => `<div class="rec-row" data-pid="${escapeHtml(d.pid)}"><div><b data-notr>${escapeHtml(d.name || d.pid)}</b><span class="muted small">${escapeHtml(fmt(d.t))}</span></div><button class="btn ghost sm" data-k="open">Відкрити й відновити</button><button class="x" data-k="drop" title="Видалити резервну копію">&times;</button></div>`).join("") : `<div class="empty small">Немає — усі зміни записано.</div>`;
  if (S.pid && info) {
    h += `<h4>Поточний проєкт</h4>`;
    h += info.prev ? `<div class="rec-row"><div><b>Попередня збережена версія</b><span class="muted small">${escapeHtml(fmt(info.prev.time * 1000))} · ${info.prev.tracks} дор.</span></div><button class="btn ghost sm" data-k="prev">Відновити</button></div>` : `<div class="empty small">Попередньої версії ще немає.</div>`;
    h += info.damaged.map((n) => `<div class="rec-row" data-name="${escapeHtml(n)}"><div><b>Пошкоджена копія файлу проєкту</b><span class="muted small">${escapeHtml(n)} · у папці проєкту, розділ recovery</span></div><button class="x" data-k="dmg" title="Видалити пошкоджену копію">&times;</button></div>`).join("");
    h += `<div class="rec-row"><div><b>Знімки й автозбереження</b><span class="muted small">Уся історія станів проєкту</span></div><button class="btn ghost sm" data-k="hist">Відкрити історію</button></div>`;
  }
  const dmg = S.pid && info ? info.damaged || [] : [];
  if (drafts.length || dmg.length) h += `<div class="modal-actions"><button class="btn danger sm" data-k="all" data-hint="${escapeHtml(tr("Видалити всі резервні копії незбережених змін і пошкоджені копії файлу поточного проєкту. Самі проєкти, знімки й історія не зміняться"))}">${escapeHtml(tr("Видалити все"))}</button></div>`;
  if (tasks.length) h += `<h4>Перервані задачі</h4>` + tasks.slice(0, 5).map((d) => `<div class="rec-row"><div><b>${escapeHtml(d.title)}</b><span class="muted small">${escapeHtml(fmt((d.created || 0) * 1000))}</span></div></div>`).join("") + `<div class="rec-row"><div class="muted small">Перервані задачі треба запустити ще раз.</div><button class="btn ghost sm" data-k="tasks">Задачі</button></div>`;
  body.innerHTML = h;
  body.onclick = async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const row = b.closest(".rec-row"), k = b.dataset.k;
    try {
      if (k === "open") {
        m.hidden = true;
        const pid = row.dataset.pid;
        if (pid === S.pid) await recCheckDraft(pid);
        else await openProject(pid);
      } else if (k === "drop") {
        if (!await inkConfirm("Видалити резервну копію?", "<p>Ці незбережені зміни буде втрачено.</p>", "Видалити", true)) return;
        await recDel(row.dataset.pid);
        recHomeSync();
        openRecovery();
      } else if (k === "all") {
        if (!await inkConfirm(tr("Видалити все?"), `<p>${escapeHtml(tr("Буде видалено всі резервні копії незбережених змін і пошкоджені копії файлу проєкту. Самі проєкти, знімки та історія залишаться."))}</p>`, tr("Видалити все"), true)) return;
        await recClear();
        for (const n of dmg) await api.del(`/api/project/${S.pid}/recovery/damaged/${encodeURIComponent(n)}`).catch(() => {});
        recHomeSync();
        toast(tr("Центр відновлення очищено."));
        openRecovery();
      } else if (k === "prev") {
        if (!await inkConfirm("Відновити попередню версію?", "<p>Поточний стан спершу збережеться як знімок «Перед відновленням».</p>", "Відновити")) return;
        stopPlay();
        await flushMix();
        await api.post(`/api/project/${S.pid}/recovery/restore-prev`, {});
        m.hidden = true;
        await reloadProject();
        toast("Попередню версію відновлено.");
      } else if (k === "dmg") {
        if (!await inkConfirm(tr("Видалити пошкоджену копію?"), `<p>${escapeHtml(tr("Цю копію файлу проєкту буде видалено з диска."))}</p>`, tr("Видалити"), true)) return;
        await api.del(`/api/project/${S.pid}/recovery/damaged/${encodeURIComponent(row.dataset.name)}`);
        openRecovery();
      } else if (k === "hist") {
        m.hidden = true;
        openHistory();
      } else if (k === "tasks") {
        m.hidden = true;
        tasksToggle(true);
      }
    } catch (err) {
      toast(err.message, true);
    }
  };
}
window.addEventListener("beforeunload", () => {
  if (S.pid && S.mix && (RCV.failing || RCV.draftT)) recDraftNow();
});
