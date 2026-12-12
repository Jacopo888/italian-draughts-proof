# Le alternative di X

18 novembre 2026. Ramo `sol/alternative`, base `8f0f39d`.

**Esito.** Le due politiche (`--alternative-x priorita` e `fronte`, CONFIG 9) restano
nel codice ma **spente**: sulla scala danno la stessa lista dei lavori del riferimento,
le espansioni stanno entro −1% e +5%, su SAB_21_22_117 e AW_23_24_35 stesso certificato
con lo 0,7–4,3% di espansioni in più (lavoro 37073, sezione «Ripresa»). Con le opzioni
spente il gestore è identico a `8f0f39d` in CONFIG, liste dei lavori e certificati. Il
tetto elastico e la riserva di core sono in `docs/RISERVA_DI_CORE.md`. Anche con i
punteggi di Kingsrow (`--alternative-x kingsrow`) e a larghezza logica 7 l'effetto è di pochi
punti e non supera il gestore di oggi. La via scelta è il lavoratore parallelo (sezione
finale).

## Segnale disponibile durante la ricerca

Ho incrociato le 574 righe di `da_sola/mosse.tsv` con lo stadio A del
registro del lavoro 37065 (cpu04, carico iniziale 0,05, soli conteggi).
Ho preso solo i lavori
ancora IGNOTO a 100 M. Il risultato a 1 G serve soltanto da etichetta.
La tabella conta i nodi in cui almeno una di queste mosse chiude entro
1 G. Per la misura principale ho escluso i nodi già chiusi a 100 M.
Vince una regola se la sua prima mossa è una di quelle che chiudono.

| Insieme | Nodi ancora aperti con una chiusura entro 1 G | pn | Kingsrow 1 s | pn/dn | Priorità | Priorità + Kingsrow |
|---|---:|---:|---:|---:|---:|---:|
| Scala | 1 | 1 | 0 | 0 | 1 | 1 |
| Duri | 2 | 0 | 2 | 0 | 0 | 0 |
| Piloti | 10 | 6 | 5 | 9 | 7 | 6 |

Il confronto usa `(fen, goal)` per unire il registro allo TSV
`(mossa, x)`. Raggruppa per `(insieme, corsa, nodo)`. Dai gruppi
rimasti ordina solo le mosse IGNOTO. Etichetta con
`esito_da_sola == chiude`. Per il correttivo ricalcola lo scarto dal
punteggio massimo nel gruppo rimasto.

Nei piloti ancora aperti, pn/dn mette una mossa che chiuderà davanti a
una che non chiuderà nel 78% delle coppie (18 contro 158, mezzo punto
per i pari). Con pn è il 67%. Includendo le mosse aperte dei nodi già
chiusi, pn/dn dà 14/16 contro 9/16 di Kingsrow nei piloti. Questa seconda
popolazione è più ampia e meno rappresentativa di una decisione ancora
da prendere. Nei duri i due casi rimasti favoriscono Kingsrow. Il segnale
di ricerca arriva dopo 100 M per mossa e può essere debole proprio sui
bersagli che interessano. Le 286 censure a 1 G restano censure.
Nei 19 nodi senza chiusure da sole manca un vincitore da classificare.
Nel gestore le stime arrivano a budget diversi e possono provenire da
sottoalberi già divisi.

## Politica in prova

`crea --alternative-x priorita` cambia la discesa ai nodi di X ancora
dimostrabili. Ordina per pn moltiplicato per la radice di pn/dn, con il
fattore limitato fra ¼ e 4. Si usa l'aritmetica intera. Un turno ogni
quattro lavori decisi usa l'ordine originale. La discesa può sempre
passare alle altre mosse se le foglie preferite sono occupate. I nodi
dell'avversario conservano il proprio ordine.

