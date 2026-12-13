// dama_solver - baseline solver of docs/SOLVER.md (command line, 2.8).
//
//   dama_solver risolvi --obiettivo <W|B> (--fen <FEN> | --grafo <file> --radice <id>) [options] --uscita <dir>
//   dama_solver lotto   (--fen-file <file> | --grafo <file>) ... --uscita <dir>    (many jobs, one session each)
//   dama_solver banale  ...     trivial solver (10.5)
//   dama_solver classifica [--db ...] [--ablazione k] [<fen> ...]   (stdin if no fen)
//   dama_solver conta --db kingsrow2 <dir> --pezzi <n>             (8.5.2 counts)
//   dama_solver raggiungibili <fen> [--max n]
//   dama_solver selftest
//   dama_solver servizio [--db ...] [--ablazione k]   fork server for the manager (requests on stdin)
//   dama_solver confronta-figli <n> [<seme>]   search generator against the old conversion path
//   dama_solver campiona <n> <min plies> <max plies> <seme> [<min pieces> <max pieces>]   random-game positions
//
// Exit codes (2.8): 0 certain outcome, 4 PERDE_INDIZIO or IGNOTO, 2 usage, 3 internal.
#include "dama_keys.hpp"
#include "job.hpp"
#ifdef SOLVER_PAR_PROFILE
#include "par_profile.hpp"
#endif
#include "libro_guida.hpp"
#include "simple_solver.hpp"

#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

#include <cctype>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <csignal>

#include <bit>
#include <climits>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <unordered_set>

namespace solver {
int run_selftest(const std::string& vectors_path);
int run_children_check(u64 count, u64 seed);
}

using namespace solver;

