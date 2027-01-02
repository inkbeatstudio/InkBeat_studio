#include "inkbeat/paths.hpp"
#include "inkbeat/render.hpp"

#include <atomic>
#include <condition_variable>
#include <exception>
#include <functional>
#include <mutex>
#include <thread>
#include <algorithm>
#include <cmath>
#include <functional>
#include <optional>
#include <limits>
#include <map>
#include <deque>
#include <mutex>
#include <memory>
#include <set>

#include "inkbeat/dsp.hpp"
#include "inkbeat/fx.hpp"

namespace inkbeat {

namespace {

constexpr size_t kQuantum = 128;

struct NoteSink {
    virtual ~NoteSink() = default;
    virtual void addMono(size_t at, const float* x, size_t n) = 0;
    virtual void addStereo(size_t at, const float* xl, const float* xr, size_t n) = 0;
};

struct Bus2 : NoteSink {
    std::vector<float> l, r;
    std::vector<uint8_t> stereo;
    void init(size_t n) {
        l.assign(n, 0.0f);
        r.assign(n, 0.0f);
        stereo.assign(n / kQuantum + 1, 0);
    }
    void clear() {
        std::fill(l.begin(), l.end(), 0.0f);
        std::fill(r.begin(), r.end(), 0.0f);
        std::fill(stereo.begin(), stereo.end(), 0);
    }
    size_t size() const { return l.size(); }
    void addMono(size_t at, const float* x, size_t n) override {
        const size_t end = std::min(size(), at + n);
        for (size_t i = at; i < end; ++i) {
            l[i] += x[i - at];
            r[i] += x[i - at];
        }
    }
    void addStereo(size_t at, const float* xl, const float* xr, size_t n) override {
        const size_t end = std::min(size(), at + n);
        for (size_t i = at; i < end; ++i) {
            l[i] += xl[i - at];
            r[i] += xr[i - at];
        }
        if (end > at)
            for (size_t q = at / kQuantum; q <= (end - 1) / kQuantum; ++q) stereo[q] = 1;
    }
};

uint64_t mixHash(uint64_t a, uint64_t b) {
    uint64_t x = a ^ (b + 0x9E3779B97F4A7C15ull + (a << 6) + (a >> 2));
    x ^= x >> 33;
    x *= 0xff51afd7ed558ccdull;
    x ^= x >> 33;
    return x;
}

uint64_t strHash(const std::string& s) {
    uint64_t h = 1469598103934665603ull;
    for (unsigned char c : s) h = (h ^ c) * 1099511628211ull;
    return h;
}

class NoiseTable {
public:
    NoiseTable(double sr, uint64_t seed) {
        const size_t n = static_cast<size_t>(std::floor(sr * 2.05));
        Rng rng(seed);
        for (auto* ch : {&l_, &r_}) {
            ch->resize(n);
            for (auto& v : *ch) v = static_cast<float>(rng.bipolar());
        }
    }
    float left(size_t i) const { return l_[i % l_.size()]; }
    float right(size_t i) const { return r_[i % r_.size()]; }
    size_t size() const { return l_.size(); }

private:
    std::vector<float> l_, r_;
};

struct Context {
    double sr;
    double from;
    double period;
    size_t frames;
    uint64_t seed;
    const NoiseTable* noise;
    RenderReport* report;
};

size_t frameAt(double t, double sr) { return static_cast<size_t>(std::max(0.0, std::ceil(t * sr - 1e-9))); }

size_t sourceStartFrame(double t, double sr) { return static_cast<size_t>(std::max(0.0, std::ceil(t * sr - 5e-4))); }

std::vector<float> alignStartQuantum(const std::vector<float>& ext, size_t off, size_t n) {
    std::vector<float> v(n);
    const size_t head = kQuantum - off;
    for (size_t i = 0; i < n; ++i) v[i] = i < head ? ext[i] : ext[i + off];
    return v;
}

std::vector<float> oscParam(const ParamTimeline& p, size_t s0, size_t n, double sr) {
    const size_t off = s0 % kQuantum;
    std::vector<float> ext(n + off);
    p.render(static_cast<double>(s0 - off) / sr, sr, n + off, ext.data());
    return alignStartQuantum(ext, off, n);
}

std::vector<float> oscInput(const std::vector<float>& x, size_t s0) {
    const size_t off = s0 % kQuantum;
    std::vector<float> ext(x.size() + off, 0.0f);
    std::copy(x.begin(), x.end(), ext.begin() + static_cast<long>(off));
    return alignStartQuantum(ext, off, x.size());
}

std::vector<float> modCents(const Note& nt, double t0, double dur, size_t s0, size_t n, double sr) {
    const bool vib = std::any_of(nt.vib.begin(), nt.vib.end(), [](const auto& p) { return p.second > 0.5; });
    if (nt.bend.empty() && !vib) return {};
    std::vector<float> m(n, 0.0f), tmp(n);
    const double start = static_cast<double>(s0) / sr;
    if (!nt.bend.empty()) {
        ParamTimeline b(1);
        b.setValueAtTime(nt.bend[0].second, t0);
        for (const auto& [t, c] : nt.bend)
            if (t > t0) b.linearRampToValueAtTime(c, t);
        b.render(start, sr, n, tmp.data());
        for (size_t i = 0; i < n; ++i) m[i] += tmp[i];
    }
    if (vib) {
        ParamTimeline g(1);
        g.setValueAtTime(nt.vib[0].second, t0);
        for (const auto& [t, c] : nt.vib)
            if (t > t0) g.linearRampToValueAtTime(c, t);
        g.render(start, sr, n, tmp.data());
        const double subT = (static_cast<double>(s0) - t0 * sr) / sr;
        Oscillator lfo(Wave::Sine, 5.6 * subT);
        for (size_t i = 0; i < n; ++i) m[i] += static_cast<float>(lfo.next(5.6, sr) * tmp[i]);
    }
    const size_t stop = frameAt(t0 + dur + 3, sr);
    for (size_t i = 0; i < n; ++i)
        if (s0 + i >= stop) m[i] = 0;
    return m;
}

float krateCents(const std::vector<float>& m, size_t s0, size_t i) {
    if (m.empty()) return 0;
    const size_t q = (s0 + i) / kQuantum * kQuantum;
    return q >= s0 ? m[q - s0] : 0.0f;
}

void renderSynth(const Context& c, const SynthSpec& P, int pitch, double vel, double t0, double dur, NoteSink& out, uint64_t noteSeed, const Note* nt = nullptr) {
    const double sr = c.sr;
    const double f0 = mtof(pitch);
    const int uni = std::max(1, P.unison);
    const double spread = P.spread;
    const bool hd = P.hd && uni >= 3;
    static const double SPR[7] = {-1, -0.62, -0.32, 0, 0.3, 0.6, 1};
    const double tOff = t0 + std::max(0.02, dur);
    const double end = tOff + P.amp.r * 1.2 + 0.05;
    const size_t s0 = frameAt(t0, sr);
    const size_t s1 = std::min(c.frames, frameAt(end, sr));
    if (s1 <= s0) return;
    const size_t n = s1 - s0;
    const double start = static_cast<double>(s0) / sr;

    const double subT = (static_cast<double>(s0) - t0 * sr) / sr;
    const std::vector<float> mc = nt ? modCents(*nt, t0, dur, s0, n, sr) : std::vector<float>();
    const std::vector<float> mcA = mc.empty() ? mc : oscInput(mc, s0);
    std::vector<double> mRatio;
    if (!mcA.empty()) {
        mRatio.resize(n);
        for (size_t i = 0; i < n; ++i) mRatio[i] = std::pow(2.0, mcA[i] / 1200.0);
    }
    std::vector<float> dry(n, 0.0f);
    std::vector<float> detBuf(n), fmBuf(n);
    bool fmUsed = false;
    for (size_t oi = 0; oi < P.osc.size(); ++oi) {
        const OscSpec& o = P.osc[oi];
        if (!o.gain) continue;
        const bool withFm = P.fmIndex > 0 && oi == 0;
        if (withFm) {
            ParamTimeline mg(0);
            mg.setValueAtTime(P.fmIndex * f0, t0);
            mg.setTargetAtTime(P.fmIndex * f0 * P.fmSustain, t0, std::max(0.01, P.fmDecay / 3));
            mg.render(start, sr, n, fmBuf.data());
            Oscillator mod(Wave::Sine, f0 * P.fmRatio * subT);
            for (size_t i = 0; i < n; ++i) fmBuf[i] *= mod.next(f0 * P.fmRatio * (mRatio.empty() ? 1.0 : mRatio[i]), sr);
            fmBuf = oscInput(fmBuf, s0);
            fmUsed = true;
        }
        for (int u = 0; u < uni; ++u) {
            const double pos = hd && uni == 7 ? SPR[u] : (uni > 1 ? (static_cast<double>(u) / (uni - 1) - 0.5) * 2 : 0);
            double phase = 0;
            if (hd && o.type == "sawtooth") phase = std::round(std::fmod(u * 0.6180339 + pitch * 0.137, 1.0) * 16) / 16.0;
            const double det = o.detune + pos * spread * 0.5;
            const double det0 = det + (P.pitchSemi ? P.pitchSemi * 100 : 0);
            Oscillator osc(waveFromName(o.type), phase + f0 * std::pow(2.0, o.oct) * std::pow(2.0, det0 / 1200.0) * subT);
            ParamTimeline detune(det);
            if (P.pitchSemi) {
                detune.setValueAtTime(det + P.pitchSemi * 100, t0);
                detune.setTargetAtTime(det, t0, std::max(5e-3, P.pitchDecay / 3));
            }
            detBuf = oscParam(detune, s0, n, sr);
            if (!mcA.empty())
                for (size_t i = 0; i < n; ++i) detBuf[i] += mcA[i];
            const double base = f0 * std::pow(2.0, o.oct);
            const double gain = o.gain / std::sqrt(static_cast<double>(uni)) * (hd && pos == 0 ? 1.25 : 1.0);
            float lastDet = std::numeric_limits<float>::quiet_NaN();
            double ratio = 1;
            for (size_t i = 0; i < n; ++i) {
                if (detBuf[i] != lastDet) {
                    lastDet = detBuf[i];
                    ratio = std::pow(2.0, lastDet / 1200.0);
                }
                const double f = (base + (withFm ? fmBuf[i] : 0.0)) * ratio;
                dry[i] += static_cast<float>(osc.next(f, sr) * gain);
            }
        }
    }
    (void)fmUsed;
    if (P.sub) {
        Oscillator s(Wave::Sine, f0 / 2 * subT);
        for (size_t i = 0; i < n; ++i) dry[i] += static_cast<float>(s.next(f0 / 2 * (mRatio.empty() ? 1.0 : mRatio[i]), sr) * P.sub);
    }
    const bool stereo = P.noise > 0;
    std::vector<float> dryR;
    if (stereo) {
        dryR = dry;
        const double sub = static_cast<double>(s0) - t0 * sr;
        const float fr = static_cast<float>(sub - std::floor(sub));
        const size_t b0 = static_cast<size_t>(std::floor(sub));
        if (mc.empty()) {
            for (size_t i = 0; i < n; ++i) {
                const float nl = c.noise->left(b0 + i) * (1 - fr) + c.noise->left(b0 + i + 1) * fr;
                const float nr = c.noise->right(b0 + i) * (1 - fr) + c.noise->right(b0 + i + 1) * fr;
                dry[i] += static_cast<float>(nl * P.noise);
                dryR[i] += static_cast<float>(nr * P.noise);
            }
        } else {
            const double loopLen = std::floor(sr * 1.0);
            double pos = sub * std::pow(2.0, krateCents(mc, s0, 0) / 1200.0);
            for (size_t i = 0; i < n; ++i) {
                const double rate = std::pow(2.0, krateCents(mc, s0, i) / 1200.0);
                const double pw = std::fmod(pos, loopLen);
                const size_t k = static_cast<size_t>(pw);
                const float f = static_cast<float>(pw - static_cast<double>(k));
                const size_t k2 = k + 1 >= static_cast<size_t>(loopLen) ? 0 : k + 1;
                dry[i] += static_cast<float>((c.noise->left(k) * (1 - f) + c.noise->left(k2) * f) * P.noise);
                dryR[i] += static_cast<float>((c.noise->right(k) * (1 - f) + c.noise->right(k2) * f) * P.noise);
                pos += rate;
            }
        }
    }

    ParamTimeline freq(350);
    const double base = std::min(18e3, P.cutoff * std::pow(2.0, P.keytrack * (pitch - 60) / 12.0));
    const double top = std::min(19e3, base * std::pow(2.0, P.filterEnv));
    freq.setValueAtTime(base, t0);
    if (P.filterEnv) {
        freq.linearRampToValueAtTime(top, t0 + std::max(1e-3, P.fenv.a));
        freq.setTargetAtTime(base + (top - base) * P.fenv.s, t0 + P.fenv.a, std::max(5e-3, P.fenv.d / 3));
        freq.setTargetAtTime(base, tOff, std::max(5e-3, P.fenv.r / 4));
    }
    std::vector<float> fBuf(n);
    freq.render(start, sr, n, fBuf.data());
    const FilterType ft = filterTypeFromName(P.filterType);
    Biquad bl, br;
    float lastF = -1;
    const std::vector<float> curve = P.drive > 0 ? softShaperCurve(1 + P.drive * 6) : std::vector<float>();

    ParamTimeline amp(0);
    const double peak = (P.gain ? P.gain : 0.3) * (0.3 + 0.7 * vel);
    const double aEnd = t0 + std::max(1e-3, P.amp.a);
    amp.setValueAtTime(0, t0);
    if (tOff < aEnd) {
        amp.linearRampToValueAtTime(peak * (tOff - t0) / (aEnd - t0), tOff);
    } else {
        amp.linearRampToValueAtTime(peak, aEnd);
        amp.setTargetAtTime(peak * P.amp.s, t0 + P.amp.a, std::max(5e-3, P.amp.d / 3));
        amp.cancelScheduledValues(tOff);
    }
    amp.setTargetAtTime(0, tOff, std::max(5e-3, P.amp.r / 4));
    std::vector<float> gBuf(n);
    amp.render(start, sr, n, gBuf.data());

    for (size_t i = 0; i < n; ++i) {
        if (std::fabs(fBuf[i] - lastF) > lastF * 2e-5f) {
            lastF = fBuf[i];
            bl.set(ft, lastF, P.q, 0, sr);
            br.set(ft, lastF, P.q, 0, sr);
        }
        float yl = bl.process(dry[i]);
        if (!curve.empty()) yl = shape(curve, yl);
        dry[i] = yl * gBuf[i];
        if (stereo) {
            float yr = br.process(dryR[i]);
            if (!curve.empty()) yr = shape(curve, yr);
            dryR[i] = yr * gBuf[i];
        }
    }
    (void)noteSeed;
    if (stereo)
        out.addStereo(s0, dry.data(), dryR.data(), n);
    else
        out.addMono(s0, dry.data(), n);
}

std::string drumGroup(int n) {
    if (n == 36) return "kick";
    if (n == 38 || n == 39 || n == 40) return "snare";
    if (n == 42 || n == 44) return "hat";
    if (n == 46) return "openhat";
    if (n == 49 || n == 57) return "crash";
    if (n == 51) return "ride";
    if (n == 45 || n == 47 || n == 48 || n == 50) return "tom";
    return "perc";
}

void renderDrum(const Context& c, const Instrument& inst, int note, double vel, double t0, NoteSink& out, uint64_t noteSeed) {
    const std::string grp = drumGroup(note);
    DrumPad pad;
    if (auto it = inst.pads.find(grp); it != inst.pads.end()) pad = it->second;
    if (pad.mute) return;
    const bool k808 = inst.kit == "808";
    const double sr = c.sr;
    const double v = (0.25 + 0.75 * vel) * pad.vol;
    const double tune = std::pow(2.0, pad.tune / 12.0);
    Rng rng(noteSeed);
    auto noise = [&](double dur, const char* type, double freq, double q, double gain) {
        const double len = dur * pad.decay;
        const size_t s0 = frameAt(t0, sr);
        const size_t s1 = std::min(c.frames, frameAt(t0 + len + 0.05, sr));
        if (s1 <= s0) return;
        const size_t n = s1 - s0;
        const double offset = std::floor(rng.uniform() * 1.5 * sr + 0.5) + (static_cast<double>(s0) - t0 * sr);
        const size_t o0 = static_cast<size_t>(offset);
        const float fr = static_cast<float>(offset - static_cast<double>(o0));
        ParamTimeline g(1);
        g.setValueAtTime(gain * v, t0);
        g.exponentialRampToValueAtTime(8e-4, t0 + len);
        std::vector<float> gb(n), l(n), r(n);
        g.render(static_cast<double>(s0) / sr, sr, n, gb.data());
        Biquad fl, rf, ll, rl;
        const FilterType ft = filterTypeFromName(type);
        fl.set(ft, freq * tune, q, 0, sr);
        rf.set(ft, freq * tune, q, 0, sr);
        const bool band = ft == filterTypeFromName("highpass");
        if (band) {
            const double lf = std::min(16000.0, std::max(freq * 1.9, 8000.0)) * tune;
            ll.set(filterTypeFromName("lowpass"), lf, 0.5, 0, sr);
            rl.set(filterTypeFromName("lowpass"), lf, 0.5, 0, sr);
        }
        for (size_t i = 0; i < n; ++i) {
            const float nl = c.noise->left(o0 + i) * (1 - fr) + c.noise->left(o0 + i + 1) * fr;
            const float nr = c.noise->right(o0 + i) * (1 - fr) + c.noise->right(o0 + i + 1) * fr;
            float a = fl.process(nl), b = rf.process(nr);
            if (band) {
                a = ll.process(a);
                b = rl.process(b);
            }
            l[i] = a * gb[i];
            r[i] = b * gb[i];
        }
        out.addStereo(s0, l.data(), r.data(), n);
    };
    auto tone = [&](double fa, double fb, double dur, double gain, Wave w) {
        const double len = dur * pad.decay;
        const size_t s0 = frameAt(t0, sr);
        const size_t s1 = std::min(c.frames, frameAt(t0 + len + 0.05, sr));
        if (s1 <= s0) return;
        const size_t n = s1 - s0;
        ParamTimeline f(440), g(1);
        f.setValueAtTime(fa * tune, t0);
        f.exponentialRampToValueAtTime(fb * tune, t0 + dur * 0.6);
        g.setValueAtTime(gain * v, t0);
        g.exponentialRampToValueAtTime(8e-4, t0 + len);
        std::vector<float> gb(n), y(n);
        const std::vector<float> fbuf = oscParam(f, s0, n, sr);
        g.render(static_cast<double>(s0) / sr, sr, n, gb.data());
        Oscillator o(w, 0);
        for (size_t i = 0; i < n; ++i) y[i] = o.next(fbuf[i], sr) * gb[i];
        out.addMono(s0, y.data(), n);
    };
    if (k808) {
        if (grp == "kick") tone(110, 38, 1.1, 1, Wave::Sine);
        else if (grp == "snare") {
            tone(240, 180, 0.15, 0.4, Wave::Triangle);
            noise(0.22, "highpass", 1800, 0.7, 0.5);
        } else if (grp == "hat") noise(0.06, "highpass", 9e3, 0.9, 0.3);
        else if (grp == "openhat") noise(0.4, "highpass", 8500, 0.9, 0.28);
        else if (grp == "crash") noise(1.6, "highpass", 6e3, 0.5, 0.22);
        else if (grp == "ride") noise(0.8, "bandpass", 7e3, 3, 0.2);
        else if (grp == "tom") tone(180, 90, 0.5, 0.7, Wave::Sine);
        else noise(0.1, "bandpass", 3e3, 2, 0.3);
    } else {
        if (grp == "kick") {
            tone(150, 48, 0.32, 0.9, Wave::Sine);
            noise(0.02, "lowpass", 3e3, 0.7, 0.15);
        } else if (grp == "snare") {
            tone(220, 160, 0.12, 0.35, Wave::Triangle);
            noise(0.18, "bandpass", 2600, 0.8, 0.55);
        } else if (grp == "hat") noise(0.05, "highpass", 8e3, 0.8, 0.28);
        else if (grp == "openhat") noise(0.35, "highpass", 7500, 0.8, 0.25);
        else if (grp == "crash") noise(1.4, "highpass", 5e3, 0.5, 0.22);
        else if (grp == "ride") noise(0.6, "bandpass", 6500, 3, 0.18);
        else if (grp == "tom") {
            static const std::map<int, double> T = {{45, 110}, {47, 140}, {48, 165}, {50, 200}};
            const auto it = T.find(note);
            const double f = it == T.end() ? 140 : it->second;
            tone(f * 1.4, f, 0.35, 0.6, Wave::Sine);
        } else noise(0.1, "bandpass", 3e3, 2, 0.3);
    }
}

double jsFract(double x) { return x - std::floor(x); }

void renderMulti(const Context& c, const MultiSpec& inst, SampleStore& samples, int pitch, double vel, double t0, double dur, NoteSink& out, const Note* nt = nullptr) {
    const int v127 = static_cast<int>(std::floor(vel * 127 + 0.5));
    const double sens = inst.vel;
    const double hr = jsFract(std::sin(t0 * 12.9898 + pitch * 78.233) * 43758.5453);
    const double hr2 = jsFract(std::sin(t0 * 39.3468 + pitch * 11.135) * 24634.6345);
    const double varAmt = inst.drums ? 1 : 0.5;
    const double velB = (1 - sens) + sens * vel * vel;
    const double hr3 = jsFract(std::sin(t0 * 7.1234 + pitch * 3.731) * 91733.123);
    const double sr = c.sr;
    for (const Zone& z : inst.zones) {
        if (!(pitch >= z.lo && pitch <= z.hi && v127 >= z.vlo && v127 <= z.vhi)) continue;
        const bool strict = z.fixed && !inst.drums, seam = strict && z.r > 0 && z.r < 0.01;
        const double velG = strict ? velB : velB * std::pow(10.0, (hr - 0.5) * 1.6 * varAmt / 20), cents = strict ? 0.0 : (hr2 - 0.5) * 14 * varAmt;
        if (z.seqn > 1 && z.seq != static_cast<int>(std::floor(hr3 * z.seqn)) + 1) continue;
        const AudioData* buf = samples.get(z, *c.report);
        if (!buf || !buf->frames()) continue;
        const double bufDur = static_cast<double>(buf->frames()) / buf->sampleRate;
        const double rate = std::pow(2.0, (z.fixed ? 0 : (pitch - z.root) / 12.0) + (z.tune + inst.tune * 100 + cents) / 1200.0);
        const bool loop = z.loopEnd > z.loopStart + 0.002;
        const double loopStart = z.loopStart, loopEnd = std::min(bufDur, z.loopEnd);
        const double peak = (z.gain ? z.gain : 1) * inst.gain * velG * 0.9;
        const double a = std::max(0.001, (z.a ? z.a : 0.002) * inst.attack);
        const double r = std::max(0.02, std::min(8.0, (z.r ? z.r : 0.25) * inst.release));
        const double sus = z.s, dec = std::max(0.01, z.d ? z.d : 1);
        ParamTimeline g(1);
        g.setValueAtTime(0, t0);
        g.linearRampToValueAtTime(peak, t0 + a);
        if (sus < 0.999) g.setTargetAtTime(std::max(1e-4, peak * sus), t0 + a + std::min(20.0, z.h), dec / 4);
        const double tOff = t0 + std::max(0.03, dur);
        double stopAt;
        if (!loop && !inst.drums && bufDur / rate < std::max(0.03, dur)) {
            stopAt = t0 + bufDur / rate + 0.02;
        } else if (inst.drums && !loop && !z.choke) {
            stopAt = t0 + std::min(bufDur / rate, 12.0) + 0.05;
        } else {
            if (tOff < t0 + a) {
                g.cancelScheduledValues(t0 + 1e-6);
                g.linearRampToValueAtTime(peak * (tOff - t0) / a, tOff);
            } else {
                g.cancelScheduledValues(tOff);
            }
            if (seam && tOff >= t0 + a) {
                g.setValueAtTime(peak, tOff);
                g.linearRampToValueAtTime(0, tOff + a);
            } else {
                g.setTargetAtTime(0, tOff, r / 4);
            }
            stopAt = tOff + r * 1.6 + 0.05;
        }
        const size_t s0 = frameAt(t0, sr);
        const size_t s1 = std::min(c.frames, frameAt(stopAt, sr));
        if (s1 <= s0) continue;
        const size_t n = s1 - s0;
        std::vector<float> gb(n), l(n, 0.0f), rr(n, 0.0f);
        g.render(static_cast<double>(s0) / sr, sr, n, gb.data());
        const bool srcStereo = buf->channels.size() > 1;
        const auto& L = buf->channels[0];
        const auto& R = srcStereo ? buf->channels[1] : buf->channels[0];
        const double step = rate * buf->sampleRate / sr;
        const double lsF = loopStart * buf->sampleRate, leF = loopEnd * buf->sampleRate;
        const double total = static_cast<double>(buf->frames());
        const std::vector<float> mc = nt ? modCents(*nt, t0, dur, s0, n, sr) : std::vector<float>();
        double pos = (static_cast<double>(s0) - t0 * sr) * step * (mc.empty() ? 1.0 : std::pow(2.0, krateCents(mc, s0, 0) / 1200.0));
        float lastC = 0;
        double stepM = step;
        for (size_t i = 0; i < n; ++i) {
            if (!mc.empty()) {
                const float cc = krateCents(mc, s0, i);
                if (cc != lastC) {
                    lastC = cc;
                    stepM = step * std::pow(2.0, cc / 1200.0);
                }
            }
            if (loop && pos >= leF && leF > lsF) pos = lsF + std::fmod(pos - lsF, leF - lsF);
            if (pos >= total - 1) {
                if (!loop) break;
            }
            const size_t k = static_cast<size_t>(pos);
            const double fr = pos - static_cast<double>(k);
            const size_t k2 = std::min(k + 1, buf->frames() - 1);
            l[i] = static_cast<float>((L[k] * (1 - fr) + L[k2] * fr) * gb[i]);
            rr[i] = static_cast<float>((R[k] * (1 - fr) + R[k2] * fr) * gb[i]);
            pos += stepM;
        }
        if (z.pan) {
            const StereoGains pg = stereoPanner(z.pan, !srcStereo);
            for (size_t i = 0; i < n; ++i) {
                const float x = l[i], y = rr[i];
                l[i] = x * pg.ll + y * pg.lr;
                rr[i] = x * pg.rl + y * pg.rr;
            }
            out.addStereo(s0, l.data(), rr.data(), n);
        } else if (srcStereo) {
            out.addStereo(s0, l.data(), rr.data(), n);
        } else {
            out.addMono(s0, l.data(), n);
        }
    }
}

double autoValueAt(const std::vector<AutoPoint>& pts, double b, double def) {
    if (pts.empty()) return def;
    if (b <= pts[0].beat) return pts[0].value;
    for (size_t i = 1; i < pts.size(); ++i)
        if (b <= pts[i].beat) {
            const auto& p0 = pts[i - 1];
            const auto& p1 = pts[i];
            return p0.value + (p1.value - p0.value) * (b - p0.beat) / std::max(1e-6, p1.beat - p0.beat);
        }
    return pts.back().value;
}

template <class Conv>
ParamTimeline automation(const std::vector<AutoPoint>& pts, double def, double from, double period, Conv conv) {
    ParamTimeline p(conv(def));
    p.setValueAtTime(conv(autoValueAt(pts, from, def)), 0);
    for (const auto& q : pts)
        if (q.beat > from) p.linearRampToValueAtTime(conv(q.value), (q.beat - from) * period);
    return p;
}

struct SegOut {
    float* l;
    float* r;
    uint8_t* stereo;
};

class StripProc {
public:
    StripProc(double sr, double pan, double faderGain, const ParamTimeline* autoVol, const ParamTimeline* autoPan, const ParamTimeline* autoCut)
        : sr_(sr), fader_(faderGain), autoVol_(autoVol), autoPan_(autoPan), autoCut_(autoCut), mono_(stereoPanner(pan, true)), st_(stereoPanner(pan, false)),
          vb_(kQuantum), pb_(kQuantum), cb_(kQuantum) {
        cutDefault_ = std::min(20000.0, sr / 2 - 200);
        cl_.set(FilterType::Lowpass, cutDefault_, 0.5, 0, sr);
        cr_.set(FilterType::Lowpass, cutDefault_, 0.5, 0, sr);
        lastCut_ = static_cast<float>(cutDefault_);
    }
    void setFader(double g) { fader_ = g; }
    void setPan(double pan) {
        mono_ = stereoPanner(pan, true);
        st_ = stereoPanner(pan, false);
    }
    void process(const float* inL, const float* inR, const uint8_t* inStereo, size_t n, size_t frame0, SegOut dest, size_t destQuanta, std::vector<std::pair<SegOut, float>>* sends) {
        for (size_t q0 = 0; q0 < n; q0 += kQuantum) {
            const size_t m = std::min(kQuantum, n - q0);
            const double t = static_cast<double>(frame0 + q0) / sr_;
            if (autoVol_) autoVol_->render(t, sr_, m, vb_.data()); else std::fill(vb_.begin(), vb_.begin() + m, 1.0f);
            if (autoPan_) autoPan_->render(t, sr_, m, pb_.data()); else std::fill(pb_.begin(), pb_.begin() + m, 0.0f);
            if (autoCut_) autoCut_->render(t, sr_, m, cb_.data()); else std::fill(cb_.begin(), cb_.begin() + m, static_cast<float>(cutDefault_));
            const bool isStereo = inStereo[q0 / kQuantum] != 0;
            const StereoGains& g = isStereo ? st_ : mono_;
            for (size_t j = 0; j < m; ++j) {
                const size_t i = q0 + j;
                const float x = inL[i], y = inR[i];
                float l = isStereo ? x * g.ll + y * g.lr : x * g.ll;
                float r = isStereo ? x * g.rl + y * g.rr : x * g.rr;
                const float k = static_cast<float>(fader_) * vb_[j];
                l *= k;
                r *= k;
                if (pb_[j] != 0.0f) {
                    const StereoGains ap = stereoPanner(pb_[j], false);
                    const float a = l, b = r;
                    l = a * ap.ll + b * ap.lr;
                    r = a * ap.rl + b * ap.rr;
                }
                if (cb_[j] != lastCut_) {
                    lastCut_ = cb_[j];
                    cl_.set(FilterType::Lowpass, lastCut_, 0.5, 0, sr_);
                    cr_.set(FilterType::Lowpass, lastCut_, 0.5, 0, sr_);
                }
                l = sanitize(cl_.process(l));
                r = sanitize(cr_.process(r));
                dest.l[i] += l;
                dest.r[i] += r;
                if (sends)
                    for (auto& [bus, lvl] : *sends) {
                        bus.l[i] += l * lvl;
                        bus.r[i] += r * lvl;
                    }
            }
            if (destQuanta > q0 / kQuantum) dest.stereo[q0 / kQuantum] = 1;
            if (sends)
                for (auto& [bus, lvl] : *sends) bus.stereo[q0 / kQuantum] = 1;
        }
    }

private:
    double sr_, fader_;
    const ParamTimeline *autoVol_, *autoPan_, *autoCut_;
    StereoGains mono_, st_;
    std::vector<float> vb_, pb_, cb_;
    double cutDefault_ = 20000;
    Biquad cl_, cr_;
    float lastCut_ = 20000;
};

void applyStrip(const Context& c, Bus2& in, double pan, double faderGain, const ParamTimeline* autoVol, const ParamTimeline* autoPan, const ParamTimeline* autoCut, Bus2& dest, std::vector<std::pair<Bus2*, float>>* sends) {
    StripProc sp(c.sr, pan, faderGain, autoVol, autoPan, autoCut);
    std::vector<std::pair<SegOut, float>> ss;
    if (sends)
        for (auto& [bus, lvl] : *sends) ss.push_back({SegOut{bus->l.data(), bus->r.data(), bus->stereo.data()}, lvl});
    sp.process(in.l.data(), in.r.data(), in.stereo.data(), in.size(), 0, SegOut{dest.l.data(), dest.r.data(), dest.stereo.data()}, dest.stereo.size(), sends ? &ss : nullptr);
}

}

ParamTimeline voiceTimeline(const VoiceParam& vp, double shift) {
    ParamTimeline tl(vp.value);
    for (const auto& e : vp.events) {
        const double t = e.time + shift;
        switch (e.kind) {
        case 's': tl.setValueAtTime(e.value, t); break;
        case 'l': tl.linearRampToValueAtTime(e.value, t); break;
        case 'e': tl.exponentialRampToValueAtTime(e.value, t); break;
        case 't': tl.setTargetAtTime(e.value, t, e.tau); break;
        case 'c': tl.cancelScheduledValues(t); break;
        default: break;
        }
    }
    return tl;
}

class VoiceBuffers {
public:
    const AudioData* get(const VoiceNode& n, RenderReport& report) {
        const std::string key = n.path + "|" + std::to_string(n.bufRate);
        if (auto it = cache_.find(key); it != cache_.end()) return it->second.get();
        std::unique_ptr<AudioData> data;
        if (!n.path.empty()) {
            try {
                AudioData a = readWav(pathFromUtf8(n.path));
                if (a.sampleRate != n.bufRate) {
                    for (auto& ch : a.channels) ch = resampleSinc(ch, a.sampleRate, n.bufRate);
                    a.sampleRate = n.bufRate;
                }
                data = std::make_unique<AudioData>(std::move(a));
            } catch (const std::exception& e) {
                report.warnings.push_back(std::string("sample unreadable: ") + e.what());
            }
        } else {
            ++report.missingSamples;
        }
        auto* raw = data.get();
        cache_[key] = std::move(data);
        return raw;
    }

private:
    std::map<std::string, std::unique_ptr<AudioData>> cache_;
};

struct VoiceSignal {
    std::vector<float> l, r;
    bool stereo = false;
};

class WaveCache {
public:
    const PeriodicTables* get(const Track& tr, int idx, double sr) {
        if (idx < 0 || idx >= static_cast<int>(tr.waves.size()) || !tr.waves[static_cast<size_t>(idx)].valid) return nullptr;
        const auto key = std::make_pair(&tr, idx);
        if (auto it = cache_.find(key); it != cache_.end()) return it->second.get();
        const WaveSpec& w = tr.waves[static_cast<size_t>(idx)];
        auto t = std::make_unique<PeriodicTables>(w.re, w.im, w.normalize, sr);
        auto* raw = t.get();
        cache_[key] = std::move(t);
        return raw;
    }

private:
    std::map<std::pair<const Track*, int>, std::unique_ptr<PeriodicTables>> cache_;
};

void renderVoice(const Context& c, const Track& tr, const Voice& v, double t0, double vel, NoteSink& out, VoiceBuffers& bufs, WaveCache& waves, uint64_t seed) {
    (void)vel;
    const double sr = c.sr;
    double endT = 0;
    for (const auto& n : v.nodes) {
        if (n.type == "osc" || n.type == "const") endT = std::max(endT, std::min(n.stop, n.start + 30.0));
        else if (n.type == "src") {
            double natural = n.start + 30.0;
            if (!n.loop && n.bufLen) natural = n.start + static_cast<double>(n.bufLen) / n.bufRate / std::max(0.01, n.rate.value) + 0.01;
            endT = std::max(endT, std::min(n.stop, natural));
        }
    }
    endT += 0.25;
    const size_t s0 = sourceStartFrame(t0, sr);
    const size_t s1 = std::min(c.frames, frameAt(t0 + endT, sr));
    if (s1 <= s0) return;
    const size_t n = s1 - s0;
    const double winStart = static_cast<double>(s0) / sr;
    const int count = static_cast<int>(v.nodes.size());
    std::vector<std::optional<VoiceSignal>> memo(v.nodes.size());
    std::vector<std::map<std::string, std::vector<float>>> paramIn(v.nodes.size());
    std::vector<uint8_t> paramDone(v.nodes.size(), 0);
    Rng rng(seed);
    std::function<const VoiceSignal&(int)> eval;
    auto mixInto = [&](VoiceSignal& acc, const VoiceSignal& x) {
        if (x.stereo && !acc.stereo) {
            acc.r = acc.l;
            acc.stereo = true;
        }
        for (size_t i = 0; i < n; ++i) {
            acc.l[i] += x.l[i];
            if (acc.stereo) acc.r[i] += x.stereo ? x.r[i] : x.l[i];
        }
    };
    auto params = [&](int id) -> std::map<std::string, std::vector<float>>& {
        if (!paramDone[static_cast<size_t>(id)]) {
            paramDone[static_cast<size_t>(id)] = 1;
            for (const auto& e : v.edges) {
                if (e.to != id || e.param.empty() || e.from < 0 || e.from >= count) continue;
                const VoiceSignal& x = eval(e.from);
                auto& dst = paramIn[static_cast<size_t>(id)][e.param];
                if (dst.empty()) dst.assign(n, 0.0f);
                for (size_t i = 0; i < n; ++i) dst[i] += x.stereo ? 0.5f * (x.l[i] + x.r[i]) : x.l[i];
            }
        }
        return paramIn[static_cast<size_t>(id)];
    };
    auto paramBuf = [&](int id, const std::string& name, const VoiceParam& vp) {
        std::vector<float> b(n);
        voiceTimeline(vp, t0).render(winStart, sr, n, b.data());
        auto& pin = params(id);
        if (auto it = pin.find(name); it != pin.end())
            for (size_t i = 0; i < n; ++i) b[i] += it->second[i];
        return b;
    };
    auto oscParamIn = [&](int id, const std::string& name, const VoiceParam& vp, size_t a, size_t m) {
        const size_t off = a % kQuantum;
        const size_t qa = a - off;
        std::vector<float> ext(m + off);
        voiceTimeline(vp, t0).render(static_cast<double>(qa) / sr, sr, m + off, ext.data());
        auto& pin = params(id);
        if (auto it = pin.find(name); it != pin.end())
            for (size_t i = 0; i < m + off; ++i) {
                const size_t f = qa + i;
                if (f >= s0 && f < s1) ext[i] += it->second[f - s0];
            }
        return alignStartQuantum(ext, off, m);
    };
    eval = [&](int id) -> const VoiceSignal& {
        if (memo[static_cast<size_t>(id)]) return *memo[static_cast<size_t>(id)];
        const VoiceNode& nd = v.nodes[static_cast<size_t>(id)];
        VoiceSignal in;
        in.l.assign(n, 0.0f);
        bool anyIn = false;
        for (const auto& e : v.edges) {
            if (e.to != id || !e.param.empty() || e.from < 0 || e.from >= count) continue;
            mixInto(in, eval(e.from));
            anyIn = true;
        }
        VoiceSignal o;
        if (nd.type == "osc") {
            o.l.assign(n, 0.0f);
            const double st = nd.start + t0, sp = nd.stop + t0;
            const size_t a = std::max(s0, sourceStartFrame(st, sr));
            const size_t b = std::min(s1, frameAt(sp, sr));
            if (b > a) {
                const size_t m = b - a;
                const std::vector<float> fb = oscParamIn(id, "f", nd.f, a, m), db = oscParamIn(id, "d", nd.d, a, m);
                const double subT = (static_cast<double>(a) - st * sr) / sr;
                const PeriodicTables* pt = nd.wave == "custom" ? waves.get(tr, nd.pw, sr) : nullptr;
                float lastD = std::numeric_limits<float>::quiet_NaN();
                double ratio = 1;
                if (pt) {
                    const double N = static_cast<double>(pt->size());
                    double ri = fb[0] * std::pow(2.0, db[0] / 1200.0) * subT * N;
                    for (size_t i = 0; i < m; ++i) {
                        if (db[i] != lastD) {
                            lastD = db[i];
                            ratio = std::pow(2.0, lastD / 1200.0);
                        }
                        const double f = fb[i] * ratio;
                        o.l[a - s0 + i] = pt->sample(ri, f);
                        ri += f * N / sr;
                        if (ri >= N || ri < 0) ri = std::fmod(ri, N) + (std::fmod(ri, N) < 0 ? N : 0);
                    }
                } else {
                    Oscillator osc(waveFromName(nd.wave), fb[0] * std::pow(2.0, db[0] / 1200.0) * subT);
                    for (size_t i = 0; i < m; ++i) {
                        if (db[i] != lastD) {
                            lastD = db[i];
                            ratio = std::pow(2.0, lastD / 1200.0);
                        }
                        o.l[a - s0 + i] = osc.next(fb[i] * ratio, sr);
                    }
                }
            }
        } else if (nd.type == "const") {
            o.l.assign(n, 0.0f);
            const size_t a = std::max(s0, sourceStartFrame(nd.start + t0, sr));
            const size_t b = std::min(s1, frameAt(nd.stop + t0, sr));
            if (b > a) {
                const std::vector<float> ob = paramBuf(id, "o", nd.o);
                for (size_t f = a; f < b; ++f) o.l[f - s0] = ob[f - s0];
            }
        } else if (nd.type == "src") {
            o.l.assign(n, 0.0f);
            const AudioData* data = nullptr;
            std::vector<std::vector<float>> noiseData;
            size_t len = 0;
            int ch = 1;
            double bRate = nd.bufRate;
            if (nd.noise) {
                ch = std::max(1, nd.bufCh);
                len = std::max<size_t>(1, nd.bufLen);
                noiseData.assign(static_cast<size_t>(ch), std::vector<float>(len));
                for (auto& chn : noiseData)
                    for (auto& x : chn) x = static_cast<float>(rng.bipolar());
            } else {
                data = bufs.get(nd, *c.report);
                if (data && data->frames()) {
                    len = data->frames();
                    ch = static_cast<int>(data->channels.size());
                    bRate = data->sampleRate;
                }
            }
            if (len) {
                const auto& L = nd.noise ? noiseData[0] : data->channels[0];
                const auto& R = nd.noise ? noiseData[static_cast<size_t>(std::min(ch, 2) - 1)] : data->channels[static_cast<size_t>(std::min(ch, 2) - 1)];
                o.stereo = ch > 1;
                if (o.stereo) o.r.assign(n, 0.0f);
                const double st = nd.start + t0, sp = nd.stop + t0;
                const size_t a = std::max(s0, sourceStartFrame(st, sr));
                const size_t b = std::min(s1, frameAt(sp, sr));
                const ParamTimeline rt = voiceTimeline(nd.rate, t0), dt = voiceTimeline(nd.d, t0);
                auto& pin = params(id);
                const std::vector<float>* rIn = pin.count("rate") ? &pin["rate"] : nullptr;
                const std::vector<float>* dIn = pin.count("d") ? &pin["d"] : nullptr;
                auto rateAt = [&](size_t frame) {
                    const size_t qf = frame / kQuantum * kQuantum;
                    const double tq = static_cast<double>(qf) / sr;
                    double r = rt.valueAt(tq), d = dt.valueAt(tq);
                    if (qf >= s0 && qf < s1) {
                        if (rIn) r += (*rIn)[qf - s0];
                        if (dIn) d += (*dIn)[qf - s0];
                    }
                    return r * std::pow(2.0, d / 1200.0) * bRate / sr;
                };
                const double total = static_cast<double>(len);
                double lsF = nd.loopStart * bRate, leF = nd.loopEnd * bRate;
                if (!(nd.loop && leF > lsF && nd.loopEnd > 0)) {
                    lsF = 0;
                    leF = total;
                }
                leF = std::min(leF, total);
                const double r0 = rateAt(a);
                const double offF = r0 == 1.0 ? std::floor(nd.off * bRate + 0.5) : nd.off * bRate;
                const double endF = nd.dur >= 0 && !nd.loop ? std::min(total, offF + nd.dur * bRate) : total;
                double pos = std::max(offF, offF + (static_cast<double>(a) - st * sr) * r0);
                for (size_t f = a; f < b; ++f) {
                    if (nd.loop) {
                        if (pos >= leF) pos = lsF + std::fmod(pos - lsF, std::max(1.0, leF - lsF));
                    } else if (pos >= endF || pos < 0) {
                        break;
                    }
                    const size_t k = static_cast<size_t>(pos);
                    const double fr = pos - static_cast<double>(k);
                    size_t k2 = k + 1;
                    if (k2 >= len) k2 = nd.loop ? static_cast<size_t>(lsF) : len - 1;
                    o.l[f - s0] = static_cast<float>(L[k] * (1 - fr) + L[k2] * fr);
                    if (o.stereo) o.r[f - s0] = static_cast<float>(R[k] * (1 - fr) + R[k2] * fr);
                    pos += rateAt(f);
                }
            }
        } else {
            o = std::move(in);
            if (!anyIn) {
                memo[static_cast<size_t>(id)] = std::move(o);
                return *memo[static_cast<size_t>(id)];
            }
            if (nd.type == "g") {
                const std::vector<float> gb = paramBuf(id, "g", nd.g);
                for (size_t i = 0; i < n; ++i) {
                    o.l[i] *= gb[i];
                    if (o.stereo) o.r[i] *= gb[i];
                }
            } else if (nd.type == "bq") {
                const FilterType ft = filterTypeFromName(nd.filter);
                const std::vector<float> fb = paramBuf(id, "f", nd.f), qb = paramBuf(id, "q", nd.q), gb = paramBuf(id, "g", nd.g), db = paramBuf(id, "d", nd.d);
                Biquad bl, br;
                float lf = -1, lq = -1, lg = -1e9f, ld = -1e9f;
                for (size_t i = 0; i < n; ++i) {
                    if (fb[i] != lf || qb[i] != lq || gb[i] != lg || db[i] != ld) {
                        lf = fb[i];
                        lq = qb[i];
                        lg = gb[i];
                        ld = db[i];
                        const double fc = std::clamp(static_cast<double>(lf) * std::pow(2.0, ld / 1200.0), 0.0, sr / 2);
                        bl.set(ft, fc, lq, lg, sr);
                        br.set(ft, fc, lq, lg, sr);
                    }
                    o.l[i] = bl.process(o.l[i]);
                    if (o.stereo) o.r[i] = br.process(o.r[i]);
                }
            } else if (nd.type == "ws") {
                if (nd.curve >= 0 && nd.curve < static_cast<int>(tr.curves.size()) && !tr.curves[static_cast<size_t>(nd.curve)].empty()) {
                    const auto& cv = tr.curves[static_cast<size_t>(nd.curve)];
                    for (size_t i = 0; i < n; ++i) {
                        o.l[i] = shape(cv, o.l[i]);
                        if (o.stereo) o.r[i] = shape(cv, o.r[i]);
                    }
                }
            } else if (nd.type == "pan") {
                const std::vector<float> pb = paramBuf(id, "p", nd.p);
                VoiceSignal s2;
                s2.stereo = true;
                s2.l.resize(n);
                s2.r.resize(n);
                float lastP = std::numeric_limits<float>::quiet_NaN();
                StereoGains pg{};
                for (size_t i = 0; i < n; ++i) {
                    if (pb[i] != lastP) {
                        lastP = pb[i];
                        pg = stereoPanner(lastP, !o.stereo);
                    }
                    const float x = o.l[i], y = o.stereo ? o.r[i] : o.l[i];
                    s2.l[i] = x * pg.ll + y * pg.lr;
                    s2.r[i] = x * pg.rl + y * pg.rr;
                }
                o = std::move(s2);
            }
        }
        memo[static_cast<size_t>(id)] = std::move(o);
        return *memo[static_cast<size_t>(id)];
    };
    VoiceSignal mix;
    mix.l.assign(n, 0.0f);
    for (const auto& e : v.edges) {
        if (e.to != -1 || !e.param.empty() || e.from < 0 || e.from >= count) continue;
        mixInto(mix, eval(e.from));
    }
    if (mix.stereo) out.addStereo(s0, mix.l.data(), mix.r.data(), n);
    else out.addMono(s0, mix.l.data(), n);
}

class ClipSource {
public:
    const AudioData* get(const std::string& path, double sr, RenderReport& report) {
        if (auto it = cache_.find(path); it != cache_.end()) return it->second.get();
        std::unique_ptr<AudioData> data;
        try {
            AudioData a = readWav(pathFromUtf8(path));
            if (a.sampleRate != sr) {
                for (auto& ch : a.channels) ch = resampleSinc(ch, a.sampleRate, sr);
                a.sampleRate = sr;
            }
            data = std::make_unique<AudioData>(std::move(a));
        } catch (const std::exception& e) {
            report.warnings.push_back(std::string("audio clip source unreadable: ") + e.what());
        }
        auto* raw = data.get();
        cache_[path] = std::move(data);
        return raw;
    }

private:
    std::map<std::string, std::unique_ptr<AudioData>> cache_;
};

void renderClips(const Context& c, const Track& t, ClipSource& sources, NoteSink& out) {
    if (t.clips.empty() || t.audioPath.empty()) return;
    const AudioData* buf = sources.get(t.audioPath, c.sr, *c.report);
    if (!buf || !buf->frames()) return;
    const double sr = c.sr, P = c.period, P0 = c.from;
    const double bufDur = static_cast<double>(buf->frames()) / sr;
    const bool st = buf->channels.size() > 1;
    const auto& L = buf->channels[0];
    const auto& R = st ? buf->channels[1] : buf->channels[0];
    const size_t total = buf->frames();
    for (const Clip& cl : t.clips) {
        const double cEnd = cl.start + cl.dur / P;
        if (cEnd <= P0) continue;
        double when = std::max(0.0, (cl.start - P0) * P);
        const double into = std::max(0.0, (P0 - cl.start) * P);
        double off = cl.src + into, remain = cl.dur - into;
        if (off < 0) {
            when += -off;
            remain -= -off;
            off = 0;
        }
        if (remain <= 1e-3 || off >= bufDur) continue;
        const double gv = std::pow(10.0, cl.gain / 20);
        ParamTimeline g(1);
        if (into < cl.fi) {
            g.setValueAtTime(gv * into / cl.fi, when);
            g.linearRampToValueAtTime(gv, when + (cl.fi - into));
        } else {
            g.setValueAtTime(gv, when);
        }
        const double foStart = when + std::max(0.0, cl.dur - cl.fo - into);
        if (cl.fo > 0) {
            g.setValueAtTime(gv, std::max(when + 1e-4, foStart));
            g.linearRampToValueAtTime(0, when + (cl.dur - into));
        }
        const double offF = std::floor(off * sr + 0.5);
        const double endF = std::min(static_cast<double>(total), offF + remain * sr);
        const size_t s0 = frameAt(when, sr);
        if (s0 >= c.frames) continue;
        const size_t n = std::min(c.frames - s0, static_cast<size_t>(std::ceil(remain * sr)) + 2);
        std::vector<float> gb(n), l(n, 0.0f), r(n, 0.0f);
        g.render(static_cast<double>(s0) / sr, sr, n, gb.data());
        double pos = offF + (static_cast<double>(s0) - when * sr);
        size_t used = 0;
        for (size_t i = 0; i < n; ++i, pos += 1) {
            if (pos >= endF) break;
            const size_t k = static_cast<size_t>(pos);
            const double fr = pos - static_cast<double>(k);
            const size_t k2 = std::min(k + 1, total - 1);
            l[i] = static_cast<float>((L[k] * (1 - fr) + L[k2] * fr) * gb[i]);
            r[i] = static_cast<float>((R[k] * (1 - fr) + R[k2] * fr) * gb[i]);
            used = i + 1;
        }
        if (!used) continue;
        if (st) out.addStereo(s0, l.data(), r.data(), used);
        else out.addMono(s0, l.data(), used);
    }
}

AudioData renderProject(const Project& pr, const RenderOptions& opt, RenderReport& report) {
    report.warnings.insert(report.warnings.end(), pr.warnings.begin(), pr.warnings.end());
    const double sr = opt.sampleRate;
    const double from = opt.fromBeat ? opt.fromBeat : pr.fromBeat;
    const double end = opt.toBeat ? *opt.toBeat : pr.endBeat;
    const double P = pr.period;
    const double bpm = pr.bpm > 0 ? pr.bpm : 60.0 / P;
    const size_t frames = static_cast<size_t>(std::ceil(((end - from) * P + pr.tail) * sr));
    NoiseTable noise(sr, mixHash(opt.seed, 0x6E6F697365ull));
    Context c{sr, from, P, frames, opt.seed, &noise, &report};

    Bus2 master;
    master.init(frames);
    std::map<std::string, std::unique_ptr<Bus2>> busIn;
    std::map<std::string, const Bus*> busSpec;
    for (const auto& b : pr.buses) {
        if (b.mute) continue;
        auto bus = std::make_unique<Bus2>();
        bus->init(frames);
        busIn[b.id] = std::move(bus);
        busSpec[b.id] = &b;
    }
    const bool anySolo = std::any_of(pr.tracks.begin(), pr.tracks.end(), [](const Track& t) { return t.solo; });
    std::set<std::string> only(opt.onlyTracks.begin(), opt.onlyTracks.end());
    SampleStore samples(pr.dir, opt.libraryDir, pr.bufferRate);
    size_t done = 0;
    std::set<std::string> scSources;
    for (const Track& t : pr.tracks)
        for (const auto& f : t.fx)
            if (f.on && f.type == "duck" && f.params.is_object() && f.params.contains("source") && f.params["source"].is_string())
                scSources.insert(f.params["source"].get<std::string>());
    std::vector<const Track*> order;
    for (const Track& t : pr.tracks)
        if (scSources.count(t.id)) order.push_back(&t);
    for (const Track& t : pr.tracks)
        if (!scSources.count(t.id)) order.push_back(&t);
    std::map<std::string, std::vector<float>> sidechains;
    std::vector<const Track*> jobs;
    for (const Track* tp : order) {
        const Track& t = *tp;
        if ((t.mute || (anySolo && !t.solo)) && !opt.onStem) continue;
        if (!only.empty() && !only.count(t.id)) continue;
        if (t.inst.kind == InstrumentKind::Unsupported && t.clips.empty() && t.voices.empty()) continue;
        jobs.push_back(tp);
    }
    size_t sources = 0;
    while (sources < jobs.size() && scSources.count(jobs[sources]->id)) ++sources;
    for (size_t i = 0; i < sources; ++i) sidechains[jobs[i]->id];

    struct Dry {
        Bus2 trk, stem;
        RenderReport report;
        std::exception_ptr error;
        bool ready = false, told = false;
    };
    std::vector<std::unique_ptr<Dry>> dry(jobs.size());
    std::mutex lock;
    std::condition_variable wake;
    size_t next = 0, committed = 0, chained = 0;
    bool stop = false;
    const size_t hw = std::max(1u, std::thread::hardware_concurrency());
    const size_t workers = std::min(std::max<size_t>(3, jobs.size()), opt.threads ? opt.threads : std::min<size_t>(6, hw));
    const auto work = [&](size_t k, ClipSource& clips, VoiceBuffers& voiceBufs, WaveCache& waveCache) {
        const Track& t = *jobs[k];
        Dry& d = *dry[k];
        Bus2& trk = d.trk;
        trk.init(frames);
        Context lc = c;
        lc.report = &d.report;
        const uint64_t tseed = mixHash(opt.seed, strHash(t.id));
        size_t idx = 0;
        for (const Note& nt : t.notes) {
            ++idx;
            if (!(nt.beat >= from && nt.beat < end)) continue;
            const double vel = nt.velocity / 127.0;
            const double t0 = (nt.beat - from) * P, dur = nt.length * P;
            const uint64_t ns = mixHash(tseed, idx);
            if (nt.voice >= 0 && nt.voice < static_cast<int>(t.voices.size())) {
                renderVoice(lc, t, t.voices[static_cast<size_t>(nt.voice)], t0, vel, trk, voiceBufs, waveCache, ns);
                ++d.report.notes;
                continue;
            }
            switch (t.inst.kind) {
            case InstrumentKind::Synth: renderSynth(lc, t.inst.synth, nt.pitch, vel, t0, dur, trk, ns, &nt); break;
            case InstrumentKind::SynthDrums: renderDrum(lc, t.inst, nt.pitch, vel, t0, trk, ns); break;
            case InstrumentKind::Multi: renderMulti(lc, t.inst.multi, samples, nt.pitch, vel, t0, dur, trk, &nt); break;
            default: break;
            }
            ++d.report.notes;
        }
        if (t.modeGain != 1.0)
            for (size_t i = 0; i < frames; ++i) {
                trk.l[i] *= static_cast<float>(t.modeGain);
                trk.r[i] *= static_cast<float>(t.modeGain);
            }
        renderClips(lc, t, clips, trk);
        for (size_t q = trk.stereo.size(); q-- > 0;)
            if (trk.stereo[q]) {
                std::fill(trk.stereo.begin(), trk.stereo.begin() + static_cast<long>(q), 1);
                break;
            }
    };
    const auto chain = [&](size_t k) {
        const Track& t = *jobs[k];
        Bus2& trk = dry[k]->trk;
        const uint64_t tseed = mixHash(opt.seed, strHash(t.id));
        std::vector<std::string> by;
        applyChain(t.fx, ChannelBuffer{trk.l, trk.r, trk.stereo}, FxEnv{sr, bpm, tseed, &sidechains, pr.tonic, pr.minor}, by);
        if (k < sources) {
            auto& sc = sidechains[t.id];
            sc.resize(frames);
            for (size_t i = 0; i < frames; ++i) sc[i] = trk.stereo[i / kQuantum] ? 0.5f * (trk.l[i] + trk.r[i]) : trk.l[i];
        }
    };
    const auto strip = [&](size_t k) {
        const Track& t = *jobs[k];
        Dry& d = *dry[k];
        d.stem.init(frames);
        if (opt.onStem && opt.freezeStems) {
            applyStrip(c, d.trk, 0, 1.0, nullptr, nullptr, nullptr, d.stem, nullptr);
        } else {
            const auto av = automation(t.autoVol, 0, from, P, [](double v) { return dbToGain(v); });
            const auto ap = automation(t.autoPan, 0, from, P, [](double v) { return v; });
            const auto ac = automation(t.autoCut, 20000, from, P, [sr](double v) { return std::min(v, sr / 2 - 200); });
            applyStrip(c, d.trk, t.pan, dbToGain(t.vol), &av, &ap, &ac, d.stem, nullptr);
        }
        d.trk = Bus2{};
    };
    const auto loop = [&] {
        ClipSource clips;
        VoiceBuffers voiceBufs;
        WaveCache waveCache;
        for (;;) {
            size_t k;
            {
                std::unique_lock<std::mutex> g(lock);
                wake.wait(g, [&] { return stop || next >= jobs.size() || next < committed + workers + 1; });
                if (stop || next >= jobs.size()) return;
                k = next++;
                dry[k] = std::make_unique<Dry>();
            }
            try {
                work(k, clips, voiceBufs, waveCache);
                {
                    std::unique_lock<std::mutex> g(lock);
                    wake.wait(g, [&] { return stop || chained >= std::min(k, sources); });
                    if (stop) return;
                }
                if (!opt.onTrackStereo) {
                    chain(k);
                    if (k < sources) {
                        {
                            std::lock_guard<std::mutex> g(lock);
                            ++chained;
                        }
                        wake.notify_all();
                        dry[k]->told = true;
                    }
                    strip(k);
                }
            } catch (...) {
                dry[k]->error = std::current_exception();
            }
            {
                std::lock_guard<std::mutex> g(lock);
                if (k < sources && !dry[k]->told) ++chained;
                dry[k]->ready = true;
            }
            wake.notify_all();
        }
    };
    std::vector<std::thread> pool;
    const auto finish = [&] {
        {
            std::lock_guard<std::mutex> g(lock);
            stop = true;
        }
        wake.notify_all();
        for (auto& th : pool) th.join();
        pool.clear();
    };
    struct Guard {
        const std::function<void()> f;
        ~Guard() { f(); }
    } guard{finish};
    for (size_t i = 0; i < workers; ++i) pool.emplace_back(loop);
    for (size_t k = 0; k < jobs.size(); ++k) {
        const Track& t = *jobs[k];
        if (opt.progress && !opt.progress(static_cast<double>(done++) / std::max<size_t>(1, jobs.size()))) {
            report.cancelled = true;
            return {};
        }
        {
            std::unique_lock<std::mutex> g(lock);
            wake.wait(g, [&] { return dry[k] && dry[k]->ready; });
        }
        if (dry[k]->error) std::rethrow_exception(dry[k]->error);
        struct Release {
            std::unique_ptr<Dry>& d;
            std::mutex& lock;
            std::condition_variable& wake;
            size_t& committed;
            ~Release() {
                {
                    std::lock_guard<std::mutex> g(lock);
                    d.reset();
                    ++committed;
                }
                wake.notify_all();
            }
        } release{dry[k], lock, wake, committed};
        const Bus2& stem = dry[k]->stem;
        const RenderReport& part = dry[k]->report;
        report.notes += part.notes;
        report.missingSamples += part.missingSamples;
        report.warnings.insert(report.warnings.end(), part.warnings.begin(), part.warnings.end());
        const bool silent = t.mute || (anySolo && !t.solo);
        if (opt.onTrackStereo) {
            opt.onTrackStereo(t.id, dry[k]->trk.stereo);
            chain(k);
            strip(k);
        }
        Bus2* dest = &master;
        if (!t.out.empty())
            if (auto it = busIn.find(t.out); it != busIn.end()) dest = it->second.get();
        std::vector<std::pair<Bus2*, float>> sends;
        for (const auto& [bid, lvl] : t.sends)
            if (auto it = busIn.find(bid); it != busIn.end() && lvl > -60 && t.out != bid) sends.push_back({it->second.get(), static_cast<float>(dbToGain(lvl))});
        if (opt.onStem) opt.onStem("track", t.id, stem.l, stem.r);
        if (opt.onStem && opt.freezeStems) {
            ++report.tracks;
            continue;
        }
        if (silent) continue;
        for (size_t i = 0; i < frames; ++i) {
            dest->l[i] += stem.l[i];
            dest->r[i] += stem.r[i];
        }
        for (auto& [bus, lvl] : sends)
            for (size_t i = 0; i < frames; ++i) {
                bus->l[i] += stem.l[i] * lvl;
                bus->r[i] += stem.r[i] * lvl;
            }
        std::fill(dest->stereo.begin(), dest->stereo.end(), 1);
        for (auto& [bus, lvl] : sends) std::fill(bus->stereo.begin(), bus->stereo.end(), 1);
        ++report.tracks;
    }
    if (opt.freezeStems) {
        AudioData none;
        none.sampleRate = sr;
        none.channels.assign(2, std::vector<float>(frames, 0.0f));
        if (opt.progress) opt.progress(1.0);
        return none;
    }
    finish();
    {
        std::vector<std::pair<std::string, Bus2*>> list;
        for (auto& [id, bus] : busIn) list.push_back({id, bus.get()});
        std::vector<Bus2> stems(list.size());
        std::vector<std::exception_ptr> errors(list.size());
        std::atomic<size_t> at{0};
        const auto one = [&] {
            for (size_t k = at++; k < list.size(); k = at++) {
                try {
                    Bus2& bus = *list[k].second;
                    const Bus* b = busSpec.at(list[k].first);
                    std::vector<std::string> by;
                    applyChain(b->fx, ChannelBuffer{bus.l, bus.r, bus.stereo}, FxEnv{sr, bpm, mixHash(opt.seed, strHash(list[k].first)), nullptr, pr.tonic, pr.minor}, by);
                    stems[k].init(frames);
                    applyStrip(c, bus, b->pan, dbToGain(b->vol), nullptr, nullptr, nullptr, stems[k], nullptr);
                    bus = Bus2{};
                } catch (...) {
                    errors[k] = std::current_exception();
                }
            }
        };
        std::vector<std::thread> extra;
        for (size_t i = 1; i < std::min(workers, list.size()); ++i) extra.emplace_back(one);
        one();
        for (auto& th : extra) th.join();
        for (size_t k = 0; k < list.size(); ++k) {
            if (errors[k]) std::rethrow_exception(errors[k]);
            if (opt.onStem) opt.onStem("bus", list[k].first, stems[k].l, stems[k].r);
            for (size_t i = 0; i < frames; ++i) {
                master.l[i] += stems[k].l[i];
                master.r[i] += stems[k].r[i];
            }
            std::fill(master.stereo.begin(), master.stereo.end(), 1);
            stems[k] = Bus2{};
        }
    }
    AudioData out;
    out.sampleRate = sr;
    out.channels.assign(2, std::vector<float>(frames));
    {
        std::vector<std::string> by;
        applyChain(pr.masterFx, ChannelBuffer{master.l, master.r, master.stereo}, FxEnv{sr, bpm, mixHash(opt.seed, 0x4D4153ull), nullptr, pr.tonic, pr.minor}, by);
    }
    Bus2 fin;
    fin.init(frames);
    applyStrip(c, master, 0, dbToGain(pr.masterVol), nullptr, nullptr, nullptr, fin, nullptr);
    for (size_t i = 0; i < frames; ++i) {
        for (int ch = 0; ch < 2; ++ch) {
            const float x = ch ? fin.r[i] : fin.l[i];
            if (!std::isfinite(x)) ++report.nonFinite;
            const float y = sanitize(x);
            out.channels[ch][i] = y;
            report.peak = std::max(report.peak, static_cast<double>(std::fabs(y)));
        }
    }
    if (opt.progress) opt.progress(1.0);
    return out;
}


namespace {

class ChunkStore : public NoteSink {
public:
    explicit ChunkStore(size_t total) : total_(total) {}
    void addMono(size_t at, const float* x, size_t n) override {
        const size_t end = std::min(total_, at + n);
        for (size_t i = at; i < end;) {
            Chunk& c = chunk(i / kFxSegment);
            const size_t base = (i / kFxSegment) * kFxSegment, lim = std::min(end, base + kFxSegment);
            for (; i < lim; ++i) {
                c.l[i - base] += x[i - at];
                c.r[i - base] += x[i - at];
            }
        }
    }
    void addStereo(size_t at, const float* xl, const float* xr, size_t n) override {
        const size_t end = std::min(total_, at + n);
        for (size_t i = at; i < end;) {
            Chunk& c = chunk(i / kFxSegment);
            const size_t base = (i / kFxSegment) * kFxSegment, lim = std::min(end, base + kFxSegment);
            for (; i < lim; ++i) {
                c.l[i - base] += xl[i - at];
                c.r[i - base] += xr[i - at];
            }
        }
        if (end > at)
            for (size_t q = at / kQuantum; q <= (end - 1) / kQuantum; ++q) chunk(q * kQuantum / kFxSegment).st[(q * kQuantum % kFxSegment) / kQuantum] = 1;
    }
    bool take(size_t s, size_t n, float* l, float* r, uint8_t* st, bool add) {
        const size_t ci = s / kFxSegment;
        while (!chunks_.empty() && chunks_.begin()->first < ci) chunks_.erase(chunks_.begin());
        auto it = chunks_.find(ci);
        if (it == chunks_.end()) {
            if (!add) {
                std::fill(l, l + n, 0.0f);
                std::fill(r, r + n, 0.0f);
                std::fill(st, st + (n + kQuantum - 1) / kQuantum, static_cast<uint8_t>(0));
            }
            return false;
        }
        const Chunk& c = it->second;
        for (size_t i = 0; i < n; ++i) {
            if (add) {
                l[i] += c.l[i];
                r[i] += c.r[i];
            } else {
                l[i] = c.l[i];
                r[i] = c.r[i];
            }
        }
        for (size_t q = 0; q < (n + kQuantum - 1) / kQuantum; ++q) st[q] = add ? static_cast<uint8_t>(st[q] | c.st[q]) : c.st[q];
        return true;
    }

private:
    struct Chunk {
        std::vector<float> l, r;
        std::vector<uint8_t> st;
    };
    Chunk& chunk(size_t ci) {
        auto it = chunks_.find(ci);
        if (it == chunks_.end()) {
            Chunk c;
            c.l.assign(kFxSegment, 0.0f);
            c.r.assign(kFxSegment, 0.0f);
            c.st.assign(kFxSegment / kQuantum, 0);
            it = chunks_.emplace(ci, std::move(c)).first;
        }
        return it->second;
    }
    size_t total_;
    std::map<size_t, Chunk> chunks_;
};

struct FxChainRT {
    std::vector<std::unique_ptr<FxProcessor>> procs;
    void build(const std::vector<FxSpec>& chain, const FxEnv& env, RenderReport& report) {
        for (const auto& fx : chain) {
            if (!fx.on) continue;
            auto p = makeFx(fx, env);
            if (p) procs.push_back(std::move(p));
        }
        (void)report;
    }
    void run(float* l, float* r, uint8_t* st, size_t n, size_t frame0) {
        for (auto& p : procs) {
            FxBlock b{l, r, st, n, frame0};
            p->process(b);
        }
    }
};

struct SegBuf {
    std::vector<float> l, r;
    std::vector<uint8_t> st;
    void init() {
        l.assign(kFxSegment, 0.0f);
        r.assign(kFxSegment, 0.0f);
        st.assign(kFxSegment / kQuantum + 1, 0);
    }
    void clear() {
        std::fill(l.begin(), l.end(), 0.0f);
        std::fill(r.begin(), r.end(), 0.0f);
        std::fill(st.begin(), st.end(), 0);
    }
    SegOut out() { return SegOut{l.data(), r.data(), st.data()}; }
};

}

struct StreamEngine::Impl {
    struct TrackSeg {
        std::vector<float> l, r;
        std::vector<uint8_t> st;
    };
    struct Item {
        size_t pos = 0, n = 0;
        std::vector<TrackSeg> segs;
    };
    struct TrackRT {
        const Track* t = nullptr;
        uint64_t tseed = 0;
        std::vector<size_t> order;
        size_t next = 0;
        std::unique_ptr<ChunkStore> inst, clips;
        bool clipsDone = false;
        FxChainRT fx;
        ParamTimeline av{1}, ap{0}, ac{20000};
        std::unique_ptr<StripProc> strip;
        int dest = -1;
        std::vector<std::pair<int, float>> sends;
        bool sc = false;
        const std::vector<uint8_t>* stereo = nullptr;
        bool mute = false, solo = false;
        float gain = 1.0f;
    };
    struct BusRT {
        std::string id;
        const Bus* b = nullptr;
        FxChainRT fx;
        std::unique_ptr<StripProc> strip;
        SegBuf seg;
    };
    struct MixChange {
        double vol, pan;
        bool mute, solo;
    };

