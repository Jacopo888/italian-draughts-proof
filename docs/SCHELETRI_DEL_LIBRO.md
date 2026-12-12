# Quale scheletro del libro lascia meno lavoro

Registro del lavoro «scheletri» (copia `libro/scheletri`, 16 novembre 2026). Segue
`docs/USCITE_DAL_LIBRO.md`. Sezioni 1–8: analisi locale su dati già calcolati. Sezione 9: il
campione di conferma, approvato dal coordinatore e lanciato (lavori 36946, …). Il libro non entra
mai in una prova: qui serve solo a scegliere quali posizioni dimostrare.

> **Aggiornamento dopo il campione di conferma e il confronto a pari tetto (sezioni 9 e 10).**
> L'ipotesi di trasferimento **non regge**: le uscite nuove dello scheletro a costo minimo sono
> molto più dure di quelle dello scheletro attuale a pari strato. Nessuna sconfitta su 894 risolte.
> A pari tetto della tabella (4 096 MiB, sezione 10) le uscite oltre 10⁸ attese sono: **Bianco 409
> (278–643) contro 1 125 (548–2 741) dello scheletro attuale; Nero 1 171 (857–1 603) contro 2 114
> (904–6 703)**: 2,8 e 1,8 volte meno, non 15–20. Decisione (regola fissata prima, 10.2): **Bianco:
> dimostrare lo scheletro a costo minimo chiuso −3. Nero: restare sullo scheletro attuale.** I
> conteggi delle sezioni 1–8 restano veri; i loro costi vanno letti con le sezioni 9 e 10.

## La domanda