namespace {

struct Args {
    std::vector<std::string> pos;
    std::multimap<std::string, std::string> opt;
    std::set<std::string> flags;
    bool has(const std::string& k) const { return opt.count(k) || flags.count(k); }
    std::string get(const std::string& k, const std::string& d = "") const {
        auto it = opt.find(k);
        return it == opt.end() ? d : it->second;
    }
    std::vector<std::string> all(const std::string& k) const {
        std::vector<std::string> v;
        auto r = opt.equal_range(k);
        for (auto it = r.first; it != r.second; ++it) v.push_back(it->second);
        return v;
    }
};

// options without a value
const std::set<std::string> kFlags = {"--certifica-perde", "--certificati-figli", "--controlli-interni", "--tutti",
                                      "--ricorsivo", "--estrazione-ingenua", "--senza-file", "--statistiche-lotto"};
// options with two values
const std::set<std::string> kTwo = {"--db"};

Args parse_args(int argc, char** argv, int from) {
    Args a;
    for (int i = from; i < argc; ++i) {
        std::string s = argv[i];
        if (s.rfind("--", 0) == 0) {
            if (kFlags.count(s)) {
                a.flags.insert(s);
            } else if (kTwo.count(s)) {
                if (i + 2 >= argc) throw UsageError("opzione " + s + " senza valori");
                a.opt.emplace(s, std::string(argv[i + 1]) + "\n" + argv[i + 2]);
                i += 2;
            } else {
                if (i + 1 >= argc) throw UsageError("opzione " + s + " senza valore");
                a.opt.emplace(s, argv[++i]);
            }
        } else {
            a.pos.push_back(s);
        }
    }
    return a;
}

u64 to_u64(const std::string& s, const char* what) {
    if (s.empty() || s.find_first_not_of("0123456789") != std::string::npos) throw UsageError(std::string("valore non valido per ") + what);
    try { return std::stoull(s); }
    catch (const std::out_of_range&) { throw UsageError(std::string("valore fuori intervallo per ") + what); }
}
double to_double(const std::string& s, const char* what) {
    try {
        std::size_t n;
        double v = std::stod(s, &n);
        if (n != s.size() || !std::isfinite(v) || v < 0) throw 1;
        return v;
    } catch (...) {
        throw UsageError(std::string("valore non valido per ") + what);
    }
}
bool yes_no(const std::string& s, const char* what) {
    if (s == "si") return true;
    if (s == "no") return false;
    throw UsageError(std::string("atteso si|no per ") + what);
}

Config make_config(const Args& a) {
    Config c;
    if (a.has("--obiettivo")) {
        std::string g = a.get("--obiettivo");
        if (g != "W" && g != "B") throw UsageError("--obiettivo W|B");
        c.goal = g == "W" ? W : B;
    }
    if (a.has("--modo")) {
        std::string m = a.get("--modo");
        if (m != "indizi" && m != "certo") throw UsageError("--modo indizi|certo");
        c.mode_certo = m == "certo";
    }
    c.certifica_perde = a.has("--certifica-perde");
    if (a.has("--max-espansioni")) c.max_espansioni = to_u64(a.get("--max-espansioni"), "--max-espansioni");
    if (a.has("--max-secondi")) c.max_secondi = to_double(a.get("--max-secondi"), "--max-secondi");
    if (a.has("--max-secondi-totali")) c.max_secondi_totali = to_double(a.get("--max-secondi-totali"), "--max-secondi-totali");
    if (a.has("--max-espansioni-estrazione"))
        c.max_espansioni_estrazione = to_u64(a.get("--max-espansioni-estrazione"), "--max-espansioni-estrazione");
    if (a.has("--max-secondi-estrazione"))
        c.max_secondi_estrazione = to_double(a.get("--max-secondi-estrazione"), "--max-secondi-estrazione");
    if (a.has("--mib-tabella")) c.mib_tabella = to_u64(a.get("--mib-tabella"), "--mib-tabella");
    if (a.has("--tabella-crescente")) {
        c.tabella_crescente = to_u64(a.get("--tabella-crescente"), "--tabella-crescente");
        if (!c.tabella_crescente) throw UsageError("--tabella-crescente: almeno 1 espansione");
    }
    if (a.has("--espansioni-tabella")) {
        // docs/worklog/JOB_CONTINUATION.md: the table (with --mib-tabella-max) and its
        // huge pages follow this budget instead of --max-espansioni
        c.espansioni_tabella = to_u64(a.get("--espansioni-tabella"), "--espansioni-tabella");
        if (c.espansioni_tabella == 0) throw UsageError("--espansioni-tabella: almeno 1");
    }
    if (a.has("--mib-tabella-max")) {
        if (a.has("--mib-tabella") || a.has("--voci-tabella"))
            throw UsageError("--mib-tabella-max esclude --mib-tabella e --voci-tabella");
        c.mib_tabella_max = to_u64(a.get("--mib-tabella-max"), "--mib-tabella-max");
        if (c.mib_tabella_max == 0) throw UsageError("--mib-tabella-max: almeno 1");
        c.mib_tabella = c.tabella_crescente ? c.mib_tabella_max : table_mib_for_budget(c.table_budget(), c.mib_tabella_max);
    }
    if (a.has("--mib-successori")) c.mib_successori = to_u64(a.get("--mib-successori"), "--mib-successori");
    if (a.has("--cache-profondita")) {
        const auto v = to_u64(a.get("--cache-profondita"), "--cache-profondita");
        if (v > 2) throw UsageError("--cache-profondita 0|1|2");
        c.cache_profondita = unsigned(v);
    }
    if (a.has("--voci-tabella")) c.voci_tabella = to_u64(a.get("--voci-tabella"), "--voci-tabella");
    if (a.has("--mib-archivio")) c.mib_archivio = to_u64(a.get("--mib-archivio"), "--mib-archivio");
    if (a.has("--max-pendenti")) c.max_pendenti = to_u64(a.get("--max-pendenti"), "--max-pendenti");
    if (a.has("--max-nodi-chiusura")) c.max_nodi_chiusura = to_u64(a.get("--max-nodi-chiusura"), "--max-nodi-chiusura");
    if (a.has("--memoria-dichiarata")) c.memoria_dichiarata = to_u64(a.get("--memoria-dichiarata"), "--memoria-dichiarata");
    if (a.has("--epsilon")) {
        std::string e = a.get("--epsilon");
        auto sl = e.find('/');
        if (sl == std::string::npos) throw UsageError("--epsilon a/b");
        c.eps_a = to_u64(e.substr(0, sl), "--epsilon");
        c.eps_b = to_u64(e.substr(sl + 1), "--epsilon");
        if (c.eps_b == 0) throw UsageError("--epsilon: b = 0");
    }
    if (a.has("--valutazione")) {
        std::string v = a.get("--valutazione");
        if (v != "immediata" && v != "differita") throw UsageError("--valutazione immediata|differita");
        c.immediate = v == "immediata";
    }
    if (a.has("--tca")) c.tca = yes_no(a.get("--tca"), "--tca");
    if (a.has("--stati-incrementali")) c.stati_incrementali = yes_no(a.get("--stati-incrementali"), "--stati-incrementali");
    if (a.has("--invecchiamento-tt")) c.invecchiamento_tt = yes_no(a.get("--invecchiamento-tt"), "--invecchiamento-tt");
    if (a.has("--iniz")) {
        const auto v = a.get("--iniz");
        if (v != "costante" && v != "mobilita") throw UsageError("--iniz costante|mobilita");
        c.iniz_mobilita = v == "mobilita";
    }
    // laboratory 1 (docs/worklog/LAB_1_INITIAL_ESTIMATES.md), all off by default
    if (a.has("--lab-mobilita")) {
        const auto v = a.get("--lab-mobilita");
        if (v == "no") c.lab.mobilita = 0;
        else if (v == "entrambi") c.lab.mobilita = 1;
        else if (v == "or") c.lab.mobilita = 2;
        else if (v == "and") c.lab.mobilita = 3;
        else throw UsageError("--lab-mobilita no|entrambi|or|and");
    }
    if (a.has("--lab-mob-tetto")) c.lab.mob_tetto = to_u64(a.get("--lab-mob-tetto"), "--lab-mob-tetto");
    if (a.has("--lab-mob-scala")) {
        c.lab.mob_scala = to_u64(a.get("--lab-mob-scala"), "--lab-mob-scala");
        if (c.lab.mob_scala == 0 || c.lab.mob_scala > 10000) throw UsageError("--lab-mob-scala 1..10000 (per cento)");
    }
    if (a.has("--lab-valutazione")) {
        const auto v = a.get("--lab-valutazione");
        if (v == "no") c.lab.valutazione = 0;
        else if (v == "materiale") c.lab.valutazione = 1;
        else if (v == "quiete") c.lab.valutazione = 2;
        else throw UsageError("--lab-valutazione no|materiale|quiete");
    }
    if (a.has("--lab-val-a")) c.lab.val_a = to_u64(a.get("--lab-val-a"), "--lab-val-a");
    if (a.has("--lab-val-b")) c.lab.val_b = to_u64(a.get("--lab-val-b"), "--lab-val-b");
    if (c.lab.val_a > 1000000 || c.lab.val_b > 1000000) throw UsageError("--lab-val-a/b al massimo 10^6");
    if (a.has("--lab-profondita")) c.lab.profondita = to_u64(a.get("--lab-profondita"), "--lab-profondita");
    if (a.has("--lab-rimescolo")) c.lab.rimescolo = to_u64(a.get("--lab-rimescolo"), "--lab-rimescolo");
    if (a.has("--lab-rimescolo-fattore")) {
        c.lab.rimescolo_fattore = to_u64(a.get("--lab-rimescolo-fattore"), "--lab-rimescolo-fattore");
        if (c.lab.rimescolo_fattore == 0 || c.lab.rimescolo_fattore > 1000000) throw UsageError("--lab-rimescolo-fattore 1..10^6");
    }
    if (a.has("--lab-pezzi")) {  // docs/worklog/ENGINE_DIAGNOSIS.md: a/b, the factor of pn per piece above the threshold
        const std::string e = a.get("--lab-pezzi");
        const auto sl = e.find('/');
        if (sl == std::string::npos) throw UsageError("--lab-pezzi a/b");
        c.lab.pezzi_a = to_u64(e.substr(0, sl), "--lab-pezzi");
        c.lab.pezzi_b = to_u64(e.substr(sl + 1), "--lab-pezzi");
        if (c.lab.pezzi_b == 0 || c.lab.pezzi_a > 1000000 || c.lab.pezzi_b > 1000000 || c.lab.pezzi_a < c.lab.pezzi_b)
            throw UsageError("--lab-pezzi a/b con 1 <= b <= a <= 10^6");
        if (c.lab.pezzi_a == c.lab.pezzi_b) c.lab.pezzi_a = 0;  // factor 1: off
    }
    if (a.has("--lab-pezzi-dn")) {  // the same factor for dn (docs/worklog/ENGINE_DIAGNOSIS.md)
        const std::string e = a.get("--lab-pezzi-dn");
        const auto sl = e.find('/');
        if (sl == std::string::npos) throw UsageError("--lab-pezzi-dn a/b");
        c.lab.pezzi_dn_a = to_u64(e.substr(0, sl), "--lab-pezzi-dn");
        c.lab.pezzi_dn_b = to_u64(e.substr(sl + 1), "--lab-pezzi-dn");
        if (c.lab.pezzi_dn_b == 0 || c.lab.pezzi_dn_a > 1000000 || c.lab.pezzi_dn_b > 1000000 ||
            c.lab.pezzi_dn_a < c.lab.pezzi_dn_b)
            throw UsageError("--lab-pezzi-dn a/b con 1 <= b <= a <= 10^6");
        if (c.lab.pezzi_dn_a == c.lab.pezzi_dn_b) c.lab.pezzi_dn_a = 0;  // factor 1: off
    }
    if (a.has("--lab-pezzi-soglia")) {
        c.lab.pezzi_soglia = to_u64(a.get("--lab-pezzi-soglia"), "--lab-pezzi-soglia");
        if (c.lab.pezzi_soglia > 24) throw UsageError("--lab-pezzi-soglia al massimo 24");
    }
    if (a.has("--lab-tca-limite")) c.lab.tca_limite = to_u64(a.get("--lab-tca-limite"), "--lab-tca-limite");
    if (a.has("--lab-tca-stretto")) c.lab.tca_stretto = yes_no(a.get("--lab-tca-stretto"), "--lab-tca-stretto");
    if (a.has("--lab-parita")) {
        const auto v = a.get("--lab-parita");
        if (v != "ordine" && v != "progresso") throw UsageError("--lab-parita ordine|progresso");
        c.lab.parita_progresso = v == "progresso";
    }
    if (a.has("--lab2-modello")) {  // laboratory 2 (docs/worklog/LAB_2_LEARNED_ESTIMATES.md), off by default
        c.lab2.modello = load_lab2_model(a.get("--lab2-modello"));
        if (c.lab.mobilita != 1 || c.lab.valutazione != 2)
            throw UsageError("--lab2-modello richiede --lab-mobilita entrambi --lab-valutazione quiete");
    }
    if (a.has("--lab2-tau")) {
        const std::string e = a.get("--lab2-tau");
        const auto sl = e.find('/');
        if (sl == std::string::npos) throw UsageError("--lab2-tau a/b");
        const u64 a = to_u64(e.substr(0, sl), "--lab2-tau");
        const u64 b = to_u64(e.substr(sl + 1), "--lab2-tau");
        if (b < 1 || a > 1000 || b > 1000) throw UsageError("--lab2-tau a/b con a, b <= 1000, b >= 1");
        c.lab2.tau_a = std::int64_t(a);
        c.lab2.tau_b = std::int64_t(b);
    }
    if (a.has("--lab2-dump")) c.lab2.dump = a.get("--lab2-dump");
    if (a.has("--lab2-dump-gruppi")) c.lab2.dump_gruppi = to_u64(a.get("--lab2-dump-gruppi"), "--lab2-dump-gruppi");
    if (a.has("--diagnosi")) c.lab.diagnosi = yes_no(a.get("--diagnosi"), "--diagnosi");
    if (a.has("--guardia")) c.guardia = to_u64(a.get("--guardia"), "--guardia");
    if (a.has("--chiusura-periodica")) c.chiusura_periodica = to_u64(a.get("--chiusura-periodica"), "--chiusura-periodica");
    if (a.has("--espansioni-forzate")) c.espansioni_forzate = to_u64(a.get("--espansioni-forzate"), "--espansioni-forzate");
    if (a.has("--chiusura-finale")) c.chiusura_finale = yes_no(a.get("--chiusura-finale"), "--chiusura-finale");
    c.certificati_figli = a.has("--certificati-figli");
    if (a.has("--archivio-leggi")) c.archivio_leggi = a.get("--archivio-leggi");    // docs/worklog/ENGINE_DIAGNOSIS.md (experiment)
    if (a.has("--archivio-scrivi")) c.archivio_scrivi = a.get("--archivio-scrivi");
    if (a.has("--resoconto")) {  // docs/worklog/ENGINE_DIAGNOSIS.md
        const auto v = a.get("--resoconto");
        if (v == "completo") c.resoconto = 0;
        else if (v == "leggero") c.resoconto = 1;
        else if (v == "finale") c.resoconto = 2;
        else throw UsageError("--resoconto completo|leggero|finale");
    }
    if (a.has("--profondita-dati")) {
        u64 p = to_u64(a.get("--profondita-dati"), "--profondita-dati");
        if (p < 1 || p > 2) throw UsageError("--profondita-dati 1|2");
        c.profondita_dati = int(p);
    }
    if (a.has("--formato")) {
        c.formato = a.get("--formato");
        if (c.formato != "testo" && c.formato != "binario" && c.formato != "auto") throw UsageError("--formato testo|binario|auto");
    }
    c.controlli_interni = a.has("--controlli-interni");
    if (a.has("--max-attivazioni")) c.max_attivazioni = to_u64(a.get("--max-attivazioni"), "--max-attivazioni");
    if (a.has("--max-profondita")) c.max_profondita = to_u64(a.get("--max-profondita"), "--max-profondita");
    if (a.has("--max-ricerche-supplementari"))
        c.max_ricerche_supplementari = to_u64(a.get("--max-ricerche-supplementari"), "--max-ricerche-supplementari");
    if (a.has("--test-iniz-casuale")) c.iniz_casuale = std::int64_t(to_u64(a.get("--test-iniz-casuale"), "--test-iniz-casuale"));
    if (a.has("--test-togli-archivio")) c.togli_archivio = to_double(a.get("--test-togli-archivio"), "--test-togli-archivio");
    if (a.has("--test-seme")) c.togli_seme = to_u64(a.get("--test-seme"), "--test-seme");
    if (a.has("--test-mutazione")) {
        c.mutazione = a.get("--test-mutazione");
        if (c.mutazione != "conserva" && c.mutazione != "senza-abbassamento") throw UsageError("--test-mutazione conserva|senza-abbassamento");
    }
    if (a.has("--test-errore-scrittura")) {
        c.errore_scrittura = a.get("--test-errore-scrittura");
        if (c.errore_scrittura != "testimone" && c.errore_scrittura != "rango" && c.errore_scrittura != "successore" &&
            c.errore_scrittura != "foglia")
            throw UsageError("--test-errore-scrittura testimone|rango|successore|foglia");
    }
    c.estrazione_ingenua = a.has("--estrazione-ingenua");
    const std::pair<const char*, u64> memory_sizes[] = {
        {"--mib-tabella", c.mib_tabella}, {"--mib-tabella-max", c.mib_tabella_max},
        {"--mib-archivio", c.mib_archivio}, {"--mib-successori", c.mib_successori},
        {"--memoria-dichiarata", c.memoria_dichiarata}};
    for (const auto& [name, mib] : memory_sizes)
        if (mib > (SIZE_MAX / 2 >> 20)) throw UsageError(std::string(name) + " fuori intervallo");
    if (c.tabella_crescente && !c.mib_tabella) throw UsageError("--tabella-crescente richiede un tetto di almeno 1 MiB");
    if (!c.archivio_leggi.empty()) {
        std::size_t a = 0;
        while (a <= c.archivio_leggi.size()) {
            const auto b = std::min(c.archivio_leggi.find(',', a), c.archivio_leggi.size());
            if (b > a) c.archivio_impronte.push_back(sha256_hex(read_external_archive(c.archivio_leggi.substr(a, b - a), c.mib_archivio)));
            a = b + 1;
        }
    }
    return c;
}

// docs/worklog/BOOK_AS_GUIDE.md: --libro-suggerimenti <file> [--libro-passo T] [--libro-fattore F]
// [--libro-livelli K] (off by default). Needs the instance (the file holds FENs). A server keeps
// the files it has read (same path, size and modification time: same content).
void attach_libro(Config& c, const Args& a, const Instance& inst) {
    const bool any = a.has("--libro-passo") || a.has("--libro-fattore") || a.has("--libro-livelli");
    if (!a.has("--libro-suggerimenti")) {
        if (any) throw UsageError("--libro-passo/--libro-fattore/--libro-livelli richiedono --libro-suggerimenti");
        return;
    }
    const std::string path = a.get("--libro-suggerimenti");
    struct stat st{};
    if (::stat(path.c_str(), &st) != 0) throw UsageError("--libro-suggerimenti " + path + ": non leggibile");
    const std::string stamp = std::to_string(st.st_size) + ":" + std::to_string(st.st_mtim.tv_sec) + "." +
                              std::to_string(st.st_mtim.tv_nsec) + ":" + std::to_string(st.st_dev) + ":" +
                              std::to_string(st.st_ino) + ":" + std::to_string(st.st_ctim.tv_sec) + "." +
                              std::to_string(st.st_ctim.tv_nsec);
    static std::map<std::string, std::pair<std::string, std::shared_ptr<const LibroGuida>>> cache;
    auto& slot = cache[path];
    if (!slot.second || slot.first != stamp) slot = {stamp, load_libro_guida(path, inst)};
    auto g = std::make_shared<LibroGuida>(*slot.second);
    if (a.has("--libro-passo")) g->passo = to_u64(a.get("--libro-passo"), "--libro-passo");
    if (a.has("--libro-fattore")) g->fattore = to_u64(a.get("--libro-fattore"), "--libro-fattore");
    if (a.has("--libro-livelli")) g->livelli = to_u64(a.get("--libro-livelli"), "--libro-livelli");
    if (g->passo < 1 || g->passo > 100000 || g->fattore < 1 || g->fattore > 1000000 || g->livelli > 8)
        throw UsageError("--libro-passo 1..100000, --libro-fattore 1..10^6, --libro-livelli 0..8");
    c.libro = std::move(g);
}

std::unique_ptr<Instance> make_instance(const Args& a) {
    if (a.has("--grafo")) {
        if (a.has("--db")) throw UsageError("--db non si usa con --grafo");
        std::string text;
        try {
            text = read_file(a.get("--grafo"));
        } catch (const std::exception& e) {
            throw UsageError(e.what());
        }
        return make_graph_instance(text);
    }
    DamaDbConfig d;
    if (a.has("--lettore-db")) {
        const auto reader = a.get("--lettore-db");
        if (reader != "raw" && reader != "egdb") throw UsageError("--lettore-db raw|egdb");
        d.raw_reader = reader == "raw";
    }
    if (a.has("--batch-db")) d.batch = yes_no(a.get("--batch-db"), "--batch-db");
    if (a.has("--indice-db")) d.index_image = a.get("--indice-db");  // docs/worklog/DATABASE_OPENING.md
    if (a.has("--db")) {
        std::string v = a.get("--db");
        auto nl = v.find('\n');
        d.kind = v.substr(0, nl);
        d.path = v.substr(nl + 1);
        if (d.kind != "kingsrow2" && d.kind != "finta") throw UsageError("--db kingsrow2 <cartella> | finta <file>");
    }
    if (a.has("--ablazione")) {
        if (d.kind != "kingsrow2" && d.kind != "finta") throw UsageError("--ablazione richiede --db");
        d.ablation = int(to_u64(a.get("--ablazione"), "--ablazione"));
    }
    return make_dama_instance(d);
}

std::unique_ptr<Lemmas> make_lemmas(const Args& a, const Instance& inst) {
    if (!a.has("--lemmi")) return nullptr;
    auto l = std::make_unique<Lemmas>();
    std::string text;
    try {
        text = read_file(a.get("--lemmi"));
    } catch (const std::exception& e) {
        throw UsageError(e.what());
    }
    l->load(text, inst);
    return l;
}

std::string cmdline(int argc, char** argv) {
    std::string s;
    for (int i = 0; i < argc; ++i) {
        if (i) s += ' ';
        s += argv[i];
    }
    return s;
}

int cmd_risolvi(int argc, char** argv) {
    Args a = parse_args(argc, argv, 2);
    if (!a.has("--obiettivo")) throw UsageError("manca --obiettivo");
    if (!a.has("--uscita")) throw UsageError("manca --uscita");
    Config cfg = make_config(a);
#ifdef SOLVER_PARALLEL
    const u64 threads = to_u64(a.get("--threads", "1"), "--threads");
    if (threads < 1 || threads > 28 || cfg.tabella_crescente || cfg.invecchiamento_tt ||
        !cfg.max_espansioni || !cfg.immediate || cfg.stati_incrementali ||
        !cfg.archivio_leggi.empty() || cfg.controlli_interni)
        throw UsageError("parallel pilot requires 1..28 threads, an expansion cap, immediate evaluation and a fixed TT");
    cfg.threads = unsigned(threads);
    const u64 period = to_u64(a.get("--sample-period", "256"), "--sample-period");
    if (!period || (period & (period - 1)) || period > (1U << 24))
        throw UsageError("--sample-period must be a power of two in 1..16777216");
    cfg.sample_period = unsigned(period);
    cfg.parallel_report = a.get("--uscita");
#ifdef SOLVER_PAR_PROFILE
    parprof::phase("entry");
    parprof::phases_at_exit(a.get("--uscita"));
#endif
#endif
    auto inst = make_instance(a);
    attach_libro(cfg, a, *inst);
    Key root;
    if (inst->abstract()) {
        if (!a.has("--radice") || !inst->parse(a.get("--radice"), root)) throw UsageError("radice non valida");
    } else {
        if (!a.has("--fen") || !inst->parse(a.get("--fen"), root)) throw UsageError("FEN non valido");
    }
    auto lem = make_lemmas(a, *inst);
    JobOptions opt;
    opt.dir = a.get("--uscita");
    std::filesystem::create_directories(opt.dir);
    opt.lemma_package = a.get("--pacchetto-lemmi", "-");
    opt.command_line = cmdline(argc, argv);
    JobResult r = run_job(*inst, lem.get(), cfg, root, opt);
#ifdef SOLVER_PAR_PROFILE
    parprof::phase("run_job_returned");
#endif
    std::cout << esito_name(r.esito);
    if (r.esito == Esito::Ignoto) std::cout << " " << r.motivo;
    if (r.cert_file != "-") std::cout << " " << r.cert_file << " " << r.cert_hash;
    std::cout << "\n";
    return r.exit_code;
}

// lotto: many jobs on one instance; one fresh session per job.
// Jobs: --tutti (every node of the graph) or --lavori <file> with lines
// "<root> <W|B> <indizi|certo>". --obiettivi W,B and --modi indizi,certo with --tutti.
int cmd_lotto(int argc, char** argv) {
    Args a = parse_args(argc, argv, 2);
    if (!a.has("--uscita")) throw UsageError("manca --uscita");
    Config base = make_config(a);
    auto inst = make_instance(a);
    attach_libro(base, a, *inst);
    auto lem = make_lemmas(a, *inst);
    struct Job { Key root; int goal; bool certo; std::string text; };
    std::vector<Job> jobs;
    auto split = [](const std::string& s) {
        std::vector<std::string> v;
        std::stringstream ss(s);
        std::string t;
        while (std::getline(ss, t, ',')) v.push_back(t);
        return v;
    };
    if (a.has("--tutti")) {
        if (!inst->abstract()) throw UsageError("--tutti solo con --grafo");
        auto goals = split(a.get("--obiettivi", "W,B"));
        auto modes = split(a.get("--modi", "indizi,certo"));
        for (std::size_t i = 0; i < graph_node_count(*inst); ++i)
            for (const auto& g : goals)
                for (const auto& m : modes) jobs.push_back({graph_node_key(i), g == "W" ? W : B, m == "certo", inst->text(graph_node_key(i))});
    } else {
        if (!a.has("--lavori")) throw UsageError("manca --lavori o --tutti");
        std::ifstream in(a.get("--lavori"));
        if (!in) throw UsageError("impossibile leggere --lavori");
        std::string line;
        while (std::getline(in, line)) {
            std::istringstream ls(line);
            std::string r, g, m;
            if (!(ls >> r >> g >> m)) continue;
            Key k;
            if (!inst->parse(r, k)) throw UsageError("radice non valida nel lotto: " + r);
            if ((g != "W" && g != "B") || (m != "indizi" && m != "certo")) throw UsageError("riga del lotto: " + line);
            jobs.push_back({k, g == "W" ? W : B, m == "certo", inst->text(k)});
        }
    }
    const std::string dir = a.get("--uscita");
    std::filesystem::create_directories(dir);
    const bool full = a.has("--statistiche-lotto");
    std::ostringstream rep;
    int worst = 0;
    for (std::size_t i = 0; i < jobs.size(); ++i) {
        Config cfg = base;
        cfg.goal = jobs[i].goal;
        cfg.mode_certo = jobs[i].certo;
        JobOptions opt;
        opt.dir = dir;
        opt.prefix = "j" + std::to_string(i) + "_";
        opt.full_files = full || cfg.certificati_figli;
        opt.command_line = cmdline(argc, argv);
        JobResult r;
        std::string err;
        try {
            r = run_job(*inst, lem.get(), cfg, jobs[i].root, opt);
        } catch (const InternalError& e) {
            r.esito = Esito::Ignoto;
            r.motivo = "errore_interno";
            r.exit_code = 3;
            err = e.what();
        }
        if (r.exit_code == 3) worst = 3;
        const Stats& s = r.stats;
        rep << i << ' ' << jobs[i].text << ' ' << side_char(jobs[i].goal) << ' ' << (jobs[i].certo ? "certo" : "indizi") << ' '
            << esito_name(r.esito) << ' ' << (r.motivo.empty() ? "-" : r.motivo) << ' ' << r.cert_file << ' ' << r.cert_hash
            << ' ' << (r.selfcheck == "OK" ? "OK" : r.selfcheck == "-" ? "-" : "FALLITA") << " espansioni " << s.espansioni
            << " stalli " << s.stalli << " chiusure " << s.chiusure << " condizionali_scartati " << s.condizionali_scartati
            << " pezzi_mancanti " << s.pezzi_mancanti << " ricerche_supplementari " << s.ricerche_supplementari
            << " ricostruzioni_pe " << s.ricostruzioni_pe << " letture_database " << s.letture_database << " tempo_totale "
            << s.tempo_totale << " inserimenti_falliti " << s.inserimenti_falliti << " tt_sostituzioni "
            << (s.tt_sostituzioni_aperte + s.tt_sostituzioni_terminali + s.tt_sostituzioni_copie) << " riespansioni "
            << s.riespansioni << " record " << r.records;
        if (!err.empty()) rep << " errore " << err;
        if (r.selfcheck != "OK" && r.selfcheck != "-") rep << " autoverifica " << r.selfcheck;
        rep << '\n';
    }
    write_file_atomic(dir + "/riepilogo.txt", rep.str());
    return worst;
}

int cmd_banale(int argc, char** argv) {
    Args a = parse_args(argc, argv, 2);
    auto inst = make_instance(a);
    std::vector<Key> roots;
    if (a.has("--tutti")) {
        for (std::size_t i = 0; i < graph_node_count(*inst); ++i) roots.push_back(graph_node_key(i));
    } else if (inst->abstract()) {
        Key k;
        if (!inst->parse(a.get("--radice"), k)) throw UsageError("radice non valida");
        roots.push_back(k);
    } else {
        for (const auto& f : a.all("--fen")) {
            Key k;
            if (!inst->parse(f, k)) throw UsageError("FEN non valido");
            roots.push_back(k);
        }
        if (a.has("--fen-file")) {
            std::ifstream in(a.get("--fen-file"));
            std::string line;
            while (std::getline(in, line)) {
                std::istringstream ls(line);
                std::string f;
                if (!(ls >> f)) continue;
                Key k;
                if (!inst->parse(f, k)) throw UsageError("FEN non valido: " + f);
                roots.push_back(k);
            }
        }
    }
    const u64 maxn = to_u64(a.get("--max-nodi", "2000000"), "--max-nodi");
    const bool recursive = a.has("--ricorsivo");
    for (const Key& r : roots) {
        std::cout << inst->text(r);
        for (int g : {W, B})
            for (bool certo : {false, true}) {
                std::cout << ' ' << side_char(g) << (certo ? "c" : "i") << '=';
                if (recursive) std::cout << (simple_recursive(*inst, r, g, certo) ? "NON_PERDE" : "PERDE");
                else std::cout << simple_name(simple_fixpoint(*inst, r, g, certo, maxn));
            }
        std::cout << '\n';
    }
    return 0;
}

int cmd_classifica(int argc, char** argv) {
    Args a = parse_args(argc, argv, 2);
    auto inst = make_instance(a);
    std::vector<Key> pending;
    std::vector<std::uint8_t> values;
    auto flush = [&] {
        values.clear();
        inst->prepare_classifications(pending, values);
        for (std::size_t i = 0; i < pending.size(); ++i)
            std::cout << inst->text(pending[i]) << ' ' << class_text(inst->classify_prepared(pending[i], values.empty() ? 255 : values[i])) << "\n";
        pending.clear();
    };
    auto one = [&](const std::string& f) {
        Key k;
        if (!inst->parse(f, k)) {
            flush();
            std::cout << "ERRORE " << f << "\n";
            return;
        }
        pending.push_back(k);
        if (pending.size() == 256) flush();
    };
    if (!a.pos.empty()) {
        for (const auto& f : a.pos) one(f);
    } else {
        std::string line;
        while (std::getline(std::cin, line)) {
            std::istringstream ls(line);
            std::string f;
            if (ls >> f) one(f);
        }
    }
    flush();
    return 0;
}

// 8.5.2: classification counts over all valid positions with n pieces, 1..5 per side.
int cmd_conta(int argc, char** argv) {
    Args a = parse_args(argc, argv, 2);
    auto inst = make_instance(a);
    const int n = int(to_u64(a.get("--pezzi"), "--pezzi"));
    u64 sm = 0, pt = 0, pa = 0, sp = 0, nc = 0, sc = 0, ab = 0, fv = 0, fp = 0, fs = 0, tot = 0, invalid = 0;
    // enumerate all subsets of n squares, all colourings and king flags
    std::vector<int> sq(n);
    auto rec = [&](auto&& self, int i, int start) -> void {
        if (i == n) {
            for (std::uint32_t colour = 0; colour < (1u << n); ++colour) {
                int nw = std::popcount(colour);
                if (nw < 1 || nw > 5 || n - nw < 1 || n - nw > 5) continue;
                for (std::uint32_t kings = 0; kings < (1u << n); ++kings) {
                    Key k;
                    for (int j = 0; j < n; ++j) {
                        std::uint32_t bit = 1u << sq[j];
                        if (colour >> j & 1) k.white |= bit;
                        else k.black |= bit;
                        if (kings >> j & 1) k.kings |= bit;
                    }
                    for (int side : {W, B}) {
                        k.side = std::uint8_t(side);
                        if (!dama::is_valid(key_to_pos(k))) {
                            ++invalid;
                            continue;
                        }
                        ++tot;
                        Classification c = inst->classify(k);
                        if (c.kind == ClassKind::SenzaMosse) ++sm;
                        else if (c.kind == ClassKind::Foglia) (c.value == Val::V ? fv : c.value == Val::P ? fp : fs)++;
                        else switch (c.reason) {
                                case Reason::PresaAlTratto: ++pt; break;
                                case Reason::PresaAvversaria: ++pa; break;
                                case Reason::SenzaPezzi: ++sp; break;
                                case Reason::NonCoperta: ++nc; break;
                                case Reason::Sconosciuto: ++sc; break;
                                case Reason::Ablazione: ++ab; break;
                                default: break;
                            }
                    }
                }
            }
            return;
        }
        for (int s = start; s < 32; ++s) {
            sq[i] = s;
            self(self, i + 1, s + 1);
        }
    };
    rec(rec, 0, 0);
    std::cout << "pezzi " << n << " posizioni " << tot << " non_valide " << invalid << " senza_mosse " << sm
              << " presa_al_tratto " << pt << " presa_avversaria " << pa << " senza_pezzi " << sp << " non_coperte " << nc
              << " sconosciute " << sc << " ablazione " << ab << " foglie_V " << fv << " foglie_P " << fp << " foglie_S " << fs
              << "\n";
    return 0;
}

int cmd_raggiungibili(int argc, char** argv) {
    Args a = parse_args(argc, argv, 2);
    auto inst = make_instance(a);
    const u64 maxn = to_u64(a.get("--max", "1000000"), "--max");
    for (const auto& f : a.pos) {
        Key k;
        if (!inst->parse(f, k)) throw UsageError("FEN non valido");
        std::unordered_set<Key, KeyHash> seen{k};
        std::vector<Key> q{k}, F;
        for (std::size_t i = 0; i < q.size() && q.size() <= maxn; ++i) {
            inst->successors(q[i], F);
            for (const Key& s : F)
                if (seen.insert(s).second) q.push_back(s);
        }
        std::cout << inst->text(k) << ' ' << (q.size() > maxn ? std::string(">") : std::string("")) << q.size() << "\n";
    }
    return 0;
}

// Positions of the realistic benchmark (tests/benchmark_realistico_3.txt):
// games from the initial position with uniformly random moves, stopped after a
// number of plies drawn in [lo, hi]; only positions where neither side can
// capture are kept (a quiet root), with a piece count in [min, max] (optional),
// without duplicates. Deterministic for a seed.
int cmd_campiona(int argc, char** argv) {
    if (argc < 6) throw UsageError("campiona <n> <min semimosse> <max semimosse> <seme> [<min pezzi> <max pezzi>]");
    const int pmin = argc > 7 ? int(to_u64(argv[6], "pezzi")) : 0, pmax = argc > 7 ? int(to_u64(argv[7], "pezzi")) : 32;
    const u64 n = to_u64(argv[2], "n"), lo = to_u64(argv[3], "min"), hi = to_u64(argv[4], "max");
    u64 state = mix64(to_u64(argv[5], "seme"));
    if (lo > hi) throw UsageError("campiona: min > max");
    auto rnd = [&]() { state += 0x9e3779b97f4a7c15ULL; return mix64(state); };
    auto inst = make_dama_instance({});
    Key start;
    inst->parse("W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12", start);
    std::unordered_set<Key, KeyHash> seen;
    std::vector<Key> F;
    for (u64 tries = 0; seen.size() < n && tries < 1000000 * n; ++tries) {
        const u64 plies = lo + rnd() % (hi - lo + 1);
        Key k = start;
        u64 done = 0;
        for (; done < plies; ++done) {
            inst->successors(k, F);
            if (F.empty()) break;
            k = F[rnd() % F.size()];
        }
        const int pieces = std::popcount(k.white | k.black);
        if (done < plies || pieces < pmin || pieces > pmax || dama::has_capture_either_side(key_to_pos(k))) continue;
        inst->successors(k, F);
        if (F.empty() || !seen.insert(k).second) continue;
        std::cout << inst->text(k) << ' ' << plies << "\n";
    }
    return seen.size() == n ? 0 : 1;
}

// Positions of the evaluation set of laboratory 1 (tests/lab1_insieme.txt):
// games from the initial position where both sides play "plausible" moves:
// a short alpha-beta (depth plies, captures extended) on material plus a small
// advancement term, with a seeded random bonus on each root move so that games
// differ. A game stops after at least P plies (P drawn in [lo, hi]) once the
// piece count is at most t (t drawn in [min, max]), then continues until
// neither side can capture (at most 8 more plies). Kept: quiet roots with
// moves, piece count in [min, max], piece-count difference <= `squilibrio`
// and king-count difference <= 1, no duplicates. Deterministic for a seed.
namespace plausible {
int eval(const dama::Position& p) {  // from the side to move
    int s = 0;
    for (std::uint32_t m = p.white; m; m &= m - 1) {
        const int sq = std::countr_zero(m);
        s += (p.kings >> sq & 1) ? 300 : 100 + 4 * (7 - sq / 4);
    }
    for (std::uint32_t m = p.black; m; m &= m - 1) {
        const int sq = std::countr_zero(m);
        s -= (p.kings >> sq & 1) ? 300 : 100 + 4 * (sq / 4);
    }
    return p.side == dama::WHITE ? s : -s;
}
int search(const dama::Position& p, int depth, int alpha, int beta, int ext, u64& nodes) {
    ++nodes;
    dama::SuccessorList list;
    const int n = dama::generate_successors(p, list);
    if (n == 0) return -100000;
    const bool cap = dama::has_capture(p);
    if (depth <= 0 && (!cap || ext >= 8)) return eval(p);
    if (nodes > 200000) return eval(p);
    for (int i = 0; i < n; ++i) {
        const int v = -search(list.pos[i], cap ? depth : depth - 1, -beta, -alpha, ext + (cap ? 1 : 0), nodes);
        if (v > alpha) alpha = v;
        if (alpha >= beta) break;
    }
    return alpha;
}
}  // namespace plausible

int cmd_campiona_gioco(int argc, char** argv) {
    if (argc < 8)
        throw UsageError("campiona-gioco <n> <min semimosse> <max semimosse> <seme> <min pezzi> <max pezzi> [<profondita> <squilibrio>]");
    const u64 n = to_u64(argv[2], "n"), lo = to_u64(argv[3], "min"), hi = to_u64(argv[4], "max");
    u64 state = mix64(to_u64(argv[5], "seme") ^ 0x1ab1ULL);
    const int pmin = int(to_u64(argv[6], "pezzi")), pmax = int(to_u64(argv[7], "pezzi"));
    const int depth = argc > 8 ? int(to_u64(argv[8], "profondita")) : 4;
    const int imbalance = argc > 9 ? int(to_u64(argv[9], "squilibrio")) : 0;
    if (lo > hi || pmin > pmax) throw UsageError("campiona-gioco: intervalli vuoti");
    auto rnd = [&]() { state += 0x9e3779b97f4a7c15ULL; return mix64(state); };
    std::unordered_set<Key, KeyHash> seen;
    for (u64 tries = 0; seen.size() < n && tries < 2000 * n; ++tries) {
        const u64 P = lo + rnd() % (hi - lo + 1);
        const int t = pmin + int(rnd() % u64(pmax - pmin + 1));
        dama::Position p = dama::initial_position();
        u64 plies = 0, extra = 0;
        bool ok = true;
        for (;;) {
            const int pieces = std::popcount(p.white | p.black);
            if (plies >= P && pieces <= t) {
                if (!dama::has_capture_either_side(p)) break;
                if (++extra > 8) { ok = false; break; }
            }
            if (plies > 400) { ok = false; break; }
            dama::SuccessorList list;
            const int m = dama::generate_successors(p, list);
            if (m == 0) { ok = false; break; }
            int best = INT_MIN, bi = 0;
            for (int i = 0; i < m; ++i) {
                u64 nodes = 0;
                const int v = -plausible::search(list.pos[i], depth - 1, -1000000, 1000000, 0, nodes) + int(rnd() % 30);
                if (v > best) best = v, bi = i;
            }
            p = list.pos[bi];
            ++plies;
        }
        if (!ok) continue;
        const Key k = pos_to_key(p);
        const int pieces = std::popcount(k.white | k.black);
        const int dw = std::popcount(k.white) - std::popcount(k.black);
        const int dk = std::popcount(k.white & k.kings) - std::popcount(k.black & k.kings);
        if (pieces < pmin || pieces > pmax || std::abs(dw) > imbalance || std::abs(dk) > 1) continue;
        if (!dama::has_legal_move(p) || !seen.insert(k).second) continue;
        std::cout << dama::to_fen(p) << ' ' << plies << ' ' << pieces << ' ' << dw << ' ' << dk << "\n";
    }
    return seen.size() == n ? 0 : 1;
}

// servizio: fork server for the proof manager (manager/gestore/esecutore.py,
// docs/worklog/CHAIN_PROFILE.md). The instance and its database are opened once; every
// request runs in a child forked from the server right after the opening, so a
// job starts from the same state as a fresh `risolvi` process and nothing passes
// from one job to the next, while the opening (seconds with the 2-10 piece
// database) is paid once and its index pages are shared copy-on-write.
//   dama_solver servizio [--db ...] [--ablazione k] [--grafo f] [--lettore-db r] [--batch-db s] [--indice-db f]
// stdin, one request per line, fields separated by TAB:
//   lavoro <tag> <stdout file> <stderr file> <risolvi options...>   (same instance options as the server)
//   classifica <tag> <file of FENs> <output file> <stderr file>     (output lines as `classifica`)
// stdout: "pronto <pid>" once, then per request "avviato <tag> <pid>" and
//   "fine <tag> <exit code, or -signal> <user s> <sys s> <peak RSS KiB> <wall s, from the fork>
//   <minor faults> <major faults> <seconds of the fork() call in the server>" (fields after
//   the wall time added for docs/worklog/WORKER_PER_JOB_COST.md; readers use the first seven).
// EOF on stdin: waits for the running children, then exits 0. A child gets
// SIGKILL when the server dies (PR_SET_PDEATHSIG), as the server does when the
// manager dies.
//
// Sessions (docs/worklog/JOB_CONTINUATION.md):
//   sessione <tag> <stdout file> <stderr file> <risolvi options...>
//     as `lavoro`, but when the search budget (--max-espansioni) is exhausted the
//     child does not end: it forks a process that ends the attempt exactly as a
//     `lavoro` would (same files), waits for it, and stays paused at the point
//     where the search stopped. The server then writes
//     "sospeso <tag> <exit code of the attempt> <user s> <sys s> <peak RSS KiB> <wall s>
//      <minor faults> <major faults> <fork s> <session memory KiB (Pss_Anon)> <expansions>
//      <path length> <in closure 0|1> <pending>"
//     (the attempt is over, its files are complete; the session is kept as <tag>).
//   continua <tag> <session tag> <stdout file> <stderr file> <risolvi options...>
//     the paused session goes on with these options, which must be those of the
//     session but for a larger --max-espansioni and another --uscita; the job then
//     ends as a `lavoro` run from the start with these options would (same files):
//     "avviato <tag> <pid>", then "fine <tag> ..." or "sospeso <tag> ...". If the
//     session is gone or refuses the options: "rifiutato <tag> <reason>" (the
//     caller runs the job from the start instead).
//   abbandona <session tag>
//     the paused session is killed: "chiusa <session tag> <code>".
//   A paused session that ends for any other reason: "chiusa <tag> <code>".
const char* const kInstanceOptions[] = {"--db", "--ablazione", "--grafo", "--lettore-db", "--batch-db", "--indice-db"};

void same_instance(const Args& server, const Args& req) {
    for (const char* k : kInstanceOptions)
        if (server.has(k) != req.has(k) || server.get(k) != req.get(k))
            throw UsageError(std::string("servizio: ") + k + " diverso da quello del servizio");
}

// A job request of the server, parsed as `risolvi` would parse it.
struct ServedJob {
    std::vector<std::string> args;
    Args a;
    Config cfg;
    Key root;
    std::unique_ptr<Lemmas> lem;
    JobOptions opt;
};

std::unique_ptr<ServedJob> parse_served_job(Instance& inst, const Args& server, std::vector<std::string> args) {
    auto j = std::make_unique<ServedJob>();
    j->args = std::move(args);
    std::vector<char*> av;
    for (auto& s : j->args) av.push_back(s.data());
    const int ac = int(av.size());
    av.push_back(nullptr);
    j->a = parse_args(ac, av.data(), 2);
    const Args& a = j->a;
    same_instance(server, a);
    if (!a.pos.empty()) throw UsageError("servizio: argomenti posizionali inattesi");
    // from here on exactly as cmd_risolvi, with the server's instance
    if (!a.has("--obiettivo")) throw UsageError("manca --obiettivo");
    if (!a.has("--uscita")) throw UsageError("manca --uscita");
    j->cfg = make_config(a);
    attach_libro(j->cfg, a, inst);
    if (inst.abstract()) {
        if (!a.has("--radice") || !inst.parse(a.get("--radice"), j->root)) throw UsageError("radice non valida");
    } else {
        if (!a.has("--fen") || !inst.parse(a.get("--fen"), j->root)) throw UsageError("FEN non valido");
    }
    j->lem = make_lemmas(a, inst);
    j->opt.dir = a.get("--uscita");
    j->opt.lemma_package = a.get("--pacchetto-lemmi", "-");
    j->opt.command_line = cmdline(ac, av.data());
    return j;
}

// What two jobs must share for one to continue the other: every line of
// configurazione.txt but the budget lines, the kind of report at the end of the
// budget (--resoconto: it never changes the search), the date and the command line.
std::string continuation_signature(const ServedJob& j, Instance& inst) {
    Config c = j.cfg;
    c.max_espansioni = 0;
    c.resoconto = 0;
    JobOptions o = j.opt;
    o.command_line.clear();
    std::istringstream in(config_text(c, inst, j.root, j.lem.get(), o));
    std::string line, out;
    while (std::getline(in, line))
        if (line.rfind("data ", 0) != 0 && line.rfind("impronta ", 0) != 0) out += line + "\n";
    return out;
}

// Read one line from a blocking descriptor ("" at EOF or error).
std::string read_line_fd(int fd) {
    std::string s;
    char c;
    for (;;) {
        const ssize_t n = read(fd, &c, 1);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return "";
        if (c == '\n') return s.empty() ? std::string(" ") : s;
        s.push_back(c);
    }
}

void write_all_fd(int fd, const std::string& s) {
    std::size_t done = 0;
    while (done < s.size()) {
        const ssize_t n = send(fd, s.data() + done, s.size() - done, MSG_NOSIGNAL);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) _exit(0);  // the server is gone: so is the session
        done += std::size_t(n);
    }
}

