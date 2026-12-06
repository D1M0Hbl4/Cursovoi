cmake_minimum_required(VERSION 3.16)
project(imu_quality CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(imu_quality
    src/imu_noise_monitor.cpp
    src/innovation_monitor.cpp
)
target_include_directories(imu_quality PUBLIC include)
target_compile_options(imu_quality PRIVATE -Wall -Wextra -Wpedantic)

add_executable(test_imu_quality tests/test_main.cpp)
target_link_libraries(test_imu_quality PRIVATE imu_quality)
target_compile_options(test_imu_quality PRIVATE -Wall -Wextra -Wpedantic)

add_executable(demo demo/demo.cpp)
target_link_libraries(demo PRIVATE imu_quality)
target_compile_options(demo PRIVATE -Wall -Wextra -Wpedantic)

enable_testing()
add_test(NAME imu_quality COMMAND test_imu_quality)
