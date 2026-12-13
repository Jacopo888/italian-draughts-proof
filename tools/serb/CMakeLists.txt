# Measurement tools of docs/worklog/VERIFICATION_AND_STARTUP.md. Untrusted: they only read
# certificates with the verifier's own library (verify/, unmodified) and write
# files that the unmodified `dama_verify` then checks.
cmake_minimum_required(VERSION 3.20)
project(serb LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
find_package(Threads REQUIRED)
add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../../verify verify)

add_executable(serb_spezza spezza.cpp)
target_link_libraries(serb_spezza PRIVATE dama_cert_lib Threads::Threads)
add_executable(serb_profilo profilo.cpp)
target_link_libraries(serb_profilo PRIVATE dama_cert_lib)
add_executable(serb_tocco tocco.cpp)
target_link_libraries(serb_tocco PRIVATE Threads::Threads)
