# Lettore veloce del database (`egdb/`)

Questo documento descrive `egdb/`, il lettore **veloce e non fidato** del database di Kingsrow, le misure fatte per costruirlo e i prossimi passi. Il codice e il riferimento dell'interfaccia sono in `egdb/README.md` (in inglese).

## 1. A che cosa serve

Il risolutore e una futura versione veloce della scansione di coerenza chiedono al database moltissimi valori. Il lettore fidato `egdb_raw/` è volutamente semplice e misura circa 320 000 letture casuali al secondo su un thread del portatile scarico. `egdb/` deve dare **esattamente le stesse risposte**, molto più in fretta.

**Confine di fiducia.** `egdb/` sta fuori dalla base fidata (DESIGN 2.4). Può usare codice fidato (`egdb_raw`: lettura dei `.idx1`, costanti del formato, tabelle di Tunstall) e `core/` (posizioni, rilevamento delle prese); `egdb_raw/` e `core/` non sono stati modificati. Nessun certificato si appoggia a `egdb/`.

**Valori grezzi.** `lookup()` restituisce il valore memorizzato, come `egdb_raw`, anche nelle posizioni con una presa (dove il valore non ha significato). La funzione separata `lookup_checked()` risponde `Excluded` se uno dei due lati ha una presa. `egdb/` non trasforma mai una posizione esclusa in una foglia (DESIGN 8 ter, punto 9).

## 2. Come funziona una lettura

Una lettura di `egdb_raw` costa quasi tutta nella **scansione lineare del blocco** da 4096 byte: per trovare la posizione numero *i* bisogna sommare le lunghezze dei codici dall'inizio del blocco, in media circa 2000 byte. Il resto (indice, ricerca binaria del blocco) costa poco in confronto. `egdb/` attacca prima questo termine.

Il percorso di una lettura in `egdb/`:

1. **Conversione** dal formato di `core` (casella *n* = bit *n*−1) a quello del database (ordine dei bit invertito dentro ogni gruppo di 4): 8 istruzioni per maschera.
2. **Tabella del materiale.** Una tabella fissa di 2 592 voci, indicizzata da (pedine nere, dame nere, pedine bianche, dame bianche, tratto), dice subito: non coperto, colore non memorizzato, oppure quale fetta normalizzata e se la posizione va ribaltata. Niente ricerche in mappe.
3. **Indice** (FORMATO 4.3). I tre ranghi combinatori usano `pext` (BMI2) per togliere le caselle occupate e un rango colex **senza salti**: sempre 5 passi, e un bit sentinella seleziona una riga di zeri quando i pezzi finiscono. Anche il ribaltamento di 180° è senza salti: si calcolano tutte e due le orientazioni e si sceglie.
4. **Sottofetta** = indice diviso 2^31.
5. **Blocco: tabella a secchielli.** Per ogni sottofetta, una tabella `secchiello[indice >> s] = primo blocco possibile`, con secchielli larghi da un quarto a metà dello span medio di un blocco; poi 0–2 confronti con gli inizi dei blocchi vicini. Sostituisce la ricerca binaria di `egdb_raw` (fino a 17 passi, ognuno un possibile fallimento di cache).
6. **Linea di controllo (checkpoint).** Per ogni blocco una riga di cache da 64 byte: 15 contatori che dicono quante posizioni precedono i byte 256, 512, …, 3840 del blocco. Una ricerca binaria senza salti su questi 15 valori indica il **segmento di 256 byte** che contiene la posizione. La linea si costruisce la prima volta che serve (una scansione completa del blocco) e poi resta. È il "sotto-indice" che anche la DLL di Kingsrow costruisce in memoria (FORMATO 5.2), solo più rado.
7. **Scansione del segmento**: al massimo 256 byte invece di 4096, 8 byte per passo (una lettura da 64 bit, 8 accessi indipendenti alla tabella delle lunghezze, un solo confronto).
8. **Valore** dentro il codice: per i codici fatti di una sola run (la grande maggioranza) una tabella dà subito il valore virtuale; altrimenti si scorre la lista delle run (FORMATO 5.3), poi la permutazione `vmap` (FORMATO 5.5).

Strutture aggiuntive:

- **Fette piccole in chiaro.** Le sottofette con al più 5 pezzi vengono decodificate all'apertura in array da 2 bit per posizione (29 MB, 60 sottofette compresse). La lettura è un solo accesso alla memoria.
- **Lettura a lotti** (`lookup_batch`, per tutti i successori di un nodo): una pipeline software a 4 stadi su gruppi di 32 posizioni (indice → secchiello → blocco e linea → byte del segmento → decodifica). Ogni stadio fa il prefetch delle righe di cache per tutte le posizioni prima che lo stadio successivo le legga, così i fallimenti di cache di posizioni diverse si sovrappongono.
- **Lettura in due fasi** (`prepare` / `finish`): `prepare` calcola indice e sottofetta e fa il prefetch del secchiello; `finish` completa.
- **Lettura condizionale** (`lookup_if_cheap`): risponde solo se è economica, altrimenti `NotCheap`. "Economica" vuol dire: nessuna scansione di un blocco da 4 KB e nessun accesso a una pagina di dati che questo processo non ha già decodificato. In pratica: risposte immediate (nessun pezzo, non coperto, non memorizzato, non valida), valori unici, array in chiaro, e blocchi la cui linea di controllo è già costruita. Una linea costruita prova che il processo ha già letto quel blocco, quindi la pagina era residente. Non si accorge delle pagine scaricate nel frattempo: sui nodi del cluster il database sta tutto in RAM, quindi non succede; `mincore()` per ogni lettura costerebbe una chiamata di sistema e non è stato usato. È lo stesso spirito del lookup condizionale di Gilbert (blocco in cache sì/no), adattato al fatto che noi mappiamo tutto.
- **Cursore sequenziale** (`Cursor`, `decode_values`): percorre una fetta in ordine di indice. I valori si decodificano a run intere direttamente nel buffer (`memset` per run), senza ricerche. La posizione si aggiorna in modo incrementale: si passa alla combinazione successiva delle dame bianche (trucco di Gosper + `pdep` sulle caselle libere), poi delle dame nere, poi delle pedine; un `unrank` completo serve solo quando cambia il numero di pedine nere sulla prima riga. Il passo più frequente è in linea nell'intestazione. `rank()` e `unrank()` convertono in tutte e due le direzioni.
- **Contatori per thread** (`thread_stats`): esistono solo nella libreria compilata con `EGDB_STATS=1` (bersagli `*_stats`). Nella compilazione normale il codice che li aggiornerebbe non è compilato.

**Thread.** Nessun lock. Dopo `open()` l'unica scrittura condivisa è la costruzione delle linee di controllo: chi ne ha bisogno per primo la scrive (valori identici, scritture atomiche rilassate, poi lo stato con `release`; chi legge usa `acquire`). Due thread che costruiscono la stessa linea scrivono gli stessi numeri: è innocuo.

**Memoria** (2–8 pezzi): inizi dei blocchi + catalogo/vmap 7,3 MB; secchielli circa 14 MB; linee di controllo al più 78 MB (memoria virtuale: una pagina esiste solo quando qualcuno la scrive); array in chiaro 29 MB. Le tabelle sono in memoria anonima con `MADV_HUGEPAGE`; i `.cpr1` sono mappati `MAP_SHARED` come in `egdb_raw` (una sola copia nella page cache per tutti i processi).

**Sicurezza.** `open()` ripete i controlli di struttura di `egdb_raw` (insieme dei file, righe `BASE`, contiguità e limiti dei flussi), quindi nessuna lettura esce dal flusso della sua sottofetta. Ogni linea di controllo, quando viene costruita, verifica che i codici del blocco sommino esattamente allo span dichiarato dal `.idx1`; se no, `FormatError`.

## 3. Come si è misurato

**Il portatile era condiviso** (una scansione del database con 8 thread, test del risolutore): carico medio 12–14 su 8 CPU logiche, CPU a 1,9 GHz. I tempi assoluti sono quindi **gonfiati di un fattore 3–5** rispetto alla macchina scarica (`egdb_raw` misura 7–10 µs per lettura contro i 3,1 µs del suo README) e oscillano del ±30 % tra una ripetizione e l'altra. Per questo:

- `egdb_bench` riporta, oltre al tempo reale, il **tempo CPU del thread** (`CLOCK_THREAD_CPUTIME_ID`), che esclude il tempo passato in attesa di una CPU (ma non la contesa delle cache e dell'hyperthread);
- ogni misura è ripetuta 3 volte, si riporta la mediana;
- i confronti A/B sono fatti a turni alternati (A, B, A, B) e valgono solo come rapporti;
- per non misurare il file system 9P di `/mnt/c` si è usata una copia dei 90 file in `~/dama-build/egdb-data` (ext4 di WSL; manifesto `egdb_raw` identico: `7a46c08f…d946d`); i test e le misure usano fette fino a 7 pezzi (515 MB di dati) dove serve che tutto stia nella page cache.

Le misure autorevoli le farà il coordinatore sul cluster con i comandi della sezione 7.

## 4. Scomposizione del costo di una lettura

Letture casuali su fette da 2 a 7 pezzi, compilazione `native`, un thread, tempo CPU per lettura (mediana). "L1" = sempre le stesse 64 posizioni (tutto in cache: costo di sole istruzioni).

Le fasi sono cumulative (ogni riga misura il percorso fino a quel punto); tra parentesi l'aumento rispetto alla riga precedente. Colonna "prima": la prima versione funzionante (v1: colex con ciclo, ribaltamento con salto, scansione a 4 byte), stesso giorno, stessa macchina ma in un altro momento. Colonna "dopo": versione finale (`final_native.tsv`). Il passaggio da v1 alla versione finale sulla lettura completa (962 → 604 ns) è **in buona parte rumore** del portatile: il confronto a turni alternati (esperimento 5) non mostra differenze significative sulla lettura completa casuale. Il salto vero è quello da `egdb_raw` a `egdb/` (linee di controllo, secchielli, tabella del materiale, fette in chiaro).

| Fase (cumulativa) | `egdb_raw` | `egdb/` prima (v1) | `egdb/` dopo |
|---|---|---|---|
| ciclo vuoto (misura) | — | 10 ns | 10 ns |
| conversione core → database | — | 31 ns | 19 ns |
| + normalizzazione + indice | 872 ns | 212 ns | 124 ns (+105) |
| + blocco (secchiello) | (ricerca binaria) | 251 ns (+39) | 199 ns (+75) |
| + segmento (linea di controllo) | — | 377 ns (+126) | 227 ns (+28) |
| + scansione e valore = **lettura completa, casuale** | **6 127 ns** (≈ 2 000 byte scanditi) | 962 ns (+585) | **604 ns** (+377; 127 byte scanditi) |
| lettura completa, sempre le stesse 64 posizioni (L1) | 6 305 ns | — | 287 ns |

Lettura dei numeri:

- In `egdb_raw` la scansione del blocco vale circa l'85 % del tempo, e lo stesso tempo si misura con tutto in cache (6 305 contro 6 127 ns): è calcolo, non memoria. Le linee di controllo lo tolgono quasi tutto: i byte scanditi per lettura di un blocco scendono da circa 2 000 a 127 (contatore `bytes_scanned` / `block_lookups` = 65 131 545 / 512 331).
- In `egdb/` restano tre termini simili: l'indice (≈ 105 ns), la scansione del segmento con la decodifica del codice (≈ 150 ns di calcolo, vedi la riga L1), e le attese di memoria (≈ 300 ns: differenza fra casuale e L1, soprattutto la riga del segmento e la linea di controllo).
- Con il portatile carico l'hyperthread gemello è sempre occupato: tutti i numeri di calcolo ne risentono. Sul cluster ci si aspetta meno calcolo e più memoria (dati molto più grandi).

## 5. Esperimenti

Tutti in tempo CPU per lettura, mediane, a turni alternati, letture casuali 2–7 pezzi salvo dove indicato. Il rumore tra due turni è ±20–30 %: differenze sotto il 20 % non sono significative.

| # | Esperimento | Risultato | Esito |
|---|---|---|---|
| 1 | Linee di controllo (segmenti da 256 byte) contro scansione dall'inizio del blocco (`--no-checkpoints`) | 590–620 ns contro 2 290 ns | **tenuto** (×3,7) |
| 2 | Granularità dei segmenti: 128 / 256 / 512 byte | 577–654 / 588–623 / 673–799 ns | **256 tenuto**: 128 non è misurabilmente meglio e raddoppia la memoria delle linee (2 righe di cache per blocco) |
| 3 | Tabella a secchielli contro ricerca binaria sugli inizi dei blocchi (`--no-buckets`) | 590–620 contro 715–830 ns | **tenuto** (≈ −20 %) |
| 4 | Pagine grandi per le tabelle (`--no-huge-pages`) | 590–620 contro 630–690 ns | **tenuto** (≈ −8 %, al limite del rumore) |
| 5 | Tre compilazioni a turni alternati (3 turni, fase `breakdown`): finale (colex senza salti + scansione a 8 byte); solo scansione a 4 byte (`-DEGDB_SCAN8=0`); ciclo colex + scansione a 4 byte (`-DEGDB_SCAN8=0 -DEGDB_BRANCHLESS_COLEX=0`) | indice su posizioni casuali: 137–153 / 158–175 / 162–191 ns. Lettura completa casuale: 622–773 / 597–662 / 564–598 ns. Lettura L1: 305–338 / 355–501 / 254–287 ns | **misto**. L'indice senza salti è più veloce sulle posizioni casuali (−15 %); la scansione a 8 byte è più veloce in L1; sulla lettura completa casuale le tre varianti sono nel rumore (la versione col ciclo sembra perfino un po' meglio). Nel caso L1 il ciclo è favorito in modo artificiale: con sempre le stesse 64 posizioni il predittore dei salti le impara. Tenuta la versione finale; **da ripetere sul cluster** (gli interruttori di compilazione restano apposta) |
| 6 | Solo colex senza salti contro ciclo colex (nel resto uguale) | ricerca simulata 418–447 contro 396–415 ns; casuale 669–719 contro 704–776 ns | pari: **tenuto** quello senza salti (non dipende dalla forma del lavoro) |
| 7 | Fette in chiaro fino a 5 pezzi contro nessuna (`--flat 0`) | ricerca 418–447 contro 491–560 ns; casuale 669–719 contro 740–770 ns | **tenuto** (≈ −12 %, 29 MB) |
| 8 | Fette in chiaro fino a 6 pezzi (`--flat 6`) | casuale 494–628 ns, ricerca 433–470 ns; 559 MB e 20 s di apertura | **opzione**, non predefinito (vedi 8) |
| 9 | Lettura a lotti (pipeline a 4 stadi) contro lettura singola | casuale 476–640 contro 581–720 ns; ricerca 422–452 contro 418–447 ns | **tenuto** come interfaccia; guadagno piccolo qui perché il portatile carico è limitato dal calcolo, non dalla memoria; da rimisurare sul cluster con i dati a 9–10 pezzi |
| 10 | `prepare`/`finish` con 8 letture di anticipo | casuale 588 contro 718 ns (misura finale; nelle prove A/B 545–650 contro 580–720); ricerca uguale | **tenuto**, guadagno piccolo (≈ −15 % sul casuale) |
| 11 | Cursore: passo più frequente in linea nell'intestazione | 37–44 → 19–21 ns per posizione | **tenuto** |
| 12 | Puntatore diretto alle tabelle di Tunstall invece della statica locale (`code_tables()`, con guardia di inizializzazione) | non separabile dal rumore | tenuto (meno istruzioni) |

