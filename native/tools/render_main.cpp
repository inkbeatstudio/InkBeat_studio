#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <sstream>
#include <map>
#include <string>

#include "inkbeat/paths.hpp"
#include "inkbeat/render.hpp"
#include "nlohmann/json.hpp"

namespace fs = std::filesystem;

static int usage() {
    std::cerr << "usage: inkbeat-render (--plan plan.json | --project DIR) --out OUT.wav [--sr 44100] [--from BEAT] [--to BEAT] [--tracks id,id] [--library DIR] [--seed N] [--report report.json] [--stems DIR] [--freeze] [--stream | --stream-exact]\n";
    return 2;
}

int main(int argc, char** argv) {
    const std::vector<std::string> args = inkbeat::utf8Args(argc, argv);
    fs::path plan, project, out, library, reportPath, stemsDir;
    int streamMode = 0;
    inkbeat::RenderOptions opt;
    for (size_t i = 1; i < args.size(); ++i) {
        const std::string a = args[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= args.size()) throw std::runtime_error("missing value for " + a);
            return args[++i];
        };
        try {
            if (a == "--plan") plan = inkbeat::pathFromUtf8(next());
            else if (a == "--project") project = inkbeat::pathFromUtf8(next());
            else if (a == "--out") out = inkbeat::pathFromUtf8(next());
            else if (a == "--sr") opt.sampleRate = std::stod(next());
            else if (a == "--from") opt.fromBeat = std::stod(next());
            else if (a == "--to") opt.toBeat = std::stod(next());
            else if (a == "--library") opt.libraryDir = inkbeat::pathFromUtf8(next());
            else if (a == "--seed") opt.seed = std::stoull(next());
            else if (a == "--report") reportPath = inkbeat::pathFromUtf8(next());
            else if (a == "--stems") stemsDir = inkbeat::pathFromUtf8(next());
            else if (a == "--threads") opt.threads = std::min<size_t>(32, std::stoull(next()));
            else if (a == "--freeze") opt.freezeStems = true;
            else if (a == "--stream") streamMode = 1;
            else if (a == "--stream-exact") streamMode = 2;
            else if (a == "--tracks") {
                std::stringstream ss(next());
                std::string id;
                while (std::getline(ss, id, ','))
                    if (!id.empty()) opt.onlyTracks.push_back(id);
            } else return usage();
        } catch (const std::exception& e) {
            std::cerr << e.what() << "\n";
            return usage();
        }
    }
    if (out.empty() || (plan.empty() == project.empty())) return usage();
    if (opt.sampleRate < 8000 || opt.sampleRate > 192000) {
        std::cerr << "sample rate out of range\n";
        return 2;
    }
    nlohmann::json rep;
    nlohmann::json streamStats;
    try {
        const auto t0 = std::chrono::steady_clock::now();
        const inkbeat::Project pr = plan.empty() ? inkbeat::loadProject(project) : inkbeat::loadPlan(plan);
        inkbeat::RenderReport report;
        nlohmann::json stems = nlohmann::json::array();
        if (!stemsDir.empty()) {
            fs::create_directories(stemsDir);
            opt.onStem = [&](const std::string& kind, const std::string& id, const std::vector<float>& l, const std::vector<float>& r) {
                inkbeat::AudioData a;
                a.sampleRate = opt.sampleRate;
                a.channels = {l, r};
                const fs::path f = stemsDir / (kind + "_" + std::to_string(stems.size()) + ".wav");
                inkbeat::writeWavFloat(f, a);
                double pk = 0;
                for (size_t i = 0; i < l.size(); ++i) pk = std::max(pk, static_cast<double>(std::max(std::fabs(l[i]), std::fabs(r[i]))));
                stems.push_back({{"kind", kind}, {"id", id}, {"file", inkbeat::utf8FromPath(f)}, {"peak", pk}});
            };
        }
        inkbeat::AudioData audio;
        if (streamMode) {
            std::map<std::string, std::vector<uint8_t>> stereo;
            if (streamMode == 2) {
                inkbeat::RenderOptions o2 = opt;
                o2.onTrackStereo = [&](const std::string& id, const std::vector<uint8_t>& st) { stereo[id] = st; };
                inkbeat::RenderReport r2;
                inkbeat::renderProject(pr, o2, r2);
            }
            inkbeat::StreamEngine eng(pr, opt, report, streamMode == 2 ? &stereo : nullptr);
            audio.sampleRate = opt.sampleRate;
            audio.channels.assign(2, std::vector<float>(eng.totalFrames()));
            size_t at = 0;
            double worst = 0, sum = 0;
            size_t segs = 0, late = 0;
            const double budget = 4096.0 / opt.sampleRate * 1000;
            while (at < eng.totalFrames()) {
                const auto s0 = std::chrono::steady_clock::now();
                const size_t k = eng.render(audio.channels[0].data() + at, audio.channels[1].data() + at, std::min<size_t>(eng.totalFrames() - at, 4096));
                const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - s0).count();
                if (!k) break;
                at += k;
                worst = std::max(worst, ms);
                sum += ms;
                ++segs;
                if (ms > budget) ++late;
            }
            streamStats = {{"segments", segs}, {"segment_ms", budget}, {"max_ms", worst}, {"avg_ms", segs ? sum / static_cast<double>(segs) : 0}, {"late", late}};
        } else {
            audio = inkbeat::renderProject(pr, opt, report);
        }
        inkbeat::writeWavFloat(out, audio);
        const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        rep = {{"ok", true},
               {"seconds", secs},
               {"duration", audio.frames() / audio.sampleRate},
               {"sample_rate", audio.sampleRate},
               {"tracks", report.tracks},
               {"notes", report.notes},
               {"missing_samples", report.missingSamples},
               {"non_finite", report.nonFinite},
               {"peak", report.peak},
               {"warnings", report.warnings},
               {"stems", stems},
               {"stream", streamStats}};
    } catch (const std::exception& e) {
        rep = {{"ok", false}, {"error", e.what()}};
    }
    const std::string text = rep.dump(1, ' ', false, nlohmann::json::error_handler_t::replace);
    if (!reportPath.empty()) {
        std::ofstream f(reportPath, std::ios::binary);
        f.write(text.data(), static_cast<std::streamsize>(text.size()));
    }
    std::cout << text << "\n";
    return rep.value("ok", false) ? 0 : 1;
}
