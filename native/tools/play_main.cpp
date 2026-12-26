#define MA_NO_DECODING
#define MA_NO_ENCODING
#define MA_NO_GENERATION
#define MA_NO_RESOURCE_MANAGER
#define MA_NO_NODE_GRAPH
#define MA_NO_ENGINE
#include "miniaudio/miniaudio.h"

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif
#if defined(__SSE__) || defined(_M_X64)
#include <xmmintrin.h>
#endif

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "inkbeat/fx.hpp"
#include "inkbeat/paths.hpp"
#include "inkbeat/render.hpp"
#include "inkbeat/wav.hpp"
#include "nlohmann/json.hpp"

namespace fs = std::filesystem;
using json = nlohmann::json;
using Clock = std::chrono::steady_clock;

namespace {

std::mutex outMutex;

void emit(const json& j) {
    std::lock_guard<std::mutex> lk(outMutex);
    std::cout << j.dump(-1, ' ', false, json::error_handler_t::replace) << "\n";
    std::cout.flush();
}

void urgent(int level) {
#ifdef _WIN32
    SetThreadPriority(GetCurrentThread(), level > 1 ? THREAD_PRIORITY_HIGHEST : level == 1 ? THREAD_PRIORITY_ABOVE_NORMAL : THREAD_PRIORITY_BELOW_NORMAL);
#else
    (void)level;
#endif
#if defined(__SSE__) || defined(_M_X64)
    _mm_setcsr(_mm_getcsr() | 0x8040);
#endif
}

class Ring {
public:
    explicit Ring(size_t frames) : cap_(frames), buf_(frames * 2, 0.0f) {}
    size_t avail() const { return w_.load(std::memory_order_acquire) - r_.load(std::memory_order_acquire); }
    size_t space() const { return cap_ - avail(); }
    void write(const float* l, const float* r, size_t n) {
        size_t w = w_.load(std::memory_order_relaxed);
        for (size_t i = 0; i < n; ++i, ++w) {
            const size_t k = (w % cap_) * 2;
            buf_[k] = l[i];
            buf_[k + 1] = r[i];
        }
        w_.store(w, std::memory_order_release);
    }
    size_t read(float* out, size_t n) {
        const size_t take = std::min(n, avail());
        size_t r = r_.load(std::memory_order_relaxed);
        for (size_t i = 0; i < take; ++i, ++r) {
            const size_t k = (r % cap_) * 2;
            out[2 * i] = buf_[k];
            out[2 * i + 1] = buf_[k + 1];
        }
        r_.store(r, std::memory_order_release);
        return take;
    }

private:
    size_t cap_;
    std::vector<float> buf_;
    std::atomic<size_t> w_{0}, r_{0};
};

struct Mix {
    double vol = 0, pan = 0;
    bool mute = false, solo = false;
};

class Player {
public:
    ~Player() { stop(); closeDevice(); }

    bool load(const fs::path& plan, const fs::path& library) {
        std::lock_guard<std::recursive_mutex> lk(state_);
        stop();
        stage("plan");
        project_ = std::make_unique<inkbeat::Project>(inkbeat::loadPlan(plan));
        library_ = library;
        if (!store_ || !store_->matches(project_->dir, library_, project_->bufferRate)) store_ = std::make_shared<inkbeat::SampleStore>(project_->dir, library_, project_->bufferRate);
        else store_->refresh(*project_);
        mix_.clear();
        for (const auto& t : project_->tracks) mix_[t.id] = Mix{t.vol, t.pan, t.mute, t.solo};
        masterVol_ = project_->masterVol;
        emit({{"ev", "loaded"}, {"tracks", project_->tracks.size()}, {"warnings", project_->warnings}});
        return true;
    }

    bool openDevice(const std::string& backend, double wantRate) {
        if (deviceOpen_ || capture_) return true;
        ma_backend backends[1];
        ma_context_config cc = ma_context_config_init();
        ma_result res;
        if (backend == "null") {
            backends[0] = ma_backend_null;
            res = ma_context_init(backends, 1, &cc, &context_);
        } else {
            res = ma_context_init(nullptr, 0, &cc, &context_);
        }
        if (res != MA_SUCCESS) {
            emit({{"ev", "error"}, {"error", "audio context init failed"}, {"code", res}});
            return false;
        }
        ma_device_config dc = ma_device_config_init(ma_device_type_playback);
        dc.playback.format = ma_format_f32;
        dc.playback.channels = 2;
        dc.sampleRate = static_cast<ma_uint32>(wantRate > 0 ? wantRate : 0);
        dc.performanceProfile = ma_performance_profile_conservative;
        dc.dataCallback = &Player::callback;
        dc.pUserData = this;
        res = ma_device_init(&context_, &dc, &device_);
        if (res != MA_SUCCESS) {
            ma_context_uninit(&context_);
            emit({{"ev", "error"}, {"error", "audio device init failed"}, {"code", res}});
            return false;
        }
        deviceOpen_ = true;
        rate_ = device_.sampleRate;
        emit({{"ev", "device"}, {"name", std::string(device_.playback.name)}, {"sr", rate_}, {"backend", ma_get_backend_name(context_.backend)}});
        return true;
    }

