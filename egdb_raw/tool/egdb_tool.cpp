// egdb_tool -- command line of egdb_raw.
//
//   egdb_tool [--pigra] <command> ...   --pigra: the .idx1 files are read on first use
//                                     (Database::Loading::OnFirstUse; same answers)
//   egdb_tool verifica <dir>         CRC-32 of every file + full decode of every stream
//   egdb_tool valore <dir> <fen>     raw value for the side to move
//   egdb_tool batch <dir>            FENs on stdin, one value per line on stdout
//   egdb_tool manifesto <dir>        manifest text and its SHA-256
//   egdb_tool velocita <dir> [n]     random lookups per second (single thread)
//
// Values: WIN LOSS DRAW UNKNOWN NOT_COVERED NOT_STORED; an invalid FEN gives
// "ERRORE <reason>" (batch continues). The value is the raw stored value: it
// is meaningless for capture positions (README, trust boundary).
// Exit codes: 0 success, 1 verification failed, 2 usage / invalid input /
// database not openable, 3 internal error.
#include "egdb_raw/format.hpp"
#include "fen.hpp"

#include <chrono>
#include <cstdio>
#include <iostream>
#include <random>
#include <string>
#include <vector>

using namespace egdb_raw;

namespace {

int usage() {
    std::cerr << "uso: egdb_tool [--pigra] verifica <cartella>\n"
                 "     egdb_tool [--pigra] valore <cartella> <fen>\n"
                 "     egdb_tool [--pigra] batch <cartella>\n"
                 "     egdb_tool [--pigra] manifesto <cartella>\n"
                 "     egdb_tool [--pigra] velocita <cartella> [numero]\n";
    return 2;
}

int cmd_verifica(const Database& db) {
    std::cout << "cartella " << db.directory() << "\n";
    std::cout << "pezzi caricati fino a " << db.max_pieces_loaded() << ", file " << db.manifest().files.size() << "\n";
    std::cout << "manifesto sha256 " << db.manifest().sha256_hex << "\n";
    const CrcReport crc = db.verify_crc([](const CrcReport::File& f) {
        char b[96];
        std::snprintf(b, sizeof b, "%-18s crc %08x atteso %08x %s", f.name.c_str(), f.actual, f.expected, f.ok ? "OK" : "DIVERSO");
        std::cout << b << "\n" << std::flush;
    });
    std::size_t bad = 0;
    for (const auto& f : crc.files) bad += f.ok ? 0 : 1;
    std::cout << "CRC: " << crc.files.size() - bad << "/" << crc.files.size() << " uguali\n" << std::flush;
    const DecodeReport d = db.verify_decode();
    std::cout << "decodifica: sotto-database compressi " << d.compressed_subdbs << ", a valore unico " << d.single_value_subdbs
              << ", posizioni " << d.positions << ", byte di codice " << d.codes << "\n";
    std::cout << "riempimento finale: " << d.padded_subdbs << " sotto-database, massimo " << d.max_padding << " posizioni\n";
    for (const std::string& e : d.errors) std::cout << "ERRORE " << e << "\n";
    const bool ok = crc.ok && d.ok();
    std::cout << (ok ? "VERIFICA OK" : "VERIFICA FALLITA") << "\n";
    return ok ? 0 : 1;
}

int cmd_velocita(const Database& db, long n) {
    // Random valid positions over every covered slice (uniform over slices, then positions).
    std::mt19937_64 rng(12345);
    std::vector<Material> slices;
    for (int k = 2; k <= db.max_pieces_loaded(); ++k) {
        for (const Material& m : format::normalized_slices(k)) slices.push_back(m);
    }
    std::vector<Position> ps;
    ps.reserve(static_cast<std::size_t>(n));
    while (static_cast<long>(ps.size()) < n) {
        const Material m = slices[rng() % slices.size()];
        Position p;
        std::uint32_t used = 0;
        auto place = [&](int count, std::uint32_t allowed, std::uint32_t& colour, bool king) {
            for (int i = 0; i < count; ++i) {
                int b;
                do b = static_cast<int>(rng() % 32);
                while (((used >> b) & 1u) || !((allowed >> b) & 1u));
                used |= 1u << b;
                colour |= 1u << b;
                if (king) p.kings |= 1u << b;
            }
        };
        place(m.bm, 0x0FFFFFFFu, p.black, false);
        place(m.wm, 0xFFFFFFF0u, p.white, false);
        place(m.bk, 0xFFFFFFFFu, p.black, true);
        place(m.wk, 0xFFFFFFFFu, p.white, true);
        p.to_move = (rng() & 1) ? Color::White : Color::Black;
        ps.push_back(p);
    }
    for (int pass = 0; pass < 2; ++pass) {  // pass 0 warms the page cache
        unsigned long long sum = 0;
        const auto t0 = std::chrono::steady_clock::now();
        for (const Position& p : ps) sum += static_cast<unsigned>(db.lookup(p));
        const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::cout << (pass == 0 ? "primo passaggio (freddo)  " : "secondo passaggio (caldo) ") << n << " ricerche in " << s
                  << " s: " << static_cast<long>(n / s) << " ricerche/s (controllo " << sum << ")\n";
    }
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        // --pigra (first argument): open with Loading::OnFirstUse. Answers, manifest and
        // verification results are the same; a malformed .idx1 is reported when first needed.
        Database::Loading loading = Database::Loading::Eager;
        if (argc > 1 && std::string(argv[1]) == "--pigra") {
            loading = Database::Loading::OnFirstUse;
            --argc;
            ++argv;
        }
        if (argc < 3) return usage();
        const std::string cmd = argv[1];
        if (cmd != "verifica" && cmd != "valore" && cmd != "batch" && cmd != "manifesto" && cmd != "velocita") return usage();
        if ((cmd == "valore") != (argc == 4) && cmd != "velocita") return usage();
        if (cmd == "velocita" && argc > 4) return usage();
        std::unique_ptr<Database> db;
        try {
            db = Database::open(argv[2], 10, loading);
        } catch (const std::exception& e) {
            std::cerr << "errore: database non apribile: " << e.what() << "\n";
            return 2;
        }
        if (cmd == "verifica") return cmd_verifica(*db);
        if (cmd == "manifesto") {
            std::cout << db->manifest().text << "sha256 " << db->manifest().sha256_hex << "\n";
            return 0;
        }
        if (cmd == "velocita") return cmd_velocita(*db, argc == 4 ? std::stol(argv[3]) : 1000000);
        if (cmd == "valore") {
            Position p;
            std::string why;
            if (!fen::parse(argv[3], p, &why)) {
                std::cerr << "errore: FEN non valido: " << why << "\n";
                return 2;
            }
            std::cout << result_name(db->lookup(p)) << "\n";
            return 0;
        }
        // batch
        std::string line;
        while (std::getline(std::cin, line)) {
            Position p;
            std::string why;
            if (!fen::parse(line, p, &why)) {
                std::cout << "ERRORE " << why << "\n";
                continue;
            }
            std::cout << result_name(db->lookup(p)) << "\n";
        }
        std::cout.flush();
        return 0;
    } catch (const std::exception& e) {
        std::cout.flush();
        std::cerr << "errore interno: " << e.what() << "\n";
        return 3;
    }
}
