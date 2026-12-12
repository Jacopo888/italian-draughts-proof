# Revisione dell'apertura del database

Revisione del 14 novembre 2026, ramo `sol/apri`, base `c36eb3d`.
Il rapporto contiene riproduttori, correzioni e risultati effettivi dei job
`apri2`. I database originali restano in sola lettura.

## Parte 1: rilievi e correzioni

1. **Alta: un indice modificato dopo l'apertura può cambiare le risposte.**
   Riproduttore: aprire `Eager` e `OnFirstUse` sul sintetico; cambiare un
   `:+` in `:-` nel `.idx1`, senza cambiare lunghezza, prima del primo uso.
   Il secondo lettore analizzava il testo nuovo, il primo conservava quello
   vecchio; il manifesto restava identico. Anche sostituire il file con un
   altro inode della stessa dimensione passava. Correzione minima mantenuta:
   registrare `stat` e confrontare dispositivo, inode, dimensione, mtime e
   ctime con `fstat` sul descrittore realmente letto, prima e dopo la lettura.
   Non si aggiunge lavoro alle letture successive. I test distinguono la
   sostituzione dalla riscrittura con mtime ripristinato.

   **Limite della correzione:** l'identità `stat` non è un'impronta dei byte.
   I timestamp hanno una risoluzione finita; scritture ravvicinate possono
   lasciare invariata persino la ctime. Una prova WSL senza intervallo fra
   apertura e riscrittura lo ha mostrato (un rifiuto mancato, poi non
   riprodotto alla ripetizione). Il test della guardia lascia passare 20 ms
   prima della modifica per verificare una differenza di identità, non la
   risoluzione dell'orologio. Senza leggere o congelare i contenuti in
   `open()` non si può promettere una fotografia dei contenuti di allora.
   Il contratto esplicita quindi che i file devono restare immutabili.

2. **Media: il fallimento non era permanente.** Riproduttore: primo carattere
   di `db4.idx1` sostituito con `X`; primo uso rifiutato; ripristinare solo
   quel file; secondo uso riuscito. Lo stesso problema esisteva per un file
   rimosso e ricreato e per una fetta incompleta. Correzione: conservare
   l'eccezione per file sotto il mutex, separando fase di lettura e fase di
   completezza. Si rilancia l'eccezione nella sua fase originale, anche con
   `load_all()`. Un fallimento non pubblica indici. Per ritentare serve un
   nuovo `Database`. I test coprono entrambe le direzioni primo uso/bulk,
   errore di sintassi, I/O e completezza, e più thread sul file malformato.

3. **Alta, lettore non fidato: immagine corrotta accettata.** Il controllo dei
   limiti dei descrittori non controllava le risposte. Riproduttore minimo:
   cambiare di un bit il valore di una sottofetta a valore unico lasciandolo
   in `0..3`. L'apertura accettava l'immagine e la risposta era diversa da
   `egdb_raw`. Anche inizi, cataloghi e secchielli non erano protetti;
   cataloghi o secchielli fuori intervallo potevano causare accessi errati.
   Correzione: formato dell'immagine versione 3, CRC-32C dell'intestazione
   (campo CRC azzerato) e delle sei sezioni effettivamente usate. I controlli
   di dimensione precedono il CRC; descrittori e identità restano controllati
   prima dell'installazione. Corruzione: si rilegge il testo e si ricostruisce.
   Il costo addizionale all'apertura viene misurato sotto. Il riempimento di
   allineamento non è usato e non entra nel CRC.

   Il CRC rileva corruzioni accidentali, non autentica un'immagine fabbricata
   con un CRC ricalcolato. Questa cache resta fuori dalla base fidata; la
   prova finale rilegge attraverso `egdb_raw`. L'immagine mappata, come i
   `.cpr1`, deve restare immutabile: modifiche in loco dopo la verifica non
   sono una fotografia protetta dal filesystem.

4. **Media, lettore non fidato: chiave e testo potevano riferirsi a versioni
   diverse.** `idx_id` veniva preso prima dell'attesa del lock; la lettura
   controllava solo la dimensione. Riproduttore deterministico: tenere il
   lock dell'immagine; avviare un'apertura; attendere con `inotify` l'apertura
   dell'ultimo `.cpr1`; sostituire un `.idx1`; liberare il lock. Prima si
   poteva costruire un'immagine con identità vecchie e testo nuovo.
   Correzione: `fstat` prima/dopo la lettura, confronto con l'identità
   registrata; controllo delle sorgenti prima della scrittura e prima del
   ritorno da `open()`. Vale anche il limite di risoluzione del punto 1.

