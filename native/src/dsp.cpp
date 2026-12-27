#include "inkbeat/dsp.hpp"

#include <algorithm>

namespace inkbeat {

void ParamTimeline::add(const Event& e) {
    auto it = std::upper_bound(events_.begin(), events_.end(), e.time, [](double t, const Event& x) { return t < x.time; });
    events_.insert(it, e);
}

void ParamTimeline::cancelScheduledValues(double t) {
    events_.erase(std::remove_if(events_.begin(), events_.end(), [t](const Event& e) { return e.time >= t; }), events_.end());
}

double ParamTimeline::valueAt(double t) const {
    float v = 0;
    render(t, 1.0, 1, &v);
    return v;
}

void ParamTimeline::render(double start, double sampleRate, size_t count, float* out) const {
    if (events_.empty()) {
        std::fill(out, out + count, static_cast<float>(initial_));
        return;
    }
    double prevValue = initial_;
    double prevTime = 0;
    bool targetActive = false;
    double targetValue = 0, targetTau = 1, targetStart = 0, targetFrom = 0;
    size_t idx = 0;
    const size_t n = events_.size();
    auto settle = [&](double atTime) {
        if (targetActive) {
            prevValue = targetValue + (targetFrom - targetValue) * std::exp(-(atTime - targetStart) / targetTau);
            prevTime = atTime;
            targetActive = false;
        }
    };
    const double base = std::round(start * sampleRate);
    const bool aligned = std::fabs(base - start * sampleRate) < 1e-6;
    for (size_t i = 0; i < count; ++i) {
        const double t = start + static_cast<double>(i) / sampleRate;
        const double fr = base + static_cast<double>(i);
        while (idx < n && (aligned ? events_[idx].time * sampleRate <= fr : events_[idx].time <= t)) {
            const Event& e = events_[idx];
            settle(e.time);
            const bool replaced = e.kind == Kind::Target && idx + 1 < n && (events_[idx + 1].kind == Kind::Linear || events_[idx + 1].kind == Kind::Exponential);
            if (replaced) {
                prevTime = e.time;
            } else if (e.kind == Kind::Target) {
                targetActive = true;
                targetValue = e.value;
                targetTau = std::max(1e-6, e.tau);
                targetStart = e.time;
                targetFrom = prevValue;
                prevTime = e.time;
            } else {
                prevValue = e.value;
                prevTime = e.time;
            }
            ++idx;
        }
        double v;
        if (targetActive) {
            v = targetValue + (targetFrom - targetValue) * std::exp(-(t - targetStart) / targetTau);
        } else if (idx < n && events_[idx].kind == Kind::Linear) {
            const Event& e = events_[idx];
            const double span = e.time - prevTime;
            v = span > 0 ? prevValue + (e.value - prevValue) * (t - prevTime) / span : e.value;
        } else if (idx < n && events_[idx].kind == Kind::Exponential && prevValue * events_[idx].value > 0) {
            const Event& e = events_[idx];
            const double span = e.time - prevTime;
            v = span > 0 ? prevValue * std::pow(e.value / prevValue, (t - prevTime) / span) : e.value;
        } else {
            v = prevValue;
        }
        out[i] = static_cast<float>(v);
    }
}

FilterType filterTypeFromName(const std::string& n) {
    if (n == "highpass") return FilterType::Highpass;
    if (n == "bandpass") return FilterType::Bandpass;
    if (n == "lowshelf") return FilterType::Lowshelf;
    if (n == "highshelf") return FilterType::Highshelf;
    if (n == "peaking") return FilterType::Peaking;
    if (n == "notch") return FilterType::Notch;
    if (n == "allpass") return FilterType::Allpass;
    return FilterType::Lowpass;
}

void Biquad::set(FilterType type, double freq, double q, double gainDb, double sr) {
    const double nyq = sr / 2.0;
    const double f = std::clamp(freq, 1.0, nyq * 0.999);
    const double w0 = 2.0 * kPi * f / sr;
    const double cw = std::cos(w0), sw = std::sin(w0);
    const double A = std::pow(10.0, gainDb / 40.0);
    double b0 = 1, b1 = 0, b2 = 0, a0 = 1, a1 = 0, a2 = 0;
    switch (type) {
    case FilterType::Lowpass: {
        const double alpha = sw / (2.0 * std::pow(10.0, q / 20.0));
        b0 = (1 - cw) / 2; b1 = 1 - cw; b2 = (1 - cw) / 2; a0 = 1 + alpha; a1 = -2 * cw; a2 = 1 - alpha;
        break;
    }
    case FilterType::Highpass: {
        const double alpha = sw / (2.0 * std::pow(10.0, q / 20.0));
        b0 = (1 + cw) / 2; b1 = -(1 + cw); b2 = (1 + cw) / 2; a0 = 1 + alpha; a1 = -2 * cw; a2 = 1 - alpha;
        break;
    }
    case FilterType::Bandpass: {
        const double alpha = sw / (2.0 * std::max(1e-4, q));
        b0 = alpha; b1 = 0; b2 = -alpha; a0 = 1 + alpha; a1 = -2 * cw; a2 = 1 - alpha;
        break;
    }
    case FilterType::Notch: {
        const double alpha = sw / (2.0 * std::max(1e-4, q));
        b0 = 1; b1 = -2 * cw; b2 = 1; a0 = 1 + alpha; a1 = -2 * cw; a2 = 1 - alpha;
        break;
    }
    case FilterType::Allpass: {
        const double alpha = sw / (2.0 * std::max(1e-4, q));
        b0 = 1 - alpha; b1 = -2 * cw; b2 = 1 + alpha; a0 = 1 + alpha; a1 = -2 * cw; a2 = 1 - alpha;
        break;
    }
    case FilterType::Peaking: {
        const double alpha = sw / (2.0 * std::max(1e-4, q));
        b0 = 1 + alpha * A; b1 = -2 * cw; b2 = 1 - alpha * A; a0 = 1 + alpha / A; a1 = -2 * cw; a2 = 1 - alpha / A;
        break;
    }
    case FilterType::Lowshelf: {
        const double alpha = sw / 2.0 * std::sqrt(2.0);
        const double s = 2 * std::sqrt(A) * alpha;
        b0 = A * ((A + 1) - (A - 1) * cw + s); b1 = 2 * A * ((A - 1) - (A + 1) * cw); b2 = A * ((A + 1) - (A - 1) * cw - s);
        a0 = (A + 1) + (A - 1) * cw + s; a1 = -2 * ((A - 1) + (A + 1) * cw); a2 = (A + 1) + (A - 1) * cw - s;
        break;
    }
    case FilterType::Highshelf: {
        const double alpha = sw / 2.0 * std::sqrt(2.0);
        const double s = 2 * std::sqrt(A) * alpha;
        b0 = A * ((A + 1) + (A - 1) * cw + s); b1 = -2 * A * ((A - 1) + (A + 1) * cw); b2 = A * ((A + 1) + (A - 1) * cw - s);
        a0 = (A + 1) - (A - 1) * cw + s; a1 = 2 * ((A - 1) - (A + 1) * cw); a2 = (A + 1) - (A - 1) * cw - s;
        break;
    }
    }
    b0_ = b0 / a0; b1_ = b1 / a0; b2_ = b2 / a0; a1_ = a1 / a0; a2_ = a2 / a0;
}

Wave waveFromName(const std::string& n) {
    if (n == "square") return Wave::Square;
    if (n == "sawtooth") return Wave::Sawtooth;
    if (n == "triangle") return Wave::Triangle;
    return Wave::Sine;
}

static double polyBlep(double t, double dt) {
    if (t < dt) {
        t /= dt;
        return t + t - t * t - 1.0;
    }
    if (t > 1.0 - dt) {
        t = (t - 1.0) / dt;
        return t * t + t + t + 1.0;
    }
    return 0.0;
}

float Oscillator::next(double freq, double sr) {
    constexpr double kNorm = 0.8483;
    double dt = (freq < 0 ? -freq : freq) / sr;
    if (dt > 0.5) dt = 0.5;
    double y = 0;
    switch (wave_) {
    case Wave::Sine:
        y = std::sin(2.0 * kPi * phase_);
        break;
    case Wave::Sawtooth: {
        double p = phase_ + 0.5;
        if (p >= 1.0) p -= 1.0;
        y = (2.0 * p - 1.0 - polyBlep(p, dt)) * kNorm;
        break;
    }
    case Wave::Square: {
        y = phase_ < 0.5 ? 1.0 : -1.0;
        y += polyBlep(phase_, dt);
        double p2 = phase_ + 0.5;
        if (p2 >= 1.0) p2 -= 1.0;
        y -= polyBlep(p2, dt);
        y *= kNorm;
        break;
    }
    case Wave::Triangle: {
        double p = phase_ + 0.25;
        if (p >= 1.0) p -= 1.0;
        y = 1.0 - 4.0 * std::fabs(p - 0.5);
        break;
    }
    }
    phase_ += freq / sr;
    if (phase_ >= 1.0 || phase_ < 0.0) phase_ -= std::floor(phase_);
    return static_cast<float>(y);
}

std::vector<float> softShaperCurve(double drive, size_t n) {
    std::vector<float> c(n);
    const double k = std::max(1.0, drive);
    for (size_t i = 0; i < n; ++i) {
        const double x = static_cast<double>(i) * 2.0 / static_cast<double>(n - 1) - 1.0;
        c[i] = static_cast<float>(std::clamp(std::tanh(x * k) / std::tanh(k), -1.0, 1.0));
    }
    return c;
}

float shape(const std::vector<float>& curve, float x) {
    const double n = static_cast<double>(curve.size() - 1);
    const double v = (std::clamp(static_cast<double>(x), -1.0, 1.0) + 1.0) * 0.5 * n;
    const size_t i = static_cast<size_t>(std::floor(v));
    if (i >= curve.size() - 1) return curve.back();
    const double f = v - static_cast<double>(i);
    return static_cast<float>(curve[i] * (1.0 - f) + curve[i + 1] * f);
}

StereoGains stereoPanner(double pan, bool monoInput) {
    pan = std::clamp(pan, -1.0, 1.0);
    if (monoInput) {
        const double x = (pan + 1.0) / 2.0;
        const float gl = static_cast<float>(std::cos(x * kPi / 2)), gr = static_cast<float>(std::sin(x * kPi / 2));
        return {gl, 0.0f, 0.0f, gr};
    }
    if (pan <= 0) {
        const double x = pan + 1.0;
        return {1.0f, static_cast<float>(std::cos(x * kPi / 2)), 0.0f, static_cast<float>(std::sin(x * kPi / 2))};
    }
    return {static_cast<float>(std::cos(pan * kPi / 2)), 0.0f, static_cast<float>(std::sin(pan * kPi / 2)), 1.0f};
}

std::vector<float> resampleSinc(const std::vector<float>& x, double fromRate, double toRate) {
    if (fromRate == toRate || x.empty()) return x;
    const double ratio = fromRate / toRate;
    const size_t outN = static_cast<size_t>(static_cast<double>(x.size()) / ratio);
    const double scale = (ratio > 1 ? 1 / ratio : 1.0) * 0.9;
    constexpr int kHalf = 16, kTaps = 2 * kHalf, kOffsets = 512;
    constexpr double kPi = 3.14159265358979323846;
    std::vector<double> table(static_cast<size_t>(kOffsets + 1) * kTaps);
    for (int o = 0; o <= kOffsets; ++o) {
        const double f = static_cast<double>(o) / kOffsets;
        for (int i = 0; i < kTaps; ++i) {
            const double d = static_cast<double>(i - kHalf + 1) - f;
            const double w = (d + kHalf) / kTaps;
            const double win = 0.42 - 0.5 * std::cos(2 * kPi * w) + 0.08 * std::cos(4 * kPi * w);
            const double ps = kPi * d;
            table[static_cast<size_t>(o) * kTaps + i] = win * (ps == 0 ? scale : std::sin(scale * ps) / ps);
        }
    }
    std::vector<float> y(outN);
    const long n = static_cast<long>(x.size());
    for (size_t j = 0; j < outN; ++j) {
        const double pos = static_cast<double>(j) * ratio;
        const long base = static_cast<long>(std::floor(pos));
        const double fo = (pos - static_cast<double>(base)) * kOffsets;
        const int o = std::min(kOffsets - 1, static_cast<int>(fo));
        const double t = fo - o;
        const double* k0 = &table[static_cast<size_t>(o) * kTaps];
        const double* k1 = k0 + kTaps;
        double a0 = 0, a1 = 0;
        const long first = base - kHalf + 1;
        if (first >= 0 && first + kTaps <= n) {
            const float* xp = &x[static_cast<size_t>(first)];
            for (int i = 0; i < kTaps; ++i) {
                a0 += xp[i] * k0[i];
                a1 += xp[i] * k1[i];
            }
        } else {
            for (int i = 0; i < kTaps; ++i) {
                const long k = first + i;
                if (k < 0 || k >= n) continue;
                a0 += x[static_cast<size_t>(k)] * k0[i];
                a1 += x[static_cast<size_t>(k)] * k1[i];
            }
        }
        y[j] = static_cast<float>(a0 + (a1 - a0) * t);
    }
    return y;
}

PeriodicTables::PeriodicTables(const std::vector<double>& re, const std::vector<double>& im, bool normalize, double sampleRate) {
    size_ = sampleRate <= 24000 ? 2048 : sampleRate <= 88200 ? 4096 : 16384;
    ranges_ = static_cast<int>(std::lround(3 * std::log2(static_cast<double>(size_))));
    lowest_ = sampleRate / static_cast<double>(size_);
    const size_t comps = std::max(re.size(), im.size());
    constexpr double kTwoPi = 6.28318530717958647692;
    std::vector<double> cs(size_), sn(size_);
    for (size_t k = 0; k < size_; ++k) {
        cs[k] = std::cos(kTwoPi * static_cast<double>(k) / static_cast<double>(size_));
        sn[k] = std::sin(kTwoPi * static_cast<double>(k) / static_cast<double>(size_));
    }
    double scale = 1;
    tables_.resize(static_cast<size_t>(ranges_));
    for (int r = 0; r < ranges_; ++r) {
        const double cull = std::pow(2.0, -r * 400.0 / 1200.0);
        const size_t partials = static_cast<size_t>(cull * static_cast<double>(size_ / 2));
        const size_t top = std::min(comps == 0 ? size_t(0) : comps - 1, partials);
        std::vector<double> t(size_, 0.0);
        for (size_t n = 1; n <= top; ++n) {
            const double a = n < re.size() ? re[n] : 0.0, b = n < im.size() ? im[n] : 0.0;
            if (a == 0 && b == 0) continue;
            size_t idx = 0;
            for (size_t k = 0; k < size_; ++k) {
                t[k] += a * cs[idx] + b * sn[idx];
                idx += n;
                if (idx >= size_) idx -= size_;
            }
        }
        if (r == 0 && normalize) {
            double mx = 0;
            for (double x : t) mx = std::max(mx, std::fabs(x));
            if (mx > 0) scale = 1.0 / mx;
        }
        auto& out = tables_[static_cast<size_t>(r)];
        out.resize(size_);
        for (size_t k = 0; k < size_; ++k) out[k] = static_cast<float>(t[k] * scale);
    }
}

float PeriodicTables::sample(double readIndex, double freq) const {
    const double f = std::fabs(freq);
    const double ratio = f > 0 ? f / lowest_ : 0.5;
    double range = 1 + std::log2(ratio) * 1200.0 / 400.0;
    range = std::clamp(range, 0.0, static_cast<double>(ranges_ - 1));
    const int r1 = static_cast<int>(range);
    const int r2 = r1 < ranges_ - 1 ? r1 + 1 : r1;
    const double tf = range - r1;
    const double n = static_cast<double>(size_);
    double ri = std::fmod(readIndex, n);
    if (ri < 0) ri += n;
    const size_t i0 = static_cast<size_t>(ri) % size_;
    const size_t i1 = (i0 + 1) % size_;
    const double fr = ri - std::floor(ri);
    const auto& hi = tables_[static_cast<size_t>(r1)];
    const auto& lo = tables_[static_cast<size_t>(r2)];
    const double sh = hi[i0] * (1 - fr) + hi[i1] * fr;
    const double sl = lo[i0] * (1 - fr) + lo[i1] * fr;
    return static_cast<float>((1 - tf) * sh + tf * sl);
}

}
