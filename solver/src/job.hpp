// job.hpp - one solver job: search, extraction, writing, self-check, output
// files of RISOLUTORE 2.8 (esito.txt, certificato, figli.txt, statistiche.txt,
// configurazione.txt, indizio.txt).
#pragma once

#include "search.hpp"

namespace solver {

struct JobOptions {
    std::string dir;          // output folder (must exist)
    std::string prefix;       // file name prefix ("" for a single job)
    bool full_files = true;   // write esito/statistiche/configurazione/figli/indizio
    std::string lemma_package = "-";
    std::string command_line;
    Suspender* suspender = nullptr;  // servizio, request `sessione` (docs/CONTINUAZIONE_DEI_LAVORI.md)
};

struct JobResult {
    Esito esito = Esito::Ignoto;
    std::string motivo;
    std::string cert_file = "-";  // file name inside dir
    std::string cert_hash = "-";
    u64 records = 0, exits = 0;
    bool binary = false;
    std::string selfcheck = "-";  // OK | FALLITA <...> | -
    int exit_code = 4;
    Stats stats;
};

JobResult run_job(Instance& inst, const Lemmas* lemmas, const Config& cfg, const Key& root, const JobOptions& opt);

// Optional manager benchmark only: locate the existing counter for a stopped-process read.
// Nothing is added to the per-expansion path, the configuration or continuation identity.
void locate_expansion_counter(const std::string& dir, const Stats& st);

std::string executable_hash();
// CPU of this process in microseconds (with the base below), and the base: the
// usage of the paused session a reporting process was forked from.
void process_cpu_micros(u64& user, u64& sys);
void set_cpu_base(u64 user, u64 sys);
std::string config_text(const Config& cfg, const Instance& inst, const Key& root, const Lemmas* lemmas,
                        const JobOptions& opt);

}  // namespace solver