5. **Bassa: risorse perse nei percorsi eccezionali.** Il buffer del lettore
   fidato veniva allocato dopo `open`: `bad_alloc` perdeva il descrittore.
   Riproduttore eseguibile `egdb_io_tests`, con il vero codice di libreria e
   `--wrap` del solo allocatore: fallire l'allocazione del testo, contare
   `/proc/self/fd` prima e dopo. Fallisce sul codice originale. Correzione:
   allocare prima di aprire, poi chiudere con una guardia locale. La stessa
   guardia protegge la lettura di `egdb`. Nell'immagine una mappa poteva
   restare aperta se un'allocazione successiva lanciava: ora ha una guardia
   fino all'installazione. Il percorso di scrittura poteva inoltre chiamare
   `close` due volte se la prima `close` segnalava errore: il descrittore viene
   invalidato prima di chiuderlo. Ritentare `close` può chiudere un
   descrittore nel frattempo riutilizzato da un altro thread.

6. **Media, scrittura della cache: temporaneo prevedibile con `O_TRUNC`.**
   Riproduttore: creare `image.tmp.<pid>` come collegamento simbolico a un
   file sentinella; costruire l'immagine. Il codice originale troncava la
   sentinella. Correzione: `mkostemp`, nome esclusivo e `O_CLOEXEC`; nessun
   collegamento preesistente seguito. Il test controlla la sentinella e un
   temporaneo parziale abbandonato. Nessuna scrittura nei database originali.

7. **Media, configurazione distruttiva della cache.** Con `index_image` uguale
   a un `.idx1` o `.cpr1` sorgente, il costruttore poteva sostituire quel file
   con l'immagine. Il successivo controllo delle sorgenti segnala l'errore ma
   arriva dopo la sostituzione. La documentazione vietava di mettere la cache
   nel database, senza impedire l'errore. Correzione: confronto di dispositivo
   e inode della destinazione con tutte le sorgenti prima di creare il lock.
   I test usano esclusivamente copie del sintetico e controllano sia il
   rifiuto sia l'integrità byte per byte della sorgente, per entrambe le
   estensioni. Nessuna prova distruttiva sui database reali.

8. **Media: primo uso dipendente dalla directory corrente.** Aprire con un
   percorso relativo (o `""`), cambiare directory, poi leggere una fetta non
   ancora usata: l'apertura differita cercava il `.idx1` relativamente alla
   nuova directory corrente. Anche rinominare la directory del database
   interrompeva letture che `Eager` continuava a fare. Correzione: un
   descrittore `O_PATH` della directory, `fstatat` per i metadati e `openat`
   per i file. Il descrittore è chiuso subito in `Eager`, altrimenti nella
   distruzione; `O_CLOEXEC` resta impostato. `O_PATH` non richiede il permesso
   di elencare la directory, preservando l'accesso ai nomi conosciuti. Non si
   cambiano i percorsi nei messaggi né il valore di `directory()`. Tre nuovi
   casi sintetici: percorso relativo, percorso vuoto e rinomina della
   directory con file immutati.

9. **Documentazione: l'equivalenza assoluta enunciata è troppo forte.** Non
   può valere per ogni contenuto e ogni modifica successiva all'apertura.
   Con due `.idx1` malformati, il primo uso del secondo non può conoscere
   l'errore del primo; con un errore in un file mai usato può dare un valore
   dove `Eager` non restituisce neppure un oggetto. Non si corregge questo
   leggendo tutti i file nel percorso pigro: sarebbe eliminare il beneficio
   richiesto. Il contratto corretto è equivalenza dei valori su file
   immutabili che superano i controlli, e stessi controlli/messaggi sul file
   effettivamente richiesto. Se un solo file è guasto, si ottiene il suo
   errore in entrambi i modi. Non si promette lo stesso primo errore fra
   guasti indipendenti né dopo modifiche delle sorgenti.

10. **Bassa, copertura della rete:** il ramo senza flat di differenziali,
    cursori e thread ignorava `DAMA_EGDB_INDEX_IMAGE`. Ora lo rispetta senza
    alterare le opzioni degli acceleratori delle altre prove. Una richiesta
    di immagine deve risultare costruita o mappata; con
    `DAMA_EGDB_REQUIRE_IMAGE_MAPPED=1` deve essere effettivamente mappata.
    I test finali preparano prima una cache valida e impongono questo stato:
    un ripiego privato non può più far apparire verde la prova con immagine.

