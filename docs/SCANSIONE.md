# Scansione di coerenza del database — specifica

Stato: versione 1, fase 3 di `docs/DESIGN.md`. Data: 2026-11-13.

> Nota del 2026-11-23. La scansione effettivamente eseguita ha usato il motore veloce (4.4), che legge il database per una via propria e riconosce prese e mosse semplici con le maschere, non la funzione `foglia` del controllore descritta in 1.1. Che cosa è stato confrontato fra i due, e come, è scritto in `docs/verification/VERIFICATION_GUIDE.md` 3.8 e in `docs/audit/AUDIT_3_database.md` (B2 e Follow-up). Il resto di questo documento è lasciato com'era.

Questa scansione scarica la premessa `PREMESSA COERENZA <tipo> <impronta> obiettivo <X>` di `docs/CERTIFICATI.md` 3.4, l'unica premessa con cui la prova finale (due certificati NON_PERDE) usa il database di Kingsrow. Fa parte della base fidata (DESIGN 2.4). Risponde anche a una domanda aperta: le nostre regole e il database di Kingsrow descrivono lo stesso gioco?

Implementazione: `verify/` (sottocomando `dama_verify scansione`, file `src/scan_*.cpp`, `include/dama_verify/scan.hpp`). Risultati: `docs/RISULTATI_SCANSIONE.md`.

Convenzioni: quelle di CERTIFICATI 0. W = Bianco, B = Nero, X un giocatore, Y il suo avversario. Valori V/P/S per chi muove: **V = vittoria, P = patta, S = sconfitta** (P non vuol dire "perde").

---

## 1. L'enunciato

### 1.1 Oggetti

- **Posizioni**: le posizioni valide di `dv::validate` (DESIGN 2.1). `|q|` è il numero di pezzi di q, `tratto(q)` chi muove.
- **Mosse**: `succ(q)` = `Instance::successors` dell'istanza dama di `verify/` (`make_dama_instance`, `cert_dama.cpp`), cioè `dv::Generator::successors`, il generatore fidato. Nessun'altra fonte di mosse entra nel percorso fidato.

  *Modifica (2026-11-13).* La fonte delle mosse del percorso fidato è **un solo modulo**, il generatore di `verify/` (`src/movegen.cpp`, interfaccia `include/dama_verify/rules.hpp`), che contiene due scritture di parti di REGOLE.md, una accanto all'altra:
  - `dv::Generator::successors` (con `complete_capture_sequences`, `keep_legal`, `apply_capture`, `append_quiet_moves`): la scrittura letterale di REGOLE 3–5 su `Position`;
  - le funzioni sulle maschere (`dv::Masks`, le tre maschere della chiave di 13 byte): `has_capture(q, lato)`, il primo salto di REGOLE 4.1, e `quiet_moves(q)` / `has_quiet_move(q)`, le mosse di REGOLE 3.

  Il motore veloce (sezione 4.4) usa: `succ(q)` = `quiet_moves(q)` se `has_capture(q, tratto(q))` è falso, `Generator::successors(q)` altrimenti; "chi muove ha una presa" e "l'altro avrebbe una presa" (passi 2 e 3 di CERTIFICATI 3.3) = `has_capture`; `succ(q) = ∅` ⇔ nessuna presa e nessuna mossa semplice. Il riferimento usa solo `Generator::successors` (e `complete_capture_sequences` nel predicato `foglia`). Che le due scritture diano la stessa cosa — `has_capture(q, X) ⇔ complete_capture_sequences(q con X al tratto) ≠ ∅`; senza presa, `quiet_moves(q) = Generator::successors(q)` come insiemi, senza ripetizioni — è (i) l'argomento scritto in testa alla sezione "positions as masks" di `movegen.cpp` (le stesse condizioni di `can_jump` per il primo salto e di `append_quiet_moves`, sulla stessa tabella dei vicini), (ii) una prova esaustiva su ogni posizione con 1–4 pezzi di ogni materiale, entrambi i tratti (14,7 milioni di posizioni valide; 5 pezzi sul cluster) e su posizioni casuali da 2 a 24 pezzi (2 milioni in `ctest`, 50 milioni sul cluster): CTest `movegen_masks_symmetry`; (iii) il confronto con i due generatori indipendenti (`core/`, `ref/`) di `scripts/confronta.py`: il comando `dama_verify maschere <fen>` stampa le due prese e le mosse semplici, e lo script le confronta con gli insiemi di successori su cui le tre implementazioni concordano (una presa è un successore con meno pezzi; la presa dell'altro lato si legge dai successori della stessa posizione con l'altro tratto). L'insieme `succ(q)` stampato da `dama_verify succ` non cambia (lo stampa sempre `Generator::successors`).
- **Classificazione** κ(q), nell'ordine del controllore (CERTIFICATI 1.1, 3.3, decisione D3):
  - `SM` (senza mosse) se `succ(q) = ∅`: decide la regola, chi muove perde, il database non si consulta;
  - `F(v)` (foglia valida) se `succ(q) ≠ ∅` e `foglia(q) = FOGLIA(v, ·)`;
  - `NF` (non foglia) altrimenti.

  `foglia(q)` è **la stessa funzione del controllore**: `Instance::leaf` dell'istanza restituita da `cert::make_dama_instance`, cioè `DamaInstance::leaf` di `verify/src/cert_dama.cpp` (passi 2–6 di CERTIFICATI 3.3), sopra il lettore `cert::open_kingsrow2` (adattatore `cert_kingsrow2.cpp` su `egdb_raw/`). Il passo 1 (`succ(q) ≠ ∅` prima di consultare l'oracolo) è fatto dalla scansione esattamente come in `Checker::check_record`: si generano i successori, e solo se non sono vuoti si chiama `leaf`. La funzione `classify` di `scan_core.cpp` fa questo e nient'altro.
- **Etichette**: per κ(q) = `F(v)`, `non_perde_X(q)` come in CERTIFICATI 1.4. **L_X** = { q : κ(q) = `F(v)` e `non_perde_X(q)` }. **L_X^{≤N}** = { q ∈ L_X : |q| ≤ N }.

### 1.2 Lemma 1 (il materiale non cresce)

Per ogni s ∈ succ(q): il numero di pezzi bianchi di s è al più quello di q, e lo stesso per i neri; quindi |s| ≤ |q|.

*Dimostrazione.* REGOLE 3–5: una mossa senza presa sposta un pezzo (e può promuoverlo: il numero di pezzi del colore resta uguale); una presa sposta un pezzo e toglie pezzi avversari. Nessuna mossa aggiunge pezzi. ∎

Quindi l'insieme R(q) delle posizioni raggiungibili da q è finito e contenuto nelle posizioni con al più tanti pezzi per colore quanti ne ha q.

### 1.3 Grafo di espansione e punto fisso

Per s con κ(s) = `NF`:

- **U(s)** è il più piccolo insieme che contiene s e, per ogni u ∈ U(s) e t ∈ succ(u) con κ(t) = `NF`, contiene t. È finito (U(s) ⊆ R(s)).
- Il **grafo di espansione H(s)** ha per nodi interni U(s) e per nodi terminali i successori di nodi di U(s) che non sono in U(s), cioè quelli con κ ∈ {`SM`, `F(v)`}.
- Per un giocatore X e un insieme Z ⊆ U(s), un nodo t è **buono rispetto a Z** se:
  - κ(t) = `SM` e `tratto(t) ≠ X` (Y è al tratto senza mosse);
  - κ(t) = `F(v)` e `non_perde_X(t)` (etichetta del database, letta con la stessa funzione del controllore);
  - κ(t) = `NF` e t ∈ Z.
