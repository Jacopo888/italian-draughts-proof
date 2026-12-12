// Abstract instance (CERTIFICATI.md 1.1, 1.2) read from the graph format 5.2:
//
//   GRAFO 1
//   nodo <id> <W|B> -> <id> <id> ...
//   db <id> <V|P|S> [cert]
//   db <id> fuori
//   fine
//
// Keys are the ids. succ(q) is in the order of the `nodo` line (5.2). The
// oracle is given by the `db` lines; a node without `db` line, or with
// `db <id> fuori`, answers NON_FOGLIA. Its identity is `grafo`, no hash.
#include "dama_verify/cert.hpp"

#include <set>

namespace dv::cert {

namespace {

[[noreturn]] void malformed(int line_number, const std::string& why) {
    fail("E_GRAFO_MALFORMATO", "-", "riga " + std::to_string(line_number) + ": " + why);
}

class GraphInstance final : public Instance {
public:
    struct Node {
        std::string id;
        Player side = Player::W;
        std::vector<std::string> succ;  // ids, in the order of the line
        bool has_db = false;
        bool db_fuori = false;
        Value value = Value::P;
        bool certified = false;
    };

    explicit GraphInstance(std::string_view bytes) { parse(bytes); }

    bool is_dama() const override { return false; }

    bool parse_node(std::string_view text, NodeKey& key) const override {
        if (index_.count(std::string(text)) == 0) return false;  // id not declared
        key = std::string(text);
        return true;
    }
    bool valid_key(const NodeKey& key) const override { return index_.count(key) != 0; }
    std::string show(const NodeKey& key) const override { return valid_key(key) ? key : "-"; }
    Player side(const NodeKey& key) const override { return node(key).side; }
    void successors(const NodeKey& key, std::vector<NodeKey>& out) override { out = node(key).succ; }

    LeafAnswer leaf(const NodeKey& key) override {
        const Node& n = node(key);
        LeafAnswer a;
        if (!n.has_db) {
            a.reason = "nessuna riga db";
            return a;
        }
        if (n.db_fuori) {
            a.reason = "db fuori";
            return a;
        }
        a.leaf = true;
        a.value = n.value;
        a.certified = n.certified;
        return a;
    }

    DbIdentity loaded_db() const override { return DbIdentity{DbKind::Grafo, {}}; }

private:
    const Node& node(const NodeKey& key) const { return nodes_.at(index_.at(key)); }

    void parse(std::string_view bytes) {
        const std::vector<TextLine> lines = split_text_lines(bytes);
        if (lines.empty()) fail("E_GRAFO_MALFORMATO", "-", "file vuoto");
        std::size_t i = 0;
        for (const TextLine& line : lines) {
            if (!line.error.empty()) malformed(line.number, line.error);
        }
        // GRAFO 1
        if (lines[0].tokens != std::vector<std::string>{"GRAFO", "1"}) malformed(lines[0].number, "atteso 'GRAFO 1'");
        bool ended = false;
        std::vector<const TextLine*> db_lines;
        std::vector<int> nodo_line;  // line number of each `nodo` line
        for (i = 1; i < lines.size(); ++i) {
            const TextLine& line = lines[i];
            const auto& t = line.tokens;
            if (ended) malformed(line.number, "testo dopo 'fine'");
            if (t[0] == "fine") {
                if (t.size() != 1) malformed(line.number, "'fine' seguito da altro");
                ended = true;
            } else if (t[0] == "nodo") {
                if (t.size() < 4 || t[3] != "->") malformed(line.number, "attesa 'nodo <id> <W|B> -> ...'");
                if (!is_id(t[1])) malformed(line.number, "id non valido: " + t[1]);
                if (index_.count(t[1]) != 0) malformed(line.number, "nodo dichiarato due volte: " + t[1]);
                Node n;
                n.id = t[1];
                if (t[2] == "W") {
                    n.side = Player::W;
                } else if (t[2] == "B") {
                    n.side = Player::B;
                } else {
                    malformed(line.number, "tratto non valido: " + t[2]);
                }
                std::set<std::string> seen;
                for (std::size_t k = 4; k < t.size(); ++k) {
                    if (!is_id(t[k])) malformed(line.number, "id non valido: " + t[k]);
                    if (!seen.insert(t[k]).second) malformed(line.number, "successore ripetuto: " + t[k]);
                    n.succ.push_back(t[k]);
                }
                index_[n.id] = nodes_.size();
                nodes_.push_back(std::move(n));
                nodo_line.push_back(line.number);
            } else if (t[0] == "db") {
                db_lines.push_back(&line);
            } else {
                malformed(line.number, "riga sconosciuta: " + t[0]);
            }
        }
        if (!ended) fail("E_GRAFO_MALFORMATO", "-", "manca 'fine'");
        // Every successor must be declared somewhere in the file.
        for (std::size_t k = 0; k < nodes_.size(); ++k) {
            for (const std::string& s : nodes_[k].succ) {
                if (index_.count(s) == 0) malformed(nodo_line[k], "successore non dichiarato: " + s);
            }
        }
        // db lines: at most one per declared node.
        for (const TextLine* line : db_lines) {
            const auto& t = line->tokens;
            if (t.size() < 3 || t.size() > 4) malformed(line->number, "attesa 'db <id> <V|P|S> [cert]' o 'db <id> fuori'");
            auto it = index_.find(t[1]);
            if (it == index_.end()) malformed(line->number, "db per un nodo non dichiarato: " + t[1]);
            Node& n = nodes_[it->second];
            if (n.has_db) malformed(line->number, "due righe db per " + t[1]);
            n.has_db = true;
            if (t[2] == "fuori") {
                if (t.size() != 3) malformed(line->number, "'fuori' seguito da altro");
                n.db_fuori = true;
            } else {
                if (t[2] == "V") {
                    n.value = Value::V;
                } else if (t[2] == "P") {
                    n.value = Value::P;
                } else if (t[2] == "S") {
                    n.value = Value::S;
                } else {
                    malformed(line->number, "valore non valido: " + t[2]);
                }
                if (t.size() == 4) {
                    if (t[3] != "cert") malformed(line->number, "atteso 'cert': " + t[3]);
                    n.certified = true;
                }
            }
        }
    }

    std::vector<Node> nodes_;
    std::map<std::string, std::size_t> index_;
};

}  // namespace

std::unique_ptr<Instance> parse_graph(std::string_view bytes) { return std::make_unique<GraphInstance>(bytes); }

std::unique_ptr<Instance> load_graph(const std::string& path) { return parse_graph(read_file(path)); }

}  // namespace dv::cert
