#include "inkbeat/fx.hpp"

#include <algorithm>
#include <array>
#include <memory>
#include <cmath>
#include <complex>
#include <map>

#include "inkbeat/dsp.hpp"

namespace inkbeat {

namespace {

constexpr size_t kQuantum = 128;

double num(const nlohmann::json& j, const char* k, double def) {
    if (!j.is_object()) return def;
    auto it = j.find(k);
    if (it == j.end()) return def;
    if (it->is_number()) return it->get<double>();
    if (it->is_boolean()) return it->get<bool>() ? 1.0 : 0.0;
    return def;
}

std::string str(const nlohmann::json& j, const char* k, const std::string& def) {
    if (!j.is_object()) return def;
    auto it = j.find(k);
    return it != j.end() && it->is_string() ? it->get<std::string>() : def;
}

bool flag(const nlohmann::json& j, const char* k, bool def) {
    if (!j.is_object()) return def;
    auto it = j.find(k);
    if (it == j.end()) return def;
    if (it->is_boolean()) return it->get<bool>();
    if (it->is_number()) return it->get<double>() != 0;
    return def;
}

double syncTime(const std::string& div, double bpm) {
    static const std::map<std::string, double> D = {{"1/1", 4}, {"1/2", 2}, {"1/4", 1}, {"1/4.", 1.5}, {"1/4T", 2.0 / 3}, {"1/8", 0.5}, {"1/8.", 0.75},
                                                    {"1/8T", 1.0 / 3}, {"1/16", 0.25}, {"1/16.", 0.375}, {"1/32", 0.125}};
    auto it = D.find(div);
    return (it == D.end() ? 0.5 : it->second) * 60.0 / std::max(1.0, bpm);
}

void markStereo(ChannelBuffer& b) { std::fill(b.stereo.begin(), b.stereo.end(), 1); }

void mixWetDry(ChannelBuffer& b, const std::vector<float>& wl, const std::vector<float>& wr, double mix) {
    const float d = static_cast<float>(std::cos(mix * kPi / 2)), w = static_cast<float>(std::sin(mix * kPi / 2));
    for (size_t i = 0; i < b.l.size(); ++i) {
        b.l[i] = sanitize(b.l[i] * d + wl[i] * w);
        b.r[i] = sanitize(b.r[i] * d + wr[i] * w);
    }
}

class FracDelay {
public:
    explicit FracDelay(size_t maxFrames) : buf_(maxFrames + 4, 0.0f) {}
    float process(float x, double delayFrames) {
        const size_t n = buf_.size();
        buf_[w_] = x;
        double rp = static_cast<double>(w_) - delayFrames;
        while (rp < 0) rp += static_cast<double>(n);
        const size_t i0 = static_cast<size_t>(rp) % n, i1 = (i0 + 1) % n;
        const double f = rp - std::floor(rp);
        const float y = static_cast<float>(buf_[i0] * (1 - f) + buf_[i1] * f);
        w_ = (w_ + 1) % n;
        return y;
    }

private:
    std::vector<float> buf_;
    size_t w_ = 0;
};

struct FftPlan {
    size_t n = 0;
    std::vector<std::complex<double>> tw;
    std::vector<size_t> rev;
    explicit FftPlan(size_t size) : n(size), tw(size / 2), rev(size) {
        for (size_t k = 0; k < n / 2; ++k) tw[k] = std::polar(1.0, -2 * kPi * static_cast<double>(k) / static_cast<double>(n));
        size_t bits = 0;
        while ((size_t(1) << bits) < n) ++bits;
        for (size_t i = 0; i < n; ++i) {
            size_t r = 0;
            for (size_t b = 0; b < bits; ++b)
                if (i & (size_t(1) << b)) r |= size_t(1) << (bits - 1 - b);
            rev[i] = r;
        }
    }
    void run(std::vector<std::complex<double>>& a, bool inverse) const {
        for (size_t i = 0; i < n; ++i)
            if (i < rev[i]) std::swap(a[i], a[rev[i]]);
        for (size_t len = 2; len <= n; len <<= 1) {
            const size_t half = len / 2, step = n / len;
            for (size_t i = 0; i < n; i += len)
                for (size_t j = 0; j < half; ++j) {
                    const auto w = inverse ? std::conj(tw[j * step]) : tw[j * step];
                    const auto u = a[i + j], v = a[i + j + half] * w;
                    a[i + j] = u + v;
                    a[i + j + half] = u - v;
                }
        }
        if (inverse) {
            const double k = 1.0 / static_cast<double>(n);
            for (auto& x : a) x *= k;
        }
    }
};

void convolve2(const std::vector<float>& xl, const std::vector<float>& xr, const std::vector<float>& h0, const std::vector<float>& h1, std::vector<float>& yl, std::vector<float>& yr) {
    const size_t n = xl.size(), m = std::max(h0.size(), h1.size());
    yl.assign(n, 0.0f);
    yr.assign(n, 0.0f);
    if (!m || !n) return;
    size_t N = 1;
    while (N < 2 * m) N <<= 1;
    N = std::max<size_t>(N, 8192);
    const size_t block = N - m + 1;
    const FftPlan plan(N);
    std::vector<std::complex<double>> H(N), H0(N), H1(N);
    for (size_t k = 0; k < h0.size(); ++k) H[k].real(h0[k]);
    for (size_t k = 0; k < h1.size(); ++k) H[k].imag(h1[k]);
    plan.run(H, false);
    for (size_t k = 0; k < N; ++k) {
        const auto a = H[k], b = std::conj(H[(N - k) % N]);
        H0[k] = (a + b) * 0.5;
        H1[k] = (a - b) * std::complex<double>(0, -0.5);
    }
    std::vector<std::complex<double>> Z(N), W(N);
    for (size_t start = 0; start < n; start += block) {
        const size_t len = std::min(block, n - start);
        bool any = false;
        for (size_t i = 0; i < len && !any; ++i) any = xl[start + i] != 0.0f || xr[start + i] != 0.0f;
        if (!any) continue;
        std::fill(Z.begin(), Z.end(), std::complex<double>(0));
        for (size_t i = 0; i < len; ++i) Z[i] = {xl[start + i], xr[start + i]};
        plan.run(Z, false);
        for (size_t k = 0; k < N; ++k) {
            const auto a = Z[k], b = std::conj(Z[(N - k) % N]);
            const auto XL = (a + b) * 0.5, XR = (a - b) * std::complex<double>(0, -0.5);
            W[k] = XL * H0[k] + std::complex<double>(0, 1) * (XR * H1[k]);
        }
        plan.run(W, true);
        const size_t lim = std::min(N, n - start);
        for (size_t i = 0; i < lim; ++i) {
            yl[start + i] += static_cast<float>(W[i].real());
            yr[start + i] += static_cast<float>(W[i].imag());
        }
    }
}

void processEq(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    std::vector<Biquad> fl, fr;
    if (p.contains("bands") && p["bands"].is_array())
        for (const auto& band : p["bands"]) {
            if (!flag(band, "on", true)) continue;
            Biquad q;
            q.set(filterTypeFromName(str(band, "type", "peaking")), num(band, "f", 1000), num(band, "q", 1), num(band, "g", 0), sr);
            fl.push_back(q);
            fr.push_back(q);
        }
    const float out = static_cast<float>(dbToGain(num(p, "out", 0)));
    for (size_t i = 0; i < b.l.size(); ++i) {
        float x = b.l[i], y = b.r[i];
        for (size_t k = 0; k < fl.size(); ++k) {
            x = fl[k].process(x);
            y = fr[k].process(y);
        }
        b.l[i] = sanitize(x * out);
        b.r[i] = sanitize(y * out);
    }
}

void processFilter(const nlohmann::json& p, ChannelBuffer& b, const FxEnv& env) {
    const double sr = env.sampleRate;
    const FilterType t = filterTypeFromName(str(p, "type", "lowpass"));
    const double cutoff = num(p, "cutoff", 2000), q = num(p, "q", 1);
    const double rate = flag(p, "sync", true) ? 1.0 / syncTime(str(p, "rate_div", "1/2"), env.bpm) : num(p, "rate", 1);
    const double depth = num(p, "depth", 0) * cutoff * 0.9;
    std::vector<float> wl(b.l.size()), wr(b.r.size());
    Biquad fl, fr;
    double last = -1;
    for (size_t i = 0; i < b.l.size(); ++i) {
        const double f = std::clamp(cutoff + depth * std::sin(2 * kPi * rate * static_cast<double>(i) / sr), 0.0, sr / 2);
        if (std::fabs(f - last) > std::max(1e-9, last * 2e-5)) {
            last = f;
            fl.set(t, f, q, 0, sr);
            fr.set(t, f, q, 0, sr);
        }
        wl[i] = fl.process(b.l[i]);
        wr[i] = fr.process(b.r[i]);
    }
    mixWetDry(b, wl, wr, num(p, "mix", 1));
}

std::vector<float> shaperCurve(const std::string& type, double drive) {
    const size_t n = 2048;
    std::vector<float> c(n);
    const double k = std::max(1.0, drive);
    for (size_t i = 0; i < n; ++i) {
        const double x = static_cast<double>(i) * 2 / (n - 1) - 1;
        double y;
        if (type == "hard") y = std::clamp(x * k, -1.0, 1.0);
        else if (type == "tube") {
            const double z = x * k;
            y = z >= 0 ? std::tanh(z) : std::tanh(z * 0.6) / 0.85;
        } else if (type == "fold") y = std::sin(x * k * kPi / 2);
        else y = std::tanh(x * k) / std::tanh(k);
        c[i] = static_cast<float>(std::clamp(y, -1.0, 1.0));
    }
    return c;
}

double besselI0(double x) {
    double sum = 1, term = 1;
    for (int k = 1; k < 40; ++k) {
        term *= (x / (2 * k)) * (x / (2 * k));
        sum += term;
    }
    return sum;
}

const std::vector<float>& halfbandKernel() {
    static const std::vector<float> h = [] {
        const int L = 257;
        const double beta = 8.6;
        const double fc = 21000.0 / 176400.0;
        std::vector<double> k(L);
        double sum = 0;
        for (int i = 0; i < L; ++i) {
            const double m = i - (L - 1) / 2.0;
            const double s = m == 0 ? 2 * fc : std::sin(2 * kPi * fc * m) / (kPi * m);
            const double r = 2.0 * i / (L - 1) - 1;
            const double w = besselI0(beta * std::sqrt(std::max(0.0, 1 - r * r))) / besselI0(beta);
            k[i] = s * w;
            sum += k[i];
        }
        std::vector<float> out(L);
        for (int i = 0; i < L; ++i) out[i] = static_cast<float>(k[i] / sum);
        return out;
    }();
    return h;
}

void oversampledShape(const std::vector<float>& x, const std::vector<float>& curve, std::vector<float>& y) {
    const auto& h = halfbandKernel();
    const size_t L = h.size(), n = x.size();
    const size_t latency = 192 - (L - 1) / 4;
    const size_t taps = (L + 3) / 4;
    std::vector<std::vector<float>> poly(4, std::vector<float>(taps, 0.0f));
    for (size_t k = 0; k < L; ++k) poly[k % 4][k / 4] = h[k] * 4;
    std::vector<float> xp(n + taps, 0.0f);
    std::copy(x.begin(), x.end(), xp.begin() + static_cast<long>(taps));
    std::vector<uint32_t> nz(n + 1, 0);
    for (size_t i = 0; i < n; ++i) nz[i + 1] = nz[i] + (x[i] != 0.0f ? 1u : 0u);
    auto quiet = [&](long a, long b) {
        a = std::max<long>(a, 0);
        b = std::min<long>(b, static_cast<long>(n) - 1);
        return a > b || nz[static_cast<size_t>(b) + 1] == nz[static_cast<size_t>(a)];
    };
    const float zero = shape(curve, 0.0f);
    std::vector<float> s(4 * n + L, zero);
    const size_t off = L;
    for (size_t i = 0; i < n; ++i) {
        if (quiet(static_cast<long>(i) - static_cast<long>(taps), static_cast<long>(i))) continue;
        const float* base = &xp[i + taps];
        for (size_t ph = 0; ph < 4; ++ph) {
            const float* c = poly[ph].data();
            float acc = 0;
            for (size_t j = 0; j < taps; ++j) acc += c[j] * base[-static_cast<long>(j)];
            s[off + 4 * i + ph] = shape(curve, acc);
        }
    }
    y.assign(n, 0.0f);
    double hs = 0;
    for (float v : h) hs += v;
    const float still = static_cast<float>(zero * hs);
    const long reach = static_cast<long>(L / 4 + taps + 2);
    for (size_t i = 0; i + latency < n; ++i) {
        if (quiet(static_cast<long>(i) - reach, static_cast<long>(i))) {
            y[i + latency] = still;
            continue;
        }
        const float* base = &s[off + 4 * i];
        float acc = 0;
        for (size_t k = 0; k < L; ++k) acc += h[k] * base[-static_cast<long>(k)];
        y[i + latency] = acc;
    }
}

void processDrive(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const auto curve = shaperCurve(str(p, "type", "tube"), dbToGain(num(p, "drive", 6)));
    std::vector<float> wl, wr;
    oversampledShape(b.l, curve, wl);
    oversampledShape(b.r, curve, wr);
    Biquad tl, tr;
    tl.set(FilterType::Lowpass, num(p, "tone", 9000), 1, 0, sr);
    tr = tl;
    const float post = static_cast<float>(dbToGain(num(p, "output", -3)));
    for (size_t i = 0; i < wl.size(); ++i) {
        wl[i] = tl.process(wl[i]) * post;
        wr[i] = tr.process(wr[i]) * post;
    }
    mixWetDry(b, wl, wr, num(p, "mix", 0.5));
}

void processDelay(const nlohmann::json& p, ChannelBuffer& b, const FxEnv& env) {
    const double sr = env.sampleRate;
    const double t = flag(p, "sync", true) ? syncTime(str(p, "div", "1/8."), env.bpm) : num(p, "ms", 300) / 1e3;
    const double minFrames = static_cast<double>(kQuantum);
    const double dl = std::max(minFrames, std::min(3.9, t) * sr);
    const double dr = std::max(minFrames, (flag(p, "pingpong", true) ? std::min(3.9, t) : 1e-4) * sr);
    const float fb = static_cast<float>(num(p, "feedback", 0.3));
    Biquad hp, lp;
    hp.set(FilterType::Highpass, num(p, "hp", 300), 1, 0, sr);
    lp.set(FilterType::Lowpass, num(p, "lp", 6000), 1, 0, sr);
    FracDelay DL(static_cast<size_t>(4 * sr) + 8), DR(static_cast<size_t>(4 * sr) + 8);
    std::vector<float> wl(b.l.size()), wr(b.r.size());
    float lastR = 0;
    for (size_t i = 0; i < b.l.size(); ++i) {
        const bool st = b.stereo[i / kQuantum] != 0;
        const float mono = st ? 0.5f * (b.l[i] + b.r[i]) : b.l[i];
        const float x = lp.process(hp.process(mono + fb * lastR));
        const float ol = DL.process(x, dl);
        const float orr = DR.process(ol, dr);
        lastR = orr;
        wl[i] = ol;
        wr[i] = orr;
    }
    mixWetDry(b, wl, wr, num(p, "mix", 0.18));
    markStereo(b);
}

uint32_t mulberry(uint32_t& seed) {
    seed += 0x6D2B79F5u;
    uint32_t t = seed;
    t = static_cast<uint32_t>(static_cast<int32_t>(t ^ (t >> 15)) * static_cast<int64_t>(static_cast<int32_t>(t | 1u)));
    const uint32_t m = static_cast<uint32_t>(static_cast<int32_t>(t ^ (t >> 7)) * static_cast<int64_t>(static_cast<int32_t>(t | 61u)));
    t ^= t + m;
    return t ^ (t >> 14);
}

void processReverb(const nlohmann::json& p, ChannelBuffer& b, const FxEnv& env) {
    const double sr = env.sampleRate;
    const auto ir = makeReverbIR(sr, num(p, "decay", 1.8), num(p, "damping", 0.5), num(p, "width", 1), static_cast<int>(num(p, "model", 0)), env.seed);
    const double pre = num(p, "predelay", 20) / 1e3 * sr;
    FracDelay pl(static_cast<size_t>(sr) + 8), pr(static_cast<size_t>(sr) + 8);
    Biquad lcl, lcr;
    lcl.set(FilterType::Highpass, num(p, "lowcut", 250), 1, 0, sr);
    lcr = lcl;
    std::vector<float> xl(b.l.size()), xr(b.r.size());
    for (size_t i = 0; i < b.l.size(); ++i) {
        xl[i] = lcl.process(pre > 0 ? pl.process(b.l[i], pre) : b.l[i]);
        xr[i] = lcr.process(pre > 0 ? pr.process(b.r[i], pre) : b.r[i]);
    }
    std::vector<float> wl, wr;
    convolveStereo(xl, xr, ir, sr, wl, wr);
    mixWetDry(b, wl, wr, num(p, "mix", 0.2));
    markStereo(b);
}

class ChromeCompressor {
public:
    ChromeCompressor(double sampleRate) : sr_(static_cast<float>(sampleRate)) {}