- **Φ_X(Z)** = { u ∈ U(s) : (tratto(u) = X e almeno un t ∈ succ(u) è buono rispetto a Z) oppure (tratto(u) = Y e ogni t ∈ succ(u) è buono rispetto a Z) }.
- Φ_X è monotona sul reticolo finito dei sottoinsiemi di U(s). **Z_X(s)** è il suo **massimo punto fisso** (l'unione di tutti gli Z con Z ⊆ Φ_X(Z)).
- **NL_X(s)** ⇔ s ∈ Z_X(s).

Il massimo punto fisso è quello giusto per "X non perde": una partita infinita è patta (DESIGN 2.1), quindi un ciclo tra posizioni escluse da cui l'avversario non può uscire verso una sconfitta di X va accettato. Un minimo punto fisso lo rifiuterebbe. I cicli tra posizioni `NF` esistono davvero: mosse tranquille tra posizioni in cui l'altro giocatore avrebbe una presa (CERTIFICATI 3.3 passo 3), senza che nessuno sia costretto a prendere. Le posizioni `NF` di U(s) hanno tutte mosse (per definizione di `NF`), quindi nessuna è terminale per regola.

**Lemma 2 (località).** Se u ∈ U(s), allora U(u) ⊆ U(s) e Z_X(u) = Z_X(s) ∩ U(u).

*Dimostrazione.* U(u) ⊆ U(s) per minimalità. U(u) è chiuso in avanti dentro U(s): i successori di un nodo di U(u) stanno in U(u) o sono terminali. Quindi la condizione di Φ_X per un nodo di U(u) dipende solo da Z ∩ U(u). (⊇) Z_X(s) ∩ U(u) è un post-punto fisso di Φ_X su U(u), quindi è contenuto in Z_X(u). (⊆) Z_X(s) ∪ Z_X(u) è un post-punto fisso di Φ_X su U(s) (ogni nodo di Z_X(u) soddisfa la sua condizione con buono rispetto a Z_X(u), quindi anche rispetto all'unione, per monotonia), quindi Z_X(u) ⊆ Z_X(s). ∎

Il lemma 2 dice che NL_X(u) non dipende da quale espansione ha incontrato u. Per questo i risultati si possono **memorizzare** e riusare tra foglie diverse e tra thread diversi (2.4).

### 1.4 Il controllo per posizione

Per ogni q ∈ L_X la condizione **C_X(q)** è: chiamando **ok_X(s)**, per s ∈ succ(q),

- κ(s) = `SM`: `tratto(s) ≠ X`;
- κ(s) = `F(v)`: `non_perde_X(s)`;
- κ(s) = `NF`: NL_X(s);

vale
- se `tratto(q) = X`: esiste s ∈ succ(q) con ok_X(s);
- se `tratto(q) = Y`: ok_X(s) per ogni s ∈ succ(q).

(`succ(q) ≠ ∅` è già garantito da κ(q) = `F(v)`.)

### 1.5 Teorema

**Ipotesi.**

- (H1) Il generatore di `verify/` realizza le regole di `docs/REGOLE.md` (base fidata, DESIGN 2.4). *Modifica (2026-11-13):* "il generatore" è il modulo `movegen.cpp` di 1.1: `Generator::successors` e le funzioni sulle maschere `has_capture`, `quiet_moves`, `has_quiet_move`, con i controlli incrociati elencati in 1.1.
- (H2) `foglia` è il predicato del controllore dei certificati, sullo stesso lettore: stessa funzione (1.1) e stessa identità del database (`kingsrow2 <impronta del manifesto>`), su una cartella in cui `egdb_tool verifica` è passato (CRC e decodifica completa, `egdb_raw/README.md`).
- (H3) L'enumerazione è completa: ogni posizione valida q con 1–5 pezzi per colore e |q| ≤ N compare nella scansione (sezione 4).
- (H4) Per ogni X e ogni q ∈ L_X^{≤N} il controllo C_X(q) è stato eseguito e vale, cioè ogni rapporto di fetta con al più N pezzi è `COMPLETA` con `violazioni W 0 B 0` (sezione 5).

**Enunciato.** Sotto (H1)–(H4), per ciascun giocatore X esiste un insieme S_X ⊇ L_X^{≤N} chiuso nel senso di DESIGN 2.2 **senza usare il database** (solo i casi "tocca a X e una mossa porta in S_X" e "tocca a Y e tutte le mosse portano in S_X, anche nessuna"). Quindi da ogni posizione di L_X^{≤N} il giocatore X ha una strategia che evita la sconfitta: **ogni foglia valida con al più N pezzi etichettata "X non perde" non è persa per X.**

*Dimostrazione.* Siano

- W_X = { u : κ(u) = `NF`, |u| ≤ N, NL_X(u) };
- E_X = { u : κ(u) = `SM`, `tratto(u) ≠ X`, |u| ≤ N } (Y al tratto senza mosse);
- S_X = L_X^{≤N} ∪ W_X ∪ E_X.

Si mostra che ogni u ∈ S_X soddisfa la condizione di chiusura.

1. u ∈ L_X^{≤N}. Vale C_X(u). Per s ∈ succ(u) si ha |s| ≤ N (lemma 1), e ok_X(s) implica s ∈ S_X: se κ(s) = `SM`, s ∈ E_X; se `F(v)`, s ∈ L_X^{≤N}; se `NF`, s ∈ Z_X(s), cioè s ∈ W_X. Quindi se tocca a X c'è un successore in S_X (e `succ(u) ≠ ∅`), se tocca a Y tutti i successori sono in S_X.
2. u ∈ W_X. u ∈ Z_X(u) = Φ_X(Z_X(u)). Un successore t buono rispetto a Z_X(u) è in S_X: se `SM` o `F` come al punto 1; se `NF`, t ∈ Z_X(u) ∩ U(t) = Z_X(t) (lemma 2), quindi t ∈ W_X. La condizione di Φ_X dà la chiusura; se tocca a X, `succ(u) ≠ ∅` perché κ(u) = `NF`.
3. u ∈ E_X: tocca a Y e non ha mosse; la condizione su "tutte le mosse" è vuota.

Strategia di X: da una posizione di S_X in cui tocca a lui, giocare una mossa che resta in S_X. Per i punti 1–3 la partita resta in S_X qualunque cosa giochi Y, e X non è mai al tratto senza mosse (ogni nodo di S_X in cui tocca a X ha successori). Una partita finita termina con un giocatore al tratto senza mosse, che quindi è Y; una partita infinita è patta. ∎

**Corollario (uso nella prova).** In CERTIFICATI 2.4 e 4.3, la "strategia di non sconfitta garantita dalla premessa di coerenza" in una `foglia` NON_PERDE con al più N pezzi è la strategia di S_X: X, arrivato in una foglia, smette di seguire il certificato e resta in S_X. S_X è chiuso da solo, quindi non serve tornare nel certificato. `PREMESSA COERENZA kingsrow2 <h> obiettivo X` è scaricata per tutte le foglie del database identificato da h se N è il numero massimo di pezzi di quel database (8 per i file 2–8, 10 per il database completo): si veda 5.5.

### 1.6 Che cosa la scansione non dimostra

- Non dimostra che le etichette V/S siano vittorie e sconfitte vere (DESIGN 2.5). Non serve: la prova usa solo "X non perde" (CERTIFICATI 3.4, D6).
- Non dimostra che il database sia completo: una patta etichettata come vittoria di uno dei due toglie all'altro la sua foglia "non perde", ma non rende falso niente (2.5).
- Non usa la simmetria dei colori: le due orientazioni di ogni materiale e i due tratti si scansionano separatamente (DESIGN 4.3, CERTIFICATI D15). *Modifica (2026-11-13):* è ancora il modo predefinito; con l'opzione `esegui --simmetria` la scansione può ricavare il rapporto di una fetta da quello della fetta speculare, sotto le ipotesi del lemma 3 (1.7), e i rapporti dicono quali sono ricavati.

### 1.7 Simmetria dei colori (facoltativa) — *Modifica (2026-11-13)*

**T.** Per una posizione q, T(q) è q ruotata di 180° (la casella n va in 33 − n) con i colori dei pezzi scambiati (pedina bianca ↔ pedina nera, dama bianca ↔ dama nera) e il tratto scambiato (DESIGN 4.3). T(T(q)) = q. T manda una posizione valida in una valida (una pedina bianca su 1–4 diventa una pedina nera su 29–32) e manda le posizioni del materiale M = (wm, wk, bm, bk) con il tratto X nelle posizioni di M' = (bm, bk, wm, wk) con il tratto X̄ (l'altro giocatore): è una biiezione tra le due. Sulle maschere T è l'inversione dei 32 bit (bit i → bit 31 − i) con bianchi e neri scambiati, nell'ordine di bit di `verify/` come in quello di `egdb_raw` (FORMATO 3.1: la casella n è il bit 4r + (3 − c), e 33 − n ha r' = 7 − r, c' = 3 − c, cioè il bit 31 − (4r + 3 − c)).

**Ipotesi.**

- (S1) `succ(T(q)) = T(succ(q))` per ogni posizione valida q, come insiemi, dove `succ` è quello di 1.1 (sia `Generator::successors` sia le funzioni sulle maschere); e `has_capture(T(q), X̄) = has_capture(q, X)`.
- (S2) Il lettore: `copre(M', X̄) = copre(M, X)` e, per q coperta, `valore(T(q)) = valore(q)` (il valore è per chi muove).

**Lemma 3.** Sotto (S1)–(S2), per ogni posizione valida q:

(a) κ(T(q)) = κ(q): stesso tipo, stesso valore, stesso motivo;
(b) se κ(q) = `NF`: U(T(q)) = T(U(q)), H(T(q)) = T(H(q)), NL_X̄(T(q)) ⇔ NL_X(q) per X = W, B, e il valore esatto di 3.2 (per chi muove) è lo stesso;
(c) se κ(q) = `F(v)`: `non_perde_X̄(T(q)) ⇔ non_perde_X(q)`, C_X̄(T(q)) ⇔ C_X(q), e il valore ricalcolato di 3.1 è lo stesso.

*Dimostrazione.* (a) κ si calcola da: `succ(q) = ∅` (invariante per (S1)); presa di chi muove e presa dell'altro (S1: `has_capture` scambia i lati come T scambia il tratto); "un colore senza pezzi" (T scambia i colori, la disgiunzione è invariante); `copre` e `valore` (S2). (b) U è definito da `succ` e κ, che commutano con T; per Z ⊆ U(q), un nodo t è buono per X rispetto a Z se e solo se T(t) è buono per X̄ rispetto a T(Z): per `SM`, `tratto(T(t)) ≠ X̄` ⇔ `tratto(t) ≠ X`; per `F(v)`, `non_perde_X̄(T(t)) ⇔ non_perde_X(t)` perché v è lo stesso e il tratto è scambiato (CERTIFICATI 1.4 dipende solo da chi muove e da v); per `NF`, t ∈ Z ⇔ T(t) ∈ T(Z). Quindi Φ_X̄(T(Z)) = T(Φ_X(Z)) e i massimi punti fissi si corrispondono; lo stesso per gli attrattori di 3.2, quindi per il valore esatto. (c) Dalle definizioni di 1.4 e 3.1 con (a), (b) e `succ(T(q)) = T(succ(q))`. ∎

**Che cosa segue per i rapporti.** Coppia speculare M ≠ M' (scansionata M, ricavata M', modo `coppia`):