    void setCapture(const fs::path& file, double rate, bool realtime) {
        capture_ = true;
        captureFile_ = file;
        rate_ = rate;
        captureRealtime_ = realtime;
    }

    bool play(double fromBeat) {
        std::lock_guard<std::recursive_mutex> lk(state_);
        if (!project_) {
            emit({{"ev", "error"}, {"error", "no plan loaded"}});
            return false;
        }
        stop();
        const auto t0 = Clock::now();
        inkbeat::RenderOptions opt;
        opt.sampleRate = rate_;
        opt.fromBeat = fromBeat > 0 ? fromBeat : 0;
        opt.libraryDir = library_;
        opt.samples = store_;
        stage("samples");
        report_ = std::make_unique<inkbeat::RenderReport>();
        engine_ = std::make_unique<inkbeat::StreamEngine>(*project_, opt, *report_);
        for (const auto& [id, m] : mix_) engine_->setTrackMix(id, m.vol, m.pan, m.mute, m.solo);
        engine_->setMasterVol(masterVol_);
        fromBeat_ = fromBeat > 0 ? fromBeat : project_->fromBeat;
        ring_ = std::make_unique<Ring>(static_cast<size_t>(rate_ * 2.0) + 8192);
        stopFlag_ = false;
        finishedB_ = false;
        ended_ = false;
        underruns_ = 0;
        played_ = 0;
        gap_ = false;
        lead_ = 0.3;
        threadP_ = std::thread([this, zones = inkbeat::zonesInOrder(*project_, opt.fromBeat)] { loopPreload(zones); });
        stage("render");
        while (engine_->queued() < 4 && engine_->produce()) {
        }
        std::vector<std::string> warnings = project_->warnings;
        warnings.insert(warnings.end(), report_->warnings.begin(), report_->warnings.end());
        threadA_ = std::thread([this] { loopA(); });
        threadB_ = std::thread([this] { loopB(); });
        stage("buffer");
        const size_t target = targetFrames();
        while (ring_->avail() < target && !finishedB_) std::this_thread::sleep_for(std::chrono::milliseconds(1));
        playing_ = true;
        stage("device");
        const double startup = std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
        if (capture_) {
            threadC_ = std::thread([this] { loopCapture(); });
        } else if (ma_device_start(&device_) != MA_SUCCESS) {
            emit({{"ev", "error"}, {"error", "audio device start failed"}});
            stop();
            return false;
        }
        emit({{"ev", "playing"}, {"from", fromBeat}, {"sr", rate_}, {"startup_ms", startup}, {"frames", engine_->totalFrames()}, {"buffer_ms", 1000.0 * static_cast<double>(target) / rate_}, {"warnings", warnings}});
        return true;
    }

    void stop() {
        std::lock_guard<std::recursive_mutex> lk(state_);
        const bool was = playing_ || threadA_.joinable();
        playing_ = false;
        if (deviceOpen_) ma_device_stop(&device_);
        stopFlag_ = true;
        if (threadA_.joinable()) threadA_.join();
        if (threadB_.joinable()) threadB_.join();
        if (threadC_.joinable()) threadC_.join();
        if (threadP_.joinable()) threadP_.join();
        if (was && engine_) emit({{"ev", "stopped"}, {"beat", beat()}, {"underruns", underruns_.load()}});
        engine_.reset();
    }

    void setMix(const std::string& id, const json& j) {
        std::lock_guard<std::recursive_mutex> lk(state_);
        Mix& m = mix_[id];
        if (j.contains("vol") && j["vol"].is_number()) m.vol = j["vol"].get<double>();
        if (j.contains("pan") && j["pan"].is_number()) m.pan = j["pan"].get<double>();
        if (j.contains("mute") && j["mute"].is_boolean()) m.mute = j["mute"].get<bool>();
        if (j.contains("solo") && j["solo"].is_boolean()) m.solo = j["solo"].get<bool>();
        if (engine_) engine_->setTrackMix(id, m.vol, m.pan, m.mute, m.solo);
    }

    void setMaster(double db) {
        std::lock_guard<std::recursive_mutex> lk(state_);
        masterVol_ = db;
        if (engine_) engine_->setMasterVol(db);
    }

