#include <algorithm>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <map>
#include <functional>
#include <chrono>
#include <iostream>
#include <string>
#include <thread>
#include <vector>

#include "inkbeat/dsp.hpp"
#include "inkbeat/fx.hpp"
#include "inkbeat/paths.hpp"
#include "inkbeat/render.hpp"
#include "nlohmann/json.hpp"

using namespace inkbeat;
namespace fs = std::filesystem;
using json = nlohmann::json;

static int failures = 0;
static int checks = 0;

#define CHECK(cond)                                                                 \
    do {                                                                            \
        ++checks;                                                                   \
        if (!(cond)) {                                                              \
            ++failures;                                                             \
            std::cerr << __FILE__ << ":" << __LINE__ << " failed: " #cond "\n";     \
        }                                                                           \
    } while (0)

static bool near(double a, double b, double tol) { return std::fabs(a - b) <= tol; }

static double rms(const std::vector<float>& x, size_t a = 0, size_t b = 0) {
    if (!b) b = x.size();
    double s = 0;
    for (size_t i = a; i < b; ++i) s += static_cast<double>(x[i]) * x[i];
    return std::sqrt(s / std::max<size_t>(1, b - a));
}

static double pitchHz(const std::vector<float>& x, double sr, size_t a, size_t b) {
    size_t crossings = 0;
    size_t first = 0, last = 0;
    for (size_t i = a + 1; i < b; ++i)
        if (x[i - 1] <= 0 && x[i] > 0) {
            if (!crossings) first = i;
            last = i;
            ++crossings;
        }
    if (crossings < 2) return 0;
    return (crossings - 1) * sr / static_cast<double>(last - first);
}

static void testTimeline() {
    ParamTimeline p(0);
    p.setValueAtTime(0, 0);
    p.linearRampToValueAtTime(1, 1);
    CHECK(near(p.valueAt(0.5), 0.5, 1e-6));
    CHECK(near(p.valueAt(2), 1, 1e-6));
    ParamTimeline t(1);
    t.setTargetAtTime(0, 0, 0.1);
    CHECK(near(t.valueAt(0.1), std::exp(-1.0), 1e-5));
    ParamTimeline e(1);
    e.setValueAtTime(1, 0);
    e.exponentialRampToValueAtTime(0.01, 1);
    CHECK(near(e.valueAt(0.5), 0.1, 1e-5));
    ParamTimeline c(0);
    c.setValueAtTime(0, 0);
    c.linearRampToValueAtTime(1, 1);
    c.cancelScheduledValues(0.5);
    CHECK(near(c.valueAt(0.75), 0, 1e-9));
}

static void testFilterAndOsc() {
    const double sr = 48000;
    Biquad lp;
    lp.set(FilterType::Lowpass, 500, 0, 0, sr);
    Oscillator lo(Wave::Sine, 0), hi(Wave::Sine, 0);
    std::vector<float> a(48000), b(48000);
    Biquad lp2 = lp;
    for (size_t i = 0; i < a.size(); ++i) {
        a[i] = lp.process(lo.next(100, sr));
        b[i] = lp2.process(hi.next(8000, sr));
    }
    CHECK(rms(a, 4800) > 0.6);
    CHECK(rms(b, 4800) < 0.01);
    for (Wave w : {Wave::Sine, Wave::Sawtooth, Wave::Square, Wave::Triangle}) {
        Oscillator o(w, 0);
        std::vector<float> x(48000);
        float peak = 0;
        for (auto& v : x) {
            v = o.next(220, sr);
            peak = std::max(peak, std::fabs(v));
        }
        CHECK(near(pitchHz(x, sr, 0, x.size()), 220, 1.5));
        CHECK(peak <= 1.2f);
    }
    const auto m = stereoPanner(0, true);
    CHECK(near(m.ll, std::sqrt(0.5), 1e-6) && near(m.rr, std::sqrt(0.5), 1e-6));
    const auto s = stereoPanner(0, false);
    CHECK(near(s.ll, 1, 1e-6) && near(s.rr, 1, 1e-6) && near(s.lr, 0, 1e-6));
    const auto hard = stereoPanner(1, true);
    CHECK(near(hard.ll, 0, 1e-6) && near(hard.rr, 1, 1e-6));
    const auto curve = softShaperCurve(4);
    CHECK(near(shape(curve, 1.0f), 1.0, 1e-6));
    CHECK(near(shape(curve, 0.0f), 0.0, 1e-3));
}

