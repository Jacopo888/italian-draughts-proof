# Revisione del lavoratore

Registro del 14 novembre 2026, copia `sol/lavoratore`. Modifiche limitate a
`solver/` e a questo documento. Prove pesanti e misure soltanto sul cluster,
tramite `scripts/cluster/sol_job.sh`, etichetta `lavoratore2`, un job per volta.

Il confronto dei risultati segue la specifica 3.11: certificati e file di
risultato identici; statistiche senza tempi e memoria; configurazione senza
data, riga di comando e relativa impronta. L'identità letterale di **tutti** i
file non è una proprietà del formato attuale, neppure fra due lavori nuovi:
tempi, RSS, data, percorso d'uscita e impronta dell'eseguibile sono variabili.
Le prove non devono escludere altri campi per nascondere differenze.

## Parte 1: correttezza

Letti integralmente LAVORATORE_PER_LAVORO,
CONTINUAZIONE_DEI_LAVORI e LABORATORIO_1_STIME_INIZIALI; consultati specifica,
storia del nucleo e protocollo del wrapper.

### Tabella riusata

Verificati `find`, gemello di riferimento, `insert`, scansione occupazione,
conteggio blocchi e rimozione indizi. Nel formato predefinito controllano la
generazione prima di usare chiave, blocco, numeri o lavoro. `reset` riscrive
tutti i campi logici e `stamp` assegna la generazione corrente. Le strutture
ausiliarie opzionali (età e byte di controllo) sono nuove per ogni lavoro.
Il pool libera un prestito soltanto dopo `wait4`, non alla ricezione del
risultato. Le sessioni non ricevono memoria condivisa del pool.

Il giro 31→1 azzera **l'intero prestito**, anche se la tabella del lavoro è
più piccola. L'aggiornamento della generazione viene dopo l'azzeramento:
un figlio ucciso durante l'azzeramento lo fa ripetere al successivo, mentre
un figlio ucciso dopo lascia una generazione che il successivo non vede.
Nessun errore individuato in questo argomento. Il selftest usa una vera
mappatura condivisa e 96 figli, tabelle da quattro e otto voci, generazioni
che fanno più giri, stati avvelenati e lavoro massimo. Uccide anche un figlio
dopo scritture parziali: nessuna voce precedente viene trovata o protegge un
secchio dalla sostituzione. La suite `lavoratore` esercita inoltre il pool
reale del servizio, con prestiti contemporanei, lavori interrotti e tag nuovi.

### Continuazione e protocollo

1. **Media, ambiguità dei tag.** Una sessione sospesa e un nuovo lavoro
   potevano avere lo stesso tag: le risposte non identificavano più un solo
   tentativo. Riproduttore: sospendere `sessione held`, poi inviare
   `lavoro held`. Job **36657**, vecchio eseguibile: risponde `avviato held`.
   Correzione: rifiutare un tag già in uso prima di avviare o continuare.
   Test: `adversarial_protocol` in `test_continuazione.py`.
2. **Alta per disponibilità, invio bloccante nel servizio.** Sospendere una
   sessione, fermarla con SIGSTOP, inviarle una continuazione da 300.000 byte
   e poi una richiesta malformata di controllo. Il servizio restava nel ciclo
   `send/EAGAIN/poll`, senza leggere richieste né raccogliere altri figli.
   Riprodotto nel job **36657** (nessuna risposta entro il limite).
   Correzione: accodare il messaggio e inviarlo quando il ciclo principale
   riceve POLLOUT, senza attese interne. Stesso test, con ripresa e uccisione
   garantite della sessione ferma nel `finally`.
3. **Media, gara di morte del relatore.** Fra `fork` e `prctl(PDEATHSIG)` la
   sessione poteva morire: il relatore armava il segnale dopo la morte del
   padre e restava vivo. Correzione minima: salvare il PID della sessione
   prima del fork e controllare `getppid()` dopo `prctl`, come già fa il
   figlio del servizio. Guasto deterministico `orfano_relatore`: il relatore
   uccide la sessione prima di armare il segnale; non deve scrivere l'esito.
4. **Alta fuori dal regime del gestore, limiti temporali non finiti.**
   `--max-secondi nan` e `inf` erano accettati da `stod`: il primo rendeva
   inefficace quel confronto temporale, il secondo poteva valere come unico
   budget senza imporre un arresto temporale. Correzione:
   `isfinite` nel parser; anche l'intero fuori intervallo dà ora errore
   d'uso. Test: nan, inf, -inf e 1e999 rifiutati con codice 2.
5. **Media, consumo senza limite su input incompleto.** Una riga senza LF
   poteva far crescere il buffer del servizio fino a esaurire la memoria.
   Limite nuovo: 1 MiB per riga, scarto fino al LF e risposta di errore
   `fine - 2 ...`. Anche i tag vuoti o contenenti spazi sono rifiutati.
6. **Media, copertura del test.** `run_chains` drenava senza confrontarli i
   lavori di riferimento ancora in corso quando l'ultima catena terminava.
   Il ciclo ora resta attivo fino al ritorno di tutti i riferimenti e
   confronta ogni tentativo effettivamente eseguito. Nessuna esclusione di
   campi aggiunta. Le attese hanno ora un limite anche dentro `readline`.
7. **Media, aritmetica dei parametri estremi.** La somma `a+b` di ε era
   calcolata a 64 bit prima del prodotto a 128: con a=2^64−1 e b=1,
   `g(1)` valeva 2 invece di MAXF+1. Anche profondità e rimescolamento
   della valutazione potevano moltiplicare prima del limite a MAXF e
   traboccare. Intermedi a 128 bit e saturazione prima della conversione;
   selftest con valori estremi e oltre cento profondità. I parametri
   raccomandati non arrivano a questi casi.
8. **Alta con richieste ostili, dimensionamento della tabella.**
   `TT::init(UINT64_MAX)` arrotondava a zero e creava una tabella di quattro
   voci; altre dimensioni potevano traboccare nella lunghezza degli array.
   Controllo prima di arrotondamento e prodotto, con margine per allineamento.
   Il selftest richiede errore d'uso invece del ritorno normale.
