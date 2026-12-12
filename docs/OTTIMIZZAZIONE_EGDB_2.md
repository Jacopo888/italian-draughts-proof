# Seconda ottimizzazione: database completo, 2–10 pezzi

Il miglior risultato conservato è una directory condivisa che porta dal
rango direttamente al codice Tunstall, con una copia della directory su
pagine anonime grandi e prefetch di due linee dei dati. Sul completo riduce
il costo del lotto di figli da **100,4 a 69,8 ns** a un thread e aumenta il
throughput a 28 thread da **178,09 a 234,41 milioni di lookup/s**: fattori
1,44 e 1,32. Non è stato trovato un guadagno di parecchie volte, né una
configurazione più veloce che rispetti la prenotazione di memoria di quattro
job simultanei sul nodo da 503 GiB. Per quel caso resta consigliato il
percorso precedente; l'acceleratore è un'opzione esplicita per job con più
memoria disponibile.

Il lettore resta non fidato: `egdb_raw` decide la correttezza. Sono cambiati
soltanto `egdb/` e questo documento. Nessuna modifica a `core/`, `egdb_raw/`
o `solver/`; nessun commit. Il wrapper presente nel worktree è la versione
fornita dal coordinatore, senza patch di questa revisione.

## Misure finali

Job **36574**, cpu04, Xeon Gold 6238R, g++ 13.3.0, build native. Prima riga
del log: carico **0,03 / 0,08 / 0,86**, nessun altro job all'invio. Confronti
baseline/candidato nello stesso job, ordine invertito nel secondo turno,
tre turni di tre ripetizioni. Le tabelle riportano la mediana delle tre
mediane, da tempo reale. I carichi di un minuto all'inizio delle invocazioni
del confronto erano 1,03–4,20; quelli per ogni ripetizione sono nei TSV.
Il carico residuo comprende i precedenti test a 28 thread dello stesso job.

I dati sono **caldi**: CRC sequenziale del completo, lettura sequenziale
2–8 e ripetizioni prima delle mediane. Nessuno svuotamento della cache del
sistema. Le prove fredde non sono confronti del kernel: nel primo job il
ctest freddo della baseline costò 3.228,60 s, il successivo caldo 113,09 s.

«Foglie» genera successori per nodo, conserva quelli nel range richiesto,
senza prese da entrambi i lati e con almeno una mossa legale; chiama
`lookup_batch()` una volta per lista. I semi e gli input sono identici fra
eseguibili. È un carico sintetico di successori, non una traccia del solver.
Nel profilo completo circa il 52,06% dei figli legge dati compressi; il
resto termina prima, soprattutto con `NotStored`. I ns sono per **tutti** i
figli classificati, non soltanto per quelli con un valore memorizzato.

| Foglie, configurazione finale 64 + copia THP + prefetch 2 | Baseline | Finale | Fattore |
|---|---:|---:|---:|
| 9–10 pezzi, 1 thread, ns/figlio | 100,4 | 69,8 | 1,44 |
| 9–10 pezzi, 28 thread, milioni/s | 178,09 | 234,41 | 1,32 |
| 2–8 pezzi, 1 thread, ns/figlio | 99,7 | 68,2 | 1,46 |
| 2–8 pezzi, 28 thread, milioni/s | 184,22 | 244,99 | 1,33 |
| 9–10, vecchio carico search, ns/figlio | 99,9 | 70,0 | 1,43 |
| 2–8, vecchio carico search, ns/figlio | 100,2 | 67,2 | 1,49 |
| 9–10, casuale in lotti di 16, ns | 118,9 | 77,1 | 1,54 |
| 2–8, casuale in lotti di 16, ns | 114,3 | 77,6 | 1,47 |

Ogni alternativa ha la propria baseline alternata nello stesso turno:

| Alternativa, foglie | Completo 1 thread, ns baseline → candidato | Completo 28 thread, milioni/s | 2–8 1 thread, ns | 2–8 28 thread, milioni/s |
|---|---:|---:|---:|---:|
| 64, copia THP, prefetch 1 | 102,3 → 74,9 | 177,63 → 216,48 | 103,5 → 70,2 | 184,17 → 234,07 |
| 64, copia THP, prefetch 2 | 100,4 → 69,8 | 178,09 → 234,41 | 99,7 → 68,2 | 184,22 → 244,99 |
| 512, file condiviso, prefetch 2 | 102,1 → 133,8 | 178,52 → 135,57 | 102,6 → 116,0 | 185,43 → 167,10 |

