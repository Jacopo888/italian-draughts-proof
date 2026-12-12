// The certificate checker (CERTIFICATI.md 2, 4, 7.1), written only against
// the abstract model (Instance) and the Certificate interface.
//
// run() follows 7.1 literally:
//   phase 0  principal header; request (tipo, obiettivo, radice); E_REGOLE, E_DATABASE;
//   phase 1  breadth-first visit of the references: for each certificate its
//            complete read, E_REGOLE, E_DATABASE, then each reference in index
//            order (E_RIF_MANCANTE, E_RIF_INCOMPATIBILE); then E_CICLO_PERDE;
//   phase 2  for each certificate in visit order: exits, root, records.
// The first Violation thrown stops everything and is the one reported.
#include "dama_verify/cert.hpp"

#include <algorithm>
#include <fstream>
#include <set>

namespace dv::cert {

namespace {

// --------------------------------------------------------------- package
// "Il pacchetto è l'insieme dei file della cartella (più il principale); i
// riferimenti sha256: si risolvono calcolando l'impronta di ciascun file,
// quelli nome: con la riga nome" (7.3).
struct PackageFile {
    std::string path;
    Digest hash{};
    std::string name;  // `nome` of a text certificate, if any
    bool binary = false;
};

// The `nome` of a text certificate: the second line, if it is `nome <id>`.
std::string text_name(std::string_view bytes) {
    const std::vector<TextLine> lines = split_text_lines(bytes);
    if (lines.size() < 2 || lines[0].tokens.empty() || lines[0].tokens[0] != "CERTIFICATO") return "";
    const TextLine& l = lines[1];
    if (!l.error.empty() || l.tokens.size() != 2 || l.tokens[0] != "nome" || !is_id(l.tokens[1])) return "";
    return l.tokens[1];
}

PackageFile describe_file(const std::string& path) {
    PackageFile f;
    f.path = path;
    std::string first(8, '\0');
    {
        std::ifstream in(path, std::ios::binary);
        if (!in) usage_error("impossibile aprire " + path);
        in.read(first.data(), 8);
        first.resize(static_cast<std::size_t>(in.gcount()));
    }
    f.binary = is_binary_bytes(first);
    if (f.binary) {
        f.hash = file_content_hash(path);
    } else {
        const std::string bytes = read_file(path);
        f.hash = sha256(normalize_crlf(bytes));
        f.name = text_name(bytes);
    }
    return f;
}

// --------------------------------------------------------------- labels (1.4)
bool non_perde(Player x, Player side, Value v) {
    return (side == x && (v == Value::V || v == Value::P)) || (side != x && (v == Value::P || v == Value::S));
}
bool perde(Player x, Player side, Value v) {
    return (side == x && v == Value::S) || (side != x && v == Value::V);
}

// Identity of this executable, for "INFO verificatore" (7.3).
std::string build_identity() {
    static const std::string id = [] {
        std::ifstream in("/proc/self/exe", std::ios::binary);
        if (!in) return std::string("sconosciuto");
        Sha256 h;
        std::vector<char> buf(1 << 16);
        while (in) {
            in.read(buf.data(), static_cast<std::streamsize>(buf.size()));
            h.update(buf.data(), static_cast<std::size_t>(in.gcount()));
        }
        return to_hex(h.finish());
    }();
    return id;
}

class Checker {
public:
    Checker(Instance& inst, const Request& req, std::uint64_t cache_bytes)
        : inst_(inst), req_(req), cache_(cache_bytes) {}

