# Revisione e tabella che cresce

Registro del 15 novembre 2026, copia `sol/tabella`. Modifiche non commesse;
nessuna scrittura nelle altre copie, nel gestore o nella base fidata.
Le prove diverse dalla compilazione e dal selftest rapido vanno sul cluster,
solo tramite il wrapper dell'etichetta `tabella`, un lavoro per volta.

Risultato: otto rilievi, sette correzioni dirette e una proposta lab2 da
integrare nell'altra copia. `--tabella-crescente 500000` è implementata e
spenta per difetto. Rete **36762 verde**, compresi contatori, riferimenti,
continuazioni e sanitizer. Sui tre bersagli chiusi P16_0W, P16_1B, P18_4W
il rifatto passa dal 30–32% a zero, il guadagno indicativo di parete è
**1,43–1,65 volte**, con 9–14 GiB massimi di sessioni sospese e picco totale
27–36 GiB. A 20 e 22 pezzi il rifatto resta 47–48% e segue gli abbandoni
per memoria: la crescita del solo worker non risolve il fronte pieno.
Il gestore resta utilizzabile con sole opzioni; per conservare davvero una
sola catena anche oltre il budget massimo serve l'intervento descritto sotto.

## Parte 1: registro della revisione

Riferimento del confronto: `984fc63..HEAD`, HEAD iniziale
`da56c2d5e9ded5235b18e3023d5da5cb373e1dc7`, dopo la revisione del lavoratore.
Documenti di partenza: PUNTA_MOTORE, LABORATORIO_2_STIME_IMPARATE,
RISOLUTORE, LAVORATORE_PER_LAVORO e CONTINUAZIONE_DEI_LAVORI.
Le verifiche riportate come ancora da eseguire non sono risultati acquisiti.

1. **Alta, identità degli archivi ereditati.** `config_text` registra soltanto
   `filename()`: due file diversi chiamati `a.bin`, oppure lo stesso file
   sostituito fra due richieste, hanno la stessa firma di continuazione.
   Il padre conserva l'archivio vecchio e accetta opzioni che da capo ne
   caricherebbero uno diverso. Job **36749**, `test_tabella_review.py`: due
   continuazioni accettate erroneamente (percorso diverso con lo stesso nome;
   contenuto sostituito nello stesso percorso). Corretto: impronte del contenuto
   congelate quando si leggono le opzioni, registrate nella configurazione e
   ricontrollate al caricamento, prima di esporre i record alla ricerca.
2. **Alta con opzioni ostili, temperatura lab2.** `--lab2-tau` converte
   `uint64_t` in `int64_t` prima di controllare `a <= 1000`: valori superiori
   a INT64_MAX diventano negativi e passano il controllo. Il prodotto `s*a`
   può quindi avere comportamento indefinito. Correzione minima:
   validare entrambi i valori unsigned prima della conversione. **36749**:
   `9223372036854775808/1` e `18446744073709551615/1` accettati; ora rifiutati.
3. **Alta con modelli ostili, fusione lab2 (fuori competenza).** `fuse()` somma
   pesi di termini duplicati in `int32_t`, mentre ogni peso accetta ±2^24.
   128 righe `lineare 1 p 1 16777216` superano INT32_MAX. Occorre accumulare
   almeno a 64 bit e imporre limiti alla dimensione del modello. Riproduttore
   e proposta sono in `solver/lab2_proposta.patch`, senza modificare i
   file dell'altro ingegnere.
4. **Alta, memoria dell'archivio esterno non limitata.** `read_file` leggeva
   tutto prima di controllare persino l'intestazione; inoltre i record e gli
   indizi caricati ignoravano `--mib-archivio`. **36749**: un solo record con
   limite zero viene caricato. Corretto con lettura di soli file regolari,
   controllo della dimensione sul descrittore prima dell'allocazione e limite
   cumulativo di record e indizi. Gli indizi sono conteggiati anche quando
   la ricerca aggiunge record. L'ammissione è conservativa: conta anche i
   duplicati in ingresso prima di riservare la mappa.
5. **Media, chiavi esterne non validate.** Un indice di grafo fuori intervallo
   poteva arrivare a `side`/`classify`/estrazione; per la dama erano accettati
   lato arbitrario, colori sovrapposti e dame fuori dai pezzi. La lettura ora
   valida le chiavi e i testimoni scelti prima di caricare e accetta il byte
   scelta solo 0/1. Il campo testimone di un record `tutte` non è usato.
6. **Bassa, destinazione del dump alla continuazione.** Il dump è un'uscita,
   esclusa dalla firma, ma la sessione non aggiornava destinazione e numero
   di gruppi quando accettava la continuazione. Riproduttore aggiunto al test:
   pausa leggera con dump A, continuazione `finale` con dump B e sette gruppi;
   B deve coincidere in byte con il dump del lavoro da capo. Corretto nel
   parser della continuazione, senza modificare gli hook lab2 di ricerca.
