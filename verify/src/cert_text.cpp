// Text certificate (CERTIFICATI.md 5.3):
//
//   CERTIFICATO 1
//   nome <etichetta>                                  (optional)
//   istanza <astratta|dama>
//   tipo <NON_PERDE|PERDE>
//   obiettivo <W|B>
//   radice <nodo>
//   regole <esadecimale>                              (dama only, mandatory)
//   generatore <esadecimale>                          (dama only, optional)
//   database <nessuno | grafo | kingsrow2 <hex> | finta <hex>>
//   rif <i> <sha256:<hex> | nome:<etichetta>> <tipo> <obiettivo> <radice>
//   uscita <nodo> <i>
//   scelta <nodo> <testimone> [rango <k>]
//   tutte <nodo> [rango <k>]
//   foglia <nodo> [rango <k>]
//   fine
//
// read_header() reads the header lines (phase 0: first line, E_VERSIONE, then
// E_FORMATO on the other header lines); read_body() reads everything else in
// file order (phase 1). Within one line the checks follow the list of 7.1:
// E_FORMATO (syntax), E_DUPLICATO, E_RECORD_MALFORMATO, E_NODO_NON_VALIDO
// (node, then witness). Decisions of CERTIFICATI.md 9.4:
//   * <etichetta> follows the <id> grammar of 5.2;
//   * an unknown keyword, or a wrong `rif` line, is E_FORMATO;
//   * a record keyword (`uscita`, `scelta`, `tutte`, `foglia`) with the wrong
//     number or shape of fields, a bad `rango`, a bad `uscita` index is
//     E_RECORD_MALFORMATO, reported on the node as written (`-` if absent);
//   * duplicates are found on the node text, which for valid nodes is the key.
#include "dama_verify/cert.hpp"

#include <set>

namespace dv::cert {

namespace {

[[noreturn]] void bad_format(const TextLine& l, const std::string& why) {
    fail("E_FORMATO", "-", "riga " + std::to_string(l.number) + ": " + why);
}

bool parse_kind(const std::string& s, Kind& k) {
    if (s == "NON_PERDE") k = Kind::NonPerde;
    else if (s == "PERDE") k = Kind::Perde;
    else return false;
    return true;
}

bool parse_player(const std::string& s, Player& p) {
    if (s == "W") p = Player::W;
    else if (s == "B") p = Player::B;
    else return false;
    return true;
}

// `rango <k>` (5.3): decimal, unsigned, no leading zeros except "0", <= 2^32-1.
bool parse_u32(const std::string& s, std::uint32_t& out) {
    if (s.empty() || s.size() > 10) return false;
    if (s.size() > 1 && s[0] == '0') return false;
    std::uint64_t v = 0;
    for (char ch : s) {
        if (ch < '0' || ch > '9') return false;
        v = v * 10 + static_cast<std::uint64_t>(ch - '0');
    }
    if (v > 0xFFFFFFFFull) return false;
    out = static_cast<std::uint32_t>(v);
    return true;
}

class TextCertificate final : public Certificate {
public:
    TextCertificate(std::string path, std::string bytes)
        : Certificate(std::move(path), sha256(normalize_crlf(bytes))), lines_(split_text_lines(bytes)) {}

    bool is_binary() const override { return false; }

