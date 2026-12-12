> English translation of docs/FORMATO_LIBRO.md as of commit c3577c1. The Italian original is the authoritative text.

# Format of the Kingsrow Italian opening book (`kr_italian.odb`)

Reconstruction **from the data alone** of the file `kr_italian.odb` (24 286 804 bytes, in the
folder `third_party/kingsrow_italian/estratto/app/engines/`), with the aid of the program's
help file (`KingsrowItalianHelp.htm`) and of Ed Gilbert's page on the book
(`papers/gil_ital_book.txt`, `papers/gilbert_kr_italian.txt`). No third-party executable
was started; the DLL `kr_italian64.dll` was neither run nor disassembled.
Tools: Python scripts that read the file as data, plus our move generator
(`verify/`, interface of `docs/INTERFACCIA_CLI.md`) for the checks.

The reader is `tools/libro/libro_kr.py` (library) and `tools/libro/libro.py` (command
line); the tests are in `tools/libro/test_libro.py`. They are **untrusted** tools: the
book serves only to order the search (`docs/DESIGN.md` 2.4), never for a proof.

## 0. How to read the document

| Label | Meaning |
|---|---|
| **[certain]** | Verified mechanically over the whole file, without exceptions (section 6). |
| **[very likely]** | Confirmed by strong statistical checks, with a small share of unexplained cases. |
| **[hypothesis]** | Conjecture compatible with the data, not verified. |
| **[unknown]** | Not deciphered. |

## 1. In short

