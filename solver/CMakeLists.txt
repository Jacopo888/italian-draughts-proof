cmake_minimum_required(VERSION 3.21)
project(dama_solver LANGUAGES CXX)

# Baseline solver (worker) of docs/SOLVER.md. NOT trusted: its results count
# only through certificates accepted by `dama_verify cert`. Links core/ (move
# generation) and egdb_raw/ (raw database reader); never verify/ nor ref/.

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

set(DAMA_ROOT ${CMAKE_CURRENT_SOURCE_DIR}/..)
find_package(Threads REQUIRED)

# core/: compiled from its sources (its own CMakeLists registers tests and
# executables at top level, which we do not want in this project).
# solver.cpp is core's solver-facing generator (dama/solver.hpp), compiled with
# the defaults of core/CMakeLists.txt (DAMA_ORDER_PDEP on: used only when the
# target has BMI2, e.g. -march=cascadelake; otherwise its C++ twin).
add_library(solver_core_lib STATIC ${DAMA_ROOT}/core/src/movegen.cpp ${DAMA_ROOT}/core/src/fen.cpp
            ${DAMA_ROOT}/core/src/solver.cpp)
target_include_directories(solver_core_lib PUBLIC ${DAMA_ROOT}/core/include)
target_compile_options(solver_core_lib PRIVATE -Wall -Wextra)
target_compile_definitions(solver_core_lib PRIVATE DAMA_ORDER_PDEP=1)

# egdb_raw/: its CMakeLists guards tests behind PROJECT_IS_TOP_LEVEL.
add_subdirectory(${DAMA_ROOT}/egdb_raw ${CMAKE_CURRENT_BINARY_DIR}/egdb_raw EXCLUDE_FROM_ALL)
add_library(egdb_core_lib ALIAS solver_core_lib)
add_subdirectory(${DAMA_ROOT}/egdb ${CMAKE_CURRENT_BINARY_DIR}/egdb EXCLUDE_FROM_ALL)

# Rules hash (CERTIFICATE_SPEC 5.1): SHA-256 of docs/REGOLE.md after CR LF -> LF,
# computed at build time by our own tool (SHA-256 of egdb_raw).
set(REGOLE_MD ${DAMA_ROOT}/docs/REGOLE.md)
set(GEN_DIR ${CMAKE_CURRENT_BINARY_DIR}/generated)
add_executable(solver_rules_hash tools/rules_hash.cpp)
target_link_libraries(solver_rules_hash PRIVATE egdb_raw)
target_compile_options(solver_rules_hash PRIVATE -Wall -Wextra)
add_custom_command(
  OUTPUT ${GEN_DIR}/rules_hash.hpp
  COMMAND ${CMAKE_COMMAND} -E make_directory ${GEN_DIR}
  COMMAND solver_rules_hash ${REGOLE_MD} ${GEN_DIR}/rules_hash.hpp
  DEPENDS solver_rules_hash ${REGOLE_MD}
  COMMENT "Rules hash of docs/REGOLE.md")
add_custom_target(solver_generated DEPENDS ${GEN_DIR}/rules_hash.hpp)

string(TOUPPER "${CMAKE_BUILD_TYPE}" _BT)
set(SOLVER_BUILD_INFO "${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION} ${CMAKE_BUILD_TYPE} ${CMAKE_CXX_FLAGS} ${CMAKE_CXX_FLAGS_${_BT}}")

# Section timers of docs/worklog/SOLVER_OPTIMISATION.md (rdtsc; off by default and
# then zero cost): -DSOLVER_PROFILE=ON prints a per-section table on stderr.
option(SOLVER_PROFILE "rdtsc section timers in the search (diagnostics only)" OFF)
option(SOLVER_PROFILE_FINE "also the per-child lookup timers (implies SOLVER_PROFILE)" OFF)
if(SOLVER_PROFILE OR SOLVER_PROFILE_FINE)
  target_compile_definitions(egdb PRIVATE EGDB_STATS=1)
endif()

add_library(solver_lib STATIC
  src/prof.cpp
  src/common.cpp
  src/stats.cpp
  src/instance_graph.cpp
  src/instance_dama.cpp
  src/lemmas.cpp
  src/tt.cpp
  src/search.cpp
  src/closure.cpp
  src/extract.cpp
  src/certio.cpp
  src/selfcheck.cpp
  src/output.cpp
  src/libro_guida.cpp)
