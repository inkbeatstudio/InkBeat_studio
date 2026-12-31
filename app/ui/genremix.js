"use strict";
const GMX = { most: 3 };
function gmxState() {
  const st = UIP.hmInst || (UIP.hmInst = {});
  if (!Array.isArray(st.mix)) st.mix = [];
  return st;
}
function gmxOn() {
  return !!(UIP.hmInst || {}).mixOn;
}
function gmxList() {
  return gmxOn() ? gmxState().mix : [];
}
function gmxParts(n) {
  return n === 2 ? ["Ритм і будова", "Акорди, бас, хети й мелодія"] : ["Ритм і будова", "Акорди й бас", "Мелодія"];
}
function gmxShort(name) {
  const c = HM_CHIPS.find((x) => x[1] === name);
  return c ? c[0] : name;
}
function gmxSet(list) {
  gmxState().mix = list.slice(0, GMX.most);
  saveUI();
  gmxDraw();
  homeUnderstandSoon();
}
function gmxToggle(name) {
  const now = gmxList();
  if (now.includes(name)) return gmxSet(now.filter((x) => x !== name));
  if (now.length >= GMX.most) return toast(tr("Можна поєднати не більше трьох жанрів. Приберіть один, щоб додати інший."), true);
  gmxSet([...now, name]);
}
function gmxDraw() {
  const chips = $("#hm .hm-chips");
  if (!chips) return;
  let b = $("#hm-mixbtn");
  if (!b) {
    b = document.createElement("button");
    b.id = "hm-mixbtn";
    b.className = "chip";
    b.dataset.hint = tr("Поєднати два або три жанри в одній пісні: наприклад, хіп-хоп і трап");
    chips.append(b);
  }
  b.textContent = tr(gmxOn() ? "✓ Змішую жанри" : "＋ Змішати жанри");
  b.classList.toggle("on", gmxOn());
  let box = $("#hm-mix");
  if (!box) {
    box = document.createElement("div");
    box.id = "hm-mix";
    chips.after(box);
  }
  box.hidden = !gmxOn();
  if (!gmxOn()) return;
  const list = gmxList(), say = gmxParts(Math.max(2, list.length));
  $$("[data-gchip]", chips).forEach((x) => { x.classList.toggle("on", list.includes(x.dataset.gchip)); x.hidden = x.dataset.gid === "my_style"; });
  const names = (typeof SG_PRESETS !== "undefined" ? SG_PRESETS.map((x) => x.n) : []).filter((n) => !list.includes(n));
  box.innerHTML = `${list.map((n, i) => `<div class="gmx-row"><b>${i + 1}</b><span>${escapeHtml(tr(gmxShort(n)))}</span><i class="muted small">${escapeHtml(tr(say[i]))}</i>${i ? `<button class="hm-ico" data-up="${i}" title="${escapeHtml(tr("Підняти вище"))}" aria-label="${escapeHtml(tr("Підняти вище"))}">↑</button>` : ""}<button class="hm-ico" data-x="${i}" title="${escapeHtml(tr("Прибрати"))}" aria-label="${escapeHtml(tr("Прибрати"))}">&times;</button></div>`).join("")}
    ${list.length < 2 ? `<p class="muted small">${escapeHtml(tr(list.length ? "Виберіть ще один жанр." : "Натисніть два або три жанри. Перший задає ритм і будову."))}</p>` : ""}
    ${list.length < GMX.most ? `<select id="gmx-add"><option value="">${escapeHtml(tr("Додати інший жанр…"))}</option>${names.map((n) => `<option value="${escapeHtml(n)}">${escapeHtml(tr(n))}</option>`).join("")}</select>` : ""}`;
  $$("[data-x]", box).forEach((x) => x.onclick = (e) => { e.stopPropagation(); gmxSet(list.filter((_, i) => i !== +x.dataset.x)); });
  $$("[data-up]", box).forEach((x) => x.onclick = (e) => { e.stopPropagation(); const i = +x.dataset.up, a = list.slice(); [a[i - 1], a[i]] = [a[i], a[i - 1]]; gmxSet(a); });
  if ($("#gmx-add", box)) $("#gmx-add", box).onchange = (e) => { e.stopPropagation(); if (e.target.value) gmxToggle(e.target.value); };
}
function gmxPlace() {
  const chips = $("#hm .hm-chips");
  if (!chips) return;
  if (!chips.dataset.gmx) {
    chips.dataset.gmx = "1";
    chips.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.id === "hm-mixbtn") {
        e.stopPropagation();
        const st = gmxState();
        st.mixOn = !st.mixOn;
        if (st.mixOn && !st.mix.length && st.genre && st.genre !== "my_style") st.mix = [st.genre];
        saveUI();
        if (!st.mixOn) $$("[data-gchip]", chips).forEach((x) => { x.hidden = false; });
        gmxDraw();
        return homeUnderstand();
      }
      if (gmxOn() && b.dataset.gchip) {
        e.stopPropagation();
        gmxToggle(b.dataset.gchip);
      }
    }, true);
  }
  gmxDraw();
}
(function gmxInit() {
  const bind = homeBindInst;
  homeBindInst = function() { bind(); gmxPlace(); };
  addEventListener("load", () => setTimeout(gmxPlace, 0));
  const make = homeInstReq;
  homeInstReq = function() {
    const req = make(), list = gmxList();
    if (!list.length) return req;
    delete req.surprise;
    req.soft_preset = false;
    req.preset = list[0];
    if (list.length > 1) {
      req.genres = list.slice();
      req.preset = null;
      if (!req.title) req.title = list.map((x) => tr(gmxShort(x))).join(" + ").slice(0, 60);
    }
    return req;
  };
  const know = homeUnderstand;
  homeUnderstand = async function() {
    if (!gmxOn()) {
      const r = await know.apply(this, arguments);
      return r;
    }
    const list = gmxList(), st = UIP.hmInst, was = [st.genre, st.pin];
    try {
      st.genre = list[0] || "";
      st.pin = !!list.length;
      const p = know.apply(this, arguments);
      st.genre = was[0];
      st.pin = was[1];
      await p;
    } finally {
      st.genre = was[0];
      st.pin = was[1];
    }
    gmxDraw();
    const box = $("#hm-know .hm-kn");
    if (box && list.length > 1) box.textContent = list.map((x) => tr(gmxShort(x))).join(" + ");
  };
})();
