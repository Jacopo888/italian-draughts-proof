> English translation of docs/FORMATO_EGDB.md as of commit c3577c1. The Italian original is the authoritative text.

# Format of the Kingsrow Italian WLD database (version 2, `.cpr1` / `.idx1` files)

Reconstruction by **static analysis only** of `egdb64.dll` (Kingsrow Italian 1.19e installer, 64 bit). The aim is to let another person write an independent Linux reader from scratch.

No Windows executable was started: not the installer, not the DLL, not Wine or an emulator. Only `innoextract`, `objdump` and Python scripts that read the PE file as data were used.

**Update (12/11/2026).** Later the real **2 to 8 piece** database was downloaded. The prototype was verified on these files (section 0.1): everything concerning 2–8 pieces is now **confirmed on the real files**. The 9 and 10 piece files are not yet available. What concerns only them, in particular which slices have a single colour, remains to be verified.

## 0. How to read this document

Every statement carries one of three labels:

| Label | Meaning |
|---|---|
| **[seen in the disassembly — Ax]** | Read in the machine code of the DLL. `Ax` refers to the annotated excerpt in Appendix A, which gives the addresses (VA, image base `0x180000000`; RVA = VA − `0x180000000`). |
| **[by analogy with egdb_intl — file/function]** | Deduced from the public source of Ed Gilbert's reader for international draughts (`third_party/egdb_intl`, commit `eacf107`, 31/05/2024), without a complete match in the DLL. |
| **[hypothesis]** | Unverified conjecture. |
| **[confirmed on the real files]** | Verified on the real files of the 2 to 8 piece database with `analisi/kr_egdb_proto.py` (section 0.1). When it accompanies another label, the latter says where the statement comes from. |

**Important finding about the type name.** In the DLL the Italian `.cpr1`/`.idx1` files belong to type **10**. In the enum of `egdb.h`, 10 is `EGDB_KINGSROW32_ITALIAN_WLD_TUN`; type 7 (`EGDB_KINGSROW32_ITALIAN_WLD`) instead uses the `.cpr`/`.idx` files, that is "version 1" (9 pieces plus a partial 10 pieces). The database "Italian 10-piece wld version 2 (.cpr1, .idx1)" described by `Readme.pdf` is therefore type 10, compressed with a **Tunstall** code and not with the classic run-length **[seen in the disassembly — A1, A2]**. This document describes type 10. Type 7 appears only briefly (section 12).

The format of type 10 matches `egdb/egdb_wld_tunstall_v2.cpp` of egdb_intl almost line by line. What changes is the geometry (32 squares, rows of 4), some constants and the decompression tables. These tables are **not** in the database files: they are compiled into the DLL and have been extracted (section 5.4).

### 0.1 Validation on the real files (2–8 pieces)

**Origin.** Public Mega folder "Kingsrow Italian 2 through 8 pieces WLD db v2" (`https://mega.nz/#F!XVAm0IbL!MShp2awKhs4bcjtfhw0hzw`). It contains 3 files: `Kingsrow_Ital_8pc_WLD_Setup.exe` (308 631 bytes), `…-1.bin` (2 099 691 264 bytes) and `…-2.bin` (1 734 008 670 bytes); 3 834 008 565 bytes in total (3.57 GiB).

Downloaded with `analisi/mega_dl.py` (public-folder protocol, Python standard library only plus `openssl` for AES) at a steady ~0.9 MiB/s, with no errors and no quota limits.

**Extraction.** `innoextract 1.9` ("KingsRow Italian WLD 8-piece database", setup data 5.5.6) into the folder `third_party/kingsrow_italian/db_2_8/dati/app/`: exit code 0, no warnings or errors on the internal checksums. Result: 90 files, **4 980 079 304 bytes** (4.64 GiB), listed in 0.2. The installer was never run and its parts were deleted after the validation.

**Results** (logs in `db_2_8/checkfiles.log` and `db_2_8/coerenza.log`):

| Check | Outcome |
|---|---|
| CRC-32 of every file against the DLL table (`0x18006a900`) | **90/90 equal** |
| `BASE` lines | 407: 351 compressed sub-databases, 56 single-valued (34 `+`, 22 `-`; no `=` or `.`) |
| Expected 2–8 piece slices | 159/159 present; none missing or unexpected; every `db8-xxxx` contains only its slice, every `db<N>` only N-piece slices |
| Full decoding of every stream (sum of the runs against `indices[]` and subslice size from the index function) | **351/351 correct**; positions covered 322 393 146 161 |
| Vectors of `egdb_example.cpp` with at most 8 pieces | **318 tried, 0 errors** |
| Minimax coherence with the project rules (`ref/rules.py`), 2–4 pieces | **5000 positions in the domain checked, 0 inconsistencies, 0 unresolved** |
| Catalogues used | all 30 (0–29), none ≥ 30 |
| `vmap` used | only 27, 30, 39, 45, 54, 57; all permutations with v3 = 0, so virtual values 0–2 go to WIN/LOSS/DRAW and UNKNOWN does not appear in the data |
| Non-symmetric slices with a single colour (≤ 8 pieces) | **none**: for 2–8 pieces both colours are stored, except in the symmetric slices, where there is only Black to move as foreseen in 3.3 |

