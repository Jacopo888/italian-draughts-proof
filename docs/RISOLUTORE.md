# Risolutore di base (lavoratore `solver/`) — specifica

Stato: bozza 1 con le errata della sezione 13 (dopo il risolutore di base), fase 4 di `docs/DESIGN.md`. Data: 2026-11-13.

Questo documento basta per scrivere il **risolutore di base** (il lavoratore di DESIGN 4.5), il suo accesso veloce al database, i suoi test e il **gestore minimo** della fase 4. Prevalgono su di esso, nell'ordine, `docs/DESIGN.md`, `docs/CERTIFICATI.md` e `docs/SCANSIONE.md`. Dove questi lasciano spazio, le scelte fatte qui sono marcate **[S*n*]** ed elencate in 12.1; gli scostamenti e le interpretazioni di DESIGN sono in 12.2.

Il documento non contiene codice. Le forme "deve", "non deve", "può" sono vincolanti. Lo pseudocodice è normativo nel comportamento, non nella forma.

---

## 0. Convenzioni e fonti

- W = Bianco, B = Nero, X il giocatore dell'obiettivo G_X (DESIGN 2.2), Y il suo avversario. Valori V/P/S per chi muove (CERTIFICATI 0).
- La ricerca per G_X è un grafo AND/OR: **nodi OR** quelli con X al tratto, **nodi AND** quelli con Y al tratto. "Dimostrato" = NON_PERDE (G_X vale), "confutato" = PERDE (G_X non vale). pn/dn = numeri di prova/confutazione nel senso di Allis.
- `succ(q)`, `non_perde_X`, `perde_X`, `foglia(q)`, record `scelta`/`tutte`/`foglia`, uscite, riferimenti, ranghi: come in CERTIFICATI 1–5.
- d(n) = profondità di un nodo sul percorso corrente della ricerca (radice del lavoro: 0).

Letteratura (file in `papers/`, citati con pagina o sezione):

| Sigla | Opera | File |
|---|---|---|
| [PL07] | Pawlewicz, Lew, "Improving Depth-first PN-Search: 1+ε Trick", CG 2006 | `pawlewicz2007_eps.txt` |
| [KM04] | Kishimoto, Müller, "A General Solution to the Graph History Interaction Problem", AAAI-04, pp. 644–649 | `kishimoto2004_ghi_aaai.txt` |
| [K05] | Kishimoto, tesi di dottorato, Alberta 2005 | `kishimoto2005_thesis.txt` |
| [K10] | Kishimoto, "Dealing with Infinite Loops, Underestimation, and Overestimation of Depth-First Proof-Number Search", AAAI-10, pp. 108–113 | `kishimoto2010_tca_snda.txt` |
| [S12] | Kishimoto, Winands, Müller, Saito, "Game-Tree Search Using Proof Numbers: The First Twenty Years", ICGA J. 35(3), 2012 | `survey2012_pn20years.txt` |
| [S05] | Schaeffer et al., "Solving Checkers", IJCAI 2005 | `schaeffer2005_ijcai.txt` |
| [S07] | Schaeffer et al., "Checkers Is Solved", Science 317, 2007 | `schaeffer2007_science.txt` |
| [Ka10] | Kaneko, "Parallel Depth First Proof Number Search", AAAI-10 | `kaneko2010_pdfpn.txt` |

Il risultato di completezza di df-pn con TCA attribuito a Franz et al. (IJCAI 2022) dalla revisione (punto 11) **non è in `papers/`** e DESIGN 8 punto 5 lo dà ancora da verificare. Questo documento non lo usa: la garanzia di progresso sui cicli (4.3) è dimostrata qui, con un meccanismo proprio.

---

## 1. Ambito

### 1.1 Che cosa fa

Il risolutore riceve una posizione, un obiettivo G_X, un budget e un insieme di lemmi; cerca con df-pn seriale una prova o una confutazione di G_X; restituisce un esito e, quando l'esito è certo, un **certificato** nel formato di CERTIFICATI 5 che `dama_verify cert` deve accettare.

### 1.2 Proprietà richieste, in ordine di priorità

1. **Correttezza.** Ogni certificato prodotto è valido; nessun indizio entra in un certificato; nessun risultato condizionale esce dal lavoro. Il risolutore non è fidato (DESIGN 2.4): la correttezza della prova la decide `dama_verify`. Un certificato rifiutato è un errore del risolutore da correggere, non un caso da tollerare.
2. **Terminazione** di ogni chiamata entro il budget (2.4), sempre; **completezza** su grafi finiti con memoria sufficiente (4.3).
3. **Strumentazione** completa fin dal primo giorno (sezione 9), perché il laboratorio della fase 5 parta da misure.
4. **Riproducibilità**: a parità di configurazione e con budget in espansioni, esecuzioni ripetute danno lo stesso esito, gli stessi contatori e lo stesso certificato byte per byte.
5. La velocità **non** è un obiettivo del risolutore di base. Ogni ottimizzazione che complica gli invarianti di 4.4 appartiene al laboratorio.

### 1.3 Che cosa resta fuori, di proposito

| Escluso | Dove va |
|---|---|
| Parallelismo (thread, df-pn parallelo [Ka10], SPDFPN, job-level) | fase 5 |
| Correzioni della sovrastima su DAG (SNDA, WPNS, [K10] pp. 110–111; [S12] §6.1) | fase 5 |
| Inizializzazione euristica dei numeri (si lascia un aggancio, 3.4), df-pn+, costi sugli archi [Ka10] | fase 5 |
| Soluzione GHI di Kishimoto–Müller con voci gemelle e simulazione [KM04] | non serve qui: 4.1 spiega perché |
| Canonizzazione dei colori nella tabella (sezione 7) | fase 5, con i test di 7.2 |
| Cache del database, ricodifica, prefetch | fase 5 (`egdb/` veloce) |
| PN², DeepPN, EWS, focused df-pn, ricerche ausiliarie | fase 5 |
| Politiche di eliminazione dell'archivio durante un lavoro (6.3) | fase 5 |
| Lavori con ipotesi esterne, certificati con uscita verso la radice del lavoro | estensione (DESIGN 4.5; domanda 12.4 D6) |
| Gestore completo (selezione MF-VE, PBS, NUMA, più nodi) | fase 6 |

### 1.4 Moduli e dipendenze

- `solver/`: libreria del risolutore, eseguibile `dama_solver`, risolutore elementare di confronto (10.5), test.
- `egdb/`: accesso veloce al database per la ricerca (sezione 8). Non fidato.
- Il risolutore collega `core/` (mosse) ed `egdb_raw/` (lettura grezza, già fidato e collegabile da chiunque). **Non** collega `verify/` né `ref/`: li usa solo come processi esterni nei test e nel gestore (DESIGN 4.2: la separazione è voluta).
- C++20, solo libreria standard, compilabile con g++ 13.3 e g++ 15 (DESIGN 3.3).

---

## 2. Interfaccia

### 2.1 La chiamata

```
risolvi(sessione, radice p, obiettivo X, budget B, lemmi L) → Risultato
```

- Una **sessione** contiene configurazione (2.8), istanza (8.1), tabella di trasposizione (sezione 5), archivio dei testimoni (sezione 6) e lemmi caricati. Una chiamata usa e arricchisce tabella e archivio della sua sessione. L'eseguibile crea una sessione nuova per ogni lavoro; i test possono fare più chiamate nella stessa sessione (per esempio 4.6, caso 1, passo 6).
- **Lavoro autosufficiente** (DESIGN 4.5): nessuna storia dalla radice globale, nessuna ipotesi esterna. Il percorso della ricerca parte vuoto a ogni chiamata.
- Sessioni con obiettivi diversi non condividono tabella né archivio (sezione 7).

### 2.2 Esiti

| Esito | Significato | Allegati |
|---|---|---|
| `NON_PERDE` | G_X vale | certificato NON_PERDE con radice p (6.4) |
| `PERDE` | G_X non vale, dimostrato su basi valide (posizioni senza mosse, foglie con sconfitta certificata, lemmi PERDE) | certificato PERDE con ranghi (6.5) |
| `PERDE_INDIZIO` | la confutazione trovata poggia su almeno un'etichetta di sconfitta del database non certificata | nessun certificato; elenco delle foglie-indizio usate (best effort, 2.6) |
| `IGNOTO` | nessuno dei tre | motivo (2.4, 6.6, 6.8), dati per figlio (2.6) |

Rispetto ai tre stati di DESIGN 2.2, `PERDE_INDIZIO` è uno stato **IGNOTO** (nessun certificato) con un'informazione in più per il gestore; nei file e nei tipi è distinto da `PERDE` e da `IGNOTO` perché non possa essere confuso con nessuno dei due (DESIGN 2.3, secondo punto; revisione, risposta 2).

In ogni esito il risultato contiene anche le statistiche (sezione 9) e la configurazione completa (9.5).

### 2.3 Modalità di trattamento delle etichette di sconfitta

Una foglia valida del database con `perde_X` vero e `sconfitta_certificata` falso (sempre così per Kingsrow, CERTIFICATI D6) si tratta in uno di due modi, fissato per l'intera chiamata **[S1]**:

- **`indizi`** (predefinita): la foglia è un **terminale-indizio** (confutata, tipo indizio). Serve allo scenario di patta: una confutazione basata su indizi dice al gestore "questa linea è probabilmente persa per X" senza pretendere di dimostrarlo. Un indizio sbagliato può solo far perdere completezza (DESIGN 2.3).
- **`certo`**: la foglia è un **nodo interno ordinario**, espanso con le sue mosse come una posizione fuori dominio. Serve a ottenere `PERDE` certificati fino a posizioni senza mosse (insieme A, 10.3; ramo "vittoria" del progetto). In questa modalità `PERDE_INDIZIO` non può comparire.

Le foglie `non_perde_X` sono terminali dimostrati in entrambe le modalità (sotto la premessa di coerenza, CERTIFICATI 3.4). Le foglie `perde_X` con `sconfitta_certificata` vero (solo grafi astratti e tabelle finte, oggi) sono terminali confutati certi in entrambe.

Opzione `certifica_perde` (predefinita no): in modalità `indizi`, se la radice risulta `PERDE_INDIZIO` e resta budget, si rilancia la ricerca sulla stessa sessione in modalità `certo` con il budget residuo. Al passaggio a `certo` tutte le voci `INDIZIO` della tabella si eliminano (in `certo` `stato` non può restituire `CONF(indizio)`, 3.10); i record NON_PERDE e PERDE certi dell'archivio restano, perché valgono in entrambe le modalità (13, decisione 6).

### 2.4 Budget

Il budget è una tupla di limiti; **almeno uno tra `max_espansioni` e `max_secondi` deve essere finito**, altrimenti la chiamata è rifiutata come errore d'uso (la terminazione con tabella limitata dipende dal budget, 4.3.4).

| Campo | Definizione esatta |
|---|---|
| `max_espansioni` | numero massimo di **espansioni** della fase di ricerca. Un'espansione è una generazione della lista dei successori di una posizione non terminale fatta da `MID` (3.7) o dall'espansione forzata della chiusura (4.3). Ogni attivazione conta 1, anche se la posizione era già stata espansa (riespansione). Le classificazioni dei figli (3.5) non sono espansioni e si contano a parte. Il controllo avviene a ogni espansione: il limite è esatto e riproducibile |
| `max_secondi` | tempo reale (orologio monotono) dall'inizio di `risolvi` alla fine della fase di ricerca. Controllato ogni 1024 espansioni, ogni 1024 iterazioni del ciclo di `MID` (contate in tutte le attivazioni) e ogni 1024 nodi visitati dalla chiusura: nessun ciclo del risolutore può girare a lungo senza guardare l'orologio, anche senza espansioni (13, decisione 3). Non riproducibile |
| `max_attivazioni` | facoltativo, predefinito spento: numero massimo di attivazioni di `MID` (chiamate, anche quelle che finiscono su un terminale senza espandere). Superato: `INTERRUZIONE(budget_attivazioni)`. È un tetto rigido contro cicli di attivazioni senza espansioni non previsti (13, decisione 3); con il solo budget in espansioni e attivazioni il risultato resta riproducibile |
| `max_espansioni_estrazione`, `max_secondi_estrazione` | budget separato per le ricerche supplementari dell'estrazione (6.6) e per la chiusura finale (4.3.3). Predefiniti: 10 % del budget di ricerca, almeno 10^4 espansioni |
| `max_secondi_totali` | limite su tutto (ricerca, chiusure, estrazione, scrittura, autoverifica) |
| `mib_tabella` | dimensione **fissa** della tabella di trasposizione, allocata all'avvio (5.5) |
| `mib_archivio` | limite della memoria dell'archivio (6.1) |
| `max_pendenti` | numero massimo di elementi in PEND (4.4) |
| `max_nodi_chiusura` | numero massimo di nodi del grafo esplicito costruito dalla chiusura (4.3); predefinito: illimitato fino a `mib_archivio` |
| `memoria_dichiarata` | memoria che il lavoro dichiara al gestore. All'avvio il risolutore controlla che tabella + archivio + pendenti + indice del database + margine stimato non la superino; se la superano rifiuta la configurazione (DESIGN 3.1: OpenPBS non confina la memoria) |

Al raggiungimento di un limite la ricerca si interrompe in un punto pulito (3.9): ogni attivazione sul percorso esce come "non risolta" (3.8). L'esito è `IGNOTO` con motivo `budget_espansioni`, `budget_tempo`, `archivio_pieno` o `pendenti_pieni`, a meno che la chiusura finale (4.3.3) risolva la radice. Dati per figlio e certificati dei figli risolti (6.9) si producono comunque, entro il budget di estrazione.

### 2.5 Lemmi

Un lemma è un risultato incondizionato già verificato (CERTIFICATI 4.5): (tipo, obiettivo, nodo) più l'impronta di un certificato C, con il nodo in N(C) e la chiusura di C verificata. File d'ingresso:

```
LEMMI 1
lemma <NON_PERDE|PERDE> <W|B> <nodo> sha256:<impronta di C> <tipo di C> <obiettivo di C> <radice di C>
...
fine
```

`<nodo>` e `<radice di C>` come in CERTIFICATI 5.3 (FEN canonico o id). I file dei certificati citati stanno in una cartella `--pacchetto-lemmi`. Il risolutore **non** verifica i lemmi: è compito di chi li fornisce (il gestore, 11); un lemma falso produce un certificato che il controllore rifiuta.

**Lemma sulla radice.** Un lemma il cui nodo è la radice del lavoro **si ignora**: la radice si cerca normalmente. Un certificato non può avere la radice come uscita (la radice deve avere un record, CERTIFICATI 2.5, `E_RADICE_ASSENTE`); chi ha già il lemma della radice non ha bisogno del lavoro (13, decisione 2). Il tipo e l'obiettivo che determinano l'effetto di un lemma (tabella sotto) sono quelli del certificato C citato; una riga il cui tipo/obiettivo non è implicato da quelli di C è un errore d'uso.

Uso in un lavoro per G_X (CERTIFICATI 4.2):

| Lemma | Effetto nella ricerca | Nel certificato |
|---|---|---|
| NON_PERDE per G_X | terminale dimostrato | `uscita` verso C (solo in certificati NON_PERDE) |
| PERDE per G_Y | terminale dimostrato (X vince, quindi non perde) | `uscita` verso C (solo in certificati NON_PERDE) |
| PERDE per G_X | terminale confutato certo, rango −1 (6.5) | `uscita` verso C (solo in certificati PERDE) |
| NON_PERDE per G_Y | ignorato | — |

### 2.6 Dati per figlio

