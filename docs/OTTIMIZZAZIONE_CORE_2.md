# Seconda ottimizzazione di core

Misure del 13 novembre 2026, Xeon Gold 6238R, g++ 13.3.0 sul cluster, un thread con affinità
fissata. Baseline: `core/` del commit
`0e98985287b30a11499740cb3fc24fb56a730105`, congelata nel primo job,
**36509**, sotto `$BUILD/baseline-src/core`. SHA-256 di `movegen.cpp` originale:
`5950ba8b314a1fc58644badef6cf97e9d8802a7c1e1ada3eec3e23ab3d764b25`.
Il sorgente congelato non è stato sovrascritto nei job successivi.

## Risultato misurato

Il guadagno maggiore riguarda il percorso richiesto dal solver: generazione,
chiavi ordinate e hash. La generazione storica e il perft restano alla pari.
Nessuna modifica in `solver/`, nessun cambiamento di regole o test indebolito.

Misure definitive del job **36519**, coppie alternate sulla stessa CPU.
Il benchmark del consumatore chiama direttamente la libreria congelata,
riusa un `vector<Key>` già riservato, applica il comparatore e l'hash effettivi
di `solver/src/common.hpp`. Il nuovo buffer produce anche il materiale.
Il contesto del padre è già disponibile, come previsto per un nodo in ricerca.
Sette coppie, 2048 passaggi su 2048 posizioni per corpus, ossia 4.194.304
espansioni per campione. Mediane del tempo CPU, nanosecondi per espansione:

| Corpus native | Vecchio: lista + chiavi + sort + hash | Nuovo incrementale | Fattore | Nuovo con hash storico |
|---|---:|---:|---:|---:|
| Apertura tranquilla | 125,66 | 54,10 | 2,32× | 56,36 |
| Mediogioco misto | 116,33 | 57,14 | 2,04× | 58,98 |
| Finali con prese | 57,75 | 59,31 | 0,97× | 58,12 |

Con materiale e classificazione immediata dei figli, il confronto nativo
diventa **218,98 → 129,85**, **192,22 → 124,02**, **83,22 → 81,47 ns**.
La modalità portabile misura rispettivamente **131,33 → 75,26**,
**120,02 → 81,51**, **78,16 → 79,67 ns** senza classificazione e
**294,69 → 150,25**, **244,79 → 150,72**, **113,06 → 101,62 ns** con essa.
Le misure comprendono il consumo di tutti i risultati e un checksum
sensibile all'ordine. I checksum degli hash legacy sono confrontati esattamente.

Il risparmio dimostrato per espansione nativa è circa **0,072 µs** in apertura
e **0,059 µs** nel mediogioco, includendo l'hash. Con classificazione immediata
sale a circa **0,089** e **0,068 µs**. I finali del campione hanno in media
solo 1,26 figli: lì il sort costa poco e l'aggiornamento Zobrist delle prese
può costare più del vecchio hash. Non c'è un guadagno generale sulle prese.
Il percorso legacy rimane utile anche per questo caso.

Il profilo del solver indicato dal committente, 0,36 µs per generazione,
conversione e sort e circa 0,5 µs per hash e prefetch, comprende altro lavoro
rispetto a questo microbenchmark. Il risparmio nell'intero solver va misurato
dopo l'integrazione: accessi alle tabelle, cache miss, prefetch e classificazione
del database non sono eseguiti da questa API. Evitare un secondo contenitore,
allocazioni e ricalcoli dell'hash è parte necessaria dell'integrazione.

Sette coppie da 4096 passaggi misurano il percorso storico nativo:

| Operazione | Baseline | Finale |
|---|---:|---:|
| Perft iniziale 11, milioni di foglie/s | 143,33 | 143,67 |
| Lista apertura, ns | 26,16 | 26,13 |
| Lista mediogioco, ns | 35,21 | 35,19 |
| Lista finali con prese, ns | 44,47 | 44,48 |
| Conteggio apertura / mediogioco / finali, ns | 7,50 / 14,19 / 42,19 | 7,51 / 14,19 / 42,20 |
| Esistenza mossa, ns | 3,35 / 2,96 / 4,05 | 3,34 / 2,96 / 4,05 |
| Presa per almeno un colore, ns | 5,41 / 6,72 / 7,39 | 5,44 / 6,73 / 7,39 |

