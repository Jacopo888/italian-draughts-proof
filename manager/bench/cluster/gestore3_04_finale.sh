# Final checks of docs/worklog/MANAGER_REVIEW.md on the final code (label gestore4, cpu05, 28 CPU):
#  1. the review's reproducers, one by one: each must FAIL on the initial manager (6d2003d,
#     gestore3_base.tar) and PASS on the final code; the property tests must pass on both
#     or on the final code only (they are listed separately);
#  2. the complete net (solver/cluster_jobs/punta_03_rete.sh): verdict RETE VERDE;
#  3. the manager suite once more in a tenth mode with the experimental physical options
#     (--anticipa si --gestione-sessioni costo) for the tests that kill and restart.
set -uo pipefail
export HOME="$SCRATCH/home"
mkdir -p "$HOME" "$SCRATCH/base"
tar -xf "$SRC/manager/bench/cluster/gestore3_base.tar" -C "$SCRATCH/base"
# the initial tree needs the binaries' sources only through DAMA_RADICE (manager + ref)
cp -r "$SRC/ref" "$SCRATCH/base/ref" 2>/dev/null || true
# the reproducers live in files the initial tree does not have: copy them in, so that
# their imports (test_interruzioni, bench/analizza.py, gestore) resolve to the initial code
for f in test_revisione.py test_protocollo_gestore.py gestore3_riproduttore.py test_punta.py; do
    cp "$SRC/manager/tests/$f" "$SCRATCH/base/manager/tests/$f"
done
cp -r "$SRC/manager/tests/fixtures" "$SCRATCH/base/manager/tests/"
# docs/worklog/SINGLE_CHAIN.md: the reproducers of that pass must fail on its starting point (5cdf48c)
mkdir -p "$SCRATCH/base2"
tar -xf "$SRC/manager/bench/cluster/gestore3_insieme_base.tar" -C "$SCRATCH/base2"
cp -r "$SRC/ref" "$SCRATCH/base2/ref" 2>/dev/null || true
for f in test_revisione.py test_protocollo_gestore.py gestore3_riproduttore.py test_punta.py; do
    cp "$SRC/manager/tests/$f" "$SCRATCH/base2/manager/tests/$f"
done
BASE="$SCRATCH/base"

# docs/worklog/WASTED_WORK.md: independent baseline of the second manager pass.
mkdir -p "$SCRATCH/base5"
tar -xf "$SRC/manager/bench/cluster/gestore5_base.tar" -C "$SCRATCH/base5"
cp -r "$SRC/ref" "$SCRATCH/base5/ref"
cp "$SRC/manager/tests/test_spreco_review.py" "$SCRATCH/base5/manager/tests/"

bash "$SRC/solver/cluster_jobs/punta_03_rete.sh" > "$OUT/rete_driver.log" 2>&1
cat "$OUT/rete_driver.log"
RETE=$(grep -cx 'RETE VERDE' "$OUT/rete_driver.log")
export DAMA_SOLVER="$BUILD/bin/rete-solver" DAMA_VERIFY="$BUILD/bin/rete-verify" DAMA_EGDB_TOOL="$BUILD/bin/rete-egdb_tool"

