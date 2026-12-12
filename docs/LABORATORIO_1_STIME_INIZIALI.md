# Laboratorio 1: stime iniziali e forma della ricerca

Registro del 14 novembre 2026. Primo capitolo del laboratorio degli algoritmi
(DESIGN, fase 5). Misure soltanto sul cluster, con `scripts/cluster/sol_job.sh`,
etichetta `lab1`, un lavoro per volta. Codice soltanto in `solver/`; nessuna
opzione predefinita cambiata: le raccomandazioni sono per il coordinatore.

## In breve

- **Perché la ricerca scende a 100.000 semimosse.** Non sono le soglie lasche
  né l'ordine dei figli: è **TCA**. In fondo alle discese ci sono finali di
  sole dame (4–9 pezzi) in cui quasi ogni posizione nuova ha almeno un figlio
  «vecchio» (già incontrato più in alto, per trasposizione). TCA allora alza le
  soglie a ogni livello (`th := max(th, numero + 1)`) e scende ancora: sui
  livelli oltre il millesimo il 93–98% delle attivazioni è una **prima
  espansione**, il 99–100% entra con `inc` acceso e il 93–99% alza le soglie.
  La regola «alza finché non espandi una foglia» non si ferma mai, perché la
  foglia appena espansa ha di nuovo figli vecchi. La guardia non scatta (ogni
  prima espansione è un evento di progresso). Le soglie non sono infinite: sono
  strette (margine mediano 2–4), ma vengono rialzate a ogni livello.
- **La prova.** Limitare a K le alzate consecutive di TCA lungo il percorso
  (`--lab-tca-limite`, K = 2–4), **con le stime (1,1) della specifica**, porta i
  risolti della metà di taratura da 20 a 36 su 64 e fa sparire ogni arresto per
  profondità, come la mobilità (35). La mobilità interrompe la catena in modo
  indiretto (l'effetto passa dai nodi AND: la sola mobilità nei nodi OR non
  serve): fa scegliere linee forzate, che escono presto dai finali di dame. Da
  solo, il limite di TCA toglie le discese ma non guida: nella metà tenuta da
  parte risolve 30 lavori contro 33 della mobilità ed è lento sui comuni.
- **Il dispositivo migliore**: mobilità + valutazione della posizione per X
  (prese forzate risolte e database dove copre, altrimenti materiale) + ε = 1/4
  (`quiete_eps`). Metà tenuta da parte (62 lavori, mai usata per scegliere):
  **35 risolti contro 18** del riferimento e 33 della sola mobilità; sui 18
  lavori risolti da entrambi **21,7 → 6,3 s** (×3,4; la mobilità ×1,45).
  Database 2–10: la valutazione con quiete (senza ε) risolve 54 lavori su 74
  contro 42, tempo sui comuni ×3,4.
- **Nessun certificato rifiutato**: 3.750 esecuzioni, 1.769 certificati (di
  tutte le varianti, riferimento ed esplorazione compresi), tutti `VALIDO` per
  `dama_verify cert`; nessun errore.
- **Le aperture non si risolvono** con nessun dispositivo entro 10^8
  espansioni; il centro partita (16–20 pezzi) passa da 1 a 6 risolti su 10
  nella metà tenuta da parte.
- Opzioni spente = ricerca di prima: `contatori_benchmark` 14/14 identico, e i
  52 lavori da 4 GiB del banco realistico del terzo giro danno contatori
  identici a quelli registrati nel job 36575 (base e mobilità).
