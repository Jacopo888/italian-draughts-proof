> English translation of docs/CONFRONTO_SORGENTI_GILBERT.md as of commit c3577c1. The Italian original is the authoritative text.

# Comparison with the source of Gilbert's reader (`egdb_8x8`)

Date: 17 November 2026. Review by reading and comparison only.

On 14 November 2026 Ed Gilbert published the source of the 8×8 reader (Boost licence): `github.com/eygilbert/egdb_8x8`, commit `263c5700` (copy in `third_party/egdb_8x8/`, without the binaries). Our trusted reader `egdb_raw/` had been written from a reconstruction by static analysis of the DLL (`docs/FORMATO_EGDB.md`). Here his code and ours are compared, point by point.

Rules followed: no file of `third_party/` was compiled, run or disassembled. His text files and headers were read as data by our own scripts. No file of the trusted base was modified.

Material of ours produced: `tools/confronto_gilbert/` (scripts and a small program that uses `egdb_raw` as it is). Cluster job: **36989** (node cpu05, 2–10 piece database, manifest `98caf23f…2a09c985`).

## In short

**No exposed path (point 4c).** The positions in which the other player would have a capture are excluded by the checker (CERTIFICATI 3.3 step 3), by the scan (same predicate) and also by the solver. No database value read for a position of this kind enters a proof. The reader by itself does not exclude them (it must not: it does not generate moves), and this shows: for `B:WK14:B10` it returns `DRAW`, a meaningless value that the checker rejects.

| Point | Verdict | Mechanical check | Residual doubt |
|---|---|---|---|
| 1. Index function | **identical** | 10 cases computed by hand from his source = `egdb_raw` | PEXT branch only by reasoning |
| 2. Decompression | **identical** (catalogues equal entry by entry; same structure) | 30×256 + 30×256 + 5 040 entries compared: 0 differences | none on the real files |
| 3. CRC table | **identical** | 192/192 names and CRCs, same order | none |
| 4a. Colour reversal | **identical** | cases C, D, D′; 377 vectors | none |
| 4b. Meaning of the values | **identical** | 377 vectors | none |
| 4c. Positions with captures | **same exclusion; no exposed path** | test R4-2; `B:WK14:B10` → raw `DRAW` | depends on the scan for the builder's rules (see 4c) |
| 4d. Slices with a single colour | **identical** (read from the `BASE` lines) | 210 slices: colours of `egdb_raw` = `BASE` lines | none |
| 4e. Extra checks of his reader | **none**; ours does more | reading | none |
| 5. Changes of 14 November | **none changes a value of our reader**; one fix concerns his DLL, but it cannot trigger with the Italian files | files and sub-blocks of the 96 `.idx1` | it is not known which fixes the DLL of 23/9 had |
| 6. Vectors of `egdb_example.c` | **377 out of 377 equal** (2–10 pieces) | job 36989 | the expected values almost certainly come from his reader |
| 7. Construction rules | **the source does not say** | text search | the question to the author remains |

No defect or doubt was found in the trusted base.

---

## 1. Index function

**Verdict: identical.** Same formula, same tables, same order of the components, same division into subslices.

### Line by line

Gilbert's path for the Italian v2 type: `normal_lookup_italian` (`egdb/egdb_tunstall.h` 1808–1821) → `dblookup` (302–358) → `position_to_index_slice(p, bm, bk, wm, wk)` with `permutation = 0` by default (`builddb/indexing.h` 58) → `get_subindices` (`indexing.h` 97–101). Ours: `Database::Impl::lookup` (`egdb_raw/src/database.cpp` 485–533) → `format::normalize`, `slice_index` (`egdb_raw/src/index.cpp` 65–77, 189–216).

