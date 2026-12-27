#include "inkbeat/fx.hpp"

#if defined(__SSE2__) || defined(_M_X64)
#include <emmintrin.h>
#endif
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


void markStereoB(FxBlock& b) {
    const size_t q = (b.n + kQuantum - 1) / kQuantum;
    std::fill(b.stereo, b.stereo + q, static_cast<uint8_t>(1));
}

void mixWetDryB(FxBlock& b, const float* wl, const float* wr, double mix) {
    const float d = static_cast<float>(std::cos(mix * kPi / 2)), w = static_cast<float>(std::sin(mix * kPi / 2));
    for (size_t i = 0; i < b.n; ++i) {
        b.l[i] = sanitize(b.l[i] * d + wl[i] * w);
        b.r[i] = sanitize(b.r[i] * d + wr[i] * w);
    }
}

template <class Fn>
void perQuantumB(FxBlock& b, Fn fn) {
    for (size_t q0 = 0; q0 < b.n; q0 += kQuantum) {
        const size_t m = std::min(kQuantum, b.n - q0);
        fn(q0, m, b.stereo[q0 / kQuantum] != 0);
    }
}

class PartConv {
public:
    PartConv(const std::vector<float>& h0, const std::vector<float>& h1) : plan_(2 * kFxSegment) {
        const size_t P = kFxSegment, N = 2 * P, m = std::max(h0.size(), h1.size());
        K_ = (m + P - 1) / P;
        H0_.assign(K_, std::vector<std::complex<double>>(N));
        H1_.assign(K_, std::vector<std::complex<double>>(N));
        std::vector<std::complex<double>> H(N);
        for (size_t j = 0; j < K_; ++j) {
            std::fill(H.begin(), H.end(), std::complex<double>(0));
            for (size_t k = 0; k < P; ++k) {
                const size_t idx = j * P + k;
                if (idx < h0.size()) H[k].real(h0[idx]);
                if (idx < h1.size()) H[k].imag(h1[idx]);
            }
            plan_.run(H, false);
            for (size_t k = 0; k < N; ++k) {
                const auto a = H[k], b = std::conj(H[(N - k) % N]);
                H0_[j][k] = (a + b) * 0.5;
                H1_[j][k] = (a - b) * std::complex<double>(0, -0.5);
            }
        }
        XL_.assign(K_, std::vector<std::complex<double>>(N));
        XR_.assign(K_, std::vector<std::complex<double>>(N));
        live_.assign(K_, 0);
        tailL_.assign(P, 0.0f);
        tailR_.assign(P, 0.0f);
        Z_.resize(N);
        W_.resize(N);
        yl_.assign(2 * (P + 1), 0.0);
        yr_.assign(2 * (P + 1), 0.0);
    }

    void process(const float* xl, const float* xr, size_t n, float* yl, float* yr) {
        for (size_t s = 0; s < n; s += kFxSegment) {
            const size_t len = std::min(kFxSegment, n - s);
            chunk(xl + s, xr + s, len, yl + s, yr + s);
        }
    }

private:
    static void mulAdd(const std::vector<std::complex<double>>& x, const std::vector<std::complex<double>>& h, std::vector<double>& y, size_t n) {
        const double* a = reinterpret_cast<const double*>(x.data());
        const double* b = reinterpret_cast<const double*>(h.data());
        double* o = y.data();
        for (size_t i = 0; i < 2 * n; i += 2) {
            const double re = a[i] * b[i] - a[i + 1] * b[i + 1], im = a[i] * b[i + 1] + a[i + 1] * b[i];
            o[i] += re;
            o[i + 1] += im;
        }
    }

    void chunk(const float* xl, const float* xr, size_t len, float* yl, float* yr) {
        const size_t P = kFxSegment, N = 2 * P;
        if (!K_) {
            std::fill(yl, yl + len, 0.0f);
            std::fill(yr, yr + len, 0.0f);
            ++c_;
            return;
        }
        const size_t slot = c_ % K_;
        bool any = false;
        for (size_t i = 0; i < len && !any; ++i) any = xl[i] != 0.0f || xr[i] != 0.0f;
        live_[slot] = any ? 1 : 0;
        if (any) {
            std::fill(Z_.begin(), Z_.end(), std::complex<double>(0));
            for (size_t i = 0; i < len; ++i) Z_[i] = {xl[i], xr[i]};
            plan_.run(Z_, false);
            for (size_t k = 0; k < N; ++k) {
                const auto a = Z_[k], b = std::conj(Z_[(N - k) % N]);
                XL_[slot][k] = (a + b) * 0.5;
                XR_[slot][k] = (a - b) * std::complex<double>(0, -0.5);
            }
        }
        bool sum = false;
        const size_t reach = std::min<size_t>(K_, c_ + 1);
        for (size_t j = 0; j < reach; ++j) {
            const size_t sl = (c_ - j) % K_;
            if (!live_[sl]) continue;
            if (!sum) {
                std::fill(yl_.begin(), yl_.end(), 0.0);
                std::fill(yr_.begin(), yr_.end(), 0.0);
                sum = true;
            }
            mulAdd(XL_[sl], H0_[j], yl_, P + 1);
            mulAdd(XR_[sl], H1_[j], yr_, P + 1);
        }
        if (sum) {
            for (size_t k = 0; k <= P; ++k) {
                const double a = yl_[2 * k], b = yl_[2 * k + 1], c = yr_[2 * k], d = yr_[2 * k + 1];
                W_[k] = {a - d, b + c};
                if (k && k < P) W_[N - k] = {a + d, c - b};
            }
            plan_.run(W_, true);
            for (size_t i = 0; i < len; ++i) {
                yl[i] = tailL_[i] + static_cast<float>(W_[i].real());
                yr[i] = tailR_[i] + static_cast<float>(W_[i].imag());
            }
            for (size_t i = 0; i < P; ++i) {
                tailL_[i] = static_cast<float>(W_[P + i].real());
                tailR_[i] = static_cast<float>(W_[P + i].imag());
            }
        } else {
            for (size_t i = 0; i < len; ++i) {
                yl[i] = tailL_[i];
                yr[i] = tailR_[i];
            }
            std::fill(tailL_.begin(), tailL_.end(), 0.0f);
            std::fill(tailR_.begin(), tailR_.end(), 0.0f);
        }
        ++c_;
    }