9. **Bassa, tempi di sezione falsati dall'attesa.** `t_start` veniva spostato
   alla continuazione, ma gli inizi dei timer MID e chiusura già sullo stack
   restavano invariati: `tempo_ricerca` poteva superare `tempo_totale` dopo
   una lunga attesa. Aggiunto un orologio attivo con lo stesso spostamento.
   Test: attesa intenzionale di 200 ms fra due passi; la somma dei tempi
   ricerca/chiusura non deve superare il tempo totale. Nessun contatore di
   ricerca o punto di arresto cambia.
10. **Media, cartella del tentativo riusata.** `continua` accettava la
    cartella del tentativo precedente (o una con file di un altro tentativo).
    Un vecchio certificato poteva rimanere accanto a un nuovo `IGNOTO`.
    Riproduttore: sospendere un lavoro, continuarlo indicando la stessa
    `--uscita`; il protocollo promette invece una cartella nuova. Correzione:
    `rifiutato ... uscita_gia_usata`, prima di aprire i nuovi log. Non si
    cancellano risultati già durevoli. Test: due cartelle riusate e confronto
    dei loro byte prima/dopo il rifiuto.
11. **Alta per la memoria, limite dell'archivio controllato troppo tardi.**
    Il controllo avveniva soltanto alla prossima espansione. Uno scarico
    poteva inserire un'intera componente oltre il limite e terminare già
    risolto, senza incontrare più alcun controllo. Riproduttore minimo:
    ciclo `r W -> a; a B -> r`, `--mib-archivio 0`: prima restituiva
    `NON_PERDE` e archiviava due record. Correzione: controllare lo spazio
    prima di ogni record PE e prima di ogni componente NP, inserita intera
    o per nulla. In MID il controllo precede l'uscita dall'attivazione, così
    il normale percorso d'interruzione tronca PEND e sblocca la tabella.
    I numeri di un risultato che non può essere archiviato tornano a INIZ,
    anziché lasciare zero o INF in una voce aperta. Test: NP e PE con
    archivio nullo, archivio vuoto e nessun blocco/pendente dopo l'arresto.
12. **Media, altre dimensioni che traboccavano.** `--mib-tabella 2^44`
    diventava zero byte nello shift; anche il calcolo della memoria
    dichiarata poteva avvolgersi. Con `max_pendenti=2^63`, tabella 16 MiB,
    archivio zero e memoria dichiarata 128 MiB, il preflight contava zero
    byte per PEND e accettava. Dimensioni in MiB ora validate prima degli
    shift, somma e prodotti del preflight a 128 bit. Test CLI per quattro
    dimensioni e per il prodotto dei pendenti.
13. **Media, limite PEND superato sull'ultimo risultato condizionato.**
    Come per l'archivio, il controllo alla sola espansione successiva non
    impediva all'ultimo ritorno di aggiungere un pendente oltre il limite.
    Riproduttore: il ciclo di due nodi del punto 11, `max_pendenti=0` e
    chiusura finale disattivata. Controllo prima del ritorno condizionato,
    dentro il percorso protetto di MID: l'interruzione tronca la coda e
    rilascia i blocchi. Selftest e catena con confronto da capo.
14. **Media, il rifiuto delle cartelle usate dipendeva ancora dal vecchio
    percorso.** ASan nel job 36674 ha osservato un rifiuto
    `uscita_non_creabile` durante una continuazione valida, mentre il test
    eliminava le cartelle già confrontate. La guardia introdotta al punto
    10 ricalcolava anche il percorso canonico della cartella precedente:
    un'eliminazione concorrente o un'archiviazione con permessi diversi
    potevano farlo fallire, pur essendo creabile la nuova uscita. Riproduttore
    deterministico: sospendere, togliere i permessi di attraversamento al
    genitore della vecchia cartella, continuare in una cartella indipendente.
    Correzione: conservare il percorso risolto alla creazione del tentativo;
    alla continuazione si controlla solo la nuova cartella. Il rifiuto dei
    riusi e dei file già durevoli resta attivo. Test nel protocollo, con
    ripristino garantito dei permessi e confronto dei file col lavoro da capo.

### Valutazione iniziale

Nel percorso raccomandato il materiale è limitato a ±160 mezze pedine,
la classe a −2..2, la mobilità a 256 successori, i pesi a 10^6. La quiete
fa soltanto prese: ogni arco elimina almeno un pezzo; in più ha profondità
massima 16 e tetto 256 nodi interni di presa (le foglie visitate possono
essere più di 256). Non può ciclare. Il contatore locale si azzera a ogni
valutazione; l'ordine è quello deterministico di `core::generate_successors`.
Si legge il database veloce soltanto su posizioni quiete per entrambi,
con pezzi di entrambi i colori e rispettando copertura e ablazione. Valori
sconosciuti ricadono sul materiale. Il lettore raw e la tabella finta non
sono usati da questa euristica: è un limite esistente, registrato qui;
la classificazione dei terminali continua invece a usare il lettore scelto.
Nessun errore di ciclo, accesso non inizializzato o dipendenza dagli
indirizzi individuato. I possibili traboccamenti con le opzioni estreme
sono quelli del punto 7, corretti senza cambiare i parametri raccomandati.

Verificati i contatori di ricerca, i due budget di espansione, il limite
dell'archivio, il cambio `certifica_perde`, le cache dei successori e del
database, l'ordine delle mappe e il confronto dei campi della chiave (il
padding non si legge). Nessun numero casuale o indirizzo decide la ricerca;
il solo generatore dipendente da PID e orologio è il guasto esplicito dei
test. Le chiusure e i PEND restano sullo stack del padre al punto di pausa;
il relatore usa pagine private. L'estrazione **non è sola lettura**: può
fare ricerche supplementari, scrivere archivio e tabella e consumare budget.
Anche l'uscita dalle attivazioni e la chiusura finale li modificano: togliere
il fork richiederebbe un diverso meccanismo di isolamento, non basta chiamare
lo scrittore sul padre.

Le pause sono soltanto ai controlli del budget di ricerca, dentro MID o
nella costruzione del grafo della chiusura. L'estrazione non sospende:
consuma il suo budget nel relatore. Le prove attraversano il cambiamento
del budget derivato a 100.000 espansioni e forzano anche un budget di
estrazione di uno. Altre catene attraversano la seconda ricerca in modo
`certo`, dopo un indizio non certificato. Tempi limite reali restano
intrinsecamente dipendenti dalla macchina; il regime deterministico del
gestore usa budget di espansioni. I cronometri di sezione a cicli del
profilatore sono usati qui solo su lavori da capo: non sono un orologio
attivo corretto per sospensioni arbitrarie.