| Element | Gilbert | Ours | Equal because |
|---|---|---|---|
| Internal bitboards | `normal_lookup_italian`: `bm = black & ~king`, … without bit conversion | `format::split` | same split; the NORMAL bit order is the internal one |
| Square → bit | `engine/board.h` 35–49, "Italian" scheme: bit 0 = square 4, bit 3 = square 1, … | `square_to_bit(s) = 4r + (3 − c)` (`egdb_raw.hpp` 54) | same scheme; checked on 32/32 squares (point 6) |
| `bicoef` | `bicoef.c` `initbicoef`: C(n,k) for 1 ≤ k ≤ min(7,n), [n][0] = 1, [0][k>0] = 0, the rest 0 | `Tables` (index.cpp 91–101) | same values; both exact (he divides in sequence a product ≤ 32·…·26, which fits in 64 bits) |
| `man_index_by_rank0_base` | `indexing.cpp` 21–42 | `mib` (index.cpp 102–109) | same formula C(24, bm−bm0)·C(28−bm+bm0, wm)·C(4, bm0), same order (bm0 from min(bm,4) to 0) |
| `men_range` | `indexing.cpp` 56–63 | first factor of `slice_size` | same formula |
| black men on the first row | `bm0_mask = bb_bm & ROW0`, `ROW0 = S1|S2|S3|S4` = bits 0–3 | `p.bm & 0xF` | same mask |
| index of the men | `position_to_men_index_by_rank0` (94–138): `bm0index + base + bmindex·bm0range + wmindex·bm0range·bmrange` | `(wmindex·bmrange + bmindex)·bm0range + base + bm0index` | same sum, grouped differently |
| `bitboard2index(bb, off)` | `indexing.h` 104–121 | `rank_off` | same loop |
| `bitboard2index(bb, 0, interf)` | `indexing.h` 124–154: without PEXT `b − popcount(interf & ((1<<b)−1))`; with PEXT it compresses `bb` onto the free squares | `rank_fwd` | branch without PEXT: identical. PEXT branch: after `pext` the bit of a piece is exactly the number of free squares below it (bb and interf are disjoint), hence the same number |
| `bitboard2index_rev` | `indexing.h` 157–180: from the highest bit, `31 − b − popcount(interf & ~((1<<b)−1))` | `rank_rev`: `31 − b − popcount(interf & (0xFFFFFFFF << b))` | same mask (bits ≥ b) |
| kings | `bk`: interference `bm|wm`; `wk`: `bm|wm|bk` | same | |
| ranges | `C(32−bm−wm, bk)`, `C(32−bm−wm−bk, wk)` | same | |
| order of the components | `permutation 0`: slowest = wk, middle = bk, fastest = men: `wk + bk·wkrange + men·bkrange·wkrange` (199–201) | `(men·bkrange + bkindex)·wkrange + wkindex` | same sum. `men_index_by_bmindex` (bit 4) and `reverse_men_order` (bit 3) are 0 |
| subslices | `MAX_SUBSLICE_INDICES = 0x80000000`; `subslicenum = index64 / 2^31`, remainder in `uint32` | `index64 / kSubslice`, `% kSubslice`, `kSubslice = 2^31` | same |
| number of subslices | `get_num_subslices` (369–384): 1 if `size ≤ 2^31`, otherwise rounded up | `num_subslices` | same |
| arithmetic | `int64_t` for the index, `uint32` within the subslice | `uint64_t` | no overflow: the largest slice has about 1.6·10^10 positions |
| men on the promotion row | not checked: his index presupposes them absent (`is_legal` of `board.h` is not called) | rejected (`is_valid`, `slice_index` throws) | ours is stricter; on valid positions nothing changes |

### Mechanical check

I did not transcribe his function. Following his source, I computed by hand the index of 8 positions and the size of 2 slices, and compared them with what `egdb_raw` computes (`confronto_gilbert indici`, on the PC and in job 36989). Result: **10 out of 10 equal**.

| Case | Position | What it exercises | Expected (by hand) |
|---|---|---|---|
| A | `B:WK3:BK20` | kings only | 497 |
| B | `B:W24:B11` | one man per side | 381 |
| C | `W:W19:BK3` | White to move without reversal | 435 |
| D, D′ | `W:W28:B5`, `B:W28:B5` | symmetric material, White to move → reversal onto Black's table | 283 both |
| F | `B:W23,K32:B1,2,K10` | two black men on the first row (bm0 = 2); interference on both kings | 53 028 |
| G | `W:W9,21:B13,K4` | two white men, one above and one below the black man (`rank_rev`) | 168 751 |
| H | `B:WK1,K3,K6,K7,K8:BK2,K4,K10,K12,K22` | slice 0505, index beyond 2^31 | 2 147 498 730 → subslice 1, index 15 082 |
| sizes | slices 1010 and 0505 | `men_range`, number of subslices | 760 (1 subslice); 16 257 084 480 (8) |

