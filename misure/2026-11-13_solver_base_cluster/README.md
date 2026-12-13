# Basic solver on the cluster (13 November 2026)

PBS job 36403, queue `cpu`, 16 cores requested, Xeon Gold 6238R, g++ 13.3.0, build without warnings, 2–8 piece database.

- `ctest.log`: 8 groups out of 9 passed. `ablazione_A` fails because of the quota of PERDE proofs at 5 pieces with the cap of 60 s per job (16/20, 13/20, 13/20); all the NON_PERDE strata are 20/20. 695 certificates accepted by `dama_verify --db kingsrow2`.
- `bench1.tsv`, `bench2.tsv`: fixed benchmark (`solver/tests/benchmark.py`, 14 jobs, one thread). Identical expansions in the two runs: 5,082,073 in 21.2 s and 20.4 s, i.e. about 240,000–250,000 expansions per second. It is the baseline for the optimisations.
