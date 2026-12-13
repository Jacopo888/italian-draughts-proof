> English translation of docs/REGOLE.md (SHA-256 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f). NOT NORMATIVE: the rules of the project are the Italian file docs/REGOLE.md, whose SHA-256 is recorded in every certificate. This translation is a reading aid only.

# Normative rules of Italian draughts

Status: version 1, 2026-11-12. Primary source: FID Technical Regulations 2025, chap. 1.1.
This document is part of the trusted base (DESIGN.md, 2.4). Anyone implementing a move generator must be able to do so by reading only this file. Where the official text leaves room for interpretation, the choice made here is stated and justified (section 9).

Writing conventions: "pedina" = simple piece (man), "dama" = promoted piece (king). In the Italian text B = White (Bianco) and N = Black (Nero); in the FENs, here as there, W = White and B = Black.

---

## 1. Sources

All consulted on 2026-11-12.

| # | Source | URL | How it was read |
|---|---|---|---|
| F1 | FID, *Regolamento Tecnico 2025 – 1 Regole di gioco*, "Regolamento Tecnico - Gennaio 2025 – V.1.0" (PDF of 2025-02-28, 34 pages; chap. 1.1 is on pp. 16–30) | https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico/statuti-e-regolamenti/regolamento-tecnico/regolamento-tecnico-2025-regole-di-gioco/download (index: https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico) | Chap. 1.1 (Italian draughts) read in full. Diagrams on pp. 23–24 examined as images. Chap. 1.2 (international draughts) does not concern the project and was only skimmed. |
| F2 | FID, *Regolamenti F.I.D. – Capo I – Regolamento ufficiale di gioco della dama italiana* (previous version, undated) | https://www.fid.it/regolamenti/capo1.htm | Art. 6, 9, 10 and 11 read in full. The rest was compared only by sampling. |
| F3 | L. Avigliano, J. Gelli, entry "DAMA, Giuoco della", *Enciclopedia Italiana* (1931) | https://www.treccani.it/enciclopedia/giuoco-della-dama_(Enciclopedia-Italiana)/ | Only the part on capture rules was read, via automatic extraction: I did not see the original page. |
| F4 | Wikipedia IT, "Dama italiana" | https://it.wikipedia.org/wiki/Dama_italiana | Skimmed via extraction. |
| F5 | Wikipedia EN, "Italian draughts" | https://en.wikipedia.org/wiki/Italian_draughts | Skimmed via extraction (it is a stub without sources). |
| F6 | PDN 3.0, GameType tag | https://wiegerw.github.io/pdn/gametype.html | Skimmed via extraction. |
| F7 | Ed Gilbert, Kingsrow Italian page and FEN position lists (`highest_dtw_italian.txt`, `ItalianHighestMtc.txt`) | http://www.edgilbert.org/ItalianCheckers/KingsRowItalian.htm, http://www.edgilbert.org/ItalianCheckers/downloads/highest_dtw_italian.txt, http://www.edgilbert.org/ItalianCheckers/downloads/ItalianHighestMtc.txt | The FEN lists (5127 positions) were downloaded in full and analysed mechanically (see 7.3). The local copies `papers/gilbert_kr_italian.txt` and `papers/gil_ital_book.txt` were also read. |
| F8 | pydraughts (open source Python engine), `draughts/core/game.py`, `italian` branch | https://raw.githubusercontent.com/AttackingOrDefending/pydraughts/main/draughts/core/game.py | The function that filters captures (lines 493–564) was read in full. |
| F9 | draughts.github.io, "Italian Draughts" | https://draughts.github.io/italian-draughts.html | Skimmed via extraction. |

### 1.1 Articles of F1 used

1.1.2.2–1.1.2.4 and 1.1.2.6 (board, orientation, numbering, initial position); 1.1.2.8 (names of the parts of the board, used to check the numbering); 1.1.3.4 (who moves first); 1.1.4.1, 1.1.4.2, 1.1.4.8 (simple moves and promotion); 1.1.5.1–1.1.5.9 and 1.1.5.12 (captures); 1.1.6.1–1.1.6.10 (capture rules); 1.1.8.1 (irregularities, points 6, 9, 10, 16); 1.1.9.1–1.1.9.4 (result); 1.1.10.1–1.1.10.5 (move count); 1.1.12.2 and 1.1.13 (transcription).

**Note on the numbering of the articles.** When extracting text from the PDF (`pdftotext -layout`), the article numbers come out shifted relative to the paragraphs. The numbering used here was checked on the typeset page (image) and with `pdftotext -raw`. Example: "La presa è obbligatoria" ("Capture is compulsory") is 1.1.6.1 and "In caso di prese contemporanee…" ("In case of simultaneous captures…") is 1.1.6.6.

