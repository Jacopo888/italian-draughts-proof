# Aprire il database senza pagarlo: lettura al primo uso e indice condiviso

Registro del 14 novembre 2026. Misure soltanto sul cluster, con
`scripts/cluster/sol_job.sh`, etichetta `apri`, un job per volta, nodo con il
database completo 2–10 pezzi (`SOL_FULLDB=1`). Codice cambiato: `egdb_raw/`
(lettore fidato), `egdb/` (lettore veloce, non fidato), una riga di `verify/`,
un'opzione del risolutore. Il punto di partenza è `docs/PROFILO_CATENA.md`:
con il database a 10 pezzi aprirlo costava più che usarlo.

## In breve

- **Dove andava il tempo** (sezione 1): un'apertura del 2–10 leggeva,
  controllava e analizzava tutti i 96 `.idx1` (528 MB di testo): 3,9 s a caldo,
  5,2 s a freddo, 296 MB (lettore fidato) o 708 MB (lettore veloce) di memoria
  privata. Lettura con gli stream 0,85 s, CRC-32 byte per byte 1,08 s, analisi
  1,88 s, costruzione 0,18 s; elenco della cartella, mappe dei `.cpr1` e
  manifesto meno di un millisecondo.
- **Lettore fidato**: nuovo modo `Database::Loading::OnFirstUse`. `open()` fa
  solo ciò che non legge un `.idx1` (regole sui file, mappe, manifesto): 1–4 ms
  e 0,3 MB. Un file si legge e si controlla — con gli stessi controlli, lo
  stesso codice e lo stesso messaggio d'errore — la prima volta che una chiamata
  ne ha bisogno; un file malformato è rifiutato a quel punto e a ogni uso
  successivo, mai interpretato. `Eager` resta il valore predefinito
  (`egdb_tool verifica`, scansione). Il controllore usa `OnFirstUse` (una riga in
  `verify/`). Più veloce anche l'apertura completa: 1,9 s invece di 3,9 s
  (lettura con `read`, CRC a 8 byte per passo, una chiamata ripetuta tolta dal
  parser).
- **Lettore veloce**: immagine condivisa dell'indice (`Options::index_image`,
  nel risolutore `--indice-db FILE`), costruita una volta per nodo sotto un
  `flock`, legata al manifesto e all'identità `stat` di ogni file, mai nella
  cartella del database: aprire costa 3–6 ms e 0,6 MB, le tabelle (536 MB) sono
  pagine condivise da tutti i processi. Senza immagine l'apertura costa 2,2 s
  invece di 3,9 s.
- **Effetto** (job 36624, sezione 5): `dama_verify cert` da 3,96 s e 393 MB a
  **0,02 s e 5 MB** (certificato piccolo), da 4,14 s a **0,33 s** (1,7 MB,
  36 037 record); 28 verifiche insieme da 4,8 s a 0,04 s. Avvio di un lavoro del
  risolutore da 3,93 s e 745 MB d'indice a **0,02 s e 1,2 MB**; 28 avvii insieme
  da 4,87 s a 0,055 s; `classifica` da 3,92 s a 0,01 s. Lavoratore lungo che
  tocca tutte le fette: paga ogni file una volta (`egdb_raw`), o nulla
  (`egdb` con l'immagine, 0,005 s di apertura e l'indice condiviso).
- **Nessuna risposta cambia**: stessi valori su ogni posizione fino a 5 pezzi
  (291 719 288) e su 10 000 000 posizioni casuali del 2–10 con 28 thread in
  gara sul primo uso, stessi messaggi sui file malformati, stessi manifesti
  (`7a46c08f…`, `98caf23f…`), stessa uscita di `egdb_tool verifica` sul 2–8 e
  sul 2–10, stessi verdetti del controllore, stessi certificati del risolutore
  con e senza immagine; tutte le prove di `egdb_raw`, `egdb` e `verify`
  passano (sezione 4).
- **Velocità delle letture**: invariata (entro l'1%) per `egdb_raw` in entrambi
  i modi e per `egdb` senza immagine; con l'immagine +2–8% di CPU per lettura
  sulle fette da 9–10 pezzi, perché questi nodi non danno pagine enormi alle
  mappe di file; l'opzione `index_image_huge_copy` riporta la velocità di prima
  al prezzo di una copia privata (5.6).
- Job: **36612** (misure di prima), **36616** (prove), **36623** (misure,
  interrotto da un errore dello script), **36624** (misure prima/dopo),
  **36625** (pagine enormi e velocità con l'immagine), **36626** (prove
  sull'albero finale).

## 1. Dove andavano il tempo e la memoria

Job **36612** (cpu04, carico 0,1–1,7, database 2–10 sul disco locale del nodo:
96 file `.idx1` per 528 583 534 byte di testo, 30 798 768 righe di blocco in
3 402 righe `BASE`; 96 `.cpr1` per 126 GB). Lo strumento `egdb_apertura passi`
ripete uno per uno i passi di un'apertura `Eager` (sezione 6). «Freddo» = i
`.idx1` tolti dalla cache delle pagine con `posix_fadvise(DONTNEED)` subito
prima; «caldo» = subito dopo un'altra apertura.

| Passo | Freddo | Caldo | Note |
|---|---:|---:|---|
| elenco della cartella (`stat` di 192 file) | 0,7 ms | 1,2 ms | |
| lettura dei `.idx1` con `ifstream` → `ostringstream` → `string` | 2,19 s | 0,85 s | 0,65 s di sistema: due copie, 323 000 page fault |
| la stessa lettura con `open`/`read` in una stringa della dimensione giusta | | 0,17 s | |
| CRC-32 del testo (byte per byte) | 1,09 s | 1,08 s | serve solo a `verify_crc` |
| analisi (`parse_idx1`) | 1,88 s | 1,89 s | 61 ns per riga; a ogni riga ricalcolava `slice_size` |
| costruzione dei vettori globali | 0,18 s | 0,18 s | |
| `mmap` dei 96 `.cpr1` | 0,4 ms | 0,4 ms | |
| manifesto (SHA-256 di ~10 KB) | < 0,1 ms | < 0,1 ms | |

Memoria: l'indice analizzato occupa 176 MB (6 byte per blocco); il processo
finiva l'apertura con 296 MB anonimi (vettori cresciuti per raddoppio, memoria
rilasciata ma non resa) e un picco di 760 MB durante l'analisi (testo e voci di
ogni file insieme). Aperture intere:

| | Tempo reale (caldo) | Freddo | Memoria anonima dopo l'apertura |
|---|---:|---:|---:|
| `egdb_raw` `Eager` (controllore, scansione, `egdb_tool`) | 3,90 s | 5,15 s | 296 MB |
| `egdb` (risolutore, `flat 0`) | 3,85 s | 5,16 s | 708 MB (indice 536 MB: inizi, cataloghi, secchielli) |
| 28 processi insieme, ciascuno | 4,6 s | | stessi valori, 28 volte |

`egdb` costa quanto `egdb_raw` più la costruzione delle tabelle (secchielli,
linee) e un hash FNV byte per byte su tutto il testo (l'identità della sorgente
per l'acceleratore), meno il CRC. Nel risolutore la stessa apertura vale 3,2 s e
745 MB (`database_indice_byte`), nel controllore 4,1 s e 394 MB di RSS:
PROFILO_CATENA 2.

Conclusione delle misure: (a) quasi tutto il tempo è leggere, controllare e
analizzare testo che una chiamata del controllore o un lavoro breve non usa:
un certificato tocca qualche fetta, l'apertura le analizza tutte e 210; (b) una
parte (stream, CRC byte per byte, `slice_size` per riga, vettori che
raddoppiano) era lenta senza motivo; (c) nel risolutore ogni processo rifà la
stessa analisi e tiene la stessa copia privata dell'indice.

## 2. Che cosa è cambiato

### 2.1 Lettore fidato (`egdb_raw/`): lettura al primo uso

`Database::open(cartella, max_pezzi, caricamento)` ha un terzo argomento,
`Database::Loading`, con due valori:

- `Eager` (il valore predefinito): come prima, `open()` legge e controlla ogni
  `.idx1`. È il modo di `egdb_tool verifica`, della scansione di coerenza e di
  ogni chiamante che non dice nulla.
- `OnFirstUse`: `open()` fa tutto ciò che non richiede di leggere un `.idx1`, e
  il `.idx1` di un file viene letto e controllato la prima volta che una
  chiamata ha bisogno di una delle sue fette.

**Che cosa `open()` garantisce ancora, in entrambi i modi.** Le regole
sull'insieme dei file (README di `egdb_raw`, «Files and directory rules»):
`db2`…`db7` presenti, per 8, 9, 10 pezzi tutti o nessuno, nessun livello senza
il precedente, `.cpr1` e `.idx1` a coppie; gli stessi errori con gli stessi
messaggi. Ogni `.cpr1` è aperto, misurato e mappato in sola lettura; ogni
`.idx1` è misurato con `stat`. Il manifesto è calcolato (stesso testo, stessa
impronta: sezione 3, punto 7). La tabella che dice in quale file sta ogni fetta
normalizzata (`slice_file_prefix`, FORMATO 2.1). Il numero di pezzi caricato
(`max_pieces_loaded`), da cui dipendono le risposte `NOT_COVERED`.

**Che cosa si sposta al primo uso, con `OnFirstUse`.** Per il file della fetta
di cui una chiamata ha bisogno: la lettura del `.idx1` (intero, con una
`read`), il suo CRC-32, l'analisi (`parse_idx1`) con tutti i controlli per riga,
i controlli fra righe e la disposizione dei flussi rispetto alla dimensione del
`.cpr1` (FORMATO 5.1, 5.2), i controlli «ogni fetta ha almeno un colore, ogni
colore memorizzato ha una riga per ogni sotto-fetta» (FORMATO 6, 4.4) per le
fette di quel file. Sono le stesse funzioni, chiamate con gli stessi argomenti,
dell'apertura `Eager`. Un solo controllo nuovo: il `.idx1` deve avere ancora la
dimensione vista da `open()`, altrimenti `FormatError` (così il testo analizzato
è sempre quello che il manifesto descrive).

Hanno bisogno di un file: `lookup` e `coverage` di un materiale che il database
memorizza (cioè con entrambi i lati presenti, al più 5 pezzi per lato e al più
il numero di pezzi caricato), `load_all()`, `verify_crc()`, `verify_decode()`,
la costruzione di un `FastReader` (i file fino al suo `max_pieces`) e un suo
`lookup` di una fetta più grande. Non hanno bisogno di nessun file, in entrambi
i modi: le posizioni con un lato senza pezzi, i materiali non coperti, le
posizioni non valide.

**Fallimento.** Un file malformato o illeggibile fa lanciare alla chiamata che
ne ha bisogno l'eccezione che l'apertura `Eager` avrebbe lanciato, con lo stesso
messaggio (`FormatError`, o `std::system_error` per l'I/O), e la fa lanciare di
nuovo a ogni chiamata successiva che ne ha bisogno: nulla di un file è reso
visibile finché il file non ha passato tutti i controlli, e da un tentativo
fallito non resta nulla. Non viene mai interpretato. Le chiamate che hanno
bisogno solo di altri file non cambiano. `load_all()` lancia quello che
l'apertura `Eager` avrebbe lanciato.

**Concorrenza.** Un mutex per database serializza le letture dei file; un file
già letto si raggiunge con una sola lettura atomica *acquire* del suo puntatore,
senza mutex. Molti thread che chiedono insieme lo stesso file: il primo lo legge,
gli altri aspettano il mutex e poi trovano il puntatore già pubblicato; se il
file è malformato ognuno riceve lo stesso errore.

**Velocità dell'analisi (punto 3 del compito).** Tre cambiamenti semplici, per
entrambi i modi: (a) il file si legge con `open`/`read` in una stringa della sua
dimensione, invece che con `ifstream` copiato in un `ostringstream` e poi in una
stringa (prima 0,85 s a caldo per 528 MB, dopo 0,17 s); (b) in `parse_idx1` la
dimensione della sotto-fetta, usata per controllare ogni riga di
continuazione, si calcola una volta per riga `BASE` invece che a ogni riga
(30,8 milioni di chiamate a `slice_size` in meno; stesso valore, perché le righe
di continuazione appartengono sempre alla riga `BASE` precedente); (c) il CRC-32
elabora 8 byte per passo (le 8 tabelle classiche, «slicing by 8») invece di uno.
Inoltre i vettori di un file sono riservati alla dimensione giusta prima di
essere riempiti, e non ci sono più vettori globali che crescono raddoppiando.
Nessuna analisi «furba»: il parser resta quello di prima, riga per riga.

### 2.2 Lettore veloce (`egdb/`): indice condiviso

Nel risolutore la lettura al primo uso non sarebbe la scelta giusta: con il
servizio (`dama_solver servizio`, PROFILO_CATENA 4.1) i lavoratori sono figli di
un processo che ha già aperto il database, e ciò che un figlio leggesse dopo il
`fork` sarebbe privato e rifatto a ogni lavoro. Serve invece che l'indice
analizzato sia **uno per nodo, condiviso da tutti i processi**, e che aprirlo
non costi nulla. È la direzione 4 del compito, ed è quella realizzata in `egdb/`:

- `Options::index_image = FILE` (opzione del risolutore `--indice-db FILE`). Se
  `FILE` esiste ed è stato fatto dagli stessi file, `open()` lo mappa in sola
  lettura e non legge nessun `.idx1`: le tabelle dei blocchi (inizio, catalogo e
  permutazione, secchielli) sono pagine di un file, condivise da tutti i processi
  che lo mappano attraverso la cache delle pagine. Resta privata la tabella delle
  sotto-fette (64 byte ciascuna) e, come senza immagine, le linee dei punti di
  controllo che ogni processo costruisce quando scandisce un blocco.
- Se `FILE` non c'è o non va bene, `open()` legge i `.idx1` come prima e scrive
  `FILE` (file temporaneo, `fdatasync`, `rename`) tenendo un `flock` su
  `FILE.lock`: i processi che partono insieme aspettano il primo e poi mappano il
  suo file. Un file che non si può scrivere non è un errore: quell'apertura legge
  i `.idx1` e basta.
- «Gli stessi file»: l'immagine registra il manifesto di `egdb_raw` (nomi,
  dimensioni, CRC attesi), l'identità `stat` di ogni `.idx1` e `.cpr1`
  (dimensione, dispositivo, inode, mtime, ctime: un file sostituito o riscritto
  la cambia, e la ctime non si può rimettere indietro), e ciò da cui le tabelle
  dipendono (`max_pieces`, dimensioni delle strutture, geometria dei punti di
  controllo e dei secchielli). Qualunque differenza: non si usa, si ricostruisce.
  Prima dell'uso ogni descrittore di sotto-fetta è controllato rispetto alla
  cartella (il suo file, la sua dimensione, il suo flusso dentro il `.cpr1`, i
  suoi intervalli di blocchi e di secchielli dentro l'immagine), così un file
  rovinato o estraneo è rifiutato invece che letto; i tre vettori sono usati
  come scritti (il file compare solo con `rename`, quando è completo).
- Sta sul disco locale del nodo (`$SCRATCH`) o accanto alla build, mai nella
  cartella del database. Il lettore fidato non ne dipende in alcun modo.

L'apertura senza immagine è anche diventata più economica: lettura con `read`
invece che con gli stream, e l'identità della sorgente (per l'acceleratore e
l'immagine) dalla `stat` dei file invece che da un hash di 528 MB di testo.
L'analisi è quella di `egdb_raw` (`parse_idx1`), quindi più veloce anch'essa.

Non è stata fatta una lettura al primo uso anche in `egdb`: richiederebbe di
numerare i blocchi per file invece che globalmente (le tabelle globali che il
percorso caldo indicizza con `Sub::first`), e con l'immagine non servirebbe:
l'apertura costa già millisecondi e nulla di privato.

### 2.2 Lettore veloce (`egdb/`): indice condiviso

<!-- SEZ22 -->

### 2.3 Le righe cambiate fuori dai due lettori

- `verify/src/cert_kingsrow2.cpp`, una riga, in `open_kingsrow2`:
  `egdb_raw::Database::open(directory)` →
  `egdb_raw::Database::open(directory, 10, egdb_raw::Database::Loading::OnFirstUse)`.
  Effetti sul controllore e sulla scansione: sezione 3, punto 9.
- Risolutore (`solver/src/`), opzione `--indice-db FILE`: una riga in
  `make_instance` (`main.cpp`), `"--indice-db"` aggiunto a `kInstanceOptions`
  (le richieste al servizio devono avere le stesse opzioni d'istanza del
  servizio) e al commento d'uso di `servizio`, il campo `index_image` in
  `DamaDbConfig` (`instance.hpp`), una riga in `instance_dama.cpp`
  (`opts.index_image = cfg.index_image`). Senza l'opzione il risolutore si
  comporta come prima (con l'apertura più veloce di 2.2).
- `egdb_raw/tool/egdb_tool.cpp`: opzione `--pigra` prima del comando.
- Strumenti e prove: `egdb/tool/egdb_apertura.cpp` (nuovo), `egdb_bench
  --index-image FILE [--index-image-huge-copy]`, `egdb_raw/tests/lazy_tests.cpp`
  (nuovo), prove aggiunte in `egdb_raw/tests/unit_tests.cpp` ed
  `egdb/tests/unit_tests.cpp`, `DAMA_EGDB_INDEX_IMAGE` in
  `egdb/tests/db_tests.cpp`, `--pigra` in `egdb_raw/tests/diff_prototype.py`;
  script dei job in `egdb/cluster_jobs/apri_*.sh` e l'archivio del codice di
  prima `egdb/cluster_jobs/apri_base.tar.gz`.

Righe nella base fidata (`egdb_raw/src`, `egdb_raw/include`, conteggio di
`git diff --numstat`): `database.cpp` +311 −156 (di cui una cinquantina sono
`verify_decode` reindentato dentro il ciclo per file e il corpo di `load_file`
spostato in `read_index`), `egdb_raw.hpp` +44 −11 (quasi tutto commenti),
`decode.cpp` +23 −4 (CRC-32), `idx1.cpp` +2 −1, `fast.hpp` +6 −2; `verify/`
+1 −1.

## 3. Perché nessuna risposta può cambiare (parte fidata)

Le modifiche a `egdb_raw/src/` sono in `database.cpp` (la struttura dei dati
letti, l'apertura, il caricamento per file), `decode.cpp` (CRC-32), `idx1.cpp`
(una riga). Il ragionamento, punto per punto:

1. **Stessi dati, divisi per file.** Prima i descrittori delle sotto-fette, gli
   indici dei blocchi, i cataloghi, le permutazioni e gli «slot» (una voce per
   fetta e colore) erano vettori globali riempiti file dopo file. Ora ogni file
   ha il suo `Index` con gli stessi campi, riempiti dallo stesso codice
   (`read_index` è il corpo di `load_file` di prima: cambiano solo i vettori di
   destinazione). Ogni fetta normalizzata appartiene a un solo file
   (`slice_file_prefix`, FORMATO 2.1) e una riga `BASE` di una fetta di un altro
   file è rifiutata («does not belong to this file», come prima): quindi lo slot
   di una fetta era già scritto soltanto dalle righe del suo file, e tenerlo
   nell'`Index` di quel file non cambia nessun valore. Dove sta lo slot
   (`keys[]`: file e posizione) è deciso in `open()` con le stesse due funzioni
   che decidono l'appartenenza (`normalized_slices`, `slice_file_prefix`);
   `read_index` controlla anche che la chiave della riga indichi il proprio file.
2. **Stesso testo, stessa analisi.** Il `.idx1` si legge intero con `read`
   (gli stessi byte che dava `ifstream`), con il controllo in più che la
   dimensione sia quella vista da `open()`. Il CRC-32 nuovo è provato uguale
   alla definizione byte per byte (sezione 4) e dà i 192 CRC attesi sui file
   veri. In `parse_idx1` cambia solo da dove viene la dimensione della
   sotto-fetta usata nel controllo di una riga di continuazione: calcolata alla
   riga `BASE` invece che ricalcolata a ogni riga dagli stessi dati della stessa
   riga `BASE` (le righe di continuazione appartengono a `out.back()`, che è
   l'ultima riga `BASE` con dati: unica possibilità ammessa dal parser).
3. **Stessi controlli, nello stesso ordine.** `load_files(insieme)` legge e
   controlla i file dell'insieme uno dopo l'altro nell'ordine dei file
   (`read_index`), poi controlla la completezza delle loro fette nell'ordine dei
   livelli e di `normalized_slices` (`check_slice` è il corpo del ciclo finale
   di `load` di prima). L'apertura `Eager` chiama `load_files(tutti)`: stesso
   ordine di prima, quindi stesso primo errore e stesso messaggio. Al primo uso
   `load_files({file})` fa gli stessi controlli ristretti a quel file; se solo
   quel file è malformato, l'errore è lo stesso che avrebbe dato `Eager`
   (provato su nove tipi di file malformati, sezione 4). Un'unica differenza di
   ordine, solo fra errori diversi: prima un `.cpr1` si apriva e mappava subito
   prima di leggere il `.idx1` dello stesso file, ora tutti i `.cpr1` sono
   mappati in `open()` prima di leggere qualsiasi `.idx1`; se un `.cpr1` non si
   può aprire o mappare (errore di I/O) e un `.idx1` precedente è malformato,
   ora si riporta l'errore di I/O. Il rifiuto resta.
4. **Nulla di visibile a metà.** Un `Index` è costruito in una variabile locale,
   controllato per intero e solo allora pubblicato (scrittura *release* del
   puntatore, sotto il mutex); chi lo usa lo legge con *acquire*. Se un
   controllo fallisce non si pubblica nulla, e la chiamata successiva rifà la
   lettura e fallisce allo stesso modo. Un `Index` pubblicato non cambia più. Gli
   unici dati scritti dopo `open()` sono questi puntatori e gli `Index` che
   indicano.
5. **Stessa lettura di un valore.** `lookup` fa gli stessi passi di FORMATO 8
   (posizione valida, ritorni anticipati, copertura, normalizzazione, indice,
   sotto-fetta, blocco, decodifica); cambia solo il vettore da cui legge indici,
   cataloghi e permutazioni (quelli dell'`Index` del file della fetta invece di
   quelli globali, con gli stessi valori per il punto 1).
6. **Stessa copertura.** I limiti (lato senza pezzi, più di 5 per lato, più
   pezzi del livello caricato) sono decisi prima di leggere qualsiasi file, in
   entrambi i modi, dagli stessi dati di `open()`. Per un materiale coperto si
   legge il file della sua fetta e si prende la stessa decisione
   (`Stored` / `NotStored`; `NotCovered` per una fetta senza colori non può
   accadere perché il file sarebbe stato rifiutato, prima come ora).
7. **Stesso manifesto.** Il testo è fatto di nomi (dalla tabella dei CRC della
   DLL, come prima), dimensioni dei `.cpr1` (da `fstat`, come prima),
   dimensioni dei `.idx1` e CRC attesi. La dimensione di un `.idx1` era la
   lunghezza del testo letto; ora è la dimensione data da `stat` in `open()`, e
   un testo letto di lunghezza diversa è rifiutato: per un file regolare non
   modificato sono lo stesso numero. Il valore è controllato sui file veri (i
   due valori noti, sezione 4). Costa una `stat` per file e lo SHA-256 di circa
   10 KB di testo: millisecondi.
8. **Verifiche e percorsi veloci.** `verify_crc` e `verify_decode` chiamano
   `load_all()` e poi percorrono gli stessi dati nello stesso ordine (file per
   file, flussi in ordine di posizione): stessi rapporti, provati uguali su 2–8
   e uguali al programma di prima su 2–8 e 2–10 (`egdb_tool verifica`).
   `FastReader` costruisce gli stessi punti di controllo, ora con un indice per
   file.
9. **Il controllore.** `dama_verify cert` apre il database con `OnFirstUse`
   (una riga in `verify/src/cert_kingsrow2.cpp`). Con un database valido le sue
   letture e la sua copertura sono quelle di prima (punti 5 e 6), quindi gli
   stessi verdetti. Con un `.idx1` malformato che il certificato usa, prima il
   controllore usciva con il codice 2 («database non apribile»), ora la lettura
   lancia e il controllore risponde `NON_VALIDO E_INTERNO` con il messaggio e il
   codice 3: mai `VALIDO`. Con un `.idx1` malformato che il certificato non usa,
   prima usciva con 2, ora può rispondere `VALIDO`: il verdetto dipende solo dai
   valori letti, e la premessa che cita il manifesto resta scaricabile solo dove
   `egdb_tool verifica` (che apre `Eager` e legge tutto) è passata, come prima.
   La scansione apre con `open_kingsrow2` (ora `OnFirstUse`) e subito dopo, nella
   stessa funzione, con `Database::open` `Eager`: un database malformato è
   rifiutato all'apertura come prima; cambia solo il testo dell'errore, senza il
   prefisso «--db kingsrow2: database non apribile:».

## 4. Prove

Sul cluster, job **36616** (tutto il codice nuovo, g++ 13.3, database 2–8 e
2–10), ripetute sull'albero finale nel job **36626** (sezione 6). In locale (WSL,
g++ 15) le prove senza database.

| Richiesta | Prova | Esito |
|---|---|---|
| (a) pigro = immediato, esaustivo | `egdb_lazy_tests` (`db_lazy_vs_eager`): ogni posizione valida fino a 5 pezzi, entrambi i tratti, 28 thread su un database `OnFirstUse` appena aperto | 291 719 288 posizioni sul 2–10 (e sul 2–8), 0 differenze |
| (a) pigro = immediato, casuale | stesso programma: 10 000 000 posizioni su tutte le fette del 2–10 (8 398 390 di materiali memorizzati in entrambi gli orientamenti e tratti, catture comprese; 500 586 con un lato senza pezzi; 600 789 non coperte; 500 235 non valide); risposte: WIN 3 652 761, LOSS 2 751 597, DRAW 1 635 381, NOT_COVERED 600 789, **NOT_STORED 859 237**, non valide 500 235 | 0 differenze; anche la copertura di ogni materiale (8 192 coppie), `FastReader` sui due (2 000 000), dopo `load_all` |
| (a) sintetico | `unit` (`loading on first use`): la cartella sintetica di `egdb_raw` con `UNKNOWN`, righe `.` e un colore non memorizzato; ~20 000 posizioni di ogni materiale fino a 8 pezzi, copertura, `verify_*`, `FastReader` | uguali |
| (b) file malformati | `unit`: le prove negative esistenti invariate (modo `Eager`), più gli stessi 6 casi e 3 nuovi (testo troncato, errore di sintassi, file vuoto) con `OnFirstUse`: apertura riuscita, primo `lookup` e `coverage` del file rifiutati con **lo stesso messaggio** dell'apertura `Eager`, di nuovo a ogni chiamata, `load_all`/`verify_*` lo stesso; gli altri file non toccati; le regole sull'insieme dei file ancora all'apertura; un `.idx1` che cambia dimensione dopo l'apertura rifiutato | tutto passa |
| (c) concorrenza | `unit`: 5 × 16 thread sul primo uso degli stessi file; 8 thread su un file malformato (tutti lo stesso errore); `egdb_lazy_tests`: 28 thread che percorrono le stesse posizioni nello stesso ordine su un database appena aperto, poi tutti le stesse 100 000 | 0 differenze |
| (d) manifesto | `egdb_lazy_tests`, `egdb_tool manifesto` prima/dopo/`--pigra` | `7a46c08f…949d946d` (2–8, 90 file) e `98caf23f…2a09c985` (2–10, 192 file) in tutti i modi |
| (e) `egdb_tool verifica` | prima / dopo / dopo `--pigra` su 2–8; prima / dopo su 2–10 | testo d'uscita identico (sezione 5.7) |
| CRC-32 | `unit`: ogni lunghezza 0–300 a ogni allineamento 0–7, contenuto e CRC iniziale casuali, a pezzi; un milione di `a` (0xdc25bfbc, verificato anche con zlib); i 192 CRC dei file veri | uguali |
| `egdb_raw` intero | `ctest` (unità, vettori, percorsi veloci, `verifica`, pigro) sul 2–8; `egdb_fast_tests` sul 2–10 (5 000 000 posizioni, punti di controllo fino a 10) | 9/9 (4 saltate: il prototipo Python non è sul cluster; passano in locale anche in modo `--pigra`), 0 differenze |
| `egdb` intero | `ctest` sul 2–8 senza e con `DAMA_EGDB_INDEX_IMAGE`; `egdb_db_tests_native full` sul 2–10 con l'immagine costruita e poi mappata (5 000 000 posizioni da 9–10 pezzi, ogni punto d'ingresso, due passate) | 8/8, 6/6, 0 differenze |
| immagine `egdb` | `unit`: costruita, mappata, ricostruita se la magia è rovinata, se è troncata, se i descrittori puntano fuori dai file, se un `.idx1` è riscritto, se cambia `max_pieces`; non scritta dove non si può (stato 3, risposte uguali); 8 thread insieme: una sola costruzione; copia THP: risposte uguali | passa |
| `verify/` intero | `ctest` sul 2–8: controllore (corpus, riga di comando, adattatore `kingsrow2` con il database), scansione (`scan_tests`, `scan_cli_units`, `scan_tests_database`, `scan_engines_database` 202 s), `egdb_fast_paths_database` | 26/26 (1 saltata: rapporti memorizzati non sul cluster) |
| controllore prima/dopo | `dama_verify cert` dei due certificati sul 2–10 con il binario di prima e quello nuovo | uscite identiche salvo la riga `INFO verificatore` (l'impronta del binario) |
| risolutore | `selftest`; `classifica` di 5 posizioni prima/dopo/con immagine; `risolvi` con e senza `--indice-db` | identici (5.4) |

## 5. Numeri, prima e dopo

Job **36624** (cpu04, carico 1–5, prima e dopo alternati nello stesso job,
binari di prima del job 36612), salvo dove detto. Tempi reali; «anonima» è la
memoria che appartiene solo al processo (`Anonymous` di `smaps_rollup`),
«maxrss» quella di `/usr/bin/time` (comprende le pagine dei `.cpr1` lette).

### 5.1 I passi dell'apertura `Eager` (a caldo)

| Passo | Prima | Dopo |
|---|---:|---:|
| lettura dei `.idx1` | 0,89 s (stream) | 0,18 s (`read`) |
| CRC-32 | 1,12 s | 0,18 s |
| analisi | 1,94 s | 1,28 s |
| costruzione | 0,18 s | 0,18 s |

### 5.2 Aprire, una volta

| Lettore e modo | Tempo, caldo | Tempo, freddo | Anonima dopo l'apertura |
|---|---:|---:|---:|
| `egdb_raw` `Eager`, prima | 3,9–4,7 s | 5,3 s | 296 MB |
| `egdb_raw` `Eager`, dopo | 1,86–1,90 s | 3,23 s | 224 MB |
| `egdb_raw` `OnFirstUse` | **1–4 ms** | 4 ms | **0,3 MB** |
| `egdb`, prima | 3,9–4,6 s | 4,6 s | 708 MB |
| `egdb`, dopo, senza immagine | 2,17–2,21 s | 3,08 s | 694 MB |
| `egdb`, dopo, costruisce l'immagine | | 3,57 s | 694 MB (scrive 536 MB) |
| `egdb`, dopo, immagine mappata | **3–6 ms** | 6 ms | **0,6 MB** (tabelle condivise) |
| `egdb`, immagine + copia THP privata | 0,23 s | | 515 MB |

Al primo uso (`OnFirstUse`) si paga la lettura dei file toccati. 1000 letture
casuali su k fette scelte a caso:

| k fette | 9–10 pezzi: tempo delle letture | anonima | 
|---:|---:|---:|
| 1 | 0,04 s | 7 MB |
| 3 | 0,35–0,57 s | 63–75 MB |
| 10 | 0,41 s | 71 MB |
| 30 | 0,98 s | 113 MB |
| 51 (tutte le fette da 9 e 10) | 1,80 s | 196 MB |
| 8 fette da 2–8 pezzi | 0,026 s | 3 MB |

I file da 9 e 10 pezzi sono di dimensioni molto diverse (una fetta da 10 pezzi
può avere decine di MB di indice): il costo dipende da quali fette si toccano,
non da quante.

### 5.3 (i) Il controllore, `dama_verify cert`

Due certificati di `NON_PERDE` prodotti dal risolutore sul database 2–10 (job
36612): «piccolo» 475 byte, 3 record (p076); «grande» 1 725 456 byte, 36 037
record (p026, inizializzazione per mobilità). Stesso verdetto e stesse righe
prima e dopo (job 36616: `VALIDO`, `PREMESSA COERENZA kingsrow2 98caf23f…`).

| | Prima | Dopo |
|---|---:|---:|
| piccolo, caldo | 3,96 s, 3,25 s CPU, maxrss 393 MB | **0,02 s**, 0,01 s CPU, maxrss **5,4 MB** |
| grande, caldo | 4,14 s, 4,1 s CPU, maxrss 394 MB | **0,33 s**, 0,33 s CPU, maxrss **114 MB** |
| piccolo / grande, freddo (`.idx1` fuori cache) | 5,2 s / — | 0,02 s / 0,48 s |
| 28 verifiche insieme, piccolo | 4,81 s il gruppo, 4,74 s e 394 MB ciascuna (job 36612) | **0,042 s** il gruppo, 0,019 s e 5,4 MB ciascuna |
| 28 verifiche insieme, grande | | **0,43 s** il gruppo, 0,40 s e 111 MB ciascuna |

Il certificato grande tocca molte fette da 9–10 pezzi: dei suoi 0,33 s circa
0,1–0,2 s sono il controllo vero (PROFILO_CATENA 2: ~0,12 s per MB) e il resto la
lettura dei file che usa. Nel mini-pilota di PROFILO_CATENA le verifiche erano
il 67% della CPU totale e il 98% della loro CPU era l'apertura: ora quella parte
è di millisecondi per i certificati piccoli (la mediana era 5 KB).

### 5.4 (ii) e (iii) Il risolutore: avvio di un lavoro e classificazione

`risolvi` con una espansione e tabella da 64 MiB (tutto il tempo è avvio);
`classifica` di una posizione.

| | Prima | Dopo, senza opzioni | Dopo, `--indice-db` (immagine esistente) |
|---|---:|---:|---:|
| `risolvi`, 1 espansione | 3,93 s, maxrss 830 MB, `database_indice_byte` 745 MB | 2,22 s, 792 MB, 772 MB | **0,02 s**, maxrss **6–7 MB**, `database_indice_byte` **1,2 MB** |
| `classifica`, 1 posizione | 3,92 s, 830 MB | 2,22 s, 792 MB | **0,01 s**, 4,5 MB |
| 28 `risolvi` insieme | 4,87 s il gruppo, 2,38 s e 415 MB ciascuno | | **0,055 s** il gruppo, 0,011 s e 3,3 MB ciascuno |
| 28 aperture `egdb` insieme, immagine da costruire | | | 2,64 s il gruppo: una la costruisce, 27 aspettano e la mappano (25 MB anonimi in media) |

Certificati, `esito.txt`, `figli.txt` e certificati dei figli **uguali byte per
byte** con e senza `--indice-db` (immagine appena costruita e immagine mappata),
sullo stesso binario (job 36624; il confronto con il binario di prima differisce
solo nella riga `generatore`, l'impronta del binario).

### 5.5 (iv) Un lavoratore lungo

2 000 000 letture casuali su tutte le fette da 2 a 10 pezzi, un processo:

| | Apertura | Letture (prima passata) | Seconda passata | Anonima alla fine |
|---|---:|---:|---:|---:|
| `egdb_raw` `Eager`, prima | 3,99 s | 2,98 s | 2,33 s | 296 MB |
| `egdb_raw` `OnFirstUse` | 0,004 s | 4,87 s (comprende la lettura di tutti i file) | 2,37 s | 247 MB |
| `egdb`, prima | 3,94 s | 2,27 s | 0,57 s | 1 159 MB |
| `egdb`, immagine | 0,005 s | 5,12 s (*) | 0,68 s | 481 MB |

(*) Le pagine dell'immagine erano appena state tolte dalla cache dalla misura
«a freddo»: 86 907 page fault maggiori, cioè 340 MB riletti dal disco locale. In
uso normale l'immagine resta nella cache, condivisa da tutti i processi del nodo.
L'anonima di `egdb` sono soprattutto le linee dei punti di controllo (64 byte per
blocco toccato, pagine enormi): restano private come prima. Con 28 lavoratori
l'indice (536 MB) è uno per nodo invece che 28.

### 5.6 La velocità delle letture

`egdb_tool velocita` (`egdb_raw`, un thread, 10^6 posizioni casuali, a caldo,
due ripetizioni): 2–8 pezzi 908 836 / 905 071 letture/s prima, 902 067 / 900 592
dopo `Eager`, 900 282 / 900 609 dopo `OnFirstUse`; 2–10 pezzi 858 527 / 857 173
prima, 856 801 / 854 803 dopo, 858 426 / 855 115 `OnFirstUse`. Uguali entro
l'1%: la lettura di un valore è lo stesso codice; al posto di un vettore
globale c'è un puntatore letto con *acquire* (su x86 una lettura normale).

`egdb_bench_native` (`egdb`, job **36625**, cpu04 a carico 0,1–1, tre
ripetizioni alternate, nanosecondi di CPU per lettura, mediane):

| 9–10 pezzi | Prima | Dopo, senza immagine | Immagine mappata | Immagine + copia THP |
|---|---:|---:|---:|---:|
| casuali, singola | 352–355 | 347–357 | 379–385 | 351–373 |
| casuali, lotti da 16 | 123–125 | 123–126 | 131–132 | 123 |
| ricerca, lotto per nodo | 105–107 | 104–107 | 108–111 | 105–107 |
| ricerca, singola | 205–208 | 208–215 | 211–215 | 209–210 |

Sul 2–8 nessuna differenza misurabile in nessuna variante (es. lotto per nodo
98–107 ns ovunque). Senza immagine la velocità è quella di prima; con
l'immagine le letture da 9–10 pezzi costano dal 2 all'8% in più (lotto per nodo
+3,5%): le tabelle mappate sono pagine da 4 KiB di un file, quelle private
pagine enormi (THP). Questi nodi non permettono pagine enormi per i file né per
la memoria condivisa (kernel 6.8 senza `CONFIG_READ_ONLY_THP_FOR_FS`,
`shmem_enabled` = `never`: `MADV_COLLAPSE` sull'immagine risponde `EINVAL`, job
36625). Chi vuole la velocità di prima con l'apertura istantanea può chiedere
`Options::index_image_huge_copy` (copia privata delle tabelle, 0,23 s e 515 MB):
ha senso nel servizio, i cui figli condividono la copia.

### 5.7 `egdb_tool verifica`

Su 2–10 pezzi (job 36616): stesso testo d'uscita prima e dopo (192 CRC uguali,
3 346 sotto-fette compresse e 56 a valore unico, 6 701 431 043 441 posizioni,
126 138 249 158 byte di codice, riempimento finale in 2 975 sotto-fette, al più
7 711 posizioni, `VERIFICA OK`); tempo 621 s prima, 403 s dopo (il CRC dei
`.cpr1` è il grosso del lavoro). Su 2–8: stesso testo prima, dopo e con `--pigra`.

## 6. Come riprodurre

Dalla radice della copia di lavoro, con Git Bash, un job per volta, etichetta
`apri`, nodo con il database completo:

```sh
W="/c/Program Files/Git/usr/bin/bash.exe"
D="egdb_raw egdb core verify solver ref corpus scripts docs"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 90 100 egdb/cluster_jobs/apri_01_base.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 120 150 egdb/cluster_jobs/apri_02_test.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 120 150 egdb/cluster_jobs/apri_03_misure.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 60 120 egdb/cluster_jobs/apri_04_huge.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh apri 28 90 150 egdb/cluster_jobs/apri_05_finale.sh $D
```

`apri_04_huge.sh` è la misura della velocità con l'immagine (5.6); usa due
opzioni sperimentali (`--senza-huge`, `--no-index-image-huge`) tolte dopo, perché
`MADV_COLLAPSE` non funziona su questi nodi: per ripeterla oggi basta togliere le
righe che le usano. `apri_05_finale.sh` ripete le prove sull'albero finale.

- `apri_01_base.sh`: compila il codice di prima (archivio
  `egdb/cluster_jobs/apri_base.tar.gz`, cioè `git archive` del commit `c2236c1`
  per `egdb_raw egdb core verify solver docs/REGOLE.md`) e misura i passi
  dell'apertura, le aperture intere, il lavoratore lungo, 28 aperture insieme, il
  controllore su due certificati che produce con il risolutore di prima
  (`$BUILD/cert/piccolo.txt`, `grande.txt`), l'avvio del risolutore e la
  classificazione. Lascia i binari di prima in `$BUILD/bin/base-*`.
- `apri_02_test.sh`: compila il codice nuovo ed esegue tutte le prove della
  sezione 4.
- `apri_03_misure.sh`: le misure della sezione 5, prima e dopo sullo stesso
  nodo, alternate.

Lo strumento di misura è `egdb_apertura` (`egdb/tool/egdb_apertura.cpp`, nella
build di `egdb`):

```sh
egdb_apertura passi <cartella>                       # i passi di un'apertura Eager, uno per uno
egdb_apertura raw  <cartella> [--pigra] [--posizioni n] [--fette k] [--pezzi a-b] [--scarta-cache]
egdb_apertura egdb <cartella> [--indice FILE] [--flat p] [--posizioni n] [--fette k] [--pezzi a-b]
```

Ogni fase stampa tempo reale, utente e di sistema, page fault, e la memoria del
processo alla fine della fase (`/proc/self/smaps_rollup`: RSS, PSS, privata,
anonima; «privata» conta anche le pagine dei file mappate solo da questo
processo, «anonima» è la memoria che appartiene solo a lui). Compilato con
`-DAPRI_BASE` si collega alle librerie di prima (`apri_03_misure.sh` lo fa).

In locale (WSL) si eseguono le prove senza database:

```sh
cmake -S egdb_raw -B ~/dama-build/apri-raw -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/apri-raw && (cd ~/dama-build/apri-raw && ctest)
cmake -S egdb -B ~/dama-build/apri-egdb -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/apri-egdb --target egdb_unit_tests egdb_raw_synthetic_writer
~/dama-build/apri-egdb/egdb_raw_synthetic_writer --write-synthetic /tmp/syn && ~/dama-build/apri-egdb/egdb_unit_tests --synthetic /tmp/syn
```

## 7. Limiti e problemi aperti

- **Il primo uso costa ancora** quanto analizzare i file usati: da 0,04 s per
  una fetta a 1,8 s per tutte quelle da 9–10 pezzi (5.2). Il certificato grande
  ne paga circa 0,2 s. Un'analisi più veloce sarebbe possibile (il parser
  controlla carattere per carattere con limiti a ogni passo), ma sarebbe codice
  fidato «furbo»; non fatto.
- **Il controllore in modo servizio** (PROFILO_CATENA 9.1) non è più necessario
  per il costo dell'apertura; resta l'avvio del processo (~10 ms) e la lettura
  dei file usati a ogni chiamata.
- **Immagine e velocità** (5.6): +2–8% di CPU per lettura sulle fette da 9–10
  pezzi con l'immagine mappata, per la mancanza di pagine enormi condivise su
  questi nodi. Per il servizio del risolutore conviene probabilmente l'immagine
  con la copia THP (`index_image_huge_copy`): il risolutore oggi espone solo
  `--indice-db`; aggiungere la copia per `servizio` è una riga in
  `instance_dama.cpp` e un'opzione, da decidere con chi lavora sul risolutore.
- **L'immagine si ricostruisce per job**: sta su `$SCRATCH`, che il job
  cancella (4 s una volta per job per nodo). Su `/work` (536 MB) costerebbe
  quota; su una copia del database su un altro nodo l'identità `stat` è diversa
  e l'immagine verrebbe ricostruita, come deve.
- **`database_indice_byte`** senza immagine è 772 MB invece di 745 MB (picco di
  memoria diverso durante l'apertura, stessi dati); con l'immagine 1,2 MB.
- **La scansione** apre ora il lettore di riferimento in modo `OnFirstUse` (lo
  stesso `open_kingsrow2` del controllore) e il lettore veloce `Eager`: con un
  database malformato il rifiuto è all'apertura come prima, ma il messaggio non
  ha più il prefisso «--db kingsrow2: database non apribile:» (3, punto 9).
- **Doppio errore**: con un `.cpr1` illeggibile e un `.idx1` malformato in un
  file precedente, l'apertura `Eager` riporta ora l'errore di I/O invece di
  quello di formato (3, punto 3).
- **`egdb` non ha un modo pigro**: con l'immagine non serve; senza, l'apertura
  di `egdb` costa 2,2 s e 694 MB come quella di prima meno le lentezze inutili.
- **Lo stato del risolutore**: il binario del risolutore misurato contiene anche
  le modifiche in corso di altri agenti in `solver/src/`; le prove di
  equivalenza (5.4) confrontano lo stesso binario con e senza immagine.
