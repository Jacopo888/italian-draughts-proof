# La dama italiana è patta: una soluzione debole controllabile da un programma

Nella dama italiana, giocata con le regole di movimento e di presa della federazione trascritte in
[`docs/REGOLE.md`](docs/REGOLE.md), senza limite di mosse e con le partite infinite considerate patte, la posizione
iniziale è **patta**: il Bianco ha una strategia che non perde mai, e così il Nero. Ciascuna delle due affermazioni è
una chiusura di certificati accettata dal verificatore del progetto, ed entrambe sono state accettate di nuovo, record
per record, da un secondo verificatore scritto in modo indipendente. Le prove si fermano in posizioni con al più 10
pezzi, il cui valore è letto dal database dei finali di Kingsrow Italian di Ed Gilbert, e il risultato assume che le
etichette «non perde» del database siano coerenti: questo è stato verificato con una scansione completa da 2 a 8
pezzi ed è **assunto, non verificato, a 9 e 10 pezzi**.

**Stato: v1 — verifica indipendente in corso (23 novembre 2026).**

## Da dove cominciare

| | |
|---|---|
| [`docs/note/italian-draughts-is-a-draw.pdf`](docs/note/italian-draughts-is-a-draw.pdf) | la nota tecnica (in inglese): l'affermazione, come è costruita la prova, i numeri, che cosa è stato controllato, i limiti (sorgente: [`.md`](docs/note/italian-draughts-is-a-draw.md)) |
| [`docs/verification/README.md`](docs/verification/README.md) | il kit di verifica indipendente: che cosa contiene e che cosa scaricare (in inglese) |
| [`docs/verification/VERIFICATION_GUIDE.md`](docs/verification/VERIFICATION_GUIDE.md) | l'affermazione esatta, la prova da zero, sei gradini di verifica, limiti noti ed esiti degli audit (in inglese) |
| [`docs/verification/CERTIFICATE_FORMAT.md`](docs/verification/CERTIFICATE_FORMAT.md) | i file dei certificati, descritti con la precisione necessaria per scrivere un proprio verificatore |
| [`docs/GUIDA.md`](docs/GUIDA.md) | la guida operativa ai certificati finali (in italiano; in inglese `docs/en/GUIDE.md`) |
| [`docs/audit/`](docs/audit/) | i rapporti di cinque audit avversariali interni (regole, verificatore, database, catena, secondo controllo) |

## Dove sono i dati

I certificati (Bianco: 2.098 file, 134.805.448.012 byte; Nero: 3.913 file, 269.136.660.700 byte) sono ospitati a
parte, su Internet Archive: <https://archive.org/details/italian-draughts-proof-certificates>. L'elenco completo dei file, con dimensioni e numero di record, è in
[`certificates/MANIFEST.tsv`](certificates/MANIFEST.tsv); l'elenco SHA-256 dei file del database e gli script del kit
sono in questo repository.
Il database dei finali non è ridistribuito: si scarica dalla pagina del suo autore,
<http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm>, e la copia si controlla come descritto in
`VERIFICATION_GUIDE.md` 3.3.

## Che cosa c'è in questo repository

| Cartella | Contenuto |
|---|---|
| `verify/` | **fidato**: il verificatore `dama_verify` (certificati, scansione di coerenza) con un proprio generatore di mosse, C++20 |
| `egdb_raw/` | **fidato**: il lettore grezzo del database di Kingsrow Italian; nessuna generazione di mosse |
| `docs/REGOLE.md` | **fidato**: le regole del gioco; il suo SHA-256 è in ogni certificato |
| `core/` | generatore di mosse veloce a bitboard usato dal risolutore, C++20 (non fidato) |
| `ref/` | generatore di mosse di riferimento, lento, in Python, scritto dalla sola `REGOLE.md` |
| `egdb/` | lettore veloce, non fidato, dello stesso database, per la ricerca |
| `solver/` | il risolutore df-pn (lavoratore) che propone i certificati; non fidato |
| `manager/` | il gestore delle prove: divide un obiettivo in lavori, raccoglie e compone i certificati; non fidato |
| `campagna/` | la guida della campagna: dallo scheletro di una prova a un unico certificato composto |
| `corpus/` | il corpus di prova dei certificati di `docs/CERTIFICATI.md` sezione 8 |
| `docs/` | progetto, specifiche, misure e decisioni (in italiano, testo di riferimento) |
| `docs/en/` | traduzioni inglesi dei documenti di `docs/` |
| `docs/audit/`, `docs/verification/`, `docs/note/` | rapporti degli audit, documenti del kit di verifica e nota tecnica (in inglese) |
| `tools/verification/` | gli script del kit (`check_integrity.sh`, `build.sh`, `run_verifier.sh`, `run_second_checker.sh`), il manifesto del database e il piccolo esempio |
| `tools/audit/` | programmi e risultati degli audit, compreso il secondo verificatore `tools/audit/5/sc5.cpp` |
| `tools/` (altro) | strumenti di misura e di analisi dello sviluppo (`foglie_db/` conta le foglie di database delle prove) |
| `misure/` | uscite registrate delle misure, compreso il riepilogo della scansione di coerenza da 2 a 8 pezzi |
| `scripts/` | `test_all.sh` (tutti i test), confronti differenziali dei generatori di mosse e dei verificatori, script per il cluster |
| `certificates/` | l'elenco dei 6.011 file dei certificati (i file sono ospitati a parte) |
| `docker/` | l'immagine Docker del verificatore (senza database e senza certificati) |