    FftPlan plan_;
    size_t K_ = 0;
    std::vector<std::vector<std::complex<double>>> H0_, H1_, XL_, XR_;
    std::vector<uint8_t> live_;
    std::vector<float> tailL_, tailR_;
    std::vector<std::complex<double>> Z_, W_;
    std::vector<double> yl_, yr_;
    uint64_t c_ = 0;
};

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

float dotProduct(const float* a, const float* b, size_t n) {
    size_t i = 0;
#if defined(__SSE2__) || defined(_M_X64)
    __m128 s0 = _mm_setzero_ps(), s1 = s0, s2 = s0, s3 = s0;
    for (; i + 16 <= n; i += 16) {
        s0 = _mm_add_ps(s0, _mm_mul_ps(_mm_loadu_ps(a + i), _mm_loadu_ps(b + i)));
        s1 = _mm_add_ps(s1, _mm_mul_ps(_mm_loadu_ps(a + i + 4), _mm_loadu_ps(b + i + 4)));
        s2 = _mm_add_ps(s2, _mm_mul_ps(_mm_loadu_ps(a + i + 8), _mm_loadu_ps(b + i + 8)));
        s3 = _mm_add_ps(s3, _mm_mul_ps(_mm_loadu_ps(a + i + 12), _mm_loadu_ps(b + i + 12)));
    }
    float t[4];
    _mm_storeu_ps(t, _mm_add_ps(_mm_add_ps(s0, s1), _mm_add_ps(s2, s3)));
    float acc = t[0] + t[1] + t[2] + t[3];
#else
    float t[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    for (; i + 8 <= n; i += 8)
        for (size_t k = 0; k < 8; ++k) t[k] += a[i + k] * b[i + k];
    float acc = t[0] + t[1] + t[2] + t[3] + t[4] + t[5] + t[6] + t[7];
#endif
    for (; i < n; ++i) acc += a[i] * b[i];
    return acc;
}

class DriveShaper {
public:
    explicit DriveShaper(const std::vector<float>& curve) : curve_(curve) {
        const auto& h = halfbandKernel();
        L_ = h.size();
        taps_ = (L_ + 3) / 4;
        latency_ = 192 - (L_ - 1) / 4;
        reach_ = L_ / 4 + taps_ + 2;
        poly_.assign(4, std::vector<float>(taps_, 0.0f));
        for (size_t k = 0; k < L_; ++k) poly_[k % 4][taps_ - 1 - k / 4] = h[k] * 4;
        zero_ = shape(curve_, 0.0f);
        double hs = 0;
        for (float v : h) hs += v;
        still_ = static_cast<float>(zero_ * hs);
        xh_.assign(2 * kXN, 0.0f);
        nz_.assign(kNN, 0);
        sh_.assign(2 * kSN, zero_);
    }

    float step(float x) {
        const uint64_t j = t_++;
        xh_[j & (kXN - 1)] = x;
        xh_[(j & (kXN - 1)) + kXN] = x;
        const uint8_t f = x != 0.0f ? 1 : 0;
        nz_[j & (kNN - 1)] = f;
        cntS_ += f;
        if (j >= taps_ + 1) cntS_ -= nz_[(j - taps_ - 1) & (kNN - 1)];
        if (cntS_) {
            for (size_t ph = 0; ph < 4; ++ph) {
                put(L_ + 4 * j + ph, shape(curve_, dotProduct(poly_[ph].data(), xh_.data() + ((j + kXN + 1 - taps_) & (kXN - 1)), taps_)));
            }
        } else {
            for (size_t ph = 0; ph < 4; ++ph) put(L_ + 4 * j + ph, zero_);
        }
        if (j < latency_) return 0.0f;
        const uint64_t i = j - latency_;
        cntY_ += nz_[i & (kNN - 1)];
        if (i >= reach_ + 1) cntY_ -= nz_[(i - reach_ - 1) & (kNN - 1)];
        if (!cntY_) return still_;
        return dotProduct(halfbandKernel().data(), sh_.data() + ((4 * i + 1) & (kSN - 1)), L_);
    }

private:
    void put(uint64_t at, float v) {
        sh_[at & (kSN - 1)] = v;
        sh_[(at & (kSN - 1)) + kSN] = v;
    }

    static constexpr size_t kXN = 128, kNN = 512, kSN = 2048;
    std::vector<float> curve_;
    size_t L_ = 0, taps_ = 0, latency_ = 0, reach_ = 0;
    std::vector<std::vector<float>> poly_;
    float zero_ = 0, still_ = 0;
    std::vector<float> xh_, sh_;
    std::vector<uint8_t> nz_;
    uint64_t t_ = 0;
    uint32_t cntS_ = 0, cntY_ = 0;
};

uint32_t mulberry(uint32_t& seed) {
    seed += 0x6D2B79F5u;
    uint32_t t = seed;
    t = static_cast<uint32_t>(static_cast<int32_t>(t ^ (t >> 15)) * static_cast<int64_t>(static_cast<int32_t>(t | 1u)));
    const uint32_t m = static_cast<uint32_t>(static_cast<int32_t>(t ^ (t >> 7)) * static_cast<int64_t>(static_cast<int32_t>(t | 61u)));
    t ^= t + m;
    return t ^ (t >> 14);
}

class ChromeCompressor {
public:
    ChromeCompressor(double sampleRate) : sr_(static_cast<float>(sampleRate)) {}

    void process(float* l, float* r, size_t n, float dbThreshold, float dbKnee, float ratio, float attackTime, float releaseTime) {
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

class EqProc : public FxProcessor {
public:
    EqProc(const nlohmann::json& p, double sr) {
        if (p.contains("bands") && p["bands"].is_array())
            for (const auto& band : p["bands"]) {
                if (!flag(band, "on", true)) continue;
                const FilterType type = filterTypeFromName(str(band, "type", "peaking"));
                if (num(band, "g", 0) == 0 && (type == FilterType::Peaking || type == FilterType::Lowshelf || type == FilterType::Highshelf)) continue;
                Biquad q;
                q.set(filterTypeFromName(str(band, "type", "peaking")), num(band, "f", 1000), num(band, "q", 1), num(band, "g", 0), sr);
                fl_.push_back(q);
                fr_.push_back(q);
            }
        out_ = static_cast<float>(dbToGain(num(p, "out", 0)));
    }
    void process(FxBlock& b) override {
        for (size_t k = 0; k < fl_.size(); ++k) {
            Biquad f = fl_[k], g = fr_[k];
            for (size_t i = 0; i < b.n; ++i) {
                b.l[i] = f.process(b.l[i]);
                b.r[i] = g.process(b.r[i]);
            }
            fl_[k] = f;
            fr_[k] = g;
        }
        for (size_t i = 0; i < b.n; ++i) {
            b.l[i] = sanitize(b.l[i] * out_);
            b.r[i] = sanitize(b.r[i] * out_);
        }
    }
    bool marksStereo() const override { return false; }

private:
    std::vector<Biquad> fl_, fr_;
    float out_ = 1;
};

class FilterProc : public FxProcessor {
public:
    FilterProc(const nlohmann::json& p, const FxEnv& env) : sr_(env.sampleRate) {
        t_ = filterTypeFromName(str(p, "type", "lowpass"));
        cutoff_ = num(p, "cutoff", 2000);
        q_ = num(p, "q", 1);
        rate_ = flag(p, "sync", true) ? 1.0 / syncTime(str(p, "rate_div", "1/2"), env.bpm) : num(p, "rate", 1);
        depth_ = num(p, "depth", 0) * cutoff_ * 0.9;
        mix_ = num(p, "mix", 1);
    }
    void process(FxBlock& b) override {
        wl_.resize(b.n);
        wr_.resize(b.n);
        for (size_t i = 0; i < b.n; ++i) {
            const double f = std::clamp(cutoff_ + depth_ * std::sin(2 * kPi * rate_ * static_cast<double>(b.frame0 + i) / sr_), 0.0, sr_ / 2);
            if (std::fabs(f - last_) > std::max(1e-9, last_ * 2e-5)) {
                last_ = f;
                fl_.set(t_, f, q_, 0, sr_);
                fr_.set(t_, f, q_, 0, sr_);
            }
            wl_[i] = fl_.process(b.l[i]);
            wr_[i] = fr_.process(b.r[i]);
        }
        mixWetDryB(b, wl_.data(), wr_.data(), mix_);
    }
    bool marksStereo() const override { return false; }

private:
    double sr_;
    FilterType t_;
    double cutoff_ = 2000, q_ = 1, rate_ = 1, depth_ = 0, mix_ = 1, last_ = -1;
    Biquad fl_, fr_;
    std::vector<float> wl_, wr_;
};

class DriveProc : public FxProcessor {
public:
    DriveProc(const nlohmann::json& p, double sr) : sl_(shaperCurve(str(p, "type", "tube"), dbToGain(num(p, "drive", 6)))), sr2_(shaperCurve(str(p, "type", "tube"), dbToGain(num(p, "drive", 6)))) {
        tl_.set(FilterType::Lowpass, num(p, "tone", 9000), 1, 0, sr);
        tr_ = tl_;
        post_ = static_cast<float>(dbToGain(num(p, "output", -3)));
        mix_ = num(p, "mix", 0.5);
    }
    void process(FxBlock& b) override {
        wl_.resize(b.n);
        wr_.resize(b.n);
        for (size_t i = 0; i < b.n; ++i) {
            wl_[i] = sl_.step(b.l[i]);
            wr_[i] = sr2_.step(b.r[i]);
        }
        for (size_t i = 0; i < b.n; ++i) {
            wl_[i] = tl_.process(wl_[i]) * post_;
            wr_[i] = tr_.process(wr_[i]) * post_;
        }
        mixWetDryB(b, wl_.data(), wr_.data(), mix_);
    }
    bool marksStereo() const override { return false; }

private:
    DriveShaper sl_, sr2_;
    Biquad tl_, tr_;
    float post_ = 1;
    double mix_ = 0.5;
    std::vector<float> wl_, wr_;
};

class DelayProc : public FxProcessor {
public:
    DelayProc(const nlohmann::json& p, const FxEnv& env) : DL_(static_cast<size_t>(4 * env.sampleRate) + 8), DR_(static_cast<size_t>(4 * env.sampleRate) + 8) {
        const double sr = env.sampleRate;
        const double t = flag(p, "sync", true) ? syncTime(str(p, "div", "1/8."), env.bpm) : num(p, "ms", 300) / 1e3;
        const double minFrames = static_cast<double>(kQuantum);
        dl_ = std::max(minFrames, std::min(3.9, t) * sr);
        dr_ = std::max(minFrames, (flag(p, "pingpong", true) ? std::min(3.9, t) : 1e-4) * sr);
        fb_ = static_cast<float>(num(p, "feedback", 0.3));
        hp_.set(FilterType::Highpass, num(p, "hp", 300), 1, 0, sr);
        lp_.set(FilterType::Lowpass, num(p, "lp", 6000), 1, 0, sr);
        mix_ = num(p, "mix", 0.18);
    }
    void process(FxBlock& b) override {
        wl_.resize(b.n);
        wr_.resize(b.n);
        for (size_t i = 0; i < b.n; ++i) {
            const bool st = b.stereo[i / kQuantum] != 0;
            const float mono = st ? 0.5f * (b.l[i] + b.r[i]) : b.l[i];
            const float x = lp_.process(hp_.process(mono + fb_ * lastR_));
            const float ol = DL_.process(x, dl_);
            const float orr = DR_.process(ol, dr_);
            lastR_ = orr;
            wl_[i] = ol;
            wr_[i] = orr;
        }
        mixWetDryB(b, wl_.data(), wr_.data(), mix_);
        markStereoB(b);
    }

private:
    double dl_ = 0, dr_ = 0, mix_ = 0.18;
    float fb_ = 0.3f, lastR_ = 0;
    Biquad hp_, lp_;
    FracDelay DL_, DR_;
    std::vector<float> wl_, wr_;
};

std::unique_ptr<PartConv> reverbConv(const nlohmann::json& p, const FxEnv& env) {
    const auto ir = makeReverbIR(env.sampleRate, num(p, "decay", 1.8), num(p, "damping", 0.5), num(p, "width", 1), static_cast<int>(num(p, "model", 0)), env.seed);
    const double scale = convolverScale(ir, env.sampleRate);
    std::vector<float> h0 = ir[0], h1 = ir.size() > 1 ? ir[1] : ir[0];
    for (auto& v : h0) v = static_cast<float>(v * scale);
    for (auto& v : h1) v = static_cast<float>(v * scale);
    return std::make_unique<PartConv>(h0, h1);
}

class ReverbProc : public FxProcessor {
public:
    ReverbProc(const nlohmann::json& p, const FxEnv& env)
        : conv_(reverbConv(p, env)), pl_(static_cast<size_t>(env.sampleRate) + 8), pr_(static_cast<size_t>(env.sampleRate) + 8) {
        pre_ = num(p, "predelay", 20) / 1e3 * env.sampleRate;
        lcl_.set(FilterType::Highpass, num(p, "lowcut", 250), 1, 0, env.sampleRate);
        lcr_ = lcl_;
        mix_ = num(p, "mix", 0.2);
    }
    void process(FxBlock& b) override {
        xl_.resize(b.n);
        xr_.resize(b.n);
        wl_.resize(b.n);
        wr_.resize(b.n);
        for (size_t i = 0; i < b.n; ++i) {
            xl_[i] = lcl_.process(pre_ > 0 ? pl_.process(b.l[i], pre_) : b.l[i]);
            xr_[i] = lcr_.process(pre_ > 0 ? pr_.process(b.r[i], pre_) : b.r[i]);
        }
        conv_->process(xl_.data(), xr_.data(), b.n, wl_.data(), wr_.data());
        mixWetDryB(b, wl_.data(), wr_.data(), mix_);
        markStereoB(b);
    }

private:
    std::unique_ptr<PartConv> conv_;
    double pre_ = 0, mix_ = 0.2;
    FracDelay pl_, pr_;
    Biquad lcl_, lcr_;
    std::vector<float> xl_, xr_, wl_, wr_;
};

class CompProc : public FxProcessor {
public:
    CompProc(const nlohmann::json& p, double sr) : c_(sr) {
        thr_ = static_cast<float>(std::clamp(num(p, "threshold", -20), -100.0, 0.0));
        knee_ = static_cast<float>(std::clamp(num(p, "knee", 6), 0.0, 40.0));
        ratio_ = static_cast<float>(std::clamp(num(p, "ratio", 3), 1.0, 20.0));
        att_ = static_cast<float>(std::clamp(num(p, "attack", 10) / 1e3, 0.0, 1.0));
        rel_ = static_cast<float>(std::clamp(num(p, "release", 120) / 1e3, 0.0, 1.0));
        mk_ = static_cast<float>(dbToGain(num(p, "makeup", 4)));
    }
    void process(FxBlock& b) override {
        c_.process(b.l, b.r, b.n, thr_, knee_, ratio_, att_, rel_);
        for (size_t i = 0; i < b.n; ++i) {
            b.l[i] = sanitize(b.l[i] * mk_);
            b.r[i] = sanitize(b.r[i] * mk_);
        }
        markStereoB(b);
    }

private:
    ChromeCompressor c_;
    float thr_, knee_, ratio_, att_, rel_, mk_;
};

class LimiterProc : public FxProcessor {
public:
    LimiterProc(const nlohmann::json& p, double sr) : c_(sr) {
        pre_ = static_cast<float>(dbToGain(num(p, "gain", 3)));
        const double ceiling = num(p, "ceiling", -1);
        thr_ = static_cast<float>(std::clamp(ceiling - 0.5, -100.0, 0.0));
        rel_ = static_cast<float>(std::clamp(num(p, "release", 80) / 1e3, 0.0, 1.0));
        out_ = static_cast<float>(dbToGain(std::min(0.0, ceiling + 0.5)));
    }
    void process(FxBlock& b) override {
        for (size_t i = 0; i < b.n; ++i) {
            b.l[i] *= pre_;
            b.r[i] *= pre_;
        }
        c_.process(b.l, b.r, b.n, thr_, 0.0f, 20.0f, 0.001f, rel_);
        for (size_t i = 0; i < b.n; ++i) {
            b.l[i] = sanitize(b.l[i] * out_);
            b.r[i] = sanitize(b.r[i] * out_);
        }
        markStereoB(b);
    }

private:
    ChromeCompressor c_;
    float pre_, thr_, rel_, out_;
};

float pf(const nlohmann::json& p, const char* k, double def) { return static_cast<float>(num(p, k, def)); }

class GateProc : public FxProcessor {
public:
    GateProc(const nlohmann::json& p, double sr) {
        thr_ = std::pow(10.0, pf(p, "threshold", -45) / 20.0);
        floorG_ = std::pow(10.0, -pf(p, "range", 60) / 20.0);
        aC_ = std::exp(-1 / (sr * std::max(0.1, static_cast<double>(pf(p, "attack", 2))) / 1000));
        rC_ = std::exp(-1 / (sr * std::max(1.0, static_cast<double>(pf(p, "release", 150))) / 1000));
        holdN_ = sr * pf(p, "hold", 50) / 1000;
    }
    void process(FxBlock& b) override {
        perQuantumB(b, [&](size_t q0, size_t m, bool) {
            for (size_t i = q0; i < q0 + m; ++i) {
                const double x = std::max(std::fabs(b.l[i]), std::fabs(b.r[i]));
                env_ = std::max(x, env_ * 0.9995);
                double target;
                if (env_ > thr_) {
                    target = 1;
                    holdLeft_ = holdN_;
                } else if (holdLeft_ > 0) {
                    target = 1;
                    holdLeft_--;
                } else target = floorG_;
                g_ = target > g_ ? target + (g_ - target) * aC_ : target + (g_ - target) * rC_;
                b.l[i] = static_cast<float>(b.l[i] * g_);
                b.r[i] = static_cast<float>(b.r[i] * g_);
            }
        });
        markStereoB(b);
    }

private:
    double thr_, floorG_, aC_, rC_, holdN_, env_ = 0, g_ = 0, holdLeft_ = 0;
};

class DeessProc : public FxProcessor {
public:
    DeessProc(const nlohmann::json& p, double sr) {
        const double f = std::min(sr * 0.45, static_cast<double>(pf(p, "freq", 6500))), w0 = 2 * kPi * f / sr, al = std::sin(w0) / (2 * 0.707), cs = std::cos(w0), a0 = 1 + al;
        h0_ = (1 + cs) / 2 / a0;
        h1_ = -(1 + cs) / a0;
        l0_ = (1 - cs) / 2 / a0;
        l1_ = (1 - cs) / a0;
        a1_ = -2 * cs / a0;
        a2_ = (1 - al) / a0;
        thr_ = std::pow(10.0, pf(p, "threshold", -30) / 20.0);
        maxRed_ = pf(p, "amount", 0.6);
        aC_ = std::exp(-1 / (sr * 0.0008));
        rC_ = std::exp(-1 / (sr * 0.06));
    }
    void process(FxBlock& b) override {
        perQuantumB(b, [&](size_t q0, size_t m, bool st) {
            const int ch = st ? 2 : 1;
            for (size_t i = q0; i < q0 + m; ++i) {
                double lvl = 0, lo[2] = {0, 0};
                for (int c = 0; c < ch; ++c) {
                    const double x = c ? b.r[i] : b.l[i];
                    double* zz = z_[c];
                    double* qq = q_[c];
                    const double y = h0_ * x + h1_ * zz[0] + h0_ * zz[1] - a1_ * zz[2] - a2_ * zz[3];
                    zz[1] = zz[0]; zz[0] = x; zz[3] = zz[2]; zz[2] = y;
                    const double v = l0_ * x + l1_ * qq[0] + l0_ * qq[1] - a1_ * qq[2] - a2_ * qq[3];
                    qq[1] = qq[0]; qq[0] = x; qq[3] = qq[2]; qq[2] = v;
                    lo[c] = v;
                    lvl = std::max(lvl, std::fabs(y));
                }
                env_ = lvl > env_ ? lvl + (env_ - lvl) * aC_ : lvl + (env_ - lvl) * rC_;
                const double want = env_ > thr_ ? std::max(1 - maxRed_, std::pow(thr_ / env_, 0.85)) : 1;
                g_ = want < g_ ? want + (g_ - want) * 0.7 : want + (g_ - want) * 0.995;
                const double inL = b.l[i], inR = st ? b.r[i] : b.l[i];
                b.l[i] = static_cast<float>(inL * g_ + lo[0] * (1 - g_));
                b.r[i] = static_cast<float>(inR * g_ + lo[st ? 1 : 0] * (1 - g_));
            }
        });
        markStereoB(b);
    }

private:
    double h0_, h1_, l0_, l1_, a1_, a2_, thr_, maxRed_, aC_, rC_;
    double z_[2][4] = {}, q_[2][4] = {};
    double env_ = 0, g_ = 1;
};

class DynEqProc : public FxProcessor {
public:
    DynEqProc(const nlohmann::json& p, double sr) {
        const double f = std::min(sr * 0.45, static_cast<double>(pf(p, "freq", 2800))), Q = std::max(0.2, static_cast<double>(pf(p, "q", 1.6)));
        thr_ = pf(p, "threshold", -32);
        range_ = pf(p, "range", -6);
        const double w0 = 2 * kPi * f / sr;
        cs_ = std::cos(w0);
        al_ = std::sin(w0) / (2 * Q);
        const double ba0 = 1 + al_;
        bb0_ = al_ / ba0;
        bb2_ = -al_ / ba0;
        ba1_ = -2 * cs_ / ba0;
        ba2_ = (1 - al_) / ba0;
        aE_ = std::exp(-1 / (sr * 0.003));
        rE_ = std::exp(-1 / (sr * 0.08));
    }
    void process(FxBlock& b) override {
        perQuantumB(b, [&](size_t q0, size_t m, bool st) {
            for (size_t i = q0; i < q0 + m; ++i) {
                const double mm = st ? (static_cast<double>(b.l[i]) + b.r[i]) / 2 : b.l[i];
                const double y = bb0_ * mm + bb2_ * zb_[1] - ba1_ * zb_[2] - ba2_ * zb_[3];
                zb_[1] = zb_[0]; zb_[0] = mm; zb_[3] = zb_[2]; zb_[2] = y;
                const double a = std::fabs(y);
                env_ = a > env_ ? a + (env_ - a) * aE_ : a + (env_ - a) * rE_;
            }
            const double db = 20 * std::log10(env_ + 1e-9);
            const double want = range_ < 0 ? std::max(range_, -std::max(0.0, db - thr_) * 0.8) : std::min(range_, std::max(0.0, thr_ - db) * 0.8 * (db > -70 ? 1 : 0));
            g_ += (want - g_) * (want < g_ ? 0.5 : 0.08);
            const double A = std::pow(10.0, g_ / 40), alA = al_ * A, alD = al_ / A, a0 = 1 + alD;
            const double c0 = (1 + alA) / a0, c1 = -2 * cs_ / a0, c2 = (1 - alA) / a0, d1 = -2 * cs_ / a0, d2 = (1 - alD) / a0;
            float inL[kQuantum], inR[kQuantum];
            for (size_t i = 0; i < m; ++i) {
                inL[i] = b.l[q0 + i];
                inR[i] = st ? b.r[q0 + i] : b.l[q0 + i];
            }
            for (int c = 0; c < 2; ++c) {
                float* io = c ? b.r : b.l;
                const float* src = c ? inR : inL;
                double* t = s_[c];
                for (size_t i = q0; i < q0 + m; ++i) {
                    const double v = src[i - q0];
                    const double y = c0 * v + c1 * t[0] + c2 * t[1] - d1 * t[2] - d2 * t[3];
                    t[1] = t[0]; t[0] = v; t[3] = t[2]; t[2] = y;
                    io[i] = static_cast<float>(y);
                }
            }
        });
        markStereoB(b);
    }

private:
    double thr_, range_, cs_, al_, bb0_, bb2_, ba1_, ba2_, aE_, rE_;
    double zb_[4] = {}, s_[2][4] = {}, env_ = 0, g_ = 0;
};

class TransientProc : public FxProcessor {
public:
    TransientProc(const nlohmann::json& p, double sr) {
        at_ = pf(p, "attack", 0.5);
        su_ = pf(p, "sustain", 0);
        og_ = std::pow(10.0, pf(p, "out", 0) / 20.0);
        fA_ = std::exp(-1 / (sr * 0.0008));
        fR_ = std::exp(-1 / (sr * 0.03));
        sA_ = std::exp(-1 / (sr * 0.02));
        sR_ = std::exp(-1 / (sr * 0.25));
    }
    void process(FxBlock& b) override {
        perQuantumB(b, [&](size_t q0, size_t m, bool) {
            for (size_t i = q0; i < q0 + m; ++i) {
                const double x = std::max(std::fabs(b.l[i]), std::fabs(b.r[i]));
                f_ = x > f_ ? x + (f_ - x) * fA_ : x + (f_ - x) * fR_;
                s_ = x > s_ ? x + (s_ - x) * sA_ : x + (s_ - x) * sR_;
                const double tr = std::max(0.0, std::min(3.0, (f_ - s_) / (s_ + 1e-4)));
                const double sus = std::max(0.0, std::min(3.0, (s_ - f_) / (f_ + 1e-4)));
                double want = (1 + at_ * tr * 0.6) * (1 + su_ * sus * 0.8);
                want = std::max(0.1, std::min(4.0, want));
                g_ += (want - g_) * 0.05;
                b.l[i] = static_cast<float>(b.l[i] * g_ * og_);
                b.r[i] = static_cast<float>(b.r[i] * g_ * og_);
            }
        });
        markStereoB(b);
    }

private:
    double at_, su_, og_, fA_, fR_, sA_, sR_, f_ = 0, s_ = 0, g_ = 1;
};

class DuckProc : public FxProcessor {
public:
    DuckProc(const nlohmann::json& p, const FxEnv& env) {
        const double sr = env.sampleRate;
        const std::string src = str(p, "source", "");
        if (env.sidechains && !src.empty()) {
            auto it = env.sidechains->find(src);
            if (it != env.sidechains->end()) sc_ = &it->second;
        }
        aE_ = std::exp(-1 / (sr * 0.002));
        rE_ = std::exp(-1 / (sr * 0.05));
        aR_ = std::exp(-1 / (sr * std::max(0.0005, static_cast<double>(pf(p, "attack", 4)) / 1000)));
        rR_ = std::exp(-1 / (sr * std::max(0.01, static_cast<double>(pf(p, "release", 160)) / 1000)));
        lpA_ = std::exp(-2 * kPi * 160 / sr);
        depth_ = pf(p, "depth", 6);
        thr_ = pf(p, "threshold", -28);
        low_ = flag(p, "low", true);
    }
    void process(FxBlock& b) override {
        for (size_t i = 0; i < b.n; ++i) {
            const size_t at = b.frame0 + i;
            double s = sc_ && at < sc_->size() ? (*sc_)[at] : 0.0;
            if (low_) {
                lp_ = s + (lp_ - s) * lpA_;
                s = lp_;
            }
            const double a = std::fabs(s);
            e_ = a > e_ ? a + (e_ - a) * aE_ : a + (e_ - a) * rE_;
            const double db = 20 * std::log10(e_ + 1e-9);
            const double want = depth_ * std::max(0.0, std::min(1.0, (db - thr_) / 6));
            red_ = want > red_ ? want + (red_ - want) * aR_ : want + (red_ - want) * rR_;
            const double gg = std::pow(10.0, -red_ / 20);
            b.l[i] = static_cast<float>(b.l[i] * gg);
            b.r[i] = static_cast<float>(b.r[i] * gg);
        }
        markStereoB(b);
    }

private:
    const std::vector<float>* sc_ = nullptr;
    double aE_, rE_, aR_, rR_, lpA_, depth_, thr_;
    bool low_ = true;
    double e_ = 0, red_ = 0, lp_ = 0;
};

class MbcompProc : public FxProcessor {
public:
    MbcompProc(const nlohmann::json& p, double sr) : comps_{ChromeCompressor(sr), ChromeCompressor(sr), ChromeCompressor(sr)} {
        const double f1 = num(p, "f1", 200), f2 = std::max(f1 * 1.5, num(p, "f2", 3000));
        const double q = std::sqrt(0.5);
        const double thr[3] = {num(p, "tl", -24), num(p, "tm", -22), num(p, "th", -24)};
        const double gains[3] = {num(p, "gl", 0), num(p, "gm", 0), num(p, "gh", 0)};
        for (int band = 0; band < 3; ++band) {
            std::vector<std::pair<FilterType, double>> chain;
            if (band == 0) chain = {{FilterType::Lowpass, f1}, {FilterType::Lowpass, f1}};
            else if (band == 1) chain = {{FilterType::Highpass, f1}, {FilterType::Highpass, f1}, {FilterType::Lowpass, f2}, {FilterType::Lowpass, f2}};
            else chain = {{FilterType::Highpass, f2}, {FilterType::Highpass, f2}};
            for (auto [t, f] : chain) {
                Biquad bl;
                bl.set(t, f, q, 0, sr);
                fl_[band].push_back(bl);
                fr_[band].push_back(bl);
            }
            thr_[band] = static_cast<float>(std::clamp(thr[band], -100.0, 0.0));
            gg_[band] = static_cast<float>(dbToGain(gains[band]));
        }
        ratio_ = static_cast<float>(std::clamp(num(p, "ratio", 2.5), 1.0, 20.0));
        att_ = static_cast<float>(std::clamp(num(p, "attack", 15) / 1e3, 0.0, 1.0));
        rel_ = static_cast<float>(std::clamp(num(p, "release", 150) / 1e3, 0.0, 1.0));
    }
    void process(FxBlock& b) override {
        const size_t n = b.n;
        outL_.assign(n, 0.0f);
        outR_.assign(n, 0.0f);
        for (int band = 0; band < 3; ++band) {
            l_.assign(b.l, b.l + n);
            r_.assign(b.r, b.r + n);
            for (size_t k = 0; k < fl_[band].size(); ++k)
                for (size_t i = 0; i < n; ++i) {
                    l_[i] = fl_[band][k].process(l_[i]);
                    r_[i] = fr_[band][k].process(r_[i]);
                }
            comps_[band].process(l_.data(), r_.data(), n, thr_[band], 6.0f, ratio_, att_, rel_);
            for (size_t i = 0; i < n; ++i) {
                outL_[i] += l_[i] * gg_[band];
                outR_[i] += r_[i] * gg_[band];
            }
        }
        for (size_t i = 0; i < n; ++i) {
            b.l[i] = sanitize(outL_[i]);
            b.r[i] = sanitize(outR_[i]);
        }
        markStereoB(b);
    }

private:
    ChromeCompressor comps_[3];
    std::vector<Biquad> fl_[3], fr_[3];
    float thr_[3] = {}, gg_[3] = {}, ratio_, att_, rel_;
    std::vector<float> outL_, outR_, l_, r_;
};

class StereoProc : public FxProcessor {
public:
    explicit StereoProc(const nlohmann::json& p) {
        side_ = 0.5 * num(p, "width", 1);
        pg_ = stereoPanner(num(p, "pan", 0), false);
        out_ = static_cast<float>(dbToGain(num(p, "gain", 0)));
    }
    void process(FxBlock& b) override {
        for (size_t i = 0; i < b.n; ++i) {
            const double l = b.l[i], r = b.stereo[i / kQuantum] ? b.r[i] : b.l[i];
            const double mid = 0.5 * (l + r), sd = side_ * (l - r);
            const float a = static_cast<float>(mid + sd), c = static_cast<float>(mid - sd);
            b.l[i] = sanitize((a * pg_.ll + c * pg_.lr) * out_);
            b.r[i] = sanitize((a * pg_.rl + c * pg_.rr) * out_);
        }
        markStereoB(b);
    }

private:
    double side_ = 0.5;
    StereoGains pg_;
    float out_ = 1;
};

float monoAtB(const FxBlock& b, size_t i) { return b.stereo[i / kQuantum] ? 0.5f * (b.l[i] + b.r[i]) : b.l[i]; }

class ChorusProc : public FxProcessor {
public:
    ChorusProc(const nlohmann::json& p, double sr, bool doubler) : sr_(sr), doubler_(doubler), d0_(static_cast<size_t>(0.1 * sr) + 8), d1_(static_cast<size_t>(0.1 * sr) + 8) {
        if (doubler) {
            a_ = num(p, "time", 18);
            b_ = num(p, "detune", 12) / 1e3 * 0.4;
            mix_ = num(p, "mix", 0.35);
        } else {
            a_ = num(p, "delay", 12);
            rate_ = num(p, "rate", 0.8);
            b_ = num(p, "depth", 3) / 1e3;
            mix_ = num(p, "mix", 0.4);
        }
    }
    void process(FxBlock& b) override {
        wl_.resize(b.n);
        wr_.resize(b.n);
        for (size_t i = 0; i < b.n; ++i) {
            const double t = static_cast<double>(b.frame0 + i) / sr_;
            const float m = monoAtB(b, i);
            double t0, t1;
            if (doubler_) {
                t0 = std::clamp(a_ / 1e3 + b_ * std::sin(2 * kPi * 0.31 * t), 0.0, 0.1);
                t1 = std::clamp(a_ * 1.37 / 1e3 + b_ * std::sin(2 * kPi * 0.27 * t), 0.0, 0.1);
            } else {
                t0 = std::clamp(a_ / 1e3 + b_ * std::sin(2 * kPi * rate_ * t), 0.0, 0.1);
                t1 = std::clamp((a_ + 3) / 1e3 + b_ * std::sin(2 * kPi * rate_ * 1.13 * t), 0.0, 0.1);
            }
            wl_[i] = d0_.process(m, t0 * sr_);
            wr_[i] = d1_.process(m, t1 * sr_);
        }
        mixWetDryB(b, wl_.data(), wr_.data(), mix_);
        markStereoB(b);
    }

private:
    double sr_;
    bool doubler_;
    double a_ = 0, b_ = 0, rate_ = 0, mix_ = 0.4;
    FracDelay d0_, d1_;
    std::vector<float> wl_, wr_;
};

class TremoloProc : public FxProcessor {
public:
    TremoloProc(const nlohmann::json& p, const FxEnv& env) : sr_(env.sampleRate), lfo_(waveFromName(str(p, "shape", "sine")), 0) {
        rate_ = flag(p, "sync", true) ? 1.0 / syncTime(str(p, "div", "1/8"), env.bpm) : num(p, "rate", 5);
        const bool isPan = str(p, "mode", "amp") == "pan";
        const double depth = num(p, "depth", 0.5);
        base_ = isPan ? 1 : 1 - depth / 2;
        dep_ = isPan ? 0 : depth / 2;
        dPan_ = isPan ? depth : 0;
    }
    void process(FxBlock& b) override {
        for (size_t i = 0; i < b.n; ++i) {
            const double o = lfo_.next(rate_, sr_);
            const float g = static_cast<float>(base_ + dep_ * o);
            const float l = b.l[i] * g, r = b.r[i] * g;
            const StereoGains pg = stereoPanner(dPan_ * o, b.stereo[i / kQuantum] == 0);
            if (b.stereo[i / kQuantum]) {
                b.l[i] = l * pg.ll + r * pg.lr;
                b.r[i] = l * pg.rl + r * pg.rr;
            } else {
                b.l[i] = l * pg.ll;
                b.r[i] = l * pg.rr;
            }
        }
        markStereoB(b);
    }

private:
    double sr_, rate_ = 5, base_ = 1, dep_ = 0, dPan_ = 0;
    Oscillator lfo_;
};

class LofiProc : public FxProcessor {
public:
    LofiProc(const nlohmann::json& p, const FxEnv& env) : sr_(env.sampleRate), wl_(static_cast<size_t>(0.05 * env.sampleRate) + 8), wr_(static_cast<size_t>(0.05 * env.sampleRate) + 8) {
        const double sr = env.sampleRate;
        wow_ = num(p, "wow", 0.3) * 3e-3;
        step_ = static_cast<float>(std::pow(0.5, std::max(1.0, static_cast<double>(static_cast<float>(num(p, "bits", 10)))) - 1));
        down_ = std::max(1L, std::lround(static_cast<float>(num(p, "down", 2))));
        hl_.set(FilterType::Highpass, 120, 1, 0, sr);
        hr_ = hl_;
        tl_.set(FilterType::Lowpass, num(p, "tone", 7000), 1, 0, sr);
        tr_ = tl_;
        crackleLen_ = static_cast<size_t>(std::floor(sr * 3));
        cl_.resize(crackleLen_);
        cr_.resize(crackleLen_);
        Rng rng(env.seed ^ 0x4C4F4649ull);
        for (auto* ch : {&cl_, &cr_})
            for (auto& v : *ch) v = static_cast<float>(rng.uniform() < 6e-4 ? rng.bipolar() * 0.9 : rng.bipolar() * 0.02);
        ng_ = static_cast<float>(num(p, "noise", 0.3) * 0.25);
        mix_ = num(p, "mix", 0.7);
    }
    void process(FxBlock& b) override {
        ol_.resize(b.n);
        or_.resize(b.n);
        for (size_t i = 0; i < b.n; ++i) {
            const size_t at = b.frame0 + i;
            const double t = static_cast<double>(at) / sr_;
            const double dly = std::clamp(0.01 + wow_ * std::sin(2 * kPi * 0.6 * t), 0.0, 0.05) * sr_;
            const bool st = b.stereo[i / kQuantum] != 0;
            const float xl = wl_.process(b.l[i], dly), xr = wr_.process(st ? b.r[i] : b.l[i], dly);
            if (cnt_++ % down_ == 0) {
                hold_[0] = static_cast<float>(std::floor(xl / step_ + 0.5) * step_);
                hold_[1] = static_cast<float>(std::floor((st ? xr : xl) / step_ + 0.5) * step_);
            }
            ol_[i] = tl_.process(hl_.process(hold_[0])) + cl_[at % crackleLen_] * ng_;
            or_[i] = tr_.process(hr_.process(hold_[st ? 1 : 0])) + cr_[at % crackleLen_] * ng_;
        }
        mixWetDryB(b, ol_.data(), or_.data(), mix_);
        markStereoB(b);
    }

private:
    double sr_, wow_ = 0, mix_ = 0.7;
    FracDelay wl_, wr_;
    float step_ = 0, ng_ = 0;
    long down_ = 1, cnt_ = 0;
    Biquad hl_, hr_, tl_, tr_;
    size_t crackleLen_ = 1;
    std::vector<float> cl_, cr_, ol_, or_;
    float hold_[2] = {0, 0};
};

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
    outL.assign(inL.size(), 0.0f);
    outR.assign(inR.size(), 0.0f);
    PartConv(h0, h1).process(inL.data(), inR.data(), inL.size(), outL.data(), outR.data());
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

std::unique_ptr<InkTune> makeTune(const nlohmann::json& p, const FxEnv& env, const std::string& mode) {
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
    if (mode == "tune")
        return std::make_unique<InkTune>(env.sampleRate, "tune", tonic, mask, numv("speed", 0), numv("amount", 0), numv("human", 0), numv("shift", 0), p.contains("mix") && !p["mix"].is_null() ? numv("mix", 1) : 1,
                                         std::array<int, 3>{0, 0, 0}, 0.7, 0.6, gate);
    return std::make_unique<InkTune>(env.sampleRate, "harm", tonic, mask, 0, 1, 0, 0, 1,
                                     std::array<int, 3>{static_cast<int>(numv("v1", 0)), static_cast<int>(numv("v2", 0)), static_cast<int>(numv("v3", 0))}, numv("level", 0), numv("spread", 0), gate);
}

class TuneProc : public FxProcessor {
public:
    TuneProc(const nlohmann::json& p, const FxEnv& env, const std::string& mode) : t_(makeTune(p, env, mode)), oL_(kQuantum), oR_(kQuantum) {}
    void process(FxBlock& b) override {
        perQuantumB(b, [&](size_t q0, size_t m, bool st) {
            t_->run(&b.l[q0], &b.r[q0], st ? 2 : 1, m, oL_.data(), oR_.data());
            std::copy(oL_.begin(), oL_.begin() + static_cast<long>(m), b.l + q0);
            std::copy(oR_.begin(), oR_.begin() + static_cast<long>(m), b.r + q0);
        });
        markStereoB(b);
    }

private:
    std::unique_ptr<InkTune> t_;
    std::vector<float> oL_, oR_;
};

bool fxSupported(const std::string& type) {
    static const char* const kTypes[] = {"eq", "filter", "drive", "delay", "reverb", "comp", "limiter", "gate", "deess", "dyneq", "transient", "duck", "mbcomp", "stereo", "chorus", "pitchfx", "tremolo", "lofi", "tune", "harm"};
    for (const char* t : kTypes)
        if (type == t) return true;
    return false;
}

std::unique_ptr<FxProcessor> makeFx(const FxSpec& fx, const FxEnv& env) {
    const auto& p = fx.params;
    const double sr = env.sampleRate;
    if (fx.type == "eq") return std::make_unique<EqProc>(p, sr);
    if (fx.type == "filter") return std::make_unique<FilterProc>(p, env);
    if (fx.type == "drive") return std::make_unique<DriveProc>(p, sr);
    if (fx.type == "delay") return std::make_unique<DelayProc>(p, env);
    if (fx.type == "reverb") return std::make_unique<ReverbProc>(p, env);
    if (fx.type == "comp") return std::make_unique<CompProc>(p, sr);
    if (fx.type == "limiter") return std::make_unique<LimiterProc>(p, sr);
    if (fx.type == "gate") return std::make_unique<GateProc>(p, sr);
    if (fx.type == "deess") return std::make_unique<DeessProc>(p, sr);
    if (fx.type == "dyneq") return std::make_unique<DynEqProc>(p, sr);
    if (fx.type == "transient") return std::make_unique<TransientProc>(p, sr);
    if (fx.type == "duck") return std::make_unique<DuckProc>(p, env);
    if (fx.type == "mbcomp") return std::make_unique<MbcompProc>(p, sr);
    if (fx.type == "stereo") return std::make_unique<StereoProc>(p);
    if (fx.type == "chorus") return std::make_unique<ChorusProc>(p, sr, false);
    if (fx.type == "pitchfx") return std::make_unique<ChorusProc>(p, sr, true);
    if (fx.type == "tremolo") return std::make_unique<TremoloProc>(p, env);
    if (fx.type == "lofi") return std::make_unique<LofiProc>(p, env);
    if (fx.type == "tune" || fx.type == "harm") return std::make_unique<TuneProc>(p, env, fx.type);
    return nullptr;
}

bool applyFx(const FxSpec& fx, ChannelBuffer b, const FxEnv& env) {
    if (!fx.on) return true;
    auto proc = makeFx(fx, env);
    if (!proc) return false;
    FxBlock blk{b.l.data(), b.r.data(), b.stereo.data(), b.l.size(), 0};
    proc->process(blk);
    if (proc->marksStereo()) std::fill(b.stereo.begin(), b.stereo.end(), static_cast<uint8_t>(1));
    return true;
}

void applyChain(const std::vector<FxSpec>& chain, ChannelBuffer b, const FxEnv& env, std::vector<std::string>& bypassed) {
    for (const auto& fx : chain) {
        if (!fx.on) continue;
        if (!applyFx(fx, b, env)) bypassed.push_back(fx.type);
    }
}

}
