# Confronto del perft con Ed Gilbert (Kingsrow Italian)

Stato: 2026-11-13. Strumento: `tools/perft_varianti/` (diagnostico, **non fidato**; non modifica nessun generatore di `core/`, `verify/`, `ref/`).

## 1. I numeri

Perft dalla posizione iniziale `W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12`.

Convenzioni di conteggio:

- **P** (quella del progetto, INTERFACCIA_CLI.md 2, REGOLE.md 5.5): le mosse sono le **posizioni risultanti distinte**.
- **S**: ogni **sequenza di presa legale** è una mossa distinta. Due sequenze sono la stessa se hanno la stessa casella di partenza e le stesse caselle di atterraggio nello stesso ordine. Con i salti corti le caselle di atterraggio determinano i pezzi presi. Perft S(p, d) = somma, sulle sequenze legali s, di S(applica(s), d − 1).
- **T**: terne distinte (partenza, arrivo, insieme dei pezzi presi). Nella dama italiana la terna determina la posizione e viceversa, quindi T = P. Lo strumento lo controlla a ogni nodo.

Varianti di regola (una sola regola cambiata per volta): **N** = REGOLE.md; **A** = R4 confronta solo l'indice della prima dama presa (5.3, 9.1); **noR4** = chiave (N, Q, D); **noR3R4** = chiave (N, Q); **noR2** = chiave (N, D, V); **orig** = casella di partenza non libera durante la presa (9.2); **promo** = la pedina che arriva in base durante una presa continua a prendere come dama (4.4); **menK** = la pedina può prendere la dama (4.1).

| Variante | Conv. | prof. 10 | prof. 11 | prof. 12 | prof. 13 |
|---|---|---|---|---|---|
| **Gilbert** | ? | 17.761.384 | 81.647.058 | **367.917.147** | **1.655.269.811** |
| N | P | 17.761.384 | 81.647.058 | 367.911.475 | 1.655.211.086 |
| N | **S** | 17.761.384 | 81.647.058 | **367.917.147** | **1.655.269.811** |
| A, noR4, noR3R4 | P | uguale a (N, P) | | | |
| A, noR4, noR3R4 | S | uguale a (N, S) | | | |
| noR2 | P | 17.762.883 | 81.659.264 | 368.071.546 | 1.656.447.911 |
| noR2 | S | 17.762.883 | 81.659.264 | 368.077.218 | 1.656.506.636 |
| orig | P = S | 17.761.384 | 81.647.058 | 367.917.089 | 1.655.255.937 |
| promo | P | 17.761.173 | 81.629.411 | 368.063.413 | 1.657.349.791 |
| promo | S | 17.762.091 | 81.639.740 | 368.160.356 | 1.658.119.483 |
| menK | P | 17.761.272 | 81.617.103 | 367.614.203 | 1.651.426.779 |
| menK | S | 17.761.272 | 81.617.103 | 367.619.875 | 1.651.485.489 |

(N, P) riproduce il valore di `core` a profondità 12 (367.911.475). T coincide con P in tutte le righe.

## 2. Spiegazione

**La differenza è solo la convenzione di conteggio.** Le regole del progetto (N), contate per sequenze (S), riproducono esattamente entrambi i numeri di Gilbert, a profondità 12 e 13. Gilbert conta le sequenze di presa, il progetto le posizioni.

- Fino alla semimossa 10 nessuna posizione raggiungibile ha due sequenze legali che danno la stessa posizione.
- Alla semimossa 11 ci sono **162 posizioni distinte** (raggiunte da **5.672 cammini**) con due sequenze legali che danno la stessa posizione. 5.672 è esattamente la differenza a profondità 12. **Tutte le 162 posizioni hanno una dama sulla damiera**. In tutte le sequenze equivalenti sono di una dama che percorre un anello nei due sensi e torna sulla casella di partenza (come nell'esempio E13). Alla semimossa 12 le posizioni di questo tipo sono 433 (25.655 cammini), anche queste tutte con anelli di dama.
- Escluse dai dati: noR2, promo, menK (diverse già a profondità 10–11) e orig (367.917.089 a profondità 12, 58 in meno di Gilbert, e diversa a profondità 13).
- **Non distinguibili dal perft:** A, noR4 e noR3R4 danno lo stesso albero di N fino alla semimossa 12 compresa (verificato posizione per posizione, `diff`): entro 13 semimosse R3 e R4 non decidono mai nulla. **Il confronto quindi non dice nulla sul punto 9.1 (R4 con più dame, esempio E8).** Quel punto resta aperto e va deciso con altri mezzi (confronto sul database, oppure E8 chiesto a Gilbert).

## 3. Esempio (il più corto: semimossa 11)

Mosse: `22-19 11-15 24-20 15x24 23-20 7-11 27-23 4-7 31-27 24x31 32-28`

Posizione: `B:W19,20,21,23,25,26,27,28,29,30:B1,2,3,5,6,7,8,9,10,11,12,K31`

| Sequenza legale (N) | Chiave (N, Q, D, V) | Posizione risultante |
|---|---|---|
| `31x22x15x24x31` | (4, 1, 0, 0000) | `W:W21,23,25,26,29,30:B1,2,3,5,6,7,8,9,10,11,12,K31` |
| `31x24x15x22x31` | (4, 1, 0, 0000) | stessa |

- Convenzione P (progetto): **1 mossa**.
- Convenzione S (Gilbert): **2 mosse**. Le due sequenze sono lo stesso anello percorso nei due sensi (pezzi presi 27, 19, 20, 28 oppure 28, 20, 19, 27). Hanno la stessa chiave, quindi sono legali entrambe anche per R5.

## 4. Conseguenze per il progetto

- **Le regole del progetto e quelle del motore di Gilbert coincidono fino a profondità 13**, con la convenzione del conteggio per sequenze. I numeri di Gilbert escludono le varianti orig, promo, menK e noR2. Sono quindi coerenti con le scelte di REGOLE.md sulla casella di partenza libera durante la presa (9.2), sulla fine della presa alla promozione (4.4), sul divieto per la pedina di prendere la dama (4.1) e su R2. È una conferma indiretta: viene da un conteggio, non dalla lettura del codice di Kingsrow.
- Il progetto deve pubblicare, accanto al perft per posizioni (P), anche il **perft per sequenze** (S): 367.917.147 a profondità 12 e 1.655.269.811 a profondità 13. Così il confronto con altri motori è diretto.
- Il perft fino a 13 non mette alla prova R3 né R4: la questione 9.1 (R4 con più di una dama) **resta aperta**.

## 5. Riprodurre

```
cmake -S "<repo>/tools/perft_varianti" -B ~/dama-build/perft_varianti -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/perft_varianti
~/dama-build/perft_varianti/perft_varianti check 7 20000      # confronto con verify/ (N e A)
~/dama-build/perft_varianti/perft_varianti perft N 13 4 5     # stampa P, S, T
~/dama-build/perft_varianti/perft_varianti diff N S 11        # posizioni diverse ed esempio
```
