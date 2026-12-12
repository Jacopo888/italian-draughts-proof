# Ottimizzazione del risolutore (`solver/`)

Stato: primo giro, 13 novembre 2026. Documento di lavoro: registro delle misure e degli esperimenti, compresi quelli falliti.

## 1. Obiettivo e regole

Rendere il nucleo del risolutore più veloce **senza cambiare ciò che calcola**. Le regole seguite:

- **Due classi di cambiamenti, tenute separate.** (a) *Solo velocità*: la ricerca fa esattamente le stesse espansioni nello stesso ordine; la prova è che tutti i contatori del banco di prova (`solver/tests/benchmark_posizioni.txt`, 14 lavori) sono identici a quelli del risolutore di base (git `b9b90db`), e lo sono anche i certificati byte per byte (a parte la riga `generatore`, che è l'hash dell'eseguibile e cambia per definizione a ogni compilazione) e `figli.txt`. (b) *Algoritmici* (ordine, sostituzione, soglie, che cosa si memorizza): in questo giro **nessuno è stato fatto**; sono elencati come proposte (sezione 6).
- **Misurare prima, un cambiamento alla volta, confronto A/B** fra due eseguibili sulla stessa macchina, uno dopo l'altro, alternando l'ordine, con mediane (o minimi) di più ripetizioni, in tempo di CPU.
- Nessuna dipendenza esterna; C++20; `-Wall -Wextra` senza avvisi; una compilazione portabile resta quella predefinita.

### Avvertenza sulle misure locali

Il PC di sviluppo (i5-8350U, 4 core, WSL 2) era condiviso con altri agenti al lavoro (carico 3–9 durante le misure). Lo stesso eseguibile, sullo stesso lavoro, ha dato tempi che variano anche del 30–40 % fra un'esecuzione e l'altra; `perf` non è disponibile in WSL (né sul cluster). Le differenze locali sotto il 10 % sono quindi **non significative**; i guadagni grandi (il fattore 1,8 del passo 1) si vedono comunque. I numeri che contano sono quelli del cluster, da rifare con i comandi della sezione 7.

## 2. Strumenti aggiunti

| Strumento | A che cosa serve |
|---|---|
| `solver/tests/test_contatori_benchmark.py` (CTest `contatori_benchmark`) | prova di equivalenza: i 14 lavori del banco devono dare tutti i contatori di `tests/benchmark_contatori_attesi.txt` (generato dal risolutore di base), lo SHA-256 del certificato senza la riga `generatore` e quello di `figli.txt`; ogni certificato passa da `dama_verify cert`. Senza `DAMA_EGDB_DIR` controlla gli 8 lavori senza database |
| `solver/tests/benchmark_ab.py` | confronto A/B di due eseguibili: tempo di CPU di ogni processo (utente + sistema) e `tempo_ricerca`, mediana o minimo di N ripetizioni, rapporto base/nuovo, e controllo che i contatori siano uguali fra i due e fra le ripetizioni |
| `-DSOLVER_PROFILE=ON` (e `SOLVER_PROFILE_FINE=ON`) | cronometri a sezioni con `rdtsc` (`src/prof.hpp`): tempo esclusivo per sezione, stampato su stderr alla fine del lavoro. Spenti per difetto: allora le macro sono vuote e il codice è identico |
| `solver/tests/benchmark_profilo.py` | esegue il banco con l'eseguibile cronometrato e somma le tabelle: quota e nanosecondi per espansione di ogni sezione |
| `solver/tools/build_ottimizzato.sh` | compilazione `portabile`, `nativo` (`-march=native`) o `cascadelake`, con `lto` e/o `pgo` (addestramento su `tests/benchmark_addestramento.txt`, posizioni diverse da quelle del banco) |
| `solver/tests/benchmark_campagna.txt` | secondo banco, più vicino alla campagna: posizioni da 10–14 pezzi, database 2–8 completo senza ablazione, modi `certo` e `indizi`, budget 2·10^6, tabella 1 GiB |

## 3. Scomposizione di un'espansione

### 3.1 Prima (risolutore di base)

