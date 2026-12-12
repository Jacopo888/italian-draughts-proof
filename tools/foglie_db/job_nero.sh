# Black: the same command on the Black closure, on cpu05 (only once campagnaB/finale exists).
#   SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_lungo.sh foglie-b 28 600 190 tools/foglie_db/job_nero.sh verify egdb_raw docs tools
export FOGLIE_MAX_NODI=1000000 FOGLIE_SECONDI=900
bash "$SRC/tools/foglie_db/foglie_campagna.sh" /scratch_local/${DAMA_CLUSTER_USER:?cluster account name, see PUBLIC_SNAPSHOT.md}/dama/campagna/campagnaB B 200
