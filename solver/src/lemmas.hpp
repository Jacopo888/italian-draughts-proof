// lemmas.hpp - lemma file of RISOLUTORE 2.5.
#pragma once

#include "instance.hpp"

#include <optional>
#include <unordered_map>

namespace solver {

struct Lemma {
    bool np = true;   // NON_PERDE (true) or PERDE (false)
    int goal = W;     // goal of the lemma
    Key node;
    std::string cert_hash;  // 64 hex
    bool cert_np = true;    // type of C
    int cert_goal = W;      // goal of C
    std::string cert_root;  // root of C as written
};

// How a lemma acts in a job for G_X (table of 2.5).
enum class LemmaUse : std::uint8_t { None, Proves, RefutesX };

class Lemmas {
public:
    void load(const std::string& text, const Instance& inst);  // throws UsageError
    // The lemma usable for node k in a job for G_x (first usable in file order).
    const Lemma* usable(const Key& k, int x, LemmaUse& use) const;
    bool empty() const { return list_.empty(); }
    const std::string& file_hash() const { return hash_; }

private:
    std::vector<Lemma> list_;
    std::unordered_multimap<Key, std::size_t, KeyHash> by_node_;
    std::string hash_ = "-";
};

}  // namespace solver