7. **Bassa, limite aritmetico di FlatMap::reserve.** La nuova riserva degli
   archivi usava `n*4 > cap*3`: con n=2^62 su una macchina a 64 bit,
   il prodotto diventa zero e una mappa vuota dichiara riservato lo spazio
   senza allocare nulla. Corretto con un limite prima dei prodotti e con
   il confronto equivalente `n > cap-cap/4`. `tab_flatmap.cpp` richiede il
   rifiuto immediato; `tab_15_flatmap.sh` ricostruisce nello scratch il solo
   corpo precedente per il controllo negativo. Job **36791**: prima
   fallisce, dopo passa, senza avvisi di compilazione.
8. **Bassa, portabilità del dimensionamento.** La regola dei 24 byte usava
   `long double`, che non ha la stessa precisione su tutte le macchine.
   Con N=2^53+1 e tetto 2^40 MiB, la versione a 53 bit perde un passo di
   16 MiB. Sostituita soltanto l'aritmetica con interi a 128 bit. Il job
   **36757**, `tab_dimensione.cpp` con `-mlong-double-64`, fallisce prima
   e passa dopo. Nessuna taglia dei budget pratici delle misure cambia.

Il test di revisione comprende anche un archivio con una scelta falsa ma
chiavi ben formate: deve finire `autoverifica_fallita`, senza un fatto
accettato. Verifica file sparsi troppo grandi, FIFO, troncamenti, conteggi
massimi, chiavi dama malformate, byte scelta arbitrario e uno scarico di due
nodi con spazio rimasto per un solo record dopo gli indizi importati.

### Controlli senza difetti individuati

- Resoconto leggero: `light_child_data` usa soltanto letture di TT, archivio,
  lemmi, cornici e successori senza contatori. I numeri sono calcolati su
  variabili locali; le statistiche si scrivono da una copia. Il temporaneo
  liberato dalla pausa viene azzerato prima di ciascun uso. La chiusura e
  l'estrazione del relatore non erano mai parte dello stato del padre:
  ometterle non toglie stato alla continuazione. `finale` torna allo stesso
  percorso d'interruzione del lavoro normale. La rete 36762 conferma i file,
  con pause leggere, relatori completi e rapporto finale.
- Archivi: la dimensione dichiarata del corpo non può traboccare (divisioni
  prima dei prodotti); l'estrazione marca le chiavi già emesse, quindi un
  ciclo caricato non fa un ciclo infinito. I record usati entrano per esteso
  nel certificato e passano da `write_and_check`; gli indizi non entrano in
  certificati. Lavori di altre radici sono ammessi intenzionalmente. Un falso
  indizio può dare `PERDE_INDIZIO`: questo esito non è un fatto certificato.
- Guida per pezzi: rapporti limitati a 10^6, soglia 0..24; prodotti a 128 bit,
  arrotondamento verso l'alto e saturazione a MAXF. La quiete riduce i pezzi
  a ogni presa e ha limiti di profondità/nodi. Non determina terminali,
  PEND o chiusura: modifica solo stime finite e ordine/soglie (anche con ε e
  TCA). A 24 pezzi la regola è definita, il modello estrapola dai dati:
  finitezza e determinismo non sono una garanzia di qualità fuori campione.
- Modello: nessun float nel parser o nella valutazione; nessun cambio della
  locale C iniziale nel worker o nelle librerie collegate. Indici delle
  caratteristiche controllati, intervalli dei termini tabellati al massimo
  256 per asse, numero dei pesi esatto prima di accedervi. La sigmoide ha un
  intervallo distinto: estremi entro ±2^24, cardinalità esatta e accessi
  limitati agli estremi; la proposta limita anche i suoi byte in ingresso.
  Score limitati, tabella
  di mantisse costante, scala finale in [1, MAXF]. Le somme duplicate e la
  dimensione/complessità di lettura sono le eccezioni segnalate sopra.
- Dump: chiamato dopo la ricerca, stacca i contatori dell'istanza e li
  ripristina con RAII. Non scrive TT/ARCH/PEND, usa il gemello `find_reference`
  e ordina i campioni per chiave. Le letture del DB possono scaldare cache,
  ma il numero di classificazioni della successiva estrazione non dipende
  dalle cache, né i valori restituiti. La destinazione e il campionamento
  sono opzioni d'uscita: aggiornati ora anche alla continuazione.
- Identità: `lab-pezzi`, `lab-pezzi-dn` e soglia sono registrati quando attivi;
  i rapporti unitari si normalizzano a spento. `resoconto` è intenzionalmente
  escluso dalla firma perché cambia soltanto la materializzazione. Anche
  `archivio-scrivi` è una destinazione aggiornata alla ripresa. Dimensioni,
  budget tabella, età, cache e tutte le opzioni di forma della ricerca sono
  nella configurazione. Aggiunte qui impronta modello e temperatura, da
  riconciliare con la modifica parallela dell'ingegnere lab2.

## Parte 2: tabella che cresce

