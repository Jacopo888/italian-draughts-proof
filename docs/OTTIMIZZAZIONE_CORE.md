# Ottimizzazione di core

Revisione del 13 novembre 2026. Baseline: commit
`b9b90db28f3a6a382ff7535228edacd13d1259fe`, archiviato prima delle modifiche.
Le misure locali sono su i5-8350U, WSL2, g++ 15.2.0, un solo thread per
benchmark. g++ 13.3 e Xeon 6238R non sono disponibili qui: i comandi sotto
permettono di ripetere la verifica sul cluster. Nessuna dipendenza aggiunta.

## Risultato e limiti delle misure

Le funzioni pubbliche esistenti, il formato di `Position` e `SuccessorList`, la
CLI e gli insiemi di successori sono invariati. Si aggiungono due interrogazioni
booleane per evitare lavoro inutile al solver. La compilazione predefinita resta
portabile; BMI2 viene usato solo quando abilitato dal target del compilatore.

I risultati finali sono riportati nei TSV in `core/measurements/`. Ogni coppia
esegue prima vecchio/nuovo, poi nuovo/vecchio nella coppia seguente. Le tabelle
usano mediane del tempo CPU del processo; i dati grezzi conservano anche il tempo
reale, il numero di chiamate e un checksum dei risultati. Il controllo del
checksum serve a verificare il lavoro del benchmark, non sostituisce i confronti
esatti degli insiemi.

Il portatile è condiviso: anche il tempo CPU risente della frequenza e della
temperatura. Differenze piccole e variazioni su funzioni non modificate non sono
prove di un guadagno. `perf stat` non è stato eseguibile perché `perf` non è
installato; non sono disponibili conteggi di istruzioni o branch miss.

### Misure finali: stessa ISA, vecchio contro nuovo

Cinque coppie alternate, affinità sulla CPU logica 2, 2048 passaggi per corpus.
Ogni riga diversa da perft comprende **4.194.304 chiamate**. I tempi sono secondi
CPU; il fattore è il rapporto fra le mediane vecchia e nuova. I tempi di creazione
del corpus sono esclusi. Per il solver la misura rilevante è `list`.

Build native, senza LTO/PGO ([mediane](../core/measurements/native.tsv),
[campioni](../core/measurements/native.raw.tsv)):

| Carico | Vecchio, s CPU | Nuovo, s CPU | Fattore |
|---|---:|---:|---:|
| Perft iniziale 11, 81.647.058 foglie | 2,640 | 2,209 | 1,20× |
| Lista apertura | 0,642 | 0,451 | 1,42× |
| Lista mediogioco | 0,974 | 0,552 | 1,76× |
| Lista finali con prese | 1,674 | 0,784 | 2,14× |
| Rileva presa, apertura | 0,082 | 0,066 | 1,24× |
| Rileva presa, mediogioco | 0,106 | 0,063 | 1,70× |
| Rileva presa, finali | 0,210 | 0,112 | 1,87× |
| Conta successori, apertura | 0,104 | 0,095 | 1,09× |
| Conta successori, mediogioco | 0,323 | 0,223 | 1,45× |
| Conta successori, finali | 2,034 | 0,639 | 3,18× |

Il perft corrisponde a **30,93 → 36,96 milioni di foglie/s CPU**. Le liste
corrispondono rispettivamente a circa 6,53 → 9,31, 4,31 → 7,59 e 2,51 → 5,35
milioni di generazioni/s CPU. La nuova `has_legal_move` è 2,19×, 8,57× e 33,02×
più rapida del vecchio test tramite conteggio, nei tre corpus. La nuova
`has_capture_either_side` è circa 1,90–2,04× più rapida delle due vecchie chiamate.

Build portabile, senza BMI2 o popcount imposto dal target
([mediane](../core/measurements/portable.tsv),
[campioni](../core/measurements/portable.raw.tsv)):

