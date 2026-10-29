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
option(HPCTA_CUDA "build the CUDA engine (hpcta_cuda) if nvcc is available" ON)

# No implicit FMA contraction: results must not depend on the compiler's fusing decisions (the
# engines are compared bit for bit with each other and with NumPy).
add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:-Wall;-Wextra;-Wpedantic;-ffp-contract=off>")
if(HPCTA_MARCH)
  add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:-march=${HPCTA_MARCH}>")
endif()
if(HPCTA_SANITIZE)
  add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer)
  add_link_options(-fsanitize=address,undefined)
endif()

find_package(OpenMP REQUIRED COMPONENTS CXX)
find_package(HDF5 REQUIRED COMPONENTS C)
set(HPCTA_HDF5_LIBS HDF5::HDF5)
find_package(MPI COMPONENTS CXX)
if(HDF5_IS_PARALLEL)
  # A parallel HDF5 build includes mpi.h from hdf5.h.
  if(NOT MPI_FOUND)
    message(FATAL_ERROR "parallel HDF5 needs MPI")
  endif()
  list(APPEND HPCTA_HDF5_LIBS MPI::MPI_CXX)
endif()

# EESSI links through RPATH and sets no LD_LIBRARY_PATH, and CMake did not record RPATHs for the
# HDF5 libraries or the GCC 13 libstdc++ (the binary then picks up the older compat-layer
# libstdc++). Record them explicitly so binaries run inside batch jobs.
set(HPCTA_RPATH_DIRS "")
foreach(_lib IN LISTS HDF5_LIBRARIES)
  if(_lib MATCHES "\\.so")
    get_filename_component(_dir "${_lib}" DIRECTORY)
    list(APPEND HPCTA_RPATH_DIRS "${_dir}")
  endif()
endforeach()
execute_process(COMMAND ${CMAKE_CXX_COMPILER} -print-file-name=libstdc++.so
                OUTPUT_VARIABLE _libstdcxx OUTPUT_STRIP_TRAILING_WHITESPACE)
get_filename_component(_dir "${_libstdcxx}" DIRECTORY)
list(APPEND HPCTA_RPATH_DIRS "${_dir}")
list(REMOVE_DUPLICATES HPCTA_RPATH_DIRS)
list(FILTER HPCTA_RPATH_DIRS EXCLUDE REGEX "^(/usr)?/lib(64)?$")
set(HPCTA_RPATH_FLAGS "")
foreach(_dir IN LISTS HPCTA_RPATH_DIRS)
  list(APPEND HPCTA_RPATH_FLAGS "-Wl,-rpath,${_dir}")
endforeach()

# Build provenance compiled into the binary (ASSIGNMENT G5/G6, ENGINE.md §10).
string(TOUPPER "${CMAKE_BUILD_TYPE}" _bt)
set(HPCTA_CXX_FLAGS_EFFECTIVE "${CMAKE_CXX_FLAGS} ${CMAKE_CXX_FLAGS_${_bt}} -march=${HPCTA_MARCH} -ffp-contract=off")
configure_file(src/engine/buildinfo.hpp.in ${CMAKE_BINARY_DIR}/generated/hpcta/buildinfo.hpp @ONLY)

add_library(hpcta_core
  src/engine/src/h5io.cpp
  src/engine/src/sweep.cpp
  src/engine/src/meta.cpp)
target_include_directories(hpcta_core PUBLIC src/engine/include ${CMAKE_BINARY_DIR}/generated)
target_link_libraries(hpcta_core PUBLIC ${HPCTA_HDF5_LIBS} OpenMP::OpenMP_CXX)
target_link_options(hpcta_core INTERFACE ${HPCTA_RPATH_FLAGS})

add_executable(hpcta_sweep src/engine/apps/hpcta_sweep.cpp)
target_link_libraries(hpcta_sweep PRIVATE hpcta_core)

if(MPI_FOUND)
  add_executable(hpcta_mpi src/engine/apps/hpcta_mpi.cpp src/engine/src/cscv_mpi.cpp)
  target_link_libraries(hpcta_mpi PRIVATE hpcta_core MPI::MPI_CXX)
endif()

add_executable(hpcta_stream src/engine/bench/stream.cpp)
target_link_libraries(hpcta_stream PRIVATE OpenMP::OpenMP_CXX)
target_link_options(hpcta_stream PRIVATE ${HPCTA_RPATH_FLAGS})

add_executable(hpcta_rng_test src/engine/tests/rng_test.cpp)
target_include_directories(hpcta_rng_test PRIVATE src/engine/include)
target_link_options(hpcta_rng_test PRIVATE ${HPCTA_RPATH_FLAGS})

# CUDA engine (optional): RTX 6000 Ada (sm_89) on haskell, RTX PRO 6000 Blackwell (sm_120) on julia.
if(HPCTA_CUDA)
  include(CheckLanguage)
  check_language(CUDA)
  if(CMAKE_CUDA_COMPILER)
    if(NOT DEFINED CMAKE_CUDA_ARCHITECTURES)
      set(CMAKE_CUDA_ARCHITECTURES "89;120")
    endif()
    enable_language(CUDA)
    find_package(CUDAToolkit REQUIRED)
    set(CMAKE_CUDA_STANDARD 20)
    set(CMAKE_CUDA_STANDARD_REQUIRED ON)
    add_executable(hpcta_cuda src/engine/cuda/hpcta_cuda.cu)
    target_compile_options(hpcta_cuda PRIVATE "$<$<COMPILE_LANGUAGE:CUDA>:--fmad=false;-lineinfo>")
    target_link_libraries(hpcta_cuda PRIVATE hpcta_core CUDA::cudart)
    set_target_properties(hpcta_cuda PROPERTIES LINKER_LANGUAGE CXX)
    get_filename_component(_cudalib "${CUDAToolkit_LIBRARY_DIR}" ABSOLUTE)
    target_link_options(hpcta_cuda PRIVATE "-Wl,-rpath,${_cudalib}")
    message(STATUS "CUDA engine: ${CMAKE_CUDA_COMPILER} (${CMAKE_CUDA_COMPILER_VERSION}), archs ${CMAKE_CUDA_ARCHITECTURES}")
  else()
    message(STATUS "CUDA engine: nvcc not found, hpcta_cuda not built")
  endif()
endif()

enable_testing()
add_test(NAME rng_golden COMMAND hpcta_rng_test ${CMAKE_SOURCE_DIR}/tests/python/rng_golden.txt)
