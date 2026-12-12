#include "certio.hpp"

#include "egdb_raw/format.hpp"

#include <algorithm>
#include <map>
#ifdef SOLVER_PARALLEL
#include "par_util.hpp"
#include "sha256_veloce.hpp"

#include <atomic>
#include <cstring>
#include <memory>
#include <thread>
#endif

namespace solver {

namespace {

constexpr std::uint64_t BK = 65536;

void put_u16(std::string& s, std::size_t off, std::uint16_t v) {
    s[off] = char(v >> 8);
    s[off + 1] = char(v);
}
void put_u32(std::string& s, std::size_t off, std::uint32_t v) {
    for (int i = 0; i < 4; ++i) s[off + i] = char(v >> (24 - 8 * i));
}
void put_u64(std::string& s, std::size_t off, std::uint64_t v) {
    for (int i = 0; i < 8; ++i) s[off + i] = char(v >> (56 - 8 * i));
}
std::uint64_t get_u64(const std::string& s, std::size_t off) {
    std::uint64_t v = 0;
    for (int i = 0; i < 8; ++i) v = (v << 8) | std::uint8_t(s[off + i]);
    return v;
}
std::uint32_t get_u32(const std::string& s, std::size_t off) {
    std::uint32_t v = 0;
    for (int i = 0; i < 4; ++i) v = (v << 8) | std::uint8_t(s[off + i]);
    return v;
}
void put_key(std::string& s, std::size_t off, const Key& k) {
    auto b = k.bytes();
    for (int i = 0; i < 13; ++i) s[off + i] = char(b[i]);
}
Key get_key(const std::string& s, std::size_t off) {
    return Key::from_bytes(reinterpret_cast<const std::uint8_t*>(s.data() + off));
}
std::uint64_t section_bytes(std::uint64_t n, std::uint64_t L) { return n * L + ((n + BK - 1) / BK) * 32; }

// Appends a section of n records of L bytes, produced by fill(i, buffer+off).
template <class F>
void append_section(std::string& out, std::uint64_t n, std::uint64_t L, F fill) {
    for (std::uint64_t b = 0; b < n; b += BK) {
        std::uint64_t m = std::min(BK, n - b);
        std::string block(m * L, '\0');
        for (std::uint64_t i = 0; i < m; ++i) fill(b + i, block, i * L);
        out += block;
        auto h = sha256(block);
        out.append(reinterpret_cast<const char*>(h.data()), 32);
    }
}

std::uint8_t db_code(DbKind k) {
    switch (k) {
        case DbKind::Kingsrow2: return 1;
        case DbKind::Finta: return 2;
        default: return 0;
    }
}

}  // namespace

std::string write_text(const Certificate& c, const Instance& inst) {
    std::string o = "CERTIFICATO 1\n";
    o += std::string("istanza ") + (c.abstract ? "astratta" : "dama") + "\n";
    o += std::string("tipo ") + (c.np ? "NON_PERDE" : "PERDE") + "\n";
    o += std::string("obiettivo ") + side_char(c.goal) + "\n";
    o += "radice " + inst.text(c.root) + "\n";
    if (!c.abstract) {
        o += "regole " + c.rules_hex + "\n";
        if (!c.generator_hex.empty()) o += "generatore " + c.generator_hex + "\n";
    }
    o += "database " + c.db.text() + "\n";
    for (std::size_t i = 0; i < c.refs.size(); ++i) {
        const auto& r = c.refs[i];
        o += "rif " + std::to_string(i + 1) + " sha256:" + to_hex(r.hash) + (r.np ? " NON_PERDE " : " PERDE ") +
             side_char(r.goal) + " " + inst.text(r.root) + "\n";
    }
    for (const auto& e : c.exits) o += "uscita " + inst.text(e.key) + " " + std::to_string(e.ref + 1) + "\n";
    for (const auto& r : c.records) {
        switch (r.genre) {
            case Genre::Scelta: o += "scelta " + inst.text(r.key) + " " + inst.text(r.witness); break;
            case Genre::Tutte: o += "tutte " + inst.text(r.key); break;
            case Genre::Foglia: o += "foglia " + inst.text(r.key); break;
        }
        if (!c.np) o += " rango " + std::to_string(r.rank);
        o += "\n";
    }
    o += "fine\n";
    return o;
}

std::string write_binary(const Certificate& c) {
    std::vector<CertRef> refs = c.refs;
    std::vector<std::size_t> order(refs.size());
    for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) { return refs[a].hash < refs[b].hash; });
    std::vector<std::uint32_t> newidx(refs.size());
    for (std::size_t i = 0; i < order.size(); ++i) newidx[order[i]] = std::uint32_t(i);
    std::vector<CertExit> exits = c.exits;
    for (auto& e : exits) e.ref = newidx[e.ref];
    std::sort(exits.begin(), exits.end(), [](const CertExit& a, const CertExit& b) { return a.key < b.key; });
    std::vector<CertRecord> recs = c.records;
    std::sort(recs.begin(), recs.end(), [](const CertRecord& a, const CertRecord& b) { return a.key < b.key; });

    const std::uint64_t R = refs.size(), U = exits.size(), M = recs.size();
    const std::uint64_t off_r = 256, off_u = off_r + section_bytes(R, 64), off_m = off_u + section_bytes(U, 20);
    const std::uint64_t total = off_m + section_bytes(M, 32) + 40;
    std::string out(256, '\0');
    std::memcpy(out.data(), "DAMACERT", 8);
    put_u16(out, 8, 1);
    out[10] = 1;
    out[11] = c.np ? 1 : 2;
    out[12] = char(c.goal);
    out[13] = 0;
    out[14] = char(db_code(c.db.kind));
    put_key(out, 16, c.root);
    std::uint8_t tmp[32];
    if (from_hex(c.rules_hex, tmp, 32)) std::memcpy(out.data() + 32, tmp, 32);
    if (from_hex(c.generator_hex, tmp, 32)) std::memcpy(out.data() + 64, tmp, 32);
    if (db_code(c.db.kind) != 0 && from_hex(c.db.hash_hex, tmp, 32)) std::memcpy(out.data() + 96, tmp, 32);
    put_u64(out, 128, R);
    put_u64(out, 136, U);
    put_u64(out, 144, M);
    put_u32(out, 152, std::uint32_t(BK));
    put_u64(out, 160, off_r);
    put_u64(out, 168, off_u);
    put_u64(out, 176, off_m);
    put_u64(out, 184, total);
    auto hh = sha256(std::string_view(out.data(), 224));
    std::memcpy(out.data() + 224, hh.data(), 32);
    append_section(out, R, 64, [&](std::uint64_t i, std::string& b, std::size_t o) {
        const CertRef& r = refs[order[i]];
        std::memcpy(b.data() + o, r.hash.data(), 32);
        b[o + 32] = r.np ? 1 : 2;
        b[o + 33] = char(r.goal);
        put_key(b, o + 36, r.root);
    });
    append_section(out, U, 20, [&](std::uint64_t i, std::string& b, std::size_t o) {
        put_key(b, o, exits[i].key);
        put_u32(b, o + 16, exits[i].ref);
    });
    append_section(out, M, 32, [&](std::uint64_t i, std::string& b, std::size_t o) {
        const CertRecord& r = recs[i];
        put_key(b, o, r.key);
        b[o + 13] = char(r.genre);
        if (r.genre == Genre::Scelta) put_key(b, o + 14, r.witness);
        put_u32(b, o + 28, c.np ? 0 : r.rank);
    });
    out += "FINECERT";
    auto th = sha256(out);
    out.append(reinterpret_cast<const char*>(th.data()), 32);
    if (out.size() != total) throw InternalError("scrittore binario: lunghezza incoerente");
    return out;
}

