// prova_certio.cpp - checks of the parallel tail (docs/TRATTO_SERIALE_INTERNO.md), parallel build:
// par::sort against std::sort; the parallel binary writer against the serial one (same bytes);
// read_binary_body + binary_file_hash_ok against read_binary (same answer, same message, same
// certificate) on valid and damaged files. Exit status 0 when everything agrees.
#include "certio.hpp"
#include "team_archive.hpp"
#include "par_util.hpp"
#include "sha256_veloce.hpp"

#include <chrono>

#include <cstdio>
#include <random>
#include <unordered_map>

using namespace solver;

namespace {
int failures = 0;
void check(bool ok, const std::string& what) {
    if (!ok) {
        ++failures;
        std::printf("FAIL %s\n", what.c_str());
    }
}
Key random_key(std::mt19937_64& g) {
    Key k;
    k.white = std::uint32_t(g());
    k.black = std::uint32_t(g());
    k.kings = std::uint32_t(g());
    k.side = std::uint8_t(g() & 1);
    return k;
}
Certificate random_certificate(std::mt19937_64& g, bool np, std::size_t m, std::size_t u, std::size_t r, bool sorted) {
    Certificate c;
    c.abstract = false;
    c.np = np;
    c.goal = int(g() & 1);
    c.root = random_key(g);
    c.rules_hex = std::string(64, 'a');
    c.generator_hex = std::string(64, 'b');
    c.db = DbIdentity{DbKind::Kingsrow2, std::string(64, 'c')};
    for (std::size_t i = 0; i < r; ++i) {
        CertRef f;
        for (auto& b : f.hash) b = std::uint8_t(g());
        f.np = g() & 1;
        f.goal = int(g() & 1);
        f.root = random_key(g);
        c.refs.push_back(f);
    }
    for (std::size_t i = 0; i < u; ++i) c.exits.push_back(CertExit{random_key(g), std::uint32_t(r ? g() % r : 0)});
    for (std::size_t i = 0; i < m; ++i) {
        CertRecord x;
        x.genre = Genre(1 + g() % 3);
        x.key = random_key(g);
        if (x.genre == Genre::Scelta) x.witness = random_key(g);
        x.rank = np ? 0 : std::uint32_t(g());
        c.records.push_back(x);
    }
    if (sorted)
        std::sort(c.records.begin(), c.records.end(), [](const CertRecord& a, const CertRecord& b) { return a.key < b.key; });
    return c;
}
bool same(const Certificate& a, const Certificate& b) {
    if (a.np != b.np || a.goal != b.goal || !(a.root == b.root) || a.rules_hex != b.rules_hex ||
        a.generator_hex != b.generator_hex || a.db.kind != b.db.kind || a.db.hash_hex != b.db.hash_hex ||
        a.refs.size() != b.refs.size() || a.exits.size() != b.exits.size() || a.records.size() != b.records.size())
        return false;
    for (std::size_t i = 0; i < a.refs.size(); ++i)
        if (a.refs[i].hash != b.refs[i].hash || a.refs[i].np != b.refs[i].np || a.refs[i].goal != b.refs[i].goal ||
            !(a.refs[i].root == b.refs[i].root))
            return false;
    for (std::size_t i = 0; i < a.exits.size(); ++i)
        if (!(a.exits[i].key == b.exits[i].key) || a.exits[i].ref != b.exits[i].ref) return false;
    for (std::size_t i = 0; i < a.records.size(); ++i)
        if (a.records[i].genre != b.records[i].genre || !(a.records[i].key == b.records[i].key) ||
            !(a.records[i].witness == b.records[i].witness) || a.records[i].rank != b.records[i].rank)
            return false;
    return true;
}
// read_binary against the two parts used by the parallel self-check
void compare_readers(const std::string& bytes, unsigned threads, const std::string& what) {
    Certificate a, b;
    std::string ea, eb;
    const bool ra = read_binary(bytes, a, ea);
    bool rb = read_binary_body(bytes, b, eb, threads);
    if (rb && !binary_file_hash_ok(bytes)) rb = false, eb = "impronta del file";
    check(ra == rb && ea == eb, what + ": reader answers " + std::to_string(ra) + " '" + ea + "' vs " +
                                    std::to_string(rb) + " '" + eb + "'");
    if (ra && rb) check(same(a, b), what + ": decoded certificates differ");
}
}  // namespace

