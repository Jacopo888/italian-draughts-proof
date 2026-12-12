// Test runner for the certificate checker (CERTIFICATI.md 8).
//
//   verify_cert_corpus <tests/cert directory> <work directory>
//
// 1. Every case of tests/cert/CASI.txt (the whole written corpus of 8.2 and
//    8.3): the files are copied into <work>/<case>/ with @REGOLE@, @T1@, @T2@
//    replaced (8.1), and `dama_verify cert` is run in process with exactly
//    the command-line arguments of 7.3. The first output line must match;
//    for VALIDO the set of PREMESSA lines must match exactly.
// 2. 8.4 point 1: every valid dama certificate of 8.3 converted to binary
//    gives the same result; binary -> text -> binary is byte-identical;
//    mutations of the binary file give the expected codes; every single-bit
//    flip of a small binary file is detected; a certificate with more than
//    65536 records crosses block boundaries, also with --memoria 1.
// Exit code 0 if everything passes (known discrepancies are reported, not failed).
#include "dama_verify/cert.hpp"

#include <algorithm>
#include <cstring>
#include <filesystem>
#include <functional>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <tuple>

namespace fs = std::filesystem;
using namespace dv::cert;

namespace {

int g_failures = 0;
int g_checks = 0;
std::vector<std::string> g_discrepancies;

void expect(bool ok, const std::string& what) {
    ++g_checks;
    if (!ok) {
        ++g_failures;
        std::cout << "FAIL: " << what << '\n';
    }
}

std::string slurp(const fs::path& p) { return read_file(p.string()); }

void spit(const fs::path& p, const std::string& bytes) {
    fs::create_directories(p.parent_path());
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
}

std::string replace_all(std::string s, const std::string& from, const std::string& to) {
    for (std::size_t at = s.find(from); at != std::string::npos; at = s.find(from, at + to.size())) {
        s.replace(at, from.size(), to);
    }
    return s;
}

struct Result {
    int code = 0;
    std::vector<std::string> lines;
    std::string err;
    std::string first() const { return lines.empty() ? "" : lines[0]; }
};

Result run_cert(const std::vector<std::string>& args) {
    std::ostringstream out, err;
    Result r;
    r.code = cert_command(args, out, err);
    std::istringstream in(out.str());
    for (std::string l; std::getline(in, l);) r.lines.push_back(l);
    r.err = err.str();
    return r;
}

// First four tokens of a NON_VALIDO line (code, certificate, node), or the whole line.
std::vector<std::string> verdict_tokens(const std::string& line) {
    std::istringstream in(line);
    std::vector<std::string> t;
    for (std::string w; in >> w && t.size() < 4;) t.push_back(w);
    return t;
}
std::string verdict(const std::string& line) {
    std::string s;
    for (const auto& w : verdict_tokens(line)) s += (s.empty() ? "" : " ") + w;
    return s;
}
// Equal verdicts; a `*` token in the expectation matches any token.
bool same_verdict(const std::string& got, const std::string& expected) {
    const auto g = verdict_tokens(got), e = verdict_tokens(expected);
    if (g.size() != e.size()) return false;
    for (std::size_t i = 0; i < g.size(); ++i) {
        if (e[i] != "*" && e[i] != g[i]) return false;
    }
    return true;
}

std::set<std::string> premises_of(const Result& r) {
    std::set<std::string> p;
    for (const auto& l : r.lines) {
        if (l.rfind("PREMESSA ", 0) == 0) p.insert(l);
    }
    return p;
}

struct Case {
    std::string id, graph, principal, db;
    std::vector<std::string> package;
    std::vector<std::string> request;  // tipo X radice
    std::string expected;
    std::set<std::string> premises;
    std::string discrepancy;
    std::vector<std::string> contains;  // lines the output must contain
};

std::vector<Case> read_cases(const fs::path& file) {
    std::vector<Case> cases;
    Case c;
    for (const TextLine& l : split_text_lines(slurp(file))) {
        const auto& t = l.tokens;
        auto rest = [&](std::size_t from) {
            std::string s;
            for (std::size_t i = from; i < t.size(); ++i) s += (s.empty() ? "" : " ") + t[i];
            return s;
        };
        if (t[0] == "caso") {
            c = Case();
            c.id = t.at(1);
        }
        else if (t[0] == "grafo") c.graph = t.at(1);
        else if (t[0] == "principale") c.principal = t.at(1);
        else if (t[0] == "pacchetto") c.package.assign(t.begin() + 1, t.end());
        else if (t[0] == "db") c.db = t.at(2);
        else if (t[0] == "richiesta") c.request.assign(t.begin() + 1, t.end());
        else if (t[0] == "atteso") c.expected = rest(1);
        else if (t[0] == "premessa") c.premises.insert(rest(1));
        else if (t[0] == "discrepanza") c.discrepancy = rest(1);
        else if (t[0] == "contiene") c.contains.push_back(rest(1));
        else if (t[0] == "fine") cases.push_back(c);
        else throw std::runtime_error("CASI.txt riga " + std::to_string(l.number));
    }
    return cases;
}

struct Env {
    fs::path src, work;
    std::map<std::string, std::string> placeholders;
    std::string substitute(std::string s) const {
        for (const auto& [k, v] : placeholders) s = replace_all(s, k, v);
        return s;
    }
};

// ------------------------------------------------------------ 1. corpus
void run_corpus(const Env& env, const std::vector<Case>& cases) {
    for (const Case& c : cases) {
        const fs::path dir = env.work / "corpus" / c.id;
        fs::remove_all(dir);
        const std::string sub = c.graph.empty() ? "dama" : "certificati";
        std::vector<std::string> files = c.package;
        files.insert(files.begin(), c.principal);
        for (const std::string& f : files) {
            fs::path from = env.src / "extra" / (f + ".txt");  // extra cases first
            if (!fs::exists(from)) from = env.src / sub / (f + ".txt");
            spit(dir / "pacchetto" / (f + ".txt"), env.substitute(slurp(from)));
        }
        std::vector<std::string> args = {"--richiesta"};
        args.insert(args.end(), c.request.begin(), c.request.end());
        if (!c.graph.empty()) {
            args.push_back("--grafo");
            args.push_back((env.src / "grafi" / (c.graph + ".txt")).string());
        }
        if (!c.db.empty()) {
            args.insert(args.end(), {"--db", "finta", (env.src / "tabelle" / (c.db + ".txt")).string()});
        }
        args.insert(args.end(), {"--pacchetto", (dir / "pacchetto").string(), (dir / "pacchetto" / (c.principal + ".txt")).string()});
        const Result r = run_cert(args);
        const std::string expected = env.substitute(c.expected);
        std::set<std::string> want;
        for (const auto& p : c.premises) want.insert(env.substitute(p));
        bool ok = false;
        if (expected == "USO") {
            // Usage error (CERTIFICATI 9.4 N7): exit code 2, nothing on standard output.
            ok = r.code == 2 && r.lines.empty() && !r.err.empty();
        } else {
            ok = same_verdict(r.first(), expected);
            if (ok && expected == "VALIDO") ok = premises_of(r) == want && r.code == 0;
            if (ok && expected != "VALIDO") ok = r.code == 1;
        }
        for (const std::string& line : c.contains) {
            ok = ok && std::find(r.lines.begin(), r.lines.end(), line) != r.lines.end();
        }
        std::string got = r.first();
        for (const auto& p : premises_of(r)) got += " | " + p;
        if (!r.err.empty()) got += " | stderr: " + r.err;
        if (!c.discrepancy.empty()) {
            g_discrepancies.push_back(c.id + ": " + (ok ? "(now matches!) " : "") + "expected '" + expected +
                                      "', got '" + got + "' -- " + c.discrepancy);
            expect(!ok, c.id + " is marked as a known discrepancy but now passes: remove the mark");
            continue;
        }
        expect(ok, c.id + ": expected '" + expected + "', got '" + got + "'");
    }
}

// CR LF line ends (5.2): accepted, and the content hash is the one of the LF text (5.1).
void run_crlf_test(const Env& env) {
    const std::string lf = slurp(env.src / "certificati" / "g02c1.txt");
    const std::string crlf = replace_all(lf, "\n", "\r\n");
    const fs::path p = env.work / "crlf" / "g02c1.txt";
    spit(p, crlf);
    const Result r = run_cert({"--richiesta", "NON_PERDE", "W", "r", "--grafo", (env.src / "grafi" / "G02.txt").string(), p.string()});
    expect(r.first() == "VALIDO", "CR LF certificate: got '" + r.first() + "'");
    expect(file_content_hash(p.string()) == dv::sha256(lf), "CR LF certificate: content hash of the LF text");
}

// ------------------------------------------------------------ 2. binary
std::string convert(const fs::path& in, const fs::path& out) {
    fs::create_directories(out.parent_path());
    std::ostringstream o, e;
    const int code = convert_command({in.string(), out.string()}, o, e);
    expect(code == 0, "converti " + in.string() + ": " + e.str());
    std::string h = o.str();
    if (!h.empty() && h.back() == '\n') h.pop_back();
    return h;
}

// Recomputes every block hash, the header hash and the file hash of a binary
// certificate after a deliberate mutation (5.5).
void rehash(std::string& f) {
    auto be = [&](std::size_t at, int n) {
        std::uint64_t v = 0;
        for (int i = 0; i < n; ++i) v = (v << 8) | static_cast<unsigned char>(f[at + static_cast<std::size_t>(i)]);
        return v;
    };
    const std::uint64_t counts[3] = {be(128, 8), be(136, 8), be(144, 8)};
    const std::uint64_t lens[3] = {64, 20, 32};
    const std::uint64_t offs[3] = {be(160, 8), be(168, 8), be(176, 8)};
    for (int s = 0; s < 3; ++s) {
        for (std::uint64_t b = 0; b * 65536 < counts[s]; ++b) {
            const std::uint64_t n = std::min<std::uint64_t>(65536, counts[s] - b * 65536) * lens[s];
            const std::uint64_t at = offs[s] + b * (65536 * lens[s] + 32);
            const dv::Digest d = dv::sha256(std::string_view(f).substr(at, n));
            std::memcpy(f.data() + at + n, d.data(), 32);
        }
    }
    const dv::Digest hh = dv::sha256(std::string_view(f).substr(0, 224));
    std::memcpy(f.data() + 224, hh.data(), 32);
    const dv::Digest fh = dv::sha256(std::string_view(f).substr(0, f.size() - 32));
    std::memcpy(f.data() + f.size() - 32, fh.data(), 32);
}

Result run_binary(const fs::path& file, const std::vector<std::string>& request, const std::vector<std::string>& extra = {}) {
    std::vector<std::string> args = {"--richiesta"};
    args.insert(args.end(), request.begin(), request.end());
    args.insert(args.end(), extra.begin(), extra.end());
    args.push_back(file.string());
    return run_cert(args);
}

std::string code_of(const Result& r) {
    std::istringstream in(r.first());
    std::string a, b;
    in >> a >> b;
    return a == "NON_VALIDO" ? b : a;
}

void run_binary_tests(const Env& env, const std::vector<Case>& cases) {
    const fs::path dir = env.work / "binario";
    fs::remove_all(dir);
    // (a) every valid dama case, converted.
    for (const Case& c : cases) {
        if (!c.graph.empty() || c.expected != "VALIDO") continue;
        const fs::path cdir = dir / c.id;
        std::vector<std::string> files = c.package;
        files.insert(files.begin(), c.principal);
        // Convert files without name references first, then rewrite `nome:x`
        // as `sha256:<hash of the binary of x>`.
        std::map<std::string, std::string> bin_hash;
        for (int pass = 0; pass < 3; ++pass) {
            for (const std::string& f : files) {
                if (bin_hash.count(f) != 0) continue;
                std::string text = env.substitute(slurp(env.src / "dama" / (f + ".txt")));
                bool ready = true;
                for (const std::string& g : files) {
                    if (text.find("nome:" + g + " ") == std::string::npos) continue;
                    if (bin_hash.count(g) == 0) ready = false;
                    else text = replace_all(text, "nome:" + g + " ", "sha256:" + bin_hash[g] + " ");
                }
                if (!ready) continue;
                spit(cdir / "testo" / (f + ".txt"), text);
                bin_hash[f] = convert(cdir / "testo" / (f + ".txt"), cdir / "pacchetto" / (f + ".bin"));
            }
        }
        expect(bin_hash.size() == files.size(), c.id + ": conversion of all package files");
        std::vector<std::string> extra = {"--pacchetto", (cdir / "pacchetto").string()};
        if (!c.db.empty()) extra.insert(extra.end(), {"--db", "finta", (env.src / "tabelle" / (c.db + ".txt")).string()});
        const Result r = run_binary(cdir / "pacchetto" / (c.principal + ".bin"), c.request, extra);
        std::set<std::string> want;
        for (const auto& p : c.premises) want.insert(env.substitute(p));
        expect(r.first() == "VALIDO" && premises_of(r) == want, c.id + " binary: got '" + r.first() + "'");
        // Round trip binary -> text -> binary is byte-identical.
        for (const std::string& f : files) {
            const fs::path bin = cdir / "pacchetto" / (f + ".bin");
            convert(bin, cdir / "ritorno" / (f + ".txt"));
            convert(cdir / "ritorno" / (f + ".txt"), cdir / "ritorno" / (f + ".bin"));
            expect(slurp(bin) == slurp(cdir / "ritorno" / (f + ".bin")), c.id + ": round trip of " + f);
            // The impronta subcommand agrees with the final field.
            std::ostringstream o, e;
            expect(hash_command({bin.string()}, o, e) == 0 && o.str() == bin_hash[f] + "\n", c.id + ": impronta of " + f);
        }
        // A text principal may reference a binary certificate by sha256 (5.3).
        if (c.id == "R4-5") {
            const fs::path mixed = cdir / "misto";
            fs::create_directories(mixed);
            fs::copy_file(cdir / "testo" / "r4c5.txt", mixed / "r4c5.txt");
            fs::copy_file(cdir / "pacchetto" / "r3p.bin", mixed / "r3p.bin");
            const Result m = run_binary(mixed / "r4c5.txt", c.request, {"--pacchetto", mixed.string()});
            expect(m.first() == "VALIDO", "R4-5 text referencing binary: got '" + m.first() + "'");
            // The binary lemma, mutated (bit flip in a node block), makes the closure fail.
            std::string bad = slurp(mixed / "r3p.bin");
            bad[256 + 3] = static_cast<char>(bad[256 + 3] ^ 1);  // inside the node block (R = U = 0)
            fs::remove(mixed / "r3p.bin");
            const fs::path mixed2 = cdir / "misto2";
            fs::create_directories(mixed2);
            fs::copy_file(mixed / "r4c5.txt", mixed2 / "r4c5.txt");
            spit(mixed2 / "r3p.bin", bad);
            const Result m2 = run_binary(mixed2 / "r4c5.txt", c.request, {"--pacchetto", mixed2.string()});
            expect(code_of(m2) == "E_CHECKSUM", "R4-5 with corrupted binary lemma: got '" + m2.first() + "'");
        }
    }

    // (b) mutations of R2-1 (5 records, no refs, no exits): nodes start at 256.
    const fs::path base = dir / "R2-1" / "pacchetto" / "r2c1.bin";
    const std::vector<std::string> req = {"PERDE", "W", "W:W30:BK22"};
    const std::string original = slurp(base);
    expect(original.size() == 256 + 5 * 32 + 32 + 40, "R2-1 binary size");
    struct Mutation {
        std::string name;
        std::string expected;
        std::function<void(std::string&)> apply;
    };
    const std::size_t nodes = 256;
    const std::vector<Mutation> mutations = {
        {"byte changed in the node block", "E_CHECKSUM", [&](std::string& f) { f[nodes + 40] ^= 0x10; }},
        {"two records swapped, hashes recomputed", "E_ORDINE",
         [&](std::string& f) {
             std::string a = f.substr(nodes, 32), b = f.substr(nodes + 32, 32);
             f.replace(nodes, 32, b);
             f.replace(nodes + 32, 32, a);
             rehash(f);
         }},
        {"record duplicated, hashes recomputed", "E_DUPLICATO",
         [&](std::string& f) {
             f.replace(nodes + 32, 32, f.substr(nodes, 32));
             rehash(f);
         }},
        {"reserved byte of a record non-zero, hashes recomputed", "E_RECORD_MALFORMATO",
         [&](std::string& f) {
             f[nodes + 27] = 1;
             rehash(f);
         }},
        {"unknown genre, hashes recomputed", "E_RECORD_MALFORMATO",
         [&](std::string& f) {
             f[nodes + 13] = 4;
             rehash(f);
         }},
        {"truncated by one byte", "E_FORMATO", [&](std::string& f) { f.pop_back(); }},
        {"truncated to 100 bytes", "E_FORMATO", [&](std::string& f) { f.resize(100); }},
        {"version 2", "E_VERSIONE", [&](std::string& f) { f[9] = 2; }},
        {"version 2, hashes recomputed", "E_VERSIONE",
         [&](std::string& f) {
             f[9] = 2;
             rehash(f);
         }},
        {"canonizzazione = 1, hashes not recomputed", "E_FORMATO", [&](std::string& f) { f[13] = 1; }},
        {"canonizzazione = 1, hashes recomputed", "E_FORMATO",
         [&](std::string& f) {
             f[13] = 1;
             rehash(f);
         }},
        {"Bk = 65535, hashes recomputed", "E_FORMATO",
         [&](std::string& f) {
             f[155] = static_cast<char>(0xFF);
             f[154] = 0;
             rehash(f);
         }},
        {"header byte changed", "E_CHECKSUM", [&](std::string& f) { f[40] ^= 1; }},
        {"trailer magic changed", "E_FORMATO", [&](std::string& f) { f[f.size() - 40] = 'X'; }},
        {"trailer hash changed", "E_CHECKSUM", [&](std::string& f) { f[f.size() - 1] ^= 1; }},
        {"magic changed", "E_FORMATO", [&](std::string& f) { f[0] = 'X'; }},
        {"invalid node key (white man on 1), hashes recomputed", "E_NODO_NON_VALIDO",
         [&](std::string& f) {
             // Last record (largest key) gets a white man on square 1 added.
             f[nodes + 4 * 32 + 4] = static_cast<char>(f[nodes + 4 * 32 + 4] | 1);
             rehash(f);
         }},
        {"rules hash changed, hashes recomputed", "E_REGOLE",
         [&](std::string& f) {
             f[32] ^= 1;
             rehash(f);
         }},
    };
    for (const Mutation& m : mutations) {
        std::string f = original;
        m.apply(f);
        const fs::path p = dir / "mutazioni" / "r2c1.bin";
        spit(p, f);
        const Result r = run_binary(p, req);
        expect(code_of(r) == m.expected, "mutation '" + m.name + "': expected " + m.expected + ", got '" + r.first() + "'");
    }
    {
        // The unmutated file passes, also through the rehash helper.
        std::string f = original;
        rehash(f);
        expect(f == original, "rehash of an intact file is the identity");
    }
    // (c) every single-bit flip is detected (never VALIDO), on R2-1 and on R4-5
    // (which has a reference and an exit).
    for (const auto& [file, request, pkg] :
         {std::tuple{base, req, fs::path()},
          std::tuple{dir / "R4-5" / "pacchetto" / "r4c5.bin", std::vector<std::string>{"PERDE", "B", "B:WK14:B10"},
                     dir / "R4-5" / "pacchetto"}}) {
        const std::string good = slurp(file);
        const fs::path flipdir = dir / "bit" / file.stem();
        fs::remove_all(flipdir);
        if (!pkg.empty()) {
            for (const auto& e : fs::directory_iterator(pkg)) {
                if (e.path().filename() != file.filename()) {
                    fs::create_directories(flipdir);
                    fs::copy_file(e.path(), flipdir / e.path().filename());
                }
            }
        }
        int undetected = 0;
        for (std::size_t byte = 0; byte < good.size(); ++byte) {
            for (int bit = 0; bit < 8; ++bit) {
                std::string f = good;
                f[byte] = static_cast<char>(f[byte] ^ (1 << bit));
                const fs::path p = flipdir / file.filename();
                spit(p, f);
                std::vector<std::string> extra;
                if (!pkg.empty()) extra = {"--pacchetto", flipdir.string()};
                const Result r = run_binary(p, request, extra);
                if (r.first() == "VALIDO") {
                    ++undetected;
                    std::cout << "FAIL: bit flip not detected: " << file.filename().string() << " byte " << byte << " bit " << bit << '\n';
                }
            }
        }
        expect(undetected == 0, "all single-bit flips detected in " + file.filename().string());
        std::cout << "bit flips: " << good.size() * 8 << " on " << file.filename().string() << ", undetected " << undetected << '\n';
    }
}

// ------------------------------------------------------------ 3. large file
// NON_PERDE for G_W with more than 65536 records: all positions with Black to
// move, no black piece and white men on a subset of squares 13..29 (`tutte`,
// no successors), plus some positions with White to move (`scelta`) whose
// witness is one of them. The W records sort first (tratto 0), their
// witnesses lie in later blocks.
void run_large_test(const Env& env) {
    const fs::path dir = env.work / "grande";
    fs::remove_all(dir);
    fs::create_directories(dir);
    std::unique_ptr<Instance> dama = make_dama_instance(nullptr);
    Content c;
    c.header.dama = true;
    c.header.kind = Kind::NonPerde;
    c.header.goal = Player::W;
    c.header.rules = rules_hash();
    c.header.has_rules = true;
    std::set<dv::cert::NodeKey> bset;
    const int first = 13, count = 17;
    for (std::uint32_t mask = 0; mask < (1u << count); ++mask) {
        dv::Position p;
        p.to_move = dv::Side::Black;
        for (int i = 0; i < count; ++i) {
            if ((mask >> i) & 1u) p.board[static_cast<std::size_t>(first + i - 1)] = dv::Piece::WhiteMan;
        }
        Record r;
        r.node = encode_key(p);
        r.genre = Genre::Tutte;
        bset.insert(r.node);
        c.records.push_back(r);
    }
    std::vector<dv::cert::NodeKey> succ;
    std::vector<Record> wrecs;
    for (std::uint32_t mask = 1; mask < (1u << count) && wrecs.size() < 120; mask += 1097) {
        dv::Position p;
        p.to_move = dv::Side::White;
        for (int i = 0; i < count; ++i) {
            if ((mask >> i) & 1u) p.board[static_cast<std::size_t>(first + i - 1)] = dv::Piece::WhiteMan;
        }
        const NodeKey k = encode_key(p);
        dama->successors(k, succ);
        for (const NodeKey& s : succ) {
            if (bset.count(s) != 0) {
                Record r;
                r.node = k;
                r.genre = Genre::Scelta;
                r.witness = s;
                wrecs.push_back(r);
                break;
            }
        }
    }
    expect(wrecs.size() >= 50, "large test: enough W records");
    std::sort(wrecs.begin(), wrecs.end(), [](const Record& a, const Record& b) { return key_less(a.node, b.node); });
    c.records.insert(c.records.end(), wrecs.begin(), wrecs.end());
    c.header.root = wrecs.front().node;
    c.header.root_valid = true;
    const std::string root = dama->show(c.header.root);
    const std::vector<std::string> req = {"NON_PERDE", "W", root};
    expect(c.records.size() > 2 * 65536, "large test: more than two blocks of records");

    spit(dir / "grande.bin", write_binary(c));
    Result r = run_binary(dir / "grande.bin", req);
    expect(r.first() == "VALIDO", "large certificate: got '" + r.first() + "'");
    r = run_binary(dir / "grande.bin", req, {"--memoria", "1"});
    expect(r.first() == "VALIDO", "large certificate with --memoria 1: got '" + r.first() + "'");
    r = run_binary(dir / "grande.bin", req, {"--fusione"});
    expect(r.code == 2 && r.err.find("non implementato") != std::string::npos, "--fusione: non implementato, exit 2");

    // Remove the witness of the first W record: E_TESTIMONE_FUORI on it.
    Content bad = c;
    const NodeKey gone = wrecs.front().witness;
    bad.records.erase(std::remove_if(bad.records.begin(), bad.records.end(), [&](const Record& x) { return x.node == gone; }),
                      bad.records.end());
    spit(dir / "grande_errato.bin", write_binary(bad));
    for (const std::vector<std::string>& extra : {std::vector<std::string>{}, std::vector<std::string>{"--memoria", "1"}}) {
        r = run_binary(dir / "grande_errato.bin", req, extra);
        expect(verdict(r.first()).find("E_TESTIMONE_FUORI") != std::string::npos &&
                   verdict(r.first()).substr(verdict(r.first()).rfind(' ') + 1) == root,
               "large certificate without a witness: got '" + r.first() + "'");
    }
    // Swap two records across the boundary of block 0 and 1: E_ORDINE.
    std::string f = slurp(dir / "grande.bin");
    const std::size_t nodes = 256, at = nodes + 65535 * 32, next = nodes + 65536 * 32 + 32;
    const std::string a = f.substr(at, 32), b = f.substr(next, 32);
    f.replace(at, 32, b);
    f.replace(next, 32, a);
    rehash(f);
    spit(dir / "grande_ordine.bin", f);
    r = run_binary(dir / "grande_ordine.bin", req);
    expect(code_of(r) == "E_ORDINE", "large certificate, records swapped across blocks: got '" + r.first() + "'");
    // A byte changed in the third block: E_CHECKSUM.
    f = slurp(dir / "grande.bin");
    f[nodes + 2 * (65536 * 32 + 32) + 100] ^= 4;
    spit(dir / "grande_blocco.bin", f);
    r = run_binary(dir / "grande_blocco.bin", req);
    expect(code_of(r) == "E_CHECKSUM", "large certificate, byte changed in block 2: got '" + r.first() + "'");
}

}  // namespace

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "uso: verify_cert_corpus <tests/cert> <cartella di lavoro>\n";
        return 2;
    }
    try {
        Env env;
        env.src = argv[1];
        env.work = argv[2];
        fs::create_directories(env.work);
        env.placeholders["@REGOLE@"] = dv::to_hex(rules_hash());
        env.placeholders["@T1@"] = dv::to_hex(file_content_hash((env.src / "tabelle" / "T1.txt").string()));
        env.placeholders["@T2@"] = dv::to_hex(file_content_hash((env.src / "tabelle" / "T2.txt").string()));
        const std::vector<Case> cases = read_cases(env.src / "CASI.txt");
        std::cout << "cases: " << cases.size() << '\n';
        const std::vector<Case> extra = read_cases(env.src / "CASI_EXTRA.txt");
        std::cout << "extra cases (not from the specification): " << extra.size() << '\n';
        run_corpus(env, cases);
        run_corpus(env, extra);
        run_crlf_test(env);
        run_binary_tests(env, cases);
        run_large_test(env);
    } catch (const UsageError& e) {
        std::cout << "FAIL: " << e.message << '\n';
        ++g_failures;
    } catch (const std::exception& e) {
        std::cout << "FAIL: exception " << e.what() << '\n';
        ++g_failures;
    }
    for (const std::string& d : g_discrepancies) std::cout << "KNOWN DISCREPANCY: " << d << '\n';
    std::cout << "checks: " << g_checks << ", failures: " << g_failures << ", known discrepancies: " << g_discrepancies.size()
              << '\n';
    std::cout << (g_failures == 0 ? "cert corpus: OK\n" : "cert corpus: FAILED\n");
    return g_failures == 0 ? 0 : 1;
}
