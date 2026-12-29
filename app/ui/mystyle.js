"use strict";
const MYS = { ready: false, count: 0 };
function mysPlace() {
  const box = $("#hm .hm-chips"), sel = $("#hm-genre");
  if (!box) return;
  const old = $("[data-gid='my_style']", box), on = (UIP.hmInst || {}).genre === "my_style";
  if (!MYS.ready) {
    if (old) old.remove();
    if (sel) { const o = $("option[value='my_style']", sel); if (o) o.remove(); }
    if (on) { UIP.hmInst = { ...UIP.hmInst, genre: "", pin: false }; saveUI(); homeUnderstand(); }
    return;
  }
  if (sel && !$("option[value='my_style']", sel)) {
    const o = document.createElement("option");
    o.value = "my_style";
    o.textContent = tr("Мій стиль");
    sel.insertBefore(o, sel.options[1] || null);
    if (on) sel.value = "my_style";
  }
  if (!old) {
    const b = document.createElement("button");
    b.className = "chip chip-mine" + (on ? " on" : "");
    b.dataset.gchip = "my_style";
    b.dataset.gid = "my_style";
    b.dataset.hint = tr("Нова пісня в стилі пісень, які ви дали програмі послухати");
    b.textContent = tr("Мій стиль");
    box.prepend(b);
  }
}
async function mysRefresh() {
  const r = await api.get("/api/arrange/learn").catch(() => null);
  if (!r) return;
  MYS.ready = !!r.style_ready;
  MYS.count = r.style || 0;
  mysPlace();
}
async function mysMidi(files, genre, step) {
  const good = [...files].filter((f) => /\.(mid|midi|zip)$/i.test(f.name) && !f.name.startsWith("."));
  if (!good.length) return null;
  if (!genre || genre === "auto") throw new Error("Виберіть жанр: для MIDI його треба вказати самому.");
  const fd = new FormData();
  fd.append("genre", genre);
  good.slice(0, 200).forEach((f) => fd.append("files", f, f.name));
  return sgJob("/api/arrange/learn/midi", fd, (p, j) => step(p, j.stage));
}
async function mysSend(files, genre, keep, step, known) {
  const good = [...files].filter((f) => LIKE_EXT.split(",").some((x) => f.name.toLowerCase().endsWith(x)) && !f.name.startsWith("."));
  const fresh = good.filter((f) => !known.has(f.name.replace(/\.[^.]+$/, "").toLowerCase())).slice(0, 60);
  let ok = 0, bad = 0;
  for (let i = 0; i < fresh.length; i++) {
    const f = fresh[i], name = f.name.replace(/\.[^.]+$/, "");
    step(i, fresh.length, name);
    try {
      const fd = new FormData();
      fd.append("genre", genre);
      fd.append("model", UIP.lnExact ? "best" : "6");
      fd.append("keep", keep ? "1" : "0");
      if (LIKE_PLAIN.test(f.name)) fd.append("files", f, f.name);
      else fd.append("files", DSP.encodeWav(await likeDecode(f)), name + ".wav");
      const r = await fetch("/api/arrange/learn/files", { method: "POST", body: fd }).then((x) => x.json());
      if (r.error) throw new Error(r.error);
      ok++;
    } catch (e) { bad++; console.warn(e); }
  }
  return { ok, bad, same: good.length - fresh.length, found: good.length };
}
async function mysSources(m) {
  const box = $("#ln-src", m);
  let r = await api.get("/api/arrange/sources").catch(() => null);
  if (!r || !box) return;
  const act = async (body) => {
    const x = await api.post("/api/arrange/sources", body).catch((e) => ({ error: e.message }));
    if (x.error) { toast(tr(x.error), true); return draw(); }
    r = x;
    draw();
  };
  const draw = () => {
    if (!box.isConnected) return;
    const w = r.watch, l = r.listens, c = r.commons, desk = typeof DESK !== "undefined" && DESK.on && DESK.api;
    const know = !c.on ? "" : c.old ? tr("Сервер ще не оновлено для спільних знань. Програма спробує пізніше.") : c.error ? tr("Зараз немає зв'язку, знання підуть пізніше.") : `${tr("Надіслано пісень")}: ${c.sent}. ${tr("Жанрів зі спільними знаннями")}: ${c.genres}.`;
    box.innerHTML = `<h4>${escapeHtml(tr("Вчитися самостійно"))}</h4>
      <label class="chk"><input type="checkbox" id="src-watch" ${w.on ? "checked" : ""} ${w.dir || desk ? "" : "disabled"}> ${escapeHtml(tr("Слухати пісні з моєї папки, коли комп'ютер вільний"))}</label>
      <div class="ln-sub"><span class="small" data-notr>${escapeHtml(w.dir || "")}</span> ${desk ? `<button class="btn ghost sm" id="src-dir">${escapeHtml(tr(w.dir ? "Інша папка" : "Вибрати папку"))}</button>` : `<input id="src-path" placeholder="C:\\Users\\...\\Music" value="${escapeHtml(w.dir)}"><button class="btn ghost sm" id="src-set">${escapeHtml(tr("Зберегти"))}</button>`}${w.dir ? `<span class="muted small">${escapeHtml(tr("Ще не прослухано"))}: ${w.left}</span>` : ""}</div>
      <h4>${escapeHtml(tr("Музика, яку я слухаю"))}</h4>
      <p class="muted small">${escapeHtml(tr("З історії прослуховувань програма дізнається лише улюблені жанри й частіше вибирає їх у «Здивуй мене». Звуку пісень там немає, тому звучанню вона вчиться з файлів. Підійде YouTube Music або ListenBrainz — безкоштовний відкритий щоденник прослуховувань."))}</p>
      <div class="ln-sub">${l.file ? `<b>YouTube Music</b> <span class="small">${l.file.genres.map((g) => `${escapeHtml(tr(g.name))} ${Math.round(g.share * 100)}%`).join(", ")}</span> <span class="muted small">${escapeHtml(tr("Прослуховувань"))}: ${l.file.plays}, ${escapeHtml(tr("виконавців"))}: ${l.file.artists}</span> <button class="btn ghost sm" id="src-yt">${escapeHtml(tr("Оновити"))}</button> <button class="btn ghost sm" id="src-yt-off">${escapeHtml(tr("Забути"))}</button>` : `<button class="btn ghost sm" id="src-yt">${escapeHtml(tr("Додати історію YouTube Music"))}</button>`}<input type="file" id="src-yt-f" accept=".zip,.json,.html" hidden></div>
      <p class="small" id="src-yt-msg" aria-live="polite" hidden></p>
      <details><summary class="small">${escapeHtml(tr("Де взяти файл YouTube Music"))}</summary><ol class="small"><li>${escapeHtml(tr("Відкрийте takeout.google.com і зніміть усі позначки."))}</li><li>${escapeHtml(tr("Позначте «YouTube та YouTube Music», а серед даних залиште лише історію."))}</li><li>${escapeHtml(tr("Створіть експорт і дочекайтеся листа від Google."))}</li><li>${escapeHtml(tr("Завантажте архів і виберіть його тут, розпаковувати не треба."))}</li></ol><p class="muted small">${escapeHtml(tr("Файл читається на вашому комп'ютері. В інтернет ідуть лише імена виконавців — до відкритої бази MusicBrainz, щоб дізнатися жанри."))}</p></details>
      <div class="ln-sub">${l.name ? `<b data-notr>${escapeHtml(l.name)}</b> <span class="small">${l.genres.map((g) => `${escapeHtml(tr(g.name))} ${Math.round(g.share * 100)}%`).join(", ")}</span> <button class="btn ghost sm" id="src-lb-off">${escapeHtml(tr("Від'єднати"))}</button>` : `<input id="src-lb" maxlength="64" placeholder="${escapeHtml(tr("Ім'я користувача ListenBrainz"))}"><button class="btn ghost sm" id="src-lb-on">${escapeHtml(tr("Підключити"))}</button>`}</div>
      ${c.ready ? `<h4>${escapeHtml(tr("Спільні знання"))}</h4>
      <label class="chk"><input type="checkbox" id="src-share" ${c.on ? "checked" : ""}> ${escapeHtml(tr("Обмінюватися вивченим з іншими користувачами"))}</label>
      <p class="muted small">${escapeHtml(tr("На сервер ідуть лише числа: як часто трапляються ритми, послідовності акордів і кроки мелодії, баланс звуку, темп і жанр. Звук, ноти підряд, назви пісень і ваше ім'я не надсилаються. У відповідь ви отримуєте знання, зібрані щонайменше від трьох людей або від наставника програми."))}</p>
      <div class="ln-sub">${c.teacher ? `<b>${escapeHtml(tr("Режим наставника ввімкнено"))}</b> <span class="muted small">${escapeHtml(tr("Ваші пісні вчать програму в усіх користувачів. Для жанру досить трьох."))}</span> <button class="btn ghost sm" id="src-t-off">${escapeHtml(tr("Вимкнути"))}</button>` : `<details><summary class="small">${escapeHtml(tr("У мене є ключ наставника"))}</summary><div class="ln-sub"><input id="src-key" type="password" autocomplete="off" placeholder="${escapeHtml(tr("Ключ із сервера"))}"><button class="btn ghost sm" id="src-t-on">${escapeHtml(tr("Увімкнути"))}</button></div></details>`}</div>
      <p class="small">${escapeHtml(know)} ${c.on ? `<button class="btn ghost sm" id="src-forget">${escapeHtml(tr("Видалити мої знання із сервера"))}</button>` : ""}</p>` : ""}`;
    const on = (id, f) => { const e = $(id, box); if (e) e.onclick = f; };
    $("#src-watch", box).onchange = async (e) => {
      if (e.target.checked && !w.dir && desk) { const p = await deskPaths(() => DESK.api.open_folder()); return p && p[0] ? act({ folder: p[0], watch: true }) : draw(); }
      act({ watch: e.target.checked });
    };
    on("#src-dir", async () => { const p = await deskPaths(() => DESK.api.open_folder()); if (p && p[0]) act({ folder: p[0], watch: true }); });
    on("#src-set", () => act({ folder: $("#src-path", box).value.trim(), watch: !!$("#src-path", box).value.trim() }));
    on("#src-lb-on", () => { const v = $("#src-lb", box).value.trim(); if (v) act({ listens: v }); });
    on("#src-yt", () => $("#src-yt-f", box).click());
    on("#src-yt-off", () => act({ history: false }));
    $("#src-yt-f", box).onchange = async (e) => {
      const f = e.target.files[0], msg = $("#src-yt-msg", box), b = $("#src-yt", box);
      if (!f) return;
      b.disabled = true;
      msg.hidden = false;
      msg.textContent = tr("Читаю історію…");
      const fd = new FormData();
      fd.append("file", f);
      try {
        const l2 = await sgJob("/api/arrange/history", fd, (p, j) => { msg.textContent = `${tr(j.stage || "Читаю історію…")} ${Math.round(p * 100)}%`; });
        r = { ...r, listens: l2 };
        toast(tr("Готово. «Здивуй мене» тепер частіше вибиратиме ваші жанри."));
      } catch (x) { toast(tr(x.message), true); }
      draw();
    };
    on("#src-lb-off", () => act({ listens: "" }));
    on("#src-t-on", () => { const v = $("#src-key", box).value.trim(); if (v) act({ teacher: v }); });
    on("#src-t-off", () => act({ teacher: "" }));
    on("#src-forget", () => act({ forget: true }));
    if ($("#src-share", box)) $("#src-share", box).onchange = (e) => act({ share: e.target.checked });
  };
  draw();
}
(function mysInit() {
  const bind = homeBindInst;
  homeBindInst = function() { bind(); mysPlace(); };
  const re = homeRefresh;
  homeRefresh = async function() { const r = await re.apply(this, arguments); mysRefresh(); return r; };
  addEventListener("load", () => setTimeout(mysRefresh, 1500));
})();
