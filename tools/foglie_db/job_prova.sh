# Probe on the White closure (cpu03): 30 certificates of the closure, 20 + 20 leaves.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh foglie-w 28 120 180 tools/foglie_db/job_prova.sh verify egdb_raw docs tools
export FOGLIE_SECONDI=600 FOGLIE_SALTA_PROVE=1
bash "$SRC/tools/foglie_db/foglie_campagna.sh" /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2 W 20 30