Example of the computation (case F). Bits: square 1 → 3, 2 → 2, 10 → 10, 23 → 21, 32 → 28. Black men all on the first row: `bm0 = 2`, `bm0index = C(2,1) + C(3,2) = 5`, `bmindex = 0`. White man on bit 21: 31 − 21 = 10, no black man above, `wmindex = C(10,1) = 10`. `bm0range = C(4,2) = 6`, `bmrange = 1`, base = 0. Men: 5 + 0 + 0 + 10·6 = 65. Black king on bit 10, two pieces below: `C(8,1) = 8`, `bkrange = C(29,1) = 29`. White king on bit 28, four pieces below: `C(24,1) = 24`, `wkrange = C(28,1) = 28`. Index = 24 + 8·28 + 65·29·28 = 53 028.

What the mechanical check covers: all three components, Black's first row, interference in all three rank functions, both colours, the reversal, a subslice beyond the first, size and number of subslices. What it does not cover: the PEXT branch (reasoning only, above). Moreover, equality on all positions is supported indirectly by tests already done: full decoding of 2–10 pieces with the sizes computed by our function (job 36616, APERTURA_DATABASE 5.7) and the 377 vectors (point 6).

---

## 2. Decompression

**Verdict: identical.**

### Tunstall catalogues

Script: `tools/confronto_gilbert/confronta_tabelle.py`. It reads as text Gilbert's `egdb/tunstall_decompress_v2.txt`, `analisi/kr_tun_tables.py` (with `ast`, without importing it) and the tables compiled into the trusted reader (`egdb_raw/src/generated/tunstall_tables.cpp`).

- Gilbert's catalogue: 30 entries, entry i is `{runlength_ti_v2, runvalues_ti_v2}`, i = 0…29, in order.
- `RUNLENGTH`: 7 680 entries, **0 differences** (with the DLL extract and with `egdb_raw`).
- `VALUE_RUNS_OFF` (his `runvalues_t*`): 7 680 entries, **0 differences**.
- `VALUE_RUNS`: his 5 040 entries are equal to the first 5 040 of ours. Our table has **one extra trailing byte** (85). It is never read: in all three copies the last byte reached by a run list is 5 039. That byte is in all likelihood the next datum in the `.rdata` section of the DLL, taken by mistake in the extraction. It changes nothing; FORMATO 5.4 ("5 041 bytes") should be corrected to 5 040.
- In all three copies every run list sums to `RUNLENGTH` (7 680/7 680) and the maximum virtual value is 2.
- For information: the `RUNLENGTH`s of the first 30 catalogues of the international reader (`egdb_intl`, 50 catalogues) are equal, but the run lists are not. This explains why the reconstruction by analogy was close but not enough.

### Structure

| Element | Gilbert | Ours | Verdict |
|---|---|---|---|
| blocks | `IDX_BLOCKSIZE 4096` (`egdb_tunstall.h` 5), block n read at n·4096 | `kBlock = 4096` | same |
| `.idx1` syntax | textual `parseindexfile` (1391–1615): `" BASE%i,%i,%i,%i,%i,%c:"`, then `"%d/%d,%d,%d\n"` and lines `"%d,%d,%d\n"`; `+ = - .` → WIN, DRAW, LOSS, UNKNOWN | `parse_idx1` (stricter) | same on the real files |
| `first_idx_block` | block number, without `IDX_BLOCK_MULT` (1512) | same | same |
| catalogue and `vmap` | one per block and per sub-database (`catalogidx[k]`, `vmap[k]`) | `x.catalog[s.first_entry + k]`, `x.vmap[…]` | same; in the block shared by two sub-databases each uses its own |
| block search | `find_block` (`egdb_common.h` 91–104): last k with `indices[k] ≤ index` | `upper_bound − 1` | same |
| search within the block | sub-indices in memory: 64 sub-blocks of 64 bytes (`assign_subindices` 651–704, `init_autoload_subindices` 584–644), then scan | scan from the start of the block (or from `startbyte`) | same result, below |
| code → value | `tun_v2_decompress::decode` (`tun_v2_decompress.h` 48–61) | `virtual_value_in_code` (`decode.cpp` 27–44) | same loop |
| virtual → real | `virtual_to_real[v0 + 4v1 + 16v2 + 64v3] = {v0,…,v3}` | `(vmap >> 2v) & 3` | same for every permutation |