    Outcome run(const std::string& principal, const std::vector<std::string>& package) {
        files_.push_back(describe_file(principal));
        for (const std::string& p : package) files_.push_back(describe_file(p));

        // ---------------------------------------------------- phase 0
        Certificate& main = open(files_.front());
        on(main, [&] {
            main.read_header(inst_);
            const Header& h = main.header();
            // 9.4 (g): a principal of the other instance is a usage error (exit 2).
            if (h.dama != inst_.is_dama()) {
                usage_error(std::string("il certificato principale e' dell'istanza ") + (h.dama ? "dama" : "astratta") +
                            ", la verifica dell'istanza " + (inst_.is_dama() ? "dama" : "astratta") +
                            (inst_.is_dama() ? " (manca --grafo?)" : ""));
            }
            if (h.kind != req_.kind) fail("E_TIPO_ERRATO", "-", std::string("dichiarato ") + kind_name(h.kind));
            if (h.goal != req_.goal) fail("E_OBIETTIVO_ERRATO", "-", std::string("dichiarato ") + player_char(h.goal));
            const bool same_root = main.is_binary() ? (h.root_valid && h.root == req_.root) : (h.root_text == req_.root_text);
            if (!same_root) fail("E_RADICE_ERRATA", h.root_text, "richiesta " + req_.root_text);
            check_rules_and_database(main);
        });

        // ---------------------------------------------------- phase 1
        visit_.push_back(&main);
        for (std::size_t i = 0; i < visit_.size(); ++i) {
            Certificate& c = *visit_[i];
            on(c, [&] {
                c.read_body(inst_);
                check_rules_and_database(c);
            });
            for (const Ref& ref : c.refs()) {
                const PackageFile* f = nullptr;
                on(c, [&] { f = &resolve(ref); });
                Certificate* r = opened(f->hash);
                if (r == nullptr) {
                    r = &open(*f);
                    on(*r, [&] { r->read_header(inst_); });
                }
                on(c, [&] { check_compatible(c, ref, *r); });
                targets_[&c].push_back(r);
                if (std::find(visit_.begin(), visit_.end(), r) == visit_.end()) visit_.push_back(r);
            }
        }
        // J3: the reference graph restricted to PERDE certificates is acyclic.
        for (Certificate* c : visit_) {
            if (c->header().kind == Kind::Perde && on_perde_cycle(c)) {
                on(*c, [] { fail("E_CICLO_PERDE", "-", "ciclo di riferimenti tra certificati PERDE"); });
            }
        }

        // ---------------------------------------------------- phase 2
        for (Certificate* c : visit_) on(*c, [&] { check_semantics(*c); });

        Outcome out;
        out.valid = true;
        out.premises.assign(premises_.begin(), premises_.end());  // std::set: sorted, unique
        out.warnings = warnings_;
        out.infos.push_back("INFO verificatore " + build_identity());
        std::set<std::string> generators;
        for (Certificate* c : visit_) {
            if (c->header().has_generator) generators.insert(to_hex(c->header().generator));
        }
        for (const std::string& g : generators) out.infos.push_back("INFO generatore-produttore " + g);
        return out;
    }

private:
    // Runs f; a Violation without certificate is attributed to c.
    template <class F>
    void on(Certificate& c, F f) {
        try {
            f();
        } catch (Violation& v) {
            if (v.cert.empty()) v.cert = c.id();
            throw;
        }
    }

    Certificate& open(const PackageFile& f) {
        std::unique_ptr<Certificate> c =
            f.binary ? open_binary_certificate(f.path, cache_) : make_text_certificate(f.path, read_file(f.path));
        opened_.push_back(std::move(c));
        return *opened_.back();
    }

    Certificate* opened(const Digest& hash) {
        for (const auto& c : opened_) {
            if (c->content_hash() == hash) return c.get();
        }
        return nullptr;
    }

    // E_REGOLE (5.1) and E_DATABASE (4.2: a declared database must be the loaded one).
    void check_rules_and_database(const Certificate& c) {
        const Header& h = c.header();
        if (h.dama && h.rules != rules_hash()) fail("E_REGOLE", "-", "impronta delle regole " + to_hex(h.rules));
        if (h.db.kind != DbKind::Nessuno && !(h.db == inst_.loaded_db())) {
            fail("E_DATABASE", "-", "dichiarato " + db_text(h.db) + ", caricato " + db_text(inst_.loaded_db()));
        }
    }

