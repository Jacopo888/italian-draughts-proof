# Regole normative della dama italiana

Stato: versione 1, 2026-11-12. Fonte primaria: Regolamento Tecnico FID 2025, cap. 1.1.
Questo documento è parte della base fidata (DESIGN.md, 2.4). Chi implementa un generatore di mosse deve poterlo fare leggendo solo questo file. Dove il testo ufficiale lascia spazio a interpretazioni, la scelta fatta qui è dichiarata e motivata (sezione 9).

Convenzioni di scrittura: "pedina" = pezzo semplice (man), "dama" = pezzo promosso (king). B = Bianco, N = Nero.

---

## 1. Fonti

Tutte consultate il 2026-11-12.

| # | Fonte | URL | Come è stata letta |
|---|---|---|---|
| F1 | FID, *Regolamento Tecnico 2025 – 1 Regole di gioco*, "Regolamento Tecnico - Gennaio 2025 – V.1.0" (PDF del 2025-02-28, 34 pagine; il cap. 1.1 è alle pp. 16–30) | https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico/statuti-e-regolamenti/regolamento-tecnico/regolamento-tecnico-2025-regole-di-gioco/download (indice: https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico) | Cap. 1.1 (dama italiana) letto per intero. Diagrammi delle pp. 23–24 esaminati come immagini. Il cap. 1.2 (dama internazionale) non riguarda il progetto ed è stato solo scorso. |
| F2 | FID, *Regolamenti F.I.D. – Capo I – Regolamento ufficiale di gioco della dama italiana* (versione precedente, senza data) | https://www.fid.it/regolamenti/capo1.htm | Art. 6, 9, 10 e 11 letti per intero. Il resto è stato confrontato solo a campione. |
| F3 | L. Avigliano, J. Gelli, voce "DAMA, Giuoco della", *Enciclopedia Italiana* (1931) | https://www.treccani.it/enciclopedia/giuoco-della-dama_(Enciclopedia-Italiana)/ | Letta solo la parte sulle regole di presa, tramite estrazione automatica: non ho visto la pagina originale. |
| F4 | Wikipedia IT, "Dama italiana" | https://it.wikipedia.org/wiki/Dama_italiana | Scorsa tramite estrazione. |
| F5 | Wikipedia EN, "Italian draughts" | https://en.wikipedia.org/wiki/Italian_draughts | Scorsa tramite estrazione (è uno stub senza fonti). |
| F6 | PDN 3.0, tag GameType | https://wiegerw.github.io/pdn/gametype.html | Scorsa tramite estrazione. |
| F7 | Ed Gilbert, pagina di Kingsrow Italian e liste di posizioni FEN (`highest_dtw_italian.txt`, `ItalianHighestMtc.txt`) | http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm, http://www.edgilbert.org/ItalianCheckers/downloads/highest_dtw_italian.txt, http://www.edgilbert.org/ItalianCheckers/downloads/ItalianHighestMtc.txt | Le liste FEN (5127 posizioni) sono state scaricate per intero e analizzate in modo meccanico (vedi 7.3). Lette anche le copie locali `papers/gilbert_kr_italian.txt` e `papers/gil_ital_book.txt`. |
| F8 | pydraughts (motore Python open source), `draughts/core/game.py`, ramo `italian` | https://raw.githubusercontent.com/AttackingOrDefending/pydraughts/main/draughts/core/game.py | Letta per intero la funzione che filtra le prese (righe 493–564). |
| F9 | draughts.github.io, "Italian Draughts" | https://draughts.github.io/italian-draughts.html | Scorsa tramite estrazione. |

### 1.1 Articoli di F1 usati

1.1.2.2–1.1.2.4 e 1.1.2.6 (damiera, orientamento, numerazione, posizione iniziale); 1.1.2.8 (nomi delle parti della damiera, usati per verificare la numerazione); 1.1.3.4 (chi muove per primo); 1.1.4.1, 1.1.4.2, 1.1.4.8 (spostamenti semplici e promozione); 1.1.5.1–1.1.5.9 e 1.1.5.12 (prese); 1.1.6.1–1.1.6.10 (regole di presa); 1.1.8.1 (irregolarità, punti 6, 9, 10, 16); 1.1.9.1–1.1.9.4 (risultato); 1.1.10.1–1.1.10.5 (conteggio delle mosse); 1.1.12.2 e 1.1.13 (trascrizione).

**Nota sulla numerazione degli articoli.** Nell'estrazione testuale del PDF (`pdftotext -layout`) i numeri degli articoli risultano sfasati rispetto ai paragrafi. La numerazione usata qui è stata verificata sulla pagina impaginata (immagine) e con `pdftotext -raw`. Esempio: "La presa è obbligatoria" è il 1.1.6.1 e "In caso di prese contemporanee…" è il 1.1.6.6.

### 1.2 Citazioni testuali (F1, regole di presa)

