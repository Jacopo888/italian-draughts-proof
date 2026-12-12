# Scansione di coerenza veloce — progetto, argomenti, misure

Stato: motore veloce implementato in `verify/` (`dama_verify scansione esegui --motore veloce`), motore di riferimento conservato senza modifiche (`--motore riferimento`). Data: 2026-11-13. La specifica della scansione è `docs/SCANSIONE.md` ("la specifica"): questo documento dice che cosa cambia nel **modo di calcolarla**, perché il risultato è lo stesso, che cosa entra nella base fidata, quanta memoria serve fino a 10 pezzi e quanto è più veloce.

Il motore veloce è il predefinito solo perché tutte le prove richieste passano (sezione 7); il coordinatore può tornare al riferimento con `--motore riferimento` finché non lo accetta.

**Revisione 2 (2026-11-13), sezioni 10–13.** Quattro cambiamenti di struttura, decisi dal coordinatore: (A) una sola fonte di mosse nel percorso fidato — le funzioni sulle maschere sono nel modulo del generatore (`movegen.cpp`), provate contro di esso e confrontate con `core/` e `ref/` da `scripts/confronta.py`; (B) unità più piccole di una fetta, con ripresa e parallelismo tra processi e una composizione fidata che dà il rapporto monolitico; (C) finestre (le unità stesse) con le tabelle in memoria entro un bilancio, per 9–10 pezzi; (D) simmetria dei colori facoltativa (lemma 3 della specifica). Le sezioni 1–9 descrivono la prima versione; dove sono superate lo dice una nota.

## 0. In breve

- **Che cosa dimostra e riporta**: niente cambia. Stesso teorema (specifica 1.5), stesse funzioni (le nuove sono uguali alle vecchie per argomento e per prova esaustiva), stesso rapporto campo per campo tranne le statistiche dichiarate (`eseguibile`, `thread`, `secondi`, `espansioni_*`). Verificato rapporto per rapporto contro il riferimento e contro i 135+ rapporti già fatti (sezione 7).
- **Velocità** (portatile, condiviso: rapporti indicativi; sezione 6): fetta 1112, un thread, **18,3 µs → 1,55 µs per posizione**, ×11,9 rispetto al riferimento come ha girato finora (con R4), ×9 rispetto al riferimento senza R4; a tre thread ×7,7–13 secondo la fetta (le fette di sole dame guadagnano meno). Senza tabelle in memoria (il modello dei 10 pezzi) 1,5–2,8 volte più lento che con le tabelle. Sul cluster ci si aspetta ×8–12: da misurare con i comandi di 6.5.
- **Memoria**: nessuna tabella per collocazione. Fino a 8 pezzi le fette più usate si tengono in tabelle piatte da 2 bit per posizione, e per la fetta in esame i nodi risolti (2 bit) e le classificazioni (4 bit) per collocazione e tratto: al più circa 56 GB per la fetta più esigente, contro 159 GB del riferimento, e ogni tabella è facoltativa (bilancio `--memoria-piatta`); a 9–10 pezzi, se non c'è memoria, **0 bit per posizione**: tutto si legge dal database compresso con i punti di controllo (1,7 GB per 2–10 pezzi). Sezione 5.
- **Base fidata**: ≈ 2 060 righe nuove, commenti compresi (sezione 4), di cui ≈ 390 sono `Solver<G>`, una seconda scrittura del codice di `scan_core.cpp`, e ≈ 90 una seconda scrittura delle mosse semplici e dell'esistenza di una presa (decisione aperta, 3.3 e 9).
- **Diagnostico R4**: spento se non richiesto (`--r4-alternativa`), in entrambi i motori.

---

## 1. Dove vanno i 16 µs del riferimento

Misura con un programma di prova (non nel repository) che rifà le due fasi del riferimento con le sue stesse funzioni, cronometrando con `steady_clock` le chiamate attraverso un `Instance` e un `RawReader` che fanno da involucro; portatile (i5-8350U), un thread, senza diagnostico R4, fetta 1111 (4 pezzi, 1 322 400 posizioni; la 1102 dà proporzioni uguali entro il 10 %). `perf` non è disponibile in WSL; `gprof` deforma le funzioni piccole (raddoppia il tempo totale) ed è servito solo per contare le chiamate. Il portatile era condiviso con altri lavori: i numeri assoluti oscillano del ±30 %, le proporzioni no.

| voce | µs per posizione | quota | chiamate per posizione |
|---|---|---|---|
| enumerazione e `validate` | 0,17 | 1 % | — |
| indice proprio: `Placement::rank`, `encode_key`, `rank_masks` (fase 1), `rank_masks` nel classificatore e nella memoria (fase 2) | 1,0 + 1,5 + 0,5 = **2,9** | 15 % | 1 + 3,8 + 1,2 (≈ 390 ns ciascuna: i multinomiali si calcolano con divisioni) |
| successori: `Generator::successors` + 13 byte per successore + ordinamento (fase 1: tutte le posizioni; fase 2: foglie ed espansioni) | 3,1 + 4,1 = **7,2** | 37 % | 1 + 1,23 (≈ 3,1 µs ciascuna; il solo generatore ≈ 2,1 µs) |
| `leaf` senza lettura: due `complete_capture_sequences` complete, materiale, copertura | 1,6 + 0,4 = **2,0** | 10 % | 1 + 0,22 |
| letture `egdb_raw::lookup` (scansione lineare in media di ~2000 byte del blocco) | 3,8 + 0,9 = **4,7** | 24 % | 0,72 + 0,19 (≈ 5 µs ciascuna) |
| grafi di espansione (allocazioni, `unordered_map` di stringhe, punti fissi), memoria per thread, `check_leaf` | ≈ **2,6** | 13 % | 0,19 grafi, 0,28 nodi |
| **totale** | **19,6** | | |

Altre voci:

- **diagnostico R4**: nel riferimento è attivo per difetto e rifà la fase 2 con un secondo generatore (successori alternativi per ogni posizione con presa) e un secondo espansore: +32 % sul totale (fetta 1112, un thread: 339 s contro 256 s, 6.1);
- **due fasi**: la fase 2 rigenera i successori di ogni foglia già generati in fase 1 (3,1 µs × 0,72) e rilegge le classificazioni dalle tabelle passando per l'indice proprio (1,5 µs);
- **attese di memoria**: con le fette fino a 4 pezzi le tabelle stanno in cache; a 6 pezzi (1 GB di tabelle) la lettura `arr[s][i]` di ogni successore è un fallimento di cache, ma pesa poco rispetto ai 390 ns del calcolo dell'indice che la precede;
- **thread**: nessuna contesa (le tabelle condivise si scrivono con operazioni atomiche rilassate, i blocchi di combinazioni si prendono con un contatore atomico); 8 thread su 4 core danno 3,6–3,8 volte un thread (RISULTATI_SCANSIONE: è l'hyperthreading, non contesa).

In breve: non c'è un collo di bottiglia unico. Il costo viene dalla rappresentazione (posizioni da 32 byte, chiavi in stringhe, funzioni di una riga in un'altra unità di compilazione, divisioni nell'indice), dal lavoro rifatto (successori generati due volte, prese cercate per intero tre volte per posizione) e dalla lettura casuale del database. Il motore veloce attacca tutte e tre le cose.

---

## 2. Che cosa cambia (sintesi)

| | riferimento | veloce |
|---|---|---|
| posizione | `Position` (32 caselle) e chiave di 13 byte (`std::string`) | tre maschere a 32 bit + tratto (`fast::Bits`): sono esattamente i tre interi della chiave di 13 byte |
| enumerazione e indice proprio | combinazione colessicografica × parola lessicografica (specifica 4.2) | **la stessa**, con lo stesso contatore; l'indice dalla posizione si ricalcola con le stesse formule (`FastRank`) |
| fasi | fase 1 (classificazione di tutta la fetta in tabelle da 1 byte), fase 2 (controllo delle foglie) | **una passata**: per ogni posizione si classifica e, se è una foglia, si controlla subito; le tabelle per collocazione sono facoltative (classificazioni in 4 bit, nodi risolti in 2 bit, entro il bilancio di memoria) e si riempiono quando serve |
| classificazione κ | `classify` = `DamaInstance::successors` + `DamaInstance::leaf` (generatore completo, due ricerche complete delle prese, lettura) | `fast::classify`: stessi passi, nello stesso ordine; "ha una presa" e "ha una mossa senza presa" calcolati sulle maschere |
| successori | `dv::Generator::successors` per tutte le posizioni | posizioni **con** presa: `dv::Generator::successors` (invariato); posizioni **senza** presa: le mosse di REGOLE 3 sulle maschere (`quiet_successors`) |
| valori del database | `egdb_raw::Database::lookup` (ricerca binaria del blocco + scansione lineare in media di ~2000 byte) | `egdb_raw::FastReader::lookup`: stessi passi, scansione da un punto di controllo (≤ 256 byte); per la fetta, le sue promozioni e le fette con un pezzo in meno, tabelle piatte da 2 bit per posizione decodificate in sequenza |
| espansione e controllo per foglia | `Expander::solve`, `check_leaf` (`scan_core.cpp`) | `Solver<G>::solve`, `Solver<G>::check_leaf` (`scan_solver.hpp`): lo stesso codice, riga per riga, su un tipo di nodo qualsiasi, con buffer riusati |
| memoria dei nodi esclusi risolti | tabella da 1 byte per collocazione e tratto (fetta) + tabella hash per thread (resto) | per la fetta, se il bilancio lo permette, **2 bit** per collocazione e tratto (il valore esatto; NL_W e NL_B se ne ricavano per dualità); per il resto una tabella a dimensione fissa condivisa dai thread, una parola atomica da 64 bit per voce con il **codice esatto** della posizione e il risultato |
| diagnostico R4 alternativa | sempre attivo (`--senza-r4` per toglierlo) | **spento** se non richiesto (`--r4-alternativa`); quando è spento non costa né tempo né memoria |

Il rapporto ha lo stesso formato e, campo per campo, lo stesso contenuto, salvo i campi che la specifica (5.1) dichiara statistiche: `eseguibile`, `thread`, `secondi`, `espansioni_*` (e quindi `impronta`).

---

## 3. Perché il risultato è lo stesso

Il teorema della specifica (1.5) usa quattro ingredienti: le mosse `succ(q)` del generatore fidato (H1), il predicato `foglia` del controllore sul lettore del database (H2), l'enumerazione completa (H3), il controllo C_X(q) su ogni foglia (H4). Il motore veloce cambia il modo di calcolare ciascuno, mai che cosa si calcola. Per ogni cambiamento: che cosa calcola il riferimento, che cosa calcola il veloce, perché sono uguali, quale prova lo controlla.

### 3.1 Maschere al posto di `Position` e chiave

La chiave di 13 byte di CERTIFICATI 5.5.2 è (tratto, bianchi, neri, dame) con il bit n−1 per la casella n. `fast::Bits` contiene gli stessi tre interi e il tratto. Le conversioni `from_position`, `to_position`, `from_key`, `to_key` sono biiezioni scritte una casella alla volta; `valid(p)` è `dv::validate` per posizioni fatte di codici di pezzo noti (nessuna pedina bianca su 1–4, nessuna nera su 29–32). **Prova**: su ogni posizione delle fette da 2 a 4 pezzi (entrambi i tratti, 12 817 672 posizioni valide e quelle non valide) e su 300 000 posizioni casuali da 2 a 12 pezzi, `to_position(from_position(p)) == p`, `to_key == cert::encode_key`, `from_key(encode_key(p)) == from_position(p)`, `valid == validate`.

### 3.2 "Ha una presa" sulle maschere

Il riferimento chiede `complete_capture_sequences(q)` (tutte le sequenze complete di presa di tutti i pezzi di chi muove, REGOLE 5.2 punto 2) e guarda se l'insieme è vuoto: passo 2 di `DamaInstance::leaf` per chi muove, passo 3 per l'altro giocatore; `Generator::successors` lo usa per decidere tra prese e mosse semplici.

`fast::has_capture(p, lato)` risponde se esiste un **primo salto**: un pezzo del lato, una direzione permessa (pedina: solo in avanti; dama: tutte, FID 1.1.5.3 a, c), la casella vicina con un pezzo avversario (per una pedina: non una dama, 1.1.5.3 b), la casella dopo libera, entrambe sulla scacchiera. Le caselle vicine vengono dalla tabella letterale di REGOLE 2.3 (`dv::neighbour`, la stessa del generatore), trascritta all'avvio in tre maschere per casella e direzione (`Geometry`: casella vicina; casella saltata e casella d'arrivo, 0 se una delle due è fuori dalla scacchiera).

