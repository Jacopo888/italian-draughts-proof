# Il blocco del gestore

17 novembre 2026. Copia di lavoro `dama-blocco`, ramo `opus/blocco`, partito da `main`
(`5c18f1b`). Modifiche non registrate. Etichette del cluster `gestore6` (corse a tempo,
cpu02 vuoto) e `gestore6b` (corse di soli conteggi, altro nodo). Segue
`docs/LAVORO_SPRECATO.md`: ne usa i risultati, non li ripete.

**Primo incremento** (questo documento): diagnosi, i due rimedi (`--consumo stima`,
`--linea dividi`), le righe di traccia, gli strumenti e le prove. Le varianti misurate
negative per le alternative di X sono descritte qui (sezione 3), ma il loro codice non è
nell'albero. L'orologio scalato agli slot (`consumo condivisa`) e il resto del metro
vanno nel secondo incremento.

## In breve

- **Il meccanismo.** Un nodo con una sola mossa (linea forzata) non viene diviso con
  `--dividi utile`: riceve tentativi sempre più lunghi, fino a una catena nuova da
  4,1·10⁹ espansioni che riparte da zero e dura più di un'ora su un core. Con la sequenza
  fissa nessun risultato deciso dopo quel tentativo entra nello stato logico; tutti i
  lavori successivi hanno già finito, ogni foglia utile è segnata da uno di loro, la
  finestra non è piena: la politica non decide nulla e 27 slot restano fermi (1.3).
- **I tre arresti del pilota sono lo stesso meccanismo**, deciso dalle loro tracce (1.1).
  Una riproduzione strumentata (36982) rifà le stesse 217 decisioni del pilota e mostra
  ogni dettaglio (1.2).
- **I rimedi**, campi di CONFIG versione 8, spenti per difetto: `--consumo stima` (i
  risultati si consumano nell'ordine di una fine stimata fissata alla decisione:
  sequenza ancora deterministica) e `--linea dividi` (il nodo della linea forzata si
  divide insieme al suo unico figlio aperto).
- **Su tre bersagli fermi** (36983, 100 minuti, nodo vuoto): AW_23_24_35 si chiude in
  85,8 minuti, `VALIDO`. AB_21_22_10 e SAW_23_24_017 restano aperti a 100 minuti ma senza
  blocco: 19–24 slot occupati fino alla fine, grafo in crescita. AB_21_22_10 si chiude a
  116 minuti in una corsa di soli conteggi (37016, `VALIDO`, 1974 lavori).
- **Il predefinito non cambia**: stessi lavori e stesso certificato del gestore di prima su
  sei bersagli della scala (36993). Con i rimedi la scala chiude negli stessi tempi (±3%).
- **Le alternative di X**: provarle una alla volta è negativo, da solo (scambia lo spreco
  con core fermi e tempo) e con la divisione dei nodi sotto la mossa scelta (riempie gli
  slot di anticipi buttati). Nessuna di queste regole resta nel codice.
- **La riga `radice`** nella traccia permette a uno script esterno di riconoscere «nessun
  progresso da N minuti» (4).
- **Configurazione raccomandata per i piloti**: quella di CATENA_UNICA §5 più
  `crea --consumo stima --linea dividi` (6).

## 1. Il meccanismo del blocco

### 1.1 Le tracce del pilota

Il pilota della notte (`dama-uscite`, lavori 36947, 36957, 36962) ha conservato per ogni
bersaglio il registro, la traccia e la lista delle decisioni. Il gestore del pilota è
quello di `main` prima del passaggio precedente; le differenze toccano memoria, libro e
contabilità, non le decisioni (`diff` di `continuo.py`, e 1.2). Lo strumento
`manager/bench/blocco_diagnosi.py` legge registro e traccia e dice chi è in testa alla
sequenza fissa, che cosa aspetta e dove sta nel grafo.

Le tre corse ferme hanno la stessa forma.

