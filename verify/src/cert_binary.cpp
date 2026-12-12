// Binary certificate, version 1 (CERTIFICATI.md 5.5, 5.6).
//
//   header (256 bytes) | references (R x 64) | exits (U x 20) | nodes (M x 32) | trailer (40)
//
// Each section is cut into blocks of Bk = 65536 records, each block followed
// by the SHA-256 of its bytes. Integers are unsigned big-endian.
//
// The certificate is never loaded in memory (5.6): read_body() is one
// sequential integrity pass that also builds the index of the first key of
// every block; afterwards every membership query is a binary search in that
// index followed by a binary search inside one block, and blocks go through
// the shared BlockCache, being re-verified against their hash when loaded.
// Only the references (64 bytes each) are kept in memory.
//
// Order of the checks (7.1 phase 0 and 1, "in the order of the file"):
//   header: magic (E_FORMATO), version (E_VERSIONE), every other field
//   (E_FORMATO), header hash (E_CHECKSUM) (7.1 phase 0, 9.4 N2);
//   root key; then each block of each section: block hash first, then its
//   records one by one (E_ORDINE / E_DUPLICATO, E_RECORD_MALFORMATO,
//   E_NODO_NON_VALIDO); then the trailer (magic, file hash).
// The hash of a block is checked before its records are interpreted, so that
// a corrupted byte is reported as E_CHECKSUM (8.4) and never as a field error.
#include "dama_verify/cert.hpp"

#include <algorithm>
#include <cstring>
#include <fstream>

namespace dv::cert {

namespace {

constexpr std::uint64_t kBk = 65536;        // records per block (5.5.1)
constexpr std::uint64_t kHeaderSize = 256;  // 5.5.3
constexpr std::uint64_t kTrailerSize = 40;  // 5.5.6
constexpr std::uint64_t kRefLen = 64, kExitLen = 20, kNodeLen = 32;  // 5.5.4
constexpr std::size_t kKeyLen = 13;  // 5.5.2

enum SectionId { kRefs = 0, kExits = 1, kNodes = 2 };
const char* section_name(int s) { return s == kRefs ? "riferimenti" : (s == kExits ? "uscite" : "nodi"); }

std::uint64_t get_be(const std::uint8_t* p, int bytes) {
    std::uint64_t v = 0;
    for (int i = 0; i < bytes; ++i) v = (v << 8) | p[i];
    return v;
}

void put_be(std::string& s, std::size_t at, std::uint64_t v, int bytes) {
    for (int i = bytes - 1; i >= 0; --i) {
        s[at + static_cast<std::size_t>(i)] = static_cast<char>(v & 0xFF);
        v >>= 8;
    }
}

bool all_zero(const std::uint8_t* p, std::size_t n) {
    for (std::size_t i = 0; i < n; ++i) {
        if (p[i] != 0) return false;
    }
    return true;
}

std::string hex_bytes(const std::uint8_t* p, std::size_t n) {
    static constexpr char kDigits[] = "0123456789abcdef";
    std::string s;
    for (std::size_t i = 0; i < n; ++i) {
        s += kDigits[p[i] >> 4];
        s += kDigits[p[i] & 15];
    }
    return s;
}

// Bytes taken by a section of n records of length len (5.5.1); `ok` false on overflow.
std::uint64_t section_bytes(std::uint64_t n, std::uint64_t len) {
    return n * len + ((n + kBk - 1) / kBk) * 32;
}

struct Section {
    std::uint64_t offset = 0, count = 0, len = 0;
    std::uint64_t blocks() const { return (count + kBk - 1) / kBk; }
    std::uint64_t block_offset(std::uint64_t b) const { return offset + b * (kBk * len + 32); }
    std::uint64_t block_records(std::uint64_t b) const { return std::min(kBk, count - b * kBk); }
};

class BinaryCertificate final : public Certificate {
public:
    BinaryCertificate(const std::string& path, Digest id_hash, std::uint64_t size, BlockCache& cache)
        : Certificate(path, id_hash), in_(path, std::ios::binary), size_(size), cache_(cache) {}
    ~BinaryCertificate() override { cache_.forget(this); }

    bool is_binary() const override { return true; }

