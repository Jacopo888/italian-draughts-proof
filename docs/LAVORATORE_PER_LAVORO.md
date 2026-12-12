# Il lavoratore a costo per lavoro: tabella, memoria, costi fissi

Registro del 14 novembre 2026. Misure soltanto sul cluster, con
`scripts/cluster/sol_job.sh`, etichetta `lavoratore`, un job per volta, nodi
con il database completo 2–10 pezzi (`SOL_FULLDB=1`). Codice cambiato:
`solver/` (tabella, uscita del lavoro, `servizio`, strumenti di misura e un
test nuovo) e una riga di `manager/bench/minipilota.py`. Nessuna modifica a
`core/`, `egdb/`, `egdb_raw/`, `verify/`; ogni binario misurato è stato
compilato contro le versioni di quelle cartelle del commit `c2236c1`
(sezione 12), perché altri agenti le stanno cambiando nella copia di lavoro.

## In breve

- **Prima**, con la tabella da 4 GiB del mini-pilota, il 41–72% della CPU di un
  lavoratore era tempo di sistema: l'azzeramento delle pagine della tabella,
  toccata in punti sparsi (con 4 KiB un'espansione costa una pagina nuova; con
  le pagine grandi, usate per i budget lunghi, ogni lavoro azzerava e teneva
  tutti i 4 GiB, anche se si risolveva in 10^4 espansioni).
- **La tabella segue il budget** (`--mib-tabella-max M`, opzione nuova del
  lavoratore, nessuna modifica al gestore): 24 byte per espansione, multipli di
  16 MiB, almeno 16 MiB, al più M. La regola viene da misure di risolti e tempi
  contro la dimensione della tabella a 10^4–10^8 espansioni con le opzioni
  raccomandate (sezione 3): da ~20 byte per espansione in su si risolvono gli
  stessi lavori della tabella da 4 GiB, e più in fretta.
- **Effetto** (sezione 7, prima e dopo mescolati sotto lo stesso carico, tutti
  i certificati `VALIDO`): tempo-slot del lavoratore **×2,1–3,1 più basso fino
  a 10^6**, ×1,4 a 10^7, ×1,14 a 10^8; tempo per risolvere ×3 fino a 10^6,
  ×1,3–1,7 a 10^7, ×1,08 a 10^8; risolti uguali, salvo un lavoro dei 118
  candidati a 10^7 (risolto prima al 64% del budget: lo prende il tentativo
  seguente) e uno in più fra le 72 radici difficili a 10^8. Mediana di un
  lavoro da 10^4: 104 → 43 ms (job 36618), poi 35 ms con il servizio che si
  accorge subito della fine di un figlio (job 36622: 119 → 35 ms).
- **Memoria per lavoratore** (sezione 6): picco anonimo 3,9 → 0,35 GB a 10^6,
  5,7 → 1,7 GB a 10^7, 7,2 → 4,8 GB a 10^8. Gran parte dei «6–9 GB» di prima
  erano pagine del database mappato (cache condivisa) e la tabella. A 10^8 il
  termine maggiore è ora il grafo della chiusura finale (~2 GB, legato a
  `mib_archivio`). Modello: M(B) ≈ T(B) + R(B), con tabelle e resti misurati
  per classe; 112 lavoratori stanno sul nodo fino a budget 10^7 per tutti (~200
  GB), non tutti a 10^8 (~550 GB).
- **Riuso della tabella fra lavori** (sezione 3.5): il servizio presta a ogni
  lavoro breve una tabella da 64 MiB già toccata, con una *generazione* nuova
  invece dell'azzeramento; dimostrato e provato identico a una tabella nuova
  (816 lavori reali e ~70 nel test, file per file). −10% di tempo a 10^4, −2% a
  10^5, nulla oltre.
- **Costo fisso** (sezione 4): l'indice del database del servizio in pagine
  grandi (−10 ms per lavoro, `fork` e uscita), l'impronta dell'eseguibile
  calcolata una volta (−3,6 ms), il servizio che si sveglia alla fine di ogni
  figlio invece che ogni 20 ms (−8 ms). `fsync` (1–2 ms) e
  autoverifica (0,5–2%) misurati e lasciati.
- **Certificati dei figli** (sezione 5): nel lavoratore costano 0,1–2,8% del
  tempo; il loro costo vero è la verifica nel gestore (4 s ciascuno): niente da
  togliere nel lavoratore senza cambiare i fatti del gestore.
- **Mini-pilota** (sezione 8): stessi sei obiettivi chiusi, CPU dei lavoratori
  1 200 → 268 s, picco di memoria del nodo 25,9 → 8,9 GiB.
- **Prove**: `contatori_benchmark` 14/14 identico con le opzioni di sempre;
  suite del risolutore come prima (solo `ablazione_A` nei conteggi ammessi);
  test nuovo `lavoratore`; suite del gestore in tre modi (processo, servizio, come prima) tutta OK.
- Job: **36614**, **36615**, **36618**, **36620**, **36622** (sezione 1).

## 1. Come si misura

**Il regime.** Il gestore lancia i lavori attraverso `dama_solver servizio`:
un processo apre il database 2–10 una volta e fa `fork` per ogni lavoro. Il
banco nuovo `solver/tests/banco_lavoratore.py` fa esattamente questo: tiene
28 lavori in corso (uno per core), legge dal servizio, per ogni figlio, la CPU
utente e di sistema, i fault di pagina e il tempo dal `fork` all'uscita, e
campiona ogni secondo `/proc/<pid>/smaps_rollup` del figlio. Una *prova* è una
configurazione (budget, opzioni della tabella, ambiente, eventualmente un
altro eseguibile); i lavori di tutte le prove di un'esecuzione sono mescolati
in un ordine casuale fisso, così ogni prova gira con lo stesso carico e i tempi
sono confrontabili fra prove. Con `--verifica` ogni certificato va a
`dama_verify cert` con il database 2–10; con `--uguali A=B` due prove devono
dare gli stessi file lavoro per lavoro (esito, certificato senza la riga
`generatore`, certificati dei figli, `figli.txt`, `esito.txt`, contatori di
`statistiche.txt` senza tempi, memoria e dimensione della tabella).

**Le opzioni.** Sempre quelle raccomandate per il pilota
(LABORATORIO_1, sezione 4): `--lab-mobilita entrambi --lab-valutazione
quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048`, più
`--certificati-figli` come li chiede il gestore.

**Le radici.**

| Insieme | Radici | Che cosa rappresenta |
|---|---|---|
| candidati | le 84 posizioni di `manager/bench/candidati.txt` (11–13 pezzi, gioco plausibile), entrambi gli obiettivi: 168 | i nodi del mini-pilota: con queste opzioni a 10^7 espansioni quasi tutte sono decise (118 NON_PERDE, 47 PERDE_INDIZIO), la metà già a 10^4 |
| difficili | le 72 radici dei gruppi `apertura`, `medio`, `vicino` di `solver/tests/lab1_insieme.txt` (aperture, centro partita, posizioni vicine al database), con l'obiettivo della lista | lavori che usano tutto il budget: a 10^8 ne restano IGNOTO 24 |