| | AB_21_22_10 (36947) | AW_23_24_35 (36957) | SAW_23_24_017 (36962) |
|---|---|---|---|
| lavori decisi / con esito / consumati | 217 / 216 / 150 | 151 / 150 / 113 | 169 / 168 / 92 |
| ultima decisione e ultimo consumo | 2934 s (49 min) | 2818 s (47 min) | 3018 s (50 min) |
| lavoro in testa (c+1) | n. 151 | n. 114 | n. 93 |
| budget della testa | 4,096·10⁹ = 16 × budget_max | 4,096·10⁹ = 16 × | 4,096·10⁹ = 16 × |
| tentativo, catena | 5°, catena nuova (tabella 1,6·10¹⁰, nessun predecessore) | 13°, catena nuova | 5°, catena nuova |
| tentativi prima | 256 M, 512 M, 1 G, 2 G (gli ultimi tre una catena) | 1 M … 256 M, 512 M, 1 G, 2 G | 256 M, 512 M, 1 G, 2 G |
| profondità del nodo | 4 (OR, muove X) | 2 (OR) | 3 (AND, muove l'avversario) |
| lavori dopo la testa, già finiti | 66 | 37 | 76 |
| di cui su alternative di X | 48 | 0 | 76 |
| di cui su risposte dell'avversario che servono tutte | 18 | 37 | 0 |
| finestra occupata (n − c) | 67 su 168 | 38 su 168 | 77 su 168 |
| slot occupati dall'80° minuto | 1,0 | 1,0 (dal 60°) | 1,0 (dal 70°) |

Lettura, uguale per i tre:

- La testa della sequenza è un tentativo da 4,1·10⁹ espansioni, sedici volte il budget
  massimo. Parte da capo: la catena precedente finiva a 2,048·10⁹, e oltre il tetto le
  catene hanno fattore 4. Su un core dura più di un'ora.
- Il nodo è stato allungato e non diviso. Il tentativo da 2,048·10⁹ supera 1,024·10⁹
  (budget_max·g²): la regola della convergenza (GESTORE_PER_IL_PILOTA 2.3) non può più
  allungarlo. Resta solo la regola di `--dividi utile`: meno di due figli aperti
  nell'ultimo resoconto, e allora il nodo si allunga senza limite.
- Tutti i lavori decisi dopo la testa hanno già il loro esito. Nessuno si può consumare
  prima della testa. La finestra non è piena (38–77 su 168).
- Dopo l'ultimo consumo il gestore non decide più nulla. Gli anticipi continuano per un
  po' le catene dei lavori finiti, fino alla fine della loro catena. Poi resta un solo
  lavoratore.

Il blocco finale è l'ultimo gradino di una scala. Ogni cinque minuti, chi è in testa alla
sequenza e quanti lavori dopo di lui hanno già l'esito (AB_21_22_10):

| minuto | decisi | consumati | testa: budget | lavori dopo la testa già finiti |
|---:|---:|---:|---|---:|
| 10 | 19 | 9 | 256 M (il nodo della linea forzata, 1° tentativo) | 9 |
| 20 | 44 | 28 | 512 M (stesso nodo) | 7 |
| 30 | 91 | 44 | 1 G (stesso nodo) | 25 |
| 40 | 150 | 91 | 2 G (stesso nodo) | 24 |
| 50–100 | 217 | 150 | 4 G (stesso nodo, catena nuova) | 10 → 66 |

Dal decimo minuto la macchina logica aspetta, uno dopo l'altro, i tentativi dello stesso
nodo; ogni tentativo raddoppia, quindi ogni attesa è più lunga della precedente. Su
AW_23_24_35 e SAW_23_24_017 la scala è la stessa (512 M al 10°–15° minuto, 1 G al 20°–25°,
2 G al 30°–35°, 4 G dal 47°–50°).

Il coordinatore segnala due altri casi del pilota sullo scheletro a costo minimo:
SAW_21_22_044 (22 pezzi) fermo per 180 minuti con un core al lavoro, grafo a 11 nodi, 8
chiusi, decisioni da 60 a 63; SAB_21_22_117 che avanza a scatti con lunghe attese su un
core. Hanno l'aspetto dello stesso meccanismo; non li ho analizzati né misurati.

### 1.2 La riproduzione strumentata (lavoro 36982)

AB_21_22_10, configurazione raccomandata (F spenta), 28 lavoratori, cpu02 vuoto (carico
all'avvio 0,06), 75 minuti, contabilità e diagnosi accese (`gestore6_01_diagnosi.sh`). La
traccia porta le righe nuove `radice`, `nessun_passo`, `diag_foglia`, `motivo_oltre`
(sezione 4). Ogni 3 minuti `dama_gestore stato`; alla fine i `figli.txt` di tutti i lavori.

**Stessa corsa del pilota.** Le 217 decisioni sono identiche, una per una, a quelle del
pilota 36947 (codice di questo passaggio contro il codice del pilota). L'ultima decisione
è a 2926 s, contro 2934 s.

**Il lavoro in testa.** n. 151, nodo `B:W9,15,18,23,26,27,29,30,31,32:B1,2,3,4,6,7,10,11,17`,
profondità 4, OR (muove X). Tentativo 5, budget 4,096·10⁹ (16 volte budget_max), tabella
1,6·10¹⁰, nessun predecessore: riparte da zero. Lanciato a 2926 s; a 4501 s (fine della
corsa) non è finito.

**Perché allungato e non diviso.** Le righe `motivo_oltre` (1001 s e 2926 s): converge 0,
figli aperti 1, stati dei figli `APERTO:1`. Il nodo ha **una sola mossa** (una presa
obbligata). Il suo unico figlio `W:W9,18,23,26,27,29,30,31,32:B1,2,3,4,6,7,10,17,20` riceve
tutte le espansioni del lavoro (255 999 999 su 256 M, poi 2 047 999 999 su 2 048 M), con
pn 575 e dn 162 in entrambi i resoconti. Con `--dividi utile` un nodo con meno di due figli
aperti si allunga senza limite: dividerlo darebbe lo stesso lavoro all'unico figlio. Così
però tutta la ricerca sotto quel figlio resta in un solo lavoro, che raddoppia a ogni
tentativo.

**Che cosa aspettano i 27 slot.** L'ultima riga `nessun_passo` (3624 s): c = 150, n = 217,
finestra piena 0 (67 su 168), testa senza esito, 66 risultati in attesa. Le 71 foglie
rilevanti del grafo: 66 segnate da un lavoro deciso e già finito ma non consumato, 1 dal
lavoro in corso (la testa), 4 saltate dalla discesa (numeri (∞, 1): mosse di X che il
database dà per perse, inutili sotto un nodo OR ancora dimostrabile). Nessuna libera.
Quindi non è la finestra; non è la memoria (nessun lavoro deciso aspetta l'ammissione:
tutti i 216 hanno l'esito); non sono le regole degli anticipi (hanno portato le catene dei
lavori finiti fino alla loro fine, poi non hanno più nulla da anticipare: slot occupati
22 → 10 → 5 fra il 50° e il 75° minuto). È l'ordine fisso del consumo: finché la testa non
è consumata nessun risultato successivo entra nello stato logico, e ogni foglia utile ha
già un lavoro in volo.

**I nodi aperti.** In questa corsa 71 aperti, tutti rilevanti; 33 nodi dimostrati, 14
divisi. Nessuno vale un lavoro perché ognuno ne ha già uno, deciso e finito, che aspetta il
suo turno. Nelle corse del pilota con più nodi la forma è la stessa (tabella 1.1).

**Contabilità fisica (corsa aperta, completa).** 36,22·10⁹ espansioni: anticipi scartati
13,18·10⁹; prima della divisione 3,07·10⁹; il resto (19,97·10⁹) è «altro» perché senza
chiusura non c'è prova a cui attribuirlo.

### 1.3 Il meccanismo in due frasi

Un nodo con una sola mossa (linea forzata) non viene mai diviso con `--dividi utile`:
riceve tentativi sempre più lunghi (256 M, 512 M, 1 G, 2 G, poi una catena nuova da 4,1 G
che riparte da zero e dura più di un'ora su un core), e con la sequenza fissa la macchina
logica aspetta ognuno di essi prima di consumare qualunque risultato deciso dopo. Mentre
l'ultimo gira, tutti i lavori decisi dopo hanno già finito ma non si possono consumare,
ogni foglia utile del grafo è segnata da uno di loro e la finestra non è piena: la
politica non decide nulla e 27 slot restano fermi.

## 2. I rimedi

Ogni rimedio è un campo di CONFIG versione 8, spento per difetto. Un file di versione 8
porta tutti i campi delle versioni prima (`libro -`, `catena_unica no`, `ferma_anticipi no`
quando sono spenti) e le righe `consumo` e `linea`. I file delle versioni 1–7 si scrivono e
si leggono come prima: senza le nuove opzioni `crea` scrive la stessa CONFIG, byte per byte.

### 2.1 Consumo per fine stimata (`crea --consumo stima`)

**Che cosa cambia.** Con la sequenza fissa i risultati si consumano nell'ordine delle
decisioni. Con `--consumo stima` si consumano nell'ordine di una fine stimata, fissata
quando il lavoro viene deciso:

    V(lavoro) = V(ultimo lavoro consumato) + espansioni che il lavoro aggiunge

Le espansioni aggiunte sono il budget, meno il budget del lavoro che esso continua (stessa
catena). A parità di V vale l'ordine delle decisioni. La macchina logica aspetta il lavoro
con la V più piccola, non il più vecchio. È la sequenza di un calcolatore con un core per
lavoro, tutti alla stessa velocità: un lavoro lungo deciso presto non trattiene i lavori
corti decisi dopo di lui. I lavori partono ancora nell'ordine delle decisioni: il lungo
parte subito e viene consumato tardi.

**Che cosa resta uguale.** V dipende solo dal registro: budget, predecessore e numero di
risultati consumati quando il passo è stato deciso (la riga `PASSO k c`). Lo stato conserva
per ogni lavoro il `c` del suo passo (`Stato.c_lavoro`, anche nelle istantanee). Alla
ripresa la macchina rifà lo stesso intreccio di decisioni e consumi. Valgono quindi le
garanzie della sequenza fissa: lavori decisi, fatti usati e certificato della radice sono
funzione di CONFIG e dei risultati dei lavoratori; non dipendono da P, dai tempi,
dall'ordine di arrivo, dalle interruzioni; una corsa continuata è uguale a una corsa da
capo. Cambia solo quale sequenza deterministica si segue: sono altri lavori rispetto alla
versione 7, per questo è un campo di CONFIG. Verifica sul cluster: le 1720 decisioni di
AB_21_22_10 in 36983 (cpu02) sono esattamente le prime 1720 della corsa 37016 (cpu04,
altro momento, 1974 decisioni fino alla chiusura).

**Che cosa non fa.** Non toglie ogni attesa: se il lavoro con la V minima non è finito,
la macchina aspetta. Lo aspetta però solo quando, nel modello, dovrebbe essere finito.
Il modello conta un core per lavoro: con 168 lavori in volo su 28 core l'orologio corre più
piano del tempo vero (2.3).

### 2.2 Linea forzata divisa (`crea --linea dividi`)

**Che cosa cambia.** Con `--dividi utile` un nodo al budget massimo, non risolto, con meno
di due figli aperti nell'ultimo resoconto, riceve un tentativo più lungo, senza limite. Con
`--linea dividi`, se il figlio aperto è esattamente uno e il nodo non converge, il nodo
viene diviso insieme a quel figlio, nello stesso passo: entrano in G i figli del nodo e i
figli del figlio aperto. Il figlio aperto diventa interno; i suoi figli sono foglie e
ricevono lavori in parallelo. Se il figlio aperto è già un nodo di G (trasposizione) si
divide solo il nodo. I figli già decisi nel resoconto entrano come fatti attraverso i loro
certificati, come in ogni divisione. Traccia: `linea_forzata <nodo> <figlio> <nipoti>`.

**Che cosa resta uguale.** È una regola sullo stato logico (resoconto dell'ultimo tentativo
consumato), come `--dividi utile`: determinismo, ripresa e certificati come prima. Cambiano
i lavori decisi, quindi è un campo di CONFIG. Richiede `--dividi utile`.

### 2.3 I tre bersagli fermi (lavori 36983 e 37016)

36983: cpu02, nessun altro lavoro, carico all'avvio 0,70. Configurazione raccomandata più
`--consumo stima --linea dividi` («SL»), 100 minuti per bersaglio come nel pilota,
contabilità accesa (`gestore6_02_rimedi.sh`). Una corsa per bersaglio: non è un intervallo.

| Bersaglio | Pilota (raccomandata) | SL: esito | minuti | espansioni fisiche | lavori decisi | nodi dimostrati | slot occupati (media per 5 min, dal 15° al 95°) | divisioni su due livelli |
|---|---|---|---:|---:|---:|---:|---:|---:|
| AW_23_24_35 | fermo dal 47° minuto, aperto a 100 (> 1,5·10¹⁰) | **NON_PERDE, `VALIDO`** nella cartella con la sola chiusura (27 certificati) | **85,8** | 7,00·10¹⁰ | 1183 | 108 | 19–24 | 22 |
| AB_21_22_10 | fermo dal 49°, aperto a 100 (> 3,6·10¹⁰) | aperto | 100 | 7,79·10¹⁰ | 1720 | 294 | 20–24 | 10 |
| SAW_23_24_017 | fermo dal 50°, aperto a 100 (> 2,9·10¹⁰) | aperto | 100 | 7,95·10¹⁰ | 1230 | 98 | 18–24 | 16 |

Il blocco non c'è più: in tutte e tre le corse gli slot restano occupati fino alla fine e
il grafo cresce. Un bersaglio su tre si chiude entro 100 minuti. Gli altri due restano
aperti ma in movimento: per la regola del pilota «aperti in movimento», da continuare.

**AB_21_22_10 con più tempo: soli conteggi (37016).** Stessa configurazione, etichetta
`gestore6b`, cpu04 (vuoto all'invio, carico non controllato durante la corsa), limite
200 minuti. **Si chiude: NON_PERDE, `VALIDO`** nella cartella con la sola chiusura (20
certificati), 1974 lavori decisi, 9,09·10¹⁰ espansioni fisiche, a 6978 s (116 minuti).
Questi minuti non sono una misura di tempo a norma (nodo non garantito vuoto, nessuna
alternanza); i lavori decisi, il verdetto e il certificato non dipendono dal carico.
Contabilità: produttori della prova 0,51·10⁹, prefissi IGNOTO sulla prova 0,51·10⁹, prima
della divisione 23,66·10⁹, alternative di X 57,92·10⁹, anticipi scartati 8,30·10⁹.
SAW_23_24_017 nella stessa corsa: in corso alla scrittura (secondo incremento).

Contabilità di AW_23_24_35 (36983, chiusa, completa): produttori della prova 1,25·10⁹,
prefissi IGNOTO sulla prova 0,71·10⁹, prima della divisione 15,29·10⁹, alternative di X
34,83·10⁹, anticipi scartati 17,88·10⁹. Più della metà del lavoro resta sulle alternative
di X, come su L20 (LAVORO_SPRECATO).

**Che cosa limita ora.** Alla fine di AB e SAW in 36983 la finestra è piena (168 su 168) e
135–157 lavori hanno già l'esito senza essere consumati; 123 foglie di SAW sono libere ma
non si può decidere. L'orologio stimato avanza più piano del tempo vero (un core per
lavoro nel modello, 28 core veri per 168 lavori in volo). Un lavoro da 1,024·10⁹ di AB,
finito al 34° minuto, al 100° non era ancora consumato. È il prossimo limite, non un blocco:
gli slot restano pieni. L'orologio scalato agli slot è misurato nel secondo incremento.

### 2.4 Il predefinito non cambia; SL sulla scala (lavoro 36993)

cpu02, nessun altro lavoro, carico all'avvio fra 1,3 e 12 (coda della corsa precedente
dello stesso lavoro; gli script aspettano carico ≤ 27). Contabilità accesa. Per ogni
bersaglio, in quest'ordine: V0 = gestore congelato prima di questo passaggio
(`gestore6_base.tar`, `git archive` di `main`), B1 = questo gestore, configurazione
raccomandata, poi SL (e U, SLU: sezione 3). Una corsa per variante.

**Identità del predefinito: verde su sei bersagli.** V0 e B1 decidono la stessa lista di
lavori e danno lo stesso certificato della radice, `VALIDO` nella cartella con la sola
chiusura: L20_4_B 240 lavori, P14_0W 153, P16_0W 99, P16_1B 119, P18_4W 175, P18_0W 195
(righe `CONFRONTO ... VERDE` del lavoro). Anche la riproduzione 36982 ha le 217 decisioni
del pilota. Queste identità sono conteggi: non dipendono dal carico.

| Bersaglio | V0 s | B1 s | SL s | lavori B1 / SL | esp. fisiche M B1 / SL | slot liberi B1 / SL |
|---|---:|---:|---:|---|---|---|
| L20_4_B | 129 | 130 | 130 | 240 / 240 | 1430 / 1417 | 29% / 29% |
| P14_0W | 442 | 442 | 444 | 153 / 159 | 4376 / 4425 | 41% / 40% |
| P16_0W | 171 | 177 | 179 | 99 / 99 | 981 / 987 | 66% / 66% |
| P16_1B | 127 | 126 | 128 | 119 / 119 | 617 / 619 | 71% / 70% |
| P18_4W | 161 | 159 | 160 | 175 / 175 | 1124 / 1132 | 52% / 53% |
| P18_0W | 83 | 87 | 83 | 195 / 195 | 941 / 910 | 26% / 26% |

SL chiude tutto, certificati `VALIDO`, tempi entro ±3% di B1. Una corsa per variante non
dà un intervallo; la differenza fra V0 e B1, che fanno gli stessi lavori, è dello stesso
ordine (fino a 3,5% su P16_0W). SL decide la stessa lista di B1 su cinque bersagli su sei;
su P14_0W le prime 152 decisioni coincidono e poi c'è una divisione su due livelli (159
lavori). Sulla scala SL non guadagna e non perde.

## 3. Le alternative di X

Le varianti qui sotto sono misurate e negative: il loro codice non è in questo incremento
(una copia è conservata fuori dall'albero per il secondo).

### 3.1 Una alla volta (`--alternative una`, lavoro 36993)

Regola: dove muove X e la posizione è ancora dimostrabile, la discesa entra nelle mosse
nell'ordine dei numeri, e passa alla successiva solo quando tutte le precedenti hanno
ricevuto budget_max espansioni nel loro sottoalbero (lavori consumati) o sono decise. È
diversa dalle `K alternative` di PUNTA_MOTORE 4.6 (sempre e solo le K migliori): qui il
numero di mosse aperte cresce con il lavoro speso. U = raccomandata + `--alternative una`;
SLU = U + SL. Limite 12 minuti.

| Bersaglio | B1 s / esp. M / slot liberi | U | SLU |
|---|---|---|---|
| L20_4_B | 130 / 1430 / 29% | aperto a 720 s / 2855 / 79% | 393 / 2653 / 62% |
| P14_0W | 442 / 4376 / 41% | aperto / 4583 / 62% | aperto / 5118 / 57% |
| P16_0W | 177 / 981 / 66% | aperto / 2127 / 85% | 447 / 2211 / 74% |
| P16_1B | 126 / 617 / 71% | 249 / 998 / 78% | 248 / 998 / 78% |
| P18_4W | 159 / 1124 / 52% | 186 / 1149 / 58% | 183 / 1146 / 58% |
| P18_0W | 87 / 941 / 26% | 165 / 1484 / 43% | 169 / 1499 / 44% |

Peggio ovunque, nel tempo e nelle espansioni. Le alternative di X calano (L20: da 1309 M a
0–311 M), ma il lavoro non sparisce: diventa anticipi scartati (L20: da 52 M a 2016–2266 M)
e slot fermi (da 29% a 62–79%). Le catene delle mosse bloccate corrono avanti
nell'anticipo fino alla fine della catena e poi vengono buttate, mentre la mossa scelta non
basta a riempire 28 slot. È lo spostamento fra categorie che il metro deve rifiutare, più
tempo perso. Provare le mosse di X una alla volta è solo metà di una politica: da sola
scambia lo spreco con core fermi.

### 3.2 I core liberati alla mossa scelta (`--alternative riserva`, lavoro 37014, parziale)

Indicazione del responsabile dopo 36993: il guadagno va cercato nel dare lavoro utile ai
core liberati, non nel togliere le alternative. Regola: come `una`, ma quando nessuna
foglia necessaria è libera si divide la foglia più dimostrativa con un lavoro in volo sotto
le mosse scelte (i suoi figli servono tutti); solo se non si può dividere nulla la discesa
prende le altre mosse di X. La condizione «nessuna foglia libera» è dello stato logico: la
sequenza resta deterministica.

Risultato su L20_4_B (12 minuti), con SL: **non chiude**; 2179 lavori decisi, 1442
divisioni di riserva, 8,53·10⁹ espansioni di cui 7,94·10⁹ anticipi scartati, slot liberi
21%. Lo stesso con l'orologio scalato: non chiude. Gli slot si riempiono, ma di lavoro
inutile: dividere un nodo che ha un lavoro in volo rende inutile la catena di quel lavoro,
che l'anticipo stava portando avanti. Negativo. Il resto della scala di 37014 entra nel
secondo incremento.

Quattro varianti negative finora (U, SLU, SLR, SCR). Restano le alternative in parallelo di
oggi.

## 4. La riga `radice` nella traccia

Su ogni stato logico nuovo che la macchina valuta, il primo e quello che chiude la radice
compresi, la traccia riceve:

    <s> radice <pn> <dn> <aperti> <aperti rilevanti> <dimostrati> <confutati> <divisi> <c> <n>

pn e dn sono quelli della radice (`inf` se infiniti), calcolati da `politica.numeri` come
per la scelta del lavoro. «Dimostrati» e «confutati» contano i nodi di G nei punti fissi;
«divisi» i nodi interni; c e n i lavori consumati e decisi. Sullo stesso stato i numeri non
cambiano e la riga non si ripete. In 36982 pn della radice scende da 110 554 (617 s) a 575
(1596 s) a 59 (2926 s), poi nessuna riga nuova fino alla fine (4501 s).

**Come leggerla da fuori.** La prima colonna è in secondi dall'avvio del gestore; la riga
`inizio` porta l'ora assoluta (epoch) dell'avvio. Basta:

    ultimo = secondi dell'ultima riga `radice` completa (0 se non ce ne sono)
    fermo da = ora − (epoch della riga `inizio` + ultimo)

Una riga nuova esce a ogni cambiamento dello stato logico: consumo di un risultato, nuovo
fatto, divisione, nodo esaurito; anche con la finestra piena. Una decisione che lancia un
lavoro senza dividere non cambia lo stato valutato e non dà una riga. **Ogni corsa scrive
almeno una riga**: la prima valutazione, prima di ogni decisione. Anche una radice chiusa
dall'onda iniziale, senza alcun lavoro (il grafo astratto di seme 7 nella prova), scrive la
sua riga, con la radice decisa. In una corsa chiusa l'ultima riga ha pn 0 (NON_PERDE) o dn 0
(PERDE). Una sorveglianza che si arma alla prima riga si arma quindi sempre, entro la prima
valutazione dopo l'avvio (o la ripresa). «Nessuna riga `radice` da N
minuti» vuol dire «nessun cambiamento dello stato logico da N minuti»: il blocco di 1.3.
Nella corsa 36982 l'ultima riga è a 2926 s: con N = 20 il blocco si riconosce al 69°
minuto invece che al 100°. Non serve leggere altro né rifare la macchina logica. Una riga
incompleta in coda al file (scrittura in corso) va ignorata. Con più `esegui` nella stessa
traccia vale l'ultima riga `inizio`.

Accanto: `nessun_passo` (la politica non trova un passo e aspetta: testa, risultati in
attesa, motivo per ogni foglia rilevante), `motivo_oltre` (perché un nodo al tetto si
allunga), `linea_forzata`, `diag_foglia` (una riga per foglia, solo con
`DAMA_GESTORE_DIAGNOSI=1`). Elenco dei campi in `manager/gestore/traccia.py`.

**Nessun effetto sulle decisioni.** Le righe escono solo con `--traccia`; la traccia non è
mai sincronizzata né riletta. Le funzioni sono di sola lettura sullo stato logico.
`manager/tests/test_blocco.py`, parte 1: su grafi astratti (pn, continuazione, anticipo,
`dividi` sempre e utile) stessi lavori decisi e stesso certificato senza traccia, con
traccia, con traccia e diagnosi; nessun file della cartella di stato nomina questi eventi;
righe ben formate (c ≤ n, c non decrescente, numeri ≥ 1 o `inf`, nessuna riga ripetuta).
Su un caso reale lungo: la corsa 36982 (con traccia e diagnosi) ha le stesse 217 decisioni
del pilota 36947 (senza le righe nuove). Le corse 36982–37016 hanno la prima versione della
riga, emessa solo quando la politica cerca un passo: una corsa chiusa dall'onda iniziale non
ne scriveva nessuna (la rete 37050 l'ha trovato: «nessuna riga radice» sul grafo di seme 7,
zero lavori decisi). Ora la riga esce a ogni stato valutato; stessa funzione, sola traccia;
la prova richiede almeno una riga per corsa e la radice decisa nell'ultima riga di una corsa
chiusa.

Nella prova, il contatore «divisioni su due livelli» è stampato solo per gli scenari con
`--linea dividi` (prima compariva anche, a 0, per gli scenari `stima`, che non la usano). A
scala piena (37050) gli scenari `linea` hanno fatto 26 divisioni su due livelli e quelli
`entrambi` 15, con tutte le varianti uguali al riferimento: sessioni, anticipo e no,
memoria minima, abbandoni, un processo, uccisioni del gestore e dei lavoratori con ripresa.

## 5. Che cosa garantisce ogni modo

| Modo | Lavori decisi e certificato della radice | Corsa continuata = corsa da capo | Esito |
|---|---|---|---|
| `sequenza fissa`, `consumo decisione` (predefinito) | funzione di CONFIG e dei risultati | sì | quello della prova controllata |
| `sequenza fissa`, `consumo stima` | funzione di CONFIG e dei risultati (un'altra sequenza) | sì | come sopra |
| `sequenza libera` (esistente) | dipendono dall'ordine di arrivo | no: stato valido, non lo stesso | lo stesso esito, certificato forse diverso |

`--linea dividi` è una regola dello stato logico e vale in ogni modo. In ogni modo il
certificato della radice è controllato per intero dal verificatore: la correttezza non
dipende dall'ordine. Non ho aggiunto un modo che consumi in ordine di arrivo: esiste già
(`sequenza libera`) e rinuncia alla riproducibilità; `consumo stima` toglie il blocco
senza rinunciarvi.

## 6. Configurazione raccomandata per i piloti

```
dama_gestore crea <stato> --fen <posizione> --obiettivo <X> --politica pn --finestra 168 \
    --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile \
    --consumo stima --linea dividi \
    --budget <B0> --budget-max <256·B0> \
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2" ...
dama_gestore esegui <stato> --esecutore servizio --processi 28 --sessioni 400 --istantanea 20000 \
    --memoria-gb 160 --anticipa si --gestione-sessioni costo --traccia <file>
```

Cioè CATENA_UNICA §5 più `--consumo stima --linea dividi`; F (`--ferma-anticipi`) spenta,
come nel passaggio precedente. Misure a favore: AW_23_24_35 chiuso in 85,8 minuti invece di
fermo; AB_21_22_10 chiuso (116 minuti, soli conteggi); nessun blocco nei tre bersagli; la
scala da 14 a 20 pezzi negli stessi tempi. Limiti: una corsa per bersaglio; i quattro
bersagli di regressione del pilota (48–79 minuti) e il metro P20/P22 non sono ancora
misurati con SL (secondo incremento). Con `--traccia` uno script può fermare un bersaglio
dopo N minuti senza righe `radice` (sezione 4).

## 7. Provato e scartato

- `--alternative una` (3.1): negativa, codice tolto.
- `--alternative riserva` (3.2), con l'orologio di `stima` e con quello scalato: negativa
  su L20, codice tolto da questo incremento.
- Dare gli slot fermi ai figli del nodo allungato, da adottare solo se l'allungamento
  fallisce: non provato. Con l'adozione esatta dell'anticipo il lavoro anticipato serve solo
  se la macchina decide poi lo stesso identico lavoro; dopo un allungamento fallito i figli
  ricevono budget dal resoconto nuovo, quindi altri lavori: sarebbe tutto scartato.
  `--linea dividi` toglie l'allungamento stesso.
- Estendere l'anticipo oltre la fine delle catene (decidere prima le divisioni): già
  misurato negativo in CATENA_UNICA 2.3–2.6 (memoria e lavori decisi bloccati).
  `--consumo stima` lascia partire il lavoro nuovo per via logica.

## 8. Che cosa resta (secondo incremento)

- L'orologio scalato agli slot (`consumo condivisa`): su L20 una corsa 119 s contro 130,
  1366 M contro 1430 M espansioni, slot liberi 26% contro 29%; il resto della scala in
  37014. Va misurato sui bersagli grandi prima di raccomandarlo.
- SAW_23_24_017 con 200 minuti (37016, in corso).
- I quattro bersagli di regressione del pilota, B contro SL a tempo su nodo vuoto
  (`gestore6_05_metro.sh`), e il metro P20_0W/P22_3B.
- Gli altri casi del pilota (SAW_21_22_044, SAB_21_22_117).

## 9. Riproduzione e prove

Script in `manager/bench/cluster/` (Git Bash, radice della copia, un lavoro per etichetta,
`SOL_FULLDB=1 SOL_HOST=cpu02`, cartelle `solver manager core egdb egdb_raw verify ref corpus
scripts docs tools`; le liste private in `manager/bench/_privati/`, escluse da git):

| Script | Lavoro | Contenuto |
|---|---|---|
| `gestore6_01_diagnosi.sh` (`sol_lungo.sh gestore6 28 100 190`) | 36982 | riproduzione strumentata di AB_21_22_10 |
| `gestore6_02_rimedi.sh` (`sol_lungo.sh gestore6 28 330 190`) | 36983 | L20 e i tre bersagli fermi con SL |
| `gestore6_03_scala.sh` (`sol_lungo.sh gestore6 28 200 190`) | 36993 | V0, B1, SL sulla scala e L20 (in 36993 anche U, SLU) |
| `gestore6_07_conti.sh` (`sol_lungo.sh gestore6b 28 420 190`, altro nodo) | 37016 | AB e SAW con SL, 200 minuti, soli conteggi |
| `gestore6_05_metro.sh` | — | secondo incremento: regressione B/SL e P20/P22 |

`gestore6_comune.sh` è la parte comune (binari per impronta dei sorgenti in `$BUILD/bin6`,
lista, campionamento di `stato` ogni 3 minuti, `figli.txt` di ogni lavoro alla fine).
Analisi: `manager/bench/blocco_diagnosi.py <cartella>` (testa della sequenza, storia del
nodo, slot), `manager/bench/blocco_tabella.py <lavoro>...` (una riga per corsa: esito,
tempo, verifica, lavori, categorie, slot liberi), `manager/bench/blocco_figli.py`.

**Prove locali** (WSL, `nice -n 19`, senza database; binari in `~/dama-build/blocco-*`,
`manager/bench/cluster/gestore6_locale.sh`):

```sh
wsl -e bash -lc "nice -n 19 bash manager/bench/cluster/gestore6_locale.sh"
wsl -e bash -lc "DAMA_GESTORE_SCALA=0.34 bash manager/tests/blocco_locale.sh onde blocco"
wsl -e bash -lc "bash manager/tests/blocco_locale.sh anticipo blocco continuazione catena_unica"
wsl -e bash -lc "bash manager/tests/blocco_locale.sh onde spreco_review spreco_contabilita revisione continuo grafi invarianti interruzioni"
wsl -e bash -lc "bash manager/tests/blocco_locale.sh spreco continuazione"
```

`blocco_locale.sh` è `quick_review.sh` con le cartelle `blocco-*`. `test_blocco` è nella
lista predefinita di `manager/tests/run_all.sh`: nel modo predefinito esegue tutto (parti 1
e 2 e le prove unitarie di CONFIG 8); negli altri modi, dove le parti 2 si ripeterebbero
identiche, solo le prove unitarie e la parte 1.

**Rete completa** (la esegue il coordinatore sul codice finale; non l'ho eseguita):

```sh
SOL_FULLDB=1 SOL_HOST=cpu02 bash scripts/cluster/sol_lungo.sh gestore6 28 300 190 \
    manager/bench/cluster/gestore6_04_rete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

`gestore6_04_rete.sh` esegue `test_blocco` a scala piena, poi `gestore5_04_rete.sh` invariato
(che comprende la rete originale, dove `test_blocco` gira nei nove modi); verde se
`BLOCCO VERDE` (richiede `blocco: OK` e `SPRECO VERDE`).

## Registro dei lavori

| Lavoro | Etichetta, nodo | Esito acquisito |
|---|---|---|
| 36982 | gestore6, cpu02, carico 0,06 | riproduzione di AB: 217 decisioni uguali al pilota, blocco dal 49° minuto, diagnosi completa |
| 36983 | gestore6, cpu02, carico 0,70 | SL: L20 chiuso (131 s), AW_23_24_35 chiuso (85,8 min, `VALIDO`), AB e SAW aperti a 100 minuti senza blocco |
| 36993 | gestore6, cpu02 | identità del predefinito su sei bersagli; SL neutro sulla scala; U, SLU negativi |
| 37014 | gestore6, cpu02 | in corso: SLR, SC, SCR sulla scala (SLR e SCR negativi su L20; SC promettente su L20) |
| 37016 | gestore6b, cpu04 | in corso: AB con SL chiuso a 116 minuti, `VALIDO` (soli conteggi); SAW in corso |

## File cambiati

- `manager/gestore/config.py`: CONFIG versione 8 (`consumo`, `linea`).
- `manager/gestore/continuo.py`: consumo per fine stimata (coda, orologio, ripresa), linea
  forzata divisa, righe di traccia.
- `manager/gestore/principale.py`: `Stato.c_lavoro` (anche nelle istantanee), opzioni di `crea`.
- `manager/gestore/traccia.py`: elenco degli eventi nuovi.
- `manager/tests/test_blocco.py` (nuovo), `manager/tests/run_all.sh` (lista),
  `manager/tests/blocco_locale.sh` (nuovo).
- `manager/bench/blocco_diagnosi.py`, `blocco_tabella.py`, `blocco_figli.py` (nuovi).
- `manager/bench/cluster/gestore6_*.sh`, `gestore6_base.tar` (gestore congelato).
- `manager/README.md`, questo documento.

Nessun cambiamento in `solver/`, `verify/`, `egdb_raw/`, `core/`, `docs/REGOLE.md`,
`third_party/`, negli script del cluster.
