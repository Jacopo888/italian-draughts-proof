# Risoluzione debole della dama italiana — documento di progetto

Stato: bozza 2, dopo la prima revisione esterna (Astra, `docs/revisione_astra_1.md`). L'esito della revisione è nella sezione 9.
Data: 2026-11-12.

Questo documento è la fonte di verità per chi scrive codice nel progetto. Non contiene stime di durata: ogni fase si chiude quando sono soddisfatti i suoi criteri di uscita, non a una data.

---

## 1. Obiettivo

Dimostrare il valore teorico della posizione iniziale della dama italiana a gioco perfetto (soluzione debole), producendo:

1. una **dimostrazione conservata su disco e verificabile da un programma indipendente** da quello che l'ha trovata, su una macchina che non ha lo stato interno della ricerca;
2. il software per trovarla, verificarla e riprodurla;
3. un rapporto con i numeri misurati.

Il gioco studiato è: **dama italiana con le mosse del regolamento FID, senza limiti di mosse, con le partite infinite considerate patte.** È una definizione, non un'affermazione che le regole federali su ripetizione e conteggio delle mosse siano irrilevanti.

Congettura di lavoro: il valore è **patta**. Una patta dimostrata in questo modello vale anche con le regole federali complete, perché due strategie di non sconfitta restano tali se si aggiungono solo condizioni che interrompono la partita con una patta. Una vittoria richiederebbe un argomento in più.

Il progetto deve funzionare anche se il valore fosse una vittoria; quel ramo è previsto nei tipi e nei formati, ma progettato in dettaglio solo se serve.

### Fuori dall'obiettivo

- Soluzione forte (valore di ogni posizione).
- Un programma che gioca contro esseri umani, interfacce grafiche.
- Costruire database di finali oltre i 10 pezzi (leva opzionale, valutata solo sulla carta).
- Dimostrare di aver trovato "l'algoritmo più veloce possibile": il laboratorio identifica la migliore configurazione tra alternative dichiarate, sulle distribuzioni misurate.

---

## 2. Definizioni formali

### 2.1 Gioco

- Posizione = (maschera di **tutti** i pezzi bianchi, maschera di tutti i pezzi neri, maschera delle dame, giocatore al tratto). Niente contatori, niente storia.
- Chi è al tratto e non ha mosse legali **perde**.
- Una partita infinita è **patta**.
- Il valore di una posizione non dipende dalla storia. La ripetizione compare nella ricerca solo come tecnica di prova (2.3).

**La norma è il regolamento FID**, trascritto in `docs/REGOLE.md` con citazione degli articoli ed esempi risolti. Kingsrow non è arbitro delle regole. Sintesi di lavoro, subordinata a `REGOLE.md`:

- Damiera 8×8 con la casella in basso a destra scura (speculare rispetto alla dama inglese), caselle scure numerate 1–32. Il Bianco occupa le caselle 21–32 e muove per primo.
- Pedina: un passo in diagonale in avanti; cattura solo in avanti; **non può catturare una dama**.
- Dama: un passo in diagonale in ogni direzione; cattura in ogni direzione, pedine e dame.
- Una pedina che raggiunge l'ultima traversa diventa dama e la mossa termina, anche durante una cattura.
- La cattura è obbligatoria e va proseguita finché possibile. Un pezzo non può essere saltato due volte; si può ripassare da una casella vuota già attraversata.
- Priorità, come confronto ordinato tra sequenze complete di cattura: (1) numero di pezzi catturati; (2) tipo del pezzo **che cattura** (la dama prevale sulla pedina); (3) numero di dame catturate; (4) sequenza dei tipi catturati, confrontata in ordine (dama prima di pedina). Tutte le sequenze ancora equivalenti restano legali.
- Dopo aver applicato le priorità, due sequenze che producono la stessa posizione finale sono la stessa mossa.

`REGOLE.md` (regolamento tecnico FID 2025, sezione 1.1) fissa il punto (4) come confronto lessicografico della sequenza dei tipi catturati: prima la posizione della prima dama, poi della seconda, e così via. Alcune implementazioni in circolazione confrontano solo la prima dama; come decida Kingsrow non è documentato. L'esempio E8 di `REGOLE.md` distingue i due casi.

L'interfaccia comune dei generatori di mosse è in `docs/INTERFACCIA_CLI.md`.

### 2.2 Cosa si dimostra

Per ogni giocatore X, **G_X = "esiste una strategia di X che, contro ogni gioco avversario, evita la sconfitta"**.

- La posizione iniziale è patta se e solo se valgono G_Bianco e G_Nero.
- Se G_X è falso alla radice, l'avversario di X vince.

Ogni affermazione su una posizione ha uno di tre stati, distinti nei tipi del codice e nei file:

| Stato | Significato | Certificato |
|---|---|---|
| NON_PERDE | G_X vale | insieme chiuso (sotto) |
| PERDE | G_X non vale, l'avversario vince | grafo con ranghi (sotto) |
| IGNOTO | nessuna delle due cose è certificata | — |

**Certificato di NON_PERDE** per p: un insieme S con p ∈ S tale che per ogni q ∈ S vale una di queste:

- q è una **foglia valida del database** (2.5) e il database dice che X non perde;
- tocca a X e X ha almeno una mossa legale che porta in S;
- tocca all'avversario e **tutte** le sue mosse legali portano in S (se non ne ha, la condizione è soddisfatta).

