# Database coherence scan — specification

Status: version 1, phase 3 of `docs/DESIGN.md`. Date: 2026-11-13.

> Note of 2026-11-23. The scan that was actually run used the fast engine (4.4), which reads the database through its own path and tests captures and simple moves on bit masks, not the checker's `foglia` (leaf) function described in 1.1. What was compared between the two, and how, is written in `docs/verification/VERIFICATION_GUIDE.md` 3.8 and in `docs/audit/AUDIT_3_DATABASE.md` (B2 and Follow-up). The rest of this document is left as it was.

This scan discharges the premise `PREMESSA COERENZA <type> <digest> obiettivo <X>` ("coherence premise <type> <digest> goal <X>") of `docs/CERTIFICATE_SPEC.md` 3.4, the only premise through which the final proof (two NON_PERDE ("does not lose") certificates) uses the Kingsrow database. It is part of the trusted base (DESIGN 2.4). It also answers an open question: do our rules and the Kingsrow database describe the same game?

Implementation: `verify/` (subcommand `dama_verify scansione`, files `src/scan_*.cpp`, `include/dama_verify/scan.hpp`). Results: `docs/COHERENCE_SCAN_RESULTS.md`.

Conventions: those of CERTIFICATE_SPEC 0. W = White, B = Black, X a player, Y their opponent. Values V/P/S for the side to move: **V = win (vittoria), P = draw (patta), S = loss (sconfitta)** (P does not mean "perde", "loses").

---

## 1. The statement

### 1.1 Objects

