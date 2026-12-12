# Secondo giro di ottimizzazione del risolutore

Registro del 13 novembre 2026. Misure esclusivamente sul cluster, tramite
`scripts/cluster/sol_job.sh`, etichetta `solver2`, un lavoro per volta. Sorgenti
non committati; nessuna modifica alla specifica. I numeri intermedi non sono
una promessa di accelerazione finale.

## Metodo e riferimento

Il job **36511** ha congelato `solver`, `core`, `egdb_raw`, `egdb`, `verify`,
documenti e corpus in `$BUILD/round1-src`, con marcatore `FROZEN`. Le misure
successive confrontano binari costruiti da quelle copie immutabili. Compilatore
g++ 13.3, Release, un processo di ricerca alla volta, nessun `perf`.

Il riferimento è il **round 1**, non il vecchio `b9b90db`: sui 14 lavori,
5.082.073 espansioni, mediana di tre ripetizioni, 7,614 s di ricerca,
11,580 s di CPU, **667.491 espansioni/s**. `contatori_benchmark` passa:
14 lavori identici al riferimento storico e 11 certificati accettati.

I confronti A/B alternano l'ordine e usano mediane per lavoro. Il tempo
`tempo_ricerca` esclude la chiusura: per decidere sulle opzioni algoritmiche
si considerano anche chiusura, estrazione, autoverifica, apertura e tempo
totale del processo. Un lavoro IGNOTO è censurato, non viene chiamato risolto.
Il nuovo `benchmark_varianti.py` conserva ogni esecuzione in JSON e verifica
con `dama_verify cert` ogni risultato certo misurato.

## Esperimenti già misurati

| Job | Esperimento | Ricerca sul banco piccolo | Decisione |
|---|---|---|---|
| 36512 | indice comune percorso/archivio/PEND; cornici in deque; promemoria terminali inizializzato solo quando serve | 7,615 → 7,468 s, **×1,020**; CPU ×1,003 | contributo modesto; equivalenza superata |
| 36514 | cache globale diretta da circa 13 MiB, liste fino a 16 figli con chiavi e hash | 7,495 → 8,125 s, **×0,922** | spenta per difetto (`mib_successori=0`) |
| 36514 | stessa cache sul banco campagna da 2 milioni | round 1 14,539 → 15,371 s, **×0,946** | non adottata |
| 36518 | primo adattatore egdb con lotto speculativo dei soli valori | indice 7,489 → 7,794 s, **×0,961** | eliminata la doppia geometria nel passo successivo |
| 36521 | fusione di TCA, numeri e selezione in una scansione; tratto del padre calcolato una volta | 7,803 → 7,536 s, **×1,035** | tenuta; equivalenza superata |
| 36521 | due liste di successori residenti nella cornice, senza copia al riuso | 7,557 → 7,674 s, **×0,985**; due contro una **×0,988** | spente per difetto (`cache_profondita=0`) |
| 36521 | confronto SSE2 della chiave a 13 byte contro C++ | **×1,012** ricerca, ×1,008 CPU | differenza piccola; esperimento opzionale |
| 36521 | `cascadelake lto` | **×1,007** ricerca, ×0,991 CPU | nessun guadagno chiaro da solo |
| 36521 | `cascadelake lto pgo`, addestramento separato | 7,669 → 7,400 s, **×1,036**; CPU ×1,037 | utile; contatori e certificati equivalenti |
| 36524 | TT: record caldi da 32 byte, lavoro a parte, stesso spazio nominale e stessa sostituzione | 7,834 → 8,041 s, **×0,974**; campagna **×0,963** | spenta per difetto |
| 36524 | egdb singolo contro lotto per nodo, geometria già preparata | record: 7,367 → 7,780 s, **×0,947**; compatta **×0,939** | lettore singolo predefinito, lotto opzionale |
| 36526 | allineamento a 64 byte delle celle dell'indice comune | 7,589 → 7,489 s, **×1,013**; campagna **×1,004** | tenuto: capacità, hash e sequenza identici |
| 36544 | seconda lista della cornice allocata solo con cache a due liste: cornice da 224 anziché 288 byte | 7,098 → 7,094 s, sostanzialmente pari | tenuta per la memoria: due cornici per blocco libstdc++ da 512 byte |
| 36544 | `SOLVER_TT_CONTROL`: un byte conservativo di occupazione per secchio, prefetch e inserimento nei secchi vuoti | 7,118 → 7,257 s, **×0,981**; campagna **×0,997** | spenta; contatori identici anche con cache a due liste |

