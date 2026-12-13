# docs/worklog/SINGLE_CHAIN.md, after merging main (c425e9f, book hints) into insieme/catena: the final
# checks of the book pass (tools/libro/cluster/libro_03_rete.sh: gestore3_04_finale.sh, i.e.
# RETE VERDE ... REVISIONE VERDE with test_catena_unica in the tenth mode, plus test_libro),
# then two runs of the recommended configuration whose counters (jobs, expansions, redone)
# must equal those of job 36855 with the book off.  Counters do not depend on the load.
bash tools/libro/cluster/libro_03_rete.sh
echo "== verifica dei contatori dopo l'unione $(date +%T)"
INSIEME_GRUPPO=verifica_unione
source manager/bench/cluster/gestore3_07_insieme.sh