La build portabile passa da 124,14 a 124,17 milioni di foglie/s. Queste
differenze piccole non dimostrano un'accelerazione. Il conteggio tranquillo
continua a usare i popcount delle destinazioni; le prese richiedono ancora
deduplicazione esatta. Le due interrogazioni booleane continuano a evitare
DFS e liste.

I dati grezzi, le mediane, i log e i rapporti di verifica sono conservati in
[`core/measurements/core2/`](../core/measurements/core2/), separati per job.
Le disassemblazioni complete restano negli output `_cluster/core2/`;
i comandi in fondo permettono di rigenerarle.

## Interfaccia per il risolutore

L'API aggiuntiva è in `core/include/dama/solver.hpp`. `Position`, le vecchie
firme pubbliche e la CLI conservano il loro significato. Nessun file del
risolutore viene modificato.

`SolverSuccessorList` contiene fino a 256 `SolverSuccessor` in un array fisso.
Ogni elemento occupa 32 byte: `Position key` (16), `uint64_t hash` (8),
`uint32_t material` (4), `uint32_t flags` (4). La lista richiede circa 8 KiB:
va riusata per attivazione, tenendo conto della profondità della ricerca.
Non c'è allocazione dinamica dentro il generatore.

La chiave logica è esattamente quella del risolutore: 13 byte, nell'ordine
`side`, `white` big endian, `black` big endian, `kings` big endian. Nel buffer
resta espressa da interi: non serializzare i 16 byte grezzi di `Position`.
Il tratto occupa 32 bit in memoria e vale 0 o 1; non è un bit di obiettivo.
L'obiettivo riservato della specifica non introduce qui alcuna canonizzazione.
`solver_key_less` confronta `(side, white, black, kings)`. L'ordine della
vecchia API resta non specificato; quello della nuova è garantito.

Il materiale è suddiviso in quattro byte indipendenti, dal meno al più
significativo: pedine bianche, dame bianche, pedine nere, dame nere. Ogni
contatore ammette 0–32, anche per posizioni strutturalmente valide con più
di dodici pezzi per colore. Esempio: `wm = material & 255`,
`wk = (material >> 8) & 255`, `bm = (material >> 16) & 255`, `bk = material >> 24`.
I totali sono `nw=wm+wk`, `nb=bm+bk`.

Con `SolverFacts::None`, predefinito, `flags` vale zero. Con `Classify`,
`FactsValid` è impostato e sono disponibili `NoLegalMove`, `CaptureToMove`,
`CaptureOther`. La disgiunzione degli ultimi due risponde alla domanda sulle
prese per entrambi i colori. Le due informazioni sono separate perché
RISOLUTORE 8.2 distingue una presa al tratto da una presa avversaria.
Per classificare si deve rispettare l'ordine originale: senza mosse, presa
al tratto, presa avversaria, colore senza pezzi, copertura del database.
Non confondere l'assenza di mosse tranquille con l'assenza di mosse legali.

### Hash e contesto

`solver_context(p)` produce `{hash, material}`. Nel modo predefinito
`SolverHash::Incremental`, `{child.hash, child.material}` è il contesto
del figlio: memorizzarlo insieme al nodo e passarlo all'overload che accetta
`const SolverContext&`. Il contesto deve corrispondere esattamente a `p`.
L'overload senza contesto lo ricostruisce: utile per le radici, più costoso
quando usato sistematicamente in ricerca.

L'hash versione 1 è Zobrist deterministico su tre piani indipendenti di
32 bit (`white`, `black`, `kings`) e un valore per il tratto nero. Le 97
costanti sono generate in compilazione: stato iniziale
`0x243f6a8885a308d3`, incremento `0x9e3779b97f4a7c15` prima di ogni estrazione,
finalizzatore `mix64` del risolutore, ordine bianco 0–31, nero 0–31,
dame 0–31, tratto. La mossa tranquilla usa una sola costante di differenza
precalcolata, inclusi cambio di tratto, spostamento della dama e promozione.
Le prese applicano XOR ai soli bit cambiati. Non è un hash crittografico;
come richiede la specifica, le tabelle devono comunque confrontare tutta
la chiave. Nessuna identità di posizione si decide tramite hash.