- The file is an **open-addressing hash table** of 2 023 629 slots of 12 bytes, of
  which **1 759 678 are occupied**: one per position (Gilbert's page says "1.7M positions").
  Before the table there are a 32-byte header and a table of 806 32-bit
  masks (the kings).
- Every byte after the header is written **nibble by nibble as (nibble + 5) mod 16**: to
  read, 5 is subtracted from every half-byte. An empty slot is therefore 12 bytes `0x55`.
- **The position is written in full**, not only as a hash key: black pieces, white pieces,
  kings, side to move. To read the book there is no need to know the hash function.
- For every position there is a Kingsrow **score** (positive good for Black, one man
  is worth 100) and the **index of the book move** (plus, sometimes, a second move) in the order
  of Kingsrow's moves, which is reconstructed only in part (section 5).
- Validation: 1 759 672 positions out of 1 759 678 are reached from the initial position with
  moves legal for our generator while staying inside the book; the
  positions 3 moves from the start are exactly **174**, and they are **the 174 openings** of
  Gilbert's list.

## 2. File structure **[certain]**

| Offset | Length | Content |
|---|---|---|
| 0 | 4 | `"4.01"` (ASCII): version |
| 4 | 4 | u32 = 0 |
| 8 | 4 | u32 = 0x4000C42B **[unknown]** (perhaps construction parameters or a checksum) |
| 12 | 4 | u32 = 1 **[unknown]** |
| 16 | 4 | u32 = 1 759 678: number of positions (= occupied slots) |
| 20 | 4 | u32 = 2 023 629: number of slots of the hash table |
| 24 | 4 | u32 = 611 **[unknown]** |
| 28 | 4 | u32 = 806: number of king masks |
| 32 | 806 × 4 | king masks (encoded, section 3) |
| 3 256 | 2 023 629 × 12 | slots of the hash table (encoded) |

All integers are little-endian. The header is **not** encoded. The length of the file
is exactly 32 + 4·806 + 12·2 023 629 = 24 286 804.

The empty slots (263 951, 13%) are scattered uniformly throughout the file: it is the signature
of a hash table with load factor 0.87. The hash function was **not** reconstructed
(no field of the slot, taken as an integer, gives the slot modulo 2 023 629): it is not needed,
because the reader walks through all the slots.

## 3. Encoding **[certain]**

Every stored half-byte `n` equals `(v + 5) mod 16`, where `v` is the true half-byte. Hence
`v = (n − 5) mod 16`, applied separately to the two half-bytes. How this was arrived at:

1. the empty slots are 12 bytes `0x55`, that is encoded zero;
2. in words B and C (section 4) every row of the board, taken in the two corresponding
   half-bytes, takes **exactly 81 = 3⁴ distinct combinations** over 1.76 million
   positions: 4 squares with 3 states (empty, black, white). From this a substitution
   on the half-bytes is derived that makes the two words disjoint (no square with a black piece and a
   white one): it is unique up to the order of the bits;
3. with the bit order fixed by the geometry (the 7 moves of White from the initial
   position, section 6) the substitution turns out to be exactly "minus 5".

## 4. The slot (12 bytes = three u32 words A, B, C, after decoding)

### 4.1 Bit numbering **[certain]**

In words B, C and in the king masks bit `b` (0–31) is the square

    casella FID = 4·(b div 4) + 4 − (b mod 4)

that is, every half-byte is a row of the board (row 0 at the top, Black's side; numbering and
colours of `docs/REGOLE.md` 2.1), and within the row bit 0 is the rightmost square. Examples:
bit 0 = square 4, bit 3 = square 1, bit 31 = square 29.

### 4.2 Words B and C **[certain]**

- B = all of **Black**'s pieces (men and kings), C = all of **White**'s pieces.
- No square is in both; no man on the promotion row of its own colour;
  at most 12 pieces per side (checks over the whole file, section 6).

### 4.3 Word A **[certain for bits 0–1, 7–16 with kings; very likely for the rest]**

| Bit | Without kings (bit 0 = 0) | With kings (bit 0 = 1) |
|---|---|---|
| 0 | 0: no king | 1: there are kings |
| 1 | side to move: 1 = White moves, 0 = Black moves | same |
| 2–6 | `mossa`: index of the book move | same |
| 7–11 | `mossa2`: index of a second move; 31 = none | — |
| 7–16 | — | index into the table of king masks |
| 12–23 | `valore`: score, 12-bit signed integer | — |
| 17–19 | — | always 0 |
| 20–31 | — | `valore`, 12-bit signed integer |
| 24–31 | always 0 | — |

The kings: `maschera[indice]` (section 2, decoded like the other words) is the set of
squares with a king; the colour comes from B and C. On all 8 870 positions with kings the mask
is contained in the pieces present and contains every piece that is on the opponent's promotion
row (which must be a king). The 806 masks are all different and have from 1 to 5
squares. The header field 611 might be related to these masks **[unknown]**.

## 5. What the fields mean

### 5.1 Side to move **[certain]**

Bit 1 of A. The initial position has the bit at 1 (White moves) and its 7 children at 0.
All the arcs of the book (section 6) connect positions with opposite side to move.

### 5.2 Score (`valore`) **[very likely]**

- **Scale and sign**: it is Kingsrow's score, positive good for **Black**, one man =
  100 (program help: "Positive values are good for black ... The value of a man is 100
  points", "+1 or −1 indicates an endgame database draw"). The sign is confirmed by the minimax
  (below) and by the "probable loss" openings of Gilbert's list: all 8 have a positive
  score after the 3 moves (14…62, mean 27) against a mean of about 11 for the others, and in
  those openings it is White who has to choose the unfortunate move. The "probable losses" are
  therefore probable losses for **White**.
- **Distribution**: +1 in 52.6% of the positions, −1 in 44.1%; the other values are almost
  all even, between about −300 and +300, with tails up to ±2047. The value 2047 appears only in
  positions with kings (631 times) **[hypothesis: "won"/"unknown"]**.
- **±1 as draw**: the help calls ±1 the "database draw". In the book ±1 marks the
  overwhelming majority of the positions: it is the value that the construction of the book (expansion
  by dropout, "dropout expansion", with Kingsrow and the 10-piece database) assigns to the lines
  it judges drawn **[hypothesis about the mechanism; the meaning "draw for Kingsrow" is consistent
  with all the measurements of docs/LIBRO_COME_GUIDA.md]**.
- **Coherence with the minimax**: for the parents without kings with at least two moves, all in the book
  (23 836), the value is equal to the minimum (White moves) or to the maximum (Black moves) of the
  children's values in 91.6% of the cases; with the opposite convention agreement drops to 78.1%, with
  negamax to 10.8%. Exact agreement however concerns almost only the ±1: on the positions with |valore| ≥ 2 the
  parent's value is **not** the exact minimax of the children (agreement 4%), but it is close to it
  (examples: Black to move 50 with children 44, 58, 42; White to move 124 with children 132, 174).
  Most likely reading: every position carries the score of **its own** search, not a
  propagated value **[hypothesis]**. For use as a guide what counts is the sign and the order of magnitude, which are
  consistent along the lines.

### 5.3 Move indices (`mossa`, `mossa2`) **[very likely, not used]**

- `mossa` (bits 2–6) is **always** smaller than the number of legal moves of the position (over
  1 750 808 positions), and so is `mossa2` when it is not 31; `mossa2` is always different from
  `mossa`. They are indices into a list of moves.
- The order of the list is that of Kingsrow's generator, which is not documented. The best
  reconstruction found (moves grouped by direction, then by bit of the starting square
  in the numbering of 4.1) makes the indicated move coincide with the only child present in the book
  in only 51% of the cases (and the indicated move leads to a position of the book in 70%). It
  cannot be decided from the data alone whether the rest is a different order or whether the indicated move often
  leads to non-stored positions (leaves). **These fields are not used by the guide**: the
  guide uses the children present in the book and their scores.
- 74 505 positions without kings have `mossa2` ≠ 31: almost all internal nodes with many children
  in the book (on average 3, against 1.9).

## 6. Validation (the whole file)

`python3 -I -B tools/libro/libro.py controlla` and `... grafo --verify <dama_verify>`:

| Check | Outcome |
|---|---|
| File length = header + masks + slots | yes |
| Occupied slots = "positions" field | 1 759 678 = 1 759 678 |
| Repeated positions (same pieces, kings, side to move) | 0 |
| Squares with a black and a white piece together | 0 |
| Men on the promotion row of their own colour | 0 |
| More than 12 pieces per side | 0 |
| King mask outside the pieces present / piece on the promotion row not a king | 0 / 0 |
| Initial position present | once, White to move, value 0 |
| Children of the initial position in the book | 7 out of 7 (the 7 legal moves) |
| Positions reachable from the start along book arcs (moves legal for `verify/`) | 1 759 672 out of 1 759 678 (counting also the positions with kings) |
| Positions at distance 3 from the start | 174 = Gilbert's 174 openings, all found by following the moves of his list |
| Book arcs (pairs position–legal child both in the book) | 2 292 534 |

Distribution by number of pieces (positions without kings): 24: 21 748; 23: 10 182; 22: 186 227;
21: 78 562; 20: 581 924; 19: 181 682; 18: 471 067; 17: 102 334; 16: 88 913; 15: 15 688;
14: 10 503; 13: 1 009; 12: 771; ≤ 11: 192. By distance from the start (single moves): peak between
15 and 19 (about 220 000 each), tail up to 54.

## 7. What remains unknown and what to ask the author

1. The field `0x4000C42B` and the `611` of the header.
2. The order of the moves to which `mossa` and `mossa2` refer (order of Kingsrow's
   generator for Italian: by direction? by square? captures in what order?) and their
   precise meaning (best and second-best move? "playable" moves?).
3. The precise meaning of the score of an internal position: value propagated from the children
   or score of the search of that position? What ±1 means in the book (database
   draw, draw for the construction, something else) and 2047.
4. With which capture rules Kingsrow built the book (same question as for the database,
   `docs/DESIGN.md` 4.4): the arcs of the book are all legal moves for us, but the book does not
   contain the illegal alternatives that would refute it.
5. Permission to use the book for the research (as for the database).
