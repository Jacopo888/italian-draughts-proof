# Formato del libro di aperture di Kingsrow Italian (`kr_italian.odb`)

Ricostruzione **dai soli dati** del file `kr_italian.odb` (24 286 804 byte, nella
cartella `third_party/kingsrow_italian/estratto/app/engines/`), con l'aiuto della guida del
programma (`KingsrowItalianHelp.htm`) e della pagina di Ed Gilbert sul libro
(`papers/gil_ital_book.txt`, `papers/gilbert_kr_italian.txt`). Nessun eseguibile di terzi
è stato avviato, la DLL `kr_italian64.dll` non è stata né eseguita né disassemblata.
Strumenti: script Python che leggono il file come dati, più il nostro generatore di mosse
(`verify/`, interfaccia di `docs/INTERFACCIA_CLI.md`) per i controlli.

Il lettore è `tools/libro/libro_kr.py` (libreria) e `tools/libro/libro.py` (riga di
comando); le prove sono in `tools/libro/test_libro.py`. Sono strumenti **non fidati**: il
libro serve solo a ordinare la ricerca (`docs/DESIGN.md` 2.4), mai a una prova.

## 0. Come leggere il documento

| Etichetta | Significato |
|---|---|
| **[certo]** | Verificato in modo meccanico su tutto il file, senza eccezioni (sezione 6). |
| **[molto probabile]** | Confermato da controlli statistici forti, con una piccola parte di casi non spiegati. |
| **[ipotesi]** | Congettura compatibile con i dati, non verificata. |
| **[ignoto]** | Non decifrato. |

## 1. In breve

- Il file è una **tabella hash a indirizzamento aperto** di 2 023 629 caselle da 12 byte, di
  cui **1 759 678 occupate**: una per posizione (la pagina di Gilbert dice "1.7M positions").
  Prima della tabella ci sono un'intestazione di 32 byte e una tabella di 806 maschere a 32
  bit (le dame).
- Ogni byte dopo l'intestazione è scritto **nibble per nibble come (nibble + 5) mod 16**: per
  leggere si toglie 5 da ogni mezzo byte. Una casella vuota è quindi 12 byte `0x55`.
- **La posizione è scritta per intero**, non solo come chiave hash: pezzi neri, pezzi bianchi,
  dame, tratto. Per leggere il libro non serve conoscere la funzione hash.
- Per ogni posizione c'è un **punteggio** di Kingsrow (positivo buono per il Nero, una pedina
  vale 100) e l'**indice della mossa del libro** (più, a volte, una seconda mossa) nell'ordine
  delle mosse di Kingsrow, che è ricostruito solo in parte (sezione 5).
- Validazione: 1 759 672 posizioni su 1 759 678 si raggiungono dalla posizione iniziale con
  mosse legali per il nostro generatore restando dentro il libro; le
  posizioni a 3 mosse dall'inizio sono esattamente **174**, e sono **le 174 aperture** della
  lista di Gilbert.

## 2. Struttura del file **[certo]**

| Offset | Lunghezza | Contenuto |
|---|---|---|
| 0 | 4 | `"4.01"` (ASCII): versione |
| 4 | 4 | u32 = 0 |
| 8 | 4 | u32 = 0x4000C42B **[ignoto]** (forse parametri di costruzione o una somma di controllo) |
| 12 | 4 | u32 = 1 **[ignoto]** |
| 16 | 4 | u32 = 1 759 678: numero di posizioni (= caselle occupate) |
| 20 | 4 | u32 = 2 023 629: numero di caselle della tabella hash |
| 24 | 4 | u32 = 611 **[ignoto]** |
| 28 | 4 | u32 = 806: numero di maschere delle dame |
| 32 | 806 × 4 | maschere delle dame (codificate, sezione 3) |
| 3 256 | 2 023 629 × 12 | caselle della tabella hash (codificate) |

Tutti gli interi sono little-endian. L'intestazione **non** è codificata. La lunghezza del file
è esattamente 32 + 4·806 + 12·2 023 629 = 24 286 804.

Le caselle vuote (263 951, il 13%) sono sparse in modo uniforme in tutto il file: è la firma
di una tabella hash con fattore di carico 0,87. La funzione hash **non** è stata ricostruita
(nessun campo della casella, preso come intero, dà la casella modulo 2 023 629): non serve,
perché il lettore scorre tutte le caselle.

## 3. Codifica **[certo]**

Ogni mezzo byte `n` memorizzato vale `(v + 5) mod 16`, dove `v` è il mezzo byte vero. Quindi
`v = (n − 5) mod 16`, applicato separatamente ai due mezzi byte. Come ci si è arrivati:

1. le caselle vuote sono 12 byte `0x55`, cioè zero codificato;
2. nelle parole B e C (sezione 4) ogni riga della damiera, presa nei due mezzi byte
   corrispondenti, assume **esattamente 81 = 3⁴ combinazioni** distinte su 1,76 milioni di
   posizioni: 4 caselle con 3 stati (vuota, nera, bianca). Da qui si ricava una sostituzione
   sui mezzi byte che rende le due parole disgiunte (nessuna casella con un pezzo nero e uno
   bianco): è unica a meno dell'ordine dei bit;
3. con l'ordine dei bit fissato dalla geometria (le 7 mosse del Bianco dalla posizione
   iniziale, sezione 6) la sostituzione risulta essere proprio "meno 5".

## 4. La casella (12 byte = tre parole u32 A, B, C, dopo la decodifica)

### 4.1 Numerazione dei bit **[certo]**

Nelle parole B, C e nelle maschere delle dame il bit `b` (0–31) è la casella

    casella FID = 4·(b div 4) + 4 − (b mod 4)

cioè ogni mezzo byte è una riga della damiera (riga 0 in alto, lato del Nero; numerazione e
colori di `docs/REGOLE.md` 2.1), e dentro la riga il bit 0 è la casella più a destra. Esempi:
bit 0 = casella 4, bit 3 = casella 1, bit 31 = casella 29.

### 4.2 Parole B e C **[certo]**

- B = tutti i pezzi del **Nero** (pedine e dame), C = tutti i pezzi del **Bianco**.
- Nessuna casella è in entrambe; nessuna pedina sulla riga di promozione del proprio colore;
  al più 12 pezzi per parte (controlli su tutto il file, sezione 6).

### 4.3 Parola A **[certo per i bit 0–1, 7–16 con dame; molto probabile per il resto]**

| Bit | Senza dame (bit 0 = 0) | Con dame (bit 0 = 1) |
|---|---|---|
| 0 | 0: nessuna dama | 1: ci sono dame |
| 1 | tratto: 1 = muove il Bianco, 0 = muove il Nero | uguale |
| 2–6 | `mossa`: indice della mossa del libro | uguale |
| 7–11 | `mossa2`: indice di una seconda mossa; 31 = nessuna | — |
| 7–16 | — | indice nella tabella delle maschere delle dame |
| 12–23 | `valore`: punteggio, intero con segno a 12 bit | — |
| 17–19 | — | sempre 0 |
| 20–31 | — | `valore`, intero con segno a 12 bit |
| 24–31 | sempre 0 | — |

Le dame: `maschera[indice]` (sezione 2, decodificata come le altre parole) è l'insieme delle
caselle con una dama; il colore viene da B e C. Su tutte le 8 870 posizioni con dame la maschera
è contenuta nei pezzi presenti e contiene ogni pezzo che sta sulla riga di promozione
dell'avversario (che deve essere una dama). Le 806 maschere sono tutte diverse e hanno da 1 a 5
caselle. Il campo 611 dell'intestazione potrebbe essere legato a queste maschere **[ignoto]**.

## 5. Che cosa significano i campi

### 5.1 Tratto **[certo]**

Bit 1 di A. La posizione iniziale ha il bit a 1 (muove il Bianco) e le sue 7 figlie a 0.
Tutti gli archi del libro (sezione 6) collegano posizioni con il tratto opposto.

### 5.2 Punteggio (`valore`) **[molto probabile]**

