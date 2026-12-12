# Le uscite dal libro: quanto costa dimostrare dove il libro finisce

Registro del lavoro «uscite» (copia `libro/uscite`, 16 novembre 2026). Segue
`docs/LIBRO_COME_GUIDA.md`, sezione 3.1. Il libro non entra mai in una prova: qui serve solo a
scegliere quali posizioni misurare.

## La domanda

Lo «scheletro di prova» dell'obiettivo X («X non perde») segue il libro: nei nodi di X la figlia
migliore per X, nei nodi dell'avversario tutte le risposte legali. Lo scheletro esce dal libro in
26 121 punti per il Bianco e 66 377 per il Nero. Il 95% sono risposte dell'avversario che il libro
non ha analizzato.

L'ipotesi da controllare: «una risposta fuori dal libro di solito è una mossa peggiore, quindi
dimostrare "X non perde" dopo di essa costa molto meno che su una posizione del libro con gli
stessi pezzi». Finora tutte le misure erano su posizioni lungo le linee del libro, mai sulle
uscite.

## In breve

- **Sì, un'uscita costa meno, ma non è gratis.** Una posizione dopo una risposta fuori dal libro
  costa meno della sorella nel libro con gli stessi pezzi in 9 strati su 10 (probabilità che costi
  meno 0,64–0,83). Si chiude con 10⁸ espansioni nel 90–100% dei casi fino a 22 pezzi, contro il
  48–78% dei controlli; la mediana è circa 10 volte più bassa (intervalli da 2 a oltre 100). A
  21–22 pezzi la mediana è ancora qualche milione di espansioni. Il guadagno vale due–quattro pezzi.
- **Le uscite dove X non ha una mossa del libro (5%) non sono più economiche** dei controlli.
- **Lo scheletro non sbaglia mai nel campione**: 0 `PERDE_INDIZIO` su 1 207 lavori singoli
  (378 uscite A e 293 B risolte) e su 13 chiusure del gestore. Errore sotto lo 0,8% fra le uscite
  risolvibili; sulle non risolte non si sa.
- **Che cosa predice il costo**: i pezzi, e «X deve prendere subito» (metà delle uscite, costa
  meno). Il punteggio del libro del genitore e il materiale non predicono nulla.
- **Il conto dello scheletro intero.** Il 92–95% delle uscite (≈ 23 400 su 25 500 per il Bianco,
  ≈ 61 700 su 64 700 per il Nero) si chiude con lavori singoli: ≈ 2 e ≈ 5 ore-nodo. Delle
  restanti, il gestore ne chiude circa tre quarti con 10⁸–2·10⁹ espansioni l'una: qualche decina
  di ore-nodo (intervallo 3–260). **Restano ≈ 600 uscite del Bianco e ≈ 800 del Nero (intervalli
  90–2 900 e 100–5 800) che 11 minuti di gestore non chiudono: costo ignoto, almeno 6·10⁹
  ciascuna.** Il totale dello scheletro è quindi almeno ≈ 10¹² espansioni per obiettivo più una
  parte ignota, che decide tutto.
- Lavori 36863, 36874 (singoli), 36883, 36897, 36904 (gestore); gli ultimi due su un nodo saturo
  da altri (carico ~800): i loro non chiusi non sono confrontabili.

## 1. La popolazione delle uscite

`libro.py uscite` rifà lo scheletro di `esaurimento` (stessa visita, stessa scelta) e scrive ogni
uscita con il generatore di riferimento `ref/`. I conteggi degli archi coincidono con quelli di
LIBRO_COME_GUIDA (24 827 e 62 615 risposte fuori dal libro; 1 294 e 3 762 posizioni di X senza
mossa del libro).

Tre tipi di posizione, tutte con X al tratto e obiettivo X:

- **A**: la posizione **dopo** una risposta dell'avversario che non è nel libro;
- **B**: una posizione del libro in cui X non ha una mossa del libro (foglia del libro);
- **C** (controllo): una posizione del libro nello scheletro, raggiunta con una risposta
  dell'avversario che è nel libro, da un nodo dell'avversario che ha anche almeno un'uscita. È la
  «sorella» di un'uscita: cambia solo se la risposta era nel libro o no.

Si contano le **posizioni distinte** (la stessa uscita raggiunta da due genitori si dimostra una
volta sola). Gli archi sono poco di più (molteplicità 1,02–1,03).

**Strati per pezzi** della posizione da dimostrare (dopo la risposta). I dispari vanno con il
pari successivo: «19-20» contiene le posizioni con 19 e 20 pezzi. Le posizioni con al più 10
pezzi sono nel database: costo zero. 11–14 pezzi in un solo strato.

| obiettivo | pezzi | A posizioni (archi) | B | C |
|---|---|---:|---:|---:|
| W | ≤ 10 | 0 | 0 | 0 |
| W | 11-14 | 238 (241) | 46 | 1 |
| W | 15-16 | 1 903 (1 931) | 304 | 29 |
| W | 17-18 | 10 256 (10 569) | 607 | 1 409 |
| W | 19-20 | 8 342 (8 537) | 316 | 2 036 |
| W | 21-22 | 3 363 (3 441) | 21 | 1 098 |
| W | 23-24 | 105 (108) | 0 | 62 |
| W | totale | 24 207 (24 827) | 1 294 | 4 635 |
| B | ≤ 10 | 204 (211) | 12 | 31 |
| B | 11-14 | 2 056 (2 101) | 131 | 222 |
| B | 15-16 | 5 099 (5 195) | 630 | 281 |
| B | 17-18 | 19 245 (19 777) | 2 206 | 2 352 |
| B | 19-20 | 24 965 (25 655) | 642 | 5 998 |
| B | 21-22 | 8 234 (8 544) | 125 | 2 761 |
| B | 23-24 | 1 086 (1 132) | 16 | 488 |
| B | totale | 60 889 (62 615) | 3 762 | 12 133 |

Caratteristiche a costo zero, sulla popolazione intera:

| | A, Bianco | A, Nero | C, Bianco | C, Nero |
|---|---:|---:|---:|---:|
| X deve prendere subito | 52% | 53% | 28% | 27% |
| X ha una sola mossa legale | 42% | 43% | | |
| la risposta dell'avversario era una presa | 1,8% | 2,1% | | |
| materiale (pezzi) a favore di X | 6,3% | 6,0% | 1,9% | 2,6% |
| materiale a sfavore di X | 1,4% | 2,2% | 2,0% | 2,3% |

Lettura: metà delle risposte fuori dal libro offrono un pezzo (X è costretto a prendere), quasi
sempre come cambio: dopo la risposta il materiale è pari nel 92% dei casi. Una risposta fuori dal
libro non è quindi di solito una mossa che perde materiale; è più spesso una mossa che forza un
cambio.

## 2. Il campione e la misura

**Campione** (`libro.py campione-uscite --seme 20261116`, sha256 della lista
`a842584892500b9c0b1fc45d66119e99b7066027be3582b347a736dd23399919`): per ogni obiettivo × strato ×
tipo, 40 posizioni prese a caso senza ripetizione (20 nello strato 11-14; tutte se lo strato ne ha
meno). 1 207 lavori. La lista si rigenera con

```
python3 -I -B tools/libro/libro.py uscite --grafo _libro/grafo.tsv --uscita _libro_carico/uscite.tsv
python3 -I -B tools/libro/libro.py campione-uscite --popolazione _libro_carico/uscite.tsv \
    --seme 20261116 --uscita _libro_carico/campione.txt
```

(`_libro/grafo.tsv` è quello di LIBRO_COME_GUIDA; dati derivati dal libro, mai nel repository.)

**Lavoro singolo**: un lavoro per posizione, obiettivo X, modo `indizi`, database 2–10, opzioni
raccomandate del laboratorio 1 più `--lab-pezzi 3/2 --lab-pezzi-dn 3/2 --tabella-crescente 500000`,
tetto della tabella 1 024 MiB (come in `libro_01_affidabilita.sh`), archivio 2 048 MiB, budget
10⁸ espansioni (limite di tempo 1 800 s, mai raggiunto se non detto). Esiti: `NON_PERDE` con
certificato controllato `VALIDO` dal verificatore non modificato; `PERDE_INDIZIO` (X perde se le
etichette del database sono giuste); non risolto. Script `tools/libro/cluster/uscite_01_singoli.sh`,
tabelle `tools/libro/analizza_uscite.py`.

**Gestore** (sezione 5): sulle posizioni a 19–22 pezzi che il lavoro singolo non risolve, la
configurazione raccomandata di `CATENA_UNICA.md` §5 (copia `dama-insieme`): `--catena 0`, tabella
che cresce, senza `--catena-unica` e senza `--libro`; 28 core, 11 minuti per bersaglio. Script
`tools/libro/cluster/uscite_02_gestore.sh`.

Il carico del nodo è scritto per ogni lavoro; le conclusioni usano solo esiti, espansioni e
secondi di CPU.


## 3. Lavori singoli (lavori 36863 e 36874)

Lavoro **36863** (strati 19-20 e 21-22, 461 lavori, 23 minuti) e **36874** (gli altri strati,
746 lavori, 25 minuti), cpu04, 28 core. Carico all'avvio **24 e 26**: sul nodo c'erano già 4
lavori di altri. I secondi di CPU sono quindi indicativi e probabilmente gonfiati (mediana 2,7 µs
per espansione); espansioni ed esiti no.

**1 207 lavori, nessun errore, 917 `NON_PERDE` tutti `VALIDO`, 0 `PERDE_INDIZIO`, 290 non
risolti a 10⁸.**

### 3.1 Per strato

Risolti e costo. «mediana su tutti»: i non risolti contano come «più di 10⁸»; intervalli al 95%
(Wilson per le frazioni, bootstrap per le mediane).

| X | pezzi | tipo | n | risolti | esp. dei risolti q1 / mediana / q3 | mediana su tutti (IC 95%) |
|---|---|---|---:|---|---|---|
| W | 11-14 | A | 20 | 20 (100%) | 1,7·10⁴ / 1,1·10⁵ / 1,7·10⁵ | 1,1·10⁵ |
| W | 11-14 | B | 20 | 19 (95%) | 1,6·10⁵ / 7,9·10⁵ / 2,0·10⁶ | 9,5·10⁵ |
| W | 11-14 | C | 1 (tutte) | 1 | 2,4·10⁷ | 2,4·10⁷ |
| W | 15-16 | A | 40 | 39 (98%) | 3,6·10⁴ / 4,0·10⁵ / 3,5·10⁶ | 5,0·10⁵ (1,3·10⁵ – 2,0·10⁶) |
| W | 15-16 | B | 40 | 39 (98%) | 2,1·10⁵ / 2,1·10⁶ / 6,5·10⁶ | 2,2·10⁶ (1,1·10⁶ – 3,6·10⁶) |
| W | 15-16 | C | 29 (tutte) | 26 (90%) | 1,6·10⁶ / 3,9·10⁶ / 1,5·10⁷ | 6,4·10⁶ (2,7·10⁶ – 1,5·10⁷) |
| W | 17-18 | A | 40 | 39 (98%) | 4,3·10⁴ / 9,4·10⁵ / 2,8·10⁶ | 9,4·10⁵ (2,4·10⁵ – 2,2·10⁶) |
| W | 17-18 | B | 40 | 38 (95%) | 6,9·10⁵ / 2,5·10⁶ / 1,1·10⁷ | 2,6·10⁶ (1,2·10⁶ – 9,1·10⁶) |
| W | 17-18 | C | 40 | 27 (68%) | 2,9·10⁶ / 5,9·10⁶ / 1,4·10⁷ | 1,4·10⁷ (7,2·10⁶ – 6,2·10⁷) |
| W | 19-20 | A | 40 | 36 (90%) | 8,6·10⁴ / 8,0·10⁵ / 3,2·10⁶ | 9,8·10⁵ (3,3·10⁵ – 2,3·10⁶) |
| W | 19-20 | B | 40 | 35 (88%) | 1,1·10⁶ / 2,0·10⁶ / 9,2·10⁶ | 2,3·10⁶ (1,6·10⁶ – 9,2·10⁶) |
| W | 19-20 | C | 40 | 26 (65%) | 1,4·10⁶ / 3,3·10⁶ / 1,7·10⁷ | 1,7·10⁷ (4,8·10⁶ – > 10⁸) |
| W | 21-22 | A | 40 | 30 (75%) | 5,6·10⁵ / 2,8·10⁶ / 9,8·10⁶ | 8,4·10⁶ (2,3·10⁶ – 2,6·10⁷) |
| W | 21-22 | B | 21 (tutte) | 11 (52%) | 3,0·10⁶ / 1,1·10⁷ / 2,5·10⁷ | 4,9·10⁷ (1,2·10⁷ – > 10⁸) |
| W | 21-22 | C | 40 | 26 (65%) | 3,6·10⁶ / 1,0·10⁷ / 1,9·10⁷ | 2,3·10⁷ (1,1·10⁷ – > 10⁸) |
| W | 23-24 | A | 40 | 12 (30%) | 2,0·10⁶ / 1,1·10⁷ / 2,2·10⁷ | > 10⁸ |
| W | 23-24 | C | 40 | 1 (2%) | 3,7·10⁷ | > 10⁸ |
| B | 11-14 | A | 20 | 20 (100%) | 3 / 380 / 6,6·10³ | 380 |
| B | 11-14 | B | 20 | 20 (100%) | 1,1·10⁴ / 1,1·10⁵ / 7,1·10⁵ | 1,1·10⁵ |
| B | 11-14 | C | 20 | 20 (100%) | 3 / 253 / 1,2·10⁴ | 253 |
| B | 15-16 | A | 40 | 40 (100%) | 2,5·10⁴ / 2,8·10⁵ / 1,5·10⁶ | 2,8·10⁵ (1,1·10⁵ – 1,0·10⁶) |
| B | 15-16 | B | 40 | 38 (95%) | 2,0·10⁵ / 1,2·10⁶ / 2,7·10⁶ | 1,2·10⁶ (8,2·10⁵ – 2,3·10⁶) |
| B | 15-16 | C | 40 | 36 (90%) | 3,3·10⁵ / 2,2·10⁶ / 8,2·10⁶ | 2,5·10⁶ (1,2·10⁶ – 6,4·10⁶) |
| B | 17-18 | A | 40 | 38 (95%) | 1,2·10⁵ / 7,2·10⁵ / 1,8·10⁶ | 8,6·10⁵ (2,7·10⁵ – 1,6·10⁶) |
| B | 17-18 | B | 40 | 39 (98%) | 4,4·10⁵ / 1,8·10⁶ / 5,7·10⁶ | 1,9·10⁶ (1,1·10⁶ – 3,8·10⁶) |
| B | 17-18 | C | 40 | 31 (78%) | 1,1·10⁶ / 3,7·10⁶ / 1,2·10⁷ | 9,3·10⁶ (3,1·10⁶ – 1,5·10⁷) |
| B | 19-20 | A | 40 | 39 (98%) | 1,4·10⁵ / 6,7·10⁵ / 4,0·10⁶ | 7,7·10⁵ (3,5·10⁵ – 1,5·10⁶) |
| B | 19-20 | B | 40 | 36 (90%) | 8,2·10⁵ / 3,9·10⁶ / 1,4·10⁷ | 5,3·10⁶ (2,9·10⁶ – 1,2·10⁷) |
| B | 19-20 | C | 40 | 27 (68%) | 6,4·10⁵ / 2,0·10⁶ / 5,6·10⁶ | 5,6·10⁶ (2,1·10⁶ – 4,8·10⁷) |
| B | 21-22 | A | 40 | 36 (90%) | 6,6·10⁵ / 2,4·10⁶ / 1,1·10⁷ | 3,1·10⁶ (1,6·10⁶ – 1,0·10⁷) |
| B | 21-22 | B | 40 | 15 (38%) | 3,7·10⁶ / 6,3·10⁶ / 1,2·10⁷ | > 10⁸ (3,2·10⁷ – > 10⁸) |
| B | 21-22 | C | 40 | 19 (48%) | 5,7·10⁵ / 5,2·10⁶ / 1,7·10⁷ | > 10⁸ (1,7·10⁷ – > 10⁸) |
| B | 23-24 | A | 40 | 29 (72%) | 3,9·10⁶ / 8,6·10⁶ / 1,9·10⁷ | 1,7·10⁷ (8,3·10⁶ – 2,9·10⁷) |
| B | 23-24 | B | 16 (tutte) | 3 (19%) | 9,3·10⁶ / 1,3·10⁷ / 1,9·10⁷ | > 10⁸ |
| B | 23-24 | C | 40 | 6 (15%) | 2,8·10⁶ / 1,3·10⁷ / 2,5·10⁷ | > 10⁸ |

### 3.2 Uscita contro controllo

P = probabilità che un'uscita presa a caso costi meno di un controllo preso a caso dello stesso
strato (due non risolti contano mezzo); 0,5 = nessuna differenza. Il rapporto delle mediane ha
spesso solo un limite inferiore, perché la mediana del controllo è sopra il budget.

