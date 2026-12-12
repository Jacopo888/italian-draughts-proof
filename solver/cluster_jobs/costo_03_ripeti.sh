# Repeats the coverage experiment after fixing only the new benchmark's
# normalization of database_indice_byte (a physical RSS measurement).
set -euo pipefail
bash "$SRC/solver/cluster_jobs/costo_02_copertura.sh"
