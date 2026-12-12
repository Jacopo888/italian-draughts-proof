# Laboratorio 2: stime iniziali imparate dai lavori risolti

Registro del 15 novembre 2026, copia `lab2/stime`. Codice cambiato: `solver/src/search.*`,
`solver/src/instance*`, `solver/src/tt.hpp`, poche righe di `solver/src/main.cpp` (solo le
opzioni nuove), `solver/CMakeLists.txt` (un test nuovo); cartella nuova `solver/lab2/`
(strumenti, script di adattamento, modelli); test nuovo `solver/tests/test_lab2.py`; script
dei lavori sul cluster `solver/cluster_jobs/lab2_*.sh`. Misure solo sul cluster, nodo cpu04,
etichetta `lab2`, un lavoro per volta.

Questo documento è scritto mentre il lavoro procede.

## In breve

- **Che cosa è stato costruito.** Un resoconto dei lavori (`--lab2-dump`) che, a fine
  ricerca, scrive per migliaia di posizioni espanse il loro destino (dimostrata, confutata,
  aperta), il lavoro speso sotto di esse e una trentina di caratteristiche calcolate dalle
  bitboard; uno strumento di adattamento fuori dal risolutore (numpy); un modello a interi
  (somme di termini lineari e di tabelle) che il risolutore legge da file
  (`--lab2-modello`, `--lab2-tau`) e applica come fattori ai numeri iniziali del
  laboratorio 1, al posto della regola a mano dei pezzi.
- **Il segnale**: il costo osservato (log2 delle espansioni) delle posizioni chiuse, per le
  dimostrate e per le confutate separatamente, **più** la probabilità di essere dimostrata.
  Senza la probabilità il modello peggiora (sezione 7.1: distorsione da selezione); con la
  probabilità è il primo che batte la regola a mano.
- **Lavori singoli, sulle due scale mai viste** (lavoro 36734, 156 lavori): a 10^8
  espansioni **94 risolti contro 88** della regola a mano (e 84 del laboratorio 1), **6 in
  più e nessuno in meno**, **1,30 volte meno espansioni** sui comuni (1,28 a 10^7); costo
  per espansione +12%, quindi circa 1,16 volte nel tempo. Tutti i 353 certificati `VALIDO`.
- **Dentro il gestore** (lavori 36735, 36737) il risultato è **irregolare**: il bersaglio
  che la regola dei pezzi rallentava torna veloce (P18_0W 154 → 68 s), due bersagli prima
  mai chiusi si chiudono (P16_2B, P16_3W, `PERDE_INDIZIO`), P18_2B 1,6 volte più veloce; ma
  sei bersagli sono più lenti dal 2% al 24%, per il costo per espansione. A 20–22 pezzi
  nessuna delle due configurazioni chiude.
- **Il muro non si sposta di un gradino**: 24 pezzi restano fuori portata per un lavoro da
  10^8; il modello aggiunge circa un lavoro su dodici fra 16 e 22 pezzi. È un fattore 1,2–1,3
  sopra la regola a mano, non un cambio di scala.
- **Raccomandazione**: sui lavori singoli e lunghi il modello è meglio della regola a mano;
  dentro il gestore non è ancora meglio in tempo. Lo raccomando come opzione per i lavori
  lunghi e come base per il passo successivo (costo per espansione, dati raccolti con la
  guida nuova), non ancora come sostituto della regola dei pezzi nella configurazione del
  gestore (sezione 11).
- **Seconda iterazione** (in fondo al documento, «Seconda iterazione»): la configurazione ora
  dichiara il modello (difetto chiuso, provato); sovrapprezzo per espansione dal 7% al 3–5,5%
  a decisioni identiche; lavori singoli 1,13 volte più veloci della regola dei pezzi sui
  comuni a 10^8, più 6 risolti; riadattamenti (dati raccolti con il modello, posizioni aperte
  come censurate) senza guadagno o peggiori; nel gestore, ABBA, media 1,07 ma sei bersagli su
  dieci più lenti: **il modello non sostituisce ancora la regola dei pezzi nel gestore**.

## 1. Il problema in parole semplici

Il risolutore (df-pn) dà a ogni posizione nuova due numeri: quanto «costa» dimostrare che il
lato X non perde (numero di prova) e quanto costa dimostrare il contrario (numero di
confutazione). Fra le mosse possibili prova prima quella che sembra costare meno. Oggi questi
numeri vengono da regole fatte a mano: mobilità e materiale (laboratorio 1) e, da ieri, un
fattore 1,5 per ogni pezzo sopra i 10 (`--lab-pezzi 3/2 --lab-pezzi-dn 3/2`,
PUNTA_MOTORE §5). Il compito di questo laboratorio: sostituire o completare la regola a mano
con una stima **tarata sui dati** dei lavori risolti, e misurare su posizioni mai usate per
tararla quanto sposta il muro dei pezzi.

## 2. Il segnale di addestramento, e perché

**Che cosa serve alla ricerca.** In un nodo dove tocca a X (nodo OR) il df-pn prova per primo
il figlio con il numero di prova più piccolo; dove tocca all'avversario (nodo AND), il figlio
con il numero di confutazione più piccolo. Per scegliere bene l'ordine di alternative
indipendenti la regola giusta è «costo diviso probabilità di successo» (si prova prima ciò che
costa poco **e** riesce spesso). Il numero di prova di un figlio dovrebbe quindi crescere con
il costo di dimostrarlo, e il numero di confutazione con il costo di confutarlo; i numeri
vengono poi sommati (nei nodi AND per la prova, nei nodi OR per la confutazione) e confrontati
con soglie: devono avere una scala coerente fra fratelli e fra profondità.

**Che cosa sanno i lavori finiti.** Alla fine di un lavoro (risolto o no) la tabella del
risolutore contiene centinaia di migliaia di posizioni **espanse** con il loro destino: alcune
dimostrate (X non perde), altre confutate, altre ancora aperte; e per ciascuna il campo
`lavoro`, cioè quante espansioni sono state spese sotto di lei in tutto il lavoro (comprese le
visite ripetute). Questo è il costo vero che la ricerca ha pagato per chiudere quella
posizione, con la guida di oggi.

**Scelta.** Il segnale è il **costo osservato** (`lavoro`) delle posizioni chiuse:

- per le posizioni dimostrate, log2 del costo di dimostrarle → stima del fattore del numero
  di prova;
- per quelle confutate, log2 del costo di confutarle → fattore del numero di confutazione;
- dimostrata sì / no → probabilità di successo (facoltativa nel modello, parametro λ).

Il modello impara la **correzione** rispetto ai numeri del laboratorio 1 (mobilità e
valutazione con le prese forzate): il bersaglio è log2(costo) − log2(numero del laboratorio 1).
Così la regola a mano dei pezzi è un caso particolare del modello (una sola caratteristica,
«pezzi oltre i 10», con peso log2 1,5), e il modello può solo aggiungere informazione.

Scartati: i numeri di prova «veri» dei sottoalberi risolti (servirebbe ricostruire l'albero
minimo di prova da un grafo con trasposizioni, costoso e non disponibile per le confutazioni
«secondo gli indizi»); il solo esito dimostrato/confutato (non dice nulla sul costo, che è
ciò che il df-pn somma); le espansioni del lavoro intero (un dato per lavoro: troppo pochi).

**Due limiti dichiarati.** (1) Il costo osservato dipende dalla guida con cui è stato
raccolto (la regola dei pezzi): il modello impara «quanto costa con la guida di oggi».
(2) Le posizioni ancora aperte a fine lavoro sono dati «censurati» (costo maggiore del lavoro
speso, esito ignoto): non entrano nell'adattamento; questo spinge le stime verso le posizioni
che si chiudono.

**Scala.** Il costo in espansioni e i numeri del df-pn non hanno la stessa unità: un nodo
appena espanso ha come numero la somma (o il minimo) dei numeri dei figli, non le espansioni
che costerà. Il modello dà la forma (quali caratteristiche contano e quanto, in bit di
costo); un solo numero, la **temperatura** τ, porta i bit di costo nella scala dei numeri
(fattore applicato 2^(τ·c)). La regola a mano corrisponde a τ ≈ 0,35 sulla sola pendenza dei
pezzi (1,5 per pezzo contro un costo che cresce di circa 3 volte per pezzo). τ si sceglie
su posizioni di **validazione** (semi diversi da quelli di addestramento e da quelli delle
due scale di prova), mai sulle scale.

## 3. Strumenti costruiti

- `--lab2-dump <file>` (risolutore): alla fine della ricerca, per la radice e per due
  campioni dei nodi espansi rimasti in tabella (uno uniforme di circa G nodi, scelti con un
  hash della posizione; uno con tutti i nodi di lavoro ≥ T, con T la più piccola potenza di
  due che ne tiene al più G, perché i sottoalberi grandi sono rari e un campione uniforme li
  perderebbe), scrive una riga per il nodo e una per ogni figlio: stato a fine lavoro,
  presenza nell'archivio, lavoro, caratteristiche e chiave. Legge soltanto: stessi
  contatori, stessi file, stesso certificato (provato dal test `lab2`, L4). Costo: una
  scansione della tabella e qualche migliaio di generazioni di mosse, dopo la ricerca.
- `--lab2-modello <file>`, `--lab2-tau a/b` (risolutore): i fattori del modello applicati
  ai numeri del laboratorio 1 di ogni posizione nuova (`iniz_lab`, `search.cpp`). Come ogni
  stima iniziale decide solo l'ordine della ricerca: il risultato è sempre una coppia finita
  in [1, MAXF], mai «risolto», mai letto da classificazione, archivio, chiusura o
  estrazione (stesso argomento di LABORATORIO_1 §3); ogni certificato passa dal
  verificatore. Con le opzioni assenti la ricerca è quella di prima.
- `solver/lab2/`: `banco.py` (lavori singoli sul nodo, righe di addestramento, tabelle per
  gradino), `dati.py` (lettura delle righe), `adatta.py` (adattamento e diagnostica, numpy),
  `modello.py` (valutazione esatta a interi di un file di modello, identica al risolutore:
  controllato dal test `lab2`, L3), `README.md` (formato del modello).