`SolverHash::Legacy` e `solver_legacy_hash(p)` riproducono esattamente
`solver::key_hash`: `mix64((white | (uint64_t(black)<<32)) ^
mix64(uint64_t(kings)*2 + side + 0x9e3779b97f4a7c15))`.
I due mix non lineari non consentono un aggiornamento XOR locale. Nel
percorso tranquillo il mix interno si riusa quando le dame non cambiano.
Nel modo legacy `child.hash` non è un contesto incrementale: costruire il
contesto con `solver_context(child.key)` se si passa poi al modo nuovo.

### Modifica richiesta nel consumatore

1. Includere `dama/solver.hpp` e conservare nel nodo il contesto incrementale.
   Chi compila direttamente i sorgenti deve aggiungere `core/src/solver.cpp`
   a `movegen.cpp` e `fen.cpp`; il target CMake `damacore` lo include già.
2. Sostituire generazione, conversione a `vector<Key>`, `sort` e ciclo di
   hashing con `generate_solver_successors(p, context, buffer, hash, facts)`.
   Iterare `buffer.child[0..buffer.size)`, già unico e ordinato.
3. Passare `child.hash` a tutte le tabelle e alle routine di prefetch. Se una
   tabella chiama internamente `key_hash`, aggiungerle un overload che accetta
   l'hash: ricalcolarlo vanificherebbe parte del risparmio. Con il nuovo hash,
   aggiornare coerentemente TT, archivio, PEND, percorso e mappe ausiliarie.
   Svuotare le tabelle precedenti quando si cambia algoritmo; i certificati
   continuano a serializzare la stessa chiave completa.
4. I campi di `child.key` sono già gli interi di `Key`. Una conversione al
   tipo storico può restare solo al confine con gli archivi che lo richiedono;
   evitare un secondo vettore di chiavi durante l'espansione.
5. Se richiesta la classificazione immediata, riusare flags e materiale.
   Per la valutazione differita scegliere `None` e classificare solo i figli
   effettivamente visitati. Il generatore non effettua accessi al database.

Il buffer non deve essere sovrascritto mentre il padre ne usa ancora i figli.
Il contesto non cambia chiave, regole di priorità, testimonianze o ordine delle
parità. La conversione delle maschere nel formato di `egdb_raw` resta compito
del consumatore e non è inclusa nel generatore.

## Perché non occorre ordinare le mosse tranquille

Tutti i figli hanno lo stesso tratto e cambia solo la maschera del colore
che muove. Se la destinazione ha indice minore dell'origine, la nuova
maschera è minore di quella del padre: ordinarla significa visitare le origini
in ordine decrescente e le due destinazioni in ordine crescente. Se la
destinazione ha indice maggiore, la maschera è maggiore: prima destinazione
crescente e, a parità, origine decrescente. Una destinazione vuota non può
coincidere con l'origine occupata di un'altra mossa. Le mosse del primo
gruppo precedono tutte quelle del secondo. Il ragionamento vale anche per
le dame che arretrano e per le promozioni; le chiavi differiscono già nella
maschera dei pezzi, prima di confrontare le dame.

Per le prese le priorità possono cancellare quanto trovato in precedenza.
L'inserimento ordinato sostituisce la scansione di deduplicazione, usando
direttamente il buffer finale. Il materiale si aggiorna all'inserimento
dai campi N e D della priorità e dall'eventuale promozione. Hash e flags si
completano dopo che la DFS ha determinato la priorità migliore, evitando
questo lavoro sui risultati scartati. Non c'è una lista intermedia da
convertire né un sort finale.

## Esperimenti e decisioni

I corpus sono quelli del primo passaggio: apertura tranquilla, mediogioco
misto e finali con prese, 2048 posizioni ciascuno, con le stesse posizioni
normative di catene e anelli. La baseline si alterna al candidato, anche
invertendo l'ordine nella coppia successiva. Tutte le decisioni prestazionali
usano il cluster; sul portatile sono stati eseguiti solo compilazioni e smoke
test a priorità bassa e con un thread.