### 1.2 Verbatim quotations (F1, capture rules)

- 1.1.5.3: "b) a man captures only men and not kings;"
- 1.1.6.1: "Capture is compulsory."
- 1.1.6.4: "it is forbidden to pass more than once over the same opposing piece."
- 1.1.6.5: "A man that has reached the opponent's back row as a result of a capture must wait for the next move before operating as a king."
- 1.1.6.6: "In case of simultaneous captures, one must capture (or “eat”) with the piece that has the greatest number of opposing pieces under capture."
- 1.1.6.7: "With an equal number of pieces under capture one must capture with the piece of greater value (king)."
- 1.1.6.8: "With an equal number of pieces under capture one must capture the pieces of greater value (kings)."
- 1.1.6.9: "With equal number and value of pieces under capture, one must eat on the side where, comparing the capture sequences, the pieces of greater value appear first."
- 1.1.6.10: "With equal number, value and arrangement of pieces under capture and equal value of capturing pieces, the capture may be chosen freely."

In the previous version (F2, art. 6.9) the same rule was in the singular: "si presenta prima un pezzo di maggior valore" ("a piece of greater value appears first"). In 2025 it is in the plural ("si presentano prima i pezzi di maggior valore", "the pieces of greater value appear first"). The difference matters for section 5.3.

---

## 2. Board and numbering

### 2.1 Orientation and squares

- 8×8 board with alternating light and dark squares. Play is **only on the 32 dark squares** (1.1.2.2).
- The board must be placed so that, for each player, **the bottom-right square is dark** (1.1.2.3). It follows that the two corners on the same diagonal are also dark: top left (square 1) and bottom right (square 32). These are the "cantoni" (1.1.2.8). A board with the cantoni on the left is "badly oriented" (1.1.7.2).
  - Caution: in this respect, Italian draughts is the mirror image of English and international draughts, where the dark corner is at the bottom left. F9 says "the left down square … must always be dark": this is **wrong** for Italian draughts and must be ignored.
- Numbering (1.1.2.4): dark squares from 1 to 32, "from left to right, row by row, starting from the first dark square at the top left and ending at the last dark square at the bottom right". The board is viewed from White's side: Black is at the top (1.1.2.6 and 1.1.2.8: Black's back row is the "first rank at the top (squares 1, 2, 3 and 4)").

### 2.2 Coordinates

Row `r` = 0…7 from the top (Black's side) to the bottom (White's side). Column `c` = 0…7 from left to right, as seen by White. The dark squares are those with `r + c` even.

- From square to coordinates, for `n` = 1…32: `r = (n−1) div 4`, `c = 2·((n−1) mod 4) + (r mod 2)`.
- From coordinates to square, for a dark square: `n = 4·r + (c div 2) + 1`.

```
         c=0  c=1  c=2  c=3  c=4  c=5  c=6  c=7
  r=0     1    .    2    .    3    .    4    .      <- Black's back row
  r=1     .    5    .    6    .    7    .    8
  r=2     9    .   10    .   11    .   12    .
  r=3     .   13    .   14    .   15    .   16
  r=4    17    .   18    .   19    .   20    .
  r=5     .   21    .   22    .   23    .   24
  r=6    25    .   26    .   27    .   28    .
  r=7     .   29    .   30    .   31    .   32      <- White's back row
```
(`.` = light square, not playable)

Checks made with the definitions of 1.1.2.8, all passed: left edge 1, 9, 17, 25 (c=0); right edge 8, 16, 24, 32 (c=7); diagonal (great diagonal) 1, 5, 10, 14, 19, 23, 28, 32; parallel 4, 7, 11, 14, 18, 21, 25; biscacchi (double corner) 4–8 (Black) and 25–29 (White).

### 2.3 Neighbour table

"Up" = towards row 0, that is towards Black. SS = up-left, SD = up-right, GS = down-left, GD = down-right. "–" = off the board.