    void process(std::vector<float>& l, std::vector<float>& r, float dbThreshold, float dbKnee, float ratio, float attackTime, float releaseTime) {
        const float k = updateCurve(dbThreshold, dbKnee, ratio);
        const float fullRangeGain = saturate(1, k);
        float fullRangeMakeup = 1 / fullRangeGain;
        fullRangeMakeup = std::pow(fullRangeMakeup, 0.6f);
        const float masterGain = fullRangeMakeup;
        attackTime = std::max(0.001f, attackTime);
        const float attackFrames = attackTime * sr_;
        const float releaseFrames = sr_ * releaseTime;
        const float satReleaseFrames = 0.0025f * sr_;
        const float y1 = releaseFrames * 0.09f, y2 = releaseFrames * 0.16f, y3 = releaseFrames * 0.42f, y4 = releaseFrames * 0.98f;
        const float kA = 0.9999999999999998f * y1 + 1.8432219684323923e-16f * y2 - 1.9373394351676423e-16f * y3 + 8.824516011816245e-18f * y4;
        const float kB = -1.5788320352845888f * y1 + 2.3305837032074286f * y2 - 0.9141194204840429f * y3 + 0.1623677525612032f * y4;
        const float kC = 0.5334142869106424f * y1 - 1.272736789213631f * y2 + 0.9258856042207512f * y3 - 0.18656310191776226f * y4;
        const float kD = 0.08783463138207234f * y1 - 0.1694162967925622f * y2 + 0.08588057951595272f * y3 - 0.00429891410546283f * y4;
        const float kE = -0.042416883008123074f * y1 + 0.1115693827987602f * y2 - 0.09764676325265872f * y3 + 0.028494263462021576f * y4;
        const unsigned preDelayFrames = std::min(1023u, static_cast<unsigned>(0.006f * sr_));
        if (lastPreDelay_ != preDelayFrames) {
            lastPreDelay_ = preDelayFrames;
            std::fill(delayL_.begin(), delayL_.end(), 0.0f);
            std::fill(delayR_.begin(), delayR_.end(), 0.0f);
            readIdx_ = 0;
            writeIdx_ = static_cast<int>(preDelayFrames);
        }
        const float halfPi = static_cast<float>(kPi / 2);
        const size_t n = l.size();
        size_t frame = 0;
        while (frame + 32 <= n) {
            if (std::isnan(detector_) || std::isinf(detector_)) detector_ = 1;
            const float desired = detector_;
            const float scaledDesired = std::asin(desired) / halfPi;
            float envelopeRate;
            const bool releasing = scaledDesired > gain_;
            float diffDb = lin2db(gain_ / scaledDesired);
            if (releasing) {
                maxAttackDiffDb_ = -1;
                if (std::isnan(diffDb) || std::isinf(diffDb)) diffDb = -1;
                float x = std::clamp(diffDb, -12.0f, 0.0f);
                x = 0.25f * (x + 12);
                const float x2 = x * x, x3 = x2 * x, x4 = x2 * x2;
                const float rf = kA + kB * x + kC * x2 + kD * x3 + kE * x4;
                envelopeRate = db2lin(5.0f / rf);
            } else {
                if (std::isnan(diffDb) || std::isinf(diffDb)) diffDb = 1;
                if (maxAttackDiffDb_ == -1 || maxAttackDiffDb_ < diffDb) maxAttackDiffDb_ = diffDb;
                const float eff = std::max(0.5f, maxAttackDiffDb_);
                const float x = 0.25f / eff;
                envelopeRate = 1 - std::pow(x, 1 / attackFrames);
            }
            float det = detector_, g = gain_;
            for (int f = 0; f < 32; ++f, ++frame) {
                const float sl = l[frame], sr = r[frame];
                delayL_[writeIdx_] = sl;
                delayR_[writeIdx_] = sr;
                const float in = std::max(std::fabs(sl), std::fabs(sr));
                const float shaped = saturate(in, k);
                const float att = in <= 0.0001f ? 1 : shaped / in;
                float attDb = -lin2db(att);
                attDb = std::max(2.0f, attDb);
                const float satRate = db2lin(attDb / satReleaseFrames) - 1;
                const float rate = att > det ? satRate : 1;
                det += (att - det) * rate;
                det = std::min(1.0f, det);
                if (std::isnan(det) || std::isinf(det)) det = 1;
                if (envelopeRate < 1) {
                    g += (scaledDesired - g) * envelopeRate;
                } else {
                    g *= envelopeRate;
                    g = std::min(1.0f, g);
                }
                const float post = std::sin(halfPi * g);
                const float total = masterGain * post;
                l[frame] = delayL_[readIdx_] * total;
                r[frame] = delayR_[readIdx_] * total;
                readIdx_ = (readIdx_ + 1) & 1023;
                writeIdx_ = (writeIdx_ + 1) & 1023;
            }
            detector_ = det;
            gain_ = g;
        }
        for (; frame < n; ++frame) l[frame] = r[frame] = 0;
    }

private:
    static float lin2db(float x) { return 20 * std::log10(x); }
    static float db2lin(float x) { return std::pow(10.0f, 0.05f * x); }
    float kneeCurve(float x, float k) const {
        if (x < linThreshold_) return x;
        return linThreshold_ + (1 - std::exp(-k * (x - linThreshold_))) / k;
    }
    float saturate(float x, float k) const {
        if (x < kneeThreshold_) return kneeCurve(x, k);
        const float xdb = lin2db(x);
        const float ydb = yKneeThresholdDb_ + slope_ * (xdb - kneeThresholdDb_);
        return db2lin(ydb);
    }
    float slopeAt(float x, float k) const {
        if (x < linThreshold_) return 1;
        const float x2 = x * 1.001f;
        const float xdb = lin2db(x), x2db = lin2db(x2);
        const float ydb = lin2db(kneeCurve(x, k)), y2db = lin2db(kneeCurve(x2, k));
        return (y2db - ydb) / (x2db - xdb);
    }
    float kAtSlope(float desired) const {
        const float x = db2lin(dbThreshold_ + dbKnee_);
        float minK = 0.1f, maxK = 10000, k = 5;
        for (int i = 0; i < 15; ++i) {
            const float s = slopeAt(x, k);
            if (s < desired) maxK = k;
            else minK = k;
            k = std::sqrt(minK * maxK);
        }
        return k;
    }
    float updateCurve(float dbThreshold, float dbKnee, float ratio) {
        if (dbThreshold != dbThreshold_ || dbKnee != dbKnee_ || ratio != ratio_) {
            dbThreshold_ = dbThreshold;
            linThreshold_ = db2lin(dbThreshold);
            dbKnee_ = dbKnee;
            ratio_ = ratio;
            slope_ = 1 / ratio;
            const float k = kAtSlope(1 / ratio);
            kneeThresholdDb_ = dbThreshold + dbKnee;
            kneeThreshold_ = db2lin(kneeThresholdDb_);
            yKneeThresholdDb_ = lin2db(kneeCurve(kneeThreshold_, k));
            k_ = k;
        }
        return k_;
    }