| Carico | Vecchio, s CPU | Nuovo, s CPU | Fattore |
|---|---:|---:|---:|
| Perft iniziale 11 | 3,140 | 2,529 | 1,24× |
| Lista apertura | 0,807 | 0,527 | 1,53× |
| Lista mediogioco | 1,022 | 0,707 | 1,45× |
| Lista finali con prese | 1,607 | 1,172 | 1,37× |

La variabilità è sostanziale: nelle cinque coppie native il rapporto dei tempi
perft varia fra 0,98× e 1,55×; la mediana dei rapporti per coppia è 1,27×. Per le
liste il nuovo è più veloce in tutte e cinque le coppie: il rapporto minimo è
1,16× in apertura, 1,33× nel mediogioco e 1,46× nei finali. Non leggere 1,20×
come una percentuale precisa della macchina. Il cluster deve confermare i valori.

### LTO e PGO: effetti misti

Questi confronti usano anch'essi cinque coppie e il benchmark con barriera del
compilatore. La tabella mostra il rapporto delle mediane; valori sotto 1
indicano un peggioramento.

| Carico | LTO rispetto a native | PGO rispetto a LTO |
|---|---:|---:|
| Perft 11 | 0,90× | 1,05× |
| Lista apertura | 0,81× | 0,87× |
| Lista mediogioco | 0,90× | 0,96× |
| Lista finali con prese | 1,08× | 1,25× |

LTO accelera soprattutto le interrogazioni booleane: `has_capture` migliora
di 1,75–5,52× rispetto alla build native. PGO migliora i conteggi di
1,21–1,76× rispetto a LTO, ma non tutti i percorsi della lista o della nuova
interrogazione di mobilità. I dati sono in
[`lto.tsv`](../core/measurements/lto.tsv), [`pgo.tsv`](../core/measurements/pgo.tsv)
e nei rispettivi file `.raw.tsv`. Le due opzioni restano **disattivate per
default**: per l'espansione di nodi del solver partirei dalla build native
semplice e misurerei poi l'intero consumatore sul cluster.

Un confronto diretto aggiuntivo, baseline native contro nuovo con LTO+PGO,
misura perft **3,286 → 1,663 s CPU**, circa 24,85 → 49,09 milioni di foglie/s,
e liste 2,03×, 2,07× e 2,68× più rapide
([mediane](../core/measurements/pgo-vs-base.tsv),
[campioni](../core/measurements/pgo-vs-base.raw.tsv)). È un confronto separato:
non moltiplicare rapporti di prove diverse e non confrontare i tempi assoluti
fra tabelle. Persino lo stesso eseguibile baseline cambia sensibilmente velocità
durante la sessione. Il segno del vantaggio complessivo è molto più affidabile
del suo valore percentuale.

## Cosa costava nella versione precedente

La lista era già fissa e senza heap: introdurre un altro buffer non avrebbe
eliminato allocazioni. Le copie delle posizioni sono di 16 byte. Il lavoro
principale era invece in questi punti:

* Il rilevamento delle prese spostava i pezzi fino all'atterraggio e poi li
  riportava all'origine: quattro shift geometrici per direzione.
* Le mosse semplici usavano direzioni variabili, consultavano il vicino inverso
  e ricostruivano ogni volta due bit. Ripetevano anche un controllo di capacità
  che qui non può fallire.
* La DFS delle prese aveva direzioni, tipo del pezzo e gestione delle dame
  variabili. g++ duplicava ampie parti della ricorsione e del completamento.
  Nella compilazione misurata, DFS e generazione delle prese occupavano circa
  16 KiB di codice caldo; la specializzazione con ricorsione non espansa li
  riduce a circa 2 KiB prima del percorso PEXT. È un dato statico del disassemblato,
  non un campionamento dei cicli.