ripr=0
caso() {   # caso <attesa sul codice iniziale: falla|passa|-> <descrizione> <comando ...>
    local atteso=$1 nome=$2; shift 2
    local rb rf
    ( cd "$BASE" && DAMA_GESTORE_TMP="$SCRATCH/neg" DAMA_RADICE="$BASE" \
        DAMA_REVISIONE_MANAGER="$BASE/manager" DAMA_REVISIONE_BENCH="$BASE/manager/bench" \
        timeout 600 "$@" ) > "$OUT/neg_$nome.log" 2>&1; rb=$?
    ( cd "$SRC" && DAMA_GESTORE_TMP="$SCRATCH/pos" timeout 600 "$@" ) > "$OUT/pos_$nome.log" 2>&1; rf=$?
    local ok=1
    [ "$rf" -eq 0 ] || ok=0
    [ "$atteso" = falla ] && [ "$rb" -eq 0 ] && ok=0
    [ "$atteso" = passa ] && [ "$rb" -ne 0 ] && ok=0
    printf '%-4s %-62s iniziale rc=%-3s finale rc=%s (atteso sul codice iniziale: %s)\n' \
        "$([ $ok = 1 ] && echo OK || echo NO)" "$nome" "$rb" "$rf" "$atteso"
    [ $ok = 1 ] || ripr=$((ripr + 1))
}
U=(python3 -I -B manager/tests/test_revisione.py)
{
echo "== riproduttori: falliscono sul gestore iniziale, passano sul codice finale"
for t in test_cached_verdict_does_not_prove_another_root test_cached_verdict_does_not_prove_another_type \
         test_queued_claims_are_checked_separately test_replay_does_not_trust_wrong_fact_binding \
         test_rejected_binding_blocks_lying_job test_compaction_keeps_fallback_after_excluded_snapshot \
         test_preserved_mtime_does_not_hide_corruption test_archive_bytes_must_match_the_recorded_hash \
         test_worker_cannot_use_paths_as_certificate_hashes test_log_rejects_a_different_config_identity \
         test_status_does_not_report_an_unchecked_root_as_solved test_export_pins_files_against_concurrent_compaction \
         test_negative_lengths_do_not_loop test_zero_length_write_fails test_abandoned_session_memory_is_counted_until_release \
         test_kill_records_identity_after_stop test_benchmark_counts_snapshots_and_discarded_run_ahead \
         test_last_attempt_of_non_power_chain_reports_in_full; do
    caso falla "$t" "${U[@]}" "Revisione.$t"
done
caso falla protocollo_servizio python3 -I -B manager/tests/test_protocollo_gestore.py
caso falla punta_perdite_trasferite python3 -I -B manager/tests/gestore3_riproduttore.py test_punta:perdite_trasferite
echo "== proprietà: valgono già sul gestore iniziale (nessun difetto, la prova resta)"
for t in test_torn_step_at_every_byte_boundary test_disk_full_preserves_previous_durable_file; do
    caso passa "$t" "${U[@]}" "Revisione.$t"
done
caso passa punta_resoconti_diversi python3 -I -B manager/tests/gestore3_riproduttore.py test_punta:resoconti_diversi
echo "== prove di ciò che esiste solo nel codice finale (sessioni in rilascio, anticipi, cgroup, ...)"
for t in test_slow_release_is_killed_directly_and_still_counted test_run_ahead_admission_cannot_stall_with_nothing_running \
         test_cgroup_measurement_bounds_the_model test_pending_release_does_not_evict_every_session \
         test_continuation_counts_memory_already_resident test_physical_priority_does_not_mutate_decided_order \
         test_cost_eviction_preserves_expensive_search test_run_ahead_has_no_logical_result_before_exact_adoption \
         test_worklist_fixed_points_match_scans; do
    caso - "$t" "${U[@]}" "Revisione.$t"
done
echo "== riproduttori di docs/worklog/SINGLE_CHAIN.md: falliscono su 5cdf48c, passano sul codice finale"
BASE="$SCRATCH/base2"
caso falla test_worker_report_mode_follows_resoconto_pieno "${U[@]}" Revisione.test_worker_report_mode_follows_resoconto_pieno
BASE="$SCRATCH/base"
echo "== riproduttori di docs/worklog/WASTED_WORK.md"
BASE="$SCRATCH/base5"
for t in manager_rejects_worker_invalid_hints manager_bounds_hint_file_before_read config_rejects_invalid_book_parameters \
         book_change_after_cached_guide_is_rejected create_checks_the_copied_book_content book_change_during_read_is_rejected \
         create_rejects_malformed_copied_book \
         export_preserves_the_book_needed_to_resume \
         growing_default_cap_counts_reporter_copy reservation_cannot_hide_current_reporter single_chain_requires_a_valid_growth_threshold \
         benchmark_releases_slots_of_cancelled_run_ahead; do
    caso falla "spreco_$t" python3 -I -B manager/tests/test_spreco_review.py "RevisioneSpreco.test_$t"
done
BASE="$SCRATCH/base"
} 2>&1 | tee "$OUT/riproduttori.txt"
ripr=$(grep -c '^NO ' "$OUT/riproduttori.txt")

# ---- tenth mode: the experimental physical options in the kill/restart tests
(
  export HOME="$SCRATCH/home_anticipo" DAMA_GESTORE_TMP="$SCRATCH/g_anticipo"
  export DAMA_GESTORE_CREA="--politica pn --finestra 4 --continuazione si --resoconto leggero"
  export DAMA_GESTORE_ESEGUI="--esecutore servizio --sessioni 20 --anticipa si --gestione-sessioni costo"
  mkdir -p "$HOME"
  bash manager/tests/run_all.sh grafi reali invarianti interruzioni punta catena_unica > "$OUT/gestore_anticipo.log" 2>&1
  echo "run_all anticipo rc=$?" >> "$OUT/gestore_anticipo.log"
)
grep -E 'falliti:|run_all|^ERRORE' "$OUT/gestore_anticipo.log" | head -12
ANT=$(grep -c 'run_all anticipo rc=0' "$OUT/gestore_anticipo.log")

echo "rete verde: $RETE; riproduttori fuori posto: $ripr; modo anticipo verde: $ANT"
if [ "$RETE" = 1 ] && [ "$ripr" = 0 ] && [ "$ANT" = 1 ]; then echo "REVISIONE VERDE"; else echo "REVISIONE ROSSA"; fi
pgrep -fa "dama_solver|dama_verify" | head -3 || echo "nessun processo rimasto"
du -sh "$OUT"
echo FINITO
