# Risultati della scansione di coerenza

Specifica: `docs/SCANSIONE.md`. Rapporti per fetta (fuori dal repository): `third_party/kingsrow_italian/scansione/fetta_<n>_<wmwkbmbk>.txt`.

Stato (aggiornato il 2026-11-13): 2–5 pezzi completi; **6 pezzi completi** (70 fette: 50 fatte sul PC, 20 sul cluster); **7 pezzi parziali** (47 fette su 76, cluster); 8 pezzi: 1 fetta su 73 (cluster). Copie dei rapporti del cluster: `/work/<user>/dama/scan/rapporti/` (2–8 pezzi; in `third_party/kingsrow_italian/scansione/` ci sono i 2–5 e le 50 fette locali da 6). Tutti i rapporti esistenti sono del **motore di riferimento** (due eseguibili, sotto); il motore veloce (`SCANSIONE_VELOCE.md`) li riproduce campo per campo: su ogni fetta da 2–6 pezzi e sulle 47 da 7, scansionando per intero e anche ricavando metà dei rapporti con la simmetria dei colori (SCANSIONE 1.7; lavori 36495 sul cluster, 0 rapporti diversi).

## Identità

| | |
|---|---|
| database | `kingsrow2 7a46c08f8bb16d9b378df4f0ea2f4e7971a309adef5b2c7f20153cb1349d946d` (file 2–8 pezzi, `third_party/kingsrow_italian/db_2_8/dati/app`; CRC e decodifica verificati, FORMATO_EGDB 0.1) |
| strumento | `dama_verify-scansione 1` |
| regole | `8bfb2ad7…` (impronta di `docs/REGOLE.md` incorporata nell'eseguibile; campo `regole` dei rapporti, uguale in tutti) |

### Due eseguibili, due macchine

I rapporti vengono da **due eseguibili** compilati dagli stessi sorgenti di `verify/` (la scansione non è cambiata tra le due compilazioni; le uniche modifiche successive alla copia locale sono un commento in `cert.hpp` e il numero di thread di un test, che non entrano nell'eseguibile: la ricompilazione locale dà di nuovo la stessa impronta).

| parte | eseguibile (SHA-256) | compilatore | macchina | thread |
|---|---|---|---|---|
| 2–5 pezzi (85 fette), 6 pezzi (50 fette) | `762df0e0298ad1bd96e6b9ca583e9fef570594d8b2519db7a49fe52320fc33d4` (copia congelata in `~/dama-build/scan-bin/dama_verify`) | g++ 15.2, Release, WSL 2 | PC di sviluppo: Intel i5-8350U, 4 core / 8 thread, 7 GB; database su `/mnt/c` | 8 |
| 6 pezzi (20 fette restanti), 7 pezzi (47 fette), 8 pezzi (1 fetta) | `df5df2fcb97fc338520455a72e7eb1162e86a20cf865ff8b19eaaad3ad92f937` (impronta completa: campo `eseguibile` dei rapporti) | g++ 13.3, sul cluster | nodo del cluster | 28 |

Il riepilogo richiede quindi `--accetta-eseguibili-diversi` (SCANSIONE 5.3), che toglie un solo controllo: che tutti i rapporti citino lo stesso eseguibile. Tutti gli altri restano: stesso strumento, stesse regole, stesso database, ogni fetta presente, integra, `COMPLETA`, conteggio giusto, nessun errore d'indice, nessuna violazione. Il riepilogo elenca comunque entrambi gli eseguibili (una riga `eseguibile` ciascuno).

Che cosa indebolisce: la base fidata del risultato diventa "i sorgenti di `verify/` compilati da **due** compilatori", invece di uno. Un errore di compilazione (o una differenza di comportamento dipendente dal compilatore, per esempio un comportamento indefinito) che toccasse solo uno dei due inciderebbe solo sulle fette fatte con quello, e non si vedrebbe come incoerenza tra i rapporti. Che cosa non indebolisce: l'enunciato e la dimostrazione di SCANSIONE 1.5 non dipendono da chi ha calcolato ciascuna fetta, ma solo dal fatto che ogni fetta sia stata controllata con lo stesso generatore, lo stesso predicato e lo stesso database; i sorgenti sono gli stessi, e i due eseguibili passano le stesse prove (`ctest` di `verify/`). Per ridurre il rischio residuo: ripetere sul cluster alcune fette già fatte in locale e confrontare i rapporti (devono coincidere in tutti i campi tranne `eseguibile`, `thread`, `secondi` ed `espansioni_*`).

## Esito per numero di pezzi

Posizioni = posizioni valide enumerate, entrambi i tratti, tutte le fette con 1–5 pezzi per colore (orientazioni non normalizzate). Ogni fetta presente ha `conteggio OK` (posizioni enumerate = dimensione della fetta del database per ogni tratto) e `errori_indice 0`.

| pezzi | fette | posizioni | foglie valide | etichette "W non perde" | etichette "B non perde" | violazioni W / B | discordanze (R4 normativa) | discordanze (R4 alternativa) | posizioni con mosse diverse nelle due letture di R4 | esito |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 4 | 6 976 | 6 390 | 5 219 | 5 219 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 2` |
| 3 | 12 | 392 064 | 330 666 | 175 835 | 175 835 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 3` |
| 4 | 25 | 12 418 632 | 9 353 092 | 6 021 699 | 6 021 699 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 4` |
| 5 | 44 | 278 901 616 | 181 780 170 | 100 379 844 | 100 379 844 | 0 / 0 | 0 | 0 | 0 | `COMPLETA_FINO_A 5` |
| 6, locale (50 fette) | 50 | 3 612 161 684 | 1 941 875 994 | 869 974 109 | 1 583 104 565 | 0 / 0 | 0 | 0 | 544 | — |
| 6, cluster (20 fette) | 20 | 1 240 009 668 | 713 579 204 | 713 558 626 | 428 170 | 0 / 0 | 0 | 0 | 544 | — |
| 6, totale | 70 | 4 852 171 352 | 2 655 455 198 | 1 583 532 735 | 1 583 532 735 | 0 / 0 | 0 | 0 | 1 088 | completo (riepilogo da fare con `--pezzi 6`) |
| 7 (47 fette su 76) | 47 | 36 163 363 896 | 15 410 529 241 | 4 192 522 148 | 13 911 434 312 | 0 / 0 | 0 | 5 | 33 276 | in corso |
| 8 (1 fetta su 73) | 1 | 384 348 960 | 156 814 718 | 894 950 | 156 811 792 | 0 / 0 | 0 | 0 | 0 | in corso |

Numero di fette: 7 pezzi (1–5 per colore): (2,5), (3,4), (4,3), (5,2) → 3·6 + 4·5 + 5·4 + 6·3 = 76; 8 pezzi: (3,5), (4,4), (5,3) → 4·6 + 5·5 + 6·4 = 73.

`dama_verify scansione riepilogo --pezzi 5` stampa `esito COMPLETA_FINO_A 5` e le righe `SCARICATA COERENZA kingsrow2 7a46c08f… obiettivo W pezzi_max 5` e `… obiettivo B pezzi_max 5`. Per la regola di SCANSIONE 5.5 è un avanzamento: la premessa per questo database sarà scaricata con `COMPLETA_FINO_A 8`.

Le etichette "W non perde" e "B non perde" delle 50 fette locali da 6 pezzi non sono simmetriche (869 974 109 contro 1 583 104 565) perché mancano proprio le fette speculari con più pezzi bianchi. Fino a 5 pezzi i due numeri coincidono, come deve essere per la simmetria dei colori (che la scansione non usa: è un controllo a posteriori).

## Dettagli (somme sulle fette)

| pezzi | collocazioni per tratto | di cui non valide | senza mosse | escluse: presa al tratto | escluse: presa avversaria | senza pezzi / non coperte / sconosciute / altro | foglie V / P / S | grafi di espansione | nodi esclusi risolti | max nodi per grafo | nodi esclusi patti |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 3 968 | 480 | 16 | 360 | 210 | 0 / 0 / 0 / 0 | 1 318 / 4 048 / 1 024 | 648 | 648 | 1 | 158 |
| 3 | 238 080 | 42 048 | 1 014 | 37 996 | 22 388 | 0 / 0 / 0 / 0 | 157 916 / 21 004 / 151 746 | 52 199 | 63 053 | 12 | 15 125 |
| 4 | 8 055 040 | 1 845 724 | 30 974 | 1 916 258 | 1 118 308 | 0 / 0 / 0 / 0 | 3 464 698 / 2 690 306 / 3 198 088 | 2 275 302 | 3 250 135 | 34 | 489 449 |
| 5 | 193 320 960 | 53 870 152 | 608 574 | 61 605 158 | 34 907 714 | 0 / 0 / 0 / 0 | 83 875 886 / 18 979 518 / 78 924 766 | 63 570 373 | 107 074 215 | 116 | 22 016 332 |
| 6, locale (50 fette) | — | — | 4 399 133 | 1 081 914 752 | 583 971 805 | 0 / 0 / 0 / 0 | 751 339 414 / 511 202 680 / 679 333 900 | 951 416 600 | 2 000 279 055 | 307 | 379 290 993 |
| 6, totale (70) | 3 595 769 856 | 1 169 684 180 | 8 658 180 | 1 420 843 490 | 767 214 484 | 0 / 0 / 0 / 0 | 1 109 782 936 / 511 610 272 / 1 034 061 990 | 1 263 242 627 | 2 587 014 482 | 307 | 420 994 362 |
| 7 (47 fette) | 29 545 483 968 | 11 463 802 020 | 3 402 231 | 13 788 584 700 | 6 960 847 724 | 0 / 0 / 0 / 0 | 6 679 404 691 / 2 693 427 219 / 6 037 697 331 | 10 236 149 202 | 28 619 618 543 | 1 069 | 5 749 263 512 |
| 8 (1 fetta) | 589 024 800 | 396 850 320 | 4 524 | 169 453 505 | 58 076 213 | 0 / 0 / 0 / 0 | 78 308 840 / 892 024 / 77 613 854 | 134 018 782 | 345 502 221 | 438 | 59 844 171 |

Fino a 6 pezzi le etichette "W non perde" e "B non perde" coincidono di nuovo (1 583 532 735 ciascuna), come vuole la simmetria dei colori ora che tutte le fette speculari ci sono. A 7 pezzi no, perché mancano 29 fette (in buona parte le speculari di quelle fatte).

Le 5 discordanze della lettura **alternativa** di R4 a 7 pezzi (zero con la normativa) sono coerenti con la chiusura di R4 (sotto): il database segue la normativa, e la lettura alternativa a volte lo contraddice.

Osservazioni:

- Nessuna posizione di queste fette è "non coperta" o "sconosciuta", né come foglia candidata né dentro le espansioni (`non_coperti 0`): coerente con FORMATO_EGDB 0.1 (fino a 8 pezzi entrambi i colori memorizzati, nessun valore sconosciuto).
- I grafi di espansione sono piccoli (al più 116 nodi esclusi a 5 pezzi, 307 a 6); il limite di 2 000 000 non è mai stato vicino.
- Ci sono nodi esclusi di valore esatto patta (cicli di mosse tranquille tra posizioni con presa minacciata, o patte raggiunte attraverso le escluse): il massimo punto fisso serve davvero.
- I contatori delle espansioni (grafi, nodi) dipendono dalla memoria condivisa e dal numero di thread; tutti gli altri numeri no.

## Velocità

PC di sviluppo, 8 thread (4 core fisici con hyperthreading), diagnostico R4 alternativo compreso (circa un terzo del lavoro della fase 2).

| pezzi | macchina | secondi (somma delle fette) | posizioni / s / thread |
|---|---|---|---|
| 4 | PC, 8 thread | 63 | 24 640 |
| 5 | PC, 8 thread | 1 578 | 22 092 |
| 6 (50 fette) | PC, 8 thread | 36 088 | 12 511 |
| 6 (20 fette) | cluster, 28 thread, riferimento | 824 | ≈ 54 000 |
| 7 (47 fette) | cluster, 28 thread, riferimento | 31 426 | ≈ 41 000 |
| 8 (1 fetta) | cluster, 28 thread, riferimento | 227 | ≈ 60 000 |

Motore veloce sul cluster (28 thread): `SCANSIONE_VELOCE.md` 11.

Con un solo thread la fetta 1111 (4 pezzi) va a 49 000 posizioni/s: con 8 thread circa 23 000 per thread, cioè 3,6–3,8 volte un thread solo su 4 core fisici. Il costo per posizione è dominato dalla classificazione (generazione delle mosse, due ricerche di prese, una lettura del database: circa 3 µs di sola lettura, FORMATO 5.3, scansione lineare del blocco) e dalla generazione dei successori delle foglie nelle due letture di R4. A 6 pezzi la velocità per thread scende (grafi di espansione più grandi, memorie per thread più sollecitate, tabelle della fetta da circa 1 GB fuori dalla cache).

## Memoria richiesta a 7 e 8 pezzi (SCANSIONE 4.4)

Ogni fetta tiene 6 tabelle da un byte per collocazione (2 di classificazione, 2 di nodi risolti, 2 di nodi risolti per la R4 alternativa; 4 con `--senza-r4`), con collocazioni = C(32, n) · n!/(wm! wk! bm! bk!):

| pezzi | fetta più grande | collocazioni | memoria delle tabelle (6 / 4 tabelle) |
|---|---|---|---|
| 6 | es. 1122 | 906 192 · 180 = 163 117 440 | 1,0 / 0,65 GB |
| 7 | es. 2221 | 3 365 856 · 630 = 2 120 489 280 | 12,7 / 8,5 GB |
| 8 | es. 2222 | 10 518 300 · 2 520 = 26 506 116 000 | 159 / 106 GB |

Le fette con meno tipi di pezzo sono molto più piccole (per esempio 8 pezzi 4040: 10 518 300 · 70). Se l'allocazione fallisce la fetta è `FALLITA` con "memoria insufficiente", senza risultati parziali. Le fette da 8 pezzi più grandi richiedono quindi un nodo con molta memoria, oppure la divisione della fetta prevista in SCANSIONE 4.4 (modifica non fatta: cambierebbe l'eseguibile).

## R4: quale lettura usa Kingsrow

Diagnostico non fidato di SCANSIONE 6.

| pezzi | posizioni con mosse diverse nelle due letture | discordanze, R4 normativa | discordanze, R4 alternativa |
|---|---|---|---|
| 2 | 0 | 0 | 0 |
| 3 | 0 | 0 | 0 |
| 4 | 0 | 0 | 0 |
| 5 | 0 | 0 | 0 |
| 6, locale (50 fette) | 544 (fette 0114: 64, 0123: 160, 0213: 192, 0222: 128) | 0 | 0 |
| 6, totale | 1 088 | 0 | 0 |
| 7 (47 fette) | 33 276 | 0 | 5 |
| 8 (1 fetta) | 0 | 0 | 0 |

Fino a 5 pezzi nessuna posizione ha insiemi di mosse diversi nelle due letture: i dati non possono distinguerle. A 6 pezzi le differenze compaiono (prime posizioni: `W:WK2:BK5,K6,K7,13,K14`, `W:WK3:BK5,K6,K7,K14,15`; elenco nei rapporti, righe `r4_diversa`), sempre con la dama bianca che prende tre pezzi neri tra cui due dame; ma nelle 50 fette scansionate **entrambe** le letture danno zero discordanze: le mosse in più della lettura alternativa portano a posizioni dello stesso valore, oppure le posizioni in cui le letture differiscono non si incontrano partendo da una foglia valida.

~~Conclusione provvisoria: con i dati fino a 5 pezzi, e con 50 delle 70 fette da 6 pezzi, non si può dire quale lettura di R4 usi Kingsrow.~~ (superata, sotto)

**R4 è chiusa (2026-11-13).** Il programma di perft di Ed Gilbert (l'autore di Kingsrow) dà **1 mossa** nella posizione `W:WK30:B10,K12,K18,20,K26,K27` (REGOLE E8), cioè la mossa della lettura normativa (la lettura alternativa ne ammetterebbe 2): Kingsrow usa la lettura normativa, la stessa di `verify/`. È coerente con i dati della scansione: zero discordanze con la lettura normativa in tutte le fette scansionate. Il diagnostico `--r4-alternativa` resta disponibile ma è spento se non richiesto (SCANSIONE 6); con il diagnostico spento i campi `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4` dei rapporti valgono 0 e non dicono niente sulla lettura alternativa. Le colonne R4 delle tabelle di questo documento riportano i rapporti fatti con il diagnostico acceso (il riferimento come ha girato fino al 2026-11-13).

Verifica dell'implementazione alternativa: sul database reale `scansione dettaglio W:WK30:B10,K12,K18,20,K26,K27` (E8) stampa `mosse_normativa 1` (`B:WK5:BK12,20,K27`, foglia V) e `mosse_alternativa 2` (in più `B:WK7:B10,K18,K26`, foglia V).

## Errori trovati durante il lavoro

- **Corsa sulla memoria condivisa** (corretta prima di tutte le esecuzioni riportate qui): con 8 thread, una fetta da 4 pezzi dava 3 violazioni W, 2 B e 3 discordanze, con 1 thread nessuna. Causa: un nodo escluso registrato da un altro thread tra la prima consultazione della memoria e la costruzione del grafo diventava terminale e veniva restituito come "perso per entrambi". Corretto (SCANSIONE 2.4), coperto da un test che fallisce senza la correzione. Mostra perché una violazione va sempre ricontrollata (`scansione dettaglio`, un thread) prima di attribuirla al database.
- Le esecuzioni preliminari di 2–4 pezzi con un eseguibile precedente (memoria per thread, senza la corsa) avevano dato gli stessi conteggi; i loro rapporti sono stati sostituiti da quelli dell'eseguibile congelato.

## Stato della scansione da 6 pezzi

*Aggiornamento (2026-11-13): le 20 fette del cluster sono complete; i 6 pezzi sono completi (70 fette, nessuna violazione, nessuna discordanza normativa). Quello che segue è la storia.*

L'esecuzione locale (8 thread) è stata fermata di proposito dal coordinatore durante la fetta 2211, dopo 50 fette complete, per spostare il resto sul cluster. La fetta in corso non ha lasciato rapporto (nessun file `.tmp`); le altre sono intatte.

- **Complete in locale (50, `wmwkbmbk`):** 0105 0114 0123 0132 0141 0150 0204 0213 0222 0231 0240 0303 0312 0321 0330 1005 1014 1023 1032 1041 1050 1104 1113 1122 1131 1140 1203 1212 1221 1230 2004 2013 2022 2031 2040 2103 2112 2121 2130 2220 3003 3012 3021 3030 3102 3111 3120 4002 4011 4020.
- **Sul cluster (20):** 2211 2202 1320 1311 1302 0420 0411 0402 5010 5001 4110 4101 3210 3201 2310 2301 1410 1401 0510 0501.

## Come riprendere e comporre

Una fetta è l'unità di ripresa: rilanciare lo stesso comando salta le fette già complete con lo stesso strumento, regole, database ed eseguibile (con `--accetta-eseguibili-diversi` anche con eseguibile diverso).

```sh
D=<cartella di kingsrow_italian>
dama_verify scansione esegui --db kingsrow2 "$D/db_2_8/dati/app" --uscita "$D/scansione" \
    --pezzi 6-8 --thread <t> --accetta-eseguibili-diversi
dama_verify scansione riepilogo --uscita "$D/scansione" --pezzi 8 --accetta-eseguibili-diversi
```

Scarico della premessa per il database `7a46c08f…`: riepilogo `--pezzi 8` con `esito COMPLETA_FINO_A 8` (SCANSIONE 5.5).

*Aggiornamento (2026-11-13).* Per 7–10 pezzi la ripresa è per **unità** (`esegui --unita`, SCANSIONE 5.2) e più processi possono lavorare sulla stessa cartella; i comandi della campagna sono in `SCANSIONE_VELOCE.md` 12. I nuovi rapporti verranno da un terzo eseguibile (motore veloce): il riepilogo richiederà ancora `--accetta-eseguibili-diversi`, e con `--simmetria` anche `--accetta-derivate`.

## Scansione completa da 2 a 8 pezzi sul database completo (14 novembre 2026)

Eseguita sul cluster (nodo cpu05, due lavori da 28 thread) con il motore veloce nella modalità completa, senza simmetria e senza la diagnostica R4, sul database completo (manifesto `98caf23f…c985`), ripartendo da 2 pezzi. Eseguibile unico: `a59287d470ce85ab95dbfa1b2f55d457eb8faafda7a3e6e479662861c69d06ec` (sorgenti del commit `0cc0683`, g++ 13.3, `DAMA_ARCH=x86-64-v2`).

Esito di `scansione riepilogo --pezzi 8` (uscita integrale in `misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`): **304 fette su 304 complete, 0 violazioni, 0 discordanze, `esito COMPLETA_FINO_A 8`**; premessa di coerenza scaricata per entrambi gli obiettivi fino a 8 pezzi.

| Pezzi | Fette | Posizioni | Foglie | Etichette «non perde» (W = B) | Violazioni |
|---|---|---|---|---|---|
| 2 | 4 | 6.976 | 6.390 | 5.219 | 0 |
| 3 | 12 | 392.064 | 330.666 | 175.835 | 0 |
| 4 | 25 | 12.418.632 | 9.353.092 | 6.021.699 | 0 |
| 5 | 44 | 278.901.616 | 181.780.170 | 100.379.844 | 0 |
| 6 | 70 | 4.852.171.352 | 2.655.455.198 | 1.583.532.735 | 0 |
| 7 | 76 | 60.920.419.440 | 25.895.514.800 | 14.667.932.547 | 0 |
| 8 | 73 | 578.721.982.242 | 185.239.685.168 | 113.100.097.745 | 0 |

I 304 rapporti sono conservati in `third_party/kingsrow_italian/scansione_db10/` (fuori dal repository) e sul cluster in `/work/<user>/dama/scan/campagna/db10`; l'impronta SHA-256 della loro concatenazione in ordine di nome è in `misure/2026-11-14_scansione_2_8_completa/`. A 9 e 10 pezzi la coerenza non è verificata (DESIGN.md, 8 quater).
