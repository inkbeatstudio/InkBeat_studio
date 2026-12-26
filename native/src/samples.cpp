#include <algorithm>
#include <atomic>
#include <cmath>
#include <map>
#include <mutex>
#include <optional>
#include <set>

#include "inkbeat/dsp.hpp"
#include "inkbeat/paths.hpp"
#include "inkbeat/render.hpp"

namespace inkbeat {

namespace fs = std::filesystem;

namespace {

std::string keyOf(const Zone& z) { return z.path.empty() ? z.file : z.path; }

struct Entry {
    std::once_flag once;
    std::unique_ptr<AudioData> data;
    fs::path path;
    fs::file_time_type stamp{};
    std::string error;
    std::atomic<bool> ready{false};
    bool reported = false;
};

}

struct SampleStore::Impl {
    fs::path project, library;
    double rate = 0;
    mutable std::mutex m;
    std::map<std::string, std::shared_ptr<Entry>> cache;

    std::optional<fs::path> resolve(const Zone& z) const {
        std::error_code ec;
        if (!z.path.empty())
            if (const fs::path direct = pathFromUtf8(z.path); fs::exists(direct, ec)) return direct;
        const std::string& f = z.file;
        const bool pack = f.rfind("pack:", 0) == 0;
        if (pack ? library.empty() : f.find(':') != std::string::npos) return std::nullopt;
        const fs::path root = fs::weakly_canonical(pack ? library : project / "samples");
        const fs::path p = fs::weakly_canonical(root / pathFromUtf8(pack ? f.substr(5) : f));
        if (p.native().rfind(root.native() + fs::path::preferred_separator, 0) != 0 || !fs::exists(p, ec)) return std::nullopt;
        return p;
    }

    std::shared_ptr<Entry> entry(const Zone& z) {
        std::lock_guard<std::mutex> lk(m);
        auto& e = cache[keyOf(z)];
        if (!e) e = std::make_shared<Entry>();
        return e;
    }

    void load(Entry& e, const Zone& z) const {
        std::call_once(e.once, [&] {
            try {
                if (const auto path = resolve(z)) {
                    std::error_code ec;
                    e.path = *path;
                    e.stamp = fs::last_write_time(*path, ec);
                    auto d = std::make_unique<AudioData>(readWav(*path));
                    if (rate > 0 && d->frames() && std::fabs(d->sampleRate - rate) > 1e-6) {
                        for (auto& ch : d->channels) ch = resampleSinc(ch, d->sampleRate, rate);
                        d->sampleRate = rate;
                    }
                    e.data = std::move(d);
                }
            } catch (const std::exception& x) {
                e.error = x.what();
            }
            e.ready = true;
        });
    }
};

SampleStore::SampleStore(fs::path projectDir, fs::path libraryDir, double decodeRate) : impl_(std::make_unique<Impl>()) {
    impl_->project = std::move(projectDir);
    impl_->library = std::move(libraryDir);
    impl_->rate = decodeRate;
}

SampleStore::~SampleStore() = default;

const AudioData* SampleStore::get(const Zone& z, RenderReport& report) {
    const auto e = impl_->entry(z);
    impl_->load(*e, z);
    if (!e->data && !e->reported) {
        e->reported = true;
        if (!e->error.empty()) report.warnings.push_back("sample unreadable: " + e->error);
        ++report.missingSamples;
        report.warnings.push_back("sample not found: " + keyOf(z));
    }
    return e->data.get();
}

void SampleStore::preload(const Zone& z) {
    const auto e = impl_->entry(z);
    impl_->load(*e, z);
}

void SampleStore::refresh(const Project& project) {
    std::set<std::string> used;
    for (const Track& t : project.tracks)
        for (const Zone& z : t.inst.multi.zones) used.insert(keyOf(z));
    std::lock_guard<std::mutex> lk(impl_->m);
    for (auto it = impl_->cache.begin(); it != impl_->cache.end();) {
        Entry& e = *it->second;
        std::error_code ec;
        const bool stale = !e.data || fs::last_write_time(e.path, ec) != e.stamp || ec;
        it = !used.count(it->first) || stale ? impl_->cache.erase(it) : std::next(it);
    }
}

bool SampleStore::matches(const fs::path& projectDir, const fs::path& libraryDir, double decodeRate) const {
    return impl_->project == projectDir && impl_->library == libraryDir && std::fabs(impl_->rate - decodeRate) < 1e-6;
}

size_t SampleStore::loaded() const {
    std::lock_guard<std::mutex> lk(impl_->m);
    return static_cast<size_t>(std::count_if(impl_->cache.begin(), impl_->cache.end(), [](const auto& x) { return x.second->ready.load(); }));
}

std::vector<Zone> zonesInOrder(const Project& project, double fromBeat) {
    std::vector<std::pair<double, const Zone*>> all;
    for (const Track& t : project.tracks) {
        if (t.inst.kind != InstrumentKind::Multi) continue;
        std::set<std::pair<int, int>> done;
        std::vector<const Note*> notes;
        for (const Note& n : t.notes) notes.push_back(&n);
        const auto when = [&](const Note* n) { return n->beat >= fromBeat ? n->beat : n->beat + 1e9; };
        std::stable_sort(notes.begin(), notes.end(), [&](const Note* a, const Note* b) { return when(a) < when(b); });
        for (const Note* n : notes) {
            const int v = static_cast<int>(std::floor(n->velocity + 0.5));
            if (!done.insert({n->pitch, v}).second) continue;
            for (const Zone& z : t.inst.multi.zones)
                if (n->pitch >= z.lo && n->pitch <= z.hi && v >= z.vlo && v <= z.vhi) all.push_back({when(n), &z});
        }
    }
    std::stable_sort(all.begin(), all.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    std::vector<Zone> out;
    std::set<std::string> seen;
    for (const auto& [t, z] : all)
        if (seen.insert(keyOf(*z)).second) out.push_back(*z);
    return out;
}

}
