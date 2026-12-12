// dama_verify -- certificate checker (docs/CERTIFICATI.md, format version 1).
//
// The checker core (cert_check.cpp) is written against the abstract model of
// CERTIFICATI.md 1: an `Instance` gives side to move, ordered successors and
// the database oracle. Two instances exist: hand-written abstract graphs
// (cert_graph.cpp, format 5.2) and real Italian draughts positions
// (cert_dama.cpp, generator of verify/). Certificates are read from the text
// format 5.3 (cert_text.cpp) or the binary format 5.5 (cert_binary.cpp)
// behind the common `Certificate` interface.
//
// Every violation is reported by throwing `Violation`; the first one thrown
// is the one reported, so the order of the checks in the code is the order
// of CERTIFICATI.md 7.1.
#pragma once

#include "dama_verify/rules.hpp"
#include "dama_verify/sha256.hpp"

#include <cstdint>
#include <functional>
#include <iosfwd>
#include <list>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace dv::cert {

// ------------------------------------------------------------ common types
enum class Player : std::uint8_t { W = 0, B = 1 };  // CERTIFICATI.md 0: B is Black
Player other(Player p);
char player_char(Player p);

enum class Kind : std::uint8_t { NonPerde = 1, Perde = 2 };  // binary codes of 5.5.3
const char* kind_name(Kind k);

enum class Genre : std::uint8_t { Scelta = 1, Tutte = 2, Foglia = 3 };  // binary codes of 5.5.4

// Key of a node. Abstract instance: the id of 5.2. Dama instance: the 13-byte
// key of 5.5.2. Keys of one instance are compared as unsigned byte strings.
using NodeKey = std::string;
bool key_less(const NodeKey& a, const NodeKey& b);  // memcmp order (5.5.2)

enum class DbKind : std::uint8_t { Nessuno = 0, Kingsrow2 = 1, Finta = 2, Grafo = 3 };
struct DbIdentity {
    DbKind kind = DbKind::Nessuno;
    Digest hash{};  // all zero for Nessuno and Grafo
    friend bool operator==(const DbIdentity&, const DbIdentity&) = default;
};
// "nessuno", "grafo", "kingsrow2 <hex>", "finta <hex>" (as in the text format 5.3
// and in the PREMESSA lines of 3.4).
std::string db_text(const DbIdentity& db);

enum class Value : std::uint8_t { V, P, S };  // for the side to move (0)

// Answer of the oracle foglia(q) of 1.2.
struct LeafAnswer {
    bool leaf = false;          // false = NON_FOGLIA
    Value value = Value::P;
    bool certified = false;
    std::string reason;         // why NON_FOGLIA (detail of E_FOGLIA_FUORI_DOMINIO)
};

// The first violation found. `cert` is the identifier of 7.3 (nome, else the
// content hash); `node` is an id, a canonical FEN or "-".
struct Violation {
    std::string code;
    std::string node = "-";
    std::string detail;
    std::string cert;
};
[[noreturn]] void fail(const std::string& code, const std::string& node, const std::string& detail);

// Wrong usage, unreadable file, malformed fake table: exit code 2 (7.3).
struct UsageError {
    std::string message;
};
[[noreturn]] void usage_error(const std::string& message);

// ------------------------------------------------------- the model (1.1)
class Instance {
public:
    virtual ~Instance() = default;
    virtual bool is_dama() const = 0;
    // Text form of a node (5.3 <nodo>) to its key; false if the text does not
    // denote a node of the instance (E_NODO_NON_VALIDO).
    virtual bool parse_node(std::string_view text, NodeKey& key) const = 0;
    // nodo_valido for a key read from a binary file (5.5.2).
    virtual bool valid_key(const NodeKey& key) const = 0;
    // Text form of a valid key: id or canonical FEN. "-" for an invalid key.
    virtual std::string show(const NodeKey& key) const = 0;
    // tratto(q). Precondition: valid key.
    virtual Player side(const NodeKey& key) const = 0;
    // succ(q) in the order of 1.3 / 5.2. Precondition: valid key.
    virtual void successors(const NodeKey& key, std::vector<NodeKey>& out) = 0;
    // foglia(q) of 1.2. Precondition: valid key and succ(q) non-empty
    // (the checker never consults the oracle for a node without moves, 1.1).
    virtual LeafAnswer leaf(const NodeKey& key) = 0;
    // Identity of the loaded database: Grafo for the abstract instance,
    // Nessuno if no database is loaded.
    virtual DbIdentity loaded_db() const = 0;
};