    float sr_;
    float dbThreshold_ = -1, dbKnee_ = -1, ratio_ = -1, linThreshold_ = 0, slope_ = 1, kneeThresholdDb_ = 0, kneeThreshold_ = 0, yKneeThresholdDb_ = 0, k_ = 0;
    float detector_ = 0, gain_ = 1, maxAttackDiffDb_ = -1;
    std::vector<float> delayL_ = std::vector<float>(1024, 0.0f), delayR_ = std::vector<float>(1024, 0.0f);
    int readIdx_ = 0, writeIdx_ = 256;
    unsigned lastPreDelay_ = 256;
};

void processComp(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    ChromeCompressor c(sr);
    c.process(b.l, b.r, static_cast<float>(std::clamp(num(p, "threshold", -20), -100.0, 0.0)), static_cast<float>(std::clamp(num(p, "knee", 6), 0.0, 40.0)),
              static_cast<float>(std::clamp(num(p, "ratio", 3), 1.0, 20.0)), static_cast<float>(std::clamp(num(p, "attack", 10) / 1e3, 0.0, 1.0)),
              static_cast<float>(std::clamp(num(p, "release", 120) / 1e3, 0.0, 1.0)));
    const float mk = static_cast<float>(dbToGain(num(p, "makeup", 4)));
    for (size_t i = 0; i < b.l.size(); ++i) {
        b.l[i] = sanitize(b.l[i] * mk);
        b.r[i] = sanitize(b.r[i] * mk);
    }
    markStereo(b);
}

void processLimiter(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const float pre = static_cast<float>(dbToGain(num(p, "gain", 3)));
    const double ceiling = num(p, "ceiling", -1);
    for (size_t i = 0; i < b.l.size(); ++i) {
        b.l[i] *= pre;
        b.r[i] *= pre;
    }
    ChromeCompressor c(sr);
    c.process(b.l, b.r, static_cast<float>(std::clamp(ceiling - 0.5, -100.0, 0.0)), 0.0f, 20.0f, 0.001f, static_cast<float>(std::clamp(num(p, "release", 80) / 1e3, 0.0, 1.0)));
    const float out = static_cast<float>(dbToGain(std::min(0.0, ceiling + 0.5)));
    for (size_t i = 0; i < b.l.size(); ++i) {
        b.l[i] = sanitize(b.l[i] * out);
        b.r[i] = sanitize(b.r[i] * out);
    }
    markStereo(b);
}

template <class Fn>
void perQuantum(ChannelBuffer& b, Fn fn) {
    const size_t n = b.l.size();
    for (size_t q0 = 0; q0 < n; q0 += kQuantum) {
        const size_t m = std::min(kQuantum, n - q0);
        fn(q0, m, b.stereo[q0 / kQuantum] != 0);
    }
}

float pf(const nlohmann::json& p, const char* k, double def) { return static_cast<float>(num(p, k, def)); }

void processGate(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const double thr = std::pow(10.0, pf(p, "threshold", -45) / 20.0), floorG = std::pow(10.0, -pf(p, "range", 60) / 20.0);
    const double aC = std::exp(-1 / (sr * std::max(0.1, static_cast<double>(pf(p, "attack", 2))) / 1000));
    const double rC = std::exp(-1 / (sr * std::max(1.0, static_cast<double>(pf(p, "release", 150))) / 1000));
    const double holdN = sr * pf(p, "hold", 50) / 1000;
    double env = 0, g = 0, holdLeft = 0;
    perQuantum(b, [&](size_t q0, size_t m, bool) {
        for (size_t i = q0; i < q0 + m; ++i) {
            const double x = std::max(std::fabs(b.l[i]), std::fabs(b.r[i]));
            env = std::max(x, env * 0.9995);
            double target;
            if (env > thr) {
                target = 1;
                holdLeft = holdN;
            } else if (holdLeft > 0) {
                target = 1;
                holdLeft--;
            } else target = floorG;
            g = target > g ? target + (g - target) * aC : target + (g - target) * rC;
            b.l[i] = static_cast<float>(b.l[i] * g);
            b.r[i] = static_cast<float>(b.r[i] * g);
        }
    });
    markStereo(b);
}

void processDeess(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const double f = std::min(sr * 0.45, static_cast<double>(pf(p, "freq", 6500))), w0 = 2 * kPi * f / sr, al = std::sin(w0) / (2 * 0.707), cs = std::cos(w0), a0 = 1 + al;
    const double h0 = (1 + cs) / 2 / a0, h1 = -(1 + cs) / a0, l0 = (1 - cs) / 2 / a0, l1 = (1 - cs) / a0, a1 = -2 * cs / a0, a2 = (1 - al) / a0;
    const double thr = std::pow(10.0, pf(p, "threshold", -30) / 20.0), maxRed = pf(p, "amount", 0.6);
    const double aC = std::exp(-1 / (sr * 0.0008)), rC = std::exp(-1 / (sr * 0.06));
    double z[2][4] = {}, q[2][4] = {};
    double env = 0, g = 1;
    perQuantum(b, [&](size_t q0, size_t m, bool st) {
        const int ch = st ? 2 : 1;
        for (size_t i = q0; i < q0 + m; ++i) {
            double lvl = 0, lo[2] = {0, 0};
            for (int c = 0; c < ch; ++c) {
                const double x = c ? b.r[i] : b.l[i];
                double* zz = z[c];
                double* qq = q[c];
                const double y = h0 * x + h1 * zz[0] + h0 * zz[1] - a1 * zz[2] - a2 * zz[3];
                zz[1] = zz[0]; zz[0] = x; zz[3] = zz[2]; zz[2] = y;
                const double v = l0 * x + l1 * qq[0] + l0 * qq[1] - a1 * qq[2] - a2 * qq[3];
                qq[1] = qq[0]; qq[0] = x; qq[3] = qq[2]; qq[2] = v;
                lo[c] = v;
                lvl = std::max(lvl, std::fabs(y));
            }
            env = lvl > env ? lvl + (env - lvl) * aC : lvl + (env - lvl) * rC;
            const double want = env > thr ? std::max(1 - maxRed, std::pow(thr / env, 0.85)) : 1;
            g = want < g ? want + (g - want) * 0.7 : want + (g - want) * 0.995;
            const double inL = b.l[i], inR = st ? b.r[i] : b.l[i];
            b.l[i] = static_cast<float>(inL * g + lo[0] * (1 - g));
            b.r[i] = static_cast<float>(inR * g + lo[st ? 1 : 0] * (1 - g));
        }
    });
    markStereo(b);
}

void processDynEq(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const double f = std::min(sr * 0.45, static_cast<double>(pf(p, "freq", 2800))), Q = std::max(0.2, static_cast<double>(pf(p, "q", 1.6)));
    const double thr = pf(p, "threshold", -32), range = pf(p, "range", -6);
    const double w0 = 2 * kPi * f / sr, cs = std::cos(w0), al = std::sin(w0) / (2 * Q);
    const double ba0 = 1 + al, bb0 = al / ba0, bb2 = -al / ba0, ba1 = -2 * cs / ba0, ba2 = (1 - al) / ba0;
    const double aE = std::exp(-1 / (sr * 0.003)), rE = std::exp(-1 / (sr * 0.08));
    double zb[4] = {}, s[2][4] = {}, env = 0, g = 0;
    perQuantum(b, [&](size_t q0, size_t m, bool st) {
        for (size_t i = q0; i < q0 + m; ++i) {
            const double mm = st ? (static_cast<double>(b.l[i]) + b.r[i]) / 2 : b.l[i];
            const double y = bb0 * mm + bb2 * zb[1] - ba1 * zb[2] - ba2 * zb[3];
            zb[1] = zb[0]; zb[0] = mm; zb[3] = zb[2]; zb[2] = y;
            const double a = std::fabs(y);
            env = a > env ? a + (env - a) * aE : a + (env - a) * rE;
        }
        const double db = 20 * std::log10(env + 1e-9);
        const double want = range < 0 ? std::max(range, -std::max(0.0, db - thr) * 0.8) : std::min(range, std::max(0.0, thr - db) * 0.8 * (db > -70 ? 1 : 0));
        g += (want - g) * (want < g ? 0.5 : 0.08);
        const double A = std::pow(10.0, g / 40), alA = al * A, alD = al / A, a0 = 1 + alD;
        const double c0 = (1 + alA) / a0, c1 = -2 * cs / a0, c2 = (1 - alA) / a0, d1 = -2 * cs / a0, d2 = (1 - alD) / a0;
        float inL[kQuantum], inR[kQuantum];
        for (size_t i = 0; i < m; ++i) {
            inL[i] = b.l[q0 + i];
            inR[i] = st ? b.r[q0 + i] : b.l[q0 + i];
        }
        for (int c = 0; c < 2; ++c) {
            std::vector<float>& io = c ? b.r : b.l;
            const float* src = c ? inR : inL;
            double* t = s[c];
            for (size_t i = q0; i < q0 + m; ++i) {
                const double v = src[i - q0];
                const double y = c0 * v + c1 * t[0] + c2 * t[1] - d1 * t[2] - d2 * t[3];
                t[1] = t[0]; t[0] = v; t[3] = t[2]; t[2] = y;
                io[i] = static_cast<float>(y);
            }
        }
    });
    markStereo(b);
}

void processTransient(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const double at = pf(p, "attack", 0.5), su = pf(p, "sustain", 0), og = std::pow(10.0, pf(p, "out", 0) / 20.0);
    const double fA = std::exp(-1 / (sr * 0.0008)), fR = std::exp(-1 / (sr * 0.03));
    const double sA = std::exp(-1 / (sr * 0.02)), sR = std::exp(-1 / (sr * 0.25));
    double f = 0, s = 0, g = 1;
    perQuantum(b, [&](size_t q0, size_t m, bool) {
        for (size_t i = q0; i < q0 + m; ++i) {
            const double x = std::max(std::fabs(b.l[i]), std::fabs(b.r[i]));
            f = x > f ? x + (f - x) * fA : x + (f - x) * fR;
            s = x > s ? x + (s - x) * sA : x + (s - x) * sR;
            const double tr = std::max(0.0, std::min(3.0, (f - s) / (s + 1e-4)));
            const double sus = std::max(0.0, std::min(3.0, (s - f) / (f + 1e-4)));
            double want = (1 + at * tr * 0.6) * (1 + su * sus * 0.8);
            want = std::max(0.1, std::min(4.0, want));
            g += (want - g) * 0.05;
            b.l[i] = static_cast<float>(b.l[i] * g * og);
            b.r[i] = static_cast<float>(b.r[i] * g * og);
        }
    });
    markStereo(b);
}

void processDuck(const nlohmann::json& p, ChannelBuffer& b, const FxEnv& env) {
    const double sr = env.sampleRate;
    const std::vector<float>* sc = nullptr;
    const std::string src = str(p, "source", "");
    if (env.sidechains && !src.empty()) {
        auto it = env.sidechains->find(src);
        if (it != env.sidechains->end()) sc = &it->second;
    }
    const double aE = std::exp(-1 / (sr * 0.002)), rE = std::exp(-1 / (sr * 0.05));
    const double aR = std::exp(-1 / (sr * std::max(0.0005, static_cast<double>(pf(p, "attack", 4)) / 1000)));
    const double rR = std::exp(-1 / (sr * std::max(0.01, static_cast<double>(pf(p, "release", 160)) / 1000)));
    const double lpA = std::exp(-2 * kPi * 160 / sr), depth = pf(p, "depth", 6), thr = pf(p, "threshold", -28);
    const bool low = flag(p, "low", true);
    double e = 0, red = 0, lp = 0;
    for (size_t i = 0; i < b.l.size(); ++i) {
        double s = sc && i < sc->size() ? (*sc)[i] : 0.0;
        if (low) {
            lp = s + (lp - s) * lpA;
            s = lp;
        }
        const double a = std::fabs(s);
        e = a > e ? a + (e - a) * aE : a + (e - a) * rE;
        const double db = 20 * std::log10(e + 1e-9);
        const double want = depth * std::max(0.0, std::min(1.0, (db - thr) / 6));
        red = want > red ? want + (red - want) * aR : want + (red - want) * rR;
        const double gg = std::pow(10.0, -red / 20);
        b.l[i] = static_cast<float>(b.l[i] * gg);
        b.r[i] = static_cast<float>(b.r[i] * gg);
    }
    markStereo(b);
}

void processMbcomp(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const double f1 = num(p, "f1", 200), f2 = std::max(f1 * 1.5, num(p, "f2", 3000));
    const double q = std::sqrt(0.5);
    const size_t n = b.l.size();
    std::vector<float> outL(n, 0.0f), outR(n, 0.0f);
    const double thr[3] = {num(p, "tl", -24), num(p, "tm", -22), num(p, "th", -24)};
    const double gains[3] = {num(p, "gl", 0), num(p, "gm", 0), num(p, "gh", 0)};
    for (int band = 0; band < 3; ++band) {
        std::vector<std::pair<FilterType, double>> chain;
        if (band == 0) chain = {{FilterType::Lowpass, f1}, {FilterType::Lowpass, f1}};
        else if (band == 1) chain = {{FilterType::Highpass, f1}, {FilterType::Highpass, f1}, {FilterType::Lowpass, f2}, {FilterType::Lowpass, f2}};
        else chain = {{FilterType::Highpass, f2}, {FilterType::Highpass, f2}};
        std::vector<float> l = b.l, r = b.r;
        for (auto [t, f] : chain) {
            Biquad bl, br;
            bl.set(t, f, q, 0, sr);
            br = bl;
            for (size_t i = 0; i < n; ++i) {
                l[i] = bl.process(l[i]);
                r[i] = br.process(r[i]);
            }
        }
        ChromeCompressor c(sr);
        c.process(l, r, static_cast<float>(std::clamp(thr[band], -100.0, 0.0)), 6.0f, static_cast<float>(std::clamp(num(p, "ratio", 2.5), 1.0, 20.0)),
                  static_cast<float>(std::clamp(num(p, "attack", 15) / 1e3, 0.0, 1.0)), static_cast<float>(std::clamp(num(p, "release", 150) / 1e3, 0.0, 1.0)));
        const float gg = static_cast<float>(dbToGain(gains[band]));
        for (size_t i = 0; i < n; ++i) {
            outL[i] += l[i] * gg;
            outR[i] += r[i] * gg;
        }
    }
    for (size_t i = 0; i < n; ++i) {
        b.l[i] = sanitize(outL[i]);
        b.r[i] = sanitize(outR[i]);
    }
    markStereo(b);
}

void processStereo(const nlohmann::json& p, ChannelBuffer& b) {
    const double side = 0.5 * num(p, "width", 1);
    const StereoGains pg = stereoPanner(num(p, "pan", 0), false);
    const float out = static_cast<float>(dbToGain(num(p, "gain", 0)));
    for (size_t i = 0; i < b.l.size(); ++i) {
        const double l = b.l[i], r = b.stereo[i / kQuantum] ? b.r[i] : b.l[i];
        const double mid = 0.5 * (l + r), sd = side * (l - r);
        const float a = static_cast<float>(mid + sd), c = static_cast<float>(mid - sd);
        b.l[i] = sanitize((a * pg.ll + c * pg.lr) * out);
        b.r[i] = sanitize((a * pg.rl + c * pg.rr) * out);
    }
    markStereo(b);
}

float monoAt(const ChannelBuffer& b, size_t i) { return b.stereo[i / kQuantum] ? 0.5f * (b.l[i] + b.r[i]) : b.l[i]; }

void processChorus(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const double delay = num(p, "delay", 12), rate = num(p, "rate", 0.8), depth = num(p, "depth", 3) / 1e3;
    FracDelay d0(static_cast<size_t>(0.1 * sr) + 8), d1(static_cast<size_t>(0.1 * sr) + 8);
    std::vector<float> wl(b.l.size()), wr(b.r.size());
    for (size_t i = 0; i < b.l.size(); ++i) {
        const double t = static_cast<double>(i) / sr;
        const float m = monoAt(b, i);
        const double t0 = std::clamp(delay / 1e3 + depth * std::sin(2 * kPi * rate * t), 0.0, 0.1);
        const double t1 = std::clamp((delay + 3) / 1e3 + depth * std::sin(2 * kPi * rate * 1.13 * t), 0.0, 0.1);
        wl[i] = d0.process(m, t0 * sr);
        wr[i] = d1.process(m, t1 * sr);
    }
    mixWetDry(b, wl, wr, num(p, "mix", 0.4));
    markStereo(b);
}

void processDoubler(const nlohmann::json& p, ChannelBuffer& b, double sr) {
    const double time = num(p, "time", 18), det = num(p, "detune", 12) / 1e3 * 0.4;
    FracDelay d0(static_cast<size_t>(0.1 * sr) + 8), d1(static_cast<size_t>(0.1 * sr) + 8);
    std::vector<float> wl(b.l.size()), wr(b.r.size());
    for (size_t i = 0; i < b.l.size(); ++i) {
        const double t = static_cast<double>(i) / sr;
        const float m = monoAt(b, i);
        const double t0 = std::clamp(time / 1e3 + det * std::sin(2 * kPi * 0.31 * t), 0.0, 0.1);
        const double t1 = std::clamp(time * 1.37 / 1e3 + det * std::sin(2 * kPi * 0.27 * t), 0.0, 0.1);
        wl[i] = d0.process(m, t0 * sr);
        wr[i] = d1.process(m, t1 * sr);
    }
    mixWetDry(b, wl, wr, num(p, "mix", 0.35));
    markStereo(b);
}

void processTremolo(const nlohmann::json& p, ChannelBuffer& b, const FxEnv& env) {
    const double sr = env.sampleRate;
    const double rate = flag(p, "sync", true) ? 1.0 / syncTime(str(p, "div", "1/8"), env.bpm) : num(p, "rate", 5);
    const bool isPan = str(p, "mode", "amp") == "pan";
    const double depth = num(p, "depth", 0.5);
    const double base = isPan ? 1 : 1 - depth / 2, dep = isPan ? 0 : depth / 2, dPan = isPan ? depth : 0;
    Oscillator lfo(waveFromName(str(p, "shape", "sine")), 0);
    for (size_t i = 0; i < b.l.size(); ++i) {
        const double o = lfo.next(rate, sr);
        const float g = static_cast<float>(base + dep * o);
        const float l = b.l[i] * g, r = b.r[i] * g;
        const StereoGains pg = stereoPanner(dPan * o, b.stereo[i / kQuantum] == 0);
        if (b.stereo[i / kQuantum]) {
            b.l[i] = l * pg.ll + r * pg.lr;
            b.r[i] = l * pg.rl + r * pg.rr;
        } else {
            b.l[i] = l * pg.ll;
            b.r[i] = l * pg.rr;
        }
    }
    markStereo(b);
}

void processLofi(const nlohmann::json& p, ChannelBuffer& b, const FxEnv& env) {
    const double sr = env.sampleRate;
    const double wow = num(p, "wow", 0.3) * 3e-3;
    FracDelay wl(static_cast<size_t>(0.05 * sr) + 8), wr(static_cast<size_t>(0.05 * sr) + 8);
    const float step = static_cast<float>(std::pow(0.5, std::max(1.0, static_cast<double>(static_cast<float>(num(p, "bits", 10)))) - 1));
    const long down = std::max(1L, std::lround(static_cast<float>(num(p, "down", 2))));
    Biquad hl, hr, tl, tr;
    hl.set(FilterType::Highpass, 120, 1, 0, sr);
    hr = hl;
    tl.set(FilterType::Lowpass, num(p, "tone", 7000), 1, 0, sr);
    tr = tl;
    const size_t crackleLen = static_cast<size_t>(std::floor(sr * 3));
    std::vector<float> cl(crackleLen), cr(crackleLen);
    Rng rng(env.seed ^ 0x4C4F4649ull);
    for (auto* ch : {&cl, &cr})
        for (auto& v : *ch) v = static_cast<float>(rng.uniform() < 6e-4 ? rng.bipolar() * 0.9 : rng.bipolar() * 0.02);
    const float ng = static_cast<float>(num(p, "noise", 0.3) * 0.25);
    std::vector<float> ol(b.l.size()), orr(b.r.size());
    float hold[2] = {0, 0};
    long cnt = 0;
    for (size_t i = 0; i < b.l.size(); ++i) {
        const double t = static_cast<double>(i) / sr;
        const double dly = std::clamp(0.01 + wow * std::sin(2 * kPi * 0.6 * t), 0.0, 0.05) * sr;
        const bool st = b.stereo[i / kQuantum] != 0;
        const float xl = wl.process(b.l[i], dly), xr = wr.process(st ? b.r[i] : b.l[i], dly);
        if (cnt++ % down == 0) {
            hold[0] = static_cast<float>(std::floor(xl / step + 0.5) * step);
            hold[1] = static_cast<float>(std::floor((st ? xr : xl) / step + 0.5) * step);
        }
        ol[i] = tl.process(hl.process(hold[0])) + cl[i % crackleLen] * ng;
        orr[i] = tr.process(hr.process(hold[st ? 1 : 0])) + cr[i % crackleLen] * ng;
    }
    mixWetDry(b, ol, orr, num(p, "mix", 0.7));
    markStereo(b);
}

}

std::vector<std::vector<float>> makeReverbIR(double sr, double decay, double damping, double width, int model, uint64_t seedIn) {
    if (model == 1) {
        const size_t len = static_cast<size_t>(std::min(12.0, std::max(0.15, decay * 1.4)) * sr);
        const int64_t s0 = static_cast<int64_t>(std::floor(decay * 1000 + 0.5)) * 7919 + static_cast<int64_t>(std::floor(damping * 1000 + 0.5)) * 104729;
        uint32_t seed = static_cast<uint32_t>(static_cast<uint64_t>(s0) & 0xFFFFFFFFu);
        if (!seed) seed = 1;
        auto rnd = [&]() { return mulberry(seed) / 4294967296.0; };
        std::vector<std::vector<float>> tail(2, std::vector<float>(len));
        const double build = std::min(0.08, 0.02 + decay * 0.012);
        for (int c = 0; c < 2; ++c) {
            double lp = 0, lp2 = 0;
            const double dens = 2400;
            for (size_t i = 0; i < len; ++i) {
                const double t = static_cast<double>(i) / sr;
                const double e = std::pow(10.0, -3 * t / decay) * std::min(1.0, t / build);
                const double pulse = rnd() < dens / sr ? (rnd() < 0.5 ? -1 : 1) * 3.2 : 0;
                const double w = (rnd() * 2 - 1) * 0.55 + pulse;
                const double coef = std::min(0.985, 0.08 + damping * 0.9 * std::pow(t / decay, 0.7));
                lp = lp * coef + w * (1 - coef);
                lp2 = lp2 * 0.25 + lp * 0.75;
                tail[c][i] = static_cast<float>(lp2 * e);
            }
        }
        static const double er[12][2] = {{0.0043, 0.9}, {0.0071, -0.75}, {0.0109, 0.68}, {0.0137, -0.6}, {0.0173, 0.52}, {0.0211, -0.47},
                                         {0.0262, 0.4}, {0.0311, -0.35}, {0.0377, 0.3}, {0.0449, -0.25}, {0.0523, 0.21}, {0.0617, -0.17}};
        const double erScale = std::max(0.35, std::min(1.2, 1.4 - decay * 0.15));
        for (int c = 0; c < 2; ++c)
            for (const auto& e : er) {
                const size_t pos = static_cast<size_t>(std::floor(e[0] * sr * (decay < 1.2 ? 0.7 : 1) * (1 + (c ? 0.13 : -0.07) * width)));
                if (pos < len) tail[c][pos] = static_cast<float>(tail[c][pos] + e[1] * erScale * 0.6 * (c && width > 0.5 ? -1 : 1) * (0.85 + 0.3 * rnd()));
            }
        const double w = std::clamp(width, 0.0, 1.0);
        std::vector<std::vector<float>> ch(2, std::vector<float>(len));
        double energy = 0;
        for (size_t i = 0; i < len; ++i) {
            const double m = (static_cast<double>(tail[0][i]) + tail[1][i]) * 0.5, sd = (static_cast<double>(tail[0][i]) - tail[1][i]) * 0.5 * w;
            ch[0][i] = static_cast<float>(m + sd);
            ch[1][i] = static_cast<float>(m - sd);
            energy += static_cast<double>(ch[0][i]) * ch[0][i] + static_cast<double>(ch[1][i]) * ch[1][i];
        }
        const double target = 0.055 * decay * sr;
        const double k = energy > 0 ? std::sqrt(target / energy) : 1;
        for (auto& c : ch)
            for (auto& v : c) v = static_cast<float>(v * k);
        return ch;
    }
    const size_t len = static_cast<size_t>(std::max(0.1, decay) * sr);
    Rng rng(seedIn ^ 0x5245564552ull);
    std::vector<std::vector<float>> ch(2, std::vector<float>(len));
    for (int c = 0; c < 2; ++c) {
        double lp = 0;
        for (size_t i = 0; i < len; ++i) {
            const double t = static_cast<double>(i) / sr;
            const double e = std::pow(1 - static_cast<double>(i) / len, 2) * std::exp(-3 * t / decay);
            const double coef = std::min(0.97, damping * (t / decay) * 0.95 + 0.02);
            lp = lp * coef + rng.bipolar() * (1 - coef);
            ch[c][i] = static_cast<float>(lp * e * (c == 0 ? 1 : width * 0.98 + 0.02));
        }
        for (int k = 0; k < 8; ++k) {
            const size_t pos = static_cast<size_t>(std::floor((7e-3 + rng.uniform() * 0.045) * sr));
            if (pos < len) ch[c][pos] = static_cast<float>(ch[c][pos] + (rng.uniform() - 0.5) * 0.8);
        }
    }
    return ch;
}

double convolverScale(const std::vector<std::vector<float>>& ir, double sr) {
    double power = 0;
    size_t len = 0;
    for (const auto& c : ir) {
        for (float v : c) power += static_cast<double>(v) * v;
        len = c.size();
    }
    power = std::sqrt(power / (static_cast<double>(ir.size()) * std::max<size_t>(1, len)));
    if (!std::isfinite(power) || power < 0.000125) power = 0.000125;
    double scale = 1.0 / power;
    scale *= std::pow(10.0, -58 * 0.05);
    scale *= 44100.0 / sr;
    if (ir.size() == 4) scale *= 0.5;
    return scale;
}

void convolveStereo(const std::vector<float>& inL, const std::vector<float>& inR, const std::vector<std::vector<float>>& ir, double sampleRate, std::vector<float>& outL, std::vector<float>& outR) {
    const double scale = convolverScale(ir, sampleRate);
    std::vector<float> h0 = ir[0], h1 = ir.size() > 1 ? ir[1] : ir[0];
    for (auto& v : h0) v = static_cast<float>(v * scale);
    for (auto& v : h1) v = static_cast<float>(v * scale);
    convolve2(inL, inR, h0, h1, outL, outR);
}

class InkTune {
public:
    InkTune(double sr, const std::string& mode, int tonic, const std::array<int, 12>& mask, double speed, double amount, double human, double shift, double mix,
            const std::array<int, 3>& voices, double vlev, double spread, double gate)
        : sr_(sr), mode_(mode), tonic_(tonic), mask_(mask), speed_(speed), amount_(amount), human_(human), shift_(shift), mix_(mix), voices_(voices), vlev_(vlev), spread_(spread), gate_(gate) {
        D_ = std::max(1, static_cast<int>(std::lround(sr / 16000)));
        dsr_ = sr / D_;
        dbuf_.assign(1024, 0.0f);
        x_.assign(768, 0.0f);
        yd_.assign(300, 0.0f);
        buf_.assign(N_, 0.0f);
        W_ = std::round(0.024 * sr);
        Wt_ = W_;
    }