Risponde alla revisione, punto 10: il gestore riceve dati distinti per i figli effettivamente esplorati, non i soli numeri della radice. Per ogni successore c della radice (nell'ordine di 3.11), e, se `profondita_dati` = 2, per ogni successore dei figli:

| Campo | Contenuto |
|---|---|
| `nodo` | FEN canonico (o id) |
| `classe` | `SENZA_MOSSE`, `FOGLIA <V|P|S> <cert|-|>`, `NON_FOGLIA <motivo>` (8.2), `LEMMA`, oppure `-` se mai classificato |
| `stato` | `DIMOSTRATO` (incondizionato), `CONFUTATO` (certo), `INDIZIO`, `APERTO`, `NON_VISITATO` |
| `certificato` | impronta del certificato estratto per c (6.9), se `stato` è `DIMOSTRATO`/`CONFUTATO` e l'opzione `certificati_figli` è attiva; altrimenti `-` |
| `pn`, `dn` | ultimi valori in tabella, nelle unità di questo lavoro (inizializzazione di 3.4) |
| `md` | distanza minima (4.2) |
| `espansioni` | espansioni fatte mentre c era sul percorso (somma su tutte le attivazioni) |
| `visite` | numero di attivazioni di c |
| `ripetizione_radice` | 1 se almeno una volta c è stato dimostrato **condizionatamente alla radice** (risultato con cond = 0, 4.4): "c è NON_PERDE se la radice lo è". Informazione per il gestore, senza valore di prova |

Per la radice stessa: `pn`, `dn`, `espansioni`. Per `PERDE_INDIZIO` si aggiunge l'elenco delle foglie-indizio raggiungibili seguendo i testimoni nella tabella (best effort: le voci possono essere state sostituite).

### 2.7 Statistiche

Sezione 9. Si restituiscono in ogni esito, anche `IGNOTO`.

### 2.8 Eseguibile, file e configurazione

```
dama_solver risolvi --obiettivo <W|B> (--fen <FEN> | --grafo <file> --radice <id>)
             [--db kingsrow2 <cartella> | --db finta <file>] [--ablazione <k>]
             [--modo indizi|certo] [--certifica-perde]
             [--lemmi <file> --pacchetto-lemmi <cartella>]
             [--max-espansioni N] [--max-secondi S] [--max-secondi-totali S]
             [--max-espansioni-estrazione N] [--max-secondi-estrazione S]
             [--mib-tabella M] [--mib-archivio M] [--max-pendenti N] [--max-nodi-chiusura N]
             [--memoria-dichiarata M] [--max-attivazioni N] [--max-profondita N]
             [--epsilon <a>/<b>] [--valutazione immediata|differita] [--tca si|no]
             [--guardia L] [--espansioni-forzate Q] [--chiusura-finale si|no]
             [--certificati-figli] [--profondita-dati 1|2] [--formato testo|binario|auto]
             [--controlli-interni] --uscita <cartella>
```

Nella cartella d'uscita:

| File | Contenuto |
|---|---|
| `esito.txt` | `ESITO-RISOLUTORE 1`, `radice`, `obiettivo`, `modo`, `esito <...>`, `motivo <...>` (se `IGNOTO`), `certificato <file> sha256 <hex> record <n> uscite <u> formato <testo|binario>`, `autoverifica OK|FALLITA <dettaglio>`, `impronta <SHA-256 dei byte precedenti>` |
| `certificato.txt` o `.bin` | il certificato (6.7) |
| `figli.txt` | dati per figlio (2.6), una riga per nodo, `chiave valore` separati da spazi |
| `figli/<impronta>.txt|.bin` | certificati dei figli (6.9) |
| `statistiche.txt` | sezione 9 |
| `configurazione.txt` | 9.5 |
| `indizio.txt` | solo per `PERDE_INDIZIO`: foglie-indizio e variante principale |

Ogni file si scrive come `<nome>.tmp`, si sincronizza e si rinomina. Codici d'uscita: 0 esito certo (`NON_PERDE`, `PERDE`), 4 `PERDE_INDIZIO` o `IGNOTO`, 2 errore d'uso, 3 errore interno (compresa autoverifica fallita, 6.8).

Valori predefiniti della **configurazione di riferimento**: `modo indizi`, `epsilon 0/1`, `valutazione immediata`, `tca si`, `guardia 10^4`, `espansioni-forzate 64`, `chiusura-finale si`, `profondita-dati 1`, `formato auto` (testo fino a 10^6 record, poi binario). L e Q sono **parametri del laboratorio** (DESIGN, fase 5), da tarare su misure; i valori qui sono solo il punto di partenza (13, decisione 5). `max-profondita 100000`; `max-attivazioni` spento.

### Chiarimenti dopo la continuazione dei lavori

`docs/CONTINUAZIONE_DEI_LAVORI.md` permette di continuare un lavoro fermo alla fine del suo budget invece di ricominciarlo. Le frasi di 2.1, 2.4 e 2.8 qui sotto si precisano così; nessuna regola della ricerca (sezioni 3–6) cambia.

| # | Chiarimento | Ragione |
|---|---|---|
| L1 | 2.1: «l'eseguibile crea una sessione nuova per ogni lavoro» vale per `risolvi` e per la richiesta `lavoro` di `servizio`. Con la richiesta `sessione` un lavoro che esaurisce `max_espansioni` resta **sospeso** nel punto esatto del controllo del budget (nessuna uscita dalle attivazioni, nessuna estrazione); un processo figlio, generato in quel punto, esegue l'interruzione di 3.9 e scrive i file del lavoro. La richiesta `continua` alza il budget della stessa sessione: il lavoro prosegue da lì e dà gli stessi file del lavoro eseguito da capo con il budget più grande | Ogni tentativo ripartiva da zero: con budget raddoppiati circa metà del lavoro era rifatto (GESTORE_PER_IL_PILOTA §12, richiesta 1) |
| L2 | 2.4: oltre al punto di arresto, il budget in espansioni determina soltanto il budget dell'estrazione (10 %), che si ricalcola quando il lavoro continua. `mib_tabella` (con `--mib-tabella-max`) e le pagine grandi seguono `--espansioni-tabella` se data (budget per cui si dimensiona la tabella), altrimenti `max_espansioni` | Perché un lavoro continuato sia, espansione per espansione, il lavoro da capo, nulla della ricerca deve leggere il budget all'avvio |
| L3 | 2.8: riga nuova `espansioni_tabella N` in `configurazione.txt`, solo con l'opzione | I file vecchi restano uguali |
| L4 | 3.9: la sospensione non è un nuovo esito: il tentativo sospeso finisce `IGNOTO budget_espansioni` (o risolto dalla chiusura finale) come un lavoro con quel budget; la sessione sospesa non scrive nulla e non si fida di nulla | I file di un tentativo non dipendono dal fatto che la sessione resti o no |

---

## 3. La ricerca

### 3.1 Classificazione e terminali

Ogni posizione si classifica con `classifica(q)` (8.2), che restituisce `SENZA_MOSSE`, `FOGLIA(v, cert)` o `NON_FOGLIA(motivo)`. La classificazione è una funzione pura: si può ricalcolare quando si vuole (5.4). In ordine di precedenza:

| Caso | Stato iniziale nel grafo per G_X |
|---|---|
| `SENZA_MOSSE`, tratto X | terminale **confutato certo**, rango 0 (X al tratto senza mosse perde; regola, mai database: DESIGN 2.2, CERTIFICATI D3) |
| `SENZA_MOSSE`, tratto Y | terminale **dimostrato** |
| lemma utilizzabile (2.5) | terminale dimostrato o confutato certo, come in 2.5 |
| `FOGLIA(v, ·)` con `non_perde_X` | terminale **dimostrato** (record `foglia`) |
| `FOGLIA(v, sì)` con `perde_X` | terminale **confutato certo**, rango 0 (record `foglia`) |
| `FOGLIA(v, no)` con `perde_X` | modalità `indizi`: terminale **indizio**; modalità `certo`: nodo interno |
| `NON_FOGLIA(·)` | nodo interno (le posizioni fuori dominio non sono mai foglie: DESIGN 2.5, SCANSIONE 1.1) |

### 3.2 Stati che la ricerca attribuisce a un nodo

| Stato | (pn, dn) | Dove vive |
|---|---|---|
| `DIM(∞)` — dimostrato incondizionato | (0, INF) | archivio (6), terminali, lemmi |
| `DIM(j)` — dimostrato **condizionatamente** agli antenati di profondità ≥ j del percorso corrente | (0, INF) | percorso (ripetizione) o PEND (4.4) |
| `CONF(certo, r)` — confutato su basi valide, rango r | (INF, 0) | archivio, terminali, lemmi |
| `CONF(indizio)` — confutato usando almeno un terminale-indizio | (INF, 0) | tabella (stato `INDIZIO`) |
| `APERTO(p, q, md)` | (p, q) | tabella, o valori iniziali se il nodo non è in tabella |

Un `DIM(j)` con j finito non è mai scritto nella tabella né nell'archivio come dimostrato (4.5).

### 3.3 Aritmetica

- pn, dn e soglie sono interi senza segno a 64 bit. **INF** = 2^63 indica "infinito" (nodo risolto); **MAXF** = 2^62 è il massimo valore finito.
- Somma saturata: `a ⊕ b` = INF se a o b è INF, altrimenti min(a + b, MAXF). Una somma di valori finiti non diventa mai INF. Ogni saturazione incrementa il contatore `saturazioni` (9.1). [K10] p. 112 riporta il caso di numeri della radice oltre il valore usato come ∞ con interi a 32 bit; la separazione tra MAXF e INF a 64 bit lo evita **[S2]**.
- `x + 1` con x ≤ MAXF è esatto (≤ MAXF + 1 < INF). Le soglie possono valere da 0 a MAXF + 1, oppure INF.
- Differenze di soglia (`th − v + w` in 3.6): se th = INF il risultato è INF; altrimenti si calcola esattamente, ed è sempre ben definito perché si calcola solo quando v < th (condizione del ciclo di 3.7).
- 1+ε: ε = a/b razionale (`--epsilon a/b`), `⌈x·(1+ε)⌉` = ⌈x·(a+b)/b⌉ calcolato con interi a 128 bit e limitato a MAXF + 1. Predefinito ε = 0 **[S3]**; [PL07] §4.1 usa ε = 1/4 per df-pn.

### 3.4 Inizializzazione dei nodi nuovi

Un nodo interno mai visto (o la cui voce è stata sostituita) riceve (pn, dn) = **INIZ(c)**.

- **Base:** INIZ(c) = (1, 1) per ogni c ([S12] §3.2 e §7.1, p. 145; [PL07] §2.2: "we initialize the node's PN and DN the same way as we do it for a leaf").
- **Aggancio:** INIZ è una funzione sostituibile con firma `INIZ(c, contesto) → (p, q)`, dove il contesto contiene posizione, tratto, obiettivo, classificazione già calcolata, profondità e il padre. Vincolo: 1 ≤ p, q ≤ MAXF (0 e INF significano "risolto" e non si possono restituire). Candidati per la fase 5: mobilità ([S12] §7.1, p. 145: (1, bf) nei nodi OR, (bf, 1) nei nodi AND), valutazione con soglia (Winands–Schadd; l'inizializzazione di [S05] §4.1 con il materiale e le dame), costi sugli archi di df-pn+ ([Ka10], fig. 2, p. 97). L'aggancio non può cambiare la correttezza: 10.6 lo prova con un'inizializzazione casuale.
- La stessa INIZ si usa per la **reinizializzazione** di un nodo il cui risultato condizionale è scartato (3.8), per analogia con [KM04] p. 647 e [K05] §3.1.6 p. 47 (le voci di base si riportano a 1 quando la prova si sposta in una voce gemella) **[S4]**.

### 3.5 Lo stato di un figlio

```
funzione stato(c, dc) → Stato                      // dc = profondità che c avrebbe sul percorso
  se c è sul percorso a profondità j:   ritorna DIM(j)                      // ripetizione (4.1)
  se c è un lemma utilizzabile:         ritorna DIM(∞) | CONF(certo, −1)    // 2.5
  se c ∈ ARCH:                          ritorna DIM(∞) | CONF(certo, ARCH[c].rango)
  se c ∈ PEND:                          ritorna DIM(PEND[c].cond)            // 4.4
  se c ∈ TT:
      TERM_BUONO  → DIM(∞)      TERM_CATTIVO → CONF(certo, 0)      INDIZIO → CONF(indizio)
      APERTO      → APERTO(pn, dn, md)
  // posizione mai vista, o voce sostituita
  se valutazione immediata:
      cl := classifica(c)                                                    // 8.2
      se cl è terminale secondo 3.1: TT.inserisci(c, TERM_BUONO | TERM_CATTIVO | INDIZIO); ritorna lo stato
      (p, q) := INIZ(c); TT.inserisci(c, APERTO, p, q, md = dc); ritorna APERTO(p, q, dc)
  altrimenti (valutazione differita):
      (p, q) := INIZ(c); ritorna APERTO(p, q, dc)                            // nessun inserimento
```

L'ordine dei controlli è normativo: percorso, lemmi, archivio, PEND, tabella, nuovo. Un'implementazione può cambiarlo solo se dà sempre lo stesso risultato. `TT.inserisci` può fallire (secchio tutto bloccato, 5.3): allora lo stato si restituisce senza memorizzarlo.

**Valutazione immediata o differita [S5].** In modalità immediata ogni figlio nuovo si classifica quando il padre si espande ("immediate evaluation", [S12] §5.2, p. 141); in modalità differita si classifica quando `MID` lo visita per la prima volta ([S12] fig. 5, p. 139: `IsTerminal` all'ingresso di `MID`). Predefinita: immediata, perché un terminale scoperto subito dà pn = 0 o dn = 0 al padre senza visitarlo; costa una lettura del database per figlio (circa 3 µs, `egdb_raw/README.md`). La scelta è un'ipotesi del laboratorio.

### 3.6 Numeri, esito, scelta del figlio, soglie

Sia S lo stato corrente di ogni figlio di n. Per i figli risolti si usa (pn, dn) di 3.2.

**Numeri** ([K10] p. 109; [S12] fig. 5, p. 139):

| | pn(n) | dn(n) |
|---|---|---|
| nodo OR (X al tratto) | min_c pn(c) | ⊕_c dn(c) |
| nodo AND (Y al tratto) | ⊕_c pn(c) | min_c dn(c) |

**Esito di n**, calcolato dagli stati S:

| Nodo | Condizione | Esito | Record | cond / rango / tipo |
|---|---|---|---|---|
| OR | qualche figlio `DIM` | `DIM` | `scelta w` | w = figlio `DIM` con cond **massima** (∞ è massimo); a parità il primo nell'ordine di 3.11. cond(n) = cond(w) |
| OR | tutti i figli `CONF` | `CONF` | `tutte` | tipo certo se tutti certi, altrimenti indizio; se certo: rango = 1 + max rango dei figli |
| AND | qualche figlio `CONF` | `CONF` | `scelta w` | w = figlio `CONF` certo di rango minimo se esiste, altrimenti il primo `CONF` indizio; a parità l'ordine di 3.11. Tipo = tipo(w); se certo: rango = 1 + rango(w) |
| AND | tutti i figli `DIM` | `DIM` | `tutte` | cond(n) = **min** delle cond dei figli |
| — | altrimenti | `APERTO(pn, dn)` | — | — |

Un nodo OR senza figli non esiste qui (sarebbe `SENZA_MOSSE`, terminale). Il rango di un lemma PERDE vale −1, quindi un padre che lo usa ha rango 0 (le uscite non hanno rango, CERTIFICATI 2.3).

**Scelta del figlio** (solo tra i figli `APERTO`; se n è aperto ne esiste almeno uno): nodo OR: c1 = pn minimo, x2 = secondo pn minimo (INF se c1 è l'unico aperto); nodo AND: c1 = dn minimo, x2 = secondo dn minimo. Parità: ordine di 3.11.

**Soglie del figlio** ([K10] p. 109 e fig. 3, p. 111; [PL07] §2.2 per la derivazione, §3.2 per 1+ε; [S12] §7.3, pp. 146–147 per l'applicazione simmetrica alle soglie di confutazione):

| Nodo | th_p(c1) | th_d(c1) |
|---|---|---|
| OR | min(th_p, g(x2)) | th_d − dn(n) + dn(c1) |
| AND | th_p − pn(n) + pn(c1) | min(th_d, g(x2)) |

con g(x) = INF se x = INF, altrimenti max(x + 1, ⌈x·(1+ε)⌉). Con ε = 0 si ottiene la formula standard x + 1.

### 3.7 La ricorsione `MID`

```
funzione MID(n, d, th_p, th_d, inc) → Esito
  // Precondizione: n non è sul percorso, né in ARCH, PEND, lemmi; non è noto come terminale.
  ATTIVAZIONI.conta()                                        // max_attivazioni (2.4), se attivo
  se d > max_profondita: solleva INTERRUZIONE(profondita)
  e := TT.trova_o_crea(n, md = d, (pn, dn) = INIZ(n))
  se e non è classificata (valutazione differita, o voce sostituita dopo `stato`):
      cl := classifica(n); registra cl in e
      se cl è terminale (3.1): registra lo stato terminale in e; ritorna l'esito terminale, marcato «terminale»
  e.md := min(e.md, d)
  prima_volta := non e.espanso
  F := succ(n) nell'ordine di 3.11                          // un'espansione (9.1)
  e.espanso := vero
  PERCORSO.spingi(n, d);  s := PEND.prossima_marca();  TT.blocca(n)
  BUDGET.espansione()                                        // può sollevare INTERRUZIONE
  primo := vero;  T := ∅                                     // terminali visti in questa attivazione
  ripeti:
      S := [ stato(c, d + 1) per c in F ]                    // 3.5
      per ogni c con S[c] APERTO e c ∈ T: S[c] := T[c]       // terminali non memorizzabili
      se prima_volta: inc := falso; prima_volta := falso                 // [K10] fig. 3: "if (n is a leaf) inc_flag = false"
      se TCA e esiste c APERTO con md(c) ≤ e.md: inc := vero              // figlio "vecchio" non risolto, [K10] p. 109–110
      (p, q) := numeri(n, S)
      se TCA e c'è almeno un figlio APERTO e ognuno ha md(c) ≤ e.md:      // solo figli vecchi
          e.md := min{ md(c) : c APERTO }                                 // [K05] §4.2 p. 76; [K10] p. 111
      se TCA e primo e inc:
          th_p := max(th_p, p + 1);  th_d := max(th_d, q + 1)             // [K10] fig. 3 e p. 110
      se p ≥ th_p o q ≥ th_d: esci dal ciclo
      primo := falso
      (c1, x2) := scegli(n, S)
      (th_p1, th_d1) := soglie_figlio(n, th_p, th_d, p, q, c1, x2)        // 3.6
      GUARDIA.iterazione()                                                 // può sollevare STALLO (4.3)
      R1 := MID(c1, d + 1, th_p1, th_d1, inc)
      se R1 è marcato «terminale»: T[c1] := R1
  R := esito(n, S)                                           // 3.6, con (p, q) dell'ultima iterazione
  USCITA(n, d, s, R)                                         // 3.8
  ritorna R
```

- `inc` passa al figlio: [K10] p. 110 lo richiede ("thpn(c) and thdn(c) are also increased even if c has only unproven normal children").
- L'aumento delle soglie avviene solo alla prima iterazione di un'attivazione (`primo`), come nella fig. 3 di [K10].
- Se durante il ciclo si solleva `INTERRUZIONE` o `STALLO` (da `BUDGET`, `GUARDIA` o da un figlio), la funzione esegue `USCITA(n, d, s, APERTO(p, q))` con gli ultimi (p, q) calcolati (o `INIZ(n)` se non ce ne sono) e rilancia l'eccezione.
- La ricorsione ha profondità al più |R(p)| (la ripetizione impedisce di ripassare da un nodo del percorso), ma può essere profonda: l'implementazione deve usare una pila esplicita oppure un thread con pila dimensionata, e una `max_profondita` configurabile (predefinita 100 000) il cui superamento è un'`INTERRUZIONE(profondita)`: come ogni interruzione (3.9) dà, salvo chiusura finale risolutiva, l'esito `IGNOTO` con motivo `profondita` (13, decisione 7). Il limite si raggiunge davvero: 13 dei 720 lavori dell'insieme A (5 pezzi, modo `certo`) l'hanno superato.
- **Terminali a costo zero (`T`).** Un'attivazione che trova il figlio terminale per classificazione (valutazione differita, o voce sostituita) ritorna senza espandere, quindi senza consumare `max_espansioni`. Se la tabella non può memorizzare quel terminale (secchio pieno o bloccato), il padre ricalcolerebbe `APERTO(INIZ)` e riselezionerebbe lo stesso figlio senza fine. Il padre perciò ricorda, per il resto della propria attivazione, i terminali restituiti dai figli: è corretto perché i terminali di 3.1 sono funzioni pure della posizione, indipendenti dal percorso. Misura che ha motivato la regola: tabella da 4 voci, valutazione differita, 1 114 780 attivazioni per 5 004 espansioni in un solo lavoro; con la regola, 5 006 attivazioni (13, decisione 3). L'orologio si controlla anche ogni 1024 iterazioni del ciclo (2.4), e `max_attivazioni` è un tetto rigido facoltativo.

### 3.8 L'uscita da un'attivazione

```
procedura USCITA(n, d, s, R)
  PERCORSO.togli(n);  TT.sblocca(n);  e := voce di n
  caso R di
    DIM con cond c ≥ d (anche ∞):                                            // scarico, 4.4 lemma A
        K := { x ∈ PEND : x.cond ≥ d }  (tolti da PEND)
        ARCH.aggiungi_componente(K ∪ { (n, R.record) })                       // 6.2
        per ogni nodo della componente presente in TT: stato := DIM (copia)
        R.cond := ∞
    DIM con cond c < d:                                                      // 4.4 lemma B
        per ogni x ∈ PEND con x.marca ≥ s: x.cond := min(x.cond, c)
        PEND.aggiungi(n, R.record, cond = c)
        e.(pn, dn) := INIZ(n)                                                 // valore di ripiego (3.4)
    altrimenti:                                                              // 4.4 lemma C
        V := { x ∈ PEND : x.marca ≥ s };  PEND.togli(V)
        per ogni x ∈ V presente in TT: (pn, dn) := INIZ(x.nodo)
        CONF certo   → ARCH.aggiungi_PE(n, R.record, R.rango); e.stato := CONF (copia)
        CONF indizio → e.stato := INDIZIO
        APERTO(p, q) → e.(pn, dn) := (p, q)
  e.lavoro := e.lavoro ⊕ (espansioni fatte durante questa attivazione)
```

Per un nodo che esce `APERTO` si memorizzano i valori **calcolati prima** di togliere da PEND gli elementi scartati **[S6]**: sono quelli che hanno causato l'uscita (p ≥ th_p o q ≥ th_d), quindi il padre non lo riseleziona subito con le stesse soglie. Gli elementi scartati, invece, ripartono da INIZ.

### 3.9 Il ciclo esterno

```
funzione RICERCA(r)
  cl := classifica(r)
  se r è terminale secondo 3.1: ritorna l'esito corrispondente (certificato di un record)
  // un lemma sulla radice si ignora (2.5): la radice si cerca normalmente
  ripeti:
      prova:
          R := MID(r, 0, INF, INF, falso)
          // con soglie INF, MID(r) esce solo con r risolto (3.3): un R APERTO è un errore interno
          ritorna R
      in caso di STALLO:
          CHIUSURA(r)                                    // 4.3.2; percorso e PEND sono vuoti
          se r è risolto: ritorna il suo esito
          GUARDIA.azzera()
      in caso di INTERRUZIONE(motivo):
          se chiusura finale: CHIUSURA(r) con il budget di estrazione
          se r è risolto: ritorna il suo esito
          ritorna IGNOTO(motivo)
```

Per una radice dimostrata, d = 0 e cond ≥ 0: l'uscita della radice è sempre uno scarico (3.8), quindi alla fine ogni risultato `DIM` della radice è in archivio.

### 3.10 Due modalità della stessa ricerca

Le modalità `indizi` e `certo` cambiano solo la riga di 3.1 sulle foglie `perde_X` non certificate. Tutto il resto è identico. In modalità `certo` la funzione `stato` non restituisce mai `CONF(indizio)`.

### 3.11 Ordine e determinismo

- Istanza dama: i successori si ordinano per **chiave a 13 byte crescente** (CERTIFICATI 5.5.2), lo stesso ordine del controllore. `core::generate_successors` restituisce un ordine non specificato: il risolutore ordina.
- Istanza astratta: l'ordine della riga `nodo` del grafo (CERTIFICATI 5.2).
- Tutte le parità (3.6) si rompono con quest'ordine. La ricerca non usa numeri casuali. A parità di configurazione, di istanza e con il solo budget in espansioni, due esecuzioni producono gli stessi contatori (tranne i tempi) e lo stesso certificato.

---

## 4. Cicli

### 4.1 Semantica della ripetizione

Nel gioco studiato una partita infinita è patta (DESIGN 2.1), e la patta è favorevole a X per G_X. Quindi, quando la ricerca raggiunge un nodo già sul percorso corrente, il figlio si tratta come **dimostrato condizionatamente** a quell'antenato: `DIM(j)` con j la sua profondità (3.5). Non è mai trattato come confutato.

Giustificazione (argomento proprio). Il gioco su G_X è un gioco di sicurezza finito per X (stare fuori dalle posizioni "X al tratto senza mosse"). Questi giochi hanno strategie posizionali (CERTIFICATI 6.4: insieme NON_PERDE = massimo punto fisso, complemento = attrattore con ranghi). Nel **gioco del primo ciclo**, che si ferma alla prima ripetizione dando ragione a X, vince lo stesso giocatore: se p è nel massimo punto fisso, la strategia posizionale di X non arriva mai a "X senza mosse", e una partita che non finisce ripete una posizione entro |R(p)| mosse; se p è nell'attrattore, seguendo la strategia di Y il rango scende strettamente a ogni mossa, quindi nessuna posizione si ripete prima di "X senza mosse". Lo stesso vale con terminali dati da foglie del database. Quindi valutare una ripetizione come favorevole a X dà il valore vero; resta da garantire che questi risultati, che dipendono dal percorso, non vengano riusati fuori dal loro contesto (4.4).

Conseguenza, già in DESIGN 2.3: le **confutazioni** non usano mai ripetizioni e sono indipendenti dal percorso; solo le **dimostrazioni** possono essere condizionate. È lo scenario che [KM04] p. 644 chiama "first-player-loss", con i ruoli scambiati: lì la ripetizione è sfavorevole al giocatore che cerca la prova e solo le *confutazioni* possono essere sbagliate; qui la ripetizione è favorevole a X e solo le *prove* NON_PERDE possono esserlo. [KM04] p. 644 nota che in questo scenario basta "not storing any disproofs caused by repetitions"; la revisione (punto 3) mostra che non basta non memorizzare il nodo della ripetizione: bisogna non memorizzare nessun risultato che ne dipende. 4.4 fa esattamente questo.

La soluzione generale di [KM04] (voci gemelle con firma del percorso e simulazione di Kawano, pp. 646–647) non serve: in questo scenario a un solo verso basta la propagazione esplicita delle dipendenze, che inoltre produce componenti chiuse da archiviare (6.2), cioè quello che il certificato richiede **[S7]**.

### 4.2 Progresso: TCA

Il risolutore include **TCA** ([K10] pp. 110–111, fig. 3), come richiesto da DESIGN 2.3 e dalla revisione, punto 11.

- **Distanza minima** md(n) ([K05] §4.2, p. 75; [K10] p. 109): memorizzata nella voce di n. Vale la profondità alla prima scoperta (la profondità alla quale il nodo entra in tabella, 3.5) e si aggiorna a min(md, d) a ogni attivazione. Quando tutti i figli non risolti di n sono vecchi, md(n) diventa il minimo dei loro md ([K05] p. 76: "It is set to the minimum of the md fields of the currently unsolved old children"; [K10] p. 111). md(radice) = 0.
- **Figlio vecchio**: figlio c `APERTO` con md(c) ≤ md(n); normale se md(c) > md(n) ([K10] p. 109). Un figlio sul percorso non è mai "vecchio non risolto": è `DIM(j)` (4.1).
- **Aumento delle soglie**: alla prima iterazione di un'attivazione in cui `inc` è vero, th_p := max(th_p, pn(n) + 1) e th_d := max(th_d, dn(n) + 1); `inc` diventa vero quando n ha un figlio vecchio non risolto e si trasmette ai figli; vale falso alla prima espansione di un nodo ([K10] fig. 3).
- TCA calcola i numeri nel modo standard, senza ignorare i figli vecchi come faceva df-pn(r) ([K10] p. 110; [K05] §4.2).

Che cosa dà e che cosa non dà. [K10] p. 110 argomenta che TCA "continues the procedure of increasing thresholds until either expanding a leaf, or detecting a new cyclic path", e mostra sperimentalmente che risolve più problemi di df-pn(r) (p. 112, tabella 1); ma nelle conclusioni (p. 113) la completezza su grafi ciclici finiti resta una domanda aperta, come in [S12] §6.3, p. 145. Inoltre l'argomento di [K10] presuppone che un ciclo rilevato produca una (dis)prova memorizzata ([KM04]), mentre qui una prova condizionale può essere scartata (4.4, lemma C) e ritrovata più volte. Quindi **TCA è qui un meccanismo di efficienza**, non la garanzia. La garanzia è 4.3.

`--tca no` esiste solo per gli esperimenti del laboratorio; i test di correttezza e completezza si fanno con TCA attivo e spento.

### 4.3 Garanzia di progresso: guardia di stallo e chiusura esplicita

#### 4.3.1 Eventi di progresso e guardia

Un **evento di progresso** è uno dei seguenti:

- E1: una posizione viene espansa per la prima volta in questa sessione (la sua voce non aveva `espanso`);
- E2: un nuovo record entra nell'archivio (NON_PERDE o PERDE certo);
- E3: una posizione riceve per la prima volta lo stato `INDIZIO`.

La **guardia** conta le iterazioni del ciclo di `MID` (3.7) in tutte le attivazioni, dall'ultimo evento di progresso. Quando il conto supera `guardia` = L (predefinito 10^4; era 10^6 nella bozza 1, 13 decisione 5), solleva `STALLO`: tutte le attivazioni sul percorso escono come in 3.7 (PEND si svuota per il lemma C) e il ciclo esterno chiama `CHIUSURA` **[S8]**.

L e Q sono parametri del laboratorio (DESIGN, fase 5), da tarare su misure. Misura che ha motivato il predefinito 10^4: `B:WK1:B17`, obiettivo B, modo `certo`, senza database, TCA attivo: 947 prime espansioni, poi 1 038 058 riespansioni e 607 169 risultati condizionali scartati prima che la guardia con L = 10^6 scattasse; la chiusura ha poi risolto la radice. Con L = 10^3, 10^4, 10^5 lo stesso lavoro richiede 12 604, 32 955, 139 005 espansioni.

#### 4.3.2 La chiusura

```
procedura CHIUSURA(r)                              // percorso e PEND sono vuoti
  // grafo esplicito
  U := visita in ampiezza da r che attraversa solo nodi non risolti
       (non in ARCH, non lemmi, non terminali, non INDIZIO);
       per ogni u visitato con voce `espanso` si rigenerano i successori con core e si classificano quelli nuovi;
       i nodi visitati senza voce o senza `espanso` formano la frontiera Φ e non si attraversano.
       (Con `max_nodi_chiusura` raggiunto la visita si ferma: i nodi non visitati contano come frontiera.)
  buono(t)          := t terminale dimostrato (3.1) ∨ t ∈ ARCH come NON_PERDE ∨ lemma che dimostra
  cattivo_certo(t)  := t terminale confutato certo ∨ t ∈ ARCH come PERDE ∨ lemma PERDE per G_X
  cattivo(t)        := cattivo_certo(t) ∨ t ha stato INDIZIO ∨ (modo indizi ∧ t foglia perde_X non certificata)
  // NON_PERDE: massimo punto fisso
  Z := U \ Φ
  ripeti finché Z cambia: togli da Z ogni u con
      (tratto X e nessun successore in Z ∪ buono) oppure (tratto Y e qualche successore fuori da Z ∪ buono)
  archivia Z come una componente NON_PERDE (6.2); testimone di un nodo di X: primo successore in Z ∪ buono (ordine 3.11)
  // PERDE certo: minimo punto fisso con ranghi
  A := ∅;  ripeti finché A cresce: aggiungi ad A ogni u ∈ U \ Φ, u ∉ A, con
      (tratto X e ogni successore in A ∪ cattivo_certo) oppure (tratto Y e qualche successore in A ∪ cattivo_certo)
  archivia A come PERDE in ordine d'ingresso, con il rango-altezza di 6.5 (testimone: successore di rango minimo)
  // indizi
  lo stesso minimo punto fisso con `cattivo` al posto di `cattivo_certo`: i nodi nuovi ricevono stato INDIZIO in TT
  se nessun nodo è stato risolto e r non è risolto:
      espandi i primi Q nodi di Φ nell'ordine della visita (Q = `espansioni_forzate`, almeno 1):
          generazione dei successori (conta come espansione), classificazione, voci TT, `espanso` := vero
      se Φ è vuota: errore interno (impossibile per il lemma di dualità sotto)
```

Correttezza: Z soddisfa le condizioni locali di DESIGN 2.2 con "coperto" = Z ∪ buono, quindi Z ∪ ARCH è chiuso; A è costruito per induzione sull'ordine d'ingresso, quindi i ranghi-altezza decrescono strettamente. Nessun nodo di frontiera è trattato come buono o come cattivo: la chiusura è conservativa in entrambi i versi. Nessuna informazione di percorso entra nel calcolo.

**Lemma di dualità.** Se ogni nodo di U è espanso (Φ = ∅), ogni nodo di U sta in Z oppure nel minimo punto fisso calcolato con `cattivo`. È CERTIFICATI 6.4 sul grafo U, i cui successori esterni sono tutti risolti o terminali e quindi buoni o cattivi. In particolare r viene risolto.

#### 4.3.3 Chiusura finale

Con `chiusura-finale si`, quando la ricerca si interrompe per budget (3.9) si esegue una `CHIUSURA` entro il budget di estrazione: può risolvere la radice con le componenti cicliche già esplorate e non ancora scaricate.

#### 4.3.4 Teorema di terminazione e completezza (con memoria illimitata)

**Ipotesi.** Il grafo raggiungibile R(p) è finito (vero per la dama: SCANSIONE 1.2, lemma 1, e numero finito di posizioni per materiale); la tabella non sostituisce mai voci (capacità ≥ |R(p)|); archivio e PEND senza limite; `max_nodi_chiusura` illimitato; L e Q finiti; nessun budget.

**Enunciato.** `RICERCA(p)` termina con la radice risolta: esito `NON_PERDE`, `PERDE` o `PERDE_INDIZIO`.

**Dimostrazione.**
1. Senza sostituzioni, E1, E2, E3 accadono al più una volta per posizione: al più 3|R(p)| eventi.
2. Fra due eventi consecutivi ci sono al più L iterazioni di `MID` prima di uno `STALLO`. Un'attivazione fa lavoro finito prima del suo ciclo e a ogni iterazione (al più |succ| ricerche e una chiamata); la profondità è al più |R(p)|.
3. Ogni `CHIUSURA` produce almeno un evento se r non è risolto. Sia U come in 4.3.2. Se Φ ≠ ∅, l'espansione forzata produce E1. Se Φ = ∅, per il lemma di dualità r è risolto dalla chiusura, quindi è prodotto E2 o E3.
4. Quindi il numero totale di iterazioni è al più (3|R(p)| + 1)(L + 1), più il lavoro finito delle chiusure. L'algoritmo termina; poiché il ciclo esterno termina solo con la radice risolta o per budget, e il budget è infinito, termina con la radice risolta. ∎

**Con memoria limitata (il caso reale).** Garantito: (a) **correttezza** sempre (4.4, 6, autoverifica, verificatore); (b) **terminazione** sempre, perché il budget è obbligatorio (2.4); (c) l'archivio non perde nulla durante il lavoro (6.3), quindi ogni componente scaricata o chiusa resta acquisita. Non garantito: la completezza. Una voce `espanso` sostituita può essere riespansa e produrre di nuovo E1, quindi il conteggio del punto 1 non vale più; lo spreco per ricostruzione descritto da [PL07] §3.1 può ripetersi senza fine. La revisione (punto 11) e DESIGN 2.3 chiedono di non estendere il teorema a memoria limitata, sostituzioni e aritmetica saturata: lo si misura con i test di 10.6 e con il contatore `stalli`.

Saturazione: con valori saturati a MAXF l'ordine dei figli può diventare arbitrario, ma il teorema non usa i valori dei numeri, solo gli eventi; resta valido.

### 4.4 Risultati condizionali: struttura e regole

#### 4.4.1 Struttura dati

- **Percorso** Π = (π_0, …, π_D): pila di attivazioni, con una tabella hash posizione → profondità per riconoscere le ripetizioni. Ogni attivazione registra la **marca** s di PEND al suo ingresso.
- **PEND**: sequenza di elementi (nodo, record, cond, marca) con marche crescenti nell'ordine d'inserimento, più una tabella hash nodo → elemento. `record` è `scelta w` o `tutte` (3.6). `cond` è una profondità del percorso corrente (intero) e indica: "questo nodo è NON_PERDE purché lo siano i nodi del percorso di profondità ≥ cond". Gli elementi incondizionati non stanno mai in PEND.
- Si sceglie di rappresentare le ipotesi con **una sola profondità minima per elemento** più la **marca di creazione** **[S9]**. La sola profondità minima non basta (perde l'informazione "dipende anche da un antenato più profondo": 4.6, caso 5); la marca recupera l'informazione che serve, perché un elemento può dipendere da π_e solo se è stato creato durante l'attivazione di π_e. Un insieme esplicito di antenati aperti per elemento sarebbe più preciso (scarterebbe meno), ma più costoso; è un candidato del laboratorio.

#### 4.4.2 Regole di propagazione

1. **Ripetizione.** Un figlio c sul percorso a profondità j vale `DIM(j)`.
2. **Riuso.** Un figlio c in PEND vale `DIM(PEND[c].cond)`: chi lo usa eredita la sua condizione.
3. **Nodo OR dimostrato:** cond = cond del testimone, scelto con cond massima (3.6). **Nodo AND dimostrato:** cond = minimo delle cond dei figli.
4. **Uscita** dell'attivazione di π_d (3.8):
   - dimostrato con cond ≥ d: **scarico**. Gli elementi di PEND con cond ≥ d e π_d formano una componente chiusa che entra nell'archivio come NON_PERDE incondizionata;
   - dimostrato con cond c < d: **abbassamento**. Ogni elemento creato durante l'attivazione (marca ≥ s) riceve cond := min(cond, c); π_d entra in PEND con cond c;
   - non dimostrato (confutato, aperto, interrotto): **troncamento**. Ogni elemento con marca ≥ s esce da PEND ed è scartato; le loro voci in tabella tornano a INIZ.

Gli elementi con marca < s hanno sempre cond ≤ d − 1 (invariante (b) sotto), quindi le operazioni di 3.8 toccano solo la coda di PEND dalla marca s in poi.

#### 4.4.3 Invariante e dimostrazione

Per ogni k, sia Cop_k = ARCH ∪ TB ∪ LEM ∪ { x.nodo : x ∈ PEND, x.cond ≥ k } ∪ { π_j : j ≥ k }, dove TB sono i terminali dimostrati di 3.1 e LEM i lemmi che dimostrano. Un record NON_PERDE è **localmente valido rispetto a un insieme C** se: `scelta w` su un nodo di X con w ∈ succ e w ∈ C; `tutte` su un nodo di Y con succ ⊆ C.

**Invariante.** In ogni momento in cui nessuna attivazione è a metà di un'uscita:
- (a) per ogni k ≤ D, ogni x ∈ PEND con x.cond ≥ k ha record localmente valido rispetto a Cop_k;
- (b) ogni x ∈ PEND ha x.cond ≤ D; in particolare, per ogni attivazione π_d sul percorso, ogni elemento creato prima dell'ingresso di π_d ha cond ≤ d − 1;
- (c) l'insieme dei record NON_PERDE dell'archivio è chiuso: ogni record è localmente valido rispetto ad ARCH ∪ TB ∪ LEM.

All'inizio PEND e ARCH sono vuoti. Gli stati letti da `stato` nell'ultima iterazione di un'attivazione sono stati calcolati con il percorso uguale a π_0..π_d, e fra quel calcolo e l'uscita non avviene nessun'altra uscita.

**Lemma A (scarico).** All'uscita di π_d dimostrato con cond ≥ d, sia K = { x : cond ≥ d } ∪ {π_d}. Allora K ∪ ARCH ∪ TB ∪ LEM è chiuso nel senso di DESIGN 2.2, e ogni nodo di K è NON_PERDE.
*Dim.* Il percorso è π_0..π_d, quindi Cop_d = ARCH ∪ TB ∪ LEM ∪ K. Il record di π_d è valido rispetto a Cop_d: i figli usati sono `DIM(∞)` (in ARCH, TB, LEM), elementi di PEND con cond ≥ cond(π_d) ≥ d, oppure ripetizioni π_j con j ≥ d, cioè π_d stesso. Gli elementi con cond ≥ d sono validi rispetto a Cop_d per (a). Dopo lo spostamento in ARCH, (c) vale; (a) vale per k ≤ d − 1 perché Cop_k contiene ancora tutto quello che conteneva (π_d ora è in ARCH). ∎

**Lemma B (abbassamento).** All'uscita di π_d dimostrato con cond c < d, dopo le operazioni di 3.8, (a) e (b) valgono con il percorso π_0..π_{d−1}.
*Dim.* (b): c < d e i minimi non crescono. (a) per π_d (cond c) e k ≤ c: i figli usati sono in ARCH/TB/LEM, oppure elementi di PEND con cond j ≥ c (dopo l'abbassamento hanno cond ≥ min(j, c) = c ≥ k se creati durante l'attivazione, cond j ≥ k altrimenti), oppure π_j con j ≥ c: se j ≤ d − 1 è ancora sul percorso, se j = d è π_d stesso, ora in PEND con cond c ≥ k. Per un elemento x creato durante l'attivazione, con nuova cond c' = min(cond_vecchia, c), e k ≤ c': prima dell'uscita x era valido rispetto a Cop_k (perché k ≤ cond_vecchia); dopo, Cop_k contiene ancora tutto: π_d è in PEND con cond c ≥ k, gli elementi creati durante l'attivazione hanno cond ≥ k, gli altri non cambiano, π_0..π_{d−1} restano sul percorso. Gli elementi creati prima dell'attivazione non citano π_d né elementi più recenti. ∎

**Lemma C (troncamento).** All'uscita di π_d non dimostrato, dopo aver tolto gli elementi con marca ≥ s, (a) e (b) valgono con il percorso π_0..π_{d−1}.
*Dim.* Un elemento può citare π_d (come ripetizione) o un elemento creato dopo s solo se è stato creato durante l'attivazione di π_d, cioè con marca ≥ s: questi sono tutti tolti. Gli elementi rimasti sono stati creati quando π_d non era sul percorso e citano solo nodi rimasti; per (b) hanno cond ≤ d − 1. ∎

Il **riuso** (regola 2) è coerente con (a): chi usa x eredita cond(x), quindi il suo record è valido rispetto a Cop_k per ogni k ≤ cond(x).

**Teorema.** L'archivio NON_PERDE è sempre un insieme chiuso (con TB e LEM); ogni suo nodo soddisfa G_X sotto le premesse dei lemmi e delle foglie usate (CERTIFICATI 3.4). Nessun risultato con cond finita entra nell'archivio o nella tabella come dimostrato. ∎

Le confutazioni certe entrano nell'archivio appena trovate: i figli usati sono terminali confutati certi, lemmi PERDE per G_X o record PERDE già in archivio, con rango minore; nessuna dipende da PEND, dal percorso o da indizi.

#### 4.4.4 Che cosa succede quando un'ipotesi fallisce

Se l'antenato π_e su cui poggiano alcuni elementi esce non dimostrato (confutato, oppure aperto per soglie, budget o stallo), tutti gli elementi creati durante la sua attivazione sono scartati (lemma C), anche quelli che forse non dipendevano da π_e: è una perdita di lavoro, non di correttezza. Le loro voci in tabella tornano a INIZ (3.4). Il contatore `condizionali_scartati` (9.1) misura quanto lavoro si perde così; [S05] §4.3 descrive la stessa scelta nel gestore di Chinook ("not saving any value in the proof tree that is unsafely influenced by a draw-by-repetition score"), che costa tempo ma non correttezza.

### 4.5 Che cosa può entrare nella tabella e nell'archivio come risolto

| Risultato | Archivio | Tabella | Certificati |
|---|---|---|---|
| NON_PERDE incondizionato (scarico, chiusura) | sì | copia `DIM` (sostituibile) | sì |
| PERDE certo | sì, con rango | copia `CONF` (sostituibile) | sì |
| `DIM(j)` condizionale | **mai** | **mai** come `DIM`; la voce resta `APERTO` con INIZ | mai |
| `CONF(indizio)` | **mai** | stato `INDIZIO`, distinto da `CONF` | **mai** |
| Terminali | no (si ricalcolano, 6.1) | `TERM_BUONO`/`TERM_CATTIVO` | come `foglia` o `tutte` (6.4–6.5) |

### 4.6 Il controesempio della revisione, passo per passo

Grafo (revisione, punto 3), obiettivo G_X. Nel testo i nodi si chiamano A, B, T; nel file di prova (CERTIFICATI 5.2: id minuscoli, tratti `W`/`B`), con X = W:

```
GRAFO 1
nodo a B -> b t        # A: tocca a Y (Nero), che può andare in B o in T
nodo b W -> a          # B: tocca a X (Bianco), unica mossa verso A
nodo t W ->            # T: tocca a X, senza mosse: sconfitta di X
fine
```

Valori veri (oracolo, CERTIFICATI 6.3): T confutato (rango 0), A confutato (Y gioca T), B confutato (unica mossa verso A). Il rischio è memorizzare B come dimostrato dopo A → B → A.

**Caso 1: radice A, valutazione differita, ordine (B, T).**

| Passo | Azione | Percorso | PEND | Archivio |
|---|---|---|---|---|
| 1 | `MID(A, 0, INF, INF)`, marca s_A = 0. Figli: B e T nuovi, `APERTO(1,1)`. AND: pn = 2, dn = 1. Si sceglie B (dn minimo, primo nell'ordine); soglie th_p = INF, th_d = min(INF, 1 + 1) = 2 | A@0 | — | — |
| 2 | `MID(B, 1, INF, 2)`, s_B = 0. Unico figlio A: sul percorso a profondità 0 → `DIM(0)`. OR: pn = 0, esce. Esito `DIM`, testimone A, cond 0 < 1: **abbassamento** (nessun elemento con marca ≥ 0), B entra in PEND con cond 0. In tabella B resta `APERTO` con INIZ = (1,1) | A@0 | (B, scelta A, cond 0, marca 0) | — |
| 3 | A ricalcola: B → `DIM(0)` (da PEND), T → `APERTO(1,1)`. pn = 0 ⊕ 1 = 1, dn = min(INF, 1) = 1. Continua; sceglie T | A@0 | idem | — |
| 4 | `MID(T, 1, …)`: classificazione differita, `SENZA_MOSSE` con X al tratto → terminale confutato certo, rango 0, `TERM_CATTIVO` in tabella | A@0 | idem | — |
| 5 | A: un figlio `CONF(certo, 0)` → A confutato certo, testimone T, rango 1. Uscita non dimostrata: **troncamento** degli elementi con marca ≥ s_A = 0 → **B è scartato** (`condizionali_scartati` = 1). A entra in archivio come PERDE | — | — | A: PERDE, scelta T, rango 1 |

Esito `PERDE`. Certificato:

```
CERTIFICATO 1
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
scelta a t rango 1
tutte t rango 0
fine
```

B non è mai stato scritto come dimostrato né in tabella né in archivio.

6. **Seconda domanda nella stessa sessione, radice B.** `MID(B, 0)`: unico figlio A, in archivio come `CONF(certo, 1)` → B confutato certo, rango 2. Certificato: `tutte B rango 2`, `scelta A T rango 1`, `tutte T rango 0`. È proprio il riuso da un altro percorso che la revisione temeva: dà il valore giusto perché il risultato condizionale di B non è sopravvissuto.

**Caso 2: radice A, valutazione immediata.** All'espansione di A, T si classifica subito come terminale confutato: dn(A) = 0 alla prima iterazione, A confutato senza visitare B.

**Caso 3: radice B.** `MID(B, 0)` → figlio A nuovo → `MID(A, 1)`: figli B (sul percorso a profondità 0 → `DIM(0)`) e T (terminale confutato) → A confutato certo, rango 1, troncamento (PEND vuoto), A in archivio. B: unico figlio confutato → B confutato, rango 2.

**Caso 4: variante senza uscita** (T sostituito da T' con Y al tratto e senza mosse, quindi terminale dimostrato). Da A: B → `DIM(0)` come al passo 2; T' → `DIM(∞)`. A è un nodo AND con tutti i figli dimostrati: cond = min(0, ∞) = 0 ≥ d(A) = 0 → **scarico**: la componente {B (cond 0 ≥ 0), A} entra in archivio. Certificato NON_PERDE: `tutte A`, `scelta B A`, `tutte T'`. È l'insieme chiuso {A, B, T'} di DESIGN 2.2.

**Caso 5: trappola per chi usa solo la profondità minima.** Grafo:

```
GRAFO 1
nodo a W -> b m        # X = W al tratto
nodo b B -> m t
nodo m B -> a b
nodo t W ->
fine
```

Valori veri: t, b (Y gioca t), m (Y gioca b), a (entrambi i figli persi): tutti PERDE.

*Quando si presenta l'ordine della trappola* (corretto dopo l'implementazione, 13 decisione 1). Con INIZ = (1, 1) il primo ingresso in b esce subito: a gli dà th_p = g(pn(m)) = 2 e b, nodo AND con due figli aperti, ha pn = 2 ≥ 2. Lo stesso vale con qualunque INIZ al **primo** ingresso in b, perché pn(b) = pn(m) + pn(t) > pn(m) = th_p − 1. L'ordine a → b → m si presenta quindi solo a un ingresso successivo in b, con soglie più alte. Esempio riprodotto dal risolutore di base con valutazione differita e INIZ casuale (`--test-iniz-casuale 1`): a@0 → m@1 → b@2 (b esce aperto per soglia), m@1 esce aperto; poi a@0 → b@1 (soglie aumentate da TCA, inc = vero) → m@2, cioè l'ordine descritto sotto. Il test obbligatorio C3 cerca l'ordine provando semi di INIZ casuale.

Esecuzione nell'ordine della trappola, con m prima di t nella riga di b: a@0 → b@1 → m@2. I figli di m sono a (`DIM(0)`) e b (`DIM(1)`), entrambi sul percorso: m è dimostrato con cond = min(0, 1) = 0 < 2 e entra in PEND con marca ≥ s_b. b poi trova t confutato: b confutato, **troncamento** dalla marca s_b → m scartato. In a, m non è più in PEND: si visita di nuovo, i suoi figli sono a (`DIM(0)`) e b (`CONF` in archivio) → m confutato; a confutato. Un'implementazione che conservasse m perché "dipende solo dalla profondità 0 < 1" troverebbe in a il figlio m come `DIM(0)`, scaricherebbe {a, m} come NON_PERDE e scriverebbe un certificato che `dama_verify` rifiuta con `E_RISPOSTA_MANCANTE` (il successore b di m non è coperto). Questo grafo è un test obbligatorio (10.4).

**Caso 6: perché serve l'abbassamento** (aggiunto dopo l'implementazione, 13 decisione 1). Grafo del test C4 (`solver/tests/test_grafi.py`), X = W:

```
GRAFO 1
nodo r0 W -> r s
nodo r B -> p u
nodo p W -> q w
nodo q B -> x r
nodo x B -> q w
nodo w B ->
nodo u W -> u2
nodo u2 B -> u3
nodo u3 W ->
nodo s B -> x
fine
```

Valori veri: tutti i nodi tranne w e p sono PERDE (u perde per X, quindi r, q, x, s, r0). Meccanismo: dentro il sottoalbero di q (condizionato a r, profondità più bassa) x viene dimostrato condizionatamente a q; nel frattempo il fratello w di q diventa dimostrato, p esce dimostrato con testimone w e cond ∞ e **scarica** gli elementi con cond ≥ d(p). Senza abbassamento x conserva la cond di q (più alta di quella di q stesso) ed entra in archivio senza q; poi r esce non dimostrato e q è scartato; s usa x dall'archivio e r0 risulta NON_PERDE con un certificato in cui il successore q di x non è coperto (`E_RISPOSTA_MANCANTE`). Con abbassamento x riceve la cond di q, resta in PEND e viene scartato con q. L'ordine dipende dai numeri: con valutazione differita il risolutore di base lo riproduce con `--test-iniz-casuale 14`; il test C4 prova 600 semi e richiede almeno un rifiuto. Su 900 grafi casuali la mutazione senza abbassamento non ha mai prodotto un certificato sbagliato: il caso richiede questa struttura.

### 4.7 L'asimmetria delle etichette del database

DESIGN 2.3: un'etichetta "sconfitta" del database non è una sconfitta certificata. Nei tipi:

- la classificazione distingue `FOGLIA(v, sì)` da `FOGLIA(v, no)` (8.2); per Kingsrow è sempre `no`;
- lo stato `CONF` porta il tipo `certo` o `indizio`; la propagazione è quella di 3.6: un nodo OR è confutato certo solo se tutti i figli lo sono; un nodo AND lo è se ha un figlio confutato certo, preferito come testimone a un indizio;
- l'archivio accetta solo `CONF` certi (`ARCH.aggiungi_PE` rifiuta un record il cui testimone o i cui figli non siano confutati certi: è un errore interno, non una scelta);
- l'estrazione PERDE (6.5) percorre solo l'archivio, e l'autoverifica (6.8) rifiuta un record `foglia` PERDE la cui foglia non sia certificata;
- `PERDE_INDIZIO` non ha certificato; il file `indizio.txt` non ha la forma di un certificato e non va mai messo in un pacchetto;
- un nodo `DIM` non è mai confutato in seguito, e un indizio non entra mai in una prova NON_PERDE (le prove usano solo figli dimostrati).

---

## 5. Tabella di trasposizione

### 5.1 Chiave

La **posizione intera**, mai un hash troncato (DESIGN 4.3): maschera dei bianchi, maschera dei neri, maschera delle dame (3 × 32 bit), tratto (1 bit), più 1 bit di obiettivo riservato per la canonizzazione futura (sezione 7; nel risolutore di base vale sempre X). Nell'istanza astratta la chiave è l'indice del nodo nel grafo. L'hash serve solo a scegliere il secchio; il confronto è sull'intera chiave.

### 5.2 Voce (40 byte) [S10]

| Campo | Byte | Contenuto |
|---|---|---|
| chiave | 13 | bianchi, neri, dame (u32 ciascuno), tratto e obiettivo in un byte |
| stato | 1 | `APERTO`, `TERM_BUONO`, `TERM_CATTIVO`, `INDIZIO`, `DIM` (copia d'archivio), `CONF` (copia d'archivio); bit `espanso`, `bloccata`, `classificata` |
| md | 2 | distanza minima, saturata a 65 535 (oltre, il confronto di 4.2 usa 65 535: è conservativo per TCA, che è solo efficienza) |
| pn | 8 | |
| dn | 8 | |
| lavoro | 4 | espansioni nel sottoalbero (somma delle attivazioni), saturato: misura di sostituzione |
| riservato | 4 | |

### 5.3 Secchi e sostituzione (riferimento)

- Secchi di 4 voci contigue; indice del secchio = hash della chiave modulo il numero di secchi. È lo schema a più sonde usato dal risolutore di Hex di Pawlewicz, che sostituisce la voce con il sottoalbero più piccolo fra quattro ([S12] §5.1, p. 140) **[S11]**.
- Inserimento: voce libera se c'è; altrimenti si sostituisce, fra le voci non bloccate, nell'ordine di preferenza: (1) copie `DIM`/`CONF` (l'archivio le conserva), (2) `TERM_BUONO`/`TERM_CATTIVO`/`INDIZIO` (ricalcolabili), (3) `APERTO` con `lavoro` minimo; a parità la prima del secchio.
- Le voci **bloccate** (nodi sul percorso) non si sostituiscono mai. Se tutte e quattro sono bloccate, l'inserimento fallisce, si conta (`inserimenti_falliti`) e il valore si usa senza memorizzarlo.
- [S12] §5.1 cita anche SmallTreeGC ([K05] §2.1.11, p. 26) come alternativa: è un candidato del laboratorio.

### 5.4 Che cosa non si perde mai e che cosa si può sovrascrivere

| Mai perso durante il lavoro | Sovrascrivibile |
|---|---|
| archivio (sezione 6) | tutte le voci della tabella non bloccate |
| PEND (finché i suoi elementi non sono scaricati o scartati dalle regole di 4.4) | |
| voci dei nodi sul percorso (bloccate) | |
| lemmi caricati | |

La correttezza non dipende mai dalla tabella: ogni informazione certa sta in archivio, PEND o lemmi; ogni valore di tabella è una stima o una copia ricalcolabile. Una voce persa costa solo lavoro (riespansione, riclassificazione).

### 5.5 Dimensionamento

Numero di secchi = ⌊`mib_tabella` · 2^20 / 160⌋, allocati all'avvio. La tabella non cresce. Nessuna allocazione durante la ricerca oltre a quelle di archivio e PEND, che sono controllate dai loro limiti.

---

## 6. Archivio dei testimoni e certificati

Risponde alla revisione, punto 9 e DESIGN 4.5: le sottoprove e le componenti cicliche chiuse si registrano man mano in un archivio separato dalla tabella; la ricostruzione a fine ricerca non è il meccanismo di base. [K05] §3.2.2, pp. 50–53, mostra che con sostituzioni dei nodi risolti il valore resta giusto ma l'albero di prova ricostruito può essere sbagliato (fig. 3.2) e propone una ricostruzione con nuova ricerca dalla radice; qui la ricostruzione è solo un recupero (6.6).

### 6.1 Record

Tabella hash chiave → record:

| Campo | Contenuto |
|---|---|
| chiave | 13 byte |
| tipo | `NP` (NON_PERDE incondizionato) o `PE` (PERDE certo) |
| genere | `scelta` o `tutte` |
| testimone | chiave del successore scelto (solo `scelta`) |
| rango | u32, solo `PE` (6.5) |
| componente | identificativo della componente o dell'evento che l'ha prodotto (scarico, chiusura, confutazione singola, ricerca supplementare) |

Non si archiviano terminali (`SENZA_MOSSE`, foglie valide) né lemmi: si ricalcolano con `classifica` durante l'estrazione, che è deterministica e indipendente dal percorso. Ogni componente registra la propria dimensione (statistiche).

### 6.2 Quando si scrive

- **Scarico** (3.8, lemma A): una componente NON_PERDE di uno o più record, inserita in blocco. In un'implementazione con `--controlli-interni`, dopo ogni inserimento si ricontrolla la validità locale di ogni record nuovo rispetto ad archivio ∪ TB ∪ LEM (10.6).
- **Confutazione certa** (3.8): un record PE, con figli già in archivio, terminali o lemmi.
- **Chiusura** (4.3.2): una componente NON_PERDE e record PE in ordine d'ingresso.
- **Ricerca supplementare** dell'estrazione (6.6).

Un nodo già presente non si reinserisce.

### 6.3 Politica di eliminazione

Esplicita, come richiede DESIGN 4.5: **nessuna eliminazione durante un lavoro** (solo aggiunte) **[S12]**. Se l'archivio supera `mib_archivio`, la ricerca si interrompe con `IGNOTO(archivio_pieno)`; non si scarta mai un record in silenzio. A fine lavoro l'archivio si scarta dopo l'estrazione; con `--salva-archivio` si scrive in un file per diagnosi. Politiche di compattazione (per esempio tenere solo i record raggiungibili dai testimoni della radice) sono un candidato della fase 5: dovranno passare i test di 6.6 con record mancanti iniettati.

### 6.4 Estrazione NON_PERDE

```
procedura ESTRAI_NP(r)
  coda := [r]; emessi := ∅
  finché la coda non è vuota:
    q := primo della coda; se q ∈ emessi: continua; emessi += q
    se q è un lemma che dimostra: emetti `uscita q <rif del lemma>`; continua
    cl := classifica(q)
    se cl = SENZA_MOSSE:
        se tratto(q) = Y: emetti `tutte q`; altrimenti: ERRORE INTERNO (X senza mosse in una prova)
        continua
    se cl = FOGLIA(v, ·) e non_perde_X(v): emetti `foglia q`; continua
    se q ∈ ARCH come NP:
        `scelta w`: emetti `scelta q w`; accoda w
        `tutte`:    emetti `tutte q`; accoda ogni s ∈ succ(q) (rigenerati con core)
        continua
    MANCANTE(q)                                                   // 6.6
```

Ordine dei record nel testo: ordine di emissione (radice per prima). Nel binario: ordinamento per chiave (CERTIFICATI 5.5.4). Un nodo che è terminale si emette come terminale anche se l'archivio lo contiene (certificato più piccolo).

### 6.5 Estrazione PERDE con ranghi ricalcolati

```
procedura ESTRAI_PE(r)
  1. Raccolta, in ampiezza da r, analoga a 6.4:
       lemma PERDE per G_X              → `uscita`
       SENZA_MOSSE con tratto X          → `tutte q`, terminale
       SENZA_MOSSE con tratto Y          → ERRORE INTERNO
       FOGLIA(v, sì) con perde_X(v)      → `foglia q`, terminale
       q ∈ ARCH come PE, `scelta w`      → nodo di Y; si accoda w
       q ∈ ARCH come PE, `tutte`         → nodo di X; si accodano tutti i successori
       altrimenti                        → MANCANTE(q) (6.6)
  2. Ranghi: si calcola l'altezza h sul grafo raccolto con una visita in profondità:
       h(terminale) = 0;  uscita: non è un record, contributo −1;
       nodo di X: h = 1 + max(−1, h dei successori che sono record);
       nodo di Y: h = 1 + h'(testimone), con h'(uscita) = −1.
     Se la visita trova un ciclo: estrazione fallita in questa forma → RICOSTRUZIONE_PE (6.6).
  3. Si emettono i record con `rango h`. Il rango d'archivio deve essere ≥ h (controllo interno, solo diagnostico).
```

Ricalcolare i ranghi rende l'estrazione indipendente dall'ordine in cui i record sono entrati in archivio e dalle ricerche supplementari. Con l'archivio a sole aggiunte un ciclo è impossibile (ogni record PE cita solo record più vecchi); può comparire solo dopo una ricerca supplementare (6.6). I ranghi stanno in 32 bit (CERTIFICATI D13): un'altezza oltre 2^32 − 1 è un errore interno.

### 6.6 Pezzi mancanti

Con l'archivio a sole aggiunte un pezzo non può mancare se il codice è corretto: ogni record NP cita solo nodi archiviati con lui o prima, terminali o lemmi (lemma A); ogni record PE cita solo nodi archiviati prima. Un pezzo mancante è quindi un'anomalia (contatore `pezzi_mancanti`, che nei test deve essere 0) oppure la conseguenza di una futura politica di compattazione. Il recupero deve comunque esistere ed essere provato con mancanze iniettate (10.7):

- **MANCANTE(q) in NON_PERDE.** Ricerca supplementare: `RICERCA(q)` (3.9) nella stessa sessione, con percorso e PEND vuoti, con il budget di estrazione residuo diviso in parti uguali per i pezzi mancanti ancora possibili, al più `max_ricerche_supplementari` (predefinito 1000). Se l'esito è `NON_PERDE`, q è in archivio (la radice di una ricerca scarica sempre, 3.9): si rimette q in coda. Se è un altro esito, l'estrazione fallisce. È corretto anche se la nuova prova di q usa nodi archiviati che citano q: la validità di un insieme chiuso è locale, e alla fine ogni record emesso ha i suoi successori necessari presenti; lo controlla l'autoverifica.
- **MANCANTE(q) in PERDE.** Prima, ricerca supplementare come sopra; poi, se il passo 2 di 6.5 trova un ciclo (la nuova confutazione di q passa per un record che dipendeva dal vecchio q), **RICOSTRUZIONE_PE**: nuova `RICERCA(r)` nella stessa sessione con un archivio PE vuoto (gli NP si tengono: le prove PERDE non li usano), con il budget di estrazione residuo, poi una nuova `ESTRAI_PE`. È la stessa idea di [K05] §3.2.2, p. 52 ("Df-pn is invoked at the root node to construct another proof tree").
- Se il recupero fallisce o esaurisce il budget: esito `IGNOTO(estrazione_fallita)`. Una ricerca supplementare che dà `PERDE` per un nodo che l'archivio dava NON_PERDE (o il contrario) è un'**incoerenza interna**: errore interno con diagnosi, mai un certificato.

### 6.7 Scrittura del certificato

- Intestazione CERTIFICATI 5.3/5.5: `istanza dama` (o `astratta`), tipo, obiettivo, radice, `regole <impronta>` (l'impronta di `docs/REGOLE.md` con CR LF → LF, calcolata alla compilazione del risolutore come nel controllore, CERTIFICATI 5.1), `generatore <SHA-256 dell'eseguibile del risolutore>` (informativo, CERTIFICATI D9).
- `database`: se il certificato contiene almeno un record `foglia`, l'identità del database aperto (`kingsrow2 <impronta del manifesto>`, `finta <impronta>`, `grafo`); altrimenti `nessuno` **[S13]**: un certificato senza foglie si può verificare senza database. In ablazione l'identità è quella del database completo aperto (8.4).
- `rif`: un riferimento per ogni certificato di lemma citato da almeno un'uscita, con i campi del file dei lemmi (2.5); nel binario ordinati per impronta (5.5.4).
- Nodi senza mosse: sempre `tutte` (mai `foglia`, che richiederebbe un database dichiarato; CERTIFICATI 2.5 ammette entrambi) **[S14]**.
- Formato `auto`: testo fino a 10^6 record, binario oltre. Lo scrittore binario produce la forma canonica di CERTIFICATI 5.5.5; si collauda confrontandolo con `dama_verify converti` sugli stessi contenuti (10.7).

### 6.8 Autoverifica (non fidata)

Prima di consegnare il certificato il risolutore lo **rilegge dal file** con un proprio lettore e controlla con `core` e con `classifica` (non con `verify/`):

1. intestazione: tipo, obiettivo, radice coincidono con la richiesta; database dichiarato coerente con la presenza di record `foglia`; righe `rif` uniche;
2. nessuna chiave ripetuta tra record e uscite; radice presente come record;
3. ogni record soddisfa le condizioni locali di CERTIFICATI 2.2 o 2.3 (genere compatibile con tratto e tipo; testimone legale e coperto; ogni successore di `tutte` coperto; ranghi strettamente decrescenti; `foglia` NON_PERDE con `non_perde_X`; `foglia` PERDE con foglia certificata; X senza mosse mai in NON_PERDE, Y senza mosse mai in PERDE);
4. ogni uscita cita un lemma del file dei lemmi il cui nodo coincide e il cui certificato ha il tipo e l'obiettivo dichiarati.

Se l'autoverifica fallisce: esito `IGNOTO(autoverifica_fallita)`, codice d'uscita 3, diagnosi completa (record, condizione, contesto) in `esito.txt`, certificato conservato come `certificato.rifiutato.*` per l'analisi. L'autoverifica serve a trovare gli errori del risolutore con un messaggio utile prima del verificatore; **non sostituisce** `dama_verify cert`, che chi usa il risultato (test, gestore) deve sempre eseguire.

### 6.9 Certificati dei figli

Con `--certificati-figli`, per ogni figlio della radice risolto incondizionatamente (in archivio o terminale) si estrae un certificato con quella radice, entro il budget di estrazione, e si scrive in `figli/`. Servono al gestore come lemmi e come risultati per figlio (2.6). L'autoverifica si applica anche a questi.

---

## 7. Simmetria dei colori

**Decisione per il risolutore di base: nessuna canonizzazione [S15].** La tabella, l'archivio e i certificati usano posizioni non canoniche; il bit di obiettivo della chiave (5.1) vale sempre X.

Ragioni:
1. In un lavoro c'è un solo obiettivo e una tabella privata. La canonizzazione di DESIGN 4.3 identifica (q, X) con (T(q), X̄), cioè domande su obiettivi diversi: dentro un lavoro per G_X le coppie (T(q), X̄) non compaiono mai, quindi la canonizzazione non unirebbe nulla.
2. Il formato versione 1 vieta `canonizzazione ≠ 0` (CERTIFICATI 5.7, D15): l'estrazione dovrebbe comunque tornare alle posizioni reali.
3. Rende più semplice il confronto con il controllore e con `ref/`.

Il guadagno arriva quando tabelle, archivi o lemmi sono **condivisi tra lavori di obiettivi diversi** (gestore, fase 5–6). Se si adotta, servono questi test, oltre a quelli di `core` già esistenti (`succ(T(p)) = T(succ(p))`, `T(T(p)) = p`, perft simmetrico):

- **7.2.1** chiave canonica: key(q, X) = min(enc(q, X), enc(T(q), X̄)) è un'involuzione-invariante: key(T(q), X̄) = key(q, X) su 10^6 posizioni casuali;
- **7.2.2** classificazione: `classifica(T(q))` è `SENZA_MOSSE` se e solo se lo è `classifica(q)`; `FOGLIA(v, c)` se e solo se `FOGLIA(v, c)` con lo stesso v (valore per chi muove) e lo stesso motivo di `NON_FOGLIA`, sul database reale per tutte le fette fino a 8 pezzi (a campione) e su tutte le fette fino a 4 (per intero); con la tabella finta, solo se la tabella stessa è simmetrica;
- **7.2.3** etichette: `non_perde_X(q)` ⇔ `non_perde_X̄(T(q))`;
- **7.2.4** promozione: le posizioni con promozione e presa con promozione (esempi di REGOLE) commutano con T;
- **7.2.5** ricerca: risolvere (p, X) e (T(p), X̄) dà lo stesso esito; i due certificati, ciascuno nella propria forma non canonica, passano `dama_verify`; con e senza canonizzazione l'esito coincide su tutto l'insieme V e su un campione di A;
- **7.2.6** estrazione: un record canonico si riporta alla posizione reale con la trasformazione giusta (testimone compreso); test con lemmi e uscite.

---

## 8. Database per la ricerca (percorso veloce, non fidato)

### 8.1 Istanza

La ricerca è scritta contro un'interfaccia astratta, come il controllore (CERTIFICATI 1.1) **[S16]**:

| Funzione | Istanza dama | Istanza astratta |
|---|---|---|
| `chiave(q)` | 13 byte (5.1) | indice del nodo |
| `tratto(q)` | dal campo `side` | dalla riga `nodo` |
| `succ(q)` | `core::generate_successors`, ordinati (3.11) | lista della riga `nodo` |
| `classifica(q)` | 8.2 | `SENZA_MOSSE` se la lista è vuota; altrimenti le righe `db` (`fuori` o assente → `NON_FOGLIA(altro)`) |
| `testo(q)` | FEN canonico (`core::to_fen`) | id |
| `identita_database()` | `kingsrow2 <h>`, `finta <h>` o `nessuno` | `grafo` |

L'istanza astratta non assume tratti alternati né assenza di autoanelli (CERTIFICATI 1.1): un autoanello è una ripetizione (`DIM(d)`) e un `scelta q q` è valido.

### 8.2 Foglia valida, operativamente

`classifica(q)` esegue **gli stessi passi, nello stesso ordine, del predicato del controllore** (CERTIFICATI 3.3, `DamaInstance::leaf` di `verify/`) e della scansione (SCANSIONE 1.1, `classify`), ma con `core` al posto del generatore fidato:

1. `succ(q) = ∅` → `SENZA_MOSSE` (`core::count_successors(q) = 0`). Il database non si consulta.
2. chi muove ha una presa (`core::has_capture(q)`) → `NON_FOGLIA(presa_al_tratto)`;
3. l'altro avrebbe una presa se toccasse a lui (`core::has_capture(q')`, q' = q con il tratto invertito) → `NON_FOGLIA(presa_avversaria)`;
4. un giocatore senza pezzi → `NON_FOGLIA(senza_pezzi)`;
5. **(solo in ablazione)** più di k pezzi in tutto → `NON_FOGLIA(ablazione)` (8.4);
6. `copre(materiale, tratto)` falso → `NON_FOGLIA(non_coperta)` (Kingsrow: `egdb_raw::Database::coverage` ≠ `Stored`; distinguere `NotCovered` e `NotStored` solo nei contatori);
7. `v = valore(q)`; `Unknown` → `NON_FOGLIA(sconosciuto)`;
8. altrimenti `FOGLIA(v, sconfitta_certificata(q))` (Kingsrow: sempre `no`).

Conversioni per Kingsrow: casella n di `core` = bit n − 1; casella n di `egdb_raw` = bit `square_to_bit(n)` = 4r + (3 − c) con r = (n−1) div 4, c = (n−1) mod 4; `core::WHITE = 0` mentre `egdb_raw::Color::White = 1`. Valori: `Win → V`, `Draw → P`, `Loss → S` per chi muove (come l'adattatore di `verify/`). `valore` non si chiama mai su una posizione che non ha superato i passi 1–6.

Implementazioni del lettore:
- `kingsrow2`: `egdb_raw::Database` aperto con il numero di pezzi disponibile (identità = SHA-256 del manifesto, `egdb_raw/README.md`). Nessuna cache nel risolutore di base: la lettura costa circa 3 µs a caldo (`egdb_raw/README.md`, "Measured speed"); si conta.
- `finta`: tabella di CERTIFICATI 5.4, reimplementata nel risolutore con la stessa semantica (copertura per numero di pezzi per parte; posizioni non elencate `SCONOSCIUTO`; `cert` → `sconfitta_certificata`), identità = SHA-256 del file normalizzato.
- `nessuno`: i passi 5–8 danno sempre `NON_FOGLIA(non_coperta)`.

Il modulo `egdb/` di DESIGN 4.2 contiene questa classificazione. La "risoluzione euristica delle posizioni escluse" che DESIGN 4.2 gli attribuisce può servire **solo** all'inizializzazione dei numeri (3.4): una posizione esclusa non diventa mai un terminale.

### 8.3 Perché "lo stesso predicato" basta

Se `classifica` dà `FOGLIA` dove il controllore direbbe `NON_FOGLIA`, il certificato contiene una `foglia` fuori dominio e il controllore lo rifiuta (`E_FOGLIA_FUORI_DOMINIO`). Nel caso opposto il risolutore espande una foglia valida: è lecito (CERTIFICATI 2.5) e costa solo lavoro. Un errore di `classifica` non può quindi rendere falsa una prova, ma deve comparire nei test (8.5) e non nei lavori.

### 8.4 Ablazione

`--ablazione k`: il database si comporta come se contenesse solo le posizioni con al più k pezzi in tutto (passo 5 di 8.2). Il risolutore apre comunque il database completo disponibile e dichiara nei certificati la sua identità: ogni foglia usata ha al più k pezzi, ed è una foglia valida anche per il database completo (stessi passi 1–4, materiale coperto, stesso valore), quindi `dama_verify --db kingsrow2 <stessa cartella>` l'accetta. Con k < 2 nessuna posizione è foglia; i certificati che non contengono foglie dichiarano `database nessuno` (6.7). La premessa `PREMESSA COERENZA` stampata dal controllore è quella del database completo (12.4, D4).

### 8.5 Prove di equivalenza con il controllore

Obbligatorie prima di ogni uso nei lavori:
- **8.5.1** differenziale con `dama_verify scansione dettaglio --db kingsrow2 <dir> <fen>` (stampa la classificazione del controllore): 10^5 posizioni casuali valide per ogni numero di pezzi da 2 a 8 (anche con prese, minacce, materiale non coperto, un colore senza pezzi), stessa classe, stesso motivo, stesso valore;
- **8.5.2** conteggi per fetta: per ogni fetta con 2–4 pezzi, la classificazione di tutte le posizioni enumerate dà gli stessi conteggi dei rapporti della scansione (`senza_mosse`, `foglie`, `escluse_*`, `valori_W/B`; `docs/RISULTATI_SCANSIONE.md`, "Dettagli");
- **8.5.3** tabella finta: gli stessi casi di CERTIFICATI 8.3 (R4-1…R4-6 compresi: `B:WK14:B10` deve dare `NON_FOGLIA(presa_avversaria)`) danno la classificazione che il controllore usa;
- **8.5.4** ablazione: con k fissato, nessuna posizione con più di k pezzi è `FOGLIA`; quelle con al più k pezzi danno la stessa classe di `--ablazione` assente.

---

## 9. Strumentazione

Tutti i contatori sono interi a 64 bit, scritti in `statistiche.txt` come righe `chiave valore` in ordine fisso, con prima riga `STATISTICHE-RISOLUTORE 1` e ultima `impronta <SHA-256 dei byte precedenti>`. Sono richiesti dal primo giorno.

### 9.1 Ricerca

| Contatore | Definizione |
|---|---|
| `espansioni`, `prime_espansioni`, `riespansioni` | 2.4; prima = voce senza `espanso`; riespansione = altrimenti |
| `attivazioni`, `iterazioni_mid` | chiamate a `MID`; iterazioni del suo ciclo |
| `profondita_max` | massima profondità del percorso |
| `classificazioni` per esito | `senza_mosse_X`, `senza_mosse_Y`, `foglia_non_perde`, `foglia_perde_certificata`, `foglia_perde_indizio`, `foglia_perde_espansa` (modo `certo`), `non_foglia_<motivo>` per ciascun motivo di 8.2 |
| `letture_database` per esito | chiamate a `valore`, divise in `V`, `P`, `S`, `sconosciuto`; più `copertura_non_coperta`, `copertura_non_memorizzata` |
| tabella | `tt_ricerche`, `tt_successi` per stato, `tt_inserimenti`, `tt_sostituzioni` per classe di 5.3, `inserimenti_falliti`, `tt_occupazione_finale`, `tt_capacita` |
| `ripetizioni` | figli trovati sul percorso |
| condizionali | `condizionali_creati` (abbassamenti con ingresso in PEND), `condizionali_riusati` (letture da PEND), `abbassamenti` (elementi la cui cond è diminuita), `scarichi` (eventi), `nodi_scaricati`, `troncamenti` (eventi con almeno un elemento tolto), `condizionali_scartati`, `pendenti_max` |
| TCA | `tca_incrementi` (attivazioni con soglie aumentate), `md_aggiornamenti` |
| `saturazioni` | 3.3 |
| guardia | `stalli`, `chiusure`, `chiusura_nodi_grafo` (somma e massimo), `chiusura_risolti_np`, `chiusura_risolti_pe`, `chiusura_indizi`, `espansioni_forzate` |
| `lemmi_usati` | per tipo |
| archivio | `archivio_np`, `archivio_pe`, `archivio_componenti`, `archivio_componente_max`, istogramma delle dimensioni delle componenti (potenze di 2), `archivio_byte` |

### 9.2 Estrazione, autoverifica, certificato

`estrazione_record` per genere (`scelta`, `tutte`, `foglia`), `estrazione_uscite`, `estrazione_rif`, `pezzi_mancanti`, `ricerche_supplementari`, `espansioni_supplementari`, `ricostruzioni_pe`, `rango_max`; `autoverifica_record`, `autoverifica_esito`; `certificato_byte`, `certificato_formato`, `certificato_impronta`; le stesse grandezze per i certificati dei figli.

### 9.3 Tempi

Orologio monotono, in microsecondi: `tempo_ricerca` (escluse le chiusure), `tempo_chiusure`, `tempo_estrazione`, `tempo_scrittura`, `tempo_autoverifica`, `tempo_totale`; `tempo_letture_database` misurato a campione (una lettura ogni 64, moltiplicata, dichiarata come stima). Il tempo di `dama_verify` lo misura chi lo esegue (test o gestore) e lo registra accanto alle statistiche: DESIGN 4.5 chiede scoperta, estrazione e verifica separate.

### 9.4 Memoria

`memoria_picco_rss` (da `/proc/self/status`, VmHWM), `tt_byte`, `archivio_byte_picco`, `pendenti_byte_picco`, `database_indice_byte`.

### 9.5 Riproducibilità

`configurazione.txt` contiene: ogni parametro di 2.8 con il valore effettivo (anche quelli predefiniti); radice, obiettivo, modo; impronta delle regole incorporata; identità del database e cartella; `--ablazione`; SHA-256 dell'eseguibile; compilatore e opzioni di compilazione (incorporati alla compilazione); impronta del file dei lemmi; nome della macchina; data. La ricerca non usa semi casuali (3.11); i generatori dei test registrano il proprio seme nei propri rapporti.

---

## 10. Piano di prova

Regola generale: ogni certificato prodotto da qualsiasi test passa da `dama_verify cert` (con `--grafo`, `--db finta` o `--db kingsrow2` secondo il caso, e `--pacchetto` per i lemmi), e il test fallisce se la prima riga non è `VALIDO`. Per l'istanza astratta e per le tabelle finte si usa anche il controllore di `ref/` (`python3 ref/dama_ref.py cert`), che deve dare lo stesso verdetto. Poiché "ogni certificato prodotto passa" è soddisfatto anche da un risolutore che non risolve nulla (revisione, punto 16; DESIGN 5), ogni insieme ha una **quota minima di casi risolti** (10.8).

### 10.1 Insieme V1 — grafi astratti con verità dall'oracolo

- **Casi:** tutti i grafi del corpus di CERTIFICATI 8.2 (`corpus/certificati/grafi/`), ogni nodo, entrambi gli obiettivi, entrambe le modalità; almeno 3000 grafi casuali da 1 a 12 nodi generati come `ref/dama_ref.py genera` (autoanelli, nodi senza mosse di entrambi i colori, righe `db` vere, false, `fuori`, certificate o no); almeno 500 grafi casuali ciclici da 13 a 200 nodi generati dalla stessa procedura.
- **Verità:** `ref/oracolo.py` (CERTIFICATI 6.6): insiemi veri NP_X/PE_X e insiemi certificabili NPc_X/PEc_X.
- **Attese, budget sufficiente:**
  - grafi senza `db`: `NON_PERDE` ⇔ nodo in NP_X; `PERDE` ⇔ nodo in PE_X; in entrambe le modalità;
  - modo `certo`: `NON_PERDE` ⇒ nodo in NPc_X; `PERDE` ⇒ nodo in PEc_X; nodo in NPc_X \ PEc_X ⇒ `NON_PERDE`; nodo in PEc_X \ NPc_X ⇒ `PERDE`; nodo in entrambi (database incoerente, come G10) ⇒ uno dei due, con certificato valido;
  - modo `indizi`: `NON_PERDE` ⇒ NPc_X; `PERDE` ⇒ PEc_X; con etichette vere (coerenti con i valori veri): `NON_PERDE` ⇔ NP_X e `PERDE` o `PERDE_INDIZIO` ⇔ PE_X;
  - mai `IGNOTO`.

### 10.2 Insieme V2 — posizioni reali piccole con verità dalle regole

- **Casi:** tutte le posizioni valide con 2 e 3 pezzi e un campione stratificato (tratto, dame, prese, minacce) di posizioni con 4 pezzi e, dove il grafo raggiungibile resta sotto 10^5 posizioni, con 5 pezzi; le posizioni R1–R5 di CERTIFICATI 8.3. Entrambi gli obiettivi.
- **Verità:** oracolo di `ref/` sul grafo raggiungibile esplicito della posizione (`ref/generatore.py`, già usato fino a 20 146 posizioni per R5), senza database. Quando esisterà `retro/` (DESIGN 4.4), anche i suoi valori.
- **Esecuzioni:** `database nessuno` (tutto fino alle posizioni senza mosse); poi tabella finta costruita con i valori veri delle posizioni fino a 2 pezzi (come SCANSIONE 7, "tabella finta con quei valori").
- **Attese:** esito uguale alla verità, nessun `IGNOTO` con il budget di prova.

### 10.3 Insieme A — ablazione

- **Casi:** posizioni con k pezzi, 3 ≤ k ≤ 8 in locale (il database disponibile ha 2–8 pezzi), fino a 10 sul cluster quando i file ci saranno. Radici: foglie valide del database completo, stratificate per obiettivo, etichetta (`non_perde_X` o `perde_X`), tratto, dame, bilancio di materiale; più uno strato di posizioni escluse dal dominio (presa o minaccia) con valore esatto dal diagnostico della scansione (`dama_verify scansione dettaglio`, SCANSIONE 3.2). Campioni separati per famiglie di trasposizione (DESIGN 5, fase 5).
- **Esecuzioni:** database limitato a k − m pezzi, m ∈ {1, 2, 3} (con k − m < 2: nessun database); per ogni caso entrambe le modalità: `indizi` (strato NON_PERDE) e `certo` (entrambi gli strati; è l'unico modo di ottenere `PERDE` certificati, che scendono fino alle posizioni senza mosse: CERTIFICATI 9.2 punto 3).
- **Attese e allarmi:**

| Etichetta del database completo | Esito | Interpretazione |
|---|---|---|
| `non_perde_X` | `NON_PERDE` | atteso |
| `non_perde_X` | `PERDE` (certificato valido) | **allarme**: una prova di sconfitta, che non usa il database, contraddice l'etichetta. Se la scansione è completa per quella fetta (SCANSIONE 5.3) è un errore della base fidata e si ferma tutto; altrimenti è una violazione del database che la scansione dovrà trovare |
| `non_perde_X` | `PERDE_INDIZIO` | possibile solo con un indizio sbagliato fra le foglie più piccole: si riporta come discordanza del database |
| `perde_X` | `PERDE` o `PERDE_INDIZIO` | atteso |
| `perde_X` | `NON_PERDE` | etichetta di vittoria ottimista (SCANSIONE 2.5, 3.3): **risultato sul database**, da riportare per intero; non è un errore del risolutore |
| qualsiasi | `IGNOTO` | conta contro la quota (10.8) |

### 10.4 Cicli: test avversari

- **C1** il controesempio della revisione (4.6, casi 1–4) come grafo astratto: radici A e B, entrambi gli obiettivi, tutte le permutazioni dell'ordine dei successori, valutazione immediata e differita, TCA sì e no, ε ∈ {0, 1/4}, tabella da 4 e da 2^16 voci; più la seconda domanda nella stessa sessione (caso 1, passo 6). Controlli: esiti PERDE; con `--controlli-interni`, nessun record NP per B in archivio in nessun momento; `condizionali_scartati` ≥ 1 nell'ordine (B, T) differito.
- **C2** variante senza uscita (caso 4): NON_PERDE con componente {A, B}.
- **C3** la trappola della sola profondità minima (caso 5) e sue varianti generate (catene di 2–6 antenati con dipendenze incrociate). Il test deve fallire con un'implementazione che conserva gli elementi con cond < d al troncamento: si prova iniettando quella modifica (mutazione del risolutore) e controllando che `dama_verify` rifiuti. Poiché l'ordine della trappola dipende dai numeri (4.6, caso 5), il test prova INIZ casuali con semi registrati finché lo trova.
- **C4** abbassamento (4.4.2): il grafo del caso 6 di 4.6, obbligatorio, con il risolutore corretto (40 semi di INIZ, tutti certificati validi) e con la mutazione senza abbassamento, che deve produrre almeno un certificato rifiutato da `dama_verify` provando semi di INIZ casuale. I grafi casuali non bastano (13, decisione 1).
- **C5** grafi che mandano df-pn in ciclo. Obbligatorio: `solver/tests/grafi/c5_ciclo_senza_tca.txt` (8 nodi, trovato fra i grafi casuali): con TCA spento df-pn gira senza fine su n0, G_W, modo `certo`, e il test richiede che sia risolto tramite almeno uno `STALLO` e la `CHIUSURA`; con TCA attivo bastano 7 espansioni. Da fare: trascrivere dai PDF in `papers/` la figura 1 di `kishimoto2010_tca_snda.pdf` (grafo di Kishimoto–Müller 2008) e la figura 4.2 della tesi (`kishimoto2005_thesis.pdf`, appendice A). Con TCA spento e guardia attiva devono essere risolti tramite `STALLO` e `CHIUSURA`; con TCA attivo si registra se servono stalli.
- **C6** posizioni reali: in una dama reale un ciclo ha almeno 4 semimosse (ogni mossa cambia solo i pezzi di chi muove), quindi il controesempio a due nodi non esiste così com'è. Si cercano automaticamente, fra le posizioni con 3–5 pezzi e almeno una dama, quelle in cui una ricerca senza database dà `condizionali_scartati` > 0 e un esito certo; le prime 50 per numero di scarti diventano test di regressione con la verità di 10.2.
- **C7** completezza con memoria illimitata (4.3.4): tutti i grafi di 10.1 e 10.2 con guardia L ∈ {1, 10, 10^6}, Q ∈ {1, 64}, tabella abbastanza grande da non sostituire: nessun `IGNOTO`, esito uguale all'oracolo. Non si richiede che con L = 1 ogni caso passi per la chiusura: la guardia conta le iterazioni dall'ultimo evento di progresso e sui grafi piccoli quasi ogni iterazione espande un nodo nuovo (E1), quindi molti casi si risolvono senza stalli (sul corpus con L = 1: 44 casi su 1 136 sono passati per la chiusura). Garantito e controllato: terminazione con la radice risolta (4.3.4) per ogni L e Q; il test conta e riporta i casi passati per la chiusura (13, decisione 4).

### 10.5 Confronto con un risolutore elementare

Un secondo risolutore, banale e indipendente dalla logica di df-pn (file separato, nessun codice in comune con `MID`, tabella, archivio, PEND; usa solo l'istanza di 8.1):

```
valore(n, percorso):                       // ricorsione esplicita in profondità
  se n ∈ percorso: NON_PERDE               // gioco del primo ciclo (4.1)
  classifica n: terminali secondo 3.1 (con la modalità scelta)
  nodo di X: NON_PERDE se qualche figlio vale NON_PERDE, altrimenti PERDE
  nodo di Y: PERDE se qualche figlio vale PERDE, altrimenti NON_PERDE
```

Senza memoria (al più memorizza le confutazioni ottenute senza indizi, che non dipendono dal percorso). Per la distinzione certo/indizio si calcola v1 in modalità `indizi` e v2 in modalità `certo`.

Attese, su tutti i casi di 10.1 e 10.2 (dove è abbastanza veloce: grafi fino a 30 nodi, posizioni fino a 4 pezzi): df-pn dà `NON_PERDE` ⇔ v1 = NON_PERDE; `PERDE` ⇒ v2 = PERDE; `PERDE_INDIZIO` ⇒ v1 = PERDE. Il risolutore elementare si confronta a sua volta con l'oracolo di `ref/`.

### 10.6 Robustezza e invarianti

Su V1, V2 e un campione di A:
- tabella minuscola (4, 16, 256 voci), media, grande; ε ∈ {0, 1/4, 1}; valutazione immediata e differita; TCA sì e no; INIZ casuale entro [1, 1000] con seme registrato (l'esito deve restare lo stesso quando è certo, e ogni certificato deve passare);
- `--controlli-interni`: dopo ogni uscita si verificano con forza bruta l'invariante (a)–(c) di 4.4.3, la validità locale di ogni record nuovo d'archivio e la decrescenza dei ranghi; qualsiasi violazione è un errore interno;
- determinismo: due esecuzioni con budget in espansioni danno statistiche (tranne i tempi) e certificati identici byte per byte;
- budget: interruzioni a ogni valore di `max_espansioni` da 1 a 200 su 20 casi: nessun crash, nessun certificato non valido, PEND vuoto e nessun blocco residuo in tabella dopo l'interruzione.

### 10.7 Estrazione e autoverifica

- Mancanze iniettate: si tolgono a caso dall'archivio, prima dell'estrazione, 1, 10 e 50 % dei record; l'estrazione deve recuperare (6.6) o dare `IGNOTO(estrazione_fallita)`, mai un certificato non valido; per PERDE si provoca anche il caso del ciclo (togliere un record usato da un altro e lasciare che la ricerca supplementare passi per il secondo).
- Errori iniettati nella scrittura (un testimone sbagliato, un rango abbassato, un successore omesso, un record `foglia` PERDE non certificato): l'autoverifica li trova, e `dama_verify` dà il codice atteso (CERTIFICATI 7.2).
- Binario: per ogni certificato di V1/V2 dell'istanza dama, la conversione testo → binario dello scrittore del risolutore è identica byte per byte a `dama_verify converti`.

### 10.8 Quote minime e criteri di uscita della fase 4

I numeri sotto sono la proposta di questo documento; il coordinatore li fissa **prima** di eseguire (domanda 12.4 D3).

| Insieme | Budget per caso | Quota richiesta |
|---|---|---|
| V1, V2 | `max_espansioni` 10^7, tabella 256 MiB | 100 % risolti; 100 % d'accordo con la verità |
| A, m = 1 | 10^7 espansioni | per ogni strato (obiettivo × etichetta × k) con almeno 20 casi: ≥ 95 % risolti con esito certo nella modalità adatta |
| A, m = 2 | 10^8 espansioni | ≥ 80 % per strato |
| A, m = 3 | 10^8 espansioni | misurato e riportato, senza quota |
| A, complessivo | — | almeno 1000 certificati `NON_PERDE` e almeno 300 certificati `PERDE` verificati, con almeno 50 `PERDE` per ogni k ≥ 4 |
| C1–C7 | — | 100 % |

Uscita della fase 4 per quanto riguarda il lavoratore (DESIGN 5, fase 4): tutte le quote; nessuna discordanza non spiegata; 10.5–10.7 superati; statistiche e configurazioni archiviate con i rapporti dei test.

---

## 11. Gestore minimo (fase 4)

Scopo limitato (DESIGN 5, fase 4): dividere un sottoalbero piccolo in lavori, conservare i risultati, ripartire dopo un'interruzione, tollerare risultati duplicati od obsoleti, comporre un certificato della radice con riferimenti ai certificati dei lavori. Il gestore completo (selezione a numeri di prova con pre-aggiornamento MF-VE, PBS, più nodi, DESIGN 4.6) è la fase 6. Il gestore non è fidato: ogni risultato che usa passa dal verificatore.

### 11.1 Cartella di stato

```
<stato>/
  CONFIG                  immutabile dopo la creazione
  GENERAZIONE             intero g
  LOCK                    file per il blocco esclusivo
  registro/registro.<n>.log
  certificati/<sha256>.txt|.bin
  lavori/<id>/            richiesta.txt, esito.txt, statistiche.txt, figli.txt, figli/, configurazione.txt, stdout, stderr
  composizione/           certificati di composizione (anche in certificati/)
```

- `CONFIG`: versione del formato, radice (FEN), obiettivo, modo, impronta delle regole, tipo e impronta del database e sua cartella, percorso e SHA-256 di `dama_verify` e di `dama_solver`, profondità iniziale di divisione D, budget iniziale B0, numero massimo di tentativi R, parallelismo P (processi locali). Un cambio di configurazione richiede una cartella nuova.
- **Scrittura durevole** di ogni file: scrittura in `<nome>.tmp`, `fsync` del file, rinomina, `fsync` della cartella (DESIGN 4.6: la rinomina da sola non basta).
- **Registro**: righe ASCII `<seq> <g> <tipo> <campi> <crc32 della riga in esadecimale>`; `fsync` dopo ogni gruppo di righe. Tipi: `NODO <fen> <genitore|->`, `LAVORO <id> <fen> <modo> <budget> <tentativo>`, `ESITO <id> <esito> <sha certificato|-> <sha esito.txt>`, `VERIFICA <sha certificato> <VALIDO|NON_VALIDO> <sha verificatore> <premesse>`, `FATTO <fen> <NON_PERDE|PERDE> <sha certificato>`, `COMPOSIZIONE <sha> <radice>`, `ALLARME <descrizione>`. Alla ripresa, una riga finale con CRC errato o troncata si scarta (è la coda di un'interruzione); una riga errata in mezzo al registro è un errore che ferma il gestore.
- `id` di un lavoro = SHA-256 di (FEN, obiettivo, modo, budget, tentativo): rieseguire lo stesso lavoro produce lo stesso `id` e la stessa cartella.
- `certificati/` è indirizzata dal contenuto: un duplicato ha lo stesso nome e non si riscrive.

### 11.2 Invarianti

- **M1** Un **fatto** (nodo risolto) esiste solo dopo una riga `VERIFICA ... VALIDO` per un certificato con radice, tipo e obiettivo giusti, verificato in modalità completa con il database e le regole di `CONFIG`, seguita da `FATTO`. Esiti `IGNOTO` e `PERDE_INDIZIO` sono **stime**, mai fatti (DESIGN 4.6: stime, ipotesi e risultati verificati restano separati).
- **M2** Ogni certificato citato nel registro esiste in `certificati/` con l'impronta giusta; alla ripresa si ricontrolla l'impronta, e un file mancante o alterato riporta il fatto a "non risolto" con una riga `ALLARME`.
- **M3** Ogni operazione è idempotente: rieseguire il registro due volte dà lo stesso stato; un lavoro eseguito due volte produce al più un `ESITO` duplicato, ignorato.
- **M4** Un risultato obsoleto (di una generazione precedente, o per un nodo già risolto) si accetta se il suo certificato è valido: un fatto in più non fa danno. Un fatto non si sovrascrive mai.
- **M5** Due fatti opposti per lo stesso (nodo, obiettivo) sono un **allarme della base fidata o delle premesse**: il gestore si ferma.
- **M6** Un solo gestore attivo: all'avvio prende il blocco esclusivo su `LOCK` (`flock`); se non ci riesce esce. Poi incrementa `GENERAZIONE` (scrittura durevole) e scrive ogni riga con la sua generazione; prima di ogni scrittura rilegge `GENERAZIONE` e si ferma se ne trova una più alta (DESIGN 4.6: un gestore nuovo esclude i precedenti).
- **M7** Il certificato della radice si scrive solo da fatti e passa una verifica completa (`dama_verify cert --pacchetto certificati/`) prima della riga `FATTO` della radice. La verifica incrementale e quella con obblighi aperti (CERTIFICATI 4.6) non sono implementate in `verify/` e non si usano.

### 11.3 Algoritmo

1. **Inizio.** Grafo superiore G: visita in ampiezza dalla radice fino a profondità D, con trasposizioni unite (chiave = posizione); i terminali di 3.1 sono foglie di G. I nodi alla profondità D (non terminali) sono la **frontiera**.
2. **Lavori.** Per ogni nodo di frontiera senza fatto: lavoro con modo di `CONFIG`, budget B0, `--certificati-figli`, lemmi = tutti i fatti che lo riguardano (opzionale). Esecuzione in al più P processi locali.
3. **Raccolta.** Per ogni esito: se c'è un certificato, `dama_verify cert` (con `--pacchetto` dei lemmi citati), registrazione di `VERIFICA` e, se valido, `FATTO`. Anche i certificati dei figli (6.9) diventano fatti se validi. Un certificato non valido è un errore del risolutore: `ALLARME`, il lavoro è marcato fallito e non si riprova automaticamente.
4. **Valutazione di G** con i fatti come terminali: massimo punto fisso NON_PERDE e minimo punto fisso PERDE con ranghi, come la chiusura di 4.3.2, dove frontiera senza fatto = né buono né cattivo; gli indizi si usano solo per scegliere che cosa fare dopo.
5. **Composizione.** Se la radice è nel massimo punto fisso: certificato di composizione NON_PERDE (CERTIFICATI 4.7) con un record per ogni nodo superiore della componente (`scelta`: primo successore buono nell'ordine di 3.11; `tutte`), un'uscita per ogni nodo risolto da un lavoro, verso il certificato che lo contiene; i cicli in G sono ammessi (CERTIFICATI 4.4). Se la radice è nel minimo punto fisso PERDE: certificato PERDE con ranghi-altezza e uscite verso certificati PERDE (i riferimenti restano aciclici perché i certificati dei lavori non citano la composizione). Verifica completa, `COMPOSIZIONE`, `FATTO` della radice.
6. **Altrimenti**, per ogni nodo di frontiera con esito `IGNOTO`: nuovo tentativo con budget doppio fino a R tentativi; poi **divisione**: il nodo entra in G come nodo interno, i suoi figli diventano frontiera (i dati per figlio, 2.6, dicono quali sono già risolti e danno stime per gli altri). Un nodo con `PERDE_INDIZIO`: in modo `indizi` resta frontiera con la stima "probabilmente perso"; se la composizione ne ha bisogno (nodo di Y che impedisce il punto fisso NON_PERDE), si rilancia in modo `certo` o si divide.
7. **Fine**: radice risolta, oppure nessun lavoro ancora possibile entro i limiti: rapporto con nodi chiusi, aperti e stime.

### 11.4 Ripartenza

All'avvio: blocco, generazione, lettura di `CONFIG`, rilettura del registro (scartando la coda rotta), controllo delle impronte dei certificati citati (M2), verifica dei certificati con `ESITO` ma senza `VERIFICA`, rimessa in coda dei lavori con `LAVORO` ma senza `ESITO` (eventuali file `.tmp` lasciati si cancellano). Poi si riprende dal passo 3.

### 11.5 Prove del gestore

- interruzione forzata (`kill -9`) in punti casuali: durante un lavoro, durante l'aggiunta di una riga, durante la scrittura di un certificato, fra `VERIFICA` e `FATTO`; 100 interruzioni per esecuzione; lo stato finale e il certificato della radice devono essere validi e avere lo stesso esito di un'esecuzione senza interruzioni;
- lavori eseguiti due volte; esiti di una generazione precedente; un certificato alterato in `certificati/` (M2); un esito con certificato non valido (M1, allarme); un secondo gestore sulla stessa cartella (deve uscire; con il blocco rimosso a mano, il primo si ferma alla prima scrittura dopo il cambio di `GENERAZIONE`);
- uscita della fase 4: un sottoalbero piccolo provato da zero al certificato della radice, copiato (solo `certificati/`) su una macchina o una cartella senza lo stato della ricerca e verificato lì con `dama_verify` completo.

### Chiarimenti dopo l'implementazione del gestore minimo

Scelte fatte scrivendo `manager/` (`manager/README.md`) dove le sezioni 11.1–11.5 tacevano. Non cambiano gli invarianti M1–M7.

| # | Chiarimento | Ragione |
|---|---|---|
| C1 | Il gestore minimo è in Python 3 con la sola libreria standard | DESIGN 4.1 (Python per gli strumenti); il gestore non è fidato |
| C2 | Un fatto riguarda solo la **radice** di un certificato (del lavoro o di un figlio, 6.9). Più certificati validi per lo stesso (nodo, tipo) restano tutti fatti; la composizione usa quello con l'impronta minore | M4 ("un fatto non si sovrascrive"); l'esito non dipende dall'ordine di arrivo dei risultati |
| C3 | Nuovo tipo di riga `ONDA <k> <n>`: le n righe seguenti (`NODO`, `LAVORO`) di un passo di pianificazione formano un gruppo tutto-o-niente; un gruppo troncato in fondo a un file si scarta alla ripresa. Valutazione, composizione e pianificazione avvengono solo tra un'onda e l'altra | Senza gruppi, una ripresa a metà della scrittura di un'onda pianificherebbe da uno stato diverso: risultato e certificato della radice dipenderebbero dalle interruzioni |
| C4 | `NODO c p` si scrive per **ogni** successore c di ogni nodo p espanso; un nodo è interno se e solo se compare come genitore. Il grafo G si ricostruisce dal registro e dalle regole | Il formato di 11.1 non diceva quali nodi sono espansi |
| C5 | Il lavoratore scrive in `lavori/<id>.g<g>.tmp/`; finito il processo, il gestore scrive il codice d'uscita in `codice` e rinomina la cartella in `lavori/<id>/`; poi copia il certificato in `certificati/` e scrive `ESITO`. Alla ripresa una cartella `lavori/<id>/` senza `ESITO` è un risultato di una generazione precedente e si accetta (M4); le cartelle `.tmp` si cancellano. I lavoratori locali muoiono con il gestore (`PR_SET_PDEATHSIG`) | Un lavoratore orfano non può mescolare i suoi file con quelli di una nuova esecuzione dello stesso lavoro |
| C6 | Nessun lemma ai lavori (11.3 punto 2 li dava facoltativi) | Con P > 1 l'insieme dei fatti al momento del lancio dipende dall'ordine di arrivo, e `id` (11.1) non contiene i lemmi: lo stesso `id` darebbe risultati diversi. Per usarli, l'`id` deve includere l'impronta del file dei lemmi e i lemmi vanno fissati all'inizio dell'onda |
| C7 | Budget solo in espansioni: tentativo t = B0·2^(t−1), t = 1..R per modo; un tempo massimo per lavoro (`secondi_lavoro`, spento per difetto) è solo una protezione e vale come interruzione | Riproducibilità (1.2 punto 4) |
| C8 | Lavori solo per i nodi aperti raggiungibili dalla radice attraverso nodi interni non ancora decisi | Un nodo deciso non ha bisogno d'altro; l'insieme si riduce soltanto |
| C9 | Indizi (`PERDE_INDIZIO`, o foglia-indizio di G in modo `indizi`): si rilanciano in modo `certo` (tentativi 1..R da B0, poi divisione) solo se la radice non è nel massimo punto fisso NON_PERDE calcolato considerando buoni tutti gli altri nodi aperti ancora lavorabili e cattivi indizi, bloccati ed esauriti | Lettura operativa di "se la composizione ne ha bisogno" (11.3 punto 6) |
| C10 | Lavoratore ucciso (segnale o tempo del gestore): `ALLARME lavoro_interrotto` e nuova esecuzione dello stesso `id`, fino a 3 volte, poi `ESITO <id> ERRORE`. File d'uscita non conformi (impronta di `esito.txt` o del certificato errata, radice/obiettivo/modo diversi, codice 2 o 3, codice incoerente con l'esito): `ALLARME esito_non_valido`, `ESITO <id> ERRORE`. `ERRORE` e certificato principale `NON_VALIDO` bloccano il nodo (nessun nuovo tentativo automatico, 11.3 punto 3) | Un lavoratore deterministico ripeterebbe lo stesso errore |
| C11 | `VERIFICA <sha> <VALIDO\|NON_VALIDO> <sha verificatore> <campo>`: per `VALIDO` le premesse unite da `;` con `_` al posto degli spazi (o `-`), per `NON_VALIDO` il codice d'errore. I certificati dei lavori si verificano senza `--pacchetto` (senza lemmi non hanno riferimenti), la composizione con `--pacchetto certificati/` | Formato di `<premesse>` non definito in 11.1 |
| C12 | M2 esteso: un certificato alterato si ripristina da una copia integra in `lavori/` (`ALLARME certificato_ripristinato`); un certificato che rimanda a uno escluso è escluso anch'esso. M5 vale anche tra un fatto e un terminale di G (regola o etichetta del database) | Altrimenti un certificato di composizione con un riferimento rotto resterebbe un fatto |
| C13 | Se la radice ha un fatto (D = 0, o certificato di un figlio in un ciclo), il certificato della radice è quello del fatto e non si compone nulla | Il fatto ha già passato la verifica completa (M7) |
| C14 | `CONFIG` contiene anche: istanza (`dama`/`astratta`), copia del grafo astratto o della tabella finta nella cartella di stato, ablazione, `max_nodi` di G, `max_interruzioni`, `secondi_lavoro`, opzioni aggiuntive del lavoratore. L'impronta del database `kingsrow2` si ottiene con `egdb_tool manifesto` (né `dama_solver` né `dama_verify` la stampano) | Lavori riproducibili da `CONFIG` soltanto |
| C15 | Due gestori vivi per un momento sulla stessa cartella (M6, `LOCK` rimosso a mano): (a) i file temporanei hanno nomi propri di ogni processo, `<nome>.<pid>.<g>.<n>.tmp`, mai condivisi; (b) la generazione si prende creando in modo esclusivo `registro/registro.<g>.log`, poi si scrive `GENERAZIONE`; un gestore possiede la cartella se `GENERAZIONE` è la sua, se `LOCK` è ancora il file che ha bloccato e se non esiste un registro di generazione più alta; (c) il possesso si controlla prima di ogni gruppo di righe e prima di ogni rinomina, e dopo ogni errore del sistema in una scrittura durevole: se non è più suo, il gestore si ferma con il codice 5, anche quando il primo sintomo è un errore come un file temporaneo sparito; (d) nuovo tipo di riga `AVVIO <g> <pid>`, prima riga di ogni generazione: le righe che un gestore escluso aggiunge al suo registro dopo l'`AVVIO` del successivo (controllo e scrittura non sono atomici) hanno numeri di sequenza ≥ quello dell'`AVVIO` e alla rilettura si scartano | Ripetendo la prova di M6 su una macchina più veloce, il primo gestore moriva con codice 1 (rinomina di un `.tmp` condiviso, cancellato dal secondo) invece di fermarsi con 5 |

### Chiarimenti dopo il gestore per il pilota

`docs/GESTORE_PER_IL_PILOTA.md` aggiunge una seconda politica, `crea --politica pn`; la politica di 11.3 resta, come `onde`, ed è quella predefinita. Le frasi di 11.1–11.4 e di C3, C6, C7, C11 qui sotto non valgono più **per la politica `pn`** (per `onde` valgono ancora); gli invarianti M1–M7 restano, con le precisazioni di C21–C23.

| # | Chiarimento | Ragione |
|---|---|---|
| C16 | Politica `pn`: niente onde (contro C3). Una macchina logica consuma i risultati nell'ordine delle righe `LAVORO` (`sequenza fissa`) e decide un passo per volta, al più L lavori decisi e non consumati (`finestra`, in CONFIG); ogni passo è un gruppo tutto-o-niente `PASSO <k> <c> <n>` (n righe `NODO`/`LAVORO`, c = lavori consumati quando è stato deciso). Lavori decisi e certificato della radice dipendono solo da CONFIG e dai risultati dei lavoratori, non da P né dai tempi né dalle interruzioni. Con `sequenza libera` i risultati si consumano all'arrivo: stesso esito, certificato che può cambiare | La barriera fra le onde lasciava liberi fino al 54% degli slot (PROFILO_CATENA 3) |
| C17 | Politica `pn`: si lavora sul nodo aperto scelto dai numeri di prova del grafo superiore (stime dai `figli.txt` dei lavori, nodi con un lavoro in volo esclusi); budget del primo tentativo dal lavoro già speso sotto il nodo dal genitore, poi × `crescita` fino a `budget_max`, poi divisione (contro C7 e 11.3 punto 6: non più B0·2^(t−1) e R tentativi). Gli indizi si lavorano in modo `certo` solo quando la radice non si può più chiudere NON_PERDE (la stessa condizione di C9, ottenuta dai numeri) | Divisione per profondità e tentativi brevi: 89–96% delle espansioni in lavori IGNOTO (PROFILO_CATENA 3, 5.1, 8) |
| C18 | Politica `pn`, `lemmi si`: il tentativo t+1 di un nodo riceve come lemmi (2.5) i certificati dei figli dei suoi tentativi precedenti (contro C6). L'`id` del lavoro è SHA-256 di (FEN, obiettivo, modo, budget, tentativo, impronta del file dei lemmi) (contro 11.1); il file dei lemmi `lemmi/<sha>.txt` e i certificati che cita sono durevoli prima della riga `LAVORO`, che porta l'impronta come sesto campo | È la condizione che C6 poneva; il lemma non è un fatto: il certificato che lo cita si verifica con la sua chiusura |
| C19 | Un certificato di un lavoro che ha riferimenti (lemmi) si verifica con `--pacchetto` della sua chiusura (contro C11, che li verificava sempre senza pacchetto) | CERTIFICATI 4.3, 4.5: il verificatore ricontrolla ogni certificato della chiusura |
| C20 | Politica `pn`: un fatto usato dalla valutazione è un certificato verificato che è il principale di un lavoro consumato, o il certificato di un figlio di un lavoro consumato per un nodo di G, o la composizione della radice; M5 guarda invece ogni fatto verificato del registro | Lo stato logico non deve dipendere dai tempi delle verifiche anticipate |
| C21 | Cartelle dei lavori impacchettate (`esegui --pacchi si`, predefinito con `pn`): dopo `ESITO` e le copie, `lavori/<id>/` diventa un record compresso di `pacchi/pacco.<g>.<k>.dat` e si toglie (contro 11.1, che le teneva). M2 ripristina un certificato anche da un pacco | Disco: ~10 file per lavoro (PROFILO_CATENA 7) |
| C22 | Nuova riga `POTATURA <sha>`: un certificato tolto apposta (potatura finale alla chiusura della radice: resta solo la chiusura del certificato della radice). Un certificato potato non è più citato ai fini di M2 e non è più un fatto (precisa M2) | DESIGN 4.7: si conservano i certificati da cui dipende la prova finale |
| C23 | Ripartenza (11.4) da un'istantanea dello stato più le righe successive (`esegui --istantanea N`); i file del registro coperti da due istantanee si tolgono; il registro di una generazione può continuare in segmenti `registro.<g>.<k>.log`. Il controllo M2 alla ripresa salta i certificati la cui dimensione e data coincidono con l'istantanea (`--controllo-completo` li rilegge tutti); M7 resta la verifica completa della chiusura della composizione, con il pacchetto ridotto alla chiusura (non più `certificati/` intera) | Costo della ripartenza a scala di campagna (PROFILO_CATENA 9, voce 8) |
| C24 | Politica `pn` con `crea --continuazione si` (CONFIG versione 3): i tentativi di un nodo formano **catene**; un tentativo che segue un `IGNOTO` con un budget che sta nel budget della tabella della catena (`catena`·primo budget, al più `budget_max`) è lo stesso lavoro con più budget: stessi lemmi (quelli del primo lavoro della catena, contro C18 che dava i certificati dei figli dei tentativi precedenti: sono già nell'archivio della catena), stesso `--espansioni-tabella`. La riga `LAVORO` ha due campi in più, `<budget della tabella> <lavoro continuato|->`; il budget della tabella entra nell'`id` (contro 11.1) | Determinismo: la riga `LAVORO` descrive il lavoro come se fosse eseguito da capo, e lo è; continuarlo o no dà gli stessi file (L1) |
| C25 | `esegui --esecutore servizio --sessioni N`: un lavoro che può ancora crescere nella sua catena gira come `sessione`; la sua sessione sospesa si tiene finché un lavoro può continuarla (al più N, e con `--memoria-gb` nel limite di memoria); il lavoro successivo della catena la continua invece di ricominciare. Perdere una sessione (interruzione del gestore o del servizio, abbandono, rifiuto) vuol dire soltanto rieseguire il lavoro da capo. Le sessioni non entrano nel registro | Come P, `--sessioni` cambia quando e con quale costo girano i lavori, mai quali né i loro risultati |
| C26 | La riga `ESITO` e la cartella del lavoro sono quelle di sempre anche per un lavoro continuato; M1–M7 non cambiano | La continuazione è solo un modo più economico di produrre gli stessi file |

---

## 12. Scelte, scostamenti, incoerenze, domande

### 12.1 Scelte fatte qui dove la letteratura e DESIGN non decidevano

| # | Scelta | Ragione |
|---|---|---|
| S1 | Due modalità per le etichette di sconfitta non certificate: `indizi` (terminale-indizio) e `certo` (nodo interno) | DESIGN 2.3 vuole gli indizi come guida; DESIGN fase 4 vuole PERDE certificati sugli insiemi, che non possono fermarsi alle etichette di Kingsrow (CERTIFICATI D6, 9.2) |
| S2 | Interi a 64 bit, MAXF = 2^62 distinto da INF = 2^63, somma saturata | Evita il caso di [K10] p. 112 (numeri oltre il valore usato come ∞) e non confonde mai un valore grande con un nodo risolto |
| S3 | ε = 0 nella configurazione di riferimento, parametro razionale | [PL07] §4.1 trova ε = 1/4 su Atari Go e LOA; il guadagno sulla dama è da misurare (DESIGN fase 5); i test girano con più valori |
| S4 | Reinizializzazione a INIZ dei nodi i cui risultati condizionali sono scartati | Analoga alla reinizializzazione delle voci di base di [KM04] p. 647, [K05] p. 47 |
| S5 | Valutazione immediata dei figli come riferimento, differita come alternativa | [S12] §5.2 p. 141 (valutazione immediata) e fig. 5 p. 139 (`IsTerminal` all'ingresso); i terminali scoperti subito dimezzano visite inutili, a costo di una lettura per figlio |
| S6 | Il nodo che esce aperto memorizza i numeri calcolati prima del troncamento | Coerenza con la condizione d'uscita; evita una riselezione immediata senza progresso |
| S7 | Dipendenze esplicite (PEND) invece della soluzione GHI con voci gemelle e simulazione | Nello scenario a un verso (4.1) bastano; producono componenti chiuse da archiviare; [KM04] richiede di tenere tutti i nodi risolti in tabella (p. 649), che con memoria limitata non vale |
| S8 | Guardia di stallo con chiusura esplicita e espansione forzata come garanzia di progresso; TCA come efficienza | Senza un risultato di completezza verificabile per TCA ([K10] p. 113; [S12] §6.3), la garanzia deve venire da un meccanismo dimostrato (4.3.4). La regola "aumentare le soglie quando non si espandono nodi nuovi per un po'" di Nagai ([S12] §6.3, p. 145) è vicina, ma senza dimostrazione |
| S9 | Ipotesi rappresentate da profondità minima più marca di creazione | Minima informazione che rende corretti scarico, abbassamento e troncamento (4.4.3); più precisa di "non memorizzare nulla che tocchi una ripetizione", meno costosa di insiemi espliciti |
| S10 | Voce di tabella da 40 byte con md, lavoro e stato | Campi necessari a TCA (md) e alla sostituzione (lavoro, [S12] §5.1) |
| S11 | Secchi da 4 voci, sostituzione della voce con lavoro minimo, copie d'archivio sacrificate per prime | Schema citato da [S12] §5.1 p. 140; le copie sono ridondanti con l'archivio |
| S12 | Archivio a sole aggiunte durante un lavoro; terminali non archiviati | Politica esplicita e semplice (DESIGN 4.5); i terminali si ricalcolano con una funzione pura |
| S13 | `database nessuno` nei certificati senza `foglia` | Certificati PERDE e certificati senza foglie verificabili senza database; nessun `E_DATABASE` inutile |
| S14 | `tutte` per ogni nodo senza mosse | Non richiede un database dichiarato (`foglia` lo richiede: `E_FOGLIA_SENZA_DATABASE`) |
| S15 | Nessuna canonizzazione dei colori nel risolutore di base | Sezione 7 |
| S16 | Ricerca scritta contro un'interfaccia astratta di istanza | Stessi test del controllore sui grafi a mano, controesempi esatti, oracolo di `ref/` |
| S17 | Ranghi PERDE ricalcolati come altezze all'estrazione | Rende l'estrazione indipendente dall'ordine d'archiviazione e dalle ricerche supplementari (6.5) |

### 12.2 Scostamenti da DESIGN.md e interpretazioni

1. **DESIGN 2.3 e fase 4** indicano TCA come meccanismo di progresso sui cicli. Qui TCA c'è, ma la garanzia di terminazione e completezza viene dalla guardia di stallo con chiusura (4.3), perché il risultato di Franz et al. (revisione, punto 11) non è disponibile e il suo modello (prove ripetute memorizzate) non coincide con questo (prove condizionali scartabili).
2. **DESIGN 4.5**, interfaccia: "PERDE (+ certificato con ranghi se le basi sono valide, altrimenti indizio)" diventa due esiti distinti, `PERDE` e `PERDE_INDIZIO` (2.2), più le modalità di 2.3.
3. **DESIGN 4.3**: "si canonizza la coppia posizione–obiettivo" è letto come "quando si canonizza, si canonizza la coppia". Il risolutore di base non canonizza (sezione 7).
4. **DESIGN 4.2**, `egdb/`: "risoluzione euristica delle posizioni escluse" è ammessa solo come inizializzazione dei numeri, mai come valore terminale (8.2).
5. **DESIGN 4.5**, "lemmi già verificati": il formato del file dei lemmi non era definito; è definito in 2.5.
6. **DESIGN 4.6** (dati per i figli, inizializzazione con un'euristica dichiarata): la parte del lavoratore è 2.6; la scelta dell'euristica nel gestore minimo è "stime del lavoro per i figli esplorati, INIZ per gli altri" (11.3, passo 6).
7. **DESIGN 4.6**, verifica di insiemi candidati con lavori in corso: il gestore minimo verifica solo pacchetti completi, perché `--aperti` e `--registro` non sono implementati in `verify/` (`verify/README.md`).
8. **DESIGN fase 4**, "entrambi gli esiti certificati sugli insiemi": per l'insieme A, i PERDE si ottengono solo in modalità `certo`, espandendo fino alle posizioni senza mosse (come già notato in CERTIFICATI 9.2 punto 3); le quote di 10.8 ne tengono conto.
9. **DESIGN fase 4**, insieme V "posizioni piccole risolte da `retro/`": `retro/` non esiste ancora; la verità viene per ora dall'oracolo di `ref/` sul grafo raggiungibile esplicito (10.2).
10. **DESIGN 4.4 punto 5 e 3.1** (memoria non confinata da PBS): il budget di memoria è dichiarato e controllato dal risolutore stesso (`memoria_dichiarata`, 2.4).

### 12.3 Incoerenze o punti da correggere nei documenti esistenti

1. **DESIGN 8 punto 5 e 9 (punto 11)** sono in tensione: la tabella della revisione accolta dice che Franz et al. hanno dimostrato la completezza di df-pn con TCA, mentre 8.5 la dà ancora da verificare; il testo non è in `papers/`, e [K10] p. 113 e [S12] §6.3 la danno aperta. Va chiarito, e il teorema non va citato finché non è letto.
2. **DESIGN 2.3** dice che le ipotesi "non escono mai dal lavoratore"; **DESIGN 4.5** prevede come estensione lavori con ipotesi esterne. Compatibili, ma CERTIFICATI 4.5 dice che i risultati condizionali non hanno rappresentazione nel formato 1: un'estensione dovrebbe usare certificati NON_PERDE con un'uscita verso il certificato della radice del lavoro (cicli di riferimenti NON_PERDE ammessi, CERTIFICATI 4.4) e la modalità `--aperti`, che oggi non esiste.
3. **DESIGN 4.2** attribuisce a `egdb/` una "risoluzione euristica delle posizioni escluse", che letta alla lettera contraddirebbe DESIGN 2.5 ("le posizioni fuori dominio non sono foglie"). Va precisato come in 12.2 punto 4.
4. **SCANSIONE 5.5**: la premessa `COERENZA` del database 2–8 pezzi è scaricata solo con `COMPLETA_FINO_A 8`; oggi la scansione è completa fino a 5 (`RISULTATI_SCANSIONE.md`). Tutti i certificati con foglie prodotti nella fase 4 avranno premesse non ancora scaricate: va bene per i test, ma il criterio d'uscita della fase 4 non dice se lo richiede.
5. **Convenzioni di colore**: `core` usa `WHITE = 0`, `egdb_raw` usa `Color::Black = 0, White = 1`. Non è un errore, ma è una trappola per l'adattatore (8.2) che i test 8.5 devono coprire.
6. **DESIGN 4.4 punto 5** chiama "da misurare" la condivisione delle pagine; `egdb_raw` non ha cache privata: la proprietà vale per costruzione per i dati mappati, non per eventuali cache future di `egdb/`.

### 12.4 Domande aperte per il coordinatore

| # | Domanda | Proposta |
|---|---|---|
| D1 | Accettare guardia di stallo + chiusura (4.3) come garanzia di progresso, con TCA come efficienza? Procurare e leggere Franz et al. (IJCAI 2022) per capire se TCA da solo basterebbe nel nostro modello? | Sì alla guardia; leggere il lavoro prima della fase 5 |
| D2 | Modo predefinito dei lavori del gestore e uso di `PERDE_INDIZIO` | `indizi`; gli indizi guidano la scelta delle linee, non chiudono mai nulla |
| D3 | Quote minime e budget di 10.8; valori predefiniti di L, Q, ε, archivio | Quelli proposti, da fissare prima delle esecuzioni |
| D4 | Ablazione: basta dichiarare l'identità del database completo, o si vuole il `database_ridotto` di SCANSIONE 5.5 per scaricare le premesse delle foglie piccole con le fette già scansionate? | Identità completa ora; decidere `database_ridotto` insieme alla scansione |
| D5 | Il criterio d'uscita della fase 4 richiede premesse scaricate? | No: richiede `VALIDO` con le premesse stampate e registrate |
| D6 | Estensione con certificati condizionati alla radice del lavoro (12.3 punto 2) | Dopo la fase 5, se le misure mostrano molti `ripetizione_radice` |
| D7 | Politica di eliminazione dell'archivio quando la memoria non basta | Fase 5, con i test di 10.7 |
| D8 | Soglia testo/binario e dimensione massima dei certificati dei figli restituiti con `IGNOTO` | 10^6 record; certificati dei figli entro il budget di estrazione |
| D9 | Il gestore minimo deve gestire due obiettivi nella stessa cartella di stato? | No: una cartella per obiettivo |
| D10 | I `PERDE` in modalità `certo` sulle posizioni con dame sono profondi per natura: senza etichette di sconfitta certificate la prova scende fino a "X senza mosse" (CERTIFICATI 9.2 punto 3), con cammini oltre 10^5 semimosse a 5 pezzi (13, decisione 7) e quote dell'insieme A mancate a k = 5 entro 60 s per lavoro. Come trattarli nel laboratorio (inizializzazione euristica, profondità, budget)? | Non sono sul percorso critico: per il risultato finale di patta servono solo certificati NON_PERDE (DESIGN 2.2); i PERDE in `certo` contano per la diagnosi e per il caso in cui il gioco risulti non patto. Misurare con le esecuzioni dell'insieme A sul cluster prima di decidere |

---

## 13. Errata e decisioni dopo l'implementazione di base

Decisioni del coordinatore (2026-11-13) sui problemi trovati scrivendo e provando `solver/` (risolutore di base, `solver/README.md`). Il testo delle sezioni indicate è già corretto di conseguenza.

| # | Cambiamento | Dove | Ragione |
|---|---|---|---|
| 1 | Il passo a passo del caso 5 di 4.6 è corretto: l'ordine della trappola si presenta solo a un ingresso successivo in b (esempio riprodotto con INIZ casuale); aggiunto il caso 6, grafo obbligatorio per l'abbassamento (C4) | 4.6, 10.4 C3/C4 | Con le soglie di 3.6 il primo ingresso in b esce subito; la mutazione senza abbassamento non fallisce su grafi casuali |
| 2 | Un lemma sulla radice si ignora; la radice si cerca normalmente | 2.5, 3.9 | Un certificato non può avere la radice come uscita (CERTIFICATI 2.5, `E_RADICE_ASSENTE`) |
| 3 | Il padre ricorda per tutta l'attivazione i terminali restituiti dai figli; l'orologio si controlla anche ogni 1024 iterazioni di `MID` e della chiusura; nuovo tetto facoltativo `max_attivazioni` (`--max-attivazioni`, spento) | 2.4, 2.8, 3.7 | Le attivazioni che finiscono su un terminale non espandono e non consumano budget: con tabella minuscola un lavoro faceva 1 114 780 attivazioni per 5 004 espansioni |
| 4 | Tolta da C7 la richiesta "con L = 1 ogni caso passa per la chiusura"; scritto che cosa si garantisce e si controlla | 10.4 C7 | Falsa: la guardia si azzera a ogni prima espansione; sul corpus solo 44 casi su 1 136 |
| 5 | Guardia predefinita L = 10^4 (era 10^6); L e Q sono parametri del laboratorio (fase 5) | 2.8, 4.3.1 | Misura su `B:WK1:B17`: con 10^6 si sprecano 10^6 espansioni per stallo; 10^4 risolve con 32 955 |
| 6 | Con `certifica_perde`, al passaggio a `certo` si eliminano le voci `INDIZIO` della tabella | 2.3 | In `certo` `stato` non deve mai restituire `CONF(indizio)` (3.10) |
| 7 | `max_profondita` resta 10^5; il superamento dà esplicitamente `IGNOTO` con motivo `profondita`; aggiunta la domanda D10 | 3.7, 12.4 | Il limite si raggiunge su finali di dame in modo `certo` (13 lavori su 720 dell'insieme A) |

Inoltre l'eseguibile si chiama `dama_solver` (1.4, 2.8, 11.1).
