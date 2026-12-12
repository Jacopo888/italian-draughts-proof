#!/bin/bash
# Run a solver with its memory interleaved over all NUMA nodes (measurement only).
# usage: IND_SOLVER=<binary> ind_interleave.sh <solver args...>
exec numactl --interleave=all "$IND_SOLVER" "$@"