**Correction with respect to the first version.** In 325 of the 351 sub-databases the **last** code covers positions beyond the end of the subslice: it is padding, up to 7 668 positions. The first version of the check (10.2) required the final sum to be exactly the subslice size, and was therefore wrong. The runs must instead reach exactly `indices[k+1]` at the end of every **intermediate** block, and here the check succeeded on all blocks, with no unused trailing bytes. The DLL never reads beyond the last valid index, so the padding changes nothing for the lookup.

No other statement of the document was refuted.

**Real syntax of the `.idx1` files**: lines terminated by `\r\n`; no `#` lines; data immediately after `:`, as assumed. First lines of `db2.idx1`:

```
BASE0,1,0,1,0,b:0/0,13,39
BASE0,1,1,0,0,b:0/160,24,45
BASE0,1,1,0,0,w:0/235,28,27
BASE1,0,1,0,0,b:0/323,22,39
```

### 0.2 Real 2 to 8 piece files (sizes in bytes)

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

Total 4 980 079 304 bytes. File dates: 26–30/03/2016. The list is also in `third_party/kingsrow_italian/db_2_8/file_reali.txt`.

**Still to be validated (9 and 10 pieces):** CRC and decoding of the 51 `db9-*`/`db10-*` files, which slices have a single colour (section 6), subslices with indices above 2^31 (at 8 pieces the slices with several subslices are few but they already exist, and they are correct: for example `db8-1313` subslice 2, all 318 vectors passed; up to 7 pieces every slice has a single subslice, table 2.3), and the 59 vectors of 9 and 10 pieces.

---

## 1. Contents of the installer

`third_party/kingsrow_italian/KingsrowItalianSetup64.1.19e.exe` (13 862 365 bytes, SHA-256 `08e860d2…c37c480`). It is an Inno Setup 6.1.0 unicode ("Kingsrow Italian x64 version 1.19e"), extracted with `innoextract 1.9` into `third_party/kingsrow_italian/estratto/`:

| File | Bytes | SHA-256 (prefix) | Role |
|---|---|---|---|
| `app/egdb64.dll` | 465 408 | `eb3dadda930cd421…` | database reader (object of the analysis) |
| `app/engines/kr_italian64.dll` | 1 257 472 | `91fbbd16ce36c299…` | engine; imports `egdb_open`, `egdb_identify`, `egdb_version` from `egdb64.dll`; default db folder `C:\kr_ital_wld` |
| `app/engines/kr_italian.odb` | 24 286 804 | `e8f890b29973dd72…` | opening book |
| `app/engines/weights_ital_v2.bin` | 9 375 020 | `a66913db173b53cb…` | evaluation weights |
| `app/engines/weights_nk_ital_v2.bin` | 12 754 604 | `f23deeb1e11cb5e0…` | evaluation weights |
| `app/engines/KingsrowItalianHelp.htm` | 14 439 | `8331f504c60cf39f…` | help (no technical data on the format) |

**`egdb64.dll`**: PE32+ x86-64, MSVC 14.51 linker, link date in the header **23/09/2026**. The engine instead carries the date 22/11/2021: the DLL was recompiled after the engine. PDB path `D:\Projects\kingsrow-autoeval\egdb64.pdb`. The resources contain only the manifest: no VERSIONINFO.

Exports:

| Ordinal | Name | RVA |
|---|---|---|
| 1 | `egdb_identify` | `0xb830` |
| 2 | `egdb_open` | `0xe470` |
| 3 | `egdb_version` (`unsigned int` variable) | `0x5aac0`, value **3** |

**[seen in the disassembly — A1]** The DLL recognises types 2 to 14. Besides the enum of `egdb.h` (0–12) there are 13 (files `.base2`/`.bidx2`/`.cpr2`, English up to 12 pieces) and 14 (`.bidx_mtc`/`.base_mtc`).

---

## 2. File names and assignment of positions to files

> **Status: [confirmed on the real files] for 2–8 pieces.** The names, the 90 CRCs, the membership of every slice in its file (2.2, earlier a hypothesis) and the requirement to have `db2`…`db7` are confirmed. For 9 and 10 pieces, names and CRCs remain as seen in the disassembly.

### 2.1 Names

**[seen in the disassembly — A1, A8]** For type 10 `egdb_open` sets the extensions `"idx1"` (field `hdat+0x5e0`) and `"cpr1"` (`hdat+0x5f0`). The full name is built with `"%s%s.%s"`: folder, prefix, extension.

**[seen in the disassembly — A1, A8; names confirmed by the CRC table, 2.3]** The prefix is:

- `db<N>` for N = 2…7 pieces: all slices with N pieces are in a single file. The threshold is `hdat+0x110 = 7`.
- `db<N>-<bm><bk><wm><wk>` for N = 8, 9, 10: one file per slice. The four digits are black men, black kings, white men and white kings, in normalised form (section 3.3): Black has at least as many pieces as White and, if equal, `bk ≥ wk`.

The file is required only if `N ≤ pieces` (argument of `egdb_open`). If a `.cpr1` with N ≤ 7 is missing, `egdb_open` fails ("Cannot open"). If N ≥ 8, it writes "not present" and continues **[seen in the disassembly — A8]**.

### 2.2 How the driver chooses the file

The file name is not computed from the position. At opening the driver reads all the `.idx1` files. Every `BASE` line declares a (sub)slice `(bm, bk, wm, wk, subslice, colour)` and binds it to the file being read. During `lookup` the position, after normalisation, gives the key `(bm, bk, wm, wk, colour)` and the subslice number. The sub-database found contains the pointer to the file **[seen in the disassembly — A4, A8]**.