**Sub-indices.** A sub-index is the sum of the code lengths from the start of the block (or of the sub-database) up to byte 64·s. Codes are bytes, so every sub-block boundary is a code boundary. Starting from a sub-index or from the start of the block leads to the same byte and the same `n`. There is only one point where his two paths could diverge from each other: in the "autoload" path the count continues from one block to the next instead of restarting from `indices[k]`. The two coincide only if every intermediate block ends exactly on `indices[k+1]`. This is true on all 2–10 files: `verify_decode` checks it (job 36616, no errors). Our reader follows his cached path (restarts from `indices[k]`).

**Last code of a sub-database.** His code never checks the end of the subslice: it looks for the code covering `index` and decodes its position `index − n`. Since `index` is always smaller than the subslice size, the padding positions of the last code are never requested, and the scan stops before entering the next sub-database. This is exactly what our document says (FORMATO 0.1, 5.2): the last code may stick out beyond the subslice and is padding. The last sub-database of the file reaches the end of the file (`last_subidx_block` from `filesize`, 1603–1609), as `egdb_raw` presupposes.

**Single-valued sub-databases.** `num_idx_blocks = 0`, `singlevalue` from the character; the lookup returns the value immediately (384–387). Same as ours.

**Differences only on damaged files** (ours is always stricter):

- scan beyond the sub-block: he writes "db block array index outside block bounds" and returns `EGDB_UNKNOWN`; we throw an error;
- `vmap` that is not a permutation: in his code the `virtual_to_real` table for that entry is not initialised (member of a structure created with `new`, filled only for the permutations); we throw an error. This confirms the hypothesis of FORMATO 5.5;
- catalogue ≥ 30: in his code a read outside the table; we give an error;
- missing line for a subslice: in his code the entry stays zeroed by `calloc` (1483) and is `UNKNOWN`; we refuse at opening. This confirms the hypothesis of FORMATO 6.

---

## 3. CRC table

**Verdict: identical.** `egdb/wld_v2_crcs.h`, `wld_v2_italian_crcs[]`: 192 entries. Against `analisi/crc_italian_wld_tun.txt` and against `egdb_raw/src/generated/crc_table.cpp`: **192/192 names and CRCs equal, in the same order**. The 9 Italian type 10 lines of `egdb_identify.cpp` have the same CRCs as the table. The algorithm (`crc.cpp`) is the standard CRC-32 (reflected polynomial `0xEDB88320`, seed and output `0xFFFFFFFF`), the same as `egdb_raw`. On the real files the 192 CRCs had already been verified (job 36616).

---

## 4. Semantics of the lookup

### 4a. Colour reversal — identical

`needs_reversal` (`egdb_common.h` 48–61) is the same condition as `format::needs_reversal`: more pieces to White; or as many with more white kings; or identical material and White to move. The reversal (`bitboard_convert.h` 67–73) is `reverse_int` (bit i → bit 31−i) with the swap of colours and side to move: it is our `rev32` in `normalize`. The returned value is **not** transformed back, neither by him nor by us: it is the value for the side to move, and reversing swaps pieces and side to move together. Cases C, D, D′ of point 1 and 377 vectors (177 with White to move; after normalisation 157 lookups go into White's table and 220 into Black's).

### 4b. Meaning of the values — identical

`egdb.h`: `EGDB_SUBDB_UNAVAILABLE = −2`, `EGDB_NOT_IN_CACHE = −1`, `EGDB_UNKNOWN = 0`, `EGDB_WIN = 1`, `EGDB_LOSS = 2`, `EGDB_DRAW = 3` (4 and 5 only in version 1). They are values **for the side to move**: this is shown by the early returns (`dblookup` 334–341: Black without pieces and Black to move → `LOSS`) and by his own use of them (`wld_search.cpp`: `negate` swaps WIN and LOSS when passing to the successor).

