# Formato del database WLD di Kingsrow Italian (versione 2, file `.cpr1` / `.idx1`)

Ricostruzione per **sola analisi statica** di `egdb64.dll` (installatore Kingsrow Italian 1.19e, 64 bit). Lo scopo è permettere a un'altra persona di scrivere da zero un lettore Linux indipendente.

Nessun eseguibile Windows è stato avviato: né l'installatore, né la DLL, né Wine o un emulatore. Si sono usati solo `innoextract`, `objdump` e script Python che leggono il file PE come dati.

**Aggiornamento (12/11/2026).** In un secondo momento è stato scaricato il database reale **da 2 a 8 pezzi**. Il prototipo è stato verificato su questi file (sezione 0.1): tutto ciò che riguarda 2–8 pezzi è ora **confermato sui file reali**. I file da 9 e 10 pezzi non sono ancora disponibili. Ciò che riguarda solo loro, in particolare quali fette hanno un solo colore, resta da verificare.

## 0. Come leggere questo documento

Ogni affermazione porta una di tre etichette:

| Etichetta | Significato |
|---|---|
| **[visto nel disassemblato — Ax]** | Letto nel codice macchina della DLL. `Ax` rimanda all'estratto commentato in Appendice A, che riporta gli indirizzi (VA, image base `0x180000000`; RVA = VA − `0x180000000`). |
| **[per analogia con egdb_intl — file/funzione]** | Dedotto dal sorgente pubblico del lettore per la dama internazionale di Ed Gilbert (`third_party/egdb_intl`, commit `eacf107`, 31/05/2024), senza un riscontro completo nella DLL. |
| **[ipotesi]** | Congettura non verificata. |
| **[confermato sui file reali]** | Verificato sui file reali del database da 2 a 8 pezzi con `analisi/kr_egdb_proto.py` (sezione 0.1). Quando accompagna un'altra etichetta, quest'ultima indica da dove viene l'affermazione. |

**Scoperta importante sul nome del tipo.** Nella DLL i file `.cpr1`/`.idx1` italiani appartengono al tipo **10**. Nell'enum di `egdb.h` il 10 è `EGDB_KINGSROW32_ITALIAN_WLD_TUN`; il tipo 7 (`EGDB_KINGSROW32_ITALIAN_WLD`) usa invece i file `.cpr`/`.idx`, cioè la "versione 1" (9 pezzi più un 10 pezzi parziale). Il database "Italian 10-piece wld version 2 (.cpr1, .idx1)" descritto da `Readme.pdf` è quindi il tipo 10, compresso con un codice **Tunstall** e non con il run-length classico **[visto nel disassemblato — A1, A2]**. Questo documento descrive il tipo 10. Il tipo 7 compare solo in breve (sezione 12).

Il formato del tipo 10 coincide quasi riga per riga con `egdb/egdb_wld_tunstall_v2.cpp` di egdb_intl. Cambiano la geometria (32 caselle, righe di 4), alcune costanti e le tabelle di decompressione. Queste tabelle **non** stanno nei file del database: sono compilate dentro la DLL e sono state estratte (sezione 5.4).

### 0.1 Validazione sui file reali (2–8 pezzi)

**Origine.** Cartella pubblica Mega "Kingsrow Italian 2 through 8 pieces WLD db v2" (`https://mega.nz/#F!XVAm0IbL!MShp2awKhs4bcjtfhw0hzw`). Contiene 3 file: `Kingsrow_Ital_8pc_WLD_Setup.exe` (308 631 byte), `…-1.bin` (2 099 691 264 byte) e `…-2.bin` (1 734 008 670 byte); in totale 3 834 008 565 byte (3,57 GiB).

Scaricati con `analisi/mega_dl.py` (protocollo delle cartelle pubbliche, solo libreria standard di Python più `openssl` per AES) a circa 0,9 MiB/s costanti, senza errori né limiti di quota.

**Estrazione.** `innoextract 1.9` ("KingsRow Italian WLD 8-piece database", setup data 5.5.6) nella cartella `third_party/kingsrow_italian/db_2_8/dati/app/`: codice di uscita 0, nessun avviso né errore sui checksum interni. Risultato: 90 file, **4 980 079 304 byte** (4,64 GiB), elencati in 0.2. L'installatore non è mai stato eseguito e le sue parti sono state cancellate dopo la validazione.

**Risultati** (registri in `db_2_8/checkfiles.log` e `db_2_8/coerenza.log`):

| Controllo | Esito |
|---|---|
| CRC-32 di ogni file contro la tabella della DLL (`0x18006a900`) | **90/90 uguali** |
| Righe `BASE` | 407: 351 sotto-database compressi, 56 a valore unico (34 `+`, 22 `-`; nessun `=` né `.`) |
| Fette attese 2–8 pezzi | 159/159 presenti; nessuna mancante o inattesa; ogni `db8-xxxx` contiene solo la sua fetta, ogni `db<N>` solo fette da N pezzi |
| Decodifica completa di ogni flusso (somma delle run contro `indices[]` e dimensione della sottofetta dalla funzione indice) | **351/351 corretti**; posizioni coperte 322 393 146 161 |
| Vettori di `egdb_example.cpp` con al più 8 pezzi | **318 provati, 0 errori** |
| Coerenza minimax con le regole del progetto (`ref/rules.py`), 2–4 pezzi | **5000 posizioni nel dominio controllate, 0 incoerenze, 0 non risolte** |
| Cataloghi usati | tutti i 30 (0–29), nessuno ≥ 30 |
| `vmap` usati | solo 27, 30, 39, 45, 54, 57; tutti permutazioni con v3 = 0, quindi i valori virtuali 0–2 vanno in WIN/LOSS/DRAW e nei dati non compare UNKNOWN |
| Fette non simmetriche con un solo colore (≤ 8 pezzi) | **nessuna**: per 2–8 pezzi entrambi i colori sono memorizzati, tranne le fette simmetriche, dove c'è solo il Nero al tratto come previsto in 3.3 |

**Correzione rispetto alla prima versione.** In 325 dei 351 sotto-database l'**ultimo** codice copre posizioni oltre la fine della sottofetta: è un riempimento, fino a 7 668 posizioni. La prima versione del controllo (10.2) pretendeva che la somma finale fosse esattamente la dimensione della sottofetta, ed era quindi sbagliata. Le run devono invece arrivare esattamente a `indices[k+1]` alla fine di ogni blocco **intermedio**, e qui la verifica è riuscita su tutti i blocchi, senza byte inutilizzati in coda. La DLL non legge mai oltre l'ultimo indice valido, quindi il riempimento non cambia nulla per la ricerca.

Nessun'altra affermazione del documento è stata smentita.

**Sintassi reale dei `.idx1`**: righe terminate da `\r\n`; nessuna riga `#`; dati subito dopo `:`, come presupposto. Prime righe di `db2.idx1`:

```
BASE0,1,0,1,0,b:0/0,13,39
BASE0,1,1,0,0,b:0/160,24,45
BASE0,1,1,0,0,w:0/235,28,27
BASE1,0,1,0,0,b:0/323,22,39
```

### 0.2 File reali da 2 a 8 pezzi (dimensioni in byte)

| File | .cpr1 | .idx1 | | File | .cpr1 | .idx1 |
|---|---|---|---|---|---|---|
| db2 | 392 | 114 | | db8-2222 | 567 640 142 | 2 350 429 |
| db3 | 4 940 | 333 | | db8-2231 | 707 878 357 | 2 979 262 |
| db4 | 182 298 | 1 245 | | db8-2240 | 89 524 804 | 381 580 |
| db5 | 2 944 170 | 11 523 | | db8-2303 | 45 117 579 | 182 154 |
| db6 | 39 023 656 | 148 991 | | db8-2312 | 25 432 813 | 102 200 |
| db7 | 474 827 009 | 1 926 121 | | db8-2321 | 9 751 827 | 39 523 |
| db8-0404 | 6 973 109 | 26 935 | | db8-2330 | 715 879 | 2 933 |
| db8-0413 | 127 282 224 | 524 960 | | db8-3131 | 241 101 939 | 997 774 |
| db8-0422 | 174 325 862 | 732 610 | | db8-3140 | 96 548 899 | 396 364 |
| db8-0431 | 56 226 957 | 238 507 | | db8-3203 | 203 566 122 | 846 556 |
| db8-0440 | 4 854 086 | 19 765 | | db8-3212 | 112 821 754 | 458 689 |
| db8-0503 | 468 592 | 1 851 | | db8-3221 | 17 660 202 | 71 209 |
| db8-0512 | 792 821 | 3 198 | | db8-3230 | 759 954 | 3 109 |
| db8-0521 | 460 600 | 1 861 | | db8-4040 | 11 611 352 | 45 697 |
| db8-0530 | 48 541 | 220 | | db8-4103 | 119 518 388 | 497 142 |
| db8-1313 | 195 854 117 | 802 539 | | db8-4112 | 251 808 816 | 1 050 366 |
| db8-1322 | 819 756 196 | 3 439 471 | | db8-4121 | 34 312 934 | 141 020 |
| db8-1331 | 342 595 185 | 1 433 324 | | db8-4130 | 592 746 | 2 387 |
| db8-1340 | 32 978 632 | 140 245 | | db8-5003 | 20 686 628 | 83 227 |
| db8-1403 | 4 623 209 | 18 679 | | db8-5012 | 72 518 994 | 294 451 |
| db8-1412 | 6 352 854 | 25 710 | | db8-5021 | 34 756 326 | 139 305 |
| db8-1421 | 3 474 675 | 14 141 | | db8-5030 | 879 673 | 3 412 |
| db8-1430 | 240 907 | 1 012 | | | | |