`crea --alternative-x fronte` fa anche una divisione anticipata. Serve
una mossa favorita con pn ≤ dn, almeno due risposte nuove e un primo
budget ereditato di almeno un quarto del tetto e sopra il budget base.
Si inseriscono tutte le risposte con il normale passo NODO. I lavoratori
possono dividersele prima di spendere il budget iniziale su un solo core.
La mossa deve essere ancora priva di lavori propri. Restano disponibili le
altre mosse. Il costo possibile è perdere la condivisione fra le risposte
che un lavoratore unico avrebbe sfruttato. Nei confronti già disponibili,
le mosse della prova che chiudono da sole hanno mediana 129 M contro
729 M nel gestore sui duri. Nei piloti le mediane sono 101 e 172 M.
Sono sottoinsiemi selezionati dal tetto di 1 G. Queste differenze non
isolano il costo della divisione. Il confronto A–X serve a misurarlo
insieme al vantaggio del parallelismo.

`--oracolo-x FILE` è facoltativo. Aggiunge una penalità da 1× a 2×
proporzionale allo scarto dal migliore. Si applica se tutte le mosse
utili di quel nodo hanno un punteggio. Il gestore copia il file e registra
la sua impronta in CONFIG 9. Esporta anche la copia. Le decisioni usano
i resoconti consumati, il grafo, il numero di lavori decisi e il file
congelato. Numero di slot fisici, carico e orario restano fuori. Le mosse
e i certificati entrano nel grafo con gli stessi controlli di prima.

## Perché il tetto delle espansioni non dà il tetto della parete

Sul riferimento SL di L20_4_B (36983, cpu02), 1,311 G delle 1,435 G
espansioni fisiche sono alternative di X. Eppure la catena più lunga
inclusa nella prova somma 68,5 secondi CPU per 35,3 M espansioni,
su 130,7 secondi di parete. La stima somma `user + sys` dagli eventi
`fine` della traccia per i segmenti `prova_finale` e
`ignoto_prova_superato` dello stesso nodo. Con quella stessa catena e
lo stesso costo CPU, anche togliendo tutte le alternative resta più di
metà della parete osservata. Parallelizzare le sue risposte può cambiare
la catena e quel costo. Su AW_23_24_35 la stessa stima vale 328 s su
5149 s. Lì restano anche 15,3 G espansioni prima delle divisioni.

Ho contato anche le occasioni di divisione a freddo nei registri SL.
Incrocio `decisione` (primo tentativo sotto un nodo X con più mosse)
con l'ultimo `figli.txt` del padre già consumato. Con almeno un
quarto del budget massimo e pn ≤ dn risultano 38 mosse in AW e 11 in
AB, prima dei filtri di priorità e numero di risposte nuove. Di
queste mosse, 2 in AW e 0 in AB appartengono alle prove trovate da
SL. Su L20 non ci sono candidati. La divisione a freddo è quindi una
prova di accesso a una prova diversa, soprattutto in AB.

Due mosse aperte possono avere lo stesso segnale e costi di chiusura
molto diversi. Ogni slot spostato può ritardare quella che avrebbe
chiuso per prima. La politica non promette una parità di tempo per
ogni posizione. Le prove a 28 core devono misurare anche le regressioni
e gli slot liberi. Il limite strutturale è il numero di lavori indipendenti
disponibili. L'altro limite è l'ordine deterministico dei consumi.

## Tentativi precedenti

| Lavoro | Nodo | Variante | L20_4_B, secondi / esp. M / slot liberi |
|---|---|---|---|
| 36993 | cpu02, nessun altro lavoro, carico all'avvio delle corse 1,3–12 | SL | 130 / 1417 / 29% |
| 36993 | cpu02 | U | aperto a 720 / 2855 / 79% |
| 36993 | cpu02 | SLU | 393 / 2653 / 62% |
| 37014 | cpu02, carico iniziale 3,12, una sola corsa | SLR | aperto a 720 / 8528 / 21% |
| 37014 | cpu02 | SCR | aperto a 720 / 8485 / 21% |

U e SLU hanno lasciato core fermi. SLR su L20 ha scartato 7,94 G
espansioni di anticipo. La variante nuova divide solo prima di lanciare
il primo lavoro della mossa. L'ordine Kingsrow da solo ha dato 12–19
punti di vantaggio nelle stime offline. Il gruppo entro mezza pedina
ha risparmiato il 4–14% delle espansioni nel modello della §8.9.

## Registro delle misure