#ifdef SOLVER_PARALLEL
std::string write_binary(const Certificate& c, unsigned threads, const Progress& progress) {
    if (threads <= 1) {
        std::string out = write_binary(c);
        if (progress) progress(out.data(), out.size() - 40, out.size());
        return out;
    }
    // refs and exits: few, as in the serial writer
    std::vector<CertRef> refs = c.refs;
    std::vector<std::size_t> order(refs.size());
    for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) { return refs[a].hash < refs[b].hash; });
    std::vector<std::uint32_t> newidx(refs.size());
    for (std::size_t i = 0; i < order.size(); ++i) newidx[order[i]] = std::uint32_t(i);
    std::vector<CertExit> exits = c.exits;
    for (auto& e : exits) e.ref = newidx[e.ref];
    std::sort(exits.begin(), exits.end(), [](const CertExit& a, const CertExit& b) { return a.key < b.key; });
    // records: the extractor of the parallel build already emits them in key order
    auto by_key = [](const CertRecord& a, const CertRecord& b) { return a.key < b.key; };
    std::vector<CertRecord> copy;
    const std::vector<CertRecord>* recs = &c.records;
    if (!par::strictly_sorted(c.records, threads, by_key)) {
        copy = c.records;
        par::sort(copy, threads, by_key);
        recs = &copy;
    }

    const std::uint64_t R = refs.size(), U = exits.size(), M = recs->size();
    const std::uint64_t off_r = 256, off_u = off_r + section_bytes(R, 64), off_m = off_u + section_bytes(U, 20);
    const std::uint64_t total = off_m + section_bytes(M, 32) + 40;
    std::string out(total, '\0');
    std::memcpy(out.data(), "DAMACERT", 8);
    put_u16(out, 8, 1);
    out[10] = 1;
    out[11] = c.np ? 1 : 2;
    out[12] = char(c.goal);
    out[13] = 0;
    out[14] = char(db_code(c.db.kind));
    put_key(out, 16, c.root);
    std::uint8_t tmp[32];
    if (from_hex(c.rules_hex, tmp, 32)) std::memcpy(out.data() + 32, tmp, 32);
    if (from_hex(c.generator_hex, tmp, 32)) std::memcpy(out.data() + 64, tmp, 32);
    if (db_code(c.db.kind) != 0 && from_hex(c.db.hash_hex, tmp, 32)) std::memcpy(out.data() + 96, tmp, 32);
    put_u64(out, 128, R);
    put_u64(out, 136, U);
    put_u64(out, 144, M);
    put_u32(out, 152, std::uint32_t(BK));
    put_u64(out, 160, off_r);
    put_u64(out, 168, off_u);
    put_u64(out, 176, off_m);
    put_u64(out, 184, total);
    auto hh = sha256(std::string_view(out.data(), 224));
    std::memcpy(out.data() + 224, hh.data(), 32);
    std::memcpy(out.data() + total - 40, "FINECERT", 8);

    // Every block of the three sections, in file order: [first record, records, offset].
    struct Block { int section; std::uint64_t first, count, offset; };
    std::vector<Block> blocks;
    const std::uint64_t L[3] = {64, 20, 32}, N[3] = {R, U, M}, O[3] = {off_r, off_u, off_m};
    for (int s = 0; s < 3; ++s)
        for (std::uint64_t b = 0; b < N[s]; b += BK)
            blocks.push_back({s, b, std::min(BK, N[s] - b), O[s] + (b / BK) * (BK * L[s] + 32)});
    auto encode = [&](const Block& k) {
        char* base = out.data() + k.offset;
        // the record encoders of the serial writer
        for (std::uint64_t i = 0; i < k.count; ++i) {
            const std::size_t o = k.offset + i * L[k.section];
            if (k.section == 0) {
                const CertRef& r = refs[order[k.first + i]];
                std::memcpy(out.data() + o, r.hash.data(), 32);
                out[o + 32] = r.np ? 1 : 2;
                out[o + 33] = char(r.goal);
                put_key(out, o + 36, r.root);
            } else if (k.section == 1) {
                put_key(out, o, exits[k.first + i].key);
                put_u32(out, o + 16, exits[k.first + i].ref);
            } else {
                const CertRecord& r = (*recs)[k.first + i];
                put_key(out, o, r.key);
                out[o + 13] = char(r.genre);
                if (r.genre == Genre::Scelta) put_key(out, o + 14, r.witness);
                put_u32(out, o + 28, c.np ? 0 : r.rank);
            }
        }
        const auto h = sha::digest(std::string_view(base, k.count * L[k.section]));
        std::memcpy(base + k.count * L[k.section], h.data(), 32);
    };
    // Threads 1.. encode blocks in file order; thread 0 hashes the file in order behind them
    // (the file hash is one sequential pass, the rest is spread over the other threads).
    std::unique_ptr<std::atomic<std::uint8_t>[]> done(new std::atomic<std::uint8_t>[blocks.size()]);
    for (std::size_t i = 0; i < blocks.size(); ++i) done[i].store(0, std::memory_order_relaxed);
    std::atomic<std::size_t> next{0};
    std::array<std::uint8_t, 32> file_hash{};
    par::run(threads, [&](unsigned t) {
        if (t != 0) {
            for (std::size_t i; (i = next.fetch_add(1, std::memory_order_relaxed)) < blocks.size();) {
                encode(blocks[i]);
                done[i].store(1, std::memory_order_release);
            }
            return;
        }
        sha::Hasher h;
        h.update(out.data(), 256);
        if (progress) progress(out.data(), 256, total);
        for (std::size_t i = 0; i < blocks.size(); ++i) {
            while (!done[i].load(std::memory_order_acquire)) std::this_thread::yield();
            const std::uint64_t n = blocks[i].count * L[blocks[i].section] + 32;
            h.update(out.data() + blocks[i].offset, n);
            if (progress) progress(out.data(), blocks[i].offset + n, total);
        }
        h.update(out.data() + total - 40, 8);
        file_hash = h.finish();
    });
    std::memcpy(out.data() + total - 32, file_hash.data(), 32);
    return out;
}
#endif

