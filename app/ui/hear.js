"use strict";
const HR = { lang: "auto", last: null };
const HR_LANGS = [["auto", "Визначити автоматично"], ["uk", "Українська"], ["en", "English"], ["pl", "Polski"], ["de", "Deutsch"], ["fr", "Français"], ["es", "Español"], ["it", "Italiano"], ["pt", "Português"], ["be", "Беларуская"], ["cs", "Čeština"], ["tr", "Türkçe"], ["ja", "日本語"], ["ko", "한국어"], ["zh", "中文"]];
const HR_LOW = 0.5;

function hrAudioTracks() { return tracksAll().filter((t) => t.has_audio && !t.is_drums); }
function hrVocal() {
  const l = hrAudioTracks();
  return l.find((t) => t.kind === "vocals") || l.find((t) => /vocal|вокал|голос|vox|lead/i.test(t.name)) || l.find((t) => t.kind === "backing") || null;
}
function hrNoteTrack(voc) {
  const l = tracksAll().filter((t) => !t.is_drums && trackNotes(t).length);
  return (voc && l.find((t) => t.id === voc.id)) || l.find((t) => t.kind === "vocals" || t.role === "lead") || null;
}
function hrKey(s) { return String(s || "").toLowerCase().replace(/[’ʼ`]/g, "'").replace(/[^\p{L}\p{N}']+/gu, " ").trim(); }
function hrLyricLines(text) {
  return String(text || "").split(/\r?\n/).map((l) => l.trim()).filter((l) => l && !(typeof lyIsHeader === "function" ? lyIsHeader(l) : /^\[.*\]$/.test(l)) && !/^.{1,24}:$/.test(l));
}
function hrSim(a, b) {
  a = hrKey(a); b = hrKey(b);
  if (!a || !b) return 0;
  if (a === b) return 1;
  const A = new Set(a.split(" ")), B = new Set(b.split(" "));
  let k = 0;
  for (const w of A) if (B.has(w)) k++;
  return (2 * k) / (A.size + B.size);
}
function hrTimed() {
  const T = S.mix && S.mix.lyrtime;
  if (!T || !T.lines || !T.lines.length) return null;
  const lines = hrLyricLines(S.mix.lyrics);
  if (!lines.length) return null;
  if (lines.length === T.lines.length && lines.every((l, i) => hrSim(l, T.lines[i].text) >= 0.5)) {
    return T.lines.map((x, i) => {
      const same = lines[i].split(/\s+/).length === (x.wb || []).length;
      return { start: x.b0, end: x.b1 + 0.25, text: lines[i], wb: same ? x.wb : null };
    });
  }
  return null;
}
(function hrPhrases() {
  if (typeof vsPhrases !== "function") return;
  const base = vsPhrases;
  vsPhrases = function () {
    const t = hrTimed();
    if (t) return t;
    return base.apply(this, arguments);
  };
})();
function hrFmt(sec, sep) {
  sec = Math.max(0, sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = Math.floor(sec % 60), ms = Math.round((sec - Math.floor(sec)) * 1000);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}${sep}${String(Math.min(999, ms)).padStart(3, "0")}`;
}
function hrLrcT(sec) {
  sec = Math.max(0, sec);
  const m = Math.floor(sec / 60), s = sec - m * 60;
  return `${String(m).padStart(2, "0")}:${s.toFixed(2).padStart(5, "0")}`;
}
function hrExport(lines, kind) {
  if (kind === "srt") return lines.map((x, i) => `${i + 1}\n${hrFmt(x.t0, ",")} --> ${hrFmt(x.t1 + 0.2, ",")}\n${x.text}\n`).join("\n");
  if (kind === "vtt") return "WEBVTT\n\n" + lines.map((x) => `${hrFmt(x.t0, ".")} --> ${hrFmt(x.t1 + 0.2, ".")}\n${(x.words || [x.text]).map((w, k) => (k && x.ws && x.ws[k] ? `<${hrFmt(x.ws[k][0], ".")}>` : "") + w).join(" ")}\n`).join("\n");
  if (kind === "lrc") return `[ti:${(S.B && S.B.project.title) || ""}]\n` + lines.map((x) => `[${hrLrcT(x.t0)}]` + (x.words && x.ws ? x.words.map((w, k) => `<${hrLrcT(x.ws[k][0])}>${w}`).join(" ") : x.text)).join("\n") + "\n";
  return lines.map((x) => x.text).join("\n") + "\n";
}
async function hrSave(text, ext) {
  const name = `${(S.B.project.title || "Пісня").replace(/[\\/:*?"<>|]+/g, "_")} - текст.${ext}`;
  if (DESK.on) {
    const r = await api.post(`/api/project/${S.pid}/save_text`, { name, text, folder: "Текст" }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(r.error, true);
    return toast(`Збережено «${name}» у папці експорту проєкту → «Текст».`, false, ["Відкрити папку", () => api.post(`/api/project/${S.pid}/open_path`, { path: r.path })]);
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
}
function hrPlaceSyllables(lines, t) {
  if (!t || typeof lySplit !== "function") return 0;
  const notes = trackNotes(t).slice().sort((a, b) => a[0] - b[0]);
  const mono = [];
  for (const n of notes) if (!mono.length || n[0] > mono[mono.length - 1][0] + 0.02) mono.push(n);
  if (!mono.length) return 0;
  const map = [];
  let ni = 0, placed = 0;
  for (const ln of lines) {
    (ln.words || []).forEach((w, k) => {
      const wb = ln.wb && ln.wb[k];
      if (!wb) return;
      const syl = lySplit(w.replace(/[,.!?…:;«»"()]/g, ""));
      if (!syl.length) return;
      while (ni < mono.length && mono[ni][0] < wb[0] - 0.35) ni++;
      const mine = [];
      for (let j = ni; j < mono.length && mono[j][0] < wb[1] + 0.1; j++) mine.push(mono[j]);
      if (!mine.length) return;
      syl.forEach((s, q) => {
        const n = mine[Math.min(q, mine.length - 1)];
        if (q < mine.length) { map.push([+n[0].toFixed(4), s]); placed++; }
        else map[map.length - 1][1] = map[map.length - 1][1].replace(/-$/, "") + s;
      });
      ni += Math.min(mine.length, syl.length);
    });
  }
  if (!S.mix.syl) S.mix.syl = {};
  S.mix.syl[t.id] = map;
  return placed;
}
function hrApply(r, o) {
  pushUndo("текст пісні з голосу");
  const lines = r.lines.map((x) => ({ b0: x.b0, b1: x.b1, t0: x.t0, t1: x.t1, text: x.text, wb: x.wb, ws: x.ws, words: x.words }));
  if (o.text) {
    const old = (S.mix.lyrics || "").trim();
    const head = (t) => { const m2 = /^(.*?)(\s+\d+)?$/.exec(t || ""); return tr(m2[1]) + (m2[2] || ""); };
    const txt = r.blocks && r.blocks.length ? r.blocks.map((b) => head(b.title) + "\n" + b.lines.map((i) => r.lines[i].text).join("\n")).join("\n\n") : r.text;
    S.mix.lyrics = o.mode === "append" && old ? old + "\n\n" + txt : txt;
  }
  if (o.sync) S.mix.lyrtime = { lang: r.lang, lines, at: Date.now() };
  let syl = 0;
  if (o.notes) syl = hrPlaceSyllables(lines, findT(o.notes));
  if (typeof VS !== "undefined") VS.phr = null;
  saveMix();
  if (S.dockTab === "notes" && typeof renderDock === "function") renderDock();
  return syl;
}
function hrRender(r, box) {
  let words = 0, low = 0;
  const blocks = r.blocks && r.blocks.length ? r.blocks : [{ title: "", lines: r.lines.map((_, i) => i) }];
  const html = blocks.map((b) => `<div class="hr-block">${b.title ? `<div class="hr-bt">${escapeHtml(b.title)}</div>` : ""}${b.lines.map((i) => {
    const x = r.lines[i];
    const ws = (x.words || []).map((w, k) => { words++; const p = (x.probs || [])[k] ?? 1; if (p < HR_LOW) low++; return `<span class="${p < HR_LOW ? "hr-low" : ""}" ${p < HR_LOW ? `data-hint="Слово розчуто невпевнено (${Math.round(p * 100)}%). Перевірте його в тексті"` : ""}>${escapeHtml(w)}</span>`; }).join(" ");
    return `<div class="hr-line"><button class="hr-t" data-seek="${x.b0}" data-hint="Перейти до цього рядка в пісні">${hrLrcT(x.t0).slice(0, 5)}</button><div>${ws || escapeHtml(x.text)}</div></div>`;
  }).join("")}</div>`).join("");
  const name = (HR_LANGS.find((l) => l[0] === r.lang) || [r.lang, r.lang])[1];
  box.innerHTML = `<div class="hr-stat"><span>Мова: <b>${escapeHtml(name)}</b></span><span>Рядків: <b>${r.lines.length}</b></span><span>Слів: <b>${words}</b></span><span>Частин: <b>${blocks.length}</b></span>${low ? `<span class="hr-lowc" data-hint="Слова, підкреслені пунктиром, варто перевірити">Перевірити: <b>${low}</b></span>` : ""}</div><div class="hr-view">${html}</div>`;
  $$("[data-seek]", box).forEach((b) => b.onclick = () => { if (typeof seek === "function") seek(+b.dataset.seek); });
}
function openHear(o = {}) {
  if (!S.B || S.view !== "project") return toast("Спершу відкрийте проєкт.", true);
  const aud = hrAudioTracks();
  const voc = hrVocal();
  const nt = hrNoteTrack(voc);
  const hasText = !!(S.mix.lyrics || "").trim();
  let m = document.getElementById("hr-modal");
  if (!m) { m = document.createElement("div"); m.className = "modal"; m.id = "hr-modal"; document.body.appendChild(m); }
  m.innerHTML = `<div class="modal-card sg-card hr-card"><div class="modal-head"><h3>Текст пісні з голосу</h3><button class="x" data-close>&times;</button></div><div class="modal-body">
    <p>InkBeat прослухає вокал, запише слова, розділить текст на куплети й приспіви та поставить кожне слово точно під голос.</p>
    ${!voc ? `<div class="sg-warn soft">Окремої доріжки з вокалом не знайдено. Найкраще працює на відокремленому голосі: розберіть пісню на доріжки або виберіть доріжку з голосом нижче.</div>` : ""}
    <div class="sg-row">
      <label data-hint="Звідки слухати слова. Відокремлений вокал розпізнається найточніше">Голос <select id="hr-t">${aud.map((t) => `<option value="${escapeHtml(t.id)}" ${voc && t.id === voc.id ? "selected" : ""}>${escapeHtml(t.name)}</option>`).join("")}<option value="" ${voc ? "" : "selected"}>Уся пісня</option></select></label>
      <label data-hint="Якщо знаєте мову пісні, виберіть її — так слова розпізнаються точніше, а програма не сплутає мову">Мова <select id="hr-lang">${HR_LANGS.map(([k, n]) => `<option value="${k}" ${HR.lang === k ? "selected" : ""}>${escapeHtml(n)}</option>`).join("")}</select></label>
    </div>
    <div class="hr-opts">
      <label class="chk" data-hint="Розпізнаний текст з'явиться у вокальній студії, Майстерні тексту, суфлері й караоке"><input type="checkbox" id="hr-text" ${o.text === false ? "" : "checked"}> Записати як текст пісні ${hasText ? `<select id="hr-mode"><option value="replace">замість наявного</option><option value="append">в кінець наявного</option></select>` : ""}</label>
      <label class="chk" data-hint="Кожен рядок і кожне слово отримають точний час — для субтитрів у відео, караоке з підсвіткою слів і експорту SRT/LRC"><input type="checkbox" id="hr-sync" checked> Синхронні субтитри до кожного слова</label>
      <label class="chk" data-hint="Склади слів підпишуться під нотами вокальної партії: їх видно в піано-ролі, нотах, табах і MIDI" ${nt ? "" : 'title=""'}><input type="checkbox" id="hr-notes" ${nt ? "" : "disabled"}> Підписати ноти вокалу складами${nt ? ` («${escapeHtml(nt.name)}»)` : " (немає нот вокалу)"}</label>
    </div>
    <div id="hr-bar" hidden></div>
    <div id="hr-res" class="hr-res" hidden></div>
    <div class="row-end">
      <span class="muted small hr-tip">Пісня на 3 хвилини розпізнається за 1–3 хвилини з відеокартою і за 5–15 хвилин без неї.</span>
      <button class="btn ghost sm" id="hr-exp" hidden data-hint="Зберегти текст із часом: SRT і VTT — субтитри для відео, LRC — синхронний текст для плеєрів, TXT — просто текст">Зберегти ▾</button>
      <button class="btn ghost" id="hr-lab" hidden>Відкрити в Майстерні тексту</button>
      <button class="btn primary" id="hr-go">Розпізнати</button>
    </div></div></div>`;
  $$("[data-close]", m).forEach((b) => b.onclick = () => m.hidden = true);
  m.hidden = false;
  const go = $("#hr-go", m), bar = $("#hr-bar", m), res = $("#hr-res", m);
  const opts = () => ({ text: $("#hr-text", m).checked, mode: $("#hr-mode", m) ? $("#hr-mode", m).value : "replace", sync: $("#hr-sync", m).checked, notes: $("#hr-notes", m).checked && nt ? nt.id : null });
  const finish = (r) => {
    const syl = hrApply(r, opts());
    HR.last = r;
    go.textContent = "Розпізнати ще раз";
    $("#hr-exp", m).hidden = false;
    $("#hr-lab", m).hidden = !(typeof openLyricsLab === "function");
    const low = r.lines.reduce((a, x) => a + (x.probs || []).filter((p) => p < HR_LOW).length, 0);
    toast(`Готово: ${r.lines.length} рядків${syl ? `, ${syl} складів на нотах` : ""}.${low ? " Слова, підкреслені пунктиром, варто перевірити." : ""}`);
    if (o.onDone) o.onDone(r);
  };
  go.onclick = async () => {
    const t = findT($("#hr-t", m).value);
    HR.lang = $("#hr-lang", m).value;
    go.disabled = true; res.hidden = true;
    try {
      const body = { lang: HR.lang === "auto" ? null : HR.lang };
      if (t) { body.base = baseId(t); body.source = mt(t.id) ? mt(t.id).source : null; }
      const r = await sgJob(`/api/project/${S.pid}/lyrics_hear`, body, (f) => sgBar(bar, f, f < 0.08 ? "Готую модель і визначаю мову…" : "Слухаю вокал і записую слова…"));
      bar.hidden = true;
      if (!r.lines.length) throw new Error("Слів не розчуто. Виберіть доріжку з голосом або вкажіть мову пісні.");
      res.hidden = false;
      hrRender(r, res);
      finish(r);
    } catch (e) { bar.hidden = true; toast(e.message, true); }
    go.disabled = false;
  };
  $("#hr-lab", m).onclick = () => { m.hidden = true; openLyricsLab(); };
  $("#hr-exp", m).onclick = (e) => {
    const r = HR.last;
    if (!r) return;
    menu(e, [["Субтитри SRT (.srt)", () => hrSave(hrExport(r.lines, "srt"), "srt")], ["Субтитри з підсвіткою слів VTT (.vtt)", () => hrSave(hrExport(r.lines, "vtt"), "vtt")], ["Синхронний текст LRC (.lrc)", () => hrSave(hrExport(r.lines, "lrc"), "lrc")], ["Лише текст (.txt)", () => hrSave(r.text + "\n", "txt")]]);
  };
}
(function hrMenus() {
  const tools = MENUS["Інструменти"];
  MENUS["Інструменти"] = () => tools().concat([["Текст пісні з голосу: розпізнати, субтитри, SRT/LRC…", needProject(() => openHear())]]);
})();
