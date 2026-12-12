# La riserva di core condivisa

18 novembre 2026. Ramo `sol/alternative`, base `8f0f39d`. Lavoro iniziato da Sol
(`docs/ALTERNATIVE_DI_X.md`, sezioni «Tetto elastico» e «Misura del pool»), preso in
consegna e rivisto qui. Etichetta del cluster `gestore7`.

## In breve

- **Che cosa c'è.** `dama_gestore esegui --tetto FILE` legge in corsa quanti lavoratori
  e quanta memoria può usare; scrive `FILE.domanda` con il riscontro e la propria domanda.
  Solo `politica pn` con `sequenza fissa`. È una scelta fisica: lavori decisi, verdetti e
  certificati non cambiano (prove locali e 37081: stessa lista dei lavori e stesso
  certificato in serie e in riserva).
- **Revisione.** Due difetti veri, corretti (sezione 2). Sotto tetto un gestore poteva
  fermarsi per sempre quando le sessioni in pausa riempivano la memoria concessa e non
  c'era più nulla in volo. Inoltre la testa della sequenza poteva aspettare memoria mentre
  l'anticipo prendeva gli slot. A questi si aggiungono due ritocchi minori.
- **Misure.** La prima politica (37081) è **peggiore della serie**: 2 chiusure su 3,
  10 095 core-secondi assegnati per chiusura contro 3 044, 66% di CPU ferma contro il 44%.
  Con la testa servita per prima (37084) chiude 3 su 3 con la stessa CPU della serie
  (+4–8%). Resta però peggiore: +36–82% di core-secondi assegnati per chiusura, 59–64% di
  CPU ferma contro il 44%.
- **Perché perde (tracce di 37081 e 37084).** Il driver concede a ogni bersaglio solo i core
  per il lavoro **deciso**, in media 11–13 su 28, e lascia fermi gli altri. Ma in serie il
  motore del parallelismo è l'anticipo: copre il 64–76% dei lavori decisi prima della
  decisione, e se ne butta poco.
- **Con la testa corretta e gli avanzi al bersaglio più vecchio (37092)** la CPU ferma scende
  sotto la serie (37,5–41% contro il 44%). La riserva costa però ancora +11–14% di
  core-secondi assegnati e +17–27% di CPU per chiusura: l'anticipo in più è in buona parte
  buttato (3.3).
- **Raccomandazione: riserva spenta** (CONFIG della campagna `tetto 0`).

## 1. Disegno

### 1.1 Il file di tetto (scritto da chi guida il nodo)

```text
TETTO 1
processi 7
memoria_gb 38
```

Esattamente tre righe ASCII, al più 1024 byte, file regolare. `processi` 1–28,
`memoria_gb` in (0, 160]. Il gestore lo rilegge nel ciclo fisico, al più ogni 0,2 s.
Il primo deve essere valido (altrimenti uscita 2, **prima** di aprire lo stato: nessuna
riga `AVVIO` nel registro). In corsa, un file assente o malformato lascia valido l'ultimo
letto. Il file prevale su `--processi` e `--memoria-gb`. CONFIG non cambia: finestra,
sequenza e parametri di ricerca restano quelli della creazione.

### 1.2 Il file della domanda (scritto dal gestore)

`FILE.domanda`, rinominato in modo atomico ogni 0,5 s e subito dopo un tetto nuovo:

```text
DOMANDA 1
pid 123
istante_ns 123456789
processi 7
memoria_gb 38.0
occupati 6
domanda 10
riservata_gb 24.0
prossima_gb 28.0
```

`processi` e `memoria_gb` sono il tetto **applicato** (il riscontro). `occupati` conta
lavoratori, anticipi e controlli in corso. `domanda` conta i lavori decisi attivi o
pronti e i controlli da fare o in corso (non gli anticipi). `riservata_gb` è la memoria
che il gestore tiene (lavori, sessioni in pausa, il proprio albero di processi);
`prossima_gb` la stima dopo la prossima ammissione utile.

### 1.3 Che cosa fa il gestore

- Il tetto vale per le **nuove** ammissioni. Lavoratori e controlli già partiti
  finiscono; nessun lavoro viene ucciso quando il tetto scende.
