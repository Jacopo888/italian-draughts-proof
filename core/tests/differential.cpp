// Exact successor-set comparison, not hashes. No FEN/IPC in the hot loop.
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <string>
#include "corpus.hpp"
extern "C" int dama_baseline_successors(const void*, void*, bool*);
int main(int argc, char** argv) {
    try {
        if (argc > 3) throw std::runtime_error("usage: core_diff [positions=10000000] [seed]");
        const auto n = argc > 1 ? std::stoull(argv[1]) : 10000000ULL;
        if (!n) throw std::runtime_error("positions must be positive");
        corpus::Rng rng;
        if (argc > 2) rng.state = std::stoull(argv[2]);
        if (!rng.state) throw std::runtime_error("seed must be nonzero");
        const auto seed = rng.state;
        dama::SuccessorList old, now;
        std::uint64_t captures = 0, many_kings = 0, check = 0;
        int largest = 0;
        unsigned total = 2, white = 0;
        for (std::uint64_t i = 0; i < n; ++i) {
            // Cycle through EVERY balance, including empty sides and >12 pieces.
            const auto p = corpus::random(rng, white, total - white, (i % 4) * 33);
            if (++white > total) { white = 0; if (++total > 24) total = 2; }
            bool cap;
            old.size = dama_baseline_successors(&p, old.pos, &cap);
            dama::generate_successors(p, now);
            std::sort(old.pos, old.pos + old.size, corpus::less);
            std::sort(now.pos, now.pos + now.size, corpus::less);
            const bool equal = old.size == now.size && std::equal(old.begin(), old.end(), now.begin());
            auto opposite = p;
            opposite.side ^= 1u;
            if (!equal || cap != dama::has_capture(p) || dama::count_successors(p) != now.size ||
                dama::has_legal_move(p) != (old.size != 0) ||
                dama::has_capture_either_side(p) != (cap || dama::has_capture(opposite)) ||
                std::adjacent_find(now.begin(), now.end()) != now.end()) {
                std::cerr << "MISMATCH seed=" << seed << " index=" << i << " FEN=" << dama::to_fen(p) << '\n';
                for (const auto& q : old) std::cerr << "old\t" << dama::to_fen(q) << '\n';
                for (const auto& q : now) std::cerr << "new\t" << dama::to_fen(q) << '\n';
                return 1;
            }
            captures += cap;
            many_kings += std::popcount(p.kings) * 2 >= std::popcount(p.white | p.black);
            largest = std::max(largest, now.size);
            for (const auto& q : now) check += corpus::checksum(q);
        }
        std::cout << "positions\tseed\tcaptures\tat_least_half_kings\tmax_successors\tchecksum\n"
                  << n << '\t' << seed << '\t' << captures << '\t' << many_kings << '\t' << largest << '\t' << check << '\n';
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 2; }
}