* La chiave di priorità veniva ricostruita dai quattro campi a ogni foglia.
* `count_successors` contava separatamente le due direzioni delle pedine e le
  quattro delle dame. In presenza di prese costruisce comunque la lista, perché
  deve rispettare priorità e identità per posizione.

Nei primi campioni, un milione di liste tranquille richiedeva circa 0,11 s CPU,
un milione di liste dei finali con prese circa 0,31 s, e il solo rilevamento circa
0,01–0,04 s. Sono misure di costo complessivo, con consumo dei risultati nel caso
della lista; non una scomposizione additiva di un profilo hardware.

## Interventi misurati

Gli stadi sono esperimenti cumulativi; l'accettazione riguarda il risultato
finale verificato contro la baseline. I TSV conservano gli effetti di ogni prova.
Le prime prove usano tre coppie e 512 passaggi sul corpus, quella di conferma
del conteggio sette coppie e 4096 passaggi.

Nei primi stadi il campione dei finali usava l'ordine di valutazione degli
argomenti scelto da GCC. La versione consegnata rende esplicito quell'ordine:
l'hash del campione può quindi differire nei TSV finali. In ogni confronto
vecchio/nuovo i corpus coincidono, come controllato dal programma di misura.

| Prova | Effetto locale rispetto allo stadio precedente | Decisione |
|---|---|---|
| Rilevamento all'indietro con due shift | Migliora alcuni casi di `has_capture`, ma nessun guadagno stabile sulla lista | Sostituito dalle maschere dirette |
| Shift di salto ±7/±9 con maschere contro il bordo; mosse semplici specializzate; conteggio delle direzioni comuni | Liste apertura 1,59×, mediogioco 1,48×; perft 1,10× | Mantenuto |
| DFS distinta per pedine bianche, pedine nere e dame; completamento condiviso; ricorsione non espansa; chiave incrementale | Liste finali 1,79×, mediogioco 1,28×; perft 1,24× | Mantenuto |
| Due PEXT per ottenere le scelte di salto di una dama | Liste finali 1,29×, conteggio finali 1,33×; perft circa invariato | Mantenuto per target BMI2, disattivabile |
| Due maschere a 32 bit accorpate per un solo popcount a 64 bit | La conferma mostra conteggio apertura 0,90× e mediogioco 0,89× | Scartato |

Le variazioni sulle altre funzioni in questi esperimenti comprendono rumore e
diversi layout del codice: non attribuisco quei cambiamenti al solo popcount.
LTO e PGO sono opzioni esplicite; i loro risultati sono nei confronti finali.

La deduplicazione resta un confronto esatto con la lista già emessa. Non ho
introdotto hash, tabelle grandi o nuove regole di potatura. Non ho modificato
FEN, geometria normativa, né regole R1–R5.

### Perché la chiave incrementale conserva le priorità

Resta la codifica `N<<45 | Q<<44 | D<<38 | V`. Ogni salto aggiunge `1<<45`.
Per una dama che prende una dama si aggiungono anche `1<<38` e il bit corrente
di V, che parte da `1<<31` e scende di una posizione a ogni salto. Ciascun bit
di V si aggiunge al massimo una volta; i campi non si sovrappongono. Per una
pedina Q, D e V rimangono zero. La promozione ferma ancora la sequenza.
Le priorità si applicano alle sequenze prima di eliminare le posizioni duplicate.

### Tabelle e portabilità

Le tabelle sono `constexpr`, piccole e senza inizializzazione a runtime. Gli
atterraggi di un salto hanno sempre offset ±7 o ±9: una maschera esclude i casi
che attraverserebbero il bordo. La versione portabile della DFS controlla
direttamente le maschere di pezzo scavalcato e atterraggio in due o quattro
direzioni note in compilazione.