| n | SS | SD | GS | GD | | n | SS | SD | GS | GD |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | – | – | – | 5 | | 17 | – | 13 | – | 21 |
| 2 | – | – | 5 | 6 | | 18 | 13 | 14 | 21 | 22 |
| 3 | – | – | 6 | 7 | | 19 | 14 | 15 | 22 | 23 |
| 4 | – | – | 7 | 8 | | 20 | 15 | 16 | 23 | 24 |
| 5 | 1 | 2 | 9 | 10 | | 21 | 17 | 18 | 25 | 26 |
| 6 | 2 | 3 | 10 | 11 | | 22 | 18 | 19 | 26 | 27 |
| 7 | 3 | 4 | 11 | 12 | | 23 | 19 | 20 | 27 | 28 |
| 8 | 4 | – | 12 | – | | 24 | 20 | – | 28 | – |
| 9 | – | 5 | – | 13 | | 25 | – | 21 | – | 29 |
| 10 | 5 | 6 | 13 | 14 | | 26 | 21 | 22 | 29 | 30 |
| 11 | 6 | 7 | 14 | 15 | | 27 | 22 | 23 | 30 | 31 |
| 12 | 7 | 8 | 15 | 16 | | 28 | 23 | 24 | 31 | 32 |
| 13 | 9 | 10 | 17 | 18 | | 29 | 25 | 26 | – | – |
| 14 | 10 | 11 | 18 | 19 | | 30 | 26 | 27 | – | – |
| 15 | 11 | 12 | 19 | 20 | | 31 | 27 | 28 | – | – |
| 16 | 12 | – | 20 | – | | 32 | 28 | – | – | – |

A jump from `n` in direction `d` passes over `m = d(n)` and lands on `t = d(m)`. The jump exists only if both `m` and `t` are on the board.

### 2.4 Initial position and side to move

- Black: 12 men on squares 1–12. White: 12 men on squares 21–32. Squares 13–20 are empty (1.1.2.6).
- **White moves first** (1.1.3.4). Then the players alternate, one move at a time.
- White advances towards row 0 (lower numbers) and promotes on squares 1–4. Black advances towards row 7 and promotes on squares 29–32 (1.1.2.8 and 1.1.4.2).

Note: in FID competitions the first moves are assigned by drawing lots (1.1.7.1, chap. 2.2 of the Regulations). For the project only the initial position above with White to move counts.

---

## 3. Movement without capture

It applies only if the player to move has no capture available (section 5).

- **Man** (1.1.4.1): one diagonal step **forward**, to an empty neighbouring square. White: SS or SD. Black: GS or GD.
- **King** (1.1.4.8): one diagonal step forward or backward (SS, SD, GS, GD) to an empty neighbouring square. In Italian draughts the king is "short": it does not move at a distance.
- **Promotion** (1.1.4.2 and 1.1.4.5): a man that reaches the opponent's back row becomes a king at that very moment. The move ends there. The new king can move as a king only from the same player's next turn (1.1.4.7).

---

## 4. Captures

### 4.1 Who captures what

- A capture is a sequence of one or more **jumps** made by the same piece. A jump passes over an opposing piece on a diagonally neighbouring square and lands on the square right after it, which must be empty (1.1.5.1, 1.1.5.2, 1.1.5.6, 1.1.5.8).
- Man (1.1.5.3 a, b): jumps **only forward** and **only over opposing men**. **A man cannot capture a king**, at any stage of the capture.
- King (1.1.5.3 c, d): jumps in all four directions and captures both men and kings.
- One's own pieces cannot be jumped (1.1.6.2 and 1.1.6.3).
- Every jump is short: the jumped piece is on the neighbouring square and the landing is on the square right after it. There are no long-range jumps, for any piece.

### 4.2 Multiple capture

- If after a jump the capturing piece can jump again, it **must continue** (1.1.5.7 and 1.1.5.9). Stopping during a multiple capture is an irregularity (1.1.8.1, point 10).
- An opposing piece cannot be jumped more than once in the same capture. An empty square, on the other hand, can be crossed several times (1.1.6.4).
- **Starting square.** As soon as the capturing piece leaves the starting square, that square is empty: during the capture the piece may land on it, either to start again from it or to end there (see 9.2 and examples E13 and E14).
- A man can capture at most 3 pieces, because each jump takes it two rows forward.

### 4.3 When the captured pieces are removed

- By the regulations the captured pieces are removed **only when the capture is completed**, in the order of capture or in the reverse order (1.1.5.7, 1.1.5.9, 1.1.5.12).
- **For Italian draughts this rule never changes the set of legal captures.** A jump from (r, c) lands on (r±2, c±2), so all the landing squares of a capture have the same row parity as the start. The jumped squares, by contrast, have the opposite parity. It follows that a capture can never land on a square holding an already captured piece. The only other possible effect would be to jump an already captured piece again, and this is forbidden in any case (1.1.6.4); if the pieces were removed immediately, that square would be empty and the jump would not exist anyway. A generator can therefore remove the pieces immediately or at the end: the result is the same, provided it does not allow jumping the same piece twice.

### 4.4 Promotion during a capture