**Un errore trovato durante gli esperimenti.** La prima stesura del ribaltamento senza salti (esperimento 5) sceglieva la maschera sbagliata per `rev32` delle pedine normalizzate; per le posizioni ribaltate l'indice usciva dalla fetta e la lettura rispondeva `Invalid`. Lo ha trovato il controllo a campione che `egdb_bench` fa all'inizio di ogni carico (`# self-check … mismatches`, 4 586 su 16 667) e la differenza dei checksum; i test unitari non lo vedevano perché provano la funzione indice sulle maschere già normalizzate. Corretto prima di tutte le misure riportate qui; le misure fatte con l'errore sono state rifatte. Da allora il controllo a campione è sempre attivo nel benchmark.

**Idee valutate e scartate senza implementarle** (con il motivo):

- *Cache per thread di blocchi decodificati*: un blocco copre in media 266 000 posizioni, cioè 66 KB a 2 bit: pochi blocchi riempirebbero la L2, e con le linee di controllo la decodifica costa già solo ~120 byte di scansione.
- *Decodifica a più simboli con tabelle a coppie di byte*: 65 536 voci × 30 cataloghi = 7,8 MB, non sta in cache.
- *SIMD con `gather` per le lunghezze*: su Skylake/Cascade Lake un `vpgatherdd` da 8 elementi costa più di 8 letture scalari indipendenti, che la scansione a 8 byte fa già in parallelo.
- *`mincore()` per la lettura condizionale*: una chiamata di sistema per lettura, più cara della lettura stessa.

