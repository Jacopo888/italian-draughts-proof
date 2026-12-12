# Il motore della soluzione: diagnosi e interventi (passaggio «punta»)

Registro del 14 e 15 novembre 2026, copia `punta/motore`. Codice cambiato: `solver/` e
`manager/` (più questo documento e gli script dei lavori sul cluster con prefisso
`punta_`). Nessuna modifica a `docs/REGOLE.md`, `verify/`, `egdb_raw/`, `core/`,
`egdb/`, né allo script `scripts/cluster/sol_job.sh`. Misure e prove pesanti solo
sul cluster, con le etichette `punta` e `puntab`.

Questo documento è stato scritto mentre il lavoro procedeva: la sezione in fondo
(«Registro dei lavori sul cluster») elenca ogni lavoro con il suo numero, così
che ogni cifra qui sotto si possa ritrovare nei file riportati in
`_cluster/punta/<numero>/` e `_cluster/puntab/<numero>/`.

## In breve

**Che cosa si è trovato.**

1. `l2` non si chiudeva perché è una posizione **persa** per chi doveva dimostrare di non
   perdere, e il sistema spendeva l'85–92% delle espansioni a certificare la sconfitta
   senza l'aiuto del database. Ora la corsa si ferma in 5 secondi con la risposta «persa
   secondo gli indizi» (`--perdite indizio`).
2. Il costo della continuazione (i processi che riferivano a ogni pausa) era il 15–32%
   della CPU per espansione: tolto con il resoconto leggero (`--resoconto leggero`), a decisioni
   identiche.
3. Sui bersagli veri fino a 18 pezzi il gestore lascia fermi dal 28% al 97% dei 28 core,
   e fa da 5 a 15 volte le espansioni di un lavoro solo; **un core solo chiude gli stessi
   bersagli nello stesso tempo dei 28**. A 20–22 pezzi invece i core sono tutti occupati
   e il limite è il lavoro totale: due bersagli non chiusi in 20–25 minuti dopo 14–21
   miliardi di espansioni.
4. Fino al 43% delle espansioni è lavoro rifatto (catene che ripartono da capo,
   sessioni abbandonate per memoria).

**Che cosa è stato cambiato** (tutto verificato dalla rete dei test, lavoro 36715, verde):
resoconto leggero; arresto sulle radici perse secondo gli indizi; divisione solo quando
serve con lavori più grandi (`--dividi utile`, budget massimo 256 B0); guida della
ricerca per numero di pezzi (`--lab-pezzi`); eredità degli archivi (costruita, guadagno
piccolo, lasciata spenta); il controllo instabile `uccisioni_lavoratori` reso esatto.

**Quanto vale** (lavoro 36719, nodo senza altri lavori, base contro configurazione
finale):

- mini-pilota: 38 → 33 secondi, CPU −27%; `l2` da «non chiuso dopo ore» a 5 secondi;
- scala da 16 a 22 pezzi: **sette bersagli su dieci da 1,4 a più di 2,3 volte più
  veloci** (due prima non si chiudevano), **uno più lento (0,65)**, due non chiusi né
  prima né dopo; media geometrica 1,5 volte;
- con una catena sola per nodo (`--catena 0`, misurata a parte su tre bersagli) un altro
  1,3–1,46 fino a 18 pezzi, al prezzo di molta memoria; a 20 pezzi nulla (non
  raccomandata).

**Che cosa non è stato ottenuto.** La soglia dei pezzi non si è spostata: 18 pezzi in
minuti, 20–22 no. Il parallelismo sui bersagli stretti resta quello di prima (cioè
quasi nullo). Diverse cose provate non hanno dato guadagno (sezione 8).

**I prossimi fattori**, in ordine (sezione 9): non rifare il lavoro (1,3–1,8 volte: è
lo spreco misurato); ricerca parallela dentro un lavoro (i core oggi fermi sui bersagli stretti:
una riscrittura); stime del costo di prova imparate dai lavori risolti; i finali non
coperti dal database.

## 1. Diagnosi

### 1.1 Perché `l2` non si chiudeva: è una posizione persa, e il sistema provava a certificarla

`l2` è la posizione `W:W19,25,26,30,31,32:B3,4,7,8,9,10,24` con obiettivo «il
Bianco non perde». Il Bianco ha sei pedine contro sette, e la pedina nera in 24
è a due passi dalla promozione. **Il Bianco, con ogni probabilità, perde**: lo
dice il database dei finali (le sue etichette di sconfitta) attraverso la
ricerca stessa.

Le prove (lavoro 36693, nodo cpu05 libero):

- un **solo lavoratore**, dalla radice, in modo `indizi`, con le opzioni
  raccomandate, risponde `PERDE_INDIZIO` in **8 secondi** (un core); con
  l'obiettivo opposto («il Nero non perde») risponde `NON_PERDE` con certificato
  in 2,4 secondi;
- nelle corse del gestore già registrate, quasi tutto il lavoro era in modo
  `certo`, cioè speso a **certificare una sconfitta**:

| Corsa di `l2` (15 minuti) | Espansioni in modo `indizi` | Espansioni in modo `certo` | Quota `certo` |
|---|---:|---:|---:|
| 28 lavoratori, catene di fattore 4 (lavoro 36644) | 1,99 miliardi | 11,70 miliardi | 85% |
| 16 lavoratori, ultimo candidato della revisione precedente (lavoro 36687) | 0,59 miliardi | 6,89 miliardi | 92% |

Che cosa succedeva, in parole semplici. Il gestore esplora le nove mosse del
Bianco; per ciascuna trova in pochi secondi una risposta del Nero che porta a
posizioni «perse secondo il database» (in tutto servono circa 4·10^7 espansioni,
meno dell'1% della corsa). A quel punto la radice **non si può più dimostrare
«non perde»**. Il gestore, come da progetto, passa allora a dimostrare il
contrario, cioè a produrre un certificato di `PERDE`. Ma un certificato di
`PERDE` non può appoggiarsi al database (le sue etichette di sconfitta non sono
certificate: DESIGN 2.2): deve scendere fino a posizioni in cui il Bianco non ha
più mosse, contro **ogni** difesa del Bianco, attraversando da solo tutti i
finali fino all'ultimo pezzo. È un problema di un altro ordine di grandezza
rispetto alle dimostrazioni di «non perde», che si fermano al database.

Conseguenze:

- `l2` non misura il lavoro che serve alla soluzione. Nello scenario di patta
  (DESIGN 1 e 2.3) la dimostrazione finale è fatta solo di certificati di «non
  perde»; le posizioni perse per chi deve dimostrare sono soltanto *indizi* che
  dicono «non passare di qui», e non vanno mai certificate. L'unico caso in cui
  servirebbero certificati di sconfitta è che la posizione iniziale stessa
  risulti persa per un colore, e lì serve un altro strumento (un database con le
  sconfitte certificate), non altra ricerca in modo `certo`.
- Il 46% → 15% di «lavoro rifatto», le 185 sessioni sospese, i 54–133 GiB e i
  130 abbandoni per memoria misurati su `l2` descrivono questo regime anomalo
  (migliaia di tentativi che non si chiudono mai), non una campagna normale.
- Lo stesso comportamento si avrebbe nella campagna vera se, per un errore
  qualsiasi, la radice risultasse «indimostrabile secondo gli indizi»: il
  gestore brucerebbe in silenzio tutto il tempo macchina. Va fermato e
  segnalato (intervento 2.1).

### 1.2 Dove comincia davvero la difficoltà: la scala da 12 a 24 pezzi

Per avere bersagli veri ho costruito una **scala**: sei posizioni equilibrate
per ogni gradino da 12 a 24 pezzi, prese da partite plausibili (comando
`campiona-gioco` del risolutore, semi fissi), ciascuna con i due obiettivi: 84
lavori (`solver/tests/scala_posizioni.txt`). Un solo lavoratore per lavoro,
opzioni raccomandate, 10^8 espansioni, tabella da 4 GiB, database 2–10 (lavoro
36693, 26 processi in parallelo sul nodo libero; circa 170–200 secondi per
lavoro che esaurisce il budget, cioè circa 0,55 milioni di espansioni al secondo
per core).

| Pezzi | Lavori | `NON_PERDE` (certificato valido) | `PERDE_INDIZIO` | Non risolti a 10^8 | Mediana delle espansioni dei risolti |
|---:|---:|---:|---:|---:|---:|
| 12 | 12 | 10 | 2 | 0 | 15 mila |
| 14 | 12 | 8 | 2 | 2 | 1,8 milioni |
| 16 | 12 | 6 | 2 | 4 | 2,1 milioni |
| 18 | 12 | 8 | 2 | 2 | 19 milioni |
| 20 | 12 | 2 | 1 | 9 | 12 milioni |
| 22 | 12 | 3 | 1 | 8 | 45 milioni |
| 24 | 12 | 0 | 0 | 12 | — |

Tutti i 37 certificati sono `VALIDO` per `dama_verify`. Che cosa si legge:

- **Fino a 18 pezzi un solo lavoro da 10^8 espansioni risolve 10 posizioni su
  12**; il gradino si rompe **fra 18 e 20 pezzi** (3 su 12, poi 4 su 12, poi
  nessuna a 24).
- Il costo cresce di circa dieci volte ogni due pezzi (15 mila → 2 milioni → 20
  milioni → oltre 10^8). È una stima grossolana, su pochi casi e con molti dati
  «censurati» (i non risolti), ma dà l'ordine di grandezza: una posizione a 24
  pezzi presa da una partita sta, per un lavoratore solo, fra 10^10 e 10^12
  espansioni.
- Nei lavori non risolti a 20–24 pezzi la ricerca resta **larga e poco
  profonda** (profondità massima 41–67 semimosse dopo 10^8 espansioni): non si
  perde in discese, non riempie l'archivio; semplicemente l'albero da coprire è
  enorme e le stime iniziali (mobilità, materiale, prese forzate e database) lo
  ordinano poco quando il materiale è pari e il database è lontano.
- I vecchi bersagli «grandi» del mini-pilota (`l1`, `l3`, `x1`, `x2`) si
  chiudono in 6–14 secondi con 10–34 milioni di espansioni (lavoro 36693): sono
  **troppo facili** per misurare il gestore. Un lavoratore solo li chiuderebbe
  in meno di un minuto.

Da qui il banco nuovo per il gestore (`manager/bench/minipilota_scala.txt`):
i lavori della scala che un lavoratore solo **non** risolve con 10^8
espansioni, da 14 a 24 pezzi.

## 2. Interventi

### 2.1 Una radice persa secondo gli indizi ferma la corsa (`crea --perdite indizio`)

**Che cosa cambia.** Opzione nuova di `dama_gestore crea`, registrata in CONFIG
(versione 4, scritta solo se una delle due opzioni nuove non è al valore di
sempre): `--perdite certifica` (il comportamento di prima, valore predefinito) o
`--perdite indizio`. Con `indizio`, appena lo stato logico del gestore dice che
la radice non si può più dimostrare «non perde» anche se tutti i nodi ancora
aperti e lavorabili risultassero buoni, la corsa finisce:

- con esito `PERDE_INDIZIO` (nuovo esito di `rapporto.txt`, codice d'uscita 4
  come `IGNOTO`) se a impedirlo sono gli indizi e le sconfitte già certificate:
  la radice sta nel «minimo punto fisso delle sconfitte» calcolato contando come
  persi i nodi indizio (foglie del database etichettate perse, lavori finiti
  `PERDE_INDIZIO`) oltre a quelli già certificati `PERDE`;
- con esito `IGNOTO` se di mezzo ci sono solo nodi bloccati o esauriti.

Nessun lavoro in modo `certo` viene più lanciato. Il rapporto elenca come prima
i nodi aperti con la loro situazione (`indizio`, `lavoro`, …), cioè la traccia
di perché la radice è data per persa.

**Dove.** `manager/gestore/config.py` (campo `perdite`), `superiore.py`
(`punto_fisso_indizi`), `continuo.py` (`radice_senza_prova`, chiamata in
`avanza` subito dopo il tentativo di chiudere la radice; la scelta di ripiego
dei nodi non prende più un nodo indizio), `principale.py` (lo stesso nel gestore
a onde, dentro `pianifica`: è la regola C9 con un altro esito).

**Perché è corretto.**

- *Nulla di nuovo entra in un certificato.* `PERDE_INDIZIO` non è un fatto: non
  produce righe `FATTO`, non compone niente, e il verificatore non viene
  interpellato. È, per il gestore, quello che `PERDE_INDIZIO` è già per un
  lavoro: una guida.
- *Finché la radice si può dimostrare, la corsa è identica a prima.* La
  condizione di arresto è una funzione dello stato logico; quando è falsa, la
  politica decide esattamente come con `--perdite certifica` (con la politica
  `pn`: i nodi indizio hanno numero di prova infinito e non vengono scelti
  finché la radice ha numero di prova finito; con le onde: è la regola C9). Il
  test lo controlla: su ogni grafo in cui la radice è dimostrabile, **stessi
  lavori decisi e stesso certificato della radice** con e senza l'opzione.
- *Determinismo e ripartenza.* L'arresto dipende solo dai risultati consumati
  (lo stato logico della sequenza fissa, o lo stato a fine onda): non dai
  tempi, non dal numero di processi. Un gestore che riparte su una cartella
  finita in questo modo rilegge il registro, ritrova la stessa condizione e
  finisce subito con lo stesso esito, senza lanciare i lavori rimasti decisi e
  non consumati (provato: seconda esecuzione, un processo contro due).
- *Che cosa si perde.* La possibilità di chiudere la radice con un certificato
  di `PERDE`. Per la dimostrazione di patta non serve mai (1.1). Chi la vuole
  crea la cartella con `--perdite certifica`.
- *Quando l'indizio può sbagliare.* Solo se un'etichetta di sconfitta del
  database è falsa. Allora la corsa potrebbe fermarsi con `PERDE_INDIZIO` su una
  radice in realtà dimostrabile: si perde completezza, non correttezza (è il
  caso «indizio sbagliato» di DESIGN 2.3). Le etichette fino a 8 pezzi sono
  state scandite per intero.

**Un difetto trovato dalla rete e corretto.** Nella prima esecuzione della rete (lavoro
36695) il test nuovo falliva su `l2` nei tre modi della politica `pn` con sequenza fissa:
la corsa finiva `IGNOTO` invece di `PERDE_INDIZIO`. Causa: quando un nodo viene diviso, i
figli che il lavoro del genitore aveva già trovato «persi secondo gli indizi» ricevevano
come stima il numero del genitore, enorme ma finito; le somme ai nodi sopra saturavano a
«indimostrabile» senza che quei figli risultassero indizi, e la prima versione
dell'arresto, che guardava il numero di prova della radice, dichiarava `IGNOTO`. Correzione:
(i) con `--perdite indizio` un nodo mai lavorato che il lavoro di un genitore diviso ha
trovato `INDIZIO` (colonna `stato` di `figli.txt`) **è** un indizio: è la stessa evidenza di
un suo lavoro finito `PERDE_INDIZIO`; (ii) l'arresto non guarda più i numeri: la corsa
finisce `PERDE_INDIZIO` esattamente quando la radice sta nel punto fisso delle sconfitte
secondo gli indizi; (iii) un nodo indizio non riceve mai lavoro. Con `--perdite certifica`
nulla cambia.

**Prove.** `manager/tests/test_punta.py` (nuovo, nella lista predefinita di
`run_all.sh`), su grafi astratti casuali con righe di database vere e sconfitte
per lo più non certificate, in ogni modo della rete: radice che X non perde →
`NON_PERDE` con gli stessi lavori e lo stesso certificato di `--perdite
certifica`; radice persa → `PERDE` (certificato) o `PERDE_INDIZIO`, mai
`NON_PERDE` né `IGNOTO`; `PERDE_INDIZIO` solo dove l'oracolo dice «persa»;
nessun lavoro in modo `certo`, nessun allarme; stessi lavori con uno o due
processi; una seconda `esegui` non decide altro; ogni certificato finale
`VALIDO` altrove. Sul cluster, con il database 2–10, lo stesso test esegue `l2`
e chiede `PERDE_INDIZIO` senza lavori in modo `certo`.

### 2.2 Resoconto leggero dei tentativi che verranno continuati (`--resoconto`)

*Errata (15 novembre 2026, docs/REVISIONE_GESTORE.md): «a decisioni identiche» (In breve, punto 2, e tabella 7.3) non vale rispetto a `--resoconto completo`; la garanzia è che una sessione continuata equivale al lavoro da capo con le stesse opzioni, anche dopo un'evizione.*

**Il problema.** Con la continuazione (docs/CONTINUAZIONE_DEI_LAVORI.md) un
tentativo che esaurisce il budget resta sospeso in memoria, ma prima genera con
`fork()` un processo (il «relatore») che esce da tutta la ricerca, esegue la
chiusura finale, estrae i certificati dei figli e scrive i file del tentativo.
La revisione precedente ha misurato che il 53–58% della CPU di una catena va
nei relatori, e che una catena di 3 o 8 passi costa il 41–68% in più del lavoro
unico (docs/REVISIONE_LAVORATORE.md). La chiusura finale è una visita di tutto
il grafo esplorato e non risolto (fino a milioni di nodi), ripetuta a ogni
pausa.

**L'osservazione.** Di un tentativo che *verrà continuato* il gestore usa solo
tre numeri (numero di prova e di confutazione della radice del lavoro,
espansioni) per decidere se e quando dargli altro budget. I certificati dei
figli e l'eventuale soluzione trovata dalla chiusura finale servono davvero
solo quando la catena finisce: per i fatti dei figli (se il nodo viene diviso),
per i lemmi della catena successiva. E l'ultimo lavoro di una catena (quello
con budget uguale al budget della tabella, che nessuno continuerà) contiene
tutto ciò che i tentativi precedenti avevano trovato, perché è la stessa
ricerca andata avanti.