La cache globale aggiunge una sonda casuale e copia le liste nelle cornici.
Con questo generatore già veloce il costo supera il risparmio. L'esperimento
rimane riproducibile con `--mib-successori 16`, senza cambiare la ricerca.
Tutti i contatori e gli hash dei certificati del passo 36514 sono identici.

Il job 36524 conferma il problema già visto nel primo giro: risparmiare righe
di cache non basta quando si aggiungono istruzioni e puntatori ai manici della
tabella. La variante compatta conserva anche i byte riservati, così capacità
e memoria nominale sono le stesse; separa soltanto il lavoro. Passa tutti i
contatori e i certificati ma perde sui due banchi. Resta disponibile con
`SOLVER_TT_COMPATTA=ON` per confronti futuri, mai come selezione automatica.

Non è stato introdotto assembly: il gemello SSE2 confronta esattamente 13 byte
e ignora i tre byte di padding. Il selftest lo confronta col C++ su 100.000
coppie anche con padding diverso. Il guadagno del solo confronto non dimostra
un vantaggio rispetto al miglior C++ con PGO; il percorso predefinito resta C++.

## Profilo del riferimento

Job 36511, cronometri a sezioni, g++ 13.3 portabile. I cronometri sono invasivi;
le durate per sezione servono per localizzare il costo, mentre i rapporti di
velocità vengono dai binari senza cronometri. Apertura separata dalla ricerca.

| Sezione | ns per espansione | Quota sul totale cronometrato |
|---|---:|---:|
| stati dei figli | 536,0 | 21,5% |
| chiusura | 395,6 | 15,9% |
| MID | 372,7 | 15,0% |
| inserimento TT | 173,0 | 7,0% |
| estrazione/scrittura/autoverifica | 163,5 | 6,6% |
| numeri e selezione | 147,9 | 5,9% |
| hash e prefetch | 119,0 | 4,8% |
| successori | 118,7 | 4,8% |
| uscita | 93,4 | 3,8% |
| database | 62,2 | 2,5% |
| classificazione escluso database | 45,2 | 1,8% |
| archivio | 45,1 | 1,8% |
| esito | 30,0 | 1,2% |
| apertura | 183,7 | 7,4% |

5.082.073 espansioni; circa 2.304 ns/espansione cronometrati senza apertura,
contro 1.498 ns/espansione di `tempo_ricerca` nel binario senza cronometri
(che esclude anche le chiusure). Sono denominatori diversi, non due misure
della medesima durata.

## Strutture e confine del generatore

`Instance::ordered_children(key, keys, hashes)` è l'unico punto da sostituire
quando arriva il nuovo ingresso di `core`. La versione generica chiama
`successors`, conserva l'ordine normativo e calcola `key_hash` una sola volta.
Per la dama `successors` ordina ancora la chiave completa; per i grafi conserva
l'ordine scritto nel file. Il futuro override deve restituire gli stessi hash:
finché indice e politica TT restano quelli della specifica, cambiare hash è
un cambiamento algoritmico.

L'indice comune confronta sempre la chiave intera. Un record contiene presenza
in archivio, profondità sul percorso e indice in PEND; `stato` applica ancora
percorso, lemmi, archivio, PEND, TT. Nessun puntatore alle celle della mappa
sopravvive a un inserimento o a una cancellazione. Le viste dell'archivio
escludono le voci transitorie anche da dimensione e iterazione. Il selftest
controlla sovrapposizione dei tre usi, cancellazione, ricrescita e iterazione.

Le cornici sono in una deque: riferimenti stabili durante la ricorsione,
allocazioni per blocchi invece di un'allocazione per cornice. Non è un'unica
arena contigua: la profondità fino a 100.000 richiede che la crescita non
invalidi i riferimenti dei padri. Il promemoria dei terminali si inizializza
solo al primo ritorno terminale, mantenendo la regola della decisione 13.3.

## Lettore del database

Il percorso veloce usa `egdb`, con gemello `--lettore-db raw`. L'identità
del database è ricostruita nello stesso ordine della tabella CRC del lettore
raw, con le dimensioni effettive dei file già validati da `egdb`: non si apre
una seconda copia del lettore solo per ottenere il manifesto. Gli hash dei
certificati del banco sono anche una verifica di questa identità.

