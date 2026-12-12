// Composition of the units of a slice (docs/SCANSIONE.md 5.2, 1.7), the
// report of a mirrored slice, and the text of a unit report. Trusted: this
// is where "the units together are the whole slice" is checked.
//
// Why a composed report is the report of a monolithic run (SCANSIONE 5.2):
//   * the units tile [0, size) of the MenKings index exactly (checked here),
//     and each unit enumerated every index of its range once and checked that
//     the index computed from the position equals the counter: together the
//     enumerated placements are all the placements of the slice, once each;
//   * every counter of the report is a sum over positions (or leaves) of a
//     quantity that depends only on the position: it does not depend on how
//     the positions are split or in which order the units finish;
//   * the example lines are the `samples` first in the order of a monolithic
//     run (Sample::operator<: own index * 2 + side, then White's line before
//     Black's, then text); the first of a union are among the first of each
//     part, so keeping the first of each unit and then the first of all is exact;
//   * the checks of SCANSIONE 4.2-4.3 (index errors, counts) are made on the
//     totals, as the monolithic run makes them at the end.
#include "dama_verify/scan_fast.hpp"

#include <algorithm>
#include <cstdio>
#include <sstream>

namespace dv::scan::fast {

namespace {

void add_stats(ExpansionStats& a, const ExpansionStats& b) {
    a.expansions += b.expansions;
    a.nodes += b.nodes;
    a.max_nodes = std::max(a.max_nodes, b.max_nodes);
    a.draw_nodes += b.draw_nodes;
    a.uncovered_nodes += b.uncovered_nodes;
}

// The k first lines (Sample::operator<), printed in the order of the report: (key, text).
std::vector<std::string> texts(std::vector<Sample> all, int k) {
    std::sort(all.begin(), all.end());
    if (static_cast<int>(all.size()) > k) all.resize(static_cast<std::size_t>(std::max(0, k)));
    std::sort(all.begin(), all.end(), [](const Sample& a, const Sample& b) { return a.key != b.key ? a.key < b.key : a.text < b.text; });
    std::vector<std::string> out;
    for (const Sample& s : all) out.push_back(s.text);
    return out;
}

// SCANSIONE 4.2, 4.3 on the totals, as at the end of a monolithic run: with an
// index error or a wrong count the slice is FALLITA and the fields of the
// per-leaf checks are reported empty (SCANSIONE 5.1 (c)).
void final_checks(SliceResult& r) {
    std::string phase1;
    if (r.rank_errors != 0) phase1 = "indice proprio incoerente con l'enumerazione";
    else if (r.positions[0] != r.expected[0] || r.positions[1] != r.expected[1])
        phase1 = "conteggio delle posizioni diverso dalla dimensione della fetta del database";
    if (r.failure.empty() && !phase1.empty()) {
        r.failure = phase1;
        for (int x = 0; x < 2; ++x) r.label_nl[x] = r.violations[x] = r.violations_alt[x] = 0;
        r.mismatches = r.mismatches_alt = 0;
        r.exp = r.exp_alt = ExpansionStats{};
        r.sample_violations.clear();
        r.sample_mismatches.clear();
        r.sample_mismatches_alt.clear();
    }
    r.complete = r.failure.empty();
}

}  // namespace

bool compose_units(std::vector<UnitResult> units, SliceResult& out, SliceResult* mirrored, std::string& why) {
    if (units.empty()) {
        why = "nessuna unita'";
        return false;
    }
    std::sort(units.begin(), units.end(), [](const UnitResult& a, const UnitResult& b) { return a.lo < b.lo; });
    const Material m = units[0].material;
    const Mode mode = units[0].mode;
    const int k = units[0].samples;
    std::uint64_t size = 0;
    try {
        size = MenKings(m).size();
    } catch (const std::exception& e) {
        why = e.what();
        return false;
    }
    const bool self = m.wm == m.bm && m.wk == m.bk;
    if ((mode == Mode::Meta && !self) || (mode == Mode::Coppia && (self || mirrored == nullptr))) {
        why = "modo non adatto alla fetta";
        return false;
    }
    std::uint64_t at = 0;
    for (const UnitResult& u : units) {
        if (!(u.material == m) || u.mode != mode || u.samples != k || k < 0) {
            why = "unita' di fette, modi o numeri di esempi diversi";
            return false;
        }
        if (u.lo != at || u.hi <= u.lo || u.hi > size) {
            why = "le unita' non coprono l'intervallo [0, " + std::to_string(size) + ") esattamente (buco o sovrapposizione a " +
                  std::to_string(std::min(u.lo, at)) + ")";
            return false;
        }
        at = u.hi;
        for (const auto* v : {&u.sv, &u.sm, &u.sa, &u.sr, &u.sv2, &u.sm2}) {
            if (static_cast<int>(v->size()) > k) {
                why = "troppe righe di esempio in un'unita'";
                return false;
            }
            for (const Sample& s : *v) {
                if (s.key >= 2 * size) {
                    why = "chiave di un esempio fuori dalla fetta";
                    return false;
                }
            }
        }
        if (mode == Mode::Meta && (u.r.positions[1] != 0 || u.r.leaves[1] != 0 || u.r.no_moves[1] != 0)) {
            why = "unita' del modo meta con posizioni del Nero al tratto";
            return false;
        }
        if (mode == Mode::Piena && (!u.sv2.empty() || !u.sm2.empty())) {
            why = "esempi speculari in un'unita' del modo pieno";
            return false;
        }
        if (mode != Mode::Piena && (u.r.mismatches_alt != 0 || u.r.r4_differs != 0 || u.r.violations_alt[0] != 0 ||
                                    u.r.violations_alt[1] != 0 || !u.sa.empty() || !u.sr.empty())) {
            why = "diagnostico R4 alternativo in un modo simmetrico";
            return false;
        }
    }
    if (at != size) {
        why = "le unita' finiscono a " + std::to_string(at) + " invece che a " + std::to_string(size);
        return false;
    }

    SliceResult r;
    r.material = m;
    r.placements = size;
    expected_sizes(m, r.expected);
    r.threads = 1;
    std::vector<Sample> sv, sm, sa, sr, sv2, sm2;
    for (const UnitResult& u : units) {
        const SliceResult& x = u.r;
        if (r.failure.empty() && !x.failure.empty()) r.failure = x.failure;  // the first failed unit
        r.threads = std::max(r.threads, x.threads);
        r.seconds += x.seconds;
        r.invalid_placements += x.invalid_placements;
        r.rank_errors += x.rank_errors;
        r.r4_differs += x.r4_differs;
        r.mismatches += x.mismatches;
        r.mismatches_alt += x.mismatches_alt;
        for (int s = 0; s < 2; ++s) {
            r.positions[s] += x.positions[s];
            r.no_moves[s] += x.no_moves[s];
            r.leaves[s] += x.leaves[s];
            for (int c = 0; c < kReasons; ++c) r.excluded[s][c] += x.excluded[s][c];
            for (int v = 0; v < 3; ++v) r.values[s][v] += x.values[s][v];
            r.label_nl[s] += x.label_nl[s];
            r.violations[s] += x.violations[s];
            r.violations_alt[s] += x.violations_alt[s];
        }
        add_stats(r.exp, x.exp);
        add_stats(r.exp_alt, x.exp_alt);
        sv.insert(sv.end(), u.sv.begin(), u.sv.end());
        sm.insert(sm.end(), u.sm.begin(), u.sm.end());
        sa.insert(sa.end(), u.sa.begin(), u.sa.end());
        sr.insert(sr.end(), u.sr.begin(), u.sr.end());
        sv2.insert(sv2.end(), u.sv2.begin(), u.sv2.end());
        sm2.insert(sm2.end(), u.sm2.begin(), u.sm2.end());
    }
    if (mode == Mode::Meta) {
        // SCANSIONE 1.7, lemma 3 (b): the Black-to-move half is the mirror image of
        // the White-to-move half. Per position: the same kind, reason and value;
        // "X does not lose" and the violations of X become those of the other
        // player; the same mismatches. (The example lines of both halves are
        // already in the lists: the units keep each event and its mirror image.)
        r.positions[1] = r.positions[0];
        r.no_moves[1] = r.no_moves[0];
        r.leaves[1] = r.leaves[0];
        for (int c = 0; c < kReasons; ++c) r.excluded[1][c] = r.excluded[0][c];
        for (int v = 0; v < 3; ++v) r.values[1][v] = r.values[0][v];
        const std::uint64_t lab = r.label_nl[0] + r.label_nl[1], vio = r.violations[0] + r.violations[1];
        r.label_nl[0] = r.label_nl[1] = lab;
        r.violations[0] = r.violations[1] = vio;
        r.mismatches *= 2;
        r.rank_errors *= 2;  // the checks of the Black-to-move positions are those of their mirror images
        r.origin = "derivata_meta B";
    }
    r.sample_violations = texts(sv, k);
    r.sample_mismatches = texts(sm, k);
    r.sample_mismatches_alt = texts(sa, k);
    r.sample_r4 = texts(sr, k);
    final_checks(r);
    out = r;
    if (mode == Mode::Coppia) *mirrored = mirror_result(r, texts(sv2, k), texts(sm2, k));
    return true;
}

SliceResult mirror_result(const SliceResult& r, const std::vector<std::string>& sv2, const std::vector<std::string>& sm2) {
    // SCANSIONE 1.7, lemma 3 (a): T maps the positions of M with side s to move
    // onto those of M' with side 1 - s, and leaves kind, reason and value
    // unchanged; "X does not lose" and the violations of X become those of the
    // other player; the mismatches are the same.
    SliceResult d;
    d.material = mirror_material(r.material);
    d.placements = r.placements;
    d.invalid_placements = r.invalid_placements;
    expected_sizes(d.material, d.expected);
    d.rank_errors = r.rank_errors;
    for (int s = 0; s < 2; ++s) {
        d.positions[s] = r.positions[1 - s];
        d.no_moves[s] = r.no_moves[1 - s];
        d.leaves[s] = r.leaves[1 - s];
        for (int c = 0; c < kReasons; ++c) d.excluded[s][c] = r.excluded[1 - s][c];
        for (int v = 0; v < 3; ++v) d.values[s][v] = r.values[1 - s][v];
        d.label_nl[s] = r.label_nl[1 - s];
        d.violations[s] = r.violations[1 - s];
    }
    d.mismatches = r.mismatches;
    d.exp = r.exp;
    d.sample_violations = sv2;
    d.sample_mismatches = sm2;
    d.seconds = r.seconds;
    d.threads = r.threads;
    d.failure = r.failure;
    final_checks(d);
    return d;
}

// ------------------------------------------------------------ unit reports
namespace {

const char* kKinds[6] = {"violazione", "discordanza_normativa", "discordanza_alternativa", "r4_diversa",
                         "violazione_speculare", "discordanza_speculare"};

bool parse_u64(const std::string& s, std::uint64_t& v) {
    if (s.empty() || s.size() > 20 || s.find_first_not_of("0123456789") != std::string::npos) return false;
    if (s.size() > 1 && s[0] == '0') return false;
    v = 0;
    for (char c : s) {
        const std::uint64_t d = static_cast<std::uint64_t>(c - '0');
        if (v > (UINT64_MAX - d) / 10) return false;
        v = v * 10 + d;
    }
    return true;
}

std::vector<std::string> words(const std::string& s) {
    std::vector<std::string> out;
    std::size_t i = 0;
    while (i <= s.size()) {
        const std::size_t j = s.find(' ', i);
        out.push_back(s.substr(i, j == std::string::npos ? std::string::npos : j - i));
        if (j == std::string::npos) break;
        i = j + 1;
    }
    return out;
}

// "<w0> <n0> <w1> <n1> ..." with the given words, every number strict.
bool pairs(const std::string& s, std::initializer_list<const char*> names, std::uint64_t* v) {
    const std::vector<std::string> w = words(s);
    if (w.size() != 2 * names.size()) return false;
    std::size_t i = 0;
    for (const char* n : names) {
        if (w[2 * i] != n || !parse_u64(w[2 * i + 1], v[i])) return false;
        ++i;
    }
    return true;
}

std::string wb(const std::uint64_t v[2]) { return "W " + std::to_string(v[0]) + " B " + std::to_string(v[1]); }

std::string stats_text(const ExpansionStats& e) {
    return "grafi " + std::to_string(e.expansions) + " nodi " + std::to_string(e.nodes) + " max " + std::to_string(e.max_nodes) +
           " patte " + std::to_string(e.draw_nodes) + " non_coperti " + std::to_string(e.uncovered_nodes);
}

}  // namespace

std::string format_unit(const UnitResult& u, const ReportIdentity& id, const std::string& plan, std::uint64_t index,
                        std::uint64_t units) {
    const SliceResult& r = u.r;
    std::ostringstream o;
    char secs[64];
    std::snprintf(secs, sizeof secs, "%.3f", r.seconds);
    o << "SCANSIONE-UNITA 1\n";
    o << "strumento " << id.tool << '\n';
    o << "eseguibile " << id.executable << '\n';
    o << "regole " << id.rules << '\n';
    o << "database " << id.db << '\n';
    o << "database_ridotto " << id.db_restricted << '\n';
    o << "fetta " << u.material.name() << " pezzi " << u.material.pieces() << '\n';
    o << "modo " << mode_name(u.mode) << '\n';
    o << "piano " << plan << '\n';
    o << "unita " << index << " di " << units << '\n';
    o << "intervallo " << u.lo << ' ' << u.hi << '\n';
    o << "esempi " << u.samples << '\n';
    o << "stato " << (r.failure.empty() ? "COMPLETA" : "FALLITA " + r.failure) << '\n';
    o << "thread " << r.threads << '\n';
    o << "secondi " << secs << '\n';
    o << "collocazioni_non_valide " << r.invalid_placements << '\n';
    o << "posizioni " << wb(r.positions) << '\n';
    o << "errori_indice " << r.rank_errors << '\n';
    o << "senza_mosse " << wb(r.no_moves) << '\n';
    o << "foglie " << wb(r.leaves) << '\n';
    for (int c = 1; c < kReasons; ++c) {
        const std::uint64_t v[2] = {r.excluded[0][c], r.excluded[1][c]};
        o << "escluse_" << reason_name(static_cast<Reason>(c)) << ' ' << wb(v) << '\n';
    }
    for (int s = 0; s < 2; ++s) {
        o << "valori_" << (s == 0 ? 'W' : 'B') << " V " << r.values[s][0] << " P " << r.values[s][1] << " S " << r.values[s][2] << '\n';
    }
    o << "etichette_non_perde " << wb(r.label_nl) << '\n';
    o << "violazioni " << wb(r.violations) << '\n';
    o << "discordanze_normativa " << r.mismatches << '\n';
    o << "discordanze_alternativa " << r.mismatches_alt << '\n';
    o << "violazioni_alternativa " << wb(r.violations_alt) << '\n';
    o << "mosse_diverse_r4 " << r.r4_differs << '\n';
    o << "espansioni_normativa " << stats_text(r.exp) << '\n';
    o << "espansioni_alternativa " << stats_text(r.exp_alt) << '\n';
    const std::vector<Sample>* lists[6] = {&u.sv, &u.sm, &u.sa, &u.sr, &u.sv2, &u.sm2};
    for (int t = 0; t < 6; ++t) {
        for (const Sample& s : *lists[t]) o << "esempio " << kKinds[t] << ' ' << s.key << ' ' << s.text << '\n';
    }
    const std::string body = o.str();
    return body + "impronta " + to_hex(sha256(body)) + '\n';
}

bool parse_unit(const std::string& text, UnitResult& u, ReportIdentity& id, std::string& plan, std::uint64_t& index,
                std::uint64_t& units, std::string& why) {
    u = UnitResult{};
    id = ReportIdentity{};
    // The final hash line covers every byte before it.
    const std::size_t h = text.rfind("impronta ");
    if (h == std::string::npos || h == 0 || text[h - 1] != '\n' || text.back() != '\n' ||
        text.substr(h + 9, text.size() - h - 10) != to_hex(sha256(text.substr(0, h)))) {
        why = "impronta mancante o errata";
        return false;
    }
    std::vector<std::string> lines;
    {
        std::istringstream in(text.substr(0, h));
        for (std::string l; std::getline(in, l);) lines.push_back(l);
    }
    std::size_t i = 0;
    // The next line must be "<key> <rest>"; returns rest.
    auto field = [&](const char* key, std::string& rest) {
        const std::string k = std::string(key) + " ";
        if (i >= lines.size() || lines[i].compare(0, k.size(), k) != 0) {
            why = std::string("manca il campo ") + key;
            return false;
        }
        rest = lines[i++].substr(k.size());
        return true;
    };
    std::string s;
    std::uint64_t v[3], w[5];
    if (lines.empty() || lines[0] != "SCANSIONE-UNITA 1") {
        why = "intestazione sconosciuta";
        return false;
    }
    i = 1;
    if (!field("strumento", id.tool) || !field("eseguibile", id.executable) || !field("regole", id.rules) ||
        !field("database", id.db) || !field("database_ridotto", id.db_restricted))
        return false;
    // fetta <wmwkbmbk> pezzi <n>
    if (!field("fetta", s)) return false;
    {
        const std::vector<std::string> f = words(s);
        if (f.size() != 3 || f[0].size() != 4 || f[0].find_first_not_of("012345") != std::string::npos || f[1] != "pezzi") {
            why = "campo fetta non valido";
            return false;
        }
        u.material = Material{f[0][0] - '0', f[0][1] - '0', f[0][2] - '0', f[0][3] - '0'};
        if (f[2] != std::to_string(u.material.pieces())) {
            why = "campo fetta non valido";
            return false;
        }
        u.r.material = u.material;
    }
    if (!field("modo", s)) return false;
    if (!parse_mode(s, u.mode)) {
        why = "modo sconosciuto";
        return false;
    }
    if (!field("piano", plan)) return false;
    if (!field("unita", s)) return false;
    {
        const std::vector<std::string> f = words(s);
        if (f.size() != 3 || !parse_u64(f[0], index) || f[1] != "di" || !parse_u64(f[2], units) || index >= units) {
            why = "campo unita non valido";
            return false;
        }
    }
    if (!field("intervallo", s)) return false;
    {
        const std::vector<std::string> f = words(s);
        if (f.size() != 2 || !parse_u64(f[0], u.lo) || !parse_u64(f[1], u.hi)) {
            why = "campo intervallo non valido";
            return false;
        }
    }
    if (!field("esempi", s) || !parse_u64(s, v[0]) || v[0] > 100000) {
        why = "campo esempi non valido";
        return false;
    }
    u.samples = static_cast<int>(v[0]);
    if (!field("stato", s)) return false;
    if (s != "COMPLETA") {
        if (s.rfind("FALLITA ", 0) != 0 || s.size() == 8) {
            why = "campo stato non valido";
            return false;
        }
        u.r.failure = s.substr(8);
    }
    if (!field("thread", s) || !parse_u64(s, v[0]) || v[0] < 1 || v[0] > 4096) {
        why = "campo thread non valido";
        return false;
    }
    u.r.threads = static_cast<int>(v[0]);
    if (!field("secondi", s) || s.empty() || s.find_first_not_of("0123456789.") != std::string::npos) {
        why = "campo secondi non valido";
        return false;
    }
    u.r.seconds = std::stod(s);
    SliceResult& r = u.r;
    auto one = [&](const char* key, std::uint64_t& out) {
        if (!field(key, s)) return false;
        if (!parse_u64(s, out)) {
            why = std::string("campo ") + key + " non valido";
            return false;
        }
        return true;
    };
    auto two = [&](const std::string& key, std::uint64_t out[2]) {
        if (!field(key.c_str(), s)) return false;
        if (!pairs(s, {"W", "B"}, out)) {
            why = "campo " + key + " non valido";
            return false;
        }
        return true;
    };
    if (!one("collocazioni_non_valide", r.invalid_placements) || !two("posizioni", r.positions) ||
        !one("errori_indice", r.rank_errors) || !two("senza_mosse", r.no_moves) || !two("foglie", r.leaves))
        return false;
    for (int c = 1; c < kReasons; ++c) {
        std::uint64_t x[2];
        if (!two(std::string("escluse_") + reason_name(static_cast<Reason>(c)), x)) return false;
        r.excluded[0][c] = x[0];
        r.excluded[1][c] = x[1];
    }
    for (int side = 0; side < 2; ++side) {
        const char* key = side == 0 ? "valori_W" : "valori_B";
        if (!field(key, s) || !pairs(s, {"V", "P", "S"}, v)) {
            why = std::string("campo ") + key + " non valido";
            return false;
        }
        for (int c = 0; c < 3; ++c) r.values[side][c] = v[c];
    }
    if (!two("etichette_non_perde", r.label_nl) || !two("violazioni", r.violations) ||
        !one("discordanze_normativa", r.mismatches) || !one("discordanze_alternativa", r.mismatches_alt) ||
        !two("violazioni_alternativa", r.violations_alt) || !one("mosse_diverse_r4", r.r4_differs))
        return false;
    for (ExpansionStats* e : {&r.exp, &r.exp_alt}) {
        const char* key = e == &r.exp ? "espansioni_normativa" : "espansioni_alternativa";
        if (!field(key, s) || !pairs(s, {"grafi", "nodi", "max", "patte", "non_coperti"}, w)) {
            why = std::string("campo ") + key + " non valido";
            return false;
        }
        *e = ExpansionStats{w[0], w[1], w[2], w[3], w[4]};
    }
    std::vector<Sample>* lists[6] = {&u.sv, &u.sm, &u.sa, &u.sr, &u.sv2, &u.sm2};
    for (; i < lines.size(); ++i) {
        const std::vector<std::string> f = words(lines[i]);
        int t = -1;
        for (int c = 0; c < 6; ++c) {
            if (f.size() >= 4 && f[1] == kKinds[c]) t = c;
        }
        Sample smp;
        if (f.size() < 4 || f[0] != "esempio" || t < 0 || !parse_u64(f[2], smp.key)) {
            why = "riga inattesa: " + lines[i];
            return false;
        }
        smp.text = lines[i].substr(f[0].size() + f[1].size() + f[2].size() + 3);
        lists[t]->push_back(smp);
    }
    for (auto* l : lists) {
        if (static_cast<int>(l->size()) > u.samples || !std::is_sorted(l->begin(), l->end())) {
            why = "righe di esempio in eccesso o fuori ordine";
            return false;
        }
    }
    return true;
}

}  // namespace dv::scan::fast