**Che cosa cambia nel lavoratore.** Opzione nuova di `risolvi` (e delle
richieste del `servizio`): `--resoconto completo|leggero|finale`. Dice che cosa
scrive un lavoro quando finisce il budget di ricerca; **non cambia mai la
ricerca**.

- `completo` (predefinito): come sempre (in una `sessione`: relatore e pausa).
- `leggero`: nel punto esatto in cui il budget finisce il lavoro scrive, *senza
  toccare lo stato della ricerca*, quattro file: `esito.txt` (`IGNOTO`,
  motivo `budget_espansioni`), `figli.txt` (i numeri della radice e dei suoi
  figli così come sono in quel momento, stesse righe di sempre, senza
  certificati), `statistiche.txt` (i contatori della ricerca fin lì) e
  `configurazione.txt`. Niente uscita dalle attivazioni, niente chiusura finale,
  niente estrazione, **nessun `fork`**. Poi: se è una `sessione`, resta sospeso
  (riga `sospeso` di sempre, codice 4); se è un lavoro normale, finisce lì con
  codice 4.
- `finale`: come `completo`, ma una `sessione` non si sospende: finisce come un
  lavoro normale (nessun relatore: è il processo stesso a fare le fasi finali,
  tanto nessuno lo continuerà).

Il resoconto leggero è scritto dallo stesso codice nei due casi (sessione che
si sospende, lavoro da capo che si ferma), dallo stesso stato: per questo i due
danno gli stessi file. La scrittura legge soltanto: la tabella con `find`, che
non modifica nulla; l'archivio; le cornici delle attivazioni sullo stack (i
numeri dei nodi sul cammino corrente si ricavano dagli stati dei figli che
l'attivazione tiene, con la stessa formula di MID); i contatori, **su una
copia**. Non classifica nessuna posizione, non legge il database, non
incrementa contatori, non inserisce voci. La sessione che riprende è quindi,
espansione per espansione, la ricerca che non si è mai fermata.

**Che cosa cambia nel gestore.** `crea --resoconto leggero` (CONFIG versione 4;
richiede `--continuazione si`). Il gestore aggiunge a ogni lavoro di una catena
`--resoconto leggero` se il suo budget è minore del budget della tabella della
catena (cioè se un lavoro successivo lo può continuare), `--resoconto finale`
altrimenti. È una funzione della riga `LAVORO` e di CONFIG: nessuna
informazione nuova nel registro, nessun cambiamento dell'`id`. Tutto il resto
(scelta dei nodi, budget, divisioni, sessioni tenute o abbandonate) è il codice
di prima.

**La proprietà, enunciata con precisione.** Quella di prima («un tentativo
sospeso ha i file del lavoro da capo con lo stesso budget; continuare è come
ricominciare») **resta vera, con lo stesso enunciato**, per ogni valore
dell'opzione: il lavoro è definito dalle sue opzioni, `--resoconto` compresa, e

- (P1) una sessione sospesa con `leggero` a B ha i file del lavoro da capo con
  budget B e `--resoconto leggero`;
- (P2) continuata fino a B′ con `finale` (o `leggero`, o `completo`), ha i file
  del lavoro da capo con B′ e la stessa opzione;
- (P3) in più, e questo è nuovo: il lavoro con `finale` (o un lavoro `leggero`
  che finisce prima del budget) ha gli stessi file del lavoro **senza
  l'opzione**, salvo la riga `resoconto …` di `configurazione.txt`. Cioè né
  l'opzione né le pause leggere cambiano ricerca, chiusura, estrazione,
  certificati.

Da (P1)–(P2) segue come prima che il registro descrive ogni lavoro come
eseguito da capo, che una sessione persa vuol dire soltanto rieseguire il
lavoro, e che lavori decisi e certificato della radice non dipendono da quali
sessioni esistono. Non è stata tolta né indebolita nessuna prova esistente: il
vecchio test `continuazione` gira invariato (opzione assente = comportamento di
prima).

**Che cosa si perde, onestamente.**

- Un tentativo leggero non riporta i certificati dei figli già risolti né
  l'eventuale soluzione che la chiusura finale avrebbe trovato a quel budget:
  arrivano con l'ultimo lavoro della catena. Nella revisione precedente il
  relatore risolveva la radice in 6 pause su 398; in quei casi la catena ora fa
  un passo in più.
- Se una catena finisce prima del suo budget della tabella con un fattore di
  catena che non è una potenza di due, il suo ultimo tentativo può essere
  leggero: la catena dopo riparte senza i suoi lemmi. Con `--catena 4` e
  raddoppio non succede (le catene sono b, 2b, 4b).
- I numeri di `figli.txt` di un tentativo leggero sono quelli «vivi» al momento
  dell'arresto, non quelli riscritti dall'uscita e dalla chiusura finale: sono
  stime dello stesso genere (di solito gli stessi valori), usate solo per
  ordinare il lavoro.

**Dove.** `solver/src/search.hpp`, `search.cpp` (`Config::resoconto`,
`LightReport`, `LightStop`, il ramo nel punto di pausa), `extract.cpp`
(`light_child_data`), `output.cpp` (`LightFiles`, `run_job`), `main.cpp`
(opzione, firma della continuazione che ignora l'opzione, `SessionSuspender`);
`manager/gestore/config.py`, `principale.py` (`argv_lavoro`, opzione riservata).

**Prove.**

- `solver/tests/test_resoconto_leggero.py` (nuovo, CTest `resoconto_leggero`):
  P1–P5 file per file su catene di grafi astratti ciclici (budget minuscoli,
  tabelle da 8 voci in su, guardia 1 con espansioni forzate: pause dentro la
  chiusura, con risultati condizionali pendenti, in fondo a cammini lunghi; modo
  `certo` e `--certifica-perde`), su posizioni reali senza database, con il
  database 2–8 in ablazione, e sul cluster sui lavori dei candidati con il 2–10
  e i budget di una catena del gestore (b, 2b, 4b). Protocollo: lavoro leggero
  fuori dal servizio uguale alla sessione sospesa, nessun processo figlio alla
  pausa, rifiuti, abbandono, fine del servizio con sessioni leggere sospese,
  guasti iniettati. Ogni certificato a `dama_verify`.
- `manager/tests/test_continuazione.py` gira tutti i suoi scenari con il
  resoconto leggero quando `DAMA_GESTORE_CREA` lo contiene (ottavo modo della
  rete): stessi lavori e stesso certificato della radice con un processo per
  lavoro, con le sessioni, con abbandoni per numero, per memoria e casuali, con
  sessioni che muoiono o rispondono male, dopo uccisioni del gestore e dei
  lavoratori.
- `manager/tests/test_punta.py`: ogni lavoro continuabile ha chiesto `leggero`
  e non ha certificati dei figli, ogni ultimo lavoro di catena `finale`; esito
  dell'oracolo; stessi lavori e stesso certificato fra l'esecuzione con un
  processo per lavoro e quella con le sessioni.

### 2.3 Il controllo instabile `uccisioni_lavoratori`

`manager/tests/test_interruzioni.py` uccideva con `SIGKILL` i processi dei
lavori e poi pretendeva almeno un `ALLARME lavoro_interrotto`. Ma un `SIGKILL`
può arrivare a un processo che ha già finito il lavoro e sta uscendo (uno
«zombie» lo accetta senza alcun effetto), o a una sessione sospesa (il cui
tentativo è già completo: perderla non è un'interruzione). Se l'unica uccisione
della prova cadeva lì, il test falliva («interruzioni registrate 0, uccisi 1»):
dipendeva dai tempi.

Correzione (solo nel test; il gestore era giusto): ogni uccisione manda prima
`SIGSTOP` e aspetta di **vedere il processo fermo**; solo allora manda
`SIGKILL`. Un processo fermo era vivo e non stava uscendo, non può più andare
avanti, e muore del segnale: la sua fine è una fine per segnale, qualunque cosa
avesse scritto. In più l'uccisione è «certa» quando, a processo fermo, nella
cartella del lavoro non c'è ancora `esito.txt` (il risultato non era stato
scritto). Il controllo è ora esatto e non dipende dai tempi: **ogni lavoro
ucciso in modo certo o ha il suo `ALLARME lavoro_interrotto`, o il gestore non
l'ha mai raccolto** (nessun `ESITO`, perché la corsa è finita prima, oppure
`ESITO ANNULLATO` nella sequenza libera); e non c'è nessun allarme senza
un'uccisione. Un processo trovato già in uscita non viene contato (riceve solo
un `SIGCONT`). Nessun processo resta fermo.

## 3. Misure degli interventi 2.1 e 2.2

Lavoro **36694** (nodo cpu05, carico all'inizio 0,03; 28 core; solo i nostri
processi). «base» = risolutore com'era prima di questo passaggio (binario
`punta-base` del lavoro 36693) con la configurazione raccomandata prima
(`--politica pn --finestra 168 --continuazione si --catena 4`, `--esecutore
servizio --memoria-gb 180 --sessioni 400`, tabella `--mib-tabella-max 4096`,
B0 = 10^6, budget massimo 32·B0). «nuovo» = risolutore della copia di lavoro,
stessa configurazione più `--resoconto leggero --perdite indizio`. Compilazione
Release, senza PGO, uguale per i due. «CPU» è la CPU dei lavoratori (utente più
sistema, relatori compresi) sommata dalle righe del servizio.

### 3.1 I bersagli del mini-pilota (ordine base, nuovo, nuovo, base)

| Bersaglio | Corsa | Esito | Tempo (s) | Lavori | Espansioni fatte | CPU (s) | µs di CPU per espansione |
|---|---|---|---:|---:|---:|---:|---:|
| l1 | base | NON_PERDE | 12,6 / 12,6 | 50 / 50 | 19,3 M | 54 / 55 | 2,80 / 2,83 |
| l1 | nuovo | NON_PERDE | 10,1 / 10,0 | 51 / 50 | 20,9 / 19,3 M | 36 / 34 | 1,74 / 1,77 |
| x1 | base | NON_PERDE | 14,0 / 13,8 | 63 / 62 | 33,9 / 31,9 M | 91 / 88 | 2,68 / 2,75 |
| x1 | nuovo | NON_PERDE | 10,9 / 11,3 | 62 / 63 | 31,9 / 33,9 M | 57 / 59 | 1,78 / 1,76 |
| x2 | base | NON_PERDE | 6,3 / 6,6 | 48 / 50 | 25,4 / 25,6 M | 58 / 59 | 2,30 / 2,31 |
| x2 | nuovo | NON_PERDE | 6,2 / 6,0 | 51 / 50 | 26,6 / 26,5 M | 47 / 46 | 1,76 / 1,74 |
| l3 | base | NON_PERDE | 5,6 / 5,4 | 53 / 51 | 11,5 / 10,9 M | 22 / 21 | 1,88 / 1,88 |
| l3 | nuovo | NON_PERDE | 5,4 / 5,3 | 57 / 57 | 16,9 / 16,9 M | 30 / 30 | 1,76 / 1,77 |
| **l2** | base | non chiuso in 15 minuti (lavori 36644, 36687) | > 900 | — | 5–13 miliardi | 13 000–20 000 | — |
| **l2** | nuovo | **PERDE_INDIZIO** | **5,1 / 5,1** | 56 / 56 | 28,0 M | 45 / 45 | 1,61 / 1,62 |

Ogni certificato della radice è `VALIDO` in una cartella con la sola chiusura;
dopo la potatura la ripartenza ridà lo stesso certificato senza allarmi. Le
due ripetizioni per parte differiscono di meno del 3% in CPU. Lettura:

- **Il costo per espansione scende a 1,74–1,78 µs su tutti i bersagli** (da
  2,3–2,8 dove ci sono catene di tentativi: −24% su x2, −35% su x1, −37% su l1).
  È il costo dei relatori che sparisce. Per confronto: la revisione precedente
  misurava circa 2,2 µs per il lavoro unico da capo (che comprende chiusura
  finale ed estrazione) e 3,1–3,7 µs per le catene con i relatori.
- l1 e x1 si chiudono in 10–11 secondi invece di 13–14.
- l3 fa più espansioni con il resoconto leggero (16,9 contro 11 milioni, stesso
  tempo): con tentativi intermedi che non riportano i certificati dei figli il
  gestore prende un'altra strada. È il prezzo dichiarato in 2.2; qui costa 9
  secondi di CPU su un bersaglio da 5 secondi.
- **l2 finisce in 5 secondi** con la risposta giusta per ciò che il sistema sa:
  «persa secondo gli indizi», senza certificato. Prima non finiva.

### 3.2 La scala, gradini da 14 a 18 pezzi, tre minuti per bersaglio

Bersagli che un lavoro solo non chiude con 10^8 espansioni. Per ogni bersaglio
prima «base», poi «nuovo».

| Bersaglio | Corsa | Esito | Tempo (s) | Lavori | Espansioni fatte | Rifatte | CPU (s) | µs CPU / espansione | Slot liberi | Sessioni sospese, massimo (n / GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | base | non chiuso | 182 | 158 | 646 M | 12% | 1 659 | 2,57 | 63% | 25 / 16,7 |
| P14_0W | nuovo | non chiuso | 182 | 164 | 698 M | 11% | 1 346 | 1,93 | 68% | 29 / 18,5 |
| P14_2B | base | non chiuso | 181 | 184 | 936 M | 15% | 2 311 | 2,47 | 52% | 26 / 19,6 |
| P14_2B | nuovo | non chiuso | 181 | 185 | 944 M | 15% | 1 734 | 1,84 | 63% | 26 / 19,6 |
| P16_0W | base | non chiuso | 181 | 101 | 425 M | 15% | 957 | 2,25 | 79% | 14 / 12,3 |
| P16_0W | nuovo | non chiuso | 181 | 101 | 425 M | 15% | 707 | 1,66 | 84% | 18 / 13,4 |
| P16_1B | base | non chiuso | 181 | 131 | 572 M | 13% | 1 317 | 2,30 | 70% | 21 / 12,4 |
| P16_1B | nuovo | non chiuso | 181 | 132 | 636 M | 16% | 1 105 | 1,74 | 76% | 20 / 11,5 |
| P16_2B | base | non chiuso | 180 | 46 | 112 M | 4% | 195 | 1,75 | **96%** | 6 / 2,3 |
| P16_2B | nuovo | non chiuso | 180 | 46 | 112 M | 4% | 167 | 1,49 | **96%** | 6 / 2,3 |
| P16_3W | base | non chiuso | 181 | 106 | 267 M | 9% | 512 | 1,91 | 88% | 15 / 3,4 |
| P16_3W | nuovo | non chiuso | 181 | 110 | 307 M | 8% | 495 | 1,61 | 89% | 19 / 3,4 |
| P18_0W | base | NON_PERDE | **93** | 213 | 696 M | 24% | 1 832 | 2,63 | 20% | 24 / 21,1 |
| P18_0W | nuovo | NON_PERDE | **74** | 213 | 696 M | 24% | 1 241 | 1,78 | 29% | 24 / 21,1 |
| P18_4W | base | non chiuso | 182 | 321 | 1 030 M | 8% | 2 169 | 2,10 | 52% | 43 / 18,8 |
| P18_4W | nuovo | non chiuso | 183 | 358 | 1 240 M | 7% | 2 021 | 1,63 | 54% | 43 / 18,9 |

Lettura:

- **CPU per espansione: −15% / −32%** su ogni bersaglio (da 1,75–2,63 a
  1,49–1,93 µs). Su P18_0W i due gestori decidono gli stessi 213 lavori e fanno
  le stesse 696 milioni di espansioni: la CPU scende da 1 832 a 1 241 secondi
  (−32%) e il tempo da 93 a 74 secondi.
- **Il fatto nuovo e più grosso è la colonna «slot liberi»: dal 52% al 96% dei
  28 core restano fermi** su tutti i bersagli che non si chiudono. Il gestore
  non ha lavoro da dare. È il tema della sezione 4.
- Memoria: fino a 43 sessioni sospese e 21 GiB; nessun abbandono per memoria
  (sui bersagli veri, a differenza di `l2`, le sessioni sono poche).

## 4. Dove si perde il lavoro sui bersagli veri, e gli interventi che ne seguono

### 4.1 Diagnosi: slot fermi, lavoro rifatto a ogni divisione, linee strette

Le corse della scala (3.2) e i loro registri mostrano tre cose che su `l2` non
si vedevano, perché lì il gestore aveva sempre migliaia di lavori (inutili) da
distribuire.

**(a) Dal 52% al 96% dei core resta fermo.** Il gestore dà lavoro solo ai nodi
aperti che contano per la radice, uno alla volta per nodo. In cima all'albero
di una posizione vera i nodi che contano sono pochi: molte mosse si chiudono
subito (indizi, piccole dimostrazioni), ne restano una o due per livello. Su
P16_2B (lavoro 36694) per il 96% del tempo c'è **un solo lavoro attivo**; su
P14_0W di solito sei. I 28 core servono solo dove l'albero di prova è largo
(P18_0W: 20–29% di slot liberi, chiuso in 74 secondi).

**(b) Ogni divisione rifà il lavoro del nodo diviso.** Un nodo riceve tentativi
da 1, 2, 4, 8, 16, 32 milioni di espansioni; se non si chiude viene diviso e i
suoi figli ricominciano **da zero**: la tabella e l'archivio del lavoro da 32
milioni (tutto ciò che aveva dimostrato sotto di sé) vanno persi, salvo i
certificati dei figli diretti. Su P16_2B il nodo difficile ha un solo figlio
aperto: il gestore lo divide, lancia sul figlio un lavoro da 32 milioni che
rifà la stessa ricerca una semimossa più sotto, lo divide ancora (un figlio
aperto), e così via: tre divisioni in tre minuti, ognuna costata 45 secondi di
un core per guadagnare una semimossa.

**(c) Quanto si ripetono i lavori fra loro.** Dentro un lavoro la tabella
mostra che oltre metà dei figli generati sono posizioni già incontrate per
un'altra strada (a 24 pezzi: 3,6 inserimenti per posizione espansa, su 8–9
mosse). Lavori su nodi vicini esplorano quindi in gran parte le stesse
posizioni, ciascuno per conto suo. La misura diretta è in 4.2.

Il costo di una dimostrazione, per confronto: nei lavori risolti della scala
il rapporto fra espansioni fatte e record del certificato finale è 50–125
(mediana 86), costante da 14 a 22 pezzi. La ricerca dentro un lavoro spreca
quindi un fattore cento rispetto alla prova che trova, non di più; il resto
della difficoltà è la dimensione delle prove (10^5–10^6 record a 18–22 pezzi
con 10^7–10^8 espansioni).

### 4.2 Quanto si guadagnerebbe condividendo ciò che i lavori dimostrano: poco (risultato negativo)

L'ipotesi era la più promettente sulla carta: se lavori vicini esplorano le stesse
posizioni, un deposito comune di ciò che ciascuno ha già dimostrato dovrebbe evitare molto
lavoro. Prima di costruire un deposito condiviso (memoria comune, generazioni, protocollo)
l'ho misurata con uno strumento piccolo: due opzioni sperimentali del lavoratore
(`--archivio-scrivi`, `--archivio-leggi`: i record `NON_PERDE` dell'archivio e le posizioni
«perse secondo gli indizi» di un lavoro, scritti alla fine e caricati da un altro lavoro
prima della ricerca; un record caricato entra nel certificato di chi lo usa, che viene
verificato come sempre) e lo script `manager/bench/condivisione.py`.

Lavoro **36697** (cpu05; conteggi deterministici), 16 bersagli della scala che un lavoro
solo non chiude, database 2–10, opzioni raccomandate.

**Fra nodi fratelli e cugini.** Per ogni bersaglio, ogni nodo due semimosse sotto la radice
è un lavoro da 8 milioni di espansioni: da solo («senza», come li esegue il gestore),
oppure caricando ciò che hanno dimostrato tutti i lavori precedenti dello stesso bersaglio
(«con»). In tutto 667 lavori per regime.

| Bersaglio | Lavori | Risolti senza / con | Espansioni senza / con (milioni) | Rapporto |
|---|---:|---:|---:|---:|
| P16_0W | 28 | 13 / 13 | 127 / 124 | 1,03 |
| P16_1B | 35 | 20 / 19 | 155 / 152 | 1,02 |
| P16_2B | 29 | 26 / 27 | 40 / 37 | 1,09 |
| P16_3W | 42 | 33 / 35 | 113 / 95 | 1,19 |
| P18_0W | 55 | 16 / 22 | 333 / 307 | 1,08 |
| P18_4W | 64 | 35 / 39 | 307 / 276 | 1,11 |
| P20_0W | 37 | 0 / 0 | 296 / 296 | 1,00 |
| P20_1B | 50 | 7 / 6 | 363 / 360 | 1,01 |
| P20_2W | 36 | 7 / 8 | 244 / 237 | 1,03 |
| P20_3B | 43 | 0 / 1 | 344 / 342 | 1,00 |
| P22_0W | 39 | 23 / 23 | 182 / 175 | 1,04 |
| P22_3B | 43 | 0 / 0 | 344 / 344 | 1,00 |
| P22_4W | 43 | 5 / 5 | 319 / 316 | 1,01 |
| P24_0W | 32 | 0 / 0 | 256 / 256 | 1,00 |
| P24_2B | 47 | 0 / 0 | 376 / 376 | 1,00 |
| P24_4W | 44 | 1 / 1 | 345 / 345 | 1,00 |

Tutti i 81 certificati prodotti nel regime «con» (che contengono record caricati) sono
`VALIDO`.

**Dal nodo diviso ai suoi figli.** Il bersaglio stesso con un lavoro da 32 milioni (non
risolto, come l'ultimo tentativo prima di una divisione), poi ciascun suo successore con 8
milioni, da solo e caricando il file del genitore (15 bersagli completati su 16: il lavoro è
arrivato al limite di tempo):

| | Figli risolti senza / con | Espansioni dei figli senza / con | Rapporto |
|---|---:|---:|---:|
| 14–18 pezzi (P16_1B, P16_2B, P16_3W, P18_0W, P18_4W) | 26 / 27 su 41 | 157 / 143 milioni | 1,10 (da 1,00 a 1,29) |
| 20–24 pezzi (10 bersagli) | 5 / 6 su 74 | 563 / 553 milioni | 1,02 (da 1,00 a 1,16) |

Il genitore da 32 milioni lascia da 55 mila (a 24 pezzi) a 1,2 milioni (a 16–18 pezzi) di
record dimostrati.

**Lettura.** Condividere i risultati *dimostrati* fa risparmiare dallo 0 al 20% delle
espansioni: non è un fattore. Il motivo è che un lavoro che non si chiude spende quasi
tutte le sue espansioni su posizioni ancora **aperte** (i record dimostrati sono il 3–6%
delle espansioni, e sono per lo più piccole prove vicine al database, che costa poco
rifare); ciò che manca al lavoro successivo non è sapere che cosa è già dimostrato, ma lo
stato della ricerca sulle posizioni aperte, cioè la tabella. Quella si conserva solo
**continuando lo stesso lavoro** (4.4), non passando file. Di conseguenza:

- il deposito condiviso fra tutti i lavori **non è stato costruito**: la misura dice che
  non ripagherebbe la sua complessità;
- l'eredità lungo l'albero (4.3), che usa lo stesso meccanismo, è stata costruita e
  provata per intero, ma il suo guadagno va giudicato sulle corse del gestore (4.5).

Nota di misura: in questo lavoro i tempi di CPU del regime «con» sono gonfiati da un
difetto del caricamento, trovato proprio qui e corretto subito dopo (i record di un file
sono nell'ordine delle posizioni della mappa che li ha scritti; inseriti in quell'ordine in
una mappa ancora piccola si ammucchiano: 34 secondi per caricare 534 mila record invece di
0,1; ora si riserva lo spazio prima). I conteggi delle espansioni non ne dipendono.

### 4.3 Eredità: ciò che un lavoro non risolto ha dimostrato passa ai lavori che vengono dopo (`crea --eredita si`)

**Che cosa cambia.**

- *Lavoratore.* Due opzioni nuove di `risolvi`: `--archivio-scrivi <file>` scrive, alla
  fine di un lavoro che fa il resoconto completo, ciò che il lavoro ha dimostrato: i record
  `NON_PERDE` del suo archivio dei testimoni (posizione, tipo di record, mossa testimone:
  27 byte l'uno) e le posizioni che ha trovato «perse secondo gli indizi» (13 byte l'una);
  `--archivio-leggi <file>[,<file>...]` carica questi file prima della ricerca: i record
  diventano record dell'archivio del lavoro (una posizione già presente resta com'è), gli
  indizi vanno in un insieme a parte consultato la prima volta che la ricerca incontra una
  posizione. Un file di un altro obiettivo, troncato o estraneo è un errore d'uso.
- *Gestore.* Con `crea --eredita si` (politica `pn`, CONFIG versione 4) ogni lavoro che fa
  il resoconto completo riceve `--archivio-scrivi`; se finisce `IGNOTO` il gestore sposta il
  file in `archivi/<sha256>.bin` (scrittura durevole) e lo registra con una riga nuova del
  registro, `ARCHIVIO <id del lavoro> <sha>`, **prima** della riga `ESITO`. Quando comincia
  una catena nuova su un nodo, il gestore le passa: l'archivio dell'ultimo tentativo dello
  stesso nodo che ne ha scritto uno (la catena precedente), e quelli dell'ultimo tentativo
  di ogni genitore del nodo nel grafo superiore (il nodo che è stato diviso). L'elenco è un
  file indirizzato dal contenuto (`eredita/<sha>.txt`), reso durevole prima della riga
  `LAVORO` che lo nomina; la sua impronta è il nono campo della riga `LAVORO` ed entra
  nell'`id` del lavoro, esattamente come per i lemmi. Dentro una catena l'elenco resta quello
  del primo lavoro (è lo stesso lavoro con più budget).