Lo scheletro di prova di X («X non perde») segue il libro: nei nodi di X **una** figlia del
libro, nei nodi dell'avversario **tutte** le risposte legali. Si esce dal libro in due modi: A
(una risposta dell'avversario che il libro non ha) e B (X al tratto senza figlie nel libro). Lo
scheletro è dimostrato quando lo è ogni uscita.

Oggi nei nodi di X si sceglie la figlia con il punteggio migliore per X. È la regola della forza
di gioco, non del costo della prova. Domanda del responsabile: **quale regola di scelta lascia
meno lavoro?** In particolare: conviene scegliere la linea che semplifica prima?

## In breve

- **Sì, e di molto.** Lo scheletro **a costo minimo** (programmazione dinamica sul grafo del
  libro, sezione 1.5), con il pavimento di affidabilità **chiuso a −3**, ha:
  - Bianco: **2 097 uscite** invece di 25 501 (12 volte meno); **201 sopra i 20 pezzi** invece di
    3 489 (17 volte meno); **≈ 40 uscite dure attese** invece di ≈ 600 (15 volte meno).
  - Nero: **3 912 uscite** invece di 64 651 (17 volte meno); **387 sopra i 20 pezzi** invece di
    9 461 (24 volte meno); **≈ 39 uscite dure attese** invece di ≈ 770 (20 volte meno).
- **Il prezzo in affidabilità è nullo, anzi negativo, secondo il punteggio del libro.** Con il
  pavimento chiuso nessuna posizione di X nello scheletro ha un punteggio sotto −3 (Bianco: la
  peggiore è −3; Nero: −2). Lo scheletro attuale passa per posizioni di X a −16 (Bianco) e −26
  (Nero). Il prezzo vero è un altro: X rinuncia spesso a linee migliori (in 1 nodo di X su 7–8,
  di solito +1 → −1; nel caso peggiore una figlia più bassa di 69 (Bianco) e 201 (Nero) centesimi
  di pedina, sempre ≥ −3). Per
  «X non perde» non conta; per una prova di vittoria sì.
- **Che cosa è robusto e che cosa no.** I conteggi (uscite, pezzi, tipo) non dipendono da
  nessuna ipotesi. I costi sì: sono misurati sulle uscite dello scheletro attuale e qui sono
  applicati a uscite in gran parte **nuove** (84% per il Bianco, 97% per il Nero). Il vantaggio
  regge anche se le nuove uscite fossero 15 (Bianco) o 19 (Nero) volte più spesso «dure» di
  quelle misurate: margine ampio, ma da confermare (sezione 6).
- **La scelta non dipende dal costo delle uscite dure.** Da 10¹⁰ a 10¹² espansioni per uscita
  dura lo scheletro a costo minimo è lo stesso (Bianco identico; Nero cambia 20 uscite su 3 900).
  Il costo è dominato dal numero atteso di uscite oltre 10⁸, e la programmazione dinamica
  minimizza di fatto quello.
- **Le regole semplici aiutano meno.** La migliore senza modello di costo è «minimax18» (la linea
  che X può forzare, dentro il libro, verso ≤ 18 pezzi): 14 900 uscite per il Bianco (480 sopra i
  20) e 18 700–23 000 per il Nero (500–1 500 sopra i 20), ma con posizioni di X fino a −24 e −48.
  «L'avversario deve prendere» dimezza le uscite sopra i 20 pezzi del Nero e le divide per 10 per
  il Bianco. «X prende subito» non cambia nulla (sezione 3). La difficoltà di Gilbert nelle prime
  tre semimosse peggiora sempre.
- **Raccomandazione**: lo scheletro a costo minimo con pavimento chiuso −3, dopo un campione di
  conferma di 1 476 lavori singoli sulle sue uscite nuove (sezione 7). Nessun lavoro lanciato.

## 1. Le regole, definite con precisione

Notazione: «punteggio visto da X» = punteggio di Kingsrow con il segno di X (positivo = buono per
X). Nel nodo u di X con figlie del libro F(u), `migliore` = la figlia con il punteggio più alto
per X (a pari merito l'indice più basso: la regola di oggi).

**Figlie ammesse** con margine D e pavimento P: le figlie con punteggio visto da X ≥ max(P,
migliore − D). Se nessuna arriva al pavimento, si prende `migliore` (pavimento **aperto**). Il
pavimento **chiuso** (solo per il costo minimo, 1.5) vieta invece il nodo: lo scheletro deve
evitarlo.

Fra le ammesse ogni regola prende la figlia con la chiave più bassa; a pari chiave il punteggio
migliore, poi l'indice. D ∈ {0, 10, 20, 40, 80, «pav» = nessun margine}, P ∈ {−3, −10, −30}.

1. **base**: `migliore`. Deve riprodurre i conteggi pubblicati.
2. **presa_x** («X prende subito»): meno pezzi dopo la mossa di X.
3. **forza** («l'avversario deve prendere»): prima le figlie in cui l'avversario ha una presa.
4. **presa_o_forza** (regola c della domanda): prima le figlie in cui X prende o l'avversario deve
   prendere, poi meno pezzi.
5. **forzata**: meno pezzi dopo la sequenza forzata: si segue la figlia finché chi muove ha una
   sola mossa legale e il suo risultato è nel libro (al più 12 semimosse).
6. **dist18**: distanza più corta nel libro (lungo qualsiasi linea, mosse di entrambi) da una
   posizione con ≤ 18 pezzi.
7. **minimax18**: semimosse che X può *forzare* dentro il libro per arrivare a ≤ 18 pezzi: 0 se ci
   è; nei nodi di X 1 + minimo sulle figlie che superano il pavimento (o `migliore`); nei nodi
   dell'avversario 1 + massimo sulle sue figlie del libro (le risposte fuori dal libro sono uscite e
   non contano); foglie e ripetizioni = 999.
8. **gilbert+R**: nelle prime tre semimosse la scelta di `libro.py aperture` con la difficoltà di
   Gilbert (Bianco: prima mossa con la somma minima, terza mossa con la difficoltà minima; Nero:
   risposta con il massimo e poi la somma minimi), fra le figlie che superano il pavimento; sotto,
   la regola R (base, presa_o_forza D 40, minimax18 D 40, costo minimo).
9. **costo minimo** (sezione 1.5).

Fra le definizioni di «semplifica» i dati sostengono queste: la presa è nel grafo (meno pezzi),
l'obbligo di presa si calcola dalla posizione, la sequenza forzata dal numero di mosse legali
(colonna del grafo). Non c'è un dato del libro su «quanto è facile» una linea oltre a questi.

### 1.5 Lo scheletro a costo minimo

Programmazione dinamica sul grafo del libro, dall'inizio:

- costo(nodo di X con figlie) = minimo sulle figlie ammesse (pavimento P, nessun margine);
- costo(nodo di X senza figlie) = costo atteso di un'uscita B (pezzi, presa di X);
- costo(nodo dell'avversario) = somma sulle risposte del libro del costo della figlia + somma sulle
  risposte fuori dal libro del costo atteso di un'uscita A (pezzi dopo la risposta, presa di X).

Costo atteso di un'uscita della cella c (obiettivo × strato di pezzi × tipo, e presa di X dove i
dati bastano, 2): `m_c + p_c · (10⁸ + q · 6,3·10⁸ + (1 − q) · H)`, con m_c = espansioni medie
dei risolti nel lavoro singolo (non risolti contati 0), p_c = frazione non risolta a 10⁸, q = 8/11
la frazione chiusa dal gestore (USCITE §5, costo medio 6,3·10⁸), H = costo di un'uscita dura,
parametro: 10¹⁰, 3·10¹⁰, 10¹¹, 3·10¹¹, 10¹². Le uscite con ≤ 10 pezzi costano 0 (database).

**Trasposizioni.** Il libro è un grafo con trasposizioni. La programmazione dinamica somma
sull'albero srotolato: una posizione raggiunta da due genitori è pagata due volte. È
un'approssimazione **solo per scegliere**. Lo scheletro scelto è poi ricostruito e valutato
esattamente: uscite contate una volta per posizione (impronta di 64 bit del FEN), costo sommato
sulle uscite distinte. Il doppio conteggio della programmazione dinamica rispetto alla
valutazione esatta è del 17% (Bianco) e del 34% (Nero): la scelta può essere leggermente
sbagliata dove due figlie hanno costi vicini, non di più.

**Ripetizioni.** Una figlia ancora sulla pila della visita (un ciclo, possibile solo con le dame)
costa 0 nella programmazione dinamica. Negli scheletri scelti non c'è nessun ciclo (controllato:
0 archi all'indietro in tutti gli scheletri della sezione 5).

**Pavimento aperto e chiuso.** Con il pavimento aperto (come le altre regole) X sceglie una figlia
≥ P, ma l'avversario può poi portarlo, con risposte del libro, in posizioni dove tutte le figlie
di X sono sotto P: lo scheletro a costo minimo ci passa (Bianco P −3: una posizione a −38; P −30:
−246, cioè una posizione persa per il libro). Il pavimento chiuso lo vieta: un nodo di X con tutte
le figlie sotto P, o una foglia di X sotto P, costa infinito.

## 2. La base riproduce i conteggi pubblicati

`scheletri.py confronta --verifica-base` costruisce lo scheletro di base e confronta le uscite
con `_libro_carico/uscite.tsv` (stesso FEN, stesso tipo, stessi pezzi, stessa presa di X):

| | Bianco | Nero |
|---|---:|---:|
| uscite distinte | **25 501** (24 207 A + 1 294 B) | **64 651** (60 889 A + 3 762 B) |
| archi A | 24 827 | 62 615 |
| posizioni del libro nello scheletro | 12 728 | 34 077 |
| identiche a `uscite.tsv` | sì | sì |

Le risposte fuori dal libro sono state calcolate una volta per tutte le 1 170 964 posizioni del
libro che ne hanno (7 925 953 risposte, generatore di riferimento `ref/`, 32 minuti a priorità
bassa, file incrementale). Il test veloce di presa usato al loro posto è stato confrontato con
`ref/` su 27 108 posizioni: 0 differenze.

## 3. Il modello di costo

Dai lavori singoli di USCITE §3 (36863, 36874, tetto della tabella 1 024 MiB): per ogni cella
obiettivo × strato × tipo, n, risolti, somma delle espansioni dei risolti. **Presa di X**: la cella
si divide in «X deve prendere» / «no» solo dove entrambe le metà hanno almeno 15 posizioni (W
17-18, 19-20, 21-22, 23-24 A; B 15-16, 17-18, 19-20, 21-22 A; altrove i dati non bastano). Celle
mai misurate (Bianco, B a 23-24) prendono la cella dell'altro obiettivo. Gli intervalli sono come in
USCITE §4: somma degli estremi delle celle (bootstrap della media, Wilson per la frazione oltre
10⁸, 43–90% per il gestore): prudenti.

Con la divisione per presa il modello dà alla base 2 191 uscite oltre 10⁸ per il Bianco e 2 811 per
il Nero (pubblicato senza divisione: 2 100 e 2 950). Senza divisione gli scheletri raccomandati
cambiano di 0–3 uscite oltre 10⁸ (colonna nella tabella 5.2).

**Avvertenza che vale per ogni numero di costo di questo documento**: i costi per cella sono
misurati sulle uscite dello **scheletro attuale**. Applicarli alle uscite di un altro scheletro
presume che, a pari pezzi, tipo e presa, un'uscita costi lo stesso. Una linea scelta per
semplificare può avere uscite di natura diversa (sezione 6).

## 4. Che cosa fanno le regole semplici

- **presa_x non cambia nulla**, a ogni margine e pavimento: la presa è obbligatoria e, con la
  regola della presa maggiore, tutte le mosse legali di X in quella posizione prendono lo stesso
  numero di pezzi. La chiave non distingue mai due figlie.
- **D = 0 cambia già qualcosa** (forza: 24 655 uscite invece di 25 501 per il Bianco): i pari
  merito sono frequenti, perché più del 95% dei punteggi è ±1.
- **forza / presa_o_forza** (le due sono quasi identiche): con D 20–40 e P −3 le uscite sopra i 20
  pezzi passano da 3 489 a 333 (Bianco) e da 9 461 a 3 266–3 421 (Nero). Con il pavimento −30 e
  nessun margine la regola entra in linee peggiori (posizioni di X a −136, −192, −276) senza
  guadagno.
- **forzata** e **dist18** non servono: dist18 aumenta le uscite (fino a 57 000 per il Bianco).
  La distanza «lungo qualsiasi linea» premia linee dove è l'avversario a dover collaborare.
- **minimax18** è la migliore regola senza modello: tiene conto che l'avversario sceglie.
- **gilbert** peggiora sempre: le aperture di Gilbert meno «difficili» portano a più uscite (base
  con Gilbert: 39 985 e 77 328). La difficoltà di Gilbert misura lo squilibrio del gioco, non il
  costo della prova.

## 5. Le tabelle

Colonne: uscite distinte (A / B); per fascia di pezzi della posizione da dimostrare; **> 20** = 21–24
pezzi; «X prende» = quota di uscite in cui X deve prendere subito; «nodi di X con perdita» = nodi
di X dello scheletro in cui la figlia scelta ha un punteggio più basso della migliore, sul totale;
«perdita» in centesimi di pedina; «scelta peggiore» = il punteggio più basso (visto da X) di una
figlia scelta; «ply» delle uscite; «in comune con la base» = uscite che sono anche uscite dello
scheletro attuale. D = margine, F = pavimento («pav» = nessun margine). costo = costo minimo con
pavimento aperto, chiuso = con pavimento chiuso, entrambi a H = 10¹¹ (a ogni H gli stessi, 5.3).

### 5.1 Il Bianco non perde

| regola | D | F | uscite (A / B) | ≤16 | 17-18 | 19-20 | 21-22 | 23-24 | **>20** | X prende | nodi di X con perdita | perdita med / max | scelta peggiore | ply q1/med/q3 | pos. libro | in comune con la base |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---:|---:|
| base | - | - | 25 501 (24 207 / 1 294) | 2 491 | 10 863 | 8 658 | 3 384 | 105 | **3 489** | 50% | 0 / 5 824 | 0 / 0 | −16 | 16/18/20 | 12 728 | 25 501 |
| presa_x | ogni | ogni | = base | | | | | | **3 489** | | 0 | | | | | |
| forza | 20 | −3 | 19 183 (18 052 / 1 131) | 3 155 | 9 836 | 5 859 | 277 | 56 | **333** | 45% | 87 / 4 204 | 2 / 19 | −48 | 16/18/20 | 9 403 | 4 092 |
| forza | pav | −10 | 32 296 (30 380 / 1 916) | 5 209 | 16 582 | 9 018 | 1 487 | 0 | **1 487** | 45% | 114 / 7 394 | 2 / 19 | −136 | 16/18/20 | 16 426 | 2 759 |
| presa_o_forza | 40 | −3 | 19 243 (18 111 / 1 132) | 3 121 | 9 912 | 5 877 | 277 | 56 | **333** | 46% | 87 / 4 214 | 2 / 19 | −48 | 16/18/20 | 9 423 | 4 117 |
| presa_o_forza | pav | −30 | 28 000 (26 290 / 1 710) | 4 893 | 15 059 | 7 141 | 907 | 0 | **907** | 44% | 108 / 6 337 | 2 / 19 | −192 | 16/18/20 | 14 137 | 2 784 |
| forzata | 0 | −3 | 21 066 (19 983 / 1 083) | 2 455 | 9 786 | 6 390 | 2 314 | 121 | **2 435** | 48% | 0 / 4 947 | 0 / 0 | −16 | 16/18/20 | 10 823 | 17 645 |
| forzata | 40 | −3 | 26 231 (24 671 / 1 560) | 3 690 | 11 985 | 9 307 | 1 177 | 72 | **1 249** | 46% | 107 / 6 088 | 2 / 19 | −48 | 16/18/20 | 13 535 | 4 763 |
| dist18 | 40 | −3 | 44 888 (42 327 / 2 561) | 6 500 | 28 105 | 7 546 | 2 516 | 221 | **2 737** | 46% | 193 / 9 990 | 2 / 39 | −48 | 16/18/20 | 22 119 | 7 329 |
| minimax18 | 10 | −3 | 14 605 (13 954 / 651) | 2 487 | 10 790 | 638 | 543 | 147 | **690** | 45% | 76 / 2 909 | 2 / 9 | −24 | 16/18/20 | 6 375 | 5 299 |
| minimax18 | 40 | −3 | 14 914 (14 143 / 771) | 2 781 | 11 156 | 497 | 327 | 153 | **480** | 44% | 76 / 2 955 | 2 / 39 | −24 | 16/18/20 | 6 585 | 4 873 |
| minimax18 | 40 | −10 | 14 187 (13 470 / 717) | 2 953 | 10 452 | 321 | 316 | 145 | **461** | 44% | 73 / 2 794 | 2 / 39 | −24 | 16/18/20 | 6 218 | 4 533 |
| minimax18 | 40 | −30 | 13 739 (12 999 / 740) | 2 837 | 10 141 | 294 | 322 | 145 | **467** | 43% | 73 / 2 754 | 2 / 39 | −28 | 16/18/20 | 6 157 | 4 524 |
| gilbert+base | - | −3 | 39 985 (37 503 / 2 482) | 4 026 | 18 892 | 12 884 | 3 827 | 356 | **4 183** | 48% | 2 / 9 202 | 7 / 7 | −82 | 16/18/20 | 20 546 | 14 110 |
| gilbert+presa_o_forza | 40 | −3 | 23 404 (21 927 / 1 477) | 3 771 | 12 857 | 6 207 | 469 | 100 | **569** | 45% | 97 / 5 278 | 2 / 39 | −50 | 16/18/20 | 11 859 | 1 766 |
| gilbert+minimax18 | 40 | −3 | 21 152 (19 861 / 1 291) | 3 850 | 15 247 | 1 256 | 577 | 222 | **799** | 43% | 109 / 4 298 | 2 / 35 | −42 | 16/18/20 | 9 727 | 4 084 |
| costo (aperto) | pav | −3 | 2 471 (2 335 / 136) | 567 | 1 319 | 436 | 125 | 24 | **149** | 40% | 65 / 641 | 2 / 69 | −38 | 14/16/18 | 1 408 | 230 |
| costo (aperto) | pav | −10 | 2 058 (1 930 / 128) | 442 | 1 120 | 404 | 68 | 24 | **92** | 40% | 65 / 533 | 2 / 69 | −38 | 14/16/18 | 1 184 | 221 |
| costo (aperto) | pav | −30 | 1 478 (1 396 / 82) | 357 | 749 | 262 | 86 | 24 | **110** | 38% | 55 / 378 | 2 / 69 | −246 | 14/16/18 | 834 | 210 |
| gilbert+costo | pav | −3 | 3 388 (3 202 / 186) | 847 | 1 823 | 553 | 127 | 38 | **165** | 40% | 89 / 854 | 2 / 69 | −38 | 14/16/18 | 1 876 | 87 |
| **chiuso** | pav | **−3** | **2 097** (1 991 / 106) | 491 | 1 059 | 346 | 149 | 52 | **201** | 40% | 66 / 540 | 2 / 69 | **−3** | 14/16/18 | 1 176 | 329 |
| chiuso | pav | −10 | 2 058 (1 930 / 128) | 442 | 1 120 | 404 | 68 | 24 | **92** | 40% | 66 / 533 | 2 / 69 | −8 | 14/16/18 | 1 184 | 221 |
| chiuso | pav | −30 | 1 911 (1 788 / 123) | 423 | 1 029 | 367 | 68 | 24 | **92** | 40% | 65 / 490 | 2 / 69 | −12 | 14/16/18 | 1 094 | 210 |

Costo stimato (**misurato sulle uscite dello scheletro attuale: per gli altri scheletri vale solo
se il costo per cella si trasferisce**, sezione 6). «dure» = oltre 10⁸ e non chiuse dal gestore in
11 minuti.

| regola | D | F | parte risolta, espansioni (IC) | uscite oltre 10⁸ (IC) | uscite dure (IC) | totale atteso a H = 10¹⁰ / 10¹¹ / 10¹² |
|---|---|---|---|---|---|---|
| base | - | - | 9,0·10¹⁰ (3,7–15·10¹⁰) | **2 191** (794–6 731) | **597** (79–3 837) | 7,3·10¹² / 6,1·10¹³ / 6,0·10¹⁴ |
| forza | 20 | −3 | 6,0·10¹⁰ (2,5–10·10¹⁰) | **1 057** (320–4 287) | **288** (32–2 444) | 3,5·10¹² / 2,9·10¹³ / 2,9·10¹⁴ |
| presa_o_forza | 40 | −3 | 6,0·10¹⁰ (2,5–10·10¹⁰) | **1 060** (321–4 303) | **289** (32–2 453) | 3,5·10¹² / 3,0·10¹³ / 2,9·10¹⁴ |
| forzata | 0 | −3 | 7,3·10¹⁰ (3,0–12·10¹⁰) | **1 666** (601–5 359) | **454** (60–3 054) | 5,5·10¹² / 4,6·10¹³ / 4,6·10¹⁴ |
| dist18 | 40 | −3 | 1,5·10¹¹ (0,6–2,5·10¹¹) | **2 477** (821–10 034) | **675** (82–5 719) | 8,3·10¹² / 6,9·10¹³ / 6,8·10¹⁴ |
| minimax18 | 40 | −3 | 4,7·10¹⁰ (2,1–7,9·10¹⁰) | **599** (197–3 006) | **163** (20–1 714) | 2,0·10¹² / 1,7·10¹³ / 1,6·10¹⁴ |
| minimax18 | 40 | −10 | 4,5·10¹⁰ (1,9–7,5·10¹⁰) | **552** (182–2 824) | **151** (18–1 609) | 1,9·10¹² / 1,5·10¹³ / 1,5·10¹⁴ |
| gilbert+base | - | −3 | 1,4·10¹¹ (0,6–2,4·10¹¹) | **3 220** (1 180–10 251) | **878** (118–5 843) | 1,1·10¹³ / 9,0·10¹³ / 8,8·10¹⁴ |
| gilbert+minimax18 | 40 | −3 | 6,9·10¹⁰ (3,0–11·10¹⁰) | **914** (308–4 346) | **249** (31–2 477) | 3,1·10¹² / 2,6·10¹³ / 2,5·10¹⁴ |
| costo (aperto) | pav | −3 | 8,3·10⁹ (3,5–14·10⁹) | **136** (49–539) | **37** (5–307) | 4,6·10¹¹ / 3,8·10¹² / 3,7·10¹³ |
| gilbert+costo | pav | −3 | 1,1·10¹⁰ (0,5–1,9·10¹⁰) | **174** (62–720) | **48** (6–410) | 5,8·10¹¹ / 4,9·10¹² / 4,8·10¹³ |
| **chiuso** | pav | **−3** | 7,1·10⁹ (3,0–12·10⁹) | **147** (62–489) | **40** (6–279) | 4,9·10¹¹ / 4,1·10¹² / 4,0·10¹³ |
| chiuso | pav | −10 | 6,8·10⁹ (2,9–12·10⁹) | **112** (40–448) | **31** (4–255) | 3,8·10¹¹ / 3,1·10¹² / 3,1·10¹³ |
| chiuso | pav | −30 | 6,4·10⁹ (2,7–11·10⁹) | **107** (39–418) | **29** (4–238) | 3,6·10¹¹ / 3,0·10¹² / 2,9·10¹³ |

### 5.2 Il Nero non perde

| regola | D | F | uscite (A / B) | ≤16 | 17-18 | 19-20 | 21-22 | 23-24 | **>20** | X prende | nodi di X con perdita | perdita med / max | scelta peggiore | ply q1/med/q3 | pos. libro | in comune con la base |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---:|---:|
| base | - | - | 64 651 (60 889 / 3 762) | 8 132 | 21 451 | 25 607 | 8 359 | 1 102 | **9 461** | 50% | 0 / 15 440 | 0 / 0 | −26 | 17/19/21 | 34 077 | 64 651 |
| presa_x | ogni | ogni | = base | | | | | | **9 461** | | 0 | | | | | |
| forza | 20 | −3 | 35 770 (33 699 / 2 071) | 5 611 | 14 581 | 12 157 | 2 899 | 522 | **3 421** | 47% | 210 / 8 514 | 2 / 20 | −46 | 17/19/21 | 18 839 | 15 500 |
| forza | pav | −10 | 31 702 (29 712 / 1 990) | 5 500 | 14 571 | 9 478 | 1 880 | 273 | **2 153** | 46% | 192 / 7 402 | 2 / 303 | −46 | 17/19/21 | 16 590 | 9 096 |
| presa_o_forza | 40 | −3 | 35 476 (33 397 / 2 079) | 5 400 | 14 628 | 12 182 | 2 744 | 522 | **3 266** | 47% | 207 / 8 472 | 2 / 27 | −46 | 17/19/21 | 18 761 | 15 060 |
| presa_o_forza | pav | −30 | 39 640 (37 032 / 2 608) | 7 645 | 18 750 | 12 156 | 1 089 | 0 | **1 089** | 45% | 191 / 9 330 | 2 / 27 | −276 | 17/19/19 | 20 927 | 2 821 |
| forzata | 0 | −3 | 55 617 (52 458 / 3 159) | 8 300 | 19 506 | 19 970 | 6 915 | 926 | **7 841** | 49% | 0 / 13 557 | 0 / 0 | −46 | 17/19/21 | 29 853 | 46 352 |
| forzata | 40 | −3 | 40 650 (38 414 / 2 236) | 5 844 | 16 856 | 14 094 | 3 302 | 554 | **3 856** | 47% | 258 / 9 723 | 2 / 33 | −62 | 17/19/21 | 21 397 | 17 236 |
| dist18 | 40 | −3 | 58 441 (54 360 / 4 081) | 10 115 | 31 325 | 11 274 | 4 818 | 909 | **5 727** | 44% | 375 / 13 752 | 2 / 40 | −116 | 17/19/21 | 31 102 | 6 888 |
| minimax18 | 10 | −3 | 25 219 (23 510 / 1 709) | 5 640 | 15 201 | 2 220 | 1 892 | 266 | **2 158** | 43% | 164 / 5 243 | 2 / 9 | −48 | 15/17/19 | 12 053 | 7 608 |
| minimax18 | 40 | −3 | 23 024 (21 394 / 1 630) | 5 037 | 14 943 | 1 561 | 1 214 | 269 | **1 483** | 42% | 180 / 4 774 | 2 / 39 | −48 | 15/17/19 | 11 055 | 5 260 |
| minimax18 | 40 | −10 | 18 685 (17 391 / 1 294) | 4 719 | 12 964 | 486 | 359 | 157 | **516** | 41% | 142 / 3 700 | 2 / 40 | −48 | 15/17/19 | 8 572 | 1 119 |
| minimax18 | 40 | −30 | 18 255 (16 969 / 1 286) | 4 466 | 12 790 | 431 | 397 | 171 | **568** | 41% | 137 / 3 635 | 2 / 40 | −60 | 15/17/19 | 8 432 | 1 262 |
| gilbert+base | - | −3 | 77 328 (72 768 / 4 560) | 8 317 | 27 195 | 33 472 | 7 751 | 593 | **8 344** | 50% | 5 / 18 236 | 2 / 4 | −40 | 17/19/21 | 40 277 | 30 155 |
| gilbert+presa_o_forza | 40 | −3 | 39 011 (36 649 / 2 362) | 7 154 | 16 580 | 12 299 | 2 676 | 302 | **2 978** | 47% | 220 / 9 024 | 2 / 40 | −46 | 17/19/21 | 20 140 | 9 563 |
| gilbert+minimax18 | 40 | −3 | 33 484 (31 318 / 2 166) | 5 818 | 21 836 | 3 401 | 1 963 | 466 | **2 429** | 43% | 267 / 7 005 | 2 / 39 | −16 | 15/17/19 | 15 967 | 4 426 |
| costo (aperto) | pav | −3 | 3 805 (3 628 / 177) | 1 508 | 790 | 1 212 | 218 | 77 | **295** | 39% | 163 / 1 144 | 2 / 1 789 | −26 | 13/15/17 | 2 442 | 456 |
| costo (aperto) | pav | −10 | 3 609 (3 459 / 150) | 1 960 | 825 | 714 | 103 | 7 | **110** | 35% | 144 / 903 | 2 / 1 789 | −28 | 13/15/17 | 1 938 | 351 |
| costo (aperto) | pav | −30 | 2 012 (1 939 / 73) | 1 016 | 405 | 461 | 104 | 26 | **130** | 36% | 102 / 589 | 2 / 39 | −172 | 13/15/17 | 1 242 | 21 |
| gilbert+costo | pav | −3 | 6 812 (6 475 / 337) | 2 459 | 1 512 | 1 994 | 708 | 139 | **847** | 40% | 218 / 1 846 | 2 / 1 789 | −14 | 13/15/17 | 3 989 | 453 |
| **chiuso** | pav | **−3** | **3 912** (3 726 / 186) | 1 355 | 836 | 1 334 | 220 | 167 | **387** | 40% | 186 / 1 228 | 2 / 201 | **−2** | 13/15/17 | 2 613 | 121 |
| chiuso | pav | −10 | 3 642 (3 492 / 150) | 1 951 | 829 | 752 | 103 | 7 | **110** | 35% | 143 / 912 | 2 / 1 789 | −10 | 13/15/17 | 1 956 | 351 |
| chiuso | pav | −30 | 3 069 (2 943 / 126) | 1 626 | 646 | 651 | 131 | 15 | **146** | 35% | 146 / 822 | 2 / 1 789 | −28 | 13/15/17 | 1 753 | 322 |

(Perdita massima 1 789: il Nero lascia una figlia data +1 786 — una vittoria per Kingsrow — per
una data −3. Per «il Nero non perde» è indifferente.)

Costo stimato (stessa avvertenza: misurato sullo scheletro attuale).

| regola | D | F | parte risolta, espansioni (IC) | uscite oltre 10⁸ (IC) | uscite dure (IC) | totale atteso a H = 10¹⁰ / 10¹¹ / 10¹² |
|---|---|---|---|---|---|---|
| base | - | - | 1,9·10¹¹ (1,1–3,0·10¹¹) | **2 811** (952–11 823) | **767** (95–6 739) | 9,4·10¹² / 7,8·10¹³ / 7,7·10¹⁴ |
| forza | 20 | −3 | 9,5·10¹⁰ (5,1–15·10¹⁰) | **1 433** (463–6 653) | **391** (46–3 792) | 4,8·10¹² / 4,0·10¹³ / 3,9·10¹⁴ |
| presa_o_forza | 40 | −3 | 9,4·10¹⁰ (5,0–15·10¹⁰) | **1 417** (456–6 600) | **387** (46–3 762) | 4,8·10¹² / 4,0·10¹³ / 3,9·10¹⁴ |
| forzata | 0 | −3 | 1,6·10¹¹ (0,9–2,6·10¹¹) | **2 388** (811–10 297) | **651** (81–5 869) | 8,0·10¹² / 6,7·10¹³ / 6,5·10¹⁴ |
| dist18 | 40 | −3 | 1,5·10¹¹ (0,8–2,5·10¹¹) | **2 484** (805–11 631) | **677** (81–6 630) | 8,3·10¹² / 6,9·10¹³ / 6,8·10¹⁴ |
| minimax18 | 40 | −3 | 5,4·10¹⁰ (2,7–8,9·10¹⁰) | **916** (293–4 780) | **250** (29–2 724) | 3,1·10¹² / 2,6·10¹³ / 2,5·10¹⁴ |
| minimax18 | 40 | −10 | 3,9·10¹⁰ (1,8–6,6·10¹⁰) | **669** (201–3 899) | **183** (20–2 222) | 2,2·10¹² / 1,9·10¹³ / 1,8·10¹⁴ |
| gilbert+base | - | −3 | 2,1·10¹¹ (1,2–3,3·10¹¹) | **3 050** (939–13 784) | **832** (94–7 857) | 1,0·10¹³ / 8,5·10¹³ / 8,3·10¹⁴ |
| gilbert+minimax18 | 40 | −3 | 7,9·10¹⁰ (4,0–13·10¹⁰) | **1 417** (456–6 960) | **386** (46–3 967) | 4,7·10¹² / 4,0·10¹³ / 3,9·10¹⁴ |
| costo (aperto) | pav | −3 | 1,1·10¹⁰ (0,5–1,8·10¹⁰) | **114** (39–681) | **31** (4–388) | 3,8·10¹¹ / 3,2·10¹² / 3,1·10¹³ |
| gilbert+costo | pav | −3 | 2,1·10¹⁰ (1,0–3,5·10¹⁰) | **238** (86–1 254) | **65** (9–715) | 8,0·10¹¹ / 6,7·10¹² / 6,5·10¹³ |
| **chiuso** | pav | **−3** | 1,2·10¹⁰ (0,6–1,9·10¹⁰) | **145** (55–719) | **39** (6–410) | 4,9·10¹¹ / 4,0·10¹² / 4,0·10¹³ |
| chiuso | pav | −10 | 9,3·10⁹ (3,9–17·10⁹) | **75** (21–652) | **20** (2–372) | 2,6·10¹¹ / 2,1·10¹² / 2,0·10¹³ |
| chiuso | pav | −30 | 8,2·10⁹ (3,5–14·10⁹) | **67** (21–551) | **18** (2–314) | 2,3·10¹¹ / 1,9·10¹² / 1,8·10¹³ |

Senza la divisione per presa (3) gli scheletri chiusi hanno 147 / 114 / 107 (Bianco) e 148 / 75 /
69 (Nero) uscite oltre 10⁸: la divisione non cambia la conclusione.

Tutte le combinazioni (6 regole × 6 margini × 3 pavimenti × 2 obiettivi, più costo e Gilbert: 284 scheletri)
sono in `_libro/confronto.json` e `_libro/confronto.log`; le righe qui sono le più utili.

### 5.3 Sensibilità al costo di un'uscita dura

Uno scheletro a costo minimo per ciascun H (programmazione dinamica una volta per pavimento, tutti
gli H insieme):

| obiettivo, pavimento | H = 10¹⁰ | 3·10¹⁰ | 10¹¹ | 3·10¹¹ | 10¹² |
|---|---|---|---|---|---|
| Bianco, chiuso −3: uscite / > 20 / dure | 2 097 / 201 / 40 | = | = | = | = |
| Bianco, chiuso −3: totale atteso | 4,9·10¹¹ | 1,3·10¹² | 4,1·10¹² | 1,2·10¹³ | 4,0·10¹³ |
| Bianco, base: totale atteso | 7,3·10¹² | 1,9·10¹³ | 6,1·10¹³ | 1,8·10¹⁴ | 6,0·10¹⁴ |
| Nero, chiuso −3: uscite / > 20 / dure | 3 892 / 387 / 39 | 3 912 / 387 / 39 | = | = | = |
| Nero, chiuso −3: totale atteso | 4,9·10¹¹ | 1,3·10¹² | 4,0·10¹² | 1,2·10¹³ | 4,0·10¹³ |
| Nero, base: totale atteso | 9,4·10¹² | 2,5·10¹³ | 7,8·10¹³ | 2,3·10¹⁴ | 7,7·10¹⁴ |

Lo scheletro scelto non cambia (Nero: 20 uscite su 3 900 fra 10¹⁰ e 3·10¹⁰). La ragione: per ogni
H ≥ 10¹⁰ il termine p · H domina il costo di un'uscita di qualche ordine di grandezza, quindi
minimizzare il costo vuol dire minimizzare il numero atteso di uscite oltre 10⁸; H cambia solo la
scala. Lo stesso vale per il pavimento aperto (Bianco identico; Nero 3 619 → 3 805). Il rapporto
base / chiuso del totale è 15 (Bianco) e 19 (Nero) a ogni H.

## 6. Che cosa dipende dal trasferimento dei costi

**Non dipendono da nessuna ipotesi**: il numero di uscite, la loro divisione per pezzi, tipo e
presa, la profondità, le posizioni del libro, i punteggi (perdita, posizione peggiore). Quindi è un
fatto che lo scheletro chiuso −3 ha 201 + 387 uscite sopra i 20 pezzi contro 3 489 + 9 461, e 346
+ 1 334 a 19–20 contro 8 658 + 25 607.

**Dipendono dal trasferimento**: la parte risolta, le uscite oltre 10⁸, le dure, i totali, e la
scelta stessa della programmazione dinamica (che usa il modello).

Quanto sono diverse le uscite nuove (indizi a costo zero):

| | Bianco base | Bianco chiuso −3 | Nero base | Nero chiuso −3 |
|---|---:|---:|---:|---:|
| uscite che non sono uscite della base | – | 84% | – | 97% |
| X deve prendere subito | 50% | 40% | 50% | 40% |
| pedine non pari dopo la risposta (A) | 7,6% | 3,8% | 8,1% | 7,1% |
| con dame (A) | 0,5% | 0% | 2,6% | 0% |
| ply delle uscite, mediana | 18 | 16 | 19 | 15 |

Lettura: le linee scelte semplificano presto (uscite due–quattro semimosse prima, il 23% del
Bianco e il 35% del Nero con ≤ 16 pezzi contro il 10% e il 13%). Meno uscite «X deve prendere»
(che costano meno): il modello lo tiene in conto dove i dati lo permettono. Nessuna differenza
grossolana di materiale.

**Margine di sicurezza.** Lo scheletro chiuso resta migliore della base finché le sue uscite
non sono, a pari strato, più di **15 volte (Bianco) e 19 volte (Nero)** più spesso oltre 10⁸ di
quelle misurate. Basta che lo siano meno di 7–9 volte per avere ancora metà delle uscite dure
della base. Una differenza così grande non è plausibile per i soli pezzi e tipo, ma non è
misurata.

**Un rischio specifico della programmazione dinamica**: sceglie dove il modello dice «economico»,
anche dove lo dice per caso. Esempio: il Nero 15-16 A ha 0 non risolti su 40 nel campione, e lo
scheletro chiuso del Nero ha 1 126 uscite in quello strato. Se il vero tasso fosse il 3%, sono 34
uscite oltre 10⁸ in più. Il campione di conferma misura proprio questi strati.

## 7. Raccomandazione

**Lo scheletro a costo minimo con pavimento chiuso −3** (regola `chiuso_H1e+11_F-3`; a ogni H lo
stesso), per entrambi gli obiettivi:

- uscite sopra i 20 pezzi: **201 invece di 3 489** (Bianco), **387 invece di 9 461** (Nero);
- uscite oltre 10⁸ attese: **147 invece di 2 191**, **145 invece di 2 811**;
- uscite dure attese: **40 invece di 597**, **39 invece di 767** (intervalli 6–280 e 6–410 contro
  79–3 800 e 95–6 700);
- affidabilità: nessuna posizione di X sotto −3 nello scheletro (la base ne ha 2 e 11, fino a −16
  e −26). Con punteggio ≥ −3 X non ha mai perso nei 137 casi risolti di LIBRO_COME_GUIDA §2 (12–18
  pezzi; a 20+ pezzi è un'ipotesi, come per la base).

Il pavimento −10 dà ancora meno uscite sopra i 20 (92 e 110) e meno uscite dure (31 e 20), con 5 e
8 posizioni di X fra −10 e −3 (in LIBRO §2 la fascia [−30, −3) ha 9 regge e 0 cade). Il pavimento
−30 non aggiunge quasi nulla e porta il Nero a −28. Consiglio −3; −10 è la seconda scelta se la
conferma lo giustifica.

Fra le regole senza modello, se si vuole una regola semplice: **minimax18, D 40, P −10** (Bianco
14 187 uscite, 461 sopra i 20; Nero 18 685, 516 sopra i 20), da 3 a 5 volte meno uscite dure della
base, ma con posizioni di X fino a −24 e −48.

**Quanto ne sono sicuro.** Sui conteggi: certo (ricostruzione esatta, la base riproduce i numeri
pubblicati posizione per posizione). Sul costo: la direzione è molto probabile (margine 15–19
volte), la misura no (il trasferimento non è misurato).

### 7.1 Campione di conferma (progettato, **non lanciato**)

Scopo: misurare se le uscite **nuove** dello scheletro chiuso −3 costano, a pari strato, come
quelle dello scheletro attuale. Stesse impostazioni del campione allargato di USCITE §8.2: un
lavoro singolo per posizione, obiettivo X, modo `indizi`, budget 10⁸ espansioni, tetto della
tabella 4 096 MiB, archivio 2 048 MiB, limite 1 800 s, le altre opzioni del lavoratore come in
`uscite_01_singoli.sh`. Confronto diretto con le 200 uscite per strato della base a 4 096 MiB di
§8.2.

Solo uscite che non sono uscite della base, scelte a caso con il seme 20261120:

| obiettivo | strato | tipo | popolazione nuova | campione |
|---|---|---|---:|---:|
| W | 15-16 | A | 322 | 50 |
| W | 17-18 | A | 808 | 100 |
| W | 19-20 | A | 283 | 283 (tutte) |
| W | 21-22 | A | 136 | 136 (tutte) |
| W | 23-24 | A | 29 | 29 (tutte) |
| W | 17–22 | B | 42 | 42 (tutte) |
| B | 15-16 | A | 1 126 | 100 |
| B | 17-18 | A | 741 | 100 |
| B | 19-20 | A | 1 260 | 200 |
| B | 21-22 | A | 190 | 190 (tutte) |
| B | 23-24 | A | 125 | 125 (tutte) |
| B | 17–22 | B | 121 | 121 (tutte) |
| | | | **totale** | **1 476** |

Lista: `_libro_carico/conferma_scheletro.txt` (sha256
`632a8c98c31d546678cdd91c2410f9c4efc5405b36d9fa5c59b1821794c3d58c`), formato di `banco.py`.
Con 24 lavori in parallelo come in §8.2 sono due lavori del cluster, come il campione allargato.

**Regola di decisione** (fissata prima dei risultati):

1. Ogni `PERDE_INDIZIO` è un errore dello scheletro: la riga si toglie (costo infinito) e la
   programmazione dinamica si rifà. Più di 2 errori: la raccomandazione cade.
2. Con le frazioni non risolte misurate sulle uscite nuove si ricalcolano le uscite oltre 10⁸ e
   dure dello scheletro chiuso. La raccomandazione è confermata se le dure attese restano sotto
   **metà** di quelle della base (con i numeri di §8.2 per la base, quando ci sono).
3. Gli strati W 19–24 sono interi: il campione è già il lavoro della prova per l'84% delle uscite
   del Bianco sopra i 18 pezzi.

Alternativa per il Bianco: le 2 097 uscite sono poche; lanciarle tutte (≈ 2 100 lavori singoli)
è insieme la conferma e la prima parte vera della prova.

## 8. Come riprodurre

Dalla copia, Python 3 con numpy, priorità bassa, un processo:

```
python3 -I -B tools/libro/scheletri.py prepara --grafo <dama-libro>/_libro/grafo.tsv \
    --cache _libro/grafo_compatto.npz                                   # 1 min
python3 -I -B tools/libro/scheletri.py successori --cache _libro/grafo_compatto.npz \
    --testo _libro/fuori.txt --succ _libro/fuori.npz                    # 32 min, incrementale
U=<dama-uscite>
python3 -I -B tools/libro/scheletri.py confronta --cache _libro/grafo_compatto.npz \
    --succ _libro/fuori.npz --risultati $U/_cluster/uscite/36863/singoli_a.json \
    $U/_cluster/uscite/36874/singoli_b.json --popolazione $U/_libro_carico/uscite.tsv \
    --verifica-base --gilbert papers/gil_ital_book.txt --uscita _libro/confronto.json   # circa un'ora
python3 -I -B tools/libro/scheletri.py dettagli ... --uscita _libro/dettagli.json \
    --elenco _libro/elenco_uscite.tsv                                   # ~20 min
python3 -I -B tools/libro/scheletri.py campione --elenco _libro/elenco_uscite.tsv \
    --seme 20261120 --uscita _libro_carico/conferma_scheletro.txt
python3 -I -B tools/libro/test_scheletri.py
```

Memoria massima circa 2 GB (il grafo compatto e le risposte fuori dal libro in array numpy; le
uscite sono identificate da un'impronta di 64 bit del FEN, i FEN si rigenerano solo per gli
scheletri di cui serve l'elenco). La programmazione dinamica visita fino a 1,75 milioni di
posizioni (quasi tutto il libro: con molti punteggi ±1 quasi ogni figlia supera il pavimento):
3–23 minuti per obiettivo e pavimento.

Dati derivati dal libro (mai nel repository): `_libro/` (grafo compatto, risposte fuori dal libro,
risultati, elenco delle uscite con FEN per base, minimax18 e scheletri chiusi), `_libro_carico/`
(lista del campione).

## File cambiati

- `tools/libro/scheletri.py` (nuovo): sottocomandi `prepara`, `successori`, `confronta`,
  `dettagli`, `campione`, `tabelle`; regole, scheletro, modello di costo, programmazione dinamica.
- `tools/libro/test_scheletri.py` (nuovo): test di presa contro `ref/`, figlie ammesse, scheletro e
  uscite distinte con trasposizione, regole con margine e pavimento, programmazione dinamica
  (aperta, chiusa, più H), costo per cella, risposte fuori dal libro vere sulla posizione iniziale.
- questo documento.

Nessuna modifica a `libro.py`, `analizza_uscite.py`, al lavoratore, al gestore o al verificatore.
Niente commit.

## 9. Il campione di conferma (approvato e lanciato)

Lista `_libro_carico/conferma_scheletro.txt` (7.1), divisa per obiettivo in
`tools/libro/_carico_uscite/singoli_conferma_{w,b}.txt` (git-ignorati). Script
`tools/libro/cluster/scheletri_01_conferma.sh`: è `uscite_01_singoli.sh` con nomi dei binari propri
e 24 lavori in parallelo (tetto della tabella 4 096 MiB e budget 10⁸ dalla lista; modo `indizi`,
opzioni raccomandate del lavoratore più la tabella che cresce, archivio 2 048 MiB, database 2–10,
ogni `NON_PERDE` al verificatore non modificato). Etichetta `scheletri`, nodo cpu02, 28 core, 120
minuti, 190 GB.

**Carico.** Su cpu02 girava il lavoro di 24 core di un altro utente: carico all'avvio 24,4, alla
fine 30–45. I nostri 24 lavori più i suoi 24 superano i 28 core: le espansioni e gli esiti non ne
dipendono (budget in espansioni, mai raggiunto il limite di 1 800 s: massimo 308 s), i secondi di
CPU sono indicativi (mediana 2,7 µs per espansione).

**Confronto.** Il campione allargato a 4 096 MiB della base (USCITE §8.2) non esiste ancora. Il
confronto è quindi con i tassi della base a **1 024 MiB** (USCITE §3, 40 posizioni per strato). Il
tetto più alto aiuta il campione nuovo (meno espansioni rifatte, più risolti a 10⁸): **la
differenza vera fra le uscite nuove e quelle della base è almeno quella mostrata qui**, non meno.

### 9.1 Lavoro 36946: metà Bianco (640 lavori, 64 minuti)

640 lavori, nessun errore, **397 `NON_PERDE` tutti `VALIDO`, 0 `PERDE_INDIZIO`, 243 non risolti a
10⁸** (tutti fermati dal budget in espansioni).

| X | pezzi | tipo | n | risolti a 10⁸ (IC 95%) | esp. dei risolti q1 / med / q3 | X prende: risolti | X non prende: risolti | base 1 024 MiB: risolti (n) |
|---|---|---|---:|---|---|---|---|---|
| W | 15-16 | A | 50 | 92% (81–97%) | 6,4·10⁵ / 6,2·10⁶ / 2,7·10⁷ | 18/18 | 28/32 | 98% (40) |
| W | 17-18 | A | 100 | 84% (76–90%) | 8,2·10⁵ / 8,9·10⁶ / 2,9·10⁷ | 42/44 | 42/56 | 98% (40) |
| W | 19-20 | A | 283 (tutte) | 68% (62–73%) | 2,5·10⁶ / 1,7·10⁷ / 4,0·10⁷ | 137/170 | 55/113 | 90% (40) |
| W | 21-22 | A | 136 (tutte) | 35% (27–43%) | 5,7·10⁶ / 2,8·10⁷ / 4,5·10⁷ | 28/70 | 19/66 | 75% (40) |
| W | 23-24 | A | 29 (tutte) | 17% (8–35%) | 2,5·10⁷ / 3,4·10⁷ / 4,6·10⁷ | 2/16 | 3/13 | 30% (40) |
| W | 17-18 | B | 32 (tutte) | 59% (42–74%) | 3,7·10⁶ / 8,5·10⁶ / 4,3·10⁷ | 2/4 | 17/28 | 95% (40) |
| W | 19-20 | B | 7 (tutte) | 29% (8–64%) | 9,4·10⁵ / 4,0·10⁷ / 4,0·10⁷ | 1/1 | 1/6 | 88% (40) |
| W | 21-22 | B | 3 (tutte) | 67% (21–94%) | 1,7·10⁷ / 7,9·10⁷ / 7,9·10⁷ | – | 2/3 | 52% (21) |

Che cosa dicono:

- **Le uscite nuove sono molto più dure** di quelle dello scheletro attuale a pari strato e tipo, in
  ogni strato: la frazione non risolta è 3–8 volte più alta (17-18: 16% contro 2%; 19-20: 32% contro
  10%; 21-22: 65% contro 25%), e anche le risolte costano di più (mediana 1,7·10⁷ contro 8·10⁵ a
  19-20: circa 20 volte). Gli intervalli non si toccano negli strati 17–22.
- «X deve prendere» resta più economico (19-20: 81% contro 49% risolte), come in USCITE §3.4.
- Nessuna sconfitta: lo scheletro chiuso −3 tiene sui 397 risolti (errore sotto lo 0,8%).
- Perché, in una frase: la programmazione dinamica cerca le linee in cui l'avversario ha **poche
  risposte**; sono linee strette e tattiche, e le poche uscite che lasciano sono posizioni difficili.
  Il modello di costo, che vede solo pezzi, tipo e presa, non poteva saperlo.

Le conseguenze sul conto (riottimizzazione con questi tassi) sono in 9.3, dopo la metà Nero.

### 9.2 Lavoro 36954: metà Nero (836 lavori, 79 minuti)

Carico di cpu02 all'avvio 24,2 (stesso lavoro di 24 core di un altro utente), alla fine 19–34.
836 lavori, nessun errore, **497 `NON_PERDE` tutti `VALIDO`, 0 `PERDE_INDIZIO`, 339 non risolti a
10⁸** (tutti fermati dal budget; massimo 354 s per lavoro).

| X | pezzi | tipo | n | risolti a 10⁸ (IC 95%) | esp. dei risolti q1 / med / q3 | X prende: risolti | X non prende: risolti | base 1 024 MiB: risolti (n) |
|---|---|---|---:|---|---|---|---|---|
| B | 15-16 | A | 100 | 83% (74–89%) | 5,8·10⁵ / 4,2·10⁶ / 2,2·10⁷ | 41/41 | 42/59 | 100% (40) |
| B | 17-18 | A | 100 | 77% (68–84%) | 1,1·10⁶ / 6,6·10⁶ / 1,8·10⁷ | 53/57 | 24/43 | 95% (40) |
| B | 19-20 | A | 200 | 62% (55–68%) | 2,3·10⁶ / 9,9·10⁶ / 2,6·10⁷ | 80/106 | 43/94 | 98% (40) |
| B | 21-22 | A | 190 (tutte) | 42% (35–49%) | 9,1·10⁶ / 2,3·10⁷ / 5,5·10⁷ | 53/97 | 27/93 | 90% (40) |
| B | 23-24 | A | 125 (tutte) | 52% (43–61%) | 1,2·10⁷ / 3,5·10⁷ / 7,7·10⁷ | 45/66 | 20/59 | 72% (40) |
| B | 17-18 | B | 86 (tutte) | 67% (57–76%) | 9,2·10⁶ / 2,4·10⁷ / 4,3·10⁷ | 10/15 | 48/71 | 98% (40) |
| B | 19-20 | B | 32 (tutte) | 31% (18–49%) | 1,6·10⁷ / 4,4·10⁷ / 4,6·10⁷ | 1/9 | 9/23 | 90% (40) |
| B | 21-22 | B | 3 (tutte) | 33% (6–79%) | 2,9·10⁷ | 0/1 | 1/2 | 38% (40) |

Stesso quadro del Bianco, più marcato: la frazione non risolta è da 1,7 (23-24) a 19 volte (19-20:
38% contro 2%) quella della base; il 15-16 A, che nel campione della base aveva 0 non risolti su 40
e che la programmazione dinamica usava di più (1 126 uscite), ne ha 17 su 100. Il rischio indicato
in 6 si è avverato.

**Regola di decisione, punto 1**: 0 `PERDE_INDIZIO` su 1 476 lavori (894 risolti): nessuna uscita da
togliere. Il punto 2 è in 9.3.

### 9.3 La regola di decisione e la programmazione dinamica rifatta

Quattro varianti dello scheletro a costo minimo con pavimento chiuso −3 (`scheletri.py conferma`):

- **originale**: quello raccomandato in 7 (modello della base);
- **a, tassi nuovi**: le uscite che non sono uscite della base hanno i tassi del campione di
  conferma (per obiettivo × strato × tipo, divisi per presa dove entrambe le metà hanno ≥ 15
  misure; celle nuove con meno di 10 misure: tassi della base); le uscite della base i loro;
- **b, pessimista**: per ogni cella il limite superiore al 95% (bootstrap della media dei risolti,
  Wilson della frazione oltre 10⁸) al posto della stima puntuale; tassi della base;
- **ab**: entrambe.

Ogni scheletro scelto è poi **valutato con lo stesso modello**, il migliore che abbiamo: tassi
nuovi per le uscite nuove, tassi della base per le altre, stime puntuali. Nessuna uscita vietata
(0 `PERDE_INDIZIO`). Base per confronto: 2 191 (Bianco) e 2 811 (Nero) uscite oltre 10⁸, 597 e 767
dure (modello della base, 1 024 MiB).

| X | variante | uscite (A / B) | ≤16 | 17-18 | 19-20 | 21-22 | 23-24 | > 20 | in comune con l'originale | misurate (non risolte) | oltre 10⁸ attese (IC) | dure attese (IC) | totale a H = 10¹¹ |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|---:|
| W | originale | 2 097 (1 991 / 106) | 491 | 1 059 | 346 | 149 | 52 | 201 | 2 097 | 640 (243) | **414** (279–684) | **113** (28–390) | 1,2·10¹³ |
| W | a | 2 055 (1 962 / 93) | 471 | 895 | 401 | 236 | 52 | 288 | 904 | 333 (155) | 352 (233–650) | 96 (23–370) | 9,8·10¹² |
| W | b | 1 582 (1 508 / 74) | 277 | 640 | 377 | 224 | 64 | 288 | 1 040 | 390 (164) | 393 (276–598) | 107 (28–341) | 1,1·10¹³ |
| W | ab | 1 571 (1 504 / 67) | 280 | 597 | 355 | 280 | 59 | 339 | 860 | 347 (154) | 390 (276–595) | 106 (28–339) | 1,1·10¹³ |
| B | originale | 3 912 (3 726 / 186) | 1 355 | 836 | 1 334 | 220 | 167 | 387 | 3 912 | 836 (339) | **1 172** (857–1 609) | **320** (86–917) | 3,3·10¹³ |
| B | a | 4 155 (3 888 / 267) | 739 | 1 184 | 1 102 | 707 | 423 | 1 130 | 744 | 175 (79) | 830 (563–1 357) | 226 (56–774) | 2,3·10¹³ |
| B | b | 3 599 (3 359 / 240) | 555 | 808 | 1 440 | 485 | 311 | 796 | 1 546 | 380 (172) | 1 292 (970–1 690) | 352 (97–963) | 3,6·10¹³ |
| B | ab | 3 362 (3 151 / 211) | 649 | 891 | 878 | 507 | 437 | 944 | 798 | 186 (82) | 913 (656–1 314) | 249 (66–749) | 2,5·10¹³ |

Con il modello della base lo scheletro originale aveva 147 (Bianco) e 145 (Nero) uscite oltre 10⁸:
il campione le porta a 414 e 1 172 (2,8 e 8 volte). Lo scheletro scelto non dipende dal costo di
un'uscita dura neppure qui (fra 10¹⁰ e 10¹² cambiano al più 61 uscite). In tutte le varianti la
posizione di X peggiore è −2 o −3.

**Che cosa dicono:**

- **(a) e (b) spostano molto lo scheletro, poco il conto.** Metà o più delle uscite cambia, ma il
  numero atteso di uscite oltre 10⁸ resta nello stesso intervallo: Bianco 352–414, Nero 830–1 292.
  L'ottimo è piatto: ci sono molti scheletri quasi equivalenti.
- **Il pessimista (b) non migliora nulla** (Bianco 393 contro 414, Nero 1 292 contro 1 172). Il
  rischio degli strati «gratis per caso» era reale nel singolo strato (15-16 del Nero), ma non
  decide il totale.
- **La variante (a) del Nero sembra migliore (830)**, ma ha 1 130 uscite sopra i 20 pezzi invece di
  387 e solo 175 sue uscite sono misurate: il suo vantaggio sta nelle uscite che il campione non ha
  visto. È lo stesso tipo di estrapolazione che il campione ha appena smentito.

**Regola di decisione, punto 2** (dure attese sotto metà di quelle della base):

- **Bianco: rispettata, con margine.** 113 (28–390) contro 597: il 19%. Resterebbe rispettata anche
  se la base misurata a 4 096 MiB scendesse fino a 226 uscite dure, cioè se il tetto più alto
  risolvesse più di metà delle sue uscite oltre 10⁸: improbabile (a 19-20 la base risolve già il
  90%).
- **Nero: rispettata di poco.** 320 (86–917) contro 767: il 42%. Il tetto diverso favorisce le
  uscite nuove; se la base a 4 096 MiB scendesse sotto 640 uscite dure (−17%), la regola non sarebbe
  più rispettata. **Va rivista con il campione allargato di USCITE §8.2.**

### 9.4 Raccomandazione aggiornata

(Superata dalla sezione 10, che confronta i due scheletri a pari tetto della tabella.)

- **Bianco: dimostrare lo scheletro originale chiuso −3** (2 097 uscite). È il più misurato (640
  uscite, tutte le nuove a 19–24 pezzi), le varianti non sono migliori fuori dal rumore, la regola
  è rispettata con margine. Rispetto alla base: circa 5 volte meno uscite oltre 10⁸ attese (414
  contro 2 191) e 17 volte meno uscite sopra i 20 pezzi (201 contro 3 489).
- **Nero: non decidere ancora.** Lo scheletro originale ha 2,4 volte meno uscite oltre 10⁸ della
  base (1 172 contro 2 811) e 24 volte meno uscite sopra i 20 pezzi; ma il margine sulla regola è
  piccolo e il confronto è falsato dal tetto. Con il campione §8.2: rifare `conferma` con `--grande`
  e applicare la regola. Se passa, dimostrare l'originale; se no, restare sulla base o misurare la
  variante (a).
- La stima iniziale («15–20 volte meno uscite dure») **non regge**: il guadagno vero sulle uscite
  difficili è circa 5 volte per il Bianco e 2–2,5 per il Nero. Il guadagno sui **conteggi** (uscite
  totali, uscite sopra i 20 pezzi) resta grande ed è certo.
- Lezione: la programmazione dinamica sceglie le linee con poche risposte dell'avversario, e
  quelle hanno uscite difficili. Un modello che vede solo pezzi, tipo e presa non lo sa. Ogni
  scheletro scelto con un modello va misurato sulle sue uscite prima di essere usato.

### 9.5 Le liste finali (scheletro originale chiuso −3)

Uscite misurate: esito noto. Le altre: attese con il modello migliore (tassi nuovi per le uscite
nuove, della base per le altre).

| | Bianco | Nero |
|---|---:|---:|
| uscite dello scheletro | 2 097 | 3 912 |
| misurate: risolte con un lavoro singolo | 397 | 497 |
| misurate: oltre 10⁸ | 243 | 339 |
| non misurate | 1 457 | 3 076 |
| non misurate, attese oltre 10⁸ | 174 (95–379) | 834 (598–1 181) |
| **risolte con un lavoro singolo, attese in tutto** | **≈ 1 680** (1 475–1 760) | **≈ 2 740** (2 390–2 980) |
| **oltre 10⁸, attese in tutto** | **≈ 417** (338–622) | **≈ 1 173** (937–1 520) |
| sopra i 20 pezzi | 201 | 387 |

**Le 582 uscite del campione non risolte a 10⁸** (candidati per il gestore) sono in
`_libro_carico/candidati_gestore.txt` (nome, obiettivo, tipo, pezzi, FEN; sha256
`83dd770f6e9260af667721b570eddd718fc03620cf63ddf720ff049a59be59b4`; derivato dal libro, non nel
repository). Per pezzi:

| X | ≤ 16 | 17-18 | 19-20 | 21-22 | 23-24 | totale |
|---|---:|---:|---:|---:|---:|---:|
| W (A / B) | 4 / 0 | 16 / 13 | 91 / 5 | 89 / 1 | 24 / 0 | 243 |
| B (A / B) | 17 / 0 | 23 / 28 | 77 / 22 | 110 / 2 | 60 / 0 | 339 |

### 9.6 Dove è stato calcolato che cosa

- **Cluster** (etichetta `scheletri`, cpu02): solo i lavori singoli del campione, 36946 e 36954.
- **In locale** (Python 3.11 con numpy, priorità bassa, un processo): tutto il resto, comprese la
  programmazione dinamica rifatta e la valutazione (`scheletri.py conferma`: otto ottimizzazioni,
  circa 10 minuti in tutto). Il coordinatore ha permesso di spostare i calcoli pesanti sul cluster;
  non è servito: questa parte dura pochi minuti, e controllare numpy sui nodi avrebbe richiesto un
  lavoro in più nella coda (un lavoro alla volta).

Riprodurre 9.1–9.5 (U = cartella di `dama-uscite`):

```
python3 -I -B tools/libro/scheletri.py conferma \
    --conferma _cluster/scheletri/36946/singoli_conferma_w.json _cluster/scheletri/36954/singoli_conferma_b.json \
    --risultati $U/_cluster/uscite/36863/singoli_a.json $U/_cluster/uscite/36874/singoli_b.json \
    [--grande <json di USCITE §8.2>] --popolazione $U/_libro_carico/uscite.tsv \
    --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
    --uscita _libro/conferma.json --uscita-md _libro/conferma.md --elenco _libro/elenco_conferma.tsv
```

Lancio dei lavori (dalla radice della copia, Git Bash; `tools/libro/_carico_uscite/liste_singoli`
contiene `singoli_conferma_w.txt`, poi `singoli_conferma_b.txt`; `paralleli` = 24):

```
SOL_FULLDB=1 SOL_HOST=cpu02 scripts/cluster/sol_job.sh scheletri 28 120 190 \
    tools/libro/cluster/scheletri_01_conferma.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

### 9.7 Registro dei lavori sul cluster (etichetta `scheletri`, nodo cpu02)

| Lavoro | Carico all'avvio | Core / min / GB | Contenuto | Esito |
|---|---|---|---|---|
| 36946 | 24,4 (lavoro di 24 core di un altro utente) | 28 / 120 / 190 | campione di conferma, Bianco, 640 lavori singoli, 24 in parallelo | completo in 64 min; 397 `VALIDO`, 0 `PERDE_INDIZIO`, 243 non risolti |
| 36954 | 24,2 (stesso) | 28 / 120 / 190 | campione di conferma, Nero, 836 lavori singoli | completo in 79 min; 497 `VALIDO`, 0 `PERDE_INDIZIO`, 339 non risolti |

## 10. Il confronto a pari tetto (campione allargato della base, lavoro 36984)

Il campione allargato dello scheletro **attuale** (USCITE §8.2, lavoro 36984 dell'altra copia: 200
uscite A per obiettivo × strato 17-18, 19-20, 21-22, cioè le 40 vecchie rifatte più 160 nuove,
budget 10⁸, tetto 4 096 MiB, stesse impostazioni del campione di conferma) è finito. Ricalcolo
locale (`scheletri.py conferma --grande …`, circa 10 minuti, nessun lavoro sul cluster). Nel modello
della base le celle A 17–22 sono ora quelle a 4 096 MiB (200 misure, divise per presa dove si può);
le altre celle della base (≤ 16, 23-24, tipo B) restano a 1 024 MiB perché non rifatte.

### 10.1 I tassi, a pari tetto

| X | pezzi | tipo | scheletro attuale, 4 096 MiB: risolti (n) | scheletro a costo minimo, uscite nuove, 4 096 MiB: risolti (n) |
|---|---|---|---|---|
| W | 17-18 | A | 98% (200) | 84% (100) |
| W | 19-20 | A | 98% (200) | 68% (283) |
| W | 21-22 | A | 86% (200) | 35% (136) |
| B | 17-18 | A | 99% (200) | 77% (100) |
| B | 19-20 | A | 96% (200) | 62% (200) |
| B | 21-22 | A | 94% (200) | 42% (190) |

Il tetto più alto aiuta anche la base (W 19-20: da 90% a 98%; W 21-22: da 75% a 86%): a pari tetto
la differenza fra le due popolazioni è **più grande** di quella di 9.1–9.2, non più piccola. Le
uscite nuove restano non risolte da 6 a 16 volte più spesso negli strati 17–22.

### 10.2 I totali a pari tetto e la regola di decisione

Ogni scheletro è valutato con lo stesso modello: tassi a 4 096 MiB della base per le uscite che
sono anche uscite della base (strati 17–22 A), tassi del campione di conferma per le uscite nuove,
tassi a 1 024 MiB per il resto della base. «Dure» = oltre 10⁸ e non chiuse dal gestore, con la
quota di USCITE §5 (8/11 chiuse), per tutte e due.

| X | scheletro | uscite | > 20 pezzi | parte risolta, espansioni (IC) | **oltre 10⁸ attese (IC)** | dure attese (IC) |
|---|---|---:|---:|---|---|---|
| W | attuale | 25 501 | 3 489 | 1,5·10¹¹ (0,9–2,2·10¹¹) | **1 125** (548–2 741) | 307 (55–1 562) |
| W | costo minimo chiuso −3 | 2 097 | 201 | 2,8·10¹⁰ (1,8–3,9·10¹⁰) | **409** (278–643) | 111 (28–366) |
| W | variante a (tassi nuovi) | 2 515 | 343 | 2,3·10¹⁰ | 314 (211–532) | 86 (21–303) |
| W | variante b (pessimista) | 1 593 | 287 | 2,1·10¹⁰ | 405 (295–565) | 110 (29–322) |
| B | attuale | 64 651 | 9 461 | 3,7·10¹¹ (2,2–5,4·10¹¹) | **2 114** (904–6 703) | 576 (90–3 821) |
| B | costo minimo chiuso −3 | 3 912 | 387 | 4,9·10¹⁰ (3,1–7,0·10¹⁰) | **1 171** (857–1 603) | 319 (86–914) |
| B | variante a (tassi nuovi) | 5 228 | 1 261 | 4,5·10¹⁰ | 753 (519–1 252) | 205 (52–714) |
| B | variante b (pessimista) | 3 771 | 626 | 4,5·10¹⁰ | 1 224 (883–1 647) | 334 (88–939) |

(Le varianti a e b sono rifatte con le celle della base a 4 096 MiB; lo scheletro «costo minimo
chiuso −3» è quello campionato, invariato.)

**Regola di decisione, punto 2** (dure attese dello scheletro a costo minimo sotto metà di quelle
dell'attuale, a pari tetto):

- **Bianco: rispettata.** 111 contro 307: il **36%** (con la base a 1 024 MiB era il 19%). Il margine
  è più stretto ma c'è. Resta un pezzo non a pari tetto: le celle della base a 23-24 A e di tipo B
  sono ancora a 1 024 MiB (circa 210 uscite oltre 10⁸ su 1 125, 58 dure). Anche se il tetto più alto le
  dimezzasse, la base scenderebbe a circa 280 dure e il costo minimo resterebbe al 40%.
- **Nero: non rispettata.** 319 contro 576: il **55%**. Il pezzo non a pari tetto pesa contro lo
  scheletro a costo minimo: la base ha 1 086 uscite a 23-24 A e 3 762 di tipo B ancora valutate a
  1 024 MiB (circa 540 delle 2 114 oltre 10⁸, 147 dure); se il tetto più alto le migliora come ha migliorato
  gli strati 17–22, la base scende ancora e il rapporto sale. **La raccomandazione per il Nero
  cade.**
- La variante a del Nero (753, il 36%) rispetterebbe la regola, ma solo 148 delle sue 5 228 uscite
  sono misurate e ha 1 261 uscite sopra i 20 pezzi: è l'estrapolazione che il campione ha smentito
  una volta. Non la raccomando senza un suo campione di conferma (le sue uscite nuove a 19–24
  pezzi), che non è stato lanciato.

### 10.3 Che cosa dice la prova pilota del gestore sulle due popolazioni

Dati del coordinatore e di USCITE §8.11 e §9 (lavori 36957 e 36962, 100–200 minuti per bersaglio).
Gli arresti sono un difetto del gestore in riparazione: contano come **aperti**.

| | scheletro attuale | scheletro a costo minimo |
|---|---|---|
| bersagli finiti | 20 | 11 |
| chiusi (`NON_PERDE`, `VALIDO`) | 16 (80%, IC 58–92%) | 8 (73%, IC 43–90%) |
| aperti (fermi + in movimento a 200 min) | 3 + 1 | 2 + 1 |
| espansioni dei chiusi | mediana ~9·10⁸, media 8,8·10⁹, massimo 7,2·10¹⁰ | 2,1·10⁹, 1,6·10¹⁰, 6,2·10¹⁰ e cinque in 3–59 minuti |

Che cosa questi numeri **possono** dire:

- nessuna delle due popolazioni è un muro per il gestore: tre quarti o più delle uscite oltre 10⁸ si
  chiudono, in entrambe;
- nessuna sconfitta in nessuna delle due (24 chiusure, tutte `NON_PERDE`).

Che cosa **non possono** dire:

- **se le uscite dure dello scheletro a costo minimo si chiudono meno spesso**: 16/20 contro 8/11
  non si distinguono (test esatto di Fisher p = 0,68; gli intervalli si sovrappongono quasi del
  tutto). Per vedere una differenza di 20 punti servirebbero un centinaio di bersagli per parte;
- **se costano di più quando si chiudono**: due delle tre espansioni note dello scheletro a costo
  minimo sono fra 10¹⁰ e 10¹¹, sopra la mediana dell'attuale (~9·10⁸) ma dentro la sua coda (quattro
  su sedici fra 7·10⁹ e 7·10¹⁰); con 3 valori noti e 5 noti solo per durata non si può dire;
- quanto costano gli aperti, in nessuna delle due;
- inoltre le due code non sono confrontabili pezzo per pezzo: quella dell'attuale era scelta fra le
  uscite non risolte **a 1 024 MiB** (alcune sarebbero risolte a 4 096: una popolazione un po' più
  facile) e pesata sul Bianco a 21–24 pezzi; quella del costo minimo fra le non risolte a 4 096 MiB,
  in tutte le bande.

Conseguenza: **il gestore non cambia la decisione**. Non c'è prova di una differenza nel costo per
uscita dura, quindi il confronto resta quello del numero di uscite oltre 10⁸ (10.2). Con la stessa
quota di chiusura per entrambi (24/31 = 77%, IC 60–89%) restano aperte dopo il gestore circa 260
uscite dell'attuale contro 95 del costo minimo per il Bianco, 490 contro 270 per il Nero: lo stesso
rapporto di 10.2. Se le uscite dure dello scheletro a costo minimo fossero anche più care per il
gestore, il vantaggio del Bianco si ridurrebbe ancora: è il prossimo dato da guardare (gli altri 7
bersagli della coda di USCITE §9).

### 10.4 Decisione e liste finali

- **Bianco: dimostrare lo scheletro a costo minimo chiuso −3** (2 097 uscite, 201 sopra i 20 pezzi,
  nessuna posizione di X sotto −3).
- **Nero: restare sullo scheletro attuale** (64 651 uscite). Lo scheletro a costo minimo del Nero ha
  1,8 volte meno uscite oltre 10⁸ in stima puntuale, ma non supera la regola fissata prima, e il
  pezzo del confronto non ancora a pari tetto va contro di lui.

| | Bianco, costo minimo chiuso −3 | Nero, scheletro attuale |
|---|---:|---:|
| uscite | 2 097 | 64 651 |
| già misurate: risolte / oltre 10⁸ | 397 / 243 (campione di conferma) | nei campioni dell'altra copia |
| **risolte con un lavoro singolo, attese** | **≈ 1 685** (1 516–1 760) | **≈ 62 540** (57 950–63 750) |
| **oltre 10⁸, attese** | **≈ 412** (337–581) = 243 note + 169 (94–338) | **≈ 2 114** (904–6 703) |
| di cui ancora aperte dopo il gestore (77% chiude) | ≈ 95 | ≈ 490 |
| candidati già noti per il gestore | 243 (righe del Bianco di `_libro_carico/candidati_gestore.txt`) | lista dell'altra copia |

(Le 339 uscite del Nero non risolte nel campione di conferma appartengono allo scheletro a costo
minimo del Nero, che non si dimostra: restano in `candidati_gestore.txt` solo come dati della prova
pilota.)

Riprodurre:

```
python3 -I -B tools/libro/scheletri.py conferma \
    --conferma _cluster/scheletri/36946/singoli_conferma_w.json _cluster/scheletri/36954/singoli_conferma_b.json \
    --risultati $U/_cluster/uscite/36863/singoli_a.json $U/_cluster/uscite/36874/singoli_b.json \
    --grande $U/_cluster/uscite/36984/grande_W.json $U/_cluster/uscite/36984/grande_B.json \
    --popolazione $U/_libro_carico/uscite.tsv --cache _libro/grafo_compatto.npz --succ _libro/fuori.npz \
    --uscita _libro/conferma4096.json --uscita-md _libro/conferma4096.md
```

Con `--grande` la variante «originale» resta lo scheletro campionato (modello della base a 1 024
MiB, per riprodurlo); le altre varianti e la valutazione usano le celle a 4 096 MiB. Il lettore dei
risultati riconosce i nomi `GA…`/`GN…` del campione allargato (tutti di tipo A).
