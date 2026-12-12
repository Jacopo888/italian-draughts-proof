# Catena unica: il gestore con la tabella che cresce

Registro del 15 novembre 2026, copia `insieme/catena` (base: `5cdf48c`, il main con la
revisione del gestore e la tabella che cresce). Nessun commit. Autore: Claude Opus 5.5,
che aveva già fatto la seconda metà della revisione del gestore (docs/REVISIONE_GESTORE.md).

Il lavoratore sa ora far crescere la tabella sul posto (`--tabella-crescente N`,
docs/TABELLA_CHE_CRESCE.md): un lavoro continuato è identico al lavoro da capo, e la
memoria segue le espansioni fatte, non il budget della catena. Con quella sola opzione e
`--catena 0` il rifatto sparisce sui gradini fino a 18 pezzi, ma a 20–22 pezzi resta al
47–48%, tutto dopo abbandoni di sessioni per memoria; quelle misure usavano il gestore di
prima della revisione, senza `--anticipa si --gestione-sessioni costo`. Qui: prima la
misura delle due cose insieme con le sole opzioni, poi i cambiamenti del gestore che le
misure chiedono, con le loro prove e misure.

## 1. Misura con le sole opzioni

B = configurazione raccomandata da docs/REVISIONE_GESTORE.md (PUNTA_MOTORE 7.3 per `crea`,
catena 4, più `esegui --anticipa si --gestione-sessioni costo --memoria-gb 160`); C = la
stessa con `--catena 0` e `--tabella-crescente 500000` fra le opzioni del lavoratore.
Gestore e lavoratore di `5cdf48c`, compilati nel lavoro (zero avvisi).

### 1.1 Gradini da 14 a 18 pezzi (lavoro 36809)

cpu05, carico all'inizio del lavoro 0,17; prima delle corse 2,4–14 (il valore a un minuto
include la coda della corsa precedente dello stesso lavoro; nessun altro lavoro visto sul
nodo). Ordine B C C B (P14_0W: una coppia, B si ferma al limite di 8 minuti).

| Bersaglio | Corsa | Tempo (s) | Lavori | Espansioni | di cui rifatte | di cui anticipi scartati | CPU lavoratori (s) | Slot liberi | Sessioni max (n / GiB) | Abbandoni | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | B | non chiuso, 483 | 136 | 1,53 G | 16% | 0,20 G | 2 999 | 75% | 7 / 6,5 | 0 | 52 |
| | C | **435** | 144 | 3,28 G | **0** | 2,14 G | 5 654 | 40% | 5 / 5,5 | 0 | 119 |
| P16_0W | B | 241, 248 | 90 | 0,64 G | 24% | 0,16 G | 1 161, 1 168 | 81% | 4–7 / 5,0 | 0 | 32 |
| | C | **176, 171** | 97 | 0,68 G | **0** | 0,32 G | 1 126, 1 118 | 65% | 5–6 / 2,9 | 0 | 66 |
| P16_1B | B | 203, 207 | 109 | 0,54 G | 29% | 0,03 G | 1 000, 986 | 81–82% | 4–5 / 5,0 | 0 | 27–28 |
| | C | **126, 127** | 117 | 0,56 G | **0** | 0,15 G | 944, 944 | 70% | 3–4 / 3,2 | 0 | 38 |
| P18_4W | B | 209, 209 | 174 | 0,69 G | 30% | 0,02 G | 1 306, 1 292 | 72% | 4–6 / 5,0 | 0 | 46 |
| | C | **158, 157** | 175 | 1,01 G | **0** | 0,50 G | 1 810, 1 812 | 51% | 4–5 / 8,6 | 0 | 53–54 |
| P18_0W | B | 143, 145 | 202 | 0,95 G | 18% | 0,23 G | 1 811, 1 809 | 44–45% | 7–9 / 8,7 | 0 | 47–51 |
| | C | **76, 82** | 195 | 0,69–0,70 G | **0** | 0,23–0,25 G | 1 186, 1 203 | 21–22% | 16 / 12,7 | 0 | 46–49 |

Tutti i certificati della radice `VALIDO` in una cartella con la sola chiusura. Lavori
ed espansioni identici fra le ripetizioni (P18_0W C: 1% di differenza, l'anticipo è
fisico).

- **Rifatto: da 16–30% a zero su tutti i gradini**, tempo 1,27–1,88 volte minore,
  P14_0W chiuso in 435 s (mai chiuso prima in 8 minuti).