- 1.1.5.3: "b) una pedina prende solo pedine e non dame;"
- 1.1.6.1: "La presa è obbligatoria."
- 1.1.6.4: "è vietato passare più di una volta sopra uno stesso pezzo avversario."
- 1.1.6.5: "Una pedina, giunta sulla base avversaria in seguito ad una presa, deve attendere la mossa successiva prima di operare come dama."
- 1.1.6.6: "In caso di prese contemporanee, si deve prendere (o “mangiare”) col pezzo che ha il maggior numero di pezzi avversari in presa."
- 1.1.6.7: "A parità di numero di pezzi in presa si deve prendere col pezzo di maggior valore (dama)."
- 1.1.6.8: "A parità di numero di pezzi in presa si devono prendere i pezzi di maggior valore (dame)."
- 1.1.6.9: "A parità di numero e di valore di pezzi in presa, si deve mangiare dalla parte dove, confrontando le sequenze di presa, si presentano prima i pezzi di maggior valore."
- 1.1.6.10: "A parità di numero, di valore e di disposizione di pezzi in presa ed a parità di valore di pezzi prendenti, si può scegliere a piacere la presa."

Nella versione precedente (F2, art. 6.9) la stessa regola era al singolare: "si presenta prima un pezzo di maggior valore". Nel 2025 è al plurale ("si presentano prima i pezzi di maggior valore"). La differenza conta per la sezione 5.3.

---

## 2. Damiera e numerazione

### 2.1 Orientamento e caselle

- Damiera 8×8 con caselle chiare e scure alternate. Si gioca **solo sulle 32 caselle scure** (1.1.2.2).
- La damiera va disposta in modo che, per ciascun giocatore, **la casella in basso a destra sia scura** (1.1.2.3). Ne segue che sono scuri anche i due angoli sulla stessa diagonale: in alto a sinistra (casella 1) e in basso a destra (casella 32). Sono i "cantoni" (1.1.2.8). Una damiera con i cantoni a sinistra è "male orientata" (1.1.7.2).
  - Attenzione: in questo la dama italiana è speculare rispetto alla dama inglese e alla internazionale, dove l'angolo scuro è in basso a sinistra. F9 dice "the left down square … must always be dark": è **sbagliato** per la dama italiana e va ignorato.
- Numerazione (1.1.2.4): caselle scure da 1 a 32, "da sinistra a destra, fila per fila, iniziando dalla prima casella scura in alto a sinistra e terminando nell'ultima casella scura in basso a destra". La damiera si guarda dal lato del Bianco: il Nero sta in alto (1.1.2.6 e 1.1.2.8: la base del Nero è la "prima traversa in alto (caselle 1, 2, 3 e 4)").

### 2.2 Coordinate

Riga `r` = 0…7 dall'alto (lato Nero) verso il basso (lato Bianco). Colonna `c` = 0…7 da sinistra a destra, visto dal Bianco. Le caselle scure sono quelle con `r + c` pari.

- Da casella a coordinate, per `n` = 1…32: `r = (n−1) div 4`, `c = 2·((n−1) mod 4) + (r mod 2)`.
- Da coordinate a casella, per una casella scura: `n = 4·r + (c div 2) + 1`.

```
         c=0  c=1  c=2  c=3  c=4  c=5  c=6  c=7
  r=0     1    .    2    .    3    .    4    .      <- base del Nero
  r=1     .    5    .    6    .    7    .    8
  r=2     9    .   10    .   11    .   12    .
  r=3     .   13    .   14    .   15    .   16
  r=4    17    .   18    .   19    .   20    .
  r=5     .   21    .   22    .   23    .   24
  r=6    25    .   26    .   27    .   28    .
  r=7     .   29    .   30    .   31    .   32      <- base del Bianco
```
(`.` = casella chiara, non giocabile)

Controlli fatti con le definizioni di 1.1.2.8, tutti superati: sponda sinistra 1, 9, 17, 25 (c=0); sponda destra 8, 16, 24, 32 (c=7); diagonale (grande diagonale) 1, 5, 10, 14, 19, 23, 28, 32; parallela 4, 7, 11, 14, 18, 21, 25; biscacchi 4–8 (Nero) e 25–29 (Bianco).

### 2.3 Tabella dei vicini

"Su" = verso la riga 0, cioè verso il Nero. SS = su-sinistra, SD = su-destra, GS = giù-sinistra, GD = giù-destra. "–" = fuori dalla damiera.

| n | SS | SD | GS | GD | | n | SS | SD | GS | GD |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | – | – | – | 5 | | 17 | – | 13 | – | 21 |
| 2 | – | – | 5 | 6 | | 18 | 13 | 14 | 21 | 22 |
| 3 | – | – | 6 | 7 | | 19 | 14 | 15 | 22 | 23 |
| 4 | – | – | 7 | 8 | | 20 | 15 | 16 | 23 | 24 |
| 5 | 1 | 2 | 9 | 10 | | 21 | 17 | 18 | 25 | 26 |
| 6 | 2 | 3 | 10 | 11 | | 22 | 18 | 19 | 26 | 27 |
| 7 | 3 | 4 | 11 | 12 | | 23 | 19 | 20 | 27 | 28 |
| 8 | 4 | – | 12 | – | | 24 | 20 | – | 28 | – |
| 9 | – | 5 | – | 13 | | 25 | – | 21 | – | 29 |
| 10 | 5 | 6 | 13 | 14 | | 26 | 21 | 22 | 29 | 30 |
| 11 | 6 | 7 | 14 | 15 | | 27 | 22 | 23 | 30 | 31 |
| 12 | 7 | 8 | 15 | 16 | | 28 | 23 | 24 | 31 | 32 |
| 13 | 9 | 10 | 17 | 18 | | 29 | 25 | 26 | – | – |
| 14 | 10 | 11 | 18 | 19 | | 30 | 26 | 27 | – | – |
| 15 | 11 | 12 | 19 | 20 | | 31 | 27 | 28 | – | – |
| 16 | 12 | – | 20 | – | | 32 | 28 | – | – | – |