std::string content_hash(const std::string& bytes, bool binary) {
    if (binary) {
        if (bytes.size() < 40) return sha256_hex(bytes);
        return to_hex(reinterpret_cast<const std::uint8_t*>(bytes.data() + bytes.size() - 32), 32);
    }
    return sha256_hex(normalize_crlf(bytes));
}

bool read_text(const std::string& bytes, const Instance& inst, Certificate& c, std::string& err) {
    c = Certificate{};
    auto lines = split_lines(bytes);
    std::size_t i = 0;
    auto fail = [&](const std::string& m) {
        err = "riga " + (i < lines.size() ? std::to_string(lines[i].number) : std::string("fine")) + ": " + m;
        return false;
    };
    auto expect = [&](const std::string& kw, std::size_t n) {
        return i < lines.size() && lines[i].tok.size() == n && lines[i].tok[0] == kw;
    };
    if (!(i < lines.size() && lines[i].tok == std::vector<std::string>{"CERTIFICATO", "1"})) return fail("intestazione");
    ++i;
    if (i < lines.size() && !lines[i].tok.empty() && lines[i].tok[0] == "nome") ++i;
    if (!expect("istanza", 2)) return fail("istanza");
    c.abstract = lines[i].tok[1] == "astratta";
    if (c.abstract != inst.abstract()) return fail("istanza diversa");
    ++i;
    if (!expect("tipo", 2) || (lines[i].tok[1] != "NON_PERDE" && lines[i].tok[1] != "PERDE")) return fail("tipo");
    c.np = lines[i].tok[1] == "NON_PERDE";
    ++i;
    if (!expect("obiettivo", 2) || (lines[i].tok[1] != "W" && lines[i].tok[1] != "B")) return fail("obiettivo");
    c.goal = lines[i].tok[1] == "W" ? W : B;
    ++i;
    if (!expect("radice", 2) || !inst.parse(lines[i].tok[1], c.root, true)) return fail("radice");
    ++i;
    if (!c.abstract) {
        if (!expect("regole", 2)) return fail("regole");
        c.rules_hex = lines[i].tok[1];
        ++i;
        if (i < lines.size() && !lines[i].tok.empty() && lines[i].tok[0] == "generatore") {
            if (lines[i].tok.size() != 2) return fail("generatore");
            c.generator_hex = lines[i].tok[1];
            ++i;
        }
    }
    if (i >= lines.size() || lines[i].tok.empty() || lines[i].tok[0] != "database") return fail("database");
    {
        const auto& t = lines[i].tok;
        if (t.size() == 2 && t[1] == "nessuno") c.db = {DbKind::Nessuno, ""};
        else if (t.size() == 2 && t[1] == "grafo") c.db = {DbKind::Grafo, ""};
        else if (t.size() == 3 && t[1] == "kingsrow2") c.db = {DbKind::Kingsrow2, t[2]};
        else if (t.size() == 3 && t[1] == "finta") c.db = {DbKind::Finta, t[2]};
        else return fail("database");
    }
    ++i;
    while (i < lines.size() && lines[i].tok[0] == "rif") {
        const auto& t = lines[i].tok;
        if (t.size() != 6 || t[1] != std::to_string(c.refs.size() + 1) || t[2].rfind("sha256:", 0) != 0) return fail("rif");
        CertRef r;
        if (!from_hex(t[2].substr(7), r.hash.data(), 32)) return fail("rif impronta");
        if (t[3] != "NON_PERDE" && t[3] != "PERDE") return fail("rif tipo");
        r.np = t[3] == "NON_PERDE";
        if (t[4] != "W" && t[4] != "B") return fail("rif obiettivo");
        r.goal = t[4] == "W" ? W : B;
        if (!inst.parse(t[5], r.root, true)) return fail("rif radice");
        c.refs.push_back(r);
        ++i;
    }
    for (; i < lines.size(); ++i) {
        const auto& t = lines[i].tok;
        if (t.size() == 1 && t[0] == "fine") {
            if (i + 1 != lines.size()) {
                ++i;
                return fail("testo dopo fine");
            }
            return true;
        }
        if (t[0] == "uscita") {
            if (t.size() != 3) return fail("uscita");
            CertExit e;
            if (!inst.parse(t[1], e.key, true)) return fail("nodo non valido");
            std::size_t idx = 0;
            try {
                idx = std::stoul(t[2]);
            } catch (...) {
                return fail("indice uscita");
            }
            if (idx < 1 || idx > c.refs.size()) return fail("indice uscita");
            e.ref = std::uint32_t(idx - 1);
            c.exits.push_back(e);
            continue;
        }
        CertRecord r;
        std::size_t k = 2;
        if (t[0] == "scelta") {
            r.genre = Genre::Scelta;
            if (t.size() < 3 || !inst.parse(t[2], r.witness, true)) return fail("testimone");
            k = 3;
        } else if (t[0] == "tutte") {
            r.genre = Genre::Tutte;
        } else if (t[0] == "foglia") {
            r.genre = Genre::Foglia;
        } else {
            return fail("parola chiave " + t[0]);
        }
        if (t.size() < 2 || !inst.parse(t[1], r.key, true)) return fail("nodo non valido");
        if (c.np) {
            if (t.size() != k) return fail("campi del record");
        } else {
            if (t.size() != k + 2 || t[k] != "rango") return fail("rango");
            const std::string& v = t[k + 1];
            if (v.empty() || v.size() > 10 || v.find_first_not_of("0123456789") != std::string::npos ||
                (v.size() > 1 && v[0] == '0') || std::stoull(v) > 4294967295ULL)
                return fail("rango");
            r.rank = std::uint32_t(std::stoull(v));
        }
        c.records.push_back(r);
    }
    return fail("manca fine");
}