- A man that reaches the opponent's back row with a capture "must wait for the next move before operating as a king" (1.1.6.5). The capture **ends** at that point. The man becomes a king, but in this move it cannot make further jumps, not even backward and not even over pieces that a king could capture (example E12).
- Besides, a man on the opponent's back row would have no forward jumps anyway. The constraint prevents it from continuing as a king.
- For the purpose of the priorities (section 5) the capturing piece remains a **man**.

---

## 5. Compulsory capture and priorities

### 5.1 Definitions

A **capture sequence** S is given by:

- the capturing piece and its starting square `o`;
- the ordered list of landing squares `t1, …, tk`;
- the ordered list of captured pieces `p1, …, pk`, with `k ≥ 1`.

Every jump must respect section 4. A sequence is **complete** if the piece, in the situation reached, has no other permitted jumps. For a man, a sequence that reaches the opponent's back row is always complete (4.4).

For every complete sequence S we define:

- `N(S)` = number of captured pieces = `k`;
- `Q(S)` = 1 if the capturing piece is a king, 0 if it is a man;
- `D(S)` = number of opposing kings captured;
- `V(S)` = the string `v1 … vk` with `vi = 1` if `pi` is a king and `vi = 0` if it is a man, **in the order in which the pieces are captured**.

### 5.2 Rule

1. **Capture is compulsory** (1.1.6.1). If the player to move has at least one capture sequence, moves without capture are not legal.
2. Let C be the set of all complete sequences of all the pieces of the player to move. The legal sequences are those of C that are **maximal** according to the key

   `K(S) = ( N(S), Q(S), D(S), V(S) )`

   compared in lexicographic order: first `N`, then `Q`, then `D`, then `V`, always "larger is better". The strings `V` are compared lexicographically. When it comes to comparing them, `N` is equal, so they have the same length.

   Stated as a comparator: S **beats** T if and only if one of these conditions holds:
   - (R1, art. 1.1.6.6) `N(S) > N(T)`;
   - (R2, art. 1.1.6.7) `N(S) = N(T)` and `Q(S) > Q(T)`: with equal number one captures with the king;
   - (R3, art. 1.1.6.8) `N` and `Q` equal and `D(S) > D(T)`: with equality one captures more kings;
   - (R4, art. 1.1.6.9) `N`, `Q` and `D` equal and `V(S) > V(T)` lexicographically. That is: at the first index `i` at which the two sequences capture pieces of different type, S has a king and T a man.
   - (R5, art. 1.1.6.10) if `K(S) = K(T)`, neither of the two beats the other: **both are legal** and the choice is free.
3. A sequence is legal if no other sequence of C beats it. The legal sequences all have the same key K, the maximal one.

### 5.3 Notes on R4 (the rule "where the king is met first")

- With `N` and `D` equal, the lexicographic comparison of `V` is equivalent to this: compare the position (1, 2, …) of the **first** captured king, and the sequence in which it comes earlier wins. If those positions coincide, compare the position of the **second** king, and so on.
- Example: KKp beats KpK, because the first king is at step 1 in both and the second is at step 2 against step 3. KpK beats pKK.
- Motivation: the 2025 text speaks of "pieces of greater value" that "appear first", in the plural and "comparing the capture sequences". The Treccani entry of 1931 (F3) treats precisely the case with two kings: with "2 kings and 1 man or else 1 king, 1 man and 1 king" one must capture "on the side where the 2 kings are ahead". KKp against KpK is decided **only** by comparing the second king.
- Different interpretation in circulation: some implementations compare only the position of the first king. For example pydraughts (F8) leaves both KKp and KpK legal. Wikipedia EN (F5) and F9 say only "wherever the king occurs first" and do not deal with the second king. See 9.1. Example E8 distinguishes the two interpretations.
- R4 matters only when the capturing piece is a king, because a man does not capture kings and therefore its `V` is all zeros.

### 5.4 Other consequences (useful for tests)

- **The order of R2 and R3 does not change the result.** Only a king can capture kings, so if the maximal `D` is ≥ 1 both orders discard the sequences of the men. If the maximal `D` is 0, R3 discards nothing and R2 discards the men.
- **R1 applies to all pieces together**, not piece by piece: among all the player's sequences the absolute maximum is kept. This is confirmed by 1.1.8.1, point 9, which considers it irregular to capture a number of pieces "greater or smaller than those allowed".
- Every sequence that has maximal `N` is necessarily complete.
- **After all the rules several legal captures may remain** (R5). It can happen with different pieces of the same type, or with the same piece along different paths (example E10).

### 5.5 Move, resulting position and equivalent sequences