// Abstract graph of 5.2 (cert_graph.cpp). A malformed file throws
// Violation E_GRAFO_MALFORMATO.
std::unique_ptr<Instance> load_graph(const std::string& path);
std::unique_ptr<Instance> parse_graph(std::string_view bytes);

// --------------------------------------------- dama instance (1.3, 3.2-3.5)
// Raw database reader of 3.2. It contains no move generation.
struct Material {
    int white_men = 0, white_kings = 0, black_men = 0, black_kings = 0;
};
// Stored value for the side to move (CERTIFICATI.md 0): V = vittoria (win),
// P = patta (DRAW, not "perde"), S = sconfitta (loss), Sconosciuto = unknown.
// P was once misread as "perde": a loss is S.
enum class RawValue : std::uint8_t { V, P, S, Sconosciuto };
class RawReader {
public:
    virtual ~RawReader() = default;
    virtual DbIdentity identity() const = 0;                         // identita()
    virtual bool covers(const Material& m, Player to_move) const = 0;  // copre(...)
    virtual RawValue value(const Position& p) const = 0;              // valore(posizione)
    virtual bool loss_certified(const Position& p) const = 0;         // sconfitta_certificata
};

// Fake table of 3.5 / 5.4. Throws UsageError if the file is malformed.
std::unique_ptr<RawReader> load_fake_table(const std::string& path);
std::unique_ptr<RawReader> parse_fake_table(std::string_view bytes);

// The 13-byte key of 5.5.2.
NodeKey encode_key(const Position& p);
// Decodes and validates a key (5.5.2). Returns false if not valid.
bool decode_key(const NodeKey& key, Position& out);

// The dama instance; `db` may be null (no database loaded).
std::unique_ptr<Instance> make_dama_instance(std::unique_ptr<RawReader> db);

// Rules hash embedded at build time (5.1): SHA-256 of docs/REGOLE.md, CR LF -> LF.
Digest rules_hash();

// ------------------------------------------------------ text helpers (5.2)
// One logical line of a text file: tokens after removing the comment.
struct TextLine {
    int number = 0;                    // 1-based line number in the file
    std::vector<std::string> tokens;   // never empty
    std::string error;                 // non-empty: forbidden byte or bare CR
};
// Splits as in 5.2: LF or CR LF line ends, '#' to end of line ignored, tokens
// separated by spaces or tabs, empty lines dropped. Tokens may contain only
// printable ASCII; other bytes (outside comments) mark the line with `error`.
std::vector<TextLine> split_text_lines(std::string_view bytes);
// <id> of 5.2: 1-32 characters in a-z 0-9 _, the first a letter.
bool is_id(std::string_view s);

// ----------------------------------------------------- certificate content
struct Header {
    std::string name;               // text `nome`, empty if absent (always empty in binary)
    bool dama = false;              // istanza
    Kind kind = Kind::NonPerde;
    Player goal = Player::W;        // obiettivo X
    std::string root_text;          // as written (text) or shown (binary)
    NodeKey root;                   // meaningful when root_valid
    bool root_valid = false;
    bool has_rules = false;
    Digest rules{};
    bool has_generator = false;
    Digest generator{};
    DbIdentity db;                  // declared database
};

struct Ref {
    bool by_name = false;           // text `nome:<etichetta>`
    std::string name;
    Digest hash{};                  // `sha256:<hex>` or binary field
    Kind kind = Kind::NonPerde;     // declared type, goal and root
    Player goal = Player::W;
    NodeKey root;
    std::string root_text;
    std::string target_text() const;  // "nome:x" or "sha256:<hex>"
};

struct Exit {
    NodeKey node;
    std::uint32_t ref = 0;          // 0-based index into the refs
};

struct Record {
    NodeKey node;
    Genre genre = Genre::Tutte;
    NodeKey witness;                // only for scelta
    std::uint32_t rank = 0;         // PERDE only (0 in NON_PERDE)
};

// Fixed-capacity cache of verified binary blocks (5.6 point 2). Shared by all
// binary certificates of one run. At least one block is always kept.
class BlockCache {
public:
    explicit BlockCache(std::uint64_t capacity_bytes) : capacity_(capacity_bytes) {}
    using Block = std::shared_ptr<const std::vector<std::uint8_t>>;
    struct Id {
        const void* owner;
        int section;
        std::uint64_t block;
        friend bool operator<(const Id& a, const Id& b) {
            if (a.owner != b.owner) return std::less<const void*>()(a.owner, b.owner);
            if (a.section != b.section) return a.section < b.section;
            return a.block < b.block;
        }
    };
    Block find(const Id& id);
    void insert(const Id& id, Block block);
    void forget(const void* owner);

private:
    std::uint64_t capacity_;
    std::uint64_t used_ = 0;
    std::list<std::pair<Id, Block>> lru_;  // front = most recent
    std::map<Id, std::list<std::pair<Id, Block>>::iterator> where_;
};

