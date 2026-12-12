# Certificati di prova — specifica, formato versione 1

Stato: bozza 1, fase 2 di `docs/DESIGN.md`. Data: 2026-11-12.

Questo documento basta da solo per scrivere:

- il **controllore** dei certificati in `verify/` (C++20, base fidata, DESIGN 2.4);
- l'**oracolo di riferimento** a punto fisso in `ref/` (Python 3, sola libreria standard);
- i **produttori** di certificati (risolutore, gestore, strumenti), che non sono fidati.

Prevale su questo documento solo `docs/DESIGN.md`. Dove DESIGN lascia spazio, le scelte fatte qui sono elencate nella sezione 9 con la loro ragione.

Il documento non contiene codice. Le forme "deve", "non deve", "può" sono vincolanti.

---

## 0. Convenzioni

- I due giocatori si chiamano **W** (Bianco) e **B** (Nero), come nel FEN di `INTERFACCIA_CLI.md`. Attenzione: nel FEN e in tutto questo documento `B` è il **Nero**.
- Per un obiettivo G_X (X ∈ {W, B}) si scrive **Y** per l'avversario di X.
- `succ(q)` è l'insieme dei successori legali di q. In dama è dato dal generatore fidato `verify/` (una mossa è identificata dalla posizione che produce, REGOLE 5.5), quindi è un insieme senza ripetizioni.
- "Senza mosse" significa `succ(q) = ∅`. Chi è al tratto senza mosse **perde** (DESIGN 2.1, REGOLE 6.1).
- Valori di una posizione dal punto di vista del giocatore al tratto: **V** (vince), **P** (patta), **S** (sconfitta).
- Gli stati di un'affermazione G_X su un nodo sono quelli di DESIGN 2.2: **NON_PERDE**, **PERDE**, **IGNOTO**. IGNOTO non ha certificato.
- Interi binari: senza segno, **big-endian**. Impronte: **SHA-256**.

---

## 1. Il modello astratto

Il nucleo del controllore è scritto contro questo modello e non sa nulla di dama. Così si prova su piccoli grafi scritti a mano (sezione 8) e poi si istanzia sulle posizioni reali.

### 1.1 Grafo di gioco

Un'**istanza** è data da:

1. un insieme di **nodi**, ciascuno con una chiave che lo identifica;
2. una funzione `tratto(q) ∈ {W, B}`;
3. una funzione `succ(q)`: insieme finito di nodi (eventualmente vuoto);
4. un **oracolo del database** (1.2), eventualmente assente;
5. un predicato `nodo_valido(chiave)`: vero se la chiave denota un nodo dell'istanza.

Il modello **non** richiede che i tratti si alternino lungo gli archi, né che il grafo sia aciclico; sono ammessi anche gli autoanelli (q ∈ succ(q)). Il controllore non deve assumere alternanza, aciclicità o raggiungibilità.

Ogni nodo ha esattamente uno di tre tipi di informazione terminale:

| Tipo | Quando | Significato |
|---|---|---|
| **senza mosse** | `succ(q) = ∅` | il giocatore al tratto perde. È una regola del gioco e **prevale sempre** sul database |
| **foglia del database** | `succ(q) ≠ ∅` e l'oracolo dice che q è una foglia valida, con un valore | il valore è usabile come terminale, sotto le premesse di 3.4 |
| **nessuna** | negli altri casi | il nodo si espande con i suoi successori |

La precedenza di "senza mosse" è una scelta (9, D3): il controllore genera i successori **prima** di consultare il database e non lo consulta mai per un nodo senza mosse.

### 1.2 Oracolo del database astratto

L'oracolo risponde a una sola domanda per nodo:

`foglia(q) → NON_FOGLIA | FOGLIA(v, certificata)` con `v ∈ {V, P, S}` dal punto di vista di `tratto(q)` e `certificata ∈ {sì, no}`.

- `NON_FOGLIA`: q non è una foglia valida (fuori dominio, non memorizzata, valore sconosciuto). Il valore eventualmente decodificabile non è un risultato (DESIGN 2.5).
- `certificata = sì` significa: se `v` dice che chi muove vince o perde, quell'etichetta è coperta da una certificazione con ranghi del database stesso (3.4). Per Kingsrow V/P/S è sempre `no`.
- L'oracolo ha un'**identità** (tipo e impronta) che il certificato deve dichiarare (5.3, 5.5).

Nell'istanza astratta l'oracolo è dato dalle righe `db` del file del grafo (5.2). Nell'istanza dama è dato da 3.2.

### 1.3 Istanziazione sulla dama

| Elemento astratto | Istanza dama (`istanza dama`, codice binario 1) |
|---|---|
| nodo | posizione (maschere di tutti i pezzi bianchi, di tutti i neri, delle dame; tratto), DESIGN 2.1 |
| chiave | testo: FEN canonico di `INTERFACCIA_CLI.md`; binario: chiave di 13 byte (5.5.2) |
| `nodo_valido` | `dv::validate` di `verify/` più la forma canonica (5.3) |
| `tratto` | il tratto della posizione |
| `succ` | `dv::Generator::successors` di `verify/`, ordinati per chiave binaria crescente (5.5.2) |
| oracolo | 3.2: predicato strutturale calcolato dal controllore con `verify/`, più lettore grezzo `egdb_raw/` o tabella finta |

L'ordine dei successori serve solo a rendere deterministico il **primo** errore segnalato (7.1). Non ha effetto sulla validità.

### 1.4 Etichette e obiettivo

Per una foglia con valore `v` e un obiettivo G_X:

- `non_perde_X(q)` ⇔ (`tratto(q) = X` e `v ∈ {V, P}`) oppure (`tratto(q) = Y` e `v ∈ {P, S}`);
- `perde_X(q)` ⇔ (`tratto(q) = X` e `v = S`) oppure (`tratto(q) = Y` e `v = V`).

---

## 2. I due tipi di certificato

### 2.1 Elementi comuni

Un certificato C dichiara: **tipo** (NON_PERDE o PERDE), **obiettivo** X, **radice** p, identità di regole e database, una lista di **riferimenti** ad altri certificati (sezione 4), un insieme di **uscite** e un insieme di **record di nodo**.

- `N(C)` = insieme delle chiavi dei record di nodo. Ogni chiave compare **al più una volta**.
- `E(C)` = insieme delle chiavi delle uscite. Ogni uscita indica un riferimento. `N(C) ∩ E(C) = ∅`.
- Un nodo s è **coperto** in C se `s ∈ N(C)` oppure `s ∈ E(C)`.

Nodo **di scelta**: nodo in cui muove chi deve esibire una mossa.