Un salto da `n` nella direzione `d` scavalca `m = d(n)` e atterra su `t = d(m)`. Il salto esiste solo se sia `m` sia `t` sono sulla damiera.

### 2.4 Posizione iniziale e tratto

- Nero: 12 pedine sulle caselle 1–12. Bianco: 12 pedine sulle caselle 21–32. Le caselle 13–20 sono libere (1.1.2.6).
- **Muove per primo il Bianco** (1.1.3.4). Poi si alterna, una mossa per volta.
- Il Bianco avanza verso la riga 0 (numeri più bassi) e promuove sulle caselle 1–4. Il Nero avanza verso la riga 7 e promuove sulle caselle 29–32 (1.1.2.8 e 1.1.4.2).

Nota: nelle gare FID le prime mosse sono assegnate per sorteggio (1.1.7.1, cap. 2.2 del Regolamento). Per il progetto conta solo la posizione iniziale qui sopra con il Bianco al tratto.

---

## 3. Movimento senza presa

Si applica solo se il giocatore al tratto non ha nessuna presa disponibile (sezione 5).

- **Pedina** (1.1.4.1): un passo in diagonale **in avanti**, su una casella vicina libera. Bianco: SS o SD. Nero: GS o GD.
- **Dama** (1.1.4.8): un passo in diagonale in avanti o all'indietro (SS, SD, GS, GD) su una casella vicina libera. Nella dama italiana la dama è "corta": non si muove a distanza.
- **Promozione** (1.1.4.2 e 1.1.4.5): una pedina che raggiunge la base avversaria diventa dama in quello stesso momento. La mossa finisce lì. La nuova dama potrà muovere come dama solo dal turno successivo dello stesso giocatore (1.1.4.7).

---

## 4. Prese

### 4.1 Chi prende cosa

- Una presa è una sequenza di uno o più **salti** fatti dallo stesso pezzo. Un salto scavalca un pezzo avversario su una casella vicina in diagonale e atterra sulla casella subito dopo, che deve essere libera (1.1.5.1, 1.1.5.2, 1.1.5.6, 1.1.5.8).
- Pedina (1.1.5.3 a, b): salta **solo in avanti** e **solo pedine avversarie**. **Una pedina non può prendere una dama**, in nessuna fase della presa.
- Dama (1.1.5.3 c, d): salta in tutte e quattro le direzioni e prende sia pedine sia dame.
- Non si possono saltare i propri pezzi (1.1.6.2 e 1.1.6.3).
- Ogni salto è corto: il pezzo scavalcato è sulla casella vicina e l'atterraggio è sulla casella subito dopo. Non esistono salti a distanza, per nessun pezzo.

### 4.2 Presa multipla

- Se dopo un salto il pezzo che prende può saltare ancora, **deve continuare** (1.1.5.7 e 1.1.5.9). Fermarsi durante una presa multipla è un'irregolarità (1.1.8.1, punto 10).
- Un pezzo avversario non può essere scavalcato più di una volta nella stessa presa. Una casella libera può invece essere attraversata più volte (1.1.6.4).
- **Casella di partenza.** Appena il pezzo che prende lascia la casella di partenza, questa è libera: durante la presa ci si può atterrare, sia per ripartire sia per finirci (vedi 9.2 ed esempi E13 ed E14).
- Una pedina può prendere al massimo 3 pezzi, perché ogni salto la porta avanti di due righe.

### 4.3 Quando si tolgono i pezzi presi

- Per regolamento i pezzi presi si tolgono **solo a presa completata**, nell'ordine di presa o in quello inverso (1.1.5.7, 1.1.5.9, 1.1.5.12).
- **Per la dama italiana questa regola non cambia mai l'insieme delle prese legali.** Un salto da (r, c) atterra su (r±2, c±2), quindi tutte le caselle di atterraggio di una presa hanno la stessa parità di riga della partenza. Le caselle scavalcate hanno invece la parità opposta. Ne segue che una presa non può mai atterrare su una casella dove c'è un pezzo già preso. Il solo altro effetto possibile sarebbe saltare di nuovo un pezzo già preso, e questo è vietato in ogni caso (1.1.6.4); se i pezzi fossero tolti subito, quella casella sarebbe vuota e il salto non esisterebbe comunque. Un generatore può quindi togliere i pezzi subito oppure alla fine: il risultato è lo stesso, purché non permetta di saltare due volte lo stesso pezzo.

### 4.4 Promozione durante una presa

- Una pedina che arriva sulla base avversaria con una presa "deve attendere la mossa successiva prima di operare come dama" (1.1.6.5). La presa **finisce** in quel punto. La pedina diventa dama, ma in questa mossa non può fare altri salti, nemmeno all'indietro e nemmeno su pezzi che una dama potrebbe prendere (esempio E12).
- Del resto, una pedina sulla base avversaria non avrebbe comunque salti in avanti. Il vincolo serve a escludere che continui come dama.
- Ai fini delle priorità (sezione 5) il pezzo che prende resta una **pedina**.

---

## 5. Presa obbligatoria e priorità

### 5.1 Definizioni

Una **sequenza di presa** S è data da:

- il pezzo che prende e la sua casella di partenza `o`;
- l'elenco ordinato delle caselle di atterraggio `t1, …, tk`;
- l'elenco ordinato dei pezzi presi `p1, …, pk`, con `k ≥ 1`.

