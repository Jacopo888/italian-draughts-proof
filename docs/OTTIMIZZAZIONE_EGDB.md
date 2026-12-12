# Ottimizzazione del lettore EGDB

Il lettore resta fuori dalla base fidata. Le risposte grezze devono coincidere
con `egdb_raw`; il risolutore deve ancora escludere le posizioni con prese
da entrambi i lati prima di usare WIN, LOSS o DRAW come foglie.

## Revisione

Il percorso casuale comprende diverse dipendenze seriali: rango, secchiello,
inizio del blocco, checkpoint, dati compressi. Il lotto per nodo è già la
scelta adatta al risolutore. Non occorre cambiare la sua interfaccia pubblica.

Il catalogo e la permutazione erano letti da una tabella separata anche dopo
aver letto la linea dei checkpoint. La parola di stato di quella linea ha
spazio per entrambi: bit 0 = pronta, bit 1..16 = metadati. La pubblicazione
resta release/acquire; i costruttori concorrenti scrivono valori identici
con operazioni atomiche. La tabella originale resta necessaria per costruire
le linee e per il decoder sequenziale.

L'indice combinatorio esegue cinque passi anche quando una maschera contiene
zero, uno o due pezzi. Sono state preparate una variante con contributi per
byte e una tabella di soli 16 elementi per le pedine nella prima riga.
Il conteggio dei pezzi e la validità non dipendono dall'ordine interno dei
bit di ogni gruppo di quattro: questo consente anche una prova che fonde
conversione di formato e ribaltamento.

Nel decoder sequenziale `out - next` poteva formare un puntatore prima
dell'oggetto di destinazione. Anche se gli accessi successivi tornavano nel
buffer, quella sottrazione non è definita dal C++. Gli offset ora sono
relativi all'inizio dell'intervallo richiesto. I test aggiungono intervalli
con inizio diverso da zero e buffer indipendenti.

Il benchmark stampava gli errori del controllo iniziale senza fallire.
Ora una discrepanza termina la misura con errore; vengono confrontati anche
i checksum delle implementazioni quando il numero di operazioni coincide.
I passaggi condizionali incompleti e i riferimenti campionati non vengono
confusi con passaggi completi.

## Primo confronto sul cluster

Job **36455**: baseline congelata dal commit
`e5e17746d7eebcbb851b66758b4df5ffb657dc37`, nodo `cpu02`, Xeon Gold 6238R,
g++ 13.3.0, `-march=native`. Otto test su otto passati, senza ridurre i
5.000.000 di posizioni del differenziale né le scansioni esaustive.
Il primo differenziale e il primo passaggio casuale hanno avuto molte
attese di I/O: distinguere sempre primo accesso e regime caldo.

Job **36457**, stesso processore e nodo: tre turni alternati; per ciascuno,
tre ripetizioni, un milione di posizioni, riferimento raw campionato su
20.000. La tabella riporta la mediana delle tre mediane, tempo CPU del
thread in ns per lettura. Ogni candidato include i metadati nella linea;
`control` li legge ancora dalla tabella separata. Tutti i controlli iniziali
hanno dato zero discrepanze e tutti i test unitari native sono passati.

| Variante | Casuale singola | Casuale lotto 16 | Ricerca singola | Ricerca lotto per nodo |
|---|---:|---:|---:|---:|
| Baseline congelata | 223,9 | 137,6 | 142,0 | 110,3 |
| Controllo con le sole correzioni e strumenti | 225,4 | 134,0 | 140,4 | 111,5 |
| Metadati nei checkpoint | 222,2 | 130,0 | 141,6 | 109,6 |
| Rango per byte | 217,4 | 130,3 | 139,6 | 105,6 |
| Tabella per i quattro bit della prima riga | 220,6 | 131,4 | 140,2 | 107,0 |
| Prefetch di quattro righe del segmento | 224,3 | 123,7 | 140,7 | 101,4 |
| Gruppi di otto | 221,0 | 138,9 | 138,9 | 110,6 |
| Conversione e ribaltamento fusi | 219,0 | 131,9 | 140,6 | 108,8 |
| Secchielli doppi | 222,6 | 127,2 | 141,1 | 109,2 |