    // J1: the reference resolves to a file of the package.
    const PackageFile& resolve(const Ref& ref) {
        if (ref.by_name) {
            std::vector<const PackageFile*> found;
            for (const PackageFile& f : files_) {
                if (f.binary || f.name != ref.name) continue;
                bool known = false;
                for (const PackageFile* g : found) known = known || g->hash == f.hash;
                if (!known) found.push_back(&f);
            }
            if (found.empty()) fail("E_RIF_MANCANTE", "-", ref.target_text());
            if (found.size() > 1) {
                throw Violation{"E_DUPLICATO", "-", "due certificati del pacchetto con nome " + ref.name, ref.name};
            }
            return *found.front();
        }
        for (const PackageFile& f : files_) {
            if (f.hash == ref.hash) return f;
        }
        fail("E_RIF_MANCANTE", "-", ref.target_text());
    }

    // J2 and 4.1: declared type, goal, root and instance equal to the header of
    // the referred certificate; the pair allowed by the table of 4.2.
    void check_compatible(const Certificate& c, const Ref& ref, const Certificate& r) {
        const Header& ch = c.header();
        const Header& rh = r.header();
        const std::string what = ref.target_text();
        if (rh.dama != ch.dama) fail("E_RIF_INCOMPATIBILE", "-", what + ": istanza diversa");
        if (ref.kind != rh.kind) fail("E_RIF_INCOMPATIBILE", "-", what + ": tipo dichiarato diverso dall'intestazione");
        if (ref.goal != rh.goal) fail("E_RIF_INCOMPATIBILE", "-", what + ": obiettivo dichiarato diverso dall'intestazione");
        if (!rh.root_valid || ref.root != rh.root) {
            fail("E_RIF_INCOMPATIBILE", "-", what + ": radice dichiarata diversa dall'intestazione");
        }
        bool allowed = false;
        if (ch.kind == Kind::NonPerde) {
            // NON_PERDE for G_X may cite NON_PERDE for G_X or PERDE for G_Y.
            allowed = (rh.kind == Kind::NonPerde && rh.goal == ch.goal) ||
                      (rh.kind == Kind::Perde && rh.goal == other(ch.goal));
        } else {
            // PERDE for G_X may cite only PERDE for G_X.
            allowed = rh.kind == Kind::Perde && rh.goal == ch.goal;
        }
        if (!allowed) {
            fail("E_RIF_INCOMPATIBILE", "-",
                 what + ": " + kind_name(ch.kind) + " " + player_char(ch.goal) + " non puo' citare " +
                     kind_name(rh.kind) + " " + player_char(rh.goal) + " (4.2)");
        }
    }

    // Is c reachable from itself through at least one reference between PERDE certificates?
    bool on_perde_cycle(Certificate* c) {
        std::set<Certificate*> seen;
        std::vector<Certificate*> stack;
        for (Certificate* r : targets_[c]) stack.push_back(r);
        while (!stack.empty()) {
            Certificate* x = stack.back();
            stack.pop_back();
            if (x->header().kind != Kind::Perde || !seen.insert(x).second) continue;
            if (x == c) return true;
            for (Certificate* r : targets_[x]) stack.push_back(r);
        }
        return false;
    }

    // ------------------------------------------------------- phase 2
    struct Cover {
        bool covered = false;
        bool in_records = false;  // s in N(C): its rank is meaningful
        std::uint32_t rank = 0;
    };
    // "s coperto in C se s in N(C) oppure s in E(C)" (2.1, J4).
    Cover cover(Certificate& c, const NodeKey& s) {
        Cover k;
        if (const std::optional<Record> r = c.find_record(s)) {
            k.covered = k.in_records = true;
            k.rank = r->rank;
        } else if (c.find_exit(s)) {
            k.covered = true;
            used_exits_.insert(s);
        }
        return k;
    }

