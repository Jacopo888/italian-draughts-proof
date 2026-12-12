# Profilo della catena intera: gestore, lavoratori, certificati, verificatore

Registro del 14 novembre 2026. Misure soltanto sul cluster, con
`scripts/cluster/sol_job.sh`, etichetta `catena`, un job per volta, nodo con il
database completo 2–10 pezzi (`SOL_FULLDB=1`). Codice cambiato: `manager/`
(gestore e strumenti di misura in `manager/bench/`) e, nel risolutore, un solo
blocco nuovo in `solver/src/main.cpp` (il sottocomando `servizio`). Nessuna
modifica a `verify/`, `core/`, `egdb/`, `egdb_raw/`, `solver/src/search.cpp`.

## In breve

- **Il mini-pilota** (sezione 1): il gestore minimo con 28 slot su un nodo,
  il risolutore nel build di produzione, il verificatore fidato e il database
  2–10, su posizioni a 12–13 pezzi raggiunte con gioco plausibile dall'inizio,
  entrambi gli obiettivi, con e senza `--iniz mobilita`. Insieme fisso in
  `manager/bench/minipilota*.txt`; tutto riproducibile (sezione 11).
- **Prima delle correzioni il nodo lavorava all'1%.** Con il database a 10
  pezzi **aprirlo costa più che lavorare**: 3,2 s e 0,75 GiB di indice privato
  per ogni processo del risolutore, 4,1 s per ogni chiamata del verificatore,
  3,3 s per ogni classificazione del gestore. Un lavoro con B0 = 10^5
  espansioni cerca per 0,2–0,7 s. Il gestore controllava i certificati uno alla
  volta (4 s ciascuno, quasi tutto apertura del database) dentro il suo ciclo,
  e intanto non raccoglieva né lanciava: nel mini-pilota di base l'**1%**
  del tempo dei lavoratori era ricerca, quattro obiettivi su sei non si
  chiudevano entro il limite (3–5 minuti).
- **Correzioni** (sezione 4, tutte nel codice non fidato, nessuna cambia lavori,
  fatti o certificato della radice — verificato: stessi certificati della
  radice, byte per byte, in tutte le configurazioni): lavoratori figli di un
  processo che ha già aperto il database (`dama_solver servizio`, fork
  server); verifiche negli slot e non nel ciclo del gestore; certificati dei
  figli controllati solo per i nodi del grafo superiore; niente database per
  i certificati che non lo usano; pacchetto della composizione ridotto alla
  chiusura; lancio anticipato facoltativo dei tentativi successivi.
