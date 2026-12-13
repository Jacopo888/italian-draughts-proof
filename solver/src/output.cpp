// output.cpp - run_job: the whole job of SOLVER 2 (search, extraction 6,
// writing 6.7, self-check 6.8, children certificates 6.9, files of 2.8).
#include "job.hpp"
#ifdef SOLVER_PAR_PROFILE
#include "par_profile.hpp"
#endif
#include "libro_guida.hpp"

#include "rules_hash.hpp"
#include "selfcheck.hpp"
#include "tratto.hpp"
#ifdef SOLVER_PAR_PROFILE
#include "parallel.hpp"
#endif

#include <algorithm>
#include <ctime>
#include <cstdlib>
#include <fstream>
#include <filesystem>
#include <sstream>
#include <sys/resource.h>
#include <unistd.h>
#ifdef SOLVER_PARALLEL
#include "sha256_veloce.hpp"

#include <array>
#include <condition_variable>
#include <cstring>
#include <future>
#include <mutex>
#include <thread>
#include <fcntl.h>
#include <sys/stat.h>
#endif

#ifndef SOLVER_BUILD_INFO
#define SOLVER_BUILD_INFO "unknown"
#endif

namespace solver {

void locate_expansion_counter(const std::string& dir, const Stats& st) {
    const char* enabled = std::getenv("DAMA_GESTORE_CONTABILITA");
    if (!enabled || std::string(enabled) != "1") return;
    std::ofstream f(dir + "/contatore.txt");
    f << getpid() << ' ' << reinterpret_cast<std::uintptr_t>(&st.espansioni) << ' ' << st.espansioni << '\n';
}

std::string executable_hash() {
    static std::string h = [] {
        try {
            return sha256_hex(read_file("/proc/self/exe"));
        } catch (...) {
            return std::string(64, '0');
        }
    }();
    return h;
}

namespace {

struct CpuTimes {
    u64 user = 0, sys = 0;  // microseconds
};
// CPU of the job's process. A process forked from a paused session to write the
// files of an attempt (docs/worklog/JOB_CONTINUATION.md) starts with zero usage:
// the session's usage at the fork is added (set_cpu_base), so that the counters
// are the job's as in a process that ran the attempt alone.
u64 g_cpu_base_user = 0, g_cpu_base_sys = 0;
CpuTimes cpu_times() {
    rusage r{};
    getrusage(RUSAGE_SELF, &r);
    return {g_cpu_base_user + u64(r.ru_utime.tv_sec) * 1000000 + u64(r.ru_utime.tv_usec),
            g_cpu_base_sys + u64(r.ru_stime.tv_sec) * 1000000 + u64(r.ru_stime.tv_usec)};
}

std::string eps_text(const Config& c) { return std::to_string(c.eps_a) + "/" + std::to_string(c.eps_b); }
std::string lim(u64 v) { return v ? std::to_string(v) : std::string("illimitato"); }
std::string lim(double v) {
    if (v < 0) return "illimitato";
    std::ostringstream o;
    o << v;
    return o.str();
}

// Writing-error injection (10.7), applied to the extracted certificate.
void inject_write_error(Certificate& c, Instance& inst, const std::string& kind) {
    if (kind.empty()) return;
    std::unordered_set<Key, KeyHash> cov;
    for (const auto& r : c.records) cov.insert(r.key);
    for (const auto& e : c.exits) cov.insert(e.key);
    std::vector<Key> F;
    if (kind == "testimone") {
        for (auto& r : c.records) {
            if (r.genre != Genre::Scelta) continue;
            inst.successors(r.key, F);
            for (const Key& s : F)
                if (!cov.count(s)) {
                    r.witness = s;  // legal, not covered: E_TESTIMONE_FUORI
                    return;
                }
            for (const auto& o : c.records)
                if (std::find(F.begin(), F.end(), o.key) == F.end()) {
                    r.witness = o.key;  // covered, illegal: E_TESTIMONE_ILLEGALE
                    return;
                }
        }
    } else if (kind == "rango") {
        std::unordered_map<Key, std::size_t, KeyHash> idx;
        for (std::size_t i = 0; i < c.records.size(); ++i) idx[c.records[i].key] = i;
        for (auto& r : c.records) {
            if (r.genre == Genre::Scelta) {
                auto it = idx.find(r.witness);
                if (it != idx.end()) {
                    r.rank = c.records[it->second].rank;  // E_RANGO_NON_DECRESCENTE
                    return;
                }
            } else if (r.genre == Genre::Tutte) {
                inst.successors(r.key, F);
                for (const Key& s : F) {
                    auto it = idx.find(s);
                    if (it != idx.end()) {
                        r.rank = c.records[it->second].rank;
                        return;
                    }
                }
            }
        }
    } else if (kind == "successore") {
        std::unordered_map<Key, std::size_t, KeyHash> idx;
        for (std::size_t i = 0; i < c.records.size(); ++i) idx[c.records[i].key] = i;
        for (const auto& r : c.records) {
            if (r.genre != Genre::Tutte) continue;
            inst.successors(r.key, F);
            for (const Key& s : F) {
                auto it = idx.find(s);
                if (it != idx.end() && !(s == c.root)) {
                    c.records.erase(c.records.begin() + std::ptrdiff_t(it->second));  // E_RISPOSTA_MANCANTE
                    return;
                }
            }
        }
    } else if (kind == "foglia") {
        // a PERDE `foglia` on a node whose loss label is not certified
        for (auto& r : c.records) {
            Classification cl = inst.classify(r.key);
            if (cl.kind == ClassKind::Foglia && !cl.cert) {
                r.genre = Genre::Foglia;
                c.db = inst.db_identity();
                return;
            }
        }
        for (auto& r : c.records) {
            if (r.genre != Genre::Foglia) {
                r.genre = Genre::Foglia;
                c.db = inst.db_identity();
                if (c.db.kind == DbKind::Nessuno) c.db = DbIdentity{inst.abstract() ? DbKind::Grafo : DbKind::Nessuno, ""};
                return;
            }
        }
    }
}

#ifdef SOLVER_PARALLEL
// The whole file in one read of its size (read_file goes through a string stream: several
// copies of a certificate of hundreds of MB).
std::string read_whole_file(const std::string& path) {
    const int fd = ::open(path.c_str(), O_RDONLY);
    if (fd < 0) throw std::runtime_error("impossibile leggere " + path);
    struct stat info {};
    if (::fstat(fd, &info) != 0) {
        ::close(fd);
        throw std::runtime_error("impossibile leggere " + path);
    }
    std::string out(std::size_t(info.st_size), '\0');
    std::size_t done = 0;
    while (done < out.size()) {
        const ssize_t r = ::read(fd, out.data() + done, out.size() - done);
        if (r <= 0) {
            ::close(fd);
            throw std::runtime_error("errore di lettura su " + path);
        }
        done += std::size_t(r);
    }
    char extra;
    const bool longer = ::read(fd, &extra, 1) > 0;  // grown since fstat: read it the slow way
    ::close(fd);
    return longer ? read_file(path) : out;
}
#endif

struct Written {
    std::string file, hash;
    bool binary = false;
    std::string selfcheck;  // "" = OK
    u64 bytes = 0;
};

#ifdef SOLVER_PARALLEL
// Binary certificate with several threads (docs/worklog/SERIAL_TAIL.md): the file is written
// while it is encoded (a writer thread follows the encoder's file-hash pass) and re-read from the
// file while it is written (a reader thread follows the writer through a second descriptor of the
// same file and hashes what it reads). So the two sequential passes of the file hash, the writer's
// and the self-check's, run at the same time. The self-check then gets the bytes re-read from the
// file and the reader's verdict on their file hash; everything else as in write_and_check.
Written write_and_check_streamed(const Certificate& c, Instance& inst, const Lemmas* lemmas, const Config& cfg,
                                 const std::string& dir, const std::string& base, Stats& st, bool rename_on_fail) {
    Written w;
    w.binary = true;
    w.file = base + ".bin";
    const std::string path = dir + "/" + w.file, tmp = path + ".tmp";
    const auto t0 = Clock::now();
    const int wfd = ::open(tmp.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (wfd < 0) throw std::runtime_error("impossibile scrivere " + tmp);
    const int rfd = ::open(tmp.c_str(), O_RDONLY);
    if (rfd < 0) {
        ::close(wfd);
        throw std::runtime_error("impossibile leggere " + tmp);
    }
    struct Pipe {
        std::mutex m;
        std::condition_variable cv;
        const char* data = nullptr;
        u64 total = 0, ready = 0, written = 0;
        bool encoded = false, stop = false;
        std::string error;
    } p;
    std::string back;
    std::array<std::uint8_t, 32> reread_hash{};
    auto fail = [&](const std::string& e) {
        std::lock_guard l(p.m);
        if (p.error.empty()) p.error = e;
        p.stop = true;
        p.cv.notify_all();
    };
    auto error = [&] {
        std::lock_guard l(p.m);
        return p.error;
    };
    std::thread writer([&] {
        u64 done = 0;
        for (;;) {
            const char* data;
            u64 upto;
            {
                std::unique_lock l(p.m);
                p.cv.wait(l, [&] { return p.stop || p.ready > done || (p.encoded && done == p.total); });
                if (p.stop || (p.encoded && done == p.total)) return;
                data = p.data, upto = p.ready;
            }
            while (done < upto) {
                const ssize_t n = ::pwrite(wfd, data + done, upto - done, off_t(done));
                if (n <= 0) return fail("errore di scrittura su " + tmp);
                done += u64(n);
            }
            std::lock_guard l(p.m);
            p.written = done;
            p.cv.notify_all();
        }
    });
    std::thread reader([&] {
        sha::Hasher h;
        u64 pos = 0, total = 0;
        for (;;) {
            u64 upto;
            {
                std::unique_lock l(p.m);
                p.cv.wait(l, [&] { return p.stop || p.written > pos || (p.encoded && p.written == p.total && pos == p.total); });
                if (p.stop) return;
                if (!total) {
                    total = p.total;
                    l.unlock();
                    back.assign(total, '\0');
                    l.lock();
                }
                if (p.encoded && pos == p.total) break;
                upto = p.written;
            }
            while (pos < upto) {  // re-read from the file what the writer has written (6.8)
                const ssize_t n = ::pread(rfd, back.data() + pos, upto - pos, off_t(pos));
                if (n <= 0) return fail("errore di lettura su " + tmp);
                const u64 hashed_end = std::min(pos + u64(n), total - 32);  // the file hash covers all but its field
                if (hashed_end > pos) h.update(back.data() + pos, hashed_end - pos);
                pos += u64(n);
            }
        }
        reread_hash = h.finish();
    });
    std::string bytes;
    try {
        bytes = write_binary(c, cfg.threads, [&](const char* data, u64 n, u64 total) {
            std::lock_guard l(p.m);
            p.data = data, p.total = total, p.ready = n;
            p.cv.notify_all();
        });
        TRATTO("scrittura_codifica");
        std::lock_guard l(p.m);
        p.data = bytes.data(), p.total = bytes.size(), p.ready = bytes.size(), p.encoded = true;
        p.cv.notify_all();
    } catch (...) {
        fail("codifica interrotta");
        writer.join();
        reader.join();
        ::close(wfd);
        ::close(rfd);
        throw;
    }
    writer.join();
    if (const std::string e = error(); !e.empty()) {
        reader.join();
        ::close(wfd);
        ::close(rfd);
        throw std::runtime_error(e);
    }
    ::fsync(wfd);
    ::close(wfd);
    if (std::rename(tmp.c_str(), path.c_str()) != 0) {
        fail("rinomina fallita: " + path);
        reader.join();
        ::close(rfd);
        throw std::runtime_error("rinomina fallita: " + path);
    }
    st.tempo_scrittura += micros_since(t0);
    TRATTO("scrittura_file");
    w.bytes = bytes.size();
    std::string().swap(bytes);  // the self-check reads the file, never this copy
    const auto t1 = Clock::now();
    reader.join();
    ::close(rfd);
    if (const std::string e = error(); !e.empty()) throw std::runtime_error(e);
    w.hash = content_hash(back, true);
    TRATTO("autoverifica_rilettura");
    const bool file_hash_ok =
        back.size() >= 32 && std::memcmp(reread_hash.data(), back.data() + back.size() - 32, 32) == 0;
    u64 n = 0;
    w.selfcheck = self_check_binary_reread(back, file_hash_ok, inst, lemmas, c.np, c.goal, c.root, n, cfg.threads);
    st.autoverifica_record += n;
    st.tempo_autoverifica += micros_since(t1);
    TRATTO("autoverifica");
    if (!w.selfcheck.empty() && rename_on_fail) {
        const std::string rej = base + ".rifiutato.bin";
        std::filesystem::rename(path, dir + "/" + rej);
        w.file = rej;
    }
    return w;
}
#endif

Written write_and_check(const Certificate& c, Instance& inst, const Lemmas* lemmas, const Config& cfg,
                        const std::string& dir, const std::string& base, Stats& st, bool rename_on_fail = true) {
#ifdef SOLVER_PARALLEL
    if (!inst.abstract() && cfg.threads > 1 &&
        (cfg.formato == "binario" || (cfg.formato == "auto" && c.records.size() + c.exits.size() > 1000000)))
        return write_and_check_streamed(c, inst, lemmas, cfg, dir, base, st, rename_on_fail);
#endif
    Written w;
    bool binary = false;
    if (!inst.abstract()) {
        if (cfg.formato == "binario") binary = true;
        else if (cfg.formato == "auto") binary = c.records.size() + c.exits.size() > 1000000;
    }
    auto t0 = Clock::now();
#ifdef SOLVER_PARALLEL
    std::string bytes = binary ? write_binary(c, cfg.threads) : write_text(c, inst);
#else
    const std::string bytes = binary ? write_binary(c) : write_text(c, inst);
#endif
    TRATTO("scrittura_codifica");
    w.binary = binary;
    w.file = base + (binary ? ".bin" : ".txt");
    write_file_atomic(dir + "/" + w.file, bytes);
    st.tempo_scrittura += micros_since(t0);
    TRATTO("scrittura_file");
    w.bytes = bytes.size();
    auto t1 = Clock::now();
#ifdef SOLVER_PARALLEL
    std::string().swap(bytes);  // the self-check reads the file, never this copy
    const std::string back = read_whole_file(dir + "/" + w.file);  // re-read from the file (6.8)
#else
    const std::string back = read_file(dir + "/" + w.file);  // re-read from the file (6.8)
#endif
    w.hash = content_hash(back, binary);
    TRATTO("autoverifica_rilettura");
    u64 n = 0;
#ifdef SOLVER_PARALLEL
    w.selfcheck = self_check(back, binary, inst, lemmas, c.np, c.goal, c.root, n, cfg.threads);
#else
    w.selfcheck = self_check(back, binary, inst, lemmas, c.np, c.goal, c.root, n);
#endif
    st.autoverifica_record += n;
    st.tempo_autoverifica += micros_since(t1);
    TRATTO("autoverifica");
    if (!w.selfcheck.empty() && rename_on_fail) {
        const std::string rej = base + ".rifiutato" + (binary ? ".bin" : ".txt");
        std::filesystem::rename(dir + "/" + w.file, dir + "/" + rej);
        w.file = rej;
    }
    return w;
}

}  // namespace

void process_cpu_micros(u64& user, u64& sys) {
    const CpuTimes c = cpu_times();
    user = c.user;
    sys = c.sys;
}
void set_cpu_base(u64 user, u64 sys) {
    g_cpu_base_user = user;
    g_cpu_base_sys = sys;
}

std::string config_text(const Config& cfg, const Instance& inst, const Key& root, const Lemmas* lemmas,
                        const JobOptions& opt) {
    std::ostringstream o;
    o << "CONFIGURAZIONE-RISOLUTORE 1\n";
    o << "radice " << inst.text(root) << "\n";
    o << "obiettivo " << side_char(cfg.goal) << "\n";
    o << "istanza " << (inst.abstract() ? "astratta" : "dama") << "\n";
    o << "modo " << (cfg.mode_certo ? "certo" : "indizi") << "\n";
    o << "certifica_perde " << (cfg.certifica_perde ? "si" : "no") << "\n";
    o << "max_espansioni " << lim(cfg.max_espansioni) << "\n";
    o << "max_secondi " << lim(cfg.max_secondi) << "\n";
    o << "max_secondi_totali " << lim(cfg.max_secondi_totali) << "\n";
    o << "max_espansioni_estrazione "
      << (cfg.max_espansioni_estrazione ? std::to_string(cfg.max_espansioni_estrazione)
                                        : (cfg.max_espansioni ? std::to_string(std::max<u64>(10000, cfg.max_espansioni / 10))
                                                              : std::string("illimitato")))
      << "\n";
    o << "max_secondi_estrazione "
      << (cfg.max_secondi_estrazione >= 0 ? lim(cfg.max_secondi_estrazione)
                                          : (cfg.max_secondi >= 0 ? lim(cfg.max_secondi / 10) : std::string("illimitato")))
      << "\n";
    o << "mib_tabella " << cfg.mib_tabella << "\n";
    if (cfg.tabella_crescente) o << "tabella_crescente " << cfg.tabella_crescente << "\n";
    if (cfg.mib_tabella_max)  // only when the size comes from the budget (old files unchanged otherwise)
        o << "mib_tabella_max " << cfg.mib_tabella_max << " byte_per_espansione " << TABLE_BYTES_PER_EXPANSION
          << " minimo " << TABLE_MIB_MIN << " multiplo " << TABLE_MIB_STEP << "\n";
    if (cfg.espansioni_tabella)  // only with --espansioni-tabella (old files unchanged otherwise)
        o << "espansioni_tabella " << cfg.espansioni_tabella << "\n";
    o << "mib_successori " << cfg.mib_successori << "\n";
    o << "cache_profondita " << cfg.cache_profondita << "\n";
    o << "lettore_db " << inst.db_reader() << "\nbatch_db " << (inst.db_batch() ? "si" : "no") << "\n";
    o << "stati_incrementali " << (cfg.stati_incrementali ? "si" : "no") << "\n";
    o << "iniz " << (cfg.iniz_mobilita ? "mobilita" : "costante") << "\n";
    {
        const auto& L = cfg.lab;
        static const char* mob[] = {"no", "entrambi", "or", "and"};
        static const char* val[] = {"no", "materiale", "quiete"};
        o << "lab_mobilita " << mob[L.mobilita] << " tetto " << L.mob_tetto << " scala " << L.mob_scala << "\n";
        o << "lab_valutazione " << val[L.valutazione] << " a " << L.val_a << " b " << L.val_b << "\n";
        o << "lab_profondita " << L.profondita << "\n";
        o << "lab_rimescolo " << L.rimescolo << " fattore " << L.rimescolo_fattore << "\n";
        o << "lab_tca_limite " << L.tca_limite << " stretto " << (L.tca_stretto ? "si" : "no") << "\n";
        o << "lab_parita " << (L.parita_progresso ? "progresso" : "ordine") << "\n";
        if (L.pezzi_a)  // only when on (old files unchanged otherwise)
            o << "lab_pezzi " << L.pezzi_a << "/" << L.pezzi_b << " soglia " << L.pezzi_soglia << "\n";
        if (L.pezzi_dn_a) o << "lab_pezzi_dn " << L.pezzi_dn_a << "/" << L.pezzi_dn_b << " soglia " << L.pezzi_soglia << "\n";
        if (cfg.lab2.modello)  // docs/worklog/LAB_2_LEARNED_ESTIMATES.md: the model by content, and its temperature
            o << "lab2_modello " << cfg.lab2.modello->hash << " tau " << cfg.lab2.tau_a << "/" << cfg.lab2.tau_b << "\n";
        if (cfg.libro)  // docs/worklog/BOOK_AS_GUIDE.md: the hint file by content, and its parameters
            o << "libro_suggerimenti " << cfg.libro->hash << " voci " << cfg.libro->voci << " passo " << cfg.libro->passo
              << " fattore " << cfg.libro->fattore << " livelli " << cfg.libro->livelli << "\n";
        o << "diagnosi " << (L.diagnosi ? "si" : "no") << "\n";
    }
    o << "invecchiamento_tt " << (cfg.invecchiamento_tt ? "si" : "no") << "\n";
    o << "chiusura_periodica " << cfg.chiusura_periodica << "\n";
    o << "voci_tabella " << (cfg.voci_tabella ? std::to_string(cfg.voci_tabella) : std::string("-")) << "\n";
    o << "mib_archivio " << cfg.mib_archivio << "\n";
    o << "max_pendenti " << cfg.max_pendenti << "\n";
    o << "max_nodi_chiusura " << (cfg.max_nodi_chiusura ? std::to_string(cfg.max_nodi_chiusura) : std::string("da_mib_archivio")) << "\n";
    o << "memoria_dichiarata " << (cfg.memoria_dichiarata ? std::to_string(cfg.memoria_dichiarata) : std::string("-")) << "\n";
    o << "epsilon " << eps_text(cfg) << "\n";
    o << "valutazione " << (cfg.immediate ? "immediata" : "differita") << "\n";
    o << "tca " << (cfg.tca ? "si" : "no") << "\n";
    o << "guardia " << cfg.guardia << "\n";
    o << "espansioni_forzate " << cfg.espansioni_forzate << "\n";
    o << "chiusura_finale " << (cfg.chiusura_finale ? "si" : "no") << "\n";
    if (!cfg.archivio_leggi.empty()) {
        // Content identity, including outside the manager's content-addressed store. Where the
        // job writes its own file (--archivio-scrivi) is an output location, as --uscita.
        o << "archivio_leggi";
        std::size_t a = 0;
        while (a <= cfg.archivio_leggi.size()) {
            const auto b = std::min(cfg.archivio_leggi.find(',', a), cfg.archivio_leggi.size());
            if (b > a) o << ' ' << std::filesystem::path(cfg.archivio_leggi.substr(a, b - a)).filename().string();
            a = b + 1;
        }
        o << "\narchivio_impronte";
        for (const auto& h : cfg.archivio_impronte) o << ' ' << h;
        o << "\n";
    }
    if (cfg.resoconto)  // only when not `completo` (old files unchanged otherwise)
        o << "resoconto " << (cfg.resoconto == 1 ? "leggero" : "finale") << "\n";
    o << "certificati_figli " << (cfg.certificati_figli ? "si" : "no") << "\n";
    o << "profondita_dati " << cfg.profondita_dati << "\n";
    o << "formato " << cfg.formato << "\n";
    o << "controlli_interni " << (cfg.controlli_interni ? "si" : "no") << "\n";
    o << "max_profondita " << cfg.max_profondita << "\n";
    o << "max_attivazioni " << lim(cfg.max_attivazioni) << "\n";
    o << "max_ricerche_supplementari " << cfg.max_ricerche_supplementari << "\n";
    o << "iniz " << (cfg.iniz_casuale < 0 ? std::string("base") : "casuale_seme_" + std::to_string(cfg.iniz_casuale)) << "\n";
    if (cfg.togli_archivio > 0) o << "test_togli_archivio " << cfg.togli_archivio << " seme " << cfg.togli_seme << "\n";
    if (!cfg.mutazione.empty()) o << "test_mutazione " << cfg.mutazione << "\n";
    if (!cfg.errore_scrittura.empty()) o << "test_errore_scrittura " << cfg.errore_scrittura << "\n";
    if (cfg.estrazione_ingenua) o << "test_estrazione_ingenua si\n";
    o << "regole " << kRulesHashHex << "\n";
    o << "database " << inst.db_identity().text() << "\n";
    o << "database_cartella " << inst.db_directory() << "\n";
    o << "eseguibile " << executable_hash() << "\n";
    o << "compilazione " << SOLVER_BUILD_INFO << "\n";
    o << "lemmi " << (lemmas ? lemmas->file_hash() : std::string("-")) << "\n";
    o << "pacchetto_lemmi " << opt.lemma_package << "\n";
    char host[256] = {0};
    gethostname(host, sizeof(host) - 1);
    o << "macchina " << host << "\n";
    std::time_t now = std::time(nullptr);
    char buf[64];
    std::strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", std::gmtime(&now));
    o << "data " << buf << "\n";
    o << "riga_di_comando " << opt.command_line << "\n";
    std::string body = o.str();
    return body + "impronta " + sha256_hex(body) + "\n";
}

namespace {

std::string esito_text(const Instance& inst, const Key& root, const Config& cfg, bool mode_certo, const JobResult& jr) {
    std::ostringstream o;
    o << "ESITO-RISOLUTORE 1\n";
    o << "radice " << inst.text(root) << "\n";
    o << "obiettivo " << side_char(cfg.goal) << "\n";
    o << "modo " << (mode_certo ? "certo" : "indizi") << "\n";
    o << "esito " << esito_name(jr.esito) << "\n";
    if (jr.esito == Esito::Ignoto) o << "motivo " << jr.motivo << "\n";
    if (jr.cert_file != "-")
        o << "certificato " << jr.cert_file << " sha256 " << jr.cert_hash << " record " << jr.records << " uscite "
          << jr.exits << " formato " << (jr.binary ? "binario" : "testo") << "\n";
    if (jr.selfcheck != "-") o << "autoverifica " << jr.selfcheck << "\n";
    std::string body = o.str();
    return body + "impronta " + sha256_hex(body) + "\n";
}

// Config::resoconto leggero (docs/worklog/ENGINE_DIAGNOSIS.md): the files of an attempt whose search
// budget is exhausted, written at the stop point. esito.txt says IGNOTO
// budget_espansioni; figli.txt has the numbers of the root and of its children as they
// are (Session::light_child_data); statistiche.txt the counters of the search so far, on a
// copy (the session's own counters are not touched: a continued job must count as the
// job run from the start). No final closure, no certificate, no children certificates.
// The same code runs in a job that ends here and in a session that pauses here, so the two
// write the same files but for times and memory.
class LightFiles : public LightReport {
public:
    LightFiles(Instance& inst, const Lemmas* lemmas, const Config& cfg, const Key& root, const JobOptions& opt,
               CpuTimes cpu0, u64 fsync0)
        : inst_(inst), lemmas_(lemmas), cfg_(cfg), root_(root), opt_(opt), cpu0_(cpu0), fsync0_(fsync0) {}

