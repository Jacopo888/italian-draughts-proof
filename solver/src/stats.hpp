// stats.hpp - counters of RISOLUTORE section 9, written in a fixed order.
#pragma once

#include "common.hpp"

#include <string>

namespace solver {

// X(name): every counter is a u64, written as "<name> <value>" in this order.
#define SOLVER_COUNTERS(X)                                                                         \
    /* 9.1 search */                                                                               \
    X(espansioni) X(prime_espansioni) X(riespansioni) X(attivazioni) X(iterazioni_mid)             \
    X(profondita_max)                                                                              \
    X(classificazioni) X(senza_mosse_X) X(senza_mosse_Y) X(foglia_non_perde)                       \
    X(foglia_perde_certificata) X(foglia_perde_indizio) X(foglia_perde_espansa)                    \
    X(non_foglia_presa_al_tratto) X(non_foglia_presa_avversaria) X(non_foglia_senza_pezzi)         \
    X(non_foglia_ablazione) X(non_foglia_non_coperta) X(non_foglia_sconosciuto) X(non_foglia_altro) \
    X(letture_database) X(letture_V) X(letture_P) X(letture_S) X(letture_sconosciuto)              \
    X(copertura_non_coperta) X(copertura_non_memorizzata)                                          \
    X(tt_ricerche) X(tt_successi_aperto) X(tt_successi_term_buono) X(tt_successi_term_cattivo)     \
    X(tt_successi_indizio) X(tt_successi_dim) X(tt_successi_conf) X(tt_inserimenti)                \
    X(tt_sostituzioni_copie) X(tt_sostituzioni_terminali) X(tt_sostituzioni_aperte)                \
    X(inserimenti_falliti) X(tt_occupazione_finale) X(tt_capacita)                                 \
    X(ripetizioni)                                                                                 \
    X(condizionali_creati) X(condizionali_riusati) X(abbassamenti) X(scarichi) X(nodi_scaricati)   \
    X(troncamenti) X(condizionali_scartati) X(pendenti_max)                                        \
    X(tca_incrementi) X(md_aggiornamenti) X(saturazioni)                                           \
    X(stalli) X(chiusure) X(chiusura_nodi_grafo_somma) X(chiusura_nodi_grafo_max)                  \
    X(chiusura_risolti_np) X(chiusura_risolti_pe) X(chiusura_indizi) X(espansioni_forzate)         \
    X(lemmi_usati_non_perde_x) X(lemmi_usati_perde_y) X(lemmi_usati_perde_x)                       \
    X(archivio_np) X(archivio_pe) X(archivio_componenti) X(archivio_componente_max)                \
    X(archivio_componenti_1) X(archivio_componenti_2) X(archivio_componenti_3_4)                   \
    X(archivio_componenti_5_8) X(archivio_componenti_9_16) X(archivio_componenti_17_32)            \
    X(archivio_componenti_33_64) X(archivio_componenti_65_128) X(archivio_componenti_129_256)      \
    X(archivio_componenti_257_512) X(archivio_componenti_513_1024) X(archivio_componenti_oltre_1024) \
    X(archivio_byte)                                                                               \
    /* 9.2 extraction, self-check, certificate */                                                  \
    X(estrazione_scelta) X(estrazione_tutte) X(estrazione_foglia) X(estrazione_uscite)             \
    X(estrazione_rif) X(pezzi_mancanti) X(ricerche_supplementari) X(espansioni_supplementari)      \
    X(ricostruzioni_pe) X(rango_max) X(autoverifica_record) X(autoverifica_esito)                  \
    X(certificato_byte) X(certificato_formato_binario)                                             \
    X(figli_certificati) X(figli_record) X(figli_byte) X(figli_autoverifica_fallita)               \
    /* 9.3 times (microseconds) */                                                                 \
    X(tempo_ricerca) X(tempo_chiusure) X(tempo_estrazione) X(tempo_scrittura) X(tempo_autoverifica) \
    X(tempo_totale) X(tempo_letture_database_stima)                                                \
    /* per-job costs of the worker (docs/LAVORATORE_PER_LAVORO.md): children certificates (6.9), */ \
    /* fsync of the job's files, CPU of the job (getrusage, user and system)               */      \
    X(tempo_figli) X(tempo_fsync) X(tempo_cpu_utente) X(tempo_cpu_sistema)                         \
    /* 9.4 memory (bytes) */                                                                       \
    X(memoria_picco_rss) X(tt_byte) X(archivio_byte_picco) X(pendenti_byte_picco)                  \
    X(database_indice_byte)                                                                        \
    /* resident bytes of the table (mincore) and bytes allocated by the archive's map, */          \
    /* at the end of the search: what the job really used (LAVORATORE_PER_LAVORO)      */          \
    X(memoria_tabella_residente) X(memoria_archivio_allocata)                                      \
    /* bytes of the table in memory lent by the fork server (reused, not zeroed) */                \
    X(memoria_tabella_condivisa)

struct Stats {
#define SOLVER_DECL(n) u64 n = 0;
    SOLVER_COUNTERS(SOLVER_DECL)
#undef SOLVER_DECL
    std::string certificato_impronta = "-";

    // "STATISTICHE-RISOLUTORE 1" ... "impronta <sha>" (RISOLUTORE 9).
    std::string text(bool with_times = true) const;
    void component(u64 size);  // archive component histogram
};

u64 peak_rss_bytes();  // VmHWM of /proc/self/status

}  // namespace solver
