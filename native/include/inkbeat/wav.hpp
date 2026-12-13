#pragma once

#include <filesystem>
#include <vector>

namespace inkbeat {

struct AudioData {
    double sampleRate = 44100;
    std::vector<std::vector<float>> channels;
    size_t frames() const { return channels.empty() ? 0 : channels[0].size(); }
};

AudioData readWav(const std::filesystem::path& path);
void writeWavFloat(const std::filesystem::path& path, const AudioData& audio);

}