X, scegliendo sempre un successore dentro S, non arriva mai in una posizione in cui è al tratto senza mosse. Una partita finita non termina con la sua sconfitta; una infinita è patta. S può contenere cicli. Il controllo è locale e non dipende dal percorso. Il verificatore **rigenera da sé le mosse dell'avversario**: non si fida della lista fornita dal produttore.

**Certificato di PERDE** per p: un grafo con un rango intero per posizione, strettamente decrescente lungo gli archi della strategia vincente dell'avversario, che termina in posizioni in cui X è al tratto senza mosse, oppure in foglie del database la cui etichetta di sconfitta sia stata a sua volta certificata con ranghi. Per il database di Kingsrow nessuna etichetta di sconfitta è oggi certificata, quindi un certificato di PERDE va espanso fino a posizioni senza mosse.

Una posizione in cui chi è al tratto non ha mosse si giudica sempre con la regola, mai con il database.

La specifica completa dei certificati (condizioni, composizione, formati, errori, raccolta di prova) è `docs/CERTIFICATI.md`.

### 2.3 Conseguenze per la ricerca

La ricerca per G_X è booleana AND/OR (nodi OR dove tocca a X) e produce risultati di tre specie:

- **PERDE da prova finita su basi valide** (assenza di mosse, o altri PERDE dello stesso tipo): indipendente dal percorso, riusabile ovunque.
- **PERDE che poggia su un'etichetta di sconfitta del database non certificata, o su un limite di ricerca**: è un *indizio*. Guida la ricerca, non entra in nessun certificato. Nello scenario di patta nessun certificato finale ne ha bisogno; un indizio sbagliato può solo far perdere lavoro o completezza.
- **NON_PERDE condizionale**: ogni risultato che dipende, direttamente o attraverso altri risultati, dall'ipotesi che un antenato sul percorso corrente sia NON_PERDE. La dipendenza **si propaga** verso l'alto attraverso i nodi AND e OR insieme all'insieme delle ipotesi. Un risultato diventa incondizionato solo quando tutte le sue ipotesi sono chiuse, cioè quando il sottografo candidato soddisfa le condizioni di 2.2. Solo i risultati incondizionati entrano nella tabella condivisa come dimostrati e possono passare tra lavori; le ipotesi sulla pila di un lavoratore non escono mai da quel lavoratore.

Il risolutore di base include da subito un meccanismo di progresso sui cicli (TCA). L'estensione delle garanzie teoriche di completezza a memoria limitata, sostituzioni in tabella e parallelismo non è data per scontata: si controlla con test.

### 2.4 Base fidata

La ricerca **non è fidata**: può essere lenta o incompleta per un errore, ma non può rendere falsa la dimostrazione, perché un risultato è accettato solo se il suo certificato passa il verificatore.

Confine esplicito della base fidata:

1. `docs/REGOLE.md`;
2. il **generatore di mosse indipendente** (`verify/`), usato per *ogni* controllo semantico: certificati, risoluzione delle posizioni escluse dal database, scansione di coerenza del database;
3. il **lettore grezzo del database**: da posizione a valore memorizzato, più copertura del materiale e colore al tratto memorizzato. Non contiene generazione di mosse. La parte del dominio che richiede le mosse (nessuna cattura per nessuno dei due colori) la valuta il controllore con il generatore indipendente;
4. il **controllore** di chiusura e di ranghi;
5. enumerazione delle posizioni, conversione degli indici, interpretazione del tratto, trasformazioni di colore, lettura dei file: tutto ciò che il verificatore usa. File incompleti, indici fuori limite e posizioni malformate vengono rifiutati.

Fuori dalla base fidata: ricerca, gestore, costruzione dei certificati, euristiche, tutto `core/`.

Le somme di controllo proteggono dagli errori hardware, non da un errore logico condiviso: per questo le regole hanno tre implementazioni indipendenti (4.2).

### 2.5 Cosa serve dal database

**Dominio.** Il database non contiene valori significativi per tutte le posizioni fino a 10 pezzi. Sono escluse almeno: le posizioni in cui chi muove ha una cattura, e quelle in cui l'altro giocatore avrebbe una cattura se toccasse a lui. Nel secondo caso chi muove può avere solo mosse tranquille (esempio: dama bianca in 14, pedina nera in 10, tratto al Nero), quindi **una ricerca delle sole catture non basta**. Un valore decodificabile fuori dal dominio non è un risultato.

Definizioni da fissare nella fase 3 leggendo documentazione e sorgenti della libreria:

- il predicato "foglia valida": posizione nel dominio, con valore letto significativo;
- la semantica di "sconosciuto", "non disponibile" ed eventuali risultati parziali;
- le posizioni fuori dominio **non sono foglie**: nei certificati si espandono con tutte le mosse legali fino a foglie valide, come qualsiasi altra posizione.

**Coerenza.** Per la patta i terminali usano solo "X non perde". Basta quindi che, per ciascun X, l'insieme delle posizioni etichettate "X non perde" sia chiuso nel senso di 2.2 **anche attraverso le posizioni escluse**. La scansione di coerenza controlla questo, con il generatore di mosse indipendente e con **lo stesso identico predicato di foglia valida usato dal controllore dei certificati** (altrimenti l'argomento non regge): per ogni foglia valida, i successori sono foglie valide con etichetta compatibile oppure posizioni escluse che si espandono (con gestione dei cicli tra posizioni escluse come piccolo calcolo di punto fisso) fino a foglie compatibili.