Il vantaggio più netto è nel precaricamento dei dati del segmento.
Gruppi di otto sono scartati. I secchielli doppi consumano altri 14,56 MB
sui dati disponibili, circa 2,94 MB per GB: prima di adottarli serve un
vantaggio anche nella combinazione finale e sul carico per nodo. Le piccole
differenze sulla lettura singola non bastano da sole a scegliere una variante.

Job **36458**: confronto delle combinazioni, ancora tre turni alternati
con tre ripetizioni. `combo` comprende metadati nella linea, prefetch delle
quattro righe, rango per byte e tabella da 16 elementi. Le colonne sono
tempo CPU per lettura; gli intervalli grandi sono misurati separatamente.

| Variante | Casuale 2–8 singola / lotto | Ricerca 2–8 singola / lotto | Casuale solo 8 singola / lotto | Ricerca da 8 singola / lotto |
|---|---:|---:|---:|---:|
| Baseline | 227,9 / 138,2 | 140,4 / 111,7 | 357,2 / 173,5 | 206,8 / 149,8 |
| Solo metadati e prefetch esteso | 222,8 / 121,9 | 139,3 / 106,6 | 351,1 / 152,5 | 207,3 / 139,2 |
| combo | 224,6 / 123,2 | 139,8 / 104,7 | 351,5 / 148,8 | 203,1 / 136,8 |
| combo + conversione fusa | 217,0 / 117,8 | 130,1 / 100,9 | 344,3 / 145,7 | 200,5 / 134,2 |
| combo + riuso delle somme di coppie | 214,0 / 118,2 | 132,7 / 99,4 | 345,6 / 145,3 | 199,8 / 132,3 |
| combo + gruppi da 16 | 223,9 / 122,5 | 138,8 / 103,7 | 353,9 / 151,3 | 207,7 / 138,7 |
| combo + secchielli doppi | 225,4 / 121,9 | 138,5 / 104,6 | 355,5 / 146,7 | 204,4 / 137,9 |

La conversione fusa e il riuso delle somme sono selezionati per la verifica
finale insieme alla combinazione. La scansione somma già otto lunghezze in
quattro coppie: all'ultimo passo riusa quelle somme per scegliere la metà
e la coppia corrette con maschere, poi esamina al massimo due codici.
Non è una tabella a coppie di simboli e non aggiunge memoria.

I gruppi da 16 e i secchielli doppi sono scartati: il beneficio aggiuntivo
è piccolo o incoerente, soprattutto nel lotto per nodo. Restano gruppi da
32 e segmenti da 256 byte. Il rango per byte usa 24 KiB di costanti e tre
conteggi dei bit, senza costruire tabelle all'apertura; la tabella per i
quattro bit aggiunge 16 byte. Non è una crescita proporzionale ai blocchi.

## Lettura casuale e ricerca: confronto finale

Job **36460**, `cpu02`, baseline e versione ottimizzata alternate nello
stesso job. Cinque turni di tre ripetizioni per 2–8 pezzi, tre turni per
il carico a otto pezzi; mediana delle mediane del tempo CPU, ns per lettura.
Il riferimento raw legge qui **tutte** le posizioni, compreso l'ultimo
gruppo di successori che può portare il totale poco oltre il milione.
I checksum sono identici fra raw e tutti gli ingressi veloci.

Sono conservati i metadati nella linea dei checkpoint, il prefetch delle
quattro righe, il rango per byte dove è disponibile POPCNT, la tabella
da 16 elementi, la conversione fusa e il riuso delle somme nella scansione.