La crescita è una funzione delle espansioni, indipendente dal budget del
tentativo. Una riserva virtuale mantiene fermi gli indirizzi della memoria;
il raddoppio divide ogni secchio fra se stesso e il gemello, conservando il
numero di slot. I pochi handle delle attivazioni vive vanno riassociati alla
stessa chiave dopo lo spostamento. PEND e grafo della chiusura contengono
chiavi, non indirizzi della tabella. L'opzione nuova resta spenta per
difetto, preservando i riferimenti della ricerca esistente.

Il dimensionamento usa ora interi a 128 bit, anche per la regola esistente:
non dipende dalla precisione di `long double`. Caso limite di verifica:
N=2^53+1, tetto 2^40 MiB; una macchina con `long double` a 53 bit perde un
arrotondamento di 16 MiB. Non cambia alcuna taglia dei budget misurabili
di queste prove. `tab_dimensione.cpp` permette il controllo negativo con
`g++ -mlong-double-64`, senza allocare una tabella enorme.

### Disegno implementato

`--tabella-crescente N` abilita il raddoppio dopo N, 2N, 4N… espansioni,
prima dell'espansione successiva. Dimensione iniziale: regola dei 24 byte
su N, arrotondata a 16 MiB; tetto da `--mib-tabella-max` (oppure
`--mib-tabella`). Configurazione misurata: N=500000, minimo circa 16 MiB,
poi 32, 64, 128 MiB a 500000, 1000000, 2000000 espansioni. Ogni taglia
è un multiplo esatto dei secchi iniziali: il tetto effettivo è la maggiore
taglia della sequenza che sta nel tetto richiesto. `--voci-tabella` imposta
la taglia iniziale per le prove minuscole. Il budget del tentativo non
entra in questi calcoli. Il preflight della memoria dichiarata considera
il massimo raggiungibile, non soltanto la taglia iniziale.

La memoria è una riserva anonima privata `PROT_NONE`; `mprotect` abilita
soltanto il prefisso attivo, paginato a richiesta: non si
rialloca il blocco e non si copia la metà che rimane ferma. Le pagine
inutilizzate non vengono toccate dalle scansioni di occupazione o residenza,
né dalla promozione a pagine grandi. Il pool condiviso con generazioni
resta per le tabelle fisse; una tabella crescente ha memoria privata nuova
e generazione zero, anche se il servizio dispone di un prestito.
La dimensione finale dei blocchi delle voci non viene quindi addebitata al
limite di commit del kernel dall'avvio. I vettori opzionali di età e byte
di controllo riservano invece la capacità massima tramite l'allocatore;
le loro pagine vengono toccate con la crescita, ma non hanno la stessa
garanzia sul commit. Non sono attivi nelle misure del gestore. Anche i
consigli per le pagine grandi restano nel
prefisso abilitato; disabilitare le pagine grandi può consigliare l'intera
riserva senza accedervi.

Per B secchi, h modulo 2B è h modulo B oppure quel valore più B.
Ogni voce mantiene lo slot 0..3. I buchi restano buchi: il primo slot
vuoto continua a determinare la sostituzione, senza riordini in base ad
indirizzi. Stato, numeri, profondità minima, lavoro e flag si copiano
per intero. I byte di controllo si aggiornano per i soli slot spostati;
il numero di occupati e i contatori di ricerca non cambiano. L'età segue
la voce e, quando cambia l'unità temporale con la capacità, si traduce
l'età trascorsa con aritmetica unsigned definita anche al giro dei 32 bit.
Anche le disposizioni sperimentali compatta e a righe usano la stessa
divisione logica dei secchi.

Le attivazioni MID registrano l'indirizzo della propria variabile handle
solo quando è nella tabella e sono possibili altri raddoppi. Al raddoppio
si conservano le chiavi, si spostano le voci e si aggiornano gli handle:
nessun accesso successivo usa il vecchio slot. Le voci locali nate con un
secchio tutto bloccato restano locali fino all'uscita dell'attivazione.
PEND e grafo della chiusura usano chiavi/indici propri e non vanno migrati.
Nell'espansione forzata della chiusura, col modo nuovo, l'handle temporaneo
si acquisisce dopo il controllo che può raddoppiare. Il percorso spento
conserva l'ordine di prima.

Le pagine grandi si promuovono dopo quattro milioni di espansioni anche
se cambia il budget del tentativo. L'override diagnostico rimane; la
promozione cambia solo la memoria fisica, mai i campi logici della tabella.

**Equivalenza.** Induzione sulle espansioni: stesso stato iniziale e stessa
taglia; a ciascun controllo, uguale numero di espansioni implica stessa
decisione di crescita. La divisione conserva le voci e determina gli
stessi slot per ciascuna chiave; gli handle vivi vengono riassociati.
Poi ricerca, soglie, PEND e chiusura eseguono le stesse istruzioni.
La pausa legge lo stato e aumenta soltanto il budget quando riprende.
Il relatore modifica una copia privata. Al controllo esatto N la pausa
precede il raddoppio: entrambe le esecuzioni lo faranno prima di N+1.
La proprietà confronta esiti, contatori e byte dei certificati; tempi,
memoria, data e riga di comando restano le sole esclusioni già specificate
nei test precedenti, senza nuove normalizzazioni.