Ogni salto deve rispettare la sezione 4. Una sequenza è **completa** se il pezzo, nella situazione raggiunta, non ha altri salti permessi. Per una pedina, una sequenza che arriva sulla base avversaria è sempre completa (4.4).

Per ogni sequenza completa S si definiscono:

- `N(S)` = numero di pezzi presi = `k`;
- `Q(S)` = 1 se il pezzo che prende è una dama, 0 se è una pedina;
- `D(S)` = numero di dame avversarie prese;
- `V(S)` = la stringa `v1 … vk` con `vi = 1` se `pi` è una dama e `vi = 0` se è una pedina, **nell'ordine in cui i pezzi vengono presi**.

### 5.2 Regola

1. **La presa è obbligatoria** (1.1.6.1). Se il giocatore al tratto ha almeno una sequenza di presa, le mosse senza presa non sono legali.
2. Sia C l'insieme di tutte le sequenze complete di tutti i pezzi del giocatore al tratto. Le sequenze legali sono quelle di C che sono **massime** secondo la chiave

   `K(S) = ( N(S), Q(S), D(S), V(S) )`

   confrontata in ordine lessicografico: prima `N`, poi `Q`, poi `D`, poi `V`, sempre "più grande è meglio". Le stringhe `V` si confrontano lessicograficamente. Quando si arriva a confrontarle, `N` è uguale, quindi hanno la stessa lunghezza.

   Formulato come comparatore: S **batte** T se e solo se vale una di queste condizioni:
   - (R1, art. 1.1.6.6) `N(S) > N(T)`;
   - (R2, art. 1.1.6.7) `N(S) = N(T)` e `Q(S) > Q(T)`: a parità di numero si prende con la dama;
   - (R3, art. 1.1.6.8) `N` e `Q` uguali e `D(S) > D(T)`: a parità si prendono più dame;
   - (R4, art. 1.1.6.9) `N`, `Q` e `D` uguali e `V(S) > V(T)` lessicograficamente. Cioè: al primo indice `i` in cui le due sequenze prendono pezzi di tipo diverso, in S c'è una dama e in T una pedina.
   - (R5, art. 1.1.6.10) se `K(S) = K(T)`, nessuna delle due batte l'altra: **sono legali entrambe** e la scelta è libera.
3. Una sequenza è legale se nessun'altra sequenza di C la batte. Le sequenze legali hanno tutte la stessa chiave K, quella massima.

### 5.3 Note su R4 (la regola "dove si incontra prima la dama")

- Con `N` e `D` uguali, il confronto lessicografico di `V` equivale a questo: si confronta la posizione (1, 2, …) della **prima** dama presa e vince la sequenza in cui viene prima. Se coincide, si confronta la posizione della **seconda** dama, e così via.
- Esempio: KKp batte KpK, perché la prima dama è al passo 1 in entrambe e la seconda è al passo 2 contro il passo 3. KpK batte pKK.
- Motivazione: il testo 2025 parla di "pezzi di maggior valore" che "si presentano prima", al plurale e "confrontando le sequenze di presa". La voce Treccani del 1931 (F3) tratta proprio il caso con due dame: con "2 dame e 1 pedina oppure 1 dama, 1 pedina e 1 dama" bisogna prendere "dal lato dove sono avanti le 2 dame". KKp contro KpK si decide **solo** con il confronto sulla seconda dama.
- Interpretazione diversa in circolazione: alcune implementazioni confrontano solo la posizione della prima dama. Ad esempio pydraughts (F8) lascia legali sia KKp sia KpK. Wikipedia EN (F5) e F9 dicono solo "wherever the king occurs first" e non trattano la seconda dama. Vedi 9.1. L'esempio E8 distingue le due interpretazioni.
- R4 conta solo quando il pezzo che prende è una dama, perché una pedina non prende dame e quindi la sua `V` è tutta di zeri.

### 5.4 Altre conseguenze (utili per i test)

- **L'ordine di R2 e R3 non cambia il risultato.** Solo una dama può prendere dame, quindi se la massima `D` è ≥ 1 entrambi gli ordini scartano le sequenze delle pedine. Se la massima `D` è 0, R3 non scarta nulla e R2 scarta le pedine.
- **R1 si applica su tutti i pezzi insieme**, non pezzo per pezzo: tra tutte le sequenze del giocatore si tiene il massimo assoluto. Lo conferma 1.1.8.1, punto 9, che considera irregolare prendere un numero di pezzi "superiore o inferiore a quelli consentiti".
- Ogni sequenza che ha `N` massimo è necessariamente completa.
- **Dopo tutte le regole possono restare più prese legali** (R5). Può succedere con pezzi diversi dello stesso tipo, oppure con lo stesso pezzo su percorsi diversi (esempio E10).

### 5.5 Mossa, posizione risultante e sequenze equivalenti

- Una mossa di presa porta il pezzo da `o` a `tk`, toglie i pezzi `p1…pk` e, se è una pedina arrivata sulla base avversaria, la promuove. Poi il tratto passa all'avversario.
- Per il progetto **una mossa è identificata dalla posizione che produce** (DESIGN.md 2.1). Due sequenze legali che danno la stessa posizione sono la stessa mossa.
- Le priorità si applicano alle **sequenze**, non alle posizioni. Una posizione P è un successore legale se esiste **almeno una** sequenza legale che la produce. Può capitare che la stessa posizione si ottenga con due percorsi di chiave diversa, ad esempio lo stesso anello percorso nei due sensi. In quel caso conta il percorso migliore: è quello che il regolamento obbliga a eseguire (1.1.6.9), ma la posizione risultante è la stessa. Esempio E13.
- La trascrizione FID deve indicare il percorso effettivo (1.1.12.2 d). Per il progetto la posizione basta.