In practice, with the names of 2.1, a normalised slice with N ≤ 7 pieces is in `db<N>`, one with N ≥ 8 is in `db<N>-<bm><bk><wm><wk>` **[confirmed on the real files]** for 2–8 pieces: every `db<N>` contains only N-piece slices and every `db8-xxxx` only its slice (0.1); `egdb_raw` rechecks this at every opening. For 9 and 10 pieces the rule remains to be verified on the files.

### 2.3 Complete list of expected files (from the DLL CRC table)

**[seen in the disassembly — A10]** The `verify` function of type 10 (`0x180014d60`) uses the table `{const char *nome; uint32 crc}` at VA `0x18006a900`, with `0xc0` = 192 entries: 96 `.cpr1` files and 96 `.idx1`. The names match exactly those produced by the rule of 2.1 (automatic check: `analisi/fette_e_file.py`).

Complete list with the CRCs: `third_party/kingsrow_italian/analisi/crc_italian_wld_tun.txt`. Summary:

| Pieces | Files | Slices (per colour) | Positions per colour (computed, 3.x/4.x) | Subslices of 2^31 |
|---|---|---|---|---|
| 2 | `db2` | 3 | 2 620 | 3 |
| 3 | `db3` | 6 | 98 016 | 6 |
| 4 | `db4` | 14 | 3 605 970 | 14 |
| 5 | `db5` | 22 | 69 725 404 | 22 |
| 6 | `db6` | 37 | 1 336 069 102 | 37 |
| 7 | `db7` | 38 | 15 230 104 860 | 38 |
| 8 | 39 files `db8-xxxx` (4v4: 15; 5v3: 24) | 39 | 159 988 100 436 | 97 |
| 9 | 30 files `db9-xxxx` (5v4) | 30 | 998 874 699 888 | 479 |
| 10 | 21 files `db10-xxxx` (5v5, bk ≥ wk) | 21 | 5 356 197 564 816 | 2 504 |

The "positions" and "subslices" columns do **not** come from the DLL: I computed them with the transcribed index function (section 4). The DLL contains no file sizes and no block counts. List per slice: `analisi/fette_e_file.tsv`.

Examples of CRCs (standard CRC-32, like `zlib.crc32`, of the whole file, see A10):

| File | CRC | | File | CRC |
|---|---|---|---|---|
| `db2.cpr1` | `a42afaae` | | `db2.idx1` | `fc15d0f9` |
| `db7.cpr1` | `43ac2a43` | | `db7.idx1` | `1c9d057b` |
| `db8-4040.cpr1` | `b44657b0` | | `db8-4040.idx1` | `68ac1c67` |
| `db9-5040.cpr1` | `26510af7` | | `db9-5040.idx1` | `933b0f16` |
| `db10-5050.cpr1` | `4d21a767` | | `db10-5050.idx1` | `8d0fc3f2` |

**[seen in the disassembly — A2]** `egdb_identify` (used by `egdb_open` to choose the type) opens, from 12 pieces down to 2, the files of the table at `0x18005aad0` (84 entries `{tipo, nome, pezzi, crc}`, list in `analisi/identify_table.txt`). It recognises type 10 if a file has **exactly** the expected CRC: `db10-5050.idx1` = `8d0fc3f2` (→ 10 pieces), `db9-5040.idx1` = `933b0f16`, `db8-4040.idx1` = `68ac1c67`, `db7.idx1` = `1c9d057b`, … down to `db2.idx1` = `fc15d0f9`. A set of files with a different CRC is not recognised as type 10.

---

## 3. Position conventions

> **Status: [confirmed on the real files].** Square → bit mapping, colours, preliminary checks and normalisation with 180° rotation: confirmed by the 318 vectors up to 8 pieces (0 errors) and by the minimax check on 5000 positions (0 inconsistencies), which also goes through reversed positions and through slices missing one side. The `EGDB_ROW_REVERSED` format was not tried.

### 3.1 Input bitboard and square → bit mapping

`lookup(handle, EGDB_BITBOARD *pos, int color, int cl)`. Colours: `EGDB_BLACK = 0`, `EGDB_WHITE = 1` (`egdb.h`).

With `EGDB_NORMAL` the position is `{uint32 black; uint32 white; uint32 king}`. The note of `egdb.h` for Italian ("rows reversed: bit 0 = square 4, bit 1 = square 3, …") works out as follows:

```
casella s (1..32, numerazione FID = numerazione Kingsrow, docs/REGOLE.md 2.1 e 7.2)
r = (s-1) div 4, c = (s-1) mod 4
bit(s) = 4*r + (3 - c)          inversa: s = 4*(b div 4) + (3 - b mod 4) + 1
```