La densità 512 risparmia memoria ma allunga troppo la scansione: scartata
come configurazione consigliata. Il secondo prefetch migliora sia un thread
sia 28 thread, senza allargare l'indice: conservato come opzione, attivata
esplicitamente nella configurazione veloce. Il valore predefinito resta 1.

## Baseline, percorso di memoria e istruzioni

La baseline è `egdb/` al commit
`0e98985287b30a11499740cb3fc24fb56a730105`, archiviata in
`egdb/cluster_jobs/baseline2.tar.gz`. Il primo job l'ha congelata con le
dipendenze presenti in `$BUILD/frozen-egdb2-resume`, con build separata
`$BUILD/baseline2-resume`. Lo stesso harness di misura è compilato anche
contro questa libreria, senza modificare la baseline.

Il completo contiene 192 file, **126.138.249.158 byte compressi**, cioè
117,48 GiB. L'indice conta 30.798.768 voci di blocco; due flussi possono
condividere un blocco fisico. Dopo il rango combinatorio il percorso
precedente legge secchiello, inizio del blocco, linea dei checkpoint e dati.
Il catalogo e la permutazione sono già nella linea dei checkpoint. Queste
letture dipendono l'una dall'altra; ogni pagina da 4 KiB può inoltre
richiedere letture delle tabelle delle pagine. Non basta contare le sole
linee dei dati. Un lotto sovrappone più catene indipendenti.

Il profilo strumentato 36564 sul completo, indice 128, misura costi
**cumulativi** a un thread: solo rango 27,4 ns, rango più voce diretta
61,2 ns, più primo byte dei dati 138,0 ns, lookup scalare completo 196,3 ns.
Il lookup ripetuto su 64 posizioni calde costa 44,1 ns. Non sono componenti
additive del costo di 69,8 ns a lotti: mostrano quanto pesano gli accessi
dispersi rispetto alle istruzioni. Mancano contatori hardware per attribuire
percentuali separate a DRAM, TLB e distanza NUMA.

`objdump -drwC` delle librerie baseline/finale è conservato nei risultati.
Il compilatore native usa `bzhi` per il residuo e otto lunghezze indipendenti
per iterazione di scansione. La directory elimina dal percorso ordinario
le letture dei checkpoint; si torna ai metadati di blocco solo attraversando
un confine da 4 KiB. Non è stato aggiunto assembly: nessun kernel nuovo in
assembly ha dimostrato un vantaggio, e la differenza fra dati caldi e
dispersi indirizza prima agli accessi di memoria. Rimangono le varianti C++
portabile e native e i loro confronti con il reader fidato.

## Directory diretta e file condiviso

Ogni voce, **8 byte**, contiene offset del codice a 32 bit, distanza fra
inizio del codice e inizio dell'intervallo a 16 bit, catalogo/permutazione
a 16 bit. Un intervallo di posizioni ha ampiezza potenza di due: dal rango
si ricava la voce con uno shift. La pipeline a lotti diventa: rango e
prefetch della voce; lettura della voce e prefetch dei dati; scansione.
Ogni descrittore di sottofetta occupa una linea allineata da 64 byte; il
puntatore ai valori piani e quello alla directory condividono lo stesso
campo, per tipi di sottofetta distinti.

Il minimo ordinario è una linea della directory più le linee dei dati,
oltre al rango e al descrittore generalmente caldi. Non si garantisce una
sola linea di dati: la scansione può attraversarne più di una e anche un
confine di blocco. `direct_prefetch_lines=2` precarica la seconda linea se
resta nel flusso. `lookup_if_cheap()` conserva il percorso precedente e il
limite di 256 byte; la directory non impone un limite alla scansione.

`target_codes` sceglie intervalli corrispondenti a circa metà fino a tutta
quella quantità di byte compressi medi. La sola directory costa indicativamente
fra `8/target_codes` e `16/target_codes` byte per byte compresso, con variazioni
per arrotondamenti e sottofette. `target_codes=0` condivide soltanto le
tabelle precedenti e gli array piani. Il file contiene anche inizi,
cataloghi, secchielli, checkpoint pronti e valori a 2 bit fino a cinque
pezzi. È mappato in sola lettura e condiviso fra processi; gli array anonimi
sostituiti vengono liberati. Non sommare `direct_bytes` a
`accelerator_bytes`: la directory è già compresa nel secondo.