---

## 6. Fine della partita

### 6.1 Vittoria e sconfitta (1.1.9.2)

Un giocatore vince quando l'avversario:

1. abbandona;
2. "non ha possibilità, spettando a lui il tratto, di effettuare alcuna mossa";
3. "non ha più pezzi";
4. esaurisce il tempo;
5. viene dichiarato sconfitto dall'arbitro per rifiuto del regolamento.

Per il progetto contano solo i punti 2 e 3. **Chi è al tratto e non ha mosse legali perde.** Il punto 3 rientra nel 2: un giocatore senza pezzi non ha mosse. In pratica la situazione si presenta all'avversario, subito dopo la presa che ha tolto l'ultimo pezzo.

### 6.2 Patta secondo il regolamento ufficiale (1.1.9.3, 1.1.10, 1.1.11)

La partita è patta:

1. per accordo tra i giocatori;
2. quando la stessa posizione si ripete per la terza volta "con la mossa spettante al medesimo giocatore tutte e tre le volte". Vale nei casi in cui la trascrizione della partita è obbligatoria; la verifica può chiederla un giocatore o imporla l'arbitro. Le tre ripetizioni non devono essere consecutive;
3. quando l'arbitro presente al tavolo verifica con certezza la terza ripetizione, alle stesse condizioni;
4. quando si chiude con esito di parità il **conteggio delle mosse** (1.1.10):
   - serve **almeno una dama per parte** (1.1.10.1);
   - lo chiede un giocatore o lo impone l'arbitro; si comincia a contare dal giocatore al tratto (1.1.10.2 e 1.1.10.3);
   - è patta se, dopo **40 mosse di dama per ciascun giocatore**, il numero dei pezzi non è cambiato (1.1.10.4);
   - se nel frattempo si muove una pedina, di qualunque colore, o cambia il numero dei pezzi, il conteggio si azzera. Se ci sono ancora le condizioni, riparte da capo (1.1.10.5);
   - nei tornei promozionali l'arbitro può ridurre il limite fino a 5 mosse nei casi di parità evidente (1.1.11).

Nella versione precedente (F2) non c'era la patta per ripetizione. Le 40 mosse erano contate per "il giocatore conteggiato" e il minimo nei tornei promozionali era 10. Oggi vale F1.

**Per il progetto** (DESIGN.md 2.1) queste regole non entrano nel valore teorico: una partita infinita è patta. Le riporto solo per completezza.

---

## 7. Notazione e formati

### 7.1 Notazione FID (1.1.12.2 e 1.1.13)

- Mossa semplice: casella di partenza, trattino, casella di arrivo. Esempio: `21-17`.
- Presa semplice: `a x b`. Esempio: `22x13`.
- Presa multipla: `a x z`, cioè partenza e arrivo, se il percorso non è ambiguo (notazione sintetica). Altrimenti si scrivono tutte le caselle toccate, `a x b x c x …` (notazione estesa).
- Altri segni: `!`, `!!`, `?`, `??`, `?!`, `!?`, `*` (mossa forzata), `+` (vittoria), `=` (patta), `a.l.` (presa a scelta con le stesse conseguenze).

In questo documento le prese sono sempre scritte in notazione estesa.

### 7.2 Kingsrow e CheckerBoard

- **Numerazione e colori: coincidono con la convenzione FID.** Le prove:
  - le aperture del libro di Kingsrow (`papers/gil_ital_book.txt`) cominciano con le mosse del Bianco `21-17`, `21-18`, `22-18`, `22-19`, `23-19`, `23-20`, `24-20`. Sono esattamente le 7 mosse legali della posizione iniziale FID (esempio E1);
  - nelle 5127 posizioni FEN pubblicate da Gilbert (F7) **non c'è nessuna** pedina bianca sulle caselle 1–4 e **nessuna** pedina nera sulle caselle 29–32. Pedine bianche sulle caselle 29–32 ce ne sono invece 2923, e pedine nere sulle caselle 1–4 ce ne sono 1490. È coerente solo con il Bianco che promuove su 1–4, come nella numerazione FID.
- Lo standard PDN (F6) codifica la dama italiana come `GameType "22,W,8,8,N2,1"`: inizia il Bianco, damiera 8×8, numerazione numerica con la casella 1 in alto a sinistra, angolo in basso a sinistra non giocabile. È coerente con la numerazione FID.
- Nella pagina del libro di aperture di Gilbert anche le prese sono scritte con il trattino. Esempio: `21-18 11-14 18-11`, dove `18-11` prende la pedina in 14. Il formato delle prese nei file PDN prodotti da CheckerBoard non l'ho verificato (9.6).

### 7.3 FEN di CheckerBoard / Kingsrow

Formato osservato nei file di Gilbert:

```
[FEN "<tratto>:W<lista bianchi>:B<lista neri>"]
```