bool read_binary(const std::string& s, Certificate& c, std::string& err) {
    c = Certificate{};
    c.abstract = false;
    auto fail = [&](const std::string& m) {
        err = m;
        return false;
    };
    if (s.size() < 256 + 40 || s.compare(0, 8, "DAMACERT") != 0) return fail("magia o lunghezza");
    if (std::uint8_t(s[8]) != 0 || std::uint8_t(s[9]) != 1) return fail("versione");
    if (s[10] != 1 || (s[11] != 1 && s[11] != 2) || (s[12] != 0 && s[12] != 1) || s[13] != 0 || std::uint8_t(s[14]) > 2 ||
        s[15] != 0)
        return fail("campi dell'intestazione");
    c.np = s[11] == 1;
    c.goal = s[12];
    c.root = get_key(s, 16);
    c.rules_hex = to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 32), 32);
    c.generator_hex = to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 64), 32);
    int dbk = s[14];
    c.db.kind = dbk == 0 ? DbKind::Nessuno : dbk == 1 ? DbKind::Kingsrow2 : DbKind::Finta;
    if (dbk != 0) c.db.hash_hex = to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 96), 32);
    const std::uint64_t R = get_u64(s, 128), U = get_u64(s, 136), M = get_u64(s, 144);
    if (get_u32(s, 152) != BK) return fail("Bk");
    if (R > s.size() || U > s.size() || M > s.size()) return fail("conteggi");
    const std::uint64_t off_r = 256, off_u = off_r + section_bytes(R, 64), off_m = off_u + section_bytes(U, 20);
    const std::uint64_t total = off_m + section_bytes(M, 32) + 40;
    if (get_u64(s, 160) != off_r || get_u64(s, 168) != off_u || get_u64(s, 176) != off_m || get_u64(s, 184) != total ||
        s.size() != total)
        return fail("offset o lunghezza");
    if (to_hex(sha256(std::string_view(s.data(), 224))) != to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 224), 32))
        return fail("impronta dell'intestazione");
    auto read_section = [&](std::uint64_t off, std::uint64_t n, std::uint64_t L, auto each) -> bool {
        for (std::uint64_t b = 0; b < n; b += BK) {
            std::uint64_t m = std::min(BK, n - b);
            std::uint64_t start = off + (b / BK) * (BK * L + 32);
            std::string_view block(s.data() + start, m * L);
            if (to_hex(sha256(block)) != to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + start + m * L), 32))
                return false;
            for (std::uint64_t i = 0; i < m; ++i) each(start + i * L);
        }
        return true;
    };
    bool ok = read_section(off_r, R, 64, [&](std::uint64_t o) {
        CertRef r;
        std::memcpy(r.hash.data(), s.data() + o, 32);
        r.np = s[o + 32] == 1;
        r.goal = s[o + 33];
        r.root = get_key(s, o + 36);
        c.refs.push_back(r);
    });
    ok = ok && read_section(off_u, U, 20, [&](std::uint64_t o) {
        c.exits.push_back(CertExit{get_key(s, o), get_u32(s, o + 16)});
    });
    ok = ok && read_section(off_m, M, 32, [&](std::uint64_t o) {
        CertRecord r;
        r.key = get_key(s, o);
        r.genre = Genre(std::uint8_t(s[o + 13]));
        r.witness = get_key(s, o + 14);
        r.rank = get_u32(s, o + 28);
        c.records.push_back(r);
    });
    if (!ok) return fail("impronta di un blocco");
    for (const auto& e : c.exits)
        if (e.ref >= R) return fail("indice di riferimento");
    for (const auto& r : c.records)
        if (r.genre != Genre::Scelta && r.genre != Genre::Tutte && r.genre != Genre::Foglia) return fail("genere");
    for (std::size_t i = 1; i < c.records.size(); ++i)
        if (!(c.records[i - 1].key < c.records[i].key)) return fail("ordine dei record");
    for (std::size_t i = 1; i < c.exits.size(); ++i)
        if (!(c.exits[i - 1].key < c.exits[i].key)) return fail("ordine delle uscite");
    if (s.compare(total - 40, 8, "FINECERT") != 0) return fail("coda");
    if (to_hex(sha256(std::string_view(s.data(), total - 32))) !=
        to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + total - 32), 32))
        return fail("impronta del file");
    return true;
}

