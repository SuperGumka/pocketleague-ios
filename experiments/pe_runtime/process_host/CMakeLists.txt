cmake_minimum_required(VERSION 3.25)
project(PocketLeagueProcessHost LANGUAGES C CXX)
if(NOT IS_DIRECTORY "${X86RECOMP_SOURCE}/src/runtime")
  message(FATAL_ERROR "Set X86RECOMP_SOURCE to the patched pinned checkout")
endif()
if(NOT EXISTS "${POCKET_GENERATED}/table.cpp")
  message(FATAL_ERROR "Set POCKET_GENERATED to the fixture's generated source directory")
endif()
add_library(coremath STATIC ../unavailable_math.cpp)
set_target_properties(coremath PROPERTIES POSITION_INDEPENDENT_CODE ON)
add_subdirectory("${X86RECOMP_SOURCE}" upstream EXCLUDE_FROM_ALL)
file(GLOB process_outputs CONFIGURE_DEPENDS "${POCKET_GENERATED}/*.cpp")
add_executable(pocket_process_host
  ../process_runner.cpp
  "${X86RECOMP_SOURCE}/src/runtime/lifted_table.cpp"
  ${process_outputs})
target_compile_features(pocket_process_host PRIVATE cxx_std_20)
target_compile_options(pocket_process_host PRIVATE -O2 -g0 -fno-strict-aliasing
  -fnon-call-exceptions -ffp-contract=off)
target_link_options(pocket_process_host PRIVATE "LINKER:--no-as-needed")
target_link_libraries(pocket_process_host PRIVATE recomp_runtime recomp_ucrt)