- Con un tetto, in ogni passo fisico partono prima i controlli, poi la **testa** della
  sequenza logica se è pronta, poi gli altri lavori decisi, e solo negli slot rimasti
  l'anticipo (senza tetto l'ordine resta quello di prima, identico a `8f0f39d`).
- Memoria: il modello del gestore più il suo albero di processi misurato; non la misura
  del cgroup, che sul nodo può comprendere più gestori. Un tetto che scende **non**
  butta da solo le sessioni in pausa. Se un lavoro **deciso** non entra: senza catene
  aperte in corso libera le sessioni meno promettenti come fa senza tetto; con niente in
  volo parte comunque (correzione di questa revisione). L'anticipo resta sempre dentro
  il tetto.

### 1.4 Che cosa deve fare chi guida il nodo

- Controllare `pid` della domanda contro il processo che ha lanciato.
- Prima di dare a un altro bersaglio un core tolto, aspettare il riscontro (`processi`
  della domanda uguale a quello scritto) **e** che `occupati` sia sceso: conta come
  tenuto il massimo fra tetto scritto, tetto applicato e `occupati`. Lo stesso per la
  memoria con `riservata_gb`.
- Una sola scrittura in attesa per bersaglio. Il campione può restare fermo mentre il
  gestore compone o controlla la radice: la concessione resta finché il gestore torna a
  rispondere o esce.

Il driver di prova `manager/bench/gestore7_elastico.py` fa tutto questo; la sua
ripartizione (`ripartisci`) dà a ciascun bersaglio almeno 2 core, poi uno alla volta al
meno servito finché copre la sua `domanda`. Gli avanzati restano fermi (`--avanzo
fermi`, 37081 e 37084) o vanno al bersaglio più vecchio ancora in corsa (`--avanzo
vecchio`, prossima misura).

## 2. Revisione

| | Difetto | Riproduttore | Correzione |
|---|---|---|---|
| 1 | Sotto tetto le sessioni in pausa non si liberano mai per la memoria. Se riempiono la memoria concessa, i lavori in volo finiscono (e diventano sessioni a loro volta), poi nulla parte più: il gestore aspetta per sempre, a meno che il driver alzi la memoria. Il driver della campagna (`ripartisci` di `libcampagna/tetto.py`) dà memoria proporzionale ai core e non legge la domanda: lo avrebbe incontrato. Lo stesso per i controlli dei certificati. | `test_tetto.py`: `test_niente_in_volo_non_blocca_per_sempre`, `test_verifica_con_niente_in_volo` (falliti prima, verdi dopo) | `continuo.py`, `memoria_libera_per` e `passo_fisico`: per un lavoro deciso che non entra, sessioni liberate come senza tetto (non con catene aperte e lavoro in volo); con niente in volo il lavoro deciso o il controllo parte comunque, come senza tetto. La prova viva di Sol ora vede partire la testa anche con 0,01 GB e la domanda successiva in attesa. |
| 2 | Il rifiuto di `--tetto` con `sequenza libera` o con file iniziale non valido avveniva dopo `avvia()`, cioè dopo aver scritto `AVVIO` nel registro. | lettura del codice | Controlli spostati in `main`, prima di aprire lo stato (restano anche in `esegui`). |
| 3 | Il driver lasciava fermi i core non chiesti per lavoro deciso (sezione 3). | tracce di 37081 | Fasi `V` del driver (`--fasi`), `manager/bench/cluster/gestore7_avanzo.sh`; prova `test_driver_avanzo_al_piu_vecchio`. Non è il comportamento di 37084. |
| 4 | Sotto tetto la testa della sequenza poteva restare ferma per memoria mentre l'anticipo occupava gli slot che si liberavano. L'anticipo continua sessioni già pagate; la testa apre una catena nuova, e le sessioni non si liberano finché c'è anticipo in volo. In 37084 la testa ha aspettato fino a 85 s senza nessun lavoro deciso in corso. | tracce di 37084 (`gestore7_testa.py`); `test_testa_libera_sessioni_anche_con_catene`, `test_niente_anticipo_mentre_la_testa_aspetta_memoria` | `continuo.py`: per la testa le sessioni meno promettenti si liberano anche con catene aperte in volo, e finché la testa aspetta memoria non parte anticipo nuovo. Solo con `--tetto`. |

