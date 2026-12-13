#pragma once

#include <cmath>
#include <cstdint>
#include <string>
#include <vector>

namespace inkbeat {

constexpr double kPi = 3.14159265358979323846;

inline double dbToGain(double db) { return std::pow(10.0, db / 20.0); }
inline double mtof(double m) { return 440.0 * std::pow(2.0, (m - 69.0) / 12.0); }
inline float sanitize(float x) {
    if (!std::isfinite(x)) return 0.0f;
    if (std::fabs(x) < 1e-30f) return 0.0f;
    return x;
}

class Rng {
public:
    explicit Rng(uint64_t seed) : state_(seed ? seed : 0x9E3779B97F4A7C15ull) {}
    double uniform() {
        state_ ^= state_ << 13;
        state_ ^= state_ >> 7;
        state_ ^= state_ << 17;
        return (state_ >> 11) * (1.0 / 9007199254740992.0);
    }
    double bipolar() { return uniform() * 2.0 - 1.0; }

private:
    uint64_t state_;
};

class ParamTimeline {
public:
    enum class Kind { Set, Linear, Exponential, Target };
    struct Event {
        Kind kind;
        double time;
        double value;
        double tau;
    };

    explicit ParamTimeline(double initial) : initial_(initial) {}
    void setValueAtTime(double v, double t) { add({Kind::Set, t, v, 0}); }
    void linearRampToValueAtTime(double v, double t) { add({Kind::Linear, t, v, 0}); }
    void exponentialRampToValueAtTime(double v, double t) { add({Kind::Exponential, t, v, 0}); }
    void setTargetAtTime(double v, double t, double tau) { add({Kind::Target, t, v, tau}); }
    void cancelScheduledValues(double t);
    void render(double start, double sampleRate, size_t count, float* out) const;
    double valueAt(double t) const;
    const std::vector<Event>& events() const { return events_; }

private:
    void add(const Event& e);
    double initial_;
    std::vector<Event> events_;
};

enum class FilterType { Lowpass, Highpass, Bandpass, Lowshelf, Highshelf, Peaking, Notch, Allpass };

FilterType filterTypeFromName(const std::string& name);

class Biquad {
public:
    void set(FilterType type, double freq, double q, double gainDb, double sampleRate);
    float process(float x) {
        double y = b0_ * x + z1_;
        z1_ = b1_ * x - a1_ * y + z2_;
        z2_ = b2_ * x - a2_ * y;
        if (std::fabs(z1_) < 1e-25) z1_ = 0;
        if (std::fabs(z2_) < 1e-25) z2_ = 0;
        return static_cast<float>(y);
    }
    void reset() { z1_ = z2_ = 0; }

private:
    double b0_ = 1, b1_ = 0, b2_ = 0, a1_ = 0, a2_ = 0, z1_ = 0, z2_ = 0;
};

enum class Wave { Sine, Square, Sawtooth, Triangle };

Wave waveFromName(const std::string& name);

class Oscillator {
public:
    Oscillator(Wave w, double phase) : wave_(w), phase_(phase - std::floor(phase)) {}
    float next(double freq, double sampleRate);

private:
    Wave wave_;
    double phase_;
};

std::vector<float> softShaperCurve(double drive, size_t n = 2048);
float shape(const std::vector<float>& curve, float x);

struct StereoGains {
    float ll, lr, rl, rr;
};

StereoGains stereoPanner(double pan, bool monoInput);

std::vector<float> resampleSinc(const std::vector<float>& x, double fromRate, double toRate);

class PeriodicTables {
public:
    PeriodicTables(const std::vector<double>& re, const std::vector<double>& im, bool normalize, double sampleRate);
    size_t size() const { return size_; }
    float sample(double readIndex, double freq) const;

private:
    size_t size_ = 4096;
    int ranges_ = 36;
    double lowest_ = 10;
    std::vector<std::vector<float>> tables_;
};

}
