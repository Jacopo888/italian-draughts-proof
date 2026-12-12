# Il libro di aperture di Kingsrow come guida non fidata della prova

Registro del lavoro «libro» (copia `libro/guida`, 15 e 16 novembre 2026). Il formato del file è
in `docs/FORMATO_LIBRO.md`. Il libro **non entra mai in una prova**: cambia solo l'ordine in cui
la ricerca prova le mosse (`docs/DESIGN.md` 2.4). Un suggerimento sbagliato costa tempo, non
correttezza; ogni certificato resta controllato dal verificatore non modificato.

## In breve

- **Il libro si legge per intero.** 1 759 678 posizioni complete (pezzi, dame, tratto), ciascuna
  con il punteggio di Kingsrow (positivo buono per il Nero, una pedina = 100) e l'indice della
  mossa scelta. Tutte raggiungibili dall'inizio con mosse legali per il nostro generatore; le 174
  posizioni a 3 semimosse sono esattamente le 174 aperture della lista di Gilbert.
- **Dove il libro finisce** (il numero che decide quanto del muro dei 20–24 pezzi il libro può
  saltare, sezione 3). Seguendo per l'obiettivo X la mossa migliore del libro per X e *tutte* le
  risposte dell'avversario, la prova esce dal libro in 26 121 punti per «il Bianco non perde» e
  66 377 per «il Nero non perde». Di queste uscite **circa metà avviene con al più 18 pezzi** (52%
  e 45%), l'**86% e l'85% con al più 20**, e il resto (14–15%) fra 21 e 24 pezzi. Quasi tutte le
  uscite (95%) sono risposte dell'avversario che il libro non ha analizzato, non mosse di X.
  In semimosse: picco a 18–20 per il Bianco, 17–21 per il Nero.
  Lettura: il libro porta la prova fino alla fascia di 18–20 pezzi lungo le sue linee, ma lascia
  decine di migliaia di posizioni da risolvere, di cui un sesto ancora sopra i 20 pezzi.
- **Affidabilità** (sezione 2, lavoro 36837, 326 lavori singoli fra 12 e 18 pezzi): dove il
  libro dice che X sta bene o è pari (punteggio visto da X ≥ −3), X **non ha mai perso** nei 137
  casi risolti (0 sconfitte); dove dice che X sta molto peggio (≤ −100), X ha perso in **tutti**
  gli 11 casi risolti. Nella fascia intermedia (−100, −30) 5 «regge» e 2 «cade». La mossa del
  libro per chi muove: in tutti gli 11 casi risolti in cui chi muove non perde, anche la figlia
  del libro non perde; una figlia presa a caso fuori dal libro perde in 7 casi su 10 risolti.
- **Che cosa è stato costruito** (spento per predefinizione, deterministico, legato al file per
  contenuto): un lettore (`tools/libro/`), un file dei suggerimenti, il suo uso nei numeri
  iniziali del lavoratore (`--libro-suggerimenti`) e nel gestore (`crea --libro`: stime delle
  foglie, ordine dei figli di una divisione, linee seme lungo il libro, preferenza «semplifica»).
