cmake_minimum_required(VERSION 3.20)
project(progetto_db LANGUAGES CXX)
# Probes for docs/DESIGN_DB_9_10_VERIFICATION.md: a dense, in-memory prototype of
# "extended table + local closure check" and a sampler of 9/10-piece slices.
# Measurement tool, NOT part of the trusted base. It links the unmodified
# sources of verify/ and egdb_raw/ (as tools/foglie_db does).
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
add_compile_options(-march=x86-64-v2)
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../verify ${CMAKE_CURRENT_BINARY_DIR}/verify)
find_package(Threads REQUIRED)
add_executable(denso denso.cpp)
target_compile_options(denso PRIVATE -Wall -Wextra -Wpedantic)
target_link_libraries(denso PRIVATE dama_scan_lib Threads::Threads)