    void read_header(const Instance& inst) override {
        Header& h = header_;
        // CERTIFICATO 1. Phase 0 order (CERTIFICATI 9.4 N2): magic, then
        // version, then the other header lines. A first line `CERTIFICATO <v>`
        // with <v> made of decimal digits and different from `1` is
        // E_VERSIONE, whatever follows (a later version may change the layout).
        const TextLine& first = line();
        if (first.tokens[0] != "CERTIFICATO" || first.tokens.size() < 2) bad_format(first, "attesa 'CERTIFICATO 1'");
        const std::string& version = first.tokens[1];
        const bool digits = version.find_first_not_of("0123456789") == std::string::npos;
        if (!digits) bad_format(first, "versione non valida");
        if (version != "1") fail("E_VERSIONE", "-", "versione " + version);  // 5.8
        if (first.tokens.size() != 2) bad_format(first, "attesa 'CERTIFICATO 1'");
        ++next_;
        // nome (optional)
        if (line().tokens[0] == "nome") {
            const TextLine& l = line();
            if (l.tokens.size() != 2 || !is_id(l.tokens[1])) bad_format(l, "attesa 'nome <etichetta>'");
            h.name = l.tokens[1];
            id_ = h.name;
            ++next_;
        }
        const std::string istanza = value_of("istanza");
        if (istanza == "astratta") h.dama = false;
        else if (istanza == "dama") h.dama = true;
        else bad_format(previous(), "istanza non valida");
        if (!parse_kind(value_of("tipo"), h.kind)) bad_format(previous(), "tipo non valido");
        if (!parse_player(value_of("obiettivo"), h.goal)) bad_format(previous(), "obiettivo non valido");
        h.root_text = value_of("radice");
        h.root_valid = inst.parse_node(h.root_text, h.root);
        if (h.dama) {
            if (!parse_hex_digest(value_of("regole"), h.rules)) bad_format(previous(), "impronta delle regole non valida");
            h.has_rules = true;
            if (line().tokens[0] == "generatore") {
                if (!parse_hex_digest(value_of("generatore"), h.generator)) bad_format(previous(), "generatore non valido");
                h.has_generator = true;
            }
        }
        // database <nessuno | grafo | kingsrow2 <hex> | finta <hex>>
        const TextLine& d = line();
        const auto& t = d.tokens;
        if (t[0] != "database") bad_format(d, "attesa la riga 'database'");
        if (t.size() == 2 && t[1] == "nessuno") {
            h.db.kind = DbKind::Nessuno;
        } else if (t.size() == 2 && t[1] == "grafo" && !h.dama) {
            h.db.kind = DbKind::Grafo;
        } else if (t.size() == 3 && t[1] == "kingsrow2" && h.dama && parse_hex_digest(t[2], h.db.hash)) {
            h.db.kind = DbKind::Kingsrow2;
        } else if (t.size() == 3 && t[1] == "finta" && h.dama && parse_hex_digest(t[2], h.db.hash)) {
            h.db.kind = DbKind::Finta;
        } else {
            bad_format(d, "riga 'database' non valida per questa istanza");
        }
        ++next_;
    }

    void read_body(const Instance& inst) override {
        // The root comes first in file order.
        if (!header_.root_valid) fail("E_NODO_NON_VALIDO", header_.root_text, "radice");
        bool in_body = false;
        std::set<std::string> ref_targets;
        std::map<std::string, char> seen;  // node text -> 'r' record / 'u' exit
        while (true) {
            if (next_ >= lines_.size()) fail("E_FORMATO", "-", "manca 'fine' (file troncato)");
            const TextLine& l = line();
            const auto& t = l.tokens;
            ++next_;
            if (t[0] == "fine") {
                if (t.size() != 1) bad_format(l, "'fine' seguito da altro");
                if (next_ != lines_.size()) bad_format(lines_[next_], "testo dopo 'fine'");
                break;
            }
            if (t[0] == "rif") {
                if (in_body) bad_format(l, "riga 'rif' dopo le righe di corpo");
                read_ref(l, inst, ref_targets);
                continue;
            }
            if (t[0] != "uscita" && t[0] != "scelta" && t[0] != "tutte" && t[0] != "foglia") {
                bad_format(l, "riga inattesa: " + t[0]);
            }
            in_body = true;
            if (t[0] == "uscita") {
                read_exit(l, inst, seen);
            } else {
                read_record(l, inst, seen);
            }
        }
    }

    std::uint64_t exit_count() const override { return exits_.size(); }
    Exit exit_at(std::uint64_t i) override { return exits_.at(i); }
    std::uint64_t record_count() const override { return records_.size(); }
    Record record_at(std::uint64_t i) override { return records_.at(i); }