add_dependencies(solver_lib solver_generated)
target_include_directories(solver_lib PUBLIC src ${GEN_DIR})
target_link_libraries(solver_lib PUBLIC solver_core_lib egdb egdb_raw Threads::Threads)
target_compile_options(solver_lib PRIVATE -Wall -Wextra)
# Experiment switch: the split-line table layout instead of the 40-byte records
# (docs/worklog/SOLVER_OPTIMISATION.md, step 3 and E3: slower on the cluster).
option(SOLVER_TT_RIGHE "experiment: transposition table split in key and number lines" OFF)
option(SOLVER_TT_SIMD "experiment: SSE2 full-key comparison (portable C++ twin retained)" OFF)
option(SOLVER_TT_COMPATTA "experiment: 32-byte hot entries plus exact work side array" OFF)
option(SOLVER_MAP_ALLINEATA "align full-line map slots to cache lines" ON)
option(SOLVER_TT_CONTROL "experiment: conservative occupancy summary per TT bucket" OFF)
# Algorithmic option (docs/worklog/SOLVER_OPTIMISATION_3.md): every table is
# placed by core's incremental Zobrist hash instead of the baseline hash. Same
# keys, same order, same rules; different bucket placement, hence different
# replacement and counters. Off by default.
option(SOLVER_HASH_INCREMENTALE "algorithmic option: incremental Zobrist hash for all tables" OFF)
if(SOLVER_HASH_INCREMENTALE)
  target_compile_definitions(solver_lib PUBLIC SOLVER_HASH_ZOBRIST)
  string(APPEND SOLVER_BUILD_INFO " SOLVER_HASH_ZOBRIST")
endif()
if(SOLVER_TT_CONTROL)
  target_compile_definitions(solver_lib PUBLIC SOLVER_TT_CONTROL)
  string(APPEND SOLVER_BUILD_INFO " SOLVER_TT_CONTROL")
endif()
if(SOLVER_MAP_ALLINEATA)
  target_compile_definitions(solver_lib PUBLIC SOLVER_MAP_ALLINEATA)
  string(APPEND SOLVER_BUILD_INFO " SOLVER_MAP_ALLINEATA")
endif()
if(SOLVER_TT_COMPATTA)
  if(SOLVER_TT_RIGHE OR SOLVER_TT_SIMD)
    message(FATAL_ERROR "Select one TT layout/kernel experiment at a time")
  endif()
  target_compile_definitions(solver_lib PUBLIC SOLVER_TT_COMPATTA)
  string(APPEND SOLVER_BUILD_INFO " SOLVER_TT_COMPATTA")
endif()
if(SOLVER_TT_SIMD)
  target_compile_definitions(solver_lib PUBLIC SOLVER_TT_SIMD)
  string(APPEND SOLVER_BUILD_INFO " SOLVER_TT_SIMD")
endif()
if(SOLVER_TT_RIGHE)
  target_compile_definitions(solver_lib PUBLIC SOLVER_TT_RIGHE)
  string(APPEND SOLVER_BUILD_INFO " SOLVER_TT_RIGHE")
endif()
if(SOLVER_PROFILE OR SOLVER_PROFILE_FINE)
  string(APPEND SOLVER_BUILD_INFO " SOLVER_PROFILE")
endif()
if(CMAKE_INTERPROCEDURAL_OPTIMIZATION)
  string(APPEND SOLVER_BUILD_INFO " LTO")
endif()
target_compile_definitions(solver_lib PRIVATE SOLVER_BUILD_INFO="${SOLVER_BUILD_INFO}")
if(SOLVER_PROFILE_FINE)
  target_compile_definitions(solver_lib PUBLIC SOLVER_PROFILE=2)
elseif(SOLVER_PROFILE)
  target_compile_definitions(solver_lib PUBLIC SOLVER_PROFILE=1)
endif()

# The trivial solver for differential testing (SOLVER 10.5): separate file,
# no code in common with MID, table, archive or PEND; it uses only the instance.
add_library(solver_simple STATIC src/simple_solver.cpp)
target_include_directories(solver_simple PUBLIC src)
target_link_libraries(solver_simple PUBLIC solver_lib)
target_compile_options(solver_simple PRIVATE -Wall -Wextra)

