#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <optional>
#include <string>
#include <vector>

#include "inkbeat/project.hpp"
#include "inkbeat/wav.hpp"

namespace inkbeat {

struct RenderOptions {
    double sampleRate = 44100;
    double fromBeat = 0;
    std::optional<double> toBeat;
    std::vector<std::string> onlyTracks;
    std::filesystem::path libraryDir;
    uint64_t seed = 1;
    bool freezeStems = false;
    std::function<bool(double)> progress;
    std::function<void(const std::string& kind, const std::string& id, const std::vector<float>& l, const std::vector<float>& r)> onStem;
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

}
