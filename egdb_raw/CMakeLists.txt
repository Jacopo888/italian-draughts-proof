cmake_minimum_required(VERSION 3.21)
project(egdb_raw LANGUAGES CXX)

# Trusted raw reader of the Kingsrow Italian WLD database (README.md).
# No external dependencies. Linux / POSIX (mmap).

if(PROJECT_IS_TOP_LEVEL)
  set(CMAKE_CXX_STANDARD 20)
  set(CMAKE_CXX_STANDARD_REQUIRED ON)
  set(CMAKE_CXX_EXTENSIONS OFF)
  if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
  endif()
endif()

add_library(egdb_raw STATIC
  src/index.cpp
  src/idx1.cpp
  src/decode.cpp
  src/sha256.cpp
  src/database.cpp
  src/generated/tunstall_tables.cpp
  src/generated/crc_table.cpp
)
target_compile_features(egdb_raw PUBLIC cxx_std_20)
target_compile_options(egdb_raw PRIVATE -Wall -Wextra -Wpedantic)
target_include_directories(egdb_raw PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include
                                    PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
# FastReader (fast.hpp) builds its checkpoints and flat slices on several threads.
find_package(Threads REQUIRED)
target_link_libraries(egdb_raw PUBLIC Threads::Threads)

# FEN of docs/INTERFACCIA_CLI.md <-> egdb_raw::Position. Used by the tool and
# the tests only; not part of the library.
add_library(egdb_raw_fen STATIC tool/fen.cpp)
target_compile_options(egdb_raw_fen PRIVATE -Wall -Wextra -Wpedantic)
target_include_directories(egdb_raw_fen PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/tool)
target_link_libraries(egdb_raw_fen PUBLIC egdb_raw)

if(PROJECT_IS_TOP_LEVEL)
  find_package(Threads REQUIRED)

  add_executable(egdb_tool tool/egdb_tool.cpp)
  target_compile_options(egdb_tool PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(egdb_tool PRIVATE egdb_raw_fen)

  add_executable(egdb_unit_tests tests/unit_tests.cpp)
  target_compile_options(egdb_unit_tests PRIVATE -Wall -Wextra -Wpedantic)
  target_include_directories(egdb_unit_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)
  target_link_libraries(egdb_unit_tests PRIVATE egdb_raw_fen)

  add_executable(egdb_db_tests tests/db_tests.cpp)
  target_compile_options(egdb_db_tests PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(egdb_db_tests PRIVATE egdb_raw_fen Threads::Threads)

  enable_testing()
  set(DATA ${CMAKE_CURRENT_SOURCE_DIR}/tests/data)

  # No database needed.
  add_test(NAME unit COMMAND egdb_unit_tests ${DATA} ${CMAKE_CURRENT_BINARY_DIR}/unit_work)

  add_executable(egdb_io_tests tests/io_tests.cpp)
  target_compile_options(egdb_io_tests PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(egdb_io_tests PRIVATE egdb_raw)
  target_link_options(egdb_io_tests PRIVATE -Wl,--wrap=read -Wl,--wrap=_Znwm -Wl,--wrap=_Znam)
  add_test(NAME unit_io_faults
    COMMAND sh -c "\"$0\" --write-synthetic \"$2\" && \"$1\" \"$2\""
            $<TARGET_FILE:egdb_unit_tests> $<TARGET_FILE:egdb_io_tests> ${CMAKE_CURRENT_BINARY_DIR}/io_work)

  # Need the real files: DAMA_EGDB_DIR=<directory>. Without it they exit 77 = SKIPPED.
  add_test(NAME db_vectors_and_checks COMMAND egdb_db_tests ${DATA})
  set_tests_properties(db_vectors_and_checks PROPERTIES SKIP_RETURN_CODE 77)

  # FastReader (fast.hpp) against Database::lookup(); needs DAMA_EGDB_DIR.
  add_executable(egdb_fast_tests tests/fast_tests.cpp)
  target_compile_options(egdb_fast_tests PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(egdb_fast_tests PRIVATE egdb_raw Threads::Threads)
  add_test(NAME db_fast_paths COMMAND egdb_fast_tests)
  set_tests_properties(db_fast_paths PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 7200)

  # Loading::OnFirstUse against Loading::Eager on the real files (docs/APERTURA_DATABASE.md);
  # needs DAMA_EGDB_DIR. DAMA_EGDB_LAZY_N random positions (default 10,000,000).
  add_executable(egdb_lazy_tests tests/lazy_tests.cpp)
  target_compile_options(egdb_lazy_tests PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(egdb_lazy_tests PRIVATE egdb_raw Threads::Threads)
  add_test(NAME db_lazy_vs_eager
    COMMAND sh -c "\"$0\" \${DAMA_EGDB_LAZY_N:-10000000}" $<TARGET_FILE:egdb_lazy_tests>)
  set_tests_properties(db_lazy_vs_eager PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 7200)

  add_test(NAME db_tool_verifica
    COMMAND sh -c "test -n \"$DAMA_EGDB_DIR\" || exit 77; \"$0\" verifica \"$DAMA_EGDB_DIR\""
            $<TARGET_FILE:egdb_tool>)
  set_tests_properties(db_tool_verifica PROPERTIES SKIP_RETURN_CODE 77)

  # Differential test against the Python prototype (DAMA_EGDB_DIFF_N positions,
  # default 2,000,000). Needs python3 and third_party/kingsrow_italian/analisi/.
  add_test(NAME db_diff_prototype
    COMMAND sh -c "test -n \"$DAMA_EGDB_DIR\" || exit 77; command -v python3 >/dev/null || exit 77; test -f \"$2/kr_egdb_proto.py\" || exit 77; python3 -I -B \"$1\" --tool \"$0\" --proto \"$2\" --db \"$DAMA_EGDB_DIR\" --n \"\${DAMA_EGDB_DIFF_N:-2000000}\""
            $<TARGET_FILE:egdb_tool>
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/diff_prototype.py
            ${CMAKE_CURRENT_SOURCE_DIR}/../third_party/kingsrow_italian/analisi)
  set_tests_properties(db_diff_prototype PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 7200)

  # The same differential test on a synthetic db2..db7 directory (no real files
  # needed) that contains what the real 2..8 piece files never produce:
  # UNKNOWN values, '.' lines and a colour not stored (NOT_STORED).
  add_test(NAME diff_prototype_synthetic
    COMMAND sh -c "command -v python3 >/dev/null || exit 77; test -f \"$3/kr_egdb_proto.py\" || exit 77; \"$1\" --write-synthetic \"$4\" && python3 -I -B \"$2\" --tool \"$0\" --proto \"$3\" --db \"$4\" --n 200000"
            $<TARGET_FILE:egdb_tool>
            $<TARGET_FILE:egdb_unit_tests>
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/diff_prototype.py
            ${CMAKE_CURRENT_SOURCE_DIR}/../third_party/kingsrow_italian/analisi
            ${CMAKE_CURRENT_BINARY_DIR}/synthetic_db)
  set_tests_properties(diff_prototype_synthetic PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 3600)

  # The two differential tests again with `egdb_tool --pigra` (Loading::OnFirstUse).
  add_test(NAME db_diff_prototype_pigra
    COMMAND sh -c "test -n \"$DAMA_EGDB_DIR\" || exit 77; command -v python3 >/dev/null || exit 77; test -f \"$2/kr_egdb_proto.py\" || exit 77; python3 -I -B \"$1\" --pigra --tool \"$0\" --proto \"$2\" --db \"$DAMA_EGDB_DIR\" --n \"\${DAMA_EGDB_DIFF_N:-2000000}\""
            $<TARGET_FILE:egdb_tool>
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/diff_prototype.py
            ${CMAKE_CURRENT_SOURCE_DIR}/../third_party/kingsrow_italian/analisi)
  set_tests_properties(db_diff_prototype_pigra PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 7200)
  add_test(NAME diff_prototype_synthetic_pigra
    COMMAND sh -c "command -v python3 >/dev/null || exit 77; test -f \"$3/kr_egdb_proto.py\" || exit 77; \"$1\" --write-synthetic \"$4\" && python3 -I -B \"$2\" --pigra --tool \"$0\" --proto \"$3\" --db \"$4\" --n 200000"
            $<TARGET_FILE:egdb_tool>
            $<TARGET_FILE:egdb_unit_tests>
            ${CMAKE_CURRENT_SOURCE_DIR}/tests/diff_prototype.py
            ${CMAKE_CURRENT_SOURCE_DIR}/../third_party/kingsrow_italian/analisi
            ${CMAKE_CURRENT_BINARY_DIR}/synthetic_db_pigra)
  set_tests_properties(diff_prototype_synthetic_pigra PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 3600)
endif()