`accelerator_huge_copy=true` copia soltanto la directory in memoria anonima
con `MADV_HUGEPAGE`. Il kernel ha effettivamente fornito **21.944.320 KiB**
di AnonHugePages nel job finale. Non è una garanzia per altri nodi. La copia
appartiene al Database: condividere l'oggetto fra thread oppure aprirlo nel
padre prima di `fork`. Non farne 28 copie in processi indipendenti.
`accelerator_flat_huge_copy` e `accelerator_checkpoint_huge_copy` permettono
copie separate dei valori piani e delle tabelle precedenti; non sono attive
nella configurazione finale misurata.

Il costruttore riserva il file dove supportato, scrive un temporaneo,
completa `msync`/`fsync`, poi pubblica con `rename`. Controlla versione,
granularità, disposizione, dimensioni e opzioni. L'identità rapida include
testi `.idx1`, dimensioni, dispositivo, inode, mtime e ctime dei `.cpr1`.
Il tool controlla i CRC sorgenti con `egdb_raw` prima di costruire e registra
manifesto nell'intestazione e lista completa nel file `.manifest`:

`98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985`.

I sorgenti e l'acceleratore devono restare immutabili. L'apertura non
ricalcola i CRC: l'identità rapida non sostituisce la verifica dei byte.
Un'altra copia del database, anche identica ma con inode diversi, richiede
ricostruzione. Nessuna scrittura nell'area dei database.

## Memoria e costruzione

GB e MB qui sono decimali; GiB sono potenze di due. Costi reali del completo:

| Struttura | Byte | MB per GB compresso |
|---|---:|---:|
| Inizi, cataloghi e secchielli precedenti | 536.131.464 | 4,250 |
| Checkpoint, 64 byte per voce di blocco | 1.971.121.152 | 15,627 |
| Valori piani fino a 5 pezzi | 29.303.578 | 0,232 |
| Directory 64 | 22.470.951.144 | 178,145 |
| File 64 completo, include le tabelle sopra | 25.012.731.904 | 198,296 |
| Copia anonima della directory 64, arrotondata | 22.470.983.680 | 178,146 |
| Directory 128 | 11.235.476.072 | 89,073 |
| File 128 completo | 13.778.288.640 | 109,232 |
| Directory 512 | 2.808.869.768 | 22,268 |
| File 512 completo | 5.351.931.904 | 42,429 |

I 29,3 MB piani sono un costo del livello, non una crescita proporzionale
al database. I soli inizi/cataloghi costano circa 1,465 MB/GB; il resto
dei 4,250 MB/GB è soprattutto nei secchielli. I file includono intestazioni,
allineamenti e arrotondamenti. Su 2–8 il file 64 è 1.065.353.216 byte e la
copia privata 931.135.488; il file 512 è 251.658.240 byte.

Nel job 36574: CRC completo **263,291 s**, apertura sorgente **3,821 s**,
checkpoint a 28 thread dopo CRC **3,398 s**, costruzione/scrittura 64 su
disco locale **41,404 s**, 512 **14,739 s**. Un solo comando produce entrambi
i file in **330,471 s**, riusando apertura, CRC e checkpoint. Rapportati
ai 126,138 GB: CRC 2,087 s/GB, checkpoint 0,027 s/GB, directory e scrittura
64 0,328 s/GB, 512 0,117 s/GB. L'apertura, che comprende indici e valori
piani, costa complessivamente 0,030 s/GB; i due costi non sono stati isolati.
Sono rapporti di questa misura, non previsioni
per altri dischi. Il file condiviso evita di ricostruire questi array a
ogni apertura; il costo residuo comprende controllo della struttura,
mappatura, page fault e, se richiesta, la copia anonima.

La densità 32 fu fermata dalla quota di /work, senza misure di lookup.
Dopo l'introduzione di `$SCRATCH` si è misurata 64, senza insistere su 32:
la sua memoria sarebbe ancora meno compatibile con quattro job. Tutti i
file grandi del job finale sono stati costruiti sul disco locale e rimossi
dal wrapper a fine job. Il job **36584** ha rimosso soltanto i vecchi indici
di questa campagna da `$BUILD`, liberando circa 16,4 GB; binari e baseline
restano conservati. Nessun processo lasciato in background.