    // Phase 0 order (CERTIFICATI 7.1, 9.4 N2): magic (E_FORMATO), version
    // (E_VERSIONE, whatever the rest of the file looks like), the other header
    // fields (E_FORMATO), the header hash (E_CHECKSUM).
    void read_header(const Instance& inst) override {
        if (size_ < 8) fail("E_FORMATO", "-", "file troncato");
        const std::vector<std::uint8_t> head = read_at(0, std::min<std::uint64_t>(size_, kHeaderSize));
        if (std::memcmp(head.data(), "DAMACERT", 8) != 0) fail("E_FORMATO", "-", "magia errata");
        if (size_ < 10) fail("E_FORMATO", "-", "file troncato prima della versione");
        const std::uint64_t version = get_be(head.data() + 8, 2);
        if (version != 1) fail("E_VERSIONE", "-", "versione " + std::to_string(version));  // 5.8
        if (size_ < kHeaderSize) fail("E_FORMATO", "-", "file troncato nell'intestazione");
        header_bytes_ = head;
        const std::uint8_t* h = header_bytes_.data();

        // Fields (5.5.3). Any inconsistency is E_FORMATO.
        if (h[10] != 1) fail("E_FORMATO", "-", "istanza sconosciuta: " + std::to_string(h[10]));
        if (h[11] != 1 && h[11] != 2) fail("E_FORMATO", "-", "tipo sconosciuto");
        if (h[12] > 1) fail("E_FORMATO", "-", "obiettivo sconosciuto");
        if (h[13] != 0) fail("E_FORMATO", "-", "canonizzazione diversa da 0 (5.7)");
        if (h[14] > 2) fail("E_FORMATO", "-", "tipo di database sconosciuto");
        if (h[15] != 0) fail("E_FORMATO", "-", "byte riservato 15 non nullo");
        if (!all_zero(h + 29, 3)) fail("E_FORMATO", "-", "riservati della radice non nulli");
        if (h[14] == 0 && !all_zero(h + 96, 32)) fail("E_FORMATO", "-", "impronta del database senza database");
        if (get_be(h + 152, 4) != kBk) fail("E_FORMATO", "-", "Bk diverso da 65536");
        if (!all_zero(h + 156, 4) || !all_zero(h + 192, 32)) fail("E_FORMATO", "-", "riservati non nulli");
        const std::uint64_t r = get_be(h + 128, 8), u = get_be(h + 136, 8), m = get_be(h + 144, 8);
        // Counts larger than the file cannot be right; this also prevents overflow below.
        if (r > size_ || u > size_ || m > size_) fail("E_FORMATO", "-", "numero di record oltre la lunghezza del file");
        refs_sec_ = Section{kHeaderSize, r, kRefLen};
        exits_sec_ = Section{kHeaderSize + section_bytes(r, kRefLen), u, kExitLen};
        nodes_sec_ = Section{exits_sec_.offset + section_bytes(u, kExitLen), m, kNodeLen};
        const std::uint64_t total = nodes_sec_.offset + section_bytes(m, kNodeLen) + kTrailerSize;
        if (get_be(h + 160, 8) != refs_sec_.offset || get_be(h + 168, 8) != exits_sec_.offset ||
            get_be(h + 176, 8) != nodes_sec_.offset || get_be(h + 184, 8) != total) {
            fail("E_FORMATO", "-", "offset o lunghezza incoerenti con R, U, M");
        }
        if (total != size_) fail("E_FORMATO", "-", "lunghezza del file diversa da quella dichiarata (file troncato?)");

        // The header hash.
        if (sha256(h, 224) != to_digest(h + 224)) fail("E_CHECKSUM", "-", "impronta dell'intestazione");

        Header& hd = header_;
        hd.dama = true;
        hd.kind = h[11] == 1 ? Kind::NonPerde : Kind::Perde;
        hd.goal = h[12] == 0 ? Player::W : Player::B;
        hd.root = NodeKey(reinterpret_cast<const char*>(h + 16), kKeyLen);
        hd.root_valid = inst.valid_key(hd.root);
        hd.root_text = inst.show(hd.root);
        hd.has_rules = true;
        hd.rules = to_digest(h + 32);
        hd.generator = to_digest(h + 64);
        hd.has_generator = !all_zero(h + 64, 32);
        hd.db.kind = h[14] == 0 ? DbKind::Nessuno : (h[14] == 1 ? DbKind::Kingsrow2 : DbKind::Finta);
        hd.db.hash = to_digest(h + 96);
    }