Selftest locale (compilazione WSL, priorità 19, due thread): **41834
controlli, zero fallimenti**. Il primo comando aveva indicato un percorso
dei vettori inesistente e falliva i due controlli relativi al file;
rieseguito col percorso corretto `egdb_raw/tests/data/vectors.tsv`.
Compilazione senza avvisi. Continuazione e sanitizer poi passati nel job 36762.
Anche il selftest con `SOLVER_TT_CONTROL=ON` passa in locale: 41836
controlli, compresi i due casi estremi del dimensionamento a interi.

### Uso col gestore esistente

Cambiare solo le opzioni della configurazione di PUNTA_MOTORE §7.3:
`--catena 0`, aggiungendo `--tabella-crescente 500000` dentro
`--opzioni-lavoratore`. Restano `--mib-tabella-max 4096`, resoconto leggero,
perdite indizio, divisione utile e guida per pezzi 3/2 sui due numeri.
Nessun cambiamento di protocollo; `--espansioni-tabella` resta registrato.
La dimensione reale della sessione sospesa è già misurata dal lavoratore e
usata dal gestore. La stima d'ammissione dei lavori attivi resta invece
conservativa: usa la tabella del budget dell'intera catena, quindi fino a
4 GiB anche per un tentativo iniziale piccolo.

Per l'ingegnere del gestore: un eventuale affinamento va in
`Gestore.memoria_lavoro` (`manager/gestore/principale.py`). Se trova
`--tabella-crescente N`, calcolare la taglia iniziale con la regola su N,
arrotondare per difetto a secchi interi, poi moltiplicare per due ai conteggi
N, 2N… strettamente minori del budget del tentativo, fermandosi prima di
superare il tetto. Per il picco di un rapporto completo considerare anche
B+E: E è `--max-espansioni-estrazione`, oppure max(10000, B/10) per difetto;
la crescita vale anche durante chiusura/estrazione. Il relatore può inoltre
sporcare pagine condivise col padre: validare il margine di copia su
scrittura con misure prima di ridurre l'ammissione. Non sostituire la
misura effettiva delle sessioni con questa stima.

La stessa funzione alimenta `GestoreContinuo.uso_memoria` e
`memoria_libera_per` (`manager/gestore/continuo.py`): quest'ultima elimina
sessioni finché la somma stimata dei lavori attivi, verifiche e sessioni
non lascia posto al nuovo lavoro. Non basta quindi guardare il PSS reale
o ridurre soltanto la taglia di una sessione: la prenotazione per i lavori
attivi continua a contare il tetto. Questo affinamento non è necessario
per usare l'opzione e non è incluso nelle misure di questa copia.

**Limite del gestore attuale oltre il budget massimo.** `--catena 0` tiene
una catena fino a `budget_max`, non per sempre: `tabella_catena` in
`manager/gestore/continuo.py` crea di nuovo catene di fattore quattro quando
`--dividi utile` allunga un nodo oltre il tetto. Al tentativo esattamente
al tetto il gestore chiede `finale` ed esegue un lavoro non sospendibile.
La tabella del worker può crescere e continuare anche oltre, ma quel padre
non esiste più. Aumentare semplicemente `budget_max` cambierebbe anche
quando dividere i nodi: non l'ho fatto nelle misure della configurazione base.

Per una catena davvero unica fino alla divisione serve questo intervento
del proprietario del gestore, distinto dalla stima di memoria:

- Con catena zero e worker crescente, conservare un identificatore di
  tabella costante per tutta la vita del nodo (per esempio UINT64_MAX,
  accettato dal worker e ininfluente sul suo dimensionamento crescente).
  Congelare lemmi e archivi iniziali come nelle catene attuali.
- In `decidi_foglia`, al tetto e oltre, decidere comunque la divisione utile
  dal rapporto completo; non usare il ramo «budget < tabella: vai fino alla
  fine della catena», che con il valore costante impedirebbe ogni divisione.
- Al tetto e a ogni tentativo oltre il tetto chiedere `completo`, con una
  sessione sospendibile, così il relatore materializza il rapporto ma il
  padre resta continuabile. I passi intermedi restano leggeri; `finale`
  chiude il padre e non va usato quando può ancora essere allungato.
- Usare la stessa decisione in `argv_lavoro`/`resoconto_pieno`,
  `opzioni_sessione`, `prossimo_oltre` e `inutile`, così archivi, certificati
  e conservazione delle sessioni restano coerenti. Aggiungere la prova
  tetto→doppio tetto con confronto da capo e con divisione utile vera/falsa.

Nessun file del gestore è stato cambiato. Le misure seguenti usano il
gestore com'è; eventuali ripartenze oltre il tetto vanno distinte dagli
abbandoni per memoria.

## Prove e misure