- Job: **36594** (costruzione, prove meccaniche, diagnosi, insieme, primo
  vaglio), **36600** (secondo vaglio), **36603** (ultime combinazioni, metà
  tenuta da parte, database 2–10), **36605** (suite completa e suite con
  l'opzione raccomandata), **36607** (il caso C5 per componente), **36608**
  (suite `lab1_*` senza ε).

## 1. Diagnosi delle discese

### Strumento

`--diagnosi si` (spento per definizione) scrive `diagnosi.txt`: espansioni
prime e ripetute per decade di profondità, attivazioni, attivazioni con `inc`,
alzate di TCA, uscite (pn oltre soglia, dn oltre soglia, risolte, per
eccezione), posizioni distinte espanse oltre 100, 1.000, 10.000 livelli, e il
rapporto sul percorso più profondo (ogni potenza di due da 1.024) e sul
percorso al momento dell'arresto per profondità: pezzi, semimosse
irreversibili (prese, mosse di pedina, promozioni), lunghezza della coda di
mosse di sola dama, e per tratti di profondità la quota di prime espansioni, di
`inc` acceso, di alzate, le soglie e i margini `th − numero`. Non tocca la
ricerca: i contatori con e senza diagnosi sono identici (52 su 52).
`tests/lab1_diagnosi.py` ne fa la tabella.

### Dati (job 36594, 26 lavori da 4 GiB del banco del terzo giro, budget 10^8)

Con le opzioni spente 19 lavori su 26 finiscono `IGNOTO profondita`.

| Lavori | Espansioni all'arresto | Quota a profondità < 100 | < 1.000 | < 10.000 | Espansioni ≥ 1.000 (distinte) | Fondo del percorso |
|---|---|---|---|---|---|---|
| aperture a01, a02, a04–a08 | 19,6–68,2 M | 94–98% | 95–98% | 95–98% | 0,46–1,25 M (94–98% distinte) | 6–9 pezzi, tutte dame |
| vicini c01, c02, v01B, v04B, v06B, v11B | 2,8–4,8 M | 38–76% | 43–78% | 60–83% | 0,94–2,75 M (circa 80% distinte) | 5 dame |
| ablazione x06B, x09B, x11B | 1,3–2,3 M | 20–56% | 23–59% | 43–68% | 0,94–1,58 M (circa 80% distinte) | 4–5 dame |
| v12W (risolto dopo 10,8 M) | — | 6% | 33% | 75% | 7,3 M (6,3 M distinte) | 5 dame |
| x15B (`archivio_pieno`) | 41,7 M | 0,3% | 2% | 22% | 40,9 M (17,4 M distinte) | 7 dame |

Sui percorsi all'arresto (100.001 nodi, tutti distinti per costruzione):

- le ultime ~99.500 semimosse sono **mosse di sola dama** (nessuna presa,
  nessuna pedina mossa): la parte con pedine e prese dura poche centinaia di
  semimosse, poi la ricerca resta in un finale di dame;
- nei tratti oltre il livello 1.000: **93–98% prime espansioni, 99–100% `inc`
  acceso all'ingresso, 93–99% alzate di TCA**; mediana di 4–7 figli aperti, di
  cui 1–2 «vecchi» (md(c) ≤ md(n));
- le soglie sono finite e strette: margine mediano `th − pn` e `th − dn` di
  2^1–2^2. Non è una soglia infinita che si propaga: è l'alzata ripetuta.

Nelle aperture la discesa costa poco lavoro (2–6% delle espansioni), ma uccide
il lavoro: si ferma a 20–68 M espansioni invece di usare il budget. Vicino al
database e con ablazione pesa il 25–80% delle espansioni. In modo `certo`
(v12W, i vicini con obiettivo che perde, l'ablazione) il caso è quello di D10:
il database non certifica le sconfitte, quindi la ricerca deve inseguire le
dame avversarie fino a «X senza mosse»; in modo `indizi` (aperture) le dame
sono 9, sopra il database 2–8.

### Il meccanismo

TCA (RISOLUTORE 4.2, [K10] fig. 3): se un nodo ha un figlio aperto «vecchio»,
`inc` diventa vero e alla prima iterazione si alza `th_p := max(th_p, pn + 1)`,
`th_d := max(th_d, dn + 1)`; il nodo quindi non esce, sceglie il figlio
migliore e gli passa `inc`. [K10] p. 110 giustifica la regola con
l'osservazione che «la maggior parte dei nodi ha solo figli normali». Nei
finali di dame è falso: le posizioni di poche dame si raggiungono per molte
strade, quindi il figlio di un nodo nuovo è spesso già in tabella con un md
più piccolo. Il nodo nuovo, appena espanso, ha `inc := falso` (riga «se n è una
foglia»), ma la riga successiva lo riaccende perché ha un figlio vecchio. Così
ogni livello alza le proprie soglie di uno sopra i propri numeri e la discesa
continua finché trova posizioni nuove; nessun evento la ferma prima di
`max_profondita`. La guardia di stallo non interviene perché ogni livello è
una prima espansione (evento E1).

### Che cosa fa tornare indietro la ricerca (verificato)

| Variante (stime (1,1) salvo dove indicato) | Metà di taratura: risolti / 64 | Arresti per profondità | Commento |
|---|---|---|---|
| riferimento | 20 | 41 | |
| `--lab-tca-limite 1` / `2` / `4` | 34 / 36 / 35 | 0 | al più K alzate consecutive sul percorso |
| `--lab-tca-limite 16` / `64` | 25 / 20 | 13 / 40 | troppo largo: la discesa riparte |
| `--tca no` | 24 | 0 | niente discese, ma cicli: molte chiusure, 13 lavori fermati dal tetto di 600 s con poche espansioni |
| `--lab-tca-stretto si` (vecchio se md(c) < md(n)) | 21 | 38 | non basta |
| `--lab-parita progresso` (a parità, prima le mosse irreversibili) | 17 | 44 | l'ordine dei figli non è la causa |
| mobilità solo nei nodi OR / solo nei nodi AND | 18 / 28 | 41 / 15 | l'effetto della mobilità passa dai nodi AND |
| mobilità (`--iniz mobilita`) | 35 | 0 | |

Conclusione: la discesa è prodotta dall'alzata di TCA ripetuta senza limite;
qualunque cosa interrompa la catena (un limite K, oppure numeri che crescono
nei nodi AND come con la mobilità) riporta la ricerca indietro. La mobilità
non elimina il meccanismo, lo rende raro: fa scegliere a TCA linee forzate,
che arrivano a prese e quindi a posizioni nuove con figli normali.

## 2. Insieme di valutazione

`solver/tests/lab1_insieme.txt`, congelato (job 36594), riproducibile:

| Gruppo | Posizioni | Origine | Modo, database |
|---|---:|---|---|
| `apertura` | 10 | `campiona-gioco 30 6 12 101 20 24 4 0`: 6–12 semimosse, 20–24 pezzi, materiale pari | `indizi`, 2–8 |
| `medio` | 10 | `campiona-gioco 30 20 60 202 16 20 4 0`: 16–20 pezzi, materiale pari | `indizi`, 2–8 |
| `vicino` | 16 | `campiona-gioco 40 30 140 303 9 12 4 1`: 9–12 pezzi, al più un pezzo di differenza | `indizi`, 2–8 |
| `ablazione` | 10 | `campiona-gioco 30 40 160 404 7 9 4 1` | `certo`, 2–8 con ablazione 6 |
| `r3vicino`, `r3ablazione` | 11 + 6 | le righe da 4 GiB vicine al database e con ablazione di `benchmark_realistico_3.txt` (v06W e v06B sono la stessa posizione) | come nel terzo giro |

Ogni posizione con **entrambi gli obiettivi** (W e B): 126 lavori. Budget
10^8 espansioni, tabella 4 GiB, tetto di sicurezza 600 s di ricerca, 28
processi fissati, uno per core fisico.

- `campiona-gioco` (nuovo sottocomando): partite dalla posizione iniziale in cui
  ogni mossa è scelta da una breve alfa-beta (4 semimosse, prese estese) sul
  materiale con un piccolo termine di avanzamento e un rumore seminato sulle
  mosse della radice; si ferma dopo P semimosse (P nell'intervallo) quando i
  pezzi sono al più t (t nell'intervallo), poi prosegue fino a una posizione
  senza prese; tiene solo posizioni senza prese per nessuno dei due, con mosse,
  equilibrate, non duplicate. Deterministico per seme.
- Scelta (`tests/lab1_scegli.py`): candidati nell'ordine del campionatore,
  scartati quelli banali (entrambi gli obiettivi risolti dal riferimento e
  dalla mobilità in meno di 25.000 espansioni in un'esplorazione a 10^7),
  tenuti i primi 10/10/16/10.
- **Metà**: posizioni alternate, nell'ordine, nella metà `T` (taratura) e
  `V` (tenuta da parte); entrambi gli obiettivi di una posizione stanno nella
  stessa metà. 64 lavori in T, 62 in V. Regola di scelta fissata prima di
  guardare V: più risolti in T, a parità il tempo sui lavori risolti da tutti.
- Database 2–10 (job 36603): le stesse posizioni dei gruppi `medio`, `vicino`,
  `r3vicino`, con il database completo (74 lavori, entrambe le metà).

Tutti i tempi sono del processo intero (`tempo_totale`: ricerca, chiusure,
estrazione). Gli IGNOTO e i `PERDE_INDIZIO` sono censurati: non hanno tempo di
soluzione. «Risolto» = `NON_PERDE` o `PERDE` con certificato `VALIDO`.

## 3. Dispositivi

Tutti dietro opzioni spente per definizione (`solver/README.md`, sezione
laboratorio 1). Sono tutti dispositivi sui **numeri**: decidono quale figlio
aperto si prova e quando `MID` ritorna, mai che cosa è risolto.

**Perché nessuno può rendere sbagliato un risultato.** (1) INIZ restituisce sempre
una coppia finita in [1, MAXF] (`iniz_lab` limita esplicitamente): mai 0 o INF,
quindi non dichiara mai un nodo risolto (3.3, 3.4 «aggancio»). (2) Le
classificazioni (3.1), la ripetizione (4.1), l'archivio, PEND con scarico,
abbassamento e troncamento (4.4), la chiusura (4.3.2) e l'estrazione (6) non
leggono mai i numeri. (3) Le soglie (limite di TCA, ε, definizione di
«vecchio») decidono solo quando un'attivazione esce aperta; la terminazione è
garantita dal budget, la completezza a memoria illimitata dalla guardia con
chiusura (4.3.4), che non cambia. (4) La valutazione `quiete` legge il
database **senza** produrre terminali: un valore del database serve solo a
scegliere un numero; la posizione resta un nodo interno finché `classifica` non
dice altrimenti. (5) La regola di parità cambia solo quale figlio aperto si
sceglie fra due con numero uguale. (6) Comunque sia, ogni risultato passa da
`dama_verify cert`: **1.769 certificati, tutti `VALIDO`** (36594: 47 nella
diagnosi, 155 nell'esplorazione, 239 nel primo vaglio; 36600: 562; 36603:
187 + 327 + 252), nessuna esecuzione con errore su 3.750.

| Opzione | Che cosa fa |
|---|---|
| `--lab-mobilita entrambi|or|and`, `--lab-mob-tetto K`, `--lab-mob-scala P` | INIZ per mobilità: (1, n) nei nodi OR, (n, 1) nei nodi AND, n = mosse (tagliato a K, scalato a P%), solo in un tipo di nodo se richiesto |
| `--lab-valutazione materiale|quiete`, `--lab-val-a A`, `--lab-val-b B` | classe c ∈ {−2..+2} della posizione per X: materiale (pedina 2, dama 5 mezze unità: ±1 da una pedina di differenza); con `quiete` le prese forzate si risolvono con un minimax delle sole prese (al più 256 nodi) e le posizioni tranquille coperte dal database (rispettando l'ablazione) danno ±2. c > 0: nei nodi OR dn ×(1 + B·c), nei nodi AND dn + A·c; c < 0: nei nodi OR pn + A·|c|, nei nodi AND pn ×(1 + B·|c|). Con c = 0 resta la mobilità (EF-PN di Winands–Schadd, adattato a «X non perde») |
| `--lab-profondita D` | (p, q) × (1 + d/D): penalità per la lunghezza |
| `--lab-rimescolo R`, `--lab-rimescolo-fattore F` | dopo R semimosse di sola dama sul percorso, dn × F (chi deve progredire è l'avversario di X) |
| `--lab-tca-limite K` | al più K alzate consecutive di TCA lungo il percorso |
| `--lab-tca-stretto si` | figlio vecchio se md(c) < md(n) invece di ≤ |
| `--lab-parita progresso` | a parità di numero, prima un figlio irreversibile |
| `--epsilon 1/4` (già esistente) | soglia del figlio ⌈x2·(1 + ε)⌉ ([PL07]) |

### Risultati sulla metà di taratura (T, 64 lavori; job 36594, 36600, 36603)

Il riferimento è rieseguito in ogni job (contatori identici). Tempo sui comuni:
somma dei tempi sui lavori risolti sia dal riferimento sia dalla variante.

| Variante | Risolti | Arresti profondità / archivio pieno | Comuni: rif. → var. (s) | Media geometrica dei rapporti |
|---|---:|---|---|---:|
| riferimento | 20 | 41 / 0 | — | 1,00 |
| mobilità | 35 | 0 / 1 | 32,8 → 3,7 | 1,61 |
| `tca-limite 2` | 36 | 0 / 1 | 32,2 → 6,1 | 1,18 |
| mobilità + `tca-limite 1` / `16` | 36 / 35 | 0 | 32,2 → 4,2 / 3,6 | 1,58 / 1,60 |
| mobilità + parità progresso | 37 | 0 / 1 | 32,8 → 3,9 | 1,56 |
| mobilità con tetto 4 | 36 | 0 / 1 | 32,2 → 4,2 | 1,51 |
| mobilità + profondità D = 200 | 36 | 0 / 1 | 32,2 → 3,8 | 1,59 |
| mobilità + rimescolo 16 × 4 | 36 | 0 / 1 | 32,2 → 4,4 | 1,54 |
| ε = 1/4 da solo | 16 | 43 / 1 | 1,6 → 2,0 | 0,99 |
| mobilità + ε | 38 | 0 / 9 | 32,2 → 2,7 | 1,74 |
| mobilità + ε, archivio 2 GiB | 38 | 0 / 1 | 33,4 → 2,7 | 1,74 |
| mobilità + ε + `tca-limite 2` | 38 | 0 / 10 | 33,4 → 4,2 | 1,57 |
| `tca-limite 2` + ε | 37 | 0 / 3 | 33,4 → 7,3 | 1,11 |
| materiale (a 8, b 2) | 36 | 0 / 1 | 32,2 → 3,2 | 1,75 |
| quiete (a 8, b 2) | 35 | 0 / 1 | 32,8 → 3,2 | 1,87 |
| quiete (a 2, b 1) / (a 32, b 4) | 36 / 36 | 0 | 32,2 → 3,7 / 4,3 | 1,63 / 1,80 |
| quiete (a 8, b 2) + `tca-limite 4` | 35 | 0 / 1 | 32,2 → 3,3 | 1,85 |
| **quiete (a 32, b 4) + ε** | **38** | 0 / 3 | 33,4 → 5,8 | 1,74 |

Sui 16 lavori risolti da tutte le varianti del job 36603 (T): riferimento 1,6 s,
mobilità + ε con archivio 2 GiB 1,0 s, **quiete + ε 0,6 s** (0,08 M espansioni
contro 0,50 M). Per gruppo (T): aperture 0/10 per tutti; centro partita: 0 per
il riferimento, 2–3 per i dispositivi migliori; ablazione 1 → 7 su 10;
`vicino` 10 → 12 su 16; `r3vicino` 7 → 10–11 su 12.

Scelta secondo la regola: **quiete (a 32, b 4) + ε = 1/4** e mobilità + ε
(archivio 2 GiB) a pari merito su 38, la prima più veloce sui comuni.

### Risultati sulla metà tenuta da parte (V, 62 lavori; job 36603)

| Variante | Risolti | apertura | medio | vicino | ablazione | r3vicino | r3ablazione | Comuni rif. → var. (s) | Media geom. | Archivio pieno |
|---|---:|---|---|---|---|---|---|---|---:|---:|
| riferimento | 18 | 0/10 | 1/10 | 5/16 | 4/10 | 6/10 | 2/6 | — | 1,00 | 1 |
| mobilità | 33 | 0 | 4 | 9 | 6 | 9 | 5 | 21,7 → 15,0 | 1,39 | 5 |
| `tca-limite 2` | 30 | 0 | 1 | 9 | 6 | 9 | 5 | 21,7 → 23,4 | 0,96 | 1 |
| mobilità + ε | 33 | 0 | 4 | 9 | 6 | 9 | 5 | 21,7 → 14,0 | 1,39 | 16 |
| mobilità + ε, archivio 2 GiB | 34 | 0 | 5 | 9 | 6 | 9 | 5 | 21,7 → 16,5 | 1,42 | 3 |
| materiale | 32 | 0 | 3 | 9 | 6 | 9 | 5 | 21,7 → 10,8 | 1,38 | 1 |
| quiete (a 32, b 4) | 32 | 0 | 3 | 9 | 6 | 9 | 5 | 21,7 → 10,0 | 1,46 | 0 |
| **quiete + ε** | **35** | 0 | **6** | 9 | 6 | 9 | 5 | **21,7 → 6,3** | **1,61** | 4 |

Sui 16 lavori risolti da tutte le varianti (V): riferimento 10,6 s, mobilità
6,5 s, quiete 4,2 s, **quiete + ε 3,7 s** (0,80 M espansioni contro 3,62 M);
mediana 0,02 s per tutti (molti lavori brevi), 75° percentile 0,23 → 0,14 s,
massimo 5,3 → 2,6 s. Il guadagno della metà tenuta da parte conferma l'ordine
della taratura; il limite di TCA da solo, che in taratura pareggiava la
mobilità, qui risolve meno (30) ed è più lento sui comuni: toglie le discese ma
non guida la ricerca.

Grandezze secondarie (V, mediane per gruppo): riespansioni per prima
espansione 0,92 → 0,71 nelle aperture e 0,80 → 0,72 nel centro partita con
quiete + ε (la sola mobilità sale a 2,6 e 1,7: ε compensa); sostituzioni per
espansione nelle aperture 0,15 → 1,02 (con ε la tabella da 4 GiB si riempie:
si esplorano più nodi distinti); chiusure: il riferimento ne fa una (quella
finale, 7–23% del tempo nei lavori vicini), i dispositivi quasi nessuna;
profondità massima mediana: 100.000 → 44–133 (massima assoluta 3.217). Velocità per espansione:
nessun costo misurabile della valutazione (aperture: riferimento 533.000
esp./s, quiete + ε 546.000; il nodo cpu04 aveva un altro lavoro, quindi le
velocità sono indicative, i contatori no).

### Database 2–10 (job 36603, 74 lavori, entrambe le metà)

| Variante | Risolti | medio (20) | vicino (32) | r3vicino (22) | Comuni rif. → var. (s) | Media geom. |
|---|---:|---|---|---|---|---:|
| riferimento | 42 | 2 | 24 | 16 | — | 1,00 |
| mobilità | 52 | 9 | 24 | 19 | 48,3 → 28,6 | 1,27 |
| `tca-limite 2` | 49 | 6 | 24 | 19 | 48,3 → 44,7 | 1,01 |
| mobilità + ε | 55 | 11 | 24 | 20 | 48,3 → 25,4 | 1,31 |
| quiete (a 32, b 4) | 54 | 11 | 24 | 19 | 48,3 → 14,3 | 1,63 |

Con il database completo la valutazione `quiete` è la più veloce (×3,4 sui
42 comuni, massimo 16,4 → 7,5 s): le prese forzate portano più spesso dentro
il database. La combinazione con ε non è stata eseguita con il 2–10 (resta da
fare nel pilota).

## 4. Raccomandazione per il pilota

**Inizializzazione:** `--lab-mobilita entrambi --lab-valutazione quiete
--lab-val-a 32 --lab-val-b 4 --epsilon 1/4`. Impostazioni di accompagnamento:

- **`--mib-archivio 2048`** (almeno): con ε l'archivio da 1 GiB si riempie più
  spesso (mobilità + ε: 16 lavori su 62 `archivio_pieno`; 3 con 2 GiB). Con 28
  lavoratori e tabella da 4 GiB stanno nei 503 GB del nodo.
- **Tabella 4 GiB** come nel terzo giro (non è stata rimisurata: con ε le
  aperture sostituiscono circa una voce per espansione, quindi nelle aperture
  una tabella più grande, fino a ~10 GiB con 28 lavoratori, va misurata nel
  pilota).
- **`max_profondita` 10^5 invariato**: con il dispositivo la profondità
  massima mediana è di qualche decina di livelli e la massima osservata 3.217
  (con la sola mobilità 656); il limite resta una rete di sicurezza.
- **Guardia 10^4 invariata**: non è stata il fattore limitante (con i
  dispositivi la chiusura quasi non serve).
- **Budget**: gli IGNOTO ora consumano tutto il budget (10^8 espansioni sono
  circa 140–170 s con 28 processi) invece di fermarsi a 2–60 M per
  profondità. Il budget per lavoro va scelto sapendolo.

**Rischi.** (1) La valutazione è a mano (materiale, pesi a = 32, b = 4 scelti
su una griglia piccola): pesi sbagliati possono rendere la ricerca peggiore
della mobilità ([WS10]); in taratura tutti i pesi provati stanno fra 35 e 38
risolti. (2) ε aumenta il lavoro distinto: tabella e archivio si riempiono
prima (sopra). (3) Il campione è piccolo (126 lavori, 18 posizioni vecchie) e
le aperture non distinguono i dispositivi: nessun dato su che cosa accade a
10^9–10^10 espansioni. (4) La combinazione raccomandata non è stata eseguita
con il database 2–10. (5) Con ε il caso C5 di `grafi_obbligatori`, che presuppone ε = 0, non
trova più il ciclo che deve provare (sezione 7): serve una decisione sul test.
(6) TCA conserva il suo meccanismo di discesa: la
valutazione lo rende raro, non impossibile; se nel pilota ricompaiono arresti
per profondità, la cura provata è `--lab-tca-limite 2–4`, che non peggiora la
metà di taratura quando è combinata con la mobilità.

### Modifiche alla specifica che la raccomandazione richiederebbe (proposte)

1. RISOLUTORE 3.4: INIZ predefinita = mobilità × classe di valutazione per X
   (definizione di `iniz_valore` e delle due formule di `iniz_lab`), con i
   parametri a, b come parametri dichiarati in `configurazione.txt` (2.8, 9.5).
2. RISOLUTORE 3.3 e 12.1 S3: ε predefinito 1/4 invece di 0.
3. RISOLUTORE 2.8: `mib_archivio` predefinito 2048.
4. RISOLUTORE 4.2: annotare che l'argomento di [K10] («la maggior parte dei
   nodi ha solo figli normali») non vale nei finali di dame, con la misura di
   questo documento; facoltativamente il limite K di alzate consecutive come
   parametro del laboratorio (predefinito spento).
5. RISOLUTORE 12.4 D10: le discese oltre 10^5 erano TCA, non la profondità
   naturale dei `PERDE` in modo `certo`: con la mobilità i `PERDE` in `certo`
   del banco (v01B, v06B, v12W, x06B, Rx16W, X08B…) si risolvono con percorsi
   di 100–200 livelli.

## 5. Prove

- `contatori_benchmark` (job 36594): 14/14 lavori con contatori uguali al
  riferimento, 11 certificati accettati. Selftest: 16.573 controlli, 0 falliti.
- Banco del terzo giro con la diagnosi accesa: 52/52 lavori (base e mobilità)
  con contatori identici al job 36575.
- Suite completa e suite con l'opzione raccomandata: sezione 7.

## 6. Riproduzione

Dalla radice, con Git Bash, un lavoro per volta:

```sh
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 28 120 200 solver/cluster_jobs/lab1_01_diagnosi.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 28 120 200 solver/cluster_jobs/lab1_02_vaglio.sh solver core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 "/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 28 120 200 solver/cluster_jobs/lab1_03_verifica.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 16 100 64 solver/cluster_jobs/lab1_04_suite.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 8 30 16 solver/cluster_jobs/lab1_05_c5.sh solver core egdb egdb_raw verify ref corpus scripts docs
"/c/Program Files/Git/usr/bin/bash.exe" scripts/cluster/sol_job.sh lab1 16 60 64 solver/cluster_jobs/lab1_06_suite_senza_eps.sh solver core egdb egdb_raw verify ref corpus scripts docs
```

Il primo costruisce `dama_verify` e `dama_solver` (`cascadelake lto`, senza
PGO perché ogni opzione esegua lo stesso codice compilato) in `$BUILD/bin`; i
successivi li riusano. Riassunti senza rieseguire nulla:

```sh
python3 -I -B solver/tests/lab1_banco.py --riassunto _cluster/lab1/36603/verifica.json --riferimento base
python3 -I -B solver/tests/lab1_diagnosi.py _cluster/lab1/36594/diagnosi.json base
```

Risultati grezzi in `_cluster/lab1/<id>/` (`diagnosi.json`, `vaglio1.json`,
`vaglio2.json`, `taratura3.json`, `verifica.json`, `completo.json`, `.tsv`,
`ctest.log`). Sul portatile: solo compilazione a un thread e selftest.

## 7. Suite

Job **36605** (cpu02, 16 core, build Release su ``,
`DAMA_SOLVER_PROCESSI=4`, `DAMA_SOLVER_A_PROCESSI=2`, `ctest -j4`), con
`-DSOLVER_TEST_LAB1_OPZIONI="--lab-mobilita entrambi --lab-valutazione quiete
--lab-val-a 32 --lab-val-b 4 --epsilon 1/4"`:

| Test | Opzioni spente | Con l'opzione raccomandata (`lab1_*`) |
|---|---|---|
| selftest, figli_generatore, grafi_corpus, grafi_obbligatori, grafi_casuali, differenziale, robustezza, reali_V, classifica_database, lettori_database, lettori_sintetici, contatori_benchmark | tutti PASS | grafi_corpus, grafi_casuali, differenziale, robustezza, reali: PASS; **grafi_obbligatori: FALLITO solo il caso C5** (sotto) |
| ablazione_A | falliscono solo i tre strati PERDE k = 5 ammessi: **16/20, 13/20, 13/20**, risolti **229** (m = 1) e **229** (m = 2), come nel riferimento | **risolti 238 (m = 1) e 239 (m = 2)**; PERDE k = 5: 20/20 e 18/20 (m = 1, B e W), 20/20 e 19/20 (m = 2); un solo strato sotto quota (m = 1 W perde k = 5, 18/20 contro 95%) |

Il test dell'ablazione, che misura proprio le prove che il riferimento non
chiude entro 60 s, migliora di 9–10 lavori su 240 per ogni m; gli strati PERDE
k = 5 passano da 16/13/16/13 a 20/18/20/19.

**Il caso C5 di `grafi_obbligatori`.** È un grafo di 8 nodi costruito perché
df-pn **con ε = 0 e TCA spento** cicli senza fine, e il test chiede che con TCA
spento la radice si risolva attraverso uno stallo e la chiusura. Il job
**36607** lo ha eseguito con ciascuna componente: riferimento, mobilità
(`--iniz mobilita` e `--lab-mobilita entrambi`), valutazione `quiete`:
2 stalli, PASS; **`--epsilon 1/4` da solo**: risolto in 12 espansioni senza
stallo, quindi il test fallisce (lo stesso con mobilità + ε e con la
raccomandazione completa). Non è un risultato sbagliato (esito PERDE corretto,
certificato accettato): con ε la premessa del caso (il ciclo infinito) non c'è
più. Il test non è stato toccato. Proposta per il coordinatore: fissare
`--epsilon 0/1` nella riga di comando del caso C5 (che parla di ε = 0), oppure
accettare questo caso come atteso nelle esecuzioni con ε. La guardia con
chiusura resta provata dal caso C5 nell'esecuzione predefinita.

Job **36608**: la suite `lab1_*` con la valutazione **senza** ε
(`--lab-mobilita entrambi --lab-valutazione quiete --lab-val-a 32 --lab-val-b
4`): grafi_obbligatori (compreso C5), grafi_corpus, grafi_casuali,
differenziale, robustezza, reali: **tutti PASS**; ablazione: risolti 236 (m = 1)
e 237 (m = 2), PERDE k = 5 18/18/19/18, falliscono solo strati PERDE k = 5
(ammessi); `check_ctest.py` accetta. Quindi la valutazione senza ε passa
l'intera suite; ε, già parametro della specifica, è l'unica componente che
urta il caso C5.

## 8. Problemi aperti e prossimi passi

- **Aperture.** Nessun dispositivo risolve una posizione a 20–24 pezzi entro
  10^8 espansioni, quindi lì i dispositivi si confrontano solo con grandezze
  indirette. Servono budget del pilota (10^9–10^10) e il gestore, che scompone
  le aperture in lavori più piccoli.
- **Imparare le stime.** I lavori risolti producono certificati con il lavoro
  per figlio (`figli.txt`): sono dati per tarare a e b, o una piccola funzione
  dei pezzi (pedine, dame, avanzamento, distanza dal database), sui costi
  osservati, con la censura degli IGNOTO dichiarata. È il passo naturale dopo
  una valutazione a mano che già vale ×3.
- **Libro di Kingsrow come guida.** Per scegliere quale lato provare prima e
  quale mossa di X tentare per prima (DESIGN fase 5, «libro come suggerimento
  non fidato»): nelle aperture l'ordine dei figli conta più delle stime.
- **TCA.** Il limite K è una toppa misurata; una versione più pulita sarebbe
  alzare le soglie solo quando un figlio vecchio è sul cammino di un ciclo
  vero (SNDA/[K10]) o usare la profondità di scoperta in modo meno grossolano.
- **ε con il database 2–10 e tabelle più grandi**: da misurare nel pilota.
- **Rumore.** Una sola esecuzione per variante (contatori deterministici); i
  tempi hanno il rumore di 28 processi e, nel job 36603, di un altro lavoro
  sul nodo.
