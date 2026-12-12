# Continuare i lavori invece di ricominciarli

Registro del 14 novembre 2026. Codice cambiato: `solver/` (sospensione e
continuazione nel `servizio`, tabella dimensionata su un budget dato, test
nuovo) e `manager/` (catene di tentativi nella politica `pn`, sessioni sospese
tenute e abbandonate in base alla memoria, test nuovo, strumenti di misura).
Nessuna modifica a `core/`, `egdb/`, `egdb_raw/`, `verify/`: sul cluster sono
compilati dal commit `9e41bec` (archivio `manager/bench/cluster/continua_base.tar`).
Misure soltanto sul cluster, con `scripts/cluster/sol_job.sh`, etichetta
`continua`, un job per volta.

## In breve

- **Sospendere e continuare** (§2): un lavoro del `servizio` che esaurisce il
  budget si ferma nel punto esatto del controllo del budget, genera con `fork()`
  un processo che scrive i file del tentativo (identici a quelli del lavoro da
  capo con quel budget) e resta sospeso con tutto lo stato intatto; continuato
  fino a B′, è **espansione per espansione il lavoro da capo con B′**. Quindi il
  registro descrive il lavoro come eseguito da capo, una sessione persa vuol
  dire solo rieseguirlo, e determinismo e ripetibilità restano (§5.3).
- **Le dipendenze dal budget** (§3): la tabella (e le sue pagine grandi) seguiva
  il budget; ora segue un budget della tabella N dato con `--espansioni-tabella`.
  Il budget dell'estrazione si ricalcola alla continuazione. Nient'altro nella
  ricerca legge il budget.
- **Catene** (§4): N è fisso per una catena di tentativi dello stesso nodo
  (`crea --continuazione si --catena H`: N = H × il primo budget, al più
  `budget_max`); dentro la catena il tentativo successivo è lo stesso lavoro con
  più budget (stessi lemmi, stessa N) e continua la sessione; oltre N comincia
  una catena nuova. `esegui --sessioni S` tiene le sessioni, sotto `--memoria-gb`.
- **Prove** (§6): 645 tentativi e 273 continuazioni di 484 catene (grafi
  astratti, posizioni senza database, il 2–8 in ablazione, i 168 lavori reali
  dei candidati con il 2–10), tutti **identici file per file** al lavoro da
  capo (job 36652); pause dentro una chiusura, con
  risultati condizionali pendenti, in fondo a ricorsioni profonde. Gestore: stessi
  lavori e stesso certificato della radice con e senza sessioni, con abbandoni
  per numero, per memoria e casuali, sessioni che muoiono o rispondono male,
  uccisioni del gestore e dei lavoratori; suite intera in sette modi OK
  (job 36649). `contatori_benchmark` identico; `ablazione_A` nei conteggi ammessi.
- **Misure** (§7, mini-pilota, 2–10, 28 slot, impostazioni di
  GESTORE_PER_IL_PILOTA §10): il lavoro **rifatto** su l2 in 15 minuti scende
  dal 46% delle espansioni fatte al 24% (H = 2), 15% (H = 4), 6% (H = 0); le
  espansioni **utili** (fatte meno rifatte) salgono da 5,8 a 7,1 / 7,6 / 7,3
  miliardi (+22% / +31% / +25%). x1 si chiude in 13 s invece di 28 (H = 4, metà
  della CPU), gli altri obiettivi come prima. Il prezzo: espansioni più lente
  del 15–30% per CPU (tabelle più grandi del necessario all'inizio della catena,
  `fork` e copia su scrittura) e memoria: su l2 fino a 224 sessioni sospese,
  133 GiB (media 118 sessioni, 70 GiB) con H = 4. l2 non si chiude in 15
  minuti in nessuna configurazione.
- **Raccomandato per il pilota** (§9): `--continuazione si --catena 4`,
  `esegui --sessioni 400 --memoria-gb 180` in un job da 190 GB.

## 1. Il problema

Con la politica `pn` (docs/GESTORE_PER_IL_PILOTA.md) un nodo riceve tentativi
sempre più lunghi, con il budget che raddoppia, finché si decide o arriva a
`budget_max`. Ogni tentativo che finisce `IGNOTO` butta via tutto quello che il
lavoratore ha costruito (tabella, archivio dei testimoni, risultati
condizionali) e il tentativo successivo lo rifà da zero. Con il raddoppio la
somma dei tentativi falliti vale circa quanto l'ultimo: circa metà del lavoro
su un nodo che chiede più tentativi è lavoro rifatto. È la richiesta 1 di
GESTORE_PER_IL_PILOTA §12.

Due proprietà non si possono perdere:

- **determinismo e ripetibilità**: l'esito del gestore non dipende dai tempi né
  dalle interruzioni, e un gestore che riparte deve poter riprodurre ogni
  risultato di un lavoro dal solo registro;
- **la correttezza non passa mai dal lavoratore**: conta solo un certificato
  accettato dal verificatore, e nulla deve rendere più facile produrre qualcosa
  di sbagliato.

## 2. L'idea: sospendere e continuare

Quando un lavoro esaurisce il budget, il processo del lavoratore **non finisce**:
si ferma nel punto esatto dove la ricerca controlla il budget, con tutto lo
stato in memoria così com'è (tabella, archivio, risultati condizionali, il
cammino e la ricorsione stessa sullo stack). Più tardi il gestore può dirgli
«continua fino al budget B′» oppure «abbandona».