- A capture move takes the piece from `o` to `tk`, removes the pieces `p1…pk` and, if it is a man that has reached the opponent's back row, promotes it. Then the move passes to the opponent.
- For the project **a move is identified by the position it produces** (DESIGN.md 2.1). Two legal sequences that give the same position are the same move.
- The priorities apply to the **sequences**, not to the positions. A position P is a legal successor if there exists **at least one** legal sequence that produces it. It can happen that the same position is obtained by two paths with different keys, for example the same loop travelled in the two directions. In that case the better path counts: it is the one the regulations require to be played (1.1.6.9), but the resulting position is the same. Example E13.
- The FID transcription must indicate the actual path (1.1.12.2 d). For the project the position is enough.

---

## 6. End of the game

### 6.1 Win and loss (1.1.9.2)

A player wins when the opponent:

1. resigns;
2. "has no possibility, it being his turn to move, of making any move";
3. "has no more pieces";
4. runs out of time;
5. is declared lost by the arbiter for refusing the regulations.

For the project only points 2 and 3 count. **The side to move that has no legal moves loses.** Point 3 is included in 2: a player without pieces has no moves. In practice this situation arises on the opponent's turn, right after the capture that removed the last piece.

### 6.2 Draw according to the official regulations (1.1.9.3, 1.1.10, 1.1.11)

The game is drawn:

1. by agreement between the players;
2. when the same position is repeated for the third time "with the move belonging to the same player all three times". It applies in the cases in which transcription of the game is compulsory; the check may be requested by a player or imposed by the arbiter. The three repetitions need not be consecutive;
3. when the arbiter present at the table verifies with certainty the third repetition, under the same conditions;
4. when the **move count** (1.1.10) is closed with a drawn outcome:
   - it requires **at least one king per side** (1.1.10.1);
   - it is requested by a player or imposed by the arbiter; counting starts from the player to move (1.1.10.2 and 1.1.10.3);
   - it is a draw if, after **40 king moves for each player**, the number of pieces has not changed (1.1.10.4);
   - if in the meantime a man of either colour is moved, or the number of pieces changes, the count is reset. If the conditions still hold, it starts again from scratch (1.1.10.5);
   - in promotional tournaments the arbiter may reduce the limit down to 5 moves in cases of evident equality (1.1.11).

In the previous version (F2) there was no draw by repetition. The 40 moves were counted for "the counted player" and the minimum in promotional tournaments was 10. Today F1 applies.

**For the project** (DESIGN.md 2.1) these rules do not enter the theoretical value: an infinite game is a draw. I include them only for completeness.

---

## 7. Notation and formats

### 7.1 FID notation (1.1.12.2 and 1.1.13)

- Simple move: starting square, hyphen, arrival square. Example: `21-17`.
- Simple capture: `a x b`. Example: `22x13`.
- Multiple capture: `a x z`, that is start and arrival, if the path is not ambiguous (short notation). Otherwise all the squares touched are written, `a x b x c x …` (extended notation).
- Other signs: `!`, `!!`, `?`, `??`, `?!`, `!?`, `*` (forced move), `+` (win), `=` (draw), `a.l.` (capture at choice with the same consequences).

In this document captures are always written in extended notation.

### 7.2 Kingsrow and CheckerBoard

- **Numbering and colours: they coincide with the FID convention.** The evidence:
  - the openings of the Kingsrow book (`papers/gil_ital_book.txt`) start with the White moves `21-17`, `21-18`, `22-18`, `22-19`, `23-19`, `23-20`, `24-20`. They are exactly the 7 legal moves of the FID initial position (example E1);
  - in the 5127 FEN positions published by Gilbert (F7) there is **no** white man on squares 1–4 and **no** black man on squares 29–32. By contrast, there are 2923 white men on squares 29–32 and 1490 black men on squares 1–4. This is consistent only with White promoting on 1–4, as in the FID numbering.
- The PDN standard (F6) encodes Italian draughts as `GameType "22,W,8,8,N2,1"`: White starts, 8×8 board, numeric numbering with square 1 at the top left, bottom-left corner not playable. It is consistent with the FID numbering.
- On Gilbert's opening book page, captures are also written with a hyphen. Example: `21-18 11-14 18-11`, where `18-11` captures the man on 14. I have not checked the format of captures in the PDN files produced by CheckerBoard (9.6).

### 7.3 CheckerBoard / Kingsrow FEN

Format observed in Gilbert's files:

```
[FEN "<side to move>:W<white list>:B<black list>"]
```

- `<side to move>` is `W` or `B` and indicates the side to move (W = White, B = Black, as in the FID).
- Each list contains square numbers (FID numbering) separated by commas. A number preceded by `K` is a king. Example: `[FEN "W:WK12:BK4,K3"]` = white king on 12, black kings on 4 and 3, White to move.
- In the file `ItalianHighestMtc.txt` every FEN ends with a full stop before the quotation marks (`"B:WK32:BK1."`). In `highest_dtw_italian.txt` there is no full stop. A reader must accept both forms.
- The lists in the files are sorted by increasing square number. I did not find any FEN with an empty list.
- Initial position: `W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12`.