| X | pezzi | A: P (IC 95%) | A: rapporto mediane C/A (IC 95%) | B: P (IC 95%) |
|---|---|---|---|---|
| W | 15-16 | **0,73** (0,61 – 0,85) | 13 (2 – 75) | 0,65 (0,51 – 0,78) |
| W | 17-18 | **0,83** (0,73 – 0,91) | 15 (5 – 115) | **0,72** (0,61 – 0,83) |
| W | 19-20 | **0,77** (0,67 – 0,87) | 18 (4 – ∞) | **0,67** (0,55 – 0,78) |
| W | 21-22 | 0,62 (0,49 – 0,75) | 2,8 (0,6 – ∞) | 0,42 (0,29 – 0,58) |
| W | 23-24 | **0,64** (0,57 – 0,71) | non definito (30% contro 2% risolti) | – |
| B | 11-14 | 0,52 (0,34 – 0,71) | ≈ 1 (entrambi poche centinaia di espansioni) | 0,27 (0,11 – 0,44) |
| B | 15-16 | **0,73** (0,61 – 0,83) | 9 (2,6 – 30) | 0,58 (0,46 – 0,69) |
| B | 17-18 | **0,79** (0,68 – 0,88) | 11 (3,3 – 41) | **0,70** (0,58 – 0,81) |
| B | 19-20 | **0,75** (0,65 – 0,85) | 7 (2,3 – 120) | 0,58 (0,45 – 0,70) |
| B | 21-22 | **0,74** (0,62 – 0,85) | > 32 (2,6 – ∞) | 0,44 (0,33 – 0,56) |
| B | 23-24 | **0,79** (0,70 – 0,88) | non definito (72% contro 15% risolti) | 0,52 (0,42 – 0,64) |

(W 11-14: un solo controllo nella popolazione, nessun confronto.)

Che cosa dicono:

- **Sì: una risposta fuori dal libro costa meno della sorella nel libro.** In 9 strati su 10
  con un confronto l'uscita A è più economica in modo netto (P 0,64–0,83, intervallo sopra 0,5).
  Nell'unico rimasto (W 21-22) va nella stessa direzione, ma con 40 + 40 posizioni non si
  distingue dal caso. A 11-14 pezzi (Nero) entrambe costano quasi nulla.
- **Di quanto: circa un ordine di grandezza sulla mediana** (rapporti 7–18 dove sono definiti;
  intervalli da 2 a oltre 100). Un numero preciso non si può dare: la mediana dei controlli a 19+
  pezzi è vicina o sopra il budget, quindi il rapporto ha un limite inferiore (2–4) e spesso
  nessun limite superiore. In frazione risolta la differenza è più leggibile: 90–100% delle
  uscite contro 65–78% dei controlli a 17–20 pezzi; 72% contro 15% (Nero) e 30% contro 2%
  (Bianco) a 23–24 pezzi.
- **Ma un'uscita non è gratis.** A 19–22 pezzi la mediana di un'uscita A è ancora 10⁶–10⁷
  espansioni, e una su dieci (una su quattro per il Bianco a 21-22) non si chiude a 10⁸. Il
  risparmio sposta il muro di circa due–quattro pezzi, non lo elimina: un'uscita a 21-22 costa
  più o meno come un controllo a 17-18.
- **Le posizioni di X senza mossa del libro (B) non sono più economiche** dei controlli, se non
  poco a 17–20 pezzi; a 21–24 pezzi sono care quanto o più (19–52% risolte). Il libro si ferma lì
  perché la linea è difficile, non perché l'avversario ha sbagliato. Sono il 5% delle uscite.

### 3.3 Quanto spesso lo scheletro è sbagliato

**Mai, nel campione.** Nessun `PERDE_INDIZIO` su 1 207 lavori: 0 su 378 uscite A risolte e 0 su
293 uscite B risolte (più 0 su 246 controlli risolti). Con 378 uscite A risolte il tasso d'errore della
scelta del libro per X fra le uscite risolvibili è sotto lo 0,8% (limite superiore al 95%,
«regola del tre»); per strato, con 30–40 risolti, sotto il 7–10%.

Ciò che non si sa: sulle uscite non risolte (62 A e 64 B nel campione) non c'è un esito. Se lo
scheletro sbaglia, sbaglia più probabilmente lì: in LIBRO_COME_GUIDA le sconfitte costavano in
mediana 10 volte le non sconfitte. Il campione non lo esclude.

### 3.4 Che cosa predice il costo di un'uscita

Correlazione di rango (Spearman) fra il costo delle uscite A (non risolti in fondo, a pari
merito) e caratteristiche a costo zero, dentro ogni strato (n = 40). Con n = 40 un valore sotto
±0,31 non si distingue da zero.

| X | pezzi | punteggio del genitore (visto da X) | materiale di X | X deve prendere | mosse di X |
|---|---|---:|---:|---:|---:|
| W | 15-16 | −0,13 | – | −0,31 | +0,33 |
| W | 17-18 | +0,14 | −0,13 | −0,32 | +0,19 |
| W | 19-20 | −0,03 | −0,05 | −0,30 | +0,28 |
| W | 21-22 | +0,26 | −0,34 | −0,17 | +0,20 |
| W | 23-24 | +0,12 | +0,15 | −0,31 | +0,25 |
| B | 15-16 | −0,27 | −0,33 | −0,64 | +0,58 |
| B | 17-18 | −0,12 | −0,08 | +0,10 | +0,05 |
| B | 19-20 | −0,32 | +0,11 | −0,34 | +0,35 |
| B | 21-22 | +0,32 | +0,35 | −0,33 | +0,38 |
| B | 23-24 | −0,33 | −0,07 | −0,31 | +0,22 |

- **Il numero di pezzi** è il predittore forte (tabella 3.1): la mediana cresce di circa un
  ordine di grandezza fra 17-18 e 23-24, e a 23-24 una parte grande non si chiude.
- **«X deve prendere subito»** (metà delle uscite) è l'unica caratteristica con il segno stabile:
  costa meno (circa −0,3 in 8 strati su 10). È coerente: la risposta fuori dal libro offre spesso
  un cambio, e il cambio forzato toglie pezzi e scelte. Le «mosse di X» dicono la stessa cosa.
- **Il punteggio del libro del genitore non predice il costo**: il segno cambia da strato a
  strato, mai oltre ±0,33. Il **materiale** dopo la risposta è pari nel 92% dei casi e non predice
  nulla. Le risposte che sono a loro volta una presa sono il 2%: troppo poche per dire qualcosa.
- Uso pratico: per ordinare le uscite (prima le economiche) bastano pezzi e «presa forzata»; il
  punteggio di Kingsrow non aggiunge informazione sul costo.

## 4. Quanto costa tutto lo scheletro

Lo scheletro di X è dimostrato quando è dimostrata ogni sua uscita (A e B): le posizioni del
libro dentro lo scheletro si chiudono da sole, per composizione, una volta chiuse le uscite sotto
di loro. I controlli C non entrano nel conto.

Metodo: per ogni strato, popolazione × media del campione. Le uscite si dividono in due parti:

- **parte risolta**: le uscite che un lavoro singolo chiude entro 10⁸ espansioni. Il loro costo
  è misurato; la stima è popolazione × (somma delle espansioni dei risolti / n).
- **parte aperta**: le uscite oltre 10⁸. Di loro si sa solo che costano più di 10⁸ in un lavoro
  singolo. Il loro numero è stimato (frazione non risolta × popolazione).

Ore-nodo = espansioni × 2,7 µs / 28 core. I 2,7 µs sono la mediana misurata su un nodo
condiviso (carico 24–26 da altri lavori): probabilmente il 20–30% in più del vero. Le espansioni
sono il numero affidabile.

### 4.1 Il Bianco non perde (25 501 uscite distinte)

| pezzi | uscite (A + B) | risolte nel lavoro singolo | espansioni della parte risolta (IC 95%) | ore-nodo | uscite oltre 10⁸ (IC 95%) |
|---|---:|---|---|---|---|
| 11-14 | 284 | 39/40 | 3,1·10⁸ | 0,01 | 2 (0 – 50) |
| 15-16 | 2 207 | 78/80 | 6,8·10⁹ | 0,2 | 56 (9 – 280) |
| 17-18 | 10 863 | 77/80 | 3,5·10¹⁰ | 0,9 | 290 (50 – 1 400) |
| 19-20 | 8 658 | 71/80 | 2,4·10¹⁰ | 0,6 | 870 (350 – 2 000) |
| 21-22 | 3 384 | 41/61 | 2,2·10¹⁰ | 0,6 | 850 (480 – 1 370) |
| 23-24 | 105 | 12/40 | 4,6·10⁸ | 0,01 | 74 (57 – 86) |
| **totale** | **25 501** | | **8,8·10¹⁰ (4,4 – 14·10¹⁰)** | **2,3 (1,2 – 3,7)** | **2 100 (950 – 5 200)** |

### 4.2 Il Nero non perde (64 651 uscite distinte)

| pezzi | uscite (A + B) | risolte nel lavoro singolo | espansioni della parte risolta (IC 95%) | ore-nodo | uscite oltre 10⁸ (IC 95%) |
|---|---:|---|---|---|---|
| ≤ 10 | 216 | database | 0 | 0 | 0 |
| 11-14 | 2 187 | 40/40 | 2,3·10⁹ | 0,06 | 0 (0 – 350) |
| 15-16 | 5 729 | 78/80 | 1,3·10¹⁰ | 0,35 | 32 (9 – 550) |
| 17-18 | 21 451 | 77/80 | 3,7·10¹⁰ | 1,0 | 1 000 (280 – 3 500) |
| 19-20 | 25 607 | 75/80 | 5,8·10¹⁰ | 1,5 | 690 (140 – 3 400) |
| 21-22 | 8 359 | 51/80 | 7,1·10¹⁰ | 1,9 | 900 (390 – 2 000) |
| 23-24 | 1 102 | 32/56 | 1,0·10¹⁰ | 0,27 | 310 (180 – 480) |
| **totale** | **64 651** | | **1,9·10¹¹ (1,1 – 3,0·10¹¹)** | **5,1 (2,8 – 7,9)** | **2 950 (990 – 10 200)** |

(Gli intervalli dei totali sono la somma degli estremi degli strati: prudenti.)

### 4.3 Che cosa vuol dire

- **Il 92–95% delle uscite è alla portata di oggi**: circa 23 400 su 25 500 per il Bianco e
  61 700 su 64 700 per il Nero si chiudono con un lavoro singolo da 10⁸ espansioni, con
  certificato. Tutte insieme costano qualche ora-nodo: circa **2 ore-nodo per il Bianco e 5 per il
  Nero** (intervalli 1–4 e 3–8). È poco.
- **Il conto vero sta nelle altre 2 100 (Bianco) e 2 950 (Nero) uscite**, con intervalli larghi
  (950–5 200 e 1 000–10 000): sono per lo più a 17–22 pezzi, più quasi tutte quelle a 23–24. Di
  queste si sa solo che costano più di 10⁸ ciascuna. **Limite inferiore del totale:
  3,0·10¹¹ espansioni (Bianco) e 4,9·10¹¹ (Nero), cioè almeno 8 e 13 ore-nodo. Sopra, ignoto.**
- Quanto costano queste uscite aperte lo dice solo il gestore (sezione 5).
- Le stime per strato si appoggiano su 40 posizioni: la parte aperta di uno strato con 1–4 non
  risolti su 40 ha un intervallo di un fattore 5–20. Per stringerla servono più posizioni proprio
  negli strati dove la frazione non risolta è piccola ma la popolazione grande (17–20 pezzi,
  30 000–45 000 uscite): 200 posizioni per strato darebbero un intervallo di circa un fattore 2.

## 5. Il gestore sulle posizioni che il lavoro singolo non chiude (lavori 36883, 36897, 36904)

**Bersagli**: fra i non risolti a 10⁸ degli strati 19-20 e 21-22, per obiettivo 6 uscite A e 6
controlli C presi a caso (seme 20261116, `analizza_uscite.py --bersagli-gestore`), alternando gli
strati. Per il Nero le uscite A non risolte erano solo 5: tutte. 23 bersagli, uscite e controlli
alternati nello stesso lavoro. Configurazione raccomandata di CATENA_UNICA §5 (`--catena 0`,
tabella che cresce, B0 = 10⁶, budget massimo 256 B0, `--memoria-gb 160`, 28 processi), senza
`--catena-unica` e senza `--libro`. 11 minuti per bersaglio.

**Carico**: lavoro 36883 normale (carico 17–31 da altri lavori, un picco di 564 per qualche
minuto); **36897 e 36904 su un nodo con carico 780–840** (un lavoro di altri ha saturato cpu04
per tutta la loro durata). In quei due lavori il gestore ha fatto molte meno espansioni in 11
minuti (1,3–3·10⁹ invece di 5–7·10⁹ per i non chiusi). Quindi: chi si chiude, si chiude con le
espansioni dette (numero affidabile); chi non si chiude in 36897/36904 **non** dice quanto
costerebbe su un nodo libero.

| bersaglio | strato | lavoro | esito | espansioni | lavori |
|---|---|---|---|---:|---:|
| AW_21_22_16 | W 21-22, uscita | 36883 | **NON_PERDE** `VALIDO` | 7,1·10⁸ | 191 |
| AW_19_20_23 | W 19-20, uscita | 36883 | **NON_PERDE** `VALIDO` | 5,5·10⁸ | 90 |
| AW_21_22_35 | W 21-22, uscita | 36883 | non chiuso | > 6,0·10⁹ | 439 |
| AW_19_20_13 | W 19-20, uscita | 36883 | **NON_PERDE** `VALIDO` | 5,2·10⁸ | 229 |
| AW_21_22_36 | W 21-22, uscita | 36897* | **NON_PERDE** `VALIDO` | 1,7·10⁸ | 51 |
| AW_19_20_28 | W 19-20, uscita | 36897* | non chiuso | > 2,9·10⁹ | 73 |
| AB_21_22_12 | B 21-22, uscita | 36897* | **NON_PERDE** `VALIDO` | 2,2·10⁹ | 180 |
| AB_19_20_05 | B 19-20, uscita | 36897* | **NON_PERDE** `VALIDO` | 7,7·10⁷ | 8 |
| AB_21_22_33 | B 21-22, uscita | 36904* | **NON_PERDE** `VALIDO` | 1,0·10⁸ | 35 |
| AB_21_22_10 | B 21-22, uscita | 36904* | non chiuso | > 1,3·10⁸ | 8 |
| AB_21_22_38 | B 21-22, uscita | 36904* | **NON_PERDE** `VALIDO` | 6,8·10⁸ | 73 |
| CW_21_22_39 | W 21-22, controllo | 36883 | **NON_PERDE** `VALIDO` | 3,0·10⁹ | 216 |
| CW_19_20_32 | W 19-20, controllo | 36883 | non chiuso | > 5,1·10⁹ | 291 |
| CW_21_22_31 | W 21-22, controllo | 36883 | non chiuso | > 6,9·10⁹ | 413 |
| CW_19_20_22 | W 19-20, controllo | 36883 | **NON_PERDE** `VALIDO` | 1,0·10⁹ | 245 |
| CW_21_22_01 | W 21-22, controllo | 36897* | non chiuso | > 1,6·10⁹ | 69 |
| CW_19_20_34 | W 19-20, controllo | 36897* | non chiuso | > 1,3·10⁹ | 196 |
| CB_21_22_12 | B 21-22, controllo | 36897* | non chiuso | > 1,3·10⁸ | 9 |
| CB_19_20_02 | B 19-20, controllo | 36897* | **NON_PERDE** `VALIDO` | 2,2·10⁹ | 253 |
| CB_21_22_34 | B 21-22, controllo | 36904* | non chiuso | > 3,0·10⁹ | 69 |
| CB_19_20_09 | B 19-20, controllo | 36904* | **NON_PERDE** `VALIDO` | 5,2·10⁸ | 160 |
| CB_21_22_03 | B 21-22, controllo | 36904* | non chiuso | > 1,7·10⁹ | 168 |
| CB_19_20_16 | B 19-20, controllo | 36904* | **NON_PERDE** `VALIDO` | 1,7·10⁹ | 266 |

(* nodo con carico 780–840. Nessuna sconfitta: tutti i chiusi sono `NON_PERDE`, certificato
`VALIDO` nella cartella con la sola chiusura. Due non chiusi, AB_21_22_10 e CB_21_22_12, hanno
fatto 8–9 lavori con il 96% degli slot fermi: il gestore aspettava un solo lavoro lungo, sul nodo
saturo.)

Che cosa dicono:

- **Uscite: 8 chiuse su 11** (73%, IC 95% 43–90%), con 0,8–22·10⁸ espansioni, mediana
  5,4·10⁸, media 6,3·10⁸ (IC bootstrap 2,7–11·10⁸). **Controlli: 5 su 12** (42%, IC 19–68%), con
  5–30·10⁸, mediana 1,7·10⁹. Stessa direzione dei lavori singoli: anche fra le posizioni «dure»
  l'uscita si chiude più spesso e con meno lavoro, ma con 11 + 12 casi la differenza non è
  dimostrata (le frazioni 8/11 e 5/12 non si distinguono al 95%).
- **Una posizione «dura» per il lavoro singolo non è quasi mai un muro per il gestore**: tre
  quarti delle uscite oltre 10⁸ si chiudono con 1–20 volte quel lavoro. Chi non si chiude in 11
  minuti su nodo libero (AW_21_22_35, e i controlli CW_19_20_32, CW_21_22_31) costa più di
  5–7·10⁹: lì comincia la parte davvero ignota.
- Nessuna sconfitta nemmeno qui: lo scheletro tiene anche sulle uscite difficili chiuse (8 su 8).

### 5.1 La parte aperta dello scheletro, con il gestore

Applicando questi numeri alla parte aperta della sezione 4 (uscite oltre 10⁸ nel lavoro
singolo; ore-nodo con 2,5 µs CPU per espansione, quella del gestore a carico normale, / 28 core):

| | Bianco | Nero |
|---|---|---|
| uscite oltre 10⁸ (sezione 4) | 2 100 (950 – 5 200) | 2 950 (990 – 10 200) |
| di cui che il gestore chiude, al 73% (43–90%) | ~1 560 | ~2 150 |
| loro costo, a 6,3·10⁸ ciascuna | **~1·10¹² espansioni, ~24 ore-nodo** (intervallo 0,1–5·10¹², 3–130 ore-nodo) | **~1,4·10¹² espansioni, ~34 ore-nodo** (intervallo 0,1–10·10¹², 3–260 ore-nodo) |
| che il gestore non chiude in 11 minuti, al 27% (10–57%) | **~580 (90 – 2 900)** | **~800 (100 – 5 800)** |
| loro costo | **ignoto**: più di ~6·10⁹ ciascuna su nodo libero, cioè **almeno 3,5·10¹² (≥ 90 ore-nodo)** al valore centrale | **ignoto**: almeno 4,8·10¹² (≥ 120 ore-nodo) al valore centrale |

