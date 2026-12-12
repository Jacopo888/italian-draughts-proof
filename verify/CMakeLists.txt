cmake_minimum_required(VERSION 3.20)
project(dama_verify LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

add_compile_options(-Wall -Wextra -Wpedantic)

# Target architecture (docs/SCANSIONE_VELOCE.md 6). Empty = the compiler's
# default (plain x86-64, as the builds that produced the reports so far);
# x86-64-v2 adds POPCNT (std::popcount is otherwise a library call), native
# the whole instruction set of the build machine.
set(DAMA_ARCH "" CACHE STRING "value of -march (empty: compiler default)")
if(DAMA_ARCH)
  add_compile_options(-march=${DAMA_ARCH})
endif()

# Library: rules, FEN, move generation (and the internal test suite).
add_library(dama_verify_lib STATIC
  src/board.cpp
  src/fen.cpp
  src/movegen.cpp
  src/selftest.cpp
)
target_include_directories(dama_verify_lib PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)

# SHA-256 (CERTIFICATI.md D11), also used by the build-time rules hash tool.
add_library(dama_sha256 STATIC src/sha256.cpp)
target_include_directories(dama_sha256 PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)

# Rules hash (CERTIFICATI.md 5.1, D10): computed at build time from
# docs/REGOLE.md and embedded in the executable.
set(REGOLE_MD ${CMAKE_CURRENT_SOURCE_DIR}/../docs/REGOLE.md)
set(RULES_HASH_HPP ${CMAKE_CURRENT_BINARY_DIR}/generated/dama_verify/rules_hash.hpp)
add_executable(rules_hash tools/rules_hash.cpp)
target_link_libraries(rules_hash PRIVATE dama_sha256)
add_custom_command(
  OUTPUT ${RULES_HASH_HPP}
  COMMAND ${CMAKE_COMMAND} -E make_directory ${CMAKE_CURRENT_BINARY_DIR}/generated/dama_verify
  COMMAND rules_hash ${REGOLE_MD} ${RULES_HASH_HPP}
  DEPENDS rules_hash ${REGOLE_MD}
  COMMENT "Rules hash of docs/REGOLE.md")

# Raw reader of the Kingsrow database (trusted, no move generation): egdb_raw/.
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../egdb_raw ${CMAKE_CURRENT_BINARY_DIR}/egdb_raw)

# Certificate checker (CERTIFICATI.md).
add_library(dama_cert_lib STATIC
  src/cert_kingsrow2.cpp
  src/cert_common.cpp
  src/cert_graph.cpp
  src/cert_dama.cpp
  src/cert_text.cpp
  src/cert_binary.cpp
  src/cert_check.cpp
  src/cert_cli.cpp
  src/cert_selftest.cpp
  ${RULES_HASH_HPP}
)
target_include_directories(dama_cert_lib PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include
                                         PRIVATE ${CMAKE_CURRENT_BINARY_DIR}/generated)
target_link_libraries(dama_cert_lib PUBLIC dama_verify_lib dama_sha256 egdb_raw)

# Database consistency scan (docs/SCANSIONE.md). scan_r4alt.cpp is a
# non-trusted diagnostic (alternative reading of R4); nothing in the safety
# check depends on it.
find_package(Threads REQUIRED)
add_library(dama_scan_lib STATIC
  src/scan_core.cpp
  src/scan_dama.cpp
  src/scan_fast.cpp
  src/scan_units.cpp
  src/scan_r4alt.cpp
  src/scan_cli.cpp
)
target_link_libraries(dama_scan_lib PUBLIC dama_cert_lib Threads::Threads)

add_executable(dama_verify src/main.cpp)
target_link_libraries(dama_verify PRIVATE dama_scan_lib)

add_executable(verify_scan_tests tests/scan_tests.cpp)
target_link_libraries(verify_scan_tests PRIVATE dama_scan_lib)

add_executable(verify_cert_corpus tests/cert_corpus.cpp)
target_link_libraries(verify_cert_corpus PRIVATE dama_cert_lib)

add_executable(verify_perft_check tests/perft_check.cpp)
target_link_libraries(verify_perft_check PRIVATE dama_verify_lib)

enable_testing()

# All internal tests (E1-E16, neighbour table, FEN, random positions, ...).
add_test(NAME selftest COMMAND dama_verify selftest)

# The functions on masks of movegen.cpp against the literal generator, and the
# colour symmetry T of both (docs/SCANSIONE.md 1.1, 1.7): every position of
# every material with 2..4 pieces, and random positions (DAMA_MOVEGEN_RANDOM,
# default 2 000 000). `verify_movegen_tests cinque`: also every 5-piece position.
add_executable(verify_movegen_tests tests/movegen_tests.cpp)
target_link_libraries(verify_movegen_tests PRIVATE dama_verify_lib)
add_test(NAME movegen_masks_symmetry COMMAND verify_movegen_tests)
set_tests_properties(movegen_masks_symmetry PROPERTIES TIMEOUT 3600)
# DESIGN.md 2.5: white king on 14, black man on 10, Black to move: no capture
# for Black, a capture for White, one move without capture.
add_test(NAME cli_maschere COMMAND dama_verify maschere "B:WK14:B10")
set_tests_properties(cli_maschere PROPERTIES PASS_REGULAR_EXPRESSION
  "^presa_al_tratto 0\npresa_avversaria 1\nmosse_semplici 1\nW:WK14:B13\n$")