### Che cosa è stato controllato e trovato corretto

La revisione copre l'intero diff di `c36eb3d^..c36eb3d` per `egdb_raw` e la
riga dell'adattatore; `4b4e2e4` non è usato come base implicita. Sono stati
letti integralmente `APERTURA_DATABASE.md`, il formato dei file, il codice
attuale del caricamento e `egdb/src/image.cpp`, e i chiamanti di apertura.

- **Pubblicazione e durata:** nessun campo di `Index` viene modificato dopo
  la pubblicazione. Proprietà e puntatore vengono installati sotto mutex;
  lo store release segue tutti i controlli; il load acquire del lettore li
  rende visibili. Le letture relaxed avvengono sotto lo stesso mutex. Non
  esistono pubblicazioni parziali dopo un'eccezione, né doppie inizializzazioni
  fra primo uso e `load_all`. Il trasferimento dei `unique_ptr` e gli store
  finali non lanciano. La distruzione richiede, come prima, assenza di utenti.
- **`fork`:** corretto da un processo a un solo thread, senza chiamate in
  corso: indici già pronti ereditati, altri letti indipendentemente nei figli.
  È aggiunta una prova con figlio e scadenza di sicurezza. Un fork mentre un
  altro thread tiene il mutex può lasciare il figlio bloccato; non è supportato
  usare la libreria nel figlio di un fork multithread prima di `exec`. Non
  aggiungo gestori `atfork`, stato globale o un protocollo di recupero alla
  base fidata. Il servizio del solver apre completamente il lettore veloce
  prima di creare i figli; il lock dell'immagine è già chiuso al ritorno.
- **File e chiavi:** per livelli caricati le regole di presenza, coppia,
  completezza e continuità sono rimaste le stesse. File estranei e livelli
  oltre `max_pieces` restano ignorati come prima. Ogni materiale normalizzato
  appartiene a un solo prefisso; parser e caricatore rifiutano materiale o
  colore non normalizzato e righe di un altro file. Gli slot locali preservano
  il vecchio numero di sottofette e gli stessi vettori. Un colore assente
  resta `NotStored`, una riga `.` resta `Unknown`, un valore unico non richiede
  byte compressi. La completezza viene controllata per l'intero file, non
  soltanto per la sottofetta cercata.
- **Ordine degli errori:** su un caricamento completo nuovo, lettura/controlli
  locali in ordine dei file, poi completezza in ordine dei materiali, come
  prima. C'è però un'imprecisione nel vecchio documento: prima il testo
  `.idx1` era letto e analizzato *prima* di mappare il `.cpr1` dello stesso
  file (lo mostra il diff); adesso tutte le mappe precedono ogni analisi.
  La differenza di precedenza I/O/formato riguarda quindi anche due errori
  nello stesso prefisso, non solo prefissi diversi. Il rifiuto non cambia.
- **CRC:** le tabelle successive applicano il passo riflesso a un ulteriore
  byte nullo; linearità del registro giustifica gli otto contributi XOR.
  L'assemblaggio del primo gruppo usa esplicitamente i byte, senza cast
  disallineati né dipendenza dall'endianness. Complementi iniziale/finale e
  coda byte per byte coincidono con la definizione. Le prove su allineamenti,
  lunghezze, CRC iniziali e aggiornamenti a pezzi e i CRC dei file reali sono
  conferme indipendenti, non l'unico argomento.
- **`read`:** cicla fino alla fine, accumula `ssize_t` positivi in `size_t`,
  ripete dopo `EINTR`, accetta letture corte; una fine anticipata o crescita
  non viene analizzata. Ora ogni richiesta è al massimo 1 GiB, senza cast a
  interi a 32 bit anche oltre 2 GiB. Il test I/O inietta un `EINTR` e letture
  da sette byte e confronta il CRC del testo effettivamente analizzato.
- **Calcolo spostato nel parser:** `sub_size` è assegnato a ogni `BASE` con
  dati dopo gli stessi controlli; solo una continuazione di quel `BASE` può
  usarlo. Dopo una riga a valore unico una continuazione è rifiutata prima
  dell'uso. Il valore è lo stesso del calcolo originario, anche quando
  cambiano materiale e numero di sottofetta.