- **Scala e segno**: è il punteggio di Kingsrow, positivo buono per il **Nero**, una pedina =
  100 (guida del programma: "Positive values are good for black ... The value of a man is 100
  points", "+1 or −1 indicates an endgame database draw"). Il segno è confermato dalla minimax
  (sotto) e dalle aperture "probable loss" della lista di Gilbert: tutte e 8 hanno punteggio
  positivo dopo le 3 mosse (14…62, media 27) contro una media di circa 11 per le altre, e in
  quelle aperture è il Bianco a dover scegliere la mossa infelice. Le "probable loss" sono
  quindi sconfitte probabili del **Bianco**.
- **Distribuzione**: +1 nel 52,6% delle posizioni, −1 nel 44,1%; gli altri valori sono quasi
  tutti pari, fra −300 e +300 circa, con code fino a ±2047. Il valore 2047 compare solo in
  posizioni con dame (631 volte) **[ipotesi: "vinto"/"sconosciuto"]**.
- **±1 come patta**: la guida chiama ±1 la "patta da database". Nel libro ±1 marca la
  stragrande maggioranza delle posizioni: è il valore che la costruzione del libro (espansione
  per abbandono, "dropout expansion", con Kingsrow e il database a 10 pezzi) assegna alle linee
  che giudica patte **[ipotesi sul meccanismo; il significato "patta per Kingsrow" è coerente
  con tutte le misure di docs/LIBRO_COME_GUIDA.md]**.
- **Coerenza con la minimax**: per i genitori senza dame con almeno due mosse, tutte nel libro
  (23 836), il valore è uguale al minimo (muove il Bianco) o al massimo (muove il Nero) dei
  valori dei figli nel 91,6% dei casi; con la convenzione opposta l'accordo scende al 78,1%, con
  la negamax al 10,8%. L'accordo esatto riguarda però quasi solo i ±1: sulle posizioni con |valore| ≥ 2 il
  valore del genitore **non** è la minimax esatta dei figli (accordo 4%), ma ne è vicino
  (esempi: Nero al tratto 50 con figli 44, 58, 42; Bianco al tratto 124 con figli 132, 174).
  Lettura più probabile: ogni posizione porta il punteggio della **sua** ricerca, non un valore
  propagato **[ipotesi]**. Per l'uso come guida conta il segno e l'ordine di grandezza, che sono
  coerenti lungo le linee.

### 5.3 Indici di mossa (`mossa`, `mossa2`) **[molto probabile, non usati]**

- `mossa` (bit 2–6) è **sempre** minore del numero di mosse legali della posizione (su
  1 750 808 posizioni), e così `mossa2` quando non vale 31; `mossa2` è sempre diverso da
  `mossa`. Sono indici in una lista di mosse.
- L'ordine della lista è quello del generatore di Kingsrow, che non è documentato. La migliore
  ricostruzione trovata (mosse raggruppate per direzione, poi per bit della casella di partenza
  nella numerazione 4.1) fa coincidere la mossa indicata con l'unica figlia presente nel libro
  solo nel 51% dei casi (e la mossa indicata porta a una posizione del libro nel 70%). Non si
  può decidere dai soli dati se il resto sia un ordine diverso o se la mossa indicata porti
  spesso a posizioni non memorizzate (foglie). **Questi campi non sono usati dalla guida**: la
  guida usa le figlie presenti nel libro e i loro punteggi.
- 74 505 posizioni senza dame hanno `mossa2` ≠ 31: quasi tutte nodi interni con molte figlie
  nel libro (in media 3, contro 1,9).

## 6. Validazione (tutto il file)

`python3 -I -B tools/libro/libro.py controlla` e `... grafo --verify <dama_verify>`:

| Controllo | Esito |
|---|---|
| Lunghezza del file = intestazione + maschere + caselle | sì |
| Caselle occupate = campo "posizioni" | 1 759 678 = 1 759 678 |
| Posizioni ripetute (stessi pezzi, dame, tratto) | 0 |
| Caselle con pezzo nero e bianco insieme | 0 |
| Pedine sulla riga di promozione del proprio colore | 0 |
| Più di 12 pezzi per parte | 0 |
| Maschera delle dame fuori dai pezzi presenti / pezzo sulla riga di promozione non dama | 0 / 0 |
| Posizione iniziale presente | 1 volta, Bianco al tratto, valore 0 |
| Figlie della posizione iniziale nel libro | 7 su 7 (le 7 mosse legali) |
| Posizioni raggiungibili dall'inizio lungo archi del libro (mosse legali per `verify/`) | 1 759 672 su 1 759 678 (contando anche le posizioni con dame) |
| Posizioni a distanza 3 dall'inizio | 174 = le 174 aperture di Gilbert, tutte trovate seguendo le mosse della sua lista |
| Archi del libro (coppie posizione–figlia legale entrambe nel libro) | 2 292 534 |

Distribuzione per numero di pezzi (posizioni senza dame): 24: 21 748; 23: 10 182; 22: 186 227;
21: 78 562; 20: 581 924; 19: 181 682; 18: 471 067; 17: 102 334; 16: 88 913; 15: 15 688;
14: 10 503; 13: 1 009; 12: 771; ≤ 11: 192. Per distanza dall'inizio (mosse singole): picco fra
15 e 19 (circa 220 000 ciascuna), coda fino a 54.

## 7. Che cosa resta ignoto e che cosa chiedere all'autore

1. Il campo `0x4000C42B` e il `611` dell'intestazione.
2. L'ordine delle mosse a cui si riferiscono `mossa` e `mossa2` (ordine del generatore di
   Kingsrow per l'italiana: per direzione? per casella? catture in che ordine?) e il loro
   significato preciso (mossa migliore e seconda migliore? mosse "giocabili"?).
3. Il significato preciso del punteggio di una posizione interna: valore propagato dalle figlie
   o punteggio della ricerca di quella posizione? Che cosa vuol dire ±1 nel libro (patta
   da database, patta per la costruzione, altro) e 2047.
4. Con quali regole di presa Kingsrow ha costruito il libro (stessa domanda del database,
   `docs/DESIGN.md` 4.4): gli archi del libro sono tutti mosse legali per noi, ma il libro non
   contiene le alternative illegali che lo smentirebbero.
5. Permesso d'uso del libro per la ricerca (come per il database).