- **Positions**: the valid positions of `dv::validate` (DESIGN 2.1). `|q|` is the number of pieces of q, `tratto(q)` the side to move.
- **Moves**: `succ(q)` = `Instance::successors` of the draughts instance of `verify/` (`make_dama_instance`, `cert_dama.cpp`), that is `dv::Generator::successors`, the trusted generator. No other source of moves enters the trusted path.

  *Change (2026-11-13).* The source of moves of the trusted path is **a single module**, the generator of `verify/` (`src/movegen.cpp`, interface `include/dama_verify/rules.hpp`), which contains two writings of parts of REGOLE.md, side by side:
  - `dv::Generator::successors` (with `complete_capture_sequences`, `keep_legal`, `apply_capture`, `append_quiet_moves`): the literal writing of REGOLE 3–5 on `Position`;
  - the functions on masks (`dv::Masks`, the three masks of the 13-byte key): `has_capture(q, lato)`, the first jump of REGOLE 4.1, and `quiet_moves(q)` / `has_quiet_move(q)`, the moves of REGOLE 3.

  The fast engine (section 4.4) uses: `succ(q)` = `quiet_moves(q)` if `has_capture(q, tratto(q))` is false, `Generator::successors(q)` otherwise; "the side to move has a capture" and "the other side would have a capture" (steps 2 and 3 of CERTIFICATE_SPEC 3.3) = `has_capture`; `succ(q) = ∅` ⇔ no capture and no simple move. The reference uses only `Generator::successors` (and `complete_capture_sequences` in the `foglia` (leaf) predicate). That the two writings give the same thing — `has_capture(q, X) ⇔ complete_capture_sequences(q con X al tratto) ≠ ∅`; without a capture, `quiet_moves(q) = Generator::successors(q)` as sets, without repetitions — is (i) the argument written at the head of the "positions as masks" section of `movegen.cpp` (the same conditions as `can_jump` for the first jump and as `append_quiet_moves`, on the same neighbour table), (ii) an exhaustive test on every position with 1–4 pieces of every material, both sides to move (14.7 million valid positions; 5 pieces on the cluster) and on random positions from 2 to 24 pieces (2 million in `ctest`, 50 million on the cluster): CTest `movegen_masks_symmetry`; (iii) the comparison with the two independent generators (`core/`, `ref/`) of `scripts/confronta.py`: the command `dama_verify maschere <fen>` prints the two captures and the simple moves, and the script compares them with the sets of successors on which the three implementations agree (a capture is a successor with fewer pieces; the other side's capture is read from the successors of the same position with the other side to move). The set `succ(q)` printed by `dama_verify succ` does not change (it is always printed by `Generator::successors`).
- **Classification** κ(q), in the order of the checker (CERTIFICATE_SPEC 1.1, 3.3, decision D3):
  - `SM` (senza mosse, "no moves") if `succ(q) = ∅`: the rule decides, the side to move loses, the database is not consulted;
  - `F(v)` (valid leaf) if `succ(q) ≠ ∅` and `foglia(q) = FOGLIA(v, ·)`;
  - `NF` (non-leaf) otherwise.

  `foglia(q)` is **the same function as the checker's**: `Instance::leaf` of the instance returned by `cert::make_dama_instance`, that is `DamaInstance::leaf` of `verify/src/cert_dama.cpp` (steps 2–6 of CERTIFICATE_SPEC 3.3), on top of the reader `cert::open_kingsrow2` (adapter `cert_kingsrow2.cpp` on `egdb_raw/`). Step 1 (`succ(q) ≠ ∅` before consulting the oracle) is done by the scan exactly as in `Checker::check_record`: the successors are generated, and only if they are not empty is `leaf` called. The function `classify` of `scan_core.cpp` does this and nothing else.
- **Labels**: for κ(q) = `F(v)`, `non_perde_X(q)` as in CERTIFICATE_SPEC 1.4. **L_X** = { q : κ(q) = `F(v)` and `non_perde_X(q)` }. **L_X^{≤N}** = { q ∈ L_X : |q| ≤ N }.

### 1.2 Lemma 1 (material does not grow)

For every s ∈ succ(q): the number of white pieces of s is at most that of q, and the same for black; hence |s| ≤ |q|.

*Proof.* REGOLE 3–5: a move without capture moves one piece (and may promote it: the number of pieces of the colour stays the same); a capture moves one piece and removes opposing pieces. No move adds pieces. ∎

Hence the set R(q) of positions reachable from q is finite and contained in the positions with at most as many pieces per colour as q has.

### 1.3 Expansion graph and fixed point

For s with κ(s) = `NF`:

- **U(s)** is the smallest set that contains s and, for every u ∈ U(s) and t ∈ succ(u) with κ(t) = `NF`, contains t. It is finite (U(s) ⊆ R(s)).
- The **expansion graph H(s)** has as internal nodes U(s) and as terminal nodes the successors of nodes of U(s) that are not in U(s), that is those with κ ∈ {`SM`, `F(v)`}.
- For a player X and a set Z ⊆ U(s), a node t is **good with respect to Z** if:
  - κ(t) = `SM` and `tratto(t) ≠ X` (Y is to move with no moves);
  - κ(t) = `F(v)` and `non_perde_X(t)` (database label, read with the same function as the checker);
  - κ(t) = `NF` and t ∈ Z.
- **Φ_X(Z)** = { u ∈ U(s) : (tratto(u) = X and at least one t ∈ succ(u) is good with respect to Z) or (tratto(u) = Y and every t ∈ succ(u) is good with respect to Z) }.
- Φ_X is monotone on the finite lattice of subsets of U(s). **Z_X(s)** is its **greatest fixed point** (the union of all Z with Z ⊆ Φ_X(Z)).
- **NL_X(s)** ⇔ s ∈ Z_X(s).

The greatest fixed point is the right one for "X does not lose": an infinite game is a draw (DESIGN 2.1), so a cycle among excluded positions from which the opponent cannot exit towards a loss of X must be accepted. A least fixed point would reject it. Cycles among `NF` positions really exist: quiet moves between positions in which the other player would have a capture (CERTIFICATE_SPEC 3.3 step 3), without anyone being forced to capture. The `NF` positions of U(s) all have moves (by definition of `NF`), so none is terminal by rule.

**Lemma 2 (locality).** If u ∈ U(s), then U(u) ⊆ U(s) and Z_X(u) = Z_X(s) ∩ U(u).

*Proof.* U(u) ⊆ U(s) by minimality. U(u) is forward-closed inside U(s): the successors of a node of U(u) are in U(u) or are terminal. Hence the condition of Φ_X for a node of U(u) depends only on Z ∩ U(u). (⊇) Z_X(s) ∩ U(u) is a post-fixed point of Φ_X on U(u), so it is contained in Z_X(u). (⊆) Z_X(s) ∪ Z_X(u) is a post-fixed point of Φ_X on U(s) (every node of Z_X(u) satisfies its condition with good with respect to Z_X(u), hence also with respect to the union, by monotonicity), so Z_X(u) ⊆ Z_X(s). ∎

Lemma 2 says that NL_X(u) does not depend on which expansion met u. This is why the results can be **memoized** and reused across different leaves and different threads (2.4).

### 1.4 The per-position check

For every q ∈ L_X the condition **C_X(q)** is: calling **ok_X(s)**, for s ∈ succ(q),

- κ(s) = `SM`: `tratto(s) ≠ X`;
- κ(s) = `F(v)`: `non_perde_X(s)`;
- κ(s) = `NF`: NL_X(s);

it holds that
- if `tratto(q) = X`: there exists s ∈ succ(q) with ok_X(s);
- if `tratto(q) = Y`: ok_X(s) for every s ∈ succ(q).

(`succ(q) ≠ ∅` is already guaranteed by κ(q) = `F(v)`.)

### 1.5 Theorem

**Hypotheses.**

- (H1) The generator of `verify/` implements the rules of `docs/REGOLE.md` (trusted base, DESIGN 2.4). *Change (2026-11-13):* "the generator" is the module `movegen.cpp` of 1.1: `Generator::successors` and the functions on masks `has_capture`, `quiet_moves`, `has_quiet_move`, with the cross-checks listed in 1.1.
- (H2) `foglia` is the predicate of the certificate checker, on the same reader: same function (1.1) and same database identity (`kingsrow2 <digest of the manifest>`), on a folder on which `egdb_tool verifica` has passed (CRC and full decoding, `egdb_raw/README.md`).
- (H3) The enumeration is complete: every valid position q with 1–5 pieces per colour and |q| ≤ N appears in the scan (section 4).
- (H4) For every X and every q ∈ L_X^{≤N} the check C_X(q) has been executed and holds, that is every slice report with at most N pieces is `COMPLETA` ("complete") with `violazioni W 0 B 0` ("violations") (section 5).

**Statement.** Under (H1)–(H4), for each player X there exists a set S_X ⊇ L_X^{≤N} closed in the sense of DESIGN 2.2 **without using the database** (only the cases "X to move and one move leads into S_X" and "Y to move and all moves lead into S_X, even none"). Hence from every position of L_X^{≤N} player X has a strategy that avoids defeat: **every valid leaf with at most N pieces labelled "X does not lose" is not lost for X.**

*Proof.* Let

- W_X = { u : κ(u) = `NF`, |u| ≤ N, NL_X(u) };
- E_X = { u : κ(u) = `SM`, `tratto(u) ≠ X`, |u| ≤ N } (Y to move with no moves);
- S_X = L_X^{≤N} ∪ W_X ∪ E_X.

We show that every u ∈ S_X satisfies the closure condition.

1. u ∈ L_X^{≤N}. C_X(u) holds. For s ∈ succ(u) we have |s| ≤ N (lemma 1), and ok_X(s) implies s ∈ S_X: if κ(s) = `SM`, s ∈ E_X; if `F(v)`, s ∈ L_X^{≤N}; if `NF`, s ∈ Z_X(s), that is s ∈ W_X. Hence if X is to move there is a successor in S_X (and `succ(u) ≠ ∅`), if Y is to move all successors are in S_X.
2. u ∈ W_X. u ∈ Z_X(u) = Φ_X(Z_X(u)). A successor t good with respect to Z_X(u) is in S_X: if `SM` or `F` as in point 1; if `NF`, t ∈ Z_X(u) ∩ U(t) = Z_X(t) (lemma 2), hence t ∈ W_X. The condition of Φ_X gives closure; if X is to move, `succ(u) ≠ ∅` because κ(u) = `NF`.
3. u ∈ E_X: Y is to move and has no moves; the condition on "all moves" is vacuous.

Strategy of X: from a position of S_X in which X is to move, play a move that stays in S_X. By points 1–3 the game stays in S_X whatever Y plays, and X is never to move without moves (every node of S_X in which X is to move has successors). A finite game ends with a player to move without moves, who is therefore Y; an infinite game is a draw. ∎

**Corollary (use in the proof).** In CERTIFICATE_SPEC 2.4 and 4.3, the "non-defeat strategy guaranteed by the coherence premise" in a NON_PERDE `foglia` with at most N pieces is the strategy of S_X: X, having reached a leaf, stops following the certificate and stays in S_X. S_X is closed on its own, so there is no need to return to the certificate. `PREMESSA COERENZA kingsrow2 <h> obiettivo X` is discharged for all leaves of the database identified by h if N is the maximum number of pieces of that database (8 for files 2–8, 10 for the complete database): see 5.5.

### 1.6 What the scan does not prove

- It does not prove that the V/S labels are true wins and losses (DESIGN 2.5). It is not needed: the proof uses only "X does not lose" (CERTIFICATE_SPEC 3.4, D6).
- It does not prove that the database is complete: a draw labelled as a win for one of the two takes away the other's "does not lose" leaf, but makes nothing false (2.5).
- It does not use colour symmetry: the two orientations of each material and the two sides to move are scanned separately (DESIGN 4.3, CERTIFICATE_SPEC D15). *Change (2026-11-13):* this is still the default mode; with the option `esegui --simmetria` the scan can derive the report of a slice from that of the mirror slice, under the hypotheses of lemma 3 (1.7), and the reports say which ones are derived.

### 1.7 Colour symmetry (optional) — *Change (2026-11-13)*

**T.** For a position q, T(q) is q rotated by 180° (square n goes to 33 − n) with the colours of the pieces swapped (white man ↔ black man, white king ↔ black king) and the side to move swapped (DESIGN 4.3). T(T(q)) = q. T maps a valid position to a valid one (a white man on 1–4 becomes a black man on 29–32) and maps the positions of material M = (wm, wk, bm, bk) with X to move to the positions of M' = (bm, bk, wm, wk) with X̄ (the other player) to move: it is a bijection between the two. On masks T is the reversal of the 32 bits (bit i → bit 31 − i) with white and black swapped, in the bit order of `verify/` as in that of `egdb_raw` (EGDB_FORMAT 3.1: square n is bit 4r + (3 − c), and 33 − n has r' = 7 − r, c' = 3 − c, that is bit 31 − (4r + 3 − c)).

**Hypotheses.**

- (S1) `succ(T(q)) = T(succ(q))` for every valid position q, as sets, where `succ` is that of 1.1 (both `Generator::successors` and the functions on masks); and `has_capture(T(q), X̄) = has_capture(q, X)`.
- (S2) The reader: `copre(M', X̄) = copre(M, X)` and, for covered q, `valore(T(q)) = valore(q)` (the value is for the side to move).

**Lemma 3.** Under (S1)–(S2), for every valid position q:

(a) κ(T(q)) = κ(q): same type, same value, same reason;
(b) if κ(q) = `NF`: U(T(q)) = T(U(q)), H(T(q)) = T(H(q)), NL_X̄(T(q)) ⇔ NL_X(q) for X = W, B, and the exact value of 3.2 (for the side to move) is the same;
(c) if κ(q) = `F(v)`: `non_perde_X̄(T(q)) ⇔ non_perde_X(q)`, C_X̄(T(q)) ⇔ C_X(q), and the recomputed value of 3.1 is the same.

*Proof.* (a) κ is computed from: `succ(q) = ∅` (invariant by (S1)); capture by the side to move and capture by the other side (S1: `has_capture` swaps the sides as T swaps the side to move); "a colour without pieces" (T swaps the colours, the disjunction is invariant); `copre` and `valore` (S2). (b) U is defined by `succ` and κ, which commute with T; for Z ⊆ U(q), a node t is good for X with respect to Z if and only if T(t) is good for X̄ with respect to T(Z): for `SM`, `tratto(T(t)) ≠ X̄` ⇔ `tratto(t) ≠ X`; for `F(v)`, `non_perde_X̄(T(t)) ⇔ non_perde_X(t)` because v is the same and the side to move is swapped (CERTIFICATE_SPEC 1.4 depends only on the side to move and on v); for `NF`, t ∈ Z ⇔ T(t) ∈ T(Z). Hence Φ_X̄(T(Z)) = T(Φ_X(Z)) and the greatest fixed points correspond; the same for the attractors of 3.2, hence for the exact value. (c) From the definitions of 1.4 and 3.1 with (a), (b) and `succ(T(q)) = T(succ(q))`. ∎

**What follows for the reports.** Mirror pair M ≠ M' (M scanned, M' derived, mode `coppia` ("pair")):

