// Book hints as untrusted guidance (docs/worklog/BOOK_AS_GUIDE.md; libro_guida.hpp).
#include "libro_guida.hpp"

#include "search.hpp"  // read_bounded_regular_file

#include <bit>
#include <climits>

namespace solver {

namespace {
constexpr std::int32_t VUOTO = INT32_MIN;
constexpr u64 LIBRO_MAX_BYTES = u64(256) << 20;
inline u64 mul_sat(u64 a, u64 b) {
    __extension__ typedef unsigned __int128 u128;
    const u128 r = u128(a) * b;
    return r >= MAXF ? MAXF : u64(r);
}
}  // namespace

bool LibroGuida::trova(const Key& k, std::int32_t& v) const {
    if (voci == 0 || std::popcount(k.white | k.black) < min_pezzi) return false;
    const u64 h = key_hash(k);
    u64 i = h & maschera;
    if (!(filtro[i >> 6] >> (i & 63) & 1)) return false;
    for (;; i = (i + 1) & maschera) {
        if (valori[i] == VUOTO) return false;
        if (chiavi[i] == k) {
            v = valori[i];
            return true;
        }
    }
}

std::pair<u64, u64> LibroGuida::applica(const Key& k, int goal, u64 p, u64 q) const {
    std::int32_t v = 0;
    if (!trova(k, v)) return {p, q};
    const std::int64_t s = goal == B ? v : -std::int64_t(v);
    const u64 m = u64(s < 0 ? -s : s);
    const u64 liv = std::min<u64>(livelli, m / passo);
    if (liv == 0) return {p, q};
    u64 f = 1;
    for (u64 j = 0; j < liv; ++j) f = mul_sat(f, fattore);
    if (s > 0) q = mul_sat(q, f);
    else p = mul_sat(p, f);
    return {p, q};
}

std::shared_ptr<const LibroGuida> load_libro_guida(const std::string& path, const Instance& inst) {
    std::string bytes;
    try {
        bytes = read_bounded_regular_file(path, LIBRO_MAX_BYTES);
    } catch (const std::exception&) {
        throw UsageError("--libro-suggerimenti " + path + ": non leggibile, non regolare o oltre 256 MiB");
    }
    if (inst.abstract()) throw UsageError("--libro-suggerimenti solo con l'istanza dama");
    auto g = std::make_shared<LibroGuida>();
    g->hash = sha256_hex(normalize_crlf(bytes));
    const auto lines = split_lines(bytes);
    auto bad = [&](const TextLine& l, const std::string& why) {
        throw UsageError("--libro-suggerimenti " + path + ", riga " + std::to_string(l.number) + ": " + why);
    };
    if (lines.empty() || lines[0].tok != std::vector<std::string>{"SUGGERIMENTI", "1"})
        throw UsageError("--libro-suggerimenti " + path + ": atteso 'SUGGERIMENTI 1'");
    std::vector<std::pair<Key, std::int32_t>> voci;
    bool ended = false;
    for (std::size_t li = 1; li < lines.size(); ++li) {
        const auto& l = lines[li];
        if (ended) bad(l, "testo dopo 'fine'");
        const std::string& t = l.tok[0];
        if (t == "fine") {
            if (l.tok.size() != 1) bad(l, "testo dopo 'fine'");
            ended = true;
        } else if (t == "pos") {
            if (l.tok.size() != 3 && l.tok.size() != 4) bad(l, "atteso 'pos <FEN> <valore> [<pezzi>]'");
            Key k;
            if (!inst.parse(l.tok[1], k, true)) bad(l, "FEN non valido");
            std::size_t n = 0;
            long long v = 0;
            try { v = std::stoll(l.tok[2], &n); } catch (...) { bad(l, "valore non valido"); }
            if (n != l.tok[2].size() || v < -100000 || v > 100000) bad(l, "valore non valido");
            if (l.tok.size() == 4) {
                long long pieces = -1;
                try { pieces = std::stoll(l.tok[3], &n); } catch (...) { bad(l, "pezzi non validi"); }
                if (n != l.tok[3].size() || pieces < 0 || pieces > 32) bad(l, "pezzi non validi");
            }
            voci.push_back({k, std::int32_t(v)});
        } else if (t != "fonte" && t != "valore" && t != "pezzi") {
            bad(l, "riga sconosciuta: " + t);
        }
    }
    if (!ended) throw UsageError("--libro-suggerimenti " + path + ": manca 'fine'");
    u64 cap = 64;
    while (cap < 2 * voci.size() + 2) cap *= 2;
    g->chiavi.assign(cap, Key{});
    g->valori.assign(cap, VUOTO);
    g->filtro.assign((cap + 63) / 64, 0);
    g->maschera = cap - 1;
    for (const auto& [k, v] : voci) {
        u64 i = key_hash(k) & g->maschera;
        g->filtro[i >> 6] |= u64(1) << (i & 63);
        while (g->valori[i] != VUOTO && !(g->chiavi[i] == k)) i = (i + 1) & g->maschera;
        if (g->valori[i] != VUOTO) throw UsageError("--libro-suggerimenti " + path + ": posizione ripetuta");
        g->chiavi[i] = k;
        g->valori[i] = v;
        g->min_pezzi = std::min(g->min_pezzi, std::popcount(k.white | k.black));
        ++g->voci;
    }
    return g;
}

}  // namespace solver