**36748**: prima compilazione; il riproduttore non parte per un import Python
con `-I` (corretto il percorso del test). **36749**, cpu05, carico iniziale
4,18 / 2,99 / 4,06, un core: cinque difetti riprodotti, nessun tempo usato.
**36751**, cpu04, carico iniziale 10,00 / 21,19 / 21,20, 16 core: proposta
lab2 nello scratch **passata**; prima fallisce la somma dei duplicati
(−32768 invece di +32767 nel dump) e si blocca la FIFO, dopo entrambi passano.
Rete **rossa** per una regressione di formato della mia prima correzione:
il test `punta` del gestore in modo onde richiede i nomi `.bin` nella riga
`archivio_leggi`. Corretto conservando la riga e aggiungendo la riga
`archivio_impronte` alla firma. Nessun test modificato nel gestore.
Solver: 18/19, sola ablazione ammessa, 16/13/13 e 229/229; contatori,
raccomandate, continuazione, resoconto leggero e revisione avversaria passati.
Gestore: gli altri otto modi passati. ASan+UBSan: cinque test su cinque;
il test avversario aggiunto fuori dalla lista non partiva correttamente
per sovrapposizione della shadow ASan (mancava `setarch -R` che la rete
applica ai cinque test); corretto lo script, da ripetere.
**36757**, cpu05, carico 4,38 / 2,99 / 3,97, otto core: riproduttori
estesi **passati dopo**, 13 fallimenti prima; archivio falso rifiutato
dall'autoverifica in entrambe le versioni. Passa anche il controllo del
dimensionamento compilato con `-mlong-double-64` (prima perde 16 MiB).
Il limite del job è arrivato durante la continuazione: nessun risultato
attribuito a quella prova o ai layout successivi. Il caso reale nuovo
manteneva il controllo completo di ARCH/PEND a ogni uscita su milioni di
espansioni: un costo potenzialmente quadratico. La stessa matrice di mappe
16..256 MiB e di pause prima/sul punto/dopo resta con i controlli attivi,
usando periodi brevi; il caso lungo resta selezionabile con
`DAMA_CONTINUA_CRESCITA_LUNGA=1`. Nessuna normalizzazione o asserzione tolta.
**36760**, cpu05, carico 17,87 / 12,95 / 8,16, otto core: 204 tentativi,
130 continuazioni e 68 certificati confrontati senza differenze; capacità
sempre al conteggio previsto, anche confrontando pagine grandi e piccole.
La prova fallisce correttamente due asserzioni di copertura: i grafi
campionati non hanno pause con PEND né dentro la chiusura. Aggiunti due
grafi mirati: un AND con una prova condizionata già pendente mentre visita
l'altra alternativa; lo stesso con chiusura periodica a ogni espansione.
Le asserzioni restano obbligatorie. Nessun tempo usato da questo job.
**36761**, cpu05, carico 12,90 / 13,29 / 9,51, otto core: crescita mirata
**passata**: 242 tentativi, 166 continuazioni,
69 certificati `VALIDO`, 29 pause con PEND, tre dentro la chiusura, 75 con
almeno dieci cornici vive. Capacità sempre quella prevista; stessi file
anche con impostazioni diverse delle pagine grandi fra sessione e gemello.
Passano anche i selftest dei layout compatto, a righe e con byte di controllo;
nessun avviso di compilazione. La riserva è già `PROT_NONE` con attivazione
del prefisso tramite `mprotect` in questo job.
**36762**, cpu05, carico iniziale 6,99 / 10,99 / 9,46, sedici core:
**RETE VERDE**. Solver 18/19, sola ablazione ammessa (16/13/13, 229/229);
`contatori_benchmark` e `raccomandate` passati. Gestore nove modi su nove.
ASan+UBSan cinque test su cinque, crescita inclusa; test avversario
aggiuntivo passato sotto sanitizer, compreso il dump aggiornato. Nessun
avviso di compilazione, nessun processo rimasto. La continuazione sanitizer
confronta 637 tentativi, 373 continuazioni; nel sottoinsieme crescente,
sempre 242 tentativi, 29 pause con PEND e tre in chiusura.

### Costo della tabella, lavoro 36762

Tre radici, 4.000.001 espansioni ciascuna, tre ripetizioni mescolate,
tre processi del banco, database completo. Solo CPU: nessuna conclusione
di velocità dalla parete. Carico all'avvio delle singole esecuzioni
1,48–2,62; differenze fra ripetizioni riportate sotto. Include costruzione
della tabella e rapporto leggero; gli algoritmi con capacità diverse
possono visitare posizioni diverse.

Mediana µs CPU/espansione (intervallo fra ripetizioni):

| Radice | Fissa 96 MiB | Fissa 4096 MiB | Crescente |
|---|---:|---:|---:|
| P16_0W | 1,487 (1,484–1,492) | 1,966 (1,845–1,995) | 1,514 (1,508–1,587) |
| P16_1B | 1,440 (1,370–1,449) | 1,937 (1,834–1,943) | 1,464 (1,459–1,533) |
| P18_4W | 1,192 (1,185–1,240) | 1,959 (1,944–1,962) | 1,479 (1,479–1,546) |

