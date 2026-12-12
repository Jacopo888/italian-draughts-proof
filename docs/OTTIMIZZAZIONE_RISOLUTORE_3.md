# Terzo giro di ottimizzazione del risolutore

Registro del 13–14 novembre 2026. Misure soltanto sul cluster, con
`scripts/cluster/sol_job.sh`, etichetta `solver3`, un lavoro per volta.
Sorgenti non committati. Nessuna modifica a `core/`, a `docs/RISOLUTORE.md` o
fuori da `solver/` e da questo documento. Nessuna opzione predefinita è stata
cambiata: le raccomandazioni sono per il coordinatore.

## In breve

- **Compito 1 fatto.** La ricerca usa ora `generate_solver_successors` di
  `core` tramite `Instance::ordered_children`: niente più conversione, sort e
  hash nel risolutore. Con l'hash storico la ricerca è identica: 14/14 lavori
  e 11/11 certificati uguali al riferimento, 10^7 posizioni con 0 differenze.
  Guadagno misurato **×1,02–1,03** sul tempo di ricerca nel build di
  produzione, nessuno nel build portabile. L'hash incrementale è un'opzione di
  build, spenta: nel regime realistico non aiuta.
- **Banco realistico** (`solver/tests/benchmark_realistico_3.txt`): 26
  posizioni (aperture, vicino al database, database con ablazione) × tabelle da
  4 GiB e 64 MiB, budget 10^8 espansioni, 28 processi per nodo. Fatti nuovi:
  quasi ogni lavoro lungo finisce per **limite di profondità** (100.000), non
  per budget; con 64 MiB la ricerca va in **thrashing** (2 sostituzioni per
  espansione) e perde soluzioni; anche 4 GiB si riempiono nelle aperture.
- **Opzioni.** Solo la **mobilità** (`--iniz mobilita`) cambia il risultato:
  sui 36 lavori vicini al database risolve 26 lavori invece di 15, senza
  perderne nessuno, e su quelli comuni è 5 volte più veloce; in cambio gli
  IGNOTO consumano tutto il budget. Il **layout a righe** (`SOLVER_TT_RIGHE`),
  bocciato sui banchi piccoli, con tabelle da 4 GiB è più veloce del 3–13%
  (confermato in due job). Pagine grandi: tenerle. Stati incrementali,
  invecchiamento, chiusure programmate, hash incrementale, layout compatto e
  byte di controllo: nessun vantaggio generale; l'invecchiamento serve solo
  con tabelle sottodimensionate.
- **28 processi**: ognuno al 78% della velocità che ha da solo; 14,9 milioni di
  espansioni/s per nodo; 4,1 GiB privati per processo con tabella da 4 GiB.
- Raccomandazioni soltanto: nessun valore predefinito è stato cambiato.
- Job: 36573 (build, prova meccanica, A/B, esplorazione), 36575 (banco
  realistico e carico), 36591 (A/B portabile, profili, suite), 36592
  (combinazioni). Il 36572 si è fermato subito per un `cp -a` non supportato
  sul disco locale del nodo (nessun risultato).

## 1. Compito 1: il nuovo ingresso del generatore nella ricerca

### Che cosa cambia

Prima, per ogni espansione, la ricerca chiamava `generate_successors` di
`core`, convertiva ogni figlio nella chiave del risolutore, ordinava la lista
con `std::sort` e calcolava l'hash di ogni figlio. Ora il punto previsto dal
secondo giro, `Instance::ordered_children`, è implementato per la dama con
`dama::generate_solver_successors` (`core/include/dama/solver.hpp`): il
generatore restituisce già i figli unici, nell'ordine di 3.11, con il loro
hash, in un solo passaggio e senza allocazioni. Il risolutore copia soltanto
chiavi e hash nei vettori della cornice (il buffer da 8 KiB del generatore è
uno solo per istanza e non viene mai conservato).

- **Hash.** Il build predefinito chiede l'hash storico (`SolverHash::Legacy`),
  identico bit per bit a `key_hash`: posizioni dei secchi, sostituzioni,
  contatori e certificati restano quelli del riferimento.