| field of M' | from M |
|---|---|
| `posizioni`, `senza_mosse`, `foglie`, `escluse_*` | the same numbers with W and B swapped (the positions of M' with White to move are the T-images of those of M with Black to move) |
| `attese` | recomputed with the database formula (4.3); they must be those of M swapped, and the count is rechecked |
| `valori_W`, `valori_B` | `valori_B` and `valori_W` of M (the value is for the side to move) |
| `etichette_non_perde`, `violazioni` | those of M with W and B swapped (lemma 3 (c)) |
| `discordanze_normativa` | the same number |
| `collocazioni`, `collocazioni_non_valide`, `errori_indice` | the same (T is a bijection between placements, valid with valid; the enumeration of M covers M' through T, see (H3) below) |
| `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4` | **not derived** (the alternative reading of R4 is not trusted and its symmetry is not stated): symmetry requires the diagnostic to be off and these fields are 0, as with the diagnostic off (5.1 (b)) |
| `espansioni_*`, `secondi`, `thread`, `eseguibile` | statistics and identity, copied |
| example lines | `violazione X̄ T(q) v` for every `violazione X q v` of M, `discordanza normativa T(q) v r` for every `discordanza normativa q v r`; **in the order of M'** (own index of T(q) in M', side to move): the scan of M keeps for every event also the mirror line with its key in M', and the report of M' gives the first `--esempi` in that order, exactly the lines of a scan of M' |
| `origine derivata <M> <digest of the report of M>` | extra line, only in derived reports (5.1) |

Self-mirror slice M = M' (wm = bm, wk = bk; for example 2222, 3232, 2323; mode `meta` ("half")): T maps the positions with White to move to those with Black to move of the same slice. Only White to move is scanned; for Black: `posizioni`, `senza_mosse`, `foglie`, `escluse_*`, `valori` equal to those of White; `etichette_non_perde W` = `etichette_non_perde B` = (sum of the two over the scanned half), the same for `violazioni`; `discordanze_normativa` and `errori_indice` double; the example lines are those of the events of the scanned half and of their T-images, together, in the order of 5.1; line `origine derivata_meta B`.

**Why the theorem stays true.** (H3) for M': every position of M' is T of a position of M, enumerated in the scan of M (for the derived half of a self-mirror slice: T of a position of the scanned half). (H4) for M': for q' ∈ L_X ∩ M', T(q') ∈ L_X̄ ∩ M and C_X̄(T(q')) has been executed and holds (violations 0), hence C_X(q') holds by lemma 3 (c). Hence the statement of 1.5 holds with (H4) read as follows: every slice report with at most N pieces is `COMPLETA` with `violazioni W 0 B 0`, scanned or derived from a scanned report with lemma 3, and (S1)–(S2) hold.

**Argument from the code for (S1)** (read, not only tested):

- the neighbour table (REGOLE 2.3) satisfies `neighbour(33 − n, d̄) = 33 − neighbour(n, d)` with d̄ the opposite direction (up-left ↔ down-right, up-right ↔ down-left), 0 ↔ 0: it is a property of a finite table, checked on all 128 entries (`verify_movegen_tests`, hence proved);
- `may_go`: the white man goes up (SS, SD), the black man down (GS, GD), the king everywhere: swapping colour and reversing directions one passes from one to the other; the promotion rows 1–4 (White) and 29–32 (Black) are each the image of the other (33 − n); `validate` is symmetric for the same reason;
- `PieceCaptureSearch::can_jump`: the conditions (allowed direction, neighbour and square after on the board, opposing piece not yet captured, a man does not capture a king, landing square free or the square of origin) are invariant under T; hence the complete sequences of T(q) are the T-images of those of q, and the key K = (N, Q, D, V) of REGOLE 5.1 is invariant (T preserves men and kings and the order of the captured pieces); `keep_legal` therefore selects the corresponding sequences; `apply_capture` and the grouping by resulting position commute with T;
- `append_quiet_moves`, `has_capture` and `quiet_moves` on masks: the same directions (`first_dir`, `last_dir` are `may_go`), the same table, the same promotion rows.

**Argument from the code for (S2)** (read): `egdb_raw::Database::lookup(p)` (EGDB_FORMAT 3.3, 8) normalizes: `needs_reversal(m, c)` is true if White has more pieces, or as many and more kings, or the material is self-mirror and White is to move; for a pair (p, T(p)) with M ≠ M' exactly one of the two needs the reversal (if White has more pieces in M, Black has more in M'; with equal pieces and different kings, likewise with the kings; with identical material, only the side to move counts, which T swaps), and the reversal of that one (rotation `rev32` and swap of colours, EGDB_FORMAT 3.3) gives exactly the other: hence the two read the same (normalized slice, colour, index) and give the same `Result`. The answers without a read (a colour without pieces: the side to move wins if it is the other side that has zero) and the coverage (`coverage`: same counts per side swapped, same normalized slice) are symmetric in the same way. `FastReader::locate` takes the same decisions. The `kingsrow2` adapter (V/P/S for the side to move) and the `copre` table of the fast engine do not distinguish the colours except through the material and the side to move, which T swaps together.

