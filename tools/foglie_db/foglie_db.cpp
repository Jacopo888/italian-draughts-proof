// foglie_db -- database leaves used by a certificate closure, and the study of
// their support down to <= N pieces (docs/LEAVES_9_10.md).
//
// Read-only measurement tool, NOT part of the trusted base. Everything that
// decides what a record is, what a successor is and what the database says is
// the unmodified code of verify/ and egdb_raw/, linked as a library:
//   * certificate readers: cert::open_binary_certificate / make_text_certificate
//     (read_header + read_body = the complete read and integrity of phase 1
//     of CERTIFICATE_SPEC 7.1, then record_at);
//   * succ(q) and foglia(q): cert::make_dama_instance (DamaInstance::successors
//     and ::leaf, the checker's own functions), over cert::open_kingsrow2 or a
//     fake table;
//   * classification, expansion of excluded positions (greatest fixed point),
//     per-leaf check: scan::classify / DirectClassifier, scan::Expander,
//     scan::check_leaf (docs/COHERENCE_SCAN.md 2).
// The only logic written here is: which records to count (a `foglia` record
// whose node has moves = a database read, exactly the branch of
// Checker::check_record in cert_check.cpp), the closure of the references
// (as phase 1 of the checker), counting, an external merge for distinct
// positions, and the support walk of `sostegno`.
//
// Subcommands:
//   foglie_db conta --principale <file> --pacchetto <dir> --db <kingsrow2|finta> <path>
//                   --lavoro <dir> --uscita <dir> [--thread N] [--campione K] [--seme S]
//                   [--cache-mib M] [--limite-file N]
//   foglie_db sostegno --db <kingsrow2|finta> <path> --obiettivo <W|B> --posizioni <file>
//                   --uscita <dir> [--soglia N] [--thread N] [--max-nodi N]
//                   [--max-espansione N] [--memo N] [--secondi S] [--usate <file>]
//                   [--certificati <dir>] [--max-certificato N] [--lavoro <dir>]
#include "dama_verify/cert.hpp"
#include "dama_verify/kingsrow2.hpp"
#include "dama_verify/scan.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <deque>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <mutex>
#include <queue>
#include <set>
#include <sstream>
#include <thread>
#include <tuple>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

namespace fs = std::filesystem;
using namespace dv;
using cert::NodeKey;
using cert::Player;
using cert::Value;