Due conseguenze:

- Non serve che le vittorie etichettate siano vittorie vere. La coerenza locale non lo garantirebbe (due posizioni che si rimandano l'una all'altra possono essere etichettate vinta/persa in modo coerente pur essendo patte).
- Se la scansione passa per intero con le nostre regole, il risultato non dipende da quali regole abbia usato Kingsrow per costruire i dati.

Se il valore del gioco risultasse una vittoria servirebbero etichette di sconfitta certificate con ranghi. Il database MTC di Kingsrow (2–10 pezzi) è una risorsa da studiare in quel caso, non una certificazione pronta.

---

## 3. Vincoli

### 3.1 Calcolo (cluster di calcolo, `<login-node>`)

| Risorsa | Valore |
|---|---|
| Nodi CPU | 5 (cpu01–05), ciascuno 2 × Xeon Gold 6238R = 56 core fisici, 112 thread, 503 GiB |
| Coda `cpu` | massimo 28 thread per job, 48 ore, 4 job in esecuzione per utente |
| Capacità nostra | 112 thread, l'equivalente di un nodo |
| Gestore | OpenPBS. Prenota ma non confina: non assegna CPU distinte ai job e non limita la memoria |
| Strumenti presenti | gcc/g++ 13.3, clang 18, cmake 3.28, ninja, Python 3.12, git, numactl, Open MPI 4.1. Rust assente |
| Disco | `/home` 10 GB (già oltre quota: **non scriverci**); `/work` 50 GB; scratch locale di ogni nodo, 8,7 TB, visibile dagli altri via rete; `/beegfs` 14 TB |

Non noto, da accertare: politica di cancellazione di scratch e `/beegfs`; se i nodi possono aprire connessioni tra loro; dimensione del database italiano a 10 pezzi (quello inglese era stimato 150 GB dall'autore).

### 3.2 Regole di comportamento sul cluster

- Solo coda `cpu`. La coda `gpu` e i job dell'utente che vi girano (un lavoro estraneo dello stesso utente) non si toccano.
- Ogni job dichiara thread e memoria reali; il budget di thread comprende ricerca, verifica e servizio.
- **Nessun subagente ha accesso al cluster.** Ogni comando passa dal coordinatore.
- Nessun processo persistente sul nodo di accesso.

Autorizzazione del committente (2026-11-13): il cluster si può usare **solo per il lavoro di ottimizzazione** (compilazione, dati necessari alle misure, prove di velocità e di confronto tra varianti). La campagna vera richiede un via libera separato, dopo l'ottimizzazione.

Principio per l'ottimizzazione: è l'investimento principale del progetto. Non ci si ferma agli algoritmi standard: per ogni collo di bottiglia misurato si cerca la soluzione migliore, scendendo se serve a codice di basso livello (istruzioni specifiche del processore, disposizione della memoria, formati dei dati su misura). Ogni variante veloce resta fuori dalla base fidata e si confronta con la versione semplice sugli stessi casi.

Stato sul cluster: sorgenti in `/work/<user>/dama/src`, compilati con g++ 13.3 senza avvisi; test che non richiedono il database tutti superati.

### 3.3 Sviluppo

- Il codice è scritto da subagenti Opus 5.5; il coordinatore non scrive codice.
- Ambiente locale: WSL Ubuntu (g++ 15, cmake, ninja, Python 3; 8 thread, 7 GB di RAM). Tutto ciò che richiede il database a 10 pezzi gira sul cluster.
- Il codice compila con g++ 13.3 (cluster) e g++ 15 (locale).

---

## 4. Architettura

### 4.1 Linguaggi e dipendenze

- **C++20**, CMake + Ninja, nessuna dipendenza esterna. Test come eseguibili lanciati da CTest.
- **Python 3, sola libreria standard**, per l'implementazione di riferimento, gli oracoli su grafi piccoli e gli strumenti.

### 4.2 Moduli

| Modulo | Compito | Fidato |
|---|---|---|
| `core/` | Posizione a bitboard, generatore di mosse veloce, perft | no |
| `ref/` (Python) | Regole dalla sola specifica, lente e ovvie; risolutore elementare a punto fisso per grafi piccoli | no (terza opinione) |
| `verify/` | Generatore di mosse indipendente; controllore dei certificati; risoluzione delle posizioni escluse; scansione di coerenza del database | **sì** |
| `egdb_raw/` | Lettore grezzo del database e predicato di dominio. Nessuna generazione di mosse | **sì** |
| `egdb/` | Accesso veloce per la ricerca (cache, risoluzione euristica delle posizioni escluse) | no |
| `retro/` | Analisi retrograda propria per pochi pezzi | no (oracolo indipendente) |
| `solver/` | Lavoratore: ricerca per G_X con budget; archivio dei testimoni | no |
| `manager/` | Grafo di prova persistente, distribuzione dei lavori, ripartenza | no |
| `lab/` | Banco di prova e confronto tra varianti | no |
| `ops/` | Script PBS, salvataggi, monitoraggio | no |

`core/`, `ref/` e `verify/` sono scritti da agenti diversi, ciascuno a partire dalla sola `REGOLE.md`, senza vedere il codice degli altri. `verify/` e `egdb_raw/` non collegano nulla di `core/`, `egdb/`, `solver/`.

### 4.3 Rappresentazione e simmetria

- La tabella di trasposizione memorizza la posizione intera (96 bit + tratto), non un hash troncato.
- Scambio dei colori con rotazione di 180°, T: vale **G_X(p) = G_X̄(T(p))**, non G_X(p) = G_X(T(p)). Si canonizza quindi la **coppia posizione–obiettivo**. Test obbligatori: T commuta con generazione delle mosse, promozione e lettura del database.
- La simmetria non deduce un obiettivo dall'altro alla radice, perché cambia anche chi è al tratto.
- Il verificatore, nella prima versione, lavora su posizioni non canoniche.

### 4.4 Database dei finali

Fonte: database V/P/S a 10 pezzi di Kingsrow Italian (Ed Gilbert) con la libreria `egdb_library` pubblicata dall'autore.

Fatti accertati il 2026-11-12 leggendo il pacchetto `egdb_library.zip` dell'autore (in `third_party/egdb_library/`, 99 KB: `egdb.h`, `Readme.pdf`, un programma d'esempio, due librerie di importazione):

