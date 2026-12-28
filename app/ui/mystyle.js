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
      fd.append("model", S.model || "best");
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
(function mysInit() {
  const bind = homeBindInst;
  homeBindInst = function() { bind(); mysPlace(); };
  const re = homeRefresh;
  homeRefresh = async function() { const r = await re.apply(this, arguments); mysRefresh(); return r; };
  addEventListener("load", () => setTimeout(mysRefresh, 1500));
})();