**37073, gestore7b, cpu03, 28 core, 190 GB**, nodo condiviso (carico 6–33): soli
conteggi. Misura B, A (`priorita`) e X (`fronte`); su L20 anche O, con i 10 punteggi
già disponibili. Risultati nella sezione «Ripresa». Il lavoro di parete non è stato
inviato: i conteggi non lo giustificano.

| Bersaglio | Riferimento SL | Secondi | Esp. fisiche M | Verifica | A / X |
|---|---|---:|---:|---|---|
| L20_4_B | 36993 | 130 | 1417 | VALIDO | in attesa |
| P14_0W | 36993 | 444 | 4425 | VALIDO | in attesa |
| P16_0W | 36993 | 179 | 987 | VALIDO | in attesa |
| P16_1B | 36993 | 128 | 619 | VALIDO | in attesa |
| P18_4W | 36993 | 160 | 1132 | VALIDO | in attesa |
| P18_0W | 36993 | 83 | 910 | VALIDO | in attesa |
| SAB_21_22_117 | 37061, cpu05, carico iniziale 0,18 | 1280 | 8900 | VALIDO | in attesa |
| AW_23_24_35 | 36983, cpu02, carico iniziale 0,70 | 5149 | 69957 | VALIDO | in attesa |
| AB_21_22_10 | 37016, cpu04, carico iniziale 0,11, soli conteggi | 6978 | 90931 | VALIDO | in attesa |
| SAW_23_24_017 | 37016, aperto al limite, soli conteggi | 12003 | 171492 | — | in attesa |

## Configurazione e riproduzione

Per il pilota resta raccomandata CATENA_UNICA §5 con
`crea --consumo stima --linea dividi`. La base di questo ramo accetta
`decisione` e `stima`. `condivisa` compare nella copia `dama-blocco`.
Lasciare `--alternative-x parallele` finché le corse alternate non
misurano un vantaggio e regressioni entro la dispersione.

Il lavoro nuovo usa le liste private `blocco.txt` (quattro bersagli
sopra) e `l20.txt`. Sono in `manager/bench/_privati/`, fuori da git.
Il contatore fisico include i lavori fermati. Il verificatore controlla
la chiusura in una seconda cartella. Le corse si fermano dopo 25 minuti
senza una riga nuova `radice`, o al limite del bersaglio.

```sh
scripts/cluster/sol_ritira.sh gestore7b 37073
```

Per ripetere i conteggi una volta terminato 37073, scegliere un
nodo con il database completo e lanciare questo comando da Git Bash.

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7b 28 1440 190 \
    manager/bench/cluster/gestore7_conti.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

Se i conteggi giustificano la prova di parete, usare il comando qui
sotto da Git Bash, con un nodo vuoto. Il carico di ogni corsa è in
`job.log` e nei campioni. Un tempo ottenuto su un nodo condiviso
resta indicativo.

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 1290 190 \
    manager/bench/cluster/gestore7_parete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

Per preparare l'oracolo, `oracolo_x.py posizioni CORSA...` legge le
divisioni di una corsa precedente. Produce le FEN dopo le mosse di X.
`oracolo_x.py importa-tsv mosse.tsv CACHE --posizioni ELENCO` usa
i punteggi esistenti. Per nuove FEN, usare `kingsrow_guida.py
--eseguo-kingsrow posizioni --posizioni ELENCO --uscita CACHE` con le
opzioni ospite e le convenzioni validate di KINGSROW_SUL_CLUSTER.
La guida conserva il primo punteggio esatto a 1 s per FEN e
impostazioni. Le FEN nuove trovate in ricerca usano la regola senza
oracolo finché non si prepara un nuovo file per una nuova cartella.

## Prove locali

Compilati i tre binari in `~/dama-build/sol-alt-*`. Sei prove mirate
verdi. Coprono CONFIG 9, cache parziale, copia ed esportazione, rifiuto
di una cache alterata, divisione a freddo, ripresa dopo SIGKILL e
ripresa del lotto di oracolo dopo una riga troncata con un motore finto.
La ripresa con servizio e tre processi ha dato gli stessi lavori e
certificato di una corsa con un processo. Il verificatore ha accettato
il certificato. La politica ha cambiato la lista dei lavori rispetto
al riferimento sullo stesso grafo.

