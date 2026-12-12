// Unit tests of egdb that need no real database.
//   egdb_unit_tests                     bit tricks, index, unrank, combinations
//   egdb_unit_tests --synthetic <dir>   + egdb vs egdb_raw on the synthetic db2..db7
//                                         written by egdb_raw's unit tests (UNKNOWN in the
//                                         data, '.' lines, NOT_STORED)
#include "internal.hpp"
#include "crc32c.hpp"

#include "egdb_raw/format.hpp"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <thread>
#include <vector>
#include <iostream>
#include <random>
#include <string>
#include <poll.h>
#include <sys/inotify.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

namespace raw = egdb_raw;
namespace fmt = egdb_raw::format;
using namespace egdb::detail;

namespace {

int g_failures = 0;
#define CHECK(cond)                                                                    \
    do {                                                                               \
        if (!(cond)) {                                                                 \
            ++g_failures;                                                              \
            std::cerr << __FILE__ << ":" << __LINE__ << ": CHECK failed: " #cond "\n"; \
        }                                                                              \
    } while (0)

std::uint32_t pext_ref(std::uint32_t x, std::uint32_t m) {
    std::uint32_t r = 0;
    int j = 0;
    for (int i = 0; i < 32; ++i) {
        if ((m >> i) & 1u) r |= ((x >> i) & 1u) << j++;
    }
    return r;
}
std::uint32_t pdep_ref(std::uint32_t x, std::uint32_t m) {
    std::uint32_t r = 0;
    int j = 0;
    for (int i = 0; i < 32; ++i) {
        if ((m >> i) & 1u) r |= ((x >> j++) & 1u) << i;
    }
    return r;
}

raw::Position random_raw(std::mt19937_64& rng, const raw::Material& m, raw::Color c) {
    raw::Position p;
    std::uint32_t used = 0;
    auto place = [&](int count, std::uint32_t allowed, std::uint32_t& colour, bool king) {
        for (int i = 0; i < count; ++i) {
            int b;
            do b = static_cast<int>(rng() % 32);
            while (((used >> b) & 1u) || !((allowed >> b) & 1u));
            used |= 1u << b;
            colour |= 1u << b;
            if (king) p.kings |= 1u << b;
        }
    };
    place(m.bm, 0x0FFFFFFFu, p.black, false);  // egdb layout: black men not on bits 28..31
    place(m.wm, 0xFFFFFFF0u, p.white, false);
    place(m.bk, 0xFFFFFFFFu, p.black, true);
    place(m.wk, 0xFFFFFFFFu, p.white, true);
    p.to_move = c;
    return p;
}

void test_bits() {
    std::mt19937_64 rng(1);
    // core <-> egdb layout, square by square
    for (int n = 1; n <= 32; ++n) {
        CHECK(egdb::core_to_egdb_mask(1u << (n - 1)) == 1u << raw::square_to_bit(n));
        CHECK(egdb::egdb_to_core_mask(1u << raw::square_to_bit(n)) == 1u << (n - 1));
    }
    for (int i = 0; i < 200000; ++i) {
        const std::uint32_t x = static_cast<std::uint32_t>(rng()), m = static_cast<std::uint32_t>(rng() & rng());
        CHECK(rev32(x) == fmt::rev32(x));
        CHECK(pext32(x, m) == pext_ref(x, m));
        CHECK(pdep32(x, m) == pdep_ref(x, m));
        CHECK(egdb::egdb_to_core_mask(egdb::core_to_egdb_mask(x)) == x);
    }
    // binomials
    for (int n = 0; n <= 32; ++n)
        for (int k = 0; k < 8; ++k) CHECK(kBinom.c[n][k] == fmt::bicoef(n, k));
    // colex / unrank / next_combination: all k-subsets of n bits in colex order
    for (std::uint32_t x = 0; x < 16; ++x) CHECK(kColex4[x] == colex(x));
    for (int n = 1; n <= 12; ++n) {
        for (int k = 1; k <= std::min(n, 5); ++k) {
            std::uint32_t x = (1u << k) - 1, count = 0;
            while (x < (1u << n)) {
                CHECK(colex(x) == count);
                CHECK(colex5(x) == count);
                CHECK(colex_bytes(x) == count);
                CHECK(colex_unrank(count, k) == x);
                ++count;
                x = next_combination(x);
            }
            CHECK(count == kBinom.c[n][k]);
        }
    }
    std::cout << "  bits, binomials, combinations: ok\n";
}

void test_image_crc() {
    CHECK(image_crc_update(0, "123456789", 9) == 0xe3069283u);
    CHECK(image_crc_soft(0, "123456789", 9) == 0xe3069283u);
    std::mt19937 rng(19);
    std::vector<unsigned char> data((1u << 20) + 80);
    for (auto& v : data) v = static_cast<unsigned char>(rng());
    for (int offset = 0; offset < 8; ++offset) {
        for (std::size_t n : {0u, 1u, 7u, 8u, 9u, 31u, 1024u, (1u << 20), (1u << 20) + 17u}) {
            const auto seed = static_cast<std::uint32_t>(rng());
            const auto want = image_crc_soft(seed, data.data() + offset, n);
            CHECK(image_crc_update(seed, data.data() + offset, n) == want);
            const auto half = n / 2;
            CHECK(image_crc_update(image_crc_update(seed, data.data() + offset, half), data.data() + offset + half, n - half) == want);
        }
    }
}

// The index function of egdb against egdb_raw's (trusted) on random positions
// of every slice of 2..10 pieces, both orientations; unrank inverts it.
void test_index() {
    std::mt19937_64 rng(2);
    std::size_t n = 0;
    for (int pieces = 2; pieces <= 10; ++pieces) {
        for (const raw::Material& rm : fmt::normalized_slices(pieces)) {
            const egdb::Material m{rm.bm, rm.bk, rm.wm, rm.wk};
            const SliceDesc d = make_slice_desc(m);
            CHECK(d.size == fmt::slice_size(rm));
            for (int t = 0; t < 3000; ++t) {
                const raw::Position p = random_raw(rng, rm, raw::Color::Black);
                const fmt::Pieces pc = fmt::split(p);
                const std::uint64_t want = fmt::slice_index(pc);
                for (std::uint32_t mask : {pc.bm, pc.bk, pc.wm, pc.wk}) CHECK(colex_bytes(mask) == colex(mask));
                const std::uint64_t got = slice_index(d, pc.bm, pc.bk, pc.wm, pc.wk, rev32(pc.bm), rev32(pc.wm));
                CHECK(got == want);
                const raw::Position u = egdb::Database::unrank_raw(m, raw::Color::Black, want);
                CHECK(u.black == p.black && u.white == p.white && u.kings == p.kings);
                ++n;
            }
        }
    }
    std::cout << "  index function and unrank on " << n << " positions of all 210 slices: ok\n";
}

// egdb vs egdb_raw on the synthetic database: every position of every slice
// of 2..5 pieces through the cursor and every lookup entry point; random
// positions of 6 and 7 pieces.
void test_synthetic(const std::string& dir, const std::string& image = "") {
    auto rdb = raw::Database::open(dir);
    for (int flat : {0, 5}) {
        egdb::Options o;
        o.flat_max_pieces = flat;
        o.index_image = image;
        auto fdb = egdb::Database::open(dir, o);
        CHECK(fdb->manifest_sha256() == rdb->manifest().sha256_hex);
        if (!image.empty()) CHECK(fdb->memory().image_state == (flat == 0 ? 2 : 1));  // built by the first open, mapped by the second
        fdb->lookup_batch(nullptr, 0, nullptr);
        // Nonzero output origins, including a refill boundary and the end of
        // a compressed slice: the destination is always a small, independent buffer.
        const egdb::Material range_material{2, 0, 2, 0};
        const std::uint64_t range_size = egdb::Database::slice_size(range_material);
        for (std::uint64_t begin : {1ull, 4095ull, 4096ull, static_cast<unsigned long long>(range_size - 37)}) {
            std::uint8_t values[37];
            fdb->decode_values(range_material, raw::Color::Black, begin, begin + 37, values);
            for (std::uint64_t j = 0; j < 37; ++j)
                CHECK(static_cast<egdb::Value>(values[j]) == egdb::from_raw(rdb->lookup(
                    egdb::Database::unrank_raw(range_material, raw::Color::Black, begin + j))));
        }
        std::size_t n = 0, bad = 0, unknown = 0, not_stored = 0;
        auto compare = [&](const raw::Position& rp) {
            raw::Result r;
            try {
                r = rdb->lookup(rp);
            } catch (const std::invalid_argument&) {
                return;
            }
            const dama::Position cp = egdb::from_raw(rp);
            const egdb::Value want = egdb::from_raw(r);
            egdb::Value batch;
            fdb->lookup_batch(&cp, 1, &batch);
            const egdb::Value c = fdb->lookup_if_cheap(cp);
            if (fdb->lookup(cp) != want || fdb->lookup(rp) != want || fdb->finish(fdb->prepare(cp)) != want || batch != want ||
                (c != egdb::Value::NotCheap && c != want)) {
                if (bad++ < 5) std::cerr << "  synthetic mismatch: raw " << raw::result_name(r) << "\n";
            }
            unknown += want == egdb::Value::Unknown;
            not_stored += want == egdb::Value::NotStored;
            ++n;
        };
        for (int pieces = 2; pieces <= 5; ++pieces) {
            for (const raw::Material& rm : fmt::normalized_slices(pieces)) {
                const egdb::Material m{rm.bm, rm.bk, rm.wm, rm.wk};
                for (raw::Color c : {raw::Color::Black, raw::Color::White}) {
                    // exhaustive: every slice up to 3 pieces and the compressed 4-piece slice 2,0,2,0
                    const bool all = pieces <= 3 || (m == egdb::Material{2, 0, 2, 0});
                    if (fdb->stored(m, c) && all) {
                        egdb::Cursor cur(*fdb, m, c);
                        while (cur.next()) {
                            const raw::Position rp = cur.raw_position();
                            if (egdb::from_raw(rdb->lookup(rp)) != cur.value()) ++bad;
                            if (fmt::slice_index(fmt::split(rp)) != cur.index()) ++bad;
                            compare(rp);
                        }
                    } else {
                        std::mt19937_64 rng(3);
                        for (int t = 0; t < 1000; ++t) compare(random_raw(rng, rm, c));
                    }
                }
            }
        }
        std::mt19937_64 rng(4);
        for (int pieces = 6; pieces <= 7; ++pieces) {
            for (const raw::Material& rm : fmt::normalized_slices(pieces)) {
                for (int t = 0; t < 300; ++t) {
                    raw::Material m = rm;
                    if (rng() & 1) m = raw::Material{rm.wm, rm.wk, rm.bm, rm.bk};
                    compare(random_raw(rng, m, (rng() & 1) ? raw::Color::White : raw::Color::Black));
                }
            }
        }
        // 8 pieces (not loaded), no pieces, too many per side
        compare(random_raw(rng, raw::Material{4, 0, 4, 0}, raw::Color::Black));
        compare(random_raw(rng, raw::Material{0, 0, 2, 0}, raw::Color::Black));
        compare(random_raw(rng, raw::Material{0, 0, 2, 0}, raw::Color::White));
        compare(random_raw(rng, raw::Material{6, 0, 1, 0}, raw::Color::White));
        CHECK(bad == 0);
        CHECK(unknown > 0);
        CHECK(not_stored > 0);
        std::cout << "  synthetic database (flat " << flat << (image.empty() ? "" : ", index image") << "): " << n << " positions, " << unknown << " UNKNOWN, "
                  << not_stored << " NOT_STORED, " << bad << " mismatches\n";
    }
}

void test_accelerator(const std::string& dir) {
  for (bool men : {false, true}) {
   for (int target : {0, 4}) {
    egdb::Options o;
    o.flat_max_pieces = 0;
    o.flat_men_only = men;
    o.direct_prefetch_lines = 2;
    auto original = egdb::Database::open(dir, o);
    auto trusted = raw::Database::open(dir);
    const std::string path = dir + "/accelerator.test";
    original->build_accelerator(path, 1, target);
    o.accelerator_path = path;
    auto mapped = egdb::Database::open(dir, o);
    o.accelerator_huge_copy = true;
    o.accelerator_flat_huge_copy = true;
    o.accelerator_checkpoint_huge_copy = true;
    auto copied = egdb::Database::open(dir, o);
    CHECK(mapped->memory().accelerator_bytes > 0);
    CHECK(mapped->impl().use_direct == (target != 0));
    if (men) CHECK(mapped->memory().flat_bytes > 0);
    else if (target) CHECK(mapped->memory().direct_bytes > 0);
    std::uint64_t checked = 0;
    for (int pieces = 2; pieces <= 3; ++pieces) {
        for (const auto& rm : fmt::normalized_slices(pieces)) {
            egdb::Material m{rm.bm, rm.bk, rm.wm, rm.wk};
            for (raw::Color c : {raw::Color::Black, raw::Color::White}) {
                if (!mapped->stored(m, c)) continue;
                std::vector<dama::Position> ps;
                std::vector<egdb::Value> expected;
                egdb::Cursor cursor(*original, m, c);
                while (cursor.next()) {
                    const auto p = cursor.position();
                    const auto v = egdb::from_raw(trusted->lookup(egdb::to_raw(p)));
                    CHECK(mapped->lookup(p) == v);
                    CHECK(copied->lookup(p) == v);
                    CHECK(mapped->lookup(egdb::to_raw(p)) == v);
                    CHECK(mapped->finish(mapped->prepare(p)) == v);
                    CHECK(mapped->lookup_if_cheap(p) == v);
                    ps.push_back(p); expected.push_back(v); ++checked;
                }
                std::vector<egdb::Value> got(ps.size());
                mapped->lookup_batch(ps.data(), ps.size(), got.data());
                CHECK(got == expected);
            }
        }
    }
    // Different flat layout must never silently map an incompatible cache.
    o.flat_max_pieces = 5;
    bool rejected = false;
    try { auto bad = egdb::Database::open(dir, o); } catch (const raw::FormatError&) { rejected = true; }
    CHECK(rejected);
    std::remove(path.c_str());
    std::cout << "  shared index (target " << target << ", flat men " << men << "): " << checked << " exhaustive values vs egdb_raw\n";
   }
  }
}

// Options::index_image: built once, then mapped; refused and rebuilt when it does
// not match the files or is damaged; not written where it cannot be; built once
// by threads opening together; never combined with an accelerator.
void test_index_image(const std::string& dir) {
    const std::string image = dir + ".image";  // next to the database directory, not in it
    // Misconfiguration must never replace a source file with a cache image.
    for (const char* suffix : {".idx1", ".cpr1"}) {
        const std::string copy = dir + ".source_target";
        std::filesystem::remove_all(copy);
        std::filesystem::copy(dir, copy, std::filesystem::copy_options::recursive);
        const std::string target = copy + "/db2" + suffix;
        auto bytes = [&] {
            std::ifstream in(target, std::ios::binary);
            return std::string(std::istreambuf_iterator<char>(in), {});
        };
        const std::string before = bytes();
        egdb::Options o;
        o.index_image = target;
        bool refused = false;
        try { egdb::Database::open(copy, o); }
        catch (const std::invalid_argument&) { refused = true; }
        catch (const std::exception&) {}
        CHECK(refused);
        CHECK(bytes() == before);
        std::filesystem::remove_all(copy);
    }
    std::remove(image.c_str());
    test_synthetic(dir, image);  // flat 0 builds it (state 2), flat 5 maps it (state 1): all entry points vs egdb_raw
    auto state = [&](const std::string& path) {
        egdb::Options o;
        o.index_image = path;
        return egdb::Database::open(dir, o)->memory().image_state;
    };
    CHECK(state(image) == 1);
    {
        // The private THP copy of the tables and the shared mapping: same answers.
        auto rdb = raw::Database::open(dir);
        for (int variant = 0; variant < 2; ++variant) {
            egdb::Options o;
            o.index_image = image;
            o.flat_max_pieces = 0;
            o.index_image_huge_copy = variant == 0;
            auto db = egdb::Database::open(dir, o);
            CHECK(db->memory().image_state == 1);
            std::mt19937_64 rng(8);
            std::size_t bad = 0;
            for (int pieces = 2; pieces <= 7; ++pieces)
                for (const raw::Material& rm : fmt::normalized_slices(pieces))
                    for (int t = 0; t < 200; ++t) {
                        const raw::Position p = random_raw(rng, rm, (rng() & 1) ? raw::Color::White : raw::Color::Black);
                        bad += db->lookup(p) == egdb::from_raw(rdb->lookup(p)) ? 0 : 1;
                    }
            CHECK(bad == 0);
        }
    }
    {
        egdb::Options o;
        o.index_image = image;
        auto db = egdb::Database::open(dir, o);
        CHECK(db->memory().image_bytes > 0);
        CHECK(db->memory().index_bytes < 64 * 1024);  // only the subslice table is private
    }
    // Another max_pieces: a different index, so the image is rebuilt.
    {
        egdb::Options o;
        o.index_image = image;
        o.max_pieces = 6;
        CHECK(egdb::Database::open(dir, o)->memory().image_state == 2);
        CHECK(state(image) == 2);  // and back
    }
    // Damaged images: never used, rewritten.
    auto damage = [&](std::uint64_t offset, const std::string& bytes, bool truncate) {
        std::fstream f(image, std::ios::in | std::ios::out | std::ios::binary);
        f.seekp(static_cast<std::streamoff>(offset));
        f.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
        f.close();
        if (truncate) std::filesystem::resize_file(image, std::filesystem::file_size(image) - 4096);
    };
    damage(0, "X", false);  // magic
    CHECK(state(image) == 2);
    damage(0, "", true);  // truncated
    CHECK(state(image) == 2);
    // An interior table byte (a valid-but-different permutation also changes answers).
    // Descriptor/bounds checks alone used to accept each of these corruptions.
    for (int field : {17, 18, 19}) {  // starts_at, meta_at, buckets_at
        std::ifstream in(image, std::ios::binary);
        std::uint64_t h[24];
        in.read(reinterpret_cast<char*>(h), sizeof h);
        in.seekg(static_cast<std::streamoff>(h[field]));
        char byte = 0;
        in.get(byte);
        in.close();
        damage(h[field], std::string(1, static_cast<char>(byte ^ 1)), false);
        CHECK(state(image) == 2);
    }
    {
        // A single-valued subslice has no table to make a bad value fail later.
        std::ifstream in(image, std::ios::binary);
        std::uint64_t h[24];
        in.read(reinterpret_cast<char*>(h), sizeof h);
        bool changed = false;
        std::uint64_t changed_sub = 0;
        for (std::uint64_t i = 0; i < h[11]; ++i) {
            in.seekg(static_cast<std::streamoff>(h[16] + i * 48));
            char kind = -1, value = 0;
            in.get(kind); in.get(value);
            if (kind == 0) {
                damage(h[16] + i * 48 + 1, std::string(1, static_cast<char>(value ^ 1)), false);
                changed = true;
                changed_sub = i;
                break;
            }
        }
        CHECK(changed);
        CHECK(state(image) == 2);
        // Check an actual answer in precisely the record whose value was flipped.
        egdb::Options plain;
        plain.flat_max_pieces = 0;
        auto source = egdb::Database::open(dir, plain);
        plain.index_image = image;
        auto checked = egdb::Database::open(dir, plain);
        auto trusted = raw::Database::open(dir);
        bool compared = false;
        for (const SliceDesc& d : source->impl().slices) for (int c = 0; c < 2; ++c) {
            if (d.sub[c] < 0 || changed_sub < static_cast<std::uint64_t>(d.sub[c])) continue;
            const std::uint64_t k = changed_sub - static_cast<std::uint64_t>(d.sub[c]);
            if (k * fmt::kSubslice >= d.size) continue;
            const auto p = egdb::Database::unrank_raw(d.m, static_cast<raw::Color>(c), k * fmt::kSubslice);
            CHECK(checked->lookup(p) == egdb::from_raw(trusted->lookup(p)));
            compared = true;
        }
        CHECK(compared);
    }
    {
        // A subslice record whose stream ends beyond its file: refused, not interpreted.
        std::ifstream in(image, std::ios::binary);
        std::uint64_t h[24];
        in.read(reinterpret_cast<char*>(h), sizeof h);
        const std::uint64_t subs_at = h[16];  // magic version size sub_rec line seg bits maxp maxl files slices subs blocks buckets files_at slices_at subs_at
        const std::uint64_t subs = h[11];
        in.close();
        // stream_end is the last field of each 48-byte record: set it to 2^60 in every record.
        std::string big(8, '\0');
        const std::uint64_t v = std::uint64_t{1} << 60;
        std::memcpy(big.data(), &v, 8);
        for (std::uint64_t i = 0; i < subs; ++i) damage(subs_at + i * 48 + 40, big, false);
        CHECK(state(image) == 2);
    }
    // The source changed (a .idx1 rewritten with the same content: new ctime): not used.
    {
        const std::string idx = dir + "/db5.idx1";
        std::ifstream in(idx, std::ios::binary);
        std::stringstream ss;
        ss << in.rdbuf();
        in.close();
        std::ofstream out(idx, std::ios::binary | std::ios::trunc);
        out << ss.str();
        out.close();
        CHECK(state(image) == 2);
        CHECK(state(image) == 1);
    }
    // Where it cannot be written: works without it.
    CHECK(state(dir + "/no/such/directory/image") == 3);
    // Deterministic source change while waiting for the builder lock. IN_OPEN of
    // the last .cpr1 means all index identities have already been recorded.
    {
        const std::string raced = image + ".race";
        auto lock = std::make_unique<ImageLock>(raced + ".lock");
        CHECK(lock->held());
        const int events = ::inotify_init1(IN_CLOEXEC | IN_NONBLOCK);
        CHECK(events >= 0);
        CHECK(::inotify_add_watch(events, (dir + "/db7.cpr1").c_str(), IN_OPEN) >= 0);
        bool refused = false;
        std::thread opener([&] {
            try { state(raced); }
            catch (const raw::FormatError&) { refused = true; }
        });
        pollfd ready{events, POLLIN, 0};
        CHECK(::poll(&ready, 1, 10000) == 1);
        const std::string idx = dir + "/db5.idx1";
        std::ifstream in(idx, std::ios::binary);
        const std::string text((std::istreambuf_iterator<char>(in)), {});
        in.close();
        std::ofstream out(idx + ".new", std::ios::binary);
        out << text;
        out.close();
        std::filesystem::rename(idx + ".new", idx);
        lock.reset();
        opener.join();
        ::close(events);
        CHECK(refused);
        std::remove(raced.c_str());
        std::remove((raced + ".lock").c_str());
        CHECK(state(image) == 2);  // source identity changed
    }
    {
        // Atomic replacement leaves a running reader pinned to the old complete inode.
        egdb::Options o;
        o.flat_max_pieces = 0;
        o.index_image = image;
        auto running = egdb::Database::open(dir, o);
        auto trusted = raw::Database::open(dir);
        std::filesystem::copy_file(image, image + ".new", std::filesystem::copy_options::overwrite_existing);
        std::filesystem::rename(image + ".new", image);
        damage(0, "X", false);  // only the NEW inode
        CHECK(state(image) == 2);
        std::mt19937_64 rng(16);
        for (int i = 0; i < 1000; ++i) {
            const auto p = random_raw(rng, {2, 0, 2, 0}, raw::Color::Black);
            CHECK(running->lookup(p) == egdb::from_raw(trusted->lookup(p)));
        }
    }
    // A crashed builder's partial file is ignored. A leftover symlink with the
    // old predictable temporary name must never be followed/truncated.
    {
        const std::string victim = image + ".victim";
        const std::string stale = image + ".tmp." + std::to_string(::getpid());
        { std::ofstream out(victim); out << "untouched"; }
        std::filesystem::create_symlink(victim, stale);
        { std::ofstream out(image + ".tmp.abandoned"); out << "partial"; }
        std::remove(image.c_str());
        CHECK(state(image) == 2);
        std::ifstream in(victim);
        std::string text; in >> text;
        CHECK(text == "untouched");
        std::remove(stale.c_str());
        std::remove(victim.c_str());
        std::remove((image + ".tmp.abandoned").c_str());
    }
    // Processes opening together: one publishes, all others map a complete file.
    std::remove(image.c_str());
    {
        std::vector<pid_t> children;
        for (int i = 0; i < 8; ++i) {
            const pid_t child = ::fork();
            CHECK(child >= 0);
            if (child == 0) {
                ::alarm(20);
                try { ::_exit(state(image)); } catch (...) { ::_exit(9); }
            }
            if (child > 0) children.push_back(child);
        }
        int built = 0, mapped = 0;
        for (pid_t child : children) {
            int status = 0;
            CHECK(::waitpid(child, &status, 0) == child);
            CHECK(WIFEXITED(status));
            if (WIFEXITED(status)) { built += WEXITSTATUS(status) == 2; mapped += WEXITSTATUS(status) == 1; }
        }
        CHECK(built == 1 && mapped == 7);
    }
    // Threads opening together: one builds, the others map.
    std::remove(image.c_str());
    {
        std::vector<int> states(8);
        std::vector<std::thread> th;
        for (int t = 0; t < 8; ++t) th.emplace_back([&, t] { states[static_cast<std::size_t>(t)] = state(image); });
        for (auto& x : th) x.join();
        CHECK(std::count(states.begin(), states.end(), 2) == 1);
        CHECK(std::count(states.begin(), states.end(), 1) == 7);
    }
    {
        // The same image in unnamed shmem, including the small-image alignment
        // path. Closing its fd must not invalidate an already opened reader.
        const int fd = ::memfd_create("egdb-image-test", MFD_CLOEXEC);
        CHECK(fd >= 0);
        if (fd >= 0) {
            const std::string path = "/proc/self/fd/" + std::to_string(fd);
            {
                std::ifstream in(image, std::ios::binary);
                std::ofstream out(path, std::ios::binary | std::ios::trunc);
                out << in.rdbuf(); out.close();
                CHECK(out.good());
            }
            egdb::Options o;
            o.flat_max_pieces = 0;
            o.index_image = path;
            auto mapped = egdb::Database::open(dir, o);
            CHECK(mapped->memory().image_state == 1);
            ::close(fd);
            auto trusted = raw::Database::open(dir);
            std::mt19937_64 rng(56);
            for (int i = 0; i < 1000; ++i) {
                const auto p = random_raw(rng, {2, 0, 2, 0}, raw::Color::Black);
                CHECK(mapped->lookup(p) == egdb::from_raw(trusted->lookup(p)));
            }
        }
    }
    {
        egdb::Options o;
        o.index_image = image;
        o.accelerator_path = image + ".acc";
        bool refused = false;
        try {
            egdb::Database::open(dir, o);
        } catch (const std::invalid_argument&) {
            refused = true;
        }
        CHECK(refused);
    }
    std::remove(image.c_str());
    std::remove((image + ".lock").c_str());
    std::cout << "  index image: built, mapped, rebuilt when stale or damaged, built once by 8 threads\n";
}

}  // namespace

int main(int argc, char** argv) {
    try {
        test_image_crc();
        test_bits();
        test_index();
        if (argc == 3 && std::string(argv[1]) == "--synthetic") {
            test_synthetic(argv[2]);
            test_accelerator(argv[2]);
            test_index_image(argv[2]);
        }
    } catch (const std::exception& e) {
        std::cerr << "exception: " << e.what() << "\n";
        return 1;
    }
    if (g_failures != 0) {
        std::cout << "FAILED: " << g_failures << "\n";
        return 1;
    }
    std::cout << "OK\n";
    return 0;
}