- **[seen in the disassembly — A3]** For type 10 with `EGDB_NORMAL` the wrapper `0x180014f50` only splits the structure into `{bm = black & ~king, bk = black & king, wm = white & ~king, wk = white & king}` and calls the core `0x1800129b0`: the `NORMAL` bit order **is** the internal one. With `EGDB_ROW_REVERSED` (`0x180014fa0`) every word first goes through the table `0x1800cad30`, which reverses the 4 bits of every nibble (nibble table `[0,8,4,12,2,10,6,14,1,9,5,13,3,11,7,15]` at `0x18004b800`, built in `0x1800017f0`). In Cake format, therefore, bit 0 is square 1.
- **Verified on the data**: for the 377 Italian vectors of `egdb_example.cpp` (section 10), the bitboards rebuilt from the FEN with the formula above **all** match the bitboards written by Gilbert in the file.
- Colours: in Gilbert's FENs `B:` means "Black to move" and the `B` list contains the black pieces, which are on `black` and start from squares 1–12. It is the same convention as the project (`docs/INTERFACCIA_CLI.md`). Hence `EGDB_BLACK` = the project's Black and `EGDB_WHITE` = White **[seen in the data of egdb_example.cpp]**.
- Internal geometry: black men are never on bits 28–31 (squares 29–32, Black's promotion) and white men never on bits 0–3 (squares 1–4). This is what the index function presupposes (section 4) **[seen in the disassembly — A5]**.

### 3.2 Preliminary checks of the core

**[seen in the disassembly — A4]** With `nbm, nbk, nwm, nwk` = bit counts, `nb = nbm + nbk`, `nw = nwm + nwk`:

1. `nb == 0` → `LOSS` (2) if `color == BLACK`, otherwise `WIN` (1).
2. `nw == 0` → `LOSS` if `color == WHITE`, otherwise `WIN`.
3. `nb + nw > pieces` (argument of `egdb_open`, `hdat+0x10c`), `nb > 5` or `nw > 5` → `EGDB_SUBDB_UNAVAILABLE` (−2).

The driver does **not** check that the pieces are in legal positions (overlaps, men on the promotion row) or that there are captures.

### 3.3 Normalisation (colour swap)

**[seen in the disassembly — A4]** The position is reversed if:

```
needs_reversal = (nw > nb)
              or (nw == nb and nwk > nbk)
              or (nw == nb and nbm == nwm and nbk == nwk and color == WHITE)
```

The reversal is a **180° rotation** with colour swap. `rev32(x)` = full reversal of the 32 bits (bit i → bit 31−i), obtained with the 16-bit table at `0x1800aad30` (`0x1800035f0`): `rev32(x) = rev16[x & 0xffff] << 16 | rev16[x >> 16]`.

```
nuovo bm = rev32(wm);  nuovo bk = rev32(wk);  nuovo wm = rev32(bm);  nuovo wk = rev32(bk)
scambia (nbm, nwm) e (nbk, nwk);  color ^= 1
```

No other symmetries are used (for example the left-right mirror). The Italian board has none that are useful, because the bottom-right square is always dark.

After normalisation Black has more pieces than White, or as many but with `nbk ≥ nwk`. In perfectly symmetric slices (`nbm == nwm`, `nbk == nwk`) it is always Black to move.

---

## 4. Index function

> **Status: [confirmed on the real files] up to 8 pieces.** For all 351 compressed sub-databases the full decoding covers exactly the size computed with 4.3/4.4 (except for the final padding, see 0.1). The positions of the vectors and of the minimax check give the right values. Slices with more than one subslice (indices ≥ 2^31) appear from 8 pieces on (up to 7 pieces every slice has a single subslice: table 2.3, 38 subslices for 38 slices of 7 pieces) and at 8 pieces they are correct.

**[seen in the disassembly — A5, A6]** Function `0x1800021e0(pos4, nbm, nbk, nwm, nwk, flag)`, called by the type 10 core with `flag = 0`. Other values of `flag` select variants, for example a different order of the three components, used by other types and not described here. With `flag = 0` it matches `position_to_index_slice` of egdb_intl (`builddb/indexing.cpp`), with `MAXSQUARE = 32`, `ROWSIZE = 4`, `ROW0 = bit 0–3` and without "ghost" squares.

### 4.1 Tables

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

Index 0 of the "men" part therefore corresponds to the **maximum** number of black men on the first row (bm0 = min(bm,4)).

### 4.2 Auxiliary functions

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

### 4.3 Slice index

The bitboards are the internal ones, already normalised: `bm, bk, wm, wk`.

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

Men are never on the promotion row. Black has 24 "normal" squares (bits 4–27) plus the 4 of its first row (bits 0–3), treated separately. White has 28 possible squares (bits 4–31) minus those occupied by black men. Kings are counted on the remaining free squares.

Slice size (`0x1800026d0`):

```
size(nbm,nbk,nwm,nwk) = (man_index_base[nbm][nwm][0] + C(24,nbm) * C(28-nbm, nwm))
                        * C(32-nbm-nwm, nbk) * C(32-nbm-nwm-nbk, nwk)
```

**Check performed** (`analisi/kr_egdb_proto.py selftest`): on 8 slices (1010, 2010, 1110, 1111, 3020, 0201, 5000, 2011) the index of all geometrically possible positions is a **bijection** onto `[0, size)`. This proves the consistency of the transcription, not its equality with the DLL. That equality comes from reading the code (A5).

### 4.4 Subslices

**[seen in the disassembly — A4, A7]**

```
num_subslices = 1 se size <= 2^31, altrimenti ceil(size / 2^31)
sottofetta = index64 div 2^31;  index = index64 mod 2^31   (uint32)
```

Every subslice is a separate sub-database in the `.idx1` (field `sottofetta` of the `BASE` line).

---

## 5. File format

> **Status: [confirmed on the real files] for 2–8 pieces**, with a correction in 5.2 (last code of a sub-database, see 0.1). The real syntax of the `.idx1` files matches 5.1 (lines with `\r\n`, no `#` lines). The 30 catalogues extracted from the DLL decode the real data correctly.

### 5.1 `.idx1`: ASCII text

**[seen in the disassembly — A8]** The file is opened with `fopen(nome, "r")` and read as follows:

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

Meaning of the fields, from their use in `lookup` and in block loading **[seen in the disassembly — A4, A9]**:

- `first_idx_block`: number of the 4096-byte block of the `.cpr1` where the subslice data begin. Unlike version 1, there is no `IDX_BLOCK_MULT` factor.
- `startbyte`: position (0…4095) of the first data byte within that block. Stored as `short`.
- `indices[k]`: first index (relative to the subslice) encoded in block `first_idx_block + k`; `indices[0] = 0`. From block k ≥ 1 the data start at byte 0.
- `catalog[k]`: which of the 30 decompression tables to use for block k (section 5.4).
- `vmap[k]`: permutation from virtual values to real values for block k (section 5.5).

Synthetic example of valid lines (format deduced from the parser, **not** copied from a real file):

```
BASE5,0,4,0,0,b:1234/517,7,39
88123456,7,39
176000017,12,57
BASE5,0,4,0,0,w:=
```

Slice 5040 has size 998 568 024 < 2^31 (4.3), hence a single subslice (4.4): the `sottofetta` field is 0 for both colours, and the indices of the continuation lines are below the size. (An earlier version of the example used subslices 3 and 4 of this slice, which do not exist.)

### 5.2 `.cpr1`: binary, 4096-byte blocks

**[seen in the disassembly — A8, A9]**

- The file has no header. It is a sequence of 4096-byte blocks. Blocks in the file = `ceil(dimensione / 4096)`; the last one may be short and is read anyway.
- Block `n` is read from `n * 4096` (`SetFilePointer(n << 12)` and `ReadFile(0x1000)`).
- **[confirmed on the real files; correction]** Every intermediate block of a sub-database ends exactly on `indices[k+1]`, with no unused bytes. The **last** code of a sub-database can instead represent more positions than remain in the subslice: it is padding (325 cases out of 351, up to 7 668 positions) and is never read.
- The sub-databases of the same file are contiguous, in the order of the `BASE` lines that have data, and can share a block: one sub-database ends in the middle of a block and the next begins at `startbyte`. The last block of the file belongs to the last sub-database (`last_subidx_block = ((filesize-1) mod 4096) / 64`).
- Every byte is a **Tunstall code**. It represents `RUNLENGTH[cat][byte]` consecutive positions (from 1 to 15 871), with values given by the run list `VALUE_RUNS` starting from `VALUE_RUNS_OFF[cat][byte]`.

To speed up the lookup, the DLL divides every block into 64 sub-blocks of 64 bytes and computes their sub-indices in memory at load time. These are **not** written in the files and the result is equivalent to a linear scan from the start of the block **[seen in the disassembly — A4, A9]**. There is one constraint: if the code sought fell beyond byte 63 of the sub-block where the scan starts, the DLL would write "db block array index outside block bounds" and return 0. With correct files it should not happen.

### 5.3 Looking up the value within a sub-database

**[seen in the disassembly — A4, A7]**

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

### 5.4 Decompression tables (inside the DLL)

**[seen in the disassembly — A4; extracted with `analisi/extract_tun_tables.py`]**

- Catalogue at VA `0x18005b2b0`: 30 entries `{uint16 *runlength; uint16 *value_runs_off}`, each with 256 elements. Entry 31 is no longer a pair of pointers: the catalogue has 30 entries.
- `VALUE_RUNS`: bytes at VA `0x18004a3d0` (`.rdata`), triples `(valore_virtuale, lunghezza_lo, lunghezza_hi)`; 5 041 bytes are used.
- **Consistency check passed**: for all 30 × 256 codes the sum of the lengths of the run list is exactly `RUNLENGTH[cat][c]`. The virtual values used are only 0, 1, 2.
- The extracted tables are in `analisi/kr_tun_tables.py` (`RUNLENGTH[30][256]`, `VALUE_RUNS_OFF[30][256]`, `VALUE_RUNS`). A Linux reader must **include** them: they are not in the database files. Catalogue 0 begins with the same lengths (93, 94, 95, …) as catalogue 0 of `tunstall_decompress_v2.txt` of egdb_intl, but the tables were not compared in full.

### 5.5 Values: virtual → real

**[seen in the disassembly — A4, A6]** `virtual_to_real` is a 256 × 4 byte table inside the driver structure (`hdat+0x1c8`), built by `0x180012890`. For every permutation `(v0, v1, v2, v3)` of `{0,1,2,3}`:

```
virtual_to_real[v0 + 4*v1 + 16*v2 + 64*v3] = {v0, v1, v2, v3}
```

and hence `valore = (vmap >> (2*virtuale)) & 3`, if `vmap` encodes a permutation. For a `vmap` that does not, the content depends on uninitialised memory **[hypothesis: with valid files it does not happen]**.

Real values: 0 = `EGDB_UNKNOWN`, 1 = `EGDB_WIN`, 2 = `EGDB_LOSS`, 3 = `EGDB_DRAW`. With valid `vmap`s the type 10 path **cannot return** `EGDB_DRAW_OR_LOSS` (4) or `EGDB_WIN_OR_DRAW` (5): single values range from 0 to 3 and the permutations contain only 0–3. Those exist only in version 1 with `haspartials` (section 12). "Unknown" is representable: as real value 0 inside the data, or as a single-valued sub-database `.`.

---

## 6. Excluded side to move

> **Status:** for 2–8 pieces it is [confirmed on the real files] that **no** non-symmetric slice has a single colour, so the "excluded colour" case does not arise up to 8 pieces. For 9 and 10 pieces everything remains to be verified.

**[seen in the disassembly — A4]** After normalisation the driver looks up the key `(bm, bk, wm, wk, color)`:

- if for that colour there is no `BASE` line but there is at least one for the other colour, `lookup` returns **`EGDB_UNKNOWN` (0)**;
- if there are no `BASE` lines for either colour, it returns **`EGDB_SUBDB_UNAVAILABLE` (−2)**.

The driver knows which colour is stored **only** from the presence of `BASE …,b:` or `BASE …,w:` lines in the `.idx1` files; the DLL has no list of its own.

Edge case: if `BASE` lines exist for a key but the line of one of its subslices is missing, that subslice stays zeroed (allocated with calloc) and returns 0 (`UNKNOWN`) **[seen in the disassembly for the logic; that the allocator `0x1800255d0` is calloc is a very likely hypothesis, by analogy with egdb_intl]**.

**[hypothesis]** Which 9 and 10 piece subsets have a single colour cannot be known without the `.idx1` files. The vectors of `egdb_example.cpp` give only a hint: for 10 pieces normalised White to move appears only in `db10-0514`, `db10-1423` and `db10-4150`, and for 9 pieces in `db9-2304`, `3204`, `3213`, `4104`, `4113`, `5004`, `5013`, `5022`, `5040`. All the others appear only with Black to move.

---

## 7. Cache and "autoload" (only insofar as it affects reading)

**[seen in the disassembly — A4, A9; details of the ratios by analogy with egdb_intl — `initdblookup`]**

- Read unit: the 4096-byte block. The LRU cache holds whole blocks, indexed by block number in the file.
- "Autoload": files with at most 5 pieces (`MIN_AUTOLOAD_PIECES = 5`, check `cmp [file+1],5`), plus others while there is memory, are read entirely into RAM at opening and then closed. Decoding is identical to that from a block.
- During opening the driver preloads blocks into the cache: it does not change the values.
- `cl != 0` (conditional lookup): if the block is not in the cache, `lookup` returns `EGDB_NOT_IN_CACHE` (−1) without reading the disk.

An independent reader can ignore all this and read the needed block at every query.

---

## 8. Complete `lookup` in pseudocode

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

`analisi/kr_egdb_proto.py` (method `Database.lookup4`) implements exactly this; **validated on the 2 to 8 piece files** (0.1).

---

## 9. Evidence: where to find it

Every section refers to the excerpts of Appendix A. Tools and working files (all in `third_party/kingsrow_italian/analisi/`):

| File | Content |
|---|---|
| `egdb64.asm`, `egdb64_ann.asm` | full disassembly (objdump, Intel syntax); the `_ann` version has comments with the pointed-to strings and the function starts from `.pdata` |
| `tun_init.asm`, `tun_parseidx.asm`, `runlen_lookup.asm` | excerpts of the main functions |
| `pe.py`, `annotate.py`, `crc_tables.py`, `extract_tun_tables.py` | PE file readers (data only) |
| `strings_egdb64.txt`, `identify_table.txt`, `crc_tables.txt`, `crc_italian_wld_tun.txt`, `crc_italian_wld_v1.txt` | extracted strings and tables |
| `kr_tun_tables.py` | extracted Tunstall tables |
| `kr_egdb_proto.py` | prototype (index, `.idx1` parser, decompressor, self-test, file check), **validated on the real 2 to 8 piece files** (0.1) and compared with `egdb_raw/` by the differential test |
| `vettori_italiani.py` / `.tsv`, `fette_e_file.py` / `.tsv` | converted test vectors; list of slices and files |
| `Readme_egdb.txt` | text extracted from `Readme.pdf` |

---

## 10. Test vectors and checks

### 10.1 Italian vectors

`third_party/egdb_library/estratto/egdb_example/egdb_example.cpp` contains, under `#ifdef ITALIAN_RULES` (lines 455–833), **377 Italian positions** with known value: from 2 to 10 pieces (2: 6, 3: 12, 4: 28, 5: 44, 6: 74, 7: 76, 8: 78, 9: 31, 10: 28). Values: 175 WIN, 129 LOSS, 73 DRAW; no UNKNOWN.

The program opens the folder `c:/db_italian/wld_v2` with `EGDB_NORMAL` and expects 0 errors, so the vectors refer to the v2 database. The complete list, with the project's canonical FEN, normalised slice, expected file, subslice and index computed by the prototype, is in `analisi/vettori_italiani.tsv`.

Sample (FEN in the canonical form of `docs/INTERFACCIA_CLI.md`; value from the point of view of the side to move; "slice" = `bm,bk,wm,wk,tratto` after normalisation; subslice and index computed with the transcription of 4.3–4.4: **confirmed on the real files** for the rows up to 8 pieces, because the 318 vectors up to 8 pieces give the expected value (0.1); for the 9 and 10 piece rows they remain to be tried on the files):

| # | Canonical FEN | Value | Slice | File | Subsl. | Index |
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

Note on the conversion: Gilbert's FENs already use the project's numbering and colours. Only the order of the pieces in the lists changes: the canonical form sorts them by square, `K` included (e.g. `B:WK3,K2,K1,24:…` → `B:WK1,K2,K3,24:…`). The original FENs are in the `fen_originale` column of the `.tsv`.

No other file of the package (`egdb.h`, `Readme.pdf`, `.lib`, VS project) contains vectors.

### 10.2 Recommended checks with the real files (Linux, without DLL)

1. **Sections 1–2**: `python3 -I kr_egdb_proto.py checkfiles <cartella> [max_pezzi]` computes the CRC-32 of every file and compares it with the DLL table. If all CRCs match, the files are the ones this DLL expects. **Run on the 2–8 piece files: 90/90 equal.**
2. **Section 5** (the same command): for every sub-database it decodes the entire stream and checks that `catalog < 30`, that every `vmap` is a permutation, that the sum of the runs at the start of every block k equals `indices[k]` and that at the end it covers at least the subslice size computed with section 4 (the last code may go beyond: it is padding, see 0.1). **Run on the 2–8 piece files: passed.** It is a strong cross-check of 4 (sizes), 5.1–5.4 and of the boundary between sub-databases, which does not require Windows.
3. **Section 2.2**: the file of every `BASE` line must be `db<N>` (N ≤ 7) or `db<N>-<bm><bk><wm><wk>`; every `sub` must be < `num_subslices`.
4. **Section 6**: list, for every 9 and 10 piece slice, the colours present.
5. **Sections 3, 4, 5.3, 8**: `python3 -I kr_egdb_proto.py vectors <cartella> egdb_example.cpp [max_pezzi]` must give 0 errors on the 377 vectors. **Run up to 8 pieces: 318 vectors, 0 errors.**
6. **Coherence with the rules**: `python3 -I -B coerenza.py <cartella> <n> [seme]` (uses `ref/` read-only). On random 2 to 4 piece positions with no captures for either side, the database value must be the minimax of the successors; successors outside the domain are resolved recursively. **Run: 5000 positions, 0 inconsistencies.**

### 10.3 Recommended checks on Windows with the DLL (for whoever can run it)

1. Compile `egdb_example.cpp` with `#define ITALIAN_RULES` and the right path: expected "type 10 found with max pieces 10" and 0 errors (validates the whole DLL chain on the files).
2. Blanket comparison: for many random positions **with no captures for either side**, and for every slice from 2 to 10 pieces, call `handle->lookup(…, EGDB_NORMAL…)` and compare with `Database.lookup` of the prototype on Linux. Include positions with equal material (for the reversal of 3.3), with black men on squares 1–4 (for `bm0`), indices near the 2^31 subslice and block boundaries, and positions of the excluded colour (expected 0).
3. For 3.1: repeat point 2 with `EGDB_ROW_REVERSED`, converting the bitboards with the nibble reversal.
4. For 3.2: positions with one side without pieces or more than 5 pieces per side (expected 1/2 and −2).
5. `handle->verify()` must return 0 (same thing as the CRCs of point 10.2.1).

---

## 11. Open questions and riskiest hypotheses (riskiest first)

After the validation on the 2 to 8 piece files (0.1), these points remain open:

1. **9 and 10 piece files not verified**: CRC, decoding, syntax (presumed the same) and above all **which slices store a single colour** (section 6). The DLL returns 0 (`UNKNOWN`) for the excluded colour. It is verified with `checkfiles <cartella> 10`, which also lists the slices with a single colour.
2. **Version of the 9 and 10 piece files.** The 2 to 8 piece files have exactly the CRCs of the DLL. For the others it will be verified in the same way.
3. **9 and 10 piece vectors**: 59, not yet tried.
4. **`EGDB_ROW_REVERSED`** not tried on the files. It matters only to those who use the Cake format.
5. **Zeroed allocation** of subslices without a `BASE` line and content of `virtual_to_real` for `vmap`s that are not permutations: up to 8 pieces they do not arise (every subslice has its line; only 6 `vmap`s, all permutations).
6. **Routines not analysed in detail**: generation of the file list `0x180010d10` (replaced by the comparison with the CRC table, confirmed on the real files); `init_autoload_subindices` `0x180013060` (performance only); variants of the index function with `flag ≠ 0` (they do not concern type 10).

Hypotheses of the first version now **resolved** on the real files: syntax of the `.idx1` files (lines with `\r\n`, no `#` lines, no space after `:`), correspondence between files and DLL, 30 catalogues, index function (confirmed indirectly by 351 decoded streams, 318 vectors and 5000 minimax checks). Only correction: the padding of the last code (5.2).

---

## 12. Side notes (not examined in depth)

- **Type 7, `EGDB_KINGSROW32_ITALIAN_WLD` (version 1, `.cpr`/`.idx`)** **[seen in the disassembly in part; the rest by analogy with egdb_intl — `egdb_wld_runlen.cpp`]**. The core `0x18000ede0` uses the **same** index function (`0x1800021e0`, `flag = 0`) and the same normalisation; the decoding is the run-length of egdb_intl.
  - Without `haspartials`: a byte ≤ 80 contains 4 values in base 3, with value = digit + 1; a byte > 80 is a run (length from `skip[(b-81) mod 58]`, value = `(b-81) div 58`, then +1).
  - With `haspartials`: a byte < 36 contains 2 values in base 6; a byte ≥ 36 is a run (`skip_inc`). Here the values 4 and 5 appear.
  - The `skip` (58 entries, from 5 to 10000) and `skip_inc` (36 entries, from 3 to 500) tables at `0x180049c60` match those of egdb_intl.
  - The Italian v1 files are 78 (CRC table at `0x180068d40`, 156 entries, list in `analisi/crc_italian_wld_v1.txt`): `db2`…`db7`, all `db8-*` and `db9-*`, and only `db10-4141`, `db10-4150`, `db10-5050` (the "partial 10 pieces").
- **Type 9, `EGDB_KINGSROW32_WLD_TUN` (English v2)**: same core and same Tunstall tables as type 10. Only the conversion of the `NORMAL` bitboard (English goes through the nibble table; Italian does not) and the CRC table (`0x180069700`, 288 entries) change.
- **Italian MTC (type 8)**: files `.cpr_mtc`/`.idx_mtc` (`db2`…`db7`, `db8-*`, `db9-*`, `db10-*`). Not analysed.
- **Italian DTW (type 12)**: `.cpr_dtw`/`.idx_dtw` up to 8 pieces. Not analysed.

---

## 13. Licence of egdb_intl

`third_party/egdb_intl` (cloned from `https://github.com/eygilbert/egdb_intl`, source only) is distributed under the **Boost Software License 1.0** (`LICENSE_1_0.txt`; README: "Original work Copyright (C) 2007-2020 Ed Gilbert, Linux port Copyright (C) 2016 Rein Halbersma and Ed Gilbert"). The subfolder `Re-pair/` has its own BSD-style licence (Copyright 2011 Shirou Maruyama). No part of egdb_intl was copied into the prototype: the prototype is a transcription of the disassembly.

---

## Appendix A: annotated excerpts of the disassembly

VA addresses (image base `0x180000000`). The comments after `;` are mine. Full file: `analisi/egdb64_ann.asm`.

### A1. `egdb_open` (`0x18000e470`): choice of type and TUN branch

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

### A3. Type 10 `lookup` wrapper with `EGDB_NORMAL` (`0x180014f50`)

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

### A4. TUN `lookup` core (`0x1800129b0`)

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

### A5. Index function (`0x1800021e0`, branch `flag = 0`) and auxiliary functions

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

### A6. Construction of the tables

```
1800019c0  bicoef: per n=0..32, k=1..min(n,7): prodotto/divisione -> [0x18006e4e0 + n*32 + k*4]; [n][0]=1
180001a61  azzera bicoef[0][1..7]
1800020e0  man_index_base: per bm=0..7, wm=0..7, bm0=min(bm,4)..0:
              base[bm][wm][bm0]=acc ; acc += bicoef[28+bm0-bm][wm]*bicoef[24][bm-bm0]*bicoef[4][bm0]
1800035f0  rev16 (0x1800aad30): bit0->0x8000, bit1->0x4000, ... bit15->1
1800017f0  0x1800cad30[x] = nib[x>>12]<<12 | nib[x>>8&15]<<8 | nib[x>>4&15]<<4 | nib[x&15], nib a 0x18004b800
180012890  virtual_to_real (hdat+0x1c8): per ogni permutazione (v0,v1,v2,v3) scrive 4 byte all'indice v0+4v1+16v2+64v3
```

### A7. Subslices and binary search

```
1800026d0  size = (bicoef[28-bm][wm]*bicoef[24][bm] + man_index_base[bm][wm][0])
                  * bicoef[32-bm-bk-wm][wk] * bicoef[32-bm-wm][bk]
           size <= S ? 1 : size/S + (resto != 0)          ; S = 0x80000000
180005ce0  find_block(begin,end,arr,target): while end>begin+1: mid=begin+(end-begin)/2;
           arr[mid] > target (senza segno) ? end=mid : begin=mid ; return begin
```

### A8. Reading `.idx1` / `.cpr1` (`0x1800141c0`)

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

### A9. Loading a block (`0x180015060`)

```
1800150fa  shl rdx,0xc                       ; offset = blocknum * 4096
18001510b  SetFilePointer ; 18001512e mov r8d,0x1000 ; ReadFile
180015161  primo subdb del blocco: se first_idx_block==blocco: m=startbyte, n=0
180015196  altrimenti m=0, n=indices[blocco-first_idx_block]
1800151c4  runlength = catalog[catalogidx[...]] (0x18005b2b0)
1800151d2  ogni 64 byte salva n come sotto-indice ; n += runlength[data[m]]
```

### A10. CRC and `verify`

```
180003760  crc=0xffffffff ; per ogni byte: crc = T[(crc^b)&0xff] ^ (crc>>8) ; ritorna ~crc
           (T a 0x180049f60: 0x00000000, 0x77073096, 0xee0e612c, ... = CRC-32 IEEE, come zlib)
180014dd1  cmp [hdat],9 ; tipo 9 -> tabella 0x180069700 (0x120 voci) ; tipo 10 -> 0x18006a900 (0xc0 voci)
```

## Appendix B: what is needed to complete the work

The 2 to 8 piece files are validated (0.1). For 9 and 10 pieces:

1. download and extract the packages in the same way (`analisi/mega_dl.py`, then `innoextract`);
2. run `checkfiles <cartella> 10` (CRC, full decoding, slices with a single colour);
3. run `vectors <cartella> egdb_example.cpp 10`;
4. if possible, compare exhaustively with the DLL on Windows (10.3.2).