| Prova | Effetto misurato sul cluster | Decisione |
|---|---|---|
| Emissione delle mosse tranquille già ordinate, C++ | Job 36515: 127,37 → 70,75 ns in apertura, 118,36 → 78,25 nel mediogioco, con hash incrementale | Mantenuta come algoritmo portabile |
| Interlacciamento delle due maschere direzionali con PDEP | Nello stesso job: 70,75 → 52,84 ns e 78,25 → 56,80; circa 1,34× e 1,38× sul C++ ordinato | Mantenuto per BMI2 |
| Hash Zobrist incrementale con differenze precalcolate delle mosse tranquille | Job 36519: rispetto al legacy fuso 56,36 → 54,10 ns e 58,98 → 57,14; prese 58,12 → 59,31 | Mantenuto, selezionabile insieme al legacy |
| Contesto conservato nel nodo | Job 36519: ricostruirlo ogni volta costa 71,49 / 80,55 / 85,39 ns, contro 54,10 / 57,14 / 59,31 con contesto disponibile | Overload dedicato; ricostruzione riservata alle radici o a consumatori occasionali |
| Materiale aggiornato da N, D e promozione; fatti opzionali condividendo le maschere | Confronto complessivo definitivo con classificazione: 218,98 → 129,85 ns e 192,22 → 124,02 | Mantenuto; nessuna attribuzione del guadagno a un singolo popcount |
| Codice solver nella stessa unità del generatore storico | Job 36513 e 36515: alcune interrogazioni di presa rallentano circa 10–13%, pur senza cambiare il loro algoritmo | Separato in `solver.cpp`; il confronto finale delle vecchie API torna alla pari |
| Contatore locale durante l'emissione, scrittura diretta della chiave e contesto letto una sola volta | Compresi nella versione finale del job 36519, 54,10 / 57,14 ns; nessun vantaggio isolato quantificato rispetto al job precedente | Mantenuti con il confronto completo e la verifica finale |
| Deduplicazione tramite due confronti C++ da 64 bit | Job 36513: lista finali 0,374219 → 0,389195 s, circa 4% più lenta | Scartata |
| Deduplicazione con confronto SIMD a 128 bit tramite intrinsics | Job 36513: 0,375000 → 0,375145 s, sostanzialmente pari | Scartata |
| Deduplicazione con assembly GNU, prima versione con operando temporaneo in memoria | Job 36513: 0,373907 → 0,403936 s, circa 8% più lenta | Scartata; corretto anche il vincolo di memoria nella versione successiva |
| Impedire i cloni GCC della DFS con `noclone` | Job 36513: 0,374420 → 0,387392 s nei finali, circa 3,5% più lenta | Scartata |
| Assembly corretto con temporaneo in registro | Job 36522: finali 0,373222 → 0,382375 s contro lo scalare; 0,370459 → 0,381520 contro gli intrinsics, circa 3% peggio | Scartato |

I tempi delle ultime quattro righe sono su 8.388.608 generazioni, sette
coppie alternate. Non sono confronti fra ISA diverse. Un minor numero statico
di istruzioni non implica meno cicli: il confronto scalare può uscire già
quando differisce la maschera bianca, mentre SIMD legge sempre tutta la chiave.
La prima versione assembly obbligava inoltre il compilatore a materializzare
un temporaneo sullo stack e introduceva il controllo dello stack protector.

La prova assembly è contenuta in `core/experiments/`, con il gemello C++ e
la versione a intrinsics. Non viene inclusa nella libreria di produzione.
Il test confronta i tre kernel su dieci milioni di coppie casuali, metà uguali
e metà con un bit diverso in una delle 128 posizioni.

Il job **36522** ripete le prove sul codice finale: due confronti C++ da
64 bit rallentano i finali di circa 2,8%; gli intrinsics migliorano solo dello
0,3%, entro la variabilità; l'assembly corretto rallenta di circa 2,5% sullo
scalare. Non c'è un kernel assembly che batta il miglior C++ in questo carico.

Conteggi statici da `objdump`, senza istruzioni di padding:

| Deduplicatore | Istruzioni nel ramo più lungo del ciclo | Uscita alla prima maschera diversa | Istruzioni nell'intera `complete` |
|---|---:|---:|---:|
| Scalare originale e finale | 11 | 5 | 75 |
| Due confronti C++ da 64 bit, finale | 8 | 6 | 75 |
| Intrinsics SIMD, finale | 7 | 7 | 73 |
| Assembly iniziale con temporaneo in memoria | 8 | 8 | 84 |
| Assembly corretto con temporaneo in registro | 8 | 8 | 74 |

