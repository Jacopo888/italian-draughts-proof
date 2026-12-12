# Misure del lettore veloce `egdb/` sul cluster (13 novembre 2026)

Lavoro PBS 36393, coda `cpu`, nodo `cpu01` (2 × Xeon Gold 6238R), 28 core richiesti, g++ 13.3.0, database 2–8 pezzi (manifesto `7a46c08f…d946d`) già in memoria. Comandi: quelli di `docs/EGDB_VELOCE.md` sezione 7. I file `.tsv` sono l'uscita integrale di `egdb_bench`.

Prima delle misure: compilazione senza avvisi e `ctest` con il database, 8 test su 8 passati (`ctest.log`).

## Un thread, mediane (ns per lettura)

| Carico | `egdb_raw` | `egdb` portabile | `egdb` native | Rapporto native |
|---|---|---|---|---|
| Casuale, lettura singola | 1.197 | 272 | 242 | ×4,9 |
| Casuale, lotto di 16 | 1.197 | 177 | 148 | ×8,1 |
| Tipo ricerca, lettura singola | 1.094 | 178 | 155 | ×7,0 |
| Tipo ricerca, lotto per nodo | 1.094 | 144 | 120 | ×9,1 |
| Forma della scansione (per posizione, con tutti i successori) | 7.635 | 897 | 717 | ×10,6 |
| Cursore in ordine, valori e posizioni (per posizione) | 520–1.243 | 30–40 | 3,4–6,9 | ×110–360 |
| Cursore, soli valori | 520–1.243 | 1,0–4,8 | 0,9–4,1 | ×250–1.300 |

## Scalabilità (milioni di letture al secondo, native)

| Thread | Casuale `egdb_raw` | Casuale lotto 16 | Ricerca `egdb_raw` | Ricerca lotto per nodo |
|---|---|---|---|---|
| 1 | 0,84 | 6,8 | 0,92 | 8,7 |
| 4 | 3,2 | 25,3 | 3,5 | 30,7 |
| 8 | 6,4 | 50,4 | 6,8 | 57,2 |
| 16 | 12,0 | 86,7 | 12,9 | 95,1 |
| 28 | 18,5 | 157,7 | 19,7 | 191,6 |

Con `numactl --interleave=all` a 28 thread: 120,8 (casuale) e 145,8 (ricerca). Con i thread legati al socket 0: 107,3 e 124,3. La riga senza `numactl` resta la migliore.

## Esperimenti (un thread, milioni di letture al secondo: casuale singola / casuale lotto / ricerca singola / ricerca lotto)

| Variante | Valori |
|---|---|
| Base | 4,07 / 6,74 / 6,32 / 8,29 |
| Senza linee di controllo | 1,46 / 1,45 / 1,77 / 1,78 |
| Senza tabella a secchi | 3,81 / 3,89 / 5,97 / 5,97 |
| Senza pagine grandi | 3,86 / 6,58 / 6,40 / 8,20 |
| Senza tabelle piane | 3,86 / 6,38 / 5,86 / 7,49 |
| Tabelle piane fino a 6 pezzi | 4,52 / 7,68 / 6,97 / 9,78 |
| Linee precostruite | 4,14 / 6,89 / 6,40 / 8,56 |

Sul nodo vero il lotto con precaricamento rende molto più che sul portatile (lì il guadagno era piccolo): è l'interfaccia che il risolutore deve usare.
