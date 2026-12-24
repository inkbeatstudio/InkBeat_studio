"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ROOT = path.resolve(__dirname, "..");
const UI = path.join(ROOT, "app", "ui");
const sandbox = {
  window: {}, console, Map, Set, WeakMap, RegExp, JSON, Math, String, Array, Object,
  localStorage: { getItem: () => "en", setItem() {} },
  navigator: { language: "en" },
  document: { documentElement: {}, addEventListener() {}, querySelectorAll: () => [], createElement: () => ({}) },
  MutationObserver: class { observe() {} },
  Element: function () {}, HTMLElement: function () {}, Node: function () {}, CanvasRenderingContext2D: function () {},
  location: { reload() {} },
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(UI, "i18n_en.js"), "utf8"), sandbox);
vm.runInContext(fs.readFileSync(path.join(UI, "i18n.js"), "utf8") + "\nthis.__tr = tr; this.__I18N = I18N;", sandbox);
sandbox.__I18N.on = true;
const CYR = /[А-Яа-яІіЇїЄєҐґ]/;
const RX = /"((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)'|`((?:[^`\\]|\\.)*)`/g;
const skip = new Set(["i18n_en.js", "i18n.js"]);
const only = process.argv.slice(2).filter((a) => !a.startsWith("--"));
const files = (only.length ? only.map((f) => path.basename(f)) : fs.readdirSync(UI)).filter((f) => f.endsWith(".js") && !skip.has(f));
const miss = new Map();
for (const f of files) {
  const src = fs.readFileSync(path.join(UI, f), "utf8");
  let m;
  RX.lastIndex = 0;
  while ((m = RX.exec(src))) {
    const raw = m[1] ?? m[2] ?? m[3] ?? "";
    const parts = m[3] !== undefined ? raw.split(/\$\{(?:[^{}]|\{[^{}]*\})*\}/) : [raw];
    for (let p of parts) {
      p = p.replace(/<[^>]+>/g, " ").replace(/\\n/g, " ").replace(/\\(.)/g, "$1");
      for (const seg of p.split(/\s{2,}|[|]/)) {
        const s = seg.trim();
        if (!s || !CYR.test(s) || (s.match(/\p{L}/gu) || []).length < 3 || /\]\/g|\[\^|\(\?=|\.replace\(|^[БПц. ]+$/.test(s)) continue;
        const out = sandbox.__tr(s);
        if (process.argv.includes("--strict") ? CYR.test(out) : out === s) {
          const line = src.slice(0, m.index).split("\n").length;
          if (!miss.has(s)) miss.set(s, `${f}:${line}`);
        }
      }
    }
  }
}
if (process.argv.includes("--json")) {
  process.stdout.write(JSON.stringify(Object.fromEntries([...miss].map(([k, v]) => [k, v])), null, 1));
} else {
  for (const [s, at] of miss) console.log(`${at}\t${s}`);
  console.error(`${miss.size} неперекладених рядків`);
}