- **Ma l'anticipo spreca**: con una catena sola fino al tetto, una sessione corre avanti
  di passo in passo senza che la macchina logica l'abbia ancora decisa; quando il nodo
  viene diviso, risolto o lasciato, quel lavoro va perso. Sui gradini gli anticipi
  scartati sono il 22–65% delle espansioni di C (P18_4W: 0,50 G su 1,01 G; per budget,
  nella traccia di P18_4W C1: 103 anticipi scartati contro 33 adottati, quasi tutti fra
  4 e 64 milioni). Le espansioni utili di C (fatte − scartate) sono quelle della misura
  senza anticipo di TABELLA_CHE_CRESCE (P18_4W: 0,51 G contro 0,51 G). Confronto con
  quella misura (altri lavori, stesso nodo): con l'anticipo P18_4W è più lento (157 contro
  145 s), P16_0W leggermente (171–176 contro 164–166), P16_1B uguale. Il picco di memoria
  sale (P14_0W 119 GiB) per le catene anticipate che crescono.

### 1.2 Fronte pieno, 20 e 22 pezzi (lavoro 36814)

cpu05, carico all'inizio 2,52 (coda del lavoro precedente); prima delle corse 2,9–23 (i
nostri 28 lavoratori della corsa prima). 13 minuti per corsa (come REVISIONE_GESTORE 2.1);
P20_0W in ordine B C C B, P22_3B una coppia. Gestore di `5cdf48c` (archivio congelato
`gestore3_insieme_base.tar`).

| Bersaglio | Corsa | Lavori | Espansioni | di cui rifatte | Lavoro utile (fatte − rifatte − anticipi scartati) | CPU (s) | µs/esp. | Slot liberi | Abbandoni | Sessioni max (n / GiB) | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | B1 | 316 | 8,62 G | 15% | 7,35 G | 14 355 | 1,66 | 26% | 0 | 5 / 15,8 | 162 |
| | B2 | 315 | 8,69 G | 15% | 7,42 G | 14 444 | 1,66 | 27% | 0 | 8 / 11,6 | 163 |
| | C1 | 326 | 8,36 G | **0** | 8,30 G | 13 319 | 1,59 | 26% | 0 | 5 / 6,4 | 163 |
| | C2 | 327 | 8,49 G | **0** | 8,43 G | 13 501 | 1,59 | 26% | 0 | 5 / 6,4 | 164 |
| P22_3B | B1 | 366 | 9,98 G | 15% | 8,46 G | 16 254 | 1,63 | 19% | 0 | 6 / 10,4 | 148 |
| | C1 | 382 | 10,3 G | **0** | 10,27 G | 15 344 | 1,49 | 20% | 0 | 6 / 6,2 | 148 |

**Le due cose insieme tolgono il rifatto anche a fronte pieno**: 0% su P20_0W e P22_3B
(contro il 47–48% della tabella che cresce senza la gestione delle sessioni, e il 15%
della gestione senza la tabella che cresce), nessun abbandono per memoria, lavoro utile
+13% (P20_0W) e +21% (P22_3B) nello stesso tempo, CPU per espansione −4/−9%. Il criterio
«rifatto sotto il 10%» è già soddisfatto con le sole opzioni su tutti i bersagli.
Restano due cose, entrambe del gestore: gli slot fermi (26% a 20 pezzi: con l'anticipo
ogni catena aperta riserva la memoria del suo budget finale, qui `budget_max`, cioè 4 GiB
di tabella più il resto, anche se la tabella che cresce ne usa una frazione) e il picco
(163–164 GiB) sopra la soglia di 160, come già in REVISIONE_GESTORE 2.4.

## 2. Cambiamenti del gestore

### 2.1 Catena davvero unica, anche oltre `budget_max` (`crea --catena-unica si`)

**Il problema.** Con `--catena 0` una catena arriva a `budget_max` e lì finisce: il
tentativo al tetto chiede `finale` (nessuna sessione), e se `--dividi utile` allunga il
nodo oltre il tetto (`oltre_il_tetto`) il gestore apre catene nuove di fattore 4
(`tabella_catena`), che ripartono da capo. Con la tabella che cresce quel padre poteva
continuare per sempre.

**Che cosa cambia.** Nuovo campo di CONFIG `catena_unica si` (versione 6, scritto solo
se attivo; `crea --catena-unica si`, che richiede politica pn, continuazione, `--catena
0` e `--tabella-crescente` fra le opzioni del lavoratore). Con il campo:

- ogni lavoro di un nodo ha la stessa identità di tabella, `TABELLA_UNICA` = 2^64−1
  (`--espansioni-tabella`): per il lavoratore con la tabella crescente è solo
  un'identità, la taglia segue le espansioni; lemmi ed eredità sono quelli del primo
  lavoro, come in ogni catena. Ogni tentativo successivo dello stesso nodo e modo continua
  il precedente finché il nodo non viene diviso;
- sotto il tetto i tentativi riferiscono in leggero; **al tetto e oltre** riferiscono in
  pieno (`--resoconto completo`) **e restano sospendibili**: il relatore materializza il
  resoconto (certificati dei figli, dati per la divisione) e il padre resta continuabile.
  Mai `finale`, che chiude il padre;