    void write(Session& s) override {
        if (!opt_.full_files) return;
        const std::string d = opt_.dir + "/" + opt_.prefix;
        Stats st = s.st;  // a copy: nothing below may change the job's counters
        st.tempo_ricerca += s.live_search_micros();
        st.memoria_tabella_residente = s.tt.resident_bytes();
        st.memoria_archivio_allocata = s.arch.allocated_bytes();
        st.memoria_tabella_condivisa = s.tt.external_bytes();
        st.memoria_picco_rss = peak_rss_bytes();
        st.tempo_totale = micros_since(s.t_start);
        write_file_atomic(d + "figli.txt", s.light_child_data(root_));
        write_file_atomic(d + "configurazione.txt", config_text(cfg_, inst_, root_, lemmas_, opt_));
        st.tempo_fsync = fsync_micros() - fsync0_;
        const CpuTimes cpu1 = cpu_times();
        st.tempo_cpu_utente = cpu1.user - cpu0_.user;
        st.tempo_cpu_sistema = cpu1.sys - cpu0_.sys;
        write_file_atomic(d + "statistiche.txt", st.text());
        if (cfg_.lab.diagnosi) write_file_atomic(d + "diagnosi.txt", s.diag_text());
        JobResult jr;
        jr.esito = Esito::Ignoto;
        jr.motivo = "budget_espansioni";
        write_file_atomic(d + "esito.txt", esito_text(inst_, root_, cfg_, s.mode_certo, jr));
        fsync0_ = fsync_micros();  // the next attempt of a continued session counts its own
    }

private:
    Instance& inst_;
    const Lemmas* lemmas_;
    const Config& cfg_;
    const Key& root_;
    const JobOptions& opt_;
    CpuTimes cpu0_;
    u64 fsync0_;
};

}  // namespace

JobResult run_job(Instance& inst, const Lemmas* lemmas, const Config& cfg, const Key& root, const JobOptions& opt) {
    JobResult jr;
    Stats& st = jr.stats;
    inst.set_stats(&st);
    if (!cfg.check_budget()) throw UsageError("budget: almeno uno tra --max-espansioni e --max-secondi deve essere finito");
    const u64 fsync0 = fsync_micros();
    const CpuTimes cpu0 = cpu_times();
#ifdef SOLVER_PAR_PROFILE
    parprof::phase("instance_ready");
#endif
    Session s(cfg, inst, lemmas, st);
#ifdef SOLVER_PAR_PROFILE
    parprof::phase("session_ready");
#endif
    locate_expansion_counter(opt.dir, st);
    st.database_indice_byte = inst.db_index_bytes();
    if (cfg.memoria_dichiarata) {
        __extension__ typedef unsigned __int128 MemorySize;
        const MemorySize need = s.tt.maximum_bytes() + ((MemorySize(cfg.mib_archivio) + cfg.mib_successori) << 20) +
                                MemorySize(cfg.max_pendenti) * PEND_BYTES_PER_ELEM + st.database_indice_byte + (64ULL << 20);
        if (need > (MemorySize(cfg.memoria_dichiarata) << 20))
            throw UsageError("memoria dichiarata insufficiente: servono almeno " +
                             std::to_string(static_cast<u64>(std::min<MemorySize>(UINT64_MAX, need >> 20))) + " MiB");
    }
    if (!cfg.archivio_leggi.empty()) {  // docs/worklog/ENGINE_DIAGNOSIS.md: results of other jobs (experiment)
        u64 records = 0, hints = 0;
        std::size_t a = 0, index = 0;
        while (a <= cfg.archivio_leggi.size()) {
            const std::size_t b = std::min(cfg.archivio_leggi.find(',', a), cfg.archivio_leggi.size());
            if (b > a) {
                const auto [r, h] = s.load_external(cfg.archivio_leggi.substr(a, b - a), cfg.archivio_impronte.at(index++));
                records += r, hints += h;
            }
            a = b + 1;
        }
        std::fprintf(stderr, "archivio esterno: %llu record NON_PERDE, %llu indizi\n", (unsigned long long)records,
                     (unsigned long long)hints);
    }
    s.suspender = opt.suspender;
    LightFiles light(inst, lemmas, cfg, root, opt, cpu0, fsync0);
    s.light_report = &light;
#ifdef SOLVER_PARALLEL
    // Resident pages of the table (statistics only): mincore over the whole table takes seconds
    // on a 48 GiB table; it runs on its own thread during the tail. The table is fixed in the
    // parallel worker: nothing reallocates it meanwhile.
    std::future<u64> tt_resident;
#endif
    RootResult res;
    try {
#ifdef SOLVER_PAR_PROFILE
        if (const char* path = std::getenv("DAMA_SERA_REPLAY")) res = ParallelTeam::replay(s, root, path);
        else
#endif
        res = s.solve(root);
        TRATTO("ricerca_resa");
#ifdef SOLVER_PARALLEL
        tt_resident = std::async(std::launch::async, [&s] { return s.tt.resident_bytes(); });
#endif
    } catch (const LightStop&) {
        // Config::resoconto leggero: the files of the attempt are already written (LightFiles)
        jr.esito = Esito::Ignoto;
        jr.motivo = "budget_espansioni";
        jr.exit_code = 4;
        inst.set_stats(nullptr);
        prof::report(stderr, st.espansioni);
        return jr;
    }
    jr.esito = res.esito;
    jr.motivo = res.motivo;
    const std::string P = opt.prefix;
    PROF_SCOPE(estrazione);

    if (res.esito == Esito::NonPerde || res.esito == Esito::Perde) {
        auto te = Clock::now();
        if (cfg.togli_archivio > 0) s.inject_missing(cfg.togli_archivio, cfg.togli_seme);
        Certificate c;
        std::string why;
        bool ok = false;
        try {
            ok = s.extract(root, res.esito == Esito::NonPerde, c, why);
        } catch (Interrupt& i) {
            why = "estrazione_fallita";
        }
        st.tempo_estrazione += micros_since(te);
        TRATTO("estrazione");
#ifdef SOLVER_PAR_PROFILE
        parprof::phase("extraction_end");
#endif
        if (!ok) {
            jr.esito = Esito::Ignoto;
            jr.motivo = why.empty() ? "estrazione_fallita" : why;
        } else {
            inject_write_error(c, inst, cfg.errore_scrittura);
            Written w = write_and_check(c, inst, lemmas, cfg, opt.dir, P + "certificato", st);
#ifdef SOLVER_PAR_PROFILE
            parprof::phase("certificate_written_checked");
#endif
            jr.cert_file = w.file;
            jr.cert_hash = w.hash;
            jr.records = c.records.size();
            jr.exits = c.exits.size();
            jr.binary = w.binary;
            st.certificato_byte = w.bytes;
            st.certificato_formato_binario = w.binary ? 1 : 0;
            st.certificato_impronta = w.hash;
            if (w.selfcheck.empty()) {
                jr.selfcheck = "OK";
                st.autoverifica_esito = 1;
                jr.exit_code = 0;
            } else {
                jr.selfcheck = "FALLITA " + w.selfcheck;
                jr.esito = Esito::Ignoto;
                jr.motivo = "autoverifica_fallita";
                jr.exit_code = 3;
            }
        }
    }
    if (jr.exit_code != 0 && jr.exit_code != 3) jr.exit_code = 4;

    // what the search used, before the children certificates (which only read the archive)
#ifdef SOLVER_PARALLEL
    st.memoria_tabella_residente = tt_resident.get();
#else
    st.memoria_tabella_residente = s.tt.resident_bytes();
#endif
#ifdef SOLVER_PARALLEL
    st.memoria_archivio_allocata = s.arch.allocated_bytes() + (s.team_archive ? s.team_archive->bytes() : 0);
#else
    st.memoria_archivio_allocata = s.arch.allocated_bytes();
#endif
    st.memoria_tabella_condivisa = s.tt.external_bytes();

    // 6.9 children certificates
    const auto t_figli = Clock::now();
#ifdef SOLVER_PARALLEL
    // root_in_archive, term_of and the serial extractions read arch: the team archive goes there
    if ((cfg.certificati_figli && opt.full_files) || !cfg.archivio_scrivi.empty()) s.merge_team_archive();
#endif
    if (cfg.certificati_figli && opt.full_files) {
        std::filesystem::create_directories(opt.dir + "/" + P + "figli");
        std::vector<Key> F;
        inst.successors(root, F);
        for (const Key& ch : F) {
            LemmaUse lu;
            if (lemmas && !lemmas->empty() && lemmas->usable(ch, cfg.goal, lu)) continue;
            bool np;
            bool known = s.root_in_archive(ch, np);
            if (!known) {
                Term t = s.term_of(ch, inst.classify(ch));
                if (t == Term::Good) np = true, known = true;
                else if (t == Term::BadCertain) np = false, known = true;
            }
            if (!known) continue;
            Certificate c;
            std::string why;
            bool ok = false;
            try {
                ok = s.extract(ch, np, c, why);
            } catch (Interrupt&) {
            }
            if (!ok) continue;
            Written w = write_and_check(c, inst, lemmas, cfg, opt.dir + "/" + P + "figli", "tmp_figlio", st, false);
            const std::string final_name = w.hash + (w.binary ? ".bin" : ".txt");
            std::filesystem::rename(opt.dir + "/" + P + "figli/" + w.file, opt.dir + "/" + P + "figli/" + final_name);
            if (!w.selfcheck.empty()) {
                ++st.figli_autoverifica_fallita;
                std::filesystem::rename(opt.dir + "/" + P + "figli/" + final_name,
                                        opt.dir + "/" + P + "figli/" + w.hash + ".rifiutato" + (w.binary ? ".bin" : ".txt"));
                continue;
            }
            s.child_certs_[ch] = w.hash;
            ++st.figli_certificati;
            st.figli_record += c.records.size();
            st.figli_byte += w.bytes;
        }
    }

    st.tempo_figli = micros_since(t_figli);
    TRATTO("figli");
    if (!cfg.archivio_scrivi.empty()) {  // docs/worklog/ENGINE_DIAGNOSIS.md: what this job proved, for other jobs
        const auto [records, hints] = s.save_external(cfg.archivio_scrivi);
        std::fprintf(stderr, "archivio scritto: %llu record NON_PERDE, %llu indizi\n", (unsigned long long)records,
                     (unsigned long long)hints);
    }

    // statistics (9)
    st.tt_occupazione_finale = s.tt.occupancy();
    st.memoria_picco_rss = peak_rss_bytes();
    st.tempo_totale = micros_since(s.t_start);  // t_start moves forward by the time spent paused

    if (opt.full_files) {
        const std::string d = opt.dir + "/" + P;
        write_file_atomic(d + "figli.txt", s.child_data(root));
        if (jr.esito == Esito::PerdeIndizio) write_file_atomic(d + "indizio.txt", s.indizio_report(root));
        write_file_atomic(d + "configurazione.txt", config_text(cfg, inst, root, lemmas, opt));
        // the two files written after statistiche.txt are not counted
        st.tempo_fsync = fsync_micros() - fsync0;
        const CpuTimes cpu1 = cpu_times();
        st.tempo_cpu_utente = cpu1.user - cpu0.user;
        st.tempo_cpu_sistema = cpu1.sys - cpu0.sys;
        write_file_atomic(d + "statistiche.txt", st.text());
        if (cfg.lab.diagnosi) write_file_atomic(d + "diagnosi.txt", s.diag_text());
        write_file_atomic(d + "esito.txt", esito_text(inst, root, cfg, s.mode_certo, jr));
#ifdef SOLVER_PARALLEL
        TRATTO("file_finali");
        write_file_atomic(d + "tratto.tsv", tratto::text());
#endif
    }
    inst.set_stats(nullptr);
    prof::report(stderr, st.espansioni);  // only with SOLVER_PROFILE (prof.hpp)
#ifdef SOLVER_PAR_PROFILE
    parprof::phase("files_written");
#endif
    return jr;
}

}  // namespace solver