| Case | Gilbert | `egdb_raw` | Checker (`cert_kingsrow2.cpp`, `cert_dama.cpp`) | Solver |
|---|---|---|---|---|
| win/loss/draw | 1/2/3 | `Win/Loss/Draw` | `V/S/P`, leaf if steps 2–5 passed | `Val::V/S/P` |
| unknown in the data or `.` line | 0 | `Unknown` | `SCONOSCIUTO` ("unknown") → not a leaf (step 6) | not a leaf |
| colour not stored | 0 (because the other colour is there) | `NotStored` | `copre` false → not a leaf (step 5) | not a leaf |
| material outside the database | −2 | `NotCovered` | `copre` false → not a leaf | not a leaf |
| one side without pieces | 1 or 2 without reading files | `Win/Loss` | excluded earlier (step 4) | excluded earlier |
| not in cache | −1 | does not exist | — | — |

In the real data the value 0 does not appear: the `vmap`s used are only 27, 30, 39, 45, 54, 57 (all with v3 = 0) and there are no `.` lines (job 36989, on all 96 `.idx1`).

### 4c. Positions with captures — same exclusion, no exposed path

**What Gilbert states.** README, "Excluded positions", and again in the `lookup` section: the WLD databases **have no valid values** (1) for positions in which the side to move has a capture and (2) for those in which the other player would have a capture if it were their turn. The value returned is WIN, LOSS or DRAW anyway, chosen to compress better; there is no way to recognise it from the value. His own use confirms this: `wld_search.cpp` 237–263 reads the database only if neither side has a capture; otherwise it searches the successors. `is_lookup_possible_with_nonside_caps` always returns false (`wld_search.h` 44): no slice keeps valid values for case (2). The reader code makes none of these checks: `dblookup` does not generate moves.

**What we do, case by case.**

| | (1) the side to move has a capture | (2) only the other side would have a capture |
|---|---|---|
| reader `egdb_raw` | returns the raw value (like Gilbert); does not generate moves by design (`egdb_raw.hpp`, "TRUST BOUNDARY") | likewise |
| checker | step 2 of `foglia(q)`: `complete_capture_sequences(q)` not empty → not a leaf (`verify/src/cert_dama.cpp` 132–137) | step 3: the same with the side to move swapped → not a leaf (`cert_dama.cpp` 138–145). `valore` is not called (CERTIFICATI 3.3) |
| scan (trusted) | `scan_core.cpp` 77 calls the same `inst.leaf`; the fast engine `scan_fast.cpp` 154–163 uses `has_capture(p, p.side)` | `scan_fast.cpp` 163: `has_capture(p, 1 − p.side)` → `PresaAvversaria` |
| solver (not trusted) | `instance_dama.cpp` 324: `has_capture_either_side` → not a leaf | likewise; moreover `quiet_value` (603–605) checks the opponent's capture and is called only with no capture for the side to move (447–469) |
| fast `egdb/` (not trusted) | `lookup_checked` (`egdb/src/lookup.cpp` 363–371) | likewise |

**Concrete test.** `B:WK14:B10`, Black to move: Black has no captures, the white king on 14 would capture the man on 10. `egdb_raw` returns `DRAW` (job 36989): a meaningless number. Test R4-2 (`verify/tests/cert/CASI.txt` 815–820) asks the checker to accept it as a leaf and expects `E_FOGLIA_FUORI_DOMINIO`. The path is closed.

**What the scan checked on these positions.** It classifies them `NonFoglia` with reason `presa_avversaria`, counts them (for example 767 214 484 at 6 pieces, RISULTATI_SCANSIONE) and expands them through their successors in the greatest fixed point. **It never reads their stored value** and therefore does not compare it with anything: that is correct, because that value has no meaning. The scan does not even check that the set excluded by Kingsrow coincides with ours. This is not needed for correctness, with one condition: if the builder had used capture rules different from ours, some positions that Kingsrow considers "with capture" (meaningless value) would be leaves for us. Only the coherence scan protects them, which treats them as leaves and checks their closure. Today the scan is complete up to 6 pieces, partial at 7 and 8, absent at 9–10 (where DESIGN 8 quater accepts an undischarged premise). It is the same boundary as before: this comparison does not move it.