| Carico | Baseline | Nuova | Riduzione |
|---|---:|---:|---:|
| Casuale 2–8, singola | 256,4 | 244,2 | 4,8% |
| Casuale 2–8, prepare/finish | 224,9 | 213,6 | 5,0% |
| Casuale 2–8, lotto 16 | 151,2 | 125,8 | 16,8% |
| Ricerca 2–8, singola | 160,4 | 150,4 | 6,2% |
| Ricerca 2–8, lotto per nodo | 121,1 | 106,8 | 11,8% |
| Casuale solo 8, singola | 415,6 | 398,2 | 4,2% |
| Casuale solo 8, lotto 16 | 199,3 | 154,1 | 22,7% |
| Ricerca da 8, singola | 246,9 | 228,5 | 7,5% |
| Ricerca da 8, lotto per nodo | 171,2 | 136,2 | 20,4% |

Le oscillazioni fra turni sono maggiori con otto pezzi: per esempio il
lotto casuale nuovo va da 145,3 a 160,8 ns, quello base da 193,6 a 200,9.
Questi valori non vanno confrontati direttamente con quelli dei job
precedenti, nei quali il riferimento raw era campionato. Il vantaggio
riportato deriva sempre dal confronto nello stesso lavoro.

La scansione della fetta 2222, per posizione con i relativi successori,
passa da 753,7–754,5 a 703,5–704,5 ns usando il lotto per nodo.
Il breakdown separato trova l'indice nell'interfaccia raw a 33,8–35,5 ns
contro 29,6–30,5, e la lettura completa a 220–224 contro 206,9–207,6 ns.
Quel breakdown chiama ancora `Impl::locate` su maschere già convertite:
non misura direttamente il risparmio della conversione fusa dell'ingresso
`dama::Position`. I tempi completi delle tabelle invece lo comprendono.

## Portabilità e 28 lavoratori

Job **36463**, nuovo giro completo degli otto test, tutti passati. La build
portabile usa il rango a cinque passi se il compilatore non abilita
`POPCNT`. Confronto nello stesso job, ns CPU per lettura:

| Portabile | Casuale singola / lotto | Ricerca singola / lotto |
|---|---:|---:|
| Baseline | 286,2 / 175,3 | 184,0 / 144,3 |
| Forzando il rango per byte senza POPCNT | 279,6 / 167,3 | 202,9 / 141,8 |
| Default finale senza POPCNT | 285,6 / 155,1 | 175,3 / 135,7 |

La scelta evita una regressione nella ricerca e favorisce l'ingresso a
lotti. L'archivio statico native prima e dopo questa selezione ha esattamente
lo stesso SHA-256 (`0133b29d…cf415`): la scelta portabile non cambia il codice
native misurato nel job 36460.

A 28 thread nello stesso oggetto Database, tre turni alternati, cinque
ripetizioni da otto milioni di posizioni, milioni di letture al secondo
da tempo reale:

| Ingresso | Baseline | Nuova |
|---|---:|---:|
| Casuale, singola | 97,7 | 102,1 |
| Casuale, lotto 16 | 143,7 | 165,5 |
| Ricerca, singola | 141,0 | 151,1 |
| Ricerca, lotto per nodo | 174,9 | 194,0 |

Per i **28 processi separati**, ciascuno apre tabelle proprie. Tre turni,
28 semi distinti, sette ripetizioni su almeno 500.000 posizioni. Mediana
delle 84 mediane per processo, ns reali per lettura:

| Ingresso | Baseline | Nuova |
|---|---:|---:|
| Casuale, singola | 307,2 | 312,2 |
| Casuale, lotto 16 | 185,5 | 151,6 |
| Ricerca, singola | 188,7 | 175,9 |
| Ricerca, lotto per nodo | 142,8 | 122,3 |

Il casuale singolo non migliora in questo caso: la piccola regressione
è dentro una dispersione ampia (274–366 ns per la base, 260–347 per la
nuova). I lotti migliorano del 18,3% e 14,4%. Gli intervalli dei processi
non sono sincronizzati: non sommare queste velocità per dichiarare una
portata aggregata precisa. L'intera esecuzione, con aperture, generazione,
controlli raw e tutti gli ingressi, passa da una mediana di 8,61 a 8,07 s.