---

## 8. Solved examples (test cases)

Conventions:

- **The square lists are normative.** The diagrams serve only as a visual aid.
- In the diagrams: `w` = white man, `W` = white king, `b` = black man, `B` = black king, `-` = empty dark square, `.` = light square. Row 0 is at the top.
- Captures are written in extended notation, with the captured pieces in the order of capture. "Legal" is the **complete** list of legal moves.
- All moves were derived by hand, trying all the jumps from every square and checking them twice with table 2.3.

### E1. Initial position (simple moves)

White: men 21–32. Black: men 1–12. White to move.
FEN `W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12`

No capture possible. Only the men of row 5 can move.
**Legal (7):** `21-17`, `21-18`, `22-18`, `22-19`, `23-19`, `23-20`, `24-20`.

### E2. Simple moves of man and king, promotion with a simple move

White: men 7, 28; king 14. Black: man 1. White to move.
FEN `W:W7,K14,28:B1`
```
b . - . - . - .
. - . - . w . -
- . - . - . - .
. - . W . - . -
- . - . - . - .
. - . - . - . -
- . - . - . w .
. - . - . - . -
```
No capture. **Legal (8):** `7-3` (promotes), `7-4` (promotes), `14-10`, `14-11`, `14-18`, `14-19`, `28-23`, `28-24`.
The king also moves backward (`14-18`, `14-19`). The men move only forward.

### E3. Multiple capture by a man and the number rule

White: man 29. Black: men 10, 18, 19, 26. White to move.
FEN `W:W29:B10,18,19,26`
```
- . - . - . - .
. - . - . - . -
- . b . - . - .
. - . - . - . -
- . b . b . - .
. - . - . - . -
- . b . - . - .
. w . - . - . -
```
Complete sequences: `29x22x13x6` (captures 26, 18, 10; N=3) and `29x22x15` (captures 26, 19; N=2).
**Legal (1):** `29x22x13x6`.

### E4. R1: number prevails over capturing with the king (diagram of F1, 1.1.6.6)

White: man 31; king 21. Black: men 10, 18, 27. White to move.
FEN `W:WK21,31:B10,18,27`
```
- . - . - . - .
. - . - . - . -
- . b . - . - .
. - . - . - . -
- . b . - . - .
. W . - . - . -
- . - . b . - .
. - . - . w . -
```
Complete sequences:
- man: `31x22x13x6` (27, 18, 10), N=3;
- king: `21x14x5` (18, 10), N=2.

**Legal (1):** `31x22x13x6`. Even though the king has a capture, number wins.

### E5. R2: with equal number one captures with the king (diagram of F1, 1.1.6.7)

White: man 31; king 23. Black: men 19, 26, 27. White to move.
FEN `W:WK23,31:B19,26,27`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . - . b . - .
. - . - . W . -
- . b . b . - .
. - . - . w . -
```
Complete sequences:
- man: `31x22x15` (27, 19), N=2;
- king: `23x30x21` (27, 26), N=2;
- king: `23x14` (19), N=1.

**Legal (1):** `23x30x21`.

### E6. R3: with equality one captures the king (diagram of F1, 1.1.6.8)

White: king 23. Black: man 19; king 28. White to move.
FEN `W:WK23:B19,K28`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . - . b . - .
. - . - . W . -
- . - . - . B .
. - . - . - . -
```
Sequences: `23x14` (19, man) and `23x32` (28, king). Both have N=1 and Q=1; D is 0 and 1.
**Legal (1):** `23x32`.

### E7. R4: the king met first (diagram of F1, 1.1.6.9)

White: king 30. Black: men 10, 12, 18, 27; kings 20, 26. White to move.
FEN `W:WK30:B10,12,18,K20,K26,27`
```
- . - . - . - .
. - . - . - . -
- . b . - . b .
. - . - . - . -
- . b . - . B .
. - . - . - . -
- . B . b . - .
. - . W . - . -
```
Complete sequences:
- A = `30x21x14x5`: captures 26 (king), 18, 10. V = 100;
- B = `30x23x16x7`: captures 27, 20 (king), 12. V = 010.

Both have N=3, Q=1, D=1. A wins because 100 > 010.
**Legal (1):** `30x21x14x5`.

### E8. R4 with two kings: the second is compared too (Treccani case "where the 2 kings are ahead")