## Ricodifica e località: decisioni

Una copia a 2 bit di circa 6,7 bilioni di posizioni memorizzate costerebbe
circa 1,675 TB. L'inventario 36545 esclude le sottofette già costanti:

| Livello | Dati compressi, byte | Valori non costanti a 2 bit, byte |
|---|---:|---:|
| 8 pezzi | 4.442.514.695 | 71.093.357.136 |
| 9 pezzi | 13.814.864.952 | 249.968.316.978 |
| 10 pezzi | 107.363.887.046 | 1.344.791.157.342 |

Il livello 8 entra nella RAM del nodo. Il 9 entra come singola copia con i
dati originali, ma supera da solo il limite di 200 GiB del job costruttore.
Il 10 non entra in 503 GiB. Non sono state costruite queste rappresentazioni.

La variante selettiva `flat_men_only` appiattisce soltanto materiali senza
dame. Per una fetta normalizzata e un colore: 4 contro 4 richiede
241.788.751 posizioni, 60.447.188 byte; 5 contro 4, 998.568.024 posizioni,
249.642.006 byte; 5 contro 5, 3.956.576.472 posizioni, 989.144.118 byte.
Contare ogni colore presente per materiali asimmetrici. La sonda finale
trova soltanto **3.234 su 200.001 figli**, **1,617%**, senza dame: la variante
è scartata per questo carico prima di spendere tempo nella conversione.
Non è una misura della distribuzione reale del solver, che potrebbe differire.

Il supporto sperimentale è coperto dai confronti sintetici esaustivi.
`egdb_index_native DB FILE 28 64 men`, se usato, confronta **ogni posizione**
aggiunta con `egdb_raw::Database::lookup`, prima di pubblicare, e conserva
il manifesto. I cursori generano le posizioni, ma la risposta fidata usa
il lookup ordinario di raw. Questa campagna non ha costruito una ricodifica
men-only sul completo e non ne dichiara una velocità o un costo di build.

Il profilo 36564 trova, su 520.608 letture compresse, 324.841 blocchi distinti
fra fratelli, 352.639 voci dirette e 340.077 linee della directory. La
scansione visita 35.883.477 byte, **68,93 byte per risposta compressa** a
densità 128. C'è località utile, già in parte sfruttata dal lotto e dalle
cache hardware. Non è stata aggiunta una cache software: hashing e ricerche
per ogni figlio non hanno un vantaggio misurato. Non è implementato il
rango incrementale dal padre; richiederebbe anche un nuovo contratto per
materiale, orientamento e cambi di sottofetta, senza eliminare l'accesso
disperso ai dati. Nessun fattore di velocità viene attribuito a queste idee.

Memorizzare il primo codice nella voce eviterebbe i dati soltanto nel
10,46% delle letture compresse a densità 128; a 64 il conteggio è 17,73%.
Non è stato implementato. Non sono misurati copie NUMA per socket, binding
NUMA o copie su huge page dei dati originali: duplicare tutti i dati e le
directory contrasta con il budget dei quattro job. Le pagine della page
cache già presenti non cambiano socket soltanto impostando una politica
NUMA. Questi restano limiti, non ottimizzazioni dimostrate.

## Quattro job e processi

Distinguere memoria fisica condivisa e somma delle richieste al gestore.
Con pagine mappate tutte toccate, il minimo del percorso precedente è
**119,84 GiB per job**, prima di heap, tabelle delle pagine e solver.
Il file 512 porta il minimo a **122,46 GiB**, ma rallenta. Il file 128
senza copia richiede circa **130,31 GiB**. Il modo veloce 64 con copia
richiede almeno **161,70 GiB per job**. Quattro prenotazioni di quest'ultimo
superano 503 GiB. La memoria fisica di sorgenti, un file 64 condiviso e
quattro copie della directory sarebbe circa 224,48 GiB, ma il conteggio
conservativo per job imposto alla campagna non deduplica quelle richieste.

