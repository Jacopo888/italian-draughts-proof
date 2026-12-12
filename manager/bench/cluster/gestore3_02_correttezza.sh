# Complete net for the correctness fixes, with negative controls against the initial manager.
set -euo pipefail
export HOME="$SCRATCH/home" DAMA_GESTORE_TMP="$SCRATCH/regressioni"
mkdir -p "$HOME" "$SCRATCH/base"
tar -xf "$SRC/manager/bench/cluster/gestore3_base.tar" -C "$SCRATCH/base"
if DAMA_REVISIONE_MANAGER="$SCRATCH/base/manager" python3 -I -B manager/tests/test_revisione.py \
    Revisione.test_cached_verdict_does_not_prove_another_root \
    Revisione.test_cached_verdict_does_not_prove_another_type \
    Revisione.test_queued_claims_are_checked_separately \
    Revisione.test_replay_does_not_trust_wrong_fact_binding \
    Revisione.test_rejected_binding_blocks_lying_job \
    Revisione.test_compaction_keeps_fallback_after_excluded_snapshot \
    Revisione.test_preserved_mtime_does_not_hide_corruption \
    Revisione.test_archive_bytes_must_match_the_recorded_hash \
    Revisione.test_worker_cannot_use_paths_as_certificate_hashes \
    Revisione.test_log_rejects_a_different_config_identity \
    Revisione.test_status_does_not_report_an_unchecked_root_as_solved \
    Revisione.test_export_pins_files_against_concurrent_compaction \
    Revisione.test_negative_lengths_do_not_loop \
    Revisione.test_zero_length_write_fails > "$OUT/controlli_negativi.log" 2>&1; then
    echo 'ERRORE: i riproduttori non distinguono il gestore iniziale'; exit 1
fi
echo 'Controlli negativi: il gestore iniziale fallisce come atteso'
bash "$SRC/manager/bench/cluster/gestore3_01_rete.sh"
