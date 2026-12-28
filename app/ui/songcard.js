"use strict";
const CARD_SEC = { intro: "Вступ", verse: "Куплет", prechorus: "Передприспів", chorus: "Приспів", postchorus: "Після приспіву", drop: "Дроп", build: "Наростання", breakdown: "Спад", bridge: "Брідж", outro: "Кінцівка" };
const CARD_KIND = { vocals: "вокал", drums: "ударні", bass: "бас", guitar: "гітара", piano: "клавіші", strings: "струнні", synth: "синтезатори", other: "інші інструменти", brass: "духові", pad: "пади", lead: "мелодія" };
function songCardFind(st, pid) {
  for (const g of st.genres) { const s = g.songs.find((x) => x.pid === pid); if (s) return { g, s }; }
  return null;
}
function songCard(pid, st, done) {
  const f = songCardFind(st, pid);
  if (!f) return;
  const i = f.s.info;
  if (!i) return toast(tr("Цю пісню вивчено раніше, тож паспорта в неї немає. Додайте її ще раз."));
  const row = (a, b) => (b ? `<div class="sc-r"><span class="muted">${escapeHtml(tr(a))}</span><span>${b}</span></div>` : "");
  const time = `${Math.floor(i.seconds / 60)}:${String(i.seconds % 60).padStart(2, "0")}`, all = [...new Map([...(i.guess || []), ...st.all].map((g) => [g.id, g])).values()];
  const ch = Object.entries(i.chords || {}).map(([k, v]) => `${escapeHtml(tr(CARD_SEC[k] || k))}: <b data-notr>${escapeHtml(v.join(" – "))}</b>`).join("<br>");
  const m = careModalBox("song-card", f.s.title, `<div class="sc-top"><b>${escapeHtml(tr(f.g.name))}</b>${f.s.sure ? ` <span class="muted small">${escapeHtml(tr("жанр підтверджено"))}</span>` : ` <span class="muted small">${escapeHtml(tr("упевненість"))} ${i.sure}%</span>`}</div>
    ${row("Настрій", escapeHtml((i.mood || []).map(tr).join(", ")))}
    ${row("Темп", `${i.bpm} BPM · ${escapeHtml(i.meter)}`)}${row("Тональність", `<span data-notr>${escapeHtml(i.key)}</span>`)}${row("Акорди", ch)}
    ${row("Звучить", escapeHtml((i.parts || []).map((k) => tr(CARD_KIND[k] || k)).join(", ")))}
    ${row("Форма", `<span class="sc-form">${(i.form || []).map(([k, n]) => `<i style="flex:${n}" data-k="${escapeHtml(k)}" data-hint="${escapeHtml(tr(CARD_SEC[k] || k))}: ${n} ${escapeHtml(tr("тактів"))}">${escapeHtml(tr(CARD_SEC[k] || k))}</i>`).join("")}</span>`)}
    ${i.melody ? row("Мелодія", `${i.melody.notes} ${escapeHtml(tr("нот на такт"))} · ${escapeHtml(tr("діапазон"))} ${i.melody.range} ${escapeHtml(tr("півтонів"))}`) : ""}
    ${row("Гучність", i.lufs != null ? `${i.lufs} LUFS` : "")}${row("Тривалість", time)}${row("Альбом", i.album ? `<span data-notr>${escapeHtml(i.album)}${i.year ? `, ${escapeHtml(i.year)}` : ""}</span>` : "")}
    <h4>${escapeHtml(tr("Жанр правильний?"))}</h4>
    <div class="hm-chips">${(i.guess || []).map((g) => `<button class="chip ${g.id === f.g.id ? "on" : ""}" data-to="${escapeHtml(g.id)}">${escapeHtml(tr(g.name))}</button>`).join("")}</div>
    <div class="ln-sub"><select id="sc-g">${all.map((g) => `<option value="${escapeHtml(g.id)}" ${g.id === f.g.id ? "selected" : ""}>${escapeHtml(tr(g.name))}</option>`).join("")}</select><button class="btn primary" id="sc-ok">${escapeHtml(tr("Підтвердити жанр"))}</button></div>
    <p class="muted small">${escapeHtml(tr("Кожне підтвердження вчить програму точніше розпізнавати наступні пісні."))}</p>`);
  const to = async (g) => {
    const r = await api.post("/api/arrange/learn", { move: pid, genre: g }).catch((e) => ({ error: e.message }));
    if (r.error) return toast(tr(r.error), true);
    m.hidden = true;
    toast(tr("Збережено."));
    done(r);
  };
  $$("[data-to]", m).forEach((b) => { b.onclick = () => to(b.dataset.to); });
  $("#sc-ok", m).onclick = () => to($("#sc-g", m).value);
}