    void read_body(const Instance& inst) override {
        if (!header_.root_valid) fail("E_NODO_NON_VALIDO", "-", "radice, chiave " + hex_of(header_.root));
        Sha256 file_hash;
        file_hash.update(header_bytes_.data(), header_bytes_.size());
        const bool perde = header_.kind == Kind::Perde;

        // References.
        std::vector<std::uint8_t> previous;
        for (std::uint64_t b = 0; b < refs_sec_.blocks(); ++b) {
            const std::vector<std::uint8_t> block = read_block_checked(kRefs, b, &file_hash);
            for (std::uint64_t i = 0; i < refs_sec_.block_records(b); ++i) {
                const std::uint8_t* p = block.data() + i * kRefLen;
                check_order(previous, p, 32, "-");
                if ((p[32] != 1 && p[32] != 2) || p[33] > 1 || !all_zero(p + 34, 2) || !all_zero(p + 49, 15)) {
                    fail("E_RECORD_MALFORMATO", "-", "riferimento " + std::to_string(refs_.size()));
                }
                Ref r;
                r.hash = to_digest(p);
                r.kind = p[32] == 1 ? Kind::NonPerde : Kind::Perde;
                r.goal = p[33] == 0 ? Player::W : Player::B;
                r.root = NodeKey(reinterpret_cast<const char*>(p + 36), kKeyLen);
                if (!inst.valid_key(r.root)) fail("E_NODO_NON_VALIDO", "-", "radice del riferimento, chiave " + hex_of(r.root));
                r.root_text = inst.show(r.root);
                refs_.push_back(std::move(r));
            }
        }

        // Exits.
        previous.clear();
        for (std::uint64_t b = 0; b < exits_sec_.blocks(); ++b) {
            const std::vector<std::uint8_t> block = read_block_checked(kExits, b, &file_hash);
            exit_first_.emplace_back(reinterpret_cast<const char*>(block.data()), kKeyLen);
            for (std::uint64_t i = 0; i < exits_sec_.block_records(b); ++i) {
                const std::uint8_t* p = block.data() + i * kExitLen;
                const NodeKey key(reinterpret_cast<const char*>(p), kKeyLen);
                check_order(previous, p, kKeyLen, inst.show(key));
                if (!all_zero(p + 13, 3) || get_be(p + 16, 4) >= refs_sec_.count) {
                    fail("E_RECORD_MALFORMATO", inst.show(key), "uscita: riservati o indice di riferimento");
                }
                if (!inst.valid_key(key)) fail("E_NODO_NON_VALIDO", "-", "uscita, chiave " + hex_of(key));
            }
        }

        // Nodes.
        previous.clear();
        for (std::uint64_t b = 0; b < nodes_sec_.blocks(); ++b) {
            const std::vector<std::uint8_t> block = read_block_checked(kNodes, b, &file_hash);
            node_first_.emplace_back(reinterpret_cast<const char*>(block.data()), kKeyLen);
            for (std::uint64_t i = 0; i < nodes_sec_.block_records(b); ++i) {
                const std::uint8_t* p = block.data() + i * kNodeLen;
                const NodeKey key(reinterpret_cast<const char*>(p), kKeyLen);
                const std::string shown = inst.show(key);
                check_order(previous, p, kKeyLen, shown);
                if (find_exit(key)) fail("E_DUPLICATO", shown, "record e uscita con la stessa chiave");
                const std::uint8_t genre = p[13];
                const bool witness_zero = all_zero(p + 14, 13);
                const bool rank_zero = all_zero(p + 28, 4);
                if (genre < 1 || genre > 3) fail("E_RECORD_MALFORMATO", shown, "genere sconosciuto");
                if (p[27] != 0) fail("E_RECORD_MALFORMATO", shown, "riservato non nullo");
                if (genre != 1 && !witness_zero) fail("E_RECORD_MALFORMATO", shown, "testimone fuori da scelta");
                if (!perde && !rank_zero) fail("E_RECORD_MALFORMATO", shown, "rango non nullo in NON_PERDE");
                if (!inst.valid_key(key)) fail("E_NODO_NON_VALIDO", "-", "nodo, chiave " + hex_of(key));
                const NodeKey witness(reinterpret_cast<const char*>(p + 14), kKeyLen);
                if (genre == 1 && !inst.valid_key(witness)) fail("E_NODO_NON_VALIDO", "-", "testimone, chiave " + hex_of(witness));
            }
        }

        // Trailer (5.5.6).
        const std::uint64_t at = nodes_sec_.offset + section_bytes(nodes_sec_.count, kNodeLen);
        const std::vector<std::uint8_t> trailer = read_at(at, kTrailerSize);
        if (std::memcmp(trailer.data(), "FINECERT", 8) != 0) fail("E_FORMATO", "-", "magia della coda errata");
        file_hash.update(trailer.data(), 8);
        if (file_hash.finish() != to_digest(trailer.data() + 8)) fail("E_CHECKSUM", "-", "impronta del file");
        if (to_digest(trailer.data() + 8) != hash_) fail("E_INTERNO", "-", "il file e' cambiato durante la lettura");
    }