- **Effetto** sul mini-pilota di base (sei obiettivi, stessi 1 282 lavori):
  tutti chiusi in **357 s** invece di 713 s (solo correzioni del gestore) e
  invece di «due su sei in 25 minuti» prima; tempo-slot dei lavori da
  7 267 a 1 384 s; ricerca dal 13% al **69%** del tempo dei lavori; memoria del
  nodo (PSS) da 44 a 28 GiB. Velocità del nodo sugli obiettivi m1–m3
  (espansioni divise per la durata dell'esecuzione): 0,02–0,03 milioni/s
  prima, 0,21–0,34 con le sole correzioni del gestore, 0,42–0,63 dopo.
- **Che cosa resta** (sezione 9, lista ordinata): (1) **il verificatore apre il
  database a ogni certificato**: ora le verifiche consumano il **206%** della
  CPU dei lavori e, poiché stanno sul percorso critico fra un'onda e la
  successiva, lasciano liberi il 54% degli slot «fra le onde» — la correzione
  è un modo di servizio in `dama_verify` (codice fidato: proposta precisa
  in 9.1); (2) l'azzeramento delle pagine della tabella da 4 GiB per ogni
  lavoro breve (73% della CPU dei lavori è tempo di sistema); (3) la barriera
  fra le onde e i tentativi che ricominciano da zero (l'89% delle espansioni
  è di lavori IGNOTO ripetuti o divisi); (4) il disco: 0,5–1,3 GB e fino a
  370 000 file l'ora per job, cioè la quota di `/work` in meno di un giorno
  con quattro job: lo stato deve stare sul disco locale del nodo o su
  `/beegfs`, con potatura e compressione (si tiene il 2–5% dei byte).
- **Granularità** (sezione 8): su un obiettivo che un lavoro solo risolve in
  12 s, il gestore con B0 = 10^5 impiega 135 s e 45 volte le espansioni; con
  B0 = 10^4 non chiude in 5 minuti. Lavori lunghi (B0 ≥ 10^6) e più tentativi
  prima di dividere. Una tabella da 256 MiB invece di 4 GiB, per lavori brevi,
  divide per tre la CPU dei lavori senza cambiare il certificato della radice.
- Job: **36599** (build, costi unitari, esplorazione), **36602** (equivalenza
  di `servizio`, mini-pilota prima/gestore/dopo), **36604** (obiettivi grandi,
  granularità, tabella piccola, anticipo), **36606** (una variante poi tolta e
  i test del gestore), **36609** (i test del gestore sul codice finale, in tre
  modi). Il 36601 si è fermato dopo il confronto per un
  falso negativo dello script (sezione 4.1).

**Avvertenza sul carico.** Nei job 36602 e 36604 il nodo cpu04 era condiviso
con un job di 28 processi di un altro agente (laboratorio, `lab1`): carico
30–50 su 112 thread hardware. Ognuno dei due job aveva core fisici propri (il
nodo ne ha 56), ma la banda di memoria e la cache sono condivise: i tempi
assoluti sono pessimisti di qualche decina per cento (in OTTIMIZZAZIONE_RISOLUTORE_3
28 processi andavano al 78% della velocità di uno solo). I rapporti fra
configurazioni sono di 2–50 volte e non dipendono da questo; le configurazioni
sono state misurate in sequenza nello stesso job. Nel job 36599 (costi unitari)
il carico era 5–13, nel 36606 7–22.

## 1. Il mini-pilota

**Che cosa gira.** Per ogni obiettivo di una lista: `dama_gestore crea` (radice,
obiettivo, B0, R, D, database 2–10, `--opzioni-lavoratore "--mib-tabella 4096
[--iniz mobilita]"`), poi `dama_gestore esegui --processi 28 --traccia ...`
fino alla chiusura della radice o al limite di tempo (poi `SIGTERM`: il gestore
si ferma con il codice 5 e uccide i lavoratori). Il gestore lancia i lavori
(`dama_solver risolvi` o i figli di `dama_solver servizio`), raccoglie le
cartelle, controlla i certificati con `dama_verify cert --db kingsrow2`,
compone il certificato della radice e lo controlla per intero. Tutto sul disco
locale del nodo (`$SCRATCH`). Strumenti (`manager/bench/`):

| File | Ruolo |
|---|---|
| `genera_posizioni.py` | posizioni candidate: partite seminate dalla posizione iniziale con una politica plausibile (tre semimosse di materiale), tenute le posizioni quiete (nessuna presa per nessuno dei due lati) con 11–13 pezzi, materiale pari (±1 pezzo, ±1 dama); 80 partite, 84 posizioni in `candidati.txt` |
| `esplora.py` | ogni candidata come lavoro singolo (10^7 espansioni, due obiettivi, due inizializzazioni), con CPU e memoria per processo, e ogni certificato controllato con il suo costo |
| `minipilota.py` | il mini-pilota: `crea` + `esegui --traccia`, campioni ogni 2 s di memoria (RSS, PSS, privata, condivisa da `/proc/<pid>/smaps_rollup` dell'albero dei processi del gestore), carico e CPU del nodo, ogni 20 s byte e file della cartella di stato |
| `analizza.py`, `tabelle.py` | la ripartizione: fasi dei lavori, avvio fuori dal lavoro, verifiche, fasi del gestore, slot liberi e perché, lavoro ripetuto e non usato, disco, memoria |
| `confronta_servizio.py` | `servizio` contro `risolvi`: stessi file, e il costo di ciascuno |

**Le posizioni.** L'esplorazione (job 36599, 336 lavori singoli, tutti i
1 202 certificati `VALIDO`) ha scelto posizioni che un solo lavoro risolve con
0,4–2 milioni di espansioni, così che con B0 = 10^5–2·10^5 il gestore debba
ripetere e dividere, e posizioni che un lavoro da 10^7 non risolve:

| Insieme | Obiettivi |
|---|---|
| base (`minipilota.txt`) | s1 p072 Nero costante B0=10^5 D=1; s2 p072 Bianco mobilità B0=10^5 D=1; m1 p052 Bianco costante B0=10^5 D=2; m2 p052 Nero mobilità B0=10^5 D=2; m3 p016 Bianco costante B0=2·10^5 D=1; m4 p064 Bianco mobilità B0=2·10^5 D=1; R = 2 ovunque |
| grandi (`minipilota_grandi.txt`) | l1 p041 Bianco mobilità, l2 p033 Bianco costante, l3 p016 Nero mobilità; B0 = 10^6, R = 2, D = 2, 15 minuti |
| granularità (`minipilota_granularita.txt`) | m1 con B0 ∈ {10^4, 10^5, 10^6, 10^7}, R ∈ {1, 2, 3}, D ∈ {0, 1, 2, 3} |

Gli esiti delle posizioni nell'esplorazione: delle 336 coppie (posizione,
obiettivo, inizializzazione) 207 NON_PERDE, 81 PERDE_INDIZIO, 48 IGNOTO (11 per
il limite di profondità, tutti con l'inizializzazione costante). Sono posizioni
equilibrate: la maggior parte è patta per entrambi i lati.

**Configurazioni** (opzioni di `esegui`, lo stesso codice):

| Nome | Opzioni | Che cosa rappresenta |
|---|---|---|
| prima | `--esecutore processo --verifica seriale --figli tutti` | il gestore come era prima di questo lavoro |
| gestore | `--esecutore processo` | solo le correzioni del gestore (verifiche negli slot, figli solo per G, niente database dove non serve) |
| dopo | `--esecutore servizio` | in più i lavoratori figli del servizio che ha aperto il database una volta |

## 2. Costi unitari (job 36599, cpu04, database 2–10 su disco locale del nodo)

Un processo per volta, salvo dove detto. «Apertura» = tutto ciò che un processo
fa prima di cominciare il lavoro vero.

| Operazione | Tempo reale | CPU (utente + sistema) | Memoria residente |
|---|---:|---:|---:|
| `dama_solver risolvi`, 1 espansione, database 2–10 | 3,22 s | 2,25 + 0,96 s | 830 MB, di cui 745 MB di indice privato (`database_indice_byte`) |
| idem, database 2–8 | 0,13 s | 0,10 + 0,03 s | 42 MB (indice 40 MB) |
| idem, senza database | 0,02 s | 0,01 s | 5 MB |
| idem, tabella 64 MiB contro 4096 MiB | uguale | uguale | la tabella si alloca pigramente: costa quando la ricerca la tocca |
| 28 aperture contemporanee (2–10) | 6,05 s per il gruppo | 1,53 + 0,69 s ciascuna | 415 MB ciascuna |
| `dama_solver classifica`, 1 posizione, 2–10 | 3,27 s | 2,30 + 0,95 s | 830 MB |
| `dama_verify cert`, certificato di 475 byte, 2–10 | 4,1 s | 3,36 + 0,79 s | 394 MB |
| `dama_verify cert`, certificato di 1,7 MB (36 037 record) | 4,3 s | 3,54 + 0,78 s | 394 MB |
| 28 `dama_verify cert` contemporanei | 5,25 s per il gruppo | 4,08 + 1,09 s ciascuno | 394 MB ciascuno |
| `dama_verify converti` di 1,7 MB (lettura e scrittura, senza database) | 0,15 s | 0,14 s | 45 MB |
| `egdb_tool manifesto` (usato da `crea`) | 4,0 s | 3,3 + 0,7 s | 430 MB |

Lettura: con il database a 10 pezzi **aprire costa più che lavorare**, per
il risolutore come per il verificatore. Il controllo vero di un certificato
costa circa 0,12 s per MB (1,7 MB: 4,3 − 4,1 s), cioè ~2,4 µs per record;
il resto (4,1 s su 4,3) è l'apertura del database nel lettore fidato.

## 3. Dove vanno tempo, CPU e slot: prima, gestore, dopo

Mini-pilota di base, job 36602, 28 slot, tabella da 4 GiB. Limiti: 3 minuti
per s1, s2 e 5 minuti per gli altri.

| Obiettivo | prima | gestore | dopo |
|---|---:|---:|---:|
| s1 (9 lavori) | 86 s | 25 s | **14 s** |
| s2 (24 lavori) | non chiuso in 180 s | 69 s | **37 s** |
| m1 (804 lavori) | non chiuso in 300 s (91 lavori) | 294 s | **135 s** |
| m2 (281 lavori) | non chiuso in 300 s (61 lavori) | 167 s | **84 s** |
| m3 (145 lavori) | non chiuso in 300 s (30 lavori) | 108 s | **61 s** |
| m4 (19 lavori) | 288 s | 50 s | **26 s** |
| totale | — (2 su 6 in 1 455 s) | 713 s | **357 s** |

Il certificato della radice è **lo stesso**, byte per byte, in tutte le
configurazioni in cui la radice si chiude (s1 e m4 anche nella `prima`), e i
lavori lanciati sono gli stessi (stesso numero, stessi `id`): le correzioni
cambiano soltanto dove e quando gira il lavoro.

Somme sui sei obiettivi (gli slot-secondi sono 28 × la durata):

| | prima | gestore | dopo |
|---|---:|---:|---:|
| lavori conclusi | 231 | 1 282 | 1 282 |
| tempo-slot dei lavori (s) | 10 697 | 7 267 | 1 384 |
| di cui ricerca | 128 (**1%**) | 915 (13%) | 950 (**69%**) |
| di cui chiusura finale, certificati dei figli e altro dentro il lavoro | 9 | 58 (1%) | 82 (6%) |
| di cui estrazione, scrittura, autoverifica del certificato principale | < 1 | 3 | 3 |
| di cui fuori dal lavoro (avvio del processo, apertura del database, uscita, attesa che il gestore se ne accorga) | 10 559 (**99%**) | 6 291 (87%) | 349 (25%) |
| CPU dei lavori (utente + sistema) | 1 056 s | 7 248 s | 1 307 s (sistema 73%) |
| verifiche (numero) | 290 | 475 | 475 |
| CPU delle verifiche | 1 267 s (120% di quella dei lavori) | 2 673 s (37%) | 2 696 s (**206%**) |
| slot occupati da verifiche | — (fuori dagli slot) | 13% | 27% |
| slot liberi: lavori in coda ma gestore occupato | 6% | 0% | 0% |
| slot liberi: coda dell'onda (altri lavori ancora in corso) | 41% | 12% | 5% |
| slot liberi: fra le onde (nessun lavoro in corso) | 10% | 38% | **54%** |
| memoria del nodo, picco PSS dell'albero del gestore | 16 GiB | 44 GiB | 28 GiB |

Come leggere le righe:

- **Prima**, «fuori dal lavoro» non è solo l'apertura: il gestore si accorgeva
  della fine di un lavoro solo fra una verifica e l'altra (ognuna di 4 s), e
  uno slot restava occupato da un processo già finito. Per lavoro: 24–77 s di
  slot contro 0,2–0,7 s di ricerca. Il 41% degli slot era libero in coda d'onda
  perché il gestore, occupato a verificare, non raccoglieva i risultati che
  avrebbero chiuso l'onda.
- **Gestore**: ogni lavoro paga ancora l'apertura del database (4,9 s di
  mediana fuori dal lavoro, contro 0,7 s dentro); le verifiche non bloccano più.
