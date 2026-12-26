#include "inkbeat/paths.hpp"
#include "inkbeat/project.hpp"

#include <fstream>
#include <set>
#include <stdexcept>
#include <algorithm>

#include "nlohmann/json.hpp"

namespace inkbeat {

using json = nlohmann::json;

static json readJson(const std::filesystem::path& p) {
    std::ifstream f(p, std::ios::binary);
    if (!f) throw std::runtime_error("cannot open " + utf8FromPath(p));
    return json::parse(f);
}

static double num(const json& j, const char* key, double def) {
    if (!j.is_object()) return def;
    auto it = j.find(key);
    if (it == j.end() || it->is_null() || !it->is_number()) return def;
    return it->get<double>();
}

static std::string str(const json& j, const char* key, const std::string& def = "") {
    if (!j.is_object()) return def;
    auto it = j.find(key);
    if (it == j.end() || !it->is_string()) return def;
    return it->get<std::string>();
}

static Envelope envelope(const json& j, const Envelope& def) {
    Envelope e = def;
    e.a = num(j, "a", def.a);
    e.d = num(j, "d", def.d);
    e.s = num(j, "s", def.s);
    e.r = num(j, "r", def.r);
    return e;
}

static SynthSpec synthSpec(const json& p) {
    SynthSpec s;
    if (p.contains("osc") && p["osc"].is_array()) {
        for (const auto& o : p["osc"]) {
            OscSpec os;
            os.type = str(o, "type", "sawtooth");
            os.oct = num(o, "oct", 0);
            os.detune = num(o, "detune", 0);
            os.gain = num(o, "gain", 0);
            s.osc.push_back(os);
        }
    }
    s.unison = static_cast<int>(num(p, "unison", 1));
    s.spread = num(p, "spread", 0);
    s.hd = p.value("hd", false);
    s.sub = num(p, "sub", 0);
    s.noise = num(p, "noise", 0);
    if (p.contains("fm")) {
        s.fmRatio = num(p["fm"], "ratio", 1);
        s.fmIndex = num(p["fm"], "index", 0);
        s.fmDecay = num(p["fm"], "decay", 0.3);
        s.fmSustain = num(p["fm"], "sustain", 0);
    }
    if (p.contains("filter")) {
        const auto& f = p["filter"];
        s.filterType = str(f, "type", "lowpass");
        s.cutoff = num(f, "cutoff", 4000);
        s.q = num(f, "q", 0.8);
        s.filterEnv = num(f, "env", 0);
        s.keytrack = num(f, "keytrack", 0);
    }
    if (p.contains("amp")) s.amp = envelope(p["amp"], s.amp);
    if (p.contains("fenv")) s.fenv = envelope(p["fenv"], s.fenv);
    if (p.contains("pitchEnv")) {
        s.pitchSemi = num(p["pitchEnv"], "semi", 0);
        s.pitchDecay = num(p["pitchEnv"], "decay", 0.05);
    }
    s.drive = num(p, "drive", 0);
    s.gain = num(p, "gain", 0.3);
    if (s.gain == 0) s.gain = 0.3;
    return s;
}

static Instrument instrument(const json& inst, std::vector<std::string>& warnings, const std::string& trackId) {
    Instrument out;
    if (!inst.is_object()) {
        warnings.push_back(trackId + ": no instrument");
        return out;
    }
    const std::string type = str(inst, "type");
    if (type == "synth") {
        if (!inst.contains("params") || !inst["params"].is_object()) {
            warnings.push_back(trackId + ": synth preset without parameters");
            return out;
        }
        out.kind = InstrumentKind::Synth;
        out.label = str(inst, "preset", "synth");
        out.synth = synthSpec(inst["params"]);
        const json& sp = inst["params"];
        bool extra = sp.contains("wave") && sp["wave"].is_object() && sp["wave"].value("on", false);
        if (sp.contains("lfo") && sp["lfo"].is_array())
            for (const auto& l : sp["lfo"])
                if (l.is_object() && l.value("on", false) && num(l, "depth", 0) > 0) extra = true;
        if (extra) warnings.push_back(trackId + ": synth LFO and custom waveforms are not rendered natively yet");
    } else if (type == "multi") {
        out.kind = InstrumentKind::Multi;
        out.label = str(inst, "name", "multi");
        out.multi.drums = inst.value("drums", false);
        const json p = inst.value("params", json::object());
        out.multi.gain = num(p, "gain", 1);
        out.multi.attack = num(p, "attack", 1);
        out.multi.release = num(p, "release", 1);
        out.multi.vel = num(p, "vel", 0.7);
        out.multi.tune = num(p, "tune", 0);
        for (const auto& z : inst.value("zones", json::array())) {
            Zone zz;
            zz.file = str(z, "file");
            zz.path = str(z, "path");
            zz.lo = static_cast<int>(num(z, "lo", 0));
            zz.hi = static_cast<int>(num(z, "hi", 127));
            zz.vlo = static_cast<int>(num(z, "vlo", 0));
            zz.vhi = static_cast<int>(num(z, "vhi", 127));
            zz.seq = static_cast<int>(num(z, "seq", 0));
            zz.seqn = static_cast<int>(num(z, "seqn", 0));
            zz.root = num(z, "root", 60);
            zz.tune = num(z, "tune", 0);
            zz.fixed = z.value("fixed", false);
            zz.choke = z.value("choke", false);
            zz.gain = num(z, "gain", 1);
            zz.pan = num(z, "pan", 0);
            zz.a = num(z, "a", 0.002);
            zz.d = num(z, "d", 1);
            zz.s = num(z, "s", 1);
            zz.r = num(z, "r", 0.25);
            zz.h = num(z, "h", 0);
            if (z.contains("loop") && z["loop"].is_array() && z["loop"].size() == 2) {
                zz.loopStart = z["loop"][0].get<double>();
                zz.loopEnd = z["loop"][1].get<double>();
            }
            out.multi.zones.push_back(zz);
        }
    } else if (type == "drums") {
        out.kind = InstrumentKind::SynthDrums;
        out.kit = str(inst, "kit", "acoustic");
        out.label = "drums:" + out.kit;
        if (inst.contains("pads") && inst["pads"].is_object())
            for (auto it = inst["pads"].begin(); it != inst["pads"].end(); ++it) {
                DrumPad pad;
                pad.vol = num(*it, "vol", 1);
                pad.tune = num(*it, "tune", 0);
                pad.decay = num(*it, "decay", 1);
                pad.mute = it->value("mute", false);
                if (it->contains("sample") && (*it)["sample"].is_string() && !(*it)["sample"].get<std::string>().empty())
                    warnings.push_back(trackId + ": custom drum pad samples are rendered with the synthesized kit");
                out.pads[it.key()] = pad;
            }
        if (out.kit == "song") warnings.push_back(trackId + ": song drum kit is rendered with the synthesized acoustic kit");
    } else {
        warnings.push_back(trackId + ": instrument type '" + type + "' is not supported by the native renderer yet");
    }
    return out;
}

static std::vector<AutoPoint> points(const json& m, const char* key) {
    std::vector<AutoPoint> out;
    if (!m.contains("auto") || !m["auto"].is_object()) return out;
    const auto& a = m["auto"];
    if (!a.contains(key) || !a[key].is_array()) return out;
    for (const auto& p : a[key])
        if (p.is_array() && p.size() >= 2) out.push_back({p[0].get<double>(), p[1].get<double>()});
    return out;
}

static std::vector<FxSpec> fxList(const json& j) {
    std::vector<FxSpec> out;
    if (!j.is_object() || !j.contains("fx") || !j["fx"].is_array()) return out;
    for (const auto& f : j["fx"]) {
        if (!f.is_object()) continue;
        FxSpec s;
        s.type = str(f, "type");
        s.on = f.value("on", true);
        s.params = f.contains("params") && f["params"].is_object() ? f["params"] : json::object();
        out.push_back(std::move(s));
    }
    return out;
}

static void fxWarnings(const std::vector<FxSpec>& fx, std::vector<std::string>& warnings) {
    for (const auto& f : fx)
        if (f.on && !fxSupported(f.type)) warnings.push_back("effect '" + f.type + "' is bypassed by the native renderer");
}

static size_t countEffects(const json& j) {
    size_t n = 0;
    if (j.contains("fx") && j["fx"].is_array())
        for (const auto& f : j["fx"])
            if (f.value("on", true)) ++n;
    return n;
}

static VoiceParam voiceParam(const json& j, double def) {
    VoiceParam p;
    p.value = def;
    if (!j.is_object()) return p;
    if (j.contains("v") && j["v"].is_number()) p.value = j["v"].get<double>();
    for (const auto& e : j.value("ev", json::array())) {
        if (!e.is_array() || e.empty() || !e[0].is_string()) continue;
        const std::string k = e[0].get<std::string>();
        auto at = [&](size_t i) { return e.size() > i && e[i].is_number() ? e[i].get<double>() : 0.0; };
        if (k.empty()) continue;
        p.events.push_back({k[0], at(1), at(2), at(3)});
    }
    return p;
}

static Voice voiceFromJson(const json& v) {
    Voice out;
    for (const auto& n : v.value("nodes", json::array())) {
        VoiceNode vn;
        vn.type = str(n, "t");
        vn.wave = str(n, "wave", "sine");
        vn.filter = str(n, "type", "lowpass");
        vn.f = voiceParam(n.value("f", json()), vn.type == "osc" ? 440 : 350);
        vn.d = voiceParam(n.value("d", json()), 0);
        vn.q = voiceParam(n.value("q", json()), 1);
        vn.g = voiceParam(n.value("g", json()), vn.type == "bq" ? 0 : 1);
        vn.p = voiceParam(n.value("p", json()), 0);
        vn.rate = voiceParam(n.value("rate", json()), 1);
        vn.o = voiceParam(n.value("o", json()), 1);
        vn.pw = static_cast<int>(num(n, "pw", 0)) - 1;
        vn.start = num(n, "start", 0);
        vn.stop = num(n, "stop", 1e9);
        vn.off = num(n, "off", 0);
        vn.dur = n.contains("dur") && n["dur"].is_number() ? n["dur"].get<double>() : -1;
        vn.loop = n.value("loop", false);
        vn.loopStart = num(n, "ls", 0);
        vn.loopEnd = num(n, "le", 0);
        vn.curve = static_cast<int>(num(n, "curve", -1));
        if (n.contains("buf") && n["buf"].is_object()) {
            const json& b = n["buf"];
            vn.path = str(b, "path");
            vn.bufRate = num(b, "sr", 44100);
            vn.bufLen = static_cast<size_t>(num(b, "len", 0));
            vn.bufCh = static_cast<int>(num(b, "ch", 1));
            vn.noise = b.value("noise", true);
        }
        out.nodes.push_back(vn);
    }
    for (const auto& e : v.value("edges", json::array()))
        if (e.is_array() && e.size() >= 2 && e[0].is_number() && e[1].is_number())
            out.edges.push_back({e[0].get<int>(), e[1].get<int>(), e.size() >= 3 && e[2].is_string() ? e[2].get<std::string>() : std::string()});
    return out;
}

static Note noteFromJson(const json& n) {
    Note out{n[0].get<double>(), n[1].get<double>(), n[2].get<int>(), n[3].get<double>()};
    if (n.size() >= 5 && n[4].is_object() && n[4].contains("voice") && n[4]["voice"].is_number()) out.voice = n[4]["voice"].get<int>();
    if (n.size() >= 5 && n[4].is_object()) {
        for (const char* key : {"bend", "vib"}) {
            if (!n[4].contains(key) || !n[4][key].is_array()) continue;
            auto& dst = std::string(key) == "bend" ? out.bend : out.vib;
            for (const auto& pt : n[4][key])
                if (pt.is_array() && pt.size() >= 2 && pt[0].is_number() && pt[1].is_number()) dst.push_back({pt[0].get<double>(), pt[1].get<double>()});
        }
    }
    return out;
}

static Track trackFromJson(const json& m, const std::string& id, std::vector<std::string>& warnings) {
    Track t;
    t.id = id;
    t.name = str(m, "name", id);
    for (const auto& n : m.value("notes", json::array()))
        if (n.is_array() && n.size() >= 4)
            t.notes.push_back(noteFromJson(n));
    const std::string mode = str(m, "mode", "midi");
    if (mode != "audio" || (m.contains("inst") && m["inst"].is_object())) t.inst = instrument(m.value("inst", json()), warnings, id);
    if (mode == "audio") t.notes.clear();
    t.vol = num(m, "vol", 0);
    t.pan = num(m, "pan", 0);
    t.mute = m.value("mute", false);
    t.solo = m.value("solo", false);
    t.out = str(m, "out");
    if (m.contains("sends") && m["sends"].is_object())
        for (auto it = m["sends"].begin(); it != m["sends"].end(); ++it)
            if (it->is_number()) t.sends[it.key()] = it->get<double>();
    t.autoVol = points(m, "vol");
    t.autoPan = points(m, "pan");
    t.autoCut = points(m, "cut");
    t.effects = countEffects(m);
    t.fx = fxList(m);
    for (const auto& v : m.value("voices", json::array())) t.voices.push_back(voiceFromJson(v));
    for (const auto& w : m.value("waves", json::array())) {
        WaveSpec ws;
        if (w.is_array() && w.size() >= 2 && w[0].is_array() && w[1].is_array()) {
            ws.valid = true;
            for (const auto& x : w[0]) ws.re.push_back(x.is_number() ? x.get<double>() : 0.0);
            for (const auto& x : w[1]) ws.im.push_back(x.is_number() ? x.get<double>() : 0.0);
            ws.normalize = w.size() < 3 || !w[2].is_boolean() || w[2].get<bool>();
        }
        t.waves.push_back(std::move(ws));
    }
    for (const auto& c : m.value("curves", json::array())) {
        std::vector<float> cv;
        for (const auto& x : c) cv.push_back(x.get<float>());
        t.curves.push_back(std::move(cv));
    }
    if (t.voices.empty() && t.inst.kind == InstrumentKind::SynthDrums && t.inst.kit != "808" && t.inst.kit != "acoustic" && t.inst.kit != "song")
        warnings.push_back(id + ": drum kit '" + t.inst.kit + "' is rendered with the synthesized acoustic kit");
    if (!t.voices.empty()) {
        const std::string pre = id + ": ";
        warnings.erase(std::remove_if(warnings.begin(), warnings.end(), [&](const std::string& w) {
                           return w == pre + "custom drum pad samples are rendered with the synthesized kit" || w == pre + "song drum kit is rendered with the synthesized acoustic kit" ||
                                  w == pre + "synth LFO and custom waveforms are not rendered natively yet" || w == pre + "no instrument" ||
                                  (w.rfind(pre + "instrument type '", 0) == 0 && w.find("is not supported by the native renderer yet") != std::string::npos);
                       }),
                       warnings.end());
    }
    if (m.value("voice_failed", 0) > 0) warnings.push_back(id + ": some notes use sound nodes the native renderer cannot reproduce yet");
    if (m.contains("audio") && m["audio"].is_object()) {
        const json& a = m["audio"];
        t.audioPath = str(a, "path");
        for (const auto& c : a.value("clips", json::array()))
            if (c.is_object() && !c.value("mute", false))
                t.clips.push_back({num(c, "start", 0), num(c, "dur", 0), num(c, "src", 0), num(c, "gain", 0), num(c, "fi", 0), num(c, "fo", 0)});
        if (!t.clips.empty() && t.audioPath.empty()) warnings.push_back(id + ": audio clips without a source file");
    }
    fxWarnings(t.fx, warnings);
    t.modeGain = str(m, "mode", "midi") == "both" ? 0.7 : 1.0;
    if (m.value("has_mods", false) && t.inst.kind == InstrumentKind::SynthDrums) warnings.push_back(id + ": pitch bend and modulation are not rendered natively yet");
    return t;
}

Project loadPlan(const std::filesystem::path& planFile) {
    Project pr;
    const json plan = readJson(planFile);
    if (plan.value("format", "") != "inkbeat-render-plan") throw std::runtime_error("not an InkBeat render plan");
    pr.dir = plan.contains("project_dir") && plan["project_dir"].is_string() ? pathFromUtf8(plan["project_dir"].get<std::string>()) : planFile.parent_path();
    pr.period = num(plan, "period", 0.5);
    pr.beatsPerBar = static_cast<int>(num(plan, "bpb", 4));
    pr.fromBeat = num(plan, "from", 0);
    if (plan.contains("end") && plan["end"].is_number()) {
        pr.endBeat = plan["end"].get<double>();
        pr.hasEnd = true;
    }
    const json master = plan.value("master", json::object());
    pr.masterVol = num(master, "vol", 0);
    pr.masterEffects = countEffects(master);
    for (const auto& b : plan.value("buses", json::array())) {
        Bus bus;
        bus.id = str(b, "id");
        bus.vol = num(b, "vol", 0);
        bus.pan = num(b, "pan", 0);
        bus.mute = b.value("mute", false);
        bus.effects = countEffects(b);
        bus.fx = fxList(b);
        pr.buses.push_back(bus);
    }
    for (const auto& m : plan.value("tracks", json::array())) {
        Track t = trackFromJson(m, str(m, "id"), pr.warnings);
        if (!pr.hasEnd)
            for (const auto& n : t.notes) pr.endBeat = std::max(pr.endBeat, n.beat + n.length);
        pr.tracks.push_back(std::move(t));
    }
    pr.masterFx = fxList(master);
    fxWarnings(pr.masterFx, pr.warnings);
    for (size_t i = 0; i < pr.buses.size(); ++i) fxWarnings(pr.buses[i].fx, pr.warnings);
    pr.bpm = num(plan, "bpm", 60.0 / std::max(1e-6, pr.period));
    pr.tail = std::max(0.0, num(plan, "tail", 1));
    pr.bufferRate = std::max(0.0, num(plan, "buffer_rate", 0));
    pr.tonic = static_cast<int>(num(plan, "tonic", 0));
    pr.minor = str(plan, "mode", "major") == "minor";
    std::vector<std::string> uniq;
    for (const auto& w : pr.warnings)
        if (std::find(uniq.begin(), uniq.end(), w) == uniq.end()) uniq.push_back(w);
    pr.warnings = uniq;
    return pr;
}

Project loadProject(const std::filesystem::path& dir, const std::optional<std::filesystem::path>& mixOverride) {
    Project pr;
    pr.dir = dir;
    const json build = readJson(dir / "build.json");
    const json mix = readJson(mixOverride ? *mixOverride : dir / "mix.json");
    const json timing = build.value("timing", json::object());
    pr.period = num(timing, "period", 60.0 / num(timing, "bpm", 120));
    pr.beatsPerBar = static_cast<int>(num(timing, "bpb", 4));
    pr.endBeat = num(build, "end_beat", 0);
    const json master = mix.value("master", json::object());
    pr.masterVol = num(master, "vol", 0);
    pr.masterEffects = countEffects(master);
    for (const auto& b : mix.value("buses", json::array())) {
        Bus bus;
        bus.id = str(b, "id");
        bus.vol = num(b, "vol", 0);
        bus.pan = num(b, "pan", 0);
        bus.mute = b.value("mute", false);
        bus.effects = countEffects(b);
        pr.buses.push_back(bus);
    }
    const json tracksMix = mix.value("tracks", json::object());
    auto addTrack = [&](const std::string& id, const std::string& name, const json& notes, const json& bt = json::object()) {
        const json m = tracksMix.contains(id) ? tracksMix[id] : json::object();
        Track t;
        t.id = id;
        t.name = name;
        const json src = m.contains("notes") && m["notes"].is_array() ? m["notes"] : notes;
        for (const auto& n : src)
            if (n.is_array() && n.size() >= 4)
                t.notes.push_back(noteFromJson(n));
        const std::string mode = str(m, "mode", bt.empty() ? "midi" : "audio");
        if (mode != "audio" || (m.contains("inst") && m["inst"].is_object())) t.inst = instrument(m.value("inst", json()), pr.warnings, id);
        t.vol = num(m, "vol", 0);
        t.pan = num(m, "pan", 0);
        t.mute = m.value("mute", false);
        t.solo = m.value("solo", false);
        t.out = str(m, "out");
        if (m.contains("sends") && m["sends"].is_object())
            for (auto it = m["sends"].begin(); it != m["sends"].end(); ++it)
                if (it->is_number()) t.sends[it.key()] = it->get<double>();
        t.autoVol = points(m, "vol");
        t.autoPan = points(m, "pan");
        t.autoCut = points(m, "cut");
        t.effects = countEffects(m);
        t.modeGain = mode == "both" ? 0.7 : 1.0;
        if (mode == "audio") t.notes.clear();
        if (bt.value("has_audio", false) && (mode == "audio" || mode == "both")) {
            const std::string key = utf8FromPath(pathFromUtf8(str(m, "source", str(bt, "of", id))).filename());
            std::filesystem::path f = pr.dir / "versions" / pathFromUtf8(key + "_preview.wav");
            if (key.empty() || key[0] != 'v' || !std::filesystem::exists(f)) f = pr.dir / "preview" / pathFromUtf8(key + ".wav");
            if (std::filesystem::exists(f)) t.audioPath = utf8FromPath(f);
            for (const auto& c : m.value("clips", json::array()))
                if (c.is_object() && !c.value("mute", false)) {
                    t.clips.push_back({num(c, "start", 0), num(c, "dur", 0), num(c, "src", 0), num(c, "gain", 0), num(c, "fi", 0), num(c, "fo", 0)});
                    pr.endBeat = std::max(pr.endBeat, num(c, "start", 0) + num(c, "dur", 0) / pr.period);
                }
            if (!t.clips.empty() && t.audioPath.empty()) pr.warnings.push_back(id + ": audio clips without a source file");
        }
        for (const auto& n : t.notes) pr.endBeat = std::max(pr.endBeat, n.beat + n.length);
        pr.tracks.push_back(std::move(t));
    };
    for (const auto& t : build.value("tracks", json::array())) {
        const std::string id = str(t, "id");
        const json m = tracksMix.contains(id) ? tracksMix[id] : json::object();
        if (str(m, "mode", "audio") == "audio" && !t.value("has_audio", false)) continue;
        addTrack(id, str(t, "name", id), t.value("notes", json::array()), t);
    }
    for (const auto& g : mix.value("gens", json::array())) addTrack(str(g, "id"), str(g, "name", str(g, "id")), g.value("notes", json::array()));
    if (pr.masterEffects) pr.warnings.push_back("master effects are bypassed by the native renderer");
    for (const auto& t : pr.tracks)
        if (t.effects) {
            pr.warnings.push_back("track effects are bypassed by the native renderer");
            break;
        }
    return pr;
}

}