Prova ridotta `test_blocco.py` verde con `DAMA_GESTORE_SCALA=0.1`.
Con le nuove opzioni spente, il confronto locale con `git archive
8f0f39d manager` ha dato CONFIG, lavori e certificati identici su
una posizione reale senza database, sia con CONFIG 1 sia con CONFIG 8.
Ripetuto nella presa in consegna sul codice finale (con il tetto): CONFIG 1
(onde, 1019 lavori), CONFIG 4 con resoconto leggero, servizio e anticipo,
CONFIG 8 a 2 processi e CONFIG 8 con servizio a 3 processi. CONFIG byte per
byte, lista dei lavori e contenuto di tutti i certificati identici a `8f0f39d`.

## Ripresa. Misurare il costo per chiusura

Il lavoro 37073 gira su cpu03, carico iniziale 18,39. Le corse si
possono confrontare per conteggi. I tempi sono indicativi. Scala e
SAB_21_22_117 sono complete, tutte `VALIDO`. La riga di SAB dà 156
lavori e 9862 M espansioni con B, 157 e 10 272 M con A, 157 e
10 288 M con X. Sulla scala A e X restano fra circa −1% e +5%
espansioni. Su L20 il file Kingsrow porta da 1417 M a 1428 M.
P14 lascia liberi il 40% degli slot e scarta 3040 M espansioni di
anticipo. Il vantaggio delle due varianti resta indistinguibile su
questi bersagli. Su AW_23_24_35, B e A chiudono con lo stesso
certificato. B fa 1183 lavori e 69,917 G, A 1194 e 70,404 G
(+0,7%). I tempi indicativi sono 5715 e 5833 s, con carico a
inizio corsa 6,69 e 12,58. X chiude anch'essa, `VALIDO`, ma con un
certificato diverso (34 certificati contro 27): 1320 lavori e 70,082 G
(+0,2%), anticipo scartato 20,5 G contro 17,8 G, 5958 s (carico 25,4
all'inizio). `allarga_mossa` scatta 5 volte su AW. Mantengo la
politica di riferimento e passo al tetto elastico.

Sulla scala le liste B, A e X sono identiche, a parità di bersaglio.
In totale fanno 9470, 9498 e 9522 M espansioni. Su SAB le liste
divergono dal lavoro 19 e la radice ha lo stesso certificato.
`allarga_mossa` non appare in queste sette corse X. Kingsrow cambia
l'ordine su L20 dal lavoro 10 e dà lo stesso certificato.

L'unità per la campagna è il secondo CPU per radice chiusa. Misuro
anche le espansioni fisiche, gli slot liberi e il tempo dei singoli
bersagli. Il lavoro 37070 ha misurato sui bersagli rapidi il 64%
di core-secondi in meno con 7 lavoratori, a fronte di 1,45 volte
la parete. I certificati sono identici fra 7, 14 e 28 lavoratori.

## Kingsrow sulle uscite dure (dichiarato prima del lancio)

Richiesta dell'utente: l'oracolo è stato acceso una volta sola, su L20_4_B (1417 → 1428 M,
nessun guadagno). Sulle uscite dure non è mai stato provato, ed è lì che l'analisi offline
dava un segnale (sui duri: la mossa scelta in corsa chiude 0 volte su 2, Kingsrow 2 su 2;
campione minuscolo).

**Peso dell'oracolo.** In `priorita` il punteggio entra come penalità moltiplicativa fra 1×
e 2× (scarto dal migliore, al più 100 punti, cioè una pedina) su una chiave
`pn · fattore`, in cui il fattore va da ¼ a 4 e pn varia di ordini di grandezza fra le
mosse. Il punteggio cambia l'ordine solo fra mosse con pn già vicino. Un esito nullo con
questo peso direbbe poco su Kingsrow. Aggiungo quindi una variante in cui pesa davvero:
`crea --alternative-x kingsrow --oracolo-x FILE` (spenta per difetto, richiede il file,
aritmetica intera). Le mosse si dividono in fasce per distanza dal miglior punteggio, a
passi di mezza pedina (50 punti). Una fascia migliore precede sempre, e dentro una fascia
decide la chiave di `priorita`. Il turno ogni quattro con l'ordine originale resta. Senza
punteggi per tutte le sorelle di un nodo, l'ordine è quello di `priorita`.

**Varianti**, sugli stessi bersagli e a due larghezze logiche: B (gestore di oggi,
configurazione raccomandata con `--consumo stima --linea dividi`), A (`priorita`), O
(`priorita` con oracolo), K (`kingsrow` con oracolo).

**Che cosa vuol dire «7».** Nel gestore `pn` l'unica larghezza logica è la finestra (lavori
decisi e non ancora consumati); `processi` di CONFIG è solo il numero predefinito di
lavoratori.
- *7 fisici*: CONFIG con P = 28 e finestra 168, `esegui --processi 7`. Per costruzione
  lavori decisi e certificati sono quelli a 28; cambiano anticipo e tempo. Lo verifico una
  volta (SAB_21_22_117 B, lista delle decisioni contro 37073) e non oltre.
