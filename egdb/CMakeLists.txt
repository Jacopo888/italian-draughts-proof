cmake_minimum_required(VERSION 3.21)
project(egdb LANGUAGES CXX)

# Fast, UNTRUSTED reader of the Kingsrow Italian WLD database (README.md,
# docs/worklog/FAST_EGDB_READER.md). Depends on egdb_raw/ (trusted reader: .idx1 parser,
# format constants, Tunstall tables; differential tests) and on core/ (move
# generator: positions, capture detection). Linux / POSIX (mmap).

if(PROJECT_IS_TOP_LEVEL)
  set(CMAKE_CXX_STANDARD 20)
  set(CMAKE_CXX_STANDARD_REQUIRED ON)
  set(CMAKE_CXX_EXTENSIONS OFF)
  if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
  endif()
endif()

set(DAMA_ROOT ${CMAKE_CURRENT_SOURCE_DIR}/..)
find_package(Threads REQUIRED)

# Off by default so the library runs on any x86-64 machine. The *_native
# targets below are always built with -march=native for benchmarking.
option(EGDB_NATIVE "Compile the egdb library itself with -march=native" OFF)

if(NOT TARGET egdb_raw)
  add_subdirectory(${DAMA_ROOT}/egdb_raw ${CMAKE_CURRENT_BINARY_DIR}/egdb_raw EXCLUDE_FROM_ALL)
endif()
# core/: compiled from its sources (its own CMakeLists registers executables
# and tests at top level, which we do not want here).
if(NOT TARGET egdb_core_lib)
  add_library(egdb_core_lib STATIC ${DAMA_ROOT}/core/src/movegen.cpp ${DAMA_ROOT}/core/src/fen.cpp)
  target_include_directories(egdb_core_lib PUBLIC ${DAMA_ROOT}/core/include)
  target_compile_options(egdb_core_lib PRIVATE -Wall -Wextra)
endif()

set(EGDB_SOURCES src/open.cpp src/lookup.cpp src/cursor.cpp src/accelerator.cpp src/image.cpp)
function(egdb_library name)
  cmake_parse_arguments(A "" "" "OPTIONS;DEFINITIONS" ${ARGN})
  add_library(${name} STATIC ${EGDB_SOURCES})
  target_compile_features(${name} PUBLIC cxx_std_20)
  target_include_directories(${name} PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include
                                     PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src ${DAMA_ROOT}/egdb_raw/src)
  target_link_libraries(${name} PUBLIC egdb_raw egdb_core_lib Threads::Threads)
  target_compile_options(${name} PRIVATE -Wall -Wextra -Wpedantic)
  # PUBLIC: code that includes egdb.hpp (inline Cursor::next) is compiled for the same target.
  target_compile_options(${name} PUBLIC ${A_OPTIONS})
  target_compile_definitions(${name} PRIVATE ${A_DEFINITIONS})
endfunction()

if(EGDB_NATIVE)
  egdb_library(egdb OPTIONS -march=native)
else()
  egdb_library(egdb)
endif()

if(PROJECT_IS_TOP_LEVEL)
  add_executable(egdb_index tool/egdb_index.cpp)
  target_include_directories(egdb_index PRIVATE src ${DAMA_ROOT}/egdb_raw/src)
  target_link_libraries(egdb_index PRIVATE egdb)
  # Variants for measurement: -march=native, and statistics counters on.
  egdb_library(egdb_native OPTIONS -march=native)
  egdb_library(egdb_stats DEFINITIONS EGDB_STATS=1)
  egdb_library(egdb_native_stats OPTIONS -march=native DEFINITIONS EGDB_STATS=1)
  add_executable(egdb_index_native tool/egdb_index.cpp)
  target_include_directories(egdb_index_native PRIVATE src ${DAMA_ROOT}/egdb_raw/src)
  target_link_libraries(egdb_index_native PRIVATE egdb_native)
  # What opening the database costs, for both readers (docs/worklog/DATABASE_OPENING.md).
  add_executable(egdb_apertura tool/egdb_apertura.cpp)
  target_compile_options(egdb_apertura PRIVATE -Wall -Wextra -Wpedantic)
  target_link_libraries(egdb_apertura PRIVATE egdb)
  add_executable(egdb_campaign tool/egdb_campaign.cpp)
  target_link_libraries(egdb_campaign PRIVATE egdb_native)

  foreach(v IN ITEMS "" _native _stats _native_stats)
    add_executable(egdb_bench${v} tool/egdb_bench.cpp)
    target_compile_options(egdb_bench${v} PRIVATE -Wall -Wextra -Wpedantic)
    target_include_directories(egdb_bench${v} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src ${DAMA_ROOT}/egdb_raw/src)
    target_link_libraries(egdb_bench${v} PRIVATE egdb${v})
  endforeach()

  foreach(v IN ITEMS "" _native)
    add_executable(egdb_unit_tests${v} tests/unit_tests.cpp)
    target_compile_options(egdb_unit_tests${v} PRIVATE -Wall -Wextra -Wpedantic)
    target_include_directories(egdb_unit_tests${v} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src ${DAMA_ROOT}/egdb_raw/src)
    target_link_libraries(egdb_unit_tests${v} PRIVATE egdb${v})

    add_executable(egdb_db_tests${v} tests/db_tests.cpp)
    target_compile_options(egdb_db_tests${v} PRIVATE -Wall -Wextra -Wpedantic)
    target_link_libraries(egdb_db_tests${v} PRIVATE egdb${v})
  endforeach()

  # egdb_raw's own unit-test program, used here only for its --write-synthetic
  # mode: a small db2..db7 with what the real files never contain (UNKNOWN in
  # the data, '.' lines, a colour not stored). Built from egdb_raw's sources, unchanged.
  add_executable(egdb_raw_synthetic_writer ${DAMA_ROOT}/egdb_raw/tests/unit_tests.cpp)
  target_include_directories(egdb_raw_synthetic_writer PRIVATE ${DAMA_ROOT}/egdb_raw/src)
  target_link_libraries(egdb_raw_synthetic_writer PRIVATE egdb_raw_fen)

  enable_testing()
  # No database needed.
  foreach(v IN ITEMS "" _native)
    add_test(NAME unit${v}
      COMMAND sh -c "\"$0\" --write-synthetic \"$2\" >/dev/null && \"$1\" --synthetic \"$2\""
              $<TARGET_FILE:egdb_raw_synthetic_writer> $<TARGET_FILE:egdb_unit_tests${v}>
              ${CMAKE_CURRENT_BINARY_DIR}/synthetic_db${v})
  endforeach()
  # Need the real files: DAMA_EGDB_DIR=<directory>. Without it they exit 77 = SKIPPED.
  foreach(v IN ITEMS "" _native)
    foreach(part IN ITEMS diff cursor threads)
      add_test(NAME db_${part}${v} COMMAND egdb_db_tests${v} ${part})
      set_tests_properties(db_${part}${v} PROPERTIES SKIP_RETURN_CODE 77 TIMEOUT 14400)
    endforeach()
  endforeach()
endif()
