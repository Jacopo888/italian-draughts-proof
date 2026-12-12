# Confronto con il sorgente del lettore di Gilbert (`egdb_8x8`)

Data: 17 novembre 2026. Revisione per sola lettura e confronto.

Il 14 novembre 2026 Ed Gilbert ha pubblicato il sorgente del lettore 8×8 (licenza Boost): `github.com/eygilbert/egdb_8x8`, commit `263c5700` (copia in `third_party/egdb_8x8/`, senza i binari). Il nostro lettore fidato `egdb_raw/` era stato scritto da una ricostruzione per analisi statica della DLL (`docs/FORMATO_EGDB.md`). Qui si confrontano, punto per punto, il suo codice e il nostro.

Regole seguite: nessun file di `third_party/` è stato compilato, eseguito o disassemblato. I suoi file di testo e le sue intestazioni sono stati letti come dati da script nostri. Nessun file della base fidata è stato modificato.

Materiale nostro prodotto: `tools/confronto_gilbert/` (script e un piccolo programma che usa `egdb_raw` così com'è). Lavoro sul cluster: **36989** (nodo cpu05, database 2–10 pezzi, manifesto `98caf23f…2a09c985`).

## In breve

**Nessun percorso esposto (punto 4c).** Le posizioni in cui l'altro giocatore avrebbe una presa sono escluse dal controllore (CERTIFICATI 3.3 passo 3), dalla scansione (stesso predicato) e anche dal risolutore. Nessun valore del database letto per una posizione di questo tipo entra in una dimostrazione. Il lettore da solo non le esclude (non deve: non genera mosse), e lo si vede: per `B:WK14:B10` restituisce `DRAW`, un valore privo di significato che il controllore rifiuta.

| Punto | Verdetto | Controllo meccanico | Dubbio residuo |
|---|---|---|---|
| 1. Funzione indice | **identica** | 10 casi calcolati a mano dal suo sorgente = `egdb_raw` | ramo con PEXT solo per ragionamento |
| 2. Decompressione | **identica** (cataloghi uguali voce per voce; stessa struttura) | 30×256 + 30×256 + 5 040 voci confrontate: 0 differenze | nessuno sui file veri |
| 3. Tabella CRC | **identica** | 192/192 nomi e CRC, stesso ordine | nessuno |
| 4a. Ribaltamento dei colori | **identico** | casi C, D, D′; 377 vettori | nessuno |
| 4b. Significato dei valori | **identico** | 377 vettori | nessuno |
| 4c. Posizioni con prese | **stessa esclusione; nessun percorso esposto** | test R4-2; `B:WK14:B10` → `DRAW` grezzo | dipende dalla scansione per le regole del costruttore (vedi 4c) |
| 4d. Fette con un solo colore | **identico** (si legge dalle righe `BASE`) | 210 fette: colori di `egdb_raw` = righe `BASE` | nessuno |
| 4e. Controlli in più del suo lettore | **nessuno**; il nostro ne fa di più | lettura | nessuno |
| 5. Modifiche del 14 novembre | **nessuna cambia un valore del nostro lettore**; una correzione riguarda la sua DLL, ma non può scattare con i file italiani | file e sotto-blocchi dei 96 `.idx1` | non si sa quali correzioni avesse la DLL del 23/9 |
| 6. Vettori di `egdb_example.c` | **377 su 377 uguali** (2–10 pezzi) | lavoro 36989 | i valori attesi vengono quasi certamente dal suo lettore |
| 7. Regole di costruzione | **il sorgente non lo dice** | ricerca nel testo | resta la domanda all'autore |

Nessun difetto né dubbio è stato trovato nella base fidata.

---

## 1. Funzione indice

**Verdetto: identica.** Stessa formula, stesse tabelle, stesso ordine dei componenti, stessa divisione in sottofette.

### Riga per riga

Percorso di Gilbert per il tipo italiano v2: `normal_lookup_italian` (`egdb/egdb_tunstall.h` 1808–1821) → `dblookup` (302–358) → `position_to_index_slice(p, bm, bk, wm, wk)` con `permutation = 0` di default (`builddb/indexing.h` 58) → `get_subindices` (`indexing.h` 97–101). Nostro: `Database::Impl::lookup` (`egdb_raw/src/database.cpp` 485–533) → `format::normalize`, `slice_index` (`egdb_raw/src/index.cpp` 65–77, 189–216).

| Elemento | Gilbert | Nostro | Uguale perché |
|---|---|---|---|
| Bitboard interne | `normal_lookup_italian`: `bm = black & ~king`, … senza conversione di bit | `format::split` | stessa divisione; l'ordine dei bit NORMAL è quello interno |
| Casella → bit | `engine/board.h` 35–49, schema "Italian": bit 0 = casella 4, bit 3 = casella 1, … | `square_to_bit(s) = 4r + (3 − c)` (`egdb_raw.hpp` 54) | stesso schema; controllato su 32/32 caselle (punto 6) |
| `bicoef` | `bicoef.c` `initbicoef`: C(n,k) per 1 ≤ k ≤ min(7,n), [n][0] = 1, [0][k>0] = 0, il resto 0 | `Tables` (index.cpp 91–101) | stessi valori; entrambi esatti (lui divide in sequenza un prodotto ≤ 32·…·26, che sta in 64 bit) |
| `man_index_by_rank0_base` | `indexing.cpp` 21–42 | `mib` (index.cpp 102–109) | stessa formula C(24, bm−bm0)·C(28−bm+bm0, wm)·C(4, bm0), stesso ordine (bm0 da min(bm,4) a 0) |
| `men_range` | `indexing.cpp` 56–63 | primo fattore di `slice_size` | stessa formula |
| pedine nere sulla prima riga | `bm0_mask = bb_bm & ROW0`, `ROW0 = S1|S2|S3|S4` = bit 0–3 | `p.bm & 0xF` | stessa maschera |
| indice delle pedine | `position_to_men_index_by_rank0` (94–138): `bm0index + base + bmindex·bm0range + wmindex·bm0range·bmrange` | `(wmindex·bmrange + bmindex)·bm0range + base + bm0index` | stessa somma, raccolta diversamente |
| `bitboard2index(bb, off)` | `indexing.h` 104–121 | `rank_off` | stesso ciclo |
| `bitboard2index(bb, 0, interf)` | `indexing.h` 124–154: senza PEXT `b − popcount(interf & ((1<<b)−1))`; con PEXT comprime `bb` sulle caselle libere | `rank_fwd` | ramo senza PEXT: identico. Ramo PEXT: dopo `pext` il bit di un pezzo è proprio il numero di caselle libere sotto di lui (bb e interf sono disgiunti), quindi stesso numero |
| `bitboard2index_rev` | `indexing.h` 157–180: dal bit più alto, `31 − b − popcount(interf & ~((1<<b)−1))` | `rank_rev`: `31 − b − popcount(interf & (0xFFFFFFFF << b))` | stessa maschera (bit ≥ b) |
| dame | `bk`: interferenza `bm|wm`; `wk`: `bm|wm|bk` | uguale | |
| intervalli | `C(32−bm−wm, bk)`, `C(32−bm−wm−bk, wk)` | uguale | |
| ordine dei componenti | `permutation 0`: slowest = wk, middle = bk, fastest = men: `wk + bk·wkrange + men·bkrange·wkrange` (199–201) | `(men·bkrange + bkindex)·wkrange + wkindex` | stessa somma. `men_index_by_bmindex` (bit 4) e `reverse_men_order` (bit 3) sono 0 |
| sottofette | `MAX_SUBSLICE_INDICES = 0x80000000`; `subslicenum = index64 / 2^31`, resto in `uint32` | `index64 / kSubslice`, `% kSubslice`, `kSubslice = 2^31` | uguale |
| numero di sottofette | `get_num_subslices` (369–384): 1 se `size ≤ 2^31`, altrimenti per eccesso | `num_subslices` | uguale |
| aritmetica | `int64_t` per l'indice, `uint32` dentro la sottofetta | `uint64_t` | nessun traboccamento: la fetta più grande ha circa 1,6·10^10 posizioni |
| pedine sulla riga di promozione | non controllate: il suo indice le presuppone assenti (`is_legal` di `board.h` non è chiamata) | rifiutate (`is_valid`, `slice_index` lancia) | il nostro è più severo; sulle posizioni valide non cambia nulla |

### Controllo meccanico

Non ho trascritto la sua funzione. Ho calcolato a mano, seguendo il suo sorgente, l'indice di 8 posizioni e la dimensione di 2 fette, e li ho confrontati con quanto calcola `egdb_raw` (`confronto_gilbert indici`, sul PC e nel lavoro 36989). Risultato: **10 su 10 uguali**.

| Caso | Posizione | Che cosa esercita | Atteso (a mano) |
|---|---|---|---|
| A | `B:WK3:BK20` | solo dame | 497 |
| B | `B:W24:B11` | una pedina per parte | 381 |
| C | `W:W19:BK3` | Bianco al tratto senza ribaltamento | 435 |
| D, D′ | `W:W28:B5`, `B:W28:B5` | materiale simmetrico, Bianco al tratto → ribaltamento sulla tabella del Nero | 283 entrambi |
| F | `B:W23,K32:B1,2,K10` | due pedine nere sulla prima riga (bm0 = 2); interferenza su entrambe le dame | 53 028 |
| G | `W:W9,21:B13,K4` | due pedine bianche, una sopra e una sotto la pedina nera (`rank_rev`) | 168 751 |
| H | `B:WK1,K3,K6,K7,K8:BK2,K4,K10,K12,K22` | fetta 0505, indice oltre 2^31 | 2 147 498 730 → sottofetta 1, indice 15 082 |
| dimensioni | fette 1010 e 0505 | `men_range`, numero di sottofette | 760 (1 sottofetta); 16 257 084 480 (8) |

Esempio del calcolo (caso F). Bit: casella 1 → 3, 2 → 2, 10 → 10, 23 → 21, 32 → 28. Pedine nere tutte sulla prima riga: `bm0 = 2`, `bm0index = C(2,1) + C(3,2) = 5`, `bmindex = 0`. Pedina bianca sul bit 21: 31 − 21 = 10, nessuna pedina nera sopra, `wmindex = C(10,1) = 10`. `bm0range = C(4,2) = 6`, `bmrange = 1`, base = 0. Pedine: 5 + 0 + 0 + 10·6 = 65. Dama nera sul bit 10, due pezzi sotto: `C(8,1) = 8`, `bkrange = C(29,1) = 29`. Dama bianca sul bit 28, quattro pezzi sotto: `C(24,1) = 24`, `wkrange = C(28,1) = 28`. Indice = 24 + 8·28 + 65·29·28 = 53 028.

Che cosa copre il controllo meccanico: tutti e tre i componenti, la prima riga del Nero, l'interferenza in tutte e tre le funzioni di rango, entrambi i colori, il ribaltamento, una sottofetta oltre la prima, dimensione e numero di sottofette. Che cosa non copre: il ramo PEXT (solo ragionamento, sopra). In più, l'uguaglianza su tutte le posizioni è sostenuta indirettamente da prove già fatte: decodifica completa dei 2–10 pezzi con le dimensioni calcolate dalla nostra funzione (lavoro 36616, APERTURA_DATABASE 5.7) e i 377 vettori (punto 6).

---

## 2. Decompressione

**Verdetto: identica.**

### Cataloghi Tunstall

Script: `tools/confronto_gilbert/confronta_tabelle.py`. Legge come testo `egdb/tunstall_decompress_v2.txt` di Gilbert, `analisi/kr_tun_tables.py` (con `ast`, senza importarlo) e le tabelle compilate nel lettore fidato (`egdb_raw/src/generated/tunstall_tables.cpp`).

- Catalogo di Gilbert: 30 voci, la voce i è `{runlength_ti_v2, runvalues_ti_v2}`, i = 0…29, in ordine.
- `RUNLENGTH`: 7 680 voci, **0 differenze** (con l'estratto della DLL e con `egdb_raw`).
- `VALUE_RUNS_OFF` (da lui `runvalues_t*`): 7 680 voci, **0 differenze**.
- `VALUE_RUNS`: le sue 5 040 voci sono uguali alle prime 5 040 delle nostre. La nostra tabella ha **un byte in più in coda** (85). Non viene mai letto: in tutte e tre le copie l'ultimo byte raggiunto da una lista di run è il 5 039. Quel byte è con ogni probabilità il dato successivo nella sezione `.rdata` della DLL, preso per errore nell'estrazione. Non cambia nulla; FORMATO 5.4 ("5 041 byte") andrebbe corretto in 5 040.
- In tutte e tre le copie ogni lista di run somma a `RUNLENGTH` (7 680/7 680) e il valore virtuale massimo è 2.
- Informativo: i `RUNLENGTH` dei primi 30 cataloghi del lettore internazionale (`egdb_intl`, 50 cataloghi) sono uguali, ma le liste di run no. Spiega perché la ricostruzione per analogia era vicina ma non bastava.

### Struttura

| Elemento | Gilbert | Nostro | Verdetto |
|---|---|---|---|
| blocchi | `IDX_BLOCKSIZE 4096` (`egdb_tunstall.h` 5), blocco n letto a n·4096 | `kBlock = 4096` | uguale |
| sintassi `.idx1` | `parseindexfile` testuale (1391–1615): `" BASE%i,%i,%i,%i,%i,%c:"`, poi `"%d/%d,%d,%d\n"` e righe `"%d,%d,%d\n"`; `+ = - .` → WIN, DRAW, LOSS, UNKNOWN | `parse_idx1` (più severo) | uguale sui file veri |
| `first_idx_block` | numero di blocco, senza `IDX_BLOCK_MULT` (1512) | uguale | uguale |
| catalogo e `vmap` | uno per blocco e per sotto-database (`catalogidx[k]`, `vmap[k]`) | `x.catalog[s.first_entry + k]`, `x.vmap[…]` | uguale; nel blocco condiviso da due sotto-database ciascuno usa il proprio |
| ricerca del blocco | `find_block` (`egdb_common.h` 91–104): ultimo k con `indices[k] ≤ index` | `upper_bound − 1` | uguale |
| ricerca nel blocco | sotto-indici in memoria: 64 sotto-blocchi da 64 byte (`assign_subindices` 651–704, `init_autoload_subindices` 584–644), poi scansione | scansione dall'inizio del blocco (o da `startbyte`) | stesso risultato, sotto |
| codice → valore | `tun_v2_decompress::decode` (`tun_v2_decompress.h` 48–61) | `virtual_value_in_code` (`decode.cpp` 27–44) | stesso ciclo |
| virtuale → reale | `virtual_to_real[v0 + 4v1 + 16v2 + 64v3] = {v0,…,v3}` | `(vmap >> 2v) & 3` | uguale per ogni permutazione |

**Sotto-indici.** Un sotto-indice è la somma delle lunghezze dei codici dall'inizio del blocco (o del sotto-database) fino al byte 64·s. I codici sono byte, quindi ogni confine di sotto-blocco è un confine di codice. Partire da un sotto-indice o dall'inizio del blocco porta allo stesso byte e allo stesso `n`. C'è un solo punto in cui i suoi due percorsi potrebbero divergere tra loro: nel percorso "autoload" il conteggio prosegue da un blocco all'altro invece di ripartire da `indices[k]`. I due coincidono solo se ogni blocco intermedio finisce esattamente su `indices[k+1]`. È vero su tutti i file 2–10: lo controlla `verify_decode` (lavoro 36616, nessun errore). Il nostro lettore segue il suo percorso con cache (riparte da `indices[k]`).

**Ultimo codice di un sotto-database.** Il suo codice non controlla mai la fine della sottofetta: cerca il codice che copre `index` e ne decodifica la posizione `index − n`. Poiché `index` è sempre minore della dimensione della sottofetta, le posizioni di riempimento dell'ultimo codice non vengono mai chieste, e la scansione si ferma prima di entrare nel sotto-database successivo. È esattamente ciò che dice il nostro documento (FORMATO 0.1, 5.2): l'ultimo codice può sporgere oltre la sottofetta ed è riempimento. L'ultimo sotto-database del file arriva fino alla fine del file (`last_subidx_block` da `filesize`, 1603–1609), come presuppone `egdb_raw`.

**Sotto-database a valore unico.** `num_idx_blocks = 0`, `singlevalue` dal carattere; la ricerca restituisce subito il valore (384–387). Uguale al nostro.

**Differenze solo su file rovinati** (il nostro è sempre più severo):

- scansione oltre il sotto-blocco: lui scrive "db block array index outside block bounds" e restituisce `EGDB_UNKNOWN`; noi lanciamo un errore;
- `vmap` che non è una permutazione: da lui la tabella `virtual_to_real` per quella voce non è inizializzata (membro di una struttura creata con `new`, riempita solo per le permutazioni); noi lanciamo un errore. Conferma l'ipotesi di FORMATO 5.5;
- catalogo ≥ 30: da lui lettura fuori tabella; noi errore;
- riga mancante per una sottofetta: da lui la voce resta azzerata da `calloc` (1483) e vale `UNKNOWN`; noi rifiutiamo all'apertura. Conferma l'ipotesi di FORMATO 6.

---

## 3. Tabella CRC

**Verdetto: identica.** `egdb/wld_v2_crcs.h`, `wld_v2_italian_crcs[]`: 192 voci. Contro `analisi/crc_italian_wld_tun.txt` e contro `egdb_raw/src/generated/crc_table.cpp`: **192/192 nomi e CRC uguali, nello stesso ordine**. Le 9 righe italiane di tipo 10 di `egdb_identify.cpp` hanno gli stessi CRC della tabella. L'algoritmo (`crc.cpp`) è il CRC-32 standard (polinomiale riflesso `0xEDB88320`, seme e uscita `0xFFFFFFFF`), lo stesso di `egdb_raw`. Sui file reali i 192 CRC erano già stati verificati (lavoro 36616).

---

## 4. Semantica della lettura

### 4a. Ribaltamento dei colori — identico

`needs_reversal` (`egdb_common.h` 48–61) è la stessa condizione di `format::needs_reversal`: più pezzi al Bianco; oppure tanti quanti con più dame bianche; oppure materiale identico e Bianco al tratto. Il ribaltamento (`bitboard_convert.h` 67–73) è `reverse_int` (bit i → bit 31−i) con lo scambio dei colori e del tratto: è il nostro `rev32` in `normalize`. Il valore restituito **non** viene trasformato all'indietro, né da lui né da noi: è il valore per chi muove, e ribaltando si scambiano insieme i pezzi e il tratto. Casi C, D, D′ del punto 1 e 377 vettori (177 con il Bianco al tratto; dopo la normalizzazione 157 letture vanno nella tabella del Bianco e 220 in quella del Nero).

### 4b. Significato dei valori — identico

`egdb.h`: `EGDB_SUBDB_UNAVAILABLE = −2`, `EGDB_NOT_IN_CACHE = −1`, `EGDB_UNKNOWN = 0`, `EGDB_WIN = 1`, `EGDB_LOSS = 2`, `EGDB_DRAW = 3` (4 e 5 solo nella versione 1). Sono valori **per chi muove**: lo mostrano i ritorni anticipati (`dblookup` 334–341: Nero senza pezzi e Nero al tratto → `LOSS`) e l'uso che ne fa lui stesso (`wld_search.cpp`: `negate` scambia WIN e LOSS passando al successore).

| Caso | Gilbert | `egdb_raw` | Controllore (`cert_kingsrow2.cpp`, `cert_dama.cpp`) | Risolutore |
|---|---|---|---|---|
| vittoria/sconfitta/patta | 1/2/3 | `Win/Loss/Draw` | `V/S/P`, foglia se i passi 2–5 sono passati | `Val::V/S/P` |
| sconosciuto nei dati o riga `.` | 0 | `Unknown` | `SCONOSCIUTO` → non foglia (passo 6) | non foglia |
| colore non memorizzato | 0 (perché l'altro colore c'è) | `NotStored` | `copre` falso → non foglia (passo 5) | non foglia |
| materiale fuori dal database | −2 | `NotCovered` | `copre` falso → non foglia | non foglia |
| un lato senza pezzi | 1 o 2 senza leggere file | `Win/Loss` | escluso prima (passo 4) | escluso prima |
| non in cache | −1 | non esiste | — | — |

Nei dati veri il valore 0 non compare: i `vmap` usati sono solo 27, 30, 39, 45, 54, 57 (tutti con v3 = 0) e non ci sono righe `.` (lavoro 36989, su tutti i 96 `.idx1`).

### 4c. Posizioni con prese — stessa esclusione, nessun percorso esposto

**Che cosa dichiara Gilbert.** README, "Excluded positions", e di nuovo nella sezione `lookup`: i database WLD **non hanno valori validi** (1) per le posizioni in cui chi muove ha una presa e (2) per quelle in cui l'altro giocatore avrebbe una presa se toccasse a lui. Il valore restituito è comunque WIN, LOSS o DRAW, scelto per comprimere meglio; non c'è modo di riconoscerlo dal valore. Il suo stesso uso lo conferma: `wld_search.cpp` 237–263 legge il database solo se nessuno dei due lati ha una presa; altrimenti cerca nei successori. `is_lookup_possible_with_nonside_caps` restituisce sempre falso (`wld_search.h` 44): nessuna fetta conserva valori validi per il caso (2). Il codice del lettore non fa alcuno di questi controlli: `dblookup` non genera mosse.

**Che cosa facciamo noi, caso per caso.**

| | (1) chi muove ha una presa | (2) solo l'altro avrebbe una presa |
|---|---|---|
| lettore `egdb_raw` | restituisce il valore grezzo (come Gilbert); non genera mosse per progetto (`egdb_raw.hpp`, "TRUST BOUNDARY") | idem |
| controllore | passo 2 di `foglia(q)`: `complete_capture_sequences(q)` non vuoto → non foglia (`verify/src/cert_dama.cpp` 132–137) | passo 3: stessa cosa con il tratto invertito → non foglia (`cert_dama.cpp` 138–145). `valore` non viene chiamato (CERTIFICATI 3.3) |
| scansione (fidata) | `scan_core.cpp` 77 chiama lo stesso `inst.leaf`; il motore veloce `scan_fast.cpp` 154–163 usa `has_capture(p, p.side)` | `scan_fast.cpp` 163: `has_capture(p, 1 − p.side)` → `PresaAvversaria` |
| risolutore (non fidato) | `instance_dama.cpp` 324: `has_capture_either_side` → non foglia | idem; inoltre `quiet_value` (603–605) controlla la presa dell'avversario e viene chiamato solo senza presa al tratto (447–469) |
| `egdb/` veloce (non fidato) | `lookup_checked` (`egdb/src/lookup.cpp` 363–371) | idem |

**Prova concreta.** `B:WK14:B10`, Nero al tratto: il Nero non ha prese, la dama bianca in 14 prenderebbe la pedina in 10. `egdb_raw` restituisce `DRAW` (lavoro 36989): un numero privo di significato. Il test R4-2 (`verify/tests/cert/CASI.txt` 815–820) chiede al controllore di accettarla come foglia e si aspetta `E_FOGLIA_FUORI_DOMINIO`. Il percorso è chiuso.

**Che cosa ha controllato la scansione su queste posizioni.** Le classifica `NonFoglia` con motivo `presa_avversaria`, le conta (per esempio 767 214 484 a 6 pezzi, RISULTATI_SCANSIONE) e le espande attraverso i loro successori nel massimo punto fisso. **Non ne legge mai il valore memorizzato** e quindi non lo confronta con niente: è giusto così, perché quel valore non ha significato. La scansione non controlla nemmeno che l'insieme escluso da Kingsrow coincida con il nostro. Non serve per la correttezza, con una condizione: se il costruttore avesse usato regole di presa diverse dalle nostre, alcune posizioni che Kingsrow considera "con presa" (valore senza significato) per noi sarebbero foglie. Le protegge solo la scansione di coerenza, che le tratta come foglie e ne controlla la chiusura. Oggi la scansione è completa fino a 6 pezzi, parziale a 7 e 8, assente a 9–10 (dove DESIGN 8 quater accetta una premessa non scaricata). È lo stesso confine di prima: questo confronto non lo sposta.

### 4d. Fette con un solo colore — identico

Gilbert decide quale colore è memorizzato **solo** dalla presenza di righe `BASE …,b:` o `…,w:` nel `.idx1` (`parseindexfile` alloca la tabella di una chiave (fetta, colore) quando ne incontra la prima riga; `dblookup` 366–375 restituisce `UNKNOWN` se manca la chiave ma c'è quella dell'altro colore, `SUBDB_UNAVAILABLE` se mancano entrambe). È ciò che descrive FORMATO 6 ed è ciò che fa `egdb_raw` (`coverage`, `NotStored`/`NotCovered`).

Controllo meccanico (lavoro 36989): `analizza_idx1.py` legge i 96 `.idx1` con la sua grammatica; `confronto_gilbert colori` chiede a `egdb_raw` la copertura di ogni fetta normalizzata. **210 fette, colori identici.** Fette non simmetriche con un solo colore: **29 a 9 pezzi, 14 a 10 pezzi**, nessuna fino a 8 (elenco in `idx1.txt` del lavoro; per esempio `db10-0514` solo Bianco, `db10-0523` solo Nero). Per le fette simmetriche conta solo la tabella del Nero, perché il Bianco al tratto viene ribaltato sul Nero (da lui come da noi). Questo chiude l'ipotesi aperta di FORMATO 6 e 11.1.

### 4e. Controlli che il suo lettore fa e il nostro no — nessuno

Il suo `dblookup` controlla soltanto: un lato senza pezzi; più pezzi di quelli aperti o più di 5 per parte; presenza della chiave (fetta, colore). Li fa anche `egdb_raw`, nello stesso ordine. Non controlla: sovrapposizioni, dame fuori dai pezzi, pedine sulla riga di promozione, prese, catalogo < 30, `vmap` permutazione, righe mancanti. `egdb_raw` li controlla tutti tranne le prese, che sono compito del chiamante (punto 4c).

---

## 5. Le modifiche del 14 novembre

Confronto tra `third_party/egdb_8x8_iniziale` (commit `1a0377aa`, 13/1/2026) e `third_party/egdb_8x8` (commit `263c5700`). Sul percorso del tipo italiano v2 **non sono cambiati**: `indexing.cpp/.h`, `bicoef.*`, `tun_v2_decompress.*`, `tunstall_decompress_v2.txt`, `bitboard_convert.*`, `reverse.*`, `slice.*`. La tabella `wld_v2_italian_crcs` cambia solo per un `const`. Il driver v2 del commit iniziale era già `egdb_wld_v2.cpp` + `egdb_tunstall.h` (`egdb_slice32_tunstall.cpp` era escluso dalla compilazione).

Modifiche di comportamento sul percorso italiano v2 (`egdb_tunstall.h`, `egdb_common.h/.cpp`, `pext.cpp`, `SpinLock.h`, `egdb_open.cpp`, `egdb_identify.cpp`):

| # | Modifica | Può cambiare un valore della sua DLL? | Può cambiare un valore del nostro lettore? |
|---|---|---|---|
| 1 | `single_subidx_block` ora impostato anche per l'**ultimo** sotto-database compresso di ogni file (1376–1382, 1603–1609) | sì, in teoria: senza il contrassegno, nel percorso con cache, se quel sotto-database sta in un solo sotto-blocco da 64 byte, la ricerca legge il sotto-indice successivo, che non è suo (valore vecchio di un altro blocco) e può partire dal sotto-blocco sbagliato. **Con i file italiani non può succedere**: su 96 file il caso si presenta solo in `db4` (`BASE3,0,1,0,0,w`), e i file fino a 5 pezzi sono sempre caricati per intero (`MIN_AUTOLOAD_PIECES 5`), percorso che non usa quel contrassegno | no: `egdb_raw` non usa sotto-indici |
| 2 | copia del sotto-blocco da 64 byte mentre si tiene il blocco (`blockcopy`) | sì, solo con più thread: prima un altro thread poteva sostituire il blocco durante la decodifica | no: niente cache, file mappati in sola lettura |
| 3 | lettura di un blocco fallita → `UNKNOWN` invece di decodificare un buffer vecchio; ultimo blocco corto riempito di zeri (`read_cache_block`) | solo dopo un errore di I/O | no |
| 4 | errore di lettura di un file caricato per intero → apertura fallita invece di dati azzerati; correzione del ciclo di `read_file` | solo dopo un errore di I/O | no |
| 5 | scansione limitata al sotto-blocco (`i < SUBINDEX_BLOCKSIZE`) e controllo spostato | solo su dati rovinati | no |
| 6 | PEXT usato anche sui processori AMD Zen 3 e successivi | no: stesso indice (punto 1) | no |
| 7 | ordinamento dei file da caricare reso un ordine valido per `std::sort`; minimo di cache; limite di precaricamento; lunghezza del percorso; eccezioni; perdite di memoria; `SpinLock` con `_mm_pause` | no | no |

Quali di queste correzioni fossero già nella DLL del 23/9/2026 da cui abbiamo ricostruito il formato **non si può dire** dal sorgente: il commit iniziale è di gennaio, le correzioni sono state pubblicate a novembre. Per il nostro lettore non importa: nessuna tocca la funzione indice, i cataloghi, la sintassi o la decodifica, e il punto 1 non può scattare con questi file.

Altri percorsi, una riga ciascuno:

- inglese 12 pezzi WLD: tipo rinominato `EGDB_KINGSROW32_WLD_TUN_BINIDX`, nuovi file di riconoscimento `db12-6060`, `db11-6050`; correzioni di perdite nel lettore degli indici binari;
- MTC: nuovo tipo `EGDB_KINGSROW_MTC_BINIDX` (12 pezzi, indici binari) con la sua tabella CRC; lettore `egdb_mtc_slice32.cpp` riscritto in gran parte; `mtc_probe` con limite di tempo;
- DTW: una sottofetta assente dall'indice ora dà `SUBDB_UNAVAILABLE`; stessa correzione della copia del blocco;
- versione 1 (`egdb_slice32_4ki.cpp`): stessa copia del blocco e scansione limitata;
- Cake: copia del blocco, tolta la correzione "un byte di troppo", ricerca con limiti;
- Chinook: gestione degli errori di lettura;
- Huffman e strumenti: piccole correzioni; `text2bin_indexes` sostituito da `convert_idx`.

---

## 6. Vettori di `egdb_example.c`

**Verdetto: 377 vettori, 377 uguali** (2–10 pezzi, lavoro 36989).

**Tabella.** `egdb_example/egdb_example.c`, righe 455–833, sotto `#ifdef ITALIAN_RULES`: 377 posizioni (2: 6, 3: 12, 4: 28, 5: 44, 6: 74, 7: 76, 8: 78, 9: 31, 10: 28; 175 WIN, 129 LOSS, 73 DRAW). Il programma apre `c:/db_italian/wld_v2` con `EGDB_NORMAL`: sono vettori per il WLD italiano v2. Il blocco italiano è identico byte per byte a quello di `egdb_example.cpp` del vecchio pacchetto (già usato in FORMATO 10.1). Per quanto risulta dai documenti, i 59 vettori da 9 e 10 pezzi non erano mai stati provati sui file veri (FORMATO 11.3).

**Conversione.** `estrai_vettori.py` legge come dati lo schema "Italian" di `engine/board.h` (bit → casella) e la tabella. Controlli:

- lo schema di `board.h` coincide con `square_to_bit` di `egdb_raw` su 32/32 caselle;
- per 377/377 vettori la FEN di Gilbert, convertita con lo schema di `board.h`, dà esattamente le sue bitboard `{black, white, king}`, e la lettera della FEN (`B:`/`W:`) corrisponde al campo `EGDB_BLACK`/`EGDB_WHITE`.

Quindi il Nero di Gilbert è il nostro Nero, il Bianco il nostro Bianco, e le sue bitboard `EGDB_NORMAL` sono già nella nostra convenzione: `normal_lookup_italian` le divide soltanto. Il programma `confronto_gilbert vettori` passa a `egdb_raw::Database::lookup` **le sue bitboard così come sono**, senza il nostro lettore di FEN.

Posizioni dal valore ovvio: le uniche davvero ovvie sono i vettori 0 e 1 (dama contro dama, patta con entrambi i tratti). La prova della convenzione viene soprattutto dai controlli meccanici qui sopra e dalle coppie con tratto diverso e valore diverso (per esempio `B:W24:B11` WIN, `W:W24:B11` DRAW): con i colori scambiati darebbero valori sbagliati.

**Risultato** (valori di `egdb_raw` tradotti nei codici di `egdb.h`: `NotStored` → 0, `NotCovered` → −2):

| pezzi | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | totale |
|---|---|---|---|---|---|---|---|---|---|---|
| provati | 6 | 12 | 28 | 44 | 74 | 76 | 78 | 31 | 28 | 377 |
| uguali | 6 | 12 | 28 | 44 | 74 | 76 | 78 | 31 | 28 | **377** |

Nessun vettore cade su un colore non memorizzato. I vettori comprendono sottofette fino alla 230 (`db10-2323`, vettore 362) e indici dentro la sottofetta fino a 2 047 580 887.

**Limite.** I valori attesi di `egdb_example.c` sono quasi certamente quelli restituiti dal suo lettore sugli stessi file. Il confronto è quindi tra il nostro lettore e il suo, non tra i valori e la verità.

---

## 7. Regole di presa e costruzione del database

**Verdetto: il sorgente non dice con quali regole è stato costruito il database.**

Che cosa c'è:

- Il repository contiene solo il lettore. `builddb/` ha soltanto indicizzazione, coefficienti binomiali e tabelle di decompressione: nessun costruttore, nessun generatore di mosse. `wld_search.cpp`, `dtw_search.cpp` e `mtc_probe.cpp` chiamano `canjump`, `build_jump_list`, `build_nonjump_list`, ma le loro intestazioni (`move_api.h`, `material.h`, `fen.h`) non ci sono e questi file non sono compilati nella DLL (`egdb.vcxproj`).
- `egdb_identify.cpp` 105: per la versione 1 italiana esiste un secondo CRC di `db7.idx` con il commento "Old, buggy move generator". Quindi almeno un database italiano (v1, 7 pezzi) fu costruito con un generatore di mosse difettoso e poi rifatto. Per il tipo 10 (v2) la tabella ha un solo CRC per file, e i nostri file lo rispettano.
- `board.h`: con `ITALIAN_RULES` muove per primo il Bianco; posizione iniziale con il Nero sulle caselle 1–12; `MAXPIECES_JUMPED 12`.
- README e `wld_search`: le posizioni con presa, per chi muove o per l'altro, sono escluse dai valori validi (punto 4c). È un fatto di costruzione (il costruttore conosceva l'insieme delle posizioni con presa), ma non dice quali regole definissero una presa.
- Quali fette da 9–10 pezzi conservano un solo colore (punto 4d) si vede dai dati, non dal sorgente.

Che cosa non c'è: obbligo di presa, presa del maggior numero di pezzi, precedenza della dama, maggior numero di dame, prima dama incontrata, divieto per la pedina di prendere la dama. Nessuna di queste regole compare nel codice pubblicato. La domanda all'autore resta aperta.

---

## Che cosa questo confronto NON stabilisce

- **Non dice nulla sulla correttezza dei valori memorizzati.** Confronta due lettori degli stessi file. Che le etichette di Kingsrow siano giuste, o almeno coerenti con le nostre regole, lo controlla solo la scansione (DESIGN 2.5), oggi completa fino a 6 pezzi.
- Non dice con quali regole di presa sono stati costruiti i dati (punto 7).
- Non verifica la DLL: non l'abbiamo eseguita. Non sappiamo quali correzioni del 14 novembre contenesse.
- Il test differenziale (punto 6) usa valori attesi che vengono probabilmente dal suo stesso lettore: conferma la lettura, non la verità.
- Il ramo PEXT della sua funzione indice è stato controllato solo ragionando.
- I sorgenti pubblicati sono quelli del commit `263c5700`; non è dimostrato che coincidano con il codice che ha prodotto la DLL del 23/9/2026.

## Domande aggiornate per l'autore

1. **Regole del costruttore.** Il database italiano v2 è stato costruito con queste regole di presa: obbligo; maggior numero di pezzi; a parità, presa con la dama; maggior numero di dame; dama incontrata per prima; la pedina non prende la dama? Se una differisce, quale e come.
2. **"Old, buggy move generator".** Quale era il difetto del generatore che costruì la vecchia `db7.idx` (v1)? Il database v2 è stato costruito interamente con il generatore corretto?
3. **Fette con un solo colore.** A 9 pezzi 29 fette e a 10 pezzi 14 conservano un solo tratto. È voluto e completo? Nel colore conservato le posizioni con presa (per chi muove o per l'altro) sono escluse come nelle altre fette?
4. **Vettori di `egdb_example.c`.** I valori attesi sono stati ottenuti dal lettore stesso o da un calcolo indipendente?
5. **DLL e sorgente.** Da quale stato del sorgente è stata compilata `egdb64.dll` di Kingsrow Italian 1.19e (23/9/2026)? Conteneva già le correzioni del 14 novembre? (Per i file italiani la correzione di `single_subidx_block` non può scattare, ma vorremmo confermarlo.)
6. **Permesso d'uso dei dati** per una dimostrazione pubblicata (il sorgente ha la licenza Boost; i file del database non hanno una licenza indicata).

## Come riprodurre

Sul PC (WSL), dalla radice della copia di lavoro:

```sh
T='<repo>/third_party'
python3 -I tools/confronto_gilbert/estrai_vettori.py "$T/egdb_8x8" tools/confronto_gilbert/_dati/vettori_gilbert.tsv
python3 -I tools/confronto_gilbert/confronta_tabelle.py "$T/egdb_8x8" "$T/kingsrow_italian/analisi" egdb_raw/src/generated "$T/egdb_intl"
cmake -S tools/confronto_gilbert -B ~/dama-build/gilbert-confronto -G Ninja && cmake --build ~/dama-build/gilbert-confronto
~/dama-build/gilbert-confronto/confronto_gilbert indici
```

Sul cluster (vettori, `.idx1`, colori): `tools/confronto_gilbert/job_gilbert.sh` con `scripts/cluster/sol_job.sh` (riga di lancio in testa al file). `_dati/` è escluso dal repository (`.gitignore`): contiene solo dati derivati.