Contro la fissa enorme, la crescente costa il 23–25% di CPU in meno e
arriva a 256 MiB residenti invece di 4096. Il confronto comprende il costo
d'avvio della tabella enorme: **non** misura il solo 5–9% del costo a regime
citato nel mandato. Contro la fissa da 96 MiB, costa il 2%, 2%, **24% in più**:
non è una vittoria generale sul costo per espansione. Il confronto che conta
resta quindi quello delle catene nel gestore, riportato qui sotto.

Quattro raddoppi costano in totale 0,248–0,250 s CPU (mediane per radice),
circa il 4% della CPU del lavoro. Massimo raddoppio 0,163 s CPU; quello a
quattro milioni passa 128→256 MiB, ma nel banco la taglia nuova serve a una
sola espansione: è un caso sfavorevole per ammortizzare il raddoppio.
Fra gli eventi, sottraendo il costo del raddoppio finale dell'intervallo,
le mediane µs/espansione sono:

| Radice | 0,5–1 M (32 MiB) | 1–2 M (64 MiB) | 2–4 M (128 MiB) |
|---|---:|---:|---:|
| P16_0W | 1,382 | 1,438 | 1,488 |
| P16_1B | 1,350 | 1,385 | 1,435 |
| P18_4W | 1,345 | 1,399 | 1,462 |

Sono tratti diversi della ricerca, non un replay della stessa sequenza;
l'ultimo comprende anche la promozione a pagine grandi. Il banco è
`tab_banco.py`, dati in `banco.json`, dettagli dei raddoppi nei file stderr.

### Gestore: P16_0W, lavoro 36768

cpu05, carico iniziale del job 0,02 / 0,91 / 3,33. Carichi a un minuto
prima delle quattro corse ABBA: 2,74; 3,12; 3,46; 3,28, tutti sotto 28.
Stesso eseguibile della rete (SHA-256 `9f2315914c4b9937452f019e3f2e2bc91126bc309b71fb8a116b77fe446b7aa1`).
Nessun avviso di compilazione. Tutti i certificati della radice `VALIDO`
in una cartella con la sola chiusura.

| Configurazione | Parete s (due corse) | Lavori | Espansioni fatte | Rifatte | CPU s | µs CPU/esp. | Sessioni sospese max n / GiB | Picco PSS GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Catena 4, fissa | 241,3 / 243,8 | 90 / 90 | 480.819.342 / uguale | 156 M / 32,4% | 859,3 / 862,8 | 1,787 / 1,794 | 13–18 / 11,9–16,7 | 38,5–38,7 |
| Catena 0, crescente | 163,9 / 165,8 | 97 / 97 | 361.236.446 / uguale | 0 | 571,6 / 571,4 | 1,582 / 1,582 | 15–18 / 13,44 | 36,0–36,1 |

**1,47 volte nel tempo**, circa il 25% di espansioni in meno e il 34% di
CPU in meno. Nessun abbandono per memoria in entrambe le configurazioni.
Il lavoro logico e le espansioni sono identici nelle due ripetizioni per
configurazione; dispersione della parete circa 1%, della CPU sotto 0,5%.
Le sessioni non costano i 55,9 GiB della catena unica con tabella fissa
enorme di PUNTA §6.3: qui 13,44 GiB, mentre il picco complessivo è persino
inferiore alla catena quattro. Il confronto storico della memoria è
indicativo; il confronto ABBA nella tabella è sullo stesso nodo e binario.

Prima delle misure, lo stesso job ripete i riproduttori finali: **14
fallimenti prima, zero dopo**, compreso il cambio di destinazione/campione
del dump. La proposta lab2 estesa passa quattro controlli: somma duplicata,
FIFO, file oltre 4 MiB, oltre 4096 termini; prima falliscono tutti e quattro.
La patch è applicata soltanto alla copia nello scratch.

### Gestore: P16_1B, lavoro 36770

cpu05, carico iniziale 0,23 / 1,80 / 3,05; prima delle quattro corse
ABBA: 1,46; 2,66; 3,78; 4,48, tutti sotto 28. Stessi hash della rete,
nessun avviso di compilazione, quattro certificati della radice `VALIDO`.

| Configurazione | Parete s (due corse) | Lavori | Espansioni fatte | Rifatte | CPU s | µs CPU/esp. | Sessioni sospese max n / GiB | Picco PSS GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Catena 4, fissa | 204,0 / 214,5 | 109 / 109 | 508.153.487 / uguale | 154,88 M / 30,5% | 894,4 / 933,3 | 1,760 / 1,837 | 13–18 / 9,48–10,95 | 31,2–31,8 |
| Catena 0, crescente | 126,73 / 126,68 | 117 / 117 | 409.058.464 / uguale | 0 | 690,4 / 694,4 | 1,688 / 1,698 | 17–20 / 8,65–11,46 | 27,2–27,3 |

Guadagno indicativo di parete **1,65 volte** sulle medie; espansioni
ridotte del 19,5%, CPU del 24,2%. Dispersione fra le due corse: parete
fissa 5,0%, crescente 0,04%; CPU fissa 4,3%, crescente 0,6%. Le espansioni
e i lavori sono identici nelle ripetizioni della stessa configurazione.
Nessun abbandono per memoria. Memoria sospesa dello stesso ordine della
catena quattro, picco PSS complessivo inferiore di circa 4 GiB.