Il punto chiave è un fatto della ricerca: **nulla nella ricerca dipende dal
budget, salvo il momento in cui fermarsi**. Allora un lavoro sospeso a B e
continuato fino a B′ fa esattamente, espansione per espansione, quello che
farebbe un lavoro avviato da capo con budget B′: fino a B le due ricerche sono
la stessa (stesso programma deterministico, stessi dati), a B l'una si ferma e
riparte senza cambiare nulla, l'altra passa oltre. Quindi:

- **la continuazione dà gli stessi file** (certificato, figli, numeri,
  contatori) del lavoro da capo con B′;
- il **registro** può descrivere il lavoro continuato come se fosse stato
  eseguito da capo con il budget finale; dopo un crollo le sessioni sospese
  sono perse, e il gestore che riparte esegue il lavoro da capo e ottiene lo
  stesso risultato, byte per byte.

### 2.1 Che cosa deve succedere quando il budget finisce

Un tentativo che finisce il budget deve comunque produrre i suoi file, perché
il gestore li usa subito (numeri per figlio di `figli.txt`, certificati dei
figli già risolti, eventuale soluzione trovata dalla chiusura finale). Un
lavoro normale, a quel punto, esce da tutte le attivazioni (3.8), esegue la
chiusura finale (4.3.3), estrae i certificati dei figli: tutto ciò **modifica**
la tabella e l'archivio. Se lo facesse la sessione stessa, la continuazione non
sarebbe più il lavoro da capo.

Soluzione: nel punto di arresto la sessione fa `fork()`. Il figlio (il
*relatore*) è una copia esatta della sessione in quel punto: solleva
l'interruzione come un lavoro qualunque, esegue la chiusura finale, l'estrazione,
scrive i file ed esce. I suoi file sono **identici a quelli del lavoro eseguito
da capo con budget B**, perché il relatore è quel lavoro nel punto in cui si
ferma. La sessione aspetta il relatore e resta sospesa con lo stato intatto
(le pagine scritte dal relatore sono sue copie, *copy-on-write*). Così:

- il risultato di ogni tentativo è quello di sempre (il gestore non vede
  differenze nei file, nemmeno nel tentativo sospeso);
- la sessione continua da uno stato che nessuna fase finale ha toccato.