Il conteggio del ciclo comprende avanzamento, controllo della fine e confronto;
esclude prologo e costruzione della posizione. Le versioni SIMD non hanno
l'uscita anticipata dopo la prima maschera. L'assembly corretto elimina dieci
istruzioni statiche dalla funzione iniziale e il temporaneo sullo stack,
ma conserva una istruzione in più degli intrinsics nel ciclo. Questi sono
conteggi statici di istruzioni, non micro-operazioni o contatori dinamici:
il cluster non fornisce `perf`. I dettagli con gli intervalli di indirizzi
sono in `36522/instructions.txt` e i disassemblati in `_cluster/core2/36522/`.

### Hash: costo e distribuzione

L'hash storico non mostra un problema di distribuzione nel campione provato.
Su un milione di posizioni casuali con 12 pezzi per colore e 65.536 secchi,
il rapporto chi-quadro/gradi di libertà è **0,997662** per il legacy e
**0,998908** per Zobrist; i massimi sono 34 e 35 elementi per secchio.
Il campione Zobrist lascia un secchio vuoto, il legacy nessuno. Questo è un
controllo diagnostico sui bit bassi, non una dimostrazione di assenza di
collisioni né un motivo per eliminare il confronto della chiave completa.

Il motivo del cambio proposto è il costo di aggiornamento: per una mossa
tranquilla l'hash nuovo richiede una lettura della differenza precalcolata
e uno XOR col padre. Il vecchio hash ricalcola il mix esterno per ogni figlio
e quello interno quando cambia la maschera delle dame. Le prese con molti
bit modificati possono invertire il vantaggio, come mostra il campione.

### Alternative considerate senza implementazione

Non sono state eseguite prove di magic per raggi lunghi: nella dama italiana
qui implementata anche la dama salta e si muove su distanze corte. Il kernel
esistente estrae già le quattro scelte tramite due PEXT. Le grandi tabelle
di raggi non risolvono il costo delle priorità e dei pezzi già catturati che
restano bloccanti durante la sequenza. Non ho implementato un'altra mappatura
della damiera: la chiave pubblica richiederebbe comunque la conversione di
ritorno. Non attribuisco tempi o guadagni a queste ipotesi. Un batch di
classificazione di più figli resta una possibile prova successiva, soprattutto
per chi usa la valutazione immediata.

## Verifica del risultato

I sorgenti produttivi del job 36519 e del job **36520** hanno gli stessi
SHA-256, riportati nei rispettivi `sources.sha256`. Dopo le misure sono stati
aggiunti soltanto il ponte di test del gemello C++ e gli script/rapporti;
nessun cambiamento alla libreria misurata.

Per **entrambe** le build, portabile e native:

* `ctest`: cinque test superati, compreso il selftest con E1–E16 e la tabella
  perft di regressione. Nessun test rimosso o alleggerito.
* `perft_check core/PERFT.txt 18446744073709551615`: **114 righe controllate,
  zero saltate, zero errori**; include la posizione iniziale a profondità 12,
  **367.911.475**.
* `core_diff 10000000`: insiemi esatti, conteggio, prese, mobilità e assenza
  di duplicati uguali alla baseline congelata; 5.455.994 posizioni con prese,
  massimo osservato 42 successori. Job 36519.
* `solver_diff 10000000`: chiavi intere, ordine del comparatore reale del
  risolutore, entrambi gli hash, materiale e flags. Dieci milioni di posizioni
  casuali fino a **32 pezzi**, più 80 casi normativi/terminali che coprono
  entrambi gli overload e le opzioni; **35.349.131 figli**. Job 36519.
* Lo stesso confronto da dieci milioni controlla direttamente anche
  l'implementazione C++ compilata in un namespace separato senza PDEP, con
  la stessa ISA del candidato. Include quindi l'equivalenza del kernel BMI2
  e del gemello C++ nella build native. Job 36520.
* `confronta.py`, core/verify: **1.000.000** di posizioni, 250.000 per generatore
  uniform, playout, capture, stress, seme `sol-core2-final`. Job 36520.
* `confronta.py`, core/verify/ref: **20.000** di posizioni, 5000 per generatore,
  seme `sol-core2-ref-final`. Job 36520.