Il massimo RSS mediano per processo è 3.641 MiB base e 3.641 MiB nuovo.
Include pagine dei file condivise, anche mappate due volte dai lettori raw
e veloce nel benchmark: sommare gli RSS sovrastima fortemente la memoria
fisica. Le tabelle private per blocco mantengono le dimensioni precedenti.
Non è stata forzata una politica NUMA o un'affinità; la maschera consentita
dal job era 0–111, i lavoratori attivi richiesti erano 28.

## Cursore e controllo della correzione C++

Nel job 36460 alcuni passaggi di pochi millisecondi suggerivano un
rallentamento del cursore. Il job **36464** lo ricontrolla con tre turni
alternati di cinque ripetizioni e fino a **30 milioni** di posizioni per
fetta. Confronta la baseline, la versione mantenuta con offset relativi
e un esperimento con puntatore di uscita che avanza nel buffer.

Mediane del tempo CPU, ns per posizione:

| Fetta | Cursore base | Cursore mantenuto | Cursore con puntatore mobile | Soli valori base / mantenuta |
|---|---:|---:|---:|---:|
| 1111 | 6,5 | 7,8 | 5,4 | 1,9 / 1,6 |
| 1211 | 4,0 | 4,0 | 4,0 | 1,1 / 1,0 |
| 1212 | 3,2 | 3,2 | 3,3 | 0,9 / 0,9 |
| 2212 | 3,4 | 3,4 | 3,5 | 1,0 / 1,0 |
| 2222 | 3,3 | 3,3 | 3,4 | 0,9 / 1,0 |

La fetta 1111 contiene solo 661.200 posizioni: resta un passaggio breve,
con mediane per turno da 6,3 a 9,2 ns nella baseline, da 6,3 a 8,0 nella
versione mantenuta e da 5,4 a 9,0 nell'esperimento. Non emerge una regressione
sistematica sulle fette grandi. Il puntatore mobile è **scartato**: non dà
un vantaggio stabile. La correzione che mantiene tutti i puntatori dentro
il buffer resta, con gli offset relativi già descritti.

Anche l'esperimento passa tutti gli otto test completi. Il suo codice è
confinato alla copia creata dallo script `05_cursor.sh`; non aggiunge un
interruttore o codice morto al lettore consegnato. I quattro file di
produzione `src/*.cpp` e `src/internal.hpp` coincidono byte per byte con
gli SHA-256 registrati dal job **36463**, che ha provato tutti i default
con il differenziale completo, cursori e stress concorrente.

## Memoria e database completo

Per un GB decimale di dati compressi, circa 244.141 blocchi:

| Struttura | Costo indicativo per GB di dati |
|---|---:|
| Inizi dei blocchi e metadati, 6 byte/blocco | 1,465 MB |
| Checkpoint, 64 byte/blocco | 15,625 MB |
| Secchielli | da misurare sul contenuto; dipende dalla compressione |
| Array piani fino a 5 pezzi | costo fisso del livello, non proporzionale ai GB |

Sui file disponibili: 4.959.497.160 byte mappati, 1.211.142 voci di blocco,
21.851.368 byte di indice complessivo, 77.513.088 byte di checkpoint e
29.303.578 byte di array piani. I secchielli occupano circa 14,56 MB,
2,94 MB per GB di dati; inizi, metadati e descrittori circa 1,47 MB per GB.
La duplicazione dei metadati nella parola di stato non aggiunge byte né
una scansione: li pubblica durante la costruzione già necessaria.

Un blocco fisico condiviso da due flussi compare due volte negli indici:
le formule sono approssimazioni; `Database::memory()` conta le voci reali.
Le allocazioni anonime sono arrotondate a multipli di 2 MiB. I byte riportati
dall'API sono utili, non una misura esatta di RSS o PSS.

Con 117 GB, i soli checkpoint completi valgono circa 1,83 GB per processo,
circa 51,2 GB per 28 processi indipendenti. I dati `.cpr1` sono già condivisi
nella page cache; le tabelle anonime non lo sono. Dopo `fork` le linee
precostruite possono restare condivise per copia su scrittura, purché il
padre apra e precostruisca il database prima di creare i lavoratori e questi
non ricostruiscano linee. Questo non vale per processi avviati separatamente.