#ifdef SOLVER_PARALLEL
bool binary_file_hash_ok(const std::string& s) {
    if (s.size() < 32) return false;
    const auto h = sha::digest(std::string_view(s.data(), s.size() - 32));
    return std::memcmp(h.data(), s.data() + s.size() - 32, 32) == 0;
}

bool read_binary_body(const std::string& s, Certificate& c, std::string& err, unsigned threads) {
    c = Certificate{};
    c.abstract = false;
    auto fail = [&](const std::string& m) {
        err = m;
        return false;
    };
    // header: as read_binary
    if (s.size() < 256 + 40 || s.compare(0, 8, "DAMACERT") != 0) return fail("magia o lunghezza");
    if (std::uint8_t(s[8]) != 0 || std::uint8_t(s[9]) != 1) return fail("versione");
    if (s[10] != 1 || (s[11] != 1 && s[11] != 2) || (s[12] != 0 && s[12] != 1) || s[13] != 0 || std::uint8_t(s[14]) > 2 ||
        s[15] != 0)
        return fail("campi dell'intestazione");
    c.np = s[11] == 1;
    c.goal = s[12];
    c.root = get_key(s, 16);
    c.rules_hex = to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 32), 32);
    c.generator_hex = to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 64), 32);
    int dbk = s[14];
    c.db.kind = dbk == 0 ? DbKind::Nessuno : dbk == 1 ? DbKind::Kingsrow2 : DbKind::Finta;
    if (dbk != 0) c.db.hash_hex = to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 96), 32);
    const std::uint64_t R = get_u64(s, 128), U = get_u64(s, 136), M = get_u64(s, 144);
    if (get_u32(s, 152) != BK) return fail("Bk");
    if (R > s.size() || U > s.size() || M > s.size()) return fail("conteggi");
    const std::uint64_t off_r = 256, off_u = off_r + section_bytes(R, 64), off_m = off_u + section_bytes(U, 20);
    const std::uint64_t total = off_m + section_bytes(M, 32) + 40;
    if (get_u64(s, 160) != off_r || get_u64(s, 168) != off_u || get_u64(s, 176) != off_m || get_u64(s, 184) != total ||
        s.size() != total)
        return fail("offset o lunghezza");
    if (to_hex(sha256(std::string_view(s.data(), 224))) != to_hex(reinterpret_cast<const std::uint8_t*>(s.data() + 224), 32))
        return fail("impronta dell'intestazione");
    // sections: every block hash checked and every record decoded, blocks spread over the threads
    c.refs.resize(R);
    c.exits.resize(U);
    c.records.resize(M);
    struct Block { int section; std::uint64_t first, count, start; };
    std::vector<Block> blocks;
    const std::uint64_t L[3] = {64, 20, 32}, N[3] = {R, U, M}, O[3] = {off_r, off_u, off_m};
    for (int sec = 0; sec < 3; ++sec)
        for (std::uint64_t b = 0; b < N[sec]; b += BK)
            blocks.push_back({sec, b, std::min(BK, N[sec] - b), O[sec] + (b / BK) * (BK * L[sec] + 32)});
    std::atomic<std::size_t> next{0};
    std::atomic<bool> bad_block{false};
    par::run(std::max(1u, std::min<unsigned>(threads, unsigned(blocks.size()))), [&](unsigned) {
        for (std::size_t i; (i = next.fetch_add(1, std::memory_order_relaxed)) < blocks.size();) {
            const Block& k = blocks[i];
            const std::uint64_t bytes = k.count * L[k.section];
            const auto h = sha::digest(std::string_view(s.data() + k.start, bytes));
            if (std::memcmp(h.data(), s.data() + k.start + bytes, 32) != 0) bad_block.store(true, std::memory_order_relaxed);
            for (std::uint64_t j = 0; j < k.count; ++j) {
                const std::uint64_t o = k.start + j * L[k.section];
                if (k.section == 0) {
                    CertRef& r = c.refs[k.first + j];
                    std::memcpy(r.hash.data(), s.data() + o, 32);
                    r.np = s[o + 32] == 1;
                    r.goal = s[o + 33];
                    r.root = get_key(s, o + 36);
                } else if (k.section == 1) {
                    c.exits[k.first + j] = CertExit{get_key(s, o), get_u32(s, o + 16)};
                } else {
                    CertRecord& r = c.records[k.first + j];
                    r.key = get_key(s, o);
                    r.genre = Genre(std::uint8_t(s[o + 13]));
                    r.witness = get_key(s, o + 14);
                    r.rank = get_u32(s, o + 28);
                }
            }
        }
    });
    if (bad_block) return fail("impronta di un blocco");
    for (const auto& e : c.exits)
        if (e.ref >= R) return fail("indice di riferimento");
    const unsigned t = std::max(1u, std::min<unsigned>(threads, unsigned(M / 65536) + 1));
    std::vector<char> genre_ok(t, 1);
    par::run(t, [&](unsigned i) {
        for (std::size_t j = M * i / t, e = M * (i + 1) / t; j < e; ++j) {
            const Genre g = c.records[j].genre;
            if (g != Genre::Scelta && g != Genre::Tutte && g != Genre::Foglia) { genre_ok[i] = 0; return; }
        }
    });
    for (char ok : genre_ok)
        if (!ok) return fail("genere");
    if (!par::strictly_sorted(c.records, threads, [](const CertRecord& a, const CertRecord& b) { return a.key < b.key; }))
        return fail("ordine dei record");
    for (std::size_t i = 1; i < c.exits.size(); ++i)
        if (!(c.exits[i - 1].key < c.exits[i].key)) return fail("ordine delle uscite");
    if (s.compare(total - 40, 8, "FINECERT") != 0) return fail("coda");
    return true;
}
#endif

}  // namespace solver
