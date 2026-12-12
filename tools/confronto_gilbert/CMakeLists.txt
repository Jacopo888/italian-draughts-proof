cmake_minimum_required(VERSION 3.21)
project(confronto_gilbert LANGUAGES CXX)
# Strumento del confronto con il sorgente di Gilbert (docs/CONFRONTO_SORGENTI_GILBERT.md).
# Usa egdb_raw cosi' com'e' (sottocartella, nessuna modifica).
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../egdb_raw ${CMAKE_CURRENT_BINARY_DIR}/egdb_raw)
add_executable(confronto_gilbert confronto_gilbert.cpp)
target_compile_options(confronto_gilbert PRIVATE -Wall -Wextra -Wpedantic)
target_link_libraries(confronto_gilbert PRIVATE egdb_raw)