Per questi ultimi resta consigliabile un file di checkpoint immutabile
condiviso. Occorrono versione del layout, granularità, ordine delle
sottofette e identità del contenuto verificato, costruzione temporanea e
pubblicazione atomica. Il manifesto di `egdb_raw` descrive nomi, dimensioni
e CRC attesi: da solo non verifica i byte dei `.cpr1`. Non va usato come
garanzia contro un file modificato mantenendo la stessa dimensione.

La costruzione completa legge una volta tutti i byte compressi e scrive
64 byte per voce di blocco; quella pigra paga una scansione di 4096 byte al
primo accesso. Non si estrapola una durata per 117 GB dai soli dati 2–8.

Nel job 36463, dopo una lettura sequenziale dei `.cpr1` per portarli in
memoria, l'apertura con prebuild a 28 thread costa **0,399 s base e 0,400 s
nuova**, mediane di tre aperture alternate, inclusi parser e array piani.
Pubblica circa 77,5 MB di checkpoint per 4,96 GB compressi. È il costo a
dati residenti; il prebuild a due thread del job 36460, con pagine ancora
da leggere, aveva impiegato 100,2 s. Il confronto non separa numero di
thread e I/O. Per il prebuild freddo di 117 GB conviene prima una lettura
sequenziale o la verifica completa del lettore fidato: le mappature del
lettore veloce hanno `MADV_RANDOM`, che non favorisce il primo passaggio
sequenziale. Non sono state svuotate cache di sistema.

La collocazione NUMA dipende dal primo accesso, sia per la page cache sia
per le tabelle. Va confrontata sulla ricerca vera; l'interleaving non va
attivato automaticamente, viste le precedenti misure del cluster.
`MADV_HUGEPAGE` sulle tabelle è una richiesta al kernel, non la garanzia che
le pagine grandi siano state assegnate. Pagine grandi per i file richiedono
un ambiente adatto e una misura separata; questa revisione non copia né
ricodifica i dati.

Il prefetch di quattro righe richiede più traffico di memoria di quello di
due, anche quando la scansione termina presto. Con 117 GB e una quota
maggiore di letture compresse, ricontrollare `EGDB_PREFETCH4=0` contro il
default, a 28 processi e con la collocazione NUMA prevista. Le misure
attuali dimostrano il vantaggio sui file disponibili, non un guadagno
garantito della stessa entità sul database completo.

Non sono stati ripetuti gli esperimenti già scartati sulle grandi tabelle
a coppie di simboli, sui gather SIMD o sulle cache di interi blocchi
decodificati. Una cache di posizioni esatte avrebbe senso dopo aver
misurato le ripetizioni reali del risolutore: aggiungere hash e tag a ogni
lettura senza conoscere il tasso di riuso può peggiorare i lotti.

Un indice incrementale non è una semplice correzione per la casella mossa:
spostare una pedina cambia anche i ranghi dei pezzi che la seguono, e una
presa o promozione può cambiare fetta e normalizzazione. Richiede uno stato
del padre più ricco del solo indice. Non viene aggiunto all'API prima di
misurare il risparmio sul percorso reale del risolutore.

## Controlli e limiti già presenti

`lookup_if_cheap` controlla se questo oggetto ha costruito la linea, non se
il kernel conserva ancora la pagina in RAM. Con l'opzione sperimentale
`experimental_checkpoints=false` la funzione percorre invece il blocco
senza applicare quel criterio: evitare quella combinazione nell'uso reale.
La firma e il comportamento preesistenti sono conservati.

I metodi di cursore e interrogazione delle fette assumono un `Color` valido;
un cast arbitrario può indicizzare fuori dall'array dei due colori.
Anche il lato di `dama::Position` deve rispettare il contratto di `core`:
la conversione preesistente interpreta ogni valore diverso da BLACK come
WHITE. L'overload che accetta `egdb_raw::Position` verifica invece il colore.