**What is only tested.** That the compiled code does what the argument reads: (S1) on every position with 1–4 pieces (CTest `movegen_masks_symmetry`), with 5 pieces and on 50 million random positions (cluster, `verify_movegen_tests cinque`); (S2) on every position with 2–4 pieces and on 5 million random positions up to the maximum loaded, both `Database::lookup` and `FastReader` (CTest `egdb_fast_paths_database`; on the cluster also with the complete database up to 10 pieces); the lemma as a whole: "derived report = scanned report" on every pair and every self-mirror slice up to 4 pieces (CTest `scan_engines_database`, also in units), on all 70 slices of 6 pieces and on the stored 7-piece slices (cluster, fully scanned reports compared with the derived ones), and with a fake table with symmetric lies (equal) and with an asymmetric lie (different: the test notices the difference). `riepilogo --accetta-derivate` rechecks every derived report against its source, field by field (5.3).

**Use.** The full mode stays the default until the coordinator decides otherwise. `esegui --simmetria`: self-mirror slices with mode `meta`; every pair with mode `coppia` on the member with the smaller name (if one of the two reports already exists, the other is scanned in full). `riepilogo` rejects derived reports unless it receives `--accetta-derivate`.

---

## 2. The safety check (trusted part)

### 2.1 What is computed for each leaf

For every position q of the slice with κ(q) = `F(v)` (section 4 for the enumeration):

1. `succ(q)` with the trusted generator;
2. for every s ∈ succ(q): κ(s) with `classify` (2.2); if κ(s) = `NF`, NL_W(s) and NL_B(s) with the expansion (2.3);
3. for X = W and X = B: if `non_perde_X(q)`, check C_X(q) (1.4). If it fails: **safety violation for X in q**.

The function is `check_leaf` of `scan_core.cpp`. The judgement "no moves" always comes from the rule, never from the database: `classify` returns `SM` before calling `leaf`, and a leaf always has moves.

### 2.2 Classification

`classify(inst, q)` = `inst.successors(q)`; if empty `SM`; otherwise `inst.leaf(q)` and, if it is `FOGLIA(v)`, `F(v)`, otherwise `NF` with the reason of the first failed step of CERTIFICATE_SPEC 3.3 (`presa_al_tratto`, `presa_avversaria`, `senza_pezzi`, `non_coperta`, `sconosciuto` — capture by the side to move, capture by the opponent, without pieces, not covered, unknown; `altro` ("other") only in the abstract graphs of the tests). The reasons serve only for the counts of the report. The reason is derived from the text returned by `DamaInstance::leaf`; an unrecognized text becomes `altro`, which in the real database must be 0.

The classifications of the positions of the slice under examination are computed once (phase 1) and kept in a table (one byte per placement and per side to move); the others (different material, after a promotion or a capture) are computed on the spot, with a bounded memory. Both are `classify`, only memoized: a pure function can be memoized without changing its value.

### 2.3 Expansion of excluded positions

`Expander::solve(s)` for κ(s) = `NF` (`scan_core.cpp`):

1. **Construction of H(s)** breadth-first: start from s; for every internal node generate the successors; classify each successor: `SM` and `F(v)` are terminal with their value (NL_W, NL_B from the rule or from the label); an `NF` already solved (memory, 2.4) is terminal with its result; a new `NF` becomes internal and is expanded.
2. **Greatest fixed point** for X = W and X = B: start from Z = U(s) and remove the nodes that violate the condition of Φ_X until there are none left. With counters: for a node of X the number of good successors (decremented when a successor leaves Z; the node leaves at 0); for a node of Y the number of non-good successors (the node leaves as soon as it is positive). Correctness: (a) the set that remains is a post-fixed point (no remaining node violates the condition), so it is contained in the greatest fixed point; (b) by induction on the order of removal, every removed node violates the condition with respect to a set that contains the greatest fixed point, hence (monotonicity) does not belong to it. Hence the final set is exactly Z_X(s).
3. **Explicit limit.** If U(s) exceeds `--limite-espansione` internal nodes (default 2 000 000) the scan stops with an error: the slice is `FALLITA` ("failed") with the reason, never silently truncated and never counted as checked.
4. The result of every internal node of H(s) is memoized (2.4).

**Uncovered material.** By lemma 1, every node of H(s) has for each colour at most the pieces of the leaf q from which one started: at most 5 per colour and at most |q| ≤ N in total. With N not beyond the maximum loaded, the material of every node with at least one piece per colour is covered (CERTIFICATE_SPEC 3.2, `egdb_raw` `coverage`); a node with a colour without pieces is not a leaf (step 4) and, if that colour is to move, has no moves (`SM`). More than 5 pieces per colour cannot appear starting from at most 5. If nevertheless an `NF` node with reason `non_coperta` or `sconosciuto` appeared (it does not happen up to 8 pieces: no slice has a single colour and no value is unknown, EGDB_FORMAT 0.1), it is expanded like the others (expansion with the rules is always correct, CERTIFICATE_SPEC 2.5) and counted in the `non_coperti` field of the report; it remains subject to the limit of point 3.

### 2.4 Memory of results and threads

By lemma 2 the result NL_W, NL_B (and the exact value of 3.2) of an `NF` node is the same in every expansion graph that contains it. It is kept:

- for the positions of the slice under examination, in a table shared among the threads (one byte per placement and side to move, written and read with atomic operations; two threads that solve the same node write the same byte);
- for the others, in a per-thread hash table, emptied when it is full.

A memory can forget, never be wrong. A node found in memory during the construction of H(s) becomes terminal with its exact result: the fixed point on H(s) with those terminals coincides with the one on H(s) without memory (lemma 2 applied to the memoized node).

Case handled explicitly: with the shared table, another thread may record s itself between the first lookup and the construction of the graph. Then s enters the graph as a terminal, and `solve` returns that result. (A first version returned in that case "lost for both": the error appeared only with 8 threads, 3 W violations and 2 B on a 4-piece slice, and is covered by a test, 7.)

### 2.5 The won/lost pair that is actually a draw

Example (CERTIFICATE_SPEC G04): p with White to move, only move towards q; q with Black to move, only move towards p; the database says p = S, q = V. The true value is a draw (infinite game).

- Labels "W does not lose": none (p: W to move and it is S; q: B to move and it is V). There is nothing to check for X = W.
- Labels "B does not lose": p (W to move, S) and q (B to move, V). C_B(q): B to move, the successor p is "B does not lose": holds. C_B(p): W to move, the only successor q is "B does not lose": holds.

Hence the scan accepts these labels, and the diagnostic of 3 does not flag them (the local minimax of each from the stored values of the other coincides). That is fine:

- "B does not lose" in p and q is **true** (the draw is not a loss for B): the part of the labels that the proof uses is correct.
- "W wins" in q and the missing "W does not lose" are false or incomplete, but the proof never uses a win or loss label as a terminal (CERTIFICATE_SPEC D6: `sconfitta_certificata` is always false for Kingsrow). The possible damage is only to completeness: a NON_PERDE certificate for W cannot stop in p or q and must expand.

In general: a safety violation requires a label "X does not lose" to be contradicted by the moves; an error that mistakes draws for wins of one of the two makes the labels more **cautious** for the other, not more optimistic. To discover pairs of this kind a global check is needed (full retrograde analysis, `retro/`, DESIGN 4.4), not a local one.