## 4. Le caratteristiche

Tutte viste dal lato X (colori scambiati quando X è il Nero), calcolate con poche popcount
sulle bitboard e due conteggi di mosse (`lab2_features`, `instance_dama.cpp`; l'elenco
`enum Lab2Feature` in `instance.hpp`): X al tratto; pezzi, e pezzi in fondo alle prese
forzate; pedine e dame di X e di Y e le loro differenze; somma delle traverse avanzate
dalle pedine di X e di Y e la differenza («tempo»); pedine a una o due traverse dalla
promozione; pedine sulla propria traversa di base (guardia); mosse del lato al tratto e
dell'altro lato sulla stessa posizione; presa disponibile per l'uno e per l'altro; classe
della valutazione del laboratorio 1 (−2..2, già calcolata); pedine bloccate (nessuna mossa
semplice in avanti); pezzi sulle 8 case centrali; pezzi oltre i 10 dopo le prese; pezzi del
lato più numeroso.

Costo a tempo di ricerca: le caratteristiche usano la mobilità e la classe che la
valutazione del laboratorio 1 calcola già; in più un conteggio delle mosse dell'altro lato,
due test di presa e una ventina di popcount (misura del costo per espansione nelle tabelle
della sezione 7).

## 5. I dati (lavoro 36727)

- **Addestramento**: `campiona-gioco` con semi nuovi (333400 + pezzi), 30 posizioni per
  gradino a 12, 14, 16, 18, 20, 22 pezzi, entrambi gli obiettivi: 360 lavori
  (`solver/lab2/addestramento.txt`; le posizioni delle due scale di prova sono escluse per
  costruzione, nessuna coincideva). Un lavoro ciascuno con la guida di PUNTA_MOTORE
  (laboratorio 1 + `--lab-pezzi 3/2 --lab-pezzi-dn 3/2`), 3·10^7 espansioni, tabella 4 GiB,
  database 2–10, righe di addestramento con G = 400. Risolti 235 su 360 (58, 56, 49, 42, 22,
  8 per gradino); 184 certificati, tutti `VALIDO`. Righe riportate: 23 MB compressi.
- Dalle righe: **181 566 posizioni espanse con destino noto** (124 702 dimostrate, 56 864
  confutate), deduplicate per lavoro; 235 325 gruppi di fratelli. Anche i lavori non risolti
  contribuiscono: i loro sottoalberi chiusi sono dati validi.
- **Validazione**: semi 444400 + pezzi, 12 posizioni per gradino a 14–22 pezzi, entrambi gli
  obiettivi, 120 lavori (`solver/lab2/validazione.txt`), 3·10^7 espansioni. Serve solo a
  scegliere fra i modelli; le due scale non sono mai usate per scegliere.

Le due guide di riferimento sulla validazione (lavoro 36727; «risolti» = `NON_PERDE` con
certificato valido + `PERDE_INDIZIO`):

| Gradino | laboratorio 1: risolti | + regola dei pezzi: risolti | espansioni sui comuni, lab. 1 → pezzi (M) |
|---|---:|---:|---|
| 14 | 23 / 24 | 23 / 24 | 25,3 → 19,9 |
| 16 | 21 / 24 | 21 / 24 | 67,0 → 45,6 |
| 18 | 18 / 24 | 19 / 24 | 144,3 → 108,9 |
| 20 | 5 / 24 | 9 / 24 | 22,4 → 90,4 (su insiemi diversi di comuni) |
| 22 | 2 / 24 | 5 / 24 | 12,2 → 63,5 |
| tutti | 69 / 120 | 77 / 120 | media geometrica del rapporto 1,69 a favore dei pezzi |

La regola dei pezzi si conferma su posizioni nuove (8 lavori in più su 120, nessuno in meno).

## 6. Il modello e il primo adattamento

**Forma.** Modello additivo: per ogni tipo di nodo (OR, AND) e per ogni uscita (c_p, c_d,
z) una somma di termini lineari (pezzi, pezzi oltre i 10, somme di avanzamento) e di tabelle
indicizzate da una caratteristica limitata a un intervallo (classe, mobilità, prese,
differenze di materiale, dame, pedine vicine alla promozione, guardia, bloccate, centro,
tempo). È un «modello lineare con tabelle»: a tempo di ricerca sono una ventina di letture e
somme intere. Adattamento: minimi quadrati con una piccola penalità (ridge) per c_p e c_d,
regressione logistica con penalità per z (`adatta.py`). I termini lineari su pezzi e
avanzamento servono a **estrapolare** a 24 pezzi, che nei dati non c'è: una tabella sui
pezzi resterebbe piatta oltre l'ultimo valore visto.

**Qualità dell'adattamento** (un quinto delle radici tenuto fuori dall'adattamento; R² del
log2 del costo, corretto per i numeri del laboratorio 1):

| Nodo, uscita | esempi tenuti fuori | R² modello | R² della sola regola dei pezzi | pendenza del costo per pezzo |
|---|---:|---:|---:|---:|
| AND, c_p | 4 000 | 0,68 | 0,25 | 1,60 bit |
| AND, c_d | 7 760 | 0,38 | 0,17 | 1,21 bit |
| OR, c_p | 15 728 | 0,48 | 0,22 | 1,26 bit |
| OR, c_d | 2 241 | 0,66 | 0,20 | 1,74 bit |

Il modello spiega il costo di una posizione due o tre volte meglio della sola regola dei
pezzi. La pendenza osservata (1,2–1,7 bit per pezzo, cioè un costo che raddoppia o triplica
per ogni pezzo in più) conferma l'ordine di grandezza della scala (dieci volte ogni due
pezzi), e mostra che la regola a mano (0,58 bit per pezzo) ne usa circa un terzo: è il
valore di τ ≈ 0,35 della sezione 2.

**Un indicatore che non funziona: l'ordine dei fratelli visto a posteriori.** Ho provato a
misurare sui dati «quante volte il figlio con il numero più piccolo è uno buono» nei nodi
dove la ricerca ha conosciuto sia un figlio buono sia uno cattivo. È un indicatore
**distorto**: un fratello cattivo è noto solo perché la guida che ha raccolto i dati lo ha
provato (spesso per primo) e ha fallito; quando la guida sceglie bene, i fratelli cattivi
restano inesplorati e non compaiono. Infatti l'indicatore premia ciò che è più lontano dalla
guida di raccolta: laboratorio 1 50%, regola dei pezzi 30%, modello di regressione 17–28%,
e un modello adattato proprio su queste coppie («rango», 1 066 + 730 coppie soltanto) 68–83%.
Non lo uso per scegliere: la scelta si fa con ricerche vere sulla validazione (sezione 7).

## 7. Iterazioni sulla validazione

### 7.1 Primo giro (lavoro 36728): i modelli adattati peggiorano la regola a mano

Sette candidati sui 120 lavori di validazione, 3·10^7 espansioni, contro `p32` (laboratorio 1
+ regola dei pezzi; contatori identici a quelli del lavoro 36727). Modelli adattati su tutte
le 360 radici di addestramento (`solver/lab2/candidati/`): `p1` = solo «pezzi oltre i 10»
(la regola a mano, ma con le pendenze stimate, una per nodo e uscita); `b1` = termini di base
(pezzi, classe, mobilità, prese, materiale, dame); `r1` = tutti i termini; `k1` = `r1` con
c_p dei nodi AND e c_d dei nodi OR adattati sull'ordine dei fratelli (indicatore distorto
della sezione 6).

| Variante | risolti / 120 | in più / in meno di p32 | media geom. del rapporto delle espansioni sui comuni (> 1 = meglio di p32) | µs per espansione (mediana) |
|---|---:|---|---:|---:|
| **p32** (riferimento) | **77** | — | 1,00 | 2,19 |
| p1, τ = 3/8 | 74 | 0 / 3 | 0,98 | 2,68 |
| r1, τ = 1/4 | 71 | 0 / 6 | 0,62 | 2,43 |
| r1, τ = 3/8 | 67 | 0 / 10 | 0,52 | 2,57 |
| r1, τ = 1/2 | 62 | 0 / 15 | 0,34 | 2,66 |
| b1, τ = 3/8 | 68 | 0 / 9 | 0,60 | 2,51 |
| k1, τ = 1/2 | 56 | 0 / 21 | 0,30 | 3,26 |
| k1, τ = 1 | 21 | 0 / 56 | 0,12 | 4,47 |

Nessun certificato rifiutato. Lettura, senza attenuanti:

- **Nessun modello adattato batte la regola a mano; più caratteristiche, peggio.** Il modello
  con i soli pezzi (`p1`) la eguaglia quasi (0,98, tre lavori in meno): è la stessa regola
  con pendenze stimate, e τ = 3/8 la riporta a circa 0,6–0,9 bit per pezzo.
- Il modello «rango», adattato sulle coppie di fratelli, è il peggiore: conferma che
  l'indicatore della sezione 6 premia l'opposto della guida che ha raccolto i dati.