    void run(const float* inL, const float* inR, int inCh, size_t n, float* outL, float* outR) {
        for (size_t i = 0; i < n; ++i) {
            double x = inCh == 2 ? (static_cast<double>(inL[i]) + inR[i]) / 2 : inL[i];
            buf_[static_cast<size_t>(w_ & (N_ - 1))] = static_cast<float>(x);
            ++w_;
            dacc_ += x;
            if (++dn_ >= D_) {
                dbuf_[static_cast<size_t>(dpos_)] = static_cast<float>(dacc_ / D_);
                dpos_ = (dpos_ + 1) & 1023;
                dacc_ = 0;
                dn_ = 0;
                if (++since_ >= 256) {
                    since_ = 0;
                    detect();
                    control(256 / dsr_);
                }
            }
            W_ += (Wt_ - W_) * 0.0004;
            venv_ += ((voiced_ ? 1 : 0) - venv_) * 0.002;
            double L = 0, R = 0;
            if (mode_ == "tune") {
                const double y = shift(main_, W_);
                L = R = y * mix_ + x * (1 - mix_);
            } else {
                const double dry = read(48 + W_ * 0.5);
                L = R = dry;
                for (int k = 0; k < 3; ++k) {
                    Shifter& v = vs_[k];
                    if (!v.g) continue;
                    const double y = shift(v, W_) * vlev_ * venv_;
                    const double pan = (k % 2 ? 1 : -1) * spread_ * (k == 2 ? 0.5 : 1);
                    L += y * (1 - pan) * 0.5 * 1.4;
                    R += y * (1 + pan) * 0.5 * 1.4;
                }
            }
            outL[i] = static_cast<float>(L);
            outR[i] = static_cast<float>(R);
        }
    }

private:
    struct Shifter {
        double p = 0, r = 1;
        int g = 0;
    };