std::vector<std::string> split_tabs(const std::string& line) {
    std::vector<std::string> f;
    std::size_t s = 0;
    for (;;) {
        const std::size_t t = line.find('\t', s);
        if (t == std::string::npos) {
            f.push_back(line.substr(s));
            return f;
        }
        f.push_back(line.substr(s, t - s));
        s = t + 1;
    }
}

// Anonymous memory of this process (Pss_Anon of smaps_rollup, KiB; 0 if unreadable):
// what a paused session holds (table pages touched, archive, frames, copies of
// the server's pages it wrote).
struct AnonMemory { u64 pss = 0, private_dirty = 0; };
AnonMemory own_anon_kib(bool detail = false) {
    std::ifstream f("/proc/self/smaps_rollup");
    std::string line;
    u64 anon = 0;
    AnonMemory out;
    bool have_pss = false;
    while (std::getline(f, line)) {
        if (line.rfind("Pss_Anon:", 0) == 0) {
            out.pss = std::stoull(line.substr(9));
            have_pss = true;
            if (!detail) return out;
        }
        if (line.rfind("Private_Dirty:", 0) == 0) out.private_dirty = std::stoull(line.substr(14));
        if (line.rfind("Anonymous:", 0) == 0) anon = std::stoull(line.substr(10));
    }
    if (!have_pss) out.pss = anon;
    return out;
}