Nel percorso BMI2, l'ordine crescente dei bit di vicini e atterraggi è lo stesso:
SS, SD, GS, GD, esclusi i salti fuori damiera. Due estrazioni PEXT danno quindi
maschere compatibili; il loro AND contiene solo i salti possibili. Si enumerano
soltanto questi. Non c'è dispatch dinamico per nodo. `DAMA_PEXT=OFF`, oppure
`-DDAMA_NO_PEXT=1` nelle compilazioni dirette, permette di confrontare o escludere
il percorso. Su CPU con PEXT lento va misurata anche questa alternativa.

## API e indicazioni per solver ed egdb

Le firme esistenti restano utilizzabili senza modifiche. Per produrre la lista
completa, continuare a usare `generate_successors(p, list)`: scrive direttamente
nel buffer fisso del chiamante. Non serve un nuovo contenitore.

`bool has_legal_move(const Position&)` risponde soltanto se esiste una mossa
legale, senza DFS, conteggio o lista. Prima cerca un passo verso una casella
libera. Se lo trova, o quel passo è legale o è sostituito da una presa
obbligatoria: in entrambi i casi esiste una mossa. Se non trova passi, controlla
la presenza di una prima presa, senza enumerare le sequenze.

In `solver/src/instance_dama.cpp`, il test iniziale
`count_successors(p) == 0` può diventare `!has_legal_move(p)`. Questo evita
specialmente la generazione completa delle prese nei nodi che richiedono solo
un controllo di terminalità. Quando il solver deve già espandere il nodo,
conviene generare una sola lista e riusarla.

`bool has_capture_either_side(const Position&)` ignora il tratto e riusa
occupazione e maschere per i due colori. In `egdb/src/lookup.cpp` può sostituire
`has_capture(p) || has_capture(q)`, dove q differisce solo nel tratto. Nel solver
va conservato l'ordine dei controlli quando distingue una presa propria da una
avversaria: la nuova funzione fornisce soltanto la disgiunzione.

Non ho cambiato i consumatori fuori `core/`. Le nuove funzioni sono dichiarate
nel solo header pubblico; `solver/` ed `egdb/` continuano a poter compilare
direttamente `movegen.cpp` e `fen.cpp`. Con `-march=native` il percorso BMI2 viene
selezionato anche in quelle compilazioni. LTO/PGO devono essere abilitati nel
build dell'intero eseguibile consumatore per ottimizzare attraverso i suoi confini.

## Corpus e confronto esatto

`core_bench` costruisce fuori misura tre corpus di 2048 posizioni:

* apertura: primi 16 semiturni di partite casuali, senza presa al tratto;
* mediogioco: da 16 semiturni in poi, almeno 10 pezzi, con e senza prese;
* finali: pochi pezzi, alta proporzione di dame, tutti con presa; un ottavo del
  campione contiene gli esempi normativi con catene, anelli e parità di percorsi.

Il seme è `7640891576956012809`; i successori sono ordinati prima di scegliere
quello del playout. Le chiamate al generatore casuale hanno ordine esplicito.
L'header TSV contiene hash del corpus, numero di posizioni con presa e somma
dei gradi. Il confronto interrompe le misure se i corpus o i risultati differiscono.
La misura `list` legge tutte le posizioni prodotte, comprese le tre maschere e
il tratto. `capture` misura soltanto `has_capture`; `count` il conteggio esatto;
`mobility` confronta la nuova interrogazione con `count_successors != 0`;
`either` la confronta con due chiamate al vecchio rilevamento. Il perft iniziale
a profondità 11 usa la convenzione dei successori distinti e conta l'ultimo
livello in blocco, come prima.

`core_diff` compila i sorgenti congelati con il namespace rinominato e un piccolo
ponte C. Non condivide con essi l'implementazione nuova. Per ogni posizione
confronta gli array ordinati di posizioni, verifica l'assenza di duplicati,
conteggio e interrogazioni booleane. In caso di errore stampa seme, indice, FEN
e le due liste complete. Non usa checksum per decidere l'uguaglianza.