### Gestore: P18_4W, lavoro 36771

cpu05, carico iniziale 0,14 / 1,08 / 2,59; prima delle quattro corse
ABBA: 0,74; 4,16; 3,45; 3,57, tutti sotto 28. Hash identici alla rete,
nessun avviso di compilazione, quattro certificati della radice `VALIDO`.

| Configurazione | Parete s (due corse) | Lavori | Espansioni fatte | Rifatte | CPU s | µs CPU/esp. | Sessioni sospese max n / GiB | Picco PSS GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Catena 4, fissa | 206,3 / 207,1 | 174 / 174 | 664.224.301 / uguale | 209,05 M / 31,5% | 1223,9 / 1247,3 | 1,843 / 1,878 | 26 / 12,19–12,20 | 46,9–48,0 |
| Catena 0, crescente | 146,1 / 143,8 | 175 / 175 | 508.080.586 / uguale | 0 | 878,5 / 882,3 | 1,729 / 1,737 | 30–33 / 14,08–14,13 | 35,0 |

Guadagno indicativo di parete **1,43 volte**; espansioni ridotte del 23,5%,
CPU del 28,7%. Dispersione della parete 0,4% fissa / 1,6% crescente;
CPU 1,9% / 0,4%. Lavori ed espansioni ancora identici fra ripetizioni.
Nessun abbandono per memoria. Le sessioni sospese crescenti costano circa
2 GiB in più della catena quattro, ma il picco complessivo scende di
12–13 GiB. Il confronto storico con la catena unica da 4 GiB iniziali
(circa 116 GiB di sessioni in PUNTA §6.3) mostra la differenza cercata;
non è una nuova misura appaiata di quella configurazione enorme.

### Gestore: P20_0W, lavoro 36774 — risultato negativo

cpu05, carico iniziale 1,06 / 4,41 / 4,50. Carico prima delle corse fissa
e crescente: 1,37 / 4,36 / 4,49 e 21,33 / 24,09 / 19,45, entrambi sotto
28; massimo campionato durante le corse 25,99 e 25,86. Hash della rete,
nessun avviso. Un'unica coppia, quindi **nessuna stima della dispersione**.
Limite venti minuti per corsa: entrambe aperte, nessun certificato di radice.

| Configurazione | Parete s | Lavori conclusi | Espansioni fatte | Rifatte | CPU s | µs CPU/esp. | Sessioni sospese max n / GiB | Abbandoni memoria | Picco PSS GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Catena 4, fissa | 1217,6 | 327 | 14,523 miliardi | 6,644 mld / 45,8% | 25320,9 | 1,744 | 17 / 16,81 | 76 | 159,23 |
| Catena 0, crescente | 1204,8 | 324 | 14,979 miliardi | 7,152 mld / 47,7% | 24681,4 | 1,648 | 18 / 6,36 | 145 | 154,67 |

La CPU per espansione migliora del 5,5%, ma il lavoro rifatto peggiora.
Le espansioni non classificate come rifatte sono 7,879 contro 7,827
miliardi: praticamente lo stesso avanzamento secondo questa metrica,
non un guadagno di tempo di soluzione. La memoria sospesa media è solo
0,31 / 0,06 GiB: le sessioni vengono eliminate quasi subito, non mantenute
in una grande riserva come nei vecchi esperimenti da 22–115 GiB.

Controllo dei TSV, associando ogni ripartenza all'abbandono del tentativo
precedente: nella crescente **tutti i 7,152 miliardi rifatti** dei lavori
conclusi seguono un abbandono per memoria (130 ripartenze). Nella fissa,
5,376 miliardi seguono la memoria (59 ripartenze) e 1,268 miliardi la fine
di una catena (72). La crescita elimina quindi la propria causa, ma non
la pressione complessiva. C'è già un allungamento oltre il massimo a
512 milioni, ancora non concluso al taglio: il limite del gestore descritto
sopra rimane reale, ma **non spiega il rifatto osservato qui nella crescente**.
La stima conservativa d'ammissione e la politica di abbandono del gestore
restano da affrontare dal suo proprietario; non attribuisco a un loro
cambiamento un beneficio che questa misura non dimostra.

Non raccomandare questa combinazione come rimedio per il fronte pieno a
20 pezzi. I tempi sono un taglio imposto, non tempi di soluzione. Come
in `analizza.py`, le espansioni e la CPU della tabella riguardano i lavori
conclusi: i processi ancora attivi al taglio non sono inventati nel totale.

### Gestore: P22_3B, lavoro 36791 — il rifatto resta

cpu05, carico iniziale 2,83 / 16,06 / 20,38. Prima delle corse fissa e
crescente: 2,57 / 15,35 / 20,08 e 22,10 / 24,56 / 24,07; massimi campionati
26,26 e 26,48. Tutti sotto 28; stessa coppia di hash della rete, zero
avvisi. Una sola coppia, nessuna stima della dispersione. Entrambe aperte
al limite di venticinque minuti, nessun certificato di radice.

