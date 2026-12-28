cmake_minimum_required(VERSION 3.25)
project(PocketLeagueProcessCore LANGUAGES C CXX)

if(NOT IS_DIRECTORY "${X86RECOMP_SOURCE}/src/runtime")
  message(FATAL_ERROR "Set X86RECOMP_SOURCE to the patched pinned checkout")
endif()
if(NOT EXISTS "${POCKET_GENERATED}/table.cpp")
  message(FATAL_ERROR "Set POCKET_GENERATED to the fixture's generated source directory")
endif()

include(FetchContent)
find_package(Threads REQUIRED)
include("${X86RECOMP_SOURCE}/cmake/softfloat.cmake")
file(GLOB process_outputs CONFIGURE_DEPENDS "${POCKET_GENERATED}/*.cpp")
set(runtime "${X86RECOMP_SOURCE}/src/runtime")
add_library(pocket_process_core OBJECT
  ${process_outputs}
  ../unavailable_math.cpp
  "${runtime}/dispatch.cpp"
  "${runtime}/guest_alloc.cpp"
  "${runtime}/guest_memory.cpp"
  "${runtime}/lazy_mem.cpp"
  "${runtime}/lifted_table.cpp"
  "${runtime}/log.cpp"
  "${runtime}/pe_image.cpp"
  "${runtime}/platform.cpp"
  "${runtime}/process.cpp"
  "${runtime}/sse.cpp"
  "${runtime}/unwind.cpp"
  "${runtime}/watchdog.cpp"
  "${runtime}/x87.cpp"
  "${runtime}/hle/hle.cpp"
  "${runtime}/hle/kernel32.cpp"
  "${runtime}/hle/kernel32_file.cpp"
  "${runtime}/hle/kernel32_misc.cpp"
  "${runtime}/hle/kernel32_seh.cpp"
  "${runtime}/hle/kernel32_sync.cpp"
  "${runtime}/hle/msvcp140.cpp"
  "${runtime}/hle/seh64.cpp"
  "${runtime}/hle/ucrt.cpp"
  "${runtime}/hle/ucrt_stdio.cpp"
  "${runtime}/hle/ucrt_time.cpp"
  "${runtime}/hle/vcruntime.cpp"
  "${runtime}/hle/vcruntime_eh.cpp"
  "${runtime}/hle/winmm_timer.cpp"
)
target_include_directories(pocket_process_core PUBLIC "${X86RECOMP_SOURCE}/src")
if(EXISTS "${POCKET_GENERATED}/compact_layout.h")
  target_include_directories(pocket_process_core PUBLIC "${POCKET_GENERATED}")
  target_compile_definitions(pocket_process_core PUBLIC POCKET_PROCESS_COMPACT=1)
elseif(CMAKE_SYSTEM_NAME STREQUAL "iOS")
  message(FATAL_ERROR "The iPhone diagnostic requires the compact generated layout")
endif()
target_compile_features(pocket_process_core PUBLIC cxx_std_20)
target_compile_options(pocket_process_core PRIVATE -O2 -g0 -fno-strict-aliasing -ffp-contract=off)
target_link_libraries(pocket_process_core PUBLIC softfloat Threads::Threads)
if(APPLE)
  target_compile_options(pocket_process_core PRIVATE -fno-omit-frame-pointer -mno-omit-leaf-frame-pointer)
else()
  target_compile_options(pocket_process_core PRIVATE -fnon-call-exceptions)
endif()

if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
  enable_language(OBJCXX)
  target_compile_definitions(pocket_process_core PRIVATE POCKET_PROCESS_IOS=1)
  target_compile_options(pocket_process_core PRIVATE -mcpu=apple-a15)
  add_executable(pocket_process_ios ../process_ios.mm)
  set_target_properties(pocket_process_ios PROPERTIES OBJCXX_STANDARD 20 OBJCXX_STANDARD_REQUIRED ON)
  target_compile_options(pocket_process_ios PRIVATE -fobjc-arc -mcpu=apple-a15)
  target_link_libraries(pocket_process_ios PRIVATE pocket_process_core
    "-framework Foundation" "-framework UIKit")
  if(POCKET_SCENE_DXMT_DIR)
    enable_language(OBJC)
    set(pocket_root "${CMAKE_CURRENT_SOURCE_DIR}/../../..")
    set(madeira "${POCKET_SCENE_DXMT_DIR}/Madeira")
    set(dxheaders "${madeira}/dxmt/include")
    add_executable(pocket_scene_ios ../scene_ios.mm ../scene_ios_peripherals.mm ../scene_peripherals.cpp
      ../scene_window_hle.cpp ../scene_dxmt_hle.cpp
      "${pocket_root}/PocketLauncher/metal_surface.m")
    set_target_properties(pocket_scene_ios PROPERTIES OBJCXX_STANDARD 20 OBJCXX_STANDARD_REQUIRED ON)
    target_compile_definitions(pocket_scene_ios PRIVATE POCKET_SCENE_DXMT=1
      DXMT_NATIVE=1 DXMT_MADEIRA=1 DXMT_IOS=1 DXMT_PAGE_SIZE=4096 NOMINMAX)
    target_compile_options(pocket_scene_ios PRIVATE -mcpu=apple-a15 -fblocks
      "$<$<COMPILE_LANGUAGE:OBJC,OBJCXX>:-fobjc-arc>"
      "$<$<COMPILE_LANGUAGE:CXX>:-fms-extensions>")
    target_include_directories(pocket_scene_ios PRIVATE
      "${pocket_root}/PocketGraphics" "${pocket_root}/PocketLauncher" "${pocket_root}/PocketRuntime"
      "${dxheaders}" "${dxheaders}/native/windows" "${dxheaders}/native/directx")
    target_link_options(pocket_scene_ios PRIVATE "LINKER:-exported_symbol,_macdrv_functions" "LINKER:-dead_strip")
    target_link_libraries(pocket_scene_ios PRIVATE pocket_process_core
      "${POCKET_SCENE_DXMT_DIR}/frontend/libPocketDXMT.a"
      "${madeira}/app/Madeira/libdxmt_combined.a"
      "-framework Foundation" "-framework UIKit" "-framework Metal" "-framework MetalFX"
      "-framework QuartzCore" "-framework IOSurface" "-framework CoreGraphics"
      "-framework GameController" "-framework AVFoundation" sqlite3 z)
  endif()
else()
  add_executable(pocket_process_core_runner ../process_runner.cpp)
  target_link_libraries(pocket_process_core_runner PRIVATE pocket_process_core)
  add_executable(pocket_scene_runner ../scene_runner.cpp ../scene_window_hle.cpp)
  target_link_libraries(pocket_scene_runner PRIVATE pocket_process_core)
endif()