(Gli intervalli sono il prodotto degli estremi: larghi, perché i fattori hanno 8–11 osservazioni.
Il limite di 6·10⁹ viene da un solo bersaglio di uscita non chiuso a carico normale: è
un'indicazione, non una misura.)

## 6. Risposta, limiti e prossime misure

**Risposta alla domanda.** L'affermazione è **vera nella direzione, esagerata nella misura**.
Un'uscita del tipo «risposta fuori dal libro» costa meno della sorella nel libro con gli stessi
pezzi in 9 strati su 10 (P 0,64–0,83), con un vantaggio di circa un ordine di grandezza sulla
mediana (intervalli da 2 a oltre 100 volte). Non è «molto più economica» nel senso di gratis: a
21–22 pezzi la mediana è ancora qualche milione di espansioni e una su dieci (una su quattro per
il Bianco) supera 10⁸. Il risparmio vale circa due–quattro pezzi. Le uscite in cui è X a non
avere una mossa del libro (5% del totale) non sono più economiche.

**Lo scheletro come piano è affidabile**: 0 sconfitte su 378 uscite A risolte, 293 B e 8 chiuse
dal gestore. L'errore, se c'è, sta nelle uscite non risolte.

**Che cosa è alla portata oggi**: il 92–95% delle uscite (circa 23 400 per il Bianco, 61 700 per
il Nero), con lavori singoli, in circa 2 + 5 ore-nodo. Altre ~1 500 + 2 150 con il gestore in
qualche decina di ore-nodo (intervallo 3–260). **Restano circa 600 uscite del Bianco e 800 del
Nero (intervalli 90–2 900 e 100–5 800)** che neppure 11 minuti di gestore chiudono: il loro costo
è ignoto, almeno 6·10⁹ ciascuna, e la prova dello scheletro intero dipende da loro.

**Che cosa il campione non può dire**:

- il numero esatto di uscite oltre 10⁸ negli strati grandi (17–20 pezzi): 1–5 non risolte su 40
  danno intervalli di un fattore 5–20; servono circa 200 posizioni per strato per un fattore 2;
- se le uscite sono più economiche dei controlli anche fra le posizioni dure: 8/11 contro 5/12
  non si distingue dal caso; servirebbero circa 40 + 40 bersagli del gestore;
- il costo delle uscite che il gestore non chiude in 11 minuti: nessuna misura.

**Prossime misure, in ordine di utilità**:

1. **Le ~600 + 800 uscite dure**: 10–20 di esse con il gestore a tempo lungo (60–120 minuti) su
   nodo libero, per sapere se sono 10¹⁰ o 10¹² l'una. È il numero che decide il costo totale.
2. **Un campione di 200 uscite A per strato a 17–22 pezzi** (≈ 1 600 lavori singoli, due lavori
   da 28 core): stringe il numero di uscite dure a un fattore 2.
3. **Prima la presa forzata**: «X deve prendere subito» è l'unica caratteristica che predice un
   costo minore; un gestore che ordina le uscite per pezzi e presa forzata chiude prima la massa
   facile. Il punteggio di Kingsrow non serve a questo.
4. Ripetere 36897/36904 su nodo libero: i non chiusi di quei due lavori non sono confrontabili
   con 36883.

## 7. Registro dei lavori sul cluster (etichetta `uscite`, nodo cpu04)

| Lavoro | Carico all'avvio | Core / min / GB | Contenuto | Esito |
|---|---|---|---|---|
| 36863 | 24 (4 lavori di altri) | 28 / 120 / 150 | lavori singoli, strati 19-20 e 21-22, 461 posizioni | completo in 23 min; 336 `VALIDO`, 0 `PERDE_INDIZIO` |
| 36874 | 26 (coda degli altri) | 28 / 120 / 150 | lavori singoli, gli altri strati, 746 posizioni | completo in 25 min; 581 `VALIDO`, 0 `PERDE_INDIZIO` |
| 36883 | 17 (picco 564 per pochi minuti) | 28 / 110 / 190 | gestore, 8 bersagli × 11 min | completo; 5 chiusi `VALIDO` |
| 36897 | 8, poi **780–840** per quasi tutta la corsa | 28 / 110 / 190 | gestore, 8 bersagli × 11 min | completo; 4 chiusi `VALIDO`; non chiusi non confrontabili |
| 36904 | **785–795** per tutta la corsa | 28 / 100 / 190 | gestore, 7 bersagli × 11 min | completo; 4 chiusi `VALIDO`; non chiusi non confrontabili |

Tabelle dei lavori singoli: `python3 -I -B tools/libro/analizza_uscite.py --risultati
_cluster/uscite/36863/singoli_a.json _cluster/uscite/36874/singoli_b.json --popolazione
_libro_carico/uscite.tsv --strati _libro_carico/campione.txt.strati.tsv`. Tabelle del gestore:
`_cluster/uscite/<lavoro>/riassunto.md`.

## Come riprodurre

1. `libro.py uscite` e `libro.py campione-uscite --seme 20261116` (sezione 2).
2. Dividere la lista: strati 19-20 e 21-22 in `tools/libro/_carico_uscite/singoli_a.txt`, il resto
   in `singoli_b.txt` (un file per lavoro: lo script esegue ogni `singoli*.txt` presente);
   `SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_job.sh uscite 28 120 150
   tools/libro/cluster/uscite_01_singoli.sh solver manager core egdb egdb_raw verify ref corpus
   scripts docs tools`.
3. `analizza_uscite.py ... --bersagli-gestore _libro_carico/gestore_tutti.txt` (seme 20261116),
   uscite e controlli alternati, 8 + 8 + 7 righe in `tools/libro/_carico_uscite/gestore.txt` una
   corsa alla volta; `... sol_job.sh uscite 28 110 190 tools/libro/cluster/uscite_02_gestore.sh ...`.

`tools/libro/_carico_uscite/` e `_libro_carico/` sono ignorati da git: le liste sono derivate dal
libro e non entrano nel repository; si rigenerano dagli script e dal seme.

## File cambiati

- `tools/libro/libro.py`: sottocomandi `uscite` e `campione-uscite` (funzioni `scheletro`,
  `tratti_ref`, `materiale`, `strato`).
- `tools/libro/analizza_uscite.py` (nuovo): tabelle per strato, confronti, predittori,
  estrapolazione, scelta dei bersagli del gestore.
- `tools/libro/cluster/uscite_01_singoli.sh`, `tools/libro/cluster/uscite_02_gestore.sh` (nuovi).
- `.gitignore`: `tools/libro/_carico_uscite/`.
- questo documento.

Nessuna modifica a `verify/`, `egdb_raw/`, `core/`, `solver/src`, `manager/gestore`.

## 8. Prova pilota sulle uscite dure

La sezione 5.1 lascia aperta la domanda che decide il costo dello scheletro: quanto costa
un'uscita che il gestore non chiude in 11 minuti, decine o migliaia di miliardi di espansioni? E il
gestore avanza o si ferma? Qui ogni bersaglio ha fino a 100 minuti su 28 core.

### 8.1 Le regole, fissate prima della prima corsa

**Coda** (`tools/libro/pilota_uscite.py coda --seme 20261117`, sha256 della lista
`e1de5534a6d02d1721e6ab4ceaf066ef676a8ca239ce88d834bcacedff95e246`). Venti bersagli, in quest'ordine:

| # | bersaglio | X | tipo | pezzi | perché |
|---:|---|---|---|---:|---|
| 1 | AW_21_22_35 | W | A | 22 | aperto dopo 6,0·10⁹ nel gestore, nodo normale |
| 2 | AW_19_20_28 | W | A | 20 | aperto nel gestore, nodo saturo |
| 3 | AB_21_22_10 | B | A | 22 | aperto nel gestore, nodo saturo |
| 4–11 | AW_21_22_27, _34, _07, _08, _12, _00, AW_19_20_26, AW_21_22_02 | W | A | 19–22 | le 8 uscite A del Bianco non risolte a 10⁸ mai date al gestore (ordine a caso col seme) |
| 12–17 | AW_23_24_27, AB_23_24_25, AW_23_24_35, AB_23_24_37, AW_23_24_10, AB_23_24_07 | W/B alternati | A | 23–24 | 3 + 3 non risolte a 10⁸, a caso col seme |
| 18–20 | BB_21_22_12, BW_19_20_03, BW_21_22_12 | B, W, W | B | 19–22 | 3 posizioni di X senza mossa del libro non risolte a 10⁸, a caso col seme |

**Configurazione**: quella di CATENA_UNICA §5 come nella copia: `crea --politica pn --finestra 168
--continuazione si --catena 0 --resoconto leggero --perdite indizio --dividi utile`, B0 = 10⁶,
budget massimo 256 B0, lavoratore `--mib-tabella-max 4096 --tabella-crescente 500000 --lab-pezzi
3/2 --lab-pezzi-dn 3/2` più le opzioni raccomandate del laboratorio 1; `esegui --esecutore
servizio --sessioni 400 --istantanea 20000 --memoria-gb 160 --anticipa si --gestione-sessioni
costo`, 28 processi, lavoro da 190 GB. Niente `--catena-unica`, niente `--libro`. Script
`tools/libro/cluster/uscite_03_pilota.sh`; binari tenuti in `$BUILD/bin/pilota-*` con l'impronta
dei sorgenti (ricompilati solo se cambiano).

**Tempo**: un lavoro del cluster = 120 minuti. Il primo bersaglio corre fino a 100 minuti. Se si
chiude e restano almeno 25 minuti, parte il successivo con il tempo che resta: se non si chiude,
la corsa è **parziale** e il bersaglio torna in testa alla coda per una corsa intera. Un
bersaglio che corre 100 minuti senza chiudersi è **aperto** ed esce dalla coda.

**Affamato**: misuro la CPU ricevuta da tutto il nostro albero di processi (somma esatta dei
figli raccolti, `pilota_uscite.py misura`) e gli slot occupati (dalla traccia del gestore). Una
corsa è **affamata** se i lavoratori in esecuzione hanno ricevuto in media meno di mezzo core
ciascuno (CPU ricevuta < 0,5 × secondi-slot occupati). È la regola «meno di metà di 28 core»
corretta per gli slot che il gestore lascia fermi da sé (sezione 5: fino al 96% su un nodo
saturo), che non sono colpa del carico. Riporto anche la frazione semplice di 28 core. Una corsa
affamata torna in coda una volta.

**Traiettoria**: ogni 3 minuti, accanto al gestore (`pilota_uscite.py traiettoria`, solo lettura
della cartella di stato): CPU ricevuta, memoria (RSS dell'albero), `/proc/loadavg`, lavori decisi
e con esito, nodi del grafo del gestore (divisi, chiusi, aperti), figli della radice chiusi. Dopo
la corsa, dalla traccia e dai lavori: espansioni fatte nel tempo (contate alla fine di ogni lavoro)
e slot occupati. **Non disponibile senza cambiare il gestore**: i numeri di prova e di confutazione
della radice. Il gestore li calcola in memoria a ogni decisione (`politica.numeri`) ma non li
scrive né nel registro né nella traccia; ricostruirli da fuori vuol dire rifare la macchina
logica del gestore. Basterebbe una riga di traccia nel gestore (vedi 8.9).

**Ripresa in un lavoro successivo**: dopo ogni corsa aperta misuro la cartella di stato per
parti, la copia di `dama_gestore esporta` con e senza pacchi (e compressa), e riavvio la copia per
90 secondi per vedere se riparte. Nulla viene copiato in `/work`.

### 8.2 Il campione allargato (fissato prima dei risultati)

200 uscite A per obiettivo × strato 17-18, 19-20, 21-22: le 40 già misurate più 160 nuove a caso
(`pilota_uscite.py campione --seme 20261118`), **tutte** rifatte con tetto della tabella 4 096 MiB
(la riga raccomandata del lavoratore), stesse altre opzioni e budget 10⁸. Le misure a 1 024 MiB
restano come sono; per le 40 vecchie si confrontano i due tetti. Memoria: fino a ~4 GiB di tabella
+ 2 GiB di archivio per lavoro, quindi **24 lavori in parallelo** su 28 core in un lavoro da 190 GB.
Due lavori del cluster (uno per obiettivo), dopo i primi quattro lavori della prova pilota.

**Regola per allungare la coda**: fra le uscite del campione allargato non risolte a 10⁸ con il
tetto 4 096, negli strati 19-20 e 21-22, non già in coda: 3 per obiettivo, le prime di un ordine a
caso con il seme 20261119 (`pilota_uscite.py estendi`), in fondo alla coda, prima il Bianco.

### 8.3 Lavoro 36912 (cpu05, nodo condiviso)

Le due prove d'invio su cpu04 sono state rifiutate dal wrapper senza messaggio (codice 1 al
momento di `qsub`, nessun lavoro creato). Il coordinatore ha spostato la prova su cpu05, poi su
cpu03 (nodo vuoto) dal secondo lavoro. **36912 ha girato su cpu05 accanto a 6 lavori di altri**
(carico 25–65 durante le corse, compreso il nostro): i suoi risultati restano, segnati come «nodo
condiviso». Binari compilati in 34 s e tenuti in `$BUILD/bin` (5,7 MB).

| bersaglio | corsa | esito | minuti | espansioni fatte | CPU ricevuta | quota di 28 core | µs CPU / esp. | lavori | picco PSS |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| AW_21_22_35 | intera | **NON_PERDE**, certificato `VALIDO` nella cartella con la sola chiusura | 66 | **3,86·10¹⁰** | 93 060 s | 84% | 2,41 | 706 | 143 GiB |
| AW_19_20_28 | **parziale** (34 min) | non chiuso | 34 | > 2,23·10¹⁰ | 47 468 s | 83% | 2,13 | 515 | 130 GiB |

Nessuna corsa affamata: 83–84% di 28 core ricevuti, con il 17–19% di slot lasciati liberi dal
gestore (circa un core per lavoratore in esecuzione). AW_19_20_28 torna in testa alla coda per una
corsa intera.

Traiettoria di AW_21_22_35 (ogni 6 minuti; «espansioni»: contate alla fine di ogni lavoro, quindi
in ritardo e senza gli anticipi; la CPU ricevuta è la misura continua):

| min | espansioni | CPU ricevuta (s) | carico | lavori decisi / con esito | nodi del grafo (divisi / chiusi / aperti) |
|---:|---:|---:|---:|---|---|
| 6 | 2,2·10⁹ | 8 653 | 67 | 105 / 90 | 70 (9 / 2 / 59) |
| 12 | 5,1·10⁹ | 16 909 | 51 | 425 / 407 | 70 (9 / 28 / 33) |
| 24 | 1,0·10¹⁰ | 32 394 | 65 | 563 / 485 | 193 (26 / 44 / 123) |
| 36 | 1,4·10¹⁰ | 50 227 | 52 | 639 / 517 | 248 (31 / 53 / 164) |
| 48 | 1,9·10¹⁰ | 68 155 | 46 | 669 / 557 | 261 (32 / 56 / 173) |
| 60 | 2,3·10¹⁰ | 86 047 | 45 | 686 / 638 | 262 (33 / 75 / 154) |
| 66 | 2,5·10¹⁰ | 92 953 | 34 | 744 / 689 | 293 (36 / 86 / 172) — radice chiusa |

Traiettoria di AW_19_20_28 (corsa parziale):

| min | espansioni | CPU ricevuta (s) | lavori decisi / con esito | nodi del grafo (divisi / chiusi / aperti) |
|---:|---:|---:|---|---|
| 6 | 3,1·10⁹ | 8 658 | 94 / 73 | 65 (10 / 1 / 54) |
| 12 | 7,1·10⁹ | 16 497 | 424 / 410 | 65 (10 / 22 / 33) |
| 18 | 9,8·10⁹ | 23 739 | 598 / 448 | 250 (35 / 29 / 186) |
| 24 | 1,2·10¹⁰ | 32 585 | 623 / 466 | 250 (35 / 29 / 186) |
| 34 | 1,4·10¹⁰ | 45 886 | 623 / 496 | 250 (35 / 29 / 186) |

Che cosa dicono:

- **La prima uscita dura costa decine di miliardi, non migliaia**: AW_21_22_35, aperta dopo
  6·10⁹ nel lavoro 36883, si chiude con 3,9·10¹⁰ espansioni fatte (66 minuti, ~26 ore-core).
  Il gestore ha avanzato con regolarità: i nodi chiusi del suo grafo crescono da 28 a 86, la CPU
  è spesa a ritmo costante, nessun tratto fermo.
- AW_19_20_28 nei suoi 34 minuti ha dato una traiettoria diversa: dopo il 18° minuto il grafo è
  fermo (250 nodi, 29 chiusi, 623 lavori decisi) mentre la CPU continua: il gestore lavora su
  catene lunghe dentro gli stessi nodi. Non si può ancora dire se è «avanza lentamente» o «fermo»:
  serve la corsa intera.
- La colonna «figli della radice chiusi» resta 0 anche quando la radice si chiude: la radice è un
  nodo di X, che si chiude con il certificato di un lavoro sulla radice stessa o di un nipote, non
  attraverso i figli registrati. Non è un indicatore utile; resta nel file della traiettoria.
- La memoria (RSS dell'albero) conta più volte le pagine condivise del database: il numero
  affidabile è il picco PSS del riassunto (130–143 GiB su 160 permessi).

**Ripresa in un lavoro successivo** (misurata su AW_19_20_28 dopo 34 minuti): la cartella di stato
è 2,05 GB (certificati 1,05 GB, cartelle dei lavori 0,68 GB, pacchi 0,32 GB, registro 0,3 MB).
`esporta` senza pacchi: **1,05 GB, 180 MB compressi**; con i pacchi 2,05 GB. Riavviata per 90
secondi, la copia esportata **riparte** (generazione 2, stesso grafo, nuovi lavori lanciati). Per
AW_21_22_35 dopo 66 minuti: 6,9 GB (certificati 2,9 GB). Quindi dopo 100 minuti ci si può
aspettare circa 3–4 GB di certificati, cioè **0,5–0,7 GB compressi senza pacchi** per bersaglio.
`$BUILD` (quota piccola) non basta; `/work` (50 GB condivisi, 28,8 GB usati) sì, per due o tre
bersagli. Non l'ho fatto: va deciso dal coordinatore.

### 8.4 Ripresa fra lavori: regole (decise dal coordinatore dopo 36912, prima di 36927)

- Un bersaglio che finisce aperto una corsa intera (≥ 95 minuti) conserva la sua copia esportata
  senza pacchi, compressa, in `$BUILD/ripresa/<bersaglio>/exp.tgz` (su `/work`): al più 3 bersagli
  e 3 GB in tutto; niente salvataggio se `/work` supera 40 GB usati. La copia si cancella appena il
  bersaglio si chiude o viene abbandonato.
- Dopo ogni bersaglio aperto: si continua **una volta** (altri 100 minuti) prima di passare alla
  coda solo se la traiettoria si muoveva nell'ultimo terzo della corsa (nodi chiusi del grafo o
  lavori decisi ancora in crescita); altrimenti si va avanti e lo si dice «fermo». Una terza corsa
  solo se anche la seconda si muoveva.
- Le corse continuate si contano a parte: espansioni totali dei pezzi, lavoro rifatto dalla ripresa
  (le sessioni sospese non sopravvivono alla fine di un lavoro: il tentativo successivo di un nodo
  rifà quello interrotto; `pilota_uscite.py riprendi` lo misura dal registro), e se la ripresa è
  la stessa ricerca (stesso registro rigiocato: stesso grafo, stessi fatti, stesse decisioni già
  prese) o di fatto una nuova.
- I numeri di prova e confutazione della radice: il gestore non si cambia; il coordinatore chiede
  una riga di traccia a chi lavora sul gestore.

### 8.5 Lavoro 36927 (cpu03, nodo vuoto)

Carico all'avvio 0,08: le nostre corse sono l'unico carico, quindi anche i tempi sono affidabili.
Binari riusati (stessa impronta dei sorgenti).

| bersaglio | corsa | esito | minuti | espansioni fatte | CPU ricevuta | quota di 28 core | µs CPU / esp. | lavori | picco PSS |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| AW_19_20_28 | intera (seconda corsa: la prima, parziale, in 36912) | **NON_PERDE**, certificato `VALIDO` nella cartella con la sola chiusura | 79 | **7,17·10¹⁰** | 110 648 s | 84% | 1,54 | 1 006 | 141 GiB |

La corsa è ripartita da zero (la parziale di 36912 non è stata conservata): il costo è quello di
questa corsa sola. Il bersaglio successivo (AB_21_22_10) non è partito: restavano 22 minuti, meno
dei 25 della regola. Nessuna corsa affamata.

| min | espansioni | CPU ricevuta (s) | carico | lavori decisi / con esito | nodi del grafo (divisi / chiusi / aperti) |
|---:|---:|---:|---:|---|---|
| 12 | 8,6·10⁹ | 15 222 | 21 | 580 / 435 | 223 (30 / 28 / 165) |
| 24 | 1,7·10¹⁰ | 32 862 | 24 | 623 / 486 | 250 (35 / 29 / 186) |
| 36 | 2,4·10¹⁰ | 50 524 | 24 | 683 / 535 | 283 (39 / 32 / 212) |
| 48 | 2,9·10¹⁰ | 68 132 | 24 | 738 / 584 | 311 (42 / 38 / 231) |
| 60 | 3,6·10¹⁰ | 85 667 | 22 | 775 / 766 | 321 (43 / 69 / 209) |
| 72 | 4,3·10¹⁰ | 101 433 | 25 | 1 003 / 946 | 414 (53 / 113 / 248) |
| 79 | 4,5·10¹⁰ | 110 119 | 6 | 1 031 / 967 | 424 (54 / 117 / 254) — radice chiusa |

Che cosa dice:

- **Seconda uscita dura chiusa, di nuovo decine di miliardi**: 7,2·10¹⁰ espansioni, 79 minuti,
  ~31 ore-core. La prima corsa parziale (34 minuti, 2,2·10¹⁰) si era fermata proprio nel tratto
  piatto: anche qui fra il 18° e il 30° minuto il grafo resta a 250 nodi e 29 chiusi, poi riprende
  a crescere (32, 38, 69, 113 nodi chiusi) fino alla chiusura. **Un tratto piatto di 10–15 minuti
  nel grafo non vuol dire «fermo»**: il gestore lavora con lavori lunghi (budget fino a 256·10⁶)
  dentro gli stessi nodi, e i chiusi arrivano a ondate. Per giudicare «fermo» servono la CPU spesa
  e almeno un terzo di corsa senza crescita.
- Sul nodo vuoto la CPU per espansione è 1,54 µs, contro 2,1–2,4 µs su cpu05 condiviso: la banda
  di memoria condivisa pesa circa il 40–55%. Le espansioni restano la misura che conta.

**Cambi di piano (coordinatore, dopo 36927)**: dal lavoro successivo a 36927-bis il nodo è cpu05
(vuoto); un lavoro già inviato su cpu03 resta lì, con il suo carico registrato (24 core di altri su
112). Un'analisi consegnata oggi (`SCHELETRI_DEL_LIBRO.md`, copia `dama-scheletri`) propone uno
scheletro diverso con 2 097 + 3 912 uscite invece di 25 501 + 64 651: da qui in poi conta soprattutto
**quanto costa un'uscita dura e se il gestore continua ad avanzare**, meno il conteggio delle uscite
dure di questo scheletro. Perciò il campione allargato di 8.2 passa **in fondo** al piano, dopo le
corse lunghe e una continuazione di un bersaglio aperto ancora in movimento.

**Invii rifiutati, la causa** (trovata dal coordinatore): non un limite, ma i fine riga Windows
(CRLF) nello script del lavoro dopo una mia modifica: `qsub` risponde «script contains cr, lf» e il
wrapper nasconde il messaggio. Tutti i miei file riscritti con soli LF; prima di ogni invio controllo
che lo script non contenga `\r`. Lavoro 3 = **36947** su cpu05 (vuoto).

**Cambio di metodo (coordinatore e responsabile, durante 36947)**: dopo 36947 il resto della coda
gira in **un solo lavoro lungo** (fino a 1 800 minuti, `scripts/cluster/sol_lungo.sh`, script
`tools/libro/cluster/uscite_04_pilota_lungo.sh`), senza laptop né VPN fra un bersaglio e l'altro.
Ogni bersaglio corre fino a 100 minuti; a 100 minuti, se è aperto e la sua traiettoria si muoveva
nell'ultimo terzo (nodi chiusi o lavori decisi in crescita), **la stessa corsa prosegue fino a 200
minuti** (`pilota_uscite.py sorveglia`); altrimenti si ferma come «aperto, fermo». Questo sostituisce
la ripresa in un lavoro successivo (8.4): niente copie, niente lavoro rifatto. Un bersaglio parte
solo se restano almeno 25 minuti; una corsa tagliata dalla fine del lavoro è parziale.
`$OUT/avanzamento.txt` ha una riga all'inizio e alla fine di ogni bersaglio; i risultati parziali si
ritirano con `scripts/cluster/sol_ritira.sh`. Il campione allargato (8.2) resta in fondo, con
`sol_job.sh` su cpu05, dopo la fine del lavoro lungo.

### 8.6 Lavoro 36947 (cpu05, vuoto)

| bersaglio | corsa | esito | minuti | espansioni fatte | CPU ricevuta | quota di 28 core | slot liberi | µs CPU / esp. | lavori | picco PSS |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AB_21_22_10 | intera | **aperto, fermo** | 100 | > 3,61·10¹⁰ | 48 371 s | 29% | **72%** | 1,34 | 216 | 145 GiB |

| min | espansioni | CPU ricevuta (s) | lavori decisi / con esito | nodi del grafo (divisi / chiusi / aperti) |
|---:|---:|---:|---|---|
| 12 | 2,2·10⁹ | 3 518 | 28 / 25 | 15 (4 / 0 / 11) |
| 24 | 3,6·10⁹ | 5 653 | 44 / 43 | 26 (5 / 8 / 13) |
| 36 | 9,7·10⁹ | 17 668 | 112 / 106 | 74 (10 / 20 / 44) |
| 48 | 1,5·10¹⁰ | 27 132 | 150 / 149 | 96 (12 / 31 / 53) |
| 60 | 2,0·10¹⁰ | 39 206 | 217 / 214 | 118 (14 / 44 / 60) |
| 72 | 2,1·10¹⁰ | 44 352 | 217 / 216 | 118 (14 / 44 / 60) |
| 84 | 2,1·10¹⁰ | 47 270 | 217 / 216 | 118 (14 / 44 / 60) |
| 100 | 2,1·10¹⁰ | 48 309 | 217 / 216 | 118 (14 / 44 / 60) |

- **Il primo bersaglio davvero fermo.** Fino al 60° minuto avanza come gli altri (44 nodi chiusi);
  dal 60° al 100° nessun lavoro nuovo deciso, nessun nodo chiuso, e la CPU scende a ~2,6 core su 28:
  il gestore aspetta un solo lavoro (o pochissimi) lungo, con il 72% degli slot fermi. È lo stesso
  bersaglio che in 36904 aveva fatto 8 lavori con il 96% degli slot fermi: **il problema è la
  forma del grafo, non il nodo** (questa corsa era su un nodo vuoto). Per la regola esce dalla coda
  come «aperto, fermo» (non viene ripreso). Costo noto: più di 3,6·10¹⁰ espansioni.
- Non affamato (CPU per slot occupato 1,04 core): la CPU bassa viene dagli slot che il gestore non
  riempie. Per il gestore: un nodo aperto con un unico lavoro in corso e nessuna alternativa da
  provare lascia 27 core fermi; dividerlo o lanciare in parallelo i figli migliorerebbe questi casi.
- La copia per la ripresa non è stata salvata: `quota` non risponde sul nodo di calcolo (nessuna
  misura dell'uso di `/work`), e comunque il bersaglio era fermo. Con il lavoro lungo la ripresa non
  serve più.

### 8.7 Il lavoro lungo 36957 (cpu05)

Inviato con `sol_lungo.sh uscite 28 1800 190` alle ~21:30 del 16 novembre; coda restante: 17
bersagli da AW_21_22_27 (righe 4–20 della tabella 8.1). Risultati a ogni ritiro qui sotto.

## 9. Uscite dure dello scheletro a costo minimo

L'analisi `SCHELETRI_DEL_LIBRO.md` (copia `dama-scheletri`, sezione 9) propone uno scheletro a
costo minimo (pavimento −3) con 2 097 uscite per il Bianco e 3 912 per il Nero; le sue uscite sono
più dure a parità di pezzi. Domanda: **le sue uscite oltre 10⁸ si chiudono con il gestore, e a che
costo?** È una popolazione diversa da quella della sezione 8: i risultati restano separati.

**Coda fissata prima di ogni corsa** (`pilota_uscite.py coda2 --seme 20261120`, dalle 582 uscite
non risolte di `candidati_gestore.txt`, sha256 `83dd770f…59b4`; coda sha256
`9e19347031f063e0526f3984349bc2fd57642d64cd8d3ef336183e9557231e1a`). A caso dentro ogni cella,
Bianco prima, bande di pezzi alternate:

| # | bersaglio | X | tipo | pezzi |
|---:|---|---|---|---|
| 1 | SAW_19_20_022 | W | A | 19-20 |
| 2 | SAW_21_22_116 | W | A | 21-22 |
| 3 | SAW_17_18_032 | W | A | 17-18 |
| 4 | SAW_23_24_017 | W | A | 23-24 |
| 5 | SAW_19_20_198 | W | A | 19-20 |
| 6 | SAW_21_22_018 | W | A | 21-22 |
| 7 | SAW_17_18_001 | W | A | 17-18 |
| 8 | SAW_23_24_010 | W | A | 23-24 |
| 9 | SAW_19_20_077 | W | A | 19-20 |
| 10 | SAW_21_22_071 | W | A | 21-22 |
| 11 | SBW_17_18_031 | W | B | 17-18 |
| 12 | SAW_19_20_182 | W | A | 19-20 |
| 13 | SAW_21_22_044 | W | A | 21-22 |
| 14 | SAB_19_20_177 | B | A | 19-20 |
| 15 | SAB_21_22_138 | B | A | 21-22 |
| 16 | SAB_23_24_029 | B | A | 23-24 |
| 17 | SAB_19_20_082 | B | A | 19-20 |
| 18 | SAB_21_22_127 | B | A | 21-22 |

Stessa configurazione, stesso script (`uscite_04_pilota_lungo.sh`, la coda dipende dall'etichetta)
e stesse regole del lavoro 36957: 100 minuti, fino a 200 nella stessa corsa se si muove ancora
nell'ultimo terzo, certificato della radice controllato nella cartella con la sola chiusura,
traiettoria ogni 3 minuti. Etichetta **`uscite2`**, nodo **cpu03** (con un lavoro di altri da 24
core su 112: tempi indicativi), 28 core, 1 800 minuti, 190 GB. Binari propri in
`/work/.../sol/uscite2/build/bin` (l'etichetta separa tutto).

Inviato: lavoro **36962** (`sol_lungo.sh uscite2`), cpu03 con 1 lavoro di altri presente.

### 8.8 Lavoro lungo 36957, primo ritiro (17 novembre, 00:30)

Dieci bersagli finiti, **tutti `NON_PERDE`, tutti con il certificato della radice `VALIDO` nella
cartella con la sola chiusura** (dal `riassunto.json` di ciascuno). Nella riga «fine» di
`avanzamento.txt` il campo `certificato` vale `-` per un errore del mio script: cercava la parola
«isolata», mentre minipilota scrive «…con la sola chiusura: {'verdetto': 'VALIDO', …}». Il
controllo è stato fatto ogni volta; solo la riga di riepilogo non lo riporta (corretto nello script
per i prossimi invii; i due lavori in corso hanno la copia vecchia). Nessuno è arrivato ai 100 minuti.

Nodo cpu05, carico 1–11 (solo il nostro lavoro).

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | certificati nella chiusura | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| AW_21_22_27 | 22 | NON_PERDE, `VALIDO` | 2,6 | 1,1·10⁹ | 2 588 | 39% | 8 | 47 GiB |
| AW_21_22_34 | 22 | NON_PERDE, `VALIDO` | 5,2 | 3,5·10⁸ | 648 | 93% | 8 | 17 GiB |
| AW_21_22_07 | 22 | NON_PERDE, `VALIDO` | 2,0 | 1,3·10⁸ | 244 | 94% | 2 | 12 GiB |
| AW_21_22_08 | 22 | NON_PERDE, `VALIDO` | 3,0 | 2,4·10⁸ | 486 | 91% | 10 | 12 GiB |
| AW_21_22_12 | 22 | NON_PERDE, `VALIDO` | 4,1 | 1,9·10⁹ | 3 996 | 38% | 2 | 67 GiB |
| AW_21_22_00 | 22 | NON_PERDE, `VALIDO` | 47,7 | **1,4·10¹⁰** | 20 864 | 75% | 10 | 83 GiB |
| AW_19_20_26 | 20 | NON_PERDE, `VALIDO` | 1,4 | 1,3·10⁸ | 275 | 89% | 9 | 9 GiB |
| AW_21_22_02 | 21 | NON_PERDE, `VALIDO` | 1,2 | 5,7·10⁸ | 1 187 | 41% | 6 | 37 GiB |
| AW_23_24_27 | 24 | NON_PERDE, `VALIDO` | 32,9 | **7,1·10⁹** | 13 717 | 76% | 20 | 120 GiB |
| AB_23_24_25 | 24 | NON_PERDE, `VALIDO` | 1,1 | 3,7·10⁸ | 1 052 | 34% | 8 | 34 GiB |

Che cosa dicono:

- **La maggior parte delle uscite «oltre 10⁸» non è dura per il gestore**: 7 su 10 si chiudono in
  1–5 minuti con 1,3·10⁸–1,9·10⁹ espansioni, cioè 1–20 volte il budget del lavoro singolo che le
  aveva lasciate aperte (a 1 024 MiB di tabella). Due costano 10¹⁰ (AW_21_22_00: 1,4·10¹⁰;
  AW_23_24_27: 7·10⁹).
- Molte corse brevi hanno l'85–94% di slot liberi: il gestore non riesce a dare lavoro a 28 core
  su un bersaglio che si chiude in un paio di minuti. Le espansioni restano la misura del costo.

**Conto per lo scheletro attuale (sezione 8, 13 bersagli finiti su 20)**: chiusi 12 (3,9·10¹⁰,
7,2·10¹⁰ e i 10 qui sopra), aperti e fermi 1 (AB_21_22_10, oltre 3,6·10¹⁰), aperti in movimento 0.
Le espansioni dei chiusi: mediana ~1·10⁹, massimo 7,2·10¹⁰.

### 9.1 Lavoro lungo 36962, primo ritiro (17 novembre, 00:30)

Nodo cpu03, carico 4–12 all'avvio dei bersagli (il lavoro di altri da 24 core più il nostro).

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | certificati nella chiusura | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SAW_19_20_022 | 20 | NON_PERDE, `VALIDO` | 4,4 | 2,1·10⁹ | 4 495 | 37% | 9 | 58 GiB |
| SAW_21_22_116 | 22 | NON_PERDE, `VALIDO` | 40,1 | **1,6·10¹⁰** | 25 338 | 64% | 21 | 136 GiB |

Conto per lo scheletro a costo minimo (2 bersagli finiti su 18): chiusi 2, aperti 0, fermi 0. In
corso: SAW_17_18_032 (dalle 23:15). Con 2 bersagli non si può ancora dire nulla sul confronto.

### 8.9 Lavoro lungo 36957, secondo ritiro (17 novembre, 03:30)

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|
| AW_23_24_35 | 24 | **aperto, fermo** (a 100 min: chiusi 26 → 26, decisi 151 → 151 fra il 66° e il 99° minuto) | 100 | > 1,5·10¹⁰ | 24 616 | 86% | 121 GiB |
| AB_23_24_37 | 24 | NON_PERDE, `VALIDO` | 2,3 | 1,2·10⁹ | 2 593 | 35% | 84 GiB |
| AW_23_24_10 | 24 | NON_PERDE, `VALIDO` | 4,0 | 1,7·10⁹ | 3 336 | 52% | 77 GiB |

In corso: AB_23_24_07 dalle 00:58, prolungato oltre i 100 minuti (si muoveva ancora).

**Com'è fatto un arresto** (i tre bersagli fermi finora, dalla traiettoria):

- AB_21_22_10 (36947): dal 72° al 100° minuto la CPU ricevuta equivale a ~1,15 core, carico del
  nodo ~1,2: **un solo lavoratore in esecuzione, 27 slot fermi**, nessuna decisione nuova per 40
  minuti. Il gestore aspetta un unico lavoro lungo.
- AW_23_24_35 (36957): dal 66° al 99° minuto ~1,1 core, carico 1,1: **un solo lavoro**, 86% di
  slot liberi sull'intera corsa; nessuna decisione nuova per 33 minuti.
- SAW_23_24_017 (36962, sezione 9): dal 72° al 100° minuto ~1,15 core, carico 1,3: **un solo
  lavoro**, 74% di slot liberi; nessuna decisione nuova.

Sono tutti e tre lo stesso fenomeno: il gestore non ha altri nodi da dare ai core liberi e aspetta
la fine di una catena lunga su un solo nodo. Non è il nodo del cluster (cpu05 e cpu03 vuoti o quasi)
e non è memoria. Qui serve lavoro sul gestore (dividere il nodo che resta, o lanciare i suoi figli
in parallelo al lavoro lungo); la prova pilota non può dire se questi bersagli si chiuderebbero.

**Conto per lo scheletro attuale (16 bersagli finiti su 20)**: chiusi 14, aperti e fermi 2
(AB_21_22_10 > 3,6·10¹⁰, AW_23_24_35 > 1,5·10¹⁰), aperti in movimento 0 (AB_23_24_07 in corso).

### 9.2 Lavoro lungo 36962, secondo ritiro (17 novembre, 03:30)

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | lavori | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SAW_17_18_032 | 18 | NON_PERDE, `VALIDO` | 72,6 | **6,2·10¹⁰** | 104 377 | 15% | 1 005 | 139 GiB |
| SAW_23_24_017 | 24 | **aperto, fermo** (a 100 min: chiusi 6 → 6, decisi 169 → 169 fra il 66° e il 99° minuto) | 100 | > 2,9·10¹⁰ | 45 310 | 74% | 168 | 151 GiB |

In corso: SAW_19_20_198 dalle 02:10. L'arresto di SAW_23_24_017 è descritto in 8.9 (un solo lavoro
in esecuzione, 27 core fermi).

**Conto per lo scheletro a costo minimo (4 finiti su 18)**: chiusi 3 (2,1·10⁹, 1,6·10¹⁰, 6,2·10¹⁰),
aperti e fermi 1 (> 2,9·10¹⁰), aperti in movimento 0.

### 8.10 Lavoro lungo 36957, fine (17 novembre, 06:06)

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|
| AB_23_24_07 | 24 | **aperto, in movimento a 200 min** (prolungato: chiusi 11 → 24, decisi 676 → 871 fra il 66° e il 99° minuto) | 200 | > 1,76·10¹¹ | 236 242 | 31% | 152 GiB |
| BB_21_22_12 | 22 | NON_PERDE, `VALIDO` | 3,6 | 3,0·10⁸ | 545 | 92% | 18 GiB |
| BW_19_20_03 | 19 | **aperto, fermo** (a 100 min: chiusi 3 → 3, decisi 24 → 24) | 100 | > 2,4·10⁹ | 6 790 | **96%** | 25 GiB |
| BW_21_22_12 | 22 | NON_PERDE, `VALIDO` | 2,2 | 6,1·10⁸ | 1 544 | 59% | 48 GiB |

Il lavoro si è chiuso da solo a coda vuota (06:06), dopo 8 h 40 min.

### 8.11 Bilancio della prova pilota sullo scheletro attuale (20 bersagli)

**Conti finali**: **chiusi 16** (tutti `NON_PERDE`, tutti con il certificato della radice `VALIDO`
nella cartella con la sola chiusura), **aperti e fermi 3** (AB_21_22_10, AW_23_24_35, BW_19_20_03),
**aperti e ancora in movimento a 200 minuti 1** (AB_23_24_07). Nessuna sconfitta (`PERDE_INDIZIO`).
Quindici bersagli erano del Bianco, cinque del Nero; tre di tipo B (X senza mossa del libro).

**Gli arresti sono un difetto del gestore, non la prova che le posizioni sono fuori portata.**
BW_19_20_03 ha la stessa forma degli altri tre (8.9), anzi più netta: dal 20° minuto un solo
lavoratore (carico 1,1–1,2), 96% degli slot liberi, 8 nodi nel grafo e nessuna decisione nuova per 80
minuti. Chi lavora sul gestore ha trovato la causa: un nodo su una linea forzata (una sola mossa
legale) viene prolungato senza limite invece di essere diviso, i suoi tentativi raddoppiano
(256 M … 4 G, l'ultimo ripartendo da zero), e siccome i risultati si consumano in ordine fisso, tutto
ciò che è stato deciso dopo aspetta. Un rimedio è in misura. Nei conti questi bersagli restano
**aperti**: non sappiamo quanto costerebbero con il gestore corretto.

**Costo dei 16 chiusi** (espansioni fatte, corsa singola dall'inizio):

| minimo | primo quartile | mediana | terzo quartile | massimo | media (IC 95% bootstrap) |
|---:|---:|---:|---:|---:|---:|
| 1,3·10⁸ | ~3·10⁸ | **~9·10⁸** | ~5·10⁹ | 7,2·10¹⁰ | 8,8·10⁹ (1,4·10⁹ – 1,9·10¹⁰) |

Dieci su sedici si chiudono in meno di 2·10⁹ e in pochi minuti; quattro costano 7·10⁹–7·10¹⁰
(33–79 minuti). La distribuzione ha una coda lunga: la media è dieci volte la mediana.

**I due aperti in movimento** (AB_23_24_07 qui; SAW_19_20_198 dello scheletro a costo minimo, 9.3):
i nodi chiusi crescono in modo circa lineare, a ondate, senza accelerare: AB_23_24_07 3 → 11 → 26 →
39 → 66 → 67 ai minuti 21, 63, 105, 126, 168, 200 (circa 0,35 al minuto), con due tratti piatti di
20–30 minuti in cui il carico scende a 7–8 (la stessa attesa su un lavoro lungo, più breve). Nello
stesso tempo il grafo cresce più in fretta: le foglie aperte passano da 126 a 298. **Nessun segno
di convergenza in 200 minuti**: si muove, ma non si vede quanto manchi. Non do stime puntuali.

**Lo scheletro intero, aggiornato.** Uscite oltre 10⁸ in un lavoro singolo (sezione 4): circa 2 100
per il Bianco (950–5 200) e 2 950 per il Nero (990–10 200). Dalla prova pilota, l'80% si chiude
(16/20, IC 58–92%) con una media di 8,8·10⁹ espansioni:

| | Bianco | Nero |
|---|---|---|
| parte già alla portata (lavori singoli, sezione 4) | 8,8·10¹⁰ esp. (~2 ore-nodo) | 1,9·10¹¹ esp. (~5 ore-nodo) |
| uscite dure che il gestore chiude | ~1 700 | ~2 350 |
| loro costo | **~1,5·10¹³ esp.** (IC 8·10¹¹ – 9·10¹³) | **~2,1·10¹³ esp.** (IC 8·10¹¹ – 2·10¹⁴) |
| in ore-nodo (1,5 µs CPU per espansione, 28 core pieni) | ~220 (12 – 1 400) | ~310 (12 – 2 700) |
| uscite dure ancora aperte (20%, IC 8–42%) | **~430 (80 – 2 200)**, costo ignoto, oltre 10¹⁰ quasi tutte | **~590 (80 – 4 200)**, costo ignoto |

Le ore-nodo sono un minimo: il gestore lascia liberi dal 15 al 96% degli slot su questi bersagli, e
la parete reale è più lunga. Gli intervalli sono il prodotto degli estremi: larghi.

**Che cosa 20 bersagli non possono dire**:

- il costo medio delle uscite dure: dipende da pochi casi della coda (due bersagli fanno l'80% della
  somma); l'intervallo va da 1,4·10⁹ a 1,9·10¹⁰;
- la frazione che si chiude: 16/20 dà 58–92%;
- il Nero: solo 5 bersagli su 20; le cifre del Nero sono quelle del Bianco applicate al Nero;
- la rappresentatività per pezzi: la coda era pesata sul Bianco a 21–22 pezzi (regola 8.1), non
  sulla popolazione;
- che cosa costano gli aperti: tre aspettano la correzione del gestore, uno cresce senza segno di
  fine.

### 9.3 Lavoro lungo 36962, terzo ritiro (17 novembre, 06:30)

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|
| SAW_19_20_198 | 20 | **aperto, in movimento a 200 min** (prolungato: chiusi 67 → 125, decisi 914 → 1 121 fra il 66° e il 99° minuto) | 200 | > 1,45·10¹¹ | 208 989 | 39% | 142 GiB |

Traiettoria: nodi chiusi 16 → 20 → 66 → 105 → 125 → 125 → 127 → 144 → 150 ai minuti 21, 42, 63, 84,
105, 126, 147, 168, 200; foglie aperte 176 → 420. Rapido fra il 42° e il 105° minuto, poi più lento
con tratti piatti (carico 4–8): rallenta, non accelera.

In corso: SAW_21_22_018 dalle 05:30.

**Conto per lo scheletro a costo minimo (5 finiti su 18)**: chiusi 3, aperti e fermi 1, aperti in
movimento 1.

### 8.12 Campione allargato inviato (17 novembre, ~06:45)

Lavoro **36984** su cpu05 (vuoto), 28 core, 120 minuti, 190 GB, script `uscite_01_singoli.sh` con
le liste `grande_W.txt` e `grande_B.txt` (600 + 600 righe di `campione_grande.txt`, sha256
`526f693a…d3ff`, seme 20261118), tetto della tabella 4 096 MiB, **24 lavori in parallelo**. Inviato
con `sol_lungo.sh` (stesse regole di `sol_job.sh`, ma ritorna subito) invece di `sol_job.sh`, così
nessun processo resta aperto sul portatile. Guardia a 105 minuti: se non finisce, i lavori mancanti
si dicono.

**Notizia sugli arresti (dopo 8.11)**: i due rimedi di chi lavora sul gestore (dividere un nodo su
linea forzata insieme al suo unico figlio; consumare i risultati in un ordine deterministico per fine
stimata) sono stati provati sui primi due bersagli fermi: **AW_23_24_35 ora si chiude** (NON_PERDE,
`VALIDO`, 86 minuti, 1 169 lavori, 26% di slot liberi); AB_21_22_10 è ancora aperto a 100 minuti ma
**non più fermo** (1 709 lavori invece di 216, 24% di slot liberi). I bersagli fermi vanno rifatti con
il gestore nuovo quando sarà verificato e unito; fino ad allora restano contati come aperti.

### 8.13 Il campione allargato (lavoro 36984)

Lavoro **36984**, cpu05 vuoto, 24 lavori in parallelo, tetto della tabella 4 096 MiB, budget 10⁸.
**Tutti i 1 200 lavori sono stati eseguiti** (finito in ~65 minuti, prima della guardia); nessun
errore, **1 141 `NON_PERDE` tutti `VALIDO`, 0 `PERDE_INDIZIO`**, 59 non risolti. Analisi:
`pilota_uscite.py grande`.

| X | pezzi | n | risolti a 10⁸ (IC 95%) | esp. dei risolti q1 / mediana / q3 | X deve prendere: risolti | X non deve prendere: risolti | popolazione A | uscite A oltre 10⁸ (IC 95%) |
|---|---|---:|---|---|---|---|---:|---|
| W | 17-18 | 200 | 196 (98%; 95–99%) | 7,5·10⁴ / 9,4·10⁵ / 3,5·10⁶ | 94/94 | 102/106 | 10 256 | 205 (80 – 516) |
| W | 19-20 | 200 | 195 (98%; 94–99%) | 9,4·10⁴ / 8,4·10⁵ / 3,7·10⁶ | 125/127 | 70/73 | 8 342 | 209 (89 – 477) |
| W | 21-22 | 200 | 171 (86%; 80–90%) | 5,8·10⁵ / 3,3·10⁶ / 1,1·10⁷ | 112/124 | 59/76 | 3 363 | 488 (346 – 674) |
| B | 17-18 | 200 | 198 (99%; 96–100%) | 5,8·10⁴ / 3,9·10⁵ / 3,0·10⁶ | 102/102 | 96/98 | 19 245 | 192 (53 – 687) |
| B | 19-20 | 200 | 193 (96%; 93–98%) | 1,0·10⁵ / 8,4·10⁵ / 4,5·10⁶ | 117/120 | 76/80 | 24 965 | 874 (426 – 1 759) |
| B | 21-22 | 200 | 188 (94%; 90–97%) | 6,8·10⁵ / 3,1·10⁶ / 1,3·10⁷ | 116/125 | 72/75 | 8 234 | 494 (285 – 839) |

**1 024 contro 4 096 MiB sulle stesse 40 posizioni per strato**: delle 22 uscite non risolte a 1 024
MiB, **8 si risolvono a 4 096** (W: 1/1, 2/4, 2/10; B: 1/2, 1/1, 1/4 a 17-18, 19-20, 21-22); nessuna
risolta a 1 024 si perde a 4 096. La tabella piccola gonfiava quindi il conto delle uscite oltre 10⁸
di circa un terzo, di più a 21-22 pezzi per il Bianco (75% risolte a 1 024 contro 86% a 4 096).

**Presa forzata**: fra le uscite in cui X deve prendere subito, i non risolti sono 0–10%; fra le
altre 2–22%. Stesso segno in 5 strati su 6 (non per il Nero a 21-22: 93% contro 96%), differenza più netta a 21-22 per il Bianco (90% contro
78% risolti).

**Uscite oltre 10⁸ dello scheletro attuale, rifatte** (A a 17–22 pezzi con 4 096 MiB e 200
posizioni per strato; il resto, cioè A a 11–16 e 23–24 pezzi e tutte le B, dalla sezione 4 a 1 024
MiB):

| X | A 17–22 (4 096 MiB) | resto (sezione 4) | **totale (IC 95%)** | prima (sezione 4, 1 024 MiB) |
|---|---|---|---|---|
| W | 901 (515 – 1 666) | 210 (99 – 616) | **1 112 (614 – 2 283)** | 2 142 (952 – 5 212) |
| B | 1 560 (763 – 3 286) | 540 (286 – 1 910) | **2 100 (1 050 – 5 196)** | 2 950 (989 – 10 200) |

Questi sono i numeri da usare per il confronto con lo scheletro a costo minimo (le sue stime, 417 e
1 173, vengono da lavori a 4 096 MiB). Il «resto» è ancora a 1 024 MiB e quindi un po' gonfiato; le
23–24 pezzi (74 + 299 uscite stimate) e le B non sono state rifatte.

### 9.4 Lavoro lungo 36962, quarto ritiro (17 novembre, 10:00)

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | lavori | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SAW_21_22_018 | 22 | NON_PERDE, `VALIDO` | 58,2 | **5,2·10¹⁰** | 80 528 | 20% | 611 | 134 GiB |
| SAW_17_18_001 | 18 | NON_PERDE, `VALIDO` | 7,8 | 5,3·10⁹ | 10 545 | 19% | 422 | 127 GiB |
| SAW_23_24_010 | 24 | **aperto, fermo** (a 100 min: chiusi 24 → 24, decisi 291 → 291) | 100 | > 2,9·10¹⁰ | 36 500 | 79% | 290 | 99 GiB |
| SAW_19_20_077 | 20 | NON_PERDE, `VALIDO` | 6,6 | 3,4·10⁹ | 5 655 | 50% | 152 | 88 GiB |
| SAW_21_22_071 | 22 | NON_PERDE, `VALIDO` | 3,3 | 1,4·10⁸ | 262 | 96% | 14 | 10 GiB |

L'arresto di SAW_23_24_010 è un po' diverso dagli altri: nell'ultimo terzo la CPU ricevuta equivale
a ~4 core (carico 4,3), non a uno; nessuna decisione nuova per 33 minuti, 79% di slot liberi. È
comunque un gestore che aspetta pochi lavori lunghi. In corso: SBW_17_18_031 dalle 08:28.

**Conti a confronto (aperti fermi contati come aperti: difetto del gestore in correzione)**:

| | finiti | chiusi | aperti fermi | aperti in movimento | mediana dei chiusi | massimo dei chiusi |
|---|---:|---:|---:|---:|---:|---:|
| scheletro attuale (finale) | 20 | 16 | 3 | 1 | ~9·10⁸ | 7,2·10¹⁰ |
| scheletro a costo minimo (finora) | 10 di 18 | 7 | 2 | 1 | 5,3·10⁹ | 6,2·10¹⁰ |

I chiusi dello scheletro a costo minimo: 1,4·10⁸, 2,1·10⁹, 3,4·10⁹, 5,3·10⁹, 1,6·10¹⁰, 5,2·10¹⁰,
6,2·10¹⁰. La mediana è più alta di circa 6 volte, ma con 7 contro 16 chiusi la differenza non è
dimostrata; le frazioni chiuse (7/10 contro 16/20) non si distinguono.

## 10. Il Nero: uscite dure dei due scheletri a confronto (terza prova pilota)

La scelta dello scheletro per il Nero era stata fatta solo sul numero di uscite oltre 10⁸. Qui si
misura, con il gestore e alla pari, quanto costano le uscite dure del Nero nei due scheletri.

**Le due popolazioni, definite allo stesso modo**: uscite del Nero di tipo A, non risolte da un
lavoro singolo di 10⁸ espansioni con tetto della tabella 4 096 MiB, nelle bande 17–18, 19–20,
21–22 pezzi.

- **C (scheletro attuale)**: tutte le uscite A del Nero non risolte nel campione allargato (lavoro
  36984): 2 a 17–18, 7 a 19–20, 12 a 21–22 = 21.
- **N (scheletro a costo minimo)**: da `candidati_gestore.txt` (copia `dama-scheletri`, sha256
  `83dd770f…59b4`), uscite A del Nero, estratte a caso con il seme **20261121** in modo da avere in
  ogni banda lo stesso numero di C, escluse le quattro già nella coda della sezione 9 (SAB_19_20_177,
  SAB_21_22_138, SAB_19_20_082, SAB_21_22_127): 2 + 7 + 12 = 21.

**Non coperto**: le uscite a 23–24 pezzi e quelle di tipo B (X senza mossa del libro), dove lo
scheletro attuale non ha un campione a 4 096 MiB.

**Coda fissata prima di ogni corsa** (`pilota_uscite.py coda3 --seme 20261121`, sha256
`304c8f16f7a7fd4c88ecedb90718b2f3d6690de1bc14254809e4fdc861f2f14e`, 42 bersagli): C e N alternati,
bande a rotazione 21–22, 19–20, 17–18 finché ce ne sono; così, quando il lavoro si ferma, le due
popolazioni e le bande sono bilanciate fra i bersagli finiti.

| # | C | N | banda |
|---:|---|---|---|
| 1–2 | GAB_21_22_10 | SAB_21_22_117 | 21–22 |
| 3–4 | GNB_19_20_033 | SAB_19_20_105 | 19–20 |
| 5–6 | GAB_17_18_35 | SAB_17_18_054 | 17–18 |
| 7–8 | GAB_21_22_12 | SAB_21_22_039 | 21–22 |
| 9–10 | GNB_19_20_090 | SAB_19_20_096 | 19–20 |
| 11–12 | GNB_17_18_077 | SAB_17_18_082 | 17–18 |
| 13–14 | GAB_21_22_38 | SAB_21_22_061 | 21–22 |
| 15–16 | GNB_19_20_092 | SAB_19_20_041 | 19–20 |
| 17–18 | GNB_21_22_071 | SAB_21_22_076 | 21–22 |
| 19–20 | GNB_19_20_117 | SAB_19_20_181 | 19–20 |
| 21–22 | GNB_21_22_072 | SAB_21_22_178 | 21–22 |
| 23–24 | GNB_19_20_134 | SAB_19_20_196 | 19–20 |
| 25–26 | GNB_21_22_074 | SAB_21_22_140 | 21–22 |
| 27–28 | GNB_19_20_139 | SAB_19_20_120 | 19–20 |
| 29–30 | GNB_21_22_078 | SAB_21_22_024 | 21–22 |
| 31–32 | GNB_19_20_153 | SAB_19_20_187 | 19–20 |
| 33–34 | GNB_21_22_094 | SAB_21_22_073 | 21–22 |
| 35–36 | GNB_21_22_097 | SAB_21_22_023 | 21–22 |
| 37–38 | GNB_21_22_120 | SAB_21_22_000 | 21–22 |
| 39–40 | GNB_21_22_123 | SAB_21_22_040 | 21–22 |
| 41–42 | GNB_21_22_131 | SAB_21_22_037 | 21–22 |

**Esecuzione**: lavoro lungo **36991**, etichetta `uscite`, cpu05 (al momento dell'invio con un
lavoro di altri presente), 28 core, 1 800 minuti, 190 GB; stesso gestore, stesso script e stesse
regole dei lavori 36957 e 36962 (100 minuti, fino a 200 se si muove ancora; certificato nella
cartella con la sola chiusura; traiettoria; `avanzamento.txt`, ora con l'esito del controllo nella
riga «fine»). Il gestore è quello di prima (il rimedio agli arresti non è ancora unito), per
confrontabilità; i bersagli fermi restano aperti e vanno in una lista da rifare. Anche i cinque
bersagli del Nero della sezione 9 (estratti con la regola della seconda prova pilota) verranno
riportati qui, segnati come tali.

**Grandezza che serve alla decisione**, per scheletro: (uscite del Nero oltre 10⁸) × (costo del
gestore su di esse), più la parte aperta. Uscite del Nero oltre 10⁸: scheletro attuale ~2 114
(904–6 703); scheletro a costo minimo ~1 171 (857–1 603).

### 9.5 Lavoro lungo 36962, quinto ritiro (17 novembre, 13:00)

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | lavori | picco PSS |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| SBW_17_18_031 | 17 | **aperto, in movimento a 200 min** (prolungato: chiusi 33 → 58, decisi 921 → 1 124 fra il 66° e il 99° minuto) | 200 | > 1,29·10¹¹ | 190 680 | 44% | 1 287 | 136 GiB |
| SAW_19_20_182 | 20 | NON_PERDE, `VALIDO` | 5,6 | 6,2·10⁸ | 1 124 | 89% | 55 | 27 GiB |

SBW_17_18_031 è l'unico bersaglio di tipo B (X senza mossa del libro) di questa coda: 17 pezzi, ma
oltre 1,3·10¹¹ espansioni senza chiudersi. In corso: SAW_21_22_044 dalle 11:55.

**Conto per lo scheletro a costo minimo (12 finiti su 18)**: chiusi 8, aperti fermi 2
(SAW_23_24_017, SAW_23_24_010), aperti in movimento 2 (SAW_19_20_198, SBW_17_18_031). Scheletro
attuale (finale, sezione 8): chiusi 16, fermi 3, in movimento 1.

**Verifica della popolazione N** (17 novembre, 13:00): i 21 bersagli N della coda sono tutti nel
campione di conferma dello scheletro a costo minimo (lavoro 36954, lista `conferma_scheletro.txt`
con `tabella=4096`, budget 10⁸), con la stessa FEN, e tutti con esito `IGNOTO` a 10⁸ espansioni.
La definizione di N è quindi rispettata.

### 10.1 Lavoro lungo 36991, primo ritiro (17 novembre, 13:00)

| # | bersaglio | pop. | banda | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | lavori | picco PSS |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | GAB_21_22_10 | C | 21–22 | **aperto, fermo** (a 100 min: chiusi 44 → 44, decisi 217 → 217) | 100 | > 3,6·10¹⁰ | 50 160 | 71% | 216 | 145 GiB |

**È la stessa posizione di AB_21_22_10** della prima prova pilota (stessa FEN: è una delle 40
vecchie uscite del Nero a 21–22 rifatte a 4 096 MiB nel campione allargato, ancora non risolta).
Il gestore, deterministico, ha rifatto la stessa corsa: 3,61·10¹⁰ espansioni, 216 lavori, 44 nodi
chiusi, arresto dal 60° minuto, in entrambe. Con il gestore riparato (8.13, notizia) non si ferma
più (1 709 lavori, 24% di slot liberi) ma a 100 minuti non era ancora chiuso. Va nella lista da
rifare con il gestore riparato. In corso: SAB_21_22_117 dalle 12:10.

### 9.6 Lavoro lungo 36962, sesto ritiro (17 novembre, 16:00)

| bersaglio | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | lavori |
|---|---:|---|---:|---:|---:|---:|---:|
| SAW_21_22_044 | 22 | **aperto; prolungato per regola ma di fatto fermo** (vedi sotto) | 200 | > 1,1·10¹⁰ | 13 641 | 96% | 62 |
| SAB_19_20_177 | 20 | NON_PERDE, `VALIDO` | 3,8 | 1,6·10⁹ | 3 509 | 38% | 301 |
| SAB_21_22_138 | 22 | NON_PERDE, `VALIDO` | 4,1 | 1,0·10⁹ | 2 107 | 71% | 131 |
| SAB_23_24_029 | 24 | NON_PERDE, `VALIDO` | 8,0 | 4,3·10⁹ | 7 948 | 42% | 234 |
| SAB_19_20_082 | 20 | NON_PERDE, `VALIDO` | 2,2 | 8,5·10⁸ | 1 767 | 52% | 221 |

**SAW_21_22_044: la regola di prolungamento ha fatto passare un quasi-arresto.** Dal 20° al 200°
minuto: un solo core (carico 1,1–1,2), 11 nodi nel grafo, 8 chiusi, 1 aperto, e i lavori decisi
passano da 60 a 63 in 180 minuti (uno ogni 40–60 minuti: i tentativi che raddoppiano su un nodo di
linea forzata, il difetto descritto in 8.11). La regola «nodi chiusi **o** lavori decisi in
crescita» ha visto 61 → 62 e ha prolungato. Nei conti lo tratto come **fermo**. Per le prossime
corse la regola andrebbe resa più stretta (per esempio: nodi chiusi in crescita, oppure almeno 10
lavori decisi in più, oppure CPU media sopra 2 core); non l'ho cambiata nei lavori in corso.

I quattro bersagli del Nero di questa coda si sono chiusi tutti in 2–8 minuti. In corso:
SAB_21_22_127 dalle 15:35, l'ultimo.

**Conto per lo scheletro a costo minimo (17 finiti su 18)**: chiusi 12, aperti fermi 3
(SAW_23_24_017, SAW_23_24_010, SAW_21_22_044), aperti in movimento a 200 minuti 2 (SAW_19_20_198,
SBW_17_18_031).

### 10.2 Lavoro lungo 36991, secondo ritiro (17 novembre, 16:00)

| # | bersaglio | pop. | banda | esito | minuti | espansioni fatte | CPU ricevuta (s) | slot liberi | lavori |
|---:|---|---|---|---|---:|---:|---:|---:|---:|
| 2 | SAB_21_22_117 | N | 21–22 | **aperto, in movimento a 200 min** a scatti (prolungato: chiusi 22 → 30, decisi 138 → 167) | 200 | > 3,7·10¹⁰ | 48 320 | 86% | 191 |
| 3 | GNB_19_20_033 | C | 19–20 | NON_PERDE, `VALIDO` | 0,6 | 3,0·10⁷ | 91 | 93% | 24 |

SAB_21_22_117 avanza a scatti: nodi chiusi 10, 16, 22, 22, 30, 30, 30, 35, 35 ai minuti 21–200, con
lunghi tratti a un core (carico 1,2) fra uno scatto e l'altro: lo stesso difetto del gestore, che a
tratti si sblocca. GNB_19_20_033, non risolta da un lavoro singolo di 10⁸, si chiude con 3·10⁷
espansioni nel gestore (la ricerca divisa è diversa da quella del lavoro singolo). In corso:
SAB_19_20_105 dalle 15:31.

**Tutto ciò che si sa finora sul Nero, per scheletro** (nessuna conclusione: il responsabile decide,
e la coda della terza prova va rifatta con il gestore riparato):

| scheletro | da dove | bersaglio | banda | esito | espansioni |
|---|---|---|---|---|---:|
| attuale | prova 3 (C) | GAB_21_22_10 = AB_21_22_10 | 21–22 | fermo | > 3,6·10¹⁰ |
| attuale | prova 3 (C) | GNB_19_20_033 | 19–20 | chiuso | 3,0·10⁷ |
| attuale | prova 1 (lista a 1 024 MiB) | AB_23_24_25 | 23–24 | chiuso | 3,7·10⁸ |
| attuale | prova 1 (lista a 1 024 MiB) | AB_23_24_37 | 23–24 | chiuso | 1,2·10⁹ |
| attuale | prova 1 (lista a 1 024 MiB) | AB_23_24_07 | 23–24 | aperto in movimento | > 1,8·10¹¹ |
| attuale | prova 1 (lista a 1 024 MiB) | BB_21_22_12 (tipo B) | 21–22 | chiuso | 3,0·10⁸ |
| costo minimo | prova 3 (N) | SAB_21_22_117 | 21–22 | aperto in movimento | > 3,7·10¹⁰ |
| costo minimo | prova 2 (regola della prova 2) | SAB_19_20_177 | 19–20 | chiuso | 1,6·10⁹ |
| costo minimo | prova 2 | SAB_21_22_138 | 21–22 | chiuso | 1,0·10⁹ |
| costo minimo | prova 2 | SAB_23_24_029 | 23–24 | chiuso | 4,3·10⁹ |
| costo minimo | prova 2 | SAB_19_20_082 | 19–20 | chiuso | 8,5·10⁸ |

Riassunto: **scheletro attuale** 6 bersagli distinti (AB_21_22_10 e GAB_21_22_10 sono la stessa
posizione): 4 chiusi (3·10⁷ – 1,2·10⁹), 1 fermo, 1 aperto in movimento. **Scheletro a costo minimo**
5 bersagli: 4 chiusi (8,5·10⁸ – 4,3·10⁹), 0 fermi, 1 aperto in movimento.

Che cosa possono dire questi numeri: che in entrambi gli scheletri la maggior parte delle uscite dure
del Nero si chiude in pochi minuti e con 10⁸–10⁹ espansioni, e che in entrambi c'è almeno un'uscita
che va oltre 3·10¹⁰. Che cosa non possono dire: quale dei due costa meno; con 4 + 4 chiusi e
bersagli presi con tre regole diverse, nessuna differenza è distinguibile dal caso.

## 11. Le uscite dure con il gestore riparato (preparato, non ancora lanciato)

Il gestore con i due rimedi agli arresti (`crea --consumo stima --linea dividi`,
`BLOCCO_DEL_GESTORE.md` della copia `dama-blocco`) rifà la coda della terza prova, bersaglio per
bersaglio, per confrontare vecchio e nuovo gestore; poi i bersagli fermi o aperti delle prove 1 e 2.

**Regole, fissate prima della prima corsa** (script `tools/libro/cluster/uscite_05_pilota_nuovo.sh`,
sorveglianza `pilota_uscite.py sorveglia2`):

- configurazione raccomandata (come 8.1) più `--consumo stima --linea dividi`; la traccia del gestore
  porta la riga `radice` (pn, dn, aperti, dimostrati, confutati, divisi, lavori consumati e decisi);
- **arresto anticipato**: un bersaglio si ferma dopo **30 minuti senza una riga `radice` nuova**
  (nessun cambiamento dello stato logico), qualunque cosa facciano gli slot; si registra «fermato:
  nessun avanzamento da 30 minuti» con il minuto. Attivo solo dopo la prima riga `radice` (con un
  gestore che non la scrive, spento);
- **prolungamento più stretto a 100 minuti** (dopo SAW_21_22_044, 9.6): si va oltre solo se,
  nell'ultimo terzo della corsa, i nodi chiusi sono cresciuti, **oppure** sono stati decisi almeno 10
  lavori in più, **oppure** la corsa ha usato in media più di 2 core; altrimenti si ferma come aperto;
- **tetto** di una corsa: 200 minuti, parametro (`tools/libro/_carico_uscite/tetto_minuti`), così una
  corsa successiva può dare più tempo ai pochi che continuano a muoversi;
- tutto il resto come 36957/36962: certificato della radice controllato nella cartella con la sola
  chiusura, traiettoria ogni 3 minuti, CPU ricevuta, `avanzamento.txt` (con l'esito del controllo e le
  decisioni della sorveglianza nella riga «fine»).

**Coda** (`pilota_nuovo.txt`, sha256 `69a1eb063361bbd70b03f8365cd67c8b96bf82453193f785f4fcd601744aa440`,
50 bersagli): le righe 1–42 sono esattamente la coda della terza prova (stesso ordine; le 42 righe
hanno lo sha256 `304c8f16…f14e` di 10); poi AW_23_24_35, BW_19_20_03, AB_23_24_07 (prova 1; AB_21_22_10
è già in coda come GAB_21_22_10) e SAW_23_24_017, SAW_23_24_010, SAW_21_22_044, SAW_19_20_198,
SBW_17_18_031 (prova 2). SAB_21_22_127 (prova 2, in corso) si aggiunge in fondo se finisce aperto.

La sorveglianza è stata provata su tracce sintetiche (arresto dopo righe `radice` vecchie, riga
incompleta in coda ignorata; spenta senza righe `radice`; prolungamento concesso per +12 lavori
decisi e per 4,4 core, negato con un lavoro in più e un core).

**Lanciato** (17 novembre, ~16:40): lavoro lungo **37061**, cpu05 vuoto, 28 core, 1 800 minuti,
190 GB, sul ramo con il gestore riparato (HEAD aa52e65 = main + `opus/blocco` edeca48). La coda è
quella fissata (50 bersagli, sha256 `69a1eb06…a440`); SAB_21_22_127 non è stata aggiunta (al momento
dell'invio era ancora in corso nella seconda prova). Prima dell'invio la sorveglianza è stata
controllata su una corsa locale vera del gestore (senza database): la riga `radice` ha il formato
documentato (11 campi, la riga `inizio` con l'epoch dell'avvio); corretto l'indice dei lavori decisi
nel messaggio d'arresto, e con più `esegui` nella stessa traccia vale ora l'ultima riga `inizio`.

Base del vecchio gestore per questa coda: 36991 (fermato dal coordinatore alle 16:20) ha finito
GAB_21_22_10 (fermo), SAB_21_22_117 (aperto in movimento a 200 minuti) e GNB_19_20_033 (chiuso);
il quarto, SAB_19_20_105, è stato interrotto. Per gli altri bersagli della coda il confronto è con le
prove 1 e 2.

### 9.7 Lavoro lungo 36962, fine: bilancio della seconda prova

L'ultimo bersaglio, SAB_21_22_127 (Nero, 22 pezzi), è rimasto **aperto e in movimento a 200 minuti**
(prolungato: chiusi 32 → 102, decisi 769 → 1 077 fra il 66° e il 99° minuto): oltre 1,47·10¹¹
espansioni, 239 986 s di CPU, 1 241 lavori, 30% di slot liberi. Il lavoro si è chiuso da solo a coda
vuota (17 novembre, 18:56).

**Conti finali dello scheletro a costo minimo (18 bersagli, gestore vecchio)**: **chiusi 12** (tutti
`NON_PERDE`, tutti `VALIDO` nella cartella con la sola chiusura), **fermi 3** (SAW_23_24_017,
SAW_23_24_010, SAW_21_22_044), **aperti in movimento a 200 minuti 3** (SAW_19_20_198, SBW_17_18_031,
SAB_21_22_127). Costo dei chiusi: 1,4·10⁸, 6,2·10⁸, 8,5·10⁸, 1,0·10⁹, 1,6·10⁹, 2,1·10⁹, 3,4·10⁹,
4,3·10⁹, 5,3·10⁹, 1,6·10¹⁰, 5,2·10¹⁰, 6,2·10¹⁰ (mediana ~2,7·10⁹). Scheletro attuale (prova 1, stesso
gestore): chiusi 16, fermi 3, in movimento 1, mediana dei chiusi ~9·10⁸.

### 11.1 Gestore riparato, lavoro 37061: primo ritiro (18 novembre, ~00:40)

Il lavoro è partito alle 17:53 del 17 (un'ora di attesa in coda), cpu05, carico del nodo 1–20 (il
nostro). 13 bersagli finiti: **12 chiusi, tutti `NON_PERDE` con certificato `VALIDO`** nella
cartella con la sola chiusura, **1 aperto in movimento a 200 minuti**; nessun arresto per mancanza di
progressi, nessun `PERDE_INDIZIO`. In corso: SAB_21_22_061.

| # | bersaglio | pop. | banda | esito | minuti di parete | espansioni fatte | CPU ricevuta (s) | core medi | core fermi | lavori |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | GAB_21_22_10 | C | 21–22 | NON_PERDE, `VALIDO` (prolungato a 100 min: chiusi 116 → 338) | 114,7 | 8,9·10¹⁰ | 150 022 | 21,8 | 22% | 1 944 |
| 2 | SAB_21_22_117 | N | 21–22 | NON_PERDE, `VALIDO` | 21,3 | 8,9·10⁹ | 15 534 | 12,1 | 57% | 149 |
| 3 | GNB_19_20_033 | C | 19–20 | NON_PERDE, `VALIDO` | 0,6 | 3,0·10⁷ | 91 | 2,5 | 91% | 24 |
| 4 | SAB_19_20_105 | N | 19–20 | **aperto, in movimento a 200 min** (prolungato: chiusi 40 → 116, decisi 1 382 → 1 923) | 200,1 | > 1,83·10¹¹ | 294 262 | 24,5 | 12% | 3 921 |
| 5 | GAB_17_18_35 | C | 17–18 | NON_PERDE, `VALIDO` | 9,9 | 6,8·10⁹ | 11 661 | 19,6 | 30% | 412 |
| 6 | SAB_17_18_054 | N | 17–18 | NON_PERDE, `VALIDO` | 8,9 | 6,5·10⁹ | 11 061 | 20,8 | 26% | 427 |
| 7 | GAB_21_22_12 | C | 21–22 | NON_PERDE, `VALIDO` | 4,2 | 2,1·10⁹ | 4 380 | 17,3 | 38% | 178 |
| 8 | SAB_21_22_039 | N | 21–22 | NON_PERDE, `VALIDO` | 4,8 | 1,7·10⁸ | 326 | 1,1 | 96% | 14 |
| 9 | GNB_19_20_090 | C | 19–20 | NON_PERDE, `VALIDO` | 1,7 | 7,9·10⁸ | 2 052 | 19,9 | 29% | 239 |
| 10 | SAB_19_20_096 | N | 19–20 | NON_PERDE, `VALIDO` | 3,1 | 1,3·10⁹ | 3 103 | 16,8 | 40% | 209 |
| 11 | GNB_17_18_077 | C | 17–18 | NON_PERDE, `VALIDO` | 4,3 | 2,2·10⁹ | 4 688 | 18,2 | 35% | 271 |
| 12 | SAB_17_18_082 | N | 17–18 | NON_PERDE, `VALIDO` | 14,2 | 1,0·10¹⁰ | 17 727 | 20,7 | 26% | 628 |
| 13 | GAB_21_22_38 | C | 21–22 | NON_PERDE, `VALIDO` | 3,6 | 6,8·10⁸ | 1 217 | 5,6 | 80% | 73 |

(«core medi» = CPU ricevuta / secondi di parete; «core fermi» = 1 − CPU ricevuta / (28 × parete).
Per GAB_21_22_12 e SAB_21_22_039 la riga di `avanzamento.txt` ha la sorveglianza vuota: il gestore
è finito prima del primo controllo della sorveglianza, che campiona ogni 15 s.)

**Gestore vecchio contro gestore riparato, stessi bersagli**:

| bersaglio | gestore vecchio | gestore riparato |
|---|---|---|
| GAB_21_22_10 (= AB_21_22_10) | fermo dal ~60° minuto, aperto a 100 (> 3,6·10¹⁰; due volte, 36947 e 36991) | **chiuso** in 114,7 min, 8,9·10¹⁰ espansioni, 22% di core fermi |
| SAB_21_22_117 | aperto a 200 min, a scatti, 86% di slot liberi (> 3,7·10¹⁰) | **chiuso** in 21,3 min, 8,9·10⁹ |
| GNB_19_20_033 | chiuso in 0,6 min, 3,0·10⁷ | chiuso in 0,6 min, 3,0·10⁷ (identico) |
| SAB_19_20_105 | interrotto dopo ~49 minuti (36991 fermato) | aperto in movimento a 200 min (> 1,83·10¹¹), 12% di core fermi |

Sugli altri bersagli della coda il vecchio gestore non ha corse confrontabili. Dalle misure di chi
lavora sul gestore (BLOCCO_DEL_GESTORE 2.3): AW_23_24_35 chiuso in 86 minuti (vecchio: fermo);
SAW_23_24_017 aperto ma in movimento a 100 minuti (vecchio: fermo). Dove il vecchio gestore si
fermava, il nuovo tiene occupati i core (12–22% di core fermi nelle corse lunghe, contro 71–96%).

**Il Nero, scheletro attuale (C) contro scheletro a costo minimo (N), gestore riparato, stessa
definizione** (sezione 10; nessuna conclusione: la scelta spetta al responsabile):

| | finiti | chiusi | fermati senza progressi | aperti che avanzano | costo dei chiusi (espansioni) |
|---|---:|---:|---:|---:|---|
| C | 7 | 7 | 0 | 0 | 3·10⁷, 6,8·10⁸, 7,9·10⁸, 2,1·10⁹, 2,2·10⁹, 6,8·10⁹, 8,9·10¹⁰ (mediana 2,1·10⁹) |
| N | 6 | 5 | 0 | 1 | 1,7·10⁸, 1,3·10⁹, 6,5·10⁹, 8,9·10⁹, 1,0·10¹⁰ (mediana 6,5·10⁹) |

Confronto con il test di Mann–Whitney esatto (aperti contati come i più cari): probabilità che un
bersaglio C costi meno di uno N 0,67, p a due code **0,37**; frazioni chiuse 7/7 contro 5/6
indistinguibili. **Che cosa possono dire**: con il gestore riparato le uscite dure del Nero di
entrambi gli scheletri si chiudono quasi tutte, per lo più in 1–15 minuti, con 10⁸–10¹⁰ espansioni; in
ciascuno c'è almeno un bersaglio molto più caro (8,9·10¹⁰ in C, oltre 1,8·10¹¹ in N). **Che cosa non
possono dire**: quale scheletro costa meno per uscita dura; con 7 + 6 bersagli la differenza non si
distingue dal caso. Serve il resto della coda (42 bersagli in tutto).

**Distribuzione dei minuti di chiusura sul gestore riparato** (per la regola di ripiego della
campagna; i 12 chiusi di 37061, ordinati): 0,6 · 1,7 · 3,1 · 3,6 · 4,2 · 4,3 · 4,8 · 8,9 · 9,9 · 14,2 ·
21,3 · 114,7. **Vuoto fra 21,3 e 114,7 minuti**: dieci bersagli entro 15 minuti, uno a 21, poi un
salto fino a 115 (con le misure del gestore, AW_23_24_35 a 86 minuti cadrebbe nel vuoto). Il bersaglio
aperto (SAB_19_20_105) si muoveva ancora a 200.

| soglia iniziale | chiusi entro la soglia | entro 2× | entro 4× | entro 8× |
|---:|---:|---:|---:|---:|
| 15 min | 10 di 12 | 11 (30 min) | 11 (60 min) | 12 (120 min) |
| 20 min | 10 | 11 (40 min) | 11 (80 min) | 12 (160 min) |
| 30 min | 11 | 11 (60 min) | 12 (120 min) | 12 (240 min) |

Con 12 chiusi è un'indicazione, non una distribuzione: la coda lunga (1 su 12 oltre i 100 minuti, più
gli aperti) decide quanto lavoro va ai raddoppi.

**Righe `radice` nei risultati**: sono già salvate. minipilota copia la traccia intera, compressa, in
`$OUT/<bersaglio>/<bersaglio>/traccia.tsv.gz` (per GAB_21_22_10: 1 902 righe `radice`, l'ultima a
6 769 s con pn 0). Per leggerle senza scompattare la traccia, lo script dei prossimi lanci
(`uscite_05_pilota_nuovo.sh`) ora estrae anche le sole righe `radice` in `$OUT/<bersaglio>/<bersaglio>.radice.tsv`
prima di cancellare la cartella del bersaglio (una riga `grep | awk`); il lavoro in corso non è toccato.

### 11.2 Gestore riparato, lavoro 37061: secondo ritiro (18 novembre, ~03:30)

21 bersagli finiti: **20 chiusi, tutti `NON_PERDE` con certificato `VALIDO`** nella cartella con la
sola chiusura, 1 aperto in movimento (SAB_19_20_105, 11.1); nessun arresto per mancanza di progressi,
nessun `PERDE_INDIZIO`. In corso: SAB_21_22_178 dalle 03:10. Righe nuove:

| # | bersaglio | pop. | banda | esito | minuti di parete | espansioni fatte | CPU ricevuta (s) | core medi | core fermi | lavori |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 14 | SAB_21_22_061 | N | 21–22 | NON_PERDE, `VALIDO` | 78,1 | 6,7·10¹⁰ | 108 815 | 23,2 | 17% | 1 751 |
| 15 | GNB_19_20_092 | C | 19–20 | NON_PERDE, `VALIDO` | 24,0 | 9,9·10⁹ | 17 636 | 12,2 | 56% | 305 |
| 16 | SAB_19_20_041 | N | 19–20 | NON_PERDE, `VALIDO` | 20,5 | 1,0·10¹⁰ | 16 795 | 13,6 | 51% | 201 |
| 17 | GNB_21_22_071 | C | 21–22 | NON_PERDE, `VALIDO` | 6,0 | 2,3·10⁹ | 5 522 | 15,3 | 45% | 300 |
| 18 | SAB_21_22_076 | N | 21–22 | NON_PERDE, `VALIDO` | 3,3 | 1,7·10⁹ | 3 831 | 19,5 | 30% | 256 |
| 19 | GNB_19_20_117 | C | 19–20 | NON_PERDE, `VALIDO` | 4,6 | 3,0·10⁹ | 6 313 | 22,9 | 18% | 351 |
| 20 | SAB_19_20_181 | N | 19–20 | NON_PERDE, `VALIDO` | 4,2 | 1,9·10⁹ | 4 071 | 16,0 | 43% | 227 |
| 21 | GNB_21_22_072 | C | 21–22 | NON_PERDE, `VALIDO` | 9,6 | 1,4·10⁹ | 2 598 | 4,5 | 84% | 32 |

**Gestore vecchio contro riparato**: nessuno degli otto bersagli nuovi ha una corsa sul gestore
vecchio (36991 si era fermato al quarto bersaglio); la tabella di 11.1 resta quella.

**Il Nero, C contro N, gestore riparato** (nessuna conclusione: la scelta spetta al responsabile):

| | finiti | chiusi | fermati senza progressi | aperti che avanzano | espansioni dei chiusi: mediana (min – max) | CPU dei chiusi: mediana / somma (core-s) | CPU di tutti i finiti (core-s) |
|---|---:|---:|---:|---:|---|---|---:|
| C | 11 | 11 | 0 | 0 | 2,2·10⁹ (3·10⁷ – 8,9·10¹⁰) | 4 688 / 206 182 | 206 182 |
| N | 10 | 9 | 0 | 1 | 6,5·10⁹ (1,7·10⁸ – 6,7·10¹⁰) | 11 061 / 181 264 | 475 526 |

Espansioni dei chiusi, ordinate. C: 3·10⁷, 6,8·10⁸, 7,9·10⁸, 1,4·10⁹, 2,1·10⁹, 2,2·10⁹, 2,3·10⁹,
3,0·10⁹, 6,8·10⁹, 9,9·10⁹, 8,9·10¹⁰. N: 1,7·10⁸, 1,3·10⁹, 1,7·10⁹, 1,9·10⁹, 6,5·10⁹, 8,9·10⁹,
1,0·10¹⁰, 1,0·10¹⁰, 6,7·10¹⁰.

Test di Mann–Whitney esatto (aperti come i più cari), 11 + 10 bersagli: probabilità che un bersaglio C
costi meno di uno N **0,64**, p a due code **0,31**. Frazioni chiuse 11/11 contro 9/10:
indistinguibili. **Che cosa possono dire**: con il gestore riparato le uscite dure del Nero di entrambi
gli scheletri si chiudono quasi tutte; in entrambi una o due costano 10¹⁰–10¹¹, il resto 10⁸–10¹⁰. La
somma della CPU è dominata da pochi bersagli (in C uno solo, GAB_21_22_10, fa il 73%; in N l'aperto
SAB_19_20_105 fa il 62% di tutto il lavoro di N). **Che cosa non possono dire**: quale scheletro costa
meno per uscita dura: la mediana di N è più alta, ma non in modo distinguibile dal caso, e la somma
dipende da quale bersaglio della coda lunga capita nel campione. Con la coda completa (21 + 21) un
fattore 3 sulla mediana resterebbe probabilmente al limite della distinguibilità.

**Lavoro totale (core-secondi) per uscita dura chiusa**: mediana 4 688 (C) e 11 061 (N), cioè 1,3 e 3,1
ore-core; ma la media è dominata dalla coda: 18 744 (C, 5,2 ore-core) e 20 140 (N, 5,6 ore-core) sui
chiusi, molto di più contando gli aperti.

**Minuti di chiusura sul gestore riparato** (20 chiusi, ordinati): 0,6 · 1,7 · 3,1 · 3,3 · 3,6 · 4,2 ·
4,2 · 4,3 · 4,6 · 4,8 · 6,0 · 8,9 · 9,6 · 9,9 · 14,2 · 20,5 · 21,3 · 24,0 · 78,1 · 114,7. **Vuoto fra
24 e 78 minuti**: 18 entro 24 minuti, poi due a 78 e 115 (più l'aperto, ancora in movimento a 200).

| soglia iniziale | chiusi entro la soglia | entro 2× | entro 4× | entro 8× |
|---:|---:|---:|---:|---:|
| 15 min | 15 di 20 | 18 (30 min) | 18 (60 min) | 20 (120 min) |
| 20 min | 15 | 18 (40 min) | 19 (80 min) | 20 (160 min) |
| 30 min | 18 | 18 (60 min) | 20 (120 min) | 20 (240 min) |

### 11.3 Gestore riparato, lavoro 37061: terzo ritiro (18 novembre, ~12:30)

31 bersagli finiti: **28 chiusi, tutti `NON_PERDE` con certificato `VALIDO`** nella cartella con la
sola chiusura, **3 aperti in movimento a 200 minuti**; nessun arresto per mancanza di progressi,
nessun `PERDE_INDIZIO`. In corso: SAB_19_20_187 dalle 12:13. Righe nuove:

| # | bersaglio | pop. | banda | esito | minuti | espansioni fatte | CPU ricevuta (s) | core medi | core fermi | lavori |
|---:|---|---|---|---|---:|---:|---:|---:|---:|---:|
| 22 | SAB_21_22_178 | N | 21–22 | **aperto, in movimento a 200 min** (prolungato: chiusi 49 → 131, decisi 997 → 1 930) | 200,1 | > 1,80·10¹¹ | 293 960 | 24,5 | 13% | 3 650 |
| 23 | GNB_19_20_134 | C | 19–20 | **aperto, in movimento a 200 min** (prolungato: chiusi 196 → 268, decisi 1 765 → 2 116) | 200,1 | > 1,73·10¹¹ | 289 789 | 24,1 | 14% | 5 029 |
| 24 | SAB_19_20_196 | N | 19–20 | NON_PERDE, `VALIDO` | 4,9 | 1,7·10⁸ | 323 | 1,1 | 96% | 9 |
| 25 | GNB_21_22_074 | C | 21–22 | NON_PERDE, `VALIDO` | 8,6 | 1,3·10⁹ | 2 257 | 4,4 | 84% | 37 |
| 26 | SAB_21_22_140 | N | 21–22 | NON_PERDE, `VALIDO` | 3,3 | 3,6·10⁸ | 703 | 3,5 | 87% | 48 |
| 27 | GNB_19_20_139 | C | 19–20 | NON_PERDE, `VALIDO` | 5,1 | 1,8·10⁸ | 371 | 1,2 | 96% | 23 |
| 28 | SAB_19_20_120 | N | 19–20 | NON_PERDE, `VALIDO` | 4,3 | 1,5·10⁸ | 282 | 1,1 | 96% | 9 |
| 29 | GNB_21_22_078 | C | 21–22 | NON_PERDE, `VALIDO` | 1,9 | 1,8·10⁸ | 463 | 4,0 | 86% | 49 |
| 30 | SAB_21_22_024 | N | 21–22 | NON_PERDE, `VALIDO` (prolungato a 100 min: chiusi 89 → 138) | 105,2 | 9,5·10¹⁰ | 152 286 | 24,1 | 14% | 2 179 |
| 31 | GNB_19_20_153 | C | 19–20 | NON_PERDE, `VALIDO` | 2,5 | 1,4·10⁹ | 3 011 | 20,4 | 27% | 279 |

Diversi bersagli piccoli (SAB_19_20_196, SAB_19_20_120, GNB_19_20_139) si chiudono con 9–23 lavori e
un solo core per 4–5 minuti: la parete conta poco, il lavoro (core-secondi) è minimo.

**Il Nero, C contro N, gestore riparato** (nessuna conclusione: la scelta spetta al responsabile):

| | finiti | chiusi | fermati senza progressi | aperti che avanzano a 200 min | espansioni dei chiusi: mediana / somma | CPU dei chiusi: mediana / somma (core-s) | CPU di tutti i finiti (core-s) | peso dei due più cari |
|---|---:|---:|---:|---:|---|---|---:|---:|
| C | 16 | 15 | 0 | 1 | 1,4·10⁹ / 1,2·10¹¹ | 3 011 / 212 284 | 502 073 | 88% |
| N | 15 | 13 | 0 | 2 | 1,9·10⁹ / 2,0·10¹¹ | 4 071 / 334 857 | 923 079 | 64% |

Test di Mann–Whitney (aperti come i più cari; permutazioni Monte Carlo, 20 000), 16 + 15 bersagli:
probabilità che un bersaglio C costi meno di uno N **0,58**, p a due code **0,45**. Frazioni chiuse
15/16 contro 13/15: indistinguibili. **Che cosa possono dire**: in entrambi gli scheletri la maggior
parte delle uscite dure del Nero si chiude in 2–25 minuti con 10⁸–10¹⁰ espansioni; il lavoro totale è
fatto quasi tutto da pochi bersagli della coda (in C i due più cari fanno l'88% della CPU, in N il 64%),
e in entrambi ci sono aperti che a 200 minuti si muovono ancora. **Che cosa non possono dire**: quale
scheletro costa meno per uscita dura. Le mediane ora si avvicinano (1,4 contro 1,9·10⁹), e la
differenza nella somma dipende da quanti bersagli della coda lunga capitano nel campione: 1 o 2 su 15.

**Minuti di chiusura** (28 chiusi di 37061, ordinati): 0,6 · 1,7 · 1,9 · 2,5 · 3,1 · 3,3 · 3,3 · 3,6 ·
4,2 · 4,2 · 4,3 · 4,3 · 4,6 · 4,8 · 4,9 · 5,1 · 6,0 · 8,6 · 8,9 · 9,6 · 9,9 · 14,2 · 20,5 · 21,3 · 24,0 ·
78,1 · 105,2 · 114,7. In 37061 continua a non esserci nessuna chiusura fra 24 e 78 minuti, ma **il
vuoto non è reale**: la misura a parte del coordinatore (lavoro 37076, sei uscite riprese dallo stato
salvato) ha chiusure a 31, 36, 49 e 61 minuti. Con 28 punti in una coda lunga un vuoto così è
compatibile con il caso; la distribuzione va letta come «molte chiusure sotto i 25 minuti, poi una
coda continua fino oltre 200».

| soglia iniziale | chiusi entro la soglia (di 28) | entro 2× | entro 4× | entro 8× |
|---:|---:|---:|---:|---:|
| 15 min | 22 | 25 (30 min) | 25 (60 min) | 28 (120 min) |
| 20 min | 22 | 25 (40 min) | 26 (80 min) | 28 (160 min) |
| 30 min | 25 | 25 (60 min) | 28 (120 min) | 28 (240 min) |

(Con le chiusure di 37076 a 31–61 minuti, le soglie 15 e 20 con un raddoppio ne prenderebbero di più.)

**Stima semplice del lavoro per le uscite dure del Nero** (per la scelta, che resta del responsabile).
Ipotesi: (1) le uscite dure di ciascuno scheletro costano in media come i bersagli di questa coda (tipo A,
17–22 pezzi, non risolti a 10⁸ con 4 096 MiB); le uscite a 23–24 pezzi e di tipo B non sono
rappresentate; (2) i bersagli aperti a 200 minuti sono contati con la CPU già spesa: sono **censurati**,
quindi la media è un **limite inferiore**; (3) intervallo: bootstrap della media per uscita moltiplicato
per gli estremi del numero di uscite dure.

| | uscite dure (oltre 10⁸) | ore-core per uscita, media (IC 95%) | **ore-core attese** (forchetta) | di cui dai soli chiusi | peso della coda |
|---|---:|---|---|---:|---|
| scheletro attuale | 2 114 (904 – 6 703) | ≥ 8,7 (0,9 – 20,9) | **≥ 18 400** (850 – 140 000) | 8 300 | i due più cari: 88% |
| a costo minimo | 1 171 (857 – 1 603) | ≥ 17,1 (4,2 – 33,0) | **≥ 20 000** (3 600 – 53 000) | 8 400 | i due più cari: 64% |

Lettura: con i numeri di oggi **i due scheletri hanno lo stesso ordine di grandezza di lavoro atteso per
le uscite dure del Nero** (circa 2·10⁴ ore-core, cioè ~700 ore-nodo da 28 core, come limite inferiore): lo
scheletro a costo minimo ha la metà delle uscite dure, ma nel campione le sue costano in media il doppio
(due aperte a 200 minuti invece di una). La forchetta dello scheletro attuale è molto più larga, perché
è incerto il numero delle sue uscite dure. A decidere sono gli aperti: quanto costano davvero quando si
chiudono, e quanti ce ne sono.

### 11.4 Chiusura della prova sul gestore riparato

**Stato finale.** Il coordinatore ha fermato il lavoro 37061 il 18 novembre alle 14:10 per liberare lo
slot. Erano finiti **31 bersagli su 50: 28 chiusi** (tutti `NON_PERDE`, certificato della radice
`VALIDO` nella cartella con la sola chiusura) e **3 aperti in movimento a 200 minuti**; nessun arresto
per mancanza di progressi, nessun `PERDE_INDIZIO`. Il 32° (SAB_19_20_187, partito alle 12:13) è andato
perso con l'interruzione. **Non corsi (19)**: SAB_19_20_187 (interrotto), GNB_21_22_094, SAB_21_22_073,
GNB_21_22_097, SAB_21_22_023, GNB_21_22_120, SAB_21_22_000, GNB_21_22_123, SAB_21_22_040,
GNB_21_22_131, SAB_21_22_037 (gli ultimi dieci della coda C/N, tutti a 21–22 pezzi), e gli otto
bersagli fermi o aperti delle prove 1 e 2: AW_23_24_35, BW_19_20_03, AB_23_24_07, SAW_23_24_017,
SAW_23_24_010, SAW_21_22_044, SAW_19_20_198, SBW_17_18_031.

**Decisione dell'utente sullo scheletro del Nero: lo scheletro a costo minimo.** Motivazione: «stima più
stretta, e il lavoro sulla ricerca parallela affronta proprio le posizioni difficili». Con i numeri di
11.3 il lavoro atteso per le uscite dure è dello stesso ordine nei due scheletri (≥ 18 400 contro
≥ 20 000 ore-core), ma la forchetta dello scheletro a costo minimo è molto più stretta (3 600 – 53 000
contro 850 – 140 000), perché il numero delle sue uscite dure è meglio conosciuto; il costo resta
concentrato in poche posizioni difficili, che sono il bersaglio del lavoro sulla ricerca parallela.

**Soglia del ripiego nella campagna: 30 minuti, con raddoppio senza limite.** Sui 28 chiusi di 37061: 25
entro 30 minuti, tutti entro 120 (4×); più le chiusure a 31–61 minuti della misura 37076.

**Banco di prova per la ricerca parallela**: le uscite lente o aperte sul gestore riparato.

| bersaglio | scheletro | pezzi | esito | minuti | espansioni fatte | CPU ricevuta (core-s) |
|---|---|---:|---|---:|---:|---:|
| SAB_21_22_061 | costo minimo (N) | 22 | NON_PERDE | 78,1 | 6,7·10¹⁰ | 108 815 |
| SAB_21_22_024 | costo minimo (N) | 22 | NON_PERDE | 105,2 | 9,5·10¹⁰ | 152 286 |
| GAB_21_22_10 | attuale (C) | 22 | NON_PERDE | 114,7 | 8,9·10¹⁰ | 150 022 |
| SAB_19_20_105 | costo minimo (N) | 20 | aperto in movimento | 200,1 | > 1,83·10¹¹ | 294 262 |
| SAB_21_22_178 | costo minimo (N) | 22 | aperto in movimento | 200,1 | > 1,80·10¹¹ | 293 960 |
| GNB_19_20_134 | attuale (C) | 20 | aperto in movimento | 200,1 | > 1,73·10¹¹ | 289 789 |

Le FEN sono in `tools/libro/_carico_uscite/pilota_nuovo.txt` (dati derivati dal libro, fuori dal
repository; si rigenerano con `pilota_uscite.py coda3 --seme 20261121`). Risultati, tracce (con le
righe `radice`) e traiettorie in `_cluster/uscite/37061/<bersaglio>/`.