- **Il pacchetto non contiene i sorgenti del lettore.** Il lettore è una DLL per Windows (`egdb64.dll`) distribuita con Kingsrow. Su Linux non c'è nulla di pronto.
- Nessuna licenza indicata nel pacchetto.
- Il database V/P/S italiano a 10 pezzi è la "versione 2" (file `.cpr1`, `.idx1`).
- **Copertura: al massimo 5 pezzi per parte.** Posizioni come 6 contro 4 non ci sono.
- Posizioni con una cattura per chi muove, o con una cattura per l'altro se toccasse a lui: il valore restituito è **privo di significato e non segnalato** ("whatever makes the compression work best"). Il chiamante deve escluderle da sé.
- In alcuni sottoinsiemi a 9 e 10 pezzi è memorizzato **un solo colore al tratto**; per l'altro la libreria restituisce "sconosciuto" e bisogna passare dai successori.
- Convenzione dei bit per la dama italiana: righe invertite rispetto alla dama inglese (dettagli in `egdb.h`).
- La libreria ha una funzione che controlla il CRC di ogni file.

Da risolvere nella fase 3, in quest'ordine:

1. Scrivere all'autore: permesso d'uso per la ricerca, sorgenti del lettore 8×8 o descrizione del formato, regola usata per la quarta priorità di cattura, dimensione dei dati.
2. Estrazione su Linux dei dati, distribuiti come installatore Windows più file `.bin`. Il disco del PC di sviluppo ha circa 15 GB liberi: i dati a 9 e 10 pezzi vanno direttamente sul cluster.
3. Lettura su Linux. Senza i sorgenti le strade sono: lettore proprio ricavato dal formato (l'autore ha pubblicato i sorgenti del lettore per la dama internazionale 10×10, da studiare come riferimento del formato), convalidato contro la DLL su Windows per i pezzi che stanno sul disco locale; oppure la DLL sotto un livello di compatibilità in un contenitore, solo come confronto. `egdb_raw/` è in ogni caso codice nostro, piccolo e riletto.
4. Dominio di validità (2.5): quiete rispetto alle catture di entrambi i colori, al massimo 5 pezzi per parte, colore al tratto memorizzato.
5. Memoria: file mappati condividono le pagine dei file, non cache private, indici e blocchi decompressi. "Una sola copia in memoria con quattro processi" è una proprietà **da misurare**.

Validazione incrociata: `retro/` costruisce da zero, con le regole di `core/`, il database fino a N pezzi e lo confronta posizione per posizione con Kingsrow, comprese le posizioni escluse (che `retro/` calcola). Ogni differenza va spiegata prima di procedere. Questo confronto è una prova di coerenza tra implementazioni, non la garanzia finale: quella è la scansione di 2.5.

Riserva se il database non è utilizzabile: estendere `retro/` a un database proprio. Sposta l'intera pianificazione.

### 4.5 Lavoratore (`solver/`)

```
risolvi(posizione, obiettivo G_X, budget, lemmi già verificati)
  → NON_PERDE + certificato | PERDE (+ certificato con ranghi se le basi sono valide, altrimenti indizio) | IGNOTO + dati per i figli esplorati
```

- Un lavoro è **autosufficiente**: non riceve la storia dalla radice né ipotesi esterne. Può ricevere lemmi (risultati incondizionati già verificati). Lavori con ipotesi esterne sono un'estensione possibile, solo con obblighi che il verificatore globale chiude.
- **Archivio dei testimoni separato dalla tabella di ricerca.** La tabella è sostituibile; le sottoprove e le componenti cicliche chiuse si registrano man mano in un archivio con politica di eliminazione esplicita. La ricostruzione a fine ricerca non è il meccanismo di base.
- Costo di scoperta, estrazione e verifica si misurano separatamente.
- Punto di partenza: df-pn **seriale** con TCA e dipendenze esplicite, controllabile; il parallelismo arriva dopo.

### 4.6 Gestore (`manager/`)

- Grafo persistente della parte alta, con trasposizioni unite, stato per ciascun obiettivo, e separazione netta tra **stime, ipotesi e risultati verificati**.
- Un lavoro IGNOTO restituisce dati distinti per i figli che ha esplorato; i figli non esplorati si inizializzano con un'euristica dichiarata.
- Il grafo del gestore può contenere cicli. La chiusura si ottiene **verificando insiemi candidati chiusi** nel grafo, non solo propagando dalle foglie. Riferimenti circolari tra lavori non valgono come attestazioni reciproche: si controllano l'unione e tutte le uscite.
- Scelta dei nodi: ricerca a numeri di prova a livello di lavori con pre-aggiornamento (riferimento: MF-VE, Wu et al. 2013).
- Stato su disco: registro in sola aggiunta con somme di controllo e istantanee. Operazioni ripetibili. Ogni gestore ha un identificatore di generazione; un gestore nuovo esclude i precedenti; la pubblicazione dei risultati è durevole (la rinomina atomica da sola non basta).
- Funziona con un numero variabile di job, da uno a quattro, sullo stesso nodo o su nodi diversi.

Topologia: la prima configurazione da misurare è stesso nodo, processi separati, affinità esplicita su CPU disgiunte, collocazione NUMA e memoria totale misurate. Si confrontano anche più lavori poco paralleli contro pochi lavori molto paralleli a parità di thread, e repliche per nodo NUMA delle parti più usate del database. L'alternativa su nodi diversi resta funzionante dall'inizio.

### 4.7 Certificati e conservazione

- Formato versionato, definito nella fase 2: posizione iniziale, obiettivo, identificazione di regole e database (con impronte), nodi completi, mossa testimone nei nodi di X, riferimenti alle sottoprove, ranghi dove servono.
- **Tutti i certificati da cui dipende la prova finale si conservano**, compressi e deduplicati. Quelli esplorativi non più referenziati si possono eliminare. Un'impronta non sostituisce un certificato.
- La rigenerazione è un meccanismo di recupero: il certificato rigenerato ripassa per intero dal verificatore, e i riferimenti si aggiornano.
- Lo scratch è copia operativa. La conservazione autorevole richiede uno spazio con politica e quota accertate.

---

## 5. Roadmap

Ogni fase ha criteri di uscita. "Ogni certificato prodotto passa" non basta mai da solo: i criteri includono quote di casi effettivamente risolti.

### Fase 0 — Fondamenta

Repository, compilazione, script unico che compila ed esegue tutti i test in WSL.
Uscita: lo script passa da zero.

### Fase 1 — Regole

- `docs/REGOLE.md` dal regolamento FID, con esempi normativi risolti a mano.
- Tre generatori indipendenti: `core/` (C++), `ref/` (Python), `verify/` (C++).
- Uscita: gli esempi normativi passano in tutti e tre; perft identico dalla posizione iniziale e da posizioni costruite per ogni regola; confronto mossa per mossa su posizioni casuali; test della trasformazione T.

### Fase 2 — Semantica della prova

- Formato dei due tipi di certificato; controllore in `verify/`.
- Oracolo elementare a punto fisso in `ref/` per grafi piccoli.
- Grafi scritti a mano con cicli e trasposizioni, compresi i due controesempi della revisione (ciclo con uscita perdente; coppia vinta/persa coerente ma patta).
- Uscita: il controllore accetta i certificati giusti e respinge quelli con errori **semantici**: risposta avversaria omessa, colore scambiato, riferimento inesistente, falsa foglia di database, ciclo con uscita perdente, rango non decrescente.

### Fase 3 — Database

- Punti di 4.4; `egdb_raw/`; `retro/` e confronto con Kingsrow.
- Scansione di coerenza: prima su pochi pezzi, poi misura di velocità, poi **avvio sull'intero database appena il lettore è stabile**. Nessun risultato finale è accettato prima che sia completa.
- Prime prove sul cluster: memoria reale, comportamento con più processi.
- Uscita: accordo totale con `retro/` fino a N pezzi; lettore su Linux con i 10 pezzi; dominio specificato e testato; scansione completa in corso o conclusa.

### Fase 4 — Risolutore di base e gestore minimo

- df-pn seriale con TCA, dipendenze esplicite, archivio dei testimoni.
- Gestore minimo, salvataggi, archivio delle prove; ripartenza con risultati duplicati o obsoleti.
- Insiemi con verità indipendente: posizioni piccole risolte da `retro/` e dall'oracolo a punto fisso; ablazione del database (posizioni a k pezzi con database limitato a k−m).
- Uscita: entrambi gli esiti (NON_PERDE e PERDE) certificati sugli insiemi; quota prestabilita di casi risolti; nessuna discordanza; un sottoalbero piccolo provato da zero al certificato, verificato su una macchina senza lo stato della ricerca, sopravvivendo a interruzioni forzate.

### Fase 5 — Laboratorio degli algoritmi

Scopo: trovare, misurando, la configurazione più veloce che resti corretta, e misurare i parametri che determinano il costo dell'intera prova. È la fase in cui si investe di più in sperimentazione. Comprende piccoli cicli di prova sul cluster fin dall'inizio.

**Insiemi di prova**

| Nome | Contenuto | Ruolo |
|---|---|---|
| V — verità indipendente | Posizioni piccole con valore da `retro/` e dall'oracolo | correttezza |
| A — ablazione | Posizioni a k pezzi con database limitato a k−m | correttezza e difficoltà regolabile |
| B — frontiera | Posizioni reali da 11 a 16 pezzi con database completo | costo di chiusura vicino ai finali |
| C — obblighi reali | Obblighi di prova veri dalla radice, anche lontani dai 10 pezzi e con risposte avversarie sfavorevoli alla guida | validità delle scelte per la prova intera |
| H — tenuto da parte | Campione come B e C, mai usato per scegliere varianti | giudizio finale |

Stratificazione: obiettivo, tipo di risultato, catture e minacce, mobilità, dame, cicli, trasposizioni, costo osservato. I campioni si separano per apertura e per famiglie di trasposizioni e simmetrie, per evitare contaminazione tra insiemi. L'accordo tra varianti non è verità: lo è un certificato verificato.

**Misure**

- Principale: tempo fino al certificato **verificato**, comprese estrazione e letture reali dei dati, a parità di hardware e di memoria.
- Curve "posizioni risolte entro il budget" e consumo totale di risorse. Le posizioni non risolte restano nel conto; eventuali penalità per i fuori tempo sono dichiarate come tali.
- Secondarie: nodi, nodi al secondo per core, letture del database, memoria, accelerazione a 1/7/14/28/56/112 thread, lavoro scartato, dimensione dei certificati.
- Cache fredde e calde distinte; esperimenti paralleli ripetuti; incertezza stimata per famiglie di posizioni, non per posizioni singole.

**Ipotesi e candidati** (ognuno misurato, oppure scartato con motivazione scritta)

| Ipotesi | Candidati |
|---|---|
| Migliore ordinamento | inizializzazione euristica dei numeri (df-pn+); brevi ricerche ausiliarie; valutazione a mano contro piccola rete su CPU; libro di Kingsrow come suggerimento non fidato; Expected Work Search (probabilità di successo e costo atteso) come concorrente del df-pn; focused df-pn con ampliamento progressivo |
| Meno riesplorazione | 1+ε; politica di sostituzione della tabella; riuso di sottoprove tra lavori; riuso di prove simili per simulazione; PN²; DeepPN |
| Migliore gestione dei cicli | schema GHI completo (Kishimoto–Müller); chiusura esplicita di componenti cicliche; SNDA e conteggi pesati |
| Minore costo delle letture | cache e decompressione del database; ricodifica in memoria delle parti più usate; costo delle posizioni escluse al confine; generatore di mosse; disposizione della tabella; pagine grandi; prefetch |
| Migliore distribuzione del lavoro | numeri di prova virtuali (Kaneko); SPDFPN; livello dei lavori con MF-VE; schema di Čížek 2025; granularità adattiva dei lavori; due livelli di parallelismo; NUMA; 56 contro 112 thread |
| Alternative di famiglia | alfa-beta esatto per alcune classi di lavori; ibrido come in Chinook; due obiettivi insieme contro due ricerche separate; MCTS con rete del costo di prova |

Priorità iniziali (dalla revisione): ordinamento economico con 1+ε; riuso delle sottoprove e politica della tabella; granularità dei lavori con NUMA e cache; EWS. Una rete appresa ha un bersaglio coerente con la sua ipotesi: valore V/P/S, distanza dal database e costo di certificazione sono quantità diverse, e i costi osservati sono censurati.

Scartati in partenza: tagli euristici usati come fatti dimostrati; calcolo esatto dei numeri di prova minimi su grafi generali come nucleo; riduzioni specifiche di altri giochi; un grande sistema con addestramento continuo su GPU.

**Protocollo**

- Ogni esperimento: ipotesi scritta prima, configurazione riproducibile, risultati in `lab/risultati/`.
- Si provano anche le interazioni tra modifiche, non solo le modifiche singole.
- Una modifica entra nel riferimento se migliora la misura principale oltre il rumore senza rompere test di correttezza.
- Tutti i certificati prodotti passano dal verificatore.
- Chiusura: lista esaurita, oppure guadagni delle ultime modifiche sotto una soglia fissata all'inizio; poi verifica conclusiva su C e H.

Uscita: rapporto del laboratorio; configurazione congelata; valori misurati di velocità, efficienza parallela e costo di chiusura in funzione della distanza dal database.

### Fase 6 — Gestore completo e operazioni

- Gestore completo, provato con guasti iniettati (lavori persi, risultati duplicati, file troncati, due gestori contemporanei).
- Script PBS: risorse dichiarate, arresto ordinato prima del limite, rilancio controllato con file di arresto e tetto ai rilanci.
- Disposizione dei dati e conservazione autorevole dei certificati.
- Uscita: prova completa di un sottoalbero sul cluster con interruzioni reali.

### Fase 7 — Pilota e decisione

Misure sul cluster con la configurazione congelata. Uscita: rapporto con proiezione del costo e decisione esplicita tra procedere, cercare più potenza, tornare al laboratorio, fermarsi.

### Fase 8 — Campagna

Prova di G_Bianco e G_Nero dalla posizione iniziale. Monitoraggio: parti chiuse contro aperte, ritmo di chiusura, lavoro scartato. Nessuna "percentuale di completamento" derivata dai numeri di prova.

### Fase 9 — Verifica finale e pubblicazione

Ricontrollo completo su una macchina diversa, senza lo stato della ricerca; pacchetto di riproducibilità; rapporto; citazione del cluster come richiesto da chi lo gestisce.

---

## 6. Come si lavora con gli agenti

- Ogni compito ha una scheda: scopo, file che può toccare, test di accettazione, cose vietate (cluster, download, cancellazioni fuori dalla propria cartella).
- I test di accettazione sono oracoli esterni all'autore.
- Il codice della base fidata è riletto da un secondo agente che riceve specifica e codice, non la spiegazione dell'autore.
- Le implementazioni indipendenti sono scritte da agenti che non vedono il codice l'una dell'altra.
- Revisione esterna (Astra) su codice e risultati: solo quando la chiede il committente. Il coordinatore la propone alle chiusure di fase, non la avvia da sé.
- Controllo di versione con git locale.

---

## 7. Rischi principali

| Rischio | Effetto | Contromisura |
|---|---|---|
| Regole sbagliate | Prova di un altro gioco | Norma FID con esempi; tre implementazioni; scansione del database con le nostre regole |
| Database non leggibile su Linux o non utilizzabile | Blocco | Lettore proprio; contatto con l'autore; in ultima istanza database proprio |
| Posizioni escluse dal database trattate male | Certificati falsi o scansione inutile | Dominio esplicito; posizioni escluse mai foglie; test dedicati |
| Errore nella ricerca | Lavoro sprecato | Certificati e verificatore |
| Errore nella base fidata | Dimostrazione falsa | Base piccola, confine esplicito, implementazioni indipendenti, revisione |
| Errori hardware | Dati corrotti | Somme di controllo; ricontrollo finale su macchina diversa |
| Certificati troppo grandi per il disco | Prova non conservabile | Misura precoce della dimensione; deduplicazione; spazio autorevole da accertare |
| Costo totale troppo alto | Progetto non concluso | Laboratorio e pilota prima della campagna; decisione esplicita |
| Pochi rami difficili dominano | Proiezioni sbagliate | Insiemi C e H; dati censurati; ritmo di chiusura |
| Scratch cancellato | Perdita di dati | Scratch solo come copia operativa |

---

## 8. Punti ancora aperti

1. Quarta priorità di cattura con più dame: `REGOLE.md` adotta il confronto lessicografico. Resta da scoprire quale regola ha usato Kingsrow per costruire il database; lo decide la scansione di 2.5, e un'eventuale domanda alla FID o all'autore.
2. Dominio esatto del database di Kingsrow e comportamento della libreria fuori dominio.
3. Dimensione dei certificati finali rispetto al disco disponibile.
4. Spazio di conservazione autorevole.
5. Da verificare sulle fonti prima di implementarli: il risultato di completezza di df-pn con TCA (Franz et al., IJCAI 2022) ed Expected Work Search (Randall et al., IJCAI 2024), entrambi segnalati dalla revisione e non ancora letti dal coordinatore.

---

## 8 bis. Decisioni prese dopo la specifica dei certificati

1. `REGOLE.md` si congela alla chiusura della fase 3, quando il confronto con il database ha chiarito la quarta priorità di cattura. Da lì in poi i certificati ne portano l'impronta; ogni modifica successiva è una nuova versione delle regole.
2. Il formato del rapporto della scansione di coerenza si definisce nella fase 3. Nella versione 1 il controllore stampa le premesse su cui poggia il risultato e non legge il rapporto.
3. Come certificare le sconfitte del database (necessario solo se il gioco risultasse vinto) resta rinviato.
4. Le impronte dei file del database si ricalcolano solo nella verifica completa; nei controlli ordinari basta il manifesto registrato.
5. L'identità del generatore di mosse del produttore è solo informativa.
6. Niente formato binario per i grafi astratti; la compressione del testimone si valuta dopo aver misurato la dimensione dei certificati; il registro per la modalità incrementale si definisce con il gestore; certificati dello stesso insieme dichiarano lo stesso database.
7. La modalità di controllo a ordinamento esterno, per certificati più grandi della memoria, è specificata ma si implementa quando le dimensioni misurate la rendono necessaria.

---

## 8 ter. Decisioni prese dopo la specifica del risolutore (`docs/RISOLUTORE.md`)

1. Il progresso sui cicli è garantito dalla guardia di stallo con chiusura esplicita del grafo esplorato; TCA serve all'efficienza. Il risultato di completezza attribuito dalla revisione a Franz et al. 2022 resta non verificato e non è usato.
2. Modalità predefinita dei lavori: `indizi`. `PERDE_INDIZIO` guida soltanto e non entra in nessun certificato. La modalità `certo` serve all'insieme di ablazione.
3. Soglie minime dei casi risolti nella fase 4: 100% sull'insieme V; almeno 95% e 80% per strato sull'insieme A con m = 1 e m = 2; almeno 1000 certificati NON_PERDE e 300 PERDE.
4. I certificati di ablazione dichiarano l'identità del database completo: espandere una foglia valida è sempre lecito, quindi il controllore con il database completo li accetta.
5. Il criterio di uscita della fase 4 non richiede premesse di coerenza già scaricate: i certificati con foglie oltre il punto raggiunto dalla scansione portano la premessa dichiarata.
6. Certificati condizionati alla radice del lavoro: estensione successiva, non nella base.
7. Se l'archivio dei testimoni supera il budget di memoria, il lavoro termina con IGNOTO; una politica di eliminazione si valuta nel laboratorio.
8. Soglia tra formato testo e binario dei certificati: 10^6 record. Una cartella di stato del gestore per ciascun obiettivo.
9. `egdb/` (accesso veloce non fidato) usa le posizioni escluse solo per inizializzare i numeri di prova: non le tratta mai come foglie.

---

## 8 quater. Decisioni sulla verifica del database (14 novembre 2026)

Fatti misurati (dettagli in `docs/SCANSIONE_VELOCE.md` e `docs/RISULTATI_SCANSIONE.md`):

- Fino a 8 pezzi la scansione di coerenza completa è fattibile in ore (500.000–1.000.000 di posizioni al secondo per thread).
- A 9 e 10 pezzi no: nelle fette con pedine e dame le zone di posizioni escluse (prese possibili) formano grafi di espansione da milioni di nodi; la velocità scende a circa 11.000 posizioni al secondo per thread, cioè mesi di cluster per i 10 pezzi, con unità che superano i limiti.
- Non risulta alcuna verifica indipendente pubblicata del database italiano di Gilbert.

Decisioni dell'utente:

1. **2–8 pezzi: scansione completa**, sul database completo, modalità senza simmetria. Scarica la premessa di coerenza fino a 8 pezzi.
2. **9–10 pezzi: si verifica solo ciò che la dimostrazione usa.** Le etichette di Kingsrow a 9 e 10 pezzi restano indizi: una foglia della dimostrazione con 9 o 10 pezzi va sostenuta da un certificato che prosegue dentro la zona a 9–10 pezzi (guidato dalle etichette, senza ricerca) fino a posizioni con al più 8 pezzi, dove la coerenza è scaricata. Quanto è grande questo insieme si misura nella prova pilota (fase 7).
3. **Riserva**: se l'insieme di cui al punto 2 risulta troppo grande, il risultato si enuncia con la premessa esplicita «le etichette di Kingsrow a 9 e 10 pezzi sono coerenti», non scaricata, e la coerenza è verificata fino a 8 pezzi. La premessa resta dichiarata nei certificati e potrà essere scaricata in seguito.
4. La scansione completa a 9–10 pezzi con un procedimento diverso (risolvere una sola volta le zone escluse di ogni finestra, nell'ordine delle configurazioni delle pedine) e l'uso nella prova del solo database a 8 pezzi non sono perseguiti ora.

**Aggiornamento dello stesso giorno (decisione dell'utente, che sostituisce i punti 2 e 3 quanto all'ordine dei lavori):** durante la ricerca della soluzione **ci si fida del database a 9 e 10 pezzi**. La dimostrazione si ferma alle foglie con al più 10 pezzi e porta la premessa esplicita «le etichette di Kingsrow a 9 e 10 pezzi sono coerenti», non scaricata; la coerenza è verificata fino a 8 pezzi. La verifica delle foglie a 9–10 pezzi effettivamente usate (punto 2) si valuta **dopo** aver trovato la soluzione, e solo allora si scrive lo strumento che la realizza.

Conseguenze per il progetto: lo strumento che prolunga i certificati dentro la zona a 9–10 pezzi **non è in programma prima della soluzione**; i certificati continuano a dichiarare la premessa di coerenza con l'identità del database completo, così che resti chiaro che cosa è assunto; il gestore tiene il conto delle foglie a 9–10 pezzi usate dalla dimostrazione (costa nulla e serve per decidere dopo); `riepilogo` della scansione va usato con `--pezzi 8`; il risultato finale si enuncia come «patta, con la coerenza del database verificata fino a 8 pezzi e assunta a 9 e 10», finché la verifica successiva non toglie la premessa.

---

## 9. Esito della revisione 1 (Astra)

Tutti i sedici punti sono stati accolti. In sintesi:

| # | Rilievo | Modifica |
|---|---|---|
| 1 | Il ramo FALSO non aveva garanzie; etichette di sconfitta del database non certificate | Tre stati; certificato con ranghi per PERDE; PERDE non certificato solo come indizio (2.2, 2.3) |
| 2 | Le posizioni escluse non si risolvono con le sole catture | Dominio esplicito; posizioni escluse mai foglie; scansione attraverso le escluse (2.5) |
| 3 | La condizionalità deve propagarsi | Dipendenze esplicite propagate; solo risultati incondizionati condivisi (2.3) |
| 4 | Priorità di cattura ambigue; Kingsrow non è arbitro | Norma FID; priorità come confronto ordinato (2.1) |
| 5 | Lo scambio dei colori trasforma anche l'obiettivo | Canonizzazione della coppia posizione–obiettivo (4.3) |
| 6 | Variante senza contatori da dichiarare | Definizione del gioco e trasferimento della patta (1) |
| 7 | Indipendenza del verificatore aggirabile dall'adattatore | `egdb_raw/` senza mosse; ogni controllo semantico con `verify/` (2.4, 4.2) |
| 8 | Impronte non sono certificati | Conservazione di tutti i certificati finali (4.7) |
| 9 | Estrazione a fine ricerca fragile | Archivio dei testimoni separato (4.5) |
| 10 | Contratto gestore–lavoratori insufficiente per un grafo | Dati per figlio; verifica di insiemi chiusi nel grafo (4.6) |
| 11 | Cicli da non rinviare al laboratorio | TCA nel risolutore di base (2.3, fase 4) |
| 12 | Topologia: condivisioni non garantite | Proprietà da misurare; affinità esplicita; job variabili (4.4, 4.6) |
| 13 | Insiemi di prova senza verità indipendente né campione finale | Insiemi V e H; stratificazione (fase 5) |
| 14 | Misure dei non risolti e criterio di accettazione | Curve entro budget; parità di memoria; interazioni (fase 5) |
| 15 | Candidati mancanti | EWS, focused df-pn, riuso di prove, DeepPN; laboratorio per ipotesi (fase 5) |
| 16 | Ordine delle fasi | Semantica della prova prima del risolutore; verificatore con le regole; scansione del database anticipata; gestore minimo prima del laboratorio (5) |

Una precisazione del coordinatore sul punto 4: l'accordo con Kingsrow sui valori non decide le regole, ma la scansione completa di 2.5 fatta con le nostre regole rende la prova indipendente dalle regole usate da Kingsrow.