    std::uint64_t exit_count() const override { return exits_sec_.count; }
    Exit exit_at(std::uint64_t i) override {
        const BlockCache::Block b = block(kExits, i / kBk);
        return decode_exit(b->data() + (i % kBk) * kExitLen);
    }
    std::uint64_t record_count() const override { return nodes_sec_.count; }
    Record record_at(std::uint64_t i) override {
        const BlockCache::Block b = block(kNodes, i / kBk);
        return decode_record(b->data() + (i % kBk) * kNodeLen);
    }

    std::optional<Record> find_record(const NodeKey& key) override {
        const std::uint8_t* p = lookup(kNodes, node_first_, nodes_sec_, key, kNodeLen, found_block_);
        if (p == nullptr) return std::nullopt;
        return decode_record(p);
    }
    std::optional<std::uint32_t> find_exit(const NodeKey& key) override {
        const std::uint8_t* p = lookup(kExits, exit_first_, exits_sec_, key, kExitLen, found_block_);
        if (p == nullptr) return std::nullopt;
        return static_cast<std::uint32_t>(get_be(p + 16, 4));
    }

private:
    static Digest to_digest(const std::uint8_t* p) {
        Digest d{};
        std::memcpy(d.data(), p, 32);
        return d;
    }
    static std::string hex_of(const NodeKey& k) {
        return hex_bytes(reinterpret_cast<const std::uint8_t*>(k.data()), k.size());
    }

    // Reads n bytes at offset; a short read means the file is shorter than
    // its header says (it was checked) or changed: E_FORMATO.
    std::vector<std::uint8_t> read_at(std::uint64_t offset, std::uint64_t n) {
        std::vector<std::uint8_t> buf(n);
        in_.clear();
        in_.seekg(static_cast<std::streamoff>(offset));
        in_.read(reinterpret_cast<char*>(buf.data()), static_cast<std::streamsize>(n));
        if (!in_ || static_cast<std::uint64_t>(in_.gcount()) != n) fail("E_FORMATO", "-", "file troncato");
        return buf;
    }

    const Section& section(int s) const { return s == kRefs ? refs_sec_ : (s == kExits ? exits_sec_ : nodes_sec_); }

    // Reads block b of section s and checks it against its hash (E_CHECKSUM).
    // If file_hash is given, the bytes (records and block hash) are added to it.
    std::vector<std::uint8_t> read_block_checked(int s, std::uint64_t b, Sha256* file_hash) {
        const Section& sec = section(s);
        const std::uint64_t n = sec.block_records(b) * sec.len;
        std::vector<std::uint8_t> bytes = read_at(sec.block_offset(b), n + 32);
        if (file_hash != nullptr) file_hash->update(bytes.data(), bytes.size());
        if (sha256(bytes.data(), n) != to_digest(bytes.data() + n)) {
            fail("E_CHECKSUM", "-", "blocco " + std::to_string(b) + " della sezione " + section_name(s));
        }
        bytes.resize(n);
        return bytes;
    }

    BlockCache::Block block(int s, std::uint64_t b) {
        const BlockCache::Id id{this, s, b};
        BlockCache::Block blk = cache_.find(id);
        if (blk) return blk;
        blk = std::make_shared<const std::vector<std::uint8_t>>(read_block_checked(s, b, nullptr));
        cache_.insert(id, blk);
        return blk;
    }

    // Strict increase of the keys (or hashes) across the whole section.
    static void check_order(std::vector<std::uint8_t>& previous, const std::uint8_t* p, std::size_t n,
                            const std::string& shown) {
        if (!previous.empty()) {
            const int c = std::memcmp(p, previous.data(), n);
            if (c == 0) fail("E_DUPLICATO", shown, "chiave ripetuta");
            if (c < 0) fail("E_ORDINE", shown, "chiave minore della precedente");
        }
        previous.assign(p, p + n);
    }