| campo di M' | da M |
|---|---|
| `posizioni`, `senza_mosse`, `foglie`, `escluse_*` | gli stessi numeri con W e B scambiati (le posizioni di M' col Bianco al tratto sono le T-immagini di quelle di M col Nero al tratto) |
| `attese` | ricalcolate con la formula del database (4.3); devono essere quelle di M scambiate, e il conteggio si ricontrolla |
| `valori_W`, `valori_B` | `valori_B` e `valori_W` di M (il valore è per chi muove) |
| `etichette_non_perde`, `violazioni` | quelle di M con W e B scambiati (lemma 3 (c)) |
| `discordanze_normativa` | lo stesso numero |
| `collocazioni`, `collocazioni_non_valide`, `errori_indice` | gli stessi (T è una biiezione tra le collocazioni, valide con valide; l'enumerazione di M copre M' attraverso T, si veda (H3) sotto) |
| `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4` | **non si ricavano** (la lettura alternativa di R4 non è fidata e la sua simmetria non è enunciata): la simmetria richiede il diagnostico spento e questi campi valgono 0, come col diagnostico spento (5.1 (b)) |
| `espansioni_*`, `secondi`, `thread`, `eseguibile` | statistiche e identità, copiate |
| righe d'esempio | `violazione X̄ T(q) v` per ogni `violazione X q v` di M, `discordanza normativa T(q) v r` per ogni `discordanza normativa q v r`; **nell'ordine di M'** (indice proprio di T(q) in M', tratto): la scansione di M tiene per ogni evento anche la riga speculare con la sua chiave in M', e il rapporto di M' riporta le prime `--esempi` in quell'ordine, esattamente le righe di una scansione di M' |
| `origine derivata <M> <impronta del rapporto di M>` | riga in più, solo nei rapporti ricavati (5.1) |

Fetta speculare a se stessa M = M' (wm = bm, wk = bk; per esempio 2222, 3232, 2323; modo `meta`): T manda le posizioni col Bianco al tratto in quelle col Nero al tratto della stessa fetta. Si scansiona solo il tratto del Bianco; per il Nero: `posizioni`, `senza_mosse`, `foglie`, `escluse_*`, `valori` uguali a quelli del Bianco; `etichette_non_perde W` = `etichette_non_perde B` = (somma delle due sulla metà scansionata), lo stesso per `violazioni`; `discordanze_normativa` e `errori_indice` raddoppiano; le righe d'esempio sono quelle degli eventi della metà scansionata e delle loro T-immagini, insieme, nell'ordine di 5.1; riga `origine derivata_meta B`.