Il fork del servizio avviene nel thread che esegue il programma; l'altro
thread è fermo in `pthread_join`. Non ci sono thread di lettura del database
attivi a quel punto. I mutex del lettore raw sono rilasciati prima di tornare
alla ricerca; il punto di pausa non sta dentro una lettura. Questo controllo
vale per l'attuale programma Linux/glibc, non autorizza ad aggiungere thread
di lavoro al servizio senza riesaminare il fork.

Il gestore installa il segnale di morte del servizio; i figli chiudono la
pipe SIGCHLD e i socket delle altre sessioni. Il relatore chiude il socket
di controllo. `wait4` raccoglie relatori e lavori; EOF elimina le sessioni
sospese e aspetta i lavori attivi, secondo il protocollo. Se il fork del
relatore fallisce, la sessione termina come un lavoro normale e scrive gli
stessi risultati: provato con il guasto `fork_fallisce`. Un OOM che uccida
il processo resta un lavoro perso da rilanciare; non esiste una garanzia di
scrittura dei file dopo un SIGKILL.

## Parte 2: velocità e memoria

Il job **36659** (cpu05, carico iniziale 0,38 su 8 CPU richieste) ha
misurato il riferimento corretto prima delle modifiche di velocità, con
`SOLVER_PROFILE=ON`, un milione di espansioni e tabella per quattro milioni,
database completo 2–10. Tempi esclusivi dei cronometri, ns/espansione:

| Radice | Numeri e mobilità | Quiete senza DB | DB della quiete | Totale INIZ |
|---|---:|---:|---:|---:|
| A00W | 120,3 | 152,3 | 15,7 | 288,3 |
| A02B | 107,9 | 144,8 | 5,8 | 258,5 |
| M00W | 127,6 | 153,1 | 222,1 | 502,8 |
| M02B | 115,6 | 138,0 | 280,8 | 534,4 |

Sono misure con cronometri invasivi, da usare per attribuire il costo; i
rapporti di velocità riportati sotto usano i binari senza cronometri. I soli accessi DB
della classificazione costano rispettivamente 34,6 / 30,2 / 47,7 / 42,9
ns/espansione: i contatori normali delle letture non descrivevano la parte
dell'euristica, che legge senza contarle.

**Esperimento scartato, job 36660:** cache privata da 8192 posti del risultato
completo per (posizione intera, obiettivo). La tabella di trasposizione
conserva già quasi tutti i numeri: la cache riusa soltanto 71 / 94 / 82 /
806 valori su circa due milioni di valutazioni per radice (0,003–0,040%).
Non accelera il banco, anzi aggiunge circa l'1%; rimossa. Non si sono mai
memorizzati sottoalberi della quiete: il tetto di 256 nodi è condiviso da una
valutazione completa e impedirebbe il riuso indipendente dei sottoalberi.

**Modifica tenuta, job 36661:** la mobilità con prese costruiva la lista dei
successori solo per contarli, poi la quiete la ricostruiva subito. Ora un
ingresso dell'istanza restituisce mobilità e valore insieme e condivide
quella lista. Nessuna cache persistente, nessuna memoria in più alla pausa.
Le posizioni tranquille passano alla lettura del database solo dopo aver
controllato copertura e ablazione; non si ricontrollano le prese del lato
che si sa già senza prese. Stesso ordine dei figli, stesso tetto e stesso
contatore della quiete. Il selftest confronta il percorso singolo e quello
condiviso con la vecchia quiete su 2000 posizioni e i due obiettivi.

**Memoria temporanea liberabile:** `comp_scratch_` conserva la capacità
dell'ultima componente scaricata, ma viene svuotato prima di ogni uso e non
ha riferimenti attivi nei due punti di controllo del budget. Prima del fork
del relatore si libera questa capacità se è almeno 1 MiB. Archivio, PEND,
voci bloccate e cornici attive restano intatti. Il test costruisce una
componente di 32.768 nodi, si ferma prima di esplorare l'altro figlio e
richiede che il temporaneo sia liberato; ogni tentativo continua a
coincidere con quello da capo, compresi i certificati dei figli. Nessuna
eliminazione di voci TT.

Il job **36672** misura il limite del solo `free`: la capacità cala di
1.179.648 byte, ma `Private_Dirty` passa solo da 55.860 a 55.812 KiB e il
massimo PSS resta 57.684 KiB. L'allocatore trattiene quasi tutte le pagine.
La versione finale su Linux svuota il vettore, poi usa `MADV_DONTNEED`
esclusivamente sulle pagine **interamente contenute** nella sua capacità,
prima di restituire la memoria all'allocatore. I byte non contengono più
oggetti vivi; il tipo è verificato come banalmente distruttibile. La prima
e l'ultima pagina parziale sono escluse: nessun header dell'allocatore o
oggetto vicino viene toccato. La capacità e i suoi contenuti non hanno
lettori al punto di pausa e ogni uso successivo li ricostruisce da zero.
Nessun consiglio di scarto su ARCH, PEND, TT, grafo o cornici attive.

**Misura del rilascio fisico, job 36674:** sulla stessa componente e con
gli stessi tre tentativi/cinque certificati validi, massimo PSS anonimo
**57.690 → 56.542 KiB (−1.148 KiB)**, privato sporco
**55.852 → 54.672 KiB (−1.180 KiB)**. La capacità eliminata resta
1.179.648 byte; le 287 pagine intere recuperate spiegano il calo PSS.
Questo è un risparmio misurato sul caso costruito, non sul totale del
mini-pilota l2, misurato prima di questa modifica.

**Stack inattivo:** il thread da 1 GiB conserva anche le pagine toccate da
chiamate MID già ritornate. Non sono tutte cornici vive. Il candidato del
job 36681 registra i limiti reali dello stack pthread nel servizio, prima
del fork; non usa una stima da RLIMIT_STACK e salta il thread principale
di ripiego. Su GNU/Linux x86-64 legge RSP, conserva altri 64 KiB sotto di esso
e consiglia lo scarto delle sole pagine inferiori, quando la profondità
massima precedente supera il percorso corrente di oltre 512 livelli. Per ABI
le cornici e i registri salvati ancora vivi stanno sopra RSP; la red zone
è compresa nel margine. La syscall diretta non introduce una chiamata di
libreria sotto il punto campionato. Non si cambia lo stack pointer né una
protezione; future chiamate costruiscono nuove cornici nello stesso spazio.
Le altre architetture saltano l'ottimizzazione. Il confronto si può fare
con `DAMA_SOLVER_LIBERA_STACK=0`, senza cambiare binario.