### 4d. Slices with a single colour — identical

Gilbert decides which colour is stored **only** from the presence of `BASE …,b:` or `…,w:` lines in the `.idx1` (`parseindexfile` allocates the table of a key (slice, colour) when it meets its first line; `dblookup` 366–375 returns `UNKNOWN` if the key is missing but that of the other colour exists, `SUBDB_UNAVAILABLE` if both are missing). This is what FORMATO 6 describes and what `egdb_raw` does (`coverage`, `NotStored`/`NotCovered`).

Mechanical check (job 36989): `analizza_idx1.py` reads the 96 `.idx1` with his grammar; `confronto_gilbert colori` asks `egdb_raw` for the coverage of every normalised slice. **210 slices, identical colours.** Non-symmetric slices with a single colour: **29 at 9 pieces, 14 at 10 pieces**, none up to 8 (list in `idx1.txt` of the job; for example `db10-0514` White only, `db10-0523` Black only). For the symmetric slices only Black's table counts, because White to move is reversed onto Black (in his code as in ours). This closes the open hypothesis of FORMATO 6 and 11.1.

### 4e. Checks that his reader makes and ours does not — none

His `dblookup` checks only: one side without pieces; more pieces than those opened or more than 5 per side; presence of the key (slice, colour). `egdb_raw` makes them too, in the same order. It does not check: overlaps, kings outside the pieces, men on the promotion row, captures, catalogue < 30, `vmap` being a permutation, missing lines. `egdb_raw` checks all of them except captures, which are the caller's job (point 4c).

---

## 5. The changes of 14 November

Comparison between `third_party/egdb_8x8_iniziale` (commit `1a0377aa`, 13/1/2026) and `third_party/egdb_8x8` (commit `263c5700`). On the path of the Italian v2 type, **unchanged**: `indexing.cpp/.h`, `bicoef.*`, `tun_v2_decompress.*`, `tunstall_decompress_v2.txt`, `bitboard_convert.*`, `reverse.*`, `slice.*`. The `wld_v2_italian_crcs` table changes only by a `const`. The v2 driver of the initial commit was already `egdb_wld_v2.cpp` + `egdb_tunstall.h` (`egdb_slice32_tunstall.cpp` was excluded from the build).

Behaviour changes on the Italian v2 path (`egdb_tunstall.h`, `egdb_common.h/.cpp`, `pext.cpp`, `SpinLock.h`, `egdb_open.cpp`, `egdb_identify.cpp`):

| # | Change | Can it change a value of his DLL? | Can it change a value of our reader? |
|---|---|---|---|
| 1 | `single_subidx_block` now set also for the **last** compressed sub-database of every file (1376–1382, 1603–1609) | yes, in theory: without the flag, in the cached path, if that sub-database lies in a single 64-byte sub-block, the lookup reads the next sub-index, which is not its own (stale value of another block) and may start from the wrong sub-block. **With the Italian files it cannot happen**: out of 96 files the case arises only in `db4` (`BASE3,0,1,0,0,w`), and files up to 5 pieces are always loaded entirely (`MIN_AUTOLOAD_PIECES 5`), a path that does not use that flag | no: `egdb_raw` does not use sub-indices |
| 2 | copy of the 64-byte sub-block while holding the block (`blockcopy`) | yes, only with several threads: before, another thread could replace the block during decoding | no: no cache, files mapped read-only |
| 3 | failed block read → `UNKNOWN` instead of decoding a stale buffer; short last block padded with zeros (`read_cache_block`) | only after an I/O error | no |
| 4 | read error of an entirely loaded file → failed opening instead of zeroed data; fix of the `read_file` loop | only after an I/O error | no |
| 5 | scan limited to the sub-block (`i < SUBINDEX_BLOCKSIZE`) and check moved | only on damaged data | no |
| 6 | PEXT used also on AMD Zen 3 and later processors | no: same index (point 1) | no |
| 7 | sorting of the files to load made a valid order for `std::sort`; cache minimum; preload limit; path length; exceptions; memory leaks; `SpinLock` with `_mm_pause` | no | no |

