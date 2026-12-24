#pragma once

#include <filesystem>
#include <map>
#include <optional>
#include <string>
#include <utility>
#include <vector>

#include "inkbeat/fx.hpp"

namespace inkbeat {

struct Note {
    double beat;
    double length;
    int pitch;
    double velocity;
    std::vector<std::pair<double, double>> bend = {};
    std::vector<std::pair<double, double>> vib = {};
    int voice = -1;
};

struct VoiceEvent {
    char kind;
    double time, value, tau;
};

struct VoiceParam {
    double value = 0;
    std::vector<VoiceEvent> events;
};

struct VoiceNode {
    std::string type, wave, filter;
    VoiceParam f, d, q, g, p, o, rate;
    int pw = -1;
    double start = 0, stop = 1e9, off = 0, dur = -1, loopStart = 0, loopEnd = 0;
    bool loop = false;
    int curve = -1;
    std::string path;
    double bufRate = 44100;
    size_t bufLen = 0;
    int bufCh = 1;
    bool noise = true;
};

struct VoiceEdge {
    int from = 0, to = -1;
    std::string param;
};

struct Voice {
    std::vector<VoiceNode> nodes;
    std::vector<VoiceEdge> edges;
};

struct WaveSpec {
    bool valid = false;
    std::vector<double> re, im;
    bool normalize = true;
};

struct Envelope {
    double a = 0.005, d = 0.3, s = 0.7, r = 0.2;
};

struct OscSpec {
    std::string type = "sawtooth";
    double oct = 0;
    double detune = 0;
    double gain = 0.6;
};

struct SynthSpec {
    std::vector<OscSpec> osc;
    int unison = 1;
    double spread = 0;
    bool hd = false;
    double sub = 0;
    double noise = 0;
    double fmRatio = 1, fmIndex = 0, fmDecay = 0.3, fmSustain = 0;
    std::string filterType = "lowpass";
    double cutoff = 4000, q = 0.8, filterEnv = 0, keytrack = 0.3;
    Envelope amp{0.005, 0.3, 0.7, 0.2};
    Envelope fenv{0.005, 0.3, 0.3, 0.2};
    double pitchSemi = 0, pitchDecay = 0.05;
    double drive = 0;
    double gain = 0.3;
};

struct Zone {
    std::string file;
    std::string path;
    int lo = 0, hi = 127, vlo = 0, vhi = 127;
    double root = 60;
    double tune = 0;
    bool fixed = false;
    bool choke = false;
    double gain = 1;
    double pan = 0;
    double a = 0.002, d = 1, s = 1, r = 0.25, h = 0;
    double loopStart = 0, loopEnd = 0;
    int seq = 0, seqn = 0;
};

struct DrumPad {
    double vol = 1, tune = 0, decay = 1;
    bool mute = false;
};

struct MultiSpec {
    std::vector<Zone> zones;
    bool drums = false;
    double gain = 1, attack = 1, release = 1, vel = 0.7, tune = 0;
};

enum class InstrumentKind { Synth, Multi, SynthDrums, Unsupported };

struct Instrument {
    InstrumentKind kind = InstrumentKind::Unsupported;
    std::string label;
    SynthSpec synth;
    MultiSpec multi;
    std::string kit;
    std::map<std::string, DrumPad> pads;
};

struct AutoPoint {
    double beat;
    double value;
};

struct Clip {
    double start = 0, dur = 0, src = 0, gain = 0, fi = 0, fo = 0;
};

struct Track {
    std::string id;
    std::string name;
    std::vector<Note> notes;
    Instrument inst;
    double vol = 0, pan = 0;
    bool mute = false, solo = false;
    std::string out;
    std::map<std::string, double> sends;
    std::vector<AutoPoint> autoVol, autoPan, autoCut;
    double modeGain = 1;
    size_t effects = 0;
    std::vector<FxSpec> fx;
    std::string audioPath;
    std::vector<Clip> clips;
    std::vector<Voice> voices;
    std::vector<std::vector<float>> curves;
    std::vector<WaveSpec> waves;
};

struct Bus {
    std::string id;
    double vol = 0, pan = 0;
    bool mute = false;
    size_t effects = 0;
    std::vector<FxSpec> fx;
};

struct Project {
    std::filesystem::path dir;
    double period = 0.5;
    double endBeat = 0;
    double fromBeat = 0;
    bool hasEnd = false;
    int beatsPerBar = 4;
    double masterVol = 0;
    size_t masterEffects = 0;
    std::vector<FxSpec> masterFx;
    double bpm = 0;
    double tail = 1;
    double bufferRate = 0;
    int tonic = 0;
    bool minor = false;
    std::vector<Track> tracks;
    std::vector<Bus> buses;
    std::vector<std::string> warnings;
};

Project loadPlan(const std::filesystem::path& planFile);
Project loadProject(const std::filesystem::path& dir, const std::optional<std::filesystem::path>& mixOverride = std::nullopt);

}