    double beat() const {
        if (!project_) return 0;
        return fromBeat_ + static_cast<double>(played_.load()) / rate_ / project_->period;
    }

    void status() {
        std::lock_guard<std::recursive_mutex> lk(state_);
        if (!playing_) return;
        const bool done = ended_.load();
        json ev = {{"ev", done ? "ended" : "pos"}, {"beat", beat()}, {"frame", played_.load()}, {"underruns", underruns_.load()}, {"ahead_ms", engine_ ? 1000.0 * static_cast<double>(engine_->queued() * inkbeat::kFxSegment) / rate_ : 0}, {"samples", store_ ? store_->loaded() : 0}, {"buffer_ms", ring_ ? 1000.0 * static_cast<double>(ring_->avail()) / rate_ : 0}};
        std::vector<std::pair<std::string, float>> lv;
        float mp = 0;
        if (engine_ && engine_->levelsAt(played_.load(), lv, mp)) {
            json t = json::object();
            for (const auto& [id, v] : lv) t[id] = std::round(v * 1000.0f) / 1000.0f;
            ev["levels"] = {{"tracks", t}, {"master", std::round(mp * 1000.0f) / 1000.0f}};
        }
        emit(ev);
        if (done) playing_ = false;
    }

    bool isPlaying() const { return playing_; }
    void closeDevice() {
        if (deviceOpen_) {
            ma_device_uninit(&device_);
            ma_context_uninit(&context_);
            deviceOpen_ = false;
        }
    }

private:
    static void stage(const char* name) { emit({{"ev", "stage"}, {"stage", name}}); }

    size_t targetFrames() const { return static_cast<size_t>(rate_ * lead_.load()); }

    void loopPreload(const std::vector<inkbeat::Zone>& zones) {
        urgent(0);
        for (const auto& z : zones) {
            if (stopFlag_) return;
            store_->preload(z);
        }
    }

    size_t aheadBlocks() const { return static_cast<size_t>(rate_ * 8.0 / static_cast<double>(inkbeat::kFxSegment)); }

