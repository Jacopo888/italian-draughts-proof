cmake_minimum_required(VERSION 3.20)
project(perft_varianti LANGUAGES CXX)

# NOT TRUSTED. Diagnostic tool (docs/PERFT_COMPARISON_GILBERT.md): perft under
# rule variants and counting conventions. It compiles the trusted verify/
# generator only to cross-check its own variant generator against it.

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
add_compile_options(-Wall -Wextra -Wpedantic)

set(VERIFY_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../../verify)
add_library(pv_verify_rules STATIC
  ${VERIFY_DIR}/src/board.cpp
  ${VERIFY_DIR}/src/fen.cpp
  ${VERIFY_DIR}/src/movegen.cpp)
target_include_directories(pv_verify_rules PUBLIC ${VERIFY_DIR}/include)

find_package(Threads REQUIRED)
add_executable(perft_varianti perft_varianti.cpp)
target_link_libraries(perft_varianti PRIVATE pv_verify_rules Threads::Threads)