**Risultato 36681:** sul caso profondo originale, PSS anonimo massimo
**56.542 → 28.956 KiB (−48,8%)**, privato sporco
**54.744 → 27.092 KiB (−50,5%)**, stesso binario e stessi file; cinque
certificati validi per lato. Il caso con 4.096 cornici vive passa anche
ASan+UBSan e riprende fino alla soluzione. Le cornici già ritornate erano
quindi una parte importante della memoria trattenuta, senza essere stato
necessario toccare una cornice ancora attiva.

Il test aggiuntivo esplora prima un ciclo di 32.768 nodi, poi un altro di
8.192: pausa a 16.384 livelli, nuova pausa dopo il ritorno dal primo ciclo
con oltre 4.096 cornici ancora attive nel secondo, infine continuazione
fino alla soluzione. Confronta tutti i file con i lavori da capo e verifica
anche i certificati dei figli. Il campo diagnostico opzionale 23 indica
l'intervallo virtuale consigliato, non la quantità di RAM recuperata.

Un secondo caso forza lo stallo a 32.768 espansioni, poi sospende dentro
la chiusura con il suo grafo parziale ancora vivo. La continuazione deve
conservarlo mentre si liberano le vecchie pagine dello stack MID, già
ritornato. Nel job 36686 i due casi danno sette tentativi uguali da capo,
cinque continuazioni e sette certificati validi.

**Esperimento scartato 36686:** dopo il ritorno profondo, chiamare anche
`malloc_trim(0)` recupera altri 488 KiB PSS (28.958 → 28.470) e 436 KiB
privati. Guadagno piccolo rispetto allo stack, con una scansione globale
delle aree dell'allocatore: chiamata rimossa dal lavoratore. Le prove
non autorizzano a considerare tutta la memoria residua come heap libero.

Primo A/B, job **36661**, 60 lavori mescolati, 8 CPU, 5 ripetizioni:
mediana delle somme su sei radici, circa cinque milioni di espansioni,
CPU **11,7 → 11,6 s**, ricerca **7,3 → 7,1 s**. Guadagno piccolo (circa
2%, confermato dal banco successivo), non una cura
del costo delle tabelle grandi.

Conferma sulla fusione con le nuove guardie dei limiti, job **36671**,
nodo cpu05 inizialmente a
carico 0,02, 16 CPU, altre 60 esecuzioni mescolate: CPU mediana delle somme
su sei radici **12,020 → 11,824 s (−1,6%)**, tempo ricerca
**7,380 → 7,198 s (−2,5%)**. Il riferimento è quello precedente alla
fusione; il candidato include anche le ultime guardie dei limiti. Nessun
avviso `-Wall -Wextra`. Sono conferme del piccolo guadagno, non del 5–20%
sul lavoro completo che si vede solo nella sua sottosezione INIZ.

Ripetizione del profilo nel job 36663, somma delle tre sezioni INIZ,
quiete e database della quiete, ns/espansione:

| Radice | Prima | Dopo | Riduzione del costo dei numeri iniziali |
|---|---:|---:|---:|
| A00W | 294,1 | 236,7 | 19,5% |
| A02B | 265,0 | 212,7 | 19,7% |
| M00W | 501,8 | 450,5 | 10,2% |
| M02B | 533,4 | 491,0 | 7,9% |
| V04W | 752,9 | 713,7 | 5,2% |
| V16B | 532,8 | 492,3 | 7,6% |

La parte DB resta praticamente uguale (da circa 6 a 510 ns/espansione
secondo la radice). La fusione sposta parte della mobilità dalla sezione
INIZ alla quiete: confrontare solo INIZ esagererebbe il guadagno. La quota
complessiva è circa 0,21–0,71 µs/espansione dopo la modifica, su un lavoro
di circa 2 µs/espansione; il massimo costo distinto resta spesso la chiusura
finale. Gli accessi DB della quiete restano senza cache aggiuntiva.

I risultati attesi delle 14 posizioni sono congelati dal vecchio eseguibile
in `solver/tests/raccomandate_attese.json` (job 36659); includono 39
certificati di radici e figli controllati dal verificatore.

### Separazione dei costi, job 36663

Nodo cpu05, carico iniziale 0,07 su 16 CPU. Sei radici, tre ripetizioni,
ordine mescolato con seme fisso, database 2–10, servizio aperto una volta
per binario e configurazione, pool escluso per isolare i confronti. Sono
**948 tentativi**; ogni tentativo continuato coincide col gemello da capo.
Le misure precedono la liberazione del temporaneo delle componenti.

CPU totale dei lavori che consumano il budget, mediana in µs/espansione
(15 campioni a un milione, 12 a quattro milioni; i casi risolti prima
sono esclusi da questa divisione):

| Lavoro | TT circa | Prima | Dopo |
|---|---:|---:|---:|
| un milione, N=un milione, pagine automatiche | 24 MiB | 2,269 | 2,175 |
| un milione, N=quattro milioni, pagine automatiche | 96 MiB | 2,241 | 2,262 |
| un milione, N=sedici milioni, pagine automatiche | 368 MiB | 2,354 | 2,372 |
| quattro milioni da capo, N=quattro milioni | 96 MiB | 2,270 | 2,199 |
| un milione, N=un milione, pagine da 4 KiB | 24 MiB | 2,266 | 2,228 |
| un milione, N=sedici milioni, pagine da 4 KiB | 368 MiB | 2,344 | 2,361 |

Le mediane aggregate non sono coppie perfette: il vantaggio della lista
condivisa è piccolo rispetto alla dispersione. Il costo della tabella
sovradimensionata è visibile: dopo, **+9,1%** fra 24 e 368 MiB con pagine
automatiche, **+6,0%** con pagine da 4 KiB. Non attribuisco ogni differenza
al TLB: cambiando capacità cambia anche il grafo esplorato.