## 6. Risultati per carico di lavoro

Versione finale, fette da 2 a 7 pezzi, `--n 1000000 --reps 3`, mediane, tempo CPU per operazione (fra parentesi il tempo reale). File: `~/dama-build/egdb/final_native.tsv`, `final_portable.tsv`, `final_scaling.tsv`, `final_stats.tsv`. **Promemoria: portatile condiviso, tempi assoluti gonfiati di 3–5 volte, rumore ±30 %; contano i rapporti.**

| Carico | `egdb_raw` | `egdb/` native | accelerazione | `egdb/` portabile | accelerazione |
|---|---|---|---|---|---|
| `random`, lettura singola | 6 625 ns (9 068) | 718 ns (1 092) | **×9,2** | 999 ns | ×7,3 |
| `random`, due fasi (8 di anticipo) | | 588 ns (906) | ×11,3 | 973 ns | ×7,5 |
| `random`, lotti da 16 | | 624 ns (824) | ×10,6 | 864 ns | ×8,4 |
| `random`, condizionale (dopo il primo passaggio risponde sempre) | | 747 ns | ×8,9 | 999 ns | ×7,3 |
| `search`, lettura singola | 7 739 ns (10 324) | 419 ns (681) | **×18,5** | 630 ns | ×10,6 |
| `search`, lotto per nodo (5,45 successori) | | 422 ns (497) | ×18,3 | 638 ns | ×10,5 |
| `cursor`, solo valori (`decode_values`) | 3 770–9 820 ns | **3,2–5,7 ns** | ×660–3 100 | 4,6–7,2 ns | ×550–2 200 |
| `cursor`, valori e posizioni (`Cursor`) | | **17–24 ns** | ×155–565 | 107–127 ns | ×31–90 |
| `cursor`, `unrank` + lettura singola | | 830–1 270 ns | ×3,8–11 | 1 490–2 010 ns | |
| `scan` (fetta 2212: cursore + successori delle posizioni senza prese) | 50 932 ns per posizione | 2 742–2 771 ns | **×18,4** | 4 339–4 634 ns | ×12 |

Nel carico `search` (passeggiate casuali da posizioni a 7 pezzi): 183 417 nodi, 5,45 successori per nodo; il 27,6 % delle letture è servito dalle fette in chiaro, il 16,7 % da sottofette a valore unico, il 55,3 % da un blocco (contatori di `final_stats.tsv`).

Il cursore in compilazione portabile è 5 volte più lento perché senza BMI2 `pdep` è un ciclo; sul cluster si usa la compilazione native.

**Due thread** (`final_scaling.tsv`, tempo reale per lettura, native): `random` lettura singola 1 019 → 552 ns, `egdb_raw` 8 384 → 5 533 ns; `search` 637 → 393 ns, `egdb_raw` 9 652 → 5 562 ns. Con 2 thread il rapporto resta ×10 (`random`) e ×14–15 (`search`). Più di 2 thread sul portatile non ha senso stasera; la scalabilità fino a 28 thread va misurata sul cluster (sezione 7).

**Con 8 pezzi** (`final_native_8.tsv`: `--pieces 2-8 --n 500000 --raw-n 200000`, tutti i 4,6 GiB nella page cache, che sul portatile ci sta appena): `random` `egdb_raw` 10 084 ns CPU (11 345 reali), `egdb/` lettura singola 708 ns (868), lotti da 16 640 ns (704): **×14–16**. `search` da posizioni a 8 pezzi (5,73 successori per nodo): `egdb_raw` 7 904 ns, `egdb/` 435 ns singola, 452 ns (reali) a lotti per nodo: **×17–20**. Con dati più grandi il vantaggio cresce, perché `egdb_raw` paga anche più fallimenti di cache nella ricerca binaria e nel blocco intero.