- `<tratto>` è `W` o `B` e indica chi muove (W = Bianco, B = Nero, come nella FID).
- Ogni lista contiene numeri di casella (numerazione FID) separati da virgole. Un numero preceduto da `K` è una dama. Esempio: `[FEN "W:WK12:BK4,K3"]` = dama bianca in 12, dame nere in 4 e 3, muove il Bianco.
- Nel file `ItalianHighestMtc.txt` ogni FEN finisce con un punto prima delle virgolette (`"B:WK32:BK1."`). In `highest_dtw_italian.txt` il punto non c'è. Un lettore deve accettare entrambe le forme.
- Le liste nei file sono in ordine crescente di casella. Non ho trovato FEN con una lista vuota.
- Posizione iniziale: `W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12`.

---

## 8. Esempi risolti (casi di test)

Convenzioni:

- **Le liste di caselle sono normative.** I diagrammi servono solo da aiuto visivo.
- Nei diagrammi: `w` = pedina bianca, `W` = dama bianca, `b` = pedina nera, `B` = dama nera, `-` = casella scura vuota, `.` = casella chiara. La riga 0 è in alto.
- Le prese sono scritte in notazione estesa, con i pezzi presi nell'ordine di presa. "Legali" è l'elenco **completo** delle mosse legali.
- Tutte le mosse sono state ricavate a mano, provando tutti i salti da ogni casella e controllandoli due volte con la tabella 2.3.

### E1. Posizione iniziale (mosse semplici)

Bianco: pedine 21–32. Nero: pedine 1–12. Muove il Bianco.
FEN `W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12`

Nessuna presa possibile. Possono muovere solo le pedine della riga 5.
**Legali (7):** `21-17`, `21-18`, `22-18`, `22-19`, `23-19`, `23-20`, `24-20`.

### E2. Mosse semplici di pedina e di dama, promozione con mossa semplice

Bianco: pedine 7, 28; dama 14. Nero: pedina 1. Muove il Bianco.
FEN `W:W7,K14,28:B1`
```
b . - . - . - .
. - . - . w . -
- . - . - . - .
. - . W . - . -
- . - . - . - .
. - . - . - . -
- . - . - . w .
. - . - . - . -
```
Nessuna presa. **Legali (8):** `7-3` (promuove), `7-4` (promuove), `14-10`, `14-11`, `14-18`, `14-19`, `28-23`, `28-24`.
La dama muove anche all'indietro (`14-18`, `14-19`). Le pedine muovono solo in avanti.

### E3. Presa multipla di pedina e regola del numero

Bianco: pedina 29. Nero: pedine 10, 18, 19, 26. Muove il Bianco.
FEN `W:W29:B10,18,19,26`
```
- . - . - . - .
. - . - . - . -
- . b . - . - .
. - . - . - . -
- . b . b . - .
. - . - . - . -
- . b . - . - .
. w . - . - . -
```
Sequenze complete: `29x22x13x6` (prende 26, 18, 10; N=3) e `29x22x15` (prende 26, 19; N=2).
**Legali (1):** `29x22x13x6`.

### E4. R1: il numero prevale sul prendere con la dama (diagramma di F1, 1.1.6.6)

Bianco: pedina 31; dama 21. Nero: pedine 10, 18, 27. Muove il Bianco.
FEN `W:WK21,31:B10,18,27`
```
- . - . - . - .
. - . - . - . -
- . b . - . - .
. - . - . - . -
- . b . - . - .
. W . - . - . -
- . - . b . - .
. - . - . w . -
```
Sequenze complete:
- pedina: `31x22x13x6` (27, 18, 10), N=3;
- dama: `21x14x5` (18, 10), N=2.

**Legali (1):** `31x22x13x6`. Anche se la dama ha una presa, vince il numero.

### E5. R2: a parità di numero si prende con la dama (diagramma di F1, 1.1.6.7)

Bianco: pedina 31; dama 23. Nero: pedine 19, 26, 27. Muove il Bianco.
FEN `W:WK23,31:B19,26,27`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . - . b . - .
. - . - . W . -
- . b . b . - .
. - . - . w . -
```
Sequenze complete:
- pedina: `31x22x15` (27, 19), N=2;
- dama: `23x30x21` (27, 26), N=2;
- dama: `23x14` (19), N=1.

**Legali (1):** `23x30x21`.

### E6. R3: a parità si prende la dama (diagramma di F1, 1.1.6.8)

Bianco: dama 23. Nero: pedina 19; dama 28. Muove il Bianco.
FEN `W:WK23:B19,K28`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . - . b . - .
. - . - . W . -
- . - . - . B .
. - . - . - . -
```
Sequenze: `23x14` (19, pedina) e `23x32` (28, dama). Entrambe hanno N=1 e Q=1; D vale 0 e 1.
**Legali (1):** `23x32`.

### E7. R4: la dama incontrata prima (diagramma di F1, 1.1.6.9)

Bianco: dama 30. Nero: pedine 10, 12, 18, 27; dame 20, 26. Muove il Bianco.
FEN `W:WK30:B10,12,18,K20,K26,27`
```
- . - . - . - .
. - . - . - . -
- . b . - . b .
. - . - . - . -
- . b . - . B .
. - . - . - . -
- . B . b . - .
. - . W . - . -
```
Sequenze complete:
- A = `30x21x14x5`: prende 26 (dama), 18, 10. V = 100;
- B = `30x23x16x7`: prende 27, 20 (dama), 12. V = 010.

Le due hanno N=3, Q=1, D=1. Vince A perché 100 > 010.
**Legali (1):** `30x21x14x5`.

### E8. R4 con due dame: si confronta anche la seconda (caso Treccani "dove sono avanti le 2 dame")

