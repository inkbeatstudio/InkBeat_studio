"use strict";
const STR = { lib: null };
function strLib() {
  if (STR.lib) return STR.lib;
  STR.lib = new Promise((resolve, reject) => {
    if (typeof SignalsmithStretch === "function") return resolve(SignalsmithStretch);
    const s = document.createElement("script");
    s.src = "/ui/vendor/stretch.js";
    s.onload = () => (typeof SignalsmithStretch === "function" ? resolve(SignalsmithStretch) : reject(new Error(tr("Модуль темпу й тону не запустився"))));
    s.onerror = () => reject(new Error(tr("Модуль темпу й тону не завантажився")));
    document.head.appendChild(s);
  }).catch((e) => { STR.lib = null; throw e; });
  return STR.lib;
}
async function strNode(ctx, channels = 2) {
  const make = await strLib();
  return make(ctx, { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [channels] });
}
function strChannels(buf) {
  const out = [];
  for (let c = 0; c < Math.max(2, buf.numberOfChannels); c++) out.push(buf.getChannelData(Math.min(c, buf.numberOfChannels - 1)).slice());
  return out.slice(0, 2);
}
class StretchPlayer {
  constructor(ctx, dest) {
    this.ctx = ctx;
    this.dest = dest || ctx.destination;
    this.parts = [];
    this.rate = 1;
    this.semis = 0;
    this.formant = true;
    this.loop = false;
    this.dur = 0;
    this.playing = false;
    this.pos = 0;
    this.onEnd = null;
    this.timer = 0;
  }
  async load(buffers) {
    this.release();
    const list = buffers.filter(Boolean);
    this.dur = Math.max(0, ...list.map((b) => b.buffer.duration));
    for (const it of list) {
      const node = await strNode(this.ctx, 2);
      await node.addBuffers(strChannels(it.buffer));
      node.connect(this.dest);
      this.parts.push({ node, pitch: it.pitch !== false });
    }
    if (this.parts.length) this.parts[0].node.setUpdateInterval(0.05, (t) => { this.pos = t; });
    return this;
  }
  params(extra) {
    return this.parts.map((p) => Object.assign({
      rate: this.rate, semitones: p.pitch ? this.semis : 0, formantCompensation: this.formant && p.pitch,
      loopStart: 0, loopEnd: this.loop ? this.dur : 0,
    }, extra || {}));
  }
  start(from = 0) {
    if (!this.parts.length) return;
    const when = this.ctx.currentTime + 0.12;
    const ps = this.params({ active: true, input: from, output: when });
    this.parts.forEach((p, i) => p.node.schedule(ps[i]));
    this.pos = from;
    this.playing = true;
    clearInterval(this.timer);
    this.timer = setInterval(() => {
      if (this.playing && !this.loop && this.pos >= this.dur - 0.02) {
        this.stop();
        if (this.onEnd) this.onEnd();
      }
    }, 100);
  }
  set(o) {
    Object.assign(this, o);
    if (!this.playing) return;
    const ps = this.params({ output: this.ctx.currentTime + 0.05 });
    this.parts.forEach((p, i) => p.node.schedule(ps[i]));
  }
  stop() {
    this.playing = false;
    clearInterval(this.timer);
    for (const p of this.parts) try { p.node.stop(); } catch (e) {}
  }
  release() {
    this.stop();
    for (const p of this.parts) try { p.node.disconnect(); } catch (e) {}
    this.parts = [];
  }
}
const LIVEKEY = { node: null, semis: 0, busy: false };
async function liveKeySet(semis) {
  const A = ensureCtx();
  LIVEKEY.semis = +semis || 0;
  if (!LIVEKEY.semis) {
    if (LIVEKEY.node) {
      try { A.out.disconnect(); } catch (e) {}
      A.out.connect(A.ctx.destination);
      try { LIVEKEY.node.disconnect(); LIVEKEY.node.stop(); } catch (e) {}
      LIVEKEY.node = null;
    }
    liveKeyBadge();
    return;
  }
  if (!LIVEKEY.node) {
    if (LIVEKEY.busy) return;
    LIVEKEY.busy = true;
    try {
      const node = await strNode(A.ctx, 2);
      try { A.out.disconnect(); } catch (e) {}
      A.out.connect(node);
      node.connect(A.ctx.destination);
      node.start();
      LIVEKEY.node = node;
    } finally {
      LIVEKEY.busy = false;
    }
  }
  LIVEKEY.node.schedule({ semitones: LIVEKEY.semis, formantCompensation: true });
  liveKeyBadge();
}
function liveKeyBadge() {
  const b = document.getElementById("t-tk");
  if (!b) return;
  b.classList.toggle("on", !!LIVEKEY.semis);
  b.dataset.live = LIVEKEY.semis ? (LIVEKEY.semis > 0 ? "+" : "") + LIVEKEY.semis : "";
}