Profilo a campionamento (`gprof`, compilazione `-O3 -pg`) sul lavoro b08 (10^6 espansioni, nessun database, una chiusura): il 51 % del tempo è in `child_state` (34 %, lo stato di un figlio, con dentro tre ricerche in `std::unordered_map`: percorso, archivio, PEND) e in `TT::find` (17 %, ~200 ns per chiamata: una mancanza di cache per ogni figlio, tre righe di cache per secchio di 160 byte, e una divisione a 64 bit per l'indice). Poi: la chiusura (lambda `get` 10 %, più il resto della funzione 3 %), `mid` 6 %, `TT::insert` 4 %, la scrittura del certificato in testo (`to_fen` 3 %), lo SHA-256 (2 %), la generazione dei successori (2,3 % `core` + 1,8 % conversione e ordinamento), l'inserimento nei `unordered_map` (allocazione di un nodo per ogni attivazione sul percorso e per ogni record d'archivio). Per ogni espansione il codice di base:

- calcolava `key_hash` della stessa chiave fino a 5 volte (percorso, archivio, PEND, tabella, inserimento);
- faceva ~10 ricerche in tabella in serie, ognuna una mancanza di cache non sovrapposta alle altre;
- allocava 4 vettori (successori, stati, terminali visti) e, per ogni nodo messo sul percorso, un nodo di `unordered_map` (più il confronto di due `std::string` a ogni uscita).

### 3.2 Dopo il primo giro

Cronometri a sezioni (`-DSOLVER_PROFILE=ON`), somma dei 14 lavori, PC di sviluppo, frequenza del TSC 1,9 GHz; i cronometri stessi costano qualche decina di cicli per ingresso in una sezione, quindi gonfiano le sezioni con molte chiamate: contano le quote relative, non l'assoluto.

Due profili: dopo il passo 4 (vecchio `core/`) e sulla versione finale (passo 6, `core/` nuovo). Nanosecondi per espansione; la quota è sul totale senza l'apertura del database.

| Sezione | Che cosa misura | Passo 4: ns/esp | Finale: ns/esp | Finale: quota |
|---|---|---|---|---|
| `mid` | corpo di MID: ingresso, percorso, budget, cornice, controllo del ciclo | 1729 | 1440 | 21,3 % |
| `figli` | `stato` dei figli (3.5): percorso, archivio, PEND, tabella | 1454 | 1159 | 17,2 % |
| `chiusura` | CHIUSURA (4.3.2) | 1521 | 1134 | 16,8 % |
| `tabella_ins` | inserimento in tabella (scelta della vittima) | 871 | 558 | 8,3 % |
| `hash_prefetch` | hash dei figli e prefetch delle loro righe | 1013 | 511 | 7,6 % |
| `numeri` | pn/dn del nodo, TCA, scelta del figlio, soglie (3.6) | 525 | 417 | 6,2 % |
| `successori` | generazione (`core`), conversione in chiavi, ordinamento (3.11) | 532 | 358 | 5,3 % |
| `uscita` | USCITA (3.8): scarico, abbassamento, troncamento in PEND | 376 | 297 | 4,4 % |
| `database` | lettura `egdb_raw` | 307 | 254 | 3,8 % |
| `estrazione` | estrazione, autoverifica, scrittura | 320 | 234 | 3,5 % |
| `classifica` | classificazione dei figli nuovi (senza la lettura del database) | 417 | 176 | 2,6 % |
| `archivio_scr` | scritture d'archivio e copie in tabella | 158 | 130 | 1,9 % |
| `esito` | `compute_outcome` | 110 | 82 | 1,2 % |
| totale (senza apertura) | | 9333 | 6751 | 100 % |
| `apertura_db` | apertura di `egdb_raw` (lettura degli indici da `/mnt/c`) | 3218 | 2041 | a parte |

I due profili sono stati presi in momenti diversi sulla macchina condivisa: il calo uniforme di quasi tutte le sezioni è in parte carico diverso. Le differenze che si spiegano col codice: `classifica` 417 → 176 (`has_legal_move` e `has_capture_either_side`), `successori` 532 → 358 (`core/` nuovo).

Sul cluster (lavoro 36502, nodo libero, versione finale con i cronometri; TSC 2,2 GHz), nanosecondi per espansione e quota senza l'apertura del database:

| `figli` | `chiusura` | `mid` | `tabella_ins` | `estrazione` | `numeri` | `hash_prefetch` | `successori` | `uscita` | `database` | `classifica` | `archivio_scr` | `esito` | totale | `apertura_db` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 546 (23 %) | 407 (17 %) | 381 (16 %) | 174 (7 %) | 166 (7 %) | 150 (6 %) | 125 (5 %) | 124 (5 %) | 96 (4 %) | 64 (3 %) | 47 (2 %) | 46 (2 %) | 31 (1 %) | 2358 | 182 |

Senza cronometri la ricerca costa 1,51 µs per espansione (7,66 s per 5 082 073 espansioni): i cronometri aggiungono circa metà. Sul cluster la memoria è meno lenta che sul portatile e la quota dei figli (le loro ricerche in tabella) sale al primo posto.

Lettura: il costo è ancora dominato dagli accessi alla memoria dei figli (`figli` + `hash_prefetch`: dopo il prefetch, l'attesa delle righe si sposta nel ciclo che lancia i prefetch, quando i buffer di riempimento della CPU sono pieni) e dalla chiusura. L'apertura del database (2–5 s per processo su `/mnt/c`) è un costo per lavoro, non per espansione: pesa sui lavori brevi.

## 4. Esperimenti

Base di ogni riga: il passo precedente. "Rapporto" = tempo base / tempo nuovo (>1 = più veloce), somma dei 14 lavori, `tempo_ricerca` e CPU di processo. Contatori: sempre identici al risolutore di base (prova di equivalenza superata a ogni passo tenuto).

| Passo | Che cosa | Effetto misurato (locale) | Esito | Perché |
|---|---|---|---|---|
| 1 | Mappe ad indirizzamento aperto (`FlatMap`: un byte di controllo per cella, sondaggio lineare, cancellazione per spostamento all'indietro, chiave intera confrontata) per archivio, percorso, indice di PEND e grafo della chiusura; hash di ogni figlio calcolato una volta per attivazione; prefetch delle righe di tabella e d'archivio di tutti i figli prima di leggerle; cornici per profondità riusate (niente allocazioni per espansione); `take_tail` senza allocazioni quando la coda è vuota; flag di mutazione letti una volta | ricerca ×1,81, CPU ×1,77 (base 83,5 s → 46,2 s di ricerca); fino a ×2,2 su b13 | tenuto | il costo era nelle ricerche serializzate e nelle allocazioni |
| 2 | Indice del secchio senza divisione (`FastMod`, Lemire–Kaser–Kurz 2019, esatto per ogni hash: provato contro `%` nel selftest) + tabella su pagine grandi trasparenti (`mmap` allineato a 2 MiB + `MADV_HUGEPAGE`) | ricerca ×1,12, CPU ×1,10 | `FastMod` tenuto; le pagine grandi sono decise in E2 | la divisione a 64 bit costa 40–90 cicli per figlio; meno mancanze di TLB |
| 3 | Disposizione della tabella per righe: chiavi + stati + `md` in una riga di 64 byte, `pn`/`dn` in un'altra, `lavoro` a parte (144 byte per secchio invece di 160 su tre righe); confronto delle 4 chiavi con SSE2; accesso alle voci attraverso un "manico" (`TTEntry`) invece di un puntatore a struttura | locale ×1,03, contrastante; sul cluster più lento (E3) | **scartato** come disposizione predefinita: si torna ai record da 40 byte di RISOLUTORE 5.2; il manico resta (costo nullo) e la disposizione per righe resta selezionabile (`-DSOLVER_TT_RIGHE=ON`) come esperimento documentato | sul cluster le tre righe del secchio di 160 byte, chieste insieme col prefetch, non costano più di due: la latenza è sovrapposta, e il codice in più (manico a tre puntatori) costa |
| 4 | Chiusura: successori e predecessori in righe compresse (un vettore per tutto il grafo invece di uno per nodo), coda come vettore, hash una volta e prefetch delle tre ricerche di ogni successore | `tempo_chiusure` di b08: 2,4 s → 1,5 s (singole esecuzioni) | tenuto | una allocazione per nodo del grafo; ricerche serializzate |
| 5 | `ChildState` da 40 a 32 byte; prefetch della sola riga di controllo dell'archivio (non della cella); prefetch della riga `lavoro` prima della classificazione di un figlio nuovo e all'inizio di USCITA | ×1,02 di ricerca, ×0,96 di CPU (minimi di 5 su 6 lavori): non distinguibile dal rumore | tenuto (neutro) | nessun danno misurabile; da rimisurare sul cluster |
| E2 | Pagine grandi: (a) accese dall'inizio, (b) spente, (c) promosse in posto (`MADV_COLLAPSE`) dopo 2^18 o 2^20 espansioni; cluster, 3 ripetizioni | (a) contro (c, 2^18): ×1,12 di ricerca sul banco (b04 ×1,67, b08 ×1,15) ma b02 ×0,17 (6 → 37 ms), b01 e b06 ×0,64; (b) contro (c, 2^18): ×1,04; campagna (budget 2·10^6): (b) contro (c, 2^20) ×1,13 | **per budget**: (a) se il lavoro ha un budget lungo (`max_espansioni` 0 o ≥ 4·10^6, `max_secondi` assente o ≥ 30), altrimenti (b); la promozione in posto resta solo come opzione (`DAMA_SOLVER_PAGINE_GRANDI=N`) | la copia della promozione (~0,1 s per una tabella da 256 MiB) non si ripaga entro 1–2·10^6 espansioni; l'azzeramento delle pagine da 2 MiB è trascurabile solo per lavori lunghi. Un lavoro breve non lo paga mai (b02: 4 ms contro 4 ms della base) |
| E3 | Disposizione per righe (passo 3) contro record da 40 byte, stesso codice per il resto; cluster (nodo libero, Xeon Gold 6238R), 3 ripetizioni | banco: righe/record = ×0,973 di ricerca (b08 ×1,01, b12 ×0,99, b04 ×0,89, b05 ×0,77, b03 ×0,74); campagna: ×0,98 | **record da 40 byte** (predefinito) | in locale ×0,94–1,04 secondo la sessione; sul cluster nessun lavoro guadagna più dell'1 %, molti perdono |
| 6 | Classificazione con le funzioni nuove di `core/` (commit f884041): `!has_legal_move(p)` invece di `count_successors(p) == 0`, e `has_capture_either_side(p)` prima di distinguere presa al tratto / presa avversaria (stesso ordine dei passi 1–3 di 8.2) | vedi sezione 4.1 | tenuto | il test di terminalità non costruisce più la lista; nel caso comune (nessuna presa) una chiamata invece di due |
| E4 | Compilazione `nativo lto pgo` (`tools/build_ottimizzato.sh`, `-march=native` = Kaby Lake R in locale, addestramento su `benchmark_addestramento.txt`) contro la compilazione portabile predefinita, stesso sorgente (minimi di 3 su 6 lavori, con la suite di test in esecuzione accanto) | ×0,97 di ricerca: nessun guadagno distinguibile; contatori identici (`test_contatori_benchmark.py` OK, 11 certificati accettati) | lo script resta; la decisione spetta alle misure sul cluster | il programma è limitato dalla memoria, non dalle istruzioni: PGO e `-march` agiscono sul secondo |
| — | Cronometri a sezioni a grana fine (una sezione per ogni ricerca di un figlio) | i cronometri costavano più di ciò che misuravano (~60 cicli per sezione, 5 sezioni per figlio) | sostituiti da sezioni a grana grossa; la grana fine resta con `SOLVER_PROFILE_FINE` | lezione: misurare sezioni da pochi nanosecondi con `rdtsc` falsa il quadro |
| — | Un primo profilo con `gprof` | utile come quadro per funzione; le chiamate inline e la ricorsione rendono inaffidabile il grafo delle chiamate | usato solo per il "prima" | |

### 4.1 Totale del primo giro sul cluster

Nodo libero del cluster (cpu03, Xeon Gold 6238R, g++ 13.3, kernel 6.8, THP `madvise`), un processo alla volta, base `b9b90db` e finale nello stesso lavoro, esecuzioni alternate; contatori identici in tutti i confronti; registri in `_cluster/solver/36497/` (esperimenti E2, E3, contributo di `core/`), `_cluster/solver/36502/` (suite completa, profilo) e `_cluster/solver/36508/` (versione finale). Lavoro 36508 (versione consegnata), mediane:

| Banco | Ricerca (somma `tempo_ricerca`) | CPU di processo | Espansioni/s della ricerca |
|---|---|---|---|
| 14 lavori (`benchmark_posizioni.txt`, 5 ripetizioni) | 13,63 s → 7,64 s: **×1,78** | 21,05 s → 11,55 s: **×1,82** | 373 000 → 665 000 |
| campagna (`benchmark_campagna.txt`, 3 ripetizioni) | 22,48 s → 14,54 s: **×1,55** | 34,41 s → 19,42 s: **×1,77** | 336 000 → 520 000 |

Per lavoro (14 lavori, ricerca): b09 ×1,98, b08 ×1,93, b12 ×1,79, b13 ×1,79, b10 ×1,78, b04 ×1,76, b14 ×1,65; i brevi non peggiorano (b02 ×1,27, b06 ×1,13). Contributo del `core/` nuovo sul risolutore di base (lavoro 36497, 3 ripetizioni): ×1,018; il resto è di `solver/`. Pagine grandi dall'inizio anche con budget 2·10^6 (`DAMA_SOLVER_PAGINE_GRANDI=1`) sulla campagna: ×1,046 in più (lavoro 36508): coerente con la scelta per budget (un lavoro con budget ≥ 4·10^6 le ha dall'inizio; la soglia è da rivedere quando si conosceranno i budget reali della campagna). Suite completa sul cluster (lavoro 36502, `ctest -j4`, 30 minuti; la versione 36508 differisce solo per la scelta delle pagine grandi): 9 test su 10 passano, compreso `contatori_benchmark`; `ablazione_A` fallisce **con gli stessi conteggi della base** (k = 5 PERDE: 16/20, 13/20, 13/20; risolti 229 per m = 1 e 229 per m = 2), in 370 s invece di 1190 s.

### 4.2 Le stesse misure sul PC di sviluppo

Durante il lavoro `core/` è cambiato (commit f884041, generatore di mosse 1,8–2,4× più veloce, stessa API, stessi insiemi di successori; più due funzioni nuove usate dal passo 6). Per separare i due contributi si è compilato anche "risolutore di base + `core/` nuovo" (`basenc`). Tre ripetizioni, mediane, tutti i 14 lavori, PC di sviluppo carico (vedi l'avvertenza); contatori identici in tutti i confronti.

| Confronto | Ricerca (somma `tempo_ricerca`) | CPU di processo | Espansioni/s della ricerca |
|---|---|---|---|
| base → base + `core/` nuovo (contributo di `core/`) | 46,4 s → 45,3 s: **×1,025** | ×1,016 | 109 000 → 112 000 |
| base + `core/` nuovo → versione finale (contributo di `solver/`) | 49,7 s → 24,2 s: **×2,06** | ×1,99 | 102 000 → 210 000 |

Per lavoro (base + `core/` nuovo → finale, ricerca): b08 ×2,15, b09 ×2,24, b12 ×2,23, b13 ×2,27, b14 ×1,90, b04 ×1,60, b10 ×1,68; i lavori brevi peggiorano: b01 ×0,44 (0,09 → 0,21 s), b02 ×0,19 (6 → 31 ms), b11 ×0,77, per l'azzeramento delle pagine grandi (E2). Il contributo di `core/` è piccolo nel risolutore di base perché lì la generazione delle mosse pesava il 4 % del tempo.

Secondo banco (`benchmark_campagna.txt`, una ripetizione, base `b9b90db` contro finale, con la suite di test in esecuzione accanto): 7 557 426 espansioni, contatori identici; ricerca 196,9 s → 91,3 s (**×2,16**), CPU 155,9 s → 87,7 s (×1,78); 38 000 → 83 000 espansioni/s. Qui il tempo di ricerca supera il tempo di CPU (c01: 78,7 s contro 38,4 s nella base): sono attese di lettura dei blocchi del database da `/mnt/c` a freddo, che sul cluster (disco locale, cache delle pagine) non ci saranno nella stessa misura.

Le misure fra passi diversi non si sommano esattamente (il carico della macchina cambiava fra una sessione e l'altra: lo stesso eseguibile ha dato 46 s e 35 s di ricerca in due sessioni).

## 5. Che cosa non è cambiato

- Nessun cambiamento algoritmico: stesso ordine dei figli (3.11), stesse soglie, stessa sostituzione in tabella (stesso numero di secchi, stessa funzione di hash, stessa scelta della vittima), stesse regole di PEND e d'archivio.
- La tabella è quella di RISOLUTORE 5.2–5.5: voci da 40 byte, `mib_tabella · 2^20 / 40` voci (la disposizione per righe, provata e scartata, non ha richiesto modifiche alla specifica).
- Il confronto dell'intera chiave resta ovunque: in tabella (campo per campo; con `SOLVER_TT_RIGHE` SSE2 sui tre interi, poi tratto e stato), nelle mappe (etichetta di 7 bit dell'hash solo come filtro, poi chiave intera). Una collisione di hash costa al più un sondaggio, mai una risposta sbagliata.
- L'ordine di iterazione dell'archivio (prima quello di `std::unordered_map`, ora quello delle celle) non influisce su nulla: le uniche iterazioni sono nei controlli interni, nella rimozione dei record PE prima di `RICOSTRUZIONE_PE` (indipendente dall'ordine) e nell'iniezione di pezzi mancanti dei test, che ordinava già le chiavi.

## 6. Proposte non realizzate

### 6.1 Solo velocità (prossimi passi, in ordine di guadagno atteso)

Secondo giro (richiesto dal coordinatore: la struttura del ciclo caldo, non solo le costanti):

1. **Successori ricordati fra una riespansione e l'altra.** Nel banco le riespansioni sono 3–20 volte le prime espansioni, e ogni riespansione rigenera e riordina i successori e ne ricalcola gli hash. Una cache limitata (chiave del nodo → chiavi e hash dei figli, nell'ordine di 3.11), consultata prima di `inst.successors`, toglie generazione, ordinamento e hash; le chiavi sono le stesse, quindi la ricerca non cambia.
2. **Una sola sonda per percorso, archivio e PEND.** Oggi ogni figlio fa tre ricerche in tre mappe. Una mappa unica (chiave → profondità sul percorso, indice in PEND, record d'archivio) fa una sola sonda; la precedenza di 3.5 (percorso, lemmi, archivio, PEND, tabella) si applica sui campi trovati.
3. **Chiusura meno costosa**: ogni chiusura ricostruisce da zero il grafo esplicito (successori, ricerche); con la cache del punto 1 la ricostruzione non rigenera le mosse; poi valutare una chiusura incrementale fra due stalli (algoritmica se cambia quando o su che cosa si chiude).
4. **Caso comune senza cicli a costo quasi nullo**: il promemoria dei terminali (`term_seen`/`term_state`) si azzera a ogni attivazione anche se non serve quasi mai: allocarlo solo al primo terminale; la coda di PEND vuota già non costa nulla.
5. **Cornici contigue** (un'arena a pila invece di 5 vettori per profondità): il padre ritrova i propri stati vicini a quelli del figlio appena tornato.
6. **Lettore `egdb/` con interfaccia a lotti per nodo** al posto di `egdb_raw` nella classificazione dei figli nuovi, con un test differenziale `egdb` contro `egdb_raw` attraverso l'istanza del risolutore; e la sua apertura (indici condivisi), che oggi costa 2–5 s per processo.
7. **PGO, LTO, `-march`**: lo script esiste (sezione 7); locale nessun guadagno (E4), da misurare sul cluster.

### 6.2 Algoritmiche (non fatte; ognuna andrebbe dietro un'opzione con il comportamento della specifica come predefinito, e valutata in tempo per risolvere, non in espansioni al secondo)

1. **Non ricalcolare lo stato di tutti i figli a ogni iterazione di MID**: oggi a ogni iterazione si rileggono percorso, archivio, PEND e tabella per tutti i figli, anche se è cambiato solo il sottoalbero del figlio scelto. Tenere gli stati e rileggere solo il figlio scelto e quelli "sporcati" cambierebbe i valori visti (trasposizioni) e quindi l'ordine: è algoritmico. Guadagno atteso grande (gli `stato` sono la prima voce di costo).
2. **Sostituzione SmallTreeGC o per lavoro con invecchiamento** (CODICE_ESISTENTE, [K05] §2.1.11): meno riespansioni a tabella piena.
3. **Secchi di 3 voci in una riga** (o chiave compressa con indice invertibile): una sola riga per secchio, ma cambia il numero di voci e quindi la sostituzione.
4. **Iterazioni di MID senza ricontrollo del percorso per i figli già noti come non ripetizione**: richiede un ragionamento sulla dinamica del percorso; probabilmente equivalente ma da dimostrare.

## 7. Come riprodurre (cluster)

Compilazione della base e della versione ottimizzata, una accanto all'altra (g++ 13.3, C++20, nessuna dipendenza esterna):

```sh
P=<checkout del progetto>
# base: dal commit b9b90db, senza toccare il checkout
mkdir -p ~/dama-build/solver-base-src
git -C "$P" archive b9b90db solver core egdb_raw egdb verify docs | tar -x -C ~/dama-build/solver-base-src
cmake -S ~/dama-build/solver-base-src/solver -B ~/dama-build/solver-base -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/solver-base -j8
# base + core/ nuovo (isola il contributo del generatore di mosse ottimizzato, commit f884041)
mkdir -p ~/dama-build/solver-basenc-src
git -C "$P" archive b9b90db solver | tar -x -C ~/dama-build/solver-basenc-src
git -C "$P" archive HEAD core egdb_raw docs | tar -x -C ~/dama-build/solver-basenc-src
cmake -S ~/dama-build/solver-basenc-src/solver -B ~/dama-build/solver-basenc -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/solver-basenc -j8
# ottimizzata, portabile (la configurazione predefinita)
cmake -S "$P/solver" -B ~/dama-build/solver-opt -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/solver-opt -j8
# varianti (stesso sorgente; servono ninja e python3):
sh "$P/solver/tools/build_ottimizzato.sh" ~/dama-build/solver-cl cascadelake
sh "$P/solver/tools/build_ottimizzato.sh" ~/dama-build/solver-cl-lto cascadelake lto
DAMA_EGDB_DIR=<cartella del database> sh "$P/solver/tools/build_ottimizzato.sh" ~/dama-build/solver-cl-pgo cascadelake lto pgo
# profilo a sezioni
cmake -S "$P/solver" -B ~/dama-build/solver-prof -DCMAKE_BUILD_TYPE=Release -DSOLVER_PROFILE=ON
cmake --build ~/dama-build/solver-prof -j8
```

Misure (un processo alla volta; `--ripetizioni 5` per mediane stabili):

```sh
export DAMA_EGDB_DIR=<cartella del database>
cd "$P"
python3 -I -B solver/tests/benchmark_ab.py --base ~/dama-build/solver-base/dama_solver \
        --nuovo ~/dama-build/solver-basenc/dama_solver --ripetizioni 5 --tsv ab_base_basenc.tsv   # contributo di core/
python3 -I -B solver/tests/benchmark_ab.py --base ~/dama-build/solver-basenc/dama_solver \
        --nuovo ~/dama-build/solver-opt/dama_solver --ripetizioni 5 --tsv ab_basenc_opt.tsv      # contributo di solver/
python3 -I -B solver/tests/benchmark_ab.py --base ~/dama-build/solver-base/dama_solver \
        --nuovo ~/dama-build/solver-opt/dama_solver --ripetizioni 5 --tsv ab_base_opt.tsv        # totale
# disposizione della tabella: righe separate (esperimento) contro record da 40 byte (predefinita)
cmake -S "$P/solver" -B ~/dama-build/solver-righe -DCMAKE_BUILD_TYPE=Release -DSOLVER_TT_RIGHE=ON
cmake --build ~/dama-build/solver-righe -j8
python3 -I -B solver/tests/benchmark_ab.py --base ~/dama-build/solver-righe/dama_solver \
        --nuovo ~/dama-build/solver-opt/dama_solver --ripetizioni 5 --tsv ab_righe_opt.tsv
python3 -I -B solver/tests/benchmark_ab.py --base ~/dama-build/solver-opt/dama_solver \
        --nuovo ~/dama-build/solver-cl-pgo/dama_solver --ripetizioni 5 --tsv ab_opt_pgo.tsv
python3 -I -B solver/tests/benchmark_profilo.py --solver ~/dama-build/solver-prof/dama_solver --per-lavoro > profilo.txt
# pagine grandi spente, per confronto: DAMA_SOLVER_PAGINE_GRANDI=0 nell'ambiente del solo eseguibile
# (un involucro: printf '#!/bin/sh\nDAMA_SOLVER_PAGINE_GRANDI=0 exec %s "$@"\n' ~/dama-build/solver-opt/dama_solver > nohp; chmod +x nohp)
# secondo banco, più vicino alla campagna
python3 -I -B solver/tests/benchmark_ab.py --base ~/dama-build/solver-base/dama_solver \
        --nuovo ~/dama-build/solver-opt/dama_solver --lista solver/tests/benchmark_campagna.txt --ripetizioni 3
# prova di equivalenza e intera suite
python3 -I -B solver/tests/test_contatori_benchmark.py --solver ~/dama-build/solver-opt/dama_solver \
        --verify ~/dama-build/verify/dama_verify --root "$P"
DAMA_SOLVER_BUILD=~/dama-build/solver-opt solver/tests/run_all.sh
```

`benchmark_ab.py` esce con stato 1 se un contatore differisce: è anche la prova che le varianti di compilazione (PGO, LTO, `-march`) non cambiano la ricerca.
