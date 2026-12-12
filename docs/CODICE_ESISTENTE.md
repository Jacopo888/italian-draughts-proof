# Codice esistente: cosa possiamo riusare e da chi imparare

Data: 2026-11-13. Documento di ricognizione, non di progetto: non cambia `DESIGN.md`.

Domanda del committente: *"dobbiamo scrivere il risolutore da zero, o ce n'è uno esistente da adattare? Quali sono i nostri riferimenti?"*. In più: quali tecniche a basso livello dei programmi forti vale la pena portare nel laboratorio (fase 5).

## Come è stato fatto e quanto fidarsi

Ho cercato i repository sul web e ne ho letto README, licenze e file sorgente, senza clonare nulla e senza scaricare archivi o eseguibili. Ogni affermazione porta uno di questi segni:

| Segno | Significato |
|---|---|
| **[L]** | Letto da me riga per riga, in un file presente nel progetto (`third_party/`, `core/`, `egdb_raw/`) o citato testualmente da una pagina web. |
| **[W]** | File o pagina aperto sul web. Lo strumento di lettura restituisce un riassunto del file fatto da un modello piccolo, non il testo grezzo: nomi di funzioni e strutture sono affidabili, i dettagli fini (costanti, condizioni esatte) vanno ricontrollati prima di basarci codice. |
| **[D]** | Dedotto dai nomi dei file, dai commenti o da conoscenza generale. Non verificato in questa ricognizione. |
| **[X]** | Non raggiunto (pagina inesistente, 404, sorgente non pubblicato). |

Gran parte della lettura web è stata fatta da quattro sotto-agenti in parallelo; ho ricontrollato di persona i punti su cui poggiano le conclusioni (dctl, `Perft-Italian`, regular_table di KomoringHeights, licenza di Gigantua, tabella perft di AndreaAcanfora, il driver `egdb_intl` locale). Le date dell'ultimo commit su GitHub quasi mai comparivano nelle pagine lette: dove manca, l'attività è indicata dal numero di commit.

---

## Risposta breve

1. **Non esiste un risolutore pubblico da adattare.** Nessun codice letto gestisce insieme i tre requisiti che distinguono il nostro (DESIGN 2.3, 4.5): risultati NON_PERDE *condizionali* con dipendenze propagate attraverso i cicli, archivio dei testimoni separato dalla tabella, emissione di certificati per un verificatore indipendente. Il più vicino sui cicli è KomoringHeights (tsume-shogi), che però è GPL-3, legato allo shogi (pezzi in mano, lunghezza del matto) e ricostruisce la prova dalla tabella a fine ricerca, cioè proprio il meccanismo che DESIGN 4.5 esclude come base.
2. **Il nucleo df-pn è piccolo; il valore sta altrove.** Il ciclo MID di df-pn sono poche centinaia di righe: adottare un risolutore straniero ci farebbe ereditare la sua tabella, la sua gestione dei cicli e il suo modo di estrarre la prova, cioè le tre parti che dobbiamo comunque riscrivere. Quello che vale la pena prendere sono **schemi collaudati**: disposizione della tabella, sostituzione e raccolta dei rifiuti, separazione dei risultati dipendenti dal percorso, numeri di prova virtuali per il parallelismo, accesso al database senza lock.
3. **Raccomandazione: ibrido "scritto da noi, copiando idee nominate".** Risolutore, gestore e certificati da zero; codice altrui solo dove la licenza lo permette e dove il pezzo è isolato (driver `egdb_intl` già in `third_party/` come riferimento del formato; costruttore di database di Cake, di pubblico dominio, come base per `retro/`; regole di dctl e vettori perft come oracoli di test esterni alla base fidata).
4. **Un controllo gratuito già fatto:** la tabella perft dalla posizione iniziale pubblicata dal progetto MIT `AndreaAcanfora/dama` (profondità 1–8) coincide numero per numero con `core/PERFT.txt` **[L, confronto fatto da me]**.

---

## Tabella riassuntiva

| Codice | Licenza | Lingua | Perché interessa | Verdetto | Verifica |
|---|---|---|---|---|---|
| KomoringHeights (tsume-shogi) | GPL-3.0 | C++17 | df-pn con GHI, tabella separata per i risultati dipendenti dal percorso, GC per quantità di lavoro | adottare le idee | W, in parte L |
| YaneuraOu `mate_dfpn.hpp` | GPL-3 (D) | C++ | marcatura "repeated" dei risultati che dipendono da una ripetizione | adottare le idee | W |
| DeepLearningShogi `dfpn.cpp` | non vista (D: MIT) | C++ | df-pn compatto (~1000 righe), tabella a grappoli | adottare le idee | W |
| Benzene (Hex) DFPN / SPDFPN | LGPL-3.0 | C++ (Boost, Berkeley DB) | soglie 1+ε, limiti virtuali per thread, DB persistente delle posizioni risolte | adottare le idee | W |
| SPOTS (Čížek, Sprouts) | MIT | C++ + Python/Ray | df-pn parallelo a due livelli, numeri di prova virtuali, notifiche tra thread | adottare le idee (codice leggibile e copiabile, ma senza cicli) | W |
| Morat (Ewalds) | MIT | C++ | PNS su albero, raccolta dei rifiuti adattiva, refcount come perdita virtuale | adottare le idee (secondarie) | W |
| rlglab online-fine-tuning-solver | nessuna licenza visibile | C++ | architettura gestore/lavoratori a livello di job | adottare le idee (solo dalla documentazione) | W, sorgente X |
| Fuego df-pn | — | — | — | non utile (non trovato) | X |
| Takizawa, Othello risolto (`reversi-scripts`) | GPL-3.0 | C++, Python | albero di prova minimo, file ordinato e deduplicato dei limiti | adottare le idee | W |
| Edax | GPL-3.0 | C | tabella a vie con sostituzione per costo, lock a strisce, prefetch | adottare le idee | W |
| Chinook | — | — | nessun codice né dati di prova raggiungibili | non utile come codice | X |
| Pentago (Irving) | BSD | C++ | grande calcolo verificato: dipendenze a contatori, compressione a blocchi, verifica a campione | adottare le idee | W |
| Malom (filetto, Gévay) | GPL-3.0 | C++/C# | analisi retrograda a contatori, settori in DAG, passata di verifica | adottare le idee | W |
| Connect 4 (Pons) | AGPL-3.0 | C++ | tabella minimale | non utile | W |
| Scan 3.1 (Letouzey) | GPL-3 (dal README) | C++ | catture a bitboard, TT a grappoli da 4, bitbase RLE che salva solo posizioni quiete | adottare le idee | W |
| GuiNN Checkers (Kreuzer) | CC BY-NC-SA 3.0 | C++ | generatore 32 bit con scorrimenti 3/4/5 (come il nostro) | non utile oltre la conferma | W |
| `egdb_intl` (Gilbert, 10×10) | Boost 1.0 | C++ | stesso autore e famiglia di formato del nostro database; cache LRU, lookup condizionale | adottare il codice come riferimento del formato; adottare le idee (lookup condizionale); non copiarne il lock globale | **L** |
| CheckerBoard (fork Gilbert) + `dama.c` di Fierz | nessuna licenza visibile | C | motore italiano di Fierz con filtro di priorità; cartella `Perft-Italian` | adottare le idee (oracolo di regole) | W |
| Cake, costruttore `builddb4` (copia Halbersma) | Unlicense (pubblico dominio) | C | unico costruttore retrogrado 8×8 pubblico letto | adottare il codice o le idee per `retro/` | W |
| dctl (Halbersma) | Boost 1.0 | C++23 | regole FID come costanti, ordine di priorità come tupla | adottare le idee (oracolo di regole); `egdb/` da leggere | **L** (regole), D (resto) |
| AndreaAcanfora/dama | MIT | TypeScript | perft italiano pubblicato | adottare i numeri come test | **L** (tabella) |
| Stockfish | GPL-3.0 | C++ | TT a grappoli, indice mul_hi64, pagine grandi, NUMA, PGO | adottare le idee | W |
| Syzygy (`tbprobe.cpp`) | GPL-3 (in Stockfish) | C++ | mmap senza lock, indice sparso, Re-Pair + Huffman | adottare le idee | W |
| Gigantua (perft scacchi) | nessuna | C++ | dichiara ~1,5–2 miliardi di nodi/s | non utile (sorgente non pubblicato) | X |

