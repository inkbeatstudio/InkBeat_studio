#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "inkbeat/project.hpp"
#include "inkbeat/wav.hpp"

namespace inkbeat {

struct RenderReport;

class SampleStore {
public:
    SampleStore(std::filesystem::path projectDir, std::filesystem::path libraryDir, double decodeRate);
    ~SampleStore();
    const AudioData* get(const Zone& z, RenderReport& report);
    void preload(const Zone& z);
    void refresh(const Project& project);
    bool matches(const std::filesystem::path& projectDir, const std::filesystem::path& libraryDir, double decodeRate) const;
    size_t loaded() const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

std::vector<Zone> zonesInOrder(const Project& project, double fromBeat);

struct RenderOptions {
    double sampleRate = 44100;
    double fromBeat = 0;
    std::optional<double> toBeat;
    std::vector<std::string> onlyTracks;
    std::filesystem::path libraryDir;
    uint64_t seed = 1;
    size_t threads = 0;
    std::shared_ptr<SampleStore> samples;
    bool freezeStems = false;
    std::function<bool(double)> progress;
    std::function<void(const std::string& kind, const std::string& id, const std::vector<float>& l, const std::vector<float>& r)> onStem;
    std::function<void(const std::string& id, const std::vector<uint8_t>& stereo)> onTrackStereo;
};

struct RenderReport {
    size_t notes = 0;
    size_t tracks = 0;
    size_t missingSamples = 0;
    size_t nonFinite = 0;
    double peak = 0;
    std::vector<std::string> warnings;
    bool cancelled = false;
};

AudioData renderProject(const Project& project, const RenderOptions& options, RenderReport& report);

class StreamEngine {
public:
    StreamEngine(const Project& project, const RenderOptions& options, RenderReport& report, const std::map<std::string, std::vector<uint8_t>>* stereoOverride = nullptr);
    ~StreamEngine();
    size_t totalFrames() const;
    size_t position() const;
    size_t rendered() const;
    double sampleRate() const;
    size_t render(float* l, float* r, size_t maxFrames);
    bool produce();
    size_t queued() const;
    size_t consume(float* l, float* r);
    void setTrackMix(const std::string& id, double volDb, double pan, bool mute, bool solo);
    void setMasterVol(double db);
    bool levelsAt(size_t frame, std::vector<std::pair<std::string, float>>& out, float& master) const;

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

}