`flat_max_pieces=0` evita la decodifica anticipata privata in ogni processo;
i dati compressi restano mappature di file in sola lettura condivisibili dalla
cache del kernel. Indici, checkpoint e strutture di ricerca rimangono privati.
Il lettore non viene riaperto fra i lavori di `lotto`: una nuova Session per
lavoro, una sola Instance/database per processo. Questo è il percorso previsto
per un worker che esegue migliaia di lavori, invece di migliaia di invocazioni
`risolvi`.

Il lotto per nodo prepara valori puri per i successori alla prima espansione.
Il buffer appartiene alla cornice e rimane valido attraverso la ricorsione.
Passi geometrici e ablazione vengono controllati prima della lettura; i contatori
logici sono addebitati soltanto quando `stato` consuma la classificazione.
Le sostituzioni TT rimangono sequenziali nell'ordine originale: nessuna lista
di mancanze precomputata viene scambiata per lo stato corrente della tabella.
Una lettura singola ogni 64 mantiene il campionamento del tempo del database.

La preparazione a lotti resta selezionabile (`--batch-db si`) ma è spenta:
nel job 36524 i valori letti in anticipo non compensano il lavoro preparato
per figli che `stato` trova già in tabella. Il percorso singolo evita tutta
la preparazione quando l'Instance dichiara che il lotto è disattivato.
`lettori_database` confronta i tre percorsi con il database reale;
`lettori_sintetici` usa il generatore già presente in `egdb_raw/tests` per
coprire anche UNKNOWN, righe `.` e un colore non memorizzato, che il database
reale 2–8 non esercita. Il codice del generatore rimane in `egdb_raw` invariato.

## Opzione algoritmica: stati incrementali

`--stati-incrementali si`, **spenta per difetto**. Ogni cornice conserva le
stime aperte dei fratelli; rilegge il figlio appena visitato e tutte le prove
condizionali a ogni iterazione. Prima di entrare in MID rilegge sempre il
figlio selezionato: se è cambiato, aggiorna lo stato e riseleziona. Le stime
degli altri figli aperti possono non vedere trasposizioni recenti: cambiano
ordine, TCA e soglie, dunque questo percorso non è qualificato come pura velocità.

Il primo tentativo (36518) passava i certificati ma non il controllo negativo
C4: la mutazione senza abbassamento non produceva più il controesempio richiesto
nelle 600 prove. Il test non è stato toccato. La versione conservativa (36521)
torna alla ricostruzione letterale di tutti gli stati per il resto dell'attivazione
appena una discesa incontra una ripetizione o crea PEND. Passano entrambi i
controlli negativi, con rifiuto da parte di `dama_verify` e `ref`.

La revisione 36550 tentava di mantenere le stime anche dopo i cicli: rileggeva
le prove condizionali e sondava l'indice comune per invalidare i fratelli aperti
diventati percorso, archivio o PEND. Passavano l'equivalenza predefinita e i
certificati non mutati, ma falliva ancora il controllo negativo C4 sulle 600
prove. Scartata prima delle misure: è stata ripristinata la versione conservativa,
senza modificare o aggirare il test. Non è una prova di errore nel risolutore
non mutato, ma non soddisfa il criterio di ammissione richiesto.

36521, mediane di tre ripetizioni: b08 certo in 2,117 → 1,985 s complessivi;
b09 1,054 → 1,028 s. b12–b14 rimangono IGNOTO; gli altri guadagni sono piccoli
o assenti. Campagna: c01 3,809 → 3,701 s (entrambi IGNOTO), c02 4,067 → 3,972
(IGNOTO), c03 3,988 → 3,905 (IGNOTO), c04 4,378 → 4,373 (IGNOTO), c05 risolto
0,546 → 0,540 s. Non basta per raccomandarla come comportamento predefinito.

Argomento di correttezza: il percorso del padre prima e dopo una discesa è
identico. Le prove incondizionate, le confutazioni certe e i terminali sono
indipendenti dal percorso e restano validi durante l'attivazione. Le prove con
cond finita vengono sempre rilette dopo ogni uscita, quindi abbassamento e
troncamento sono osservati prima di costruire un nuovo record. Una stima
aperta vecchia resta positiva e finita: può guidare male la ricerca, ma non
giustifica un risultato risolto. Il figlio scelto viene convalidato prima di
MID per non entrare su un nodo ormai in archivio/PEND. Scarico e controlli
dei ranghi non cambiano; indizi e risultati condizionali non diventano mai
record certi in TT o archivio. Guardia, chiusura e budget rimangono attivi.