Il replay TT elimina quest'ultima ambiguità: due milioni di chiavi nuove,
secchi già pieni e stessa traccia, tre ripetizioni. Mediane:

| TT | Pagine | Senza fork, ns/operazione | Fork senza scritture, ns/operazione | Fault del padre dopo fork | Fork, ms |
|---|---|---:|---:|---:|---:|
| 32 MiB | 4 KiB | 55,5 | 58,7 | 8.192 | 1,69 |
| 96 MiB | 4 KiB | 106,1 | 113,0 | 24.577 | 2,44 |
| 368 MiB | 4 KiB | 128,7 | 158,4 | 94.209 | 7,95 |
| 32 MiB | grandi | 42,2 | 44,0 | 17 | 0,81 |
| 96 MiB | grandi | 79,9 | 80,1 | 48 | 0,88 |
| 368 MiB | grandi | 95,7 | 94,6 | 184 | 1,02 |

Il figlio è già terminato quando riparte la traccia del padre: anche senza
copie dei dati restano i fault di scrittura per togliere la protezione
installata dal fork. Su 368 MiB piccoli costano circa il 23%; con pagine
grandi il costo aggiuntivo non emerge dal rumore. Se il figlio scrive un
millesimo delle voci sparse, il suo costo CPU cresce da 13,0 a 40,5 ms
con pagine piccole e da 2,0 a 40,8 ms con pagine grandi: il copy-on-write
del relatore resta un costo distinto. Il solo consiglio `MADV_HUGEPAGE`
non garantisce che ogni mappatura reale sia già promossa; le prove di
equivalenza attraversano la soglia di promozione a 65.536 espansioni.

Per le sessioni vere, somma della CPU del padre letta da `/proc` e della
CPU di ciascun relatore misurata con `wait4` (12 catene per riga):

| Passi fino a quattro milioni, pagine automatiche | Prima µs/esp | Dopo µs/esp | Dopo / da capo | Quota CPU relatori |
|---|---:|---:|---:|---:|
| uno, due, quattro milioni | 3,147 | 3,067 | 1,419 | 52,6% |
| 0,1; 0,2; 0,4; 0,6; 0,8; uno; due; quattro milioni | 3,784 | 3,675 | 1,704 | 57,9% |

Sono costi **comprensivi di tutti i resoconti intermedi**, non la sola
velocità del nucleo: nel lavoro da capo si pagano una sola uscita dalla
ricerca, chiusura finale ed estrazione. Le catene dense portano il sovraccosto
totale ben oltre il 15–30% iniziale. Fault mediani sommati padre/relatori,
dopo: 138.839/629.419 per tre passi, 284.656/878.001 per otto. Disattivando
le pagine grandi i costi diventano 3,099 e 3,688 µs/esp: il banco completo
è dominato anche da estrazione, chiusura e altre memorie. Non estrapolo
il forte vantaggio del replay a tutta la ricerca.

Il fork solo su richiesta dei file sarebbe una nuova operazione del
protocollo e richiederebbe che il gestore distingua sospensione da
materializzazione del tentativo. Non è stato aggiunto un percorso che
restituisca `sospeso` senza i file che oggi il gestore controlla. Una TT
che raddoppia a espansioni fissate richiede migrazione deterministica di
secchi, blocchi e riferimenti vivi: il solo `resize` cambierebbe la ricerca.
Questa revisione conserva N fisso per catena. Con le opzioni già esistenti,
scegliere N vicino al massimo del breve tratto richiesto evita di pagare
una tabella finale enorme sui primi passi; nuove catene perdono però il
lavoro precedente e vanno scelte in base al costo dei rilanci.

### Memoria e mini-pilota

Nelle 153 pause per versione a N=quattro milioni e pagine automatiche,
TT logica 96 MiB, archivio più indice mediana 2,0 MiB e massimo 16,2 MiB.
PSS anonimo mediano/massimo: prima 299,8/557,1 MiB, dopo 288,7/556,0 MiB;
fork mediano del relatore 8,09/9,02 ms. La differenza di PSS non prova
un risparmio della valutazione: il valore include una quota dell'indice
DB condiviso, che cambia col numero di processi vivi al campionamento.
Il diagnostico opzionale riporta ora anche `Private_Dirty` per separarla
dalle pagine anonime condivise. I campi standard restano identici.

Le due catene a N=cento milioni del job 36672 arrivano a un massimo di
2,72 GiB PSS anonimo e 2,46 GiB privati sporchi per padre. La TT logica
da sola è 2,25 GiB: su questi casi è la tabella a dettare l'ordine di
grandezza della memoria, non il temporaneo delle componenti.

La memoria sospesa conserva pagine TT toccate, archivio e suo indice,
PEND e relativi indici, cornici MID con figli e stati, mappe del percorso,
grafo della chiusura se la pausa avviene lì, cache private del lettore DB,
oltre all'indice DB condiviso. Non basta la dimensione virtuale della TT
per prevederla. Non si possono scartare TT, PEND, ARCH o cornici senza
ricostruire la stessa sequenza di ricerca; un `madvise(DONTNEED)` sui loro
dati romperebbe la continuazione. Fra le capacità dei contenitori si libera
il temporaneo delle componenti; si recuperano inoltre le pagine delle
chiamate MID già terminate. Le cornici vive e i loro dati restano intatti.
Non è una soluzione generale ai 133 GiB osservati sul bersaglio difficile.

Mini-pilota con H=4, 16 lavoratori, limite di memoria del gestore 80 GiB;
prima/dopo con lo stesso binario del gestore:

| Bersaglio | Parete prima/dopo s | CPU lavoratori prima/dopo s | Espansioni fatte prima/dopo | Sessioni max prima/dopo GiB | PSS max prima/dopo GiB |
|---|---:|---:|---:|---:|---:|
| l1 | 12,9 / 12,8 | 55,1 / 53,6 | 19.308.724 / 19.308.724 | 0,7 / 0,7 | 6,2 / 6,1 |
| l3 | 5,3 / 5,5 | 13,7 / 14,3 | 7.390.379 / 7.857.957 | 0 / 0 | 2,8 / 2,8 |
| x1 | 14,2 / 14,3 | 86,7 / 86,2 | 31.863.290 / 31.863.290 | 1,4 / 1,4 | 7,3 / 6,3 |
| x2 | 8,2 / 8,4 | 58,4 / 57,8 | 25.772.748 / 25.772.748 | 1,4 / 1,4 | 5,1 / 4,6 |
| l2, arresto a 900 s | 903,1 / 903,0 | 13.329,1 / 13.392,4 | 5.190.813.679 / 5.251.109.824 | 54,4 / 54,3 | 78,5 / 75,9 |