`prebuild_checkpoints` non trasporta le eccezioni dei thread al chiamante:
un errore di formato in un lavoratore può terminare il processo. Il problema
non riguarda i file reali verificati, ma merita una correzione separata se
si vuole promettere `FormatError` anche per il prebuild parallelo su dati
corrotti. Non sono state trovate discrepanze del formato sui dati disponibili;
9 e 10 pezzi restano da validare sui file effettivi.

## Riproduzione

Usare esclusivamente `scripts/cluster/sol_job.sh`, etichetta `egdb`, dalla
radice di questa copia di lavoro. Gli script sono in `egdb/cluster_jobs/`.
`01_baseline.sh` conserva `core`, `egdb_raw`, `egdb` sotto
`$BUILD/frozen-20261113` e non sovrascrive quella copia. Le misure successive
usano sempre `$BUILD/baseline`, alternato con i candidati nello stesso job.

`baseline.tar.gz` contiene i soli sorgenti originali di `egdb/`, estratti
con `git archive` dal commit indicato sopra (42.703 byte). Permette al primo
script di ricreare la baseline anche partendo dalla copia già ottimizzata.
I candidati degli script 02 e 02b impostano esplicitamente tutti gli
interruttori: i nuovi default non cambiano di nascosto il singolo esperimento.

Da PowerShell, un comando per volta, aspettando che il wrapper restituisca
il risultato prima del successivo:

```powershell
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 25 12 egdb/cluster_jobs/01_baseline.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 15 12 egdb/cluster_jobs/02_experiments.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 15 12 egdb/cluster_jobs/02b_combinations.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 25 12 egdb/cluster_jobs/03_final.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 28 12 32 egdb/cluster_jobs/04_scaling.sh core egdb egdb_raw
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh egdb 2 12 12 egdb/cluster_jobs/05_cursor.sh core egdb egdb_raw
```

I risultati originali sono in `_cluster/egdb/36455`, `36457`, `36458`,
`36460`, `36463`, `36464`. `summarize.py` legge soltanto i TSV restituiti
e raggruppa le mediane; per esempio, da WSL:

```sh
nice -n 19 python3 egdb/cluster_jobs/summarize.py _cluster/egdb/36463 'process-*.tsv'
```

Per i soli test locali senza database:

```powershell
wsl -e bash -lc 'nice -n 19 bash <home>/dama-sol-egdb/egdb/cluster_jobs/local_unit.sh'
```

Sono passati entrambi gli unitari locali, inclusi i nuovi confronti del
rango per byte, i 16 sottoinsiemi della prima riga, il lotto vuoto e i
buffer indipendenti con inizio di decodifica non nullo. Nessun test è stato
indebolito o eliminato; nessuna misura prestazionale proviene dal portatile.

## Uso dal risolutore e limiti

L'API pubblica e i default di `Options` sono invariati. Compilare la
libreria con `-DEGDB_NATIVE=ON` sul nodo di esecuzione e chiamare
`lookup_batch(posizioni, numero, valori)` una volta per lista di successori.
L'adattatore deve applicare le proprie condizioni terminali e controllare
le prese da entrambi i lati prima di usare i risultati come foglie.
Può raccogliere in un vettore contiguo i figli che superano quei controlli,
conservando la corrispondenza con la lista originaria.

`lookup_checked` conserva le due chiamate a `core::has_capture`: questa
copia non contiene il nuovo helper `has_capture_either_side`. Il percorso
raw a lotti non dipende da quel helper e resta utilizzabile dall'adattatore
che sta integrando il `core` aggiornato.

I file reali a 9–10 pezzi non sono disponibili: le prove di rango e
unrank li coprono geometricamente, ma non convalidano la loro decodifica
effettiva. Il carico di ricerca è sintetico, non una misura dell'intera
classificazione del risolutore. I vantaggi sui lotti sono ripetuti su un
thread, 28 thread e 28 processi; le scelte NUMA, il file condiviso di
checkpoint e le pagine grandi per i dati restano da misurare sul database
completo. Non sono emerse risposte diverse da `egdb_raw` né nuove
contraddizioni nel documento del formato.