- **Manifesto, verifiche e percorsi veloci:** nomi, dimensioni e CRC attesi
  producono lo stesso testo sui file immutabili; `max_pieces_loaded` dipende
  solo dalla presenza dei livelli. `verify_*` caricano tutto; il CRC degli
  indici è quello del testo analizzato. `FastReader` conserva i numeri dei
  blocchi per file e salta i checkpoint per i file oltre il suo limite; una
  lettura più grande passa correttamente al percorso ordinario. Riordino dei
  flussi e somme dei rapporti restano equivalenti.
- **Immagine e processi:** `flock` è su un descrittore distinto per apertura,
  gestisce `EINTR` ed è rilasciato alla chiusura. Il secondo controllo dopo
  il lock evita costruzioni duplicate. Temporaneo, `fdatasync`, poi `rename`
  evitano di pubblicare una costruzione interrotta. Manca `fsync` della
  cartella: dopo un arresto di alimentazione può sparire il nome nuovo;
  si ricostruisce. Non si perde correttezza. La sostituzione atomica di una
  cache o di un `.cpr1` lascia le mappe dei processi già aperti sul vecchio
  inode; il nuovo processo controlla la nuova identità. Ci sono prove con
  otto processi, otto thread, temporaneo abbandonato e immagine sostituita
  mentre il vecchio lettore continua a confrontarsi con `egdb_raw`.

Strutture, lookup e copertura (punti 1, 5, 6 della sezione 3 del vecchio
documento) hanno dunque un argomento diretto sul codice. La pubblicazione
del punto 4 è corretta, mentre la sua affermazione sul ritentativo era falsa.
I punti 2 e 7 richiedono immutabilità; il punto 3 non dava un'equivalenza
globale del primo errore. I punti 8 e 9 sono confermati anche dalle prove
integrate. Allocazioni fallite prima dell'inizio di un tentativo possono
essere ritentate: non sono errori dei file e non pubblicano dati. L'accesso
agli indici deve restare consentito fino al primo uso: non si conservano
descrittori aperti di tutti gli indici dopo un eventuale cambio di credenziali.
Un manifesto non autentica da solo il contenuto: contiene CRC **attesi**.
Resta necessaria la verifica iniziale con `verifica` e la conservazione dei
file verificati. Nemmeno `Eager` congela i `.cpr1` mappati: scritture in loco
sono visibili e un troncamento può produrre `SIGBUS`. Non attribuisco questa
proprietà preesistente al nuovo percorso pigro.

## Parte 2: misure e scelte

Job **36630**, cpu04, carico iniziale `0.01 0.24 1.28`, finale
`0.99 0.57 1.29`, otto core richiesti. Nessuna misura su un nodo sovraccarico.
Database completo, manifesto
`98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985`.

Riferimento prima della revisione, a caldo: lettura del testo 0,17 s,
CRC 0,177 s, analisi 1,218 s, costruzione 0,175 s. Primo uso su 1/3/51 fette
da 9–10 pezzi: circa 0,040/0,342/1,721 s; apertura pigra circa 3,5 ms.
Immagine già presente, senza flat: circa 1,5 ms, 536 104 960 byte condivisi.

Il confronto alternato conferma la penalità dell'immagine: casuali singole
343–350 ns senza immagine, 379–392 ns mappata, 343–351 ns con copia THP;
lotti da 16: 124,4–124,5 / 131,2–133,1 / 123,1–124,6 ns. Sono tempi CPU per
lettura, mediane interne di tre ripetizioni, due avvii separati. Non c'è
un'indirezione aggiunta nel percorso caldo: sono gli stessi puntatori
`start`, `meta` e `Sub::bucket`; cambia la memoria che li contiene.

I nodi osservati hanno kernel 6.8, THP anonime `madvise`, shmem `never`,
nessuna pagina hugetlb riservata (pool zero). Gli esperimenti successivi
separano copia anonima senza THP, memoria mappata, dimensione dei secchielli
e capacità effettiva di `MADV_COLLAPSE` su memoria condivisa senza privilegi.

### Primo uso e apertura: cambiamenti mantenuti

**36634**, cpu05, carico iniziale `0.05 0.55 1.63`, finale
`1.11 1.13 1.47`, tre ripetizioni alternate sullo stesso nodo. Mediane:

| Tempo reale | Riferimento `c36eb3d` | Solo cifre in un passaggio | Cifre e buffer posseduto |
|---|---:|---:|---:|
| Primo uso, 1 fetta | 40,4 ms | 37,9 ms | 35,6 ms |
| Primo uso, 3 fette | 341,1 ms | 308,8 ms | 300,5 ms |
| Primo uso, tutte le 51 fette da 9–10 | 1,7289 s | 1,5520 s | **1,5069 s** |
| `Eager`, database completo | 1,8212 s | 1,6392 s | **1,5964 s** |