    std::optional<Record> find_record(const NodeKey& key) override {
        auto it = record_index_.find(key);
        if (it == record_index_.end()) return std::nullopt;
        return records_[it->second];
    }
    std::optional<std::uint32_t> find_exit(const NodeKey& key) override {
        auto it = exit_index_.find(key);
        if (it == exit_index_.end()) return std::nullopt;
        return exits_[it->second].ref;
    }

private:
    // The current line; a missing line or a line with a forbidden byte is E_FORMATO.
    const TextLine& line() {
        if (next_ >= lines_.size()) fail("E_FORMATO", "-", "file troncato");
        const TextLine& l = lines_[next_];
        if (!l.error.empty()) bad_format(l, l.error);
        return l;
    }
    const TextLine& previous() const { return lines_[next_ - 1]; }

    // A header line "<keyword> <value>"; returns the value and advances.
    std::string value_of(const std::string& keyword) {
        const TextLine& l = line();
        if (l.tokens[0] != keyword) bad_format(l, "attesa la riga '" + keyword + "'");
        if (l.tokens.size() != 2) bad_format(l, "attesa '" + keyword + " <valore>'");
        ++next_;
        return l.tokens[1];
    }

    // rif <i> <sha256:<hex> | nome:<etichetta>> <tipo> <obiettivo> <radice>
    void read_ref(const TextLine& l, const Instance& inst, std::set<std::string>& targets) {
        const auto& t = l.tokens;
        if (t.size() != 6) bad_format(l, "attesa 'rif <i> <bersaglio> <tipo> <obiettivo> <radice>'");
        if (t[1] != std::to_string(refs_.size() + 1)) bad_format(l, "indici dei riferimenti non consecutivi da 1");
        Ref r;
        if (t[2].rfind("sha256:", 0) == 0 && parse_hex_digest(t[2].substr(7), r.hash)) {
            r.by_name = false;
        } else if (t[2].rfind("nome:", 0) == 0 && is_id(t[2].substr(5))) {
            r.by_name = true;
            r.name = t[2].substr(5);
        } else {
            bad_format(l, "bersaglio del riferimento non valido: " + t[2]);
        }
        if (!parse_kind(t[3], r.kind)) bad_format(l, "tipo non valido");
        if (!parse_player(t[4], r.goal)) bad_format(l, "obiettivo non valido");
        if (!targets.insert(t[2]).second) fail("E_DUPLICATO", "-", "riferimento ripetuto: " + t[2]);
        r.root_text = t[5];
        if (!inst.parse_node(t[5], r.root)) fail("E_NODO_NON_VALIDO", t[5], "radice del riferimento");
        refs_.push_back(std::move(r));
    }

    // uscita <nodo> <i>
    void read_exit(const TextLine& l, const Instance& inst, std::map<std::string, char>& seen) {
        const auto& t = l.tokens;
        // Order inside the line (9.4): E_DUPLICATO, E_RECORD_MALFORMATO, E_NODO_NON_VALIDO.
        if (t.size() < 2) fail("E_RECORD_MALFORMATO", "-", "riga " + std::to_string(l.number) + ": uscita senza nodo");
        if (!seen.emplace(t[1], 'u').second) fail("E_DUPLICATO", t[1], "uscita");
        if (t.size() != 3) fail("E_RECORD_MALFORMATO", t[1], "attesa 'uscita <nodo> <i>'");
        std::uint32_t index = 0;
        if (!parse_u32(t[2], index) || index < 1 || index > refs_.size()) {
            fail("E_RECORD_MALFORMATO", t[1], "indice di riferimento non valido: " + t[2]);
        }
        Exit e;
        if (!inst.parse_node(t[1], e.node)) fail("E_NODO_NON_VALIDO", t[1], "uscita");
        e.ref = index - 1;
        exit_index_[e.node] = exits_.size();
        exits_.push_back(std::move(e));
    }

