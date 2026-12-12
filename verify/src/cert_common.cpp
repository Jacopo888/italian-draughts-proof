// Small shared pieces of the certificate checker: names, errors, the text
// line splitter of CERTIFICATI.md 5.2, the block cache of 5.6, file reading.
#include "dama_verify/cert.hpp"

#include <algorithm>
#include <cstring>
#include <fstream>
#include <sstream>

namespace dv::cert {

Player other(Player p) { return p == Player::W ? Player::B : Player::W; }
char player_char(Player p) { return p == Player::W ? 'W' : 'B'; }
const char* kind_name(Kind k) { return k == Kind::NonPerde ? "NON_PERDE" : "PERDE"; }

bool key_less(const NodeKey& a, const NodeKey& b) {
    const std::size_t n = std::min(a.size(), b.size());
    const int c = std::memcmp(a.data(), b.data(), n);
    if (c != 0) return c < 0;
    return a.size() < b.size();
}

std::string db_text(const DbIdentity& db) {
    switch (db.kind) {
        case DbKind::Nessuno: return "nessuno";
        case DbKind::Grafo: return "grafo";
        case DbKind::Kingsrow2: return "kingsrow2 " + to_hex(db.hash);
        case DbKind::Finta: return "finta " + to_hex(db.hash);
    }
    return "?";
}

std::string Ref::target_text() const { return by_name ? "nome:" + name : "sha256:" + to_hex(hash); }

void fail(const std::string& code, const std::string& node, const std::string& detail) {
    throw Violation{code, node.empty() ? "-" : node, detail, ""};
}

void usage_error(const std::string& message) { throw UsageError{message}; }

// ------------------------------------------------------------ text lines
std::vector<TextLine> split_text_lines(std::string_view bytes) {
    std::vector<TextLine> lines;
    int number = 0;
    std::size_t pos = 0;
    while (pos < bytes.size()) {
        ++number;
        std::size_t end = bytes.find('\n', pos);
        const bool has_lf = end != std::string_view::npos;
        if (!has_lf) end = bytes.size();
        std::string_view raw = bytes.substr(pos, end - pos);
        pos = end + 1;
        if (has_lf && !raw.empty() && raw.back() == '\r') raw.remove_suffix(1);  // CR LF
        const std::size_t hash = raw.find('#');
        if (hash != std::string_view::npos) raw = raw.substr(0, hash);  // comment
        TextLine line;
        line.number = number;
        std::string token;
        for (char ch : raw) {
            const auto u = static_cast<unsigned char>(ch);
            if (ch == ' ' || ch == '\t') {
                if (!token.empty()) line.tokens.push_back(std::move(token));
                token.clear();
            } else if (u >= 0x21 && u <= 0x7e) {
                token += ch;
            } else if (line.error.empty()) {
                line.error = (ch == '\r') ? "CR isolato" : "carattere non ammesso (codice " + std::to_string(u) + ")";
            }
        }
        if (!token.empty()) line.tokens.push_back(std::move(token));
        if (!line.tokens.empty() || !line.error.empty()) {
            if (line.tokens.empty()) line.tokens.push_back("");  // keep the line so the error is seen
            lines.push_back(std::move(line));
        }
    }
    return lines;
}

bool is_id(std::string_view s) {
    if (s.empty() || s.size() > 32) return false;
    if (s[0] < 'a' || s[0] > 'z') return false;
    for (char ch : s) {
        const bool ok = (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_';
        if (!ok) return false;
    }
    return true;
}

// ------------------------------------------------------------ block cache
BlockCache::Block BlockCache::find(const Id& id) {
    auto it = where_.find(id);
    if (it == where_.end()) return nullptr;
    lru_.splice(lru_.begin(), lru_, it->second);  // most recently used
    return it->second->second;
}

void BlockCache::insert(const Id& id, Block block) {
    if (where_.count(id) != 0) return;
    used_ += block->size();
    lru_.emplace_front(id, std::move(block));
    where_[id] = lru_.begin();
    // Evict from the back, but always keep the block just inserted.
    while (used_ > capacity_ && lru_.size() > 1) {
        used_ -= lru_.back().second->size();
        where_.erase(lru_.back().first);
        lru_.pop_back();
    }
}

void BlockCache::forget(const void* owner) {
    for (auto it = lru_.begin(); it != lru_.end();) {
        if (it->first.owner == owner) {
            used_ -= it->second->size();
            where_.erase(it->first);
            it = lru_.erase(it);
        } else {
            ++it;
        }
    }
}

// ------------------------------------------------------------ files
std::string read_file(const std::string& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in) usage_error("impossibile aprire " + path);
    std::ostringstream ss;
    ss << in.rdbuf();
    if (in.bad()) usage_error("errore di lettura di " + path);
    return ss.str();
}

bool is_binary_bytes(std::string_view first_bytes) {
    return first_bytes.size() >= 8 && first_bytes.substr(0, 8) == "DAMACERT";
}

}  // namespace dv::cert