White: king 30. Black: men 10, 20; kings 12, 18, 26, 27. White to move.
FEN `W:WK30:B10,K12,K18,20,K26,K27`
```
- . - . - . - .
. - . - . - . -
- . b . - . B .
. - . - . - . -
- . B . - . b .
. - . - . - . -
- . B . B . - .
. - . W . - . -
```
Complete sequences:
- A = `30x21x14x5`: captures 26 (king), 18 (king), 10. V = 110;
- B = `30x23x16x7`: captures 27 (king), 20, 12 (king). V = 101.

Both have N=3, Q=1, D=2, and the first king is at step 1 in both.
**Legal according to this document (1):** `30x21x14x5`.
With the interpretation "only the first king counts" (pydraughts) both would be legal. This example is the test that separates the two interpretations (9.1).

### E9. R3 before R4: more kings count more than one king met first

White: king 30. Black: men 12, 20, 26; kings 10, 18, 27. White to move.
FEN `W:WK30:BK10,12,K18,20,26,K27`
```
- . - . - . - .
. - . - . - . -
- . B . - . b .
. - . - . - . -
- . B . - . b .
. - . - . - . -
- . b . B . - .
. - . W . - . -
```
Complete sequences:
- A = `30x21x14x5`: captures 26, 18 (king), 10 (king). D = 2, V = 011;
- B = `30x23x16x7`: captures 27 (king), 20, 12. D = 1, V = 100.

A wins by R3, even though B captures a king at the first step.
**Legal (1):** `30x21x14x5`.

### E10. R5: after all the rules the free choice remains (diagram of F1, 1.1.6.10)