Controllati e trovati corretti: determinismo (il tetto cambia solo `self.processi`,
`self.memoria_gb` e l'ordine fisico; nessuna decisione logica li legge); lettura del file
(intestazione, numero di righe, intervalli, `nan`/`inf`, byte non ASCII, file non
regolare, file sparito); ripresa dopo SIGKILL sotto tetto basso con servizio e anticipo
(stessa lista e certificato della corsa a 2 processi, `VALIDO`); memoria con limite che
cambia (il valore nuovo vale dalla prossima ammissione; `memoria.py` legge solo il
cgroup, che sotto tetto non si usa); CONFIG 1–8 si leggono come prima; senza `--tetto`
il ciclo fisico è quello di `8f0f39d`. Confronto locale con `git archive 8f0f39d manager`
sulla posizione `B:WK14,22:B5,9` senza database: CONFIG 1 (onde, 1019 lavori), CONFIG 4
(resoconto leggero, servizio, anticipo, sessioni a costo), CONFIG 8 a 2 processi e a 3
processi con servizio: CONFIG byte per byte, lista dei lavori e tutti i certificati
identici.

## 3. Misure

### 3.1 Prima politica (37081)

cpu02, 28 core, 190 GB, nodo vuoto, carico iniziale 0,04. Tre uscite già chiuse in 37061:
GNB_19_20_033, GNB_19_20_090, SAB_19_20_096 (B0 = 10⁶, R = 2, D = 2, SL). B: una alla
volta con 28 lavoratori. E: tutte insieme, partenza a 7 core ciascuna, poi tetti dalla
domanda. Ordine B1–E1–E2–B2, limite 12 minuti per fase. CPU da `wait4` (gestore e
figli). «Core-s assegnati» = 28 × parete del lotto: quello che il lotto costa al nodo.

| Fase | Chiusure | Parete s | CPU s / chiusura | Core-s assegnati / chiusura | CPU ferma | Anticipo scartato M |
|---|---:|---:|---:|---:|---:|---:|
| B1 | 3/3 | 326 | 1 713 | 3 044 | 43,7% | 382 |
| E1 | 2/3 | 721 | 3 414 | 10 095 | 66,2% | 2 733 |
| E2 | 2/3 | 721 | 3 398 | 10 095 | 66,3% | 2 708 |
| B2 | 3/3 | 328 | 1 713 | 3 058 | 44,0% | 391 |

Le chiusure di E hanno la stessa lista dei lavori e lo stesso certificato di B.

Dalle tracce (`manager/bench/gestore7_attese.py`: attesa = dalla decisione al lancio):

| Bersaglio | | lavori decisi | coperti dall'anticipo | attesa totale s | attesa max s | testa ferma max s | core medi |
|---|---|---:|---:|---:|---:|---:|---:|
| GNB_19_20_090 | B1 | 246 | 158 | 575 | 41 | 2 | 19,3 |
| | E1 | 246 | 144 | 4 105 | 329 | 57 | 7,1 |
| SAB_19_20_096 | B1 | 212 | 149 | 221 | 43 | 8 | 16,4 |
| | E1 (aperto) | 135 | 68 | 4 406 | 587 | 165 | 5,4 |

Lettura. Nei primi 40 s i due bersagli grandi chiedono 36–57 lavori decisi e si
dividono i 28 core. Poi la loro domanda decisa scende a 2–8 (la sequenza fissa decide al
ritmo dei consumi) e il driver abbassa i tetti di conseguenza: per centinaia di secondi
GNB_19_20_090 e SAB_19_20_096 girano a 2–8 core mentre 15–20 core restano fermi. In serie
gli stessi bersagli usano in media 16–19 core, quasi tutti per l'anticipo, che arriva
prima della decisione per il 64–70% dei lavori e si butta poco (123 M su 1 073 M per
GNB_19_20_090). Con la prima politica, poi, l'anticipo passava davanti alla testa: un
lavoro da 10⁶ in testa ha aspettato 165 s.

**Che cosa fa il tetto all'anticipo.** L'attesa era che con meno lavoratori se ne buttasse
meno. Qui è l'opposto: in E l'anticipo scartato sale da 0,4 a 2,7 G. Su GNB_19_20_090,
chiuso con la stessa lista, da 123 a 617 M; su SAB_19_20_096 2,1 G, in parte lavoro in
volo all'arresto a 721 s. Nella prima politica l'anticipo aveva la precedenza: occupava
gli slot pochi mentre la sequenza logica andava altrove. Il conto per la seconda politica
lo dà 37084.

### 3.2 Testa servita per prima (37084)

Stessa alternanza, cpu04 (all'avvio c'era un altro lavoro da 28 core su 112, carico 24,6:
tempi indicativi, alternanza B–E–E–B), driver con gli avanzi fermi, gestore con la testa e
i lavori decisi prima dell'anticipo.

Ipotesi dichiarata prima del risultato: le attese della testa scendono ai livelli della
serie (pochi secondi), ma la riserva **resta peggiore** della serie in core-secondi
assegnati per chiusura e in CPU ferma, perché i core avanzati restano fermi e l'anticipo,
che in serie fa la maggior parte del lavoro, non ha più slot.

| Fase | Chiusure | Parete s | CPU s / chiusura | Core-s assegnati / chiusura | CPU ferma | Anticipo scartato M | Core concessi in media |
|---|---:|---:|---:|---:|---:|---:|---:|
| B1 | 3/3 | 395 | 2 073 | 3 683 | 43,7% | 373 | 28 |
| E1 | 3/3 | 535 | 2 059 | 4 997 | 58,8% | 674 | 12,8 |
| E2 | 3/3 | 664 | 2 218 | 6 193 | 64,2% | 932 | 10,9 |
| B2 | 3/3 | 365 | 1 894 | 3 403 | 44,4% | 388 | 28 |

Stessa lista dei lavori e stesso certificato in tutte le dodici chiusure, `VALIDO`.

Lettura. Rispetto a 37081 la riserva ora chiude tutto e spende la stessa CPU della serie
(+4–8%). Costa però il 36–82% in più di core-secondi assegnati e lascia ferma il 59–64%
della CPU. La causa principale è confermata: in media il driver concede solo 11–13 core
su 28, e quelli concessi sono usati quasi tutti (CPU media 10,0–11,5). La parte confermata
dell'ipotesi è questa. L'altra parte no: la testa aspetta ancora fino a 85 s (somma
164–230 s per bersaglio, contro 6–30 s in serie). Dalla traccia (`manager/bench/gestore7_testa.py`): durante
quelle attese non gira nessun lavoro deciso, gli slot che si liberano vanno all'anticipo e
la testa non parte. Il motivo è la memoria. La testa apre una catena nuova e il modello le
addebita la memoria del budget massimo. Le sessioni in pausa occupano il resto, e sotto
tetto non si liberavano finché qualcosa era in volo. L'anticipo invece continua una
sessione già pagata e quindi entra. Corretto (difetto 4 della sezione 2).

### 3.3 Testa corretta e avanzi al più vecchio (37092)

`manager/bench/cluster/gestore7_avanzo.sh`, fasi B1–F1–V1–V2–F2–B2 nello stesso lavoro.
F: come E di 37084 (avanzi fermi) con la correzione della testa. V: come F, ma i core che
nessuno chiede per lavoro deciso vanno al bersaglio più vecchio ancora in corsa.

Ipotesi dichiarate prima:
- F contro E di 37084: la testa ferma al più come in serie (massimo sotto 15 s), parete e
  core-secondi assegnati un po' sotto E. CPU ferma ancora sopra la serie, perché gli avanzi
  restano fermi.
- V contro B: 3 su 3, CPU per chiusura entro il 10% della serie, core concessi in media
  vicini a 28, parete del lotto e core-secondi assegnati per chiusura **sotto** la serie,
  CPU ferma sotto il 44%. Se invece l'anticipo scartato sale molto oltre la serie, la regola
  degli avanzi va cambiata (per esempio al bersaglio con più sessioni da continuare).

cpu02, nessun altro lavoro, carico iniziale 0,07.

| Fase | Chiusure | Parete s | CPU s / chiusura | Core-s assegnati / chiusura | CPU ferma | Anticipo scartato M | Core concessi in media | Testa ferma max s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B1 | 3/3 | 324 | 1 701 | 3 025 | 43,8% | 367 | 28 | 10 |
| F1 | 3/3 | 428 | 1 985 | 3 992 | 50,3% | 664 | 14,7 | 29 |
| V1 | 3/3 | 370 | 2 155 | 3 450 | 37,5% | 1 133 | 27,9 | 2,5 |
| V2 | 3/3 | 363 | 1 988 | 3 384 | 41,3% | 688 | 27,7 | 4,0 |
| F2 | 3/3 | 519 | 1 957 | 4 843 | 59,6% | 653 | 12,2 | 1,6 |
| B2 | 3/3 | 326 | 1 706 | 3 044 | 44,0% | 384 | 28 | 10 |

Stessa lista dei lavori e stesso certificato in tutte le diciotto chiusure, `VALIDO`.

Esito delle ipotesi.
- F: la correzione della testa funziona. Le attese massime scendono da 29–85 s (37084) a
  1–7 s, con un solo caso a 29 s, e la somma per bersaglio da 164–230 s a 1–41 s. Le altre
  previsioni sono confermate: con gli avanzi fermi la riserva resta peggiore della serie
  (CPU per chiusura +15–17%, core-secondi assegnati +32–59%).
- V: confermati solo i punti sui core concessi (quasi 28) e sulla CPU ferma (37,5–41,3%
  contro il 44%). Smentiti gli altri. CPU per chiusura +17–27% e core-secondi assegnati
  +11–14% rispetto alla serie, e la parete del lotto (363–370 s) resta sopra la serie
  (324–326 s). L'anticipo scartato sale (688–1 133 M contro 367–384) e le espansioni fisiche
  di SAB_19_20_096 crescono fino a +37%.

Perché anche V perde. Per ogni bersaglio i lavori decisi aspettano molto più che in serie:
2 611–4 043 s in tutto contro 217–577 s. Meno lavori decisi trovano già pronto l'anticipo
(106–127 contro 153–161). I core vanno in blocco al bersaglio più vecchio: gli altri due
restano con la sola domanda decisa e perdono il loro anticipo. Il più vecchio, invece,
anticipa più di quanto serva. La serie a 28 lascia ferma il 44% della CPU, ma quella CPU in
più che la riserva riempie è lavoro in buona parte buttato.

### 3.4 Che cosa può dire questa prova e che cosa no

Tre bersagli brevi, tutti avviati insieme: la coda della fase è l'ultimo bersaglio, che
negli ultimi secondi lascia comunque fermi molti core. Nella campagna i core avanzati
possono servire un bersaglio nuovo; qui no. Una riserva che vince su questo lotto vince a
maggior ragione con la coda; una che perde può ancora vincere con la coda solo se il
bersaglio nuovo usa i core meglio dell'anticipo, cosa che 37070 (17.1 di
`docs/CAMPAGNA.md`) suggerisce solo per i bersagli rapidi.