l1/l3/x1/x2 si risolvono NON_PERDE; l2 resta IGNOTO in entrambe le prove.
Su l2, +1,16% espansioni fatte e +0,47% CPU: il guadagno è modesto e una
sola coppia non consente una promessa di velocità. Il gestore rifà ancora
1,178/1,198 miliardi di espansioni: l'eliminazione delle sessioni per limite
di memoria rimane rilevante. Sono trattenute fino a 184/186 sessioni.
I sei bersagli piccoli, in ordine ABBA, danno gli stessi lavori e le stesse
espansioni nelle quattro prove, ma circa 2,5–3,5 s di parete sono dominati
da avvio e protocollo: non dimostrano un'accelerazione. l3 cambia numero
di lavori per il diverso ordine di completamento; non è un confronto di
tracce identiche del gestore parallelo.

Nel medesimo l2 il picco privato complessivo è 72,2/69,8 GiB; sommare
gli RSS darebbe 289,0/290,9 GiB contando più volte le pagine condivise.
Carico massimo del nodo 16,96/17,11, vicino ai 16 lavoratori. La misura
con limite del gestore a 80 GiB non riproduce le sessioni fino a 133 GiB:
documenta il comportamento prima di quella pressione, compresi gli
abbandoni per memoria. Non deduco un limite superiore da questi campioni.

Non serve una modifica del gestore per usare le correzioni o la liberazione
del temporaneo. Per un futuro conteggio distinto della memoria privata,
il gestore dovrebbe abilitare `DAMA_SOLVER_DIAGNOSI_SESSIONE=1` e leggere
il campo opzionale di indice 22 (KiB), quando presente, contabilizzando
l'indice condiviso una volta; non sostituire semplicemente il PSS con
`Private_Dirty`, che da solo non rappresenta tutta la memoria necessaria.

### Verifica e misure sul candidato finale, job 36687

cpu05, carico iniziale 0,08 su 16 CPU, database 2–10. L'intero script
termina normalmente. Solver **15/16**: la sola eccezione è `ablazione_A`,
con 16/20, 13/20, 13/20 e 229/229, come ammesso. Passano
`contatori_benchmark`, `lavoratore`, `continuazione` e i 14 riferimenti
raccomandati. Gestore **7/7 modi**, senza il flaky delle uccisioni.
ASan+UBSan **4/4**, nessuna segnalazione e compilazioni senza avvisi.
La continuazione ampliata confronta **898 tentativi, 398 continuazioni e
341 certificati validi**: 39 pause in chiusura, 43 con PEND, 16 nella
seconda ricerca certo; conserva sia 4.096 cornici vive sia il grafo della
chiusura. La prova separata a cento milioni confronta altri **16 tentativi
e 14 continuazioni**; massimo PSS anonimo 2.850.118 KiB e privato sporco
2.580.524 KiB. Entrambe le catene rimangono aperte al limite.

Il banco usa **lo stesso eseguibile** con `DAMA_SOLVER_LIBERA_STACK=0/1`;
SHA-256 `fd359719a66fff8710ff5b6e09205216d734c0dd186c69ac53f29854389b6988`.
948 tentativi, tutti confrontati col gemello da capo e anche tramite
impronta dell'insieme dei file fra i due ambienti, con le sole
normalizzazioni dichiarate all'inizio. Nessuna differenza trovata.
Mediane CPU in µs/espansione:

| Caso | Stack escluso | Stack incluso |
|---|---:|---:|
| quattro milioni da capo, pagine automatiche | 2,197 | 2,181 |
| tre passi fino a quattro milioni, pagine automatiche | 3,063 | 3,072 |
| otto passi fino a quattro milioni, pagine automatiche | 3,590 | 3,612 |
| quattro milioni da capo, pagine da 4 KiB | 2,130 | 2,175 |
| tre passi, pagine da 4 KiB | 3,071 | 3,100 |
| otto passi, pagine da 4 KiB | 3,615 | 3,646 |

Con stack incluso i rapporti di costo delle catene rispetto al lavoro
unico sono 1,411 e 1,677 con pagine automatiche; i relatori consumano il
52,8% e il 58,0% della CPU. La liberazione non elimina quindi il costo
dei resoconti. Fra TT per uno e sedici milioni, al budget di un milione,
si passa da 2,188 a 2,309 µs/espansione (+5,5%). Resta il motivo per
non scegliere N molto maggiore del tratto effettivamente richiesto.

**Limite del banco:** nei 306 arresti sospesi per ambiente il contatore
degli intervalli di stack consigliati è zero. Questi casi non hanno la
profondità ritornata necessaria per attivare il rilascio. Le differenze
CPU fra ambienti, nell'ordine dell'1–2%, sono perciò dispersione, non un guadagno
o un costo dimostrato dello stack. La memoria privata alle pause con
pagine automatiche è 114,3 MiB mediana in entrambi e 202,3/202,1 MiB al
massimo. Il PSS mediano 299,6/288,4 MiB non dimostra memoria recuperata:
contiene quote diverse dell'indice condiviso. Il fork mediano è 9,10/9,18 ms.
Il beneficio fisico resta dimostrato dal caso profondo del job 36681.

Mini-pilota finale l2, H=4, 16 lavoratori e limite 80 GiB:

| Misura | Stack escluso | Stack incluso |
|---|---:|---:|
| Parete, s | 903,075 | 903,177 |
| CPU lavoratori, s | 13.329,694 | 13.333,703 |
| Espansioni fatte | 5.233.233.833 | 5.261.666.522 |
| Espansioni rifatte | 1.197.966.742 | 1.203.966.742 |
| Sessioni sospese, massimo n / GiB | 185 / 54,37 | 185 / 54,44 |
| Abbandoni per memoria | 130 | 130 |
| Picco PSS complessivo, GiB | 79,06 | 76,42 |
| Picco privato complessivo, GiB | 72,29 | 70,89 |