- *7 logici*: `crea --processi 7 --finestra 42` (42 = 6 × 7, come 168 = 6 × 28) con 7
  lavoratori. Il gestore lavora meno mosse di X insieme: qui l'ordine conta davvero. Quattro
  corse da 7 lavoratori dividono un lavoro da 28 core (`--memoria-gb 38` ciascuna).

**Bersagli** (uscite dure del pilota): a larghezza 28 SAB_21_22_117 (~21 min),
AW_23_24_35 (~95 min), AB_21_22_10 (stessa posizione di GAB_21_22_10, ~116 min),
SAB_21_22_061 (~78 min). A larghezza 7 i due più corti, SAB_21_22_117 e SAB_21_22_061: AW e
AB richiederebbero 8–9 ore per corsa. Riferimenti già fatti, non ripetuti (decisioni
identiche a opzioni spente): B e A di SAB_21_22_117 e AW_23_24_35, B di AB_21_22_10
(lavoro 37073). Le aperte a 200 minuti restano fuori.

**Tetto uguale per tutte le varianti, in core-secondi assegnati**: una corsa a 28
lavoratori ha L minuti (SAB_21_22_117 35, SAB_21_22_061 100, AW 125, AB 140), una a 7 ne ha
4 L. Stessa regola di arresto per tutte: 30 minuti senza una riga `radice` nuova.

**Punteggi.** Kingsrow sotto Wine sul cluster, 1 s per posizione, `max_dbpieces 8`, con le
convenzioni validate nello stesso lavoro (`valida`). Le posizioni sono i figli dei nodi di X
divisi nelle corse B e A (e X) già fatte alla stessa larghezza: 193 da 37073 per
SAB_21_22_117 e AW_23_24_35, poi quelle di AB_21_22_10 B, di SAB_21_22_061 B e A, e a
larghezza 7 quelle delle sue corse B e A. Il registro del motore fa da cache. Le posizioni
che compaiono solo con la politica accesa non hanno punteggio: lì le sorelle restano
nell'ordine di `priorita`. Le conto a fine corsa (`oracolo_x.py posizioni` sulle corse O e K
meno il file usato).

**Misure**, in quest'ordine: core-secondi occupati (`occupati_s` di `programmazione`,
cioè CPU ricevuta) ed espansioni fisiche per uscita chiusa, poi parete (indicativa, nodo
forse condiviso), poi quota di slot liberi; chiuse e aperte entro il tetto; verdetto del
certificato. Ogni confronto è sulla stessa uscita e alla stessa larghezza; fra le due
larghezze confronto B con B (quanto costa la logica stretta) e la differenza O, K − A.

**Regola di lettura.** Fra corse che cambiano solo l'ordine delle mosse, la differenza per
bersaglio già vista è fino al 4–5% (SAB_21_22_117 A +4,2%, X +4,3%; AW +0,2–0,7%; L20 O
+0,8%). Quindi:
- conta come **reale** una differenza di almeno il 10% nei core-secondi per uscita chiusa,
  nella stessa direzione su tutti i bersagli della larghezza (4 su 4 a 28, 2 su 2 a 7), senza
  uscite chiuse in meno;
- sotto il 5%, o con segni discordi, **nessun effetto**;
- in mezzo, **indeciso**.

