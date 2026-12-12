#pragma once
#include <stdexcept>
#include <vector>
#include "corpus.hpp"
namespace bench {
struct Dataset { const char* name; std::vector<dama::Position> positions; };
std::vector<Dataset> datasets() {
    std::vector<Dataset> ds{{"opening_quiet", {}}, {"middle_mixed", {}}, {"kings_capture", {}}};
    corpus::Rng rng;
    dama::SuccessorList list;
    while (ds[0].positions.size() < 2048 || ds[1].positions.size() < 2048) {
        auto p = dama::initial_position();
        for (int ply = 0; ply < 100; ++ply) {
            const auto material = std::popcount(p.white | p.black);
            if (ply < 16 && !dama::has_capture(p) && ds[0].positions.size() < 2048)
                ds[0].positions.push_back(p);
            if (ply >= 16 && material >= 10 && ds[1].positions.size() < 2048)
                ds[1].positions.push_back(p);
            if (!dama::generate_successors(p, list)) break;
            std::sort(list.pos, list.pos + list.size, corpus::less);
            p = list.pos[rng.below(static_cast<unsigned>(list.size))];
        }
    }
    while (ds[2].positions.size() < 2048) {
        const unsigned nw = 1 + rng.below(5), nb = 3 + rng.below(7);
        auto p = corpus::random(rng, nw, nb, 85);
        if (dama::has_capture(p)) ds[2].positions.push_back(p);
    }
    // Include long chains, return to origin, and tied capture paths explicitly.
    const char* stress[]{"W:WK30:B10,K12,K18,20,K26,K27", "W:WK27:B1,14,15,22,K23",
                         "W:WK22:B4,10,11,18,19,26"};
    for (unsigned i = 0; i < ds[2].positions.size(); i += 8)
        if (!dama::parse_fen(stress[(i / 8) % 3], ds[2].positions[i])) throw std::runtime_error("corpus FEN");
    return ds;
}
}