Entrambi restano IGNOTO. Espansioni +0,54%, CPU +0,03%; la memoria massima
delle sessioni non cala. Il diverso ordine di completamento e una sola
coppia non consentono di attribuire i picchi complessivi più bassi al
rilascio. Carichi massimi 17,14/17,51, vicini ai 16 lavoratori; carichi
all'inizio delle due misure 6,68/15,19. Nessuna misura proviene da un nodo
con carico iniziale molto superiore alle CPU richieste. Non è dimostrato
un beneficio rilevante sul bersaglio reale, né una soluzione ai 133 GiB.

## Riproduzione e verifiche

Gli script di questa revisione hanno prefisso `solver/cluster_jobs/lav2_`.
Nessuna modifica al wrapper, al gestore o alle librerie esterne al risolutore.

| Job | Che cosa | Esito |
|---|---|---|
| 36657 | riferimento originale, riproduttori protocollo | tag duplicato e servizio bloccato riprodotti |
| 36658 | prime correzioni protocollo, suite intere | 14/15 solver; sola ablazione ammessa (16/13/13 e 229/229); gestore 7/7 modi OK |
| 36658 | tentativo ASan+UBSan | il generatore `solver_rules_hash` non parte: shadow ASan sovrapposta a una mappa del sistema; nessun test sanitizer eseguito in questo job |
| 36659 | vecchia aritmetica con test nuovi | 33 controlli falliti, compresi TT, ε e valutazione |
| 36659 | vecchi timer con passi e attesa intenzionale | falliscono i limiti sui tempi attivi |
| 36659 | codice corretto, selftest | 17.363 controlli, zero fallimenti |
| 36659 | continuazione ampliata, candidati 2–10 inclusi | 867 tentativi e 373 continuazioni uguali; 329 certificati validi; 34 pause in chiusura, 43 con PEND; 6 continuazioni dopo una soluzione del relatore |
| 36659 | riferimento opzioni raccomandate | 14/14 lavori uguali, 39 certificati validi |
| 36660 | cache del valore, poi scartata | riferimenti e continuazione OK; nessun guadagno, hit quasi nulli |
| 36661 | mobilità e quiete con lista condivisa | selftest 33.363/33.363; 14 riferimenti e continuazione OK; A/B di cinque ripetizioni |
| 36663 | banco sessioni, replay, mini-pilota, rete | 948 tentativi uguali; solver 15/16 con sola ablazione ammessa; gestore 7/7 modi OK |
| 36663 | ASan+UBSan non-PIE | selftest, riferimenti e lavoratore passati; limite del job raggiunto durante continuazione, completata in 36671 |
| 36671 | limiti e cartelle contro il vecchio codice | due riusi di cartella accettati; 41 controlli del vecchio selftest falliscono, compresi archivio e PEND |
| 36671 | codice finale, suite solver | 15/16; unica eccezione `ablazione_A`, stessi 16/20, 13/20, 13/20 e 229/229; contatori, lavoratore, continuazione e 14 riferimenti OK |
| 36671 | gestore, sette modi | 7/7 OK, nessuna ripetizione per il flaky delle uccisioni |
| 36671 | ASan+UBSan non-PIE | selftest, raccomandate, lavoratore e continuazione 4/4 OK; nessuna segnalazione sanitizer |
| 36671 | continuazione normale e sanitizer | 891 tentativi confrontati, 393 continuazioni, 334 certificati validi; 38 pause in chiusura, 43 con PEND, 16 nella seconda ricerca certo; 6 continuazioni dopo soluzione del relatore |
| 36671 | catene a cento milioni | iniziate dopo tutti i controlli precedenti; allocazione scaduta durante questa estensione, ripetuta separatamente |
| 36672 | guardia del relatore isolata | togliendo la sola guardia, con l'iniettore presente, il relatore sopravvive e scrive l'esito; con la guardia il test passa |
| 36672 | memoria della componente, sola liberazione della capacità | stessi tre tentativi e cinque certificati validi; 1.179.648 byte restituiti all'allocatore ma solo 48 KiB privati in meno |
| 36672 | due catene N=100 milioni, database 2–10 | 16 tentativi e 14 continuazioni identici; entrambe restano aperte e vengono abbandonate; massimo PSS anonimo 2.850.302 KiB, privato sporco 2.580.520 KiB |
| 36674 | rilascio delle pagine del temporaneo | PSS −1.148 KiB sul caso isolato, cinque certificati validi; solver 15/16 con sola ablazione ammessa; gestore 7/7 |
| 36674 | ASan+UBSan e UBSan separato | ASan: selftest, riferimenti e lavoratore OK, continuazione con un rifiuto errato (punto 14); nessuna segnalazione di memoria. UBSan: 4/4 OK. Estensione cento milioni interrotta dal limite del job |
| 36676 | percorso della cartella conservato | prima: rifiuto deterministico; dopo: solver 15/16 con sola ablazione ammessa, gestore 7/7, ASan+UBSan 4/4, catene grandi 16/16 e 14 continuazioni uguali |
| 36681 | stack inattivo, confronto e rete | PSS del caso profondo −48,8%; solver 15/16 con sola ablazione ammessa, gestore 7/7, ASan+UBSan 4/4; 894 tentativi, 395 continuazioni e 338 certificati; catene grandi 16/16 |
| 36686 | arena liberi e chiusura profonda | heap trim scartato; byte e sette certificati OK nei casi con cornici/chiusura ancora vive |
| 36687 | rete e misure sul candidato finale | completato: solver 15/16 con sola ablazione ammessa; gestore 7/7; ASan+UBSan 4/4; 898 tentativi/398 continuazioni/341 certificati; catene grandi 16/16; banco 948 tentativi e impronte fra ambienti uguali; due l2 completati |

Verifica locale finale consentita: compilazione `nice -n 19`, `-j1`,
`~/dama-build/sol-lavoratore-review`, selftest con vettori raw:
**33.376 controlli, zero fallimenti**, nessun avviso del compilatore.

Il riferimento iniziale è `f42ba507a4f7ad1be29f765a929351ff7a930d17`,
con compilazione Release g++ 13.3 senza PGO, stessa versione di `core`,
`egdb`, `egdb_raw` e `verify` per tutti i confronti di questa revisione.
I binari piccoli restano nel solo `$BUILD/bin` dell'etichetta `lavoratore2`;
compilazioni e temporanei stanno in `$SCRATCH` e sono eliminati dal wrapper.