## 4. Allineamento con la campagna

Contratto: `campagna/libcampagna/tetto.py` del ramo `sol/campagna` (`2451205`).

| Punto | Campagna | Gestore | Che cosa cambiare in `campagna/` |
|---|---|---|---|
| Formato di `tetto.txt` | `TETTO 1`, `processi %d`, `memoria_gb %g`, scrittura atomica | identico; il gestore vuole **esattamente** tre righe (la `leggi` della campagna tollera righe in più) | niente; tenere tre righe |
| Intervalli | 1–28, (0, 160] | identici | niente |
| Primo file | scritto se manca, prima del lancio | obbligatorio e valido, altrimenti uscita 2 | niente |
| Configurazione | `tetto 1` con qualsiasi `crea2` | solo `politica pn`, `sequenza fissa` (CREA2 lo è) | rifiutare `tetto 1` se `crea2` non è pn con sequenza fissa |
| `--processi`, `--memoria-gb` | passati insieme a `--tetto` | ignorati: vale il file | niente (o non passarli) |
| Riscontro | assente | `tetto.txt.domanda` (`DOMANDA 1`, nove campi, pid) | leggerlo; non riassegnare un core tolto prima del riscontro e dello svuotamento (1.4) |
| Ripartizione | `ripartisci`: 7 a testa in ordine di avvio, il resto al più vecchio, memoria in proporzione; nessun bersaglio oltre 28 // 7 | il driver di prova usa la domanda e lascia fermi gli avanzi (F) o li dà al più vecchio (V) | nessuna delle due batte la serie (3.3); la regola «il resto al più vecchio» della campagna è vicina a V, che resta +11–14% in core-secondi assegnati: non accendere `tetto 1` con questa regola |
| Memoria | «il modello del gestore già sospende sessioni sotto il suo limite» | sotto tetto le sessioni si liberano solo quando un lavoro deciso non entra (e non con catene aperte e lavoro in volo); il gestore può superare il tetto di memoria di un lavoro se non ha nulla in volo; non legge il cgroup | contare come tenuta `max(memoria_gb, riservata_gb)` della domanda; tenere margine per `prossima_gb`; la guardia sulla memoria del nodo resta della campagna |
| Tetto che scende | «il tetto scende solo per i nuovi avvii» | identico: nessun lavoro ucciso | niente |
| Lettura | «a ogni ammissione» | a ogni passo fisico, al più ogni 0,2 s; ferma durante composizione e controllo della radice | niente |
| `gestore_finto.py` | legge righe 1–2 | — | aggiungere la scrittura di `tetto.txt.domanda` se la campagna la userà |