Alternative scartate: sospendere *dopo* l'uscita dalle attivazioni (la
continuazione partirebbe da uno stato diverso dal lavoro da capo, con i numeri
già riscritti: equivalenza persa); far scrivere al gestore la «continuazione»
come un lavoro nuovo con una tabella calda caricata da file (vedi §8: un
lavoro diverso, con un'equivalenza da dimostrare a parte).

### 2.2 Dove si ferma la ricerca

Il solo punto di arresto è il controllo del budget di ricerca,
`Session::budget_expansion` (search.cpp), chiamato prima di ogni espansione:
in `MID` (3.7) e nelle espansioni forzate della chiusura (4.3.2, closure.cpp).
Lì il codice di prima sollevava `Interrupt{"budget_espansioni"}`; ora chiede a
un oggetto `Suspender`, se c'è, di mettere in pausa. La pausa è una chiamata di
funzione che **ritorna senza aver cambiato nulla della ricerca**: cambia solo
il limite (`exp_limit_`, e con esso il budget dell'estrazione), l'orologio
(`t_start` avanza del tempo passato in pausa, così i tempi in
`statistiche.txt` restano quelli del lavoro) e, fuori dalla sessione, la
cartella d'uscita e la riga di comando scritte in `configurazione.txt`. Dopo,
la ricerca prosegue con l'istruzione successiva al controllo, come se il
budget fosse stato più grande fin dall'inizio. Che la pausa cada dentro una
chiusura, con risultati condizionali pendenti o in fondo a una ricorsione
profonda non fa differenza: lo stack e la memoria restano quelli (il test lo
conta, §6).

Nel relatore la stessa chiamata risponde «nessuna pausa» e la ricerca solleva
l'interruzione come sempre.

## 3. Le dipendenze dal budget, una per una

Cercate con `grep` su `max_espansioni`, `exp_limit_`, `ex_limit_`,
`max_secondi`, `t_start` in `solver/src` e controllate dal test (§6). Ogni
voce: che cosa leggeva il budget e come si è tolta la dipendenza.

| Dove | Che cosa dipendeva dal budget | Come ora |
|---|---|---|
| `main.cpp`, `make_config` | dimensione della tabella con `--mib-tabella-max` (24 byte per espansione del budget) | opzione nuova `--espansioni-tabella N`: la tabella segue N (il budget della **catena**, §4) invece di `--max-espansioni`. Una richiesta di continuazione deve avere la stessa N, e quindi la stessa tabella |
| `search.cpp`, costruttore | pagine grandi dall'inizio se il budget è ≥ 4·10^6 | stessa regola su N. Le pagine grandi non cambiano i risultati (solo la velocità): non serviva per l'equivalenza, serve perché la scelta segua la dimensione vera della tabella |
| `search.cpp`, `set_limits` | budget dell'estrazione e della chiusura finale = max(10^4, B/10) | ricalcolato quando la sessione continua: il relatore del tentativo B′ ha il budget di estrazione di B′, come il lavoro da capo |
| `search.cpp`, `budget_expansion` | il punto di arresto | il punto di pausa (§2.2) |
| `search.cpp`, `check_time` | limiti in secondi (`max_secondi`, `max_secondi_totali`, estrazione) dall'inizio del lavoro | `t_start` avanza del tempo in pausa. Il gestore non usa limiti in secondi (C7): con un limite in secondi nessun lavoro è riproducibile comunque |
| `output.cpp`, `run_job` | `tempo_totale`, CPU del lavoro | `tempo_totale` dall'`t_start` spostato; la CPU del relatore parte dalla CPU della sessione al `fork` (`set_cpu_base`), altrimenti `getrusage` del figlio ripartirebbe da zero. Sono campi di tempo, esclusi da ogni confronto |
| `output.cpp`, `config_text` | righe `max_espansioni`, `max_espansioni_estrazione` | scritte dalla configurazione aggiornata: identiche al lavoro da capo |
| `run_job`, controllo di `memoria_dichiarata` | dimensione della tabella | dipende da N, fisso nella catena |
| `servizio`, *pool* di tabelle | la tabella prestata è memoria **condivisa**: il relatore la scriverebbe nella sessione | una richiesta `sessione` non prende mai una tabella del pool (memoria privata) |
| gestore, `memoria_lavoro` | stima T(B) della tabella | stima su N |

Altro letto dalla ricerca e indipendente dal budget: `guardia`,
`espansioni_forzate`, `mib_archivio` (limite dell'archivio, `archivio_pieno`),
`max_pendenti`, `max_nodi_chiusura`, `chiusura_periodica` (conta le
espansioni fatte, non il budget). Il lettore del database non ha stato che
cambi i valori; le sue cache dipendono solo dalla sequenza delle letture, che
è la stessa.

## 4. La tabella: perché le catene

La tabella oggi segue il budget (24 byte per espansione): è la scelta che rende
il lavoratore veloce (LAVORATORE_PER_LAVORO §3). Un lavoro continuato deve
avere la tabella del lavoro da capo, che si conosce solo se il budget finale è
noto all'inizio. Le possibilità valutate:

- **tabella per il budget massimo di tutti i tentativi** (`budget_max`): un
  primo tentativo da 10^6 con una tabella da 3,2·10^7 tocca comunque quasi tutte
  le pagine (2·10^6 inserimenti in 188 000 pagine da 4 KiB, o tutte le pagine
  grandi), cioè azzera 736 MiB invece di 32, e cerca più lentamente (meno
  cache); e una sessione sospesa a 10^6 tiene 0,75 GB. Si paga su ogni nodo,
  anche sui tanti che si decidono al primo tentativo;
- **ridimensionare la tabella alla continuazione**: impossibile senza toccare
  la ricerca, perché le attivazioni sullo stack tengono puntatori alle loro voci
  (`TTEntry`); e una tabella diversa dà un lavoro diverso appena ci sono
  sostituzioni, cioè quasi sempre nei lavori che usano tutto il budget
  (0,1–1,2 sostituzioni per espansione con 24–100 byte per espansione,
  LAVORATORE §3.2);
- **catene di fattore H** (scelta): il primo tentativo di una catena, con budget
  b, ha la tabella per N = H·b (al più `budget_max`); i tentativi successivi
  dello stesso nodo, finché il budget sta in N, sono **lo stesso lavoro con più
  budget** e continuano la sessione; oltre N comincia una catena nuova (lavoro
  da capo, tabella per H volte il suo budget). Con H = 4 e il raddoppio: catene
  b, 2b, 4b poi 8b, 16b, 32b. Il lavoro rifatto scende da circa la metà a circa
  un ottavo (per un nodo che arriva a 32b: 4b rifatte su 36b fatte, contro 31b
  su 63b oggi), e la tabella di un tentativo è al più H volte quella di oggi.
  H = 0 vuol dire N = `budget_max` (una sola catena fino al massimo).

Il budget della tabella N fa parte della definizione del lavoro: è nella riga
`LAVORO` e nell'`id`, e lo riceve il lavoratore (`--espansioni-tabella`).

I lemmi: con la politica `pn` il tentativo t+1 riceveva come lemmi i
certificati dei figli dei tentativi precedenti (C18). Dentro una catena il
lavoro deve restare lo stesso, quindi i lemmi restano quelli del primo lavoro
della catena; non si perde nulla, perché quei certificati vengono dall'archivio
della catena stessa, che la continuazione (o il lavoro da capo con il budget
più grande) ha comunque. Una catena nuova riceve i lemmi come prima.

## 5. Il protocollo e il gestore

### 5.1 Il lavoratore (`dama_solver servizio`)

Richieste nuove (campi separati da TAB, accanto a `lavoro` e `classifica`):

```
sessione <tag> <stdout> <stderr> <opzioni di risolvi>         come lavoro, ma si sospende alla fine del budget
continua <tag> <tag della sessione> <stdout> <stderr> <opzioni>  la sessione prosegue con queste opzioni
abbandona <tag della sessione>                                  la sessione sospesa si uccide
```

Risposte nuove:

```
sospeso <tag> <codice> <utente s> <sistema s> <RSS max KiB> <s> <fault minori> <maggiori> <fork s>
        <memoria KiB> <espansioni> <lunghezza del cammino> <in chiusura 0|1> <pendenti>
rifiutato <tag> <motivo>      la continuazione non è avvenuta: il chiamante esegue il lavoro da capo
chiusa <tag> <codice>         una sessione sospesa è finita (abbandonata, morta)
```

`sospeso` vuol dire: il tentativo è finito, i suoi file sono completi (scritti
dal relatore, codice d'uscita del relatore), la sessione resta con il nome
`<tag>`. La memoria è `Pss_Anon` di `/proc/self/smaps_rollup` misurata alla
pausa (costo: una lettura del file).

Controlli prima di continuare (nella sessione): le opzioni nuove devono dare la
stessa `configurazione.txt` della sessione salvo data, riga di comando e righe
del budget (quindi stessa radice, obiettivo, modo, lemmi con la stessa
impronta, stessa tabella, stesse opzioni di ricerca), e un budget maggiore di
quello già speso. Altrimenti `rifiutato` e la sessione esce. Una riga della
sessione fuori protocollo: il servizio la uccide (`rifiutato <tag> protocollo`
se stava per continuare). Il canale è una `socketpair` per sessione; una
sessione muore con il servizio (`PR_SET_PDEATHSIG`), il relatore con la
sessione; a fine input il servizio uccide le sessioni sospese.

### 5.2 Il gestore (politica `pn`)

- `crea --continuazione si [--catena H]` (CONFIG versione 3). La politica
  decide come prima nodo, budget e divisioni (GESTORE_PER_IL_PILOTA §2); cambia
  solo come si scrive il lavoro: se l'ultimo tentativo del nodo (stesso modo)
  è finito `IGNOTO` e il budget nuovo sta nel suo N, il lavoro nuovo ha gli
  stessi lemmi e lo stesso N e nomina il lavoro che continua (campi 7 e 8 della
  riga `LAVORO`: `<N> <prec>`); altrimenti comincia una catena. La decisione
  dipende solo dallo stato logico (il registro), mai dalle sessioni vive.
- `esegui --esecutore servizio --sessioni S`: un lavoro con budget < N gira come
  `sessione`. Quando finisce sospeso, il gestore registra l'esito come sempre e
  tiene la sessione se un lavoro può continuarla. Quando lancia un lavoro con
  `prec` e la sessione di `prec` è viva, manda `continua`; altrimenti (persa,
  abbandonata, rifiutata) lo stesso lavoro da capo. Nulla di tutto ciò entra nel
  registro.
- **Quali sessioni tenere.** Si abbandonano subito quelle che nessun lavoro
  continuerà: il lavoro successivo del nodo è già deciso e non la continua; il
  nodo è deciso, diviso, esaurito o bloccato; la regola della politica
  sul nodo consumato porta a una divisione o a un budget oltre N. Poi al più S
  sessioni, e con `--memoria-gb G` la memoria dei lavori in corso (modello
  M(B) di LAVORATORE §6, con la tabella di N), delle verifiche (0,4 GB) e delle
  sessioni (misurata) resta sotto G: se un lavoro non ci sta, si abbandonano le
  sessioni meno promettenti prima di aspettare (mai quella che il lavoro sta per
  continuare). «Meno promettente»: prima le inutili, poi quelle il cui nodo
  viene più tardi nell'ordine in cui la discesa della politica sceglierebbe le
  foglie (`politica.ordine_foglie`), a parità la più grande.
- Un abbandono non cambia nulla del risultato: il lavoro che avrebbe continuato
  la sessione gira da capo e dà gli stessi file.

### 5.3 Perché determinismo e ripetibilità restano

1. Ogni riga `LAVORO` descrive un lavoro completo (nodo, obiettivo, modo,
   budget, lemmi, N): il suo risultato è una funzione deterministica di questi,
   con il lavoratore deterministico con budget in espansioni (3.11).
2. Eseguire quel lavoro da capo, oppure come continuazione di una sessione
   sospesa del lavoro precedente della catena, dà gli stessi file (§2, provato
   in §6). Lo stesso vale per il tentativo sospeso: i suoi file sono quelli
   del lavoro da capo con il suo budget.
3. Quindi l'insieme dei risultati, e con essi la macchina logica del gestore
   (GESTORE_PER_IL_PILOTA §4: lavori decisi, fatti, certificato della radice),
   non dipende da quali sessioni esistono, dai tempi, dagli abbandoni né dai
   crolli. Dopo un crollo le sessioni sono perse; il gestore che riparte
   esegue da capo i lavori non ancora finiti, con lo stesso risultato. Il
   registro basta a riprodurre ogni risultato.
4. Correttezza: nessun dato della sessione entra in un certificato senza
   passare dal verificatore; la continuazione produce gli stessi certificati
   del lavoro da capo, controllati come sempre. Una sessione che risponde male
   è trattata come un lavoratore che sbaglia (file non validi: `ERRORE`, come
   prima), o uccisa e sostituita dal lavoro da capo.

## 6. Prove

### 6.1 Lavoratore: continuare è come ricominciare (CTest `continuazione`)

`solver/tests/test_continuazione.py`. Per ogni **catena** (lavoro J, budget
B1 < B2 < … < Bk scelti a caso, budget della tabella N ≥ Bk): richiesta
`sessione` con B1; alla pausa la cartella del tentativo deve essere identica,
file per file, a quella di un lavoro da capo con B1 (stessa N); poi `continua`
con B2, e di nuovo il confronto con il lavoro da capo con B2; e così via. Una
catena che finisce prima del budget deve dare il lavoro da capo con quel
budget. Confronto: ogni file della cartella (certificato, certificati dei
figli, `figli.txt`, `esito.txt`, `indizio.txt`), `statistiche.txt` senza tempi
e memoria, `configurazione.txt` senza data e riga di comando. Ogni certificato
va a `dama_verify cert`. Insiemi:

- grafi astratti casuali ciclici (13–200 nodi, `ref/generatore.py`), budget
  minuscoli, tabelle da 8–4096 voci (sostituzioni continue), guardia 1–10 con
  0–64 espansioni forzate (pause dentro la chiusura), valutazione differita,
  INIZ casuale, TCA spento, ε = 1/4, entrambi i modi;
- posizioni reali senza database (`benchmark_posizioni.txt`,
  `benchmark_realistico_3.txt`), opzioni di riferimento, raccomandate, tabella
  piccola, guardia 1 con 64 espansioni forzate;
- con `DAMA_EGDB_DIR` le posizioni del database 2–8 in ablazione;
- con `DAMA_CONTINUA_ELENCO` e `DAMA_CONTINUA_DB`: le 84 posizioni dei candidati
  del mini-pilota (`manager/bench/candidati.txt`), entrambi gli obiettivi, con
  le opzioni raccomandate e il database 2–10 (sul cluster).

Copertura contata dalle righe `sospeso` (e richiesta dal test): pause dentro una
chiusura, con risultati condizionali pendenti, a profondità ≥ 10, catene risolte
dopo una continuazione, catene mai risolte. Poi il protocollo: continuazioni
incompatibili rifiutate (altro modo, altra N, altra opzione, budget non
maggiore), sessione inesistente, `abbandona`, sessione che muore da sospesa e
che risponde fuori protocollo (`DAMA_SOLVER_GUASTO_SESSIONE`), fine del
servizio con sessioni sospese (nessun processo resta), `lavoro` invariato.

### 6.2 Gestore (`manager/tests/test_continuazione.py` e la suite in un settimo modo)

Su grafi astratti e su una posizione reale i cui nodi chiedono più tentativi,
con `--continuazione si`, contro l'esecuzione con un processo per lavoro (nessuna
sessione): **stessi lavori decisi e stesso certificato della radice** con
sessioni attive (e continuazioni vere, contate dalla traccia), con
`--sessioni 0`, `--sessioni 1` (abbandoni per numero), `--memoria-gb` minuscola
(abbandoni per memoria), abbandoni casuali (`DAMA_GESTORE_PROVA_ABBANDONI`),
sessioni che muoiono da sospese o rispondono fuori protocollo, un solo
processo; poi uccisioni casuali del gestore e dei figli del servizio (lavori e
sessioni sospese), nessun processo rimasto; ogni `LAVORO` con un predecessore è
il predecessore con più budget; `--continuazione no` e `--catena 2` danno
l'esito dell'oracolo. In più tutta la suite (`grafi`, `reali`, `invarianti`,
`interruzioni`) gira con `DAMA_GESTORE_CREA="--politica pn --finestra 4
--continuazione si"` e `DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20"`:
fra l'altro fino a 100 esecuzioni con punti di crash armati e fino a 100 uccisioni del gestore
con sessioni vive, sempre lo stesso certificato della radice.

### 6.3 Esiti sul cluster

| Prova | Job | Esito |
|---|---|---|
| suite del gestore in sette modi (i sei di GESTORE_PER_IL_PILOTA §11 più `--continuazione si` / `--esecutore servizio --sessioni 20`), con `test_continuazione.py` | 36642 | 6/7 modi OK al primo giro; `test_continuazione.py` falliva per un difetto del test (scenario su un grafo che si chiude al primo tentativo: nessuna catena da provare), corretto e ripassato in locale e in 36649 |
| suite del risolutore | 36642 | non valida: l'albero di compilazione non conteneva `ref/` e `corpus/` (moduli Python dei test); ripetuta in 36649. `contatori_benchmark` (14/14 identici), `lavoratore`, `selftest` passati; `ablazione_A` con i conteggi ammessi (16/20, 13/20, 13/20, 229/229) |
| suite del risolutore con il codice finale (`ctest -j6`, 15 test) | 36649 | 13/15: `ablazione_A` con i conteggi ammessi (16/20, 13/20, 13/20, 229/229); `continuazione` con 366 tentativi e 130 continuazioni identici al lavoro da capo, 110 certificati `VALIDO`, 33 pause dentro una chiusura, 38 con risultati pendenti, ma i 168 lavori dell'elenco rifiutati dal lavoratore (errore d'uso: il test leggeva come FEN il nome della posizione di `candidati.txt`); corretto e ripetuto in 36651–36652. `contatori_benchmark` 14/14 identico, `lavoratore` OK |
| suite del gestore in sette modi, compreso `test_continuazione.py` | 36649 | 7/7 OK |
| CTest `continuazione` con l'elenco dei candidati e il 2–10 (tutti gli insiemi) | 36651, 36652 | OK: 484 catene (240 sui grafi, 64 su posizioni senza database, 12 con il 2–8 in ablazione, 168 lavori reali dei candidati con il 2–10), **645 tentativi e 273 continuazioni identici al lavoro da capo**, 404 pause (33 dentro una chiusura, 43 con risultati pendenti, 205 a profondità ≥ 10), 28 catene risolte dopo una continuazione, 128 mai risolte, 215 certificati `VALIDO`, protocollo e guasti OK (36651 senza `-V`, 36652 lo stesso con i conteggi) |

## 7. Misure

Job 36644 (gestore attuale e catene di fattore 4 e 0) e 36649 (fattore 2), stesso
nodo cpu05, solo i nostri processi (carico fino a 28–29 durante l2), database
2–10, 28 slot, `--esecutore servizio --istantanea 20000 --memoria-gb 180`,
politica `pn` con finestra 168 e `budget_max` 32·B0, lavoratore con
`--mib-tabella-max 4096` e le opzioni raccomandate (GESTORE_PER_IL_PILOTA §10,
LAVORATORE_PER_LAVORO §9). «attuale» è il gestore e il lavoratore di prima (il
lavoratore nuovo senza sessioni fa le stesse cose); «Hk» è `--continuazione si
--catena k` con `--sessioni 400`. Stesso sorgente del lavoratore in tutte le
corse; il binario di 36649 è stato ricompilato (cascadelake, lto, pgo: sha256
`cb6808f2…` invece di `db12a161…`, l'addestramento del pgo non è riproducibile
byte per byte), quindi H2 ha un'incertezza in più sulla velocità.

Definizioni. *Espansioni fatte*: quelle davvero eseguite; un lavoro continuato
conta solo il suo budget meno quello del tentativo che ha continuato. *Rifatte*:
per ogni lavoro eseguito da capo dopo un tentativo `IGNOTO` dello stesso nodo e
modo, le espansioni di quel tentativo (al più le sue): è il lavoro ripetuto.
Per il gestore attuale è la misura giusta della quota «60–80% in lavori
`IGNOTO`»: quella quota conta anche il lavoro dell'ultimo tentativo non risolto,
che non è ripetuto. *Utili*: fatte meno rifatte.

### 7.1 Gli obiettivi che si chiudono

| Obiettivo | Gestore | Tempo (s) | Lavori | Espansioni fatte | Rifatte | Continuati | Sessioni, massimo (n / GiB) | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| x1 | attuale | 28 | 73 | 82,0 M | 38,7 M (47%) | 0 | — | 7 |
| x1 | H2 | 19 | 63 | 46,5 M | 9,4 M (20%) | 11 | 9 / 1,0 | 7 |
| x1 | **H4** | **13** | 63 | **33,9 M** | **0** | 16 | 10 / 1,6 | 8 |
| x1 | H0 | 15 | 63 | 34,9 M | 0 | 16 | 11 / 8,7 | 17 |
| l1 | attuale | 10 | 49 | 24,9 M | 7,0 M (28%) | 0 | — | 4 |
| l1 | H2 | 8 | 49 | 18,1 M | 0 | 7 | 4 / 0,6 | 5 |
| l1 | H4 | 12 | 50 | 19,3 M | 0 | 8 | 4 / 0,9 | 7 |
| l1 | H0 | 13 | 51 | 19,7 M | 0 | 9 | 7 / 6,1 | 11 |
| l3 | attuale / H2 / H4 / H0 | 5 / 5 / 5 / 6 | 53 / 60 / 51 / 50 | 12,4 / 18,9 / 10,9 / 10,3 M | 0 | 0 | ≤ 4 / 0,5 | 3 / 5 / 6 / 13 |
| x2 | attuale / H2 / H4 / H0 | 6 / 6 / 6 / 7 | 47 / 49 / 49 / 47 | 25,4 / 27,3 / 25,5 / 26,6 M | 0 | 0–1 | ≤ 11 / 7,8 | 3 / 5 / 7 / 16 |
| s1, s2, m1–m4 | tutti | 2–3 | 7–32 | uguali o quasi (m1: 2,4 → 2,0–2,2 M) | ≤ 0,4 M | 0–6 | ≤ 12 / 1,6 | 1–2 |

Ogni certificato della radice `VALIDO` in una cartella con la sola chiusura,
potatura e ripartenza senza allarmi, in tutte le configurazioni. I certificati
della radice cambiano con le catene (i lavori sono altri: tabella diversa,
lemmi diversi) ma restano dello stesso ordine di grandezza (x1: 8,4 → 7,4 MB).

### 7.2 L'obiettivo difficile: l2, 15 minuti

| Gestore | Lavori finiti | Espansioni fatte | Rifatte | Utili | Slot liberi | Espansioni per s di CPU | Sessioni: massimo, media (n / GiB) | Abbandoni | Picco PSS (GiB) |
|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| attuale | 1 969 | 10,69 G | 4,89 G (46%) | 5,80 G | 13% | 498 000 | — | — | 41 |
| H2 | 2 159 | 9,36 G | 2,29 G (24%) | 7,07 G (+22%) | 9% | 424 000 | 145 / 72; 77 / 32 | 126 a fine corsa | 107 |
| **H4** | 2 519 | 8,95 G | **1,34 G (15%)** | **7,61 G (+31%)** | 8% | 397 000 | 224 / 133; 118 / 70 | 52 per memoria, 162 a fine corsa | 166 |
| H0 | 2 578 | 7,71 G | 0,46 G (6%) | 7,25 G (+25%) | 9% | 347 000 | 195 / 156; 118 / 98 | 286 per memoria, 134 a fine corsa | 163 |

Con H4, 1 152 lavori su 2 519 hanno continuato una sessione; 1 883 tentativi
sono finiti sospesi, 1 382 sessioni tenute (le altre subito inutili: il lavoro
successivo del nodo era una divisione o oltre N). Nessuna sessione persa.

Lettura:

- **Il lavoro rifatto scende come previsto** (§4): dal 46% al 15% con H = 4 e al
  6% con H = 0; la parte che resta con H = 2 e 4 è il primo tentativo di ogni
  catena nuova, più le sessioni abbandonate per memoria.
- **Ma ogni espansione costa di più**: 15% (H2), 20% (H4), 30% (H0) di
  espansioni in meno per secondo di CPU, e il tempo di sistema dei lavoratori
  raddoppia (1 432 → 2 826 s con H4). Le cause: (a) la tabella di un tentativo è
  dimensionata per la fine della catena, fino a H volte quella di oggi, e una
  tabella più grande è più lenta per espansione (più azzeramento, meno cache:
  LAVORATORE §3.3, ×1,3–1,9 fra 4 e 16 volte la dimensione); (b) ogni pausa
  costa un `fork` e le pagine copiate su scrittura dal relatore, e dopo la pausa
  la sessione ritrova le sue pagine protette (un fault per pagina alla prima
  scrittura). Con H = 0 (a) domina: ogni lavoro ha una tabella da 736 MiB.
- **Il bilancio è positivo in lavoro utile** (+22–31% su l2, metà della CPU su
  x1), non in espansioni grezze. H = 4 è il migliore compromesso misurato;
  H = 2 costa meno memoria (picco 107 GiB contro 166) e lascia più lavoro
  rifatto.
- **Memoria.** Una sessione sospesa tiene in media 0,6 GiB con H4 (la tabella
  toccata, l'archivio), 0,8 con H0. Con `--memoria-gb 180` il gestore ha tenuto
  fino a 224 sessioni (133 GiB) e ne ha abbandonate 52 per fare posto ai lavori;
  il picco PSS dell'albero del gestore (lavoratori, sessioni, verifiche) è
  arrivato a 166 GiB su 190. Senza `--memoria-gb` il nodo andrebbe in crisi.
- **l2 non si chiude** in 15 minuti con nessuna configurazione: il guadagno lì
  è misurato come lavoro utile, non come tempo di chiusura.
- Una corsa per configurazione: le differenze di qualche secondo sugli obiettivi
  piccoli sono nel rumore; quelle di x1 (28 → 13 s) e di l2 no.

## 9. Impostazioni raccomandate per il pilota

| Che cosa | Valore | Perché |
|---|---|---|
| continuazione | `crea --continuazione si --catena 4` | §7: lavoro rifatto dal 46% al 15%, +31% di lavoro utile su l2, x1 in metà tempo; con 4 la tabella di un tentativo è al più 4 volte quella di oggi |
| sessioni | `esegui --sessioni 400` | su l2 il massimo misurato è 224; il limite vero è la memoria |
| memoria | `esegui --memoria-gb 180` in un job da 190 GB (obbligatorio con le sessioni) | le sessioni tengono 0,6 GiB in media; il gestore abbandona le meno promettenti per far partire i lavori |
| esecutore | `--esecutore servizio` | le sessioni esistono solo nel servizio; con `processo` tutto gira da capo, con gli stessi risultati |
| il resto | come GESTORE_PER_IL_PILOTA §10 e LAVORATORE_PER_LAVORO §9 | invariato |

Con un nodo intero (4 job da 28 slot, 503 GiB) la memoria per job resta il
limite: 4 × `--memoria-gb 110` circa, cioè meno sessioni per job; da misurare
nel pilota con `stato` e la traccia (`sessioni`, `abbandono`).

## 10. Problemi aperti

- **Espansioni più lente** del 20% con H = 4 (§7.2). Rimedi possibili, non
  provati: separare il costo della tabella più grande da quello della pausa
  (una corsa con `--catena 4` e `--sessioni 0` lo misura: stessi lavori, nessuna
  pausa); pagine grandi per la tabella solo dalla prima continuazione
  (`MADV_COLLAPSE` all'atto della continuazione: non cambia i risultati);
  una regola di N che cresca meno del fattore 4 per i primi tentativi.
- **Costo della pausa**: ogni pausa paga il `fork` e la chiusura finale del
  relatore (fino al 10% del budget, come prima); la chiusura finale del
  relatore si ripete a ogni pausa della catena.
- **Memoria delle sessioni**: misurata alla pausa (`Pss_Anon`); quando una
  sessione continua, l'ammissione conta solo il modello M(B′) del lavoro (con la
  tabella di N), non la memoria già misurata della sessione, che dentro M(B′)
  dovrebbe stare ma non è controllato. Un modello migliore della memoria di una sessione
  (tabella toccata ≈ tutta la tabella di N) permetterebbe di decidere prima.
- **Scelta delle sessioni da abbandonare**: l'ordine delle foglie della politica
  è un'euristica; non è misurato quanto lavoro si perde con un ordine diverso.
- **Una sola corsa** per configurazione su l2; le misure vanno ripetute nel
  pilota, anche su obiettivi più lunghi di 15 minuti (dove le catene lunghe e le
  sessioni pesano di più).
- **Lemmi**: dentro una catena il lavoro non riceve i certificati dei figli dei
  tentativi precedenti (sono già nel suo archivio), ma nemmeno quelli di altri
  lavori arrivati nel frattempo; con `--catena 4` le catene sono corte e le
  catene nuove li ricevono.
- **Sessione su disco**: valutata e non fatta (§8).

## 11. Come riprodurre

Dalla radice della copia di lavoro, con Git Bash, un job per volta:

```sh
git archive --format=tar -o manager/bench/cluster/continua_base.tar 9e41bec core egdb egdb_raw verify docs/REGOLE.md
W="/c/Program Files/Git/usr/bin/bash.exe"
D="manager solver core egdb egdb_raw verify ref corpus scripts docs"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 110 120 manager/bench/cluster/continua_01_test.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 115 190 manager/bench/cluster/continua_02_minipilota.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 90 190 manager/bench/cluster/continua_03_finale.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh continua 28 40 120 manager/bench/cluster/continua_04_elenco.sh $D
```

`continua_01_test.sh` costruisce i binari (`$BUILD/bin/c3-*`) e passa le due
suite; `continua_02_minipilota.sh` il mini-pilota (`CONFS="attuale cont4 cont0"`,
o `cont2`); `continua_03_finale.sh` le due cose con il codice finale e `cont2`;
`continua_04_elenco.sh` il test `continuazione` sui candidati con il 2–10. Le
tabelle di §7 vengono da
`CONFRONTO_CONTINUAZIONE=1 python3 -I -B manager/bench/confronto.py _cluster/continua/<job>/{base,grandi,l2}_*`
(colonne nuove di `bench/analizza.py`: espansioni fatte e rifatte, sessioni nel
tempo, abbandoni). In locale (WSL, al più 2 lavoratori):
`solver/tests/test_continuazione.py` con `DAMA_SOLVER_SCALA=0.15
DAMA_SOLVER_PROCESSI=1`, `manager/tests/test_continuazione.py`, e
`manager/tests/run_all.sh` con `DAMA_GESTORE_CREA="--politica pn --finestra 4
--continuazione si" DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20"`.

## 12. Che cosa è cambiato

| File | Che cosa |
|---|---|
| `solver/src/search.hpp`, `search.cpp` | `Config::espansioni_tabella`, `table_budget()`; `Suspender`; il punto di pausa in `budget_expansion`; `set_limits`, `continue_budget`, `shift_clock`; pagine grandi da N |
| `solver/src/closure.cpp` | contatore «dentro una chiusura» (solo diagnostica della pausa) |
| `solver/src/output.cpp`, `job.hpp` | `JobOptions::suspender`; CPU di base del relatore; `tempo_totale` dall'orologio spostato; riga `espansioni_tabella` |
| `solver/src/main.cpp` | `--espansioni-tabella`; richieste `sessione`, `continua`, `abbandona` del `servizio`, `SessionSuspender` (relatore, controllo della compatibilità, guasti di prova) |
| `solver/tests/test_continuazione.py`, `solver/CMakeLists.txt` | test `continuazione` |
| `manager/gestore/config.py` | CONFIG versione 3: `continuazione`, `catena` |
| `manager/gestore/principale.py` | campi 7–8 di `LAVORO` (N, lavoro continuato), N nell'`id` e nell'istantanea, `--espansioni-tabella` ai lavori, modello di memoria con N, opzioni `crea --continuazione --catena`, `esegui --sessioni` |
| `manager/gestore/continuo.py` | catene nella decisione del lavoro; sessioni tenute, continuate, abbandonate; ammissione per memoria con le sessioni; eventi di traccia |
| `manager/gestore/esecutore.py` | `Sessione`, richieste `sessione`/`continua`/`abbandona`, rilancio da capo dopo un rifiuto |
| `manager/gestore/politica.py` | `ordine_foglie` (stessa discesa di `seleziona`) |
| `manager/tests/test_continuazione.py`, `run_all.sh` | test nuovo, nella lista predefinita |
| `manager/bench/analizza.py`, `confronto.py`, `cluster/continua_0*.sh` | espansioni fatte e rifatte, sessioni; job del cluster |
| `docs/RISOLUTORE.md` | chiarimenti L1–L4 in fondo a §2, C24–C26 in fondo a §11 |
| `solver/README.md`, `manager/README.md` | sezioni nuove |

## 8. Una sessione su disco? Valutazione

Quando una sessione non può restare in memoria, si potrebbe salvarne una parte
su disco (per esempio le voci della tabella con molto lavoro sotto e l'archivio)
e farla ricaricare dal tentativo successivo. Valutazione:

- **Riproducibilità.** Il tentativo che parte da una tabella calda non è più il
  lavoro da capo: il suo risultato è una funzione deterministica di (lavoro, file
  di sessione), e il file di sessione è a sua volta funzione del tentativo che
  l'ha scritto, cioè del suo momento di arresto. Il registro dovrebbe nominare il
  file con la sua impronta (come i lemmi, C18) e il file dovrebbe diventare
  durevole prima della riga `LAVORO` che lo cita: decine o centinaia di MB per
  lavoro (la tabella a 10^7 espansioni è di 240 MiB, l'archivio fino a 0,5 GB),
  contro i ~20 KB di oggi (GESTORE_PER_IL_PILOTA §5.3). Una sessione persa
  diventerebbe un errore del registro, non più un semplice lavoro da rifare.
- **Beneficio.** Solo i nodi la cui sessione non si può tenere in memoria; con
  le catene di fattore 4 il lavoro rifatto è già un ottavo circa nel caso
  peggiore (§4), e la memoria delle sessioni misurata (§7) sta nel limite del
  nodo con il numero di sessioni che serve.
- **Correttezza.** Le voci della tabella sono stime, l'archivio è non fidato:
  nulla di nuovo per il verificatore, ma un file alterato sarebbe un modo nuovo
  di far fare al lavoratore un lavoro diverso.

Conclusione: non implementata. Il divario che dovrebbe chiudere (sessioni
abbandonate per memoria) è piccolo nelle misure di §7, e il costo per il
registro, il disco e la ripresa è grande.