Per ripartire dal riferimento originale, preparare nella copia autorizzata:

```powershell
git archive --format=tar -o solver/cluster_jobs/lav2_base.tar f42ba507a4f7ad1be29f765a929351ff7a930d17 solver core egdb egdb_raw verify docs/REGOLE.md
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh lavoratore2 8 10 16 solver/cluster_jobs/lav2_01_base.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

I job `lav2_02_correttezza.sh` e `lav2_03_profilo.sh` registrano gli stadi
intermedi della revisione. Su uno spazio BUILD vuoto vanno eseguiti dopo
01, con `SOL_FULLDB=1`: 02 produce anche `lav2-egdb_tool`, 03 ricostruisce
`lav2-pre-speed` e `lav2-profile-prima`. Il riferimento congelato JSON va
sempre generato dal binario originale, come fa 03. `lav2_04_vaglio.sh`
registra l'esperimento della
cache, il cui codice non è tenuto; `lav2_04_fusione.sh` confronta la lista
condivisa. Per ripetere le misure finali e la rete di verifica:

```powershell
$env:SOL_FULLDB="1"
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh lavoratore2 16 110 96 solver/cluster_jobs/lav2_06_finale.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
```

Il job finale usa il riferimento precedente alla velocità
`$BUILD/bin/lav2-pre-speed` e il verificatore/tool prodotti dai primi job.
`banco_sessioni.py` mescola i casi (seme fisso), legge CPU e fault del padre
da `/proc` e confronta ogni tentativo continuato con un gemello da capo.
`solver_tt_replay MiB operazioni pagine_grandi relatore` usa invece secchi
sempre pieni, chiavi sempre nuove e la stessa sequenza di ricerche fallite e
sostituzioni a ogni dimensione: isola gli effetti della memoria dal diverso
grafo che due tabelle di capacità diversa possono esplorare. `relatore=-1`
evita il fork, 0 fa fork senza scrivere la tabella, 1 scrive un millesimo
delle voci in punti sparsi. Nessun `perf`.

`lav2_07_ultimi_casi.sh` ripete la rete sulle ultime correzioni e aggiunge
i riproduttori contro i vecchi binari e le catene a cento milioni.
`solver/tests/riassunto_lav2.py <cartella/misure>` legge solo JSON, CSV e
log già raccolti: genera le tabelle di questo documento senza rieseguire
ricerche. La compilazione ASan usa `-fno-pie -no-pie` per evitare la
sovrapposizione iniziale della shadow osservata nel job 36658; nessun
controllo del risolutore è disabilitato. I tempi sanitizer non sono misure
di velocità. `ASAN_OPTIONS=detect_leaks=0`: queste prove controllano accessi
alla memoria e comportamento indefinito, non sono una verifica LeakSanitizer.

`lav2_08_completamento.sh` isola inoltre la gara del relatore compilando
il codice attuale senza la sola guardia `getppid`, confronta la componente
grande con/senza liberazione del temporaneo e completa le due catene con
N=100.000.000 (tabella circa 2,3 GiB). Il salto dei sanitizer nel job 36672
era esplicito e valido perché 36671 li aveva completati sullo stesso codice
C++. Lo script attuale torna a `LAV2_SAN_COMPLETATO=0` per includere anche
la modifica successiva sulle pagine fredde. Il job 36672 ha usato il wrapper,
4 CPU, 25 minuti, 32 GiB, database completo,
stesse cartelle della chiamata precedente. I sorgenti dei controlli negativi
e tutti i loro binari restano nello scratch e vengono eliminati.

`lav2_09_pagine_fredde.sh`, 16 CPU, 45 minuti, 64 GiB e `SOL_FULLDB=1`,
ripete l'intera rete e le catene a cento milioni dopo il rilascio delle
pagine. Misura anche la stessa componente con la sola liberazione della
capacità e con il rilascio fisico delle pagine. Nel job 36674 il riferimento
era il binario di 36671; per ripetere in futuro lo script lo ricostruisce
dai sorgenti attuali togliendo la sola chiamata `madvise`, nello scratch.

`lav2_10_cartella_ritirata.sh`, stesso wrapper con 16 CPU, 45 minuti e
64 GiB, nel job 36676 riproduce il punto 14 contro il binario precedente,
poi esegue la rete completa, il caso del temporaneo e le catene grandi sul
candidato. Per le ripetizioni future ricostruisce nello scratch il controllo
negativo, cambiando la sola comparazione che rilegge il vecchio percorso.

`lav2_11_stack_inattivo.sh`, 16 CPU, 50 minuti, 64 GiB e database completo,
prova subito la ripresa con cornici vive, confronta il caso di memoria con
lo stesso binario e rilascio dello stack escluso/incluso, poi esegue rete
completa e catene grandi. Tutti gli script usano il solo wrapper autorizzato.

`lav2_13_heap_libero.sh`, 4 CPU, 8 minuti, 8 GiB, ricostruisce solo nello
scratch l'esperimento scartato con `malloc_trim`. Il codice del lavoratore
non contiene quella chiamata. `lav2_14_verifica_e_misure_finali.sh` esegue
la rete completa, le catene grandi e il banco finale
`lav2_12_misure_stack.sh` (16 CPU, 85 minuti, 96 GiB, database completo).
Il banco confronta lo stesso binario con stack escluso/incluso, verifica
anche l'impronta di tutti i risultati tra i due ambienti, poi ripete l2
con H=4 e limite 80 GiB. Non esegue misure se la rete ha errori inattesi.

Nota operativa sul lancio 36687: il primo script reindirizzava HOME solo
nei sottoscript della rete e delle misure. La sola estensione a cento
milioni, eseguita fra i due, usa quindi il HOME originale del nodo, sotto
`~/dama-build/solver/test_tmp`, con nomi univoci di `Workdir` e cancellazione
alla fine della prova. Non copia database. Lo script salvato corregge
l'omissione impostando HOME nello scratch anche al livello esterno.
La prova è terminata normalmente nel job 36687, quindi il suo `Workdir`
ha rimosso le cartelle temporanee univoche.
