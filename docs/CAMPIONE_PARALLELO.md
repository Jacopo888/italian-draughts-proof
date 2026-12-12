# Campione largo: le uscite dure come lavori paralleli unici

Registro del lavoro «campione parallelo» (copia `dama-campione`, ramo `opus/campione-par`, 18
novembre 2026). Finora il lavoratore parallelo (`dama_solver_par`, più core dentro lo stesso
lavoro, tabella condivisa; `docs/INDAGINE_PAVIMENTO_PARALLELA.md`) è stato misurato su 5 uscite.
Qui corre sulle **50 uscite della coda del pilota** (`USCITE_DAL_LIBRO.md` §11, ramo `libro/uscite`):
42 uscite dure del Nero dei due scheletri (C attuale, N a costo minimo) più 8 uscite ferme o aperte
delle prove 1 e 2. È una misura, non la campagna.

## 1. Che cosa si misura e come

**Coda**: `pilota_nuovo.txt` della copia `dama-uscite` (sha256
`69a1eb063361bbd70b03f8365cd67c8b96bf82453193f785f4fcd601744aa440`), copiata in
`tools/camp/_carico/coda.txt` (dati derivati dal libro, fuori da git), stesso ordine.

**Configurazione di campagna** (decisa dal coordinatore e dall'utente):

| | giro 1 | giro 2 |
|---|---|---|
| uscite | tutte e 50 | quelle non chiuse al giro 1 (`IGNOTO`) |
| core per uscita | 14 (due uscite insieme in un lavoro da 28 core, una per socket) | 28, una alla volta |
| tabella | 24 GiB | 48 GiB |
| archivio | 24 GiB | 48 GiB |
| tetto di ricerca dichiarato | 20 minuti (`--max-secondi 1200`, totali 1 800) | 60 minuti (`--max-secondi 3600`, totali 4 500) |

Opzioni del lavoratore: quelle dei lavori interi dell'indagine (`--lab-mobilita entrambi --lab-valutazione
quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --lab-pezzi 3/2 --lab-pezzi-dn 3/2 --sample-period 65536
--chiusura-finale no`, niente certificati dei figli, `--resoconto leggero`), più `--indice-db` (immagine
dell'indice del database nello scratch del nodo, costruita dal primo processo). Modo `indizi`.

Memoria del giro 1: due processi con tabella da 24 GiB e archivio fino a 24 GiB ciascuno, più le
pagine del database (circa 20 GB, condivise). Con il transitorio alla fusione (§10.1 dell'indagine:
fino a +29 GB per ~40 s) il caso peggiore è sui 165–180 GB, dentro i 200 GB del lavoro. Un archivio
pieno ferma l'uscita con `archivio_pieno`: passa al giro 2.

**Regola di campagna, provata qui**: un'uscita è finita per la sua corsia quando compare `esito.txt`;
da quel momento la corsia lancia l'uscita successiva e il certificato viene controllato dal
verificatore non modificato (`dama_verify cert … --memoria 4096`) in sottofondo. Una chiusura conta
solo se il verificatore risponde `VALIDO`. Un certificato rifiutato si conserva
(`$BUILD/camp/rifiutati/`) e si segnala subito, come ogni `PERDE` o `PERDE_INDIZIO`.

**Per ogni uscita**: esito, verificato sì/no, secondi di parete (fino a `esito.txt`), core-secondi
occupati (core della corsia × parete) e CPU consumata (rusage), espansioni, memoria di picco, tempo
della squadra e del tratto dopo la squadra, dimensione del certificato; per le non chiuse le prime
righe di `figli.txt` (numeri della radice). Registro persistente (`$BUILD/camp/registro_<nome>.jsonl`):
un'uscita già registrata non si rifà se il lavoro riparte.

Strumenti: `tools/camp/campione.py` (il giro), `tools/camp/camp.sh` (il lavoro del cluster: compila
`dama_solver_par` e `dama_verify` di questo albero, li riusa finché i sorgenti non cambiano).
Provati in locale con un risolutore e un verificatore finti (due corsie, giro 2, ripresa senza rifare).

## 2. Prova della catena su due uscite brevi (lavoro 37171)

cpu04 vuoto (carico 0,13), 18 novembre 22:47. Tetti ridotti per provare anche il giro 2: giro 1 a 30 s,
giro 2 a 300 s. Compilazione dei due binari in ~20 s.

| uscita | giro | esito | parete (s) | processo (s) | CPU (core-s) | espansioni | picco RSS | dopo la squadra (s) | certificato | verifica |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| GNB_19_20_033 | 1 (14 core) | NON_PERDE | 14 | 17 | 135 | 1,9·10⁷ | 34 GB | 4,3 | 25 MB | `VALIDO`, 4,4 s |
| SAB_19_20_120 | 1 (14 core) | IGNOTO (tetto di 30 s) | 34 | 37 | 407 | 1,0·10⁸ | 32 GB | 4,0 | – | – |
| SAB_19_20_120 | 2 (28 core) | NON_PERDE | 72 | 78 | 1 558 | 2,4·10⁸ | 68 GB | 9,7 | 68 MB | `VALIDO`, 8,5 s |

La catena funziona: due corsie su socket diversi, la corsia libera appena compare `esito.txt` (il
processo esce 3–6 s dopo), verifica in sottofondo, giro 2 per la non chiusa, registro scritto. Per
le non chiuse `figli.txt` dà i numeri della radice (qui pn 41, dn 41 a 30 s).

## 3. Il primo giro lungo (lavoro 37172): annullato, i risultati non valgono

37172 (cpu04, 18 novembre 22:53) non ha rispettato le due corsie: tutte le 50 uscite sono partite in
36 minuti, con fino a decine di processi del risolutore vivi insieme e il carico del nodo salito a
~300 su un lavoro da 28 core; il coordinatore lo ha fermato. Causa: in `run_one` la corsia veniva
liberata **due volte** per uscita, all'apparire di `esito.txt` e di nuovo all'uscita del processo;
la seconda liberazione cadeva quando la corsia aveva già ripreso un'altra uscita, che così ne lanciava
una terza, e così via. I suoi esiti (uscite lente, `IGNOTO` con poche espansioni, processi uccisi con
memoria 0) vengono dal sovraccarico, non dalle uscite: **nessun dato di 37172 entra nelle tabelle**.

Correzioni (`tools/camp/campione.py`): la corsia si libera **in un solo punto, all'uscita del processo**
(la parete fino a `esito.txt` si registra lo stesso; il processo esce 3–6 s dopo); un tetto duro
conta i processi del risolutore non ancora raccolti (mai più delle corsie) e la memoria ammessa
(tabella + archivio + 30 GiB di margine per processo, al più 185 000 MiB); una guardia ferma il giro
se i processi vivi superano le corsie o se il carico del nodo supera 2 × i core del lavoro; all'avvio
il registro scrive i core di ogni corsia (disgiunti, controllati) e l'affinità letta dal processo
del risolutore (`Cpus_allowed_list`), e ogni uscita registra inizio e fine: a fine giro si scrive la
sovrapposizione massima, che deve essere al più il numero delle corsie.

**Prova delle correzioni su 6 uscite con 2 corsie (lavoro 37180, cpu04, tetti di 120 s ai due giri)**:
le due corsie sono i core fisici pari 0–26 (socket 0) e dispari 1–27 (socket 1), disgiunte; il
processo del risolutore ha esattamente quei 14 core (`Cpus_allowed_list`), e al giro 2 i 28 core del
socket 0; mai più di 2 processi vivi (sovrapposizione massima 2 al giro 1, 1 al giro 2); 6 chiusure
`VALIDO` dal verificatore fra i due giri. Il lavoro vede tutte le 112 cpu del nodo: le corsie si
limitano da sole ai 28 core scelti. Le velocità di questa prova **non valgono come misura**: il nodo
usciva da 37172 (carico medio a 5 minuti 116 all'avvio) e le prime corse hanno usato 1,6–8 core su 14
(GNB_19_20_033: 125 s senza chiudere, contro 14 s in 37171), segno di pagine del database da rileggere
dopo la pressione di memoria di 37172. Il giro lungo va su un altro nodo vuoto.

## 4. Il giro lungo (lavoro 37184)

Inviato il 19 novembre alle 00:00 su **cpu03** (vuoto: carico 0,16, nessun altro lavoro), 28 core,
1 800 minuti, 200 GB, registro nuovo (`registro_campione2.jsonl`: nulla di 37172 viene riusato). Primo
controllo dopo 6 minuti: corsie rispettate (mai più di 2 processi vivi, core pari e dispari come nella
prova), e velocità in linea con le misure precedenti: GNB_19_20_033 chiuso in 14 s (37171: 14 s),
SAB_21_22_117 in 235 s a 14 core (indagine: 147–240 s), GAB_21_22_10 in 320 s; tutti `VALIDO`.
Ritiro: `scripts/cluster/sol_ritira.sh camp 37184`.

## 5. Risultati del campione largo (lavoro 37184)

cpu03, 19 novembre 00:00–04:34 (4 h 34 min), nessun altro lavoro sul nodo; nessuna riga `ATTENZIONE` o
`ARRESTO`; sovrapposizione massima 2 al giro 1 e 1 al giro 2. **Nessun `PERDE`, nessun `PERDE_INDIZIO`,
nessun certificato rifiutato**: tutte le 46 chiusure sono `VALIDO` per il verificatore non modificato.
Tabelle di `tools/camp/analisi.py` (registro di 37184 e, per il gestore, le cartelle dei piloti in
`dama-uscite`; numeri con il punto decimale). Gruppi: C = scheletro attuale, N = scheletro a costo
minimo (uscite A del Nero, coda della terza prova pilota), P = gli 8 bersagli fermi o aperti delle prove
1 e 2. «Core-s occupati» = core della corsia × secondi di parete fino a `esito.txt`; per il gestore la
colonna è la CPU ricevuta (core-s). Il dato del gestore è quello del gestore riparato (37061) per le 31
uscite che vi sono corse; per P è quello del gestore vecchio (36957, 36962: tutte ferme o aperte); per
AW_23_24_35 c'è anche la misura del gestore riparato di chi ci lavora (chiusa in 86 minuti).

### 5.1 Per uscita

| # | uscita | gruppo | giro 1 (14 core) | s | core-s occupati | espansioni | picco RSS GB | dopo la squadra s | certificato MB | giro 2 (28 core) | s | espansioni | gestore oggi |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| 1 | GAB_21_22_10 | C | NON_PERDE, VALIDO | 320 | 4474 | 1.1e+09 | 78 | 42 | 259 |  |  |  | chiusa, 115 min, 8.9e+10 esp., 150022 core-s (37061) |
| 2 | SAB_21_22_117 | N | NON_PERDE, VALIDO | 235 | 3284 | 7.7e+08 | 50 | 33 | 245 |  |  |  | chiusa, 21 min, 8.9e+09 esp., 15534 core-s (37061) |
| 3 | GNB_19_20_033 | C | NON_PERDE, VALIDO | 14 | 189 | 2.3e+07 | 34 | 3 | 38 |  |  |  | chiusa, 1 min, 3e+07 esp., 91 core-s (37061) |
| 4 | SAB_19_20_105 | N | NON_PERDE, VALIDO | 427 | 5972 | 1.5e+09 | 69 | 34 | 177 |  |  |  | aperta, 200 min, 1.8e+11 esp., 294262 core-s (37061) |
| 5 | GAB_17_18_35 | C | NON_PERDE, VALIDO | 426 | 5959 | 1.5e+09 | 72 | 43 | 246 |  |  |  | chiusa, 10 min, 6.8e+09 esp., 11661 core-s (37061) |
| 6 | SAB_17_18_054 | N | NON_PERDE, VALIDO | 124 | 1730 | 4e+08 | 48 | 15 | 124 |  |  |  | chiusa, 9 min, 6.5e+09 esp., 11061 core-s (37061) |
| 7 | GAB_21_22_12 | C | NON_PERDE, VALIDO | 134 | 1884 | 4.5e+08 | 64 | 8 | 38 |  |  |  | chiusa, 4 min, 2.1e+09 esp., 4380 core-s (37061) |
| 8 | SAB_21_22_039 | N | NON_PERDE, VALIDO | 74 | 1044 | 2.4e+08 | 43 | 6 | 42 |  |  |  | chiusa, 5 min, 1.7e+08 esp., 326 core-s (37061) |
| 9 | GNB_19_20_090 | C | NON_PERDE, VALIDO | 44 | 623 | 1.3e+08 | 39 | 6 | 51 |  |  |  | chiusa, 2 min, 7.9e+08 esp., 2052 core-s (37061) |
| 10 | SAB_19_20_096 | N | NON_PERDE, VALIDO | 68 | 959 | 2.1e+08 | 42 | 9 | 83 |  |  |  | chiusa, 3 min, 1.3e+09 esp., 3103 core-s (37061) |
| 11 | GNB_17_18_077 | C | NON_PERDE, VALIDO | 54 | 749 | 1.7e+08 | 40 | 6 | 49 |  |  |  | chiusa, 4 min, 2.2e+09 esp., 4688 core-s (37061) |
| 12 | SAB_17_18_082 | N | NON_PERDE, VALIDO | 193 | 2696 | 6.4e+08 | 51 | 23 | 163 |  |  |  | chiusa, 14 min, 1e+10 esp., 17727 core-s (37061) |
| 13 | GAB_21_22_38 | C | NON_PERDE, VALIDO | 46 | 651 | 1.4e+08 | 35 | 5 | 39 |  |  |  | chiusa, 4 min, 6.8e+08 esp., 1217 core-s (37061) |
| 14 | SAB_21_22_061 | N | NON_PERDE, VALIDO | 507 | 7093 | 1.8e+09 | 76 | 60 | 390 |  |  |  | chiusa, 78 min, 6.7e+10 esp., 108815 core-s (37061) |
| 15 | GNB_19_20_092 | C | NON_PERDE, VALIDO | 120 | 1688 | 3.8e+08 | 42 | 16 | 131 |  |  |  | chiusa, 24 min, 9.9e+09 esp., 17636 core-s (37061) |
| 16 | SAB_19_20_041 | N | NON_PERDE, VALIDO | 186 | 2598 | 5.9e+08 | 48 | 27 | 197 |  |  |  | chiusa, 21 min, 1e+10 esp., 16795 core-s (37061) |
| 17 | GNB_21_22_071 | C | NON_PERDE, VALIDO | 685 | 9585 | 2.3e+09 | 115 | 78 | 444 |  |  |  | chiusa, 6 min, 2.3e+09 esp., 5522 core-s (37061) |
| 18 | SAB_21_22_076 | N | NON_PERDE, VALIDO | 46 | 651 | 1.2e+08 | 36 | 8 | 73 |  |  |  | chiusa, 3 min, 1.7e+09 esp., 3831 core-s (37061) |
| 19 | GNB_19_20_117 | C | NON_PERDE, VALIDO | 58 | 806 | 1.9e+08 | 41 | 5 | 33 |  |  |  | chiusa, 5 min, 3e+09 esp., 6313 core-s (37061) |
| 20 | SAB_19_20_181 | N | NON_PERDE, VALIDO | 190 | 2654 | 6.3e+08 | 53 | 28 | 210 |  |  |  | chiusa, 4 min, 1.9e+09 esp., 4071 core-s (37061) |
| 21 | GNB_21_22_072 | C | NON_PERDE, VALIDO | 88 | 1226 | 2.7e+08 | 41 | 10 | 78 |  |  |  | chiusa, 10 min, 1.4e+09 esp., 2598 core-s (37061) |
| 22 | SAB_21_22_178 | N | IGNOTO (archivio_pieno) | 752 | 10524 | 2.8e+09 | 102 | 38 | - | NON_PERDE, VALIDO | 1032 | 4.2e+09 | aperta, 200 min, 1.8e+11 esp., 293960 core-s (37061) |
| 23 | GNB_19_20_134 | C | IGNOTO (archivio_pieno) | 828 | 11588 | 3.1e+09 | 110 | 41 | - | IGNOTO (archivio_pieno) | 1369 | 5.9e+09 | aperta, 200 min, 1.7e+11 esp., 289789 core-s (37061) |
| 24 | SAB_19_20_196 | N | NON_PERDE, VALIDO | 62 | 862 | 1.9e+08 | 38 | 8 | 71 |  |  |  | chiusa, 5 min, 1.7e+08 esp., 323 core-s (37061) |
| 25 | GNB_21_22_074 | C | NON_PERDE, VALIDO | 72 | 1002 | 2.3e+08 | 41 | 9 | 86 |  |  |  | chiusa, 9 min, 1.3e+09 esp., 2257 core-s (37061) |
| 26 | SAB_21_22_140 | N | NON_PERDE, VALIDO | 105 | 1464 | 3.2e+08 | 49 | 17 | 142 |  |  |  | chiusa, 3 min, 3.6e+08 esp., 703 core-s (37061) |
| 27 | GNB_19_20_139 | C | NON_PERDE, VALIDO | 90 | 1254 | 2.8e+08 | 49 | 7 | 57 |  |  |  | chiusa, 5 min, 1.8e+08 esp., 371 core-s (37061) |
| 28 | SAB_19_20_120 | N | NON_PERDE, VALIDO | 68 | 959 | 2.2e+08 | 36 | 7 | 55 |  |  |  | chiusa, 4 min, 1.5e+08 esp., 282 core-s (37061) |
| 29 | GNB_21_22_078 | C | NON_PERDE, VALIDO | 60 | 834 | 1.6e+08 | 38 | 13 | 123 |  |  |  | chiusa, 2 min, 1.8e+08 esp., 463 core-s (37061) |
| 30 | SAB_21_22_024 | N | NON_PERDE, VALIDO | 478 | 6687 | 1.5e+09 | 65 | 76 | 602 |  |  |  | chiusa, 105 min, 9.5e+10 esp., 152286 core-s (37061) |
| 31 | GNB_19_20_153 | C | NON_PERDE, VALIDO | 48 | 679 | 1.5e+08 | 38 | 6 | 44 |  |  |  | chiusa, 2 min, 1.3e+09 esp., 3011 core-s (37061) |
| 32 | SAB_19_20_187 | N | IGNOTO (archivio_pieno) | 732 | 10244 | 2.7e+09 | 102 | 41 | - | IGNOTO (archivio_pieno) | 1203 | 5.2e+09 | - |
| 33 | GNB_21_22_094 | C | NON_PERDE, VALIDO | 94 | 1324 | 2.6e+08 | 48 | 19 | 184 |  |  |  | - |
| 34 | SAB_21_22_073 | N | NON_PERDE, VALIDO | 42 | 595 | 1.1e+08 | 37 | 6 | 51 |  |  |  | - |
| 35 | GNB_21_22_097 | C | NON_PERDE, VALIDO | 146 | 2038 | 4.6e+08 | 53 | 18 | 108 |  |  |  | - |
| 36 | SAB_21_22_023 | N | IGNOTO (archivio_pieno) | 676 | 9460 | 2.5e+09 | 105 | 40 | - | NON_PERDE, VALIDO | 1120 | 4.4e+09 | - |
| 37 | GNB_21_22_120 | C | IGNOTO (archivio_pieno) | 695 | 9726 | 2.6e+09 | 97 | 40 | - | IGNOTO (archivio_pieno) | 1267 | 4.8e+09 | - |
| 38 | SAB_21_22_000 | N | NON_PERDE, VALIDO | 145 | 2024 | 4.7e+08 | 48 | 16 | 87 |  |  |  | - |
| 39 | GNB_21_22_123 | C | NON_PERDE, VALIDO | 72 | 1002 | 2.2e+08 | 39 | 9 | 83 |  |  |  | - |
| 40 | SAB_21_22_040 | N | NON_PERDE, VALIDO | 74 | 1044 | 2.4e+08 | 43 | 8 | 71 |  |  |  | - |
| 41 | GNB_21_22_131 | C | NON_PERDE, VALIDO | 40 | 568 | 1.1e+08 | 39 | 7 | 60 |  |  |  | - |
| 42 | SAB_21_22_037 | N | NON_PERDE, VALIDO | 54 | 764 | 1.8e+08 | 40 | 5 | 37 |  |  |  | - |
| 43 | AW_23_24_35 | P | NON_PERDE, VALIDO | 676 | 9461 | 2.1e+09 | 96 | 105 | 745 |  |  |  | aperta, 100 min, 1.5e+10 esp., 24616 core-s (36957) |
| 44 | BW_19_20_03 | P | NON_PERDE, VALIDO | 62 | 876 | 1.7e+08 | 51 | 6 | 45 |  |  |  | aperta, 100 min, 2.4e+09 esp., 6790 core-s (36957) |
| 45 | AB_23_24_07 | P | IGNOTO (archivio_pieno) | 683 | 9559 | 2.4e+09 | 93 | 41 | - | IGNOTO (archivio_pieno) | 1438 | 5.5e+09 | aperta, 200 min, 1.8e+11 esp., 236242 core-s (36957) |
| 46 | SAW_23_24_017 | P | IGNOTO (archivio_pieno) | 570 | 7975 | 2e+09 | 95 | 42 | - | NON_PERDE, VALIDO | 339 | 1.2e+09 | aperta, 100 min, 2.9e+10 esp., 45310 core-s (36962) |
| 47 | SAW_23_24_010 | P | IGNOTO (archivio_pieno) | 831 | 11631 | 3.2e+09 | 108 | 42 | - | NON_PERDE, VALIDO | 1076 | 4.5e+09 | aperta, 100 min, 2.9e+10 esp., 36500 core-s (36962) |
| 48 | SAW_21_22_044 | P | NON_PERDE, VALIDO | 133 | 1856 | 4e+08 | 49 | 23 | 179 |  |  |  | aperta, 200 min, 1.1e+10 esp., 13641 core-s (36962) |
| 49 | SAW_19_20_198 | P | IGNOTO (archivio_pieno) | 826 | 11560 | 3.1e+09 | 97 | 41 | - | NON_PERDE, VALIDO | 491 | 1.8e+09 | aperta, 200 min, 1.5e+11 esp., 208989 core-s (36962) |
| 50 | SBW_17_18_031 | P | NON_PERDE, VALIDO | 315 | 4405 | 1e+09 | 52 | 43 | 361 |  |  |  | aperta, 200 min, 1.3e+11 esp., 190680 core-s (36962) |


### 5.2 Tempi, giri e lavoro

**Giro 1** (14 core, tabella e archivio da 24 GiB, tetto 20 minuti): **41 chiuse su 50** (82%, IC 95%
69–90%). Tempi delle chiuse: **mediana 90 s**, quartili 60–190 s, 90° percentile 427 s, massimo 685 s;
entro 1 / 5 / 10 / 20 minuti: **11 / 33 / 39 / 41**. **Le 9 non chiuse non hanno toccato il tetto di
tempo**: si sono fermate tutte per `archivio_pieno` fra 570 e 831 s, a 2,0–3,2·10⁹ espansioni. Al giro 1
il limite è l'archivio da 24 GiB, non il tempo.

**Giro 2** (28 core, 48 GiB, tetto 60 minuti): **5 chiuse su 9** (56%, IC 27–81%): SAB_21_22_178 1 032 s,
SAB_21_22_023 1 120 s, SAW_23_24_017 339 s, SAW_23_24_010 1 076 s, SAW_19_20_198 491 s (1,2–4,5·10⁹
espansioni). Le 4 non chiuse (GNB_19_20_134, SAB_19_20_187, GNB_21_22_120, AB_23_24_07) di nuovo per
`archivio_pieno`, a 4,8–5,9·10⁹ espansioni e 1 203–1 438 s, sotto il tetto di 60 minuti. Picco di memoria
al giro 2: fino a 206 GB (192 GiB), al limite del lavoro da 200 GiB.

**Lavoro per uscita** (core-s occupati, somma dei giri) contro il gestore (CPU ricevuta):

| gruppo | uscite | chiuse parallelo | lavoro parallelo: mediana / somma (core-s) | chiuse gestore | gestore: mediana / somma (core-s) | stesse uscite chiuse da entrambi: parallelo / gestore (somma) | peso dei due pi� cari (parallelo) |
|---|---:|---:|---|---:|---|---|---:|
| C | 21 | 19 | 1226 / 131642 | 15 di 16 | 3696 / 502071 | 31601 / 212282 su 15 (rapporto 6.7) | 72% |
| N | 21 | 20 | 2024 / 167229 | 13 di 15 | 11061 / 923079 | 32680 / 334857 su 13 (rapporto 10.2) | 51% |
| P | 8 | 7 | 13458 / 150924 | 0 di 8 | 40905 / 762768 | - | 61% |
| tutte | 50 | 46 | 1793 / 449795 | 28 di 39 | 6790 / 2187918 | 64280 / 547139 su 28 (rapporto 8.5) | 22% |


- Sulle 28 uscite chiuse da entrambi, il parallelo usa **8,5 volte meno lavoro** del gestore riparato
  (64 280 contro 547 139 core-s; 6,7× sulle C, 10,2× sulle N), e lo fa in minuti invece che in decine di
  minuti. Delle 11 che il gestore lasciava aperte o ferme, il parallelo ne chiude 9.
- **La coda pesa ancora, ma meno**: la mediana è 1 793 core-s per uscita (0,5 ore-core), la somma
  449 795 core-s su 50. Nel gruppo C le due uscite più care (le due non chiuse, due giri ciascuna) fanno
  il 72% del lavoro del gruppo, nel gruppo N il 51%; su tutte e 50 le due più care fanno il 22% (col
  gestore il 62–88%, sezione 11.3 di `USCITE_DAL_LIBRO.md`).
- **C contro N**: 19/21 contro 20/21 chiuse; lavoro mediano 1 226 contro 2 024 core-s. La scelta per il
  Nero (N) è già fatta; il dato non la contraddice: N chiude come C, con mediana un po' più alta.
- **Le 8 uscite delle prove 1–2 (P)**: 7 chiuse su 8 (al giro 1: AW_23_24_35 in 676 s, BW_19_20_03 62 s,
  SAW_21_22_044 133 s, SBW_17_18_031 315 s; al giro 2: SAW_23_24_017, SAW_23_24_010, SAW_19_20_198).
  Non chiusa: AB_23_24_07 (24 pezzi; col gestore aperta a 200 minuti con oltre 1,8·10¹¹ espansioni).

### 5.3 Le 4 uscite non chiuse

| uscita | gruppo | giro 1 | giro 2 | altre corse |
|---|---|---|---|---|
| GNB_19_20_134 | C | archivio pieno a 3,1·10⁹ (828 s) | archivio pieno a 5,9·10⁹ (1 369 s) | gestore riparato: aperta a 200 min (> 1,7·10¹¹); indagine 37176: archivio pieno a 5,7·10⁹ |
| SAB_19_20_187 | N | archivio pieno a 2,7·10⁹ (732 s) | archivio pieno a 5,2·10⁹ (1 203 s) | gestore: non corsa (37061 interrotto) |
| GNB_21_22_120 | C | archivio pieno a 2,6·10⁹ (695 s) | archivio pieno a 4,8·10⁹ (1 267 s) | gestore: non corsa |
| AB_23_24_07 | P | archivio pieno a 2,4·10⁹ (683 s) | archivio pieno a 5,5·10⁹ (1 438 s) | gestore vecchio: aperta a 200 min (> 1,8·10¹¹) |

Il ritmo è quello delle altre (3,8–4,3·10⁶ espansioni al secondo a 28 core). L'andamento della radice
non è disponibile: il resoconto leggero di una corsa fermata per archivio pieno scrive pn 1, dn 1 per la
radice (valori segnaposto, non misure), e la voce della radice nella tabella condivisa viene sostituita
dopo pochi minuti (indagine §10.5).

**La distribuzione ha la coda pesante e il cammino della ricerca cambia da corsa a corsa**:
SAB_21_22_178 si è chiusa qui al giro 2 con 4,2·10⁹ espansioni, mentre nell'indagine (37200) non si è
chiusa con 19,4·10⁹ espansioni e un archivio di 140 GiB. **Un terzo tentativo da capo** renderebbe, se
ogni tentativo avesse la probabilità del giro 2 (5 su 9, IC 27–81%), circa 2 delle 4 (da 1 a 3); ma
queste 4 hanno già fallito due volte (GNB_19_20_134 tre, con 37176), quindi è più prudente attendersi
**0–2 chiusure**, e nessuna garanzia per un'uscita in particolare. Un archivio più grande da solo non
basta (SAB_21_22_178 a 140 GiB); conta la varianza del cammino.

### 5.4 Stima per le 1 171 uscite dure del Nero (scheletro a costo minimo)

Ipotesi: (1) le uscite dure dello scheletro N costano come le 21 uscite N di questo campione (uscite A,
17–22 pezzi, non risolte da un lavoro singolo di 10⁸ con 4 096 MiB); le uscite a 23–24 pezzi e di tipo B
non sono rappresentate nel gruppo N (nel gruppo P sì: 7 su 8 chiuse, ma con più lavoro); (2) lavoro =
core-s occupati, con due giri come qui; l'unica uscita N non chiusa (SAB_19_20_187) conta col lavoro già
speso: per quella parte la media è un **limite inferiore**; (3) intervallo: bootstrap della media per
uscita (5 000 ricampionamenti) moltiplicato per gli estremi del numero di uscite dure (857–1 603).

| | per uscita (core-ore) | 1 171 uscite: core-ore | ore-nodo da 28 core |
|---|---|---:|---:|
| media (IC 95%) | 2,21 (0,69 – 4,03) | **~2 600** (590 – 6 500) | **~93** (21 – 231) |
| mediana | 0,56 | | |

Uscite che vanno oltre due giri: 1 su 21 nel gruppo N, 4 su 50 in tutto (8%, IC 3–19%): su 1 171 circa
**95** (35–220), costo ignoto. Con il gestore la stessa grandezza era stimata ad almeno 20 000 core-ore
(sezione 11.3 di `USCITE_DAL_LIBRO.md`): con il lavoratore parallelo il lavoro atteso scende di circa un
ordine di grandezza, e la parte ignota si riduce alle uscite che non chiudono in due giri.

### 5.5 Che cosa dice il campione per la campagna del Bianco

- **Primo tentativo** (14 core, tabella e archivio da 24 GiB): tutte le chiusure del giro 1 sono entro
  11,4 minuti (685 s); quelle che non chiudono si fermano per archivio pieno fra 9,5 e 14 minuti. Un tetto
  di tempo **sui 15 minuti** non toglie chiusure: decide l'archivio. Con 10 minuti si perderebbero 2 delle
  41 chiusure.
- **Secondo tentativo** (28 core, 48 GiB): chiusure fra 6 e 19 minuti; archivio pieno fra 20 e 24 minuti.
  Un tetto **sui 25–30 minuti** basta; oltre, senza più archivio, non si guadagna.
- **Quota attesa oltre i due tentativi**: 4 su 50 (**8%**, IC 3–19%). Sulle ~417 uscite dure del Bianco
  (scheletro a costo minimo) sarebbero circa 35 (13–80) da trattare in altro modo (terzo tentativo da capo,
  archivio fuori dalla memoria, o il gestore). Il campione è soprattutto del Nero (42 su 50; 6 del Bianco,
  tutte nel gruppo P e tutte chiuse): per il Bianco questa quota è un'indicazione, non una misura.