add_executable(dama_solver src/main.cpp src/selftest.cpp)
target_link_libraries(dama_solver PRIVATE solver_lib solver_simple)
target_compile_options(dama_solver PRIVATE -Wall -Wextra)

# Keep the deployed executable (including its certificate generator hash) intact.
get_target_property(_worker_sources solver_lib SOURCES)
add_library(par_solver_lib STATIC EXCLUDE_FROM_ALL ${_worker_sources} src/parallel.cpp src/parallel_tail.cpp)
add_dependencies(par_solver_lib solver_generated)
target_include_directories(par_solver_lib PUBLIC src ${GEN_DIR})
target_link_libraries(par_solver_lib PUBLIC solver_core_lib egdb egdb_raw Threads::Threads)
target_compile_options(par_solver_lib PRIVATE -Wall -Wextra)
target_compile_definitions(par_solver_lib PUBLIC SOLVER_PARALLEL
  "$<FILTER:$<TARGET_PROPERTY:solver_lib,INTERFACE_COMPILE_DEFINITIONS>,EXCLUDE,^SOLVER_PROFILE(=|$)>")
target_compile_definitions(par_solver_lib PRIVATE SOLVER_BUILD_INFO="${SOLVER_BUILD_INFO} parallel")
# Measurement build only: per-thread time by category and a 10 s trace (docs/worklog/PARALLEL_TIME_FLOOR.md).
option(SOLVER_PAR_PROFILE "parallel worker: time categories and periodic trace (measurement only)" OFF)
if(SOLVER_PAR_PROFILE)
  target_compile_definitions(par_solver_lib PUBLIC SOLVER_PAR_PROFILE)
endif()
add_executable(dama_solver_par EXCLUDE_FROM_ALL src/main.cpp src/selftest.cpp src/simple_solver.cpp)
target_link_libraries(dama_solver_par PRIVATE par_solver_lib)
# Checks of the parallel tail (docs/worklog/SERIAL_TAIL.md): sort, binary writer and reader.
add_executable(sera_prova_certio EXCLUDE_FROM_ALL ${DAMA_ROOT}/tools/sera/prova_certio.cpp)
target_link_libraries(sera_prova_certio PRIVATE par_solver_lib)

if(NOT SOLVER_TT_RIGHE AND NOT SOLVER_TT_COMPATTA AND NOT SOLVER_TT_CONTROL)
  add_executable(solver_tt_replay tools/tt_replay.cpp)
  target_link_libraries(solver_tt_replay PRIVATE solver_lib)
  target_compile_options(solver_tt_replay PRIVATE -Wall -Wextra)
endif()

# ---------------------------------------------------------------- tests
enable_testing()
set(T ${CMAKE_CURRENT_SOURCE_DIR}/tests)
set(VERIFY_EXE "$ENV{HOME}/dama-build/verify/dama_verify" CACHE FILEPATH "dama_verify executable")
set(PYRUN python3 -I -B)
set(COMMON_ARGS --solver $<TARGET_FILE:dama_solver> --verify ${VERIFY_EXE} --root ${DAMA_ROOT})

