"use strict";
const SBLD = { text: null, voice: null, style: null };

function sbStoredText() {
  if (SBLD.text != null) return SBLD.text;
  try { return localStorage.getItem("inkbeat.sb.text") || ""; } catch (e) { return ""; }
}
function sbStore(text) {
  SBLD.text = text;
  try { localStorage.setItem("inkbeat.sb.text", text); } catch (e) {}
}

function openSongBuilder(prefill) {
  let m = document.getElementById("sb-modal");
  if (!m) {
    m = document.createElement("div");
    m.className = "modal";
    m.id = "sb-modal";
    document.body.appendChild(m);
  }
  const text = prefill != null ? prefill : (S.mix && S.mix.lyrics) || sbStoredText();
  const styles = typeof SG_PRESETS !== "undefined" ? SG_PRESETS.map((p, i) => [i, p.n]) : [];
  const voice = SBLD.voice || UIP.sbVoice || "male";
  m.innerHTML = `<div class="modal-card sb-card">
    <div class="modal-head"><h3>Пісня з мого тексту</h3><button class="x" data-sb="close">&times;</button></div>
    <div class="modal-body">
      <p class="muted small">Вставте текст пісні. Заголовки «Куплет», «Приспів», «Бридж» (або [Verse], [Chorus]) ділять його на частини. Без заголовків частини розділяйте порожнім рядком, а блок, що повторюється, стане приспівом. Програма порахує склади й наголоси, складе форму пісні й інструментал під цю форму, а потім напише вокальну мелодію під ваш голос, де наголошені склади припадають на сильні долі. Склади одразу підпишуться під нотами мелодії. Вийде звичайний редагований проєкт.</p>
      <textarea id="sb-text" class="sb-text" spellcheck="false" placeholder="Куплет 1&#10;Перший рядок&#10;Другий рядок&#10;&#10;Приспів&#10;…">${escapeHtml(text)}</textarea>
      <div class="sb-row">
        <label>Стиль <select id="sb-style">${styles.map(([i, n]) => `<option value="${i}" ${SBLD.style === i ? "selected" : ""}>${escapeHtml(tr(n))}</option>`).join("")}</select></label>
        <label data-hint="Мелодія буде в межах цього діапазону, щоб її було зручно співати">Голос <select id="sb-voice">
          <option value="low_male" ${voice === "low_male" ? "selected" : ""}>Низький чоловічий</option>
          <option value="male" ${voice === "male" ? "selected" : ""}>Чоловічий</option>
          <option value="female" ${voice === "female" ? "selected" : ""}>Жіночий</option>
          <option value="high_female" ${voice === "high_female" ? "selected" : ""}>Високий жіночий</option></select></label>
        <label class="pol-ok" data-hint="У приспіві додається доріжка бек-вокалу терцією нижче основної мелодії (звук хору)"><input type="checkbox" id="sb-harm" ${UIP.sbHarm === false ? "" : "checked"}> Бек-вокал у приспіві</label>
        <label>Темп <input id="sb-bpm" type="number" min="50" max="200" placeholder="авто" style="width:80px"></label>
        <label>Тональність <input id="sb-key" placeholder="авто" style="width:110px" data-hint="Наприклад: A minor, C major, Ре мінор"></label>
      </div>
      <div class="sb-row"><button class="btn ghost" data-sb="plan">Показати розбір тексту</button><button class="btn primary" data-sb="go">Створити пісню</button><span class="muted small" id="sb-st"></span></div>
      <div id="sb-plan" class="sb-plan" hidden></div>
    </div>
  </div>`;
  const ta = $("#sb-text", m);
  ta.oninput = () => sbStore(ta.value);
  const req = () => {
    const i = +$("#sb-style", m).value;
    SBLD.style = i;
    SBLD.voice = $("#sb-voice", m).value;
    UIP.sbVoice = SBLD.voice;
    UIP.sbHarm = $("#sb-harm", m).checked;
    saveUI();
    return { text: ta.value, preset: styles.length ? SG_PRESETS[i].n : null, voice: SBLD.voice, harmony: $("#sb-harm", m).checked, bpm: +$("#sb-bpm", m).value || null, key: $("#sb-key", m).value.trim() || null, title: (ta.value.split(/\n/).find((l) => l.trim() && !/^[\[(]?\s*(куплет|приспів|бридж|брідж|verse|chorus|bridge|інтро|intro|аутро|outro)/i.test(l.trim())) || "").trim().slice(0, 60) };
  };
  m.onclick = async (e) => {
    const b = e.target.closest("[data-sb]");
    if (!b) return;
    const k = b.dataset.sb;
    if (k === "close") { m.hidden = true; return; }
    if (!ta.value.trim()) return toast("Спершу вставте текст пісні.", true);
    if (k === "plan") return sbPlan(m, req());
    if (k === "go") return sbGo(m, req());
  };
  m.hidden = false;
  setTimeout(() => ta.focus(), 50);
}

const SB_KIND = { intro: "Інтро", verse: "Куплет", prechorus: "Пре-приспів", chorus: "Приспів", postchorus: "Після приспіву", bridge: "Бридж", outro: "Кінцівка" };

async function sbPlan(m, req) {
  const box = $("#sb-plan", m);
  const r = await api.post("/api/arrange/songbuilder/plan", { text: req.text }).catch((e) => ({ error: e.message }));
  if (r.error) return toast(r.error, true);
  box.innerHTML = `<p class="muted small">Жирним — наголошені склади: мелодія ставить їх на сильні долі. Якщо наголос визначено неправильно, поставте плюс після потрібної голосної (се+рце) або напишіть її великою літерою (сЕрце).</p>` + r.sections.map((s) => `<div class="sb-sec"><b>${escapeHtml(tr(SB_KIND[s.kind] || s.kind))}</b> <span class="muted small">${s.bars} ${tr("тактів")}</span>
    ${s.lines.map((l) => `<div class="sb-line">${l.syl.map((x, i) => l.stress[i] === 2 ? `<b>${escapeHtml(x)}</b>` : `<span>${escapeHtml(x)}</span>`).join(" ")} <span class="muted small">· ${l.syl.length}</span></div>`).join("")}</div>`).join("");
  box.hidden = false;
}

async function sbGo(m, req) {
  const st = $("#sb-st", m);
  const goBtn = $('[data-sb="go"]', m);
  goBtn.disabled = true;
  try {
    const r = await api.post("/api/arrange/songbuilder", req);
    if (r.error) throw new Error(r.error);
    let j;
    for (;;) {
      await new Promise((x) => setTimeout(x, 300));
      j = await api.get(`/api/process/${r.job}`);
      st.textContent = `${j.stage || ""} ${Math.round((j.progress || 0) * 100)}%`;
      if (j.status === "done") break;
      if (j.status === "error") throw new Error(j.error || tr("Не вдалося."));
      if (j.status === "cancelled") throw new Error(tr("Скасовано."));
    }
    const p = j.result.projects[0];
    st.textContent = "";
    m.hidden = true;
    await arrOpen(p.pid, null, null, p.title);
    toast(`${tr("Пісню створено")}: ${p.syllables} ${tr("складів розкладено по нотах доріжки «Вокальна мелодія»")}.`);
  } catch (e) {
    st.textContent = "";
    toast(e.message, true);
  } finally {
    goBtn.disabled = false;
  }
}
