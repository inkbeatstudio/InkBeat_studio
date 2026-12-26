#include "inkbeat/wav.hpp"
#include "inkbeat/paths.hpp"

#include <cstdint>
#include <cstring>
#include <fstream>
#include <stdexcept>

namespace inkbeat {

static uint32_t u32(const unsigned char* p) { return p[0] | (p[1] << 8) | (p[2] << 16) | (static_cast<uint32_t>(p[3]) << 24); }
static uint16_t u16(const unsigned char* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }

AudioData readWav(const std::filesystem::path& path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + utf8FromPath(path));
    std::vector<unsigned char> d((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (d.size() < 12 || std::memcmp(d.data(), "RIFF", 4) != 0 || std::memcmp(d.data() + 8, "WAVE", 4) != 0)
        throw std::runtime_error("not a WAV file: " + utf8FromPath(path));
    uint16_t format = 0, channels = 0, bits = 0;
    uint32_t rate = 0;
    const unsigned char* data = nullptr;
    size_t dataSize = 0;
    size_t pos = 12;
    while (pos + 8 <= d.size()) {
        const uint32_t size = u32(&d[pos + 4]);
        const unsigned char* body = &d[pos + 8];
        const size_t avail = std::min<size_t>(size, d.size() - pos - 8);
        if (std::memcmp(&d[pos], "fmt ", 4) == 0 && avail >= 16) {
            format = u16(body);
            channels = u16(body + 2);
            rate = u32(body + 4);
            bits = u16(body + 14);
            if (format == 0xFFFE && avail >= 26) format = u16(body + 24);
        } else if (std::memcmp(&d[pos], "data", 4) == 0) {
            data = body;
            dataSize = avail;
        }
        pos += 8 + size + (size & 1);
    }
    if (!data || !channels || !rate) throw std::runtime_error("unsupported WAV layout: " + utf8FromPath(path));
    const size_t bytes = bits / 8;
    if (!(format == 1 && (bits == 16 || bits == 24 || bits == 32)) && !(format == 3 && bits == 32))
        throw std::runtime_error("unsupported WAV encoding: " + utf8FromPath(path));
    const size_t frames = dataSize / (bytes * channels);
    AudioData out;
    out.sampleRate = rate;
    out.channels.assign(channels, std::vector<float>(frames));
    for (size_t i = 0; i < frames; ++i) {
        for (size_t c = 0; c < channels; ++c) {
            const unsigned char* s = data + (i * channels + c) * bytes;
            float v = 0;
            if (format == 3) {
                std::memcpy(&v, s, 4);
            } else if (bits == 16) {
                v = static_cast<int16_t>(u16(s)) / 32768.0f;
            } else if (bits == 24) {
                int32_t x = s[0] | (s[1] << 8) | (s[2] << 16);
                if (x & 0x800000) x |= ~0xFFFFFF;
                v = x / 8388608.0f;
            } else {
                v = static_cast<int32_t>(u32(s)) / 2147483648.0f;
            }
            out.channels[c][i] = v;
        }
    }
    return out;
}

static void put32(std::ofstream& f, uint32_t v) { f.write(reinterpret_cast<const char*>(&v), 4); }
static void put16(std::ofstream& f, uint16_t v) { f.write(reinterpret_cast<const char*>(&v), 2); }

void writeWavFloat(const std::filesystem::path& path, const AudioData& a) {
    const auto tmp = std::filesystem::path(path).concat(".part");
    {
        std::ofstream f(tmp, std::ios::binary);
        if (!f) throw std::runtime_error("cannot write " + utf8FromPath(path));
        const uint16_t ch = static_cast<uint16_t>(a.channels.size());
        const uint32_t frames = static_cast<uint32_t>(a.frames());
        const uint32_t dataSize = frames * ch * 4;
        f.write("RIFF", 4);
        put32(f, 36 + dataSize);
        f.write("WAVEfmt ", 8);
        put32(f, 16);
        put16(f, 3);
        put16(f, ch);
        put32(f, static_cast<uint32_t>(a.sampleRate));
        put32(f, static_cast<uint32_t>(a.sampleRate) * ch * 4);
        put16(f, ch * 4);
        put16(f, 32);
        f.write("data", 4);
        put32(f, dataSize);
        for (uint32_t i = 0; i < frames; ++i)
            for (uint16_t c = 0; c < ch; ++c) f.write(reinterpret_cast<const char*>(&a.channels[c][i]), 4);
        if (!f) throw std::runtime_error("write failed " + utf8FromPath(path));
    }
    std::filesystem::rename(tmp, path);
}

}
