# solver/lab2: learned initial estimates (laboratory 2)

Document: `docs/worklog/LAB_2_LEARNED_ESTIMATES.md`.

| File | What it is |
|---|---|
| `modello.txt` | the recommended model (read by the solver with `--lab2-modello`, to be used with `--lab2-tau 3/8`; = `candidati/c1l.txt`) |
| `candidati/` | the models tried on the validation set (document, section 7) |
| `addestramento.txt`, `validazione.txt` | the training and validation positions (never the test ladders) |
| `dati.py` | reading of the training rows (`--lab2-dump`) and of the packs of `banco.py` |
| `modello.py` | exact integer evaluation of a model file (the same as the solver's) |
| `adatta.py` | fitting of the model on the rows (numpy, outside the solver) and diagnostics |
| `banco.py` | single jobs on a cluster node, with or without training rows, and tables per step |

## Solver options (all off by default)

- `--lab2-modello <file>`: multiplies the initial numbers of laboratory 1 by the factors of the
  model. Requires `--lab-mobilita entrambi --lab-valutazione quiete`.
- `--lab2-tau a/b`: temperature of the factors (default 1/1).
- `--lab2-dump <file>`, `--lab2-dump-gruppi G`: at the end of the search writes the training
  rows (changes neither the search nor the counters).

## Model format (`LAB2-MODELLO 1`)

Text lines, `#` for comments. The features are those of `enum Lab2Feature`
(`solver/src/instance.hpp`), seen from side X of the goal. For every kind of node
(`1` = OR, X to move; `0` = AND) and for every output (`p`, `d`: log2 of the factor of the proof
and disproof number, in 1/256; `z`: logit of "X does not lose", in 1/256):

```
nf 27
lambda L                               # weight of -log2 P(X does not lose) in 1/16 (0 = not used)
sigmoide lo hi v_lo ... v_hi           # -log2 sigmoid(k/16) in 1/256, k = lo..hi
bias <node> <output> w
lineare <node> <output> <feat.> w      # w * value
tabella <node> <output> <feat.> lo hi w_lo ... w_hi  # w[value clamped to lo..hi]
coppia <node> <output> <a> lo hi <b> lo hi w...      # table with two indices (a is the outer one)
fine
```

Factors applied: `pn × 2^(τ·(c_p + λ·L(z))/256)`, `dn × 2^(τ·(c_d + λ·L(−z))/256)`, with
the exponent rounded to 1/16 and a table of 16 fixed-point values: integer arithmetic
only, same result on every machine.