    // scelta <nodo> <testimone> [rango <k>] | tutte <nodo> [rango <k>] | foglia <nodo> [rango <k>]
    void read_record(const TextLine& l, const Instance& inst, std::map<std::string, char>& seen) {
        const auto& t = l.tokens;
        Record r;
        std::size_t base = 2;  // tokens before the optional "rango <k>"
        if (t[0] == "scelta") {
            r.genre = Genre::Scelta;
            base = 3;
        } else if (t[0] == "tutte") {
            r.genre = Genre::Tutte;
        } else {
            r.genre = Genre::Foglia;
        }
        // Order inside the line (9.4): E_DUPLICATO, E_RECORD_MALFORMATO, E_NODO_NON_VALIDO.
        if (t.size() < 2) fail("E_RECORD_MALFORMATO", "-", "riga " + std::to_string(l.number) + ": record senza nodo");
        if (!seen.emplace(t[1], 'r').second) fail("E_DUPLICATO", t[1], "record");
        if (!(t.size() == base || (t.size() == base + 2 && t[base] == "rango"))) {
            fail("E_RECORD_MALFORMATO", t[1], "numero o forma dei campi errati per '" + t[0] + "'");
        }
        const bool has_rank = t.size() == base + 2;
        if (header_.kind == Kind::Perde && !has_rank) fail("E_RECORD_MALFORMATO", t[1], "rango mancante in PERDE");
        if (header_.kind == Kind::NonPerde && has_rank) fail("E_RECORD_MALFORMATO", t[1], "rango in NON_PERDE");
        if (has_rank && !parse_u32(t[base + 1], r.rank)) fail("E_RECORD_MALFORMATO", t[1], "rango non valido: " + t[base + 1]);
        if (!inst.parse_node(t[1], r.node)) fail("E_NODO_NON_VALIDO", t[1], "nodo");
        if (r.genre == Genre::Scelta && !inst.parse_node(t[2], r.witness)) fail("E_NODO_NON_VALIDO", t[2], "testimone");
        record_index_[r.node] = records_.size();
        records_.push_back(std::move(r));
    }

    std::vector<TextLine> lines_;
    std::size_t next_ = 0;
    std::vector<Exit> exits_;
    std::vector<Record> records_;
    std::unordered_map<NodeKey, std::size_t> record_index_;
    std::unordered_map<NodeKey, std::size_t> exit_index_;
};

}  // namespace

std::unique_ptr<Certificate> make_text_certificate(std::string path, std::string bytes) {
    return std::make_unique<TextCertificate>(std::move(path), std::move(bytes));
}

// ------------------------------------------------------------ writer
std::string write_text(const Content& c, const Instance& inst) {
    const Header& h = c.header;
    std::string s = "CERTIFICATO 1\n";
    if (!h.name.empty()) s += "nome " + h.name + "\n";
    s += std::string("istanza ") + (h.dama ? "dama" : "astratta") + "\n";
    s += std::string("tipo ") + kind_name(h.kind) + "\n";
    s += std::string("obiettivo ") + player_char(h.goal) + "\n";
    s += "radice " + inst.show(h.root) + "\n";
    if (h.dama) {
        s += "regole " + to_hex(h.rules) + "\n";
        if (h.has_generator) s += "generatore " + to_hex(h.generator) + "\n";
    }
    s += "database " + db_text(h.db) + "\n";
    for (std::size_t i = 0; i < c.refs.size(); ++i) {
        const Ref& r = c.refs[i];
        s += "rif " + std::to_string(i + 1) + " " + r.target_text() + " " + kind_name(r.kind) + " " +
             player_char(r.goal) + " " + inst.show(r.root) + "\n";
    }
    for (const Exit& e : c.exits) s += "uscita " + inst.show(e.node) + " " + std::to_string(e.ref + 1) + "\n";
    const bool perde = h.kind == Kind::Perde;
    for (const Record& r : c.records) {
        const std::string rank = perde ? " rango " + std::to_string(r.rank) : "";
        switch (r.genre) {
            case Genre::Scelta: s += "scelta " + inst.show(r.node) + " " + inst.show(r.witness) + rank + "\n"; break;
            case Genre::Tutte: s += "tutte " + inst.show(r.node) + rank + "\n"; break;
            case Genre::Foglia: s += "foglia " + inst.show(r.node) + rank + "\n"; break;
        }
    }
    s += "fine\n";
    return s;
}

}  // namespace dv::cert