---

## 3. The diagnostic check (not needed for the theorem)

### 3.1 What it checks

For every leaf q with stored value v the value is recomputed from the successors:

- s with κ(s) = `SM`: S for the side to move in s;
- s with κ(s) = `F(w)`: w (stored value of s);
- s with κ(s) = `NF`: exact value on H(s) (3.2).

Recomputed value of q = the best, from the point of view of the side to move in q, among the values of the successors seen from that side (V > P > S). If it differs from v: **diagnostic discrepancy**. Discrepancies are counted and reported separately; they are not violations.

### 3.2 Exact value on the expansion graph

On H(s), with the terminals as above, for P ∈ {W, B} the **attractor** A_P is the least fixed point of

  Ψ_P(A) = { internal u : (tratto(u) = P and some successor is in A or is a terminal won by P) or (tratto(u) ≠ P and every successor is in A or is a terminal won by P) },

computed forwards with counters. Value of u: V for the side to move if u ∈ A_{tratto(u)}, S if u ∈ A_{opponent}, P otherwise (infinite game).

Duality (determinacy of finite reachability games): NL_X = complement of A_Y on every internal node. The code verifies it on every solved node: a disagreement between the greatest fixed point of 2.3 and the attractor is an internal error that stops the slice (`FALLITA`). It is a free cross-check of the two computations.

### 3.3 Relation with violations

Every safety violation is also a discrepancy. If q ∈ L_X and X is to move, C_X(q) false means that no successor is ok_X, that is (duality) each one is won by Y: the recomputation gives S, while v ∈ {V, P}. If Y is to move, a successor not ok_X is won by Y: the recomputation gives V for Y, while v ∈ {P, S}. The converse does not hold. Case by case (stored → recomputed, for the side to move): V→S, P→V, P→S, S→V are violations (respectively for the side to move, for the other, for the side to move, for the other); V→P and S→P are not. The discrepancies without violation are therefore exactly those in which the database declares a win (of the side to move or of the other) and the recomputation gives a draw: optimistic win labels, which the proof does not use (2.5).

### 3.4 What it is for

If the database and our rules describe the same game, on the stored domain the values are a fixed point of minimax with our moves: zero discrepancies. A discrepancy indicates a difference of rules, an error of the reader or of the data. The diagnostic with the alternative reading of R4 (section 6) uses the same function with another move generator.

---

## 4. Enumeration of positions

### 4.1 Slices

A **slice** is a material (white men, white kings, black men, black kings) = (wm, wk, bm, bk), **not normalized**, with both sides to move. All slices with 1–5 pieces per colour are scanned: the others contain no valid leaves (steps 4 and 5 of CERTIFICATE_SPEC 3.3). Number of slices: 4 (2 pieces), 12 (3), 25 (4), 44 (5), 70 (6).

### 4.2 Placements, independent of the database index

With n = |M| pieces:

- a set of n occupied squares (combination of {1..32}), enumerated in colexicographic order starting from the first (1, 2, …, n) with the "next combination" function;
- for each combination, a **word** of n piece types along the squares in increasing order, with multiplicities (wm, wk, bm, bk), enumerated in lexicographic order with `std::next_permutation` from the sorted word.

Every pair (combination, word) gives a placement, and every placement of material M arises from exactly one pair: it is a bijection. The placements are C(32, n) · n!/(wm! wk! bm! bk!) per side to move. A placement with a man on its own promotion row is not a valid position (`dv::validate`) and is counted as `collocazioni_non_valide`.

Own index = (colexicographic rank of the combination) · (number of words) + (lexicographic rank of the word). It serves only to address the tables of the slice; it does not serve to enumerate. For every enumerated position it is checked that the index computed from the position (`Placement::rank`) and the one computed from the 13-byte key (`rank_masks`) coincide with the enumeration counter: every difference is counted in `errori_indice`, and the slice with errors is `FALLITA`.

No part of the enumeration uses the index function of the database (EGDB_FORMAT 4). An error in that function can only cause a wrong value to be read, which the checks of 2 and 3 treat like any other wrong label; it cannot hide positions.

*Change (2026-11-13): enumeration of the fast engine by configuration of the men.* The enumeration and index of the two preceding paragraphs remain those of the reference engine, and the **own index** remains the one that fixes the order of the example lines (5.1). The fast engine instead enumerates the placements **by configuration of the men** (`fast::MenKings`, `scan_fast.cpp`), so that the windows and the units (4.4, 5.2) are intervals of configurations:

- *configuration of the men*: the set of the m = wm + bm squares with a man (combination of {1..32}, colexicographic rank) and the word of the colours of the men along those squares in increasing order (white man before black, lexicographic rank): rank of the men = rank of the set · C(m, wm) + rank of the word;
- *arrangement of the kings*: the set of the k = wk + bk squares with a king, numbered among the 32 − m squares without men (colexicographic rank), and the word of their colours: rank of the kings = rank of the set · C(k, wk) + rank of the word;
- **index by men** = rank of the men · (C(32 − m, k) · C(k, wk)) + rank of the kings, in [0, C(32, m) · C(m, wm) · C(32 − m, k) · C(k, wk)). The product equals C(32, n) · n!/(wm! wk! bm! bk!), the number of placements of 4.2; the engine checks it for every material.

The enumeration walks an interval of indices in order (configurations of the men one after another with "next word", then "next combination"; inside a configuration, the arrangements of the kings in the same way); for every valid placement it computes the index by men **from the position** (`MenKings::index`, from the masks alone) and compares it with the counter: every difference counts in `errori_indice` (two per side to move, like the two checks of the reference), and a slice with errors is `FALLITA`. A configuration with a man on its own promotion row gives only invalid placements (the kings can be anywhere) and is counted in `collocazioni_non_valide` without building its positions.

**Why the enumeration is complete.** The units of a slice cover exactly [0, number of placements) (5.2: the composition checks it); every unit visits every counter of its interval once and produces a position with the material of the slice; the index computed from the position equals the counter, so two different counters give different positions (if they were equal, their indices would be equal). One thus obtains as many distinct placements of the material as there are placements of the material: all of them. The rest is as in 4.2–4.3: the invalid ones are counted, the valid ones are compared in number with `slice_size` per side to move. The tests (`scan_tests`) also check that the index by men is a bijection on every placement of the 2–4-piece slices and that the inverse functions (`MenKings::men`, `kings`) give back the position on 300 000 random positions of every material up to 12 pieces; an enumeration error shows up anyway as `errori_indice` (it happened during development: the report was `FALLITA`).

**What does not change in the report.** The fields are sums over positions (or leaves) of quantities that depend only on the position: they do not depend on the order of enumeration. The example lines are chosen by (own index of 4.2, side to move), computed with `Placement::rank_masks` for every position that gives an example, so they are the same in whatever order one enumerates. The composed report is therefore that of the reference, field by field (except the statistics): this is tested by `scan_engines_database` and by the comparison with the stored reports (7).

### 4.3 Check of the counts

For every slice and side to move, the number of valid positions enumerated must equal the size of the corresponding database slice: `slice_size(normalized_material(M, tratto))` of `egdb_raw::format` (EGDB_FORMAT 3.3, 4.3; normalization is a bijection between positions with material M and side to move t and positions of the normalized slice). If it differs, the slice is `FALLITA`. It is a comparison between two independent counts: ours by enumeration, the database's by formula.