    const Project& pr;
    RenderOptions opt;
    RenderReport& report;
    double sr, from, end, P, bpm;
    size_t frames = 0, posA = 0, posB = 0;
    std::unique_ptr<NoiseTable> noise;
    Context c{};
    std::shared_ptr<SampleStore> store;
    SampleStore& samples;
    ClipSource clipSrc;
    VoiceBuffers voiceBufs;
    WaveCache waveCache;
    std::vector<std::unique_ptr<TrackRT>> tracks;
    std::map<std::string, size_t> trackIdx;
    std::vector<std::unique_ptr<BusRT>> buses;
    std::map<std::string, std::vector<float>> sidechains;
    FxChainRT masterFx;
    std::unique_ptr<StripProc> finalStrip;
    SegBuf master, fin;
    std::mutex qm;
    std::deque<std::unique_ptr<Item>> queue;
    std::vector<std::unique_ptr<Item>> pool;
    std::mutex mm;
    std::map<std::string, MixChange> pending;
    double pendingMaster = std::numeric_limits<double>::quiet_NaN();
    struct LevelBlock {
        size_t pos = 0, n = 0;
        std::vector<float> tracks;
        float master = 0;
    };
    std::mutex lm;
    std::deque<LevelBlock> levels;

    Impl(const Project& p, const RenderOptions& o, RenderReport& rep, const std::map<std::string, std::vector<uint8_t>>* stereoOverride)
        : pr(p), opt(o), report(rep), store(o.samples ? o.samples : std::make_shared<SampleStore>(p.dir, o.libraryDir, p.bufferRate)), samples(*store) {
        report.warnings.insert(report.warnings.end(), pr.warnings.begin(), pr.warnings.end());
        sr = opt.sampleRate;
        from = opt.fromBeat ? opt.fromBeat : pr.fromBeat;
        end = opt.toBeat ? *opt.toBeat : pr.endBeat;
        P = pr.period;
        bpm = pr.bpm > 0 ? pr.bpm : 60.0 / P;
        frames = static_cast<size_t>(std::ceil(std::max(0.0, (end - from) * P + pr.tail) * sr));
        noise = std::make_unique<NoiseTable>(sr, mixHash(opt.seed, 0x6E6F697365ull));
        c = Context{sr, from, P, frames, opt.seed, noise.get(), &report};
        std::map<std::string, int> busIdx;
        std::vector<std::string> busIds;
        for (const auto& b : pr.buses)
            if (!b.mute) busIds.push_back(b.id);
        std::sort(busIds.begin(), busIds.end());
        busIds.erase(std::unique(busIds.begin(), busIds.end()), busIds.end());
        for (const auto& id : busIds) {
            auto br = std::make_unique<BusRT>();
            br->id = id;
            for (const auto& b : pr.buses)
                if (b.id == id && !b.mute) br->b = &b;
            br->fx.build(br->b->fx, FxEnv{sr, bpm, mixHash(opt.seed, strHash(id)), nullptr, pr.tonic, pr.minor}, report);
            br->strip = std::make_unique<StripProc>(sr, br->b->pan, dbToGain(br->b->vol), nullptr, nullptr, nullptr);
            br->seg.init();
            busIdx[id] = static_cast<int>(buses.size());
            buses.push_back(std::move(br));
        }
        std::set<std::string> only(opt.onlyTracks.begin(), opt.onlyTracks.end());
        std::set<std::string> scSources;
        for (const Track& t : pr.tracks)
            for (const auto& f : t.fx)
                if (f.on && f.type == "duck" && f.params.is_object() && f.params.contains("source") && f.params["source"].is_string())
                    scSources.insert(f.params["source"].get<std::string>());
        const bool anySolo = std::any_of(pr.tracks.begin(), pr.tracks.end(), [](const Track& t) { return t.solo; });
        std::vector<const Track*> ord;
        for (const Track& t : pr.tracks)
            if (scSources.count(t.id)) ord.push_back(&t);
        for (const Track& t : pr.tracks)
            if (!scSources.count(t.id)) ord.push_back(&t);
        for (const Track* tp : ord) {
            const Track& t = *tp;
            if (!only.empty() && !only.count(t.id)) continue;
            if (t.inst.kind == InstrumentKind::Unsupported && t.clips.empty() && t.voices.empty()) continue;
            auto tr = std::make_unique<TrackRT>();
            tr->t = &t;
            tr->mute = t.mute;
            tr->solo = t.solo;
            tr->tseed = mixHash(opt.seed, strHash(t.id));
            for (size_t i = 0; i < t.notes.size(); ++i) tr->order.push_back(i);
            std::stable_sort(tr->order.begin(), tr->order.end(), [&](size_t a, size_t b) { return t.notes[a].beat < t.notes[b].beat; });
            tr->inst = std::make_unique<ChunkStore>(frames);
            tr->clips = std::make_unique<ChunkStore>(frames);
            tr->sc = scSources.count(t.id) > 0 && !(t.mute || (anySolo && !t.solo));
            if (tr->sc) sidechains[t.id].assign(frames, 0.0f);
            tr->fx.build(t.fx, FxEnv{sr, bpm, tr->tseed, &sidechains, pr.tonic, pr.minor}, report);
            tr->av = automation(t.autoVol, 0, from, P, [](double v) { return dbToGain(v); });
            tr->ap = automation(t.autoPan, 0, from, P, [](double v) { return v; });
            tr->ac = automation(t.autoCut, 20000, from, P, [this](double v) { return std::min(v, sr / 2 - 200); });
            tr->strip = std::make_unique<StripProc>(sr, t.pan, dbToGain(t.vol), &tr->av, &tr->ap, &tr->ac);
            tr->gain = static_cast<float>(dbToGain(t.vol));
            if (!t.out.empty())
                if (auto it = busIdx.find(t.out); it != busIdx.end()) tr->dest = it->second;
            for (const auto& [bid, lvl] : t.sends)
                if (auto it = busIdx.find(bid); it != busIdx.end() && lvl > -60 && t.out != bid) tr->sends.push_back({it->second, static_cast<float>(dbToGain(lvl))});
            if (stereoOverride)
                if (auto it = stereoOverride->find(t.id); it != stereoOverride->end()) tr->stereo = &it->second;
            trackIdx[t.id] = tracks.size();
            tracks.push_back(std::move(tr));
            ++report.tracks;
        }
        masterFx.build(pr.masterFx, FxEnv{sr, bpm, mixHash(opt.seed, 0x4D4153ull), nullptr, pr.tonic, pr.minor}, report);
        finalStrip = std::make_unique<StripProc>(sr, 0, dbToGain(pr.masterVol), nullptr, nullptr, nullptr);
        master.init();
        fin.init();
    }