Dieci milioni di posizioni coprono ciclicamente ogni ripartizione di 2–24 pezzi
fra i colori, comprese parti vuote e materiali oltre 12 per lato, con percentuali
di dame 0, 33, 66 e 99 e promozioni strutturalmente valide. Nel campione ci sono
5.455.994 posizioni con prese e 5.626.405 con almeno metà dei pezzi promossi;
il massimo osservato è 42 successori. L'intera prova è riproducibile e resta nel
repository; non sostituisce il generatore indipendente di `verify/`.

## Riproduzione

Tutti i comandi Linux seguenti si eseguono da WSL nella radice di questo
worktree. Da PowerShell: `wsl -e bash`, poi `cd <home>/dama-sol-core`.
Usare al massimo due job e attendere la fine delle prove prima di misurare.
Le cartelle di build usano esclusivamente il prefisso `sol-core`.

### Congelare e compilare la baseline

In questo worktree il file `.git` contiene un percorso Windows. L'archivio è
stato quindi creato con git da PowerShell:

```powershell
git archive --format=tar --output=core/sol-core-baseline.tar b9b90db28f3a6a382ff7535228edacd13d1259fe core
wsl -e bash -lc 'mkdir -p ~/dama-build/sol-core-base-src; tar -xf core/sol-core-baseline.tar -C ~/dama-build/sol-core-base-src'
Remove-Item -LiteralPath core/sol-core-baseline.tar
```

Su un checkout Linux, l'equivalente è:

```bash
mkdir -p ~/dama-build/sol-core-base-src
git archive b9b90db28f3a6a382ff7535228edacd13d1259fe core | tar -x -C ~/dama-build/sol-core-base-src
```

Poi, in WSL o sul cluster:

```bash
cmake -S ~/dama-build/sol-core-base-src/core -B ~/dama-build/sol-core-base -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON
cmake --build ~/dama-build/sol-core-base -j2
ctest --test-dir ~/dama-build/sol-core-base --output-on-failure
~/dama-build/sol-core-base/perft_check ~/dama-build/sol-core-base-src/core/PERFT.txt 18446744073709551615
g++ -O3 -DNDEBUG -march=native -std=c++20 -Wall -Wextra -I$HOME/dama-build/sol-core-base-src/core/include core/tests/benchmark.cpp $HOME/dama-build/sol-core-base/libdamacore.a -o $HOME/dama-build/sol-core-base/core_bench
```

### Compilare e verificare il risultato

```bash
cmake -S core -B ~/dama-build/sol-core-native -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core
cmake --build ~/dama-build/sol-core-native -j2
ctest --test-dir ~/dama-build/sol-core-native --output-on-failure
~/dama-build/sol-core-native/perft_check core/PERFT.txt 18446744073709551615
~/dama-build/sol-core-native/core_diff 10000000
cmake -S verify -B ~/dama-build/sol-core-verify -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/sol-core-verify --target dama_verify -j2
PYTHONDONTWRITEBYTECODE=1 python3 scripts/confronta.py --impls core,verify --core-exe $HOME/dama-build/sol-core-native/dama_core --verify-exe $HOME/dama-build/sol-core-verify/dama_verify --gens uniform:250000,playout:250000,capture:250000,stress:250000 --jobs 1 --seed sol-core-2026 --perft-frac 0.001 --deep-frac 0.01 --json $HOME/dama-build/sol-core-native/confronta-after.json
PYTHONDONTWRITEBYTECODE=1 python3 scripts/confronta.py --impls core,verify,ref --core-exe $HOME/dama-build/sol-core-native/dama_core --verify-exe $HOME/dama-build/sol-core-verify/dama_verify --n 2500 --jobs 1 --seed sol-core-ref --perft-frac 0.01 --deep-frac 0.05 --json $HOME/dama-build/sol-core-native/confronta-ref.json
```