- **Dopo**: fuori dal lavoro restano 0,20 s di mediana (fork del servizio,
  scrittura dei file del lavoro, uscita); il lavoro è quasi tutto ricerca.
  Ma la CPU dei lavori è per il 73% tempo di sistema: è l'azzeramento delle
  pagine della tabella da 4 GiB, toccata in modo sparso da un lavoro breve
  (sezione 5.2).

**Il verificatore.** Ogni chiamata costa 4,1–5,2 s di CPU (in parallelo con
gli altri processi), quasi tutti di apertura del database; il controllo vero
costa ~0,12 s per MB di certificato. Nel mini-pilota «dopo» i certificati
controllati sono 475 per 1 282 lavori (in m1: 82 principali, 136 dei figli, 1
composizione, 4 MB in tutto): **controllare costa il doppio della CPU che è
servita a trovarli**, e il 98% di quella CPU è apertura del database. Nell'esplorazione
(lavori singoli più grandi, ogni certificato controllato) il rapporto era 1,9.
Per certificato: il controllo di un certificato di 5 KB (mediana) costa ~4 s
contro ~1 s di CPU per produrlo in un lavoro da 10^5 espansioni; uno da 1,7 MB
costa 4,3 s contro ~20 s per produrlo. Senza l'apertura il controllo costerebbe
circa l'1–3% della produzione.

**Perché gli slot restano liberi fra le onde.** Le onde sono la garanzia di
determinismo del gestore minimo: si valuta e si pianifica solo quando tutti
i lavori dell'onda sono finiti e i loro certificati controllati. Dopo le
correzioni ogni passaggio da un'onda all'altra contiene in serie: la verifica
degli ultimi certificati (≥ 4 s, non comprimibile perché è latenza di
apertura), la verifica dei certificati dei figli dei nodi appena entrati in G
(altri ≥ 4 s; anticiparla non ha aiutato, 4.3), la classificazione dei nodi nuovi (ora
0,1 s grazie al servizio) e, all'ultima, la verifica completa della
composizione (5 s). m1 ha 14 onde: circa 8–10 s di latenza ciascuna, cioè la
metà dei 135 s. È l'apertura del database del verificatore che, da costo di
CPU, diventa latenza sul percorso critico.

