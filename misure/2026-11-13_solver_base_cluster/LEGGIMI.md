# Risolutore di base sul cluster (13 novembre 2026)

Lavoro PBS 36403, coda `cpu`, 16 core richiesti, Xeon Gold 6238R, g++ 13.3.0, compilazione senza avvisi, database 2–8 pezzi.

- `ctest.log`: 8 gruppi su 9 passati. Fallisce `ablazione_A` per la quota delle prove PERDE a 5 pezzi con il tetto di 60 s per lavoro (16/20, 13/20, 13/20); tutti gli strati NON_PERDE sono 20/20. 695 certificati accettati da `dama_verify --db kingsrow2`.
- `bench1.tsv`, `bench2.tsv`: banco di prova fisso (`solver/tests/benchmark.py`, 14 lavori, un thread). Espansioni identiche nelle due esecuzioni: 5.082.073 in 21,2 s e 20,4 s, cioè circa 240.000–250.000 espansioni al secondo. È la base di confronto per le ottimizzazioni.
