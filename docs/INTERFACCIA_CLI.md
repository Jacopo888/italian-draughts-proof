# Interfaccia a riga di comando comune ai generatori di mosse

Le tre implementazioni indipendenti delle regole (`core/`, `verify/`, `ref/`) espongono la stessa interfaccia testuale, così si possono confrontare tra loro senza condividere codice. La norma sulle regole è `docs/REGOLE.md`.

## 1. Formato delle posizioni

FEN nello stile di CheckerBoard (REGOLE.md 7.3), senza parentesi quadre né virgolette:

```
<tratto>:W<pezzi bianchi>:B<pezzi neri>
```

- `<tratto>`: `W` (muove il Bianco) oppure `B` (muove il Nero).
- Ogni lista: numeri di casella 1–32 separati da virgole; `K` davanti al numero indica una dama.
- Una lista può essere vuota: `W:W:B1`.

**In lettura** si accettano: pezzi in qualunque ordine dentro ciascuna lista, un punto finale, l'involucro `[FEN "..."]`, spazi attorno all'intera stringa.

Tutto il resto si **rifiuta**, in modo identico nelle tre implementazioni:

- lettere minuscole (`w`, `b`, `k`);
- la lista dei neri prima di quella dei bianchi;
- spazi dentro il FEN (attorno a `:` o `,`, dentro un numero, tra `K` e il numero);
- zeri iniziali (`05`);
- una casella ripetuta, anche nella stessa lista.

`W:W:B` (entrambe le liste vuote) è valida.

**In scrittura** si usa solo la **forma canonica**: nessuno spazio, nessun punto finale, nessun involucro; in ogni lista i pezzi sono in ordine crescente di casella, pedine e dame mescolate secondo la casella (esempio: `W:W7,K14,28:B1`).

Una posizione è **non valida** se: una casella è fuori da 1–32; due pezzi stanno sulla stessa casella; una pedina bianca sta sulle caselle 1–4 o una pedina nera sulle caselle 29–32; la sintassi è sbagliata. Non si controlla altro (per esempio il numero di pezzi).

## 2. Comandi

Ogni implementazione fornisce un eseguibile con questi sottocomandi.

| Comando | Uscita |
|---|---|
| `succ <fen>` | Le posizioni successive legali, una per riga, in forma canonica, **senza duplicati**, ordinate come stringhe di byte in ordine crescente. Nessuna riga se non ci sono mosse. |
| `perft <fen> <profondità>` | Un solo intero: il numero di cammini di lunghezza esatta `profondità` nel grafo in cui gli archi sono i successori distinti di `succ`. Profondità 0 dà 1. Una posizione senza mosse a profondità residua > 0 contribuisce 0. |
| `batch` | Legge righe da ingresso standard, ciascuna `succ <fen>` oppure `perft <fen> <profondità>`. Per ogni riga scrive l'uscita del comando seguita da una riga contenente solo `.`. Per una riga non valida scrive `ERRORE <motivo>` seguita da `.` e continua. |
| `selftest` | Esegue i test interni (almeno tutti gli esempi E1–E16 di REGOLE.md). Codice di uscita 0 se passano tutti, 1 altrimenti. |

Codici di uscita per `succ` e `perft`: 0 riuscito; 2 ingresso non valido o uso sbagliato del comando, con messaggio su errore standard; 3 errore interno (per esempio una capacità superata: mai troncare in silenzio).

Precisazioni:

- La profondità è scritta con sole cifre decimali, da 0 a 1000. Segni e altri caratteri sono ingresso non valido. Conteggi oltre 2^64 − 1 sono fuori dal contratto.
- Righe di `batch`: la prima parola è il comando. Per `succ` il FEN è il resto della riga. Per `perft` la profondità è l'ultima parola e il FEN è ciò che sta in mezzo (l'involucro `[FEN "..."]` contiene uno spazio). Una riga vuota dà `ERRORE <motivo>` seguita da `.`.
- Il testo del motivo dopo `ERRORE` è libero: nei confronti tra implementazioni conta solo il prefisso `ERRORE`.
- `batch` scrive subito dopo ogni `.` (nessun accumulo in memoria) ed esce con codice 0.
- L'involucro è esattamente `[FEN "..."]`; il punto finale, se c'è, sta dentro le virgolette.
- Contano come spazi attorno solo spazio, tabulazione, CR e LF. Una riga di `batch` che termina con CR è accettata; spazi iniziali e spazi multipli tra gli argomenti sono ignorati.
- Una profondità con zeri iniziali è accettata (`03` vale 3).

Lo strumento `scripts/confronta.py` contiene la tabella degli ingressi anomali con l'esito atteso; le tre implementazioni devono rispettarla.

Una mossa è identificata dalla posizione che produce (REGOLE.md 5.5): due sequenze di presa legali con lo stesso risultato contano una volta.

## 3. Dove stanno gli eseguibili

| Implementazione | Sorgenti | Come si invoca |
|---|---|---|
| `core` | `core/` (C++20, progetto CMake autonomo) | `~/dama-build/core/dama_core` |
| `verify` | `verify/` (C++20, progetto CMake autonomo) | `~/dama-build/verify/dama_verify` |
| `ref` | `ref/` (Python 3, sola libreria standard) | `python3 ref/dama_ref.py` |

## 4. Compilazione

- Si compila e si prova dentro WSL (`wsl -e bash -lc '...'`). I sorgenti stanno nella cartella del progetto, visibile in WSL sotto `<repo>/`. Il percorso contiene spazi: va sempre tra virgolette.
- La cartella di compilazione sta **fuori** dai sorgenti, nella home di WSL: `~/dama-build/<modulo>`.
- `cmake -S "<progetto>/<modulo>" -B ~/dama-build/<modulo> -G Ninja -DCMAKE_BUILD_TYPE=Release && cmake --build ~/dama-build/<modulo>`, poi `ctest --test-dir ~/dama-build/<modulo>`.
- C++20 limitato a ciò che g++ 13.3 supporta (il cluster ha g++ 13.3, WSL ha g++ 15). Niente dipendenze esterne. `-Wall -Wextra` senza avvisi.
