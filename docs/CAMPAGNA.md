# La campagna: dallo scheletro del libro a un solo certificato

Registro del lavoro «campagna» (copia `dama-campagna`, ramo `campagna/guida`, 16 novembre 2026).
Segue `docs/SCHELETRI_DEL_LIBRO.md` e `docs/USCITE_DAL_LIBRO.md`. **La campagna non è partita**:
qui ci sono gli strumenti, le prove su materiale piccolo e il piano. Il libro sceglie solo le mosse:
non entra mai nella prova.

## In breve

- **Guida della campagna** (`campagna/`, Python, sola libreria standard): prende lo scheletro di un
  obiettivo e lo porta fino alla fine. Fase 1: un lavoro singolo per uscita. Fase 2: il gestore
  sulle uscite rimaste aperte, una alla volta, con un tempo per uscita. Un registro durevole dice
  per ogni uscita a che punto è, con quale certificato (impronta) e dove sta. Si può uccidere e
  riavviare in ogni momento: nulla che abbia un certificato accettato viene rifatto.
- **Un solo certificato finale.** Lo scheletro si scrive nel formato esistente come un certificato
  di composizione del gestore: `scelta` nei nodi di X, `tutte` nei nodi dell'avversario, `uscita`
  verso il certificato di ogni uscita. Il controllore **non modificato** lo accetta dalla radice in
  una cartella che contiene solo la sua chiusura. **Il formato basta: nessuna modifica serve a
  `verify/`.**
- **Ripiego.** Se un'uscita non si chiude (persa, ferma, aperta dopo il tempo concesso), la guida
  la segna vietata e ricostruisce lo scheletro con la programmazione dinamica del libro: le uscite
  vietate costano infinito, quelle già dimostrate costano zero. Così si cambia la mossa di X solo
  dove serve (`--locale`: cambiano solo gli antenati delle uscite vietate) e si tengono i
  certificati già ottenuti. Un'alternativa alla volta, solo dopo un fallimento. Provato sul libro
  vero: due uscite abbandonate → una mossa cambiata, 13 uscite nuove, di cui però 11 dure. La
  politica (quante corse concedere, quanto assaggiare le linee nuove) è un parametro da decidere.
  Dal 18 novembre c'è anche la **regola a soglia** dell'utente (§16: soglia per uscita, altre mosse
  del solo padre di X, raddoppio con ripresa; termina sempre). La misura 37034 aveva un difetto di
  configurazione del gestore, ora corretto (§15).
- **Prove.** 10 prove locali senza database (lavoratore, gestore e controllore veri su grafi
  astratti e posizioni piccole), tutte passate. Prove sul cluster: lavori **36964** e **36974** su cpu02
  (§7.2): un certificato unico `VALIDO` per un nodo interno dello scheletro del Bianco (11 uscite,
  sola chiusura, controllore non modificato), uccisione e ripresa senza rifare nulla, il gestore
  ripreso dopo un'uccisione, allungato e fermato secondo la regola, un ripiego sul libro vero con le
  sue uscite nuove lavorate. **Nessuna uscita chiusa dal gestore** sul cluster (le due tentate sono
  dure: oltre 2,7–3,7·10¹⁰ espansioni in 40 minuti); la chiusura di un'uscita del gestore dentro il
  certificato finale è provata solo sul portatile.
- **Disco.** I certificati delle uscite dure non stanno in `/work`: stanno sul disco locale dei nodi.
  Si tiene solo la chiusura del certificato di ogni uscita: 0,03–0,7 GB per un'uscita del gestore
  invece dei 7–8 GB dello stato. Pozzo per la prova: Bianco **≈ 130–200 GB** (35–490), Nero
  **≈ 330–530 GB** (80–1 150); `/work` non contiene certificati (§8).
- **Servono decisioni** su tre cose che i wrapper oggi non fanno: una cartella persistente sul disco
  del nodo, la copia di certificati da un nodo all'altro, il controllo finale lungo (§9).

## 1. I pezzi e come si collegano

```
libro (Kingsrow) --scheletri.py--> scheletro_libro.py --> scheletro (file di testo, X sceglie, avversario tutte)
                                                              |
                                  campagna.py crea / esegui --+--> fase 1: dama_solver risolvi (un lavoro per uscita)
                                                              +--> fase 2: dama_gestore (un bersaglio per lavoro da 28 core)
                                                              |        ogni certificato -> dama_verify cert (non modificato)
                                  campagna.py politica / ripiega --> nuovo scheletro (stessa programmazione dinamica)
                                  campagna.py componi ----------> UN certificato di testo + chiusura -> dama_verify cert
```

## 2. Lo scheletro

**Formato** (`campagna/libcampagna/scheletro.py`): un file di testo.

```
SCHELETRO 1
istanza dama
obiettivo W
radice <FEN>
x <FEN> <FEN dopo la mossa scelta>        nodo di X: UNA mossa
y <FEN> <successore> <successore> ...     nodo dell'avversario: TUTTE le mosse legali
u <FEN> <A|B> <pezzi>                     uscita
fine
```

Nodi e uscite sono disgiunti. Ogni successore citato è un nodo o un'uscita. Una posizione
raggiunta da due strade (trasposizione) compare una volta sola. Se un'uscita coincide con un nodo
interno, non è un'uscita (la guida la toglie). Lo scheletro non è fidato: il controllore rigenera
da sé tutte le mosse.

**Da dove viene.** `campagna/scheletro_libro.py` usa `tools/libro/scheletri.py` (numpy, sul
portatile, dove stanno i dati del libro). Rifà lo scheletro «originale» di SCHELETRI §9: costo
minimo, pavimento chiuso −3, H = 10¹¹, modello della base. Le risposte fuori dal libro si generano
con `ref/`.

**Bianco, controllato:** 540 nodi di X, 530 nodi del Nero, **2 097 uscite (1 991 A, 106 B)**,
esattamente le 2 097 di `elenco_conferma.tsv` (`conferma_originale`). Impronta del file
`799ed7e3…05a0`. Costruito in meno di un minuto. File in `_libro/scheletro_W.txt` (dati del
libro: mai nel repository).

## 3. La guida (`campagna/campagna.py`)

### 3.1 Stato e registro

Una cartella di stato per obiettivo (o per frammento):

| file | che cosa |
|---|---|
| `CONFIG.json` | scritto una volta da `crea`: obiettivo, opzioni dei lavori, configurazione del gestore, politica |
| `registro.log` | il registro: una riga per evento, con CRC-32, fsync a ogni riga |
| `scheletri/<sha>.txt` | ogni versione dello scheletro |
| `certificati/<sha>.txt\|.bin` | il pozzo dei certificati, per contenuto (collegamenti fisici, niente copie) |
| `lavori/<id>/` | cartelle dei lavori singoli (piccole: il certificato passa al pozzo) |
| `gestori/<id>/` | stato del gestore di un bersaglio, traiettoria, minuti spesi |
| `riassunto.txt`, `lanci.log` | piccoli, riscritti a ogni evento: si ritirano mentre il lavoro gira |

Righe del registro: `SCHELETRO`, `VERIFICA` (verdetto del controllore), `ESITO` (uscita, fase,
esito, impronta, espansioni, secondi, dove), `CERTIFICATO` (impronta, byte, dove), `VIETATA`,
`COMPOSIZIONE`. Lo stato di ogni uscita è una funzione del registro:

| stato | quando |
|---|---|
| `non_provata` | nessun esito |
| `risolta_singolo` / `risolta_gestore` | `ESITO … NON_PERDE` con il certificato accettato (`VERIFICA … VALIDO`) |
| `da_gestore` | fase 1 finita a budget (`IGNOTO`) |
| `aperta` | fase 2 finita a tempo mentre il gestore si muoveva |
| `ferma` | fase 2 fermata perché il gestore non si muoveva, o senza più nulla da provare |
| `persa` | `PERDE_INDIZIO` (o `PERDE`): X perde lì, secondo gli indizi |
| `errore` | due errori del lavoro |
| `vietata` | abbandonata dal ripiego |

Una riga troncata da un'uccisione si scarta (e si taglia alla scrittura successiva); una riga
rovinata in mezzo ferma la guida. Un solo scrittore per cartella (`flock`).

### 3.2 Fase 1

Un lavoro `dama_solver risolvi` per uscita, come `uscite_01_singoli.sh` e il campione di conferma:
modo `indizi`, 10⁸ espansioni, tabella che cresce con tetto 4 096 MiB, opzioni raccomandate del
laboratorio, database 2–10, `--max-secondi 1800`. P lavori in parallelo (24 su un nodo). Un
`NON_PERDE` va subito al controllore non modificato; solo se `VALIDO` il certificato entra nel pozzo
e l'uscita è risolta.

**Ripresa.** La cartella di un lavoro si costruisce in `<id>.tmp` e si rinomina solo a lavoro
finito. Al riavvio le `.tmp` si cancellano (lavori in volo: si rifanno); una cartella finita senza
il suo `ESITO` nel registro si prende com'è (non si rifà). Ogni processo figlio muore con la guida
(`PR_SET_PDEATHSIG`).

### 3.3 Fase 2

Le uscite `da_gestore`, una alla volta, ciascuna con il gestore nella configurazione raccomandata
(CATENA_UNICA §5: `pn`, finestra 168, continuazione, catena 0, resoconto leggero, perdite
`indizio`, `dividi utile`, B0 = 10⁶, budget massimo 256 B0, lavoratore con tetto 4 096 MiB e tabella
che cresce; `esegui` con servizio, 28 processi, 400 sessioni, istantanee, `--memoria-gb 160`,
anticipo, gestione per costo). Solo attraverso le righe di comando `dama_gestore crea / esegui /
stato`.

**Tempo per uscita** (parametro `minuti2`, 100 nel pilota). Ogni `campiona2` secondi (180) la guida
legge `dama_gestore stato` (fatti e lavori decisi). Allo scadere: se nell'ultimo terzo della corsa
i fatti o i lavori decisi sono cresciuti, la corsa si allunga di `minuti2` (al più `estensioni2`
volte, 1 come nel pilota: 100 → 200 minuti); altrimenti `SIGTERM` al gestore ed esito `FERMA`. Alla
fine delle estensioni, se si muove ancora: `APERTA`. È la regola di `pilota_uscite.py sorveglia`,
riscritta qui senza dipendere da quel file.

**Chiusura.** Se il gestore chiude: si legge `rapporto.txt`, si calcola la chiusura del certificato
della radice, la si copia (collegamenti) in una cartella che contiene solo lei, il controllore la
accetta, la chiusura entra nel pozzo, poi **lo stato del gestore si cancella** (7–8 GB). Se la guida
viene uccisa, lo stato del gestore resta e la corsa riprende (il gestore riparte dal suo registro),
con i minuti già spesi contati.

### 3.4 Frammenti e lavori del cluster

`campagna.py frammenta <stato> --frammenti K --fase 1|2` divide le uscite da fare in K cartelle di
stato piccole (CONFIG, scheletro, elenco `bersagli.txt`, e quello che il registro principale sa di
quelle uscite). Ogni frammento è un lavoro PBS (`campagna/cluster/campagna_fase.sh`, etichette
`campagna-1` … `campagna-4`, una per posto: i wrapper ammettono un lavoro per etichetta). Il lavoro
scrive con `--specchio $OUT` il registro e il riassunto del frammento dopo ogni evento: si ritirano
con `sol_ritira.sh` mentre gira. Sul portatile `campagna.py unisci <principale> <registro>` porta
nel registro principale verifiche, esiti e certificati (idempotente: due volte = una).

## 4. Il ripiego (meccanismo ora, politica dopo)

1. `campagna.py politica <stato> --applica`: segna `VIETATA` ogni uscita `persa`, `ferma`, in
   `errore`, o `aperta` dopo `insisti` corse del gestore. **`insisti` è il parametro della
   politica** (oggi 1); il valore verrà dal pilota. `pulisci` toglie poi gli stati del gestore che
   nessuno riprenderà (1,4–8 GB ciascuno).
2. `campagna.py ripiega <stato> --comando "<ricostruttore> --vietate {vietate} --dimostrate
   {dimostrate} --uscita {uscita}"`: la guida scrive l'elenco delle uscite vietate e di quelle già
   dimostrate, chiama il ricostruttore, controlla il nuovo scheletro (coerente, nessuna uscita
   vietata dentro) e lo installa (`SCHELETRO` con generazione + 1). Stampa: uscite tenute (con
   certificato), nuove, tolte, certificati che escono dalla prova, nodi di X con la mossa cambiata.
3. Il ricostruttore vero è `scheletro_libro.py`: la stessa programmazione dinamica di SCHELETRI
   §1.5, con tre correzioni prese dal registro: **costo infinito** per le vietate, **costo zero**
   per le dimostrate (costo affondato), costo di un'uscita dura per quelle il cui lavoro singolo è
   fallito (`--difficili`). E con `--locale <scheletro attuale>`: **cambiano mossa solo i nodi di X
   da cui, dentro lo scheletro, si arriva a un'uscita vietata** (i suoi antenati); gli altri nodi di
   X tengono la loro mossa. Comando:
   `ripiega --comando "python3 -I -B campagna/scheletro_libro.py … --vietate {vietate} --dimostrate
   {dimostrate} --difficili {difficili} --locale {scheletro} --liberi {liberi} --uscita {uscita}"`
   (`{liberi}`: i nodi di X cambiati dai ripieghi precedenti, presi dalla storia degli scheletri nel
   registro).
4. Le uscite nuove sono `non_provata`: il giro riprende dalla fase 1. Le uscite tolte restano nel
   registro e nel pozzo (possono tornare utili), ma non sono citate dal certificato finale.

**Ripiego vero, sul libro, con i risultati del lavoro 36964** (sul portatile, 47 s; cartella
`_libro_carico/campagna/ripiego_W2`). Nello stato principale del Bianco (2 097 uscite) si uniscono
i registri della prova; le due uscite di B rimaste aperte (una `ferma`, una `aperta` dopo una corsa)
diventano vietate; poi `ripiega`:

| variante | nodi di X liberi | mosse cambiate | uscite | tenute (con certificato) | nuove | tolte (con certificato) |
|---|---:|---:|---:|---:|---:|---:|
| locale, solo ciò che sa il registro | 6 di 540 | 1 (`21-17` → `21-18`, sopra la radice di B) | 2 075 | 2 062 (11) | **13** | 35 (11) |
| senza `--locale`, solo il registro | tutti | 1 (la stessa) | 2 075 | 2 062 (11) | 13 | 35 (11) |
| locale, più le 389 uscite del campione non risolte a 10⁸ come `--difficili` | 6 | 1, più in alto (3ª semimossa) | 2 414 | 1 635 (11) | 779 | 462 (11) |
| senza `--locale`, con il campione | tutti | 15 | 3 138 | 246 (0) | 2 892 | 1 851 (22) |

Che cosa dicono:

- **Il meccanismo funziona sul libro vero**: una mossa cambiata, i certificati di A (11) tenuti,
  quelli di B (11) fuori dalla prova perché stanno sotto la mossa cambiata. Il controllo dello
  scheletro nuovo passa; nessuna uscita vietata dentro.
- **Senza `--locale` l'ottimo piatto scappa lontano** appena il modello sa qualcosa di più: 15 mosse
  cambiate e 2 892 uscite nuove per due uscite fallite. Per questo `--locale` è raccomandato.
- **Anche locale, sapere quali uscite sono dure cambia molto**: la linea dei 13 nuovi ha 10 uscite già
  misurate non risolte a 10⁸ (il registro della prova non lo sapeva, il campione sì); con quel dato la
  programmazione dinamica sale di una mossa e porta 779 uscite nuove, quasi tutte mai misurate. È la
  stessa estrapolazione che SCHELETRI §9 ha smentito. **Decisione di politica**: quanto credere al
  modello per le uscite mai misurate. Con la campagna vera la fase 1 passa su tutte le uscite prima
  di ogni ripiego, quindi il registro saprà sempre quali sono dure.

**Secondo giro, dopo l'assaggio** (lavoro 36974, §7.2: delle 13 uscite nuove 11 sono oltre 10⁸).
Uniti quei risultati, `ripiega` di nuovo, locale, con `--liberi` (i nodi di X già cambiati da un
ripiego restano liberi, con i loro antenati: la linea presa si può rivedere): 4 nodi liberi, la
stessa mossa cambiata una seconda volta (terza scelta del libro in quel nodo), 36 uscite nuove, 13
tolte (2 con certificato). Il giro «ripiega → fase 1 sulle nuove → ripiega» funziona sul libro vero;
non l'ho lavorato oltre (non è la campagna).

Sequenziale per costruzione: nessuna alternativa di X è lavorata in parallelo; si cambia solo dopo
un fallimento. Se nessuno scheletro evita le vietate (la programmazione dinamica dà infinito alla
radice), `ripiega` lo dice e non cambia nulla: l'obiettivo non si chiude con il libro.

Prova sintetica (§7.1): due ripieghi di fila su un grafo fatto a mano. Il primo cambia la mossa di
X sotto (b1: c1 → c2) e tiene i due certificati già ottenuti; il secondo cambia la mossa alla radice
(r: a1 → a2) e lascia fuori dalla prova due certificati dimostrati. Nessun lavoro rifatto.

## 5. Il certificato unico

### 5.1 Come si scrive lo scheletro nel formato esistente

`campagna.py componi` (`campagna/libcampagna/componi.py`) scrive un certificato di testo
(CERTIFICATI 5.3):

```
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice <posizione iniziale>
regole <impronta di REGOLE.md, letta dai certificati delle uscite>
database kingsrow2 <impronta del manifesto, letta dai certificati delle uscite>
rif <i> sha256:<certificato dell'uscita> NON_PERDE W <uscita>        una per certificato
uscita <uscita> <i>                                                  una per uscita
scelta <nodo di X> <posizione dopo la mossa dello scheletro>         una per nodo di X
tutte <nodo dell'avversario>                                         una per nodo dell'avversario
fine
```

È esattamente un certificato di composizione del gestore (CERTIFICATI 4.7): nulla nel formato lo
distingue. Le trasposizioni sono gratuite: un record per posizione. Il certificato di un'uscita
chiusa dal gestore è la composizione del gestore, che a sua volta rimanda ai suoi certificati: la
chiusura li porta tutti. Il libro non c'è: solo posizioni e mosse.

**Nessun limite trovato nel formato.** Tutto lo scheletro si esprime con `scelta`, `tutte`, `uscita`
e `rif`. Il certificato del Bianco avrà circa 2 100 righe `rif`, 2 097 `uscita` e 1 070 record:
circa 0,6 MB di testo (un file di testo si carica intero: va bene a questa scala).

### 5.2 Che cosa verifica il controllo finale

Comando (nella cartella che contiene **solo** la chiusura del certificato dello scheletro):

```
dama_verify cert --richiesta NON_PERDE W W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12 \
    --db kingsrow2 <db_2_10> --pacchetto <cartella> <cartella>/<sha>.txt
```

Con `VALIDO` il controllore ha verificato (CERTIFICATI 4.3, J1–J5), con le sue regole e il suo
generatore:

- ogni file della chiusura c'è, è integro (impronte dei blocchi e del file) ed è ben formato;
- tipi compatibili; nessun ciclo fra certificati PERDE;
- nello scheletro: in ogni nodo di X la mossa scelta è legale e porta a un nodo o a un'uscita; in
  ogni nodo del Nero **tutte** le mosse legali (generate dal controllore) portano a un nodo o a
  un'uscita; ogni uscita è un record del certificato a cui rimanda;
- lo stesso, record per record, in ogni certificato delle uscite, fino alle foglie del database o
  alle posizioni senza mosse;
- la radice è la posizione iniziale, tipo `NON_PERDE`, obiettivo Bianco.

Conclusione, per il teorema di CERTIFICATI 4.3: **il Bianco non perde dalla posizione iniziale**,
sotto le premesse stampate.

### 5.3 Premesse

- `PREMESSA COERENZA kingsrow2 <impronta> obiettivo W` (stampata dal controllore): le etichette del
  database usate come foglie sono coerenti. Per DESIGN 8 quater è scaricata fino a 8 pezzi dalla
  scansione completa e **assunta a 9 e 10 pezzi**. Vale solo su una cartella del database dove
  `egdb_tool verifica` è passato (impronta del manifesto uguale).
- La base fidata: `verify/` (l'eseguibile, impronta in `INFO verificatore`), `egdb_raw/`,
  `docs/REGOLE.md` (impronta nel certificato e nell'eseguibile). Niente della guida, del gestore,
  del lavoratore o del libro è fidato.
- La patta richiede anche il certificato del Nero (stesso procedimento, obiettivo B).

## 6. Sul cluster: come sarebbe la campagna del Bianco (non eseguita)

### 6.1 Lavori

- Limiti: al più 4 lavori in esecuzione per utente, 28 core, 48 h. Con 190 GB per lavoro **un nodo
  ne regge 2** (503 GB): 4 lavori vogliono 2 nodi.
- Fase 1: 2 097 uscite in 4 frammenti da ~525; 24 lavori singoli alla volta per frammento. Dal
  campione di conferma (640 lavori in 64 minuti con 24 in parallelo): **≈ 1 h** con 4 lavori.
- Fase 2: un bersaglio alla volta per lavoro da 28 core, 1 800 minuti per lavoro (9–18 bersagli),
  liste prese con `frammenta --fase 2`.
- Tra un giro e l'altro, sul portatile: `unisci`, `politica --applica`, `ripiega`, nuovi frammenti.
- Alla fine: un lavoro sul nodo archivio (`campagna/cluster/campagna_finale.sh`): unisce i pozzi
  dei frammenti (collegamenti fisici), compone, controlla.

### 6.2 La sequenza di comandi che AVVIEREBBE la campagna (non eseguita)

Sul portatile (WSL), dalla radice della copia:

```
C="python3 -I -B campagna/campagna.py"
python3 -I -B campagna/scheletro_libro.py --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
    --risultati _libro/r36863_singoli_a.json _libro/r36874_singoli_b.json --popolazione _libro/uscite.tsv \
    --obiettivo W --uscita _libro/scheletro_W.txt                         # impronta 799ed7e3…05a0
$C crea _libro_carico/campagna/W --scheletro _libro/scheletro_W.txt --insisti 1   # valori raccomandati
$C frammenta _libro_carico/campagna/W --frammenti 4 --fase 1 --dest _libro_carico/campagna/frammenti
mkdir -p _libro_carico/campagna/lavori
for j in 1 2 3 4; do printf 'frammento frammento_%02d\nfase 1\nprocessi 24\n' $((j-1)) \
    > _libro_carico/campagna/lavori/campagna-$j.txt; done
```

Da Git Bash, **solo dopo la decisione sulla cartella persistente** (§9, punto 1: `campagna_fase.sh`
si ferma se `CAMPAGNA_DIR` manca); controllare prima `grep -c $'\r' campagna/cluster/campagna_fase.sh`
= 0; i nodi scelti a coppie (2 lavori per nodo):

```
for j in 1 2 3 4; do H=$([ $j -le 2 ] && echo cpu03 || echo cpu04)
  SOL_FULLDB=1 SOL_HOST=$H scripts/cluster/sol_lungo.sh campagna-$j 28 1800 190 \
      campagna/cluster/campagna_fase.sh campagna _libro_carico solver manager core egdb egdb_raw verify ref docs
done
scripts/cluster/sol_ritira.sh campagna-<j> <id>                                    # a ogni controllo
$C unisci _libro_carico/campagna/W _cluster/campagna-<j>/<id>/registro.log --dove <nodo>:<cartella del frammento>
```

Poi, a giri: `frammenta --fase 2` (uno o più bersagli per lavoro; `fase 2` nel file del lavoro),
stessi invii; dopo ogni giro `politica --applica`, `pulisci` sui frammenti, e

```
$C ripiega _libro_carico/campagna/W --comando "python3 -I -B campagna/scheletro_libro.py \
    --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz --risultati _libro/r36863_singoli_a.json \
    _libro/r36874_singoli_b.json --popolazione _libro/uscite.tsv --obiettivo W --vietate {vietate} \
    --dimostrate {dimostrate} --difficili {difficili} --locale {scheletro} --liberi {liberi} --uscita {uscita}"
```

poi `frammenta --fase 1` per le uscite nuove (l'assaggio), ed eventualmente un altro `ripiega` con
quei risultati prima della fase 2. Alla fine `campagna_finale.sh` sul nodo archivio.

### 6.3 Quanto durerebbe

Unità: giorni di calendario con 4 lavori da 28 core sempre in esecuzione. Numeri del pilota: 417
uscite oltre 10⁸ attese (338–622, SCHELETRI 9.5); un'uscita dura chiusa costa 66–79 minuti
(4–7·10¹⁰ espansioni); una su tre si ferma a 100 minuti; fra le uscite oltre 10⁸ dello scheletro
attuale 8 su 11 si chiudevano in ~11 minuti (USCITE §5), ma quelle del nuovo scheletro sono più
dure (SCHELETRI 9.1).

| caso | uscite in fase 2 | ore-lavoro per uscita | giorni con 4 lavori |
|---|---:|---:|---:|
| favorevole: 73% in 15 min, il resto in 80 min | 338 | 0,54 | **≈ 2** |
| centrale: in media 1,5 h (mix di chiuse in 66–79 min e ferme a 100) | 417 | 1,5 | **≈ 6,5** |
| sfavorevole: tutte al limite di 200 minuti | 622 | 3,3 | **≈ 22** |

Più la fase 1 (≈ 1 h), il controllo finale (§8.3: 5–11 h su un nodo, fino a 40) e i giri di
ripiego. **Senza ripieghi: 3–25 giorni di cluster per il Bianco, valore centrale 7–10.** I ripieghi
sono l'incognita più grossa. L'unica misura che ho: 2 uscite abbandonate hanno portato 11 uscite
nuove oltre 10⁸ (§7.2, lavoro 36974); al secondo giro altre 36 uscite nuove, non misurate. Le due
uscite dure della prova non si sono chiuse in 40 minuti ciascuna (2,7–3,7·10¹⁰ espansioni), come una
su tre nel pilota. Se un terzo delle uscite dure va abbandonato e ognuna ne porta qualche altra dura,
il conto **può raddoppiare o triplicare** (fino a 50–75 giorni) prima di convergere; la politica di
§4 (assaggio in fase 1, `--difficili`) serve a contenerlo. Il Nero (≈ 1 173 uscite oltre 10⁸) circa
2,8 volte il Bianco.

## 7. Prove

### 7.1 Sul portatile, senza database

`campagna/tests/esegui_test.sh` (WSL, `nice -n 19`, compila verificatore e lavoratore in
`~/dama-build/campagna-*`). Lavoratore, gestore e controllore **veri**; finti solo un gestore che
non chiude mai (per la politica), un lavoratore lento (per l'uccisione) e il ricostruttore (un
«libro» di 6 uscite con la stessa programmazione dinamica). **10 prove, tutte passate** (96 s):

| prova | che cosa mostra |
|---|---|
| `Unita` (3) | registro: coda troncata scartata e tagliata, riga rovinata in mezzo = errore; stati delle uscite; scheletro: sotto-scheletro, controllo, uscite che sono nodi |
| `test_fasi_ripiego_e_certificato_unico` | fase 1 (risolta, persa, a budget), fase 2 con il gestore vero, due ripieghi (mossa cambiata sotto e alla radice), un solo certificato `VALIDO` da solo con la sua chiusura, che contiene solo le uscite dello scheletro finale; nessun lavoro rifatto |
| `test_certificato_con_gestore` | la chiusura di un'uscita del gestore (con i suoi riferimenti) dentro il certificato finale |
| `test_dama_binario` | posizioni vere senza database, certificati delle uscite **binari** (intestazione, radice, impronta delle regole letti dal compositore), composizione `VALIDO` |
| `test_uccisione_e_ripresa` | `SIGKILL` della guida dopo 5 uscite dimostrate su 12: nessun lavoratore orfano, nessuna uscita dimostrata rilanciata, stesso esito |
| `test_frammenti_e_unione` | fase 1 in due frammenti, unione due volte (idempotente) |
| `test_frammento_del_gestore` | fase 2 in un frammento, chiusura riportata con `unisci --pozzo`, composizione `VALIDO` |
| `test_gestore_fermo_e_aperto` | gestore fermo → `FERMA` allo scadere; gestore che si muove → allungato una volta, poi `APERTA`; `insisti 2` concede una seconda corsa sullo stesso stato del gestore, poi l'uscita è abbandonata |

### 7.2 Sul cluster: lavori 36964 e 36974 (cpu02)

**Scelta del materiale** (`campagna/strumenti/scegli_prova.py`). Delle 2 097 uscite del Bianco solo
400 hanno un esito misurato da un lavoro singolo (campione di conferma 36946 e base 36863/36874),
sparse nello scheletro, e **nessuna** chiusa dal gestore (le uscite del pilota sono dello scheletro
di base). Il nodo interno più grande con tutte le uscite risolte da un lavoro singolo ne ha **11**:
«qualche decina» non esiste. Ho preso due sotto-scheletri (dati del libro in
`_libro_carico/campagna/`):

- **A** `W:W18,21,22,23,24,25,26,28,29,30,32:B1,2,3,4,8,9,11,12,13,14,15`: 2 nodi del Bianco, 2 del
  Nero, 11 uscite (19–20 pezzi), tutte risolte nel campione;
- **B** `W:W15,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,13,14,16`: 2 + 2 nodi, 13 uscite, 11 risolte
  nel campione e **2 non risolte a 10⁸** (SAW_19_20_083 e _085): servono il gestore.

**Lavoro 36964** (`campagna/cluster/campagna_01_prova.sh`, `sol_job.sh campagna 28 120 190`, cpu02
con un lavoro di 24 core di un altro utente, carico 14–26 all'inizio; 87 minuti).

- **A, fase 1**: 11 lavori singoli, 11 `NON_PERDE` tutti `VALIDO`, 6,5·10⁷ espansioni. Le stesse
  espansioni del campione, uscita per uscita (stessi lavori deterministici).
- **A, certificato unico**: `componi` → certificato di testo di 3 052 byte (11 `rif`, 11 `uscita`,
  2 `scelta`, 2 `tutte`); cartella con la sola chiusura, **12 file, 61 MB**; il controllore non
  modificato dice **`VALIDO`** con la premessa `COERENZA kingsrow2 98caf23f… obiettivo W`, in 8,6 s e
  1,9 GB. Rifatto a mano nello script con il controllore e la sola chiusura: stesso verdetto.
- **A, uccisione**: **non riuscita** in questo lavoro: un errore dello script (`grep -c` che stampa
  `0` due volte) ha ucciso la guida prima del primo lancio. Rifatta nel lavoro 36974.
- **B, fase 1**: 11 `NON_PERDE` `VALIDO`, le 2 uscite attese a 10⁸ finiscono `IGNOTO` → `da_gestore`.
- **B, fase 2** (configurazione raccomandata, 20 minuti per uscita, un'estensione se si muove):
  guida uccisa con `SIGKILL` a 8 minuti, nessun processo rimasto; al riavvio il gestore riparte dal
  suo registro (i fatti continuano da 11 a 13, non da zero) e i minuti già spesi contano. Prima
  uscita: allungata a 40 minuti (si muoveva), poi ferma dal 30° minuto (57 fatti, 960 lavori decisi
  costanti) → **`FERMA`**, 2,7·10¹⁰ espansioni. Seconda: si muoveva ancora a 40 minuti → **`APERTA`**,
  3,7·10¹⁰ espansioni. `componi` rifiuta («2 uscite senza certificato accettato»): corretto.
- Queste due uscite sono dure come quelle del pilota (oltre 2,7–3,7·10¹⁰ senza chiudersi). Sono
  diventate il materiale del ripiego vero (§4).

**Lavoro 36974** (`campagna/cluster/campagna_02_ripresa.sh`, stesse risorse, cpu02 quasi vuoto;
5 minuti).

- **A, uccisione e ripresa**: `SIGKILL` della guida 7 s dopo l'avvio, con 5 uscite dimostrate; 0
  processi rimasti (i figli muoiono con la guida). Al riavvio: le **5 dimostrate non sono rilanciate**
  (1 avvio ciascuna), **1 uscita finita ma senza esito nel registro è stata presa com'era** («ripreso»,
  1 avvio), le **5 in volo sono state rifatte** (2 avvii). Stesso certificato finale del lavoro 36964,
  byte per byte (`1944ef2d…0439`), di nuovo `VALIDO` nella cartella con la sola chiusura.
- **R, il ripiego vero lavorato**: lo stato principale del Bianco dopo il ripiego locale (§4, 13
  uscite nuove), mandato sul nodo. Fase 1 sulle 13 nuove e sulle 11 di A: le **11 di A non sono
  lanciate** (il registro le dà già dimostrate), le 13 nuove una volta ciascuna. Esito: **2 risolte, 11
  oltre 10⁸**. Il ripiego ha tolto 2 uscite dure e ne ha portate 11.

Che cosa dice R per la politica (§10): il ripiego che conosce solo il proprio registro può scegliere
una linea peggiore di quella abbandonata. La fase 1 costa minuti, un'uscita dura ore: prima di
lavorare in fase 2 le uscite nuove, conviene **assaggiarle in fase 1** e, se la linea nuova ha più
uscite dure di quella abbandonata, rifare `ripiega` con quei risultati come `--difficili`. Il
meccanismo c'è già (`ripiega` → `esegui --fase 1` → `ripiega` con il registro aggiornato); quante
volte farlo è politica.

## 8. Dove sta ogni file: il piano per il disco

### 8.1 Misure

| oggetto | misura | fonte |
|---|---|---|
| stato del gestore a bersaglio duro chiuso | 6,9 e 8,1 GB (certificati 2,9 e 3,0 GB) | pilota, 36912 e 36927 (`disco.txt`) |
| **chiusura** del certificato della radice, uscite dure chiuse | **0,68 GB (12 file) e 0,46 GB (19 file)** | pilota, `sola chiusura` nei log |
| chiusura, uscite chiuse dal gestore in ~11 minuti (13 casi, 0,8–30·10⁸ espansioni) | 26–180 MB, mediana ≈ 60 MB | USCITE §5, lavori 36883/36897/36904 |
| stato di un bersaglio fermo a 100 minuti | 1,4–2,0 GB; `esporta` senza pacchi 0,9–1,05 GB, compresso 155–180 MB | pilota |
| certificato di un lavoro singolo (fase 1), formato testo (scelto da `auto`) | **0,2–47 MB**; 22 casi: media 5,6 MB (A, ≤ 3·10⁷ esp.) e 25 MB (B, ≤ 10⁸ esp.); 0,4–3 byte per espansione | lavoro 36964 (righe `CERTIFICATO` del registro) |
| controllo di un certificato con la sola chiusura (12 file, 61 MB) | 8,6 s, 1,9 GB di memoria | lavoro 36964 |
| velocità del controllo di una chiusura | 3–8 MB/s (26 MB in 9 s … 685 MB in 89 s, compresa l'apertura del database) | pilota |

**Non misurato da qui:** i file grandi non vengono sul portatile; le dimensioni dei singoli
certificati del gestore le ho solo come somme. La chiusura del certificato del Nero non è misurata
(si scala dal Bianco). Il formato binario dei lavori singoli non è misurato a 20 pezzi: una riga di
testo `scelta` con due FEN da 20 pezzi è di circa 120 byte contro 32 del record binario; su una
posizione da 4 pezzi (FEN corte) testo 2,28 MB contro binario 2,08 MB. Stima per la fase 1: il
binario (`--opzioni1 "… --formato binario"`) ridurrebbe di 2,5–3,5 volte; da misurare prima di
sceglierlo.

**Che cosa riduce i certificati del gestore.** La chiusura del certificato della radice è 4–6 volte
più piccola di `certificati/` e 12–15 volte più piccola dello stato. La guida tiene solo quella.
`dama_gestore compatta` fa la stessa potatura sul posto; `esporta` **non** riduce (copia tutti i
certificati e il registro: serve per riprendere, non per la prova). I certificati si comprimono
circa 6 volte (180 MB contro 1,05 GB): utile per una copia di riserva, non per il controllo (il
controllore legge file non compressi).

### 8.2 Dove vive ogni tipo di file

| tipo | dove | tenere per la prova finale? |
|---|---|---|
| sorgenti, binari (per etichetta) | `/work/.../sol/campagna-j` (~17 MB per etichetta) | no |
| scheletri, registro principale, CONFIG | portatile (`_libro_carico/campagna/W`, git-ignorato) e copia in `$OUT` | sì (piccoli: < 5 MB) |
| specchi di registro e riassunto dei lavori | `/work/.../out/<id>/` | no (si uniscono nel registro principale) |
| pozzo dei certificati di un frammento | disco del nodo, `/scratch_local/<user>/dama/campagna/<nodo>/frammento_j/certificati` | **sì** |
| stato del gestore di un bersaglio in corso o aperto | disco del nodo, `…/frammento_j/gestori/<id>/stato` (fino a 8 GB) | no: si cancella alla chiusura; per un'uscita abbandonata o ferma con `campagna.py pulisci` |
| cartelle dei lavori singoli | disco del nodo, `…/lavori/<id>` (pochi KB: il certificato passa al pozzo) | no |
| certificato dello scheletro e cartella del controllo finale | disco del nodo archivio (collegamenti fisici al pozzo: spazio zero) | sì |
| certificati di uscite tolte dallo scheletro | pozzo | no (cancellabili; costano poco tenerli) |

`/work` (50 GB per tutto il progetto, 28,9 GB usati al momento dell'invio) **non contiene nessun
certificato**.

### 8.3 Bilancio

Quello che resta nella prova finale (pozzo) e quello che serve solo mentre si lavora.

| | Bianco | Nero |
|---|---:|---:|
| uscite chiuse da un lavoro singolo (SCHELETRI 9.5) | ≈ 1 680 (1 475–1 760) | ≈ 2 740 (2 390–2 980) |
| loro certificati (media 2,4·10⁷ esp. dei risolti nel campione, 0,8–1 byte per esp., testo) | **≈ 35 GB** (15–55) | **≈ 60 GB** (25–90) |
| uscite al gestore | ≈ 417 (338–622) | ≈ 1 173 (937–1 520) |
| loro chiusure (0,06–0,7 GB; centrale 0,23–0,4 GB per uscita) | **≈ 95–170 GB** (20–435) | **≈ 270–470 GB** (55–1 060) |
| **pozzo per la prova** | **≈ 130–200 GB** (35–490) | **≈ 330–530 GB** (80–1 150) |
| lavoro in corso: stati del gestore (8 GB ciascuno, 4 alla volta) e uscite aperte tenute per `insisti` (≤ 2 GB ciascuna) | ≈ 32 GB + 2 GB per uscita aperta | uguale |
| certificati di uscite tolte dal ripiego | +10–30% (cancellabili) | uguale |
| `/work` | < 0,1 GB (registro, scheletri, riassunti; nessun certificato) | uguale |

Il disco locale di un nodo ha 8,7 TB: anche il caso peggiore del Nero ci sta. Il problema non è lo
spazio ma **dove** stanno i file (§9) e **il tempo del controllo finale**, che legge tutto in un solo
processo. Con 3–8 MB/s misurati (7 MB/s nella prova):

| | Bianco | Nero |
|---|---|---|
| controllo finale, centrale | 5–11 h | 13–29 h |
| controllo finale, caso peggiore | 17–40 h | 40–100 h |

Il caso peggiore del Nero supera le 48 h del cluster (e i 1 800 minuti di `sol_lungo.sh`). Rimedi
possibili senza toccare `verify/`: il formato binario per la fase 1, una misura vera della velocità
del controllore su chiusure grandi (le misure sono di file da 26–685 MB, con l'apertura del database
dentro), o, se proprio non basta, enunciare la prova del Nero in due livelli (il certificato dello
scheletro controllato una volta con le chiusure dei pezzi già controllate a parte: sarebbe la
modalità incrementale, **non implementata** nel controllore e comunque non ammessa per la prova
finale, CERTIFICATI 4.6). Da decidere solo se il Nero arriva lì.

## 9. Che cosa serve e oggi non c'è

**Dai wrapper** (non li ho cambiati; decide il coordinatore):

1. **Una cartella persistente sul disco del nodo**, che il wrapper non cancella a fine lavoro (oggi
   `$SCRATCH` si cancella). Proposta: il lavoro esporta `CAMPAGNA_DIR=/scratch_local/<user>/dama/campagna`
   e ci scrive. Senza questa il pozzo si perde a fine lavoro, e uno stato del gestore lasciato
   `aperta` (da riprendere con `insisti` > 1) non sopravvive: la corsa successiva ripartirebbe da
   zero. Lo stato di un frammento resta legato al suo nodo (`SOL_HOST` fisso per quel frammento).
2. **Copiare certificati da un nodo all'altro.** Il controllo finale legge tutto da un solo nodo.
   I dischi dei nodi si vedono solo dal nodo di accesso (`/scratch_cpuNN`). Serve un wrapper di
   copia, in sola lettura sulla sorgente, per esempio `sol_copia.sh <da cpuNN> <a cpuMM>
   <cartella sotto campagna/>` (rsync sul nodo di accesso). Volume: il bilancio di §8.3, a pezzi
   di 0,03–0,7 GB per uscita. In alternativa: tutta la fase 2 su un solo nodo (2 lavori alla volta
   invece di 4: durata circa doppia, nessuna copia).
3. **Più lavori della stessa campagna insieme**: non serve un cambiamento, basta un'etichetta per
   posto (`campagna-1` … `campagna-4`). Ma i 4 posti per utente sono condivisi con gli altri lavori
   del progetto (pilota): vanno assegnati.
4. Il controllo finale del Nero potrebbe superare i 1 800 minuti di `sol_lungo.sh` (§8.3): serve
   eventualmente un lavoro fino a 48 h.
5. Minore: `sol_job.sh` non controlla i CRLF (lo fa solo `sol_lungo.sh`); io controllo a mano.

**Dal gestore** (nessuna modifica fatta):

- Una riga di traccia con i numeri di prova e confutazione della radice (già chiesta dal pilota):
  la regola «si muove» oggi guarda fatti e lavori decisi, che arrivano a ondate.
- Niente altro è indispensabile: la guida usa `crea`, `esegui`, `stato`, `rapporto.txt` e la
  cartella `certificati/` come sono.

## 10. Punti aperti e decisioni da prendere

1. Le tre richieste ai wrapper di §9 (cartella persistente, copia fra nodi, controllo lungo).
2. Il valore di `insisti` (corse del gestore prima di abbandonare un'uscita) e di `minuti2` /
   `estensioni2`: vengono dal pilota in corso.
3. Quale nodo è l'archivio, e se tenere una seconda copia del pozzo su un altro nodo (un disco
   rotto costerebbe di rifare le uscite dure: ~30 ore-core ciascuna).
4. Se la campagna del Nero aspetta il campione §8.2 di USCITE (SCHELETRI 9.4).
5. Nella prova sul cluster nessun sotto-scheletro aveva «qualche decina» di uscite tutte misurate
   (§7.2): il massimo è 11. Lo scheletro a costo minimo ha 400 uscite misurate su 2 097, sparse.
6. **Politica del ripiego** (§4, §7.2): `--locale` sì o no (raccomando sì); quanto credere al
   modello per le uscite mai misurate (`--difficili` con il campione sposta molto lo scheletro);
   l'assaggio in fase 1 delle uscite nuove prima della fase 2, e quante alternative provare così in
   un nodo prima di salire.
7. Se partire dallo scheletro «originale» così com'è o rifarlo prima con le 243 uscite del campione
   già note come dure (`--difficili`): la prova dice che lo scheletro cambierebbe molto, verso uscite
   mai misurate.
8. Formato dei certificati della fase 1 (testo, oggi; binario stimato 2,5–3,5 volte più piccolo):
   una misura su un lavoro singolo vero prima di decidere.

## 11. File

- `campagna/campagna.py` — la guida (riga di comando).
- `campagna/libcampagna/` — `scheletro.py` (formato, controlli, sotto-scheletri), `registro.py`
  (registro e stati), `esegui.py` (fasi 1 e 2, ripresa), `componi.py` (il certificato unico),
  `certificati.py` (intestazioni testo e binarie, chiusura, pozzo), `config.py`, `durevole.py`.
- `campagna/scheletro_libro.py` — lo scheletro dal libro, con vietate, dimostrate, difficili,
  ripiego locale (numpy; sul portatile).
- `campagna/strumenti/scegli_prova.py` — scelta del sotto-scheletro della prova.
- `campagna/tests/` — `test_campagna.py`, `esegui_test.sh`, `ricostruttore_finto.py`, `gestore_finto.py`.
- `campagna/cluster/` — `campagna_01_prova.sh` e `campagna_02_ripresa.sh` (le prove, eseguite:
  36964, 36974), `campagna_fase.sh` e `campagna_finale.sh` (la campagna, **non eseguiti**).
- Dati del libro, mai nel repository: `_libro/` (scheletro del Bianco, copie degli ingressi,
  `difficili_campione_W.txt`, il ripiego globale `ripiego_W_con_campione/`), `_libro_carico/campagna/`
  (sotto-scheletri della prova, stato principale dopo il ripiego `ripiego_W2/`). Risultati del
  cluster in `_cluster/campagna/36964` e `36974`.

Nessuna modifica a `verify/`, `egdb_raw/`, `core/`, `solver/src/`, `manager/gestore/`,
`docs/REGOLE.md`, ai wrapper o a `tools/libro/`. Niente commit.

## 12. Revisione avversaria del 17 novembre 2026 (sol/campagna)

Questa sezione aggiunge e, dove indicato, corregge il testo precedente. La campagna resta
**non avviata**. Proprietà di questa copia: `campagna/` e questo documento. Nessun cambiamento
alla base fidata, al gestore, al lavoratore o ai wrapper. Prove locali solo senza database.
Compilazioni in `~/dama-build/sol-campagna-*`, con `nice -n 19`.

### 12.1 Risultati della lettura; regressioni in corso

Il controllore è stato letto in `cert_check.cpp`, `cert_text.cpp`, `cert_binary.cpp` e
`cert_cli.cpp`. La richiesta del comando finale è essenziale: tipo, obiettivo e radice devono
coincidere. Il nome del file non fa fede. In un riferimento si controllano anche intestazione,
istanza, regole e database. L'uscita deve essere un **record** del riferito, non una sua uscita.
Non deve per forza esserne la radice: tutti i record sono controllati, anche gli irraggiungibili.
Il compositore della campagna impone in più che l'uscita sia proprio la radice del suo certificato.

In `scelta` il checker controlla il tratto, genera le mosse, cerca il testimone legale e ne
controlla la copertura. In `tutte` genera **tutte** le risposte e ne controlla la copertura.
Non usa la lista del libro. Una trasposizione è identificata dalla posizione completa, tratto
compreso. I duplicati sono rifiutati. I cicli NON_PERDE sono leciti: l'unione dei record di tutta
la chiusura è una regione dalla quale X può evitare la sconfitta; una partita infinita è patta.
I cicli PERDE sono rifiutati e i ranghi devono scendere. Le foglie del database restano soggette
alle premesse di §5.3. Quindi, sotto quelle premesse e l'identità dei bytes durante il controllo,
un finale accettato dalla richiesta iniziale prova la non sconfitta. Un libro, un registro o un
compositore ostile possono far fallire il controllo, consumare risorse o scegliere un'altra
strategia valida; non possono eliminare un obbligo e conservare `VALIDO`.

Problemi operativi individuati; ogni nome sotto è una regressione in `test_review.py`.
Le correzioni e il risultato delle prove saranno annotati prima dell'invio sul cluster.

| Gravità | Problema e riproduttore minimo | Correzione richiesta |
|---|---|---|
| alta | `test_root_cannot_change`: `scheletro --nuovo` accetta un'altra radice. Anche il comando finale segueva quella nuova, dunque poteva dire VALIDO di un'altra affermazione | fissare la radice alla creazione e conservarla in ogni installazione e lettura |
| alta | `test_cached_check_cannot_prove_another_exit`: una VERIFICA per impronta evita il controllo per un'uscita diversa | controllare intestazione e richiesta prima del riuso |
| alta | `test_untrusted_import_cannot_mark_proved`: basta un registro inventato con CRC corretto per importare una prova inesistente | importare prove solo con bytes disponibili e controllo locale; le attestazioni remote non sono prove |
| alta | `test_lock_before_repair`: il secondo driver taglia la coda del primo **prima** di tentare flock | bloccare prima di leggere e riparare |
| media | `test_pool_hash_and_existing_bytes`: il pozzo accetta un'impronta fornita senza confrontarla e lascia un file omonimo corrotto | confrontare contenuto e impronta, anche sulla destinazione già presente |
| media | `test_missing_proof_stops_without_relaunch`: un certificato perso rimane risolto e il driver termina bene | fermare esplicitamente la ripresa e chiedere il ripristino dei bytes, senza rilanciare |
| media | `test_forbidden_direct_install`: il controllo delle vietate esiste solo nel comando ripiega, aggirabile con scheletro | imporlo nel punto unico di installazione |
| media | `test_stale_fallback_output`: un ricostruttore che torna 0 senza scrivere riutilizza un vecchio file della stessa generazione | togliere l'uscita precedente prima del ricostruttore |
| media | `test_unknown_ledger_event_rejected`: un evento sconosciuto con CRC valido è ignorato | validare schema e numeri, leggere a righe con limite esplicito |

CRC e impronte non autenticano il registro. Dopo una modifica intenzionale del registro serve
il controllo dei certificati. Il controllo finale resta sempre completo e indipendente.

### 12.2 Misure sul cluster da fare insieme

Prima dell'invio leggere `_cluster/NODO.txt`: alla prima lettura dice **cpu03**. Un solo lavoro,
etichetta **campagna2**, tramite i wrapper di questa copia. La coda può attendere ore. Non
reinviare dopo un timeout del wrapper; conservare l'id. Nessun lavoro ancora inviato da questa
revisione. Dati del libro solo in cartelle ignorate, nessuna posizione aggiunta ai sorgenti.

### 12.3 Stato delle correzioni e prima misura del disco

Le nove regressioni di 12.1 ora passano. Nella prima esecuzione sul codice precedente:
sette fallimenti attesi; due prove con il lavoratore non erano eseguibili prima della fine
della compilazione. Vanno ripetute sulla copia precedente per completare il confronto.
Le 10 prove originarie passano. Anche la prova nuova della riga `radice` passa: riga assente,
soglia di 30 minuti, coda troncata, completamento della coda, nuovo `inizio`, soglia zero.
Il gancio è `--minuti-fermo2` in `crea`, valore 30; zero lo spegne. Se questa versione del
gestore non scrive `radice`, il gancio resta spento e vale la regola precedente. La traccia
è letta in modo incrementale; non si ricostruisce la logica del gestore.

Altre due finestre di interruzione corrette: `crea` pubblica tutta la cartella iniziale con
un solo rename, sotto blocco; una cartella di lavoro `.tmp` con `codice` completo viene
recuperata prima della pulizia. Un'esportazione non può cancellare i propri certificati
sorgenti o lo stato. Il checkpoint dei minuti era quasi casuale (dipendeva dal centesimo
di secondo del risveglio): ora è ogni 10 secondi; dopo SIGKILL si perdono al più quei secondi.

Misura ripetibile, senza nuovi calcoli di ricerca e senza tempi sul portatile:
`campagna/strumenti/rivedi_misure.py <uscite/_cluster/uscite> <campagna/_cluster/campagna>
--uscita _cluster/review/misure.json`. Legge solo risultati già prodotti. Trovate **29
chiusure VALIDO**: minimo 26 320 697 byte, mediana 86 827 610, massimo 684 662 230.
Velocità del controllo isolato (comprende apertura DB): **2,32 / 6,52 / 7,97 MB/s**
(minimo / mediana / massimo). Sono corse su nodi e carichi diversi, non un benchmark
del disco. Le 79 righe dei singoli comprendono riprese e copie dello stesso risultato:
non sono 79 osservazioni indipendenti. Rapporto byte/espansione 0,424–3,019, mediana 1,599.

Confermati nei file `*.disco.txt`: 36912, stato **6 895 893 076** byte, certificati
2 889 052 340; 36927, stato **8 136 210 233**, certificati 3 009 673 035.
Le chiusure sono rispettivamente **684 662 230** e circa **460 milioni** di byte.
Il bilancio di §8 usa correttamente le chiusure, non la somma dei certificati dello stato.
Il lavoro 36964 conferma **61 154 056** byte e 12 file nel finale A.
§8.3 resta un'estrapolazione: 95–170 GB per le chiusure del Bianco usa 0,23–0,4 GB
per bersaglio, più della mediana osservata; la coda giustifica prudenza, non quella media
come misura. Nessun pozzo completo è stato misurato. Il Nero a 64 651 uscite non è il
Nero a 3 912 della tabella vecchia: quel bilancio non si può attribuire a entrambi.

Correzione a §9: `sol_campagna.sh` fornisce già `$ARCHIVIO` e rifiuta CRLF.
`sol_lungo.sh` oggi non esporta ARCHIVIO; gli script di questa revisione definiscono solo
il percorso autorizzato dell'etichetta `campagna2` quando manca. La prova comparativa con
i due bersagli da 66 e 79 minuti richiede più di due ore: **un solo lavoro lungo** evita
due attese in coda e tiene uguali nodo e binari. L'id sarà aggiunto dopo l'invio.

**Aggiornamento delle regressioni:** completato il confronto con HEAD, estratto con
`git archive --output=_cluster/review/prima.tar HEAD campagna`, senza cambiare checkout.
`confronta_prima.py _cluster/review/prima.tar` usa `~/dama-build/sol-campagna-prima`:
**10 fallimenti su 10** prima, compresi i due che aspettavano il lavoratore e il recupero
della cartella finita prima del rename. Il rapporto è `risultati.log` nella stessa cartella.
Il confronto dei formati usa lo stesso certificato convertito dal checker, non due ricerche.

Il controllo finale ha un limite più serio del solo tempo di lettura: il reader di testo
conserva le righe, i record e gli indici di **tutti** i certificati aperti della chiusura
(`TextCertificate`, `Checker::opened_`). Non li libera dopo ogni riferimento. Dunque una
chiusura di 130 GB di testo non si può dimensionare con i 1,9 GB della piccola prova A.
Il reader binario tiene invece indici di blocco, riferimenti e cache limitata. La misura
nuova registra anche il picco RSS per ogni comando (`*.time`), oltre a tempi e carico.
Questo cambia la priorità: scegliere il formato delle foglie prima di produrre il pozzo.

Altro costo trovato per conteggio, senza un tempo locale: `evento()` ricostruiva tutto lo
stato a ogni riga. Con tre righe per 64 651 uscite sarebbero circa **18,8 miliardi** di
applicazioni di eventi. Ora applica solo l'evento nuovo; la ripresa rilegge come prima.
La semantica resta coperta dalle prove di ripresa e unione. Resta da misurare il costo del
riassunto completo e degli fsync per uscita prima di una campagna molto grande.

### 12.4 Chiusura della revisione locale

**28 prove passate**: le 10 originarie e 18 avversarie. Le 12 regressioni selezionate
falliscono tutte sul codice di HEAD. Comprendono anche creazione atomica e precedenza
delle vietate sulle dimostrate: prima una posizione presente in entrambe le liste spariva
dal costo A; ora resta vietata. Il controllo finale del ricostruttore la respingeva comunque:
era un falso vicolo cieco della scelta, non una prova falsa. Nessun dato del libro serve
alle prove: quel caso usa il vero ingresso del ricostruttore con il grafo sostituito.

Altre prove controllano: testo e binario malformati, conteggio binario impossibile,
impronta del trailer diversa dai bytes, CRLF a cavallo del blocco di lettura, impronte
usate come percorsi, disco pieno durante l'inserimento nel pozzo, interruzione prima e
dopo ogni evento della raccolta del singolo. Dopo il recupero non parte un lavoratore.
Disco pieno causa errore e conserva il risultato; nessun ESITO NON_PERDE viene scritto.
I dati e la directory del pozzo vengono sincronizzati prima dell'ESITO durevole.

Il test del checker accetta una composizione valida con trasposizione e con un lemma
che non è la radice del riferito. Respinge: risposta mancante, tratto sbagliato, obiettivo
e radice del riferimento sbagliati, duplicato, altra richiesta, troncamento e bytes cambiati
sotto lo stesso nome. Non ho trovato una falla nella composizione accettata **con richiesta
esplicita**, dopo avere controllato lettori, risoluzione delle impronte e condizioni locali.
Nel binario il trailer serve inizialmente a trovare il file, ma `read_body` ricalcola poi
l'impronta di tutti i bytes e la confronta: quel passaggio non si può saltare.

Il ripiego mantiene nel finale esattamente le uscite del nuovo scheletro. Il vecchio pozzo
resta una riserva; i suoi file non raggiungibili non sono esportati. La stessa uscita
vietata raggiunta da un altro padre conserva la stessa chiave e viene rifiutata nel punto
unico di installazione. Se quella posizione diventa un nodo interno, non è più una foglia
assunta: ogni suo obbligo deve essere espanso e controllato. Una ricostruzione visita un
grafo finito con pila e insieme dei visitati. Il comando ha ora anche `--secondi` (600).
Un timeout o l'assenza di alternative conserva lo scheletro vecchio e restituisce errore.
Due ricostruzioni sintetiche danno gli stessi bytes; due ripieghi successivi e l'esclusione
dei vecchi certificati erano già nelle prove originarie. Il libro completo non è stato
ricalcolato qui: la determinazione su quei dati resta quella documentata in §4.

`quick_gestore.py` ha eseguito `manager/tests/quick_review.sh`, modo `anticipo`, prova
`continuo/fissa`: stessi lavori e certificato con P=1,2,3. Cambia solo il prefisso dei file
di prova, da `sol-gestore2-*` a `sol-campagna-*`, per rispettare la proprietà delle cartelle.
Nessun cambiamento al wrapper originale. Nessuna rete completa di correttezza eseguita.

Limite dell'affermazione di ripresa: un certificato registrato ma perso o corrotto fa
**fermare** il driver. Va recuperato da una copia; non può essere ricreato dal nulla senza
rifare lavoro. Una riga VERIFICA scritta a mano non è un'attestazione autentica. Le prove
importate richiedono ora `--pozzo --verificatore [--db]`, sono controllate per la richiesta
locale e poi importate. Senza i bytes si importano solo esiti non dimostrativi. Questo
sostituisce il vecchio uso di `unisci --dove` come attestazione sufficiente.

## 13. Portata: misura preparata e raccomandazioni condizionate

### 13.1 Il confronto del packing

Unità qui: **ora di job da 28 core** (`h28`). Nei documenti precedenti si chiamava ora-nodo.
Un nodo fisico ha 112 core; h28 non significa occuparlo tutto. Quattro job disponibili
forniscono 96 h28 al giorno. Le attese della coda e i posti usati dagli altri non sono inclusi.

Lista fissata, prima della corsa, dalle chiusure dei piloti: **AW_19_20_26,
AW_21_22_07, AW_21_22_08, AW_21_22_02, AW_21_22_12, AW_21_22_27,
AW_21_22_35, AW_19_20_28**. Prime sei in 36957; ultime due in 36912 e 36927.
Impronta del JSON privato: `822889d5aa54cbc864ec66cd50d7d111532314616d02e0ee47478c0742177379`.
Non si sceglie una lista nuova in base ai risultati del packing.

Le sei rapide sommano **857 s** di parete e **7 105 s CPU dei lavoratori** nel 36957:
25,2 chiusure/h28, utilizzo CPU dei soli lavoratori 29,6%. Il limite ideale dato da quella
CPU è 254 s su 28 core, dunque il guadagno massimo su quel sottoinsieme è 3,38 volte,
prima di apertura DB, controlli e serializzazione. È un limite, non il risultato della scala.
Le due lunghe sommano **8 666 s**: sono già il 91% della parete di questa lista. Perciò
il guadagno sulle rapide non va moltiplicato per l'intera campagna.

`campagna/scala.py` esegue stati con **un bersaglio ciascuno**. Gradini preparati:

| gradino | gestori insieme | lavoratori ciascuno | minuti | memoria per gestore |
|---|---:|---:|---:|---:|
| assaggio | 4 | 7 | 5 | 38 GiB |
| promossi | 2 | 14 | 15 | 78 GiB |
| coda | 1 | 28 | 100 | 160 GiB |

Memoria ammessa totale 152, 156, 160 GiB. Il job chiede 190 GB. Il modello del gestore
comprende le sessioni ferme; non è un limite fisico. Le tabelle possono arrivare a 4 GiB,
più archivio e processo. Il job campiona il PSS dell'albero ogni 15 s; non somma l'RSS
dei processi come se i 118 GB mappati del DB fossero privati. I picchi campionati possono
perdere un picco breve; `*.time` riporta anche il massimo RSS del singolo comando.

La CONFIG logica resta quella raccomandata, P=28 e finestra 168. Cambiano solo `esegui
--processi` e `--memoria-gb`. Alla promozione il gestore si ferma e riparte sullo stesso
registro. Le sessioni in RAM si perdono: il tempo rifatto va nel costo della scala. Il
confronto non lo nasconde. Gli otto certificati della radice vengono confrontati per
impronta fra le varianti. Il test locale verifica anche che un bersaglio già chiuso non
sia rilanciato. L'esito entro un dato budget logico non dipende dal carico; il tempo e
gli anticipi fisici sì. Non equiparare espansioni fisiche e budget dei lavori consumati.

Script: `campagna2_misure.sh`, **28 core, 420 minuti, 190 GB**, nodo indicato dal file NODO
al momento dell'invio. La variante singola da sola richiedeva già 159 minuti nei piloti.
Si usa `sol_lungo.sh` per avere le due varianti nello stesso job. File piccoli in OUT;
stati e certificati intermedi in SCRATCH, rimossi a fine lavoro. Solo la chiusura finale
della prova viene tenuta in ARCHIVIO, con controllo esplicito del limite di 50 GB.
`misure.jsonl`, `memoria.jsonl`, `formati.json`, `confronto.json` e i JSON dei gradini
permettono di calcolare chiusi/h28 e h28 totali, anche se il job si interrompe.
**Nessun guadagno della scala è ancora dichiarato misurato.**

La prova di composizione usa il padre reale del libro di AW_21_22_02: otto risposte legali,
una chiusa dal gestore della scala, le altre dal singolo o da corse di tre minuti. Il
finale viene controllato dalla guida e con un comando separato nella sola chiusura.
Se una sorella resta aperta, il test deve dire incompleto; non la si elimina dallo scheletro.

### 13.2 Fase 1 e formati

La misura preparata usa cinque uscite già chiuse del frammento A del 36964, fra 10⁶ e
10⁷ espansioni. Lista privata `singoli.json`, impronta
`2e8aa825bca18f7e184bf878878106051b66e09502ae0ce9afbc8565de31d62f`.
Per ciascuna: avvio di un lavoro minuscolo con e senza DB; ricerca normale in testo;
conversione dello **stesso** certificato in binario; due controlli per formato, con ordine
invertito nella seconda coppia. `*.time` dà il tempo del comando senza la quantizzazione
del supervisore. Non c'è una misura di throughput sul portatile.

Dal codice del lettore: i `.cpr1` sono mappati con `PROT_READ, MAP_SHARED`. Le pagine sono
condivise nella cache del nodo. Il mapping non costa 118 GB privati per lavoratore.
Gli indici e le strutture del lettore sono invece per processo; il server del lavoratore
li condivide anche per copy-on-write dopo `fork`. Le misure precedenti del gestore danno
circa 3 s e 0,7 GiB per l'apertura completa. Il nuovo job misura il costo in questa copia.

Scelta proposta, da confermare con i dati: **foglie binarie da subito**, anche nel gestore
tramite `--opzioni-lavoratore "… --formato binario"`; composizioni di pochi KB in testo.
Il default `auto` passa al binario solo sopra un milione di record, quindi lascia in testo
proprio molte prove medie. Forzare il binario non cambia il checker. Sulle foglie di dama
un record binario è 32 byte più 32/65 536 di checksum; uno `scelta` testuale a 20 pezzi è
circa 120 byte. Il rapporto reale dipende da quante foglie e scelte ci sono: non si assume
3,75 per tutto il pozzo. Per le chiusure del gestore la riduzione non è ancora misurata.

Per il throughput: preferire un server `dama_solver servizio` per job, richieste `lavoro`
per le uscite indipendenti, con 24 lavori attivi. Il protocollo esiste già; non occorre
modificare il lavoratore. Va aggiunto un esecutore alla fase 1 della campagna, che oggi
lancia processi separati. Deve conservare id, cartelle temporanee, codice finale e ripresa;
un lavoro servito deve dare gli stessi bytes del processo singolo. `lotto` apre il DB una
volta ma è sequenziale e usa file con prefissi: è meno adatto alla ripresa per uscita.
Il controllo di una foglia va fatto appena è completa, sul nodo che conserva i bytes,
con la richiesta esplicita; una coda di controlli deve usare gli stessi slot dei lavoratori.
Oggi `raccogli1` controlla in serie e può lasciare i lavoratori finiti in attesa. È da
misurare nel confronto, poi rendere asincrono prima di decine di migliaia di uscite.

Partizionare per hash della posizione, con molti piccoli blocchi e assegnazione ai quattro
posti liberi, non con quattro blocchi statici soltanto. Il budget delle aperte è 10⁸;
la mediana è 10⁶–10⁷: la coda di un blocco statico può decidere la durata. Registrare per
uscita solo esito, contatori, log piccoli e chiusura accettata; eliminare dati di ricerca
e resoconti grandi che nessuno riprenderà. Non comprimere l'unica copia richiesta dal checker.

### 13.3 Il controllo finale

La CLI `cert` ammette un solo principale. Non ha `--thread`. `--registro`, `--aperti` e
`--fusione` rispondono «non implementato». `scan --thread` è un'altra operazione e non
parallelizza i certificati. Le verifiche indipendenti delle uscite si possono anticipare
in parallelo; **non esonerano il finale dal rileggere tutta la chiusura**. Mettere i file
in sottocartelle o citare composizioni intermedie non accorcia quella chiusura. Ometterla
non produce una prova completa. Questa è una risposta negativa, decisa dalla CLI e dal codice.

Con i bytes di §8, a 3–8 MB/s: Bianco 130–200 GB → **4,5–18,5 h**, non 5–11 come intervallo
completo; Nero a costo minimo 330–530 GB → **11,5–49,1 h**. Gli intervalli vecchi centrali
accoppiavano dimensione e velocità senza esplicitarlo. Al caso peggiore servono fino a
45 h (490 GB) e 106 h (1 150 GB). Per il Nero attuale 64 651 uscite: con il vecchio fattore
testo di fase 1 di circa 1 byte/espansione, la sola parte risolta misurata in SCHELETRI 10.2
vale circa **370 GB** (220–540), prima delle circa 2 114 chiusure del gestore. A 0,23–0,4 GB
per ciascuna di queste si arriva a **0,86–1,22 TB**, tutti fattori estrapolati. Non è una
misura del pozzo e non basta a dimensionare la RAM se resta testo.

La prova finale deve leggere bytes locali allo stesso nodo, in formato binario per i file
grandi e con cache dei blocchi configurata tramite `--memoria`. Le composizioni restano
piccole. Per i certificati già prodotti in testo si può progettare una conversione non
fidata dal basso verso l'alto: convertire le foglie, riscrivere le impronte nei genitori,
ricontrollare il finale. Non basta rinominare i file o convertirli senza aggiornare i riferimenti.
I cicli e i riferimenti per nome richiedono trattamento esplicito; il convertitore deve
rifiutarli se non li gestisce. Non è stato implementato in questa revisione.

### 13.4 Durata: che cosa si può stimare oggi

I nuovi numeri del responsabile: 32 bersagli finiti, 24 chiusi, 5 fermi, 3 in movimento
a 200 minuti. Dei chiusi 22 in circa 1–5 minuti e due in 60–80. Questo dà, per **un solo
passaggio** con un bersaglio per job, **20,7–22,8 h28 per 32 bersagli**, ossia 0,65–0,71
h28 per bersaglio. Gli aperti pesano circa 18,3 di quelle ore. Il loro costo finale è
ignoto. Non si può dedurre dai chiusi un tempo totale della prova.

| scheletro | bersagli al gestore, stima e intervallo | passaggio singolo a 4 job, giorni |
|---|---|---|
| Bianco, 2 097 uscite | circa 410 (278–643) | **2,8–3,0** al centro; **1,9–4,8** combinando gli estremi |
| Nero attuale, 64 651 uscite | 2 114 (904–6 703) | **14,3–15,7**; **6,1–49,6** |
| Nero costo minimo, 3 912 uscite | 1 171 (857–1 603) | **7,9–8,7**; **5,8–11,9** |

Questi sono scenari legati al piccolo pilota, non intervalli statistici sul tempo. Escludono
coda PBS, fase 1, verifica finale, nuovi bersagli del ripiego e le riprese degli aperti.
La copia di SCHELETRI ha già §10 a pari tetto e raccomanda il Nero attuale; qui espongo
entrambi come richiesto. Le due popolazioni non hanno una misura robusta della loro coda lunga.

Raccomandazione **provvisoria**: usare la scala se chiude la stessa lista con meno h28 totali;
tenere il singolo come controllo e per l'ultimo gradino. Non promettere il fattore 3,38 su
tutta la campagna. Anche eliminare tutte le ore delle 22 rapide risparmierebbe solo il
2–8% di questo passaggio del pilota. Fermare cinque blocchi al minuto 80 invece che 100
risparmierebbe altre 1,67 h28 per 32 bersagli, circa 7–8%, **se** `radice` è presente e
l'ultimo progresso è al minuto 50. Il gestore di questa copia non ha ancora quella riga.
La riparazione del gestore può cambiare molto più del packing questi otto casi aperti:
le cifre vanno rifatte dopo l'unione, conservando questo confronto come riferimento.

Se la scala e il gancio dessero insieme un risparmio del 0–15%, il passaggio centrale
diventerebbe **2,4–3,0 giorni** per il Bianco, **12,2–15,7** per il Nero attuale,
**6,7–8,7** per il Nero a costo minimo. È uno scenario di progetto, **non misurato**;
le promozioni potrebbero anche costare più della sequenza singola. Per la prova completa
non c'è un limite superiore ricavabile dai dati: nel pilota otto uscite su 32 non sono
chiuse e un ripiego osservato ha sostituito due dure con undici dure.

### 13.5 Cosa occorre dagli altri componenti

- **Wrapper:** trasporto fra archivi di nodi diversi via login, senza passare i certificati
  in `/work`; quattro posti della campagna con stato e invii separati (questa revisione
  usa soltanto `campagna2`, un job alla volta); archivio di produzione oltre i 50 GB delle
  prove, con inventario e seconda copia; job finale fino a 48 h o soluzione decisa se
  la misura del binario non basta. Nessuna di queste funzioni viene simulata con ssh diretto.
- **Gestore:** la riga `radice` nel formato documentato; per promuovere senza perdere le
  sessioni servirebbe cambiare a caldo il limite fisico di processi e memoria, senza
  cambiare CONFIG, finestra o sequenza. Per esempio un file letto dal solo esecutore con
  `processi P` e `memoria_gb G`, applicato ai nuovi avvii e alle ammissioni. Non serve
  per questa misura: il costo dei riavvii rimane visibile. Le nuove politiche logiche del
  gestore in riparazione non sono usate prima dell'unione.
- **Campagna:** esecutore `servizio` per la fase 1, verifiche con coda limitata agli slot,
  blocchi piccoli e assegnazione dinamica; inserimento delle chiusure sul nodo definitivo.
  La scala fra stati indipendenti è implementata; il coordinatore unico dei quattro posti
  e l'importazione sicura senza un secondo controllo restano da progettare. Un registro
  remoto non autenticato non può sostituire quel controllo.

Per dimensionare la fase 1 bisogna contare anche i singoli falliti: ciascuno consuma 10⁸.
Ai valori centrali di SCHELETRI 10.2, parte risolta più tentativi falliti: Bianco circa
6,9·10¹⁰ espansioni; Nero attuale 5,81·10¹¹; Nero costo minimo 1,66·10¹¹.
Applicare 1,5–2,7 µs/espansione dei log precedenti, con 4×24 slot realmente occupati,
dà **0,3–0,54 h**, **2,5–4,5 h**, **0,72–1,3 h** di ricerca. Non sono nuovi tempi misurati;
escludono DB, scrittura, controlli, code finali e attese. Il guadagno del server va cercato
soprattutto sulle uscite da 10⁶ espansioni: circa 1,5–2,7 s di ricerca contro circa 3 s di
apertura DB nei dati precedenti. A 10⁷ il costo fisso pesa molto meno.

## 14. Comandi futuri del Bianco e ritiro della misura

**Non eseguiti.** Questa è la sequenza concreta per iniziare la fase 1 del Bianco, con
gli ingressi del libro già presenti nelle cartelle ignorate indicate in §6.2. Lo scheletro
originale resta quello campionato; si sceglie il binario per il nuovo pozzo solo dopo la
misura dei formati. Il comando qui lo forza. L'archivio di produzione e i quattro posti
vanno assegnati dal responsabile prima del giro completo; il limite di 50 GB delle prove
non basta per tutta la campagna. Non usare il vecchio esempio con etichette campagna-1…4.

In WSL, dalla radice di questa copia, tutto con priorità bassa:

```bash
nice -n 19 python3 -I -B campagna/scheletro_libro.py \
  --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
  --risultati _libro/r36863_singoli_a.json _libro/r36874_singoli_b.json \
  --popolazione _libro/uscite.tsv --obiettivo W --uscita _libro/scheletro_W.txt
OPZ="--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --mib-archivio 2048 --lab-pezzi 3/2 --lab-pezzi-dn 3/2 --tabella-crescente 500000 --formato binario"
nice -n 19 python3 -I -B campagna/campagna.py crea _libro_carico/campagna/W \
  --scheletro _libro/scheletro_W.txt --opzioni1 "$OPZ" --minuti-fermo2 30
nice -n 19 python3 -I -B campagna/campagna.py frammenta _libro_carico/campagna/W \
  --frammenti 4 --fase 1 --dest _libro_carico/campagna/frammenti
mkdir -p _libro_carico/campagna/lavori
printf 'frammento frammento_00\nfase 1\nprocessi 24\n' \
  > _libro_carico/campagna/lavori/campagna2.txt
```

Da PowerShell, **soltanto per il futuro avvio autorizzato**, primo frammento e primo job:

```powershell
$env:SOL_FULLDB="1"
$env:SOL_HOST=(Get-Content _cluster/NODO.txt -Raw).Trim()
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_campagna.sh campagna2 28 120 190 campagna/cluster/campagna2_fase.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
```

La ripetizione sullo stesso stato riprende. Per il frammento successivo cambia solo il
nome nel file `campagna2.txt`, dopo che il job prima è finito. Questa procedura attuale
è sequenziale fra job; non pretende di fornire quattro invii concorrenti con un'etichetta
che il wrapper blocca. La fase 2 richiede frammenti a un bersaglio (`frammenta --fase 2
--frammenti <numero dei bersagli>`) e la scala di §13.1; poi unione con bytes e checker.
Non usare `politica --applica` automaticamente prima di avere deciso il trattamento degli
aperti con il nuovo gestore. Il controllo finale resta il comando esplicito di §5.2 dalla
posizione iniziale. Nessuno di questi comandi di campagna è stato lanciato dalla revisione.

Per la **sola misura** preparata qui: leggere NODO, usare `sol_lungo.sh campagna2 28 420
190 campagna/cluster/campagna2_misure.sh solver manager core egdb egdb_raw verify ref corpus
scripts docs tools campagna`. Una volta ricevuto l'id, non reinviare per una coda lunga.
Ritiro, anche parziale: `sol_ritira.sh campagna2 <id>`. Se il ritiro fallisce, non passare
a ssh/scp. Il record dell'invio segue qui sotto.

### 14.1 Invio della sola misura, 17 novembre 2026

**37034.\<login-node>**, etichetta `campagna2`, **cpu03**, 28 core, 420 min, 190 GB.
Wrapper: `sol_lungo.sh` di questa copia, terminato con codice 0. Prima dell'invio NODO
diceva cpu03; il wrapper riportava un job già presente sul nodo. `/work`: 29 285 MiB
usati su 51 200 MiB. Questo è l'uso del disco, **non il carico CPU della corsa**.
Il carico reale sarà in `job.log`, nelle righe di ogni comando e in `memoria.jsonl`.
Non è stato inviato alcun altro job. Nessun reinvio. Nessuna campagna avviata.

**Risultati ancora da ritirare e interpretare.** Non scrivere «manager nel finale provato
sul cluster», né raccomandare un guadagno misurato della scala, finché non ci sono:

1. `composizione-finale.log` e `composizione-isolata.log` con `VALIDO`, più la chiusura
   sotto l'archivio indicato in `archivio.txt`;
2. tutti gli otto confronti `identici: true` con entrambe le impronte presenti;
3. somme dei tempi dei gradini, CPU, PSS e righe di carico. Per la scala sommare
   `scala-prima` e `scala-promosse`, senza il tempo della prova di composizione interposta;
   per la variante singola usare `solo`. h28 = secondi/3 600; chiusi/h28 = chiusi/h28.
   L'avvio dei bersagli già chiusi nel secondo gruppo è incluso nel costo della scala;
4. `formati.json` e i controlli abbinati `check*-text-*`, `check*-binary-*`: stessi esiti,
   byte, tempi del comando da `*.time`, memoria e ordine delle ripetizioni. Un nodo
   occupato non permette di attribuire una differenza piccola al packing.

Ritiro esatto, da PowerShell:

```powershell
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_ritira.sh campagna2 37034
```

Se il tempo PBS finisce prima di `confronto.json`, i risultati mancanti sono censurati.
I file già scritti restano utili, ma non si confronta una lista intera con una più corta.
Per completare servirà riprendere gli stati se ancora presenti, oppure un nuovo disegno
di misura: gli intermedi stanno in SCRATCH e la pulizia normale li cancella. La sola
chiusura finale accettata è conservata. L'archivio della misura resta sotto 50 GB.

**Primo ritiro tentato:** `sol_ritira.sh campagna2 37034` ha restituito
`ERRORE: cartella dei risultati non raggiungibile (collegamento caduto o id sbagliato)`.
Il wrapper è terminato con codice 1. L'invio precedente era riuscito e aveva dato l'id
37034.\<login-node>. Questa risposta non distingue un job ancora in coda, senza OUT creato,
da un problema di accesso. Non prova un fallimento del calcolo. Come richiesto, **fermo
qui l'uso del cluster**: nessun secondo ritiro, nessun reinvio, nessun accesso diretto.
Il responsabile può ritirare più tardi con lo stesso comando. Le misure nuove e la prova
di composizione sul cluster restano pendenti. La revisione locale e la documentazione
sono complete per proseguire senza ricostruire la sessione.

### 14.2 Ultimo controllo locale dopo l'invio

Trovata e corretta un'altra finestra: il comando del ricostruttore non aveva la morte
con il padre. Un SIGKILL al driver lasciava il ricostruttore attivo. Ora riceve la stessa
protezione degli altri figli; il padre atteso viene catturato prima del fork, così si
chiude anche la corsa fra fork e `prctl`. `test_killed_fallback_leaves_no_reconstructor`
fallisce su HEAD e passa dopo la correzione. La prova ripulisce solo il proprio figlio.

Limiti espliciti per gli ingressi non fidati: 65 536 caratteri per riga di intestazione,
65 536 byte per riga del registro, 512 MiB e due milioni di eventi per registro, un
milione di riferimenti per certificato, due milioni di membri per chiusura. Una sezione
binaria deve anche stare fisicamente nel file. La coda della chiusura elimina le richieste
duplicate prima di accodarle. Superare un limite dà errore; non scarta obblighi di prova.
La regressione dei limiti fallisce sul codice precedente.

Stato finale delle prove: **30 verdi** (10 originarie + 20 avversarie); **14 regressioni
su 14 falliscono su HEAD**. Rimane verde il controllo rapido del gestore riportato sopra.
Le ultime due correzioni locali non sono nei sorgenti già copiati per 37034; il manifest
locale `_cluster/campagna2/37034/invio-sorgenti.sha256` conserva le impronte inviate.
Quel job non esegue ripieghi e usa registri minuscoli, quindi il suo confronto di packing
rimane pertinente. Non ho aggiornato i sorgenti sul cluster né inviato altri job.

## 15. La misura 37034 e il suo completamento (18 novembre 2026)

Lavoro di questa sezione: ramo `sol/campagna` dopo l'unione di `main` (`7f97c5a`, gestore con i
rimedi al blocco). Nessuna campagna avviata.

### 15.1 Che cosa è successo in 37034

- **Il passo `scala-prima` con codice 1 non è un errore del passo.** `campagna/scala.py` esce con 1
  quando, finito il gradino richiesto, restano bersagli aperti: è il segnale «da promuovere al
  gradino dopo». Il driver lo ammette (`allowed=(0, 1)`) e infatti è andato avanti a `scala-promosse`.
- **Il fatto grave è un altro: in 37034 non si è chiuso nessuno degli otto bersagli**, nemmeno
  quelli che nel pilota 36957 si chiudevano in 1–3 minuti. Esempio AW_21_22_07: nel pilota 2,0 minuti
  e 1,3·10⁸ espansioni; in 37034 5 + 15 minuti nei gradini piccoli e poi 100 minuti a 28 lavoratori,
  1,8·10¹⁰ espansioni, aperto. Il motivo è un **difetto della configurazione della campagna**:
  `LAVORATORE2` in `campagna/libcampagna/config.py` non conteneva le opzioni del laboratorio
  (`--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4
  --mib-archivio 2048`), che il pilota (`manager/bench/minipilota.py`) mette sempre davanti alle
  opzioni del lavoratore. Il difetto c'era già nella prima versione della guida (`ba46f33`), non è
  della revisione di Sol.
- **Corretto** (`d64a626`): la stringa ora è uguale, carattere per carattere, a quella della CONFIG
  dei piloti; in più la CONFIG del gestore porta i rimedi al blocco (`--consumo stima --linea
  dividi`), come il pilota 37061. Prova: `test_opzioni_del_gestore_come_nel_pilota` (confronta con
  `minipilota.py` e `uscite_05_pilota_nuovo.sh`; fallisce sul codice di prima).
- **Conseguenze.** I numeri della scala di 37034 misurano un gestore configurato male e non valgono
  per la campagna. Anche le due uscite «dure» della prova 36964 (sotto-scheletro B, fase 2, §7.2)
  sono state lavorate con questa configurazione: la loro durezza va ricontrollata. La fase 1 (lavori
  singoli, `FASE1`) aveva le opzioni giuste: i risultati di fase 1 e la prova R del ripiego restano.
- **Conferma** (lavoro 37070, §15.5): con la configurazione corretta 4 degli 8 bersagli si chiudono
  già nel primo gradino, 7 lavoratori per 5 minuti (AW_21_22_07 in 151 s).

### 15.2 Quota di core fermi

Definizione (richiesta dell'utente): core-secondi non usati / core-secondi disponibili. Disponibili
= 28 × durata di parete; usati = CPU di gestore, lavoratori e controllore di ogni corsa. Per i
gradini la durata si ricostruisce rigiocando la coda di `scala.py` con i tempi misurati: un posto
vuoto alla fine di un'onda conta come fermo (è proprio quello che una riserva condivisa riempirebbe).
Strumento: `campagna/strumenti/core_fermi.py scala|pilota` (legge solo risultati già prodotti).

| misura | configurazione | gradino | core fermi |
|---|---|---|---:|
| 37034 | lavoratori **senza** opzioni del laboratorio, gestore vecchio | 4 × 7, 5 min | 21,4% |
| 37034 | idem | 2 × 14, 15 min | 24,2% |
| 37034 | idem | 1 × 28, 100 min (interrotto dal limite di tempo) | 68,5% |
| 37034 | idem | **totale** | **61,0%** |
| 37070 | corretta, gestore riparato | 4 × 7, 5 min (4 chiusi su 8) | 47,3% |
| 36957 | un bersaglio per lavoro, gestore vecchio, opzioni giuste | 1 × 28, 17 bersagli | 63,3% |
| 36962 | idem | 1 × 28, 18 bersagli | 52,3% |
| 37061 | un bersaglio per lavoro, **gestore riparato** (finora 3 bersagli) | 1 × 28 | 29,7% |

Da dove vengono i core fermi:

- **dentro un bersaglio che lavora**: anche quando nessun bersaglio è finito, ognuno usa circa il
  72–87% dei core che gli sono dati (37034 e 37070, gradini da 7 e da 14);
- **posti vuoti a fine onda**: in 37070 i 4 bersagli rapidi finiscono in 2–5 minuti e il loro posto
  resta vuoto fino alla fine dell'onda (è la parte grossa del 47,3%);
- **blocchi del gestore vecchio**: a 28 lavoratori un bersaglio fermo usa il 7–13% dei core
  (AW_21_22_07 e AW_21_22_08 in 37034); il rimedio a questo è il gestore riparato, non il packing.

**Che cosa dicono e che cosa no.** Tutte le misure danno quote di core fermi **sopra la soglia del
10–15%** concordata, anche quella con il gestore riparato (29,7%, ma solo 3 bersagli, uno chiuso in
48 secondi). Questo **non** basta ancora per decidere la riserva unica: (1) i gradini con la
configurazione giusta sono misurati per ora solo nel primo gradino; (2) il confronto «gradini contro
un bersaglio per lavoro» sugli stessi bersagli, stesso nodo e stessi binari è in corso (37070);
(3) una parte dei core fermi sta dentro i bersagli (72–87% di uso) e una riserva condivisa la
recupera solo se un bersaglio può prendere e restituire core mentre lavora, cosa che il gestore oggi
non fa (§13.5). Quando 37070 finisce, `core_fermi.py scala _cluster/campagna2/37070/scala-*
_cluster/campagna2/37070/solo-*` dà le due colonne da confrontare (stesso budget di core-minuti per
bersaglio nelle due varianti).

### 15.3 Memoria

PSS massimo campionato dell'albero dei processi: 37034 4 × 7 **105,5 GiB**, 2 × 14 e 1 × 28
**108,4 GiB**; 37070 4 × 7 **90,1 GiB**. Tutto sotto i 190 GB chiesti. Il PSS conta le pagine del
database in proporzione: non è la memoria privata.

### 15.4 Composizione e controllo finale

- 37034: non arrivata (nessun bersaglio chiuso).
- 37070: AW_21_22_02 chiuso dal gestore in 285 s e importato con il controllo; nel padre vero del
  libro (8 uscite) i lavori singoli e corse di 3 minuti del gestore hanno chiuso 5 uscite su 8,
  **3 sorelle restano aperte dopo 3 minuti di gestore ciascuna**: `componi` rifiuta, giustamente.
  Quindi **la chiusura del gestore dentro il certificato unico non è ancora provata sul cluster** e il
  tempo del controllo finale non è misurato.
- Rimedio pronto: `campagna2_completa.py --solo-composizione --minuti-sorelle 20` (richiude il
  bersaglio, sorelle fino a 20 minuti), messo in testa al lavoro della misura di ripiego (§16.8).
- Dalla parte dei formati (37034, completa): sugli stessi 5 certificati il binario è il 61–62% del
  testo e si controlla il 13–28% più in fretta (1–1,8 s per file di 1–7 MB, picco 0,3–0,4 GB).

### 15.5 Il lavoro 37070

`campagna/cluster/campagna2_completa.sh`, etichetta `campagna2`, **37070.\<login-node>**, cpu03 (nessun
altro lavoro sul nodo all'invio), 28 core, 360 minuti, 190 GB. Solo la parte mancante: gli otto
bersagli fissati prima di 37034, **gradini** (4 × 7 × 5 min, 2 × 14 × 15 min, poi 1 × 28 × 36,25 min)
**contro un bersaglio per lavoro** (1 × 28 × 45 min), con lo **stesso budget di core-minuti** per
bersaglio (28 × 45), così che un bersaglio aperto è censurato allo stesso punto nelle due varianti;
l'ultimo gradino e la variante singola si alternano bersaglio per bersaglio, così il limite di tempo
taglia le due varianti degli stessi bersagli. Non ripete la parte dei formati. Ritiro:

```
scripts/cluster/sol_ritira.sh campagna2 37070
python3 campagna/strumenti/core_fermi.py scala _cluster/campagna2/37070/scala-* _cluster/campagna2/37070/solo-*
```

## 16. La regola di ripiego a soglia (proposta dell'utente, 17 novembre 2026)

### 16.1 La regola

1. Ogni uscita lavorata dal gestore ha una **soglia di tempo**: `soglia0` minuti al primo giro
   (parametro; l'esempio dell'utente è 20).
2. Se un'uscita supera la soglia, **si cambia la mossa di X nel nodo subito sopra** (il padre di X
   dentro il libro: il nodo di X la cui mossa porta all'uscita, o al nodo dell'avversario sopra
   l'uscita). Le mosse del nodo sono in ordine: prima la mossa dello scheletro, poi le altre mosse
   del libro **dentro il pavimento di sicurezza**, dalla migliore per punteggio del libro.
3. **Una mossa nuova è un ventaglio**: tutte le uscite sotto quella mossa. Il ventaglio riesce solo
   se si chiudono tutte; **fallisce appena una sua uscita supera la soglia** (o è persa). La soglia
   vale per ciascuna uscita del ventaglio. Poi si prova la mossa successiva, alla stessa soglia.
4. **Finite le mosse del nodo, la soglia raddoppia** (20 → 40 → 80 → 160) e si riprova dalla prima
   mossa, **senza mai risalire** oltre quel nodo. Dove c'è una sola mossa ammessa la regola si
   riduce ad alzare la soglia.
5. **Riprendere, mai ripartire**: un'uscita ritentata con la soglia più alta continua dallo stato
   salvato del suo gestore; la soglia conta i **minuti cumulati** di quello stato. Così il tempo di
   tutti i giri falliti di un'uscita è al più quello dell'ultimo giro.
6. Dopo `giri` giri (4: 20/40/80/160) il nodo è **esaurito**: si segnala, non si prova altro lì.
   Non è obbligatorio chiudere ogni uscita: la decisione su un nodo esaurito spetta a chi coordina.

### 16.2 Perché termina

- Si apre un **registro di nodo** (giro, indice della mossa in prova, soglia, esito) solo nel padre
  di X di un'uscita che ha superato la soglia **fuori da ogni ventaglio già aperto**. Un'uscita che
  fallisce dentro un ventaglio è attribuita a quel ventaglio: non apre un nodo nuovo, né sotto né
  sopra.
- Fuori dai ventagli lo scheletro non cambia mai (le mosse fuori dai nodi con un registro restano
  quelle di prima). Quindi i registri stanno solo in nodi di X dello **scheletro iniziale**: un
  insieme finito (540 per il Bianco).
- Ogni passo del ripiego fa avanzare **un** registro di un passo nell'ordine (giro, indice): mossa
  successiva, oppure giro + 1. Il registro di un nodo con M mosse fa al più `giri × M` passi, poi è
  esaurito o riuscito, e non si riapre mai.
- Ogni passo costa un tempo finito: al più (uscite del ventaglio) × (soglia del giro), e in pratica
  meno, perché il ventaglio si ferma alla prima uscita oltre la soglia.
- Quindi i passi sono al più Σ_nodi `giri × M_nodo` (Bianco: 4 × 1 202 mosse ammesse in tutto,
  §16.6, cioè 4 808) e la regola **termina sempre**. Il ripiego illimitato di §4 invece può
  autoalimentarsi (prova R: 2 uscite tolte, 11 nuove dure). La prova `test_terminazione_conta_i_passi`
  controlla il conto dei passi di un nodo (3 mosse, 4 giri: 12 passi).

### 16.3 Confronto con il ripiego di oggi (§4)

| | ripiego «vieta» (§4, `politica` + `ripiega`) | ripiego «soglia» (questa sezione) |
|---|---|---|
| quando | dopo una corsa `FERMA`/`APERTA` (e `insisti` corse) | appena un'uscita supera la soglia |
| che cosa cambia | uscita vietata per sempre, programmazione dinamica di nuovo sugli antenati (anche molto in alto) | solo il padre di X; le altre mosse nell'ordine del libro |
| uscita difficile | esce dalla prova | parcheggiata, ripresa al giro dopo con soglia doppia |
| fine | può non convergere (prova R) | sempre (§16.2) |
| tempo per uscita | `minuti2` per corsa, estensioni | 20/40/80/160 cumulati |
| scelta della mossa | costo stimato dal modello | punteggio del libro dentro il pavimento |

Le due regole convivono: `crea --ripiego vieta` (predefinita: le prove di Sol restano uguali) o
`crea --ripiego soglia`.

### 16.4 Realizzazione

- `campagna/libcampagna/soglia.py`: la regola come **funzione pura** di scheletro, registro e CONFIG
  (nessun orologio): padri di X, ventagli, soglia di un'uscita (la più alta dei ventagli attivi che la
  contengono), esito di una prova, passo successivo, lavoro della fase 2. Fuori dai ventagli le
  uscite con lo stesso padre di X formano un'unità: se una supera la soglia le altre non partono.
- Registro (§3.1), eventi nuovi, controllati come gli altri: `MOSSE <nodo> <n> <m1;m2;…>` (le mosse
  in ordine, una volta), `PROVA <nodo> <giro> <indice> <soglia>`, `FINE_PROVA <nodo> <giro> <indice>
  RIUSCITA|FALLITA|ESAURITO <uscita>`, `CORSA2 <uscita> <soglia> <minuti cumulati> <avanza 0|1>
  APERTA|FERMA` (fine di una corsa a soglia), `PARCHEGGIO <uscita> <nodo:cartella>|- <byte>`.
- CONFIG: `ripiego` (`vieta`|`soglia`), `soglia0` (20), `giri` (4), `raddoppio_avanza` (0 = spento;
  W > 0 minuti: §16.7), `parcheggio_gb` (0 = nessun limite).
- `campagna.py esegui --parcheggio DIR`: gli stati del gestore stanno in una cartella del nodo che
  sopravvive al lavoro e al frammento (`<DIR>/<id>/stato`, `<id>` dipende solo dall'uscita e dalla
  CONFIG): un'uscita ritentata lì **riprende**. La fase 2 lavora un'uscita alla volta fino alla sua
  soglia cumulata; un ventaglio già fallito non fa partire le altre sue uscite.
- `campagna.py soglia <stato> --comando-mosse … --comando-forza …`: il passo di pianificazione
  (sul portatile, dove sta il libro), ripetuto finché non cambia più niente: chiude le prove riuscite
  o fallite, apre i registri nuovi, sceglie la mossa o il giro successivo, ricostruisce lo scheletro.
  La ricostruzione tiene **tutte le mosse già viste** (di tutti gli scheletri del registro) e cambia
  solo quelle forzate: quando la regola torna a una mossa al giro dopo, il ventaglio è lo stesso e le
  sue uscite parcheggiate sono le stesse. Una mossa il cui ventaglio contiene un'uscita persa
  fallisce subito, senza tempo del gestore.
- `scheletro_libro.py --mosse NODO` (mosse ammesse in ordine) e `--scelte F --forzate F` (mosse
  forzate, poi quelle già viste, programmazione dinamica solo nei nodi mai visti). Provato sul libro
  vero: 14 s per ricostruzione, 0,8 GB, **stessi byte due volte**, mossa forzata rispettata, tutte le
  2 087 uscite e tutte le mosse fuori dal nodo invariate.
- `stato --soglie`, `pulisci --parcheggio` (toglie solo gli stati che non verranno ripresi),
  `frammenta --fase 2` (porta le soglie in `soglie.txt`, tiene un ventaglio in un solo frammento,
  `--per-nodo` manda un'uscita parcheggiata al frammento del suo nodo), `unisci` (riporta `CORSA2` e
  `PARCHEGGIO`), `crea --ventaglio` (tutto lo scheletro è un solo ventaglio: per le misure).
- **La proprietà chiave resta**: il certificato finale è sempre `componi` dello scheletro corrente,
  controllato dal verificatore **non modificato** dalla posizione iniziale. Il ripiego sceglie solo
  quali uscite servono. Provato anche con un'uscita chiusa dal gestore vero dentro un ventaglio
  (`test_gestore_vero_chiude_nel_ventaglio`).

### 16.5 Piano del disco per gli stati parcheggiati

Quanto occupa uno stato aperto (piloti, `*.disco.txt`): fermo a 100 minuti 0,9–1,2 GB
(SAW_23_24_010, SAW_23_24_017, AW_23_24_35); a 200 minuti, fermo 0,24 GB (SAW_21_22_044), in
movimento 1,9–10,1 GB (SBW_17_18_031, AB_23_24_07, SAB_21_22_127, SAW_19_20_198); gestore riparato,
chiuso a 115 minuti 14,4 GB (GAB_21_22_10), a 22 minuti 1,4 GB. Crescita: tipica ≈ 10 MB/min, massima
≈ 125 MB/min. Quindi uno stato alla soglia T occupa tipicamente 0,01·T GB e al più 0,125·T GB: a 20
minuti 0,2 GB (≤ 2,5), a 40 0,4 (≤ 5), a 80 0,8 (≤ 10), a 160 1,6 GB (≤ 20). (`esporta` senza pacchi
ne fa circa 1 GB a 100 minuti, ma serve per spostare uno stato, non per riprenderlo sul posto.)

Quanti: uno per uscita oltre la soglia non ancora chiusa, finché il suo nodo ha un registro attivo.
Nei piloti (38 bersagli del gestore, 36957 + 36962 + 37061) 16 su 38 superano 10–20 minuti (c'è un
vuoto fra 8,7 e 21,8 minuti), 14 superano 40, 10 superano 80, 9 superano 160. Per il Bianco (≈ 417
uscite al gestore, §6.3): ≈ 175 parcheggi al primo giro (tipico ≈ 35 GB, massimo ≈ 0,45 TB), ≈ 100 al
quarto giro (tipico ≈ 0,16 TB, massimo ≈ 2 TB), più quelli dei ventagli nuovi. Il disco locale di un
nodo (8,7 TB) li tiene; `/work` no (nessuno stato in `/work`). `parcheggio_gb` mette un tetto per
nodo: oltre, si tolgono prima gli stati più economici da rifare (meno minuti), mai quello appena
parcheggiato; un'uscita senza stato riparte da zero (costo al più la sua soglia).

Se il nodo cambia: il registro sa dove sta ogni stato (`PARCHEGGIO nodo:cartella`). Si manda
l'uscita al frammento del suo nodo (`frammenta --per-nodo`); se quel nodo non è disponibile, o si
copia lo stato (serve il trasporto fra nodi chiesto in §9 e §13.5, che oggi non c'è) o l'uscita
riparte da zero sull'altro nodo: il risultato logico è lo stesso (sequenza fissa), si perde solo il
tempo già speso (al più metà del totale, con il raddoppio).

### 16.6 Che cosa dice il libro (sul portatile, senza calcoli di ricerca)

- **Mosse ammesse** (pavimento −3) nei 540 nodi di X dello scheletro del Bianco: 1 mossa in **303**,
  2 in 70, 3 in 50, 4 in 44, 5 in 31, 6 in 22, 7 in 15, 8 in 4, 9 in 1 (1 202 in tutto). In più di
  metà dei nodi la regola si riduce ad alzare la soglia.
- **Ventagli** (`campagna/strumenti/ventagli_libro.py`, 24 nodi con almeno 2 mosse, scelti a passo
  fisso): la seconda mossa porta **in mediana 35,5 uscite** (8–295; solo 4 su 24 ne hanno ≤ 10),
  contro 11,5 della mossa dello scheletro. «Circa sei uscite per ventaglio» vale solo nei nodi bassi:
  la mossa nuova porta spesso un sotto-scheletro con altri nodi di X scelti dalla programmazione
  dinamica.
- **Le uscite dure note dei piloti** (10, dentro lo scheletro del Bianco): 3 hanno il padre con una
  sola mossa; per le altre 7 il ventaglio della seconda mossa ha 19, 19, 106, 115, 256, 399, 405
  uscite. Le uscite dure escono dal libro presto (fino a 23–24 pezzi) e il loro padre è alto: lì un
  ventaglio è grosso. Le 251 uscite del campione non risolte a 10⁸, più AW_23_24_35, stanno sotto
  92 padri di X.

### 16.7 Parametri lasciati ai dati, e quale dato del pilota 37061 li fissa

- **`soglia0`.** Nei piloti vecchi le chiusure stanno a ≤ 8,7 minuti (21 casi) oppure a 21,8–117,7
  minuti (8 casi): con il vecchio gestore una soglia fra 10 e 20 minuti cade nel vuoto e dà lo stesso
  insieme (16 su 38 oltre). La fissa la **distribuzione dei minuti di chiusura dei bersagli di
  37061** (righe `fine … sorveglianza X min: gestore finito` di `avanzamento.txt`): se il vuoto resta
  con i rimedi al blocco, `soglia0` = il suo bordo inferiore arrotondato in su; se si riempie, il
  valore più piccolo che lascia sopra soglia solo i bersagli che poi non si chiudono entro 160
  minuti. Finora 37061: 0,8, 21,6, 114,9 minuti (3 casi: non basta).
- **`raddoppio_avanza`.** Serve la riga `radice` (pn della radice) **lungo** le corse di 37061: per
  i bersagli chiusi tardi (come GAB_21_22_10 a 115 minuti) il pn scendeva già negli ultimi W minuti
  prima di 20/40/80? E per quelli fermati o aperti a 200 no? Se la discesa separa le due classi,
  W = la finestra che le separa; se no, la regola resta spenta (0). **Attenzione:** 37061 conserva
  `traiettoria.tsv` (fatti, decisi, CPU) ma la traccia con le righe `radice` sta in SCRATCH e si
  cancella: per fissare questo parametro va ritirata la traccia (almeno le righe `radice`) nel
  prossimo pilota. Le decisioni «30 minuti senza riga radice nuova» di `sorveglia2` sono il solo
  segnale che resta.

### 16.8 Misura di ripiego (pronta, non lanciata)

Scopo: misurare direttamente «nuovi fallimenti per ripiego» e la dimensione del ventaglio, con il
gestore riparato e una soglia breve (15 minuti).

- Materiale (sul portatile, `campagna/strumenti/prepara_ripiego.py`, dati del libro, ignorati da git
  in `_libro_carico/ripiego_misura/`): uscita dura nota → padre di X → seconda mossa ammessa →
  sotto-scheletro del ventaglio. Dalle uscite del campione non risolte a 10⁸ (lista ordinata), i
  primi **10 padri distinti con almeno 2 mosse e ventaglio ≤ 120**: ventagli di 19, 19, 23, 25, 26,
  33, 56, 59, 70, 99 uscite (429 in tutto). Escluso per costo AW_23_24_35 (399 uscite); i ventagli
  delle uscite dure dei piloti sono pronti in `_libro_carico/ripiego_misura/pilota/`.
- Lavoro (`campagna/cluster/ripiego_misura.sh`): prima la composizione rimasta incompleta in 37070
  (§15.4, fino a 150 minuti), poi per ogni ventaglio `crea --ripiego soglia --soglia0 15 --giri 1
  --ventaglio`, fase 1 su **tutti** i ventagli (24 lavori singoli insieme: il numero principale,
  uscite oltre 10⁸ per ripiego), poi fase 2 ventaglio per ventaglio con il gestore riparato fino alla
  prima uscita oltre i 15 minuti, finché c'è tempo. Risultato in `ripiego.json`: uscite, chiuse dal
  singolo, oltre 10⁸, perse, corse del gestore, chiuse sotto soglia, prima uscita oltre soglia,
  esito del ventaglio (o censurato). Provato in locale sul percorso senza database.
- Comando (da Git Bash, dalla radice della copia, **solo quando `campagna2` è libera**, cioè finito
  37070; controllare prima che `grep -c` dei ritorni a capo su `campagna/cluster/ripiego_misura.sh`
  dia 0):

```
SOL_FULLDB=1 scripts/cluster/sol_lungo.sh campagna2 28 720 190 campagna/cluster/ripiego_misura.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
scripts/cluster/sol_ritira.sh campagna2 <id>
```

### 16.9 Prove

`campagna/tests/test_ripiego.py` (in `esegui_test.sh`), lavoratore e controllore veri, gestore finto
che non chiude mai per le soglie, gestore vero per una chiusura: ventaglio fallito → mossa
successiva → ventaglio riuscito → **un certificato `VALIDO` da solo con la sua chiusura**, solo le
uscite dell'ultima mossa, nulla rifatto, **lo stesso piano evento per evento in uno stato nuovo**;
una sola mossa → raddoppio con **ripresa** dello stato parcheggiato (creato una volta, contatore che
cresce, minuti cumulati T0 poi 2·T0) → esaurito → «senza rimedio», `componi` rifiuta, `pulisci`
toglie lo stato; un ventaglio si ferma alla prima uscita oltre la soglia, un'uscita persa fa fallire
il ventaglio senza gestore; gestore vero che chiude dentro il ventaglio con il certificato unico
`VALIDO`; frammenti e unione delle corse a soglia; `crea --ventaglio`; più quattro prove pure
(opzioni come nel pilota, ordine dei passi e raddoppio se avanza, lettura della riga `radice`,
conto dei passi). **Rete rapida: 40 verdi** (10 originarie, 20 di Sol, 10 nuove).

**Lanciata** il 18 novembre su richiesta del coordinatore: **37072.\<login-node>**, etichetta `ripiego` (sorgenti, compilazione, SCRATCH e archivio `/scratch_local/<user>/dama/campagna/ripiego` separati da `campagna2`), cpu04 (nessun altro lavoro sul nodo), 28 core, 720 minuti, 190 GB. In più rispetto a sopra: per ogni ventaglio `<nome>.radice.tsv` (righe `inizio` e `radice` di ogni corsa del gestore, per tarare `raddoppio_avanza`) e in `ripiego.json` i core-secondi della fase 1 e di ogni uscita del gestore (`cpu.tsv` di ogni corsa), con la quota di core fermi. Ritiro: `scripts/cluster/sol_ritira.sh ripiego 37072`.

## 17. Analisi di 37070 e 37072 (18 novembre 2026)

### 17.1 Impacchettamento: gradini contro un bersaglio per lavoro (37070)

Stessi 8 bersagli, stesso nodo (cpu03, libero), stessi binari, configurazione corretta, gestore
riparato, **stesso budget di 28 × 45 core-minuti per bersaglio** nelle due varianti. Gradini:
4 × 7 × 5 min → 2 × 14 × 15 min → 1 × 28 × 36,25 min. CPU = core-secondi usati (gestore, lavoratori,
controllo); «assegnati» = lavoratori × parete (quello che un posto fisso costa davvero).

| bersaglio | gradini: chiuso a | parete (s) | CPU (s) | assegnati (core-s) | singolo: parete (s) | CPU (s) | assegnati (core-s) |
|---|---|---:|---:|---:|---:|---:|---:|
| AW_19_20_26 | 7 core | 108 | 293 | 756 | 102 | 273 | 2 856 |
| AW_21_22_07 | 7 core | 151 | 265 | 1 057 | 135 | 246 | 3 780 |
| AW_21_22_08 | 7 core | 232 | 522 | 1 624 | 210 | 478 | 5 880 |
| AW_21_22_02 | 7 core | 285 | 1 408 | 1 995 | 88 | 1 167 | 2 464 |
| AW_21_22_12 | 14 core | 590 | 4 213 | 6 118 | 258 | 3 886 | 7 224 |
| AW_21_22_27 | 14 core | 552 | 3 293 | 5 586 | 193 | 2 562 | 5 404 |
| AW_21_22_35 | **aperto** (budget finito) | 3 431 | 55 879 | 76 846 | **chiuso** 2 666 | 54 961 | 74 648 |
| AW_19_20_28 | aperto | 3 400 | 56 344 | 76 104 | aperto 2 720 | 63 775 | 76 160 |

- **Chiusi:** gradini 6, singolo 7. Gli stessi 6 hanno **lo stesso certificato della radice, byte per
  byte**, e le stesse espansioni nelle due varianti (`confronto.json`): il numero di core e i riavvii
  non cambiano verdetti né certificati.
- **Core-secondi per bersaglio chiuso, sui 6 chiusi da entrambi:** CPU gradini 9 994, singolo 8 612
  (+16% per i gradini: i riavvii alla promozione perdono le sessioni); **assegnati gradini 17 136,
  singolo 27 608 (−38%)**. Sui 4 rapidi, chiusi a 7 core: CPU +15%, assegnati −64%, parete solo
  +45% (776 s contro 535 s con un quarto dei core). **Conferma il limite sequenziale** segnalato dal
  lavoro sul gestore: con 4 volte meno core un bersaglio rapido impiega solo 1,45 volte di più.
- **Il costo dei gradini sta nelle promozioni:** AW_21_22_35 nel singolo chiude in 44 minuti con
  5,9·10¹⁰ espansioni; nei gradini, dopo due riavvii, ha speso la stessa CPU (5,6·10⁴ s, 6,1·10¹⁰
  espansioni) senza chiudere nel budget.
- **Core fermi:** gradini 4 × 7 **47,3%**, 2 × 14 **26,6%**, 1 × 28 **27,2–28,2%**, **totale 29,4%**;
  singolo totale **28,6%** (rapidi 90–94%, medi 46–53%, lunghi 16–26%). Il totale è dominato dai due
  bersagli lunghi, che a 28 core lasciano fermo circa un quarto dei core anche lavorando.
- **Memoria** (PSS massimo dell'albero): 4 × 7 90,1 GiB, 2 × 14 114,9 GiB, 1 × 28 140,3 GiB,
  singolo 136,6 GiB. Sotto i 190 GB.

**Raccomandazione.** Siamo a ~29% di core fermi in tutte e due le forme: la soglia concordata
(30–40%: riconsiderare) è raggiunta. Il dato utile non è il totale ma dove stanno i core fermi: nei
bersagli rapidi a 28 core (90%) e dentro i bersagli lunghi (un quarto), mentre i gradini perdono
lavoro a ogni promozione. Quindi:

1. **Subito, senza cambiare il gestore: gradini diversi.** Un solo gradino piccolo e lungo, poi
   direttamente 28: `--gradino 7,4,15,38 --gradino 28,1,<resto>,160`. In 37072 tutte le 30 chiusure
   del gestore sono entro 9,5 minuti a 28 core; a 7 core (×1,45) stanno entro ~14 minuti. Una sola
   promozione invece di due.
2. **Poi, la riserva unica condivisa** (da realizzare dopo, disegno minimo):
   - *Chi decide:* il driver della campagna sul nodo (uno per lavoro da 28 core) tiene la lista dei
     bersagli in corso e dà a ciascuno un tetto di lavoratori P_i; regola deterministica e semplice:
     parti a 7, quando un bersaglio finisce i suoi core vanno al bersaglio in corso da più tempo,
     senza mai togliere core a un lavoro già partito (il tetto scende solo per i nuovi avvii).
   - *Come lo applica il gestore:* il file di tetto «fisico» già proposto in §13.5 (`processi P`,
     `memoria_gb G`), letto dal solo esecutore a ogni ammissione. CONFIG logica invariata (P = 28,
     finestra 168, sequenza fissa): niente riavvio e niente sessioni perse.
   - *Ripetibilità:* i lavori decisi, i fatti usati e il certificato della radice sono funzione della
     CONFIG e dei risultati, non dei core: lo dice il gestore (sequenza fissa) e lo conferma
     `confronto.json` (6 certificati identici fra 7, 14 e 28 core con riavvii). Cambia solo il tempo.
   - *Memoria:* G_i proporzionale a P_i, somma ≤ 160 GiB; il modello di memoria del gestore già
     sospende sessioni sotto il suo limite. Misurato: 4 bersagli a 7 core 90 GiB, 1 a 28 core 140 GiB.
   - Serve una modifica al gestore (la lettura a caldo del tetto): fuori da `campagna/`.

### 17.2 Composizione

Non ancora provata sul cluster. In 37070 tre sorelle sono rimaste aperte dopo 3 minuti. In 37072 il
passo è stato **saltato** («saltato composizione-bersaglio: caso peggiore 150 min»): il bersaglio è
stato richiuso in 88 s, poi la guardia del tempo chiedeva 10 + 7 × 20 = 150 minuti (sette sorelle al
gestore fino a 20 minuti) e la finestra data al passo era di 150 minuti in tutto, di cui ne
restavano 148: errore mio di margine (finestra uguale al caso peggiore). Lanciato un solo
completamento mirato, **37074.\<login-node>** (etichetta `campagna2`, 240 minuti, solo la composizione,
`campagna/cluster/composizione_misura.sh`). **Esito di 37074** (cpu04, 52 minuti): bersaglio
richiuso in 88 s e importato con il controllo; nel padre vero (8 uscite) 3 chiuse dai lavori
singoli, 2 sorelle chiuse dal gestore entro 20 minuti, **2 sorelle ancora aperte dopo 20 minuti
ciascuna**: `componi` rifiuta di nuovo, giustamente. **La composizione con un'uscita del gestore
resta provata solo in locale** (prove `test_certificato_con_gestore`,
`test_gestore_vero_chiude_nel_ventaglio`, controllore non modificato); tempo e memoria del controllo
finale sul cluster non sono misurati. Il padre di AW_21_22_02 è una scelta sbagliata per questa
prova: due sorelle sono dure. Per chiuderla serve un sotto-scheletro scelto per essere chiudibile
(per esempio un ventaglio già riuscito di 37072, C028 o C036: 70 e 99 uscite, di cui 7 e 5 chiuse
dal gestore entro 10 minuti); non lanciato.

### 17.3 Ripiego: i 10 ventagli (37072, soglia 15 minuti, gestore riparato)

| ventaglio | uscite | chiuse dal singolo | oltre 10⁸ | chiuse dal gestore ≤ 15 min | oltre 15 min | non provate | esito | CPU (core-s) |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| C000 | 19 | 19 | 0 | 0 | 0 | 0 | riuscito | 663 |
| C017 | 26 | 26 | 0 | 0 | 0 | 0 | riuscito | 196 |
| C019 | 25 | 25 | 0 | 0 | 0 | 0 | riuscito | 727 |
| C020 | 23 | 23 | 0 | 0 | 0 | 0 | riuscito | 337 |
| C028 | 70 | 63 | 7 | 7 | 0 | 0 | riuscito | 17 356 |
| C036 | 99 | 94 | 5 | 5 | 0 | 0 | riuscito | 17 118 |
| C011 | 33 | 12 | 21 | 2 | 1 | 18 | fallito | 32 648 |
| C021 | 19 | 7 | 12 | 2 | 1 | 9 | fallito | 22 677 |
| C039 | 59 | 46 | 13 | 12 | 1 | 0 | fallito | 34 175 |
| C044 | 56 | 25 | 31 | 2 | 1 | 28 | fallito | 22 969 |
| **totale** | **429** | **340 (79%)** | **89** | **30** | **4** | **55** | **6 su 10** | **148 866** |

- Le 30 chiusure del gestore stanno **tutte entro 9,5 minuti** (mediana ~3 minuti, CPU mediana
  2 074 core-s); le 4 uscite oltre soglia erano aperte a 15 minuti. Nessuna uscita persa.
- **Nuovi fallimenti per ripiego.** Osservati: 4 su 10 ripieghi (0,4: il ventaglio si ferma al primo).
  Stima del conto completo: fra le uscite date al gestore 4 su 34 superano 15 minuti (12%); un
  ventaglio ha in media 8,9 uscite oltre 10⁸; quindi **≈ 1,0 uscite oltre soglia per ripiego**
  (0,6–1,5 con l'incertezza di 4 casi su 34), **concentrate**: C044 e C011 hanno 31 e 21 uscite oltre
  10⁸, i 6 ventagli riusciti al più 7. Il vecchio conto (~1,4 a 15 minuti) era fatto con la
  configurazione sbagliata. Per la regola conta la probabilità che un ventaglio riesca: **0,6**; con
  M mosse indipendenti un nodo trova un ventaglio buono dopo 1,7 tentativi in media.
- **Costo:** ventaglio riuscito 196–17 356 core-s (mediana ~700: 4 su 6 chiusi dai soli lavori
  singoli); fallito 22 677–34 175 core-s, di cui ~6 000–20 000 per l'uscita che arriva a 15 minuti.
- **Fase 1:** 62 core-s per uscita in media (26 815 core-s per 429 uscite, lavori fino a 10⁸).
- **Core fermi:** fase 1 dei ventagli 29–85% (ventagli di 19–99 uscite su 24 posti: la coda del
  ventaglio aspetta il lavoro più lungo); gestore 57% (le chiusure in 2–4 minuti a 28 core usano
  pochi core: stesso fatto di 17.1).
- **Prima di dare un ventaglio al gestore, guardare la fase 1:** i 4 ventagli falliti avevano 12–31
  uscite oltre 10⁸, i 6 riusciti 0–7. Ordinare le mosse alternative per numero di uscite oltre 10⁸
  dopo l'assaggio in fase 1 (invece che solo per punteggio del libro) eviterebbe quasi tutti i
  fallimenti di questa misura. È una modifica di politica da decidere (16.1, punto 2).

### 17.4 Soglia iniziale e `raddoppio_avanza`

- **`soglia0` = 30 minuti (proposta).** 37072: nessuna chiusura fra 9,5 e 15 minuti (34 casi). 37061
  (gestore riparato, 21 bersagli finiti): 15 chiusi entro 15 minuti, 18 entro 30, poi **vuoto fra 24 e
  78 minuti** (78, 115, uno aperto a 200). Qualunque soglia fra 24 e 78 chiude lo stesso insieme;
  30 è il bordo basso, quindi il costo più piccolo di un'uscita che fallisce. Rispetto a 15 chiude 3
  bersagli su 21 in più (14%), cioè 3 ripieghi in meno ogni 21 uscite al gestore, al prezzo di 15
  minuti in più solo per le uscite che falliscono comunque (~13%). Con il raddoppio 30 → 60 non
  aggiunge nulla (vuoto fino a 78): `giri 3` (30/60/120) o una seconda soglia di 120 è equivalente.
  Solidità: media; il vuoto viene da 21 + 34 uscite, del Nero e del Bianco, gestore riparato.
- **`raddoppio_avanza` = 0 (spento, proposta).** Le righe `radice` ci sono (5 605 righe), ma il pn
  della radice non scende in modo regolare: salta su e giù quando il grafo superiore si divide
  (esempi: 9 → 1 943 → 1 943; 93 → 9 → 33 995; 103 872 → 36 → 48 803). Delle 4 uscite oltre soglia
  solo una ha un pn che scende (473 → 315 → 62). Soprattutto **nessuna uscita è stata portata oltre
  i 15 minuti**, quindi non si sa quali avrebbero chiuso con il raddoppio: il criterio non è
  verificabile con questi dati. Solidità: bassa; per tararlo servirebbe ritentare le uscite oltre
  soglia a 30 e 60 minuti (le 4 di 37072 sono note) e confrontare con le righe `radice`.

### 17.5 Stima per la campagna del Bianco (2 097 uscite, scheletro a costo minimo)

Ipotesi dichiarate: gestore riparato; 20% delle uscite oltre 10⁸ (37072: 20,7%; §6.3: 417) → ≈ 430
al gestore (340–620); `soglia0` 30; quota oltre 30 minuti 12–14% (37061, 37072) → ≈ 55 uscite
(35–90); per ognuna: la corsa a 30 minuti, poi il ripiego (70% dei padri ha ≥ 2 mosse: in media 1,7
ventagli da ~25 000 core-s), oppure il raddoppio a 60/120 (30% dei padri ha una sola mossa: fino a
~150 000 core-s); chiusure entro 30 minuti in media 2 000–5 000 core-s; fase 1 62 core-s per uscita.

| parte | core-ore (CPU) centrale | forchetta |
|---|---:|---:|
| fase 1 (2 097 uscite) | 36 | 30–60 |
| gestore, uscite chiuse entro la soglia | 400 | 250–700 |
| uscite oltre la soglia, ripieghi e raddoppi | 1 550 | 500–4 000 |
| **totale** | **≈ 2 000** | **≈ 800–4 800** |

Con l'uso dei core misurato (~70%: 29% fermi) servono ≈ 2 900 core-ore assegnate (1 100–6 900). Con
4 lavori da 28 core (2 688 core-ore al giorno): **≈ 1,1 giorni di calcolo** (0,4–2,6). In calendario
vanno aggiunti: le catene di raddoppio (un'uscita 30 → 60 → 120 minuti è sequenziale), i passi di
ripiego sul portatile fra un giro e l'altro, la coda PBS e il controllo finale su un nodo (§13.3:
4,5–18,5 ore). **Ordine di grandezza: 2–4 giorni di calendario per il Bianco.** La parte oltre la
soglia (13% delle uscite al gestore) fa circa tre quarti del conto ed è la più incerta (4 casi su 34
e 3 su 21).

Le tre cose che più la riducono:

1. **Il ripiego guidato dalla fase 1**: assaggiare i ventagli alternativi con i lavori singoli (62
   core-s per uscita) e dare al gestore prima quello con meno uscite oltre 10⁸; in 37072 avrebbe
   evitato i 4 ventagli falliti (−30% circa sulla parte oltre soglia).
2. **Pochi core ai bersagli rapidi**: l'87% delle uscite al gestore chiude in pochi minuti usando il
   10–50% di 28 core; a 7 core gli assegnati scendono del 64% (17.1). Gradini 7 → 28 subito, riserva
   condivisa poi.
3. **La soglia nel vuoto (30 minuti) e il raddoppio solo dove serve**: meno ripieghi e meno stati
   parcheggiati; i ventagli grossi (oltre ~100 uscite) vanno evitati o rinviati.

## 18. Decisioni del 18 novembre e misure in corso

### 18.1 Decisioni realizzate

- **Gradini:** `campagna/scala.py` senza `--gradino` usa `7,4,15,38` poi `28,1,100,160` (un solo
  gradino piccolo di 15 minuti, poi 28 core: una promozione sola). Resta parametrico.
- **Ripiego a soglia:** `soglia0` predefinita **30** minuti (giri 4: 30/60/120/240),
  `raddoppio_avanza` **spento** (0).
- **Riserva unica condivisa: solo il lato `campagna/`** (`campagna/libcampagna/tetto.py`). Il file
  `tetto.txt` sta accanto allo stato del gestore (mai dentro), scritto in modo atomico:
  `TETTO 1` / `processi P` / `memoria_gb G`. Lo scrive il driver del nodo; `ripartisci(attivi)`
  divide i 28 core di un lavoro in ordine di avvio (7 a testa, il resto al più vecchio, memoria in
  proporzione). Con CONFIG `tetto 1` la guida passa `--tetto <file>` a `dama_gestore esegui`
  (opzione che il gestore oggi **non** ha: spento per difetto). Il gestore dovrà leggerlo a ogni
  ammissione. Prova con un gestore finto che lo legge: vede il valore iniziale e il cambio a metà
  corsa (`test_tetto_letto_dal_gestore_finto`).
- **Ordine delle mosse per assaggio** (CONFIG `ordine_mosse assaggio`, **spento** per difetto:
  `libro`, la regola dell'utente). Quando un ventaglio fallisce, `soglia` ricostruisce il ventaglio
  di ogni mossa del nodo (cache in `ripiego/ventagli/`), scrive le uscite non ancora provate in
  `assaggio.txt` e aspetta; `esegui --fase 1` le lavora con i lavori singoli; al passo `soglia`
  successivo la mossa non ancora provata in questo giro con **meno uscite oltre il lavoro singolo**
  va prima (a pari numero: ordine del libro). Prova `test_ordine_per_assaggio`: dopo a1 fallita,
  a3 (0 uscite dure) passa davanti ad a2 (2), a2 non arriva mai al gestore.
- Prove locali: **43 verdi** (10 originarie, 20 di Sol, 13 del ripiego).

### 18.2 I due ordini sui 10 ventagli di 37072

| | ordine del libro (misurato) | ordine per assaggio |
|---|---|---|
| ventagli falliti | 4 su 10 | non misurabile da 37072 (vedi sotto) |
| uscite oltre 10⁸ nei ventagli | riusciti 0–7, falliti 12–31 | si sceglie il minimo fra le mosse del nodo |
| costo di un fallimento | 23 000–34 000 core-s | — |
| costo dell'assaggio | — | ~62 core-s per uscita: con 4 mosse da ~35 uscite ≈ 8 700 core-s per nodo |

37072 ha misurato solo la seconda mossa di ogni nodo: per dire quanti fallimenti l'assaggio
avrebbe evitato servono le uscite oltre 10⁸ delle **altre** mosse dei 4 nodi falliti (5, 3, 5 e 5
mosse ammesse). Quello che i dati dicono: nei 10 ventagli il numero di uscite oltre 10⁸ separa quasi
del tutto riusciti (≤ 7) e falliti (≥ 12; C039 ne aveva 13 e ha chiuso 12 uscite prima di cadere).
L'assaggio di un nodo costa circa un terzo di un ventaglio fallito: conviene se evita un fallimento
almeno ogni tre nodi. Misura che lo decide (non lanciata): fase 1 sulle altre mosse dei 4 nodi
falliti, circa 500 uscite, ~30 000 core-s, una ventina di minuti su un nodo.

### 18.3 Misure lanciate

- **A, composizione sul cluster** (`campagna/cluster/composizione_ventaglio.sh`): **37075.\<login-node>**,
  etichetta `composizione`, cpu02 (nessun altro lavoro), 240 minuti. Ventaglio **C028** di 37072
  (70 uscite: 63 chiuse dal lavoro singolo, 7 dal gestore entro 8 minuti), foglie in **binario**
  (`--formato binario` anche ai lavoratori del gestore), uscite al gestore fino a 60 minuti,
  `componi` con controllo nella cartella della sola chiusura, poi il controllo finale rifatto a mano
  con la richiesta esplicita sotto `/usr/bin/time -v`. Risultato in `composizione.json` (verdetto,
  file binari e testo, byte, tempo e memoria del controllo); se `componi` rifiuta, il motivo è in
  `componi.log`. Archivio della chiusura: `/scratch_local/<user>/dama/campagna/composizione/`.
  Ritiro: `scripts/cluster/sol_ritira.sh composizione 37075`.
- **B, ripresa delle uscite oltre soglia** (`campagna/cluster/ritenta_misura.sh`):
  **37076.\<login-node>**, etichetta `ritenta`, cpu03 (un lavoro di un altro utente già presente), 420
  minuti. Le 4 uscite oltre 15 minuti di 37072 e le 2 sorelle aperte di 37074. Gli stati di quei
  lavori erano in SCRATCH e non ci sono più: il primo giro li ricostruisce fino a 15 minuti (gestore
  deterministico), poi **ripresa dallo stato parcheggiato** fino a 30 e 60 minuti cumulati, giro per
  giro. Per uscita e giro: chiusa o no, minuti, CPU, byte parcheggiati, `stato_ripreso`, righe
  `radice` (`<nome>.radice.tsv`). Ritiro: `scripts/cluster/sol_ritira.sh ritenta 37076`.

## 19. Decisioni dell'utente del 18 novembre e confronto delle regole di ripiego

### 19.1 Decisioni dell'utente realizzate

- **Pavimento −3 confermato** (nessun cambiamento).
- **Un nodo in fondo ai giri continua**: `giri` predefinito **0 = nessun limite**; la soglia continua a
  raddoppiare (30, 60, 120, 240, 480, 960 … minuti cumulati), il nodo non si ferma mai.
  `giri N > 0` resta disponibile. Prova `test_decisioni_del_18_novembre` (al decimo giro la regola
  dà ancora il passo successivo, soglia 30 · 2¹⁰).
  **Che cosa cambia nella terminazione (§16.2):** con `giri 0` la regola non ha più un limite di passi
  per costruzione: un'uscita che non chiude mai fa raddoppiare la soglia del suo nodo senza fine. Si
  ferma per tempo o per budget, decisi da chi coordina; il conto dei passi resta finito per ogni
  soglia massima data (giri × mosse).
- **Ordine delle mosse:** la regola da adottare la decide la misura di 19.2 (S-libro contro
  S-assaggio; ordine per assaggio realizzato in §18.1, spento per difetto).
- **Core presi e restituiti in corsa:** il lato gestore è affidato a Sol; `tetto.py` è il contratto di
  partenza, nient'altro cambiato.

**Piano del disco a soglie lunghe.** Misure della ripresa (37076, gestore riparato): stati
parcheggiati a 15 minuti 0,14–1,20 GB, a 30 minuti 0,66–3,70 GB (R_C021: 3,7 GB, ≈ 120 MB/min, il
massimo visto; gli altri 22–35 MB/min). Con soglie illimitate un'uscita aperta a T minuti occupa
tipicamente 0,02–0,035·T GB e al più ~0,125·T GB: a 240 minuti 5–8 GB (≤ 30), a 480 10–17 GB
(≤ 60), a 960 19–34 GB (≤ 120). Quante arrivano lì: dei bersagli del gestore riparato 1 su 21 era
aperto a 200 minuti (37061), 3 su 21 oltre 30. Per il Bianco (≈ 430 uscite al gestore): ≈ 20 oltre
240 minuti, ≈ 5–10 oltre 480. Parcheggio a regime: ≈ 0,3–0,5 TB tipico, ≈ 1,5–2,5 TB nel caso
peggiore (≤ 8,7 TB del disco di un nodo). Regge, con due condizioni: `parcheggio_gb` sotto il disco
libero del nodo (le uscite più costose da rifare restano, le altre ripartono da zero) e le uscite a
soglie lunghe sempre sullo stesso nodo (`frammenta --per-nodo`), perché un trasporto di 20–100 GB fra
nodi non c'è.

### 19.2 Confronto delle tre regole (dichiarato prima del lancio)

**Regole.** S-libro (soglia, mosse per punteggio del libro, la regola dell'utente); S-assaggio (soglia,
mosse ordinate dalle uscite oltre 10⁸ dopo i lavori singoli sui ventagli); V (la regola precedente:
vietare l'uscita, programmazione dinamica del libro con `--locale`, solo sotto il nodo).

**Casi.** Nodi di X del Bianco con almeno 3 mosse ammesse dentro il pavimento −3: **167 su 540
(31%)**. Solo lì S-libro e S-assaggio possono differire (con 2 mosse, dopo il primo fallimento resta una
sola alternativa); V può differire ovunque. Presi 10 casi (`campagna/strumenti/prepara_regole.py`,
dati del libro ignorati da git): i 3 nodi di 37072 la cui uscita resta aperta anche a 30 minuti in
37076 (C011, C021, C044: partenza = la seconda mossa, quella fallita), SAW_21_22_044 e
SAW_17_18_032 (uscite dure dei piloti), e 5 nodi del campione (C028, C036, C039, C052, C056: partenza =
la mossa dello scheletro). Ventagli di partenza di 8–108 uscite.

**Svolgimento** (`campagna/cluster/regole_misura.py`). Per ogni caso: una **base comune**, contata a
parte (fase 1 sul sotto-scheletro, poi il gestore un'uscita alla volta fino alle prime uscite oltre
30 minuti, al più 45 minuti); se nessuna uscita supera la soglia il caso è vuoto (le regole
coincidono). Poi tre copie identiche della base (registro, pozzo, stati parcheggiati) e ogni regola
lavora a passi fino a: **RISOLTO** (tutte le uscite dello scheletro corrente con certificato
accettato), **BUDGET** o **BLOCCATO** (nessun passo possibile; per V: nessuno scheletro evita le
vietate). Il ricostruttore è lo stesso libro, sul nodo (numpy c'è: lavoro di prova 37078).

**Budget uguale per le tre regole, dichiarato:** soglia 30 minuti; per regola e caso **50 000
core-secondi** e **60 minuti di parete** (si controlla fra un passo e l'altro: un passo può superarlo,
il superamento è nei risultati); base fino a 45 minuti. I casi vanno uno alla volta, le tre regole di
un caso una dopo l'altra: la fine del lavoro taglia casi interi, mai una regola sola.

**Misure per regola e caso:** risolto o no; core-secondi fino alla risoluzione (tutto: lavori singoli
compreso l'assaggio, lavori buttati, gestore, pianificazione e ricostruttore); minuti di parete;
uscite nuove generate; nuovi fallimenti (corse del gestore finite oltre soglia o ferme, uscite perse);
passi.

**Regola di decisione (dichiarata prima del lancio).** Con 6–10 casi validi:
1. una regola è **migliore** se risolve, entro il budget, almeno **2 casi in più** dell'altra;
2. altrimenti, sui casi risolti da entrambe, se costa meno in core-secondi in almeno **5 casi su 6**
   (o 6 su 7, 7 su 8 …: test del segno, una coda, p ≤ 0,11) **e** il rapporto mediano dei core-secondi
   è almeno **1,5**;
3. altrimenti le due regole sono **non distinguibili con questi casi** e si tiene la regola
   dell'utente (S-libro), che termina per costruzione con un limite di giri e cambia il meno possibile.
Differenze più piccole di un fattore 1,5 non sono considerate reali: un solo caso fallito a 30 minuti
vale ~20 000 core-secondi, quanto metà del budget.

**Lanciato:** **37083.\<login-node>**, etichetta `regole`, cpu04 (vuoto), 28 core, 1800 minuti, 190 GB.
Ritiro: `scripts/cluster/sol_ritira.sh regole 37083` (risultati in `regole.json`, anche parziali).
Prova locale dell'intera catena (libro vero, gestore finto, soglie di secondi) passata per le tre
regole.

### 19.3 Composizione sul cluster (37075)

Ventaglio C028: 70 uscite (63 lavoro singolo, 7 gestore), foglie binarie; **certificato unico
`VALIDO` dal verificatore non modificato** nella cartella con la sola chiusura: 106 file (98 binari,
8 di testo), 1,23 GB, controllo finale 137 s, 7,0 GB di RSS massimo.

### 19.4 Memoria e tempo del controllo finale

Dal codice (`verify/src/cert_check.cpp`, sola lettura): il controllore tiene aperti **tutti** i
certificati della chiusura (`opened_`) fino alla fine; un certificato di testo sta tutto in memoria
(righe, record, indici), uno binario solo con l'indice delle prime chiavi dei blocchi e i riferimenti,
più una cache di blocchi comune (256 MiB, `--memoria`). Il database è mappato in sola lettura.

Misura (lavoro piccolo **37082**, cpu02, sulla chiusura di 37075 conservata sul disco del nodo; picchi
da `smaps_rollup`):

| principale | secondi | RSS (GB) | di cui pagine di file pulite (GB) | memoria propria, anonima (GB) |
|---|---:|---:|---:|---:|
| composizione (70 uscite, 106 file, 1,23 GB) | 137 | 6,68 | 6,13 | **0,59** |
| idem con `--memoria 64` | 137 | 6,52 | 6,13 | **0,44** |
| chiusura di un'uscita del gestore (7 casi) | 1,5–26 | 0,37–3,73 | 0,32–3,45 | 0,06–0,31 |
| foglia binaria di 44–72 MB (4 casi) | 5,7–8,7 | 1,08–1,34 | 0,95–1,20 | 0,14–0,15 |

- I 7 GB di RSS sono quasi tutti **pagine del database e dei file lette e rimaste mappate** (pulite,
  recuperabili dal sistema): crescono con la parte di database toccata, non sono memoria del
  controllore. La memoria propria è 0,44–0,59 GB per 70 uscite: cresce con i file tenuti aperti
  (~0,3 GB per GB di pacchetto binario, più 0,06 GB fissi).
- Tempo: ~9 MB/s di pacchetto (137 s per 1,23 GB), lineare nei byte.
- **Bianco, 2 097 uscite:** il pacchetto binario stimato è 80–120 GB (§8.3 in testo × 0,6 del binario,
  §15.4) → memoria propria **≈ 25–40 GB**, pagine di file fino alla dimensione del database toccato
  (≤ 118 GB, recuperabili); controllo **≈ 2,5–4 ore** a 9 MB/s. Sta in un lavoro da 28 core e 190 GB.
  Se il pacchetto restasse in testo la memoria propria sarebbe 3–5 volte più grande (il testo si tiene
  tutto in memoria): **foglie binarie obbligatorie** per il pozzo della campagna.
- **A pezzi?** Non serve per memoria né per tempo. Il controllo finale resta uno solo (la CLI accetta
  un principale e rilegge tutta la chiusura, §13.3). Si possono controllare le uscite in anticipo e in
  parallelo (come fa già la guida quando una chiude) per trovare presto un certificato rotto, ma non
  sostituiscono il controllo finale unico. Nessuna modifica al verificatore.

## 20. Confronto delle regole interrotto, decisioni dell'utente, secondo stadio con il lavoratore parallelo (18 novembre)

### 20.1 I parziali di 37083 e perché è stato fermato

Il coordinatore ha fermato 37083 dopo 7 ore, per decisione dell'utente: un **lavoratore parallelo**
(più core dentro un solo lavoro, tabella condivisa; rami `astra/parallela` e `opus/indagine-par`, nota
`docs/INDAGINE_PAVIMENTO_PARALLELA.md` di quel ramo) chiude le uscite dure come lavoro unico molto
prima del gestore. Con quello il ripiego scatterebbe più di rado e su uscite diverse: il confronto con
il gestore di oggi non risponde più alla domanda giusta.

Fatti 2 casi su 10 (C011 completo, C021 senza V):

| caso | base comune (core-s / min) | regola | core-s | min | uscite risolte / dello scheletro | uscite nuove | esito |
|---|---|---|---:|---:|---|---:|---|
| C011 | 54 183 / 48 | S-libro | 53 656 | 48 | 111 / 126 | 120 | budget |
| | | S-assaggio | 56 869 | 47 | 84 / 104 | 81 | budget |
| | | V | 71 972 | 82 | 27 / 35 | 204 | budget (un passo lungo oltre il tetto) |
| C021 | 44 657 / 39 | S-libro | 47 364 | 62 | 70 / 81 | 73 | budget |
| | | S-assaggio | 53 281 | 76 | **139 / 140** | 132 | budget |
| | | V | — | — | 4 / 10 all'arresto | — | interrotto |

Lettura onesta:
- **Nessun caso risolto da nessuna regola**: per la regola di decisione dichiarata (19.2) i dati
  **non distinguono** le regole. Il budget di 50 000 core-s era troppo stretto: la sola base costava
  45 000–54 000 core-s, cioè ogni regola aveva il prezzo di una base sola per finire.
- In entrambi i casi **l'uscita oltre soglia aveva il padre di X sotto il nodo del caso**, non il nodo
  stesso: la regola a soglia ha cambiato mossa lì (C011: un nodo con 2 mosse, poi un secondo con 4;
  C021: un nodo con 3 mosse). Il criterio «almeno 3 mosse nel nodo del caso» non bastava: va chiesto al
  padre di X dell'uscita che fallisce.
- Dove l'ordine conta (C021, padre con 3 mosse) S-assaggio ha saltato la mossa con 20 uscite oltre
  10⁸ e ha preso quella con 6: il suo ventaglio è riuscito e al budget restava **una** uscita da
  chiudere su 140; S-libro aveva preso la mossa con 20 e ne restavano 11 su 81. È un caso, coerente con
  §17.3 (ventagli con poche uscite oltre 10⁸ riescono), non una prova.
- V cambia di più: su C011 7 ricostruzioni, 204 uscite nuove, sotto-scheletro finale di 35 uscite
  (la programmazione dinamica ha cambiato il nodo del caso e quelli sotto più volte).
- Il costo misurato contiene il ricostruttore sul nodo (circa 15 s di CPU per ricostruzione): poco
  rispetto ai 50 000 core-s.

### 20.2 Decisioni dell'utente

- **Scheletro a costo minimo anche per il Nero** (≈ 1 171 uscite al gestore invece di 2 114 dello
  scheletro attuale; motivo dell'utente: stima più stretta, e la ricerca parallela affronta proprio le
  posizioni difficili).
- **Pavimento −3** (confermato).
- **Raddoppio senza limite** (`giri 0`, §19.1).
- **Riserva di core spenta** (`tetto 0`; il lato gestore è di Sol, §19.1).

### 20.3 Secondo stadio alternativo: «uscita oltre 10⁸ → un lavoro parallelo unico» (progetto)

Solo progetto e interfacce: il lavoratore parallelo non è ancora consolidato (memoria alta, esito non
ripetibile da corsa a corsa, accettato dall'utente). Niente codice che dipenda dai suoi dettagli.

**Che cosa è oggi, da `tools/par/pilot.py` e dalla nota.** È lo stesso comando dei lavori singoli,
`dama_solver risolvi --fen … --obiettivo … --modo indizi --db kingsrow2 …`, con in più `--threads N`,
tabella fissa grande (`--mib-tabella 32768–49152`), archivio (`--mib-archivio 40960–49152`),
`--max-secondi`, `--chiusura-finale no`. Scrive nella cartella `--uscita` gli stessi file del lavoro
singolo (`esito.txt` con `certificato <nome> … <impronta>`, `configurazione.txt`, `statistiche.txt`)
e un **certificato della radice binario, chiuso in sé** (senza lemmi non ha riferimenti: il pilota
lo controlla da solo con `dama_verify cert --richiesta …` e una cartella vuota), 306–719 MB nelle tre
uscite misurate. Il pilota impacchetta ogni corsa in un manifesto vincolato da hash (`COMMIT` →
manifesto con ingressi, risultato, file per impronta): una corsa ripetuta con gli stessi ingressi
rilegge lo stesso risultato invece di ricalcolarlo.

**Come entra nella campagna.**
- È un **lavoro singolo con un'altra riga di comando**: la guida lo lancerebbe con lo stesso schema
  della fase 1 (cartella `<id>.tmp` rinominata a lavoro finito, `codice`, `u/esito.txt`), lo stesso
  `raccogli1` (intestazione del certificato, controllo con il verificatore non modificato, poi il
  pozzo) e la stessa riga `ESITO`. Proposta di interfaccia (CONFIG, non realizzata): `stadio2`
  `gestore|parallelo`; `opzioni2p` (le opzioni del lavoratore parallelo, decise da chi lo consolida);
  `core2p` (thread per lavoro); `memoria2p_gb` (tetto dichiarato del lavoro); `secondi2p` (la soglia:
  `--max-secondi`). Nel registro: `ESITO <uscita> 2 <esito> …` con una nuova riga
  `PARALLELO <uscita> <core> <secondi> <impronta del manifesto>` (oppure fase `P`), così si distingue
  dal gestore e si sa quale pacchetto contiene il risultato.
- **Ripresa.** Il lavoratore parallelo non salva lo stato a metà ricerca: un lavoro ucciso si rifà da
  capo; un lavoro finito (cartella rinominata o manifesto con `COMMIT`) non si rifà mai, e la guida
  rilegge il risultato dal pacchetto, verificandone le impronte. L'esito di una corsa nuova può
  differire (non ripetibile): il registro tiene **il primo** esito accettato e basta.
- **Ripresa a soglia (regola dell'utente).** Senza stato salvato il raddoppio non riprende: una
  seconda corsa a soglia doppia ricomincia. Il costo totale di un'uscita sale da T a 2T al più
  (30 + 60 + 120 = 210 invece di 120). Si recupera se il lavoratore saprà rileggere il proprio archivio
  (`--archivio-leggi` esiste nel lavoratore per il gestore): domanda aperta.
- **Certificato unico.** Il certificato della radice è binario, nello stesso formato delle foglie della
  fase 1: il compositore lo cita con un `rif` come ogni altra uscita (già provato con foglie binarie:
  `test_dama_binario`, 37075). Nessun cambiamento al compositore né al verificatore. Se in futuro il
  lavoratore emettesse certificati figli o lemmi, la chiusura li porta come oggi quella del gestore.
- **Impacchettamento.** Memoria di picco ≈ tabella + 2 × archivio + 20–25 GB (l'archivio è tenuto
  due volte alla fusione): 64–68 GB con 32 GiB di tabella, 149–158 GB con 48 GiB. Dentro un lavoro PBS
  (≤ 28 core, ≤ 200 GB; un nodo ne tiene 2 da 190 GB: 56 core fisici, 503 GB):
  - uscite lente: **1 × 28 core, ~160 GB** per lavoro PBS;
  - uscite medie: **2 × 14 core, ≤ 85 GB ciascuna** (tabella 16 GiB, archivio ≤ 24 GiB);
  - uscite che si chiudono in pochi minuti: **4 × 7 core, ≤ 45 GB** (tabella 8 GiB, archivio ≤ 10 GiB).
  Regola di ammissione: Σ (tabella + 2 × archivio + 25 GB) ≤ memoria del lavoro; i thread per lavoro
  su core fisici distinti (lo fa già `pilot.measure`). Il passaggio fra le taglie è il gradino di
  §18.1 (un tentativo piccolo, poi uno grande), ma qui senza ripresa: il gradino piccolo va tenuto corto.
  Dato utile: SAB_21_22_117 a 7 core costa 3 600 core-s contro 35 500 del gestore (516 s di parete).
- **Che cosa resta al gestore.** Le uscite che il lavoro parallelo non chiude entro la sua soglia o il
  suo archivio (`archivio_pieno`, `IGNOTO`), dopo i raddoppi decisi; e le uscite con esito
  `PERDE_INDIZIO` del lavoratore parallelo, da confermare prima di vietarle. Il gestore resta il terzo
  stadio, con la regola di ripiego a soglia invariata.
- **Rifare la misura delle regole** con questo stadio: gli stessi 10 casi (`_libro_carico/regole`),
  ma con il caso definito dal **padre di X dell'uscita che fallisce** (20.1); base = fase 1 + lavoro
  parallelo a soglia; secondo stadio di tutte e tre le regole = lavoro parallelo; budget in
  **core-secondi assegnati** (core × parete: un lavoro parallelo tiene i suoi core) di almeno 3–4 volte
  il costo della base del caso (non un valore fisso); la stessa regola di decisione di 19.2. Il
  driver `regole_misura.py` cambia solo nel comando del secondo stadio.

**Domande aperte per chi consolida il lavoratore.**
1. Ripetibilità: si può avere almeno lo stesso **verdetto** su due corse con gli stessi ingressi (il
   certificato può differire)? Se no, quale variabilità dell'esito a soglia fissa (chiude/non chiude)?
2. Memoria: tetto sicuro dichiarabile in anticipo per (tabella, archivio, thread)? L'archivio tenuto
   due volte alla fusione si può evitare? Che cosa succede ad `archivio_pieno` (esito, certificato
   parziale)?
3. Ripresa: può salvare e rileggere il proprio archivio a fine corsa, per riprendere a soglia doppia
   invece di ricominciare?
4. Soglia: `--max-secondi` è sul tempo di ricerca o sul totale? La cornice seriale (fusione,
   estrazione, autoverifica, 25–36% della parete) è compresa?
5. Certificato: sempre un solo file binario chiuso in sé? Con `--certificati-figli` o lemmi, quali
   riferimenti e in che formato?
6. Esito `PERDE_INDIZIO` e `IGNOTO` del lavoratore parallelo: stesse semantiche del lavoro singolo?
7. Più lavori paralleli sullo stesso nodo: il tetto per core del §3 della nota (falsa condivisione,
   ~2–5 M esp/s per squadra) vale per squadra o per nodo? Due squadre da 14 rendono come una da 28?
8. Tabella: a 98–99,5% piena la velocità regge (nota §5b); per le uscite più lunghe serve più tabella o
   più archivio?

### 20.4 Stima di calcolo per Bianco e Nero (aggiornata)

Ipotesi comuni: §17.5 (fase 1, quota oltre 10⁸, quota oltre soglia, ripieghi). Colonna «parallelo»:
**ipotesi dichiarata** che il secondo stadio costi quanto il gestore diviso per il rapporto misurato in
core-secondi assegnati sulle **3 uscite, una corsa ciascuna** (SAB_21_22_117 6,0× a 28 core e ~10× a
7 core; SAB_21_22_061 6,2×; AW_23_24_35 9,1×): centrale **÷ 6**, forchetta **÷ 3 … ÷ 10**. Il Nero è
lo scheletro a costo minimo (3 912 uscite, ≈ 1 171 al gestore, 857–1 603), con lo stesso costo per
uscita al gestore del Bianco (2 000 − 36 core-ore per 430 uscite ≈ 4,6 core-ore) e la fase 1 di §13.5
(1,66·10¹¹ espansioni ≈ 70–125 core-ore). Core-ore **assegnate** (uso ~70%), 4 lavori da 28 core =
2 688 core-ore al giorno.

| | Bianco, gestore di oggi | Bianco, lavoro parallelo (ipotesi) | Nero costo minimo, gestore | Nero costo minimo, lavoro parallelo (ipotesi) |
|---|---:|---:|---:|---:|
| fase 1 (core-ore) | 50 (40–85) | 50 (40–85) | 135 (100–180) | 135 (100–180) |
| secondo stadio e ripieghi (core-ore) | 2 850 (1 050–6 800) | 475 (105–2 270) | 7 650 (2 180–25 350) | 1 275 (220–8 450) |
| **totale (core-ore assegnate)** | **≈ 2 900** (1 100–6 900) | **≈ 525** (150–2 350) | **≈ 7 800** (2 280–25 600) | **≈ 1 400** (300–8 700) |
| **giorni di calcolo, 4 × 28 core** | **≈ 1,1** (0,4–2,6) | **≈ 0,2** (0,06–0,9) | **≈ 2,9** (0,8–9,5) | **≈ 0,5** (0,1–3,2) |
| controllo finale (un nodo, §19.4) | 2,5–4 h | 2,5–4 h | 4,5–7 h | 4,5–7 h |

Che cosa pesa sulla colonna «parallelo»: tre uscite e una corsa ciascuna (variabilità di 1,6× nelle
espansioni fra corse); la memoria (le uscite lente prendono un lavoro PBS intero); la mancanza di
ripresa (il raddoppio costa fino a 2× di più); e il ripiego, che dovrebbe scattare molto più di rado
ma non è misurato con questo stadio. Il calendario resta dominato da coda, giri di ripiego e controllo
finale: **1–2 giorni per il Bianco, 2–4 per il Nero** con il lavoro parallelo, contro 2–4 e 4–10 con il
gestore.

### 20.5 Aggiornamento del progetto (decisioni dell'utente e del coordinatore, 18 novembre)

Questa parte sostituisce, dove diverso, 20.3 e 20.4. Solo progetto: nessun codice che dipenda dal
lavoratore parallelo, ancora in consolidamento.

**Decisioni registrate.**
1. **Verifica per uscita, opzione B** (dell'utente; `docs/VERIFICA_E_AVVIO.md` §6 e §8 del ramo
   `opus/seriale-verifica`): ogni uscita resta verificata **per intero** dal verificatore non
   modificato, ma in sottofondo; il nodo passa subito all'uscita successiva. Scartate la verifica a
   pezzi (lascia la «colla» in cima scoperta fino al controllo finale) e l'assenza di verifica per
   uscita (un errore si vedrebbe solo dopo giorni, al controllo finale).
2. **Il lavoro è finito quando compare `esito.txt`** (scritto per ultimo, sincronizzato, rinominato;
   completo quando la sua ultima riga `impronta` coincide con lo SHA-256 delle righe precedenti), non
   quando il processo esce: 4–8 s in meno per uscita.
3. **Verificatore invariato** (nessuna compilazione `native`); in ogni verifica per uscita
   `--memoria 4096` (opzione del verificatore non modificato).
4. **Tabella da 48 GiB** per le uscite lente; picco misurato 102–105 GB per lavoro, di cui ~20 GB sono
   pagine del database (condivise fra i processi del nodo); resta un transitorio di fusione fino a
   ~+29 GB per ~40 s (nota `INDAGINE_PAVIMENTO_PARALLELA.md` §10.1).
5. **`--indice-db`** su ogni lavoro parallelo (avvio da 2,1 a 0,1 s), scelta del coordinatore.

**Registro e ripresa con l'opzione B (interfaccia per la guida).**
- Nuovo stato di un'uscita, **`chiusa_da_verificare`**: c'è `ESITO <uscita> … NON_PERDE <impronta> …`
  scritto appena `esito.txt` è completo, ma non ancora `VERIFICA <impronta> VALIDO`. Le uscite
  `risolta_*` restano solo quelle con `VALIDO` (oggi `Stato.prova()` richiede già il `VALIDO`: la regola
  non cambia, cambia solo l'ordine nel tempo). Il controllo dell'intestazione (tipo, obiettivo,
  radice) si fa subito, prima di scrivere l'`ESITO`.
- Una coda di verifiche in sottofondo per nodo (un processo alla volta, un core, `--memoria 4096`,
  1,4–4,4 GB): a ogni `VALIDO` la riga `VERIFICA` e il certificato nel pozzo; a un `NON_VALIDO` la riga
  `VERIFICA … NON_VALIDO`, l'uscita **torna aperta** (rilanciabile), il certificato resta in una
  cartella di diagnosi, e una riga nel riassunto la segnala.
- **Ripresa:** ogni uscita con `ESITO NON_PERDE` senza `VERIFICA` si riverifica all'avvio (il
  certificato è sul disco, vincolato dalla sua impronta); se il file manca, l'uscita torna aperta.
- **Chi aspetta il `VALIDO`:** la composizione, le decisioni del ripiego (un ventaglio riesce solo con
  tutte le uscite `VALIDO`), l'esportazione verso il controllo finale. Chi non aspetta: il lancio
  dell'uscita successiva sul nodo.
- Le uscite `chiusa_da_verificare` non si rilanciano (il risultato è sul disco), salvo `NON_VALIDO`.

**Impacchettamento (aggiornato).** Oggi da 14 a 28 core il guadagno è piccolo (SAB_21_22_117, mediane
di 3 corse: 263 s a 7 core, 149 s a 14, 163 s a 28; la velocità della squadra cresce del 9–16% da 14
a 28) finché l'accesso alla tabella condivisa non sarà riprogettato: **14 core per lavoro** è la scelta
efficiente; 7 per le uscite che si chiudono in pochi minuti. Memoria per lavoro = ~20 GB di pagine del
database **una volta per nodo** + parte propria (tabella + archivio + transitorio di fusione).

| taglia | core | tabella | picco proprio (senza DB) | per nodo intero (56 core fisici, 503 GB) | per lavoro PBS (28 core, ≤ 200 GB) |
|---|---:|---:|---:|---|---|
| uscita lenta | 14 | 48 GiB | 82–85 GB (+29 GB di transitorio per ~40 s) | **4 lavori** (4 × 14 core; 20 + 4 × 85 + 29 = 389 GB) | **1 lento + 1 medio**, oppure 1 lento + lavori singoli e verifiche sugli altri 14 core |
| uscita media | 14 | 24 GiB | 56–58 GB (+ transitorio) | 4 lavori | **2 lavori** (20 + 2 × 58 + 29 = 165 GB) |
| uscita rapida | 7 | 8–16 GiB | ≲ 30–40 GB | 8 lavori | **4 lavori** (20 + 4 × 35 + 29 = 189 GB) |

Regole: (1) Σ parti proprie + 20 GB + un transitorio di fusione alla volta ≤ memoria del lavoro (le
fusioni di due lavori lenti nello stesso lavoro PBS vanno sfalsate o evitate: 2 lenti da 48 GiB in 190
GB **non** stanno con il transitorio); (2) un core resta per la coda delle verifiche in sottofondo
(~1% dei core-secondi di un'uscita, 1,4–4,4 GB); (3) thread di un lavoro su core fisici distinti
(`pilot.measure` già lo fa). Con il limite di 4 lavori PBS per utente e 2 per nodo, la campagna tiene
**2 nodi**: fino a 8 uscite lente insieme a 14 core, o 16 rapide a 7.

**Uscite riferite ai numeri nuovi (nota §10–§11; una corsa dove non detto).**

| uscita | gestore di oggi (28 core) | lavoro parallelo | rapporto (core-s assegnati) |
|---|---:|---|---:|
| SAB_21_22_117 | 1 267 s | 149 s a 14 core / 163 s a 28 (mediane di 3) | **17×** a 14 core, 7,8× a 28 |
| SAB_21_22_061 | 4 686 s | 434–446 s a 28 core | **10,6×** |
| AW_23_24_35 | 5 715 s | 626 s a 28 core (una corsa) | **9,1×** |
| SAB_19_20_105 | **aperta a 200 min** (≥ 12 000 s) | **chiusa in 251 s** a 28 core (una corsa) | **≥ 48×** |

### 20.6 Stima di calcolo aggiornata (sostituisce 20.4)

Core-ore assegnate; 4 lavori da 28 core = 2 688 core-ore al giorno; fase 1 come in 20.4.

- **Bianco, gestore di oggi:** come 17.5 e 20.4: ≈ 2 900 core-ore (1 100–6 900).
- **Nero a costo minimo, gestore di oggi:** dal pilota (`docs/USCITE_DAL_LIBRO.md` §11.3, ramo
  `libro/uscite`), **non** dal costo per uscita del Bianco: **≥ 20 000 core-ore** per le uscite dure
  (forchetta 3 600–53 000), un **limite inferiore**, perché gli aperti a 200 minuti sono contati con la
  CPU già spesa; i due bersagli più cari pesano il 64% (88% nello scheletro attuale). Sono core-ore
  di CPU ricevuta (come nel pilota), non assegnate: per le uscite lunghe la differenza è ~15%.
- **Con il lavoro parallelo (ipotesi dichiarata):** il secondo stadio costa quanto il gestore diviso per
  il rapporto misurato in core-secondi assegnati; **4 uscite, 1–3 corse ciascuna**: centrale **÷ 10**,
  forchetta **÷ 6 … ÷ 17** (escluso il ≥ 48× di SAB_19_20_105, che è una corsa sola su un'uscita che il
  gestore non chiudeva).

| | Bianco, gestore | Bianco, parallelo (ipotesi) | Nero costo minimo, gestore | Nero costo minimo, parallelo (ipotesi) |
|---|---:|---:|---:|---:|
| fase 1 | 50 (40–85) | 50 (40–85) | 135 (100–180) | 135 (100–180) |
| secondo stadio e ripieghi | 2 850 (1 050–6 800) | 285 (60–1 130) | **≥ 20 000** (3 600–53 000) | **≥ 2 000** (210–8 800) |
| **totale (core-ore)** | **≈ 2 900** (1 100–6 900) | **≈ 335** (100–1 215) | **≥ 20 100** (3 700–53 200) | **≥ 2 150** (310–9 000) |
| **giorni di calcolo, 4 × 28 core** | **≈ 1,1** (0,4–2,6) | **≈ 0,12** (0,04–0,45) | **≥ 7,5** (1,4–20) | **≥ 0,8** (0,12–3,3) |
| controllo finale (un nodo) | 2,5–4 h | 2,5–4 h | 4,5–7 h | 4,5–7 h |

- **La coda potrebbe sparire.** Nel pilota del Nero le uscite aperte a 200 minuti pesavano il **64–88%**
  del totale. SAB_19_20_105 era una di queste e il lavoro parallelo l'ha chiusa in 251 s. Se anche le
  altre due aperte (SAB_21_22_178, GNB_19_20_134; in misura) chiudono così, il conto del Nero scende
  verso la sola parte dei chiusi divisa per il rapporto: ≈ 8 400 / 10 ≈ **850 core-ore**, cioè
  **≈ 0,3 giorni** di calcolo; il «≥» della colonna diventerebbe un valore, non un limite inferiore.
- Solidità bassa: 4 uscite, poche corse (l'esito del lavoratore parallelo non è ripetibile da corsa a
  corsa), nessun ripiego misurato con questo stadio. In calendario contano ormai di più la coda PBS,
  la verifica e il controllo finale (2,5–7 ore su un nodo) che il calcolo.

## 21. Il secondo stadio con il lavoro parallelo, realizzato (18 novembre)

Via libera del coordinatore a realizzare il progetto di §20 negli strumenti; la campagna resta **non
autorizzata**. Ramo `opus/indagine-par` (`e8c049d`: codice di Astra più correzioni misurate) unito senza
conflitti: il lavoro sul cluster compila `dama_solver_par` dagli stessi sorgenti.

### 21.1 Che cosa fa la guida (`campagna/libcampagna/parallelo.py`)

- **CONFIG** (spento per difetto: `stadio2 gestore`): `stadio2 parallelo`; `opzioni2p` (opzioni del
  lavoratore come il pilota `tools/par`: opzioni del laboratorio, `--mib-archivio 40960`,
  `--max-espansioni` alto, `--resoconto leggero`, `--chiusura-finale no`); per tentativo, separati da
  virgole: `core2p` (14,14), `tabella2p` in MiB (24576,49152), `secondi2p` (1200,2400), `picco2p_gb`
  dichiarato (80,110, pagine del database comprese); `memoria2p_gb` del lavoro (190); `db_pagine_gb` (20);
  `verifica_memoria_mib` (4096). `esegui --risolutore-par`, `--core-totali` (da `NCPUS`), `--indice-db`.
- **Un'uscita oltre il primo stadio** → `dama_solver_par risolvi --threads N --mib-tabella T
  --max-secondi S --indice-db F …`, cartella `parallelo/<impronta>-t<k>`; secondo tentativo con la
  taglia grande se il primo non chiude.
- **Fine a `esito.txt`**: il lavoro è finito quando `u/esito.txt` è completo (l'ultima riga `impronta` è
  lo SHA-256 delle righe prima); il lavoro successivo parte subito, il processo che esce si raccoglie
  dopo.
- **Ammissione:** Σ (picco − pagine del database) + pagine del database una volta ≤ `memoria2p_gb`, e
  Σ core ≤ core del lavoro − 1 (il core della verifica). Un lavoro solo parte sempre.
- **Verifica in sottofondo (opzione B):** controllo subito dell'intestazione (tipo, obiettivo, radice),
  poi `ESITO <uscita> P NON_PERDE <impronta>` = stato **`da_verificare`**; una coda di verifiche, un
  processo alla volta, verificatore non modificato con `--memoria 4096`; `VERIFICA … VALIDO` mette il
  certificato nel pozzo e rende l'uscita `risolta_parallelo`; `NON_VALIDO` **riapre** l'uscita (tentativo
  successivo), sposta la cartella in `diagnosi/`, scrive `rifiutati.txt` e una riga `RIFIUTATI` nel
  riassunto. Composizione, ripiego ed esportazione usano solo uscite con `VALIDO` (come prima:
  `Stato.prova` lo richiede).
- **Registro:** `PARALLELO <uscita> <tentativo> <core> <secondi> <impronta del pacchetto> <motivo>`; il
  pacchetto è lo SHA-256 dell'elenco dei file della cartella con le loro impronte (`pacchetto.txt`).
  `ESITO` accetta la fase `P`.
- **Ripresa:** una cartella con `esito.txt` completo e senza `ESITO P` si raccoglie (un lavoro finito non
  si rifà mai: l'esito non è ripetibile, il registro tiene il primo); una cartella senza `esito.txt`
  completo (lavoro ucciso) si cancella e il lavoro riparte da capo; ogni `ESITO P NON_PERDE` senza
  `VERIFICA` si verifica di nuovo (certificato vincolato dall'impronta; se manca: `NON_VALIDO
  certificato_perso`).
- **Al gestore:** uscite non chiuse dopo l'ultimo tentativo, `archivio_pieno` (dopo un tentativo),
  `PERDE_INDIZIO` del lavoro parallelo (un indizio da confermare, non un'uscita persa).
- **Ripiego a soglia:** la soglia è il tetto di tempo del lavoro (`--max-secondi` = soglia × 60), taglia
  del tentativo k (oltre l'ultima, si ripete l'ultima); un `IGNOTO` scrive `CORSA2 … APERTA` (un
  `PERDE_INDIZIO`: `FERMA`) e il pianificatore agisce come col gestore. **Senza stato salvato il
  raddoppio ricomincia da capo.** Dove si innesterebbe la ripresa: in `Stadio.argv_par` (un'opzione per
  rileggere l'archivio del tentativo precedente, se il lavoratore la avrà) e in `Stadio.cartella(u, k-1)`,
  che conserva quell'archivio.

### 21.2 Prove locali

`campagna/tests/test_parallelo.py` con un lavoratore parallelo **finto** (`lavoratore_par_finto.py`:
stessa riga di comando e stessi file; per chiudere usa il lavoratore seriale vero e scrive `esito.txt`
per ultimo; resta vivo qualche secondo dopo), verificatore e gestore veri:
- due uscite chiuse dal parallelo, il secondo lavoro parte **prima** che il primo processo esca;
  certificato unico `VALIDO` da solo con la sua chiusura; nessun lavoro rifatto al riavvio;
- certificato rotto → `NON_VALIDO`, uscita riaperta, file in `diagnosi/`, `rifiutati.txt`, il secondo
  tentativo chiude;
- due tentativi `IGNOTO` → gestore; `archivio_pieno` e `PERDE_INDIZIO` → gestore dopo un tentativo; il
  gestore vero chiude, composizione `VALIDO`;
- guida uccisa durante la verifica in sottofondo → al riavvio la verifica si rifà, il lavoratore no;
- guida uccisa durante un lavoro → cartella cancellata, lavoro rifatto da capo, un solo `ESITO P`;
- ammissione per memoria: due lavori insieme con 45 GB, uno alla volta con 35 GB;
- soglia come tetto di tempo (`--max-secondi`), `CORSA2 APERTA`.
**Rete rapida: 50 verdi** (10 originarie, 20 di Sol, 13 del ripiego, 7 del parallelo).

### 21.3 Prova sul cluster (lanciata)

**37174.\<login-node>**, etichetta `campagna2`, cpu03, 28 core, 240 minuti, 200 GB
(`campagna/cluster/composizione_parallela.sh`): ventaglio C028 (70 uscite; 63 dal lavoro singolo, 7
oltre 10⁸) con `stadio2 parallelo` e il lavoratore parallelo vero (taglia 14 core / 24 GiB, poi 14 / 48
GiB), foglie binarie, verifica in sottofondo, poi `componi` e il controllo finale rifatto a mano con
la richiesta esplicita. Ritiro: `scripts/cluster/sol_ritira.sh campagna2 37174`; risultato in
`composizione.json` (verdetto, chiusure del parallelo, righe `PARALLELO`, rifiutati).

### 21.4 Piano di lancio per il Bianco (da presentare all'utente; **non eseguito**)

**Forma.** Un solo nodo (con il database completo e libero: cpu03 o cpu04), un lavoro PBS alla volta da
28 core e 200 GB, etichetta `campagna2`, con `scripts/cluster/sol_campagna.sh` (cartella persistente
`$ARCHIVIO=/scratch_local/<user>/dama/campagna/campagna2`). Tutto sullo stesso disco: pozzo, stati,
cartelle dei lavori paralleli, immagine dell'indice del database, certificato finale; nessuna copia fra
nodi. Dentro il lavoro: fase 1 con 24 lavori singoli; poi il secondo stadio, **un lavoro parallelo da
14 core alla volta più la coda delle verifiche** (con 28 core e un core riservato due lavori da 14 non
entrano: per averne due insieme si usa `--core2p 13,13`); il gestore per quello che resta; il
pianificatore della regola a soglia con la copia del libro sul nodo.

**Calcolo atteso** (§20.6): ≈ 335 core-ore (100–1 215): con ~20 core usati in media **≈ 17 ore** (5–60);
più di un lavoro da 30 ore solo nel caso peggiore: si rilancia lo stesso comando e riprende.

**Disco:** pozzo in binario 80–120 GB (§19.4), cartelle dei lavori paralleli con i certificati (collegati
al pozzo, nessun doppione), stati parcheggiati del gestore solo per le uscite che gli arrivano (§19.1),
immagine dell'indice; la cartella di `campagna2` oggi ha il limite di prova di 45 GB nei driver di
misura: per la campagna serve il permesso di superarlo (stima ≤ 0,3 TB su 8,7 TB del disco del nodo).

**Comandi.** Sul portatile (WSL, dalla radice della copia), una volta:

```
nice -n 19 python3 -I -B campagna/campagna.py crea _libro_carico/campagna/W --scheletro _libro/scheletro_W.txt \
  --opzioni1 "$(python3 -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.FASE1)') --formato binario" \
  --stadio2 parallelo --core2p 13,13 --tabella2p 24576,49152 --picco2p-gb 80,110 --memoria2p-gb 190 \
  --ripiego soglia --soglia0 30 --giri 0 --minuti-fermo2 30
```

(`_libro/scheletro_W.txt` = lo scheletro a costo minimo, impronta `799ed7e3…05a0`; `_libro_carico/libro`
= la copia del libro per il pianificatore sul nodo, già preparata.) Poi da Git Bash, controllato
`grep -c $'\r' campagna/cluster/campagna_bianco.sh` = 0:

```
SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_campagna.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
scripts/cluster/sol_ritira.sh campagna2 <id>                        # anche a lavoro in corso
```

`campagna_bianco.sh` fa giri «esegui --fase 12 → soglia» finché il registro non cambia più, poi
`componi` nella cartella con la sola chiusura e il controllo finale esplicito dalla posizione iniziale
(`--memoria 4096`, tempo e memoria in `controllo_finale.time`). Lo stato è `$ARCHIVIO/W`; il riassunto e
il registro sono specchiati in `OUT` a ogni evento.

**Fermare e riprendere.** Il lavoro si può fermare in ogni momento (`qdel`, limite di tempo, nodo
perso): niente di accettato si perde (registro con `fsync` a ogni riga). Si riprende rilanciando lo
**stesso comando sullo stesso nodo**: i lavori singoli in volo si rifanno, i lavori paralleli finiti si
raccolgono, quelli uccisi si rifanno da capo, le verifiche mancanti si rifanno, gli stati del gestore
parcheggiati riprendono. Se il nodo non è più disponibile, il pozzo e lo stato sono sul suo disco: serve
il trasporto fra nodi (§9, non c'è) o si ricomincia altrove.

**Decisioni ancora dell'utente prima del via:** il nodo e il permesso di disco oltre i 45 GB di prova;
l'esito della prova 37174; `core2p` 13 o 14 (un lavoro parallelo o due insieme); la soglia iniziale
(30 minuti oggi, misurata col gestore: con il lavoro parallelo le chiusure misurate stanno sotto i 13
minuti, una soglia di 15–20 potrebbe bastare).

### 21.5 Difetto del lancio a `esito.txt`, corretto (tetto duro e guardia)

**C'era.** In `parallelo.py` un lavoro con `esito.txt` completo usciva subito dall'ammissione, anche se
il suo processo era ancora vivo (e con la sua memoria): il lancio successivo poteva sommarsi. La prova
nuova con **6 uscite e 2 corsie** (lavoratore finto che resta vivo 2 s dopo `esito.txt`) sul codice di
prima trova **6 processi vivi insieme** su 2 corsie; la prova con due uscite non poteva vederlo.

**Corretto** (`campagna/libcampagna/parallelo.py`):
- un processo che ha scritto `esito.txt` ma non è uscito resta **contato** (core e memoria dichiarata)
  finché non esce; il successivo parte solo se c'è margine, altrimenti aspetta l'uscita;
- si raccoglie a `esito.txt` **solo un `NON_PERDE`** (certificato e autoverifica sono scritti prima di
  `esito.txt`, che è l'ultimo file, scritto in modo atomico con nome temporaneo e `rename`); un `IGNOTO`
  o `PERDE_INDIZIO` si raccoglie solo a processo uscito: il lavoratore scrive i file del resoconto
  leggero anche al punto di arresto di una sessione che può riprendere (`output.cpp`, `LightFiles`),
  quindi un `IGNOTO` non è un segnale certo di fine finché il processo vive. Le cartelle sono sempre
  nuove (cancellate prima del lancio) e il lavoratore rifiuta una cartella già usata;
- **guardia** a ogni giro: se i processi vivi superano il tetto di core o di memoria, se i figli della
  guida che eseguono il lavoratore sono più delle corsie possibili, o se il carico del nodo supera
  `carico_massimo` (4) volte i core del lavoro, la guida ferma i lavori, scrive `GUARDIA: …` in
  `lanci.log` ed esce con errore.

**Prove:** `test_tetto_duro_con_piu_uscite_che_corsie` (intervalli di vita presi dal registro del
lavoratore finto: mai più di 2 vivi, e 2 usati), `test_guardia_ferma_la_guida`, e la prova a una corsia
ora controlla che il secondo lavoro parta **dopo** l'uscita del primo. **Rete rapida: 52 verdi.**

**37174 (prima della correzione).** 7 uscite al parallelo, una corsia (2 × 14 core > 27): dai campioni
dell'albero dei processi ogni 15 s, al più **5 processi** in tutto (tempo, guida, un lavoratore, il
verificatore, al più un lavoratore in uscita) e **carico massimo 13,9** sui 28 core; picco PSS 52,8 GB.
Al più due lavoratori vivi insieme per pochi secondi, nessun danno: i lavori erano brevi (41–325 s) e
uno solo per corsia. Il risultato vale: **certificato unico `VALIDO`** dal verificatore non modificato,
70 uscite (63 dal lavoro singolo, **7 dal lavoro parallelo**, nessuna al gestore), 71 file, 1,29 GB,
controllo finale 143 s e 7,8 GB di RSS.

### 21.6 Affinità per socket, arresto automatico, piano di lancio aggiornato (sostituisce 21.4)

**Affinità** (`campagna/libcampagna/affinita.py`; misura del collega: una squadra su due socket perde
~33%, SAB_21_22_117 222 s su un socket contro 277 s a 14+14). Il lavoro PBS vede tutte le 112 CPU del
nodo, quindi la guida si tiene da sé dentro i suoi core:
- `esegui --core-lavoro N` (N = `$NCPUS`, 28): la guida legge la topologia
  (`/sys/devices/system/cpu/cpu*/topology`), prende **N core fisici** (il primo thread di ogni core, mai
  il gemello), **metà per socket**, e si lega a quell'insieme con `sched_setaffinity`: tutti i figli lo
  ereditano (lavori singoli del primo stadio, gestore, verifiche). `--salta-core K` fa partire un
  secondo lavoro sullo stesso nodo dai core successivi (insiemi disgiunti fra i lavori della campagna;
  i lavori di altri utenti non sono coordinati: per questo si sceglie un nodo vuoto).
- **Corsie fisse, una per socket**: con `core2p 13,13` due corsie da 13 core, una sul socket 0 e una
  sul socket 1; i 2 core rimasti (uno per socket) sono la riserva delle verifiche in sottofondo. Ogni
  lavoro parallelo parte con l'affinità della sua corsia (impostata nel figlio prima di `exec`,
  ereditata da tutti i thread; la memoria segue al primo tocco sullo stesso nodo NUMA). Un lavoro solo
  per corsia: l'ammissione richiede una corsia libera, oltre a core e memoria.
- La guida rilegge `Cpus_allowed_list` del processo appena lanciato e la scrive in `affinita.txt` della
  cartella e nella riga `parallelo avvio … corsia K cpu … pid P t T` di `lanci.log`; la riga
  `parallelo uscito pid P t T` segna l'uscita del processo. `campagna/strumenti/vivi_insieme.py
  lanci.log` dà, dai tempi di inizio e uscita, il **massimo dei lavori paralleli vivi insieme**.
- Prove: corsie e insiemi su una topologia di 2 socket × 28 core × 2 thread (nessun gemello, 14 + 14,
  corsia 0 sul socket 0 e corsia 1 sul socket 1); sul portatile, affinità letta dai processi (ogni
  lavoro su 2 core della sua corsia, dentro l'insieme della guida).

**Arresto automatico** (CONFIG `arresto_automatico 1`, da usare nella campagna; 0 per difetto
mantiene il comportamento delle prove precedenti). La guida si ferma da sola, scrive `ARRESTO.txt` con il
motivo e una riga `ARRESTO` in `lanci.log`, lascia stato, registro e cartelle come sono, ed esce con
codice **5**; `campagna_bianco.sh` allora non fa altro (niente pianificazione né composizione) ed esce.
Condizioni:
1. **certificato rifiutato** dal verificatore (`VERIFICA … NON_VALIDO`, di qualsiasi stadio);
2. **PERDE o PERDE_INDIZIO** di qualsiasi stadio (va guardato da una persona prima di andare avanti);
3. **guardia** del secondo stadio (processi vivi oltre il tetto di core o memoria, figli del lavoratore
   oltre le corsie, carico del nodo oltre `carico_massimo` × i core del lavoro);
4. **disco fuori piano**: certificati e stati parcheggiati oltre `disco_max_gb`, o spazio libero del
   disco dello stato sotto `disco_libero_min_gb`;
5. **memoria fuori piano**: un lavoro parallelo con picco misurato (`memoria_picco_rss`) oltre
   `picco_tolleranza` (1,25) × il picco dichiarato, o memoria disponibile del nodo sotto
   `memoria_libera_min_gb`.
La verifica già in corso al momento dell'arresto si completa (il suo verdetto è un fatto); quelle in
coda si rifanno alla ripresa. Si riprende, dopo avere guardato il motivo, **cancellando `ARRESTO.txt`**
e rilanciando lo stesso comando. Prova `test_arresto_automatico` (certificato rotto, PERDE_INDIZIO del
lavoro parallelo, picco oltre il piano: codice 5, `ARRESTO.txt`, nessun lavoro rilanciato, stato
leggibile). Rete rapida: **55 verdi**.

**Piano di lancio del Bianco (aggiornato; non eseguito: il lancio è del coordinatore).**
- **Nodo:** uno con il database completo e **vuoto** al momento del lancio (`pbsnodes -aSj`: colonna dei
  lavori a 0); oggi cpu04 lo era alle 01:10 (poi occupato da un lavoro di un altro agente). Un solo
  lavoro della campagna sul nodo, etichetta `campagna2`, `sol_campagna.sh` (cartella persistente
  `/scratch_local/<user>/dama/campagna/campagna2`).
- **Tetto di disco:** `--disco-max-gb 400` (pozzo binario 80–120 GB più stati del gestore ≤ ~0,3 TB),
  `--disco-libero-min-gb 200`; memoria: `--memoria-libera-min-gb 15`, picchi dichiarati 80 GB (24 GiB di
  tabella) e 110 GB (48 GiB).
- **Stato iniziale** sul portatile (WSL, dalla radice della copia):

```
O1="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.FASE1)') --formato binario"
O2="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.OPZIONI2P)') --formato binario"
nice -n 19 python3 -I -B campagna/campagna.py crea _libro_carico/campagna/W --scheletro _libro/scheletro_W.txt \
  --opzioni1 "$O1" --stadio2 parallelo --opzioni2p "$O2" --core2p 13,13 --tabella2p 24576,49152 \
  --secondi2p 1200,2400 --picco2p-gb 80,110 --memoria2p-gb 190 \
  --ripiego soglia --soglia0 30 --giri 0 --minuti-fermo2 30 \
  --arresto-automatico 1 --disco-max-gb 400 --disco-libero-min-gb 200 --memoria-libera-min-gb 15
```

- **Lancio** (Git Bash, dopo `grep -c $'\r' campagna/cluster/campagna_bianco.sh` = 0 e `qstat`):

```
SOL_FULLDB=1 SOL_HOST=<nodo vuoto> scripts/cluster/sol_campagna.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
scripts/cluster/sol_ritira.sh campagna2 <id>        # anche a lavoro in corso: riassunto, registro, lanci.log, ARRESTO.txt
```

- **Dentro il lavoro** (`campagna_bianco.sh`): guida legata ai 28 core fisici (14 + 14); fase 1 con 24
  lavori singoli; secondo stadio con due corsie parallele da 13 core, una per socket, e le verifiche in
  sottofondo sui 2 core di riserva; gestore per quello che resta; pianificatore della regola a soglia
  sul nodo; giri finché il registro non cambia; poi `componi` e il controllo finale esplicito dalla
  posizione iniziale. Un arresto automatico chiude il lavoro con codice 5.
- **Fermare e riprendere:** `qdel`, limite di tempo o arresto automatico; si rilancia lo stesso comando
  sullo **stesso nodo** (dopo un arresto automatico: prima si guarda il motivo e si cancella
  `$ARCHIVIO/W/ARRESTO.txt`). Niente di accettato si perde; i lavori paralleli finiti non si rifanno.

### 21.7 Riprova del percorso sul cluster dopo il tetto e le corsie (37190)

**37190.\<login-node>**, etichetta `campagna2`, cpu04 (un lavoro di un altro agente già sul nodo), 28 core,
200 GB; arrivato in fondo (`FINITO`). Ventaglio C028, `stadio2 parallelo`, `core2p 13,13`, guardia e
arresto automatico attivi, guida legata ai propri 28 core.
- **Affinità letta dai processi:** guida `0-27` (28 core fisici, 14 per socket: su questo nodo i socket
  sono numerati alternati, pari = socket 0, dispari = socket 1); corsia 0
  `0,2,4,6,8,10,12,16,18,20,22,24,26` (socket 0), corsia 1 `1,3,5,…,27` meno 15 (socket 1), riserva delle
  verifiche `14,15`. Ogni lavoro parallelo ha la `Cpus_allowed_list` della sua corsia.
- **Lavori paralleli vivi insieme, dai tempi di inizio e uscita in `lanci.log`: al massimo 2** (7 lavori:
  5 sulla corsia 0, 2 sulla corsia 1; vite 46–166 s; tutte le uscite registrate). Nessuna `GUARDIA`,
  nessun `ARRESTO`.
- **Carico massimo** del nodo (campioni ogni 15 s): 22,1 nel primo stadio, 23,0 nel secondo; PSS massimo
  87,6 GB (primo stadio) e 63,1 GB (secondo).
- **Certificato unico `VALIDO`** dal verificatore non modificato: 70 uscite (63 dal lavoro singolo, 7 dal
  lavoro parallelo, nessuna al gestore), 71 file (70 binari), 1,12 GB; **controllo finale 125,8 s, 5,7 GB
  di RSS**; nessun certificato rifiutato.

## 22. Lancio del Bianco: lista di controllo (19 novembre; il lancio lo fa il coordinatore)

Ramo `sol/campagna` allineato a `main` (`1c67ebc`, rete completa 37202 verde). Correzione rispetto a
§21.4 e §21.6: `sol_campagna.sh` ammette al più 120 minuti e aspetta la fine del lavoro, quindi la
campagna si lancia con **`sol_lungo.sh`** (fino a 1 800 minuti, non aspetta); la cartella persistente
`ARCHIVIO=/scratch_local/<user>/dama/campagna/campagna2` la definisce `campagna_bianco.sh` stesso
(unico percorso ammesso), il wrapper non la cancella.

### 22.1 Stato iniziale (pronto)

`_libro_carico/campagna/W` (ignorato da git), creato con il comando di §21.6 (su un disco Linux e poi
copiato: su `/mnt/c` il `rename` finale di `crea` fallisce con un file aperto, sul nodo no):
- scheletro a costo minimo del Bianco `799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0`
  (= impronta del file, §2): **540 nodi di X, 530 dell'avversario, 2 097 uscite**, controllo strutturale
  senza problemi, radice = posizione iniziale;
- registro: una riga `SCHELETRO … 1`; stato: **2 097 `non_provata`**;
- CONFIG (sha256 `7fcb9f3b…56cd`, dopo il campione largo 37184): `stadio2 parallelo`; tentativi
  `core2p 13,13,13`, `tabella2p 24576,49152,49152` (MiB), **`archivio2p 24576,40960,40960`**,
  `secondi2p 900,1800,1800` (usati solo con `ripiego vieta`), **`picco2p_gb 105,185,185`** (caso
  peggiore, §22.2), `memoria2p_gb 195`; `opzioni1` e `opzioni2p` con `--formato binario` (l'archivio non
  è più in `opzioni2p`: è per tentativo); `ripiego soglia`, **`soglia0 15`**, `giri 0`, `soglia_max 0`,
  `minuti_fermo2 30`; `arresto_automatico 1`, `disco_max_gb 400`, `disco_libero_min_gb 200`,
  `memoria_libera_min_gb 15`, `verifica_memoria_mib 4096`;
- ingressi (sha256): `scheletro_W.txt 799ed7e3…05a0`, `grafo_compatto.npz eb902ce8…43bc`,
  `fuori.npz 4dbb3968…debb`, `r36863_singoli_a.json e1b9c046…c86a`, `r36874_singoli_b.json
  7866fbdf…f963`, `uscite.tsv 90d9c5bb…8d37` (copia in `_libro_carico/libro`, per il pianificatore sul nodo).

**Prova a secco** (`campagna/strumenti/prova_a_secco.py _libro_carico/campagna/W`, su una copia, nessun
risolutore): lo stato si carica e il registro si rilegge; primo stadio = 2 097 lavori singoli (10⁸
espansioni, 4 096 MiB, 1 800 s, binario), con la riga di comando esatta; secondo stadio, per tentativo:
1 = `--threads 13 --mib-tabella 24576 --mib-archivio 24576 --max-secondi 900`, 2 = `49152 / 40960 / 1800`,
3 = `49152 / 40960 / 3600` (con la soglia, il tetto raddoppia a ogni giro); corsie su un nodo 2 × 28 × 2 con
socket alternati: guida su 28 core fisici, corsia 0 = 13 core pari (socket 0), corsia 1 = 13 core dispari
(socket 1), riserva delle verifiche 2 core; ammissione nel caso peggiore: **due primi tentativi insieme
190 GB (≤ 195), tutto il resto uno alla volta** (270 e 350 GB). Lo stato originale non è stato toccato.

### 22.2 Parametri dal campione largo (37184, `CAMPIONE_PARALLELO.md` §5 del ramo `opus/campione-par`)

46 uscite dure su 50 chiuse, tutte `VALIDO`, nessun PERDE né rifiuto (6 sole del Bianco). Giro 1 (14 core,
tabella e archivio 24 GiB): 41/50, chiusure fino a 685 s (mediana 90, 90° percentile 427); le 9 non chiuse
**per archivio pieno** a 570–831 s, mai per il tempo. Giro 2 (28 core, 48 + 48 GiB): 5/9 in 339–1 120 s;
4 ferme per archivio pieno a 4,8–5,9 G di espansioni; **picco 206 GB (192 GiB = tabella + 3 × archivio)**
quando l'archivio si riempie.

- **Archivio per tentativo** (`archivio2p`, nuovo) e **picco dichiarato = caso peggiore** ≈ tabella +
  3 × archivio (pagine del database comprese): tentativo 1 = 24 + 3 × 24 = 96 GiB ≈ **103 → 105 GB**:
  due insieme = 20 + 2 × 85 = **190 GB** ≤ 195 (lavoro da 200 GB); tentativi 2 e 3 = 48 + 3 × 40 = 168 GiB
  ≈ **180 → 185 GB**: da soli (con 48 GiB di archivio sarebbero 206 GB, oltre il lavoro). L'archivio del
  secondo tentativo scende quindi da 48 a 40 GiB: si riempie a ~4 G di espansioni invece di ~5 G. Con il
  picco dichiarato nel caso peggiore l'arresto per «memoria fuori piano» (oltre 1,25 × il dichiarato)
  scatta solo per un'anomalia vera.
- **`archivio_pieno` non è un'anomalia:** è «non chiusa», tentativo successivo (con `ripiego vieta` anche
  dopo il primo tentativo; prima mandava subito al gestore: corretto, prova `test_al_gestore`), e non
  fa mai scattare l'arresto automatico (che guarda solo rifiuti, PERDE, guardia, disco e memoria).
- **Soglie:** `soglia0 15` (tutte le chiusure del giro 1 entro 11,4 minuti); con il raddoppio il secondo
  tentativo ha 30 minuti, il terzo 60. Con il guasto tipico (archivio pieno a 10–20 minuti) il tempo in più
  non serve: conta ricominciare da capo, ed è quello che ogni giro fa.
- **Terzo tentativo da capo:** con `ripiego soglia` (il Bianco) ogni giro è già un tentativo nuovo da capo
  (taglia 2 e poi la stessa), senza limite di numero con `giri 0`; i tre tentativi configurati valgono
  anche con `ripiego vieta` (tre, poi il gestore), senza codice in più.
- **Con `ripiego soglia` il gestore non entra:** le uscite che non chiudono fanno cambiare la mossa del
  padre di X (le altre mosse alla stessa soglia) e poi raddoppiare. **Che cosa ferma un'uscita che non
  chiude mai con `giri 0`:** solo il limite del lavoro PBS (un tentativo con tetto oltre ~29 ore non sta in
  un lavoro da 1 800 minuti) e chi coordina; `soglia_max` (aggiunto, 0 = spento come vuole la decisione
  «raddoppio senza limite») lo ferma a una soglia scelta, per esempio `--soglia-max 240` = 15/30/60/120/240,
  cinque tentativi. Per cambiarlo si rifà lo stato (vuoto) con lo stesso comando.

### 22.3 Controlli prima del lancio (eseguibili, da Git Bash nella radice della copia)

```
git log --oneline -1                                                     # il commit da lanciare
grep -c $'\r' campagna/cluster/campagna_bianco.sh scripts/cluster/sol_lungo.sh     # 0 e 0
ls scripts/cluster/sol_lungo.sh scripts/cluster/sol_ritira.sh            # presenti
sha256sum _libro_carico/campagna/W/CONFIG.json _libro_carico/campagna/W/scheletri/*.txt   # come in 22.1
python3 campagna/strumenti/prova_a_secco.py _libro_carico/campagna/W     # (WSL) 2 097 non_provata
N=cpu04                                                                  # il nodo scelto
ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"              # < 4 in esecuzione, nessun sol-campagna2
ssh -o BatchMode=yes <cluster> "bash -lc 'pbsnodes -aSj'" | grep "^$N "      # colonna dei lavori a 0: nodo vuoto
ssh -o BatchMode=yes <cluster> "test -f /scratch_$N/<user>/dama/db_2_10/.completo && echo db-ok"
ssh -o BatchMode=yes <cluster> "df -h /scratch_$N | tail -1"                # almeno 1 TB libero (tetto 400 GB + 200 di margine)
ssh -o BatchMode=yes <cluster> "ls /scratch_$N/<user>/dama/campagna/campagna2/W 2>&1 | head -1"   # «No such file»: stato assente
```

(Nella cartella `campagna2` del nodo possono esserci le chiusure delle prove, `C028-par-*`, 1–1,3 GB
ciascuna: non danno fastidio; `W` invece deve mancare, altrimenti il lavoro riprende quello stato.)

### 22.4 Comando di lancio (nodo come parametro)

```
N=cpu04
SOL_FULLDB=1 SOL_HOST=$N scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
```

Annotare l'id. Un lavoro dura al più 30 ore; per proseguire si rilancia **lo stesso comando sullo stesso
nodo** (riprende da `$ARCHIVIO/W`).

### 22.5 Come seguire la campagna

```
scripts/cluster/sol_ritira.sh campagna2 <id>          # anche a lavoro in corso
D=_cluster/campagna2/<id>
cat $D/riassunto.txt          # uscite per stato (non_provata, da_gestore, da_verificare, risolta_*), espansioni, pozzo
cat $D/stato.txt              # ogni 5 min: riassunto più i registri dei nodi del ripiego (giro, mossa, soglia)
cat $D/vivi_insieme.txt       # lavori paralleli, corsia e Cpus_allowed_list di ciascuno, massimo vivi insieme (deve essere <= 2)
cat $D/nodo.txt               # carico, spazio del disco, dimensione dello stato
cat $D/ARRESTO.txt            # se c'è: la guida si è fermata da sola, con il motivo
cat $D/rifiutati.txt          # certificati rifiutati (con l'arresto automatico, il primo ferma tutto)
tail -50 $D/job.log           # giri e righe del registro
grep -c "ESITO .* P NON_PERDE" $D/registro.log            # chiusure del lavoro parallelo
```

**Quando fermarla** (oltre agli arresti automatici di §21.6, che la fermano da soli): `vivi_insieme`
oltre 2 o carico stabilmente oltre 28 (la guardia dovrebbe già fermarla); lo spazio del disco che scende
verso i 200 GB liberi; molte uscite oltre la soglia sotto gli stessi nodi (ventagli che falliscono in
serie: guardare `stato.txt`); un tempo di calcolo molto oltre la stima di §20.6 (≈ 17 ore, forchetta
5–60) senza che le uscite `non_provata` / `da_gestore` scendano. Per fermarla: `qdel <id>` (stato
integro; si riprende rilanciando lo stesso comando).

## 23. Campagna del Bianco 37211: il secondo stadio usava una corsia sola (corretto)

**Fatto.** Lavoro 37211 (cpu03, dal commit `0484571`): primo stadio 1 600 chiuse su 2 097; nel secondo
stadio i lavori paralleli partivano tutti sulla corsia 0, uno alla volta, ognuno dopo l'uscita del
precedente (`vivi_insieme`: 1; carico 11 su 28). Alle 07:48: 12 lavori, 11 chiuse, 486 uscite in attesa.

**Causa.** Con `ripiego soglia` (la configurazione del Bianco) il secondo stadio passa da
`Campagna.fase2_soglia`, che chiamava `Stadio.una_soglia` **un'uscita alla volta**: lancia un lavoro e
aspetta il suo esito e l'uscita del processo prima di prendere l'uscita successiva. L'ammissione
(`ammissibile`, `corsia_libera`, `tetto_core`, `memoria_in_uso`) era giusta ma non veniva mai chiesta per
un secondo lavoro. Le prove sul cluster con due corsie (37174, 37190) usavano `ripiego vieta`
(`composizione_ventaglio.py` non imposta la soglia), che passa da `Stadio.esegui`, concorrente: per
questo lì le corsie lavoravano. `core_totali`, `--core-lavoro`, la terza taglia e la memoria non c'entrano
(due primi tentativi: 26 core su 27, 190 GB su 195).

**Correzione** (`campagna/libcampagna/parallelo.py` `Stadio.esegui_soglia`, `esegui.py`
`lavoro_soglia`): con la regola a soglia i lavori paralleli partono **insieme quanto l'ammissione
consente** (corsia libera, core, memoria nel caso peggiore, processi vivi contati fino all'uscita), con
una sola regola in più: **due uscite della stessa unità** (il ventaglio attivo che le contiene, altrimenti
il loro padre di X) **non girano insieme**, perché l'unità si ferma alla prima uscita oltre la soglia,
come nella regola sequenziale. Ogni esito scrive `CORSA2` come prima; dopo ogni esito l'elenco delle
uscite dovute si ricalcola dal registro. Formato del registro, CONFIG e regola invariati.

**Prova.** `test_soglia_due_corsie_insieme`: 6 uscite sotto 6 padri di X diversi, regola a soglia, 2 corsie,
lavoratore finto che resta vivo 2 s dopo `esito.txt`: dai tempi di inizio e uscita **al massimo 2 vivi
insieme** (sul codice di `0484571` la stessa prova dà 1, come la campagna); restano verdi la prova del tetto
duro con 6 uscite e 2 corsie (mai più di 2) e tutte le altre: **rete rapida 56 verdi**.

**Ripresa della campagna in corsa** (la fa il coordinatore):
1. `qdel 37211`. La guida e i figli muoiono (il registro è scritto con `fsync` riga per riga).
2. Rilanciare **lo stesso comando, sullo stesso nodo cpu03**, dal commit con la correzione:
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`.
   `campagna_bianco.sh` trova `$ARCHIVIO/W` e lo riprende (non lo ricopia).
3. **CONFIG: resta com'è.** La correzione è solo nel codice della guida.
4. **Che cosa si perde:** il lavoro parallelo in volo (al più la sua soglia: 15 minuti di 13 core al
   primo giro), che riparte da capo; un lavoro con `esito.txt` completo ma non ancora registrato si
   raccoglie, non si rifà; un'uscita chiusa ma non ancora verificata si riverifica. Nel primo stadio non
   c'è più nulla in volo.
5. **Rischio per ciò che è accettato: nessuno.** I 1 600 certificati del primo stadio e le chiusure del
   parallelo già verificate sono nel pozzo e nel registro con `VERIFICA VALIDO`: la guida non li rilancia
   e all'avvio controlla che le loro chiusure ci siano (`assicura_prove`; un file mancante ferma la guida,
   non la fa ripartire). Le cartelle dei lavori finiti non si toccano.
6. Dopo il rilancio: in `vivi_insieme.txt` il massimo deve diventare 2 e le righe `parallelo avvio`
   alternare `corsia 0` e `corsia 1`; carico intorno a 26.

## 24. Prova sul cluster del ramo a soglia con il lavoro parallelo vero (37218)

**37218.\<login-node>**, etichetta `provasoglia`, cpu04 (vuoto), 28 core, 60 minuti, guida di `1efcda0` (driver di
misura `ff15774`). Ventaglio C028 con la configurazione della campagna: `ripiego soglia`, `stadio2
parallelo`, `core2p 13,13,13`, tabelle 24/48/48 GiB, archivi 24/40/40 GiB, picchi 105/185/185 GB, memoria
195 GB, arresto automatico, guardia, foglie binarie; prima soglia **2 minuti** per provocare un tentativo
oltre soglia.
- **Vivi insieme al massimo: 2** (dai tempi di inizio e uscita in `lanci.log`; 7 lavori, vite 41–130 s).
- **Entrambe le corsie:** 3 lavori sulla corsia 0 (`0,2,4,6,8,10,12,16,18,20,22,24,26`, socket 0), 4 sulla
  corsia 1 (`1,3,5,7,9,11,13,17,19,21,23,25,27`, socket 1); guida `0-27`, riserva delle verifiche `14,15`.
- **Nessuna `GUARDIA`, nessun `ARRESTO`.**
- **Tutte le chiusure `VALIDO`:** 63 dal lavoro singolo, 7 dal lavoro parallelo, nessun rifiuto.
- **Certificato unico `VALIDO`** dal verificatore non modificato: 71 file (70 binari), 1,11 GB; controllo
  finale 122,9 s, 5,8 GB di RSS.
- **Tentativo successivo nel ramo concorrente: non provato.** Tutte e 7 le uscite hanno chiuso al primo
  tentativo (38–127 s di parete, sotto la soglia di ricerca di 2 minuti): nessuna `CORSA2`, il
  pianificatore non è servito. Il passaggio è coperto solo dalle prove locali (`test_soglia_come_tetto_di_tempo`,
  `test_raddoppio_ripresa_ed_esaurimento`).

## 25. Un verificatore ucciso dal qdel era letto come rifiuto (corretto)

**Fatto.** `qdel 37211` (08:12:5x) ha ucciso, insieme alla guida, la verifica in sottofondo del
certificato `a2fc6ccc…` (uscita `W:W14,19,22,23,24,25,26,27,29,30,31,32:B1,2,3,4,5,6,7,8,9,12,13`, 279 MB):
`verifica.log` vuoto dopo 9 s. La guida ha scritto `VERIFICA a2fc6ccc… NON_VALIDO`, ha riaperto l'uscita,
ha spostato la cartella in `diagnosi/` e si è fermata con `ARRESTO: certificato rifiutato`. La riverifica
completa con il verificatore non modificato (lavoro 37219, stesso eseguibile `289fd71a…`) dice **VALIDO**
(codice 0, 31,2 s, 3,3 GB). Era un'interruzione, non un rifiuto.

**Causa.** Il codice leggeva come `NON_VALIDO` tutto ciò che non era «codice 0 e prima riga VALIDO».
Inoltre, all'arresto, la verifica in corso veniva raccolta con l'indicatore di arresto spento per un
istante, così un verificatore ucciso dallo stesso segnale non era riconosciuto come atteso.

**Correzione** (`esegui.verdetto`, usato da tutte le verifiche: primo stadio, chiusure del gestore, verifica
in sottofondo del parallelo, composizione, importazione). `dama_verify cert` esce con 0 e `VALIDO`, con 1 e
`NON_VALIDO <codice> …`, con 2 (uso, file illeggibile) o 3 (`E_INTERNO`). **Un verdetto c'è solo con
codice 0 e prima riga `VALIDO`, o codice 1 e prima riga `NON_VALIDO` diversa da `E_INTERNO`.** Tutto il
resto (segnale, codice 2 o 3, uscita vuota o troncata) è **INTERROTTA**: nessuna riga `VERIFICA`, nessuna
riapertura, nessun arresto per rifiuto; l'uscita resta «chiusa, da verificare» e la verifica si rifà
(subito se la guida non si sta fermando, altrimenti alla ripresa). Allo stesso modo un **lavoro singolo**,
un **lavoro parallelo** o un **gestore uccisi da un segnale** non sono un esito: nessun `ERRORE` contato in
`max_errori`, nessun `PERDE_INDIZIO`; la cartella del lavoro si cancella e il lavoro si rifà. Se un processo
muore senza esito mentre la guida **non** si sta fermando (per esempio ucciso per memoria), con
l'arresto automatico la guida si ferma con «processo interrotto senza esito» (stato leggibile), senza
scrivere nulla di falso. All'arresto la verifica in corso si attende e, se è stata uccisa, non lascia
traccia.

**Prove** (`campagna/tests/test_parallelo.py`): `test_verdetto_solo_se_il_verificatore_lo_da` (segnali, codici
2 e 3, uscita vuota → nessun verdetto); `test_sigterm_al_gruppo_durante_la_verifica` (SIGTERM a tutto il
gruppo di processi, come il qdel, mentre gira la verifica in sottofondo, arresto automatico attivo: nessun
`NON_VALIDO`, nessun `ARRESTO`, l'uscita resta da verificare; alla ripresa la verifica si rifà, il lavoratore
no, composizione `VALIDO`); `test_sigterm_al_gruppo_durante_il_lavoro_parallelo` (nessun `ESITO P`, nessun
`ERRORE`, nessun `ARRESTO`; alla ripresa il lavoro si rifà da capo e chiude);
`test_riverifica_dopo_un_rifiuto_senza_verdetto` (lo stato di 37211, sotto). Prima della correzione la prova
con il SIGTERM durante la verifica dava `ARRESTO`. Rete rapida: **60 verdi**.

**Riammissione: comando `campagna.py riverifica <stato> --verificatore V --db D`.** Per ogni voce di
`rifiutati.txt` il cui `verifica.log` in `diagnosi/` **non** contiene un rifiuto vero (vuoto, troncato,
errore interno), rifà la **verifica completa** del certificato conservato con il verificatore non
modificato; se `VALIDO`: aggiunge una riga `VERIFICA <sha> VALIDO …` (il registro cresce soltanto; per ogni
certificato vale l'ultimo verdetto), mette il certificato nel pozzo, l'uscita torna dimostrata (la sua riga
`ESITO … P NON_PERDE <sha>` c'è già), annota `rifiutati.txt` e mette da parte `ARRESTO.txt` se riguardava solo
certificati riammessi. Un rifiuto vero resta com'è. Idempotente. `campagna_bianco.sh` lo esegue all'avvio,
prima dei giri.

**Procedura di ripresa della campagna del Bianco dallo stato attuale** (cpu03, `$ARCHIVIO/W`):
1. Nessuna modifica a mano dello stato: niente da cancellare, niente da riscrivere.
2. Rilanciare dal commit con la correzione **lo stesso comando, sullo stesso nodo**:
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`
3. All'avvio `riverifica` trova la voce di `a2fc6ccc…` (log vuoto), rifà la verifica completa (circa 30 s,
   come 37219), scrive `VERIFICA a2fc6ccc… VALIDO`, mette il certificato nel pozzo, mette da parte
   `ARRESTO.txt`; l'uscita è di nuovo dimostrata e **non si ricalcola**. Nell'`OUT` del lavoro: la riga
   «riammessi 1, rifiuti veri 0» nel `job.log`.
4. `rifiutati.txt` resta (annotato «riammesso»): la guida non lo legge per decidere se partire; il `LOCK`
   rimasto è un `flock` del processo morto, non blocca. L'ARRESTO messo da parte resta come
   `ARRESTO.txt.risolto.<data>`.
5. CONFIG invariata. Niente di accettato si perde: i 1 600 certificati del primo stadio e le chiusure
   parallele già `VALIDO` restano; il lavoro parallelo che era in volo al qdel, se c'era, riparte da capo.
6. Da controllare dopo il rilancio: `job.log` («riammessi 1»), niente `ARRESTO.txt` nuovo, `vivi_insieme.txt`
   a 2 con entrambe le corsie.

**Prova sul cluster con un arresto vero in mezzo (37220, `provasoglia`, cpu04, guida di `5a6252e`).** Ventaglio
C028 con la configurazione della campagna (soglia, parallelo, 13/13/13, arresto automatico, guardia),
prima soglia 2 minuti; 3 s dopo il primo risultato parallelo il driver manda **SIGTERM a tutto il gruppo di
processi della guida** (quello che fa il qdel), poi riprende con lo stesso comando:
- all'arresto: 1 esito parallelo già registrato (e già `VALIDO`), 2 lavori paralleli in volo uccisi;
  **nessun `NON_VALIDO`, nessun `ESITO … ERRORE`, nessun `ARRESTO`**, nulla da verificare rimasto;
- alla ripresa i 2 lavori uccisi si rifanno da capo e chiudono; 9 lavori in tutto, **vivi insieme al
  massimo 2** (corretto lo strumento `vivi_insieme.py`: i lavori senza riga d'uscita morti con la guida
  precedente si chiudono al riavvio della guida successiva; prima li contava vivi per sempre e dava 4),
  entrambe le corsie con la `Cpus_allowed_list` giusta;
- **tutte le chiusure `VALIDO`** (63 singolo, 7 parallelo), **certificato unico `VALIDO`** dal verificatore
  non modificato, controllo finale 130,5 s e 6,0 GB.
- Non colpito sul cluster: il SIGTERM **durante** una verifica in sottofondo (la verifica del primo risultato
  era già finita in 3 s); è coperto dalla prova locale `test_sigterm_al_gruppo_durante_la_verifica`.

## 26. Più lavori per svuotare la coda del secondo stadio (19 novembre)

**Correzione minore.** In `stato.txt` la riga «RIFIUTATI dal verificatore N» contava anche la riga di
annotazione scritta da `riverifica`. Ora conta i certificati di `rifiutati.txt` il cui **ultimo** verdetto
nel registro è ancora `NON_VALIDO` (un certificato riammesso ha un `VALIDO` dopo; le righe che iniziano con
`#` sono note). Con lo stato di oggi (un riammesso, nessun rifiuto vero) la riga sparisce.

### 26.1 Le tre strade

Oggi la campagna (37223, cpu03) usa un lavoro da 28 core: due corsie da 13, circa 27 chiusure l'ora.
Il nodo ha 56 core fisici e 503 GB: l'altra metà è libera. Si possono usare fino a 3 lavori per la
campagna (almeno un posto resta agli altri utenti).

| | (1) aiutante sullo stesso nodo | (2) frammenti su altri nodi | (3) corsie più piccole |
|---|---|---|---|
| che cosa | un secondo lavoro PBS su cpu03, sull'altra metà dei core (`--salta-core 14`); prende dalla guida i lavori a soglia dovuti e li esegue nelle cartelle della guida | `frammenta` dà a ogni nodo una parte delle uscite; ogni nodo ha il suo registro; `unisci` riporta righe e certificati | 4 corsie da 6–7 core invece di 2 da 13 nello stesso lavoro |
| che cosa scrivere | protocollo di prese e coda (`aiuto.py`), comando `aiuta`, raccolta nella guida, script di lancio | il trasporto dei certificati fra nodi (oggi non esiste: il disco del nodo non si vede dagli altri; `/work` ha 50 GB per tutti) e il pianificatore a soglia che lavori su più registri | niente codice; cambia la CONFIG |
| chi scrive il registro | solo la guida (come oggi); l'aiutante non lo tocca | ogni frammento il suo; `unisci` verifica di nuovo ogni chiusura importata (doppio costo di verifica) | la guida |
| pianificatore a soglia | invariato: decide la guida, l'aiutante esegue solo ciò che la guida pubblica | spezzato: la regola «una uscita per unità» e il cambio della mossa del padre di X vanno coordinati fra nodi (un ventaglio può stare su due frammenti) | invariato |
| senza fermare la guida? | no: la guida va riavviata una volta (il codice in corsa non pubblica la coda) | no: una stessa uscita girerebbe in due posti | no: la CONFIG di uno stato non si cambia a metà |
| guadagno atteso | fino a **2×** (4 lavori vivi invece di 2), meno se il nodo è limitato dalla banda di memoria o dal database (non misurato) | fino a 2–3× ma con il costo del trasporto e della doppia verifica | poco: le chiusure lunghe restano lunghe, l'archivio per lavoro si dimezza (più `archivio_pieno`); stimato **+10–15%** |
| rischio per ciò che è accettato | nessuno: le chiusure passano tutte dalla guida e dal verificatore | trasporto e importazione nuovi da provare | nessuno |

**Scelta: (1).** È l'unica che non tocca il pianificatore, non sposta file fra nodi e lascia la guida unica
scrittrice del registro e unica a verificare.

### 26.2 Come funziona l'aiutante (`campagna/libcampagna/aiuto.py`, `parallelo.py`)

- **Coda.** La guida, avviata con `esegui --con-aiuto`, scrive in `<stato>/aiuto/coda.txt` (scrittura
  atomica) i lavori a soglia dovuti che non ha lanciato: `unità uscita tentativo soglia`.
- **Prese.** Chi esegue un lavoro (guida o aiutante) crea prima `aiuto/unita/<unità>` con `O_EXCL`
  (`chi nodo pid uscita tentativo soglia`). Una presa per unità: due uscite della stessa unità non girano
  mai insieme, e uno stesso lavoro non può partire due volte. L'aiutante, dopo la presa, controlla che la
  voce sia ancora in coda e che la cartella del lavoro **non esista**; altrimenti rilascia e salta (una coda
  vecchia non fa mai rifare un lavoro).
- **Esecuzione.** L'aiutante lancia il lavoratore parallelo nella cartella della guida
  (`parallelo/<id>-t<k>`, lo stesso nome), con le sue corsie, la sua ammissione (corsia, core, memoria nel
  caso peggiore, vivi contati fino all'uscita) e il suo registro dei lanci `aiuto/lanci-<chi>.log`. Quando il
  processo esce scrive `secondi.txt` e `fine.txt` (codice d'uscita). **Non scrive mai** il registro né
  `ARRESTO.txt`; con `ARRESTO.txt` presente non lancia nulla.
- **Raccolta.** La guida, a ogni giro del suo ciclo, raccoglie le cartelle dell'aiutante con `esito.txt`
  completo e `fine.txt` (o un `NON_PERDE`, subito): `PARALLELO`, `ESITO P`, `CORSA2` (la soglia è in
  `soglia.txt` della cartella), verifica in sottofondo, come per i propri lavori; poi toglie la presa.
- **Aiutante fermato.** SIGTERM (qdel): termina i suoi lavoratori, cancella le cartelle senza risultato e
  le sue prese; un `NON_PERDE` già scritto resta e la guida lo raccoglie. SIGKILL: i lavoratori muoiono con
  lui (`PR_SET_PDEATHSIG`); la guida vede la presa di un processo che non c'è più (`/proc`), cancella la
  cartella senza risultato e toglie la presa: il lavoro torna dovuto.
- **Guida fermata.** All'arresto la guida svuota la coda (l'aiutante non lancia nulla di nuovo), termina i
  suoi lavori; quelli dell'aiutante continuano e restano nelle cartelle. Al riavvio la guida non cancella
  le cartelle con una presa dell'aiutante (`riprendi`) e le raccoglie quando finiscono. Le prese lasciate
  da una guida precedente si tolgono all'avvio.
- **Fine.** A fine passata la guida scrive `aiuto/fine`; l'aiutante esce se il segno resta per
  `--attesa-fine` secondi (fra due passate della campagna il segno sparisce: la passata dopo lo toglie).
- Altro: un lavoro della guida ucciso da un segnale ora torna al ciclo a soglia come «interrotto» (l'unità
  si libera e l'uscita si ripianifica; prima la sua unità poteva restare occupata fino alla fine della
  passata); `soglia.txt` in ogni cartella permette di scrivere la `CORSA2` giusta anche per un esito
  raccolto alla ripresa.

### 26.3 Prove

`campagna/tests/test_parallelo.py`, lavoratore finto (`lavoratore_par_finto.py`, modo `lento` e padre del
processo nel suo registro), 6 uscite sotto 6 padri di X, regola a soglia, guida e aiutante con una
corsia ciascuno, processi separati:
- `test_aiutante_sullo_stesso_nodo`: tutte e 6 dimostrate dal parallelo, **un `PARALLELO` per uscita, ogni
  uscita avviata una volta sola**, al più 1 lavoratore vivo per lavoro (guida, aiutante) in ogni istante,
  l'aiutante ne ha eseguiti, tutte le verifiche `VALIDO`, certificato unico `VALIDO`, nessuna presa
  rimasta, l'aiutante esce da solo al segno di fine;
- `test_aiutante_sigterm_e_sigkill`: aiutante fermato con SIGTERM e poi (in una seconda prova) ucciso con
  SIGKILL a metà di un lavoro: la guida rifà quell'uscita, nulla perso, stessi controlli; con SIGKILL la
  guida toglie la presa del processo morto;
- `test_guida_sigterm_con_aiutante`: SIGTERM alla guida mentre l'aiutante lavora: nessun `ARRESTO`; il lavoro
  dell'aiutante finisce, la guida riavviata lo **raccoglie senza rifarlo**, poi chiude tutto.

Rete rapida (WSL, `campagna/tests/esegui_test.sh`): **63 verdi** (10 + 20 + 13 + 20).

### 26.4 Riprova sul cluster (`campagna/cluster/prova_aiuto.sh`, etichetta `provaaiuto`)

Un lavoro, nodo diverso da cpu03, 28 core, 60 minuti, 200 GB: ventaglio C028, regola a soglia (prima
soglia 2 minuti), lavoratore parallelo vero; guida e aiutante nello stesso lavoro PBS, ciascuno su 14 core
fisici disgiunti (`--salta-core 7`), taglie piccole (`core2p 6`, tabella e archivio 8 GiB, picco dichiarato
80 GB, `memoria2p_gb 85`: un lavoratore vivo per parte, la memoria è il limite); SIGTERM all'aiutante 60 s
dopo il suo primo lancio e un aiutante nuovo al suo posto; poi certificato unico e controllo finale con il
verificatore non modificato. Risultato in §26.6.

### 26.5 Procedura per aggiungere l'aiutante alla campagna del Bianco (la fa il coordinatore)

1. Lanciare l'aiutante **sullo stesso nodo della guida**:
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh aiutante2 28 1800 200 campagna/cluster/aiutante_bianco.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`
   All'avvio crea `$ARCHIVIO/W/aiuto` (nel `job.log`: «cartella dell'aiuto pronta») e aspetta: la guida in
   corsa non pubblica nulla, quindi non lancia niente.
2. Fermare la guida e rilanciarla dal commit con l'aiutante, **stesso comando, stesso nodo**:
   `qdel 37223`, poi `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`.
   `campagna_bianco.sh` vede `$S/aiuto` e passa `--con-aiuto` (nel `job.log`: «con aiutante»). CONFIG
   invariata.
3. Che cosa si perde: come in §23, i lavori paralleli della guida in volo al qdel (al più la loro soglia).
   Niente di accettato.
4. Da controllare: in `lanci.log` della guida righe «parallelo dell'aiutante raccolto»; nell'`OUT`
   dell'aiutante `vivi_insieme.txt` al più 2 e `lanci-aiutante-<id>.log` con corsie sui core 14–27 e
   42–55 (`Cpus_allowed_list` in ogni `affinita.txt`); in quello della guida al più 2 vivi; carico del
   nodo intorno a 52; memoria libera del nodo sopra i 15 GB (`memoria_libera_min_gb`); chiusure l'ora
   in salita rispetto alle ~27 di oggi.
5. Fermare l'aiutante (`qdel`) è sempre sicuro, anche a metà: i suoi lavori senza risultato si rifanno.
   Fermare la guida lascia l'aiutante a finire i lavori in corso; al rilancio la guida li raccoglie.
6. Memoria: due lavori da 200 GB ciascuno sul nodo da 503 GB; le pagine del database (20 GB) sono
   contate in entrambi i piani ma stanno una volta sola nella cache del nodo.

### 26.6 Risultato della riprova (37232, cpu04, guida di `25d95d0`)

**37232.\<login-node>**, etichetta `provaaiuto`, cpu04 (vuoto), 28 core, 60 minuti (usati 30), 200 GB.
Ventaglio C028, regola a soglia (prima soglia 2 minuti), lavoratore parallelo vero, guida e aiutante nello
stesso lavoro PBS su metà dei core ciascuno; SIGTERM all'aiutante «a» 60 s dopo il suo primo lancio, poi
l'aiutante «b» al suo posto; 3 giri della guida con il pianificatore in mezzo.
- **Core disgiunti:** guida sulla corsia `0,4,6,8,10,12`, aiutanti sulla corsia `16,18,20,22,24,26`
  (dalla `Cpus_allowed_list` letta dai processi).
- **Vivi insieme al massimo 1 per lavoro** (guida 6 lavori, aiutante «a» 1, aiutante «b» 3; la memoria del
  piano, 85 GB, ne ammette uno per parte): 2 lavoratori sul nodo insieme, come previsto.
- **SIGTERM all'aiutante a metà lavoro:** il lavoro (`6eafd0f9…-t1`) è stato terminato, la cartella e la
  presa tolte («lavoro fermato»); l'aiutante «b» l'ha rifatto da capo. **Nessuna cartella avviata due volte
  senza un'interruzione registrata**, nessuna presa rimasta, codici d'uscita degli aiutanti 0.
- **Raccolta dalla guida:** 3 lavori dell'aiutante raccolti («parallelo dell'aiutante raccolto»); uno era un
  `IGNOTO` al tetto di tempo, con la sua `CORSA2 … 2 APERTA` scritta dalla guida; il tentativo 2 della stessa
  uscita l'ha poi chiusa. Un'altra uscita oltre la soglia ha fatto cambiare la mossa al pianificatore.
- **Nessuna `GUARDIA`, nessun `ARRESTO`, nessun `INTERROTTO` nella guida; 144 `VALIDO`, 0 `NON_VALIDO`.**
- **Certificato unico `VALIDO`** dal verificatore non modificato: 70 uscite (63 singolo, 7 parallelo), 71 file,
  1,11 GB; controllo finale 123,2 s, 5,7 GiB di RSS.
- **Difetto trovato e corretto dopo la prova:** i due `NON_PERDE` dell'aiutante raccolti mentre il processo
  era ancora vivo avevano `0.0` secondi nella riga `PARALLELO` (il tempo si leggeva solo da `secondi.txt`,
  scritto all'uscita). Ora l'aiutante scrive `inizio.txt` al lancio e la guida usa quello; la prova
  `test_aiutante_sullo_stesso_nodo` controlla che i secondi siano positivi. Solo il dato di misura era
  sbagliato, nessuna conseguenza su esiti e certificati.

## 27. Verso il Nero

Obiettivo B («il Nero non perde»), dalla posizione iniziale, scheletro **a costo minimo con pavimento
chiuso −3** (scelta dell'utente, `docs/SCHELETRI_DEL_LIBRO.md` §1.5 nella copia di `main`). Niente di
questo è lanciato.

### 27.1 Stato iniziale

| | Nero, costo minimo | fonte |
|---|---|---|
| uscite dello scheletro | **3 912** (387 sopra i 20 pezzi, 39 «dure» oltre 10¹⁰) | SCHELETRI §1.5 e §5 |
| attese al secondo stadio (oltre 10⁸) | **≈ 1 171** (857–1 603) | §13.4, SCHELETRI |
| chiuse dal primo stadio (attese) | ≈ 2 740 (2 390–2 980) | §8.3 |
| stima del secondo stadio con il lavoro parallelo, dal campione | **≈ 2 600 core-ore** (590–6 500) | stima del coordinatore |

Ingressi per l'obiettivo B, controllati sul portatile:
- **`scheletro_B.txt`: non c'è.** In `_libro/` e in `_libro_carico/libro/` c'è solo `scheletro_W.txt`.
  Si costruisce con lo stesso strumento del Bianco (`campagna/scheletro_libro.py`, `--obiettivo B`,
  `--pavimento -3`, `--H 1e11`, stessi `--cache`, `--succ`, `--risultati`, `--popolazione`); poi controllo
  strutturale, impronta, e conteggio (deve dare 3 912 uscite o spiegare la differenza).
- **Risultati misurati dei lavori singoli:** ci sono, negli stessi file del Bianco:
  `r36863_singoli_a.json` (172 `NON_PERDE` e 68 `IGNOTO` con obiettivo B) e `r36874_singoli_b.json` (320 e
  76). Servono al costruttore (uscite già note dure o facili).
- **Popolazione delle uscite:** `uscite.tsv` ha 76 784 righe con obiettivo B (e 30 136 con W): c'è.
- **Grafo del libro** (`grafo_compatto.npz`, `fuori.npz`): c'è, è lo stesso.
- **Stato iniziale** (`_libro_carico/campagna/B`, come §22.1): da creare con `crea` dallo scheletro B.
- **Script di lancio:** `campagna_bianco.sh` è scritto per W (cartella `W`, `--obiettivo W` nel
  ricostruttore, controllo finale con `W`). Serve una sua copia per B (cartella `B`, obiettivo B, etichetta
  e `ARCHIVIO` propri, per esempio `campagna3`), stessa logica.

### 27.2 Che cosa cambia negli strumenti

- **Obiettivo e radice:** `CONFIG obiettivo B`, radice = posizione iniziale (muove il Bianco: per il Nero la
  radice è un nodo dell'avversario). Lo scheletro lo dice già (`obiettivo`, `radice`), la guida controlla
  che coincidano. Da vedere nella prova a secco: le prove locali usano tutte una radice di X; che `crea`,
  `componi` e il pianificatore accettino una radice dell'avversario non è ancora provato.
- **Pianificatore a soglia (ripiego):** è generico (`soglia.py` lavora sui nodi di X dello scheletro, X = il
  Nero); il ricostruttore va chiamato con `--obiettivo B`. Da provare una volta su un ventaglio del Nero
  (`ripiego_misura` / `prova_soglia` con un ventaglio B), perché finora ogni misura del ripiego è del Bianco.
- **Controllo finale:** `dama_verify cert --richiesta NON_PERDE B <posizione iniziale> …`. Il verificatore
  non cambia.
- **Nessuna riga nuova nel registro, nessun campo nuovo in CONFIG.**

### 27.3 Disco e memoria

- **Pozzo:** §8.3 stimava 330–530 GB (80–1 150) con il gestore e certificati in testo. Con il secondo stadio
  parallelo e le foglie binarie va rifatto sul Bianco finito: dimensione del pozzo del Bianco
  (`du` di `certificati/`) diviso per le sue uscite dure (~500) e per quelle facili, poi moltiplicato per
  1 171 e 2 740. Il disco del nodo (8,7 TB) basta comunque; `disco_max_gb` (oggi 400) va alzato se la
  misura sul Bianco lo chiede.
- **Stati:** con la regola a soglia e il lavoro parallelo non ci sono stati del gestore da parcheggiare;
  restano le cartelle dei lavori (certificato + archivio su disco del lavoratore) fino alla verifica.
- **Controllo finale:** ~9 MB/s e ~0,3 GB di memoria propria per GB di pacchetto binario (§19.4). Pacchetto
  del Nero ≈ 0,6 × il pozzo in testo ≈ **200–320 GB** → **≈ 6–10 ore** e **≈ 60–95 GB** di memoria
  propria (più le pagine del database, recuperabili). Sta in un lavoro da 200 GB e in 1 800 minuti; il caso
  peggiore di §8.3 (1 150 GB in testo) no: in quel caso si misura prima sul Bianco.

### 27.4 Quale lavoratore

- **Il lavoratore riunito di `main`** (`c249567`: letture della tabella senza blocco, tratto finale con
  tutti i thread) e **l'archivio compatto** (`CompactArchive`, `solver/src/team_archive.hpp`, circa 4 volte
  meno memoria per record). La campagna del Bianco in corsa usa il lavoratore di prima.
- **Che cosa serve alla guida per cambiare:** nulla nel codice, se la riga di comando resta la stessa
  (`risolvi --modo indizi --threads --mib-tabella --mib-archivio --max-secondi --indice-db --formato binario
  --uscita`, `esito.txt` scritto per ultimo con `impronta`). Cambiano i **numeri della CONFIG**: con
  l'archivio compatto la stessa `archivio2p` tiene ~4 volte più record (meno `archivio_pieno`) oppure si
  abbassa a parità di record; la formula del picco «tabella + 3 × archivio» (§22.2) non vale più.
- **Riprova necessaria prima del Nero:**
  1. rete rapida e, sul cluster, il percorso della campagna con il nuovo lavoratore e la CONFIG vera
     (come 37218/37220: ventaglio C028, soglia, due corsie, SIGTERM in mezzo, certificato unico `VALIDO`);
  2. un piccolo campione di uscite dure **del Nero** (10–20, come 37184 per il Bianco) per fissare `soglia0`,
     `archivio2p` e `picco2p_gb` (picco misurato in `statistiche.txt`, `memoria_picco_rss`);
  3. con l'aiutante (§26), lo stesso percorso con guida e aiutante.

### 27.5 Lezioni del Bianco da chiudere prima

- **Percorso con la stessa CONFIG provato:** sì per il Bianco (37218, 37220); per il Nero va rifatto con
  il nuovo lavoratore e la CONFIG del Nero (27.4).
- **Arresto e ripresa:** provati (qdel a metà, riverifica, §25); restano da vedere sul cluster un SIGTERM
  durante una verifica in sottofondo (coperto solo in locale) e la ripresa con l'aiutante (§26.4).
- **Più lavori:** l'aiutante sullo stesso nodo (§26) va usato e misurato sul Bianco (chiusure l'ora con e
  senza) prima di contarci per il Nero.
- **Coda oltre il terzo tentativo:** il Bianco dirà quante uscite servono più di 3 giri e quanto costano
  (dalle righe `CORSA2` e `PARALLELO` del registro: tentativi per uscita, secondi, motivo). Con `giri 0` nulla
  le ferma se non il limite del lavoro PBS: per il Nero decidere prima se mettere `soglia_max` (§22.2).
- **Stima:** rifare quella del Nero con i numeri del Bianco (core-ore per uscita dura, quota di uscite
  oltre 3 tentativi, dimensione del pozzo), non solo con il campione.

### 27.6 Condizioni per partire (lista)

1. Campagna del Bianco finita: certificato unico `VALIDO` dal verificatore non modificato.
2. Numeri del Bianco raccolti: core-ore per uscita dura, tentativi per uscita (quanti oltre 3), pozzo e
   pacchetto finale in GB, tempo e memoria del controllo finale.
3. `scheletro_B.txt` costruito (costo minimo, pavimento chiuso −3), controllato, impronta annotata, numero di
   uscite spiegato (3 912 attese).
4. Stato iniziale `_libro_carico/campagna/B` creato e provato a secco (`prova_a_secco.py`): 3 912
   `non_provata`, righe di comando giuste per obiettivo B.
5. Script di lancio per il Nero (copia di `campagna_bianco.sh` per B, etichetta e cartella proprie), con
   `grep -c $'\r'` a 0.
6. Lavoratore riunito con archivio compatto: rete rapida e rete completa verdi; percorso sul cluster con la
   CONFIG vera `VALIDO`; picchi e archivio rimisurati (CONFIG aggiornata).
7. Campione di 10–20 uscite dure del Nero: tutte le chiusure `VALIDO`, soglia e picchi fissati.
8. Ripiego a soglia provato una volta su un ventaglio del Nero (obiettivo B nel ricostruttore).
9. Aiutante provato sul cluster (§26.4) e usato almeno una volta sulla campagna del Bianco.
10. Decisione su `soglia_max` (0 = nessun limite) per il Nero.
11. Disco: `disco_max_gb` e spazio libero del nodo scelti sulla misura del pozzo del Bianco; nodo con il
    database completo (cpu02–cpu05) libero.
12. Via libera dell'utente.

## 28. Ripiego a soglie crescenti, lavoratore riunito, ritorno a gen 1 (19 novembre)

Decisione dell'utente (19 novembre, 18:00): cambiare la mossa di X è l'ultima spiaggia; prima la stessa uscita con
soglie crescenti (15, 30, 60 minuti), poi, dalle misure, si deciderà quando cambiare una mossa. Dopo verrà lo studio
del perché le uscite non si chiudono in 15 o 30 minuti. Il coordinatore ha fermato guida (37240) e aiutante
(37238) alle 18:01 (gen 3, 4 475 uscite, 3 261 certificati nel pozzo). Ramo `sol/campagna`: `main` (`6bf2d9e`)
unito in `6ca6dc7`, codice in `1bc1a46`.

### 28.1 Che cosa è successo davvero in gen 2 e gen 3 (difetto del vecchio ordine)

Dal registro dello stato vivo (copia dei file piccoli; righe 7 080–7 135):

- **Nessuna uscita è stata provata a 30 minuti.** Nel registro ci sono 25 righe `CORSA2`, tutte a 15 minuti
  (13 `archivio_pieno`, 12 al tetto di tempo), e 436 righe `PARALLELO`, tutte del primo tentativo. Dopo
  l'installazione di gen 2 (riga 7 118) il pianificatore ha scritto subito altre righe e installato gen 3 (riga
  7 129) senza alcun lavoro in mezzo; poi sono partiti 1 394 lavori singoli del primo stadio di gen 3.
- **Otto «riuscite» erano ventagli vuoti** (righe 7 119–7 126): i 5 nodi con una sola mossa ammessa (giro 1, 30
  minuti) e i 3 nodi «chiusi con la seconda mossa». In gen 2 quei nodi non c'erano più nello scheletro (la mossa
  di un antenato era cambiata): il loro ventaglio era vuoto e `esito_prova` dava `RIUSCITA` perché «tutte le
  uscite del ventaglio sono dimostrate» è vero su un insieme vuoto.
- **Una «fallita» era un'uscita attribuita a un altro nodo** (riga 7 127): il nodo
  `W:W19,21,22,24,…:B…,12,13` è caduto sulla seconda mossa per l'uscita `W:W15,17,22,25,…:B…,10,13,16`, che aveva
  fallito a 15 minuti in gen 1 sotto un altro padre di X e in gen 2, rimescolato lo scheletro, era finita nel suo
  ventaglio. `fallita_dopo` conta la `CORSA2` più recente dell'uscita anche se è precedente all'apertura del
  record (scelta voluta per il gestore, che riprende i minuti cumulati); col lavoratore parallelo, che riparte da
  zero, significa dare a un nodo il fallimento di un altro.
- **Uscite di gen 1:** 2 097, di cui 2 011 certificate e 86 no: 25 fallite a 15 minuti e 61 mai partite (stessa
  unità di una fallita). Nessuna uscita di gen 1 si è chiusa durante gen 2/3. Nel pozzo ci sono 1 250 certificati
  di uscite fuori da gen 1 (gen 3, primo stadio).

**Corretto:** un ventaglio vuoto non è più riuscito (`soglia.esito_prova`; prova `test_ventaglio_vuoto_non_riuscito`).
**Non corretto** (resta com'è, documentato): l'attribuzione di un fallimento precedente a un nodo nuovo. Il vecchio
ordine resta selezionabile (`ordine_ripiego mosse`), non predefinito.

### 28.2 La regola nuova (`ordine_ripiego soglie`, predefinita)

- CONFIG: `ordine_ripiego soglie` e `soglie 15,30,60` (minuti, lista configurabile). Nessun record del ripiego,
  nessun cambio automatico della mossa di X, **nessun blocco fra uscite sorelle**: ogni uscita dello scheletro
  corrente prova le soglie della lista in ordine, ciascun tentativo **da zero** (il lavoratore parallelo non salva lo
  stato: 15 + 30 + 60 da zero costano 105 minuti di squadra contro 60 ripresi; riprendere richiede di toccare il
  lavoratore, non fatto).
- Prima tutte le uscite dovute alla prima soglia (comprese le 61 mai partite), poi le fallite alla seconda, poi
  alla terza (`soglia.da_lavorare_soglie`: ordinate per soglia, poi per uscita). In un giro di `esegui` un'uscita
  si prova una volta; il giro successivo di `campagna_bianco.sh` la porta alla soglia dopo.
- **Taglia del tentativo = taglia della sua soglia**: la i-esima soglia usa il i-esimo valore di `core2p`,
  `tabella2p`, `archivio2p`, `picco2p_gb` (oltre l'ultimo, l'ultimo). Il valore usato è in `taglia.txt` della
  cartella e in fondo alla riga `parallelo avvio … taglia N` di `lanci.log`. Il nome della cartella del tentativo k
  non cambia formula.
- Dopo l'ultima soglia l'uscita resta **«oltre soglia»**: la campagna continua sulle altre; alla fine
  `campagna_bianco.sh` non compone, scrive `aperte.txt` (elenco con la storia) e `aperte.tsv` nell'`OUT` e termina.
  `riassunto.txt` ha la riga `soglie …; dovute 15:N 30:M …; oltre_soglia K`.
- Un `PERDE_INDIZIO` del lavoratore parallelo (`CORSA2 … FERMA`) chiude la serie dell'uscita (con l'arresto
  automatico la guida si ferma comunque).
- **Il cambio di mossa** si fa solo con `campagna.py cambia-mossa <stato> --nodo N [--mossa M] --comando-mosse …
  --comando-forza … [--secco]` (§28.7).
- Uno stato creato prima di questa sezione, senza la chiave, resta nell'ordine vecchio finché la CONFIG non si
  cambia esplicitamente.

### 28.3 Il lavoratore riunito per tutti i tentativi

`main` unito senza conflitti (dalla base comune `sol/campagna` ha toccato solo `campagna/` e `docs/CAMPAGNA.md`,
`main` solo `solver/`, `tools/` e altri documenti). La guida e l'aiutante compilano `dama_solver_par` dagli stessi
sorgenti, quindi ogni tentativo usa il lavoratore riunito (archivio di squadra compatto, uscita aperta senza
fusione). Controlli:
- la riga di comando (`risolvi --obiettivo --fen --db --modo indizi --threads --mib-tabella --max-secondi
  --max-secondi-totali --indice-db`, `opzioni2p`, `--mib-archivio`, `--uscita`) è accettata così com'è
  (`solver/src/main.cpp` non è cambiato);
- `esito.txt` è ancora l'ultimo file, con la riga `impronta`; `statistiche.txt` ha `espansioni`, `memoria_picco_rss`,
  `archivio_np`, `archivio_pe`, `memoria_archivio_allocata`: la lettura della guida non cambia;
- con `--chiusura-finale no` e `--max-espansioni 10¹⁴` un'uscita che non chiude (tempo o archivio pieno) **non**
  riversa l'archivio compatto nell'archivio seriale (`parallel.cpp`, commit `11c424f`): era la causa del picco di
  430 GB di 37222. La fusione resta solo per stallo, chiusura finale, resoconto leggero a budget di espansioni,
  certificati figli, `--archivio-scrivi` e resoconto `PERDE_INDIZIO`: nessuno di questi nella campagna (il primo è
  raro, l'ultimo ferma comunque la guida);
- `--mib-archivio` conta ora 28 B per record (misurati 21–26 B): lo stesso numero di MiB tiene circa 3,5 volte i
  record di prima.

### 28.4 Misure del lavoratore riunito e CONFIG proposta

**Misure** (`campagna/cluster/misura_soglie.py`: `dama_solver_par risolvi` con la stessa riga di comando della guida,
13 core su un socket, campioni di `smaps_rollup` ogni 10 s; uscite del Bianco **ferme a 15 minuti** col lavoratore di
prima; ogni chiusura controllata dal verificatore non modificato). 37353 (cpu02), 37354 (cpu05), 37355 (cpu02):

| lavoro | uscita (prima: tentativo a 15 min) | tabella / archivio (MiB) | esito | s | espansioni | record | archivio allocato | picco RSS | resto |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 37353 | `W:W18,19,22,24,…:B…,13,15` (`archivio_pieno` a 667 s) | 49152 / 57344 | **NON_PERDE, VALIDO** | 574 | 2,71 G | 400 M | 8,4 GB | 88,7 GB | 28,8 |
| 37355 | `W:W15,21,23,25,…:B…,10,16` (tempo) | 49152 / 57344 | **NON_PERDE, VALIDO** | 502 | 2,48 G | 234 M | 6,0 GB | 92,0 GB | 34,5 |
| 37355 | `W:W18,21,24,…:B…,12,19` (tempo) | 49152 / 57344 | **NON_PERDE, VALIDO** | 2 281 | 10,93 G | 989 M | 23,2 GB | 111,4 GB | 36,7 |
| 37354 | `W:W11,19,21,23,…:B…,13,16,20` (tempo) | 24576 / 16384 | **NON_PERDE, VALIDO** | 916 | 1,52 G | 136 M | 3,1 GB | 61,1 GB | 32,2 |
| 37354 | idem | 49152 / 28672 | **NON_PERDE, VALIDO** | 916 | 0,97 G | 98 M | 2,2 GB | 74,3 GB | 20,6 |
| 37354 | `W:W17,24,25,28,…:B…,9,14` (`archivio_pieno` a 834 s) | 24576 / 16384 | IGNOTO tempo | 938 | 4,44 G | 392 M | 8,4 GB | 51,1 GB | 16,9 |
| 37354 | `W:W15,19,23,25,…:B…,13,16` (tempo) | 24576 / 16384 | IGNOTO tempo | 933 | 4,36 G | 333 M | 8,4 GB | 72,3 GB | 38,1 |

(resto = picco − tabella − archivio allocato: pagine del database mappate, squadra, coda di lavoro; GB.)

- **Il lavoratore riunito chiude 4 delle 6 uscite provate** che col lavoratore di prima non avevano chiuso in 15
  minuti: due con tabella da 48 GiB in 8–10 minuti, una a 38 minuti (taglia da 60), una lenta (1–1,7 M espansioni/s)
  a 15 minuti con tutte e due le tabelle. Le due ferme a 15 minuti con la tabella da 24 GiB non sono state provate con
  la tabella grande. Le altre corrono a 4,4–5,1 M espansioni/s a 13 core (prima 2,8–3,5).
- **L'archivio non è più il limite a 15–30 minuti**: 0,09–0,15 record per espansione, 21–26 B per record allocati;
  a 15 minuti al più 392 M record (8,4 GB). Le 13 uscite ferme per `archivio_pieno` col lavoratore di prima
  (24 GiB a ~96 B per record = 268 M record) avrebbero oggi 3,5 volte il posto.
- **Resto 17–38 GB** a 15 minuti (34,5 a 8 minuti con la tabella grande); due lavoratori insieme nello stesso
  lavoro PBS: cgroup 104–125 GB per 103–112 GB di RSS sommato.

**CONFIG proposta** (tre taglie, una per soglia; tabella da 48 GiB per tutte, scelta dell'utente per le uscite
lente: tutte le 86 rimaste lo sono; archivio dimensionato sul caso peggiore misurato di 5,1 M espansioni/s × 0,15
record/espansione, a 28 B per record del budget):

| chiave | valore | perché |
|---|---|---|
| `ordine_ripiego` / `soglie` | `soglie` / `15,30,60` | decisione dell'utente |
| `core2p` | `13,13,13` | due corsie da 13 per lavoro PBS, una per socket (§21.6) |
| `tabella2p` | `49152,49152,49152` | 48 GiB = 51,5 GB; la prima taglia passa da 24 a 48 GiB (37353, 37355: chiusure in 8–10 minuti) |
| `archivio2p` | `20480,36864,65536` | 0,77 / 1,38 / 2,45 G record: 15 / 30 / 60 minuti al ritmo massimo misurato |
| `secondi2p` | `900,1800,3600` | non usati con la soglia (il tetto è la soglia); messi uguali per chiarezza |
| `picco2p_gb` | `105,130,165` | 51,5 + archivio pieno a ~26 B/record (18 / 36 / 64 GB) + resto 35–45 GB (crescente col tempo) |
| `memoria2p_gb` | `195` | invariato (lavoro PBS da 200 GB) |

Ammissione (Σ (picco − 20) + 20 ≤ 195): **due tentativi da 15 minuti insieme** (190 GB) per lavoro; un tentativo da
30 o da 60 minuti **da solo** nel suo lavoro (15 + 30 = 215, 30 + 30 = 240, oltre). Quindi, con guida e aiutante
(due lavori da 200 GB su cpu03, 503 GB): **4 ricerche vive** finché ci sono uscite alla prima soglia; **2** (una per
lavoro) durante i tentativi da 30 e da 60 minuti, con l'altra corsia di ogni lavoro ferma. Poiché le soglie vanno in
ordine (prima tutte a 15), il secondo caso arriva quando restano solo le uscite lente. Memoria vera del nodo nel caso
peggiore: 2 × 195 = 390 GB dichiarati (le pagine del database contate due volte), sotto i 503 GB.
L'arresto per «memoria fuori piano» scatta oltre 1,25 × il dichiarato (131 / 163 / 206 GB): solo per anomalie.

Alternativa non proposta (per avere 4 corsie anche a 30 minuti): tabella da 24 GiB anche per la seconda taglia
(picco ~100 GB): contraddice la scelta dei 48 GiB per le uscite lente.

**Sessanta minuti.** La sola misura lunga (37355, seconda uscita) ha chiuso a 38 minuti, con l'RSS cresciuto
regolarmente (campioni ogni 10 s) fino al picco di 111,4 GB alla fine (archivio 23,2 GB per 989 M record, 23,5 B per record; resto 36,7 GB).
Allo stesso passo un tentativo che arriva a 60 minuti avrebbe ~1,6 G record e un picco di ~130 GB; il dichiarato di 165
copre l'archivio pieno (2,45 G record). Un picco misurato a 60 minuti pieni non c'è: lo darà la campagna
(`memoria_picco_rss` di ogni tentativo è in `aperte.tsv`).

### 28.5 Ritorno allo scheletro di gen 1: comando e prova a secco

Comando (sullo stato vivo, guida e aiutante fermi, dopo il cambio esplicito della CONFIG):
`campagna.py configura W --imposta ordine_ripiego=soglie --imposta soglie=15,30,60 …` (valori di §28.4), poi
`campagna.py ritorna W --scheletro 799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0`. Sul cluster li
eseguono, nell'ordine, `campagna/cluster/ritorno_bianco_secco.sh` (copia dei file piccoli nello scratch del lavoro)
e `ritorno_bianco.sh` (stato vivo): §28.9.

Che cosa garantisce: registro solo in aggiunta (27 righe: `CONFIG`, 25 `FINE_PROVA … ANNULLATA -`,
`SCHELETRO 799ed7e3… 4`); pozzo e cartelle intatti; ogni uscita di gen 1 con un certificato `VALIDO` resta
dimostrata (`Stato.prova` non guarda la generazione); i certificati delle uscite fuori da gen 1 restano nel pozzo,
inutilizzati; le soglie già fallite contano (un'uscita fallita a 15 minuti riparte da 30; una chiusa resta chiusa);
nessuna mossa forzata sopravvive (`forzate` vuoto). Gen 4 ha lo scheletro e l'impronta di gen 1.

**Prova a secco sulla copia dei file piccoli dello stato vero** (CONFIG `7fcb9f3b…56cd`, registro `7279af46…e4e5`,
11 024 righe; copiati alle 18:07 da cpu03 in sola lettura; eseguita con `ritorno_bianco_comune.sh` su una copia
locale, poi `ritorna` di nuovo con `--secco`; lo stato vivo non è stato toccato):

```
prima: gen 3, scheletro 74a79edc7d669bcf, uscite 4475, nodi del ripiego 25
dopo: gen 4, scheletro 799ed7e32c0d01d3, nodi del ripiego annullati 25
uscite 2097: certificate 2011 (risolta_parallelo 411, risolta_singolo 1600); da fare 86 (primo stadio 0;
  secondo stadio a 15 min 61, a 30 min 25); oltre l'ultima soglia 0; da verificare 0; perse o in errore 0
riassunto: soglie 15,30,60; dovute 15:61 30:25; oltre_soglia 0
```

- **Uscite totali 2 097; certificate 2 011** (1 600 dal lavoro singolo, 411 dal lavoro parallelo); **da fare 86**:
  61 alla prima soglia (mai partite: stavano in un'unità fallita) e 25 alla seconda.
- **Le 25 aperte**, ciascuna con **un tentativo** (tentativo 1, soglia 15 minuti, 13 core, tabella 24 GiB, archivio 24
  GiB, lavoratore di prima), esito `IGNOTO`; prossima soglia 30 minuti:

| uscita | secondi | motivo | espansioni (G) |
|---|---:|---|---:|
| `W:W11,19,21,23,25,26,27,29,30,31,32:B1,2,3,4,5,8,9,12,13,16,20` | 954 | `budget_tempo` | 3.37 |
| `W:W15,17,22,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,10,13,16` | 811 | `archivio_pieno` | 2.77 |
| `W:W15,18,21,22,25,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,10,16,17` | 782 | `archivio_pieno` | 2.77 |
| `W:W15,18,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,13,20` | 886 | `archivio_pieno` | 3.12 |
| `W:W15,19,21,23,28,29,30,31,32:B1,2,3,5,6,8,9,12,16` | 949 | `budget_tempo` | 3.25 |
| `W:W15,19,23,25,28,29,30,31,32:B1,2,3,4,5,6,8,13,16` | 954 | `budget_tempo` | 2.86 |
| `W:W15,19,24,25,27,29,30,31,32:B1,2,3,4,5,8,10,12,13` | 951 | `budget_tempo` | 3.03 |
| `W:W15,19,25,27,28,29,30,31,32:B1,2,3,4,5,7,8,10,13` | 927 | `archivio_pieno` | 2.93 |
| `W:W15,21,22,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,20` | 954 | `budget_tempo` | 2.80 |
| `W:W15,21,23,25,26,28,29,30,31,32:B1,2,4,5,6,7,8,9,10,16` | 954 | `budget_tempo` | 3.04 |
| `W:W17,18,24,25,26,28,29,30,31,32:B1,2,3,4,5,6,9,10,11,16` | 955 | `budget_tempo` | 2.92 |
| `W:W17,19,24,25,28,29,30,31,32:B1,2,3,4,5,6,9,11,12` | 953 | `budget_tempo` | 2.90 |
| `W:W17,20,25,26,27,28,29,30,32:B2,3,4,5,8,9,11,12,14` | 860 | `archivio_pieno` | 2.77 |
| `W:W17,22,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,9,11,12,18` | 952 | `budget_tempo` | 2.75 |
| `W:W17,22,25,26,27,29,30,31,32:B1,2,3,4,5,9,11,12,16,19,24` | 951 | `budget_tempo` | 2.96 |
| `W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14` | 834 | `archivio_pieno` | 2.63 |
| `W:W18,19,20,21,23,25,26,27,29,30,31,32:B1,2,3,4,5,7,9,10,11,12,14,16` | 942 | `archivio_pieno` | 2.84 |
| `W:W18,19,22,23,24,26,27,29,30,31,32:B1,2,3,4,5,6,8,9,11,12,14` | 953 | `budget_tempo` | 2.86 |
| `W:W18,19,22,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,10,11,13,15` | 667 | `archivio_pieno` | 1.94 |
| `W:W18,21,23,24,25,26,28,29,30,31,32:B1,3,4,5,6,7,8,9,11,14,15` | 933 | `archivio_pieno` | 2.97 |
| `W:W18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,6,7,8,9,11,12,19` | 954 | `budget_tempo` | 2.84 |
| `W:W18,21,24,25,26,28,29,30,31,32:B1,2,3,4,5,6,7,9,10,14` | 915 | `archivio_pieno` | 2.74 |
| `W:W19,20,21,22,23,25,26,27,29,30,31,32:B1,2,3,4,5,6,7,9,10,12,14,16` | 920 | `archivio_pieno` | 2.81 |
| `W:W20,21,22,25,26,28,29,30,31,32:B1,2,3,4,5,6,8,10,11,13` | 952 | `archivio_pieno` | 2.81 |
| `W:W21,22,24,25,28,29,30,31,32:B2,3,4,5,7,8,9,12,15` | 788 | `archivio_pieno` | 2.79 |

### 28.6 Dati per lo studio delle uscite che non chiudono, e disco

- **Nulla si cancella.** Ogni tentativo raccolto tiene la sua cartella `parallelo/<id>-t<k>`: `u/esito.txt`
  (esito, motivo), `u/statistiche.txt` (espansioni, secondi, `memoria_picco_rss`, record dell'archivio, tempi),
  `u/configurazione.txt`, `u/figli.txt`, `stdout`/`stderr`, `soglia.txt`, `taglia.txt`, `affinita.txt`,
  `pacchetto.txt`. Si cancella, come prima, solo la cartella di un lavoro **ucciso senza esito** (si rifà da capo).
- **`u/parallel.tsv` compresso** con `zstd -3` (sui nodi c'è; altrimenti `gzip -1`) appena il processo del
  lavoratore è uscito, un file alla volta, sui core della riserva delle verifiche; il file originale sparisce solo a
  compressione completa. L'impronta del pacchetto (`pacchetto.txt`, riga `PARALLELO`) è presa **prima** e vale per il
  file non compresso (`zstd -d` lo ridà). Sempre per i tentativi che non chiudono; per quelli che chiudono decide
  `comprimi_chiuse` (1, predefinito: compressi anche loro; 0: lasciati). Alla ripresa la guida comprime i
  `parallel.tsv` rimasti dei tentativi non chiusi (le 25 cartelle di gen 1: circa 25 GB → 6 GB).
- **`aperte.tsv`** nella cartella dello stato (e nell'`OUT`), riscritta dalla guida dopo ogni esito del secondo
  stadio: una riga per tentativo non chiuso di ogni uscita che ne ha avuto uno (anche se poi chiusa o fuori dallo
  scheletro): `uscita stato_uscita prossima_soglia tentativo soglia_min taglia core tabella_mib archivio_mib secondi
  esito motivo espansioni picco_rss_gb archivio_record cartella`. `campagna.py stato <stato> --aperte` dà lo stesso in
  forma leggibile, con la storia di ogni uscita non chiusa.
- **Quanto pesa** (misure 37353–37355): `parallel.tsv` cresce di circa 0,08 GB al minuto di squadra a 13 core
  (765 MB in 9,4 minuti; 1,2 GB in 15); `zstd -3` lo riduce di 4–5,7 volte in 3–7 s per file (765 → 188 MB,
  1 212 → 315 MB, 672 → 118 MB). Un'uscita che fallisce 15 + 30 + 60 minuti lascia circa 8,5 GB grezzi, **≈ 2 GB
  compressi**; le altre cartelle 1–3 MB più il certificato quando chiude (nel pozzo con un collegamento, nessun
  doppione). Le 435 cartelle di oggi occupano 94 GB su disco, quasi tutti `parallel.tsv` di tentativi chiusi: con
  `comprimi_chiuse 1` le cartelle nuove ne occupano un quarto. `disco_max_gb` conta certificati e stati del gestore
  (oggi 74 GB di pozzo su 400): i `parallel.tsv` non entrano nel conto; con al più qualche decina di uscite oltre i
  15 minuti (decine di GB compressi) il disco del nodo (8,7 TB, 200 GB minimi liberi) non è un limite.

### 28.7 Comandi nuovi

- **`campagna.py configura <stato> --imposta CHIAVE=VALORE … [--secco]`**: l'unico modo di cambiare la CONFIG a
  campagna iniziata. Scrive la CONFIG precedente in `config_storia/<sha>.json`, la nuova in `CONFIG.json` e la riga
  `CONFIG <sha nuova> <sha precedente>` nel registro; stampa le differenze. Rifiuta se un'altra guida tiene lo stato
  (`LOCK`), se una chiusura aspetta la verifica, se l'aiutante ha prese. Le chiavi aggiunte dopo la creazione dello
  stato prendono il valore predefinito (e compaiono fra le differenze). Le cartelle dei tentativi lanciati con la
  CONFIG di prima si ritrovano col loro nome (la guida cerca anche con le CONFIG di `config_storia/`).
  `esegui` rifiuta di partire se `CONFIG.json` non è quella dell'ultima riga `CONFIG` (cambiata a mano). L'aiutante,
  se la CONFIG cambia mentre gira, non lancia più nulla ed esce: va rilanciato.
- **`campagna.py ritorna <stato> --scheletro SHA [--secco]`**: solo con `ordine_ripiego soglie`. Annulla ogni
  record del ripiego (`FINE_PROVA <nodo> <giro> <indice> ANNULLATA -`: la sua mossa forzata non vincola più nessuna
  ricostruzione), poi reinstalla lo scheletro (`SCHELETRO <sha> <gen+1>`), che deve essere già stato installato in
  questo stato. Il registro cresce soltanto; certificati, pozzo e cartelle non si toccano. Stampa il resoconto
  (uscite, certificate, da fare per soglia, oltre soglia, e per ogni uscita non chiusa la storia dei tentativi).
- **`campagna.py cambia-mossa <stato> --nodo N [--mossa M] --comando-mosse … --comando-forza … [--secco]`**: solo
  con `ordine_ripiego soglie`. Il nodo di X riceve un record (`MOSSE` la prima volta, poi `PROVA` con la mossa
  scelta, o la successiva nell'ordine del libro) e lo scheletro si ricostruisce con tutte le mosse dei record
  forzate, come faceva il pianificatore; le uscite nuove del ventaglio partono dalla prima soglia. Se la
  ricostruzione fallisce il record si annulla e lo scheletro resta. I comandi del ricostruttore sono quelli di
  `campagna_bianco.sh` (`$R --mosse {nodo} --uscita {uscita}` e `$R --scelte {scelte} --forzate {forzate}
  --vietate {vietate} --dimostrate {dimostrate} --uscita {uscita}`).
- `--secco` (tutti e tre): il comando gira davvero, ma su una copia dei file piccoli (CONFIG, registro, scheletri,
  `config_storia/`, `ripiego/`) in una cartella temporanea; lo stato non si tocca.
- `campagna.py stato <stato> --aperte`: il resoconto della regola nuova.

### 28.8 Prove

**Locali** (`campagna/tests/test_soglie.py`, lavoratore parallelo finto che ora scrive anche `parallel.tsv`, lavoratore
seriale e verificatore veri; soglie di 1,2 / 2,4 / 3,6 secondi):
- `test_soglie_crescenti_sorelle_non_bloccate`: tre uscite sorelle sotto lo stesso padre di X; una fallisce alla prima
  soglia e chiude alla seconda, una fallisce a tutte e tre e resta «oltre soglia», una chiude subito. Nessun record,
  nessun cambio di mossa (gen 1), prima tutte alla prima soglia, poi la seconda, poi la terza; taglia di ogni tentativo
  = taglia della sua soglia (`taglia.txt`, `lanci.log`); `aperte.tsv` con i 4 tentativi non chiusi; ogni
  `parallel.tsv` compresso con l'impronta nel pacchetto; `stato --aperte` e `riassunto.txt` danno l'uscita oltre
  soglia; `componi` rifiuta finché resta aperta.
- `test_ventaglio_vuoto_non_riuscito`: il difetto di gen 2 (§28.1).
- `test_ritorno_allo_scheletro_di_gen1`: ordine vecchio come il Bianco (un'uscita fallita, le sorelle mai partite,
  cambio di mossa → gen 2 con un'uscita nuova chiusa); `configura` (riga `CONFIG`, `config_storia/`, tabella della
  seconda taglia cambiata); `ritorna --secco` non tocca il registro; `ritorna` annulla il record e reinstalla gen 1
  come gen 3; le sorelle partono dalla prima soglia, l'uscita fallita dalla seconda con la taglia nuova, tutto chiude;
  il certificato dell'uscita di gen 2 resta nel pozzo e non entra nella chiusura; certificato unico `VALIDO`; una
  CONFIG cambiata a mano fa rifiutare `esegui`.
- `test_cambia_mossa_esplicito`: un'uscita oltre l'ultima soglia non fa cambiare nulla; `cambia-mossa --secco` non tocca
  il registro; `cambia-mossa` porta il nodo all'altra mossa (gen 2), l'uscita nuova parte dalla prima soglia e chiude;
  certificato unico `VALIDO`.
- `test_ripresa_dopo_sigterm`: SIGTERM al gruppo di processi della guida (il qdel) durante il tentativo alla seconda
  soglia: nessun esito, nessun `ARRESTO`; alla ripresa il tentativo riparte da zero **alla stessa soglia** e con la
  stessa taglia, poi chiude; certificato unico `VALIDO`.
- Le prove del vecchio ordine (`test_ripiego.py`) girano con `--ordine-ripiego mosse`; tre prove di
  `test_parallelo.py` con la soglia indicano `--soglie`.

**Rete rapida** (WSL, `campagna/tests/esegui_test.sh`): **68 verdi** (10 + 20 + 13 + 20 + 5), `test_parallelo.py`
compreso.

**Sul cluster: 37356** (`campagna/cluster/prova_soglie.sh`, etichetta `provasoglie`, cpu05 vuoto, 28 core, 200 GB,
codice di `1bc1a46`, lavoratore riunito compilato dai sorgenti: `dama_solver_par 479cdc16…`, verificatore non
modificato `289fd71a…`, lo stesso della campagna). Ventaglio C028 (70 uscite), ordine `soglie` con soglie accorciate
**0,5 / 1,5 minuti**, guida e aiutante nello stesso lavoro PBS su metà dei core ciascuno (2 corsie da 6 core per parte;
taglie 8/8/16 GiB di tabella, 4/8/8 GiB di archivio), SIGTERM al primo aiutante 60 s dopo il suo primo lancio e un
aiutante nuovo al suo posto:
- primo stadio 63 chiuse, 7 al secondo stadio; **alla prima soglia (30 s di tetto) 1 chiusa, 6 no**; alla seconda
  (90 s) **4 di quelle 6 chiuse** (50–88 s), **2 oltre l'ultima soglia** (`IGNOTO budget_tempo` a 91 s): la guida
  si è fermata riferendo le due uscite (`aperte-prima.log`, `aperte-prima.tsv`), nessun record, nessun cambio di
  mossa, scheletro sempre gen 1;
- poi il **cambio esplicito della CONFIG** (`configura --imposta soglie=0.5,1.5,20`: riga `CONFIG 1e66ab37… ecf303b0…`
  nel registro); l'aiutante in corsa ha visto la CONFIG cambiata ed è uscito da solo («CONFIG cambiata dall'avvio»);
  un aiutante nuovo; alla terza soglia (1 200 s) le due uscite hanno chiuso in 264 e 132 s;
- taglie per soglia nelle righe `parallelo avvio`: tetto 30 s → taglia 1 (7 lavori), 90 s → taglia 2 (6), 1 200 s →
  taglia 3 (2); al più **2 lavoratori vivi per parte** (guida e aiutanti, dai tempi di `lanci.log`), corsie sui core
  giusti; nessuna cartella avviata due volte senza interruzione, nessuna presa rimasta, codici degli aiutanti 0;
  nessuna `GUARDIA`, nessun `ARRESTO`, nessun `INTERROTTO`;
- `aperte.tsv` finale: le 8 righe dei tentativi non chiusi (6 alla prima soglia, 2 alla seconda), tutte di uscite poi chiuse;
- **certificato unico `VALIDO`** dal verificatore non modificato: 70 uscite (63 lavoro singolo, 7 lavoro parallelo),
  71 file (70 binari), 1,17 GB; controllo finale 130,9 s, 7,1 GiB di RSS.
- Non colpito qui: un SIGTERM all'aiutante a metà di un lavoro (i lavori del primo aiutante duravano 28–34 s, il
  segnale è arrivato fra un lavoro e l'altro); è coperto da 37232 (§26.6) e dalle prove locali. La ripresa dopo il
  SIGTERM della guida nell'ordine nuovo è coperta dalla prova locale `test_ripresa_dopo_sigterm`.

### 28.9 Procedura per ripartire (la esegue il coordinatore)

Da Git Bash nella radice della copia `sol/campagna` (commit di questa sezione). Guida e aiutante fermi da 18:01;
lo stato è `/scratch_local/<user>/dama/campagna/campagna2/W` su cpu03.

1. **Controlli.**
   ```
   git log --oneline -1                                   # il commit di questa sezione
   grep -c $'\r' campagna/cluster/campagna_bianco.sh campagna/cluster/aiutante_bianco.sh campagna/cluster/ritorno_bianco*.sh   # tutti 0
   ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"     # nessun sol-campagna2, sol-aiutante2, sol-ritorno
   ssh -o BatchMode=yes <cluster> "ls /scratch_cpu03/<user>/dama/campagna/campagna2/W/aiuto/unita | wc -l"   # 0
   ```
   Se `aiuto/unita` non è vuota: un aiutante è ancora vivo o è morto con una presa; prima di andare avanti
   controllare con `qstat` e, se nessun lavoro gira, riferire (non cancellare a mano).
2. **Prova a secco sul nodo** (copia dei file piccoli nello scratch del lavoro; lo stato vivo si legge soltanto):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh ritorno 2 15 8 campagna/cluster/ritorno_bianco_secco.sh campagna
   ```
   Da controllare in `_cluster/ritorno/<id>/`: `job.log` termina con «stato vivo non toccato (registro e CONFIG
   identici)»; `configura.txt` ha le differenze di §28.4 e la riga `CONFIG … -> …`; `ritorna.txt` dice
   `prima: gen 3 … uscite 4475, nodi del ripiego 25`, `dopo: gen 4, scheletro 799ed7e32c0d01d3, nodi del ripiego
   annullati 25` e `uscite 2097: certificate 2011 … da fare 86 (primo stadio 0; secondo stadio a 15 min 61, a 30 min
   25) …` come in §28.5; `prova_a_secco.txt` mostra le righe di comando delle tre taglie con i valori di §28.4.
3. **Ritorno sullo stato vivo** (solo se il punto 2 è come sopra):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh ritorno 2 15 8 campagna/cluster/ritorno_bianco.sh campagna
   ```
   Da controllare: `ritorna.txt` uguale a quello del punto 2 (stesse cifre); `dopo.sha256` (registro e CONFIG
   nuovi); in `registro.log` le ultime 27 righe sono `CONFIG`, 25 `FINE_PROVA … ANNULLATA -` e
   `SCHELETRO 799ed7e3… 4`; `riassunto.txt` con `gen 4`, `uscite 2097`, `soglie 15,30,60; dovute 15:61 30:25;
   oltre_soglia 0`.
4. **Lancio** (nell'ordine: prima la guida, poi l'aiutante; entrambi sullo stesso nodo):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
       solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh aiutante2 28 1800 200 campagna/cluster/aiutante_bianco.sh \
       solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
   ```
   (Il lancio ricompila `dama_solver_par` dai sorgenti di questo commit: è il lavoratore riunito.)
5. **Dopo 10–20 minuti** (`scripts/cluster/sol_ritira.sh campagna2 <id>` e `… aiutante2 <id>`):
   - `job.log` della guida: «con aiutante», «riammessi 0, rifiuti veri 0», nessun «CONFIG.json diversa»;
   - `lanci.log`: righe `parallelo avvio … tetto 900s … taglia 1` (le 61 mai partite) e, finite quelle, `tetto 1800s
     … taglia 2`; le righe della corsia hanno `--threads 13`;
   - `stato.txt`/`riassunto.txt`: `gen 4`, `dovute` che scendono, nessun `ARRESTO`;
   - `vivi_insieme.txt` di guida e aiutante: al più 2 ciascuno; `nodo.txt`: memoria libera sopra 15 GB;
   - nell'`OUT` dell'aiutante `lanci-aiutante-<id>.log` con lavori avviati (corsie sui core della seconda metà).
6. **Durante:** `aperte.tsv` nell'`OUT` (una riga per tentativo non chiuso); un `ARRESTO.txt` va guardato prima di
   tutto. Una riga `GUARDIA` o «memoria fuori piano» ferma la guida da sola.
7. **Alla fine** la guida termina in uno di due modi: tutte le 2 097 uscite certificate → `componi` e controllo
   finale (`controllo_finale.log` deve dire `VALIDO`); oppure **uscite oltre i 60 minuti** → `job.log` dice «USCITE
   APERTE OLTRE L'ULTIMA SOGLIA: N» con l'elenco, e `aperte.txt`/`aperte.tsv` hanno la storia. Da lì decide
   l'utente: un'altra soglia (`configura --imposta soglie=15,30,60,120`, guida e aiutante fermi, poi rilancio come
   al punto 4) oppure il cambio di mossa di un nodo (`cambia-mossa`, sul nodo e con il ricostruttore di
   `campagna_bianco.sh`, prima con `--secco`). L'aiutante esce da solo un'ora dopo la fine della guida.
8. **Fermare e riprendere** come prima (§23, §26.5): `qdel` in qualunque momento, rilancio con gli stessi comandi; un
   tentativo in volo riparte da zero alla **stessa** soglia.

### 28.10 Non fatto, e incertezze

- **Ripresa invece di ripartenza da zero:** non fatta (servirebbe toccare il lavoratore: salvare e rileggere
  l'archivio compatto). Con 15 + 30 + 60 un'uscita che arriva in fondo costa 105 minuti di squadra invece di 60.
- **Picco a 60 minuti:** misurato fino a 38 minuti (111 GB); oltre è una stima (≈ 130 GB al passo misurato, 165
  dichiarati per l'archivio pieno).
- **«Resto» della memoria** (pagine del database e squadra) misurato fra 17 e 38 GB a 8–15 minuti; a 60 minuti è
  stimato, non misurato su più uscite: i picchi dichiarati lo prevedono a 40–45 GB.
- Il vecchio ordine ha ancora l'attribuzione a un nodo di un fallimento precedente (§28.1): resta solo se si sceglie
  `ordine_ripiego mosse`.
- `cambia-mossa` è provato solo in locale (ricostruttore finto); sul nodo va eseguito in un lavoro sul nodo dello stato,
  prima con `--secco`, con i comandi del ricostruttore di `campagna_bianco.sh`.
- `parallel.tsv` dei 410 tentativi già chiusi resta non compresso (~90 GB): la guida comprime solo quelli raccolti da
  ora in poi e quelli dei tentativi non chiusi.

## 29. Una squadra per socket: guida e aiutante su socket diversi, taglie lunghe a socket intero (20 novembre)

Ramo `sol/campagna` da `58efde4` (lavoratore con le correzioni di ritmo, `main` `9afbe45`); la campagna gira da 04:10
(guida 37398, aiutante 37400, cpu03).

### 29.1 Il difetto

Con le taglie da 30 e 60 minuti è viva una sola ricerca per lavoro (§28.4). Guida e aiutante occupavano ciascuno metà
dei core di **entrambi** i socket (`--salta-core 14`), con le corsie numerate allo stesso modo (corsia 0 = socket 0):
con una ricerca sola tutti e due sceglievano la corsia 0 e finivano sul socket 0 (guida cpu 0,2,…,26; aiutante
28,30,…,52), con il socket 1 vuoto. Due squadre sullo stesso socket si rallentano dell'11–17 % l'una.

Misura del collega (37372, 37377, 37386, configurazione copiata per thread): una squadra da 26–28 core su un socket
intero fa 9,2–9,35 M espansioni/s, una da 13 circa 6,0; due da 13 sullo stesso socket 9,9 in tutto. Per le taglie
lunghe, che girano comunque una per lavoro, la forma giusta è **una squadra per socket con tutto il socket**: circa
1,5 volte il lavoro nella stessa ora.

### 29.2 Che cosa cambia

- **Ogni lavoro su un socket** (`esegui --socket 0`, `aiuta --socket 1`; `campagna_bianco.sh` e `aiutante_bianco.sh`
  li passano): 28 core fisici dello stesso socket, il primo thread di ogni core. Guida e aiutante non condividono mai
  un socket né un core, qualunque sia la taglia. I figli (lavori singoli, verifiche, compressioni) ereditano l'insieme.
- **Corsie per ogni taglia** (`affinita.corsie_per_taglia`): riserva delle verifiche = gli ultimi 2 core del socket (1
  per socket se il lavoro sta su due socket, come prima); per ogni numero di core di `core2p` le corsie sono pezzi
  consecutivi del resto: con `core2p 13,26,26` due corsie da 13 e una da 26 (= le due da 13 insieme). Una squadra parte
  solo su una corsia **disgiunta da tutte le squadre vive** (anche quelle che hanno già scritto `esito.txt` e non sono
  ancora uscite): nella fase mista una squadra da 26 aspetta che escano quelle da 13, e nessun core è dato due volte.
  Una taglia che non sta in un socket ferma la guida all'avvio con un messaggio (una squadra non si divide fra socket).
- **Correzione anche senza `--socket`** (vecchia disposizione su metà dei due socket): l'aiutante prova le corsie dal
  socket più alto, la guida dal più basso; con una ricerca per lavoro non stanno più sullo stesso socket.
- La riga `corsie del secondo stadio` di `lanci.log` dà `core:cpu` di ogni corsia; `affinita.txt` e la riga `parallelo
  avvio … cpu …` hanno la `Cpus_allowed_list` letta da `/proc/<pid>/status` subito dopo il lancio.
- Nessun cambiamento al registro, alla regola a soglie, al lavoratore.

### 29.3 CONFIG proposta per le taglie lunghe

| chiave | valore | perché |
|---|---|---|
| `core2p` | `13,26,26` | 15 minuti: due squadre da 13 per lavoro (memoria: due insieme ammessi, §28.4); 30 e 60: una squadra da 26 per lavoro |
| `tabella2p` | `49152,49152,49152` | 48 GiB, invariata |
| `archivio2p` | `20480,77824,77824` | 76 GiB = 2,9 G record al budget di 28 B |
| `picco2p_gb` | `105,190,190` | 51,5 (tabella) + ~76 (archivio pieno, 26 B allocati per record) + 55–60 (resto di una squadra lunga) |
| `memoria2p_gb` | `195` | invariato |

- **Archivio.** Una squadra da 26 fa ~9,3 M espansioni/s: 16,7 G in 30 minuti, 33,5 G in 60. Con 0,06–0,09 record
  per espansione (squadre lunghe, §28.4 e nota `TRATTO_SERIALE_INTERNO.md` §7.5) sono 1,0–1,5 G record a 30 minuti e
  2,0–3,0 G a 60: i 2,9 G del tetto bastano fino a ~60 minuti; un'uscita col rapporto più alto misurato (0,15) lo
  riempirebbe verso i 35 minuti (`archivio_pieno`: un tentativo non chiuso, si va alla soglia dopo).
- **Picco.** Il resto (pagine del database, squadra) arrivava a 50–59 GB nelle corse lunghe a 28 core (37222, 37233);
  la nota §7.5 indica `--mib-archivio 81920` come il massimo che tiene una squadra da 28 sotto i 200 GB con la tabella
  da 48 GiB: 76 GiB lasciano ~5 GB in più. Un lavoro PBS da 200 GB ha una squadra lunga alla volta: dichiarato 190 ≤
  195. Due lavori (guida, aiutante) = 2 squadre da 26, una per socket, ciascuna con la sua memoria sul proprio nodo
  NUMA (251 GB per socket).
- **Ammissione:** 13 + 13 (190 GB, 26 core) sì; 26 da sola (190 GB, 26 core) sì; 13 + 26 no (core e memoria): nella
  fase mista la squadra da 26 aspetta.
- **Non misurato:** il picco di una squadra da 26 col lavoratore di `58efde4` a 30–60 minuti. Il dichiarato è una stima
  dalle corse a 28 core del lavoratore precedente; `aperte.tsv` (`picco_rss_gb`) lo darà dai primi tentativi. Con
  l'arresto automatico, un picco oltre 1,25 × 190 non scatterebbe prima del limite del lavoro (200 GB): se il primo
  tentativo da 26 supera ~185 GB va abbassato `archivio2p` (per esempio 65536).

### 29.4 Prove

**Locali** (`campagna/tests/test_soglie.py`, classe `Disposizione`):
- `test_guida_e_aiutante_su_socket_diversi`: su una topologia come cpu03 (2 socket × 28 core × 2 thread, socket
  alternati), guida `--socket 0` e aiutante `--socket 1`: ogni corsia di ogni taglia (13, 26) dentro il socket del suo
  lavoro, la corsia da 26 = il socket meno le 2 di riserva, nessun core comune fra guida e aiutante;
- `test_una_ricerca_per_lavoro_mai_sullo_stesso_socket`: il difetto di §29.1 nella vecchia disposizione (metà dei due
  socket per lavoro): con una ricerca per lavoro la guida va sul socket 0 e l'aiutante sull'1 (sul codice di prima
  entrambi sul socket 0);
- `test_fase_mista_mai_due_squadre_sullo_stesso_core`: con taglie 13 e 26, una 26 non parte se è viva una 13, due 13
  non si toccano; 2 000 avvii e uscite a caso non danno mai un core due volte né toccano la riserva;
- `test_fase_mista_sui_processi`: su questa macchina (`--core-lavoro 4 --socket 0`: due corsie da 1 core, una da 2) due
  lavori alla prima soglia e quello alla seconda soglia (2 core) nello stesso giro: dalle `Cpus_allowed_list` lette dai
  processi, nessuna coppia di lavori vivi insieme sugli stessi core, il lavoro da 2 core ha i suoi 2 core, tutto chiude,
  certificato unico `VALIDO`.

**Rete rapida** (WSL): **72 verdi** (10 + 20 + 13 + 20 + 9).

**Sul cluster: 37426** (`campagna/cluster/prova_socket.sh`, etichetta `provasocket`, cpu02 vuoto, 28 core, 200 GB, codice
di `8f58972` sopra `58efde4`: `dama_solver_par 19896a8d…` compilato dai sorgenti, verificatore non modificato
`289fd71a…`). Ventaglio C028, ordine soglie 0,5 / 1,5 minuti, guida `--core-lavoro 14 --socket 0`, aiutante
`--core-lavoro 14 --socket 1`, taglie 6 / 12 / 12 core (la forma di 13 / 26 / 26 su mezzo nodo), SIGTERM al primo
aiutante a metà di un lavoro e un aiutante nuovo:
- corsie lette dalla guida: `6:0,4,8,12,10,6 | 6:2,16,20,24,26,22 | 12:` le due insieme, riserva `18,14` (tutte CPU
  pari = socket 0 su cpu02); aiutante: le stesse con CPU dispari (socket 1), riserva `19,15`;
- **15 squadre** (8 da 6 core, 7 da 12), dalle `Cpus_allowed_list` lette da `/proc/<pid>/status` dopo ogni lancio e
  confrontate con `affinita.txt` di ogni cartella (`disposizione.json`): **guida solo sul socket 0, aiutanti solo sul
  socket 1, nessuna coppia di squadre vive insieme sugli stessi core, ogni squadra con esattamente i suoi core**;
- tutte e 7 le uscite del secondo stadio ferme alla prima soglia (6 core, 30 s) e chiuse alla seconda (12 core, 15–68 s);
- SIGTERM all'aiutante a metà lavoro: «lavoro fermato …, presa tolta», rifatto dall'aiutante nuovo; nessuna cartella
  avviata due volte senza interruzione, nessuna presa rimasta, codici degli aiutanti 0; nessuna `GUARDIA`, nessun
  `ARRESTO`;
- **certificato unico `VALIDO`** dal verificatore non modificato: 70 uscite (63 lavoro singolo, 7 parallelo), 71 file,
  1,15 GB; controllo finale 127,8 s, 6,3 GiB.
- Non colpita sul cluster la fase mista dentro un lavoro (le squadre da 12 sono partite dopo l'uscita di quelle da 6,
  perché in un giro un'uscita si prova una volta): è coperta dalle prove locali.

### 29.5 Procedura per applicarlo alla campagna viva (la esegue il coordinatore)

Da Git Bash nella radice della copia `sol/campagna` (commit di questa sezione).

1. **Controlli:** `git log --oneline -1`; `grep -c $'\r' campagna/cluster/*_bianco*.sh` (tutti 0);
   `ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"`.
2. **Fermare guida e aiutante:** `ssh -o BatchMode=yes <cluster> "bash -lc 'qdel 37400 37398'"`. Poi
   `ssh -o BatchMode=yes <cluster> "ls /scratch_cpu03/<user>/dama/campagna/campagna2/W/aiuto/unita | wc -l"` deve dare 0
   (l'aiutante al SIGTERM toglie le sue prese; se resta qualcosa, riferire, non cancellare a mano).
   **Che cosa si perde:** i tentativi in volo (da 30 o 60 minuti, 13 core): ripartono da zero, alla **stessa soglia**,
   con la taglia nuova (26 core); al più 60 minuti di una squadra da 13 per ciascuno (2–4 tentativi). Non si perde
   nulla di accettato: un `NON_PERDE` già scritto si raccoglie alla ripresa, una verifica interrotta si rifà.
3. **Prova a secco** (copia dei file piccoli; lo stato vivo si legge soltanto):
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh configura 2 15 8 campagna/cluster/socket_bianco_secco.sh campagna`.
   In `_cluster/configura/<id>/`: `job.log` finisce con «stato vivo non toccato»; `configura.txt` ha `core2p:
   13,13,13 -> 13,26,26`, `archivio2p: … -> 20480,77824,77824`, `picco2p_gb: … -> 105,190,190` (più eventuali chiavi
   rimaste diverse) e la riga `CONFIG … -> …`; `prova_a_secco.txt` mostra, per guida (socket 0, CPU pari su cpu03) e
   aiutante (socket 1, CPU dispari), due corsie da 13, una da 26 e 2 core di riserva, e le righe di comando con
   `--threads 26 --mib-archivio 77824` per i tentativi 2 e 3.
4. **Applicare:** lo stesso con `campagna/cluster/socket_bianco_vero.sh`. Da controllare: `configura.txt` uguale a quello
   del punto 3; nell'ultima riga di `registro.log` la riga `CONFIG`.
5. **Rilancio** (gli script di lancio passano ora `--socket 0` alla guida e `--socket 1` all'aiutante):
   ```
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh campagna2 28 1800 200 campagna/cluster/campagna_bianco.sh \
       solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh aiutante2 28 1800 200 campagna/cluster/aiutante_bianco.sh \
       solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
   ```
6. **Dopo 10 minuti** (`sol_ritira.sh` dei due lavori): in `lanci.log` della guida la riga `affinita' della guida:` con
   le 28 CPU pari 0–54, la riga `corsie del secondo stadio: 13:… | 13:… | 26:…; riserva 52,54`, e righe `parallelo
   avvio … core 26 … cpu <26 CPU pari>`; in `lanci-aiutante-<id>.log` le stesse con CPU dispari; `vivi_insieme.txt`: al
   più 1 squadra da 26 per lavoro (o 2 da 13); `nodo.txt`: carico intorno a 54, memoria libera sopra 15 GB. Al primo
   tentativo da 26 chiuso o fermo: `picco_rss_gb` in `aperte.tsv` (o `memoria_picco_rss` della cartella) sotto i 185 GB;
   se più alto, fermare e abbassare `archivio2p` con `configura` (§29.3).

### 29.6 Riprovare a socket intero le uscite oltre i 60 minuti

L'utente ha autorizzato a riprovarle col codice nuovo; il cambio automatico della mossa di X resta vietato. Quando la
guida finisce con «USCITE APERTE OLTRE L'ULTIMA SOGLIA» (`aperte.txt`): guida e aiutante sono già finiti o si fermano
come al punto 2 di §29.5; poi `oltre_bianco_secco.sh` (prova a secco: `configura.txt` con `soglie: 15,30,60 ->
15,30,60,90`, `aperte.txt` con le uscite che hanno `prossima soglia 90 min`) e `oltre_bianco_vero.sh`, con lo stesso
comando `sol_job.sh configura 2 15 8 … campagna` sul nodo cpu03, e il rilancio del punto 5. Ogni uscita oltre i 60
minuti riceve un tentativo da 90 minuti alla taglia da 26 core (l'ultima taglia vale oltre la lista), da zero: circa
2,3 volte il lavoro del tentativo da 60 minuti a 13 core. Le uscite ancora dovute a 30 o 60 minuti seguono la stessa
lista (anche loro avranno 90 se falliscono a 60). Con 76 GiB di archivio un tentativo da 90 minuti può fermarsi per
`archivio_pieno` sulle uscite con molti record per espansione: si vede in `aperte.tsv`.

### 29.7 Non fatto, e incertezze

- Il picco di una squadra da 26 a 30–60 minuti col lavoratore di `58efde4` non è misurato (§29.3): il primo tentativo
  sulla campagna lo dà.
- La prova sul cluster usa mezzo nodo (14 core per lavoro, taglie 6/12/12): la stessa forma di 13/26/26 su un nodo
  intero, non la stessa scala.
- Le squadre da 13 della prima soglia ora stanno due sullo stesso socket (9,9 M/s in tutto contro 2 × 6,0 su socket
  diversi, misura del collega): per le uscite rimaste alla prima soglia (oggi nessuna) costa circa il 18 %.

## 30. Tentativi brevi ripetuti alla stessa soglia, tetto di espansioni, tabella grande (20 novembre)

Stato al via: §29 applicata dal coordinatore (`core2p 13,26,26`, guida 37434, aiutante 37435); i tentativi da 60 minuti
a 26 core hanno chiuso 8 uscite su 10 (picco 140–143 GB); la guida è finita alle 08:37 con «USCITE APERTE OLTRE
L'ULTIMA SOGLIA: 2», 2 095 certificate su 2 097.

**Perché.** L'esito di un tentativo dipende molto dalla corsa: la prima delle due aperte
(`W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14`, aperta in campagna dopo 27 G espansioni in 60 minuti) ha chiuso a
4,45 G in una corsa di misura indipendente, verificata; SAB_21_22_178 chiude a 3,2–4,9 G circa una corsa su tre e
altrimenti resta aperta oltre 16–23 G. Con una coda così più tentativi brevi indipendenti battono un tentativo lungo;
una tabella più grande aiuta le chiusure entro un tetto fisso (5 su 14 con 160 GiB contro 1 su 14 con 48 GiB a 6 G).

### 30.1 Che cosa cambia

- **`ripetizioni`** (CONFIG, allineata a `soglie`; vuota = 1 per soglia): la soglia i si prova fino a `ripetizioni[i]`
  volte, ogni volta da zero, con la taglia i. `soglie` non deve più crescere: `soglie 15,30,60,15` con `ripetizioni
  1,1,1,6` vuol dire, dopo i 60 minuti, fino a 6 tentativi da 15 minuti con la quarta taglia.
- **Il punto di un'uscita nel piano** (`soglia.passo`) si conta dalle sue righe `CORSA2` (un tentativo arrivato alla
  soglia senza chiudere), in ordine: una riga sotto la soglia che il piano si aspetta lì (storia vecchia) non lo fa
  avanzare. Un tentativo **ucciso senza esito** non scrive `CORSA2`: **non consuma una ripetizione** e si rifà uguale.
  Per uno stato in cui ogni soglia è stata provata una volta, in ordine (la campagna), il conto coincide con la regola di
  §28. L'uscita va **oltre soglia solo dopo l'ultima ripetizione dell'ultima soglia**.
- **Taglia per posto nel piano, non per minuti** (la stessa durata può tornare con un'altra taglia): la guida la calcola
  dal registro e la scrive nella coda dell'aiutante (quinto campo di `aiuto/coda.txt`; una coda di quattro campi resta
  letta come prima). `taglia.txt` e la riga `parallelo avvio … taglia N` la registrano; ogni tentativo ha la sua cartella
  (`-t<k>`), la sua riga `PARALLELO`, `ESITO P`, `CORSA2` e la sua riga in `aperte.tsv`.
- **`espansioni2p`** (CONFIG, un valore per taglia, 0 o vuota = nessun tetto): tetto di espansioni oltre al tetto di
  tempo. La guida mette `--max-espansioni <tetto>` al posto di quello di `opzioni2p` e **`--resoconto finale`** al posto
  di `leggero`: con `leggero`, un budget di espansioni esaurito fa scrivere al lavoratore il resoconto leggero, che
  riversa l'archivio compatto della squadra nell'archivio seriale (`parallel.cpp`: circa 149 B per record invece di
  26; a 8 G espansioni ~0,8 G record = ~120 GB in più). Con `finale` l'archivio resta compatto e il tentativo finisce
  `IGNOTO budget_espansioni` (un tentativo non chiuso come gli altri). Le taglie senza tetto non cambiano.
- `prova_a_secco.py` mostra ogni soglia con taglia, ripetizioni, `--max-espansioni` e `--resoconto`.

### 30.2 Taglia delle riprove

Quarta taglia, per le riprove dopo i 60 minuti: **26 core su un socket, 15 minuti o 8 G espansioni** (a ~9,3 M/s le
due cose arrivano insieme), **tabella 96 GiB** (103 GB), archivio 32 GiB (1,23 G record al budget di 28 B; a 8 G
espansioni 0,5–1,2 G record), picco dichiarato **175 GB**.

- Stima: tabella 103 GB + archivio a 8 G espansioni 13–31 GB (21–26 B per record allocati) + resto del processo a 26
  core. Le corse lunghe della campagna (140–143 GB con tabella 48 GiB dopo 27–30 G) danno 88–91 GB oltre la tabella, ma
  di questi buona parte è archivio (2,5–3 G record); a 8 G il resto proprio (pagine del database, squadra) è stato 29–45
  GB nelle corse misurate (§28.4). Totale atteso 150–180 GB.
- 112 GiB di tabella (120 GB) porterebbero il caso peggiore a ~195 GB: troppo vicino ai 200 GB del lavoro. 96 GiB lascia
  il margine. Una squadra per lavoro (guida sul socket 0, aiutante sull'1): la tabella sta sul socket della squadra
  (circa 250 GB per socket).
- Misura (37445, §30.3): l'uscita aperta ha chiuso in 748 s a 6,29 G con picco 154,6 GB; a 8 G ~161, ad archivio pieno ~167.

### 30.3 Prove

**Locali** (`campagna/tests/test_soglie.py`, classe `Ripetizioni`; rete rapida **80 verdi**: 10 + 20 + 13 + 20 + 17):
- `test_piano_e_passo`: il piano `15,30,60,15` × `1,1,1,6`; il passo dalle `CORSA2` (una seconda riga vecchia a 15 non
  conta; la sesta ripetizione è ancora dovuta dopo cinque; oltre soglia solo dopo la sesta); senza `ripetizioni` una per
  soglia; una lista di lunghezza sbagliata è rifiutata;
- `test_tetto_di_espansioni`: la taglia col tetto ha un solo `--max-espansioni 8000000000` e `--resoconto finale`; quella
  senza tetto resta com'è;
- `test_ripetizioni_alla_stessa_soglia`: soglie 1 s e 2 s × 3; un'uscita fallisce alla prima e alle prime due ripetizioni
  e chiude alla terza; un'altra fallisce tutti e 4 i tentativi e solo allora è oltre soglia; ogni tentativo con la sua
  taglia, la sua cartella e la sua riga in `aperte.tsv`;
- `test_ripetizione_interrotta_non_conta`: SIGTERM al gruppo della guida durante la prima ripetizione: nessuna `CORSA2`,
  nessun `ARRESTO`; alla ripresa la stessa ripetizione riparte da zero e chiude; certificato unico `VALIDO`.

**Sul cluster: 37445** (`campagna/cluster/prova_riprove.sh`, etichetta `provariprove`, cpu02 vuoto, 28 core, 200 GB,
codice `3b43a4e`: `dama_solver_par 2fe82cd6…` compilato dai sorgenti, verificatore non modificato `289fd71a…`).
- **Percorso:** ventaglio C028, guida sul socket 0 e aiutante sull'1 (14 core ciascuno, taglie 6 / 12 / 12), soglie
  `0.5,0.5` con `ripetizioni 1,3` e tetto `espansioni2p 0,150000000,0` sulla seconda taglia; SIGTERM al primo aiutante
  a metà di un lavoro («lavoro fermato …, presa tolta», rifatto). Dei 7 al secondo stadio nessuno ha chiuso al primo
  tentativo (6 core, 30 s); 1 ha chiuso al primo tentativo della seconda taglia, **3 alla seconda ripetizione** (dopo
  un fallimento alla stessa taglia e alla stessa soglia: tentativi brevi indipendenti che chiudono), **3 sono andati
  oltre soglia solo dopo il quarto tentativo** (`aperte-prima.tsv`: 19 righe, motivi
  `budget_tempo` e **`budget_espansioni`**: il tetto di espansioni col lavoratore vero e `--resoconto finale`).
  Poi `configura --imposta soglie=0.5,0.5,20 --imposta ripetizioni=1,3,1` (riga `CONFIG`; l'aiutante vecchio è uscito
  da solo): i 3 hanno chiuso al quinto tentativo (27–83 s). Disposizione dai processi: 27 squadre, guida solo sul socket
  0, aiutanti solo sull'1, nessun core in comune (`disposizione.json` senza errori); nessuna cartella avviata due volte
  senza interruzione, nessuna presa rimasta, codici degli aiutanti 0, nessuna `GUARDIA` né `ARRESTO`. **Certificato
  unico `VALIDO`** dal verificatore non modificato: 70 uscite, 71 file, 1,18 GB; controllo finale 130,5 s, 6,6 GiB.
- **Misura della taglia delle riprove** (stesso lavoro, dopo il percorso): 26 core sul socket 0, tabella 96 GiB,
  archivio 32 GiB, 900 s o 8 G espansioni, `--resoconto finale`, sull'uscita aperta
  `W:W17,24,25,28,29,30,31,32:B1,2,3,4,6,7,9,14`: **NON_PERDE in 748 s a 6,29 G espansioni, verificata `VALIDO`**
  (dama_verify non modificato, 145 s; certificato 1,38 GB). Ritmo 8,8 M/s; 764 M record (0,12 per espansione), archivio
  allocato 16,5 GB (22 B per record); **picco RSS 154,6 GB** (tabella 103,1 + archivio 16,5 + resto 35,0), cgroup 163 GB.
  A 8 G espansioni allo stesso passo: archivio ~21 GB, picco ~161 GB; ad archivio pieno (1,23 G record, ~27 GB) ~167 GB.
  Picco dichiarato **175** (l'arresto per memoria scatterebbe a 219, oltre il lavoro: solo un'anomalia). 112 GiB di
  tabella porterebbero il caso peggiore a ~184 GB di RSS e ~195 di cgroup: troppo vicino ai 200 GB.

### 30.4 Procedura (la esegue il coordinatore, dopo il sì dell'utente)

Guida e aiutante sono finiti (nessun lavoro della campagna in corsa). Da Git Bash nella radice della copia
`sol/campagna` (commit di questa sezione):

1. `git log --oneline -1`; `grep -c $'\r' campagna/cluster/riprove_bianco_*.sh campagna/cluster/configura_bianco_comune.sh`
   (tutti 0); `ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -w -u \$USER'"` (nessun sol-campagna2 / sol-aiutante2);
   `ssh -o BatchMode=yes <cluster> "ls /scratch_cpu03/<user>/dama/campagna/campagna2/W/aiuto/unita | wc -l"` (0).
2. **Prova a secco:**
   `SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_job.sh configura 2 15 8 campagna/cluster/riprove_bianco_secco.sh campagna`.
   In `_cluster/configura/<id>/`: `job.log` con «stato vivo non toccato»; `configura.txt` con `soglie: 15,30,60 ->
   15,30,60,15`, `ripetizioni: (assente) -> 1,1,1,6` (o vuota → 1,1,1,6), `core2p: 13,26,26 -> 13,26,26,26`,
   `tabella2p … -> 49152,49152,49152,98304`, `archivio2p … -> …,32768`, `espansioni2p … -> 0,0,0,8000000000`,
   `picco2p_gb … -> 105,190,190,175` e la riga `CONFIG`; `aperte.txt`: `uscite 2097: certificate 2095 … da fare 2
   (… secondo stadio a 15 min 2) …; oltre l'ultima soglia 0` e le 2 uscite con `prossima soglia 15 min`;
   `prova_a_secco.txt`: `tentativo 4 (15 min, 6 volte): --threads 26 --mib-tabella 98304 --mib-archivio 32768
   --max-secondi 900 --max-espansioni 8000000000 --resoconto finale`.
3. **Applicare:** lo stesso con `riprove_bianco_vero.sh`; `configura.txt` uguale al punto 2.
4. **Rilancio** (stessi comandi di §29.5 punto 5: guida `campagna_bianco.sh`, poi aiutante `aiutante_bianco.sh`, cpu03).
   Le 2 uscite partono insieme, una per lavoro e per socket; ogni uscita al più 6 tentativi; il tutto al più ~95 minuti.
5. **Da controllare:** in `lanci.log` (guida) e `lanci-aiutante-<id>.log` le righe `parallelo avvio … core 26 … tetto
   900s … taglia 4`; nelle cartelle `taglia.txt` = `taglia 4 core 26 tabella 98304 archivio 32768 …`; in `aperte.tsv`
   una riga per tentativo non chiuso (`motivo` `budget_tempo` o `budget_espansioni`), `picco_rss_gb` sotto ~180; nessun
   `ARRESTO`. Alla fine: tutte e 2097 → `componi` e controllo finale `VALIDO`; altrimenti «USCITE APERTE OLTRE L'ULTIMA
   SOGLIA» dopo i 6 tentativi, e si decide di nuovo (altre ripetizioni con `configura --imposta ripetizioni=1,1,1,12`,
   che riprende dal settimo; nessun cambio automatico di mossa).
6. Fermare e riprendere come sempre: un tentativo ucciso non consuma una ripetizione.

### 30.5 Non fatto, e incertezze

- La campagna ha provato le due uscite con 13 e 26 core da zero ogni volta: le riprove sono indipendenti solo nel senso
  della corsa (thread e tempi diversi); la stessa uscita con la stessa riga di comando può ripetere la stessa strada. Le
  misure del collega (una chiusura su tre) dicono che varia abbastanza.
- Un tentativo con tetto di espansioni registra come soglia i 15 minuti anche se si è fermato prima (la `CORSA2` dice
  la soglia, `aperte.tsv` i secondi veri e il motivo).

## 31. Towards Black: skeleton, Kingsrow attempts, launch scripts (20 November; written in English)

Branch `sol/campagna` from `76c42cb`. Nothing here is launched. The White state (`campagna2/W` on cpu03) and job 37463
are never read or written: the Black state lives in `/scratch_local/<user>/dama/campagna/campagnaB/B`.

### 31.1 The Black skeleton (§27.6 item 3)

Built on the laptop (WSL) with the White method and cost criterion (`scheletro_libro.py`, cost-optimal, closed floor
−3, H = 10¹¹, the same `--cache`, `--succ`, `--risultati`, `--popolazione` as White, only `--obiettivo B`):

```
L=_libro_carico/libro
nice -n 19 python3 -I -B campagna/scheletro_libro.py --cache $L/grafo_compatto.npz --succ $L/fuori.npz \
  --risultati $L/r36863_singoli_a.json $L/r36874_singoli_b.json --popolazione $L/uscite.tsv --obiettivo B \
  --uscita $L/scheletro_B.txt
```

- **3 912 exits** (3 726 A, 186 B), 1 228 X nodes, 1 199 opponent nodes, DP cost 5.401·10¹²: exactly the 3 912 expected
  (§27.1, SCHELETRI §1.5).
- **Hash `b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068`**; two independent builds gave the same
  file; `scheletro.controlla` reports no problem. Inputs as for White (`grafo_compatto.npz eb902ce8…`, `fuori.npz
  4dbb3968…`, `r36863 e1b9c046…`, `r36874 7866fbdf…`, `uscite.tsv 90d9c5bb…`). Built in 1.5 minutes. File in
  `_libro_carico/libro/scheletro_B.txt` (book data: never in git).
- Root = the initial position with **White (the opponent) to move**; **every exit has Black (X) to move**, so every
  exit's root admits the Kingsrow split (the driver still checks the side, §31.3).
- Only 3 of the 3 912 exits have a recorded single-job outcome with goal B in the two result files: hardness is
  unknown until stage 1.

### 31.2 The initial state (§27.6 item 4)

`_libro_carico/campagna/B` (git-ignored), CONFIG sha256 `315444639ceecf134fe3bb3848b43187eb940f7e9f75ee1a8adeda714dacc156`,
ledger = one `SCHELETRO b74dd7e7… 1` line, 3 912 `non_provata`. Created in WSL on a Linux disk and copied (as for White):

```
O1="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.FASE1)') --formato binario"
O2="$(python3 -I -c 'import sys; sys.path.insert(0,"campagna"); from libcampagna import config; print(config.OPZIONI2P)') --formato binario"
python3 -I -B campagna/campagna.py crea /tmp/statoB/B --scheletro _libro_carico/libro/scheletro_B.txt --opzioni1 "$O1" \
  --stadio2 parallelo --opzioni2p "$O2" --core2p 13,26 --tabella2p 49152,49152 --archivio2p 20480,40960 \
  --secondi2p 900,900 --picco2p-gb 105,150 --memoria2p-gb 195 --ripiego soglia --soglia0 15 --giri 0 --minuti-fermo2 30 \
  --ordine-ripiego soglie --soglie 15,15 --ripetizioni 1,6 --arresto-automatico 1 --disco-max-gb 800 \
  --disco-libero-min-gb 200 --memoria-libera-min-gb 15 --rimpiazzo2p 1 --kr-tentativo 2 --kr-livelli 2 --kr-linee 2,2 \
  --kr-secondi 1 --kr-attesa 600
```

Dry run (`prova_a_secco.py _libro_carico/campagna/B`): the state loads, root and goal B, 3 912 stage-1 jobs (10⁸
expansions, 4 GiB, 1 800 s, binary, `--obiettivo B`); attempt 1 = `--threads 13 --mib-tabella 49152 --mib-archivio
20480 --max-secondi 900`; attempts 2–7 = `--threads 26 --mib-tabella 49152 --mib-archivio 40960 --max-secondi 900`;
lever on, Kingsrow from attempt 2, 2 levels × 2 moves, 1 s; lanes as for White (guide socket 0, helper socket 1); two
first attempts together 190 GB ≤ 195, a Kingsrow attempt alone in its job. (Fixed on the way: `prova_a_secco.py`
reused the name `c` for a lane size and failed at its last line.)

### 31.3 The user's algorithm in the driver (`campagna/libcampagna/kingsrow.py`)

**CONFIG fields** (recorded, changeable with `configura`; the defaults are off, so the White state is unchanged):

| key | Black | meaning |
|---|---|---|
| `rimpiazzo2p` | 1 | every parallel attempt gets `DAMA_SATURA_RIMPIAZZO=1` (SATURAZIONE_TABELLA §12) |
| `kr_tentativo` | 2 | first attempt of an exit (PARALLELO lines + 1, as in the ledger) whose X moves Kingsrow chooses; 0 = never. Attempt 1 not closed = "hard"; easy exits never meet Kingsrow |
| `kr_livelli` | 2 | 1 = root only; 2 = also the second level (`DAMA_GARA_LIVELLO2`; user's decision of 20 Nov, 19:00) |
| `kr_linee` | `2,2` | moves per level (`DAMA_GARA_KR=N` at the root; the worker's level 2 takes 2) |
| `kr_secondi` | 1 | Kingsrow's time per position |
| `kr_morbide` | 1 | `DAMA_GARA_MORBIDE` (soft shares) |
| `kr_riesame` | 1000000 | `DAMA_GARA_RIESAME`, as in every measured K2 run |
| `kr_attesa` | 600 | seconds before a Kingsrow round is killed (its whole process group) |

The three caps the audit will fix are the plan of §30, already CONFIG fields: **first plain attempt cap** =
`soglie[0]` (and `espansioni2p[0]`), **Kingsrow attempt cap** = `soglie[1]` (and `espansioni2p[1]`), **number of
Kingsrow attempts** = `ripetizioni[1]`. Example: `configura B --imposta soglie=15,20 --imposta ripetizioni=1,4`.

**Where the lists are computed and kept.** In `Stadio.lancia` (guide and helper alike), after the lane is chosen and
before the team starts, on that lane's cores (one Kingsrow engine per core; the lane is idle until the team starts):

- round 1: the root's children (reference generator `ref/`, canonical text = the solver's) scored at `kr_secondi` →
  `<state>/kingsrow/<sha256(exit)[:24]>.lista`, X's best first, ties in generator order;
- round 2 (`kr_livelli 2`): under each of the first n root moves, the X node Kingsrow expects (forced moves played out;
  each reply of the opponent's first real choice followed through its forced moves to an X position with two or more
  moves; the reply whose X position is worst for X) → `<id>.livello2-n<n>` (`node <X node> <root move>` then its
  moves). This is the placement of `tools/gara/livello2.py` (opus/gara-satura `a6eae39`): checked equal on 6 real Black
  exits (same positions to score, same file; 13–164 positions per exit in round 2);
- both rounds are computed **once per exit** and reused by every later attempt, guide or helper (with 6 Kingsrow
  attempts Kingsrow runs once); a failed round is tried again at the next attempt;
- the time is logged and is **not** taken from the attempt's cap: `--max-secondi` is the worker's own clock, started
  after the lists exist. Estimate from 37476 (80 calls on 8 engines in about 60 s): round 1 a few seconds, round 2 (up
  to ~160 positions on 13–26 engines) 10–20 s, plus the Wine start. **Not measured on the cluster** (§31.6). During the
  rounds the guide's loop waits (running workers and the background check go on); a stop (SIGTERM) kills the Kingsrow
  group at once.

**Worker environment** (only what CONFIG asks; inherited `DAMA_GARA_*` / `DAMA_SATURA_RIMPIAZZO` are removed):
`DAMA_SATURA_RIMPIAZZO=1`; for a Kingsrow attempt also `DAMA_GARA_DIVISA=1 DAMA_GARA_KR=n DAMA_GARA_MORBIDE=1
DAMA_GARA_RIESAME=1000000 DAMA_GARA_ELENCO=<.lista>` and `DAMA_GARA_LIVELLO2=<.livello2-n2>` (GARA_MOSSE_X §5b). Each
attempt folder keeps `ambiente.txt` (the variables it got).

**Logged**: one line `kingsrow <exit> tentativo <k>: …` in `lanci.log` (or the helper's log) before `parallelo avvio`:
rounds computed or reused, positions and seconds, lines used out of the moves, the first n moves, level-2 nodes; or the
reason for the plain worker.

**Cases** (never a stop): single root move → with level 1 the plain worker (no split); with level 2 `KR=1` (the leader
alone at the root) and the level-2 node still gets its line (§5b). Fewer moves than N → `KR` = number of moves, logged.
Opponent to move at the root, team under 4 cores, no Kingsrow command → plain worker, logged. Kingsrow fails, exceeds
`kr_attesa` or leaves a position without a score → plain worker (with the lever), logged `RIPIEGO sul lavoratore
semplice: <reason>`. A failed round 2 alone → root split without level 2, logged.

**Git.** Kingsrow outputs exist only in the state folder (`kingsrow/`), the job's scratch and `OUT` (`_cluster/`,
ignored); the initial and sample states are under `_libro_carico/` (ignored).

### 31.4 Caps of the Kingsrow attempts

Measured (gara-satura, 48 GiB, 28 cores, soft K2, 12 G cap): **15/15 closed in 7.5–18 minutes (2.5–7.3 G)** where the
current code mostly stays open at 12 G; K2 soft closed **6 of 7 within 15 minutes (451–902 s)** on three hard exits.

- **The user's prior** (in the initial state, pending the audit): first plain attempt 15 minutes at 13 cores, then up to
  6 Kingsrow attempts of 15 minutes at 26 cores (`soglie 15,15`, `ripetizioni 1,6`).
- **Proposal: Kingsrow attempts of 20 minutes, up to 4** (`soglie 15,20`, `ripetizioni 1,4`; about the same total per
  exit). Why: the slowest measured close (18 minutes on 28 cores) is about 19.5 minutes on a 26-core team; a 15-minute
  cap cuts the tail measured in those very runs, and a cut attempt restarts from zero. 20 minutes ≈ 11 G at ~9 M exp/s,
  1.5 times the most expensive measured close (7.3 G). Repetition still covers the run-to-run spread (§30).
- **Memory of a Kingsrow attempt**: 48 GiB table (51.5 GB) + archive ≤ 40 GiB (1.5 G records: at 0.12 records per
  expansion ~12 G expansions, beyond 20 minutes) + rest 35–45 GB: declared 150 GB, one per job. For caps of 25 minutes or
  more raise `archivio2p` to 49152 and `picco2p_gb` to 160.

### 31.5 Launch scripts (§27.6 item 5)

- `campagna/cluster/campagna_nero.sh` (guide, socket 0) and `aiutante_nero.sh` (helper, socket 1): the White scripts
  with state `B`, folder `campagnaB`, reconstructor `--obiettivo B`, final check `NON_PERDE B` from the state's own root
  (read from CONFIG), Kingsrow prepared once per job (`kingsrow_nero.sh`) and passed as `--kr-comando`. A job whose CONFIG
  asks for the lever or Kingsrow **refuses to start** if `dama_solver_par` does not contain the variable names (a worker
  without opus/gara-satura would ignore them silently). Path-test knobs (`ARCHIVIO` = the test folder only, `STATO0`,
  `BIN_PRONTI`, `CORE_LAVORO`, `ATTESA_FINE`, `CHI`, `OSSERVA_S`) default to the production values. No CR in any.
- `kingsrow_nero.sh`: engine hashes, host compiled in the image, Wine prefix, `valida`, then a scoring wrapper
  (`campagna/strumenti/kr_punteggi.py`: the steps of `tools/gara/kr_valuta.py` on `tools/ordine_mosse`) tried on one
  position before it is published. Any failure: `KR_COMANDO` empty, reason in `OUT/kingsrow.txt`; the campaign goes on
  with plain workers for the Kingsrow attempts. `KR_SPENTO=1` skips it.

### 31.6 Tests

**Local** (`campagna/tests/test_nero.py`; real draughts positions without database, root `W:W30:B5,6` with White to
move, exits with Black to move; fake parallel worker that records its environment, fake Kingsrow, real serial worker
and real unmodified checker):
- `test_radice_avversaria_leva_e_kingsrow`: one exit closes at attempt 1, one at the first Kingsrow attempt, one at the
  second; the lever on every attempt, Kingsrow only from attempt 2, lists ordered for Black, Kingsrow called once per
  hard exit and never for the easy one, an inherited `DAMA_GARA_KR` does not reach the worker; single certificate
  `VALIDO` from the opponent's root (`tutte <root>`), re-checked by hand with `--richiesta NON_PERDE B`;
- `test_due_livelli`: two rounds with the expected positions, the level-2 file equal to the placement rule, both
  cached (a second Kingsrow attempt does not call Kingsrow);
- `test_kingsrow_che_fallisce_non_ferma`: Kingsrow fails / exceeds `kr_attesa` (killed, nothing left) / misses a score:
  plain worker, logged, no stop, `VALIDO`;
- `test_senza_comando_e_kr_spento`, `Ambiente.test_casi`: no command, opponent root, single move, team of 3, fewer moves
  than lines, everything off.

**Quick net** (WSL): **85 green** (10 + 20 + 13 + 20 + 17 + 5).

**Cluster path test: NOT RUN.** `campagna/cluster/prova_nero.sh` (one bounded job: the real `campagna_nero.sh` and
`aiutante_nero.sh` on a 14-exit Black sample under the opponent node
`W:W17,19,23,24,25,26,27,28,29,31,32:B1,2,3,4,6,7,8,10,11,16,18`, state `_libro_carico/campagna/provanero`, CONFIG
`9c5e6e62…`; stage 1 at 2·10⁷, a 0.5-minute plain attempt with the lever at 6 cores, up to 3 Kingsrow attempts of 5
minutes at 12 cores with both levels, helper, SIGTERM to the guide's group 30 s after the first Kingsrow attempt and
resume with the same command, composition and final check from the opponent's root) was staged with the solver of
opus/gara-satura `a6eae393effba4d0381265a8cb08e70d6415603b`. The upload failed on 20 November around 19:30 (about
2 KB/s, then `Connection timed out`): no job was submitted. Command, from a copy of this branch whose `solver/` is the
one of `a6eae39` (or of `main` after the merge):

```
SOL_FULLDB=1 SOL_HOST=<empty full-database node> scripts/cluster/sol_job.sh provanero 28 120 200 \
    campagna/cluster/prova_nero.sh solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
```

(`_libro_carico` needs only `campagna/provanero` there.) To be read: in `stato/lanci.log` and the helper's log the
`kingsrow … tentativo 2: radice: … secondo livello: …` lines with their seconds (the time of the two rounds); each
attempt's `ambiente.txt`; no internal error in the attempts' `stderr` (child texts matched); `INTERROTTO` and no
`ARRESTO` after the SIGTERM; `guida2/job.log` ending with `VALIDO`.

### 31.7 Node, disk and memory plan

- **Node**: one with the full database and no other job, **not cpu03** (White state, job 37463): cpu04 or cpu05; guide
  (socket 0) and helper (socket 1), two jobs of 28 cores and 200 GB each.
- **Memory**: per job either two first attempts of 13 cores (190 GB declared) or one Kingsrow attempt of 26 cores
  (150 GB); node 2 × 195 = 390 GB of 503.
- **Disk** (state on the node's local disk, 8.7 TB): White's composition was 2 098 certificates, 134.8 GB. Black, scaled
  by exits (× 1.87) up to by hard exits (≈ 1 171 against ≈ 500, × 2.3): **pool 250–320 GB**; attempt folders with
  compressed `parallel.tsv` 100–300 GB; Kingsrow files a few MB. `disco_max_gb 800` (pool and parked states),
  `disco_libero_min_gb 200`.
- **Final check**: White 4 h 27 min and about 145 GB of peak for 134.8 GB. Black, if linear: **9–11 hours** (fits 1 800
  minutes) and **270–345 GB of peak: more than a 200 GB job.** Open: what the 145 GB is (file pages of the binary leaves
  counted in RSS and reclaimable, or the checker's own memory). If it is the checker's own, the single Black certificate
  does not fit a normal job and needs a decision (more memory for that job, or a measurement first).

### 31.8 Launch and resume (after the merge of opus/gara-satura, the audit and the user's go)

From Git Bash at the root of `sol/campagna` with the merged solver:

```
grep -c $'\r' campagna/cluster/campagna_nero.sh campagna/cluster/aiutante_nero.sh campagna/cluster/kingsrow_nero.sh   # all 0
ssh -o BatchMode=yes <cluster> "bash -lc 'qstat -a | grep <user>'"
# only if the audit changes the caps (WSL, on the laptop state, before the first launch):
python3 -I -B campagna/campagna.py configura _libro_carico/campagna/B --imposta soglie=15,20 --imposta ripetizioni=1,4
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh campagnab 28 1800 200 campagna/cluster/campagna_nero.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh aiutanteb 28 1800 200 campagna/cluster/aiutante_nero.sh \
    solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
scripts/cluster/sol_ritira.sh campagnab <id>; scripts/cluster/sol_ritira.sh aiutanteb <id>
```

After 10 minutes: «Kingsrow pronto» in `kingsrow.txt` of both OUTs; «con aiutante» in the guide's `job.log`; stage-1
lines in `lanci.log`. **Resume**: `qdel` at any time, then the same two commands on the same node (lists already computed
are reused; an attempt killed in flight restarts at the same place without consuming a repetition). After an automatic
stop: read `ARRESTO.txt`, decide, delete `$ARCHIVIO/B/ARRESTO.txt`, relaunch. Exits open after the last attempt are
listed and the coordinator decides (`configura`, or `cambia-mossa` with the reconstructor of `campagna_nero.sh`): no
automatic move change.

### 31.9 The §27.6 list

1. White certified and composed `VALIDO` (coordinator); its independent check 37463 still running. 2. White numbers:
composition size, check time and memory from the coordinator (§31.7); attempts per exit not re-analysed here. 3. Done
(§31.1). 4. Done (§31.2). 5. Done (§31.5). 6. Worker of opus/gara-satura under the coordinator's net and merge; the
cluster path test with the Black CONFIG shape **not run** (§31.6). 7. Black sample prepared, **not run**; the caps come
from the gara-satura measurements and the audit. 8. The order `soglie` makes no move change; the reconstructor with
`--obiettivo B` is called only by an explicit `cambia-mossa` (not exercised for B). 9. Helper used on White (§26, §29).
10. `soglia_max`: superseded by `soglie` / `ripetizioni` (bounded by construction). 11. §31.7, final-check memory open.
12. User's go: pending, after the audit.

### 31.10 Not done, uncertain

- The cluster path test (§31.6), hence: Kingsrow's preparation and rounds timed on a node, the children's text form
  accepted by the real worker on Black exits, the helper running Kingsrow attempts, stop and resume during Kingsrow.
- The final check's memory for a 250–320 GB package (§31.7).
- During a Kingsrow round the guide collects nothing (bounded by `kr_attesa`).
- The level-2 interface is the one of `a6eae39`; a later change of `DAMA_GARA_LIVELLO2` must be mirrored in
  `kingsrow.py` (`candidati_livello2`, `scegli_livello2`).

## 32. Audit changes for Black (20 November, user's approval; written in English)

Source: the campaign audit (`opus/raggi-x` `3efcc64`, `docs/RAGGI_X_CAMPAGNA.md` §4 defects D2, D3, D4, D11, §6). All in
the campaign tools; `verify/` untouched.

### 32.1 Proof pool checked once per PBS job (D3)

`Campagna.assicura_prove` (called at the start of stage 1 and stage 2 of every `esegui`) hashed every file of every
proved closure at every round: on White the guide's start grew from 66 to 578 s with the pool (90 core-h idle). Now the
closures checked by a PBS job are listed in `<state>/prove_controllate.json` with the job's `PBS_JOBID`; a later round
of the same job checks only closures not in the list (proofs added since), a new job checks everything again. A file
entering the pool is hashed when it is added (`Pozzo.aggiungi`, unchanged). Outside PBS (laptop) every call checks
everything, as before. `lanci.log`: `prove: N chiusure controllate ora in S s, M gia' controllate da questo lavoro`.
What is given up: a pool file corrupted on disk between two rounds of the same job is noticed by the next job (or by
the final composition, which hashes the whole closure again), not by the next round.

### 32.2 Helper end wait 300 s (D4)

`aiutante_nero.sh` passes `--attesa-fine 300` (was 3 600): the helper ends 5 minutes after the guide's end mark (White:
86 core-h of helper waiting for an hour). `ATTESA_FINE` overrides.

### 32.3 Composition and ONE final check, in a small job of its own (D2)

White's launch script ran `componi` (which itself runs the unmodified verifier on the exported closure: VALIDO,
16 045 s) and then the identical check again, each on one core of a 28-core job.

**Can the final check be split soundly into parts checked in parallel by the unmodified verifier? No.**
- What would be sound mathematically: for NON_PERDE certificates joint validity is compositional (CERTIFICATI §4.3: the
  union U of the N(C) is closed if every record of every certificate is locally valid with "covered" = in U). If each
  exit's closure K_u is jointly valid on its own and the skeleton certificate's records are locally valid with each exit
  covered by its referenced certificate, the union is closed: the same guarantee as the monolithic check, under the
  same database premise. The campaign already has the first half: every exit closure was checked `VALIDO` once, by the
  unmodified verifier, when collected.
- What the unmodified verifier cannot do: check the skeleton certificate **alone**, taking its references as premises.
  A `cert` check always re-checks the whole closure of its principal (§4.5: "nella verifica completa il certificato del
  lemma si ricontrolla per intero"); the incremental mode `--registro` and the open-obligation mode `--aperti`, which
  would allow it, are not implemented (`verify/README.md`: exit 2, "non implementato") and the incremental mode is, by
  CERTIFICATI §4.6, not accepted for the final proof; `cert` has no internal parallelism (`--thread` belongs to
  `scansione`). Sub-compositions do not help: checking the root re-checks every sub-composition's closure in the same
  process.
- So a parallel split needs either a verifier change or new code that checks the top certificate against the exits'
  headers, i.e. new code in the trust path. Neither is allowed. **The final check stays one process of the unmodified
  verifier, run once.**

**What changes.** `campagna_nero.sh` no longer composes; when every exit is certified it prints «TUTTE LE USCITE
CERTIFICATE: lanciare campagna/cluster/componi_nero.sh». `campagna/cluster/componi_nero.sh` (2 cores, on the node of
the state, guide and helper finished) runs `campagna.py componi` once under `/usr/bin/time -v`: the composition, the
export of its closure (hard links) to `$ARCHIVIO/finale` and the single check `dama_verify cert --richiesta NON_PERDE B
<root> --db kingsrow2 <db> --pacchetto <finale> <principal>`; the verdict goes to the ledger (`COMPOSIZIONE`) and
`verifica_finale.log`; memory is sampled every 30 s (`memoria.tsv`). No second check.

**Cost.** White: 134.8 GB in 16 045 s (8.4 MB/s), peak about 145 GB, one core. Black, scaled (250–320 GB): 8.3–10.6 h
and, if the peak scales with the package, 270–345 GB: above 200 GB, so `scripts/cluster/sol_grande.sh` (up to 440 GB,
arriving with the merge of opus/gara-satura; one such job in the project, on an empty node):

```
SOL_FULLDB=1 SOL_HOST=<node of the Black state> scripts/cluster/sol_grande.sh componib 2 1800 440 \
    campagna/cluster/componi_nero.sh verify egdb_raw core campagna scripts docs
```

Whether the 145 GB is the checker's own memory or file pages of the mapped binary leaves (reclaimable) is not known;
`memoria.tsv` of the first run will say (RSS and cgroup).

### 32.4 Stage 1: process count and limit as CONFIG (D, audit §2.4)

- `processi1` (CONFIG, default 24): stage-1 jobs at once when `esegui` gets no `--processi`; the Black launch script
  gives none. `budget1` (already CONFIG) is the limit. The Black initial state keeps the current defaults
  (`processi1 24`, `budget1 1e8`); the audit proposes 26 and 2·10⁸, to be set with `configura` after the measurement.
- Measurement prepared: `campagna/cluster/misura_fase1_nero.sh` (52 Black exits with 24 pieces, `budget1 2e8`,
  `processi1 26`, the campaign's own stage 1; RSS sum, cgroup and free memory every 5 s; stopped at 190 GB of cgroup).

### 32.5 `riassunto.txt`

The line `espansioni E secondi S` added one-core seconds (stage 1, manager) to team wall seconds (D11). Now `espansioni
E secondi_un_core S1 secondi_squadre S2 core_ore_squadre H` (H = cores × wall seconds of the PARALLELO lines / 3600).

### 32.6 Stop during Kingsrow

A stop request (SIGTERM, as a qdel) arriving while a Kingsrow round runs kills the scorer's process group at once; the
attempt is then **not launched** («fermata prima dell'avvio … nulla lanciato»), its folder removed, the claim released,
and the restart computes the list again. Local test `test_fermata_durante_kingsrow_e_ripresa`.

### 32.7 Tests

Local: `test_nero.py` 7 (new: `test_fermata_durante_kingsrow_e_ripresa`, `test_prove_una_volta_per_lavoro`); quick net in
§32.8. Cluster: §32.8.

## 33. Kingsrow from the first slow attempt: lists prepared in the background (20 November; written in English)

User's decision (20 Nov): Kingsrow enters at the **first** slow attempt (`kr_tentativo 1`; still 13 cores, 15 minutes,
two teams per socket; later attempts 26 cores). Not yet applied to the Black state (`kr_tentativo 2` there): a
measurement of Kingsrow at 13 cores comes first; `kr_tentativo` and the cores per attempt are CONFIG values.

**Problem.** Every exit leaving stage 1 (≈ 1 000 of 3 912) then pays the two Kingsrow rounds, and up to four first
attempts per node start together. With the rounds run inside `lancia` the driver's loop waited for each round (no
results collected, no other launch) — on a node with two drivers and four lanes the rounds would have queued.

**Solution** (`parallelo.Stadio`, `kingsrow.da_preparare` / `prepara`):
- when an attempt needs Kingsrow lists that are not on disk, `lancia` reserves the attempt's lane (it counts for
  admission and lane choice like a live team: same cores, same declared peak), starts a **thread** that runs the two
  rounds on that lane's cores (one engine per core), logs `kingsrow <exit> tentativo <k>: preparazione delle liste
  avviata (corsia N)` and returns at once;
- the driver's loop goes on (results, checks, other launches, other preparations: each on its own lane);
- `avanza_preparazioni` (at every pass of the loop, guide and helper) starts the team of every finished preparation:
  `kingsrow … preparazione riuscita|NON riuscita in S s: <rounds and their seconds>`, then the usual line with the lists
  used, or the plain worker with the reason; Kingsrow is never called again at the start;
- a stop (SIGTERM) kills the scorer's group at once; the stopping driver waits for its preparation threads, removes their
  folders, releases their claims, launches nothing (`fermata durante la preparazione di Kingsrow … nulla lanciato`); the
  restart prepares again;
- lists already on disk (a later attempt of the same exit, or computed by the other driver) are used directly, without a
  thread.

Cost: the lane is idle during the rounds (measured on the node, §34: round 1 4–6 s, round 2 5–12 s, plus Wine start),
about 15–20 s per hard exit, once per exit; nothing else waits. The White-sized node runs four rounds at once on four
lanes.

Tests: `test_preparazioni_insieme` (two preparations overlap, both start before either ends, both exits close, `VALIDO`),
`test_fermata_durante_kingsrow_e_ripresa` (now through the background path), the others of `test_nero.py` unchanged.

## 34. Path tests on the cluster, Black parameters, twins switch, two-node design (20 November; written in English)

### 34.1 Path tests (`campagna/cluster/prova_nero.sh`, 14-exit Black sample under an opponent node)

| job | node | solver | what it showed |
|---|---|---|---|
| 37529, 37530 | cpu05 | a6eae39 | build failures: `docs/` not staged; then `dama_solver` (serial) did not compile at a6eae39 (fixed in beccf12) |
| **37533** | cpu05 | **beccf12** | stage 1 (8 of 14 closed), plain first attempts with the lever (6 cores, 30 s), **3 Kingsrow attempts, all NON_PERDE** (two by the guide, one by the helper; one exit with a single root move: `KR=1` + level 2); **the real worker accepted every Black child text** (no internal error); composition `VALIDO` from the opponent's root (38.9 s, 4.4 GB). The stop was not valid: `timeout` gives the guide's Python its own process group, so a SIGTERM to the script's group missed it (a test-harness defect; a qdel ends every process of the job) |
| 37536 | cpu05 (shared) | beccf12 | the stop hit the Kingsrow **setup** of the launch script (the scorer's trial call), not a round; resume worked; then the guard stopped the guide: node load 57 > 4 × 14 (the test gives each driver 14 cores; the node was shared with another 28-core job) |
| **37549** | cpu02 (shared) | **c58f37a** | the whole path, with the background preparation of §33: stage 1; plain first attempts with the lever; **SIGTERM to the guide's whole session during an exit's Kingsrow round**: the guide ended in 2 s, «fermata durante la preparazione di Kingsrow … nulla lanciato», no Kingsrow process left, no `ARRESTO`; **resume with the same command**: that attempt prepared again and closed; **5 Kingsrow attempts, all NON_PERDE**, guide and helper (helper claims, no folder run twice); pool check once per job (`prove: 0 … 14 gia' controllate`); every closure `VALIDO` in background (14); **`componi_nero.sh` as its own step: `VALIDO` in 82.9 s, peak 4.3 GB**, 15 certificates, 322 MB |

**Kingsrow rounds measured on the node** (12-core lane, one engine per core, 37549; 37533/37536 alike): round 1 (root
children, 1–11 positions) **6–8 s**; round 2 (level-2 candidates, 9–96 positions) **9–13 s**; **16–20 s per exit**, run
in the background (§33). Kingsrow's preparation per PBS job (compile the host, Wine prefix, `valida`, trial):
85–150 s.

The final solver commit will need one confirming run of the same test (same command, §31.6, dirs `solver core egdb
egdb_raw verify ref manager scripts tools docs campagna _libro_carico`).

### 34.2 Black parameters (user's decision of 20 November) in the built state

`_libro_carico/campagna/B`, CONFIG sha256 `8829020a29efb0b7c8038a1db018007ad1ea7335954c9d8e9ecd56cff24a540f`, skeleton
`b74dd7e7…`, 3 912 `non_provata`:

| decision | CONFIG | value |
|---|---|---|
| stage-1 limit 2·10⁸ | `budget1` | 200000000 |
| processes per 28-core job (26 if the memory test passes, else 24) | `processi1` | **24** until the measurement (§34.4) |
| first slow attempt: Kingsrow 1 s, 2 moves, depth 2, 13 cores, 15 min, lever, two teams per socket | `kr_tentativo` 1, `kr_secondi` 1, `kr_linee` 2,2, `kr_livelli` 2, `core2p[0]` 13, `soglie[0]` 15, `rimpiazzo2p` 1, `tabella2p[0]` 49152, `archivio2p[0]` 20480, `picco2p_gb[0]` 105 | |
| then up to 4 Kingsrow attempts of 15 min at 26 cores | `soglie` 15,15, `ripetizioni` 1,4, `core2p[1]` 26, `tabella2p[1]` 49152, `archivio2p[1]` 40960, `picco2p_gb[1]` 160 | |
| no 30/60-minute attempts; open after them = reported, skeleton never edited | `ordine_ripiego` soglie (no automatic move change) | |
| hyperthread twins | `gemelli2p` | 0 (§34.3) |
| automatic stops | `arresto_automatico` 1, `disco_max_gb` 800, `disco_libero_min_gb` 200, `memoria_libera_min_gb` 15, `picco_tolleranza` 1.25, `carico_massimo` 4 | |

### 34.3 Hyperthread twins as a CONFIG choice

`gemelli2p` 0 (default): a team runs on the physical cores of its lane, one thread per core (as White). 1: the team's
CPU list is its lane's cores plus their twin hardware threads (`affinita.gemelli`, from the node's topology) and the
worker gets `--threads` twice the lane's cores; admission still counts cores. Switched with
`configura … --imposta gemelli2p=1`, no code change. Test `Gemelli.test_gemelli`.

### 34.4 Stage-1 memory at 2·10⁸ with 26 processes: measured (37574), does NOT fit

`campagna/cluster/misura_fase1_nero.sh` on cpu05 (shared with one other 28-core job), solver c58f37a (serial
`dama_solver`), state `_libro_carico/campagna/misurafase1` (52 Black exits with 24 pieces, `budget1 2e8`, `processi1 26`),
the campaign's own `esegui --fase 1`. Every 5 s, the sum of the workers' RSS (this job's own memory):

| s | jobs | RSS sum GB | largest job GB |
|---:|---:|---:|---:|
| 6 | 26 | 26.9 | 1.4 |
| 57 | 26 | 97.1 | 7.1 |
| 104 | 26 | 131.2 | 10.0 |
| 155 | 26 | **163.2** | 12.3 |

17 of the 52 closed by 161 s (all `VALIDO`); the jobs still running grow ~0.6–1 GB/s together and reach the limit
(2·10⁸ expansions) at about 380 s: the sum passes 200 GB well before. The run was stopped at 155 s by its guard
(which read the node's anonymous memory: the cgroup path fell back to the root, so it included the other job's ~99 GB;
the RSS sum above is this job's alone). In stage 1 the slots fill up with the hard exits as the easy ones close, so
"all slots on hard exits" is the normal state, not a corner case.

**Answer: 26 processes at 2·10⁸ do not fit a 200 GB job; 24 do not either** (24/26 of the same growth; per-job peaks
9–17 GB at 2·10⁸, audit §2.4). What fits: 2·10⁸ with at most ~11 processes (11 × 17 GB), or 10⁸ with 24 (5–7 GB each,
White). The built state keeps `budget1 2e8`, `processi1 24` as decided, which this measurement says is **not safe**: a
decision is needed before launch.

Also measured: **a compute node does not see the other nodes' disks** (`/scratch_cpu0N` is mounted on the login node
only; 37571 on cpu05).

### 34.5 Two nodes, four jobs: proposed design (not built)

Facts: the state lives on a node's local disk; the login node mounts every node's disk (`/scratch_cpu0N`), compute
nodes do not (measured, §34.4); `/work` is shared by all nodes but only 50 GB for the whole project; `frammenta`
and `unisci` exist (§6): a shard is a full state restricted by `bersagli.txt`, `unisci` imports another ledger's
closures **with a full re-check by the unmodified verifier** before marking them proved.

1. **Split.** Two shard states from `_libro_carico/campagna/B` (same CONFIG, same skeleton), `bersagli.txt` = a disjoint
   half each. Hardness is unknown (3 known results of 3 912), so balance on what is known and randomise the rest: sort
   the exits by piece count (the only cost proxy in the skeleton; more pieces = more of the slow stage in White) and,
   inside a piece count, by SHA-256 of the FEN; deal them alternately to the two shards. Expected imbalance for ≈ 500
   slow exits per node: a binomial spread of ≈ ±22 exits (≈ 4 %) of slow-stage work. Small code change: `frammenta
   --fase 1 --frammenti 2 --mescola` (sorted by pieces, then hash).
2. **Run.** Node A (e.g. cpu03: 7.4 TB free beside the White state; or cpu04/cpu05) and node B: on each a guide
   (socket 0) and a helper (socket 1), as §31.8, with `ARCHIVIO` per node (`…/campagnaB` holding shard A or B). The
   two nodes share nothing while running.
3. **Early finish.** The slow stage is bounded per exit (1 + 4 attempts of 15 min), so the tail is short; work stealing
   between nodes costs a coordinated stop and is worth it only for a large imbalance. Rule: when one node has no due
   exit and the other has more than ~40 exits not yet started, the coordinator stops the busy node (qdel; nothing
   accepted is lost) and runs `frammenta --fase 2` on its state to move the not-yet-started half of its remaining exits
   into a new shard for the free node, then relaunches both. (A finer automatic version needs cross-node claims on
   `/work`: not proposed.)
4. **A node's jobs die.** Same command on the same node, as today (§31.8); the other node is not affected. If the node's
   disk is lost, its shard restarts from its initial shard state on another node; nothing of the other shard is lost.
5. **End.** Composition needs every closure in one pool. B's certificates (≈ half of 250–320 GB) must reach A's disk:
   - compute nodes do not see each other's disks (§34.4), so B's pool and ledger are copied to A's disk through the
     login node's mounts (≈ 150 GB node-to-node, `rsync` run on the login node: to be agreed, it is not a compute job);
   - then a job on A runs `unisci <A> <copy of B's ledger> --pozzo <copy of B's certificati> --verificatore … --db …`
     (each closure re-checked by the unmodified verifier before it counts: ≈ 4–5 h at 8 MB/s, sequential in today's
     `unisci`).
   Then `componi_nero.sh` on A (2 cores, 200 GB: the White check's verifier peaked at 32.2 GB resident, 4 h 04 min).
6. Alternative without import: compose on A reading B's pool over the network mount (`componi` would need a second pool
   directory) — not proposed: the final check would read half its package over NFS.

To decide: the split rule (1), the stealing threshold (3), and the transfer through the login node (5).

## 35. The Black campaign on two nodes (20–21 November; coordinator's decisions; written in English)

Decisions (coordinator, with the user's delegation): stage 1 at **10⁸ with 24 processes** (§34.4: 2·10⁸ does not fit);
**one final check**, in its own job; **two nodes**, each with a guide and a helper, shard states with disjoint halves;
rebalancing by hand; the final copy **scratch to scratch through the login node** (not `/work`); the import re-checks
every closure **in parallel**.

### 35.1 The states

`_libro_carico/campagna/B` (CONFIG `4e010e2b6d96524dac596809e95aa679ed7bb0cb0988cc2ed59ec35d89b23dc2`, all §34.2 values
with `budget1 100000000`, `processi1 24`), divided by `campagna.py dividi _libro_carico/campagna/B --dest <dir>` into
`B_a` and `B_b` (same CONFIG, skeleton, ledger; `bersagli.txt` `e2dbe8ea…` and `fa728107…`; `parte.txt`):

- order: exits sorted by piece count, then by SHA-256 of the FEN; dealt a, b, a, b, … (`nodi.ordine_divisione`);
- result: **1 956 exits each**; per piece count the two halves differ by at most one exit (12–24 pieces); pieces in total
  35 777 and 35 785.
- `dividi` refuses a state that already has outcomes or is itself a shard.

### 35.2 Launch, resume, stop (per node; node A = shard a, node B = shard b)

Nodes: any two with the full database; cpu03 may be one (7.4 TB free; the White state there is never touched: the Black
state lives in `…/campagnaB/B`). From Git Bash at the root of `sol/campagna`:

```
SOL_FULLDB=1 SOL_HOST=<A> scripts/cluster/sol_lungo.sh campagnab-a 28 1800 200 campagna/cluster/campagna_nero_a.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=<A> scripts/cluster/sol_lungo.sh aiutanteb-a 28 1800 200 campagna/cluster/aiutante_nero.sh \
    solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
SOL_FULLDB=1 SOL_HOST=<B> scripts/cluster/sol_lungo.sh campagnab-b 28 1800 200 campagna/cluster/campagna_nero_b.sh \
    solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=<B> scripts/cluster/sol_lungo.sh aiutanteb-b 28 1800 200 campagna/cluster/aiutante_nero.sh \
    solver core egdb egdb_raw verify ref corpus scripts docs tools campagna
```

`campagna_nero_a.sh` / `_b.sh` set `PARTE` and source `campagna_nero.sh`: the first job copies `B_<parte>` to the
node's `…/campagnaB/B`; every later job checks `parte.txt` (a guide started on the wrong node refuses). **Resume**: the same
two commands on the same node (after an automatic stop: read `ARRESTO.txt`, decide, delete it). **Stop**: `qdel` any
time. The two nodes share nothing while they run.

**At a glance** (from the login node): `cat /scratch_<A>/<user>/dama/campagna/campagnaB/B/riassunto.txt` (and B):
the line `quadro non_iniziate N in_corso M chiuse C aperte K` (not started = no stage-1 result, or stage 1 done and no
slow attempt; open = beyond the last attempt, or lost/error) and `parte …`.

### 35.3 Rebalancing (manual)

When one node has nothing left (its `quadro` shows `non_iniziate 0 in_corso 0`) and the other shows `non_iniziate` above
about 40: (1) `qdel` guide and helper of BOTH nodes and check `qstat` (no `sol-campagnab-*`, `sol-aiutanteb-*`);
(2) on the login node, which mounts both disks (the commands are tiny: no solver, no checker), with X = the busy node,
Y = the free one, `P=/work/<user>/dama/sol/campagnab-a/src/campagna/campagna.py` and `D=<user>/dama/campagna/campagnaB`:

```
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro                       # N = non_iniziate
python3 -I -B $P cedi  /scratch_<X>/$D/B --quante <N/2> --dest /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P ricevi /scratch_<Y>/$D/B /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro; python3 -I -B $P stato /scratch_<Y>/$D/B | grep quadro
```

`cedi` takes the exits that have not started stage 1 first, then those waiting for their first slow attempt, removes them
from X's `bersagli.txt`, writes their ledger lines and `cedute.txt` into the folder (and keeps `cedute-<time>.txt` in X's
state); `ricevi` adds them to Y's `bersagli.txt` and imports their stage-1 outcomes, refusing exits already Y's or outside
the skeleton. (3) Relaunch the four jobs (§35.2). Nothing proved moves. Tested: `test_due_nodi` (local) and the cluster test (§35.6).

### 35.4 If a node's jobs die

Relaunch the same commands on the same node; the other node goes on. If a node's disk is lost, its shard restarts from
`B_<parte>` on another node (its proofs are lost, nothing of the other shard).

### 35.5 The end: copy, import, one composition

1. Both nodes finished (`quadro … non_iniziate 0 in_corso 0` on both; open exits, if any, are reported and the
   coordinator decides). No job of the source node in `qstat`.
2. **Copy** A's pool and ledger to B's disk, from the login node (nice 19, ionice idle, `rsync --bwlimit`, resumable,
   then a checksum pass with `rsync -c` and the ledger's SHA-256 compared before and after):
   `ssh <cluster> 'bash -s' < campagna/cluster/trasferisci_nero.sh -- <A> <B>` (writes `…/campagnaB/da_<A>/` on B;
   `BWLIMIT` in KiB/s, default 102400 = 100 MiB/s). Time: A's pool ≈ 125–160 GB → **≈ 21–27 min of copy at 100 MiB/s**,
   plus the checksum pass, which reads both copies again (≈ 250–320 GB at the disks' and NFS speed: of the order of
   30–60 min; not measured at that size). If the ledger changes during the copy the script refuses (rerun it).
3. **Import** on B: `SOL_FULLDB=1 SOL_HOST=<B> scripts/cluster/sol_lungo.sh importab 28 600 200
   campagna/cluster/importa_nero.sh verify egdb_raw core campagna scripts docs` → `campagna.py unisci <B> <da_A>/registro.log
   --pozzo <da_A>/certificati --verificatore … --db … --paralleli 26`: every imported closure exported alone and re-checked
   by the unmodified verifier, 26 independent processes at a time; the ledger is written in A's order; a refusal or a
   check without verdict stops the import. Time: White's whole background verification was 6 core-hours, so half of
   Black's (≈ 2 × White's / 2 ≈ 6 core-hours) on 26 processes ≈ **15–30 minutes**.
4. **Composition** on B: `componi_nero.sh` (2 cores, 200 GB; §32.3): one check, `VALIDO` expected.

### 35.6 Tests

Local: `test_due_nodi` (dividi: disjoint, covering, dealt as stated; cedi/ricevi of a not-started exit; both halves
closed by their own guides; the `quadro` line; `unisci --paralleli 4` re-checks every imported closure; composition
`VALIDO`). Cluster: `campagna/cluster/prova_due_nodi.sh` (one job, two folders standing for the nodes: the real
`campagna_nero.sh` with `PARTE a|b`, `trasferisci_nero.sh` with local paths, `importa_nero.sh`, `componi_nero.sh`):
result in §35.7.

### 35.7 Result on the cluster

**37583** (cpu04, empty, solver c58f37a; `campagna/cluster/prova_due_nodi.sh`, one job, two folders standing for the two
nodes): `dividi` 7 + 7 exits; `cedi` 2 not-started exits from A, `ricevi` on B (5 + 9); each half run by the real
`campagna_nero.sh` with `PARTE a|b` (Kingsrow from the first slow attempt): A closed 5 (3 by the parallel stage), B
closed 9 (3), `quadro non_iniziate 0 in_corso 0 chiuse 5|9 aperte 0`; `trasferisci_nero.sh` A → B (161 MB, checksum pass:
no difference, ledger hash equal before and after); `importa_nero.sh` on B: **5 closures re-checked in 11 s, 26 verifiers
at a time**, 12 ledger lines; `componi_nero.sh` on B: **`VALIDO` in 39.8 s**, 15 certificates, 338 MB, 4.4 GB peak.
Also checked from the login node over the NFS mounts (`/scratch_cpu03/…/provalogin`, removed after): `dividi`, `cedi`,
`ricevi`, `stato` (7 + 7 → 5 + 9). `parte.txt` keeps the count of the division; the `quadro` line is the live one.

### 35.8 /work

`/work/<user>/dama/sol/provanero` (37 MB) and `…/misurafase1` (35 MB) are mine; `misurafase1` can be deleted
(results are home); `provanero` is reused by the next path test. Nothing of the campaign goes to `/work`.

## 36. Phase A (stage 1 alone, big-memory job) and phase B (21 November; coordinator's decision; written in English)

The user's proposal, adopted: **stage 1 at 2·10⁸ with 24 processes, in ONE big-memory job per node** (sol_grande.sh, up to
440 GB, nothing else of ours on the node, no helper): 24 × ~17 GB = 408 GB in the worst case, which a 200 GB job does not
hold (§34.4). Then the usual guide and helper (200 GB each) for the slow stage.

**State.** `_libro_carico/campagna/B` rebuilt with `budget1 200000000`, `processi1 24` (everything else as §34.2): CONFIG
sha256 **`8829020a29efb0b7c8038a1db018007ad1ea7335954c9d8e9ecd56cff24a540f`**; shards `B_a`, `B_b` (same CONFIG;
`bersagli.txt` `e2dbe8ea…`, `fa728107…`, 1 956 exits each).

**Phase A on node X (shard p):**
```
SOL_FULLDB=1 SOL_HOST=<X> scripts/cluster/sol_grande.sh fase1b-<p> 28 1800 440 campagna/cluster/fase1_nero_<p>.sh \
    solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
```
`fase1_nero.sh`: copies `B_<p>` to the node's `…/campagnaB/B` the first time (checks `parte.txt` after), writes
`FASE1_IN_CORSO`, builds the serial worker, runs `esegui --fase 1` (24 single jobs at once, each stage-1 certificate checked
by the unmodified verifier as it is collected), samples the workers' RSS sum and the node's free memory every 10 s
(`memoria_fase1.tsv`). It removes `FASE1_IN_CORSO` only when no exit of the shard is left without its stage-1 outcome and no
certificate waits for its verdict. Killed half-way (qdel, walltime): the same command again (finished single jobs are
kept, killed ones rerun). The automatic stops stay on (low node memory `memoria_libera_min_gb 15`, disk); a stage-1 job
has no declared peak.

**Switch to phase B on node X:** one command, from Git Bash at the root of `sol/campagna`:
`campagna/cluster/avvia_fase_b_nero.sh <X> <p>` — checks from the login node that X holds shard p, that phase A is
complete (no `FASE1_IN_CORSO`, no `ARRESTO.txt`), that no job of ours runs on X, then submits the guide
(`campagna_nero_<p>.sh`) and the helper (`aiutante_nero.sh`) with `sol_lungo.sh` (28 cores, 200 GB each). The guide also
refuses to start while `FASE1_IN_CORSO` exists. Nothing is lost in the switch: stage-1 certificates were verified during
phase A, and any closed exit still without a verdict is checked again by the guide at its start.

**Phase B, resume, rebalancing, end:** §35.2–35.5 unchanged.

**Measurement of phase A:** §36.1.

### 36.1 Phase A measured (37586, cpu04 empty, sol_grande 440 GB, solver c58f37a)

`misura_fase1_nero.sh` on the 52 Black exits with 24 pieces, `budget1 2e8`, `processi1 24`, the campaign's own `esegui
--fase 1`, to the end: **529 s of wall time**; 36 closed (`VALIDO`), 16 reached 2·10⁸ (`IGNOTO`, to the slow stage).
**Peak of the workers' RSS sum: 176.3 GB at 283 s, with 21 jobs running; largest single job 13.4 GB; node free memory never
below 376.6 GB** (cgroup anonymous memory at that moment 115.8 GB, total with page cache 181.3 GB).

Reading: the sample has only 52 exits, so the second wave thins out; on a shard of 1 956 exits the 24 slots stay full and
fill with hard exits as the easy ones close. Measured peak 40 % of 440 GB; the bound 24 × 17 GB (the largest per-job peak
at 2·10⁸, audit §2.4) = 408 GB is **within 10 % of 440 GB**; with the largest peak measured here (13.4 GB) 24 × 13.4 = 322
GB (73 %). Proposal if the coordinator wants the bound under 90 %: `processi1 22` (22 × 17 = 374 GB, 85 %). A phase-A job
killed for memory loses only its running single jobs: the same command reruns them.


## 37. Black: checklist after the decisions of 21 November (written in English)

Decisions: the first slow attempt is the **plain** worker (Kingsrow from the second attempt: on the easy fixture L20 with
true 1 s lists Kingsrow cost about 1.4 times the plain worker's expansions root-only and about 2 times with the second
level); phase A with **22 processes** (22 × 17 GB = 374 GB, under 90 % of 440 GB). No code change.

**Built state** `_libro_carico/campagna/B`, CONFIG sha256 **`cf001b7af34d3e78e98e716ad63df50e648305684bb0f030018b7f4b8c8e457f`**,
skeleton `b74dd7e7…`, 3 912 exits; shards `B_a` and `B_b` with the same CONFIG and the same split as before
(`bersagli.txt` `e2dbe8ea…`, `fa728107…`, 1 956 exits each). Dry run: 3 912 stage-1 jobs, 22 at a time, 2·10⁸; attempt 1
`--threads 13 --mib-tabella 49152 --mib-archivio 20480 --max-secondi 900`, plain, lever on; attempts 2–5 `--threads 26
--mib-tabella 49152 --mib-archivio 40960 --max-secondi 900`, Kingsrow from attempt 2, 2 levels × 2 moves, 1 s.

| decision | CONFIG |
|---|---|
| phase A: stage 1 alone, big-memory job per node | `budget1` 200000000, `processi1` 22 |
| first slow attempt: plain, 13 cores, 15 min, lever, two teams per socket | `kr_tentativo` 2, `core2p[0]` 13, `soglie[0]` 15, `rimpiazzo2p` 1, `tabella2p[0]` 49152, `archivio2p[0]` 20480, `picco2p_gb[0]` 105 |
| then up to 4 Kingsrow attempts, 15 min, 26 cores | `soglie` 15,15, `ripetizioni` 1,4, `core2p[1]` 26, `tabella2p[1]` 49152, `archivio2p[1]` 40960, `picco2p_gb[1]` 160, `kr_secondi` 1, `kr_linee` 2,2, `kr_livelli` 2 (1 = root only, CONFIG only), `kr_morbide` 1, `kr_riesame` 1000000, `kr_attesa` 600 |
| open after them: reported, skeleton never edited | `ordine_ripiego` soglie |
| hyperthread twins | `gemelli2p` 0 |
| automatic stops | `arresto_automatico` 1, `disco_max_gb` 800, `disco_libero_min_gb` 200, `memoria_libera_min_gb` 15, `picco_tolleranza` 1.25, `carico_massimo` 4 |

Procedure: §36 (phase A, switch), §35.2–35.5 (phase B, resume, rebalancing, end). Before launch: the confirming path test
on the final solver commit (§34.1).

## 38. Kingsrow's depth per attempt size; Black root-only (21 November; user's decision; written in English)

Decision: the Kingsrow attempts are **root-only** by default; the second level stays available, to be switched on only for
the last attempts of exits that do not close. Measured (job 37584, new share rule, 28 cores): root-only closed 6 of 6 runs
within 15 minutes on 134 and 178, depth 2 only 2 of 6; on the easy fixture depth 2 costs twice the plain worker's
expansions.

**`kr_livelli` is now one value per attempt size**, aligned with `core2p` / `tabella2p` / `soglie` (the i-th threshold uses
the i-th size; the last value holds beyond the list; a single value applies to every size): `-` or `0` = no Kingsrow at
that size (plain worker), `1` = root only, `2` = root and the second level. Kingsrow is used at attempt k of size j when
`k ≥ kr_tentativo` and the depth of size j is at least 1. **With depth 1 the second-level round is never computed** (the
background preparation runs only the rounds of the attempt's depth; a later depth-2 attempt computes only round 2, the
root list is reused). `kr_linee` stays the moves per level (2,2). `configura` checks the list (`-|0|1|2`, one per size or
one for all; depth 2 needs 2 moves at the second level). On the command line a list starting with `-` is written
`--kr-livelli=-,1`; with `configura`, `--imposta kr_livelli=-,1,2`.

**Built state** (`B`, `B_a`, `B_b`; everything else as §37): `kr_tentativo 2`, **`kr_livelli -,1`** (size 1 = the plain
first attempt, size 2 = the four Kingsrow attempts, root only). CONFIG sha256 in §38.1.

**Later, for exits still open after the four root-only attempts** (guides and helpers stopped, on each node's state, then
relaunch with the same commands; no code change):
```
campagna.py configura <state> --imposta soglie=15,15,15 --imposta ripetizioni=1,4,2 --imposta core2p=13,26,26 \
    --imposta tabella2p=49152,49152,49152 --imposta archivio2p=20480,40960,40960 --imposta secondi2p=900,900,900 \
    --imposta picco2p_gb=105,160,160 --imposta kr_livelli=-,1,2
```
(the sizes are aligned lists: a third size needs a third value in each; `espansioni2p` stays empty). The open exits then
get up to 2 more attempts of 15 minutes at 26 cores with Kingsrow at depth 2.

Tests: `test_profondita_per_taglia` (`-,1`: attempt 1 plain, attempt 2 root only, no second-level round at all; `1,2`:
attempt 1 root only for every exit, attempt 2 at depth 2 computes only round 2 and reuses the root list; `configura`
refuses depth 3), the other tests of `test_nero.py` unchanged.

### 38.1 Built state and checks

`_libro_carico/campagna/B`, `B_a`, `B_b`: CONFIG sha256 **`b2d5fc12b5da29e421c55f46eeb4160ea3caaf172dd49cdfe7c9b781f77f56af`**
(as §37 with `kr_livelli -,1`); same split (`bersagli.txt` `e2dbe8ea…`, `fa728107…`). Dry run: 3 912 stage-1 jobs, 22 at a
time, 2·10⁸; attempt 1 plain (13 cores, 48 GiB, 20 GiB, 900 s, lever); attempts 2–5 Kingsrow root-only (26 cores, 48 GiB,
40 GiB, 900 s). The later depth-2 change above was applied with `configura --secco` on a copy: accepted (`kr_livelli -,1 ->
-,1,2` and the aligned lists), the built state untouched. Quick tests: 91 green (the Kingsrow tests' second threshold raised
from 2.4 to 6 s: under load the fake worker's real serial solve could exceed 2.4 s).


## 39. The table's bucket gate as CONFIG; confirming path test on the candidate final solver (21 November; written in English)

**`cancello2p`** (CONFIG, 0|1, default 0): 1 = every parallel attempt (plain and Kingsrow) gets `DAMA_TT_BUCKET_GATE=1`
(bucket-local table writer locks, `opus/blocco-tt-rev`; measured by the coordinator: +16 % team rate, 46 closures
verified, tiny-table stress and ThreadSanitizer green; off = the worker as before). Like `rimpiazzo2p`: an inherited value
never reaches a worker (only what CONFIG asks), it is written in each attempt's `ambiente.txt`, the launch scripts refuse to
start when CONFIG asks for it and `dama_solver_par` does not contain the variable's name, the dry run prints it.

**Built state** (`B`, `B_a`, `B_b`; everything else as §38): `cancello2p 1`; CONFIG sha256
**`8f522e70d5d934a684f4fb13ceb174b63166564f13ee4016b0bafad6ea54bbd6`**; same split (`e2dbe8ea…`, `fa728107…`). Dry run:
stage 1 22 at a time at 2·10⁸; attempt 1 plain, attempts 2–5 Kingsrow root-only; gate and lever on.

### 39.1 Confirming path test on the candidate final solver (37606)

**37606** (cpu03, otherwise empty; the White state on its disk not touched; solver **`opus/blocco-tt-rev` 99b326d**
staged with this branch's tools; `dama_solver_par` `74f7f37f…`, unmodified verifier `289fd71a…`; sample state CONFIG
`772fa63a…`: Black's shape scaled, `cancello2p 1`, `rimpiazzo2p 1`, `kr_tentativo 2`, `kr_livelli -,1`), 620 s:
- stage 1: 8 of 14 closed; plain first attempts (6 cores, 30 s) with **lever and gate on** (`ambiente.txt`:
  `DAMA_SATURA_RIMPIAZZO=1 DAMA_TT_BUCKET_GATE=1`), 3 closed, 3 not;
- **Kingsrow root-only attempts** (12 cores) with lever and gate on, `DAMA_GARA_KR=2`, no `DAMA_GARA_LIVELLO2`, **no
  second-level round computed** (no `livello2` file): 2 closed `NON_PERDE`, one by the guide and one by the **helper**, their
  two preparations running at the same time (round 1: 10–11 positions in 5 s); an exit with a single root move ran the
  plain worker (depth 1: no split; the log says «preparazione NON riuscita … una mossa sola», then «lavoratore semplice»)
  and closed;
- **stop during a Kingsrow round** (SIGTERM to the guide's session): «fermata durante la preparazione di Kingsrow …
  nulla lanciato», no Kingsrow process left, no `ARRESTO`; **resume** with the same command: that attempt prepared again
  and closed;
- background verification: 14 `VALIDO`, `quadro non_iniziate 0 in_corso 0 chiuse 14 aperte 0`; no worker error in any
  `stderr`;
- `componi_nero.sh`: **`VALIDO` in 35.1 s**, 15 certificates, 298 MB, 4.0 GB peak.

## 40. Launch sheet of the Black campaign (21 November; written in English)

`sol/campagna` with `main` 76d4a23 merged: `solver core egdb egdb_raw verify manager` identical to `opus/blocco-tt-rev`
99b326d (the full net 37602 and the path test 37606 ran on exactly these sources); `scripts/cluster/sol_grande.sh` present
(identical to the one of the phase-A measurement 37586). States: `_libro_carico/campagna/B_a`, `B_b`, CONFIG
`8f522e70d5d934a684f4fb13ceb174b63166564f13ee4016b0bafad6ea54bbd6`. Node A = **cpu04** (shard a), node B = **cpu05**
(shard b). Every command below from **Git Bash at the root of `<home>\dama-sol-campagna`** unless it says "login
node" (`ssh -o BatchMode=yes <cluster>`, then the command). `D=<user>/dama/campagna/campagnaB`.

**0. Before.** `git log --oneline -1` (the commit of this section); `grep -c $'\r' campagna/cluster/*nero*.sh` all 0;
login node: `bash -lc 'qstat -a | grep <user>'` (slots), `bash -lc 'pbsnodes -aSj | grep -E "cpu0[45]"'` (both `0` jobs),
`ls /scratch_cpu04/$D /scratch_cpu05/$D` (must not exist: a fresh start).

**(a) Phase A, one job per node** (stage 1 alone, 22 single jobs at 2·10⁸, 440 GB). `sol_grande.sh` says "one such job in the
project at a time": two at once is the coordinator's decision for this campaign (each on its own empty node).
```
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_grande.sh fase1b-a 28 1800 440 campagna/cluster/fase1_nero_a.sh \
    solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_grande.sh fase1b-b 28 1800 440 campagna/cluster/fase1_nero_b.sh \
    solver core egdb egdb_raw verify ref manager scripts tools docs campagna _libro_carico
```
Each prints `inviato lavoro <id>`. After ~5 minutes, login node: `tail -3 /work/<user>/dama/sol/fase1b-a/out/<id>/job.log`
(build done; no error), `ls /scratch_cpu04/$D/B` (`FASE1_IN_CORSO`, `parte.txt` with `parte a`),
`tail -3 /work/<user>/dama/sol/fase1b-a/out/<id>/memoria_fase1.tsv` (22 jobs; RSS sum in GB; node free memory).
Progress: `grep -E "uscite|quadro" /scratch_cpu04/$D/B/riassunto.txt` (`non_provata` falls). Expected length: about
2–3 hours per node (1 956 exits, 22 at a time; not measured at this size).

**(b) Phase A complete on a node** when ALL of: the job has ended (`qstat` no longer lists `sol-fase1b-a`);
`/work/<user>/dama/sol/fase1b-a/out/<id>/job.log` ends with `FASE A COMPLETA: quadro …` (not «fase A non completa»,
not `ARRESTO`); `ls /scratch_cpu04/$D/B/FASE1_IN_CORSO` → no such file. Results home: `scripts/cluster/sol_ritira.sh fase1b-a <id>`.

**(c) Switch to phase B on that node** (one command; guide and helper, 28 cores and 200 GB each):
```
bash campagna/cluster/avvia_fase_b_nero.sh cpu04 a     # and, when B is ready: bash campagna/cluster/avvia_fase_b_nero.sh cpu05 b
```
It refuses (and says why) if the node holds another shard, phase A is not complete, `ARRESTO.txt` exists, or one of our
jobs still runs there. It prints the `quadro` line and the two `inviato lavoro <id>` lines (`sol-campagnab-a`,
`sol-aiutanteb-a`). **A helper that starts later is fine**: the Black guide always runs in helper mode (it publishes its due
attempts from the start and runs them itself while no helper is there); a helper queued behind the guide (e.g. waiting for
37585's slot) picks up the published attempts as soon as it runs. After ~10 minutes, login node:
`grep -E "con aiutante|Kingsrow pronto|parte a" /work/<user>/dama/sol/campagnab-a/out/<id>/job.log` (all three);
`tail -5 /scratch_cpu04/$D/B/lanci.log` (`parallelo avvio … taglia 1`, `core 13`); once the helper runs:
`ls /scratch_cpu04/$D/B/aiuto/` (`lanci-aiutante-<id>.log`).

**(d) Monitoring (login node), any time:**
- `cat /scratch_cpu04/$D/B/riassunto.txt` (and cpu05): `quadro non_iniziate N in_corso M chiuse C aperte K`, `soglie 15,15;
  dovute 15:…`, `oltre_soglia K`, `secondi_un_core / secondi_squadre / core_ore_squadre`; `RIFIUTATI` appears only on a
  refused certificate;
- **automatic stop**: `ls /scratch_cpu04/$D/B/ARRESTO.txt` (exists only after a stop; its one line says why: refused
  certificate, PERDE / PERDE_INDIZIO, guard, disk, memory out of plan); the guide's `job.log` then says `ARRESTO AUTOMATICO:
  …` and the job ends with code 5; the helper launches nothing while `ARRESTO.txt` exists;
- `grep -c "kingsrow .* preparazione riuscita" /scratch_cpu04/$D/B/lanci.log` (Kingsrow attempts prepared), `grep RIPIEGO`
  (Kingsrow attempts that fell back to the plain worker), `cat /work/<user>/dama/sol/campagnab-a/out/<id>/kingsrow.txt`
  (`Kingsrow pronto`);
- `cat /work/<user>/dama/sol/campagnab-a/out/<id>/nodo.txt` (load, free memory, disk) and `vivi_insieme.txt`;
- `cat /scratch_cpu04/$D/B/aperte.tsv` (every attempt that did not close).
- Fetch everything: `scripts/cluster/sol_ritira.sh campagnab-a <id>` (also while running).

**(e) Relaunch after walltime or death** (nothing accepted is lost; an attempt in flight restarts at the same place):
- phase A: the same `sol_grande.sh fase1b-<p>` command of (a), same node;
- phase B: `bash campagna/cluster/avvia_fase_b_nero.sh <node> <p>` if neither guide nor helper of that node runs; if only one of
  them died, its own command, same node:
  `SOL_FULLDB=1 SOL_HOST=<node> scripts/cluster/sol_lungo.sh campagnab-<p> 28 1800 200 campagna/cluster/campagna_nero_<p>.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools campagna _libro_carico`
  or `… sol_lungo.sh aiutanteb-<p> 28 1800 200 campagna/cluster/aiutante_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`;
- after an automatic stop: read `ARRESTO.txt`, decide, then on the login node `rm /scratch_<node>/$D/B/ARRESTO.txt`, then
  relaunch as above.

**(f) Rebalancing** (by hand: one node shows `non_iniziate 0 in_corso 0`, the other `non_iniziate` above ~40):
`qdel` the guide and helper of BOTH nodes; check `qstat`; login node, with X the busy node and Y the free one
(`P=/work/<user>/dama/sol/campagnab-a/src/campagna/campagna.py`):
```
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro                  # N = non_iniziate
python3 -I -B $P cedi /scratch_<X>/$D/B --quante <N/2> --dest /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P ricevi /scratch_<Y>/$D/B /scratch_<Y>/$D/cedute-<date>
python3 -I -B $P stato /scratch_<X>/$D/B | grep quadro; python3 -I -B $P stato /scratch_<Y>/$D/B | grep quadro
```
then (c) on both nodes.

**(g) End.** Both nodes: `quadro … non_iniziate 0 in_corso 0` and no `sol-campagnab-*` / `sol-aiutanteb-*` job (the helper
ends 5 minutes after its guide). Exits `aperte` (beyond the last attempt) are listed in `aperte.txt` of the guide's OUT:
the coordinator decides (e.g. depth 2 for them, §38) before composing.
1. **Copy** A → B (the receiving node is cpu05), from Git Bash:
   `ssh -o BatchMode=yes <cluster> 'bash -s' < campagna/cluster/trasferisci_nero.sh -- cpu04 cpu05`
   (nice 19, ionice idle, 100 MiB/s; prints the size, «copia finita», «controllo finito … nessuna differenza; registro
   <sha>»; rerun the same command if the connection drops: it resumes). Writes `/scratch_cpu05/$D/da_cpu04/` with `TRASFERITO`.
2. **Import** on cpu05 (every closure of A re-checked, 26 at a time):
   `SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh importab 28 600 200 campagna/cluster/importa_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`
   Done when its `job.log` says `unisci codice 0` and `controlli dell'importazione: N chiusure …`; then
   `grep quadro /scratch_cpu05/$D/B/riassunto.txt` (its own half) and every exit proved (next step checks it).
3. **Composition and the single check** on cpu05:
   `SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh componib 2 1800 200 campagna/cluster/componi_nero.sh solver core egdb egdb_raw verify ref corpus scripts docs tools campagna`
   Its `job.log` ends with `composizione <sha> radice W:W21,…:B1,…,12: … verifica VALIDO in … s`, then `VALIDO` and the
   `PREMESSA COERENZA kingsrow2 … obiettivo B` line; the package is `/scratch_cpu05/$D/finale/`.

**cpu03 instead of cpu04 or cpu05?** No reason to prefer it: cpu04 and cpu05 are empty, have the full database, and keep
the White state's disk (cpu03, 7.4 TB free) out of the campaign's way. cpu03 remains the spare if one of them fails.

## 41. Skipping Kingsrow's first root moves per attempt size (`kr_salta`; written in English)

**`kr_salta`** (CONFIG, default `0`): per attempt size exactly like `kr_livelli` (one value per size of `core2p`, or one
value for every size): how many of Kingsrow's first root moves a Kingsrow attempt of that size leaves aside. With `0` (or
the key absent, as in a CONFIG written before it) nothing changes: same files, environment and log lines.

With skip s > 0 the worker gets a derived list **`kingsrow/<id>.lista-s<s>`**: Kingsrow's order from its move s+1, the
first s moves **appended at the end** (not dropped). The leader takes the list's first entry, the next n−1 entries get a
line each; the worker gives a later line (after a line ends) only to a listed move, so a skipped move stays eligible for a
line, and once the leader's move is refuted its root opens to every move anyway. The derived list is written from
`<id>.lista` (no new Kingsrow round at the root); `<id>.lista` and `<id>.livello2-n<n>` are never rewritten. At depth 2
the second level is computed under the root moves actually searched (at each node Kingsrow's first two moves, as before)
into **`kingsrow/<id>.livello2-n<n>-s<s>`** (its Kingsrow batch files: `<id>.livello2-s<s>.posizioni|.tsv|.log`); the
background preparation (§33) looks for and builds that file. **Few root moves:** the effective skip is
`min(kr_salta, max(0, moves − lines))`, so the attempt keeps the lines it would have without the skip (3 moves and 2
lines: at most 1; 2 moves: none).

`lanci.log` note of such an attempt: `…; 2 linee su 3 mosse; salto 1 (chiesto 1); prime <2nd> <3rd>; profondita' 2; …`,
and with a reduced skip `salto 1 (chiesto 2, ridotto: 3 mosse per 2 linee)`. `configura` checks the list (integers ≥ 0,
one per size or one for all) and adds the key to an old CONFIG. Example, four sizes, only size 4 skips one move (Kingsrow's
2nd and 3rd moves, with the second level if size 4 has depth 2 in `kr_livelli`):
```
campagna.py configura <state> --imposta kr_salta=0,0,0,1
```
Tests: `test_nero.py` `Nero.test_salta` (sizes 0,0,1 at depth 2: the third attempt's list and level-2 file, one root
round, the earlier files intact, `configura` refusals), `Nero.test_salta_config_vecchia` (CONFIG without the key, then
`configura` adds it), `Ambiente.test_salto` (reduced skip, background preparation of the skip's files, validation).

## 42. The worker's root trace for Kingsrow attempts (`kr_traccia`, `kr_traccia_passo`; written in English)

**`kr_traccia`** (CONFIG, default `0`): per attempt size exactly like `kr_livelli` (one value per size of `core2p`, or
one value for every size), `0` or `1`. With `1`, an attempt of that size **that runs with Kingsrow** (its environment
has `DAMA_GARA_KR`) also gets `DAMA_GARA_TRACCIA=<state>/parallelo/<id>-t<k>/u/traccia_gara.tsv` and
`DAMA_GARA_PASSO=<kr_traccia_passo>`: the worker's root trace (docs/GARA_MOSSE_X.md §5c), one sample every step,
inside the attempt's own output folder (hashed into `pacchetto.txt` like every file there, not compressed).
**`kr_traccia_passo`** (CONFIG, default `10`): the step in seconds, ≥ 0.1. A plain attempt (the first one, a size with
no Kingsrow, any fallback to the plain worker) never gets the trace. With `0` at every size (or the keys absent, as in a
CONFIG written before them) nothing changes: same environment, files and log lines. `lanci.log` of a traced attempt
ends its Kingsrow note with `; traccia ogni <step> s`. `configura` checks both keys and adds them to an old CONFIG.

The trace is diagnostic only: it never changes the search, takes the shard lock of about a hundred watched positions
once per step from its own thread, and a write error ends the trace, not the attempt. With `DAMA_GARA_KR` the leader's
root watch is on anyway, so the search runs exactly as without the trace. The guide's watcher
(`campagna/cluster/campagna_nero.sh`) copies every `parallelo/*/u/traccia_gara.tsv` to `$OUT/traccia_gara-<id>-t<k>.tsv`
every `OSSERVA_S` seconds: a copy survives the deletion of the folder of an attempt killed by a signal (§21).

Example, five sizes, only the fifth traced, one line every 10 s:
```
campagna.py configura <state> --imposta kr_traccia=0,0,0,0,1 --imposta kr_traccia_passo=10
```
**No closure switch.** The parallel worker has no team-wide explicit closure (docs/RISOLUTORE.md 4.3): its stall guard
and `--chiusura-periodica` act per worker session and end in a serial closure after the team stops, and
`--chiusura-finale si` merges the whole team archive into the serial archive before a single-threaded closure. Neither
is usable on the campaign's attempts (`opzioni2p` keeps `--chiusura-finale no`); see the closure note in
docs/GARA_MOSSE_X.md §5c.

Tests: `test_nero.py` `Nero.test_traccia` (sizes 0,1: the plain first attempt without a trace even with an inherited
`DAMA_GARA_TRACCIA`; the Kingsrow attempt with the trace in its own `u/`, the step, the log note; `configura`
refusals), `Nero.test_traccia_config_vecchia` (CONFIG without the keys, then `configura` adds them),
`Ambiente.test_traccia` (size, fallback and default cases, validation). The worker's side: `tools/gara/test_gara.py`
`kr1_watch`, `kr1_reopens` and the unwritable trace cases.

## 43. The Black campaign: how it ended (21–22 November 2026)

Read on 23 November, read-only, from both states (`/scratch_cpu04/$D/B/`, `/scratch_cpu05/$D/B/`: `registro.log`,
`config_storia/`, `CONFIG.json`, `lanci.log`, `aiuto/lanci-aiutante-*.log`, `aperte.tsv`, `riassunto.txt`,
`verifica_finale.log`, `parallelo/<id>/u/statistiche.txt`), the jobs' OUT folders under `/work/<user>/dama/sol/` and
`_finale/trasferisci.log`. Times CET, from the logs. Everything below is measured in those files unless it says
"coordinator's reading" or "coordinator's log".

**Course.** Skeleton `b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068`, 3,912 exits, 1,956 per shard.

| step | cpu04 (shard a) | cpu05 (shard b) |
|---|---|---|
| phase A (stage 1 alone) | 37609, 21 Nov 05:31:43–08:33:16: `FASE A COMPLETA`, 1,475 closed, 481 to stage 2 | 37610, 05:34:25–08:34:36: 1,480 closed, 476 to stage 2 |
| phase B, CONFIG `8f522e70…` (§39) | guide 37612 08:41:32, helper 37613 08:41:44 | guide 37614 08:44:47, helper 37615 09:41:39 |
| open after the third attempt | 6 exits | 3 exits (all three also failed a fourth 15-minute attempt before the change) |
| third size, CONFIG `3b36eda4…` (17:13, both nodes) | guide 37672, helper 37673, 17:40:43; the 6 closed; **shard complete 19:29:05** | guide 37674, helper 37675, 17:40:43; 2 closed, 1 left |
| fourth size, CONFIG `7e382a5f…` (19:42, cpu05 only) | – | guide 37692 alone, 19:42:32; attempts 7 and 8 failed; the job ended with `USCITE APERTE OLTRE L'ULTIMA SOGLIA: 1 … nessuna composizione` |
| fifth size, CONFIG `31d24ba6…` (23:33, cpu05 only) | – | guide 37696 alone (`job.pbs`: `select=1:ncpus=28:mem=400gb:host=cpu05`), 23:33:47; attempt 9 closed; **shard complete 22 Nov 00:20:03** |

The coordinator's log has 3,903 exits closed by 17:00; the ledgers show the 9 exits that reached a fourth attempt (6 a, 3 b).
One attempt in flight at the 17:13 stop (cpu05, attempt 5 of `B:W16,21,24,25,26,27,29,30,31,32:B1,2,3,4,5,6,8,9,11,13`,
started 17:05:59 at the old 15-minute size) left no ledger line and was rerun at the new size at 17:47:38 (§40 e).

**Configurations** (`config_storia/` keeps each replaced CONFIG under its sha256; ledger lines `CONFIG <new> <old>`: cpu05
6878, 6893, 6900; cpu04 6894). Only the keys that changed; everything else as §39 (`cancello2p 1`, `rimpiazzo2p 1`,
`kr_tentativo 2`, `kr_morbide 1`, `opzioni2p` with `--chiusura-finale no`):

| CONFIG sha256 | written | `soglie` | `ripetizioni` | `core2p` | `tabella2p` | `archivio2p` | `secondi2p` | `picco2p_gb` | `memoria2p_gb` | `kr_linee` | `kr_livelli` | `kr_salta` | `kr_traccia` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `8f522e70d5d934a684f4fb13ceb174b63166564f13ee4016b0bafad6ea54bbd6` | launch (§39) | 15,15 | 1,4 | 13,26 | 49152,49152 | 20480,40960 | 900,900 | 105,160 | 195 | 2,2 | -,1 | – | – |
| `3b36eda43e0eee18a0b94d6c4c6bb08f4ffad923711587cfc267ae06830fdbde` | 17:13, both | 15,15,30 | 1,2,2 | 13,26,26 | …,49152 | …,77824 | …,1800 | …,190 | 195 | 2,2 | -,1,2 | – | – |
| `7e382a5f0968db6d512e3c30521e9326199313e66641edb15f064c0bfee5bf2a` | 19:42, cpu05 | 15,15,30,60 | 1,2,2,2 | …,26 | …,49152 | …,98304 | …,3600 | …,190 | 195 | 2,2 | -,1,2,2 | 0,0,0,1 | – |
| `31d24ba6330fddbf61544b7c1f86f4d3b122f8f0f22cfeccdc630b082eca7f7f` | 23:33, cpu05 | 15,15,30,60,120 | 1,2,2,2,1 | …,26 | …,98304 | …,131072 | …,7200 | …,310 | 380 | 1,2 | -,1,2,2,1 | 0,0,0,1,0 | 0,0,0,0,1 (`kr_traccia_passo 10`) |

`kr_linee` is per level, not per size: `1,2` gives every Kingsrow size a single root line (the leader alone on Kingsrow's
first move); one exit was left when it was set. cpu04 stayed at `3b36eda4…` to the end.

**The third size (30 minutes, Kingsrow depth 2) closed 8 of the 9** (`PARALLELO … -` lines; 926–1,642 s):

| node | exit | attempt | s |
|---|---|---|---|
| cpu04 | `B:W16,17,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,9,15,19` | 4 | 1,010.7 |
| cpu04 | `B:W16,18,21,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,11,12,19` | 4 | 1,144.1 |
| cpu04 | `B:W16,18,25,26,27,28,29,30,31,32:B1,2,3,4,5,7,8,9,15,19` | 4 | 1,089.9 |
| cpu04 | `B:W16,21,24,25,26,27,29,30,31,32:B1,2,3,4,5,7,8,9,15,19` | 4 | 1,055.8 |
| cpu04 | `B:W18,20,22,23,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,11,12,13` | 4 | 926.1 |
| cpu04 | `B:W17,18,20,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,11,12,19` | 5 (4 failed, 1,833.7 s) | 1,641.7 |
| cpu05 | `B:W16,21,24,25,26,27,29,30,31,32:B1,2,3,4,5,6,8,9,11,13` | 5 | 1,467.0 |
| cpu05 | `B:W18,20,22,23,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,16` | 5 | 1,349.7 |

**The last exit** `B:W17,19,22,24,25,26,27,28,30,31:B1,3,4,5,7,8,10,12,13,15` (shard b). Root moves by Kingsrow's 1 s rank
as in docs/DIAGNOSI_ULTIMA_USCITA.md: KR1 13–18, KR2 12–16, KR3 7–11, KR4 15–20, KR5 5–9, KR6 10–14, KR7 3–6.

| att | start (21 Nov) | size | cores | cap s | Kingsrow (`lanci.log`) | table / archive MiB | s | result | expansions | peak RSS GB |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 10:48:11 (helper) | 1 | 13 | 900 | none (plain) | 49152 / 20480 | 910.7 | `IGNOTO budget_tempo` | 4,060,083,169 | 88.1 |
| 2 | 15:13:28 | 2 | 26 | 900 | root only, 2 lines | 49152 / 40960 | 918.1 | `IGNOTO budget_tempo` | 7,764,695,976 | 104.0 |
| 3 | 16:18:41 | 2 | 26 | 900 | root only, 2 lines | 49152 / 40960 | 918.3 | `IGNOTO budget_tempo` | 7,734,670,805 | 103.4 |
| 4 | 16:35:06 (helper) | 2 | 26 | 900 | root only, 2 lines | 49152 / 40960 | 917.2 | `IGNOTO budget_tempo` | 7,612,104,766 | 104.7 |
| 5 | 17:47:36 (helper) | 3 | 26 | 1800 | depth 2, 2 lines | 49152 / 77824 | 1,832.5 | `IGNOTO budget_tempo` | 15,173,935,346 | 118.1 |
| 6 | 18:41:43 | 3 | 26 | 1800 | depth 2, 2 lines | 49152 / 77824 | 1,833.1 | `IGNOTO budget_tempo` | 15,137,287,912 | 125.4 |
| 7 | 19:49:16 | 4 | 26 | 3600 | depth 2, `salto 1 (chiesto 1)`: lines on KR2 12–16 and KR3 7–11 | 49152 / 98304 | 3,664.2 | `IGNOTO budget_tempo` | 29,309,795,446 | 146.9 |
| 8 | 20:51:22 | 4 | 26 | 3600 | as 7 | 49152 / 98304 | 3,662.2 | `IGNOTO budget_tempo` | 29,434,324,390 | 148.0 |
| 9 | 23:40:24 | 5 | 26 | 7200 | `1 linee su 7 mosse`, KR1 13–18 only, depth 1, `traccia ogni 10 s` | 98304 / 131072 | 1,788.2 | **`NON_PERDE`** | 14,058,930,987 | 191.7 |

(Attempts 1–8: `aperte.tsv`; attempt 9: ledger lines 6901–6904, `parallelo/f5f5b2b30b5213949c7a0901-t9/u/statistiche.txt`
`memoria_picco_rss 191740653568`, `taglia.txt` `taglia 5 core 26 tabella 98304 archivio 131072 picco 310`.)

Between attempts 8 and 9, the diagnosis of the traces of attempts 1–8 (docs/DIAGNOSI_ULTIMA_USCITA.md, measured, nothing
re-run): in every attempt KR2–KR7 are refuted within ≤ 2.3 G tickets (minutes) and only KR1 13–18 stays open; 3–38 % of
the expansions (median 24 %) go to tasks of root lines already refuted; KR1's subtree is a level king endgame whose
re-expansion share grows with the attempt's length. The fifth size takes that document's options 2 (the whole team on KR1),
3 (twice the table) and 5 (the root trace) by CONFIG alone; no code changed. Which of the three made attempt 9 close is not
separable from one run (coordinator's reading: the table and the single line together; not measured).

Attempt 9: certificate `22a4c07df30913323cc241b55c807804fe1627469766eafde0595c7b0d851baf`, 4,736,540,168 bytes; ledger
`VERIFICA 22a4c07d… VALIDO PREMESSA_COERENZA_kingsrow2_98caf23f…_obiettivo_B 289fd71aeacfee28`; `lanci.log` 22 Nov
00:10:42 `parallelo fine … NON_PERDE 1788.2s`, 00:19:51 `parallelo VALIDO`. Trace
`campagnab-b/out/37696/traccia_gara-f5f5b2b30b5213949c7a0901-t9.tsv` (171 samples, 10 s apart): the root row shows the
other six root moves at their first numbers all along and 13–18 going from `A/18/383` to `D/1/1` in the last sample
(1,706.8 s). The watched White-to-move node under 13–18, `W:W6,17,24,25,27,28,30,31:B1,3,4,5,7,8,12,K29`, has 8 replies:
7 already proved at the first sample (10 s), the eighth, `B:WK2,17,24,25,27,28,30,31:B1,3,4,5,7,8,12,K29` (Kingsrow's
level-2 node, DIAGNOSI §5), open until the end and proved in the last sample. At 1,700.1 s the trace finds no table entry
for 13–18 (`-/0/0`) or for that reply.

**Shards complete.** cpu04: 37672 `quadro non_iniziate 0 in_corso 0 chiuse 1956 aperte 0`, 1,956 certified (481 parallel,
1,475 single), `fine` 21 Nov 19:29:05. cpu05: 37696 the same quadro, 1,956 certified (476 parallel, 1,480 single), `fine`
22 Nov 00:20:03. No `ARRESTO.txt` on either node, no `RIFIUTATI` in either `riassunto.txt`.

**Final procedure (§40 g)**, all on 22 November:

| step | job | measured |
|---|---|---|
| transfer cpu04 → cpu05 | `trasferisci_nero.sh`, from 00:21:57 | 125 G of certificates, limit 102400 KiB/s; copy 2,631 s; checksum pass 2,453 s, `nessuna differenza`; ledger `411008d701f686adb80255584cd6960ae2115c6a48159edbf50304d62e5943ad` |
| import | **37714** (`importab`, cpu05, 01:49:05) | `unisci codice 0 in 1551 s` (25 min 51 s wall, 11,988,440 kB peak); `controlli dell'importazione: 1956 chiusure in 973 s, 26 processi alla volta`; no refusal in `unisci.log` or `job.log`; 2,485 new ledger lines |
| composition and the single check | **37715** (`componib`, cpu05, 02:18:22) | `composizione b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234 radice W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12: 3913 certificati, 269136660700 byte nella chiusura, verifica VALIDO in 31740.7 s`; `PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B`; `componi: codice 0 in 32314 s`; job wall 8 h 58 min 33 s, peak 37,359,624 kB; `finale/` 251 G on disk |

cpu05 ledger after the import: line 13302 `COMPOSIZIONE b5f14a94…0234 W:W21,…:B1,…,12 b74dd7e7…f068 VALIDO 269136660700`;
3,912 `CERTIFICATO`, 3,912 `VERIFICA` all `VALIDO` with verifier `289fd71aeacfee28`, 3,912 `ESITO … NON_PERDE`, 1,014
`ESITO … IGNOTO`, no other outcome. `verifica_finale.log`: `dama_verify cert --richiesta NON_PERDE B W:W21,…:B1,…,12 --db
kingsrow2 …/db_2_10 --pacchetto …/campagnaB/finale …`, `VALIDO`, the premise line, `INFO verificatore
289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326`, seven `INFO generatore-produttore` digests, `codice 0`.

**Database leaves of the Black closure**: job 37730, docs/FOGLIE_9_10.md §7.1 (8,410,324,036 records, 1,443,047,829
database-leaf records, 262,176,358 distinct 9/10-piece leaves, no anomaly). The support walks and the solver test were not
run for Black. Owner's decision of 22 November (coordinator's log): the 9–10-piece database is not verified; the premise
`PREMESSA COERENZA kingsrow2 98caf23f… obiettivo B` stays declared; docs/PROGETTO_VERIFICA_DB_9_10.md is a design, not
implemented and not reviewed.

**Open defects found on the way (not fixed):**
- **Tasks of refuted root lines keep running and keep their share**: `task_done` returns a refuted line's move to the
  leader but does not cancel the line's other tasks, and `donate()` still counts them against the dead line's quota
  (DIAGNOSI §4, 3–38 % of the expansions). Attempt 9 avoided it only by having no line.
- **No explicit closure of cycles while a team runs**: `--chiusura-periodica` acts per worker session and ends in a serial
  closure after the team stops (it breaks the team); `--chiusura-finale si` merges the whole team archive into one
  single-threaded closure, impractical at this size (§42; docs/RISOLUTORE.md 4.3).
- **Hint results and open entries high in the tree are evicted from the table**: no entry is pinned in the parallel table
  (docs/INDAGINE_PAVIMENTO_PARALLELA.md: the root's entry evicted after ~100 s); attempt 9's trace finds no entry for
  13–18 at 1,700.1 s. That hint results are among the evicted entries is the coordinator's reading.