| Configurazione | Parete s | Lavori conclusi | Espansioni fatte | Rifatte | CPU s | µs CPU/esp. | Sessioni sospese max n / GiB | Abbandoni memoria | Picco PSS GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Catena 4, fissa | 1516,2 | 387 | 18,951 miliardi | 8,684 mld / 45,8% | 31697,4 | 1,673 | 20 / 14,88 | 95 | 143,61 |
| Catena 0, crescente | 1503,4 | 391 | 20,739 miliardi | 9,656 mld / 46,6% | 32900,5 | 1,586 | 19 / 6,47 | 193 | 140,13 |

CPU per espansione inferiore del 5,1%; espansioni non classificate come
rifatte 10,267 / 11,083 miliardi, circa l'8% in più con il 3,8% di CPU in
più (circa il 4% per unità CPU). Questo piccolo segnale di avanzamento
non è una chiusura, né una riduzione del rifatto: fallisce l'obiettivo di
portarlo sotto il 10%. Le due corse concludono un solo `PERDE_INDIZIO`
ciascuna e nessun nuovo fatto `NON_PERDE`.

Nella crescente tutti i 9,656 miliardi rifatti seguono la memoria (177
ripartenze); nella fissa 7,168 miliardi seguono la memoria (77) e 1,516
miliardi la fine di una catena (85). Memoria sospesa media 0,50 / 0,08
GiB: anche qui le sessioni vengono sacrificate quasi subito. Sono già
registrati sei / sette allungamenti oltre il massimo, ma nessuna delle
ripartenze concluse della crescente è attribuibile a quel tetto.
Il rimedio del solo worker non basta sul fronte pieno. Il job comprende
anche il riproduttore aritmetico di FlatMap, negativo prima e positivo dopo.

## Riproduzione

### Scelte scartate e limiti

- Riserva tutta leggibile/scrivibile fin dall'avvio: il selftest passava,
  ma avrebbe addebitato al commit del kernel l'intera taglia finale.
  Sostituita prima delle misure da `PROT_NONE` e attivazione del prefisso.
- Nessuna ricostruzione da tabella vuota e nessun riordinamento degli slot:
  avrebbero perso lavoro o aggiunto una nuova politica di sostituzione.
- Nessuna ottimizzazione opzionale delle letture iniziali del database o
  della chiusura è stata fin qui aggiunta al codice mantenuto. Il banco
  raccolto misura la tabella; non dimostra un nuovo beneficio di una cache
  della valutazione, già negativa nella revisione precedente.
- La proposta lab2 resta da integrare: nel worker mantenuto il modello
  raccomandato passa i test, ma un modello ostile può ancora provocare il
  traboccamento della fusione o una lettura non limitata. Non dichiarare
  risolto quel rischio prima di portare anche la patch al codice lab2.

### Comandi

Dalla radice, PowerShell, sempre un job per volta, `SOL_FULLDB=1` e sola
etichetta `tabella`. Non impostare `SOL_HOST`: il wrapper sceglie il nodo.

```powershell
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh tabella 8 15 24 solver/cluster_jobs/tab_03_crescita.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh tabella 16 85 64 solver/cluster_jobs/tab_04_rete_finale.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

Il primo comprende i layout alternativi e il controllo negativo del
dimensionamento; il secondo la rete originale `punta_03_rete.sh`, con le
prove di crescita dentro `continuazione` anche sotto ASan+UBSan, e il test
avversario aggiuntivo. Non viene escluso alcun campo in più dai confronti.
`tab_02_rete.sh` verifica la proposta lab2 soltanto in una copia nello
scratch; `tab_lab2_repro.py` è il riproduttore indipendente. La proposta
non è applicata ai sorgenti posseduti dall'ingegnere lab2.
La patch riusa `read_bounded_regular_file`, introdotta da questa revisione:
se la si porta isolatamente, occorre portare anche quel lettore limitato.

Le misure del gestore sono in `tab_05_gestore.sh` (due coppie in ordine
ABBA), con `tab_12_gestore_16a.sh`, `tab_13_gestore_16b.sh` e
`tab_14_gestore_18.sh` per tenere separati i tre bersagli chiusi;
`tab_06_gestore_20.sh`,
`tab_07_gestore_22.sh` e `tab_08_gestore_14.sh`. Usano 28 processi, limite
del gestore 160 GiB, budget massimo 256 B0, configurazione di §7.3 e gli
strumenti del gestore esistenti. Ogni corsa registra il carico iniziale; se supera 28 viene ripetuta
una volta, conservando entrambe le cartelle. I tempi di parete resteranno
indicativi: conclusioni basate su espansioni, lavoro rifatto, CPU per
espansione, memoria e sessioni, con la dispersione fra ripetizioni.
Le misure storiche non sono misure
di questa revisione: fino a 18 pezzi la catena unica valeva 1,3–1,46 volte,
ma tratteneva 56–116 GiB nelle sessioni; a 20 pezzi il rifatto restava 44%.