Which of these fixes were already in the DLL of 23/9/2026 from which we reconstructed the format **cannot be told** from the source: the initial commit is from January, the fixes were published in November. For our reader it does not matter: none touches the index function, the catalogues, the syntax or the decoding, and point 1 cannot trigger with these files.

Other paths, one line each:

- English 12 piece WLD: type renamed `EGDB_KINGSROW32_WLD_TUN_BINIDX`, new identification files `db12-6060`, `db11-6050`; leak fixes in the binary index reader;
- MTC: new type `EGDB_KINGSROW_MTC_BINIDX` (12 pieces, binary indices) with its CRC table; reader `egdb_mtc_slice32.cpp` largely rewritten; `mtc_probe` with a time limit;
- DTW: a subslice absent from the index now gives `SUBDB_UNAVAILABLE`; same fix of the block copy;
- version 1 (`egdb_slice32_4ki.cpp`): same block copy and limited scan;
- Cake: block copy, removed the "one byte too many" fix, bounded search;
- Chinook: handling of read errors;
- Huffman and tools: small fixes; `text2bin_indexes` replaced by `convert_idx`.

---

## 6. Vectors of `egdb_example.c`

**Verdict: 377 vectors, 377 equal** (2–10 pieces, job 36989).

**Table.** `egdb_example/egdb_example.c`, lines 455–833, under `#ifdef ITALIAN_RULES`: 377 positions (2: 6, 3: 12, 4: 28, 5: 44, 6: 74, 7: 76, 8: 78, 9: 31, 10: 28; 175 WIN, 129 LOSS, 73 DRAW). The program opens `c:/db_italian/wld_v2` with `EGDB_NORMAL`: they are vectors for the Italian WLD v2. The Italian block is byte-for-byte identical to that of `egdb_example.cpp` of the old package (already used in FORMATO 10.1). As far as the documents show, the 59 vectors of 9 and 10 pieces had never been tried on the real files (FORMATO 11.3).

**Conversion.** `estrai_vettori.py` reads as data the "Italian" scheme of `engine/board.h` (bit → square) and the table. Checks:

- the scheme of `board.h` matches `square_to_bit` of `egdb_raw` on 32/32 squares;
- for 377/377 vectors Gilbert's FEN, converted with the scheme of `board.h`, gives exactly his bitboards `{black, white, king}`, and the letter of the FEN (`B:`/`W:`) corresponds to the field `EGDB_BLACK`/`EGDB_WHITE`.

Hence Gilbert's Black is our Black, his White our White, and his `EGDB_NORMAL` bitboards are already in our convention: `normal_lookup_italian` only splits them. The program `confronto_gilbert vettori` passes to `egdb_raw::Database::lookup` **his bitboards as they are**, without our FEN reader.

Positions with an obvious value: the only really obvious ones are vectors 0 and 1 (king against king, draw with either side to move). The proof of the convention comes above all from the mechanical checks above and from the pairs with different side to move and different value (for example `B:W24:B11` WIN, `W:W24:B11` DRAW): with the colours swapped they would give wrong values.

**Result** (values of `egdb_raw` translated into the codes of `egdb.h`: `NotStored` → 0, `NotCovered` → −2):

| pieces | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | total |
|---|---|---|---|---|---|---|---|---|---|---|
| tried | 6 | 12 | 28 | 44 | 74 | 76 | 78 | 31 | 28 | 377 |
| equal | 6 | 12 | 28 | 44 | 74 | 76 | 78 | 31 | 28 | **377** |

No vector falls on a colour that is not stored. The vectors include subslices up to 230 (`db10-2323`, vector 362) and indices within the subslice up to 2 047 580 887.

**Limit.** The expected values of `egdb_example.c` are almost certainly those returned by his reader on the same files. The comparison is therefore between our reader and his, not between the values and the truth.

---

## 7. Capture rules and construction of the database

