cmake_minimum_required(VERSION 3.20)
project(CHIME_Crop_Health_and_Yield_Intelligence_Engine VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(chime_core src/chime.cpp)
target_include_directories(chime_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_compile_options(chime_core PRIVATE
    $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall;-Wextra;-Wpedantic;-Wconversion>
)

add_executable(chime-cpp main.cpp)
target_link_libraries(chime-cpp PRIVATE chime_core)

include(CTest)
if(BUILD_TESTING)
    add_executable(chime-cpp-tests cpp-tests/test_chime.cpp)
    target_link_libraries(chime-cpp-tests PRIVATE chime_core)
    add_test(NAME chime-cpp-tests COMMAND chime-cpp-tests)
endif()
