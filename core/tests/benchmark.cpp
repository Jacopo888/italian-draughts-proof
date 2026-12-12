// Single-thread benchmark. Corpus construction, sorting and warmup are untimed.
#include <chrono>
#include <atomic>
#include <ctime>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>
#include "corpus.hpp"

namespace {
using Clock = std::chrono::steady_clock;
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
template<class F>
void measure(const char* dataset, const char* action, int sample, std::uint64_t ops, F fn) {
    const auto cpu0 = std::clock();
    const auto t0 = Clock::now();
    const auto check = fn();
    const double wall = std::chrono::duration<double>(Clock::now() - t0).count();
    const double cpu = double(std::clock() - cpu0) / CLOCKS_PER_SEC;
    std::cout << dataset << '\t' << action << '\t' << sample << '\t' << ops << '\t'
              << wall << '\t' << cpu << '\t' << (cpu > 0 ? ops / cpu : 0) << '\t' << check << '\n' << std::flush;
}
}
int main(int argc, char** argv) {
    try {
        unsigned rounds = 512, repeats = 5, depth = 11;
        std::string only;
        for (int i = 1; i < argc; i += 2) {
            if (i + 1 == argc) throw std::runtime_error("missing option value");
            const std::string arg = argv[i];
            if (arg == "--only") only = argv[i + 1];
            else {
                const auto v = std::stoul(argv[i + 1]);
                if (!v || v > 1000000) throw std::runtime_error("option out of range");
                if (arg == "--rounds") rounds = static_cast<unsigned>(v);
                else if (arg == "--repeats") repeats = static_cast<unsigned>(v);
                else if (arg == "--depth" && v <= 12) depth = static_cast<unsigned>(v);
                else throw std::runtime_error("unknown option / depth > 12");
            }
        }
        if (!only.empty() && only != "perft" && only != "list" && only != "capture" && only != "count" &&
            only != "mobility" && only != "either")
            throw std::runtime_error("--only: perft, list, capture, count, mobility, either");
        const auto ds = datasets();
        std::cout << std::setprecision(9);
        std::cout << "# seed\t7640891576956012809\n";
        for (const auto& d : ds) {
            std::uint64_t hash = 0, caps = 0, successors = 0;
            for (const auto& p : d.positions) {
                hash = hash * 31 + corpus::checksum(p);
                caps += dama::has_capture(p);
                successors += dama::count_successors(p);
            }
            std::cout << "# corpus\t" << d.name << '\t' << d.positions.size() << '\t' << hash << '\t' << caps
                      << '\t' << successors << '\n';
        }
        std::cout << "dataset\taction\tsample\toperations\twall_s\tcpu_s\tops_per_cpu_s\tchecksum\n";
        constexpr std::uint64_t initial_nodes[]{1, 7, 49, 302, 1469, 7361, 36473, 177532, 828783,
                                               3860875, 17761384, 81647058, 367911475};
        for (unsigned rep = 0; rep < repeats; ++rep) {
            if (only.empty() || only == "perft")
                measure("initial", "perft", rep, initial_nodes[depth],
                        [&] { return dama::perft(dama::initial_position(), static_cast<int>(depth)); });
            for (const auto& d : ds) {
                for (const std::string action : {"list", "capture", "count", "mobility", "either"}) {
                    if (!only.empty() && only != action) continue;
                    measure(d.name, action.c_str(), rep, rounds * d.positions.size(), [&] {
                        std::uint64_t check = 0;
                        dama::SuccessorList out;
                        auto sweep = [&](auto fn) {
                            for (unsigned r = 0; r < rounds; ++r) {
                                // Compiler barrier only: LTO must not hoist pure
                                // predicates out of repeated corpus sweeps.
                                std::atomic_signal_fence(std::memory_order_seq_cst);
                                for (const auto& p : d.positions) fn(p);
                            }
                        };
                        if (action == "capture") {
                            sweep([&](const auto& p) { check += dama::has_capture(p); });
                        } else if (action == "count") {
                            sweep([&](const auto& p) { check += dama::count_successors(p); });
                        } else if (action == "mobility") {
                            sweep([&](const auto& p) {
#ifdef DAMA_BENCH_EXTENDED
                                check += dama::has_legal_move(p);
#else
                                check += dama::count_successors(p) != 0;
#endif
                            });
                        } else if (action == "either") {
                            sweep([&](const auto& p) {
#ifdef DAMA_BENCH_EXTENDED
                                check += dama::has_capture_either_side(p);
#else
                                auto q = p;
                                q.side ^= 1u;
                                check += dama::has_capture(p) || dama::has_capture(q);
#endif
                            });
                        } else {
                            sweep([&](const auto& p) {
                                dama::generate_successors(p, out);
                                for (const auto& q : out) check += corpus::checksum(q);
                            });
                        }
                        return check;
                    });
                }
            }
        }
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 2; }
}