Il primo cambiamento accumula le cifre nel ciclo che già le visitava,
eliminando il secondo passaggio; ordine di zeri iniziali, lunghezza e limite
numerico invariato. L'accumulatore è unsigned: su più di 12 cifre il valore
può avvolgersi ma viene sempre rifiutato; fino a 12 non può traboccare.
Il secondo usa `unique_ptr<char[]>` anziché azzerare una stringa prima di
riempirla con `read()`. I byte vengono usati soltanto dopo aver verificato
`got == dimensione` e l'identità finale: nessun byte non scritto è analizzato.
Il test di allocazione fallita copre sia l'allocatore della vecchia stringa
sia quello del nuovo array. Aggiunti casi numerici al limite di `uint32_t`,
numeri di 4 096 cifre e cambi di `BASE` fra dati e valori unici.

Non sono mantenuti prefetch dei checkpoint o secchielli dimezzati: i piccoli
vantaggi non erano stabili fra ripetizioni e tipi di interrogazione.

### Da dove viene il rallentamento dell'immagine

Nel job **36634**, lotti casuali: tabelle private THP 122,2 ns, immagine a
4 KiB 129,7 ns, tabelle anonime con soli indici a 4 KiB 130,3 ns. È un
controllo diretto del tipo di pagine con lo stesso codice di lookup: la
penalità nei lotti segue le pagine piccole. Senza `perf` non attribuisco un
numero di eventi TLB; la conclusione sulle traduzioni è un'inferenza da
questo esperimento e dall'assenza di un'indirezione diversa nel codice.

Il precedente documento era troppo pessimista sulla memoria condivisa:
**`MADV_COLLAPSE` funziona su shmem in sola lettura anche con
`shmem_enabled=never`**. Il probe alloca un `memfd`, lo riapre in sola lettura,
lo mappa allineato a 2 MiB e ottiene `ShmemPmdMapped: 16384 kB`. Hugetlb
esplicite invece non disponibili (`mmap`: `ENOMEM`, pool zero).

**36637**, cpu05, carico iniziale `0.10 0.10 0.44`, finale
`1.14 0.91 0.73`, immagine completa in un solo `memfd` ereditato da processi
che eseguono nuovi eseguibili; nessun file nominato in `/dev/shm` e nessuna
copia privata delle tabelle. Tre avvii separati, cinque milioni di confronti
aggiuntivi su 9–10 pezzi, tutti gli ingressi e due passate: zero differenze.

| CPU per lookup, mediana | Private THP | Immagine su disco | Immagine shmem THP |
|---|---:|---:|---:|
| Casuali, singole | 330,9 ns | 351,8 ns | 341,8 ns |
| Casuali, lotto 16 | 120,0 ns | 129,4 ns | **119,5 ns** |
| Ricerca, singole | 200,0 ns | 204,3 ns | 200,5 ns |
| Ricerca, lotto per nodo | 100,8 ns | 104,5 ns | 102,0 ns |

La penalità nei lotti casuali è eliminata. Il residuo sulle singole casuali
è circa il 3%; per distinguerlo da migrazione fra CPU/NUMA e allineamento
delle sezioni è stato fatto il controllo con affinità fissata del job 36640.
Nella prova separata di condivisione, sei delle otto mappe complete sono
state osservate contemporaneamente: RSS totale 3 141 240 KiB, PSS totale
massima osservata 496 537 KiB, `ShmemPmdMapped` totale 3 133 440 KiB. Le
istantanee non sono atomiche fra processi; mostrano circa mezzo GiB fisico
condiviso anziché una copia per lettore.

La libreria riconosce tmpfs/shmem con `fstatfs`, riserva un intervallo proprio,
lo allinea a 2 MiB e mappa il file soltanto dentro quell'intervallo. Prefisso
e coda sono rimossi rispettando la dimensione di pagina del sistema.
`MAP_FIXED` non sovrascrive mappe estranee. `MADV_HUGEPAGE` e `MADV_COLLAPSE`
sono tentativi: se il kernel rifiuta, restano le pagine normali. Non c'è
nessun nuovo ramo nel percorso caldo. Su disco ordinario questi nodi restano
a 4 KiB; per usare le pagine condivise grandi il file scelto per
`index_image` deve stare in tmpfs. L'opzione esistente `--indice-db FILE`
è sufficiente; non vengono cambiati solver o impostazioni del nodo.