# PERFT.txt entries with count <= 4,000,000 are recomputed (all but the
# initial position at depth 10; run verify_perft_check by hand for that one).
add_test(NAME perft_table
  COMMAND verify_perft_check ${CMAKE_CURRENT_SOURCE_DIR}/PERFT.txt 4000000)

# Command line behaviour (INTERFACCIA_CLI.md 2).
add_test(NAME cli_succ_initial
  COMMAND dama_verify succ "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12")
set_tests_properties(cli_succ_initial PROPERTIES PASS_REGULAR_EXPRESSION
  "^B:W17,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12\n")
add_test(NAME cli_succ_E13 COMMAND dama_verify succ "[FEN \"W:WK27:B1,14,15,22,K23.\"]")
set_tests_properties(cli_succ_E13 PROPERTIES PASS_REGULAR_EXPRESSION "^B:WK27:B1\n$")
add_test(NAME cli_perft COMMAND dama_verify perft "W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12" 1)
set_tests_properties(cli_perft PROPERTIES PASS_REGULAR_EXPRESSION "^7\n$")
# Invalid input must give exit code exactly 2.
add_test(NAME cli_succ_invalid
  COMMAND sh -c "\"$0\" succ W:W1:B5; test $? -eq 2" $<TARGET_FILE:dama_verify>)
add_test(NAME cli_perft_invalid_depth
  COMMAND sh -c "\"$0\" perft W:W5:B6 -1; test $? -eq 2" $<TARGET_FILE:dama_verify>)
add_test(NAME cli_batch
  COMMAND sh -c "printf 'succ W:W:B1\\nperft W:W5:B6 2\\nsucc W:W33:B1\\nbogus\\n' | \"$0\" batch"
          $<TARGET_FILE:dama_verify>)
set_tests_properties(cli_batch PROPERTIES PASS_REGULAR_EXPRESSION
  "^\\.\n[0-9]+\n\\.\nERRORE [^\n]+\n\\.\nERRORE [^\n]+\n\\.\n$")

# Certificate checker (CERTIFICATI.md 8): the whole written corpus of 8.2 and
# 8.3, binary round trips and mutations of 8.4 point 1, a certificate with
# more than 65536 records.
add_test(NAME cert_corpus
  COMMAND verify_cert_corpus ${CMAKE_CURRENT_SOURCE_DIR}/tests/cert ${CMAKE_CURRENT_BINARY_DIR}/cert_work)

# Command line of `cert` (7.3): exit codes and output of the real executable.
# (With PASS_REGULAR_EXPRESSION CTest ignores the exit code, so the shell
# prints it and the expression checks it.)
set(CERT_DIR ${CMAKE_CURRENT_SOURCE_DIR}/tests/cert)
add_test(NAME cli_cert_valid
  COMMAND sh -c "\"$0\" cert --richiesta NON_PERDE W r --grafo \"$1\" \"$2\"; echo exit=$?"
          $<TARGET_FILE:dama_verify> ${CERT_DIR}/grafi/G02.txt ${CERT_DIR}/certificati/g02c1.txt)
set_tests_properties(cli_cert_valid PROPERTIES PASS_REGULAR_EXPRESSION "^VALIDO\n(INFO [^\n]*\n)+exit=0\n$")
add_test(NAME cli_cert_invalid
  COMMAND sh -c "\"$0\" cert --richiesta NON_PERDE W r --grafo \"$1\" \"$2\"; echo exit=$?"
          $<TARGET_FILE:dama_verify> ${CERT_DIR}/grafi/G02.txt ${CERT_DIR}/certificati/g02c5.txt)
set_tests_properties(cli_cert_invalid PROPERTIES PASS_REGULAR_EXPRESSION
  "^NON_VALIDO E_RISPOSTA_MANCANTE g02c5 t [^\n]*\nexit=1\n$")
add_test(NAME cli_cert_usage_exit2
  COMMAND sh -c "\"$0\" cert --richiesta NON_PERDE W r \"$1\"; test $? -eq 2"
          $<TARGET_FILE:dama_verify> ${CERT_DIR}/certificati/g02c1.txt)
add_test(NAME cli_cert_fusione_not_implemented
  COMMAND sh -c "\"$0\" cert --fusione --richiesta NON_PERDE W r --grafo \"$1\" \"$2\" 2>&1; echo exit=$?"
          $<TARGET_FILE:dama_verify> ${CERT_DIR}/grafi/G02.txt ${CERT_DIR}/certificati/g02c1.txt)
set_tests_properties(cli_cert_fusione_not_implemented PROPERTIES PASS_REGULAR_EXPRESSION
  "non implementato[^\n]*\nexit=2\n$")