// A certificate, text or binary. read_header() is the header part of
// phase 0 (or of the reference check of phase 1); read_body() is the
// "complete read and integrity" step of phase 1. Membership queries are
// valid after read_body().
class Certificate {
public:
    virtual ~Certificate() = default;
    const std::string& path() const { return path_; }
    const Digest& content_hash() const { return hash_; }
    // Identifier of 7.3: the `nome` if any, else the content hash in hex.
    const std::string& id() const { return id_; }
    const Header& header() const { return header_; }
    const std::vector<Ref>& refs() const { return refs_; }
    virtual bool is_binary() const = 0;

    virtual void read_header(const Instance& inst) = 0;
    virtual void read_body(const Instance& inst) = 0;

    virtual std::uint64_t exit_count() const = 0;
    virtual Exit exit_at(std::uint64_t i) = 0;      // file order (text) / key order (binary)
    virtual std::uint64_t record_count() const = 0;
    virtual Record record_at(std::uint64_t i) = 0;  // file order (text) / key order (binary)
    virtual std::optional<Record> find_record(const NodeKey& key) = 0;      // s in N(C)?
    virtual std::optional<std::uint32_t> find_exit(const NodeKey& key) = 0;  // s in E(C)?

protected:
    Certificate(std::string path, Digest hash) : path_(std::move(path)), hash_(hash), id_(to_hex(hash)) {}
    std::string path_;
    Digest hash_;
    std::string id_;
    Header header_;
    std::vector<Ref> refs_;
};

// Content hash of a file (5.1): binary = the final field of the file,
// text = SHA-256 after CR LF -> LF.
bool is_binary_bytes(std::string_view first_bytes);  // starts with "DAMACERT"

std::unique_ptr<Certificate> make_text_certificate(std::string path, std::string bytes);
// Opens a binary certificate; reads only the size and the final field.
std::unique_ptr<Certificate> open_binary_certificate(const std::string& path, BlockCache& cache);

// ------------------------------------------------------------- writers
// Plain content of a certificate, used by the converters (untrusted tools:
// the checker accepts both formats and checks what it reads, 5.3).
struct Content {
    Header header;                  // root_valid and root must be set
    std::vector<Ref> refs;
    std::vector<Exit> exits;
    std::vector<Record> records;
};
// Reads a whole certificate into memory (read_header + read_body).
Content read_content(Certificate& c, const Instance& inst);
// Canonical binary file (5.5.5): refs sorted by hash (exit indices remapped),
// exits and records sorted by key. Dama instance only, refs by hash only.
// Throws UsageError if the content cannot be written.
std::string write_binary(const Content& content);
// Text file (5.3). Refs are written with the indices 1..R in the given order.
std::string write_text(const Content& content, const Instance& inst);

// -------------------------------------------------------------- checker
struct Request {
    Kind kind = Kind::NonPerde;
    Player goal = Player::W;
    std::string root_text;  // as given on the command line (must denote a node)
    NodeKey root;
};

struct Outcome {
    bool valid = false;
    Violation violation;                 // when !valid
    std::vector<std::string> premises;   // "PREMESSA ..." lines, sorted, unique
    std::vector<std::string> warnings;   // "AVVISO ..." lines
    std::vector<std::string> infos;      // "INFO ..." lines
};

// Full check (mode "completa" of 4.6) of the closure of `principal`.
// `package` lists the other files of the package (the principal may appear
// in it too). Throws Violation (only for E_INTERNO conditions not caught) or
// UsageError (unreadable file).
Outcome check(Instance& inst, const Request& req, const std::string& principal,
              const std::vector<std::string>& package, std::uint64_t cache_bytes);

// ------------------------------------------------------------ command line
// `dama_verify cert ...`, `converti`, `impronta`, `impronta-regole`.
// args excludes the program name and the subcommand. Returns the exit code.
int cert_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err);
int convert_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err);
int hash_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err);
int rules_hash_command(const std::vector<std::string>& args, std::ostream& out, std::ostream& err);

// Content hash of a file as used to resolve `sha256:` references.
Digest file_content_hash(const std::string& path);
std::string read_file(const std::string& path);  // throws UsageError

// ------------------------------------------------------------ self test
int run_cert_selftest(std::ostream& log);

}  // namespace dv::cert