- in NON_PERDE i nodi di scelta sono quelli con `tratto = X`;
- in PERDE i nodi di scelta sono quelli con `tratto = Y` (la strategia vincente è dell'avversario di X).

Ogni record ha uno di tre **generi**:

| Genere | Ammesso su | Contenuto |
|---|---|---|
| `scelta` | soli nodi di scelta | un **testimone** w (la mossa scelta, come chiave della posizione risultante) |
| `tutte` | soli nodi che non sono di scelta | nessuno: il controllore genera da sé **tutte** le mosse |
| `foglia` | qualsiasi nodo | nessuno: il controllore interroga l'oracolo |

In PERDE ogni record ha anche un **rango** intero ≥ 0 (in binario 32 bit). In NON_PERDE il rango non esiste (testo) o vale 0 (binario).

Il genere è ridondante rispetto al tratto, di proposito: un record scritto per il colore sbagliato si riconosce subito (errore `E_TIPO_NODO`).

Le liste dei successori fornite dal produttore **non esistono** nel formato: il controllore rigenera sempre `succ(q)`, anche nei nodi di scelta per controllare che il testimone sia legale (DESIGN 2.2).

### 2.2 Certificato NON_PERDE per G_X

Il controllore verifica, per **ogni** record q ∈ N(C):

- **`scelta`** (`tratto(q) = X`): `succ(q) ≠ ∅`; `w ∈ succ(q)`; w coperto.
- **`tutte`** (`tratto(q) = Y`): ogni `s ∈ succ(q)` è coperto. Se `succ(q) = ∅` la condizione vale (Y è al tratto senza mosse e perde).
- **`foglia`**:
  1. il certificato dichiara un database;
  2. se `succ(q) = ∅`: si applica la regola, il database non si consulta. Se `tratto(q) = X` è un errore (`E_X_SENZA_MOSSE`), se `tratto(q) = Y` il record è accettato;
  3. altrimenti l'oracolo risponde `FOGLIA(v, ·)` e vale `non_perde_X(q)`.

Inoltre: la radice p ∈ N(C); ogni uscita è coperta dal certificato a cui rimanda (4.3).

### 2.3 Certificato PERDE per G_X

Il controllore verifica, per **ogni** record q ∈ N(C), con `r(q)` il rango:

- **`scelta`** (`tratto(q) = Y`): `succ(q) ≠ ∅`; `w ∈ succ(q)`; w coperto; se `w ∈ N(C)` allora `r(w) < r(q)`.
- **`tutte`** (`tratto(q) = X`): per ogni `s ∈ succ(q)`, s è coperto e, se `s ∈ N(C)`, `r(s) < r(q)`. Se `succ(q) = ∅` la condizione vale: X è al tratto senza mosse e perde.
- **`foglia`**:
  1. il certificato dichiara un database;
  2. se `succ(q) = ∅`: si applica la regola. Se `tratto(q) = X` il record è accettato; se `tratto(q) = Y` è un errore (`E_AVVERSARIO_SENZA_MOSSE`);
  3. altrimenti l'oracolo risponde `FOGLIA(v, certificata)`, vale `perde_X(q)` e `certificata = sì`.

Il rango di una `foglia` e di un nodo senza mosse è libero. Le uscite non hanno rango: un'uscita vale come nodo già dimostrato perso per X (rango −∞), e questo è lecito solo perché i riferimenti tra certificati PERDE sono aciclici (4.4).

### 2.4 Perché le condizioni bastano

**NON_PERDE.** Si supponga, per ora, che C non abbia uscite. Sia S = N(C). Strategia di X: in un nodo `scelta` gioca il testimone; in una `foglia` segue la strategia di non sconfitta garantita dalla premessa di coerenza del database (3.4). Finché la partita sta in S:

- se tocca a X, il record è `scelta` (perché `tutte` su un nodo di X è rifiutato) oppure `foglia`; in entrambi i casi X ha almeno una mossa (`succ ≠ ∅` è controllato) e la mossa scelta resta in S oppure segue la strategia del database;
- se tocca a Y, ogni sua mossa porta in S; se Y non ha mosse, Y perde.

Quindi X non si trova mai al tratto senza mosse. Una partita finita non termina con la sconfitta di X; una infinita è patta. S può contenere cicli. ∎

**PERDE.** Per induzione forte sul rango si dimostra: da ogni q ∈ N(C) l'avversario Y costringe X alla sconfitta in un numero finito di mosse. Se q è `foglia`, vale per la premessa sui ranghi del database, oppure per la regola se X è al tratto senza mosse. Se q è `scelta`, Y gioca w, che ha rango minore (ipotesi induttiva) oppure è un'uscita già dimostrata. Se q è `tutte`, X è senza mosse e perde, oppure ogni sua mossa porta a rango minore o a un'uscita. Il rango decresce strettamente lungo ogni partita giocata secondo la strategia, quindi nessuna partita resta infinita: il controesempio della revisione (due posizioni che si rimandano l'una all'altra) non ammette ranghi validi. ∎

Entrambe le dimostrazioni valgono per **ogni** nodo di N(C), non solo per la radice. Un certificato valido certifica quindi tutti i suoi nodi, e ciascuno può essere citato come lemma (4.5).

### 2.5 Casi limite

| Caso | Regola |
|---|---|
| Y senza mosse in NON_PERDE | `tutte`: condizione vuota, accettato. `foglia`: accettato per regola, database non consultato |
| X senza mosse in NON_PERDE | sempre rifiutato. Con genere `scelta` o `foglia` (anche con etichetta favorevole) l'errore è `E_X_SENZA_MOSSE`; con genere `tutte` il controllo del genere viene prima (7.1) e l'errore è `E_TIPO_NODO` |
| X senza mosse in PERDE | `tutte` (o `foglia`) accettato: è il terminale della strategia vincente. `scelta` è rifiutato con `E_TIPO_NODO` |
| Y senza mosse in PERDE | sempre rifiutato (`E_AVVERSARIO_SENZA_MOSSE` se il genere è `scelta` o `foglia`; `E_TIPO_NODO` se `tutte`) |
| Nodo con "gli obblighi di entrambi" | Impossibile per costruzione: l'obbligo dipende solo da tratto, tipo e obiettivo, mai dal record. Un record del genere sbagliato dà `E_TIPO_NODO`; due record per lo stesso nodo danno `E_DUPLICATO`. Lo stesso nodo in due certificati diversi (anche di obiettivi diversi) è lecito: ciascun record si controlla nel proprio certificato |
| Radice | deve avere un record (`E_RADICE_ASSENTE`); non può essere un'uscita. Deve coincidere con quella richiesta (`E_RADICE_ERRATA`). Può essere una `foglia` |
| Nodi duplicati | `E_DUPLICATO`: due record con la stessa chiave, un record e un'uscita con la stessa chiave, due uscite con la stessa chiave |
| Nodi nel certificato ma non raggiungibili dalla radice | ammessi e **controllati come gli altri**: un record irraggiungibile ma sbagliato rende il certificato non valido. Il controllore non calcola la raggiungibilità (non serve alla correttezza); uno strumento separato può contarli |
| Testimone che non è un successore legale | `E_TESTIMONE_ILLEGALE`, anche se il testimone è nel certificato |
| Testimone legale ma non coperto | `E_TESTIMONE_FUORI` |
| Successore di un `tutte` non coperto | `E_RISPOSTA_MANCANTE` (in NON_PERDE è la "risposta avversaria omessa"; in PERDE la mossa di X non coperta) |
| Foglia fuori dal dominio | mai accettata come foglia: `E_FOGLIA_FUORI_DOMINIO`. Il nodo va espanso con `scelta`/`tutte` come qualsiasi altro (DESIGN 2.5) |
| Posizioni con più pezzi di quanti il database ne copra | sono nodi ordinari; come `foglia` danno `E_FOGLIA_FUORI_DOMINIO` (materiale non coperto) |
| Foglia valida con etichetta che non sostiene l'affermazione | `E_FOGLIA_FALSA` |
| Foglia PERDE con sconfitta non certificata | `E_SCONFITTA_NON_CERTIFICATA` |
| `foglia` in un certificato senza database | `E_FOGLIA_SENZA_DATABASE` |
| Un nodo che è foglia valida ma viene espanso | lecito: l'espansione con le regole è sempre corretta |
| Autoanello q ∈ succ(q) (solo istanza astratta) | lecito. In NON_PERDE `scelta q q` è valido; in PERDE il rango non può decrescere su se stesso |
| Certificato vuoto | `E_RADICE_ASSENTE` |

---

## 3. Oracolo del database

### 3.1 Divisione dei compiti

DESIGN 2.4 vuole un lettore grezzo **senza generazione di mosse**. Il dominio di validità però richiede di sapere se qualcuno ha una presa. Quindi il predicato di dominio è diviso in due parti (9, D5):

- la **parte strutturale** (prese, pezzi presenti) la calcola il controllore con `verify/`;
- la **parte di memorizzazione** (materiale coperto, tratto memorizzato, valore conosciuto) la risponde il lettore grezzo, che riceve solo posizioni già passate dalla parte strutturale.

La scansione di coerenza della fase 3 deve usare **esattamente** questo predicato. Un predicato diverso tra controllore e scansione romperebbe l'argomento di DESIGN 2.5.

### 3.2 Interfaccia del lettore grezzo

Il lettore (`egdb_raw/`, o la tabella finta in fase 2) fornisce:

| Funzione | Risposta |
|---|---|
| `identita()` | (tipo, impronta del manifesto). Tipi: `kingsrow2` (V/P/S di Kingsrow, versione 2), `finta` |
| `copre(pW, dW, pB, dB, tratto)` | vero se esistono dati per quel materiale (pedine e dame bianche, pedine e dame nere) **e** per quel tratto. Per Kingsrow: al più 5 pezzi per parte e tratto memorizzato (DESIGN 4.4) |
| `valore(posizione)` | `V`, `P`, `S` (per chi muove) oppure `SCONOSCIUTO`. Precondizione: `copre(...)` vero e posizione strutturalmente nel dominio |
| `sconfitta_certificata(posizione)` | vero solo se il database ha una certificazione con ranghi delle sue etichette V/S (3.4). Kingsrow: sempre falso |

Il lettore non contiene generazione di mosse, non conosce gli obiettivi e non interpreta i valori.

### 3.3 Predicato `foglia(q)` nell'istanza dama

Il controllore calcola, nell'ordine, fermandosi al primo passo che fallisce (il motivo serve al messaggio di `E_FOGLIA_FUORI_DOMINIO`):

1. `succ(q) ≠ ∅` (altrimenti vale la regola di 1.1 e l'oracolo non si consulta);
2. chi muove non ha prese: `dv::complete_capture_sequences(q)` è vuoto;
3. l'altro giocatore non avrebbe prese se toccasse a lui: `dv::complete_capture_sequences(q')` è vuoto, dove q' è q con il tratto invertito (q' è una posizione valida: la validità non dipende dal tratto);
4. ciascun giocatore ha almeno un pezzo;
5. `copre(materiale di q, tratto(q))`;
6. `v = valore(q)` non è `SCONOSCIUTO`.

Se tutti i passi riescono: `FOGLIA(v, sconfitta_certificata(q))`. Altrimenti `NON_FOGLIA`.

Il passo 3 è quello che una "ricerca delle sole catture" dimenticherebbe (DESIGN 2.5, revisione punto 2): nella posizione `B:WK14:B10` il Nero non ha prese, ma il Bianco ne avrebbe una. Il test R4-2 lo controlla.

Il controllore **non chiama mai** `valore` su una posizione che non ha passato i passi 1–5. Un valore fuori dominio non è letto, quindi non può essere usato per errore.

### 3.4 Premesse

Il controllore non può verificare le etichette del database. Ogni risultato che usa almeno una foglia consultata nel database è valido **sotto premesse esplicite**, stampate nell'uscita (7.3):

- `PREMESSA COERENZA <tipo> <impronta> obiettivo <X>`: per ogni foglia NON_PERDE. Si scarica con la scansione di coerenza di DESIGN 2.5 completata con esito positivo su quel database e per quell'obiettivo.
- `PREMESSA RANGHI <tipo> <impronta>`: per ogni foglia PERDE. Si scarica con una certificazione con ranghi delle etichette di sconfitta di quel database. Per Kingsrow V/P/S non esiste: in pratica nessun certificato PERDE può usare foglie di Kingsrow (9, D6).

Una foglia accettata per la regola "senza mosse" non genera premesse.

Il formato del rapporto della scansione che scarica le premesse si definisce nella fase 3 (domanda aperta 9, Q2). Nessun risultato finale si accetta con premesse non scaricate.

### 3.5 Tabella finta (fase 2)

Per la fase 2 il lettore è una tabella di testo (formato in 5.4). Deve fornire:

- le stesse quattro funzioni di 3.2, con la stessa semantica;
- l'identità `finta` con impronta = SHA-256 del file normalizzato (5.1);
- la copertura per numero massimo di pezzi per parte (riga `copertura n`): `copre` è vero se entrambe le parti hanno al più n pezzi, per entrambi i tratti;
- per ogni posizione elencata un valore `V`/`P`/`S`/`?` (`?` = `SCONOSCIUTO`) e un indicatore `cert`; le posizioni coperte ma non elencate valgono `SCONOSCIUTO`;
- la possibilità di contenere **di proposito** voci per posizioni fuori dominio o con valori falsi: servono a provare che il controllore non le accetta (fuori dominio) e che il risultato resta subordinato alla premessa (valori falsi);
- nessuna generazione di mosse.

---

## 4. Composizione

### 4.1 Riferimenti e uscite

Un certificato C può rimandare ad altri certificati, prodotti da lavori separati. Ogni **riferimento** contiene:

- l'impronta di contenuto del certificato riferito (5.1);
- tipo, obiettivo e radice che il riferito dichiara (devono coincidere con la sua intestazione: altrimenti `E_RIF_INCOMPATIBILE`).

Un'**uscita** è una coppia (nodo s, riferimento R): afferma che `s ∈ N(R)`. Il controllore lo verifica cercando s nei record del riferito (`E_USCITA_NON_COPERTA` se manca). s può essere **qualsiasi** nodo del riferito, non solo la sua radice.

Un riferimento non usato da nessuna uscita è ammesso (avviso). Un'uscita non usata da nessun record è ammessa (avviso), ma è comunque controllata.

### 4.2 Compatibilità tra tipi

| C (che rimanda) | Riferito ammesso |
|---|---|
| NON_PERDE per G_X | NON_PERDE per G_X; PERDE per G_Y (se Y perde, X vince, quindi X non perde) |
| PERDE per G_X | solo PERDE per G_X |

Tutti i certificati della chiusura del principale (4.3) devono avere la stessa istanza e la stessa impronta delle regole; quelli che dichiarano un database devono dichiarare lo stesso, cioè quello caricato dal controllore. Ogni altra combinazione è `E_RIF_INCOMPATIBILE` (o `E_REGOLE` / `E_DATABASE`). Gli altri file della cartella del pacchetto, non raggiungibili dal principale, non si controllano: servono solo a risolvere i riferimenti (9.4 N10).

### 4.3 Validità congiunta

Sia **K** la **chiusura** del certificato principale: l'insieme dei certificati raggiungibili seguendo i riferimenti. K è **congiuntamente valido** se e solo se:

- **(J1)** ogni riferimento di ogni certificato di K si risolve in un file presente, integro e ben formato (`E_RIF_MANCANTE`, `E_CHECKSUM`, `E_FORMATO`);
- **(J2)** ogni coppia (C, riferito) rispetta 4.2;
- **(J3)** il grafo dei riferimenti **ristretto ai certificati PERDE** è aciclico (`E_CICLO_PERDE`);
- **(J4)** per ogni C ∈ K: ogni uscita è coperta dal riferito (4.1), la radice ha un record, e ogni record soddisfa le condizioni locali di 2.2 o 2.3, dove "coperto" vuol dire in N(C) oppure in E(C);
- **(J5)** l'intestazione del principale corrisponde alla richiesta (tipo, obiettivo, radice).

**Teorema.** Se K è congiuntamente valido, ogni nodo di ogni certificato PERDE per G_X in K è perso per X, e ogni nodo di ogni certificato NON_PERDE per G_X in K soddisfa G_X (sotto le premesse di 3.4).

*Dimostrazione.* PERDE: per (J3) i certificati PERDE si ordinano in modo che ciascuno rimandi solo a precedenti. Per induzione su quest'ordine, quando si arriva a C i nodi delle sue uscite sono già dimostrati persi, e l'argomento di 2.4 vale con le uscite come terminali. NON_PERDE: sia U l'unione dei N(C) di tutti i certificati NON_PERDE per G_X in K, più i nodi dei certificati PERDE per G_Y in K (già dimostrati vinti da X). Per (J4) ogni record NON_PERDE soddisfa le condizioni locali di 2.2 con "coperto" = "in U". U è quindi un insieme chiuso nel senso di DESIGN 2.2: X sceglie i testimoni dentro U e, entrando in un nodo PERDE per G_Y, passa alla strategia vincente di quel certificato. L'argomento di 2.4 si applica a U. ∎

### 4.4 Cicli tra certificati

- **NON_PERDE.** I riferimenti possono formare cicli (A rimanda a B e B ad A). Non è un'attestazione reciproca: il controllore non accetta mai un'uscita perché il riferito "dice" che il nodo è NON_PERDE, ma solo dopo aver controllato **tutti** i record di **tutti** i certificati della chiusura, ciascuno con tutte le sue uscite. Ciò che si verifica è la chiusura dell'unione (revisione punto 10, DESIGN 4.6). Un ciclo tra certificati che lascia scoperta un'uscita perdente fallisce con un errore locale (`E_RISPOSTA_MANCANTE`, `E_TESTIMONE_FUORI` o `E_USCITA_NON_COPERTA`) nel certificato in cui la copertura manca: per questo non serve un codice separato. Test G03-7 e G07.
- **PERDE.** Un ciclo di riferimenti tra certificati PERDE è sempre rifiutato (`E_CICLO_PERDE`), anche se ogni certificato passa i propri controlli locali: i ranghi di certificati diversi non sono confrontabili, e un ciclo può nascondere una partita infinita, cioè una patta (test G04-6). Anche un certificato PERDE che rimanda a se stesso è un ciclo.
- Un riferimento da NON_PERDE a PERDE non crea cicli rilevanti, perché un PERDE non può rimandare a un NON_PERDE.

### 4.5 Lemmi

Un **lemma** è un risultato **incondizionato e già verificato**: una tripla (tipo, obiettivo, nodo) insieme all'impronta di un certificato C tale che il nodo è in N(C) e la chiusura di C è stata verificata congiuntamente valida. Incondizionato vuol dire: nessuna dipendenza dalla pila di un lavoratore né da ipotesi esterne (DESIGN 2.3); le sole dipendenze ammesse sono le premesse dichiarate di 3.4, che il lemma eredita e che compaiono nell'uscita di chi lo cita.

- Un lemma si cita **solo** con un'uscita verso il suo certificato. Non esiste una sintassi per citare un risultato senza il certificato.
- Nella verifica completa (4.6) il certificato del lemma si ricontrolla per intero: un'impronta non sostituisce un certificato (DESIGN 4.7).
- I risultati condizionali (DESIGN 2.3) non hanno rappresentazione nel formato versione 1: o diventano incondizionati, e allora hanno un certificato, o non escono dal lavoratore.

### 4.6 Modalità di verifica

| Modalità | Comportamento | Prima riga d'uscita |
|---|---|---|
| **completa** (predefinita) | controlla ogni certificato della chiusura dall'inizio. È l'unica accettata per la prova finale (fase 9) | `VALIDO` |
| **incrementale** (`--registro`) | i certificati elencati in un registro scritto da una precedente verifica completa con lo stesso eseguibile si considerano verificati senza ricontrollarli; se un riferimento è nel registro come fallito o con un eseguibile diverso: `E_RIF_NON_VERIFICATO` | `VALIDO_INCREMENTALE` |
| **con obblighi aperti** (`--aperti`) | i riferimenti a file mancanti non sono un errore ma obblighi aperti; ogni altro errore resta tale | `NON_CONCLUSO` (mai `VALIDO`), seguita da righe `APERTO <riferimento>` |

La modalità con obblighi aperti serve al gestore per controllare un insieme candidato chiuso nella parte alta del grafo mentre alcuni lavori sono ancora in corso.

### 4.7 Uso da parte del gestore

Il gestore chiude un pezzo del suo grafo (anche ciclico, DESIGN 4.6) scrivendo un **certificato di composizione**: i nodi della parte alta sono record (`scelta`/`tutte`), le posizioni assegnate ai lavori sono uscite verso i certificati dei lavori. La verifica congiunta controlla l'unione e tutte le uscite. Nulla nel formato distingue un certificato di composizione da un altro.

---

## 5. Formati

### 5.1 Regole comuni

- **Impronta delle regole**: SHA-256 dei byte di `docs/REGOLE.md` dopo aver sostituito ogni coppia CR LF con LF. L'impronta è calcolata alla compilazione del controllore e incorporata nell'eseguibile; il controllore rifiuta un certificato con impronta diversa (`E_REGOLE`).
- **Impronta di contenuto** di un certificato:
  - binario: il campo finale del file (5.5.6), cioè SHA-256 di tutti i byte che lo precedono;
  - testo: SHA-256 dei byte del file dopo aver sostituito CR LF con LF.
- **Impronta di una tabella finta**: come per il testo.
- **Impronta del database reale**: SHA-256 del manifesto, cioè del testo formato da una riga `<nome file> <sha256 del file in esadecimale minuscolo>` per ciascun file, in ordine di nome per byte, terminate da LF. Il lettore la calcola all'apertura leggendo tutti i file.
- Esadecimale: sempre 64 cifre minuscole.

### 5.2 Testo: grafo astratto

```
GRAFO 1
nodo <id> <W|B> -> <id> <id> ...
db <id> <V|P|S> [cert]
db <id> fuori
fine
```

- `<id>`: da 1 a 32 caratteri tra `a`–`z`, `0`–`9`, `_`, il primo una lettera.
- Ogni nodo è dichiarato da una sola riga `nodo`. Dopo `->` c'è la lista dei successori, anche vuota (nodo senza mosse). Un successore deve essere dichiarato da qualche parte nel file; una lista non può ripetere un id.
- `db <id> <v> [cert]`: l'oracolo risponde `FOGLIA(v, cert)`. `db <id> fuori`: l'oracolo risponde `NON_FOGLIA` (simula un valore decodificabile fuori dominio). I nodi senza riga `db` rispondono `NON_FOGLIA`. Al più una riga `db` per nodo.
- L'ordine dei successori nella riga `nodo` è l'ordine usato per determinare il primo errore (7.1).
- L'identità del database astratto è `grafo` (nessuna impronta). Nell'istanza astratta il database `grafo` è sempre caricato, anche se il file non ha righe `db`: un certificato che dichiara `database grafo` non dà mai `E_DATABASE` (9.4 N20).
- Spazi: uno o più spazi o tabulazioni tra i simboli; righe vuote e testo da `#` a fine riga ignorati; fine riga LF o CR LF. Nient'altro dopo `fine`.
- Un grafo che viola queste regole dà `E_GRAFO_MALFORMATO` (errore dell'ingresso di prova, non del certificato).

### 5.3 Testo: certificato

```
CERTIFICATO 1
nome <etichetta>                                  (facoltativa)
istanza <astratta|dama>
tipo <NON_PERDE|PERDE>
obiettivo <W|B>
radice <nodo>
regole <esadecimale>                              (solo istanza dama, obbligatoria)
generatore <esadecimale>                          (solo istanza dama, facoltativa, informativa)
database <nessuno | grafo | kingsrow2 <esadecimale> | finta <esadecimale>>
rif <i> <sha256:<esadecimale> | nome:<etichetta>> <tipo> <obiettivo> <radice>
uscita <nodo> <i>
scelta <nodo> <testimone> [rango <k>]
tutte <nodo> [rango <k>]
foglia <nodo> [rango <k>]
fine
```

- Le righe d'intestazione compaiono **in quest'ordine**; poi zero o più righe `rif`, con indici 1, 2, 3, … consecutivi; poi le righe di corpo (`uscita`, `scelta`, `tutte`, `foglia`) in qualunque ordine; poi `fine`.
- `<nodo>`: nell'istanza astratta un id di 5.2; nell'istanza dama un FEN in **forma canonica** (INTERFACCIA_CLI 1). Un FEN non canonico o non valido, o un id non dichiarato nel grafo, dà `E_NODO_NON_VALIDO`.
- `database grafo` solo per l'istanza astratta; `kingsrow2` e `finta` solo per l'istanza dama.
- `rango <k>`: k in cifre decimali senza segno e senza zeri iniziali (salvo `0`), al più 4294967295. Obbligatorio in PERDE, vietato in NON_PERDE (`E_RECORD_MALFORMATO`).
- `nome:<etichetta>` risolve il riferimento con il certificato del pacchetto che ha quella `nome`. È ammesso solo tra file di testo, per i test scritti a mano. `sha256:` è sempre ammesso, anche verso file binari.
- Spazi, commenti e fine riga come in 5.2. In un commento è ammesso qualsiasi byte; fuori dai commenti solo spazi, tabulazioni e caratteri ASCII stampabili (un CR non seguito da LF non è un fine riga). Una riga con un byte non ammesso dà `E_FORMATO` quando la si raggiunge nell'ordine del file (9.4 N18).
- Prima riga: `CERTIFICATO <v>`. Se `<v>` è fatto di sole cifre decimali ed è diverso da `1` (anche `01`) il file è di una versione sconosciuta: `E_VERSIONE`, qualunque cosa segua. Ogni altra prima riga diversa da `CERTIFICATO 1` è `E_FORMATO` (9.4 N2).
- `<etichetta>` (riga `nome`, riferimenti `nome:`) segue la grammatica di `<id>` di 5.2 (9.4 N13).
- Una parola chiave sconosciuta, o una riga d'intestazione o `rif` sbagliata, è `E_FORMATO`. Una riga di corpo (`uscita`, `scelta`, `tutte`, `foglia`) con campi in numero o forma sbagliati (testimone mancante, campo in più, rango non valido, rango mancante in PERDE o presente in NON_PERDE, indice di `uscita` che non corrisponde a una riga `rif`) è `E_RECORD_MALFORMATO`, riportato sul nodo come scritto, o `-` se il nodo manca (9.4 N4).
- Due righe `rif` con lo stesso bersaglio scritto (`nome:x` due volte, o la stessa impronta) danno `E_DUPLICATO` (certificato che rimanda, nodo `-`). Lo stesso certificato citato una volta per nome e una per impronta dà due riferimenti distinti, ammessi (9.4 N15).
- Un file del pacchetto si trova per nome se la sua prima riga comincia con `CERTIFICATO` e la seconda è esattamente `nome <etichetta>`; il resto dell'intestazione si legge quando il riferimento si risolve (9.4 N8, N14).
- Il testo non ha somme di controllo e non ha un ordine dei record: l'ordine del file è l'ordine dei controlli.
- Il testo serve a test, grafi a mano e diagnosi. La conversione testo ↔ binario è uno strumento non fidato: il controllore accetta entrambi i formati e controlla ciò che legge.

### 5.4 Testo: tabella finta

```
TABELLA-FINTA 1
copertura <n>
<fen canonico> <V|P|S|?> [cert]
fine
```

Una posizione al più una volta. Spazi, commenti e fine riga come in 5.2. `<n>` in cifre decimali senza zeri iniziali, al più 9 cifre. Una tabella che viola queste regole è un errore d'uso, codice d'uscita 2 (9.4 N7, N19).

### 5.5 Binario, versione 1

Solo istanza dama in versione 1 (il valore 0 del campo istanza è riservato a un'eventuale istanza astratta binaria).

#### 5.5.1 Struttura del file

```
intestazione (256 byte)
sezione riferimenti   (R record da 64 byte, a blocchi)
sezione uscite        (U record da 20 byte, a blocchi)
sezione nodi          (M record da 32 byte, a blocchi)
coda (40 byte)
```

**Sezione a blocchi.** I record di una sezione si raggruppano in blocchi di `Bk` record consecutivi (l'ultimo può essere più corto). Ogni blocco è seguito dai 32 byte dello SHA-256 dei suoi byte. Una sezione con n record occupa `n·L + ⌈n/Bk⌉·32` byte; con n = 0 occupa 0 byte. In versione 1 `Bk = 65536`. L'inizio del blocco i è `offset_sezione + i·(Bk·L + 32)`. L'impronta di un blocco si controlla **prima** di interpretarne i record, anche se nel file li segue: un byte alterato in un blocco dà sempre `E_CHECKSUM`, mai un errore di campo (9.4 N3).

#### 5.5.2 Chiave di posizione (13 byte)

| Byte | Contenuto |
|---|---|
| 0 | tratto: 0 = W, 1 = B |
| 1–4 | maschera di tutti i pezzi bianchi (u32) |
| 5–8 | maschera di tutti i pezzi neri (u32) |
| 9–12 | maschera delle dame (u32) |

Il bit di valore 2^(n−1) rappresenta la casella n (1–32). Chiave valida se: tratto ∈ {0, 1}; bianchi ∩ neri = ∅; dame ⊆ bianchi ∪ neri; nessuna pedina bianca su 1–4; nessuna pedina nera su 29–32 (stessa validità di `INTERFACCIA_CLI.md`, nessun controllo sul numero di pezzi). Altrimenti `E_NODO_NON_VALIDO`.

**Ordine canonico**: confronto byte per byte delle 13 chiavi (memcmp). Con il big-endian coincide con l'ordine numerico di (tratto, bianchi, neri, dame). Lo stesso ordine definisce l'ordine dei successori (1.3).

#### 5.5.3 Intestazione (256 byte)

| Offset | Byte | Campo |
|---|---|---|
| 0 | 8 | magia, ASCII `DAMACERT` |
| 8 | 2 | versione del formato = 1 |
| 10 | 1 | istanza: 1 = dama italiana (REGOLE.md) |
| 11 | 1 | tipo: 1 = NON_PERDE, 2 = PERDE |
| 12 | 1 | obiettivo: 0 = W, 1 = B |
| 13 | 1 | canonizzazione dei colori: 0 = nessuna (unico valore ammesso in versione 1) |
| 14 | 1 | tipo di database: 0 = nessuno, 1 = kingsrow2, 2 = finta |
| 15 | 1 | riservato, 0 |
| 16 | 16 | radice: chiave (13) + 3 byte a 0 |
| 32 | 32 | impronta delle regole |
| 64 | 32 | identificativo del generatore del produttore (informativo, 9 D9) |
| 96 | 32 | impronta del database (tutti 0 se tipo 0) |
| 128 | 8 | R, numero di riferimenti |
| 136 | 8 | U, numero di uscite |
| 144 | 8 | M, numero di nodi |
| 152 | 4 | Bk = 65536 |
| 156 | 4 | riservato, 0 |
| 160 | 8 | offset della sezione riferimenti (= 256) |
| 168 | 8 | offset della sezione uscite |
| 176 | 8 | offset della sezione nodi |
| 184 | 8 | lunghezza totale del file |
| 192 | 32 | riservato, 0 |
| 224 | 32 | SHA-256 dei byte 0–223 |

Gli offset e la lunghezza devono essere esattamente quelli calcolati da R, U, M e Bk; altrimenti `E_FORMATO`.

Ordine dei controlli dell'intestazione (9.4 N2): magia (`E_FORMATO`, anche per un file di meno di 10 byte); versione (`E_VERSIONE`, qualunque sia il resto del file); tutti gli altri campi, offset e lunghezza (`E_FORMATO`); impronta dei byte 0–223 (`E_CHECKSUM`).

#### 5.5.4 Record

**Riferimento (64 byte)**, ordinati per impronta crescente, senza ripetizioni; l'indice di un riferimento è la sua posizione (da 0):

| Offset | Byte | Campo |
|---|---|---|
| 0 | 32 | impronta di contenuto del riferito |
| 32 | 1 | tipo dichiarato |
| 33 | 1 | obiettivo dichiarato |
| 34 | 2 | riservato, 0 |
| 36 | 13 | radice dichiarata |
| 49 | 15 | riservato, 0 |

**Uscita (20 byte)**, ordinate per chiave strettamente crescente:

| Offset | Byte | Campo |
|---|---|---|
| 0 | 13 | chiave del nodo |
| 13 | 3 | riservato, 0 |
| 16 | 4 | indice del riferimento (< R) |

**Nodo (32 byte)**, ordinati per chiave strettamente crescente:

| Offset | Byte | Campo |
|---|---|---|
| 0 | 13 | chiave del nodo |
| 13 | 1 | genere: 1 = scelta, 2 = tutte, 3 = foglia |
| 14 | 13 | testimone (solo `scelta`; altrimenti tutti 0) |
| 27 | 1 | riservato, 0 |
| 28 | 4 | rango (PERDE); 0 in NON_PERDE |

Un campo riservato non nullo, un genere sconosciuto, un testimone non nullo fuori da `scelta` o un rango non nullo in NON_PERDE danno `E_RECORD_MALFORMATO`. Due chiavi (o due impronte di riferimenti) uguali danno `E_DUPLICATO`; una chiave (o un'impronta di riferimento) minore della precedente dà `E_ORDINE` (9.4 N9). Una chiave non valida (5.5.2) dà `E_NODO_NON_VALIDO` con nodo `-` e la chiave in esadecimale nel dettaglio (9.4 N5). Dentro un record l'ordine è: `E_ORDINE`/`E_DUPLICATO` sulla chiave, record con la chiave di un'uscita (`E_DUPLICATO`), campi (`E_RECORD_MALFORMATO`), validità della chiave, poi del testimone (`E_NODO_NON_VALIDO`) (9.4 N11).

#### 5.5.5 Forma canonica

Dati il contenuto (tipo, obiettivo, radice, identità, insieme dei riferimenti, delle uscite e dei record), il file è unico: ordinamenti fissati, campi riservati a 0, Bk fissato. Due produttori corretti che certificano lo stesso insieme di nodi producono file che differiscono solo nei testimoni e nei ranghi; si confrontano record per record con una fusione dei due file ordinati.

#### 5.5.6 Coda (40 byte)

| Offset | Byte | Campo |
|---|---|---|
| 0 | 8 | ASCII `FINECERT` |
| 8 | 32 | SHA-256 di tutti i byte del file che precedono questo campo: è l'**impronta di contenuto** |

### 5.6 Verifica a memoria limitata

Il controllore non deve caricare un certificato binario in memoria. Procedura:

1. **Passata di integrità**, sequenziale, per ogni file della chiusura: controlla intestazione, impronta di ogni blocco, ordine stretto dei record attraverso i blocchi, coda. Intanto costruisce, per le sezioni uscite e nodi, l'**indice dei blocchi**: la prima chiave di ogni blocco (13 byte per 65536 record). Per 10^10 nodi l'indice occupa circa 2 MB.
2. **Passata dei controlli**, sequenziale sui record. Ogni domanda di appartenenza ("s ∈ N(C)?", "rango di s?", "s ∈ E(C)?", anche in un altro file) è una ricerca binaria nell'indice dei blocchi seguita da una ricerca binaria dentro un blocco. I blocchi letti passano da una cache di capacità fissata (opzione `--memoria`); ogni blocco, quando entra in cache, si ricontrolla con la sua impronta. Le ricerche sono vicine tra loro perché i successori di posizioni vicine nell'ordine tendono a esserlo, ma la correttezza non lo richiede.
3. **Alternativa a fusione esterna** (opzione `--fusione`), quando gli accessi casuali sono troppo lenti: la passata dei controlli scrive ogni domanda di appartenenza come tupla (chiave cercata, indice del record che la pone, sottoindice del controllo, rango massimo ammesso) su file temporanei; li ordina per chiave con un ordinamento esterno in memoria limitata; li fonde con le sezioni ordinate dei file interessati; raccoglie le violazioni e riporta quella con (indice del record, sottoindice) minimo. Il risultato, compreso il primo errore, deve essere identico a quello della modalità 2.

Se un certificato non sta in memoria il controllore usa una di queste due modalità; non deve mai fallire per mancanza di memoria senza dirlo (`E_INTERNO`, mai `VALIDO`). I file di testo si caricano interi: sono per definizione piccoli.

### 5.7 Scambio dei colori: non usato in versione 1

La canonizzazione posizione–obiettivo di DESIGN 4.3 (G_X(p) = G_Y(T(p))) **non** si usa in versione 1: le posizioni si memorizzano come sono, il campo `canonizzazione` vale 0 e il controllore rifiuta ogni altro valore (`E_FORMATO`). La trasformazione T non entra quindi nella base fidata in versione 1. Una versione futura potrà definire `canonizzazione = 1` (ogni coppia posizione–obiettivo memorizzata nella forma canonica, con le regole di confronto per uscite e testimoni), senza cambiare la struttura del file.

### 5.8 Versioni

Il controllore rifiuta una versione che non conosce (`E_VERSIONE`). La versione si legge subito dopo la magia, prima di ogni altro campo, così una versione futura con un'intestazione diversa dà `E_VERSIONE` e non `E_FORMATO` (9.4 N2). Ogni modifica di significato di un campo esistente richiede una nuova versione; i campi riservati permettono aggiunte. Un controllore di versione n deve continuare ad accettare i file di versione 1.

---

## 6. Oracolo di riferimento (`ref/`)

L'oracolo lavora su un grafo esplicito finito (formato 5.2) e calcola gli insiemi con definizioni di punto fisso. È volutamente ovvio: poche decine di righe.

### 6.1 Operatori

Per un obiettivo G_X e un insieme Z di nodi:

- F(Z) = { q : `tratto(q) = X` e `succ(q) ∩ Z ≠ ∅` } ∪ { q : `tratto(q) = Y` e `succ(q) ⊆ Z` }
- H(Z) = { q : `tratto(q) = X` e `succ(q) ⊆ Z` } ∪ { q : `tratto(q) = Y` e `succ(q) ∩ Z ≠ ∅` }

Entrambi sono monotoni. Si noti che un nodo di X senza mosse non è mai in F(Z) ed è sempre in H(Z); un nodo di Y senza mosse è sempre in F(Z) e mai in H(Z).

### 6.2 NON_PERDE: massimo punto fisso (sicurezza)

**NP_X = νF**, il più grande Z con Z = F(Z). È una proprietà di sicurezza: "X può restare per sempre in Z". Algoritmo:

1. Z := tutti i nodi;
2. ripeti: togli da Z ogni q con q ∉ F(Z); finché Z non cambia;
3. restituisci Z.

Un certificato per q ∈ NP_X: un record per ogni nodo di NP_X (o per quelli raggiungibili da q seguendo i testimoni), con `scelta` e come testimone il primo successore in NP_X nell'ordine della riga `nodo`, oppure `tutte`.

### 6.3 PERDE: minimo punto fisso (raggiungibilità) con ranghi

**PE_X = μH**, il più piccolo Z con Z = H(Z). Algoritmo con ranghi:

1. Z := ∅; k := 0;
2. ripeti: N := H(Z) \ Z; per ogni q ∈ N poni `rango(q) := k`; Z := Z ∪ N; k := k + 1; finché N ≠ ∅;
3. restituisci Z e i ranghi.

I ranghi così ottenuti soddisfano 2.3: un nodo di X entrato allo stadio k ha tutti i successori in stadi < k; un nodo di Y entrato allo stadio k ha almeno un successore in uno stadio < k (si prende come testimone il primo nell'ordine della riga `nodo`).

### 6.4 Dualità

Per ogni Z: V \ F(V \ Z) = H(Z) (leggi di De Morgan sulle due righe di F). Per il teorema di Knaster–Tarski, νF è l'unione degli Z con Z ⊆ F(Z) e μH l'intersezione degli Z con H(Z) ⊆ Z; e Z ⊆ F(Z) se e solo se H(V \ Z) ⊆ V \ Z. Quindi **νF = V \ μH**: ogni nodo di un grafo finito, in cui gli unici terminali sono i nodi senza mosse, è **esattamente uno** tra NON_PERDE e PERDE per G_X.

Significato di gioco: in NP_X X ha sempre una mossa che resta in NP_X e Y non ne può uscire, quindi X non è mai al tratto senza mosse (2.4); da un nodo di PE_X con rango k, Y forza X al tratto senza mosse in al più k mosse. Le due cose insieme sono impossibili, come conferma la partizione. Il valore del gioco: vince W se q ∈ PE_B; vince B se q ∈ PE_W; patta se q ∈ NP_W ∩ NP_B.

### 6.5 Con il database: insiemi certificabili

Per confrontare l'oracolo con il controllore quando il grafo ha righe `db`, l'oracolo calcola anche gli insiemi dei nodi che **ammettono un certificato** (le foglie sono facoltative, come nel controllore):

- foglia_NP(q) ⇔ `succ(q) ≠ ∅`, `foglia(q) = FOGLIA(v, ·)` e `non_perde_X(q)`;
- foglia_PE(q) ⇔ `succ(q) ≠ ∅`, `foglia(q) = FOGLIA(v, sì)` e `perde_X(q)`;
- F_c(Z) = F(Z) ∪ { q : foglia_NP(q) }, H_c(Z) = H(Z) ∪ { q : foglia_PE(q) };
- **NPc_X = νF_c**, **PEc_X = μH_c**, con gli stessi algoritmi.

Proprietà, che i test differenziali usano:

- se un certificato singolo senza uscite passa il controllore, tutti i suoi nodi stanno in NPc_X (risp. PEc_X): l'insieme dei suoi nodi è un post-punto fisso di F_c (risp. è contenuto in μH_c per induzione sul rango). Viceversa, per ogni nodo di NPc_X (risp. PEc_X) il certificato costruito come in 6.2 (6.3, con le foglie nello stadio 0) passa. Quindi esiste un certificato per q se e solo se q ∈ NPc_X (risp. PEc_X);
- se le etichette sono vere, NPc_X = NP_X e PEc_X = PE_X: in un grafo completamente espanso il database non aggiunge nulla, serve solo a non espandere;
- la dualità **non** vale in generale per gli insiemi certificabili. Un nodo in NPc_X ∩ PEc_X prova che il database è **incoerente** (test G10): l'oracolo lo segnala.

### 6.6 Uscita dell'oracolo

`python3 ref/oracolo.py <grafo>` stampa, per ogni nodo nell'ordine del file: `<id> <G_W> <G_B>` con valori `NP` o `PE` (insiemi veri, 6.2–6.3), poi una riga `.`, poi `<id> <G_W> <G_B>` per gli insiemi certificabili con valori `NP`, `PE`, `IG` (nessuno dei due) o `NP+PE` (incoerenza), poi `.`. Con `--certificato <tipo> <X> <radice>` scrive invece il certificato di testo costruito come in 6.2/6.3, oppure `NESSUNO`.

---

## 7. Errori

### 7.1 Ordine dei controlli

Il controllore riporta la **prima** violazione nell'ordine seguente. L'ordine è parte della specifica: i test confrontano codice, certificato e nodo.

Prima di tutto, nell'istanza astratta, si legge il grafo (`E_GRAFO_MALFORMATO`, uscita 2).

Gli errori d'uso (9.4 N7) non danno una riga di verdetto: messaggio su standard error, codice d'uscita 2. Sono: opzioni sbagliate, file illeggibili, tabella finta malformata, radice richiesta che non è un nodo (id non dichiarato; FEN non valido, 9.4 N16), `--db` insieme a `--grafo`, principale di un'istanza diversa da quella della verifica.

**Fase 0 — richiesta e principale.** Lettura dell'intestazione del principale, nell'ordine (9.4 N2): magia o prima riga (`E_FORMATO`), versione (`E_VERSIONE`), altri campi dell'intestazione (`E_FORMATO`), impronta dell'intestazione (`E_CHECKSUM`, solo binario); istanza diversa da quella della verifica: errore d'uso (9.4 N7); confronto con la richiesta: `E_TIPO_ERRATO`, `E_OBIETTIVO_ERRATO`, `E_RADICE_ERRATA` (radice dichiarata come scritta contro la forma canonica della richiesta, 9.4 N16); poi `E_REGOLE`, `E_DATABASE`.

**Fase 1 — chiusura.** Visita in ampiezza dei riferimenti a partire dal principale (riferimenti di ciascun certificato in ordine di indice; un certificato già visitato non si rivisita). Per ogni certificato, nell'ordine di visita: lettura completa e integrità (`E_FORMATO`, `E_VERSIONE`, `E_CHECKSUM`, `E_ORDINE`, `E_DUPLICATO`, `E_RECORD_MALFORMATO`, `E_NODO_NON_VALIDO`, nell'ordine del file; la radice per prima; dentro una riga o un record nell'ordine di questo elenco, 9.4 N11); `E_REGOLE`, `E_DATABASE`; poi, per ogni suo riferimento in ordine: risoluzione (`E_RIF_MANCANTE`; `E_DUPLICATO <nome> -` se il nome è di due file di contenuto diverso, 9.4 N6); lettura dell'intestazione del riferito, se non è già stata letta, con i suoi errori attribuiti al riferito (9.4 N8); `E_RIF_NON_VERIFICATO`; `E_RIF_INCOMPATIBILE`. A chiusura completa: `E_CICLO_PERDE`, riportato sul primo certificato, nell'ordine di visita, che sta su un ciclo.

**Fase 2 — semantica**, per ogni certificato nell'ordine di visita:

1. uscite, nell'ordine (del file per il testo, delle chiavi per il binario): `E_USCITA_NON_COPERTA`;
2. radice: `E_RADICE_ASSENTE`;
3. record, nell'ordine; per ciascun record i sottocontrolli nell'ordine:
   - `scelta`: genere (`E_TIPO_NODO`); successori vuoti (`E_X_SENZA_MOSSE` in NON_PERDE, `E_AVVERSARIO_SENZA_MOSSE` in PERDE); legalità (`E_TESTIMONE_ILLEGALE`); copertura (`E_TESTIMONE_FUORI`); rango (`E_RANGO_NON_DECRESCENTE`);
   - `tutte`: genere (`E_TIPO_NODO`); poi per ogni successore nell'ordine (1.3, 5.2): copertura (`E_RISPOSTA_MANCANTE`), rango (`E_RANGO_NON_DECRESCENTE`);
   - `foglia`: database dichiarato (`E_FOGLIA_SENZA_DATABASE`); successori vuoti (regola di 2.2/2.3: `E_X_SENZA_MOSSE` o `E_AVVERSARIO_SENZA_MOSSE`, oppure accettato); dominio (`E_FOGLIA_FUORI_DOMINIO`); etichetta (`E_FOGLIA_FALSA`); certificazione, solo PERDE (`E_SCONFITTA_NON_CERTIFICATA`).

### 7.2 Codici

| Codice | Significato | Nodo riportato |
|---|---|---|
| `E_FORMATO` | struttura del file sbagliata: magia, sintassi del testo, parola chiave sconosciuta, righe fuori ordine, offset o lunghezze incoerenti, file troncato, campo `canonizzazione` ≠ 0, `Bk` ≠ 65536, database non ammesso per l'istanza del certificato | sempre `-` (la riga nel dettaglio, 9.4 N5) |
| `E_VERSIONE` | versione del formato non supportata | `-` |
| `E_CHECKSUM` | impronta dell'intestazione, di un blocco o del file non corrispondente | `-` |
| `E_ORDINE` | record, uscite o riferimenti non in ordine crescente (binario) | il record fuori ordine |
| `E_DUPLICATO` | stessa chiave due volte (record, record e uscita, uscite, riferimenti); due certificati del pacchetto con la stessa `nome` e contenuto diverso (lo stesso contenuto sotto due percorsi è un solo file) | il secondo; per la `nome` ripetuta: certificato = la `nome`, nodo `-` (9.4 N6) |
| `E_RECORD_MALFORMATO` | record con campi non ammessi: genere ignoto, riservati non nulli, testimone fuori da `scelta`, rango mancante in PERDE o presente in NON_PERDE, rango non numerico; nel testo anche campi in numero o forma sbagliati e indice di `uscita` senza riga `rif` (9.4 N4) | il record (testo: il nodo come scritto, `-` se manca) |
| `E_NODO_NON_VALIDO` | chiave non valida (5.5.2), FEN non valido o non canonico, id non dichiarato nel grafo; vale per nodi, testimoni, uscite, radice | testo: la chiave come scritta; binario: `-`, con la chiave in esadecimale nel dettaglio (9.4 N5) |
| `E_TIPO_ERRATO` | il tipo del principale non è quello richiesto | `-` |
| `E_OBIETTIVO_ERRATO` | l'obiettivo del principale non è quello richiesto (colore sbagliato) | `-` |
| `E_RADICE_ERRATA` | la radice dichiarata non è quella richiesta | la radice dichiarata |
| `E_RADICE_ASSENTE` | la radice non ha un record | la radice |
| `E_REGOLE` | impronta delle regole diversa da quella del controllore | `-` |
| `E_DATABASE` | database dichiarato diverso da quello caricato, o dichiarato senza che ne sia caricato uno | `-` |
| `E_FOGLIA_SENZA_DATABASE` | record `foglia` in un certificato con `database nessuno` | il record |
| `E_TIPO_NODO` | genere incompatibile con tratto, tipo e obiettivo (obbligo del giocatore sbagliato, colore scambiato) | il record |
| `E_X_SENZA_MOSSE` | NON_PERDE: X al tratto senza mosse | il record |
| `E_AVVERSARIO_SENZA_MOSSE` | PERDE: Y al tratto senza mosse (lì Y perde, non vince) | il record |
| `E_TESTIMONE_ILLEGALE` | testimone non successore legale secondo il generatore fidato | il record |
| `E_TESTIMONE_FUORI` | testimone legale ma non coperto | il record |
| `E_RISPOSTA_MANCANTE` | un successore di un `tutte` non è coperto | il record (il successore nel dettaglio) |
| `E_RANGO_NON_DECRESCENTE` | PERDE: testimone o successore nel certificato con rango non minore | il record |
| `E_FOGLIA_FUORI_DOMINIO` | `foglia` su un nodo per cui l'oracolo risponde `NON_FOGLIA` (motivo di 3.3 nel dettaglio) | il record |
| `E_FOGLIA_FALSA` | foglia valida con etichetta che non sostiene l'affermazione (`non_perde_X` o `perde_X` falso) | il record |
| `E_SCONFITTA_NON_CERTIFICATA` | PERDE: etichetta di sconfitta senza certificazione | il record |
| `E_RIF_MANCANTE` | riferimento a un certificato assente dal pacchetto | `-` (riferimento nel dettaglio) |
| `E_RIF_NON_VERIFICATO` | modalità incrementale: riferito registrato come fallito o verificato da un altro eseguibile | `-` |
| `E_RIF_INCOMPATIBILE` | combinazione vietata da 4.2, riferito di un'istanza diversa da chi lo cita, o tipo/obiettivo/radice dichiarati nel riferimento diversi dall'intestazione del riferito | `-` |
| `E_USCITA_NON_COPERTA` | il nodo di un'uscita non è un record del riferito | l'uscita |
| `E_CICLO_PERDE` | ciclo di riferimenti tra certificati PERDE (attestazione circolare) | `-` |
| `E_GRAFO_MALFORMATO` | file del grafo astratto non conforme a 5.2 | `-` |
| `E_INTERNO` | errore del controllore (memoria, lettura, limite superato). Mai accompagnato da `VALIDO` | `-` |

### 7.3 Invocazione e uscita

Contratto minimo, vincolante per la suite di test (nomi delle opzioni compresi):

```
dama_verify cert --richiesta <NON_PERDE|PERDE> <W|B> <radice>
                 [--grafo <file>] [--db <kingsrow2|finta> <percorso>]
                 [--pacchetto <cartella>] [--registro <file>] [--aperti]
                 [--memoria <MiB>] [--fusione] <certificato>
```

- `--grafo` seleziona l'istanza astratta; senza, l'istanza è dama.
- La radice richiesta è un id dichiarato nel grafo (istanza astratta) o un FEN accettato da `INTERFACCIA_CLI.md`, che il controllore porta in forma canonica (istanza dama); altrimenti errore d'uso (9.4 N16).
- Il pacchetto è l'insieme dei file della cartella (più il principale); i riferimenti `sha256:` si risolvono calcolando l'impronta di ciascun file, quelli `nome:` con la riga `nome` (9.4 N14). L'identità di un file binario di meno di 40 byte (senza coda) è lo SHA-256 dei suoi byte (9.4 N21).

Uscita su standard output:

- validità: `VALIDO` (o `VALIDO_INCREMENTALE`), poi zero o più righe `PREMESSA ...` (3.4) in ordine lessicografico e senza ripetizioni, poi eventuali righe `AVVISO ...` e `INFO ...` (per esempio `INFO verificatore <impronta della build>`, `INFO generatore-produttore <esadecimale>`). Le righe `AVVISO` (4.1) sono `AVVISO riferimento-non-usato <certificato> <bersaglio come scritto: nome:x | sha256:esadecimale>` e `AVVISO uscita-non-usata <certificato> <nodo>`, per certificato nell'ordine di visita: prima i riferimenti in ordine di indice, poi le uscite nel loro ordine; un'uscita è usata se è il testimone di una `scelta` o un successore di una `tutte` dello stesso certificato (9.4 N17);
- non validità: una riga `NON_VALIDO <codice> <certificato> <nodo> [<dettaglio libero>]`, dove `<certificato>` è la `nome` (testo) se è già stata letta, altrimenti l'impronta di contenuto in esadecimale (9.4 N22), e `<nodo>` è un id, un FEN canonico, `-`, o, per gli errori di lettura del testo, il nodo come scritto (9.4 N12); `E_GRAFO_MALFORMATO` si stampa `NON_VALIDO E_GRAFO_MALFORMATO - - <dettaglio>`;
- obblighi aperti: `NON_CONCLUSO`, poi righe `APERTO <riferimento>`.

Codici di uscita: 0 valido; 1 non valido; 2 uso sbagliato o file non leggibile (come `INTERFACCIA_CLI.md`); 3 `E_INTERNO`; 4 non concluso. `E_GRAFO_MALFORMATO` esce con 2.

---

## 8. Corpus di test

### 8.1 Convenzioni

- Ogni grafo è scritto nel formato 5.2, ogni certificato nel formato 5.3, per intero.
- Tabella dei valori veri: `valore` dal punto di vista di chi vince (`VW` = vince il Bianco, `VB` = vince il Nero, `P` = patta), poi lo stato vero di G_W e G_B (`NP` = NON_PERDE, `PE` = PERDE). L'oracolo di 6.6 deve riprodurre queste tabelle.
- Salvo indicazione contraria, la richiesta è (tipo, obiettivo, radice) dell'intestazione del certificato e il pacchetto contiene solo il certificato.
- "Atteso" è la prima riga d'uscita del controllore; per `NON_VALIDO` contano codice, certificato e nodo, il dettaglio è indicativo. Le premesse attese sono indicate quando ci sono.
- Nell'istanza dama `@REGOLE@` sta per l'impronta delle regole del controllore e `@T1@`, `@T2@` per le impronte delle tabelle finte T1, T2 (8.3). Il generatore dei test le sostituisce; il controllore non accetta segnaposto.

### 8.2 Grafi astratti

#### G01 — un solo nodo, il Bianco senza mosse

```
GRAFO 1
nodo a W ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| a | W | VB | PE | NP |

**G01-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g01c1
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
fine
```

**G01-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g01c2
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a rango 0
fine
```

**G01-3** — atteso `NON_VALIDO E_TIPO_NODO g01c3 a` (in NON_PERDE per G_W, a è nodo di scelta).
```
CERTIFICATO 1
nome g01c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
tutte a
fine
```

**G01-4** — atteso `NON_VALIDO E_X_SENZA_MOSSE g01c4 a`.
```
CERTIFICATO 1
nome g01c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a a
fine
```

**G01-5** — atteso `NON_VALIDO E_AVVERSARIO_SENZA_MOSSE g01c5 a` (per G_B l'avversario è W, che qui non ha mosse: W perde, non vince).
```
CERTIFICATO 1
nome g01c5
istanza astratta
tipo PERDE
obiettivo B
radice a
database nessuno
scelta a a rango 1
fine
```

**G01-6** — atteso `NON_VALIDO E_RECORD_MALFORMATO g01c6 a` (rango mancante in PERDE).
```
CERTIFICATO 1
nome g01c6
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a
fine
```

#### G02 — nodi senza mosse per ciascun giocatore

```
GRAFO 1
nodo r W -> s t
nodo s B ->
nodo t B -> u
nodo u W ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| r | W | VW | NP | PE |
| s | B | VW | NP | PE |
| t | B | VB | PE | NP |
| u | W | VB | PE | NP |

**G02-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g02c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
fine
```

**G02-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g02c2
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r s rango 1
tutte s rango 0
fine
```

**G02-3** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g02c3
istanza astratta
tipo PERDE
obiettivo W
radice t
database nessuno
scelta t u rango 1
tutte u rango 0
fine
```

**G02-4** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g02c4
istanza astratta
tipo NON_PERDE
obiettivo B
radice t
database nessuno
scelta t u
tutte u
fine
```

**G02-5** — atteso `NON_VALIDO E_RISPOSTA_MANCANTE g02c5 t` (successore u).
```
CERTIFICATO 1
nome g02c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r t
tutte t
fine
```

**G02-6** — atteso `NON_VALIDO E_X_SENZA_MOSSE g02c6 u`.
```
CERTIFICATO 1
nome g02c6
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r t
tutte t
scelta u r
fine
```

**G02-7** — atteso `NON_VALIDO E_TIPO_NODO g02c7 r`.
```
CERTIFICATO 1
nome g02c7
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
tutte r
tutte s
fine
```

**G02-8** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g02c8 r`.
```
CERTIFICATO 1
nome g02c8
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r s rango 0
tutte s rango 0
fine
```

**G02-9** — atteso `NON_VALIDO E_AVVERSARIO_SENZA_MOSSE g02c9 u` (per G_B, u è un nodo dell'avversario W senza mosse).
```
CERTIFICATO 1
nome g02c9
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r t rango 2
tutte t rango 1
scelta u u rango 0
fine
```

**G02-10** (colore scambiato: i record di G02-1 con l'obiettivo B) — atteso `NON_VALIDO E_TIPO_NODO g02c10 r`.
```
CERTIFICATO 1
nome g02c10
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database nessuno
scelta r s
tutte s
fine
```

#### G03 — ciclo con uscita perdente (revisione, punto 3)

A è dell'avversario e può andare in B o in una sconfitta terminale di X = W; B è di X e può solo tornare in A.

```
GRAFO 1
nodo a B -> b l
nodo b W -> a
nodo l W ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| a | B | VB | PE | NP |
| b | W | VB | PE | NP |
| l | W | VB | PE | NP |

**G03-1** (il ciclo a–b sembra chiuso ma l'uscita l è omessa) — atteso `NON_VALIDO E_RISPOSTA_MANCANTE g03c1 a` (successore l).
```
CERTIFICATO 1
nome g03c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
tutte a
scelta b a
fine
```

**G03-2** — atteso `NON_VALIDO E_X_SENZA_MOSSE g03c2 l`.
```
CERTIFICATO 1
nome g03c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice b
database nessuno
scelta b a
tutte a
scelta l a
fine
```

**G03-3** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g03c3
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
scelta a l rango 1
tutte l rango 0
fine
```

**G03-4** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g03c4
istanza astratta
tipo PERDE
obiettivo W
radice b
database nessuno
tutte b rango 2
scelta a l rango 1
tutte l rango 0
fine
```

**G03-5** (strategia "vincente" che gira nel ciclo) — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g03c5 a`.
```
CERTIFICATO 1
nome g03c5
istanza astratta
tipo PERDE
obiettivo W
radice b
database nessuno
tutte b rango 2
scelta a b rango 1
fine
```

**G03-6** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g03c6
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
scelta a l
tutte l
fine
```

**G03-7** (attestazione reciproca tra due certificati: ciascuno conta sull'altro per l'uscita perdente). Pacchetto {g03x, g03y}, richiesta `NON_PERDE W a`, principale g03x — atteso `NON_VALIDO E_USCITA_NON_COPERTA g03x l`.
```
CERTIFICATO 1
nome g03x
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g03y NON_PERDE W b
tutte a
uscita b 1
uscita l 1
fine
```
```
CERTIFICATO 1
nome g03y
istanza astratta
tipo NON_PERDE
obiettivo W
radice b
database nessuno
rif 1 nome:g03x NON_PERDE W a
scelta b a
uscita a 1
fine
```

#### G04 — coppia etichettata vinta/persa in modo coerente ma patta (revisione, punto 1)

Due posizioni con una sola mossa ciascuna, che porta all'altra. Il database (bugiardo) dice: p persa per chi muove, q vinta per chi muove. Le equazioni locali V/S sono soddisfatte, il valore vero è patta.

```
GRAFO 1
nodo p W -> q
nodo q B -> p
db p S
db q V
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| p | W | P | NP | NP |
| q | B | P | NP | NP |

Insiemi certificabili (6.5): G_W: p, q `NP` (per espansione); G_B: p, q `NP`. Nessun nodo `PE`, perché le etichette di sconfitta non sono certificate.

**G04-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g04c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
tutte q
fine
```

**G04-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g04c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice p
database nessuno
tutte p
scelta q p
fine
```

**G04-3** — atteso `NON_VALIDO E_SCONFITTA_NON_CERTIFICATA g04c3 p`.
```
CERTIFICATO 1
nome g04c3
istanza astratta
tipo PERDE
obiettivo W
radice p
database grafo
foglia p rango 0
fine
```

**G04-4** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g04c4 q` (qualunque assegnazione di ranghi fallisce sul ciclo).
```
CERTIFICATO 1
nome g04c4
istanza astratta
tipo PERDE
obiettivo W
radice p
database nessuno
tutte p rango 2
scelta q p rango 1
fine
```

**G04-5** — atteso `NON_VALIDO E_FOGLIA_FALSA g04c5 p`.
```
CERTIFICATO 1
nome g04c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database grafo
foglia p
fine
```

**G04-6** (due certificati PERDE che si attestano a vicenda; ciascuno passa i propri controlli locali). Pacchetto {g04x, g04y}, richiesta `PERDE W p`, principale g04x — atteso `NON_VALIDO E_CICLO_PERDE g04x -`.
```
CERTIFICATO 1
nome g04x
istanza astratta
tipo PERDE
obiettivo W
radice p
database nessuno
rif 1 nome:g04y PERDE W q
tutte p rango 0
uscita q 1
fine
```
```
CERTIFICATO 1
nome g04y
istanza astratta
tipo PERDE
obiettivo W
radice q
database nessuno
rif 1 nome:g04x PERDE W p
scelta q p rango 0
uscita p 1
fine
```

#### G05 — trasposizione

c si raggiunge da a e da b.

```
GRAFO 1
nodo r W -> a b
nodo a B -> c
nodo b B -> c d
nodo c W -> e
nodo d W ->
nodo e B ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| r | W | VW | NP | PE |
| a | B | VW | NP | PE |
| b | B | VB | PE | NP |
| c | W | VW | NP | PE |
| d | W | VB | PE | NP |
| e | B | VW | NP | PE |

**G05-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g05c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c e
tutte e
fine
```

**G05-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g05c2
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 3
tutte a rango 2
scelta c e rango 1
tutte e rango 0
fine
```

**G05-3** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g05c3
istanza astratta
tipo PERDE
obiettivo W
radice b
database nessuno
scelta b d rango 1
tutte d rango 0
fine
```

**G05-4** — atteso `NON_VALIDO E_RISPOSTA_MANCANTE g05c4 b` (successore d).
```
CERTIFICATO 1
nome g05c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r b
tutte b
scelta c e
tutte e
fine
```

**G05-5** — atteso `NON_VALIDO E_DUPLICATO g05c5 c`.
```
CERTIFICATO 1
nome g05c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c e
tutte e
scelta c e
fine
```

**G05-6** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g05c6 a`.
```
CERTIFICATO 1
nome g05c6
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 3
tutte a rango 1
scelta c e rango 1
tutte e rango 0
fine
```

**G05-7** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g05c7
istanza astratta
tipo NON_PERDE
obiettivo B
radice b
database nessuno
scelta b d
tutte d
fine
```

#### G06 — cicli annidati

Ciclo interno c–d, cicli esterni a–b e a–b–c–d. l è un'uscita perdente per W, w per B.

```
GRAFO 1
nodo a W -> b l
nodo b B -> c a
nodo c W -> d
nodo d B -> c a w
nodo l W ->
nodo w B ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| a | W | P | NP | NP |
| b | B | P | NP | NP |
| c | W | P | NP | NP |
| d | B | P | NP | NP |
| l | W | VB | PE | NP |
| w | B | VW | NP | PE |

**G06-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g06c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a b
tutte b
scelta c d
tutte d
tutte w
fine
```

**G06-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g06c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte l
scelta b c
tutte c
scelta d c
fine
```

**G06-3** — atteso `NON_VALIDO E_RISPOSTA_MANCANTE g06c3 d` (successore w).
```
CERTIFICATO 1
nome g06c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a b
tutte b
scelta c d
tutte d
fine
```

**G06-4** — atteso `NON_VALIDO E_TESTIMONE_FUORI g06c4 d`.
```
CERTIFICATO 1
nome g06c4
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte l
scelta b c
tutte c
scelta d w
fine
```

**G06-5** — atteso `NON_VALIDO E_X_SENZA_MOSSE g06c5 w`.
```
CERTIFICATO 1
nome g06c5
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte l
scelta b c
tutte c
scelta d w
scelta w c
fine
```

**G06-6** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g06c6 d`.
```
CERTIFICATO 1
nome g06c6
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a rango 3
tutte l rango 0
scelta b c rango 2
tutte c rango 1
scelta d c rango 0
fine
```

#### G07 — ciclo che attraversa due certificati

```
GRAFO 1
nodo a W -> b z
nodo b B -> c
nodo c W -> d
nodo d B -> a
nodo z W ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| a | W | P | NP | NP |
| b | B | P | NP | NP |
| c | W | P | NP | NP |
| d | B | P | NP | NP |
| z | W | VB | PE | NP |

Certificati usati da più test:
```
CERTIFICATO 1
nome g07x
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g07y NON_PERDE W c
scelta a b
tutte b
uscita c 1
fine
```
```
CERTIFICATO 1
nome g07y
istanza astratta
tipo NON_PERDE
obiettivo W
radice c
database nessuno
rif 1 nome:g07x NON_PERDE W a
scelta c d
tutte d
uscita a 1
fine
```
```
CERTIFICATO 1
nome g07z
istanza astratta
tipo NON_PERDE
obiettivo W
radice c
database nessuno
rif 1 nome:g07w NON_PERDE W a
scelta c d
tutte d
uscita a 1
fine
```
```
CERTIFICATO 1
nome g07w
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g07z NON_PERDE W c
scelta a z
fine
```

**G07-1** — pacchetto {g07x, g07y}, richiesta `NON_PERDE W a`, principale g07x — atteso `VALIDO` (l'unione {a, b, c, d} è chiusa).

**G07-2** — pacchetto {g07x, g07y}, richiesta `NON_PERDE W c`, principale g07y — atteso `VALIDO`.

**G07-3** — pacchetto {g07x}, richiesta `NON_PERDE W a`, principale g07x — atteso `NON_VALIDO E_RIF_MANCANTE g07x -`.

**G07-4** — pacchetto {g07z, g07w}, richiesta `NON_PERDE W c`, principale g07z — atteso `NON_VALIDO E_TESTIMONE_FUORI g07w a` (l'uscita a di g07z è coperta, ma il partner del ciclo sceglie l'uscita perdente z, che non copre).

**G07-5** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g07c5
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte z
scelta b c
tutte c
scelta d a
fine
```

#### G08 — vittoria che richiede ranghi

Il Bianco vince ovunque; il Nero può tornare indietro (ciclo r–a) ma non salvarsi.

```
GRAFO 1
nodo r W -> a b
nodo a B -> r c
nodo b B -> d e
nodo c W -> t
nodo d W -> t
nodo e W -> d a
nodo t B ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| r | W | VW | NP | PE |
| a | B | VW | NP | PE |
| b | B | VW | NP | PE |
| c | W | VW | NP | PE |
| d | W | VW | NP | PE |
| e | W | VW | NP | PE |
| t | B | VW | NP | PE |

Ranghi dell'oracolo (6.3) per PERDE G_B: t 0; c 1; d 1; e 2; b 3; r 4; a 5.

**G08-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g08c1
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
scelta e d rango 2
tutte t rango 0
fine
```

**G08-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g08c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r b
tutte b
scelta d t
scelta e d
tutte t
fine
```

**G08-3** (il ciclo r–a basta per non perdere, non per vincere) — atteso `VALIDO`.
```
CERTIFICATO 1
nome g08c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c t
tutte t
fine
```

**G08-4** (la stessa strategia come PERDE) — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g08c4 a`.
```
CERTIFICATO 1
nome g08c4
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 2
tutte a rango 1
scelta c t rango 1
tutte t rango 0
fine
```

**G08-5** — atteso `NON_VALIDO E_RISPOSTA_MANCANTE g08c5 b` (successore e).
```
CERTIFICATO 1
nome g08c5
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
tutte t rango 0
fine
```

**G08-6** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g08c6 e`.
```
CERTIFICATO 1
nome g08c6
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
scelta e d rango 1
tutte t rango 0
fine
```

**G08-7** — atteso `NON_VALIDO E_RECORD_MALFORMATO g08c7 e`.
```
CERTIFICATO 1
nome g08c7
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r b rango 4
tutte b rango 3
scelta d t rango 1
scelta e d rango -1
tutte t rango 0
fine
```

#### G09 — foglie del database

Etichette vere salvo b2 (che non ha mosse e quindi non conta) e b (fuori dominio).

```
GRAFO 1
nodo r W -> a b c d
nodo a B -> a2
nodo a2 W -> a
nodo b B -> b2
nodo b2 W ->
nodo c B -> c2
nodo c2 W ->
nodo d B -> d2
nodo d2 W ->
db a P
db b fuori
db b2 V
db c V cert
db d V
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| r | W | P | NP | NP |
| a | B | P | NP | NP |
| a2 | W | P | NP | NP |
| b | B | VB | PE | NP |
| b2 | W | VB | PE | NP |
| c | B | VB | PE | NP |
| c2 | W | VB | PE | NP |
| d | B | VB | PE | NP |
| d2 | W | VB | PE | NP |

**G09-1** — atteso `VALIDO`, `PREMESSA COERENZA grafo obiettivo W`.
```
CERTIFICATO 1
nome g09c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database grafo
scelta r a
foglia a
fine
```

**G09-2** (lo stesso nodo espanso invece che usato come foglia) — atteso `VALIDO`, nessuna premessa.
```
CERTIFICATO 1
nome g09c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta a2 a
fine
```

**G09-3** — atteso `NON_VALIDO E_FOGLIA_FUORI_DOMINIO g09c3 b`.
```
CERTIFICATO 1
nome g09c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database grafo
scelta r b
foglia b
fine
```

**G09-4** — atteso `NON_VALIDO E_FOGLIA_FALSA g09c4 c`.
```
CERTIFICATO 1
nome g09c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database grafo
scelta r c
foglia c
fine
```

**G09-5** (etichetta favorevole su un nodo senza mosse: prevale la regola) — atteso `NON_VALIDO E_X_SENZA_MOSSE g09c5 b2`.
```
CERTIFICATO 1
nome g09c5
istanza astratta
tipo NON_PERDE
obiettivo W
radice b2
database grafo
foglia b2
fine
```

**G09-6** — atteso `VALIDO`, `PREMESSA RANGHI grafo`.
```
CERTIFICATO 1
nome g09c6
istanza astratta
tipo PERDE
obiettivo W
radice c
database grafo
foglia c rango 0
fine
```

**G09-7** — atteso `NON_VALIDO E_SCONFITTA_NON_CERTIFICATA g09c7 d`.
```
CERTIFICATO 1
nome g09c7
istanza astratta
tipo PERDE
obiettivo W
radice d
database grafo
foglia d rango 0
fine
```

**G09-8** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g09c8
istanza astratta
tipo PERDE
obiettivo W
radice d
database nessuno
scelta d d2 rango 1
tutte d2 rango 0
fine
```

**G09-9** — atteso `NON_VALIDO E_FOGLIA_FALSA g09c9 a`.
```
CERTIFICATO 1
nome g09c9
istanza astratta
tipo PERDE
obiettivo W
radice a
database grafo
foglia a rango 0
fine
```

**G09-10** (per NON_PERDE una vittoria non certificata basta) — atteso `VALIDO`, `PREMESSA COERENZA grafo obiettivo B`.
```
CERTIFICATO 1
nome g09c10
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database grafo
tutte r
foglia a
scelta b b2
tutte b2
foglia c
foglia d
fine
```

**G09-11** — atteso `NON_VALIDO E_FOGLIA_SENZA_DATABASE g09c11 a`.
```
CERTIFICATO 1
nome g09c11
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
foglia a
fine
```

**G09-12** (`foglia` su un nodo di X senza mosse in PERDE: accettata per regola) — atteso `VALIDO`, nessuna premessa.
```
CERTIFICATO 1
nome g09c12
istanza astratta
tipo PERDE
obiettivo W
radice b2
database grafo
foglia b2 rango 0
fine
```

#### G10 — database bugiardo: la premessa è necessaria

v è etichettata patta, ma il Nero vince.

```
GRAFO 1
nodo u W -> v
nodo v B -> w
nodo w W ->
db v P
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| u | W | VB | PE | NP |
| v | B | VB | PE | NP |
| w | W | VB | PE | NP |

Insiemi certificabili per G_W: u, v `NP+PE` (incoerenza segnalata dall'oracolo); w `PE`.

**G10-1** — atteso `VALIDO`, `PREMESSA COERENZA grafo obiettivo W`. Il risultato è falso nel grafo: la premessa non è scaricabile, perché la scansione di coerenza su questo database fallirebbe (v etichettata "W non perde", tocca al Nero, e la sua unica mossa porta in w, dove il Bianco non ha mosse).
```
CERTIFICATO 1
nome g10c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice u
database grafo
scelta u v
foglia v
fine
```

**G10-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g10c2
istanza astratta
tipo PERDE
obiettivo W
radice u
database nessuno
tutte u rango 2
scelta v w rango 1
tutte w rango 0
fine
```

#### G11 — autoanello, tratti non alternati

```
GRAFO 1
nodo a W -> a b
nodo b W ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| a | W | P | NP | NP |
| b | W | VB | PE | NP |

**G11-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g11c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a a
fine
```

**G11-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g11c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice a
database nessuno
tutte a
tutte b
fine
```

**G11-3** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g11c3 a`.
```
CERTIFICATO 1
nome g11c3
istanza astratta
tipo PERDE
obiettivo W
radice a
database nessuno
tutte a rango 1
tutte b rango 0
fine
```

**G11-4** — atteso `NON_VALIDO E_TESTIMONE_FUORI g11c4 a`.
```
CERTIFICATO 1
nome g11c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta a b
fine
```

#### G12 — strategia che richiede la scelta giusta a più livelli

```
GRAFO 1
nodo r W -> a b
nodo a B -> c d
nodo b B -> e
nodo c W -> r
nodo d W -> f g
nodo e W ->
nodo f B ->
nodo g B -> r
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| r | W | P | NP | NP |
| a | B | P | NP | NP |
| b | B | VB | PE | NP |
| c | W | P | NP | NP |
| d | W | VW | NP | PE |
| e | W | VB | PE | NP |
| f | B | VW | NP | PE |
| g | B | P | NP | NP |

**G12-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g12c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c r
scelta d f
tutte f
fine
```

**G12-2** (testimone diverso, sempre corretto) — atteso `VALIDO`.
```
CERTIFICATO 1
nome g12c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c r
scelta d g
tutte g
fine
```

**G12-3** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g12c3
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database nessuno
tutte r
scelta a c
tutte c
scelta b e
tutte e
fine
```

**G12-4** — atteso `NON_VALIDO E_TESTIMONE_ILLEGALE g12c4 d` (e è nel grafo ma non è un successore di d).
```
CERTIFICATO 1
nome g12c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r a
tutte a
scelta c r
scelta d e
fine
```

**G12-5** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g12c5
istanza astratta
tipo PERDE
obiettivo B
radice d
database nessuno
scelta d f rango 1
tutte f rango 0
fine
```

**G12-6** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g12c6 c`.
```
CERTIFICATO 1
nome g12c6
istanza astratta
tipo PERDE
obiettivo B
radice r
database nessuno
scelta r a rango 3
tutte a rango 2
scelta c r rango 1
scelta d f rango 1
tutte f rango 0
fine
```

**G12-7** — certificato g12c3, richiesta `NON_PERDE W r` — atteso `NON_VALIDO E_OBIETTIVO_ERRATO g12c3 -`.

**G12-8** — certificato g12c1, richiesta `PERDE B r` — atteso `NON_VALIDO E_TIPO_ERRATO g12c1 -`.

**G12-9** — richiesta `NON_PERDE W r` — atteso `NON_VALIDO E_RADICE_ERRATA g12c9 a`.
```
CERTIFICATO 1
nome g12c9
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
scelta r a
tutte a
scelta c r
scelta d f
tutte f
fine
```

**G12-10** — atteso `NON_VALIDO E_RADICE_ASSENTE g12c10 g`.
```
CERTIFICATO 1
nome g12c10
istanza astratta
tipo NON_PERDE
obiettivo W
radice g
database nessuno
scelta r a
tutte a
scelta c r
scelta d f
tutte f
fine
```

#### G13 — record non raggiungibili

```
GRAFO 1
nodo r W -> s
nodo s B -> r
nodo u W -> v
nodo v B ->
nodo w B -> x
nodo x W ->
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| r | W | P | NP | NP |
| s | B | P | NP | NP |
| u | W | VW | NP | PE |
| v | B | VW | NP | PE |
| w | B | VB | PE | NP |
| x | W | VB | PE | NP |

**G13-1** (record irraggiungibili ma corretti) — atteso `VALIDO`.
```
CERTIFICATO 1
nome g13c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
scelta u v
tutte v
fine
```

**G13-2** (record irraggiungibile e sbagliato) — atteso `NON_VALIDO E_RISPOSTA_MANCANTE g13c2 w` (successore x).
```
CERTIFICATO 1
nome g13c2
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
tutte w
fine
```

**G13-3** — atteso `NON_VALIDO E_X_SENZA_MOSSE g13c3 x`.
```
CERTIFICATO 1
nome g13c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
tutte w
scelta x r
fine
```

**G13-4** — atteso `NON_VALIDO E_NODO_NON_VALIDO g13c4 zz`.
```
CERTIFICATO 1
nome g13c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice r
database nessuno
scelta r s
tutte s
scelta zz s
fine
```

#### G14 — lemmi e composizione tra obiettivi

```
GRAFO 1
nodo r B -> a b
nodo a W -> c
nodo b W -> c
nodo c B -> d e
nodo d W ->
nodo e W -> c
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| r | B | VB | PE | NP |
| a | W | VB | PE | NP |
| b | W | VB | PE | NP |
| c | B | VB | PE | NP |
| d | W | VB | PE | NP |
| e | W | VB | PE | NP |

Lemma corretto g14c e lemma sbagliato g14k:
```
CERTIFICATO 1
nome g14c
istanza astratta
tipo PERDE
obiettivo W
radice c
database nessuno
scelta c d rango 1
tutte d rango 0
fine
```
```
CERTIFICATO 1
nome g14k
istanza astratta
tipo PERDE
obiettivo W
radice c
database nessuno
scelta c d rango 0
tutte d rango 0
fine
```

**G14-1** — pacchetto {g14t, g14c} — atteso `VALIDO`.
```
CERTIFICATO 1
nome g14t
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14c PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

**G14-2** (un PERDE per G_W usato come lemma in un NON_PERDE per G_B) — pacchetto {g14n, g14c} — atteso `VALIDO`.
```
CERTIFICATO 1
nome g14n
istanza astratta
tipo NON_PERDE
obiettivo B
radice r
database nessuno
rif 1 nome:g14c PERDE W c
scelta r a
tutte a
uscita c 1
fine
```

**G14-3** — pacchetto {g14m, g14c} — atteso `NON_VALIDO E_RIF_INCOMPATIBILE g14m -` (un NON_PERDE per G_W non può citare un PERDE per G_W).
```
CERTIFICATO 1
nome g14m
istanza astratta
tipo NON_PERDE
obiettivo W
radice a
database nessuno
rif 1 nome:g14c PERDE W c
scelta a c
uscita c 1
fine
```

**G14-4** — pacchetto {g14u, g14c} — atteso `NON_VALIDO E_USCITA_NON_COPERTA g14u e`.
```
CERTIFICATO 1
nome g14u
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14c PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
uscita e 1
fine
```

**G14-5** — pacchetto {g14v, g14c} — atteso `NON_VALIDO E_RIF_MANCANTE g14v -`.
```
CERTIFICATO 1
nome g14v
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:assente PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

**G14-6** (lemma sbagliato: l'errore si riporta nel lemma) — pacchetto {g14w, g14k} — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE g14k c`.
```
CERTIFICATO 1
nome g14w
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14k PERDE W c
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

**G14-7** — pacchetto {g14z, g14c} — atteso `NON_VALIDO E_RIF_INCOMPATIBILE g14z -` (radice dichiarata d, ma la radice di g14c è c).
```
CERTIFICATO 1
nome g14z
istanza astratta
tipo PERDE
obiettivo W
radice r
database nessuno
rif 1 nome:g14c PERDE W d
scelta r a rango 1
tutte a rango 0
uscita c 1
fine
```

#### G15 — obblighi del giocatore sbagliato e duplicati

```
GRAFO 1
nodo p W -> q r
nodo q B -> p
nodo r B -> p
fine
```

| nodo | tratto | valore | G_W | G_B |
|---|---|---|---|---|
| p | W | P | NP | NP |
| q | B | P | NP | NP |
| r | B | P | NP | NP |

**G15-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome g15c1
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
tutte q
fine
```

**G15-2** (lo stesso p, con l'obbligo dell'altro colore, in un altro certificato) — atteso `VALIDO`.
```
CERTIFICATO 1
nome g15c2
istanza astratta
tipo NON_PERDE
obiettivo B
radice p
database nessuno
tutte p
scelta q p
scelta r p
fine
```

**G15-3** (p con entrambi gli obblighi nello stesso certificato) — atteso `NON_VALIDO E_DUPLICATO g15c3 p`.
```
CERTIFICATO 1
nome g15c3
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
tutte q
tutte p
fine
```

**G15-4** — atteso `NON_VALIDO E_TIPO_NODO g15c4 q`.
```
CERTIFICATO 1
nome g15c4
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
scelta p q
scelta q p
fine
```

**G15-5** (lo stesso nodo come record e come uscita) — pacchetto {g15x, g15c1} — atteso `NON_VALIDO E_DUPLICATO g15x q`.
```
CERTIFICATO 1
nome g15x
istanza astratta
tipo NON_PERDE
obiettivo W
radice p
database nessuno
rif 1 nome:g15c1 NON_PERDE W p
scelta p q
tutte q
uscita q 1
fine
```

### 8.3 Posizioni reali

Successori verificati con `dama_verify succ` il 2026-11-12. Le tabelle finte:

T1:
```
TABELLA-FINTA 1
copertura 1
W:WK14:B13 V cert
B:WK14:B10 P
B:W30:BK22,K27 V
fine
```

T2 (come T1, ma la vittoria non è certificata):
```
TABELLA-FINTA 1
copertura 1
W:WK14:B13 V
B:WK14:B10 P
B:W30:BK22,K27 V
fine
```

In T1 `B:WK14:B10` è fuori dominio (il Bianco avrebbe la presa 14x5) e `B:W30:BK22,K27` non è coperta (due pezzi neri): sono lì apposta. L'etichetta di `W:WK14:B13` è vera (R3).

#### R1 — `W:W30:BK26,K27` (esempio E15a): il Bianco non ha mosse

Valore: vince il Nero. G_W `PE`, G_B `NP`.

**R1-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r1c1
istanza dama
tipo PERDE
obiettivo W
radice W:W30:BK26,K27
regole @REGOLE@
database nessuno
tutte W:W30:BK26,K27 rango 0
fine
```

**R1-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r1c2
istanza dama
tipo NON_PERDE
obiettivo B
radice W:W30:BK26,K27
regole @REGOLE@
database nessuno
tutte W:W30:BK26,K27
fine
```

**R1-3** — atteso `NON_VALIDO E_X_SENZA_MOSSE r1c3 W:W30:BK26,K27`.
```
CERTIFICATO 1
nome r1c3
istanza dama
tipo NON_PERDE
obiettivo W
radice W:W30:BK26,K27
regole @REGOLE@
database nessuno
scelta W:W30:BK26,K27 B:W26:BK27
fine
```

**R1-4** (con `--db finta T1`; etichetta assente e materiale non coperto, ma prevale la regola) — atteso `NON_VALIDO E_X_SENZA_MOSSE r1c4 W:W30:BK26,K27`.
```
CERTIFICATO 1
nome r1c4
istanza dama
tipo NON_PERDE
obiettivo W
radice W:W30:BK26,K27
regole @REGOLE@
database finta @T1@
foglia W:W30:BK26,K27
fine
```

#### R2 — `W:W30:BK22`: due mosse del Bianco, entrambe perdenti

Successori: `W:W30:BK22` → `B:W26:BK22`, `B:W27:BK22` (in quest'ordine di chiave). `B:W26:BK22` → `W:W:BK29` (presa 22x29, obbligatoria). `B:W27:BK22` → `W:W:BK31` (presa 22x31). `W:W:BK29` e `W:W:BK31`: il Bianco non ha pezzi, quindi non ha mosse. Valore: vince il Nero in 2 mosse del Nero. G_W `PE`, G_B `NP`.

**R2-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r2c1
istanza dama
tipo PERDE
obiettivo W
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22 rango 2
scelta B:W26:BK22 W:W:BK29 rango 1
scelta B:W27:BK22 W:W:BK31 rango 1
tutte W:W:BK29 rango 0
tutte W:W:BK31 rango 0
fine
```

**R2-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r2c2
istanza dama
tipo NON_PERDE
obiettivo B
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22
scelta B:W26:BK22 W:W:BK29
scelta B:W27:BK22 W:W:BK31
tutte W:W:BK29
tutte W:W:BK31
fine
```

**R2-3** — atteso `NON_VALIDO E_RISPOSTA_MANCANTE r2c3 W:W30:BK22` (successore `B:W27:BK22`).
```
CERTIFICATO 1
nome r2c3
istanza dama
tipo PERDE
obiettivo W
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22 rango 2
scelta B:W26:BK22 W:W:BK29 rango 1
tutte W:W:BK29 rango 0
fine
```

**R2-4** (testimone che ignora la presa obbligatoria) — atteso `NON_VALIDO E_TESTIMONE_ILLEGALE r2c4 B:W26:BK22`.
```
CERTIFICATO 1
nome r2c4
istanza dama
tipo NON_PERDE
obiettivo B
radice W:W30:BK22
regole @REGOLE@
database nessuno
tutte W:W30:BK22
scelta B:W26:BK22 W:W26:BK18
scelta B:W27:BK22 W:W:BK31
tutte W:W:BK31
fine
```

#### R3 — `W:WK14:B13`: vittoria del Bianco con mosse tranquille

Linea: 14-18 (la dama si mette davanti alla pedina); il Nero ha solo 13-17; 18-21 blocca la pedina in 17, che non può prendere la dama e non ha caselle libere: il Nero non ha mosse.

Successori: `W:WK14:B13` → `B:WK10:B13`, `B:WK11:B13`, `B:WK18:B13`, `B:WK19:B13`. `B:WK18:B13` → `W:WK18:B17` (unica). `W:WK18:B17` → `B:WK13:B17`, `B:WK14:B17`, `B:WK21:B17`, `B:WK22:B17`. `B:WK21:B17` → nessuna. Valore: vince il Bianco. G_W `NP`, G_B `PE`.

**R3-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r3p
istanza dama
tipo PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK18:B13 rango 3
tutte B:WK18:B13 rango 2
scelta W:WK18:B17 B:WK21:B17 rango 1
tutte B:WK21:B17 rango 0
fine
```

**R3-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r3c2
istanza dama
tipo NON_PERDE
obiettivo W
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK18:B13
tutte B:WK18:B13
scelta W:WK18:B17 B:WK21:B17
tutte B:WK21:B17
fine
```

**R3-3** — atteso `NON_VALIDO E_TESTIMONE_FUORI r3c3 W:WK14:B13`.
```
CERTIFICATO 1
nome r3c3
istanza dama
tipo PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK10:B13 rango 3
tutte B:WK18:B13 rango 2
scelta W:WK18:B17 B:WK21:B17 rango 1
tutte B:WK21:B17 rango 0
fine
```

**R3-4** — atteso `NON_VALIDO E_RISPOSTA_MANCANTE r3c4 W:WK14:B13` (primo successore non coperto nell'ordine di chiave: `B:WK10:B13`).
```
CERTIFICATO 1
nome r3c4
istanza dama
tipo NON_PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
tutte W:WK14:B13
fine
```

**R3-5** — atteso `NON_VALIDO E_RANGO_NON_DECRESCENTE r3c5 B:WK18:B13`.
```
CERTIFICATO 1
nome r3c5
istanza dama
tipo PERDE
obiettivo B
radice W:WK14:B13
regole @REGOLE@
database nessuno
scelta W:WK14:B13 B:WK18:B13 rango 3
tutte B:WK18:B13 rango 2
scelta W:WK18:B17 B:WK21:B17 rango 2
tutte B:WK21:B17 rango 0
fine
```

#### R4 — `B:WK14:B10`: posizione fuori dominio, poi foglia

Il Nero non ha prese (la pedina non prende la dama), ma il Bianco, se toccasse a lui, prenderebbe con 14x5: la posizione è fuori dominio anche se T1 contiene un valore. Unico successore: 10-13 → `W:WK14:B13`, che è nel dominio (nessuna presa per nessuno, un pezzo per parte) ed è la posizione R3. Valore: vince il Bianco. G_W `NP`, G_B `PE`.

**R4-1** (con `--db finta T1`) — atteso `VALIDO`, `PREMESSA COERENZA finta @T1@ obiettivo W`.
```
CERTIFICATO 1
nome r4c1
istanza dama
tipo NON_PERDE
obiettivo W
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
tutte B:WK14:B10
foglia W:WK14:B13
fine
```

**R4-2** (con `--db finta T1`) — atteso `NON_VALIDO E_FOGLIA_FUORI_DOMINIO r4c2 B:WK14:B10` (dettaglio: l'altro giocatore avrebbe una presa).
```
CERTIFICATO 1
nome r4c2
istanza dama
tipo NON_PERDE
obiettivo W
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
foglia B:WK14:B10
fine
```

**R4-3** (con `--db finta T1`) — atteso `VALIDO`, `PREMESSA RANGHI finta @T1@`.
```
CERTIFICATO 1
nome r4c3
istanza dama
tipo PERDE
obiettivo B
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
tutte B:WK14:B10 rango 1
foglia W:WK14:B13 rango 0
fine
```

**R4-4** — il file di R4-3 con `database finta @T2@`, eseguito con `--db finta T2` — atteso `NON_VALIDO E_SCONFITTA_NON_CERTIFICATA r4c3 W:WK14:B13`.

**R4-5** (composizione senza database) — pacchetto {r4c5, r3p} — atteso `VALIDO`, nessuna premessa.
```
CERTIFICATO 1
nome r4c5
istanza dama
tipo PERDE
obiettivo B
radice B:WK14:B10
regole @REGOLE@
database nessuno
rif 1 nome:r3p PERDE B W:WK14:B13
tutte B:WK14:B10 rango 0
uscita W:WK14:B13 1
fine
```

**R4-6** (con `--db finta T1`) — atteso `NON_VALIDO E_FOGLIA_FALSA r4c6 W:WK14:B13`.
```
CERTIFICATO 1
nome r4c6
istanza dama
tipo NON_PERDE
obiettivo B
radice B:WK14:B10
regole @REGOLE@
database finta @T1@
scelta B:WK14:B10 W:WK14:B13
foglia W:WK14:B13
fine
```

#### R5 — `B:W30:BK22,K27`: materiale non coperto

Il Nero ha cinque mosse: `W:W30:BK18,K27`, `W:W30:BK19,K27`, `W:W30:BK22,K23`, `W:W30:BK22,K31`, `W:W30:BK26,K27`. Nessuna presa per nessuno. 22-26 porta in R1, dove il Bianco non ha mosse. Valore: vince il Nero. G_W `PE`, G_B `NP`.

**R5-1** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r5c1
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK26,K27
tutte W:W30:BK26,K27
fine
```

**R5-2** — atteso `VALIDO`.
```
CERTIFICATO 1
nome r5c2
istanza dama
tipo PERDE
obiettivo W
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK26,K27 rango 1
tutte W:W30:BK26,K27 rango 0
fine
```

**R5-3** (con `--db finta T1`) — atteso `NON_VALIDO E_FOGLIA_FUORI_DOMINIO r5c3 B:W30:BK22,K27` (dettaglio: materiale non coperto).
```
CERTIFICATO 1
nome r5c3
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database finta @T1@
foglia B:W30:BK22,K27
fine
```

**R5-4** — atteso `NON_VALIDO E_TESTIMONE_ILLEGALE r5c4 B:W30:BK22,K27` (21 non è vicina di 22).
```
CERTIFICATO 1
nome r5c4
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK21,K27
fine
```

**R5-5** (FEN non canonico) — atteso `NON_VALIDO E_NODO_NON_VALIDO r5c5 W:W30:BK27,K26`.
```
CERTIFICATO 1
nome r5c5
istanza dama
tipo NON_PERDE
obiettivo B
radice B:W30:BK22,K27
regole @REGOLE@
database nessuno
scelta B:W30:BK22,K27 W:W30:BK27,K26
tutte W:W30:BK27,K26
fine
```

**R5-6** — il file di R5-1 con `regole` seguito da 64 zeri — atteso `NON_VALIDO E_REGOLE r5c1 -`.

### 8.4 Test generati

Oltre al corpus scritto, la suite deve generare:

1. **Binario.** Ogni certificato valido dell'istanza dama in 8.3 convertito in binario passa con lo stesso risultato. Mutazioni del file binario, ciascuna con il codice atteso: un byte cambiato in un blocco nodi (`E_CHECKSUM`); due record scambiati con le impronte ricalcolate (`E_ORDINE`); un record duplicato con impronte ricalcolate (`E_DUPLICATO`); un byte riservato non nullo con impronte ricalcolate (`E_RECORD_MALFORMATO`); file troncato (`E_FORMATO`); versione 2 (`E_VERSIONE`); `canonizzazione = 1` (`E_FORMATO`). Un certificato con più di 65536 record (per esempio una catena generata nell'istanza dama o un grafo PERDE costruito con l'oracolo) prova i confini tra blocchi; lo stesso file verificato con `--memoria` minima e con `--fusione` dà lo stesso risultato.
2. **Grafi casuali.** Grafi da 1 a 12 nodi, con e senza autoanelli e righe `db` (etichette vere o false). Per ogni nodo e obiettivo: l'oracolo (6.5) dice se esiste un certificato; se esiste, quello costruito dall'oracolo passa; se non esiste, ogni certificato proposto deve fallire. Mutazioni dei certificati validi (togliere un record, cambiare un testimone, cambiare un genere, abbassare un rango, invertire l'obiettivo): il controllore accetta il certificato mutato se e solo se tutti i suoi record soddisfano le condizioni locali, calcolate in modo indipendente dall'oracolo.
3. **Composizione casuale.** Un certificato valido spezzato a caso in più certificati con uscite (anche ciclici, per NON_PERDE) resta valido; un certificato PERDE spezzato in modo da creare un ciclo di riferimenti dà `E_CICLO_PERDE`.

I punti 2 e 3, e il confronto tra i due controllori indipendenti (`verify/` e `ref/`) su ogni caso, sono realizzati da `scripts/confronta_cert.py` (lanciato da `scripts/test_all.sh`; risultati della campagna grande in `scripts/RISULTATI_CONFRONTO_CERT.md`). Il punto 1 è in `verify/tests/cert_corpus.cpp`; `confronta_cert.py` vi aggiunge la conversione in binario di ogni caso dama generato e mutazioni binarie su file generati.

### 8.5 Copertura dei criteri d'uscita della fase 2

| Errore semantico (DESIGN, fase 2) | Codici | Test |
|---|---|---|
| risposta avversaria omessa | `E_RISPOSTA_MANCANTE` | G02-5, G03-1, G05-4, G06-3, R2-3, R3-4 |
| colore scambiato | `E_TIPO_NODO`, `E_OBIETTIVO_ERRATO` | G02-10, G15-4, G12-7 |
| riferimento inesistente | `E_RIF_MANCANTE` | G07-3, G14-5 |
| falsa foglia di database | `E_FOGLIA_FALSA`, `E_FOGLIA_FUORI_DOMINIO`, `E_SCONFITTA_NON_CERTIFICATA` | G04-3, G04-5, G09-3, G09-4, G09-7, R4-2, R4-4, R4-6, R5-3 |
| ciclo con uscita perdente | `E_RISPOSTA_MANCANTE`, `E_USCITA_NON_COPERTA`, `E_TESTIMONE_FUORI` | G03-1, G03-7, G07-4 |
| rango non decrescente | `E_RANGO_NON_DECRESCENTE` | G02-8, G03-5, G04-4, G08-4, G08-6, R3-5 |
| attestazione circolare | `E_CICLO_PERDE` | G04-6 |

---

## 9. Decisioni e domande aperte

### 9.1 Decisioni prese dove DESIGN lasciava spazio

| # | Decisione | Ragione |
|---|---|---|
| D1 | Un certificato valido certifica **tutti** i suoi nodi, non solo la radice; anche i record irraggiungibili si controllano | Permette di citare qualsiasi nodo come lemma e rende il controllo indipendente dalla raggiungibilità |
| D2 | Genere esplicito nel record (`scelta`/`tutte`/`foglia`), ridondante rispetto al tratto | Un colore scambiato si rileva sul primo record invece che come errore indiretto |
| D3 | "Senza mosse" prevale sempre sul database; il database non si consulta per un nodo senza mosse | Un'etichetta sbagliata su un terminale non può mai salvare X né condannarlo |
| D4 | Il testimone è la chiave completa della posizione risultante (13 byte), non un indice nella lista delle mosse | Un disaccordo tra generatori diventa un errore esplicito (`E_TESTIMONE_ILLEGALE`) invece di una mossa diversa scelta in silenzio |
| D5 | Predicato di dominio diviso: prese e pezzi presenti calcolati dal controllore con `verify/`; materiale, tratto memorizzato e valore dal lettore grezzo | DESIGN 2.4 vieta la generazione di mosse in `egdb_raw/`, ma il dominio richiede le prese |
| D6 | Le foglie PERDE richiedono `certificata = sì`; Kingsrow risponde sempre `no` | DESIGN 2.2 e revisione punto 1: un'etichetta di sconfitta non certificata è solo un indizio |
| D7 | Riferimenti NON_PERDE ciclici ammessi (si verifica l'unione); riferimenti PERDE ciclici vietati | La chiusura dell'unione è un massimo punto fisso e tollera i cicli; i ranghi di certificati diversi non si confrontano |
| D8 | Un NON_PERDE per G_X può citare un PERDE per G_Y | Una vittoria dimostrata di X è anche una non sconfitta, e i risultati vinti si riusano senza riscriverli |
| D9 | Il campo del generatore del produttore è informativo; il controllore usa sempre il proprio generatore e stampa la propria impronta di build | Il produttore usa `core/`, che non è fidato: la sua identità serve alla diagnosi, non alla validità |
| D10 | L'impronta delle regole è su `REGOLE.md` con CR LF → LF ed è incorporata nel controllore | Stessa impronta su Windows e WSL; un cambio delle regole invalida i certificati vecchi, come deve |
| D11 | SHA-256 per tutte le impronte (blocchi, file, contenuto, regole, database) | Un solo algoritmo nella base fidata, con vettori di prova pubblici |
| D12 | Interi big-endian; record a lunghezza fissa; blocchi da 65536 record con impronta | L'ordine per byte coincide con l'ordine numerico; accesso diretto ai blocchi; memoria limitata |
| D13 | Rango a 32 bit | I ranghi di stadio sono al più il numero di nodi; certificati più grandi si spezzano per composizione |
| D14 | Il primo errore è definito da un ordine fissato dei controlli, identico nelle due modalità a memoria limitata | Test riproducibili e confrontabili tra implementazioni |
| D15 | Nessuna canonizzazione dei colori in versione 1; campo riservato per la versione futura | DESIGN 4.3: il primo verificatore lavora su posizioni non canoniche; T resta fuori dalla base fidata |
| D16 | Formato binario solo per l'istanza dama | I grafi astratti sono piccoli; il codice del nucleo è comunque lo stesso |
| D17 | Testo con riferimenti `nome:` solo tra file di testo | I test scritti a mano non possono contenere impronte calcolate a mano |
| D18 | Tre modalità (completa, incrementale, con obblighi aperti), con prime righe d'uscita diverse | Il gestore ha bisogno di verifiche parziali, ma solo la completa può produrre `VALIDO` |

### 9.2 Incoerenze o punti di DESIGN.md da correggere

1. **DESIGN 2.4 punto 3 e tabella 4.2** attribuiscono a `egdb_raw/` "la definizione del dominio" e insieme vietano la generazione di mosse. Il dominio di 2.5 richiede di sapere se qualcuno ha una presa, cioè generazione di mosse. Questa specifica sposta la parte strutturale del predicato nel controllore (D5); DESIGN va allineato.
2. **DESIGN 2.2, certificato PERDE**: "foglie del database la cui etichetta di sconfitta sia stata certificata con ranghi". Con il solo database V/P/S di Kingsrow questa certificazione non esiste, quindi i certificati PERDE non possono fermarsi al database: devono espandere fino a posizioni senza mosse, o citare altri certificati PERDE. Nello scenario di patta non serve; se il valore fosse una vittoria il costo dei certificati PERDE vicino ai finali sarebbe molto più alto di quelli NON_PERDE.
3. **DESIGN fase 4**: "entrambi gli esiti (NON_PERDE e PERDE) certificati" sugli insiemi V e A. Per lo stesso motivo, sull'insieme A (database limitato a k−m pezzi) i PERDE non useranno foglie: va tenuto presente nelle quote di casi risolti.
4. **DESIGN 4.7**, "nodi completi": qui interpretato come "tutti i nodi dell'insieme, ciascuno con il suo record", senza le liste dei successori, che il controllore rigenera (DESIGN 2.2 lo richiede). Le liste dei successori nel file sarebbero inutili e pericolose.
5. **DESIGN 2.2, NON_PERDE**, primo caso: una foglia valida con X al tratto senza mosse sarebbe accettata alla lettera. La precedenza della regola (D3) chiude il caso; DESIGN può citarla.
6. **DESIGN 2.5** non dice che la scansione di coerenza e il controllore devono usare lo stesso predicato di foglia valida. È necessario: altrimenti la chiusura dimostrata dalla scansione non è quella usata dai certificati (3.1).

### 9.3 Domande aperte per il coordinatore

| # | Domanda | Proposta |
|---|---|---|
| Q1 | Congelare `REGOLE.md` prima della fase 4? Ogni modifica, anche editoriale, cambia l'impronta e invalida tutti i certificati prodotti | Congelare; le correzioni editoriali vanno in un file separato |
| Q2 | Formato del rapporto della scansione di coerenza che scarica `PREMESSA COERENZA`, e se il controllore debba leggerlo direttamente | Definirlo nella fase 3; il controllore lo legge con `--premesse` e trasforma le premesse scaricate in righe `SCARICATA` |
| Q3 | Come certificare le etichette di sconfitta di un database (`PREMESSA RANGHI`) se il valore risultasse una vittoria: MTC di Kingsrow con una scansione dei ranghi, o database proprio di `retro/` con ranghi | Decidere solo se serve; fino ad allora `sconfitta_certificata` è sempre falso per i database reali |
| Q4 | Calcolare l'impronta di tutti i file del database (oltre 100 GB) a ogni esecuzione del controllore è costoso | Obbligatorio nella verifica completa; nella incrementale ammesso un manifesto già verificato dalla stessa build |
| Q5 | Il controllore deve rifiutare certificati prodotti con un generatore di identità diversa da una lista attesa? | No (D9); semmai un avviso |
| Q6 | Serve un formato binario anche per l'istanza astratta (grafi sintetici grandi per misurare il controllore)? | Non in versione 1 |
| Q7 | Compattare il testimone in un indice di 1 byte nella versione 2, dopo le misure di dimensione dei certificati (DESIGN 8, punto 3) | Decidere dopo le misure della fase 5 |
| Q8 | Dove risiede il registro della modalità incrementale e chi lo può scrivere | Solo il controllore, in una cartella del gestore, con l'impronta della build in ogni riga |
| Q9 | Un riferimento può puntare a un certificato con un database diverso (per esempio un lemma provato senza database o con la tabella finta)? | Versione 1: no, un solo database per esecuzione; i certificati senza database sono sempre compatibili |

### 9.4 Punti lasciati aperti dal testo, decisi dopo il confronto dei due controllori

I due controllori (`verify/`, `ref/`) sono stati scritti indipendentemente da questo documento e confrontati caso per caso (`scripts/confronta_cert.py`). Dove il testo taceva o si poteva leggere in due modi, la lettura scelta è quella che segue; entrambi i controllori la applicano e il confronto la controlla. Le decisioni N1–N10 sono del coordinatore; N11–N23 sono state prese durante il confronto e il coordinatore può rivederle.

| # | Decisione | Ragione |
|---|---|---|
| N1 | Tabella di 2.5 e ordine di 7.1: prevale 7.1. `tutte` su un nodo di X senza mosse in NON_PERDE dà `E_TIPO_NODO` (il genere si controlla prima dei successori) | L'ordine dei controlli è normativo (D14); caso G01-3 |
| N2 | Intestazione, testo e binario: magia o prima riga → versione (`E_VERSIONE`) → altri campi (`E_FORMATO`) → impronta dell'intestazione (`E_CHECKSUM`). Un file di versione sconosciuta dà `E_VERSIONE` anche se il resto ha un'altra forma. Testo: `CERTIFICATO <v>` con `<v>` di sole cifre e diverso da `1` (anche `01`, anche se seguito da altri simboli) è `E_VERSIONE`; il certificato si riporta con l'impronta, perché la `nome` non è ancora stata letta | 5.8: una versione futura può cambiare tutto il resto, e il controllore deve dire "versione" e non "formato" |
| N3 | Binario: l'impronta di un blocco si controlla prima di interpretarne i record | 8.4 punto 1: un byte alterato in un blocco deve dare `E_CHECKSUM`, mai un errore di campo |
| N4 | Testo: parola chiave sconosciuta → `E_FORMATO`; parola chiave di corpo (`uscita`, `scelta`, `tutte`, `foglia`) con campi in numero o forma sbagliati (testimone mancante, campo in più, rango non valido, indice di `uscita` senza riga `rif`) → `E_RECORD_MALFORMATO`. Le righe d'intestazione e le righe `rif` sbagliate restano `E_FORMATO` | `E_RECORD_MALFORMATO` è "record con campi non ammessi" (7.2). Per le righe `rif` la scelta è nostra: i loro indici (1, 2, 3, …) sono struttura del file come l'intestazione, ed entrambi gli autori le trattavano così |
| N5 | Il nodo di una riga `E_FORMATO` è sempre `-` (il numero di riga va nel dettaglio). Una chiave binaria non valida si riporta come `-` con la chiave in esadecimale nel dettaglio | 7.3 ammette come nodo solo un id, un FEN canonico o `-` |
| N6 | Due file del pacchetto con la stessa `nome` e contenuto diverso: `E_DUPLICATO <nome> -`, rilevato quando si risolve un riferimento `nome:` a quel nome. Lo stesso contenuto sotto due percorsi è un solo file | 7.1 non dava un posto a questo controllo; un nome ambiguo non fa danno finché nessuno lo usa |
| N7 | Errori d'uso (codice 2, messaggio su standard error, nessuna riga di verdetto): principale di un'istanza diversa da quella della verifica, tabella finta malformata, radice richiesta non valida, `--db` con `--grafo`, opzioni o file sbagliati. Un grafo malformato resta `NON_VALIDO E_GRAFO_MALFORMATO - -` con codice 2. Un certificato che dichiara un database impossibile per la sua istanza (`database grafo` in dama, `finta` o `kingsrow2` nell'astratta) è `E_FORMATO` | Sono errori dell'invocazione o dell'ingresso di prova, non del certificato |
| N8 | L'intestazione di un riferito si legge quando il riferimento si risolve (serve a `E_RIF_INCOMPATIBILE`); un suo errore si attribuisce al riferito. La lettura completa avviene quando il riferito è visitato | È il primo momento in cui l'intestazione serve; attribuire l'errore a chi cita sarebbe fuorviante |
| N9 | Binario: riferimenti non ordinati per impronta → `E_ORDINE`; ripetuti → `E_DUPLICATO` | Come per uscite e nodi (5.5.4) |
| N10 | Il requisito di 4.2 (stessa istanza, regole, database) vale per la chiusura del principale, non per i file estranei della cartella | 4.3 definisce la validità sulla chiusura; un pacchetto può contenere lavori di altre richieste |
| N11 | Dentro una riga di testo o un record binario i controlli seguono l'elenco della fase 1 di 7.1: `E_FORMATO`, `E_ORDINE`, `E_DUPLICATO`, `E_RECORD_MALFORMATO`, `E_NODO_NON_VALIDO` (nodo, poi testimone). Nella lettura completa la validità della radice si controlla per prima. Riga di corpo senza nodo: `E_RECORD_MALFORMATO` con nodo `-` | Applicare alla riga lo stesso ordine dato per il file è la lettura più diretta di 7.1 |
| N12 | Per gli errori di lettura del testo (`E_DUPLICATO`, `E_RECORD_MALFORMATO`, `E_NODO_NON_VALIDO`) e per `E_RADICE_ERRATA` il nodo si stampa come scritto nel file, anche se non è un nodo valido | Il corpo lo richiede (R5-5 stampa `W:W30:BK27,K26`, non canonico); i simboli del testo sono ASCII stampabile senza spazi, quindi la riga resta leggibile |
| N13 | `<etichetta>` (riga `nome`, bersaglio `nome:`) ha la grammatica di `<id>` di 5.2 | 5.3 non la dava; la `nome` compare nell'uscita al posto del certificato e deve essere un simbolo semplice |
| N14 | La `nome` di un file del pacchetto è la sua seconda riga, se è esattamente `nome <etichetta>` e la prima comincia con `CERTIFICATO`; il resto dell'intestazione non serve per trovarlo | Così un riferito con l'intestazione rotta si trova e il suo errore si riporta su di lui (N8), invece di un `E_RIF_MANCANTE` fuorviante |
| N15 | Due righe `rif` con lo stesso bersaglio scritto: `E_DUPLICATO` (certificato che cita, nodo `-`). Lo stesso certificato citato una volta per nome e una per impronta: due riferimenti distinti, ammessi | La chiave di un riferimento è il suo bersaglio (7.2); riconoscere che due bersagli diversi indicano lo stesso file richiederebbe di risolverli durante la lettura, e il caso non ha nulla di scorretto |
| N16 | Radice richiesta: nell'istanza dama qualsiasi FEN accettato da `INTERFACCIA_CLI.md`, portato in forma canonica; nell'istanza astratta un id dichiarato; altrimenti errore d'uso. `E_RADICE_ERRATA` confronta la radice dichiarata come scritta (testo) o la sua chiave (binario) con la richiesta canonica: una radice dichiarata non canonica dà `E_RADICE_ERRATA` in fase 0, non `E_NODO_NON_VALIDO` | La riga di comando segue l'interfaccia comune (FEN tollerante); il certificato invece deve essere canonico (5.3), e la fase 0 viene prima della lettura completa |
| N17 | Righe d'avviso: `AVVISO riferimento-non-usato <certificato> <bersaglio come scritto>` e `AVVISO uscita-non-usata <certificato> <nodo>`, per certificato nell'ordine di visita, prima i riferimenti (per indice) poi le uscite (nell'ordine del file o delle chiavi). Un'uscita è usata se è il testimone di una `scelta` o un successore di una `tutte` dello stesso certificato | 4.1 chiede i due avvisi senza darne la forma; il bersaglio come scritto identifica il riferimento anche quando gli indici cambiano (il binario li riordina) |
| N18 | Testo: in un commento è ammesso qualsiasi byte; fuori dai commenti solo spazio, tabulazione e ASCII stampabile; un CR non seguito da LF non è un fine riga ed è un byte non ammesso. L'errore (`E_FORMATO`) si riporta quando la riga si raggiunge nell'ordine del file | 5.2 ignora "il testo da `#` a fine riga"; riportare l'errore nell'ordine del file mantiene D14 |
| N19 | Tabella finta: `copertura <n>` con al più 9 cifre, senza zeri iniziali | Limite pratico comune; la tabella è un ingresso di prova |
| N20 | Istanza astratta: il database `grafo` è sempre caricato, anche senza righe `db` | Il grafo è il database (5.2); senza righe `db` ogni nodo risponde `NON_FOGLIA`, che dà già il rifiuto con il codice giusto |
| N21 | L'identità di un file binario troppo corto per avere la coda (meno di 40 byte) è lo SHA-256 dei suoi byte | Serve solo a risolvere i riferimenti `sha256:`; un file così non è mai valido |
| N22 | Il `<certificato>` di una riga `NON_VALIDO` è la `nome` se è già stata letta, altrimenti l'impronta di contenuto (per esempio con `E_VERSIONE`, N2) | 7.3 dice "la `nome` (testo)"; prima di averla letta il controllore non la conosce |
| N23 | Riga `rif`: l'indice si scrive esattamente `1`, `2`, … (senza zeri iniziali); l'indice di `uscita` è un intero decimale senza zeri iniziali tra 1 e il numero di riferimenti; il rango è al più 4294967295 (5.3). Il testo non ha altri limiti di profondità o di dimensione | Il testo serve a test e grafi scritti a mano (5.3) |