**Il gestore stesso** costa poco: in m1 2 294 gruppi del registro (ognuno con
un `fsync`) in 0,6 s in tutto, 3 057 scritture durevoli (file temporaneo,
`fsync`, rinomina, `fsync` della cartella) in 2,5 s; pianificazione e
valutazione del grafo superiore millisecondi; il ciclo di attesa del
gestore non è misurabile. Sul disco locale del nodo un `fsync` costa ~0,3–1
ms: **le scritture durevoli non sono un collo di bottiglia** e non sono state
ridotte. La costruzione del grafo superiore iniziale (successori e
classificazione dei nodi, poi ricostruzione di G con un'altra
classificazione) costava ~11 s per obiettivo prima (ogni classificazione apre
il database) e ~4 s dopo (quasi tutto l'avvio del servizio).

**Lavoro rifatto e non usato** (dopo, sei obiettivi, espansioni):

| Lavori | Numero | Espansioni |
|---|---:|---:|
| citati dal certificato della radice | 57 | 5,6 M (3,4%) |
| risolti ma non citati (la radice si è chiusa per altra via, o un altro certificato dello stesso nodo ha impronta minore) | 110 | 10,9 M (6,7%) |
| IGNOTO poi ripetuti con budget doppio | 448 | 50,7 M (31%) |
| IGNOTO all'ultimo tentativo (nodo poi diviso, o indizio) | 667 | 94,9 M (58%) |

Il lavoro che finisce nella prova è il 3,4% delle espansioni. Gran parte del
resto è il prezzo della divisione per profondità con budget piccoli (già
segnalato in `manager/README.md`): ogni tentativo riparte da zero, e un nodo
diviso butta i suoi due tentativi. Non c'è lavoro duplicato fra
configurazioni né lanciato due volte: gli `id` deterministici lo impediscono.
Con `--anticipa si` si aggiungono i tentativi lanciati in anticipo e poi non
pianificati (sezione 4.6).

## 4. Le correzioni

Tutte nel codice non fidato. Nessuna cambia i lavori lanciati, i fatti
disponibili a una valutazione o il certificato della radice: cambiano solo
**dove** e **quando** gira il lavoro. Sono opzioni di `esegui` (non di
`CONFIG`), così il «prima» si riproduce con lo stesso codice:
`--esecutore processo --verifica seriale --figli tutti`.

### 4.1 Lavoratori serviti da un processo che ha già aperto il database (`--esecutore servizio`)

Nuovo sottocomando `dama_solver servizio` (`solver/src/main.cpp`, un blocco
nuovo di ~190 righe più una riga di smistamento; nessun'altra modifica al
risolutore): apre istanza e database una volta, poi per ogni richiesta letta
da stdin fa `fork` e il figlio esegue esattamente il percorso di `risolvi`
(stesse funzioni `make_config`, `make_lemmas`, `run_job`, stessi file
nella cartella del lavoro). Poiché il figlio parte dallo stato del processo
subito dopo l'apertura, come un `risolvi` appena lanciato, non c'è stato che
passi da un lavoro al successivo; le pagine dell'indice del database sono
condivise in copia su scrittura fra tutti i figli. Le stesse richieste
servono anche `classifica` (il gestore classifica i nodi nuovi a ogni onda).
Il figlio riceve `SIGKILL` se il servizio muore, il servizio se muore il
gestore (`PR_SET_PDEATHSIG`): nessun orfano, come prima. Un lavoro perso
perché il servizio è morto è un'interruzione (C10): si rilancia.

Lato gestore: `esecutore.EsecutoreServizio`, stessa interfaccia di
`EsecutoreLocale` (`avvia`, `controlla`, `annulla`), più `classifica` usato
da `istanza.Dama`.

Prova di equivalenza (`bench/confronta_servizio.py`, job 36602): 80 lavori
reali (20 posizioni, due obiettivi, due inizializzazioni, 10^6 espansioni,
tabella 4 GiB, database 2–10), eseguiti con `risolvi` e con `servizio`:
**80 su 80 con tutti i file uguali byte per byte** (`esito.txt`, certificati,
`figli.txt`, `figli/`, `indizio.txt`, `statistiche.txt` salvo tempi, memoria
e `database_indice_byte`, `configurazione.txt` salvo data e riga di comando).
Lo stesso gruppo di 80 lavori costa 32,0 s e 776 s di CPU con `risolvi`,
22,9 s (di cui 3,3 s per aprire il servizio) e 458 s di CPU con `servizio`. Il
primo tentativo (job 36601) aveva trovato 68 lavori «diversi»: era solo
`database_indice_byte`, una misura che varia da un processo all'altro;
lo script ora la esclude e stampa le righe diverse.

### 4.2 Verifiche nel gruppo di slot, senza fermare il gestore (`--verifica parallela`, predefinita)

Prima ogni `dama_verify` girava dentro il ciclo del gestore, uno alla volta:
mentre controllava (4 s per certificato) non raccoglieva e non lanciava
nulla. Ora le verifiche sono in coda, girano negli stessi P slot dei
lavoratori (con precedenza sui lavori nuovi, perché il budget di CPU del job
PBS comprende anche loro), e la riga `VERIFICA` e poi `FATTO` si scrivono
quando finiscono. Prima di ogni valutazione la coda si svuota: i fatti
disponibili a una valutazione sono gli stessi. L'ordine delle righe nel
registro può cambiare, il loro insieme no (M3). Interruzioni: una verifica in
coda o in corso quando il gestore muore si rifà alla ripresa, come prima
(ESITO senza VERIFICA, 11.4); il punto di crash «fra VERIFICA e FATTO» resta.

### 4.3 Certificati dei figli solo per i nodi del grafo superiore (`--figli grafo`, predefinita)

Un lavoro restituisce da 1,5 (m1) a 3 (esplorazione) certificati dei figli
(6.9) in media, oltre al suo;
prima venivano tutti copiati in `certificati/` e controllati subito. Ma un
fatto su un nodo che non è in G non entra mai in una valutazione né in una
composizione. Ora un certificato di un figlio si copia e si controlla solo
se il suo nodo è in G al momento della raccolta, oppure quando ci entra (una
divisione aggiunge i figli del nodo diviso: subito dopo, prima della
valutazione successiva, si controllano i certificati già noti per quei nodi).
I fatti dei nodi di G sono quindi gli stessi di prima a ogni valutazione.
Unica differenza: un conflitto (M5) fra due fatti di nodi fuori da G non si
vede più, perché quei fatti non esistono; si vedrebbe se il nodo entrasse in G.

Variante provata e tolta (job 36606): controllare subito, durante l'onda, i
certificati dei figli dei lavori finiti IGNOTO all'ultimo tentativo (i nodi che
saranno divisi). Sugli obiettivi m1–m3 le verifiche sono salite da 446 a 782
(molti di quei nodi non vengono poi divisi, perché un antenato si decide) e il
tempo non è migliorato in modo distinguibile dal carico (m1 159 s contro 135 s
con carico minore): il codice è stato rimosso.

### 4.4 Niente database per i certificati che non lo usano

Un certificato di testo che dichiara `database nessuno` e non cita altri
certificati non può contenere record `foglia` (`E_FOGLIA_SENZA_DATABASE`):
il controllore non ha bisogno del database e il gestore non glielo passa,
così `dama_verify` non lo apre (0,01 s invece di 4 s). Il verdetto è lo
stesso (nessuna premessa in entrambi i casi). Sono i certificati PERDE e quelli
NON_PERDE che arrivano solo a posizioni senza mosse; quanti siano nella
campagna non è stato contato (in modo `indizi` i PERDE sono rari).

### 4.5 Pacchetto della composizione ridotto alla chiusura

La verifica completa della composizione (M7) passava `--pacchetto
certificati/`: il controllore calcola l'impronta di ogni file della cartella,
anche dei certificati esplorativi che nessuno cita. Ora il pacchetto è una
cartella temporanea con collegamenti fisici ai soli certificati raggiungibili
dalla composizione attraverso le righe `rif` (la chiusura che il controllore
visita comunque). A scala di campagna `certificati/` avrà milioni di file;
qui il guadagno è piccolo.

### 4.6 Lancio anticipato dei tentativi successivi (`--anticipa si`, facoltativo)

Alla fine di un'onda gli slot si liberano mentre gli ultimi lavori finiscono.
Con `--anticipa si` uno slot libero, quando la coda dell'onda è vuota, lancia
il tentativo successivo (budget doppio) di un nodo il cui ultimo lavoro è
finito IGNOTO prima dell'ultimo tentativo: è il lavoro che l'onda seguente
molto probabilmente pianificherà. Non scrive nessuna riga `LAVORO`: la sua
cartella `lavori/<id>` (stesso `id`, quindi stesso lavoro deterministico) viene
usata solo se un'onda successiva pianifica quell'`id`, attraverso il percorso
già esistente dei risultati trovati in cartella (M4); se è ancora in corso
viene adottato; se l'onda seguente non lo contiene viene fermato. Registro,
fatti e certificato della radice non cambiano. Costo: i tentativi lanciati e
poi non pianificati (lavoro buttato in slot che sarebbero rimasti liberi).
Misura in 5.3.

### 4.7 Misura

`esegui --traccia FILE` (modulo `gestore/traccia.py`): eventi con tempi,
CPU e memoria di ogni processo (raccolti con `os.wait4`), mai sincronizzati
su disco e mai riletti dal gestore.

## 5. Dopo le correzioni: obiettivi grandi e varianti (job 36604)

Configurazione «dopo», 28 slot, nodo condiviso (carico 31–50).

### 5.1 Obiettivi che un lavoro da 10^7 espansioni non risolve

B0 = 10^6, R = 2, D = 2, limite 15 minuti:

| Obiettivo | Esito | Tempo | Lavori | Espansioni | Esp./s del nodo | Slot liberi | Verifiche |
|---|---|---:|---:|---:|---:|---:|---:|
| l1 p041 Bianco, mobilità | NON_PERDE | 361 s | 1 201 | 1,59 G | 4,4 M | 15% | 215 |
| l2 p033 Bianco, costante | non chiuso in 15 min | 906 s | 3 886 | 3,73 G | 4,1 M | 6% | 588 |
| l3 p016 Nero, mobilità | NON_PERDE | 120 s | 395 | 0,48 G | 4,0 M | 26% | 43 |

Con lavori da 1–2 milioni di espansioni il quadro cambia: la ricerca è il 74%
del tempo dei lavori, le verifiche costano il 17% della CPU dei lavori, gli
slot liberi sono il 10% (5% in coda d'onda, 5% fra le onde). Restano visibili:
il **tempo di sistema** (61% della CPU dei lavori: la tabella), il 16% del
tempo-slot fuori dal lavoro (0,9 s per lavoro: soprattutto lo smontaggio di
una tabella da 4 GiB toccata per intero), il 10% «dentro il lavoro ma fuori
dalla ricerca» (chiusura finale e certificati dei figli). Il nodo fa 4,0–4,4
milioni di espansioni al secondo in tutto; da solo (OTTIMIZZAZIONE_RISOLUTORE_3)
28 processi ne facevano 14,9 milioni con lavori lunghi: la differenza è il
nodo condiviso, il tempo di sistema e i lavori brevi. Il lavoro citato dalla
prova è lo 0,2% delle espansioni (l1–l3: 11 M su 5,8 G); il 96% è in lavori
IGNOTO ripetuti o divisi. Memoria: picco PSS 82 GiB, 6,2 GB per lavoratore.

### 5.2 Tabella da 256 MiB invece di 4 GiB

Obiettivi m1 e m3 del mini-pilota di base:

| | m1, 4 GiB (36602) | m1, 256 MiB | m3, 4 GiB | m3, 256 MiB |
|---|---:|---:|---:|---:|
| tempo reale | 135 s | 100 s | 61 s | 42 s |
| lavori, espansioni | 804, 84 996 793 | 804, 84 996 794 | 145, 36 421 822 | 145, 36 421 857 |
| CPU dei lavori, utente + sistema | 190 + 558 s | 113 + 145 s | 85 + 246 s | 48 + 39 s |
| `tempo_ricerca` sommato | 548 s | 186 s | 226 s | 58 s |
| picco PSS del nodo | 16,7 GiB | 9,0 GiB | 28,5 GiB | 8,0 GiB |
| certificato della radice | uguale | uguale | uguale | uguale |

Con budget di 10^5–4·10^5 espansioni la tabella piccola **riduce di tre-quattro
volte la CPU dei lavori** (sistema da 558 a 145 s in m1): è il costo di azzerare e poi
liberare le pagine di una tabella da 4 GiB che il lavoro tocca in modo sparso.
I contatori quasi identici (una espansione di differenza su 85 milioni)
mostrano che a questi budget la tabella da 256 MiB non sostituisce quasi mai.
Le due esecuzioni non hanno avuto lo stesso carico (44 contro 17): il tempo
reale e la ricerca sono favoriti da questo, il tempo di sistema molto meno.

### 5.3 Lancio anticipato (`--anticipa si`)

| | m1 (36602) | m1, anticipo | m2 (36602) | m2, anticipo |
|---|---:|---:|---:|---:|
| tempo reale | 135 s | 102 s | 84 s | 66 s |
| tentativi lanciati in anticipo / adottati in corsa / fermati | — | 299 / 49 / 12 | — | 102 / 25 / 0 |
| slot liberi fra le onde (quota) | 42% | 38% | 48% | 49% |
| certificato della radice | uguale | uguale | uguale | uguale |

Il registro e il certificato della radice sono gli stessi. Il guadagno non si
separa dal carico diverso (44 contro 16–18): m1 con la sola tabella piccola, a
carico simile, chiude in 100 s. La quota di slot liberi fra le onde cambia di
pochi punti. **`--anticipa` resta spenta**: aiuta solo quando le onde sono
piccole e il verificatore lento; dopo la proposta 9.1 il guadagno possibile è
ancora minore. I tentativi anticipati e mai pianificati sono lavoro buttato
in slot che sarebbero rimasti liberi.

## 6. Memoria

| | per processo | nodo (28 slot) |
|---|---|---|
| risolutore, apertura del database 2–10 | 830 MB residenti, di cui 745 MB di indice **privato** (`database_indice_byte`) | 28 × 0,75 = 21 GB duplicati con un processo per lavoro |
| risolutore, tabella | `--mib-tabella 4096`: con pagine da 4 KiB la tabella diventa residente man mano che la si tocca; un lavoro da 10^5–2·10^5 espansioni arriva a 1–3 GB, uno da 10^7 a 6–9 GB (THP dall'inizio) | picco 28 × 3 GB nel mini-pilota, fino a 28 × 9 GB con lavori lunghi: oltre la memoria di un job da 200 GB |
| verificatore | 394 MB, quasi tutti indice del database, privati | con le verifiche negli slot: fino a 28 × 0,4 = 11 GB |
| gestore (Python) | 22 MB | — |
| database mappato | pagine dei file condivise fra tutti i processi (cache del sistema) | non conta nel PSS dell'albero oltre la quota letta |

Misurato (PSS dell'albero del gestore, picco su sei obiettivi): prima 16 GiB
(pochi lavori vivi alla volta), gestore 44 GiB, **dopo 28 GiB**: con il
servizio l'indice di 0,75 GB è uno solo, condiviso in copia su scrittura da
tutti i figli (PSS privato del nodo da 33 a 16 GiB in m1). Restano privati la
tabella e l'archivio di ogni lavoro, e l'indice di ogni verificatore.

Per la campagna: con lavori lunghi (10^7 espansioni e oltre) e tabella da
4 GiB ogni lavoratore arriva a 6–9 GB residenti (esplorazione: mediana 6,1 GB
per i lavori da 10^6–10^7 espansioni, massimo 9,4 GB). 28 lavoratori: 170–260
GB, più delle 200 GB che un job può chiedere. La tabella va dimensionata sulla
memoria del job (OTTIMIZZAZIONE_RISOLUTORE_3 consigliava «qualche GiB»): con
28 lavoratori in 190 GB stanno ~5 GB a lavoratore in tutto, cioè tabella da
3 GiB, oppure meno lavoratori.

## 7. Disco: quanto, dove, per quanto tempo

Mini-pilota «dopo», sei obiettivi: 1 282 lavori, **44,5 MB in 13 103 file**
nella cartella di stato in 357 s. Per m1 (804 lavori, 135 s):

| Parte | Byte | File | Per lavoro |
|---|---:|---:|---:|
| `lavori/` (cartelle dei lavori: `esito.txt`, `statistiche.txt` 2,5 KB, `configurazione.txt` 1,2 KB, `figli.txt`, `richiesta.txt`, `codice`, `stdout`, `stderr`, certificato e `figli/`) | 16,5 MB | 7 940 | 20 KB, 10 file |
| `certificati/` (copie dei certificati controllati) | 4,0 MB | 219 | — |
| `registro/` | 0,4 MB | 1 | 0,5 KB |
| certificati citati dal certificato della radice | 0,96 MB (38 file) | | 4,6% del totale |

Il ritmo per un job da 28 slot, misurato:

| Esecuzione | MB all'ora | file all'ora | byte per lavoro |
|---|---:|---:|---:|
| m1, B0 = 10^5 | 560 | 218 000 | 26 KB |
| m1, B0 = 10^4 | 500 | 366 000 | 14 KB |
| m1, B0 = 10^6 | 1 000 | 52 000 | 240 KB |
| l1, B0 = 10^6 | 1 290 | 121 000 | 107 KB |
| l2, B0 = 10^6 | 880 | 139 000 | 57 KB |

Cioè **0,5–1,3 GB l'ora e 50 000–370 000 file l'ora per job**: con lavori più
grandi calano i file e crescono i byte (certificati più grandi). In l1 i
certificati citati dalla prova sono 2,4 MB su 129 MB (1,8%).

Estrapolazione per una campagna di mesi, quattro job da 28 slot (la capacità
di un nodo):

| Durata | Al ritmo misurato (0,5–1,3 GB/h per job) | Tenendo solo i certificati che diventano fatti (~5–20% dei byte) e compressi (~5×, non misurato) |
|---|---:|---:|
| 1 mese | 1,4–3,7 TB, 150–1 000 milioni di file | 15–150 GB |
| 6 mesi | 9–22 TB | 0,1–0,9 TB |

Il numero di file è un limite prima dei byte: centinaia di milioni di file in
poche cartelle non sono gestibili da nessun file system condiviso; le cartelle
dei lavori vanno compattate (un archivio per onda) o potate.

Dove può stare:

- `/work` (50 GB, condiviso dal progetto, oggi 27 GB usati): basta per
  **meno di un giorno** di stato di quattro job. Solo binari, riassunti e alla fine i
  certificati compressi della prova.
- Disco locale del nodo (8,7 TB, 4,3 TB liberi su cpu04): ci sta lo stato di
  mesi, ma è per nodo e il gestore deve girare sul nodo che lo ospita; un job
  PBS su un altro nodo lo vede solo via rete (`/scratch_cpuNN`). Non c'è una
  politica di conservazione accertata (DESIGN 3.1, 4.7): **copia operativa**.
- `/beegfs` (14 TB): spazio condiviso, da accertare la politica.

Che cosa serve davvero: DESIGN 4.7 chiede di conservare **tutti i certificati
da cui dipende la prova finale**; qui sono il 4,6% dei byte della cartella di
stato. Il resto sono cartelle dei lavori (statistiche, configurazione,
certificati dei figli) e certificati esplorativi: servono per la ripartenza e
la diagnosi, ma possono essere potati (voce 5 della lista, sezione 9). I certificati di testo
costano ~49 byte per record; compressi (gzip, non misurato qui) tipicamente
5–10 volte meno; il formato binario esiste già oltre 10^6 record.

## 8. Granularità: B0, R, D (job 36604, obiettivo m1)

Stessa posizione (p052, Bianco, inizializzazione costante), configurazione
«dopo», tabella 4 GiB:

| B0 | R | D | Esito | Tempo | Lavori | Espansioni | Verifiche | Slot liberi | Disco |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 10^4 | 2 | 2 | non chiuso in 300 s | 300 s | 3 018 | 35 M | 1 220 | 20% | 42 MB, 30 516 file |
| 10^5 | 1 | 2 | NON_PERDE | 211 s | 1 979 | 114 M | 836 | 21% | 46 MB, 20 219 file |
| 10^5 | 2 | 1 | NON_PERDE | 112 s | 812 | 86 M | 219 | 48% | 21 MB |
| 10^5 | 2 | 2 (rif., 36602) | NON_PERDE | 135 s | 804 | 85 M | 219 | 46% | 21 MB, 8 165 file |
| 10^5 | 2 | 3 | NON_PERDE | 97 s | 781 | 73 M | 228 | 42% | 19 MB |
| 10^5 | 3 | 2 | NON_PERDE | 99 s | 406 | 75 M | 177 | 53% | 16 MB |
| 10^6 | 2 | 2 | NON_PERDE | 25 s | 29 | 22 M | 10 | 81% | 7 MB, 363 file |
| 10^7 | 1 | 0 (un lavoro) | NON_PERDE | **12 s** | 1 | 1,9 M | 1 | 97% | 1,6 MB, 21 file |

Su questo obiettivo, che un lavoro solo risolve con 1,9 milioni di
espansioni, ogni divisione costa: con B0 = 10^5 il gestore spende 45 volte
le espansioni necessarie e 11 volte il tempo; con 10^4 non chiude. Più
tentativi (R = 3) costano meno di più divisioni (R = 1). D cambia poco. Le
regole che se ne ricavano per la campagna, misurate qui su un solo obiettivo:

- **lavori lunghi**: il costo fisso per lavoro (fork, file, smontaggio della
  tabella ~0,2–0,9 s, una verifica da 4 s, ~20–240 KB e 10 file) va
  ammortizzato su almeno qualche secondo di ricerca, cioè B0 ≥ 10^6; e il
  costo di dividere troppo presto è molto più grande di quello di un
  tentativo lungo che fallisce;
- **più tentativi prima di dividere** (R ≥ 3 con il raddoppio);
- a parità di tutto, quasi tutto il lavoro dei lavori piccoli è perso
  (sezione 3: il 3,4% delle espansioni finisce nella prova).

Il gestore minimo divide per profondità, alla cieca: è il limite già scritto
in `manager/README.md`, e qui misurato. Una scelta guidata dai numeri di prova
(fase 6) è la vera leva della granularità (voce 3 della lista).

## 9. Colli di bottiglia che restano, in ordine

Quote misurate sul mini-pilota «dopo» (job 36602, sei obiettivi, 357 s,
28 slot = 9 987 slot-secondi; CPU totale 4 003 s = 1 307 dei lavori + 2 696
delle verifiche). «Guadagno» è una stima per la campagna, dichiarata come tale.

| # | Collo di bottiglia | Quota misurata | Che cosa lo toglie | Dove | Rischio | Guadagno atteso |
|---|---|---|---|---|---|---|
| 1 | **Il verificatore apre il database a ogni certificato** (4,1 s di CPU, 0,4 GB) | 67% della CPU totale; latenza ≥ 4 s per ogni passaggio fra onde, fino a 3 passaggi per onda: gran parte del 54% di slot liberi fra le onde | modo di servizio di `dama_verify` (9.1) | `verify/` — **codice fidato** | basso–medio (una nuova entrata del controllore; il controllo resta identico) | CPU delle verifiche da ~4 s a ~0,05 s per certificato (circa ×50 sulle verifiche, ×3 sulla CPU totale del mini-pilota); 8–10 s in meno per onda; nel mini-pilota circa ×2 sul tempo reale |
| 2 | **Azzeramento della tabella** a ogni lavoro (pagine da 4 KiB toccate in modo sparso in una tabella da 4 GiB) | 73% della CPU dei lavori è tempo di sistema (61% con B0 = 10^6); con 256 MiB la CPU dei lavori di m1 scende da 748 a 258 s (5.2) | tabella proporzionata al budget del lavoro, oppure tabella già toccata e riusata fra i lavori di un servizio, svuotata con un contatore di generazione | `solver/src/tt.*` (ricerca, altro agente) o la configurazione dei lavori (`--opzioni-lavoratore`) | medio: cambia i risultati (sostituzioni), in modo deterministico; va rimisurato il tempo per risolvere | fino a ×3 sulla CPU dei lavori brevi; nulla sui lavori lunghi, che riempiono comunque la tabella |
| 3 | **Tentativi che ripartono da zero e divisioni** | 89% delle espansioni è in lavori IGNOTO (31% ripetuti con budget doppio, 58% all'ultimo tentativo e poi divisi); il 3,4% finisce nella prova | budget guidati dalle stime dei lavori (numeri di prova, MF-VE) invece di B0·2^t e divisione per profondità; oppure tentativi che continuano la sessione precedente | `manager/` (gestore della fase 6) e `solver/` | alto (algoritmo del gestore) | il più grande in assoluto, non stimabile qui: dipende dalla politica; sezione 8 mostra di quanto cambia il lavoro con B0, R, D |
| 4 | **La barriera fra le onde** (determinismo del gestore minimo) | 54% degli slot liberi fra le onde, 5% in coda d'onda (finché resta la voce 1 è soprattutto latenza del verificatore) | dopo 1: pianificazione per nodo senza onde (MF-VE, fase 6), o onde più grandi; `--anticipa si` ne recupera poco (5.3) | `manager/` | medio (il determinismo va ridimostrato) | 10–30% del tempo reale con onde di poche decine di lavori; poco con onde di migliaia |
| 5 | **Disco** | 14–240 KB e ~10 file per lavoro; 0,5–1,3 GB e fino a 370 000 file l'ora per job; 2–5% dei byte citati dalla prova | potare le cartelle dei lavori IGNOTO dopo la raccolta (tenendo `esito.txt` e `statistiche.txt`), non copiare in `certificati/` i certificati che non diventano fatti, comprimere gli archivi chiusi; stato sul disco locale o `/beegfs`, mai su `/work` | `manager/` | basso (M2 usa le copie in `lavori/` solo per i certificati citati) | ~10× meno byte e file |
| 6 | **Certificati dei figli estratti e scritti** a ogni lavoro | m1: 1 233 certificati dei figli per 804 lavori, 136 controllati; 6% del tempo dei lavori (`resto_interno`), metà dei byte di `lavori/` | `--certificati-figli` solo all'ultimo tentativo (gli unici di cui il gestore ha bisogno quando divide) | `manager/` (argv del lavoro) | basso–medio: meno fatti sui nodi trasposti, quindi piani diversi (sempre deterministici) | ~5% del tempo dei lavori, metà del disco delle cartelle |
| 7 | **Memoria per lavoratore** | 1–3 GB nel mini-pilota, 6–9 GB con lavori da 10^7 (tabella 4 GiB) | tabella dimensionata sulla memoria del job (28 × 5 GB in 190 GB); col servizio l'indice è già condiviso | configurazione | basso | permette 28 lavoratori per job con lavori lunghi |
| 8 | **Avvio e ripartenza del gestore** | piccolo qui (avvio 0,1 s, grafo iniziale 4 s) | a scala di campagna la rilettura del registro e il controllo di tutte le impronte (M2) crescono col numero di certificati: istantanee (DESIGN 4.6) | `manager/` | basso | minuti a ogni ripartenza a scala di campagna |

### 9.1 Proposta per il codice fidato: `dama_verify` in modo servizio

Lo stesso schema di `dama_solver servizio`, che qui ha dato file identici su
80 lavori e ha tolto 3,2 s per lavoro.

- **Interfaccia.** `dama_verify servizio [--db kingsrow2 <dir> | --db finta <file> | --grafo <file>] [--memoria MiB]`
  apre il database (o la tabella, o il grafo) esattamente come `cert`, stampa
  `pronto <pid>`. Ogni riga di stdin: `cert <tag> <file stdout> <file stderr>
  <argomenti di cert separati da TAB>`. Per ogni riga il servizio fa `fork`;
  il figlio esegue la funzione d'ingresso di `cert` con gli stessi argomenti,
  usando l'oggetto database già aperto invece di aprirlo, scrive l'uscita di
  `cert` nei due file ed esce con il codice di `cert`; il servizio stampa
  `fine <tag> <codice>`. Gli argomenti d'istanza della richiesta devono
  coincidere con quelli del servizio, altrimenti codice 2.
- **Perché la revisione è piccola.** Ogni controllo resta un processo separato
  (isolamento per costruzione, nessuno stato condiviso fra controlli);
  l'unica cosa condivisa è il `Database` di `egdb_raw`, immutabile dopo
  `open()` (egdb_raw/README.md), mappato in sola lettura. Al momento del
  `fork` il processo ha un solo thread. Il codice del controllo è lo stesso.
  Da rivedere: l'iniezione del database nel percorso di `cert`, il confronto
  degli argomenti d'istanza, la gestione dei figli.
- **Guadagno atteso.** Da 4,1 s di CPU e 0,4 GB privati a ~0,01 s + 0,12 s/MB
  per certificato; nel mini-pilota «dopo» le verifiche passerebbero da 2 696 s
  di CPU a ~10 s e la latenza di un passaggio fra onde da ≥ 4 s a decimi di
  secondo. Il gestore lo userebbe come `EsecutoreServizio` (stesso codice).
- **Alternativa più invasiva**: una copia binaria dell'indice `.idx1` già
  analizzato, mappata all'apertura e convalidata con un'impronta. Più codice
  fidato nuovo (un formato e il suo lettore), stesso guadagno sulla CPU,
  nessuno sulla memoria per processo condivisa.
- **Alternative senza toccare `verify/`, scartate qui**: (a) un «certificato
  contenitore» che cita molti certificati del gestore e li fa controllare in
  una chiamata sola (la validità congiunta li controlla tutti); funziona per
  il teorema di CERTIFICATI 4.3, ma cambia il significato di una riga
  `VERIFICA` (premesse unite) e richiede di copiare il record della radice di
  uno di loro; (b) fatti «provvisori» usati per pianificare e verificati
  tutti insieme dalla composizione: cambia M1 e M7. Entrambe sono decisioni
  di specifica, non ottimizzazioni sicure.

## 10. Test

`manager/tests/run_all.sh` completo (grafi, posizioni reali anche con il
database 2–8 in ablazione, iniezioni, invarianti M2–M6, interruzioni), con i
binari di questo lavoro, nel job **36609** (cpu03, carico 0,1), in tre modi
(`DAMA_GESTORE_ESEGUI`):

| Modo | Esito |
|---|---|
| nuovi valori predefiniti (`--esecutore processo`, verifiche negli slot, figli solo per G) | 5/5 OK: 224 esecuzioni sui grafi (146 NON_PERDE, 78 PERDE, 191 chiuse da composizione, tutti i certificati finali `VALIDO` altrove), reali, 7 iniezioni, invarianti (M2–M6, cinque varianti deterministiche di M6 e 30 ripetizioni sotto stress), interruzioni (56 + 82 esecuzioni con punti di crash armati su tutti i sei punti, uccisioni casuali, 42 lavoratori uccisi): sempre l'esito e il certificato della radice di riferimento, nessun orfano |
| `--esecutore servizio` | 4/4 OK (senza `test_iniezioni`, il cui lavoratore finto non ha `servizio`): stesse 224 esecuzioni, stessi esiti; nelle interruzioni i figli del servizio vengono trovati e uccisi attraverso il loro `stdout` (`comune.processi_lavoro`) e nessuno resta orfano dopo l'uccisione del gestore |
| `--verifica seriale --figli tutti` (il comportamento di prima) | 5/5 OK |

Due cose trovate dai test e corrette: (1) il controllo del registro corrotto
(`test_invarianti.py`) scriveva `0` sull'ultima cifra del CRC della riga di
mezzo, che a volte era già `0`: la riga non cambiava e il test falliva per
caso (job 36606, perché il nuovo ordine delle righe `VERIFICA` aveva messo lì
una riga così); ora scrive una cifra diversa. (2) Il salto del database per i
certificati `database nessuno` toglieva anche `--grafo` nell'istanza astratta
(trovato in locale da `test_grafi`): ora vale solo per la dama.

In locale (WSL, scala 0,1) le stesse suite sono passate durante lo sviluppo.
Il risolutore della copia di lavoro, con il blocco `servizio` aggiunto sopra
le modifiche in corso dell'altro agente, compila senza avvisi (g++ 15, Release).

## 11. Come riprodurre

Dalla radice della copia di lavoro, con Git Bash, un job per volta, sempre
con l'etichetta `catena` e `SOL_FULLDB=1` (nodo con il database completo).
Il risolutore misurato è quello del commit `512337a` più il sottocomando
`servizio`: l'archivio `manager/bench/cluster/head.tar` si rigenera con

```sh
git archive --format=tar -o manager/bench/cluster/head.tar 512337a solver core egdb egdb_raw docs/REGOLE.md
```

e la toppa `manager/bench/cluster/servizio.patch` aggiunge `servizio` a quel
`main.cpp` (lo stesso blocco è nella copia di lavoro di `solver/src/main.cpp`).

```sh
W="/c/Program Files/Git/usr/bin/bash.exe"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 75 190 manager/bench/cluster/catena_01_esplora.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 115 190 manager/bench/cluster/catena_02_pilota.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 115 190 manager/bench/cluster/catena_03_grandi.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh catena 28 110 96 manager/bench/cluster/catena_04_test.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
"$W" scripts/cluster/sol_job.sh catena 8 60 32 manager/bench/cluster/catena_05_test.sh manager solver core egdb egdb_raw verify ref corpus scripts docs
```

- `catena_01_esplora.sh`: compila `dama_verify`, `egdb_tool` e il risolutore
  (`cascadelake lto pgo`) in `$BUILD/bin`, misura i costi unitari (sezione 2),
  esegue `bench/esplora.py` su `bench/candidati.txt` e controlla ogni certificato.
- `catena_02_pilota.sh`: compila il risolutore con `servizio`, prova
  l'equivalenza `servizio` = `risolvi` (`bench/confronta_servizio.py`), poi il
  mini-pilota di base nelle tre configurazioni `prima`, `gestore`, `dopo`.
- `catena_03_grandi.sh`: obiettivi grandi, granularità, tabella piccola,
  `--anticipa si`, tutti nella configurazione `dopo`.
- `catena_04_test.sh`: la variante poi tolta (4.3) su m1–m3 e i test in tre modi.
- `catena_05_test.sh`: `manager/tests/run_all.sh` sul codice finale in tre modi.

`head.tar` non è nella copia di lavoro (2 MB): si rigenera con il comando
sopra prima del job 1 o 2 (i job successivi usano i binari in `$BUILD/bin`).

Le tabelle di questo documento si rigenerano dai riassunti riportati in
`_cluster/catena/<job>/mp_*` con

```sh
python3 -I -B manager/bench/tabelle.py _cluster/catena/<job>/mp_prima _cluster/catena/<job>/mp_gestore _cluster/catena/<job>/mp_dopo
```

Il mini-pilota si lancia anche a mano, su un nodo riservato:

```sh
python3 -I -B manager/bench/minipilota.py --lista manager/bench/minipilota.txt \
    --solver <dama_solver con servizio> --verify <dama_verify> --egdb-tool <egdb_tool> --db <database 2-10> \
    --processi 28 --mib-tabella 4096 --tmp <disco locale> --uscita <riassunti> \
    --esegui-opzioni "--esecutore servizio" --etichetta dopo
```

Le posizioni candidate si rigenerano (deterministiche) con
`python3 -I -B manager/bench/genera_posizioni.py --verify <dama_verify> --partite 80 --seme 1`.

## 12. Limiti e problemi aperti

- **Nodo condiviso** nei job 36602 e 36604 (vedi «In breve»): tempi assoluti
  pessimisti, rapporti affidabili.
- **Obiettivi piccoli.** Il mini-pilota usa B0 = 10^5–10^6 per avere decine di
  onde in pochi minuti; la campagna userà lavori più lunghi, dove l'apertura
  pesa meno in proporzione (sezione 8). Le conclusioni sul verificatore non
  cambiano: un controllo costa 4 s qualunque sia il certificato.
- **Il 2–10 non è verificato oltre gli 8 pezzi** (DESIGN 8 quater): le
  premesse restano dichiarate; non ha effetto sui costi.
- **`database_indice_byte`** è l'aumento di RSS durante l'apertura: varia da
  un `risolvi` all'altro (745 095 168–745 107 456 byte) e nei figli del
  servizio è quello del servizio. È l'unico contatore che `confronta_servizio.py`
  esclude oltre ai tempi.
- **Un'osservazione sul gestore, non corretta**: `verifica` riusa un
  `VERIFICA VALIDO` già scritto per la stessa impronta anche se la richiesta
  nomina un altro nodo (una riga di `figli.txt` con un nodo diverso dalla
  radice del certificato citato diventerebbe un fatto di quel nodo). Non è un
  problema di correttezza: la composizione è controllata per intero e
  un'uscita non coperta fallisce (`E_USCITA_NON_COPERTA`); ma si potrebbe
  registrare nel fatto la radice verificata.
- **`--esecutore servizio` non è il valore predefinito**: richiede il nuovo
  sottocomando del risolutore, che il lavoratore finto dei test di iniezione
  non ha. Per la campagna va usato.