**Perché è corretto.** Un record caricato vale quanto un record che il lavoro ha trovato da
sé: è materiale non fidato da cui l'estrazione costruisce il certificato, e il certificato
(che contiene per esteso i record usati, non un rimando) passa dall'autoverifica e da
`dama_verify` come ogni altro. Un file sbagliato può solo far fallire l'estrazione o far
rifiutare il certificato: mai produrre un fatto falso. Gli indizi caricati valgono come le
foglie «perse secondo il database»: guidano, non entrano in nessun certificato; una
sconfitta «secondo gli indizi» non dipende dal cammino con cui si arriva alla posizione,
quindi vale per qualunque lavoro con lo stesso obiettivo e lo stesso database. I record
`NON_PERDE` dell'archivio sono per costruzione incondizionati (RISOLUTORE 4.4: solo i
risultati scaricati entrano in archivio) e l'insieme è chiuso rispetto alle mosse
(invariante (c)), quindi unire archivi di lavori diversi dà ancora un insieme chiuso.

**Determinismo e ripartenza.** Il file scritto da un lavoro è funzione del lavoro (stesso
archivio, stesso ordine): la sessione continuata e il lavoro da capo scrivono lo stesso
file, byte per byte (prova P6). L'elenco che un lavoro riceve è funzione dello stato logico
(dei soli lavori consumati) ed è nominato per impronta nella riga `LAVORO`: i lavori decisi
e il certificato della radice restano funzione di CONFIG e dei risultati, come prima. Alla
ripresa: il file sta in `archivi/` prima che la riga `ESITO` del suo lavoro esista; un
gestore che muore fra le due cose ritrova la cartella del lavoro ancora al suo posto e
rifà la copia. Se un archivio nominato manca quando il lavoro deve partire: `ALLARME
archivi_mancanti`, `ESITO ERRORE` per quel lavoro (come per i lemmi), nessun lavoro parte
con un elenco diverso da quello registrato. `esporta` copia anche `archivi/` ed `eredita/`;
la potatura finale li toglie.

**Limiti dichiarati.** Si eredita lungo l'albero (stesso nodo, genitore → figli), non fra
nodi fratelli o cugini. I file crescono scendendo (un lavoro riscrive anche ciò che ha
caricato). L'ammissione per memoria del gestore non conta ancora i record caricati (circa
100 byte per record in memoria). Le informazioni «aperte» della tabella (i numeri delle
posizioni non risolte) non si ereditano: quelle si conservano solo continuando lo stesso
lavoro, che è lo scopo di 4.4.

### 4.4 Dividere solo quando serve (`crea --dividi utile`)