### 4.4 Phases and resources

- **Phase 1**: classification of every position of the slice (table of 1 byte per placement and side to move).
- **Phase 2**: check of every leaf (2 and 3).

The placements are divided into blocks of combinations distributed dynamically among the threads. Memory: 2 classification tables and 2 (4 with the R4 diagnostic) of results, one byte per placement and side to move; for 6 pieces the largest slice has 906 192 · 180 = 163 117 440 placements, hence about 1 GB. For 7 pieces the scheme requires up to 12.7 GB per slice (2221: 2 120 489 280 placements), for 8 pieces up to 159 GB (2222: 26 506 116 000 placements; 106 GB with `--senza-r4`): on smaller machines it will be necessary to divide the slice (for example by configuration of the men). If memory is not enough the slice is `FALLITA` (no partial result).

*Clarification (2026-11-13).* The preceding paragraph describes the reference engine (`--motore riferimento`). The fast engine (`--motore veloce`, default) computes the same thing in one pass, without per-placement tables: its memory model and the argument for which the reports are the same are in `docs/COHERENCE_SCAN_FAST.md` (sections 3 and 5).

*Change (2026-11-13): windows.* The fast engine scans a slice in **windows**: intervals of the index by men (4.2), which are also the units of 5.2. For a window it keeps in memory, if they fit in the budget `--memoria-tabelle <MiB>` (synonym of the old `--memoria-piatta`), the solved excluded nodes (2 bits per placement and side to move) and the classifications (4 bits) **of the positions of the window**, then the flat tables of the database (the slice itself, the promotions, the slices with one piece fewer) as long as there is room. The number of windows of a slice is the smallest for which the tables of a window (1.5 bytes per placement) fit in three quarters of the budget (and, with `--unita`, for which a unit does not exceed `--collocazioni-per-unita`). The positions outside the window are classified each time and their solved nodes go into the shared table (which can forget): the speed changes and the `espansioni_*` statistics change, not the answers (2.2, 2.4: memoizing or recomputing a pure function gives the same values). No structure grows with the slice: at 10 pieces the memory of a process is the budget plus the reader's checkpoints (at most 1.7 GB) and the shared table.

---

## 5. Reports, resumption, composition

### 5.1 One file per slice

`<output folder>/fetta_<n>_<wm><wk><bm><bk>.txt`, ASCII text, lines terminated by LF, one key per line:

```
SCANSIONE-FETTA 1
strumento dama_verify-scansione 1
eseguibile <SHA-256 of the executable>
regole <digest of the rules, CERTIFICATE_SPEC 5.1>
database kingsrow2 <digest of the manifest>        (finta <digest> in the tests)
database_ridotto <n> <SHA-256 of the manifest restricted to the files with at most n pieces>
fetta <wmwkbmbk> pezzi <n>
stato COMPLETA | FALLITA <reason>
thread <t>
secondi <s>
collocazioni <per side to move>
collocazioni_non_valide <per side to move>
posizioni W <a> B <b>                 valid positions enumerated, per side to move
attese W <a> B <b>                    size of the database slice (4.3)
conteggio OK | ERRATO
errori_indice <k>
senza_mosse W <a> B <b>
foglie W <a> B <b>
escluse_presa_al_tratto W <a> B <b>
escluse_presa_avversaria W <a> B <b>
escluse_senza_pezzi W <a> B <b>
escluse_non_coperta W <a> B <b>
escluse_sconosciuto W <a> B <b>
escluse_altro W <a> B <b>
valori_W V <a> P <b> S <c>            leaves with White to move, by stored value
valori_B V <a> P <b> S <c>
etichette_non_perde W <a> B <b>       |L_W ∩ slice|, |L_B ∩ slice|
violazioni W <a> B <b>                safety check (2)
discordanze_normativa <k>             diagnostic (3), normative R4
discordanze_alternativa <k>           diagnostic (3), alternative R4 (6, not trusted)
violazioni_alternativa W <a> B <b>    safety with the alternative R4 (not trusted, informative only)
mosse_diverse_r4 <k>                  positions of the slice whose move sets differ in the two readings (6)
espansioni_normativa grafi <g> nodi <k> max <m> patte <p> non_coperti <u>
espansioni_alternativa grafi <g> nodi <k> max <m> patte <p> non_coperti <u>
violazione <W|B> <FEN> <stored value>                             (at most --esempi lines)
discordanza normativa <FEN> <stored> <recomputed>                  (same)
discordanza alternativa <FEN> <stored> <recomputed>                (same)
r4_diversa <FEN>                                                  (same)
impronta <SHA-256 of all the preceding bytes>
```

The example lines are the first `--esempi` (default 20) in the order (own index, side to move), hence deterministic. The expansion counters depend on memory and threads (they are statistics); all other fields do not. FEN in the canonical form of `MOVE_GENERATOR_CLI.md`.

*Clarifications (2026-11-13).* (a) The expansion counters also depend on the engine (`--motore`), as on memory and threads; all other fields do not. (b) With the R4 diagnostic off (the default, section 6; formerly `--senza-r4`) the fields `discordanze_alternativa`, `violazioni_alternativa`, `mosse_diverse_r4` and `espansioni_alternativa` are 0 and say nothing about the alternative reading. (c) In a `FALLITA` report only the `stato` line is meaningful: the other counters may be partial (already in the reference they depend on which threads have finished); if the failure is an index error or a different count (4.2, 4.3), the fields of the per-leaf check are 0 in both engines.

*Change (2026-11-13).* (d) Line `origine` (before `impronta`), **only** in reports derived with colour symmetry (1.7): `origine derivata <wmwkbmbk> <digest>` (the report is derived from that of the mirror slice, whose digest it gives) or `origine derivata_meta B` (the half with Black to move of a self-mirror slice is derived from the other). A scanned report does not have the line: the reports of the full mode are identical to before. (e) Example lines, exact rule: the first `--esempi` are kept in the order in which a monolithic scan meets them — (own index, side to move), and for the same position the violation of W before that of B — and are printed in order of (own index, side to move, text). It is the rule of the reference with one thread; with more threads the reference (and the first version of the fast engine) could keep the line of B instead of that of W when the same position has violations for both and falls exactly on the limit: a case that requires more violations than `--esempi`, never seen in real reports (zero violations). With units (5.2) the rule is the same, whatever the boundaries of the units and the order in which they finish.

The file is written to `<name>.tmp` and renamed: a report that is present is always whole, and the `impronta` line checks its integrity.

### 5.2 Resumption

`dama_verify scansione esegui` skips a slice if its file exists, is intact, has `stato COMPLETA` and the same `strumento`, `regole`, `database` and `eseguibile` as the current run (`--accetta-eseguibili-diversi` removes the last constraint). Every other slice is redone from the start. The unit of resumption is the slice: interrupting the run loses at most the slice in progress.

*Change (2026-11-13): units smaller than a slice.* With `esegui --unita` (fast engine) the unit of resumption and of parallelism is the **unit**: an interval of the index by men (4.2), that is a window of 4.4. Files, under `<output folder>/unita/`:

- `piano_<n>_<wmwkbmbk>.txt`: mode (`piena`, `meta`, `coppia`, 1.7), number of placements, number K of units, digest. Unit i is [⌊S·i/K⌋, ⌊S·(i+1)/K⌋) with S the number of placements. The plan is created once (the first process that creates it wins: atomic `link`) and then only read; K is chosen as in 4.4 with the budget and `--collocazioni-per-unita` (default 2·10^10) of whoever creates it.
- `unita_<n>_<wmwkbmbk>_<i>.txt`: the **unit report** (`SCANSIONE-UNITA 1`): the identities of the slice report, the slice, the mode, the digest of the plan, "unita i di K", the interval, the number of examples, the status, all the counters of the slice report on its own indices only, its first `--esempi` example lines of each type with their key (own index · 2 + side to move) and, in mode `coppia`, those of the mirror slice; final `impronta` line. It is written to a temporary file and renamed: a unit report that is present is always whole.
- `unita_<n>_<wmwkbmbk>_<i>.lock`: the reservation of the unit, created exclusively (`O_CREAT|O_EXCL`); whoever holds it updates its modification date every minute; a reservation not updated for `--scadenza-unita` minutes (default 30) belongs to a dead process and is taken by the first one that renames it. Reservations serve only to avoid doing the same work twice: a unit done twice gives the same report (except the statistics), and correctness depends only on the composition.

Several processes (also on different nodes, with the folder on a shared file system) can run the same command: each takes the free units, skips those with a `COMPLETA` report of the same identity (same tool, rules, database, `database_ridotto` **and executable**: a composed slice report cites a single executable), redoes from the start those interrupted or `FALLITA`, and when all the units of a slice are present composes the slice report. `scansione componi --uscita ... --pezzi ...` composes the slices whose units are all present (for example if the last process died after the last unit).

**Composition** (`compose_units`, `scan_units.cpp`, trusted part): a set of units is accepted only if they all have the same slice, the same mode, the same number of examples, and, sorted by start, the first starts at 0, each starts where the previous one ends, the last ends at S (no gap, no overlap); the files must moreover belong to the plan (digest, number, interval) and all have the same identity, and there must be no unit reports with a number outside the plan. Then: every counter is the sum of the counters of the units; the example lines are the first `--esempi` of all units under the rule of 5.1 (e); the checks of 4.2–4.3 (index errors, count per side to move against `slice_size`) are done on the totals, as at the end of a monolithic scan, with the same effect (`FALLITA` and fields of the per-leaf check at zero); a `FALLITA` unit makes the slice `FALLITA` (only the `stato` line counts, 5.1 (c)). The composed report is **the same, field by field, as that of a monolithic scan** (statistics excluded; `secondi` is the sum of the seconds of the units, `thread` the maximum): the counters are sums over positions of quantities that depend only on the position; the first lines of a union are among the first lines of each part; the exact coverage is checked. A scan without `--unita` is the same thing in memory: the windows of the budget one after another, composed with the same function. Tests: units with random boundaries, executed in random order with random threads and budgets, passed through the text of the unit report and recomposed, equal to the monolithic report and to that of the reference (fake tables with many violations, hence truncated example lines; real database up to 4 pieces and five 5-piece slices); malformed sets (a unit missing, repeated, overlapping, a gap, another number of examples, another slice, another mode, no units) and altered or truncated unit reports rejected; from the command line, two processes together on the same units, an expired reservation taken over, a live one respected, `componi` that rewrites the same report and rejects an altered unit report or one outside the plan (CTest `scan_tests`, `scan_engines_database`, `scan_cli_units`).

### 5.3 Composition: "complete up to N pieces"

`dama_verify scansione riepilogo --uscita <folder> --pezzi N` reads the reports of all slices with 2..N pieces (section 4.1) and prints:

```
RIEPILOGO-SCANSIONE 1
pezzi_max N
database kingsrow2 <h>
regole <r>
strumento ...
eseguibile ...                      (one line per distinct executable)
database_ridotto N <h_N>
fette attese <k> complete <k>
pezzi <n> fette ... posizioni ... foglie ... etichette_non_perde W .. B .. violazioni .. discordanze_normativa .. discordanze_alternativa .. mosse_diverse_r4 .. secondi .. posizioni_per_secondo_per_thread ..
problema <description>              (one line per problem)
esito COMPLETA_FINO_A N | INCOMPLETA | VIOLAZIONI W <a> B <b>
SCARICATA COERENZA kingsrow2 <h> obiettivo W pezzi_max N      (only if COMPLETA_FINO_A)
SCARICATA COERENZA kingsrow2 <h> obiettivo B pezzi_max N
```

`COMPLETA_FINO_A N` ("complete up to N") requires: all expected slices present, intact, `COMPLETA`, `conteggio OK`, `errori_indice 0`; a single database, a single rules digest, a single tool version and (unless an option is given) a single executable; `violazioni W 0 B 0` in every slice. Then hypotheses (H3)–(H4) of the theorem hold for that N. Exit code 0 only in this case.

*Change (2026-11-13).* A report with the `origine` line (derived, 1.7) counts only with `riepilogo --accetta-derivate`; without it, it is a problem (`derivata <slice> (serve --accetta-derivate)`). With the option, the summary rechecks lemma 3 on the report: for `derivata <M> <h>`, that the report of M exists, is scanned (without `origine`), `COMPLETA`, with digest h, same identities, and that the fields of the derived one are those of M as in the table of 1.7 (W/B swaps included, `attese` included); for `derivata_meta B`, that the slice is self-mirror and the two halves have the same numbers; in every derived one the fields of the alternative R4 diagnostic at 0. If there is at least one derived report the summary additionally prints the line `fette derivate <k>`; otherwise it is identical to before. Also `esegui` considers a derived report as already done only if it has `--simmetria` (without it, it rescans it in full).

### 5.4 Hypotheses that the report does not contain

(H1) is the trusted base. (H2) additionally requires that `egdb_tool verifica` has passed on the folder with that digest (CRC and decoding: done for files 2–8, EGDB_FORMAT 0.1), and that the cited executable was compiled from the reviewed sources.

### 5.5 When the premise is discharged

The checker does not print the number of pieces of the leaves in the `PREMESSA` lines. Rule: `PREMESSA COERENZA kingsrow2 <h> obiettivo X` is discharged by a summary with `esito COMPLETA_FINO_A N`, same `<h>`, and N equal to the maximum number of pieces of database h (8 for files 2–8, 10 for the complete database). A summary with smaller N is progress, not a discharge.

Proposal (to be decided, not implemented): the reports already contain `database_ridotto n <h_n>`, the digest of the manifest restricted to the files with at most n pieces. By lemma 1 and by how `egdb_raw` answers (the value of a position with n pieces comes only from the file of its slice; coverage depends only on whether level n is loaded), the scan of a slice with n pieces gives the same outcome with any database that contains the same files up to n pieces. The reports made with files 2–8 could therefore be valid for the 10-piece database by comparing `database_ridotto` instead of `database`. A decision of the coordinator is needed, and the summary would have to be extended.

On the format of the open question CERTIFICATE_SPEC 9 Q2: the summary of 5.3 is the report that discharges the premises; a checker that reads it (`--premesse`) can turn into `SCARICATA` ("discharged") the `PREMESSA` lines with the same type, digest and goal, under the rule of 5.5.

---

