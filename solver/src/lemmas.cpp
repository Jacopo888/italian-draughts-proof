#include "lemmas.hpp"

namespace solver {

void Lemmas::load(const std::string& text, const Instance& inst) {
    hash_ = sha256_hex(normalize_crlf(text));
    auto lines = split_lines(text);
    if (lines.empty() || lines[0].tok != std::vector<std::string>{"LEMMI", "1"})
        throw UsageError("file dei lemmi: atteso 'LEMMI 1'");
    bool ended = false;
    for (std::size_t i = 1; i < lines.size(); ++i) {
        const auto& t = lines[i].tok;
        auto bad = [&](const std::string& why) {
            throw UsageError("file dei lemmi, riga " + std::to_string(lines[i].number) + ": " + why);
        };
        if (ended) bad("testo dopo 'fine'");
        if (t.size() == 1 && t[0] == "fine") {
            ended = true;
            continue;
        }
        // lemma <NON_PERDE|PERDE> <W|B> <nodo> sha256:<hex> <tipo C> <obiettivo C> <radice C>
        if (t.size() != 8 || t[0] != "lemma") bad("riga lemma");
        Lemma l;
        if (t[1] != "NON_PERDE" && t[1] != "PERDE") bad("tipo");
        l.np = t[1] == "NON_PERDE";
        if (t[2] != "W" && t[2] != "B") bad("obiettivo");
        l.goal = t[2] == "W" ? W : B;
        if (!inst.parse(t[3], l.node, true)) bad("nodo non valido o non canonico: " + t[3]);
        if (t[4].rfind("sha256:", 0) != 0) bad("impronta");
        l.cert_hash = t[4].substr(7);
        std::uint8_t tmp[32];
        if (!from_hex(l.cert_hash, tmp, 32)) bad("impronta");
        if (t[5] != "NON_PERDE" && t[5] != "PERDE") bad("tipo del certificato");
        l.cert_np = t[5] == "NON_PERDE";
        if (t[6] != "W" && t[6] != "B") bad("obiettivo del certificato");
        l.cert_goal = t[6] == "W" ? W : B;
        Key root;
        if (!inst.parse(t[7], root, true)) bad("radice del certificato");
        l.cert_root = t[7];
        // A lemma is (type, goal, node) proved by C: C must have the same type and
        // goal, or (lemma NON_PERDE for G_X) be PERDE for G_Y (CERTIFICATE_SPEC 4.2).
        const bool same = l.cert_np == l.np && l.cert_goal == l.goal;
        const bool via_win = l.np && !l.cert_np && l.cert_goal != l.goal;
        if (!same && !via_win) bad("tipo/obiettivo del lemma incompatibili con quelli del certificato");
        by_node_.emplace(l.node, list_.size());
        list_.push_back(l);
    }
    if (!ended) throw UsageError("file dei lemmi: manca 'fine'");
}

const Lemma* Lemmas::usable(const Key& k, int x, LemmaUse& use) const {
    use = LemmaUse::None;
    if (list_.empty()) return nullptr;
    auto range = by_node_.equal_range(k);
    const Lemma* best = nullptr;
    std::size_t best_idx = SIZE_MAX;
    for (auto it = range.first; it != range.second; ++it) {
        const Lemma& l = list_[it->second];
        LemmaUse u = LemmaUse::None;
        // The effect follows the certificate C that the exit will cite (2.5, 4.2).
        if (l.cert_np && l.cert_goal == x) u = LemmaUse::Proves;            // NON_PERDE for G_X
        else if (!l.cert_np && l.cert_goal != x) u = LemmaUse::Proves;      // PERDE for G_Y
        else if (!l.cert_np && l.cert_goal == x) u = LemmaUse::RefutesX;    // PERDE for G_X
        if (u != LemmaUse::None && it->second < best_idx) {
            best = &l;
            best_idx = it->second;
            use = u;
        }
    }
    return best;
}

}  // namespace solver
