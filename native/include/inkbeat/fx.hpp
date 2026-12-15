#pragma once

#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "nlohmann/json.hpp"

namespace inkbeat {

struct FxSpec {
    std::string type;
    bool on = true;
    nlohmann::json params;
};

struct FxEnv {
    double sampleRate = 44100;
    double bpm = 120;
    uint64_t seed = 1;
    const std::map<std::string, std::vector<float>>* sidechains = nullptr;
    int tonic = 0;
    bool minor = false;
};

struct ChannelBuffer {
    std::vector<float>& l;
    std::vector<float>& r;
    std::vector<uint8_t>& stereo;
};

constexpr size_t kFxSegment = 4096;

struct FxBlock {
    float* l;
    float* r;
    uint8_t* stereo;
    size_t n;
    size_t frame0;
};

class FxProcessor {
public:
    virtual ~FxProcessor() = default;
    virtual void process(FxBlock& b) = 0;
    virtual bool marksStereo() const { return true; }
};

std::unique_ptr<FxProcessor> makeFx(const FxSpec& fx, const FxEnv& env);
bool fxSupported(const std::string& type);
bool applyFx(const FxSpec& fx, ChannelBuffer buf, const FxEnv& env);
void applyChain(const std::vector<FxSpec>& chain, ChannelBuffer buf, const FxEnv& env, std::vector<std::string>& bypassed);

std::vector<std::vector<float>> makeReverbIR(double sampleRate, double decay, double damping, double width, int model, uint64_t seed);
void convolveStereo(const std::vector<float>& inL, const std::vector<float>& inR, const std::vector<std::vector<float>>& ir, double sampleRate, std::vector<float>& outL, std::vector<float>& outR);
double convolverScale(const std::vector<std::vector<float>>& ir, double sampleRate);

}