add_test(NAME selftest COMMAND dama_solver selftest ${DAMA_ROOT}/egdb_raw/tests/data/vectors.tsv)
# The search's generator (core's generate_solver_successors through the dama
# Instance) against the old conversion path and key_hash, on 10 million positions.
add_test(NAME figli_generatore COMMAND dama_solver confronta-figli 10000000 20261113)
set_tests_properties(figli_generatore PROPERTIES TIMEOUT 3600)
add_test(NAME grafi_obbligatori COMMAND ${PYRUN} ${T}/test_grafi.py ${COMMON_ARGS} --insieme obbligatori)
add_test(NAME grafi_corpus COMMAND ${PYRUN} ${T}/test_grafi.py ${COMMON_ARGS} --insieme corpus)
add_test(NAME grafi_casuali COMMAND ${PYRUN} ${T}/test_grafi.py ${COMMON_ARGS} --insieme casuali)
add_test(NAME differenziale COMMAND ${PYRUN} ${T}/test_differenziale.py ${COMMON_ARGS})
add_test(NAME robustezza COMMAND ${PYRUN} ${T}/test_robustezza.py ${COMMON_ARGS})
add_test(NAME reali_V COMMAND ${PYRUN} ${T}/test_reali.py ${COMMON_ARGS})
add_test(NAME classifica_database COMMAND ${PYRUN} ${T}/test_classifica_db.py ${COMMON_ARGS})
add_test(NAME lettori_database COMMAND ${PYRUN} ${T}/test_lettori.py ${COMMON_ARGS})
set_tests_properties(lettori_database PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 36000)
add_executable(solver_synthetic_writer ${DAMA_ROOT}/egdb_raw/tests/unit_tests.cpp)
target_include_directories(solver_synthetic_writer PRIVATE ${DAMA_ROOT}/egdb_raw/src)
target_link_libraries(solver_synthetic_writer PRIVATE egdb_raw_fen)
target_compile_options(solver_synthetic_writer PRIVATE -Wall -Wextra)
add_test(NAME lettori_sintetici COMMAND ${PYRUN} ${T}/test_lettori.py ${COMMON_ARGS}
         --synthetic-writer $<TARGET_FILE:solver_synthetic_writer>)
add_test(NAME ablazione_A COMMAND ${PYRUN} ${T}/test_ablazione.py ${COMMON_ARGS})
set_tests_properties(ablazione_A PROPERTIES ENVIRONMENT
                     "DAMA_SOLVER_A_USCITA=${CMAKE_CURRENT_BINARY_DIR}/ablazione_report_default")
# Equality of the 14 benchmark jobs with the baseline counters (optimisation work).
add_test(NAME contatori_benchmark COMMAND ${PYRUN} ${T}/test_contatori_benchmark.py ${COMMON_ARGS})
# Frozen before the worker-review speed changes, with the pilot's options.
add_test(NAME raccomandate COMMAND ${PYRUN} ${T}/test_raccomandate.py ${COMMON_ARGS})
# Per-job worker (docs/worklog/WORKER_PER_JOB_COST.md): table sized from the budget,
# same job with any table that loses no entry, servizio = risolvi.
add_test(NAME lavoratore COMMAND ${PYRUN} ${T}/test_lavoratore.py ${COMMON_ARGS})
set_tests_properties(lavoratore PROPERTIES TIMEOUT 3600)
# Continuation (docs/worklog/JOB_CONTINUATION.md): a job paused at the end of its budget
# and continued in k steps to B' gives the files of the job run from the start with B'.
add_test(NAME continuazione COMMAND ${PYRUN} ${T}/test_continuazione.py ${COMMON_ARGS})
set_tests_properties(continuazione PROPERTIES TIMEOUT 7200)
# Light reports (docs/worklog/ENGINE_DIAGNOSIS.md): an attempt paused with --resoconto leggero writes the
# files of the job that ends at that budget with the same option, and a chain of such
# pauses ends with the files of the plain job with the final budget.
add_test(NAME resoconto_leggero COMMAND ${PYRUN} ${T}/test_resoconto_leggero.py ${COMMON_ARGS})
set_tests_properties(resoconto_leggero PROPERTIES TIMEOUT 7200)
# Learned initial estimates (docs/worklog/LAB_2_LEARNED_ESTIMATES.md): model files, determinism,
# the factors applied are the model's, the training dump does not change the search.
add_test(NAME lab2 COMMAND ${PYRUN} ${T}/test_lab2.py ${COMMON_ARGS})
add_test(NAME tabella_review COMMAND ${PYRUN} ${T}/test_tabella_review.py ${COMMON_ARGS})
# Book hints (docs/worklog/BOOK_AS_GUIDE.md): hint files, determinism, off = the old search, same
# outcomes, configurazione.txt declares the file.
add_test(NAME libro COMMAND ${PYRUN} ${T}/test_libro.py ${COMMON_ARGS})
set_tests_properties(libro PROPERTIES TIMEOUT 3600)
set_tests_properties(tabella_review PROPERTIES TIMEOUT 180)
set_tests_properties(lab2 PROPERTIES TIMEOUT 3600)
set_tests_properties(classifica_database ablazione_A contatori_benchmark PROPERTIES SKIP_RETURN_CODE 77)
set_tests_properties(grafi_casuali differenziale robustezza reali_V classifica_database ablazione_A contatori_benchmark
                     PROPERTIES TIMEOUT 36000)