Proposta di modifica normativa se adottata: §3.7, riga di ricostruzione di S;
§3.5 per consentire stime aperte conservate nella cornice; §3.6/4.2 per dire
che numeri e TCA possono usare queste stime. Nessuna modifica proposta alle
regole di §4.4–4.7, all'archivio o al controllore.

## Opzione algoritmica: inizializzazione per mobilità

`--iniz mobilita`, spenta per difetto. INIZ restituisce `(1,bf)` nei nodi OR
e `(bf,1)` negli AND, con bf almeno 1. Dama usa `count_successors`, i grafi
la dimensione della lista già caricata. Il gancio casuale dei test conserva
la precedenza prevista per i semi di INIZ. Le reinizializzazioni dopo uno
scarto usano la stessa INIZ, come nella specifica.

Correttezza: tutti i valori iniziali sono positivi e finiti; non sono mai
stati risolti. Nessuna modifica a PEND, ranghi, regole di scarico, archivio,
foglie o verifica. È l'euristica già proposta in §3.4, resa selezionabile.
Servirebbe aggiungere il parametro a §2.8/9.5, non cambiare i teoremi di §4.

36521, tre ripetizioni: b03 risolto 0,114 → 0,066 s complessivi; b09 1,054 →
0,714 s; b11 0,216 → 0,176 s. b13 passa da IGNOTO a NON_PERDE certificato
in 1,392 s, ma b08 passa da NON_PERDE a IGNOTO con lo stesso budget: non si
può chiamare il suo tempo minore un'accelerazione. b04 e b05 peggiorano.
Nella campagna c03 passa da IGNOTO a NON_PERDE, certificato verificato, in
2,858 s; c05 è risolto in 0,356 contro 0,546 s (round 1: 0,633 s).
c01, c02 e c04 restano IGNOTO. È promettente per alcune posizioni, non una
scelta generale sulla sola base di questo insieme piccolo.

## Opzione algoritmica: invecchiamento della sostituzione

`--invecchiamento-tt si`, spenta per difetto. Le classi di sacrificio restano
copie, terminali/indizi, aperti. Fra gli aperti si confronta il lavoro diviso
per 2 per ogni epoca trascorsa dall'inserimento. Un'epoca vale la potenza di
due immediatamente superiore a capacità/32 inserimenti, almeno un inserimento.
Dopo 32 epoche la priorità numerica è zero anche per un lavoro saturo. Parità
sempre alla prima voce del secchio. Non si aggiornano le età sulle letture.

Quattro byte di età per voce sono privati, allocati soltanto con l'opzione
attiva e inclusi in `tt_byte` e nel controllo della memoria dichiarata. Il
confronto va quindi letto con questa memoria aggiuntiva dichiarata; non ci
sono più voci utili rispetto al riferimento.

Correttezza: cambiano soltanto le vittime fra voci APERTO non bloccate. Nessun
risultato condizionale entra in TT come risolto, l'archivio non viene eliminato,
PEND non viene toccato. Tutti i dati riutilizzati hanno la stessa semantica.
Servirebbe una variante esplicita di §5.3 e la dichiarazione dei byte in §5.5/9.4.
Il selftest forza la scadenza di un lavoro saturo e controlla che una voce
bloccata sopravviva anche dopo molte epoche.

36524, campagna da due milioni, tre ripetizioni: c01 4,002 → 4,225 s,
c02 4,245 → 4,590 s, c03 4,229 → 4,554 s, c04 4,522 → 4,689 s
(sempre IGNOTO); c05 risolto 0,649 → 0,702 s. L'allocazione anticipata
delle età costa circa 100 MiB per la tabella da 1 GiB e pesa sui lavori
brevi. Questo banco non riempie la tabella: serve il caso da 8 MiB per
valutare la politica. Entrambi i controlli negativi C3/C4 passano.

## Opzione algoritmica: chiusure programmate