Totale 4 980 079 304 byte. Date dei file: 26–30/03/2016. Elenco anche in `third_party/kingsrow_italian/db_2_8/file_reali.txt`.

**Ancora da validare (9 e 10 pezzi):** CRC e decodifica dei 51 file `db9-*`/`db10-*`, quali fette hanno un solo colore (sezione 6), sottofette con indici sopra 2^31 (a 8 pezzi le fette con più sottofette sono poche ma esistono già, e risultano corrette: per esempio `db8-1313` sottofetta 2, tutti i 318 vettori sono passati; fino a 7 pezzi ogni fetta ha una sola sottofetta, tabella 2.3), e i 59 vettori da 9 e 10 pezzi.

---

## 1. Contenuto dell'installatore

`third_party/kingsrow_italian/KingsrowItalianSetup64.1.19e.exe` (13 862 365 byte, SHA-256 `08e860d2…c37c480`). È un Inno Setup 6.1.0 unicode ("Kingsrow Italian x64 version 1.19e"), estratto con `innoextract 1.9` in `third_party/kingsrow_italian/estratto/`:

| File | Byte | SHA-256 (prefisso) | Ruolo |
|---|---|---|---|
| `app/egdb64.dll` | 465 408 | `eb3dadda930cd421…` | lettore dei database (oggetto dell'analisi) |
| `app/engines/kr_italian64.dll` | 1 257 472 | `91fbbd16ce36c299…` | motore; importa `egdb_open`, `egdb_identify`, `egdb_version` da `egdb64.dll`; cartella predefinita del db `C:\kr_ital_wld` |
| `app/engines/kr_italian.odb` | 24 286 804 | `e8f890b29973dd72…` | libro di aperture |
| `app/engines/weights_ital_v2.bin` | 9 375 020 | `a66913db173b53cb…` | pesi della valutazione |
| `app/engines/weights_nk_ital_v2.bin` | 12 754 604 | `f23deeb1e11cb5e0…` | pesi della valutazione |
| `app/engines/KingsrowItalianHelp.htm` | 14 439 | `8331f504c60cf39f…` | guida (nessun dato tecnico sul formato) |

**`egdb64.dll`**: PE32+ x86-64, linker MSVC 14.51, data di collegamento nell'intestazione **23/09/2026**. Il motore porta invece la data 22/11/2021: la DLL è stata ricompilata dopo il motore. Percorso PDB `D:\Projects\kingsrow-autoeval\egdb64.pdb`. Le risorse contengono solo il manifest: nessuna VERSIONINFO.

Esportazioni:

| Ordinale | Nome | RVA |
|---|---|---|
| 1 | `egdb_identify` | `0xb830` |
| 2 | `egdb_open` | `0xe470` |
| 3 | `egdb_version` (variabile `unsigned int`) | `0x5aac0`, valore **3** |

**[visto nel disassemblato — A1]** La DLL riconosce i tipi da 2 a 14. Oltre all'enum di `egdb.h` (0–12) ci sono il 13 (file `.base2`/`.bidx2`/`.cpr2`, inglese fino a 12 pezzi) e il 14 (`.bidx_mtc`/`.base_mtc`).

---

## 2. Nomi dei file e assegnazione delle posizioni ai file

> **Stato: [confermato sui file reali] per 2–8 pezzi.** I nomi, i 90 CRC, l'appartenenza di ogni fetta al suo file (2.2, prima un'ipotesi) e l'obbligo di avere `db2`…`db7` sono confermati. Per 9 e 10 pezzi restano nomi e CRC visti nel disassemblato.

### 2.1 Nomi

**[visto nel disassemblato — A1, A8]** Per il tipo 10 `egdb_open` imposta le estensioni `"idx1"` (campo `hdat+0x5e0`) e `"cpr1"` (`hdat+0x5f0`). Il nome completo si costruisce con `"%s%s.%s"`: cartella, prefisso, estensione.

**[visto nel disassemblato — A1, A8; nomi confermati dalla tabella CRC, 2.3]** Il prefisso è:

- `db<N>` per N = 2…7 pezzi: tutte le fette con N pezzi stanno in un solo file. La soglia è `hdat+0x110 = 7`.
- `db<N>-<bm><bk><wm><wk>` per N = 8, 9, 10: un file per fetta. Le quattro cifre sono uomini neri, dame nere, uomini bianchi e dame bianche, nella forma normalizzata (sezione 3.3): il Nero ha almeno tanti pezzi quanti il Bianco e, a parità, `bk ≥ wk`.

Il file è richiesto solo se `N ≤ pieces` (argomento di `egdb_open`). Se manca un `.cpr1` con N ≤ 7, `egdb_open` fallisce ("Cannot open"). Se N ≥ 8, scrive "not present" e prosegue **[visto nel disassemblato — A8]**.

### 2.2 Come il driver sceglie il file

Il nome del file non viene calcolato dalla posizione. All'apertura il driver legge tutti i `.idx1`. Ogni riga `BASE` dichiara una (sotto)fetta `(bm, bk, wm, wk, sottofetta, colore)` e la lega al file che si sta leggendo. Durante `lookup` la posizione, dopo la normalizzazione, dà la chiave `(bm, bk, wm, wk, colore)` e il numero di sottofetta. Il sotto-database trovato contiene il puntatore al file **[visto nel disassemblato — A4, A8]**.

In pratica, con i nomi della 2.1, una fetta normalizzata con N ≤ 7 pezzi sta in `db<N>`, una con N ≥ 8 sta in `db<N>-<bm><bk><wm><wk>` **[confermato sui file reali]** per 2–8 pezzi: ogni `db<N>` contiene solo fette da N pezzi e ogni `db8-xxxx` solo la sua fetta (0.1); `egdb_raw` lo ricontrolla a ogni apertura. Per 9 e 10 pezzi la regola resta da verificare sui file.

### 2.3 Elenco completo dei file attesi (dalla tabella CRC della DLL)

**[visto nel disassemblato — A10]** La funzione `verify` del tipo 10 (`0x180014d60`) usa la tabella `{const char *nome; uint32 crc}` a VA `0x18006a900`, con `0xc0` = 192 voci: 96 file `.cpr1` e 96 `.idx1`. I nomi coincidono esattamente con quelli prodotti dalla regola della 2.1 (controllo automatico: `analisi/fette_e_file.py`).

Elenco completo con i CRC: `third_party/kingsrow_italian/analisi/crc_italian_wld_tun.txt`. Sintesi:

| Pezzi | File | Fette (per colore) | Posizioni per colore (calcolate, 3.x/4.x) | Sottofette da 2^31 |
|---|---|---|---|---|
| 2 | `db2` | 3 | 2 620 | 3 |
| 3 | `db3` | 6 | 98 016 | 6 |
| 4 | `db4` | 14 | 3 605 970 | 14 |
| 5 | `db5` | 22 | 69 725 404 | 22 |
| 6 | `db6` | 37 | 1 336 069 102 | 37 |
| 7 | `db7` | 38 | 15 230 104 860 | 38 |
| 8 | 39 file `db8-xxxx` (4v4: 15; 5v3: 24) | 39 | 159 988 100 436 | 97 |
| 9 | 30 file `db9-xxxx` (5v4) | 30 | 998 874 699 888 | 479 |
| 10 | 21 file `db10-xxxx` (5v5, bk ≥ wk) | 21 | 5 356 197 564 816 | 2 504 |

Le colonne "posizioni" e "sottofette" **non** vengono dalla DLL: le ho calcolate con la funzione indice trascritta (sezione 4). La DLL non contiene dimensioni dei file né numeri di blocchi. Elenco per fetta: `analisi/fette_e_file.tsv`.

