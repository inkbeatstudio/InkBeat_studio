"use strict";
const GNR = { job: null };
function genreModal() {
  let m = document.getElementById("gnr-modal");
  if (!m) {
    m = document.createElement("div");
    m.className = "modal";
    m.id = "gnr-modal";
    document.body.appendChild(m);
  }
  return m;
}
async function openGenrePacks() {
  await smpLoad(true);
  const m = genreModal(), list = SMP.genres || [];
  const built = list.filter((g) => g.built).length;
  m.innerHTML = `<div class="modal-card gnr-card">
    <div class="modal-head"><h3>${tr("Жанрові набори")}</h3><button class="x" data-g="close">&times;</button></div>
    <div class="modal-body">
      <p class="muted">${tr("У кожному жанрі 56 звуків: 5 бочок, малі, клепи, хети, тарілки, перкусія, 808 і баси, вокальні чопи, акорд-стаби, ефекти й переходи, а також лупи: 7 ударних, бас, три акордові, дві мелодії, арпеджіо, вокальні чопи, атмосфера й готовий біт. До кожного мелодичного лупа є MIDI-файл — ноти можна змінювати. Усе в темпі й тональності жанру, а при вставці підганяється під ваш проєкт.")}</p>
      <div class="nz-tip">${tr("Звуки створюються прямо на вашому комп'ютері, без інтернету, і з'являються самі у фоні після запуску програми. Їх можна вільно використовувати у своїй музиці, зокрема комерційно.")}</div>
      <div class="gnr-list">${list.map((g) => `<div class="gnr-row${g.built ? " on" : ""}" data-gid="${escapeHtml(g.id)}">
        <div class="gnr-name"><b>${escapeHtml(tr(g.name))}</b><span class="muted small">${g.bpm} BPM · ${escapeHtml(tr(g.key))}${g.built ? ` · ${g.count} ${tr("звуків")}` : g.building ? ` · ${tr("створюється у фоні")} ${Math.round((g.progress || 0) * 100)}%` : g.old ? ` · ${tr("є нова версія звуків")}` : ""}</span></div>
        ${g.built ? `<button class="btn ghost sm" data-show="${escapeHtml(g.id)}" data-hint="Закрити це вікно й показати звуки цього жанру">${tr("Показати")}</button><button class="sb2-fav" data-rm="${escapeHtml(g.id)}" data-hint="Видалити звуки цього жанру з диска (можна створити знову будь-коли)">✕</button>`
          : g.building ? `<span class="muted small">⏳</span>` : `<button class="btn primary sm" data-build="${escapeHtml(g.id)}" data-hint="${g.old ? "Замінити старі звуки цього жанру новими: сучасніший звук, більше лупів і MIDI" : "Створити звуки цього жанру (≈ 10–30 секунд, ≈ 15 МБ)"}">${tr(g.old ? "Оновити" : "Створити")}</button>`}
      </div>`).join("")}</div>
      <div class="proc-run"><button class="btn primary" data-g="all"${built === list.length ? " disabled" : ""} data-hint="Створити звуки всіх 18 жанрів одразу: кілька хвилин і ≈ 270 МБ на диску">${tr("Створити всі жанри")}</button>
        ${built ? `<button class="btn ghost" data-g="rmall" data-hint="Видалити з диска звуки всіх жанрів">${tr("Видалити всі")}</button>` : ""}
        <span class="muted" id="gnr-st"></span><div class="pbar"><div id="gnr-bar"></div></div></div>
    </div></div>`;
  m.hidden = false;
  m.onclick = async (e) => {
    const t = e.target.closest("[data-g],[data-build],[data-show],[data-rm]") || (e.target === m ? m : null);
    if (!t) return;
    if (t === m || t.dataset.g === "close") { m.hidden = true; return; }
    if (t.dataset.g === "all") return genreBuild("all");
    if (t.dataset.g === "rmall") {
      if (!await inkConfirm(tr("Видалити всі жанри"), `<p>${tr("Видалити з диска звуки всіх жанрових наборів? Їх можна створити знову будь-коли.")}</p><p class="muted small">${tr("Доріжки, куди ви вже вставили ці звуки, не постраждають.")}</p>`, tr("Видалити"), true)) return;
      await api.post("/api/soundbank/genre/remove", { id: "all" });
      await smpLoad(true);
      openGenrePacks();
      return;
    }
    if (t.dataset.build) return genreBuild(t.dataset.build);
    if (t.dataset.rm) {
      await api.post("/api/soundbank/genre/remove", { id: t.dataset.rm });
      await smpLoad(true);
      openGenrePacks();
      if (typeof sbxRender === "function") sbxRender();
      return;
    }
    if (t.dataset.show) {
      const g = (SMP.genres || []).find((x) => x.id === t.dataset.show);
      m.hidden = true;
      SMP.cat = g ? g.name : "";
      if (typeof sbxRender === "function") sbxRender();
    }
  };
}
async function genreBuild(id) {
  if (GNR.job) return toast(tr("Зачекайте, поки завершиться створення попереднього набору."), true);
  const st = () => document.getElementById("gnr-st"), bar = () => document.getElementById("gnr-bar");
  try {
    const r = await api.post("/api/soundbank/genre/build", { id });
    GNR.job = r.job;
    $$("#gnr-modal [data-build], #gnr-modal [data-g='all']").forEach((b) => b.disabled = true);
    let j;
    for (;;) {
      await new Promise((res) => setTimeout(res, 400));
      j = await api.get(`/api/process/${r.job}`);
      if (bar()) bar().style.width = Math.round((j.progress || 0) * 100) + "%";
      if (st()) st().textContent = `${tr("Створюю звуки…")} ${Math.round((j.progress || 0) * 100)}%`;
      if (j.status !== "running") break;
    }
    GNR.job = null;
    if (j.status === "error") throw new Error(j.error);
    toast(`${tr("Готово")}: ${j.result} ${tr("нових звуків. Вони у вкладці «Семпли й лупи», кожен жанр — окремою категорією.")}`);
  } catch (e) {
    GNR.job = null;
    toast(tr("Не вдалося створити звуки") + ": " + e.message, true);
  }
  await smpLoad(true);
  if (!genreModal().hidden) openGenrePacks();
  if (typeof sbxRender === "function") sbxRender();
}