**Perché il teorema resta vero.** (H3) per M': ogni posizione di M' è T di una posizione di M, enumerata nella scansione di M (per la metà ricavata di una fetta speculare a se stessa: T di una posizione della metà scansionata). (H4) per M': per q' ∈ L_X ∩ M', T(q') ∈ L_X̄ ∩ M e C_X̄(T(q')) è stato eseguito e vale (violazioni 0), quindi C_X(q') vale per il lemma 3 (c). Quindi l'enunciato di 1.5 vale con (H4) letta così: ogni rapporto di fetta con al più N pezzi è `COMPLETA` con `violazioni W 0 B 0`, scansionato oppure ricavato da un rapporto scansionato con il lemma 3, e (S1)–(S2) valgono.

**Argomento dal codice per (S1)** (letto, non solo provato):

- la tabella dei vicini (REGOLE 2.3) soddisfa `neighbour(33 − n, d̄) = 33 − neighbour(n, d)` con d̄ la direzione opposta (su-sinistra ↔ giù-destra, su-destra ↔ giù-sinistra), 0 ↔ 0: è una proprietà di una tabella finita, controllata su tutte le 128 voci (`verify_movegen_tests`, quindi dimostrata);
- `may_go`: la pedina bianca va su (SS, SD), la nera giù (GS, GD), la dama ovunque: scambiando colore e invertendo le direzioni si passa dall'una all'altra; le righe di promozione 1–4 (Bianco) e 29–32 (Nero) sono l'una l'immagine dell'altra (33 − n); `validate` è simmetrico per la stessa ragione;
- `PieceCaptureSearch::can_jump`: le condizioni (direzione ammessa, vicino e casella dopo sulla scacchiera, pezzo avversario non ancora preso, una pedina non prende una dama, arrivo libero o casella d'origine) sono invarianti per T; quindi le sequenze complete di T(q) sono le T-immagini di quelle di q, e la chiave K = (N, Q, D, V) di REGOLE 5.1 è invariante (T conserva pedine e dame e l'ordine dei pezzi presi); `keep_legal` sceglie quindi le sequenze corrispondenti; `apply_capture` e il raggruppamento per posizione risultante commutano con T;
- `append_quiet_moves`, `has_capture` e `quiet_moves` sulle maschere: le stesse direzioni (`first_dir`, `last_dir` sono `may_go`), la stessa tabella, le stesse righe di promozione.

**Argomento dal codice per (S2)** (letto): `egdb_raw::Database::lookup(p)` (FORMATO 3.3, 8) normalizza: `needs_reversal(m, c)` è vero se il Bianco ha più pezzi, o tanti quanti e più dame, o il materiale è speculare a se stesso e tocca al Bianco; per una coppia (p, T(p)) con M ≠ M' esattamente uno dei due ha bisogno dell'inversione (se il Bianco ha più pezzi in M, il Nero ne ha di più in M'; a parità di pezzi e dame diverse, idem con le dame; a materiale identico, conta solo il tratto, che T scambia), e l'inversione di quello (rotazione `rev32` e scambio dei colori, FORMATO 3.3) dà esattamente l'altro: quindi i due leggono la stessa (fetta normalizzata, colore, indice) e danno lo stesso `Result`. Le risposte senza lettura (un colore senza pezzi: vince chi muove se è l'altro ad averne zero) e la copertura (`coverage`: stessi conteggi per lato scambiati, stessa fetta normalizzata) sono simmetriche nello stesso modo. `FastReader::locate` prende le stesse decisioni. L'adattatore `kingsrow2` (V/P/S per chi muove) e la tabella `copre` del motore veloce non distinguono i colori se non attraverso il materiale e il tratto, che T scambia insieme.

**Che cosa è solo provato.** Che il codice compilato faccia quello che l'argomento legge: (S1) su ogni posizione con 1–4 pezzi (CTest `movegen_masks_symmetry`), con 5 pezzi e su 50 milioni di posizioni casuali (cluster, `verify_movegen_tests cinque`); (S2) su ogni posizione con 2–4 pezzi e su 5 milioni di posizioni casuali fino al massimo caricato, sia `Database::lookup` sia `FastReader` (CTest `egdb_fast_paths_database`; sul cluster anche con il database completo fino a 10 pezzi); il lemma nel suo insieme: "rapporto ricavato = rapporto scansionato" su ogni coppia e ogni fetta speculare a se stessa fino a 4 pezzi (CTest `scan_engines_database`, anche in unità), su tutte le 70 fette da 6 pezzi e sulle fette da 7 pezzi memorizzate (cluster, rapporti scansionati per intero confrontati con quelli ricavati), e con una tabella finta con bugie simmetriche (uguali) e con una bugia asimmetrica (diversi: la prova si accorge della differenza). `riepilogo --accetta-derivate` ricontrolla ogni rapporto ricavato contro la sua sorgente, campo per campo (5.3).

**Uso.** Il modo pieno resta il predefinito finché il coordinatore non decide altrimenti. `esegui --simmetria`: le fette speculari a se stesse col modo `meta`; ogni coppia con il modo `coppia` sul membro di nome minore (se uno dei due rapporti c'è già, l'altro si scansiona per intero). `riepilogo` rifiuta i rapporti ricavati se non riceve `--accetta-derivate`.

---

## 2. Il controllo di sicurezza (parte fidata)

### 2.1 Che cosa si calcola per ogni foglia

Per ogni posizione q della fetta con κ(q) = `F(v)` (sezione 4 per l'enumerazione):

1. `succ(q)` con il generatore fidato;
2. per ogni s ∈ succ(q): κ(s) con `classify` (2.2); se κ(s) = `NF`, NL_W(s) e NL_B(s) con l'espansione (2.3);
3. per X = W e X = B: se `non_perde_X(q)`, controllo C_X(q) (1.4). Se fallisce: **violazione di sicurezza per X in q**.

La funzione è `check_leaf` di `scan_core.cpp`. Il giudizio "senza mosse" viene sempre dalla regola, mai dal database: `classify` restituisce `SM` prima di chiamare `leaf`, e una foglia ha sempre mosse.

### 2.2 Classificazione

`classify(inst, q)` = `inst.successors(q)`; se vuoto `SM`; altrimenti `inst.leaf(q)` e, se è `FOGLIA(v)`, `F(v)`, altrimenti `NF` con il motivo del primo passo fallito di CERTIFICATI 3.3 (`presa_al_tratto`, `presa_avversaria`, `senza_pezzi`, `non_coperta`, `sconosciuto`; `altro` solo nei grafi astratti dei test). I motivi servono solo ai conteggi del rapporto. Il motivo si ricava dal testo restituito da `DamaInstance::leaf`; un testo non riconosciuto diventa `altro`, che nel database reale deve valere 0.

Le classificazioni delle posizioni della fetta in esame si calcolano una volta (fase 1) e si conservano in una tabella (un byte per collocazione e per tratto); le altre (materiale diverso, dopo una promozione o una presa) si calcolano al momento, con una memoria limitata. Entrambe sono `classify`, solo memorizzata: una funzione pura si può memorizzare senza cambiarne il valore.

### 2.3 Espansione delle posizioni escluse

`Expander::solve(s)` per κ(s) = `NF` (`scan_core.cpp`):

1. **Costruzione di H(s)** in ampiezza: si parte da s; per ogni nodo interno si generano i successori; ogni successore si classifica: `SM` e `F(v)` sono terminali con il loro valore (NL_W, NL_B dalla regola o dall'etichetta); `NF` già risolto (memoria, 2.4) è terminale con il suo risultato; `NF` nuovo diventa interno e si espande.
2. **Massimo punto fisso** per X = W e X = B: si parte da Z = U(s) e si tolgono i nodi che violano la condizione di Φ_X finché non ce ne sono più. Con contatori: per un nodo di X il numero di successori buoni (si decrementa quando un successore esce da Z; il nodo esce a 0); per un nodo di Y il numero di successori non buoni (il nodo esce appena è positivo). Correttezza: (a) l'insieme che resta è un post-punto fisso (nessun nodo rimasto viola la condizione), quindi è contenuto nel massimo punto fisso; (b) per induzione sull'ordine di rimozione, ogni nodo tolto viola la condizione rispetto a un insieme che contiene il massimo punto fisso, quindi (monotonia) non vi appartiene. Quindi l'insieme finale è esattamente Z_X(s).
3. **Limite esplicito.** Se U(s) supera `--limite-espansione` nodi interni (predefinito 2 000 000) la scansione si ferma con un errore: la fetta è `FALLITA` con il motivo, mai troncata in silenzio e mai contata come controllata.
4. Il risultato di ogni nodo interno di H(s) si memorizza (2.4).

**Materiale non coperto.** Per il lemma 1, ogni nodo di H(s) ha per ciascun colore al più i pezzi della foglia q da cui si è partiti: al più 5 per colore e al più |q| ≤ N in tutto. Con N non oltre il massimo caricato, il materiale di ogni nodo con almeno un pezzo per colore è coperto (CERTIFICATI 3.2, `egdb_raw` `coverage`); un nodo con un colore senza pezzi non è foglia (passo 4) e, se tocca a quel colore, non ha mosse (`SM`). Più di 5 pezzi per colore non possono comparire partendo da al più 5. Se comunque comparisse un nodo `NF` con motivo `non_coperta` o `sconosciuto` (non succede fino a 8 pezzi: nessuna fetta ha un solo colore e nessun valore è sconosciuto, FORMATO_EGDB 0.1), si espande come gli altri (l'espansione con le regole è sempre corretta, CERTIFICATI 2.5) e si conta nel campo `non_coperti` del rapporto; resta soggetto al limite del punto 3.

### 2.4 Memoria dei risultati e thread

Per il lemma 2 il risultato NL_W, NL_B (e il valore esatto di 3.2) di un nodo `NF` è lo stesso in ogni grafo di espansione che lo contiene. Si conserva:

- per le posizioni della fetta in esame, in una tabella condivisa tra i thread (un byte per collocazione e tratto, scritto e letto con operazioni atomiche; due thread che risolvono lo stesso nodo scrivono lo stesso byte);
- per le altre, in una tabella hash per thread, svuotata quando è piena.

Una memoria può dimenticare, mai sbagliare. Un nodo trovato in memoria durante la costruzione di H(s) diventa terminale con il suo risultato esatto: il punto fisso su H(s) con quei terminali coincide con quello su H(s) senza memoria (lemma 2 applicato al nodo memorizzato).

Caso trattato esplicitamente: con la tabella condivisa, un altro thread può registrare s stesso tra la prima consultazione e la costruzione del grafo. Allora s entra nel grafo come terminale, e `solve` restituisce quel risultato. (Una prima versione restituiva in quel caso "perso per entrambi": l'errore è comparso solo con 8 thread, 3 violazioni W e 2 B su una fetta da 4 pezzi, ed è coperto da un test, 7.)

### 2.5 La coppia vinta/persa che in realtà è patta

Esempio (CERTIFICATI G04): p con il Bianco al tratto, unica mossa verso q; q con il Nero al tratto, unica mossa verso p; il database dice p = S, q = V. Il valore vero è patta (partita infinita).

- Etichette "W non perde": nessuna (p: tocca a W ed è S; q: tocca a B ed è V). Non c'è niente da controllare per X = W.
- Etichette "B non perde": p (tocca a W, S) e q (tocca a B, V). C_B(q): tocca a B, il successore p è "B non perde": vale. C_B(p): tocca a W, l'unico successore q è "B non perde": vale.

Quindi la scansione accetta queste etichette, e il diagnostico di 3 non le segnala (il minimax locale di ciascuna dai valori memorizzati dell'altra coincide). Va bene così:

- "B non perde" in p e q è **vero** (la patta non è una sconfitta di B): la parte di etichette che la prova usa è corretta.
- "W vince" in q e "W non perde" mancante sono falsi o incompleti, ma la prova non usa mai un'etichetta di vittoria o di sconfitta come terminale (CERTIFICATI D6: `sconfitta_certificata` è sempre falso per Kingsrow). Il danno possibile è solo di completezza: un certificato NON_PERDE per W non può fermarsi in p o q e deve espandere.

In generale: una violazione di sicurezza richiede che un'etichetta "X non perde" sia contraddetta dalle mosse; un errore che scambia patte per vittorie di uno dei due rende le etichette più **prudenti** per l'altro, non più ottimiste. Per scoprire coppie di questo tipo serve un controllo globale (retrograda completa, `retro/`, DESIGN 4.4), non locale.

---

## 3. Il controllo diagnostico (non serve al teorema)

### 3.1 Che cosa controlla

Per ogni foglia q con valore memorizzato v si ricalcola il valore dai successori:

- s con κ(s) = `SM`: S per chi muove in s;
- s con κ(s) = `F(w)`: w (valore memorizzato di s);
- s con κ(s) = `NF`: valore esatto su H(s) (3.2).

Valore ricalcolato di q = il migliore, dal punto di vista di chi muove in q, tra i valori dei successori visti da lui (V > P > S). Se è diverso da v: **discordanza diagnostica**. Le discordanze si contano e si riportano a parte; non sono violazioni.

### 3.2 Valore esatto sul grafo di espansione

Su H(s), con i terminali come sopra, per P ∈ {W, B} l'**attrattore** A_P è il minimo punto fisso di

  Ψ_P(A) = { u interno : (tratto(u) = P e qualche successore è in A o è un terminale vinto da P) oppure (tratto(u) ≠ P e ogni successore è in A o è un terminale vinto da P) },

calcolato in avanti con contatori. Valore di u: V per chi muove se u ∈ A_{tratto(u)}, S se u ∈ A_{avversario}, P altrimenti (partita infinita).

Dualità (determinazione dei giochi di raggiungibilità finiti): NL_X = complemento di A_Y su ogni nodo interno. Il codice lo verifica su ogni nodo risolto: un disaccordo tra il punto fisso massimo di 2.3 e l'attrattore è un errore interno che ferma la fetta (`FALLITA`). È un controllo incrociato gratuito dei due calcoli.

### 3.3 Relazione con le violazioni

Ogni violazione di sicurezza è anche una discordanza. Se q ∈ L_X e tocca a X, C_X(q) falso vuol dire che nessun successore è ok_X, cioè (dualità) ognuno è vinto da Y: il ricalcolo dà S, mentre v ∈ {V, P}. Se tocca a Y, un successore non ok_X è vinto da Y: il ricalcolo dà V per Y, mentre v ∈ {P, S}. Il contrario non vale. Caso per caso (memorizzato → ricalcolato, per chi muove): V→S, P→V, P→S, S→V sono violazioni (rispettivamente per chi muove, per l'altro, per chi muove, per l'altro); V→P e S→P no. Le discordanze senza violazione sono quindi esattamente quelle in cui il database dichiara una vittoria (di chi muove o dell'altro) e il ricalcolo dà patta: etichette di vittoria ottimiste, che la prova non usa (2.5).

### 3.4 A che cosa serve

Se il database e le nostre regole descrivono lo stesso gioco, sul dominio memorizzato i valori sono un punto fisso del minimax con le nostre mosse: zero discordanze. Una discordanza indica una differenza di regole, un errore del lettore o dei dati. Il diagnostico con la lettura alternativa di R4 (sezione 6) usa la stessa funzione con un altro generatore di mosse.

---

## 4. Enumerazione delle posizioni

### 4.1 Fette

Una **fetta** è un materiale (pedine bianche, dame bianche, pedine nere, dame nere) = (wm, wk, bm, bk), **non normalizzato**, con entrambi i tratti. Si scansionano tutte le fette con 1–5 pezzi per colore: le altre non contengono foglie valide (passi 4 e 5 di CERTIFICATI 3.3). Numero di fette: 4 (2 pezzi), 12 (3), 25 (4), 44 (5), 70 (6).

### 4.2 Collocazioni, indipendenti dall'indice del database

Con n = |M| pezzi:

- un insieme di n caselle occupate (combinazione di {1..32}), enumerate in ordine colessicografico a partire dalla prima (1, 2, …, n) con la funzione "combinazione successiva";
- per ogni combinazione, una **parola** di n tipi di pezzo lungo le caselle in ordine crescente, con le molteplicità (wm, wk, bm, bk), enumerate in ordine lessicografico con `std::next_permutation` dalla parola ordinata.

Ogni coppia (combinazione, parola) dà una collocazione, e ogni collocazione del materiale M nasce da esattamente una coppia: è una biiezione. Le collocazioni sono C(32, n) · n!/(wm! wk! bm! bk!) per tratto. Una collocazione con una pedina sulla propria riga di promozione non è una posizione valida (`dv::validate`) e si conta come `collocazioni_non_valide`.

Indice proprio = (rango colessicografico della combinazione) · (numero di parole) + (rango lessicografico della parola). Serve solo a indirizzare le tabelle della fetta; non serve a enumerare. Per ogni posizione enumerata si controlla che l'indice calcolato dalla posizione (`Placement::rank`) e quello calcolato dalla chiave a 13 byte (`rank_masks`) coincidano con il contatore dell'enumerazione: ogni differenza si conta in `errori_indice`, e la fetta con errori è `FALLITA`.

Nessuna parte dell'enumerazione usa la funzione indice del database (FORMATO_EGDB 4). Un errore in quella funzione può solo far leggere un valore sbagliato, che i controlli di 2 e 3 trattano come qualsiasi altra etichetta sbagliata; non può nascondere posizioni.

*Modifica (2026-11-13): enumerazione del motore veloce per configurazione delle pedine.* L'enumerazione e l'indice dei due paragrafi precedenti restano quelli del motore di riferimento, e l'**indice proprio** resta quello che fissa l'ordine delle righe d'esempio (5.1). Il motore veloce enumera invece le collocazioni **per configurazione delle pedine** (`fast::MenKings`, `scan_fast.cpp`), perché le finestre e le unità (4.4, 5.2) siano intervalli di configurazioni:

- *configurazione delle pedine*: l'insieme delle m = wm + bm caselle con una pedina (combinazione di {1..32}, rango colessicografico) e la parola dei colori delle pedine lungo quelle caselle in ordine crescente (pedina bianca prima della nera, rango lessicografico): rango delle pedine = rango dell'insieme · C(m, wm) + rango della parola;
- *disposizione delle dame*: l'insieme delle k = wk + bk caselle con una dama, numerate tra le 32 − m caselle senza pedine (rango colessicografico), e la parola dei loro colori: rango delle dame = rango dell'insieme · C(k, wk) + rango della parola;
- **indice per pedine** = rango delle pedine · (C(32 − m, k) · C(k, wk)) + rango delle dame, in [0, C(32, m) · C(m, wm) · C(32 − m, k) · C(k, wk)). Il prodotto è uguale a C(32, n) · n!/(wm! wk! bm! bk!), il numero delle collocazioni di 4.2; il motore lo controlla per ogni materiale.

L'enumerazione percorre un intervallo di indici in ordine (configurazioni delle pedine una dopo l'altra con "parola successiva", poi "combinazione successiva"; dentro una configurazione, le disposizioni delle dame nello stesso modo); per ogni collocazione valida calcola l'indice per pedine **dalla posizione** (`MenKings::index`, dalle sole maschere) e lo confronta con il contatore: ogni differenza conta in `errori_indice` (due per tratto, come i due controlli del riferimento), e una fetta con errori è `FALLITA`. Una configurazione con una pedina sulla propria riga di promozione dà solo collocazioni non valide (le dame possono stare ovunque) e si conta in `collocazioni_non_valide` senza costruirne le posizioni.

**Perché l'enumerazione è completa.** Le unità di una fetta coprono esattamente [0, numero delle collocazioni) (5.2: lo controlla la composizione); ogni unità visita ogni contatore del suo intervallo una volta e produce una posizione con il materiale della fetta; l'indice calcolato dalla posizione è uguale al contatore, quindi due contatori diversi danno posizioni diverse (se fossero uguali, i loro indici sarebbero uguali). Si ottengono così tante collocazioni distinte del materiale quante sono le collocazioni del materiale: tutte. Il resto è come in 4.2–4.3: le non valide si contano, le valide si confrontano per numero con `slice_size` per tratto. Le prove (`scan_tests`) controllano inoltre che l'indice per pedine sia una biiezione su ogni collocazione delle fette da 2–4 pezzi e che le funzioni inverse (`MenKings::men`, `kings`) diano la posizione su 300 000 posizioni casuali di ogni materiale fino a 12 pezzi; un errore di enumerazione si vede comunque come `errori_indice` (è successo durante lo sviluppo: il rapporto era `FALLITA`).

**Che cosa non cambia nel rapporto.** I campi sono somme su posizioni (o foglie) di quantità che dipendono solo dalla posizione: non dipendono dall'ordine di enumerazione. Le righe d'esempio sono scelte per (indice proprio di 4.2, tratto), calcolato con `Placement::rank_masks` per ogni posizione che dà un esempio, quindi sono le stesse in qualunque ordine si enumeri. Il rapporto composto è quindi quello del riferimento, campo per campo (salvo le statistiche): lo provano `scan_engines_database` e il confronto con i rapporti memorizzati (7).

### 4.3 Controllo dei conteggi

Per ogni fetta e tratto, il numero di posizioni valide enumerate deve essere uguale alla dimensione della fetta del database corrispondente: `slice_size(normalized_material(M, tratto))` di `egdb_raw::format` (FORMATO_EGDB 3.3, 4.3; la normalizzazione è una biiezione tra posizioni con materiale M e tratto t e posizioni della fetta normalizzata). Se differisce, la fetta è `FALLITA`. È un confronto tra due conteggi indipendenti: il nostro per enumerazione, quello del database per formula.

### 4.4 Fasi e risorse

- **Fase 1**: classificazione di ogni posizione della fetta (tabella da 1 byte per collocazione e tratto).
- **Fase 2**: controllo di ogni foglia (2 e 3).

Le collocazioni si dividono in blocchi di combinazioni distribuiti dinamicamente tra i thread. Memoria: 2 tabelle di classificazione e 2 (4 con il diagnostico R4) di risultati, un byte per collocazione e tratto; per 6 pezzi la fetta più grande ha 906 192 · 180 = 163 117 440 collocazioni, quindi circa 1 GB. Per 7 pezzi lo schema richiede fino a 12,7 GB per fetta (2221: 2 120 489 280 collocazioni), per 8 pezzi fino a 159 GB (2222: 26 506 116 000 collocazioni; 106 GB con `--senza-r4`): su macchine più piccole servirà dividere la fetta (per esempio per configurazione delle pedine). Se la memoria non basta la fetta è `FALLITA` (nessun risultato parziale).

*Chiarimento (2026-11-13).* Il paragrafo precedente descrive il motore di riferimento (`--motore riferimento`). Il motore veloce (`--motore veloce`, predefinito) calcola la stessa cosa in una passata, senza tabelle per collocazione: il suo modello di memoria e l'argomento per cui i rapporti sono gli stessi sono in `docs/SCANSIONE_VELOCE.md` (sezioni 3 e 5).

*Modifica (2026-11-13): finestre.* Il motore veloce scansiona una fetta in **finestre**: intervalli dell'indice per pedine (4.2), che sono anche le unità di 5.2. Per una finestra tiene in memoria, se stanno nel bilancio `--memoria-tabelle <MiB>` (sinonimo del vecchio `--memoria-piatta`), i nodi esclusi risolti (2 bit per collocazione e tratto) e le classificazioni (4 bit) **delle posizioni della finestra**, poi le tabelle piatte del database (la fetta stessa, le promozioni, le fette con un pezzo in meno) finché c'è posto. Il numero di finestre di una fetta è il più piccolo per cui le tabelle di una finestra (1,5 byte per collocazione) stanno nei tre quarti del bilancio (e, con `--unita`, per cui un'unità non supera `--collocazioni-per-unita`). Le posizioni fuori dalla finestra si classificano ogni volta e i loro nodi risolti vanno nella tabella condivisa (che può dimenticare): cambia la velocità e cambiano le statistiche `espansioni_*`, non le risposte (2.2, 2.4: memorizzare o ricalcolare una funzione pura dà gli stessi valori). Nessuna struttura cresce con la fetta: a 10 pezzi la memoria di un processo è il bilancio più i punti di controllo del lettore (al più 1,7 GB) e la tabella condivisa.

---

## 5. Rapporti, ripresa, composizione

### 5.1 Un file per fetta

`<uscita>/fetta_<n>_<wm><wk><bm><bk>.txt`, testo ASCII, righe terminate da LF, una chiave per riga:

```
SCANSIONE-FETTA 1
strumento dama_verify-scansione 1
eseguibile <SHA-256 dell'eseguibile>
regole <impronta delle regole, CERTIFICATI 5.1>
database kingsrow2 <impronta del manifesto>        (finta <impronta> nei test)
database_ridotto <n> <SHA-256 del manifesto ristretto ai file con al più n pezzi>
fetta <wmwkbmbk> pezzi <n>
stato COMPLETA | FALLITA <motivo>
thread <t>
secondi <s>
collocazioni <per tratto>
collocazioni_non_valide <per tratto>
posizioni W <a> B <b>                 posizioni valide enumerate, per tratto
attese W <a> B <b>                    dimensione della fetta del database (4.3)
conteggio OK | ERRATO
errori_indice <k>
senza_mosse W <a> B <b>
foglie W <a> B <b>
escluse_presa_al_tratto W <a> B <b>
escluse_presa_avversaria W <a> B <b>
escluse_senza_pezzi W <a> B <b>
escluse_non_coperta W <a> B <b>
escluse_sconosciuto W <a> B <b>
escluse_altro W <a> B <b>
valori_W V <a> P <b> S <c>            foglie con il Bianco al tratto, per valore memorizzato
valori_B V <a> P <b> S <c>
etichette_non_perde W <a> B <b>       |L_W ∩ fetta|, |L_B ∩ fetta|
violazioni W <a> B <b>                controllo di sicurezza (2)
discordanze_normativa <k>             diagnostico (3), R4 normativa
discordanze_alternativa <k>           diagnostico (3), R4 alternativa (6, non fidato)
violazioni_alternativa W <a> B <b>    sicurezza con la R4 alternativa (non fidato, solo informativo)
mosse_diverse_r4 <k>                  posizioni della fetta con insiemi di mosse diversi nelle due letture (6)
espansioni_normativa grafi <g> nodi <k> max <m> patte <p> non_coperti <u>
espansioni_alternativa grafi <g> nodi <k> max <m> patte <p> non_coperti <u>
violazione <W|B> <FEN> <valore memorizzato>                       (al più --esempi righe)
discordanza normativa <FEN> <memorizzato> <ricalcolato>           (idem)
discordanza alternativa <FEN> <memorizzato> <ricalcolato>         (idem)
r4_diversa <FEN>                                                  (idem)
impronta <SHA-256 di tutti i byte precedenti>
```

Le righe di esempio sono le prime `--esempi` (predefinito 20) nell'ordine (indice proprio, tratto), quindi deterministiche. I contatori delle espansioni dipendono dalla memoria e dai thread (sono statistiche); tutti gli altri campi no. FEN nella forma canonica di `INTERFACCIA_CLI.md`.

*Chiarimenti (2026-11-13).* (a) I contatori delle espansioni dipendono anche dal motore (`--motore`), come da memoria e thread; tutti gli altri campi no. (b) Con il diagnostico R4 spento (il predefinito, sezione 6; prima `--senza-r4`) i campi `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4` ed `espansioni_alternativa` valgono 0 e non dicono niente sulla lettura alternativa. (c) In un rapporto `FALLITA` è significativa solo la riga `stato`: gli altri contatori possono essere parziali (già nel riferimento dipendono da quali thread hanno finito); se il fallimento è un errore d'indice o un conteggio diverso (4.2, 4.3), i campi del controllo per foglia sono 0 in entrambi i motori.

*Modifica (2026-11-13).* (d) Riga `origine` (prima di `impronta`), **solo** nei rapporti ricavati con la simmetria dei colori (1.7): `origine derivata <wmwkbmbk> <impronta>` (il rapporto è ricavato da quello della fetta speculare, di cui dà l'impronta) oppure `origine derivata_meta B` (la metà col Nero al tratto di una fetta speculare a se stessa è ricavata dall'altra). Un rapporto scansionato non ha la riga: i rapporti del modo pieno sono identici a prima. (e) Righe d'esempio, regola esatta: si tengono le prime `--esempi` nell'ordine in cui una scansione monolitica le incontra — (indice proprio, tratto), e per la stessa posizione la violazione di W prima di quella di B — e si stampano in ordine di (indice proprio, tratto, testo). È la regola del riferimento con un thread; con più thread il riferimento (e la prima versione del motore veloce) poteva tenere la riga di B invece di quella di W quando una stessa posizione ha violazioni per entrambi e cade esattamente sul limite: un caso che richiede più violazioni di `--esempi`, mai visto nei rapporti reali (zero violazioni). Con le unità (5.2) la regola è la stessa, qualunque siano i confini delle unità e l'ordine in cui finiscono.

Il file si scrive in `<nome>.tmp` e si rinomina: un rapporto presente è sempre intero, e la riga `impronta` ne controlla l'integrità.

### 5.2 Ripresa

`dama_verify scansione esegui` salta una fetta se il suo file esiste, è integro, ha `stato COMPLETA` e le stesse `strumento`, `regole`, `database` ed `eseguibile` dell'esecuzione corrente (`--accetta-eseguibili-diversi` toglie l'ultimo vincolo). Ogni altra fetta si rifà dall'inizio. L'unità di ripresa è la fetta: interrompere l'esecuzione perde al più la fetta in corso.

*Modifica (2026-11-13): unità più piccole di una fetta.* Con `esegui --unita` (motore veloce) l'unità di ripresa e di parallelismo è l'**unità**: un intervallo dell'indice per pedine (4.2), cioè una finestra di 4.4. File, sotto `<uscita>/unita/`:

- `piano_<n>_<wmwkbmbk>.txt`: modo (`piena`, `meta`, `coppia`, 1.7), numero delle collocazioni, numero K di unità, impronta. L'unità i è [⌊S·i/K⌋, ⌊S·(i+1)/K⌋) con S il numero delle collocazioni. Il piano si crea una volta (il primo processo che lo crea vince: `link` atomico) e poi si legge soltanto; K si sceglie come in 4.4 con il bilancio e `--collocazioni-per-unita` (predefinito 2·10^10) di chi lo crea.
- `unita_<n>_<wmwkbmbk>_<i>.txt`: il **rapporto dell'unità** (`SCANSIONE-UNITA 1`): le identità del rapporto di fetta, la fetta, il modo, l'impronta del piano, "unita i di K", l'intervallo, il numero di esempi, lo stato, tutti i contatori del rapporto di fetta sui soli suoi indici, le sue prime `--esempi` righe d'esempio di ogni tipo con la loro chiave (indice proprio · 2 + tratto) e, nel modo `coppia`, quelle della fetta speculare; riga `impronta` finale. Si scrive in un file temporaneo e si rinomina: un rapporto d'unità presente è sempre intero.
- `unita_<n>_<wmwkbmbk>_<i>.lock`: la prenotazione dell'unità, creata in modo esclusivo (`O_CREAT|O_EXCL`); chi la tiene ne aggiorna la data di modifica ogni minuto; una prenotazione non aggiornata da `--scadenza-unita` minuti (predefinito 30) è di un processo morto e la prende il primo che la rinomina. Le prenotazioni servono solo a non fare due volte lo stesso lavoro: un'unità fatta due volte dà lo stesso rapporto (salvo le statistiche), e la correttezza dipende solo dalla composizione.

Più processi (anche su nodi diversi, con la cartella su un file system condiviso) possono eseguire lo stesso comando: ognuno prende le unità libere, salta quelle con un rapporto `COMPLETA` della stessa identità (stessi strumento, regole, database, `database_ridotto` **ed eseguibile**: un rapporto di fetta composto cita un solo eseguibile), rifà dall'inizio quelle interrotte o `FALLITA`, e quando tutte le unità di una fetta sono presenti compone il rapporto di fetta. `scansione componi --uscita ... --pezzi ...` compone le fette le cui unità sono tutte presenti (per esempio se l'ultimo processo è morto dopo l'ultima unità).

**Composizione** (`compose_units`, `scan_units.cpp`, parte fidata): si accetta un insieme di unità solo se hanno tutte la stessa fetta, lo stesso modo, lo stesso numero di esempi, e, ordinate per inizio, la prima comincia a 0, ognuna comincia dove finisce la precedente, l'ultima finisce a S (nessun buco, nessuna sovrapposizione); i file devono inoltre appartenere al piano (impronta, numero, intervallo) e avere tutti la stessa identità, e non devono esserci rapporti d'unità con un numero fuori dal piano. Poi: ogni contatore è la somma dei contatori delle unità; le righe d'esempio sono le prime `--esempi` di tutte le unità nella regola di 5.1 (e); i controlli di 4.2–4.3 (errori d'indice, conteggio per tratto contro `slice_size`) si fanno sui totali, come alla fine di una scansione monolitica, con lo stesso effetto (`FALLITA` e campi del controllo per foglia a zero); un'unità `FALLITA` rende `FALLITA` la fetta (vale solo la riga `stato`, 5.1 (c)). Il rapporto composto è **lo stesso, campo per campo, di una scansione monolitica** (statistiche escluse; `secondi` è la somma dei secondi delle unità, `thread` il massimo): i contatori sono somme su posizioni di quantità che dipendono solo dalla posizione; le prime righe di un'unione sono tra le prime righe di ogni parte; la copertura esatta è controllata. Una scansione senza `--unita` è la stessa cosa in memoria: le finestre del bilancio una dopo l'altra, composte con la stessa funzione. Prove: unità con confini casuali, eseguite in ordine casuale con thread e bilanci casuali, passate per il testo del rapporto d'unità e ricomposte, uguali al rapporto monolitico e a quello del riferimento (tabelle finte con molte violazioni, quindi righe d'esempio tagliate; database reale fino a 4 pezzi e cinque fette da 5); insiemi malformati (un'unità mancante, ripetuta, sovrapposta, un buco, un altro numero di esempi, un'altra fetta, un altro modo, nessuna unità) e rapporti d'unità alterati o troncati rifiutati; dalla riga di comando, due processi insieme sulle stesse unità, una prenotazione scaduta ripresa, una viva rispettata, `componi` che riscrive lo stesso rapporto e rifiuta un rapporto d'unità alterato o fuori dal piano (CTest `scan_tests`, `scan_engines_database`, `scan_cli_units`).

### 5.3 Composizione: "completa fino a N pezzi"

`dama_verify scansione riepilogo --uscita <cartella> --pezzi N` legge i rapporti di tutte le fette con 2..N pezzi (sezione 4.1) e stampa:

```
RIEPILOGO-SCANSIONE 1
pezzi_max N
database kingsrow2 <h>
regole <r>
strumento ...
eseguibile ...                      (una riga per eseguibile distinto)
database_ridotto N <h_N>
fette attese <k> complete <k>
pezzi <n> fette ... posizioni ... foglie ... etichette_non_perde W .. B .. violazioni .. discordanze_normativa .. discordanze_alternativa .. mosse_diverse_r4 .. secondi .. posizioni_per_secondo_per_thread ..
problema <descrizione>              (una riga per problema)
esito COMPLETA_FINO_A N | INCOMPLETA | VIOLAZIONI W <a> B <b>
SCARICATA COERENZA kingsrow2 <h> obiettivo W pezzi_max N      (solo se COMPLETA_FINO_A)
SCARICATA COERENZA kingsrow2 <h> obiettivo B pezzi_max N
```

`COMPLETA_FINO_A N` richiede: tutte le fette attese presenti, integre, `COMPLETA`, `conteggio OK`, `errori_indice 0`; un solo database, una sola impronta delle regole, una sola versione dello strumento e (salvo opzione) un solo eseguibile; `violazioni W 0 B 0` in ogni fetta. Allora valgono le ipotesi (H3)–(H4) del teorema per quel N. Codice d'uscita 0 solo in questo caso.

*Modifica (2026-11-13).* Un rapporto con la riga `origine` (ricavato, 1.7) conta solo con `riepilogo --accetta-derivate`; senza, è un problema (`derivata <fetta> (serve --accetta-derivate)`). Con l'opzione, il riepilogo ricontrolla il lemma 3 sul rapporto: per `derivata <M> <h>`, che il rapporto di M esista, sia scansionato (senza `origine`), `COMPLETA`, con impronta h, stesse identità, e che i campi del ricavato siano quelli di M come nella tabella di 1.7 (scambi W/B compresi, `attese` comprese); per `derivata_meta B`, che la fetta sia speculare a se stessa e le due metà abbiano gli stessi numeri; in ogni ricavato i campi del diagnostico R4 alternativo a 0. Se c'è almeno un ricavato il riepilogo stampa in più la riga `fette derivate <k>`; altrimenti è identico a prima. Anche `esegui` considera già fatto un rapporto ricavato solo se ha `--simmetria` (senza, lo riscansiona per intero).

### 5.4 Ipotesi che il rapporto non contiene

(H1) è la base fidata. (H2) richiede in più che `egdb_tool verifica` sia passato sulla cartella con quell'impronta (CRC e decodifica: fatto per i file 2–8, FORMATO_EGDB 0.1), e che l'eseguibile citato sia stato compilato dai sorgenti rivisti.

### 5.5 Quando la premessa è scaricata

Il controllore non stampa il numero di pezzi delle foglie nelle righe `PREMESSA`. Regola: `PREMESSA COERENZA kingsrow2 <h> obiettivo X` è scaricata da un riepilogo con `esito COMPLETA_FINO_A N`, stesso `<h>`, e N uguale al massimo numero di pezzi del database h (8 per i file 2–8, 10 per il database completo). Un riepilogo con N minore è un avanzamento, non uno scarico.

Proposta (da decidere, non implementata): i rapporti contengono già `database_ridotto n <h_n>`, l'impronta del manifesto ristretto ai file con al più n pezzi. Per il lemma 1 e per come `egdb_raw` risponde (il valore di una posizione con n pezzi viene solo dal file della sua fetta; la copertura dipende solo dal fatto che il livello n sia caricato), la scansione di una fetta con n pezzi dà lo stesso esito con qualsiasi database che contenga gli stessi file fino a n pezzi. I rapporti fatti con i file 2–8 potrebbero quindi valere per il database da 10 pezzi confrontando `database_ridotto` invece di `database`. Serve una decisione del coordinatore, e il riepilogo andrebbe esteso.

Sul formato della domanda aperta CERTIFICATI 9 Q2: il riepilogo di 5.3 è il rapporto che scarica le premesse; un controllore che lo legga (`--premesse`) può trasformare in `SCARICATA` le righe `PREMESSA` con stesso tipo, impronta e obiettivo, sotto la regola di 5.5.

---

## 6. Diagnostico R4: quale lettura usa Kingsrow (non fidato)

REGOLE 5.3 e 9.1: R4 (a parità di N, Q, D, si prende dove si incontrano prima le dame) ha due letture.

- **Normativa** (REGOLE 5.2): confronto lessicografico dell'intera stringa V(S) dei tipi presi. È quella di `verify/src/movegen.cpp`, l'unica nel percorso fidato.
- **Alternativa** ("solo la prima dama"): a parità di N, Q, D si confronta solo la posizione della prima dama presa (prima è meglio); se coincide, le sequenze sono entrambe legali.

Implementazione separata, `verify/src/scan_r4alt.cpp`, fuori dal percorso fidato: prende le sequenze complete già esposte dal generatore (`complete_capture_sequences`), le filtra con la chiave (N, Q, D, −indice della prima dama), applica `apply_capture` e unisce le posizioni uguali (REGOLE 5.5); senza prese usa le mosse tranquille del generatore fidato. `movegen.cpp` non è toccato. L'istanza `AltInstance` risponde come l'istanza dama tranne che per i successori.

Per ogni fetta la scansione conta:

- `mosse_diverse_r4`: posizioni (di ogni tratto) in cui chi muove ha una presa e gli insiemi di successori delle due letture sono diversi;
- `discordanze_alternativa`: il diagnostico di 3 rifatto con l'istanza alternativa, sia per i successori della foglia sia dentro le espansioni (la classificazione non cambia: se ci sono prese, ci sono in entrambe le letture, e il predicato `foglia` è lo stesso).

Le due letture possono differire solo in una presa di dama che prende almeno due dame tra almeno tre pezzi (per esempio dama–dama–pedina contro dama–pedina–dama, REGOLE E8), quindi da 4 pezzi in su. Lettura dei risultati: se la normativa ha zero discordanze e l'alternativa no, Kingsrow segue la normativa; se entrambe hanno zero, i dati fino a quella dimensione non distinguono; se la normativa ha discordanze, è un risultato importante da riportare per intero (FEN, mosse nelle due letture, valori memorizzati).

`dama_verify scansione dettaglio --db ... <fen>` stampa per una posizione la classificazione, i successori nelle due letture con classificazione e valore esatto, e il ricalcolo; serve a riportare un caso per intero.

*Chiarimento (2026-11-13).* La questione è chiusa dal coordinatore: il perft di Gilbert dà 1 mossa in `W:WK30:B10,K12,K18,20,K26,K27` (E8), cioè Kingsrow usa la lettura normativa. Il diagnostico resta disponibile ma è **spento se non richiesto** (`esegui --r4-alternativa`, in entrambi i motori; `--senza-r4` è ancora accettata e non fa nulla); spento, non costa né tempo né memoria e i suoi campi del rapporto valgono 0 (5.1).

---

## 7. Implementazione e prove

| File | Contenuto |
|---|---|
| `include/dama_verify/scan.hpp` | API |
| `src/scan_core.cpp` | `classify`, `Expander` (H(s), punto fisso massimo, attrattori, dualità, limite), `check_leaf`; scritto contro `cert::Instance`, non sa nulla di dama |
| `src/scan_dama.cpp` | `Placement` (enumerazione e indice propri), fette, fasi 1–2 con thread, tabelle, rapporto |
| `src/scan_r4alt.cpp` | lettura alternativa di R4 (non fidato) |
| `src/scan_cli.cpp` | `dama_verify scansione esegui / riepilogo / dettaglio / elenco` |
| `tests/scan_tests.cpp` | prove (sotto) |
| `src/scan_fast.cpp`, `include/dama_verify/scan_fast.hpp`, `include/dama_verify/scan_solver.hpp` | motore veloce (`--motore veloce`, predefinito): `docs/SCANSIONE_VELOCE.md` |
| `src/scan_units.cpp` | composizione delle unità e rapporti ricavati (5.2, 1.7) — *Modifica (2026-11-13)* |
| `src/movegen.cpp` (sezione "positions as masks") | `has_capture`, `quiet_moves`, `has_quiet_move`, T (1.1, 1.7) — *Modifica (2026-11-13)* |

Nessun file di generazione delle mosse né la logica per nodo del controllore sono stati modificati: la scansione li chiama. *Chiarimento (2026-11-13):* per il motore veloce le funzioni `is_white`, `is_black`, `is_king`, `is_man`, `belongs_to`, `opponent`, `neighbour` e la tabella dei vicini sono state spostate, identiche, da `board.cpp` a `rules.hpp` (in linea); il motore veloce calcola inoltre sulle maschere l'esistenza di una presa e le mosse senza presa (SCANSIONE_VELOCE.md 3.2–3.3).

*Modifica (2026-11-13).* Le funzioni sulle maschere (`has_capture`, `quiet_moves`, `has_quiet_move`, le conversioni, `mirror` = T) sono state spostate da `scan_fast.cpp` nel modulo del generatore, `src/movegen.cpp` (interfaccia in `rules.hpp`), con l'argomento di uguaglianza scritto lì (1.1); `dama_verify maschere <fen>` (anche in `batch`) le espone per `scripts/confronta.py`. Nuovi file: `src/scan_units.cpp` (composizione delle unità, rapporto della fetta speculare, testo dei rapporti d'unità: parte fidata, 5.2, 1.7), `tests/movegen_tests.cpp` (CTest `movegen_masks_symmetry`, `cli_maschere`); in `scan_fast.cpp` l'enumerazione per pedine (`MenKings`, 4.2), le tabelle di finestra (`WindowSolved`, `WindowClassified`, 4.4), le unità (`scan_unit`, `scan_slice_units`); in `scan_cli.cpp` i file delle unità, le prenotazioni, `componi`, `--simmetria`, il controllo dei ricavati in `riepilogo`. Nuove prove: `scan_tests` (composizione con confini e ordini casuali, insiemi malformati e rapporti d'unità alterati rifiutati, modi `meta` e `coppia` con tabelle finte simmetriche e asimmetriche), `scan_engines_database` (in più: unità con confini casuali e rapporti ricavati contro il riferimento su tutte le fette fino a 4 pezzi), `scan_stored_reports` (con `DAMA_SCAN_SYMMETRY=1`: rapporti ricavati contro quelli memorizzati), `scan_cli_units` (riga di comando, 5.2), `egdb_fast_paths_database` (in più: simmetria T di `lookup`, 1.7).

Prove del motore veloce (SCANSIONE_VELOCE.md 7): gli stessi grafi astratti e la stessa corsa anche su `Solver<G>`; le funzioni sulle maschere contro il generatore su ogni posizione fino a 4 pezzi; i due motori rapporto per rapporto (tabelle finte; database reale: CTest `scan_engines_database`); i rapporti memorizzati (CTest `scan_stored_reports`); `egdb_raw::FastReader` contro `Database::lookup` (CTest `egdb_fast_paths_database`).

Prove (`verify_scan_tests`, CTest `scan_tests`; `scan_tests_database` con `DAMA_EGDB_DIR`):

- grafi astratti (formato CERTIFICATI 5.2, istanza astratta del controllore): tabella coerente accettata; etichetta bugiarda (G10) → violazione per W e discordanza; ciclo tra posizioni escluse con uscita perdente → violazione; lo stesso ciclo senza uscita → accettato (massimo punto fisso); **coppia vinta/persa che è patta (G04) → né violazione né discordanza** (2.5); foglia–esclusa–foglia; bugia alla frontiera propagata attraverso un nodo escluso; autoanello; tratti non alternati e memoria condivisa tra due foglie; limite dell'espansione superato → errore, con limite sufficiente → accettato;
- la corsa sulla memoria condivisa di 2.4 (una memoria che manca la prima consultazione e risponde alla seconda);
- enumerazione: su 10 materiali, biiezione tra contatore e indice (da posizione e da chiave), numero di combinazioni e di parole, posizioni valide = dimensione della fetta del database per ogni tratto;
- R4 alternativa: E8 dà 1 mossa normativa e 2 alternative; E7, E9 e la posizione iniziale coincidono;
- posizioni reali con tabella finta: valori esatti di tutte le posizioni da 2 pezzi calcolati dalle sole regole (tabella che non copre nulla, tutto si espande); tabella finta con quei valori sulle foglie → ogni fetta da 2 pezzi completa, 0 violazioni, 0 discordanze, con 1 e 2 thread; la stessa tabella con una sconfitta etichettata patta → violazione riportata su quella posizione;
- con il database reale: le 4 fette da 2 pezzi passano, e ogni foglia da 2 pezzi ha in Kingsrow esattamente il valore calcolato dalle sole regole.
