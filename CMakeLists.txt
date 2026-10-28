cmake_minimum_required(VERSION 3.20)
project(hpcta LANGUAGES CXX VERSION 0.1.0)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "" FORCE)
endif()

# Target ISA. The SciTech login node is a VM, so "native" there would be wrong: use znver4 for
# the Zen 5 compute nodes (GCC 13 has no znver5). Empty = compiler default.
set(HPCTA_MARCH "native" CACHE STRING "value for -march (empty to omit)")
option(HPCTA_SANITIZE "build with address/undefined sanitizers" OFF)

add_compile_options(-Wall -Wextra -Wpedantic)
if(HPCTA_MARCH)
  add_compile_options(-march=${HPCTA_MARCH})
endif()
if(HPCTA_SANITIZE)
  add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer)
  add_link_options(-fsanitize=address,undefined)
endif()

find_package(HDF5 REQUIRED COMPONENTS C)
set(HPCTA_HDF5_LIBS HDF5::HDF5)
if(HDF5_IS_PARALLEL)
  # A parallel HDF5 build includes mpi.h from hdf5.h.
  find_package(MPI REQUIRED COMPONENTS CXX)
  list(APPEND HPCTA_HDF5_LIBS MPI::MPI_CXX)
endif()

# Build provenance compiled into the binary (ASSIGNMENT G5/G6, ENGINE.md §10).
string(TOUPPER "${CMAKE_BUILD_TYPE}" _bt)
set(HPCTA_CXX_FLAGS_EFFECTIVE "${CMAKE_CXX_FLAGS} ${CMAKE_CXX_FLAGS_${_bt}} -march=${HPCTA_MARCH}")
configure_file(src/engine/buildinfo.hpp.in ${CMAKE_BINARY_DIR}/generated/hpcta/buildinfo.hpp @ONLY)

add_library(hpcta_core
  src/engine/src/h5io.cpp
  src/engine/src/sweep.cpp
  src/engine/src/meta.cpp)
target_include_directories(hpcta_core PUBLIC src/engine/include ${CMAKE_BINARY_DIR}/generated)
target_link_libraries(hpcta_core PUBLIC ${HPCTA_HDF5_LIBS})

add_executable(hpcta_sweep src/engine/apps/hpcta_sweep.cpp)
target_link_libraries(hpcta_sweep PRIVATE hpcta_core)

add_executable(hpcta_rng_test src/engine/tests/rng_test.cpp)
target_include_directories(hpcta_rng_test PRIVATE src/engine/include)

enable_testing()
add_test(NAME rng_golden COMMAND hpcta_rng_test ${CMAKE_SOURCE_DIR}/tests/python/rng_golden.txt)