Esempi di CRC (CRC-32 standard, come `zlib.crc32`, dell'intero file, vedi A10):

| File | CRC | | File | CRC |
|---|---|---|---|---|
| `db2.cpr1` | `a42afaae` | | `db2.idx1` | `fc15d0f9` |
| `db7.cpr1` | `43ac2a43` | | `db7.idx1` | `1c9d057b` |
| `db8-4040.cpr1` | `b44657b0` | | `db8-4040.idx1` | `68ac1c67` |
| `db9-5040.cpr1` | `26510af7` | | `db9-5040.idx1` | `933b0f16` |
| `db10-5050.cpr1` | `4d21a767` | | `db10-5050.idx1` | `8d0fc3f2` |

**[visto nel disassemblato — A2]** `egdb_identify` (usata da `egdb_open` per scegliere il tipo) apre, da 12 pezzi a 2, i file della tabella a `0x18005aad0` (84 voci `{tipo, nome, pezzi, crc}`, elenco in `analisi/identify_table.txt`). Riconosce il tipo 10 se un file ha **esattamente** il CRC atteso: `db10-5050.idx1` = `8d0fc3f2` (→ 10 pezzi), `db9-5040.idx1` = `933b0f16`, `db8-4040.idx1` = `68ac1c67`, `db7.idx1` = `1c9d057b`, … fino a `db2.idx1` = `fc15d0f9`. Un insieme di file con un CRC diverso non viene riconosciuto come tipo 10.

---

## 3. Convenzioni della posizione

> **Stato: [confermato sui file reali].** Corrispondenza casella → bit, colori, controlli preliminari e normalizzazione con rotazione di 180°: confermati dai 318 vettori fino a 8 pezzi (0 errori) e dal controllo minimax su 5000 posizioni (0 incoerenze), che passa anche per posizioni ribaltate e per fette che mancano di un lato. Il formato `EGDB_ROW_REVERSED` non è stato provato.

### 3.1 Bitboard in ingresso e corrispondenza casella → bit

`lookup(handle, EGDB_BITBOARD *pos, int color, int cl)`. Colori: `EGDB_BLACK = 0`, `EGDB_WHITE = 1` (`egdb.h`).

Con `EGDB_NORMAL` la posizione è `{uint32 black; uint32 white; uint32 king}`. La nota di `egdb.h` per l'italiano ("righe invertite: bit 0 = casella 4, bit 1 = casella 3, …") vale così:

```
casella s (1..32, numerazione FID = numerazione Kingsrow, docs/REGOLE.md 2.1 e 7.2)
r = (s-1) div 4, c = (s-1) mod 4
bit(s) = 4*r + (3 - c)          inversa: s = 4*(b div 4) + (3 - b mod 4) + 1
```

- **[visto nel disassemblato — A3]** Per il tipo 10 con `EGDB_NORMAL` il wrapper `0x180014f50` divide soltanto la struttura in `{bm = black & ~king, bk = black & king, wm = white & ~king, wk = white & king}` e chiama il nucleo `0x1800129b0`: l'ordine dei bit `NORMAL` **è** quello interno. Con `EGDB_ROW_REVERSED` (`0x180014fa0`) ogni parola passa prima per la tabella `0x1800cad30`, che inverte i 4 bit di ogni nibble (tabella dei nibble `[0,8,4,12,2,10,6,14,1,9,5,13,3,11,7,15]` a `0x18004b800`, costruita in `0x1800017f0`). In formato Cake, quindi, il bit 0 è la casella 1.
- **Verificato sui dati**: per i 377 vettori italiani di `egdb_example.cpp` (sezione 10), le bitboard ricostruite dalla FEN con la formula qui sopra coincidono **tutte** con le bitboard scritte da Gilbert nel file.
- Colori: nelle FEN di Gilbert `B:` vuol dire "muove il Nero" e la lista `B` contiene i pezzi neri, che stanno su `black` e partono dalle caselle 1–12. È la stessa convenzione del progetto (`docs/INTERFACCIA_CLI.md`). Quindi `EGDB_BLACK` = Nero del progetto e `EGDB_WHITE` = Bianco **[visto sui dati di egdb_example.cpp]**.
- Geometria interna: le pedine nere non stanno mai sui bit 28–31 (caselle 29–32, promozione del Nero) e le pedine bianche mai sui bit 0–3 (caselle 1–4). È ciò che presuppone la funzione indice (sezione 4) **[visto nel disassemblato — A5]**.

### 3.2 Controlli preliminari del nucleo

**[visto nel disassemblato — A4]** Con `nbm, nbk, nwm, nwk` = conteggi dei bit, `nb = nbm + nbk`, `nw = nwm + nwk`:

1. `nb == 0` → `LOSS` (2) se `color == BLACK`, altrimenti `WIN` (1).
2. `nw == 0` → `LOSS` se `color == WHITE`, altrimenti `WIN`.
3. `nb + nw > pieces` (argomento di `egdb_open`, `hdat+0x10c`), `nb > 5` o `nw > 5` → `EGDB_SUBDB_UNAVAILABLE` (−2).

Il driver **non** controlla che i pezzi siano in posizioni legali (sovrapposizioni, pedine sulla riga di promozione) né che ci siano prese.

### 3.3 Normalizzazione (scambio dei colori)

**[visto nel disassemblato — A4]** La posizione si ribalta se:

```
needs_reversal = (nw > nb)
              or (nw == nb and nwk > nbk)
              or (nw == nb and nbm == nwm and nbk == nwk and color == WHITE)
```

Il ribaltamento è una **rotazione di 180°** con scambio dei colori. `rev32(x)` = inversione completa dei 32 bit (bit i → bit 31−i), ottenuta con la tabella a 16 bit `0x1800aad30` (`0x1800035f0`): `rev32(x) = rev16[x & 0xffff] << 16 | rev16[x >> 16]`.

```
nuovo bm = rev32(wm);  nuovo bk = rev32(wk);  nuovo wm = rev32(bm);  nuovo wk = rev32(bk)
scambia (nbm, nwm) e (nbk, nwk);  color ^= 1
```

Non si usano altre simmetrie (per esempio lo specchio sinistra-destra). La damiera italiana non ne ha di utili, perché la casella in basso a destra è sempre scura.

Dopo la normalizzazione il Nero ha più pezzi del Bianco, oppure tanti quanti ma con `nbk ≥ nwk`. Nelle fette perfettamente simmetriche (`nbm == nwm`, `nbk == nwk`) è sempre il Nero a muovere.

---

## 4. Funzione indice

> **Stato: [confermato sui file reali] fino a 8 pezzi.** Per tutti i 351 sotto-database compressi la decodifica completa copre esattamente la dimensione calcolata con 4.3/4.4 (salvo il riempimento finale, vedi 0.1). Le posizioni dei vettori e del controllo minimax danno i valori giusti. Le fette con più di una sottofetta (indici ≥ 2^31) compaiono dagli 8 pezzi (fino a 7 pezzi ogni fetta ha una sola sottofetta: tabella 2.3, 38 sottofette per 38 fette a 7 pezzi) e a 8 pezzi risultano corrette.

**[visto nel disassemblato — A5, A6]** Funzione `0x1800021e0(pos4, nbm, nbk, nwm, nwk, flag)`, chiamata dal nucleo del tipo 10 con `flag = 0`. Altri valori di `flag` selezionano varianti, per esempio un ordine diverso dei tre componenti, usate da altri tipi e non descritte qui. Con `flag = 0` coincide con `position_to_index_slice` di egdb_intl (`builddb/indexing.cpp`), con `MAXSQUARE = 32`, `ROWSIZE = 4`, `ROW0 = bit 0–3` e senza caselle "fantasma".

### 4.1 Tabelle

```
bicoef[n][k], n = 0..32, k = 0..7   (0x18006e4e0, costruita in 0x1800019c0)
    bicoef[n][0] = 1;  bicoef[n][k] = C(n,k) per 1 <= k <= min(n,7);  bicoef[0][k>0] = 0;
    gli altri valori (k > n) restano 0.

man_index_base[bm][wm][bm0], bm, wm = 0..7, bm0 = 0..4   (0x18009a130, costruita in 0x1800020e0)
    per ogni bm, wm:
        base = 0
        per bm0 = min(bm,4) giù fino a 0:
            man_index_base[bm][wm][bm0] = base
            base += C(24, bm-bm0) * C(28 - bm + bm0, wm) * C(4, bm0)
```

L'indice 0 della parte "uomini" corrisponde quindi al **massimo** numero di uomini neri sulla prima riga (bm0 = min(bm,4)).

### 4.2 Funzioni ausiliarie

```
rank_fwd(bb, interf):       # 0x180001f60 (con BMI2 usa pext: stesso risultato)
    idx = 0; piece = 1
    per ogni bit b di bb, dal meno significativo:
        sq0 = b - popcount(interf & ((1<<b) - 1))
        idx += C(sq0, piece); piece += 1
    return idx

rank_off(bb, offset):       # ciclo in linea a 0x180002500 / 0x180002540
    idx = 0; piece = 1
    per ogni bit b di bb, dal meno significativo:
        idx += C(b - offset, piece); piece += 1
    return idx

rank_rev(bb, interf):       # 0x180002030
    idx = 0; piece = 1
    per ogni bit b di bb, dal PIÙ significativo:
        sq0 = 31 - b - popcount(interf & (0xFFFFFFFF << b))
        idx += C(sq0, piece); piece += 1
    return idx
```

### 4.3 Indice della fetta

Le bitboard sono quelle interne, già normalizzate: `bm, bk, wm, wk`.

```
bm0_mask = bm & 0xF;  bm0 = popcount(bm0_mask)          # uomini neri sulla loro prima riga (caselle 1-4)
bmindex  = rank_off(bm ^ bm0_mask, 4)                    # altri uomini neri: bit 4..27 -> 0..23
bm0index = rank_off(bm0_mask, 0)                         # uomini neri sui bit 0..3
wmindex  = rank_rev(wm, bm)                              # uomini bianchi: bit 31..4 contati dall'alto,
                                                         #   saltando le caselle occupate da uomini neri
bkindex  = rank_fwd(bk, bm | wm)                         # dame nere sulle caselle libere da uomini
wkindex  = rank_fwd(wk, bm | wm | bk)                    # dame bianche sulle caselle rimaste

bmrange  = C(24, nbm - bm0);   bm0range = C(4, bm0)
bkrange  = C(32 - nbm - nwm, nbk)
wkrange  = C(32 - nbm - nwm - nbk, nwk)

men   = (wmindex * bmrange + bmindex) * bm0range + man_index_base[nbm][nwm][bm0] + bm0index
index64 = (men * bkrange + bkindex) * wkrange + wkindex
```

Le pedine non stanno mai sulla riga di promozione. Il Nero ha 24 caselle "normali" (bit 4–27) più le 4 della sua prima riga (bit 0–3), trattate a parte. Il Bianco ha 28 caselle possibili (bit 4–31) meno quelle occupate da uomini neri. Le dame si contano sulle caselle libere rimaste.

Dimensione della fetta (`0x1800026d0`):

```
size(nbm,nbk,nwm,nwk) = (man_index_base[nbm][nwm][0] + C(24,nbm) * C(28-nbm, nwm))
                        * C(32-nbm-nwm, nbk) * C(32-nbm-nwm-nbk, nwk)
```

**Controllo eseguito** (`analisi/kr_egdb_proto.py selftest`): su 8 fette (1010, 2010, 1110, 1111, 3020, 0201, 5000, 2011) l'indice di tutte le posizioni geometricamente possibili è una **biiezione** su `[0, size)`. Questo dimostra la coerenza della trascrizione, non la sua uguaglianza con la DLL. Quell'uguaglianza viene dalla lettura del codice (A5).

### 4.4 Sottofette

**[visto nel disassemblato — A4, A7]**

```
num_subslices = 1 se size <= 2^31, altrimenti ceil(size / 2^31)
sottofetta = index64 div 2^31;  index = index64 mod 2^31   (uint32)
```

Ogni sottofetta è un sotto-database separato nel `.idx1` (campo `sottofetta` della riga `BASE`).

---

## 5. Formato dei file

> **Stato: [confermato sui file reali] per 2–8 pezzi**, con una correzione in 5.2 (ultimo codice di un sotto-database, vedi 0.1). La sintassi reale dei `.idx1` coincide con 5.1 (righe con `\r\n`, nessuna riga `#`). I 30 cataloghi estratti dalla DLL decodificano correttamente i dati reali.

### 5.1 `.idx1`: testo ASCII

**[visto nel disassemblato — A8]** Il file si apre con `fopen(nome, "r")` e si legge così:

```
ripeti finché fscanf(" BASE%i,%i,%i,%i,%i,%c:", &bm,&bk,&wm,&wk,&sub,&col) > 0:
    (se restituisce < 6 campi -> "Error parsing")
    color = (col == 'b') ? BLACK : WHITE          # qualunque carattere diverso da 'b' vale WHITE
    se la tabella della fetta (bm,bk,wm,wk,color) non esiste:
        alloca num_subslices(bm,bk,wm,wk) voci da 72 byte, azzerate (calloc)
    c = fgetc()                                    # carattere SUBITO dopo ':' (nessuno spazio ammesso)
    se c è una cifra:
        ungetc(c); fscanf("%d/%d,%d,%d\n", &first_idx_block, &startbyte, &cat0, &vmap0)
            (se < 4 campi: fscanf("%c\n") e, se fallisce, "Bad line")
        singlevalue = 127 (NOT_SINGLEVALUE)
        indices[0] = 0; catalog[0] = (uint8)cat0; vmap[0] = (uint8)vmap0
        finché fscanf("%d,%d,%d\n", &idx, &cat, &vm) == 3:
            indices.append(idx); catalog.append((uint8)cat); vmap.append((uint8)vm)
        num_idx_blocks = numero di voci lette (1 + righe successive)
    altrimenti (c non è una cifra):
        '+' -> WIN (1),  '-' -> LOSS (2),  '=' -> DRAW (3),  '.' -> UNKNOWN (0)
        altri caratteri -> "Bad singlevalue line"
```

Significato dei campi, dall'uso in `lookup` e nel caricamento dei blocchi **[visto nel disassemblato — A4, A9]**:

- `first_idx_block`: numero del blocco da 4096 byte del `.cpr1` in cui iniziano i dati della sottofetta. A differenza della versione 1, non c'è il fattore `IDX_BLOCK_MULT`.
- `startbyte`: posizione (0…4095) del primo byte di dati dentro quel blocco. Salvata come `short`.
- `indices[k]`: primo indice (relativo alla sottofetta) codificato nel blocco `first_idx_block + k`; `indices[0] = 0`. Dal blocco k ≥ 1 i dati iniziano al byte 0.
- `catalog[k]`: quale delle 30 tabelle di decompressione usare per il blocco k (sezione 5.4).
- `vmap[k]`: permutazione da valori virtuali a valori reali per il blocco k (sezione 5.5).

Esempio sintetico di righe valide (formato dedotto dal parser, **non** copiato da un file vero):

```
BASE5,0,4,0,0,b:1234/517,7,39
88123456,7,39
176000017,12,57
BASE5,0,4,0,0,w:=
```

La fetta 5040 ha dimensione 998 568 024 < 2^31 (4.3), quindi una sola sottofetta (4.4): il campo `sottofetta` vale 0 per entrambi i colori, e gli indici delle righe di continuazione stanno sotto la dimensione. (Una versione precedente dell'esempio usava le sottofette 3 e 4 di questa fetta, che non esistono.)

### 5.2 `.cpr1`: binario, blocchi da 4096 byte

**[visto nel disassemblato — A8, A9]**

- Il file non ha intestazione. È una sequenza di blocchi da 4096 byte. Blocchi nel file = `ceil(dimensione / 4096)`; l'ultimo può essere corto e viene letto lo stesso.
- Il blocco `n` si legge da `n * 4096` (`SetFilePointer(n << 12)` e `ReadFile(0x1000)`).
- **[confermato sui file reali; correzione]** Ogni blocco intermedio di un sotto-database termina esattamente su `indices[k+1]`, senza byte inutilizzati. L'**ultimo** codice di un sotto-database può invece rappresentare più posizioni di quante ne restino nella sottofetta: è riempimento (325 casi su 351, fino a 7 668 posizioni) e non viene mai letto.
- I sotto-database dello stesso file sono contigui, nell'ordine delle righe `BASE` che hanno dati, e possono condividere un blocco: un sotto-database finisce a metà blocco e il successivo inizia a `startbyte`. L'ultimo blocco del file vale per l'ultimo sotto-database (`last_subidx_block = ((filesize-1) mod 4096) / 64`).
- Ogni byte è un **codice Tunstall**. Rappresenta `RUNLENGTH[cat][byte]` posizioni consecutive (da 1 a 15 871), con valori dati dalla lista di run `VALUE_RUNS` a partire da `VALUE_RUNS_OFF[cat][byte]`.

Per accelerare la ricerca, la DLL divide ogni blocco in 64 sotto-blocchi da 64 byte e ne calcola i sotto-indici in memoria al caricamento. Questi **non** sono scritti nei file e il risultato equivale a una scansione lineare dall'inizio del blocco **[visto nel disassemblato — A4, A9]**. C'è un solo vincolo: se il codice cercato cadesse oltre il byte 63 del sotto-blocco iniziale della scansione, la DLL scriverebbe "db block array index outside block bounds" e restituirebbe 0. Con file corretti non dovrebbe capitare.

### 5.3 Ricerca del valore dentro un sotto-database

**[visto nel disassemblato — A4, A7]**

```
k = find_block(0, num_idx_blocks, indices, index)   # ricerca binaria: ultimo k con indices[k] <= index (confronto senza segno)
blk = leggi_blocco(first_idx_block + k)
rl  = RUNLENGTH[catalog[k]];  vo = VALUE_RUNS_OFF[catalog[k]]
i   = (k == 0) ? startbyte : 0;   n = indices[k]
while n + rl[blk[i]] <= index:  n += rl[blk[i]]; i += 1
c   = blk[i];  r = index - n                     # posizione dentro il codice c
off = vo[c];  acc = len(off)                     # len(off) = VALUE_RUNS[off+1] | VALUE_RUNS[off+2] << 8
while acc <= r:  off += 3;  acc += len(off)
virtuale = VALUE_RUNS[off]                       # 0, 1 o 2
valore   = virtual_to_real[vmap[k]][virtuale]
```

### 5.4 Tabelle di decompressione (dentro la DLL)

**[visto nel disassemblato — A4; estratte con `analisi/extract_tun_tables.py`]**

- Catalogo a VA `0x18005b2b0`: 30 voci `{uint16 *runlength; uint16 *value_runs_off}`, ciascuna con 256 elementi. La voce 31 non è più una coppia di puntatori: il catalogo ha 30 voci.
- `VALUE_RUNS`: byte a VA `0x18004a3d0` (`.rdata`), terne `(valore_virtuale, lunghezza_lo, lunghezza_hi)`; vengono usati 5 041 byte.
- **Controllo di coerenza superato**: per tutti i 30 × 256 codici la somma delle lunghezze della lista di run vale esattamente `RUNLENGTH[cat][c]`. I valori virtuali usati sono solo 0, 1, 2.
- Le tabelle estratte sono in `analisi/kr_tun_tables.py` (`RUNLENGTH[30][256]`, `VALUE_RUNS_OFF[30][256]`, `VALUE_RUNS`). Un lettore Linux deve **includerle**: nei file del database non ci sono. Il catalogo 0 inizia con le stesse lunghezze (93, 94, 95, …) del catalogo 0 di `tunstall_decompress_v2.txt` di egdb_intl, ma le tabelle non sono state confrontate per intero.

### 5.5 Valori: virtuali → reali

**[visto nel disassemblato — A4, A6]** `virtual_to_real` è una tabella da 256 × 4 byte dentro la struttura del driver (`hdat+0x1c8`), costruita da `0x180012890`. Per ogni permutazione `(v0, v1, v2, v3)` di `{0,1,2,3}`:

```
virtual_to_real[v0 + 4*v1 + 16*v2 + 64*v3] = {v0, v1, v2, v3}
```

e quindi `valore = (vmap >> (2*virtuale)) & 3`, se `vmap` codifica una permutazione. Per un `vmap` che non lo è, il contenuto dipende dalla memoria non inizializzata **[ipotesi: con file validi non succede]**.

Valori reali: 0 = `EGDB_UNKNOWN`, 1 = `EGDB_WIN`, 2 = `EGDB_LOSS`, 3 = `EGDB_DRAW`. Con `vmap` validi il percorso del tipo 10 **non può restituire** `EGDB_DRAW_OR_LOSS` (4) né `EGDB_WIN_OR_DRAW` (5): i valori a valore unico vanno da 0 a 3 e le permutazioni contengono solo 0–3. Questi esistono solo nella versione 1 con `haspartials` (sezione 12). "Sconosciuto" è rappresentabile: come valore reale 0 dentro i dati, oppure come sotto-database a valore unico `.`.

---

## 6. Lato al tratto escluso

> **Stato:** per 2–8 pezzi [confermato sui file reali] che **nessuna** fetta non simmetrica ha un solo colore, quindi il caso «colore escluso» non si presenta fino a 8 pezzi. Per 9 e 10 pezzi resta tutto da verificare.

**[visto nel disassemblato — A4]** Dopo la normalizzazione il driver cerca la chiave `(bm, bk, wm, wk, color)`:

- se per quel colore non c'è nessuna riga `BASE` ma ce n'è almeno una per l'altro colore, `lookup` restituisce **`EGDB_UNKNOWN` (0)**;
- se non ci sono righe `BASE` per nessuno dei due colori, restituisce **`EGDB_SUBDB_UNAVAILABLE` (−2)**.

Il driver capisce quale colore è memorizzato **solo** dalla presenza delle righe `BASE …,b:` o `BASE …,w:` nei `.idx1`; la DLL non ha un elenco proprio.

Caso limite: se per una chiave esistono righe `BASE` ma manca la riga di una delle sue sottofette, quella sottofetta resta azzerata (allocata con calloc) e restituisce 0 (`UNKNOWN`) **[visto nel disassemblato per la logica; che l'allocatore `0x1800255d0` sia calloc è un'ipotesi molto probabile, per analogia con egdb_intl]**.

**[ipotesi]** Quali sottoinsiemi da 9 e 10 pezzi hanno un solo colore non si può sapere senza i `.idx1`. I vettori di `egdb_example.cpp` danno solo un indizio: per 10 pezzi compaiono il Bianco al tratto normalizzato solo in `db10-0514`, `db10-1423` e `db10-4150`, e per 9 pezzi in `db9-2304`, `3204`, `3213`, `4104`, `4113`, `5004`, `5013`, `5022`, `5040`. Tutti gli altri compaiono solo col Nero al tratto.

---

## 7. Cache e "autoload" (solo per quanto incide sulla lettura)

**[visto nel disassemblato — A4, A9; dettagli dei rapporti per analogia con egdb_intl — `initdblookup`]**

- Unità di lettura: il blocco da 4096 byte. La cache LRU tiene blocchi interi, indicizzati dal numero di blocco nel file.
- "Autoload": i file con al più 5 pezzi (`MIN_AUTOLOAD_PIECES = 5`, controllo `cmp [file+1],5`), più altri finché c'è memoria, vengono letti per intero in RAM all'apertura e poi chiusi. La decodifica è identica a quella da blocco.
- Durante l'apertura il driver pre-carica blocchi nella cache: non cambia i valori.
- `cl != 0` (ricerca condizionale): se il blocco non è in cache, `lookup` restituisce `EGDB_NOT_IN_CACHE` (−1) senza leggere il disco.

Un lettore indipendente può ignorare tutto questo e leggere il blocco necessario a ogni interrogazione.

---

## 8. `lookup` completo in pseudocodice

```
costanti: MAXPIECE = 5; SUBSLICE = 2^31; BLOCK = 4096
lookup(black, white, king, color, maxpieces):          # bitboard EGDB_NORMAL, 3.1
    bm = black & ~king; bk = black & king; wm = white & ~king; wk = white & king
    nbm, nbk, nwm, nwk = popcount(...)
    nb = nbm + nbk; nw = nwm + nwk
    if nb == 0: return color == BLACK ? LOSS : WIN
    if nw == 0: return color == WHITE ? LOSS : WIN
    if nb + nw > maxpieces or nb > 5 or nw > 5: return SUBDB_UNAVAILABLE
    if needs_reversal(nbm, nbk, nwm, nwk, color):                  # 3.3
        (bm, bk, wm, wk) = (rev32(wm), rev32(wk), rev32(bm), rev32(bk))
        swap(nbm, nwm); swap(nbk, nwk); color ^= 1
    index64 = slice_index(bm, bk, wm, wk)                          # 4.3
    tab = subdb[(nbm, nbk, nwm, nwk, color)]
    if tab is None:
        return subdb[(nbm, nbk, nwm, nwk, 1-color)] exists ? UNKNOWN : SUBDB_UNAVAILABLE
    s = tab[index64 div SUBSLICE];  index = index64 mod SUBSLICE
    if s.singlevalue != 127: return s.singlevalue                  # +,-,=,. -> 1,2,3,0
    (5.3) -> valore in {0,1,2,3}
```

`analisi/kr_egdb_proto.py` (metodo `Database.lookup4`) implementa esattamente questo; **validato sui file da 2 a 8 pezzi** (0.1).

---

## 9. Prove: dove trovarle

Ogni sezione rimanda agli estratti dell'Appendice A. Strumenti e file di lavoro (tutti in `third_party/kingsrow_italian/analisi/`):

| File | Contenuto |
|---|---|
| `egdb64.asm`, `egdb64_ann.asm` | disassemblato completo (objdump, sintassi Intel); la versione `_ann` ha i commenti con le stringhe puntate e gli inizi di funzione da `.pdata` |
| `tun_init.asm`, `tun_parseidx.asm`, `runlen_lookup.asm` | estratti delle funzioni principali |
| `pe.py`, `annotate.py`, `crc_tables.py`, `extract_tun_tables.py` | lettori del file PE (solo dati) |
| `strings_egdb64.txt`, `identify_table.txt`, `crc_tables.txt`, `crc_italian_wld_tun.txt`, `crc_italian_wld_v1.txt` | stringhe e tabelle estratte |
| `kr_tun_tables.py` | tabelle Tunstall estratte |
| `kr_egdb_proto.py` | prototipo (indice, parser `.idx1`, decompressore, autotest, controllo dei file), **validato sui file reali da 2 a 8 pezzi** (0.1) e confrontato con `egdb_raw/` dal test differenziale |
| `vettori_italiani.py` / `.tsv`, `fette_e_file.py` / `.tsv` | vettori di prova convertiti; elenco delle fette e dei file |
| `Readme_egdb.txt` | testo estratto da `Readme.pdf` |

---

## 10. Vettori di prova e controlli

### 10.1 Vettori italiani

`third_party/egdb_library/estratto/egdb_example/egdb_example.cpp` contiene, sotto `#ifdef ITALIAN_RULES` (righe 455–833), **377 posizioni italiane** con valore noto: da 2 a 10 pezzi (2: 6, 3: 12, 4: 28, 5: 44, 6: 74, 7: 76, 8: 78, 9: 31, 10: 28). Valori: 175 WIN, 129 LOSS, 73 DRAW; nessun UNKNOWN.

Il programma apre la cartella `c:/db_italian/wld_v2` con `EGDB_NORMAL` e si aspetta 0 errori, quindi i vettori si riferiscono al database v2. L'elenco completo, con FEN canonica del progetto, fetta normalizzata, file atteso, sottofetta e indice calcolati dal prototipo, è in `analisi/vettori_italiani.tsv`.

Campione (FEN nella forma canonica di `docs/INTERFACCIA_CLI.md`; valore dal punto di vista di chi muove; "fetta" = `bm,bk,wm,wk,tratto` dopo la normalizzazione; sottofetta e indice calcolati con la trascrizione di 4.3–4.4: **confermati sui file reali** per le righe fino a 8 pezzi, perché i 318 vettori fino a 8 pezzi danno il valore atteso (0.1); per le righe da 9 e 10 pezzi restano da provare sui file):

| # | FEN canonica | Valore | Fetta | File | Sottof. | Indice |
|---|---|---|---|---|---|---|
| 0 | `B:WK3:BK20` | DRAW | 0,1,0,1,b | db2 | 0 | 497 |
| 3 | `W:W19:BK3` | LOSS | 0,1,1,0,w | db2 | 0 | 435 |
| 4 | `B:W24:B11` | WIN | 1,0,1,0,b | db2 | 0 | 381 |
| 5 | `W:W24:B11` | DRAW | 1,0,1,0,b | db2 | 0 | 335 |
| 20 | `B:WK11,19:BK3,K4` | DRAW | 0,2,1,1,b | db4 | 0 | 188797 |
| 60 | `B:W21,K27:BK5,7,8` | WIN | 2,1,1,1,b | db5 | 0 | 4034177 |
| 120 | `B:W14,21:B6,K7,K20,K22` | WIN | 1,3,2,0,b | db6 | 0 | 18161616 |
| 200 | `B:W8,11,K22:B2,5,14,16` | LOSS | 4,0,2,1,b | db7 | 0 | 77201712 |
| 250 | `B:WK1,K2,K3,24:BK4,13,K18,K25` | DRAW | 1,3,1,3,b | db8-1313 | 2 | 307976504 |
| 253 | `W:WK1,14,22,K28:BK12,15,K16,K20` | DRAW | 1,3,2,2,w | db8-1322 | 2 | 1644112760 |
| 300 | `B:W19,20,21:BK5,12,22,26,K30` | WIN | 3,2,3,0,b | db8-3230 | 0 | 1310730808 |
| 320 | `B:WK4,9,K16,30:BK1,K11,K21,K24,K25` | WIN | 0,5,2,2,b | db9-0522 | 3 | 1745373792 |
| 340 | `B:WK2,K3,26,30:BK4,17,23,25,28` | WIN | 4,1,2,2,b | db9-4122 | 11 | 445375472 |
| 351 | `W:WK1,K10,K14,K18,19:BK4,K8,K16,K23,K27` | DRAW | 0,5,1,4,w | db10-0514 | 16 | 1913881378 |
| 352 | `B:WK2,9,K19,28,K29:BK4,K16,K24,K30,K31` | WIN | 0,5,2,3,b | db10-0523 | 30 | 413725476 |
| 358 | `W:WK6,15,K16,20,K25:BK7,K9,27,K28,K32` | DRAW | 1,4,2,3,w | db10-1423 | 130 | 1261833040 |
| 371 | `B:W8,11,19,K22,27:B3,5,9,K10,20` | DRAW | 4,1,4,1,b | db10-4141 | 31 | 1051484664 |
| 373 | `B:W18,26,28,31,32:BK5,7,11,15,24` | WIN | 4,1,5,0,b | db10-4150 | 5 | 2047580887 |
| 374 | `W:W18,26,28,31,32:BK5,7,11,15,24` | LOSS | 4,1,5,0,w | db10-4150 | 5 | 2047580887 |
| 375 | `B:W6,10,14,18,25:B4,8,16,20,26` | DRAW | 5,0,5,0,b | db10-5050 | 0 | 1991476788 |
| 376 | `W:W6,10,14,18,25:B4,8,16,20,26` | DRAW | 5,0,5,0,b | db10-5050 | 1 | 1533944979 |

Nota sulla conversione: le FEN di Gilbert usano già la numerazione e i colori del progetto. Cambia solo l'ordine dei pezzi nelle liste: la forma canonica li ordina per casella, `K` compresa (es. `B:WK3,K2,K1,24:…` → `B:WK1,K2,K3,24:…`). Le FEN originali sono nella colonna `fen_originale` del `.tsv`.

Nessun altro file del pacchetto (`egdb.h`, `Readme.pdf`, `.lib`, progetto VS) contiene vettori.

### 10.2 Controlli consigliati con i file veri (Linux, senza DLL)

1. **Sezioni 1–2**: `python3 -I kr_egdb_proto.py checkfiles <cartella> [max_pezzi]` calcola il CRC-32 di ogni file e lo confronta con la tabella della DLL. Se tutti i CRC coincidono, i file sono quelli che questa DLL si aspetta. **Eseguito sui file 2–8 pezzi: 90/90 uguali.**
2. **Sezione 5** (lo stesso comando): per ogni sotto-database decodifica l'intero flusso e controlla che `catalog < 30`, che ogni `vmap` sia una permutazione, che la somma delle run all'inizio di ogni blocco k valga `indices[k]` e che alla fine copra almeno la dimensione della sottofetta calcolata con la sezione 4 (l'ultimo codice può andare oltre: è riempimento, vedi 0.1). **Eseguito sui file 2–8 pezzi: superato.** È un controllo forte e incrociato di 4 (dimensioni), 5.1–5.4 e del confine tra sotto-database, che non richiede Windows.
3. **Sezione 2.2**: il file di ogni riga `BASE` deve essere `db<N>` (N ≤ 7) oppure `db<N>-<bm><bk><wm><wk>`; ogni `sub` deve essere < `num_subslices`.
4. **Sezione 6**: elencare per ogni fetta da 9 e 10 pezzi i colori presenti.
5. **Sezioni 3, 4, 5.3, 8**: `python3 -I kr_egdb_proto.py vectors <cartella> egdb_example.cpp [max_pezzi]` deve dare 0 errori sui 377 vettori. **Eseguito fino a 8 pezzi: 318 vettori, 0 errori.**
6. **Coerenza con le regole**: `python3 -I -B coerenza.py <cartella> <n> [seme]` (usa `ref/` in sola lettura). Su posizioni casuali da 2 a 4 pezzi senza prese per nessuno dei due lati, il valore del database deve essere il minimax dei successori; i successori fuori dominio si risolvono ricorsivamente. **Eseguito: 5000 posizioni, 0 incoerenze.**

### 10.3 Controlli consigliati su Windows con la DLL (per chi può eseguirla)

1. Compilare `egdb_example.cpp` con `#define ITALIAN_RULES` e il percorso giusto: atteso "type 10 found with max pieces 10" e 0 errori (convalida l'intera catena della DLL sui file).
2. Confronto a tappeto: per molte posizioni casuali **senza prese per nessuno dei due lati**, e per ogni fetta da 2 a 10 pezzi, chiamare `handle->lookup(…, EGDB_NORMAL…)` e confrontare con `Database.lookup` del prototipo su Linux. Includere posizioni con materiale pari (per il ribaltamento della 3.3), con pedine nere sulle caselle 1–4 (per `bm0`), indici vicini ai confini di sottofetta 2^31 e di blocco, e posizioni del colore escluso (atteso 0).
3. Per la 3.1: ripetere il punto 2 con `EGDB_ROW_REVERSED`, convertendo le bitboard con l'inversione dei nibble.
4. Per la 3.2: posizioni con un lato senza pezzi o più di 5 pezzi per lato (attesi 1/2 e −2).
5. `handle->verify()` deve restituire 0 (stessa cosa dei CRC del punto 10.2.1).

---

## 11. Domande aperte e ipotesi più rischiose (dalla più rischiosa)

Dopo la validazione sui file da 2 a 8 pezzi (0.1), restano aperti questi punti:

1. **File da 9 e 10 pezzi non verificati**: CRC, decodifica, sintassi (che si presume uguale) e soprattutto **quali fette memorizzano un solo colore** (sezione 6). La DLL restituisce 0 (`UNKNOWN`) per il colore escluso. Si verifica con `checkfiles <cartella> 10`, che elenca anche le fette con un solo colore.
2. **Versione dei file da 9 e 10 pezzi.** I file da 2 a 8 pezzi hanno esattamente i CRC della DLL. Per gli altri lo si verificherà allo stesso modo.
3. **Vettori da 9 e 10 pezzi**: 59, non ancora provati.
4. **`EGDB_ROW_REVERSED`** non provato sui file. Interessa solo chi usa il formato Cake.
5. **Allocazione azzerata** delle sottofette senza riga `BASE` e contenuto di `virtual_to_real` per `vmap` che non sono permutazioni: fino a 8 pezzi non si presentano (ogni sottofetta ha la sua riga; solo 6 `vmap`, tutti permutazioni).
6. **Routine non analizzate in dettaglio**: generazione dell'elenco dei file `0x180010d10` (sostituita dal confronto con la tabella CRC, confermato sui file reali); `init_autoload_subindices` `0x180013060` (solo prestazioni); varianti della funzione indice con `flag ≠ 0` (non riguardano il tipo 10).

Ipotesi della prima versione ora **risolte** sui file reali: sintassi dei `.idx1` (righe con `\r\n`, nessuna riga `#`, nessuno spazio dopo `:`), corrispondenza tra file e DLL, 30 cataloghi, funzione indice (confermata indirettamente da 351 flussi decodificati, 318 vettori e 5000 controlli minimax). Unica correzione: il riempimento dell'ultimo codice (5.2).

---

## 12. Note a margine (non approfondite)

- **Tipo 7, `EGDB_KINGSROW32_ITALIAN_WLD` (versione 1, `.cpr`/`.idx`)** **[visto nel disassemblato in parte; il resto per analogia con egdb_intl — `egdb_wld_runlen.cpp`]**. Il nucleo `0x18000ede0` usa la **stessa** funzione indice (`0x1800021e0`, `flag = 0`) e la stessa normalizzazione; la decodifica è il run-length di egdb_intl.
  - Senza `haspartials`: un byte ≤ 80 contiene 4 valori in base 3, con valore = cifra + 1; un byte > 80 è una run (lunghezza da `skip[(b-81) mod 58]`, valore = `(b-81) div 58`, poi +1).
  - Con `haspartials`: un byte < 36 contiene 2 valori in base 6; un byte ≥ 36 è una run (`skip_inc`). Qui compaiono i valori 4 e 5.
  - Le tabelle `skip` (58 voci, da 5 a 10000) e `skip_inc` (36 voci, da 3 a 500) a `0x180049c60` coincidono con quelle di egdb_intl.
  - I file della v1 italiana sono 78 (tabella CRC a `0x180068d40`, 156 voci, elenco in `analisi/crc_italian_wld_v1.txt`): `db2`…`db7`, tutti i `db8-*` e `db9-*`, e solo `db10-4141`, `db10-4150`, `db10-5050` (il "10 pezzi parziale").
- **Tipo 9, `EGDB_KINGSROW32_WLD_TUN` (inglese v2)**: stesso nucleo e stesse tabelle Tunstall del tipo 10. Cambiano soltanto la conversione della bitboard `NORMAL` (l'inglese passa per la tabella dei nibble; l'italiano no) e la tabella CRC (`0x180069700`, 288 voci).
- **MTC italiano (tipo 8)**: file `.cpr_mtc`/`.idx_mtc` (`db2`…`db7`, `db8-*`, `db9-*`, `db10-*`). Non analizzato.
- **DTW italiano (tipo 12)**: `.cpr_dtw`/`.idx_dtw` fino a 8 pezzi. Non analizzato.

---

## 13. Licenza di egdb_intl

`third_party/egdb_intl` (clonato da `https://github.com/eygilbert/egdb_intl`, solo sorgente) è distribuito sotto **Boost Software License 1.0** (`LICENSE_1_0.txt`; README: "Original work Copyright (C) 2007-2020 Ed Gilbert, Linux port Copyright (C) 2016 Rein Halbersma and Ed Gilbert"). La sottocartella `Re-pair/` ha una licenza propria in stile BSD (Copyright 2011 Shirou Maruyama). Nessuna parte di egdb_intl è stata copiata nel prototipo: il prototipo è una trascrizione del disassemblato.

---

## Appendice A: estratti commentati del disassemblato

Indirizzi VA (image base `0x180000000`). I commenti dopo `;` sono miei. File completo: `analisi/egdb64_ann.asm`.

### A1. `egdb_open` (`0x18000e470`): scelta del tipo e ramo TUN

```
18000e4b2  call 0x18000b830                 ; egdb_identify(dir, &type, &maxpieces)
18000e525  lea eax,[rsi-0x2] ; cmp eax,0xc  ; type 2..14
18000e53a  mov ecx,[rdx+rax*4+0xed1c]       ; tabella di salto: 4,7 -> e546 (.idx/.cpr); 9,10 -> e69c
18000e69c  ...                              ; ramo tipi 9 e 10
18000e72a  lea rcx,"idx1" ; mov [rax+0x5e0],rcx
18000e731  mov QWORD [rax+0x110],7          ; SAME_PIECES_ONE_FILE
18000e751  lea rcx,"cpr1" ; mov [rax+0x5f0],rcx
18000e768  mov [rax+0x10c],r14d             ; pieces richiesti
18000e76f  mov DWORD [rax+0x108],5          ; MAXPIECE per lato
18000e785  call 0x180013570                 ; initdblookup TUN
18000e7a2  ; bitboard_type==NORMAL: type==9 ? 0x180014e90 : 0x180014f50  (handle->lookup)
18000e7c2  ; ROW_REVERSED:          type==9 ? 0x1800129b0 : 0x180014fa0
```

### A2. `egdb_identify` (`0x18000b830`)

```
18000b885  mov r14d,0xc                     ; pezzi da 12 giù a 2
18000b88b  lea rcx,[0x18005aad0]            ; tabella {int tipo; char *nome; int pezzi; uint crc} (24 byte)
18000b89b  cmp [rcx+rsi*8+0x10],r14d        ; solo voci con quel numero di pezzi
18000b8c2  call sprintf("%s%s%s", dir, sep, nome) ; fopen "rb"
18000b8f0  call 0x180003760                 ; CRC-32 del file intero
18000b906  cmp edi,[rcx+rsi*8+0x14]         ; deve coincidere esattamente
18000b92b  cmp ebx,0x54                     ; 84 voci
; voci del tipo 10: db10-5050.idx1 8d0fc3f2, db9-5040.idx1 933b0f16, db8-4040.idx1 68ac1c67, ...
```

### A3. Wrapper `lookup` del tipo 10 con `EGDB_NORMAL` (`0x180014f50`)

```
180014f56  mov ebx,[rdx+0x8]          ; king
180014f5c  mov r10d,[rdx]             ; black
180014f62  mov edx,[rdx+0x4]          ; white
180014f68  and eax(black),~king  -> [rsp+0x20]   ; bm
180014f6b  and r10d(black),king  -> [rsp+0x24]   ; bk
180014f7f  and eax(white),~king  -> [rsp+0x28]   ; wm
180014f74  and edx(white),king   -> [rsp+0x2c]   ; wk
180014f8b  call 0x1800129b0          ; nucleo: nessuna permutazione dei bit
; 0x180014fa0 (ROW_REVERSED): ogni parola passa per la tabella u16 0x1800cad30 (nibble invertiti)
```

### A4. Nucleo `lookup` TUN (`0x1800129b0`)

```
1800129f0  r12d=[pos+0] bm ; r15d=[pos+4] bk ; r14d=[pos+8] wm ; r11d=[pos+0xc] wk ; popcnt -> r9d,r8d,ebp,esi
180012ac0  lea ecx,[r8+r9] ; test ; jne       ; nb==0 ?
180012ace  neg edi ; sbb eax,eax ; add eax,2  ; color!=0 -> 1 (WIN), color==0 -> 2 (LOSS)
180012add  lea edx,[rsi+rbp] ; nw==0 ? -> (edi==1)+1
180012b03  cmp eax,[rbx+0x10c] ; jg -> -2     ; troppi pezzi
180012b15  cmp ecx,[rbx+0x108] ; jg -> -2     ; nb>5 ;  cmp edx,... nw>5
180012b25  cmp edx,ecx ; jg reverse           ; nw>nb
180012b33  jne no_reverse                     ; nw<nb
180012b39  cmp esi,r8d ; jg reverse           ; nwk>nbk
180012b3e  nbm==nwm && nbk==nwk && color==1 -> reverse
180012b60  reverse: x' = rev16[x&0xffff]<<16 | rev16[x>>16]  (tabella 0x1800aad30)
           new bm=rev(wm) [rsp+0x38]; new wm=rev(bm) [0x40]; new bk=rev(wk) [0x3c]; new wk=rev(bk) [0x44]
180012c05  xor edi,1                          ; colore scambiato
180012c27  call 0x1800021e0(pos,nbm,nbk,nwm,nwk,flag=0)   ; index64
180012c3c  edx = (((nbm*6+nbk)*6+nwm)*6+nwk)*2 ; + color -> DBP (16 byte: subdb*, n)
180012c66  subdb==NULL -> ++not_present; altro colore presente ? 0 : -2
180012c8f  imul 0x8000000000000001 ... sar 0x1e   ; subslice = index64 / 2^31
180012cb1  rcx = subslice*72 ; cmp BYTE [subdb],0x7f ; jne -> return singlevalue
180012cd3  shl r14d,0x1f ; add r14d,r8d       ; index = index64 mod 2^31
180012cdd  file->file_cache != 0 -> ramo autoload (ricerca binaria sui sotto-indici)
180012d62  call 0x180005ce0(0, num_idx_blocks, indices, index)  ; blocco k
180012d70  spin-lock [rbx+0x140]; cache_bufferi[first_idx_block+k]==-1 ?
180012e75  cl != 0 -> return -1 ;  altrimenti call 0x180015060 (carica il blocco)
180012e9e  k==0: se single_subidx o first_subidx==63 o subindices[first+1]>index: i=startbyte-64*first, n=0
180012ef5  altrimenti ricerca binaria sui 64 sotto-indici; i=0
180012f22  cat = catalogidx[k] ; r10 = catalog[cat].runlength   (0x18005b2b0 + 16*cat)
180012f40  loop: n += runlength[blk[i++]] finché n <= index
180012f5a  i-1 > 63 -> "db block array index outside block bounds" -> 0
180012f6c  r9 = catalog[cat].value_runs_off[c]
180012f7e  r10d = index - (n - runlength[c])   ; scostamento dentro il codice
180012f84  len = VR[r9+1] | VR[r9+2]<<8        ; VR = 0x18004a3d0
180012fa0  finché len_cumulata <= scostamento: r9 += 3
180012fd1  v = VR[r9] ; return (int8) hdat[0x1c8 + vmap[k]*4 + v]
```

### A5. Funzione indice (`0x1800021e0`, ramo `flag = 0`) e funzioni ausiliarie

```
180002210  call 0x180001f60(bk, bm|wm)         -> [rbp-0x28] bkindex
180002229  call 0x180001f60(wk, bm|bk|wm)      -> [rbp-0x38] wkindex
18000225e  bicoef[32-nwm-nbm][nbk]             -> [rbp-0x20] bkrange
180002278  bicoef[32-nwm-nbk-nbm][nwk]         -> [rbp-0x30] wkrange
1800023de  flag&0x10==0, flag&8==0 -> 0x180002497
1800024aa  r8d = bm & 0xf ; popcnt -> bm0
180002500  loop su bm^bm0: edi += bicoef_shift4[bit][piece]   (0x18006e460 = bicoef[bit-4])
180002540  loop su bm0:    ebx += bicoef[bit][piece]
18000257d  ebx = bicoef[24][nbm-bm0] ; edi = bicoef[4][bm0]
180002591  call 0x180002030(wm, bm)  -> wmindex
1800025a1  men = (wmindex*bmrange + bmindex)*bm0range + man_index_base[nbm][nwm][bm0] (0x18009a130) + bm0index
1800025d3  flag&7==0 -> 18000269c: ((men*bkrange + bkindex)*wkrange + wkindex)

180001f60 (rank_fwd): bsf ; sq0 = bit - popcnt(interf & ((1<<bit)-1)) ; += bicoef[sq0][piece++]
180002030 (rank_rev): bsr ; btc ; sq0 = 31 - popcnt(interf & (0xffffffff<<bit)) - bit ; += bicoef[sq0][piece++]
```

### A6. Costruzione delle tabelle

```
1800019c0  bicoef: per n=0..32, k=1..min(n,7): prodotto/divisione -> [0x18006e4e0 + n*32 + k*4]; [n][0]=1
180001a61  azzera bicoef[0][1..7]
1800020e0  man_index_base: per bm=0..7, wm=0..7, bm0=min(bm,4)..0:
              base[bm][wm][bm0]=acc ; acc += bicoef[28+bm0-bm][wm]*bicoef[24][bm-bm0]*bicoef[4][bm0]
1800035f0  rev16 (0x1800aad30): bit0->0x8000, bit1->0x4000, ... bit15->1
1800017f0  0x1800cad30[x] = nib[x>>12]<<12 | nib[x>>8&15]<<8 | nib[x>>4&15]<<4 | nib[x&15], nib a 0x18004b800
180012890  virtual_to_real (hdat+0x1c8): per ogni permutazione (v0,v1,v2,v3) scrive 4 byte all'indice v0+4v1+16v2+64v3
```

### A7. Sottofette e ricerca binaria

```
1800026d0  size = (bicoef[28-bm][wm]*bicoef[24][bm] + man_index_base[bm][wm][0])
                  * bicoef[32-bm-bk-wm][wk] * bicoef[32-bm-wm][bk]
           size <= S ? 1 : size/S + (resto != 0)          ; S = 0x80000000
180005ce0  find_block(begin,end,arr,target): while end>begin+1: mid=begin+(end-begin)/2;
           arr[mid] > target (senza segno) ? end=mid : begin=mid ; return begin
```

### A8. Lettura di `.idx1` / `.cpr1` (`0x1800141c0`)

```
18001421b  sprintf("%s%s.%s", path, name, "cpr1") ; CreateFileA ; GetFileSize
1800142d0  num_cacheblocks = ceil(size/4096)
18001425e  file assente: pieces > [hdat+0x110] (7) ? "not present", ok : "Cannot open", errore
18001434f  sprintf(..., "idx1") ; fopen(.., "r")
1800143bb  fscanf(" BASE%i,%i,%i,%i,%i,%c:", bm,bk,wm,wk,sub,col)
1800143e9  color = (col != 'b')
180014458  call 0x1800026d0 (num_subslices) ; call 0x1800255d0(n, 0x48)   ; voci da 72 byte
1800144e9  fgetc ; isdigit ; ungetc
180014528  fscanf("%d/%d,%d,%d\n", first_idx_block, startbyte, cat, vmap)
18001455c  [s+0xc]=first_idx_block ; [s]=0x7f ; [s+6]=(short)startbyte ; link prev/next
18001459b  first_subidx = startbyte/64 ; prev->last_subidx = ...
1800145cb  indices[0]=0 ; catalog[0]=(byte)cat ; vmap[0]=(byte)vmap
18001465a  fscanf("%d,%d,%d\n", idx, cat, vmap) in ciclo -> append
18001482e  [s+8] = num_idx_blocks
18001486c  singlevalue: '+'->1, '-'->2, '.'->0, '='->3, altro -> "Bad singlevalue line"
18001499b  ultimo subdb: last_subidx_block = ((filesize-1) % 4096) / 64
```

### A9. Caricamento di un blocco (`0x180015060`)

```
1800150fa  shl rdx,0xc                       ; offset = blocknum * 4096
18001510b  SetFilePointer ; 18001512e mov r8d,0x1000 ; ReadFile
180015161  primo subdb del blocco: se first_idx_block==blocco: m=startbyte, n=0
180015196  altrimenti m=0, n=indices[blocco-first_idx_block]
1800151c4  runlength = catalog[catalogidx[...]] (0x18005b2b0)
1800151d2  ogni 64 byte salva n come sotto-indice ; n += runlength[data[m]]
```

### A10. CRC e `verify`

```
180003760  crc=0xffffffff ; per ogni byte: crc = T[(crc^b)&0xff] ^ (crc>>8) ; ritorna ~crc
           (T a 0x180049f60: 0x00000000, 0x77073096, 0xee0e612c, ... = CRC-32 IEEE, come zlib)
180014dd1  cmp [hdat],9 ; tipo 9 -> tabella 0x180069700 (0x120 voci) ; tipo 10 -> 0x18006a900 (0xc0 voci)
```

## Appendice B: cosa serve per completare il lavoro

I file da 2 a 8 pezzi sono validati (0.1). Per 9 e 10 pezzi:

1. scaricare ed estrarre i pacchetti nello stesso modo (`analisi/mega_dl.py`, poi `innoextract`);
2. eseguire `checkfiles <cartella> 10` (CRC, decodifica completa, fette con un solo colore);
3. eseguire `vectors <cartella> egdb_example.cpp 10`;
4. se possibile, confrontare a tappeto con la DLL su Windows (10.3.2).
