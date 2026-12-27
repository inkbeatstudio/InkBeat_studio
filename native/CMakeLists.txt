cmake_minimum_required(VERSION 3.20)
project(inkbeat_native VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

add_library(inkbeat_core STATIC
  src/dsp.cpp
  src/fx.cpp
  src/paths.cpp
  src/project.cpp
  src/render.cpp
  src/samples.cpp
  src/wav.cpp)
find_package(Threads REQUIRED)
target_link_libraries(inkbeat_core PUBLIC Threads::Threads)
target_include_directories(inkbeat_core PUBLIC include third_party/include)
if(WIN32)
  target_link_libraries(inkbeat_core PUBLIC shell32)
endif()
if(MSVC)
  target_compile_options(inkbeat_core PRIVATE /W4 /fp:precise)
else()
  target_compile_options(inkbeat_core PRIVATE -Wall -Wextra -Wno-unused-parameter -ffp-contract=off)
endif()

add_executable(inkbeat-render tools/render_main.cpp)
target_link_libraries(inkbeat-render PRIVATE inkbeat_core)
if(WIN32 AND NOT MSVC)
  target_link_options(inkbeat-render PRIVATE -static)
endif()

add_executable(inkbeat-play tools/play_main.cpp tools/miniaudio_impl.cpp)
target_link_libraries(inkbeat-play PRIVATE inkbeat_core)
set_source_files_properties(tools/miniaudio_impl.cpp PROPERTIES COMPILE_OPTIONS "$<IF:$<CXX_COMPILER_ID:MSVC>,/w,-w>")
target_link_libraries(inkbeat-play PRIVATE Threads::Threads ${CMAKE_DL_LIBS})
if(WIN32 AND NOT MSVC)
  target_link_options(inkbeat-play PRIVATE -static)
endif()

include(CTest)
if(BUILD_TESTING)
  add_executable(inkbeat-core-tests tests/core_tests.cpp)
  target_link_libraries(inkbeat-core-tests PRIVATE inkbeat_core)
  add_test(NAME core COMMAND inkbeat-core-tests)
endif()