add_test(NAME cli_cert_malformed_graph_exit2
  COMMAND sh -c "\"$0\" cert --richiesta NON_PERDE W r --grafo \"$1\" \"$2\"; echo exit=$?"
          $<TARGET_FILE:dama_verify> ${CERT_DIR}/certificati/g02c1.txt ${CERT_DIR}/certificati/g02c1.txt)
set_tests_properties(cli_cert_malformed_graph_exit2 PROPERTIES PASS_REGULAR_EXPRESSION
  "^NON_VALIDO E_GRAFO_MALFORMATO - -[^\n]*\nexit=2\n$")
# --db kingsrow2 (adapter over egdb_raw/): conversions always; the real
# database only with DAMA_EGDB_DIR set (otherwise reported as skipped).
add_executable(verify_kingsrow2_adapter tests/kingsrow2_adapter.cpp)
target_link_libraries(verify_kingsrow2_adapter PRIVATE dama_cert_lib)
set(EGDB_TEST_DATA ${CMAKE_CURRENT_SOURCE_DIR}/../egdb_raw/tests/data)
add_test(NAME kingsrow2_conversions
  COMMAND verify_kingsrow2_adapter ${EGDB_TEST_DATA} ${CMAKE_CURRENT_BINARY_DIR}/kingsrow2_work)
add_test(NAME kingsrow2_database
  COMMAND verify_kingsrow2_adapter ${EGDB_TEST_DATA} ${CMAKE_CURRENT_BINARY_DIR}/kingsrow2_work db)
set_tests_properties(kingsrow2_database PROPERTIES SKIP_RETURN_CODE 77)
add_test(NAME cli_cert_kingsrow2_missing_dir_exit2
  COMMAND sh -c "\"$0\" cert --richiesta NON_PERDE W W:WK3:BK20 --db kingsrow2 /nonexistent/egdb \"$1\" 2>&1; echo exit=$?"
          $<TARGET_FILE:dama_verify> ${CERT_DIR}/certificati/g02c1.txt)
set_tests_properties(cli_cert_kingsrow2_missing_dir_exit2 PROPERTIES PASS_REGULAR_EXPRESSION
  "database non apribile[^\n]*\nexit=2\n$")

add_test(NAME cli_impronta_regole COMMAND dama_verify impronta-regole)
set_tests_properties(cli_impronta_regole PROPERTIES PASS_REGULAR_EXPRESSION "^[0-9a-f]+\n$")

# Consistency scan (docs/SCANSIONE.md 7): synthetic tests always; the real
# 2-piece slices only with DAMA_EGDB_DIR set (otherwise reported as skipped).
add_test(NAME scan_tests COMMAND verify_scan_tests)
set_tests_properties(scan_tests PROPERTIES TIMEOUT 3600)
# `scansione esegui / componi / riepilogo` with units in files, two processes at
# once, stale and live locks, colour symmetry (docs/SCANSIONE.md 5.2, 1.7).
add_test(NAME scan_cli_units COMMAND verify_scan_tests cli $<TARGET_FILE:dama_verify> ${CMAKE_CURRENT_BINARY_DIR}/scan_cli_work)
set_tests_properties(scan_cli_units PROPERTIES TIMEOUT 1800)
add_test(NAME scan_tests_database COMMAND verify_scan_tests db)
set_tests_properties(scan_tests_database PROPERTIES SKIP_RETURN_CODE 77)
# Fast engine (docs/SCANSIONE_VELOCE.md): report-for-report equality with the
# reference engine (DAMA_EGDB_DIR) and with the stored reports (DAMA_EGDB_DIR
# and DAMA_SCAN_REPORTS = third_party/kingsrow_italian/scansione); skipped
# (reported as such) without them.
add_test(NAME scan_engines_database COMMAND verify_scan_tests motori)
set_tests_properties(scan_engines_database PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 14400)
add_test(NAME scan_stored_reports COMMAND verify_scan_tests rapporti)
set_tests_properties(scan_stored_reports PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 14400)
# egdb_raw::FastReader against Database::lookup on the real files (egdb_raw/tests/fast_tests.cpp).
add_executable(egdb_fast_tests_v ${CMAKE_CURRENT_SOURCE_DIR}/../egdb_raw/tests/fast_tests.cpp)
target_link_libraries(egdb_fast_tests_v PRIVATE egdb_raw)
add_test(NAME egdb_fast_paths_database COMMAND egdb_fast_tests_v)
set_tests_properties(egdb_fast_paths_database PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 7200)
# Benchmark of the two engines (not a test): verify_scan_bench, see README.
add_executable(verify_scan_bench tests/scan_bench.cpp)
target_link_libraries(verify_scan_bench PRIVATE dama_scan_lib)
add_test(NAME cli_scansione_usage_exit2
  COMMAND sh -c "\"$0\" scansione esegui --pezzi 2 2>/dev/null; test $? -eq 2" $<TARGET_FILE:dama_verify>)