### Il costo del controllo della cache

Rifiutare corruzioni interne richiede controllare anche i vettori. Il CRC
IEEE esistente avrebbe portato l'apertura dell'immagine da 4,6 a 213 ms.
Il nuovo CRC-32C usa l'istruzione SSE4.2 quando disponibile e un riferimento
software altrimenti; tre catene indipendenti sono riunite con una matrice
su GF(2). È solo codice di `egdb`, fuori dalla base fidata. Il CRC IEEE del
database e dei suoi manifesti non è cambiato. Prove con valore noto,
allineamenti, CRC iniziali, lunghezze oltre un MiB e aggiornamenti a pezzi.

Nel job 36637: checksum hardware seriale e disco 102,3 ms; tre catene e
disco **72,5 ms**; shmem preparato **53,8 ms**. Il primo processo che prepara
un backend shmem nuovo paga anche la compattazione (circa 0,27 s), i successivi
la riusano. Questo è un costo di integrità reale rispetto ai pochi ms senza
controllo: non viene nascosto nelle statistiche. Il controllo rende residenti
le pagine dell'immagine; la RSS sale di circa 511 MiB anche se le pagine sono
condivise. La statistica del solver basata sulla differenza di RSS può quindi
contarle come «database_indice_byte»; PSS e memoria anonima sono le misure
adatte per distinguere condivisione e copie private.

### Controllo con CPU fissata e scelte finali

**36640**, cpu05, CPU 0 fissata con `taskset` per allocazione, preparazione e
misura; carico iniziale `0.08 0.24 0.45`, finale `1.13 0.91 0.71`. Tre
avvii alternati, cinque ripetizioni interne, un milione di posizioni:

| CPU per lookup, mediana | Private THP | Immagine disco 4 KiB | Immagine shmem THP |
|---|---:|---:|---:|
| Casuali, singole | 315,1 ns | 326,5 ns | **315,0 ns** |
| Casuali, lotto 16 | 117,7 ns | 126,1 ns | **117,7 ns** |
| Ricerca, singole | 193,1 ns | 197,7 ns | **193,1 ns** |
| Ricerca, lotto per nodo | 98,0 ns | 101,9 ns | **98,2 ns** |

Su cpu05 la differenza residua delle misure non fissate non è dunque
riproducibile con stessa CPU e stessa collocazione iniziale della memoria.
Qui le pagine condivise grandi recuperano la velocità delle private senza
una copia per processo; il controllo finale su cpu04, riportato sotto,
mostra ancora un residuo nelle casuali singole. Portare anche l'inizio delle
tre sezioni a multipli di 2 MiB dà
314,9 / 117,5 / 193,2 / 98,2 ns: nessun vantaggio significativo, quasi 5 MB
di riempimento aggiuntivo. Questa variante **non è mantenuta**. Anche la
variante scartata supera il confronto aggiuntivo da cinque milioni di
posizioni, due passate, tutti gli ingressi.

Sono mantenuti soltanto: conversione decimale in un passaggio, buffer letto
senza azzeramento, integrità dell'immagine con CRC-32C e tre catene hardware,
allineamento della mappa shmem e richiesta esplicita delle THP condivise.
La geometria di blocchi, checkpoint e secchielli non cambia. Una cache su
filesystem ordinario resta utilizzabile e condivisa, con la penalità delle
pagine da 4 KiB; la via tmpfs/shmem la elimina nei lotti sui nodi provati.

Non basta cercare il `BASE` richiesto e ignorare il resto del testo: non c'è
una directory degli offset e i controlli di duplicazione, completezza e
contiguità dei flussi attraversano righe di altre sottofette. Un parser
parziale lascerebbe passare errori che `Eager` rifiuta. `mmap` del testo
eviterebbe una copia ma introdurrebbe `SIGBUS` in caso di troncamento durante
l'analisi; la lettura in un buffer posseduto mantiene i byte stabili mentre
il parser lavora. Le due ottimizzazioni mantenute sono piccole: accumulare
le cifre nella scansione già esistente ed evitare l'azzeramento del buffer
prima di `read()`.