---

## 1. Risolutori a numeri di prova

### 1.1 KomoringHeights

- URL: https://github.com/komori-n/KomoringHeights — documentazione Doxygen: https://komori-n.github.io/komoring-heights-docs/
- Licenza: GPL-3.0 per `source/engine/user-engine` (il resto segue YaneuraOu) **[W]**. C++17, circa 2 500 commit, 40 stelle **[W]**.
- File letti e cosa contengono:
  - `ttentry.hpp`, classe `Entry` **[W]**: una voce per riga di cache (`alignas(64)`, `static_assert` ≤ 64 byte) con lock condiviso/esclusivo da 8 bit, pn/dn, "amount" (stima del lavoro speso), intervallo di lunghezze di matto provate/smentite, stato di possibile ripetizione, profondità minima di visita (`min_depth_`), puntatore al genitore, maschera da 64 bit per l'eliminazione del doppio conteggio (`EliminateDoubleCount`). Ricerche esatte, per superiorità e inferiorità (`LookUpExact`, `LookUpSuperior`, `LookUpInferior`) basate sul dominio dei pezzi in mano: specifiche dello shogi.
  - `transposition_table.hpp` **[W]**: memoria divisa 75% tabella "regolare" (risultati indipendenti dal percorso) e 25% tabella delle ripetizioni (risultati dipendenti dal percorso, chiave = hash del percorso), quest'ultima svuotata a ogni nuova ricerca. Solo la regolare si salva su disco.
  - `regular_table.hpp` **[W, letto da me]**: vettore piatto di voci, indice `(hash_low32 * size) >> 32` (dichiaratamente preso da Stockfish), collisioni per scansione lineare circolare. `CollectGarbage(ratio)`: campiona 20 000 voci con passo 334, trova con `std::nth_element` la soglia di "amount", azzera tutte le voci sotto soglia, dimezza gli amount restanti se troppo grandi (`CutAmount`), poi compatta (`CompactEntries`) per non spezzare le catene di scansione. Riempimento stimato a campione (`CalculateHashRate`). Salvataggio solo delle voci con amount > 10.
  - `komoring_heights.cpp` **[W]**: `SearchImpl` con un meccanismo simile a TCA: se un figlio ha un risultato preso da una profondità minore (`DoesHaveOldChild`), le soglie vengono estese (`ExtendSearchThreshold`). Thread multipli con soglie moltiplicate per `1,7 + 0,3·id` e tabella condivisa (in stile Lazy SMP, **[D]**). La prova viene **ricostruita dalla tabella** a fine ricerca (`GetMatePath`, `UpdateFinalPv`); nessun certificato, nessun verificatore.
- Verdetto: **adottare le idee.** È il miglior riferimento pubblico per tre cose che servono a noi: (a) separazione fisica tra risultati incondizionati e risultati dipendenti dal percorso, che corrisponde alla nostra distinzione tra tabella condivisa e ipotesi locali al lavoratore (DESIGN 2.3); (b) sostituzione e GC basati sul lavoro speso, con premio ai risultati finali; (c) estensione delle soglie in stile TCA. Non il codice: GPL-3, dominio shogi, prova estratta dalla tabella invece che da un archivio dei testimoni, nessuna propagazione esplicita delle ipotesi (i risultati dipendenti dal percorso sono marcati, non collegati agli antenati da cui dipendono).

### 1.2 Altri risolutori di tsume-shogi