**Verdict: the source does not say with which rules the database was built.**

What there is:

- The repository contains only the reader. `builddb/` has only indexing, binomial coefficients and decompression tables: no builder, no move generator. `wld_search.cpp`, `dtw_search.cpp` and `mtc_probe.cpp` call `canjump`, `build_jump_list`, `build_nonjump_list`, but their headers (`move_api.h`, `material.h`, `fen.h`) are not there and these files are not compiled into the DLL (`egdb.vcxproj`).
- `egdb_identify.cpp` 105: for Italian version 1 there is a second CRC of `db7.idx` with the comment "Old, buggy move generator". So at least one Italian database (v1, 7 pieces) was built with a faulty move generator and then redone. For type 10 (v2) the table has a single CRC per file, and our files match it.
- `board.h`: with `ITALIAN_RULES` White moves first; initial position with Black on squares 1–12; `MAXPIECES_JUMPED 12`.
- README and `wld_search`: positions with a capture, for the side to move or for the other side, are excluded from the valid values (point 4c). This is a fact about construction (the builder knew the set of positions with a capture), but it does not say which rules defined a capture.
- Which 9–10 piece slices keep a single colour (point 4d) is seen from the data, not from the source.

What there is not: mandatory capture, capture of the greatest number of pieces, precedence of the king, greatest number of kings, first king encountered, prohibition for the man to capture the king. None of these rules appears in the published code. The question to the author remains open.

---

## What this comparison does NOT establish

- **It says nothing about the correctness of the stored values.** It compares two readers of the same files. That Kingsrow's labels are right, or at least coherent with our rules, is checked only by the scan (DESIGN 2.5), today complete up to 6 pieces.
- It does not say with which capture rules the data were built (point 7).
- It does not verify the DLL: we did not run it. We do not know which fixes of 14 November it contained.
- The differential test (point 6) uses expected values that probably come from his own reader: it confirms the reading, not the truth.
- The PEXT branch of his index function was checked only by reasoning.
- The published sources are those of commit `263c5700`; it is not proven that they coincide with the code that produced the DLL of 23/9/2026.

## Updated questions for the author

1. **Builder's rules.** Was the Italian v2 database built with these capture rules: mandatory; greatest number of pieces; if equal, capture with the king; greatest number of kings; king encountered first; the man does not capture the king? If one differs, which one and how.
2. **"Old, buggy move generator".** What was the defect of the generator that built the old `db7.idx` (v1)? Was the v2 database built entirely with the corrected generator?
3. **Slices with a single colour.** At 9 pieces 29 slices and at 10 pieces 14 keep a single side to move. Is this intended and complete? In the stored colour, are the positions with a capture (for the side to move or for the other side) excluded as in the other slices?
4. **Vectors of `egdb_example.c`.** Were the expected values obtained from the reader itself or from an independent computation?
5. **DLL and source.** From which state of the source was `egdb64.dll` of Kingsrow Italian 1.19e (23/9/2026) compiled? Did it already contain the fixes of 14 November? (For the Italian files the `single_subidx_block` fix cannot trigger, but we would like to confirm it.)
6. **Permission to use the data** for a published proof (the source has the Boost licence; the database files have no stated licence).

## How to reproduce

On the PC (WSL), from the root of the working copy:

```sh
T='<repo>/third_party'
python3 -I tools/confronto_gilbert/estrai_vettori.py "$T/egdb_8x8" tools/confronto_gilbert/_dati/vettori_gilbert.tsv
python3 -I tools/confronto_gilbert/confronta_tabelle.py "$T/egdb_8x8" "$T/kingsrow_italian/analisi" egdb_raw/src/generated "$T/egdb_intl"
cmake -S tools/confronto_gilbert -B ~/dama-build/gilbert-confronto -G Ninja && cmake --build ~/dama-build/gilbert-confronto
~/dama-build/gilbert-confronto/confronto_gilbert indici
```

On the cluster (vectors, `.idx1`, colours): `tools/confronto_gilbert/job_gilbert.sh` with `scripts/cluster/sol_job.sh` (launch line at the top of the file). `_dati/` is excluded from the repository (`.gitignore`): it contains only derived data.