    void renderNotes(TrackRT& tr, size_t horizon) {
        const Track& t = *tr.t;
        while (tr.next < tr.order.size()) {
            const size_t idx = tr.order[tr.next];
            const Note& nt = t.notes[idx];
            if (nt.beat >= from && nt.beat < end && frameAt((nt.beat - from) * P, sr) >= horizon) break;
            ++tr.next;
            if (!(nt.beat >= from && nt.beat < end)) continue;
            const double vel = nt.velocity / 127.0;
            const double t0 = (nt.beat - from) * P, dur = nt.length * P;
            const uint64_t ns = mixHash(tr.tseed, idx + 1);
            NoteSink& out = *tr.inst;
            if (nt.voice >= 0 && nt.voice < static_cast<int>(t.voices.size())) {
                renderVoice(c, t, t.voices[static_cast<size_t>(nt.voice)], t0, vel, out, voiceBufs, waveCache, ns);
                ++report.notes;
                continue;
            }
            switch (t.inst.kind) {
            case InstrumentKind::Synth: renderSynth(c, t.inst.synth, nt.pitch, vel, t0, dur, out, ns, &nt); break;
            case InstrumentKind::SynthDrums: renderDrum(c, t.inst, nt.pitch, vel, t0, out, ns); break;
            case InstrumentKind::Multi: renderMulti(c, t.inst.multi, samples, nt.pitch, vel, t0, dur, out, &nt); break;
            default: break;
            }
            ++report.notes;
        }
        if (!tr.clipsDone) {
            tr.clipsDone = true;
            renderClips(c, t, clipSrc, *tr.clips);
        }
    }