int main() {
    std::mt19937_64 g(20261118);
    // 0. fast SHA-256 against egdb_raw's, every length 0..300 and random splits; speed of both
    {
        std::string data(1 << 20, 'a');
        for (auto& ch : data) ch = char(g());
        for (std::size_t n = 0; n <= 300; ++n)
            check(sha::digest(std::string_view(data.data(), n)) == sha256(std::string_view(data.data(), n)),
                  "sha length " + std::to_string(n));
        for (int t = 0; t < 200; ++t) {
            const std::size_t n = g() % data.size();
            sha::Hasher h;
            for (std::size_t at = 0; at < n;) {
                const std::size_t step = std::min<std::size_t>(n - at, g() % 200);
                h.update(data.data() + at, step);
                at += step;
            }
            check(h.finish() == sha256(std::string_view(data.data(), n)), "sha split " + std::to_string(n));
        }
        std::string big(256u << 20, 'x');
        for (std::size_t i = 0; i < big.size(); i += 61) big[i] = char(g());
        auto t0 = std::chrono::steady_clock::now();
        const auto a = sha256(big);
        auto t1 = std::chrono::steady_clock::now();
        const auto b = sha::digest(big);
        auto t2 = std::chrono::steady_clock::now();
        check(a == b, "sha 256 MiB");
        const double s1 = std::chrono::duration<double>(t1 - t0).count(), s2 = std::chrono::duration<double>(t2 - t1).count();
        std::printf("sha256 egdb_raw %.0f MB/s, veloce %.0f MB/s\n", big.size() / s1 / 1e6, big.size() / s2 / 1e6);
    }
    // 0b. compact archive shard against a std::unordered_map, through growth, big ranks, absent keys
    {
        CompactArchive a;
        std::unordered_map<Key, CompactArchive::Record, KeyHash> ref;
        for (int i = 0; i < 300000; ++i) {
            const Key k = random_key(g);
            if (ref.count(k)) continue;
            CompactArchive::Record r;
            r.np = g() & 1;
            r.scelta = g() & 1;
            r.witness = r.scelta ? std::uint32_t(g()) & r.witness_mask() : 0;
            r.rank = r.np ? 0 : (g() % 10 == 0 ? std::uint32_t(g()) : std::uint32_t(g() % 20000));
            a.emplace_new(k, key_hash(k), r);
            ref[k] = r;
        }
        bool same_all = a.size() == ref.size();
        for (const auto& [k, r] : ref) {
            CompactArchive::Record x;
            same_all = same_all && a.get(k, key_hash(k), x) && x.np == r.np && x.scelta == r.scelta &&
                       x.witness == r.witness && x.rank == r.rank;
        }
        for (int i = 0; i < 100000; ++i) {
            const Key k = random_key(g);
            if (!ref.count(k)) same_all = same_all && !a.contains(k, key_hash(k));
        }
        std::size_t seen = 0;
        a.for_each([&](const Key& k, const CompactArchive::Record& r) {
            ++seen;
            same_all = same_all && ref.count(k) && ref.at(k).rank == r.rank;
        });
        check(same_all && seen == ref.size(), "compact archive");
        std::printf("compact archive: %zu records, %.1f bytes per record\n", a.size(), double(a.bytes()) / a.size());
    }
    // 1. parallel sort
    for (std::size_t n : {0ul, 1ul, 100ul, 65535ul, 65536ul, 300001ul, 1000003ul})
        for (unsigned t : {1u, 2u, 3u, 7u, 16u, 28u}) {
            std::vector<std::uint64_t> v(n);
            for (auto& x : v) x = g();
            auto w = v;
            par::sort(v, t, std::less<>());
            std::sort(w.begin(), w.end());
            check(v == w, "sort n=" + std::to_string(n) + " t=" + std::to_string(t));
            check(par::strictly_sorted(v, t, std::less<>()) == (std::adjacent_find(v.begin(), v.end()) == v.end()),
                  "strictly_sorted n=" + std::to_string(n));
        }
    // 2. writer and reader
    struct Shape { bool np; std::size_t m, u, r; bool sorted; };
    for (const Shape& s : {Shape{true, 0, 0, 0, true}, Shape{true, 1, 0, 0, true}, Shape{false, 2, 1, 1, false},
                           Shape{true, 65535, 0, 0, true}, Shape{true, 65536, 3, 2, false},
                           Shape{false, 65537, 70000, 3, false}, Shape{true, 300001, 5, 2, true},
                           Shape{false, 300001, 0, 0, false}}) {
        const Certificate c = random_certificate(g, s.np, s.m, s.u, s.r, s.sorted);
        const std::string name = "m=" + std::to_string(s.m) + " u=" + std::to_string(s.u) + " np=" + std::to_string(s.np);
        const std::string serial = write_binary(c);
        for (unsigned t : {2u, 3u, 7u, 28u}) {
            check(write_binary(c, t) == serial, "writer " + name + " t=" + std::to_string(t));
            compare_readers(serial, t, "valid " + name + " t=" + std::to_string(t));
        }
        // damaged copies: header byte, header hash, a record byte, the file hash, truncation, extension
        std::vector<std::pair<std::string, std::string>> damaged;
        auto flip = [&](std::size_t at) {
            std::string d = serial;
            if (at < d.size()) d[at] = char(d[at] ^ 0x5a);
            return d;
        };
        damaged.push_back({"version", flip(9)});
        damaged.push_back({"header field", flip(13)});
        damaged.push_back({"header hash", flip(40)});
        damaged.push_back({"first section byte", flip(256)});
        damaged.push_back({"middle byte", flip(serial.size() / 2)});
        damaged.push_back({"tail", flip(serial.size() - 36)});
        damaged.push_back({"file hash", flip(serial.size() - 1)});
        damaged.push_back({"truncated", serial.substr(0, serial.size() - 1)});
        damaged.push_back({"extended", serial + "x"});
        damaged.push_back({"tiny", serial.substr(0, 100)});
        for (const auto& [what, bytes] : damaged)
            for (unsigned t : {2u, 7u}) compare_readers(bytes, t, what + " " + name + " t=" + std::to_string(t));
    }
    // 3. files that pass every hash but break a later check: duplicate keys (order), bad genre
    {
        Certificate c = random_certificate(g, true, 70000, 2, 1, true);
        c.records[40000] = c.records[39999];
        compare_readers(write_binary(c), 7, "duplicate record");
        c = random_certificate(g, true, 70000, 2, 1, true);
        c.records[69999].genre = Genre(7);
        compare_readers(write_binary(c), 7, "bad genre");
        c = random_certificate(g, true, 10, 3, 1, true);
        c.exits[1].key = c.exits[0].key;
        compare_readers(write_binary(c), 7, "duplicate exit");
    }
    std::printf("%s (%d failures)\n", failures ? "PROVA_CERTIO FAILED" : "PROVA_CERTIO OK", failures);
    return failures ? 1 : 0;
}
