# Misure locali

Rapporto e comandi: [OTTIMIZZAZIONE_CORE.md](../../docs/OTTIMIZZAZIONE_CORE.md).

* CPU: Intel i5-8350U, WSL2, g++ 15.2.0; macchina condivisa.
* Baseline: `b9b90db28f3a6a382ff7535228edacd13d1259fe`, sorgenti archiviati prima delle modifiche.
* SHA256 locale di `core/src/movegen.cpp`: `5950ba8b314a1fc58644badef6cf97e9d8802a7c1e1ada3eec3e23ab3d764b25`.
* Tutte le build prestazionali: `Release`, `-O3 -DNDEBUG -Wall -Wextra`.
* Native: anche `-march=native`, PEXT abilitato; portabile: nessun `-march` aggiuntivo.
* Serie finali: 5 coppie alternate, un thread fissato alla CPU logica 2, 2048 passaggi per corpus.
* Serie preliminari: 3 coppie, 512 passaggi, senza affinità; `pop64-confirm`: 7 coppie e 4096 passaggi.
* `*.raw.tsv`: campioni, corpus, checksum, tempi reali e CPU. `*.tsv`: rapporto delle mediane.
* `lto`: nuovo con LTO contro nuovo native. `pgo`: nuovo con PGO+LTO contro nuovo con LTO.
* `pgo-vs-base`: confronto diretto baseline native contro nuovo con PGO+LTO.
* I rapporti di serie diverse non vanno moltiplicati: frequenza e carico sono cambiati nella sessione.
* `diff-*.tsv`: confronti esatti con i sorgenti congelati; il checksum è soltanto un riepilogo.
* `confronta-*.json`: copertura dei confronti tramite CLI. `confronta-ref-precount` è una prova aggiuntiva prima di scartare il popcount accorpato.

I corpus finali hanno 2048 posizioni ciascuno:

| Corpus | Hash | Con presa | Somma dei gradi |
|---|---:|---:|---:|
| opening_quiet | 5904196658526794759 | 0 | 16353 |
| middle_mixed | 2744035591161452392 | 629 | 11350 |
| kings_capture | 15611548830645472913 | 2048 | 2585 |

Le prove preliminari hanno un campione dei finali diverso; dentro ciascuna prova
gli hash vecchio/nuovo coincidono. Vedere il rapporto per i dettagli.