## 7. Come lanciare il benchmark (cluster)

Compilazione e test (tutto in una cartella di build fuori dai sorgenti):

```sh
cmake -S egdb -B ~/dama-build/egdb -DCMAKE_BUILD_TYPE=Release
cmake --build ~/dama-build/egdb -j 8
cd ~/dama-build/egdb
DAMA_EGDB_DIR=/percorso/db_2_8 ctest --output-on-failure      # unit, unit_native, db_* (portable e native)
```

`egdb_bench` (portabile), `egdb_bench_native` (`-march=native`), `egdb_bench_native_stats` (con i contatori). Uscita TSV su stdout; righe `#` di commento (configurazione, memoria, controllo di uguaglianza con `egdb_raw`, contatori). Colonne: `workload impl variant threads rep ops seconds ops_per_s ns_per_op speedup_vs_raw cpu_seconds cpu_ns_per_op cpu_speedup_vs_raw checksum extra`. Il `checksum` (somma dei valori) deve essere uguale per tutte le implementazioni di uno stesso carico; ogni carico parte con un controllo a campione `# self-check … 0 mismatches`.

Prima delle misure conviene portare i file nella page cache (`cat /percorso/db_2_8/*.cpr1 > /dev/null`), altrimenti la prima ripetizione misura il disco.

```sh
DB=/percorso/db_2_8; B=~/dama-build/egdb
# 1. un thread, tutti i carichi, portabile e native (semi fissi, mediane di 5)
$B/egdb_bench        --db $DB --n 2000000 --reps 5 --workloads random,search,cursor,scan,breakdown > portable.tsv
$B/egdb_bench_native --db $DB --n 2000000 --reps 5 --workloads random,search,cursor,scan,breakdown > native.tsv
# 2. scalabilità 1, 2, 4, 8, 16, 28 thread (random e search, egdb_raw compreso)
$B/egdb_bench_native --db $DB --n 4000000 --reps 3 --threads 28 --workloads scaling > scaling.tsv
# 3. contatori (byte scanditi, linee costruite, risposte condizionali)
$B/egdb_bench_native_stats --db $DB --n 1000000 --reps 2 --workloads random,search > stats.tsv
# 4. esperimenti della sezione 5 sull'hardware vero
for x in "" --no-checkpoints --no-buckets --no-huge-pages "--flat 0" "--flat 6" "--prebuild 28"; do
  $B/egdb_bench_native --db $DB --n 2000000 --reps 3 --workloads random,search $x > exp_${x//[- ]/}.tsv
done
# 5. con NUMA: stesso carico con i thread su un solo socket e intercalati
numactl --cpunodebind=0 --membind=0 $B/egdb_bench_native --db $DB --n 4000000 --threads 28 --workloads scaling > numa0.tsv
numactl --interleave=all            $B/egdb_bench_native --db $DB --n 4000000 --threads 28 --workloads scaling > numa_il.tsv
```

Opzioni utili: `--pieces MIN-MAX` (fette considerate), `--raw-n` (letture di `egdb_raw`, che è lento: di default quante `--n`), `--cursor-n` (posizioni per fetta nel carico `cursor`), `--walk-len` (lunghezza delle passeggiate casuali), `--seed`.

I carichi: `random` = posizioni casuali uniformi sulle fette memorizzate (orientamento e tratto casuali, come `egdb_tool velocita`); `search` = passeggiate casuali con `core` da posizioni senza prese con il numero massimo di pezzi, leggendo tutti i successori di ogni nodo (singolo, due fasi, lotto per nodo, condizionale); `cursor` = la fetta più grande per ogni numero di pezzi, solo valori (`decode_values`), valori e posizioni (`Cursor`), e `unrank` + lettura; `scan` = forma della scansione di coerenza: cursore su una fetta e, per ogni posizione senza prese, lettura di tutti i successori; `scaling` = `random` e `search` con 1, 2, 4, … N thread; `breakdown` = tempo di ogni fase della lettura.

## 8. Domande aperte e prossimi passi (10 pezzi, cluster)