    // Binary search in the index of first keys, then inside the block.
    const std::uint8_t* lookup(int s, const std::vector<NodeKey>& first, const Section& sec, const NodeKey& key,
                               std::uint64_t len, BlockCache::Block& holder) {
        if (key.size() != kKeyLen || first.empty()) return nullptr;
        auto it = std::upper_bound(first.begin(), first.end(), key, key_less);
        if (it == first.begin()) return nullptr;
        const std::uint64_t b = static_cast<std::uint64_t>(it - first.begin()) - 1;
        holder = block(s, b);
        std::uint64_t lo = 0, hi = sec.block_records(b);
        while (lo < hi) {
            const std::uint64_t mid = lo + (hi - lo) / 2;
            const std::uint8_t* p = holder->data() + mid * len;
            const int c = std::memcmp(p, key.data(), kKeyLen);
            if (c == 0) return p;
            if (c < 0) lo = mid + 1;
            else hi = mid;
        }
        return nullptr;
    }

    static Exit decode_exit(const std::uint8_t* p) {
        Exit e;
        e.node = NodeKey(reinterpret_cast<const char*>(p), kKeyLen);
        e.ref = static_cast<std::uint32_t>(get_be(p + 16, 4));
        return e;
    }

    static Record decode_record(const std::uint8_t* p) {
        Record r;
        r.node = NodeKey(reinterpret_cast<const char*>(p), kKeyLen);
        r.genre = static_cast<Genre>(p[13]);
        if (r.genre == Genre::Scelta) r.witness = NodeKey(reinterpret_cast<const char*>(p + 14), kKeyLen);
        r.rank = static_cast<std::uint32_t>(get_be(p + 28, 4));
        return r;
    }

    std::ifstream in_;
    std::uint64_t size_;
    BlockCache& cache_;
    std::vector<std::uint8_t> header_bytes_;
    Section refs_sec_, exits_sec_, nodes_sec_;
    std::vector<NodeKey> exit_first_, node_first_;  // index of the first key of each block
    BlockCache::Block found_block_;
};

}  // namespace

std::unique_ptr<Certificate> open_binary_certificate(const std::string& path, BlockCache& cache) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) usage_error("impossibile aprire " + path);
    const auto end = in.tellg();
    if (end < 0) usage_error("errore di lettura di " + path);
    const auto size = static_cast<std::uint64_t>(end);
    Digest id{};
    if (size >= 32 + 8) {
        // The content hash of a binary file is its final field (5.1).
        in.seekg(static_cast<std::streamoff>(size - 32));
        in.read(reinterpret_cast<char*>(id.data()), 32);
        if (!in) usage_error("errore di lettura di " + path);
    } else {
        id = sha256(read_file(path));  // too short to have a trailer: identify it by its bytes
    }
    return std::make_unique<BinaryCertificate>(path, id, size, cache);
}