// The service runs on the dedicated 1 GiB pthread stack. Capture its mapped
// bounds before fork, while it is still distinguishable from the main thread.
// Never apply this to a guessed RLIMIT_STACK range of a fallback main thread.
struct WorkerStack { std::uintptr_t begin = 0, end = 0, page = 0; };
#if defined(__linux__) && defined(__x86_64__) && defined(__GLIBC__)
WorkerStack worker_stack;
#endif
void capture_worker_stack() {
#if defined(__linux__) && defined(__x86_64__) && defined(__GLIBC__)
    if (const char* e = std::getenv("DAMA_SOLVER_LIBERA_STACK"); e && std::string(e) == "0") return;
    if (syscall(SYS_gettid) == getpid()) return;
    pthread_attr_t attr;
    if (pthread_getattr_np(pthread_self(), &attr) != 0) return;
    void* base = nullptr;
    std::size_t size = 0;
    const int rc = pthread_attr_getstack(&attr, &base, &size);
    pthread_attr_destroy(&attr);
    const long page = sysconf(_SC_PAGESIZE);
    const auto begin = reinterpret_cast<std::uintptr_t>(base);
    if (rc == 0 && begin && size >= (1 << 20) && size <= UINTPTR_MAX - begin && page > 0)
        worker_stack = {begin, begin + size, std::uintptr_t(page)};
#endif
}