White: king 31. Black: men 18, 20; kings 27, 28. White to move.
FEN `W:WK31:B18,20,K27,K28`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . b . - . b .
. - . - . - . -
- . - . B . B .
. - . - . W . -
```
Complete sequences: `31x22x13` (27 king, 18) and `31x24x15` (28 king, 20). Both have K = (2, 1, 1, 10).
**Legal (2):** `31x22x13`, `31x24x15`.

### E11. The man cannot capture the king

White: man 22. Black: king 18.
FEN (White to move) `W:W22:BK18`
```
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . B . - . - .
. - . w . - . -
- . - . - . - .
. - . - . - . -
```
- **E11a, White to move.** The man on 22 cannot jump the king on 18, even though square 13 is empty. There are no captures, so the simple moves apply. Square 18 is occupied.
  **Legal (1):** `22-19`.
- **E11b, same position but Black to move** (FEN `B:W22:BK18`). The black king captures backward, and capture is compulsory.
  **Legal (1):** `18x27`.

### E12. Promotion during a capture: the capture ends

White: man 10. Black: men 6, 7. White to move.
FEN `W:W10:B6,7`
```
- . - . - . - .
. - . b . b . -
- . w . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
- . - . - . - .
. - . - . - . -
```
`10x3` captures 6 and arrives on Black's back row. The man becomes a king and the capture ends. As a king it could jump 7 and land on 12, but it cannot do so on this move (1.1.6.5).
**Legal (1):** `10x3`. Resulting position: `B:WK3:B7`.

### E13. King capture that returns to the starting square; same position from two paths

White: king 27. Black: men 1, 14, 15, 22; king 23. White to move.
FEN `W:WK27:B1,14,15,22,K23`
```
b . - . - . - .
. - . - . - . -
- . - . - . - .
. - . b . b . -
- . - . - . - .
. - . b . B . -
- . - . W . - .
. - . - . - . -
```
Complete sequences with 4 captures, which is the maximum:
- P1 = `27x20x11x18x27`: captures 23 (king), 15, 14, 22. V = 1000;
- P2 = `27x18x11x20x27`: captures 22, 14, 15, 23 (king). V = 0001.

They are the same loop traversed in opposite directions. The path that must be played is P1 (R4), but both give the same resulting position: a white king on 27, with only the black man on 1 remaining.
**Legal successors (1 position):** `B:WK27:B1`, with path `27x20x11x18x27`.
Typical error to catch: a generator that keeps the starting square occupied finds only 3-piece captures, for example `27x20x11x18`.

### E14. King capture that passes through the starting square and continues

White: king 22. Black: men 4, 10, 11, 18, 19, 26. White to move.
FEN `W:WK22:B4,10,11,18,19,26`
```
- . - . - . b .
. - . - . - . -
- . b . b . - .
. - . - . - . -
- . b . b . - .
. - . W . - . -
- . b . - . - .
. - . - . - . -
```
Complete sequences:
- `22x29` (26): N=1;
- T1 = `22x13x6x15x22x29`: captures 18, 10, 11, 19, 26. N=5;
- T2 = `22x15x6x13x22x29`: captures 19, 11, 10, 18, 26. N=5.

T1 and T2 have the same key and give the same position.
**Legal successors (1 position):** `B:WK29:B4`.

### E15. No legal move: the side to move loses

- **E15a.** White: man 30. Black: kings 26, 27. White to move. FEN `W:W30:BK26,K27`
  ```
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . - . - . -
  - . B . B . - .
  . - . w . - . -
  ```
  Squares 21 and 23 are empty, but the man cannot capture kings and the two squares ahead are occupied. **Legal: none.** White loses.
- **E15b.** White: man 29. Black: men 22, 25, 26. White to move. FEN `W:W29:B22,25,26`
  ```
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . - . - . -
  - . - . - . - .
  . - . b . - . -
  b . b . - . - .
  . w . - . - . -
  ```
  Jumping 25 would go off the board. Jumping 26 would land on 22, which is occupied. **Legal: none.** White loses.

### E16. Multiple capture by Black ("forward" direction downwards)

White: men 14, 15, 23. Black: man 11. Black to move.
FEN `B:W14,15,23:B11`
```
- . - . - . - .
. - . - . - . -
- . - . b . - .
. - . w . w . -
- . - . - . - .
. - . - . w . -
- . - . - . - .
. - . - . - . -
```
Complete sequences: `11x18` (14), N=1; `11x20x27` (15, 23), N=2.
**Legal (1):** `11x20x27`.

---

## 9. Ambiguities and points to be checked

### 9.1 R4 with more than one king (open: the comparison with Kingsrow decides)

The FID 2025 text does not formally define the comparison between sequences that have more than one king.

- **Choice of this document:** lexicographic comparison of V (5.2, R4). It is supported by the plural of the 2025 text and by the explicit case of Treccani 1931 (F3: KKp prevails over KpK).
- **Alternative:** only the index of the first king is compared. This is what pydraughts does (F8, lines 538–562, checked on the code). Wikipedia EN and F9 say only "wherever the king occurs first" and exclude neither reading.
- How Kingsrow handles the case is **not documented** in any source I found. Example E8 is the test that separates the two rules: it must be checked with Kingsrow, for example by loading the FEN in CheckerBoard or with the exhaustive comparison on the database (phase 2). If Kingsrow used the other rule, the database would answer for a slightly different game: this must be settled before using it as a trusted base.

### 9.2 Starting square empty during the capture

The FID requires the landing squares to be "empty" (1.1.5.6–1.1.5.9) and allows "passing several times over the same empty square" (1.1.6.4). It does not say explicitly that the starting square becomes empty as soon as the piece leaves it. This document treats it as empty: the piece is no longer there, and this is also the convention in the implementations I have seen. Examples E13 and E14. To be confirmed with Kingsrow.

### 9.3 Identity of moves

The FID does not define when two captures are "the same move". It distinguishes the paths only for the transcription (1.1.12.2 d) and for the obligation to play the right path (1.1.6.9). For the theoretical value only the resulting position counts (5.5). However, the priorities must be applied to the sequences **before** grouping by position.

### 9.4 Meaning of "pieces of greater value" in 1.1.6.8

It is read as "more kings captured". With an equal number of captured pieces, maximising the total value is equivalent to maximising the number of kings. Wikipedia EN says "the greatest number of kings possible". I see no real ambiguity.

### 9.5 Rule of R1 "with the piece that has the greatest number"

It is read as the maximum over all the sequences of all the pieces, not "one chooses the piece and then any of its sequences". It is supported by 1.1.8.1, point 9, and by Treccani ("capture the greatest number of pieces with the greater piece").

### 9.6 Kingsrow and CheckerBoard formats

- That numbering and colours match the FID convention is supported by strong evidence (7.2), though not by explicit CheckerBoard documentation. It should be confirmed in phase 2 with a few known positions.
- I have not checked how CheckerBoard writes multiple captures in PDN (only start and end squares, or all squares visited) or whether it accepts a FEN with an empty list.
- I have not read the formal definition of FEN in the PDN 3.0 standard, only the GameType page. The format in 7.3 is the one observed in the files.

### 9.7 Secondary sources in disagreement with the FID (not to be followed)

- F9 says that the dark corner is at the bottom left: this is wrong (see 2.1).
- Wikipedia IT gives 1936 as the year of abolition of the "soffio" (huffing), other sources 1934. This is irrelevant to the project: capture is compulsory and the "soffio" does not exist in the current regulations.

### 9.8 Draw rules

The regulations in force (F1) and the previous ones (F2) differ on repetition and move count (6.2). For the project it is irrelevant (DESIGN.md 2.1).