`--chiusura-periodica N`, predefinito 0 (spenta). Prima chiusura dopo N
espansioni; dopo ogni chiusura ordinaria l'intervallo raddoppia e riparte
dall'espansione corrente, comprese quelle forzate. La guardia di stallo resta
attiva. Il medesimo percorso di eccezione STALLO svuota percorso e PEND, poi
esegue la chiusura già esistente. Con questa opzione `stalli` conta anche
gli arresti programmati; `chiusure` mantiene il significato consueto.

Correttezza: l'anticipazione cambia il grafo esplorato, non il criterio che
lo chiude. La frontiera non è mai buona né cattiva. Il massimo punto fisso
archivia soltanto insiemi chiusi; le confutazioni seguono ranghi decrescenti;
nessuna informazione di percorso entra nella chiusura. Lo svuotamento usa
lo stesso troncamento della guardia e non conserva ipotesi. La crescita
degli intervalli limita la ripetizione delle scansioni senza cambiare tali
invarianti. Proposta normativa: variante di §4.3.1/3.9 e relativo parametro
in §2.8/9.5; nessuna modifica a §4.4–4.7 o al formato dei certificati.

36524, 14 lavori, tre ripetizioni: N=1000 riduce b01 da 0,060 a 0,047 s,
b04 da 0,326 a 0,242 s, b05 da 0,147 a 0,095 s. b08 è risolto in
2,198 contro 2,123 s; b12/b13 restano IGNOTO e aggiungono tempo di chiusura;
b14 resta IGNOTO e passa da 2,107 a 3,784 s. N=10000 non migliora il quadro.
Nessuna raccomandazione generale a favore sulla base del banco piccolo.
Anche qui C3/C4 passano senza modificare i test.

## Carico realistico e riproduzione

`tests/benchmark_realistico.txt` fissa due posizioni nella regione d'apertura,
10^8 espansioni, tetto di 60 secondi di ricerca, database 2–8 con ablazione a 6,
tabella 2 GiB oppure 8 MiB.
Il primo caso mette sotto pressione cache/TLB; il secondo la sostituzione.
Si riportano risolti, tempo complessivo, ricerca, chiusura, espansioni/s,
sostituzioni e RSS, senza attribuire un tempo di soluzione ai casi IGNOTO.

I job riproducibili sono in `solver/cluster_jobs/`. Dalla radice del worktree,
in PowerShell:

```powershell
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 4 18 10 solver/cluster_jobs/04_database.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

Le copie `$BUILD/*-src` e i relativi binari separano i passi. Non rilanciare
`01_baseline.sh` per aggiornare il riferimento: il marcatore lo lascia congelato.
Le prove locali sono esclusivamente compilazione a un thread con `nice -n 19`
e selftest; nessuna misura locale, nessuna copia del database in WSL.

## Recupero della validazione e ultimo esperimento puro

Il lavoro completo 36527 era stato avviato prima dell'interruzione. Il wrapper
locale non era più collegato alla ripresa; il job 36544 (`12_resume.sh`)
recupera la sua cartella di risultati, poi ricompila i sorgenti correnti e
riesegue l'equivalenza prima dei nuovi esperimenti. Nessun accesso diretto al
cluster e nessun lavoro concorrente con la stessa etichetta.

Due modifiche pure erano rimaste a metà: la cornice con la seconda lista
allocata soltanto con `cache_profondita=2` (224 byte sul target, due cornici
per blocco libstdc++ da 512), e `SOLVER_TT_CONTROL`, un byte conservativo per
secchio. La seconda resta spenta dopo la regressione misurata. Il byte evita di leggere
voci sicuramente vuote e guida il prefetch; stato e chiave completa vengono
sempre controllati. Un secchio sicuramente vuoto sceglie direttamente la
voce zero, esattamente come la scansione. Inserimenti e rimozione degli indizi
mantengono l'indicazione; un bit acceso può sovrastimare l'occupazione. Il
gemello `find_reference` legge tutte le quattro voci. Il selftest aggiunge
60.000 operazioni con reset, blocchi e rimozioni e confronta le due ricerche,
con invecchiamento spento e acceso. Compilazione locale e selftest correnti:
16.572 controlli, zero errori. Il confronto sul cluster è nel job 36544.

Il job 36527 non ha terminato la suite: il registro recuperato contiene 35
test completati su 40, senza JUnit finale. La causa esatta dell'interruzione
non è stata recuperata e quei cinque test non sono considerati superati.
I dodici test predefiniti risultano completati, compreso `contatori_benchmark`;
anche le sette esecuzioni incrementali e le sette mobilità erano completate.
Restavano `invecchiamento_grafi_casuali`, `invecchiamento_reali` e
`periodica_grafi_casuali`, `periodica_reali`, `periodica_ablazione`.
Il job 36551 ricompila il sorgente finale e ripete i dodici test predefiniti,
i sette incrementali e questi cinque: 24 esecuzioni, senza ridurre
campioni, quote, budget o verifiche. Le altre opzioni hanno la stessa logica
già provata; i cambiamenti residui riguardano la cornice e l'esperimento TT spento.
L'esito effettivo, incompleto per errori di scrittura, è riportato sotto.

## Apertura del database e 28 processi sul nodo

Job 36527, risultati recuperati in `36544/previous-full`: nove aperture calde
del processo `classifica` vuoto, mediana **0,13984 s raw → 0,11048 s egdb**.
Non è una misura del file system lento del portatile né dell'intero database
da 118 GB. Il lotto di 1.000 problemi terminali usa una sola istanza e una
sola apertura: **3,662 s complessivi**, con tutti i 1.000 certificati verificati
separatamente. Per un worker che svolge migliaia di problemi, `lotto` è il
confine già disponibile per condividere database e classificatore nel processo;
ogni problema ha una Session nuova, senza condividere TT o prove condizionali.

La prova con 28 processi, ciascuno con tabella nominale da 2 GiB e un milione
di espansioni sulla stessa apertura, termina per tutti i processi e li raccoglie:

| Build | Tempo del gruppo | Espansioni/s aggregate | Picco PSS gruppo | Massimo RSS per worker |
|---|---:|---:|---:|---:|
| round 1 | 5,537 s | 5.056.628 | 60,67 GiB | 2,32 GiB |
| puro con PGO | 5,316 s | 5.267.021 | 59,65 GiB | 2,34 GiB |

È una prova di coesistenza e pressione sulla memoria con lavoro identico,
non una previsione di throughput di 28 problemi diversi. Dati compressi del
database mappati in sola lettura sono condivisibili dal kernel; gli indici e
i checkpoint decodificati sono privati. Il picco privato del gruppo candidato
è 59,65 GiB: serve quindi memoria per le TT di tutti i worker, non soltanto
per la mappatura del database. Nessun demone o processo di lavoro viene lasciato
in esecuzione dallo strumento `worker_load.py`.

## Confronto finale puro e profilo dopo

Il job **36551**, sul nodo cpu04, confronta il round 1 congelato con il sorgente
finale, `cascadelake lto pgo`. Cinque ripetizioni alternate sul banco piccolo,
tre sulla campagna; mediane per lavoro e loro somma. La campagna resta quella
esistente da due milioni, non va confusa con il carico realistico da un minuto.

| Insieme | Round 1 ricerca | Finale ricerca | Round 1 → finale espansioni/s | Fattore ricerca | CPU totale round 1 → finale |
|---|---:|---:|---:|---:|---:|
| 14 lavori | 7,797 s | 6,879 s | 651.817 → 738.795 | **×1,133** | 11,980 → 10,570 s |
| 5 lavori campagna | 15,249 s | 10,777 s | 495.615 → 701.276 | **×1,415** | 20,380 → 15,280 s |

Tutti i contatori non temporali coincidono in entrambi gli A/B. Sul banco
piccolo le 5.082.073 espansioni sono identiche; i tre IGNOTO restano IGNOTO.
Il controllo storico `contatori_benchmark` passa sia nel build portabile
sia nel build PGO: **14/14 lavori, 11/11 certificati verificati**, compresi gli
hash dei certificati e di `figli.txt`. Il portabile con la precedente cornice,
36527, misurava ×1,077 ricerca e ×1,068 CPU; il cambio di cornice isolato nel
36544 è neutro. Non c'è una nuova misura A/B portabile finale nel 36551.

Profilo finale portabile a sezioni, 36551, confrontato con 36511; ns per
espansione. L'istrumentazione è invasiva e non serve per il rapporto di velocità:

| Sezione | Round 1 | Finale |
|---|---:|---:|
| stati dei figli | 536,0 | 444,3 |
| chiusura | 395,6 | 401,0 |
| MID | 372,7 | 383,6 |
| inserimento TT | 173,0 | 177,4 |
| numeri e selezione | 147,9 | 110,1 |
| hash/prefetch | 119,0 | 94,3 |
| successori | 118,7 | 177,5 |
| uscita | 93,4 | 108,5 |
| database | 62,2 | 16,1 |
| archivio | 45,1 | 42,7 |
| estrazione/scrittura/autoverifica | 163,5 | 525,0 |
| apertura | 183,7 | 154,6 |

L'hash dei successori è ora prodotto nell'interfaccia `ordered_children`,
cronometrata con i successori: la variazione di quella riga include uno
spostamento di attribuzione. L'estrazione del 36527 era 163,4 ns/espansione;
il 36551 precede gli errori di scrittura descritti sotto, dunque il suo costo
di estrazione anomalo non viene attribuito a una regressione del kernel.
Figli, MID e chiusura restano i costi principali. Non è stato ottenuto un
grande fattore generale rispetto al round 1; non si moltiplicano fra loro i
piccoli rapporti dei singoli esperimenti per stimarne uno.

## Bilancio delle opzioni algoritmiche

Le seguenti sono somme delle mediane del tempo complessivo del processo
(`wall`, comprensivo di apertura, chiusura, estrazione e autoverifica), su tre
ripetizioni alternate. I verificatori esterni sono esclusi dal tempo, ma ogni
risultato certo misurato è stato accettato. Questi job precedono il build PGO
finale; non sono un confronto fra un'opzione PGO e il round 1.

| Opzione / job | Insieme | Risolti riferimento → opzione | Tempo complessivo riferimento → opzione |
|---|---|---:|---:|
| incrementali / 36521 | 14 lavori | 11 → 11 | 11,840 → 11,728 s |
| incrementali / 36521 | campagna | 1 → 1 | 16,787 → 16,491 s |
| mobilità / 36521 | 14 lavori | 11 → 11, insieme diverso | 11,840 → 7,301 s |
| mobilità / 36521 | campagna | 1 → 2 | 16,787 → 12,315 s |
| invecchiamento / 36524 | campagna | 1 → 1 | 17,646 → 18,760 s |
| chiusura N=1000 / 36524 | 14 lavori | 11 → 11 | 12,230 → 14,476 s |
| chiusura N=10000 / 36524 | 14 lavori | 11 → 11 | 12,230 → 15,080 s |

Queste somme comprendono lavori censurati: **non sono tempi per risolvere
l'intero insieme**. I tempi delle singole soluzioni e i cambi di copertura
sono nelle sezioni delle opzioni sopra. In particolare mobilità perde b08 e
guadagna b13: il totale più basso non dimostra un'accelerazione uniforme.
I JSON storici non hanno il tempo CPU del processo; il nuovo misuratore lo
registra separatamente con `getrusage`, ma non è stato possibile eseguirlo
dopo il blocco. Non si ricava la CPU dal solo tempo di ricerca.

Raccomandazione: **tutte e quattro restano spente**. Mobilità merita una prova
come variante di una campagna, dato il nuovo c03 risolto, ma non come default.
Il riuso incrementale conservativo dà guadagni piccoli sui casi già misurati;
serve il caso aperto senza cicli da un minuto per valutarlo. Invecchiamento
va giudicato con tabella piena, non con questa penalità d'apertura. Le chiusure
periodiche migliorano alcuni cicli piccoli, ma il costo globale qui aumenta.
Inoltre la validazione completa delle ultime due opzioni resta da terminare.

## Esito dei test e blocco del cluster

Il job 36551 termina CTest dopo 2.596,72 s: 15 test PASS, due fallimenti di
ablazione ammessi dal brief, **sette esecuzioni non valide per errori di
scrittura**. Il controllo `check_ctest.py` fallisce correttamente; non si
presenta questa esecuzione come suite superata.

| Gruppo nel 36551 | Esito |
|---|---|
| predefinito | selftest, obbligatori C1–C5/C3–C4, corpus, differenziale, robustezza, reali V, classifica DB, entrambi i lettori, contatori: PASS; casuali: scrittura fallita |
| ablazione predefinita | solo quote PERDE k=5 sotto soglia; 229/229, B16/W13 per entrambi gli m: ammesso |
| incrementali | obbligatori inclusi C3/C4, corpus, differenziale, robustezza, reali: PASS; casuali: scrittura fallita |
| ablazione incrementali | solo quote PERDE k=5; 229/230, m1 B16/W13, m2 B16/W14: ammesso |
| invecchiamento | casuali e reali: scrittura fallita; gli altri cinque erano completati nel 36527 |
| periodica | casuali, reali, ablazione: scrittura fallita; gli altri quattro erano completati nel 36527 |

Esempi dal registro: `grafi_casuali` non può creare
`grafi_casuali_b3evgy33/g02390/j20_certificato.txt.tmp`;
`invecchiamento_reali` non può creare `reali_nyanssaq/finta/j7279_certificato.txt.tmp`.
Il successivo riepilogo mancante è una conseguenza del lotto interrotto.
Non è emerso un certificato errato accettato o un difetto riproducibile della
ricerca non mutata. Questi errori non sono però una prova di correttezza dei
casi non completati.

Dopo il 36551, **due invocazioni del wrapper terminano con codice 1 prima di
stampare nodo e id del job**, senza diagnostica: prima con le cartelle complete,
poi con il solo `solver`, per inviare il job di diagnosi e pulizia dei nostri
temporanei. Nessun nuovo id è assegnato. Un problema di spazio/inode/quota è
plausibile dati gli errori di scrittura, ma **non è stato accertato**: il job
`15_storage.sh` non è riuscito a partire. Quel file controlla il percorso
risolto sotto il solo `$BUILD` di solver2 e rimuove soltanto i residui di
`test_tmp` di job già terminati. Non sono stati usati ssh, qsub, scp o qdel
diretti. Come richiesto, dopo il tentativo di correzione fallito si interrompe
l'uso del cluster. Nessun processo locale di compilazione o wrapper resta attivo.

**Il carico realistico richiesto non è stato eseguito.** Non ci sono numeri da
riportare per 10^8 espansioni/un minuto, né tempi di soluzione, né sostituzioni
a tabella piena per queste opzioni. Il banco campagna da due milioni e la prova
da un milione con 28 worker non li sostituiscono. È una parte obbligatoria
rimasta incompleta a causa del blocco, insieme ai sette test da ripetere.

## Ripresa riproducibile e limiti

Quando il problema di accesso/scrittura è risolto, usare sempre lo stesso
wrapper ed etichetta, un job alla volta:

```powershell
# Diagnosi/pulizia esclusivamente dei nostri temporanei remoti
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 1 8 2 solver/cluster_jobs/15_storage.sh solver
# Sette esecuzioni non valide del 36551, senza ridurre i test
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 16 115 32 solver/cluster_jobs/16_retest.sh solver core egdb egdb_raw verify ref corpus scripts docs
# Tutte le varianti, tre ripetizioni alternate, certificati verificati
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh solver2 1 115 16 solver/cluster_jobs/09_realistic.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

`09_realistic.sh` usa il binario finale già costruito in `$BUILD/release-opt`;
`14_validation.sh` lo ricostruisce se necessario, con addestramento PGO separato
e controlli meccanici prima dei test. Non rilanciare 01 per sostituire il round 1.
I risultati sono sotto `_cluster/solver2/<id>`; il 36527 è recuperato sotto
`36544/previous-full`. `cluster_jobs/summarize.py` legge i JSON, senza lanciare
il solver. Il misuratore nuovo conserva comando, esito e motivo, CPU, wall,
contatori, RSS e risposte del checker; gli IGNOTO restano censurati.

Ultima verifica locale consentita: build `sol-solver-dev`, un thread con
`nice -n 19`, selftest 16.572 controlli e zero errori; nessuna suite lunga o
misura locale. Cambiamenti soltanto in `solver/` e in questo documento,
non committati. Nessuna modifica di `docs/RISOLUTORE.md`.

Limiti: il database misurato è 2–8, non l'intero 118 GB; il comportamento
dei checkpoint privati e la memoria di 28 worker con 10 pezzi vanno misurati.
Non raccomando cambi di default algoritmici prima di completare i test e il
carico realistico. Il passo successivo sul kernel è integrare il nuovo ingresso
del generatore nel solo override `DamaInstance::ordered_children`: produrre
le stesse chiavi, nello stesso ordine, e gli hash richiesti; materiale e
classificazione opzionale potranno alimentare il gancio già separato del lettore.
Per un grande fattore serve poi ridurre le riespansioni e la ripetizione del
lavoro ciclico, con invalidazioni esplicite delle dipendenze e chiusure locali
verificate, non ulteriori ritocchi del confronto di chiavi. Questa è una
direzione da sperimentare, non un risultato ottenuto.