u64 release_retired_stack(const Session& s) {
#if defined(__linux__) && defined(__x86_64__) && defined(__GLIBC__)
    // Only after a substantial return from a deeper search. Active frames and
    // saved registers are above RSP; the margin below also keeps the ABI red zone.
    if (!worker_stack.page || s.st.profondita_max <= s.path_length() + 512) return 0;
    std::uintptr_t sp;
    __asm__ volatile("mov %%rsp,%0" : "=r"(sp));
    constexpr std::uintptr_t margin = 64 << 10;
    if (sp < worker_stack.begin || sp > worker_stack.end || sp - worker_stack.begin <= margin) return 0;
    const auto page = worker_stack.page;
    const auto begin = worker_stack.begin + (page - worker_stack.begin % page) % page;
    const auto end = (sp - margin) / page * page;
    if (end <= begin) return 0;
    // A direct syscall makes no hidden call frames below the sampled RSP.
    // No active automatic object or continuation lives in the advised range.
    long rc = SYS_madvise;
    __asm__ volatile("syscall" : "+a"(rc) : "D"(begin), "S"(end - begin), "d"(long(MADV_DONTNEED))
                     : "rcx", "r11", "memory", "cc");
    return rc == 0 ? end - begin : 0;  // virtual advised bytes, not RSS saved
#else
    (void)s;
    return 0;
#endif
}