    void check_semantics(Certificate& c) {
        used_exits_.clear();
        const std::vector<Certificate*>& targets = targets_[&c];
        // 1. exits: each one is a record of the referred certificate (4.1).
        std::vector<bool> ref_used(c.refs().size(), false);
        for (std::uint64_t i = 0; i < c.exit_count(); ++i) {
            const Exit e = c.exit_at(i);
            ref_used.at(e.ref) = true;
            Certificate& r = *targets.at(e.ref);
            if (!r.find_record(e.node)) fail("E_USCITA_NON_COPERTA", inst_.show(e.node), "non e' un record di " + r.id());
        }
        // 2. root: it has a record.
        const NodeKey& root = c.header().root;
        if (!c.find_record(root)) fail("E_RADICE_ASSENTE", inst_.show(root), "");
        // 3. records, in order.
        for (std::uint64_t i = 0; i < c.record_count(); ++i) check_record(c, c.record_at(i));

        // Warnings of 4.1 (not errors).
        for (std::size_t j = 0; j < ref_used.size(); ++j) {
            if (!ref_used[j]) warnings_.push_back("AVVISO riferimento-non-usato " + c.id() + " " + c.refs()[j].target_text());
        }
        for (std::uint64_t i = 0; i < c.exit_count(); ++i) {
            const Exit e = c.exit_at(i);
            if (used_exits_.count(e.node) == 0) warnings_.push_back("AVVISO uscita-non-usata " + c.id() + " " + inst_.show(e.node));
        }
    }

    // Local conditions of 2.2 (NON_PERDE) and 2.3 (PERDE), sub-checks in the order of 7.1.
    void check_record(Certificate& c, const Record& q) {
        const Header& h = c.header();
        const bool np = h.kind == Kind::NonPerde;
        const Player x = h.goal;
        const Player choice_side = np ? x : other(x);  // who must exhibit a move (2.1)
        const std::string node = inst_.show(q.node);
        const Player side = inst_.side(q.node);
        const char* no_moves_code = np ? "E_X_SENZA_MOSSE" : "E_AVVERSARIO_SENZA_MOSSE";

        switch (q.genre) {
            case Genre::Scelta: {
                if (side != choice_side) fail("E_TIPO_NODO", node, "scelta su un nodo che non e' di scelta");
                inst_.successors(q.node, succ_);
                if (succ_.empty()) fail(no_moves_code, node, "scelta su un nodo senza mosse");
                if (std::find(succ_.begin(), succ_.end(), q.witness) == succ_.end()) {
                    fail("E_TESTIMONE_ILLEGALE", node, "testimone " + inst_.show(q.witness));
                }
                const Cover w = cover(c, q.witness);
                if (!w.covered) fail("E_TESTIMONE_FUORI", node, "testimone " + inst_.show(q.witness));
                if (!np && w.in_records && !(w.rank < q.rank)) {
                    fail("E_RANGO_NON_DECRESCENTE", node,
                         "testimone " + inst_.show(q.witness) + " rango " + std::to_string(w.rank) + " >= " + std::to_string(q.rank));
                }
                return;
            }
            case Genre::Tutte: {
                if (side == choice_side) fail("E_TIPO_NODO", node, "tutte su un nodo di scelta");
                inst_.successors(q.node, succ_);
                // An empty succ(q) satisfies the condition (the player to move loses).
                for (const NodeKey& s : succ_) {
                    const Cover k = cover(c, s);
                    if (!k.covered) fail("E_RISPOSTA_MANCANTE", node, "successore " + inst_.show(s));
                    if (!np && k.in_records && !(k.rank < q.rank)) {
                        fail("E_RANGO_NON_DECRESCENTE", node,
                             "successore " + inst_.show(s) + " rango " + std::to_string(k.rank) + " >= " + std::to_string(q.rank));
                    }
                }
                return;
            }
            case Genre::Foglia: {
                if (h.db.kind == DbKind::Nessuno) fail("E_FOGLIA_SENZA_DATABASE", node, "");
                inst_.successors(q.node, succ_);
                if (succ_.empty()) {
                    // The rule prevails; the database is not consulted (1.1, D3).
                    if (np && side == x) fail("E_X_SENZA_MOSSE", node, "foglia: X al tratto senza mosse");
                    if (!np && side != x) fail("E_AVVERSARIO_SENZA_MOSSE", node, "foglia: Y al tratto senza mosse");
                    return;  // accepted by the rule, no premise
                }
                const LeafAnswer a = inst_.leaf(q.node);
                if (!a.leaf) fail("E_FOGLIA_FUORI_DOMINIO", node, a.reason);
                if (np) {
                    if (!non_perde(x, side, a.value)) fail("E_FOGLIA_FALSA", node, "etichetta che non sostiene non_perde");
                    premises_.insert("PREMESSA COERENZA " + db_text(h.db) + " obiettivo " + player_char(x));
                } else {
                    if (!perde(x, side, a.value)) fail("E_FOGLIA_FALSA", node, "etichetta che non sostiene perde");
                    if (!a.certified) fail("E_SCONFITTA_NON_CERTIFICATA", node, "");
                    premises_.insert("PREMESSA RANGHI " + db_text(h.db));
                }
                return;
            }
        }
        fail("E_INTERNO", node, "genere sconosciuto");
    }