Il comando `perft_check` esegue tutte le 114 righe senza saltarne nessuna,
compresa la profondità 12 iniziale: **367.911.475**. Il confronto milionario è
stato eseguito anche prima delle modifiche, usando `sol-core-base/dama_core`.
Le frazioni limitano solo le prove perft aggiuntive del confronto casuale;
gli insiemi dei successori vengono sempre confrontati per ogni posizione.

Il selftest finale esegue **127.110 controlli**, tutti superati. La build native
definitiva supera il milione di posizioni contro `verify`; il confronto a tre
generatori copre altre 10.000 posizioni. Le build portabile, native, LTO e PGO
superano ciascuna i dieci milioni di confronti esatti con i sorgenti congelati
e l'intera tabella perft. I JSON di copertura e i TSV sono conservati accanto alle
misure. Anche gli stadi sperimentali principali hanno superato `ctest` e dieci
milioni di confronti esatti prima del confronto prestazionale.

Nel milione contro `verify` risultano 103.109 posizioni di sole dame, 54.253
anelli, 190.832 casi che prendono almeno due dame e prese fino a nove pezzi.
Sono controllati anche 1003 perft superficiali e 11 più profondi. I test di
conformità non hanno errori. Inoltre passano `ctest` e un milione di confronti
con AddressSanitizer+UndefinedBehaviorSanitizer, e con clang 21.1.8; per clang
passa anche l'intera tabella perft. Compilazioni finali senza avvisi `-Wall -Wextra`.

I comandi delle due verifiche aggiuntive sono:

```bash
cmake -S core -B ~/dama-build/sol-core-asan -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core -DCMAKE_CXX_FLAGS=-fsanitize=address,undefined -DCMAKE_CXX_FLAGS_RELEASE=-O1
cmake --build ~/dama-build/sol-core-asan -j2
ctest --test-dir ~/dama-build/sol-core-asan --output-on-failure
~/dama-build/sol-core-asan/core_diff 1000000
cmake -S core -B ~/dama-build/sol-core-clang -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=clang++ -DDAMA_NATIVE=ON -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core
cmake --build ~/dama-build/sol-core-clang -j2
ctest --test-dir ~/dama-build/sol-core-clang --output-on-failure
~/dama-build/sol-core-clang/core_diff 1000000
~/dama-build/sol-core-clang/perft_check core/PERFT.txt 18446744073709551615
```

Per la build portabile ripetere configurazione, build, ctest, `core_diff` e
`perft_check` con `-B ~/dama-build/sol-core-portable -DDAMA_NATIVE=OFF`.
Per controllare esplicitamente il percorso senza PEXT su una CPU BMI2, usare
`-B ~/dama-build/sol-core-nopext -DDAMA_NATIVE=ON -DDAMA_PEXT=OFF`.

### Misurare

```bash
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base/core_bench --new $HOME/dama-build/sol-core-native/core_bench --pairs 5 --rounds 2048 --out $HOME/dama-build/sol-core-native/native
```

`native.tsv` contiene le mediane e i rapporti; `native.raw.tsv` tutti i campioni.
Le misure finali sono fissate alla CPU logica 2 con `taskset`; scegliere un
numero disponibile se l'affinità del processo sul cluster è limitata. Una
barriera del solo compilatore a ogni passaggio sul corpus impedisce a LTO di
spostare le interrogazioni booleane fuori dalle ripetizioni.
Per restringere una prova si può aggiungere `--only list`, `capture`, `count`,
`perft`, `mobility` o `either`. Il benchmark standalone accetta `--depth 12`.
Per il confronto portabile compilare anche la baseline senza `DAMA_NATIVE` e
il relativo `core_bench` senza `-march=native`; non mescolare le ISA nel rapporto.

### LTO e PGO