    void loopA() {
        urgent(1);
        while (!stopFlag_) {
            if (engine_->queued() < aheadBlocks() && engine_->produce()) continue;
            if (engine_->rendered() >= engine_->totalFrames()) break;
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
    }

    void loopB() {
        urgent(2);
        std::vector<float> l(inkbeat::kFxSegment), r(inkbeat::kFxSegment);
        while (!stopFlag_) {
            if (playing_ && !finishedB_ && lead_ < 1.5 && ring_->avail() < static_cast<size_t>(rate_ * 0.12)) lead_ = std::min(1.5, lead_ + 0.3);
            if (ring_->avail() < targetFrames() && ring_->space() >= inkbeat::kFxSegment) {
                const size_t n = engine_->consume(l.data(), r.data());
                if (n) {
                    ring_->write(l.data(), r.data(), n);
                    continue;
                }
                if (engine_->position() >= engine_->totalFrames()) {
                    finishedB_ = true;
                    break;
                }
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
        }
    }

    void pull(float* out, size_t frames) {
        if (!playing_) {
            std::fill(out, out + frames * 2, 0.0f);
            return;
        }
        const size_t got = ring_->read(out, frames);
        if (got < frames) {
            std::fill(out + got * 2, out + frames * 2, 0.0f);
            if (finishedB_) {
                if (!got) ended_ = true;
            } else if (!gap_) {
                gap_ = true;
                ++underruns_;
            }
        } else {
            gap_ = false;
        }
        played_ += got;
        lastGot_ = got;
    }

    void loopCapture() {
        std::vector<float> all, buf(512 * 2);
        const auto start = Clock::now();
        size_t done = 0;
        while (!stopFlag_ && !ended_) {
            if (captureRealtime_) {
                const double due = static_cast<double>(done + 512) / rate_;
                const double now = std::chrono::duration<double>(Clock::now() - start).count();
                if (now < due) std::this_thread::sleep_for(std::chrono::duration<double>(due - now));
            } else {
                while (!finishedB_ && ring_->avail() < 512 && !stopFlag_) std::this_thread::sleep_for(std::chrono::microseconds(200));
            }
            pull(buf.data(), 512);
            if (ended_) break;
            all.insert(all.end(), buf.begin(), buf.begin() + static_cast<std::ptrdiff_t>(lastGot_ * 2));
            done += 512;
        }
        inkbeat::AudioData a;
        a.sampleRate = rate_;
        a.channels.assign(2, std::vector<float>(all.size() / 2));
        for (size_t i = 0; i < all.size() / 2; ++i) {
            a.channels[0][i] = all[2 * i];
            a.channels[1][i] = all[2 * i + 1];
        }
        inkbeat::writeWavFloat(captureFile_, a);
        emit({{"ev", "captured"}, {"file", inkbeat::utf8FromPath(captureFile_)}, {"frames", a.frames()}, {"underruns", underruns_.load()}});
    }

    static void callback(ma_device* dev, void* out, const void*, ma_uint32 frames) {
        static_cast<Player*>(dev->pUserData)->pull(static_cast<float*>(out), frames);
    }

    std::unique_ptr<inkbeat::Project> project_;
    fs::path library_;
    std::map<std::string, Mix> mix_;
    double masterVol_ = 0;
    std::unique_ptr<inkbeat::RenderReport> report_;
    std::unique_ptr<inkbeat::StreamEngine> engine_;
    std::unique_ptr<Ring> ring_;
    std::shared_ptr<inkbeat::SampleStore> store_;
    std::thread threadA_, threadB_, threadC_, threadP_;
    std::atomic<double> lead_{0.3};
    bool gap_ = false;
    std::atomic<bool> stopFlag_{false}, finishedB_{false}, ended_{false}, playing_{false};
    std::atomic<size_t> underruns_{0}, played_{0};
    size_t lastGot_ = 0;
    double fromBeat_ = 0, rate_ = 48000;
    bool deviceOpen_ = false, capture_ = false, captureRealtime_ = false;
    fs::path captureFile_;
    std::recursive_mutex state_;
    ma_context context_{};
    ma_device device_{};
};

}

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
#ifdef _WIN32
    SetPriorityClass(GetCurrentProcess(), ABOVE_NORMAL_PRIORITY_CLASS);
#endif
    std::string backend;
    const std::vector<std::string> args = inkbeat::utf8Args(argc, argv);
    fs::path capture;
    double sr = 0;
    bool realtime = false;
    for (size_t i = 1; i < args.size(); ++i) {
        const std::string a = args[i];
        if (a == "--backend" && i + 1 < args.size()) backend = args[++i];
        else if (a == "--capture" && i + 1 < args.size()) capture = inkbeat::pathFromUtf8(args[++i]);
        else if (a == "--sr" && i + 1 < args.size()) sr = std::stod(args[++i]);
        else if (a == "--realtime") realtime = true;
        else {
            std::cerr << "usage: inkbeat-play [--backend null] [--capture OUT.wav [--sr 44100] [--realtime]]\n";
            return 2;
        }
    }
    Player player;
    if (!capture.empty()) player.setCapture(capture, sr > 0 ? sr : 44100, realtime);
    else if (!player.openDevice(backend, sr)) return 1;
    std::atomic<bool> quit{false};
    std::thread ticker([&] {
        while (!quit) {
            player.status();
            std::this_thread::sleep_for(std::chrono::milliseconds(40));
        }
    });
    std::mutex qm;
    std::condition_variable qv;
    std::deque<std::string> lines;
    bool eof = false;
    std::thread([&] {
        std::string s;
        while (std::getline(std::cin, s)) {
            std::lock_guard<std::mutex> lk(qm);
            lines.push_back(s);
            qv.notify_one();
        }
        {
            std::lock_guard<std::mutex> lk(qm);
            eof = true;
            qv.notify_one();
        }
        std::this_thread::sleep_for(std::chrono::seconds(3));
        std::_Exit(0);
    }).detach();
    while (!quit) {
        std::string line;
        {
            std::unique_lock<std::mutex> lk(qm);
            qv.wait(lk, [&] { return eof || !lines.empty(); });
            if (lines.empty()) break;
            line = std::move(lines.front());
            lines.pop_front();
        }
        if (line.empty()) continue;
        json j;
        try {
            j = json::parse(line);
        } catch (const std::exception& e) {
            emit({{"ev", "error"}, {"error", std::string("bad command: ") + e.what()}});
            continue;
        }
        const std::string cmd = j.value("cmd", "");
        try {
            if (cmd == "load") player.load(inkbeat::pathFromUtf8(j.value("plan", "")), inkbeat::pathFromUtf8(j.value("library", "")));
            else if (cmd == "play") player.play(j.value("from", 0.0));
            else if (cmd == "stop") player.stop();
            else if (cmd == "mix") player.setMix(j.value("track", ""), j);
            else if (cmd == "master") player.setMaster(j.value("vol", 0.0));
            else if (cmd == "quit") quit = true;
            else emit({{"ev", "error"}, {"error", "unknown command: " + cmd}});
        } catch (const std::exception& e) {
            emit({{"ev", "error"}, {"error", e.what()}});
        }
    }
    quit = true;
    ticker.join();
    player.stop();
    player.closeDevice();
    emit({{"ev", "bye"}});
    std::_Exit(0);
}