    bool produceA() {
        if (posA >= frames) return false;
        const size_t n = std::min(kFxSegment, frames - posA);
        const size_t nq = (n + kQuantum - 1) / kQuantum;
        const size_t horizon = std::min(frames, posA + n + kFxSegment);
        std::unique_ptr<Item> it;
        {
            std::lock_guard<std::mutex> lk(qm);
            if (!pool.empty()) {
                it = std::move(pool.back());
                pool.pop_back();
            }
        }
        if (!it) {
            it = std::make_unique<Item>();
            it->segs.resize(tracks.size());
            for (auto& s : it->segs) {
                s.l.assign(kFxSegment, 0.0f);
                s.r.assign(kFxSegment, 0.0f);
                s.st.assign(kFxSegment / kQuantum + 1, 0);
            }
        }
        it->pos = posA;
        it->n = n;
        for (size_t k = 0; k < tracks.size(); ++k) {
            TrackRT& tr = *tracks[k];
            const Track& t = *tr.t;
            renderNotes(tr, horizon);
            TrackSeg& s = it->segs[k];
            tr.inst->take(posA, n, s.l.data(), s.r.data(), s.st.data(), false);
            if (t.modeGain != 1.0)
                for (size_t i = 0; i < n; ++i) {
                    s.l[i] *= static_cast<float>(t.modeGain);
                    s.r[i] *= static_cast<float>(t.modeGain);
                }
            tr.clips->take(posA, n, s.l.data(), s.r.data(), s.st.data(), true);
            if (tr.stereo)
                for (size_t q = 0; q < nq; ++q) {
                    const size_t g = posA / kQuantum + q;
                    s.st[q] = g < tr.stereo->size() ? (*tr.stereo)[g] : 0;
                }
            tr.fx.run(s.l.data(), s.r.data(), s.st.data(), n, posA);
            if (tr.sc) {
                auto& v = sidechains[t.id];
                for (size_t i = 0; i < n; ++i) v[posA + i] = s.st[i / kQuantum] ? 0.5f * (s.l[i] + s.r[i]) : s.l[i];
            }
        }
        posA += n;
        std::lock_guard<std::mutex> lk(qm);
        queue.push_back(std::move(it));
        return true;
    }