`verify/`, `core/` e `ref/` sono tre generatori di mosse scritti in modo indipendente dalla sola `docs/REGOLE.md`;
espongono la stessa riga di comando (`succ`, `perft`, `batch`, `selftest`; [`docs/INTERFACCIA_CLI.md`](docs/INTERFACCIA_CLI.md)).
Progetto e definizioni: [`docs/DESIGN.md`](docs/DESIGN.md).

## Come si eseguono il piccolo esempio e i test

Su Linux (o WSL) con CMake ≥ 3.21, un compilatore C++20 e Ninja o make, dalla radice di un clone:

```sh
SRC=. BUILD=../build sh tools/verification/build.sh                      # compila dama_verify, egdb_tool, sc5; selftest, perft
KIT=tools/verification BUILD=../build sh tools/verification/run_verifier.sh example
KIT=tools/verification SRC=. BUILD=../build sh tools/verification/run_second_checker.sh example
```

I casi dell'esempio richiedono secondi; i quattro che leggono il database richiedono `DB28=<cartella con i 90 file da
2 a 8 pezzi>` e senza di essa sono saltati; `run_second_checker.sh` scrive i suoi log nella cartella corrente. Il
controllo delle due chiusure complete richiede i certificati e il database: `VERIFICATION_GUIDE.md` 3.4–3.5. Le
stesse verifiche con Docker, anche da Windows o macOS: [`docker/README.md`](docker/README.md); la verifica rapida,
senza i 400 GB: [`docs/QUICK_VERIFICATION.md`](docs/QUICK_VERIFICATION.md) (in inglese).

L'intera suite di test (compila `core/` e `verify/` in `~/dama-build`, esegue le loro suite CTest, l'autoverifica del
generatore Python di riferimento, il confronto differenziale dei tre generatori e dei due verificatori di
certificati):

```sh
bash scripts/test_all.sh
```

Le dimensioni si cambiano con `CONFRONTA_N`, `CONFRONTA_N_CV`, `CONFRONTA_SEED` e `JOBS`; per confronti più grandi si
usa direttamente `scripts/confronta.py`, per esempio `python3 scripts/confronta.py --impls core,verify --n 100000 --jobs 8 --seed 7`.

## Lingue

I documenti del progetto sono scritti in italiano e sono il testo di riferimento; le traduzioni inglesi della maggior
parte di essi sono in `docs/en/`. Il file delle regole `docs/REGOLE.md`, quello legato ai certificati, è in italiano.
I rapporti degli audit, il kit di verifica e la nota tecnica sono scritti in inglese. La pagina principale del
repository, in inglese, è [`README.md`](README.md); questa è una panoramica in italiano.

## Licenza e riconoscimenti

Il codice e i documenti del progetto sono distribuiti con licenza MIT (`LICENSE`); il
materiale di terzi è elencato in `THIRD_PARTY_NOTICES.md`. Il database dei finali, il motore Kingsrow e il suo libro
di aperture sono opera di **Ed Gilbert**; nessuno dei loro file è in questo repository. Le regole di presa sono quelle
della Federazione Italiana Dama, il cui regolamento è trascritto in `docs/REGOLE.md`.

## Uso di assistenti di programmazione basati su IA

Il progetto è stato svolto con assistenti di programmazione basati su IA sotto la direzione dell'autore: il codice è
stato scritto da agenti di IA, e le implementazioni indipendenti da agenti che non vedevano il codice l'uno
dell'altro (`docs/DESIGN.md` 3.3, 4.2, 6). Per questo il risultato è confezionato in modo da poter essere controllato
senza fidarsi di come il codice è stato scritto.

## Come citare

Si veda [`CITATION.cff`](CITATION.cff). Autore: Jacopo D'Abundo.
