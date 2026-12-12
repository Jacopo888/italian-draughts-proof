cmake_minimum_required(VERSION 3.20)
project(foglie_db LANGUAGES CXX)
# Database leaves used by a certificate closure, and the study of their
# support down to <= 8 pieces (docs/FOGLIE_9_10.md). Read-only measurement
# tool, not part of the trusted base. It links the unmodified sources of
# verify/ (certificate readers, dama instance, valid-leaf predicate,
# classification, expansion, per-leaf check of the scan) and egdb_raw/.
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../verify ${CMAKE_CURRENT_BINARY_DIR}/verify)
find_package(Threads REQUIRED)
add_executable(foglie_db foglie_db.cpp)
target_compile_options(foglie_db PRIVATE -Wall -Wextra -Wpedantic)
target_link_libraries(foglie_db PRIVATE dama_scan_lib Threads::Threads)