Bianco: dama 30. Nero: pedine 10, 20; dame 12, 18, 26, 27. Muove il Bianco.
FEN `W:WK30:B10,K12,K18,20,K26,K27`
```
- . - . - . - .
. - . - . - . -
- . b . - . B .
. - . - . - . -
- . B . - . b .
. - . - . - . -
- . B . B . - .
. - . W . - . -
```
Sequenze complete:
- A = `30x21x14x5`: prende 26 (dama), 18 (dama), 10. V = 110;
- B = `30x23x16x7`: prende 27 (dama), 20, 12 (dama). V = 101.

Le due hanno N=3, Q=1, D=2, e la prima dama è al passo 1 in entrambe.
**Legali secondo questo documento (1):** `30x21x14x5`.
Con l'interpretazione "conta solo la prima dama" (pydraughts) sarebbero legali entrambe. Questo esempio è il test che separa le due interpretazioni (9.1).

### E9. R3 prima di R4: più dame contano più di una dama incontrata prima

Bianco: dama 30. Nero: pedine 12, 20, 26; dame 10, 18, 27. Muove il Bianco.
FEN `W:WK30:BK10,12,K18,20,26,K27`
```
- . - . - . - .
. - . - . - . -
- . B . - . b .
. - . - . - . -
- . B . - . b .
. - . - . - . -
- . b . B . - .
. - . W . - . -
```
Sequenze complete:
- A = `30x21x14x5`: prende 26, 18 (dama), 10 (dama). D = 2, V = 011;
- B = `30x23x16x7`: prende 27 (dama), 20, 12. D = 1, V = 100.

Vince A per R3, anche se B prende una dama al primo passo.
**Legali (1):** `30x21x14x5`.

### E10. R5: dopo tutte le regole resta la scelta libera (diagramma di F1, 1.1.6.10)

Bianco: dama 31. Nero: pedine 18, 20; dame 27, 28. Muove il Bianco.
FEN `W:WK31:B18,20,K27,K28`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . b . - . b .
. - . - . - . -
- . - . B . B .
. - . - . W . -
```
Sequenze complete: `31x22x13` (27 dama, 18) e `31x24x15` (28 dama, 20). Entrambe hanno K = (2, 1, 1, 10).
**Legali (2):** `31x22x13`, `31x24x15`.

### E11. La pedina non può prendere la dama

Bianco: pedina 22. Nero: dama 18.
FEN (muove il Bianco) `W:W22:BK18`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . B . - . - .
. - . w . - . -
- . - . - . - .
. - . - . - . -
```
- **E11a, muove il Bianco.** La pedina 22 non può saltare la dama 18, anche se la casella 13 è libera. Non ci sono prese, quindi valgono le mosse semplici. La casella 18 è occupata.
  **Legali (1):** `22-19`.
- **E11b, stessa posizione ma muove il Nero** (FEN `B:W22:BK18`). La dama nera prende all'indietro, e la presa è obbligatoria.
  **Legali (1):** `18x27`.

### E12. Promozione durante una presa: la presa finisce

Bianco: pedina 10. Nero: pedine 6, 7. Muove il Bianco.
FEN `W:W10:B6,7`
```
- . - . - . - .
. - . b . b . -
- . w . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
```
`10x3` prende 6 e arriva sulla base del Nero. La pedina diventa dama e la presa termina. Da dama potrebbe saltare 7 atterrando in 12, ma non può farlo in questa mossa (1.1.6.5).
**Legali (1):** `10x3`. Posizione risultante: `B:WK3:B7`.

### E13. Presa di dama che torna alla casella di partenza; stessa posizione da due percorsi

Bianco: dama 27. Nero: pedine 1, 14, 15, 22; dama 23. Muove il Bianco.
FEN `W:WK27:B1,14,15,22,K23`
```
b . - . - . - .
. - . - . - . -
- . - . - . - .
. - . b . b . -
- . - . - . - .
. - . b . B . -
- . - . W . - .
. - . - . - . -
```
Sequenze complete con 4 prese, che sono il massimo:
- P1 = `27x20x11x18x27`: prende 23 (dama), 15, 14, 22. V = 1000;
- P2 = `27x18x11x20x27`: prende 22, 14, 15, 23 (dama). V = 0001.

Sono lo stesso anello percorso nei due sensi. Il percorso da eseguire è P1 (R4), ma la posizione risultante è la stessa per entrambi: dama bianca in 27, resta solo la pedina nera in 1.
**Successori legali (1 posizione):** `B:WK27:B1`, con percorso `27x20x11x18x27`.
Errore tipico da intercettare: un generatore che tiene occupata la casella di partenza trova solo prese da 3 pezzi, ad esempio `27x20x11x18`.

### E14. Presa di dama che passa dalla casella di partenza e prosegue

Bianco: dama 22. Nero: pedine 4, 10, 11, 18, 19, 26. Muove il Bianco.
FEN `W:WK22:B4,10,11,18,19,26`
```
- . - . - . b .
. - . - . - . -
- . b . b . - .
. - . - . - . -
- . b . b . - .
. - . W . - . -
- . b . - . - .
. - . - . - . -
```
Sequenze complete:
- `22x29` (26): N=1;
- T1 = `22x13x6x15x22x29`: prende 18, 10, 11, 19, 26. N=5;
- T2 = `22x15x6x13x22x29`: prende 19, 11, 10, 18, 26. N=5.