Le classi di budget sono 10^4, 10^5, 10^6, 10^7, 10^8 espansioni (il gestore
raddoppia il budget a ogni tentativo, B0 · 2^(t−1)).

**Lo strumento delle pagine.** `solver/tools/misura_pagine.cpp` mappa memoria
anonima, la tocca in pagine scelte a caso (come una tabella hash) e misura il
primo tocco e lo smontaggio, con pagine da 4 KiB o da 2 MiB, privata o
condivisa.

**I job.** **36614** (ambiente, pagine, il lavoratore prima, tabelle sui
candidati), **36615** (costo fisso, tabelle sulle radici difficili a
10^6–10^8), **36618** (prima e dopo, uguaglianza del riuso, memoria, suite del
risolutore), **36620** (mini-pilota prima e dopo; la sua parte di test del gestore non è partita:
`run_all.sh` senza permesso di esecuzione nell'archivio), **36622** (lavoratore finale: test rapidi, classi brevi, suite del gestore in tre modi). Il 36613 si è fermato alla compilazione: il `egdb_raw/` della copia di
lavoro, in modifica da parte di un altro agente, non compilava; da lì in poi
tutto è costruito sul commit `c2236c1` (sezione 12). Carico: 36614 e 36615 erano soli
sul nodo (carico iniziale 2–5 su 112 thread; durante i banchi 20–28, cioè i
nostri 28 processi); 36618 e 36620 hanno condiviso cpu05 con un job di un altro utente (carico 23–31): i confronti prima/dopo sono mescolati nello stesso ordine e restano validi, i tempi assoluti sono pessimisti.

## 2. Il lavoratore prima

**Ambiente** (cpu04, cpu05: 2 × Xeon Gold 6238R, 503 GiB, kernel 6.8).
Pagine grandi trasparenti (THP) in modo `madvise` (solo dove il processo le
chiede), `defrag madvise`, **`shmem_enabled never`**: la memoria condivisa
non può avere pagine grandi. `max_ptes_none 511`, `use_zero_page 1`.

**Il costo di toccare memoria nuova** (job 36614, un processo; poi 28 insieme):

| Mappa | Toccata | Pagine | Primo tocco | Per pagina | Smontaggio |
|---|---:|---|---:|---:|---:|
| 4 GiB privata | 16 MiB sparsi | 4 KiB | 0,013 s | 3,1 µs | 0,012 s |
| 4 GiB privata | 1 GiB | 4 KiB | 0,45 s | 1,7 µs | 0,12 s |
| 4 GiB privata | 4 GiB | 4 KiB | 1,76 s | 1,7 µs | 0,53 s |
| 4 GiB privata | **16 MiB sparsi** | **2 MiB** | **0,81 s** (3,5 GiB residenti) | — | 0,01 s |
| 4 GiB privata | 4 GiB | 2 MiB | 0,99 s | 0,47 ms ogni 2 MiB | 0,01 s |
| 1 GiB condivisa | 1 GiB | 4 KiB (THP impossibile) | 0,53 s | 2,0 µs | 0,16 s |
| 1 GiB privata, **28 processi insieme** | 1 GiB | 4 KiB | 0,49 s | | **0,60 s** |
| 1 GiB privata, 28 processi insieme | 1 GiB | 2 MiB | 0,57 s | | 0,05 s |

Azzerare memoria costa ~0,4 ns per byte con pagine da 4 KiB (2,4 GB/s, quasi
tutto nel fault) e ~0,23 ns con pagine da 2 MiB. Con pagine grandi un tocco
sparso azzera l'intera pagina da 2 MiB: toccare 16 MiB a caso in 4 GiB
costa quanto azzerare 3,5 GiB. Con 28 processi lo smontaggio di pagine piccole
diventa 5 volte più lento (contesa nel kernel).

**Il lavoratore prima** (job 36614, binario di `c2236c1`, tabella 4096 MiB come
nel mini-pilota, candidati, somme sui 168 lavori di ogni classe):

| Classe | Tempo-slot (s) | di cui ricerca | fuori dal lavoro | CPU utente | CPU sistema | quota di sistema |
|---|---:|---:|---:|---:|---:|---:|
| 10^4 | 15,1 | 8,8 | 4,7 | 3,8 | 9,6 | **72%** |
| 10^5 | 68,4 | 50,8 | 11,6 | 20,0 | 46,3 | **70%** |
| 10^6 | 240,0 | 178,8 | 31,0 | 90,7 | 146,7 | 62% |
| 10^7 | 394,8 | 339,4 | 31,1 | 232,7 | 158,8 | 41% |

«Fuori dal lavoro» è il tempo dal `fork` all'uscita meno `tempo_totale`:
creazione del processo, file scritti dopo le statistiche, smontaggio. Il tempo
di sistema è quasi tutto la tabella: un lavoro da 10^5 espansioni inserisce
2·10^5 voci in punti casuali di 4 GiB, cioè tocca ~2·10^5 pagine diverse e ne
azzera altrettante (0,8 GB); con il budget ≥ 4·10^6 la tabella è in pagine
grandi fin dall'inizio e ogni lavoro, anche risolto in 10^4 espansioni, azzera
e tiene residenti tutti i 4 GiB (mediana della memoria residente della tabella
a 10^7: 4096 MiB).

## 3. La tabella proporzionata al lavoro

### 3.1 Quante voci servono

Con le opzioni raccomandate un'espansione inserisce in media **1,9–2,5
voci** (`tt_inserimenti` / `espansioni`, su tutte le classi e gli insiemi),
cioè 80–100 byte di tabella per espansione se nulla venisse mai sostituito.
Ma non serve tenere tutto: la sostituzione (RISOLUTORE 5.3) sacrifica prima
le copie d'archivio, poi i terminali ricalcolabili, poi gli aperti con meno
lavoro.

### 3.2 Candidati (job 36614)

Somme sui 168 lavori; «= rif» conta i lavori con esito, espansioni e
certificato identici alla tabella da 4096 MiB dello stesso binario.

| Classe | Tabella | Risolti | = rif | Sost./esp. | Tempo-slot | CPU sistema |
|---|---|---:|---:|---:|---:|---:|
| 10^4 | 4096 | 59 | 168 | 0 | 14,5 | 9,6 |
| | 64 | 59 | 168 | 0 | 10,3 | 5,9 |
| | 16 | 59 | 168 | 0 | **8,1** | 3,8 |
| 10^5 | 4096 | 84 | 168 | 0 | 64,4 | 43,3 |
| | 256 | 84 | 168 | 0 | 35,9 | 18,7 |
| | 64 | 84 | 168 | 0,001 | 24,8 | 9,3 |
| | 16 | 84 | 156 | 0,13 | **21,5** | 6,2 |
| 10^6 | 4096 | 104 | 168 | 0 | 222,3 | 130,2 |
| | 1024 | 104 | 168 | 0 | 137,5 | 56,8 |
| | 256 | 104 | 163 | 0,02 | 101,0 | 26,3 |
| | 64 | 104 | 150 | 0,78 | **91,0** | 16,0 |
| 10^7 | 4096 | 118 | 168 | 0,002 | 369,9 | 131,5 |
| | 2048 | 118 | 153 | 0,015 | 328,6 | 90,5 |
| | 1024 | 118 | 145 | 0,10 | **285,2** | 55,1 |
| | 256 | 115 | 139 | 1,2 | 291,3 | 33,8 |

Tutti i certificati diversi dal riferimento sono `VALIDO` (413 controllati).

### 3.3 Radici difficili (job 36615)

72 radici; «comuni» sono i lavori risolti sia con questa tabella sia con 4096
MiB, e il tempo è `tempo_totale` sommato su di essi; la velocità è quella dei
lavori IGNOTO (che usano tutto il budget).

| Classe | Tabella (byte per espansione del budget) | Risolti | Persi / nuovi rispetto a 4096 | Tempo sui comuni (rispetto a 4096) | Esp./s dei lavori IGNOTO |
|---|---|---:|---|---:|---:|
| 10^6 | 4096 MiB (4295) | 26 | — | 5,6 s | 257 k |
| | 1024 (1074) | 26 | 0 / 0 | ×1,65 più veloce | 490 k |
| | 256 (268) | 26 | 0 / 0 | ×2,39 | 688 k |
| | 64 (67) | 26 | 0 / 0 | ×2,74 | 749 k |
| | 16 (17) | 26 | 0 / 0 | **×3,17** | 944 k |
| 10^7 | 4096 (430) | 33 | — | 65,1 s | 582 k |
| | 2048 (215) | 34 | 0 / 1 | ×1,26 | 638 k |
| | 1024 (107) | 33 | 0 / 0 | ×1,30 | 678 k |
| | 512 (54) | 33 | 0 / 0 | ×1,55 | 709 k |
| | 256 (27) | 33 | 1 / 1 | ×1,39 | 788 k |
| | 128 (13) | 31 | **2** / 0 | ×1,82 | 980 k |
| | 64 (7) | 30 | **3** / 0 | ×1,95 | 1 129 k |
| 10^8 | 4096 (43) | 36 | — | 209 s | 684 k |
| | 2048 (21) | **37** | 0 / 1 | ×1,12 | 807 k |
| | 1024 (11) | 35 | **1** / 0 | ×1,17 | 1 034 k |
| | 512 (5) | 33 | **3** / 0 | ×1,54 | 1 186 k |

Tutti i 150 certificati diversi dal riferimento (e tutti quelli del
riferimento) sono `VALIDO`. Pagine grandi: con 512 MiB a 10^7 (pagine grandi
dall'inizio, politica attuale) contro pagine piccole lo stesso tempo (42,0
contro 43,4 s sui comuni); a 10^6 con 128 MiB pagine grandi dall'inizio
contro piccole uguale (89,3 contro 90,0 s di tempo-slot).

**Lettura.** Una tabella più piccola è **più veloce** per espansione (meno
memoria azzerata, meno mancanze di cache e di TLB) e, finché ha almeno
**~20 byte per espansione del budget** (un quarto delle voci inserite), risolve
gli stessi lavori della tabella da 4 GiB. Sotto i ~13 byte comincia a perderne
(thrashing: 2 sostituzioni per espansione, come in OTTIMIZZAZIONE_RISOLUTORE_3
con 64 MiB a 10^8). Eccezione da tenere presente: sui candidati a 10^7 la
tabella da 256 MiB (27 byte) lascia IGNOTO 3 lavori su 118 che con 4 GiB si
risolvevano fra il 75 e il 77% del budget (sezione 7: è l'effetto «vicino al
limite del budget»).

### 3.4 La regola

`--mib-tabella-max M` (opzione nuova del lavoratore):

> tabella = **24 byte per espansione del budget**, arrotondata per eccesso a
> un multiplo di 16 MiB, almeno 16 MiB, al più M MiB (M se il budget è solo in
> secondi).

| Budget | 10^4–7·10^5 | 10^6 | 2·10^6 | 4·10^6 | 10^7 | 2·10^7 | 5·10^7 | 10^8 | 2·10^8 |
|---|---|---|---|---|---|---|---|---|---|
| Tabella (MiB) | 16 | 32 | 48 | 96 | 240 | 464 | 1152 | 2304 | 4096 con M = 4096 |

24 byte lasciano un margine sopra i ~20 dove le radici difficili non perdono
nulla, senza arrotondamenti a potenze di due che a volte raddoppierebbero la
tabella. La tabella resta fissa per tutto il lavoro (RISOLUTORE 5.5): la si
dimensiona all'avvio dal budget, che il lavoro conosce. Il gestore la passa
come le altre opzioni: `--opzioni-lavoratore "--mib-tabella-max 4096 ..."`;
nessuna modifica al gestore. `configurazione.txt` scrive la dimensione usata e
la regola.

**Perché il risultato è lo stesso quando nulla si perde.** Una voce della
tabella si perde solo per sostituzione o per inserimento fallito (5.3); se un
lavoro con la tabella piccola non ne fa nessuno (`tt_sostituzioni_*` e
`inserimenti_falliti` a zero), ogni ricerca nella tabella trova la stessa voce
che troverebbe in una tabella più grande (il confronto è sulla chiave intera,
l'indice del secchio non conta), quindi la ricerca è la stessa espansione per
espansione e i file sono identici, salvo `tt_capacita` e `tt_byte`. Il test
`lavoratore` lo controlla su ogni lavoro senza perdite; quando ci sono perdite
il lavoro è un altro lavoro deterministico, e il suo certificato va a
`dama_verify`.

### 3.5 Riuso della tabella fra lavori, con una generazione

Con la tabella proporzionata il costo di azzerarla resta per i lavori brevi:
un lavoro da 10^4 espansioni con 16 MiB tocca tutte le 4 096 pagine (2·10^4
inserimenti a caso) e paga ~7 ms di fault su ~45 ms. L'alternativa è non
azzerare: riusare la memoria della tabella del lavoro precedente.

**Come.** Il servizio tiene un *pool* di tabelle: una mappa anonima
**condivisa** da 64 MiB per ogni lavoro in corso, creata alla prima richiesta
che la trova tutta occupata, prestata al figlio al `fork` e restituita quando
il figlio è raccolto (anche se è stato ucciso). Un lavoro la cui tabella sta
in 64 MiB (con la regola: budget fino a ~2,8·10^6) la usa invece di memoria
nuova; le tabelle più grandi restano fresche e private come prima. La memoria
condivisa non ha pagine grandi su questi nodi (`shmem_enabled never`): per
tabelle oltre 64 MiB il riuso perderebbe le pagine grandi e il guadagno
sull'azzeramento sarebbe sotto l'1% del lavoro (sezione 3.3).

**Generazione invece di azzeramento.** Nel formato predefinito della voce
(40 byte, RISOLUTORE 5.2) il byte di stato usa 3 bit per `TTState`; gli altri
5 bit ora portano la *generazione* della tabella. Una tabella nuova (azzerata)
ha generazione 0; una tabella riusata ne prende una nuova (1..31, e quando i 5
bit finirebbero la memoria si azzera una volta e si riparte da 1, cioè un
azzeramento ogni 31 lavori). Una voce è **viva** se la sua generazione è quella
della tabella e il suo stato non è `Empty` (`TT::live`); con la generazione 0
la condizione è esattamente quella di prima, `stato != Empty`.

**Perché un lavoro dà esattamente i file di una tabella nuova.** (1) Chi legge
la tabella ci arriva solo da `find`, `insert` e dalle tre scansioni
(`occupancy_scan`, `locked_count`, `drop_indizi`); tutte considerano una voce
solo se è viva, e ogni maniglia `TTEntry` restituita punta a una voce viva
(o locale). (2) In una tabella riusata, all'inizio del lavoro nessuna voce è
viva (le generazioni precedenti sono tutte diverse da quella nuova, e dopo il
giro dei 5 bit la memoria è zero), cioè lo stato osservabile è quello di una
tabella nuova; `occupied_` parte da 0 come in una tabella nuova. (3)
`insert` sceglie come vittima la prima voce non viva del secchio (in una tabella
nuova: la prima `Empty`), poi la riscrive per intero (`reset`) e le assegna la
generazione corrente: dopo, i suoi campi sono quelli che avrebbe in una tabella
nuova. I campi di una voce non viva non vengono mai letti prima di essere
riscritti. (4) Quindi la sequenza delle voci vive, e tutto ciò che la ricerca
legge, è la stessa con memoria riusata o azzerata: stesse espansioni, stessi
file. Le altre strutture (archivio, PEND, cornici) restano nuove a ogni lavoro,
perché ogni lavoro è ancora un processo figlio nuovo; si riusa solo la memoria
della tabella. Un figlio ucciso a metà scrittura lascia voci di una generazione
che il lavoro seguente non vede.

**Provato** (sezione 8): il test `lavoratore` manda ~70 lavori uno per volta
(ognuno riusa la tabella del precedente, la generazione fa il giro) in ordine
casuale, con tabelle da 16, 32, 64 MiB e dalla regola, e confronta ogni file con
un `risolvi` a tabella nuova; sul cluster 816 lavori reali (168 candidati × 4
classi e 72 radici difficili × 2 classi, database 2–10, in ordine casuale e 28
alla volta) danno file identici con e senza pool (`--uguali`, job 36618).

**Guadagno misurato** (job 36618, stesse tabelle, con e senza pool):

| Classe | Tempo-slot senza → con pool | CPU sistema | Per lavoro (mediana) |
|---|---|---|---|
| 10^4 | 8,1 → 7,3 s (−10%) | 3,1 → 2,0 s | 50 → 43 ms; sistema 20,6 → 10,7 ms; fault minori 9 213 → 1 647 |
| 10^5 | 21,6 → 21,1 s (−2%) | 5,4 → 4,3 s | |
| 10^6, 10^7 | uguale (±1%) | | |

Un guadagno vero solo per i lavori brevi, che però sono molti: con B0 = 10^5
il primo tentativo di ogni nodo è di questa classe. Costo in memoria: 64 MiB
condivisi per lavoro in corso, cioè 1,8 GB per servizio da 28 lavoratori,
contati una volta. Si spegne con `DAMA_SOLVER_SERVIZIO_TABELLE_MIB=0`.

**Le alternative scartate.** Un lavoratore persistente senza `fork` (una
sessione dopo l'altra nello stesso processo) riuserebbe anche archivio e
cornici, ma perderebbe l'isolamento che il gestore ottiene oggi da un processo
per lavoro (PROFILO_CATENA 4.1) e il guadagno sopra dice che oltre la tabella
non c'è altro da prendere. `MAP_POPULATE` sulla tabella fresca azzera tutto in
anticipo: conviene solo se il lavoro la tocca tutta. «Tabella creata nel
figlio» era già il caso: la mappa è sempre stata del figlio.

## 4. Il costo fisso di un lavoro

Job 36615, candidati, somme su 168 lavori a 10^4 (tabella 16 MiB):

| | Tempo-slot | fuori dal lavoro | CPU sistema |
|---|---:|---:|---:|
| prima (`c2236c1`, 4096 MiB) | 14,3 s | 4,4 s | 8,8 s |
| tabella 16 MiB, indice del servizio in pagine piccole | 9,0 s | 4,5 s | 3,7 s |
| tabella 16 MiB, indice in pagine grandi | **7,4 s** | **2,9 s** | **2,8 s** |

- **Indice del database in pagine grandi.** Il servizio tiene ~0,75 GB di
  indice privato del database 2–10 (PROFILO_CATENA 2). Ogni `fork` copia una
  voce di tabella delle pagine per ogni pagina da 4 KiB (~190 000) e ogni
  uscita del figlio le smonta tutte. Il servizio ora sposta in pagine grandi,
  prima del primo `fork`, le sue regioni anonime private grandi e residenti
  quasi per intero (`MADV_COLLAPSE`, stessi indirizzi e stesso contenuto):
  `fork` e uscita trattano una voce ogni 2 MiB. Guadagno: ~10 ms per lavoro
  (−36% di tempo «fuori dal lavoro», −18% di tempo-slot a 10^4). Nessuna
  memoria in più (solo regioni residenti al 90% almeno). Si spegne con
  `DAMA_SOLVER_SERVIZIO_PAGINE_GRANDI=0`.
- **Il servizio si accorgeva tardi della fine di un lavoro.** Il ciclo del
  servizio guardava i figli finiti solo allo scadere di un `poll` da 20 ms:
  in media 10 ms in più per lavoro, sul percorso critico del gestore. Ora un
  gestore di `SIGCHLD` scrive un byte su una pipe che il `poll` ascolta: il
  servizio risponde `fine` appena il figlio esce. Job 36622 (stesso ordine
  casuale, stesso carico): mediana di un lavoro da 10^4 42,8 → 35,2 ms (tempo
  «fuori dal lavoro» 16,8 → 8,9 ms), da 10^5 55,5 → 49,3 ms; tempo-slot
  −21% a 10^4, −8% a 10^5. Il figlio rimette `SIGCHLD` al comportamento di
  base e chiude la pipe.
- **Impronta dell'eseguibile.** Ogni figlio calcolava lo SHA-256 del proprio
  eseguibile (per `configurazione.txt` e la riga `generatore` dei
  certificati); ora lo calcola il servizio una volta prima di aprire le
  richieste e i figli lo ereditano: −3,6 ms per lavoro (tempo «fuori» a 10^4
  da 4,7 a 4,1 s su 168 lavori nel job 36614, stesso binario e stessa tabella
  a parte questo). Il file è lo stesso per tutta la vita del servizio
  (`/proc/self/exe` del figlio è quello del padre).
- **`fsync` dei file del lavoro** (`tempo_fsync`, nuovo): 1,2–2,2 ms per
  lavoro su disco locale (~6–10 file). Meno dell'1% del tempo-slot anche a
  10^4: non toccato (RISOLUTORE 2.8 chiede la sincronizzazione di ogni file).
- **Autoverifica** (`tempo_autoverifica`): 0,5–1,8% del tempo-slot a seconda
  della classe; resta (6.8).
- **Pagine grandi per le tabelle piccole**: a 10^4 e 10^5 con 16 e 64 MiB,
  pagine grandi dall'inizio contro piccole: ±4%, nel rumore. La politica
  attuale (pagine grandi dall'inizio solo con budget ≥ 4·10^6, cioè tabelle
  da 96 MiB in su con la regola) resta.

## 5. I certificati dei figli

Misurati per la prima volta separatamente (`tempo_figli`: estrazione,
scrittura con `fsync`, rilettura e autoverifica di ogni certificato di un
figlio):

| Insieme, classe | Quota del tempo-slot del lavoro |
|---|---:|
| candidati, 10^4–10^7 (job 36614, tabella 4096) | 0,6–1,5% |
| candidati, 10^5–10^7 con tabelle piccole | 1,9–2,8% |
| difficili, 10^6–10^8 (job 36615) | 0,1–0,5% |

Nel lavoratore costano poco: il 6% di «resto interno» del PROFILO_CATENA era
soprattutto la chiusura finale. Il loro costo vero è fuori dal lavoratore:
**ogni certificato di un figlio che il gestore controlla costa ~4 s di
`dama_verify`** (apertura del database) e occupa metà dei byte della
cartella `lavori/`. Questo il gestore lo evita già con `--figli grafo`
(controlla solo i figli che sono nodi del grafo superiore) e la proposta 9.1
di PROFILO_CATENA (verificatore in modo servizio) lo toglie quasi tutto.
Dal lato del lavoratore non c'è niente di misurabile da togliere senza
cambiare i fatti del gestore: un figlio che il lavoro non certifica oggi non
diventa un fatto se il suo nodo entra nel grafo più tardi (divisione), e i
piani cambierebbero. Proposta per il gestore (non fatta qui, sezione 11): non
copiare né tenere `figli/` dei lavori risolti il cui nodo non verrà diviso.

## 6. Memoria per lavoratore e per nodo

**Che cosa si conta.** Il campione di `smaps_rollup` di ogni figlio separa la
memoria **anonima** (`Pss_Anon`: tabella, archivio, PEND, cornici, grafo
della chiusura, pagine copiate dal servizio) da quella **dei file**
(`Pss_File`: le pagine del database mappato lette dal lavoro). Le seconde sono
cache del sistema, condivise da tutti i processi del nodo e recuperabili: non
sono memoria del lavoratore. I «6–9 GB per lavoratore» di PROFILO_CATENA erano
in parte queste (`Private_Clean` del database toccato da un solo figlio, che
nel PSS conta come privato) e la memoria residente ereditata dal servizio
(`ru_maxrss` di un figlio parte da quella del padre).

**Misure** (job 36618, lavori più lunghi di 3 s, picchi per lavoro, MiB):

| Classe | Insieme | Anonima prima: massimo | Anonima dopo: mediana / p90 / massimo | di cui tabella | resto dopo: p90 / massimo | File: p90 / massimo |
|---|---|---:|---:|---:|---:|---:|
| 10^6 | difficili | 3 889 | — / — / 345 | 32 | — / 313 | — / 284 |
| 10^7 | difficili | 5 686 | 1 271 / 1 562 / 1 664 | 240 | 1 322 / 1 424 | 1 210 / 3 905 |
| 10^7 | candidati | 5 583 | 516 / 1 391 / 1 638 | 240 | 1 151 / 1 398 | 1 453 / 2 301 |
| 10^8 | difficili | 7 198 | 3 630 / 4 511 / 4 810 | 2 304 | 2 205 / 2 504 | 3 804 / 5 252 |

I lavori fino a 10^5 finiscono fra un campione e l'altro: tabella 16 MiB,
archivio sotto 1 MiB.

**Dove va il resto.** Oltre alla tabella, a 10^8: archivio (la mappa
dell'archivio è di 130–520 MiB: 65 byte per posto, carico fra 3/8 e 3/4, più
la copia transitoria di quando raddoppia) e soprattutto la **chiusura finale**
(4.3.3) dei lavori IGNOTO, che costruisce il grafo esplicito fino a
`max_nodi_chiusura` nodi, per difetto `mib_archivio`·2^20/256 = 8,4 milioni con
2048 MiB (~150–250 byte per nodo fra nodo, indice e successori: fino a ~2 GB).
Il resto è lo stesso prima e dopo (mediana 1,9 GB a 10^8 nei due casi): la
tabella era la parte che dipendeva dalla configurazione. PEND resta sotto 0,1
MiB, le cornici pochi MiB.

**Il modello.** Per un lavoratore con budget B, in GB:

> M(B) ≈ T(B) + R(B), con T(B) = la tabella della regola (0,016 fino a 7·10^5,
> 0,24 a 10^7, 2,3 a 10^8) e R(B) il resto: ≤ 0,35 fino a 10^6, ≤ 1,4 a 10^7,
> ≤ 2,5 a 10^8 (massimi misurati), con il limite strutturale R ≤ ~2,2·`mib_archivio`
> (archivio fino a ~1,07× più il grafo della chiusura fino a ~1×).

Lo stesso servizio aggiunge, una volta: ~0,75 GB di indice del database 2–10
(condiviso in copia su scrittura da tutti i figli, ora in pagine grandi) e il
pool di tabelle, 64 MiB per lavoro in corso (1,8 GB con 28). Il verificatore
oggi costa ~0,4 GB per controllo in corso (PROFILO_CATENA 6). La cache delle
pagine del database è condivisa e si recupera: un lavoro da 10^8 ne tocca fino a
5 GB, ma il totale sul nodo è limitato dalla dimensione dei file letti.

**Il nodo** (503 GiB, piano: 4 job × 28 lavoratori = 112):

| Classe di tutti i 112 lavoratori | Prima (massimo per lavoratore) | Dopo | Totale dopo + 4 servizi (4 × 2,6 GB) |
|---|---:|---:|---:|
| ≤ 10^6 | 3,9 GB → 437 GB | 0,35 GB | 50 GB |
| 10^7 | 5,7 GB → 638 GB | 1,7 GB | 200 GB |
| 10^8 | 7,2 GB → 806 GB | 4,8 GB | 548 GB |

Prima, 112 lavoratori non stavano nel nodo già con lavori da 10^6 alla
tabella da 4 GiB; dopo stanno fino a 10^7 con largo margine. Con lavori tutti da
10^8 non stanno ancora: il termine che domina è il grafo della chiusura finale
(~2 GB), legato a `mib_archivio`. Per la regola d'ammissione del gestore:
lanciare un lavoro solo se la somma degli M(B) dei lavori in corso, più i
servizi e le verifiche, resta sotto ~460 GB; oppure, per i budget da 10^8 in
su, `--max-nodi-chiusura` esplicito (proposta, sezione 13: non misurato).

## 7. Prima e dopo

Job 36618 (cpu05; carico durante i banchi 23–31, cioè i nostri 28 processi
più un job di un altro utente avviato prima). **Prima**: binario di `c2236c1`,
`--mib-tabella 4096`, servizio di allora. **Dopo**: `--mib-tabella-max 4096`,
pool di tabelle, indice in pagine grandi, impronta calcolata una volta. Le due
configurazioni sono mescolate nello stesso ordine casuale. Ogni certificato
`prima` e ogni certificato `dopo` diverso da quello `prima` è stato controllato
da `dama_verify cert` con il database 2–10: tutti `VALIDO` (Tabella: risolti
prima → dopo; tempo-slot e CPU sommati su tutti i lavori della classe; «tempo
per risolvere» = `tempo_totale` sommato sui lavori risolti da entrambi).

| Insieme, classe | Risolti | Tempo-slot | CPU (di cui sistema) | Tempo per risolvere | Memoria anonima massima |
|---|---|---|---|---|---|
| candidati, 10^4 | 59 → 59 | 15,4 → 7,3 s (**×2,1**) | 13,4 (9,4) → 4,8 (2,0) s | ×2,1 | — |
| candidati, 10^5 | 84 → 84 | 65,9 → 21,1 s (**×3,1**) | 64,0 (43,6) → 18,7 (4,3) s | ×3,2 | 0,66 → < 0,1 GB |
| candidati, 10^6 | 104 → 104 | 223,1 → 85,1 s (**×2,6**) | 220,4 (129,3) → 82,6 (10,0) s | ×3,0 | 4,0 → 0,33 GB |
| candidati, 10^7 | 118 → **117** | 381,1 → 270,2 s (×1,41) | 377,9 (136,7) → 267,4 (26,8) s | ×1,29 | 5,6 → 1,6 GB |
| difficili, 10^6 | 26 → 26 | 218,9 → 85,4 s (**×2,6**) | 217,5 (124,2) → 84,4 (9,7) s | ×3,6 | 3,9 → 0,35 GB |
| difficili, 10^7 | 33 → 33 | 785,4 → 560,3 s (×1,40) | 781,9 (174,5) → 558,9 (47,6) s | ×1,69 | 5,7 → 1,7 GB |
| difficili, 10^8 | 36 → **37** | 4 473 → 3 936 s (×1,14) | 4 466 (322) → 3 930 (210) s | ×1,08 | 7,2 → 4,8 GB |

Per lavoro a 10^4 (mediane): 104 → 43 ms; tempo di sistema 64 → 11 ms. Con
il risveglio immediato del servizio (sezione 4, job 36622) 119 → 35 ms, e a
10^5 149 → 49 ms (stessi lavori, prima e dopo mescolati).

**Il lavoro perso e quello guadagnato.** Candidati a 10^7: p069 B, che prima si
risolveva con 6,4 M espansioni su 10 M, dopo finisce IGNOTO per budget; con la
tabella da 256 MiB del job 36614 succedeva a tre lavori risolti fra 7,5 e 7,7 M.
Sono lavori risolti vicino al limite del budget: la tabella piccola costa qualche
riespansione in più. Nel gestore il tentativo seguente ha il budget doppio (e la
tabella doppia) e li risolve; il costo è un tentativo in più per circa l'1% dei
lavori di quella classe, contro il 30–40% di tempo in meno su tutti. Difficili a
10^8: M06W, IGNOTO prima, si risolve dopo con 92 M espansioni. Con 24 byte per
espansione nessuna delle classi perde lavori sulle radici difficili.

**Il guadagno sta dove il tempo di sistema era la tabella**: fino a 10^6 il
lavoratore costa da 2 a 3 volte meno, a 10^7 il 30–40% meno, a 10^8 il 10–14%
meno, e la memoria per lavoratore scende da 4–7 GB a 0,3–4,8 GB a seconda della
classe.

## 8. Prove

**Test nuovo `lavoratore`** (`solver/tests/test_lavoratore.py`, in CTest): (1)
la regola: per 12 budget e 5 tetti `configurazione.txt` dà la dimensione
ricalcolata dal test con le costanti che il file dichiara, la tabella non
supera quella dimensione, e `--mib-tabella-max` è rifiutata insieme a
`--mib-tabella`, a `--voci-tabella` o con 0; (2) ogni lavoro con la tabella
della regola che non ha perso voci dà gli stessi file della tabella da 1 GiB, e
ogni certificato dei due va a `dama_verify`; (3) `servizio` = `risolvi`, file
per file, comprese le righe `eseguibile` e `generatore`; (4) il riuso della
tabella (sezione 3.5): ~70 lavori uno per volta in ordine casuale, file uguali a
quelli di una tabella nuova, almeno 40 con la tabella del pool, la generazione fa
il giro. Posizioni senza database e, con `DAMA_EGDB_DIR`, quelle con il 2–8 in
ablazione.

**Sul cluster:**

| Prova | Job | Esito |
|---|---|---|
| `contatori_benchmark` (opzioni di sempre: 14 lavori, contatori e certificati identici al riferimento) | 36615, 36618, 36622 | 14/14 uguali, ogni volta |
| `lavoratore` | 36618, 36622 | OK (36615 aveva trovato un errore del test: i lavori in ablazione mandati a un servizio aperto senza `--ablazione`; corretto) |
| suite completa del risolutore (14 test, `ctest -j6`) | 36618 | 13/14; fallisce solo `ablazione_A`, negli strati k = 5 PERDE sotto il tetto di 60 s, con 16/20, 13/20, 13/20 e 229/229 risolti: gli stessi conteggi ammessi |
| riuso = tabella nuova su lavori reali (`--uguali`) | 36618 | 816 lavori, 0 diversi |
| tutti i certificati `prima` e quelli `dopo` diversi (`dama_verify cert`, database 2–10) | 36614, 36615, 36618 | tutti `VALIDO` (413 + 150 + 2 × 51 + …; nessun rifiuto in nessun job) |
| suite del gestore (`manager/tests/run_all.sh` del commit, lavoratore finale) | 36622 | modo normale 5/5 OK (grafi, reali, iniezioni, invarianti, interruzioni); `--esecutore servizio` 4/4 OK (senza `iniezioni`, il cui lavoratore finto non ha `servizio`); `--verifica seriale --figli tutti` 5/5 OK |
| lavoratore finale = job 36618 (`--uguali`, 336 lavori) | 36622 | certificati senza `generatore`, certificati dei figli, espansioni identici; differiscono solo i file che contengono l'impronta dell'eseguibile (`figli.txt`, `esito.txt`, `certificato_impronta`) |

**Il mini-pilota, da capo a fondo** (job 36620, `manager/bench/minipilota.txt`,
sei obiettivi, `--esecutore servizio`, 28 slot; nodo con un altro job: carico
23–28 durante «prima», 17–26 durante «dopo»). «Prima»: lavoratore di
`c2236c1` con 4 GiB; «dopo»: questo lavoratore con `--mib-tabella-max 4096`
(a B0 = 10^5 la tabella è di 16 MiB). Il gestore è quello del commit.

| | prima | dopo |
|---|---:|---:|
| obiettivi chiusi (certificato della radice controllato per intero) | 6/6 NON_PERDE | 6/6 NON_PERDE |
| tempo reale m1 / m2 / m3 / m4 / s1 / s2 | 124 / 76 / 55 / 23 / 13 / 33 s | 92 / 63 / 52 / 25 / 12 / 31 s |
| lavori (somma) | 1 282 | 1 357 |
| tempo-slot dei lavori | 1 253 s | **291 s** |
| CPU dei lavori (quota di sistema) | 1 200 s (75%) | **268 s (18%)** |
| fuori dal lavoro | 320 s | 33 s |
| CPU delle verifiche | 2 497 s | 2 344 s |
| picco PSS dell'albero del gestore | 25,9 GiB | **8,9 GiB** |

Le tabelle più piccole cambiano alcuni risultati dei lavori (a 10^5 la tabella da
16 MiB sostituisce), quindi i piani non sono gli stessi (m3: 199 lavori contro
145); il certificato della radice cambia ma è controllato per intero dal
gestore. Il lavoratore costa ora **4,5 volte meno CPU** e un terzo della memoria;
il tempo reale cambia molto meno (da −26% a +9% per obiettivo, con carico diverso) perché ora domina il verificatore (876% della
CPU dei lavori) e gli slot liberi fra le onde (64%): PROFILO_CATENA 9, voci 1 e 4.

## 9. Configurazione raccomandata del lavoratore per il pilota

- **Esecuzione**: `dama_gestore esegui --esecutore servizio` (fork server, col
  pool di tabelle e l'indice in pagine grandi, entrambi attivi per difetto).
- **Opzioni del lavoratore** (`crea --opzioni-lavoratore`):
  `--mib-tabella-max 4096 --lab-mobilita entrambi --lab-valutazione quiete
  --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048`. La tabella
  segue il budget (24 byte per espansione: 16 MiB fino a 7·10^5, 240 MiB a
  10^7, 2,3 GiB a 10^8); 4096 è il tetto per i budget da 1,8·10^8 in su.
- **Pagine grandi**: nessuna impostazione; restano dall'inizio per i budget da
  4·10^6 (tabelle da 96 MiB in su), mai per i più brevi;
  `DAMA_SOLVER_PAGINE_GRANDI` non va impostata.
- **Archivio**: 2048 MiB come raccomanda LABORATORIO_1; qui la mappa
  dell'archivio non ha superato 520 MiB a 10^8, ma `mib_archivio` fissa anche
  il limite del grafo della chiusura finale, che domina la memoria a 10^8
  (sezione 6).
- **Quanti lavoratori**: con il modello della sezione 6. 4 × 28 = 112
  lavoratori stanno sul nodo fino a budget di ~10^7 per tutti (≤ 1,7 GB
  ciascuno); con molti lavori da 10^8 (fino a 4,8 GB) la somma va tenuta sotto
  ~460 GB: circa 90 lavoratori da 10^8 insieme, oppure meno job.
- **B0**: PROFILO_CATENA 8 consiglia B0 ≥ 10^6; con il lavoratore di ora un
  lavoro da 10^5 costa ~50 ms invece di ~150 (mediana), e uno da 10^4 35 ms
  invece di ~110: i lavori brevi pesano meno, ma il costo vero di un lavoro breve
  resta nel gestore (una verifica da 4 s a certificato, finché `dama_verify`
  apre il database a ogni chiamata).

## 10. Che cosa è cambiato

| File | Che cosa |
|---|---|
| `solver/src/search.hpp` | `Config::mib_tabella_max`; `table_mib_for_budget` (la regola, 3.4); `Archive::allocated_bytes` |
| `solver/src/main.cpp` | `--mib-tabella-max`; in `servizio`: impronta dell'eseguibile prima dei `fork`, indice in pagine grandi (`collapse_resident_anonymous`), pool di tabelle riusate, risveglio con `SIGCHLD` (pipe), tre campi in più nella riga `fine` |
| `solver/src/tt.hpp`, `tt.cpp` | generazione nel byte di stato (formato predefinito), `TT::live`, memoria prestata (`TTStorage`, `tt_set_storage`), `resident_bytes` |
| `solver/src/output.cpp` | contatori nuovi; riga `mib_tabella_max` in `configurazione.txt` solo con l'opzione |
| `solver/src/stats.hpp` | `tempo_figli`, `tempo_fsync`, `tempo_cpu_utente`, `tempo_cpu_sistema`, `memoria_tabella_residente`, `memoria_archivio_allocata`, `memoria_tabella_condivisa` |
| `solver/src/common.*` | `fsync_micros` |
| `solver/tests/test_lavoratore.py`, `CMakeLists.txt` | test nuovo `lavoratore` (sezione 8) |
| `solver/tests/banco_lavoratore.py`, `solver/tools/misura_pagine.cpp` | strumenti di misura |
| `solver/cluster_jobs/lav_0*.sh`, `lav_solo_lavoratore.sh`, `lavoratore_base.tar` | job del cluster e costruzione su `c2236c1` (sezione 12) |
| `solver/README.md` | sezione «Worker per job» |
| `manager/bench/minipilota.py` | una riga: `--mib-tabella 0` non passa l'opzione della tabella (per usare `--mib-tabella-max` in `--opzioni-lavoratore`) |

Con le opzioni di sempre (nessun `--mib-tabella-max`, tabella fresca) la
ricerca è quella di prima: `contatori_benchmark` 14/14 identico (sezione 8).

## 11. Proposte

**Per la specifica (`docs/RISOLUTORE.md`)**, nessuna applicata:

1. 2.4 e 5.5: `mib_tabella` può essere derivato dal budget
   (`--mib-tabella-max M`: 24 byte per espansione, multipli di 16 MiB, almeno
   16, al più M); la tabella resta fissa per il lavoro. Valore consigliato per
   la campagna nella sezione 9.
2. 5.2: il byte di stato porta nei bit 3–7 una generazione (0 in una tabella
   nuova); una voce di un'altra generazione è libera. 5.5: «allocati
   all'avvio» diventa «allocati, o riusati con una generazione nuova,
   all'avvio». 2.1 non cambia: ogni lavoro ha la sua sessione; si riusa solo
   la memoria.
3. 9.3–9.4: i contatori nuovi (`tempo_figli`, `tempo_fsync`,
   `tempo_cpu_*`, `memoria_tabella_residente`, `memoria_archivio_allocata`,
   `memoria_tabella_condivisa`).
4. `memoria_dichiarata` (2.4): oggi somma la tabella, `mib_archivio` e i
   pendenti; il modello della sezione 6 dice quanto si usa davvero.
5. Il sottocomando `servizio` (PROFILO_CATENA 4.1) non è nella specifica: va
   descritto in 2.8 con il protocollo, il pool di tabelle e le pagine grandi
   dell'indice.

**Per il gestore** (non fatte qui; un altro agente ci lavora): con
`--figli grafo` non copiare e potare `figli/` dei lavori risolti (sezione 5);
usare il modello di memoria (sezione 6) per scegliere quanti lavoratori per
nodo; passare `--mib-tabella-max` in `--opzioni-lavoratore`.


## 12. Come riprodurre

I binari si costruiscono sul commit `c2236c1`: l'archivio
`solver/cluster_jobs/lavoratore_base.tar` (3,7 MB, non lasciato nella copia di
lavoro) contiene `solver core egdb egdb_raw verify ref corpus manager
docs/REGOLE.md` di quel commit e si rigenera prima dei job con

```sh
git archive --format=tar -o solver/cluster_jobs/lavoratore_base.tar c2236c1 \
    solver core egdb egdb_raw verify ref corpus manager docs/REGOLE.md
```

Sopra quell'albero va il `solver/` della copia di lavoro;
`lav_solo_lavoratore.sh` ne toglie le righe di un altro lavoro in corso
(l'apertura del database con `--indice-db`, che richiede le sue modifiche a
`egdb/`). I job 1 e 2 sono stati eseguiti con il codice di allora (la regola
era ancora in prova: le tabelle vi sono date esplicitamente con
`--mib-tabella`, quindi i loro numeri non dipendono dalla regola).

```sh
W="/c/Program Files/Git/usr/bin/bash.exe"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 110 190 solver/cluster_jobs/lav_01_misure.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 115 190 solver/cluster_jobs/lav_02_tabelle.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 118 190 solver/cluster_jobs/lav_03_finale.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 118 190 solver/cluster_jobs/lav_04_gestore.sh solver manager scripts
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh lavoratore 28 118 190 solver/cluster_jobs/lav_05_servizio.sh solver manager scripts
```

`lav_02`–`lav_05` usano i binari lasciati in `$BUILD/bin` dai job precedenti
(`lav-verify`, `lav-solver-base`, `lav-solver-3`, `lav-egdb_tool`).

I riassunti si rigenerano dai TSV riportati in `_cluster/lavoratore/<job>/`:

```sh
python3 -I -B solver/tests/banco_lavoratore.py --riassunto _cluster/lavoratore/<job>/<file>.tsv --riferimento _prima \
    [--uguali e5_dopo=e5_dopoNP ...]
```

Un banco a mano, su un nodo riservato:

```sh
python3 -I -B solver/tests/banco_lavoratore.py --solver <dama_solver> --verify <dama_verify> --db <2-10> \
    --lista manager/bench/candidati.txt --obiettivi W,B --opzioni "<opzioni raccomandate>" \
    --prova "prima|1e5|--mib-tabella 4096|SOLVER=<vecchio dama_solver>" --prova "dopo|1e5|--mib-tabella-max 4096|" \
    --paralleli 28 --tmp <disco locale> --tsv out.tsv --memoria --verifica --riferimento prima
```

## 13. Problemi aperti

- **La chiusura finale a 10^8.** Il grafo esplicito della chiusura finale dei
  lavori IGNOTO arriva a ~2 GB (limite derivato da `mib_archivio`) ed è ora il
  termine più grande della memoria a 10^8. Un `--max-nodi-chiusura` esplicito
  (per esempio 4·10^6 nodi, ~1 GB) lo dimezzerebbe; non è misurato quanto
  spesso la chiusura finale risolva la radice con un limite più basso.
- **Lavori risolti vicino al limite del budget** (sezione 7): con la regola
  ~1% dei lavori dei candidati a 10^7 passa al tentativo successivo. Se il
  pilota mostra di più, 32 byte per espansione invece di 24.
- **Insiemi.** I candidati sono facili con le opzioni raccomandate e il
  database 2–10 (a 10^7 quasi tutti decisi); le radici difficili sono 72. La
  regola è misurata a 10^6, 10^7, 10^8; budget da 10^9 in su (pilota)
  danno tabelle al tetto M e non sono misurati.
- **Memoria campionata ogni secondo**: i picchi dei lavori più brevi di un
  secondo non sono visti (sono piccoli: tabella da 16 MiB). Il picco
  transitorio di quando la mappa dell'archivio raddoppia (vecchia + nuova)
  può cadere fra due campioni.
- **Il pool di tabelle** è dimensionato a 64 MiB per lavoro in corso; con molti
  lavori in corso e pochi brevi è memoria condivisa ferma (1,8 GB per servizio
  da 28). Si può ridurre con `DAMA_SOLVER_SERVIZIO_TABELLE_MIB`.
- **Il file `main.cpp` contiene anche il lavoro di un altro agente** (le righe
  di `--indice-db`, docs/APERTURA_DATABASE.md, in corso): i binari di questo
  documento ne sono privi (`lav_solo_lavoratore.sh`); quando entrambi i lavori
  saranno accettati vanno compilati insieme e ripassati i test `lavoratore` e
  `contatori_benchmark`.
- **Le verifiche dei certificati** (4 s ciascuna, apertura del database) restano
  il costo maggiore per lavoro breve nella catena (PROFILO_CATENA 9.1): fuori
  dal lavoratore.
