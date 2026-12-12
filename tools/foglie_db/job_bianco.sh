# White: the whole final closure on cpu03 (docs/FOGLIE_9_10.md 3), 200 + 200 sampled leaves,
# each support walk capped at 1 000 000 positions above 8 pieces or 900 s.
#   SOL_FULLDB=1 SOL_HOST=cpu03 scripts/cluster/sol_lungo.sh foglie-w 28 600 190 tools/foglie_db/job_bianco.sh verify egdb_raw docs tools
export FOGLIE_MAX_NODI=1000000 FOGLIE_SECONDI=900
bash "$SRC/tools/foglie_db/foglie_campagna.sh" /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagna2 W 200