- **Misure del gestore** (sezione 5; lavori 36846, 36848, 36850, 28 core): su 7 bersagli a 20–24
  pezzi lungo linee del libro **nessuno si chiude in più** con il libro; l'unico che si chiude in
  pochi minuti (L20_4, «il Nero non perde») si chiude **più lentamente**: 226 s → 240 s con i soli
  suggerimenti, 264 s con le linee seme, 292 s con seme e «semplifica». Le linee seme cambiano molto
  la forma del lavoro (fino a 17 volte i nodi del grafo superiore, lavoro rifatto dal 17–38% al
  9–14%, core fermi dall'11–31% al 2–12%), ma non il lavoro totale per chiudere. Il lavoro fuori
  dalla prova finale resta il 97% con e senza seme.
- **Raccomandazione per il pilota**: non attivare la guida del libro nella configurazione
  raccomandata. Usarla come strumento di conoscenza: il segno del punteggio è affidabile (per
  scegliere quale lato e quale obiettivo provare, e per non lanciare obiettivi persi: un punteggio ≤
  −100 per X è stato una sconfitta in tutti i casi risolti), e lo scheletro di 3.1 dice dove la
  prova deve davvero cercare. Le linee seme sono utili solo dove il gestore lascia fermi i core
  (L22_0: 3,2 volte il lavoro nello stesso tempo), come fonte di parallelismo, non come risparmio.

## 1. Che cosa c'è nel libro (riassunto di FORMATO_LIBRO)

| | |
|---|---|
| Posizioni | 1 759 678 (8 870 con dame) |
| Per numero di pezzi | 24: 21 748 · 22: 186 274 · 20: 582 288 · 18: 471 846 · 16: 89 821 · ≤ 14: 19 000 circa (anche i dispari) |
| Per semimossa dall'inizio | picco fra 15 e 19 (≈ 220 000 ciascuna), coda fino a 76 |
| Punteggio | +1 nel 52%, −1 nel 44% (patta per Kingsrow), il resto quasi tutto fra −300 e +300 |
| Foglie (posizioni senza figlie nel libro) | 372 936; per pezzi: 18 (160 034), 20 (68 199), 16 (66 128) i gruppi maggiori |
| Pesi della valutazione (`weights_ital_v2.bin`, `weights_nk_ital_v2.bin`) | presenti, fuori dal mandato, non letti |

Il punteggio non è una minimax esatta delle figlie (vale quasi solo per i ±1): è il punteggio
della ricerca di Kingsrow su quella posizione. Serve come segno e ordine di grandezza.

## 2. Quanto è affidabile, dove possiamo controllare

**Campione** (`libro.py campione --seme 20261115`): posizioni del libro senza dame con 12, 14,
16 e 18 pezzi, 8 per classe di punteggio (patta |v| ≤ 3, piccolo < 30, medio < 100, grande ≥
100), entrambi gli obiettivi; più 6 genitori per gradino con la figlia migliore del libro per chi
muove e una figlia legale fuori dal libro presa a caso (obiettivo: chi muove nel genitore). Un
lavoro singolo per obiettivo, modo `indizi`, opzioni raccomandate del lavoratore
(`--lab-pezzi 3/2 --lab-pezzi-dn 3/2`), 3·10⁷ espansioni, database 2–10. «Regge» = `NON_PERDE`
con certificato `VALIDO`; «cade» = `PERDE_INDIZIO` (perde se le etichette del database sono
giuste). Lavoro **36837** (cpu04, carico all'avvio 0,04; 16 core; 11 minuti). Nessun
certificato rifiutato.

Esito di ogni obiettivo secondo il punteggio del libro visto da chi deve non perdere:

| punteggio visto da X | regge | cade | non risolto |
|---|---:|---:|---:|
| < −100 | 0 | 11 | 21 |
| [−100, −30) | 5 | 2 | 24 |
| [−30, −3) | 9 | 0 | 23 |
| [−3, 4) | 45 | 0 | 19 |
| [4, 30) | 28 | 0 | 3 |
| [30, 100) | 26 | 0 | 6 |
| ≥ 100 | 29 | 0 | 3 |

- **Nessun errore di segno** fra i casi risolti: mai un lato dato per pari o migliore che perde.
- Dove il libro dà un lato molto peggio, quel lato perde in tutti i casi risolti; ma due terzi
  di quei casi non si risolvono a 3·10⁷ (cade, se cade, con molto lavoro: mediana 3,8·10⁶
  espansioni contro 3,9·10⁵ per «regge»). Fra −100 e −30 il libro è prudente: 5 casi su 7 reggono.
- Le posizioni risolte sono per lo più fino a 14 pezzi: a 16–18 pezzi il campione si risolve poco
  (a 18 pezzi 2 su 32): la misura vale soprattutto per la parte bassa, e la sua estensione a 20+
  pezzi è un'ipotesi.
- **Mosse**: 11 casi risolti su 11 in cui chi muove non perde e la figlia del libro è risolta: la
  figlia del libro non perde. Le figlie fuori dal libro: 7 perdono, 3 reggono (sui 10 risolti).

Tabelle complete per gradino: `python3 -I -B tools/libro/analizza_affidabilita.py --risultati
_cluster/libro/36837/affidabilita.json --lista _libro_carico/affidabilita.txt --grafo _libro/grafo.tsv`.

## 3. Dove il libro finisce, e le aperture che servirebbero

### 3.1 Esaurimento (`libro.py esaurimento`)

«Scheletro di prova» di X: dalla posizione iniziale, nei nodi di X si segue solo la figlia del
libro migliore per X, nei nodi dell'avversario tutte le risposte legali; si esce dal libro quando
X non ha figlie nel libro o quando una risposta dell'avversario non è nel libro.

| | il Bianco non perde | il Nero non perde |
|---|---:|---:|
| posizioni del libro nello scheletro | 12 728 | 34 077 |
| uscite | 26 121 | 66 377 |
| di cui risposte dell'avversario fuori dal libro | 24 827 | 62 615 |
| di cui X senza mossa del libro | 1 294 | 3 762 |
| uscite con ≤ 16 pezzi | 9% | 12% |
| uscite con ≤ 18 pezzi | 52% | 45% |
| uscite con ≤ 20 pezzi | 86% | 85% |
| uscite con ≤ 22 pezzi | 99,6% | 98% |

(pezzi della posizione da cui si esce; semimosse delle uscite: Bianco 4–30, picco 18–20; Nero
3–73, picco 17–21.)

### 3.2 Le posizioni a 3 semimosse (`libro.py aperture`)

Per «il Bianco non perde» serve **una** prima mossa e, per ogni risposta del Nero, **una** terza
mossa: 7 posizioni. Per «il Nero non perde» serve, per ognuna delle 7 prime mosse, **una**
risposta, e poi **tutte** le terze mosse del Bianco.

| obiettivo, scelta | posizioni a 3 semimosse | fuori dal libro | note |
|---|---:|---:|---|
| Bianco, mossa migliore del libro | 7 | 0 | prima mossa 23-19; punteggi −6…−1; profondità del libro sotto 36–51 |
| Bianco, difficoltà minima di Gilbert | 7 | 0 | prima mossa 23-19; difficoltà 2…98 |
| Nero, mossa migliore del libro | 47 | 10 | 4 delle 37 nel libro sono "probable loss" per il Bianco (difficoltà 3692, 3384, 3198, 1002) |
| Nero, difficoltà minima di Gilbert | 7 | 0 | risposte che offrono il cambio: il Bianco ha una sola mossa (presa obbligata), 23 pezzi |

Il secondo modo di scegliere per il Nero è la preferenza «semplifica» in piccolo: risposte dopo le
quali il Bianco è costretto a prendere. È un'ipotesi da misurare (il prezzo: punteggi del libro
leggermente favorevoli al Bianco, −14…−1), non un fatto. La difficoltà di Gilbert misura quanto
un'apertura è sbilanciata per il gioco, non il costo di una prova: è usata qui solo come
ordinamento a priori. Tabelle complete in `_libro/aperture3.txt` (dati derivati, non nel
repository).

## 4. La guida costruita

### 4.1 Il file dei suggerimenti

`libro.py suggerimenti --radici <bersagli>` scrive le posizioni del libro raggiungibili dai
bersagli lungo mosse del libro:

```
SUGGERIMENTI 1
fonte kr_italian.odb <sha256 del libro>
valore kingsrow_nero_positivo
pezzi minimo_entro 8 semimosse
pos <FEN canonico> <punteggio> [<pezzi>]
...
fine
```

`<pezzi>` (facoltativo) è il minimo numero di pezzi di una posizione del libro entro 8
semimosse sotto quella, lungo mosse del libro: quanto in fretta la linea semplifica.

### 4.2 Nel lavoratore (`solver/src/libro_guida.*`)

`--libro-suggerimenti F [--libro-passo T] [--libro-fattore Fa] [--libro-livelli K]` (predefiniti
30, 4, 3). Per una posizione del file, con s = punteggio visto da X e k = min(K, |s| div T):
s ≥ T ⇒ dn × Fa^k (difficile da confutare); s ≤ −T ⇒ pn × Fa^k (difficile da dimostrare). Sopra
i numeri iniziali di tutte le altre opzioni; aritmetica intera, valori in [1, MAXF]; mai un
risultato. `configurazione.txt` dichiara `libro_suggerimenti <sha256> voci n passo T fattore Fa
livelli K`; la continuazione di una sessione con un altro file è quindi rifiutata. Senza
l'opzione il codice della ricerca è quello di prima (stessa funzione, nessuna ricerca nel file).

### 4.3 Nel gestore (`manager/gestore/libro_guida.py`, politica pn)

`crea --libro F [--libro-passo --libro-fattore --libro-livelli] [--libro-lavoratore si|no]
[--libro-seme S] [--libro-semplifica D]`. Il file è copiato come `libro.txt`; CONFIG passa alla
versione 5 con la riga `libro <sha256> passo T fattore F livelli K lavoratore si|no seme S
semplifica D`; a ogni avvio il contenuto di `libro.txt` è confrontato con l'impronta (altrimenti
ALLARME, nessun lavoro). Effetti:

1. **stima** delle foglie aperte: lo stesso fattore del lavoratore; i numeri finiti restano
   finiti, i nodi decisi o esauriti non cambiano. Un nodo che il libro dà perso è provato dopo,
   mai tolto.
2. **ordine** dei figli di una divisione: prima la scelta di chi muove secondo il libro (per X la
   mossa del libro, per l'avversario la confutazione più probabile); i figli fuori dal file
   contano 0; a parità l'ordine del generatore.
3. **linee seme** (`--libro-seme S`): l'onda iniziale prosegue S livelli lungo il libro: nei nodi
   di X si divide e si segue solo il primo figlio nell'ordine di 2; nei nodi dell'avversario si
   divide e si seguono tutti i figli che sono nel libro. Ogni divisione aggiunge *tutti* i
   successori: nulla è tolto dal grafo.
4. **semplifica** (`--libro-semplifica D`): nei nodi di X, fra le figlie del libro entro D punti
   dalla migliore, prima quella con il minimo `<pezzi>` (la linea che semplifica prima).
5. `--libro-lavoratore si` (predefinito) passa lo stesso file ai lavori.

Ciò che non fa: non toglie mai un figlio, non dichiara mai un nodo risolto, non cambia nessun
controllo. Con `--libro` assente nessuna funzione del modulo viene chiamata.

### 4.4 Prove

- `solver/tests/test_libro.py` (CTest `libro`): file dei suggerimenti buoni e cattivi; stesso
  lavoro due volte = stessi file; suggerimenti che non agiscono (posizioni mai incontrate,
  `--libro-livelli 0`) = la ricerca di prima, byte per byte; con suggerimenti giusti, sbagliati e
  misti gli esiti risolti non cambiano e i certificati sono `VALIDO`; `configurazione.txt` dichiara
  il file per contenuto. Verde in WSL.
- `manager/tests/test_libro.py`: CONFIG versione 5 (scrittura, rilettura, rifiuti), `libro.txt`
  alterato ⇒ nessun lavoro; su posizioni reali senza database, con suggerimenti a favore del Nero,
  del Bianco e misti (più seme 4 e semplifica 40) lo stesso esito della corsa senza libro, due corse
  identiche, certificati `VALIDO` altrove, secondo `esegui` senza nuove decisioni; i lavori ricevono
  i suggerimenti solo con `--libro-lavoratore si`; le funzioni pure dell'ordine e della stima. Verde
  in WSL (12 corse con libro, 10 con lavori diversi da quelle senza).
- `tools/libro/test_libro.py`: il lettore su libri minuscoli costruiti a mano (con `--vero` anche
  fatti del file vero).

## 5. Misure del gestore

**Configurazione** (docs/REVISIONE_GESTORE.md, «Configurazione raccomandata»): `crea --politica pn
--finestra 168 --continuazione si --catena 4 --resoconto leggero --perdite indizio --dividi
utile`, B0 = 10⁶, R = 2, D = 2, budget massimo 256 B0; `esegui --esecutore servizio --sessioni
400 --memoria-gb 160 --anticipa si --gestione-sessioni costo`; lavoratore `--mib-tabella-max 4096
--lab-pezzi 3/2 --lab-pezzi-dn 3/2` più le opzioni raccomandate del laboratorio 1; database 2–10;
28 processi; 12 minuti per corsa. Variante **libro** = la stessa più `--libro <file> --libro-seme
6` (stime, ordine, linee seme per 6 livelli, gli stessi suggerimenti al lavoratore; passo 30,
fattore 4, livelli 3). Script `tools/libro/cluster/libro_02_gestore.sh`, bersagli scelti dal libro
(`libro.py bersagli`: posizioni a 20, 22, 24 pezzi con almeno 300 discendenti nel libro), file dei
suggerimenti = le 22 357 posizioni del libro sotto i bersagli.

**Quanto libro c'è sotto i bersagli** (scheletro di 3.1 a partire dal bersaglio):

| bersaglio | pezzi | punteggio | posizioni del libro sotto | profondità | uscite dallo scheletro | di cui ≤ 18 pezzi |
|---|---:|---:|---:|---:|---:|---:|
| L20_0, obiettivo W | 20 | −1 | 602 | 12 | 73 | 30% |
| L20_4, obiettivo B | 20 | +1 | 900 | 13 | 15 | 100% |
| L22_0, obiettivo W | 22 | −22 | 512 | 15 | 2 | 50% |
| L24_5, obiettivo B | 24 | +28 | 20 385 | 83 | 1 981 | 62% |

**Lavoro 36846** (cpu04, carico all'avvio 1,75; il carico all'avvio delle corse successive, fino a
24, è la coda della corsa precedente sullo stesso nodo: nessun altro lavoro vi girava).

| bersaglio | variante | esito | tempo (s) | lavori | espansioni | rifatte | µs CPU / espansione | slot liberi | nodi di G | nodi di X divisi | alternative di X per nodo |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| L20_0_W | base | non chiuso | 734 | 583 | 8,88·10⁹ | 19% | 1,82 | 11% | 95 | 8 | 10,8 |
| L20_0_W | libro | non chiuso | 731 | 1 793 | 8,67·10⁹ | 14% | 2,06 | 4% | 681 | 63 | 7,4 |
| L20_4_B | base | **NON_PERDE** | **217** | 230 | 2,15·10⁹ | 38% | 1,85 | 29% | 62 | 1 | 10,0 |
| L20_4_B | libro | **NON_PERDE** | **266** | 1 273 | 2,64·10⁹ | 11% | 2,26 | 4% | 737 | 59 | 7,2 |
| L22_0_W | base | non chiuso | 722 | 36 | 1,45·10⁹ | 5% | 1,59 | 86% | 15 | 2 | 6,0 |
| L22_0_W | libro | non chiuso | 723 | 192 | 4,58·10⁹ | 13% | 1,69 | 59% | 47 | 5 | 6,8 |
| L24_5_B | base | non chiuso | 729 | 381 | 9,15·10⁹ | 17% | 1,67 | 20% | 58 | 1 | 10,0 |
| L24_5_B | libro | non chiuso | 732 | 1 815 | 8,54·10⁹ | 9% | 2,18 | 2% | 1 013 | 82 | 6,4 |

(«alternative di X per nodo»: figli di un nodo diviso dove muove X che hanno avuto almeno un lavoro
o sono stati divisi a loro volta. Entrambi i certificati di L20_4_B `VALIDO` nella cartella con la
sola chiusura.)

Che cosa dicono:

- **Nessun bersaglio in più si chiude.** I tre che non si chiudevano non si chiudono nemmeno con il
  libro; quello che si chiude si chiude **più lentamente** (266 s contro 217, 1,23 volte; 23% di
  espansioni in più).
- Il seme fa quello che deve sulla forma del grafo: molti più nodi già divisi lungo il libro (fino
  a 17 volte), meno alternative di X provate per nodo (6–7 invece di 10), molto meno lavoro rifatto
  (9–14% invece di 17–38%) e i core quasi sempre occupati (slot liberi 2–4% invece di 11–29%). Su
  L22_0_W, dove la corsa base lascia fermi l'86% dei core, il seme dà lavoro parallelo: 3,2 volte
  le espansioni nello stesso tempo (ma la radice non si chiude comunque).
- Il prezzo: i lavori sono 3–6 volte più numerosi e più piccoli, e la CPU per espansione cresce
  del 6–22% (lavori più corti: più avvio e chiusura per espansione; la ricerca nel file dei
  suggerimenti è una tabella con filtro, il suo costo non è stato isolato).
- Lavori fuori dalla prova finale: in questa corsa le cartelle chiuse sono state potate prima del
  conteggio, che quindi non è attendibile; vedi il lavoro successivo.

**Lavoro 36848** (cpu04, carico all'avvio 0,85; poi la coda delle corse precedenti; 8 minuti per
corsa). Il bersaglio che si chiude con quattro varianti; tre bersagli a 20 pezzi con tre varianti.
**senzaseme** = suggerimenti a stime, ordine e lavoratore, senza linee seme; **semplifica** =
libro (seme 6) più `--libro-semplifica 40`. File dei suggerimenti: 23 806 posizioni.

| bersaglio | variante | esito | tempo (s) | lavori | espansioni | rifatte | µs CPU / espansione | slot liberi | nodi di G | alternative di X per nodo |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L20_4_B | base | NON_PERDE | **226** | 232 | 2,16·10⁹ | 38% | 1,85 | 31% | 62 | 10,0 |
| L20_4_B | senzaseme | NON_PERDE | 240 | 233 | 2,16·10⁹ | 38% | 1,95 | 32% | 62 | 10,0 |
| L20_4_B | libro | NON_PERDE | 264 | 1 272 | 2,61·10⁹ | 11% | 2,28 | 4% | 737 | 7,2 |
| L20_4_B | semplifica | NON_PERDE | 292 | 1 277 | 2,91·10⁹ | 11% | 2,26 | 6% | 773 | 7,1 |
| L20_4_W | base | non chiuso | 492 | 283 | 4,89·10⁹ | 23% | 1,87 | 17% | 62 | 5,1 |
| L20_4_W | senzaseme | non chiuso | 492 | 283 | 4,89·10⁹ | 23% | 1,95 | 17% | 62 | 5,1 |
| L20_4_W | libro | non chiuso | 485 | 2 099 | 5,32·10⁹ | 9% | 2,26 | 6% | 1 996 | 4,5 |
| L20_5_B | base | non chiuso | 489 | 299 | 4,82·10⁹ | 27% | 1,82 | 22% | 54 | 8,0 |
| L20_5_B | senzaseme | non chiuso | 493 | 299 | 4,92·10⁹ | 28% | 1,86 | 20% | 54 | 8,0 |
| L20_5_B | libro | non chiuso | 482 | 1 481 | 5,18·10⁹ | 13% | 2,13 | 12% | 660 | 6,6 |
| L20_7_B | base | non chiuso | 497 | 376 | 5,27·10⁹ | 21% | 1,87 | 11% | 64 | 7,0 |
| L20_7_B | senzaseme | non chiuso | 496 | 375 | 5,04·10⁹ | 21% | 1,96 | 11% | 64 | 7,0 |
| L20_7_B | libro | non chiuso | 495 | 937 | 4,95·10⁹ | 12% | 2,09 | 5% | 217 | 7,2 |

- **senzaseme** non cambia quasi nulla: stessi nodi, stessi lavori (232 contro 233 su L20_4_B,
  identici su L20_4_W): ai livelli alti del grafo i figli di una divisione hanno già i numeri del
  lavoro del genitore (`seme` di continuo.py), e i suggerimenti agiscono solo sulle foglie che
  non li hanno; nel lavoratore le posizioni del libro sono una frazione minima dei nodi. Costa il
  3–5% di CPU per espansione (la ricerca nella tabella dei suggerimenti a ogni nodo nuovo, qui
  isolata perché i lavori sono gli stessi) e il 6% di tempo sul bersaglio che si chiude.
- **semplifica** su L20_4_B è più lenta del libro semplice (292 s contro 264): su questo bersaglio
  la linea che semplifica prima non è la più economica da dimostrare.
- La riproducibilità: L20_4_B base e libro danno gli stessi lavori e gli stessi numeri nei
  lavori 36846, 36848 e 36850 (230–232 e 1 272–1 273 lavori nei riassunti, che contano anche i
  lavori decisi e non ancora consumati alla fine), come atteso con la sequenza fissa.

**Lavoro fuori dalla prova finale** (lavoro 36850, cpu04, carico all'avvio 5,1 — coda di 36848;
L20_4_B, cartelle non potate; `tools/libro/analizza_corsa.py`). Una catena di lavori continuati è
«nella prova» se uno dei suoi lavori ha il certificato, o un certificato di un figlio, nella
chiusura del certificato della radice; una catena costa le espansioni del suo lavoro più grande (un
lavoro continuato conta dall'inizio).

| variante | lavori | catene | catene nella prova | espansioni delle catene | nella prova | fuori dalla prova |
|---|---:|---:|---:|---:|---:|---:|
| base | 237 | 106 | 7 (6,6%) | 2,15·10⁹ | 7,1·10⁷ (3,3%) | **96,7%** |
| libro (seme 6) | 1 336 | 720 | 28 (3,9%) | 1,94·10⁹ | 4,6·10⁷ (2,4%) | **97,6%** |
| semplifica | 1 338 | 778 | 15 (1,9%) | 2,01·10⁹ | 5,0·10⁷ (2,5%) | **97,5%** |

Lo spreco è ancora più alto di quello del gestore di Chinook (78% delle ricerche fuori dalla prova),
e **il seme lungo il libro non lo riduce**: la parte che finisce nella prova è piccola in entrambi i
casi (l'albero di prova chiuso di L20_4_B costa 5–7·10⁷ espansioni, la corsa 2·10⁹). La causa
principale non è l'ordine delle mosse di X ai livelli alti (lì il libro e il gestore scelgono
presto bene: 10 o 7 alternative per nodo di X, ma quasi tutte chiuse in poco), ma i tentativi
IGNOTO prima delle divisioni e i lavori su nodi poi chiusi dal lavoro di un antenato: il lavoro
che la continuazione e le divisioni rifanno o abbandonano.

## 6. Che cosa il libro può e non può fare

- **Può** dire quale lato sta meglio (affidabile dove abbiamo potuto controllare) e quale mossa
  gioca un motore forte; dare alla prova uno scheletro di linee già esplorate; indicare le 7
  posizioni a 3 semimosse di cui ha bisogno «il Bianco non perde» (con 23-19) e le 47 (o 7, con la
  scelta delle risposte che costringono a prendere) di «il Nero non perde».
- **Non può** rendere più economica una posizione difficile: le linee del libro sono quelle in cui
  l'avversario gioca le risposte più forti, a materiale pari, e lì la prova costa quanto prima. Le
  uscite dallo scheletro sono decine di migliaia, per un sesto sopra i 20 pezzi.
- «Fuori dal libro» vuol dire «non analizzato», non «cattivo»: il 95% delle uscite sono risposte
  dell'avversario che il libro non ha guardato, e vanno dimostrate tutte.

## 7. Scartato, rischi, domande all'autore

- Gli indici di mossa del libro (`mossa`, `mossa2`) non sono usati: l'ordine delle mosse di
  Kingsrow non è ricostruito con certezza (FORMATO_LIBRO 5.3). La guida usa le figlie presenti
  nel libro e i loro punteggi.
- Le posizioni con dame (0,5%) sono lette con il loro punteggio come le altre.
- Rischio: l'affidabilità è misurata fino a 16 pezzi (a 18 si risolve poco); a 20+ è un'ipotesi.
- Rischio: la CPU per espansione del lavoratore cresce del 3–5% con i suggerimenti attivi (ricerca
  nella tabella per ogni nodo nuovo); spenti, il costo è nullo (nessuna ricerca).
- Non provato: fattori diversi da passo 30 / fattore 4 / livelli 3; seme di profondità diversa da 6;
  semplifica con soglie diverse da 40; la difficoltà di Gilbert come ordinamento nel gestore (solo
  come analisi delle aperture, 3.2).
- Domande per Ed Gilbert: in FORMATO_LIBRO 7.

## 8. Registro dei lavori sul cluster (etichetta `libro`, nodo cpu04)

| Lavoro | Carico all'avvio | Core | Contenuto | Esito |
|---|---|---:|---|---|
| 36835 | 0,09 | 16 | affidabilità, primo tentativo | build fallita (mancava `docs/` fra le cartelle copiate) |
| 36837 | 0,04 | 16 | affidabilità: 326 lavori singoli, 12–18 pezzi | completo; nessun certificato rifiutato |
| 36846 | 1,75 | 28 | gestore base / libro, 4 bersagli, 12 min | completo; L20_4_B `VALIDO` in entrambe |
| 36848 | 0,85 | 28 | gestore, 4 bersagli a 20 pezzi, 3–4 varianti, 8 min | completo; L20_4_B `VALIDO` in tutte |
| 36850 | 5,1 (coda di 36848) | 28 | L20_4_B senza potatura: lavoro fuori dalla prova | completo; `VALIDO` |
| 36851 | 7,8 (coda di 36850) | 28 | rete di correttezza: `gestore3_04_finale.sh` invariato + `manager/tests/test_libro.py` (`tools/libro/cluster/libro_03_rete.sh`) | **RETE VERDE**, **REVISIONE VERDE** (riproduttori fuori posto 0, modo anticipo verde); suite del lavoratore 20/20 compreso il nuovo CTest `libro`; 0 avvisi del compilatore; `test_libro` del gestore OK |

Con le opzioni del libro spente le decisioni di ricerca e del gestore sono quelle di prima: la
rete completa passa senza modifiche ai suoi test, e i test B3 (lavoratore) mostrano che con il file
presente ma senza effetto i file dei lavori sono identici byte per byte.