I chiamanti sono stati controllati senza modificarli. Nel solver la via
ordinaria imposta già `flat_max_pieces=0` e passa `index_image`; la via raw
resta `Eager`. Nel servizio l'istanza è costruita nel padre prima dei fork.
La scansione apre sia l'adattatore pigro sia un secondo `egdb_raw` completo
per manifesto e `FastReader`; l'adattatore viene usato anche per la copertura,
quindi analizza di nuovo indici già analizzati dall'altro oggetto. In
`scan_fast.cpp`, il costruttore di `CoverTable` interroga tutti i 2 592
materiali/colori: forza tutti i file caricati, anche per una scansione piccola
su un database completo. Questo spiega perché il modo pigro da solo non
elimina l'apertura doppia nella scansione.
Condividere quell'oggetto eliminerebbe lavoro doppio, ma richiederebbe cambiare
l'interfaccia dell'adattatore e altre parti di `verify`, escluse dal compito.
Non cambio la riga del controllore: su sorgenti immutabili usa gli stessi
controlli sui file necessari e conserva il vantaggio dell'apertura pigra.

## Prove, dimensione della base fidata e riproduzione

WSL, solo sintetici, `nice -n 19`, compilazioni `-j1`: prima delle correzioni
sei asserzioni nuove fallite in `egdb_raw`, tre sulle tabelle dell'immagine,
e perdita di un descrittore nel test con allocazione fallita. Nessuna prova
o misura con il database reale è stata eseguita sul portatile.

**36632**, cpu05, carico iniziale `0.06 1.28 9.29`, finale
`1.28 1.28 2.17`: differenziali di `egdb` 8/8 senza e con immagine su
entrambi i database; tre confronti aggiuntivi da cinque milioni di posizioni
9–10, tutte le entrate e due passate, zero differenze. `verify` 27/27 su
entrambi i database, inclusi i rapporti memorizzati. `verifica` identica al
riferimento su entrambi. Tutte le prove reali di `egdb_raw` passano, comprese
le due prove pigro/immediato esaustive fino a cinque pezzi e da dieci milioni
di posizioni; il solo `unit` fallisce per quattro asserzioni del nuovo
riproduttore che riparava erroneamente anche i file sani. Quel riproduttore
ora ripara soltanto il file guasto. La suite completa non è quindi dichiarata
verde in questo job. Quattro differenziali Python sono saltati: prototipo
non presente fra le directory autorizzate/copiate, né in questa copia di lavoro.

Nel job 36632 ASan+UBSan non segnala errori del sanitizzatore, ma incontra le
stesse quattro asserzioni del riproduttore. TSan compila e non parte con
ASLR attivo (`FATAL: ThreadSanitizer: unexpected memory mapping`). Il job
finale sotto risolve anche questa limitazione dell'ambiente.

Conteggio `git diff --numstat -- egdb_raw/src egdb_raw/include`, rispetto a
`c36eb3d`: **+72 −31**, saldo +41 righe nella base fidata, commenti compresi
(`database.cpp` +59 −24; `idx1.cpp` +5 −3; intestazione pubblica +8 −4).
Rispetto a prima dell'apertura a richiesta (`c36eb3d^`), apertura e revisione
insieme: **+431 −178**. Nessuna riga di `verify` modificata in questa revisione.
CRC-32C, allineamento e collasso shmem restano interamente in `egdb`, fuori
dalla base fidata. I test e gli script non entrano in questo conteggio.

**36643, rete finale sull'albero mantenuto**, cpu04, carico iniziale
`0.13 0.08 0.08`, finale `1.39 1.48 2.04`: **zero fallimenti**, nessun warning
nelle compilazioni Release o con sanitizzatori.

- `egdb_raw`: 6 prove eseguite su 6 riuscite, su ciascun database; le altre
  4 sono i differenziali Python saltati perché manca il prototipo citato
  sopra. L'unitario termina con **9 918 167 controlli, zero errori**; passa
  anche `unit_io_faults`. Pigro/immediato: **291 719 288 posizioni** esaustive
  fino a cinque pezzi e **10 000 000 casuali** per database, con **8 thread**
  in corsa al primo uso, zero differenze; copertura, manifesto e due milioni
  di confronti `FastReader` compresi.
- `egdb`: **8/8** senza immagine e **8/8** con immagine realmente mappata,
  su ciascun database. Con shmem passano inoltre differenziali, cursori e
  thread su entrambi. Quattro confronti aggiuntivi 9–10 (senza immagine,
  costruzione, mappa da disco, mappa shmem), ciascuno cinque milioni di
  posizioni, tutte le entrate e due passate: zero differenze.
- `verify`: **27/27** su ciascun database, corpus e rapporti memorizzati
  compresi. `egdb_tool verifica` coincide byte per byte con il riferimento
  `c36eb3d`, su entrambi i database; manifesti invariati.