- **YaneuraOu, `source/mate/mate_dfpn.hpp`** (https://github.com/yaneurao/YaneuraOu) **[W]**. Licenza non vista nelle pagine lette (**[D]** GPL-3). Malgrado il nome è una ricerca a numeri di prova su albero senza fusione delle trasposizioni, con allocatore a pila senza GC, pensata (dice il commento) per macchine con circa 1 TB. Due varianti di nodo, 32 e 16 byte (figli come indici a 32 bit). Idea utile: un flag `repeated` propagato verso l'alto; le prove che dipendono da una ripetizione **non entrano mai nella tabella**. È la versione povera della nostra propagazione delle ipotesi: utile come primo passo e come confronto nel laboratorio. Nota del commento: un mutex per nodo costa troppo (~80 byte), meglio un insieme di mutex indicizzato da bit dell'hash. Verdetto: **adottare le idee**.
- **DeepLearningShogi, `usi/dfpn.cpp`** (https://github.com/TadaoYamaoka/DeepLearningShogi) **[W]**. Circa 1 000 righe, classe `DfPn` con `dfpn_inner<or_node>`, tabella a grappoli per riga di cache con i 32 bit alti della chiave nella voce, sostituzione della voce non risolta con meno nodi cercati; i risultati che dipendono dal limite di patta sono marcati `REPEAT`. Licenza non vista nel file (**[D]** MIT). Verdetto: **adottare le idee** — il df-pn completo più corto e leggibile trovato, buono da leggere prima di scrivere il nostro.
- **libosl `osl::checkmate::Dfpn`**: solo documentazione trovata (codifica del percorso, `DfpnPathRecord`, rilevamento dei cicli) **[D]**; sorgente e licenza non letti.

### 1.3 Benzene (Hex): DFPN e SPDFPN

- URL: https://github.com/cgao3/benzene-vanilla-cmake (porting CMake del Benzene di SourceForge). LGPL-3.0, C++, ~1 300 commit **[W]**. Dipende da Boost, Berkeley DB e dalla libreria SmartGame.
- `src/solver/DfpnSolver.cpp` **[W]**:
  - `DfpnBounds` (phi, delta) con controllo di coerenza.
  - Soglia del figlio: `GetDeltaBound(d) = max(d+1, d·(1+ε))`, ε predefinito 0 — la formula 1+ε di Pawlewicz–Lew, già tra i candidati del laboratorio.
  - Allargamento progressivo dei figli (`ComputeMaxChildIndex`).
  - Tabella con lock condiviso in lettura e lock "upgrade" in scrittura; le voci risolte non si sovrascrivono.
  - **DB persistente** delle posizioni risolte (`DBRead`/`DBWrite`, consultato prima della tabella, con `DB_VERSION` contro file vecchi, salvataggi periodici).
  - **Parallelo (SPDFPN)**: `TopMid` protetto da un mutex rilasciato mentre il thread esegue `MID` su un sottoproblema sotto una soglia di lavoro (`m_threadWork`, predefinito 1000); i limiti **virtuali** per thread stanno in una tabella separata (`VirtualBoundsTT`, `m_vtt`).
  - Nessuna gestione dei cicli: l'Hex non ne ha.
- Non letti: `DfpnHashTable`, `DfpnDB` (**[X]** per questa ricognizione).
- Verdetto: **adottare le idee** — schema TopMid/MID, limiti virtuali in tabella a parte, DB delle posizioni risolte con versione. Il codice no: LGPL con Boost e Berkeley DB, contro la regola "nessuna dipendenza esterna" (DESIGN 4.1), e senza cicli.

### 1.4 Fuego

Non ho trovato sorgente df-pn di Fuego; l'URL GitHub provato restituiva 404 **[X]**. Ricordo una ricerca a numeri di prova generica nella libreria SmartGame, ma non è verificato. Verdetto: **non utile** (niente di confermato).

### 1.5 Morat (Timo Ewalds)

- URL: https://github.com/tewalds/morat. MIT, C++, 137 commit **[W]**.
- `hex/agentpns.h` **[W]**: PNS multi-thread **su albero, senza tabella di trasposizione**; nodo con phi/delta a 32 bit, `work`, `refcount`; `refdelta() = delta + refcount` (perdita virtuale per i thread); `CompactTree` con raccolta dei rifiuti e compattazione, soglia adattiva (×1,3 / ×0,9); epsilon 0,25; ricerca alfa-beta corta alle foglie. I `.cpp` non sono stati letti.
- Verdetto: **adottare le idee**, di importanza secondaria: refcount come perdita virtuale, GC adattivo. Niente cicli, niente trasposizioni.

### 1.6 rlglab (Wu et al.): Killall-Go

- URL: https://github.com/rlglab/online-fine-tuning-solver **[W]**. Nessuna licenza visibile (LICENSE: 404) ⇒ tutti i diritti riservati finché non chiarito. Richiede GPU NVIDIA. Gestore e lavoratori comunicano attraverso un servizio di messaggi; i job generati dal gestore stanno in un file `.jobs`; gli alberi di soluzione sono pubblicati in SGF.
- La cartella `game_solver/` non era leggibile (404) **[X]**: non ho visto il codice del risolutore né la parola df-pn/PNS nel README.
- Codice pubblico di job-level PNS (Connect6/NCTU6): non trovato **[X]**.
- Verdetto: **adottare le idee** dalla documentazione (`docs/` sul risolutore distribuito) per il gestore (DESIGN 4.6). Nessun codice: licenza assente, GPU, dominio Go.

### 1.7 Čížek: Sprouts parallelo (SPOTS)

- URL: https://github.com/cizektom/spots. MIT, Copyright 2025 Tomáš Čížek **[W]**. Estensione C++ (`modules/spots_cpp`) più livello Python/Ray, 2 commit.
- Articolo: Čížek, Balko, Schmid, "Massively Parallel Proof-Number Search for Impartial Games and Beyond", AAAI 2026, arXiv 2511.10339; dichiara un'accelerazione di 332,9× su 1 024 core (dato dell'articolo, riportato e non letto da me).
- File in `include/spots/solver/`: `basic_pns.hpp`, `dfpn.hpp`, `dfs.hpp`, `parallel_dfpn.hpp`, `parallel_group.hpp`, `pn2s.hpp`, `pns_tree_manager.hpp`, `heuristics.hpp`, `solver.hpp` **[W, elenco controllato da me]**.
- `parallel_dfpn.hpp` **[W]**: due livelli — un master assegna job a lavoratori Ray su più nodi; dentro il lavoratore, thread a memoria condivisa. Con `branchingDepth > 0` i thread condividono un albero alto sotto mutex: ognuno prende il nodo più promettente, lo marca, rilascia il mutex, esegue df-pn su una copia privata, rientra per aggiornare. Con `branchingDepth == 0` è il PDFPN di Kaneko. Numeri di prova virtuali: alla complessità del figlio si somma il numero di thread che ci lavorano. Una "mailbox" per thread avvisa gli altri quando un nodo è provato, così fanno marcia indietro. Tabella a capacità fissa, senza GC.
- Verdetto: **adottare le idee** (con la possibilità legale di copiare frammenti, essendo MIT). È il riferimento pubblico più moderno per la distribuzione del lavoro, già tra i candidati di DESIGN fase 5 ("schema di Čížek 2025"). Non il sistema: giochi imparziali senza cicli, niente certificati, Ray/Python esclusi dalle nostre dipendenze.

### 1.8 Altro codice PNS legato a giochi risolti

- `davda54/pn-search` (Gomoku, GPL-3.0, C++) **[W, solo README]**: PNS con ricerca a dipendenze di Allis (minacce), non cicli. Non utile.
- Fanorona, Awari, Connect6, Lines of Action, Breakthrough: nessun sorgente PNS pubblico trovato **[X]**. Awari è stato risolto per analisi retrograda; esiste un dataset VU (DOI 10.48338/vu01-11wjke), non codice.
- Nessuna libreria generale df-pn + GHI trovata. Il "sorgente" vero per GHI restano gli articoli di Kishimoto–Müller (AAAI 2004; Information Sciences 2005) e Kishimoto 2010 (TCA), citati anche da KomoringHeights nel suo `docs/refs.md` **[W]**.
- OpenSpiel: non controllato.

---

## 2. Progetti di "gioco risolto"

### 2.1 Othello (Takizawa 2023)

- `eukaryo/reversi-scripts` (https://github.com/eukaryo/reversi-scripts): GPL-3.0, C++ e Python, 19 commit **[W]**. Pipeline dal README: controllo di risolvibilità a 50 caselle vuote dalla conoscenza accumulata; ricerca alfa-beta "ideale" che registra il numero di nodi e le foglie minime necessarie alla prova; costruzione dei limiti dalla radice fino a 50 vuote; **compressione di tutto in un unico grande file ordinato e deduplicato**; un giocatore che non perde mai costruito da quel file più Edax. Le modifiche a Edax (`edax-reversi-AVX-v446mod2`) non le ho viste **[X]**. La "verifica" è un controllo di coerenza tra limiti previsti e dimostrati, non un verificatore indipendente.
- Verdetto: **adottare le idee** — l'albero di prova minimo come oggetto da conservare e il file ordinato/deduplicato dei risultati come formato d'archivio (affine ai nostri certificati deduplicati, DESIGN 4.7).

### 2.2 Edax

- https://github.com/abulmo/edax-reversi, GPL-3.0, C **[W]**.
- `hash.c` **[W]**: voci con la posizione intera, limiti inferiore/superiore, due mosse e un campo `draft` che impacchetta data, costo (nodi spesi), profondità e selettività; bucket di `HASH_N_WAY` voci consecutive allineati a 32 byte; **lock a strisce** scelti con `hash_code & spin_mask` e doppio controllo; sostituzione della voce con `draft` minimo; `hash_prefetch`.
- `endgame.c` **[W]**: risolutori specializzati per le ultime mosse (`solve_1`…`search_solve_4`), ordinamento per parità, varianti di `count_last_flip` scelte in compilazione (scalare, BMI2, AVX-512).
- Non letti: `ybwc.c` (parallelo), `flip_avx_ppfill` **[X]**.
- Verdetto: **adottare le idee** — sostituzione per costo, lock a strisce invece di un lock per voce, posizione intera nella voce (come vuole DESIGN 4.3), risolutori specializzati vicino alle foglie (per noi: vicino ai 10 pezzi, dove il costo è dominato dalle letture del database).

### 2.3 Chinook (Schaeffer)

- Nessun codice di prova, di costruzione o dati dell'albero di prova trovati. `webdocs.cs.ualberta.ca/~chinook` reindirizza a una pagina di elenco del personale **[X]**.
- Esiste una copia di `code.c` (solo accesso ai database) in https://github.com/rhalbersma/chinook, senza licenza visibile **[W, solo elenco]**.
- Verdetto: **non utile come codice**. Gli articoli restano il riferimento (già nelle note `checkers_proof_lineage.md`).

### 2.4 Pentago (Geoffrey Irving)

- https://github.com/girving/pentago, licenza BSD, dati (3,7 TB) di pubblico dominio, C++ con Bazel, ~850 commit **[W]**. Il README cita circa 4 ore su 98 304 thread di un Cray.
- `end/compute.cc` **[W]**: lo spazio è diviso in sezioni per numero di pietre; ogni linea di una sezione è un job (`schedule_compute_line`, `compute_microline`); **contatori di dipendenza** (`missing_input_blocks`, `missing_microlines`, `unsent_output_blocks`) fanno partire i job quando gli ingressi sono pronti; valori impacchettati in coppie di bitboard (vince / non perde); canonizzazione per simmetria; blocchi compressi prima dell'invio.
- `data/filter.cc`, `compress.cc` **[W]**: prefiltro (permutazione di contesto, wavelet, impacchettamento ternario 5 valori per byte) seguito da zlib o lzma.
- `end/verify.cc` **[W]**: verifica **a campione** — posizioni casuali ricalcolate da zero sotto tutte le rotazioni. Non è un certificato.
- Verdetto: **adottare le idee** — il miglior esempio pubblico di grande calcolo distribuito ben ingegnerizzato: scheduling a contatori di dipendenza (utile al gestore e a `retro/`), "comprimi poi invia", verifica a campione indipendente come controllo di sanità in aggiunta ai nostri certificati. Lo strato MPI e le strutture specifiche no.

### 2.5 Malom (filetto, Gévay–Danner)

- https://github.com/ggevay/malom, GPL-3.0, C++ (risolutore) e C# (controllore), solo Windows **[W]**.
- `Malom_megoldas/retrograde.cpp` **[W]**: `solve(id)` in tre fasi; ogni cella tiene o un **contatore dei figli non risolti** o un valore; il contatore scende quando un figlio si risolve e a zero la posizione è persa; coda su disco a bucket. Nessun thread nel file: il parallelismo è fra processi lanciati dal controllore C# secondo il DAG dei settori, limitati dalla RAM libera. Passata di verifica separata (`verify.cpp`).
- Verdetto: **adottare le idee** per `retro/`: contatori dei figli, settori ordinati per dipendenze, verifica a posteriori. Codice no (GPL-3, Windows).

### 2.6 Connect 4 (Pascal Pons)

- https://github.com/PascalPons/connect4, AGPL-3.0, C++ **[W]**. `TranspositionTable.hpp`: due array paralleli di chiavi troncate e valori, dimensione prima, sovrascrittura sempre. `MoveSorter.hpp`: ordinamento per inserzione su array piccolo.
- Verdetto: **non utile** — didattico, e la licenza AGPL scoraggia ogni copia.

---

## 3. Motori di dama

### 3.1 `egdb_intl` (Ed Gilbert) — già nel progetto

- URL: https://github.com/eygilbert/egdb_intl; copia in `third_party/egdb_intl/`. **Boost Software License 1.0** **[L, `LICENSE_1_0.txt`]**: permissiva, si può copiare e modificare mantenendo l'avviso.
- Cosa ho letto **[L]**, `egdb/egdb_wld_tunstall_v2.cpp`, funzione `dblookup` (righe 530–740):
  - conta pezzi e dame, rifiuta materiale oltre `MAXPIECES`/`MAXPIECE` con `EGDB_SUBDB_UNAVAILABLE`, inverte i colori se il materiale bianco domina (`needs_reversal`, `reverse`);
  - calcola l'indice nella fetta (`position_to_index_slice`, in `builddb/indexing.cpp`, a coefficienti binomiali);
  - se il colore al tratto non è memorizzato ma l'altro sì, restituisce `EGDB_UNKNOWN` (lo stesso fenomeno che DESIGN 4.4 ha osservato nell'italiano);
  - per i file caricati interamente in memoria ("autoload") nessun lock: ricerca binaria sui sotto-indici e lettura diretta;
  - per gli altri, **un unico mutex globale** (`egdb_lock`) protegge cache LRU di blocchi da 4 KB (`update_lru`, `load_blocknum`) e ricerca del sotto-indice; la decodifica a corse (tabelle `runlength_table`, `value_runs_v2`) avviene fuori dal lock;
  - **lookup condizionale** (`cl`): se il blocco non è in cache restituisce `EGDB_NOT_IN_CACHE` invece di leggere il disco.
- Verdetto: **adottare il codice** come riferimento del formato (lo è già, per `egdb_raw/`); **adottare l'idea** del lookup condizionale per `egdb/` (non fidato): in df-pn una lettura costosa si può rinviare inizializzando il nodo con un'euristica e chiedendo il valore vero solo quando il nodo diventa critico. **Non** copiare il lock globale: con 28–112 thread diventa un collo di bottiglia (**[D]**, da misurare). `egdb_raw/` usa già `mmap` **[L, README]**, quindi la cache dei blocchi è delegata alle pagine del kernel.

### 3.2 Scan 3.1 (Fabien Letouzey, 10×10)

- Copia: https://github.com/rhalbersma/scan (versione 2019). GPL-3 secondo il README; il file LICENSE dava 404 **[W]**.
- `gen.cpp` **[W]**: catture prima, mosse tranquille solo se non ce ne sono; primi salti per tutte le pedine insieme con scorrimenti di bitboard; ricorsione per pezzo che toglie il pezzo catturato dalla maschera dei difensori (così non si salta due volte); per le dame tabelle precalcolate di raggi. Eliminazione dei duplicati con un test sulla direzione.
- `tt.cpp` **[W]**: voci da 16 byte (`static_assert`), lock a 32 bit, data, mossa, punteggio, profondità; grappoli da 4; sostituzione per età/profondità; corse fra thread tollerate.
- `bb_base.cpp`, `bb_comp.cpp` **[W]**: bitbase V/P/S a 2 bit, compressione RLE a byte, blocchi da 256 byte con indice dell'inizio di ogni blocco, ricerca binaria sul blocco e scansione lineare delle corse. **`probe` risolve le posizioni con cattura ricorrendo sui successori: si memorizzano solo posizioni quiete.** È esattamente il problema del nostro dominio (DESIGN 2.5), risolto allo stesso modo.
- `thread.cpp` **[W]**: solo ingresso/uscita; nel file letto Scan risulta a un solo thread di ricerca.
- Verdetto: **adottare le idee** (grappoli da 4 con lock corto, bitbase solo quiete con risoluzione per successori, blocchi piccoli con indice). Codice no: GPL-3 e geometria 10×10 con dame volanti.

### 3.3 GuiNN Checkers (Jonathan Kreuzer)

- https://github.com/jonkr2/GuiNN_Checkers, licenza **CC BY-NC-SA 3.0** **[W]**.
- `movegen.cpp` **[W]**: `uint32_t P[2]`, `K`, scorrimenti di 3, 4, 5 con maschere, `GetMovers`/`GetJumpers`, catture ricorsive con XOR del pezzo catturato. È la stessa famiglia del nostro `core/`.
- Verdetto: **non utile** oltre la conferma che il nostro schema è quello standard. Licenza non commerciale e condividi-allo-stesso-modo: da non copiare.

### 3.4 Repository di Ed Gilbert e Martin Fierz

- Repository pubblici di Gilbert **[W]**: `CheckerBoard` (C, molto attivo: aggiornato il 12-11-2026), `egdb_intl`, `GuiNN_Checkers` (fork con interfaccia ai database Kingsrow: `egdb.h`, `kr_db.cpp`), `GuiCheckers`. **Né Kingsrow né il costruttore dei database sono pubblici.**
- `CheckerBoard` (https://github.com/eygilbert/CheckerBoard) **[W]**: nessuna licenza visibile ⇒ tutti i diritti riservati. Contiene `source/dama.c` di Fierz (motore di dama italiana, 2002), `simplech.c`, `CB_movegen.c` (generatore a caselle per la GUI, regole inglesi), il file `11_man_italian.pdn` e una cartella `Perft-Italian` che, nella vista che ho controllato, contiene solo `Perft-Italian.vcxproj` e `.filters` **[W, controllato da me]**: il sorgente del perft italiano di Gilbert non è lì (forse altrove nel repository, non trovato).
- `dama.c` **[W]**: filtro "dama italiana: clean up capture list" che applica massimo di pezzi, preferenza per la presa di dama, più dame, prima dama. Non ho verificato se blocca la cattura delle dame da parte delle pedine, né se la quarta regola guarda la sola prima dama o la sequenza intera (il punto aperto di DESIGN 8.1).
- Cake (motore inglese di Fierz): copia in https://github.com/rhalbersma/cake, **Unlicense** (pubblico dominio) **[W]**; la pagina di Fierz annuncia anche https://github.com/martinfierz/cake (non aperto). `builddb4/dbmain.c` **[W]**: costruttore retrogrado per la dama inglese — fette indicizzate da (pedine e dame per colore, traversa della pedina più avanzata di ciascun colore, tratto); passate: inizializzazione, `resolvecaptures`, passate che scendono nelle fette già costruite (promozioni e avanzamenti della pedina di testa), propagazione a punto fisso, residuo = patta. 2 bit per posizione, un thread, `VirtualAlloc` (solo Windows). `index.c`, `lookup.c`, `compressdb3/` non letti.
- Verdetti: CheckerBoard e `dama.c` — **adottare le idee** come oracolo di regole e fonte di partite di prova; nessun codice (nessuna licenza). Cake `builddb4` — **adottare il codice o le idee** per `retro/`: è di pubblico dominio e l'unico costruttore 8×8 pubblico letto; l'indicizzazione per traversa della pedina di testa è proprio ciò che serve a limitare le fette. Va riscritta la parte delle regole (catture italiane, pedina che non cattura la dama) e resa portabile e parallela. Attenzione: `retro/` deve essere un oracolo indipendente da `core/`; adattarlo da Cake è compatibile con questo, purché le regole vengano da `REGOLE.md`.

### 3.5 Motori o generatori di dama ITALIANA open source

- **AndreaAcanfora/dama** (https://github.com/AndreaAcanfora/dama): MIT, TypeScript più Python per l'addestramento, 13 commit **[L, pagina]**. Maschere a 32 bit, priorità FID in quattro punti (la quarta formulata come "la dama che viene prima nella sequenza": se intenda solo la prima dama o il confronto lessicografico non è chiaro). Perft dalla posizione iniziale: 7, 49, 302, 1 469, 7 361, 36 473, 177 532, 828 783 (profondità 1–8). **Coincide con `core/PERFT.txt`** **[L, confronto mio]**. Avvertenza: dalla posizione iniziale fino a profondità 8 le priorità con più dame non intervengono mai, quindi l'accordo non dice nulla sul punto (4) delle priorità.
- **dctl** (Rein Halbersma, https://github.com/rhalbersma/dctl): Boost 1.0, C++23, header-only, ~1 970 commit, pre-alfa **[W]**. `core/rules/italian.hpp` **[L, testo citato integralmente]**: regole FID 2008 come costanti con numero d'articolo; precedenza come tupla `(num_captured_pieces, is_with_king, num_captured_kings, piece_order)`; `is_long_ranged_king = false`, `is_backward_pawn_jump = false`, `is_superior_rank_jump = true` (art. 5.3b — il nome è ambiguo: probabilmente segnala che esiste una restrizione di rango sulle catture, cioè la pedina non cattura la dama, ma va controllato nel codice delle azioni), `max_repetitions = 4`, `max_reversible_moves = 80`. La cartella `egdb/` (`binomial`, `build`, `database`, `index`) fa pensare a un costruttore retrogrado generico **[D, solo nomi]**.
- Altri risultati della ricerca (nada-attia/dama, bocaletto-luca/dama, JohnDev19/Dama-with-AI, py-draughts, rapid-draughts, kish): non aperti, dagli estratti sembrano interfacce o altre varianti **[D]**.
- Nessun motore italiano forte in C/C++ pubblico; Kingsrow Italian è chiuso.
- Verdetto: **adottare le idee** — dctl e `dama.c` come terza e quarta opinione sulle regole per i test (fuori dalla base fidata: i generatori della base restano scritti dalla sola `REGOLE.md`, DESIGN 4.2); la tabella perft come test esterno già superato.

### 3.6 Costruttori retrogradi aperti per l'8×8

Oltre a Cake `builddb4` (sopra) non ne ho trovati di leggibili: `EndlessLethe/DeepDraughts` (russa/brasiliana) dava 404 **[X]**; `ceebo/fairygen` esiste ma gioco e contenuto non verificati; il costruttore a 8 pezzi di Fierz, segnalato su damforum come scaricabile da fierz.ch, non l'ho trovato nella pagina **[X]**.

---

## 4. Tecniche a basso livello

Stockfish è GPL-3.0 **[W, intestazione di `bitboard.cpp`]**: copiarne codice rende GPL-3 tutto il binario che lo contiene. Le tecniche sotto sono schemi brevi, facili da riscrivere: si prendono le idee.

### 4.1 Tabella di trasposizione

- **Stockfish `tt.h`/`tt.cpp`** **[W]**: voce di 8 byte, grappolo di 32 byte (`static_assert`) con 3 voci e una parola da 64 bit che contiene tre frammenti di chiave da 21 bit; indice `mul_hi64(key, clusterCount)` (niente modulo, dimensione qualsiasi); età a 5 bit; sostituzione del minimo `depth − 8·età`. Campi atomici "rilassati", corse **tollerate** (nessun trucco XOR): una mossa sbagliata viene ricontrollata prima dell'uso. `clear()` fa azzerare a ogni thread la sua fetta, così le pagine nascono sul nodo NUMA giusto.
- **Per noi** la tolleranza alle corse va pesata diversamente. Una voce strappata non può falsificare la prova — il verificatore la respingerebbe — ma può far perdere molto lavoro o rendere impossibile estrarre il certificato. DESIGN 4.3 vuole già la posizione intera (96 bit + tratto) nella voce: con 12–13 byte di chiave più pn, dn, lavoro e stato, la voce naturale è di 24–32 byte, 2–4 per mezza riga di cache. Per la coerenza: lock a strisce (Edax), lock per voce in un byte (KomoringHeights), oppure seqlock / controllo XOR (**[D]**, nessun codice letto lo usa). La scelta è un esperimento del laboratorio.
- **Prefetch**: in df-pn i figli sono noti appena generate le mosse; chiedere le loro righe di cache prima di leggerle è il guadagno più ovvio (Stockfish lo usa tramite `get_cluster`, Edax ha `hash_prefetch`) **[W]**. Nessuna fonte letta misura il guadagno.

### 4.2 Pagine grandi e NUMA

- **Stockfish `memory.cpp`** **[W]**: su Linux arrotonda a 2 MB, `mmap` allineato e `madvise(MADV_HUGEPAGE)`; percorso esplicito `MAP_HUGETLB` con pagine da 1 GB solo se richiesto; su Windows `VirtualAlloc(MEM_LARGE_PAGES)`.
- **Stockfish `numa.h`** **[W]**: topologia letta da `/sys/devices/system/node/`, thread legati con `sched_setaffinity`, `NumaReplicated<T>` = una copia per nodo dei dati in sola lettura, costruita da un thread già legato a quel nodo (prima scrittura). Niente libnuma.
- **Per noi**: tabella in pagine grandi; copia per nodo NUMA delle parti calde del database e degli indici (già in DESIGN fase 5); thread legati. È tutto nel perimetro di DESIGN 4.6 ("affinità esplicita") ed è codice di poche decine di righe. Il cluster non confina i job (DESIGN 3.1), quindi l'affinità va impostata da noi.

### 4.3 Accesso al database dei finali

- **Syzygy, `src/syzygy/tbprobe.cpp` in Stockfish** **[W]**: `mmap(MAP_SHARED)` in sola lettura con `madvise(MADV_RANDOM)`; mappatura pigra con flag atomico e un mutex solo per la prima apertura, poi **nessun lock**; dati allineati a 64 byte; **indice sparso** (`sparseIndex[]` ogni `span` valori dà blocco e scostamento, senza ricerca binaria); dentro il blocco Huffman canonico su simboli Re-Pair con scorciatoia sulla lunghezza del simbolo (`decompress_pairs`); indicizzazione binomiale con simmetrie.
- **Confronto** con il formato Kingsrow v2 (**[L]**, `egdb_intl`): ricerca binaria sugli indici dei blocchi e dei sotto-blocchi, poi scansione lineare di byte a corse tramite tabelle di catalogo. Scan fa lo stesso in piccolo.
- **Per noi**: `egdb_raw/` (fidato) resta semplice e com'è. Le idee servono a `egdb/` (non fidato): niente lock nel percorso caldo; un indice più fitto costruito in memoria all'apertura al posto della ricerca binaria; ricodifica delle fette più usate in un formato a accesso diretto (2 bit per posizione dove la memoria lo consente — con 503 GiB, le fette calde possono stare in chiaro) — idea già presente in DESIGN fase 5 ("ricodifica in memoria"). Le 320 000 letture casuali al secondo misurate vanno prima scomposte (indice, mancanze di pagina, decodifica) con `perf`: nessuna fonte letta dà un numero di confronto.
- **PEXT/PDEP** (BMI2, veloci su Cascade Lake **[D]**): nella dama non ci sono pezzi a lungo raggio, quindi niente "magic bitboards"; utili invece per gli indici combinatori del database (comprimere le caselle libere dopo aver tolto i pezzi dell'altro colore). Guadagno atteso: piccolo e costante sul calcolo dell'indice.

### 4.4 Parallelismo

- Lazy SMP di Stockfish: tabella condivisa a corse tollerate, thread che cercano lo stesso albero **[W]**. KomoringHeights fa qualcosa di analogo variando le soglie per thread **[W]**.
- Benzene SPDFPN e SPOTS: limiti/numeri di prova **virtuali** per allontanare i thread dallo stesso sottoalbero; job sotto una soglia di lavoro; notifica ai thread quando un nodo viene provato **[W]**.
- Pentago: contatori di dipendenza che fanno partire i job; Malom: processi separati secondo un DAG, limitati dalla RAM **[W]**.
- Code a furto di lavoro (Chase–Lev), memoria condivisa fra processi con `shm_open`/`MAP_SHARED`, `mbind`/`set_mempolicy` come chiamate di sistema dirette: non letti in codice in questa ricognizione **[D]**.

### 4.5 Compilazione, banco e profilazione

- **Stockfish `Makefile`** **[W]**: `profile-build` = compila strumentato, esegue `bench`, ricompila con il profilo (`-fprofile-use -fno-peel-loops -fno-tracer` con gcc; `llvm-profdata merge` con clang); LTO (`-flto=full` con clang; con gcc ≤ 13 `-flto-partition=one`); `pext=yes` aggiunge `-DUSE_PEXT -mbmi2`.
- **`benchmark.cpp`** **[W]**: `bench` con posizioni fisse, tabella e thread fissati, profondità fissa; il totale dei nodi funge da firma che non deve cambiare dopo una modifica di sola velocità **[D per la firma]**.
- **Per noi**: un `bench` fisso a un thread per `core/`, `egdb/` e `solver/`, con firma (nodi, certificati prodotti); usato anche come carico per il PGO; `-march=cascadelake` fisso invece di `native` per un binario riproducibile.

### 4.6 Perft

- Il divario 35 contro 140 milioni di foglie al secondo non è interpretabile finché non si conoscono macchina e convenzioni di Gilbert (conteggio in blocco all'ultimo livello? tabella di hash nel perft?). Il suo sorgente `Perft-Italian` non è risultato leggibile **[X]**.
- Tecniche note: conteggio in blocco all'ultimo livello (`core/` ha già `count_successors`), tabella di hash nel perft, specializzazione per colore al tratto con template. **Gigantua** (scacchi) dichiara 1,47–2,05 miliardi di nodi al secondo con core a 4,5 GHz fissi, ma il sorgente non è pubblicato ("SOURCECODE WILL BE OUT SOON!") e non c'è licenza **[W]**: non utile.
- Per il risolutore il perft conta poco: in df-pn il costo per nodo è dominato da tabella, database e gestione dei figli. Il generatore va misurato *dentro* il risolutore prima di ottimizzarlo.

---

## 5. Licenze: cosa significano per noi

| Licenza | Codice | Conseguenza se copiamo codice |
|---|---|---|
| Boost 1.0 | `egdb_intl`, dctl | Libero, basta conservare l'avviso. |
| MIT, BSD | SPOTS, Morat, Pentago, AndreaAcanfora/dama | Libero, conservare l'avviso. |
| Unlicense | Cake (copia Halbersma) | Pubblico dominio. |
| LGPL-3 | Benzene | Possibile come libreria separata; con le sue dipendenze (Boost, Berkeley DB) viola comunque DESIGN 4.1. |
| GPL-3 | Stockfish, Syzygy in Stockfish, KomoringHeights, Edax, Scan, Malom, reversi-scripts | Tutto il programma che lo incorpora diventa GPL-3. |
| AGPL-3 | Connect 4 (Pons) | Come GPL, più l'obbligo verso chi usa il programma in rete. |
| CC BY-NC-SA | GuiNN Checkers | Non commerciale: da evitare. |
| nessuna dichiarata | CheckerBoard / `dama.c`, rlglab, Gigantua, Chinook `code.c` | Tutti i diritti riservati: solo lettura. |

Il progetto non ha ancora scelto una licenza (non l'ho trovata dichiarata nei documenti letti). Se un giorno si pubblica il software (DESIGN 1, punto 2), è più semplice non dover ereditare la GPL: per questo le raccomandazioni sotto prendono **idee** dal codice GPL e **codice** solo da quello permissivo.

---

## 6. Raccomandazione

**Ibrido: risolutore, gestore e certificati scritti da noi; idee prese con nome e indirizzo; codice altrui solo in pezzi isolati e con licenza permissiva.**

Perché non adottare un risolutore intero, argomentato da ciò che si è letto:

- **KomoringHeights** è l'unico con una gestione seria dei cicli, ma la affida a una tabella delle ripetizioni svuotata a ogni ricerca e a un flag di possibile ripetizione; non tiene l'insieme delle ipotesi di cui un risultato ha bisogno, che per noi è il cuore della correttezza (DESIGN 2.3). La sua tabella è costruita attorno al dominio dei pezzi in mano dello shogi; la prova si ricostruisce a fine ricerca. Ci resterebbe da togliere metà del programma e da riscrivere l'altra metà, sotto GPL-3.
- **Benzene** ha le parti giuste per il parallelo e un DB delle posizioni risolte, ma niente cicli, e porta Boost e Berkeley DB.
- **SPOTS** è MIT e moderno, ma ha capacità fissa senza GC, niente cicli, e la parte distribuita dipende da Ray.
- Il nucleo MID di df-pn che risparmieremmo vale poche centinaia di righe; ciò che costa — dipendenze condizionali, archivio dei testimoni, certificati — non lo fornisce nessuno.

Pezzi concreti da prendere:

1. **Codice**: nessun risolutore. `egdb_intl` resta il riferimento del formato (già usato). Cake `builddb4` (pubblico dominio) come punto di partenza per `retro/`, con le regole riscritte da `REGOLE.md`.
2. **Oracoli di test** (fuori dalla base fidata): perft di AndreaAcanfora (già concorde), `dama.c` di Fierz e `italian.hpp` di dctl per le priorità di cattura, `11_man_italian.pdn` come partite di prova. Utili soprattutto per la quarta priorità (DESIGN 8.1), dove servono posizioni costruite apposta.
3. **Letture da fare prima di scrivere `solver/`**: `dfpn.cpp` di DeepLearningShogi (df-pn corto e completo); `ttentry.hpp`, `transposition_table.hpp`, `regular_table.hpp`, `repetition_table.hpp` di KomoringHeights; `DfpnSolver.cpp` di Benzene; `parallel_dfpn.hpp` e `pns_tree_manager.hpp` di SPOTS; gli articoli di Kishimoto–Müller e Kishimoto 2010.

---

## 7. Le dieci cose più utili per il laboratorio (in ordine)

Dove una fonte ha misurato un guadagno lo cito; altrimenti indico solo il tipo di guadagno atteso.

| # | Tecnica | Dove si vede | Tipo di guadagno atteso |
|---|---|---|---|
| 1 | **Tabella con voci a grappolo nella riga di cache, indice `mul_hi64`, prefetch dei figli appena generati**; posizione intera nella voce come vuole DESIGN 4.3 | Stockfish `tt.cpp`; Scan `tt.cpp` (grappoli da 4 × 16 byte); Edax `hash.c` (`hash_prefetch`); KomoringHeights `regular_table.hpp` (indice) | meno attese di memoria per nodo: è la latenza dominante in una tabella di centinaia di GiB |
| 2 | **Sostituzione e GC per lavoro speso**, con premio ai risultati finali, soglia scelta a campione con `nth_element`, compattazione | KomoringHeights `ttentry.hpp`, `regular_table.hpp::CollectGarbage`; Edax `hash.c` (`draft` con costo) | meno riesplorazione a memoria limitata (candidato "politica della tabella" di DESIGN fase 5) |
| 3 | **Separazione fisica dei risultati dipendenti dal percorso** da quelli incondizionati; come linea di base, il flag `repeated` che impedisce di salvare in tabella le prove dipendenti da una ripetizione | KomoringHeights `repetition_table.hpp`; YaneuraOu `mate_dfpn.hpp` | correttezza a costo basso; confronto misurabile con la propagazione completa delle ipotesi |
| 4 | **Soglie 1+ε ed estensione in stile TCA** quando un figlio ha un risultato preso da profondità minore | Benzene `GetDeltaBound`; KomoringHeights `ExtendSearchThreshold`, `DoesHaveOldChild` | meno cambi di ramo e meno riesplorazione; progresso garantito sui cicli |
| 5 | **Database senza lock nel percorso caldo**: `mmap` con `MADV_RANDOM`, indice fitto costruito all'apertura, fette calde ricodificate in chiaro in memoria, una copia per nodo NUMA | Syzygy `tbprobe.cpp`; Stockfish `NumaReplicated`; contro-esempio: il mutex globale di `egdb_intl::dblookup` | più letture al secondo per thread e crescita lineare con i thread |
| 6 | **Lookup condizionale**: se il dato non è già in memoria, restituire "non in cache" e inizializzare il nodo con un'euristica; la lettura vera solo sui nodi critici | `egdb_intl` `dblookup(..., cl)` → `EGDB_NOT_IN_CACHE` | meno letture costose sui rami che df-pn abbandona |
| 7 | **Numeri di prova virtuali e job sotto soglia di lavoro** per il parallelo dentro un nodo; notifica ai thread quando un nodo è provato | Benzene `VirtualBoundsTT`, `TopMid`/`MID`; SPOTS `parallel_dfpn.hpp` (mailbox); Morat `refdelta` | efficienza parallela; SPOTS dichiara 332,9× su 1 024 core su Sprouts (dato dell'articolo, gioco senza cicli) |
| 8 | **Archivio persistente delle posizioni risolte con versione** e file finale ordinato e deduplicato | Benzene `DBRead`/`DBWrite` con `DB_VERSION`; reversi-scripts (`convert-abtree-all.py`) | riuso dei lemmi tra lavori e ripartenze; certificati più piccoli |
| 9 | **Pagine grandi, thread legati per nodo NUMA, azzeramento parallelo a prima scrittura; PGO + LTO con un `bench` fisso a firma** | Stockfish `memory.cpp`, `numa.h`, `tt.cpp::clear`, `Makefile` (`profile-build`), `benchmark.cpp` | meno mancanze di TLB; codice più veloce a parità di sorgente; regressioni di velocità visibili subito |
| 10 | **Costruttore retrogrado a fette** (traversa della pedina di testa), contatori dei figli, scheduling a contatori di dipendenza, verifica a campione indipendente | Cake `builddb4/dbmain.c`; Malom `retrograde.cpp`; Pentago `end/compute.cc`, `end/verify.cc` | `retro/` corretto e parallelo; base per un database proprio nel caso di riserva (DESIGN 4.4) |

Fuori classifica, a costo nullo: la tabella perft pubblica concorde con la nostra fino a profondità 8 (già fatto), e le posizioni costruite da `dama.c` e dctl per la quarta priorità di cattura.

---

## 8. Cosa non ho potuto verificare

- **Il perft italiano di Gilbert**: la cartella `Perft-Italian` di CheckerBoard mostra solo file di progetto Visual Studio; il sorgente non l'ho trovato. Il confronto 35 contro 140 milioni di foglie al secondo resta senza convenzioni.
- **Benzene** `DfpnHashTable` e `DfpnDB`; **Morat** file `.cpp`; **KomoringHeights** algoritmo di `CutAmount` e calcolo delle chiavi di percorso (`path_keys.hpp`).
- **rlglab**: sorgente del risolutore (`game_solver/`, 404) e licenza.
- **Fuego** df-pn, **Chinook** (sito non più raggiungibile, nessun dato di prova trovato), sorgenti di **Gigantua**, `ybwc.c` di **Edax**, le modifiche a Edax di **Takizawa**.
- **dctl**: il significato esatto di `is_superior_rank_jump` e il contenuto di `egdb/`.
- **`dama.c` di Fierz**: se la quarta priorità confronta solo la prima dama o l'intera sequenza, e se vieta alla pedina di catturare la dama.
- Il costruttore a 8 pezzi di Fierz e qualunque costruttore retrogrado per la dama italiana: non trovati.
- Tutte le letture marcate **[W]** sono passate per un riassunto automatico del file: prima di riscrivere una tecnica nel nostro codice, il file originale va riletto per intero.
