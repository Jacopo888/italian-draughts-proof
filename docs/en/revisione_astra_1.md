> English translation of docs/revisione_astra_1.md as of commit c3577c1. The Italian original is the authoritative text.

1. **The FALSO ("false") branch does not yet have the promised guarantees. — Certain gap.**

   **(a) Where:** [§§2.3–2.5](<../DESIGN.md#L66>), worker interface in §4.5 and verifier in §4.7.

   **(b) Why:** local coherence can guarantee "X does not lose", but **it does not allow every opposite label to be interpreted as a proved loss**.

   Abstract counterexample: two positions each have a single move, which leads to the other. The game continues indefinitely, so it is a draw. Labelling the first as lost for the side to move and the second as won for the side to move satisfies the local W/L equations. Yet both labels are false as statements of win or loss.

   The logical leap happens if the worker uses one of these labels to return FALSO. It is not a counterexample to the history-independence of a **true proof of loss**: it is a demonstration that such a proof was not provided.

   Moreover, the interface returns `FALSO` without a certificate, while the goal requires working even when the game turns out to be won.

   **(c) Correction:** distinguish between "certified non-loss", "certified loss" and "neither certified". Require a certificate for FALSO as well: a graph with integer ranks strictly decreasing along the edges of the winning strategy, down to X's loss. A duplicated tree is not necessarily needed.

   For the database leaves, verified ranks are needed, or an expansion down to genuine terminals. The local materials already indicate the existence of the Italian MTC database up to ten pieces: it is a possible resource to study, not a certification ready for use. [Description of Kingsrow](<../../papers/gilbert_kr_italian.txt>).

2. **The positions excluded from the database are not covered by a "capture search". — Certain error in the wording; incomplete contract.**

   **(a) Where:** [§4.4, point 4](<../DESIGN.md#L162>), with consequences for §§2.2 and 2.5.

   **(b) Why:** two cases must be separated.

   When the side to move has a capture, every legal move reduces the material. When instead **only the other player would have a capture**, the side to move may have only quiet moves.

   Example with Italian numbering: white king on 14, black man on 10, Black to move. Black cannot capture the king; White, if it were White's move, could play `14×5`. Black must be evaluable through the quiet move `10–13`. A search of captures only does not solve this position.

   The 2003 paper on the databases says explicitly that threatened captures require examining the available moves and can involve expensive searches. Moreover, excluded values can be replaced with values useful for compression: the presence of a decodable value does not prove that it can be queried as a result. [§3.3 of the paper](<../../papers/acg2003_10piece.txt#L417>).

   **(c) Correction:** specify separately:

   - the domain in which the value read is meaningful;
   - the handling of captures, threats, terminal positions and material not covered;
   - the semantics of "unknown", "not available" and any partial results;
   - the reconstruction through **all the necessary legal moves**.

   To use the argument of §2.5, the verification must also cover these links. One can extend the labelling to the excluded positions, or expand them in the certificate down to valid leaves. It is not enough to verify only the physically meaningful rows ignoring the intermediate states.

   The mathematical core of §2.5 remains correct: what is needed is a truly closed set, not necessarily a complete database of exact values.

3. **The conditionality of VERO ("true") results must propagate, not remain on the node that meets the ancestor. — Certain gap.**

   **(a) Where:** [§2.3](<../DESIGN.md#L66>), transpositions and sharing between workers.

   **(b) Why:** consider this small graph, for X's goal:

   - A belongs to the opponent and allows going to B or to a terminal loss of X;
   - B belongs to X and allows only going back to A.

   Exploring `A → B → A`, the repetition produces a VERO conditioned on A. **The VERO returned by B is also conditioned on A.** If B is stored as proved, another path or job can reuse it wrongly: in reality the opponent can leave the cycle and win.

   So "do not store the VERO of the repetition" is not enough. The unconditional storing of the results that depend on it must also be prevented.

   "Becomes unconditional when the ancestor is closed" also requires a precise definition: all the residual dependencies must be satisfied. A simple VERO flag on the ancestor does not constitute such a check.

   **(c) Correction:** introduce explicit conditional results, with dependencies propagated through AND and OR, or verify the candidate subgraph before promoting it to a shareable result. The joint closure of a cycle is legitimate if all the local conditions and all the forced exits are covered.

   A verified unconditional result can be shared between history-free jobs. A hypothesis belonging to another worker's stack cannot.

4. **The specification of captures is ambiguous and Kingsrow cannot be the arbiter of the FID rules. — Certain problem; an interpretation to be fixed.**

   **(a) Where:** [§2.1](<../DESIGN.md#L37>), above all lines 44–47.

   **(b) Why:** on the second priority, "captures with the king rather than the man" can be wrongly read as choosing the *victim*. The priority instead concerns the **capturing piece**: at equal number, capture with one's own king.

   The fourth priority of the 2025 rules speaks of comparing sequences, not simply of the index of the first king met. The operational translation I would adopt is a lexicographic comparison of the captured types, with king greater than man. For example, `D-P-D-P` would precede `D-P-P-D`: looking only at the first king does not distinguish the cases. **This translation must be fixed as a normative interpretation**, with solved examples; any doubt should be clarified with the FID. [FID Rules 2025, §§1.1.6.6–1.1.6.10](https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico/statuti-e-regolamenti/regolamento-tecnico/regolamento-tecnico-2025-regole-di-gioco/download).

   WLD agreement with Kingsrow cannot decide the question: two generators can admit different moves leading to the same value, keeping all the compared results identical.

   **(c) Correction:** describe the priorities as an ordered comparison of: number captured; type of the capturing piece; number of kings captured; sequence of the captured types. Keep all the alternatives that are still equivalent.

   Also complete the orientation of the board, the mandatory continuation of captures and the treatment of pieces already jumped. The promotion indicated is correct: it does not allow continuing immediately as a king. Returning to an empty square already crossed is also allowed. [Official FID rules, arts. 4–6](https://www.fid.it/regolamenti/capo1.htm).

   Deduplication by final position is correct **after** applying all the priorities to the complete sequences.

5. **The colour swap must also transform the goal. — Certain gap with a possible effect on correctness.**

   **(a) Where:** [§4.3](<../DESIGN.md#L148>).

   **(b) Why:** denoting by T the rotation and the colour swap, we have:

   \[
   G_X(p)=G_{\overline X}(T(p)).
   \]

   In general \(G_X(p)=G_X(T(p))\) does not hold. Canonicalising only the position and keeping the goal unchanged can swap a proof for White with one for Black.

   Nor does the symmetry allow the two goals to be deduced automatically from the initial position: it also transforms the side to move.

   **(c) Correction:** canonicalise the **position–goal** pair, or define a relative representation with explicit transformations of moves and results. Test that the transformation commutes with move generation, promotion and database queries.

   In the first verifier I would use non-canonical positions. It is not necessary to prove that this is the only symmetry in order to use it; I would not promise an effective halving of the certificates.

   Also specify that the white and black masks contain **all pieces**, kings included. If "white men, black men, kings" were interpreted literally, the colour of the kings would be missing.

6. **The variant without counters must be distinguished from the complete federal rules. — Necessary clarification.**

   **(a) Where:** [§2.1](<../DESIGN.md#L30>) and general goal.

   **(b) Why:** excluding the counters is a legitimate definition of the game studied, not a proof that such rules are irrelevant for all values. The federal rules also provide for the third repetition and move counting. [FID 2025, §§1.1.9–1.1.10](https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico/statuti-e-regolamenti/regolamento-tecnico/regolamento-tecnico-2025-regole-di-gioco/download).

   A win that required too much time without progress could become a draw with a move limit. History would then be part of the necessary state.

   **(c) Correction:** declare explicitly "Italian draughts with FID moves, without move limits and with infinite games drawn".

   For the conjectured result, however, there is an important simplification: **two non-losing strategies remain such when adding only conditions that end the game in a draw**. So a draw proved in the chosen model transfers to the model with these conditions. A win requires a further argument.

7. **The independence of the verifier can be bypassed by the database adapter. — Certain architectural fragility.**

   **(a) Where:** [§§2.4 and 4.2](<../DESIGN.md#L132>).

   **(b) Why:** forbidding `verify/` to link `core/` is not enough if `egdb/`, which the verifier considers trusted, resolves captures and threats using precisely the generator of `core/`. The same problem concerns the generator used in the complete verification of the database.

   Enumeration of positions, index conversion, interpretation of the side to move, colour transformations and reading of certificates can also invalidate the proof. Checksums do not detect a shared logical error.

   **(c) Correction:** make the boundary explicit:

   - reader of the raw values and their domain of validity;
   - independent generator used for **every** semantic check;
   - small checker of closure and ranks;
   - search and construction of witnesses outside the trusted base.

   The verification of the database must use the independent rules, not just compare results produced by components that share code. Also specify rejection of incomplete files, out-of-range indices and malformed positions.

   I agree with C++20 for the search and Python as a third implementation for comparison.

8. **Digests and regeneration instructions are not a kept certificate. — Contradiction with the promised final product.**

   **(a) Where:** [§4.7](<../DESIGN.md#L193>), phase 5 and the risk of the scratch being deleted.

   **(b) Why:** a digest proves the identity of available data; it does not allow checking deleted data. "It had been verified" shifts trust onto the previous run, while the project promises a complete independent recheck.

   Moreover, configuration and seed do not guarantee reproducing the same certificate with a parallel search. A different proof could be found, or the regeneration could require much more work than expected.

   **(c) Correction:** keep in compressed form all the certificates on which the final proof depends, deduplicating positions and sub-proofs. Exploratory ones no longer referenced can be deleted earlier.

   Define right away a versioned format with initial position, goal, identification of the rules and of the database, complete nodes, move witnesses, references to sub-proofs and ranks when necessary. The verifier must regenerate the opponent's moves: not trust the list provided by the producer.

   The scratch must be a working copy. Authoritative storage requires a space with an ascertained policy and quota; `/beegfs` is a candidate to be verified, not an implicit guarantee.

   Regeneration remains possible, but it must end with a new verification and with references consistent with the new certificates.

9. **Extraction only at the end of the search makes the proof dependent on a second, potentially enormous search. — Design risk.**

   **(a) Where:** [§4.5](<../DESIGN.md#L177>).

   **(b) Why:** a "proved" entry surviving in the table may have lost the moves and dependencies that justified it. "Search again" guarantees neither a cheap reconstruction nor the preservation of the same cyclic closure.

   The literature distinguishes precisely between correctness of the returned value and correctness of the reconstructed graph when table entries are replaced. [Survey, §6.2](<../../papers/survey2012_pn20years.txt#L816>).

   **(c) Proposed correction:** separate the search table, which can be replaced, from the archive of witnesses of the closed parts. Record progressively closed sub-proofs or cyclic components; delete witnesses only with an explicit policy.

   Measure separately the cost of discovery, extraction and verification. If full reconstruction is kept, it must be a specified and tested algorithm, not a recovery phrase.

10. **The contract between manager and workers is not enough to manage a graph. — Certain gap.**

   **(a) Where:** [§4.6](<../DESIGN.md#L183>).

   **(b) Why:** the proof numbers of a job's root do not determine those of its children. A minimum and a sum do not allow all the addends to be reconstructed. So "its proof numbers initialise the children" is not a defined transfer of information.

   Moreover, merging transpositions can create cycles in the upper part. A manager that only propagates results from the leaves may never close them, even when they constitute a valid proof.

   **(c) Correction:** return distinct data for the children actually explored, or initialise them with a declared heuristic. Always separate estimates, hypotheses and verified results.

   Provide for the verification of closed candidate sets in the manager's graph as well. Circular references between jobs must not be accepted as simple mutual attestations: their union and exits must be checked.

   Self-sufficient jobs are correct. Their additional cost concerns above all the rediscovery of cycles and sub-proofs, not a loss of information necessary for the theoretical value.

11. **The handling of search cycles should not be deferred entirely to the laboratory. — Completeness problem.**

   **(a) Where:** [§4.5 and phase 4](<../DESIGN.md#L181>).

   **(b) Why:** a correct treatment of history-dependent results does not by itself prevent df-pn from running indefinitely, updating numbers without progressing.

   There is also an important bibliographic update with respect to the local notes: Franz and colleagues, in 2022, proved the completeness of the df-pn–TCA combination in the model studied. The 2012 survey's indication that the question was open is therefore outdated. [Franz et al., IJCAI 2022](https://ijcai.org/proceedings/2022/658).

   **(c) Correction:** include already in the initial reference a precise mechanism of progress on cycles, preferably based on TCA. Do not automatically extend the theorem to limited memory, replacements, parallelism and saturated arithmetic: these modifications require specific checks.

   Add small artificial graphs with cycles and transpositions, also solved with an elementary fixed-point algorithm.

12. **The proposed topology assumes sharing and CPU assignments that are not guaranteed. — Technical facts and a preference to be measured.**

   **(a) Where:** [§§3.1 and 4.6](<../DESIGN.md#L96>).

   **(b) Why:** four jobs on the same node are not guaranteed to use disjoint sets of CPUs. A hundred and twelve threads requested are not automatically fifty-six distinct physical cores correctly distributed.

   Mapping the same files can share the file pages; it does not automatically share private caches, indices and decompressed blocks. "Database only once in memory" is therefore a property to be measured, not obtained simply by choosing `mmap`.

   Finally, an atomic rename is not equivalent to persistence after a failure, nor does it prevent two simultaneous managers during the handover.

   **(c) Proposed correction:** use the single node as the first configuration to compare, with explicit affinity on assigned CPUs, NUMA placement and measured total memory. Also compare limited replicas of the most used parts per NUMA node: they can be faster than absolute sharing.

   The system should work with a variable number of jobs, without necessarily waiting for all four. The manager requires a unique identification of its own generation, exclusion of previous managers and a durable publication protocol. Also count verification and service threads in the budget.

13. **A/B/C are a good basis, but do not yet provide an independent check nor a sufficient sample of the campaign. — Experimental gap.**

   **(a) Where:** [phases 3–4](<../DESIGN.md#L223>).

   **(b) Why:** A compares the search with the same database on which the project rests. It is useful, but it is not an independent oracle; and safety coherence alone does not make all WLD labels "known truth".

   B favours closeness to the endgames. C, described as "some subtrees", may not represent the problem from the initial position. Fixing B once does not prevent progressively adapting to B through many experimental choices.

   **(c) Correction:** add a small set with independently derived truth and a final set kept out of the selection of variants. Separate the samples by openings and families of transpositions, including the symmetries as well, to avoid contamination.

   Stratify by both goals, type of result, captures and threats, mobility, kings, cycles, transpositions and observed cost. C must contain real obligations also far from ten pieces and opponent replies unfavourable to the guide.

   For corrupted certificates include above all semantic errors: an omitted opponent reply, swapped colour, non-existent reference, false database leaf and a cycle with a losing exit. A file with a wrong checksum is a much less incisive test.

14. **The measurements of unsolved cases and the acceptance criterion for variants must be specified. — Methodological gap.**

   **(a) Where:** [phase 4, measurements and protocol](<../DESIGN.md#L243>).

   **(b) Why:** the geometric mean of times is not directly available for unfinished positions. Excluding them rewards algorithms that solve only the easy cases; substituting the time limit for the solution time distorts the measurement.

   Moreover, accepting only changes that improve B individually can discard useful combinations and worsen the handling of the openings.

   **(c) Correction:** keep as the main measurement the time to a verified certificate, including extraction and real data accesses. Add curves of "positions solved within the budget" and total resource consumption. Any timeout penalties must be declared as such.

   Compare at equal memory, distinguish cold and warm caches and repeat the parallel experiments. Estimate uncertainty by families of positions, not pretending that thousands of transpositions of the same subtree are independent.

   Provide for tests of the interactions between changes and a concluding verification on C and on the held-out set.

15. **The laboratory is broad, but omits some relevant candidates and does not sufficiently distinguish the goals of the heuristics. — Technical judgement.**

   **(a) Where:** [phase 4, candidates](<../DESIGN.md#L249>).

   **(b) Why:** I would add explicitly:

   - **Expected Work Search**, which combines probability of success and expected cost of the proof; it is an important omission for a laboratory oriented to maximum speed. [Randall et al., IJCAI 2024](https://ijcai.org/proceedings/2024/774).
   - **Focused df-pn with progressive widening of the alternatives**, already present in the materials on Hex. [Gao et al.](<../../papers/gao2017_hex.txt>).
   - **Guided reuse of similar proofs**, by simulating the moves of the proof, verifying again all the necessary replies. [Survey, §7.4.2](<../../papers/survey2012_pn20years.txt#L964>).
   - Explicit closure of cyclic components in the explored graph and comparison with an exact alpha-beta search as an alternative for some classes of jobs.

   DeepPN deserves at least a reasoned evaluation, given that the full text is already available. I would not put it among the initial priorities.

   Another distinction is missing: learning the WLD value does not mean learning the cost of a proof. Distance to win, distance to the database and work needed to certify are also different quantities.

   **(c) Correction:** organise the laboratory around verifiable hypotheses: better ordering, less re-exploration, better handling of cycles, lower cost of accesses, better distribution of work. The network must have a target consistent with the hypothesis, including the problem of censored costs.

   No finite experiment proves to have found "the fastest possible algorithm": it can identify the best configuration among declared alternatives, on the measured distributions.

16. **The foundations of the proof and the operational tests come too late. — My proposal on the order of the phases.**

   **(a) Where:** [§5](<../DESIGN.md#L201>).

   **(b) Why:** the first concrete specification of the certificates and the verifier come after the construction of components that should respect their contracts. The topology is evaluated before a sufficiently representative manager is available. The complete verification of the database is deferred to the campaign.

   **(c) Proposed correction:**

   - **Before the solver:** fix the semantics of the game, two types of certificate, the domain of the database, colour transformations and format. Test the checker on small hand-written graphs.
   - **With the rules:** also build the verifier's generator, independently; include normative examples, not only agreement between implementations.
   - **With the database:** verify early accessibility, coverage, conventions and feasibility of the complete scan. Start it as soon as the reader is stable; no final result can be accepted before its completion.
   - **Before the full laboratory:** have a minimal version of the manager, of the saves and of the archive of proofs. Start from a controllable serial search.
   - **During the laboratory:** run small test cycles on the cluster, without waiting for the freeze to discover limits of memory, NUMA or storage.

   The exit criteria must include both certified answers, a predetermined share of cases actually solved, restarts with duplicated or obsolete results, reconstruction of the proofs and verification by a machine that does not have the internal state of the search. "Every certificate produced passes" is satisfied even by a program that produces nothing.

The answers to the seven open questions are these.

1. **Is the argument of §§2.2–2.5 correct?**

   **Yes, for non-loss, with the hypotheses indicated above.** I would write explicitly: "there exists a strategy of X that, against every opponent strategy, avoids loss".

   A closed set provides such a strategy: X chooses an internal successor; the opponent cannot force it to leave. A finite game does not end with X without moves; an infinite game is a draw. The case of the opponent without moves is correctly accepted. In the finite game without history, strategies depending only on the position are sufficient.

   The local coherence of the database is enough if it certifies this closure also through the excluded states. It is not necessary that all the labelled wins be genuine wins.

   This clarifies my previous opinion: **coherence insufficient to certify the whole WLD; sufficient to certify the non-loss sets**. They are compatible statements.

2. **Is the policy on conditional VERO results correct? Is FALSO always storable?**

   The policy is correct **if it includes all results dependent on hypotheses**, not only the repetition nodes. Its cost cannot be deduced from the document.

   A FALSO derived from a finite proof with valid bases is path-independent and reusable. A FALSO coming from a WLD label not certified as a win, from a search limit or from a circular deduction does not enjoy this guarantee.

   I would keep the proposed theoretical asymmetry, but make it visible in the types and in the certificates.

3. **Do self-sufficient jobs without history lose something important?**

   **They lose neither correctness nor the theoretical ability to prove non-loss.** They can lose a lot of practical reuse: a cycle already evident to the manager must be rediscovered by the worker, and different jobs can reconstruct the same proof.

   I would keep this initial interface, while allowing reuse of already verified lemmas. I would evaluate jobs with external hypotheses only as an explicit extension, with obligations that the global verifier must close.

4. **Four processes on the same node or alternatives?**

   **My initial preference:** same node, separate processes, disjoint CPU assignments and measured database caches. It is a reasonable choice to reduce traffic and copies of the files.

   I would not fix twenty-eight search threads per process right away. I would compare many weakly parallel jobs with few highly parallel jobs, keeping the same overall budget. Node availability and NUMA behaviour can overturn the choice.

   I would keep the alternative on different nodes working from the start.

5. **Which candidates are missing, which to favour and which to discard?**

   The main omissions are in point 15, above all EWS. **My four priorities by ratio between expected benefit and risk** would be:

   | Idea | Assessment |
   |---|---|
   | Cheap ordering, short auxiliary searches, initialisation of the numbers and `1+ε` | Plausible benefit, contained cost and risk; check the interactions. |
   | Reuse of sub-proofs between jobs and a table policy that reduces re-explorations | Potentially very useful when the search exceeds memory; requires witnesses well separated from the estimates. |
   | Adaptive granularity of jobs, two-level parallelism, NUMA placement and caches | Acts directly on the available resources; must be evaluated on the whole system. |
   | EWS as a competitor of the optimised df-pn | Scientifically relevant candidate; Italian benefit unknown and greater integration risk. |

   TCA and correct handling of dependencies are prerequisites, not optional speed bonuses.

   I would discard right away the use of heuristic cuts as proved facts, exact computation of minimal proof numbers on general graphs as the operational core, and the automatic transfer of reductions specific to Go or of the Grundy numbers of Sprouts.

   I would not adopt as a starting point a large AlphaZero system with continuous training and GPUs: it conflicts with the declared resources. **I would not discard**, for this reason, a small learned guide run on CPU. PN², DeepPN and symbolic methods would receive a lower priority, not a rejection without experiments.

6. **Do A/B/C measure the right thing?**

   They measure useful parts, but must be completed as in points 13–14. A serves above all correctness; B the cost of closure near the endgames; C the validity of the choices for the proof from the root.

   Agreement between variants is not a known truth. A verified certificate is, within the declared trusted base. To choose the configuration, a set not used during development and measurements of the unsolved cases are also needed.

7. **Keep all certificates, only the digests, or regenerate them?**

   **I would keep all those necessary for the final proof**, compressed and deduplicated, together with the database dependencies. Not necessarily all those produced during exploration.

   Digests alone do not satisfy the declared goal. I would use regeneration as recovery or as a controlled choice for parts not yet final, after having concretely verified that it works. The producer that regenerates can remain untrusted; the regenerated certificate must in any case pass the verifier in full.