    Instance& inst_;
    const Request& req_;
    BlockCache cache_;
    std::vector<PackageFile> files_;
    std::vector<std::unique_ptr<Certificate>> opened_;
    std::vector<Certificate*> visit_;                          // visit order (7.1 phase 1)
    std::map<Certificate*, std::vector<Certificate*>> targets_;  // reference index -> certificate
    std::set<std::string> premises_;
    std::vector<std::string> warnings_;
    std::set<NodeKey> used_exits_;
    std::vector<NodeKey> succ_;
};

}  // namespace

Digest file_content_hash(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) usage_error("impossibile aprire " + path);
    std::string first(8, '\0');
    in.read(first.data(), 8);
    first.resize(static_cast<std::size_t>(in.gcount()));
    if (!is_binary_bytes(first)) return sha256(normalize_crlf(read_file(path)));
    in.clear();
    in.seekg(0, std::ios::end);
    const auto size = static_cast<std::uint64_t>(in.tellg());
    if (size < 40) return sha256(read_file(path));
    Digest d{};
    in.seekg(static_cast<std::streamoff>(size - 32));
    in.read(reinterpret_cast<char*>(d.data()), 32);
    if (!in) usage_error("errore di lettura di " + path);
    return d;
}

Content read_content(Certificate& c, const Instance& inst) {
    c.read_header(inst);
    c.read_body(inst);
    Content out;
    out.header = c.header();
    out.refs = c.refs();
    for (std::uint64_t i = 0; i < c.exit_count(); ++i) out.exits.push_back(c.exit_at(i));
    for (std::uint64_t i = 0; i < c.record_count(); ++i) out.records.push_back(c.record_at(i));
    return out;
}

Outcome check(Instance& inst, const Request& req, const std::string& principal,
              const std::vector<std::string>& package, std::uint64_t cache_bytes) {
    Outcome out;
    try {
        Checker checker(inst, req, cache_bytes);
        return checker.run(principal, package);
    } catch (const Violation& v) {
        out.violation = v;
        if (out.violation.cert.empty()) out.violation.cert = "-";
    } catch (const UsageError&) {
        throw;
    } catch (const std::exception& e) {
        out.violation = Violation{"E_INTERNO", "-", e.what(), "-"};
    }
    out.valid = false;
    return out;
}

}  // namespace dv::cert
