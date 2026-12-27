cmake_minimum_required(VERSION 3.25)
project(PocketLeagueOfflineLifter LANGUAGES C CXX)
include(FetchContent)
if(NOT IS_DIRECTORY "${X86RECOMP_SOURCE}/tools/lifter")
  message(FATAL_ERROR "Set X86RECOMP_SOURCE to the pinned source checkout")
endif()
add_library(recomp_image STATIC
  "${X86RECOMP_SOURCE}/src/runtime/guest_memory.cpp"
  "${X86RECOMP_SOURCE}/src/runtime/pe_image.cpp"
  "${X86RECOMP_SOURCE}/src/runtime/unwind.cpp"
  "${X86RECOMP_SOURCE}/src/runtime/log.cpp")
target_include_directories(recomp_image PUBLIC "${X86RECOMP_SOURCE}/src")
target_compile_features(recomp_image PUBLIC cxx_std_20)
add_subdirectory("${X86RECOMP_SOURCE}/tools/lifter" lifter)
