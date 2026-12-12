#include "egdb/egdb.hpp"
#include "internal.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <array>
#include <algorithm>
#include <atomic>
#include <mutex>
#include <thread>
#include <sstream>

// Exhaustive comparison of every newly flattened value with the PLAIN
// trusted Database::lookup. A cursor supplies positions incrementally, not
// through a second decoder or through egdb_raw's accelerated reader.
void verify_men(const egdb::Database& fast, const egdb_raw::Database& raw, int threads) {
    for (const auto& d : fast.impl().slices) {
        if (d.m.bk || d.m.wk || d.m.bm + d.m.wm <= 5) continue;
        for (auto color : {egdb_raw::Color::Black, egdb_raw::Color::White}) {
            if (!fast.stored(d.m, color)) continue;
            const auto start = std::chrono::steady_clock::now();
            std::atomic<std::uint64_t> next{0}, count{0};
            std::exception_ptr error;
            std::mutex mutex;
            auto work = [&] {
                try {
                    for (;;) {
                        constexpr std::uint64_t chunk = 1048576;
                        const auto begin = next.fetch_add(chunk);
                        if (begin >= d.size) break;
                        egdb::Cursor cursor(fast, d.m, color, begin, std::min(begin + chunk, d.size));
                        while (cursor.next()) {
                            if (cursor.value() != egdb::from_raw(raw.lookup(cursor.raw_position())))
                                throw std::runtime_error("men mismatch material " + std::to_string(d.m.bm) + "0" +
                                    std::to_string(d.m.wm) + "0 color " + std::to_string(static_cast<int>(color)) +
                                    " index " + std::to_string(cursor.index()));
                        }
                        count.fetch_add(std::min(chunk, d.size - begin));
                    }
                } catch (...) { std::lock_guard lock(mutex); if (!error) error = std::current_exception(); }
            };
            std::vector<std::thread> pool;
            for (int t = 1; t < threads; ++t) pool.emplace_back(work);
            work();
            for (auto& t : pool) t.join();
            if (error) std::rethrow_exception(error);
            if (count != d.size) throw std::runtime_error("incomplete exhaustive men check");
            std::cout << "exhaustive " << d.m.bm << '0' << d.m.wm << '0' << " color " << static_cast<int>(color)
                << " positions " << count << " seconds " << std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count()
                << " mismatches 0" << std::endl;
        }
    }
}

int main(int argc, char** argv) {
    if (argc < 3 || argc > 6) {
        std::cerr << "usage: egdb_index DB OUTPUT [THREADS [TARGET_CODES [men]]]\n";
        return 2;
    }
    try {
        const auto t = std::chrono::steady_clock::now();
        auto raw = egdb_raw::Database::open(argv[1]);
        std::cout << "manifest " << raw->manifest().sha256_hex << std::endl;
        if (std::string(argv[2]) == "--inventory") {
            auto db = egdb::Database::open(argv[1]);
            struct Totals { std::uint64_t positions=0, compressed_positions=0, bytes=0, blocks=0; };
            std::array<Totals, 11> totals{};
            const auto& d = db->impl();
            for (const auto& slice : d.slices) {
                const int pieces = slice.m.bm + slice.m.bk + slice.m.wm + slice.m.wk;
                for (int color = 0; color < 2; ++color) {
                    if (slice.sub[color] < 0) continue;
                    totals[pieces].positions += slice.size;
                    for (std::uint64_t k = 0; k < ((slice.size + (1ull<<31) - 1) >> 31); ++k) {
                        const auto& s = d.subs[slice.sub[color] + k];
                        if (s.kind == egdb::detail::kSingle) continue;
                        totals[pieces].compressed_positions += s.positions;
                        totals[pieces].bytes += s.stream_end - s.stream_begin;
                        totals[pieces].blocks += s.nblocks;
                    }
                }
            }
            std::cout << "pieces\tstored_positions\tcompressed_positions\tcompressed_bytes\tblocks\tflat_2bit_bytes\n";
            for (int n = 2; n <= 10; ++n) {
                auto a = totals[n];
                std::cout << n << '\t' << a.positions << '\t' << a.compressed_positions << '\t' << a.bytes << '\t'
                    << a.blocks << '\t' << (a.compressed_positions+3)/4 << '\n';
            }
            return 0;
        }
        // Identity in the manifest is the expected identity. Check actual bytes
        // once when building, rather than charging every worker for a CRC pass.
        const auto crc_start = std::chrono::steady_clock::now();
        if (!raw->verify_crc().ok) throw std::runtime_error("source CRC mismatch");
        std::cout << "crc_seconds " << std::chrono::duration<double>(std::chrono::steady_clock::now() - crc_start).count() << std::endl;
        const int threads = argc > 3 ? std::stoi(argv[3]) : 1;
        if (threads < 1) throw std::invalid_argument("threads must be positive");
        egdb::Options options;
        if (argc == 6) {
            if (std::string(argv[5]) != "men") throw std::invalid_argument("expected men");
            options.flat_men_only = true;
        }
        auto db = egdb::Database::open(argv[1], options);
        const auto memory = db->memory();
        std::cout << "source_open_seconds " << memory.open_seconds << " data_bytes " << memory.mapped_data
            << " index_bytes " << memory.index_bytes << " checkpoint_bytes " << memory.checkpoint_bytes
            << " flat_bytes " << memory.flat_bytes << std::endl;
        if (options.flat_men_only) verify_men(*db, *raw, threads);
        const auto checkpoint_start = std::chrono::steady_clock::now();
        db->prebuild_checkpoints(threads);
        std::cout << "checkpoint_seconds " << std::chrono::duration<double>(std::chrono::steady_clock::now() - checkpoint_start).count() << std::endl;
        std::vector<int> targets;
        std::istringstream list(argc > 4 ? argv[4] : "32");
        std::string item;
        while (std::getline(list, item, ',')) {
            std::size_t used = 0;
            const int value = std::stoi(item, &used);
            if (used != item.size() || value < 0 || value > 4096) throw std::invalid_argument("bad target list");
            targets.push_back(value);
        }
        if (targets.empty()) throw std::invalid_argument("empty target list");
        for (int target : targets) {
            const std::string output = std::string(argv[2]) + (targets.size() == 1 ? "" : "-" + std::to_string(target));
            const auto index_start = std::chrono::steady_clock::now();
            db->build_accelerator(output, threads, target);
            std::cout << "directory_write_seconds " << std::chrono::duration<double>(std::chrono::steady_clock::now() - index_start).count()
                << " target " << target << " output " << output << std::endl;
            std::ofstream manifest(output + ".manifest");
            manifest << raw->manifest().sha256_hex << '\n' << raw->manifest().text;
            manifest.close();
            if (!manifest) throw std::runtime_error("cannot write source manifest");
        }
        std::cout << "build_seconds " << std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count() << std::endl;
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