```bash
cmake -S core -B ~/dama-build/sol-core-pgo -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON -DDAMA_LTO=ON -DDAMA_PGO=GENERATE -DDAMA_BASE_SOURCE=$HOME/dama-build/sol-core-base-src/core
cmake --build ~/dama-build/sol-core-pgo -j2
ctest --test-dir ~/dama-build/sol-core-pgo --output-on-failure
~/dama-build/sol-core-pgo/core_bench --repeats 1 --rounds 256 > ~/dama-build/sol-core-pgo/training.tsv
~/dama-build/sol-core-pgo/core_bench --only list --repeats 1 --rounds 4096 > ~/dama-build/sol-core-pgo/training-list.tsv
cmake -S core -B ~/dama-build/sol-core-pgo -DDAMA_PGO=USE
cmake --build ~/dama-build/sol-core-pgo -j2
ctest --test-dir ~/dama-build/sol-core-pgo --output-on-failure
~/dama-build/sol-core-pgo/core_diff 10000000
~/dama-build/sol-core-pgo/perft_check core/PERFT.txt 18446744073709551615
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-native/core_bench --new $HOME/dama-build/sol-core-pgo/core_bench --pairs 5 --rounds 2048 --out $HOME/dama-build/sol-core-native/pgo-vs-native
```

Generazione e uso dei profili devono avvenire nella stessa cartella di build,
con gli stessi sorgenti e la stessa versione di GCC. `DAMA_PROFILE_DIR` permette
di scegliere la cartella dati. LTO limita i job del linker GCC a due.
Per misurare soltanto LTO impostare `DAMA_LTO=ON` e `DAMA_PGO=OFF` in una build
separata. Non si abilita PGO automaticamente: per il solver reale il profilo va
raccolto su istanze rappresentative del suo lavoro. Quello locale comprende
perft, tre corpus e test; non dimostra un guadagno universale su ogni posizione.

Le cinque serie finali sono state raccolte in sequenza, senza altre prove o
compilazioni avviate da me durante le misure. Questi sono i comandi effettivi
dei TSV consegnati (nella build PGO `lto-bench` è la copia del benchmark con
`DAMA_PGO=OFF`, prima dell'addestramento; `core_bench` è la build con `USE`):

```bash
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base/core_bench --new $HOME/dama-build/sol-core-native/core_bench --pairs 5 --rounds 2048 --out core/measurements/native
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base-portable/core_bench --new $HOME/dama-build/sol-core-portable/core_bench --pairs 5 --rounds 2048 --out core/measurements/portable
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-native/core_bench --new $HOME/dama-build/sol-core-pgo/lto-bench --pairs 5 --rounds 2048 --out core/measurements/lto
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-pgo/lto-bench --new $HOME/dama-build/sol-core-pgo/core_bench --pairs 5 --rounds 2048 --out core/measurements/pgo
taskset -c 2 python3 core/tests/measure.py --old $HOME/dama-build/sol-core-base/core_bench --new $HOME/dama-build/sol-core-pgo/core_bench --pairs 5 --rounds 2048 --out core/measurements/pgo-vs-base
```

## Correttezza e rischi residui

Nessuna discrepanza delle regole è emersa nei confronti. Nessun test è stato
rimosso o indebolito. I test delle nuove API sono aggiunti al confronto con il
generatore lento indipendente del selftest.

Restano le interpretazioni già dichiarate in `REGOLE.md`, in particolare R4
con più dame e il passaggio sull'origine. Questa ottimizzazione conserva quella
norma e i risultati degli altri generatori; non risolve il confronto esterno con
Kingsrow. I nodi di perft sono successori distinti e l'ultimo livello è contato
in blocco: un confronto diretto con conteggi di percorsi di cattura di altri
motori non misura la stessa cosa.

PEXT richiede BMI2 nel binario selezionato. Una build `-march=native` va eseguita
su hardware compatibile o ricompilata; la build predefinita non ha questo vincolo.
La capacità e l'eccezione per eccesso di successori restano quelle originali per
le prese; le mosse semplici hanno il limite dimostrabile di 128, inferiore a 256.