static fs::path tmpDir() {
    const fs::path d = fs::temp_directory_path() / ("inkbeat_native_test_" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    fs::create_directories(d / "samples");
    return d;
}

static json synthInst() {
    return {{"type", "synth"},
            {"params",
             {{"osc", json::array({{{"type", "sawtooth"}, {"oct", 0}, {"detune", 0}, {"gain", 0.6}}})},
              {"unison", 1},
              {"spread", 0},
              {"sub", 0},
              {"noise", 0},
              {"fm", {{"ratio", 1}, {"index", 0}, {"decay", 0.3}, {"sustain", 0}}},
              {"filter", {{"type", "lowpass"}, {"cutoff", 4000}, {"q", 0.8}, {"env", 0}, {"keytrack", 0.3}}},
              {"amp", {{"a", 0.005}, {"d", 0.3}, {"s", 0.7}, {"r", 0.2}}},
              {"fenv", {{"a", 0.005}, {"d", 0.3}, {"s", 0.3}, {"r", 0.2}}},
              {"pitchEnv", {{"semi", 0}, {"decay", 0.05}}},
              {"drive", 0},
              {"gain", 0.3}}}};
}

static fs::path writePlan(const fs::path& dir, const json& tracks, const json& buses = json::array(), double end = 8) {
    json plan = {{"format", "inkbeat-render-plan"},
                 {"version", 1},
                 {"project_dir", utf8FromPath(dir)},
                 {"period", 0.5},
                 {"bpb", 4},
                 {"from", 0},
                 {"end", end},
                 {"master", {{"vol", 0}, {"fx", json::array()}}},
                 {"buses", buses},
                 {"tracks", tracks}};
    const fs::path p = dir / "plan.json";
    std::ofstream(p) << plan.dump();
    return p;
}

static AudioData render(const fs::path& plan, RenderReport& rep, uint64_t seed = 1) {
    RenderOptions o;
    o.sampleRate = 44100;
    o.seed = seed;
    return renderProject(loadPlan(plan), o, rep);
}

static void testSynthRender(const fs::path& dir) {
    json tr = {{"id", "lead"}, {"inst", synthInst()}, {"vol", 0}, {"pan", 0}, {"notes", json::array({json::array({0, 2, 69, 100})})}};
    const auto plan = writePlan(dir, json::array({tr}), json::array(), 4);
    RenderReport rep;
    const AudioData a = render(plan, rep);
    CHECK(a.channels.size() == 2);
    CHECK(near(a.frames() / a.sampleRate, 3.0, 0.01));
    CHECK(rep.notes == 1 && rep.nonFinite == 0);
    CHECK(rep.peak > 0.05 && rep.peak < 1.0);
    const size_t s = static_cast<size_t>(0.3 * 44100), e = static_cast<size_t>(0.9 * 44100);
    CHECK(near(pitchHz(a.channels[0], 44100, s, e), 440, 4));
    CHECK(rms(a.channels[0], static_cast<size_t>(2.2 * 44100), a.frames()) < 1e-3);
    const double expected = 0.6 * 0.3 * (0.3 + 0.7 * 100 / 127.0) * 0.7 * std::sqrt(0.5);
    const double measured = rms(a.channels[0], s, e) * std::sqrt(3.0) / 0.8483;
    CHECK(near(measured / expected, 1.0, 0.1));
    RenderReport rep2;
    const AudioData b = render(plan, rep2);
    CHECK(a.channels[0] == b.channels[0] && a.channels[1] == b.channels[1]);
}

static void testMixRules(const fs::path& dir) {
    json a = {{"id", "a"}, {"inst", synthInst()}, {"vol", 0}, {"pan", -1}, {"notes", json::array({json::array({0, 1, 60, 100})})}};
    json b = a;
    b["id"] = "b";
    b["pan"] = 1;
    b["mute"] = true;
    RenderReport rep;
    auto out = render(writePlan(dir, json::array({a, b}), json::array(), 4), rep);
    CHECK(rep.tracks == 1);
    CHECK(rms(out.channels[0]) > 0.01 && rms(out.channels[1]) < 1e-6);
    b["mute"] = false;
    b["solo"] = true;
    RenderReport rep2;
    out = render(writePlan(dir, json::array({a, b}), json::array(), 4), rep2);
    CHECK(rep2.tracks == 1);
    CHECK(rms(out.channels[1]) > 0.01 && rms(out.channels[0]) < 1e-6);
    json c = a;
    c["pan"] = 0;
    c["vol"] = -6;
    json c2 = c;
    c2["vol"] = 0;
    RenderReport r3, r4;
    const auto q = render(writePlan(dir, json::array({c}), json::array(), 4), r3);
    const auto w = render(writePlan(dir, json::array({c2}), json::array(), 4), r4);
    CHECK(near(rms(q.channels[0]) / rms(w.channels[0]), dbToGain(-6), 0.01));
    json bus = {{"id", "verb"}, {"vol", 0}, {"pan", 0}, {"fx", json::array()}};
    json s = c2;
    s["sends"] = {{"verb", 0}};
    RenderReport r5;
    const auto sent = render(writePlan(dir, json::array({s}), json::array({bus}), 4), r5);
    CHECK(near(rms(sent.channels[0]) / rms(w.channels[0]), 2.0, 0.02));
    json routed = c2;
    routed["out"] = "verb";
    json mutedBus = bus;
    mutedBus["mute"] = true;
    RenderReport r6;
    const auto fallback = render(writePlan(dir, json::array({routed}), json::array({mutedBus}), 4), r6);
    CHECK(near(rms(fallback.channels[0]) / rms(w.channels[0]), 1.0, 0.01));
    json au = c2;
    au["auto"] = {{"vol", json::array({json::array({0, -40}), json::array({4, 0})})}};
    RenderReport r7;
    const auto ramp = render(writePlan(dir, json::array({au}), json::array(), 4), r7);
    CHECK(rms(ramp.channels[0], 4410, 8820) < rms(w.channels[0], 4410, 8820) * 0.2);
}

static void testDrums(const fs::path& dir) {
    json notes = json::array();
    for (int i = 0; i < 8; ++i) notes.push_back(json::array({i * 0.5, 0.25, i % 2 ? 42 : 36, 110}));
    for (const char* kit : {"808", "acoustic"}) {
        json tr = {{"id", "dr"}, {"inst", {{"type", "drums"}, {"kit", kit}}}, {"notes", notes}};
        RenderReport rep;
        const auto a = render(writePlan(dir, json::array({tr}), json::array(), 4), rep);
        CHECK(rep.notes == 8 && rep.nonFinite == 0);
        CHECK(rep.peak > 0.1 && rep.peak < 2.0);
    }
    json tr = {{"id", "dr"}, {"inst", {{"type", "drums"}, {"kit", "808"}, {"pads", {{"kick", {{"mute", true}}}, {"hat", {{"mute", true}}}}}}}, {"notes", notes}};
    RenderReport rep;
    const auto a = render(writePlan(dir, json::array({tr}), json::array(), 4), rep);
    CHECK(rep.peak < 1e-6);
}

static void writeSine(const fs::path& p, double hz, double sec, double sr) {
    AudioData a;
    a.sampleRate = sr;
    a.channels.assign(1, std::vector<float>(static_cast<size_t>(sec * sr)));
    for (size_t i = 0; i < a.frames(); ++i) a.channels[0][i] = static_cast<float>(0.5 * std::sin(2 * kPi * hz * i / sr));
    writeWavFloat(p, a);
}

static void testMulti(const fs::path& dir) {
    writeSine(dir / "samples" / "tone.wav", 261.6256, 2.0, 48000);
    const AudioData back = readWav(dir / "samples" / "tone.wav");
    CHECK(back.sampleRate == 48000 && back.frames() == 96000);
    json inst = {{"type", "multi"},
                 {"params", {{"gain", 1}, {"vel", 0.7}}},
                 {"zones", json::array({{{"file", "tone.wav"}, {"lo", 0}, {"hi", 127}, {"root", 60}, {"s", 1}, {"r", 0.2}},
                                        {{"file", "missing.wav"}, {"lo", 0}, {"hi", 127}, {"root", 60}}})}};
    json tr = {{"id", "keys"}, {"inst", inst}, {"notes", json::array({json::array({0, 2, 72, 120})})}};
    RenderReport rep;
    const auto a = render(writePlan(dir, json::array({tr}), json::array(), 4), rep);
    CHECK(rep.missingSamples >= 1);
    CHECK(near(pitchHz(a.channels[0], 44100, 4410, 30000), 523.25, 6));
    CHECK(rep.nonFinite == 0 && rep.peak > 0.05);

    AudioData up = back;
    for (auto& ch : up.channels) ch = resampleSinc(ch, 48000, 44100);
    up.sampleRate = 44100;
    writeWavFloat(dir / "samples" / "tone441.wav", up);
    json inst2 = inst;
    inst2["zones"] = json::array({{{"file", "tone441.wav"}, {"lo", 0}, {"hi", 127}, {"root", 60}, {"s", 1}, {"r", 0.2}}});
    json tr2 = {{"id", "keys"}, {"inst", inst2}, {"notes", json::array({json::array({0, 2, 72, 120})})}};
    RenderReport r1, r2;
    const auto pre = render(writePlan(dir, json::array({tr2}), json::array(), 4), r1);
    json plan = json::parse(std::ifstream(writePlan(dir, json::array({tr}), json::array(), 4)));
    plan["tracks"][0]["inst"]["zones"] = json::array({inst["zones"][0]});
    plan["buffer_rate"] = 44100;
    std::ofstream(dir / "plan_rate.json") << plan.dump();
    const auto dec = render(dir / "plan_rate.json", r2);
    CHECK(pre.frames() == dec.frames() && std::equal(pre.channels[0].begin(), pre.channels[0].end(), dec.channels[0].begin()));
}

static void testUnsupported(const fs::path& dir) {
    json tr = {{"id", "x"}, {"inst", {{"type", "sampler"}}}, {"notes", json::array({json::array({0, 1, 60, 100})})}};
    RenderReport rep;
    render(writePlan(dir, json::array({tr}), json::array(), 4), rep);
    CHECK(rep.tracks == 0);
    CHECK(!rep.warnings.empty());
}

static ChannelBuffer cbuf(std::vector<float>& l, std::vector<float>& r, std::vector<uint8_t>& st) { return ChannelBuffer{l, r, st}; }

static void testFx() {
    const double sr = 44100;
    const auto ir = makeReverbIR(sr, 1.8, 0.5, 1, 1, 7);
    CHECK(ir.size() == 2 && ir[0].size() == 111132);
    double s = 0;
    for (int i = 0; i < 1000; ++i) s += ir[0][i];
    CHECK(near(s, -9.307467054, 1e-4));
    CHECK(near(ir[0][5000], -0.3291637897, 1e-6));
    CHECK(near(ir[1][20000], -0.02774983644, 1e-6));
    std::vector<std::vector<float>> imp(2, std::vector<float>(1000, 0.0f));
    imp[0][0] = 1;
    imp[1][0] = 0.5f;
    CHECK(near(convolverScale(imp, sr), 0.05035700649, 1e-6));

    const size_t n = 44100;
    std::vector<float> l(n), r(n);
    std::vector<uint8_t> st(n / 128 + 1, 0);
    Oscillator o(Wave::Sine, 0);
    for (size_t i = 0; i < n; ++i) l[i] = r[i] = o.next(1000, sr) * 0.5f;
    FxSpec eq{"eq", true, {{"out", 0}, {"bands", {{{"type", "peaking"}, {"f", 1000}, {"g", 6}, {"q", 1}, {"on", true}}}}}};
    const double before = rms(l, 4410);
    CHECK(applyFx(eq, cbuf(l, r, st), FxEnv{sr, 120, 1}));
    CHECK(near(rms(l, 4410) / before, dbToGain(6), 0.01));
    CHECK(st[10] == 0);

    std::vector<float> dl(n, 0.0f), dr(n, 0.0f);
    std::vector<uint8_t> ds(n / 128 + 1, 0);
    dl[100] = dr[100] = 1;
    FxSpec delay{"delay", true, {{"sync", false}, {"ms", 250}, {"feedback", 0}, {"pingpong", true}, {"hp", 20}, {"lp", 20000}, {"mix", 1}}};
    CHECK(applyFx(delay, cbuf(dl, dr, ds), FxEnv{sr, 120, 1}));
    size_t pk = 0;
    for (size_t i = 0; i < n; ++i)
        if (std::fabs(dl[i]) > std::fabs(dl[pk])) pk = i;
    CHECK(pk >= 100 + 11025 - 3 && pk <= 100 + 11025 + 3);
    size_t pr = 0;
    for (size_t i = 0; i < n; ++i)
        if (std::fabs(dr[i]) > std::fabs(dr[pr])) pr = i;
    CHECK(pr >= 100 + 22050 - 4 && pr <= 100 + 22050 + 4);
    CHECK(ds[0] == 1 && ds.back() == 1);

    std::vector<float> xl(n, 0.0f), xr(n, 0.0f);
    std::vector<uint8_t> xs(n / 128 + 1, 0);
    xl[1000] = xr[1000] = 0.01f;
    FxSpec drive{"drive", true, {{"type", "hard"}, {"drive", 0}, {"tone", 20000}, {"output", 0}, {"mix", 1}}};
    CHECK(applyFx(drive, cbuf(xl, xr, xs), FxEnv{sr, 120, 1}));
    size_t pd = 0;
    for (size_t i = 0; i < n; ++i)
        if (std::fabs(xl[i]) > std::fabs(xl[pd])) pd = i;
    CHECK(pd >= 1000 + 192 && pd <= 1000 + 194);
    {
        std::vector<float> cl(n, 0.0f), cr(n, 0.0f);
        std::vector<uint8_t> cs(n / 128 + 1, 0);
        cl[2000] = cr[2000] = 0.001f;
        FxSpec comp{"comp", true, {{"threshold", -20}, {"ratio", 4}, {"knee", 0}, {"attack", 5}, {"release", 100}, {"makeup", 0}}};
        CHECK(applyFx(comp, cbuf(cl, cr, cs), FxEnv{sr, 120, 1}));
        size_t pc = 0;
        for (size_t i = 0; i < n; ++i)
            if (std::fabs(cl[i]) > std::fabs(cl[pc])) pc = i;
        CHECK(pc == 2000 + 264);
        CHECK(cs[0] == 1);
        std::vector<float> ll(n), lr(n);
        std::vector<uint8_t> ls(n / 128 + 1, 0);
        Oscillator so(Wave::Sine, 0);
        for (size_t i = 0; i < n; ++i) ll[i] = lr[i] = so.next(200, sr) * 0.9f;
        FxSpec lim{"limiter", true, {{"gain", 12}, {"ceiling", -1}, {"release", 80}}};
        CHECK(applyFx(lim, cbuf(ll, lr, ls), FxEnv{sr, 120, 1}));
        float pk2 = 0;
        for (size_t i = n / 2; i < n - 64; ++i) pk2 = std::max(pk2, std::fabs(ll[i]));
        CHECK(pk2 < dbToGain(0.5) && pk2 > dbToGain(-6));
    }
    {
        std::vector<float> bl(n, 0.5f), br(n, 0.5f);
        std::vector<uint8_t> bs(n / 128 + 1, 0);
        std::map<std::string, std::vector<float>> sc;
        sc["kick"] = std::vector<float>(n, 0.0f);
        for (size_t i = 22050; i < 22050 + 2000; ++i) sc["kick"][i] = 0.9f;
        FxSpec duck{"duck", true, {{"source", "kick"}, {"depth", 6}, {"threshold", -30}, {"attack", 2}, {"release", 100}, {"low", false}}};
        FxEnv env{sr, 120, 1, &sc};
        CHECK(applyFx(duck, cbuf(bl, br, bs), env));
        CHECK(near(bl[10000], 0.5, 1e-4));
        CHECK(near(bl[22050 + 1500], 0.5 * dbToGain(-6), 0.01));
        std::vector<float> sl(n, 0.4f), sr2(n, 0.0f);
        std::vector<uint8_t> ss(n / 128 + 1, 1);
        FxSpec mono{"stereo", true, {{"width", 0}, {"pan", 0}, {"gain", 0}}};
        CHECK(applyFx(mono, cbuf(sl, sr2, ss), FxEnv{sr, 120, 1}));
        CHECK(near(sl[100], 0.2, 1e-6) && near(sr2[100], 0.2, 1e-6));
    }
    FxSpec unknown{"xyz", true, nlohmann::json::object()};
    CHECK(!applyFx(unknown, cbuf(xl, xr, xs), FxEnv{sr, 120, 1}));
    CHECK(fxSupported("reverb") && fxSupported("chorus") && fxSupported("tune") && fxSupported("harm") && !fxSupported("xyz"));
    {
        const size_t n = static_cast<size_t>(sr * 2);
        std::vector<float> tl(n), tr(n);
        std::vector<uint8_t> ts(n / 128 + 1, 0);
        for (size_t i = 0; i < n; ++i) tl[i] = tr[i] = static_cast<float>(0.5 * std::sin(2 * 3.14159265358979 * 452.0 * i / sr));
        FxSpec tune{"tune", true, {{"key", "auto"}, {"scale", "chromatic"}, {"speed", 0}, {"amount", 1}, {"human", 0}, {"shift", 0}, {"mix", 1}}};
        CHECK(applyFx(tune, cbuf(tl, tr, ts), FxEnv{sr, 120, 1, nullptr, 9, false}));
        CHECK(near(pitchHz(tl, sr, n / 2, n - 1000), 440, 4));
        FxSpec up{"tune", true, {{"key", "auto"}, {"scale", "chromatic"}, {"speed", 0}, {"amount", 0}, {"human", 0}, {"shift", 12}, {"mix", 1}}};
        for (size_t i = 0; i < n; ++i) tl[i] = tr[i] = static_cast<float>(0.5 * std::sin(2 * 3.14159265358979 * 220.0 * i / sr));
        CHECK(applyFx(up, cbuf(tl, tr, ts), FxEnv{sr, 120, 1, nullptr, 9, false}));
        CHECK(near(pitchHz(tl, sr, n / 2, n - 1000), 440, 4));
    }
}

static void testMods(const fs::path& dir) {
    json md = {{"bend", json::array({json::array({0, 1200}), json::array({2, 1200})})}};
    json tr = {{"id", "lead"}, {"inst", synthInst()}, {"vol", 0}, {"pan", 0}, {"has_mods", true}, {"notes", json::array({json::array({0, 2, 69, 100, md})})}};
    RenderReport rep;
    const AudioData a = render(writePlan(dir, json::array({tr}), json::array(), 4), rep);
    CHECK(rep.warnings.empty());
    CHECK(near(pitchHz(a.channels[0], 44100, static_cast<size_t>(0.3 * 44100), static_cast<size_t>(0.9 * 44100)), 880, 8));
    json vb = {{"vib", json::array({json::array({0, 0}), json::array({1, 50})})}};
    tr["notes"] = json::array({json::array({0, 2, 69, 100, vb})});
    RenderReport rep2;
    const AudioData b = render(writePlan(dir, json::array({tr}), json::array(), 4), rep2);
    tr["notes"] = json::array({json::array({0, 2, 69, 100})});
    RenderReport rep3;
    const AudioData c = render(writePlan(dir, json::array({tr}), json::array(), 4), rep3);
    double early = 0, late = 0;
    for (size_t i = 0; i < 4410; ++i) early = std::max(early, static_cast<double>(std::fabs(b.channels[0][i] - c.channels[0][i])));
    for (size_t i = 35000; i < 40000; ++i) late = std::max(late, static_cast<double>(std::fabs(b.channels[0][i] - c.channels[0][i])));
    CHECK(early < late && late > 0.01);
}

static void testVoices(const fs::path& dir) {
    json osc = {{"t", "osc"}, {"wave", "sine"}, {"f", {{"v", 440}, {"ev", json::array()}}}, {"start", 0}, {"stop", 0.5}};
    json gain = {{"t", "g"}, {"g", {{"v", 0.5}, {"ev", json::array()}}}};
    json pan = {{"t", "pan"}, {"p", {{"v", 1}, {"ev", json::array()}}}};
    json voice = {{"nodes", json::array({osc, gain, pan})}, {"edges", json::array({json::array({0, 1}), json::array({1, 2}), json::array({2, -1})})}};
    json tr = {{"id", "d"}, {"inst", {{"type", "drums"}, {"kit", "trap"}, {"pads", json::object()}}}, {"vol", 0}, {"pan", 0}, {"voices", json::array({voice})},
               {"notes", json::array({json::array({1, 0.25, 36, 100, {{"voice", 0}}})})}};
    RenderReport rep;
    const AudioData a = render(writePlan(dir, json::array({tr}), json::array(), 4), rep);
    CHECK(rep.warnings.empty());
    const size_t s = static_cast<size_t>(0.55 * 44100), e = static_cast<size_t>(0.95 * 44100);
    CHECK(rms(a.channels[0], 0, s - 2000) < 1e-6);
    CHECK(near(rms(a.channels[1], s, e), 0.5 / std::sqrt(2.0), 0.01));
    CHECK(rms(a.channels[0], s, e) < 1e-4);
    CHECK(near(pitchHz(a.channels[1], 44100, s, e), 440, 3));
    CHECK(rms(a.channels[1], static_cast<size_t>(1.05 * 44100), a.frames()) < 1e-4);
    PeriodicTables pt({0, 0, 0}, {0, 2, 1}, true, 44100);
    double mx = 0;
    for (size_t k = 0; k < pt.size(); ++k) mx = std::max(mx, static_cast<double>(std::fabs(pt.sample(static_cast<double>(k), 100))));
    CHECK(near(mx, 1.0, 1e-3));
    CHECK(std::fabs(pt.sample(512, 15000) - pt.sample(512, 100)) > 0.05);
    json w = {{"t", "osc"}, {"wave", "custom"}, {"pw", 1}, {"f", {{"v", 220}, {"ev", json::array()}}}, {"start", 0}, {"stop", 0.5}};
    json lfo = {{"t", "osc"}, {"wave", "sine"}, {"f", {{"v", 5}, {"ev", json::array()}}}, {"start", 0}, {"stop", 0.5}};
    json depth = {{"t", "g"}, {"g", {{"v", 100}, {"ev", json::array()}}}};
    json voice2 = {{"nodes", json::array({w, lfo, depth})}, {"edges", json::array({json::array({0, -1}), json::array({1, 2}), json::array({2, 0, "d"})})}};
    json tr2 = tr;
    tr2["voices"] = json::array({voice2});
    tr2["waves"] = json::array({json::array({json::array({0, 0}), json::array({0, 1}), true})});
    RenderReport rep3;
    const AudioData b = render(writePlan(dir, json::array({tr2}), json::array(), 4), rep3);
    CHECK(near(rms(b.channels[0], s, e), std::sqrt(0.5) * std::sqrt(0.5), 0.01));
    const double p1 = pitchHz(b.channels[0], 44100, s, s + 2205), p2 = pitchHz(b.channels[0], 44100, s + 4410, s + 6615);
    CHECK(p1 > 200 && p1 < 240 && std::fabs(p1 - p2) > 2);
    tr.erase("voices");
    tr["notes"] = json::array({json::array({1, 0.25, 36, 100})});
    RenderReport rep2;
    render(writePlan(dir, json::array({tr}), json::array(), 4), rep2);
    CHECK(rep2.warnings.size() == 1);
}

static void testClips(const fs::path& dir) {
    AudioData src;
    src.sampleRate = 48000;
    src.channels.assign(1, std::vector<float>(48000));
    for (size_t i = 0; i < 48000; ++i) src.channels[0][i] = static_cast<float>(0.5 * std::sin(2 * 3.14159265358979 * 1000 * i / 48000.0));
    const auto rs = resampleSinc(src.channels[0], 48000, 44100);
    CHECK(rs.size() >= 44099 && rs.size() <= 44100);
    CHECK(near(pitchHz(rs, 44100, 4410, 39690), 1000, 3));
    CHECK(near(rms(rs, 4410, 39690), 0.5 / std::sqrt(2.0), 0.005));
    const fs::path wav = dir / "clip.wav";
    writeWavFloat(wav, src);
    json tr = {{"id", "a"}, {"mode", "audio"}, {"vol", 0}, {"pan", 0}, {"notes", json::array()},
               {"audio", {{"path", wav.string()}, {"clips", json::array({{{"start", 2}, {"dur", 0.5}, {"src", 0.25}, {"gain", -6}, {"fi", 0}, {"fo", 0}},
                                                                         {{"start", 6}, {"dur", 0.4}, {"src", 0}, {"gain", 0}, {"fi", 0}, {"fo", 0}, {"mute", true}}})}}}};
    RenderReport rep;
    const AudioData a = render(writePlan(dir, json::array({tr}), json::array(), 8), rep);
    CHECK(rep.tracks == 1 && rep.warnings.empty());
    CHECK(rms(a.channels[0], 0, 44100 - 10) < 1e-6);
    const double expect = 0.5 / std::sqrt(2.0) * std::pow(10.0, -6 / 20.0) * std::sqrt(0.5);
    CHECK(near(rms(a.channels[0], 44100 + 2205, 44100 + 19845), expect, 0.01));
    CHECK(rms(a.channels[0], 44100 + 22050 + 10, 4 * 44100) < 1e-4);
    CHECK(rms(a.channels[0], 6 * 22050, 7 * 22050) < 1e-9);
    CHECK(near(pitchHz(a.channels[0], 44100, 44100 + 2205, 44100 + 19845), 1000, 3));
}


static void testFxStreaming() {
    using json = nlohmann::json;
    const double sr = 44100;
    const size_t n = 44100 * 3 + 777;
    std::vector<float> L(n), R(n);
    Rng rng(11);
    Oscillator o1(Wave::Sawtooth, 0), o2(Wave::Sine, 0.3);
    for (size_t i = 0; i < n; ++i) {
        const double t = static_cast<double>(i) / sr;
        const float env = (static_cast<size_t>(t * 4) % 3 == 2) ? 0.0f : 1.0f;
        L[i] = env * (0.3f * o1.next(220, sr) + 0.05f * static_cast<float>(rng.bipolar()));
        R[i] = env * (0.3f * o2.next(330, sr) + 0.05f * static_cast<float>(rng.bipolar()));
    }
    const size_t nq = n / 128 + 1;
    std::vector<uint8_t> ST(nq, 0);
    for (size_t q = nq / 2; q < nq; ++q) ST[q] = 1;
    std::map<std::string, std::vector<float>> sc;
    sc["kick"].resize(n);
    for (size_t i = 0; i < n; ++i) sc["kick"][i] = (i / 11025) % 2 ? 0.8f : 0.0f;
    const std::vector<FxSpec> cases = {
        {"eq", true, {{"out", -1}, {"bands", {{{"type", "peaking"}, {"f", 900}, {"g", 5}, {"q", 1.2}}, {{"type", "highpass"}, {"f", 80}, {"q", 0.7}}}}}},
        {"filter", true, {{"type", "lowpass"}, {"cutoff", 1500}, {"q", 2}, {"depth", 0.6}, {"sync", false}, {"rate", 1.3}, {"mix", 0.8}}},
        {"drive", true, {{"type", "tube"}, {"drive", 14}, {"tone", 7000}, {"output", -3}, {"mix", 0.7}}},
        {"drive", true, {{"type", "fold"}, {"drive", 9}, {"mix", 1}}},
        {"delay", true, {{"sync", true}, {"div", "1/8."}, {"feedback", 0.45}, {"mix", 0.3}}},
        {"reverb", true, {{"decay", 2.4}, {"damping", 0.4}, {"mix", 0.35}, {"model", 1}, {"predelay", 25}}},
        {"reverb", true, {{"decay", 0.9}, {"mix", 0.25}, {"model", 0}, {"predelay", 0}}},
        {"comp", true, {{"threshold", -24}, {"ratio", 4}, {"attack", 8}, {"release", 90}, {"makeup", 3}}},
        {"limiter", true, {{"gain", 6}, {"ceiling", -1}, {"release", 60}}},
        {"gate", true, {{"threshold", -30}, {"range", 40}, {"hold", 30}}},
        {"deess", true, {{"freq", 6000}, {"threshold", -35}, {"amount", 0.7}}},
        {"dyneq", true, {{"freq", 2500}, {"threshold", -30}, {"range", -8}}},
        {"transient", true, {{"attack", 0.8}, {"sustain", -0.4}}},
        {"duck", true, {{"source", "kick"}, {"depth", 8}, {"threshold", -30}, {"low", true}}},
        {"mbcomp", true, {{"tl", -30}, {"tm", -26}, {"th", -28}, {"gl", 2}}},
        {"stereo", true, {{"width", 1.6}, {"pan", 0.2}}},
        {"chorus", true, {{"rate", 1.1}, {"depth", 4}, {"mix", 0.5}}},
        {"pitchfx", true, {{"time", 20}, {"detune", 14}}},
        {"tremolo", true, {{"mode", "pan"}, {"sync", false}, {"rate", 4}, {"depth", 0.8}}},
        {"lofi", true, {{"bits", 8}, {"down", 3}, {"noise", 0.4}, {"wow", 0.5}}},
        {"tune", true, {{"speed", 20}, {"amount", 1}}},
        {"harm", true, {{"v1", 2}, {"v2", -3}, {"level", 0.6}}},
    };
    for (const auto& fx : cases) {
        FxEnv env{sr, 117, 5, &sc, 2, true};
        std::vector<float> wl = L, wr = R;
        std::vector<uint8_t> ws = ST;
        auto whole = makeFx(fx, env);
        CHECK(whole != nullptr);
        if (!whole) continue;
        FxBlock wb{wl.data(), wr.data(), ws.data(), n, 0};
        whole->process(wb);
        for (int mode = 0; mode < 2; ++mode) {
            std::vector<float> sl = L, srr = R;
            std::vector<uint8_t> ss = ST;
            auto st = makeFx(fx, env);
            Rng pick(static_cast<uint64_t>(mode + 3));
            size_t at = 0;
            while (at < n) {
                size_t len = mode == 0 || fx.type == "reverb" ? kFxSegment * (1 + static_cast<size_t>(pick.uniform() * 3)) : 128 * (1 + static_cast<size_t>(pick.uniform() * 40));
                len = std::min(len, n - at);
                FxBlock blk{sl.data() + at, srr.data() + at, ss.data() + at / 128, len, at};
                st->process(blk);
                at += len;
            }
            bool same = std::equal(wl.begin(), wl.end(), sl.begin()) && std::equal(wr.begin(), wr.end(), srr.begin());
            if (!same) std::cerr << "stream mismatch: " << fx.type << " mode " << mode << "\n";
            CHECK(same);
        }
    }
}

static void testStreamEngine(const fs::path& dir) {
    writeSine(dir / "samples" / "st.wav", 330, 1.5, 44100);
    json multi = {{"type", "multi"}, {"params", {{"gain", 1}, {"vel", 0.7}}}, {"zones", json::array({{{"file", "st.wav"}, {"lo", 0}, {"hi", 127}, {"root", 64}, {"pan", 0.4}, {"s", 1}, {"r", 0.3}}})}};
    json notes = json::array();
    for (int i = 0; i < 24; ++i) notes.push_back(json::array({i * 0.5, 0.4, 60 + (i * 5) % 12, 90 + i}));
    json lead = {{"id", "lead"}, {"inst", synthInst()}, {"vol", -3}, {"pan", -0.3}, {"notes", notes}, {"sends", {{"verb", -6}}},
                 {"auto", {{"vol", json::array({json::array({0, 0}), json::array({8, -12})})}, {"cut", json::array({json::array({2, 20000}), json::array({10, 800})})}}},
                 {"fx", json::array({{{"type", "drive"}, {"on", true}, {"params", {{"drive", 10}, {"mix", 0.5}}}}, {{"type", "delay"}, {"on", true}, {"params", {{"feedback", 0.4}, {"mix", 0.25}}}}})}};
    json keys = {{"id", "keys"}, {"inst", multi}, {"out", "verb"}, {"notes", json::array({json::array({1, 3, 64, 100}), json::array({5.5, 2, 67, 80})})},
                 {"fx", json::array({{{"type", "duck"}, {"on", true}, {"params", {{"source", "lead"}, {"depth", 8}}}}, {{"type", "chorus"}, {"on", true}, {"params", {{"mix", 0.4}}}}})}};
    json buses = json::array({{{"id", "verb"}, {"vol", -2}, {"fx", json::array({{{"type", "reverb"}, {"on", true}, {"params", {{"decay", 2.2}, {"mix", 1}, {"model", 1}}}}})}}});
    const auto plan = writePlan(dir, json::array({keys, lead}), buses, 14);
    {
        json pj = json::parse(std::ifstream(plan));
        pj["master"]["fx"] = json::array({{{"type", "comp"}, {"on", true}, {"params", {{"threshold", -18}}}}, {{"type", "limiter"}, {"on", true}, {"params", {{"gain", 3}}}}});
        std::ofstream(plan) << pj.dump();
    }
    const Project pr = loadPlan(plan);
    RenderOptions o;
    o.sampleRate = 44100;
    std::map<std::string, std::vector<uint8_t>> stereo;
    o.onTrackStereo = [&](const std::string& id, const std::vector<uint8_t>& st) { stereo[id] = st; };
    RenderReport r1;
    const AudioData off = renderProject(pr, o, r1);
    o.onTrackStereo = nullptr;
    for (int mode = 0; mode < 2; ++mode) {
        RenderReport r2;
        StreamEngine eng(pr, o, r2, mode == 0 ? &stereo : nullptr);
        CHECK(eng.totalFrames() == off.frames());
        std::vector<float> l(eng.totalFrames()), r(eng.totalFrames());
        size_t at = 0;
        Rng pick(static_cast<uint64_t>(9 + mode));
        while (at < eng.totalFrames()) {
            const size_t want = 4096 * (1 + static_cast<size_t>(pick.uniform() * 3));
            const size_t k = eng.render(l.data() + at, r.data() + at, std::min(want, eng.totalFrames() - at));
            if (!k) break;
            at += k;
        }
        CHECK(at == eng.totalFrames());
        if (mode == 0) {
            CHECK(std::equal(l.begin(), l.end(), off.channels[0].begin()) && std::equal(r.begin(), r.end(), off.channels[1].begin()));
            CHECK(r2.notes == r1.notes);
        } else {
            double e0 = 0, e1 = 0;
            for (size_t i = 0; i < l.size(); ++i) {
                e0 += static_cast<double>(off.channels[0][i]) * off.channels[0][i];
                e1 += static_cast<double>(l[i]) * l[i];
            }
            CHECK(e0 > 0 && std::fabs(10 * std::log10(e1 / e0)) < 1.0);
        }
    }
}

static void testStreamDiag(const fs::path& dir) {
    writeSine(dir / "samples" / "st.wav", 330, 1.5, 44100);
    json multi = {{"type", "multi"}, {"params", {{"gain", 1}, {"vel", 0.7}}}, {"zones", json::array({{{"file", "st.wav"}, {"lo", 0}, {"hi", 127}, {"root", 64}, {"pan", 0.4}, {"s", 1}, {"r", 0.3}}})}};
    json notes = json::array();
    for (int i = 0; i < 24; ++i) notes.push_back(json::array({i * 0.5, 0.4, 60 + (i * 5) % 12, 90 + i}));
    json lead = {{"id", "lead"}, {"inst", synthInst()}, {"vol", -3}, {"pan", -0.3}, {"notes", notes}, {"sends", {{"verb", -6}}},
                 {"auto", {{"vol", json::array({json::array({0, 0}), json::array({8, -12})})}, {"cut", json::array({json::array({2, 20000}), json::array({10, 800})})}}},
                 {"fx", json::array({{{"type", "drive"}, {"on", true}, {"params", {{"drive", 10}, {"mix", 0.5}}}}, {{"type", "delay"}, {"on", true}, {"params", {{"feedback", 0.4}, {"mix", 0.25}}}}})}};
    json keys = {{"id", "keys"}, {"inst", multi}, {"out", "verb"}, {"notes", json::array({json::array({1, 3, 64, 100}), json::array({5.5, 2, 67, 80})})},
                 {"fx", json::array({{{"type", "duck"}, {"on", true}, {"params", {{"source", "lead"}, {"depth", 8}}}}, {{"type", "chorus"}, {"on", true}, {"params", {{"mix", 0.4}}}}})}};
    json buses = json::array({{{"id", "verb"}, {"vol", -2}, {"fx", json::array({{{"type", "reverb"}, {"on", true}, {"params", {{"decay", 2.2}, {"mix", 1}, {"model", 1}}}}})}}});
    const auto plan = writePlan(dir, json::array({keys, lead}), buses, 14);
    {
        json pj = json::parse(std::ifstream(plan));
        pj["master"]["fx"] = json::array({{{"type", "comp"}, {"on", true}, {"params", {{"threshold", -18}}}}, {{"type", "limiter"}, {"on", true}, {"params", {{"gain", 3}}}}});
        std::ofstream(plan) << pj.dump();
    }
    const json base = json::parse(std::ifstream(plan));
    std::cerr << "hw " << std::thread::hardware_concurrency() << "\n";
    const auto run = [&](const std::string& name, json pj, size_t threads) {
        std::ofstream(plan) << pj.dump();
        const Project pr = loadPlan(plan);
        RenderOptions o;
        o.sampleRate = 44100;
        o.threads = threads;
        std::map<std::string, std::vector<uint8_t>> stereo;
        o.onTrackStereo = [&](const std::string& id, const std::vector<uint8_t>& st) { stereo[id] = st; };
        RenderReport r1, r2, r3;
        const AudioData off = renderProject(pr, o, r1);
        const AudioData again = renderProject(pr, o, r3);
        o.onTrackStereo = nullptr;
        StreamEngine eng(pr, o, r2, &stereo);
        std::vector<float> l(eng.totalFrames()), r(eng.totalFrames());
        size_t at = 0;
        while (at < eng.totalFrames()) { const size_t k = eng.render(l.data() + at, r.data() + at, std::min<size_t>(8192, eng.totalFrames() - at)); if (!k) break; at += k; }
        double mx = 0; size_t first = 0, n = 0; bool same = true;
        for (size_t c = 0; c < l.size(); ++c) { const double e = std::fabs(static_cast<double>(l[c]) - off.channels[0][c]); if (e > 0) { if (!n) first = c; ++n; mx = std::max(mx, e); } same = same && again.channels[0][c] == off.channels[0][c]; }
        std::cerr << "diag " << name << " t" << threads << " diffs " << n << " first " << first << " max " << mx << " repeat " << same << "\n";
    };
    for (size_t t : {1, 2, 4}) run("full", base, t);
    json p = base; p["master"]["fx"] = json::array(); run("nomaster", p, 1);
    for (size_t k = 0; k < base["tracks"].size(); ++k) for (size_t x = 0; x < base["tracks"][k]["fx"].size(); ++x) { p = base; p["master"]["fx"] = json::array(); p["tracks"][k]["fx"].erase(x); run("no-" + base["tracks"][k]["fx"][x]["type"].get<std::string>(), p, 1); }
    p = base; p["master"]["fx"] = json::array(); p["buses"][0]["fx"] = json::array(); run("noreverb", p, 1);
    for (auto& t : p["tracks"]) t["fx"] = json::array(); run("nofx", p, 1);
    for (auto& t : p["tracks"]) t.erase("auto"); run("noauto", p, 1);
    for (size_t k = 0; k < base["tracks"].size(); ++k) { p = base; p["tracks"].erase(k); run("without-" + base["tracks"][k]["id"].get<std::string>(), p, 1); }
}

static void testUnicodePaths(const fs::path& base) {
    const std::string name = "\xd0\xbf\xd1\x80\xd0\xbe\xd1\x94\xd0\xba\xd1\x82 \xe9\x9f\xb3";
    const fs::path dir = base / pathFromUtf8(name);
    CHECK(utf8FromPath(dir.filename()) == name);
    fs::create_directories(dir / "samples");
    writeSine(dir / "samples" / "tone.wav", 261.6256, 1.0, 44100);
    const auto play = [&](const json& zone, const json& audio) {
        json tr = {{"id", "keys"}, {"inst", {{"type", "multi"}, {"params", {{"gain", 1}}}, {"zones", json::array({zone})}}}, {"notes", json::array({json::array({0, 2, 60, 120})})}};
        if (!audio.is_null()) tr = {{"id", "take"}, {"mode", "audio"}, {"notes", json::array()}, {"audio", audio}};
        RenderReport rep;
        const auto a = render(writePlan(dir, json::array({tr}), json::array(), 4), rep);
        CHECK(rep.missingSamples == 0);
        CHECK(rep.peak > 0.05);
    };
    json zone = {{"file", "tone.wav"}, {"lo", 0}, {"hi", 127}, {"root", 60}, {"s", 1}, {"r", 0.2}};
    play(zone, nullptr);
    zone["path"] = utf8FromPath(dir / "samples" / "tone.wav");
    play(zone, nullptr);
    play(zone, {{"path", utf8FromPath(dir / "samples" / "tone.wav")}, {"clips", json::array({{{"start", 0}, {"dur", 1}, {"src", 0}}})}});
}

int main() {
    const fs::path dir = tmpDir();
    const std::vector<std::pair<const char*, std::function<void()>>> tests = {
        {"timeline", testTimeline},
        {"filter_osc", testFilterAndOsc},
        {"synth", [&] { testSynthRender(dir); }},
        {"mix", [&] { testMixRules(dir); }},
        {"drums", [&] { testDrums(dir); }},
        {"multi", [&] { testMulti(dir); }},
        {"unicode_paths", [&] { testUnicodePaths(dir); }},
        {"unsupported", [&] { testUnsupported(dir); }},
        {"fx", testFx},
        {"fx_stream", testFxStreaming},
        {"clips", [&] { testClips(dir); }},
        {"mods", [&] { testMods(dir); }},
        {"voices", [&] { testVoices(dir); }},
        {"stream_engine", [&] { testStreamEngine(dir); }},
        {"stream_diag", [&] { testStreamDiag(dir); }},
    };
    for (const auto& [name, fn] : tests) {
        const int before = failures;
        try {
            fn();
        } catch (const std::exception& e) {
            ++failures;
            std::cerr << name << " threw: " << e.what() << "\n";
        }
        std::cout << (failures == before ? "ok   " : "FAIL ") << name << "\n";
    }
    fs::remove_all(dir);
    std::cout << checks << " checks, " << failures << " failures\n";
    return failures ? 1 : 0;
}