1. **Le misure vere.** Sul portatile carico il lettore risulta limitato dal calcolo; sul cluster, con 117 GB di dati e 28 thread, conterà molto di più la latenza della memoria. Lì vanno rimisurati soprattutto la lettura a lotti (esperimento 9) e le pagine grandi.
2. **Memoria con 9 e 10 pezzi.** Circa 28,7 milioni di blocchi: inizi e catalogo 172 MB, secchielli circa 350 MB (residenti, per processo), linee di controllo fino a 1,8 GB per processo (virtuali: solo i blocchi toccati). Con più lavori per nodo conviene un **file di linee di controllo condiviso**: costruito una volta (`prebuild_checkpoints`, 28 thread) e mappato `MAP_SHARED` in sola lettura da tutti i lavori, legato all'identità del database (manifesto). Non è implementato: l'interfaccia lo permette senza cambiare il percorso di lettura. Lo stesso vale per le fette in chiaro fino a 6 pezzi (559 MB per processo oggi).
3. **NUMA.** La page cache mette ogni pagina sul nodo del thread che l'ha letta per primo; con 2 socket metà delle letture attraversa il collegamento tra i socket. Da provare: riscaldare la cache con `numactl --interleave=all`, oppure una copia per nodo delle tabelle calde (secchielli, linee, fette in chiaro), che sono piccole. Le linee di controllo oggi finiscono sul nodo del primo thread che le scrive.
4. **TLB.** Le tabelle ausiliarie sono già in pagine grandi. I dati mappati dal file no: la page cache di ext4/xfs usa pagine da 4 KB, e con 117 GB quasi ogni lettura casuale manca anche nel TLB. Da provare sul cluster: copiare il database in un `tmpfs` montato con `huge=always` (pagine da 2 MB anche per i file), se la memoria del nodo lo consente.
5. **Prebuild o costruzione pigra.** Con la costruzione pigra il primo accesso a un blocco costa una scansione completa (4 KB). Nella ricerca i blocchi si riusano molto, quindi va bene; per lavori corti un `--prebuild 28` (o il file condiviso del punto 2) evita il costo iniziale. Da misurare quanto dura il prebuild di 117 GB già in cache.
6. **Indice.** Restano circa 150 ns per l'indice sul portatile carico. Un'idea più spinta: calcolare l'indice dei successori in modo incrementale da quello del padre (una mossa cambia 2–3 caselle), invece che da zero.
7. **Colori non memorizzati a 9–10 pezzi** (FORMATO 6): il lettore li tratta come `egdb_raw` (`NotStored`), ma con i file veri va rifatto il test differenziale.

## 9. Osservazioni su `egdb_raw/` e `FORMATO_EGDB.md`

Nessun errore trovato: su 5 000 000 + 5 000 000 + 1 000 000 posizioni per variante (portabile e native) e su 45,6 milioni di posizioni percorse con il cursore, `egdb/` ed `egdb_raw` danno sempre la stessa risposta. Alcune note, nessuna delle quali richiede una correzione:

1. `egdb_raw::Database::lookup` chiama `is_valid(p, &why)` con una `std::string` locale a ogni lettura: costa un po' (non conta rispetto alla scansione del blocco). Solo prestazioni.
2. FORMATO 2.3 dice che le sottofette da 2^31 compaiono già a 7–8 pezzi; secondo la stessa tabella (38 sottofette per 38 fette a 7 pezzi) nessuna fetta da 7 pezzi supera 2^31: le prime sono a 8 pezzi (97 sottofette per 39 fette). Il test del cursore attraverso l'indice 2^31 usa quindi una fetta da 8 pezzi. Anche FORMATO 0.1 ("sottofette con indici sopra 2^31 … sotto gli 8 pezzi … esistono già: per esempio db8-1313") è coerente con questo; è solo la frase di 4 ("esistono già a 7–8 pezzi") a essere imprecisa.
3. I sotto-indici da 64 byte della DLL (FORMATO 5.2) sono la stessa idea delle linee di controllo di `egdb/`; `egdb/` ne usa 15 per blocco invece di 64, perché stiano in una riga di cache.
4. Il test `unit` di `egdb/` compila senza modifiche `egdb_raw/tests/unit_tests.cpp` per usarne la modalità `--write-synthetic`; se quel file cambia interfaccia, il test di `egdb/` va adattato.