// ------------------------------------------------------------ writer
std::string write_binary(const Content& c) {
    const Header& h = c.header;
    if (!h.dama) usage_error("il formato binario esiste solo per l'istanza dama (5.5)");
    if (!h.root_valid || h.root.size() != kKeyLen) usage_error("radice non valida");

    // References sorted by hash; exits keep pointing to the same reference.
    std::vector<std::size_t> order(c.refs.size());
    for (std::size_t i = 0; i < order.size(); ++i) order[i] = i;
    std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) { return c.refs[a].hash < c.refs[b].hash; });
    std::vector<std::uint32_t> new_index(c.refs.size());
    for (std::size_t i = 0; i < order.size(); ++i) {
        const Ref& r = c.refs[order[i]];
        if (r.by_name) usage_error("riferimento nome:" + r.name + ": nel binario sono ammessi solo riferimenti sha256");
        if (i > 0 && r.hash == c.refs[order[i - 1]].hash) usage_error("riferimento ripetuto");
        new_index[order[i]] = static_cast<std::uint32_t>(i);
    }
    std::vector<Exit> exits = c.exits;
    for (Exit& e : exits) e.ref = new_index.at(e.ref);
    std::sort(exits.begin(), exits.end(), [](const Exit& a, const Exit& b) { return key_less(a.node, b.node); });
    std::vector<Record> records = c.records;
    std::sort(records.begin(), records.end(), [](const Record& a, const Record& b) { return key_less(a.node, b.node); });
    for (std::size_t i = 1; i < exits.size(); ++i) {
        if (exits[i].node == exits[i - 1].node) usage_error("uscita ripetuta");
    }
    for (std::size_t i = 1; i < records.size(); ++i) {
        if (records[i].node == records[i - 1].node) usage_error("record ripetuto");
    }

    // Records as fixed-size byte strings.
    std::vector<std::string> ref_recs, exit_recs, node_recs;
    for (std::size_t i : order) {
        const Ref& r = c.refs[i];
        std::string s(kRefLen, '\0');
        std::memcpy(s.data(), r.hash.data(), 32);
        s[32] = static_cast<char>(r.kind);
        s[33] = static_cast<char>(r.goal);
        if (r.root.size() != kKeyLen) usage_error("radice del riferimento non valida");
        std::memcpy(s.data() + 36, r.root.data(), kKeyLen);
        ref_recs.push_back(std::move(s));
    }
    for (const Exit& e : exits) {
        std::string s(kExitLen, '\0');
        std::memcpy(s.data(), e.node.data(), kKeyLen);
        put_be(s, 16, e.ref, 4);
        exit_recs.push_back(std::move(s));
    }
    for (const Record& r : records) {
        std::string s(kNodeLen, '\0');
        std::memcpy(s.data(), r.node.data(), kKeyLen);
        s[13] = static_cast<char>(r.genre);
        if (r.genre == Genre::Scelta) std::memcpy(s.data() + 14, r.witness.data(), kKeyLen);
        put_be(s, 28, h.kind == Kind::Perde ? r.rank : 0, 4);
        node_recs.push_back(std::move(s));
    }
    auto section = [](const std::vector<std::string>& recs) {
        std::string out;
        for (std::size_t start = 0; start < recs.size(); start += kBk) {
            std::string block;
            for (std::size_t i = start; i < std::min<std::size_t>(recs.size(), start + kBk); ++i) block += recs[i];
            const Digest d = sha256(block);
            out += block;
            out.append(reinterpret_cast<const char*>(d.data()), 32);
        }
        return out;
    };
    const std::string refs_bytes = section(ref_recs), exits_bytes = section(exit_recs), nodes_bytes = section(node_recs);

    std::string head(kHeaderSize, '\0');
    std::memcpy(head.data(), "DAMACERT", 8);
    put_be(head, 8, 1, 2);
    head[10] = 1;
    head[11] = static_cast<char>(h.kind);
    head[12] = static_cast<char>(h.goal);
    head[13] = 0;
    head[14] = static_cast<char>(h.db.kind == DbKind::Nessuno ? 0 : (h.db.kind == DbKind::Kingsrow2 ? 1 : 2));
    if (h.db.kind == DbKind::Grafo) usage_error("database grafo non ammesso nel binario");
    std::memcpy(head.data() + 16, h.root.data(), kKeyLen);
    std::memcpy(head.data() + 32, h.rules.data(), 32);
    if (h.has_generator) std::memcpy(head.data() + 64, h.generator.data(), 32);
    if (h.db.kind != DbKind::Nessuno) std::memcpy(head.data() + 96, h.db.hash.data(), 32);
    put_be(head, 128, ref_recs.size(), 8);
    put_be(head, 136, exit_recs.size(), 8);
    put_be(head, 144, node_recs.size(), 8);
    put_be(head, 152, kBk, 4);
    const std::uint64_t off_refs = kHeaderSize;
    const std::uint64_t off_exits = off_refs + refs_bytes.size();
    const std::uint64_t off_nodes = off_exits + exits_bytes.size();
    const std::uint64_t total = off_nodes + nodes_bytes.size() + kTrailerSize;
    put_be(head, 160, off_refs, 8);
    put_be(head, 168, off_exits, 8);
    put_be(head, 176, off_nodes, 8);
    put_be(head, 184, total, 8);
    const Digest hh = sha256(head.data(), 224);
    std::memcpy(head.data() + 224, hh.data(), 32);

    std::string file = head + refs_bytes + exits_bytes + nodes_bytes + "FINECERT";
    const Digest fh = sha256(file);
    file.append(reinterpret_cast<const char*>(fh.data()), 32);
    return file;
}

}  // namespace dv::cert