    bool allowed(long n) const {
        const long pc = ((n - tonic_) % 12 + 12) % 12;
        return mask_[static_cast<size_t>(pc)] != 0;
    }
    double snap(double m) const {
        const long r = std::lround(m);
        long best = r;
        double bd = 99;
        for (long k = -7; k <= 7; ++k) {
            const long nn = r + k;
            if (allowed(nn) && std::fabs(static_cast<double>(nn) - m) < bd) {
                bd = std::fabs(static_cast<double>(nn) - m);
                best = nn;
            }
        }
        return static_cast<double>(best);
    }
    double degree(double n, int k) const {
        long x = static_cast<long>(n);
        const int s = k > 0 ? 1 : -1;
        int left = std::abs(k), guard = 0;
        while (left > 0 && guard++ < 48) {
            x += s;
            if (allowed(x)) --left;
        }
        return static_cast<double>(x);
    }
    void detect() {
        constexpr int L = 768, W = 512;
        double e = 0;
        for (int i = 0; i < L; ++i) {
            const float v = dbuf_[static_cast<size_t>((dpos_ - L + i + 1 + 1024) & 1023)];
            x_[static_cast<size_t>(i)] = v;
            e += static_cast<double>(v) * v;
        }
        const double rms = std::sqrt(e / L);
        const int tmin = std::max(2, static_cast<int>(std::floor(dsr_ / 1100))), tmax = std::min(256, static_cast<int>(std::floor(dsr_ / 65)));
        double run = 0;
        yd_[0] = 1;
        for (int t = 1; t <= tmax; ++t) {
            double sum = 0;
            for (int j = 0; j < W; ++j) {
                const double v = static_cast<double>(x_[static_cast<size_t>(j)]) - x_[static_cast<size_t>(j + t)];
                sum += v * v;
            }
            run += sum;
            yd_[static_cast<size_t>(t)] = static_cast<float>(run > 0 ? sum * t / run : 1);
        }
        int best = -1;
        for (int t = tmin; t < tmax; ++t) {
            if (yd_[static_cast<size_t>(t)] < 0.15) {
                while (t + 1 < tmax && yd_[static_cast<size_t>(t + 1)] < yd_[static_cast<size_t>(t)]) ++t;
                best = t;
                break;
            }
        }
        if (best < 0) {
            double m = 9;
            for (int t = tmin; t < tmax; ++t)
                if (yd_[static_cast<size_t>(t)] < m) {
                    m = yd_[static_cast<size_t>(t)];
                    best = t;
                }
            if (m > 0.3) best = -1;
        }
        if (best > 0 && rms > std::pow(10.0, gate_ / 20)) {
            const double a = yd_[static_cast<size_t>(best - 1)], b = yd_[static_cast<size_t>(best)], c = yd_[static_cast<size_t>(best + 1)], den = a - 2 * b + c;
            const double off = den != 0 ? std::max(-1.0, std::min(1.0, (a - c) / (2 * den))) : 0;
            f0_ = dsr_ / (best + off);
            voiced_ = 1;
        } else {
            voiced_ = 0;
        }
    }
    void control(double dt) {
        double want = 0;
        if (voiced_) {
            const double m = 69 + 12 * std::log2(f0_ / 440);
            midi_ = m;
            const double tg = snap(m);
            target_ = tg;
            double dev = tg - m;
            if (std::fabs(dev) * 100 < human_) dev = 0;
            want = dev * amount_;
            const double per = sr_ / f0_, half = per * std::max(1.0, static_cast<double>(std::lround(0.011 * sr_ / per)));
            Wt_ = std::max(0.008 * sr_, std::min(0.05 * sr_, 2 * half));
        }
        const double a = speed_ <= 0 ? 1 : 1 - std::exp(-dt * 1000 / speed_);
        if (voiced_) corr_ += (want - corr_) * a;
        else corr_ *= 0.9;
        main_.r = std::pow(2.0, (corr_ + shift_) / 12);
        for (int i = 0; i < 3; ++i) {
            const int k = voices_[static_cast<size_t>(i)];
            Shifter& v = vs_[i];
            if (!k) {
                v.g = 0;
                continue;
            }
            if (voiced_) {
                v.r = std::pow(2.0, (degree(target_, k) - midi_ + shift_) / 12);
                v.g = 1;
            }
        }
    }
    double read(double dl) const {
        const double pos = static_cast<double>(w_) - dl;
        const int64_t i = static_cast<int64_t>(std::floor(pos));
        const double f = pos - static_cast<double>(i);
        const double a = buf_[static_cast<size_t>(i & (N_ - 1))], b = buf_[static_cast<size_t>((i + 1) & (N_ - 1))];
        return a + (b - a) * f;
    }
    double shift(Shifter& s, double W) {
        s.p += (1 - s.r) / W;
        s.p -= std::floor(s.p);
        const double p2 = s.p + 0.5 - std::floor(s.p + 0.5);
        const double g1 = 0.5 - 0.5 * std::cos(6.283185307 * s.p);
        return read(48 + s.p * W) * g1 + read(48 + p2 * W) * (1 - g1);
    }