T1 e T2 hanno la stessa chiave e danno la stessa posizione.
**Successori legali (1 posizione):** `B:WK29:B4`.

### E15. Nessuna mossa legale: chi è al tratto perde

- **E15a.** Bianco: pedina 30. Nero: dame 26, 27. Muove il Bianco. FEN `W:W30:BK26,K27`
  ```
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . - . - . -
  - . B . B . - .
  . - . w . - . -
  ```
  Le caselle 21 e 23 sono libere, ma la pedina non può prendere dame e le due caselle in avanti sono occupate. **Legali: nessuna.** Il Bianco perde.
- **E15b.** Bianco: pedina 29. Nero: pedine 22, 25, 26. Muove il Bianco. FEN `W:W29:B22,25,26`
  ```
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . b . - . -
  b . b . - . - .
  . w . - . - . -
  ```
  Saltando 25 si uscirebbe dalla damiera. Saltando 26 si atterrerebbe in 22, che è occupata. **Legali: nessuna.** Il Bianco perde.

### E16. Presa multipla del Nero (direzione "in avanti" verso il basso)

Bianco: pedine 14, 15, 23. Nero: pedina 11. Muove il Nero.
FEN `B:W14,15,23:B11`
```
- . - . - . - .
. - . - . - . -
- . - . b . - .
. - . w . w . -
- . - . - . - .
. - . - . w . -
- . - . - . - .
. - . - . - . -
```
Sequenze complete: `11x18` (14), N=1; `11x20x27` (15, 23), N=2.
**Legali (1):** `11x20x27`.

---

## 9. Ambiguità e punti da verificare

### 9.1 R4 con più di una dama (aperto: decide il confronto con Kingsrow)

Il testo FID 2025 non definisce in modo formale il confronto tra sequenze che hanno più di una dama.

- **Scelta di questo documento:** confronto lessicografico di V (5.2, R4). È sostenuto dal plurale del testo 2025 e dal caso esplicito della Treccani 1931 (F3: KKp prevale su KpK).
- **Alternativa:** si confronta solo l'indice della prima dama. Così fa pydraughts (F8, righe 538–562, verificato sul codice). Wikipedia EN e F9 dicono soltanto "wherever the king occurs first" e non escludono né l'una né l'altra lettura.
- Come Kingsrow tratti il caso **non è documentato** in nessuna fonte che ho trovato. L'esempio E8 è il test che separa le due regole: va verificato con Kingsrow, ad esempio caricando la FEN in CheckerBoard o con il confronto esaustivo sul database (fase 2). Se Kingsrow usasse l'altra regola, il database risponderebbe a un gioco leggermente diverso: va deciso prima di usarlo come base fidata.

### 9.2 Casella di partenza libera durante la presa

La FID richiede che le caselle di atterraggio siano "libere" (1.1.5.6–1.1.5.9) e permette di "passare varie volte su una stessa casella libera" (1.1.6.4). Non dice in modo esplicito che la casella di partenza diventa libera appena il pezzo la lascia. Questo documento la considera libera: il pezzo non c'è più, ed è anche la prassi delle implementazioni che ho visto. Esempi E13 ed E14. Da confermare con Kingsrow.

### 9.3 Identità delle mosse

La FID non definisce quando due prese sono "la stessa mossa". Distingue i percorsi solo per la trascrizione (1.1.12.2 d) e per l'obbligo di eseguire il percorso giusto (1.1.6.9). Per il valore teorico conta solo la posizione risultante (5.5). Bisogna però applicare le priorità alle sequenze **prima** di raggruppare per posizione.

### 9.4 Significato di "pezzi di maggior valore" in 1.1.6.8

È letto come "più dame prese". A parità di numero di pezzi presi, massimizzare il valore totale equivale a massimizzare il numero di dame. Wikipedia EN dice "the greatest number of kings possible". Non vedo ambiguità reale.

### 9.5 Regola di R1 "col pezzo che ha il maggior numero"

È letta come massimo su tutte le sequenze di tutti i pezzi, non "si sceglie il pezzo e poi una sua sequenza qualsiasi". È sostenuta da 1.1.8.1, punto 9, e dalla Treccani ("prendere il maggior numero di pezzi col pezzo maggiore").

### 9.6 Formati di Kingsrow e CheckerBoard

- Che numerazione e colori coincidano con la FID è dedotto con forte evidenza (7.2), ma non da una documentazione esplicita di CheckerBoard. Andrebbe confermato in fase 2 con poche posizioni note.
- Non ho verificato come CheckerBoard scrive le prese multiple in PDN (solo partenza e arrivo, oppure tutte le caselle) né se accetta FEN con una lista vuota.
- Non ho letto la definizione formale della FEN nello standard PDN 3.0, solo la pagina del GameType. Il formato in 7.3 è quello osservato nei file.

### 9.7 Fonti secondarie in disaccordo con la FID (da non seguire)

- F9 dice che l'angolo scuro è in basso a sinistra: è sbagliato (vedi 2.1).
- Wikipedia IT dà il 1936 come anno di abolizione del "soffio", altre fonti il 1934. Per il progetto è irrilevante: la presa è obbligatoria e il "soffio" non esiste nel regolamento attuale.

### 9.8 Regole di patta

Il regolamento vigente (F1) e quello precedente (F2) differiscono su ripetizione e conteggio delle mosse (6.2). Per il progetto è irrilevante (DESIGN.md 2.1).
