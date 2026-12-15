#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>

#include "inkbeat/render.hpp"
#include "nlohmann/json.hpp"

namespace fs = std::filesystem;

static int usage() {
    std::cerr << "usage: inkbeat-render (--plan plan.json | --project DIR) --out OUT.wav [--sr 44100] [--from BEAT] [--to BEAT] [--tracks id,id] [--library DIR] [--seed N] [--report report.json] [--stems DIR] [--freeze]\n";
    return 2;
}

int main(int argc, char** argv) {
    fs::path plan, project, out, library, reportPath, stemsDir;
    inkbeat::RenderOptions opt;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        auto next = [&]() -> std::string {
            if (i + 1 >= argc) throw std::runtime_error("missing value for " + a);
            return argv[++i];
        };
        try {
            if (a == "--plan") plan = next();
            else if (a == "--project") project = next();
            else if (a == "--out") out = next();
            else if (a == "--sr") opt.sampleRate = std::stod(next());
            else if (a == "--from") opt.fromBeat = std::stod(next());
            else if (a == "--to") opt.toBeat = std::stod(next());
            else if (a == "--library") opt.libraryDir = next();
            else if (a == "--seed") opt.seed = std::stoull(next());
            else if (a == "--report") reportPath = next();
            else if (a == "--stems") stemsDir = next();
            else if (a == "--freeze") opt.freezeStems = true;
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
                stems.push_back({{"kind", kind}, {"id", id}, {"file", f.string()}, {"peak", pk}});
            };
        }
        const inkbeat::AudioData audio = inkbeat::renderProject(pr, opt, report);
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
               {"stems", stems}};
    } catch (const std::exception& e) {
        rep = {{"ok", false}, {"error", e.what()}};
    }
    const std::string text = rep.dump(1);
    if (!reportPath.empty()) {
        std::FILE* f = std::fopen(reportPath.string().c_str(), "wb");
        if (f) {
            std::fwrite(text.data(), 1, text.size(), f);
            std::fclose(f);
        }
    }
    std::cout << text << "\n";
    return rep.value("ok", false) ? 0 : 1;
}