Perché è la stessa cosa: in `PieceCaptureSearch::extend` la prima chiamata (lunghezza 0) prova le quattro direzioni con `can_jump`; se una riesce, la ricorsione prosegue e ogni ramo finisce in una foglia con lunghezza ≥ 1, che viene registrata: l'insieme non è vuoto. Se nessuna riesce, dalla radice non parte nulla e non si registra niente (la sequenza vuota non si registra). Per il primo salto `can_jump` controlla esattamente le condizioni elencate sopra: `taken_` è ancora vuoto, la casella d'arrivo è libera (non può essere l'origine, che sta due caselle indietro sulla stessa diagonale), e il vincolo della promozione durante la presa (REGOLE 4.4) riguarda solo i salti successivi al primo. Quindi `has_capture(p, lato) ⇔ complete_capture_sequences(p con lato al tratto) ≠ ∅`. **Prova**: le due risposte per entrambi i lati, su tutte le posizioni della prova 3.1.

### 3.3 Le mosse senza presa sulle maschere

Quando chi muove non ha prese, `Generator::successors` restituisce `append_quiet_moves`: per ogni pezzo e ogni direzione permessa, un passo su una casella libera, la promozione della pedina che arriva sull'ultima riga, il tratto che passa (REGOLE 3, 5.2 punto 1); posizioni tutte distinte. `fast::quiet_successors` fa la stessa cosa sulle maschere, con la stessa tabella dei vicini e la stessa regola di promozione (Bianco su 1–4, Nero su 29–32). `has_quiet(p)` dice se ce n'è almeno una.

Le posizioni con una presa continuano ad avere i successori dal generatore fidato (`DamaGraph::successors` chiama `dv::Generator::successors` e converte): REGOLE 4–5 (sequenze, priorità R1–R5, raggruppamento 5.5) restano scritte in un solo posto.

**Prova**: su tutte le posizioni della prova 3.1, l'insieme dei successori calcolato dal motore veloce (mosse sulle maschere se non c'è presa, generatore altrimenti) è uguale, come insieme di codici esatti, a `Generator::successors`, senza ripetizioni; e, se non c'è presa, `has_quiet ⇔ Generator::successors ≠ ∅`.

*Revisione 2: queste funzioni sono ora in `movegen.cpp` (`dv::has_capture`, `dv::quiet_moves`, `dv::has_quiet_move` su `dv::Masks`), la nota che segue è risolta (sezione 10.1).*

**Nota per il coordinatore.** La specifica 1.1 dice "Nessun'altra fonte di mosse entra nel percorso fidato". Con il motore veloce le mosse **senza presa** e la sola **esistenza** di una presa vengono da `scan_fast.cpp` (circa 90 righe con i commenti), non da `movegen.cpp`; sono uguali per l'argomento qui sopra e per la prova esaustiva, ma sono una seconda scrittura di REGOLE 3 e del primo passo di REGOLE 4.1 dentro la base fidata. Le prese complete restano solo in `movegen.cpp`. L'alternativa "solo `movegen.cpp`" (mosse semplici e "senza mosse" dal generatore su `Position`) è misurata in 6.2: **3,1 volte più lenta**. La frase della specifica è stata lasciata com'è (non è un chiarimento: è una scelta); la sezione 9 la elenca tra le domande aperte.

### 3.4 La classificazione κ

`scan::classify` del riferimento: `succ(q)` vuoto → `SM`; altrimenti `DamaInstance::leaf(q)`: passo 2 (chi muove ha una presa) → `NF presa_al_tratto`; passo 3 (l'altro avrebbe una presa) → `NF presa_avversaria`; passo 4 (un giocatore senza pezzi) → `NF senza_pezzi`; passo 5 (`copre(materiale, tratto)` falso) → `NF non_coperta`; passo 6 (valore sconosciuto) → `NF sconosciuto`; altrimenti `F(v)`.

`fast::classify` fa gli stessi passi nello stesso ordine. Il primo diventa "nessuna presa e nessuna mossa semplice" (per 3.2 e 3.3 è proprio `succ(q) = ∅`: se c'è una presa c'è almeno un successore). Se c'è una presa il passo 2 risponde subito, e un successore esiste, quindi non serve guardare le mosse semplici. `copre` è la stessa funzione del lettore (`RawReader::covers` dell'adattatore `kingsrow2`, o della tabella finta), tabulata una volta per i materiali con al più 5 pezzi per tipo (gli altri chiedono direttamente al lettore). `valore` vedi 3.5. **Prova**: `fast::classify(p) == scan::classify(DamaInstance, p)` (tipo, valore, motivo, come byte di `encode`) su tutte le posizioni della prova 3.1, con una tabella finta che produce tutti i casi (senza mosse, prese, non coperte, sconosciute, foglie); con il database reale l'uguaglianza segue dalle prove dei rapporti (7).

### 3.5 I valori del database: `egdb_raw::FastReader`

Il riferimento chiama `RawReader::value(q)` dell'adattatore, cioè `Database::lookup` e la tabella V/P/S. Il motore veloce converte le maschere nel formato di `egdb_raw` (dentro ogni gruppo di quattro bit l'ordine si rovescia: la stessa formula `4r + (3 − c)` dell'adattatore) e chiama `FastReader::lookup`, poi la stessa tabella (Win→V, Draw→P, Loss→S, Unknown→sconosciuto; NotCovered/NotStored → la stessa eccezione).

`FastReader::lookup` segue `Database::lookup` passo per passo (FORMATO 8) e cambia tre cose:

1. **Normalizzazione e indice**: le stesse decisioni di `Impl::coverage` e `normalize` (nessun pezzo → V/S senza leggere; più di 5 per lato o più pezzi di quelli caricati → non coperta; stessa regola di ribaltamento; colore non memorizzato → NotStored), con `rev32_fast` e `slice_index_fast`. `rev32_fast` è la rete di scambi classica (bit adiacenti, coppie, quartetti, byte, mezze parole): ogni passo sposta gruppi di bit disgiunti, quindi la funzione è lineare su GF(2) come `rev32`; due funzioni lineari uguali sui 32 vettori a un bit sono uguali ovunque (la prova controlla i 32 vettori e un milione di valori casuali). `slice_index_fast` sono le stesse formule di `rank_off`, `rank_rev`, `rank_fwd` e `slice_index` (FORMATO 4.2–4.3) senza i controlli degli argomenti (gli argomenti arrivano da posizioni valide e normalizzate) e con accesso diretto alle tabelle. Prova: uguale a `slice_index` su ogni posizione di cinque fette e su un milione di posizioni casuali da 2 a 10 pezzi.
2. **Punti di controllo**: `lookup` scandisce il blocco dall'inizio sommando le lunghezze dei codici finché non supera l'indice cercato (FORMATO 5.3, `decode_in_block`). Il lettore veloce conserva, per ogni blocco da 4096 byte, 15 numeri: quante posizioni coprono i codici prima dei byte 256, 512, …, 3840 del blocco. Per l'indice i sceglie l'ultimo punto con numero ≤ i − (primo indice del blocco) e chiama **la stessa** `decode_in_block` da quel byte, con quel primo indice. La somma delle lunghezze dei codici prima del punto è esattamente la quantità che `decode_in_block` avrebbe accumulato arrivando lì, e il punto scelto è prima del codice che contiene i (il numero non supera i); quindi il ciclo arriva allo stesso codice con lo stesso scarto. I numeri si calcolano una volta con una passata completa sui flussi (la stessa di `verify_decode`, che rifà anche i suoi controlli: i codici di un blocco intermedio sommano esattamente allo span dichiarato dal `.idx1`, l'ultimo blocco finisce dove finisce il flusso). Memoria: 60 byte per blocco (1,5 % dei dati compressi).
3. **Tabelle piatte**: per alcune fette, tutti i valori di (fetta normalizzata, colore) decodificati in sequenza in 2 bit per posizione (il valore reale 0..3 di FORMATO 5.5). La decodifica percorre ogni blocco dal primo codice, per ogni codice la sua lista di run (FORMATO 5.3: triple valore virtuale, lunghezza) e scrive le posizioni da `primo indice + somma precedente` per la lunghezza della run, tagliando l'eccesso dell'ultimo codice della sottofetta (FORMATO 0.1, 5.2); poi `vmap` (5.5). È la stessa lettura di `virtual_value_in_code` fatta per tutte le posizioni in ordine invece che per una. La decodifica controlla che ogni blocco intermedio finisca esattamente sul primo indice del successivo.

Il motore veloce tiene piatte, finché stanno nel bilancio di memoria (`--memoria-piatta`, predefinito un quarto della memoria fisica), nell'ordine: la fetta in esame (entrambi i tratti), le due fette di promozione, le quattro fette con un pezzo in meno (tra la prima e le altre il bilancio serve anche alla memoria dei nodi risolti, 3.7). Le tabelle si costruiscono prima dei thread e si liberano alla fine della fetta.

**Prove** (`egdb_raw/tests/fast_tests.cpp`, ctest `egdb_fast_paths_database`; `unit_tests.cpp` per le funzioni senza database): (a) esaustiva: ogni posizione valida di ogni materiale con 2–4 pezzi, entrambi i tratti (12 817 672 posizioni): `Database::lookup == FastReader::lookup` con soli punti di controllo `==` con tabelle piatte, e ogni indice di ogni (fetta, colore) piatta da ≤ 4 pezzi raggiunto (quindi la tabella piatta è confrontata indice per indice); (b) 5 000 000 posizioni casuali su tutte le fette fino al massimo caricato (8 sul database reale), le tre risposte uguali, e le posizioni non valide rifiutate da tutti; (c) 8 thread che ripetono le letture; (d) sul database sintetico di `unit_tests.cpp`, che contiene valori sconosciuti, righe `.` e un colore non memorizzato (casi che i file reali 2–8 non hanno), le tre risposte uguali; un byte corrotto fa fallire la costruzione dei punti di controllo.

### 3.6 `Solver<G>`: lo stesso codice di `Expander` e `check_leaf`

`scan_solver.hpp` è `Expander::solve` e `check_leaf` di `scan_core.cpp` riscritti come modello C++ su un tipo di nodo qualsiasi. Le differenze, tutte fuori da ciò che si calcola:

- il nodo ha un **codice esatto** a 64 bit (codici uguali ⇔ nodi uguali); l'indice dei nodi del grafo è una tabella a indirizzamento aperto sul codice invece di `std::unordered_map` sulla chiave. Il codice delle posizioni (`code57`) è: caselle occupate (32 bit), il tipo di ogni casella occupata in ordine crescente (2 bit l'una, al più 12 pezzi), il tratto; è iniettivo perché da esso si ricostruisce la posizione (la prova lo ricostruisce);
- i vettori di lavoro stanno nell'oggetto e si riusano da un grafo all'altro (il riferimento li alloca a ogni grafo);
- i successori possono arrivare in qualsiasi ordine. Il riferimento li ha ordinati per chiave. Il massimo punto fisso e gli attrattori sono definiti su insiemi (specifica 1.3, 3.2); l'algoritmo con contatori dipende dall'ordine solo nell'ordine in cui toglie i nodi, non nell'insieme finale (argomento (a)–(b) di specifica 2.3, che non usa l'ordine). `check_leaf` calcola "esiste", "per ogni" e un massimo: non dipendono dall'ordine.

L'ordine di visita (prima entrato, primo uscito), il limite di espansione e i messaggi d'errore (stessi testi, stesso FEN) sono quelli del riferimento; anche il caso della corsa di specifica 2.4 (la radice arriva in memoria da un altro thread tra la prima consultazione e la costruzione) è trattato con lo stesso codice. **Prove**: tutti gli esempi astratti della specifica 7 (G10, G04, cicli con e senza uscita, autoanello, limite) passano su **entrambe** le versioni, attraverso `InstanceGraph`, con risposte uguali per ogni foglia; lo stesso per la prova della corsa (memoria che manca la prima consultazione).

### 3.7 La memoria dei nodi risolti

Specifica 2.4: una memoria può dimenticare, mai sbagliare, perché il risultato di un nodo escluso è lo stesso in ogni grafo che lo contiene (lemma 2). La tabella condivisa `SharedSolved` ha 2^k voci da 64 bit: bit 63 "usata", bit 57–60 i quattro bit di `encode_solved` (NL_W, NL_B, valore), bit 0–56 il codice esatto `code57`. Ogni lettura e scrittura è un'operazione atomica su una parola intera: una lettura vede una parola scritta per intero da qualche `put`, cioè una coppia (codice, risultato) corretta; restituisce il risultato solo se il codice è quello cercato. Una scrittura può sostituire un'altra voce (dimenticare). Quindi la tabella risponde solo risultati esatti, qualunque sia l'ordine dei thread.

Per i nodi della fetta in esame c'è in più, se sta nel bilancio di memoria, `SliceSolved`: 2 bit per collocazione e tratto (indice proprio, `FastRank`), 0 = non ancora risolto, 1 + valore esatto per chi muove. NL_W e NL_B non si conservano perché ne sono funzione: `Solver::solve` controlla per **ogni** nodo risolto la dualità NL_X = complemento dell'attrattore dell'avversario (specifica 3.2; se no, `FALLITA`), e il valore per chi muove è V se il nodo è nell'attrattore di chi muove, S se è in quello dell'altro, P altrimenti; quindi NL di chi muove = (valore ≠ S), NL dell'altro = (valore ≠ V). `put` ricalcola NL dal valore e rifiuta (errore interno) un risultato che non coincide. La scrittura è un OR atomico di due bit su una parola che parte da 0: due thread che risolvono lo stesso nodo scrivono lo stesso valore (lemma 2), nodi diversi scrivono bit diversi. Un nodo della fetta si cerca e si scrive solo lì, gli altri solo nella tabella condivisa. È la tabella da 1 byte del riferimento in un quarto dello spazio (e senza il bit di NL ridondante).

Differenza con il riferimento: senza bilancio di memoria (per esempio a 10 pezzi) le posizioni della fetta usano la tabella condivisa, che dimentica: si ricalcolano più grafi (6.2), cambiano i contatori `espansioni_*` (statistiche), non le risposte.

### 3.8 Una passata invece di due

Il riferimento classifica tutta la fetta (fase 1) e poi controlla le foglie (fase 2), leggendo le classificazioni dei successori della stessa fetta dalle tabelle della fase 1. Il motore veloce, per ogni posizione nell'ordine dell'enumerazione, la classifica e, se è una foglia, la controlla subito, classificando i successori quando servono. È la stessa funzione: la specifica 2.2 dice già che la tabella è "`classify`, solo memorizzata", e una funzione pura memorizzata o ricalcolata dà gli stessi valori.

Se il bilancio di memoria lo permette, il motore veloce memorizza anche lui le classificazioni delle posizioni della fetta (`SliceClassified`, 4 bit per collocazione e tratto: 0 = non ancora calcolata, altrimenti tipo, valore e motivo): la prima volta che una posizione della fetta serve (come posizione enumerata o come successore) si calcola con `classify` e si scrive con un OR atomico su un nibble che parte da 0; due thread che la calcolano scrivono lo stesso nibble. È la tabella della fase 1 del riferimento, riempita quando serve invece che prima, in metà dello spazio. Le posizioni di altri materiali (promozioni, prese) si classificano ogni volta.

Tutti i contatori del rapporto sono somme sulle posizioni (o sulle foglie) di quantità che dipendono solo dalla posizione: non dipendono dall'ordine né dalla divisione tra thread. Le righe di esempio sono le prime `--esempi` nell'ordine (indice proprio, tratto), come nel riferimento: ogni thread visita i suoi blocchi di combinazioni in ordine crescente, quindi i suoi primi esempi sono i suoi più piccoli, e la fusione ordina e tiene i primi.

Il riferimento, se alla fine della fase 1 trova errori d'indice o un conteggio diverso dalla dimensione della fetta del database, si ferma senza fare la fase 2: il rapporto `FALLITA` ha i campi del controllo per foglia a zero. Il motore veloce fa gli stessi controlli alla fine della passata e, in quel caso, azzera gli stessi campi: il rapporto `FALLITA` è lo stesso. (Per gli altri fallimenti — limite di espansione, eccezione — i contatori di un rapporto `FALLITA` sono parziali e dipendono dai thread già nel riferimento: lì conta solo la riga `stato`.)

### 3.9 Enumerazione e indice proprio (H3)

*Revisione 2: superata.* `FastRank` non c'è più; il motore veloce enumera per configurazione delle pedine (`MenKings`, specifica 4.2 come modificata) e controlla l'indice per pedine calcolato dalla posizione contro il contatore; l'indice proprio serve solo all'ordine delle righe d'esempio (sezione 10.3). `SliceSolved` e `SliceClassified` (3.7, 3.8) sono diventate `WindowSolved` e `WindowClassified`, le stesse tabelle ristrette a una finestra.

L'enumerazione è quella della specifica 4.2: stesse combinazioni (`Placement::unrank_combo`, `next_combo`), stesse parole (`std::next_permutation` dalla parola ordinata), stesso contatore, stesse collocazioni non valide. Il controllo dell'indice: il riferimento calcola per ogni posizione `Placement::rank` (dalla posizione) e `Placement::rank_masks` (dalla chiave) e conta in `errori_indice` ogni differenza dal contatore. Il veloce calcola per ogni collocazione `FastRank::rank`, la formula di `rank_masks` con i multinomiali in una tabella costruita per somme (M(c) = Σ M(c − e_i)) invece che con le divisioni, e in più chiede `Placement::rank_masks` stesso una collocazione ogni 64; ogni differenza conta come nel riferimento (due per posizione per `FastRank`, una per `rank_masks`). Con il contatore che percorre 0..collocazioni−1 e l'indice calcolato uguale al contatore, le collocazioni enumerate sono tutte distinte, quindi sono tutte (specifica 4.2). **Prova**: `FastRank == Placement::rank_masks ==` contatore su tutte le collocazioni delle fette da 2–4 pezzi, e `FastRank == rank_masks` su 300 000 posizioni casuali di qualsiasi materiale fino a 12 pezzi.

Il conteggio delle posizioni valide si confronta con `slice_size` come nel riferimento (specifica 4.3).

### 3.10 Diagnostico R4 alternativa

R4 è chiusa (perft di Gilbert: Kingsrow usa la lettura normativa). Il diagnostico resta disponibile con `--r4-alternativa` per entrambi i motori ed è **spento** se non richiesto; `--senza-r4` resta accettata (non fa più nulla). Quando è spento i campi `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4`, `espansioni_alternativa` valgono 0, come succedeva già con `--senza-r4` (chiarimento aggiunto alla specifica 5.1, sezione 9). Quando è acceso, il motore veloce usa per le posizioni con presa `successors_alt_r4` di `scan_r4alt.cpp` (non fidato, invariato) con un secondo `Solver` e una seconda tabella; `mosse_diverse_r4` confronta i due insiemi di successori come insiemi di codici esatti (il riferimento confronta le liste ordinate di chiavi: è lo stesso).

---

## 4. Che cosa entra nella base fidata

Righe contate con `wc -l`, commenti compresi (circa un terzo).

| file | righe | che cosa |
|---|---|---|
| `verify/src/scan_fast.cpp` | 908 | maschere e conversioni (~80), presa e mosse semplici (~100), copre/valore (~100), `classify` (~30), grafo per `Solver` (~30), memorie dei nodi risolti e delle classificazioni (~150), `FastRank` (~100), passata sulla fetta e rapporto (~290) |
| `verify/include/dama_verify/scan_fast.hpp` | 210 | interfaccia del motore veloce |
| `verify/include/dama_verify/scan_solver.hpp` | 388 | `Solver<G>` = `Expander::solve` + `check_leaf` (≈ 280 righe di `scan_core.cpp`, riscritte), tabella `CodeIndex` |
| `egdb_raw/src/database.cpp` (in fondo) | +329 | `FastReader`: punti di controllo, `locate`, `lookup`, tabelle piatte |
| `egdb_raw/src/index.cpp` (in fondo) | +60 | `rev32_fast`, `slice_index_fast` |
| `egdb_raw/include/egdb_raw/fast.hpp`, `format.hpp`, `egdb_raw.hpp` | 86 + 6 + 3 | interfaccia di `FastReader`; dichiarazioni |
| `verify/src/scan_cli.cpp`, `scan.hpp`, `scan_dama.cpp` | +72 | opzioni `--motore`, `--memoria-piatta`, `--r4-alternativa`; costruzione del lettore veloce; scelta del motore |
| `verify/include/dama_verify/rules.hpp`, `src/board.cpp` | ≈ 50 spostate | sei funzioni di una riga, la tabella dei vicini e `neighbour()` spostate da `board.cpp` a `rules.hpp` (in linea), identiche |

Totale ≈ 2 060 righe nuove, di cui ≈ 390 sono una seconda scrittura di codice già fidato (`Solver<G>`). Se il coordinatore accetta il motore veloce, il riferimento potrebbe usare `Solver<InstanceGraph>` al posto di `Expander`/`check_leaf` (le prove astratte girano già su entrambi) e la base fidata tornerebbe ad avere una sola copia dell'algoritmo; non è stato fatto perché il riferimento deve restare quello che ha prodotto i rapporti.

Fuori dalla base fidata: `verify/tests/scan_bench.cpp` (misure), le prove.

---

## 5. Memoria: 8, 9 e 10 pezzi

### 5.1 Che cosa sta in memoria

| | riferimento | veloce |
|---|---|---|
| per collocazione della fetta | 6 byte (4 con `--senza-r4`): classificazione e nodi risolti, per tratto | entro il bilancio, 2 bit per tratto di nodi risolti (`SliceSolved`, 0,5 byte) e 4 bit per tratto di classificazioni (`SliceClassified`, 1 byte): 1,5 byte; altrimenti **niente** |
| tabelle piatte | — | 2 bit per posizione delle fette normalizzate scelte (3.5), entro il bilancio |
| punti di controllo | — | 60 byte per blocco da 4096 byte dei file fino a N pezzi (1,5 % dei dati compressi) |
| nodi esclusi risolti | tabella hash per thread (500 000 voci) | una tabella condivisa da `--memo` × thread voci da 8 byte (predefinito 500 000 × T: 112 MB con 28 thread) |
| indice del database | ~6 byte per blocco (`egdb_raw`) | lo stesso |
| per thread | buffer dei grafi | buffer dei grafi (riusati) |

I file `.cpr1` sono mappati in sola lettura e condivisi da tutti i processi (page cache), come prima.

### 5.2 Le fette più grandi

Collocazioni per tratto C(32, n) · n!/(wm! wk! bm! bk!); "tabelle piatte" = byte delle fette normalizzate che il motore veloce vorrebbe tenere piatte per la fetta più esigente (la fetta stessa, poi promozioni e fette con un pezzo in meno). Calcolato con `slice_size` di `egdb_raw`.

| pezzi | fette | collocazioni per tratto (totale) | fetta più grande | riferimento: 6 byte per collocazione | veloce: fetta stessa piatta | veloce: nodi risolti della fetta (0,5 byte per collocazione) | veloce: classificazioni della fetta (1 byte per collocazione) | veloce: tutte le piatte desiderate |
|---|---|---|---|---|---|---|---|---|
| 6 | 70 | 3,6·10^9 | 1122: 1,6·10^8 | 1,0 GB | 0,05 GB | 0,08 GB | 0,16 GB | 0,14 GB |
| 7 | 76 | 4,8·10^10 | 2122: 2,1·10^9 | 12,7 GB | 0,71 GB | 1,06 GB | 2,1 GB | 1,95 GB |
| 8 | 73 | 4,9·10^11 | 2222: 2,7·10^10 | 159 GB | 5,9 GB | 13,3 GB | 26,5 GB | 16,3 GB |
| 9 | 60 | 3,6·10^12 | 2232: 2,1·10^11 | 1 272 GB | 62 GB | 106 GB | 212 GB | 174 GB |
| 10 | 36 | 1,7·10^13 | 3232: 1,6·10^12 | 9 754 GB | 411 GB | 813 GB | 1 626 GB | 1 075 GB |

(Le colonne "fetta stessa" e "tutte le piatte" sono il massimo sulle fette di quel numero di pezzi, non necessariamente della stessa fetta.) Le tabelle piatte sono più piccole delle tabelle del riferimento per tre ragioni: 2 bit invece di 8 per byte, una sola tabella per (fetta normalizzata, colore) invece di sei per collocazione, e le fette simmetriche (per esempio 2222) hanno entrambi i tratti nella stessa fetta normalizzata.

Ordine in cui il bilancio (`--memoria-piatta`, predefinito un quarto della memoria fisica) si riempie: valori della fetta stessa, nodi risolti della fetta, classificazioni della fetta, fette di promozione, fette con un pezzo in meno; ciò che non entra si salta (non è un errore: la fetta si legge con i punti di controllo, i nodi vanno nella tabella condivisa, le classificazioni si ricalcolano).

### 5.3 Il modello per 8, 9, 10 pezzi

- **8 pezzi**: la fetta più esigente vuole al più 5,9 GB (valori della fetta) + 13,3 GB (nodi risolti) + 26,5 GB (classificazioni) + 10 GB (promozioni, un pezzo in meno): circa 56 GB, cioè `--memoria-piatta 57344`; con il bilancio predefinito un nodo da 256 GB le tiene tutte, uno da 128 GB tutte tranne le classificazioni delle fette più grandi. Con meno memoria quello che non entra si legge con i punti di controllo o va nella tabella condivisa: il risultato non cambia, cambia la velocità (6.1). Punti di controllo dei file 2–8: 4,96 GB di dati → circa 73 MB. Nessuna divisione della fetta.
- **9 pezzi**: valori della fetta fino a 62 GB, nodi risolti fino a 106 GB: su un nodo grande (≥ 256 GB, `--memoria-piatta` adeguata) almeno i valori della fetta stanno piatti; altrimenti tutto con i punti di controllo e la tabella condivisa. Punti di controllo: circa 28,7 milioni di blocchi per 2–10 pezzi, quindi al più 1,7 GB.
- **10 pezzi**: niente tabelle per collocazione (411 GB di valori, 813 GB di nodi risolti per la fetta più grande); **0 bit per posizione**: ogni valore si legge con i punti di controllo, i nodi risolti vanno nella tabella condivisa; memoria del processo = punti di controllo (≤ 1,7 GB) + indice del database (~170 MB) + tabella condivisa (`--memo` × thread × 8 byte; per esempio `--memo 20000000` con 28 thread = 4,5 GB) + buffer per thread. Non serve dividere la fetta: nessuna struttura cresce con la fetta. I file `.cpr1` (≈ 117 GB) conviene che stiano nella page cache.

Come si leggono i successori che cadono in altre fette: sempre con `FastReader::lookup`, che usa la tabella piatta se la (fetta, colore) è stata tenuta piatta, altrimenti i punti di controllo. Le fette che una foglia di M può raggiungere con una mossa sono M stessa (altro tratto) e le due fette di promozione; nei grafi di espansione si arriva anche a fette con meno pezzi (prese). Il lemma 1 della specifica garantisce che non si legge mai una fetta con più pezzi: per questo i punti di controllo si costruiscono solo per i file fino al numero di pezzi della fetta più grande richiesta.

### 5.4 Che cosa servirebbe per avere la velocità delle tabelle piatte anche a 10 pezzi

Una divisione in **finestre per configurazione delle pedine** (sezione 8): l'indice del database è "pedine prima, dame dopo" (FORMATO 4.3), quindi tutte le posizioni con le stesse pedine sono contigue nel database; le mosse di dama non cambiano le pedine, una mossa di pedina le cambia di un passo. Processando la fetta per configurazione delle pedine, i valori necessari sono pochi pezzi contigui del database, decodificabili in sequenza in memoria piccola. Non è implementato: richiede un'enumerazione diversa da quella della specifica 4.2 (vedi 8).

---

## 6. Velocità

**Avvertenza.** Il portatile (i5-8350U, 4 core / 8 thread, 7 GB a WSL) era condiviso per tutta la giornata con altre sessioni di lavoro (compilazioni, risolutore): carico medio 4–7 su 8 CPU logiche. I tempi assoluti oscillano del ±30 % tra due ripetizioni; contano le mediane e i rapporti tra misure fatte a turni alternati. `verify_scan_bench` riporta anche il tempo CPU del processo (`cpu_s`), che esclude le attese di una CPU libera. Le misure vere sono quelle del cluster (6.5).

### 6.1 Risultato

**Un thread, stesso turno, carico basso** (`verify_scan_bench`, build `x86-64-v2`, fetta 1112, 5 pezzi, 18 513 600 posizioni):

| motore | secondi | pos/s/thread | µs per posizione | tempo CPU | rapporto |
|---|---|---|---|---|---|
| riferimento **come ha girato finora** (diagnostico R4 acceso) | 339,2 | 54 574 | 18,3 | 339,9 s | 1 |
| riferimento senza R4 (misura di un'ora prima, carico simile) | 256,3 | 72 234 | 13,8 | 257,2 s | 1,3 |
| **veloce** (predefinito: R4 spento, bilancio 1 GiB) | **28,6** | **646 826** | **1,55** | 29,6 s | **×11,9** (×9,0 rispetto al riferimento senza R4) |
| veloce, build `x86-64` (senza POPCNT) | 34,6 | 534 327 | 1,87 | 35,6 s | ×9,8 |
| veloce, build `native` | 30,4 | 608 825 | 1,64 | 31,3 s | ×11,2 |

Il riferimento sul portatile, con R4, fa 18,3 µs per posizione: lo stesso ordine dei 16 µs misurati sul cluster.

**Tre thread** (build `x86-64-v2`):

| fetta | pezzi | posizioni | veloce, pos/s/thread | veloce senza tabelle (`--memoria-piatta 0`) | memoria (picco del processo) |
|---|---|---|---|---|---|
| 1112 | 5 | 18,5 M | 477 384 | 172 546 (×2,8 più lento) | 66 MB |
| 0105 | 6 | 10,9 M | 512 631 | 334 221 (×1,5) | 89 MB |
| 1113 | 6 | 166,6 M | 386 464 | — | 316 MB |
| 0205 | 7 | 141,4 M | 360 933 | 161 452 (×2,2) | 683 MB (542 MB senza tabelle) |

(Il picco di memoria comprende le pagine dei file del database lette attraverso la mappatura: per 0205 i 475 MB di `db7.cpr1`.)

Riferimento a tre thread, nello stesso pomeriggio ma in un turno precedente (con carico più alto): 1112 41 947 pos/s/thread senza R4 e 36 552 con R4; 0105 66 725 senza R4. Rapporti indicativi a tre thread: 1112 ×13 contro il riferimento con R4, ×11 senza; 0105 ×7,7 senza R4 (fetta di sole dame: molti successori per foglia, ognuno da classificare). Il tempo CPU del veloce sale del 34 % da 1 a 3 thread sulla 1112 (29,6 → 39,6 s): i thread condividono 6 MB di cache e, con gli altri lavori del portatile, i core. La scalabilità vera si misura sul cluster (`b_thread.tsv` in 6.5).

Senza tabelle (il modello di memoria dei 10 pezzi, 5.3) il motore veloce è 1,5–2,8 volte più lento che con le tabelle (2,2 sulla fetta da 7 pezzi): legge ogni valore con i punti di controllo, ricalcola le classificazioni, e la tabella condivisa dimentica nodi risolti che la memoria della fetta conserverebbe. Resta 3–5 volte più veloce del riferimento (che a 10 pezzi non può girare: 9,8 TB di tabelle per la fetta più grande).

**Lettura per il cluster.** Il costo del veloce è quasi tutto calcolo e accessi alle tabelle della fetta; quello del riferimento in gran parte letture del database (≈ 5 µs l'una sul portatile, 1,2 µs sul cluster) e calcolo. Sul cluster ci si aspetta quindi un rapporto un po' più basso di quello del portatile per le fette da 5–6 pezzi (il riferimento guadagna di più dalle letture veloci), e incerto per le fette da 7–8 pezzi, dove le tabelle della fetta (GB) non stanno in cache per nessuno dei due: la stima ragionevole è ×8–12 rispetto al riferimento come ha girato (con R4), da verificare con i comandi di 6.5.

### 6.2 Come ci si è arrivati (fetta 1112, 5 pezzi, 1 thread, posizioni/s)

Righe misurate in momenti diversi della giornata, con carichi diversi: ogni riga va confrontata con la precedente (misurate a turni alternati), non con il riferimento in testa. Il confronto alla pari è in 6.1.

| passo | pos/s/thread | grafi di espansione | nota |
|---|---|---|---|
| riferimento senza R4 | 34 000 (carico alto) – 72 000 (carico basso) | 4 374 220 (8 thread) | |
| primo motore veloce: `scan_core` riusato tale e quale, con un `Instance` e un `Classifier` sulle maschere (chiavi ancora stringhe, `Expander` che alloca a ogni grafo) | ≈ 120 000 (fetta 1111) | | scartato: ×2,6 più lento del passo seguente |
| `Solver<G>` su maschere, tabella condivisa da 512 K voci, build `x86-64` | 168 000–200 000 | 6 700 480 | |
| stessa, build `x86-64-v2` (POPCNT) | 197 000–268 000 | | `std::popcount` senza POPCNT è una chiamata di libreria (14 % dei campioni) |
| tabella condivisa da 4 M voci | 207 000 | 5 070 309 | la memoria dimentica: più grafi ricalcolati |
| + memoria della fetta (2 bit per collocazione e tratto, 3.7) | 272 000 | 4 356 634 | come il riferimento (memoria che non dimentica) |
| + `has_capture` e mosse semplici con maschere precalcolate per casella e direzione (invece di indici e salti) | 384 000–409 000 | | |
| + `neighbour()` in linea nel generatore; LTO provata e scartata (408 000 contro 400 000–451 000: nel rumore) | 408 000 | | |
| + memoria delle classificazioni della fetta (3.8) | 460 000–470 000 (0105: 450 000–460 000 → 550 000, +20 %) | | |
| + `FastRank` con le somme interne in tabella (una lettura per pezzo invece di fino a tre multinomiali) | **615 000** (0105: **680 000**) | | +26 %: dopo la memoria delle classificazioni l'indice proprio era la prima voce del profilo (38 %) |
| *alternativa "solo `movegen.cpp`"*: mosse semplici e "senza mosse" dal generatore su `Position` | 88 000 (contro 272 000 nello stesso turno) | | ×3,1 più lento: vedi 3.3 e 9 |

### 6.3 Compilazione

`x86-64` (predefinito del compilatore, come gli eseguibili che hanno fatto i rapporti finora), `x86-64-v2` (+ POPCNT, SSE4.2: ogni CPU x86 dal 2009) e `native` (AVX2 sul portatile, AVX-512 sul cluster), stesso sorgente, fetta 1112, 1 thread. Versione finale, stesso turno: `x86-64` 534 000, `x86-64-v2` 647 000, `native` 609 000 pos/s (versione intermedia, due turni: 168 000 / 200 000, 268 000 / 197 000, 237 000 / 158 000). `native` non guadagna rispetto a `v2` (non c'è codice vettoriale) e lega l'eseguibile alla macchina; LTO (`-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON`) è nel rumore. **Consiglio per il risultato fidato: `-DDAMA_ARCH=x86-64-v2`**: il codice C++ è lo stesso, il compilatore usa un'istruzione `popcnt` invece di una funzione di libreria; l'eseguibile gira su ogni nodo del cluster. Il riferimento era compilato senza `-march`: anche lui può essere ricompilato con `v2` (i rapporti devono restare uguali: lo verificano le prove).

### 6.4 Dove va il tempo adesso

Profilo a campionamento (`perf` non c'è in WSL: gdb che si attacca al processo e legge le pile, `-O3 -g`), fetta 1113 da 6 pezzi, 1 thread. Primo profilo (85 campioni, prima della memoria della fetta): `check_leaf` 88 %, di cui espansioni (`solve`) 69 %; classificazione 39 % (letture del database 19 %, `has_capture` 16 %); successori 28 % (generatore fidato sulle posizioni con presa 12 %); tabella condivisa 11 %. Secondo profilo (43 campioni, con la memoria della fetta): espansioni 58 %, `has_capture` 21 %, generatore 16 %, `FastRank` 12 % (indice della memoria della fetta), letture 12 %; da qui la riscrittura di `has_capture` con maschere precalcolate (+40 %) e lo spostamento in linea di `neighbour()` nel generatore. Terzo profilo (fetta 0105, 55 campioni, con la memoria delle classificazioni): `FastRank` 38 % → somme interne in tabella (+26 %). Ultimo profilo (fetta 1113, 70 campioni, versione finale): grafi di espansione (`solve`) 67 %, di cui punti fissi e vettori di lavoro ≈ 17 %, generatore fidato sulle prese 13 %; classificazione 43 %, di cui la memoria delle classificazioni 27 % (soprattutto fallimenti di cache: la tabella della 1113 è di 108 MB), `has_capture` 11 %, letture del database 9 %. Quello che resta è il numero di grafi di espansione (≈ 0,25 per posizione, come nel riferimento, quasi tutti piccoli: 1,7 nodi esclusi in media) per il loro costo fisso, e gli accessi casuali alle tabelle della fetta.

Senza tabelle piatte né memoria della fetta (`--memoria-piatta 0`, il modello di memoria dei 10 pezzi): vedi 6.1.

### 6.5 Comandi per il cluster

Compilazione (C++20, nessuna dipendenza esterna). Sul portatile: g++ 15.2 senza avvisi con `-Wall -Wextra -Wpedantic`; clang 21 come controllo in più (un avviso, campo inutilizzato in `FastReader`, corretto). g++ 13.3 non c'è sul portatile: la prima compilazione sul cluster dice se ci sono avvisi. Tre varianti: quella consigliata per il risultato fidato è **`x86-64-v2`** (vedi 6.3):

```sh
SRC=<cartella del repository>          # contiene verify/, egdb_raw/, docs/
DB=<...>/kingsrow_italian/db_2_8/dati/app
REP=<...>/kingsrow_italian/scansione
for v in v2:x86-64-v2 native:native plain:; do
  name=${v%%:*}; arch=${v#*:}
  cmake -S "$SRC/verify" -B ~/dama-build/verify-fast-$name -G Ninja -DCMAKE_BUILD_TYPE=Release ${arch:+-DDAMA_ARCH=$arch}
  cmake --build ~/dama-build/verify-fast-$name -j 28
done
```

Prove (tutte; quelle col database richiedono le variabili, altrimenti risultano *Skipped*):

```sh
cd ~/dama-build/verify-fast-v2
DAMA_EGDB_DIR=$DB DAMA_SCAN_REPORTS=$REP DAMA_SCAN_TEST_THREADS=28 ctest --output-on-failure
# rapporti del cluster da 6, 7, 8 pezzi appena arrivati (stesso database), solo quelli elencati:
DAMA_EGDB_DIR=$DB DAMA_SCAN_REPORTS=$REP DAMA_SCAN_TEST_THREADS=28 DAMA_SCAN_REPORTS_ONLY=1 \
  DAMA_SCAN_REPORTS_EXTRA="2211 1320 0420 4110 2122 1222" DAMA_SCAN_FLAT_MIB=65536 \
  ./verify_scan_tests rapporti
```

Misure (TSV su stdout: `motore fetta pezzi thread rip posizioni prep_s scan_s pos_s_thread cpu_s rss_max_mib esito`; ogni esecuzione in un processo figlio, `rss_max_mib` è il suo picco di memoria). Prima, i file nella page cache: `cat $DB/*.cpr1 > /dev/null`.

```sh
B=~/dama-build/verify-fast-v2/verify_scan_bench
# 6 pezzi: i due motori (il riferimento come ha girato finora, con R4, e senza)
$B --db $DB --fette 1122,2211,0330 --motori veloce,riferimento --thread 28 --memoria-piatta 65536 --ripetizioni 2 > b6.tsv
$B --db $DB --fette 1122 --motori riferimento --thread 28 --r4-alternativa > b6_r4.tsv
# 7 pezzi: veloce sulle più grandi, riferimento su una (≈ 12,7 GB di tabelle)
$B --db $DB --fette 2122,1222,0205 --motori veloce --thread 28 --memoria-piatta 65536 > b7.tsv
$B --db $DB --fette 0205 --motori riferimento --thread 28 > b7_ref.tsv
# 8 pezzi: veloce (2222: 16 GB di tabelle piatte), e senza tabelle (modello dei 10 pezzi)
$B --db $DB --fette 2222,1313,0404 --motori veloce --thread 28 --memoria-piatta 65536 > b8.tsv
$B --db $DB --fette 2222,0404 --motori veloce --thread 28 --memoria-piatta 0 > b8_senza_piatte.tsv
$B --db $DB --fette 0404 --motori riferimento --thread 28 > b8_ref.tsv          # 0404: 4,4 GB di tabelle
# variante di compilazione e scalabilità
for b in v2 native plain; do ~/dama-build/verify-fast-$b/verify_scan_bench --db $DB --fette 1122 --motori veloce --thread 28 --memoria-piatta 65536; done > b_build.tsv
for t in 1 4 14 28; do $B --db $DB --fette 1122 --motori veloce --thread $t --memoria-piatta 65536; done > b_thread.tsv
# NUMA
numactl --interleave=all $B --db $DB --fette 2222 --motori veloce --thread 28 --memoria-piatta 65536 > b8_numa.tsv
```

`prep_s` è la costruzione dei punti di controllo (una volta per processo; per i file fino a 8 pezzi una passata su 4,96 GB). In una scansione vera (`dama_verify scansione esegui --pezzi 6-8 ...`) si fa una volta sola.

---

## 7. Prove

Tutte in `ctest` (cartella di build di `verify/`; quelle di `egdb_raw` anche nella sua build autonoma). Quelle che richiedono il database o i rapporti terminano con 77 e CTest le riporta *Skipped*, mai come passate.

| richiesta | prova | dove |
|---|---|---|
| (a) motore veloce = riferimento, rapporto per rapporto, tutte le fette da 2–4 pezzi e alcune da 5, con 1 e più thread | `scan_engines_database`: le 41 fette da 2–4 pezzi e 5 da 5 pezzi (0104, 4001, 1013, 0113, 2102); il riferimento con 1 thread (2–3 pezzi) o T; il veloce con 1, 2, T thread, con e senza tabelle piatte e memoria della fetta: 6 rapporti per fetta, tutti uguali al riferimento tranne i campi statistici | `verify_scan_tests motori` |
| (b) uguaglianza con i rapporti memorizzati | `scan_stored_reports`: tutte le 85 fette da 2–5 pezzi e 0105, 1005, 0150, 0114 (quest'ultima con il diagnostico R4 acceso, perché il rapporto memorizzato ha `mosse_diverse_r4 64`); variabili per aggiungere le fette che arrivano dal cluster | `verify_scan_tests rapporti` |
| (c) iniezione di guasti | `scan_tests`: la tabella finta con una sconfitta etichettata patta → violazione trovata, **stesse righe di esempio** nei due motori (e nel veloce con e senza memoria della fetta); i grafi astratti G10, cicli con uscita perdente, bugia alla frontiera → violazioni, su `scan_core` e su `Solver<G>` | `verify_scan_tests` |
| (d) ogni nuova funzione di `egdb_raw` contro `lookup` | `egdb_fast_paths_database`: esaustiva fino a 4 pezzi (12 817 672 posizioni; ogni indice di ogni fetta piatta raggiunto), 5 000 000 posizioni casuali fino al massimo livello caricato, posizioni non valide, 8 thread; `unit` (build di `egdb_raw`): `rev32_fast`, `slice_index_fast`, `FastReader` sul database sintetico (sconosciuti, righe `.`, colore non memorizzato), byte corrotto rifiutato | `egdb_raw/tests/fast_tests.cpp`, `unit_tests.cpp` |
| (e) determinismo rispetto ai thread | in (a): 1, 2, T thread, rapporti identici; e nelle tabelle finte con 1 e 2 thread | |
| funzioni sulle maschere | `scan_tests`: `has_capture` (entrambi i lati), successori, `has_quiet`, `classify`, conversioni, `code57` iniettivo, `FastRank` = `rank_masks` = contatore, su ogni posizione da 2–4 pezzi e 300 000 casuali da 2 a 12 pezzi; le due memorie dei nodi risolti (`SharedSolved`, `SliceSolved`, che rifiuta un risultato contro la dualità) e la memoria delle classificazioni (`SliceClassified`) | `verify_scan_tests` |
| generatore (funzioni ausiliarie spostate in linea) | `selftest`, `perft_table` (CTest), `scripts/confronta.py` (tre generatori) | |

Nessuna prova esistente è stata indebolita: quelle che prima giravano con il diagnostico R4 acceso per difetto ora lo accendono esplicitamente (`opt.alt_r4 = true`), e controllano in più l'uguaglianza dei rapporti tra i motori.

### Risultati sul portatile (2026-11-13)

Build `~/dama-build/verify-fast` (g++ 15.2, Release, senza `-march`), `DAMA_EGDB_DIR` = i file 2–8 su `/mnt/c`, `DAMA_SCAN_REPORTS` = `third_party/kingsrow_italian/scansione`, `DAMA_SCAN_TEST_THREADS=3`, `DAMA_EGDB_FAST_MAXP=7`:

- `ctest`: **24 su 24 passate**, nessuna saltata (due esecuzioni complete: dopo le modifiche al generatore e dopo le ultime modifiche al motore veloce). Tra queste: `selftest`; `perft_table` (stessi conteggi; `verify_perft_check` 3,5 s con il generatore di prima, 2,4 s con le funzioni in linea); `cert_corpus`; `scan_tests` (funzioni sulle maschere: 13 117 672 posizioni, 0 differenze; indice proprio: 8 597 088 collocazioni, 0 differenze; grafi astratti: 0 disaccordi tra `scan_core` e `Solver<G>`; memorie dei nodi risolti: 45 600 nodi, 0 errori; memoria delle classificazioni: ogni posizione da 2–3 pezzi letta tre volte, 0 differenze); `scan_engines_database` (541 s: 46 fette, 6 esecuzioni veloci per fetta, **0 rapporti diversi** da quello del riferimento); `scan_stored_reports` (328 s: **89 rapporti memorizzati confrontati, 0 diversi, 0 mancanti**, compreso 0114 con il diagnostico R4 e `mosse_diverse_r4 64`); `egdb_fast_paths_database` (fino a 7 pezzi: 12 817 672 posizioni esaustive, 5 000 000 casuali su 120 fette, 5 000 non valide rifiutate, 8 thread: 0 differenze).
- `egdb_raw` da sola: `unit` passata (`rev32_fast`, `slice_index_fast`, `FastReader` sul database sintetico).
- `scripts/confronta.py` con il `dama_verify` nuovo: tre generatori (core, verify, ref) su 8 000 posizioni e tabella di conformità dell'input, **nessun disaccordo**; core contro verify su 80 000 posizioni, **nessun disaccordo**. `scripts/confronta_cert.py` (controllori dei certificati verify contro ref): **nessun problema**.

Da fare sul cluster (comandi in 6.5): `egdb_fast_paths_database` fino a 8 pezzi (le posizioni casuali da 8 pezzi su `/mnt/c` richiederebbero di portare 4,2 GB nella page cache del portatile), e il confronto con i rapporti da 6–8 pezzi appena arrivano.

---

## 8. Prossimi passi possibili (non implementati)

*Revisione 2:* il punto 1 è in parte fatto (sezione 10: enumerazione per configurazione delle pedine e finestre con le tabelle dei nodi risolti e delle classificazioni); resta la parte "valori decodificati in sequenza per la finestra" (10.6).

1. **Finestre per configurazione delle pedine** (per 9–10 pezzi alla velocità delle tabelle piatte). L'indice del database mette le pedine prima delle dame (FORMATO 4.3): tutte le posizioni con le stesse pedine (in una fetta normalizzata, per un colore) sono un intervallo contiguo, lungo C(32 − pedine, dame nere) · C(32 − pedine − dame nere, dame bianche) (di solito 10^4–10^6 posizioni; al più 1,6·10^10 per 0505). Una mossa di dama resta nella stessa configurazione; una mossa di pedina passa a una configurazione con una pedina avanzata di un passo; una promozione passa a un'altra fetta. Processando la fetta per configurazione delle pedine, i valori di cui ha bisogno una configurazione (la sua, quelle con una pedina avanzata, quelle di promozione, per entrambi i tratti) sono qualche intervallo contiguo, da decodificare in sequenza (pochi ns per posizione) in pochi MB per thread. Costo per la semantica: l'enumerazione non sarebbe più quella della specifica 4.2 (prima le pedine, poi le dame). Si può conservare (H3) con una passata di conteggio nell'ordine della specifica (contatore = indice proprio, posizioni valide = `slice_size`) e, nella passata per configurazioni, un indice ricalcolato per ogni posizione e controllato contro un secondo contatore (iniettività); le righe d'esempio si scelgono per indice proprio. È una modifica di 4.2 da decidere.
2. **Prefetch dei successori**: calcolare gli indici di tutti i successori di una foglia, chiedere le righe di cache, poi classificare. Sul portatile le tabelle delle fette fino a 6 pezzi stanno quasi in cache e il guadagno non si misura; a 8 pezzi (tabelle da 6 GB) ogni lettura è un fallimento di cache: da misurare sul cluster prima di aggiungerlo.
3. **NUMA**: le tabelle piatte e quella dei nodi risolti sono scritte da più thread (decodifica parallela) e quindi distribuite tra i nodi; da provare `numactl --interleave=all` (comandi in 6.5).
4. **Generatore**: nei grafi di espansione le posizioni con presa passano dal generatore fidato su `Position`, ed è ora la voce più grande. Con le funzioni ausiliarie e `neighbour()` in linea il suo costo è sceso di circa un terzo (`verify_perft_check PERFT.txt 4000000`: 3,5 s → 2,4 s, stessi conteggi); restano le conversioni maschere ↔ `Position`, la doppia `validate` e la copia delle sequenze. Ogni ulteriore accelerazione va fatta dentro `movegen.cpp` e ricontrollata con `scripts/confronta.py` e i perft.

---

## 9. Osservazioni sulla specifica

Modifiche fatte a `docs/SCANSIONE.md` (solo chiarimenti, marcate "Chiarimento (2026-11-13)"):

1. 4.4: il paragrafo sulla memoria descrive il motore di riferimento; rimando a questo documento per il veloce.
2. 5.1: (a) i contatori `espansioni_*` dipendono anche dal motore; (b) con il diagnostico R4 spento i suoi campi valgono 0 e non dicono niente (era già così con `--senza-r4`); (c) in un rapporto `FALLITA` è significativa solo `stato`, e con errori d'indice o conteggio diverso i campi del controllo per foglia sono 0 in entrambi i motori.
3. 6: R4 chiusa dal coordinatore (perft di Gilbert); il diagnostico è spento se non richiesto (`--r4-alternativa`).
4. 7: i nuovi file e prove; le funzioni ausiliarie dei pezzi, la tabella dei vicini e `neighbour()` spostate in `rules.hpp`.

*Revisione 2:* i punti 1.1 e 4.2 qui sotto sono stati decisi e la specifica è stata modificata di conseguenza (SCANSIONE.md 1.1, 4.2, modifiche del 2026-11-13); RISULTATI_SCANSIONE.md è aggiornato (R4 chiusa).

Punti segnalati e **non** modificati (richiedono una decisione):

- **1.1 "Nessun'altra fonte di mosse entra nel percorso fidato".** Il motore veloce calcola sulle maschere le mosse senza presa e l'esistenza di una presa (3.2, 3.3). Sono uguali a quelle del generatore (argomento e prova esaustiva fino a 4 pezzi, 300 000 posizioni casuali fino a 12 pezzi), ma sono una seconda scrittura nella base fidata. Alternative: (a) accettarla e aggiornare la frase (e l'ipotesi H1: "il generatore di `verify/` e le funzioni sulle maschere di `scan_fast.cpp`"); (b) spostare queste funzioni in `movegen.cpp` e includerle in `scripts/confronta.py` tramite un comando della CLI; (c) usare il generatore anche per le mosse semplici e per "senza mosse", al costo misurato in 6.2 (×3,1 più lento).
- **4.2 "Per ogni posizione enumerata si controlla che … `Placement::rank` e `rank_masks` coincidano con il contatore".** Il motore veloce controlla `FastRank` (le stesse formule di `rank_masks`) a ogni collocazione e `rank_masks` stessa ogni 64 collocazioni; `Placement::rank` (dalla `Position`) non è chiamata. La garanzia (biiezione tra contatore e collocazioni) è la stessa; la frase descrive il riferimento.
- **5.2 ripresa.** Un rapporto fatto con l'eseguibile vecchio non viene saltato dal nuovo senza `--accetta-eseguibili-diversi` (l'impronta dell'eseguibile cambia). I rapporti dei due motori dello stesso eseguibile sono intercambiabili: il motore non è scritto nel rapporto (il formato non lo prevede). Se il coordinatore vuole saperlo dal rapporto, serve una nuova riga (cambio di formato).
- **2.2, 2.4** descrivono le tabelle del riferimento come parte della spiegazione ("si conservano in una tabella"); sono vere per il riferimento e non toccano il teorema.
- **RISULTATI_SCANSIONE.md** riporta ancora la conclusione provvisoria su R4 ("non si può dire quale lettura"): da aggiornare con il perft di Gilbert (non toccato: fuori dai file permessi).

---

## 10. Revisione 2 (2026-11-13): struttura

### 10.1 Una sola fonte di mosse (A)

`has_capture`, le mosse senza presa (`quiet_moves`, `has_quiet_move`), le conversioni `Position` ↔ maschere e T (`mirror`) sono ora nel modulo del generatore, `verify/src/movegen.cpp` (sezione "positions as masks", interfaccia in `rules.hpp`, tipo `dv::Masks`), accanto a `Generator`, con in testa l'argomento per cui ognuna risponde come il codice letterale (le stesse condizioni di `can_jump` e di `append_quiet_moves`, la stessa tabella dei vicini). Il motore veloce non ha più una propria scrittura delle regole: `scan_fast.cpp` le chiama. Controlli:

- `verify_movegen_tests` (CTest `movegen_masks_symmetry`): ogni posizione con 1–4 pezzi di ogni materiale (anche con un solo colore), entrambi i tratti (14 722 180 posizioni valide), e 2 000 000 posizioni casuali da 2 a 24 pezzi con quote varie di dame: `has_capture` per entrambi i lati contro `complete_capture_sequences`; senza presa, `quiet_moves` = `Generator::successors` come insiemi e senza ripetizioni, `has_quiet_move` ⇔ successori non vuoti; conversioni. Con l'argomento `cinque` anche ogni posizione con 5 pezzi (cluster, 11).
- `dama_verify maschere <fen>` (riga di comando e `batch`) stampa `presa_al_tratto`, `presa_avversaria`, `mosse_semplici <k>` e le k posizioni; `scripts/confronta.py` (predefinito quando `verify` è tra le implementazioni; `--no-masks` per toglierlo) lo confronta con gli insiemi di successori su cui `core`, `verify` e `ref` concordano: una presa è un successore con meno pezzi (lo script lo legge dall'uscita, senza conoscere le regole), la presa dell'altro lato si legge dai successori della posizione con l'altro tratto (anche questi confrontati tra le implementazioni), e senza presa le mosse semplici devono essere esattamente i successori.
- `dama_verify succ` non cambia: stampa `Generator::successors` come prima (`cli_succ_*`, `perft_table`, `selftest` passano invariati).

### 10.2 Unità e composizione (B)

Un'**unità** è un intervallo [lo, hi) dell'indice per pedine di una fetta (10.3). `scan_unit` la scansiona da sola (tutti i thread del processo sulle sue collocazioni) e restituisce un `UnitResult`: i contatori del rapporto di fetta sui suoi indici e, per ogni tipo di riga d'esempio, le prime `--esempi` con la loro chiave (indice proprio · 2 + tratto). `compose_units` (`scan_units.cpp`) accetta un insieme di unità solo se coprono esattamente [0, S) (nessun buco, nessuna sovrapposizione) con la stessa fetta, lo stesso modo e lo stesso numero di esempi; somma i contatori, tiene le prime righe d'esempio di tutte, poi fa i controlli di fine fetta (errori d'indice, conteggi) come una scansione monolitica. Una scansione senza `--unita` è proprio questo, in memoria (le finestre del bilancio una dopo l'altra): la composizione gira in ogni scansione e in ogni prova.

Con `--unita` le unità diventano file condivisi tra processi (specifica 5.2): un piano per fetta creato una volta con `link` (vince il primo), un rapporto d'unità per unità (file temporaneo rinominato), una prenotazione per unità in corso (`O_CREAT|O_EXCL`, data di modifica aggiornata ogni minuto da un thread; scaduta dopo `--scadenza-unita` minuti, presa da chi la rinomina per primo). Le prenotazioni non entrano nella correttezza: due processi che fanno la stessa unità scrivono lo stesso rapporto (salvo le statistiche). Il formato del rapporto d'unità (`SCANSIONE-UNITA 1`) è rigido: ogni campo una volta, in ordine, numeri senza zeri iniziali, righe d'esempio in ordine e al più `--esempi` per tipo, impronta finale; `parse_unit` rifiuta ogni altra cosa.

Rifiutati (prove in `scan_tests`, `scan_cli_units`): un'unità mancante, ripetuta, sovrapposta, un buco, un altro numero di esempi, un'altra fetta, un altro modo, nessuna unità; un rapporto d'unità con un byte cambiato o troncato; un rapporto d'unità con un numero fuori dal piano, di un altro piano o di un'altra identità (eseguibile compreso). Da dare: il rapporto monolitico, campo per campo — provato con confini casuali, ordini casuali di esecuzione e di composizione, thread e bilanci casuali per unità, passando per il testo dei rapporti d'unità, su tabelle finte con molte violazioni (righe d'esempio tagliate dal limite) e sul database reale (tutte le fette fino a 4 pezzi e cinque da 5, contro il motore di riferimento), e dalla riga di comando con due processi insieme, una prenotazione scaduta e una viva.

Righe d'esempio: la regola esatta è nella specifica 5.1 (e). La prima versione del motore veloce (e il riferimento con più thread) poteva, in un caso limite (più violazioni di `--esempi` e una posizione con violazioni per entrambi i giocatori proprio sul limite), tenere la riga di B invece di quella di W; la regola nuova è quella del riferimento con un thread ed è indipendente da thread, unità e ordine.

### 10.3 Enumerazione per pedine e finestre (C)

`MenKings` (specifica 4.2 modificata) ordina le collocazioni per configurazione delle pedine (insieme delle caselle delle pedine, poi i loro colori) e, dentro una configurazione, per disposizione delle dame tra le caselle libere. Un intervallo di questo indice è un insieme di configurazioni intere (salvo ai bordi): la finestra della sezione 8. Le finestre sono le unità di 10.2.

Per ogni finestra il motore tiene, se stanno nel bilancio `--memoria-tabelle` (sinonimo del vecchio `--memoria-piatta`):

1. `WindowSolved`: i nodi esclusi risolti delle posizioni della finestra, 2 bit per collocazione e tratto;
2. `WindowClassified`: le classificazioni delle posizioni della finestra, 4 bit per collocazione e tratto;
3. con quello che resta, le tabelle piatte del database come prima (la fetta stessa, le promozioni, le fette con un pezzo in meno), che un processo conserva da un'unità all'altra della stessa fetta.

Il numero di finestre (`units_for`) è il più piccolo per cui 1 + 2 (1,5 byte per collocazione) stanno nei tre quarti del bilancio e, con `--unita`, ogni unità ha al più `--collocazioni-per-unita` collocazioni (predefinito 2·10^10). Le posizioni fuori dalla finestra (successori che cambiano configurazione delle pedine, promozioni, prese) si classificano ogni volta e i loro nodi risolti vanno nella tabella condivisa: cambiano la velocità e le statistiche, non le risposte.

Dentro un'unità i thread prendono blocchi dell'indice; per ogni blocco la configurazione delle pedine si ricava una volta (`MenKings::men`), poi si avanza con "parola successiva" / "combinazione successiva", e così per le dame; una configurazione con una pedina sulla riga di promozione si conta tutta come non valida senza costruirne le posizioni. Per ogni collocazione valida `MenKings::index(p)` (dalle maschere) si confronta con il contatore (`errori_indice`): è il controllo di completezza (specifica 4.2) e durante lo sviluppo ha fermato una versione con un errore nella funzione inversa (fetta `FALLITA` con `errori_indice` > 0; l'errore è stato trovato anche dalla prova delle funzioni inverse su posizioni casuali).

### 10.4 Simmetria dei colori (D)

Il lemma, le ipotesi, l'argomento dal codice e che cosa è solo provato sono nella specifica 1.7. Nel codice:

- modo `meta` (fetta speculare a se stessa): `scan_unit` scansiona solo il tratto del Bianco; per ogni violazione o discordanza tiene la riga e quella di T(q) (Nero al tratto, chiave nell'ordine della fetta); `compose_units` copia i contatori della metà del Bianco su quella del Nero, somma etichette e violazioni dei due giocatori (lemma 3 (c)), raddoppia discordanze ed errori d'indice e scrive `origine derivata_meta B`;
- modo `coppia` (M ≠ M'): `scan_unit` scansiona M per intero e tiene anche le righe d'esempio di M' (T(q), chiave nell'ordine di M'); `compose_units` dà il rapporto di M e, con `mirror_result`, quello di M' (scambi della tabella di 1.7, `attese` ricalcolate e conteggio ricontrollato), che il chiamante marca `origine derivata <M> <impronta del rapporto di M>`;
- `esegui --simmetria` sceglie il modo per fetta (coppia sul membro di nome minore); il diagnostico R4 alternativo è rifiutato in questi modi;
- `riepilogo` accetta i rapporti ricavati solo con `--accetta-derivate` e li ricontrolla contro la sorgente campo per campo (`check_derived`).

Lavoro risparmiato: a 10 pezzi 3232 e 2323 (le più grandi) sono speculari a se stesse e si fanno a metà; le altre fette sono in coppie e se ne fa una per coppia: in tutto circa metà delle posizioni.

### 10.5 Che cosa entra nella base fidata

`git diff --numstat` rispetto a `b43d2f9` (righe con i commenti): `movegen.cpp` +175 (di cui ≈ 100 spostate da `scan_fast.cpp`, più l'argomento), `rules.hpp` +33, `scan_units.cpp` +494 (nuovo: composizione ≈ 190, rapporto speculare ≈ 40, testo e lettura rigida del rapporto d'unità ≈ 260), `scan_fast.cpp` +457 / −460 (via `FastRank` e le funzioni sulle maschere; dentro `MenKings`, tabelle di finestra, `scan_unit`), `scan_fast.hpp` +207 / −81, `scan_cli.cpp` +573 / −55 (piani, prenotazioni, `componi`, `--simmetria`, `check_derived`: le prenotazioni non entrano nella correttezza, la composizione sì), `main.cpp` +32 (`maschere`), `scan.hpp` +4, `scan_dama.cpp` +1. Totale ≈ 1 980 righe aggiunte e ≈ 600 tolte nella base fidata; nessuna in `egdb_raw/` (solo una prova). La seconda scrittura delle regole è ora una sola, nel modulo del generatore.

### 10.6 Che cosa resta per la velocità (per la revisione di ottimizzazione)

- **Valori della finestra**: le finestre tengono nodi risolti e classificazioni, non ancora i valori del database delle proprie configurazioni (né quelli delle configurazioni vicine, una pedina avanzata, e delle promozioni): a 9–10 pezzi ogni valore si legge con i punti di controllo. L'indice del database è "pedine prima" (FORMATO 4.3): i valori di una configurazione sono un blocco contiguo per (fetta normalizzata, colore), decodificabile in sequenza. Una piccola cache per thread di blocchi decodificati (con una funzione additiva di `egdb_raw` per decodificare un intervallo, provata contro `lookup`) è il passo naturale.
- **`MenKings::index`** si calcola a ogni consultazione delle tabelle di finestra; sulle fette di sole dame o di sole pedine (0205, 0404, 4040) il motore è 8–12 % più lento della prima versione (11): una tabella per le somme interne, come faceva `FastRank`, o il passaggio dell'indice già noto al successore di una mossa di dama, lo recuperano.
- `DamaGraph::successors` ricalcola `has_capture` già noto da `classify`; i successori delle foglie si classificano due volte (in `check_leaf` e in `solve`).

## 11. Misure (cluster, Xeon Gold 6238R, 28 thread, g++ 13.3, `-DDAMA_ARCH=x86-64-v2`)

Stessi nodo (cpu02, libero), compilatore, opzioni e fette; "prima" = `b43d2f9` (lavoro 36483), "dopo" = questa revisione (lavoro 36506). `verify_scan_bench`, una esecuzione per processo; posizioni/s per thread; picco di memoria del processo (comprese le pagine del database lette). Bilancio 64 GiB salvo dove indicato.

| fetta | pezzi | prima | dopo | | senza tabelle prima | senza tabelle dopo | memoria dopo |
|---|---|---|---|---|---|---|---|
| 1122 | 6 | 992 921 | **1 061 828** | +7 % | 504 866 | **626 697** (+24 %) | 544 MiB |
| 0330 | 6 | 852 470 | **1 013 410** | +19 % | | | 232 MiB |
| 2211 | 6 | 968 424 | **1 055 946** | +9 % | | | 543 MiB |
| 2122 | 7 | 732 527 | **826 357** | +13 % | 315 142 | **490 656** (+56 %) | 5,4 GiB |
| 0205 | 7 | 956 205 | 842 747 | −12 % | 528 488 | 528 232 | 779 MiB |
| 3013 | 7 | 766 498 | **912 869** | +19 % | | | 1,9 GiB |
| 0404 | 8 | 649 712 | 599 513 | −8 % | 254 367 | **287 305** (+13 %) | 6,1 GiB |
| 4040 | 8 | 644 674 | 591 399 | −8 % | | | 6,4 GiB |
| 2222 | 8 | 540 219 (2 041 s) | **648 594** (1 700 s) | +20 % | | | 52 GiB (prima 52 GiB) |

Finestre (la stessa fetta divisa perché le tabelle non stanno nel bilancio): 2122 con 1 GiB (4 finestre) 668 891, con 256 MiB (16 finestre) 562 079 pos/s/thread (una finestra: 826 357; nessuna tabella: 490 656). 2222, unità 3 di 8 con 16 GiB (finestra di 3,3·10^9 collocazioni, 7 tabelle piatte, 15,3 GiB, 20 GiB di picco): 516 875; la stessa unità col modo `meta` (solo il Bianco al tratto): 464 713 pos/s/thread **sulle posizioni scansionate**, cioè 198 s invece di 356 s per la stessa unità (−44 %: la metà ricavata non costa niente, la metà scansionata trova meno classificazioni già fatte nella tabella della finestra). Coppia (1122 scansionata, 2211 ricavata): 1 057 919 pos/s/thread sulla sola 1122, cioè le due fette nel tempo di una.

Controlli (lavori 36493, 36495): 26 prove `ctest` su 26 sul cluster e in locale; maschere e simmetria su ogni posizione con 1–5 pezzi (312 098 644 posizioni valide) e 50 milioni casuali, 0 differenze; `confronta.py` core+verify su 2 000 000 posizioni e core+verify+ref su 80 000, con `maschere` controllato su tutte, nessun disaccordo; rapporti memorizzati: 2–5 pezzi (89, 46 ricavati per simmetria), 6 pezzi (70 pieni; 70 con 33 ricavati), 7 pezzi (47, 16 ricavati), **0 diversi**.

Misure a 9–10 pezzi: 11.1.

### 11.1 Nove e dieci pezzi (database completo, cpu05)

Le misure di cpu01 (lavoro 36517, carico del nodo ≈ 480 su 112 thread) sono **scartate**; di quel lavoro vale solo la prova di correttezza, ripetuta comunque su cpu05 (lavoro 36557, carico iniziale 0,8): `egdb_fast_paths_database` con `DAMA_EGDB_FAST_MAXP=10` sul database completo (manifesto `98caf23f…c985`): punti di controllo fino a 10 pezzi (1,85 GB, costruiti in 181 s), ogni posizione da 2–4 pezzi e 5 000 000 casuali su 210 fette fino a 10 pezzi: 0 differenze tra `Database::lookup`, punti di controllo e tabelle piatte, **0 differenze di simmetria** (`lookup(T p) = lookup(p)`), posizioni non valide rifiutate, 8 thread concordi.

Velocità (lavori 36557 e 36571 su cpu05, 28 thread; carico del nodo all'inizio di ogni misura tra 0,3 e 20, sotto i 28 thread usati):

| fetta | unità | collocazioni | modo | esito | pos/s/thread | grafi di espansione | nodi esclusi risolti | max nodi in un grafo |
|---|---|---|---|---|---|---|---|---|
| 3222 (9) | 10000 di 20000 | 1,06·10^7 | piena | COMPLETA | 11 217 | 3,2·10^6 | 1,28·10^8 | 48 201 |
| 3232 (10) | 3000 di 16000 | 1,02·10^8 | meta | COMPLETA | 10 794 | 4,9·10^7 | 3,35·10^9 | 2 772 660 |
| 3232 (10) | 8000 di 16000 | 1,02·10^8 | meta | COMPLETA (983 s) | — | 2,0·10^7 | 7,76·10^9 | 9 910 861 |
| 3232 (10) | 8001 di 16000 | 1,02·10^8 | meta | **FALLITA**: grafo oltre 20 000 000 nodi | — | | | |
| 3232 (10) | 800 di 1600 (lavoro 36557) | 1,02·10^9 | meta | **FALLITA**: grafo oltre il limite predefinito di 2 000 000 nodi, da `B:W20,K21,K22,23,29:B13,K14,24,27,K30` | | | | |

(Bilancio 8 GiB, `--limite-espansione 20000000`, `--memo 20000000`; le tabelle della finestra stanno tutte nel bilancio.)

**Che cosa vuol dire.** A 9–10 pezzi il costo non è più la classificazione né la lettura del database ma i **grafi di espansione**: a 7 pezzi il grafo più grande aveva 1 069 nodi esclusi e se ne risolvevano ≈ 0,8 per posizione; a 10 pezzi ci sono componenti di posizioni escluse (prese minacciate tra molte dame, mosse tranquille che le conservano) di milioni di nodi, e se ne risolvono 20–100 per posizione perché la memoria dei nodi risolti (finestra + tabella condivisa da 5,6·10^8 voci) non riesce a tenerle: lo stesso componente si risolve di nuovo da foglie diverse. A 11 000 posizioni/s/thread la campagna a 9–10 pezzi con 4 lavori da 28 thread richiederebbe mesi (12), e alcuni grafi superano anche 20 milioni di nodi (memoria per thread di qualche GB). Non dipende dalla nuova struttura (il riferimento usa lo stesso algoritmo di espansione, con la stessa definizione di U(s)), né è una violazione: le unità complete non hanno violazioni né discordanze. È la prima domanda aperta (13).

## 12. Campagna: comandi

Ogni lavoro (fino a 4 insieme, anche su nodi diversi) esegue **lo stesso comando** sulla stessa cartella di uscita in `/work` (condivisa): i lavori si dividono le unità da soli; un lavoro interrotto (48 ore) lascia al più l'unità in corso, che un altro riprenderà dopo `--scadenza-unita` minuti. Eseguibile: `verify/` compilato con `-DDAMA_ARCH=x86-64-v2` (un solo eseguibile per tutta la campagna: le unità di una fetta devono averlo uguale). Memoria per lavoro: bilancio delle tabelle + ≈ 2 GB (punti di controllo) + tabella condivisa (`--memo` × 28 × 8 byte) + i grafi di espansione (a 10 pezzi qualche GB per thread nei casi peggiori); con 4 lavori per nodo da 503 GiB, `--memoria-tabelle 81920` (80 GiB) e `mem=110gb` nella richiesta PBS.

```sh
V=<build>/dama_verify
DB8=/work/<user>/dama/db_2_8/app                 # 7-8 pezzi (manifesto 7a46c08f...)
DB10=$DAMA_EGDB_FULL                                # 9-10 pezzi: solo sui nodi con la copia completa (cpu04, cpu05)
U=/work/<user>/dama/scan/campagna                # cartella condivisa
# 7 e 8 pezzi (le 29 fette da 7 mancanti, le 72 da 8): 4 lavori, ognuno
$V scansione esegui --db kingsrow2 $DB8 --uscita $U/db8 --pezzi 7-8 --thread 28 --unita \
   --memoria-tabelle 81920 --collocazioni-per-unita 20000000000 --scadenza-unita 30 --accetta-eseguibili-diversi
# 9 e 10 pezzi: 4 lavori sui nodi con il database completo, ognuno
$V scansione esegui --db kingsrow2 $DB10 --uscita $U/db10 --pezzi 9-10 --thread 28 --unita \
   --memoria-tabelle 81920 --collocazioni-per-unita 2000000000 --scadenza-unita 30 \
   --limite-espansione 20000000 --memo 20000000 --accetta-eseguibili-diversi
# alla fine (o in qualsiasi momento): composizione e riepilogo
$V scansione componi --uscita $U/db10 --pezzi 9-10
$V scansione riepilogo --uscita <cartella con tutte le fette 2..N dello stesso database> --pezzi N --accetta-eseguibili-diversi
```

Con `--simmetria` (quando il coordinatore la accetta) si aggiunge l'opzione a `esegui` e `--accetta-derivate` a `riepilogo`; il lavoro si dimezza circa.

Numero di unità (da `scansione elenco` e `units_for`; il bilancio di 80 GiB non è mai il vincolo, lo è `--collocazioni-per-unita`): 7 pezzi 76 unità (una per fetta; 38 con la simmetria), 8 pezzi 74 (40), 9 pezzi con 2·10^9 collocazioni per unità ≈ 1 840, 10 pezzi ≈ 8 340.

Durata stimata con le velocità misurate (4 lavori × 28 thread): 8 pezzi ≈ 6,5·10^11 posizioni valide a ≈ 600 000 pos/s/thread: ≈ 3 ore di parete (metà con la simmetria). 9 pezzi ≈ 4,8·10^12 posizioni a ≈ 11 000: **≈ 45 giorni** (≈ 22 con la simmetria). 10 pezzi ≈ 2,2·10^13 a ≈ 11 000 o meno: **≈ 7 mesi** (≈ 3,5 con la simmetria), e con grafi oltre 20 milioni di nodi che fanno fallire le unità che li incontrano. Quindi i comandi per 9–10 pezzi sono pronti ma **la campagna a 9–10 pezzi non è fattibile così**: va prima risolta la domanda 13.1.

## 13. Domande aperte

1. **Grafi di espansione a 9–10 pezzi** (11.1). Le componenti di posizioni escluse arrivano a 10–20 milioni di nodi e si risolvono più volte. Strade possibili, nessuna implementata (sono cambiamenti di calcolo, non di semantica, ma vanno decisi): (a) una memoria dei nodi esclusi risolti molto più grande e persistente tra unità (per esempio su disco per fetta, o tabelle di finestra anche per le fette vicine), perché ogni componente si risolva una volta; (b) un calcolo per componenti: trovare le componenti di nodi esclusi di una finestra e risolverle con una retrograda locale prima di controllare le foglie; (c) un limite di espansione più alto, con la memoria per thread che ne segue. Va anche deciso il limite da usare (oggi 2 000 000 predefinito: a 10 pezzi fa fallire unità).
2. **Database diversi per 2–8 e 9–10 pezzi.** I rapporti fino a 8 pezzi sono fatti con il manifesto 2–8 (`7a46c08f…`); quelli a 9–10 pezzi richiedono il database completo (`98caf23f…`). Il riepilogo richiede un solo database: per scaricare la premessa con N = 10 vanno rifatte con il database completo anche le fette 2–8 (alcune ore col motore veloce), oppure va adottata la proposta di SCANSIONE 5.5 (`database_ridotto`).
3. **Simmetria**: passare a `--simmetria` come predefinito per la campagna (dimezza il lavoro) è una decisione del coordinatore (SCANSIONE 1.7).
4. Le due fette di sole dame o di sole pedine misurate (0205, 0404, 4040) sono 8–12 % più lente della prima versione (10.6).
5. La riga d'esempio nel caso limite di SCANSIONE 5.1 (e): la regola scelta è quella del riferimento con un thread.
