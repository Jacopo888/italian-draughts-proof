# Risultati del confronto differenziale (2026-11-12)

Strumento: `scripts/confronta.py`. Tre processi `batch` di lunga durata per ogni lavoratore, uscite confrontate byte per byte. Macchina: portatile i5-8350U, WSL2, 8 lavoratori. Eseguibili compilati in Release da `scripts/test_all.sh`, dopo l'allineamento della lettura del FEN a `docs/INTERFACCIA_CLI.md`.

**Esito: nessun disaccordo sulle regole.** 2.000.000 di posizioni `core` contro `verify` e 100.000 posizioni con tutte e tre le implementazioni, tutte con `succ` identico; nessuna differenza di `perft`. La tabella di conformità dell'ingresso (112 righe `batch` e 16 casi da riga di comando per implementazione) è superata da tutte e tre.

## Campagne

| Campagna | Comando | Seme | Posizioni per generatore | Totale | Tempo |
|---|---|---|---|---|---|
| A: core, verify | `confronta.py --seed campagna-cv-2026-11-12 --n 500000 --impls core,verify --jobs 8 --no-conformity` | `campagna-cv-2026-11-12` | uniform, playout, capture, stress: 500.000 ciascuno | 2.000.000 | 267 s |
| B: core, verify, ref | `confronta.py --seed campagna-tutti-2026-11-12 --n 25000 --impls core,verify,ref --jobs 8` | `campagna-tutti-2026-11-12` | 25.000 ciascuno | 100.000 | 28 s |

Le campagne si riproducono con lo stesso seme e lo stesso `--jobs`. Parametri predefiniti di perft: `--perft-frac 0.05` (perft 1, 2, 3 confrontati su circa il 5% delle posizioni, tra tutte le implementazioni incluse), `--deep-frac 0.2` (di queste, circa una su cinque anche a profondità 4–6, solo `core` contro `verify`, con profondità scelta in modo che l'albero resti sotto circa 2·10⁶ foglie).

## Copertura (contata sulle uscite concordi)

| | A: core-verify | B: tre implementazioni |
|---|---:|---:|
| posizioni provate | 2.000.000 | 100.000 |
| senza dame | 383.954 | 21.976 |
| solo dame | 200.170 | 8.270 |
| nessuna mossa legale | 39.967 | 1.945 |
| solo mosse semplici | 606.997 | 29.528 |
| presa obbligatoria | 1.353.036 | 68.527 |
| presa con 2+ successori legali | 296.025 | 14.988 |
| presa di 2+ pezzi | 865.373 | 43.475 |
| presa di 3+ pezzi | 576.749 | 28.806 |
| presa di 4+ pezzi | 364.199 | 18.235 |
| presa di 5+ pezzi | 224.082 | 11.146 |
| presa fatta da una dama | 921.474 | 45.834 |
| presa fatta da una pedina | 431.562 | 22.693 |
| dama che prende almeno 1 dama | 703.354 | 34.838 |
| dama che prende almeno 2 dame | 379.845 | 18.837 |
| presa mista (dame e pedine) | 370.498 | 18.358 |
| presa di dama con N ≥ 2 e 2+ successori legali | 111.125 | 5.621 |
| presa che finisce sulla casella di partenza | 108.278 | 5.486 |
| pedina promossa alla fine di una presa | 195.968 | 9.947 |
| pedina promossa con mossa semplice | 111.909 | 5.273 |
| posizioni con perft 1..3 confrontato | 99.545 | 5.122 |
| posizioni con perft profondo (4–6) confrontato | 19.892 | 1.029 |
| foglie contate nei perft profondi | 212.546.779 | 11.790.827 |
| massimo numero di pezzi presi in una mossa | 9 | 9 |
| partite casuali complete (playout) | 6.743 | 257 |

Ripartizione per generatore nella campagna A (posizioni con presa / con 3+ pezzi presi / dama che prende una dama / presa che torna all'origine):

| generatore | presa | 3+ pezzi | dama prende dama | anello |
|---|---:|---:|---:|---:|
| uniform | 265.881 | 11.167 | 141.764 | 561 |
| playout | 114.363 | 830 | 7.628 | 3 |
| capture | 472.792 | 295.227 | 278.275 | 46.924 |
| stress | 500.000 | 269.525 | 275.687 | 60.790 |

## Conformità dell'ingresso

La tabella `CONFORMITY` di `confronta.py` (112 righe `batch`) e `CLI_CASES` (16 casi di codice d'uscita per implementazione) passano per tutte e tre. Dove `INTERFACCIA_CLI.md` non è letterale, le tre implementazioni adottano la stessa lettura (marcata "choice" nella tabella):

- l'involucro è esattamente `[FEN "..."]`: uno spazio dopo `FEN`, nessuno spazio tra le virgolette e il FEN né prima di `]`; il punto finale sta dentro le virgolette (`[FEN "..."].` è rifiutato);
- spazi ammessi solo attorno all'intera stringa: spazio, tab, CR, LF; una riga `batch` che termina con CR è accettata;
- profondità: sole cifre, valore 0..1000, zeri iniziali ammessi (`03` vale 3); `1001` è rifiutato;
- nelle righe `batch` gli spazi iniziali sono ignorati e comando e argomenti possono essere separati da più spazi o tab.