- la divisione al tetto e oltre si decide come sempre (`oltre_il_tetto`: nodo che
  converge, o con `--dividi utile` meno di due figli aperti) sul resoconto completo; il
  ramo «budget < tabella: vai alla fine della catena», che con un'identità costante
  impedirebbe ogni divisione, non si applica;
- la stessa decisione in tutti i punti che la usavano: `argv_lavoro` e
  `resoconto_pieno` (leggero sotto il tetto, completo dal tetto), `continua_nella_catena`
  (sempre vero: solo una divisione interrompe la catena; quindi la sessione è sempre
  sospendibile in `modo_avvio`), `prossimo_oltre` e `inutile` (una sessione è inutile solo
  se il nodo viene diviso o è deciso), `--anticipa` (anticipa solo sotto il tetto: dal
  tetto in poi la scelta fra divisione e allungamento dipende dal resoconto completo).

**Perché è corretto.** La macchina logica resta la stessa: un `LAVORO` è identificato da
nodo, modo, budget, tentativo, lemmi, tabella ed eredità, e il suo risultato è quello del
lavoro eseguito da capo con le sue opzioni. La proprietà del lavoratore (TABELLA_CHE_CRESCE,
«Equivalenza»: lo stesso stato a ogni numero di espansioni, la pausa che legge soltanto, il
relatore che modifica una copia privata) vale per ogni budget, quindi anche per una
sessione sospesa dopo un resoconto completo e poi continuata oltre il tetto. Le decisioni
dipendono solo dai risultati consumati (decidi_foglia è una funzione dello stato logico).
Sessioni, abbandoni e anticipi restano esecuzione fisica: una sessione persa vuol dire
rieseguire da capo lo stesso lavoro. Il campo nuovo cambia le decisioni rispetto a una
CONFIG senza di esso (altri identificativi): per questo è un campo di CONFIG, non un
cambio silenzioso per chi ha già `--catena 0` con la tabella che cresce.

**Prove** (`manager/tests/test_catena_unica.py`, nella lista predefinita di `run_all.sh`
e nel decimo modo del controllo finale): tutte le proprietà di `test_continuazione`
attraverso il suo `scenario`, su grafi astratti con tetto 1 (ogni tentativo al tetto o
oltre) e 2 (leggero, poi completo al tetto, poi oltre), con `--dividi utile` (catene che
proseguono oltre il tetto) e `sempre` (divisioni al tetto): contro il riferimento con un
processo per lavoro e nessuna sessione (cioè il lavoro da capo), stessi lavori decisi e
stesso certificato con sessioni, `costo`, `--anticipa`, memoria minima, 0 e 1 sessioni,
abbandoni casuali, sessioni che muoiono o rispondono male, un solo processo, e dopo
uccisioni casuali del gestore e dei lavoratori. Più: CONFIG versione 6 e combinazioni
rifiutate, modello di memoria, modo del resoconto e identità della tabella sulla riga di
comando. In locale (scala 0,1): 12 lavori oltre il tetto che continuano il tentativo al
tetto e 6 divisioni dopo un resoconto completo con tetto 1 e `utile`; 13 divisioni al
tetto con `sempre`; 8 e 5 con tetto 2.

**Difetto trovato per strada** (riproduttore `test_worker_report_mode_follows_resoconto_pieno`
in `test_revisione`, fallisce su `5cdf48c`, passa ora): `argv_lavoro` sceglieva il modo
del resoconto con «budget < tabella», non con `resoconto_pieno`; con una catena non
allineata alla crescita l'ultimo tentativo era pieno per il gestore e leggero per il
lavoratore (il rilievo 14 della revisione aveva corretto solo il lato del gestore). Ora
la riga di comando usa la stessa funzione.

### 2.2 Memoria d'ammissione con la tabella che cresce

`Gestore.memoria_lavoro` con `--tabella-crescente N`: taglia iniziale con la regola dei 24
byte su N (multipli di 16 MiB), raddoppi ai conteggi N, 2N, 4N… strettamente minori del
budget (più E = `--max-espansioni-estrazione`, o max(10000, B/10), se il resoconto è
pieno), fino alla taglia più grande della sequenza dentro il tetto; più il «resto» di
prima. Un lavoro sospendibile che riferisce in pieno (relatore con `fork`) conta una
seconda copia della tabella (`COPIA_RELATORE` = 1,0: il caso peggiore, finché le misure
non dicono altro). `memoria_tentativo(lav)` sceglie pieno/copia dalla stessa decisione di
`argv_lavoro`. Con `--anticipa si` la riserva di un lavoro e della sua sessione resta la
memoria della fine della catena (`budget_riservato`; con la catena unica `budget_max`, oltre
il tetto il budget del tentativo), stimata ora con la regola della tabella che cresce; la
copia del relatore si conta solo per il tentativo stesso. (Riservare solo il passo
successivo è stato provato e tolto: 2.4.)

