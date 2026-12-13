// Abstract instance: graph in the text format of CERTIFICATE_SPEC 5.2 (SOLVER 8.1).
#include "instance.hpp"

#include <unordered_map>

namespace solver {

std::string DbIdentity::text() const {
    switch (kind) {
        case DbKind::Nessuno: return "nessuno";
        case DbKind::Grafo: return "grafo";
        case DbKind::Kingsrow2: return "kingsrow2 " + hash_hex;
        case DbKind::Finta: return "finta " + hash_hex;
    }
    return "?";
}

namespace {

bool is_id(const std::string& s) {
    if (s.empty() || s.size() > 32 || !(s[0] >= 'a' && s[0] <= 'z')) return false;
    for (char c : s)
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
    return true;
}

class GraphInstance final : public Instance {
public:
#ifdef SOLVER_PARALLEL
    std::unique_ptr<Instance> worker_view() const override { return std::make_unique<GraphInstance>(*this); }
#endif
    explicit GraphInstance(const std::string& text) {
        auto lines = split_lines(text);
        auto bad = [](const TextLine& l, const std::string& why) {
            throw UsageError("E_GRAFO_MALFORMATO riga " + std::to_string(l.number) + ": " + why);
        };
        if (lines.empty() || lines[0].tok != std::vector<std::string>{"GRAFO", "1"})
            throw UsageError("E_GRAFO_MALFORMATO: atteso 'GRAFO 1'");
        std::vector<std::vector<std::string>> succ_ids;
        bool ended = false;
        struct DbLine { std::string id; Classification c; int line; };
        std::vector<DbLine> dbs;
        for (std::size_t i = 1; i < lines.size(); ++i) {
            const auto& l = lines[i];
            const auto& t = l.tok;
            if (ended) bad(l, "testo dopo 'fine'");
            if (t[0] == "fine" && t.size() == 1) {
                ended = true;
            } else if (t[0] == "nodo") {
                if (t.size() < 4 || t[3] != "->" || !is_id(t[1]) || (t[2] != "W" && t[2] != "B"))
                    bad(l, "riga nodo");
                if (index_.count(t[1])) bad(l, "nodo ripetuto");
                index_[t[1]] = names_.size();
                names_.push_back(t[1]);
                sides_.push_back(t[2] == "W" ? W : B);
                std::vector<std::string> s(t.begin() + 4, t.end());
                for (std::size_t a = 0; a < s.size(); ++a)
                    for (std::size_t b = a + 1; b < s.size(); ++b)
                        if (s[a] == s[b]) bad(l, "successore ripetuto");
                succ_ids.push_back(std::move(s));
            } else if (t[0] == "db") {
                if (t.size() < 3 || t.size() > 4 || !is_id(t[1])) bad(l, "riga db");
                Classification c;
                if (t[2] == "fuori") {
                    if (t.size() != 3) bad(l, "riga db");
                    c.kind = ClassKind::NonFoglia;
                    c.reason = Reason::Altro;
                } else if (t[2] == "V" || t[2] == "P" || t[2] == "S") {
                    c.kind = ClassKind::Foglia;
                    c.value = t[2] == "V" ? Val::V : t[2] == "P" ? Val::P : Val::S;
                    if (t.size() == 4) {
                        if (t[3] != "cert") bad(l, "riga db");
                        c.cert = true;
                    }
                } else {
                    bad(l, "valore db");
                }
                dbs.push_back({t[1], c, l.number});
            } else {
                bad(l, "parola chiave sconosciuta");
            }
        }
        if (!ended) throw UsageError("E_GRAFO_MALFORMATO: manca 'fine'");
        succ_.resize(names_.size());
        for (std::size_t i = 0; i < names_.size(); ++i) {
            for (const auto& s : succ_ids[i]) {
                auto it = index_.find(s);
                if (it == index_.end()) throw UsageError("E_GRAFO_MALFORMATO: successore non dichiarato " + s);
                succ_[i].push_back(graph_node_key(it->second));
            }
        }
        db_.assign(names_.size(), Classification{ClassKind::NonFoglia, Val::P, false, Reason::Altro});
        std::vector<bool> seen(names_.size(), false);
        for (const auto& d : dbs) {
            auto it = index_.find(d.id);
            if (it == index_.end()) throw UsageError("E_GRAFO_MALFORMATO: db di un nodo non dichiarato " + d.id);
            if (seen[it->second]) throw UsageError("E_GRAFO_MALFORMATO: due righe db per " + d.id);
            seen[it->second] = true;
            db_[it->second] = d.c;
        }
    }

    bool abstract() const override { return true; }
    int side(const Key& k) const override { return sides_.at(k.white); }
    unsigned initial_mobility(const Key& k) override { return succ_.at(k.white).size(); }
    void successors(const Key& k, std::vector<Key>& out) override { out = succ_.at(k.white); }
    void ordered_children(const Key& k, u64, std::vector<Key>& out, std::vector<u64>& hashes) override {
        out = succ_.at(k.white);
        hashes.resize(out.size());
        for (std::size_t i = 0; i < out.size(); ++i) hashes[i] = key_hash(out[i]);
    }
    Classification classify(const Key& k) override {
        ++st().classificazioni;
        if (succ_.at(k.white).empty()) return Classification{ClassKind::SenzaMosse, Val::P, false, Reason::Nessuno};
        const Classification& c = db_[k.white];
        if (c.kind == ClassKind::Foglia) {
            ++st().letture_database;
            if (c.value == Val::V) ++st().letture_V;
            else if (c.value == Val::P) ++st().letture_P;
            else ++st().letture_S;
        }
        return c;
    }
    std::string text(const Key& k) const override { return names_.at(k.white); }
    bool parse(std::string_view s, Key& k, bool) const override {
        auto it = index_.find(std::string(s));
        if (it == index_.end()) return false;
        k = graph_node_key(it->second);
        return true;
    }
    DbIdentity db_identity() const override { return DbIdentity{DbKind::Grafo, ""}; }
    std::size_t size() const { return names_.size(); }

private:
    std::vector<std::string> names_;
    std::unordered_map<std::string, std::size_t> index_;
    std::vector<int> sides_;
    std::vector<std::vector<Key>> succ_;
    std::vector<Classification> db_;
};

}  // namespace

std::unique_ptr<Instance> make_graph_instance(const std::string& text) {
    return std::make_unique<GraphInstance>(text);
}

std::size_t graph_node_count(const Instance& inst) {
    return static_cast<const GraphInstance&>(inst).size();
}

Key graph_node_key(std::size_t index) {
    Key k;
    k.white = static_cast<std::uint32_t>(index);
    return k;
}

}  // namespace solver