# Additional executions of the behavioral suite with the algorithmic option.
# The original tests (including the frozen counter/certificate comparison) are
# always registered unchanged and continue to exercise the default behavior.
option(SOLVER_TEST_INCREMENTAL "also run the behavioral suite with incremental child states" OFF)
option(SOLVER_TEST_MOBILITY "also run the behavioral suite with mobility initialization" OFF)
option(SOLVER_TEST_AGING "also run the behavioral suite with age-decayed TT replacement" OFF)
option(SOLVER_TEST_PERIODIC "also run the behavioral suite with scheduled closure" OFF)
# Laboratory 1 (docs/worklog/LAB_1_INITIAL_ESTIMATES.md): the behavioral suite with
# any set of options, e.g. -DSOLVER_TEST_LAB1_OPZIONI="--iniz mobilita --lab-tca-limite 4".
set(SOLVER_TEST_LAB1_OPZIONI "" CACHE STRING "also run the behavioral suite with these solver options")
foreach(algorithm incrementali mobilita invecchiamento periodica lab1)
  if(algorithm STREQUAL "lab1")
    if(SOLVER_TEST_LAB1_OPZIONI STREQUAL "")
      set(ACTIVE OFF)
    else()
      set(ACTIVE ON)
    endif()
    set(OPTIONS "${SOLVER_TEST_LAB1_OPZIONI}")
  elseif(algorithm STREQUAL "incrementali")
    set(ACTIVE ${SOLVER_TEST_INCREMENTAL})
    set(OPTIONS "--stati-incrementali si")
  elseif(algorithm STREQUAL "mobilita")
    set(ACTIVE ${SOLVER_TEST_MOBILITY})
    set(OPTIONS "--iniz mobilita")
  elseif(algorithm STREQUAL "invecchiamento")
    set(ACTIVE ${SOLVER_TEST_AGING})
    set(OPTIONS "--invecchiamento-tt si")
  else()
    set(ACTIVE ${SOLVER_TEST_PERIODIC})
    set(OPTIONS "--chiusura-periodica 1000")
  endif()
  if(NOT ACTIVE)
    continue()
  endif()
  set(ALGORITHM_SOLVER ${CMAKE_CURRENT_BINARY_DIR}/solver_${algorithm}.sh)
  file(GENERATE OUTPUT ${ALGORITHM_SOLVER} CONTENT
"#!/bin/sh
command=$1
shift
case \"$command\" in
  risolvi|lotto) exec \"$<TARGET_FILE:dama_solver>\" \"$command\" ${OPTIONS} \"$@\" ;;
  *) exec \"$<TARGET_FILE:dama_solver>\" \"$command\" \"$@\" ;;
esac
" FILE_PERMISSIONS OWNER_READ OWNER_WRITE OWNER_EXECUTE GROUP_READ GROUP_EXECUTE WORLD_READ WORLD_EXECUTE)
  set(INCR_ARGS --solver ${ALGORITHM_SOLVER} --verify ${VERIFY_EXE} --root ${DAMA_ROOT})
  foreach(part obbligatori corpus casuali)
    add_test(NAME ${algorithm}_grafi_${part} COMMAND ${PYRUN} ${T}/test_grafi.py ${INCR_ARGS} --insieme ${part})
    set_tests_properties(${algorithm}_grafi_${part} PROPERTIES TIMEOUT 36000)
  endforeach()
  foreach(part differenziale robustezza reali ablazione)
    add_test(NAME ${algorithm}_${part} COMMAND ${PYRUN} ${T}/test_${part}.py ${INCR_ARGS})
    set_tests_properties(${algorithm}_${part} PROPERTIES TIMEOUT 36000 SKIP_RETURN_CODE 77)
    if(part STREQUAL "ablazione")
      set_tests_properties(${algorithm}_${part} PROPERTIES ENVIRONMENT
                           "DAMA_SOLVER_A_USCITA=${CMAKE_CURRENT_BINARY_DIR}/ablazione_report_${algorithm}")
    endif()
  endforeach()
endforeach()