    double sr_;
    std::string mode_;
    int tonic_;
    std::array<int, 12> mask_;
    double speed_, amount_, human_, shift_, mix_;
    std::array<int, 3> voices_;
    double vlev_, spread_, gate_;
    int D_ = 3;
    double dsr_ = 16000;
    std::vector<float> dbuf_, x_, yd_, buf_;
    static constexpr int64_t N_ = 16384;
    int64_t w_ = 0;
    int dpos_ = 0, dn_ = 0, since_ = 0;
    double dacc_ = 0;
    double f0_ = 0, midi_ = 0, corr_ = 0, target_ = 0, venv_ = 0;
    int voiced_ = 0;
    double W_ = 0, Wt_ = 0;
    Shifter main_;
    Shifter vs_[3];
};

void processTune(const nlohmann::json& p, ChannelBuffer& b, const FxEnv& env, const std::string& mode) {
    static const std::map<std::string, std::array<int, 12>> kScales = {
        {"major", {1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1}}, {"minor", {1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0}}, {"harmonic", {1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 0, 1}},
        {"pmaj", {1, 0, 1, 0, 1, 0, 0, 1, 0, 1, 0, 0}}, {"pmin", {1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0}}, {"blues", {1, 0, 0, 1, 0, 1, 1, 1, 0, 0, 1, 0}},
        {"chromatic", {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1}}};
    auto text = [&](const char* k, const std::string& def) {
        if (!p.contains(k)) return def;
        if (p[k].is_string()) return p[k].get<std::string>();
        if (p[k].is_number()) {
            const double v = p[k].get<double>();
            return std::to_string(static_cast<long>(v));
        }
        return def;
    };
    const std::string key = text("key", "auto"), scale = text("scale", "auto");
    const int tonic = key == "auto" ? env.tonic : static_cast<int>(std::strtol(key.c_str(), nullptr, 10));
    const std::string sc = scale == "auto" ? (env.minor ? "minor" : "major") : scale;
    const auto it = kScales.find(sc);
    const std::array<int, 12> mask = it != kScales.end() ? it->second : kScales.at("major");
    auto numv = [&](const char* k, double def) {
        if (!p.contains(k)) return def;
        if (p[k].is_number()) return p[k].get<double>();
        if (p[k].is_string()) return std::strtod(p[k].get<std::string>().c_str(), nullptr);
        return def;
    };
    const double gate = p.contains("gate") && !p["gate"].is_null() ? numv("gate", -55) : -55;
    std::unique_ptr<InkTune> t;
    if (mode == "tune")
        t = std::make_unique<InkTune>(env.sampleRate, "tune", tonic, mask, numv("speed", 0), numv("amount", 0), numv("human", 0), numv("shift", 0), p.contains("mix") && !p["mix"].is_null() ? numv("mix", 1) : 1,
                                      std::array<int, 3>{0, 0, 0}, 0.7, 0.6, gate);
    else
        t = std::make_unique<InkTune>(env.sampleRate, "harm", tonic, mask, 0, 1, 0, 0, 1,
                                      std::array<int, 3>{static_cast<int>(numv("v1", 0)), static_cast<int>(numv("v2", 0)), static_cast<int>(numv("v3", 0))}, numv("level", 0), numv("spread", 0), gate);
    std::vector<float> oL(kQuantum), oR(kQuantum);
    perQuantum(b, [&](size_t q0, size_t m, bool st) {
        t->run(&b.l[q0], &b.r[q0], st ? 2 : 1, m, oL.data(), oR.data());
        std::copy(oL.begin(), oL.begin() + static_cast<long>(m), b.l.begin() + static_cast<long>(q0));
        std::copy(oR.begin(), oR.begin() + static_cast<long>(m), b.r.begin() + static_cast<long>(q0));
    });
    markStereo(b);
}

bool fxSupported(const std::string& type) {
    static const char* const kTypes[] = {"eq", "filter", "drive", "delay", "reverb", "comp", "limiter", "gate", "deess", "dyneq", "transient", "duck", "mbcomp", "stereo", "chorus", "pitchfx", "tremolo", "lofi", "tune", "harm"};
    for (const char* t : kTypes)
        if (type == t) return true;
    return false;
}

bool applyFx(const FxSpec& fx, ChannelBuffer b, const FxEnv& env) {
    if (!fx.on) return true;
    const auto& p = fx.params;
    if (fx.type == "eq") processEq(p, b, env.sampleRate);
    else if (fx.type == "filter") processFilter(p, b, env);
    else if (fx.type == "drive") processDrive(p, b, env.sampleRate);
    else if (fx.type == "delay") processDelay(p, b, env);
    else if (fx.type == "reverb") processReverb(p, b, env);
    else if (fx.type == "comp") processComp(p, b, env.sampleRate);
    else if (fx.type == "limiter") processLimiter(p, b, env.sampleRate);
    else if (fx.type == "gate") processGate(p, b, env.sampleRate);
    else if (fx.type == "deess") processDeess(p, b, env.sampleRate);
    else if (fx.type == "dyneq") processDynEq(p, b, env.sampleRate);
    else if (fx.type == "transient") processTransient(p, b, env.sampleRate);
    else if (fx.type == "duck") processDuck(p, b, env);
    else if (fx.type == "mbcomp") processMbcomp(p, b, env.sampleRate);
    else if (fx.type == "stereo") processStereo(p, b);
    else if (fx.type == "chorus") processChorus(p, b, env.sampleRate);
    else if (fx.type == "pitchfx") processDoubler(p, b, env.sampleRate);
    else if (fx.type == "tremolo") processTremolo(p, b, env);
    else if (fx.type == "lofi") processLofi(p, b, env);
    else if (fx.type == "tune" || fx.type == "harm") processTune(p, b, env, fx.type);
    else return false;
    return true;
}

void applyChain(const std::vector<FxSpec>& chain, ChannelBuffer b, const FxEnv& env, std::vector<std::string>& bypassed) {
    for (const auto& fx : chain) {
        if (!fx.on) continue;
        if (!applyFx(fx, b, env)) bypassed.push_back(fx.type);
    }
}

}