**Ciò che il modello non conta, misurato.** Il picco sopra la soglia (162–164 GiB con 160)
viene da ciò che il modello non conta: gestore, servizio, relatori, verifiche. Sul cluster
non c'è un cgroup di memoria per lavoro (REVISIONE_GESTORE 2.4), quindi la misura del
cgroup non si attiva. Nuovo `memoria.FuoriModello`: ogni 5 s il gestore legge la memoria
anonima proporzionale (Pss_Anon + Pss_Shmem di `smaps_rollup`; le pagine condivise per
copia su scrittura fra servizio e figli contano una volta in tutto) del proprio albero di
processi, toglie i processi che il modello già conta (lavori in corso e anticipati,
sessioni sospese e in chiusura) e aggiunge il resto al modello (`uso_memoria`). Un
relatore è contato due volte (margine di copia del modello e misura): per eccesso.
Decisione fisica, mai logica.

### 2.3 Provato e tolto: anticipo di un passo solo (lavoro 36823)

Con una catena unica fino al tetto l'anticipo corre di passo in passo senza decisioni
logiche (1.1: sui gradini fino al 65% delle espansioni scartate). Ho provato a limitarlo a
un passo oltre la macchina logica (si anticipa solo la sessione di un lavoro già deciso).
Misura su P20_0W e P22_3B, insieme al resto delle modifiche di 2.1–2.2 (D) contro C
(sole opzioni, gestore congelato), 13 minuti, cpu05 (carico all'inizio 2,9, poi i nostri
lavoratori):

| Bersaglio | Corsa | Lavori decisi | Espansioni | Slot liberi | di cui «decisi, non lanciati» | Sessioni max (n / GiB) | Abbandoni | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | C1, C2 | 465 | 8,61 G | 26–27% | 9% | 7–8 / 6,4–10,6 | 0 | 163–166 |
| | D1, D2 | 251–253 | 1,97–2,05 G | **84–85%** | 82% | 35 / 66–68 | 10–13 | 78–80 |
| P22_3B | C1 | 544 | 10,3 G | 20% | 10% | 6 / 6,2 | 0 | 149 |
| | D1 | 244 | 1,85 G | **86%** | 84% | 42 / 60 | 16 | 68 |

Un disastro, e la causa è chiara nella traccia: con un passo solo le sessioni degli
anticipi non ancora decisi restano ferme (35–42 sessioni, 60–68 GiB), ognuna con la
riserva del passo successivo, e l'ammissione blocca i lavori decisi (82–84% degli
slot-secondi «decisi, non lanciati»); la memoria fuori modello misurata era 0,74 GiB, non
la causa. Tolto: l'anticipo resta quello di REVISIONE_GESTORE. Lo spreco sui gradini resta
(costa CPU su core altrimenti fermi e, su P18_4W, 8% di tempo): vedi «Rischi residui».

### 2.4 Provato e tolto: riservare solo il passo successivo (lavoro 36834)