- **Hash del nodo.** `mid` riceve ora l'hash del nodo dalla lista del padre
  invece di ricalcolarlo (anche all'uscita). Con `--controlli-interni` ogni
  attivazione confronta l'hash ricevuto con `key_hash`.
- **Firma.** `ordered_children(k, h, keys, hashes)` riceve anche l'hash del
  padre: serve all'hash incrementale.
- **Vecchio percorso.** `successors` (genera, converti, ordina) resta com'era ed
  è usato da estrazione, autoverifica, controlli interni e risolutore banale:
  è il gemello indipendente del nuovo percorso.
- **Compilazione.** `core/src/solver.cpp` entra nella libreria `core` del
  risolutore con il valore predefinito di `core` (`DAMA_ORDER_PDEP`, attivo
  solo se il target ha BMI2, come `-march=cascadelake`).
- **Materiale e classificazione.** Il contesto passato al generatore non
  contiene il materiale, perché il risolutore non lo usa; i fatti di
  classificazione (`SolverFacts::Classify`) non sono richiesti: costano per tutti
  i figli a ogni espansione, mentre `stato` classifica soltanto i figli che non
  trova in tabella, e in regime realistico quasi tutte le espansioni sono
  riespansioni.

- **Altro, fuori dal percorso di ricerca.** `DAMA_SOLVER_PAGINE_GRANDI=0`
  ora chiede anche `MADV_NOHUGEPAGE`, così «mai» vale anche con THP in modo
  `always` (sul cluster il modo è `madvise`, quindi le misure non cambiano);
  nuovi sottocomandi `confronta-figli` (test) e `campiona` (posizioni del
  banco); nuovo strumento `tests/benchmark_realistico_3.py`.

All'interfaccia di `core` non manca nulla per questo uso. Due osservazioni per
chi la mantiene: il contesto richiede il materiale anche quando il chiamante
non lo usa (passare 0 funziona, ma il campo dell'uscita non ha più significato),
e una variante che scriva direttamente in due array separati (chiavi e hash)
eviterebbe la copia che il risolutore fa ancora; la copia è piccola e non è
stata misurata separatamente.

### Prova meccanica

Job **36573** (nodo cpu02). Il riferimento è il codice di `HEAD` (`460cf85`),
archiviato con `git archive` e congelato in `$BUILD/base_head.tar` (SHA-256
`9dfad988…`), da cui sono costruiti anche `dama_verify` e i binari di
riferimento. Il candidato è la copia di lavoro.

- `test_contatori_benchmark.py`: **14/14 lavori con tutti i contatori non
  temporali uguali al riferimento storico e 11/11 certificati accettati** da
  `dama_verify`, sia nel build portabile sia nel build di produzione
  (`cascadelake lto pgo`). Il test confronta anche gli hash dei certificati
  (senza la riga `generatore`) e di `figli.txt`.
- `confronta-figli 10000000 20261113` (nuovo test CTest `figli_generatore`):
  **10.000.000 di posizioni, 44.413.742 figli, 0 differenze** in chiavi, ordine e
  hash, tramite l'istanza del risolutore, nei build portabile, di produzione e
  con hash incrementale. Le posizioni vengono da partite casuali dalla
  posizione iniziale e dalle stesse posizioni sfoltite (pezzi tolti, pedine
  promosse a dame, tratto invertito): 1.590.451 posizioni con presa, 1.290.655
  senza mosse, fino a 24 figli.
- In tutti i confronti A/B sotto, ogni contatore non temporale di ogni lavoro è
  identico fra riferimento e candidato in ogni ripetizione.

### Velocità misurata

Un processo per volta sul nodo, ordine alternato, mediane per lavoro, tempo di
ricerca (`tempo_ricerca`) e CPU del processo:

| Build, insieme (job 36573) | Ripetizioni | Ricerca rif. → cand. | Fattore ricerca | CPU rif. → cand. | Espansioni/s rif. → cand. |
|---|---:|---:|---:|---:|---:|
| produzione, 14 lavori | 5 | 6,687 → 6,476 s | **×1,033** | 10,09 → 9,84 s | 760.014 → 784.768 |
| produzione, campagna (5 lavori) | 3 | 10,365 → 10,090 s | **×1,027** | 14,66 → 14,33 s | 729.118 → 749.017 |
| portabile, 14 lavori | 3 | 7,033 → 7,063 s | ×0,996 | 10,66 → 10,73 s | 722.612 → 719.533 |

Ripetizione nel job **36591** (stesso nodo, cinque ripetizioni per entrambi):
produzione 6,711 → 6,560 s di ricerca (**×1,023**), CPU 10,10 → 10,01 s
(×1,009), 757.231 → 774.676 esp./s; portabile 7,083 → 7,091 s (×0,999).
Contatori uguali in tutte le esecuzioni. Il profilo a sezioni (build
portabile con cronometri, invasivo) mostra la sezione `successori` passare da
170,1 a 154,4 ns per espansione; le altre sezioni variano di pochi punti in
entrambi i sensi (figli 423 → 434, uscita 104 → 98 ns) e il totale
cronometrato non cambia in modo misurabile (2.208 → 2.227 ns).

In sintesi: **×1,02–1,03 sul tempo di ricerca nel build di produzione, nessun
guadagno misurabile nel build portabile.**

Il guadagno è piccolo, e va detto chiaramente: il microbenchmark di `core`
misurava circa 70 ns risparmiati per espansione (126 → 54 ns in apertura),
ma un'espansione del risolutore costa circa 1.300 ns, dominati da stati dei
figli, MID, chiusura e tabella. Nel build portabile (senza BMI2, quindi senza
PDEP e PEXT) il nuovo generatore usa il gemello C++ e il risparmio scompare nel
rumore: i lavori con molte prese e dame (b12–b14) peggiorano dell'1–2%, quelli
con mosse tranquille migliorano di poco, coerentemente con la tabella di
`OTTIMIZZAZIONE_CORE_2.md` (sui finali con prese il nuovo percorso non guadagna).

## 2. L'hash incrementale come opzione

`SOLVER_HASH_INCREMENTALE=ON` (CMake, spenta) fa usare a tutte le tabelle
(tabella di trasposizione, indice comune di archivio/percorso/PEND, grafo della
chiusura) l'hash Zobrist di `core` (`dama::solver_context(p).hash`); il
generatore lo aggiorna mossa per mossa dall'hash del padre. Chiavi, ordine e
regole non cambiano; cambiano le posizioni nei secchi e quindi le vittime della
sostituzione: è un'opzione algoritmica e si giudica dal tempo per risolvere.
L'INIZ casuale dei test resta seminato dall'hash storico in ogni build.
`figli_generatore` e il selftest, in quel build, confrontano ogni hash
incrementale con il ricalcolo completo.

Nel regime realistico (sezione 5) l'hash incrementale non porta vantaggi:
la velocità per espansione cambia di pochi punti in entrambi i sensi (×0,96
nelle aperture con 4 GiB, ×1,06 con 64 MiB) e le vittime diverse della
sostituzione peggiorano il lavoro più lungo risolto (v12W 24,2 → 29,8 s).
Resta disponibile come opzione di build, spenta. La suite comportamentale
completa passa anche con questo build (sezione 7).

## 3. Il banco realistico

`solver/tests/benchmark_realistico_3.txt`, congelato: 26 posizioni, ciascuna
con due tabelle, quindi 52 lavori. Budget **10^8 espansioni** per lavoro (i
contatori sono deterministici), più un tetto di sicurezza di 600 s di ricerca
che non è mai scattato. Database 2–8 completo (`kingsrow2`).

| Gruppo | Posizioni | Origine | Obiettivo, modo |
|---|---:|---|---|
| `apertura` | 8 | 6–12 semimosse dalla posizione iniziale, 20–24 pezzi (`campiona 8 6 12 33 20 24`) | lato al tratto, `indizi` |
| `vicino` | 12 | 9–14 pezzi, database completo: 8 da `campiona 24 30 100 31 9 12` e c01, c02, c03, c05 di `benchmark_campagna.txt` | come nella campagna, soprattutto `certo` |
| `ablazione` | 6 | 7–9 pezzi, database con ablazione 6 (`campiona 16 40 120 32 7 9`) | `certo` |

Tabelle: **4096 MiB** (`…g`, gruppo `…4g`: 107 milioni di voci, dominano le
mancanze di cache e TLB) e **64 MiB** (`…p`, gruppo `…64m`: 1,7 milioni di
voci, domina la sostituzione). `campiona` (nuovo sottocomando) gioca partite
con mosse casuali uniformi da un seme, tiene soltanto radici senza prese per
nessuno dei due lati e senza duplicati; il comando esatto è nell'intestazione
del file. Le posizioni `vicino` e `ablazione` sono state scelte dal job di
esplorazione 36573 (93 candidati, `cluster_jobs/r3_esplorazione.txt`, 28
processi, un'esecuzione): 51 candidati risolti, 42 dei quali in meno di
25.000 espansioni (scartati come banali); 42 IGNOTO, di cui 34 per
`profondita`. Sono state tenute posizioni risolte con più lavoro e posizioni
che si fermano senza risolversi.

Esecuzione (`tests/benchmark_realistico_3.py`): **28 processi contemporanei**,
ognuno fissato con `taskset` a una CPU di un core fisico diverso (il nodo ha
2 × 28 core con due thread ciascuno), cioè il regime di una campagna con 28
lavoratori per nodo. L'ordine delle coppie (lavoro, variante) è rimescolato con
un seme fisso per ripetizione, così ogni variante incontra la stessa
mescolanza di vicini. Tre ripetizioni, mediane. Ogni NON_PERDE/PERDE è
verificato da `dama_verify cert` (VALIDO obbligatorio). Gli IGNOTO sono
censurati: non hanno un tempo di soluzione. Job **36575**, nodo cpu02, carico
iniziale 0,20; 1.560 esecuzioni, **480 certificati, tutti VALIDO, nessun errore**.

## 4. Risultati sul banco realistico

### Il riferimento (build del compito 1, opzioni spente)

Mediane per lavoro, poi mediana fra i lavori del gruppo:

| Gruppo | Esiti | Esp./s per processo | Riesp. per prima esp. | Sostituzioni per esp. | Inserimenti falliti per esp. | Quota di tempo in chiusura | Picco RSS |
|---|---|---:|---:|---:|---:|---:|---:|
| apertura 4 GiB | 7 IGNOTO `profondita` (20–68 M esp.), 1 IGNOTO budget | 719.333 | 0,908 | 0,518 | 0 | 5,6% | 5.676 MiB |
| apertura 64 MiB | 8 IGNOTO budget | 1.671.263 | **0,015** | **2,04** | 0 | 3,3% | 772 MiB |
| vicino 4 GiB | 6 risolti, 6 IGNOTO `profondita` (2,8–4,8 M esp.) | 462.519 | 0,826 | 0,000 | 0 | 19,9% | 4.889 MiB |
| vicino 64 MiB | 5 risolti, 7 IGNOTO budget | 1.558.608 | 0,018 | 1,98 | 0 | 2,5% | 670 MiB |
| ablazione 4 GiB | 2 risolti, 3 `profondita`, 1 `archivio_pieno` | 348.914 | 0,715 | 0,000 | 0 | 21,7% | 4.083 MiB |
| ablazione 64 MiB | 2 risolti, 4 IGNOTO budget | 1.486.897 | 2,428 | 0,009 | **0,280** | 1,4% | 450 MiB |

Il tempo di estrazione è trascurabile (al massimo 0,01 s); la verifica dei
certificati prende 0,18–0,26 s. Tempi di soluzione del riferimento con 4 GiB:
c05 0,38 s, v18W 0,50 s, v06W 0,27 s, v09W 2,20 s, c03 4,78 s, **v12W 24,22 s**
(10,8 M espansioni); x05W 0,11 s e x16B 0,27 s nell'ablazione.

Quattro fatti che il banco piccolo non mostrava:

1. **Il limite di profondità chiude quasi tutti i lavori lunghi.** Con la
   tabella grande, 7 aperture su 8 finiscono `IGNOTO profondita` (percorso oltre
   `max_profondita` = 100.000 semimosse) dopo 20–68 milioni di espansioni, e
   tutti i lavori `vicino`/`ablazione` non risolti si fermano così dopo 1–5
   milioni di espansioni (5–13 s), tranne x15B (`archivio_pieno`). Il budget di 10^8 viene raggiunto da una
   sola apertura. In campagna la condizione d'arresto tipica sarà questa, non
   il budget.
2. **Con 64 MiB la ricerca va in thrashing.** Due sostituzioni per espansione
   e 0,015 riespansioni per prima espansione: le voci vengono sostituite prima
   di essere rivisitate, quindi quasi ogni espansione appare «prima». La
   velocità sale a 1,5–1,9 milioni di esp./s (tutto in cache) ma il lavoro è
   perso: c03 si risolve in 2,16 M espansioni con 4 GiB e non si risolve con
   10^8 espansioni in 64 MiB; v12W richiede 10,8 M espansioni con 4 GiB e
   l'intero budget (risolto solo dalla chiusura finale) con 64 MiB. Nei
   finali profondi con ablazione, il 28% degli inserimenti fallisce perché il
   secchio è tutto bloccato dal percorso.
3. **La tabella da 4 GiB si riempie nelle aperture**: 0,52 sostituzioni per
   espansione in mediana; a03 fa 155 milioni di sostituzioni in 10^8 espansioni.
   Le sostituzioni crescono in fretta oltre i 30 milioni di espansioni (a06:
   7 milioni su 34 milioni di espansioni; a08: 51 milioni su 64 milioni).
4. **La chiusura pesa il 20% nei lavori vicini al database** (soprattutto la
   chiusura finale dopo l'interruzione), il 5% nelle aperture. x15B (ablazione)
   passa 34 s su 120 in 16 chiusure prima di `archivio_pieno`.

## 5. Rivalutazione delle opzioni nel regime realistico

Stesso job 36575, stesse condizioni, ogni opzione da sola rispetto al
riferimento. Per le opzioni pure (pagine, layout) il controllo è che **tutti i
contatori non temporali siano identici al riferimento su tutti i 52 lavori**
(lo sono, per tutte e quattro) e si confronta la somma dei tempi di ricerca sui
lavori in cui il riferimento cerca almeno 5 s (8 aperture per tabella, 7–8
vicini, 3–4 con ablazione; i lavori `vicino` lunghi con 4 GiB sono quelli fermati
per profondità, con la tabella ancora quasi vuota). Tutte le tabelle di questa
sezione si rigenerano con `benchmark_realistico_3.py --riassunto realistico.json
--riferimento base`. Per le opzioni algoritmiche si
confrontano esiti certificati e tempo complessivo del processo per risolvere.

### Tabella riassuntiva

| Opzione | Tabella 4 GiB | Tabella 64 MiB | Raccomandazione |
|---|---|---|---|
| `--iniz mobilita` | vicino: **10/12 risolti contro 6/12**; sui 6 comuni **32,3 → 6,3 s (×5,1)**; ablazione 4/6 contro 2/6. Aperture: nessuna risolta, ma nessuna si ferma più per profondità: usano tutto il budget | vicino 8/12 contro 5/12; v12W 64,7 → 0,3 s; ablazione 4/6 contro 2/6 | **la sola opzione con un effetto grande: da provare come predefinita** (vedi sotto) |
| `--stati-incrementali si` | vicino comuni 32,3 → 25,6 s (×1,26, quasi tutto v12W 24,2 → 17,7 s); aperture esp./s ×1,05; nessun nuovo risolto | esp./s ×0,61 (aperture), ×0,80 (vicino); c03 risolto ma v12W perso | piccolo vantaggio solo con tabella grande; resta spenta |
| `--invecchiamento-tt si` | nessun guadagno sui tempi (32,5 contro 32,3 s); esp./s ×0,80 aperture, ×0,90 vicino; +400 MiB di RSS | vicino 6/12 contro 5/12; v12W 64,7 → 0,5 s, c03 risolto in 5,1 s; riespansioni/prima 0,62 contro 0,015 nelle aperture (molto meno thrashing), esp./s ×0,48 | utile solo con tabella sottodimensionata; spenta se ogni processo ha qualche GiB |
| `--chiusura-periodica 1000` | vicino comuni 32,3 → 20,6 s (v12W 24,2 → 4,2 s), ma i lavori brevi peggiorano molto: x16B 0,3 → 13,2 s, v18W 0,5 → 2,6 s | vicino 3/12 contro 5/12 (v09W e v12W persi) | no, con N = 1000 |
| hash incrementale (`SOLVER_HASH_INCREMENTALE`) | vicino comuni 32,3 → 38,1 s (×0,85, v12W 24,2 → 29,8 s); esp./s ×0,96 aperture | esp./s ×1,06 aperture, ×0,91 vicino; stessi risolti | no |
| pagine piccole (`DAMA_SOLVER_PAGINE_GRANDI=0`) | **più lento senza pagine grandi**: aperture ×0,986, vicino ×0,931, ablazione ×0,964 | nessuna differenza (≤0,3%) | tenere la politica attuale (pagine grandi da subito per i budget lunghi) |
| layout `SOLVER_TT_RIGHE` | **più veloce**: aperture ×1,031, vicino ×1,128, ablazione ×1,081 (per lavoro 1,004–1,174) | più lento: aperture ×0,965, vicino ×0,976; ablazione ×1,042 | da riconsiderare per la campagna con tabelle grandi (vedi sotto) |
| layout `SOLVER_TT_COMPATTA` | aperture ×0,956, vicino ×1,023, ablazione ×0,995 | ×0,97–1,03 | no |
| `SOLVER_TT_CONTROL` | aperture ×0,954, vicino **×1,201** (tabella quasi vuota), ablazione ×0,988 | ×0,97–1,05 | no come predefinita: aiuta solo quando la tabella è quasi vuota |

I fattori sono «tempo del riferimento / tempo della variante» (maggiore di 1 =
la variante è più veloce). Ogni risultato certo di ogni variante è stato
accettato da `dama_verify`.

### Mobilità, nel dettaglio

È l'unica opzione che cambia il quadro, e lo cambia sui lavori che contano:
quelli vicini al database che il riferimento abbandona per profondità.

| Lavoro (4 GiB) | Riferimento | Mobilità |
|---|---|---|
| v12W | PERDE, 10,8 M esp., 24,2 s | PERDE, 0,33 M esp., **0,7 s** |
| c03 | NON_PERDE, 2,2 M esp., 4,8 s | NON_PERDE, 1,8 M esp., 4,0 s |
| v09W | PERDE, 0,60 M esp., 2,2 s | PERDE, 0,42 M esp., 1,0 s |
| v01B | IGNOTO `profondita`, 9,5 s | **PERDE**, 6,4 M esp., 8,5 s |
| v06B | IGNOTO `profondita`, 10,5 s | **PERDE**, 38 M esp., 47,6 s |
| c01 | IGNOTO `profondita`, 8,6 s | **NON_PERDE**, 6,0 M esp., 8,7 s |
| c02 | IGNOTO `profondita`, 9,3 s | **NON_PERDE**, 50 M esp., 63,2 s |
| x06B (ablazione) | IGNOTO `profondita`, 6,8 s | **PERDE**, 4,4 M esp., 5,7 s |
| x15B (ablazione) | IGNOTO `archivio_pieno`, 119,9 s | **NON_PERDE**, 0,05 M esp., 0,1 s |
| v11B, v04B, x11B, x09B | IGNOTO `profondita`, 5–13 s | IGNOTO budget, 123–144 s |

Il costo: i lavori che restano IGNOTO non si fermano più per profondità dopo
pochi secondi, ma consumano tutto il budget (qui 10^8 espansioni, circa
130 s con 28 processi). Nelle aperture succede a tutte e otto: con la
mobilità nessuna supera i 100.000 livelli. Per il gestore della campagna questo
significa più tempo per ogni IGNOTO, a parità di budget: il budget per lavoro
va scelto sapendolo. Il secondo giro aveva visto b08 passare da risolto a
IGNOTO nel banco piccolo; qui, sui 36 lavori `vicino` e `ablazione` (18
posizioni per due tabelle), la mobilità non perde nessuno dei 15 risolti del
riferimento e ne aggiunge 11 (vicino: 4 con 4 GiB e 3 con 64 MiB; ablazione:
2 con ciascuna tabella). Proposta: provarla come predefinita su un campione della campagna vera
prima di decidere; serve la modifica normativa già indicata nel secondo giro
(parametro in §2.8/9.5 per l'euristica di §3.4).

### Layout a righe, nel dettaglio

Con la tabella da 4 GiB la variante a righe divise è più veloce del record da
40 byte in ogni gruppo e in ogni lavoro lungo (minimo ×1,004, massimo ×1,174),
il contrario di quanto misurato sui banchi piccoli (×0,97). Due spiegazioni
compatibili con i dati: occupa 144 byte per secchio invece di 160 (RSS
5,3 contro 5,7 GiB, quindi meno pagine e meno TLB) e la riga chiavi da 64
byte basta a rispondere «assente» con una sola linea di cache, cosa che conta
quando le ricerche mancano la cache. Con 64 MiB, tutto in cache, il costo
delle istruzioni in più torna a prevalere. È una scelta pura (contatori
identici): se la campagna userà tabelle di qualche GiB, va rimisurata nel
build di produzione su un campione più ampio e potrebbe diventare il layout
predefinito.

### Combinazioni con la mobilità (job 36592)

Visto il risultato, un secondo job (**36592**, stesso banco, 28 processi, due
ripetizioni, 624 esecuzioni, tutti i certificati VALIDO) ha confrontato la
mobilità da sola con la mobilità combinata alle altre opzioni, e le chiusure
programmate con primo intervallo 10^5. Il job riproduce esattamente gli esiti
della mobilità del 36575 (i contatori sono deterministici) e sui 6 lavori
`vicino` 4 GiB risolti da entrambi misura di nuovo 32,7 → 6,4 s.

| Variante, rispetto alla sola mobilità | 4 GiB | 64 MiB | Giudizio |
|---|---|---|---|
| mobilità + righe (`SOLVER_TT_RIGHE`) | contatori identici; ricerca aperture ×1,044, vicino ×1,055, ablazione ×1,035; tempo per risolvere i 10 vicini 135,6 → 129,8 s (×1,045) | ×0,98–0,99 | conferma indipendente del vantaggio delle righe con tabella grande |
| mobilità + stati incrementali | stessi risolti; vicino 135,6 → 139,5 s (×0,97); esp./s nelle aperture +7% | esp./s ×0,6 nelle aperture | non aggiunge nulla |
| mobilità + invecchiamento | stessi risolti; vicino ×0,84 | un risolto in più (v06B, 49,7 s); esp./s ×0,70 | solo per tabelle piccole |
| chiusure ogni 10^5 (senza mobilità) | perde v12W (IGNOTO `profondita`); vicino 5/12 | v12W 64,6 → 3,2 s, c03 risolto; 6/12 | no |

## 6. Ventotto processi sullo stesso nodo

Job 36575, prova di carico: lo stesso lavoro (a01, tabella 4 GiB, 20,3 M
espansioni fino a `profondita`) in 1, 7, 14, 28 processi avviati insieme,
ognuno su un core fisico diverso.

| Processi | Durata del gruppo | Esp./s aggregate | Esp./s per processo (mediana) | Rispetto a 1 | PSS del gruppo | Privato | RSS massimo per processo |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 26,2 s | 774.751 | 896.781 | 1,000 | 5,33 GiB | 5,33 GiB | 5,43 GiB |
| 7 | 30,1 s | 4.714.972 | 779.427 | 0,869 | 33,1 GiB | 32,7 GiB | 5,42 GiB |
| 14 | 32,1 s | 8.845.452 | 746.007 | 0,832 | 63,8 GiB | 63,4 GiB | 5,42 GiB |
| 28 | 38,2 s | **14.898.880** | 697.920 | **0,778** | 115,8 GiB | 115,4 GiB | 5,42 GiB |

Con 28 processi ognuno va al 78% della velocità che avrebbe da solo: la
somma delle velocità di ricerca è circa 22 volte quella di un processo
isolato (16,6 volte se si divide per la durata del gruppo, che include
apertura del database e chiusura finale).
La memoria è quasi tutta privata: 4,1 GiB per processo (tabella da 4 GiB
toccata in parte, archivio, PEND, cornici); il database mappato condiviso è
una frazione trascurabile. Il nodo ha 503 GB: con 28 lavoratori c'è posto per
tabelle fino a circa 12 GiB ciascuno. Anche le misure delle opzioni sono state
fatte con 28 processi, quindi includono la contesa reale per banda di memoria
e cache L3.

## 7. Test

Job **36591**, test temporanei su `$SCRATCH`, `DAMA_SOLVER_PROCESSI=4`,
`DAMA_SOLVER_A_PROCESSI=2`, `ctest -j4`, checker di `HEAD`.

| Build | Esito |
|---|---|
| candidato, `cascadelake lto pgo` (suite intera, 13 test) | 12 PASS: `selftest` (16.573 controlli), `figli_generatore` (nuovo, 10^7 posizioni), `grafi_obbligatori`, `grafi_corpus`, `grafi_casuali`, `differenziale`, `robustezza`, `reali_V`, `classifica_database`, `lettori_database`, `lettori_sintetici`, `contatori_benchmark` |
| | `ablazione_A`: falliscono soltanto i tre strati PERDE k = 5 ammessi, con **16/20, 13/20, 13/20** e **229/229** risolti per m = 1 e m = 2, come nel riferimento; `check_ctest.py` accetta |
| hash incrementale, Release (suite comportamentale, 12 test) | gli stessi 11 PASS (senza `contatori_benchmark`, che per costruzione confronta i contatori dell'hash storico); `ablazione_A` con gli stessi conteggi 16/13/13 e 229/229 |

`contatori_benchmark` passa anche nei build portabile e di produzione del job
36573 (sezione 1). Nessun test è stato indebolito; i nuovi controlli sono
`figli_generatore`, il confronto da 20.000 posizioni dentro `selftest` e il
controllo dell'hash del nodo in `mid` sotto `--controlli-interni` (esercitato
dai test che usano i controlli interni).

## 8. Riproduzione

Dalla radice della copia di lavoro, con Git Bash, un lavoro per volta.
Il primo lavoro richiede l'archivio del riferimento (`HEAD` del 13 novembre,
`460cf85`), che lo copia una volta sola in `$BUILD/base_head.tar` e non lo
sovrascrive più:

```sh
git archive --format=tar -o solver/cluster_jobs/base_head.tar 460cf85 solver verify core egdb egdb_raw docs/REGOLE.md
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 28 115 160 solver/cluster_jobs/r3_01_base_task1.sh solver core egdb egdb_raw verify ref corpus scripts docs
rm solver/cluster_jobs/base_head.tar
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 28 115 200 solver/cluster_jobs/r3_03_realistico.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 16 100 64 solver/cluster_jobs/r3_02_suite.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh solver3 28 100 200 solver/cluster_jobs/r3_04_combinazioni.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

Non modificare file delle cartelle copiate mentre il wrapper le carica: `tar`
interrompe la copia («file changed as we read it») e il lavoro non parte.

- `r3_01_base_task1.sh`: checker e binari (riferimento e candidato, portabili
  e `cascadelake lto pgo`; hash incrementale; layout `righe`, `compatta`,
  `controllo`) in `$BUILD/bin`, prova meccanica, A/B a processo singolo,
  esplorazione per scegliere il banco (`cluster_jobs/r3_esplorazione.txt`).
- `r3_03_realistico.sh`: prova di carico (1, 7, 14, 28 processi) e banco
  realistico per tutte le varianti, 28 processi fissati, tre ripetizioni.
- `r3_02_suite.sh`: A/B portabile a cinque ripetizioni, profili a sezioni,
  suite completa sul candidato e suite comportamentale con hash incrementale.
- `r3_04_combinazioni.sh`: mobilità da sola e combinata, chiusure ogni 10^5.

Il banco si esegue anche a mano, su un nodo riservato:

```sh
python3 -I -B solver/tests/benchmark_realistico_3.py --lista solver/tests/benchmark_realistico_3.txt \
    --verify <dama_verify> --variante base=<dama_solver> \
    --variante "mobilita=<dama_solver>;--iniz mobilita" \
    --variante "pagine4k=<dama_solver>;env:DAMA_SOLVER_PAGINE_GRANDI=0" \
    --paralleli 28 --ripetizioni 3 --json out.json
python3 -I -B solver/tests/benchmark_realistico_3.py --riassunto out.json --riferimento base
python3 -I -B solver/tests/benchmark_realistico_3.py --lista solver/tests/benchmark_realistico_3.txt \
    --verify <dama_verify> --variante base=<dama_solver> --solo a01g --carico 1,7,14,28 --json carico.json
```

Il riassunto legge soltanto i JSON registrati, senza lanciare il risolutore.
I risultati grezzi sono in `_cluster/solver3/<id>/` (`realistico.json`,
`carico.json`, `esplorazione.json`, `ab_*.txt`, `contatori_*.txt`, `ctest_*.log`).
Sul portatile: solo compilazione a un thread con `nice -n 19` e selftest.

```sh
wsl -e bash -lc 'P="<repo>"; nice -n 19 cmake -S "$P/solver" -B ~/dama-build/solver3-dev -G Ninja -DCMAKE_BUILD_TYPE=Release && nice -n 19 cmake --build ~/dama-build/solver3-dev -j1 --target dama_solver && ~/dama-build/solver3-dev/dama_solver selftest "$P/egdb_raw/tests/data/vectors.tsv"'
```

## 9. Limiti e problemi aperti

- **Il limite di profondità.** Con le opzioni spente quasi ogni lavoro lungo
  finisce `IGNOTO profondita` (percorsi oltre 100.000 semimosse), sia
  nell'apertura sia vicino al database. Non è un problema di velocità e non è
  stato cambiato nulla: è la domanda D10 di RISOLUTORE che la campagna rende
  concreta. La mobilità la aggira in pratica (nessun percorso così lungo nel
  banco), al prezzo di usare tutto il budget sugli IGNOTO.
- **Tabelle piccole.** Con 64 MiB per processo la ricerca va in thrashing e
  perde soluzioni che con 4 GiB arrivano in pochi secondi. La campagna deve
  dare a ogni lavoratore qualche GiB (il nodo ne permette circa 12 con 28
  lavoratori); l'invecchiamento serve solo se la memoria costringe a tabelle
  piccole.
- **Condizioni di misura.** Tutte le misure realistiche sono con 28 processi
  contemporanei: è il regime della campagna, ma la contesa per banda e cache
  rende rumorosi i confronti di pochi punti percentuali (per questo si
  riportano minimo e massimo per lavoro). Il nodo è scelto libero dal
  wrapper ma PBS può assegnare ad altri gli 84 thread restanti: il carico è
  annotato all'inizio di ogni `job.log`.
- **Banco.** Le posizioni vengono da partite casuali: più sbilanciate delle
  posizioni che il gestore genererà. Le aperture non si risolvono con 10^8
  espansioni, quindi lì le opzioni algoritmiche si confrontano solo con
  grandezze indirette (velocità, riespansioni, sostituzioni), non con il tempo
  per risolvere. Il gruppo con ablazione ha sei posizioni. Il database è il
  2–8, non il 2–10.
- **Prova di carico.** Usa lo stesso lavoro in tutti i processi; non misura la
  memoria di 28 processi con il database a 10 pezzi.
- **Compito 1.** Il guadagno è del 2–3% nel build di produzione e nullo nel
  build portabile: il generatore era una parte piccola del costo di
  un'espansione. Per fattori grandi servono meno riespansioni e meno lavoro
  ripetuto, cioè scelte algoritmiche come la mobilità, non ritocchi del
  generatore.