I confronti indipendenti includono la tabella di conformità degli input e
perft aggiuntivi con le frazioni del primo passaggio. I confronti decidono
l'uguaglianza tramite chiavi complete; i checksum servono solo ai benchmark.
L'hash Zobrist di riferimento nel test rigenera tutte le costanti e percorre
i 96 bit dei tre piani, indipendentemente dalle tabelle di differenza usate
in produzione. Non sono emerse discrepanze delle regole.

## Riproduzione

Tutti i job usano solo `scripts/cluster/sol_job.sh`, etichetta `core2`, un job
alla volta. I benchmark chiedono due core ma sono fissati a un solo core
fra quelli concessi al processo, scelto con `os.sched_getaffinity(0)`.
Non sono usati `perf`, LTO o PGO. Le coppie alternano baseline/candidato
e candidato/baseline; TSV grezzi e mediane sono entrambi conservati.

Su un'area cluster nuova, preparare l'archivio della baseline da PowerShell
prima di eseguire il primo job. Se l'area contiene già la baseline congelata,
lo script la riusa senza sovrascriverla:

```powershell
git archive --format=tar --output=core/baseline-core2.tar 0e98985287b30a11499740cb3fc24fb56a730105 core
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 2 15 4 core/cluster_jobs/01_baseline.sh core verify egdb_raw scripts ref docs solver
Remove-Item -LiteralPath core/baseline-core2.tar
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 2 20 4 core/cluster_jobs/04_final_measure.sh core verify egdb_raw scripts ref docs solver
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 8 45 8 core/cluster_jobs/05_independent.sh core verify egdb_raw scripts ref docs solver
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh core2 2 10 4 core/cluster_jobs/06_assembly.sh core verify egdb_raw scripts ref docs solver
```

Il job 36519 aveva concluso tutte le verifiche produttive e le misure prima
di interrompersi nella compilazione del confronto assembly supplementare:
mancava un include nel sorgente sperimentale condiviso dopo la separazione
delle unità. Il problema del solo harness è corretto negli script consegnati;
il confronto supplementare è stato ripetuto con successo nel job 36522.

`02_experiments.sh` e `03_order.sh` conservano il procedimento delle prove
intermedie, riapplicato ai sorgenti correnti. I tempi storici corrispondono ai
sorgenti di quello stadio, non a una promessa di riprodurre bit per bit un
binario intermedio dai sorgenti finali. Il primo benchmark del job 36513
usava il ponte differenziale con copia e controllo di presa aggiuntivo:
le sue misure del consumatore non sono usate per il risultato finale.
I job 36515 e 36519 chiamano direttamente la baseline.

Per compilare e fare soltanto controlli rapidi sul portatile:

```powershell
wsl -e bash -lc 'cd <home>/dama-sol-core2 && nice -n 19 cmake -S core -B ~/dama-build/sol-core2-native -G Ninja -DCMAKE_BUILD_TYPE=Release -DDAMA_NATIVE=ON && nice -n 19 cmake --build ~/dama-build/sol-core2-native -j1 && nice -n 19 ctest --test-dir ~/dama-build/sol-core2-native --output-on-failure'
```

`DAMA_ORDER_PDEP=OFF` seleziona il gemello C++ anche su CPU BMI2;
`DAMA_NATIVE=OFF` usa il target portabile. PDEP resta automaticamente escluso
quando `__BMI2__` non è definito. Le opzioni PEXT preesistenti restano valide.
Per rigenerare il conteggio statico delle istruzioni, usare `objdump -d -C
-Mintel` sull'oggetto e `core/tests/instruction_counts.py` sugli output:
gli script 04 e 06 includono questi comandi.

## Limiti e integrazione

Il buffer fisso è più grande di `SuccessorList`: considerare gli 8 KiB per
livello prima di collocarlo in ogni frame ricorsivo. Il contesto deve restare
coerente con la chiave, e un hash legacy non può essere riutilizzato come
contesto Zobrist. Le chiavi serializzate e i certificati restano invariati;
le tabelle che cambiano hash devono essere ricostruite.

La build native richiede la CPU compatibile su cui è compilata. La selezione
avviene al build, senza dispatch dinamico per nodo. Non è stata modificata
alcuna interpretazione normativa, comprese priorità, anelli e passaggio
sull'origine. Nessun ramo di regole è stato corretto sulla sola base delle
ottimizzazioni.
