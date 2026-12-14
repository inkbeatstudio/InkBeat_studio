"use strict";
function prNum(x) {
  const v = x.toFixed(1);
  return typeof LANG !== "undefined" && LANG === "en" ? v : v.replace(".", ",");
}
function prSecName(s, i) {
  return s.name_ua || s.name || (s.kind ? tr(s.kind) : `${tr("Частина")} ${i + 1}`);
}
function prKind(s) {
  const k = String(s.arr_kind || s.kind || "").toLowerCase();
  if (/chorus|drop|приспів/.test(k)) return "chorus";
  if (/verse|куплет/.test(k)) return "verse";
  if (/intro|інтро|вступ/.test(k)) return "intro";
  if (/outro|кінц|аутро/.test(k)) return "outro";
  if (/bridge|бридж/.test(k)) return "bridge";
  return k || "other";
}
function prDensity(a, b) {
  let notes = 0, parts = 0;
  const P = period();
  for (const t of tracksAll()) {
    const m = mt(t.id);
    if (m.mute) continue;
    let on = false;
    if (t.has_audio && !t.virtual) for (const c of m.clips || []) if (!c.mute && c.start < b && c.start + c.dur / P > a) on = true;
    const ns = arranged(t);
    let k = 0;
    for (const n of ns) if (n[0] >= a && n[0] < b) k++;
    if (k) on = true;
    notes += k;
    if (on) parts++;
  }
  const bars = Math.max(1, (b - a) / S.B.timing.bpb);
  return { parts, perBar: notes / bars };
}
function prAnalyse() {
  const out = [], P = period(), bpb = S.B.timing.bpb;
  const secs = (typeof secList === "function" ? secList() : S.B.sections || []).filter((s) => s.end > s.start);
  const end = Math.max(S.B.end_beat || 0, arrEnd ? arrEnd() : 0);
  const total = end * P;
  const sec = (b) => b * P;
  const at = (b) => mmss(Math.max(0, b * P - S.B.timing.pad));
  if (total > 0) {
    if (total > 270) out.push({ lvl: "mid", t: tr("Довга пісня"), d: `${tr("Тривалість")} ${mmss(total)}. ${tr("Для стримінгу й радіо зазвичай 2:30–3:30: слухачі рідше перемикають, а пісня частіше потрапляє в плейлисти. Подумайте, чи не скоротити повтори або друге інтро.")}` });
    else if (total < 100 && secs.length > 1) out.push({ lvl: "low", t: tr("Коротка пісня"), d: `${tr("Тривалість")} ${mmss(total)}. ${tr("Для повноцінного релізу варто мати хоча б два приспіви; для тізера чи біта це нормально.")}` });
  }
  const chor = secs.filter((s) => prKind(s) === "chorus");
  const verse = secs.filter((s) => prKind(s) === "verse");
  const intro = secs.find((s) => prKind(s) === "intro");
  if (intro) {
    const ib = (intro.end - intro.start) / bpb, isec = sec(intro.end - intro.start);
    if (isec > 20 || ib > 16) out.push({ lvl: "mid", t: tr("Довге інтро"), d: `${tr("Інтро триває")} ${Math.round(isec)} ${tr("с")} (${Math.round(ib)} ${tr("тактів")}). ${tr("Слухач вирішує, чи слухати далі, за перші 10–15 секунд. Спробуйте скоротити інтро до 4–8 тактів або почати з хука.")}`, go: intro.start });
  }
  if (chor.length) {
    const first = chor[0], t0 = sec(first.start) - S.B.timing.pad;
    if (t0 > 60) out.push({ lvl: "mid", t: tr("Приспів пізно"), d: `${tr("Перший приспів починається на")} ${at(first.start)}. ${tr("У сучасних хітах він зазвичай звучить до 45–60-ї секунди. Скоротіть інтро чи перший куплет або додайте короткий хук на початку.")}`, go: first.start });
    if (verse.length) {
      const dv = verse.map((s) => prDensity(s.start, s.end)), dc = chor.map((s) => prDensity(s.start, s.end));
      const avg = (xs, k) => xs.reduce((a, x) => a + x[k], 0) / xs.length;
      const pr = avg(dc, "parts") - avg(dv, "parts"), nr = avg(dc, "perBar") / Math.max(0.1, avg(dv, "perBar"));
      if (pr < 1 && nr < 1.2) out.push({ lvl: "high", t: tr("Приспів не вибухає"), d: tr("У приспіві стільки ж партій і нот, скільки в куплеті, тож він звучить не яскравіше. Додайте в приспів пад, арпеджіо чи бек-вокал, підніміть мелодію вище — або, навпаки, приберіть щось із куплету."), go: chor[0].start });
      else out.push({ lvl: "ok", t: tr("Контраст куплету й приспіву є"), d: `${tr("У приспіві в середньому")} ${prNum(avg(dc, "parts"))} ${tr("партій проти")} ${prNum(avg(dv, "parts"))} ${tr("у куплеті.")}` });
    }
  } else if (secs.length >= 3) out.push({ lvl: "mid", t: tr("Не позначено приспів"), d: tr("Програма не бачить приспіву. Якщо він є, позначте частини в рядку секцій — так порадник, автоматизація й відео працюватимуть точніше.") });
  let run = 1;
  for (let i = 1; i < secs.length; i++) {
    const same = secs[i].group && secs[i].group === secs[i - 1].group;
    run = same ? run + 1 : 1;
    if (run === 3) out.push({ lvl: "mid", t: tr("Три однакові частини поспіль"), d: `${tr("Частини з")} ${at(secs[i - 2].start)} ${tr("до")} ${at(secs[i].end)} ${tr("однакові за будовою. Змініть щось у третій: прибрати барабани на 2 такти, нова партія, збивка чи зміна басу.")}`, go: secs[i].start });
  }
  const labels = new Set((typeof chordList === "function" ? chordList() : S.B.chords || []).map((c) => c.label).filter((l) => l && l !== "N"));
  if (labels.size && labels.size <= 2 && total > 60) out.push({ lvl: "low", t: tr("Мало акордів"), d: `${tr("У всій пісні лише")} ${labels.size} ${tr("акорди. Для трапу й техно це нормально; для пісні спробуйте іншу прогресію в приспіві або бриджі (кнопка «Гармонія»).")}` });
  const tracks = tracksAll().filter((t) => !mt(t.id).mute);
  const hasBass = tracks.some((t) => t.role === "bass" || t.kind === "bass");
  const hasDrums = tracks.some((t) => t.is_drums || t.kind === "drums" || t.role === "drums");
  const hasVoc = tracks.some((t) => t.kind === "vocals" || t.recorded);
  if (!hasBass && total > 30) out.push({ lvl: "mid", t: tr("Немає басу"), d: tr("Без басу пісня звучить «легко» на великих колонках і в навушниках. Додайте басову партію: «Інструменти» → «Генератор партій» або «Акомпанемент до мелодії».") });
  if (!hasDrums && total > 30 && !/балад|кіно|ембієнт|ballad|cine|ambient/i.test((S.B.project.title || "") + (S.B.project.genre_name || ""))) out.push({ lvl: "low", t: tr("Немає барабанів"), d: tr("Для танцювальних і поп-стилів ритм-секція — основа. Якщо це не задум, додайте барабани з «Генератора партій».") });
  if ((S.mix.lyrics || "").trim().length > 20 && !hasVoc) out.push({ lvl: "low", t: tr("Текст є, вокалу ще немає"), d: tr("Запишіть вокал у Вокальній студії (вкладка «По фразах») — мелодія-орієнтир підкаже ноти.") });
  const last = secs[secs.length - 1];
  if (last && prKind(last) !== "outro" && (last.end - last.start) / bpb <= 8 && prKind(last) === "chorus") out.push({ lvl: "low", t: tr("Пісня обривається на приспіві"), d: tr("Кінцівка на повному приспіві звучить різко. Додайте 2–4 такти аутро або плавне затухання (автоматизація гучності Master)."), go: last.start });
  if (!(S.mix.master.fx || []).some((f) => f.type === "limiter")) out.push({ lvl: "low", t: tr("Немає лімітера на Master"), d: tr("Перед релізом поставте лімітер на Master або скористайтеся «Помічником зведення» — він підкаже баланс і частоти.") });
  return out;
}
function openProducer() {
  if (!S.B) return;
  const list = prAnalyse();
  const order = { high: 0, mid: 1, low: 2, ok: 3 };
  list.sort((a, b) => order[a.lvl] - order[b.lvl]);
  const icon = { high: "●", mid: "●", low: "●", ok: "✓" };
  const m = sgModal("prod-modal", tr("Порадник продюсера"), `<p class="muted small">${tr("Порадник дивиться на будову пісні: тривалість, інтро, де з'являється приспів, контраст частин, повтори, гармонію й склад партій. Це поради, а не правила — жанр і задум важливіші.")}</p>
    ${list.length ? `<div class="pr-list">${list.map((x, i) => `<div class="pr-it pr-${x.lvl}"><i>${icon[x.lvl]}</i><div><b>${escapeHtml(x.t)}</b><span class="small">${escapeHtml(x.d)}</span></div>${x.go != null ? `<button class="btn ghost sm" data-prgo="${i}">${tr("Показати")}</button>` : ""}</div>`).join("")}</div>` : `<p>${tr("Зауважень немає.")}</p>`}
    <div class="row-end"><button class="btn ghost sm" id="pr-mix">${tr("Помічник зведення…")}</button></div>`);
  $$("[data-prgo]", m).forEach((b) => b.onclick = () => { const x = list[+b.dataset.prgo]; seek(x.go); if (typeof scrollToBeat === "function") scrollToBeat(x.go); });
  $("#pr-mix", m).onclick = () => { m.hidden = true; openMixAssistant(); };
}