Per **4 × 28 lavoratori** la raccomandazione è quindi il percorso precedente,
`huge_pages=true`, un Database condiviso dai 28 thread e, se si vuole
preparare tutto, `prebuild_threads=28`. Una richiesta di circa 125 GiB lascia
solo circa 5 GiB per il resto del singolo job: controllare la memoria reale
del solver prima di assumere che quattro job completi entrino. Con processi,
aprire e precostruire nel padre prima di `fork`; aperture indipendenti
moltiplicano gli array anonimi e le tabelle delle pagine.
Con pagine sorgenti da 4 KiB, le sole PTE da 8 byte costano circa 1,953 MB
per GB mappato e interamente visitato: circa 235 MiB per spazio di indirizzi,
6,42 GiB per 28 processi. Anche dopo `fork` le tabelle delle pagine sono
distinte. Il minimo 119,84 GiB non comprende questo costo: quattro job da
28 processi con ogni pagina visitata non sono quindi garantiti da richieste
da 125 GiB. I thread condividono anche queste tabelle.

Non è disponibile
una misura separata del throughput del modo finale senza acceleratore:
la raccomandazione conserva l'architettura della baseline per il vincolo
di capacità, non dichiara un nuovo guadagno in questa modalità.

Per uno/due job con memoria sufficiente usare il modo 64 + copia THP +
prefetch 2. L'indice va costruito una volta e mappato dai lavoratori;
`$SCRATCH` dura quanto il job produttore, quindi non pubblicare un percorso
destinato a scomparire mentre altri job lo stanno aprendo.

È stato eseguito anche un controllo di contesa con 28 e 112 **processi**,
tutti limitati alle **28 CPU prenotate**, nel job 36574. Ogni figlio scalda
le proprie traduzioni prima della barriera. Nove campioni per modo:

| Processi su 28 CPU | Baseline, milioni/s, mediana [min–max] | 512 condiviso, milioni/s |
|---|---:|---:|
| 28 | 113,31 [106,80–128,25] | 108,47 [101,96–109,03] |
| 112 | 116,73 [110,89–118,21] | 101,99 [101,16–103,47] |

Gli input sono 8.000.001 figli di 1.675.643 nodi, checksum 27.600.692.
Ogni figlio ha completato con checksum corretto; tutti sono stati raccolti.
Il carico cresce fino a 64–94 nella prova sovrapposta a 112 processi, per
effetto della sovraprenotazione volontaria delle 28 CPU. Questi numeri sono
una prova di contesa, **non** una misura su 112 CPU libere e non un risultato
di quattro job reali. Non si usano per stimare quel throughput; la prova
richiesta di quattro job dedicati non entra nei limiti di 28 CPU del wrapper.

## Correttezza ed esiti dei job

Nessun test preesistente è stato ridotto. L'intero ctest comprende i due
unitari, i differenziali portabile/native da 5.000.000 di posizioni per
ingresso, secondo passaggio, ulteriore controllo senza array piani,
cursori esaustivi e stress concorrente. Gli unitari nuovi confrontano
esaustivamente directory, copie e variante men-only sulle fette sintetiche
2–3 con raw e rifiutano configurazioni incompatibili.

Il nuovo `egdb_db_tests[_native] full` controlla 5.000.000 di posizioni
9–10, distribuite su tutte le **51 fette normalizzate**, orientamenti e
tratti, ogni ingresso pubblico, poi ripete le stesse posizioni a caldo.
Gli errori dei lavoratori durante il prebuild vengono ora rilanciati al
chiamante dopo il join, anziché terminare il processo.

| Job | Nodo e carico iniziale | Esito |
|---|---|---|
| 36545 | cpu03, 1,03 | baseline 8/8; candidato senza acceleratore 8/8; full portabile/native, due passaggi, zero discrepanze; 32 fermato dalla quota |
| 36564 | cpu03, 0,26 | 128 + copia: 8/8; full portabile/native, due passaggi, zero discrepanze |
| 36574 | cpu04, 0,03 | codice finale, 64 + copia + PF2: 8/8 in 115,76 s; 512 + PF2: 8/8 in 114,49 s; full portabile/native per entrambi, 5 milioni × due passaggi, zero discrepanze |
| 36584 | cpu03, 0,02 | pulizia dei soli vecchi file derivati della campagna, completata |