## 6. R4 diagnostic: which reading Kingsrow uses (not trusted)

REGOLE 5.3 and 9.1: R4 (with equal N, Q, D, one captures where the kings are met first) has two readings.

- **Normative** (REGOLE 5.2): lexicographic comparison of the whole string V(S) of the captured types. It is the one of `verify/src/movegen.cpp`, the only one in the trusted path.
- **Alternative** ("only the first king"): with equal N, Q, D only the position of the first captured king is compared (earlier is better); if it coincides, the sequences are both legal.

Separate implementation, `verify/src/scan_r4alt.cpp`, outside the trusted path: it takes the complete sequences already exposed by the generator (`complete_capture_sequences`), filters them with the key (N, Q, D, −index of the first king), applies `apply_capture` and merges equal positions (REGOLE 5.5); without captures it uses the quiet moves of the trusted generator. `movegen.cpp` is not touched. The `AltInstance` instance answers like the draughts instance except for the successors.

For every slice the scan counts:

- `mosse_diverse_r4`: positions (of every side to move) in which the side to move has a capture and the sets of successors of the two readings differ;
- `discordanze_alternativa`: the diagnostic of 3 redone with the alternative instance, both for the successors of the leaf and inside the expansions (the classification does not change: if there are captures, there are in both readings, and the `foglia` predicate is the same).

The two readings can differ only in a capture by a king that captures at least two kings among at least three pieces (for example king–king–man against king–man–king, REGOLE E8), hence from 4 pieces upwards. Reading the results: if the normative reading has zero discrepancies and the alternative does not, Kingsrow follows the normative one; if both have zero, the data up to that size do not distinguish; if the normative has discrepancies, it is an important result to be reported in full (FEN, moves in the two readings, stored values).

`dama_verify scansione dettaglio --db ... <fen>` prints for a position the classification, the successors in the two readings with classification and exact value, and the recomputation; it serves to report a case in full.

*Clarification (2026-11-13).* The question is closed by the coordinator: Gilbert's perft gives 1 move in `W:WK30:B10,K12,K18,20,K26,K27` (E8), that is Kingsrow uses the normative reading. The diagnostic remains available but is **off unless requested** (`esegui --r4-alternativa`, in both engines; `--senza-r4` is still accepted and does nothing); when off, it costs neither time nor memory and its report fields are 0 (5.1).

---

## 7. Implementation and tests

| File | Content |
|---|---|
| `include/dama_verify/scan.hpp` | API |
| `src/scan_core.cpp` | `classify`, `Expander` (H(s), greatest fixed point, attractors, duality, limit), `check_leaf`; written against `cert::Instance`, knows nothing about draughts |
| `src/scan_dama.cpp` | `Placement` (own enumeration and index), slices, phases 1–2 with threads, tables, report |
| `src/scan_r4alt.cpp` | alternative reading of R4 (not trusted) |
| `src/scan_cli.cpp` | `dama_verify scansione esegui / riepilogo / dettaglio / elenco` |
| `tests/scan_tests.cpp` | tests (below) |
| `src/scan_fast.cpp`, `include/dama_verify/scan_fast.hpp`, `include/dama_verify/scan_solver.hpp` | fast engine (`--motore veloce`, default): `docs/COHERENCE_SCAN_FAST.md` |
| `src/scan_units.cpp` | composition of units and derived reports (5.2, 1.7) — *Change (2026-11-13)* |
| `src/movegen.cpp` (section "positions as masks") | `has_capture`, `quiet_moves`, `has_quiet_move`, T (1.1, 1.7) — *Change (2026-11-13)* |

No move generation file nor the per-node logic of the checker has been modified: the scan calls them. *Clarification (2026-11-13):* for the fast engine the functions `is_white`, `is_black`, `is_king`, `is_man`, `belongs_to`, `opponent`, `neighbour` and the neighbour table have been moved, identical, from `board.cpp` to `rules.hpp` (inline); the fast engine moreover computes on masks the existence of a capture and the moves without capture (COHERENCE_SCAN_FAST.md 3.2–3.3).

*Change (2026-11-13).* The functions on masks (`has_capture`, `quiet_moves`, `has_quiet_move`, the conversions, `mirror` = T) have been moved from `scan_fast.cpp` into the generator module, `src/movegen.cpp` (interface in `rules.hpp`), with the equality argument written there (1.1); `dama_verify maschere <fen>` (also in `batch`) exposes them for `scripts/confronta.py`. New files: `src/scan_units.cpp` (composition of units, report of the mirror slice, text of unit reports: trusted part, 5.2, 1.7), `tests/movegen_tests.cpp` (CTest `movegen_masks_symmetry`, `cli_maschere`); in `scan_fast.cpp` the enumeration by men (`MenKings`, 4.2), the window tables (`WindowSolved`, `WindowClassified`, 4.4), the units (`scan_unit`, `scan_slice_units`); in `scan_cli.cpp` the unit files, the reservations, `componi`, `--simmetria`, the check of derived reports in `riepilogo`. New tests: `scan_tests` (composition with random boundaries and orders, malformed sets and altered unit reports rejected, modes `meta` and `coppia` with symmetric and asymmetric fake tables), `scan_engines_database` (in addition: units with random boundaries and derived reports against the reference on all slices up to 4 pieces), `scan_stored_reports` (with `DAMA_SCAN_SYMMETRY=1`: derived reports against the stored ones), `scan_cli_units` (command line, 5.2), `egdb_fast_paths_database` (in addition: T symmetry of `lookup`, 1.7).

Tests of the fast engine (COHERENCE_SCAN_FAST.md 7): the same abstract graphs and the same race also on `Solver<G>`; the functions on masks against the generator on every position up to 4 pieces; the two engines report by report (fake tables; real database: CTest `scan_engines_database`); the stored reports (CTest `scan_stored_reports`); `egdb_raw::FastReader` against `Database::lookup` (CTest `egdb_fast_paths_database`).

Tests (`verify_scan_tests`, CTest `scan_tests`; `scan_tests_database` with `DAMA_EGDB_DIR`):

- abstract graphs (format CERTIFICATE_SPEC 5.2, abstract instance of the checker): coherent table accepted; lying label (G10) → violation for W and discrepancy; cycle among excluded positions with a losing exit → violation; the same cycle without exit → accepted (greatest fixed point); **won/lost pair that is a draw (G04) → neither violation nor discrepancy** (2.5); leaf–excluded–leaf; lie at the frontier propagated through an excluded node; self-loop; non-alternating sides to move and memory shared between two leaves; expansion limit exceeded → error, with sufficient limit → accepted;
- the race on the shared memory of 2.4 (a memory that misses the first lookup and answers the second);
- enumeration: on 10 materials, bijection between counter and index (from position and from key), number of combinations and of words, valid positions = size of the database slice for every side to move;
- alternative R4: E8 gives 1 normative move and 2 alternative; E7, E9 and the initial position coincide;
- real positions with a fake table: exact values of all 2-piece positions computed from the rules alone (table that covers nothing, everything is expanded); fake table with those values on the leaves → every 2-piece slice complete, 0 violations, 0 discrepancies, with 1 and 2 threads; the same table with a loss labelled as a draw → violation reported on that position;
- with the real database: the 4 slices of 2 pieces pass, and every 2-piece leaf has in Kingsrow exactly the value computed from the rules alone.