Con `--dividi sempre` (prima) un nodo non risolto al budget massimo viene diviso. Con
`--dividi utile` viene diviso **solo se il suo ultimo tentativo ha lasciato almeno due figli
aperti**, cioè se la divisione crea lavoro che può girare in parallelo. Altrimenti (un solo
figlio aperto: una linea obbligata) il nodo riceve un tentativo più lungo, senza tetto: i
tentativi oltre il budget massimo formano catene dello stesso fattore (64, 128, 256 milioni;
poi 512, …) che si continuano l'una con l'altra e, con l'eredità, ogni catena nuova parte da
ciò che la precedente ha dimostrato. Una divisione si decide sempre su un resoconto completo
(l'ultimo lavoro di una catena). Un tentativo che si è fermato prima del suo budget
(archivio pieno, profondità) non viene allungato: si divide.

È una regola sullo stato logico (i dati di `figli.txt` dell'ultimo tentativo consumato):
determinismo e ripartenza come prima. Non tocca nessun certificato.

### 4.5 Misure sul gestore: che cosa costa dividere il lavoro (lavoro 36705)

Quattro bersagli che **un lavoro solo** chiude con 41–95 milioni di espansioni (P18_0W solo
con la guida per pezzi), cioè in 70–175 secondi su **un** core. Nodo cpu05 libero (carico
0,05), 28 core, configurazioni una sopra l'altra: `base` (prima di questo passaggio),
`nuovo` (resoconto leggero), `ered` (più eredità), `utile` (più `--dividi utile`), `spec`
(più `--speculazione si`: gli slot fermi dividono il nodo migliore che ha un lavoro in volo).

| Bersaglio | Un lavoro solo: espansioni, secondi su un core | Gestore | Tempo (s) | Lavori | Espansioni fatte | CPU dei lavoratori (s) | Slot liberi |
|---|---|---|---:|---:|---:|---:|---:|
| P18_0W | non chiuso a 100 M (42 M con la guida per pezzi) | base | 95 | 213 | 696 M | 1 839 | 21% |
| | | nuovo | 75 | 213 | 696 M | 1 249 | 29% |
| | | ered | 66 | 209 | 665 M | 1 199 | 29% |
| | | utile | 66 | 209 | 665 M | 1 200 | 29% |
| | | spec | 102 | 1 085 | 1 110 M | 2 016 | 7% |
| P18_5W | 93 M, 162 s | base | 148 | 287 | 959 M | 2 569 | 34% |
| | | nuovo | 119 | 288 | 975 M | 1 800 | 42% |
| | | ered | 121 | 286 | 936 M | 1 773 | 42% |
| | | utile | 120 | 287 | 952 M | 1 821 | 41% |
| | | spec | 148 | 1 083 | 1 390 M | 2 697 | 25% |
| P22_0B | 95 M, 175 s | base | 156 | 160 | 602 M | 1 332 | 64% |
| | | nuovo | 138 | 161 | 634 M | 1 040 | 69% |
| | | ered | 120 | 148 | 494 M | 868 | 73% |
| | | utile | 120 | 147 | 476 M | 836 | 72% |
| | | spec | 131 | 1 119 | 1 050 M | 2 061 | 22% |
| P22_2W | 41 M, 72 s | base | 95 | 154 | 629 M | 1 417 | 38% |
| | | nuovo | 75 | 155 | 633 M | 1 043 | 41% |
| | | ered | 77 | 155 | 604 M | 1 019 | 41% |
| | | utile | 76 | 152 | 572 M | 977 | 40% |
| | | spec | 106 | 794 | 1 310 M | 2 369 | 4% |

Tutti i certificati della radice `VALIDO` in una cartella con la sola chiusura.

Lettura:

- **Il resoconto leggero** (`nuovo` contro `base`) toglie dal 12% al 21% del tempo e dal 22%
  al 32% della CPU, come in 3.2.
- **L'eredità** aggiunge poco: fra −13% e +2% di tempo, fra −2% e −17% di CPU. Coerente con
  la misura di 4.2. Non è un fattore; resta un'opzione, non entra nella configurazione
  raccomandata (costa disco e una riga in più nel registro).
- **`--dividi utile`** su questi bersagli non cambia nulla (non ci sono nodi con un solo
  figlio aperto al budget massimo): il suo effetto è sulle linee strette di 4.1.
- **La speculazione peggiora tutto** (risultato negativo): riempie gli slot fermi (4–25% di
  slot liberi invece di 29–73%) ma con lavoro che non serve: da 5 a 7 volte i lavori, il
  doppio della CPU, tempi più lunghi del 10–40%. Resta spenta.
- **Il dato più importante è la seconda colonna.** Un lavoro solo chiude P22_2W con 41
  milioni di espansioni in 72 secondi su un core; il gestore, con 28 core, impiega 75–95
  secondi e fa 570–630 milioni di espansioni: **quindici volte il lavoro, nessun guadagno di
  tempo**. Su P22_0B e P18_5W: da 5 a 10 volte il lavoro per finire in 120–150 secondi
  invece di 160–175. Dividere un bersaglio in lavori costa quindi circa **un ordine di
  grandezza** in espansioni rispetto a un lavoro unico con una tabella sola, e 28 core
  recuperano appena quel costo. Le cause sono le due di 4.1: i lavori su nodi vicini
  rifanno le stesse posizioni (e condividere il già dimostrato non basta, 4.2), e dove
  tocca a chi deve dimostrare basta **una** mossa buona, ma il gestore lavora in parallelo
  su tutte (in P22_2W: otto mosse del Bianco, ciascuna con sette risposte).

### 4.6 Due prove sul costo della divisione: «solo le mosse migliori» e «prima un lavoro dalla radice» (lavori 36710 e 36712)

Stessi quattro bersagli di 4.5, stessa configurazione `nuovo`, nodo cpu05 libero (carico
all'inizio di ogni corsa fra 0,5 e 4,5: è la coda della corsa precedente dello stesso
lavoro). Due varianti:

- **`alt1`, `alt2`, `alt3`**: un'opzione provata e poi **tolta dal codice**
  (`crea --alternative K`): dove tocca a chi deve dimostrare e la posizione è ancora
  dimostrabile, ricevono lavoro solo le K mosse con il numero di prova più piccolo.
- **`radice`**: nessuna opzione nuova, solo configurazione: profondità iniziale 0 (un solo
  lavoro, dalla radice), una catena unica fino a 256 B0, divisione solo quando serve. In
  pratica **un core solo** finché il bersaglio sta in un lavoro.

| Bersaglio | Corsa | Esito | Tempo (s) | Lavori | Espansioni | CPU lavoratori (s) | Slot liberi |
|---|---|---|---:|---:|---:|---:|---:|
| P18_0W | nuovo (36705) | NON_PERDE | 75 | 213 | 696 M | 1 249 | 29% |
| | alt1 | non chiuso in 180 s | – | 105 | 296 M | 454 | 90% |
| | alt2 | non chiuso in 180 s | – | 143 | 432 M | 718 | 85% |
| | alt3 | NON_PERDE | 119 | 135 | 402 M | 683 | 78% |
| | radice | non chiuso in 180 s | – | 8 | 128 M | 139 | 96% |
| P18_5W | nuovo (36705) | NON_PERDE | 119 | 288 | 975 M | 1 800 | 42% |
| | alt1 | NON_PERDE | 92 | 96 | 170 M | 271 | 88% |
| | alt2 | NON_PERDE | 87 | 126 | 229 M | 381 | 83% |
| | alt3 | NON_PERDE | 94 | 157 | 344 M | 586 | 77% |
| | radice | NON_PERDE | 154 | 8 | 93 M | 138 | 97% |
| P22_0B | nuovo (36705) | NON_PERDE | 138 | 161 | 634 M | 1 040 | 69% |
| | alt1, alt2, alt3 | non chiuso in 240 s | – | 73–107 | 203–335 M | 329–558 | 91–95% |
| | radice | NON_PERDE | 155 | 8 | 95 M | 141 | 97% |
| P22_2W | nuovo (36705) | NON_PERDE | 75 | 155 | 633 M | 1 043 | 41% |
| | alt1 | NON_PERDE | 142 | 60 | 125 M | 186 | 95% |
| | alt2 | NON_PERDE | 113 | 71 | 173 M | 266 | 91% |
| | alt3 | NON_PERDE | 93 | 90 | 204 M | 331 | 87% |
| | radice | NON_PERDE | 66 | 7 | 41 M | 58 | 97% |

Lettura:

- **`--alternative` è un risultato negativo sul tempo, ed è stata tolta.** Taglia la CPU da
  tre a sei volte (il lavoro «in più» di `nuovo` è in gran parte lavoro sulle mosse
  alternative), ma lascia fermi dal 77% al 95% dei core e il tempo peggiora su tre
  bersagli su quattro; su P22_0B nessuna delle tre varianti chiude nel tempo dato. Il
  motivo è semplice: `nuovo` dà già lavoro **prima** alle mosse migliori (l'ordine è per
  numero di prova) e usa per le altre solo core che altrimenti starebbero fermi. Quando
  il fronte sarà più largo dei core (corsa vera), `nuovo` si comporta da solo come `alt`:
  l'opzione non aggiunge nulla.
- **Che cosa insegna però `alt1`**: il costo *intrinseco* della divisione, tolto il lavoro
  sulle alternative, è **da 1,3 a 3 volte** le espansioni di un lavoro solo (P18_5W 170 M
  contro 93 M; P22_2W 125 M contro 41 M), non dieci. Il «dieci volte» di 4.5 è per la
  maggior parte uso speculativo di core fermi, che in una corsa con il fronte pieno non
  ci sarà.
- **`radice` è il dato che conta di più.** Un core solo chiude P22_2W in 66 secondi (28
  core: 75), P22_0B in 155 (28 core: 138), P18_5W in 154 (28 core: 119). **Su bersagli
  che stanno in un lavoro, 28 core divisi dal gestore valgono quanto un core**: il
  cammino critico è una catena di lavori su una linea sola, e il resto dei core lavora a
  cose che non accorciano quella catena. P18_0W è l'eccezione che conferma: un lavoro
  solo senza la guida per pezzi non lo chiude (128 M in 180 s), il gestore sì.
- Conseguenza pratica: la **grana** della divisione (il budget massimo di un lavoro) è il
  parametro che decide quanto lavoro si rifà; e il parallelismo che manca va cercato
  **dentro** il lavoro (sezione 9), non in altre politiche del gestore.

**Dispersione.** Il lavoro 36712 ha ripetuto `nuovo`, `alt1`, `alt2`, `alt3` sull'altro nodo
(cpu04, libero): stessi lavori e stesse espansioni corsa per corsa (la macchina logica è
deterministica) e tempi entro il 3% (P18_0W `nuovo` 75 s e 75 s; P18_5W 119 e 123; P22_0B
138 e 140; P22_2W 75 e 76; `alt3` su P18_0W 119 e 119). Le differenze della tabella sono
quindi molto sopra il rumore.

## 5. Guida della ricerca: il costo di una prova cresce con i pezzi (`--lab-pezzi`)

**L'idea.** Le stime iniziali raccomandate (LABORATORIO_1) dicono al df-pn quanto «pesa»
una posizione nuova guardando mobilità, materiale, prese forzate e database. Quando il
materiale è pari e il database è lontano (tutti i gradini della scala sopra i 12 pezzi) non
distinguono quasi nulla. Ma la scala (1.2) dice che il costo di una prova cresce di circa
dieci volte ogni due pezzi: una posizione con meno pezzi è, a parità del resto, molto più
vicina alla prova. `--lab-pezzi a/b` moltiplica il numero di prova di una posizione nuova
per a/b per ogni pezzo oltre i 10 (la soglia del database, `--lab-pezzi-soglia`), contando
i pezzi **a prese forzate risolte**: la piccola ricerca delle sole prese che la valutazione
`quiete` fa già per ogni posizione nuova ora riferisce anche quanti pezzi restano in fondo
alla sua linea (stesse visite, stessi valori di prima: lo controlla il selftest su 2000
posizioni). Così un cambio offerto si vede subito, prima di espanderlo. L'effetto: fra le
mosse di chi deve dimostrare «non perdo», la ricerca prova prima quelle che semplificano.

Come ogni dispositivo sulle stime, decide solo l'ordine: non classifica, non entra nei
certificati (stesso argomento di LABORATORIO_1 §3). Spento per definizione; con l'opzione
assente la ricerca è quella di prima (contatori di riferimento invariati nella rete).

**Misura** (lavoro **36698**, nodo cpu04; contatori deterministici): i 52 lavori non banali
della scala da 14 a 24 pezzi (quelli che un lavoro solo non chiude entro 5 milioni di
espansioni), un lavoro ciascuno, 10^8 espansioni, tabella da 4 GiB, database 2–10. `racc` =
opzioni raccomandate; `p32`, `p21`, `p31` = più `--lab-pezzi 3/2`, `2/1`, `3/1`; `e12` =
raccomandate con ε = 1/2 invece di 1/4. Nessun errore, nessun certificato rifiutato.

| Variante | Risolti su 52 | `NON_PERDE` | `PERDE_INDIZIO` | Espansioni sui 15 lavori risolti sia da `racc` sia dalla variante | Media geometrica del rapporto con `racc` |
|---|---:|---:|---:|---:|---:|
| `racc` | 15 | 11 | 4 | 515 M | 1,00 |
| **`p32` (×1,5 per pezzo)** | **16** | 12 | 4 | **339 M** | **1,51** |
| `p21` (×2 per pezzo) | 16 | 12 | 4 | 348 M | 1,55 |
| `p31` (×3 per pezzo) | 10 | 7 | 3 | (peggiore) | — |
| `e12` (ε = 1/2) | 14 | 10 | 4 | 457 M contro 420 M su 14 | 0,93 |

Lavoro per lavoro (milioni di espansioni; `IG` = non risolto a 10^8):

| Lavoro | Esito | `racc` | `p32` | `p21` |
|---|---|---:|---:|---:|
| P14_2W | NON_PERDE | 9,7 | 6,9 | 5,6 |
| P14_3W | NON_PERDE | 6,8 | 5,6 | 4,8 |
| P16_1W | NON_PERDE | 9,7 | 6,2 | 7,2 |
| P18_0B | NON_PERDE | 40,7 | 20,7 | 19,8 |
| P18_0W | NON_PERDE | IG | **41,8** | **36,4** |
| P18_2B | NON_PERDE | 58,7 | 51,3 | 53,3 |
| P18_4B | NON_PERDE | 19,3 | 11,6 | 11,2 |
| P18_5W | NON_PERDE | 93,3 | 55,8 | 47,0 |
| P20_4W | NON_PERDE | 12,4 | 5,8 | 4,9 |
| P22_0B | NON_PERDE | 95,1 | 47,7 | 38,9 |
| P22_1W | NON_PERDE | 14,4 | 7,0 | 5,9 |
| P22_2W | NON_PERDE | 41,0 | 15,4 | 12,5 |
| P16_4B | PERDE_INDIZIO | 19,2 | 19,0 | 20,1 |
| P18_3B | PERDE_INDIZIO | 23,3 | 21,9 | 22,0 |
| P20_5W | PERDE_INDIZIO | 25,9 | 25,2 | 37,4 |
| P22_1B | PERDE_INDIZIO | 45,3 | 39,0 | 57,1 |

Lettura:

- Sulle **dimostrazioni di «non perde»** (quelle che servono alla soluzione) il guadagno è
  sistematico: da 1,1 a 2,7 volte con ×1,5 (media geometrica 1,7 su 11 lavori), da 1,1 a 3,3
  volte con ×2 (media 1,9); P18_0W, che un lavoro da 10^8 non chiudeva, si chiude con 36–42
  milioni.
- Sulle posizioni perse per l'obiettivo (dove la ricerca deve arrivare a `PERDE_INDIZIO`)
  ×1,5 è neutro (da 1,01 a 1,16 volte meglio), ×2 a volte peggiora (fino a 1,45 volte).
- Troppa spinta (×3) rovina: la ricerca insegue i cambi anche quando non reggono.
- ε = 1/2 non aiuta (conferma ε = 1/4).
- A 24 pezzi nessuna variante risolve un lavoro in 10^8 espansioni: il dispositivo sposta
  la soglia di una mezza tacca, non cambia l'ordine di grandezza.

**Secondo giro: lo stesso per il numero di confutazione** (lavoro **36702**, cpu04, stessi 52
lavori). `--lab-pezzi-dn a/b` moltiplica allo stesso modo il numero di confutazione: anche
una confutazione «secondo gli indizi» (l'avversario deve portare la partita dentro il
database) costa di più quanti più pezzi restano.

| Variante (`--lab-pezzi` / `--lab-pezzi-dn`) | Risolti su 52 | `NON_PERDE` | `PERDE_INDIZIO` | Espansioni sui 15 lavori risolti anche da `racc` (515 M per `racc`) | Media geometrica del rapporto con `racc`: tutti / `NON_PERDE` / `PERDE_INDIZIO` | Risolti in più |
|---|---:|---:|---:|---:|---|---|
| `racc` (nessuna) | 15 | 11 | 4 | 515 M | 1,00 | — |
| 3/2 / — | 16 | 12 | 4 | 339 M | 1,51 / 1,72 / 1,06 | P18_0W |
| 2/1 / — | 16 | 12 | 4 | 348 M | 1,55 / 1,91 / 0,86 | P18_0W |
| **3/2 / 3/2** | 17 | 12 | 5 | **297 M** | **1,76 / 1,85 / 1,54** | P18_0W, P16_2B |
| 3/2 / 2/1 | 18 | 13 | 5 | 345 M | 1,53 / 1,61 / 1,33 | P18_0W, P20_2B, P22_2B |
| 2/1 / 3/2 | 17 | 13 | 4 | 296 M | 1,75 / 1,88 / 1,42 | P18_0W, **P24_0B** |
| **2/1 / 2/1** | **19** | 13 | 6 | 344 M | 1,57 / 1,78 / 1,11 | P18_0W, P16_2B, P16_3W, **P24_0B** |

Nessuna variante perde un lavoro che `racc` risolve. Con il fattore anche sul numero di
confutazione le posizioni perse non peggiorano più, anzi migliorano; e per la prima volta
**un lavoro solo chiude una posizione a 24 pezzi** (P24_0B: `NON_PERDE` con 76–80 milioni di
espansioni, certificato `VALIDO`). Due bersagli che il gestore non chiudeva in tre minuti
(P16_2B, P16_3W: 3.2) risultano in realtà **persi** per l'obiettivo (`PERDE_INDIZIO` con
70–93 milioni di espansioni): erano difficili perché andavano confutati, non dimostrati.

Le differenze fra le quattro varianti con i due fattori sono di uno o due lavori su 52 e di
±15% sulle espansioni: non bastano a sceglierne una su questo insieme, che è anche quello
su cui sono state provate. Per questo la scelta è stata rimandata a una scala nuova, mai
usata prima (sotto).

**Giudizio su una scala tenuta da parte** (lavoro **36706**, cpu04). Una scala nuova, stessi
comandi e altri semi (`campiona-gioco` con semi 222414–222424), mai usata per scegliere
nulla: 6 posizioni per gradino da 14 a 24 pezzi, due obiettivi, **tutti** i 72 lavori (anche
i facili), 10^8 espansioni (`solver/tests/scala_tenuta_da_parte.txt`). Regola fissata prima:
più risolti; a parità, meno espansioni sui comuni. 88 certificati, tutti `VALIDO`.

| Variante | Risolti su 72 | `NON_PERDE` | `PERDE_INDIZIO` | Espansioni sui lavori risolti anche da `racc` | Media geometrica del rapporto sui comuni da almeno 10^6 espansioni: tutti / `NON_PERDE` / `PERDE_INDIZIO` | In più | In meno |
|---|---:|---:|---:|---:|---|---|---|
| `racc` | 37 | 28 | 9 | — | 1,00 | — | — |
| **3/2 e 3/2** | **39** | 30 | 9 | 615 → **374 M** su 37 | **1,51 / 1,57 / 1,35** (21 lavori) | Q18_1W, Q22_5B | nessuno |
| 2/1 e 2/1 | 38 | 30 | 8 | 556 → 313 M su 36 | 1,66 / 1,83 / 1,25 (20 lavori) | Q18_1W, Q22_5W | Q22_2B |

Per gradino, risolti `racc` / `3/2 e 3/2`: 14 pezzi 11 / 11, 16 pezzi 9 / 9, 18 pezzi 8 / 9,
20 pezzi 6 / 6, 22 pezzi 3 / 4, 24 pezzi 0 / 0 (su 12 ciascuno).

**Scelta: `--lab-pezzi 3/2 --lab-pezzi-dn 3/2`.** È la variante con più risolti sulla scala
tenuta da parte e l'unica che in nessuno dei due insiemi perde un lavoro risolto dalle
opzioni di prima; riduce le espansioni di circa una volta e mezza (1,5–1,8 secondo
l'insieme e la misura). La variante 2/1 e 2/1 è un po' più veloce sulle dimostrazioni e un
po' meno sicura sulle confutazioni. È un guadagno vero e confermato su dati nuovi, ma è un
fattore 1,5, non un cambio di scala: a 24 pezzi un lavoro da 10^8 resta quasi sempre
insufficiente (con la variante scelta nessuno dei 24 lavori a 24 pezzi dei due insiemi si
chiude; con 2/1 uno solo, P24_0B).

**Rischi.** (1) I due fattori sono stati provati solo a 3/2 e 2/1; la soglia è fissa a 10
pezzi. (2) Il dispositivo spinge a semplificare: in posizioni dove l'unica difesa è *non*
cambiare potrebbe ritardare la mossa giusta (nei due insiemi non ha mai fatto perdere un
lavoro, con 3/2). (3) Dentro il gestore va usato insieme alla grana grossa: da solo, con la grana fine, ha perso un bersaglio su tre (sezione 6.1).

## 6. La grana della divisione e la guida per pezzi dentro il gestore

### 6.1 I gradini duri da 14 a 18 pezzi, otto minuti per bersaglio (lavori 36714 e 36717)

Quattro bersagli che né un lavoro da 10^8 espansioni né il gestore in tre minuti
chiudevano (3.2). Nodo cpu05 senza altri lavori (carico all'inizio 0,13; fra una corsa
e l'altra da 0,4 a 13, coda della corsa precedente dello stesso lavoro). Due cose cambiate
una per volta, quattro combinazioni:

- **guida**: opzioni raccomandate («prima») oppure più `--lab-pezzi 3/2 --lab-pezzi-dn 3/2`;
- **grana**: budget massimo di un lavoro 32 B0 e divisione sempre («fine», com'era)
  oppure 256 B0 con `--dividi utile` («grossa»).

Tutte con resoconto leggero e `--perdite indizio`.

Tempo in secondi fino al certificato della radice (– = non chiuso in 480 secondi):

| Bersaglio | grana fine, guida di prima | grana fine, guida per pezzi | grana grossa, guida di prima | **grana grossa, guida per pezzi** |
|---|---:|---:|---:|---:|
| P14_0W | – | – | – | – |
| P16_0W | 390 | – | 254 | **269** |
| P16_1B | – | 477 | – | **214** |
| P18_4W | 296 | 222 | 260 | **208** |

Lavori, espansioni e CPU delle stesse corse:

| Bersaglio | Configurazione | Lavori | Espansioni | di cui rifatte | CPU lavoratori (s) | Slot liberi | Sessioni sospese (n / GiB) | Picco di memoria PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P16_0W | fine, prima | 116 | 720 M | 22% | 1 185 | 89% | 18 / 14,4 | 32 |
| | fine, pezzi | 306 | 1 720 M (non chiuso) | 6% | 2 962 | 74% | 32 / 20,9 | 54 |
| | grossa, prima | 102 | 568 M | 28% | 1 003 | 84% | 18 / 14,4 | 39 |
| | grossa, pezzi | 90 | 481 M | 32% | 891 | 86% | 15 / 21,6 | 39 |
| P16_1B | fine, prima | 195 | 1 170 M (non chiuso) | 17% | 2 002 | 84% | 18 / 13,4 | 24 |
| | fine, pezzi | 165 | 900 M | 17% | 1 549 | 88% | 16 / 10,0 | 27 |
| | grossa, prima | 136 | 1 310 M (non chiuso) | 15% | 1 981 | 84% | 18 / 21,0 | 47 |
| | grossa, pezzi | 109 | 508 M | 30% | 930 | 84% | 16 / 9,5 | 31 |
| P18_4W | fine, prima | 398 | 1 600 M | 8% | 2 614 | 66% | 43 / 18,9 | 38 |
| | fine, pezzi | 264 | 919 M | 9% | 1 635 | 68% | 31 / 16,0 | 32 |
| | grossa, prima | 196 | 1 050 M | 31% | 1 719 | 73% | 30 / 20,9 | 51 |
| | grossa, pezzi | 175 | 728 M | 33% | 1 352 | 74% | 26 / 17,0 | 47 |
| P14_0W | tutte e quattro | 135–209 | 1 140–1 250 M (non chiuso) | 9–20% | 2 235–2 364 | 79–81% | ≤ 33 / 27,9 | ≤ 63 |

Tutti i certificati `VALIDO` in una cartella con la sola chiusura.

Lettura:

- **La combinazione grana grossa + guida per pezzi è l'unica che chiude tre bersagli su
  quattro**, ed è la più veloce o a un soffio dalla più veloce su ciascuno. Rispetto alla
  configurazione «fine, prima» (che è `nuovo` delle sezioni 3 e 4): P16_0W da 390 a 269
  secondi (1,45 volte), P18_4W da 296 a 208 (1,42 volte), P16_1B da non chiuso in 480
  secondi a 214 (più di 2,2 volte); CPU dei lavoratori da 1,3 a più di 2,2 volte minore.
- **La grana grossa aiuta sempre o non nuoce** (con la guida di prima: 390 → 254, 296 →
  260; con la guida per pezzi: non chiuso → 269, 477 → 214, 222 → 208). Meno divisioni
  vuol dire meno lavoro rifatto dai figli: i lavori scendono da 116–398 a 90–196.
- **La guida per pezzi da sola, con la grana fine, non è affidabile nel gestore**: aiuta
  su due bersagli e ne perde uno (P16_0W non chiuso). Con la grana grossa aiuta su due
  (uno dei quali altrimenti non si chiude) e costa il 6% sul terzo. È raccomandata
  **insieme** alla grana grossa, non da sola.
- **Prezzo della grana grossa**: la quota di espansioni rifatte sale dal 6–22% al 28–33%
  (catene più lunghe ripartono da capo quando superano la tabella della catena: è il
  punto 2 della sezione 9), e la memoria di picco sale (fino a 63 GiB PSS sui 28 processi,
  contro 47). Sta nel modello di memoria della sezione 7.
- P14_0W resta fuori portata in otto minuti con ogni combinazione (1,2 miliardi di
  espansioni): è il caso dei finali non coperti dal database (sezione 9, punto 5).
- Gli slot liberi restano fra il 73% e l'89%: nessuna di queste scelte tocca il limite di
  fondo (4.6), cioè che il cammino critico è una catena su un core.

### 6.2 Fin dove arriva: 20 e 22 pezzi, 20–25 minuti su 28 core (lavoro 36716)

Due bersagli che un lavoro da 10^8 espansioni non chiude, con la guida per pezzi,
resoconto leggero, `--perdite indizio`, `--dividi utile`, e le due grane. Nodo cpu04 senza
altri lavori (carico all'inizio 0,02; durante le corse 17–27, cioè i 28 lavoratori).

| Bersaglio | Grana | Esito | Tempo (s) | Lavori | Espansioni | di cui rifatte | CPU lavoratori (s) | Slot liberi | Sessioni sospese (n / GiB) | Sessioni abbandonate per memoria | Picco PSS (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W (20 pezzi) | 32 B0 | non chiuso in 20 minuti | 1 213 | 1 075 | 14,0 miliardi | 19% | 26 421 | 17% | 132 / 114,8 | 314 | 155 |
| | 256 B0 | non chiuso in 20 minuti | 1 219 | 349 | 15,7 miliardi | 42% | 28 074 | 4% | 17 / 22,1 | 79 | 176 |
| P22_3B (22 pezzi) | 32 B0 | non chiuso in 25 minuti | 1 510 | 1 052 | 16,2 miliardi | 23% | 28 772 | 28% | 121 / 99,0 | 292 | 150 |
| | 256 B0 | non chiuso in 25 minuti | 1 517 | 403 | 21,1 miliardi | 43% | 36 996 | 2% | 19 / 15,0 | 104 | 159 |

Lettura (è un risultato negativo sulla portata, e va detto così):

- **A 20–22 pezzi il sistema non chiude questi bersagli in 20–25 minuti su 28 core**, con
  nessuna delle due grane, dopo 14–21 miliardi di espansioni. Nei gradini da 16–18 pezzi
  il gestore chiude con 0,5–1 miliardo (6.1): questi due bersagli (scelti fra quelli
  che un lavoro non chiude) costano più di quindici volte tanto, e non so quanto di più,
  perché nessuna corsa è arrivata in fondo. La scala
  di 1.2 (un lavoro solo) diceva la stessa cosa: 10 gradini risolti su 12 a 18 pezzi, 3 e
  4 su 12 a 20 e 22, nessuno a 24.
- **Qui i core non restano fermi** (slot liberi 2–4% con la grana grossa, 17–28% con la
  fine): a questa scala il fronte è più largo dei core, e il limite non è il
  parallelismo ma il lavoro totale. Il fattore 1 della sezione 9 (ricerca parallela
  dentro il lavoro) vale quindi per i bersagli fino a 18 pezzi e per i sottoproblemi
  stretti; per quelli grandi contano i fattori che riducono le espansioni (guida, lavoro
  rifatto, finali non coperti).
- **Il lavoro rifatto con la grana grossa è il 42–43%** (19–23% con la fine): quasi metà
  delle espansioni rifà cose già fatte da una catena precedente dello stesso nodo o da
  una sessione abbandonata. Tolto il rifatto, le due grane hanno fatto circa lo stesso
  lavoro nuovo (9–12 miliardi). È lo spreco misurato più grosso rimasto (sezione 9, punto
  2; vedi anche 6.3).
- **Memoria: è al limite.** Con la grana grossa il picco è 176 GiB (PSS dei 28 processi
  più le sessioni), con `--memoria-gb 180` in un lavoro da 190 GB; il gestore ha
  abbandonato 79–104 sessioni per restare sotto la soglia (con la grana fine: 292–314
  abbandoni, e fino a 132 sessioni sospese per 115 GiB). Nessun processo è stato ucciso
  per memoria, ma il margine è di pochi GiB: per una corsa lunga la soglia va abbassata
  (sezione 7).

### 6.3 Catene più lunghe: meno lavoro rifatto, più memoria (lavori 36722 e 36724)

Una prova a costo zero sul lavoro rifatto, con le opzioni che esistono già. Con
`--catena 4` un nodo fa catene di fattore 4 (budget b, 2b, 4b con una tabella per 4b;
poi 8b, 16b, 32b da capo con una tabella più grande; poi 64b, 128b, 256b da capo). Con
`--catena 16` le ripartenze da capo scendono da due a una; con `--catena 0` c'è una
catena sola fino al budget massimo, con la tabella dimensionata fin dal primo lavoro per
256 B0 (4 GiB). Configurazione «grana grossa, guida per pezzi» di 6.1, nodo cpu04 senza
altri lavori (carico all'inizio 3,7: coda del lavoro precedente).

| Bersaglio | Catena | Tempo (s) | Lavori | Espansioni | di cui rifatte | CPU lavoratori (s) | Sessioni sospese (n / GiB) | Abbandoni per memoria | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P16_0W | 4 (36719, 36714) | 242, 269 | 90 | 481 M | 32% | 860 | 11 / 16,7 | 0 | 39 |
| | 16 | 206 | 89 | 366 M | 13% | 627 | 17 / 13,4 | 0 | 36 |
| | 0 | **175** | 96 | 364 M | 0% | 691 | 16 / 55,9 | 0 | 69 |
| P16_1B | 4 (36719, 36714) | 209, 214 | 109 | 508 M | 30% | 925 | 15 / 10,0 | 0 | 32 |
| | 16 | 174 | 116 | 561 M | 27% | 1 079 | 22 / 16,1 | 0 | 49 |
| | 0 | **143** | 117 | 405 M | 0% | 795 | 16 / 65,0 | 0 | 93 |
| P18_4W | 4 (36719, 36714) | 212, 208 | 175 | 728 M | 33% | 1 365 | 26 / 17,0 | 0 | 48 |
| | 16 | 189 | 172 | 624 M | 18% | 1 196 | 30 / 37,8 | 0 | 56 |
| | 0 | **163** | 172 | 549 M | 7% | 1 237 | 28 / 116,1 | 39 | 133 |

Tutti i certificati `VALIDO` in una cartella con la sola chiusura. Le corse con catena 4
sono sull'altro nodo (cpu05); fra i due nodi la differenza misurata è entro il 3% (4.6).

Lettura:

- **Senza lavoro rifatto il tempo scende di 1,3–1,46 volte** (242 → 175, 209 → 143, 212 →
  163 secondi) e le espansioni di 1,25–1,33 volte. È la conferma diretta del punto 1
  della sezione 9: il lavoro rifatto è spreco vero, non un artefatto del conteggio.
- **Il prezzo è la memoria**: ogni sessione sospesa tiene una tabella da 4 GiB (16
  sessioni = 56–65 GiB; 28 sessioni = 116 GiB con 39 abbandoni e un picco di 133 GiB),
  contro 10–17 GiB con catena 4.
- `--catena 16` è una via di mezzo: 1,1–1,2 volte, memoria quasi invariata.
**La stessa prova a 20 pezzi** (lavoro 36724, P20_0W, 20 minuti, nodo cpu04 senza altri
lavori, carico all'inizio 1,7):

| Catena | Esito | Lavori | Espansioni | di cui rifatte | Slot liberi | Sessioni sospese (n / GiB) | Abbandoni per memoria | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 4 (36716) | non chiuso | 349 | 15,7 miliardi | 42% | 4% | 17 / 22,1 | 79 | 176 |
| 16 | non chiuso | 345 | 15,7 miliardi | 44% | 3% | 17 / 34,1 | 108 | 178 |
| 0 | non chiuso | 337 | 14,8 miliardi | 44% | 3% | 31 / 128,0 | 141 | **182** |

- **A fronte pieno la lunghezza delle catene non cambia nulla: il rifatto resta al
  42–44%.** Con `--catena 0` non ci sono ripartenze da capo, eppure il rifatto è lo
  stesso: qui dunque viene dalle **sessioni abbandonate per memoria** (79–141 per corsa),
  non dalle catene. Una sessione sospesa è un processo fermo con la sua tabella; quando
  la memoria finisce il gestore la abbandona e quel lavoro va rifatto.
- Con `--catena 0` il picco è **182 GiB, sopra la soglia `--memoria-gb 180`** (la soglia
  è una stima) e a 8 GB dal limite del lavoro. Nessun processo è stato ucciso, ma non è
  una configurazione da corsa lunga.
- Conclusione: `--catena 0` (o 16) conviene quando il bersaglio lascia memoria libera
  (fino a 18 pezzi: 1,3–1,46 volte); a fronte pieno non dà nulla e rischia la memoria.
  La configurazione raccomandata resta `--catena 4`.

## 7. Prima e dopo, configurazione raccomandata, memoria

### 7.1 Il confronto finale (lavoro 36719)

Nodo cpu05 senza altri lavori (carico all'inizio 1,1: coda del lavoro precedente, finito
un minuto prima; fra una corsa e l'altra da 1 a 14, sempre coda della corsa precedente).

- **base**: il risolutore com'era prima di questo passaggio (commit `984fc63`), con la
  configurazione raccomandata allora: politica pn, finestra 168, catene di fattore 4,
  budget massimo 32 B0, ogni tentativo riferisce per intero.
- **finale**: il risolutore della copia di lavoro con la configurazione di 7.3.

**Mini-pilota** (ordine base, finale, finale, base; i quattro bersagli che si chiudono):

| Bersaglio | Tempo base (s) | Tempo finale (s) | Espansioni base | Espansioni finale | CPU base (s) | CPU finale (s) |
|---|---:|---:|---:|---:|---:|---:|
| l1 | 13 / 13 | 7 / 7 | 19,3 M / 20,9 M | 15,9 M | 54 / 58 | 29 / 29 |
| l3 | 5 / 5 | 6 / 6 | 10,9 M | 15,3 M | 20 / 21 | 29 / 29 |
| x1 | 14 / 14 | 13 / 13 | 31,9 M / 33,9 M | 34,1 M | 87 / 91 | 62 / 62 |
| x2 | 6 / 6 | 7 / 7 | 25,4 M | 24,2 M | 58 / 59 | 44 / 44 |
| somma | 38 / 38 | 33 / 33 | 87,5 M / 91,1 M | 89,5 M | 219 / 229 | 164 / 164 |

Le due ripetizioni coincidono al secondo. CPU per espansione: da 1,88–2,79 a 1,80–1,88
microsecondi. Sono bersagli da pochi secondi: il guadagno è il 13% del tempo e il 27%
della CPU, con l3 e x2 un secondo più lenti.

**`l2`** (il bersaglio che non si chiudeva): `PERDE_INDIZIO` in **5 secondi**, 55 lavori,
25,3 milioni di espansioni, due volte uguale. Prima: non chiuso dopo ore (lavori 36644 e
36687 della diagnosi di partenza), perché il sistema provava a certificare una sconfitta.
Non è un certificato: è la risposta «secondo gli indizi è persa, non provo a dimostrare
il contrario» (2.1).

**Scala** (per ogni bersaglio prima base, poi finale; tempo limite fra parentesi):

| Bersaglio | Base: tempo (s) | Finale: tempo (s) | Rapporto | Base: lavori, espansioni, CPU (s) | Finale: lavori, espansioni, CPU (s) |
|---|---:|---:|---:|---|---|
| P16_0W (480) | 404 | 242 | 1,67 | 117, 720 M, 1 467 | 90, 481 M, 860 |
| P16_1B (480) | non chiuso | 209 | > 2,3 | 169, 1 040 M, 2 138 | 109, 508 M, 925 |
| P18_4W (480) | 318 | 212 | 1,50 | 404, 1 600 M, 3 219 | 175, 728 M, 1 365 |
| P18_5W (240) | 150 | 102 | 1,47 | 288, 975 M, 2 609 | 254, 688 M, 1 385 |
| P22_0B (240) | 159 | 88 | 1,81 | 161, 634 M, 1 393 | 125, 345 M, 694 |
| P18_2B (240) | non chiuso | 172 | > 1,4 | 52, 186 M, 360 | 36, 111 M, 214 |
| P22_2W (240) | 93 | 52 | 1,79 | 153, 613 M, 1 387 | 119, 314 M, 596 |
| **P18_0W** (180) | 94 | **145** | **0,65** | 213, 696 M, 1 847 | 203, 748 M, 1 412 |
| P16_2B (180) | non chiuso | non chiuso | – | 46, 112 M, 195 | 39, 111 M, 183 |
| P16_3W (180) | non chiuso | non chiuso | – | 106, 267 M, 512 | 74, 170 M, 295 |

Tutti i certificati `VALIDO` in una cartella con la sola chiusura.

Lettura:

- **Sette bersagli su dieci migliorano, da 1,5 a più di 2,3 volte** nel tempo (due di
  questi prima non si chiudevano nel tempo dato) e da 1,3 a 2,4 volte nella CPU.
- **Uno peggiora: P18_0W, da 94 a 145 secondi** (0,65). Va detto chiaro: la
  configurazione finale non è migliore su ogni bersaglio. La scomposizione è in 7.2.
- **Due non si chiudono né prima né dopo** (P16_2B e P16_3W): sono posizioni che un
  lavoro solo con la guida per pezzi dichiara `PERDE_INDIZIO` (sezione 5); il gestore,
  partendo dalla profondità 2, non ci arriva in tre minuti e tiene fermi il 92–96% dei
  core. Resta aperto (sezione 9).
- Media geometrica del rapporto sugli otto bersagli che almeno una delle due chiude,
  contando i due «non chiuso» della base al tempo limite (quindi per difetto): **1,5
  volte**.
- **Dispersione.** La macchina logica è deterministica: le corse `finale` di P16_0W,
  P16_1B e P18_4W decidono gli stessi lavori e le stesse espansioni delle corse «grana
  grossa, guida per pezzi» del lavoro 36714 (90, 109, 175 lavori). I tempi delle due
  esecuzioni: 242 e 269, 209 e 214, 212 e 208 secondi: dal 2% al 10% (la corsa da 269
  partiva con carico 13 lasciato dalla corsa precedente). Fra i due nodi, 4.6: entro il
  3%. I rapporti sopra sono quindi ben oltre il rumore, il guadagno del mini-pilota
  (13%) è poco sopra.

### 7.2 Il bersaglio che peggiora: è la guida per pezzi (lavoro 36723)

P18_0W, le quattro combinazioni di 6.1, nodo cpu05 senza altri lavori (carico all'inizio
4,7, coda del lavoro precedente):

| Configurazione | Tempo (s) | Lavori | Espansioni | CPU lavoratori (s) | Slot liberi |
|---|---:|---:|---:|---:|---:|
| grana fine, guida di prima (`nuovo`) | 74 | 213 | 696 M | 1 234 | 28% |
| grana grossa, guida di prima | 75 | 213 | 696 M | 1 239 | 30% |
| grana fine, guida per pezzi | 157 | 242 | 927 M | 1 702 | 57% |
| grana grossa, guida per pezzi (= `finale`) | 144 | 203 | 748 M | 1 419 | 56% |

(Ripetibilità: `nuovo` 74 secondi qui, 75 nel lavoro 36705 e 75 nel 36712; `finale` 144
qui e 145 nel 36719.)

La grana non c'entra (nessun nodo arriva al budget massimo: stessi 213 lavori). **È la
guida per pezzi che su questo bersaglio raddoppia il tempo**, pur facendo quasi lo
stesso numero di espansioni: cambia l'ordine in cui il gestore vede chiudersi i nodi, e
i core liberi salgono dal 28% al 57%. È lo stesso bersaglio che un lavoro solo chiude
soltanto *con* la guida per pezzi (42 milioni di espansioni, contro oltre 100 senza).

Bilancio della guida per pezzi dentro il gestore, a parità di grana (6.1 e qui): aiuta
molto su P16_1B (non chiuso → 214 secondi) e su P18_4W (260 → 208), costa il 6% su
P16_0W e **il doppio su P18_0W**. In media geometrica su questi quattro è circa pari
(1,1 per difetto); sui lavori singoli vale 1,5 (sezione 5). La raccomando ancora, perché
i due bersagli che fa chiudere contano più del tempo perso su uno che si chiude
comunque, ma è **il pezzo meno solido della configurazione**: chi vuole il comportamento
più prevedibile la toglie e tiene il resto.

### 7.3 Configurazione raccomandata

```
dama_gestore crea ... --politica pn --finestra 168 --continuazione si --catena 4 \
    --resoconto leggero --perdite indizio --dividi utile \
    --budget <B0> --budget-max <256 B0> \
    --opzioni-lavoratore "<opzioni raccomandate> --mib-tabella-max 4096 --lab-pezzi 3/2 --lab-pezzi-dn 3/2"
dama_gestore esegui ... --esecutore servizio --processi 28 --sessioni 400 --memoria-gb 160
```

È la configurazione `finale` di 7.1, con una sola differenza non misurata: `--memoria-gb
160` invece di 180 (vedi 7.4).

| Scelta | Quanto è solida | Dove è misurata |
|---|---|---|
| `--resoconto leggero` | solida: stesse decisioni, CPU per espansione −15% / −32% | 3 |
| `--perdite indizio` | solida per la radice (`l2`: da non chiuso a 5 secondi); non certifica la sconfitta | 2.1, 7.1 |
| `--dividi utile` con budget massimo 256 B0 | solida fino a 18 pezzi: sempre meglio o pari (1,1–1,5 volte); a 20–22 pezzi né meglio né peggio, ma memoria al limite | 6.1, 6.2 |
| `--lab-pezzi 3/2 --lab-pezzi-dn 3/2` | **irregolare dentro il gestore**: due bersagli chiusi in più o più veloci, uno al 6% in meno, uno a metà velocità; 1,5 volte sui lavori singoli. Da tenere solo insieme alla riga precedente | 5, 6.1, 7.2 |
| `--catena 4` | invariata. `--catena 0` dà 1,3–1,46 volte fino a 18 pezzi se c'è memoria libera; a fronte pieno nulla, e supera la soglia di memoria | 6.3 |
| `--eredita`, `--speculazione` | spente | 4.5, 8 |

### 7.4 Modello di memoria per 28 lavoratori

Per lavoratore attivo, con le opzioni raccomandate:

- tabella: 24 byte per espansione del budget della catena, arrotondata a 16 MiB, al più
  `--mib-tabella-max` = 4 096 MiB (raggiunti da 1,8 × 10^8 espansioni in su, cioè dalle
  ultime catene con budget massimo 256 B0);
- archivio: cresce con il lavoro, al più `--mib-archivio` = 2 048 MiB;
- il resto (database in sola lettura condiviso fra i processi, pila, strutture): decimi
  di GiB.

Quindi un lavoro al budget massimo occupa fino a circa 6 GiB, e **28 lavori tutti al
massimo fino a circa 170 GiB**, a cui si aggiungono le sessioni sospese (processi fermi
con la loro tabella: 0,1–1,5 GiB l'una con la grana grossa nelle misure, fino a 4 GiB
nel caso peggiore). Il gestore tiene il totale sotto `--memoria-gb`: ritarda i lanci e
abbandona le sessioni sospese (che poi vanno rifatte).

Misure (PSS di tutti i processi, massimo durante la corsa):

| Caso | Slot occupati | Sessioni sospese (n / GiB) | Abbandoni per memoria | Picco (GiB) |
|---|---:|---:|---:|---:|
| mini-pilota, finale (36719) | 21–37% | ≤ 13 / 2,3 | 0 | ≤ 6 |
| scala 16–22 pezzi, finale, 1–4 minuti (36719) | 4–57% | ≤ 36 / 29 | 0 | ≤ 55 |
| gradini duri, grana grossa, 8 minuti (36714) | 14–26% | ≤ 26 / 27,9 | 0 | ≤ 63 |
| 20–22 pezzi, grana grossa, 20–25 minuti (36716) | 96–98% | ≤ 19 / 22 | 79–104 | **176** |
| 20–22 pezzi, grana fine, 20–25 minuti (36716) | 72–83% | ≤ 132 / 115 | 292–314 | 155 |

Il modello regge: a fronte pieno la grana grossa arriva a 176 GiB, cioè alla soglia
`--memoria-gb 180` usata nelle misure. **È troppo vicino al limite del lavoro (190 GB)**:
nessun processo è stato ucciso, ma per una corsa lunga raccomando `--memoria-gb 160`
(costa qualche abbandono in più) oppure `--mib-tabella-max 3072` (28 × 5 GiB = 140 GiB).
Nessuna delle due varianti è stata misurata.

## 8. Provato e scartato (risultati negativi)

| Che cosa | Misura | Esito | Che fine ha fatto |
|---|---|---|---|
| Archivio condiviso fra i lavori (i risultati dimostrati da un lavoro visibili agli altri) | 4.2, lavoro 36697: le espansioni scenderebbero di 1,00–1,19 volte in orizzontale e 1,00–1,29 in verticale | troppo poco per un magazzino condiviso | non costruito; resta lo strumento di misura `manager/bench/condivisione.py` |
| Eredità (`crea --eredita si`) | 4.5, lavoro 36705: tempo fra −13% e +2%, CPU fra −2% e −17% | guadagno piccolo, mai una perdita di rilievo | **resta come opzione, spenta**, fuori dalla configurazione raccomandata: è provata dalla rete (modo `pn_eredita`) ma costa disco e una riga di registro per lavoro. Se si vuole meno codice da mantenere è la prima cosa da togliere |
| Speculazione (`--speculazione si`, opzione che esisteva già) | 4.5, lavoro 36705: da 5 a 7 volte i lavori, il doppio della CPU, tempi +10% / +40% | negativo | resta spenta (nessuna modifica al codice) |
| Solo le K mosse migliori (`crea --alternative K`) | 4.6, lavori 36710 e 36712: CPU da 3 a 6 volte minore, ma tempo peggiore su 3 bersagli su 4 e un bersaglio non chiuso | negativo sul tempo; in una corsa con il fronte pieno coincide con l'ordine che c'è già | **tolta dal codice** |
| Un lavoro solo dalla radice (`--profondita 0`, catena unica) | 4.6, lavoro 36710 | pari a 28 core sui bersagli che stanno in un lavoro, ma un bersaglio non chiuso | è una configurazione, non codice: non raccomandata come regola, è la misura di quanto vale oggi il parallelismo |
| Guida per pezzi più forte (`--lab-pezzi 3/1`) | 5, lavoro 36698: 10 risolti su 52 contro 15 di partenza | negativo | il valore non è raccomandato; l'opzione accetta qualunque rapporto |
| ε = 1/2 invece di 1/4 | 5, lavoro 36698: 14 risolti contro 15 | negativo | nessuna modifica |
| Guida per pezzi da sola, con il budget massimo a 32 B0 | 6.1, 7.2, lavori 36714 e 36723: su quattro bersagli due meglio, uno non chiuso, uno a metà velocità | irregolare | raccomandata solo insieme al budget massimo a 256 B0, e segnalata come il pezzo meno solido (7.3) |
| Una catena sola per nodo (`--catena 0`) a fronte pieno | 6.3, lavoro 36724: stesso lavoro rifatto (44%), picco di memoria 182 GiB | negativo a 20 pezzi (positivo fino a 18: 1,3–1,46 volte) | è una configurazione, non codice: non raccomandata |
| Guida per pezzi 2/1 (anche sul numero di confutazione) | 5, lavori 36702 e 36706: pari a 3/2 sull'insieme di lavoro, un lavoro perso sull'insieme tenuto da parte | scartata a favore di 3/2 | resta un valore dell'opzione |

## 9. Che cosa resta: i prossimi fattori, in ordine di grandezza stimata

Premessa onesta: i fattori di questo passaggio (1,5 volte sui bersagli della scala, il
caso `l2` risolto) non spostano la soglia dei pezzi. Il costo sale di più di quindici
volte fra i gradini duri da 16–18 pezzi e quelli da 20–22 (6.2): nessuno dei punti qui
sotto, da solo, vale tanto. Li elenco per quello che le misure permettono di dire.

1. **Non rifare il lavoro.** È lo spreco misurato più grosso rimasto, ed è dove andrei
   per primo. Le espansioni rifatte sono il 28–33% sui gradini duri con la configurazione
   raccomandata (6.1) e il **42–44% a 20 pezzi** (6.2, 6.3). Hanno due cause distinte, e
   le misure le separano:
   - *le catene che ripartono da capo* (la tabella è dimensionata per l'ultimo budget
     della catena, la catena dopo ricomincia): contano fino a 18 pezzi, dove toglierle
     vale 1,3–1,46 volte (6.3, `--catena 0`), ma oggi si possono togliere solo dando a
     ogni lavoro una tabella da 4 GiB. Il rimedio vero è una tabella che raddoppia sul
     posto a espansioni fissate (ogni voce resta nel suo secchio o va nel gemello; le
     voci bloccate sullo stack si risistemano all'uscita): una catena sola per nodo, con
     la memoria proporzionata al lavoro fatto. Il lavoro da capo farebbe gli stessi
     raddoppi agli stessi punti, quindi «continuare è come ricominciare» resterebbe.
   - *le sessioni abbandonate per memoria*: a fronte pieno sono loro quasi tutto il
     rifatto (6.3: stessa quota con e senza ripartenze). Una sessione sospesa tiene
     ferma una tabella intera in attesa che il gestore decida se continuarla. I rimedi
     possibili: non sospendere (il lavoratore riferisce e prosegue finché il gestore non
     lo ferma: quasi tutti i tentativi non risolti vengono continuati), oppure rendere
     la sospensione economica (tabella in un file mappato che il sistema può scaricare
     su disco). Richiede di rivedere come la sequenza fissa consuma gli esiti.
   Guadagno atteso: da 1,3 a 1,8 volte (il rifatto di oggi), a ogni scala. Criterio di
   uscita: stessa rete verde, «rifatte» sotto il 10% nelle corse di 6.1, 6.2 e 6.3, picco
   di memoria sotto la soglia.
2. **Ricerca parallela dentro un lavoro (memoria condivisa).** Sui bersagli fino a 18
   pezzi il gestore lascia fermi dal 43% al 97% dei 28 core (3.2, 4.5, 6.1, 7.1); su
   bersagli che stanno in un lavoro **un core solo fa lo stesso tempo di 28** (4.6);
   dividere costa da 1,3 a 3 volte le espansioni anche senza lavoro speculativo (4.6); e
   condividere i soli risultati dimostrati non aiuta (4.2), perché conta lo stato della
   ricerca sulle posizioni aperte. Per usare i core su una prova stretta servono più
   fili sulla **stessa tabella** (df-pn parallelo con numeri virtuali). Richiede tabella
   e archivio sicuri per più fili e una revisione dei risultati condizionali, che oggi
   vivono sullo stack di un solo lavoratore: è una riscrittura del cuore del lavoratore,
   non un intervento, e per questo non l'ho cominciata. Guadagno possibile: i core oggi
   fermi, cioè da 2 a 25 volte sui bersagli fino a 18 pezzi; quanto se ne ottiene
   davvero dipende da quanto la ricerca parallela spreca, e va misurato. **A 20–22 pezzi
   invece i core sono già tutti occupati** (6.2): lì questo punto aiuta solo perché un
   lavoro con una tabella sola spreca meno della divisione (il fattore 1,3–3 di 4.6).
   Criterio di uscita: un lavoro a N fili che chiude gli stessi bersagli della scala con
   certificati validi e un tempo almeno N/2 volte minore.
3. **Stime imparate dai lavori risolti.** `--lab-pezzi` è una regola a mano con un solo
   numero (i pezzi): vale 1,5 volte su un lavoro solo (sezione 5), ma dentro il gestore è
   irregolare (aiuta su due bersagli, ne perde due: 6.1, 7.2). I certificati dei lavori
   risolti dicono quanto è costata ogni posizione: sono i dati per tarare una stima del
   costo di prova con qualche caratteristica in più (pedine avanzate, dame, colonne
   bloccate, materiale non coperto dal database). È dove finora sono apparsi i fattori
   più grossi per riga di codice, ed è anche l'unico punto che può crescere con i pezzi.
4. **Le posizioni non coperte dal database a 11–14 pezzi.** Nei gradini bassi difficili
   (P14_0W: non chiuso con 1,2 miliardi di espansioni in ogni configurazione, 6.1) la
   ricerca passa il tempo in posizioni con al più 10 pezzi ma più di 5 per parte, o con
   11–14 pezzi e dame, dove il database non risponde e le linee diventano lunghissime.
   Un database dei finali sbilanciati, o una ricerca dedicata ai finali di dame,
   sposterebbe la soglia.
5. **Le posizioni perse secondo gli indizi sotto la radice.** P16_2B e P16_3W: un lavoro
   solo con la guida per pezzi le dichiara `PERDE_INDIZIO`, il gestore non ci arriva in
   tre minuti e tiene fermi il 92–96% dei core (7.1). La radice persa è risolta (2.1);
   la stessa cosa a profondità maggiore, lungo una linea stretta, no. Va insieme al
   punto successivo.
6. **Dividere in profondità lungo le linee obbligate.** Quando un lavoro lascia un solo
   figlio aperto per molte semimosse di fila, il punto dove conviene dividere è il primo
   nodo con più figli aperti. Il lavoratore può scrivere quella linea nel suo resoconto
   e il gestore inserirla tutta in una volta nel grafo superiore. Con `--dividi utile`
   oggi il nodo riceve lavori più lunghi su un core.
7. **Certificare le sconfitte**, se mai servisse: serve un database con le sconfitte
   certificate da ranghi, non la ricerca in modo `certo` (1.1).
8. **Il gestore a scala di campagna.** Restano i limiti già scritti in
   GESTORE_PER_IL_PILOTA §14 (costo per decisione lineare nel grafo, stato in memoria,
   Python), il blocco in testa della sequenza fissa con lavori molto lunghi (con il
   budget massimo a 256 B0 un lavoro dura minuti: la finestra va tenuta larga, o la
   sequenza resa libera), e il verificatore come servizio.

## Conclusioni

**Stato dei test sul codice finale** (lavoro 36715, cpu04, `solver/cluster_jobs/punta_03_rete.sh`):
`RETE VERDE`. Suite del risolutore 16 su 17: fallisce solo `ablazione_A`, come ammesso,
con i conteggi 16/20, 13/20, 13/20 negli strati k = 5 PERDE e 229/229 risolti con m = 1 e
m = 2. Suite del gestore: 9 modi su 9 senza fallimenti (i sette di prima più
`pn_leggero` e `pn_eredita`), compreso il test nuovo `punta`. ASan+UBSan: 5 test su 5.
Compilazione `-Wall -Wextra` senza avvisi. Dopo quel lavoro sono cambiati solo script
dei lavori sul cluster, liste di bersagli e documenti; nessun file di `solver/src`,
`manager/gestore` o dei test.

**Invarianti.** Ogni certificato accettato nelle corse di questo documento è passato dal
`dama_verify` non modificato (colonna «certificato altrove: VALIDO» di ogni tabella dei
file riportati). `--perdite indizio` non produce certificati: l'esito `PERDE_INDIZIO` è
dichiarato come tale nel rapporto, con codice di uscita 4. Le corse restano
riprendibili e la prova finale controllabile dai file (prove della rete: `interruzioni`,
`continuazione`, `punta` nei nove modi). Nessun file della base fidata è stato toccato.

**Rischi residui.**

1. **Memoria a fronte pieno.** Con la configurazione raccomandata il picco misurato è
   176 GiB su un lavoro da 190 GB (182 con `--catena 0`). Raccomando `--memoria-gb 160`,
   ma quella soglia non è stata misurata. È il rischio più concreto per una corsa lunga.
2. **La guida per pezzi è irregolare dentro il gestore**: un bersaglio su dieci è
   diventato più lento (0,65), per causa sua (7.2). Sui lavori singoli e sull'insieme
   tenuto da parte non ha mai fatto perdere un lavoro, ma è tarata su due insiemi di posizioni
   casuali, non su posizioni di partita.
3. **`--perdite indizio` si fida degli indizi**: una radice dichiarata persa secondo gli
   indizi non è dimostrata persa. È la scelta giusta per non buttare la corsa (2.1), ma
   va ricordato quando si legge l'esito.
4. **Il budget massimo a 256 B0 allunga i lavori** (minuti invece di decine di secondi):
   con la sequenza fissa un lavoro lungo in testa blocca il consumo degli esiti dietro di
   lui. Nelle misure la finestra a 168 è bastata; non è provato su corse di ore.
5. **Le misure sono su bersagli casuali della scala e su corse di minuti.** Dispersione
   dei tempi fra ripetizioni: 0–3% di norma, fino al 10% quando una corsa parte con il
   carico lasciato dalla precedente. Nessuna corsa di ore con la configurazione finale.
6. **Codice lasciato ma spento**: l'eredità degli archivi (`--eredita si`, con
   `--archivio-leggi` / `--archivio-scrivi` nel lavoratore) è provata dalla rete ma non
   raccomandata; se non la si vuole mantenere è da togliere per prima.
7. Il test `uccisioni_lavoratori` ora è esatto (uccide a processo fermo e controlla ogni
   caso); è passato in tutte le reti, ma un controllo che era instabile va tenuto
   d'occhio per qualche esecuzione ancora.

## Registro dei lavori sul cluster

Tutti lanciati con `scripts/cluster/sol_job.sh` (mai `ssh`, `qsub`, `qdel` diretti), con
`SOL_FULLDB=1`, il 14 e 15 novembre 2026. I file riportati stanno in
`_cluster/<etichetta>/<numero>/`. I lavori di tempo hanno girato sempre da soli sul loro
nodo; un lavoro di tempo e uno di conteggio non sono mai stati sullo stesso nodo.

| Numero | Etichetta, nodo | Script | Che cosa | Tempi usati? |
|---|---|---|---|---|
| 36693 | punta, cpu05 | `solver/cluster_jobs/punta_01_diagnosi.sh` | binari di partenza; `l2` dalla radice; scala 12–24 pezzi con un lavoro; mini-pilota di partenza | sì (nodo libero) |
| 36694 | punta, cpu05 | `manager/bench/cluster/punta_02_scala_ab.sh` | prima / dopo: mini-pilota in ordine base nuovo nuovo base, `l2`, scala 14–18 | sì (carico 0,03) |
| 36695 | puntab, cpu04 | `solver/cluster_jobs/punta_03_rete.sh` | rete dei test: **rossa** (difetto di 2.1 trovato qui) | no |
| 36697 | punta, cpu05 | `manager/bench/cluster/punta_05_condivisione.sh` | quanto varrebbe condividere i risultati (fermato dal limite di tempo a 15 bersagli su 16) | no (conteggi) |
| 36698 | puntab, cpu04 | `solver/cluster_jobs/punta_04_pezzi.sh` (giro 1) | guida per pezzi: 3/2, 2/1, 3/1, ε 1/2 | no (conteggi) |
| 36702 | puntab, cpu04 | `punta_04_pezzi.sh` (giro 2) | guida per pezzi anche sul numero di confutazione | no (conteggi) |
| 36705 | punta, cpu05 | `manager/bench/cluster/punta_07_politiche.sh` (giro 1) | base, nuovo, eredità, dividi utile, speculazione | sì (carico 0,05) |
| 36706 | puntab, cpu04 | `punta_04_pezzi.sh` (giro 3) | guida per pezzi sull'insieme tenuto da parte | no (conteggi) |
| 36707 | puntab, cpu04 | `punta_03_rete.sh` | rete dei test: **verde** (prima dell'opzione `--alternative`, poi tolta) | no |
| 36710 | punta, cpu05 | `punta_07_politiche.sh` (giro 2 di allora) | `--alternative` 1, 2, 3 e un lavoro dalla radice | sì |
| 36712 | puntab, cpu04 | `punta_07_politiche.sh` (giro 3 di allora) | ripetizione di nuovo e `--alternative` sull'altro nodo (dispersione) | sì |
| 36714 | punta, cpu05 | `manager/bench/cluster/punta_08_grana.sh` (giro 1) | guida per pezzi dentro il gestore e grana della divisione sui gradini duri | sì (carico 0,13) |
| 36715 | puntab, cpu04 | `punta_03_rete.sh` | **rete dei test sul codice finale: verde** | no |
| 36716 | puntab, cpu04 | `manager/bench/cluster/punta_06_alti.sh` (grane 32 e 256, catena 4) | portata: 20 e 22 pezzi, 20–25 minuti | sì (carico 0,02) |
| 36717 | punta, cpu05 | `punta_08_grana.sh` (giro 2) | grana grossa senza guida per pezzi | sì |
| 36719 | punta, cpu05 | `manager/bench/cluster/punta_09_finale.sh` | **confronto finale base / finale** | sì (carico 1,1) |
| 36722 | puntab, cpu04 | `punta_08_grana.sh` (giro 3) | catene di fattore 16 e catena unica | sì (carico 3,7) |
| 36723 | punta, cpu05 | `punta_08_grana.sh` (giro 4) | scomposizione su P18_0W | sì (carico 4,7) |
| 36724 | puntab, cpu04 | `punta_06_alti.sh` (grana 256, catene 16 e 0) | catene a 20 pezzi | sì (carico 1,7) |

«Carico» è il carico medio del nodo a un minuto, letto all'inizio del lavoro; i valori
sopra 1 sono la coda del lavoro precedente della stessa etichetta, finito da uno o due
minuti (il wrapper segnalava «lavori già presenti sul nodo: 0» a ogni lancio). I lavori
36644 e 36687 citati per `l2` sono corse precedenti a questo passaggio, date nel mandato.

## Come riprodurre

Dalla radice della copia di lavoro, con Git Bash, un lavoro per etichetta alla volta
(`punta` e `puntab`; i tempi vanno presi su un nodo senza altri lavori, i conteggi no):

```sh
W="scripts/cluster/sol_job.sh"
D="solver manager core egdb egdb_raw verify ref corpus scripts docs"
# 1. binari di partenza (verificatore, egdb_tool, risolutore com'era prima) e diagnosi:
#    da lanciare sul codice di partenza, vedi sotto
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 60 190 solver/cluster_jobs/punta_01_diagnosi.sh $D
# 2. rete completa dei test sul codice della copia di lavoro (verdetto: RETE VERDE)
SOL_FULLDB=1 SOL_HOST=cpu04 $W puntab 28 120 190 solver/cluster_jobs/punta_03_rete.sh $D
# 3. prima / dopo finale (sezione 7): mini-pilota, l2, scala
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 115 190 manager/bench/cluster/punta_09_finale.sh $D
# 4. le misure intermedie
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 80 190 manager/bench/cluster/punta_02_scala_ab.sh $D     # sezione 3
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 110 190 manager/bench/cluster/punta_07_politiche.sh $D   # 4.5 (GIRO=1)
SOL_FULLDB=1 SOL_HOST=cpu05 $W punta 28 115 190 manager/bench/cluster/punta_08_grana.sh $D       # 6.1, 6.3, 7.2 (GIRO=1..4)
SOL_FULLDB=1 SOL_HOST=cpu04 $W puntab 28 105 190 manager/bench/cluster/punta_06_alti.sh $D       # 6.2, 6.3
SOL_FULLDB=1 $W puntab 28 60 190 solver/cluster_jobs/punta_04_pezzi.sh $D                        # 5 (GIRO=1, 2, 3)
SOL_FULLDB=1 $W punta 28 50 150 manager/bench/cluster/punta_05_condivisione.sh $D                # 4.2
```

Gli script con più giri hanno in testa una variabile `GIRO` che sceglie le configurazioni
(il valore lasciato nel file è quello dell'ultimo lancio; i commenti dicono quale giro ha
prodotto quale lavoro).

`punta_01_diagnosi.sh` va eseguito per primo e **sul codice di partenza** (commit
`984fc63`): costruisce in `$BUILD/bin` dell'etichetta `punta` il risolutore di riferimento
`punta-base`, il verificatore e `egdb_tool` che gli altri lavori riusano (i binari piccoli
restano in `$BUILD/bin` fra un lavoro e l'altro; oggi ci sono). Per rifarlo dopo la
fusione basta lanciarlo da una copia di lavoro ferma a quel commit. Gli script che non
usano `punta-base` funzionano anche sull'etichetta `puntab`, con il verificatore
costruito da `punta_03_rete.sh`.

Le tabelle di questo documento si rigenerano dai file riportati in `_cluster/`:

```sh
python3 -I -B manager/bench/riassunto_punta.py _cluster/punta/<lavoro>/<cartelle delle corse>
```

`manager/bench/riassunto_punta.py` legge solo i riassunti JSON scritti da `minipilota.py`.
In locale (WSL, priorità bassa, al più due lavoratori): compilazione di `solver/`, poi
`solver/tests/test_resoconto_leggero.py` con `DAMA_SOLVER_SCALA=0.2`, e
`manager/tests/test_punta.py` con `DAMA_GESTORE_SCALA=0.3` (anche con
`DAMA_GESTORE_CREA="--politica pn --finestra 4"` e con le altre opzioni dei modi della rete).

## File cambiati

| File | Che cosa |
|---|---|
| `solver/src/search.hpp`, `search.cpp` | `Config::resoconto`, `LightReport`, `LightStop`, ramo del resoconto leggero nel punto di pausa; `--lab-pezzi`, `--lab-pezzi-dn` (stima per pezzi); archivi esterni (`load_external`, `save_external`, indizi caricati) |
| `solver/src/extract.cpp` | `light_child_data` (figli.txt di un resoconto leggero, in sola lettura) |
| `solver/src/output.cpp` | `LightFiles`, `esito_text`, righe nuove di `configurazione.txt` (solo quando le opzioni sono usate), lettura e scrittura degli archivi in `run_job` |
| `solver/src/main.cpp` | opzioni `--resoconto`, `--lab-pezzi`, `--lab-pezzi-dn`, `--lab-pezzi-soglia`, `--archivio-leggi`, `--archivio-scrivi`; sessione leggera e finale; la firma della continuazione ignora `--resoconto` |
| `solver/src/instance.hpp`, `instance_dama.cpp` | la quiete riferisce i pezzi rimasti a fine linea (solo con `--lab-pezzi`) |
| `solver/src/tt.hpp`, `tt.cpp` | `TT::indizi` (elenco delle voci INDIZIO) |
| `solver/src/flatmap.hpp` | `reserve` (caricamento degli archivi in tempo lineare) |
| `solver/src/selftest.cpp` | controlli dell'aritmetica della guida per pezzi e della quiete con i pezzi |
| `solver/tests/test_resoconto_leggero.py`, `solver/CMakeLists.txt` | test nuovo `resoconto_leggero` |
| `solver/tests/scala_posizioni.txt`, `scala_tenuta_da_parte.txt` | la scala da 12 a 24 pezzi; l'insieme tenuto da parte per la guida |
| `manager/gestore/config.py` | CONFIG versione 4: `perdite`, `resoconto`, `eredita`, `dividi` |
| `manager/gestore/superiore.py` | `punto_fisso_indizi` |
| `manager/gestore/continuo.py` | arresto con `PERDE_INDIZIO`; indizio dal genitore; eredità (`eredita_per`); `dividi utile`; controllo degli archivi al lancio |
| `manager/gestore/principale.py` | opzioni di `crea`; `--resoconto`, `--archivio-*` ai lavori; riga `ARCHIVIO`; campo 9 di `LAVORO`; arresto con `PERDE_INDIZIO` nel gestore a onde |
| `manager/gestore/registro.py` | tipo di riga `ARCHIVIO` |
| `manager/tests/test_punta.py`, `run_all.sh` | test nuovo `punta` |
| `manager/tests/test_interruzioni.py` | uccisioni dei lavoratori a processo fermo (controllo esatto) |
| `manager/tests/test_continuazione.py` | gli stessi scenari con resoconto leggero, eredità e `dividi utile` quando `DAMA_GESTORE_CREA` li contiene |
| `manager/bench/minipilota_scala.txt`, `minipilota_scala_dure.txt`, `minipilota_scala_lunga.txt`, `riassunto_punta.py`, `condivisione.py` | bersagli della scala per il gestore, tabelle, misura della condivisione |
| `solver/cluster_jobs/punta_*.sh`, `manager/bench/cluster/punta_*.sh` | lavori sul cluster |
| `solver/README.md`, `manager/README.md` | sezioni nuove |

La cartella `_punta/` contiene solo appunti e script di servizio di questo passaggio (non
fa parte della consegna e si può cancellare); `_cluster/` contiene i file riportati dai
lavori.