// The paused child of a `sessione` request (see above). Test hook:
// DAMA_SOLVER_GUASTO_SESSIONE=muori|spazzatura[:percent] makes a paused session
// die right after reporting the pause, or answer a continuation with a line out
// of the protocol (manager tests of injected faults).
class SessionSuspender : public Suspender {
public:
    SessionSuspender(int fd, Instance& inst, const Args& server, ServedJob& job, std::string argv0)
        : fd_(fd), inst_(inst), server_(server), job_(job), argv0_(std::move(argv0)),
          output_dir_(std::filesystem::weakly_canonical(job.opt.dir)) {
        process_cpu_micros(att_user_, att_sys_);
        rusage r{};
        getrusage(RUSAGE_SELF, &r);
        att_minflt_ = u64(r.ru_minflt), att_majflt_ = u64(r.ru_majflt);
        if (const char* g = std::getenv("DAMA_SOLVER_GUASTO_SESSIONE")) {
            std::string v = g;
            const auto c = v.find(':');
            fault_ = v.substr(0, c);
            fault_pct_ = c == std::string::npos ? 100 : std::atoi(v.c_str() + c + 1);
        }
    }

    bool pause(Session& s) override {
        if (reporter_) return false;  // the process that ends the attempt: INTERRUZIONE as always
        // docs/worklog/ENGINE_DIAGNOSIS.md, --resoconto finale: the last job of a chain. Nobody will
        // continue it: the session itself ends the attempt as a `lavoro` (no fork).
        if (job_.cfg.resoconto == 2) return false;
        if (job_.cfg.resoconto == 1) std::cout << "IGNOTO budget_espansioni\n";  // the line a job ending here prints
        std::cout.flush();
        std::cerr.flush();
        std::fflush(nullptr);
        const u64 released_scratch = s.release_pause_scratch();
        const u64 released_stack = release_retired_stack(s);
        // --resoconto leggero: the files of the attempt are already written (LightFiles),
        // from this very state, by this process: no process is forked to end the attempt.
        const bool light = job_.cfg.resoconto == 1;
        u64 u0, s0;
        process_cpu_micros(u0, s0);
        const auto t_fork = Clock::now();
        const pid_t parent = getpid();
        const pid_t pid = light ? 1 : fault_ == "fork_fallisce" ? -1 : fork();
        const u64 fork_us = light ? 0 : micros_since(t_fork);
        if (pid < 0) return false;  // cannot pause: the job ends here as a `lavoro`
        if (pid == 0) {
            // The reporter: from this very state it raises INTERRUZIONE and writes the
            // files of the attempt, as a job with this budget would.
            reporter_ = true;
            // Test the fork/prctl race deterministically: the session dies before
            // the reporter arms its parent-death signal.
            if (fault_ == "orfano_relatore") {
                kill(parent, SIGKILL);
                while (getppid() == parent) usleep(1000);
            }
            prctl(PR_SET_PDEATHSIG, SIGKILL);
            if (getppid() != parent) _exit(99);
            close(fd_);
            set_cpu_base(u0, s0);
            return false;
        }
        int status = 0;
        rusage ru{};
        if (!light) {
            while (wait4(pid, &status, 0, &ru) < 0 && errno == EINTR) {
            }
        }
        // a light attempt always ends IGNOTO budget_espansioni: exit code 4
        const int code = light ? 4 : WIFEXITED(status) ? WEXITSTATUS(status) : WIFSIGNALED(status) ? -WTERMSIG(status) : -1;
        u64 u1, s1;
        process_cpu_micros(u1, s1);
        rusage me{};
        getrusage(RUSAGE_SELF, &me);
        auto us = [](const timeval& t) { return u64(t.tv_sec) * 1000000 + u64(t.tv_usec); };
        const double user = double(u1 - att_user_ + us(ru.ru_utime)) * 1e-6;
        const double sys = double(s1 - att_sys_ + us(ru.ru_stime)) * 1e-6;
        const bool detail = std::getenv("DAMA_SOLVER_DIAGNOSI_SESSIONE") != nullptr;
        const auto memory = own_anon_kib(detail);
        std::ostringstream m;
        m << "sospeso " << code << ' ' << user << ' ' << sys << ' ' << std::max<long>(ru.ru_maxrss, me.ru_maxrss) << ' '
          << (u64(me.ru_minflt) - att_minflt_ + u64(ru.ru_minflt)) << ' ' << (u64(me.ru_majflt) - att_majflt_ + u64(ru.ru_majflt))
          << ' ' << memory.pss << ' ' << s.search_expansions_used() << ' ' << s.path_length() << ' '
          << (s.in_closure() ? 1 : 0) << ' ' << s.pend.size();
        if (detail)
            m << ' ' << fork_us << ' ' << (us(ru.ru_utime) + us(ru.ru_stime)) << ' ' << ru.ru_minflt
              << ' ' << s.tt.bytes() << ' ' << s.arch.allocated_bytes() << ' ' << s.scratch_bytes() << ' ' << released_scratch
              << ' ' << memory.private_dirty << ' ' << released_stack;
        m << "\n";
        write_all_fd(fd_, m.str());
        if (fault("muori")) _exit(1);
        const auto t_pause = Clock::now();
        for (;;) {
            const std::string line = read_line_fd(fd_);
            if (line.empty()) _exit(0);  // abandoned, or the server is gone
            if (fault("spazzatura")) {
                write_all_fd(fd_, "%%% risposta fuori protocollo\n");
                continue;  // and never go on: the server must not wait for this session
            }
            std::string why = accept(line, s);
            if (why.empty()) break;
            write_all_fd(fd_, "rifiuto " + why + "\n");
            _exit(0);
        }
        s.shift_clock(Clock::now() - t_pause);
        process_cpu_micros(att_user_, att_sys_);
        getrusage(RUSAGE_SELF, &me);
        att_minflt_ = u64(me.ru_minflt), att_majflt_ = u64(me.ru_majflt);
        return true;
    }

private:
    bool fault(const char* kind) const {
        if (fault_ != kind) return false;
        static u64 state = mix64(u64(getpid()) * 0x9e3779b97f4a7c15ULL ^ u64(Clock::now().time_since_epoch().count()));
        state = mix64(state + 1);
        return int(state % 100) < fault_pct_;
    }