namespace {

// ------------------------------------------------------------------ keys
std::uint32_t be32(const NodeKey& k, std::size_t at) {
    auto b = [&](std::size_t i) { return std::uint32_t{static_cast<unsigned char>(k[i])}; };
    return (b(at) << 24) | (b(at + 1) << 16) | (b(at + 2) << 8) | b(at + 3);
}
std::uint32_t be32p(const std::uint8_t* p) {
    return (std::uint32_t{p[0]} << 24) | (std::uint32_t{p[1]} << 16) | (std::uint32_t{p[2]} << 8) | p[3];
}
struct Mat {
    int bm = 0, bk = 0, wm = 0, wk = 0, side = 0;  // side: 0 = W to move, 1 = B
    int pieces() const { return bm + bk + wm + wk; }
};
Mat material(const std::uint8_t* key) {
    const std::uint32_t w = be32p(key + 1), b = be32p(key + 5), k = be32p(key + 9);
    Mat m;
    m.side = key[0];
    m.wm = std::popcount(w & ~k);
    m.wk = std::popcount(w & k);
    m.bm = std::popcount(b & ~k);
    m.bk = std::popcount(b & k);
    return m;
}
Mat material(const NodeKey& key) { return material(reinterpret_cast<const std::uint8_t*>(key.data())); }
int pieces(const NodeKey& key) { return std::popcount(be32(key, 1) | be32(key, 5)); }

// Slice key used by all tables: bm | bk<<4 | wm<<8 | wk<<12 | side<<16 | value<<17.
std::uint32_t slice_key(const Mat& m, int value) {
    return static_cast<std::uint32_t>(m.bm | (m.bk << 4) | (m.wm << 8) | (m.wk << 12) | (m.side << 16) | (value << 17));
}
std::string slice_name(std::uint32_t s) {  // "bm bk wm wk" digits, as egdb_raw::Material
    std::string r;
    for (int i = 0; i < 4; ++i) r += static_cast<char>('0' + ((s >> (4 * i)) & 15));
    return r;
}
int slice_pieces(std::uint32_t s) {
    return static_cast<int>((s & 15) + ((s >> 4) & 15) + ((s >> 8) & 15) + ((s >> 12) & 15));
}
char side_char(int s) { return s == 0 ? 'W' : 'B'; }
char value_char(int v) { return v == 0 ? 'V' : (v == 1 ? 'P' : 'S'); }
int value_code(Value v) { return v == Value::V ? 0 : (v == Value::P ? 1 : 2); }

std::uint64_t splitmix(std::uint64_t x) {
    x += 0x9e3779b97f4a7c15ull;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ull;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebull;
    return x ^ (x >> 31);
}
std::uint64_t key_hash(const std::uint8_t* k, std::uint64_t seed) {
    std::uint64_t a = 0, b = 0;
    std::memcpy(&a, k, 8);
    std::memcpy(&b, k + 8, 5);
    return splitmix(splitmix(a ^ seed) ^ b);
}

std::string fen_of(const NodeKey& k) {
    Position p;
    if (!cert::decode_key(k, p)) return "-";
    return to_fen(p);
}

double now_s() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

[[noreturn]] void die(const std::string& m) {
    std::cerr << "foglie_db: " << m << "\n";
    std::exit(2);
}

// ------------------------------------------------------------------ database
struct DbArg {
    std::string kind, path;
};
std::unique_ptr<cert::RawReader> open_db(const DbArg& a) {
    if (a.kind == "kingsrow2") return cert::open_kingsrow2(a.path);
    if (a.kind == "finta") return cert::load_fake_table(a.path);
    die("--db: tipo sconosciuto " + a.kind);
}

// ------------------------------------------------------------------ runs
// One entry of a run: 13-byte key, tag, count of database-leaf records (LE).
constexpr std::size_t kEntry = 18;
constexpr std::uint8_t kLeaf = 4, kExp = 8, kRule = 16, kConflict = 32;
struct Entry {
    std::array<std::uint8_t, kEntry> b{};
    const std::uint8_t* key() const { return b.data(); }
    std::uint8_t tag() const { return b[13]; }
    std::uint32_t count() const {
        std::uint32_t c;
        std::memcpy(&c, b.data() + 14, 4);
        return c;
    }
    void set_count(std::uint32_t c) { std::memcpy(b.data() + 14, &c, 4); }
};
bool entry_less(const Entry& a, const Entry& b) { return std::memcmp(a.b.data(), b.b.data(), 13) < 0; }

class RunReader {
public:
    explicit RunReader(const std::string& path) : f_(std::fopen(path.c_str(), "rb")), buf_(kEntry * 32768) {
        if (!f_) die("impossibile aprire " + path);
    }
    ~RunReader() {
        if (f_) std::fclose(f_);
    }
    RunReader(const RunReader&) = delete;
    bool next(Entry& e) {
        if (pos_ == len_) {
            len_ = std::fread(buf_.data(), 1, buf_.size(), f_);
            pos_ = 0;
            if (len_ == 0) return false;
            if (len_ % kEntry != 0) die("run troncato");
        }
        std::memcpy(e.b.data(), buf_.data() + pos_, kEntry);
        pos_ += kEntry;
        return true;
    }

private:
    std::FILE* f_;
    std::vector<std::uint8_t> buf_;
    std::size_t pos_ = 0, len_ = 0;
};

class RunWriter {
public:
    explicit RunWriter(const std::string& path) : f_(std::fopen(path.c_str(), "wb")) {
        if (!f_) die("impossibile scrivere " + path);
        std::setvbuf(f_, nullptr, _IOFBF, 1 << 20);
    }
    ~RunWriter() { close(); }
    void put(const Entry& e) {
        if (std::fwrite(e.b.data(), 1, kEntry, f_) != kEntry) die("errore di scrittura di un run");
        ++n_;
    }
    void close() {
        if (f_ && std::fclose(f_) != 0) die("errore di chiusura di un run");
        f_ = nullptr;
    }
    std::uint64_t entries() const { return n_; }

private:
    std::FILE* f_;
    std::uint64_t n_ = 0;
};

// Combines b into a (same key): tags OR-ed, counts summed; two different
// values of a leaf flag a conflict (the database value is a function of the
// position, so it must never happen).
void combine(Entry& a, const Entry& b) {
    std::uint8_t ta = a.tag(), tb = b.tag();
    if ((ta & kLeaf) && (tb & kLeaf) && (ta & 3) != (tb & 3)) ta |= kConflict;
    std::uint8_t t = static_cast<std::uint8_t>((ta | tb) & ~3);
    t |= (ta & kLeaf) ? (ta & 3) : (tb & 3);
    a.b[13] = t;
    a.set_count(a.count() + b.count());
}

// K-way merge of sorted runs into a callback receiving distinct keys in order.
template <class F>
void merge_runs(const std::vector<std::string>& inputs, F&& emit) {
    std::vector<std::unique_ptr<RunReader>> rd;
    for (const auto& p : inputs) rd.push_back(std::make_unique<RunReader>(p));
    using Item = std::pair<Entry, std::size_t>;
    auto cmp = [](const Item& a, const Item& b) { return entry_less(b.first, a.first); };
    std::priority_queue<Item, std::vector<Item>, decltype(cmp)> heap(cmp);
    for (std::size_t i = 0; i < rd.size(); ++i) {
        Entry e;
        if (rd[i]->next(e)) heap.push({e, i});
    }
    bool have = false;
    Entry cur;
    while (!heap.empty()) {
        Item it = heap.top();
        heap.pop();
        if (have && std::memcmp(cur.b.data(), it.first.b.data(), 13) == 0) {
            combine(cur, it.first);
        } else {
            if (have) emit(cur);
            if (have && std::memcmp(cur.b.data(), it.first.b.data(), 13) > 0) die("run non ordinato");
            cur = it.first;
            have = true;
        }
        Entry e;
        if (rd[it.second]->next(e)) heap.push({e, it.second});
    }
    if (have) emit(cur);
}

// Merges any number of runs: groups of at most `fan` first (to intermediate
// runs under `tmp`), then the final merge into `emit`.
template <class F>
void merge_all(std::vector<std::string> inputs, const std::string& tmp, std::size_t fan, F&& emit) {
    int level = 0;
    while (inputs.size() > fan) {
        std::vector<std::string> next;
        for (std::size_t i = 0; i < inputs.size(); i += fan) {
            const std::vector<std::string> group(inputs.begin() + static_cast<std::ptrdiff_t>(i),
                                                 inputs.begin() + static_cast<std::ptrdiff_t>(std::min(inputs.size(), i + fan)));
            const std::string out = tmp + "/merge_" + std::to_string(level) + "_" + std::to_string(next.size()) + ".run";
            {
                RunWriter w(out);
                merge_runs(group, [&](const Entry& e) { w.put(e); });
            }
            if (level > 0) {
                for (const auto& g : group) fs::remove(g);
            }
            next.push_back(out);
        }
        inputs = std::move(next);
        ++level;
    }
    merge_runs(inputs, emit);
}

// ------------------------------------------------------------------ conta
struct FileInfo {
    std::string path;
    Digest hash{};
    bool binary = false;
    std::string name;  // `nome` of a text certificate
    std::uint64_t size = 0;
};

std::string text_name(const std::string& bytes) {
    const auto lines = cert::split_text_lines(bytes);
    if (lines.size() < 2 || lines[0].tokens.empty() || lines[0].tokens[0] != "CERTIFICATO") return "";
    const auto& l = lines[1];
    if (!l.error.empty() || l.tokens.size() != 2 || l.tokens[0] != "nome" || !cert::is_id(l.tokens[1])) return "";
    return l.tokens[1];
}

FileInfo describe(const std::string& path) {
    FileInfo f;
    f.path = path;
    f.size = fs::file_size(path);
    std::string first(8, '\0');
    {
        std::ifstream in(path, std::ios::binary);
        if (!in) die("impossibile aprire " + path);
        in.read(first.data(), 8);
        first.resize(static_cast<std::size_t>(in.gcount()));
    }
    f.binary = cert::is_binary_bytes(first);
    f.hash = cert::file_content_hash(path);
    if (!f.binary) f.name = text_name(cert::read_file(path));
    return f;
}

constexpr int kMaxPieces = 25;
struct Stats {
    std::uint64_t certificates = 0;
    std::uint64_t records = 0, exits = 0, refs = 0;
    std::uint64_t genre[4] = {};                       // by Genre code 1..3
    std::uint64_t by_pieces[kMaxPieces][4] = {};       // records by pieces and genre
    std::uint64_t rule_leaf[2] = {};                   // foglia without moves, side to move = X / Y
    std::uint64_t rule_leaf_pieces[kMaxPieces] = {};
    std::uint64_t db_leaf_pieces[kMaxPieces] = {};
    std::map<std::uint32_t, std::uint64_t> db_leaf;    // slice key -> records
    std::uint64_t out_of_domain = 0, false_label = 0, uncertified = 0;  // what the checker would reject
    std::uint64_t db_mismatch = 0, rules_mismatch = 0;  // headers different from the loaded db / rules
    void add(const Stats& o) {
        certificates += o.certificates;
        records += o.records;
        exits += o.exits;
        refs += o.refs;
        for (int i = 0; i < 4; ++i) genre[i] += o.genre[i];
        for (int p = 0; p < kMaxPieces; ++p) {
            for (int i = 0; i < 4; ++i) by_pieces[p][i] += o.by_pieces[p][i];
            rule_leaf_pieces[p] += o.rule_leaf_pieces[p];
            db_leaf_pieces[p] += o.db_leaf_pieces[p];
        }
        rule_leaf[0] += o.rule_leaf[0];
        rule_leaf[1] += o.rule_leaf[1];
        for (const auto& [k, v] : o.db_leaf) db_leaf[k] += v;
        out_of_domain += o.out_of_domain;
        false_label += o.false_label;
        uncertified += o.uncertified;
        db_mismatch += o.db_mismatch;
        rules_mismatch += o.rules_mismatch;
    }
};

struct FileResult {
    bool done = false;
    std::string error;
    cert::Header header;
    std::vector<cert::Ref> refs;
    Stats st;
    std::string run;
    std::uint64_t run_entries = 0;
    double seconds = 0;
};

bool non_perde(Player x, Player side, Value v) {
    return (side == x && (v == Value::V || v == Value::P)) || (side != x && (v == Value::P || v == Value::S));
}
bool perde(Player x, Player side, Value v) { return (side == x && v == Value::S) || (side != x && v == Value::V); }

// Reads one certificate exactly as phase 1 of the checker (read_header,
// read_body), then visits its records: for a `foglia` record, succ(q) by the
// instance; if non-empty, foglia(q) by the instance (database read), as in
// Checker::check_record.
void process_file(const FileInfo& f, cert::Instance& inst, std::uint64_t cache_bytes, const std::string& run_path,
                  FileResult& r) {
    const double t0 = now_s();
    cert::BlockCache cache(cache_bytes);
    std::unique_ptr<cert::Certificate> c =
        f.binary ? cert::open_binary_certificate(f.path, cache) : cert::make_text_certificate(f.path, cert::read_file(f.path));
    c->read_header(inst);
    c->read_body(inst);
    r.header = c->header();
    r.refs = c->refs();
    const cert::Header& h = r.header;
    Stats& st = r.st;
    st.certificates = 1;
    st.refs = r.refs.size();
    st.exits = c->exit_count();
    st.records = c->record_count();
    if (!(h.db == inst.loaded_db())) st.db_mismatch = 1;
    if (h.rules != cert::rules_hash()) st.rules_mismatch = 1;
    const bool np = h.kind == cert::Kind::NonPerde;
    const Player x = h.goal;

    std::vector<Entry> pending;  // text certificates: records are not sorted
    std::unique_ptr<RunWriter> w;
    if (f.binary) w = std::make_unique<RunWriter>(run_path);
    Entry last;
    bool have_last = false;
    auto put = [&](const NodeKey& key, std::uint8_t tag, std::uint32_t cnt) {
        Entry e;
        std::memcpy(e.b.data(), key.data(), 13);
        e.b[13] = tag;
        e.set_count(cnt);
        if (!f.binary) {
            pending.push_back(e);
            return;
        }
        if (have_last && !entry_less(last, e)) die("record non ordinati in " + f.path);
        last = e;
        have_last = true;
        w->put(e);
    };

    std::vector<NodeKey> succ;
    for (std::uint64_t i = 0; i < st.records; ++i) {
        const cert::Record q = c->record_at(i);
        const int g = static_cast<int>(q.genre);
        const int n = pieces(q.node);
        ++st.genre[g];
        ++st.by_pieces[n][g];
        if (q.genre != cert::Genre::Foglia) {
            if (n == 9 || n == 10) put(q.node, kExp, 0);
            continue;
        }
        inst.successors(q.node, succ);
        const Player side = inst.side(q.node);
        if (succ.empty()) {  // the rule: no database read (CERTIFICATE_SPEC 1.1, D3)
            ++st.rule_leaf[side == x ? 0 : 1];
            ++st.rule_leaf_pieces[n];
            if (n == 9 || n == 10) put(q.node, kRule, 0);
            continue;
        }
        const cert::LeafAnswer a = inst.leaf(q.node);  // the database read
        if (!a.leaf) {
            ++st.out_of_domain;
            continue;
        }
        if (np ? !non_perde(x, side, a.value) : !perde(x, side, a.value)) ++st.false_label;
        if (!np && !a.certified) ++st.uncertified;
        const int v = value_code(a.value);
        const Mat m = material(q.node);
        ++st.db_leaf[slice_key(m, v)];
        ++st.db_leaf_pieces[n];
        put(q.node, static_cast<std::uint8_t>(kLeaf | v), 1);
    }
    if (!f.binary) {
        std::sort(pending.begin(), pending.end(), entry_less);
        RunWriter tw(run_path);
        for (std::size_t i = 0; i < pending.size(); ++i) {
            if (i > 0 && std::memcmp(pending[i].b.data(), pending[i - 1].b.data(), 13) == 0) die("record ripetuto in " + f.path);
            tw.put(pending[i]);
        }
        r.run_entries = tw.entries();
    } else {
        w->close();
        r.run_entries = w->entries();
    }
    r.run = run_path;
    r.seconds = now_s() - t0;
    r.done = true;
}

struct Args {
    std::map<std::string, std::vector<std::string>> opt;
    bool has(const std::string& k) const { return opt.count(k) != 0; }
    std::string get(const std::string& k, const std::string& d = "") const {
        auto it = opt.find(k);
        return it == opt.end() || it->second.empty() ? d : it->second[0];
    }
    std::uint64_t num(const std::string& k, std::uint64_t d) const {
        if (!has(k)) return d;
        return std::stoull(get(k));
    }
};
Args parse_args(const std::vector<std::string>& a, const std::map<std::string, int>& arity) {
    Args r;
    for (std::size_t i = 0; i < a.size(); ++i) {
        auto it = arity.find(a[i]);
        if (it == arity.end()) die("opzione sconosciuta: " + a[i]);
        std::vector<std::string> v;
        for (int j = 0; j < it->second; ++j) {
            if (i + 1 >= a.size()) die(a[i] + ": argomenti mancanti");
            v.push_back(a[++i]);
        }
        r.opt[a[i - it->second]] = v;
    }
    return r;
}

std::string kind_goal(const cert::Header& h) {
    return std::string(h.kind == cert::Kind::NonPerde ? "NON_PERDE" : "PERDE") + "_" + cert::player_char(h.goal);
}

void write_stats(std::ostream& o, const std::string& g, const Stats& s) {
    o << g << " certificati " << s.certificates << " record " << s.records << " uscite " << s.exits
      << " riferimenti " << s.refs << "\n";
    o << g << " record_per_genere scelta " << s.genre[1] << " tutte " << s.genre[2] << " foglia " << s.genre[3] << "\n";
    std::uint64_t db = 0;
    for (int p = 0; p < kMaxPieces; ++p) db += s.db_leaf_pieces[p];
    o << g << " foglie_regola X_al_tratto " << s.rule_leaf[0] << " Y_al_tratto " << s.rule_leaf[1] << "\n";
    o << g << " foglie_database_record " << db << "\n";
    o << g << " anomalie fuori_dominio " << s.out_of_domain << " etichetta_che_non_sostiene " << s.false_label
      << " sconfitta_non_certificata " << s.uncertified << " database_diverso " << s.db_mismatch
      << " regole_diverse " << s.rules_mismatch << "\n";
    for (int p = 0; p < kMaxPieces; ++p) {
        const auto& b = s.by_pieces[p];
        if (b[1] + b[2] + b[3] == 0) continue;
        o << g << " pezzi " << p << " scelta " << b[1] << " tutte " << b[2] << " foglia " << b[3]
          << " di_cui_database " << s.db_leaf_pieces[p] << " di_cui_regola " << s.rule_leaf_pieces[p] << "\n";
    }
}

int cmd_conta(const std::vector<std::string>& a) {
    const Args args = parse_args(a, {{"--principale", 1}, {"--pacchetto", 1}, {"--db", 2}, {"--lavoro", 1},
                                     {"--uscita", 1}, {"--thread", 1}, {"--campione", 1}, {"--seme", 1},
                                     {"--cache-mib", 1}, {"--limite-file", 1}, {"--ventaglio", 1}});
    for (const char* k : {"--principale", "--db", "--lavoro", "--uscita"}) {
        if (!args.has(k)) die(std::string("manca ") + k);
    }
    const double t_start = now_s();
    const std::string principal = args.get("--principale");
    const std::string work = args.get("--lavoro"), outdir = args.get("--uscita");
    const unsigned threads = static_cast<unsigned>(args.num("--thread", 1));
    const std::uint64_t sample_k = args.num("--campione", 1000);
    const std::uint64_t seed = args.num("--seme", 20261122);
    const std::uint64_t cache_bytes = args.num("--cache-mib", 64) << 20;
    const std::uint64_t file_limit = args.num("--limite-file", 0);
    const std::size_t fan = std::max<std::uint64_t>(2, args.num("--ventaglio", 400));
    fs::create_directories(work + "/run");
    fs::create_directories(outdir);
    const DbArg dba{args.opt.at("--db")[0], args.opt.at("--db")[1]};
    std::unique_ptr<cert::RawReader> shared = open_db(dba);

    // Package (7.3): the files of the folder plus the principal.
    std::vector<std::string> paths{principal};
    if (args.has("--pacchetto")) {
        std::vector<std::string> more;
        for (const auto& e : fs::directory_iterator(args.get("--pacchetto"))) {
            if (e.is_regular_file()) more.push_back(e.path().string());
        }
        std::sort(more.begin(), more.end());
        for (auto& p : more) {
            if (fs::weakly_canonical(p) != fs::weakly_canonical(principal)) paths.push_back(p);
        }
    }
    std::vector<FileInfo> files(paths.size());
    {
        std::atomic<std::size_t> next{0};
        std::vector<std::thread> pool;
        for (unsigned t = 0; t < threads; ++t) {
            pool.emplace_back([&] {
                for (std::size_t i; (i = next++) < paths.size();) files[i] = describe(paths[i]);
            });
        }
        for (auto& th : pool) th.join();
    }
    std::cerr << "pacchetto: " << files.size() << " file\n";

    // Closure (phase 1 of 7.1): breadth-first from the principal. The headers
    // and references of binary files are only known after read_body, so the
    // files are read in waves: the principal, then every new target.
    std::vector<FileResult> res(files.size());
    std::vector<int> order;            // visit order (indices into files)
    std::vector<char> queued(files.size(), 0);
    std::vector<std::string> missing;  // references that resolve to no file
    std::mutex mu;
    auto resolve = [&](const cert::Ref& ref) -> int {
        if (ref.by_name) {
            int found = -1;
            for (std::size_t i = 0; i < files.size(); ++i) {
                if (!files[i].binary && files[i].name == ref.name) {
                    if (found >= 0 && files[static_cast<std::size_t>(found)].hash != files[i].hash) die("nome ripetuto " + ref.name);
                    if (found < 0) found = static_cast<int>(i);
                }
            }
            return found;
        }
        for (std::size_t i = 0; i < files.size(); ++i) {
            if (files[i].hash == ref.hash) return static_cast<int>(i);
        }
        return -1;
    };
    std::vector<int> wave{0};
    queued[0] = 1;
    std::uint64_t processed = 0;
    while (!wave.empty()) {
        // Larger files first, for the balance of the threads.
        std::sort(wave.begin(), wave.end(), [&](int x, int y) { return files[static_cast<std::size_t>(x)].size > files[static_cast<std::size_t>(y)].size; });
        std::atomic<std::size_t> next{0};
        std::atomic<std::uint64_t> done{0};
        std::vector<std::thread> pool;
        for (unsigned t = 0; t < threads; ++t) {
            pool.emplace_back([&] {
                auto inst = cert::make_dama_instance(scan::share_reader(*shared));
                for (std::size_t i; (i = next++) < wave.size();) {
                    const auto fi = static_cast<std::size_t>(wave[i]);
                    try {
                        process_file(files[fi], *inst, cache_bytes, work + "/run/" + std::to_string(fi) + ".run", res[fi]);
                    } catch (const cert::Violation& v) {
                        res[fi].error = v.code + " " + v.node + " " + v.detail;
                    } catch (const cert::UsageError& u) {
                        res[fi].error = "uso: " + u.message;
                    } catch (const std::exception& e) {
                        res[fi].error = std::string("eccezione: ") + e.what();
                    }
                    const std::uint64_t d = ++done;
                    if (d % 50 == 0 || d == wave.size()) {
                        std::lock_guard<std::mutex> lk(mu);
                        std::cerr << "  letti " << d << "/" << wave.size() << " (" << std::fixed << std::setprecision(0)
                                  << now_s() - t_start << " s)\n";
                    }
                }
            });
        }
        for (auto& th : pool) th.join();
        std::vector<int> next_wave;
        for (int fi : wave) {
            order.push_back(fi);
            ++processed;
            const FileResult& r = res[static_cast<std::size_t>(fi)];
            if (!r.done) continue;
            for (const cert::Ref& ref : r.refs) {
                const int t = resolve(ref);
                if (t < 0) {
                    missing.push_back(ref.target_text());
                    continue;
                }
                if (queued[static_cast<std::size_t>(t)]) continue;
                if (file_limit != 0 && processed + next_wave.size() >= file_limit) continue;
                queued[static_cast<std::size_t>(t)] = 1;
                next_wave.push_back(t);
            }
        }
        wave = std::move(next_wave);
    }
    const double t_read = now_s();

    // Aggregation over the closure, by (type, goal) of the certificate.
    std::map<std::string, Stats> groups;
    Stats total;
    std::uint64_t errors = 0;
    std::vector<std::string> runs;
    std::ofstream pc(outdir + "/per_certificato.tsv");
    pc << "impronta\tformato\ttipo_obiettivo\trecord\tuscite\triferimenti\tfoglie_database\tfoglie_db_9\tfoglie_db_10\tfoglie_regola\tsecondi\terrore\n";
    for (int fi : order) {
        const FileInfo& f = files[static_cast<std::size_t>(fi)];
        const FileResult& r = res[static_cast<std::size_t>(fi)];
        std::uint64_t db = 0;
        for (int p = 0; p < kMaxPieces; ++p) db += r.st.db_leaf_pieces[p];
        pc << to_hex(f.hash) << "\t" << (f.binary ? "bin" : "txt") << "\t" << (r.done ? kind_goal(r.header) : "-") << "\t"
           << r.st.records << "\t" << r.st.exits << "\t" << r.st.refs << "\t" << db << "\t" << r.st.db_leaf_pieces[9]
           << "\t" << r.st.db_leaf_pieces[10] << "\t" << r.st.rule_leaf[0] + r.st.rule_leaf[1] << "\t" << std::fixed
           << std::setprecision(1) << r.seconds << "\t" << (r.error.empty() ? "-" : r.error) << "\n";
        if (!r.done) {
            ++errors;
            continue;
        }
        groups[kind_goal(r.header)].add(r.st);
        total.add(r.st);
        runs.push_back(r.run);
    }
    pc.close();

    // Distinct positions: k-way merge of the per-file sorted runs.
    std::map<std::uint32_t, std::uint64_t> distinct;   // slice key -> distinct db leaves
    std::uint64_t distinct_pieces[kMaxPieces] = {};
    std::uint64_t conflicts = 0;
    std::map<std::uint64_t, std::uint64_t> mult[2];    // 9 / 10: records per distinct leaf -> positions
    std::uint64_t leaf_also_expanded[2] = {}, expanded_only[2] = {}, rule_only[2] = {}, leaf_also_rule[2] = {};
    using SItem = std::pair<std::uint64_t, std::array<std::uint8_t, 18>>;
    std::priority_queue<SItem> sample[2];
    const std::string dist_path = work + "/distinte_9_10.bin";
    std::FILE* dist = std::fopen(dist_path.c_str(), "wb");
    if (!dist) die("impossibile scrivere " + dist_path);
    std::setvbuf(dist, nullptr, _IOFBF, 1 << 20);
    std::uint64_t dist_written = 0;
    merge_all(runs, work, fan, [&](const Entry& e) {
        const Mat m = material(e.key());
        const int n = m.pieces();
        const std::uint8_t t = e.tag();
        if (t & kConflict) ++conflicts;
        const int s = (n == 9) ? 0 : (n == 10 ? 1 : -1);
        if (t & kLeaf) {
            ++distinct[slice_key(m, t & 3)];
            ++distinct_pieces[n];
            if (s >= 0) {
                ++mult[s][e.count()];
                if (t & kExp) ++leaf_also_expanded[s];
                if (t & kRule) ++leaf_also_rule[s];
                std::uint8_t rec[14];
                std::memcpy(rec, e.key(), 13);
                rec[13] = static_cast<std::uint8_t>(t & 3);
                if (std::fwrite(rec, 1, 14, dist) != 14) die("errore di scrittura di " + dist_path);
                ++dist_written;
                const std::uint64_t h = key_hash(e.key(), seed);
                if (sample[s].size() < sample_k || h < sample[s].top().first) {
                    sample[s].push({h, e.b});
                    if (sample[s].size() > sample_k) sample[s].pop();
                }
            }
        } else if (s >= 0) {
            if (t & kExp) ++expanded_only[s];
            else if (t & kRule) ++rule_only[s];
        }
    });
    if (std::fclose(dist) != 0) die("errore di chiusura di " + dist_path);
    const double t_end = now_s();

    // ---- outputs
    std::ofstream o(outdir + "/conta.txt");
    o << "FOGLIE-DB 1\n";
    o << "principale " << principal << " " << to_hex(files[0].hash) << "\n";
    o << "database " << cert::db_text(shared->identity()) << "\n";
    o << "regole " << to_hex(cert::rules_hash()) << "\n";
    o << "eseguibile " << scan::executable_hash() << "\n";
    o << "file_nel_pacchetto " << files.size() << " nella_chiusura " << order.size() << " letti " << (order.size() - errors)
      << " errori " << errors << " fuori_dalla_chiusura " << files.size() - order.size() << "\n";
    o << "riferimenti_non_risolti " << missing.size() << "\n";
    for (std::size_t i = 0; i < std::min<std::size_t>(missing.size(), 20); ++i) o << "non_risolto " << missing[i] << "\n";
    if (file_limit != 0) o << "LIMITE_FILE " << file_limit << " (chiusura parziale: solo prova)\n";
    write_stats(o, "TOTALE", total);
    for (const auto& [g, s] : groups) write_stats(o, g, s);
    o << "distinte_conflitti_di_valore " << conflicts << "\n";
    std::uint64_t d28 = 0, r28 = 0;
    for (int p = 2; p <= 8; ++p) {
        d28 += distinct_pieces[p];
        r28 += total.db_leaf_pieces[p];
    }
    o << "foglie_database pezzi 2-8 record " << r28 << " distinte " << d28 << "\n";
    for (int p = 2; p <= 10; ++p) {
        o << "foglie_database pezzi " << p << " record " << total.db_leaf_pieces[p] << " distinte " << distinct_pieces[p] << "\n";
    }
    for (int s = 0; s < 2; ++s) {
        const int n = 9 + s;
        o << "pezzi " << n << " distinte_anche_espanse_altrove " << leaf_also_expanded[s] << " distinte_anche_foglia_di_regola "
          << leaf_also_rule[s] << " solo_espanse " << expanded_only[s] << " solo_foglia_di_regola " << rule_only[s] << "\n";
        for (const auto& [c, k] : mult[s]) o << "molteplicita " << n << " record " << c << " posizioni " << k << "\n";
    }
    o << "file_distinte_9_10 " << dist_path << " voci " << dist_written << "\n";
    o << "secondi lettura " << std::fixed << std::setprecision(1) << t_read - t_start << " fusione " << t_end - t_read
      << " totale " << t_end - t_start << " thread " << threads << "\n";
    o.close();

    // Per slice: records (from the per-file counts) and distinct positions.
    std::ofstream fe(outdir + "/fette.tsv");
    fe << "pezzi\tfetta_bm_bk_wm_wk\ttratto\tvalore\trecord\tdistinte\n";
    std::set<std::uint32_t> keys;
    for (const auto& [k, v] : total.db_leaf) keys.insert(k);
    for (const auto& [k, v] : distinct) keys.insert(k);
    std::vector<std::uint32_t> ks(keys.begin(), keys.end());
    std::sort(ks.begin(), ks.end(), [](std::uint32_t x, std::uint32_t y) {
        const int px = slice_pieces(x), py = slice_pieces(y);
        if (px != py) return px < py;
        return x < y;
    });
    for (std::uint32_t k : ks) {
        const auto r = total.db_leaf.count(k) ? total.db_leaf.at(k) : 0;
        const auto d = distinct.count(k) ? distinct.at(k) : 0;
        fe << slice_pieces(k) << "\t" << slice_name(k & 0xffff) << "\t" << side_char((k >> 16) & 1) << "\t"
           << value_char(static_cast<int>(k >> 17)) << "\t" << r << "\t" << d << "\n";
    }
    fe.close();

    // Uniform sample without replacement of the distinct 9- and 10-piece
    // leaves: the k smallest values of a fixed hash of the key (bottom-k).
    for (int s = 0; s < 2; ++s) {
        std::vector<SItem> v;
        while (!sample[s].empty()) {
            v.push_back(sample[s].top());
            sample[s].pop();
        }
        std::sort(v.begin(), v.end());
        std::ofstream c(outdir + "/campione_" + std::to_string(9 + s) + ".txt");
        for (const auto& [h, b] : v) {
            Entry e;
            e.b = b;
            const NodeKey key(reinterpret_cast<const char*>(e.key()), 13);
            c << fen_of(key) << "\t" << value_char(e.tag() & 3) << "\t" << e.count() << "\n";
        }
    }
    std::cerr << "fatto in " << std::fixed << std::setprecision(1) << t_end - t_start << " s\n";
    return errors == 0 && missing.empty() ? 0 : 1;
}

// ------------------------------------------------------------------ sostegno
// The support walk of one used leaf q (docs/LEAVES_9_10.md 4): the closure
// that a NON_PERDE certificate for G_X rooted at q needs when it continues
// inside the zone of more than `soglia` pieces, guided by the labels:
//   * a node u with more than `soglia` pieces, or a non-leaf node (excluded
//     position, CERTIFICATE_SPEC 3.3) with at most `soglia` pieces, is expanded:
//     X to move keeps ONE successor s with ok_X(s), Y to move needs ok_X(s) for
//     every s (ok_X as in COHERENCE_SCAN 1.4: no moves with Y to move; a valid leaf
//     labelled "X does not lose"; an excluded position with NL_X, from
//     scan::Expander);
//   * a valid leaf with at most `soglia` pieces, or a node without moves with
//     Y to move, is terminal.
// Every valid leaf with more than `soglia` pieces in the closure is also
// checked with scan::check_leaf (the scan's own per-leaf check): a violation
// for X is a label not preserved, i.e. an incoherence.
struct Support {
    std::string fen;
    int pieces = 0;
    std::string slice;
    char side = '?', value = '?';
    std::string status = "ok";  // ok | violazione | censurato_nodi | censurato_tempo | censurato_espansione | non_foglia | errore
    std::string detail;
    std::uint64_t high_leaf = 0, high_excl = 0;     // closure nodes with > soglia pieces: valid leaves / excluded
    std::uint64_t low_excl = 0;                     // excluded nodes with <= soglia pieces, expanded
    std::uint64_t term_leaf = 0, term_nomoves = 0;  // distinct terminals: valid leaves <= soglia / Y without moves
    std::uint64_t high_leaf_used = 0;               // high valid leaves that are themselves used leaves
    std::uint64_t mismatches = 0;                   // diagnostic of COHERENCE_SCAN 3 at the high leaves
    std::uint64_t depth = 0;                        // BFS depth of the walk
    std::uint64_t high9 = 0, high10 = 0;            // expanded nodes above soglia with 9 / 10 pieces
    std::uint64_t high_kings = 0;                   // ... of which with at least one king
    std::uint64_t frontier = 0;                     // nodes still to expand when the walk stopped
    std::string profile;                            // expanded nodes by BFS depth, comma separated
    std::uint64_t expansions = 0, solved = 0, max_graph = 0;
    double seconds = 0;
    std::vector<NodeKey> nodes;  // the expanded nodes (for the union)
};

class UsedSet {  // sorted file of 14-byte records (key, value), mapped
public:
    explicit UsedSet(const std::string& path) {
        fd_ = ::open(path.c_str(), O_RDONLY);
        if (fd_ < 0) die("impossibile aprire " + path);
        struct stat st {};
        ::fstat(fd_, &st);
        n_ = static_cast<std::uint64_t>(st.st_size) / 14;
        if (n_ > 0) {
            p_ = static_cast<const std::uint8_t*>(::mmap(nullptr, static_cast<std::size_t>(st.st_size), PROT_READ, MAP_SHARED, fd_, 0));
            if (p_ == MAP_FAILED) die("mmap di " + path);
        }
    }
    bool contains(const NodeKey& k) const {
        std::uint64_t lo = 0, hi = n_;
        while (lo < hi) {
            const std::uint64_t mid = lo + (hi - lo) / 2;
            const int c = std::memcmp(p_ + mid * 14, k.data(), 13);
            if (c == 0) return true;
            if (c < 0) lo = mid + 1;
            else hi = mid;
        }
        return false;
    }
    std::uint64_t size() const { return n_; }

private:
    int fd_ = -1;
    const std::uint8_t* p_ = nullptr;
    std::uint64_t n_ = 0;
};

struct SupportCfg {
    Player x = Player::W;
    int soglia = 8;
    std::uint64_t max_nodes = 2'000'000;
    double max_seconds = 1800;
    const UsedSet* used = nullptr;
    std::string cert_dir;  // write the supporting certificate (text) when not empty
    std::uint64_t max_cert = 200'000;
    cert::DbIdentity db;
};

void support_one(cert::Instance& inst, scan::Classifier& cls, scan::Expander& exp, const SupportCfg& cfg,
                 const NodeKey& root, Support& out) {
    const double t0 = now_s();
    const scan::ExpansionStats e0 = exp.stats();
    const Player X = cfg.x;
    struct Node {
        NodeKey key;
        int witness = -1;   // X to move: index of the chosen successor in `all`
        std::uint8_t kind;  // 0 expanded, 1 terminal leaf, 2 terminal no moves
    };
    std::vector<Node> all;
    std::vector<std::uint32_t> ndepth;  // BFS depth at which each node was added
    std::unordered_map<NodeKey, int> index;
    std::deque<std::pair<int, std::uint64_t>> todo;  // node, depth
    auto add = [&](const NodeKey& k, std::uint8_t kind) -> std::pair<int, bool> {
        auto it = index.find(k);
        if (it != index.end()) return {it->second, false};
        const int id = static_cast<int>(all.size());
        all.push_back(Node{k, -1, kind});
        ndepth.push_back(0);
        index.emplace(k, id);
        return {id, true};
    };
    auto ok = [&](const NodeKey& s, const scan::Cls& c) -> bool {
        switch (c.kind) {
            case scan::Kind::SenzaMosse: return cls.side(s) != X;
            case scan::Kind::Foglia: return scan::non_perde(X, cls.side(s), c.value);
            case scan::Kind::NonFoglia: {
                const scan::Solved v = exp.solve(s);
                return X == Player::W ? v.nl_w : v.nl_b;
            }
            default: throw scan::ScanFailure("classificazione mancante");
        }
    };
    auto terminal_kind = [&](const NodeKey& s, const scan::Cls& c) -> int {
        if (c.kind == scan::Kind::SenzaMosse) return 2;
        if (c.kind == scan::Kind::Foglia && pieces(s) <= cfg.soglia) return 1;
        return 0;
    };

    out.fen = fen_of(root);
    const Mat m = material(root);
    out.pieces = m.pieces();
    out.slice = slice_name(slice_key(m, 0) & 0xffff);
    out.side = side_char(m.side);
    const scan::Cls rc = cls.get(root);
    if (rc.kind != scan::Kind::Foglia || !scan::non_perde(X, cls.side(root), rc.value)) {
        out.status = "non_foglia";
        out.detail = "la radice non e' una foglia valida con etichetta non_perde";
        return;
    }
    out.value = scan::value_char(rc.value);
    add(root, 0);
    todo.push_back({0, 0});
    std::vector<NodeKey> succ, tmp;
    try {
        while (!todo.empty()) {
            const auto [id, depth] = todo.front();
            todo.pop_front();
            out.depth = std::max(out.depth, depth);
            const NodeKey u = all[static_cast<std::size_t>(id)].key;
            const scan::Cls cu = cls.get(u);
            const Player side = cls.side(u);
            const bool high = pieces(u) > cfg.soglia;
            if (cu.kind == scan::Kind::Foglia) {
                ++out.high_leaf;
                if (cfg.used && cfg.used->contains(u)) ++out.high_leaf_used;
                const scan::LeafCheck lc = scan::check_leaf(inst, cls, exp, u, cu.value, tmp);
                if (lc.mismatch) ++out.mismatches;
                if (lc.violation[X == Player::W ? 0 : 1]) {
                    out.status = "violazione";
                    out.detail = fen_of(u) + " valore " + scan::value_char(cu.value);
                    break;
                }
            } else if (cu.kind == scan::Kind::NonFoglia) {
                if (high) ++out.high_excl;
                else ++out.low_excl;
            } else {
                throw scan::ScanFailure("nodo senza mosse espanso: " + fen_of(u));
            }
            inst.successors(u, succ);
            const std::vector<NodeKey> list = succ;
            if (side == X) {
                // One successor with ok_X, by preference: a terminal (Y
                // without moves, then a valid leaf <= soglia), a node already
                // in the closure, then fewer pieces, valid leaves before
                // excluded positions, then the order of 1.3.
                int best = -1;
                std::tuple<int, int, int> best_rank{99, 99, 99};
                for (std::size_t i = 0; i < list.size(); ++i) {
                    const scan::Cls c = cls.get(list[i]);
                    if (!ok(list[i], c)) continue;
                    const int tk = terminal_kind(list[i], c);
                    std::tuple<int, int, int> r;
                    if (tk == 2) r = {0, 0, 0};
                    else if (tk == 1) r = {1, 0, 0};
                    else if (index.count(list[i])) r = {2, 0, 0};
                    else r = {3, pieces(list[i]), c.kind == scan::Kind::Foglia ? 0 : 1};
                    if (r < best_rank) {
                        best_rank = r;
                        best = static_cast<int>(i);
                    }
                }
                if (best < 0) {
                    // For a valid leaf check_leaf has already reported it; an
                    // excluded node in NL_X always has one: internal.
                    out.status = "violazione";
                    out.detail = fen_of(u) + " X al tratto senza successore ok";
                    break;
                }
                const NodeKey& s = list[static_cast<std::size_t>(best)];
                const scan::Cls c = cls.get(s);
                const int tk = terminal_kind(s, c);
                const auto [sid, fresh] = add(s, static_cast<std::uint8_t>(tk));
                all[static_cast<std::size_t>(id)].witness = sid;
                if (fresh && tk == 0) {
                    todo.push_back({sid, depth + 1});
                    ndepth[static_cast<std::size_t>(sid)] = static_cast<std::uint32_t>(depth + 1);
                }
            } else {
                for (const NodeKey& s : list) {
                    const scan::Cls c = cls.get(s);
                    if (!ok(s, c)) {
                        out.status = "violazione";
                        out.detail = fen_of(u) + " risposta di Y non ok: " + fen_of(s);
                        break;
                    }
                    const int tk = terminal_kind(s, c);
                    const auto [sid, fresh] = add(s, static_cast<std::uint8_t>(tk));
                    if (fresh && tk == 0) {
                    todo.push_back({sid, depth + 1});
                    ndepth[static_cast<std::size_t>(sid)] = static_cast<std::uint32_t>(depth + 1);
                }
                }
                if (out.status != "ok") break;
            }
            if (out.high_leaf + out.high_excl + out.low_excl >= cfg.max_nodes && !todo.empty()) {
                out.status = "censurato_nodi";
                break;
            }
            if (now_s() - t0 > cfg.max_seconds && !todo.empty()) {
                out.status = "censurato_tempo";
                break;
            }
        }
    } catch (const scan::ScanFailure& f) {
        out.status = "censurato_espansione";
        out.detail = f.what();
    } catch (const cert::Violation& v) {
        out.status = "errore";
        out.detail = v.code + " " + v.detail;
    }
    // Composition of the expanded nodes (expanded or still in the frontier):
    // above the threshold by piece count, with at least one king; nodes by
    // BFS depth (the growth profile); the frontier left when stopped.
    std::vector<std::uint64_t> by_depth;
    for (std::size_t i = 0; i < all.size(); ++i) {
        const Node& n = all[i];
        if (n.kind == 1) ++out.term_leaf;
        if (n.kind == 2) ++out.term_nomoves;
        if (n.kind != 0) continue;
        out.nodes.push_back(n.key);
        const int pz = pieces(n.key);
        if (pz > cfg.soglia) {
            if (pz == 9) ++out.high9;
            else if (pz == 10) ++out.high10;
            if (be32(n.key, 9) != 0) ++out.high_kings;
        }
        const std::size_t d = ndepth[i];
        if (by_depth.size() <= d) by_depth.resize(d + 1, 0);
        ++by_depth[d];
    }
    out.frontier = todo.size();
    for (std::size_t d = 0; d < by_depth.size(); ++d) out.profile += (d ? "," : "") + std::to_string(by_depth[d]);
    const scan::ExpansionStats& e1 = exp.stats();
    out.expansions = e1.expansions - e0.expansions;
    out.solved = e1.nodes - e0.nodes;
    out.max_graph = e1.max_nodes;
    out.seconds = now_s() - t0;

    // The supporting certificate, in the text format (5.3), for the checker.
    if (!cfg.cert_dir.empty() && out.status == "ok" && all.size() <= cfg.max_cert) {
        std::ostringstream c;
        c << "CERTIFICATO 1\nistanza dama\ntipo NON_PERDE\nobiettivo " << cert::player_char(X) << "\nradice " << out.fen
          << "\nregole " << to_hex(cert::rules_hash()) << "\ndatabase " << cert::db_text(cfg.db) << "\n";
        for (const Node& n : all) {
            const std::string f = fen_of(n.key);
            if (n.kind == 1) c << "foglia " << f << "\n";
            else if (n.kind == 2) c << "tutte " << f << "\n";
            else if (cls.side(n.key) == X) c << "scelta " << f << " " << fen_of(all[static_cast<std::size_t>(n.witness)].key) << "\n";
            else c << "tutte " << f << "\n";
        }
        c << "fine\n";
        std::string name = out.fen;
        for (char& ch : name) {
            if (ch == ':' || ch == ',') ch = '_';
        }
        std::ofstream(cfg.cert_dir + "/" + name + ".txt") << c.str();
    }
}

std::string quantiles(std::vector<std::uint64_t> v) {
    if (v.empty()) return "n 0";
    std::sort(v.begin(), v.end());
    auto q = [&](double p) { return v[static_cast<std::size_t>(p * static_cast<double>(v.size() - 1) + 0.5)]; };
    long double sum = 0;
    for (auto x : v) sum += x;
    std::ostringstream o;
    o << "n " << v.size() << " min " << v.front() << " p10 " << q(0.1) << " p25 " << q(0.25) << " mediana " << q(0.5)
      << " p75 " << q(0.75) << " p90 " << q(0.9) << " p99 " << q(0.99) << " max " << v.back() << " media "
      << std::fixed << std::setprecision(1) << static_cast<double>(sum / v.size()) << " somma "
      << static_cast<std::uint64_t>(sum);
    return o.str();
}

int cmd_sostegno(const std::vector<std::string>& a) {
    const Args args = parse_args(a, {{"--db", 2}, {"--obiettivo", 1}, {"--posizioni", 1}, {"--uscita", 1}, {"--soglia", 1},
                                     {"--thread", 1}, {"--max-nodi", 1}, {"--max-espansione", 1}, {"--memo", 1},
                                     {"--memo-classi", 1}, {"--secondi", 1}, {"--usate", 1}, {"--certificati", 1},
                                     {"--max-certificato", 1}, {"--lavoro", 1}, {"--ventaglio", 1}});
    for (const char* k : {"--db", "--obiettivo", "--posizioni", "--uscita"}) {
        if (!args.has(k)) die(std::string("manca ") + k);
    }
    const double t_start = now_s();
    const std::string outdir = args.get("--uscita");
    fs::create_directories(outdir);
    const std::string work = args.get("--lavoro", outdir);
    fs::create_directories(work);
    const DbArg dba{args.opt.at("--db")[0], args.opt.at("--db")[1]};
    std::unique_ptr<cert::RawReader> shared = open_db(dba);
    SupportCfg cfg;
    const std::string xs = args.get("--obiettivo");
    if (xs != "W" && xs != "B") die("--obiettivo W o B");
    cfg.x = xs == "W" ? Player::W : Player::B;
    cfg.soglia = static_cast<int>(args.num("--soglia", 8));
    cfg.max_nodes = args.num("--max-nodi", 2'000'000);
    cfg.max_seconds = static_cast<double>(args.num("--secondi", 1800));
    cfg.cert_dir = args.get("--certificati");
    cfg.max_cert = args.num("--max-certificato", 200'000);
    cfg.db = shared->identity();
    if (!cfg.cert_dir.empty()) fs::create_directories(cfg.cert_dir);
    std::unique_ptr<UsedSet> used;
    if (args.has("--usate")) {
        used = std::make_unique<UsedSet>(args.get("--usate"));
        cfg.used = used.get();
    }
    const std::size_t max_exp = args.num("--max-espansione", 20'000'000);
    const std::size_t memo = args.num("--memo", 10'000'000);
    const std::size_t memo_cls = args.num("--memo-classi", 5'000'000);
    const unsigned threads = static_cast<unsigned>(args.num("--thread", 1));
    const std::size_t fan = std::max<std::uint64_t>(2, args.num("--ventaglio", 400));

    std::vector<NodeKey> roots;
    {
        std::ifstream in(args.get("--posizioni"));
        if (!in) die("impossibile aprire " + args.get("--posizioni"));
        std::string line;
        while (std::getline(in, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            const std::string fen = line.substr(0, line.find('\t'));
            if (fen.empty() || fen[0] == '#') continue;
            Position p;
            if (!parse_fen(fen, p)) die("FEN non valido: " + fen);
            roots.push_back(cert::encode_key(p));
        }
    }
    std::vector<Support> res(roots.size());
    std::atomic<std::size_t> next{0}, done{0};
    std::mutex mu;
    std::vector<std::thread> pool;
    for (unsigned t = 0; t < threads; ++t) {
        pool.emplace_back([&] {
            auto inst = cert::make_dama_instance(scan::share_reader(*shared));
            scan::DirectClassifier cls(*inst, memo_cls);
            scan::HashMemo hm(memo);
            scan::Expander exp(*inst, cls, hm, max_exp);
            for (std::size_t i; (i = next++) < roots.size();) {
                support_one(*inst, cls, exp, cfg, roots[i], res[i]);
                std::sort(res[i].nodes.begin(), res[i].nodes.end());
                // The expanded nodes of this leaf as a sorted run (for the union).
                {
                    RunWriter w(work + "/sost_" + std::to_string(i) + ".run");
                    for (const NodeKey& k : res[i].nodes) {
                        Entry e;
                        std::memcpy(e.b.data(), k.data(), 13);
                        e.b[13] = static_cast<std::uint8_t>(pieces(k) > cfg.soglia ? kExp : 0);
                        e.set_count(1);
                        w.put(e);
                    }
                }
                res[i].nodes.clear();
                res[i].nodes.shrink_to_fit();
                const std::size_t d = ++done;
                std::lock_guard<std::mutex> lk(mu);
                std::cerr << "  " << d << "/" << roots.size() << " " << res[i].status << " " << res[i].fen << " nodi "
                          << res[i].high_leaf + res[i].high_excl << " " << std::fixed << std::setprecision(1)
                          << res[i].seconds << " s\n";
                if (res[i].status == "violazione") {
                    std::cerr << "VIOLAZIONE " << res[i].fen << " : " << res[i].detail << "\n";
                }
            }
        });
    }
    for (auto& th : pool) th.join();

    // Union of the expanded nodes over all sampled leaves (complete walks
    // only, and separately over all walks), against the sum.
    std::vector<std::string> runs_ok, runs_all;
    for (std::size_t i = 0; i < res.size(); ++i) {
        const std::string r = work + "/sost_" + std::to_string(i) + ".run";
        runs_all.push_back(r);
        if (res[i].status == "ok") runs_ok.push_back(r);
    }
    auto union_of = [&](const std::vector<std::string>& runs, std::uint64_t& high, std::uint64_t& low,
                        std::uint64_t& sum_high, std::uint64_t& shared_high) {
        high = low = sum_high = shared_high = 0;
        merge_all(runs, work, fan, [&](const Entry& e) {
            if (e.tag() & kExp) {
                ++high;
                sum_high += e.count();
                if (e.count() > 1) ++shared_high;
            } else {
                ++low;
            }
        });
    };
    std::uint64_t u_hi = 0, u_lo = 0, s_hi = 0, sh_hi = 0, ua_hi = 0, ua_lo = 0, sa_hi = 0, sha_hi = 0;
    union_of(runs_ok, u_hi, u_lo, s_hi, sh_hi);
    union_of(runs_all, ua_hi, ua_lo, sa_hi, sha_hi);
    for (const auto& r : runs_all) fs::remove(r);

    std::ofstream t(outdir + "/sostegno.tsv");
    t << "fen\tpezzi\tfetta_bm_bk_wm_wk\ttratto\tvalore\tesito\tnodi_alti\tfoglie_alte\tescluse_alte\tescluse_basse"
         "\tterminali_foglia\tterminali_senza_mosse\tfoglie_alte_usate\tdiscordanze\tprofondita\tgrafi\tnodi_risolti"
         "\tsecondi\tdettaglio\tinsieme_9\tinsieme_10\tinsieme_con_dame\tfrontiera\tprofilo\n";
    std::map<std::string, std::uint64_t> status_count;
    std::map<int, std::vector<std::uint64_t>> size_ok, size_leaf_ok, term_ok, secs_ok;
    std::vector<std::string> violations;
    std::uint64_t used_hits = 0, high_leaves = 0, mism = 0;
    for (const Support& s : res) {
        t << s.fen << "\t" << s.pieces << "\t" << s.slice << "\t" << s.side << "\t" << s.value << "\t" << s.status << "\t"
          << s.high_leaf + s.high_excl << "\t" << s.high_leaf << "\t" << s.high_excl << "\t" << s.low_excl << "\t"
          << s.term_leaf << "\t" << s.term_nomoves << "\t" << s.high_leaf_used << "\t" << s.mismatches << "\t" << s.depth
          << "\t" << s.expansions << "\t" << s.solved << "\t" << std::fixed << std::setprecision(2) << s.seconds << "\t"
          << (s.detail.empty() ? "-" : s.detail) << "\t" << s.high9 << "\t" << s.high10 << "\t" << s.high_kings << "\t"
          << s.frontier << "\t" << (s.profile.empty() ? "-" : s.profile) << "\n";
        ++status_count[s.status];
        if (s.status == "violazione") violations.push_back(s.fen + " : " + s.detail);
        if (s.status == "ok") {
            for (int key : {s.pieces, 0}) {
                size_ok[key].push_back(s.high_leaf + s.high_excl);
                size_leaf_ok[key].push_back(s.high_leaf);
                term_ok[key].push_back(s.term_leaf + s.term_nomoves);
                secs_ok[key].push_back(static_cast<std::uint64_t>(s.seconds * 1000));
            }
            used_hits += s.high_leaf_used;
            high_leaves += s.high_leaf;
            mism += s.mismatches;
        }
    }
    t.close();
    std::ofstream o(outdir + "/sostegno.txt");
    o << "SOSTEGNO 1\n";
    o << "database " << cert::db_text(cfg.db) << "\n";
    o << "eseguibile " << scan::executable_hash() << "\n";
    o << "obiettivo " << cert::player_char(cfg.x) << " soglia " << cfg.soglia << " max_nodi " << cfg.max_nodes
      << " max_secondi " << cfg.max_seconds << " max_espansione " << max_exp << " thread " << threads << "\n";
    o << "foglie " << res.size() << "\n";
    for (const auto& [k, v] : status_count) o << "esito " << k << " " << v << "\n";
    for (const auto& v : violations) o << "VIOLAZIONE " << v << "\n";
    for (const auto& [n, v] : size_ok) {
        const std::string g = n == 0 ? "tutte" : std::to_string(n);
        o << "nodi_alti " << g << " " << quantiles(v) << "\n";
        o << "foglie_alte " << g << " " << quantiles(size_leaf_ok[n]) << "\n";
        o << "terminali " << g << " " << quantiles(term_ok[n]) << "\n";
        o << "millisecondi " << g << " " << quantiles(secs_ok[n]) << "\n";
    }
    o << "unione_esiti_ok nodi_alti_distinti " << u_hi << " somma " << s_hi << " condivisi " << sh_hi
      << " escluse_basse_distinte " << u_lo << "\n";
    o << "unione_tutti nodi_alti_distinti " << ua_hi << " somma " << sa_hi << " condivisi " << sha_hi
      << " escluse_basse_distinte " << ua_lo << "\n";
    o << "foglie_alte_che_sono_foglie_usate " << used_hits << " su " << high_leaves
      << (used ? "" : " (insieme delle usate non dato)") << "\n";
    o << "discordanze_diagnostiche " << mism << "\n";
    o << "secondi " << std::fixed << std::setprecision(1) << now_s() - t_start << "\n";
    o.close();
    return violations.empty() ? 0 : 1;
}

}  // namespace

int main(int argc, char** argv) {
    std::vector<std::string> a(argv + 1, argv + argc);
    if (a.empty()) {
        std::cerr << "uso: foglie_db conta ... | sostegno ... (vedi l'intestazione di foglie_db.cpp)\n";
        return 2;
    }
    // Many runs may be open at once in the merge.
    struct rlimit rl {};
    if (::getrlimit(RLIMIT_NOFILE, &rl) == 0) {
        rl.rlim_cur = rl.rlim_max;
        ::setrlimit(RLIMIT_NOFILE, &rl);
    }
    const std::string cmd = a[0];
    a.erase(a.begin());
    try {
        if (cmd == "conta") return cmd_conta(a);
        if (cmd == "sostegno") return cmd_sostegno(a);
    } catch (const cert::UsageError& u) {
        std::cerr << "foglie_db: " << u.message << "\n";
        return 2;
    } catch (const cert::Violation& v) {
        std::cerr << "foglie_db: " << v.code << " " << v.node << " " << v.detail << "\n";
        return 2;
    } catch (const std::exception& e) {
        std::cerr << "foglie_db: " << e.what() << "\n";
        return 2;
    }
    std::cerr << "foglie_db: comando sconosciuto " << cmd << "\n";
    return 2;
}
