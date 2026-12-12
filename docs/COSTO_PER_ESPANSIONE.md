# Costo per espansione: quarta revisione del lavoratore

Registro del 15 novembre 2026, worktree `dama-sol-costo`, ramo `sol/costo`.
Nessun commit. Misure solo tramite il wrapper, etichetta
`costo`, nodo cpu04; sul portatile soltanto compilazione e selftest a nice 19.

Stato: esperimenti conclusi, **RETE VERDE e REVISIONE VERDE, 36822**. Nessun
errore di valore trovato nel lab2; aggiunto un controllo indipendente di
tutte le 27 caratteristiche. Conservate tre semplificazioni della chiusura:
−6–7% sulla chiusura, −1,4–2% sul totale con resoconto completo (36821).
Nessun guadagno misurabile alle pause leggere del gestore. Esperimento DB
con filtro esatto scartato (meno dell'1%); nessuna cache aggiunta. Già
passati 280877 controlli, 192 confronti del candidato e 109222 byte di dump
lab2 identici. **36825: otto certificati dei casi misurati, tutti VALIDO**;
controllo sintattico dei riproduttori passato. Lavoro concluso.
Le sezioni seguenti conservano anche il diario
cronologico dei tentativi e delle correzioni al banco.

## Parte 1: seconda iterazione del laboratorio 2

La lettura avversaria non ha trovato una differenza nei valori. Il conteggio
delle mosse semplici viene usato soltanto se l'altro lato non ha prese: per
ogni pedina conta le destinazioni libere in avanti e per ogni dama i quattro
vicini. Due mosse semplici diverse non producono lo stesso successore. Le
maschere sono limitate alle 32 case; `countr_zero` viene chiamato soltanto
su maschere non nulle. I tre piani dell'avanzamento rappresentano i bit di
`7-r` per il Bianco e di `r` per il Nero, anche sulle traverse estreme.

Il flag riusato viene registrato prima della quiete, sulla chiave originale,
non sulle foglie raggiunte dalla ricorsione. Si riusa solo con uguaglianza
dell'intera chiave, compreso il tratto. Il cambio di colori ruota la scacchiera
e scambia il tratto: l'esistenza della presa resta invariata. Se la chiave
non coincide, si ricalcola. Il valore predefinito della chiave (scacchiera
vuota) ha correttamente presa falsa.

**Limite trovato nel controllo esistente:** `LAB2_NEED_VERIFICA` confronta
mobilità avversaria e presa al tratto, ma non tutte le caratteristiche:
avanzamento e blocchi non hanno un gemello nel dump. Il test Python `lab2`
confronta i fattori del modello sulle caratteristiche già scritte dal C++,
quindi non è un controllo indipendente di queste ultime. Aggiunta in corso:
selftest differenziale di tutte le 27 caratteristiche, con geometria
ricostruita per coordinate e generatore di riferimento; casi sistematici
su bordi, traverse di promozione, entrambi i colori e dame, poi posizioni
casuali, prese e chiamate che invalidano il riuso del flag.

## Parte 2: misure e interventi

Prima di cambiare il percorso di ricerca: profilo con tabella crescente
500000, radici da 14 a 22 pezzi, regola dei pezzi e modello. La cache
dell'intera valutazione del job 36660 non viene riproposta. Occorre misurare
separatamente le letture alle foglie della quiete, posizioni distinte e
possibili hit di piccole cache esatte, più checkpoint e byte decodificati.

Storia consultata: REVISIONE_LAVORATORE, OTTIMIZZAZIONE_EGDB e _2,
EGDB_VELOCE, le tre OTTIMIZZAZIONE_RISOLUTORE, RISOLUTORE §4–§6,
LABORATORIO_2_STIME_IMPARATE e TABELLA_CHE_CRESCE. Non riprovare cache
di blocchi interi, grandi tabelle di coppie di simboli, gather SIMD,
layout TT già scartati o chiusure periodiche come ottimizzazione neutra.

Misure, job e verifica finale ancora da eseguire. Questo documento non
attesta una rete verde finché non ne riporta esplicitamente il risultato.

Primo job inviato: **36815**, cpu04 richiesto, 4 CPU, 20 minuti, 16 GiB,
script `costo_01_profilo.sh`. Congela in `$BUILD/bin/costo-base-{rel,prof}`
il riferimento prima di ottimizzare. Venti radici di validazione (due per
gradino e due obiettivi), budget un milione, due guide, due passaggi Release
e uno strumentato. I contatori delle foglie sono diagnostici, compilati
soltanto con SOLVER_PROFILE: insieme esatto delle chiavi e simulazione
direct-mapped di 256, 4096, 65536 voci, confronto sempre sulla chiave intera.
Le statistiche del reader sono differenze pre/post di ogni sola lettura
della quiete. `prepare` e `finish` separano indice e decodifica; il tempo
della contabilità diagnostica viene attribuito a una sezione propria.

### Prima misura, 36815

Completato su cpu04, carico iniziale **0,10 / 0,44 / 1,74**, 4 CPU.
Build senza avvisi; selftest **280877 controlli, zero falliti**. Il filtro
del primo banco ha incluso anche gli indici 10 e 11 (prefisso `V14_1`):
sono quindi **40 radici**, 240 esecuzioni, tutte con codice 0 o 4.
Non è un errore del solver; il filtro verrà reso esatto nelle ripetizioni.

Primi casi letti, guida dei pezzi: V14_0W 63204 letture, 60877 chiavi
distinte, hit a 4096 voci 2,63%; V16_0W 1983026 letture, 994360 distinte,
hit 18,30%; V18_1W 1670537 letture, 988243 distinte, hit 7,56%;
V22_0W 1814213 letture, 1134827 distinte, hit 5,71%. Non si giustifica
ancora una cache: gran parte delle letture finisce prima dei dati.

**Risultato che guida il prossimo esperimento:** nei medesimi casi le
risposte anticipate del reader sono rispettivamente **94,9%, 87,6%, 86,1%,
93,4%**. La quiete controlla solo il totale dei pezzi; il reader controlla
anche il limite di cinque per lato e il colore memorizzato. Prima di
controllare le prese avversarie e leggere, si può escludere esattamente il
materiale/colore non memorizzato, usando `stored()` del database aperto.
Il risultato euristico resta la classe di materiale, come dopo NotCovered
o NotStored. Questo è il prossimo esperimento, prima di introdurre cache.

V18_1W con modello: 1,087 letture/espansione; indice 36,3 ns/esp,
finish 172,2 ns/esp; 25743 checkpoint costruiti, 86,6% dei blocchi già
con checkpoint, 119,3 byte scanditi per lettura (costruzioni comprese).
I timer aggiungono overhead: `database_iniz` residuo e `db_iniz_diag`
non vanno sommati al costo naturale della lettura. Mancano contatori
hardware: non si può attribuire una percentuale esatta alle miss DRAM/TLB.

V18_0W Release, prima ripetizione: ricerca 1,210 s, chiusura finale
0,495 s, un milione di espansioni; nessuna estrazione del certificato.
La chiusura è quindi una quota importante del resoconto completo.

Esperimento inviato: **36816**, cpu04, 8 CPU, 25 minuti, 32 GiB,
`costo_02_copertura.sh`. Tabella di 2592 booleani per materiale e colore,
costruita da `normalized_material` e `stored()` senza leggere blocchi.
Controllo prima il totale e l'ablazione, poi i cinque pezzi per lato e
questa tabella; solo dopo le prese avversarie e il lookup. Non viene
memorizzata alcuna valutazione o risultato della quiete.

Il banco usa 20 radici V (filtro corretto) e 10 radici della scala P,
entrambe le guide, resoconto completo/leggero, due milioni di espansioni,
ordine ABBA e un core fisico per corsia. Per ogni confronto verifica riga
di esito, tutti i contatori non temporali/non di memoria e impronte dei
file, prima di considerare i tempi. Aggiunge il confronto byte per byte
dei dump lab2 con il binario precedente. I nuovi timer distinguono anche
le quattro fasi della chiusura. Esito ancora da leggere.

36816 si è fermato al primo confronto del banco nuovo; non è un guasto
del wrapper. Selftest passato, esiti uguali, ma il banco includeva fra i
contatori logici `database_indice_byte`, che è una differenza di RSS
all'apertura e varia fra processi. Corretto il banco per trattarlo come
misura di memoria e per salvare tutte le differenze prima di fermarsi.
Nessun test preesistente modificato; i tempi di 36816 non sono usati.
Ripetizione necessaria prima di giudicare l'esperimento.

Il riepilogo completo di 36815, riportato in `36816/prima.txt`, dà:

| Pezzi | letture/esp p32 / modello | hit 4096 p32 / modello | risposte anticipate p32 / modello | ns/lettura indice+finish p32 / modello |
|---|---:|---:|---:|---:|
| 14 | 2,312 / 1,504 | 6,06% / 8,97% | 83,68% / 82,36% | 151,5 / 170,6 |
| 16 | 1,933 / 1,479 | 17,88% / 44,29% | 85,53% / 78,53% | 135,0 / 136,1 |
| 18 | 1,765 / 1,230 | 14,69% / 14,76% | 83,94% / 85,37% | 131,5 / 154,4 |
| 20 | 1,723 / 1,133 | 15,62% / 33,47% | 86,84% / 89,61% | 90,5 / 102,7 |
| 22 | 1,699 / 1,176 | 9,78% / 23,09% | 91,20% / 89,35% | 86,5 / 111,2 |

Sono rapporti sui totali per gradino (otto lavori); gli insiemi distinti
sono sommati per processo, non deduplicati fra lavori. I checkpoint già
pronti servono l'87–94% delle letture di blocchi. Release, mediane sui casi
con almeno 100000 espansioni, due ripetizioni: p32 2,079 / 2,089 µs/esp
totali, di cui ricerca 1,413 / 1,423 e chiusura 0,649 / 0,669; modello
1,965 / 1,953 totali, ricerca 1,533 / 1,507, chiusura 0,479 / 0,476.
L'apertura del DB è fuori da questi tempi e conta circa 2,1 s/processo:
non attribuirla al costo per espansione del servizio persistente.

Per separare l'invasività del diagnostico, da ora SOLVER_PROFILE senza
`DAMA_SOLVER_PROFILO_FOGLIE` usa il lookup normale e non costruisce
insiemi/cache simulate. Con la variabile attiva raccoglie le ripetizioni
e i sottotimer indice/finish. I confronti di velocità usano sempre Release.

**36819**, cpu04 carico **0,34 / 1,12 / 1,71** su 8 CPU: il confronto
passa su tutti i casi aperti, ma si ferma sui certificati di V14_0B.
L'unica differenza è l'impronta del certificato: il formato dichiara
`generatore <sha256 dell'eseguibile>`, che per definizione cambia fra
build. Tutti gli altri contatori sono uguali. Il banco ora usa direttamente
`worker_files.snapshot`, la normalizzazione già usata da `raccomandate`:
provenienza del generatore, tempi e memoria, mantenendo ogni altro byte.
Salva ogni blocco ABBA subito, anche se un caso successivo fallisce.
I test preesistenti non sono cambiati. Ripresa senza ricompilare i due
binari, con `costo_04_banco.sh`; i tempi dei tentativi interrotti non sono
usati. Il confronto dei dump verrà eseguito con la stessa normalizzazione
dei certificati, mantenendo ogni byte del dump.

Ripresa inviata: **36820**, cpu04, 8 CPU, 20 minuti, 32 GiB. Binari di
36819 invariati, sole correzioni al banco. Nel frattempo compilazione
locale Release a nice 19, un processo, e selftest rapido sul candidato
con copertura: **280877 controlli, zero falliti**. Nessun timing locale.
L'archivio `costo_base.tar` congela i soli sorgenti al commit iniziale
`cc3af7d0a78f36997673d903d6bb750b0745ceba`; `costo_00_base.sh` permette di
ricreare la baseline Release se il binario conservato da 36815 manca.

### Esito database: 36820, esperimento rimosso

cpu04, carico **0,24 / 1,62 / 2,01**, 8 CPU; **480 esecuzioni identiche**
con la normalizzazione di `raccomandate`, 120 profili, ABBA. Mediana dei
rapporti candidato/base sui singoli lavori (due tempi per versione):

| Guida / resoconto | ricerca | totale | min–max totale |
|---|---:|---:|---:|
| pezzi / completo | 0,9930 | 0,9925 | 0,9695–1,0160 |
| pezzi / leggero | 0,9924 | 0,9924 | 0,9699–1,0002 |
| modello / completo | 0,9964 | 0,9959 | 0,9871–1,0103 |
| modello / leggero | 0,9966 | 0,9964 | 0,9885–1,0306 |

Le somme dei tempi totali danno appena −0,64% e −0,26% con resoconto
completo. Non basta a giustificare una tabella aggiunta all'istanza:
**filtro di copertura rimosso**, nessuna modifica al percorso DB conservata.

Diagnostico dopo il filtro, due milioni di espansioni: sulle quattro
radici V16_0W, V18_1W, P18_0W, P22_0W, letture realmente memorizzate
0,112–0,272/esp; hit con 4096 voci **6,4–8,6%** per la guida dei pezzi,
**10,9–19,3%** per il modello. La cache da 65536 voci sale solo a
11–27%; i checkpoint già pronti servono l'88–92% dei blocchi. Una cache
piccola eliminerebbe pochi ns/esp prima di pagarne hash e confronto:
linea fermata senza implementare una cache. Non riproposti batching o
prefetch delle foglie: poche letture memorizzate per valutazione, uscita
anticipata della quiete e limite condiviso rendono il lavoro speculativo
poco promettente. Nessun esperimento già scartato nel reader ripetuto.

### Chiusura: misura prima dell'intervento

Profilo non invasivo di P18_0W, pezzi, completo, due milioni: grafo
**231,5 ns/esp**, predecessori **14,7**, massimo punto fisso **14,7**,
minimi punti fissi **18,0**: il grafo vale l'**83%** della chiusura.
Lookup DB euristici 66,6 ns/esp, estrazione/resoconto 4,5. P14_0B con
modello, risolto, non esegue chiusure e paga 173 ns/esp di estrazione.
Il banco precedente non chiedeva certificati dei figli; il successivo
li include, come il gestore.

Esperimento successivo: riordinare i campi del nodo del grafo (40 invece
di 48 byte su x86-64), un solo sondaggio/inserimento nell'indice invece
di ricerca seguita da inserimento, riusare il prefisso della coda BFS
come ordine di visita. Il limite conta esattamente quel prefisso; dopo
la BFS la coda non cambia più. Nessun ordine, classificazione, punto
fisso, testimone o contatore cambia. Il normale comportamento di crescita
di FlatMap resta invariato. Script `costo_05_chiusura.sh`, 12 radici,
entrambe le guide, completo/leggero con certificati dei figli, ABBA.

Job inviato per questo esperimento: **36821**, cpu04 richiesto, 8 CPU,
20 minuti, 32 GiB. Il filtro DB è già rimosso dai sorgenti compilati.
Il risultato e la rete finale restano da acquisire.

### Esito chiusura: 36821, intervento conservato

Completato: **192 esecuzioni identiche**, 48 profili, certificati dei
figli inclusi. Selftest 280877/280877; **8 lavori con dump lab2 identici
in ogni byte** (dimensione esatta in `identico.log`). Nodo/carico nella
prima riga di `36821/job.log`; otto core fisici, ordine ABBA.

| Guida / resoconto | chiusura candidato/base, mediana (min–max) | totale mediano | somma totali prima → dopo |
|---|---:|---:|---:|
| pezzi / completo | **0,9277** (0,9071–0,9520), 9 casi | **0,9802** | 39,829 → 39,069 s |
| modello / completo | **0,9403** (0,9284–0,9763), 9 casi | **0,9861** | 39,925 → 39,356 s |
| pezzi / leggero | finale saltata al budget | 1,0003 | 28,866 → 28,889 s |
| modello / leggero | finale saltata al budget | 1,0007 | 30,136 → 30,173 s |

Ogni somma usa la media dei due passaggi per versione; le chiusure sotto
10 ms non entrano nei rapporti. La ricerca resta sostanzialmente uguale
(rapporti mediani 1,0000 e 0,9978 col completo). Si conserva l'intervento:
**chiusura −6–7%, totale del resoconto completo −1,4–2%**. Non si attribuisce
un guadagno al resoconto leggero: è nel rumore (circa +0,1%).

Estrazione senza modifiche: un solo caso per guida oltre 10 ms,
16,71 → 18,07 ms e 20,07 → 21,43 ms. Differenza assoluta circa 1,4 ms,
insufficiente a motivare un altro intervento; non è un'accelerazione
dell'estrattore. Il costo dei certificati dei figli è incluso nel totale.

**Quanto conta per il gestore raccomandato:** con `--resoconto leggero`
al budget non partono relatore, chiusura finale o estrazione dei certificati,
anche chiedendo quelli dei figli. Nel banco completo la chiusura assorbe
10,87/39,83 s (27,3%) e 9,69/39,92 s (24,3%) prima della modifica; questa
quota finale scompare nelle pause leggere. Restano le chiusure per stallo,
le prove realmente concluse e l'ultimo resoconto completo/finale. Non
estrapolare il −6–7% al tempo del gestore con pause leggere.

Il percorso per espansione non mostra un'altra opportunità neutra
abbastanza grande da giustificare un esperimento dopo questi dati:
stati dei figli e accessi alle tabelle restano dominanti; i tentativi su
layout, hash, cache dei successori e batch della classificazione hanno
già una storia negativa o dipendono dalle opzioni. Nessun nuovo codice
per queste linee è stato aggiunto. Il modello mantiene il costo proprio
delle caratteristiche e dei fattori; nessun valore viene approssimato.

Dettaglio 36821: carico iniziale **0,94 / 3,77 / 3,48**, sotto gli 8 core
richiesti. Dispersione mediana fra i due passaggi della stessa versione,
tempo totale completo: pezzi 0,46% baseline / 0,27% candidato; modello
0,40% / 0,32%. I dump confrontano esattamente **109222 byte**.

Separando gli esiti della baseline (media dei due passaggi, per guida):

| Guida / esito | casi | espansioni | totale completo | chiusura | estrazione radice | certificati figli | totale leggero |
|---|---:|---:|---:|---:|---:|---:|---:|
| pezzi / budget | 9 | 18 M | 38,540 s | 10,869 s | 0 | 1,00 ms | 27,585 s |
| modello / budget | 9 | 18 M | 38,572 s | 9,694 s | 0 | 1,02 ms | 28,797 s |
| pezzi / NON_PERDE | 2 | 608384 | 1,233 s | 0 | 24,44 ms | 62,60 ms | 1,225 s |
| modello / NON_PERDE | 2 | 497115 | 1,306 s | 0 | 27,79 ms | 79,35 ms | 1,292 s |

Un ulteriore PERDE_INDIZIO per guida termina in 47–56 ms senza chiusura.
Sui risolti i resoconti leggeri eseguono comunque l'estrazione normale:
non sono scorciatoie per le prove. Con figli inclusi, il profilo di
P14_0B/modello attribuisce 323,9 ns/esp alla sezione estrazione/resoconto;
questa include scrittura e autoverifica. Non si è eliminato alcun controllo.

Rete finale inviata: **36822**, cpu04, 24 CPU, 60 minuti, 96 GiB,
`costo_06_rete.sh`: usa integralmente `gestore3_04_finale.sh`, poi confronta
nuovamente i dump fra baseline e il binario appena verificato. Nessun
tempo della rete sarà usato come misura di velocità.

## Riproduzione

Tutti i comandi da PowerShell nella radice autorizzata, un job per volta:

```powershell
$env:SOL_FULLDB='1'; $env:SOL_HOST='cpu04'
& 'C:\Program Files\Git\usr\bin\bash.exe' scripts/cluster/sol_job.sh costo 4 20 16 solver/cluster_jobs/costo_01_profilo.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
& 'C:\Program Files\Git\usr\bin\bash.exe' scripts/cluster/sol_job.sh costo 8 20 32 solver/cluster_jobs/costo_05_chiusura.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
& 'C:\Program Files\Git\usr\bin\bash.exe' scripts/cluster/sol_job.sh costo 24 60 96 solver/cluster_jobs/costo_06_rete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

01 ricostruisce la baseline archiviata e vi sovrappone soltanto i timer e
il test delle caratteristiche, senza le ottimizzazioni di produzione;
congela i binari in `$BUILD/bin`. 05 confronta quel riferimento con i sorgenti
attuali. Per ripetere il negativo di copertura, usare 02 (8 CPU, 25 minuti,
32 GiB) dopo 01: `costo_prepara.py` lo ricostruisce **solo nello scratch**.
03/04 documentano le riprese del banco durante questa sessione. Lo script
di preparazione è stato aggiunto dopo le misure per conservare la
riproducibilità del negativo, senza lasciare il filtro nel lavoratore.

Le impronte dei binari misurati sono in `36820/binari.sha256` e
`36821/binari.sha256`; baseline Release **c151484c13e39d61aadab0c32b95e9dce996ee2a9296192598933f3cbe4ad1f7**.
I JSON conservano ogni contatore e i due passaggi per versione; `blocco_*`
permette di recuperare anche un banco interrotto. Nei confronti fra build
si usa la normalizzazione di `raccomandate` per generatore, tempi e memoria;
nelle continuazioni della rete vale invece la normale identità byte per byte.

## Verifica finale del codice conservato: 36822

cpu04, carico iniziale **0,43 / 2,95 / 3,45**, 24 CPU. Script richiesto
`manager/bench/cluster/gestore3_04_finale.sh` eseguito integralmente:
**RETE VERDE**, **REVISIONE VERDE**. Compilazioni Release e ASan+UBSan
senza avvisi. Nessun processo rimasto riportato dal job.

Solver **18/19**: l'unica eccezione è `ablazione_A`, esattamente quella
ammessa dal driver e già nota: **16/20, 13/20, 13/20**, **229/229** risolti
nei due modi. Nessun test indebolito. Passano `contatori_benchmark`
(opzioni spente), i riferimenti conservati di `raccomandate`, `lab2`,
`continuazione`, `resoconto_leggero`, `tabella_review` e tutti gli altri.
Il gestore passa nei nove modi della rete e nel decimo con anticipo;
tutti i riproduttori hanno l'esito atteso sul gestore iniziale e su quello
attuale. **ASan+UBSan 5/5**, nessuna segnalazione.

Selftest **280877 controlli, zero fallimenti**, anche sotto sanitizer.
Nel log sanitizer: **373 continuazioni** uguali al lavoro da capo e altre
**161** nel test dei resoconti leggeri. Il confronto separato sul binario
finale verifica **8 lavori / 109222 byte** di dump lab2 identici alla
baseline, oltre ai normali file normalizzati soltanto per la provenienza.

SHA-256 del solver finale:
`5cc1181d5caf685dfc7f26cf9233d33f9ea42387fde3508bc76c93c2a24f9cad`.
Nessuna modifica a `egdb/` o al suo percorso di lettura di produzione;
i contatori EGDB sono abilitati soltanto nella build diagnostica del solver.

Controllo aggiuntivo avviato con `costo_07_certificati.sh`: verifica fidata
dei certificati di V14_0B e P14_0B, entrambe le guide, figli inclusi;
controllo sintattico della ricostruzione nello scratch del negativo DB.

**Esito 36825:** cpu04, carico **0,62 / 1,38 / 2,58**, 4 CPU. Quattro
lavori risolti (V14_0B e P14_0B, pezzi e modello), **otto certificati tutti
VALIDO**, radici e figli. Ricostruzioni baseline/negativo nello scratch
entrambe accettate da g++ 13.3 con `-Wall -Wextra`, senza avvisi; tutti i
nuovi script Python passano il controllo sintattico. Nessun timing usato.
Per ripeterlo, stesso wrapper/cartelle, 4 CPU, 8 minuti, 16 GiB e script
`solver/cluster_jobs/costo_07_certificati.sh`, dopo 06.

Le continuazioni sanitizer esercitano anche **24 pause nella chiusura**,
**65 con PEND**, il grafo ancora vivo dopo il rilascio dello stack e tre
pause in chiusura durante la crescita. Certificati accettati dal checker:
216 nel test di continuazione e 196 nel test dei resoconti leggeri.

## Limiti residui e consegna

- Tempi su cpu04, otto processi e budget di due milioni per caso; nessuna
  promessa sui lavori da cento milioni, sulla saturazione di 28 core o
  sul tempo complessivo di un gestore parallelo.
- Il guadagno riguarda soprattutto i resoconti completi al budget. Con
  pause leggere non migliora la ricerca; l'estrattore resta invariato.
- Il profilo separa indice, finish e costruzione dei checkpoint, non le
  miss hardware DRAM/TLB dalla decodifica. Il diagnostico completo è
  invasivo e serve per attribuzione e frequenze, non per misurare speedup.
- Il controllo nel dump lab2 resta parziale; il nuovo selftest verifica
  tutte le caratteristiche indipendentemente. Nessun difetto di valore
  della seconda iterazione trovato.

Modifiche lasciate non commesse soltanto in `solver/` e in questo documento;
nessuna modifica agli altri moduli. Nessun processo di lavoro lasciato
attivo. Nessun download, installazione, commit o operazione sui rami.