    // A continuation request "continua\t<stdout>\t<stderr>\t<options...>": "" when
    // accepted (files redirected, budget raised), else the reason of the refusal.
    std::string accept(const std::string& line, Session& s) {
        std::vector<std::string> f = split_tabs(line);
        if (f.size() < 4 || f[0] != "continua") return "richiesta_malformata";
        std::vector<std::string> args{argv0_, "risolvi"};
        args.insert(args.end(), f.begin() + 3, f.end());
        std::unique_ptr<ServedJob> nj;
        try {
            nj = parse_served_job(inst_, server_, std::move(args));
        } catch (const std::exception&) {
            return "opzioni_non_valide";
        }
        if (!(nj->root == job_.root)) return "radice_diversa";
        if (nj->cfg.max_espansioni <= job_.cfg.max_espansioni || nj->cfg.max_espansioni <= s.search_expansions_used())
            return "budget_non_maggiore";
        if (continuation_signature(*nj, inst_) != continuation_signature(job_, inst_)) return "configurazione_diversa";
        // An attempt needs its own output files. Reusing an earlier attempt's
        // folder could leave an old certificate/indizio beside the new result.
        // Refuse instead of deleting files that may already be durable facts.
        std::filesystem::path next_output;
        try {
            // The client may have removed/archived the old attempt already.
            // Resolve it once when created, never inspect it while continuing.
            next_output = std::filesystem::weakly_canonical(nj->opt.dir);
            if (next_output == output_dir_)
                return "uscita_gia_usata";
            for (const char* name : {"esito.txt", "statistiche.txt", "configurazione.txt", "figli.txt", "indizio.txt",
                                     "certificato.txt", "certificato.bin", "figli"})
                if (std::filesystem::exists(std::filesystem::path(nj->opt.dir) / name)) return "uscita_gia_usata";
        } catch (const std::exception&) {
            return "uscita_non_creabile";
        }
        const int fo = open(f[1].c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
        const int fe = open(f[2].c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
        if (fo < 0 || fe < 0) {
            if (fo >= 0) close(fo);
            if (fe >= 0) close(fe);
            return "file_non_apribili";
        }
        try {
            std::filesystem::create_directories(nj->opt.dir);
        } catch (const std::exception&) {
            close(fo);
            close(fe);
            return "uscita_non_creabile";
        }
        dup2(fo, 1);
        dup2(fe, 2);
        close(fo);
        close(fe);
        // The only changes: the budget (and what derives from it), the output
        // folder and the command line written in configurazione.txt.
        job_.cfg.max_espansioni = nj->cfg.max_espansioni;
        job_.cfg.resoconto = nj->cfg.resoconto;
        job_.cfg.archivio_scrivi = nj->cfg.archivio_scrivi;  // an output location, as --uscita
        job_.cfg.lab2.dump = nj->cfg.lab2.dump;  // another output location
        job_.cfg.lab2.dump_gruppi = nj->cfg.lab2.dump_gruppi;
        job_.opt.dir = nj->opt.dir;
        job_.opt.command_line = nj->opt.command_line;
        job_.args = nj->args;
        output_dir_ = std::move(next_output);
        locate_expansion_counter(job_.opt.dir, s.st);
        s.continue_budget(job_.cfg.max_espansioni);
        return "";
    }

    int fd_;
    Instance& inst_;
    const Args& server_;
    ServedJob& job_;
    std::string argv0_;
    std::filesystem::path output_dir_;
    bool reporter_ = false;
    u64 att_user_ = 0, att_sys_ = 0, att_minflt_ = 0, att_majflt_ = 0;  // at the start of the current attempt
    std::string fault_;
    int fault_pct_ = 0;
};

// ctl >= 0: a `sessione` request, paused at the end of its budget (see above).
int serve_job(Instance& inst, const Args& server, std::vector<std::string> args, int ctl = -1) {
    const std::string argv0 = args.empty() ? std::string("dama_solver") : args[0];
    auto j = parse_served_job(inst, server, std::move(args));
    std::filesystem::create_directories(j->opt.dir);
    std::unique_ptr<SessionSuspender> sus;
    if (ctl >= 0) {
        sus = std::make_unique<SessionSuspender>(ctl, inst, server, *j, argv0);
        j->opt.suspender = sus.get();
    }
    JobResult r = run_job(inst, j->lem.get(), j->cfg, j->root, j->opt);
    std::cout << esito_name(r.esito);
    if (r.esito == Esito::Ignoto) std::cout << " " << r.motivo;
    if (r.cert_file != "-") std::cout << " " << r.cert_file << " " << r.cert_hash;
    std::cout << "\n";
    return r.exit_code;
}

int serve_classify(Instance& inst, const std::string& in, const std::string& out) {
    std::ifstream fi(in);
    if (!fi) throw UsageError("servizio: impossibile leggere " + in);
    std::ofstream fo(out, std::ios::binary | std::ios::trunc);
    if (!fo) throw UsageError("servizio: impossibile scrivere " + out);
    // same lines as cmd_classifica
    std::vector<Key> pending;
    std::vector<std::uint8_t> values;
    auto flush = [&] {
        values.clear();
        inst.prepare_classifications(pending, values);
        for (std::size_t i = 0; i < pending.size(); ++i)
            fo << inst.text(pending[i]) << ' ' << class_text(inst.classify_prepared(pending[i], values.empty() ? 255 : values[i])) << "\n";
        pending.clear();
    };
    std::string line;
    while (std::getline(fi, line)) {
        std::istringstream ls(line);
        std::string f;
        if (!(ls >> f)) continue;
        Key k;
        if (!inst.parse(f, k)) {
            flush();
            fo << "ERRORE " << f << "\n";
            continue;
        }
        pending.push_back(k);
        if (pending.size() == 256) flush();
    }
    flush();
    fo.flush();
    if (!fo) throw InternalError("servizio: scrittura di " + out + " fallita");
    return 0;
}

// Size of each table of the server's pool, MiB (see cmd_servizio).
constexpr std::size_t SERVIZIO_TABELLE_MIB = 64;

// Self-pipe of the server: SIGCHLD writes one byte, the server's poll wakes up.
int g_chld_pipe[2] = {-1, -1};
void on_sigchld(int) {
    const int saved = errno;
    const char c = 0;
    if (write(g_chld_pipe[1], &c, 1) < 0) {
    }  // pipe full: a wake-up is already pending
    errno = saved;
}

// The server's large private anonymous regions that are (almost) fully resident
// (in practice the index of the database, ~0.75 GB with the 2-10 piece one) are
// moved to transparent huge pages before the first fork: fork() then copies one
// entry per 2 MiB instead of one per 4 KiB page, and every child's exit tears
// down as many (docs/worklog/WORKER_PER_JOB_COST.md). Contents and addresses do not
// change (MADV_COLLAPSE copies in place): only the page size. Regions with less
// than 90% resident (thread stacks, untouched reserves) are left alone, so no
// memory is added. DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI=0 disables it.
struct Collapse {
    u64 regions = 0, bytes = 0;
    double seconds = 0;
};
Collapse collapse_resident_anonymous() {
    Collapse c;
    if (const char* e = std::getenv("DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI"); e && std::string(e) == "0") return c;
#ifndef MADV_COLLAPSE
#define MADV_COLLAPSE 25
#endif
    const auto t0 = std::chrono::steady_clock::now();
    constexpr std::uintptr_t HP = std::uintptr_t(2) << 20;
    std::ifstream f("/proc/self/smaps");
    std::string line;
    std::uintptr_t lo = 0, hi = 0;
    bool candidate = false;
    std::vector<std::pair<std::uintptr_t, std::uintptr_t>> todo;
    while (std::getline(f, line)) {
        if (!line.empty() && std::isxdigit(static_cast<unsigned char>(line[0])) && line.find('-') != std::string::npos &&
            line.find(':') > line.find(' ')) {
            // header: start-end perms offset dev inode [path]
            std::istringstream ls(line);
            std::string range, perms, off, dev, inode, path;
            ls >> range >> perms >> off >> dev >> inode;
            std::getline(ls, path);
            path.erase(0, path.find_first_not_of(' '));
            const auto dash = range.find('-');
            lo = std::stoull(range.substr(0, dash), nullptr, 16);
            hi = std::stoull(range.substr(dash + 1), nullptr, 16);
            candidate = perms == "rw-p" && inode == "0" && (path.empty() || path == "[heap]") && hi - lo >= 4 * HP;
        } else if (candidate && line.rfind("Rss:", 0) == 0) {
            const u64 rss_kib = std::stoull(line.substr(4));
            if (rss_kib * 1024 * 10 >= u64(hi - lo) * 9) todo.emplace_back(lo, hi);
            candidate = false;
        }
    }
    for (auto [l, h] : todo) {
        const std::uintptr_t a = (l + HP - 1) / HP * HP, b = h / HP * HP;
        if (b <= a) continue;
        madvise(reinterpret_cast<void*>(a), b - a, MADV_HUGEPAGE);
        if (madvise(reinterpret_cast<void*>(a), b - a, MADV_COLLAPSE) == 0) {
            ++c.regions;
            c.bytes += b - a;
        }
    }
    c.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    return c;
}

int cmd_servizio(int argc, char** argv) {
    capture_worker_stack();
    Args a = parse_args(argc, argv, 2);
    if (!a.pos.empty()) throw UsageError("servizio: argomenti posizionali inattesi");
    auto inst = make_instance(a);
    const Collapse col = collapse_resident_anonymous();
    if (const char* e = std::getenv("DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI"); e && std::string(e) == "1")
        std::cerr << "servizio: pagine grandi per " << col.regions << " regioni, " << (col.bytes >> 20) << " MiB, "
                  << col.seconds << " s\n";
    // The SHA-256 of the executable (configurazione.txt, `generatore` of every
    // certificate) is computed once here and inherited by every child, instead
    // of being recomputed by each job (docs/worklog/WORKER_PER_JOB_COST.md): the file
    // is the same for the whole life of the server.
    (void)executable_hash();
    const pid_t me = getpid();
    std::cout << "pronto " << me << std::endl;
    struct Running {
        std::string tag;
        std::chrono::steady_clock::time_point t0;
        double fork_s = 0;  // time of the fork() call in the server
        int slot = -1;      // table of the pool lent to the job
        // sessions (docs/worklog/JOB_CONTINUATION.md)
        int ctl = -1;            // server end of the control socket (-1: `lavoro`)
        bool paused = false;     // waiting for `continua` or `abbandona`
        bool refused = false;    // refused a continuation (reported): nothing more at its end
        double rep_u = 0, rep_s = 0;  // CPU already reported by `sospeso` lines
        std::string in;          // partial line from ctl
        std::string out;         // queued continuation: never block the whole server on send
        std::size_t sent = 0;
    };
    // Pool of tables reused from one job to the next (docs/worklog/WORKER_PER_JOB_COST.md):
    // one shared anonymous mapping per job running at the same time, created
    // when first needed; a job whose table fits uses a free one (TT::init,
    // TTStorage: a new generation instead of zeroing; a larger table is made
    // fresh by the job as before). DAMA_SOLVER_SERVIZIO_TABELLE_MIB sets the size
    // of each (0: no pool).
    std::size_t pool_mib = SERVIZIO_TABELLE_MIB;
    if (const char* e = std::getenv("DAMA_SOLVER_SERVIZIO_TABELLE_MIB")) pool_mib = std::strtoull(e, nullptr, 10);
    struct Slot {
        TTStorage st;
        bool busy = false;
    };
    std::vector<Slot> pool;
    auto acquire = [&]() -> int {
        if (!pool_mib) return -1;
        for (std::size_t i = 0; i < pool.size(); ++i)
            if (!pool[i].busy) return pool[i].busy = true, int(i);
        const std::size_t bytes = (pool_mib << 20) + 4096;  // a table of pool_mib MiB rounds up by a bucket
        void* m = mmap(nullptr, bytes + 4096, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
        if (m == MAP_FAILED) return -1;
        Slot sl;
        sl.st.generation = static_cast<std::uint8_t*>(m);
        sl.st.base = static_cast<char*>(m) + 4096;
        sl.st.bytes = bytes;
        sl.busy = true;
        pool.push_back(sl);
        return int(pool.size() - 1);
    };
    if (pipe2(g_chld_pipe, O_NONBLOCK | O_CLOEXEC) != 0) throw InternalError("servizio: pipe2");
    {
        struct sigaction sa {};
        sa.sa_handler = on_sigchld;
        sigemptyset(&sa.sa_mask);
        sa.sa_flags = SA_RESTART | SA_NOCLDSTOP;
        if (sigaction(SIGCHLD, &sa, nullptr) != 0) throw InternalError("servizio: sigaction");
    }
    std::map<pid_t, Running> running;
    std::string buf;
    bool eof = false;
    bool discard_line = false;
    constexpr std::size_t max_line = 1 << 20;
    std::vector<char> chunk(1 << 16);
    auto secs = [](const timeval& t) { return double(t.tv_sec) + double(t.tv_usec) * 1e-6; };
    auto since = [](std::chrono::steady_clock::time_point t) {
        return std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count();
    };
    // A line from a session's control socket (docs/worklog/JOB_CONTINUATION.md).
    auto from_session = [&](pid_t pid, Running& r, const std::string& line) {
        std::istringstream ls(line);
        std::string w;
        ls >> w;
        if (w == "sospeso" && !r.paused && !r.refused) {
            std::string code;
            double u = 0, s = 0;
            std::string rest;
            ls >> code >> u >> s;
            std::getline(ls, rest);  // maxrss minflt majflt memory expansions path closure pending
            std::istringstream rs(rest);
            std::string maxrss, minflt, majflt, extra, x;
            rs >> maxrss >> minflt >> majflt;
            while (rs >> x) extra += " " + x;
            std::cout << "sospeso " << r.tag << ' ' << code << ' ' << u << ' ' << s << ' ' << maxrss << ' ' << since(r.t0) << ' '
                      << minflt << ' ' << majflt << ' ' << r.fork_s << extra << std::endl;
            r.paused = true;
            r.rep_u += u;
            r.rep_s += s;
            if (eof) kill(pid, SIGKILL);  // nobody will continue it
        } else if (w == "rifiuto" && !r.paused && !r.refused) {
            std::string why;
            ls >> why;
            std::cout << "rifiutato " << r.tag << ' ' << (why.empty() ? "-" : why) << std::endl;
            r.refused = true;
        } else {
            // out of the protocol: the session is not trusted to go on
            kill(pid, SIGKILL);
            if (!r.paused && !r.refused) {
                std::cout << "rifiutato " << r.tag << " protocollo" << std::endl;
                r.refused = true;
            }
        }
    };
    auto drain_ctl = [&](pid_t pid, Running& r) {
        if (r.ctl < 0) return;
        char tmp[4096];
        for (;;) {
            const ssize_t n = read(r.ctl, tmp, sizeof tmp);
            if (n < 0 && errno == EINTR) continue;
            if (n > 0) {
                r.in.append(tmp, std::size_t(n));
                continue;
            }
            if (n == 0) {  // the session closed its end (it is ending)
                close(r.ctl);
                r.ctl = -1;
            }
            break;
        }
        std::size_t nl;
        while ((nl = r.in.find('\n')) != std::string::npos) {
            const std::string line = r.in.substr(0, nl);
            r.in.erase(0, nl + 1);
            from_session(pid, r, line);
        }
    };
    for (;;) {
        for (;;) {
            int status = 0;
            struct rusage ru {};
            const pid_t p = wait4(-1, &status, WNOHANG, &ru);
            if (p <= 0) break;
            auto it = running.find(p);
            if (it == running.end()) continue;
            Running& r = it->second;
            drain_ctl(p, r);  // a pause reported just before the end counts
            if (r.ctl >= 0) close(r.ctl);
            const int code = WIFEXITED(status) ? WEXITSTATUS(status) : WIFSIGNALED(status) ? -WTERMSIG(status) : -1;
            if (r.refused) {
                // already reported by `rifiutato`
            } else if (r.paused) {
                std::cout << "chiusa " << r.tag << ' ' << code << std::endl;
            } else {
                std::cout << "fine " << r.tag << ' ' << code << ' ' << std::max(0.0, secs(ru.ru_utime) - r.rep_u) << ' '
                          << std::max(0.0, secs(ru.ru_stime) - r.rep_s) << ' ' << ru.ru_maxrss << ' ' << since(r.t0) << ' '
                          << ru.ru_minflt << ' ' << ru.ru_majflt << ' ' << r.fork_s << std::endl;
            }
            if (r.slot >= 0) pool[std::size_t(r.slot)].busy = false;
            running.erase(it);
        }
        if (eof) {
            for (auto& [pid, r] : running)
                if (r.paused) kill(pid, SIGKILL);  // nobody will continue them
            if (running.empty()) return 0;
        }
        // Wait for a request, for the end of a child (SIGCHLD writes to the
        // self-pipe: a finished job is reported at once, not at the next tick) or
        // for a line from a session.
        std::vector<pollfd> pf = {{g_chld_pipe[0], POLLIN, 0}, {0, POLLIN, 0}};
        std::vector<pid_t> who;
        for (auto& [pid, r] : running)
            if (r.ctl >= 0) pf.push_back({r.ctl, short(POLLIN | (r.out.empty() ? 0 : POLLOUT)), 0}), who.push_back(pid);
        if (eof) pf[1].fd = -1;  // poll ignores negative descriptors
        const int rp = poll(pf.data(), nfds_t(pf.size()), 1000);
        if (rp > 0 && (pf[0].revents & POLLIN)) {
            char drain[64];
            while (read(g_chld_pipe[0], drain, sizeof drain) > 0) {
            }
        }
        if (rp > 0 && !eof && (pf[1].revents & (POLLIN | POLLHUP | POLLERR))) {
            const ssize_t n = read(0, chunk.data(), chunk.size());
            if (n > 0) {
                std::size_t start = 0;
                if (discard_line) {
                    const std::string_view bytes(chunk.data(), std::size_t(n));
                    const auto end = bytes.find('\n');
                    start = end == std::string_view::npos ? std::size_t(n) : end + 1;
                    if (end != std::string_view::npos) discard_line = false;
                }
                buf.append(chunk.data() + start, std::size_t(n) - start);
            }
            else if (n == 0 || errno != EINTR) eof = true;
        }
        for (std::size_t i = 0; rp > 0 && i < who.size(); ++i) {
            auto it = running.find(who[i]);
            if (it == running.end()) continue;
            Running& r = it->second;
            if ((pf[i + 2].revents & POLLOUT) && !r.out.empty()) {
                const ssize_t n = send(r.ctl, r.out.data() + r.sent, r.out.size() - r.sent, MSG_NOSIGNAL);
                if (n > 0) {
                    r.sent += std::size_t(n);
                    if (r.sent == r.out.size()) r.out.clear(), r.sent = 0;
                } else if (n < 0 && errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK) {
                    kill(it->first, SIGKILL);
                    std::cout << "rifiutato " << r.tag << " assente" << std::endl;
                    r.refused = true;
                    r.out.clear();
                }
            }
            if (pf[i + 2].revents & (POLLIN | POLLHUP | POLLERR)) drain_ctl(it->first, r);
        }
        std::size_t nl;
        while ((nl = buf.find('\n')) != std::string::npos) {
            if (nl > max_line) {
                buf.erase(0, nl + 1);
                std::cout << "fine - 2 0 0 0 0" << std::endl;
                continue;
            }
            std::vector<std::string> f = split_tabs(buf.substr(0, nl));
            buf.erase(0, nl + 1);
            const bool job = (f[0] == "lavoro" || f[0] == "sessione") && f.size() >= 4;
            const bool session = f[0] == "sessione" && job;
            const bool cls = f[0] == "classifica" && f.size() == 5;
            const std::string tag = f.size() > 1 ? f[1] : "-";
            if (tag.empty() || tag.find_first_of(" \r\v\f") != std::string::npos) {
                std::cout << "fine - 2 0 0 0 0" << std::endl;
                continue;
            }
            if (job || cls || f[0] == "continua") {
                bool duplicate = false;
                for (const auto& [pid, r] : running) {
                    (void)pid;
                    if (r.tag == tag && !r.refused) duplicate = true;
                }
                if (duplicate) {
                    std::cout << "rifiutato " << tag << " tag_in_uso" << std::endl;
                    continue;
                }
            }
            if (f[0] == "continua" && f.size() >= 5) {
                auto it = running.begin();
                for (; it != running.end(); ++it)
                    if (it->second.tag == f[2] && it->second.paused && !it->second.refused && it->second.ctl >= 0) break;
                if (it == running.end()) {
                    std::cout << "rifiutato " << tag << " assente" << std::endl;
                    continue;
                }
                std::string msg = "continua";
                for (std::size_t i = 3; i < f.size(); ++i) msg += "\t" + f[i];
                msg += "\n";
                Running& r = it->second;
                r.out = std::move(msg);
                r.sent = 0;
                r.tag = tag;
                r.paused = false;
                r.t0 = std::chrono::steady_clock::now();
                r.fork_s = 0;
                std::cout << "avviato " << tag << ' ' << it->first << std::endl;
                continue;
            }
            if (f[0] == "abbandona" && f.size() == 2) {
                bool found = false;
                for (auto& [pid, r] : running)
                    if (r.tag == tag && r.paused && !r.refused) kill(pid, SIGKILL), found = true;  // `chiusa` at its end
                if (!found) std::cout << "chiusa " << tag << " assente" << std::endl;
                continue;
            }
            if (!job && !cls) {
                std::cout << "fine " << tag << " 2 0 0 0 0" << std::endl;  // malformed request: usage error
                continue;
            }
            // A session never takes a table of the pool: the pool is shared memory, and
            // the process that ends an attempt must not write into the paused table.
            const int slot = job && !session ? acquire() : -1;
            int sv[2] = {-1, -1};
            if (session && socketpair(AF_UNIX, SOCK_STREAM, 0, sv) != 0) {
                std::cout << "fine " << tag << " 3 0 0 0 0" << std::endl;
                continue;
            }
            const auto tf = std::chrono::steady_clock::now();
            const pid_t c = fork();
            if (c < 0) {
                if (slot >= 0) pool[std::size_t(slot)].busy = false;
                if (session) close(sv[0]), close(sv[1]);
                std::cout << "fine " << tag << " 3 0 0 0 0" << std::endl;
                continue;
            }
            if (c == 0) {
                signal(SIGCHLD, SIG_DFL);  // the server's handler and self-pipe are not the job's
                close(g_chld_pipe[0]);
                close(g_chld_pipe[1]);
                for (auto& [pid, r] : running)  // the other sessions' sockets belong to the server only
                    if (r.ctl >= 0) close(r.ctl);
                if (session) close(sv[0]);
                prctl(PR_SET_PDEATHSIG, SIGKILL);
                if (getppid() != me) _exit(99);
                const int fo = job ? open(f[2].c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644) : open("/dev/null", O_WRONLY);
                const int fe = open((job ? f[3] : f[4]).c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
                if (fo < 0 || fe < 0 || dup2(fo, 1) < 0 || dup2(fe, 2) < 0) _exit(2);
                close(fo);
                close(fe);
                int code = 3;
                try {
                    if (job) {
                        if (slot >= 0) tt_set_storage(&pool[std::size_t(slot)].st);
                        std::vector<std::string> args{argv[0], "risolvi"};
                        args.insert(args.end(), f.begin() + 4, f.end());
                        code = serve_job(*inst, a, std::move(args), session ? sv[1] : -1);
                    } else {
                        code = serve_classify(*inst, f[2], f[3]);
                    }
                } catch (const UsageError& e) {
                    std::cerr << "errore d'uso: " << e.what() << "\n";
                    code = 2;
                } catch (const std::exception& e) {
                    std::cerr << "errore interno: " << e.what() << "\n";
                    code = 3;
                }
                std::cout.flush();
                std::cerr.flush();
                _exit(code);
            }
            const auto now = std::chrono::steady_clock::now();
            Running r;
            r.tag = tag;
            r.t0 = tf;
            r.fork_s = std::chrono::duration<double>(now - tf).count();
            r.slot = slot;
            if (session) {
                close(sv[1]);
                fcntl(sv[0], F_SETFL, O_NONBLOCK);
                fcntl(sv[0], F_SETFD, FD_CLOEXEC);
                r.ctl = sv[0];
            }
            running[c] = std::move(r);
            std::cout << "avviato " << tag << ' ' << c << std::endl;
        }
        if (buf.size() > max_line) {
            buf.clear();
            discard_line = true;
            std::cout << "fine - 2 0 0 0 0" << std::endl;
        }
    }
}

int real_main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "uso: dama_solver risolvi|lotto|banale|classifica|conta|raggiungibili|selftest ...\n";
        return 2;
    }
    const std::string cmd = argv[1];
    try {
#ifdef SOLVER_PARALLEL
        if (cmd != "risolvi") throw UsageError("parallel pilot supports risolvi only");
#endif
        if (cmd == "risolvi") return cmd_risolvi(argc, argv);
        if (cmd == "lotto") return cmd_lotto(argc, argv);
        if (cmd == "banale") return cmd_banale(argc, argv);
        if (cmd == "classifica") return cmd_classifica(argc, argv);
        if (cmd == "conta") return cmd_conta(argc, argv);
        if (cmd == "raggiungibili") return cmd_raggiungibili(argc, argv);
        if (cmd == "selftest") return run_selftest(argc > 2 ? argv[2] : "");
        if (cmd == "confronta-figli") {
            if (argc < 3) throw UsageError("confronta-figli <n> [<seme>]");
            return run_children_check(to_u64(argv[2], "n"), argc > 3 ? to_u64(argv[3], "seme") : 1);
        }
        if (cmd == "campiona") return cmd_campiona(argc, argv);
        if (cmd == "servizio") return cmd_servizio(argc, argv);
        if (cmd == "campiona-gioco") return cmd_campiona_gioco(argc, argv);
        std::cerr << "sottocomando sconosciuto: " << cmd << "\n";
        return 2;
    } catch (const UsageError& e) {
        std::cerr << "errore d'uso: " << e.what() << "\n";
        return 2;
    } catch (const InternalError& e) {
        std::cerr << "errore interno: " << e.what() << "\n";
        return 3;
    } catch (const std::exception& e) {
        std::cerr << "errore interno: " << e.what() << "\n";
        return 3;
    }
}

struct MainArgs {
    int argc;
    char** argv;
    int ret;
};

void* thread_main(void* p) {
    auto* m = static_cast<MainArgs*>(p);
    m->ret = real_main(m->argc, m->argv);
    return nullptr;
}

}  // namespace

int main(int argc, char** argv) {
    // The MID recursion can be deep (3.7): run everything on a thread with a
    // large stack (1 GiB of address space, touched only as needed).
    MainArgs m{argc, argv, 3};
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, std::size_t(1) << 30);
    pthread_t th;
    if (pthread_create(&th, &attr, thread_main, &m) != 0) return real_main(argc, argv);
    pthread_join(th, nullptr);
    return m.ret;
}