## 5. Configurazione raccomandata

**Senza riserva**: CONFIG della campagna `tetto 0`, gradini come in `docs/CAMPAGNA.md` 18.1.
Su tre misure (37081, 37084, 37092) e tre regole di ripartizione nessuna batte la serie in
core-secondi assegnati per chiusura. La migliore, V, resta a +11–14%. `--tetto` resta
disponibile e sicuro (non cambia lavori né certificati), con le due correzioni della
memoria. Da riprovare solo con una regola nuova e dichiarata, per esempio una che dia gli
avanzi in proporzione alle sessioni da continuare di ciascun bersaglio, oppure con una coda
vera di bersagli invece di un lotto di tre (3.4).

**Direzione scelta dall'utente.** Niente altre misure sulla riserva per ora. I core avanzati
andranno dentro il lavoro che fa da collo di bottiglia (ricerca parallela con tabella
condivisa), non nel lavoro anticipato. Resta qui, non lanciata, la proposta di una prova con
una coda vera: un lotto di 10–20 uscite del pilota, i core liberati dati a un'uscita nuova
della coda invece che all'anticipo. Si misura in core-secondi assegnati per uscita chiusa
contro le stesse uscite in serie a 28 e a 7 core.

## 6. Limiti

- La domanda non conta l'anticipo: un driver che segue solo la domanda affama il motore
  principale del parallelismo (3.1).