- Il costo per espansione sale del 10–22% (le caratteristiche calcolate per ogni figlio:
  soprattutto il conteggio delle mosse dell'altro lato). Corretto dopo questo giro: il
  risolutore calcola solo i gruppi di caratteristiche che il modello legge
  (`LAB2_NEED_*`).

**Perché il modello ricco peggiora: un'ipotesi verificabile.** Il costo è adattato sulle sole
posizioni **dimostrate**. Ma fra le posizioni dimostrate, quelle in cui X sembra in
svantaggio (classe negativa, materiale sotto) non costano di più delle altre: sono state
dimostrate proprio perché lo svantaggio era apparente. Il modello impara allora a togliere
la penalità che il laboratorio 1 dà alle posizioni che sembrano perse (+32 al numero di
prova) e la ricerca torna a provare per prime mosse che di solito falliscono. È la
distorsione da selezione del segnale «costo dato il successo»: il costo va combinato con la
probabilità di successo (λ = 1, il termine −log2 P della sezione 2), oppure le
caratteristiche che predicono il successo vanno tenute fuori dalla regressione del costo.
Il secondo giro prova entrambe le cose.

### 7.2 Secondo giro (lavoro 36730): con la probabilità di successo il modello supera la regola

Stessi 120 lavori. Candidati nuovi: `r1l` = `r1` con λ = 1 (il numero di prova cresce anche
con −log2 P(dimostrata), quello di confutazione con −log2 P(confutata), P stimata dalla
regressione logistica sugli stessi termini); `c1` = solo caratteristiche «di costo» (pezzi,
mobilità dei due lati, prese, avanzamento, pedine vicine alla promozione, guardia, bloccate,
centro: niente classe né materiale); `c1l` = `c1` con λ = 1; `r1p` = `r1` applicato al solo
numero di prova. (Il risolutore di questo giro calcola solo le caratteristiche che il
modello legge. Il wrapper del lavoro 36730 si è interrotto dal lato locale dopo l'invio; i
file sono stati riportati da un lavoro di recupero di un core, 36732, che li copia
soltanto.)

| Variante | risolti / 120 | in più / in meno di p32 | media geom. rapporto espansioni sui comuni | µs per espansione |
|---|---:|---|---:|---:|
| **p32** | 77 | — | 1,00 | 2,19 |
| p1, τ = 1/4 / 3/8 / 1/2 | 76 / 74 / 72 | 0/1, 0/3, 0/5 | 0,85 / 0,98 / 0,85 | 2,30 / 2,35 / 2,38 |
| c1, τ = 3/8 | 73 | 0 / 4 | 0,81 | 2,51 |
| r1p, τ = 1/4 | 71 | 0 / 6 | 0,56 | 2,46 |
| r1l, τ = 1/4 | 76 | 0 / 1 | 0,99 | 2,43 |
| r1l, τ = 3/8 | 76 | 1 / 2 | 1,09 | 2,65 |
| **c1l, τ = 3/8** | **78** | **1 / 0** | **1,17** | 2,47 |

Per gradino, `c1l` τ = 3/8 contro `p32`: 14 pezzi 23 e 23, 16 pezzi 21 e 21, 18 pezzi 20
e 19, 20 pezzi 9 e 9, 22 pezzi 5 e 5 (rapporto delle espansioni sui comuni a 22 pezzi 1,26).

Lettura:

- **L'ipotesi è confermata.** Lo stesso modello ricco passa da 67 a 76 risolti aggiungendo
  la probabilità (`r1` → `r1l`), e il modello senza le caratteristiche che predicono il
  successo, con la probabilità a parte, è il primo che batte la regola a mano: un lavoro in
  più, nessuno in meno, 1,17 volte meno espansioni sui lavori comuni.
- **Il guadagno è piccolo e va pagato**: il costo per espansione sale del 13% (2,47 contro
  2,19 µs: il conteggio delle mosse dell'altro lato e le caratteristiche geometriche per
  ogni posizione nuova). In tempo, 1,17 / 1,13 ≈ 1,04: quasi pari.
- Il segno conta più della forma: gli stessi termini, con o senza il termine di
  probabilità, separano il peggiore (r1, 0,52) dal migliore (c1l, 1,17).

### 7.3 Terzo giro (lavoro 36733): temperatura, peso della probabilità, caratteristiche leggere

| Variante | risolti / 120 | in più / in meno di p32 | media geom. rapporto | µs per espansione |
|---|---:|---|---:|---:|
| p32 | 77 | — | 1,00 | 2,18 |
| c1l, τ = 1/4 | 77 | 0 / 0 | 1,18 | 2,40 |
| c1l, τ = 3/8 (giro 2) | 78 | 1 / 0 | 1,17 | 2,47 |
| c1l, τ = 1/2 | 69 | 0 / 8 | 0,72 | 2,45 |
| c1l con λ = 2, τ = 3/8 | 76 | 0 / 1 | 1,11 | 2,52 |
| l1l (senza mosse e prese dell'altro lato), λ = 1, τ = 3/8 | 77 | 1 / 1 | 1,14 | 2,42 |
| pz1 (costo: solo pezzi; probabilità: tutti i termini), τ = 3/8 | 75 | 1 / 3 | 1,20 | 2,58 |
| r1l, τ = 1/2 | 68 | 0 / 9 | 0,72 | 2,88 |

- τ fra 1/4 e 3/8 è un altopiano (77–78 risolti, 1,17–1,18); a 1/2 si perdono otto lavori:
  la stessa soglia della regola a mano (×3 per pezzo rovinava, PUNTA_MOTORE §5).
- λ = 1 basta; λ = 2 non aiuta.
- Togliere le mosse dell'altro lato non riduce in modo misurabile il costo per
  espansione (2,42 contro 2,40–2,47): il sovrapprezzo del 10–13% viene dal resto (lettura del
  modello, caratteristiche geometriche, tre uscite per ogni posizione nuova).

**Scelta, con la regola fissata prima di guardare le scale (più risolti sulla validazione,
a parità meno espansioni; nessun lavoro perso rispetto a p32):** `c1l`, τ = 3/8, cioè
`--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8` sopra le opzioni del laboratorio 1
(senza `--lab-pezzi`). È il modello copiato in `solver/lab2/modello.txt` (adattato su tutte
le 360 radici di addestramento).

## 8. Le due scale di prova, lavori singoli (lavoro 36734)

Prima e unica volta in cui il modello vede le scale. Tutti i 156 lavori (84 della scala,
72 della scala tenuta da parte), un lavoratore ciascuno, tabella 4 GiB, database 2–10, 26
processi sul nodo (cpu04, nessun altro lavoro; carico 5–21 = i processi stessi). Tre guide:
`racc` (laboratorio 1), `p32` (+ regola dei pezzi), `modello` (laboratorio 1 +
`--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8`). 936 esecuzioni, 353 certificati,
**tutti `VALIDO`**, nessun errore.

**Risolti** (`NON_PERDE` con certificato valido + `PERDE_INDIZIO`), per gradino; `P` = scala,
`Q` = scala tenuta da parte, 12 lavori per cella:

| Gradino | 10^7: racc | p32 | modello | 10^8: racc | p32 | modello |
|---|---:|---:|---:|---:|---:|---:|
| P 12 | 12 | 12 | 12 | 12 | 12 | 12 |
| P 14 | 10 | 10 | 10 | 10 | 10 | 10 |
| P 16 | 7 | 7 | 7 | 8 | 9 | **11** |
| P 18 | 5 | 5 | **6** | 10 | 11 | **12** |
| P 20 | 1 | 2 | **3** | 3 | 3 | **4** |
| P 22 | 0 | 1 | 1 | 4 | 4 | **5** |
| P 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| Q 14 | 10 | 10 | 10 | 11 | 11 | 11 |
| Q 16 | 7 | 7 | 7 | 9 | 9 | 9 |
| Q 18 | 5 | 5 | 5 | 8 | 9 | 9 |
| Q 20 | 2 | 3 | 3 | 6 | 6 | 6 |
| Q 22 | 1 | 1 | 1 | 3 | 4 | **5** |
| Q 24 | 0 | 0 | 0 | 0 | 0 | 0 |
| **tutti (156)** | 60 | 63 | **65** | 84 | 88 | **94** |

**Contro p32** (la regola a mano), sui lavori risolti da entrambi:

| Budget | in più / in meno | espansioni sui comuni, p32 → modello | media geom. del rapporto (comuni ≥ 10^6 espansioni) | µs per espansione (mediana), p32 → modello |
|---|---|---|---:|---|
| 10^7 | 2 / 0 | 84,0 → 67,8 M | 1,28 (22 lavori) | 2,81 → 2,97 |
| 10^8 | **6 / 0** | 1 010 → 788 M | **1,30** (47 lavori) | 1,98 → 2,21 |

Per gradino a 10^8 (media geometrica del rapporto delle espansioni sui comuni, modello
contro p32): P14 1,17, P16 1,22, P18 1,27, P20 1,25, P22 1,09; Q14 2,68, Q16 1,33, Q18 1,33,
Q20 1,24, Q22 1,47. Il laboratorio 1 da solo (`racc`) contro p32: 0,63 e 4 lavori in meno,
come in PUNTA_MOTORE.

Lettura:

- **Il modello imparato batte la regola a mano su entrambe le scale mai viste**: sei
  lavori in più a 10^8 (P16 ×2, P18, P20, P22, Q22), nessuno in meno, e 1,3 volte meno
  espansioni sui lavori comuni, in modo uniforme da 14 a 22 pezzi. È coerente con la
  validazione (1,17), un po' meglio.
- **Il prezzo**: il costo per espansione sale dell'11–12% (2,21 contro 1,98 µs a 10^8). In
  tempo il guadagno sui comuni è quindi circa 1,3 / 1,12 ≈ 1,16 volte; i sei lavori in più
  restano.
- **Dispersione**: a 10^8, sui 47 comuni, il rapporto va da 0,78 (il modello più lento, un
  lavoro) a 3,0; nessun lavoro costa al modello più di 1,5 volte p32. Per esito: sulle
  dimostrazioni (`NON_PERDE`, 35 lavori) 1,22; sulle confutazioni secondo gli indizi
  (`PERDE_INDIZIO`, 12) 1,58. Lo stesso squilibrio c'è sulla validazione (1,07 e 1,50): il
  modello aiuta soprattutto a riconoscere presto le posizioni perse per X, grazie al termine
  di probabilità. Dei sei lavori in più, tre si chiudono vicino al budget (97–99 milioni di
  espansioni): P16_1B, P18_4W, Q22_4W; gli altri tre con margine (P16_3W 81, P20_2B 59, P22_2B
  76 milioni).
- **Il muro non si sposta di un gradino**: a 24 pezzi nessuna guida risolve un lavoro in
  10^8 espansioni; fra 18 e 22 pezzi il modello aggiunge circa un lavoro su dodici per
  gradino. È un fattore, non un cambio di scala: lo stesso ordine di grandezza della regola
  a mano rispetto al laboratorio 1.

## 9. Dentro il gestore

Configurazione raccomandata di PUNTA_MOTORE §7.3 (`finale`: politica pn, finestra 168,
continuazione, catene di fattore 4, resoconto leggero, `--perdite indizio`, `--dividi utile`,
budget massimo 256 B0, `--memoria-gb 160`, servizio, 28 processi, lavoratori con
`--lab-pezzi 3/2 --lab-pezzi-dn 3/2`) contro la stessa con il modello al posto della regola
dei pezzi (`modello`: `--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8`). Per ogni
bersaglio prima `finale`, poi `modello`; tempo limite quello delle liste del gestore.
Script `solver/cluster_jobs/lab2_04_gestore.sh`.

### 9.1 I bersagli da 16 a 22 pezzi che si chiudono in minuti (lavoro 36735)

Nodo cpu04 senza altri lavori (carico all'inizio 3,0: la coda del lavoro precedente, finito
un minuto prima; poi 1–9, i processi delle corse stesse).

| Bersaglio (limite) | finale: tempo (s) | modello: tempo (s) | rapporto | finale: lavori, espansioni, CPU (s), µs/esp. | modello: lavori, espansioni, CPU (s), µs/esp. |
|---|---:|---:|---:|---|---|
| **P18_0W** (180) | 154 | **68** | **2,26** | 204, 778 M, 1 482, 1,91 | 188, 501 M, 1 041, 2,08 |
| P18_2B (240) | 173 | 107 | 1,62 | 36, 111 M, 216, 1,94 | 29, 60 M, 135, 2,25 |
| **P16_2B** (180) | non chiuso | **177, `PERDE_INDIZIO`** | > 1,0 | 39, 111 M, 183 | 41, 106 M, 200 |
| **P16_3W** (180) | non chiuso | **172, `PERDE_INDIZIO`** | > 1,0 | 75, 234 M, 404 | 67, 165 M, 326 |
| P16_0W (480) | 239 | 245 | 0,98 | 90, 481 M, 849, 1,77 | 87, 457 M, 912, 2,00 |
| P16_1B (480) | 211 | 241 | 0,88 | 109, 508 M, 911, 1,79 | 108, 505 M, 1 052, 2,08 |
| P18_4W (480) | 209 | 237 | 0,88 | 174, 664 M, 1 268, 1,91 | 159, 679 M, 1 376, 2,03 |
| P18_5W (240) | 102 | 114 | 0,89 | 254, 688 M, 1 397, 2,03 | 241, 620 M, 1 344, 2,17 |
| P22_0B (240) | 92 | 114 | 0,81 | 125, 345 M, 703, 2,04 | 120, 327 M, 726, 2,22 |
| P22_2W (240) | 53 | 70 | 0,76 | 119, 314 M, 612, 1,95 | 117, 311 M, 686, 2,21 |

(Dopo il lavoro 36734 la valutazione del modello è stata riscritta in una sola passata
sulle caratteristiche per le tre uscite, `Lab2Model::fuse`: stessi interi, quindi stesse
decisioni — il test `lab2`, L3, confronta i fattori con la valutazione indipendente di
`modello.py` — ma un po' meno lavoro; le corse del gestore e la rete usano questa versione.)

Tutti i certificati `VALIDO` (verificatore non modificato, cartella con la sola chiusura).
I tempi di `finale` ripetono quelli di PUNTA_MOTORE §7.1 entro il 6% (P18_0W 145 → 154,
P16_0W 242 → 239, P16_1B 209 → 211, P18_4W 212 → 209, P18_5W 102, P22_0B 88 → 92,
P22_2W 52 → 53): è la dispersione da una corsa all'altra.

Lettura:

- **Il bersaglio che la regola dei pezzi rallentava torna veloce**: P18_0W da 154 a 68
  secondi (prima della regola dei pezzi: 74). I due bersagli che nessuna configurazione
  chiudeva in tre minuti (P16_2B, P16_3W: posizioni perse per l'obiettivo) ora si chiudono,
  di poco, con `PERDE_INDIZIO`. P18_2B 1,6 volte più veloce.
- **Sugli altri sei è più lento dal 2% al 24%**, pur facendo in genere meno espansioni
  (P18_5W −10%, P22_0B −5%, P16_0W −5%): la differenza è il **costo per espansione**, più
  alto del 7–16% (µs di CPU per espansione 2,00–2,22 contro 1,77–2,04). Dentro il gestore i
  lavori sono corti e il guadagno di espansioni del modello (1,3 sui lavori singoli lunghi)
  qui è piccolo, quindi il sovrapprezzo pesa.
- Media geometrica dei tempi sugli otto che entrambe chiudono: 1,05 a favore del modello;
  più i due chiusi solo dal modello. Come la regola dei pezzi (PUNTA §7.2), il risultato
  dentro il gestore è **irregolare**: cambia quali bersagli vanno meglio, non tutti.

### 9.2 I bersagli da 20 e 22 pezzi che non si chiudono (lavoro 36737)

Nodo cpu04 senza altri lavori (carico all'inizio 0,7; durante le corse 21–25 = i 28
lavoratori).

| Bersaglio (limite) | Corsa | Esito | Lavori | Espansioni | di cui rifatte | CPU lavoratori (s) | µs/esp. | Slot liberi | Abbandoni per memoria | Picco PSS (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| P20_0W (20 min) | finale | non chiuso | 322 | 14,3 miliardi | 46% | 25 233 | 1,77 | 13% | 74 | 156 |
| | modello | non chiuso | 314 | 12,7 miliardi | 50% | 25 007 | 1,96 | 12% | 69 | 158 |
| P22_3B (25 min) | finale | non chiuso | 384 | 18,2 miliardi | 46% | 31 203 | 1,72 | 12% | 95 | 142 |
| | modello | non chiuso | 382 | 16,6 miliardi | 48% | 31 670 | 1,90 | 12% | 94 | 147 |

**Nessuna delle due configurazioni chiude questi bersagli**, come in PUNTA §6.2. Con il
modello, nello stesso tempo, si fanno il 9–11% di espansioni in meno (il costo per
espansione); memoria e lavoro rifatto (46–50%) sono gli stessi. Da queste corse non si può
dire se il modello sia più vicino alla chiusura: il gestore non dà una misura di «quanto
manca».

## 10. Rete dei test e determinismo

Lavoro **36739** (cpu04), `solver/cluster_jobs/punta_03_rete.sh` sul codice finale:
**`RETE VERDE`**.

- Compilazione `-Wall -Wextra` senza avvisi (risolutore, verificatore, `egdb_tool`); in
  locale compilano senza avvisi anche le due disposizioni sperimentali della tabella
  (`SOLVER_TT_COMPATTA`, `SOLVER_TT_RIGHE`), per `TT::for_each_entry`.
- Suite del risolutore: 17 test su 18; fallisce solo `ablazione_A`, come ammesso, con gli
  strati k = 5 PERDE a 16/20, 13/20, 13/20 (e 16/20 per m = 2 B) e 229/229 risolti con m = 1
  e m = 2. **`contatori_benchmark` e `raccomandate` passano**: con le opzioni nuove spente la
  ricerca è quella di prima.
- Test nuovo **`lab2`: passato** (modelli malformati rifiutati; tre esecuzioni identiche
  per ogni lavoro con il modello, senza e con il database 2–8; fattori applicati uguali alla
  valutazione indipendente di `modello.py` per τ = 1 e 3/8; con il solo resoconto di
  addestramento contatori, `figli.txt` e certificato identici; certificati `VALIDO`).
- Suite del gestore: 9 modi su 9 senza fallimenti.
- ASan+UBSan: 5 test su 5.

Determinismo: oltre al test `lab2`, le corse sono ripetibili per costruzione (aritmetica
intera, nessuna fonte di casualità); i contatori di `p32` del lavoro 36727 sono stati
ritrovati identici nei lavori 36728, 36730 e 36733 (stessi risolti, stesse espansioni sui
comuni, 328,3 M).

Certificati delle misure: 184 + 107 (36727), 1 242 nei tre giri di validazione (369, 496, 377), 353 sulle
scale (36734), quelli delle corse del gestore: **tutti `VALIDO`** per il verificatore non
modificato, nessuna esecuzione con errore.

## 11. Raccomandazione

- **Lavori singoli lunghi** (lavoratore isolato, budget ≥ 10^7): `--lab-mobilita entrambi
  --lab-valutazione quiete --lab-val-a 32 --lab-val-b 4 --epsilon 1/4 --lab2-modello
  solver/lab2/modello.txt --lab2-tau 3/8` (senza `--lab-pezzi`). Su due scale mai viste:
  più risolti, nessuno perso, 1,3 volte meno espansioni, circa 1,16 volte nel tempo.
- **Dentro il gestore**: per ora **resta la configurazione di PUNTA_MOTORE §7.3** (regola
  dei pezzi). Il modello non vi perde bersagli, ne chiude due in più e risolve il caso
  P18_0W, ma è più lento su sei bersagli su dieci: in tempo vale circa 1,05 in media
  geometrica, cioè non è una scelta solida. Chi vuole provare il modello nel gestore cambia
  solo `--opzioni-lavoratore` (stesse opzioni del punto precedente, con il percorso assoluto
  del file del modello).
- La regola dei pezzi resta la scelta più prevedibile nel gestore; il modello è la base su
  cui lavorare (sezione 12).

## 12. Che cosa servirebbe per andare oltre

1. **Abbassare il costo per espansione del modello** (oggi +7–16%). È ciò che separa il
   guadagno in espansioni (1,2–1,3) da un guadagno in tempo anche nel gestore. Le
   caratteristiche usano un conteggio di mosse dell'altro lato e cicli sulle pedine per ogni
   posizione nuova; una versione con caratteristiche incrementali (aggiornate dal padre al
   figlio, come l'hash) o tabelle indicizzate da maschere di case costerebbe poco. Criterio
   di uscita: costo per espansione entro il 3% della regola dei pezzi, stesse decisioni.
2. **Raccogliere i dati con la guida nuova e riadattare** (un secondo giro di
   addestramento). Il costo osservato dipende dalla guida che lo ha prodotto; i dati di oggi
   vengono dalla regola dei pezzi. Ripetere il ciclo dati → modello → dati è il modo
   normale di togliere questa dipendenza; qui non c'è stato il tempo macchina per farlo e
   misurarlo.
3. **Usare anche le posizioni aperte** (i dati censurati: costo > lavoro speso, esito
   ignoto), con una verosimiglianza censurata invece di scartarle: oggi il modello impara
   solo dalle posizioni che si chiudono, quindi sottostima le difficili.
4. **Più dati sui gradini alti** (20–24 pezzi, budget 10^8): i termini lineari estrapolano
   oltre i 22 pezzi senza dati che lo confermino.
5. Il limite vero resta quello di PUNTA_MOTORE §9: lavoro rifatto (46–50% a 20–22 pezzi,
   sezione 9.2), core fermi sui bersagli stretti, finali non coperti dal database. Nessuna
   stima iniziale da sola sposta il muro di un gradino; questa ne vale una frazione.

## Rischi residui

1. **Dentro il gestore il modello è irregolare** come la regola dei pezzi, con il segno
   opposto su bersagli diversi (sezione 9.1).
2. **Il modello è adattato su posizioni di 12–22 pezzi**: a 24 pezzi e oltre lavora per
   estrapolazione lineare (non verificato: nessuna guida risolve lavori a 24 pezzi).
3. **I dati vengono dalla regola dei pezzi**: il modello impara il costo con quella guida.
4. **`configurazione.txt` non dichiara il modello** (le righe di quel file sono scritte da
   `solver/src/output.cpp`, fuori dal mio perimetro): la riga di comando registrata lo
   contiene, ma la firma che il servizio usa per decidere se un lavoro può continuarne un
   altro (`continuation_signature`, che esclude la riga di comando) non vede
   `--lab2-modello` e `--lab2-tau`. Se nella stessa corsa del gestore si cambiassero modello
   o temperatura fra un tentativo e la sua continuazione, il servizio non se ne
   accorgerebbe. Nelle corse normali le opzioni dei lavoratori sono fisse; la correzione è
   di tre righe in `config_text` (dichiarare impronta del file del modello e τ quando
   l'opzione è usata), da fare da chi possiede quel file.
5. Le misure di tempo sono di 26–28 processi su un nodo: il costo per espansione è
   indicativo (dispersione fra corse 2–10%, PUNTA §7.1).

## Registro dei lavori sul cluster

Tutti con `scripts/cluster/sol_job.sh`, etichetta `lab2`, `SOL_FULLDB=1 SOL_HOST=cpu04`
(tranne il recupero, un core). File riportati in `_cluster/lab2/<numero>/`.

| Numero | Script | Che cosa | Tempi usati? |
|---|---|---|---|
| 36727 | `lab2_01_dati.sh` | binari; 360 lavori di addestramento con righe; validazione con `racc` e `p32` | no (conteggi) |
| 36728 | `lab2_02_validazione.sh` | primo giro: p1, r1, b1, k1 | costo per espansione indicativo |
| 36730 | `lab2_02_validazione.sh` | secondo giro: p1, c1, c1l, r1l, r1p (riportato da 36732) | come sopra |
| 36732 | `lab2_00_recupera.sh` | copia i file di 36730 (il wrapper locale di 36730 si era interrotto dopo l'invio) | no |
| 36733 | `lab2_02_validazione.sh` | terzo giro: τ, λ, caratteristiche leggere | come sopra |
| 36734 | `lab2_03_scala.sh` | le due scale a 10^7 e 10^8, racc / p32 / modello | come sopra |
| 36735 | `lab2_04_gestore.sh` (GIRO=1) | gestore, dieci bersagli 16–22 pezzi | sì (nodo senza altri lavori) |
| 36737 | `lab2_04_gestore.sh` (GIRO=2) | gestore, P20_0W e P22_3B | sì |
| 36739 | `punta_03_rete.sh` | rete dei test sul codice finale | no |

## Provato e scartato

| Che cosa | Misura | Esito |
|---|---|---|
| Costo adattato sulle sole posizioni dimostrate, con classe e materiale fra le caratteristiche (`r1`, `b1`) | 7.1, lavoro 36728: 67–71 risolti contro 77, rapporto 0,52–0,62 | negativo: toglie la penalità alle posizioni che sembrano perse (distorsione da selezione) |
| Ordine dei fratelli come segnale («rango», `k1`) | 6 e 7.1: indicatore distorto; 21–56 risolti | negativo, lasciato in `adatta.py --rango` solo come strumento |
| Il modello sul solo numero di prova (`r1p`) | 7.2: 71 | negativo |
| Solo i pezzi con pendenze stimate (`p1`) | 7.1, 7.2: 72–76, rapporto 0,85–0,98 | pari o peggio della regola a mano: la regola a mano è già ben tarata |
| Peso doppio della probabilità (λ = 2) | 7.3: 76, 1,11 | non meglio di λ = 1 |
| Temperatura τ = 1/2 | 7.3: 68–69 | negativo (spinta troppo forte, come ×3 per pezzo) |
| Caratteristiche senza le mosse dell'altro lato (`l1l`) | 7.3: 77, 1,14, costo per espansione invariato | non serve: non è quello il costo |

## Opzioni introdotte

| Opzione | Che cosa | Predefinita |
|---|---|---|
| `--lab2-modello <file>` | fattori del modello sui numeri iniziali del laboratorio 1 (richiede `--lab-mobilita entrambi --lab-valutazione quiete`) | spenta |
| `--lab2-tau a/b` | temperatura dei fattori | 1/1 |
| `--lab2-dump <file>`, `--lab2-dump-gruppi G` | righe di addestramento a fine ricerca (non cambia la ricerca) | spenta, G = 2000 |

Con tutte spente la ricerca è quella di prima (test `lab2` L4; `contatori_benchmark` e
`raccomandate` nella rete, sezione 10).

## Come riprodurre

Dalla radice della copia di lavoro, con Git Bash, un lavoro per volta:

```sh
W="scripts/cluster/sol_job.sh"; D="solver manager core egdb egdb_raw verify ref corpus scripts docs"
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 60 190 solver/cluster_jobs/lab2_01_dati.sh $D          # dati, validazione di riferimento
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 75 190 solver/cluster_jobs/lab2_02_validazione.sh $D   # candidati (variabile LAB2_VARIANTI)
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 115 190 solver/cluster_jobs/lab2_03_scala.sh $D        # le due scale, 10^7 e 10^8
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 120 190 solver/cluster_jobs/lab2_04_gestore.sh $D      # gestore (GIRO=1, poi GIRO=2)
SOL_FULLDB=1 SOL_HOST=cpu04 $W lab2 28 120 190 solver/cluster_jobs/punta_03_rete.sh $D        # rete dei test
```

Adattamento in locale (WSL, numpy), dal pacco riportato dal primo lavoro:

```sh
python3 -I -B solver/lab2/adatta.py _cluster/lab2/36727/righe/p32.pacco.gz --termini costo --lambda 1 \
    --tutti --modello solver/lab2/modello.txt          # il modello raccomandato (= candidati/c1l.txt)
python3 -I -B solver/lab2/adatta.py _cluster/lab2/36727/righe/p32.pacco.gz --termini ricchi --valuta   # diagnostica
python3 -I -B solver/lab2/banco.py --riassunto _cluster/lab2/36734/scale_100000000.json --riferimento p32 --insieme
```

## File cambiati

| File | Che cosa |
|---|---|
| `solver/src/instance.hpp`, `instance_dama.cpp` | `enum Lab2Feature`, `Lab2Features`, `lab2_features` (caratteristiche viste da X, gruppi calcolati solo se il modello li legge) |
| `solver/src/search.hpp`, `search.cpp` | `Lab2Model` (lettura, termini fusi, fattori), `lab2_scale`, `lab2_tau`, `Config::lab2`, fattori in `iniz_lab`, `Session::lab2_dump` (righe di addestramento, chiamato alla fine di `solve`) |
| `solver/src/tt.hpp` | `TT::for_each_entry` (lettura di tutte le voci, per le righe) |
| `solver/src/main.cpp` | le quattro opzioni `--lab2-*` (solo lettura delle opzioni) |
| `solver/CMakeLists.txt`, `solver/tests/test_lab2.py` | test nuovo `lab2` |
| `solver/lab2/` | `README.md`, `dati.py`, `modello.py`, `adatta.py`, `banco.py`, `modello.txt`, `candidati/`, `addestramento.txt`, `validazione.txt` |
| `solver/cluster_jobs/lab2_*.sh` | i lavori sul cluster |
| `docs/LABORATORIO_2_STIME_IMPARATE.md` | questo documento |

Le due scale di prova (`solver/tests/scala_posizioni.txt`, `scala_tenuta_da_parte.txt`) non
sono state toccate. `_cluster/lab2/` contiene i file riportati dai lavori.

---

# Seconda iterazione

Registro del 15 novembre 2026, stessa copia, sopra il commit `c013902` (prima iterazione,
fusa nel ramo principale; rete rieseguita dal coordinatore, lavoro 36740, verde). Obiettivo:
trasformare il guadagno di espansioni (1,30) in un guadagno di tempo dentro il gestore, e
risolvere di più a 20–24 pezzi. Stesse regole: cluster solo con il wrapper, etichetta
`lab2`, nodo cpu04, un lavoro per volta; le due scale restano insiemi di prova.

## S1. La configurazione dichiara il modello (difetto chiuso)

**Il difetto** (Rischi residui, punto 4): `configurazione.txt` non conteneva `--lab2-modello`
né `--lab2-tau`, quindi la firma con cui il servizio decide se un tentativo può continuarne
un altro non li vedeva.

**Correzione** (autorizzata, tre righe in `config_text`, `solver/src/output.cpp`): quando il
modello è usato, `configurazione.txt` ha la riga

```
lab2_modello <sha256 del contenuto del file> tau <a>/<b>
```

Il modello è identificato dal **contenuto** (l'impronta calcolata quando il file viene letto),
non dal percorso: lo stesso file copiato altrove dà la stessa riga, un file cambiato allo
stesso percorso no. Senza modello la riga non c'è (file di prima invariati). `--lab-pezzi` e
`--lab-pezzi-dn` erano già dichiarati (`lab_pezzi 3/2 soglia 10`, `lab_pezzi_dn ...`): nessuna
correzione necessaria, ma ora sono provati.

**Prova** (test `lab2`, nuovo punto L5): un `servizio` con una `sessione` sospesa riceve una
`continua`; accettata se le opzioni sono le stesse, rifiutata con `configurazione_diversa`
se cambia solo il contenuto del file del modello (stesso percorso, un termine in più), solo
τ, se il modello manca, se cambia `--lab-pezzi` o `--lab-pezzi-dn`. Sei casi su sei giusti
in locale.

## S2. Il costo per espansione del modello

**Misura** (`solver/cluster_jobs/lab2_06_costo.sh`): 24 lavori di validazione a 18–22 pezzi,
2·10^7 espansioni, p32 e modello sullo stesso binario, due ripetizioni, 24 processi uno per
core fisico, nodo senza altri lavori; rapporto dei µs di CPU per espansione modello / p32
**sulla stessa posizione** (media geometrica), e un binario con i temporizzatori di sezione
(`SOLVER_PROFILE`).

**Dove andava il tempo** (lavoro 36742, codice della prima iterazione): sezione `iniz` 478 ns
per espansione con il modello contro 124 con la regola dei pezzi; rapporto per lavoro **1,070**
(due ripetizioni: 1,070 e 1,070; da 0,89 a 1,21). Il resto dei 2,5–2,7 µs per espansione è
uguale (le differenze in `figli`, `quiete`, `hash_prefetch` vengono dall'albero diverso).
Il calcolo delle caratteristiche costava più dei fattori: per ogni posizione nuova un
conteggio completo delle mosse dell'altro lato (`count_successors`), due test di presa di
cui uno già fatto dalla valutazione, cicli per traversa e una funzione geometrica rifatta
per ogni pedina.

**Interventi, a risultati identici bit per bit:**

- la presa del lato al tratto è quella che la valutazione del laboratorio 1 ha appena
  calcolato sulla stessa posizione (ricordata nell'istanza, con la chiave);
- le mosse dell'altro lato, quando non ha prese, si contano dalle bitboard (caselle libere
  davanti alle pedine, intorno alle dame: in dama italiana la dama muove di una casella; ogni
  mossa tranquilla dà una posizione diversa, quindi è esattamente `count_successors`); con
  una presa si usa il generatore come prima;
- avanzamento con tre popcount su maschere precalcolate, pedine bloccate con una tabella;
- i termini del modello sommati in una passata sola per le tre uscite (già nella versione
  misurata dalle corse del gestore della prima iterazione).

**Controlli di identità:** (1) ogni riga del resoconto di addestramento ricalcola i due
valori veloci con il generatore e si ferma con un errore se differiscono (`LAB2_NEED_VERIFICA`);
(2) `solver/lab2/identico.py` esegue gli stessi lavori con il binario del commit `c013902` e
con quello nuovo e confronta riga di esito, contatori, `figli.txt`, certificato e ogni byte
delle righe di addestramento: 16 lavori su 16 identici, 34 875 righe (in locale, senza
database); (3) il test `lab2` (L2, L3).

**Risultato** (lavoro 36744): sezione `iniz` da 478 a 387 ns per espansione; rapporto per
lavoro **1,031 e 1,030** nelle due ripetizioni (da 0,86 a 1,17), contro 1,070 prima. Il
sovrapprezzo del modello è sceso dal 7% al 3% nella misura per posizione (la misura «+12%»
della prima iterazione confrontava alberi diversi, mediane su lavori diversi).

## S3. Dati raccolti con la guida del modello, e posizioni aperte come dati censurati

**Dati 2** (lavoro 36746, `lab2_07_dati2.sh`; nodo cpu04, carico all'inizio 1,3, coda del
lavoro precedente). Guida: il modello della prima iterazione (`m1` = `modello.txt`, τ = 3/8)
invece della regola dei pezzi. Lavori: i 240 di addestramento a 12–18 pezzi (3·10^7
espansioni), **posizioni nuove a 20 e 22 pezzi** (semi 555400 + pezzi, 40 per gradino,
entrambi gli obiettivi, 10^8), **6 posizioni nuove a 24 pezzi a 10^9** (entrambi gli
obiettivi). 412 lavori, 226 certificati, tutti `VALIDO`.

| Gradino | lavori | risolti | NON_PERDE | PERDE_INDIZIO |
|---|---:|---:|---:|---:|
| 12 | 60 | 59 | 47 | 12 |
| 14 | 60 | 56 | 43 | 13 |
| 16 | 60 | 51 | 42 | 9 |
| 18 | 60 | 44 | 34 | 10 |
| 20 (10^8) | 80 | 52 | 40 | 12 |
| 22 (10^8) | 80 | 23 | 20 | 3 |
| 24 (10^9) | 12 | **0** | 0 | 0 |

A 24 pezzi **nessun lavoro si chiude nemmeno con 10^9 espansioni**: nove esauriscono il
budget (1 100–1 500 secondi), tre si fermano prima perché l'archivio da 2 GiB si riempie
(`archivio_pieno`, dopo 1,7–2,4·10^8 espansioni). Le loro righe (sottoalberi chiusi dentro
lavori aperti) entrano comunque nei dati.

**Posizioni aperte come dati censurati** (`adatta.py --censurati K`). Nella prima
iterazione si usavano solo le posizioni chiuse (181 566); quelle ancora aperte a fine lavoro
erano scartate (631 152 nei soli dati della prima iterazione: tre volte e mezzo di più). Una
posizione aperta dice due cose: il suo costo è **maggiore** del lavoro già speso, e non si sa
se sarà dimostrata o confutata. L'adattamento ora fa K giri di EM: ogni posizione aperta è
divisa fra «sarà dimostrata» e «sarà confutata» in proporzione a P·S_p(lavoro) e
(1 − P)·S_d(lavoro) (S = probabilità che il costo superi il lavoro, con log2 del costo
normale attorno alla previsione del modello), ed entra in ciascuna regressione del costo con
il valore atteso del log2 del costo oltre il lavoro speso, pesata dalla sua quota; nella
regressione logistica con la quota come etichetta. Senza aperti (K = 0) l'adattamento
riproduce il modello della prima iterazione (a meno di un'unità su 256 in tre pesi: la
deduplicazione delle righe ora è fatta su tutte le posizioni espanse). Con i dati della
prima iterazione e K = 3 la forma cambia poco ma non in modo uniforme: per c_p dei nodi AND il
peso dei pezzi passa da 0,91 a 1,25 bit per pezzo sotto i 10 e da 1,24 a 1,15 sopra; il
termine costante si abbassa (le posizioni aperte, numerose e a basso lavoro, pesano sulla
media). Se questo aiuti la ricerca lo dice solo la validazione.

## S4. Il modello della prima iterazione, più veloce, dentro il gestore (lavoro 36755)

Stessi dieci bersagli e stessa configurazione di 9.1, ordine `finale` poi `modello` per ogni
bersaglio (la metà «A B» di un ABBA), con il risolutore di S2 (caratteristiche veloci; stesse
decisioni del modello della prima iterazione). Nodo cpu04; carico all'inizio 2,9 (media su
5 minuti 8,8: un lavoro precedente, non mio, finito poco prima); durante le corse 1–11, cioè
i processi delle corse stesse (sotto i 28 core).

| Bersaglio | finale (s) | modello (s) | rapporto | µs CPU/esp. finale → modello | espansioni finale → modello |
|---|---:|---:|---:|---|---|
| P18_0W | 154 | **70** | 2,20 | 1,95 → 2,04 | 778 → 501 M |
| P18_2B | 171 | **103** | 1,66 | 1,93 → 2,13 | 111 → 60 M |
| P16_2B | non chiuso | **169** (`PERDE_INDIZIO`) | > 1,07 | 1,66 → 1,80 | 111 → 106 M |
| P16_3W | non chiuso | **162** (`PERDE_INDIZIO`) | > 1,12 | 1,71 → 1,86 | 234 → 165 M |
| P16_0W | 251 | 241 | 1,04 | 1,82 → 1,93 | 481 → 457 M |
| P16_1B | 208 | 233 | 0,89 | 1,83 → 2,06 | 508 → 505 M |
| P18_4W | 214 | 242 | 0,88 | 1,96 → 1,95 | 664 → 679 M |
| P18_5W | 101 | 113 | 0,89 | 2,03 → 2,08 | 688 → 620 M |
| P22_0B | 92 | 110 | 0,84 | 2,03 → 2,14 | 345 → 327 M |
| P22_2W | 51 | 68 | 0,75 | 1,90 → 2,08 | 314 → 311 M |

Rispetto a 9.1 (stesse decisioni, quindi stessi lavori ed espansioni) il sovrapprezzo di CPU
per espansione dentro il gestore scende da 7–16% a 0–12% (mediana 5%), e i tempi di
`finale` ripetono quelli di 9.1 entro il 6%. **Ma i tempi del modello cambiano poco**
(P16_0W 245 → 241, P16_1B 241 → 233, P22_2W 70 → 68): sui bersagli dove il modello è più
lento la CPU non spiega la differenza. Esempio: P22_2W, stesse espansioni (311 contro 314
milioni), CPU dei lavoratori +8%, tempo +33%. Il tempo dentro il gestore dipende da **quali
lavori finiscono quando** (il cammino critico, PUNTA §4.6), non dal costo per espansione:
il modello cambia l'ordine in cui i lavori del gestore si chiudono, e su questi bersagli in
peggio. Ridurre ancora il costo per espansione non basta a rendere il modello migliore in
tempo dentro il gestore.

## S5. Riadattamento: con la guida del modello e con le posizioni aperte (lavoro 36763)

Candidati, tutti con le caratteristiche «di costo» e λ = 1 come il modello della prima
iterazione (`m1`), adattati in locale:

- `n0`: solo i dati nuovi (raccolti con la guida del modello, lavoro 36746), posizioni chiuse;
- `a0`: dati vecchi e nuovi insieme, posizioni chiuse;
- `n3`, `o3`, `a3`: come sopra (nuovi, vecchi, insieme) con le posizioni aperte come dati
  censurati (tre giri di EM, S3); `a3` anche con τ = 1/4.

Validazione (i 120 lavori, 3·10^7 espansioni; nodo cpu04, carico all'inizio 0,7):

| Variante | risolti / 120 | in più / in meno di p32 | media geom. rapporto espansioni sui comuni | µs per espansione (mediana) |
|---|---:|---|---:|---:|
| p32 (regola dei pezzi) | 77 | — | 1,00 | 2,18 |
| **m1** (prima iterazione, caratteristiche veloci) | **78** | 1 / 0 | **1,17** | 2,30 |
| n0 (dati nuovi) | 77 | 1 / 1 | 1,08 | 2,31 |
| a0 (dati vecchi + nuovi) | 76 | 0 / 1 | 1,17 | 2,32 |
| n3 (nuovi, censurati) | 67 | 0 / 10 | 0,21 | 2,99 |
| o3 (vecchi, censurati) | 68 | 0 / 9 | 0,24 | 2,80 |
| a3 (insieme, censurati) | 69 | 0 / 8 | 0,23 | 2,90 |
| a3, τ = 1/4 | 75 | 0 / 2 | 0,36 | 2,66 |

I contatori di `m1` e di `p32` sono identici a quelli dei lavori 36730 e 36727 (stesse
decisioni: le caratteristiche veloci non cambiano nulla), quindi i confronti fra i lavori
sono omogenei.

Lettura, senza attenuanti:

- **Le posizioni aperte come dati censurati peggiorano molto** (da 1,17 a 0,21–0,36, da 8
  a 10 lavori persi). Il motivo più probabile è lo stesso della distorsione della prima
  iterazione, rovesciato: una posizione è ancora aperta perché la ricerca l'ha trascurata,
  cioè perché i suoi numeri erano già alti; il modello impara che «le posizioni dall'aspetto
  costoso costano ancora di più» e spinge troppo. Il codice (EM in `adatta.py`) **è stato
  tolto**, come i tre modelli.
- **I dati raccolti con la guida del modello non portano guadagno**: `n0` 77 e 1,08, `a0` 76
  e 1,17, contro 78 e 1,17 di `m1`. Un giro di «dati → modello → dati» non sposta nulla di
  misurabile su questo insieme; non ho fatto il secondo giro, perché il primo non dava un
  segnale da seguire.
- Il modello raccomandato resta `m1` (`solver/lab2/modello.txt`, invariato byte per byte;
  l'adattamento lo riproduce esattamente).
- A 24 pezzi i dati nuovi confermano il muro: nessuna delle 12 corse da 10^9 si chiude (S3).

## S6. Le due scale, lavori singoli, con il risolutore finale (lavoro 36764)

Stesso lavoro di 8 (`lab2_03_scala.sh`), sul codice finale: `racc` (laboratorio 1), `p32`
(regola dei pezzi), `modello` (= `m1`, il modello della prima iterazione con le caratteristiche
veloci; è il «primo modello» e anche il candidato finale, perché nessun riadattamento lo ha
battuto, S5). Nodo cpu04; carico all'inizio 3,5 (media su 5 minuti 17: la coda del mio
lavoro di validazione, finito un minuto prima), durante le corse 20–22 = i 26 processi.

**Identità**: le 936 esecuzioni danno lo stesso esito e le stesse espansioni del lavoro 36734
(0 differenze, con il database 2–10): il risolutore più veloce prende le stesse decisioni.
I risolti per gradino sono quindi quelli di 8: a 10^8 **94 contro 88 (p32) e 84 (racc)**, a
10^7 65 contro 63 e 60. 353 certificati, tutti `VALIDO`.

**Tempo**, ora misurato per posizione (stessa posizione, stesso budget, rapporti in media
geometrica): «costo per esp.» = µs di CPU per espansione del modello / di p32 su tutti i
lavori con almeno 10^6 espansioni; «tempo» = CPU di p32 / CPU del modello sui lavori risolti
da entrambi (> 1 = il modello è più veloce).

| Gradino | 10^7: costo per esp. | 10^7: tempo | 10^8: costo per esp. | 10^8: tempo | 10^8 risolti racc / p32 / modello |
|---|---:|---:|---:|---:|---|
| P14 | 1,14 | 0,99 | 1,15 | 0,97 | 10 / 10 / 10 |
| P16 | 1,04 | 1,02 | 1,06 | 1,13 | 8 / 9 / 11 |
| P18 | 0,98 | 1,12 | 1,08 | 1,13 | 10 / 11 / 12 |
| P20 | 1,01 | 0,94 | 1,02 | 1,09 | 3 / 3 / 4 |
| P22 | 1,03 | 0,81 | 1,04 | 0,98 | 4 / 4 / 5 |
| P24 | 0,98 | — | 1,03 | — | 0 / 0 / 0 |
| Q14 | 1,28 | 1,67 | 1,29 | 1,82 | 11 / 11 / 11 |
| Q16 | 1,04 | 1,05 | 1,08 | 1,16 | 9 / 9 / 9 |
| Q18 | 1,05 | 1,17 | 1,07 | 1,15 | 8 / 9 / 9 |
| Q20 | 0,99 | 1,05 | 1,01 | 1,10 | 6 / 6 / 6 |
| Q22 | 1,02 | 1,15 | 1,08 | 1,24 | 3 / 4 / 5 |
| Q24 | 0,99 | — | 0,99 | — | 0 / 0 / 0 |
| **tutti** | **1,026** (112) | **1,06** (22) | **1,055** (112) | **1,13** (47) | **84 / 88 / 94** |

(Fra parentesi il numero di lavori. A 12 pezzi tutti i lavori sono sotto 10^6 espansioni.)

Lettura:

- Il sovrapprezzo per espansione del modello è ora **del 3% a 10^7 e del 5,5% a 10^8** sulla
  stessa posizione (nella prima iterazione, misurato allo stesso modo sul codice di allora,
  era il 7%: S2). Da 16 a 24 pezzi è fra 0 e 8%; a 14 pezzi è più alto (14–29%: lavori più
  brevi, vicini al database, dove il calcolo delle caratteristiche pesa di più rispetto al
  resto dell'espansione).
- **Nel tempo**, sui lavori risolti da entrambi, il modello è più veloce della regola dei
  pezzi di **1,13 volte a 10^8** (1,06 a 10^7), più i sei lavori risolti in più. Il muro di
  24 pezzi non si sposta.

## S7. Dentro il gestore, ABBA (lavori 36755 e 36769)

Configurazione `finale` = PUNTA_MOTORE §7.3 (regola dei pezzi), `modello` = la stessa con
`--lab2-modello solver/lab2/modello.txt --lab2-tau 3/8` al posto della regola dei pezzi, sul
risolutore finale. Lavoro 36755: per ogni bersaglio `finale` poi `modello` (A B); lavoro 36769:
`modello` poi `finale` (B A). Nodo cpu04, carico all'inizio 2,9 e 3,7 (code di lavori
precedenti, il secondo mio), durante le corse fra 1 e 22, cioè i processi delle corse stesse
(mai sopra i 28 core). Tempi in secondi, A B / B A, e rapporto delle medie (> 1 = il modello
è più veloce):

| Bersaglio | finale | modello | rapporto | espansioni finale → modello |
|---|---|---|---:|---|
| **P18_0W** | 154 / 151 | **70 / 66** | **2,24** | 778 → 493–501 M |
| **P18_2B** | 171 / 174 | **103 / 101** | **1,69** | 111 → 60 M |
| **P16_2B** | non chiuso (181) ×2 | **169 / 171**, `PERDE_INDIZIO` | > 1,06 | 111 → 106 M |
| **P16_3W** | non chiuso (181) ×2 | **162 / 163**, `PERDE_INDIZIO` | > 1,11 | 234 → 165 M |
| P16_0W | 251 / 243 | 241 / 236 | 1,04 | 481 → 457 M |
| P16_1B | 208 / 203 | 233 / 236 | 0,88 | 508 → 505 M |
| P18_4W | 214 / 207 | 242 / 221 | 0,91 | 664 → 617–679 M |
| P18_5W | 101 / 100 | 113 / 114 | 0,89 | 688 → 620 M |
| P22_0B | 92 / 90 | 110 / 110 | 0,83 | 345 → 327 M |
| P22_2W | 51 / 53 | 68 / 67 | 0,77 | 314 → 311 M |

Tutti i certificati `VALIDO`. Dispersione fra le due ripetizioni: 0–3% sui tempi di
`finale`, 0–9% su quelli del `modello` (P18_4W 242 e 221: lì anche le espansioni cambiano,
679 e 617 milioni, cioè l'ordine dei lavori del gestore dipende dai tempi). Media geometrica
sugli otto bersagli che entrambe chiudono: **1,07 a favore del modello**, più i due che chiude
solo il modello.

**I bersagli che non si chiudono** (lavoro 36780; nodo cpu04, carico all'inizio 0,8; durante
le corse 21–25 = i 28 lavoratori):

| Bersaglio (limite) | Corsa | Esito | Lavori | Espansioni | di cui rifatte | CPU lavoratori (s) | µs/esp. | Abbandoni per memoria | Picco PSS (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W (20 min) | finale | non chiuso | 328 | 14,3 miliardi | 45% | 25 280 | 1,77 | 73 | 159 |
| | modello | non chiuso | 325 | 13,5 miliardi | 47% | 25 055 | 1,86 | 74 | 158 |
| P22_3B (25 min) | finale | non chiuso | 384 | 18,2 miliardi | 46% | 31 159 | 1,71 | 95 | 144 |
| | modello | non chiuso | 394 | 17,9 miliardi | 47% | 32 540 | 1,82 | 103 | 145 |

Nessuna delle due chiude, come nella prima iterazione e in PUNTA §6.2. Il sovrapprezzo per
espansione a fronte pieno è sceso dal 10–11% (9.2) al 5–6%: nello stesso tempo il modello fa
ora il 2–6% di espansioni in meno invece del 9–11%.

## S8. Il modello deve sostituire la regola dei pezzi nel gestore? No, non ancora.

- **A favore**: sui lavori singoli è meglio su entrambe le scale mai viste (94 contro 88
  risolti a 10^8, nessuno perso, 1,30 volte meno espansioni, ora **1,13 volte meno tempo**
  sui comuni). Nel gestore chiude due bersagli che la regola dei pezzi non chiude
  (P16_2B, P16_3W), e due li fa molto più in fretta (P18_0W 2,24 volte, P18_2B 1,69).
- **Contro**: nel gestore è più lento su **sei bersagli su dieci**, dal 4% al 23% (ABBA,
  dispersione 0–9%). Media geometrica dei tempi 1,07: entro la dispersione di un bersaglio
  singolo, ed è la stessa irregolarità che PUNTA §7.2 rimproverava alla regola dei pezzi,
  con il segno cambiato su bersagli diversi.
- **Perché la seconda iterazione non ha cambiato il quadro**: il costo per espansione era
  solo una parte della perdita. Con un sovrapprezzo sceso al 3–6% i tempi del modello sui
  sei bersagli lenti sono rimasti quasi gli stessi (S4): conta l'ordine in cui i lavori del
  gestore si chiudono (il cammino critico), non la CPU. E nessun riadattamento ha dato un
  modello migliore (S5).

Raccomandazione: nel gestore **resta la configurazione di PUNTA §7.3**; il modello si usa
per i lavori singoli lunghi (`--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a
32 --lab-val-b 4 --epsilon 1/4 --lab2-modello <percorso>/solver/lab2/modello.txt --lab2-tau
3/8`), ed è un'opzione del gestore (`--opzioni-lavoratore`) da preferire solo quando
contano i bersagli persi per l'obiettivo (P16_2B, P16_3W) più del tempo sugli altri.

## S9. Che cosa servirebbe per andare oltre (seconda iterazione)

1. **Il comportamento dentro il gestore, non la stima.** Le misure separano ormai le due
   cose: il modello riduce espansioni e chiude bersagli in più, ma cambia quali lavori del
   gestore finiscono per primi. Servirebbe misurare, per i sei bersagli più lenti, il cammino
   critico (quale catena di lavori decide la fine) con le due guide: è lì che si perde.
2. **Un segnale di addestramento che non dipenda dalla guida.** Sia il costo dato il
   successo (prima iterazione) sia le posizioni aperte (S5) portano la distorsione della
   guida che ha raccolto i dati. Un segnale migliore sarebbe il costo misurato con una
   ricerca **indipendente** sulle posizioni campione (per esempio un df-pn con la sola
   mobilità, a budget fisso), cioè dati raccolti apposta e non riciclati dai lavori.
3. **24 pezzi**: nessun lavoro si chiude nemmeno con 10^9 espansioni (12 su 12, S3), e tre
   si fermano per l'archivio pieno a 2 GiB. A questa scala servono gli interventi di PUNTA §9
   (lavoro rifatto: 45–47% a 20–22 pezzi, S7; ricerca parallela dentro un lavoro), non una
   stima iniziale.

## Rischi residui (seconda iterazione)

1. Il modello resta irregolare dentro il gestore (S7, S8).
2. Il sovrapprezzo per espansione è più alto a 14 pezzi (14–29%, S6), dove i lavori sono
   brevi; non pesa sulla portata ma pesa sui bersagli piccoli.
3. Con il modello, l'ordine dei lavori del gestore e quindi le espansioni variano fra
   ripetizioni (P18_4W 617 e 679 milioni): i confronti dentro il gestore vanno ripetuti.
4. Il difetto della firma di continuazione è chiuso (S1). Resta che il percorso del file del
   modello va dato assoluto in `--opzioni-lavoratore` (il lavoratore lo legge a ogni lavoro).

## Registro dei lavori (seconda iterazione)

| Numero | Script | Che cosa |
|---|---|---|
| 36742 | `lab2_06_costo.sh` | costo per espansione, codice della prima iterazione (rapporto 1,070) |
| 36744 | `lab2_06_costo.sh` | costo per espansione, caratteristiche veloci (1,031) |
| 36746 | `lab2_07_dati2.sh` | dati raccolti con la guida del modello, 20–22 nuovi a 10^8, 24 a 10^9 |
| 36755 | `lab2_04_gestore.sh` (GIRO=1, A B) | gestore, dieci bersagli |
| 36763 | `lab2_02_validazione.sh` | candidati riadattati (n0, a0, censurati) |
| 36764 | `lab2_03_scala.sh` | le due scale, risolutore finale |
| 36769 | `lab2_04_gestore.sh` (GIRO=1, B A) | gestore, dieci bersagli |
| 36780 | `lab2_04_gestore.sh` (GIRO=2) | P20_0W, P22_3B |
| 36804 | `punta_03_rete.sh` | rete dei test sul codice finale (S10) |

## File cambiati nella seconda iterazione

| File | Che cosa |
|---|---|
| `solver/src/output.cpp` | `config_text`: la riga `lab2_modello <sha256> tau a/b` (tre righe, autorizzate) |
| `solver/src/instance.hpp`, `instance_dama.cpp` | caratteristiche veloci: presa ricordata dalla valutazione, mosse dell'altro lato dalle bitboard, tabelle geometriche, controllo `LAB2_NEED_VERIFICA` |
| `solver/tests/test_lab2.py` | punto L5 (continuazione rifiutata se cambiano modello, τ, regola dei pezzi) |
| `solver/lab2/adatta.py` | regressioni pesate (usate solo dall'esperimento tolto: restano come parametro facoltativo); l'EM dei censurati è stato tolto |
| `solver/lab2/banco.py` | lettura dei temporizzatori di sezione dal registro di un lavoro |
| `solver/lab2/identico.py` | confronto A/B di due binari (decisioni e righe identiche) |
| `solver/lab2/candidati/n0.txt`, `a0.txt` | i due modelli riadattati provati in S5 |
| `solver/cluster_jobs/lab2_06_costo.sh`, `lab2_07_dati2.sh`, `lab2_04_gestore.sh` | lavori sul cluster (il terzo con ordine ABBA e modello come parametri) |

Nessuna modifica alla tabella delle trasposizioni né a `search.*` in questa iterazione
(la versione a passata unica di `Lab2Model::factors` e `TT::for_each_entry` sono della prima
iterazione, già nel commit `c013902`).

## S10. Rete dei test sul codice finale (lavoro 36804)

`solver/cluster_jobs/punta_03_rete.sh`: **`RETE VERDE`**. Compilazione `-Wall -Wextra` senza
avvisi; suite del risolutore 17 su 18, fallisce solo `ablazione_A` come ammesso (16/20,
13/20, 13/20; 229/229 con m = 1 e m = 2); `contatori_benchmark` e `raccomandate` passano
(opzioni spente = ricerca di prima); `lab2` passa, con il nuovo punto L5 sulla continuazione;
gestore 9 modi su 9; ASan+UBSan 5 su 5. Tutti i certificati delle misure della seconda
iterazione `VALIDO`.

## Integrazione con il ramo `sol/tabella`

Fusione preparata dal coordinatore (sopra `72bebc9`); le correzioni nei file del laboratorio 2:

- **Riga doppia nella configurazione.** Entrambi i rami avevano aggiunto a `config_text` la
  riga `lab2_modello <sha256> tau a/b`, che veniva quindi scritta due volte. Ne resta una,
  dentro il blocco delle opzioni del laboratorio (accanto a `lab_pezzi`, `lab_pezzi_dn`);
  la firma di continuazione (`continuation_signature`, che confronta tutte le righe di
  `configurazione.txt` tranne data, impronta, budget e resoconto) la vede come prima. Passano
  sia il punto L5 del test `lab2` sia `test_tabella_review.py` (cinque cambi di opzione
  rifiutati, dump della continuazione identico al lavoro da capo).
- **Difetti trovati dalla revisione nel codice del modello** (TABELLA_CHE_CRESCE, parte 1,
  punto 3), proposta `solver/lab2_proposta.patch` applicata dopo verifica: i pesi dei termini
  uguali sommati in `fuse()` ora a 64 bit (128 righe `lineare 1 p 1 16777216` superavano
  INT32_MAX: comportamento indefinito, fattore −32768 invece della saturazione); il file del
  modello letto con `read_bounded_regular_file` (solo file regolari, al massimo 4 MiB, senza
  bloccarsi su una FIFO), con un messaggio d'errore che parla del modello; al più 4 096
  termini, che tengono le somme ben dentro i 64 bit. Il riproduttore è diventato il punto L6
  del test `lab2`: sul binario di `72bebc9` dà 4 errori (somma −32768, lettura bloccata su
  FIFO, file oltre 4 MiB e 4 097 termini accettati), sul codice fuso passa; un modello di
  4 096 termini resta accettato. Tolti `solver/lab2_proposta.patch` e
  `solver/tests/tab_lab2_repro.py` (citati solo dai vecchi script `tab_02_rete.sh`,
  `tab_05_gestore.sh`, che documentano le corse già fatte).
- **Le altre correzioni della revisione che toccano il laboratorio 2 sono intatte**:
  `--lab2-tau` convalidato prima della conversione (in `main.cpp`), destinazione e
  campionamento del dump aggiornati alla continuazione (in `main.cpp`); la seconda
  iterazione non tocca quei punti.
- **Risultati del modello invariati**: `identico.py` fra il binario di `72bebc9` e quello
  fuso, con il modello raccomandato: 16 lavori su 16 identici, 34 875 righe di
  addestramento uguali byte per byte. Compilazione locale `-Wall -Wextra` senza avvisi,
  selftest 41 836 controlli senza errori.
- **Rete sull'albero fuso** (lavoro **36810**, cpu04, `manager/bench/cluster/gestore3_04_finale.sh`):
  **`RETE VERDE`** (compilazione senza avvisi; 18 test su 19, fallisce solo `ablazione_A`
  come ammesso, 16/13/13 e 229/229; `lab2`, `tabella_review`, `contatori_benchmark`,
  `raccomandate` passano; gestore 9 modi su 9; ASan+UBSan 5 su 5) e **`REVISIONE VERDE`**
  (tutti i riproduttori della revisione del gestore: falliscono sul codice iniziale dove
  atteso, passano sul codice finale).