Questo campione vede un 10–15% solo se l'effetto è coerente fra i bersagli. Un 10–15%
concentrato su una sola uscita, o un 5%, non si distingue dal rumore dell'ordine; a
larghezza 7, con due bersagli, il campione è ancora più debole. Riporto ogni bersaglio a
parte, perché a 28 il totale lo fanno AW e AB.

**Lanciati** il 18 novembre: 37096 (larghezza 7, `gestore7`, cpu02, nessun altro lavoro
all'invio) e 37099 (larghezza 28, `gestore7b`, cpu03, vuoto all'invio). `valida` in 37096:
mappatura `t4n` e segno `nero`, come sul PC. Riferimento AB_21_22_10 B di 37073: 6878 s,
1945 lavori, `VALIDO`; A e X di AB e tutto SAW_23_24_017 di 37073 non sono stati eseguiti
(lavoro fermato dopo B).

**Cambio di piano (decisione dell'utente).** 37099, la larghezza 28, è stato fermato dal
coordinatore pochi minuti dopo il via: si rifarà sul risolutore con ricerca parallela dentro
il lavoro, dove sarà più corta e più significativa. Resta 37096, la larghezza 7, che non
dipende dal risolutore nuovo. Il confronto con la larghezza 28 si fa sui riferimenti di
37073: B e A di SAB_21_22_117. SAB_21_22_061 a larghezza 28 non ha riferimenti. Le 426
posizioni con punteggio di 37099 (registro del motore, elenco e file `oracolo.426.txt`)
sono in `manager/bench/_privati/gestore7_kr_cache/`, fuori da git. `gestore7_kr_comune.sh`
le copia nella cartella del lavoro: un rilancio chiede al motore solo le posizioni nuove.

Analisi a fine lavoro:

```sh
python3 manager/bench/gestore7_kr_tabella.py --larghezza 7 _cluster/gestore7/37096     --larghezza 28 _cluster/gestore7b/37073 --oracolo _cluster/gestore7/37096/kingsrow/oracolo.txt
```

**Lancio e ripetizione.** Due lavori, etichette `gestore7b` (larghezza 28) e `gestore7`
(larghezza 7). Elenchi privati in `manager/bench/_privati/`: `gestore7_duri.txt`
(SAB_21_22_061) e `gestore7_kr_posizioni.txt` (posizioni da 37073). Per ripetere sul
gestore con memoria condivisa basta rilanciare gli stessi comandi. Se i riferimenti B e A
di 37073 non valgono più per quel gestore, vanno rifatti alla stessa larghezza (variabile
`PRIMA` in `gestore7_kr_comune.sh`).

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7b 28 1500 190     manager/bench/cluster/gestore7_kr28.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 1200 190     manager/bench/cluster/gestore7_kr7.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

## Esito della misura Kingsrow (parziale) e chiusura

Il coordinatore ha fermato 37096 (larghezza logica 7, cpu02) per decisione dell'utente.
Un lavoratore parallelo nuovo, con più core dentro lo stesso lavoro e tabella condivisa
(`docs/INDAGINE_PAVIMENTO_PARALLELA.md`, worktree `dama-indagine`), chiude SAB_21_22_117
come lavoro unico in 516 s a 7 core: circa 3 600 core-secondi e 0,85 G espansioni. Per
contare, l'ordine di Kingsrow nel gestore dovrebbe dare un fattore 4–7. La domanda sulle
alternative di X è superata da quella via.

Parziali, ritirati in `_cluster/gestore7/37096/`. Punteggi: 341 posizioni, tutte con
punteggio esatto. Le corse O e K hanno diviso 20 nodi di X su SAB_21_22_117 e 82 su
SAB_21_22_061, tutti con punteggio: nessuna posizione mancante. «Core-s occupati» è la CPU
ricevuta (slot occupati per secondo); «assegnati» è lavoratori × parete.

| Larghezza | Bersaglio | Variante | Esito | Core-s occupati | Core-s assegnati | Espansioni G | Minuti | Slot liberi |
|---|---|---|---|---:|---:|---:|---:|---:|
| 28 (37073) | SAB_21_22_117 | B | `VALIDO` | 15 041 | 35 472 | 9,86 | 21,1 | 58% |
| 28 (37073) | SAB_21_22_117 | A | `VALIDO` | 15 730 | 36 163 | 10,27 | 21,5 | 56% |
| 7 (37096) | SAB_21_22_117 | B | `VALIDO` | 16 644 | 25 104 | 11,57 | 59,8 | 34% |
| 7 (37096) | SAB_21_22_117 | A | `VALIDO` | 17 899 | 26 941 | 12,47 | 64,1 | 34% |
| 7 (37096) | SAB_21_22_117 | O | `VALIDO` | 16 523 | 24 970 | 11,20 | 59,5 | 34% |
| 7 (37096) | SAB_21_22_117 | K | `VALIDO` | 16 468 | 24 894 | 11,19 | 59,3 | 34% |
| 7 (37096) | SAB_21_22_061 | B | `VALIDO` | 47 108 | 66 408 | 32,82 | 158,1 | 29% |
| 7 (37096) | SAB_21_22_061 | A | fermata a 67 min | 19 896 | 28 285 | 13,61 | 67,3 | 30% |
| 7 (37096) | SAB_21_22_061 | O | fermata a 72 min | 21 247 | 30 178 | 14,10 | 71,9 | 30% |
| 7 (37096) | SAB_21_22_061 | K | non partita fino in fondo, senza riassunto | | | | | |

A e O su SAB_21_22_061 non le ha fermate l'arresto del lavoro. Le ha fermate la regola di
misura: 30 minuti senza una riga `radice` nuova. A 7 lavoratori quella pausa può capitare
anche in una corsa che chiude (B ha chiuso in 158 minuti). Per una ripetizione la regola è
spenta sotto i 28 lavoratori e resta solo il tetto in core-secondi (`gestore7_kr_comune.sh`).

**Che cosa dicono i parziali.** C'è un solo bersaglio completo, quindi la regola dichiarata
(stesso segno su tutti i bersagli) non può dare un effetto «reale».
- **La logica stretta costa CPU ma meno core assegnati.** B a larghezza 7 contro 28 su
  SAB_21_22_117: +11% di core-secondi occupati e +17% di espansioni, ma −29% di core-secondi
  assegnati (34% di slot liberi contro 58%), con 2,8 volte la parete.
- **`priorita` senza oracolo non aiuta nemmeno a larghezza 7.** Rispetto a B costa +7,5% di
  core-secondi e +7,8% di espansioni, come a 28 (+4,6% e +4,2%).
- **Kingsrow annulla quel costo ma non va oltre B.** O e K stanno a −0,7% e −1,1% di
  core-secondi e a −3,2% e −3,3% di espansioni rispetto a B: secondo la regola, nessun
  effetto. Rispetto ad A risparmiano l'8% di core-secondi e il 10% di espansioni, ma A è
  peggio di B.
- **Non misurato fino in fondo:** la variante con Kingsrow su un secondo bersaglio, e
  qualunque uscita lunga a larghezza 7.

**Conclusione.** Su questo bersaglio l'ordine delle mosse di X, anche guidato da Kingsrow e
anche a larghezza 7, vale qualche punto percentuale. Il lavoratore parallelo vale un fattore
4–7. Le politiche di X (`priorita`, `fronte`, `kingsrow`) restano nel codice, spente per
difetto; nella campagna nessun cambio di configurazione. La riserva di core resta spenta
(`docs/RISERVA_DI_CORE.md`).

**Per ripetere** (per esempio sul gestore con il lavoratore parallelo): gli stessi due lavori
della sezione precedente, con la cache privata dei punteggi già pronta. Se cambia il
gestore vanno rifatti anche i riferimenti B e A di 37073 alla stessa larghezza (variabile
`PRIMA`).

```sh
SOL_FULLDB=1 SOL_HOST=cpuNN scripts/cluster/sol_lungo.sh gestore7 28 1200 190     manager/bench/cluster/gestore7_kr7.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
python3 manager/bench/gestore7_kr_tabella.py --larghezza 7 _cluster/gestore7/<id>     --larghezza 28 _cluster/gestore7b/37073 --oracolo _cluster/gestore7/<id>/kingsrow/oracolo.txt
```

## Tetto elastico e riserva di core

Spostati in `docs/RISERVA_DI_CORE.md` (disegno, revisione, misure 37081 e 37084,
allineamento con la campagna).