    size_t queued() {
        std::lock_guard<std::mutex> lk(qm);
        return queue.size();
    }

    void applyPending() {
        std::lock_guard<std::mutex> lk(mm);
        for (auto& [id, ch] : pending) {
            auto it = trackIdx.find(id);
            if (it == trackIdx.end()) continue;
            TrackRT& tr = *tracks[it->second];
            tr.strip->setFader(dbToGain(ch.vol));
            tr.gain = static_cast<float>(dbToGain(ch.vol));
            tr.strip->setPan(ch.pan);
            tr.mute = ch.mute;
            tr.solo = ch.solo;
        }
        pending.clear();
        if (!std::isnan(pendingMaster)) {
            finalStrip->setFader(dbToGain(pendingMaster));
            pendingMaster = std::numeric_limits<double>::quiet_NaN();
        }
    }

    size_t consumeB(float* outL, float* outR) {
        std::unique_ptr<Item> it;
        {
            std::lock_guard<std::mutex> lk(qm);
            if (queue.empty()) return 0;
            it = std::move(queue.front());
            queue.pop_front();
        }
        applyPending();
        const size_t n = it->n, pos = it->pos;
        master.clear();
        for (auto& b : buses) b->seg.clear();
        bool anySolo = false;
        for (auto& tr : tracks) anySolo = anySolo || tr->solo;
        LevelBlock lb;
        lb.pos = pos;
        lb.n = n;
        lb.tracks.assign(tracks.size(), 0.0f);
        for (size_t k = 0; k < tracks.size(); ++k) {
            TrackRT& tr = *tracks[k];
            if (tr.mute || (anySolo && !tr.solo)) continue;
            TrackSeg& s = it->segs[k];
            float pk = 0;
            for (size_t i = 0; i < n && i < s.l.size(); ++i) pk = std::max(pk, std::max(std::fabs(s.l[i]), std::fabs(s.r[i])));
            lb.tracks[k] = pk * tr.gain;
            SegBuf& dest = tr.dest >= 0 ? buses[static_cast<size_t>(tr.dest)]->seg : master;
            std::vector<std::pair<SegOut, float>> ss;
            for (auto& [bi, lvl] : tr.sends) ss.push_back({buses[static_cast<size_t>(bi)]->seg.out(), lvl});
            tr.strip->process(s.l.data(), s.r.data(), s.st.data(), n, pos, dest.out(), dest.st.size(), &ss);
        }
        for (auto& b : buses) {
            b->fx.run(b->seg.l.data(), b->seg.r.data(), b->seg.st.data(), n, pos);
            b->strip->process(b->seg.l.data(), b->seg.r.data(), b->seg.st.data(), n, pos, master.out(), master.st.size(), nullptr);
        }
        masterFx.run(master.l.data(), master.r.data(), master.st.data(), n, pos);
        fin.clear();
        finalStrip->process(master.l.data(), master.r.data(), master.st.data(), n, pos, fin.out(), fin.st.size(), nullptr);
        for (size_t i = 0; i < n; ++i) {
            for (int ch = 0; ch < 2; ++ch) {
                const float x = ch ? fin.r[i] : fin.l[i];
                if (!std::isfinite(x)) ++report.nonFinite;
                const float y = sanitize(x);
                (ch ? outR : outL)[i] = y;
                report.peak = std::max(report.peak, static_cast<double>(std::fabs(y)));
                lb.master = std::max(lb.master, std::fabs(y));
            }
        }
        {
            std::lock_guard<std::mutex> lk(lm);
            levels.push_back(std::move(lb));
            while (levels.size() > 64) levels.pop_front();
        }
        posB = pos + n;
        std::lock_guard<std::mutex> lk(qm);
        pool.push_back(std::move(it));
        return n;
    }
};

StreamEngine::StreamEngine(const Project& project, const RenderOptions& options, RenderReport& report, const std::map<std::string, std::vector<uint8_t>>* stereoOverride)
    : impl_(std::make_unique<Impl>(project, options, report, stereoOverride)) {}
StreamEngine::~StreamEngine() = default;
size_t StreamEngine::totalFrames() const { return impl_->frames; }
size_t StreamEngine::position() const { return impl_->posB; }
size_t StreamEngine::rendered() const { return impl_->posA; }
double StreamEngine::sampleRate() const { return impl_->sr; }
bool StreamEngine::produce() { return impl_->produceA(); }
size_t StreamEngine::queued() const { return impl_->queued(); }
size_t StreamEngine::consume(float* l, float* r) { return impl_->consumeB(l, r); }
void StreamEngine::setTrackMix(const std::string& id, double volDb, double pan, bool mute, bool solo) {
    std::lock_guard<std::mutex> lk(impl_->mm);
    impl_->pending[id] = Impl::MixChange{volDb, pan, mute, solo};
}
bool StreamEngine::levelsAt(size_t frame, std::vector<std::pair<std::string, float>>& out, float& master) const {
    out.clear();
    master = 0;
    std::lock_guard<std::mutex> lk(impl_->lm);
    for (auto it = impl_->levels.rbegin(); it != impl_->levels.rend(); ++it) {
        if (it->pos <= frame) {
            for (size_t k = 0; k < impl_->tracks.size() && k < it->tracks.size(); ++k) out.push_back({impl_->tracks[k]->t->id, it->tracks[k]});
            master = it->master;
            return true;
        }
    }
    return false;
}
void StreamEngine::setMasterVol(double db) {
    std::lock_guard<std::mutex> lk(impl_->mm);
    impl_->pendingMaster = db;
}
size_t StreamEngine::render(float* l, float* r, size_t maxFrames) {
    size_t done = 0;
    while (done < maxFrames) {
        if (impl_->posB >= impl_->frames) break;
        if (maxFrames - done < kFxSegment && impl_->posB + (maxFrames - done) < impl_->frames) break;
        while (!impl_->queued() && impl_->produceA()) {
        }
        const size_t k = impl_->consumeB(l + done, r + done);
        if (!k) break;
        done += k;
    }
    return done;
}

}