Tolto il limite di 2.3, D resta pessimo (cpu05, carico all'inizio 0,48):

| Bersaglio | Corsa | Lavori decisi | Espansioni | di cui anticipi scartati | Slot liberi («decisi, non lanciati») | Sessioni max (n / GiB) | Abbandoni | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | C1, C2 | 465 | 8,49–8,61 G | 0,06 G | 26% (9%) | 5–7 / 6,4 | 0 | 164 |
| | D1, D2 | 109–110 | 2,23 G | **2,09 G** | 82% (81%) | 29 / 67 | 8–10 | 86 |
| P22_3B | C1 | 544 | 10,3 G | 0,03 G | 20% (10%) | 6 / 6,2 | 0 | 150 |
| | D1 | 114 | 2,19 G | 2,06 G | 82% (81%) | 30 / 62 | 20 | 80 |

Causa: la riserva per il solo passo successivo (2.2, `budget_riservato`) è piccola, quindi
molte catene corrono avanti insieme; le loro tabelle crescono e le sessioni (29–30, 62–67
GiB) occupano la memoria; i lavori decisi non entrano, la sequenza fissa non consuma, la
macchina logica non decide più nulla e gli anticipi non vengono mai adottati (94% delle
espansioni scartate). La riserva della fine della catena di REVISIONE_GESTORE (aprire una
catena solo se la si può portare in fondo) non era una cautela eccessiva ma il meccanismo
che tiene in equilibrio l'anticipo. Ripristinata: con la catena unica la fine della catena
anticipata è `budget_max` (dove l'anticipo si ferma), oltre il tetto il budget del
tentativo; la copia del relatore si conta solo al tentativo stesso, non nella riserva.

### 2.5 Il costo delle sessioni al tetto (lavoro 36845)

Con la riserva della fine della catena ripristinata D migliora ma resta sotto C (cpu05,
carico all'inizio 0,16):

| Bersaglio | Corsa | Lavori decisi | Espansioni | di cui anticipi scartati | Slot liberi («decisi, non lanciati») | Sessioni max (n / GiB) | Abbandoni | Fuori modello (GiB) | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | C1, C2 | 460 | 8,36–8,49 G | 0,06 G | 26% (10%) | 5–8 / 6,4 | 0 | — | 164–165 |
| | D1, D2 | 279 | 5,34–5,55 G | 1,77–1,89 G | 57–60% (51–54%) | 24 / 126 | 15–17 | 12,6–19,0 | 142–145 |
| P22_3B | C1 | 544 | 10,3 G | 0,03 G | 20% (10%) | 8 / 6,2 | 0 | — | 149 |
| | D1 | 82 | 5,36 G | 5,28 G | 59% (57%) | 24 / 125 | 17 | 15,5 | 137 |

Nessun nodo è andato oltre il tetto in 13 minuti (zero eventi `oltre_il_massimo`): la
catena unica qui non poteva guadagnare nulla, e costa due cose. (1) Ogni tentativo al
tetto riferisce in pieno e resta sospeso: 24 sessioni da circa 5 GiB (126 GiB) aspettano
che la macchina logica scelga fra divisione e allungamento, e intanto bloccano
l'ammissione; con C quel tentativo era `finale` e liberava la memoria. (2) I relatori al
tetto (copia su scrittura) erano contati due volte, nel margine del modello e nella misura
«fuori modello» (12,6–19 GiB). Correzioni: una sessione al tetto la cui divisione è già
prevedibile dal suo resoconto completo (con `--dividi utile` almeno due figli aperti e
nessuna convergenza; con `sempre`, nessuna convergenza) viene abbandonata subito
(`al_tetto_si_dividera`; fisico: una previsione sbagliata costa solo un'esecuzione da
capo); i figli dei processi già modellati (i relatori) non entrano più nella misura fuori
modello.

### 2.6 Il tentativo al tetto non si anticipa (lavoro 36847)

Con le correzioni di 2.5 (cpu05, carico all'inizio 0,28) la misura fuori modello scende a
0,74 GiB (era il doppio conteggio dei relatori), ma D resta indietro: P20_0W 5,3–5,4 G
espansioni contro 8,5–8,6 G di C, slot liberi 56% (54% «decisi, non lanciati»), di nuovo
23–24 sessioni per 124–126 GiB; P22_3B 4,2 G contro 10,3 G. La traccia dice quali: gli
anticipi. In C come in D le catene anticipate arrivano fino al tetto (P20_0W: 23 tentativi
anticipati a 256 M espansioni in entrambe), ma in C quel tentativo è `finale` e libera la
memoria finendo, in D riferisce in pieno e resta sospeso con la sua tabella da 4 GiB finché
la macchina logica, che non l'ha ancora nemmeno deciso, sceglie fra divisione e
allungamento. Correzione: con la catena unica l'anticipo si ferma prima del tetto (il
tentativo al tetto si esegue solo quando è deciso).

### 2.7 La catena unica a fronte pieno: risultato negativo (lavoro 36849)

E = C sul gestore della copia (le opzioni di C, nessuna catena unica: modello di memoria
della tabella che cresce, misura fuori modello); D = E più `--catena-unica si`, con tutte
le correzioni di 2.3–2.6. cpu05, carico all'inizio 0,13; prima delle corse 2,4–25 (i
nostri lavoratori della corsa precedente).

| Bersaglio | Corsa | Lavori decisi | Espansioni | di cui anticipi scartati | Rifatte | Slot liberi («decisi, non lanciati») | Sessioni max (n / GiB) | Abbandoni | Oltre il tetto | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | E1, E2 | 455–460 | 8,24–8,36 G | 0,06 G | 0 | 26–27% (10%) | 5–7 / 23–29 | 0 | 1 | 163–165 |
| | D1, D2 | 67 | 3,41 G | 3,35 G | 0 | 73% (72%) | 24 / 131 | 2 | 0 | 146 |
| P22_3B | E1 | 544 | 10,3 G | 0,03 G | 0 | 20% (10%) | 6 / 10,4 | 0 | 7 | 149 |
| | D1 | 70 | 3,39 G | 3,34 G | 0 | 74% (73%) | 24 / 125 | 3 | 0 | 136 |

E riproduce C (stesse espansioni entro il 3%, rifatto zero, stessi slot liberi): il
gestore finale senza catena unica non cambia nulla dove non deve. D peggiora ancora: anche
senza anticipare il tentativo al tetto, 24 sessioni da 5 GiB restano ferme. Sono i
tentativi al tetto decisi, che riferiscono in pieno e si sospendono, e la previsione di
2.5 li tiene (probabilmente perché a questa scala molti nodi al tetto hanno meno di due figli
aperti, che con `--dividi utile` vengono allungati; non l'ho verificato nodo per nodo). Ma il loro allungamento arriva solo
quando la sequenza fissa consuma quel tentativo, e intanto le loro tabelle bloccano
l'ammissione: la macchina logica si ferma (67–70 lavori decisi contro 455–544) e quasi
tutto il lavoro fatto è anticipo scartato. Con C/E quei tentativi sono `finale`: liberano
la memoria subito, e il raro allungamento oltre il tetto (1 e 7 eventi `oltre_il_massimo`
in 13 minuti) riparte da una catena nuova.

La previsione di 2.5 (`al_tetto_si_dividera`) è stata poi **tolta**: non ha cambiato in modo
visibile le misure di D (36845 senza, 36847 e 36849 con), e senza un beneficio misurato non
vale una regola che anticipa a metà la decisione logica.

Nel controllo finale 36857 la prova `catena_unica` a scala piena (tre semi; in locale solo
uno) ha dato due errori di **copertura**, non di correttezza: in due scenari (seme 7 con
tetto 1, seme 31 con tetto 2) nessuna sessione è stata continuata dal vivo nelle varianti
`sessioni` e `un_processo`, mentre lavori decisi e certificato erano identici al
riferimento in tutte le varianti. Non dipende dalla previsione (lo stesso succede senza).
In una corsa di prova (seme 7, tetto 1) la sola continuazione oltre il tetto dello
scenario trova la sua sessione già abbandonata come «inutile» prima che il tentativo
successivo sia deciso; non ho trovato quale delle condizioni di `inutile` la scarti (è il
rischio residuo più concreto della catena unica: lavoro rifatto oltre il tetto, non
correttezza). La prova ora chiede la continuazione dal vivo sull'insieme degli scenari di
ogni configurazione (almeno una), non in ogni scenario; i confronti di lavori e certificato
restano tutti, per ogni scenario e variante.

**Conclusione:** la catena unica oltre il tetto, come chiesta da TABELLA_CHE_CRESCE, a
fronte pieno costa molto più di quanto potrebbe rendere: il guadagno possibile è il lavoro
rifatto dopo un allungamento oltre il tetto, qui zero in 13 minuti (E e C hanno rifatto
zero); il costo è una tabella da 4 GiB per ogni nodo che arriva al tetto finché la
sequenza non lo consuma. Resta nel codice come opzione di CONFIG spenta per difetto
(`--catena-unica no`), provata (`test_catena_unica`), **non raccomandata**; un rimedio
possibile, non fatto: al tetto riferire in pieno *senza* sospendere e, se il nodo verrà
allungato, ripartire dall'archivio ereditato invece che da capo.

## 3. Il codice finale, misurato (lavoro 36855)

E = configurazione raccomandata sul gestore finale (prima dell'unione con `main`, vedi 5).
cpu05, carico all'inizio 0,15; prima delle corse 2–23 (coda delle corse precedenti dello
stesso lavoro: i gradini usano pochi core). Due ripetizioni per bersaglio (P14_0W e
P22_3B una), 13 minuti per 20–22 pezzi, 8 per i gradini.

| Bersaglio | Esito, tempo (s) | Lavori | Espansioni | Rifatte | Anticipi scartati | CPU (s) | Slot liberi (fronte / ammissione / gestore) | Abbandoni | Picco privato / PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | NON_PERDE, 440 | 144 | 3,28 G | 0 | 2,14 G | 5 674 | 40% (37 / 1 / 2) | 0 | 99 / 120 |
| P16_0W | NON_PERDE, 173, 172 | 97 | 0,68 G | 0 | 0,32 G | 1 122, 1 120 | 65% (60 / 0 / 4,5) | 0 | — / 65 |
| P16_1B | NON_PERDE, 127, 126 | 117 | 0,56 G | 0 | 0,15 G | 946, 942 | 70% (58–60 / 0–2 / 8) | 0 | — / 38 |
| P18_4W | NON_PERDE, 159, 159 | 175 | 1,01 G | 0 | 0,50 G | 1 816, 1 809 | 51% (39 / 2 / 9) | 0 | — / 54 |
| P18_0W | NON_PERDE, 80, 80 | 195 | 0,69 G | 0 | 0,23 G | 1 177, 1 181 | 21% (7 / 7,5 / 4) | 0 | — / 47 |
| P20_0W | non chiuso (13 min) | 325 | 8,24 G | 0 | 0,06 G | 13 091, 13 098 | 27% (15 / 10 / 1) | 0 | **150** / 165 |
| P22_3B | non chiuso (13 min) | 381 | 10,1 G | 0 | 0 | 15 150 | 20% (9 / 10 / 1) | 0 | **139** / 149 |

Tutti i certificati `VALIDO`; contatori identici fra le ripetizioni. Rispetto a C (lavori
36809, 36814, sole opzioni sul gestore di partenza): stessi lavori ed espansioni entro il
2% (P22_3B 10,1 contro 10,3 G), stessi tempi. Il gestore finale, senza catena unica, non
cambia l'esecuzione: le sue modifiche sono la catena unica (spenta), la stima della
tabella che cresce e la misura fuori modello, che qui non hanno cambiato le ammissioni in
modo misurabile (fuori modello 0,74 GiB in tutte le corse).

**Memoria.** Il picco della memoria privata (non recuperabile) dell'albero di processi è
150 GiB a 20 pezzi e 139 a 22, sotto la soglia di 160; il PSS (165 e 149) comprende in più
circa 15 GiB di pagine del database condivise in sola lettura fra i 28 lavoratori, cache
di file recuperabile. Il gestore conta solo la memoria anonima, ed è corretto così; se il
limite del lavoro PBS contasse anche quelle pagine, il margine misurato è 25 GiB (165 su
190). Il controllo per singolo lavoro sopra il proprio modello (aggiunto in 2.5) non è mai
scattato in modo visibile: nessun lavoro sopra il modello al campionamento.

## 4. Criteri d'uscita

- **Rifatto sotto il 10% su tutti i bersagli: sì, zero ovunque**, da 14 a 22 pezzi (prima:
  16–33% sui gradini e 15% a fronte pieno con REVISIONE_GESTORE; 45–48% con la sola
  tabella che cresce). Lo dà la combinazione di opzioni già esistenti (tabella che cresce,
  catena 0, anticipo e gestione per costo), non la catena unica.
- **Picco di memoria sotto la soglia con 28 lavoratori:** sì per la memoria privata (150 GiB
  con `--memoria-gb 160`); il PSS supera la soglia di 5 GiB per le pagine condivise del
  database (sopra).
- **Controlli finali sul codice finale:** RETE VERDE … REVISIONE VERDE, più `test_libro`
  (lavoro 36859, vedi 6).

Che cosa resta del lavoro sprecato, dalle tracce: non più lavoro rifatto ma **anticipi
scartati**. Sui gradini, catene anticipate fino al tetto per nodi che la macchina logica
poi divide, risolve o lascia: 22–65% delle espansioni (P14_0W 2,1 G su 3,3 G), su core
altrimenti fermi (slot liberi 40–70%, quasi tutti «fronte»): costano CPU e memoria (P14_0W
picco 120 GiB PSS), non tempo, salvo su P18_4W (159 s contro 145 della tabella che cresce
senza anticipo, TABELLA_CHE_CRESCE). Limitarli a un passo è stato misurato e tolto (2.3).

## 5. Configurazione raccomandata per il pilota

```
dama_gestore crea <stato> --fen <posizione> --obiettivo <X> --politica pn --finestra 168 \
    --continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile \
    --budget <B0> --budget-max <256·B0> \
    --opzioni-lavoratore "--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi 3/2 --lab-pezzi-dn 3/2" ...
dama_gestore esegui <stato> --esecutore servizio --processi 28 --sessioni 400 --istantanea 20000 \
    --memoria-gb 160 --anticipa si --gestione-sessioni costo
```

Senza `--catena-unica` (2.7) e senza `--libro` (spento per difetto). Memoria misurata con 28
lavoratori: picco privato 150 GiB, PSS 165 GiB (P20_0W), in un lavoro da 190 GB.

**I bersagli da 20–22 pezzi non si chiudono ancora** in 13 minuti. Lavoro utile (espansioni
non rifatte e non scartate) all'ora, 28 core, cpu05:

| Bersaglio | PUNTA_MOTORE 7.3 (catena 4, ordine) | REVISIONE_GESTORE (anticipo + costo) | Raccomandata ora |
|---|---:|---:|---:|
| P20_0W | 20,5 G/h (36736: 4,39–4,53 G in 13 min) | 33,8 G/h (36736, 36814: 7,29–7,42 G) | **37,8 G/h** (36855, 36849: 8,18–8,30 G) |
| P22_3B | 24,4 G/h (TABELLA_CHE_CRESCE 36791: 10,27 G in 25 min, catena 4) | 39,0 G/h (36814: 8,46 G) | **46,6 G/h** (36855: 10,1 G) |

Cioè **1,8 volte** il lavoro utile all'ora della configurazione di PUNTA 7.3 a 20 pezzi e
circa 1,9 volte a 22 (la colonna di PUNTA per P22_3B viene da un altro lavoro, 25 minuti:
indicativa). Nessuna chiusura dimostrata: quanto lavoro serva resta ignoto.

## 6. Unione con `main` (libro come guida)

`main` è passato a `c425e9f` (costo per espansione nel lavoratore; libro di aperture come
guida, spento per difetto). Il mio lavoro è stato registrato sul ramo `insieme/catena`
(`6599e6d`) e `main` unito (`9d8af48`). Conflitti in `config.py` e `principale.py`, risolti
tenendo i due comportamenti:

- **Numerazione di CONFIG:** il libro resta la **versione 5** (come in `main`), la catena
  unica diventa la **versione 6**. Un file di versione 6 porta tutti i campi delle versioni
  precedenti, compresa la riga `libro` della 5, che senza libro vale `libro -`; così le due
  cose possono essere accese insieme (prova in `test_catena_unica`: andata e ritorno con
  libro e catena unica, e `libro -` senza libro). I file delle versioni 1–5 si leggono
  come prima.
- `crea`: le due verifiche delle opzioni (libro e catena unica) una dopo l'altra.

**Stessi contatori con il libro spento** (lavoro 36857, dopo i controlli finali, nodo
cpu05): P16_1B e P18_4W con la configurazione raccomandata danno esattamente gli stessi
lavori, espansioni fatte (559 040 067 e 1 005 740 219), rifatte (0) e anticipi scartati
(149 981 603 e 497 659 633) del lavoro 36855 prima dell'unione. Le misure prese prima
dell'unione restano quindi valide per il codice unito.

**Controlli finali sul codice unito** (lavoro 36857, `tools/libro/cluster/libro_03_rete.sh`,
cioè `gestore3_04_finale.sh` più `test_libro`; cpu05, carico all'inizio 0,03): RETE VERDE
(gestore 9 modi su 9, ASan+UBSan 5 su 5, sola ablazione ammessa 16/13/13 e 229/229),
riproduttori tutti al loro posto (compreso quello di questo passaggio, che fallisce su
`5cdf48c`), `test_libro` passato; **REVISIONE ROSSA** per il solo decimo modo: la prova
`catena_unica` a scala piena, errori di copertura descritti in 2.7, corretti nella prova.

**Controlli finali sul codice finale** (lavoro **36859**, `tools/libro/cluster/libro_03_rete.sh`
sul ramo unito con le ultime correzioni, `1790794`; cpu05, carico all'inizio 0,00):
**RETE VERDE** (gestore 9 modi su 9, ASan+UBSan 5 su 5, sola ablazione ammessa 16/20,
13/20, 13/20, 229/229 per m=1 e m=2), 33 riproduttori e prove al loro posto (compreso
`test_worker_report_mode_follows_resoconto_pieno`, che fallisce su `5cdf48c` e passa),
decimo modo verde (con `catena_unica` a scala piena), **REVISIONE VERDE**, `test_libro`
passato.

## Riproduzione

Dalla radice della copia (Git Bash), un lavoro alla volta, `SOL_FULLDB=1 SOL_HOST=cpu05`,
etichetta `gestore4`, cartelle `solver manager core egdb egdb_raw verify ref corpus scripts
docs tools`:

| Script (`manager/bench/cluster/`) | Lavoro | Contenuto |
|---|---|---|
| `gestore3_08_insieme_bassi.sh` | 36809 | B contro C, gradini |
| `gestore3_09_insieme_alti.sh` | 36814 | B contro C, 20–22 pezzi (gestore congelato `gestore3_insieme_base.tar`) |
| `gestore3_10_dopo_alti.sh` | 36823, 36834, 36845, 36847 | C contro D a ogni tentativo di 2.3–2.6 |
| `gestore3_13_ed_alti.sh` | 36849 | E contro D (2.7) |
| `gestore3_14_finale_e.sh` | 36855 | E su tutti i bersagli (3) |
| `gestore3_15_rete_unione.sh` | 36857 | controlli finali dopo l'unione e contatori |
| `tools/libro/cluster/libro_03_rete.sh` (con `tools`) | 36859 | controlli finali sul codice finale |

Tutti chiamano `gestore3_07_insieme.sh` con un gruppo diverso. Prove locali senza database:
`manager/tests/quick_review.sh <onde|leggero|anticipo> catena_unica revisione ...` (WSL,
`nice -n 19`, eseguibili in `~/dama-build/insieme-*`).

## Rischi residui

- Con `--catena-unica si` una sessione oltre il tetto può essere abbandonata come
  «inutile» prima che il tentativo che la continuerebbe sia deciso (2.7): lavoro rifatto,
  non correttezza; causa non trovata. Riguarda solo l'opzione non raccomandata.

- Gli anticipi scartati sui gradini (sopra): CPU e memoria in più, e su P18_4W un 8% di
  tempo; non ho una regola che li limiti senza bloccare il fronte pieno.
- La soglia di memoria protegge la memoria anonima; se il limite del lavoro contasse il PSS
  delle pagine condivise del database, il margine misurato è 25 GiB.
- `--catena-unica si` resta nel codice, provata ma non raccomandata e misurata solo in 13
  minuti a fronte pieno; in corse lunghe gli allungamenti oltre il tetto (1–7 eventi in 13
  minuti con E) ripartono da una catena nuova, e quel lavoro rifatto cresce con la durata.
- Le misure sono di 13 minuti a 20–22 pezzi: il comportamento su ore (sessioni, catene
  oltre il tetto, costo del gestore) non è misurato.