- **ASan+UBSan e TSan passano su entrambi i lettori**, includendo primi usi
  concorrenti, errori permanenti e costruttori concorrenti dell'immagine.
  TSan richiede `setarch x86_64 -R` per il solo processo; il primo avvio con
  ASLR fallisce prima di `main`, il secondo termina senza segnalazioni.
  Nessuna impostazione di sistema modificata. I quattro log positivi sono
  `san_addressundefined_egdb_raw.log`, `san_addressundefined_egdb.log`,
  `san_thread_egdb_raw_noaslr.log`, `san_thread_egdb_noaslr.log`.

Misure finali dello stesso job, CPU 0, tre ripetizioni esterne e tre interne,
un milione di posizioni; mediane CPU in ns/lettura:

| Database e carico | Privato THP | Immagine disco | Immagine shmem |
|---|---:|---:|---:|
| 2–8, casuale singola | 204,9 | 209,6 | 205,8 |
| 2–8, casuale lotto 16 | 111,7 | 114,1 | 112,5 |
| 2–8, ricerca singola | 126,0 | 126,8 | 126,4 |
| 2–8, lotto nodo | 93,8 | 94,2 | 93,8 |
| 9–10, casuale singola | 287,3 | 305,8 | 294,5 |
| 9–10, casuale lotto 16 | 116,4 | 124,1 | 116,0 |
| 9–10, ricerca singola | 175,3 | 178,9 | 175,1 |
| 9–10, lotto nodo | 96,6 | 100,2 | 96,8 |

Su cpu04 resta quindi **+2,5%** nella casuale singola shmem rispetto al
privato, contro +6,4% su disco; negli altri carichi la differenza è entro
l'1%. Su cpu05 il confronto fissato del job 36640 era equivalente anche
nella casuale singola. Non prometto eliminazione universale della penalità:
non c'è `perf` per distinguere il residuo fra TLB, cache e collocazione fisica.
Le tre mediane esterne disco per il lotto 9–10 sono 115,5/124,1/124,5 ns:
la tabella conserva la mediana, senza nascondere questa variabilità.

Letture pure del fidato, seconda passata di un milione di posizioni,
mediana CPU di tre processi alternati vecchio/nuovo: **1,1356/1,1346 s**
su 2–8; **1,1673/1,1675 s** sul completo 2–10. Nessuna regressione
misurabile. I tempi delle suite con quattro test contemporanei sono prove
di correttezza, non misure di prestazione.

Script con prefisso `apri2_` in `egdb/cluster_jobs`. Dalla radice della copia
di lavoro, PowerShell, un job alla volta:

```powershell
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 15 16 egdb/cluster_jobs/apri2_01_base.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 90 24 egdb/cluster_jobs/apri2_02_correttezza.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 20 16 egdb/cluster_jobs/apri2_03_esperimenti.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 20 16 egdb/cluster_jobs/apri2_05_condivisa.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 15 16 egdb/cluster_jobs/apri2_06_allineamento.sh egdb_raw egdb core verify solver ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh apri2 8 90 24 egdb/cluster_jobs/apri2_04_finale.sh egdb_raw egdb core verify solver ref corpus scripts docs
```

Le build e le immagini grandi sono in `$SCRATCH`; `$BUILD/apri2-base` e
`$BUILD/apri2-fix` conservano soltanto tre piccoli eseguibili per confronti
alternati. I rapporti di scansione vengono copiati in `$SCRATCH/rapporti` e
passati con `DAMA_SCAN_REPORTS`. Il wrapper originale resta invariato.
Lo script 01 usa `apri2_base.tar.gz`, archivio `git archive c36eb3d` dei due
lettori, di `core` e delle regole: il riferimento rimane riproducibile anche
dopo le modifiche non committate della revisione.
`apri2_correzioni.tar.gz` conserva lo stato corretto prima delle ottimizzazioni
per ripetere i confronti del job 03; `apri2_prima_shmem.tar.gz` conserva lo
stato con checksum hardware seriale prima delle mappe grandi e delle tre
catene, per il job 05. Non contengono database. Lo script 06 normalizza
esplicitamente l'allineamento delle sezioni nelle copie di prova.
Lo script 04 usa il codice corrente e rifà tutta la rete, i confronti con
memfd e misure fissate su una CPU. I processi avviati dal runner memfd sono
attesi e terminano con il padre in caso di errore. I backend senza nome
scompaiono quando si chiude l'ultima mappa; nessun servizio resta avviato.