- Il tetto non toglie core a lavori già in volo: un anticipo lungo tiene il suo slot fino
  alla fine (fino a 256 B0 espansioni).
- Sotto tetto il gestore non legge il cgroup: la memoria vera del nodo la deve
  sorvegliare chi guida il nodo.
- Con niente in volo un lavoro deciso parte anche sopra il tetto di memoria (al più il
  suo modello): il driver lo vede in `riservata_gb`.

## 7. Riproduzione

```sh
# prove locali (WSL)
wsl -e bash -lc "nice -n 19 python3 -I -B manager/tests/test_tetto.py"
# misure (Git Bash, radice della copia di lavoro; lista privata manager/bench/_privati/gestore7_elastico.txt)
scripts/cluster/sol_ritira.sh gestore7 37081
scripts/cluster/sol_ritira.sh gestore7 37084
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 115 190 \
    manager/bench/cluster/gestore7_avanzo.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

Analisi (radice della copia di lavoro, WSL; `C=_cluster/gestore7/<id>`):

```sh
python3 manager/bench/gestore7_attese.py $C/*/*.traccia.gz   # attese dei decisi e della testa, anticipo
python3 manager/bench/gestore7_testa.py $C/E1/X.traccia.gz   # le attese più lunghe della testa: slot e lanci
python3 manager/bench/gestore7_concessi.py $C/E1            # core concessi in media contro CPU media
```