Gli autocontrolli dei benchmark passano. Verificati anche i checksum fra
eseguibili di 2.304 righe di misura del confronto finale; nessuna divergenza.
Gli hash SHA-256 dei sorgenti del reader consegnati coincidono con quelli
misurati in 36574. Unitari locali portabile/native passati, un thread,
priorità bassa, senza database reale. I risultati sono in
`_cluster/egdb2/<job>/`; nessuna misura di cpu01 è usata. Il job 36510 fu
cancellato dal coordinatore; 36564 fu ritirato dal coordinatore dopo la
sostituzione del wrapper durante l'attesa. La patch di recupero proposta
è stata eliminata senza essere applicata.

Per completezza, 36564 aveva misurato 128 sul completo: 107,9 → 96,3 ns
con file, → 87,2 ns con copia; 28 thread 186,53 → 199,08 → 207,09 milioni/s.
Sul 2–8: 105,3 → 84,5 → 81,8 ns e 185,51 → 220,03 → 223,21 milioni/s.
Tre turni alternati di tre ripetizioni, carico iniziale delle invocazioni
1,25–3,77. La copia occupava 11.236.540.416 byte, realmente THP per
10.973.184 KiB. Il confronto prova l'utilità della copia in quel modo;
non isoliamo separatamente copia, THP e collocazione NUMA. La scelta di 64
si basa sul confronto abbinato finale, non sul rapporto fra job diversi.

## API e riproduzione

API precedenti compatibili a livello sorgente. Aggiunti in coda a `Options`:
`accelerator_path`, `accelerator_huge_copy`, `flat_men_only`,
`accelerator_flat_huge_copy`, `accelerator_checkpoint_huge_copy`,
`direct_prefetch_lines`. Aggiunti `Database::build_accelerator(path,
threads, target_codes)` e `MemoryReport::{accelerator_bytes,direct_bytes,
copied_bytes}`. L'API di costruzione diretta richiede al chiamante la verifica
dei sorgenti; il tool la esegue automaticamente. Nessuna modifica al solver.

Compilare l'applicazione sul nodo con `-DEGDB_NATIVE=ON`. Costruire su disco
locale, fuori dal database, e aprire così il modo veloce:

```sh
egdb_index_native "$DAMA_EGDB_FULL" "$SCRATCH/full-64" 28 64
```

```cpp
egdb::Options o;
o.accelerator_path = percorso_indice_64;
o.accelerator_huge_copy = true;
o.direct_prefetch_lines = 2;
auto db = egdb::Database::open(percorso_database, o);
// Un Database comune ai thread; una chiamata per la lista dei figli ammessi.
db->lookup_batch(figli, numero_figli, valori);
```

L'adattatore deve trattare le condizioni terminali ed escludere le prese
da entrambi i lati prima di usare una risposta come foglia. `NotStored` e
`NotCovered` non sono valori WLD. Nessun costo nuovo viene nascosto nel
solver. Per quattro job omettere le opzioni dell'acceleratore e impostare
eventualmente `prebuild_threads=28` prima di avviare i lavoratori.

Da PowerShell, riprodurre il confronto finale e tutta la rete di test:

```powershell
Remove-Item Env:SOL_HOST -ErrorAction SilentlyContinue
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb2 28 90 200 egdb/cluster_jobs/25_final.sh core egdb egdb_raw
```

Lo script 25 ora inizializza anche la baseline congelata se assente, senza
sovrascriverne una esistente. Il resto è lo script misurato. Usa `$SCRATCH`
per gli indici e `$BUILD` solo per sorgenti congelati e binari. Gli script
23/24 conservano la procedura storica su /work: **non rilanciarli** per la
campagna corrente. `summarize2.py CARTELLA_RISULTATI` legge i TSV e confronta
i checksum, senza accedere al database. `profile.tsv`, `loads.txt`,
`index-sizes.txt`, log dei test e assembly documentano i dettagli.

Per i soli unitari locali:

```powershell
wsl -e bash -lc 'nice -n 19 bash <home>/dama-sol-egdb2/egdb/cluster_jobs/local_unit2.sh'
```

Usare soltanto il wrapper, etichetta `egdb2`, un job alla volta. Oggi
`SOL_FULLDB=1` sceglie la copia verificata meno occupata fra cpu04/cpu05;
non fissare `SOL_HOST=cpu01`. Non si copia alcun database sul portatile.
